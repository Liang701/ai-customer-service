"""Bounded model gateway. Provider lifetime is one customer turn."""

import asyncio
import time
from collections.abc import Callable

from .db import query, tx
from .providers import ProviderError, build_provider
from .settings import ModelSettings


async def run(
    cid: str, rid: str, payload: dict, valid: Callable[[], bool]
) -> tuple[str, list[str]]:
    fallback = ("智能客服暂时不可用，请稍后再试或转人工。", [])
    try:
        settings = ModelSettings.load()
    except ValueError:
        return fallback
    deadline = time.monotonic() + settings.budget
    provider = build_provider(settings)
    for attempt in (1, 2):
        start = time.monotonic()
        if not valid() or start >= deadline:
            break
        try:
            answer, refs = await asyncio.wait_for(
                provider.generate(payload), min(settings.timeout, deadline - start)
            )
            if not isinstance(refs, list) or not all(
                isinstance(k, str) and k in payload["facts"] for k in refs
            ):
                status = "invalid_citation"
            elif not isinstance(answer, str) or not answer.strip():
                status = "empty"
            else:
                status = "success"
        except TimeoutError:
            status = "timeout"
        except ProviderError as exc:
            status = str(exc)
        except ValueError:
            status = "format_or_configuration"
        except Exception:
            status = "provider_error"
        with tx(True) as db:
            query(
                db,
                "INSERT INTO llm_call_logs VALUES(:r,:n,:ms,:s,:c)",
                r=rid,
                n=attempt,
                ms=int((time.monotonic() - start) * 1000),
                s=status,
                c=cid,
            )
        if status == "success":
            return answer, refs
        if status == "invalid_citation":
            return "该问题需要人工核实。", []
        if (
            status not in ("timeout", "empty", "upstream", "connection")
            or attempt == 2
            or time.monotonic() + 0.5 >= deadline
        ):
            break
        await asyncio.sleep(0.5)
    return fallback
