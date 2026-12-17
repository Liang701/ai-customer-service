"""Operator-only simulation and redacted model traces."""

import time
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from .db import query, rows, tx
from .domain import ConversationError, Operator, State
from .repository import get

router = APIRouter(prefix="/api/v1/admin", tags=["模型诊断"])
Scenario = Literal["timeout", "empty", "timeout_once", "empty_once", "normal"]


class Simulation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Scenario | None


class Trace(BaseModel):
    request_id: str
    conversation_id: str
    attempt: int
    duration_ms: int
    result: str
    scenario: str | None
    created: float | None
    outcome: str | None


class Report(BaseModel):
    items: list[Trace]
    total: int
    scenario: Scenario | None
    expires: float | None


@router.put("/conversations/{cid}/simulation")
async def configure(cid: str, body: Simulation) -> Simulation:
    with tx(True) as db:
        chat = get(db, cid, Operator.ADMIN)
        if (
            chat["customer_deleted_at"]
            or body.scenario
            and (chat["status"] != State.AI or chat["active_request_id"])
        ):
            raise ConversationError("STATE_CONFLICT", "请在 AI 空闲时设置模拟")
        query(
            db,
            "UPDATE conversations SET simulation=:s,expires=:e WHERE id=:c",
            c=cid,
            s=body.scenario,
            e=time.time() + 300 if body.scenario else None,
        )
    return body


@router.get("/calls")
async def calls(
    conversation_id: str | None = None,
    request_id: str | None = Query(None, pattern="^[0-9a-f]{32}$"),
    errors_only: bool = False,
    page: int = Query(1, ge=1, le=1000000),
) -> Report:
    clauses = []
    args = {}
    if conversation_id:
        clauses.append("conversation_id=:cid")
        args["cid"] = conversation_id
    if request_id:
        clauses.append("request_id=:rid")
        args["rid"] = request_id
    if errors_only:
        clauses.append(
            "(result!='success' OR outcome IN ('discarded','interrupted','stale'))"
        )
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    scenario = expires = None
    with tx() as db:
        if conversation_id:
            chat = get(db, conversation_id, Operator.ADMIN)
            if (chat["expires"] or 0) > time.time():
                scenario, expires = chat["simulation"], chat["expires"]
        total = query(
            db, "SELECT count(*) FROM llm_call_logs" + where, **args
        ).scalar_one()
        items = rows(
            db,
            "SELECT request_id,conversation_id,attempt,duration_ms,result,scenario,created,outcome FROM llm_call_logs"
            + where
            + " ORDER BY created DESC,rowid DESC LIMIT 20 OFFSET :offset",
            offset=(page - 1) * 20,
            **args,
        )
    return Report(items=items, total=total, scenario=scenario, expires=expires)


@router.get("/usage")
async def usage() -> dict:
    with tx() as db:
        calls = query(
            db,
            "SELECT count(*) FROM llm_call_logs WHERE created >= :t",
            t=time.time() - 86400,
        ).scalar_one()
        failures = query(
            db,
            "SELECT count(*) FROM llm_call_logs WHERE created >= :t AND result!='success'",
            t=time.time() - 86400,
        ).scalar_one()
        conversations = query(
            db,
            "SELECT count(DISTINCT conversation_id) FROM llm_call_logs WHERE created >= :t",
            t=time.time() - 86400,
        ).scalar_one()
    return {
        "window": "24h",
        "calls": calls,
        "failures": failures,
        "conversations": conversations,
        "daily_limit": 100,
    }
