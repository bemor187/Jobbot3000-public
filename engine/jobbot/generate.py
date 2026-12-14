"""Build a tailored resume and cover letter from verified profile facts."""

from __future__ import annotations

import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import json
from datetime import date

from jobbot import CONTRACT_VERSION
from jobbot import ats
from jobbot.embed import content_tokens
from jobbot.honesty import NEGATION, banned_terms, check_banned, check_documents
from jobbot.match import _triggered, decide, is_local, is_remote_us

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
BLOCKED_HOSTS = {
    "api.openai.com",
    "api.anthropic.com",
    "generativelanguage.googleapis.com",
    "openrouter.ai",
    "api.groq.com",
}


def _score_text(text: str, job_tokens: set[str]) -> int:
    return sum(1 for tok in content_tokens(text) if tok in job_tokens)


def _claimable(text: str, profile: dict) -> bool:
    return not check_banned(text, banned_terms(profile))


def _format_when(value: str) -> str:
    if not value:
        return ""
    if value.lower() == "present":
        return "Present"
    parts = value.split("-")
    if len(parts) == 1:
        return parts[0]
    month = int(parts[1])
    if month < 1 or month > 12:
        return parts[0]
    return f"{MONTHS[month - 1]} {parts[0]}"


def _dates(role: dict) -> str:
    if role.get("omit_dates"):
        return "Dates not listed"
    start = _format_when(str(role.get("start") or ""))
    end = _format_when(str(role.get("end") or "")) or "Present"
    if not start:
        return ""
    return f"{start} - {end}"


def _contact(profile: dict) -> tuple[str, str]:
    identity = profile.get("identity") or {}
    address = identity.get("address") or {}
    location = profile.get("location") or {}
    city = address.get("city") or location.get("home_city") or ""
    region = address.get("region") or location.get("home_region") or ""
    place = ", ".join(bit for bit in (city, region) if bit)
    line = " | ".join(bit for bit in (place, identity.get("phone") or "", identity.get("email") or "") if bit)
    link = (identity.get("linkedin_url") or "").replace("https://", "").replace("http://", "")
    return line, link


def _gap(profile: dict, job: dict) -> str:
    text = f"{job.get('title') or ''} {job.get('description') or ''}"
    lowered = text.lower()
    found: list[str] = []
    for term in banned_terms(profile):
        if term.lower() in lowered and term.lower() not in {item.lower() for item in found}:
            found.append(term)
    # The job title is the role they are applying for, not a skill claim.
    sentence = ""
    if found:
        shown = found[:3]
        if len(shown) == 1:
            joined = shown[0]
        elif len(shown) == 2:
            joined = f"{shown[0]} or {shown[1]}"
        else:
            joined = ", ".join(shown[:-1]) + f", or {shown[-1]}"
        sentence = f"I have not done {joined} professionally."
    if _triggered(job.get("description") or "", r"bachelor'?s?(?:\s+degree)?\s+required|must have a bachelor"):
        sentence = (sentence + " I do not hold a bachelor's degree.").strip()
    return sentence


def _keyword_map(profile: dict, job: dict) -> list[dict]:
    description = job.get("description") or ""
    lines = [re.sub(r"^[\-\*\d\.\)\s]+", "", line).strip() for line in description.splitlines()]
    lines = [line for line in lines if len(line.split()) >= 4]
    if not lines:
        lines = [description[:240]] if description else []
    evidence_pool: list[str] = []
    for role in profile.get("experience") or []:
        evidence_pool.extend(role.get("bullets") or [])
    for group in profile.get("skills") or []:
        evidence_pool.extend(group.get("items") or [])
    mapped = []
    for line in lines[:8]:
        ranked = sorted(
            ((_score_text(item, set(content_tokens(line))), item) for item in evidence_pool),
            reverse=True,
        )
        top = [item for score, item in ranked if score > 0][:2]
        best = ranked[0][0] if ranked else 0
        if best >= 2:
            match = "strong"
        elif best >= 1:
            match = "partial"
        else:
            match = "none"
        mapped.append(
            {
                "requirement": line[:240],
                "match": match,
                "evidence": top,
                "note": "" if top else "no verified evidence",
            }
        )
    return mapped


def _ordered_roles(profile: dict, job_tokens: set[str]) -> list[dict]:
    scored = []
    for index, role in enumerate(profile.get("experience") or []):
        score = _score_text(" ".join(role.get("titles") or []), job_tokens) * 3
        score += sum(_score_text(bullet, job_tokens) for bullet in role.get("bullets") or [])
        scored.append((score, index, role))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [role for _, _, role in scored]


def _bullets_for(role: dict, job_tokens: set[str], profile: dict) -> list[str]:
    usable = [bullet for bullet in role.get("bullets") or [] if _claimable(bullet, profile)]
    ranked = sorted(((_score_text(bullet, job_tokens), index, bullet) for index, bullet in enumerate(usable)))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    picked = [bullet for score, _, bullet in ranked if score > 0][:5]
    if len(picked) < min(3, len(usable)):
        for bullet in usable:
            if bullet not in picked:
                picked.append(bullet)
            if len(picked) >= min(3, len(usable)):
                break
    return picked[:6]


