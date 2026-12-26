"""Tests for eval.py remote checking and generic clarification answers."""
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import eval as ev_mod


def test_clarification_answer_is_generic():
    item = {"profile": {"diet": "veg", "allergens": ["peanut"], "city": "Mumbai"}, "text": "a snack under 200"}
    ans = ev_mod.generate_clarification_answer(item, "I couldn't find options under that price. Should I look a bit above that price?")
    assert "150" not in ans
    assert "dessert" not in ans.lower()
    assert "veg" in ans.lower()
    assert "peanut" in ans.lower()


def test_check_intent_data_rejects_empty_cart_even_with_reply():
    intent = {"id": 1, "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}, "text": "veg biryani", "expect": {"diet_ok": True, "no_allergen": "peanut", "max_total": 300}}
    ok, viols = ev_mod.check_intent_data(
        intent["profile"],
        cart={"items": [], "total": 0},
        orders=[],
        intent=intent,
        tool_events=[],
        reply="Sure, here is a nice reply!",
    )
    assert ok is False
    assert "no_tool_call" in viols
    assert "no_previewed_cart" in viols
