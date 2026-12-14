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
