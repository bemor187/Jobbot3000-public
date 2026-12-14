"""Deterministic checks. A packet that fails is not returned."""

from __future__ import annotations

import re

SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
NEGATION = re.compile(
    r"\b(not|no|don't|dont|do not|doesn't|does not|haven't|have not|hasn't|"
    r"has not|without|never|lack|lacks|lacking|none|entry[- ]level|unfamiliar|"
    r"willing to obtain|preferred)\b",
    re.I,
)


def _pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term.strip()).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.I)


def negated(text: str, start: int, end: int) -> bool:
    window = text[max(0, start - 90) : min(len(text), end + 24)]
    return bool(NEGATION.search(window))


def banned_terms(profile: dict) -> list[str]:
    honesty = profile.get("honesty") or {}
    terms: list[str] = []
    for key in ("never_claim", "not_held", "needs_confirmation"):
        for term in honesty.get(key) or []:
            cleaned = str(term).strip()
            if len(cleaned) >= 2 and cleaned not in terms:
                terms.append(cleaned)
    return terms


def check_banned(text: str, terms: list[str]) -> list[str]:
    violations = []
    for term in terms:
        for match in _pattern(term).finditer(text):
            if negated(text, match.start(), match.end()):
                continue
            snippet = text[max(0, match.start() - 36) : match.end() + 36].replace("\n", " ")
            violations.append(f"banned claim '{term}' near: {snippet.strip()}")
    return violations


def _years(value: str) -> list[str]:
    if not value or value.lower() == "present":
        return []
    found = YEAR.findall(value)
    return found


def check_years(text: str, experience: list[dict]) -> list[str]:
    violations = []
    lowered = text.lower()
    for role in experience:
        employer = (role.get("employer") or "").strip()
        if len(employer) < 3:
            continue
        allowed = set(_years(str(role.get("start") or "")))
        allowed.update(_years(str(role.get("end") or "")))
        cursor = 0
        needle = employer.lower()
        while True:
            at = lowered.find(needle, cursor)
            if at < 0:
                break
            line_end = text.find("\n", at)
            if line_end < 0:
                line_end = len(text)
            same_line_after = text[at + len(needle) : line_end]
            paren = re.search(r"\(([^)]*)\)", same_line_after)
            if paren and paren.start() <= 40:
                window = paren.group(1)
            elif YEAR.search(same_line_after):
                window = same_line_after
            else:
                window = ""
                for line in text[line_end:].splitlines():
                    if line.strip():
                        window = line
                        break
            found = YEAR.findall(window)
            if role.get("omit_dates") and found:
                violations.append(f"year shown for '{employer}' but omit_dates is set ({found})")
            elif found and allowed and not allowed.intersection(found):
                violations.append(
                    f"year near '{employer}' is {found}, canonical years are {sorted(allowed)}"
                )
            cursor = at + len(needle)
    return violations


HEADING = re.compile(r"^(#{1,6})\s*(.*)$")
EXPERIENCE_SECTION = re.compile(r"\b(experience|employment|work history)\b", re.I)
BOLD_LINE = re.compile(r"^\*\*(.+?)\*\*\s*$")


COMPANY_SUFFIX = re.compile(r"[,\s]+(llc|l\.l\.c\.|inc\.?|incorporated|ltd\.?|corp\.?|corporation|co\.?)$", re.I)


def known_employers(profile: dict) -> list[str]:
    """Lowercase employer names, with and without a trailing LLC, Inc., Ltd. or Corp."""
    names = []
    for role in profile.get("experience") or []:
        name = (role.get("employer") or "").strip().lower()
        for variant in (name, COMPANY_SUFFIX.sub("", name).strip()):
            if len(variant) >= 2 and variant not in names:
                names.append(variant)
    return names


def _names_known(line: str, known: list[str]) -> bool:
    lowered = line.lower()
    return any(name in lowered for name in known)


def _role_lines(resume: str, known: list[str]):
    """Yield (kind, text) for each role heading in the Experience section.

    kind is "heading" for '#' and whole-line bold lines, "earlier" for each entry of an
    'Earlier:' line. Location and date lines under a heading are not yielded.
    """
    in_experience = False
    section_level = 0
    for raw in (resume or "").splitlines():
        line = raw.strip()
        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            if EXPERIENCE_SECTION.search(title) and not _names_known(title, known):
                in_experience = True
                section_level = level
                continue
            if in_experience and level <= section_level:
                in_experience = False
                continue
            if in_experience and title:
                yield "heading", title
            continue
        if not in_experience or not line:
            continue
        bold = BOLD_LINE.match(line)
        if bold:
            yield "heading", bold.group(1).strip()
        elif line.lower().startswith("earlier:"):
            for entry in line.split(":", 1)[1].split(";"):
                if entry.strip():
                    yield "earlier", entry.strip()


