import os, sys; os.environ["DB_PATH"] = ":memory:"; sys.path.insert(0, ".")
import pytest, core

@pytest.fixture(autouse=True)
def always_open(monkeypatch): monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])

def user(**kw): return core.auth(core.make_user({"diet": "nonveg", "city": "Pune", **kw}))
def pick(f): return next(d for d in core.D.values() if core.R[d["restaurant_id"]]["city"] == "Pune"
                         and core.R[d["restaurant_id"]]["is_open"] and f(d))

def test_allergen_and_diet_blocked():
    with pytest.raises(ValueError): core.add(user(allergens=["dairy"]), pick(lambda d: "dairy" in d["allergens"])["id"])
    with pytest.raises(ValueError): core.add(user(diet="veg"), pick(lambda d: d["veg_type"] == "egg")["id"])

def test_confirmation_is_required_bound_and_single_use():
    u, d = user(), pick(lambda d: True)
    core.add(u, d["id"])
    with pytest.raises(ValueError): core.place(u, "made-up")
    cid = core.preview(u)["confirmation_id"]
    with pytest.raises(ValueError): core.place(user(), cid)
    core.add(u, d["id"], 2)
    with pytest.raises(ValueError): core.place(u, cid)
    cid = core.preview(u)["confirmation_id"]
    assert core.place(u, cid)["status"] == "PLACED"
    with pytest.raises(ValueError): core.place(u, cid)

def test_high_value_needs_two_steps():
    u = user(); core.add(u, pick(lambda d: d["price"] > 100)["id"], 30)
    first = core.place(u, core.preview(u)["confirmation_id"])
    assert first["status"] == "SECOND_CONFIRMATION_REQUIRED"
    with pytest.raises(core.TwiggyError, match="web-session approval"):
        core.place(u, first["confirmation_id"])
    core.approve_high_value(u, first["confirmation_id"])
    assert core.place(u, first["confirmation_id"])["status"] == "PLACED"

def test_genie_order_gate():
    import agent
    for pending, text in [(None, "yes"), ("c1", "order 2 biryanis"), ("c1", "yes but make it two"), ("c1", "no")]:
        with pytest.raises(ValueError): agent.gate_order(pending, text)
    for text in ["yes", "Yes, place the order", "haan", "ok go ahead"]:
        assert agent.gate_order("c1", text) == "c1"

def test_typed_limits_enforced_in_code():
    import agent
    al, mx = agent.extract_stated_limits([{"role": "user", "content": "order spicy veg under ₹300, no peanuts, gluten free"}])
    assert al == ["gluten", "peanut"]
    assert mx == 300
    args = agent.apply_stated_limits("add_to_cart", {"dish_id": "D0001", "quantity": 1}, al, mx)
    assert args["avoid_allergens"] == ["gluten", "peanut"]
    assert args["max_total"] == 300


def test_time_not_read_as_budget():
    import agent
    assert agent.extract_stated_limits([{"role": "user", "content": "biryani within 30 minutes"}])[1] is None
    assert agent.extract_stated_limits([{"role": "user", "content": "in less than 30 minutes under 300"}])[1] == 300


def test_missed_budgets_extracted():
    import agent
    assert agent.extract_stated_limits([{"role": "user", "content": "my budget is 300"}])[1] == 300
    assert agent.extract_stated_limits([{"role": "user", "content": "upto 300"}])[1] == 300
    assert agent.extract_stated_limits([{"role": "user", "content": "not more than 250 rupees"}])[1] == 250
    assert agent.extract_stated_limits([{"role": "user", "content": "under 1,500"}])[1] == 1500


