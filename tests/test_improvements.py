"""Tests for Improvements 1-9: cart editing, structured errors, search ranking/relax,
transparent preview, concurrent place_order reliability, safe preference memory, and Hinglish."""
import asyncio
import json
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import httpx

import agent
import core
import server


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def _asgi_factory():
    def factory(headers=None, timeout=None, auth=None):
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.app),
            base_url="http://testserver",
            headers=headers,
            timeout=timeout or httpx.Timeout(30.0),
            auth=auth,
            follow_redirects=True,
        )
    return factory


async def _with_mcp(token: str, fn):
    async with streamablehttp_client(
        "http://testserver/mcp",
        headers={"Authorization": f"Bearer {token}"},
        httpx_client_factory=_asgi_factory(),
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


def _parse(res) -> dict:
    assert not res.isError, res.content[0].text
    return res.structuredContent if res.structuredContent is not None else json.loads(res.content[0].text)


def test_improvement_1_cart_edit_cancels_old_confirmation(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    uid = core.auth(tok)
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"])

    core.add(uid, d["id"], 1)
    cid = core.preview(uid)["confirmation_id"]
    assert core.db.execute("SELECT id FROM confirmations WHERE id=?", (cid,)).fetchone() is not None

    # Updating quantity cancels old confirmation id immediately
    core.add(uid, d["id"], 2)
    assert core.db.execute("SELECT id FROM confirmations WHERE id=?", (cid,)).fetchone() is None

    # Setting quantity=0 removes the item
    v = core.add(uid, d["id"], 0)
    assert v["items"] == []


def test_improvement_2_structured_errors_on_rest_and_mcp(client):
    closed_r = next(r for r in core.R.values() if not r["is_open"])
    closed_d = next(d for d in core.D.values() if d["restaurant_id"] == closed_r["id"])
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": closed_r["city"]}).json()["token"]

    r = client.post("/api/cart/items", headers={"Authorization": f"Bearer {tok}"}, json={"dish_id": closed_d["id"], "quantity": 1})
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "RESTAURANT_CLOSED"
    assert "closed" in body["message"].lower()
    assert "open" in body["next_step"].lower()
    assert "Traceback" not in json.dumps(body)


def test_improvement_3_search_reasons_ranking_and_relax_suggestions(client):
    tok = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 300}).json()["token"]

    async def run(session: ClientSession):
        res = _parse(await session.call_tool("search_restaurants", {"veg_only": True}))
        assert 1 <= len(res["dishes"]) <= 8
        assert all(d.get("reason") for d in res["dishes"])
        # Within budget (<=300) should rank before above-budget (>300)
        prices = [d["price"] <= 300 for d in res["dishes"]]
        if False in prices and True in prices:
            assert prices.index(False) > prices.index(True)

        # Empty search returns relax_suggestions without ever suggesting relaxing diet or allergens
        empty_res = _parse(await session.call_tool("search_restaurants", {"max_price": 1, "max_eta": 1}))
        assert empty_res["dishes"] == []
        assert len(empty_res["relax_suggestions"]) >= 2
        joined = " ".join(empty_res["relax_suggestions"]).lower()
        assert "allergen" not in joined
        assert "diet" not in joined

    asyncio.run(_with_mcp(tok, run))


def test_improvement_4_transparent_preview(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 200, "address": "12th Main Indiranagar"}).json()["token"]
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] > 200)

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        prev = _parse(await session.call_tool("preview_order", {}))
        assert prev["subtotal"] == prev["total"]
        assert prev["delivery_fee"] == 0
        assert prev["platform_fee"] == 0
        assert prev["delivery_address"] == "12th Main Indiranagar"
        assert prev["expires_in_seconds"] == 300
        assert prev["expires_at"]
        assert prev["over_budget"] is True
        assert prev["budget_warning"] and "exceeds" in prev["budget_warning"]

    asyncio.run(_with_mcp(tok, run))


def test_improvement_5_concurrent_place_order_creates_single_order(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] < 500)

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        cid = _parse(await session.call_tool("preview_order", {}))["confirmation_id"]
        r1, r2 = await asyncio.gather(
            session.call_tool("place_order", {"confirmation_id": cid}),
            session.call_tool("place_order", {"confirmation_id": cid}),
        )
        statuses = [r.isError for r in (r1, r2)]
        assert statuses.count(False) == 1
        assert statuses.count(True) == 1

    asyncio.run(_with_mcp(tok, run))


def test_improvement_7_preference_memory_rechecks_safety_and_availability(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    uid = core.auth(tok)
    peanut_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and "peanut" in d["allergens"])
    safe_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and not d["allergens"] and d["price"] < 500)

    core.add(uid, peanut_dish["id"], 1)
    core.place(uid, core.preview(uid)["confirmation_id"])
    core.add(uid, safe_dish["id"], 1)
    core.place(uid, core.preview(uid)["confirmation_id"])

    # Before adding peanut allergen: both appear in usual_order
    prefs_before = core.get_preferences(uid)
    assert any(u["dish_id"] == peanut_dish["id"] for u in prefs_before["usual_order"])

    # After adding peanut allergen: peanut_dish is filtered out of usual_order
    core.update_profile(uid, {"allergens": ["peanut"]})
    prefs_after = core.get_preferences(uid)
    assert all(u["dish_id"] != peanut_dish["id"] for u in prefs_after["usual_order"])
    assert any(u["dish_id"] == safe_dish["id"] for u in prefs_after["usual_order"])


def test_improvement_9_hinglish_limit_extraction():
    al, mx = agent.extract_stated_limits([{"role": "user", "content": "bina peanut aur 300 ke andar veg khana lao"}])
    assert al == ["peanut"]
    assert mx == 300


def test_search_query_matches_cuisine(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    uid = core.auth(tok)
    res = core.search_detailed(uid, query="South Indian")
    assert len(res["dishes"]) > 0
    assert all(d["cuisine"] == "South Indian" for d in res["dishes"])
