import asyncio
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

from . import ai, db
from .main import app
from .providers import MockProvider


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "test.db"))
    event.listen(engine, "connect", db.configure)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setenv("ADMIN_PASSWORD", "test-only")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("MOCK_SCENARIO", "normal")
    with TestClient(app, base_url="http://test/api/v1/") as c:
        token = c.post("visitors").json()["token"]
        user = {"X-Visitor-Token": token}
        login = c.post(
            "admin/login", json={"username": "admin", "password": "test-only"}
        )
        admin = {"Authorization": "Bearer " + login.json()["token"]}
        cid = c.post("conversations", headers=user).json()["id"]
        yield c, user, admin, "conversations/" + cid
    engine.dispose()


def send(c, u, p, q, i="1"):
    return c.post(p + "/messages", headers=u, json={"content": q, "client_id": i})


def test_flow(client):
    c, u, a, p = client
    q = "200 个带拉链的帆布袋有哪些颜色？"
    for _ in range(2):
        assert send(c, u, p, q).is_success
    assert send(c, u, p, "改成 350 个，周五能到吗？", "2").is_success
    r = c.get(p + "/messages", headers=u).json()
    assert len(r["messages"]) == 4
    assert "米色、深蓝色" in r["messages"][1]["content"]
    assert "核实" in r["messages"][3]["content"]
    ctx = r["conversation"]["context"]
    assert ctx["quantity"] == 350 and ctx["product_skus"] == ["B203"]
    send(c, u, p, "帮我转人工", "3")
    assert (
        c.get(p + "/messages", headers=a).json()["conversation"]["status"]
        == "WAITING_HUMAN"
    )
    assert c.post("admin/" + p + "/takeover", headers=a).is_success
    assert send(c, u, p, "能定制吗", "4").is_success
    assert c.post(
        "admin/" + p + "/reply",
        headers=a,
        json={"content": "请发图稿", "client_id": "5"},
    ).is_success
    assert c.get(p + "/messages", headers=u).json()["messages"][-1]["role"] == "human"
    with db.tx() as conn:
        assert db.query(conn, "SELECT count(*) FROM llm_call_logs").scalar() == 2
    assert c.post("admin/" + p + "/resume", headers=a).is_success
    send(c, u, p, "样品收费？", "6")
    assert (
        "80 美元" in c.get(p + "/messages", headers=u).json()["messages"][-1]["content"]
    )


def test_permissions(client):
    c, u, a, p = client
    other = {"X-Visitor-Token": c.post("visitors").json()["token"]}
    assert c.get(p + "/messages", headers=other).status_code == 404
    assert c.post("admin/" + p + "/resume", headers=u).status_code == 401


def test_race(client, monkeypatch):
    c, u, a, p = client
    entered = threading.Event()
    done = threading.Event()

    async def slow(*args):
        entered.set()
        await asyncio.to_thread(done.wait, 3)
        return "old", []

    monkeypatch.setattr(MockProvider, "generate", slow)
    t = threading.Thread(target=send, args=(c, u, p, "350个"))
    t.start()
    assert entered.wait(3)
    for op in ["takeover", "resume"]:
        assert c.post("admin/" + p + "/" + op, headers=a).is_success
    done.set()
    t.join()
    r = c.get(p + "/messages", headers=u).json()
    assert not r["conversation"]["context"]
    assert all(m["role"] != "ai" for m in r["messages"])
    assert c.get("admin/calls", headers=a).json()["items"][0]["outcome"] == "discarded"


@pytest.mark.parametrize("mode", ["timeout", "empty"])
def test_failure(client, monkeypatch, mode):
    c, u, a, p = client
    monkeypatch.setenv("MOCK_SCENARIO", mode)
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "0.05")
    send(c, u, p, "样品")
    assert (
        "不可用" in c.get(p + "/messages", headers=u).json()["messages"][-1]["content"]
    )
    with db.tx() as conn:
        assert db.query(conn, "SELECT result FROM llm_call_logs").scalars().all() == [
            mode,
            mode,
        ]
    monkeypatch.setenv("MOCK_SCENARIO", "normal")
    send(c, u, p, "样品", "2")
    assert (
        "80 美元" in c.get(p + "/messages", headers=u).json()["messages"][-1]["content"]
    )


