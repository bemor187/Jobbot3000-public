"""Job decisions on the phone (issue 7). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from test_engine import client, jobs, profile  # noqa: F401  (pytest fixtures)


def test_api_scores_the_sample_jobs_the_phone_lists(client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "free"}).json()["id"]
    sample = client.get("/api/v1/sample-jobs").json()
    scored = client.post("/api/v1/match", json={"profile_id": profile_id, "jobs": sample})
    assert scored.status_code == 200, scored.text
    by_title = {row["job"]["title"]: row["decision"] for row in scored.json()["results"]}
    assert set(by_title) == {job["title"] for job in sample}
    assert by_title["CNC Machinist"]["status"] == "to_apply"
    assert by_title["Registered Nurse"]["status"] == "skipped"
    for decision in by_title.values():
        assert decision["status"] in {"to_apply", "manual_review", "skipped"}
        assert isinstance(decision["score"], (int, float))
        assert decision["reason"]
