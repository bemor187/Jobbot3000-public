"""options.tier on generate cannot raise a profile's tier without the operator token (issue 49)."""

from __future__ import annotations

from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)

TOKEN = {"x-jobbot-token": "op-token"}


def _generate(client, profile_id, job, tier=None, headers=None):
    options = {"use_ollama": False}
    if tier:
        options["tier"] = tier
    return client.post(
        "/api/v1/generate",
        json={"profile_id": profile_id, "job": job, "options": options},
        headers=headers or {},
    )


def test_free_profile_cannot_ask_for_premium_without_the_token(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    job = _job(jobs, "CNC Machinist")
    assert _generate(client, profile_id, job, "premium").status_code == 401
    allowed = _generate(client, profile_id, job, "premium", TOKEN)
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["usage"]["tier"] == "premium"


def test_lowering_the_tier_for_one_call_is_open(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}, headers=TOKEN).json()["id"]
    lowered = _generate(client, profile_id, _job(jobs, "CNC Machinist"), "free")
    assert lowered.status_code == 200, lowered.text
    assert lowered.json()["usage"]["tier"] == "free"


def test_no_tier_option_uses_the_stored_tier(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    result = _generate(client, profile_id, _job(jobs, "CNC Machinist"))
    assert result.status_code == 200
    assert result.json()["usage"]["tier"] == "free"


def test_no_token_set_changes_nothing(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    result = _generate(client, profile_id, _job(jobs, "CNC Machinist"), "premium")
    assert result.status_code == 200
    assert result.json()["usage"]["tier"] == "premium"