def test_seed(client):
    for _ in range(10):
        db.init()
    with db.tx() as conn:
        assert db.query(conn, "SELECT count(*) FROM knowledge_items").scalar() == 37


def test_trace_and_idempotency(client):
    c, u, a, p = client
    response = send(c, u, p, "样品")
    assert response.is_success
    conflict = send(c, u, p, "不同的问题")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "MESSAGE_ID_CONFLICT"
    assert conflict.json()["request_id"] == conflict.headers["X-Request-ID"]
    with db.tx() as conn:
        assert (
            db.query(conn, "SELECT request_id FROM llm_call_logs").scalar_one()
            == response.headers["X-Request-ID"]
        )


def test_contract_and_roles(client):
    c, u, a, p = client
    assert c.get(p + "/messages?after_id=-1", headers=u).status_code == 422
    assert (
        c.post(
            p + "/messages",
            headers=u,
            json={"content": "test", "client_id": "1", "role": "human"},
        ).status_code
        == 422
    )
    assert (
        c.post(
            "admin/" + p + "/reply",
            headers=a,
            json={"content": "test", "client_id": "1"},
        ).status_code
        == 409
    )
    assert c.post("admin/logout", headers=a).is_success
    assert c.get("conversations", headers=a).status_code == 401
    spec = app.openapi()["paths"]["/api/v1/conversations/{cid}/messages"]["get"]
    assert len(spec["security"]) == 2
    assert spec["responses"]["200"]["content"]["application/json"]["schema"][
        "$ref"
    ].endswith("/History")


def test_gateway_failure_releases_conversation(client, monkeypatch):
    c, u, a, p = client

    async def fail(*args):
        raise RuntimeError("private diagnostics")

    with monkeypatch.context() as patch:
        patch.setattr(ai, "run", fail)
        response = send(c, u, p, "第一条")
        assert response.status_code == 500
        assert "private diagnostics" not in response.text
    assert send(c, u, p, "第二条", "2").is_success


@pytest.mark.parametrize("scenario", ["empty", "timeout"])
def test_retry_recovers(client, monkeypatch, scenario):
    c, u, _, p = client
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "0.05")
    monkeypatch.setenv("MOCK_SCENARIO", scenario + "_once")
    assert send(c, u, p, "样品费").is_success
    with db.tx() as conn:
        assert db.query(
            conn, "SELECT result FROM llm_call_logs ORDER BY attempt"
        ).scalars().all() == [scenario, "success"]


def test_compatible_json_and_invalid_reference(client, monkeypatch):
    import json

    import httpx
    from openai import AsyncOpenAI

    from . import providers

    c, u, _, p = client
    calls = []

    def handler(request):
        data = json.loads(request.content)
        calls.append(data)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {"answer": "未验证的承诺", "citations": ["P99"]}
                            ),
                        }
                    }
                ]
            },
        )

    def factory(**options):
        return AsyncOpenAI(
            **options,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )

    monkeypatch.setattr(providers, "AsyncOpenAI", factory)
    for key, value in {
        "LLM_PROVIDER": "openai",
        "LLM_BASE_URL": "https://api.deepseek.com",
        "LLM_MODEL": "deepseek-flash",
        "LLM_API_KEY": "test-placeholder",
    }.items():
        monkeypatch.setenv(key, value)
    assert send(c, u, p, "样品费").is_success
    assert len(calls) == 1
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert calls[0]["thinking"] == {"type": "disabled"}
    reply = c.get(p + "/messages", headers=u).json()["messages"][-1]
    assert reply["content"] == "该问题需要人工核实。"
    assert reply["citations"] == []


