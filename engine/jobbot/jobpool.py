"""Postings the operator loads by hand, and the best of them for each premium profile.

Nothing here scrapes a job board or submits anything. Postings come from the operator.
"""

from __future__ import annotations

import csv
import io

from jobbot import schema

MAX_ROWS = 500
CSV_FIELDS = ("title", "company", "location", "country", "url", "description", "pay_text", "category")


class JobImportError(ValueError):
    """A batch that can't be read at all."""


def rows_from_csv(text: str) -> list[dict]:
    """CSV with a header row. Known columns are kept, others ignored. Empty cells are left out."""
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise JobImportError("The CSV has no header row.")
    header = {name: (name or "").strip().lower() for name in reader.fieldnames}
    if "title" not in header.values() or "description" not in header.values():
        raise JobImportError("The CSV needs title and description columns.")
    rows = []
    for raw in reader:
        row = {}
        for name, value in raw.items():
            key = header.get(name) if name is not None else None
            if key in CSV_FIELDS and isinstance(value, str) and value.strip():
                row[key] = value.strip()
        rows.append(row)
    return rows


def validate_rows(rows: list) -> tuple[list[dict], list[dict]]:
    """Valid postings, and one error per bad row with its 1-based row number."""
    if len(rows) > MAX_ROWS:
        raise JobImportError(f"A batch can have at most {MAX_ROWS} postings.")
    good: list[dict] = []
    errors: list[dict] = []
    for number, raw in enumerate(rows, start=1):
        if isinstance(raw, dict):
            raw = {key: value for key, value in raw.items() if key != "id"}
        try:
            good.append(schema.validate_job(raw))
        except schema.ContractError as exc:
            errors.append({"row": number, "error": str(exc)})
    return good, errors


def _same_job(job: dict, applied: dict) -> bool:
    url = (job.get("url") or "").strip()
    if url and url == (applied.get("url") or "").strip():
        return True
    return (job.get("title") or "").strip().lower() == (applied.get("title") or "").strip().lower() and (
        job.get("company") or ""
    ).strip().lower() == (applied.get("company") or "").strip().lower()


def best_for(profile: dict, pool: list[dict], already: list[dict], limit: int, decide) -> list[dict]:
    """The highest-scoring postings that aren't skipped and aren't already queued for this profile."""
    picks = []
    for entry in pool:
        job = entry["job"]
        if any(_same_job(job, item) for item in already):
            continue
        decision = decide(profile, job)
        if decision["status"] == "skipped":
            continue
        picks.append(
            {
                "job_id": entry["id"],
                "job": job,
                "status": decision["status"],
                "score": decision["score"],
                "reason": decision["reason"],
            }
        )
    picks.sort(key=lambda item: -item["score"])
    return picks[:limit]
