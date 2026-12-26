import asyncio, pytest, agent, core

@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])

def test_transcript_flow():
    uid = core.auth(core.make_user({"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}))
    d = next(x for x in core.search(uid, max_price=100))
    core.add(uid, d["dish_id"], 1, max_total=300)
    msgs = [{"role": "user", "content": "Spicy veg under ₹300"}, {"role": "assistant", "content": "reply yes"}]
    def say(t):
        msgs.append({"role": "user", "content": t})
        async def run():
            return [e async for e in agent.stream_chat(uid, msgs, {"api_key": "x"})]
        ev = asyncio.run(run())
        text = "".join(e.get("text", "") for e in ev if e["type"] == "token")
        msgs.append({"role": "assistant", "content": text})
        print(t, "->", text, [o["label"] for e in ev if e["type"] == "choices" for o in e["options"]])
    for t in ("make it 5", "its fine change it to 5", "keep"):
        say(t)
    assert core.view(uid)["items"][0]["quantity"] == 5

def test_search_buttons():
    import choices
    uid = core.auth(core.make_user({"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}))
    a = core.search(uid, max_price=100)[0]
    core.add(uid, a["dish_id"])
    sweets = core.search(uid, query="sweet", limit=50)
    assert sweets and all(core.base_name(d["name"]) in core.SWEETS for d in sweets)
    found = [d for d in core.search(uid, limit=50) if d["dish_id"] != a["dish_id"]][-3:]
    assert choices.from_search(uid, found, "Nothing matches.") == []
    opts = choices.from_search(uid, found, found[0]["name"])
    assert opts[-1]["send"] == "keep my cart"
    print([o["label"] for o in opts])


def test_tokens_stream_before_node_finishes(monkeypatch):
    uid = core.auth(core.make_user({"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}))
    gate = asyncio.Event()

    class FakeClient:
        def __init__(self, **_):
            async def create(**_):
                async def chunks():
                    d1 = type("D", (), {"content": "Hello ", "tool_calls": None})()
                    yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": d1})()]})()
                    await gate.wait()
                    d2 = type("D", (), {"content": "world", "tool_calls": None})()
                    yield type("C", (), {"usage": None, "choices": [type("Ch", (), {"delta": d2})()]})()
                return chunks()
            self.chat = type("Ct", (), {"completions": type("Co", (), {"create": staticmethod(create)})})

    monkeypatch.setattr(agent, "AsyncOpenAI", FakeClient)
    monkeypatch.setattr(agent, "resolve_llm_config", lambda o=None: ("k", None, "m"))

    async def run():
        it = agent.stream_chat(uid, [{"role": "user", "content": "hi"}])
        first = await asyncio.wait_for(anext(it), timeout=1.0)
        assert first == {"type": "token", "text": "Hello "}
        gate.set()
        rest = [ev async for ev in it]
        assert any(ev == {"type": "token", "text": "world"} for ev in rest)

    asyncio.run(run())
