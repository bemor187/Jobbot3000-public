"""Saved packet list (issue 9). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from jobbot import generate, store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def test_api_lists_saved_packets_for_one_profile(client, profile, jobs):
    mine = client.post("/api/v1/profiles", json={"profile": profile, "tier": "self_serve"}).json()["id"]
    other = client.post("/api/v1/profiles", json={"profile": profile, "tier": "self_serve"}).json()["id"]
    for title in ("CNC Machinist", "LiDAR Technician I"):
        made = client.post(
            "/api/v1/generate",
            json={"profile_id": mine, "job": _job(jobs, title), "options": {"use_ollama": False}},
        )
        assert made.status_code == 200, made.text
    client.post(
        "/api/v1/generate",
        json={"profile_id": other, "job": _job(jobs, "AI Prompt Engineer"), "options": {"use_ollama": False}},
    )
    listed = client.get("/api/v1/documents", params={"profile_id": mine})
    assert listed.status_code == 200, listed.text
    rows = listed.json()["documents"]
    assert {row["title"] for row in rows} == {"CNC Machinist", "LiDAR Technician I"}
    assert {row["company"] for row in rows} == {"Harbor Sample Labs", "Northwind Analytics"}
    for row in rows:
        assert set(row) == {"id", "title", "company", "decision", "created_at"}
        assert row["decision"]["status"] in {"to_apply", "manual_review"}
        reopened = client.get(f"/api/v1/documents/{row['id']}")
        assert reopened.status_code == 200
        assert client.get(f"/api/v1/documents/{row['id']}/resume.pdf").content.startswith(b"%PDF")
    others = client.get("/api/v1/documents", params={"profile_id": other}).json()["documents"]
    assert [row["title"] for row in others] == ["AI Prompt Engineer"]
    assert client.get("/api/v1/documents", params={"profile_id": "missing"}).status_code == 404


def test_saved_packet_list_reads_rows_without_a_job(tmp_path, monkeypatch, profile, jobs):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    profile_id = store.save_profile(profile, "free")
    packet = generate.build_packet(profile, _job(jobs, "CNC Machinist"), use_ollama=False)
    store.save_document(profile_id, "key", packet)
    rows = store.list_documents(profile_id)
    assert rows[0]["title"] == "CNC Machinist"
    assert rows[0]["company"] == ""