def check_employers(resume: str, profile: dict) -> list[str]:
    """Every role heading in the Experience section must name an employer on the profile."""
    known = known_employers(profile)
    violations = []
    for kind, text in _role_lines(resume, known):
        if not _names_known(text, known):
            label = "role heading" if kind == "heading" else "earlier role"
            violations.append(f"{label} names no employer on the profile: {text}")
    return violations


def check_documents(
    resume: str, letter: str, notes: str, profile: dict, job: dict | None = None
) -> list[str]:
    text = "\n".join((resume or "", letter or "", notes or ""))
    text = re.sub(r"https?://\S+", " ", text)
    title = (job or {}).get("title") or ""
    if len(title) >= 3:
        text = re.sub(re.escape(title), lambda match: " " * len(match.group(0)), text, flags=re.I)
    violations = []
    if SSN.search(text):
        violations.append("SSN-like number present")
    violations.extend(check_banned(text, banned_terms(profile)))
    violations.extend(check_years(text, profile.get("experience") or []))
    violations.extend(check_employers(resume or "", profile))
    violations.extend(check_facts(resume or "", letter or "", profile, job))
    return violations


# ---- Facts in the resume and letter must come from the profile (issues 124-128). ----
# The notes are left out: they quote the posting and are for the user, not the employer.

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
WEB = re.compile(
    r"(?:https?://|www\.)[^\s)\]|>]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|dev|me|co|us|edu|ai)/[^\s)\]|>]*",
    re.I,
)
MONTHS = {
    name: index
    for index, names in enumerate(
        (
            ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
            ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
            ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december"),
        ),
        start=1,
    )
    for name in names
}
MONTH_YEAR = re.compile(r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+((?:19|20)\d{2})\b", re.I)
LETTER_DATE = re.compile(r"\b(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+\d{1,2},\s+(?:19|20)\d{2}\b", re.I)
NUMBER = re.compile(r"(?<![\w.$])\$?\d[\d,]*(?:\.\d+)?(?:[kK](?![A-Za-z]))?%?(?![A-Za-z\d])")
LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.M)
CREDENTIAL = re.compile(
    r"\b(?:bachelor\w*|master'?s|masters|associate'?s\s+degree|b\.s\.|b\.a\.|m\.s\.|mba|m\.b\.a\.|"
    r"ph\.?\s?d\.?|doctorate|degree|diploma|ged|certifi\w*|licen[sc]\w*)(?![\w])",
    re.I,
)
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _strings(value) -> list[str]:
    if isinstance(value, dict):
        return [item for nested in value.values() for item in _strings(nested)]
    if isinstance(value, list):
        return [item for nested in value for item in _strings(nested)]
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return [str(value)]
    return []


def _number_value(token: str) -> str | None:
    cleaned = token.replace("$", "").replace(",", "").replace("%", "")
    scale = 1
    if cleaned[-1:] in ("k", "K"):
        cleaned, scale = cleaned[:-1], 1000
    try:
        value = float(cleaned) * scale
    except ValueError:
        return None
    return f"{value:g}"


def _numbers(text: str) -> set[str]:
    found = set()
    for match in NUMBER.finditer(text):
        value = _number_value(match.group(0))
        if value is not None:
            found.add(value)
    return found


def _url_key(url: str) -> str:
    url = url.strip().rstrip(".,;:'\"").lower()
    url = re.sub(r"^https?://", "", url)
    url = re.sub(r"^www\.", "", url)
    return url.rstrip("/")


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)[-10:]


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def _check_contact(text: str, profile: dict, job: dict | None) -> tuple[list[str], str]:
    """Check emails, phone numbers and web addresses; return violations and text without them."""
    known = _strings(profile)
    posting = _strings(job or {})
    emails = {match.lower() for value in known + posting for match in EMAIL.findall(value)}
    phones = {_digits(match) for value in known + posting for match in PHONE.findall(value)}
    urls = {_url_key(match) for value in known + posting for match in WEB.findall(value)}
    violations = []
    for pattern, check, label in (
        (EMAIL, lambda found: found.lower() in emails, "email"),
        (WEB, lambda found: _url_key(found) in urls, "web address"),
        (PHONE, lambda found: _digits(found) in phones, "phone number"),
    ):
        for match in list(pattern.finditer(text)):
            if not check(match.group(0)):
                violations.append(f"{label} not on the profile: {match.group(0).strip()}")
            text = _blank(text, match.start(), match.end())
    return violations, text


