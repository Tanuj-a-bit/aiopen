import asyncio
import json
import os
import sys
import threading

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.types import ElicitResult

import agent
import core
import server


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def _open_rest(city="Pune"):
    return next(r for r in core.R.values() if r["city"] == city and r["is_open"])


def test_bug1_mcp_elicitation_rejects_when_declined_and_accepts_when_confirmed():
    tok = core.make_user({"diet": "nonveg", "city": "Pune", "budget": 500})
    u = core.auth(tok)
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"])
    core.add(u, d["id"], 1)
    cid = core.preview(u)["confirmation_id"]

    class FakeSession:
        def check_client_capability(self, cap):
            return True

    class FakeCtx:
        def __init__(self, action, confirm=False):
            self.session = FakeSession()
            self.request_context = type("RC", (), {"request": type("Req", (), {"headers": {"authorization": f"Bearer {tok}"}})()})()
            self._action = action
            self._confirm = confirm

        async def elicit(self, message, schema):
            data = schema(confirm=self._confirm) if self._action == "accept" else None
            return ElicitResult(action=self._action, content={"confirm": self._confirm} if data else None) if False else type(
                "Res", (), {"action": self._action, "data": data}
            )()

    with pytest.raises(core.TwiggyError, match="not approved"):
        asyncio.run(server.place_order(FakeCtx("decline"), cid))
    assert core.list_orders(u) == []

    placed = asyncio.run(server.place_order(FakeCtx("accept", confirm=True), cid))
    assert placed.status == "PLACED"
    assert len(core.list_orders(u)) == 1


def test_bug2_genie_yes_cannot_place_mcp_or_other_chat_preview(monkeypatch):
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"])
    core.add(u, d["id"], 1)
    # Preview created over MCP/REST (no chat_id)
    core.preview(u)

    async def run_chat(cid):
        return [
            e async for e in agent.stream_chat(
                u,
                [{"role": "assistant", "content": "Preview ready. Reply yes."}, {"role": "user", "content": "yes"}],
                chat_id=cid,
            )
        ]

    # Must NOT place an MCP/REST preview from Genie chat
    class NoLLM:
        def __init__(self, **_):
            async def create(**_):
                async def chunks():
                    yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": "No preview in this chat.", "tool_calls": None})()})()]})()
                return chunks()
            self.chat = type("Ct", (), {"completions": type("Co", (), {"create": staticmethod(create)})})

    monkeypatch.setattr(agent, "AsyncOpenAI", NoLLM)
    evs_mcp = asyncio.run(run_chat("chat-session-A"))
    assert not any(e["type"] == "order" for e in evs_mcp)
    assert core.list_orders(u) == []

    # Preview bound to chat-session-A cannot be placed from chat-session-B
    p = core.preview(u, chat_id="chat-session-A")
    evs_b = asyncio.run(run_chat("chat-session-B"))
    assert not any(e["type"] == "order" for e in evs_b)
    assert core.list_orders(u) == []

    # Preview bound to chat-session-A CAN be placed from chat-session-A
    evs_a = asyncio.run(run_chat("chat-session-A"))
    assert any(e["type"] == "order" for e in evs_a)
    assert len(core.list_orders(u)) == 1


def test_bug3_veg_host_can_checkout_group_with_guest_nonveg_item():
    r = _open_rest("Pune")
    nonveg_dish = next((d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["veg_type"] == "nonveg"), None)
    if not nonveg_dish:
        pytest.skip("No nonveg dish in open Pune restaurant")
    host_uid = core.auth(core.make_user({"diet": "veg", "allergens": ["dairy"], "city": "Pune"}))
    g = core.create_group_order(host_uid, r["id"])
    core.add_group_item(g["group_id"], "Sam", "nonveg", [], nonveg_dish["id"], 1)
    prev = core.preview_group_order(host_uid, g["group_id"])
    res = core.place_group_order(host_uid, g["group_id"], prev["confirmation_id"])
    if res["status"] == "SECOND_CONFIRMATION_REQUIRED":
        res = core.place_group_order(host_uid, g["group_id"], res["confirmation_id"])
    assert res["status"] == "PLACED"


def test_bug4_place_group_order_bound_to_group_and_items():
    r = _open_rest("Pune")
    veg_dishes = [d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["veg_type"] == "veg"]
    assert len(veg_dishes) >= 2
    host_uid = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))

    # Personal cart preview must NOT place or close the group order
    core.add(host_uid, veg_dishes[0]["id"], 1)
    personal_cid = core.preview(host_uid)["confirmation_id"]

    g = core.create_group_order(host_uid, r["id"])
    core.add_group_item(g["group_id"], "Host", "nonveg", [], veg_dishes[0]["id"], 1)
    with pytest.raises(core.TwiggyError):
        core.place_group_order(host_uid, g["group_id"], personal_cid)
    assert core.get_group_order(g["group_id"])["closed"] is False

    # Group preview invalidated when guest adds another item
    group_cid = core.preview_group_order(host_uid, g["group_id"])["confirmation_id"]
    core.add_group_item(g["group_id"], "Guest", "nonveg", [], veg_dishes[1]["id"], 1)
    with pytest.raises(core.TwiggyError):
        core.place_group_order(host_uid, g["group_id"], group_cid)
    assert core.get_group_order(g["group_id"])["closed"] is False


def test_confirmed_group_csrf_and_concurrent_guests():
    client = TestClient(server.app)
    r = _open_rest("Pune")
    d = next(d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["veg_type"] == "veg")
    host_uid = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    sid, csrf, _ = core.create_session(host_uid)
    client.cookies.set("twiggy_session", sid)
    client.cookies.set("twiggy_csrf", csrf)

    # Missing CSRF header must be rejected with 401
    assert client.post("/api/group-orders", json={"restaurant_id": r["id"]}).status_code == 401

    g = core.create_group_order(host_uid, r["id"])
    assert client.post(f"/api/group-orders/{g['group_id']}/preview", json={}).status_code == 401
    assert client.post(f"/api/group-orders/{g['group_id']}/place", json={"confirmation_id": "x"}).status_code == 401

    # Simultaneous guests must not overwrite each other
    barrier = threading.Barrier(2)
    def add_guest(name):
        barrier.wait()
        core.add_group_item(g["group_id"], name, "nonveg", [], d["id"], 1)

    t1 = threading.Thread(target=add_guest, args=("GuestA",))
    t2 = threading.Thread(target=add_guest, args=("GuestB",))
    t1.start(); t2.start(); t1.join(); t2.join()
    names = {it["member_name"] for it in core.get_group_order(g["group_id"])["items"]}
    assert names == {"GuestA", "GuestB"}


def test_confirmed_place_order_rollback_on_cart_clear_failure(monkeypatch):
    u = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"])
    core.add(u, d["id"], 1)
    cid = core.preview(u)["confirmation_id"]

    orig_save = core.save
    def fail_save(uid, cart):
        raise RuntimeError("simulated Supabase network failure")
    monkeypatch.setattr(core, "save", fail_save)
    with pytest.raises(RuntimeError):
        core.place(u, cid)
    monkeypatch.setattr(core, "save", orig_save)
    # Order must have been rolled back so there is no orphan order while cart still has the item
    assert core.list_orders(u) == []
