import json
from collections import Counter
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from . import catalog as k
from .db import encode, query, tx
from .settings import ROOT

router = APIRouter(prefix="/api/v1/admin", tags=["客服配置与业务资料"])


@router.get("/agent", response_model=k.AgentView)
def read_agent():
    with tx() as db:
        version, profile = query(
            db, "SELECT id,profile FROM agent_configs ORDER BY id DESC LIMIT 1"
        ).one()
        return dict(version=version, **json.loads(profile))


@router.put("/agent", response_model=k.AgentView)
def update_agent(body: k.AgentEdit):
    with tx(True) as db:
        k.check_version(
            {"version": query(db, "SELECT MAX(id) FROM agent_configs").scalar()},
            body.expected_version,
        )
        profile = body.model_dump(exclude={"expected_version"})
        version = query(
            db, "INSERT INTO agent_configs(profile) VALUES(:v)", v=encode(profile)
        ).lastrowid
        return dict(version=version, **profile)


@router.post("/agent/reset", response_model=k.AgentView)
def reset_agent():
    """Restore the checked-in seed profile as a new auditable version."""
    source = json.loads((ROOT / "data/data.json").read_text("utf8"))["agent_profile"]
    source.setdefault("welcome", "")
    source.setdefault("reply_prefix", "")
    with tx(True) as db:
        version = query(
            db,
            "INSERT INTO agent_configs(profile) VALUES(:v)",
            v=encode(source),
        ).lastrowid
    return dict(version=version, **source)


@router.get("/knowledge", response_model=k.Page)
def listing(
    kind: k.Kind | None = None,
    q: str = "",
    status: Literal["active", "disabled", "stale"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    with tx() as db:
        records = k.catalog(db)
    counts = Counter(item["kind"] for item in records.values())
    matches = [
        item
        for key, item in records.items()
        if (not kind or item["kind"] == kind)
        and (not status or item["status"] == status)
        and q.strip().casefold() in (key + " " + encode(item["content"])).casefold()
    ]
    return dict(
        items=matches[(page - 1) * page_size : page * page_size],
        total=len(matches),
        counts=counts,
        page=page,
        page_size=page_size,
    )


@router.get("/knowledge/{key}", response_model=k.Detail)
def detail(key: str):
    with tx() as db:
        return k.lookup(k.catalog(db), key)


@router.post("/knowledge", response_model=k.Detail, status_code=201)
def create(body: k.Item):
    with tx(True) as db:
        return k.save(db, body)


@router.put("/knowledge/{key}", response_model=k.Detail)
def update(key: str, body: k.Edit):
    if key != body.key:
        raise HTTPException(422, "编号不能更改")
    with tx(True) as db:
        return k.save(db, body)


@router.delete("/knowledge/{key}")
def delete(key: str, expected_version: int = Query(ge=1)):
    with tx(True) as db:
        return k.remove(db, key, expected_version)