def _skills(profile: dict, job_tokens: set[str]) -> list[str]:
    lines = []
    for group in profile.get("skills") or []:
        ranked = []
        for item in group.get("items") or []:
            if not _claimable(item, profile):
                continue
            ranked.append((_score_text(item, job_tokens), item))
        ranked.sort(key=lambda pair: (-pair[0], pair[1]))
        chosen = [item for score, item in ranked if score > 0][:5]
        if chosen:
            lines.append(f"**{group.get('group')}:** " + ", ".join(chosen))
    if not lines:
        for group in (profile.get("skills") or [])[:4]:
            items = [item for item in group.get("items") or [] if _claimable(item, profile)][:4]
            if items:
                lines.append(f"**{group.get('group')}:** " + ", ".join(items))
    return lines[:7]


def _education(profile: dict) -> list[str]:
    lines = []
    for school in profile.get("education") or []:
        credential = school.get("credential") or ""
        field = school.get("field") or ""
        institution = school.get("institution") or ""
        years = ""
        if school.get("start_year") and school.get("end_year"):
            years = f", {school['start_year']}-{school['end_year']}"
        degree = "" if school.get("degree_awarded") else " (no degree)"
        if field:
            lines.append(f"{credential}, {field} - {institution}{years}{degree}")
        else:
            lines.append(f"{credential} - {institution}{years}{degree}".replace("  ", " "))
    return lines


def _strengths(profile: dict, job_tokens: set[str]) -> str:
    found = []
    for group in profile.get("skills") or []:
        for item in group.get("items") or []:
            if _score_text(item, job_tokens) > 0 and _claimable(item, profile):
                found.append(item)
    if not found:
        for role in profile.get("experience") or []:
            found.extend(role.get("titles") or [])
            break
    unique = []
    for item in found:
        if item not in unique:
            unique.append(item)
    return ", ".join(unique[:3]) or "verified experience"


# Citizenship, work authorization, veteran status and EEO answers are sensitive (issue 172).
SENSITIVE_ANSWER = re.compile(r"eeo|veteran|sponsor|citizen|authori[sz]|race|ethnic|gender|disab", re.IGNORECASE)


def shares_sensitive(profile: dict) -> bool:
    """True only when the person ticked the optional consent to use their sensitive answers."""
    return (profile.get("work_authorization") or {}).get("share_sensitive") is True


def _work_auth(profile: dict) -> dict:
    """Work-authorization answers, with the sensitive ones hidden unless the person agreed to share them."""
    auth = dict(profile.get("work_authorization") or {})
    if not shares_sensitive(profile):
        for key in ("us_citizen", "authorized_to_work_us", "sponsorship_needed", "veteran", "eeo"):
            auth.pop(key, None)
    return auth


def render_resume(profile: dict, job: dict) -> str:
    identity = profile.get("identity") or {}
    job_tokens = set(content_tokens(f"{job.get('title') or ''} {job.get('description') or ''}"))
    contact, link = _contact(profile)
    auth = _work_auth(profile)
    qualifiers = []
    if auth.get("us_citizen"):
        qualifiers.append("US citizen")
    if auth.get("drivers_license"):
        qualifiers.append("Valid driver's license")
    if is_remote_us(profile, job):
        qualifiers.append("Remote (United States)")
    elif job.get("location"):
        qualifiers.append(str(job["location"]))
    second = " | ".join(bit for bit in (link, *qualifiers) if bit)
    roles = _ordered_roles(profile, job_tokens)
    featured = []
    earlier = []
    for role in roles:
        bullets = _bullets_for(role, job_tokens, profile)
        if not bullets:
            continue
        if len(featured) < 3:
            featured.append((role, bullets))
        else:
            earlier.append(role)
    gap = _gap(profile, job)
    lead_bits = []
    if featured:
        lead_bits.append(featured[0][1][0])
        employer = featured[0][0].get("employer")
        dates = _dates(featured[0][0])
        if employer:
            lead_bits.append(f"That work is from {employer} ({dates})." if dates else f"That work is from {employer}.")
    if gap:
        lead_bits.append(gap)
    if auth.get("us_citizen"):
        lead_bits.append("US citizen and authorized to work in the United States.")
    summary = " ".join(lead_bits).strip()
    lines = [
        f"# {identity.get('full_name') or 'Candidate'}",
        "",
        contact,
        second,
        "",
        f"## {job.get('title') or 'Role'} - {_strengths(profile, job_tokens)}",
        "",
        "### Professional summary",
        "",
        summary or "No confirmed summary yet.",
        "",
        "### Experience",
        "",
    ]
    if not featured:
        lines.append("No confirmed experience is on the profile yet.")
        lines.append("")
    for role, bullets in featured:
        titles = ", ".join(role.get("titles") or [])
        lines.append(f"#### {titles}, {role.get('employer')}")
        meta = " | ".join(bit for bit in (role.get("location") or "", _dates(role)) if bit)
        if meta:
            lines.append(meta)
        lines.append("")
        for bullet in bullets:
            lines.append(f"- {bullet}")
        lines.append("")
    if earlier:
        bits = []
        for role in earlier:
            titles = ", ".join(role.get("titles") or ["Role"])
            when = _dates(role)
            bits.append(f"{titles}, {role.get('employer')} ({when})" if when else f"{titles}, {role.get('employer')}")
        lines.append("Earlier: " + "; ".join(bits))
        lines.append("")
    skill_lines = _skills(profile, job_tokens)
    if skill_lines:
        lines.append("### Skills")
        lines.append("")
        lines.extend(f"- {line}" for line in skill_lines)
        lines.append("")
    school_lines = _education(profile)
    if school_lines:
        lines.append("### Education")
        lines.append("")
        lines.extend(f"- {line}" for line in school_lines)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _as_i(bullet: str) -> str:
    text = bullet.strip().rstrip(".")
    if text.lower().startswith("i "):
        return text + "."
    return "I " + text[0].lower() + text[1:] + "."


