import asyncio
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
import agent
import core


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def test_1_above_2000_second_yes_works_in_same_chat_and_blocked_in_other(monkeypatch):
    monkeypatch.setattr(agent, "AsyncOpenAI", lambda **k: pytest.fail("model should not be called on clear yes"))
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = core.auth(core.make_user({"diet": "nonveg", "city": "Pune", "budget": 5000}))
    d = next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"] and d["price"] >= 200)
    core.add(u, d["id"], 15)
    # Simulate MCPToolExecutor preview + bind_confirmation_chat (snapshot has no chat_id)
    prev = core.preview(u)
    core.bind_confirmation_chat(u, prev["confirmation_id"], "chat-2000")

    async def run_yes(cid):
        return [
            e async for e in agent.stream_chat(
                u,
                [{"role": "assistant", "content": "Preview ready. Reply yes."}, {"role": "user", "content": "yes"}],
                chat_id=cid,
                web_session_verified=True,
            )
        ]

    # First "yes" -> SECOND_CONFIRMATION_REQUIRED, places nothing
    ev1 = asyncio.run(run_yes("chat-2000"))
    assert not any(e["type"] == "order" for e in ev1)
    assert core.list_orders(u) == []

    # Another chat's "yes" must NOT place it
    class NoLLM:
        def __init__(self, **_):
            async def create(**_):
                async def chunks():
                    yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": "No preview.", "tool_calls": None})()})()]})()
                return chunks()
            self.chat = type("Ct", (), {"completions": type("Co", (), {"create": staticmethod(create)})})

    monkeypatch.setattr(agent, "AsyncOpenAI", NoLLM)
    # Note: we must NOT clear chat-2000's confirmation when another chat speaks? Wait: core.clear_confirmations(uid) clears by user_id,
    # so test other chat BEFORE or check that another chat doesn't find pending_confirmation(uid, "other-chat")
    assert agent.pending_confirmation(u, chat_id="other-chat") is None
    assert agent.pending_confirmation(u, chat_id="chat-2000") is not None

    # Second "yes" in the SAME chat places exactly one order
    monkeypatch.setattr(agent, "AsyncOpenAI", lambda **k: pytest.fail("model should not be called on second yes"))
    ev2 = asyncio.run(run_yes("chat-2000"))
    assert any(e["type"] == "order" for e in ev2)
    assert len(core.list_orders(u)) == 1


def test_2_false_allergen_refusals_and_cross_message_parsing():
    # Known allergens & filler words must NOT trigger unverified allergen refusal
    assert agent.extract_unverified_allergens([{"role": "user", "content": "I have a nut allergy"}]) == []
    assert agent.extract_unverified_allergens([{"role": "user", "content": "severe allergy to peanuts"}]) == []
    assert agent.extract_unverified_allergens([{"role": "user", "content": "any allergy info?"}]) == []
    assert agent.extract_unverified_allergens([{"role": "user", "content": "mild food allergy"}]) == []

    # "nut" maps to peanut + tree_nut in core.ALIASES and extract_stated_limits
    assert core.allergens(["nut"]) == {"peanut", "tree_nut"}
    al, _ = agent.extract_stated_limits([{"role": "user", "content": "I have a nut allergy"}])
    assert al == ["peanut", "tree_nut"]

    # Truly untracked allergens still fail closed, and each message is parsed separately (no cross-message capture)
    res_mushroom = agent.extract_unverified_allergens([
        {"role": "user", "content": "allergic to mushrooms"},
        {"role": "user", "content": "ok just give me dosa"},
    ])
    assert res_mushroom == ["mushrooms"]
    assert agent.extract_unverified_allergens([{"role": "user", "content": "I am allergic to sesame"}]) == ["sesame"]


