"""Odd replies from the local model fall back to the template instead of failing the request.

These tests run a small fake model server on 127.0.0.1, so no real model is needed.
"""

from __future__ import annotations

import http.server
import json
import threading

import pytest
from jobbot import generate
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


class _Server:
    """Answers /api/tags with `tags` and /api/generate with `reply` (raw bytes or JSON)."""

    def __init__(self, tags, reply, status=200):
        outer = self
        self.requests = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, payload, status=200):
                body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._send(outer.tags)

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                outer.requests.append(json.loads(self.rfile.read(length) or b"{}"))
                self._send(outer.reply, outer.status)

        self.tags = tags
        self.reply = reply
        self.status = status
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


GOOD_TAGS = {"models": [{"name": "fake:latest"}]}


def _run(monkeypatch, profile, job, tags, reply, status=200, model=None):
    server = _Server(tags, reply, status)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    if model:
        monkeypatch.setenv("JOBBOT_OLLAMA_MODEL", model)
    else:
        monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    try:
        return generate.build_packet(profile, job, use_ollama=True), server
    finally:
        server.close()


def _template(profile, job):
    return generate.build_packet(profile, job, use_ollama=False)["documents"]


@pytest.mark.parametrize(
    "reply",
    [
        {"response": "[]"},
        {"response": "\"just a string\""},
        {"response": "42"},
        {"response": "not json at all"},
        {"response": json.dumps({"resume_markdown": {"a": 1}, "cover_letter_markdown": "Hi"})},
        {"response": json.dumps({"resume_markdown": "Hi", "cover_letter_markdown": ["x"]})},
        {"response": json.dumps({"resume_markdown": "   ", "cover_letter_markdown": "Hi"})},
        {"response": None},
        {"response": 7},
        [1, 2, 3],
        b"<html>gateway error</html>",
    ],
)
def test_odd_model_reply_falls_back_to_template(monkeypatch, profile, jobs, reply):
    job = _job(jobs, "CNC Machinist")
    packet, _ = _run(monkeypatch, profile, job, GOOD_TAGS, reply)
    assert packet["generator"] == "template"
    assert packet["model"] is None
    assert packet["documents"]["resume_markdown"] == _template(profile, job)["resume_markdown"]


@pytest.mark.parametrize(
    "tags",
    [
        {"models": "fake:latest"},
        {"models": ["fake:latest"]},
        {"models": [{"name": 5}]},
        {"models": []},
        [],
        {"models": None},
    ],
)
def test_odd_model_list_falls_back_to_template(monkeypatch, profile, jobs, tags):
    job = _job(jobs, "CNC Machinist")
    clean = _template(profile, job)
    reply = {"response": json.dumps(
        {"resume_markdown": clean["resume_markdown"], "cover_letter_markdown": clean["cover_letter_markdown"]}
    )}
    packet, server = _run(monkeypatch, profile, job, tags, reply)
    assert packet["generator"] == "template"
    assert server.requests == []


def test_server_error_falls_back_to_template(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    packet, server = _run(monkeypatch, profile, job, GOOD_TAGS, {"error": "model crashed"}, status=500)
    assert packet["generator"] == "template"
    assert len(server.requests) == 1


def test_model_setting_is_sent_and_reported(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    clean = _template(profile, job)
    reply = {"response": json.dumps(
        {"resume_markdown": clean["resume_markdown"], "cover_letter_markdown": clean["cover_letter_markdown"]}
    )}
    packet, server = _run(monkeypatch, profile, job, {"models": []}, reply, model="chosen:7b")
    assert server.requests[0]["model"] == "chosen:7b"
    assert server.requests[0]["stream"] is False
    assert packet["generator"] == "ollama"
    assert packet["model"] == "chosen:7b"


def test_odd_reply_through_the_api_is_not_a_server_error(client, monkeypatch, profile, jobs):
    server = _Server(GOOD_TAGS, {"response": "[]"})
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    try:
        created = client.post("/api/v1/profiles", json={"profile": profile})
        assert created.status_code == 200, created.text
        generated = client.post(
            "/api/v1/generate",
            json={"profile_id": created.json()["id"], "job": _job(jobs, "CNC Machinist")},
        )
    finally:
        server.close()
    assert generated.status_code == 200, generated.text
    assert generated.json()["generator"] == "template"
    assert len(server.requests) == 1
