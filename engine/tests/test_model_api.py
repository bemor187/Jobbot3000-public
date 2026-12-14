"""The OpenAI-style local server option (llama.cpp, LM Studio, vLLM, and Ollama's /v1).

A fake server on 127.0.0.1 stands in for the model, so no real model is needed.
"""

from __future__ import annotations

import http.server
import json
import threading

import pytest
from jobbot import cli, generate
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)


class _OpenAIServer:
    def __init__(self, content, models=("local-7b",), refuse_schema=False):
        outer = self
        self.refuse_schema = refuse_schema
        self.requests = []
        self.paths = []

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

            def do_GET(self):
                outer.paths.append(self.path)
                if self.path == "/v1/models":
                    self._send({"object": "list", "data": [{"id": name, "object": "model"} for name in outer.models]})
                else:
                    self._send({"error": "not found"}, 404)

            def do_POST(self):
                outer.paths.append(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                outer.requests.append(json.loads(self.rfile.read(length) or b"{}"))
                if self.path != "/v1/chat/completions":
                    self._send({"error": "not found"}, 404)
                    return
                if outer.refuse_schema and "response_format" in outer.requests[-1]:
                    self._send({"error": "response_format is not supported"}, 400)
                    return
                self._send({"choices": [{"index": 0, "message": {"role": "assistant", "content": outer.content}}]})

        self.content = content
        self.models = list(models)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _clean(profile, job):
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    return {
        "resume_markdown": documents["resume_markdown"].replace("### Professional summary", "### Summary", 1),
        "cover_letter_markdown": documents["cover_letter_markdown"],
    }


def _run(monkeypatch, profile, job, content, url_suffix="", model=None, models=("local-7b",)):
    server = _OpenAIServer(content, models)
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url + url_suffix)
    if model:
        monkeypatch.setenv("JOBBOT_OLLAMA_MODEL", model)
    else:
        monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    try:
        return generate.build_packet(profile, job, use_ollama=True), server
    finally:
        server.close()


