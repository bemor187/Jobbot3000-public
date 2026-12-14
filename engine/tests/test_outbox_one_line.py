"""Job fields with line breaks stay on one line in the confirmation (issue 95)."""

from __future__ import annotations

from pathlib import Path

from jobbot import mailer
from jobbot.paths import data_dir
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def test_line_breaks_in_job_fields_stay_on_one_line(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    job = dict(_job(jobs, "CNC Machinist"))
    job["title"] = "CNC Machinist\r\nBcc: someone@example.com"
    job["company"] = job["company"] + "\n\nInjected body line"
    job["url"] = (job.get("url") or "https://example.com/job") + "\nX-Extra: 1"
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": job})
    assert queued.status_code == 200, queued.text
    application_id = queued.json()["application"]["id"]
    confirmed = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "Saw the thank-you page."})
    assert confirmed.status_code == 200, confirmed.text
    path = data_dir() / confirmed.json()["application"]["email_path"]
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("Subject: Application submitted: CNC Machinist Bcc: someone@example.com at ")
    assert lines[0].endswith("Injected body line")
    assert lines[1] == ""
    record = lines[: lines.index("The exact resume used:")]
    assert not any(line.startswith(("Bcc:", "X-Extra:")) for line in record)
    assert any(line.startswith("Job URL: ") and line.endswith("X-Extra: 1") for line in lines)
    message = mailer.build_message(Path(path), "person@example.com", "jobbot@example.com")
    assert "\n" not in message["Subject"]
    assert message["Bcc"] is None
