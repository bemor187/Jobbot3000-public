"""Contract, honesty, matching, generation, storage, and the HTTP handoff."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from fpdf import FPDF
from jsonschema import Draft202012Validator

from jobbot import billing, generate, honesty, match, parse, schema, store
from jobbot.paths import CONTRACTS


@pytest.fixture()
def profile():
    return schema.example_profile()


@pytest.fixture()
def jobs():
    raw = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "sample-jobs.json").read_text(encoding="utf-8"))
    cleaned = []
    for item in raw:
        item = dict(item)
        item.pop("id", None)
        cleaned.append(item)
    return cleaned


def _job(jobs, title):
    return next(job for job in jobs if job["title"] == title)


def test_contract_files_and_example_profile():
    schema.check_contract_files()
    profile = schema.example_profile()
    assert profile["schema_version"] == "1.0.0"
    packet_schema = json.loads((CONTRACTS / "generate-response.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(packet_schema)


def test_weights_sum_to_one():
    assert round(sum(match.WEIGHTS.values()), 5) == 1


def test_honesty_negation_and_blocks():
    profile = {
        "experience": [{"employer": "Lakeshore Testing Labs", "start": "2025-01", "end": "present"}],
        "honesty": {"never_claim": ["FAA Part 107", "bachelor's degree"], "not_held": [], "needs_confirmation": []},
    }
    assert honesty.check_documents("I do not have an FAA Part 107 license.", "", "", profile) == []
    blocked = honesty.check_documents("I hold a bachelor's degree.", "", "", profile)
    assert blocked
    assert honesty.check_documents("SSN 123-45-6789 on the form.", "", "", profile)
    wrong = honesty.check_documents("Lakeshore Testing Labs started in 2019.", "", "", profile)
    assert any("2019" in item for item in wrong)


def test_template_packet_stays_truthful(profile, jobs):
    job = _job(jobs, "LiDAR Technician I")
    packet = generate.build_packet(profile, job, use_ollama=False)
    docs = packet["documents"]
    text = docs["resume_markdown"] + docs["cover_letter_markdown"]
    assert packet["honesty"]["passed"] is True
    assert packet["generator"] == "template"
    assert "Lakeshore Testing Labs" in text or "Maple Street Grocers" in text
    assert "LiDAR" in text  # the posting title is echoed
    assert "I am writing to express my interest" not in text
    assert "2023" not in docs["resume_markdown"]
    assert "Dates not listed" in docs["resume_markdown"]
    Draft202012Validator(json.loads((CONTRACTS / "generate-response.schema.json").read_text(encoding="utf-8"))).validate(
        packet
    )


def test_match_statuses(profile, jobs):
    cnc = match.decide(profile, _job(jobs, "CNC Machinist"))
    assert cnc["status"] == "to_apply"
    assert cnc["score"] >= 7
    lidar = match.decide(profile, _job(jobs, "LiDAR Technician I"))
    assert lidar["status"] in {"to_apply", "manual_review"}
    low = match.decide(profile, _job(jobs, "AI Trainer"))
    assert low["status"] == "manual_review"
    assert "floor" in low["reason"]
    assert match.decide(profile, _job(jobs, "Registered Nurse"))["status"] == "skipped"
    clearance = match.decide(profile, _job(jobs, "Field Service Technician"))
    assert clearance["status"] == "skipped"
    assert "clearance" in clearance["reason"]


def test_paid_model_host_is_refused(monkeypatch):
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("JOBBOT_ALLOW_REMOTE_OLLAMA", "1")
    assert generate.ollama_url() is None


def test_parse_docx_and_pdf(tmp_path):
    docx_path = tmp_path / "resume.docx"
    document = Document()
    document.add_paragraph("Ada Candidate")
    document.add_paragraph("ada@example.com")
    document.add_paragraph("- Ran a CNC mill and read drawings")
    document.save(docx_path)
    text = parse.extract_text(docx_path.read_bytes(), docx_path.name)
    draft = parse.draft_profile(text)
    schema.validate_profile(draft)
    assert draft["identity"]["email"] == "ada@example.com"
    assert any("CNC" in line for line in parse.suggestion_lines(text))

    pdf_path = tmp_path / "resume.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Ada Candidate ada@example.com")
    pdf.output(str(pdf_path))
    extracted = parse.extract_text(pdf_path.read_bytes(), pdf_path.name)
    assert "Ada" in extracted
    assert "ada@example.com" in parse.draft_profile(extracted)["identity"]["email"]


def test_store_encrypts_and_refund_rule(tmp_path, monkeypatch, profile, jobs):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    profile_id = store.save_profile(profile, "premium")
    raw = (tmp_path / "jobbot.sqlite").read_bytes()
    assert b"Lakeshore Testing Labs" not in raw
    loaded = store.get_profile(profile_id)
    assert loaded["profile"]["identity"]["full_name"] == "Jordan Rivera"
    # Must be the current month: save_profile records the premium plan from the month it was saved, and the refund rule checks the plan held that month.
    period = store.current_period()
    assert billing.refund_evaluation(profile_id, period)["refund_due"] is True
    store.record_match(profile_id, period, jobs[0], {"status": "to_apply", "score": 8})
    held = billing.refund_evaluation(profile_id, period)
    assert held["refund_due"] is False
    assert held["matches_found"] == 1
    store.create_application(profile_id, period, jobs[0], {"score": 8, "reason": "test"}, "doc")
    assert store.confirm_application(
        store.list_applications(profile_id)[0]["id"], "Saw the thank-you page", "outbox/x.md"
    )
    submitted = billing.refund_evaluation(profile_id, period)
    assert submitted["applications_submitted"] == 1
    assert submitted["refund_due"] is False
    assert store.delete_profile(profile_id) is True
    assert store.get_profile(profile_id) is None


SMTP_ENV = (
    "JOBBOT_SMTP_HOST",
    "JOBBOT_SMTP_PORT",
    "JOBBOT_SMTP_USER",
    "JOBBOT_SMTP_PASSWORD",
    "JOBBOT_SMTP_FROM",
    "JOBBOT_SMTP_SECURITY",
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("JOBBOT_RATE_FREE", "2")
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    for name in SMTP_ENV:
        monkeypatch.delenv(name, raising=False)
    return TestClient(schema and __import__("jobbot.api", fromlist=["app"]).app)


def test_api_self_serve_flow(client, profile, jobs):
    created = client.post("/api/v1/profiles", json={"profile": profile, "tier": "free"})
    assert created.status_code == 200, created.text
    profile_id = created.json()["id"]
    asked = client.post("/api/v1/ask", json={"profile_id": profile_id, "question": "What lab safety skills are on the profile?"})
    assert asked.status_code == 200
    assert "will not guess" not in asked.json()["answer"].lower() or "labeling" in asked.json()["answer"].lower()
    assert "labeling" in asked.json()["answer"].lower()
    generated = client.post(
        "/api/v1/generate",
        json={
            "profile_id": profile_id,
            "job": _job(jobs, "CNC Machinist"),
            "options": {"use_ollama": False},
        },
    )
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert body["decision"]["status"] == "to_apply"
    assert "resume_markdown" in body["documents"]
    assert body["documents"]["resume_markdown"]
    document_id = body["id"]
    pdf = client.get(f"/api/v1/documents/{document_id}/resume.pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    again = client.post(
        "/api/v1/generate",
        json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}},
    )
    assert again.json()["cached"] is True
    usage = client.get(f"/api/v1/usage/{profile_id}")
    assert usage.json()["used"] == 1
    third = client.post(
        "/api/v1/generate",
        json={"profile_id": profile_id, "job": _job(jobs, "AI Prompt Engineer"), "options": {"use_ollama": False}},
    )
    assert third.status_code == 200
    blocked = client.post(
        "/api/v1/generate",
        json={"profile_id": profile_id, "job": _job(jobs, "LiDAR Technician I"), "options": {"use_ollama": False}},
    )
    assert blocked.status_code == 429


def test_api_manual_confirm_and_skip(client, profile, jobs):
    created = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()
    profile_id = created["id"]
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    assert queued.status_code == 200, queued.text
    application_id = queued.json()["application"]["id"]
    assert queued.json()["application"]["status"] == "package_ready"
    confirmed = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "Confirmation page showed the application id."})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["application"]["status"] == "applied"
    skipped = client.post(
        "/api/v1/applications",
        json={"profile_id": profile_id, "job": _job(jobs, "Field Service Technician")},
    )
    assert skipped.status_code == 422
    period = store.current_period()
    refund = client.get(f"/api/v1/billing/{profile_id}/{period}")
    assert refund.json()["refund_due"] is False
