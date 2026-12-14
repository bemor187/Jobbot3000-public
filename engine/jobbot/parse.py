"""Local PDF and DOCX text extraction. Suggestions are not facts until confirmed."""

from __future__ import annotations

import io
import os
import re
import zipfile

from pypdf import PdfReader
from docx import Document

EMAIL = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I)
PHONE = re.compile(r"(?:\+?1[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]?)\d{3}[\s.\-]?\d{4}")


class UnreadableFile(ValueError):
    """The upload is not a readable PDF or DOCX."""


class FileTooLarge(ValueError):
    """The DOCX expands past the allowed size."""


def max_docx_bytes() -> int:
    return max(1, int(os.environ.get("JOBBOT_MAX_DOCX_BYTES", str(50_000_000))))


def _check_docx_size(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            total = sum(item.file_size for item in archive.infolist())
    except zipfile.BadZipFile as exc:
        raise UnreadableFile("This .docx file could not be read.") from exc
    if total > max_docx_bytes():
        raise FileTooLarge("This .docx file expands to more than the allowed size.")


def extract_text(data: bytes, filename: str) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(data))
            return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
        except Exception as exc:  # pypdf raises many types for a broken file
            raise UnreadableFile("This PDF could not be read.") from exc
    if name.endswith(".docx"):
        _check_docx_size(data)
        try:
            document = Document(io.BytesIO(data))
            return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
        except Exception as exc:  # python-docx raises many types for a broken file
            raise UnreadableFile("This .docx file could not be read.") from exc
    return data.decode("utf-8", errors="replace").strip()


def suggestion_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(("-", "*", "•")):
            line = line.lstrip("-*• ").strip()
        if len(line) < 8 or "@" in line:
            continue
        lines.append(line)
    # Prefer lines that look like experience, but keep a short readable list.
    return lines[:40]


def draft_profile(text: str) -> dict:
    """A valid empty-ish profile plus the extracted text for the user to confirm."""
    email = EMAIL.search(text or "")
    phone = PHONE.search(text or "")
    first = ""
    for line in (text or "").splitlines():
        cleaned = line.strip()
        if cleaned and "@" not in cleaned and not cleaned[0].isdigit():
            first = cleaned[:80]
            break
    profile = {
        "schema_version": "1.0.0",
        "identity": {"full_name": first or "New user"},
        "compensation": {
            "currency": "USD",
            "salary_floor_annual": 0,
            "desired_pay_annual": 0,
            "gig_hourly_floor": 0,
        },
        "location": {"home_city": "", "remote_ok": True, "relocate": False},
        "experience": [],
        "education": [],
        "skills": [],
        "honesty": {
            "never_claim": [],
            "not_held": [],
            "needs_confirmation": [],
            "rules": [
                "Never invent experience, credentials, metrics, employers, dates, roles, or year counts."
            ],
        },
    }
    if email:
        profile["identity"]["email"] = email.group(0)
    if phone:
        profile["identity"]["phone"] = phone.group(0)
    if text:
        profile["summaries"] = {"base": text[:4000]}
    return profile


# Splitting experience into roles. Every employer, title and bullet below is copied from
# the upload. Dates are only ever normalized from a range that is in the text. The person
# confirms each role before it is stored.

MONTHS = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06",
    "jul": "07", "aug": "08", "sep": "09", "sept": "09", "oct": "10", "nov": "11", "dec": "12",
}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_POINT = rf"(?:{_MONTH}\s+\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}}-\d{{2}}|\d{{4}})"
_END = rf"(?:{_POINT}|present|current|now|today)"
DATE_RANGE = re.compile(rf"\(?\b({_POINT})\s*(?:-|–|—|to|until)\s*({_END})\b\)?", re.I)
SECTION = re.compile(r"^[#*\s]*([A-Za-z][A-Za-z &/]{2,40}?)[:*\s]*$")
EXPERIENCE_HEADINGS = {
    "experience", "work experience", "professional experience", "employment", "employment history",
    "work history", "relevant experience", "career history",
}
OTHER_HEADINGS = {
    "education", "skills", "technical skills", "certifications", "certificates", "licenses", "projects",
    "summary", "professional summary", "profile", "objective", "awards", "references", "interests",
    "languages", "volunteer", "volunteering", "training", "publications", "contact",
}
TITLE_WORDS = re.compile(
    r"\b(engineer|technician|tech|manager|designer|developer|operator|lead|director|analyst|specialist|"
    r"assistant|intern|consultant|machinist|fabricator|producer|coordinator|supervisor|owner|founder|"
    r"administrator|associate|programmer|architect|artist|writer|editor|teacher|instructor|nurse|driver|"
    r"mechanic|electrician|welder|clerk|representative|agent|officer|president|scientist|researcher|"
    r"foreman|installer|laborer|helper|cashier|server|cook|trainer|planner|estimator|inspector)s?\b",
    re.I,
)
BULLET = ("-", "*", "•", "●", "·", "▪", "‣", "◦")
SPLITTERS = re.compile(r"\s+[|–—]\s+|\s+-\s+|\s+at\s+|,\s+(?=[A-Z])|\s{3,}|\t+")
LOCATION = re.compile(r"^[A-Z][A-Za-z .'-]+,\s*[A-Z]{2}$|^remote$", re.I)


