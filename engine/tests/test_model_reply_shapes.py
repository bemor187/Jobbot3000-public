"""Small local models wrap their JSON in prose, code blocks or raw line breaks (issue 4).

The first live run on the owner's M3 (LM Studio, llama-3.1-8b-instruct) got an answer that
was not read as a resume and letter. These replies are read now, and model-check can show
the raw reply and why it was refused.
"""

from __future__ import annotations

import http.server
import json
import threading

import pytest
from jobbot import cli, generate
from test_model_check import _clean_draft, _Model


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


def _raw_newlines(draft_json: str) -> str:
    """The same object with real line breaks inside the strings, which strict JSON refuses."""
    data = json.loads(draft_json)
    return (
        '{\n  "resume_markdown": "' + data["resume_markdown"].replace('"', '\\"') + '",\n'
        '  "cover_letter_markdown": "' + data["cover_letter_markdown"].replace('"', '\\"') + '"\n}'
    )


def test_raw_newlines_really_are_refused_by_strict_json():
    with pytest.raises(json.JSONDecodeError):
        json.loads(_raw_newlines(_clean_draft()))


@pytest.mark.parametrize(
    "shape",
    [
        lambda draft: "Here is the tailored resume and cover letter:\n\n" + draft,
        lambda draft: "Sure! Here you go.\n\n```json\n" + draft + "\n```\n\nLet me know if you need changes.",
        lambda draft: "```\n" + draft + "\n```",
        lambda draft: draft + "\n\nI kept every fact from the draft.",
        _raw_newlines,
        lambda draft: "Here it is:\n" + _raw_newlines(draft),
    ],
    ids=["prose-before", "prose-around-fence", "plain-fence", "prose-after", "raw-newlines", "prose-and-raw-newlines"],
)
@pytest.mark.parametrize("api", ["openai", "ollama"])
def test_wrapped_replies_are_read(monkeypatch, capsys, api, shape):
    server = _Model(api, shape(_clean_draft()))
    monkeypatch.setenv("JOBBOT_MODEL_API", api)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code = cli.main(["model-check"])
    finally:
        server.close()
    out = capsys.readouterr().out
    assert code == 0, out
    assert "passed the honesty check" in out


def test_json_object_helper():
    assert generate._json_object('x {"a": 1} y') == {"a": 1}
    assert generate._json_object("[1, 2]") is None
    assert generate._json_object("no json here") is None
    assert generate._json_object('{"a": "line one\nline two"}') == {"a": "line one\nline two"}


def test_show_reply_prints_the_reply_and_the_reason(monkeypatch, capsys):
    server = _Model("openai", "I cannot help with that.")
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code = cli.main(["model-check", "--show-reply"])
    finally:
        server.close()
    out = capsys.readouterr().out
    assert code == 1
    assert "----- reply start -----\nI cannot help with that.\n----- reply end -----" in out
    assert "Why: the reply has no JSON object in it." in out


def test_without_show_reply_the_reason_and_a_hint_are_printed(monkeypatch, capsys):
    server = _Model("openai", json.dumps({"resume": "x", "letter": "y"}))
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code = cli.main(["model-check"])
    finally:
        server.close()
    out = capsys.readouterr().out
    assert code == 1
    assert "reply start" not in out
    assert "its keys: letter, resume" in out
    assert "model-check --show-reply" in out


class _ErrorServer:
    """Lists a model, then answers the chat request with HTTP 400, as a server does for a bad request."""

    def __init__(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, payload, status):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._send({"data": [{"id": "local-8b"}]}, 200)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self._send({"error": "context length exceeded"}, 400)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_http_error_is_named(monkeypatch, capsys):
    server = _ErrorServer()
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        code = cli.main(["model-check", "--show-reply"])
    finally:
        server.close()
    out = capsys.readouterr().out
    assert code == 1
    assert "Why: the server answered HTTP 400" in out
    assert "context length exceeded" in out
    assert "Reply from the model: none was received." in out


def test_packets_keep_no_reply(monkeypatch):
    """The server path passes no notes, so a real profile's reply is never kept."""
    seen = {}
    real = generate._model_reply

    def spy(prompt, json_mode=True, notes=None, keys=()):
        seen["notes"] = notes
        return real(prompt, json_mode, notes, keys)

    server = _Model("openai", _clean_draft())
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    monkeypatch.setattr(generate, "_model_reply", spy)
    from jobbot import schema
    from jobbot.paths import FIXTURES

    profile = schema.example_profile()
    jobs = json.loads((FIXTURES / "sample-jobs.json").read_text(encoding="utf-8"))
    job = next(item for item in jobs if item.get("title") == "CNC Machinist")
    try:
        packet = generate.build_packet(profile, job, use_ollama=True)
    finally:
        server.close()
    assert packet["generator"] == "ollama"
    assert seen["notes"] is None
