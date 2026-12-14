"""Open a profile on another device with its access code (issue #117)."""

from __future__ import annotations

import re

from test_engine import client, profile  # noqa: F401  (pytest fixtures)


def test_page_has_the_code_and_the_way_back_in(client):
    page = client.get("/").text
    for element in ('id="have-code"', 'id="code-input"', 'id="load-code"', 'id="access"', 'id="access-code"', 'id="copy-code"'):
        assert element in page
    assert "keep it private" in page


def test_script_shows_the_code_as_text_and_loads_by_code(client):
    script = client.get("/app.js").text
    assert '$("access-code").textContent = state.profileId' in script
    assert "encodeURIComponent(code)" in script
    assert "send us your access code" in script


def test_code_opens_the_same_profile(client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    assert re.fullmatch(r"[0-9a-fA-F-]{36}", profile_id)
    opened = client.get(f"/api/v1/profiles/{profile_id}")
    assert opened.status_code == 200
    assert opened.json()["id"] == profile_id
    assert client.get("/api/v1/profiles/00000000-0000-0000-0000-000000000000").status_code == 404
