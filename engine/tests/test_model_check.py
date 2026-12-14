"""jobbot model-check reports the local model setup and runs one test rewrite (issue 75)."""

from __future__ import annotations

import http.server
import json
import socket
import threading

import pytest
from jobbot import cli, generate, schema
from jobbot.paths import FIXTURES


def _sample():
    profile = schema.example_profile()
    jobs = json.loads((FIXTURES / "sample-jobs.json").read_text(encoding="utf-8"))
    job = next(item for item in jobs if item.get("title") == "CNC Machinist")
    return generate.build_packet(profile, job, use_ollama=False)["documents"]


class _Model:
    """Speaks Ollama or the OpenAI-style API and answers with `content`."""

    def __init__(self, api, content, names=("fake:latest",)):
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
                if api == "openai":
                    self._send({"data": [{"id": name} for name in names]})
                else:
                    self._send({"models": [{"name": name} for name in names]})

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if api == "openai":
                    self._send({"choices": [{"message": {"content": outer.content}}]})
                else:
                    self._send({"response": outer.content})

        self.content = content
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in (
        "JOBBOT_MODEL_API",
        "JOBBOT_OLLAMA_URL",
        "JOBBOT_OLLAMA_MODEL",
        "JOBBOT_ALLOW_REMOTE_OLLAMA",
        "JOBBOT_MODEL_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)


def _check(capsys):
    code = cli.main(["model-check"])
    return code, capsys.readouterr().out


def _clean_draft():
    documents = _sample()
    return json.dumps(
        {
            "resume_markdown": documents["resume_markdown"].replace("### Professional summary", "### Summary", 1),
            "cover_letter_markdown": documents["cover_letter_markdown"],
        }
    )


@pytest.mark.parametrize("api", ["ollama", "openai"])
def test_working_model_passes(monkeypatch, capsys, api):
    server = _Model(api, _clean_draft())
    monkeypatch.setenv("JOBBOT_MODEL_API", api)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code, out = _check(capsys)
    finally:
        server.close()
    assert code == 0, out
    assert f"Protocol: {api}" in out
    assert "Answering: yes" in out
    assert "Models: fake:latest" in out
    assert "Using: fake:latest (first listed" in out
    assert "passed the honesty check" in out


def test_invented_employer_fails_with_the_reason(monkeypatch, capsys):
    documents = _sample()
    planted = documents["resume_markdown"].replace(
        "### Skills", "#### Senior Machinist, Acme Robotics\n\n- Ran a 40-person shop.\n\n### Skills", 1
    )
    content = json.dumps({"resume_markdown": planted, "cover_letter_markdown": documents["cover_letter_markdown"]})
    server = _Model("ollama", content)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code, out = _check(capsys)
    finally:
        server.close()
    assert code == 1
    assert "failed the honesty check" in out
    assert "Acme Robotics" in out


def test_unusable_reply_fails(monkeypatch, capsys):
    server = _Model("ollama", "sorry, I cannot do that")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code, out = _check(capsys)
    finally:
        server.close()
    assert code == 1
    assert "no usable draft" in out


def test_model_setting_is_named(monkeypatch, capsys):
    server = _Model("ollama", _clean_draft(), names=())
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    monkeypatch.setenv("JOBBOT_OLLAMA_MODEL", "picked:7b")
    try:
        code, out = _check(capsys)
    finally:
        server.close()
    assert code == 0, out
    assert "Models: none listed" in out
    assert "Using: picked:7b (from JOBBOT_OLLAMA_MODEL)" in out


def test_no_models_and_no_setting(monkeypatch, capsys):
    server = _Model("ollama", _clean_draft(), names=())
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code, out = _check(capsys)
    finally:
        server.close()
    assert code == 1
    assert "Using: nothing" in out


def test_server_down(monkeypatch, capsys):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", f"http://127.0.0.1:{port}")
    code, out = _check(capsys)
    assert code == 1
    assert "Answering: no" in out


def test_refused_server_and_unknown_protocol(monkeypatch, capsys):
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", "https://api.openai.com")
    code, out = _check(capsys)
    assert code == 1
    assert "is refused" in out
    monkeypatch.setenv("JOBBOT_MODEL_API", "gpt")
    code, out = _check(capsys)
    assert code == 1
    assert "'gpt' is not known" in out
