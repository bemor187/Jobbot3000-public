"""Long postings are trimmed to their core for the model prompt (issue 139)."""

from __future__ import annotations

import json

from jobbot import generate
from jobbot.paths import FIXTURES
from test_engine import jobs, profile  # noqa: F401  (pytest fixtures)
from test_model_api import _OpenAIServer


def _long_job() -> dict:
    return json.loads((FIXTURES / "long-posting.json").read_text(encoding="utf-8"))


def test_short_posting_is_unchanged(jobs):
    for job in jobs:
        assert generate.core_posting(job["description"]) == job["description"].strip()


def test_long_posting_keeps_the_role_and_drops_the_boilerplate():
    description = _long_job()["description"]
    core = generate.core_posting(description)
    assert len(core) <= generate.POSTING_TRIM_CHARS < len(description)
    for kept in (
        "Program and operate CNC mills and lathes",
        "check parts with calipers, micrometers and bore gauges",
        "MIG and TIG welding experience preferred",
        "$76,000 per year",
    ):
        assert kept in core
    for dropped in ("401(k)", "equal opportunity employer", "family-owned", "daily safety huddles", "people-first"):
        assert dropped.lower() not in core.lower()


def test_trim_is_cut_at_a_line_boundary():
    description = "Requirements\n" + "\n".join(f"- Requirement number {index} for the role." for index in range(200))
    core = generate.core_posting(description, limit=300)
    assert len(core) <= 300
    assert all(line == "Requirements" or line.endswith("for the role.") for line in core.splitlines())


def test_unknown_sections_are_kept():
    description = "Overview\n" + "We need someone to run lathes. " * 20 + "\nBenefits\n- Dental\n" + "x" * 1500
    core = generate.core_posting(description)
    assert "run lathes" in core and "Dental" not in core


def test_prompt_gets_the_core_and_the_check_reads_the_whole_posting(monkeypatch, profile):
    job = _long_job()
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    draft = {"resume_markdown": documents["resume_markdown"], "cover_letter_markdown": documents["cover_letter_markdown"]}
    server = _OpenAIServer(json.dumps(draft))
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", server.url)
    try:
        packet = generate.build_packet(profile, job, use_ollama=True)
    finally:
        server.close()
    prompt = server.requests[0]["messages"][0]["content"]
    assert "Program and operate CNC mills and lathes" in prompt
    assert "401(k)" not in prompt and "equal opportunity" not in prompt.lower()
    assert packet["generator"] == "ollama"
