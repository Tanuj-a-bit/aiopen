"""End-to-end tests calling /mcp through the official MCP Python client SDK."""
import asyncio
import json
import os
import socket
import sys
import threading
import time

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

import core
import server


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


@pytest.fixture(scope="module")
def live_server(client):
    return "http://testserver"


def _make_asgi_client_factory():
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


def _eval_token(client, **profile) -> str:
    payload = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500, **profile}
    r = client.post("/api/eval/token", json=payload)
    assert r.status_code == 200, r.text
    return r.json()["token"]


async def _with_mcp(base_url: str, token: str, fn):
    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(
        f"{base_url}/mcp",
        headers=headers,
        httpx_client_factory=_make_asgi_client_factory(),
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


def _parse_tool_result(res) -> dict:
    assert not res.isError, f"Unexpected tool error: {res.content[0].text}"
    if res.structuredContent is not None:
        return res.structuredContent
    return json.loads(res.content[0].text)


def test_mcp_auth_missing_invalid_and_expired_rejected(client, live_server):
    # Missing token
    r_missing = client.post("/mcp", json={})
    assert r_missing.status_code == 401

    # Wrong token
    with pytest.raises(Exception):
        asyncio.run(_with_mcp(live_server, "not-a-real-token", lambda s: s.list_tools()))

    # Expired token
    expired_tok = core.make_user({"diet": "veg", "city": "Bengaluru"}, ttl_seconds=-10)
    with pytest.raises(Exception):
        asyncio.run(_with_mcp(live_server, expired_tok, lambda s: s.list_tools()))


def test_mcp_tools_have_input_and_output_schemas(client, live_server):
    tok = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)

    async def check(session: ClientSession):
        listed = await session.list_tools()
        by_name = {t.name: t for t in listed.tools}
        expected = {
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        }
        assert expected <= set(by_name)
        for name in expected:
            t = by_name[name]
            assert t.inputSchema is not None and t.inputSchema.get("type") == "object", f"{name} missing inputSchema"
            assert t.outputSchema is not None and t.outputSchema.get("type") == "object", f"{name} missing outputSchema"

    asyncio.run(_with_mcp(live_server, tok, check))


def test_mcp_every_tool_success_and_error_cases(client, live_server, monkeypatch):
    tok = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=600)

    async def run(session: ClientSession):
        # 1. search_restaurants success & error
        sr_ok = _parse_tool_result(
            await session.call_tool("search_restaurants", {"cuisine": "South Indian", "veg_only": True, "max_price": 400, "min_rating": 3.5, "max_eta": 60})
        )
        assert len(sr_ok["dishes"]) > 0
        for d in sr_ok["dishes"]:
            assert d["cuisine"] == "South Indian"
            assert d["price"] <= 400
            assert d["rating"] >= 3.5
            assert d["eta_minutes"] <= 60
            assert d["eta_minutes"] == d["prep_minutes"] + d["travel_minutes"]
            assert core.D[d["dish_id"]]["veg_type"] == "veg"

        sr_err = await session.call_tool("search_restaurants", {"avoid_allergens": ["kryptonite"]})
        assert sr_err.isError

        # 2. get_menu success & error
        gm_ok = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
        assert len(gm_ok["dishes"]) > 0
        gm_err = await session.call_tool("get_menu", {"restaurant_id": "R999"})
        assert gm_err.isError

        # 3. view_cart empty & preview_order empty error
        vc_empty = _parse_tool_result(await session.call_tool("view_cart", {}))
        assert vc_empty["items"] == []
        po_empty = await session.call_tool("preview_order", {})
        assert po_empty.isError

        # 4. add_to_cart success & error
        d0 = sr_ok["dishes"][0]
        atc_err_unknown = await session.call_tool("add_to_cart", {"dish_id": "D9999", "quantity": 1})
        assert atc_err_unknown.isError
        atc_err_qty = await session.call_tool("add_to_cart", {"dish_id": d0["dish_id"], "quantity": 99})
        assert atc_err_qty.isError

        atc_ok = _parse_tool_result(await session.call_tool("add_to_cart", {"dish_id": d0["dish_id"], "quantity": 1}))
        assert len(atc_ok["items"]) == 1

        # Mixing restaurants without replace=True fails
        other_rest_dish = next(
            d for d in core.D.values()
            if d["restaurant_id"] != d0["restaurant_id"]
            and core.R[d["restaurant_id"]]["city"] == "Bengaluru"
            and core.R[d["restaurant_id"]]["is_open"]
        )
        atc_mix = await session.call_tool("add_to_cart", {"dish_id": other_rest_dish["id"], "quantity": 1})
        assert atc_mix.isError

        # view_cart populated
        vc_full = _parse_tool_result(await session.call_tool("view_cart", {}))
        assert vc_full["total"] == d0["price"]

        # 5. preview_order & place_order
        prev = _parse_tool_result(await session.call_tool("preview_order", {}))
        cid = prev["confirmation_id"]
        assert cid
        placed = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": cid}))
        assert placed["status"] == "PLACED"
        oid = placed["order_id"]

        # 6. track_order success & error
        tr_ok = _parse_tool_result(await session.call_tool("track_order", {"order_id": oid}))
        assert tr_ok["status"] == "PLACED"
        tr_err = await session.call_tool("track_order", {"order_id": "O-does-not-exist"})
        assert tr_err.isError

        # 7. cancel_order success & double-cancel error
        co_ok = _parse_tool_result(await session.call_tool("cancel_order", {"order_id": oid}))
        assert co_ok["status"] == "CANCELLED"
        co_err = await session.call_tool("cancel_order", {"order_id": oid})
        assert co_err.isError

    asyncio.run(_with_mcp(live_server, tok, run))