def test_openai_style_server_is_used(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    packet, server = _run(monkeypatch, profile, job, json.dumps(_clean(profile, job)))
    assert packet["generator"] == "ollama"
    assert packet["model"] == "local-7b"
    assert "### Summary" in packet["documents"]["resume_markdown"]
    assert "/v1/chat/completions" in server.paths
    sent = server.requests[0]
    assert sent["model"] == "local-7b"
    assert sent["stream"] is False
    assert sent["messages"][0]["role"] == "user"
    assert "VERIFIED CONTENT ONLY" in sent["messages"][0]["content"]


def test_url_ending_in_v1_works_and_model_setting_wins(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    packet, server = _run(monkeypatch, profile, job, json.dumps(_clean(profile, job)), url_suffix="/v1/", model="picked")
    assert packet["generator"] == "ollama"
    assert packet["model"] == "picked"
    assert server.requests[0]["model"] == "picked"
    assert all(not path.startswith("/v1/v1") for path in server.paths)


def test_reply_inside_a_json_code_block_is_read(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    fenced = "```json\n" + json.dumps(_clean(profile, job)) + "\n```"
    packet, _ = _run(monkeypatch, profile, job, fenced)
    assert packet["generator"] == "ollama"


def test_invented_employer_is_still_rejected(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    draft = _clean(profile, job)
    draft["resume_markdown"] = draft["resume_markdown"].replace(
        "### Skills", "#### Senior Machinist, Acme Robotics\n\n- Ran a 40-person shop.\n\n### Skills", 1
    )
    packet, _ = _run(monkeypatch, profile, job, json.dumps(draft))
    assert packet["generator"] == "template"
    assert packet["ollama_rejected"] is True
    assert "Acme Robotics" not in packet["documents"]["resume_markdown"]


@pytest.mark.parametrize("content", ["no json here", "[]", json.dumps({"resume_markdown": "x"})])
def test_odd_openai_reply_falls_back(monkeypatch, profile, jobs, content):
    job = _job(jobs, "CNC Machinist")
    packet, _ = _run(monkeypatch, profile, job, content)
    assert packet["generator"] == "template"


def test_empty_model_list_falls_back_without_asking(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    packet, server = _run(monkeypatch, profile, job, json.dumps(_clean(profile, job)), models=())
    assert packet["generator"] == "template"
    assert server.requests == []


def test_model_api_values(monkeypatch):
    monkeypatch.delenv("JOBBOT_MODEL_API", raising=False)
    assert generate.model_api() == "ollama"
    monkeypatch.setenv("JOBBOT_MODEL_API", " OpenAI ")
    assert generate.model_api() == "openai"
    monkeypatch.setenv("JOBBOT_MODEL_API", "gpt")
    assert generate.model_api() is None
    assert generate.ollama_url() is None


def test_default_urls(monkeypatch):
    monkeypatch.delenv("JOBBOT_OLLAMA_URL", raising=False)
    monkeypatch.delenv("JOBBOT_MODEL_API", raising=False)
    assert generate.ollama_url() == "http://127.0.0.1:11434"
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    assert generate.ollama_url() == "http://127.0.0.1:8080"


def test_paid_hosts_and_remote_hosts_stay_refused(monkeypatch):
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.delenv("JOBBOT_ALLOW_REMOTE_OLLAMA", raising=False)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", "https://api.openai.com/v1")
    assert generate.ollama_url() is None
    monkeypatch.setenv("JOBBOT_ALLOW_REMOTE_OLLAMA", "1")
    assert generate.ollama_url() is None
    monkeypatch.delenv("JOBBOT_ALLOW_REMOTE_OLLAMA", raising=False)
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", "http://192.168.1.50:8080")
    assert generate.ollama_url() is None


def test_bad_model_api_is_a_setting_error(monkeypatch):
    monkeypatch.setenv("JOBBOT_MODEL_API", "gpt")
    assert any("JOBBOT_MODEL_API" in line for line in cli.setting_problems())
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    assert not any("JOBBOT_MODEL_API" in line for line in cli.setting_problems())


def test_draft_request_asks_for_a_json_schema(monkeypatch, profile, jobs):
    """Without a schema, llama-3.1-8b in LM Studio writes the draft twice (prose, then JSON)."""
    job = _job(jobs, "CNC Machinist")
    _packet, server = _run(monkeypatch, profile, job, json.dumps(_clean(profile, job)))
    response_format = server.requests[0]["response_format"]
    assert response_format["type"] == "json_schema"
    schema = response_format["json_schema"]["schema"]
    assert schema["required"] == ["resume_markdown", "cover_letter_markdown"]
    assert set(schema["properties"]) == {"resume_markdown", "cover_letter_markdown"}


def test_server_that_refuses_the_schema_is_asked_again_without_it(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    server = _OpenAIServer(json.dumps(_clean(profile, job)), refuse_schema=True)
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    monkeypatch.delenv("JOBBOT_OLLAMA_MODEL", raising=False)
    try:
        packet = generate.build_packet(profile, job, use_ollama=True)
    finally:
        server.close()
    assert packet["generator"] == "ollama"
    assert len(server.requests) == 2
    assert "response_format" in server.requests[0]
    assert "response_format" not in server.requests[1]


def test_model_never_sees_or_writes_the_contact_lines(monkeypatch, profile, jobs):
    """Issue 124: small models fill {{PHONE}} and {{EMAIL}} with made-up ones."""
    job = _job(jobs, "CNC Machinist")
    draft = _clean(profile, job)
    invented = "Jordan Rivera\nMadison, WI | (555) 123-4567 | jordan.rivera@gmail.com\n\n"
    draft["resume_markdown"] = invented + draft["resume_markdown"].split("\n## ", 1)[1].join(["## ", ""])
    draft["cover_letter_markdown"] = "Dear Hiring Team,\n\nI build parts.\n\nSincerely,\nJordan Rivera\n(555) 123-4567"
    packet, server = _run(monkeypatch, profile, job, json.dumps(draft))
    prompt = server.requests[0]["messages"][0]["content"]
    assert "{{PHONE}}" not in prompt and "{{EMAIL}}" not in prompt
    assert "linkedin.com" not in prompt
    resume = packet["documents"]["resume_markdown"]
    letter = packet["documents"]["cover_letter_markdown"]
    assert packet["generator"] == "ollama", packet["honesty"]
    assert "555" not in resume and "gmail" not in resume and "555" not in letter
    assert resume.startswith("# Jordan Rivera\n\nMadison, WI | {{PHONE}} | {{EMAIL}}")
    assert letter.rstrip().endswith("www.linkedin.com/in/jordan-rivera-example")
    assert "Sincerely,\nJordan Rivera\nMadison, WI | {{PHONE}} | {{EMAIL}}" in letter


EDUCATION_SECTION = (
    "### Education\n\n"
    "- College Coursework, Laboratory Science - Lakeside Community College, 2016-2018 (no degree)\n"
    "- High School Diploma - Northgate High School"
)


def test_model_never_sees_or_words_education(monkeypatch, profile, jobs):
    """Issue 144: the model wrote 'completed coursework at the Lakeside Community College' without 'no degree'."""
    job = _job(jobs, "CNC Machinist")
    draft = _clean(profile, job)
    body = draft["resume_markdown"].split("### Education", 1)[0].rstrip()
    draft["resume_markdown"] = (
        body.replace("### Skills", "### Education\n\n- Completed coursework at Lakeside Community College\n\n### Skills")
        + "\n\n- Studied at Lakeside Community College.\n"
    )
    draft["cover_letter_markdown"] = (
        "Dear Hiring Team,\n\nI prepare samples. I completed coursework in Laboratory Science at Lakeside Community"
        " College. I keep records.\n\nI hold a High School Diploma.\n\nSincerely,\nJordan Rivera"
    )
    packet, server = _run(monkeypatch, profile, job, json.dumps(draft))
    prompt = server.requests[0]["messages"][0]["content"]
    assert "Lakeside Community College" not in prompt and "Northgate" not in prompt
    resume = packet["documents"]["resume_markdown"]
    letter = packet["documents"]["cover_letter_markdown"]
    assert packet["generator"] == "ollama", packet["honesty"]
    assert resume.rstrip().endswith(EDUCATION_SECTION)
    assert resume.count("### Education") == 1 and resume.count("Lakeside Community College") == 1
    assert "Completed coursework" not in resume and "Studied at" not in resume
    assert "coursework" not in letter.lower() and "diploma" not in letter.lower()
    assert "I prepare samples. I keep records." in letter


def test_a_stated_degree_gap_stays_in_the_letter(profile):
    letter = "Dear Hiring Team,\n\nI do not hold a bachelor's degree. I build parts.\n\nSincerely,\nJordan Rivera"
    _resume, kept = generate._with_profile_education("## Role\n", letter, EDUCATION_SECTION, profile)
    assert "I do not hold a bachelor's degree. I build parts." in kept


def test_split_education_ends_at_the_next_heading():
    resume = "## Role\n\n### Education\n\n- A school\n\n### Skills\n\n- Welding\n"
    rest, section = generate._split_education(resume)
    assert section == "### Education\n\n- A school"
    assert "### Skills" in rest and "A school" not in rest
