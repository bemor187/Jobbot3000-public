"""One client address can't make unlimited profiles, each with a fresh free limit (issue #108)."""

from __future__ import annotations

import sqlite3

from jobbot import store
from jobbot.cli import setting_problems
from test_engine import client, profile  # noqa: F401  (pytest fixtures)


def _create(client, profile, headers=None):
    return client.post("/api/v1/profiles", json={"profile": profile}, headers=headers or {})


def test_limit_per_client_per_day(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "2")
    assert _create(client, profile).status_code == 200
    assert _create(client, profile).status_code == 200
    refused = _create(client, profile)
    assert refused.status_code == 429
    assert "2 new profiles today" in refused.json()["detail"]


def test_default_limit_is_five(client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", raising=False)
    for _ in range(5):
        assert _create(client, profile).status_code == 200
    assert _create(client, profile).status_code == 429


def test_refused_request_stores_nothing(client, profile, monkeypatch, tmp_path):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "1")
    assert _create(client, profile).status_code == 200
    assert _create(client, profile).status_code == 429
    connection = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        assert connection.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] == 1
    finally:
        connection.close()


def test_invalid_profile_does_not_count(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "1")
    assert client.post("/api/v1/profiles", json={"profile": {"nope": True}}).status_code == 422
    assert _create(client, profile).status_code == 200


def test_operator_token_skips_the_limit(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "1")
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "secret-token")
    assert _create(client, profile).status_code == 200
    assert _create(client, profile).status_code == 429
    wrong = _create(client, profile, {"x-jobbot-token": "wrong"})
    assert wrong.status_code == 429
    for _ in range(3):
        assert _create(client, profile, {"x-jobbot-token": "secret-token"}).status_code == 200


def test_forwarded_header_ignored_unless_trusted(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "1")
    monkeypatch.delenv("JOBBOT_TRUST_PROXY", raising=False)
    assert _create(client, profile, {"x-forwarded-for": "203.0.113.1"}).status_code == 200
    # A different forwarded address doesn't help without JOBBOT_TRUST_PROXY.
    assert _create(client, profile, {"x-forwarded-for": "203.0.113.2"}).status_code == 429


def test_forwarded_header_used_when_trusted(client, profile, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "1")
    monkeypatch.setenv("JOBBOT_TRUST_PROXY", "1")
    assert _create(client, profile, {"x-forwarded-for": "203.0.113.1, 10.0.0.1"}).status_code == 200
    assert _create(client, profile, {"x-forwarded-for": "203.0.113.1"}).status_code == 429
    assert _create(client, profile, {"x-forwarded-for": "203.0.113.2"}).status_code == 200


def test_address_is_hashed_and_old_days_dropped(client, profile, monkeypatch, tmp_path):
    monkeypatch.setenv("JOBBOT_TRUST_PROXY", "1")
    assert _create(client, profile, {"x-forwarded-for": "198.51.100.7"}).status_code == 200
    raw = (tmp_path / "jobbot.sqlite").read_bytes()
    assert b"198.51.100.7" not in raw
    connection = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        connection.execute("INSERT INTO signups (client_hash, day, count) VALUES ('old', '2000-01-01', 3)")
        connection.commit()
    finally:
        connection.close()
    store.bump_signups(store.client_hash("someone"), store.today())
    connection = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        assert connection.execute("SELECT COUNT(*) FROM signups WHERE client_hash = 'old'").fetchone()[0] == 0
    finally:
        connection.close()


def test_bad_setting_is_reported(monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "0")
    assert any("JOBBOT_MAX_NEW_PROFILES_PER_DAY" in line for line in setting_problems())
