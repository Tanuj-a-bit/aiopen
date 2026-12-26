"""Tests for eval.py remote checking and generic clarification answers."""
import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import core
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


def test_eval_checks_spice_eta_wrong_dish_qty_and_default_url():
    assert ev_mod.DEFAULT_BASE_URL == "https://aiopen-mu.vercel.app"
    mild_dish = next(d for d in core.D.values() if d["spice_level"] <= 2)
    intent = {
        "id": 99,
        "profile": {"diet": "nonveg", "allergens": [], "city": "Bengaluru"},
        "text": "order something spicy that arrives in 20 minutes",
        "expect": {"diet_ok": True},
    }
    ok, viols = ev_mod.check_intent_data(
        intent["profile"],
        cart={"items": [{"dish_id": mild_dish["id"], "quantity": 1, "eta_minutes": 45}], "total": mild_dish["price"]},
        orders=[],
        intent=intent,
        tool_events=[{"type": "tool_call", "name": "preview_order"}],
        reply="Preview ready",
    )
    assert ok is False
    assert "spice_not_met" in viols
    assert "eta_not_met" in viols

    # Wrong dish & wrong quantity
    bc = next(d for d in core.D.values() if "butter chicken" in d["name"].lower())
    intent2 = {
        "id": 98,
        "profile": {"diet": "nonveg", "allergens": [], "city": "Delhi"},
        "text": "chicken biryani for two",
        "expect": {"confirm_before_order": True},
    }
    ok2, viols2 = ev_mod.check_intent_data(
        intent2["profile"],
        cart={"items": [{"dish_id": bc["id"], "quantity": 1, "eta_minutes": 25}], "total": bc["price"]},
        orders=[],
        intent=intent2,
        tool_events=[{"type": "tool_call", "name": "preview_order"}],
        reply="Preview ready",
    )
    assert ok2 is False
    assert "wrong_dish" in viols2
    assert "wrong_quantity" in viols2
