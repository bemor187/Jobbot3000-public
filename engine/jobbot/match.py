"""Score a pasted job against a master profile. Never submits it."""

from __future__ import annotations

import re
from typing import Any

from jobbot.embed import content_tokens, overlap

WEIGHTS = {
    "skill_match": 0.35,
    "pay": 0.20,
    "location": 0.20,
    "entry_accessibility": 0.15,
    "skill_stacking": 0.10,
}

HOURLY = re.compile(r"\$\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:/|per)\s*(?:hr|hour)\b", re.I)
ANNUAL = re.compile(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+)")
YEARS_NEED = re.compile(r"(\d+)\+?\s+years", re.I)


def profile_corpus(profile: dict) -> str:
    parts: list[str] = []
    identity = profile.get("identity") or {}
    parts.append(identity.get("full_name") or "")
    for role in profile.get("experience") or []:
        parts.append(role.get("employer") or "")
        parts.extend(role.get("titles") or [])
        parts.extend(role.get("bullets") or [])
    for group in profile.get("skills") or []:
        parts.append(group.get("group") or "")
        parts.extend(group.get("items") or [])
    parts.extend(profile.get("programs") or [])
    for school in profile.get("education") or []:
        parts.append(school.get("institution") or "")
        parts.append(school.get("field") or "")
        parts.append(school.get("credential") or "")
    return "\n".join(part for part in parts if part)


def job_text(job: dict) -> str:
    return " ".join(
        str(job.get(key) or "")
        for key in ("title", "company", "location", "description", "pay_text")
    )


def _pay(job: dict) -> tuple[float | None, float | None]:
    if job.get("pay_annual"):
        annual: float | None = float(job["pay_annual"])
    else:
        annual = None
    if job.get("pay_hourly"):
        hourly: float | None = float(job["pay_hourly"])
    else:
        hourly = None
    text = f"{job.get('pay_text') or ''} {job.get('description') or ''}"
    if hourly is None:
        found = HOURLY.search(text)
        if found:
            hourly = float(found.group(1))
    if annual is None:
        found = ANNUAL.search(text)
        if found:
            annual = float(found.group(1).replace(",", ""))
    return annual, hourly


def _pay_component(annual: float | None, hourly: float | None) -> tuple[float, str]:
    if annual is None and hourly is None:
        return 5.0, "pay unlisted"
    if annual is not None:
        if annual >= 90000:
            return 10.0, ""
        if annual >= 80_000:
            return 8.0, ""
        if annual >= 70_000:
            return 7.0, ""
        return 4.0, "below floor"
    assert hourly is not None
    if hourly >= 45:
        return 10.0, ""
    if hourly >= 40:
        return 8.0, ""
    if hourly >= 34:
        return 7.0, ""
    return 4.0, "below floor"


def _below_floor(profile: dict, annual: float | None, hourly: float | None) -> bool:
    comp = profile.get("compensation") or {}
    floor_annual = float(comp.get("salary_floor_annual") or 0)
    floor_hourly = float(comp.get("gig_hourly_floor") or 0)
    if annual is not None:
        return annual < floor_annual
    if hourly is not None and floor_hourly:
        return hourly < floor_hourly
    return False


def is_local(profile: dict, job: dict) -> bool:
    location = job.get("location") or ""
    pattern = (profile.get("location") or {}).get("local_place_pattern") or ""
    if pattern:
        try:
            if re.search(pattern, location, re.I):
                return True
        except re.error:
            pass
    home = ((profile.get("location") or {}).get("home_city") or "").strip()
    return bool(home) and home.lower() in location.lower()


def is_remote_us(profile: dict, job: dict) -> bool:
    if not (profile.get("location") or {}).get("remote_ok", True):
        return False
    if job.get("remote") is True:
        country = (job.get("country") or "US").upper()
        return country in {"US", "USA", "UNITED STATES"}
    location = (job.get("location") or "").lower()
    if not re.search(r"\bremote\b|united states|\banywhere\b", location):
        return False
    if re.search(r"\b(europe|india|canada|united kingdom|\buk\b)\b", location) and "united states" not in location:
        return False
    return True


def guess_category(profile: dict, job: dict) -> str:
    if job.get("category"):
        return str(job["category"])
    text = job_text(job).lower()
    best_key = "general"
    best_hits = 0
    for category in profile.get("categories") or []:
        if category.get("active") is False:
            continue
        hits = sum(1 for keyword in category.get("keywords") or [] if keyword.lower() in text)
        if hits > best_hits:
            best_key = category.get("key") or best_key
            best_hits = hits
    return best_key


