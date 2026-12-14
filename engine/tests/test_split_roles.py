"""Splitting an upload into roles (issue 5). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from docx import Document
from fpdf import FPDF
from jobbot import parse, schema
from test_engine import client, profile  # noqa: F401  (pytest fixtures)


SPLIT_RESUME = """Ada Candidate
ada@example.com
SUMMARY
Builds and fixes machines.
EXPERIENCE
Lakeshore Testing Labs — Laboratory Technician    Jan 2025 – Present
Middleton, WI
- Prepared water and soil samples.
- Trained new technicians.
Maple Street Grocers LLC | Inventory Coordinator | 2019 - 2024
• Ran the CNC mill and read drawings.
• Built custom parts.
Bright Path Tutoring
Scheduling Assistant
03/2004 - 11/2009
- Scheduled tutoring sessions.
EDUCATION
Lakeside Community College
"""


def test_split_roles_from_an_upload():
    roles = parse.split_roles(SPLIT_RESUME)
    assert [role["employer"] for role in roles] == ["Lakeshore Testing Labs", "Maple Street Grocers LLC", "Bright Path Tutoring"]
    assert [role["titles"] for role in roles] == [["Laboratory Technician"], ["Inventory Coordinator"], ["Scheduling Assistant"]]
    assert [(role["start"], role["end"]) for role in roles] == [
        ("2025-01", "present"),
        ("2019", "2024"),
        ("2004-03", "2009-11"),
    ]
    assert roles[0]["location"] == "Middleton, WI"
    assert roles[1]["bullets"] == ["Ran the CNC mill and read drawings.", "Built custom parts."]
    assert all(role["needs_review"] == [] for role in roles)
    # Education is not a role.
    assert not any("College" in role["employer"] for role in roles)


def test_split_roles_invents_nothing():
    for text in (SPLIT_RESUME, "Experience\nHarbor Prototypes\nMachinist\n- Ran a mill\nSmall Label\nDesigner\n- Made labels\n"):
        for role in parse.split_roles(text):
            for value in [role["employer"], *role["titles"], *role["bullets"], role.get("location", "")]:
                assert value in text, value
            if "dates_text" in role:
                assert role["dates_text"] in text
            else:
                assert role["omit_dates"] is True
                assert "start" not in role and "end" not in role
                assert "no date range in the upload" in role["needs_review"]


def test_confirmed_roles_validate_as_experience(profile):
    roles = parse.split_roles(SPLIT_RESUME)
    confirmed = dict(profile)
    keep = ("employer", "titles", "bullets", "is_employer", "location", "start", "end", "omit_dates")
    confirmed["experience"] = [{key: role[key] for key in keep if key in role} for role in roles]
    schema.validate_profile(confirmed)


def test_api_parse_returns_roles_for_docx_and_pdf(client, tmp_path):
    docx_path = tmp_path / "resume.docx"
    document = Document()
    for line in SPLIT_RESUME.splitlines():
        document.add_paragraph(line)
    document.save(docx_path)
    with docx_path.open("rb") as handle:
        parsed = client.post("/api/v1/parse", files={"file": ("resume.docx", handle)})
    assert parsed.status_code == 200, parsed.text
    body = parsed.json()
    assert [role["employer"] for role in body["roles"]][:3] == [
        "Lakeshore Testing Labs",
        "Maple Street Grocers LLC",
        "Bright Path Tutoring",
    ]
    assert body["draft_profile"]["experience"] == []

    pdf_path = tmp_path / "resume.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    ascii_resume = SPLIT_RESUME.replace("—", "|").replace("–", "-").replace("•", "-")
    for line in ascii_resume.splitlines():
        pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(pdf_path))
    with pdf_path.open("rb") as handle:
        from_pdf = client.post("/api/v1/parse", files={"file": ("resume.pdf", handle)}).json()
    assert [role["employer"] for role in from_pdf["roles"]] == [
        "Lakeshore Testing Labs",
        "Maple Street Grocers LLC",
        "Bright Path Tutoring",
    ]