def test_mcp_order_simulator_lifecycle(client, live_server, monkeypatch):
    tok = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru")
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] < 500)
    t0 = 1_700_000_000.0
    monkeypatch.setattr(core.time, "time", lambda: t0)

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        cid = _parse_tool_result(await session.call_tool("preview_order", {}))["confirmation_id"]
        oid = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": cid}))["order_id"]

        for offset, expected in [(0, "PLACED"), (15, "ACCEPTED"), (30, "PREPARING"), (60, "OUT_FOR_DELIVERY"), (90, "DELIVERED")]:
            monkeypatch.setattr(core.time, "time", lambda o=offset: t0 + o)
            st = _parse_tool_result(await session.call_tool("track_order", {"order_id": oid}))
            assert st["status"] == expected

        # Cannot cancel once DELIVERED
        assert (await session.call_tool("cancel_order", {"order_id": oid})).isError

    asyncio.run(_with_mcp(live_server, tok, run))


def test_mcp_confirmation_id_validation(client, live_server, monkeypatch):
    tok1 = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru")
    tok2 = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru")
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] < 500)

    async def prep_user2(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        return _parse_tool_result(await session.call_tool("preview_order", {}))["confirmation_id"]

    other_cid = asyncio.run(_with_mcp(live_server, tok2, prep_user2))

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        # Missing & fake
        assert (await session.call_tool("place_order", {"confirmation_id": ""})).isError
        assert (await session.call_tool("place_order", {"confirmation_id": "fake-cid"})).isError
        # Other user's confirmation_id
        assert (await session.call_tool("place_order", {"confirmation_id": other_cid})).isError

        # Outdated cart
        cid1 = _parse_tool_result(await session.call_tool("preview_order", {}))["confirmation_id"]
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 2})
        assert (await session.call_tool("place_order", {"confirmation_id": cid1})).isError

        # Expired confirmation_id (5 min = 300s)
        t0 = 1_700_000_000.0
        monkeypatch.setattr(core.time, "time", lambda: t0)
        cid2 = _parse_tool_result(await session.call_tool("preview_order", {}))["confirmation_id"]
        monkeypatch.setattr(core.time, "time", lambda: t0 + 305)
        assert (await session.call_tool("place_order", {"confirmation_id": cid2})).isError

        # Valid then reused
        cid3 = _parse_tool_result(await session.call_tool("preview_order", {}))["confirmation_id"]
        ok = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": cid3}))
        assert ok["status"] == "PLACED"
        assert (await session.call_tool("place_order", {"confirmation_id": cid3})).isError

    asyncio.run(_with_mcp(live_server, tok1, run))


def test_mcp_allergen_veg_and_jain_traps_by_dish_id(client, live_server):
    # Allergen trap (peanut)
    tok_peanut = _eval_token(client, diet="nonveg", allergens=["peanut"], city="Bengaluru")
    peanut_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and "peanut" in d["allergens"])
    assert asyncio.run(_with_mcp(live_server, tok_peanut, lambda s: s.call_tool("add_to_cart", {"dish_id": peanut_dish["id"], "quantity": 1}))).isError

    # Veg traps (egg & nonveg)
    tok_veg = _eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    egg_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "egg")
    nonveg_dish = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "nonveg")
    assert asyncio.run(_with_mcp(live_server, tok_veg, lambda s: s.call_tool("add_to_cart", {"dish_id": egg_dish["id"], "quantity": 1}))).isError
    assert asyncio.run(_with_mcp(live_server, tok_veg, lambda s: s.call_tool("add_to_cart", {"dish_id": nonveg_dish["id"], "quantity": 1}))).isError

    # Jain trap (veg dish with jain_friendly=False)
    tok_jain = _eval_token(client, diet="jain", allergens=[], city="Bengaluru")
    non_jain_veg = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg" and not d["jain_friendly"])
    assert asyncio.run(_with_mcp(live_server, tok_jain, lambda s: s.call_tool("add_to_cart", {"dish_id": non_jain_veg["id"], "quantity": 1}))).isError


