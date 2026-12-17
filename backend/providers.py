import asyncio
import json
import re
from typing import Protocol

from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI

from .prompt import messages
from .settings import ModelSettings


class Provider(Protocol):
    async def generate(self, payload: dict) -> tuple[str, list[str]]: ...


class ProviderError(Exception):
    pass


def mock(q: str, ctx: dict, ids: list[str], facts: dict) -> tuple[str, list[str]]:
    for key, item in facts.items():
        if "answer" in item and q.strip().rstrip("?？") == item["question"].rstrip(
            "?？"
        ):
            return item["answer"], [key, *item["references"]]
    if "company" in facts and ("公司" in q or "你们是谁" in q):
        return facts["company"]["name"] + "，" + facts["company"]["business"], [
            "company"
        ]
    subject = "、".join(ids)
    if ctx.get("quantity"):
        subject += f" {ctx['quantity']} {ctx.get('unit', '个')}"
    if "P07" in facts and re.search(
        "到货|能到|交期|送到|多久|几天|周[一二三四五六日天]|发货", q
    ):
        return subject + " 的交期需人工核实。" + facts["P07"]["content"], ids + ["P07"]
    if (
        ids
        and "P06" in facts
        and re.search("工艺|定制|印刷|图案|logo|印字|印标", q, re.I)
    ):
        options = "；".join(
            f"{sku} 的常规工艺为{facts[sku]['customization']}" for sku in ids
        )
        return options + "。" + facts["P06"]["content"], [*ids, "P06"]
    policies = [k for k, v in facts.items() if "title" in v]
    if policies and (not ids or ctx.get("policy_topic") in policies):
        selected = policies[:2]
        return "\n".join(facts[k]["content"] for k in selected), selected
    if ids:
        return (
            "\n".join(
                f"{k} {facts[k]['name']}（{facts[k]['spec']}），可选{'、'.join(facts[k]['colors'])}。{facts[k]['description']} 材质：{facts[k]['material']}，常规工艺：{facts[k]['customization']}，包装：{facts[k]['packing']}。"
                for k in ids
            ),
            ids,
        )
    return "请补充想了解的商品名称、款号或采购要求，我再帮您核实。", []


class MockProvider:
    def __init__(self, mode: str):
        self.mode = mode
        self.attempt = 0

    async def generate(self, payload: dict) -> tuple[str, list[str]]:
        self.attempt += 1
        scenario = self.mode.removesuffix("_once") if self.attempt == 1 else self.mode
        if scenario == "timeout":
            await asyncio.sleep(60)
        if scenario == "empty":
            return "", []
        if payload.get("dialog_reply"):
            return payload["dialog_reply"], []
        if re.search("你是谁|你的名字|你叫什么", payload["question"]):
            profile = payload["profile"]
            return f"我是{profile['name']}，{profile['role']}。", []
        return mock(*(payload[k] for k in ("question", "context", "ids", "facts")))


class CompatibleProvider:
    def __init__(self, settings: ModelSettings):
        self.settings = settings

    async def generate(self, payload: dict) -> tuple[str, list[str]]:
        cfg = self.settings
        if cfg.provider != "openai" or not all((cfg.api_key, cfg.model, cfg.base_url)):
            raise ProviderError("configuration")
        options = {}
        if cfg.base_url.rstrip("/") == "https://api.deepseek.com":
            options["extra_body"] = {"thinking": {"type": "disabled"}}
            options["response_format"] = {"type": "json_object"}
        try:
            async with AsyncOpenAI(
                api_key=cfg.api_key, base_url=cfg.base_url, max_retries=0
            ) as client:
                result = await client.chat.completions.create(
                    model=cfg.model,
                    messages=messages(payload),
                    max_tokens=400,
                    **options,
                )
        except APITimeoutError:
            raise TimeoutError from None
        except APIStatusError as exc:
            raise ProviderError(
                "upstream" if exc.status_code >= 500 else f"http_{exc.status_code}"
            ) from None
        except APIConnectionError:
            raise ProviderError("connection") from None
        raw = result.choices[0].message.content if result.choices else ""
        if not raw or not raw.strip():
            return "", []
        obj = json.loads(raw)
        if not isinstance(obj, dict) or not {"answer", "citations"} <= obj.keys():
            raise ProviderError("invalid_format")
        return obj["answer"], obj["citations"]


def build_provider(settings: ModelSettings) -> Provider:
    if settings.provider == "mock":
        return MockProvider(settings.scenario)
    return CompatibleProvider(settings)
