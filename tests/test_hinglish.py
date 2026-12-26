import asyncio
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
import agent
import choices
import core


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def _user(**kw):
    return core.auth(core.make_user({"diet": "nonveg", "city": "Pune", **kw}))


def _pick(f):
    return next(
        d for d in core.D.values()
        if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"] and f(d)
    )


def test_hinglish_1_confirmation_phrases():
    for phrase in ("haan", "theek hai", "order kar do", "haan, bhej do"):
        assert agent.gate_order("cid-1", phrase) == "cid-1"


def test_hinglish_2_quantity_parsing():
    assert choices.parse_qty("do kar do") == 2
    assert choices.parse_qty("teen kar do") == 3
    assert choices.parse_qty("isko 4 kar do") == 4


def test_hinglish_3_swap_and_remove_targeting():
    u = _user()
    d1 = _pick(lambda d: "paneer" not in d["name"].lower())
    r_id = d1["restaurant_id"]
    d2 = next(
        (d for d in core.D.values() if d["restaurant_id"] == r_id and "paneer" in d["name"].lower()),
        None,
    )
    if d2:
        core.add(u, d1["id"], 1)
        core.add(u, d2["id"], 1)
        plan = agent.plan_turn(u, [{"role": "user", "content": "paneer hata do"}])
        assert plan["target"] == d2["id"]
    plan_swap = agent.plan_turn(u, [{"role": "user", "content": "iski jagah kuch aur badal do"}])
    assert plan_swap["auto"] is True or plan_swap["exclude"] is not None


def test_hinglish_4_cancel_or_non_yes_blocked_by_gate():
    for phrase in ("cancel kar do", "rehne do", "nahi chahiye"):
        with pytest.raises(ValueError):
            agent.gate_order("cid-1", phrase)


def test_hinglish_5_budget_extraction():
    assert agent.extract_stated_limits([{"role": "user", "content": "biryani 300 ke andar chahiye"}])[1] == 300
    assert agent.extract_stated_limits([{"role": "user", "content": "250 tak kuch dikhao"}])[1] == 250
    assert agent.extract_stated_limits([{"role": "user", "content": "400 se kam mein"}])[1] == 400


def test_hinglish_6_allergy_extraction():
    assert agent.extract_stated_limits([{"role": "user", "content": "doodh nahi"}])[0] == ["dairy"]
    assert agent.extract_stated_limits([{"role": "user", "content": "dairy mat dalna"}])[0] == ["dairy"]
    assert agent.extract_stated_limits([{"role": "user", "content": "mungfali se allergy hai"}])[0] == ["peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "bina anda ke"}])[0] == ["egg"]


def test_hinglish_7_eta_and_spice_constraints():
    args = agent.apply_search_constraints({}, [{"role": "user", "content": "30 min mein teekha kuch chahiye"}])
    assert args["max_eta"] == 30
    assert args["min_spice"] == 4
    mild = agent.apply_search_constraints({}, [{"role": "user", "content": "kam teekha banao"}])
    assert "min_spice" not in mild


def test_hinglish_8_language_detection_and_prompt():
    assert agent.is_hinglish("300 ke andar do kar do") is True
    assert agent.is_hinglish("Show me spicy biryani under 300") is False
    u = _user()
    assert "Hinglish" in agent.build_system_prompt(u, hinglish=True)


def test_hinglish_9_quantity_shortcut_replies_in_hinglish(monkeypatch):
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = _user()
    d = _pick(lambda x: x["price"] < 200)
    core.add(u, d["id"], 1)

    async def run():
        return [e async for e in agent.stream_chat(u, [{"role": "user", "content": "do kar do"}])]

    evs = asyncio.run(run())
    reply = "".join(e.get("text", "") for e in evs if e["type"] == "token")
    assert core.view(u)["items"][0]["quantity"] == 2
    assert "Aapka cart" in reply and "haan" in reply.lower()


def test_hinglish_10_yes_places_order_with_hinglish_reply(monkeypatch):
    monkeypatch.setattr(agent, "AsyncOpenAI", lambda **k: pytest.fail("model was called"))
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = _user()
    core.add(u, _pick(lambda d: d["price"] < 500)["id"], 1)
    core.preview(u)

    async def run():
        return [
            e async for e in agent.stream_chat(
                u,
                [
                    {"role": "assistant", "content": "Total ₹200. Order karne ke liye haan boliye."},
                    {"role": "user", "content": "haan, order kar do"},
                ],
            )
        ]

    evs = asyncio.run(run())
    reply = "".join(e.get("text", "") for e in evs if e["type"] == "token")
    assert any(e["type"] == "order" for e in evs)
    assert "Order ho gaya" in reply
