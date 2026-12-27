import asyncio
import json
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import httpx
import pytest

import agent
import core
import eval as ev_mod


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def test_1_onboarding_blocks_preview_and_place_until_confirmed():
    uid, is_new = core.find_or_create_google_user("google-sub-unconfirmed-1", "newg@example.com")
    assert is_new is True
    assert core.get_profile(uid)["onboarding_complete"] is False

    # Add a dish in Bengaluru (default profile city)
    r = next(r for r in core.R.values() if r["city"] == "Bengaluru" and r["is_open"])
    d = next(d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["veg_type"] == "veg")
    core.add(uid, d["id"], 1)

    with pytest.raises(core.TwiggyError) as ei:
        core.preview(uid)
    assert ei.value.code == "PROFILE_NOT_CONFIRMED"

    with pytest.raises(core.TwiggyError) as ei2:
        core.place(uid, "any-cid")
    assert ei2.value.code == "PROFILE_NOT_CONFIRMED"

    # Group order preview & place also blocked
    g = core.create_group_order(uid, r["id"])
    core.add_group_item(g["group_id"], "Guest", "veg", [], d["id"], 1)
    with pytest.raises(core.TwiggyError) as ei3:
        core.preview_group_order(uid, g["group_id"])
    assert ei3.value.code == "PROFILE_NOT_CONFIRMED"
    with pytest.raises(core.TwiggyError) as ei4:
        core.place_group_order(uid, g["group_id"], "any-cid")
    assert ei4.value.code == "PROFILE_NOT_CONFIRMED"

    # After confirming profile, preview and place succeed
    core.update_profile(uid, {"city": "Bengaluru", "diet": "veg"})
    assert core.get_profile(uid)["onboarding_complete"] is True
    prev = core.preview(uid)
    assert core.place(uid, prev["confirmation_id"])["status"] == "PLACED"


def test_2_eval_remote_sends_consistent_chat_id(monkeypatch):
    seen_chat_ids = []

    class FakeStream:
        def __init__(self, body):
            seen_chat_ids.append(body.get("chat_id"))

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield f"data: {json.dumps({'type': 'token', 'text': 'hi'})}"
            yield f"data: {json.dumps({'type': 'done', 'prompt_tokens': 1, 'completion_tokens': 1, 'reasoning_tokens': 0})}"

    class FakeClient:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def stream(self, method, url, headers=None, json=None):
            return FakeStream(json)

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    asyncio.run(ev_mod._run_turn_remote("https://aiopen-mu.vercel.app", "tok", [{"role": "user", "content": "hi"}], chat_id="eval-1-0-abc"))
    asyncio.run(ev_mod._run_turn_remote("https://aiopen-mu.vercel.app", "tok", [{"role": "user", "content": "yes"}], chat_id="eval-1-0-abc"))
    assert seen_chat_ids == ["eval-1-0-abc", "eval-1-0-abc"]


def test_3_g2_usual_order_offer_and_safety(monkeypatch):
    monkeypatch.setattr(agent, "AsyncOpenAI", lambda **k: pytest.fail("LLM should not be called on usual offer"))
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    d_safe = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg" and "peanut" not in d["allergens"])
    r = core.R[d_safe["restaurant_id"]]
    d_peanut = next((d for d in core.D.values() if d["restaurant_id"] == r["id"] and "peanut" in d["allergens"]), None)

    core.add(u, d_safe["id"], 1)
    cid = core.preview(u)["confirmation_id"]
    assert core.place(u, cid)["status"] == "PLACED"

    if d_peanut:
        core.add(u, d_peanut["id"], 1)
        cid2 = core.preview(u)["confirmation_id"]
        assert core.place(u, cid2)["status"] == "PLACED"
        # Now add peanut allergy -> d_peanut must NEVER be offered as usual
        core.update_profile(u, {"allergens": ["peanut"]})

    # "my usual" offers the safe open dish without adding to cart
    async def run(msg):
        return [e async for e in agent.stream_chat(u, [{"role": "user", "content": msg}])]

    evs = asyncio.run(run("my usual"))
    reply = "".join(e["text"] for e in evs if e["type"] == "token")
    assert f"Your usual from {r['name']}: {d_safe['name']}, ₹{d_safe['price']}?" in reply
    assert core.view(u)["items"] == []
    assert not any(e["type"] == "order" for e in evs)

    # Naming the restaurant also offers the usual dish
    evs_r = asyncio.run(run(f"something from {r['name']}"))
    reply_r = "".join(e["text"] for e in evs_r if e["type"] == "token")
    assert f"Your usual from {r['name']}: {d_safe['name']}, ₹{d_safe['price']}?" in reply_r
