"""A profile update that leaves tier out keeps the current tier (issue 41). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from test_engine import client, profile  # noqa: F401  (pytest fixtures)


def test_put_without_tier_keeps_premium(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    updated = client.put(f"/api/v1/profiles/{profile_id}", json={"profile": profile})
    assert updated.status_code == 200
    assert updated.json()["tier"] == "premium"


def test_post_without_tier_is_free(client, profile):
    created = client.post("/api/v1/profiles", json={"profile": profile})
    assert created.status_code == 200
    assert created.json()["tier"] == "free"


def test_put_with_explicit_tier_still_changes_it(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    updated = client.put(f"/api/v1/profiles/{profile_id}", json={"profile": profile, "tier": "free"})
    assert updated.json()["tier"] == "free"


def test_put_without_tier_needs_no_token_on_a_paid_profile(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    created = client.post(
        "/api/v1/profiles", json={"profile": profile, "tier": "premium"}, headers={"x-jobbot-token": "op-token"}
    )
    profile_id = created.json()["id"]
    updated = client.put(f"/api/v1/profiles/{profile_id}", json={"profile": profile})
    assert updated.status_code == 200
    assert updated.json()["tier"] == "premium"