def test_agent_version(client):
    c, u, a, p = client
    path = "admin/agent"
    assert c.get(path, headers=u).status_code == 401
    profile = c.get(path, headers=a).json()
    profile["expected_version"] = profile.pop("version")
    profile["name"] = "小青"
    assert c.put(path, headers=a, json=profile).is_success
    assert c.put(path, headers=a, json=profile).status_code == 409
    assert (
        c.get(p + "/messages", headers=u).json()["conversation"]["agent_name"] == "小屿"
    )
    new = c.post("conversations", headers=u).json()
    assert new["agent_name"] == "小青" and "system_prompt" not in new
    assert c.get("admin/knowledge", headers=a).json()["total"] == 37


def edit_body(row):
    return {
        k: v for k, v in row.items() if k not in ("status", "version", "referenced_by")
    } | {"expected_version": row["version"]}


def test_stale_faq(client):
    c, u, a, p = client
    path = "admin/knowledge/"
    faq = edit_body(c.get(path + "Q09", headers=a).json())
    question = faq["content"]["question"]
    send(c, u, p, question)
    rule = edit_body(c.get(path + "P04", headers=a).json())
    rule["content"]["content"] = "样品服务费按次收取 100 美元。"
    assert c.put(path + "P04", headers=a, json=rule).is_success
    assert c.put(path + "P04", headers=a, json=rule).status_code == 409
    assert c.get(path + "Q09", headers=a).json()["status"] == "stale"
    send(c, u, p, question, "2")
    reply = c.get(p + "/messages", headers=u).json()["messages"][-1]
    assert "100 美元" in reply["content"] and "80" not in reply["content"]
    assert c.put(path + "Q09", headers=a, json=faq).status_code == 409
    faq["content"]["answer"] = "一次申请 100 美元"
    faq["reference_versions"] = {"P04": 2}
    assert c.put(path + "Q09", headers=a, json=faq).json()["status"] == "active"
    assert c.delete(path + "P04?expected_version=2", headers=a).json()[
        "referenced_by"
    ] == ["Q09"]
    db.init()
    assert c.get(path + "P04", headers=a).status_code == 404
    assert c.get(path + "Q09", headers=a).json()["status"] == "stale"


def test_product_lifecycle(client):
    c, u, a, p = client
    path = "admin/knowledge"
    product = c.get(path + "/B203", headers=a).json()["content"]
    product.update(sku="G501", name="香薰礼盒", colors=["琥珀色", "琥珀色"])
    body = dict(content=product, key="G501", kind="products")
    assert c.post(path, headers=u, json=body).status_code == 401
    created = c.post(path, headers=a, json=body)
    assert created.status_code == 201
    assert c.post(path, headers=a, json=body).status_code == 409
    assert c.get(path + "?q=香薰", headers=a).json()["total"] == 1
    send(c, u, p, "香薰礼盒有哪些颜色")
    assert (
        "琥珀色" in c.get(p + "/messages", headers=u).json()["messages"][-1]["content"]
    )
    assert c.delete(path + "/G501?expected_version=1", headers=a).is_success
    send(c, u, p, "G501", "2")
    reply = c.get(p + "/messages", headers=u).json()["messages"][-1]
    assert "琥珀色" not in reply["content"] and not reply["citations"]


def test_edit_during_generation(client, monkeypatch):
    c, u, a, p = client

    async def edit(*args):
        with db.tx(True) as conn:
            db.query(
                conn, "UPDATE knowledge_items SET version=version+1 WHERE key='P04'"
            )
        return "过期金额", ["P04"]

    monkeypatch.setattr(MockProvider, "generate", edit)
    send(c, u, p, "样品怎么收费？")
    r = c.get(p + "/messages", headers=u).json()
    assert not r["conversation"]["busy"]
    assert "资料刚刚更新" in r["messages"][-1]["content"]