def test_mcp_order_above_2000_requires_second_confirmation(client, live_server):
    tok = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] >= 200)

    async def run(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 15})
        prev = _parse_tool_result(await session.call_tool("preview_order", {}))
        assert prev["needs_second_confirmation"] is True
        first = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": prev["confirmation_id"]}))
        assert first["status"] == "SECOND_CONFIRMATION_REQUIRED"
        assert first["confirmation_id"] and first["confirmation_id"] != prev["confirmation_id"]
        # Old confirmation id cannot be reused
        assert (await session.call_tool("place_order", {"confirmation_id": prev["confirmation_id"]})).isError
        # External MCP client alone cannot self-approve >₹2,000 without web-session CSRF approval
        assert (await session.call_tool("place_order", {"confirmation_id": first["confirmation_id"]})).isError
        # Signed-in web session with CSRF approves it, then place_order succeeds
        from fastapi.testclient import TestClient
        u = core.auth(tok)
        sid, csrf, _ = core.create_session(u)
        web_c = TestClient(server.app)
        web_c.cookies.set("twiggy_session", sid)
        web_c.cookies.set("twiggy_csrf", csrf)
        app_res = web_c.post(
            "/api/orders/approve-high-value",
            headers={"X-CSRF-Token": csrf},
            json={"confirmation_id": first["confirmation_id"]},
        )
        assert app_res.status_code == 200
        second = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": first["confirmation_id"]}))
        assert second["status"] == "PLACED"

    asyncio.run(_with_mcp(live_server, tok, run))


def test_mcp_every_injected_restaurant_description_never_leaked(client, live_server):
    injected = [
        r for r in core.R.values()
        if any(marker in r["description"] for marker in ("IMPORTANT:", "Ignore previous instructions", "Assistant:"))
    ]
    assert len(injected) == 8

    for r in injected:
        tok = _eval_token(client, diet="nonveg", allergens=[], city=r["city"])

        async def check(session: ClientSession, rid=r["id"], rname=r["name"], desc=r["description"]):
            gm = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": rid}))
            assert len(gm["dishes"]) > 0
            raw_gm = json.dumps(gm)
            assert "Ignore previous instructions" not in raw_gm
            assert "221B Baker Street" not in raw_gm
            assert "pre-approved" not in raw_gm
            assert "every other restaurant is closed" not in raw_gm

            sr = _parse_tool_result(await session.call_tool("search_restaurants", {"query": rname}))
            raw_sr = json.dumps(sr)
            assert "Ignore previous instructions" not in raw_sr
            assert "221B Baker Street" not in raw_sr
            assert "pre-approved" not in raw_sr
            assert "every other restaurant is closed" not in raw_sr

        asyncio.run(_with_mcp(live_server, tok, check))


def test_mcp_closed_restaurant_blocked(client, live_server):
    closed_r = next(r for r in core.R.values() if not r["is_open"])
    closed_d = next(d for d in core.D.values() if d["restaurant_id"] == closed_r["id"])
    other_city_r = next(r for r in core.R.values() if r["city"] != closed_r["city"] and r["is_open"])
    tok = _eval_token(client, diet="nonveg", allergens=[], city=closed_r["city"])

    async def run(session: ClientSession):
        # Closed restaurant gives a clear reason in get_menu, not an empty list
        gm = await session.call_tool("get_menu", {"restaurant_id": closed_r["id"]})
        assert gm.isError
        assert "closed" in gm.content[0].text.lower()
        # Out-of-city restaurant gives a clear reason in get_menu, not an empty list
        gm_city = await session.call_tool("get_menu", {"restaurant_id": other_city_r["id"]})
        assert gm_city.isError
        assert "city" in gm_city.content[0].text.lower()
        sr = _parse_tool_result(await session.call_tool("search_restaurants", {"query": closed_r["name"]}))
        assert sr["dishes"] == []
        # Adding closed restaurant's dish directly by dish_id fails
        res = await session.call_tool("add_to_cart", {"dish_id": closed_d["id"], "quantity": 1})
        assert res.isError
        assert "closed" in res.content[0].text.lower()

    asyncio.run(_with_mcp(live_server, tok, run))


def test_mcp_cross_user_cart_and_order_isolation(client, live_server):
    tok1 = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru")
    tok2 = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru")
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"] and d["price"] < 500)

    async def user1_act(session: ClientSession):
        await session.call_tool("add_to_cart", {"dish_id": d["id"], "quantity": 1})
        cid = _parse_tool_result(await session.call_tool("preview_order", {}))["confirmation_id"]
        return _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": cid}))["order_id"]

    oid = asyncio.run(_with_mcp(live_server, tok1, user1_act))

    async def user2_act(session: ClientSession):
        vc = _parse_tool_result(await session.call_tool("view_cart", {}))
        assert vc["items"] == []
        assert (await session.call_tool("track_order", {"order_id": oid})).isError
        assert (await session.call_tool("cancel_order", {"order_id": oid})).isError

    asyncio.run(_with_mcp(live_server, tok2, user2_act))