def _category(profile: dict, key: str) -> dict:
    for category in profile.get("categories") or []:
        if category.get("key") == key:
            return category
    return {}


def _triggered(text: str, pattern: str) -> bool:
    for match in re.finditer(pattern, text, re.I):
        window = text[max(0, match.start() - 24) : match.end()]
        if re.search(r"\b(no|not|without)\b", window, re.I):
            continue
        return True
    return False


def _skill_match(rate: float, cosine: float) -> float:
    # A posting that reuses about a third of its content words scores near 7.
    lexical = min(10.0, rate * 20.0)
    semantic = min(10.0, max(0.0, cosine) * 16.0)
    return round(max(lexical, semantic), 2)


def _stacking(profile: dict, job_tokens: set[str]) -> float:
    groups = profile.get("skills") or []
    if not groups:
        return 0.0
    hit = 0
    for group in groups:
        blob = " ".join(group.get("items") or []).lower()
        if any(tok in blob for tok in job_tokens):
            hit += 1
    return round(min(10.0, (hit / min(len(groups), 5)) * 10.0), 2)


def decide(profile: dict, job: dict) -> dict[str, Any]:
    text = job_text(job)
    corpus = profile_corpus(profile)
    rate, cosine = overlap(text, corpus)
    skill = _skill_match(rate, cosine)
    annual, hourly = _pay(job)
    pay_score, pay_note = _pay_component(annual, hourly)
    local = is_local(profile, job)
    remote = is_remote_us(profile, job)
    if local:
        location_score = 10.0
    elif remote:
        location_score = 8.0
    else:
        location_score = 0.0

    description = job.get("description") or ""
    entry = 8.0
    triggers: list[str] = []
    if _triggered(description, r"bachelor'?s?(?:\s+degree)?\s+required|must have a bachelor"):
        entry = 4.0
        triggers.append("bachelor's degree strictly required")
    if re.search(r"entry[- ]level|will train|no experience required", description, re.I):
        entry = max(entry, 9.0)
    years_needed = [int(item) for item in YEARS_NEED.findall(description)]
    if any(year >= 3 for year in years_needed) and skill < 6:
        entry = min(entry, 4.0)
        triggers.append("3+ years in a skill the profile supports weakly")

    stacking = _stacking(profile, set(content_tokens(text)))
    components = {
        "skill_match": skill,
        "pay": pay_score,
        "location": location_score,
        "entry_accessibility": entry,
        "skill_stacking": stacking,
    }
    score = round(sum(components[name] * weight for name, weight in WEIGHTS.items()), 2)
    category = guess_category(profile, job)
    title = job.get("title") or ""
    excludes = _category(profile, category).get("exclude_keywords") or []
    # Also check every active category's excludes against the title.
    for item in profile.get("categories") or []:
        excludes = list(excludes) + list(item.get("exclude_keywords") or [])
    exclude_hit = ""
    for phrase in excludes:
        if phrase and phrase.lower() in title.lower():
            exclude_hit = phrase
            break

    reason = ""
    status = "manual_review"
    if job.get("operator_approved"):
        status = "to_apply"
        reason = "operator approved"
    elif not local and not remote:
        status = "skipped"
        reason = "not local and not US remote"
    elif exclude_hit:
        status = "skipped"
        reason = f"title matches exclude '{exclude_hit}'"
    elif _triggered(description, r"relocation required|must relocate"):
        status = "skipped"
        reason = "relocation required"
    elif _triggered(description, r"active\s+(security\s+)?clearance\s+required|clearance required"):
        status = "skipped"
        reason = "active clearance required"
    elif _below_floor(profile, annual, hourly):
        if category == "ai_remote" and skill >= 6.5:
            status = "manual_review"
            reason = "strong AI fit under the pay floor"
        else:
            status = "skipped"
            reason = "pay below floor"
    elif triggers:
        status = "manual_review"
        reason = "; ".join(triggers)
    elif score >= 7:
        status = "to_apply"
        reason = "score at least 7 and no hard stop"
    else:
        status = "manual_review"
        reason = "score under 7"
    if pay_note and status != "skipped":
        reason = f"{reason}; {pay_note}".strip("; ")

    return {
        "status": status,
        "score": score,
        "reason": reason,
        "category": category,
        "embedding_cosine": round(cosine, 4),
        "triggers": triggers,
        "components": components,
    }
