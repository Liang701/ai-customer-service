import hashlib
import json
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict

from .db import init, tx, query, rows
from . import service as s

sessions = {}


@asynccontextmanager
async def lifespan(app):
    init()
    with tx(True) as db:
        query(
            db,
            "UPDATE conversations SET active_request_id=NULL,version=version+1 WHERE active_request_id IS NOT NULL",
        )
    yield
    sessions.clear()


app = FastAPI(title="青屿客服", version="0.1.0", lifespan=lifespan)
api = "/api/v1"


@app.middleware("http")
async def errors(request: Request, call_next):
    rid = uuid.uuid4().hex
    request.state.rid = rid
    try:
        response = await call_next(request)
    except Exception:
        response = JSONResponse(
            {"detail": "服务暂时不可用，请稍后重试", "request_id": rid}, 500
        )
    response.headers["X-Request-ID"] = rid
    return response


@app.exception_handler(HTTPException)
@app.exception_handler(RequestValidationError)
async def error(request, exc):
    return JSONResponse(
        {
            "detail": getattr(exc, "detail", "请求参数无效"),
            "request_id": request.state.rid,
        },
        getattr(exc, "status_code", 422),
    )


class Login(BaseModel):
    username: str
    password: str


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    content: str = Field(min_length=1, max_length=2000)
    client_id: str = Field(min_length=1, max_length=80)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def admin(request: Request):
    token = request.headers.get("authorization", "")
    if (
        not token.startswith("Bearer ")
        or sessions.get(digest(token[7:]), 0) <= time.time()
    ):
        raise HTTPException(401, "请登录客服端")


def visitor(request: Request):
    key = digest(request.headers.get("x-visitor-token", ""))
    with tx() as db:
        if not query(db, "SELECT 1 FROM visitors WHERE token_hash=:k", k=key).scalar():
            raise HTTPException(401, "访客身份已过期")
    return key


def actor(request: Request):
    if request.headers.get("authorization"):
        admin(request)
        return None
    return visitor(request)


@app.get("/health/live")
async def health():
    return {"ok": True, "provider": os.getenv("LLM_PROVIDER", "mock")}


@app.post(api + "/visitors")
async def register():
    token = secrets.token_urlsafe(32)
    with tx(True) as db:
        query(db, "INSERT INTO visitors VALUES(:v)", v=digest(token))
    return {"token": token}


@app.post(api + "/admin/login")
async def login(body: Login):
    pwd = os.getenv("ADMIN_PASSWORD", "")
    if (
        not pwd
        or body.username != os.getenv("ADMIN_USERNAME", "admin")
        or not secrets.compare_digest(digest(body.password), digest(pwd))
    ):
        raise HTTPException(401, "账号或密码错误，或尚未配置管理员")
    token = secrets.token_urlsafe(32)
    sessions[digest(token)] = time.time() + 28800
    return {"token": token}


@app.post(api + "/admin/logout")
async def logout(request: Request, _=Depends(admin)):
    sessions.pop(digest(request.headers["authorization"][7:]), None)
    return {"ok": True}


@app.get(api + "/conversations")
async def listing(owner=Depends(actor)):
    with tx() as db:
        return [
            s.view(r)
            for r in rows(
                db,
                "SELECT * FROM conversations WHERE :o IS NULL OR visitor=:o ORDER BY updated DESC",
                o=owner,
            )
        ]


@app.post(api + "/conversations")
async def create(owner=Depends(visitor)):
    cid = uuid.uuid4().hex
    with tx(True) as db:
        query(
            db,
            "INSERT INTO conversations(id,visitor,agent_id,updated) VALUES(:c,:o,(SELECT MAX(id) FROM agent_configs),:t)",
            c=cid,
            o=owner,
            t=time.time(),
        )
        return s.view(s.get(db, cid, owner))


@app.get(api + "/conversations/{cid}/messages")
async def messages(cid: str, after_id: int = 0, owner=Depends(actor)):
    with tx() as db:
        conv = s.view(s.get(db, cid, owner))
        msgs = rows(
            db,
            "SELECT id,role,content,citations,created FROM messages WHERE conversation_id=:c AND id>:i ORDER BY id",
            c=cid,
            i=after_id,
        )
        for m in msgs:
            m["citations"] = json.loads(m["citations"])
        return {"conversation": conv, "messages": msgs}


@app.post(api + "/conversations/{cid}/messages")
async def chat(cid: str, body: Message, owner=Depends(visitor)):
    await s.send(cid, owner, body)
    return {"ok": True}


@app.post(api + "/admin/conversations/{cid}/reply")
async def reply(cid: str, body: Message, _=Depends(admin)):
    await s.send(cid, None, body)
    return {"ok": True}


@app.post(api + "/conversations/{cid}/handoff")
async def handoff(cid: str, owner=Depends(visitor)):
    with tx(True) as db:
        s.change(db, s.get(db, cid, owner), s.WAIT)
    return {"ok": True}


@app.post(api + "/admin/conversations/{cid}/{action}")
async def transition(cid: str, action: str, _=Depends(admin)):
    if action not in ("takeover", "resume"):
        raise HTTPException(404, "未知操作")
    with tx(True) as db:
        s.change(db, s.get(db, cid, None), s.HUMAN if action == "takeover" else s.AI)
    return {"ok": True}
