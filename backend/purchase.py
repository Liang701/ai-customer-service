"""Resolve scoped purchase edits before publishing a new conversation snapshot."""

import re

from .retrieval import UNITS, normalize_box_quantities, packing_guard

ADD = re.compile("再加|追加|增加|加上|多要|另加|新增|额外|另外|再要")
REPLACE = re.compile("改成|改为|替换|覆盖|换成|调整为|重设")
PACKING = re.compile(r"(\d{1,7})\s*(个|件|本|套|只|支|份)\s*/\s*箱")
SPLIT_CHANGE = re.compile("换成|改成|改为|变成|换为|调成|调为")
HALF = re.compile("一半|对半")
ASSIGN_BLOCK = re.compile(
    r"[?？]|吗|有没有|有哪些|有什么|什么|哪款|哪个|哪几|几种|是否|能否|多少|不要|不用|别"
)


ALLOCATE = re.compile("其中|里面|分配|原来的?数量中|从原.*中")
CANCEL = {"取消", "算了", "不改了", "保持原样", "取消变更"}


def box_breakdown(fact: dict) -> tuple[int, str] | None:
    match = PACKING.search(fact.get("packing", ""))
    if not match:
        return None
    return int(match[1]), match[2]


def split_request(q, ctx, previous, ids, facts, mid):
    """Recognize a color split such as 'C101 的一半换成深蓝色'."""
    if not HALF.search(q) or len(ids) != 1:
        return False
    sku = ids[0]
    product = facts.get(sku)
    if not product or "colors" not in product:
        return False
    lines = [line for line in previous if line["sku"] == sku]
    if not lines:
        return False
    colors = product["colors"]
    change = SPLIT_CHANGE.search(q)
    if not change:
        return False
    after = q[change.end() :]
    targets = [color for color in colors if color in after]
    if len(targets) != 1:
        mentioned = [color for color in colors if color in q]
        if len(mentioned) != 1:
            return False
        targets = mentioned
    target = targets[0]
    if len(lines) == 1:
        source = lines[0]
    else:
        sources = [
            line
            for line in lines
            if line.get("color") and line["color"] in q and line["color"] != target
        ]
        if len(sources) != 1:
            ctx["_clarify"] = "请说明要从哪种颜色中拆分，以及拆分后的目标颜色。"
            return True
        source = sources[0]
    if source.get("color") == target:
        ctx["_clarify"] = "目标颜色与原颜色相同，无需调整。"
        return True
    total = source["quantity"]
    if total < 2 or total % 2:
        ctx["_clarify"] = (
            f"当前 {sku} {source.get('color') or '颜色待确认'} {total} {source['unit']}，"
            "无法均分为整数，请说明具体要调整的数量。"
        )
        return True
    amount = total // 2
    source_label = source.get("color") or "颜色待确认"
    ctx["_pending"] = {
        "kind": "split_color",
        "text": q,
        "source": mid,
        "ids": ids,
        "sku": sku,
        "color": target,
        "from_color": source.get("color"),
        "quantity": amount,
        "unit": source["unit"],
        "choices": ["确认", "取消"],
        "action": "拆分",
    }
    ctx["_clarify"] = (
        f"当前 {sku} {source_label} {total} {source['unit']}。"
        f"是否确认将其中 {amount} {source['unit']} 调整为{target}，该款总数量保持不变？"
        "回复“确认”或“取消”。"
    )
    return True


