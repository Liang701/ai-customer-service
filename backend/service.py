import asyncio
import json
import re
import time

from sqlalchemy.engine import Connection

from . import ai
from .catalog import catalog
from .contracts import Message
from .db import encode, query, rows, tx
from .domain import ConversationError, Identity, Operator, State, check_transition
from .guard import MAX_DAILY_CALLS, check_message
from .memory import decorate, prepare
from .repository import append, get

AI, WAIT, HUMAN = State.AI, State.WAIT, State.HUMAN
HANDOFF = re.compile(
    r"^(?:你好[，, ]*)?(?:请|麻烦|帮我|我要|我想|想要|给我|一下|现在|可以|直接|找|联系|需要|转接|转|\s)*人工(?:客服|服务)?(?:一下|吧|吗|谢谢|[，,。！!？?\s])*$"
)
STATE_FIELDS = (
    "product_skus",
    "quantity",
    "unit",
    "color",
    "customization",
    "expected_delivery",
)


def state_signature(context: dict) -> str:
    return json.dumps(
        {
            "items": context.get("_items", []),
            "pending": context.get("_pending"),
            "fields": {key: context.get(key) for key in STATE_FIELDS},
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def change(db: Connection, row: dict, target: State) -> None:
    if row["customer_deleted_at"]:
        raise ConversationError("STATE_CONFLICT", "会话已关闭")
    check_transition(row["status"], target)
    query(
        db,
        "UPDATE conversations SET status=:s,simulation=NULL,expires=NULL, version=version+1,active_request_id=NULL WHERE id=:c",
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


async def send(cid: str, owner: Identity, body: Message, rid: str) -> None:
    with tx(True) as db:
        row = get(db, cid, owner)
        if row["customer_deleted_at"]:
            raise ConversationError("STATE_CONFLICT", "会话已关闭")
        prior = query(
            db,
            "SELECT role,content FROM messages WHERE conversation_id=:c AND client_id=:i",
            c=cid,
            i=body.client_id,
        ).first()
        if prior:
            role = "human" if owner is Operator.ADMIN else "customer"
            if prior != (role, body.content):
                raise ConversationError("MESSAGE_ID_CONFLICT", "消息编号已用于其他内容")
            return
        handoff = isinstance(owner, str) and bool(HANDOFF.match(body.content))
        if isinstance(owner, str) and row["status"] == AI and not handoff:
            blocked = check_message(owner, cid, body.content)
            if blocked:
                raise ConversationError("RATE_LIMITED", blocked)
        if owner is Operator.ADMIN:
            if row["status"] != HUMAN:
                raise ConversationError("STATE_CONFLICT", "请先接管会话")
            append(db, cid, "human", body.content, body.client_id)
            return
        if row["active_request_id"] and not handoff:
            raise ConversationError("CHAT_BUSY", "上一条消息正在处理")
        mid = append(db, cid, "customer", body.content, body.client_id)
        if row["title"] == "新会话":
            query(
                db,
                "UPDATE conversations SET title=:t WHERE id=:c",
                t=body.content[:24],
                c=cid,
            )
        if row["status"] == AI and handoff:
            change(db, row, WAIT)
            return
        records = catalog(db)
        facts = {k: r["content"] for k, r in records.items() if r["status"] == "active"}
        last = query(
            db,
            "SELECT role,content FROM messages WHERE conversation_id=:c AND id<:m AND role!='system' ORDER BY id DESC LIMIT 1",
            c=cid,
            m=mid,
        ).first()
        previous_context = json.loads(row["context"])
        previous_state = state_signature(previous_context)
        context, ids, evidence, reply = prepare(
            body.content,
            previous_context,
            facts,
            mid,
            last,
            json.loads(row["profile"]),
        )
        local_reply = bool(context.pop("_reply_only", False))
        if row["status"] != AI:
            # Local parsing keeps the operator summary current without calling a model.
            query(
                db,
                "UPDATE conversations SET context=:ctx WHERE id=:c",
                ctx=encode(context),
                c=cid,
            )
            return
        if local_reply and reply:
            query(
                db,
                "UPDATE conversations SET context=:ctx,version=version+1,"
                "active_request_id=NULL WHERE id=:c AND version=:v AND status='AI_ACTIVE'",
                ctx=encode(context),
                c=cid,
                v=row["version"],
            )
            append(db, cid, "ai", decorate(reply, json.loads(row["profile"])))
            return
        if isinstance(owner, str):
            calls_today = query(
                db,
                """SELECT count(*) FROM llm_call_logs l
                   JOIN conversations c ON c.id=l.conversation_id
                   WHERE c.visitor=:v AND l.created>=:t""",
                v=owner,
                t=time.time() - 86400,
            ).scalar_one()
            if calls_today >= MAX_DAILY_CALLS:
                raise ConversationError(
                    "RATE_LIMITED", "今日智能服务额度已用完，请转人工。"
                )
        live = {k: records[k]["version"] for k in facts}
        state_changed = previous_state != state_signature(context)
        history = []
        for prev in rows(
            db,
            "SELECT role,content,evidence_versions FROM messages WHERE conversation_id=:c ORDER BY id DESC LIMIT 12 OFFSET 1",
            c=cid,
        )[::-1]:
            if prev["role"] == "ai":
                snapshot = json.loads(prev["evidence_versions"] or "{}")
                if not snapshot or any(live.get(k) != v for k, v in snapshot.items()):
                    continue
            history.append({"role": prev["role"], "content": prev["content"]})
        profile = json.loads(row["profile"])
        query(
            db,
            "UPDATE conversations SET simulation=NULL,expires=NULL,active_request_id=:r WHERE id=:c",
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

    snapshot = {key: live[key] for key in evidence}
    payload = dict(
        profile=profile,
        history=history,
        context={k: v for k, v in context.items() if not k.startswith("_")},
        items=[
            {k: line[k] for k in ("sku", "color", "quantity", "unit")}
            for line in context.get("_items", [])
            if line["sku"] in evidence
        ],
        pending_choices=context.get("_pending", {}).get("choices", []),
        dialog_reply=reply,
        ids=ids,
        facts=evidence,
        question=body.content,
        simulation=row["simulation"] if (row["expires"] or 0) > time.time() else None,
        state_changed=state_changed,
    )
    try:
        answer, refs = await ai.run(cid, rid, payload, valid)
    except (Exception, asyncio.CancelledError):
        # Release only this request, never a newer request after handoff.
        with tx(True) as db:
            query(
                db,
                "UPDATE conversations SET active_request_id=NULL WHERE " + guard,
                **params,
            )
            query(
                db,
                "UPDATE llm_call_logs SET outcome='interrupted' WHERE request_id=:r",
                r=rid,
            )
        raise
    with tx(True) as db:
        # The conditional update and assistant message must commit together.
        changed = query(
            db,
            "UPDATE conversations SET version=version+1,active_request_id=NULL WHERE "
            + guard,
            **params,
        )
        outcome = "discarded"
        if changed.rowcount:
            latest = catalog(db)
            if any(
                k not in latest
                or latest[k]["status"] != "active"
                or latest[k]["version"] != v
                for k, v in snapshot.items()
            ):
                outcome = "stale"
                append(db, cid, "system", "资料刚刚更新，请重新提问以获取最新信息。")
            else:
                result = query(
                    db,
                    "SELECT result FROM llm_call_logs WHERE request_id=:r ORDER BY attempt DESC LIMIT 1",
                    r=rid,
                ).scalar()
                # A retry from the UI must not apply an incremental quantity twice.
                if result == "success":
                    query(
                        db,
                        "UPDATE conversations SET context=:ctx WHERE id=:c",
                        ctx=encode(context),
                        c=cid,
                    )
                outcome = "sent"
                append(db, cid, "ai", answer, refs=refs, evidence=snapshot)
        query(
            db,
            """UPDATE llm_call_logs
               SET outcome=CASE WHEN :o='sent' AND result!='success' THEN 'fallback' ELSE :o END
               WHERE request_id=:r AND attempt=(
                   SELECT max(attempt) FROM llm_call_logs WHERE request_id=:r
               )""",
            o=outcome,
            r=rid,
        )
