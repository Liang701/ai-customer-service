"""Run python -m backend.experiments.compare from the repository root."""

import json
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

from ..lexical import bm25
from ..retrieval import retrieve
from .legacy import retrieve as legacy

BASE = Path(__file__).parent
ROOT = BASE.parents[1]


def dataset():
    data = json.loads((ROOT / "data/data.json").read_text("utf8"))
    return {
        "company": data["company"],
        **{
            p.get("sku") or p.get("id"): p
            for group in ("products", "policies", "faqs")
            for p in data[group]
        },
    }


def lexical(q, ctx, facts):
    keys = list(bm25(q, facts))[:4]
    return {}, [k for k in keys if "sku" in facts[k]], {k: facts[k] for k in keys}


def compare():
    facts = dataset()
    cases = json.loads((BASE / "cases.json").read_text("utf8"))
    detail = []
    summary = []
    for name, search in [
        ("V0.2", legacy),
        ("BM25 Top 4", lexical),
        ("混合检索", retrieve),
    ]:
        sizes = []
        times = []
        hits = 0
        for q, expected, required, previous in cases:
            ctx = {"product_skus": previous.split()}
            for _ in range(15):
                start = perf_counter_ns()
                _, ids, evidence = search(q, ctx, facts)
                times.append((perf_counter_ns() - start) / 1000000)
            sizes.append(len(json.dumps(evidence, ensure_ascii=False)))
            passed = (
                set(ids) == set(expected.split())
                and set(required.split()) <= evidence.keys()
            )
            hits += int(passed)
            detail.append(
                f"|{name}|{q}|{expected or '—'}|{required or '—'}|{' '.join(ids) or '—'}|{' '.join(evidence) or '—'}|{'通过' if passed else '偏差'}|"
            )
        summary.append(
            f"|{name}|{hits}/{len(cases)}|{mean(sizes):.0f}|{median(times):.3f}|"
        )
    return "\n".join(
        [
            "# 检索对比实验 · V0.3",
            "",
            "运行 python -m backend.experiments.compare，使用仓库原始 data/data.json 和 cases.json。每例重复 15 次，耗时包括分词和排序，不含数据库读写、模型和网络。资料长度按 JSON 字符数统计，不等于模型 token 数。",
            "",
            "V0.2 使用冻结的原检索函数。纯 BM25 在相同资料上取分数最高的四条非零记录，混合方案增加结构过滤、上轮款号、规则路由和 FAQ 引用。通过条件为候选款号集合完全相等并包含所有必需依据，允许附加依据。无指定款号时要求候选为空。第二例上轮为 B203，未知款号例上轮为 C101。",
            "",
            "|方案|通过|平均资料字符|中位耗时 ms|",
            "|---|---:|---:|---:|",
            *summary,
            "",
            "## 影响实现的发现",
            "",
            "第一轮混合检索通过 22/24。茶隔只存在于 C102，但保温杯这个共用名称也召回了 C101；询问样品信息时，信息二字误召回有信息卡的 T401。保留原测试问题与期望，增加同品类属性覆盖比较和规则意图优先判断后重跑，结果见上表。",
            "",
            "纯文本排序不能单独处理否定条件和上一轮款号。当前选择混合方案，先按明确编号或上轮指代定位，再按属性筛选。对比旧版要额外花费分词和打分时间，但能减少无关规则。按请求计算以保证后台修改立即生效。若资料显著增长，再按版本缓存索引。",
            "",
            "",
            "这些是按题目构造的回归样例，不是独立盲测，不能推断真实客户问答准确率。",
            "",
            "|方案|问题|期望款号|必需依据|候选款号|送入模型的资料|结果|",
            "|---|---|---|---|---|---|---|",
            *detail,
            "",
        ]
    )


if __name__ == "__main__":
    (ROOT / "docs/12-RETRIEVAL-EXPERIMENT.md").write_text(compare(), encoding="utf8")