def recolor_request(q, ctx, old, previous, ids, facts, mid, amounts):
    """Convert a source color to a target color, optionally only part of a line."""
    change = SPLIT_CHANGE.search(q)
    if not change or HALF.search(q) or len(ids) != 1:
        return None
    sku = ids[0]
    product = facts.get(sku)
    if not product or "colors" not in product:
        return None
    colors = product["colors"]
    before = q[: change.start()]
    after = q[change.end() :]
    source_colors = [color for color in colors if color in before]
    target_colors = [color for color in colors if color in after]
    if len(source_colors) != 1 or len(target_colors) != 1:
        return None
    source_color = source_colors[0]
    target_color = target_colors[0]
    if source_color == target_color:
        ctx["_change_reply"] = "目标颜色与原颜色相同，无需调整。"
        ctx["_reply_only"] = True
        return previous
    matches = [
        line
        for line in previous
        if line["sku"] == sku and line.get("color") == source_color
    ]
    if not matches:
        ctx["_change_reply"] = (
            f"当前没有 {sku} {source_color} 的采购明细，请先说明要调整的款号、颜色和数量。"
        )
        ctx["_reply_only"] = True
        return previous
    if len(matches) != 1 or len(amounts) > 1:
        ctx["_change_reply"] = (
            f"{sku} 的{source_color}有多条明细，请说明要调整的数量和单位。"
        )
        ctx["_reply_only"] = True
        return previous
    source = matches[0]
    move = source["quantity"]
    unit = source["unit"]
    if amounts:
        raw_amount = int(amounts[0][1])
        raw_unit = amounts[0][2]
        if raw_unit == "箱":
            box = box_breakdown(product)
            if not box:
                ctx["_change_reply"] = f"无法确认 {sku} 的装箱量，请说明要调整的件数。"
                ctx["_reply_only"] = True
                return previous
            raw_amount *= box[0]
            raw_unit = box[1]
        if raw_unit != unit:
            ctx["_change_reply"] = f"请使用与当前明细一致的单位“{unit}”说明调整数量。"
            ctx["_reply_only"] = True
            return previous
        if raw_amount <= 0 or raw_amount > source["quantity"]:
            ctx["_change_reply"] = (
                f"当前 {sku} {source_color} 共 {source['quantity']} {unit}，"
                "请确认要调整的数量。"
            )
            ctx["_reply_only"] = True
            return previous
        move = raw_amount
    action = "改色" if move == source["quantity"] else "拆分"
    pending = {
        "kind": "split_color",
        "text": q,
        "source": mid,
        "ids": ids,
        "sku": sku,
        "color": target_color,
        "from_color": source_color,
        "quantity": move,
        "unit": unit,
        "choices": ["确认", "取消"],
        "action": action,
    }
    if re.search(r"[?？]|吗|能否|是否|可不可以|能不能|行不行", q):
        ctx["_pending"] = pending
        if action == "改色":
            ctx["_clarify"] = (
                f"是否确认把 {sku} 的{source_color} {source['quantity']} {unit} "
                f"全部改为{target_color}？该款总数量保持不变。回复“确认”或“取消”。"
            )
        else:
            ctx["_clarify"] = (
                f"是否确认把 {sku} 的{source_color} {source['quantity']} {unit} 中的 "
                f"{move} {unit} 调整为{target_color}，该款总数量保持不变？"
                "回复“确认”或“取消”。"
            )
        return previous
    applied, answer = apply_split(old, pending, mid, direct=True)
    ctx.update(applied)
    ctx["_change_reply"] = answer
    return applied["_items"]


