import json
import re
import time
import uuid
from fastapi import HTTPException
from .db import tx, query, rows, encode
from . import ai

AI = "AI_ACTIVE"
WAIT = "WAITING_HUMAN"
HUMAN = "HUMAN_ACTIVE"


def get(db, cid, owner):
    found = rows(
        db,
        "SELECT * FROM conversations WHERE id=:c AND (:o IS NULL OR visitor=:o)",
        c=cid,
        o=owner,
    )
    if not found:
        raise HTTPException(404, "会话不存在")
    return found[0]


def view(row):
    return {
        **{k: row[k] for k in ("id", "title", "status", "updated", "version")},
        "context": json.loads(row["context"]),
        "busy": bool(row["active_request_id"]),
    }


def append(db, cid, role, content, client=None, refs=()):
    query(
        db,
        "INSERT INTO messages(conversation_id,role,content,client_id,citations,created) VALUES(:c,:r,:m,:i,:f,:t)",
        c=cid,
        r=role,
        m=content,
        i=client,
        f=encode(refs),
        t=time.time(),
    )
    query(db, "UPDATE conversations SET updated=:t WHERE id=:c", c=cid, t=time.time())


def change(db, row, target):
    allowed = {WAIT: [AI], HUMAN: [AI, WAIT], AI: [HUMAN, WAIT]}
    if row["status"] not in allowed[target]:
        raise HTTPException(409, "会话状态已改变，请刷新")
    query(
        db,
        "UPDATE conversations SET status=:s, version=version+1,active_request_id=NULL WHERE id=:c",
        s=target,
        c=row["id"],
    )
    append(
        db,
        row["id"],
        "system",
        {
            WAIT: "已申请人工服务，请稍候。",
            HUMAN: "人工客服已接入。",
            AI: "已恢复 AI 服务。",
        }[target],
    )


async def send(cid, owner, body):
    rid = uuid.uuid4().hex
    with tx(True) as db:
        row = get(db, cid, owner)
        if query(
            db,
            "SELECT id FROM messages WHERE conversation_id=:c AND client_id=:i",
            c=cid,
            i=body.client_id,
        ).first():
            return
        if owner is None:
            if row["status"] != HUMAN:
                raise HTTPException(409, "请先接管会话")
            append(db, cid, "human", body.content, body.client_id)
            return
        handoff = re.search(
            r"^(?:你好[，, ]*)?(?:请|麻烦|帮我|我要|我想|想要|给我|一下|现在|可以|直接|找|联系|需要|转接|转|\s)*人工(?:客服|服务)?(?:一下|吧|吗|谢谢|[，,。！!？?\s])*$",
            body.content,
        )
        if row["active_request_id"] and not handoff:
            raise HTTPException(409, "上一条消息正在处理")
        append(db, cid, "customer", body.content, body.client_id)
        if row["title"] == "新会话":
            query(
                db,
                "UPDATE conversations SET title=:t WHERE id=:c",
                t=body.content[:24],
                c=cid,
            )
        if row["status"] != AI:
            return
        if handoff:
            change(db, row, WAIT)
            return
        history = rows(
            db,
            "SELECT role,content FROM messages WHERE conversation_id=:c ORDER BY id DESC LIMIT 12 OFFSET 1",
            c=cid,
        )[::-1]
        profile = json.loads(
            query(
                db, "SELECT profile FROM agent_configs WHERE id=:i", i=row["agent_id"]
            ).scalar_one()
        )
        facts = {
            k: json.loads(v)
            for k, v in query(
                db, "SELECT key,content FROM knowledge_items WHERE active=1"
            )
        }
        context, ids, evidence = ai.retrieve(
            body.content, json.loads(row["context"]), facts
        )
        query(
            db,
            "UPDATE conversations SET active_request_id=:r WHERE id=:c",
            c=cid,
            r=rid,
        )

    params = dict(c=cid, v=row["version"], r=rid)
    guard = "id=:c AND version=:v AND status='AI_ACTIVE' AND active_request_id=:r"

    def valid():
        with tx() as db:
            return bool(
                query(
                    db, "SELECT 1 FROM conversations WHERE " + guard, **params
                ).scalar()
            )

    payload = dict(
        profile=profile,
        history=history,
        context=context,
        ids=ids,
        facts=evidence,
        question=body.content,
    )
    answer, refs = await ai.run(cid, rid, payload, valid)
    with tx(True) as db:
        # The conditional update and assistant message must commit together.
        changed = query(
            db,
            "UPDATE conversations SET version=version+1,context=:ctx,active_request_id=NULL WHERE "
            + guard,
            ctx=encode(context),
            **params
        )
        if changed.rowcount:
            append(db, cid, "ai", answer, refs=refs)
