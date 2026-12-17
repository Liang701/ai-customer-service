"""Hybrid retrieval over the current turn's active, version-checked records."""

import re

from .lexical import bm25, document, normalize, terms

INTENTS = {
    "P01": "起订|门槛|最低|货值|满额|最少买|合并计算",
    "P02": r"装箱|拆箱|零散|整箱|(?<![0-9])1\s*箱|一箱|包装",
    "P03": "样品.*(?:资料|信息|提供|流程|怎么申请)|申请样品|寄样",
    "P04": "样品|样费|样价|打样|服务费",
    "P05": "报价|价格|单价|多少钱|库存|现货|有货|能发",
    "P06": "定制|图稿|印刷|图案|logo|工艺|印字|印标",
    "P07": "到货|能到|交期|送到|几天|多久|周[一二三四五六日天]|发货|能发|交付",
    "P08": "运费|运输|海运|空运|快递|税费",
    "P09": "订单.*[改变]|下单后|改订单|变更订单|修改订单",
    "P10": "破损|售后|退款|赔偿|补发|错发|损坏|缺件",
    "P11": "客服时间|工作时间|人工.*(?:几点|时间|上班)|营业时间",
    "P12": "认证|证书|检测报告|质检|特殊要求",
}
GROUPS = (
    ("文具袋", "文具袋"),
    ("帆布袋|帆布包|帆布手提袋|帆布", "帆布"),
    ("购物袋", "购物袋"),
    ("保温杯", "保温杯"),
    ("杯子|水杯|饮杯|水壶", "杯"),
    ("笔记本|本子|横线本|空白本", "笔记本"),
    ("行李牌", "行李牌"),
    ("洗漱包", "洗漱包"),
    ("收纳袋", "收纳袋"),
)
SKU = re.compile(r"(?<![a-z0-9_-])[a-z]+[-_]?\d{3,}(?![a-z0-9_-])")
UNITS = re.compile(r"(?<![a-z0-9_-])(\d{1,7})\s*(个|件|本|套|只|支|份|箱)")
DELIVERY = re.compile(r"(?:下|本)?周[一二三四五六日天]|\d{1,2}月\d{1,2}[号日]")
CN_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
CN_BOX = re.compile(r"(?<![第这那哪每])([零一二两三四五六七八九十百千]{1,8})\s*箱")
PER_BOX = re.compile(r"每\s*[0-9零一二两三四五六七八九十百千]*\s*箱")
ONE_BOX = re.compile(r"(?<![0-9第])(?:一|1)\s*箱")
BOX_QUESTION = re.compile(
    r"[?？]|吗|多少|几个|几件|怎么|如何|是否|能否|可不可以|能不能|是不是|必须"
)


def chinese_number(text: str) -> int:
    total = 0
    current = 0
    for char in text:
        if char in CN_DIGITS:
            current = CN_DIGITS[char]
        else:
            total += (current or 1) * CN_UNITS[char]
            current = 0
    return total + current


def normalize_box_quantities(q: str) -> str:
    """Normalize Chinese box counts to digits so downstream parsing is shared."""

    def replace(match: re.Match) -> str:
        return f" {chinese_number(match[1])}箱"

    return CN_BOX.sub(replace, q)


def packing_guard(q: str, ids: list[str]) -> bool:
    if re.search(r"装箱|至少买", q) or PER_BOX.search(q):
        return True
    if ONE_BOX.search(q):
        return not ids or bool(BOX_QUESTION.search(q))
    return False


def product_ids(q: str, previous: list[str], products: dict, scores: dict) -> list[str]:
    exact = [
        k
        for k in products
        if re.search(
            r"(?<![a-z0-9_-])" + re.escape(normalize(k)) + r"(?![a-z0-9_-])", q
        )
    ]
    if exact or SKU.search(q):
        return sorted(exact, key=lambda k: q.index(normalize(k)))
    for ordinal, idx in (("第一款|前者", 0), ("第二款|后者", 1)):
        if re.search(ordinal, q) and len(previous) > idx:
            return [previous[idx]]
    names = [k for k, p in products.items() if normalize(p["name"]) in q]
    group = next((g for pattern, g in GROUPS if re.search(pattern, q)), None)
    names = [
        k
        for k in names
        if not any(
            products[k]["name"] in products[other]["name"]
            and q.count(normalize(products[k]["name"])) == 1
            for other in names
            if other != k
        )
    ]
    pool = names or [k for k, p in products.items() if group and group in p["name"]]
    if (
        not pool
        and previous
        and not group
        and any(c in q for k in previous for c in products[k]["colors"])
    ):
        pool = previous
    if not pool and re.search("有哪些商品|推荐.{0,3}礼品|有什么产品", q):
        return list({p["category"]: k for k, p in products.items()}.values())[:6]
    if not pool:
        # Do not infer a product from generic policy nouns such as "信息".
        if any(re.search(pattern, q) for pattern in INTENTS.values()):
            return previous
        # Follow-ups take precedence over incidental overlap with another SKU.
        if previous and re.search(
            "这款|那款|改成|改为|上面|其中|它们|这两款|这两个", q
        ):
            pool = previous
        else:
            pool = [k for k in scores if k in products and scores[k] >= 1.7]
            if not pool:
                return previous if not group else []
    if "拉链" in q:
        negative = bool(re.search("无拉链|不带拉链|没(?:有)?拉链|不要拉链", q))
        pool = [
            k
            for k in pool
            if "拉链" in document(products[k])
            and bool(re.search("无拉链|不带拉链|没有拉链", products[k]["description"]))
            == negative
        ]
    if not pool:
        return []
    # Keep products that cover the most explicit attribute tokens in this group.
    if len(pool) > 1 and not names and not re.search("比较|对比|区别", q):
        attributes = set(terms(UNITS.sub(" ", q)))
        cover = {
            k: len(attributes.intersection(terms(document(products[k])))) for k in pool
        }
        pool = [k for k in pool if cover[k] == max(cover.values())]
    # Explicit comparison or a broad category question should keep both candidates.
    ranked = sorted(pool, key=lambda k: -scores.get(k, 0))
    top = scores.get(ranked[0], 0)
    if names or re.search("比较|对比|区别|哪几款|有哪些款", q):
        return ranked[:5]
    return [k for k in ranked if scores.get(k, 0) >= top * 0.65][:4]


