import json, os, sys
os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
from starlette.testclient import TestClient
import core, server

@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])

def test_eval_token_and_profile_flow(client):
    res = client.post("/api/eval/token", json={
        "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500
    })
    assert res.status_code == 200
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["city"] == "Bengaluru"
    assert me.json()["allergens"] == ["peanut"]

    upd = client.patch("/api/me", headers=headers, json={"budget": 750, "address": "Indiranagar"})
    assert upd.status_code == 200
    assert upd.json()["budget"] == 750
    assert upd.json()["address"] == "Indiranagar"

def test_signup_and_login(client, monkeypatch):
    sent = {}
    def fake_send(to_email, otp, purpose="signup"):
        sent["otp"] = otp
        return True
    monkeypatch.setattr(core, "_send_otp_email", fake_send)
    assert client.post("/api/signup/send-otp", json={
        "email": "test@twiggy.in", "password": "password123",
        "profile": {"diet": "jain", "allergens": ["dairy"], "city": "Mumbai", "budget": 600}
    }).status_code == 200
    res = client.post("/api/signup/verify-otp", json={"email": "test@twiggy.in", "otp": sent["otp"]})
    assert res.status_code == 200
    assert "token" in res.json()

    login_res = client.post("/api/login", json={"email": "test@twiggy.in", "password": "password123"})
    assert login_res.status_code == 200
    assert "token" in login_res.json()

    bad = client.post("/api/login", json={"email": "test@twiggy.in", "password": "wrong"})
    assert bad.status_code == 400

def test_restaurants_menu_no_description_leak(client):
    token = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    all_res = client.get("/api/restaurants?city=all&user_city=Bengaluru", headers=headers).json()
    assert len(all_res["restaurants"]) == 120
    assert all_res["restaurants"][0]["city"] == "Bengaluru"
    assert all_res["restaurants"][0]["is_open_now"] is True
    closed_indices = [i for i, r in enumerate(all_res["restaurants"]) if not r["is_open_now"]]
    open_indices = [i for i, r in enumerate(all_res["restaurants"]) if r["is_open_now"]]
    assert max(open_indices) < min(closed_indices)
    assert all("description" not in r for r in all_res["restaurants"])
    assert "Biryani" in all_res["cuisines"]

    all_dishes = client.get("/api/dishes?all=true&limit=24", headers=headers).json()
    assert all_dishes["catalog_total"] == 3000
    assert len(all_dishes["dishes"]) == 24
    # Verify open-first, city-first, then ETA ascending, rating descending
    bengaluru_open = [d for d in all_dishes["dishes"] if d["city"] == "Bengaluru" and d["is_open_now"]]
    if len(bengaluru_open) >= 2:
        assert all(
            (bengaluru_open[i]["eta_minutes"], -bengaluru_open[i]["rating"])
            <= (bengaluru_open[i + 1]["eta_minutes"], -bengaluru_open[i + 1]["rating"])
            for i in range(len(bengaluru_open) - 1)
        )

    biryani = client.get("/api/restaurants?city=all&cuisine=Biryani&user_city=Bengaluru", headers=headers).json()["restaurants"]
    assert len(biryani) > 0
    assert all(r["cuisine"] == "Biryani" for r in biryani)

    rests = client.get("/api/restaurants?open_only=true", headers=headers).json()["restaurants"]
    assert len(rests) > 0
    assert all("description" not in r for r in rests)

    menu = client.get("/api/restaurants/R001/menu", headers=headers).json()
    assert "description" not in menu["restaurant"]
    assert len(menu["dishes"]) > 0

def test_closed_restaurant_blocked_and_order_lifecycle(client):
    closed_r = next(r for r in core.R.values() if not r["is_open"])
    closed_d = next(d for d in core.D.values() if d["restaurant_id"] == closed_r["id"])
    token = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": closed_r["city"]}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    bad = client.post("/api/cart/items", headers=headers, json={"dish_id": closed_d["id"], "quantity": 1})
    assert bad.status_code == 400
    assert "closed" in bad.json()["error"]

    open_d = next(d for d in core.D.values()
                  if core.R[d["restaurant_id"]]["city"] == closed_r["city"] and core.R[d["restaurant_id"]]["is_open"])
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": open_d["id"], "quantity": 1}).status_code == 200
    cid = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": cid}).json()
    assert placed["status"] == "PLACED"

    oid = placed["order_id"]
    assert client.get(f"/api/orders/{oid}", headers=headers).json()["status"] == "PLACED"
    cancelled = client.post(f"/api/orders/{oid}/cancel", headers=headers).json()
    assert cancelled["status"] == "CANCELLED"

