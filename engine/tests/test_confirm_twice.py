"""Confirming an already applied row leaves the outbox record alone (issue 51)."""

from __future__ import annotations

from jobbot.paths import data_dir
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def test_second_confirm_is_refused_and_keeps_the_record(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    assert queued.status_code == 200, queued.text
    application_id = queued.json()["application"]["id"]
    first = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "First confirmation page."})
    assert first.status_code == 200, first.text
    outbox = data_dir() / first.json()["application"]["email_path"]
    original = outbox.read_text(encoding="utf-8")
    assert "First confirmation page." in original
    again = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "A different note."})
    assert again.status_code == 409
    assert outbox.read_text(encoding="utf-8") == original
    rows = client.get(f"/api/v1/applications?profile_id={profile_id}").json()["applications"]
    assert rows[0]["confirmation_note"] == "First confirmation page."
