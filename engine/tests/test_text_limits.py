"""Questions and notes have a length limit (issue 93)."""

from __future__ import annotations

from pathlib import Path

from jobbot import store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)

ROOT = Path(__file__).resolve().parents[2]


def _profile_id(client, profile, tier="free"):
    return client.post("/api/v1/profiles", json={"profile": profile, "tier": tier}).json()["id"]


def test_question_limit(client, profile):
    profile_id = _profile_id(client, profile)
    ok = client.post("/api/v1/ask", json={"profile_id": profile_id, "question": "CNC " + "x" * 496})
    assert ok.status_code == 200
    long = client.post("/api/v1/ask", json={"profile_id": profile_id, "question": "CNC " + "x" * 497})
    assert long.status_code == 422
    assert "500" in long.json()["detail"]
    modelled = client.post(
        "/api/v1/ask",
        json={"profile_id": profile_id, "question": "x" * 600, "options": {"use_model": True}},
    )
    assert modelled.status_code == 422
    assert store.get_ask_usage(profile_id, store.today()) == 0


def test_confirmation_note_limit(client, profile, jobs):
    profile_id = _profile_id(client, profile, "premium")
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    application_id = queued.json()["application"]["id"]
    long = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "y" * 1001})
    assert long.status_code == 422
    assert store.get_application(application_id)["status"] == "package_ready"
    ok = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "y" * 1000})
    assert ok.status_code == 200


def test_refund_note_limit(client, profile):
    profile_id = _profile_id(client, profile, "premium")
    period = store.current_period()
    long = client.post(f"/api/v1/billing/{profile_id}/{period}/mark-refund", json={"note": "z" * 1001})
    assert long.status_code == 422
    assert store.refund_note(profile_id, period) is None


def test_page_inputs_have_maxlength():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="ask-question" maxlength="500"' in html
    assert 'id="confirm-note" maxlength="1000"' in html
