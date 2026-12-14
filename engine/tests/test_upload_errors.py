"""Unreadable or oversized uploads get a clear answer (issue 55). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import io
import zipfile

from test_engine import client  # noqa: F401  (pytest fixture)


def _upload(client, name, data):
    return client.post("/api/v1/parse", files={"file": (name, data)})


def test_broken_pdf_is_422(client):
    response = _upload(client, "resume.pdf", b"not a pdf at all")
    assert response.status_code == 422
    assert "could not be read" in response.json()["detail"]


def test_broken_docx_is_422(client):
    response = _upload(client, "resume.docx", b"not a zip")
    assert response.status_code == 422
    assert "could not be read" in response.json()["detail"]


def test_docx_that_expands_too_far_is_413(client, monkeypatch):
    monkeypatch.setenv("JOBBOT_MAX_DOCX_BYTES", "100000")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"a" * 2_000_000)
    data = buffer.getvalue()
    assert len(data) < 100_000
    response = _upload(client, "resume.docx", data)
    assert response.status_code == 413


def test_zip_that_is_not_a_docx_is_422(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("readme.txt", b"hello")
    assert _upload(client, "resume.docx", buffer.getvalue()).status_code == 422


def test_text_upload_still_works(client):
    response = _upload(client, "resume.txt", b"Jane Doe\nCNC machinist for 5 years")
    assert response.status_code == 200
    assert "CNC machinist" in response.json()["text"]
