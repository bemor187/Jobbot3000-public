"""Draft terms and privacy policy: served to everyone, linked from the footer, no prices (issue 160)."""

from __future__ import annotations

import re

import pytest

from jobbot.paths import ROOT, WEB
from test_engine import client  # noqa: F401  (pytest fixture)


@pytest.mark.parametrize("name", ["terms", "privacy"])
def test_drafts_are_served_and_marked(client, name, monkeypatch):
    monkeypatch.setenv("JOBBOT_ACCOUNTS", "1")  # readable while signed out
    response = client.get(f"/api/v1/legal/{name}")
    assert response.status_code == 200
    assert "NOT YET REVIEWED BY A LAWYER" in response.text


def test_unknown_legal_name_is_404(client):
    assert client.get("/api/v1/legal/secrets").status_code == 404


def test_no_prices_in_the_drafts():
    for path in (ROOT / "docs" / "legal").glob("*.md"):
        assert not re.search(r"\$\s?\[?\d", path.read_text(encoding="utf-8")), path.name


def test_footer_links_both_drafts():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'href="/legal.html?doc=terms"' in page and 'href="/legal.html?doc=privacy"' in page
    assert "textContent = text" in (WEB / "legal.js").read_text(encoding="utf-8")


def test_templates_carry_the_compliance_fixes():
    terms = (ROOT / "docs" / "legal" / "TERMS_DRAFT.md").read_text(encoding="utf-8")
    privacy = (ROOT / "docs" / "legal" / "PRIVACY_POLICY_DRAFT.md").read_text(encoding="utf-8")
    for text in (terms, privacy):
        assert "United States" in text and "18 or older" in text
        assert "16/18" not in text
        assert "never sold" in text
    assert "cancel online at any time" in terms and "Manage or cancel plan" in terms
    assert "We do not sign in to job boards" not in terms
    assert "signs in to employer sites by hand" in terms
    assert "Lawyer review needed before \"We apply\" opens" in terms
    assert "State of Florida" in terms and "[Lawyer: confirm governing law" in terms
