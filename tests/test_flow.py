import asyncio, agent, core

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