def _point(value: str) -> str:
    value = value.strip().lower().rstrip(".")
    if value in {"present", "current", "now", "today"}:
        return "present"
    month = re.match(rf"({_MONTH})\s+(\d{{4}})", value, re.I)
    if month:
        return f"{month.group(2)}-{MONTHS[month.group(1)[:3].lower()]}"
    slash = re.match(r"(\d{1,2})/(\d{4})", value)
    if slash:
        return f"{slash.group(2)}-{int(slash.group(1)):02d}"
    return value


def _heading(line: str) -> str | None:
    found = SECTION.match(line)
    if not found:
        return None
    name = found.group(1).strip().lower()
    if name in EXPERIENCE_HEADINGS:
        return "experience"
    if name in OTHER_HEADINGS:
        return "other"
    return None


def _experience_lines(text: str) -> list[str]:
    lines = [raw.rstrip() for raw in (text or "").splitlines()]
    kept: list[str] = []
    inside = False
    seen_heading = False
    for line in lines:
        kind = _heading(line.strip()) if line.strip() else None
        if kind == "experience":
            inside = True
            seen_heading = True
            continue
        if kind == "other":
            inside = False
            seen_heading = True
            continue
        if inside:
            kept.append(line)
    if seen_heading and kept:
        return kept
    return lines


def _is_bullet(line: str) -> bool:
    return line.lstrip().startswith(BULLET)


def _parts(header: str) -> list[str]:
    cleaned = DATE_RANGE.sub(" ", header)
    cleaned = cleaned.replace("(", " ").replace(")", " ")
    parts = [part.strip(" ,|–—-") for part in SPLITTERS.split(cleaned)]
    return [part for part in parts if part and not LOCATION.match(part)]


def _role_from(header_lines: list[str], bullets: list[str]) -> dict | None:
    joined = "  |  ".join(header_lines)
    dates = DATE_RANGE.search(joined)
    location = ""
    parts: list[str] = []
    for line in header_lines:
        for chunk in re.split(r"\s+[|–—]\s+|\s+-\s+|\s{3,}|\t+", DATE_RANGE.sub(" ", line)):
            chunk = chunk.strip(" ,|–—-()")
            if chunk and LOCATION.match(chunk) and not location:
                location = chunk
        parts.extend(_parts(line))
    if not parts:
        return None
    titles = [part for part in parts if TITLE_WORDS.search(part)]
    others = [part for part in parts if part not in titles]
    employer = others[0] if others else ""
    if not employer and len(titles) > 1:
        employer = titles.pop()
    role = {
        "employer": employer,
        "titles": titles[:1] or ([others[1]] if len(others) > 1 else []),
        "bullets": bullets,
        "is_employer": True,
        "source": [line.strip() for line in header_lines],
    }
    if location:
        role["location"] = location
    if dates:
        role["start"] = _point(dates.group(1))
        role["end"] = _point(dates.group(2))
        role["dates_text"] = dates.group(0).strip("() ")
    else:
        role["omit_dates"] = True
    role["needs_review"] = [
        reason
        for reason, missing in (
            ("employer not found", not role["employer"]),
            ("title not found", not role["titles"]),
            ("no date range in the upload", not dates),
            ("no lines under this role", not bullets),
        )
        if missing
    ]
    return role


def _short(line: str) -> bool:
    return len(line) <= 90 and not line.rstrip().endswith(".") and not _is_bullet(line)


def _clean_bullet(line: str) -> str:
    return line.lstrip("".join(BULLET) + " ").strip()


def _by_dates(lines: list[str]) -> list[dict]:
    """Each line with a date range anchors a role. Up to two short lines before it join its header."""
    anchors = [i for i, line in enumerate(lines) if not _is_bullet(line) and DATE_RANGE.search(line)]
    if not anchors:
        return []
    starts = []
    floor = 0
    for anchor in anchors:
        begin = anchor
        while begin - 1 >= floor and anchor - (begin - 1) <= 2 and _short(lines[begin - 1]) \
                and not DATE_RANGE.search(lines[begin - 1]):
            begin -= 1
        starts.append((begin, anchor))
        floor = anchor + 1
    roles = []
    for index, (begin, anchor) in enumerate(starts):
        stop = starts[index + 1][0] if index + 1 < len(starts) else len(lines)
        header = lines[begin : anchor + 1]
        body = lines[anchor + 1 : stop]
        # A short unbulleted line right after the date line is usually the title or the place.
        while body and _short(body[0]) and len(header) < 4 and not _is_bullet(body[0]):
            header.append(body.pop(0))
        bullets = [_clean_bullet(line) for line in body if _clean_bullet(line)]
        role = _role_from(header, bullets)
        if role:
            roles.append(role)
    return roles


def _by_bullets(lines: list[str]) -> list[dict]:
    """No dates anywhere: unbulleted lines before a run of bullets are that role's header."""
    roles = []
    header: list[str] = []
    bullets: list[str] = []
    for line in lines:
        if _is_bullet(line):
            if header and _clean_bullet(line):
                bullets.append(_clean_bullet(line))
            continue
        if bullets:
            role = _role_from(header, bullets)
            if role:
                roles.append(role)
            header, bullets = [], []
        header = (header + [line])[-3:]
    if header and bullets:
        role = _role_from(header, bullets)
        if role:
            roles.append(role)
    return roles


def split_roles(text: str) -> list[dict]:
    """Suggest one entry per job from the Experience section. Suggestions are not facts."""
    lines = [line.strip() for line in _experience_lines(text) if line.strip()]
    roles = _by_dates(lines) or _by_bullets(lines)
    return [role for role in roles if role["employer"] or role["titles"]][:15]