def render_letter(profile: dict, job: dict) -> str:
    identity = profile.get("identity") or {}
    name = identity.get("full_name") or "Candidate"
    contact, link = _contact(profile)
    auth = _work_auth(profile)
    location = profile.get("location") or {}
    city = (identity.get("address") or {}).get("city") or location.get("home_city") or ""
    region = (identity.get("address") or {}).get("region") or location.get("home_region") or ""
    place = ", ".join(bit for bit in (city, region) if bit)
    if is_remote_us(profile, job):
        fit = "I am set up for remote work in the United States."
    elif is_local(profile, job):
        fit = f"I live in {place}, and this location is in my local area." if place else "This location is in my local area."
    else:
        fit = "I am applying because the work matches verified experience."
    rights = ""
    if auth.get("us_citizen") and auth.get("authorized_to_work_us"):
        rights = "I am a US citizen and authorized to work in the United States."
    company = job.get("company") or "your team"
    title = job.get("title") or "the open role"
    gap = _gap(profile, job)
    job_tokens = set(content_tokens(f"{title} {job.get('description') or ''}"))
    proofs = []
    for role in _ordered_roles(profile, job_tokens):
        for bullet in _bullets_for(role, job_tokens, profile)[:2]:
            proofs.append(_as_i(bullet))
            if len(proofs) >= 2:
                break
        if len(proofs) >= 2:
            break
    today = date.today().strftime("%B %d, %Y").replace(" 0", " ")
    # A gap gets its own paragraph before the proof. Without one, the proof stands alone:
    # it used to be shown twice, once as the first proof and again with the second (issue 129).
    if gap:
        body = [gap, " ".join(proofs) if proofs else "I will not add experience that is not on my profile."]
    else:
        body = [" ".join(proofs) if proofs else "The profile's verified work is what I am offering."]
    closing = "I learn new workflows by doing the work. Thank you for considering me."
    if gap:
        closing = "I learn new workflows quickly and would put in the time to get up to speed. Thank you for considering me."
    lines = [
        today,
        "",
        "Dear Hiring Team,",
        "",
        f"I'm applying for the {title} role at {company}. {fit} {rights}".strip(),
        "",
        *[line for paragraph in body for line in (paragraph, "")],
        closing,
        "",
        "Sincerely,",
        name,
        contact,
        link,
    ]
    return "\n".join(lines).rstrip() + "\n"


def render_notes(profile: dict, job: dict, decision: dict, keyword_map: list[dict], gap: str) -> str:
    answers = profile.get("form_answers") or {}
    held_back = []
    if not shares_sensitive(profile):
        held_back = [key for key in answers if SENSITIVE_ANSWER.search(key)]
        answers = {key: value for key, value in answers.items() if key not in held_back}
    answer_lines = [f"- {key}: {value}" for key, value in answers.items()]
    if held_back:
        answer_lines.append(
            "- Citizenship, work-authorization, veteran and EEO answers are left out because you have not chosen to share them."
        )
    gaps = [
        f"- Do not treat this posting line as experience: {item['requirement']}"
        for item in keyword_map
        if item["match"] == "none"
    ]
    rules = profile.get("honesty", {}).get("rules") or []
    lines = [
        f"# Notes for {job.get('title') or 'role'} at {job.get('company') or 'unknown company'}",
        "",
        "Do not submit this packet automatically. Indeed and LinkedIn stay manual.",
        "",
        f"- URL: {job.get('url') or '(none)'}",
        f"- Decision: {decision.get('status')} (score {decision.get('score')}, {decision.get('category')})",
        f"- Reason: {decision.get('reason')}",
        f"- Pay check: {decision.get('components', {}).get('pay')}",
        f"- Location check: {decision.get('components', {}).get('location')}",
        "",
        "## Gaps",
        "",
        gap or "No banned term from the posting needs a disclosure sentence.",
        "",
    ]
    if gaps:
        lines.extend(gaps)
        lines.append("")
    lines.append("## Form answers on file")
    lines.append("")
    lines.extend(answer_lines or ["- None stored."])
    lines.append("")
    lines.append("## Rules")
    lines.append("")
    lines.extend(f"- {rule}" for rule in rules)
    lines.append("")
    return "\n".join(lines)


def _empty_documents(job: dict) -> dict:
    return {
        "resume_markdown": "",
        "cover_letter_markdown": "",
        "notes_markdown": "",
        "resume_pdf_name": pdf_name(job, "resume", "Candidate"),
        "cover_letter_pdf_name": pdf_name(job, "letter", "Candidate"),
    }


def pdf_name(job: dict, kind: str, full_name: str) -> str:
    person = re.sub(r"[^A-Za-z0-9]+", "_", full_name).strip("_") or "Candidate"
    company = re.sub(r"[^A-Za-z0-9]+", "", job.get("company") or "Company")
    role = re.sub(r"[^A-Za-z0-9]+", "", job.get("title") or "Role")
    label = "Resume" if kind == "resume" else "Cover_Letter"
    return f"{person}_{label}_{company}{role}.pdf"


