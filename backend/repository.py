import json
import time
import uuid

from sqlalchemy.engine import Connection

from .db import encode, query, rows, tx
from .domain import ConversationError, Identity, Operator


def get(db: Connection, cid: str, owner: Identity) -> dict:
    found = rows(
        db,
        "SELECT * FROM conversations WHERE id=:c AND (:staff=1 OR visitor=:o)",
        c=cid,
        staff=owner is Operator.ADMIN,
        o=owner if isinstance(owner, str) else None,
    )
    if not found:
        raise ConversationError("NOT_FOUND", "会话不存在")
    return found[0]


def view(row: dict) -> dict:
    return {
        **{k: row[k] for k in ("id", "title", "status", "updated", "version")},
        "context": json.loads(row["context"]),
        "busy": bool(row["active_request_id"]),
    }


def append(
    db: Connection,
    cid: str,
    role: str,
    content: str,
    client: str | None = None,
    refs: tuple | list = (),
) -> None:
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


def listing(owner: Identity) -> list[dict]:
    with tx() as db:
        return [
            view(r)
            for r in rows(
                db,
                "SELECT * FROM conversations WHERE :staff=1 OR visitor=:o ORDER BY updated DESC",
                staff=owner is Operator.ADMIN,
                o=owner if isinstance(owner, str) else None,
            )
        ]


def create(owner: str) -> dict:
    cid = uuid.uuid4().hex
    with tx(True) as db:
        query(
            db,
            "INSERT INTO conversations(id,visitor,agent_id,updated) VALUES(:c,:o,(SELECT MAX(id) FROM agent_configs),:t)",
            c=cid,
            o=owner,
            t=time.time(),
        )
        return view(get(db, cid, owner))


def messages(cid: str, after_id: int, owner: Identity) -> dict:
    with tx() as db:
        conv = view(get(db, cid, owner))
        msgs = rows(
            db,
            "SELECT id,role,content,citations,created FROM messages WHERE conversation_id=:c AND id>:i ORDER BY id",
            c=cid,
            i=after_id,
        )
        for m in msgs:
            m["citations"] = json.loads(m["citations"])
        return {"conversation": conv, "messages": msgs}
