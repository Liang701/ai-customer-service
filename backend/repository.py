import json
import time
import uuid

from sqlalchemy.engine import Connection

from .db import encode, query, rows, tx
from .domain import ConversationError, Identity, Operator

CHAT_SQL = "SELECT c.*, a.profile FROM conversations c JOIN agent_configs a ON a.id=c.agent_id WHERE "


def get(db: Connection, cid: str, owner: Identity) -> dict:
    found = rows(
        db,
        CHAT_SQL + "c.id=:c AND (:staff=1 OR visitor=:o)",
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
        "agent_name": json.loads(row["profile"])["name"],
        "agent_role": json.loads(row["profile"])["role"],
        "busy": bool(row["active_request_id"]),
    }


def append(
    db: Connection,
    cid: str,
    role: str,
    content: str,
    client: str | None = None,
    refs: tuple | list = (),
    evidence: dict | None = None,
) -> None:
    query(
        db,
        "INSERT INTO messages(conversation_id,role,content,client_id,citations,created,evidence_versions) VALUES(:c,:r,:m,:i,:f,:t,:e)",
        c=cid,
        r=role,
        m=content,
        i=client,
        f=encode(refs),
        e=encode(evidence) if evidence is not None else None,
        t=time.time(),
    )
    query(db, "UPDATE conversations SET updated=:t WHERE id=:c", c=cid, t=time.time())


def listing(owner: Identity) -> list[dict]:
    with tx() as db:
        return [
            view(r)
            for r in rows(
                db,
                CHAT_SQL + ":staff=1 OR visitor=:o ORDER BY updated DESC",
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
            "SELECT id,role,content,citations,evidence_versions,created FROM messages WHERE conversation_id=:c AND id>:i ORDER BY id",
            c=cid,
            i=after_id,
        )
        for m in msgs:
            m["citations"] = json.loads(m["citations"])
            snapshot = json.loads(m.pop("evidence_versions") or "{}")
            m["citation_versions"] = {
                k: snapshot[k] for k in m["citations"] if k in snapshot
            }
        return {"conversation": conv, "messages": msgs}