def template_packet(profile: dict, job: dict, decision: dict) -> dict:
    keyword_map = _keyword_map(profile, job)
    resume = render_resume(profile, job)
    letter = render_letter(profile, job)
    notes = render_notes(profile, job, decision, keyword_map, _gap(profile, job))
    name = (profile.get("identity") or {}).get("full_name") or "Candidate"
    return {
        "keyword_map": keyword_map,
        "documents": {
            "resume_markdown": resume,
            "cover_letter_markdown": letter,
            "notes_markdown": notes,
            "resume_pdf_name": pdf_name(job, "resume", name),
            "cover_letter_pdf_name": pdf_name(job, "letter", name),
        },
    }


MODEL_APIS = ("ollama", "openai")


def model_api() -> str | None:
    """Which local server protocol to speak. None when JOBBOT_MODEL_API is not a known value."""
    value = (os.environ.get("JOBBOT_MODEL_API", "ollama").strip() or "ollama").lower()
    return value if value in MODEL_APIS else None


def _default_url(api: str) -> str:
    return "http://127.0.0.1:8080" if api == "openai" else "http://127.0.0.1:11434"


def ollama_url() -> str | None:
    """Base URL of the local model server, or None when the model path is off.

    The name stays for older callers. It serves both protocols in MODEL_APIS.
    """
    api = model_api()
    if api is None:
        return None
    base = os.environ.get("JOBBOT_OLLAMA_URL", _default_url(api)).strip().rstrip("/")
    if api == "openai" and base.endswith("/v1"):
        base = base[: -len("/v1")]
    host = urllib.parse.urlparse(base).hostname or ""
    if host in BLOCKED_HOSTS:
        return None
    allow_remote = os.environ.get("JOBBOT_ALLOW_REMOTE_OLLAMA") == "1"
    if host not in {"127.0.0.1", "localhost", "::1"} and not allow_remote:
        return None
    return base


def _model_headers() -> dict:
    """An Authorization header when JOBBOT_MODEL_API_KEY is set, for a server that asks for a token (LM Studio with authentication on)."""
    key = os.environ.get("JOBBOT_MODEL_API_KEY", "").strip()
    return {"Authorization": f"Bearer {key}"} if key else {}


def _get(url: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers=_model_headers())


def _models_path(api: str) -> str:
    return "/v1/models" if api == "openai" else "/api/tags"


def ollama_up() -> bool:
    base = ollama_url()
    api = model_api()
    if not base or api is None:
        return False
    try:
        with urllib.request.urlopen(_get(base + _models_path(api)), timeout=1.2) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _listed_models(payload: object, api: str) -> list[str]:
    """Model names from /api/tags (Ollama) or /v1/models (OpenAI style)."""
    if not isinstance(payload, dict):
        return []
    listed = payload.get("data" if api == "openai" else "models")
    key = "id" if api == "openai" else "name"
    return [
        item[key]
        for item in (listed if isinstance(listed, list) else [])
        if isinstance(item, dict) and isinstance(item.get(key), str) and item[key].strip()
    ]


def list_models(base: str, api: str) -> list[str] | None:
    """Model names the server lists, or None when the list can't be read."""
    try:
        with urllib.request.urlopen(_get(base + _models_path(api)), timeout=1.2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return _listed_models(payload, api)


def _first_model(base: str, api: str) -> str | None:
    names = list_models(base, api)
    return names[0] if names else None


def _json_schema_format(keys: tuple[str, ...]) -> dict:
    """An OpenAI-style response_format that asks for one object of string fields.

    Without it, small models such as llama-3.1-8b-instruct in LM Studio write the whole
    resume and letter out as prose first and then again as JSON, which doubles the time.
    LM Studio refuses {"type": "json_object"}, so a schema is sent.
    """
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "reply",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {key: {"type": "string"} for key in keys},
                "required": list(keys),
                "additionalProperties": False,
            },
        },
    }


def _request_body(
    api: str, model: str, prompt: str, json_mode: bool = True, keys: tuple[str, ...] = ()
) -> tuple[str, bytes]:
    if api == "openai":
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "temperature": 0.2,
        }
        if json_mode and keys:
            payload["response_format"] = _json_schema_format(keys)
        return "/v1/chat/completions", json.dumps(payload).encode("utf-8")
    payload = {"model": model, "prompt": prompt, "stream": False}
    if json_mode:
        payload["format"] = "json"
    return "/api/generate", json.dumps(payload).encode("utf-8")


def _reply_text(raw: object, api: str) -> str | None:
    """The model's text from a generate reply, or None when the reply has another shape."""
    if not isinstance(raw, dict):
        return None
    if api == "openai":
        choices = raw.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return None
        message = choices[0].get("message")
        text = message.get("content") if isinstance(message, dict) else None
    else:
        text = raw.get("response")
    return text if isinstance(text, str) else None


_FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*?)\n?[ \t]*```", re.DOTALL | re.IGNORECASE)


def _json_object(text: str) -> dict | None:
    """The JSON object in a model reply, or None when there is none.

    Small local models often put a sentence before the JSON, wrap it in a ```json block,
    or leave raw line breaks inside the markdown strings. All three are read here.
    """
    candidates = []
    fenced = _FENCE.search(text)
    if fenced:
        candidates.append(fenced.group(1))
    candidates.append(text)
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate, strict=False)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


DEFAULT_MODEL_TIMEOUT_SECONDS = 120


def model_timeout_seconds() -> int:
    """How long one model rewrite may take. A larger model on a slower machine may need more."""
    raw = os.environ.get("JOBBOT_MODEL_TIMEOUT_SECONDS", "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    return value if value >= 1 else DEFAULT_MODEL_TIMEOUT_SECONDS


def _note(notes: dict | None, problem: str) -> None:
    if notes is not None:
        notes["problem"] = problem


def _model_reply(
    prompt: str, json_mode: bool = True, notes: dict | None = None, keys: tuple[str, ...] = ()
) -> tuple[str, str] | None:
    """Send one prompt to the local model. Return (text, model name), or None when it can't be used.

    When notes is a dict, it gets "problem" on failure and "reply" with the model's raw text,
    for model-check. Callers that serve real profiles pass nothing, so no reply is kept.
    keys names the string fields the JSON reply must have. On the OpenAI protocol they are
    sent as a response schema; a server that refuses the schema (HTTP 400 or 422) is asked
    once more without it.
    """
    base = ollama_url()
    api = model_api()
    if not base or api is None or not ollama_up():
        _note(notes, "the model server did not answer")
        return None
    model = os.environ.get("JOBBOT_OLLAMA_MODEL", "").strip() or _first_model(base, api)
    if not model:
        _note(notes, "no model to use: none is listed and JOBBOT_OLLAMA_MODEL is not set")
        return None
    raw = _post_model(base, api, model, prompt, json_mode, notes, keys)
    if raw is None:
        return None
    reply = _reply_text(raw, api)
    if reply is None:
        _note(notes, "the server's answer had no reply text where the protocol puts it")
        return None
    if notes is not None:
        notes["reply"] = reply
    return reply, model


def _post_model(
    base: str, api: str, model: str, prompt: str, json_mode: bool, notes: dict | None, keys: tuple[str, ...]
) -> object | None:
    """POST one prompt and return the decoded answer, or None with notes["problem"] set."""
    schema = api == "openai" and json_mode and bool(keys)
    path, body = _request_body(api, model, prompt, json_mode, keys)
    request = urllib.request.Request(
        base + path,
        data=body,
        headers={"Content-Type": "application/json", **_model_headers()},
    )
    try:
        with urllib.request.urlopen(request, timeout=model_timeout_seconds()) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if schema and error.code in (400, 422):
            return _post_model(base, api, model, prompt, json_mode, notes, ())
        try:
            detail = error.read(400).decode("utf-8", "replace").strip()
        except OSError:
            detail = ""
        _note(notes, f"the server answered HTTP {error.code}" + (f": {detail}" if detail else ""))
        return None
    except TimeoutError:
        _note(notes, f"no answer within {model_timeout_seconds()}s (JOBBOT_MODEL_TIMEOUT_SECONDS)")
        return None
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            _note(notes, f"no answer within {model_timeout_seconds()}s (JOBBOT_MODEL_TIMEOUT_SECONDS)")
        else:
            _note(notes, f"the request failed: {error.reason}")
        return None
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        _note(notes, f"the server's answer could not be read: {type(error).__name__}")
        return None


POSTING_TRIM_CHARS = 1500
POSTING_KEEP = re.compile(
    r"responsib|requirement|qualif|duties|what you|you will|skills|experience|must have|nice to have|"
    r"preferred|the role|position|summary|about the (?:role|job|position)|pay|salary|compensation|schedule|hours",
    re.I,
)
POSTING_DROP = re.compile(
    r"about (?:us|the company|our)|^about\b|benefit|perks|why you|why work|equal opportunity|\beeo\b|"
    r"commitment|culture|mission|diversity|accommodation|disclaimer|who we are|our story|our values|safety",
    re.I,
)


def _posting_heading(line: str) -> bool:
    """A short line that names a section: '## Benefits', 'Requirements:', 'Why You'll Love Working Here'."""
    text = line.strip().lstrip("#").strip()
    if not text or text.startswith(("-", "*", "\u2022")) or len(text.split()) > 6:
        return False
    return text.endswith(":") or line.lstrip().startswith("#") or not text.rstrip(":").endswith((".", "!", "?", ","))


def core_posting(description: str, limit: int = POSTING_TRIM_CHARS) -> str:
    """The parts of a long posting the rewrite needs (issue 139). Short postings pass unchanged.

    Sections whose heading marks them as boilerplate (about us, benefits, culture, safety, EEO)
    are dropped. A section with a role heading (responsibilities, requirements, pay) or none
    is kept. What is left is cut at a line boundary near the limit. Only the prompt uses this;
    the honesty check, the gap sentence and the keyword map read the whole posting.
    """
    text = (description or "").strip()
    if len(text) <= limit:
        return text
    kept: list[str] = []
    keeping = True
    for line in text.splitlines():
        if _posting_heading(line):
            heading = line.strip().lstrip("#").strip()
            keeping = bool(POSTING_KEEP.search(heading)) or not POSTING_DROP.search(heading)
        if keeping and line.strip():
            kept.append(line.rstrip())
    out: list[str] = []
    size = 0
    for line in kept:
        if size + len(line) + 1 > limit and out:
            break
        out.append(line)
        size += len(line) + 1
    return "\n".join(out)


