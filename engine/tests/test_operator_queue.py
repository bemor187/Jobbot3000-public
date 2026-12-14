"""One operator list of the premium queue (issue 20). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import copy

from jobbot import store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def _premium(client, profile, name):
    renamed = copy.deepcopy(profile)
    renamed["identity"]["full_name"] = name
    return client.post("/api/v1/profiles", json={"profile": renamed, "tier": "premium"}).json()["id"]


def test_operator_queue_lists_waiting_rows_across_profiles(client, profile, jobs):
    ada = _premium(client, profile, "Ada Candidate")
    bo = _premium(client, profile, "Bo Candidate")
    first = client.post("/api/v1/applications", json={"profile_id": ada, "job": _job(jobs, "CNC Machinist")}).json()
    second = client.post("/api/v1/applications", json={"profile_id": bo, "job": _job(jobs, "LiDAR Technician I")}).json()
    done = client.post("/api/v1/applications", json={"profile_id": bo, "job": _job(jobs, "CNC Machinist")}).json()
    confirmed = client.post(
        f"/api/v1/applications/{done['application']['id']}/confirm", json={"note": "Saw the thank-you page."}
    )
    assert confirmed.status_code == 200, confirmed.text

    response = client.get("/api/v1/operator/queue")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["period"] == store.current_period()
    assert body["capacity"] == 20
    assert body["used"] == 3
    assert body["applied_this_period"] == 1
    rows = body["package_ready"]
    assert [row["id"] for row in rows] == [first["application"]["id"], second["application"]["id"]]
    assert [row["profile_name"] for row in rows] == ["Ada Candidate", "Bo Candidate"]
    assert rows[0]["company"] == "Harbor Sample Labs"
    assert rows[0]["decision_status"] in {"to_apply", "manual_review"}
    assert rows[0]["document_id"] == first["packet"]["id"]
    for row in rows:
        text = " ".join(str(value) for value in row.values())
        assert "Dear Hiring Team" not in text
        assert set(row) == {
            "id", "profile_id", "profile_name", "title", "company", "url",
            "decision_status", "score", "document_id", "created_at",
        }


def test_operator_queue_needs_the_token_when_set(client, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "secret-for-test")
    assert client.get("/api/v1/operator/queue").status_code == 401
    allowed = client.get("/api/v1/operator/queue", headers={"x-jobbot-token": "secret-for-test"})
    assert allowed.status_code == 200
    assert allowed.json()["package_ready"] == []
