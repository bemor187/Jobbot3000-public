"""Confirmation email from the outbox (issue 3). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import json
import sqlite3

import pytest
from jobbot import mailer, store
from test_engine import SMTP_ENV, _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


class FakeSMTP:
    """Stands in for smtplib.SMTP and SMTP_SSL. No network."""

    instances: list = []
    fail = False

    def __init__(self, host, port, timeout=None, context=None):
        self.host = host
        self.port = port
        self.calls = []
        self.messages = []
        FakeSMTP.instances.append(self)
        if FakeSMTP.fail:
            raise ConnectionRefusedError("fake server is down")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, message, from_addr=None, to_addrs=None):
        self.messages.append((message, from_addr, to_addrs))


@pytest.fixture()
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    FakeSMTP.fail = False
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def _smtp_on(monkeypatch):
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "smtp.test.invalid")
    monkeypatch.setenv("JOBBOT_SMTP_FROM", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_USER", "jobbot-user")
    monkeypatch.setenv("JOBBOT_SMTP_PASSWORD", "not-a-real-secret")


def _confirmed(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    assert queued.status_code == 200, queued.text
    application_id = queued.json()["application"]["id"]
    confirmed = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "Saw the thank-you page."})
    assert confirmed.status_code == 200, confirmed.text
    return application_id, confirmed.json()


def _real_email(profile):
    copy = json.loads(json.dumps(profile))
    copy["identity"]["email"] = "ada@example.com"
    return copy


def test_confirm_email_off_writes_file_only(client, profile, jobs, fake_smtp, tmp_path):
    assert client.get("/api/v1/health").json()["email"] is False
    application_id, body = _confirmed(client, _real_email(profile), jobs)
    assert body["application"]["status"] == "applied"
    assert body["email_status"]["sent"] is False
    assert "off" in body["email_status"]["detail"]
    assert body["application"]["email_sent_at"] is None
    assert body["application"]["email_error"] is None
    assert (tmp_path / "outbox" / f"{application_id}.md").is_file()
    assert fake_smtp.instances == []


def test_confirm_sends_outbox_to_profile_email(client, profile, jobs, fake_smtp, monkeypatch, tmp_path):
    _smtp_on(monkeypatch)
    health = client.get("/api/v1/health").json()
    assert health["email"] is True
    assert "smtp.test.invalid" not in json.dumps(health)
    application_id, body = _confirmed(client, _real_email(profile), jobs)
    assert body["email_status"] == {"sent": True, "detail": "sent to ada@example.com"}
    assert body["application"]["status"] == "applied"
    assert body["application"]["email_sent_at"]
    assert body["application"]["email_error"] is None
    assert len(fake_smtp.instances) == 1
    server = fake_smtp.instances[0]
    assert (server.host, server.port) == ("smtp.test.invalid", 587)
    assert server.calls == ["starttls", ("login", "jobbot-user", "not-a-real-secret")]
    assert len(server.messages) == 1
    message, from_addr, to_addrs = server.messages[0]
    assert to_addrs == ["ada@example.com"]
    assert message["To"] == "ada@example.com"
    assert message["From"] == "jobbot@example.com"
    outbox = (tmp_path / "outbox" / f"{application_id}.md").read_text(encoding="utf-8")
    first, _, rest = outbox.partition("\n")
    assert message["Subject"] == first.removeprefix("Subject: ")
    assert message["Subject"].startswith("Application submitted: CNC Machinist")
    assert message.get_content().strip() == rest.strip()
    assert not message.is_multipart()
    again = client.post(f"/api/v1/applications/{application_id}/send-email")
    assert again.status_code == 409


def test_confirm_placeholder_email_is_not_sent(client, profile, jobs, fake_smtp, monkeypatch):
    _smtp_on(monkeypatch)
    assert profile["identity"]["email"] == "{{EMAIL}}"
    _, body = _confirmed(client, profile, jobs)
    assert body["application"]["status"] == "applied"
    assert body["email_status"]["sent"] is False
    assert "placeholder" in body["email_status"]["detail"]
    assert body["application"]["email_error"] == body["email_status"]["detail"]
    assert fake_smtp.instances == []
    for bad in ("", None, "not an address", "a@b", "ada@@example.com"):
        assert mailer.address_problem(bad)
    assert mailer.address_problem("ada@example.com") is None


def test_confirm_send_failure_keeps_applied_and_retry_sends(client, profile, jobs, fake_smtp, monkeypatch, tmp_path):
    _smtp_on(monkeypatch)
    fake_smtp.fail = True
    application_id, body = _confirmed(client, _real_email(profile), jobs)
    assert body["application"]["status"] == "applied"
    assert body["email_status"]["sent"] is False
    assert "ConnectionRefusedError" in body["application"]["email_error"]
    assert "not-a-real-secret" not in body["application"]["email_error"]
    assert body["application"]["email_sent_at"] is None
    assert (tmp_path / "outbox" / f"{application_id}.md").is_file()
    fake_smtp.fail = False
    retried = client.post(f"/api/v1/applications/{application_id}/send-email")
    assert retried.status_code == 200, retried.text
    assert retried.json()["email_status"]["sent"] is True
    assert retried.json()["application"]["email_sent_at"]
    assert retried.json()["application"]["email_error"] is None
    assert fake_smtp.instances[-1].messages[0][2] == ["ada@example.com"]


def test_send_email_route_guards(client, profile, jobs, fake_smtp, monkeypatch):
    _smtp_on(monkeypatch)
    profile_id = client.post("/api/v1/profiles", json={"profile": _real_email(profile), "tier": "premium"}).json()["id"]
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    application_id = queued.json()["application"]["id"]
    assert client.post(f"/api/v1/applications/{application_id}/send-email").status_code == 409
    assert client.post("/api/v1/applications/nope/send-email").status_code == 404
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "operator")
    assert client.post(f"/api/v1/applications/{application_id}/send-email").status_code == 401
    assert fake_smtp.instances == []


def test_smtp_security_none_only_for_localhost(monkeypatch):
    for name in SMTP_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "smtp.test.invalid")
    monkeypatch.setenv("JOBBOT_SMTP_FROM", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_SECURITY", "none")
    assert mailer.configured() is False
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "127.0.0.1")
    assert mailer.configured() is True


def test_migration_adds_email_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    old = sqlite3.connect(tmp_path / "jobbot.sqlite")
    old.execute(
        """
        CREATE TABLE applications (
          id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, period TEXT NOT NULL, company TEXT, title TEXT,
          url TEXT, location TEXT, status TEXT NOT NULL, score REAL, reason TEXT, document_id TEXT,
          confirmation_note TEXT, email_path TEXT, submitted_at TEXT, created_at TEXT NOT NULL
        )
        """
    )
    old.execute(
        "INSERT INTO applications (id, profile_id, period, status, created_at) VALUES ('a1', 'p1', '2026-12', 'applied', 'now')"
    )
    old.commit()
    old.close()
    with store.connect() as connection:
        names = [row["name"] for row in connection.execute("PRAGMA table_info(applications)")]
    assert "email_sent_at" in names and "email_error" in names
    with store.connect() as connection:
        again = [row["name"] for row in connection.execute("PRAGMA table_info(applications)")]
    assert again == names
    row = store.get_application("a1")
    assert row["email_sent_at"] is None and row["email_error"] is None