CONTACT_LINE = re.compile(
    r"[\w.+-]+@[\w-]+\.|\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b|https?://|www\.|linkedin\.com|"
    r"\{\{[A-Z_]+\}\}|\[(?:PHONE|EMAIL|ADDRESS|STREET[ _]ADDRESS|ZIP|LINKEDIN)\]",
    re.I,
)


def _split_header(resume: str) -> tuple[str, str]:
    """The name and contact lines (everything before the first '## ' heading), and the rest."""
    lines = resume.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("## "):
            return "\n".join(lines[:index]).rstrip(), "\n".join(lines[index:])
    return "", resume


def _without_contact(text: str) -> str:
    kept = [line for line in text.splitlines() if not CONTACT_LINE.search(line)]
    return "\n".join(kept).strip()


def _with_profile_contact(resume: str, letter: str, header: str) -> tuple[str, str]:
    """Put the profile's own name and contact lines back. The model never sees or writes them.

    Small models fill {{PHONE}} and {{EMAIL}} with made-up ones (issue 124), so the header
    is held back from the prompt, and any contact line the model writes is dropped.
    """
    if not header:
        return resume, letter
    _model_header, body = _split_header(resume)
    body = _without_contact(body if body.strip() else resume)
    lines = [line for line in header.splitlines() if line.strip() and not line.startswith("#")]
    # The letter signs off like the template: the first contact line, then links only.
    signature = lines[:1] + [
        " | ".join(part.strip() for part in line.split("|") if CONTACT_LINE.search(part)) for line in lines[1:]
    ]
    contact = "\n".join(line for line in signature if line)
    return f"{header}\n\n{body}\n", f"{_without_contact(letter)}\n{contact}\n"


EDUCATION_HEADING = re.compile(r"^(#{1,6})\s*(?:education|schooling|training and education)\b", re.I)
SCHOOLING = re.compile(r"\b(?:coursework|diploma|degree|college|university|high school|ged|bachelor|master'?s|associate'?s)\b", re.I)


def _split_education(resume: str) -> tuple[str, str]:
    """The resume without its Education section(s), and the first such section."""
    kept: list[str] = []
    section: list[str] = []
    level = 0
    for line in resume.splitlines():
        heading = re.match(r"^(#{1,6})\s", line)
        found = EDUCATION_HEADING.match(line)
        if found:
            level = len(found.group(1))
            if not section:
                section.append(line)
            continue
        if level and heading and len(heading.group(1)) <= level:
            level = 0
        if level:
            if section:
                section.append(line)
        else:
            kept.append(line)
    return "\n".join(kept).rstrip(), "\n".join(section).strip()


def _names_schooling(text: str, schools: list[str]) -> bool:
    """True for a claim about schooling. A negated one ("I do not hold a bachelor's degree") is
    a gap the template states on purpose, so it is kept."""
    lowered = text.lower()
    if NEGATION.search(text):
        return False
    return bool(SCHOOLING.search(text)) or any(school in lowered for school in schools)


def _with_profile_education(resume: str, letter: str, education: str, profile: dict) -> tuple[str, str]:
    """Put the template's Education section back. The model never words schooling (issue 144).

    Live, llama-3.1-8b rewrote "College Coursework ... (no degree)" as "completed coursework at
    Coastal Institute of Design", and the honesty check refused the draft. So the section
    is held back from the prompt, the model's own is removed, and any resume line or letter
    sentence about schooling is dropped.
    """
    schools = [
        str(item.get("institution") or "").strip().lower()
        for item in profile.get("education") or []
        if len(str(item.get("institution") or "").strip()) >= 3
    ]
    body, _model_section = _split_education(resume)
    lines = [line for line in body.splitlines() if HEADING_LINE.match(line) or not _names_schooling(line, schools)]
    resume = "\n".join(lines).rstrip() + "\n"
    if education:
        resume = resume.rstrip("\n") + "\n\n" + education + "\n"
    paragraphs = []
    for paragraph in letter.split("\n\n"):
        if "\n" in paragraph.strip():
            # Sign-off and contact lines: keep as they are.
            paragraphs.append(paragraph)
            continue
        sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
        kept = " ".join(item for item in sentences if item and not _names_schooling(item, schools))
        if kept:
            paragraphs.append(kept)
    return resume, "\n\n".join(paragraphs).rstrip() + "\n"


HEADING_LINE = re.compile(r"^#{1,6}\s")


