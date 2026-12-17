"""Bounded model gateway. Provider lifetime is one customer turn."""

import asyncio
import re
import time
from collections.abc import Callable

from .db import query, tx
from .memory import decorate
from .providers import MockProvider, ProviderError, build_provider
from .settings import ModelSettings

MODEL_SLOTS = asyncio.Semaphore(5)
STATE_CLAIM = re.compile(
    r"已(?:经)?(?:"
    r"(?:按|把|将|为|帮|给)[^。；;\n]{0,60}"
    r"(?:调整|修改|更改|变更|增加|追加|替换|分配|更新|新增|删除|移除|取消|改色|拆分|记录|设置|设为|改为|换成|安排|执行)"
    r"|(?:修改|调整|更改|变更|增加|追加|替换|分配|更新|新增|删除|移除|取消|改色|拆分|记录|设置|设为|改为|换成|安排|执行)"
    r"|完成[^。；;\n]{0,10}(?:修改|调整|更改|变更|替换|分配|删除|移除|拆分|改色)"
    r")"
)


def claims_state_change(answer: str) -> bool:
    return bool(STATE_CLAIM.search(answer))


def unsupported_claim(answer: str, facts: dict) -> bool:
    """Reject common explicit commitments and SKUs absent from this turn."""
    assertions = re.sub(
        r"(不能|无法|不|没法|难以)(?:保证|确保|承诺|确定|一定|肯定)", "", answer
    )
    if re.search(
        r"(保证|肯定|一定|确保|承诺|包准|准时|可以在|一定能).{0,10}(送达|到货|发货|到达|能到)|(?:库存充足|现货充足|保证有货|有现货可发)|(?:单价|报价)(?:为|是|仅需|只需|[:：])?\s*[$￥]?\d",
        assertions,
    ):
        return True
    products = {k.upper() for k, item in facts.items() if "sku" in item}
    return any(
        code.upper() not in products
        for code in re.findall(
            r"(?<![A-Za-z0-9])[BCNT]\d{3}(?![A-Za-z0-9])", answer, re.I
        )
    )


async def run(
    cid: str, rid: str, payload: dict, valid: Callable[[], bool]
) -> tuple[str, list[str]]:
    fallback = ("智能客服暂时不可用，请稍后再试或转人工。", [])
    scenario = payload.get("simulation")
    provider = None
    timeout, budget = 0.3, 2.0
    if scenario:
        provider = MockProvider(scenario)
    else:
        try:
            settings = ModelSettings.load()
            timeout, budget = settings.timeout, settings.budget
            provider = build_provider(settings)
            if settings.provider == "mock":
                scenario = (
                    settings.scenario
                    if settings.scenario
                    in ("normal", "timeout", "empty", "timeout_once", "empty_once")
                    else "unknown"
                )
        except ValueError:
            pass
    deadline = time.monotonic() + budget
    for attempt in (1, 2):
        start = time.monotonic()
        claim_rejected = False
        if not valid() or start >= deadline:
            break
        try:
            if provider is None:
                raise ProviderError("configuration")
            async with MODEL_SLOTS:
                answer, refs = await asyncio.wait_for(
                    provider.generate(payload), min(timeout, deadline - start)
                )
            if isinstance(answer, str) and answer.strip():
                answer = decorate(answer, payload["profile"])
            if not isinstance(refs, list) or not all(
                isinstance(k, str) and k in payload["facts"] for k in refs
            ):
                status = "invalid_citation"
            elif not isinstance(answer, str) or not answer.strip():
                status = "empty"
            elif unsupported_claim(answer, payload["facts"]):
                status = "unsupported_claim"
            elif not payload.get("state_changed") and claims_state_change(answer):
                status = "unsupported_claim"
                claim_rejected = True
            else:
                status = "success"
        except TimeoutError:
            status = "timeout"
        except ProviderError as exc:
            code = str(exc)
            status = (
                code
                if code in ("configuration", "connection", "upstream", "invalid_format")
                or re.fullmatch(r"http_[45]\d{2}", code)
                else "provider_error"
            )
        except ValueError:
            status = "format_or_configuration"
        except Exception:
            status = "provider_error"
        retry = (
            status in ("timeout", "empty", "upstream", "connection")
            and attempt == 1
            and time.monotonic() + 0.5 < deadline
            and valid()
        )
        with tx(True) as db:
            query(
                db,
                "INSERT INTO llm_call_logs(request_id,attempt,duration_ms,result,conversation_id,created,scenario,outcome) VALUES(:r,:n,:ms,:s,:c,:t,:mode,:outcome)",
                t=time.time(),
                mode=scenario,
                outcome="retry" if retry else "pending",
                r=rid,
                n=attempt,
                ms=int((time.monotonic() - start) * 1000),
                s=status,
                c=cid,
            )
        if status == "success":
            choices = payload.get("pending_choices")
            if choices and (
                not all(word in answer for word in choices)
                or claims_state_change(answer)
            ):
                return decorate(payload["dialog_reply"], payload["profile"]), []
            return answer, list(dict.fromkeys(refs))
        if status in ("invalid_citation", "unsupported_claim"):
            if claim_rejected:
                return "我还没有修改采购明细。请补充要调整的款号、颜色和数量。", []
            return "该问题需要人工核实。", []
        if not retry:
            break
        await asyncio.sleep(0.5)
    return fallback