def test_mcp_endpoint_requires_auth_and_lists_tools(client):
    assert client.post("/mcp", json={}).status_code == 401
    token = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}).json()["token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init_req = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1.0"}}
    }
    res = client.post("/mcp", headers=headers, json=init_req)
    assert res.status_code == 200

    tools_res = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert tools_res.status_code == 200
    names = {t["name"] for t in tools_res.json()["result"]["tools"]}
    assert {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
            "preview_order", "place_order", "track_order", "cancel_order"} <= names

    call_res = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "search_restaurants", "arguments": {"veg_only": True, "max_price": 300}}
    })
    assert call_res.status_code == 200
    payload = json.loads(call_res.json()["result"]["content"][0]["text"])
    assert len(payload["dishes"]) > 0
    assert all(d["price"] <= 300 and "peanut" not in d["allergens"] for d in payload["dishes"])

def test_web_ui_and_chat_endpoint(client):
    health = client.get("/api/health").json()
    assert health["framework"] == "fastapi"
    assert health["agent"] == "langgraph"
    assert health["database"] in ("postgres", "supabase", "sqlite")

    res = client.get("/", follow_redirects=False)
    assert res.status_code in (302, 307)
    assert res.headers["location"].startswith("https://aiopen-mu.vercel.app")

    token = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    chat = client.post("/api/chat", headers={"Authorization": f"Bearer {token}"},
                       json={"messages": [{"role": "user", "content": "hi"}]})
    assert chat.status_code == 200
    assert "data: " in chat.text


def test_live_url_fallbacks_and_no_mcp_fallback(client, monkeypatch, caplog):
    from pathlib import Path
    import logging
    assert "127.0.0.1" not in Path("web/next.config.mjs").read_text()
    assert "localhost" not in Path("web/next.config.mjs").read_text()
    assert "127.0.0.1" not in Path("server.py").read_text()

    token = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    async def fail_ping(self):
        return False
    monkeypatch.setattr(server.agent.MCPToolExecutor, "ping", fail_ping)
    with caplog.at_level(logging.ERROR):
        r = client.post("/api/chat", headers={"Authorization": f"Bearer {token}"},
                        json={"messages": [{"role": "user", "content": "hi"}]})
        assert r.status_code == 200
        assert '"type": "error"' in r.text
        assert "MCP_UNAVAILABLE" in r.text
    assert any("ping failed" in rec.message.lower() for rec in caplog.records)

def test_per_user_cart_and_order_isolation(client):
    u1_tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "address": "MG Road"}).json()["token"]
    u2_tok = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "address": "Koramangala"}).json()["token"]
    h1 = {"Authorization": f"Bearer {u1_tok}"}
    h2 = {"Authorization": f"Bearer {u2_tok}"}

    open_d = next(d for d in core.D.values()
                  if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"])
    client.post("/api/cart/items", headers=h1, json={"dish_id": open_d["id"], "quantity": 1})

    # User 2's cart must remain empty
    assert client.get("/api/cart", headers=h2).json()["items"] == []

    # User 1 places an order
    cid = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
    oid = client.post("/api/orders", headers=h1, json={"confirmation_id": cid}).json()["order_id"]

    # User 2 cannot track, list, or cancel User 1's order
    assert client.get(f"/api/orders/{oid}", headers=h2).status_code == 400
    assert client.post(f"/api/orders/{oid}/cancel", headers=h2).status_code == 400
    assert client.get("/api/orders", headers=h2).json()["orders"] == []

def test_m2_search_filters_and_order_simulator_lifecycle(client, monkeypatch):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}

    # Search with cuisine, veg_only, max_price, min_rating, max_eta
    res = client.get("/api/dishes?cuisine=South%20Indian&veg_only=true&max_price=350&min_rating=4.0&max_eta=45", headers=h)
    assert res.status_code == 200
    dishes = res.json()["dishes"]
    assert len(dishes) > 0
    for d in dishes:
        assert d["cuisine"] == "South Indian"
        assert d["price"] <= 350
        assert d["rating"] >= 4.0
        assert d["eta_minutes"] <= 45
        assert core.D[d["dish_id"]]["veg_type"] == "veg"

    # Place an order and step through the simulator lifecycle
    t0 = 1_700_000_000.0
    monkeypatch.setattr(core.time, "time", lambda: t0)
    client.post("/api/cart/items", headers=h, json={"dish_id": dishes[0]["dish_id"], "quantity": 1})
    cid = client.post("/api/orders/preview", headers=h).json()["confirmation_id"]
    oid = client.post("/api/orders", headers=h, json={"confirmation_id": cid}).json()["order_id"]

    for offset, expected in [(0, "PLACED"), (15, "ACCEPTED"), (30, "PREPARING"), (60, "OUT_FOR_DELIVERY"), (90, "DELIVERED")]:
        monkeypatch.setattr(core.time, "time", lambda o=offset: t0 + o)
        assert client.get(f"/api/orders/{oid}", headers=h).json()["status"] == expected

    # Cannot cancel once PREPARING/DELIVERED
    assert client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 400