def _ollama_draft(
    profile: dict, job: dict, fallback_resume: str, notes: dict | None = None
) -> tuple[str, str, str] | None:
    """Ask the local model to rephrase. Return None when it should not be used.

    notes works as in _model_reply. Only model-check and the live test pass it.
    """
    rules = " ".join((profile.get("honesty") or {}).get("rules") or [])
    header, body = _split_header(fallback_resume)
    body, education = _split_education(body)
    name = ((profile.get("identity") or {}).get("full_name") or "").strip()
    prompt = (
        "You tailor a resume and cover letter from VERIFIED CONTENT ONLY. "
        "Never invent employers, dates, metrics, titles, or skills. "
        "You may reorder and rephrase the draft. Keep every fact traceable to the draft. "
        "If the draft states a gap, keep the gap. Do not open the letter with "
        "'I am writing to express my interest'. Write no name, phone, email, address, or links "
        "at the top of the resume or the end of the letter: they are added afterwards. "
        "Write no education section and do not mention schooling in the letter: the education "
        "section is added afterwards. "
        f"End the letter with 'Sincerely,' and the name {name}. Return JSON with keys "
        "resume_markdown and cover_letter_markdown.\n"
        f"RULES: {rules}\n"
        f"JOB TITLE: {job.get('title')}\nJOB DESCRIPTION:\n{core_posting(job.get('description') or '')}\n"
        f"DRAFT RESUME:\n{body}"
    )
    answered = _model_reply(
        prompt, json_mode=True, notes=notes, keys=("resume_markdown", "cover_letter_markdown")
    )
    if answered is None:
        return None
    reply, model = answered
    parsed = _json_object(reply)
    if parsed is None:
        _note(notes, "the reply has no JSON object in it")
        return None
    resume = parsed.get("resume_markdown")
    letter = parsed.get("cover_letter_markdown")
    if not isinstance(resume, str) or not isinstance(letter, str):
        keys = ", ".join(sorted(str(key) for key in parsed)[:10]) or "none"
        _note(notes, f"the JSON lacks text in resume_markdown and cover_letter_markdown (its keys: {keys})")
        return None
    if not resume.strip() or not letter.strip():
        _note(notes, "the resume or the letter in the reply is empty")
        return None
    resume, letter = _with_profile_contact(resume, letter, header)
    resume, letter = _with_profile_education(resume, letter, education, profile)
    return resume, letter, model


REFUSED_NOTE_LINES = 8


def _refused_note(violations: list[str]) -> str:
    """Tell the user why the model's draft was not used. Only the notes carry this."""
    lines = [f"- {item}" for item in violations[:REFUSED_NOTE_LINES]]
    if len(violations) > REFUSED_NOTE_LINES:
        lines.append(f"- and {len(violations) - REFUSED_NOTE_LINES} more")
    return (
        "## Model draft refused\n\n"
        "The local model's draft failed the honesty check, so this packet uses the verified template.\n\n"
        + "\n".join(lines)
        + "\n"
    )


PAID_TIERS = {"self_serve", "premium"}
FREE_WAITED_NOTE = (
    "The free tier used the verified template because paid work was using the local model. "
    "Try again later for a model rewrite."
)


class ModelGate:
    """One local model call at a time. Paid callers go before free callers who are waiting."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._busy = False
        self._paid_waiting = 0

    def acquire(self, paid: bool, timeout: float) -> bool:
        with self._cond:
            if paid:
                self._paid_waiting += 1
                try:
                    while self._busy:
                        self._cond.wait()
                finally:
                    self._paid_waiting -= 1
                self._busy = True
                return True
            deadline = time.monotonic() + max(0.0, timeout)
            while self._busy or self._paid_waiting:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)
            self._busy = True
            return True

    def release(self) -> None:
        with self._cond:
            self._busy = False
            self._cond.notify_all()


MODEL_GATE = ModelGate()


def free_wait_seconds() -> float:
    try:
        return max(0.0, float(os.environ.get("JOBBOT_FREE_WAIT_SECONDS", "30")))
    except ValueError:
        return 30.0


def _gated_draft(profile: dict, job: dict, fallback_resume: str, tier: str | None) -> tuple[tuple[str, str, str] | None, bool]:
    """Return (draft, waited_out). A free caller that waits too long gets (None, True)."""
    if not ollama_url() or not ollama_up():
        return None, False
    paid = tier is None or tier in PAID_TIERS
    if not MODEL_GATE.acquire(paid, free_wait_seconds()):
        return None, True
    try:
        return _ollama_draft(profile, job, fallback_resume), False
    finally:
        MODEL_GATE.release()


def build_packet(profile: dict, job: dict, use_ollama: bool = True, tier: str | None = None) -> dict:
    """tier None means an operator or CLI call, which is treated as paid work."""
    decision = decide(profile, job)
    if decision["status"] == "skipped":
        return {
            "contract_version": CONTRACT_VERSION,
            "generator": "template",
            "model": None,
            "ollama_rejected": False,
            "honesty": {"passed": True, "violations": []},
            "keyword_map": [],
            "decision": decision,
            "documents": {
                "resume_markdown": "",
                "cover_letter_markdown": "",
                "notes_markdown": (
                    f"Skipped: {decision['reason']}. No resume was generated, and nothing was submitted.\n"
                ),
                "resume_pdf_name": "",
                "cover_letter_pdf_name": "",
            },
        }
    drafted = template_packet(profile, job, decision)
    generator = "template"
    model = None
    rejected = False
    refused: list[str] = []
    documents = drafted["documents"]
    if use_ollama:
        rewritten, waited_out = _gated_draft(profile, job, documents["resume_markdown"], tier)
        if waited_out:
            documents = dict(documents)
            documents["notes_markdown"] = documents["notes_markdown"].rstrip("\n") + "\n\n" + FREE_WAITED_NOTE + "\n"
        if rewritten:
            resume, letter, model_name = rewritten
            violations = check_documents(resume, letter, documents["notes_markdown"], profile, job)
            if violations:
                rejected = True
                refused = violations
                model = None
            else:
                documents = dict(documents)
                documents["resume_markdown"] = resume if resume.endswith("\n") else resume + "\n"
                documents["cover_letter_markdown"] = letter if letter.endswith("\n") else letter + "\n"
                generator = "ollama"
                model = model_name
    violations = check_documents(
        documents["resume_markdown"],
        documents["cover_letter_markdown"],
        documents["notes_markdown"],
        profile,
        job,
    )
    if violations:
        raise RuntimeError("template failed the honesty check: " + "; ".join(violations[:6]))
    if documents["resume_markdown"]:
        # Added after the check above, like the refusal note. It names only profile terms.
        section = ats.notes_section(
            ats.coverage(profile, job, documents["resume_markdown"], documents["cover_letter_markdown"])
        )
        if section:
            documents = dict(documents)
            documents["notes_markdown"] = documents["notes_markdown"].rstrip("\n") + "\n\n" + section
    if refused:
        # Added after the check above: these lines quote what the model made up.
        documents = dict(documents)
        documents["notes_markdown"] = documents["notes_markdown"].rstrip("\n") + "\n\n" + _refused_note(refused)
    return {
        "contract_version": CONTRACT_VERSION,
        "generator": generator,
        "model": model,
        "ollama_rejected": rejected,
        "honesty": {"passed": True, "violations": []},
        "keyword_map": drafted["keyword_map"],
        "decision": decision,
        "documents": documents,
    }


MAX_MODEL_ANSWER_CHARS = 700
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_NAME = re.compile(r"\b[A-Z][A-Za-z0-9&+-]*\.?")
_COMMON_CAPITALS = {"I", "I'm", "I've"}


def check_answer(answer: str, sources: list[str], profile: dict) -> list[str]:
    """Problems with a model's answer. Every number must come from the profile lines it was given."""
    violations = check_banned(answer, banned_terms(profile))
    allowed = set(_NUMBER.findall("\n".join(sources)))
    for number in _NUMBER.findall(answer):
        if number not in allowed:
            violations.append(f"number not in the profile lines: {number}")
    known = "\n".join(sources).lower()
    for found in _NAME.finditer(answer):
        word = found.group(0).rstrip(".")
        before = answer[: found.start()].rstrip()
        if not before or before.endswith((".", "!", "?", ":")):
            continue  # first word of a sentence
        if word.lower() in known or word in _COMMON_CAPITALS:
            continue
        violations.append(f"name not in the profile lines: {word}")
    if len(answer) > MAX_MODEL_ANSWER_CHARS:
        violations.append("answer is too long")
    return violations


