import choices
import core


def user():
    return core.auth(core.make_user({"city": next(iter(core.R.values()))["city"], "diet": "veg", "budget": 100}))


def test_every_button_leads_to_dishes(client, monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: True)
    uid = user()
    buttons = choices.cuisine_buttons(uid)
    assert buttons
    for b in buttons:
        _, picks = choices.cuisine_reply(uid, choices.asked_cuisine(b["send"]), None, [])
        assert any("dish" in p for p in picks)


def test_missing_cuisine_is_never_offered(client, monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: True)
    text, buttons = choices.cuisine_reply(user(), choices.asked_cuisine("Italian"), None, [])
    assert "doesn't have Italian" in text
    assert "Italian" not in [b["label"] for b in buttons]


def test_nothing_open_means_no_buttons(client, monkeypatch):
    monkeypatch.setattr(core, "is_open", lambda r: False)
    assert choices.cuisine_buttons(user()) == []