def assign_colors(q, ctx, previous, facts, mid):
    """Apply unambiguous multi-SKU color answers such as 'C101白色，C102薄荷绿'."""
    if ASSIGN_BLOCK.search(q):
        return None
    skus = []
    for line in previous:
        if line["sku"] in facts and line["sku"] not in skus:
            skus.append(line["sku"])
    if len(skus) < 2:
        return None
    all_colors = sorted(
        {color for sku in skus for color in facts[sku]["colors"]},
        key=len,
        reverse=True,
    )
    remaining = q
    found = []
    for color in all_colors:
        if color in remaining:
            found.append(color)
            remaining = remaining.replace(color, "·")
    if len(found) < 2:
        return None
    mapping = {}
    for color in found:
        owners = [sku for sku in skus if color in facts[sku]["colors"]]
        if len(owners) != 1:
            return None
        owner = owners[0]
        if owner in mapping:
            return None
        mapping[owner] = color
    if len(mapping) < 2:
        return None
    for sku in mapping:
        if len([line for line in previous if line["sku"] == sku]) != 1:
            return None
    updated = []
    for line in previous:
        target = mapping.get(line["sku"])
        if target and line.get("color") != target:
            updated.append({**line, "color": target, "color_source": mid})
        else:
            updated.append(line)
    ordered = [sku for sku in skus if sku in mapping]
    ctx["product_skus"] = ordered
    ctx["_change_reply"] = (
        "已记录："
        + "、".join(
            f"{line['sku']} {line['color'] or '颜色待确认'} {line['quantity']} {line['unit']}"
            for line in updated
            if line["sku"] in mapping
        )
        + "。"
    )
    ctx["_reply_only"] = True
    ctx["_forced_ids"] = ordered
    return updated


def split_decision(q: str) -> str | None:
    text = re.sub(r"[\s，,。！!？?、]", "", q).lower()
    if re.search(r"取消|算了|不改|不用|不要|保持原样|不了|不可以|不行", text):
        return "cancel"
    if re.search(r"[不别]", text):
        return None
    cleaned = re.sub(
        r"(?:谢谢|多谢|麻烦你?了?|一下|啦|哈|呢|呀|啊|吧|的|了|你|您)",
        "",
        text,
    )
    if cleaned and re.fullmatch(
        r"(?:可以|好|行|确认|同意|接受|没问题|是|嗯|ok|okay|1|按这个|就这样|改|调整|执行)+",
        cleaned,
    ):
        return "confirm"
    return None


def resolve(old, q, mid, facts):
    pending = old.get("_pending")
    if not pending:
        return old, q, mid, None
    decision = q.strip(" 。！!，,")
    clean = {k: v for k, v in old.items() if k not in ("_pending", "_clarify")}
    if pending.get("kind") == "split_color":
        decision_state = split_decision(q)
        if decision_state == "confirm":
            product = facts.get(pending.get("sku"))
            if (
                not all(key in facts for key in pending.get("ids", []))
                or not product
                or "colors" not in product
                or pending.get("color") not in product["colors"]
                or (
                    pending.get("from_color") is not None
                    and pending["from_color"] not in product["colors"]
                )
            ):
                clean["_reply_only"] = True
                return clean, q, mid, "商品资料已更新，请重新说明款号、颜色和数量。"
            clean, answer = apply_split(old, pending, mid)
            return clean, q, mid, answer
        if decision_state == "cancel":
            clean["_reply_only"] = True
            return clean, q, mid, "好的，保留原采购明细。"
        old["_reply_only"] = True
        return old, q, mid, old["_clarify"]
    if decision in CANCEL:
        return clean, q, mid, "好的，保留原采购明细。"
    choices = pending.get("choices", ["追加", "替换"])
    aliases = {
        "其中": "分配",
        "从原来的数量中分配": "分配",
        "新增": "追加",
        "另外增加": "追加",
        "再加": "追加",
        "第一种": "分配" if "分配" in choices else "追加",
        "第二种": choices[1],
        "第三种": "替换",
        "从原来的分配": "分配",
        "从原来的里面分": "分配",
        "额外增加": "追加",
        "改成": "替换",
        "覆盖": "替换",
    }
    decision = re.sub(r"^(请|确认|直接)|(?:原数量|原来的|吧)$", "", decision)
    if re.fullmatch(r"从原来?的?\s*\d*\s*个?中分配", decision):
        decision = "分配"
    decision = aliases.get(decision, decision)
    if decision in ("1", "2", "3") and int(decision) <= len(choices):
        decision = choices[int(decision) - 1]
    if "分配" in choices and re.fullmatch(
        r"(?:从|在)?原来(?:的)?\s*\d*\s*个?(?:里面|内|中|里)(?:分配|扣除|扣|分)?",
        decision,
    ):
        decision = "分配"
    if decision in choices:
        if not all(k in facts for k in pending["ids"]) or (
            pending.get("color")
            and pending["color"] not in facts[pending["ids"][0]]["colors"]
        ):
            return clean, q, mid, "商品资料已更新，请重新确认款号、颜色与数量。"
        clean["_decision"] = mid
        return clean, decision + " " + pending["text"], pending["source"], None
    if decision in ("分配", "追加", "替换"):
        return old, q, mid, old["_clarify"]
    if not UNITS.search(q) and not re.search("不要了|取消采购|删除", q):
        return old, q, mid, old["_clarify"]
    return clean, q, mid, None


