"""The reported chat: repeated Dabeli, and 'replace it' wiping every Dabeli."""
import asyncio

import pytest

import agent
import core

LARGE, REGULAR, OTHER_DABELI, VADA = "D2718", "D2722", "D2708", "D2712"


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def _user(client):
    city = core.R["R109"]["city"]
    tok = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": city, "budget": 500}).json()["token"]
    return core.auth(tok)


def _chat(*texts):
    return [{"role": r, "content": t} for r, t in texts]


def _setup(client):
    uid = _user(client)
    core.add(uid, LARGE, 2)
    core.add(uid, REGULAR, 1)
    return uid, agent.DirectToolExecutor(uid)


def _items(uid):
    return core.load(uid)[1]["items"]


@pytest.mark.parametrize("remove_first", [False, True])
def test_replace_changes_only_the_last_dish(client, remove_first):
    uid, exe = _setup(client)
    plan = agent.plan_turn(uid, _chat(("user", "i dont want dabeli again replace it will other dish")))
    if remove_first:
        asyncio.run(agent.edit_cart(exe, uid, {"dish_id": REGULAR, "quantity": 0}, plan))
    asyncio.run(agent.edit_cart(exe, uid, {"dish_id": VADA, "quantity": 3, "replace": True}, plan))
    assert _items(uid) == {LARGE: 2, VADA: 1}


def test_cannot_remove_the_other_line_or_offer_dabeli_again(client):
    uid, exe = _setup(client)
    plan = agent.plan_turn(uid, _chat(("user", "replace it with another dish")))
    for args in ({"dish_id": LARGE, "quantity": 0}, {"dish_id": OTHER_DABELI, "quantity": 1}):
        with pytest.raises(ValueError):
            asyncio.run(agent.edit_cart(exe, uid, args, plan))
    assert _items(uid) == {LARGE: 2, REGULAR: 1}
    found = core.search(uid, exclude_names=plan["exclude"], limit=50)
    assert found and all(core.base_name(d["name"]) != "dabeli" for d in found)


def test_failed_replacement_keeps_the_old_dish(client):
    uid, exe = _setup(client)
    plan = agent.plan_turn(uid, _chat(("user", "replace it with another dish")))
    elsewhere = next(d["id"] for d in core.D.values() if d["restaurant_id"] != "R109"
                     and core.base_name(d["name"]) != "dabeli")
    with pytest.raises(ValueError):
        asyncio.run(agent.edit_cart(exe, uid, {"dish_id": elsewhere}, plan))
    assert _items(uid) == {LARGE: 2, REGULAR: 1}


def test_after_reject_the_same_dish_is_excluded_but_quantity_edits_work(client):
    uid = _user(client)
    history = [("user", "Light dinner"), ("assistant", "1 x Dabeli (Large)"), ("user", "Reject order"),
               ("assistant", "Cancelled."), ("user", "Light dinner")]
    assert "dabeli" in agent.plan_turn(uid, _chat(*history))["exclude"]
    assert agent.plan_turn(uid, _chat(("assistant", "Dabeli"), ("user", "make it 2")))["exclude"] == []


def test_one_more_dish_under_300_is_a_dish_price_not_a_cart_cap():
    msgs = _chat(("user", "light dinner under ₹350"), ("user", "add one more dish under 300 but spicy"))
    assert agent.extract_stated_limits(msgs)[1] == 350
    assert agent.dish_price_limit(msgs[-1]["content"]) == 300
