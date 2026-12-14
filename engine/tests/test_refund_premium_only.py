"""The per-profile refund check is premium only (issue 47). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import pytest

from jobbot import store
from test_engine import client, profile  # noqa: F401  (pytest fixtures)


def _make(client, profile, tier):
    return client.post("/api/v1/profiles", json={"profile": profile, "tier": tier}).json()["id"]


@pytest.mark.parametrize("tier", ["free", "self_serve"])
def test_quiet_month_is_not_due_off_premium(client, profile, tier, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = _make(client, profile, tier)
    result = client.get(f"/api/v1/billing/{profile_id}/{store.current_period()}").json()
    assert result["refund_due"] is False
    assert result["status"] == "not_premium"
    marked = client.post(f"/api/v1/billing/{profile_id}/{store.current_period()}/mark-refund", json={})
    assert marked.status_code == 409


def test_quiet_premium_month_is_still_due(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = _make(client, profile, "premium")
    result = client.get(f"/api/v1/billing/{profile_id}/{store.current_period()}").json()
    assert result["refund_due"] is True and result["status"] == "due"


def test_recorded_refund_stays_issued_after_leaving_premium(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = _make(client, profile, "premium")
    period = store.current_period()
    assert client.post(f"/api/v1/billing/{profile_id}/{period}/mark-refund", json={"note": "Sent."}).status_code == 200
    client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "free"})
    assert client.get(f"/api/v1/billing/{profile_id}/{period}").json()["status"] == "issued"


def test_plan_screen_explains_not_premium(client):
    assert "The refund guarantee is part of the premium plan" in client.get("/app.js").text
