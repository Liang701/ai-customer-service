"""Frozen retrieval baseline from v0.2.0."""

import re


def retrieve(question: str, context: dict, facts: dict) -> tuple[dict, list[str], dict]:
    ctx = context.copy()
    products = [p for p in facts.values() if "sku" in p]
    matches = [
        p
        for p in products
        if re.search(
            r"(?<![A-Za-z0-9_-])" + re.escape(p["sku"]) + r"(?![A-Za-z0-9_-])",
            question,
            re.I,
        )
        or p["name"] in question
    ]
    if not matches:
        for term in (
            "帆布",
            "保温杯",
            "水杯",
            "笔记本",
            "文具袋",
            "购物袋",
            "行李牌",
            "洗漱包",
            "收纳袋",
        ):
            if term in question:
                matches = [p for p in products if term in p["name"]]
                break
    if "拉链" in question and matches:
        wanted = (
            "无拉链" if re.search("无拉链|不带拉链|没有拉链", question) else "带拉链"
        )
        matches = [p for p in matches if wanted in p["description"]]
    if matches:
        ctx["product_skus"] = [p["sku"] for p in matches]
    quantity = re.search(r"(\d+)\s*(?:个|件|本|套|只)", question)
    if quantity:
        ctx["quantity"] = int(quantity[1])
    day = re.search("周[一二三四五六日天]", question)
    if day:
        ctx["expected_delivery"] = day[0]
    ids = [k for k in ctx.get("product_skus", []) if k in facts and "sku" in facts[k]]
    if "product_skus" in ctx:
        ctx["product_skus"] = ids
    evidence = {k: facts[k] for k in ids}
    evidence.update({k: v for k, v in facts.items() if "title" in v or k == "company"})
    for key, faq in facts.items():
        if "question" in faq and faq["question"].rstrip("？?") in question:
            evidence[key] = faq
            evidence.update({r: facts[r] for r in faq["references"]})
    return ctx, ids, evidence