def test_missed_allergies_and_negative_cases():
    import agent
    assert agent.extract_stated_limits([{"role": "user", "content": "I have a peanut allergy"}])[0] == ["peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "I am lactose intolerant"}])[0] == ["dairy"]
    assert agent.extract_stated_limits([{"role": "user", "content": "no peanuts or dairy"}])[0] == ["dairy", "peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "allergic to nuts and dairy"}])[0] == ["dairy", "peanut", "tree_nut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "mujhe peanut se allergy hai"}])[0] == ["peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "I love peanut chikki"}])[0] == []


def test_task5_time_people_allergies_and_unverified_allergen():
    import asyncio, agent
    assert agent.extract_stated_limits([{"role": "user", "content": "deliver within 45"}])[1] is None
    assert agent.extract_stated_limits([{"role": "user", "content": "for under 25 people"}])[1] is None
    assert agent.extract_stated_limits([{"role": "user", "content": "I can't have peanuts"}])[0] == ["peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "peanut nahi chahiye"}])[0] == ["peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "nothing with prawns"}])[0] == ["shellfish"]
    assert agent.extract_stated_limits([{"role": "user", "content": "dairy mat dalna"}])[0] == ["dairy"]
    assert agent.extract_stated_limits([{"role": "user", "content": "peanut mat dalo, doodh nahi"}])[0] == ["dairy", "peanut"]
    assert agent.extract_stated_limits([{"role": "user", "content": "bina dairy ke aur anda mat daalna"}])[0] == ["dairy", "egg"]
    assert agent.extract_unverified_allergens([{"role": "user", "content": "I can't eat spicy food"}]) == []
    assert agent.extract_unverified_allergens([{"role": "user", "content": "I am allergic to sesame, order biryani"}]) == ["sesame"]

    u = user()
    async def run():
        evs = [e async for e in agent.stream_chat(u, [{"role": "user", "content": "I am allergic to sesame, order biryani"}], {"api_key": "k"})]
        return "".join(e.get("text", "") for e in evs if e["type"] == "token")
    reply = asyncio.run(run())
    assert "sesame" in reply.lower()
    assert "verified" in reply.lower() or "verify" in reply.lower()
    assert core.view(u)["items"] == []


def test_task6_spicy_eta_and_no_unasked_dish_swap():
    import agent
    # Spicy -> min_spice >= 4; delivery time -> max_eta enforced
    msgs = [{"role": "user", "content": "order something spicy that arrives in 30 minutes"}]
    args = agent.apply_search_constraints({"query": "dosa"}, msgs)
    assert args["min_spice"] >= 4
    assert args["max_eta"] == 30

    # Named dish not matched -> cannot silently swap to another dish in add_to_cart
    butter_chicken = next(d for d in core.D.values() if "butter chicken" in d["name"].lower())
    with pytest.raises(ValueError, match="ask the user"):
        agent.verify_named_dish_match(
            [{"role": "user", "content": "chicken biryani for two"}],
            butter_chicken["id"],
        )
    # After user explicitly accepts an alternative, swap is allowed
    agent.verify_named_dish_match(
        [
            {"role": "user", "content": "chicken biryani for two"},
            {"role": "assistant", "content": "No chicken biryani; would you like Butter Chicken instead?"},
            {"role": "user", "content": "yes, butter chicken is fine"},
        ],
        butter_chicken["id"],
    )
    # Works on later turns too, and for any catalog dish (not just a hardcoded list)
    idli = next(d for d in core.D.values() if "idli" in d["name"].lower())
    with pytest.raises(ValueError, match="ask the user"):
        agent.verify_named_dish_match(
            [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "Hello! What would you like to order?"},
                {"role": "user", "content": "get me rava upma"},
            ],
            idli["id"],
        )
    # Rejected dish must NOT be treated as the requested dish when asking for a replacement
    agent.verify_named_dish_match(
        [{"role": "user", "content": "I don't want masala dosa, get me something else"}],
        idli["id"],
    )

def test_yes_places_order_without_a_model_call(monkeypatch):
    import asyncio, agent
    monkeypatch.setattr(agent, "AsyncOpenAI", lambda **k: pytest.fail("model was called"))
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = user(); core.add(u, pick(lambda d: d["price"] < 500)["id"]); core.preview(u)
    async def run():
        msgs = [{"role": "assistant", "content": "Shall I place it?"}, {"role": "user", "content": "yes"}]
        return [e async for e in agent.stream_chat(u, msgs)]
    assert any(e["type"] == "order" for e in asyncio.run(run()))