def lines_for(q, ctx, old, ids, facts, mid):
    q = normalize_box_quantities(q)
    ctx.pop("_change", None)
    previous = [x for x in old.get("_items", []) if x["sku"] in facts]
    amounts = list(UNITS.finditer(q))
    decision = ctx.pop("_decision", None)
    ctx.pop("_clarify", None)
    if (
        not amounts
        and len(ids) == 1
        and re.search("不要了|取消采购|删除|去掉", q)
        and not re.search("[?？]|吗", q)
    ):
        sku = ids[0]
        colors = [c for c in facts[sku]["colors"] if c in q]
        if "色" in q and not colors:
            ctx["_change_reply"] = "请确认要取消的颜色。"
            return previous
        kept = [
            x
            for x in previous
            if x["sku"] != sku or (colors and x["color"] not in colors)
        ]
        for key in ("quantity", "unit", "color"):
            ctx.pop(key, None)
        ctx["_change_reply"] = (
            f"已移除 {sku} 指定明细。"
            if len(kept) < len(previous)
            else "未找到对应的采购明细。"
        )
        return kept
    if re.search("有货|有库存|有没有|能做吗|假如|如果", q):
        if ids == old.get("product_skus"):
            for key in ("quantity", "unit", "color"):
                if key in old:
                    ctx[key] = old[key]
                else:
                    ctx.pop(key, None)
        else:
            for key in ("quantity", "unit", "color"):
                ctx.pop(key, None)
        return previous
    if split_request(q, ctx, previous, ids, facts, mid):
        return previous
    recolored = recolor_request(q, ctx, old, previous, ids, facts, mid, amounts)
    if recolored is not None:
        return recolored
    if not amounts:
        colored = assign_colors(q, ctx, previous, facts, mid)
        if colored is not None:
            return colored
    if not amounts or packing_guard(q, ids):
        if amounts:
            for key in ("quantity", "unit", "color"):
                if key in old:
                    ctx[key] = old[key]
                else:
                    ctx.pop(key, None)
        if (
            previous
            and len(ids) == 1
            and ctx.get("color")
            and not re.search("不要|有没有|有货|吗|[?？]", q)
            and ctx.get("color") != old.get("color")
        ):
            affected = [x for x in previous if x["sku"] == ids[0]]
            if len(affected) == 1:
                previous = [
                    {**x, "color": ctx["color"], "color_source": mid}
                    if x["sku"] == ids[0]
                    else x
                    for x in previous
                ]
                ctx["_change_reply"] = f"已记录 {ids[0]} 选择{ctx['color']}。"
            elif (
                affected
                and re.search("全部|都换|全改", q)
                and len({x["unit"] for x in affected}) == 1
            ):
                total = sum(x["quantity"] for x in affected)
                previous = [x for x in previous if x["sku"] != ids[0]]
                previous.append(
                    dict(
                        sku=ids[0],
                        color=ctx["color"],
                        source=mid,
                        quantity=total,
                        unit=affected[0]["unit"],
                        calculation=str(total),
                    )
                )
                ctx["_change_reply"] = f"已将 {ids[0]} 全部改为{ctx['color']}。"
        return previous
    if not ids:
        ctx["_clarify"] = "请补充要采购的商品名称或款号。"
        return previous
    if len(ids) > 1 and len(amounts) != len(ids):
        ctx["_clarify"] = "请分别说明各款商品的采购数量。"
        return previous
    if (
        len(previous) > 1
        and len(amounts) == 1
        and len(ids) == 1
        and len([x for x in previous if x["sku"] == ids[0]]) > 1
        and ids[0] not in q.upper()
        and not any(x["color"] and x["color"] in q for x in previous)
    ):
        ctx["_clarify"] = "请说明要调整哪款商品或哪种颜色的数量。"
        return previous
    parts = re.split(r"[，,、；;]|以及|和", q)
    segments = [p for p in parts if UNITS.search(p)]
    if len(amounts) > 1 and len(segments) != len(amounts):
        ctx["_clarify"] = "请按款号、颜色和数量分别说明采购明细。"
        return previous
    result = list(previous)
    adding = bool(ADD.search(q))
    affected = [x for x in previous if x["sku"] in ids]
    if len(amounts) > 1 and affected and not adding and not REPLACE.search(q):
        existing = "、".join(
            f"{x['sku']} {x['color'] or ''} {x['quantity']} {x['unit']}"
            for x in affected
        )
        ctx["_clarify"] = (
            f"目前已记录 {existing}。这批明细要追加还是替换原数量？请回复“追加”或“替换”。"
        )
        ctx["_pending"] = {"text": q, "source": mid, "ids": ids}
        return previous
    if len(amounts) > 1 and not adding:
        result = [line for line in result if line["sku"] not in ids]
    if len(amounts) == 1 and len(ids) == 1 and not affected and re.search("各|每", q):
        colors = [color for color in facts[ids[0]]["colors"] if color in q]
        if len(colors) > 1:
            amount = int(amounts[0][1])
            unit = amounts[0][2]
            if not amount:
                ctx["_clarify"] = "请确认每种颜色的有效采购数量。"
                return previous
            formula = str(amount)
            if unit == "箱":
                box = box_breakdown(facts[ids[0]])
                if box:
                    formula = (
                        f"{amount} 箱 × {box[0]} {box[1]}/箱 = "
                        f"{amount * box[0]} {box[1]}"
                    )
                    amount *= box[0]
                    unit = box[1]
            return [
                *result,
                *[
                    dict(
                        sku=ids[0],
                        color=color,
                        quantity=amount,
                        unit=unit,
                        source=mid,
                        confirmation=decision,
                        calculation=formula,
                        color_source=mid,
                    )
                    for color in colors
                ],
            ]
    for i, m in enumerate(amounts):
        sku = ids[i] if len(ids) > 1 else ids[0]
        segment = segments[i] if len(amounts) > 1 else q
        colors = [c for c in facts[sku]["colors"] if c in segment]
        color = (
            colors[0]
            if len(colors) == 1
            else ctx.get("color")
            if len(amounts) == 1
            else None
        )
        amount = int(m[1])
        unit = m[2]
        box_formula = None
        if unit == "箱":
            box = box_breakdown(facts[sku])
            if box:
                box_formula = f"{amount} 箱 × {box[0]} {box[1]}/箱"
                amount *= box[0]
                unit = box[1]
        change_amount = amount
        if not amount or len(colors) > 1:
            ctx["_clarify"] = "请确认每种颜色对应的有效采购数量。"
            return previous
        if not colors and re.search(r"[红绿白黑蓝黄紫粉橙灰米金银棕]色", segment):
            ctx["_clarify"] = (
                f"请核对 {sku} 的颜色，可选{'、'.join(facts[sku]['colors'])}。"
            )
            return previous
        same = [x for x in result if x["sku"] == sku]
        unassigned = next(
            (x for x in same if not x["color"] and x["unit"] == unit), None
        )
        allocate = bool(ALLOCATE.search(q)) and len(amounts) == 1
        replace = bool(REPLACE.search(q)) and len(amounts) == 1
        if (
            len(amounts) == 1
            and colors
            and unassigned
            and not (adding or replace or allocate)
        ):
            available = unassigned["quantity"]
            choices = ["追加", "替换"]
            if amount <= available:
                choices.insert(0, "分配")
            ctx["_pending"] = dict(
                text=q,
                source=mid,
                ids=ids,
                sku=sku,
                color=color,
                quantity=amount,
                unit=unit,
                choices=choices,
            )
            options = "、".join(f"{i}. {option}" for i, option in enumerate(choices, 1))
            ctx["_clarify"] = (
                f"{sku} 有 {available} {unit}颜色待确认。这 {amount} {unit}{color}要如何处理？{options}。分配不改变总数，追加会增加数量，替换会重设该款。可回复取消。"
                if amount <= available
                else f"{sku} 仅有 {available} {unit}待分配，无法分配 {amount} {unit}。请选{options}，或取消。"
            )
            return previous
        if allocate:
            if not unassigned or not colors or amount > unassigned["quantity"]:
                ctx["_clarify"] = "请确认待分配数量、单位和颜色，不能超过未选色数量。"
                return previous
            result.remove(unassigned)
            remaining = unassigned["quantity"] - amount
            if remaining:
                result.append(
                    {
                        **unassigned,
                        "quantity": remaining,
                        "source": mid,
                        "calculation": f"{unassigned['quantity']} − {amount}",
                    }
                )
        if replace and (colors or len(same) == 1):
            color_scoped = (
                bool(colors)
                and decision is None
                and len(same) > 1
                and not re.search("全部|所有|都换|全改|整体", q)
            )
            if color_scoped:
                result = [
                    x for x in result if not (x["sku"] == sku and x["color"] in colors)
                ]
            else:
                result = [x for x in result if x["sku"] != sku]
                if len(same) == 1:
                    result.append(same[0])
        if not color and sum(x["sku"] == sku for x in result) > 1:
            ctx["_clarify"] = "这款商品有多种颜色，请指定要调整的颜色。"
            return previous
        target = next(
            (x for x in result if x["sku"] == sku and x["color"] == color), None
        )
        add = adding or allocate
        if (
            len(same) == 1
            and not add
            and not re.search("另外|还要|再要", q)
            and len(amounts) == 1
        ):
            target = same[0]
        formula = f"{box_formula} = {amount} {unit}" if box_formula else str(amount)
        if target:
            if add and unit == target["unit"]:
                formula = (
                    f"{target['quantity']} + {box_formula} = "
                    f"{target['quantity'] + amount}"
                    if box_formula
                    else f"{target['quantity']} + {amount}"
                )
                amount += target["quantity"]
            elif add or len(amounts) > 1:
                ctx["_clarify"] = "请确认同款的计量单位和最终数量。"
                return previous
            else:
                formula = f"{target['quantity']} {target['unit']} → {amount}"
                if box_formula:
                    formula += f"（{box_formula}）"
            result.remove(target)
        result.append(
            dict(
                sku=sku,
                color=color,
                quantity=amount,
                unit=unit,
                source=mid,
                confirmation=decision,
                calculation=formula,
                color_source=(
                    mid if colors else (target or {}).get("color_source", mid)
                )
                if color
                else None,
            )
        )
    if len(amounts) == 1 and affected:
        ctx["_change"] = {
            "sku": sku,
            "quantity": change_amount,
            "unit": unit,
            "color": color,
            "source": mid,
            "confirmation": decision,
            "action": "分配"
            if allocate
            else "追加"
            if adding
            else "替换"
            if replace or target
            else "新增",
        }
    return result


