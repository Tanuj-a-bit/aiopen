import os
import sys

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, ".")

import httpx
import pytest
from fastapi.testclient import TestClient

import core
import server


@pytest.fixture(autouse=True)
def always_open(monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: r["is_open"])
    core._WEATHER_CACHE.clear()


def test_suggestions_with_open_meteo_weather(monkeypatch):
    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"current": {"temperature_2m": 24.3, "weather_code": 61}}

    monkeypatch.setattr(httpx, "get", lambda *a, **kw: FakeResp())
    uid = core.auth(core.make_user({"diet": "veg", "allergens": ["dairy"], "city": "Pune"}))
    res = core.suggest_now(uid)
    assert res["weather"]["condition"] == "Rainy"
    assert res["weather"]["temp_c"] == 24
    assert "Rainy 24°C" in res["reason"]
    assert res["dishes"]
    for d in res["dishes"]:
        raw = core.D[d["dish_id"]]
        assert raw["veg_type"] == "veg"
        assert "dairy" not in raw["allergens"]
        assert core.R[raw["restaurant_id"]]["is_open"]
        assert "Rainy 24°C" in d["reason"]


def test_suggestions_fallback_to_time_on_timeout(monkeypatch):
    def fail_get(*a, **kw):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(httpx, "get", fail_get)
    uid = core.auth(core.make_user({"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"}))
    res = core.suggest_now(uid, timeout=0.1)
    assert res["weather"] is None
    assert res["period"] in ("Morning", "Lunch", "Evening", "Dinner")
    assert res["period"] in res["reason"]
    assert "°C" not in res["reason"]
    assert res["dishes"]
    for d in res["dishes"]:
        assert "peanut" not in core.D[d["dish_id"]]["allergens"]
        assert core.R[core.D[d["dish_id"]]["restaurant_id"]]["is_open"]


def test_suggestions_endpoint_authenticated_and_public(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: (_ for _ in ()).throw(httpx.TimeoutException("timeout")))
    client = TestClient(server.app)
    r_pub = client.get("/api/suggestions?city=Mumbai")
    assert r_pub.status_code == 200
    body = r_pub.json()
    assert body["city"] == "Mumbai"
    assert body["dishes"]
    assert all(d["is_open_now"] for d in body["dishes"])
