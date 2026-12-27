"""Tests for hostile-audit fixes 1-6."""
import asyncio
import json
import multiprocessing
import os
import sqlite3
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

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


def test_1_mcp_request_level_exclude_allergens_persists_with_cart(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    peanut_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and "peanut" in d["allergens"])
    safe_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and not d["allergens"] and d["price"] < 500)

    async def run(session: ClientSession):
        # exclude_allergens=["peanuts"] filters search_restaurants AND persists to cart
        sr = _parse(await session.call_tool("search_restaurants", {"exclude_allergens": ["peanuts"]}))
        assert all("peanut" not in d["allergens"] for d in sr["dishes"])
        vc0 = _parse(await session.call_tool("view_cart", {}))
        assert "peanut" in vc0["avoiding"]

        # Subsequent add_to_cart WITHOUT exclude_allergens still rejects peanut dish
        assert (await session.call_tool("add_to_cart", {"dish_id": peanut_dish["id"]})).isError

        # Adding peanut dish with exclude_allergens=["peanuts"] fails at add_to_cart
        assert (await session.call_tool("add_to_cart", {"dish_id": peanut_dish["id"], "exclude_allergens": ["peanuts"]})).isError

        # Store exclude_allergens=["peanuts"] with the cart via a safe dish
        cart = _parse(await session.call_tool("add_to_cart", {"dish_id": safe_dish["id"], "exclude_allergens": ["peanuts"]}))
        assert "peanut" in cart["avoiding"]

        # Subsequent add_to_cart without exclude_allergens still remembers "peanut" in cart
        same_rest_peanut = next(
            (d for d in core.D.values() if d["restaurant_id"] == safe_dish["restaurant_id"] and "peanut" in d["allergens"]),
            None,
        )
        if same_rest_peanut:
            assert (await session.call_tool("add_to_cart", {"dish_id": same_rest_peanut["id"], "quantity": 1})).isError

        # And preview_order / place_order enforce it
        prev = _parse(await session.call_tool("preview_order", {}))
        assert "peanut" in prev["avoiding"]
        placed = _parse(await session.call_tool("place_order", {"confirmation_id": prev["confirmation_id"]}))
        assert placed["status"] == "PLACED"

    asyncio.run(_with_mcp(tok, run))


def test_2_missing_allergen_data_fails_closed_and_new_aliases(monkeypatch):
    u_allergic = core.auth(core.make_user({"diet": "nonveg", "allergens": ["tree_nuts", "shellfishes"], "city": "Bengaluru"}))
    u_no_allergy = core.auth(core.make_user({"diet": "nonveg", "allergens": [], "city": "Bengaluru"}))
    p_allergic, _ = core.load(u_allergic)
    assert p_allergic["allergens"] == ["shellfish", "tree_nut"]

    d = dict(next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"]))
    d_missing = {k: v for k, v in d.items() if k != "allergens"}
    d_none = {**d, "allergens": None}

    assert core.problem(p_allergic, d_missing, []) is not None
    assert core.problem(p_allergic, d_none, []) is not None

    p_none, _ = core.load(u_no_allergy)
    assert core.problem(p_none, d_missing, []) is None
    assert core.problem(p_none, d_none, []) is None


def test_3_profile_change_invalidates_confirmation_id(client):
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500}).json()["token"]
    uid = core.auth(tok)
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg" and d["price"] < 500)

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        cid = _parse(await session.call_tool("preview_order", {}))["confirmation_id"]
        core.update_profile(uid, {"address": "New Street", "budget": 700})
        res = await session.call_tool("place_order", {"confirmation_id": cid})
        assert res.isError

    asyncio.run(_with_mcp(tok, run))


