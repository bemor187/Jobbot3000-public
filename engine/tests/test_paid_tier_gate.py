"""Only an operator can move a profile to a paid tier when a token is set (issue 38). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from test_engine import client, profile  # noqa: F401  (pytest fixtures)

TOKEN = {"x-jobbot-token": "op-token"}


def _create(client, profile, tier="free", headers=None):
    return client.post("/api/v1/profiles", json={"profile": profile, "tier": tier}, headers=headers or {})


def test_paid_upgrade_needs_the_token(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    profile_id = _create(client, profile).json()["id"]
    for tier in ("self_serve", "premium"):
        assert client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": tier}).status_code == 401
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "free"
    ok = client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "premium"}, headers=TOKEN)
    assert ok.status_code == 200
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "premium"


def test_downgrade_to_free_and_same_tier_stay_open(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    profile_id = _create(client, profile, "premium", TOKEN).json()["id"]
    again = client.put(f"/api/v1/profiles/{profile_id}", json={"profile": profile, "tier": "premium"})
    assert again.status_code == 200
    assert client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "premium"}).status_code == 200
    assert client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "free"}).status_code == 200
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "free"


def test_create_and_replace_as_paid_need_the_token(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    assert _create(client, profile, "self_serve").status_code == 401
    profile_id = _create(client, profile).json()["id"]
    refused = client.put(f"/api/v1/profiles/{profile_id}", json={"profile": profile, "tier": "premium"})
    assert refused.status_code == 401
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "free"


def test_no_token_set_changes_nothing(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    created = _create(client, profile, "premium")
    assert created.status_code == 200 and created.json()["tier"] == "premium"
    profile_id = created.json()["id"]
    assert client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "self_serve"}).status_code == 200


def test_plan_screen_has_a_place_for_the_refusal(client):
    assert 'id="tier-status"' in client.get("/").text
    assert "A person turns on paid plans" in client.get("/app.js").text
