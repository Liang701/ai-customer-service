import hashlib
import logging
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader, HTTPBearer
from fastapi.staticfiles import StaticFiles

from . import repository as repo
from . import service as s
from .contracts import Ack, Conversation, Failure, History, Login, Message, Token
from .db import init, query, tx
from .diagnostics import router as diagnostics
from .domain import ConversationError, Operator
from .management import router
from .settings import ROOT

sessions = {}
logger = logging.getLogger("yiwu")


@asynccontextmanager
async def lifespan(app):
    init()
    with tx(True) as db:
        query(
            db,
            "UPDATE conversations SET active_request_id=NULL,version=version+1 WHERE active_request_id IS NOT NULL",
        )
        query(
            db,
            "UPDATE conversations SET simulation=NULL,expires=NULL WHERE simulation IS NOT NULL",
        )
        query(
            db,
            "UPDATE llm_call_logs SET outcome='interrupted' WHERE outcome='pending' OR (outcome='retry' AND NOT EXISTS (SELECT 1 FROM llm_call_logs AS next WHERE next.request_id=llm_call_logs.request_id AND next.attempt=2))",
        )
    yield
    sessions.clear()


app = FastAPI(
    title="青屿客服",
    version="1.0.0",
    docs_url=None,
    lifespan=lifespan,
    responses={k: {"model": Failure} for k in (401, 404, 409, 422, 500)},
)
api = "/api/v1"
app.mount("/docs-assets", StaticFiles(directory=ROOT / "backend/static/swagger"))


@app.get("/docs", include_in_schema=False)
async def swagger(request: Request):
    prefix = request.scope.get("root_path", "").rstrip("/")
    assets = prefix + "/docs-assets"
    return get_swagger_ui_html(
        openapi_url=prefix + app.openapi_url,
        title=app.title + " · 接口文档",
        swagger_js_url=assets + "/swagger-ui-bundle.js",
        swagger_css_url=assets + "/swagger-ui.css",
        swagger_favicon_url=assets + "/favicon-32x32.png",
        swagger_ui_parameters={"validatorUrl": None},
    )


@app.middleware("http")
async def errors(request: Request, call_next):
    rid = uuid.uuid4().hex
    request.state.rid = rid
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error(
            "unhandled request_id=%s method=%s path=%s error=%s",
            rid,
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        response = JSONResponse(
            {
                "code": "INTERNAL_ERROR",
                "detail": "服务暂时不可用，请稍后重试",
                "request_id": rid,
            },
            500,
        )
    response.headers["X-Request-ID"] = rid
    return response


@app.exception_handler(ConversationError)
async def business_error(request: Request, exc: ConversationError):
    status = (
        429 if exc.code == "RATE_LIMITED" else (404 if exc.code == "NOT_FOUND" else 409)
    )
    return JSONResponse(
        {"code": exc.code, "detail": str(exc), "request_id": request.state.rid},
        status,
    )


@app.exception_handler(HTTPException)
@app.exception_handler(RequestValidationError)
async def error(request, exc):
    return JSONResponse(
        {
            "code": "AUTH_REQUIRED"
            if getattr(exc, "status_code", None) == 401
            else "INVALID_REQUEST",
            "detail": getattr(exc, "detail", "请求参数无效"),
            "request_id": request.state.rid,
        },
        getattr(exc, "status_code", 422),
    )


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


bearer = HTTPBearer(auto_error=False)
visitor_header = APIKeyHeader(name="X-Visitor-Token", auto_error=False)


def admin(request: Request, _=Depends(bearer)):
    token = request.headers.get("authorization", "")
    if (
        not token.startswith("Bearer ")
        or sessions.get(digest(token[7:]), 0) <= time.time()
    ):
        raise HTTPException(401, "请登录客服端")


def visitor(request: Request, _=Depends(visitor_header)):
    key = digest(request.headers.get("x-visitor-token", ""))
    with tx() as db:
        if not query(db, "SELECT 1 FROM visitors WHERE token_hash=:k", k=key).scalar():
            raise HTTPException(401, "访客身份已过期")
    return key


def actor(request: Request, _=Depends(bearer), __=Depends(visitor_header)):
    if request.headers.get("authorization"):
        admin(request)
        return Operator.ADMIN
    return visitor(request)


@app.get("/health/live")
async def health():
    provider = os.getenv("LLM_PROVIDER", "mock")
    return {
        "ok": True,
        "version": app.version,
        "provider": provider,
        "model": os.getenv("LLM_MODEL", "") if provider == "openai" else "",
    }


@app.post(api + "/visitors", response_model=Token)
async def register():
    token = secrets.token_urlsafe(32)
    with tx(True) as db:
        query(db, "INSERT INTO visitors VALUES(:v)", v=digest(token))
    return {"token": token}


@app.post(api + "/admin/login", response_model=Token)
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


@app.post(api + "/admin/logout", response_model=Ack)
async def logout(request: Request, _=Depends(admin)):
    sessions.pop(digest(request.headers["authorization"][7:]), None)
    return {"ok": True}


@app.get(
    api + "/conversations",
    response_model=list[Conversation],
    response_model_exclude_none=True,
)
async def listing(owner=Depends(actor)):
    return repo.listing(owner)


@app.post(
    api + "/conversations",
    response_model=Conversation,
    response_model_exclude_none=True,
)
async def create(owner=Depends(visitor)):
    return repo.create(owner)


@app.get(
    api + "/conversations/{cid}/messages",
    response_model=History,
    response_model_exclude_none=True,
)
async def messages(
    cid: str,
    after_id: int = Query(0, ge=0, le=9223372036854775807),
    owner=Depends(actor),
):
    return repo.messages(cid, after_id, owner)


@app.post(api + "/conversations/{cid}/messages", response_model=Ack)
async def chat(request: Request, cid: str, body: Message, owner=Depends(visitor)):
    await s.send(cid, owner, body, request.state.rid)
    return {"ok": True}


@app.post(api + "/admin/conversations/{cid}/reply", response_model=Ack)
async def reply(request: Request, cid: str, body: Message, _=Depends(admin)):
    await s.send(cid, Operator.ADMIN, body, request.state.rid)
    return {"ok": True}


@app.delete(api + "/conversations/{cid}", response_model=Ack)
async def remove_chat(cid: str, owner=Depends(visitor)):
    with tx(True) as db:
        repo.get(db, cid, owner)
        query(
            db,
            """UPDATE conversations SET customer_deleted_at=:now,updated=:now,
          active_request_id=NULL,simulation=NULL,expires=NULL,version=version+1 WHERE id=:c""",
            now=time.time(),
            c=cid,
        )
    return {"ok": True}


@app.post(api + "/conversations/{cid}/handoff", response_model=Ack)
async def handoff(cid: str, owner=Depends(visitor)):
    with tx(True) as db:
        s.change(db, repo.get(db, cid, owner), s.WAIT)
    return {"ok": True}


@app.post(api + "/admin/conversations/{cid}/{action}", response_model=Ack)
async def transition(cid: str, action: Literal["takeover", "resume"], _=Depends(admin)):
    with tx(True) as db:
        s.change(
            db,
            repo.get(db, cid, Operator.ADMIN),
            s.HUMAN if action == "takeover" else s.AI,
        )
    return {"ok": True}


app.include_router(diagnostics, dependencies=[Depends(admin)])
app.include_router(router, dependencies=[Depends(admin)])
