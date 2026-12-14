"""A model server that asks for a token, like LM Studio with authentication on (issue 105)."""

from __future__ import annotations

import http.server
import json
import threading

import pytest
from jobbot import cli, generate
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)

TOKEN = "lm-test-token-123"


class _TokenServer:
    def __init__(self, content):
        outer = self
        self.seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, payload, status=200):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _allowed(self):
                header = self.headers.get("Authorization")
                outer.seen.append((self.command, self.path, header))
                if header != f"Bearer {TOKEN}":
                    self._send({"error": "unauthorized"}, 401)
                    return False
                return True

            def do_GET(self):
                if not self._allowed():
                    return
                self._send({"object": "list", "data": [{"id": "local-8b", "object": "model"}]})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                if not self._allowed():
                    return
                self._send({"choices": [{"index": 0, "message": {"role": "assistant", "content": outer.content}}]})

        self.content = content
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def token_server(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    draft = {
        "resume_markdown": documents["resume_markdown"].replace("### Professional summary", "### Summary", 1),
        "cover_letter_markdown": documents["cover_letter_markdown"],
    }
    server = _TokenServer(json.dumps(draft))
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("JOBBOT_MODEL_API_KEY", raising=False)
    yield server, job
    server.close()


def test_without_the_token_the_template_is_used(token_server, profile):
    server, job = token_server
    assert generate.ollama_up() is False
    packet = generate.build_packet(profile, job, use_ollama=True)
    assert packet["generator"] == "template"


def test_with_the_token_the_model_is_used(token_server, profile, monkeypatch):
    server, job = token_server
    monkeypatch.setenv("JOBBOT_MODEL_API_KEY", TOKEN)
    packet = generate.build_packet(profile, job, use_ollama=True)
    assert packet["generator"] == "ollama"
    assert packet["model"] == "local-8b"
    assert {(method, header) for method, _path, header in server.seen} == {("GET", f"Bearer {TOKEN}"), ("POST", f"Bearer {TOKEN}")}


def test_model_check_says_a_token_is_set_but_never_prints_it(token_server, monkeypatch, capsys):
    monkeypatch.setenv("JOBBOT_MODEL_API_KEY", TOKEN)
    cli.main(["model-check"])
    out = capsys.readouterr().out
    assert "Token: set" in out
    assert TOKEN not in out


def test_no_header_when_no_token(monkeypatch):
    monkeypatch.delenv("JOBBOT_MODEL_API_KEY", raising=False)
    assert generate._model_headers() == {}
    monkeypatch.setenv("JOBBOT_MODEL_API_KEY", "   ")
    assert generate._model_headers() == {}
