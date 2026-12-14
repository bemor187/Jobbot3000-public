"""Each profile's plan by month and recorded payments (issue #109)."""

from __future__ import annotations

import sqlite3

import pytest

from jobbot import store
from test_engine import client, profile  # noqa: F401  (pytest fixtures)


@pytest.fixture()
def month(monkeypatch):
    """Set the month the store thinks it is."""

    def set_month(period: str) -> None:
        monkeypatch.setattr(store, "current_period", lambda: period)

    return set_month


def _make(client, profile, tier):
    return client.post("/api/v1/profiles", json={"profile": profile, "tier": tier}).json()["id"]


def _status(client, profile_id, period):
    return client.get(f"/api/v1/billing/{profile_id}/{period}").json()


def test_leaving_premium_keeps_the_past_month_premium(client, profile, month):
    month("2026-11")
    profile_id = _make(client, profile, "premium")
    month("2026-12")
    assert client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "self_serve"}).status_code == 200
    assert _status(client, profile_id, "2026-11")["status"] == "due"
    december = _status(client, profile_id, "2026-12")
    assert december["status"] == "due" and december["premium_during_period"] is True
    month("2027-01")
    assert _status(client, profile_id, "2027-01")["status"] == "not_premium"


def test_joining_premium_later_does_not_reach_back(client, profile, month):
    month("2026-11")
    profile_id = _make(client, profile, "free")
    month("2026-12")
    client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "premium"})
    assert _status(client, profile_id, "2026-11")["status"] == "not_premium"
    assert _status(client, profile_id, "2026-12")["status"] == "due"


def test_profile_made_after_the_month_held_no_plan(client, profile, month):
    month("2026-12")
    profile_id = _make(client, profile, "premium")
    assert _status(client, profile_id, "2026-11")["status"] == "not_premium"


def test_same_tier_again_adds_no_history(client, profile, month, tmp_path):
    month("2026-12")
    profile_id = _make(client, profile, "premium")
    client.patch(f"/api/v1/profiles/{profile_id}/tier", json={"tier": "premium"})
    connection = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        assert connection.execute("SELECT COUNT(*) FROM tier_history").fetchone()[0] == 1
    finally:
        connection.close()


def test_profile_without_history_uses_current_tier(client, profile, tmp_path):
    profile_id = _make(client, profile, "premium")
    connection = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        connection.execute("DELETE FROM tier_history")
        connection.commit()
    finally:
        connection.close()
    assert _status(client, profile_id, store.current_period())["status"] == "due"


def test_operator_list_covers_past_premium_and_shows_payment(client, profile, month):
    month("2026-11")
    left = _make(client, profile, "premium")
    _make(client, profile, "free")
    month("2026-12")
    client.patch(f"/api/v1/profiles/{left}/tier", json={"tier": "free"})
    paid = client.post(
        "/api/v1/operator/payments",
        json={"profile_id": left, "period": "2026-11", "plan": "premium", "amount": 4, "note": "Paid by hand."},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["payment"]["amount"] == "4.00"
    rows = client.get("/api/v1/operator/refunds/2026-11").json()["profiles"]
    assert [row["profile_id"] for row in rows] == [left]
    assert rows[0]["paid"] is True
    assert client.get("/api/v1/operator/refunds/2027-01").json()["profiles"] == []


def test_premium_payment_makes_the_month_premium(client, profile, month):
    month("2026-12")
    profile_id = _make(client, profile, "free")
    assert _status(client, profile_id, "2026-12")["status"] == "not_premium"
    client.post(
        "/api/v1/operator/payments",
        json={"profile_id": profile_id, "period": "2026-12", "plan": "premium", "amount": 4},
    )
    evaluation = _status(client, profile_id, "2026-12")
    assert evaluation["status"] == "due"
    assert [item["plan"] for item in evaluation["payments"]] == ["premium"]
    assert "note" not in evaluation["payments"][0]


def test_self_serve_payment_is_recorded_but_not_premium(client, profile, month):
    month("2026-12")
    profile_id = _make(client, profile, "free")
    client.post(
        "/api/v1/operator/payments",
        json={"profile_id": profile_id, "period": "2026-12", "plan": "self_serve", "amount": 2},
    )
    evaluation = _status(client, profile_id, "2026-12")
    assert evaluation["status"] == "not_premium"
    assert evaluation["payments"][0]["amount"] == "2.00"


@pytest.mark.parametrize(
    "change, code",
    [
        ({"plan": "free"}, 422),
        ({"plan": "gold"}, 422),
        ({"period": "2026-13"}, 422),
        ({"amount": -1}, 422),
        ({"note": "x" * 1001}, 422),
        ({"profile_id": "missing"}, 404),
    ],
)
def test_payment_route_checks_its_input(client, profile, change, code):
    profile_id = _make(client, profile, "free")
    body = {"profile_id": profile_id, "period": "2026-12", "plan": "premium", "amount": 4} | change
    assert client.post("/api/v1/operator/payments", json=body).status_code == code


def test_payment_routes_need_the_token(client, profile, monkeypatch):
    profile_id = _make(client, profile, "free")
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "secret-for-test")
    body = {"profile_id": profile_id, "period": "2026-12", "plan": "premium", "amount": 4}
    assert client.post("/api/v1/operator/payments", json=body).status_code == 401
    assert client.get(f"/api/v1/operator/payments/{profile_id}").status_code == 401
    headers = {"x-jobbot-token": "secret-for-test"}
    assert client.post("/api/v1/operator/payments", json=body, headers=headers).status_code == 200
    listed = client.get(f"/api/v1/operator/payments/{profile_id}", headers=headers)
    assert [item["plan"] for item in listed.json()["payments"]] == ["premium"]


def test_note_is_encrypted_exported_and_deleted(client, profile, tmp_path):
    profile_id = _make(client, profile, "free")
    client.post(
        "/api/v1/operator/payments",
        json={"profile_id": profile_id, "period": "2026-12", "plan": "premium", "amount": 4, "note": "Zelle ref ZQ-7781"},
    )
    assert b"ZQ-7781" not in (tmp_path / "jobbot.sqlite").read_bytes()
    exported = client.get(f"/api/v1/profiles/{profile_id}/export").json()
    assert exported["payments"][0]["note"] == "Zelle ref ZQ-7781"
    assert [row["tier"] for row in exported["tier_history"]] == ["free"]
    assert client.delete(f"/api/v1/profiles/{profile_id}").status_code == 200
    connection = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        for table in ("payments", "tier_history"):
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    finally:
        connection.close()
