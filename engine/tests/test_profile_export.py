"""Download everything stored for a profile (issue 89)."""

from __future__ import annotations

import json
from pathlib import Path

from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)

ROOT = Path(__file__).resolve().parents[2]


def test_export_holds_everything_for_one_profile(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    other_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "free"}).json()["id"]
    generated = client.post(
        "/api/v1/generate",
        json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}},
    )
    assert generated.status_code == 200, generated.text
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    application_id = queued.json()["application"]["id"]
    client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "Saw the thank-you page."})
    client.post(
        "/api/v1/generate",
        json={"profile_id": other_id, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}},
    )

    response = client.get(f"/api/v1/profiles/{profile_id}/export")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert profile_id in response.headers["content-disposition"]
    body = json.loads(response.content)
    assert body["profile"]["id"] == profile_id
    assert body["profile"]["profile"] == client.get(f"/api/v1/profiles/{profile_id}").json()["profile"]
    assert {document["id"] for document in body["documents"]} >= {generated.json()["id"]}
    assert all(document["documents"]["resume_markdown"] for document in body["documents"])
    assert [row["id"] for row in body["applications"]] == [application_id]
    assert body["applications"][0]["confirmation_note"] == "Saw the thank-you page."
    assert "email_path" not in body["applications"][0]
    assert body["usage"] and body["usage"][0]["count"] >= 1
    assert body["model_answer_usage"] == []
    assert all(row.get("profile_id", profile_id) == profile_id for row in body["matches"] + body["applications"])
    assert other_id not in response.text


def test_export_unknown_profile_is_404(client):
    assert client.get("/api/v1/profiles/no-such-profile/export").status_code == 404


def test_export_after_delete_is_404(client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    client.delete(f"/api/v1/profiles/{profile_id}")
    assert client.get(f"/api/v1/profiles/{profile_id}/export").status_code == 404


def test_page_has_download_button():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'id="export-profile"' in html
    assert "/export`" in script
