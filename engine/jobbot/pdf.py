"""Render Markdown to a simple US Letter PDF. Markdown stays the source of truth."""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF


def _plain(text: str) -> str:
    folded = (
        text.replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "-")
    )
    return folded.encode("latin-1", "replace").decode("latin-1")


def pdf_bytes(markdown: str) -> bytes:
    """Render in memory. Nothing is written to disk."""
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(15, 15, 15)
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)

    def write(text: str, height: float, style: str = "", size: int = 10) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(pdf.epw, height, _plain(text))

    for raw in (markdown or "").splitlines():
        line = raw.rstrip()
        if line.startswith("# "):
            write(line[2:], 8, "B", 16)
        elif line.startswith("## "):
            write(line[3:], 7, "B", 13)
        elif line.startswith("### "):
            write(line[4:], 6, "B", 11)
        elif line.startswith("#### "):
            write(line[5:], 5, "B", 11)
        elif line.startswith("- "):
            write("- " + line[2:].replace("**", ""), 5)
        elif not line:
            pdf.ln(2)
        else:
            write(line.replace("**", ""), 5)
    return bytes(pdf.output())


def render_pdf(markdown: str, path: Path) -> None:
    """Write the PDF to a path the caller chose, such as the CLI --out folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes(markdown))
