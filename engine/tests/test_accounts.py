"""Accounts for hosted use (issues 154 and 155): sign-up, sign-in, one profile per account,
no way into another account's rows, and deletion of everything."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from jobbot import accounts, schema, store
from test_engine import SMTP_ENV, _job, jobs  # noqa: F401  (pytest fixtures)

PASSWORD = "correct horse battery"


@pytest.fixture()
def hosted(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("JOBBOT_ACCOUNTS", "1")
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-test-value-123")
    monkeypatch.setenv("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "50")
    for name in SMTP_ENV:
        monkeypatch.delenv(name, raising=False)
    from jobbot.api import app

    def new_client():
        return TestClient(app, base_url="https://testserver")

    return new_client


def _signup(client, email):
    response = client.post("/api/v1/account/signup", json={"email": email, "password": PASSWORD, "agree": True, "adult": True})
    assert response.status_code == 200, response.text
    return response


def _with_profile(client, email):
    _signup(client, email)
    created = client.post("/api/v1/profiles", json={"profile": schema.example_profile()})
    assert created.status_code == 200, created.text
    return created.json()["id"]


def test_accounts_are_off_unless_turned_on(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("JOBBOT_ACCOUNTS", raising=False)
    from jobbot.api import app

    client = TestClient(app)
    assert client.get("/api/v1/health").json()["accounts"] is False
    assert client.post("/api/v1/account/signup", json={"email": "a@example.com", "password": PASSWORD}).status_code == 404


def test_signup_signin_and_signout(hosted):
    client = hosted()
    response = _signup(client, "Ada@Example.com")
    assert response.json() == {"email": "ada@example.com", "profile_id": None}
    info = client.get("/api/v1/account").json()
    assert info["agreed_at"] and info["terms_version"] == info["current_terms_version"]
    assert info["privacy_version"] == info["current_privacy_version"]
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    assert client.get("/api/v1/account").json()["email"] == "ada@example.com"

    assert client.post("/api/v1/account/signout").status_code == 200
    assert client.get("/api/v1/account").status_code == 401

    other = hosted()
    wrong = other.post("/api/v1/account/signin", json={"email": "ada@example.com", "password": "not the password"})
    assert wrong.status_code == 401
    unknown = other.post("/api/v1/account/signin", json={"email": "nobody@example.com", "password": PASSWORD})
    assert unknown.json()["detail"] == wrong.json()["detail"]
    assert other.post("/api/v1/account/signin", json={"email": "ADA@example.com", "password": PASSWORD}).status_code == 200
    assert other.get("/api/v1/account").status_code == 200


@pytest.mark.parametrize(
    ("email", "password", "message"),
    [("not-an-email", PASSWORD, "valid email"), ("b@example.com", "short", "at least 10")],
)
def test_bad_signups_are_refused(hosted, email, password, message):
    response = hosted().post("/api/v1/account/signup", json={"email": email, "password": password, "agree": True, "adult": True})
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_one_account_per_email(hosted):
    _signup(hosted(), "c@example.com")
    again = hosted().post("/api/v1/account/signup", json={"email": "C@example.com", "password": PASSWORD, "agree": True, "adult": True})
    assert again.status_code == 422


def test_nothing_is_stored_in_the_clear(hosted, tmp_path):
    _signup(hosted(), "secret.person@example.com")
    raw = (tmp_path / "jobbot.sqlite").read_bytes()
    assert b"secret.person" not in raw
    assert PASSWORD.encode() not in raw


def test_one_profile_per_account(hosted):
    client = hosted()
    profile_id = _with_profile(client, "d@example.com")
    assert client.get("/api/v1/account").json()["profile_id"] == profile_id
    second = client.post("/api/v1/profiles", json={"profile": schema.example_profile()})
    assert second.status_code == 409


def test_signed_out_requests_are_refused(hosted, jobs):
    client = hosted()
    assert client.post("/api/v1/profiles", json={"profile": schema.example_profile()}).status_code == 401
    body = {"profile": schema.example_profile(), "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}}
    assert client.post("/api/v1/generate", json=body).status_code == 401
    assert client.post("/api/v1/parse", files={"file": ("r.txt", b"Jane Doe\nWelder")}).status_code == 401


def test_no_way_into_another_accounts_rows(hosted, jobs):
    owner = hosted()
    profile_id = _with_profile(owner, "owner@example.com")
    job = _job(jobs, "CNC Machinist")
    packet = owner.post("/api/v1/generate", json={"profile_id": profile_id, "job": job, "options": {"use_ollama": False}})
    assert packet.status_code == 200, packet.text
    document_id = packet.json()["id"]

    stranger = hosted()
    _with_profile(stranger, "stranger@example.com")
    for path in (
        f"/api/v1/profiles/{profile_id}",
        f"/api/v1/profiles/{profile_id}/export",
        f"/api/v1/usage/{profile_id}",
        f"/api/v1/documents?profile_id={profile_id}",
        f"/api/v1/applications?profile_id={profile_id}",
        f"/api/v1/billing/{profile_id}/{store.current_period()}",
        f"/api/v1/documents/{document_id}",
        f"/api/v1/documents/{document_id}/resume.pdf",
    ):
        assert stranger.get(path).status_code == 404, path
    assert stranger.delete(f"/api/v1/profiles/{profile_id}").status_code == 404
    assert stranger.post("/api/v1/generate", json={"profile_id": profile_id, "job": job}).status_code == 404
    assert stranger.post("/api/v1/match", json={"profile_id": profile_id, "jobs": [job]}).status_code == 404
    assert stranger.post("/api/v1/ask", json={"profile_id": profile_id, "question": "Pay?"}).status_code == 404

    assert hosted().get(f"/api/v1/profiles/{profile_id}").status_code == 401
    assert owner.get(f"/api/v1/profiles/{profile_id}").status_code == 200
    assert owner.get(f"/api/v1/documents/{document_id}").status_code == 200


def test_operator_routes_need_the_token_when_hosted(hosted, monkeypatch):
    client = hosted()
    _with_profile(client, "e@example.com")
    assert client.get("/api/v1/operator/queue").status_code == 401
    assert client.get("/api/v1/operator/queue", headers={"x-jobbot-token": "op-test-value-123"}).status_code == 200
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN")
    assert client.get("/api/v1/operator/queue").status_code == 401


def test_a_new_profile_cannot_start_on_a_paid_tier(hosted):
    client = hosted()
    _signup(client, "f@example.com")
    response = client.post("/api/v1/profiles", json={"profile": schema.example_profile(), "tier": "premium"})
    assert response.status_code == 401


def test_deleting_the_account_removes_everything(hosted, jobs, tmp_path):
    client = hosted()
    profile_id = _with_profile(client, "gone@example.com")
    job = _job(jobs, "CNC Machinist")
    client.post("/api/v1/generate", json={"profile_id": profile_id, "job": job, "options": {"use_ollama": False}})
    assert client.request("DELETE", "/api/v1/account", json={"password": "wrong password!"}).status_code == 401
    assert store.get_profile(profile_id) is not None

    assert client.request("DELETE", "/api/v1/account", json={"password": PASSWORD}).status_code == 200
    assert client.get("/api/v1/account").status_code == 401
    assert store.get_profile(profile_id) is None
    with store.connect() as connection:
        for table in ("accounts", "sessions", "documents", "matches", "usage"):
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table
    again = hosted().post("/api/v1/account/signin", json={"email": "gone@example.com", "password": PASSWORD})
    assert again.status_code == 401


def test_deleting_the_profile_frees_the_account_for_a_new_one(hosted):
    client = hosted()
    profile_id = _with_profile(client, "redo@example.com")
    assert client.delete(f"/api/v1/profiles/{profile_id}").status_code == 200
    assert client.get("/api/v1/account").json()["profile_id"] is None
    assert client.post("/api/v1/profiles", json={"profile": schema.example_profile()}).status_code == 200


def test_failed_signins_are_limited(hosted, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_SIGNIN_FAILURES_PER_DAY", "3")
    _signup(hosted(), "h@example.com")
    client = hosted()
    for _ in range(3):
        assert client.post("/api/v1/account/signin", json={"email": "h@example.com", "password": "nope nope nope"}).status_code == 401
    blocked = client.post("/api/v1/account/signin", json={"email": "h@example.com", "password": PASSWORD})
    assert blocked.status_code == 429


def test_expired_and_unknown_sessions_are_refused(hosted, monkeypatch):
    client = hosted()
    _signup(client, "old@example.com")
    assert accounts.session_account("not-a-real-token") is None
    with store.connect() as connection:
        connection.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert client.get("/api/v1/account").status_code == 401


def test_passwords_are_salted_scrypt():
    first, second = accounts.hash_password(PASSWORD), accounts.hash_password(PASSWORD)
    assert first != second and first.startswith("scrypt$")
    assert accounts.check_password(PASSWORD, first)
    assert not accounts.check_password(PASSWORD + "x", first)
    assert not accounts.check_password(PASSWORD, "garbage")


@pytest.mark.parametrize("body", [{}, {"agree": True}, {"adult": True}, {"agree": False, "adult": True}])
def test_signup_needs_age_and_agreement(hosted, body):
    response = hosted().post("/api/v1/account/signup", json={"email": "young@example.com", "password": PASSWORD, **body})
    assert response.status_code == 422
    assert "18 or older" in response.json()["detail"]
    with store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0


def test_agreement_versions_follow_the_documents(hosted, monkeypatch):
    from jobbot import legal

    client = hosted()
    _signup(client, "versions@example.com")
    first = client.get("/api/v1/account").json()
    served = client.get("/api/v1/legal/terms")
    assert served.headers["x-legal-version"] == first["terms_version"]
    monkeypatch.setattr(legal, "text", lambda name: "changed text")
    later = client.get("/api/v1/account").json()
    assert later["terms_version"] == first["terms_version"]
    assert later["current_terms_version"] != first["terms_version"]


def test_signin_screen_has_the_agreement_box_and_links():
    from jobbot.paths import WEB

    page = (WEB / "index.html").read_text(encoding="utf-8")
    form = page[page.index('id="signin-form"') : page.index("</form>")]
    assert 'id="signup-agree" type="checkbox">' in form
    assert "18 or older" in form
    assert 'href="/legal.html?doc=terms"' in form and 'href="/legal.html?doc=privacy"' in form
    assert "agree: true, adult: true" in (WEB / "app.js").read_text(encoding="utf-8")
