"""Operator list of refunds due for a month (issue 25). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import copy

from jobbot import store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def _make(client, profile, name, tier):
    renamed = copy.deepcopy(profile)
    renamed["identity"]["full_name"] = name
    return client.post("/api/v1/profiles", json={"profile": renamed, "tier": tier}).json()["id"]


def test_refund_list_covers_premium_profiles_due_first(client, profile, jobs):
    period = store.current_period()
    busy = _make(client, profile, "Busy Candidate", "premium")
    quiet = _make(client, profile, "Quiet Candidate", "premium")
    paid = _make(client, profile, "Paid Back", "premium")
    _make(client, profile, "Free Candidate", "free")
    _make(client, profile, "Self Candidate", "self_serve")
    queued = client.post("/api/v1/applications", json={"profile_id": busy, "job": _job(jobs, "CNC Machinist")})
    assert queued.status_code == 200, queued.text
    marked = client.post(f"/api/v1/billing/{paid}/{period}/mark-refund", json={"note": "Sent 12-12 by hand."})
    assert marked.status_code == 200, marked.text

    response = client.get(f"/api/v1/operator/refunds/{period}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["period"] == period
    assert body["due"] == 1
    rows = body["profiles"]
    assert [row["profile_name"] for row in rows] == ["Quiet Candidate", "Paid Back", "Busy Candidate"]
    assert [row["status"] for row in rows] == ["due", "issued", "not_due"]
    assert rows[0]["profile_id"] == quiet
    assert rows[1]["note"] == "Sent 12-12 by hand."
    assert rows[2]["matches_found"] == 1
    for row in rows:
        single = client.get(f"/api/v1/billing/{row['profile_id']}/{period}").json()
        assert single["status"] == row["status"]


def test_refund_list_checks_period_and_token(client, monkeypatch):
    assert client.get("/api/v1/operator/refunds/2026-1").status_code == 422
    assert client.get("/api/v1/operator/refunds/abcd-ef").status_code == 422
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "secret-for-test")
    assert client.get("/api/v1/operator/refunds/2026-12").status_code == 401
    allowed = client.get("/api/v1/operator/refunds/2026-12", headers={"x-jobbot-token": "secret-for-test"})
    assert allowed.status_code == 200
    assert allowed.json()["profiles"] == []
