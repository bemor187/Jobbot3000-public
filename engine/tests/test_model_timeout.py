"""JOBBOT_MODEL_TIMEOUT_SECONDS sets how long one model rewrite may take (issue 73)."""

from __future__ import annotations

import http.server
import json
import threading
import time

from jobbot import cli, generate
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)


class _SlowModel:
    def __init__(self, draft, delay):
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
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def do_GET(self):
                self._send({"models": [{"name": "slow:latest"}]})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                time.sleep(outer.delay)
                self._send({"response": json.dumps(outer.draft)})

        self.draft = draft
        self.delay = delay
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _draft(profile, job):
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    return {
        "resume_markdown": documents["resume_markdown"].replace("### Professional summary", "### Summary", 1),
        "cover_letter_markdown": documents["cover_letter_markdown"],
    }


def _run(monkeypatch, profile, job, delay, timeout):
    server = _SlowModel(_draft(profile, job), delay)
    monkeypatch.delenv("JOBBOT_MODEL_API", raising=False)
    monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    monkeypatch.setenv("JOBBOT_MODEL_TIMEOUT_SECONDS", str(timeout))
    started = time.monotonic()
    try:
        packet = generate.build_packet(profile, job, use_ollama=True)
    finally:
        server.close()
    return packet, time.monotonic() - started


def test_slow_model_past_the_limit_falls_back(monkeypatch, profile, jobs):
    packet, elapsed = _run(monkeypatch, profile, _job(jobs, "CNC Machinist"), delay=3, timeout=1)
    assert packet["generator"] == "template"
    assert elapsed < 2.8


def test_slow_model_within_a_longer_limit_is_used(monkeypatch, profile, jobs):
    packet, _ = _run(monkeypatch, profile, _job(jobs, "CNC Machinist"), delay=1, timeout=5)
    assert packet["generator"] == "ollama"


def test_timeout_setting_values(monkeypatch):
    monkeypatch.delenv("JOBBOT_MODEL_TIMEOUT_SECONDS", raising=False)
    assert generate.model_timeout_seconds() == 120
    monkeypatch.setenv("JOBBOT_MODEL_TIMEOUT_SECONDS", "300")
    assert generate.model_timeout_seconds() == 300
    for bad in ("0", "-5", "fast", "1.5"):
        monkeypatch.setenv("JOBBOT_MODEL_TIMEOUT_SECONDS", bad)
        assert generate.model_timeout_seconds() == 120
        assert any("JOBBOT_MODEL_TIMEOUT_SECONDS" in line for line in cli.setting_problems())
