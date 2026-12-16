import json
from pathlib import Path

import pytest

from .ai import unsupported_claim
from .experiments.compare import dataset
from .retrieval import retrieve

FACTS = dataset()
CASES = json.loads(
    Path(__file__).with_name("experiments").joinpath("cases.json").read_text("utf8")
)


@pytest.mark.parametrize("question,expected,required,previous", CASES)
def test_retrieval(question, expected, required, previous):
    _, ids, hits = retrieve(question, {"product_skus": previous.split()}, FACTS)
    assert set(ids) == set(expected.split())
    assert set(required.split()) <= hits.keys()


@pytest.mark.parametrize(
    "q,expected",
    [
        ("我想找有内袋的帆布包", ["B202"]),
        ("加宽帆布手提袋", ["B203"]),
        ("想比较 c102 和 C101", ["C102", "C101"]),
        ("适合冷饮有刻度的水杯", ["C103"]),
        ("带茶隔的那款有多大", ["C102"]),
        ("A6 空白笔记本", ["N302"]),
        ("C1010", []),
    ],
)
def test_additional_phrasing(q, expected):
    assert retrieve(q, {}, FACTS)[1] == expected


def test_fee_followup():
    ctx, _, _ = retrieve("申请样品需要什么信息", {}, FACTS)
    assert "P04" in retrieve("费用怎么算？", ctx, FACTS)[2]
    assert "P04" not in retrieve("B203多少钱", ctx, FACTS)[2]


def test_guard():
    assert not unsupported_claim("无法保证周五到货，需人工核实。", {})
    assert unsupported_claim("单价为 30 美元", {})
    assert unsupported_claim("请选 B201", {"B203": FACTS["B203"]})


@pytest.mark.parametrize(
    "q", ["如果分开申请呢？", "分两次提交呢", "合并成一份呢", "分别申请要收几次"]
)
def test_split_fee_requires_current_sample_policy(q):
    ctx = {"product_skus": ["C103"], "policy_topic": "P04"}
    assert "P04" in retrieve(q, ctx, FACTS)[2]
    assert (
        "P04" not in retrieve(q, ctx, {k: v for k, v in FACTS.items() if k != "P04"})[2]
    )
    assert (
        "P04"
        not in retrieve(q, {"product_skus": ["C103"], "policy_topic": "P01"}, FACTS)[2]
    )