def _model_answer(question: str, sources: list[str], tier: str | None) -> tuple[tuple[str, str] | None, bool]:
    """Return ((answer, model) or None, waited_out). Uses the same one-at-a-time gate as packets."""
    if not ollama_url() or not ollama_up():
        return None, False
    prompt = (
        "Answer the question in one to three plain sentences using ONLY the profile lines below. "
        "Do not add employers, dates, numbers, titles, tools, or skills that are not in the lines. "
        "If the lines do not answer it, say the profile does not say. "
        "Return JSON with one key, answer.\n"
        f"QUESTION: {question}\nPROFILE LINES:\n" + "\n".join(f"- {line}" for line in sources)
    )
    paid = tier is None or tier in PAID_TIERS
    if not MODEL_GATE.acquire(paid, free_wait_seconds()):
        return None, True
    try:
        answered = _model_reply(prompt, json_mode=True, keys=("answer",))
    finally:
        MODEL_GATE.release()
    if answered is None:
        return None, False
    reply, model = answered
    parsed = _json_object(reply)
    text = parsed.get("answer") if parsed is not None else None
    if not isinstance(text, str) or not text.strip():
        return None, False
    return (text.strip(), model), False


def answer_question(profile: dict, question: str, use_model: bool = False, tier: str | None = None) -> dict:
    """Answer from profile bullets and skills. Refuse to guess.

    With use_model, the local model may phrase the answer from the same lines. Its answer is
    checked, and the profile-only answer is kept when the check fails or the model can't be used.
    """
    result = _profile_answer(profile, question)
    if not use_model or not result["sources"]:
        return result
    drafted, _waited = _model_answer(question, result["sources"], tier)
    if drafted is None:
        return result
    text, model = drafted
    if check_answer(text, result["sources"], profile):
        return {**result, "model_rejected": True}
    return {"answer": text, "sources": result["sources"], "generator": "model", "model": model}


def _profile_answer(profile: dict, question: str) -> dict:
    """Answer from profile bullets and skills. Refuse to guess."""
    wanted = set(content_tokens(question))
    sources: list[str] = []
    for role in profile.get("experience") or []:
        for bullet in role.get("bullets") or []:
            if _score_text(bullet, wanted):
                sources.append(f"{role.get('employer')}: {bullet}")
    for group in profile.get("skills") or []:
        for item in group.get("items") or []:
            if _score_text(item, wanted):
                sources.append(f"{group.get('group')}: {item}")
    if not sources:
        return {
            "answer": "The profile does not say. I will not guess.",
            "sources": [],
            "generator": "profile",
        }
    shown = sources[:5]
    return {
        "answer": "From the profile only:\n" + "\n".join(f"- {line}" for line in shown),
        "sources": shown,
        "generator": "profile",
    }
