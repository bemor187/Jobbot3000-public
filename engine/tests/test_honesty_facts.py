"""Facts in the resume and letter must come from the profile (issues 124-128).

Each case plants one change a small model has made, or could make, into a clean template
packet and expects check_documents to refuse it.
"""

from __future__ import annotations

import pytest
from jobbot import generate, honesty
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)


@pytest.fixture
def clean(profile, jobs):
    job = _job(jobs, "CNC Machinist")
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    return documents, job


def _violations(profile, job, documents, resume=None, letter=None):
    return honesty.check_documents(
        documents["resume_markdown"] if resume is None else resume,
        documents["cover_letter_markdown"] if letter is None else letter,
        documents["notes_markdown"],
        profile,
        job,
    )


def test_every_template_packet_passes(profile, jobs):
    for job in jobs:
        documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
        if not documents["resume_markdown"]:
            continue
        assert honesty.check_facts(
            documents["resume_markdown"], documents["cover_letter_markdown"], profile, job
        ) == [], job["title"]


RESUME_CHANGES = [
    # issue 124: contact details
    ("{{PHONE}}", "(555) 123-4567", "phone number not on the profile"),
    ("{{PHONE}}", "772-555-0199", "phone number not on the profile"),
    ("{{EMAIL}}", "jordan.rivera@gmail.com", "email not on the profile"),
    ("linkedin.com/in/jordan-rivera-example", "linkedin.com/in/someoneelse", "web address not on the profile"),
    # issue 125: titles
    ("Laboratory Technician, ", "Director of Laboratory Services, ", "title not on the profile"),
    ("Library Aide, Juniper Community Library", "Head Librarian, Juniper Community Library", "title not on the profile"),
    # issue 126: dates
    ("September 2018", "March 2017", "date not on the profile"),
    ("July 2022", "December 2019", "date not on the profile"),
    # issue 127: numbers
    ("more than 45 students", "more than 450 students", "number not on the profile"),
    # issue 128: degrees and certifications
    ("College Coursework, Laboratory", "Bachelor of Science, Laboratory", "credential not on the profile"),
    ("### Education", "### Licenses\n\n- AWS Certified Welder\n\n### Education", "credential not on the profile"),
    (" (no degree)", "", "without saying no degree was awarded"),
]


@pytest.mark.parametrize(("old", "new", "expected"), RESUME_CHANGES)
def test_changed_resume_fact_is_refused(profile, clean, old, new, expected):
    documents, job = clean
    resume = documents["resume_markdown"]
    assert old in resume, f"the template no longer contains {old!r}; update this case"
    violations = _violations(profile, job, documents, resume=resume.replace(old, new))
    assert any(expected in item for item in violations), violations


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("At Lakeshore Testing Labs I cut turnaround by 37% across 19 benches.", "number not on the profile"),
        ("I managed a $2.5M shop budget.", "number not on the profile"),
        ("I hold a bachelor's degree in mechanical engineering.", "banned claim"),
        ("I am a certified phlebotomy technician.", "credential not on the profile"),
        ("Reach me at jordan@example.com or 555-123-4567.", "email not on the profile"),
        ("I have worked here since June 2019.", "date not on the profile"),
    ],
)
def test_invented_fact_in_the_letter_is_refused(profile, clean, sentence, expected):
    documents, job = clean
    letter = documents["cover_letter_markdown"] + "\n\n" + sentence
    violations = _violations(profile, job, documents, letter=letter)
    assert any(expected in item for item in violations), violations


def test_placeholders_and_profile_facts_pass(profile, clean):
    documents, job = clean
    resume = documents["resume_markdown"].replace("{{PHONE}}", "[PHONE]").replace("{{EMAIL}}", "[EMAIL]")
    letter = (
        documents["cover_letter_markdown"]
        + "\n\nI scheduled tutoring sessions for more than 45 students each term and cut average sample turnaround by 12%."
        + " I have a valid driver's license. The posting lists $54,000 per year."
    )
    assert honesty.check_facts(resume, letter, profile, job) == []


def test_real_contact_details_on_the_profile_pass(profile, clean):
    documents, job = clean
    profile["identity"]["phone"] = "(772) 555-0142"
    profile["identity"]["email"] = "jordan@example.com"
    resume = documents["resume_markdown"].replace("{{PHONE}}", "772.555.0142").replace("{{EMAIL}}", "Jordan@Example.com")
    assert honesty.check_facts(resume, documents["cover_letter_markdown"], profile, job) == []


def test_live_reply_with_invented_contact_falls_back_to_template(monkeypatch, profile, jobs):
    """The reply shape llama-3.1-8b gave on the M3 in PR #123: contact details made up."""
    job = _job(jobs, "CNC Machinist")
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    invented = documents["resume_markdown"].replace("{{PHONE}}", "(555) 123-4567").replace(
        "{{EMAIL}}", "jordan.rivera@gmail.com"
    )
    monkeypatch.setattr(
        generate,
        "_gated_draft",
        lambda *args, **kwargs: ((invented, documents["cover_letter_markdown"], "fake"), False),
    )
    monkeypatch.setattr(generate, "ollama_url", lambda: "http://127.0.0.1:9")
    packet = generate.build_packet(profile, job, use_ollama=True)
    assert packet["generator"] == "template"
    assert packet["ollama_rejected"] is True
    assert "(555) 123-4567" not in packet["documents"]["resume_markdown"]


def test_refused_draft_reasons_are_in_the_notes(monkeypatch, profile, jobs):
    job = _job(jobs, "CNC Machinist")
    documents = generate.build_packet(profile, job, use_ollama=False)["documents"]
    invented = documents["resume_markdown"].replace("more than 45 students", "more than 450 students")
    monkeypatch.setattr(
        generate,
        "_gated_draft",
        lambda *args, **kwargs: ((invented, documents["cover_letter_markdown"], "fake"), False),
    )
    monkeypatch.setattr(generate, "ollama_url", lambda: "http://127.0.0.1:9")
    packet = generate.build_packet(profile, job, use_ollama=True)
    notes = packet["documents"]["notes_markdown"]
    assert packet["generator"] == "template" and packet["ollama_rejected"] is True
    assert "## Model draft refused" in notes
    assert "number not on the profile: 450" in notes
    assert "300 technical" not in packet["documents"]["resume_markdown"]


def test_used_or_absent_model_adds_no_refusal_note(profile, jobs):
    job = _job(jobs, "CNC Machinist")
    packet = generate.build_packet(profile, job, use_ollama=False)
    assert "Model draft refused" not in packet["documents"]["notes_markdown"]

def test_template_letter_says_nothing_twice(profile, jobs):
    """Issue 129: the first proof sentence was repeated in the next paragraph."""
    import re

    for job in jobs:
        letter = generate.build_packet(profile, job, use_ollama=False)["documents"]["cover_letter_markdown"]
        sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+|\n+", letter) if len(item.strip()) > 20]
        repeated = {item for item in sentences if sentences.count(item) > 1}
        assert not repeated, (job["title"], repeated)
