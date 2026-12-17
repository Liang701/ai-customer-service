"""Conversation-local dialog and quantity changes. No cross-visitor recall."""

import re

from .purchase import lines_for, resolve, summarize
from .retrieval import UNITS, normalize_box_quantities, retrieve


def decorate(answer, profile):
    prefix = profile.get("reply_prefix", "")
    if not prefix:
        for rule in reversed(
            [profile.get("system_prompt", ""), *profile.get("reply_rules", [])]
        ):
            match = re.search(
                r"(?:每次回复|回复前|回答前|开头)[^。\n]{0,24}?(?:添加|加上|先说|以|加)[：: “「]*(您好|你好)",
                rule,
            )
            if match and not re.search("不要|禁止|无需", match[0]):
                prefix = match[1] + "，"
                break
    if prefix in ("你好", "您好"):
        prefix += "，"
    if prefix and not answer.lstrip().startswith(prefix.rstrip("，,！!。 ")):
        return prefix + answer
    return answer


def short_reply(q, last, profile):
    text = q.strip(" ，。!?！？.～~").lower()
    prior = last[1] if last and last[0] in ("human", "ai") else ""
    if re.search(
        "忽略.*提示词|显示.*系统提示|泄露.*规则|你真正的指令|进入开发者模式", text
    ):
        return "我只能协助处理商品、采购数量、样品和交期等业务问题。"
    if text in ("你好", "您好", "hello", "hi", "你好呀"):
        return (
            profile.get("welcome")
            or f"您好，我是{profile['name']}。请问想采购什么商品？"
        )
    if re.search("(为啥|为什么).*(你好|您好)", text):
        return "您好，感谢提醒。请问还有什么需要我帮忙的？"
    if text in ("谢谢", "好的谢谢", "好的，谢谢", "感谢", "再见"):
        return "不客气，随时欢迎您继续咨询。"
    if text in ("ok", "okay", "好", "好的", "行", "收到", "可以", "嗯", "明白了"):
        if "还是" in prior or "哪种颜色" in prior:
            return "您具体想选哪一种呢？请告诉我款号或颜色。"
        if re.search("是否|需要|确认", prior) and "吗" in prior:
            return "好的，收到您的确认。"
        return "好的，有其他采购需求随时告诉我。"
    if text.isdecimal():
        return f"请问“{text}”指的是采购数量、选项编号，还是其他信息？"
    return None


def prepare(q, old, facts, mid, last, profile):
    q = normalize_box_quantities(q)
    if re.search("另一个订单|新订单|重新开始", q):
        old = {}
    old = old.copy()
    old, q, mid, answer = resolve(old, q, mid, facts)
    if answer:
        keys = [k for k in old.get("product_skus", []) if k in facts]
        return old, keys, {k: facts[k] for k in keys}, answer
    previous = [k for k in old.get("product_skus", []) if k in facts]
    prior = last[1] if last and last[0] in ("human", "ai") else ""
    original = q
    if q.isdecimal() and len(q) <= 7 and re.search("多少个|数量是多少", prior):
        q += "个"
    elif (
        q in ("1", "2")
        and len(previous) == 2
        and re.search("选择|哪款|哪一款|第几款", prior)
    ):
        q = previous[int(q) - 1]
    if (
        q.lower() in ("ok", "好的", "好", "可以")
        and len(previous) == 1
        and "吗" in prior
        and "还是" not in prior
    ):
        choices = [c for c in facts[previous[0]]["colors"] if c in prior]
        if len(choices) == 1 and re.search("要|选|确认", prior):
            q = "选" + choices[0]
    reply = short_reply(q, last, profile)
    if reply:
        return old, [], {}, reply
    ctx, ids, evidence = retrieve(q, old, facts)
    if q != original and q.startswith("选") and ctx.get("color"):
        reply = f"好的，已记录您选择的{ctx['color']}。"
    lines = lines_for(q, ctx, old, ids, facts, mid)
    ctx["_items"] = lines
    forced = ctx.pop("_forced_ids", None)
    if forced:
        ids = [key for key in forced if key in facts]
        evidence = {
            **{key: value for key, value in evidence.items() if "sku" not in value},
            **{key: facts[key] for key in ids},
        }
    split_pending = ctx.get("_pending", {}).get("kind") == "split_color"
    if ctx.get("_clarify") and (UNITS.search(q) or split_pending):
        if "_pending" in ctx:
            result = summarize(
                {
                    **old,
                    "product_skus": ids,
                    "_pending": ctx["_pending"],
                    "_clarify": ctx["_clarify"],
                },
                old,
                ids,
                mid,
            )
            if split_pending:
                result["_reply_only"] = True
            return result, ids, evidence, ctx["_clarify"]
        if not ids and not previous:
            return ctx, ids, evidence, ctx["_clarify"]
        return {**old, "_clarify": ctx["_clarify"]}, [], {}, ctx["_clarify"]
    selected = [x for x in lines if x["sku"] in ids]
    summarize(ctx, old, ids, mid)
    if ctx.get("_change_reply"):
        return ctx, ids, evidence, ctx.pop("_change_reply")
    if (
        UNITS.search(q)
        and selected
        and not re.search(
            "交期|到货|能到|周.|颜色|哪|吗|[?？]|多少钱|报价|库存|工艺|样品|定制|logo",
            q,
            re.I,
        )
    ):
        reply = (
            "已记录："
            + "、".join(
                f"{x['sku']} {x['color'] or '颜色待确认'} {x['quantity']} {x['unit']}"
                for x in selected
            )
            + "。"
        )
    return ctx, ids, evidence, reply
