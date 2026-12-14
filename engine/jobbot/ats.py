"""ATS keyword check (issue 141). Separate from the honesty check, and it never blocks a draft.

An applicant tracking system ranks a resume on the posting's terms. This finds the posting's
terms that the profile backs (its skills and programs) and reports which ones the resume and
letter use. A term the profile doesn't back is never suggested: the notes list those as gaps.
"""

from __future__ import annotations

import re

from .embed import content_tokens

# Words that skills and postings share without saying anything about the job.
GENERIC = frozenset({"level", "reading", "technical", "local", "spec"})
WORD = re.compile(r"[A-Za-z0-9]+(?:[+#]+)?")


def _norm(token: str) -> str:
    token = token.lower()
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _normalized(text: str) -> set[str]:
    return {_norm(token) for token in content_tokens(text or "")}


def _vocabulary(profile: dict) -> set[str]:
    items = [item for group in profile.get("skills") or [] for item in group.get("items") or []]
    items.extend(str(program) for program in profile.get("programs") or [])
    return _normalized(" ".join(items)) - GENERIC


def posting_terms(profile: dict, job: dict) -> list[str]:
    """The posting's terms that the profile backs, as the posting writes them, in posting order."""
    vocabulary = _vocabulary(profile)
    text = f"{job.get('title') or ''}\n{job.get('description') or ''}"
    shown: dict[str, str] = {}
    for word in WORD.findall(text):
        key = _norm(word)
        if key in vocabulary and key not in shown:
            shown[key] = word if word.isupper() else word.lower()
    return list(shown.values())


def coverage(profile: dict, job: dict, resume: str, letter: str) -> dict:
    """{"terms": [...], "used": [...], "missing": [...]} for the final resume and letter."""
    terms = posting_terms(profile, job)
    written = _normalized(f"{resume}\n{letter}")
    used = [term for term in terms if _norm(term) in written]
    missing = [term for term in terms if _norm(term) not in written]
    return {"terms": terms, "used": used, "missing": missing}


def notes_section(result: dict) -> str:
    """The notes' ATS section. Empty when the posting names nothing the profile backs."""
    terms = result["terms"]
    if not terms:
        return ""
    lines = [
        "## ATS keywords",
        "",
        f"The posting names {len(terms)} terms your profile backs. "
        f"The resume and letter use {len(result['used'])} of them.",
    ]
    if result["missing"]:
        lines.extend(["", "Not used yet. Add one only where it is true of your own work:", ""])
        lines.extend(f"- {term}" for term in result["missing"])
    return "\n".join(lines) + "\n"
