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
        CHAT_SQL
        + "c.id=:c AND (:staff=1 OR (visitor=:o AND customer_deleted_at IS NULL))",
        c=cid,
        staff=owner is Operator.ADMIN,
        o=owner if isinstance(owner, str) else None,
    )
    if not found:
        raise ConversationError("NOT_FOUND", "会话不存在")
    return found[0]


def view(row: dict, staff=False) -> dict:
    ctx = json.loads(row["context"])
    change = ctx.get("_pending") or ctx.get("_change")
    extra = dict(
        change=change if change and "sku" in change else None,
        clarification=ctx.get("_clarify"),
    )
    if staff:
        items = ctx.get("_items", [])
        totals = {}
        for line in items:
            totals[line["unit"]] = totals.get(line["unit"], 0) + line["quantity"]
        extra.update(
            items=items,
            totals=totals,
            sources=ctx.get("_sources", {}),
            customer_deleted_at=row["customer_deleted_at"],
        )
    return {
        **extra,
        "welcome": json.loads(row["profile"]).get("welcome", ""),
        "agent_version": row["agent_id"],
        **{k: row[k] for k in ("id", "title", "status", "updated", "version")},
        "context": ctx,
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
) -> int:
    result = query(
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
    return result.lastrowid


def listing(owner: Identity) -> list[dict]:
    with tx() as db:
        if owner is not Operator.ADMIN:
            return [
                view(r)
                for r in rows(
                    db,
                    CHAT_SQL
                    + "visitor=:o AND customer_deleted_at IS NULL ORDER BY updated DESC",
                    o=owner,
                )
            ]

        # Ignore status notices so taking over does not hide the unanswered question.
        chats = rows(
            db,
            """
            SELECT c.*,a.profile,m.role AS last_role,substr(m.content,1,48) AS preview
            FROM conversations c JOIN agent_configs a ON a.id=c.agent_id
            LEFT JOIN messages m ON m.id=(
                SELECT id FROM messages WHERE conversation_id=c.id AND role!='system'
                ORDER BY id DESC LIMIT 1
            ) WHERE c.customer_deleted_at IS NULL OR m.id IS NOT NULL ORDER BY c.updated DESC""",
        )
        return [
            dict(
                view(r, True),
                preview=r["preview"],
                needs_reply=r["customer_deleted_at"] is None
                and (
                    r["status"] == "WAITING_HUMAN"
                    or (r["status"] == "HUMAN_ACTIVE" and r["last_role"] == "customer")
                ),
            )
            for r in chats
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
        conv = view(get(db, cid, owner), owner is Operator.ADMIN)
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