def test_compare_and_follow_up(client):
    c, u, a, p = client
    send(c, u, p, "对比 C102 和 C101")
    first = c.get(p + "/messages", headers=u).json()["messages"][-1]
    assert first["citation_versions"] == {"C101": 1, "C102": 1}
    assert "350 mL" in first["content"] and "500 mL" in first["content"]
    send(c, u, p, "第二款要白色，采购 240 个，需要印 Logo", "2")
    ctx = c.get(p + "/messages", headers=a).json()["conversation"]["context"]
    assert ctx["product_skus"] == ["C101"]
    assert (ctx["quantity"], ctx["color"], ctx["customization"]) == (
        240,
        "白色",
        "LOGO",
    )
    send(c, u, p, "改成 360 个，周五能到吗？", "3")
    ctx = c.get(p + "/messages", headers=a).json()["conversation"]["context"]
    assert ctx["quantity"] == 360 and ctx["color"] == "白色"
    send(c, u, p, "另一个订单想看 B203", "4")
    ctx = c.get(p + "/messages", headers=a).json()["conversation"]["context"]
    assert ctx == {"product_skus": ["B203"]}


def test_model_commitment_rejected(client, monkeypatch):
    c, u, _, p = client

    async def unsafe(*args):
        return "保证周五到货", ["P07"]

    monkeypatch.setattr(MockProvider, "generate", unsafe)
    send(c, u, p, "周五能到吗？")
    assert (
        c.get(p + "/messages", headers=u).json()["messages"][-1]["content"]
        == "该问题需要人工核实。"
    )


def test_fee_followup_after_product_selection(client):
    c, u, _, p = client
    for i, q in enumerate(
        [
            "适合冷饮能看刻度的水杯",
            "两款样品一起申请怎么收费？",
            "如果分开申请呢？",
            "商品货值 1100 美元，加上 150 美元运费，够起订吗？",
        ]
    ):
        assert send(c, u, p, q, str(i)).is_success
    answers = [
        m
        for m in c.get(p + "/messages", headers=u).json()["messages"]
        if m["role"] == "ai"
    ]
    assert "C103" in answers[0]["citations"]
    for reply in answers[1:3]:
        assert "P04" in reply["citations"]
        assert "80 美元" in reply["content"]
    assert "P01" in answers[3]["citations"] and "P04" not in answers[3]["citations"]


@pytest.mark.parametrize("mode", ["empty", "timeout", "timeout_once", "empty_once"])
def test_next_request_simulation(client, monkeypatch, mode):
    c, u, a, p = client
    path = "admin/" + p + "/simulation"
    assert c.put(path, headers=a, json={"scenario": mode}).is_success
    other = "conversations/" + c.post("conversations", headers=u).json()["id"]
    assert send(c, u, other, "另一会话").is_success
    assert c.get("admin/calls", headers=a).json()["items"][0]["scenario"] == "normal"
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr(
        ai,
        "build_provider",
        lambda _: pytest.fail("simulation reached default provider"),
    )
    response = send(c, u, p, "B203 电话 13800000000")
    assert response.is_success
    params = {
        "conversation_id": p.split("/")[1],
        "request_id": response.headers["X-Request-ID"],
    }
    report = c.get("admin/calls", headers=a, params=params)
    assert "13800000000" not in report.text and "B203" not in report.text
    assert report.json()["scenario"] is None
    last, first = report.json()["items"]
    assert first["result"] == mode.split("_")[0] and first["outcome"] == "retry"
    assert last["outcome"] == ("sent" if mode.endswith("_once") else "fallback")
    assert last["attempt"] == 2 and last["scenario"] == mode
    assert c.get(
        "admin/calls", headers=a, params={**params, "errors_only": True}
    ).json()["total"] == (1 if mode.endswith("_once") else 2)


