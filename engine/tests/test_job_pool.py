"""Operator-loaded postings and the best of them for each premium profile (issue #110)."""

from __future__ import annotations

import copy
import csv
import io

from jobbot import store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def _make(client, profile, tier, name="Pool Candidate"):
    renamed = copy.deepcopy(profile)
    renamed["identity"]["full_name"] = name
    return client.post("/api/v1/profiles", json={"profile": renamed, "tier": tier}).json()["id"]


def _csv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=["Title", "Company", "Location", "URL", "Description", "Extra"])
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return out.getvalue()


def test_import_list_skips_duplicates_and_reports_bad_rows(client, jobs):
    batch = [jobs[0], {"title": "No description"}, jobs[1], jobs[0], {"id": "x", **jobs[2]}]
    first = client.post("/api/v1/operator/jobs", json={"jobs": batch})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["added"] == 3 and body["duplicates"] == 1 and body["total"] == 3
    assert [item["row"] for item in body["errors"]] == [2]
    again = client.post("/api/v1/operator/jobs", json={"jobs": [jobs[1]]}).json()
    assert again["added"] == 0 and again["duplicates"] == 1
    listed = client.get("/api/v1/operator/jobs").json()
    assert listed["total"] == 3
    assert [item["title"] for item in listed["jobs"]] == [jobs[0]["title"], jobs[1]["title"], jobs[2]["title"]]


def test_import_csv(client):
    text = _csv(
        [
            {"Title": "CNC Operator", "Company": "Acme", "Location": "Remote, US", "URL": "https://example.local/a", "Description": "Run CNC mills.", "Extra": "ignored"},
            {"Title": "", "Company": "Blank", "Description": "No title here."},
        ]
    )
    body = client.post("/api/v1/operator/jobs", json={"csv": text}).json()
    assert body["added"] == 1
    assert body["errors"][0]["row"] == 2


def test_import_refuses_unreadable_batches(client, jobs):
    assert client.post("/api/v1/operator/jobs", json={}).status_code == 422
    assert client.post("/api/v1/operator/jobs", json={"jobs": [jobs[0]], "csv": "title,description\n"}).status_code == 422
    assert client.post("/api/v1/operator/jobs", json={"csv": "name,body\nx,y\n"}).status_code == 422
    too_many = [dict(jobs[0], title=f"Job {n}") for n in range(501)]
    assert client.post("/api/v1/operator/jobs", json={"jobs": too_many}).status_code == 422


def test_matches_rank_premium_profiles_and_skip_hard_stops(client, profile, jobs):
    premium = _make(client, profile, "premium", "Premium Person")
    _make(client, profile, "self_serve", "Self Person")
    client.post("/api/v1/operator/jobs", json={"jobs": jobs})
    body = client.get("/api/v1/operator/matches").json()
    assert body["jobs_loaded"] == len(jobs)
    assert [row["profile_id"] for row in body["profiles"]] == [premium]
    picks = body["profiles"][0]["matches"]
    titles = [item["job"]["title"] for item in picks]
    assert titles[0] == "CNC Machinist"
    assert "Registered Nurse" not in titles and "Field Service Technician" not in titles
    scores = [item["score"] for item in picks]
    assert scores == sorted(scores, reverse=True)
    assert len(picks) <= 5


def test_matches_leave_out_queued_jobs_and_record_nothing(client, profile, jobs):
    premium = _make(client, profile, "premium")
    client.post("/api/v1/operator/jobs", json={"jobs": jobs})
    period_status = client.get(f"/api/v1/billing/{premium}/{store.current_period()}").json()
    client.get("/api/v1/operator/matches")
    after = client.get(f"/api/v1/billing/{premium}/{store.current_period()}").json()
    assert after["matches_found"] == period_status["matches_found"] == 0
    picks = client.get("/api/v1/operator/matches").json()["profiles"][0]["matches"]
    queued = client.post("/api/v1/applications", json={"profile_id": premium, "job": picks[0]["job"]})
    assert queued.status_code == 200, queued.text
    titles = [item["job"]["title"] for item in client.get("/api/v1/operator/matches").json()["profiles"][0]["matches"]]
    assert picks[0]["job"]["title"] not in titles


def test_matches_limit_and_full_capacity(client, profile, jobs, monkeypatch):
    _make(client, profile, "premium")
    client.post("/api/v1/operator/jobs", json={"jobs": jobs})
    one = client.get("/api/v1/operator/matches", params={"limit": 1}).json()
    assert len(one["profiles"][0]["matches"]) == 1
    monkeypatch.setenv("JOBBOT_PREMIUM_MONTHLY_CAPACITY", "0")
    full = client.get("/api/v1/operator/matches").json()
    assert full["capacity_left"] == 0 and full["profiles"] == []


def test_delete_a_loaded_job(client, jobs):
    client.post("/api/v1/operator/jobs", json={"jobs": [jobs[0]]})
    job_id = client.get("/api/v1/operator/jobs").json()["jobs"][0]["id"]
    assert client.delete(f"/api/v1/operator/jobs/{job_id}").status_code == 200
    assert client.delete(f"/api/v1/operator/jobs/{job_id}").status_code == 404
    assert client.get("/api/v1/operator/jobs").json()["total"] == 0


def test_job_routes_need_the_token(client, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "secret-for-test")
    assert client.post("/api/v1/operator/jobs", json={"jobs": [jobs[0]]}).status_code == 401
    assert client.get("/api/v1/operator/jobs").status_code == 401
    assert client.get("/api/v1/operator/matches").status_code == 401
    assert client.delete("/api/v1/operator/jobs/x").status_code == 401
    headers = {"x-jobbot-token": "secret-for-test"}
    assert client.post("/api/v1/operator/jobs", json={"jobs": [jobs[0]]}, headers=headers).status_code == 200
