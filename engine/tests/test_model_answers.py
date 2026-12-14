"""The ask route can let the local model phrase an answer from the profile lines (issue 81).

A fake model server on 127.0.0.1 stands in for the model, so no real model is needed.
"""

from __future__ import annotations

import http.server
import json
import threading

import pytest
from jobbot import generate
from test_engine import client, profile  # noqa: F401  (pytest fixtures)

QUESTION = "What CNC tools are on the profile?"


class _Model:
    def __init__(self, answer):
        outer = self
        self.prompts = []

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
                sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                outer.prompts.append(sent.get("prompt", ""))
                self._send({"response": outer.answer if isinstance(outer.answer, str) else json.dumps(outer.answer)})

        self.answer = answer
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def model(monkeypatch):
    servers = []

    def start(answer):
        server = _Model(answer)
        servers.append(server)
        monkeypatch.delenv("JOBBOT_MODEL_API", raising=False)
        monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
        monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
        return server

    yield start
    for server in servers:
        server.close()


def _sources(profile):
    return generate.answer_question(profile, QUESTION)["sources"]


def _faithful(profile):
    first = _sources(profile)[0]
    return "The profile lists this: " + first.split(": ", 1)[1].rstrip(".") + "."


def test_default_is_profile_only_and_does_not_call_the_model(model, profile):
    server = model({"answer": "anything"})
    result = generate.answer_question(profile, QUESTION)
    assert result["generator"] == "profile"
    assert server.prompts == []


def test_faithful_model_answer_is_used(model, profile):
    server = model({"answer": _faithful(profile)})
    result = generate.answer_question(profile, QUESTION, use_model=True, tier="premium")
    assert result["generator"] == "model", result
    assert result["model"] == "fake:latest"
    assert result["sources"] == _sources(profile)
    assert "ONLY the profile lines" in server.prompts[0]
    for line in _sources(profile):
        assert line in server.prompts[0]


@pytest.mark.parametrize(
    "answer",
    [
        "The profile shows 25 years of CNC work.",
        "They ran CNC mills at Acme Robotics.",
        "x" * 800,
    ],
)
def test_unsupported_model_answer_is_rejected(model, profile, answer):
    model({"answer": answer})
    result = generate.answer_question(profile, QUESTION, use_model=True, tier="premium")
    assert result["generator"] == "profile"
    assert result["model_rejected"] is True
    assert result["answer"].startswith("From the profile only:")


@pytest.mark.parametrize("answer", ["not json", {"answer": ""}, {"answer": 3}, ["x"]])
def test_unusable_model_reply_keeps_the_profile_answer(model, profile, answer):
    model(answer)
    result = generate.answer_question(profile, QUESTION, use_model=True, tier="premium")
    assert result["generator"] == "profile"
    assert "model_rejected" not in result


def test_no_profile_lines_means_no_model_call(model, profile):
    server = model({"answer": "Something."})
    result = generate.answer_question(profile, "What is the capital of Peru?", use_model=True, tier="premium")
    assert result["answer"] == "The profile does not say. I will not guess."
    assert server.prompts == []


def test_banned_claim_is_rejected(profile):
    terms = generate.banned_terms(profile)
    if not terms:
        pytest.skip("example profile has no banned terms")
    sources = _sources(profile)
    assert generate.check_answer(f"Yes, they have {terms[0]}.", sources, profile)


def test_ask_route_option(client, model, profile):
    model({"answer": _faithful(profile)})
    created = client.post("/api/v1/profiles", json={"profile": profile})
    profile_id = created.json()["id"]
    plain = client.post("/api/v1/ask", json={"profile_id": profile_id, "question": QUESTION})
    assert plain.status_code == 200
    assert plain.json()["generator"] == "profile"
    asked = client.post(
        "/api/v1/ask",
        json={"profile_id": profile_id, "question": QUESTION, "options": {"use_model": True}},
    )
    assert asked.status_code == 200, asked.text
    assert asked.json()["generator"] == "model"
