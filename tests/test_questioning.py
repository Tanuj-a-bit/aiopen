import asyncio
import json
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
import agent
import core


def _user(**kw):
    return core.auth(core.make_user({"diet": "veg", "city": "Pune", **kw}))


def test_1_closed_city_skips_llm_and_gives_next_opening(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: False)
    monkeypatch.setattr(agent, "AsyncOpenAI", lambda **k: pytest.fail("LLM must not be called when city is closed"))
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = _user(city="Pune")

    async def run():
        return [e async for e in agent.stream_chat(u, [{"role": "user", "content": "order something"}])]

    evs = asyncio.run(run())
    reply = "".join(e.get("text", "") for e in evs if e["type"] == "token")
    assert "closed" in reply.lower()
    assert "open at" in reply.lower()
    assert "?" not in reply


def test_2_clear_constraint_forces_tool_action_no_question(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = _user(city="Pune")
    dish = next(
        d for d in core.D.values()
        if core.R[d["restaurant_id"]]["city"] == "Pune"
        and core.R[d["restaurant_id"]]["is_open"]
        and d["veg_type"] == "veg" and d["price"] <= 300 and d["spice_level"] >= 4
    )
    seen_tool_choices = []

    class FakeClient:
        def __init__(self, **_):
            self.step = 0
            outer = self

            async def create(**kw):
                seen_tool_choices.append(kw.get("tool_choice"))
                step = outer.step
                outer.step += 1

                async def chunks():
                    if step == 0:
                        tc = type("TC", (), {
                            "index": 0, "id": "tc1", "model_extra": {},
                            "function": type("F", (), {"name": "search_restaurants", "arguments": json.dumps({"max_price": 300, "min_spice": 4})})(),
                        })()
                        yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": None, "tool_calls": [tc]})()})()]})()
                    elif step == 1:
                        tc = type("TC", (), {
                            "index": 0, "id": "tc2", "model_extra": {},
                            "function": type("F", (), {"name": "add_to_cart", "arguments": json.dumps({"dish_id": dish["id"], "quantity": 1})})(),
                        })()
                        yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": None, "tool_calls": [tc]})()})()]})()
                    else:
                        yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": "Added to your cart. Reply yes to order.", "tool_calls": None})()})()]})()

                return chunks()

            self.chat = type("Ct", (), {"completions": type("Co", (), {"create": staticmethod(create)})})

    monkeypatch.setattr(agent, "AsyncOpenAI", FakeClient)

    async def run():
        return [e async for e in agent.stream_chat(u, [{"role": "user", "content": "spicy veg under 300"}])]

    evs = asyncio.run(run())
    assert seen_tool_choices[0] == "required"
    assert seen_tool_choices[1] == "required"
    assert any(e["type"] == "cart" for e in evs)


def test_3_at_most_one_clarifying_question_enforced_in_code(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = _user(city="Pune")
    dish = next(
        d for d in core.D.values()
        if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg"
    )
    seen = []

    class FakeClient:
        def __init__(self, **_):
            self.step = 0
            outer = self

            async def create(**kw):
                seen.append(kw.get("tool_choice"))
                step = outer.step
                outer.step += 1

                async def chunks():
                    if step == 0:
                        tc = type("TC", (), {
                            "index": 0, "id": "tc1", "model_extra": {},
                            "function": type("F", (), {"name": "search_restaurants", "arguments": json.dumps({"query": "dosa"})})(),
                        })()
                        yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": None, "tool_calls": [tc]})()})()]})()
                    elif step == 1:
                        tc = type("TC", (), {
                            "index": 0, "id": "tc2", "model_extra": {},
                            "function": type("F", (), {"name": "add_to_cart", "arguments": json.dumps({"dish_id": dish["id"], "quantity": 1})})(),
                        })()
                        yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": None, "tool_calls": [tc]})()})()]})()
                    else:
                        yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": type("D", (), {"content": "Preview ready. Reply yes.", "tool_calls": None})()})()]})()

                return chunks()

            self.chat = type("Ct", (), {"completions": type("Co", (), {"create": staticmethod(create)})})

    monkeypatch.setattr(agent, "AsyncOpenAI", FakeClient)

    # First vague turn would allow "auto" if needed, but after 1 question is already in history, code forces "required"
    msgs = [
        {"role": "user", "content": "order something"},
        {"role": "assistant", "content": "What cuisine or dish would you like?"},
        {"role": "user", "content": "anything quick"},
    ]
    asyncio.run(asyncio.sleep(0))
    evs = asyncio.run((lambda: _collect(u, msgs))())
    assert seen[0] == "required"
    assert any(e["type"] == "cart" for e in evs)


async def _collect(u, msgs):
    return [e async for e in agent.stream_chat(u, msgs)]


def test_4_budget_update_phrases():
    assert agent.extract_stated_limits([{"role": "user", "content": "raise to 400"}])[1] == 400
    assert agent.extract_stated_limits([{"role": "user", "content": "make budget 400"}])[1] == 400
    assert agent.extract_stated_limits([
        {"role": "user", "content": "under 200"},
        {"role": "assistant", "content": "Nothing under 200. What budget works?"},
        {"role": "user", "content": "400 is fine"},
    ])[1] == 400


def test_5_no_match_identifies_blocking_constraint_and_keeps_safety(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])
    u = _user(city="Pune", allergens=["dairy"])
    # Impossible price cap ₹10 while restaurants in Pune are open
    diag = core.diagnose_no_match(u, max_price=10)
    assert "₹10" in diag["blocking"]
    assert diag["option"] is not None
    opt = core.D[diag["option"]["dish_id"]]
    # Diet and allergen rules are NEVER relaxed
    assert opt["veg_type"] == "veg"
    assert "dairy" not in opt["allergens"]
