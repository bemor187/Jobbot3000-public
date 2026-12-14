"""Deleting a profile removes its outbox confirmation files (issue 18). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from jobbot import store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def _applied(client, profile, job):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": job})
    assert queued.status_code == 200, queued.text
    application_id = queued.json()["application"]["id"]
    confirmed = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "Saw the thank-you page."})
    assert confirmed.status_code == 200, confirmed.text
    return profile_id, confirmed.json()["application"]["email_path"]


def test_delete_profile_removes_its_outbox_files(client, profile, jobs, tmp_path):
    mine, my_file = _applied(client, profile, _job(jobs, "CNC Machinist"))
    other, other_file = _applied(client, profile, _job(jobs, "CNC Machinist"))
    assert (tmp_path / my_file).is_file()
    assert (tmp_path / other_file).is_file()

    deleted = client.delete(f"/api/v1/profiles/{mine}")
    assert deleted.status_code == 200, deleted.text
    assert not (tmp_path / my_file).exists()
    assert (tmp_path / other_file).is_file()
    assert client.get("/api/v1/applications", params={"profile_id": other}).json()["applications"]


def test_delete_skips_paths_outside_the_outbox(tmp_path, monkeypatch, profile, jobs):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    profile_id = store.save_profile(profile, "premium")
    period = store.current_period()
    keep = tmp_path / "keep.md"
    keep.write_text("not an outbox file", encoding="utf-8")
    for path in ("keep.md", "outbox/../keep.md", "../outside.md"):
        row = store.create_application(profile_id, period, jobs[0], {"score": 8, "reason": "test"}, "doc")
        store.confirm_application(row, "Saw the thank-you page", path)
    assert store.delete_profile(profile_id) is True
    assert keep.is_file()
