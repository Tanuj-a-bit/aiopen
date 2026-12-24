import agent

def limit(*turns):
    return agent.extract_stated_limits([{"role": r, "content": c} for r, c in turns])[1]

def test_budget_can_be_lifted_and_replaced():
    first = ("user", "Spicy veg under ₹300")
    assert limit(first) == 300
    assert limit(first, ("user", "no budget")) is None
    assert limit(first, ("assistant", "over your budget"), ("user", "its fine change it to 5")) is None
    assert limit(first, ("user", "under 500")) == 500
