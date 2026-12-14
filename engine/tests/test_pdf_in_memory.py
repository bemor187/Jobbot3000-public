"""PDF downloads leave no plain copy on disk (issue 17). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from jobbot.pdf import pdf_bytes, render_pdf
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_pdf_downloads_write_no_file(client, profile, jobs, tmp_path):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile, "tier": "self_serve"}).json()["id"]
    made = client.post(
        "/api/v1/generate",
        json={"profile_id": profile_id, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}},
    )
    assert made.status_code == 200, made.text
    document_id = made.json()["id"]
    before = _files(tmp_path)
    for name in ("resume.pdf", "cover-letter.pdf"):
        response = client.get(f"/api/v1/documents/{document_id}/{name}")
        assert response.status_code == 200, response.text
        assert response.content.startswith(b"%PDF")
        assert "attachment" in response.headers["content-disposition"]
    assert _files(tmp_path) == before
    assert not (tmp_path / "tmp").exists()


def test_render_pdf_still_writes_where_asked(tmp_path):
    target = tmp_path / "out" / "resume.pdf"
    render_pdf("# Ada Candidate\n\n- Ran a CNC mill", target)
    assert target.read_bytes().startswith(b"%PDF")
    assert pdf_bytes("# Ada Candidate").startswith(b"%PDF")