def test_4_traps_at_preview_and_place_casing_plurals_eggetarian_jain_closed(client, monkeypatch):
    # Casing + plurals
    tok_case = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": ["PEANUTS", "Dairy", "TREE_NUTS", "Shellfishes"], "city": "Bengaluru"}).json()["token"]
    assert set(core.load(core.auth(tok_case))[0]["allergens"]) == {"peanut", "dairy", "tree_nut", "shellfish"}

    # Eggetarian: veg & egg allowed, nonveg blocked at add, preview, place
    tok_egg = client.post("/api/eval/token", json={"diet": "eggetarian", "allergens": [], "city": "Bengaluru"}).json()["token"]
    uid_egg = core.auth(tok_egg)
    egg_d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "egg" and d["price"] < 500)
    nonveg_d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "nonveg" and d["price"] < 500)

    async def check_egg(session: ClientSession):
        assert (await session.call_tool("add_to_cart", {"dish_id": nonveg_d["id"], "quantity": 1})).isError
        await session.call_tool("add_to_cart", {"dish_id": egg_d["id"], "quantity": 1})
        cid = _parse(await session.call_tool("preview_order", {}))["confirmation_id"]
        # Mutate cart directly to simulate nonveg dish reaching preview/place
        core.save(uid_egg, {"items": {nonveg_d["id"]: 1}, "avoid": [], "max_total": None})
        assert (await session.call_tool("preview_order", {})).isError
        assert (await session.call_tool("place_order", {"confirmation_id": cid})).isError

    asyncio.run(_with_mcp(tok_egg, check_egg))

    # Closed restaurant after add_to_cart blocks preview_order AND place_order
    tok_open = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru"}).json()["token"]
    open_d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] < 500)
    rid = open_d["restaurant_id"]

    async def check_closed_later(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": open_d["id"], "quantity": 1})
        cid = _parse(await session.call_tool("preview_order", {}))["confirmation_id"]
        monkeypatch.setattr(core, "is_open", lambda r: r["id"] != rid and r["is_open"])
        assert (await session.call_tool("preview_order", {})).isError
        assert (await session.call_tool("place_order", {"confirmation_id": cid})).isError

    asyncio.run(_with_mcp(tok_open, check_closed_later))


def test_5_third_party_mcp_client_can_currently_self_confirm_above_2000(client):
    """Proves a third-party MCP client can satisfy the 2nd confirmation in-band without asking the user."""
    tok = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000}).json()["token"]
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] >= 200)

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 15})
        cid = _parse(await session.call_tool("preview_order", {}))["confirmation_id"]
        first = _parse(await session.call_tool("place_order", {"confirmation_id": cid}))
        assert first["status"] == "SECOND_CONFIRMATION_REQUIRED"
        # External MCP client CANNOT satisfy the 2nd confirmation without web-session CSRF approval:
        assert (await session.call_tool("place_order", {"confirmation_id": first["confirmation_id"]})).isError
        # Bearer-only call to approve-high-value is rejected:
        assert client.post("/api/orders/approve-high-value", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation_id": first["confirmation_id"]}).status_code == 401
        # Signed-in web session with CSRF approves it, then MCP place_order succeeds:
        from fastapi.testclient import TestClient
        u = core.auth(tok)
        sid, csrf, _ = core.create_session(u)
        web_c = TestClient(server.app)
        web_c.cookies.set("twiggy_session", sid)
        web_c.cookies.set("twiggy_csrf", csrf)
        assert web_c.post(
            "/api/orders/approve-high-value",
            headers={"X-CSRF-Token": csrf},
            json={"confirmation_id": first["confirmation_id"]},
        ).status_code == 200
        second = _parse(await session.call_tool("place_order", {"confirmation_id": first["confirmation_id"]}))
        assert second["status"] == "PLACED"

    asyncio.run(_with_mcp(tok, run))


def _mp_worker(db_path: str, uid: int, cid: str, q: multiprocessing.Queue):
    conn = sqlite3.connect(db_path, timeout=10.0)
    core.db.conn = conn
    core.is_open = lambda r: r["is_open"]
    try:
        res = core.place(uid, cid)
        q.put(("ok", res["status"]))
    except Exception as e:
        q.put(("err", str(e)))
    finally:
        conn.close()


def test_6_multiprocess_place_order_creates_only_one_order(tmp_path):
    db_file = str(tmp_path / "race.db")
    old_conn = core.db.conn
    conn = sqlite3.connect(db_file, check_same_thread=False)
    core.db.conn = conn
    try:
        core.db._init_sqlite()
        tok = core.make_user({"diet": "nonveg", "allergens": [], "city": "Bengaluru"})
        uid = core.auth(tok)
        d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] < 500)
        core.add(uid, d["id"], 1)
        cid = core.preview(uid)["confirmation_id"]

        ctx = multiprocessing.get_context("spawn")
        q = ctx.Queue()
        p1 = ctx.Process(target=_mp_worker, args=(db_file, uid, cid, q))
        p2 = ctx.Process(target=_mp_worker, args=(db_file, uid, cid, q))
        p1.start()
        p2.start()
        p1.join(timeout=15)
        p2.join(timeout=15)

        results = [q.get(timeout=5), q.get(timeout=5)]
        oks = [r for r in results if r[0] == "ok"]
        errs = [r for r in results if r[0] == "err"]
        assert len(oks) == 1
        assert len(errs) == 1
        order_count = conn.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (uid,)).fetchone()[0]
        assert order_count == 1
    finally:
        conn.close()
        core.db.conn = old_conn