def retrieve(question: str, context: dict, facts: dict) -> tuple[dict, list[str], dict]:
    q = normalize(question)
    ctx = context.copy()
    products = {k: v for k, v in facts.items() if "sku" in v}
    policies = {k: v for k, v in facts.items() if "title" in v}
    previous = [k for k in ctx.get("product_skus", []) if k in products]
    scores = bm25(UNITS.sub(" ", q), facts)
    ids = product_ids(q, previous, products, scores)
    if not ids and ctx.get("product_skus"):
        for field in (
            "color",
            "customization",
            "quantity",
            "unit",
            "expected_delivery",
            "policy_topic",
        ):
            ctx.pop(field, None)
    if (
        previous
        and ids
        and not set(previous).intersection(ids)
        and not re.search("也要|同样|还是|数量不变", q)
    ):
        for key in ("quantity", "unit", "expected_delivery", "color", "customization"):
            ctx.pop(key, None)
    if ids or previous or "product_skus" in ctx:
        ctx["product_skus"] = ids
    quantity = UNITS.search(q)
    if quantity and not packing_guard(q, ids):
        ctx["quantity"] = int(quantity[1])
        ctx["unit"] = quantity[2]
    if ids:
        colors = {c for k in ids for c in products[k]["colors"]}
        selected = [
            c
            for c in colors
            if c in q and not any(c in d and d in q and d != c for d in colors)
        ]
        if len(selected) == 1 and not re.search("有没有|是否|有货|能否|吗|不要", q):
            ctx["color"] = selected[0]
        if ctx.get("color") not in colors:
            ctx.pop("color", None)
        if re.search("需要|想要|我要|印上|加上|做个", q):
            for craft in ["logo", "刺绣", "激光雕刻", "单色丝印", "热转印", "压印"]:
                if craft in q:
                    ctx["customization"] = craft.upper()
    day = DELIVERY.search(q)
    if day:
        ctx["expected_delivery"] = day[0]
    matched = [
        k
        for k, p in policies.items()
        if normalize(p["title"]) in q
        or re.search(
            r"(?<![a-z0-9_-])" + re.escape(normalize(k)) + r"(?![a-z0-9_-])", q
        )
    ]
    matched.extend(
        k for k, pattern in INTENTS.items() if k in policies and re.search(pattern, q)
    )
    if (
        (not matched or matched == ["P05"])
        and ctx.get("policy_topic") in ("P03", "P04")
        and ids == previous
        and re.search(
            r"费用|收费|怎么算|多少钱|另计|计费|收几次|收多少|"
            r"分开|分别|分两次|单独|合并|一起|同一份|分[成作]?[两二三四五\d]+份",
            q,
        )
        and "P04" in policies
        and not re.search("报价|库存|单价", q)
    ):
        matched = ["P04"]
    if "P04" in matched and not re.search("报价|库存|现货", q):
        matched = [k for k in matched if k != "P05"]
    if matched:
        ctx["policy_topic"] = matched[0]
    elif ids != previous:
        ctx.pop("policy_topic", None)
    evidence = {k: facts[k] for k in ids + matched}
    if "company" in facts and re.search("公司|你们|业务|介绍一下", q):
        evidence["company"] = facts["company"]

    # Expand only eligible FAQ edges. Similar examples are hints, not literal answers.
    tokens = set(terms(q))
    for key in scores:
        faq = facts[key]
        if "question" not in faq:
            continue
        original = normalize(faq["question"]).rstrip("?")
        overlap = tokens.intersection(terms(original))
        exact = original == q.rstrip("?")
        if not exact and (len(overlap) < 3 or len(overlap) / max(len(tokens), 1) < 0.5):
            continue
        refs = faq["references"]
        if not all(k in facts for k in refs):
            continue
        linked = [k for k in refs if k in products]
        if linked and ids and not set(ids).intersection(linked):
            continue
        if not exact and (SKU.search(q) or re.search(r"\d", original)):
            continue
        evidence[key] = faq
        evidence.update({ref: facts[ref] for ref in refs})
        if not ids and linked and exact:
            ids = linked
            ctx["product_skus"] = ids
        break
    if not matched and not ids:
        for key in [
            k
            for k in scores
            if k in policies
            and scores[k] >= 2.5
            and len(tokens.intersection(terms(document(policies[k])))) >= 2
        ][:2]:
            evidence[key] = facts[key]
    if (
        not ids
        and not matched
        and not SKU.search(q)
        and not any("question" in item for item in evidence.values())
        and "P12" in policies
    ):
        evidence["P12"] = policies["P12"]
    return ctx, ids, evidence
