"""Explicit opt-in, billable two-turn smoke test using only the demo data."""

import os
import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        os.environ["DB_PATH"] = str(Path(temp) / "probe.db")
        os.environ["LLM_PROVIDER"] = "openai"
        from fastapi.testclient import TestClient

        from . import db
        from .main import app
        from .settings import ModelSettings

        settings = ModelSettings.load()
        if (
            settings.base_url != "https://api.deepseek.com"
            or settings.api_key != os.getenv("DEEPSEEK_API_KEY")
        ):
            raise SystemExit("Check DeepSeek configuration")
        try:
            with TestClient(app) as c:
                api = "/api/v1/"
                headers = {"X-Visitor-Token": c.post(api + "visitors").json()["token"]}
                cid = c.post(api + "conversations", headers=headers).json()["id"]
                url = api + "conversations/" + cid + "/messages"
                for i, q in enumerate(
                    ["200 个带拉链的帆布袋有哪些颜色？", "改成 350 个，周五能到吗？"]
                ):
                    res = c.post(
                        url, headers=headers, json={"content": q, "client_id": str(i)}
                    )
                    res.raise_for_status()
                    with db.tx() as conn:
                        logs = db.rows(
                            conn,
                            "SELECT attempt,result,duration_ms FROM llm_call_logs WHERE request_id=:r ORDER BY attempt",
                            r=res.headers["X-Request-ID"],
                        )
                    print(logs)
                    if not logs or logs[-1]["result"] != "success":
                        raise SystemExit("Model probe failed")
                    reply = c.get(url, headers=headers).json()["messages"][-1]
                    print(reply["content"], reply["citations"])
                    terms = ["米色", "深蓝色"] if i == 0 else ["350", "人工"]
                    if not all(
                        x in reply["content"] for x in terms
                    ) or "B203" not in reply["content"] + str(reply["citations"]):
                        raise SystemExit("Review answer")
        finally:
            db.engine.dispose()


if __name__ == "__main__":
    main()