def _check_titles(resume: str, profile: dict) -> list[str]:
    known = known_employers(profile)
    roles = []
    for role in profile.get("experience") or []:
        names = [name for name in known_employers({"experience": [role]})]
        titles = {str(title).strip().lower() for title in role.get("titles") or [] if str(title).strip()}
        place = {part.strip().lower() for part in re.split(r"[,/]", str(role.get("location") or "")) if part.strip()}
        roles.append((names, titles, place))
    violations = []
    for _kind, text in _role_lines(resume, known):
        lowered = text.lower()
        for names, titles, place in roles:
            name = next((name for name in sorted(names, key=len, reverse=True) if name in lowered), None)
            if name is None or not titles:
                continue
            rest = lowered.replace(name, " ")
            rest = re.sub(r"\([^)]*\)", " ", rest)
            rest = MONTH_YEAR.sub(" ", rest)
            rest = re.sub(r"\b(?:19|20)\d{2}\b|\bpresent\b|\bdates not listed\b", " ", rest)
            for piece in re.split(r"[,|/;\u2013\u2014]|\s-\s|\s+at\s+|\s+&\s+|\s+and\s+", rest):
                piece = piece.strip(" -*:.").strip()
                if piece and piece not in titles and piece not in place:
                    violations.append(f"title not on the profile for this employer: '{piece}' in: {text}")
            break
    return violations


def _check_dates(text: str, profile: dict, job: dict | None) -> list[str]:
    allowed = set()
    for role in profile.get("experience") or []:
        for key in ("start", "end"):
            found = re.match(r"^\s*((?:19|20)\d{2})-(\d{1,2})", str(role.get(key) or ""))
            if found:
                allowed.add((int(found.group(2)), found.group(1)))
    posting = " ".join(_strings(job or {}))
    violations = []
    for match in MONTH_YEAR.finditer(text):
        month, year = MONTHS[match.group(1).lower()], match.group(2)
        if (month, year) in allowed or match.group(0).lower() in posting.lower():
            continue
        violations.append(f"date not on the profile: {match.group(0)}")
    return violations


ISO_DATE = re.compile(r"\b((?:19|20)\d{2})-\d{1,2}(?:-\d{1,2})?\b")


def _check_numbers(text: str, profile: dict, job: dict | None) -> list[str]:
    # A profile date such as 2016-12 vouches for the year, not for a count of 12.
    profile_text = ISO_DATE.sub(r"\1", " ".join(_strings(profile)))
    known = _numbers(profile_text + " " + " ".join(_strings(job or {})))
    text = LETTER_DATE.sub(" ", text)
    text = LIST_MARKER.sub(" ", text)
    violations = []
    for match in NUMBER.finditer(text):
        value = _number_value(match.group(0))
        if value is not None and value not in known:
            snippet = text[max(0, match.start() - 30) : match.end() + 30].replace("\n", " ").strip()
            violations.append(f"number not on the profile: {match.group(0)} near: {snippet}")
    return violations


def _known_credentials(profile: dict) -> list[str]:
    phrases = []
    for item in profile.get("education") or []:
        value = str(item.get("credential") or "").strip().lower()
        if len(value) >= 3:
            phrases.append(value)
    for key in ("certifications", "licenses"):
        phrases.extend(str(value).strip().lower() for value in _strings(profile.get(key)) if str(value).strip())
    if (profile.get("work_authorization") or {}).get("drivers_license"):
        phrases.extend(["driver's license", "drivers license", "driver\u2019s license"])
    return phrases


SENSITIVE_CLAIM = re.compile(
    r"\b(?:u\.?s\.? citizen|citizen(?:ship)?|veteran|sponsorship|work authori[sz]ation|authorized to work)\b", re.IGNORECASE
)


def _check_sensitive(text: str, profile: dict) -> list[str]:
    """Without the person's consent, a draft may not state citizenship, work authorization or veteran status."""
    if (profile.get("work_authorization") or {}).get("share_sensitive") is True:
        return []
    found = sorted({match.group(0).lower() for match in SENSITIVE_CLAIM.finditer(text)})
    return [f"States '{item}' but the person has not agreed to share sensitive answers" for item in found]


def _check_credentials(text: str, profile: dict) -> list[str]:
    known = _known_credentials(profile)
    violations = []
    for line in text.splitlines():
        for sentence in SENTENCE.split(line):
            lowered = sentence.lower()
            for match in CREDENTIAL.finditer(sentence):
                if negated(sentence, match.start(), match.end()):
                    continue
                word = match.group(0).lower()
                if any(phrase in lowered and word in phrase for phrase in known):
                    continue
                violations.append(f"credential not on the profile: {sentence.strip()}")
                break
    for item in profile.get("education") or []:
        institution = str(item.get("institution") or "").strip()
        if item.get("degree_awarded") is not False or len(institution) < 3:
            continue
        for line in text.splitlines():
            if institution.lower() in line.lower() and not NEGATION.search(line):
                violations.append(f"'{institution}' shown without saying no degree was awarded: {line.strip()}")
    return violations


def check_facts(resume: str, letter: str, profile: dict, job: dict | None = None) -> list[str]:
    """Contact details, titles, dates, numbers and credentials must be on the profile."""
    text = "\n".join((resume or "", letter or ""))
    violations, text = _check_contact(text, profile, job)
    violations.extend(_check_titles(resume or "", profile))
    violations.extend(_check_dates(text, profile, job))
    violations.extend(_check_numbers(text, profile, job))
    violations.extend(_check_credentials(text, profile))
    violations.extend(_check_sensitive(text, profile))
    return list(dict.fromkeys(violations))
