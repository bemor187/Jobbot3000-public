"""Every billing route checks the period the same way (issue 45). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import pytest

from jobbot import store
from test_engine import client, profile  # noqa: F401  (pytest fixtures)

BAD = ["abcd-ef", "2026-13", "2026-00", "2026-1x", "202612", "26-12"]


def _profile_id(client, profile):
    return client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]


@pytest.mark.parametrize("period", BAD)
def test_bad_periods_are_refused_everywhere(client, profile, period, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = _profile_id(client, profile)
    assert client.get(f"/api/v1/billing/{profile_id}/{period}").status_code == 422
    assert client.post(f"/api/v1/billing/{profile_id}/{period}/mark-refund", json={}).status_code == 422
    assert client.get(f"/api/v1/operator/refunds/{period}").status_code == 422


def test_good_period_still_works(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = _profile_id(client, profile)
    period = store.current_period()
    assert client.get(f"/api/v1/billing/{profile_id}/{period}").status_code == 200
    assert client.get(f"/api/v1/operator/refunds/{period}").status_code == 200
    assert client.get(f"/api/v1/billing/{profile_id}/2026-01").status_code == 200


def test_mark_refund_refuses_a_month_that_has_not_started(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    profile_id = _profile_id(client, profile)
    year, month = (int(part) for part in store.current_period().split("-"))
    future = f"{year + 1}-{month:02d}"
    refused = client.post(f"/api/v1/billing/{profile_id}/{future}/mark-refund", json={})
    assert refused.status_code == 409
    assert client.get(f"/api/v1/billing/{profile_id}/{future}").json()["status"] != "issued"
