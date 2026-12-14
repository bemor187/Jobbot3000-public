"""ATS keyword check (issue 141): reported, never blocking, never suggests unbacked terms."""

from __future__ import annotations

import json

from jobbot import ats, cli, generate
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)


def test_terms_are_posting_words_the_profile_backs(profile, jobs):
    terms = ats.posting_terms(profile, _job(jobs, "CNC Machinist"))
    assert {"CNC", "lathes", "calipers", "welding", "fabrication"} <= set(terms)
    # The posting's own words, never the profile's gaps.
    assert not set(terms) & {"PLC", "Fanuc", "GD&T", "forklift"}


def test_nothing_backed_means_no_terms_and_no_section(profile, jobs):
    job = _job(jobs, "Registered Nurse")
    assert ats.posting_terms(profile, job) == []
    assert ats.notes_section({"terms": [], "used": [], "missing": []}) == ""


def test_coverage_counts_plurals_and_lists_what_is_missing(profile, jobs):
    job = _job(jobs, "CNC Machinist")
    result = ats.coverage(profile, job, "Ran a CNC lathe and a mill. Checked parts with a caliper.", "")
    assert {"CNC", "lathes", "mills", "calipers"} <= set(result["used"])
    assert "welding" in result["missing"] and "fabrication" in result["missing"]
    assert len(result["used"]) + len(result["missing"]) == len(result["terms"])


def test_packet_notes_carry_the_ats_section(profile, jobs):
    packet = generate.build_packet(profile, _job(jobs, "CNC Machinist"), use_ollama=False)
    notes = packet["documents"]["notes_markdown"]
    assert "## ATS keywords" in notes
    assert "The posting names 7 terms your profile backs. The resume and letter use 7 of them." in notes


def test_ats_does_not_block_a_draft_that_drops_terms(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    plain = documents["resume_markdown"].replace("Calipers, micrometers, and bore gauges", "Measuring tools")
    monkeypatch.setattr(generate, "_gated_draft", lambda *a, **k: ((plain, documents["cover_letter_markdown"], "fake"), False))
    monkeypatch.setattr(generate, "ollama_url", lambda: "http://127.0.0.1:9")
    packet = generate.build_packet(profile, job, use_ollama=True)
    assert packet["generator"] == "ollama"
    assert "- calipers" in packet["documents"]["notes_markdown"]


def test_model_check_line_compares_draft_and_template(profile, jobs):
    job = _job(jobs, "CNC Machinist")
    template = generate.build_packet(profile, job, use_ollama=False)["documents"]
    line = cli.ats_line(profile, job, ("Ran a CNC lathe.", ""), template)
    assert line.startswith("ATS keywords: the draft uses 2 of 7 posting terms the profile backs (template: 7).")
    assert "Not used:" in line and "welding" in line


def test_skipped_job_has_no_ats_section(profile, jobs):
    for job in jobs:
        packet = generate.build_packet(profile, job, use_ollama=False)
        if packet["decision"]["status"] == "skipped":
            assert "ATS keywords" not in json.dumps(packet["documents"])
