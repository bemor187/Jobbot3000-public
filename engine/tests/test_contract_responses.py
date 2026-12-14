"""API responses still match the shared contract (issue 19). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import json
from functools import lru_cache

from jsonschema import Draft202012Validator

from jobbot import store
from jobbot.paths import CONTRACTS
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


@lru_cache(maxsize=8)
def _validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((CONTRACTS / name).read_text(encoding="utf-8")))


def _check(name: str, payload) -> None:
    errors = sorted(_validator(name).iter_errors(payload), key=lambda err: list(err.path))
    assert not errors, "; ".join(f"{'/'.join(map(str, err.path)) or '(root)'}: {err.message}" for err in errors)


def _post_generate(client, body):
    _check("generate-request.schema.json", body)
    response = client.post("/api/v1/generate", json=body)
    assert response.status_code == 200, response.text
    _check("generate-response.schema.json", response.json())
    return response.json()


def test_generate_responses_match_contract(client, profile, jobs):
    _post_generate(
        client,
        {"contract_version": "1.0.0", "profile": profile, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}},
    )
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "self_serve"}).json()["id"]
    body = {"profile_id": profile_id, "job": _job(jobs, "LiDAR Technician I"), "options": {"use_ollama": False}}
    first = _post_generate(client, body)
    assert first["cached"] is False
    again = _post_generate(client, body)
    assert again["cached"] is True
    skipped = _post_generate(
        client, {"profile_id": profile_id, "job": _job(jobs, "Registered Nurse"), "options": {"use_ollama": False}}
    )
    assert skipped["decision"]["status"] == "skipped"
    stored = client.get(f"/api/v1/documents/{first['id']}")
    _check("generate-response.schema.json", stored.json())


def test_application_records_match_contract(client, profile, jobs):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "premium"}).json()["id"]
    queued = client.post("/api/v1/applications", json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist")})
    assert queued.status_code == 200, queued.text
    _check("application-record.schema.json", queued.json()["application"])
    _check("generate-response.schema.json", queued.json()["packet"])
    for row in client.get("/api/v1/applications", params={"profile_id": profile_id}).json()["applications"]:
        _check("application-record.schema.json", row)
    application_id = queued.json()["application"]["id"]
    confirmed = client.post(f"/api/v1/applications/{application_id}/confirm", json={"note": "Saw the thank-you page."})
    assert confirmed.status_code == 200, confirmed.text
    _check("application-record.schema.json", confirmed.json()["application"])
    assert store.get_application(application_id)["status"] == "applied"
