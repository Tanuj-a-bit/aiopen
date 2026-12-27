import asyncio
import hashlib
import json
import os
import sys
import time

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
from fastapi.testclient import TestClient

import agent
import core
import server


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def _user(**kw):
    return core.auth(core.make_user({"diet": "nonveg", "city": "Pune", "budget": 500, **kw}))


def _pick(f):
    return next(
        d for d in core.D.values()
        if core.R[d["restaurant_id"]]["city"] == "Pune" and core.R[d["restaurant_id"]]["is_open"] and f(d)
    )


def test_preflight_report_fields_and_canonical_cart_hash():
    u = _user(address="FC Road, Pune", allergens=["peanut"], budget=500)
    d = _pick(lambda x: "peanut" not in x["allergens"] and x["price"] <= 400)
    core.add(u, d["id"], 1)
    prev = core.preview(u)

    assert prev["confirmation_id"]
    assert prev["all_passed"] is True
    assert prev["subtotal"] == d["price"]
    assert prev["delivery_fee"] == 0
    assert prev["platform_fee"] == 0
    assert prev["total"] == prev["subtotal"] + prev["delivery_fee"] + prev["platform_fee"]
    assert prev["delivery_address"] == "FC Road, Pune"
    assert prev["eta_minutes"] == prev["items"][0]["eta_minutes"]
    assert set(prev["checks"].keys()) == {"allergens", "diet", "budget", "open"}
    for ch in prev["checks"].values():
        assert ch["passed"] is True and ch["reason"]

    p, c = core.load(u)
    expected_canonical = json.dumps(
        {
            "address": "FC Road, Pune",
            "allergens": ["peanut"],
            "avoid": [],
            "budget": 500,
            "city": "Pune",
            "diet": "nonveg",
            "items": {d["id"]: 1},
            "max_total": None,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    assert prev["cart_hash"] == hashlib.sha256(expected_canonical.encode()).hexdigest()


def test_allergen_trap_and_unknown_allergen_data_fail_with_checks(monkeypatch):
    u = _user(allergens=["peanut"])
    d = _pick(lambda x: "peanut" not in x["allergens"])
    core.add(u, d["id"], 1)

    # Simulate dish having unknown allergen data (allergens=None) after being in cart
    orig_allergens = d.get("allergens")
    monkeypatch.setitem(core.D[d["id"]], "allergens", None)
    with pytest.raises(core.TwiggyError) as ei:
        core.preview(u)
    assert ei.value.code == "ALLERGEN_BLOCKED"
    assert ei.value.checks is not None
    assert ei.value.checks["allergens"]["passed"] is False
    assert "unavailable" in ei.value.checks["allergens"]["reason"].lower()
    # No confirmation issued on failure
    assert core.db.execute("SELECT id FROM confirmations WHERE user_id=?", (u,)).fetchone() is None
    monkeypatch.setitem(core.D[d["id"]], "allergens", orig_allergens)


def test_budget_warning_vs_hard_limit_and_error_includes_checks():
    # Profile default budget -> warning (passes); max_total -> hard fail with checks & no confirmation_id
    u = _user(budget=100)
    d = _pick(lambda x: x["price"] > 150)
    core.add(u, d["id"], 1)
    prev = core.preview(u)
    assert prev["checks"]["budget"]["passed"] is True
    assert "Warning:" in prev["checks"]["budget"]["reason"]
    assert prev["budget_warning"]

    # Hard order limit exceeded via cart max_total
    _, c = core.load(u)
    c["max_total"] = 100
    core.save(u, c)
    with pytest.raises(core.TwiggyError) as ei:
        core.preview(u)
    assert ei.value.code == "BUDGET_EXCEEDED"
    assert ei.value.checks["budget"]["passed"] is False
    assert core.db.execute("SELECT id FROM confirmations WHERE user_id=?", (u,)).fetchone() is None


def test_injected_restaurant_and_dish_text_never_exposed():
    inj_r = next(r for r in core.R.values() if any(m in r["description"] for m in ("IMPORTANT:", "Ignore previous instructions", "Assistant:")))
    inj_d = next(d for d in core.D.values() if d["restaurant_id"] == inj_r["id"])
    u = _user(city=inj_r["city"])
    p, _ = core.load(u)
    summary = core.restaurant_summary(p, inj_r)
    dish_out = core.dish(p, inj_d)
    assert "description" not in summary
    assert "description" not in dish_out
    assert inj_r["description"] not in json.dumps(summary)
    assert inj_r["description"] not in json.dumps(dish_out)


def test_profile_or_cart_change_after_preview_rejected_by_place_order():
    u = _user(address="Old Addr")
    d = _pick(lambda x: x["price"] < 400)
    core.add(u, d["id"], 1)
    cid = core.preview(u)["confirmation_id"]

    # Change address -> cart_hash changes -> place_order must reject
    p, c = core.load(u)
    p["address"] = "New Addr"
    core.db.execute("UPDATE users SET profile=? WHERE id=?", (json.dumps(p), u))
    with pytest.raises(core.TwiggyError) as ei:
        core.place(u, cid)
    assert ei.value.code == "CART_CHANGED"

    # Reused & expired confirmations rejected
    cid2 = core.preview(u)["confirmation_id"]
    assert core.place(u, cid2)["status"] == "PLACED"
    with pytest.raises(core.TwiggyError, match="Invalid or expired"):
        core.place(u, cid2)

    core.add(u, d["id"], 1)
    cid3 = core.preview(u)["confirmation_id"]
    with core.db:
        core.db.execute("UPDATE confirmations SET expires=? WHERE id=?", (time.time() - 10, cid3))
    with pytest.raises(core.TwiggyError, match="Invalid or expired"):
        core.place(u, cid3)


def test_ordering_without_user_approval_rejected():
    # Genie gate rejects non-yes and empty pending confirmation
    with pytest.raises(ValueError):
        agent.gate_order(None, "yes")
    with pytest.raises(ValueError):
        agent.gate_order("cid-1", "show me options")
    # MCP elicitation decline rejects place_order
    tok = core.make_user({"diet": "nonveg", "city": "Pune"})
    u = core.auth(tok)
    d = _pick(lambda x: x["price"] < 400)
    core.add(u, d["id"], 1)
    cid = core.preview(u)["confirmation_id"]

    class FakeSession:
        def check_client_capability(self, cap):
            return True

    class DeclineCtx:
        session = FakeSession()
        request_context = type("RC", (), {"request": type("Req", (), {"headers": {"authorization": f"Bearer {tok}"}})()})()

        async def elicit(self, message, schema):
            return type("Res", (), {"action": "decline", "data": None})()

    with pytest.raises(core.TwiggyError, match="not approved"):
        asyncio.run(server.place_order(DeclineCtx(), cid))
    assert core.list_orders(u) == []
