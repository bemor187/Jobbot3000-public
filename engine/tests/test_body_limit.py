"""Request bodies are size-limited before routes read them (issue 61)."""

from __future__ import annotations

import json

from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def _profile_id(client, profile):
    return client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]


def test_large_json_body_is_413(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_BODY_BYTES", "50000")
    profile_id = _profile_id(client, profile)
    job = dict(_job(jobs, "CNC Machinist"))
    job["description"] = "x" * 60_000
    response = client.post("/api/v1/match", json={"profile_id": profile_id, "jobs": [job]})
    assert response.status_code == 413


def test_streamed_body_without_length_is_413(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_BODY_BYTES", "50000")
    profile_id = _profile_id(client, profile)
    job = dict(_job(jobs, "CNC Machinist"))
    job["description"] = "x" * 60_000
    payload = json.dumps({"profile_id": profile_id, "jobs": [job]}).encode("utf-8")

    def chunks():
        for start in range(0, len(payload), 8192):
            yield payload[start : start + 8192]

    response = client.post("/api/v1/match", content=chunks(), headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_normal_body_still_works(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_BODY_BYTES", "50000")
    profile_id = _profile_id(client, profile)
    response = client.post("/api/v1/match", json={"profile_id": profile_id, "jobs": [_job(jobs, "CNC Machinist")]})
    assert response.status_code == 200, response.text


def test_upload_between_one_and_eight_mb_reaches_the_parse_route(client):
    data = b"Jane Doe\nCNC machinist for 5 years\n" + b"filler line\n" * 150_000
    assert 1_000_000 < len(data) < 8_000_000
    response = client.post("/api/v1/parse", files={"file": ("resume.txt", data)})
    assert response.status_code == 200, response.text[:200]