def test_simulation_access_expiry_and_handoff(client):
    c, u, a, p = client
    url = "admin/" + p + "/simulation"
    body = {"scenario": "empty"}
    assert c.put(url, headers=u, json=body).status_code == 401
    assert c.get("admin/calls", headers=u).status_code == 401
    assert c.put(url, headers=a, json={"scenario": "custom"}).status_code == 422
    assert c.put(url, headers=a, json=body).is_success
    with db.tx(True) as conn:
        db.query(conn, "UPDATE conversations SET expires=1")
    assert send(c, u, p, "B203").is_success
    assert c.put(url, headers=a, json=body).is_success
    assert c.post("admin/" + p + "/takeover", headers=a).is_success
    assert c.put(url, headers=a, json=body).status_code == 409
    assert c.post("admin/" + p + "/resume", headers=a).is_success
    assert send(c, u, p, "B203", "2").is_success
    assert [r["scenario"] for r in c.get("admin/calls", headers=a).json()["items"]] == [
        "normal",
        "normal",
    ]


def test_redacted_provider_failure(client, monkeypatch):
    c, u, a, p = client

    async def fail(*_):
        raise ai.ProviderError("private diagnostic")

    monkeypatch.setattr(MockProvider, "generate", fail)
    send(c, u, p, "private question")
    report = c.get("admin/calls", headers=a)
    assert "private" not in report.text
    assert report.json()["items"][0]["result"] == "provider_error"
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "nan")
    send(c, u, p, "private question", "2")
    assert (
        c.get("admin/calls", headers=a).json()["items"][0]["result"] == "configuration"
    )


def test_operator_queue_and_human_context(client):
    c, u, a, p = client

    def overview():
        return c.get("conversations", headers=a).json()[0]

    assert not overview()["needs_reply"]
    send(c, u, p, "200 个带拉链的帆布袋有哪些颜色？")
    c.post(p + "/handoff", headers=u)
    assert overview()["needs_reply"]
    send(c, u, p, "改成 350 个，深蓝色", "2")
    c.post("admin/" + p + "/takeover", headers=a)
    assert overview()["needs_reply"] and overview()["preview"] == "改成 350 个，深蓝色"
    assert overview()["context"]["quantity"] == 350
    assert "preview" not in c.get("conversations", headers=u).json()[0]
    assert c.post(
        "admin/" + p + "/reply",
        headers=a,
        json={"client_id": "op", "content": "我来核实"},
    ).is_success
    assert not overview()["needs_reply"]
    send(c, u, p, "还需要印 Logo", "3")
    assert (
        overview()["needs_reply"] and overview()["context"]["customization"] == "LOGO"
    )
    assert c.get("admin/calls", headers=a).json()["total"] == 1
    assert c.post("admin/" + p + "/resume", headers=a).is_success
    assert not overview()["needs_reply"]
    send(c, u, p, "周五能到吗", "4")
    assert (
        "B203 350 个"
        in c.get(p + "/messages", headers=u).json()["messages"][-1]["content"]
    )


def test_parallel_conversations_during_handoff(client, monkeypatch):
    c, u, a, p = client
    other = "conversations/" + c.post("conversations", headers=u).json()["id"]
    started = threading.Event()
    release = threading.Event()
    original = MockProvider.generate

    async def delay(self, payload):
        if "B203" in payload["question"]:
            started.set()
            await asyncio.to_thread(release.wait, 5)
        return await original(self, payload)

    monkeypatch.setattr(MockProvider, "generate", delay)
    t = threading.Thread(target=send, args=(c, u, p, "B203 100个"))
    t.start()
    try:
        assert started.wait(3)
        assert send(c, u, p, "再问一次", "2").status_code == 409
        assert c.post("admin/" + p + "/takeover", headers=a).is_success
        assert send(c, u, other, "C103 400个").is_success
        assert c.get(other + "/messages", headers=u).json()["conversation"]["context"][
            "product_skus"
        ] == ["C103"]
        assert send(c, u, p, "改成 220 个", "3").is_success
    finally:
        release.set()
        t.join()
    data = c.get(p + "/messages", headers=a).json()
    assert data["conversation"]["context"]["quantity"] == 220
    assert all(m["role"] != "ai" for m in data["messages"])
    assert c.get("admin/calls", headers=a).json()["total"] == 2
