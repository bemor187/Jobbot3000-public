"""The packet page shows the notes: keyword coverage, gaps and checks (issue 145)."""

from __future__ import annotations

from jobbot.paths import WEB
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def test_generate_returns_notes_with_the_keyword_report(client, profile, jobs):
    body = {"profile": profile, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}}
    packet = client.post("/api/v1/generate", json=body).json()
    notes = packet["documents"]["notes_markdown"]
    assert notes.strip()
    assert "keyword" in notes.lower()


def test_page_has_a_notes_view_and_download():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="notes-view"' in page
    assert 'id="download-notes"' in page
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert '$("notes-view").textContent = notes' in script
    assert 'download("notes.md"' in script
