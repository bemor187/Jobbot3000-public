"""Sensitive answers only with the person's consent (issue 172)."""

from __future__ import annotations

import copy
import json

from jobbot import generate, honesty, schema
from jobbot.paths import CONTRACTS, WEB
from test_engine import _job, jobs  # noqa: F401  (pytest fixture)


def _profiles():
    base = schema.example_profile()
    shared = copy.deepcopy(base)
    shared["work_authorization"]["share_sensitive"] = True
    shared["form_answers"]["veteran"] = "No"
    base["form_answers"]["veteran"] = "No"
    return base, shared


def test_the_sample_does_not_share_and_has_no_sms_field():
    auth = schema.example_profile()["work_authorization"]
    assert auth["share_sensitive"] is False
    assert "sms_consent" not in auth
    described = json.loads((CONTRACTS / "master-profile.schema.json").read_text(encoding="utf-8"))
    fields = described["properties"]["work_authorization"]["properties"]
    assert "never sold" in fields["share_sensitive"]["description"].lower()
    assert "unused" in fields["sms_consent"]["description"].lower()


def test_without_consent_documents_leave_sensitive_answers_out(jobs):
    hidden, shared = _profiles()
    job = _job(jobs, "CNC Machinist")
    packet = generate.build_packet(hidden, job, use_ollama=False)
    docs = packet["documents"]
    assert "citizen" not in docs["resume_markdown"].lower()
    assert "citizen" not in docs["cover_letter_markdown"].lower()
    notes = docs["notes_markdown"]
    assert "- eeo:" not in notes and "- sponsorship:" not in notes and "- veteran:" not in notes
    assert "have not chosen to share them" in notes
    assert "- desired_pay:" in notes

    with_consent = generate.build_packet(shared, job, use_ollama=False)["documents"]
    assert "US citizen" in with_consent["resume_markdown"]
    assert "- eeo:" in with_consent["notes_markdown"]


def test_honesty_check_refuses_sensitive_claims_without_consent():
    hidden, shared = _profiles()
    text = "I am a US citizen and a veteran, authorized to work in the United States."
    found = honesty._check_sensitive(text, hidden)
    assert len(found) == 3 and all("not agreed to share" in item for item in found)
    assert honesty._check_sensitive(text, shared) == []


def test_profile_screen_has_the_optional_consent():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    box = page[page.index('id="share-sensitive"') :]
    box = box[: box.index("</label>")]
    assert 'type="checkbox">' in box and "checked" not in box.split(">")[0]
    assert "Optional" in box and "never sold" in box
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'share_sensitive: $("share-sensitive").checked' in script
    assert "delete profile.work_authorization.sms_consent" in script