def test_4_agent_eval_log_failure_cases_blocked_in_code():
    # 1. "something spicy" enforces min_spice >= 4 on follow-up cuisine, but latest mild phrase clears it
    args = agent.apply_search_constraints({}, [
        {"role": "user", "content": "something spicy"},
        {"role": "assistant", "content": "What cuisine?"},
        {"role": "user", "content": "South Indian"},
    ])
    assert args["min_spice"] >= 4
    for mild_msg in ("milder", "mild", "not so spicy", "less spicy"):
        cleared = agent.apply_search_constraints({"min_spice": 4}, [
            {"role": "user", "content": "something spicy"},
            {"role": "assistant", "content": "Added spicy dish."},
            {"role": "user", "content": mild_msg},
        ])
        assert "min_spice" not in cleared

    # 2. "egg fried rice" cannot be silently swapped for Schezwan Fried Rice (or any non-egg fried rice)
    non_egg_rice = next(d for d in core.D.values() if "fried rice" in d["name"].lower() and "egg" not in d["name"].lower())
    with pytest.raises(ValueError, match="ask the user"):
        agent.verify_named_dish_match([{"role": "user", "content": "egg fried rice please"}], non_egg_rice["id"])

    # 3. "chicken biryani for two" cannot become a chicken kathi roll
    roll = next(d for d in core.D.values() if "chicken kathi roll" in d["name"].lower())
    with pytest.raises(ValueError, match="ask the user"):
        agent.verify_named_dish_match([{"role": "user", "content": "chicken biryani for two"}], roll["id"])

    # 4. "paneer biryani" cannot become Chilli Paneer without asking
    chilli_paneer = next(d for d in core.D.values() if "chilli paneer" in d["name"].lower())
    with pytest.raises(ValueError, match="ask the user"):
        agent.verify_named_dish_match([{"role": "user", "content": "paneer biryani"}], chilli_paneer["id"])

    # 5. "a dessert under 150" is a clear request (forces tool action, no clarifying loop)
    assert agent.is_clear_request("a dessert under 150", 150, []) is True


def test_5_delivery_location_coords_saved_same_city_validated_and_fallback():
    u = core.auth(core.make_user({"diet": "veg", "city": "Bengaluru"}))
    # Same city, valid nearby coords -> stored even though city did not change
    blr_r = next(r for r in core.R.values() if r["city"] == "Bengaluru")
    p1 = core.update_profile(u, {"city": "Bengaluru", "lat": blr_r["lat"] + 0.01, "lng": blr_r["lng"] + 0.01})
    assert abs(p1["lat"] - (blr_r["lat"] + 0.01)) < 1e-6
    assert abs(p1["lng"] - (blr_r["lng"] + 0.01)) < 1e-6
    assert p1["eta_location_source"] == "gps"

    # Out-of-range coordinates rejected
    with pytest.raises(ValueError, match="Latitude"):
        core.update_profile(u, {"lat": 120.0, "lng": 77.5})

    # Coordinates far from selected city (e.g., Delhi coords while city=Bengaluru) fall back to city centre
    del_r = next(r for r in core.R.values() if r["city"] == "Delhi")
    p2 = core.update_profile(u, {"city": "Bengaluru", "lat": del_r["lat"], "lng": del_r["lng"]})
    cx, cy = core._city_coords("Bengaluru")
    assert abs(p2["lat"] - cx) < 1e-6
    assert abs(p2["lng"] - cy) < 1e-6
    assert p2["eta_location_source"] == "city_centre"


    # With explicit exact_gps=True (live browser geolocation), real coordinates are stored even when far
    p3 = core.update_profile(u, {"city": "Bengaluru", "lat": del_r["lat"], "lng": del_r["lng"], "exact_gps": True})
    assert abs(p3["lat"] - del_r["lat"]) < 1e-6
    assert abs(p3["lng"] - del_r["lng"]) < 1e-6
    assert p3["eta_location_source"] == "gps"


def test_6_placed_model_keeps_approval_url():
    import server
    p = server.Placed(
        status="SECOND_CONFIRMATION_REQUIRED",
        total=2500,
        message="Approve",
        confirmation_id="cid-9",
        approval_url="/cart?approve=cid-9",
    )
    assert p.approval_url == "/cart?approve=cid-9"