def test_non_yes_message_clears_pending_confirmation(monkeypatch):
    import asyncio, agent
    class FakeClient:
        def __init__(self, **_):
            async def create(**_):
                async def chunks():
                    delta = type("D", (), {"content": "Want desserts? Yes we have them", "tool_calls": None})()
                    yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": delta})()]})()
                return chunks()
            self.chat = type("Ct", (), {"completions": type("Co", (), {"create": staticmethod(create)})})
    monkeypatch.setattr(agent, "AsyncOpenAI", FakeClient)
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))
    u = user(); core.add(u, pick(lambda d: d["price"] < 500)["id"]); core.preview(u)
    async def run():
        # Turn 1: non-yes message must clear the pending confirmation
        ev1 = [e async for e in agent.stream_chat(u, [{"role": "user", "content": "show me desserts"}])]
        assert not any(e["type"] == "order" for e in ev1)
        # Turn 2: "ok sure" after "Want desserts? Yes we have them" must NOT place an order
        ev2 = [e async for e in agent.stream_chat(u, [
            {"role": "user", "content": "show me desserts"},
            {"role": "assistant", "content": "Want desserts? Yes we have them"},
            {"role": "user", "content": "ok sure"},
        ])]
        assert not any(e["type"] == "order" for e in ev2)
    asyncio.run(run())

def test_browser_cannot_choose_arbitrary_llm_address():
    import agent
    with pytest.raises(ValueError): agent.resolve_llm_config({"api_key": "k", "base_url": "http://169.254.169.254/"})
    assert agent.resolve_llm_config({"api_key": "k", "base_url": "https://api.groq.com/openai/v1/"})[0] == "k"

def test_eta_uses_avg_prep_for_restaurant_and_exact_prep_for_dish():
    u = user()
    p, _ = core.load(u)
    r = next(r for r in core.R.values() if r["city"] == "Pune" and r["is_open"])
    summary = core.restaurant_summary(p, r)
    assert summary["prep_minutes"] == core.AVG_PREP[r["id"]]
    assert summary["eta_minutes"] == summary["prep_minutes"] + summary["travel_minutes"]

    d = next(d for d in core.D.values() if d["restaurant_id"] == r["id"])
    dish_info = core.dish(p, d)
    assert dish_info["prep_minutes"] == d["prep_minutes"]
    assert dish_info["eta_minutes"] == d["prep_minutes"] + dish_info["travel_minutes"]

def test_extra_input_and_state_errors():
    u = user()
    d = pick(lambda x: x["price"] < 300)
    with pytest.raises(ValueError, match="integer"):
        core.add(u, d["id"], quantity=True)
    with pytest.raises(ValueError, match="positive"):
        core.add(u, d["id"], quantity=1, max_total=0)
    with pytest.raises(ValueError, match="required"):
        core.place(u, "   ")
    with pytest.raises(ValueError, match="Latitude"):
        core._validate_coords(120, 77)
    core.add(u, d["id"], quantity=1)
    cid = core.preview(u)["confirmation_id"]
    oid = core.place(u, cid)["order_id"]
    assert core.cancel(u, oid)["status"] == "CANCELLED"
    with pytest.raises(ValueError, match="already cancelled"):
        core.cancel(u, oid)


def test_voice_out_widget_and_yes_gate():
    from pathlib import Path
    import agent
    tsx = Path("web/src/components/GenieWidget.tsx").read_text()
    assert "speechSynthesis" in tsx
    assert "window.speechSynthesis.cancel()" in tsx
    assert "Total ${cart.total} rupees." in tsx
    assert "void sendMessage(transcript)" in tsx
    assert agent.gate_order("cid-123", "yes") == "cid-123"
    with pytest.raises(ValueError):
        agent.gate_order("cid-123", "maybe later")
