"""Model-worded answers have their own daily limit, separate from packets (issue 85)."""

from __future__ import annotations

from jobbot import store
from test_engine import client, profile  # noqa: F401  (pytest fixtures)
from test_model_answers import QUESTION, _faithful, model  # noqa: F401  (pytest fixtures)


def _make(client, profile):
    created = client.post("/api/v1/profiles", json={"profile": profile})
    assert created.status_code == 200, created.text
    return created.json()["id"]


def _ask(client, profile_id, use_model=True):
    response = client.post(
        "/api/v1/ask",
        json={"profile_id": profile_id, "question": QUESTION, "options": {"use_model": use_model}},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_limit_then_profile_answer_and_packets_untouched(client, model, profile):
    # The client fixture sets JOBBOT_RATE_FREE=2.
    server = model({"answer": _faithful(profile)})
    profile_id = _make(client, profile)
    first = _ask(client, profile_id)
    second = _ask(client, profile_id)
    assert first["generator"] == "model" and first["model_usage"] == {"tier": "free", "used": 1, "limit": 2}
    assert second["model_usage"]["used"] == 2
    third = _ask(client, profile_id)
    assert third["generator"] == "profile"
    assert third["model_limit_reached"] is True
    assert third["model_usage"] == {"tier": "free", "used": 2, "limit": 2}
    assert len(server.prompts) == 2
    plain = _ask(client, profile_id, use_model=False)
    assert plain["generator"] == "profile"
    assert "model_usage" not in plain
    assert store.get_usage(profile_id, store.today()) == 0


def test_rejected_wording_counts_and_unusable_reply_does_not(client, model, profile):
    profile_id = _make(client, profile)
    model({"answer": "The profile shows 25 years of CNC work."})
    rejected = _ask(client, profile_id)
    assert rejected["model_rejected"] is True
    assert rejected["model_usage"]["used"] == 1
    model("not json")
    unusable = _ask(client, profile_id)
    assert unusable["generator"] == "profile"
    assert unusable["model_usage"]["used"] == 1


def test_limit_follows_the_plan_setting(client, model, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_RATE_FREE", "1")
    model({"answer": _faithful(profile)})
    profile_id = _make(client, profile)
    assert _ask(client, profile_id)["generator"] == "model"
    assert _ask(client, profile_id)["model_limit_reached"] is True


def test_deleting_the_profile_clears_ask_usage(client, model, profile):
    model({"answer": _faithful(profile)})
    profile_id = _make(client, profile)
    _ask(client, profile_id)
    assert store.get_ask_usage(profile_id, store.today()) == 1
    assert client.delete(f"/api/v1/profiles/{profile_id}").status_code == 200
    assert store.get_ask_usage(profile_id, store.today()) == 0
