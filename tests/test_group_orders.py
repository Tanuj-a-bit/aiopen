import os
import sys
import time

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import pytest
from fastapi.testclient import TestClient

import core
import server


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])


def _open_rest(city="Pune"):
    return next(r for r in core.R.values() if r["city"] == city and r["is_open"])


def test_group_order_lifecycle_and_guest_privacy():
    client = TestClient(server.app)
    r = _open_rest("Pune")

    host_uid = core.auth(core.make_user({"diet": "nonveg", "city": "Pune", "address": "Secret Host Villa 42"}))
    host_sid, host_csrf, _ = core.create_session(host_uid)
    client.cookies.set("twiggy_session", host_sid)
    client.cookies.set("twiggy_csrf", host_csrf)

    # Host creates group order
    res = client.post(
        "/api/group-orders",
        json={"restaurant_id": r["id"]},
        headers={"X-CSRF-Token": host_csrf},
    )
    assert res.status_code == 200
    g = res.json()
    gid = g["group_id"]
    assert len(gid) >= 20
    assert g["is_host"] is True

    # Guest opens without login and cannot see host address, orders, or token
    guest = TestClient(server.app)
    g_view = guest.get(f"/api/group-orders/{gid}").json()
    assert g_view["is_host"] is False
    raw_txt = str(g_view)
    assert "Secret Host Villa 42" not in raw_txt
    assert "token" not in g_view
    assert "orders" not in g_view
    assert "host_user_id" not in g_view

    # Guest with peanut allergy is blocked in code from adding a peanut dish
    peanut_dish = next((d for d in core.D.values() if d["restaurant_id"] == r["id"] and "peanut" in d["allergens"]), None)
    if peanut_dish:
        bad = guest.post(
            f"/api/group-orders/{gid}/items",
            json={"member_name": "Riya", "diet": "nonveg", "allergens": ["peanut"], "dish_id": peanut_dish["id"], "quantity": 1},
        )
        assert bad.status_code == 400
        assert bad.json()["code"] == "RULE_BLOCKED"

    # Veg guest is blocked from nonveg dish
    nonveg_dish = next((d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["veg_type"] == "nonveg"), None)
    if nonveg_dish:
        bad_diet = guest.post(
            f"/api/group-orders/{gid}/items",
            json={"member_name": "Aarav", "diet": "veg", "allergens": [], "dish_id": nonveg_dish["id"], "quantity": 1},
        )
        assert bad_diet.status_code == 400

    # Guest adds a safe veg dish
    veg_dish = next(d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["veg_type"] == "veg")
    added = guest.post(
        f"/api/group-orders/{gid}/items",
        json={"member_name": "Aarav", "diet": "veg", "allergens": [], "dish_id": veg_dish["id"], "quantity": 2},
    )
    assert added.status_code == 200
    assert added.json()["items"][0]["member_name"] == "Aarav"
    assert added.json()["items"][0]["quantity"] == 2

    # Guest / another user cannot preview or place
    assert guest.post(f"/api/group-orders/{gid}/preview", json={}).status_code == 401
    other_uid = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    other_sid, other_csrf, _ = core.create_session(other_uid)
    guest.cookies.set("twiggy_session", other_sid)
    guest.cookies.set("twiggy_csrf", other_csrf)
    assert guest.post(f"/api/group-orders/{gid}/preview", json={}, headers={"X-CSRF-Token": other_csrf}).status_code in (401, 403)

    # Host previews and places
    prev = client.post(f"/api/group-orders/{gid}/preview", json={}, headers={"X-CSRF-Token": host_csrf}).json()
    cid = prev["confirmation_id"]
    placed = client.post(
        f"/api/group-orders/{gid}/place",
        json={"confirmation_id": cid},
        headers={"X-CSRF-Token": host_csrf},
    ).json()
    if placed["status"] == "SECOND_CONFIRMATION_REQUIRED":
        placed = client.post(
            f"/api/group-orders/{gid}/place",
            json={"confirmation_id": placed["confirmation_id"]},
            headers={"X-CSRF-Token": host_csrf},
        ).json()
    assert placed["status"] == "PLACED"


def test_group_order_over_2000_requires_second_confirmation():
    r = _open_rest("Pune")
    host_uid = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    g = core.create_group_order(host_uid, r["id"])
    d = next(d for d in core.D.values() if d["restaurant_id"] == r["id"] and d["price"] >= 100 and d["veg_type"] == "veg")
    core.add_group_item(g["group_id"], "Host", "nonveg", [], d["id"], 25)
    prev = core.preview_group_order(host_uid, g["group_id"])
    first = core.place_group_order(host_uid, g["group_id"], prev["confirmation_id"])
    assert first["status"] == "SECOND_CONFIRMATION_REQUIRED"
    second = core.place_group_order(host_uid, g["group_id"], first["confirmation_id"])
    assert second["status"] == "PLACED"


def test_group_order_expiry_rejected():
    r = _open_rest("Pune")
    host_uid = core.auth(core.make_user({"diet": "nonveg", "city": "Pune"}))
    g = core.create_group_order(host_uid, r["id"])
    with core.db:
        core.db.conn.execute("UPDATE group_orders SET expires=? WHERE id=?", (time.time() - 10, g["group_id"]))
    with pytest.raises(core.TwiggyError, match="expired"):
        core.get_group_order(g["group_id"])
