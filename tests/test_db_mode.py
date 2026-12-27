import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
import core


def test_local_sqlite_flag_required_when_no_remote_db(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("DB_PATH", raising=False)
    monkeypatch.delenv("LOCAL_SQLITE", raising=False)

    with pytest.raises(RuntimeError, match="LOCAL_SQLITE=1"):
        core._DB()

    monkeypatch.setenv("LOCAL_SQLITE", "1")
    db_file = tmp_path / "local.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    local_db = core._DB()
    assert local_db.backend == "sqlite"
    assert db_file.exists()
    local_db.conn.close()


def test_mcp_self_url_defaults_to_local_port(monkeypatch):
    import server
    monkeypatch.delenv("MCP_SELF_URL", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    assert server._mcp_self_url() == "http://localhost:8000/mcp"
    monkeypatch.setenv("PORT", "9001")
    assert server._mcp_self_url() == "http://localhost:9001/mcp"
    monkeypatch.setenv("MCP_SELF_URL", "https://aiopen-gwnx.onrender.com/mcp")
    assert server._mcp_self_url() == "https://aiopen-gwnx.onrender.com/mcp"


def test_eval_token_and_demo_rate_limited_and_eval_secret(monkeypatch):
    from fastapi.testclient import TestClient
    import server
    client = TestClient(server.app)

    # EVAL_SECRET enforcement
    monkeypatch.setenv("EVAL_SECRET", "top-secret-eval")
    assert client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"}).status_code == 401
    assert client.post(
        "/api/eval/token",
        headers={"X-Eval-Secret": "wrong"},
        json={"diet": "veg", "city": "Bengaluru"},
    ).status_code == 401
    ok = client.post(
        "/api/eval/token",
        headers={"X-Eval-Secret": "top-secret-eval"},
        json={"diet": "veg", "city": "Bengaluru"},
    )
    assert ok.status_code == 200 and "token" in ok.json()

    # Rate limit on /api/eval/token and /api/auth/demo
    monkeypatch.setattr(server._eval_limiter, "max_requests", 2)
    server._eval_limiter._hits.clear()
    assert client.post("/api/eval/token", headers={"X-Eval-Secret": "top-secret-eval"}, json={"diet": "veg", "city": "Bengaluru"}).status_code == 200
    assert client.post("/api/eval/token", headers={"X-Eval-Secret": "top-secret-eval"}, json={"diet": "veg", "city": "Bengaluru"}).status_code == 200
    assert client.post("/api/eval/token", headers={"X-Eval-Secret": "top-secret-eval"}, json={"diet": "veg", "city": "Bengaluru"}).status_code == 429
    server._eval_limiter._hits.clear()

    monkeypatch.setattr(server._demo_limiter, "max_requests", 1)
    server._demo_limiter._hits.clear()
    assert client.post("/api/auth/demo").status_code == 200
    assert client.post("/api/auth/demo").status_code == 429
    server._demo_limiter._hits.clear()
