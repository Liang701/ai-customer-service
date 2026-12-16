"""Run the browser suite against an isolated, disposable mock server."""

import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(
            DB_PATH=str(Path(folder) / "browser.db"),
            LLM_PROVIDER="mock",
            MOCK_SCENARIO="normal",
            ADMIN_USERNAME="admin",
            ADMIN_PASSWORD="test-only",
            TEST_API_TARGET="http://127.0.0.1:18081",
        )
        from .db import ROOT, engine

        config = uvicorn.Config(
            "backend.main:app", host="127.0.0.1", port=18081, log_level="warning"
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(150):
                if server.started:
                    break
                if not thread.is_alive():
                    raise RuntimeError("Test API unavailable")
                time.sleep(0.1)
            else:
                raise TimeoutError("Test API startup")
            subprocess.run(
                [
                    shutil.which("node") or "node",
                    "node_modules/@playwright/test/cli.js",
                    "test",
                ],
                cwd=ROOT / "frontend",
                check=True,
                timeout=100,
            )
        finally:
            server.should_exit = True
            thread.join(10)
            engine.dispose()


if __name__ == "__main__":
    main()