def summarize(ctx, old, ids, mid):
    selected = [x for x in ctx.get("_items", []) if x["sku"] in ids]
    if len(selected) == 1:
        ctx.pop("color", None)
        line = selected[0]
        ctx.update(quantity=line["quantity"], unit=line["unit"])
        if line["color"]:
            ctx["color"] = line["color"]
    elif len(selected) > 1:
        for key in ("color", "quantity", "unit"):
            ctx.pop(key, None)
        if len({x["unit"] for x in selected}) == 1:
            ctx.update(
                quantity=sum(x["quantity"] for x in selected), unit=selected[0]["unit"]
            )
    sources = old.get("_sources", {}).copy()
    for key in (
        "quantity",
        "color",
        "customization",
        "expected_delivery",
        "product_skus",
    ):
        if not ctx.get(key):
            sources.pop(key, None)
        elif ctx[key] != old.get(key):
            sources[key] = mid
    ctx["_sources"] = sources
    if selected:
        sources.pop("quantity", None)
        sources.pop("color", None)
        if len(selected) == 1:
            sources["quantity"] = selected[0]["source"]
            if selected[0]["color"]:
                sources["color"] = (
                    selected[0].get("color_source") or selected[0]["source"]
                )
    return ctx


def apply_split(old, pending, mid, direct=False):
    clean = {
        k: v for k, v in old.items() if k not in ("_pending", "_clarify", "_change")
    }
    items = list(clean.get("_items", []))
    sku = pending["sku"]
    source_color = pending.get("from_color")
    target = pending["color"]
    moved = pending["quantity"]
    source_index = next(
        (
            index
            for index, line in enumerate(items)
            if line["sku"] == sku and line.get("color") == source_color
        ),
        None,
    )
    if source_index is None or items[source_index]["quantity"] < moved:
        clean["_reply_only"] = True
        return clean, "采购明细已变化，本次调整未执行，请重新说明。"
    source = items[source_index]
    total = source["quantity"]
    remaining = total - moved
    confirmation = None if direct else mid
    if remaining:
        items[source_index] = {
            **source,
            "quantity": remaining,
            "calculation": f"{total} − {moved}",
            "confirmation": confirmation,
        }
    else:
        items.pop(source_index)
    target_index = next(
        (
            index
            for index, line in enumerate(items)
            if line["sku"] == sku and line.get("color") == target
        ),
        None,
    )
    if target_index is None:
        items.append(
            {
                "sku": sku,
                "color": target,
                "quantity": moved,
                "unit": pending["unit"],
                "source": pending["source"],
                "confirmation": confirmation,
                "calculation": (
                    f"{source_color or '颜色待确认'} {total} {pending['unit']} − "
                    f"{moved} {pending['unit']} → {target}"
                ),
                "color_source": pending["source"],
            }
        )
    else:
        existing = items[target_index]
        items[target_index] = {
            **existing,
            "quantity": existing["quantity"] + moved,
            "calculation": f"{existing['quantity']} + {moved}",
            "source": pending["source"],
            "confirmation": confirmation,
        }
    clean["_items"] = items
    clean["product_skus"] = [sku]
    clean["_change"] = {
        "sku": sku,
        "quantity": moved,
        "unit": pending["unit"],
        "color": target,
        "action": pending.get("action", "拆分"),
        "source": pending["source"],
        "confirmation": confirmation,
    }
    clean["_reply_only"] = True
    summarize(clean, old, [sku], mid)
    breakdown = "、".join(
        f"{line.get('color') or '颜色待确认'} {line['quantity']} {line['unit']}"
        for line in items
        if line["sku"] == sku
    )
    totals = {}
    for line in items:
        if line["sku"] == sku:
            totals[line["unit"]] = totals.get(line["unit"], 0) + line["quantity"]
    totals_text = "、".join(f"{amount} {unit}" for unit, amount in totals.items())
    return clean, f"已调整：{sku} {breakdown}；该款合计 {totals_text}，总数量不变。"
