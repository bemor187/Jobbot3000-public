"""Ollama drafts and the employer check (issue 4). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import json
import os

import pytest
from jobbot import generate, honesty
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)


def test_checker_rejects_an_invented_employer(profile, jobs):
    packet = generate.build_packet(profile, _job(jobs, "CNC Machinist"), use_ollama=False)
    resume = packet["documents"]["resume_markdown"]
    assert honesty.check_employers(resume, profile) == []
    planted = resume.replace("### Skills", "#### Senior Engineer, Acme Robotics\n\n- Led a team of 40.\n\n### Skills", 1)
    assert any("Acme Robotics" in item for item in honesty.check_employers(planted, profile))
    bold = resume.replace("### Skills", "**Lead Machinist, Boston Dynamics**\n\n### Skills", 1)
    assert honesty.check_employers(bold, profile)
    earlier = resume.replace("### Skills", "Earlier: Producer, Fake Games Inc\n\n### Skills", 1)
    assert honesty.check_employers(earlier, profile)
    # Dropping a trailing LLC from a real employer is not an invention.
    short = resume.replace("### Skills", "#### Stock Associate, Maple Street Grocers\n\n### Skills", 1)
    assert honesty.check_employers(short, profile) == []


class _FakeOllama:
    """A stand-in for Ollama on 127.0.0.1 that returns whatever draft the test gives it."""

    def __init__(self, draft):
        import http.server
        import threading

        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, payload):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._send({"models": [{"name": "fake:latest"}]})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                outer.prompt = json.loads(self.rfile.read(length) or b"{}").get("prompt", "")
                self._send({"response": json.dumps(outer.draft)})

        self.draft = draft
        self.prompt = ""
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_ollama_draft_with_an_invented_employer_is_dropped(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    template = generate.build_packet(profile, job, use_ollama=False)["documents"]
    planted = template["resume_markdown"].replace(
        "### Skills", "#### Senior Machinist, Acme Robotics\n\n- Ran a 40-person shop.\n\n### Skills", 1
    )
    fake = _FakeOllama({"resume_markdown": planted, "cover_letter_markdown": template["cover_letter_markdown"]})
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", fake.url)
    monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    try:
        packet = generate.build_packet(profile, job, use_ollama=True)
    finally:
        fake.close()
    assert "VERIFIED CONTENT ONLY" in fake.prompt
    assert packet["generator"] == "template"
    assert packet["ollama_rejected"] is True
    assert packet["model"] is None
    assert "Acme Robotics" not in packet["documents"]["resume_markdown"]
    assert packet["documents"]["resume_markdown"] == template["resume_markdown"]


def test_ollama_draft_that_passes_is_used(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    template = generate.build_packet(profile, job, use_ollama=False)["documents"]
    clean = template["resume_markdown"].replace("### Professional summary", "### Summary", 1)
    fake = _FakeOllama({"resume_markdown": clean, "cover_letter_markdown": template["cover_letter_markdown"]})
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", fake.url)
    monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    try:
        packet = generate.build_packet(profile, job, use_ollama=True)
    finally:
        fake.close()
    assert packet["generator"] == "ollama"
    assert packet["model"] == "fake:latest"
    assert packet["ollama_rejected"] is False
    assert "### Summary" in packet["documents"]["resume_markdown"]


@pytest.mark.live_model
@pytest.mark.skipif(
    os.environ.get("JOBBOT_LIVE_OLLAMA") != "1",
    reason="Set JOBBOT_LIVE_OLLAMA=1 on a host where Ollama runs a model.",
)
def test_live_ollama_rewrite_and_planted_employer(profile, jobs):
    assert generate.ollama_up(), "Ollama did not answer at JOBBOT_OLLAMA_URL (default http://127.0.0.1:11434)."
    job = _job(jobs, "CNC Machinist")
    template = generate.build_packet(profile, job, use_ollama=False)["documents"]
    notes: dict = {}
    drafted = generate._ollama_draft(profile, job, template["resume_markdown"], notes=notes)
    if drafted is None:
        print("\nwhy:", notes.get("problem"))
        print("----- reply start -----")
        print(notes.get("reply", "(none received)")[:6000])
        print("----- reply end -----")
    assert drafted is not None, f"No usable resume and letter: {notes.get('problem')}"
    resume, letter, model = drafted
    print(f"\nmodel: {model}")
    violations = honesty.check_documents(resume, letter, template["notes_markdown"], profile, job)
    print("live draft violations:", violations or "none")
    planted = resume.rstrip() + "\n\n### Experience\n\n#### Senior Machinist, Acme Robotics\n\n- Ran a 40-person shop.\n"
    assert any("Acme Robotics" in item for item in honesty.check_employers(planted, profile))
    packet = generate.build_packet(profile, job, use_ollama=True)
    assert packet["honesty"]["passed"] is True
    assert packet["generator"] == ("template" if violations else "ollama")
    assert packet["ollama_rejected"] is bool(violations)
