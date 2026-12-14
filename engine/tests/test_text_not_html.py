"""The main page renders job text as text, not HTML (issue 53)."""

from __future__ import annotations

import re

from jobbot.paths import WEB
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def test_app_js_sets_no_innerhtml_from_data():
    script = (WEB / "app.js").read_text(encoding="utf-8")
    for line in script.splitlines():
        if "innerHTML" in line:
            assert re.search(r'innerHTML\s*=\s*""\s*;', line), line


def test_html_in_a_job_title_comes_back_as_plain_text(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    job = dict(_job(jobs, "CNC Machinist"))
    job["company"] = '<img src=x onerror="alert(1)">'
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": job})
    assert queued.status_code == 200, queued.text
    rows = client.get(f"/api/v1/applications?profile_id={profile_id}").json()["applications"]
    assert rows[0]["company"] == '<img src=x onerror="alert(1)">'
