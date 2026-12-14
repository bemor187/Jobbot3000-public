#!/usr/bin/env python3
"""Release check against COMPLIANCE.md (issue 176). Standard library only.

Fails when the app loses something the launch rules need, or says something it must not:

- footer links to the terms, privacy policy and licenses, and "Built with Llama"
- the sign-up box for 18+ and agreement, enforced by the server
- renewal terms with an unticked consent box beside Pay, enforced by checkout
- an online cancel button (Stripe customer portal)
- We apply held unless JOBBOT_WE_APPLY_OPEN=1, and live Stripe keys refused
- the legal templates still say 18+, US only, and that they are drafts
- banned marketing claims ("never leaves the machine", guaranteed interviews, beating the ATS)
- a new sensitive-looking profile field (race, gender, birth date, ...) without consent handling

    python3 tools/compliance_check.py           # from the repository root
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BANNED = [
    "never leaves the machine",
    "never leaves your machine",
    "guaranteed interview",
    "guarantee an interview",
    "guarantees interviews",
    "beat the ats",
    "beats the ats",
    "100% ats",
]
# Files whose wording reaches users or the public. COMPLIANCE.md and this script quote the phrases.
COPY_FILES = ["README.md", "PROMOTION.md", "docs/GUIDE.md", "docs/TERMS.md", "docs/legal/TERMS_DRAFT.md", "docs/legal/PRIVACY_POLICY_DRAFT.md"]
COPY_GLOBS = ["web/*.html", "web/*.js"]

SENSITIVE_NAME = re.compile(r"race|ethnic|gender|sex\b|sexual|disab|birth|dob|age\b|religio|citizen|veteran|eeo|pregnan|marital", re.IGNORECASE)
# Sensitive fields that already go through the share_sensitive consent (issue 172).
CONSENTED = {"us_citizen", "veteran", "eeo", "share_sensitive"}

# (file, text that must be present, what it proves)
REQUIRED = [
    ("web/index.html", 'href="/legal.html?doc=terms"', "footer link to the terms"),
    ("web/index.html", 'href="/legal.html?doc=privacy"', "footer link to the privacy policy"),
    ("web/index.html", 'href="/legal.html?doc=notices"', "footer link to the licenses"),
    ("web/index.html", "Built with Llama", "'Built with Llama' attribution"),
    ("web/index.html", 'id="signup-agree" type="checkbox">', "sign-up box for 18+ and agreement"),
    ("web/index.html", "I am 18 or older", "age wording on the sign-up box"),
    ("engine/jobbot/accounts.py", "if not (agreed and adult):", "server refuses sign-up without agreement"),
    ("engine/jobbot/accounts.py", "agreed_at, terms_version, privacy_version", "agreement time and versions stored"),
    ("web/index.html", 'id="renewal-consent" type="checkbox">', "renewal consent box beside Pay"),
    ("web/app.js", "renews automatically every month", "renewal terms shown before paying"),
    ("engine/jobbot/api.py", "if not body.consent:", "checkout refuses without renewal consent"),
    ("web/index.html", ">Manage or cancel plan<", "online cancel button"),
    ("engine/jobbot/api.py", '@app.post("/api/v1/billing-portal")', "Stripe customer portal route"),
    ("engine/jobbot/billing.py", 'os.environ.get("JOBBOT_WE_APPLY_OPEN") == "1"', "We apply held by default"),
    ("engine/jobbot/payments.py", "only test keys (sk_test_) are accepted", "live Stripe keys refused"),
    ("engine/jobbot/honesty.py", "def _check_sensitive(", "sensitive claims refused without consent"),
    ("docs/legal/TERMS_DRAFT.md", "NOT YET REVIEWED BY A LAWYER", "terms marked as a draft"),
    ("docs/legal/TERMS_DRAFT.md", "18 or older", "terms set the minimum age at 18"),
    ("docs/legal/TERMS_DRAFT.md", "United States", "terms say US only"),
    ("docs/legal/PRIVACY_POLICY_DRAFT.md", "never sold", "privacy says sensitive data is never sold"),
    ("THIRD_PARTY_NOTICES.md", "Llama 3.1 Community License", "third-party notices"),
    ("LICENSE", "MIT License", "project license"),
]


def _read(root: Path, name: str) -> str | None:
    path = root / name
    return path.read_text(encoding="utf-8") if path.is_file() else None


def required_problems(root: Path) -> list[str]:
    problems = []
    for name, needle, what in REQUIRED:
        text = _read(root, name)
        if text is None:
            problems.append(f"{name}: missing file (needed for: {what})")
        elif needle not in text:
            problems.append(f"{name}: no longer has {what} (looked for {needle!r})")
    return problems


def banned_problems(root: Path) -> list[str]:
    files = [root / name for name in COPY_FILES]
    for pattern in COPY_GLOBS:
        files.extend(sorted(root.glob(pattern)))
    problems = []
    for path in files:
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            lowered = line.lower()
            for phrase in BANNED:
                if phrase in lowered:
                    problems.append(f"{path.relative_to(root)}:{number}: banned claim {phrase!r}")
    return problems


def _field_names(node, out: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in (node.get("properties") or {}).items():
            out.add(key)
            _field_names(value, out)
        for value in node.values():
            if isinstance(value, (dict, list)):
                _field_names(value, out)
    elif isinstance(node, list):
        for value in node:
            _field_names(value, out)


def sensitive_field_problems(root: Path) -> list[str]:
    text = _read(root, "contracts/master-profile.schema.json")
    if text is None:
        return ["contracts/master-profile.schema.json: missing"]
    names: set[str] = set()
    _field_names(json.loads(text), names)
    return [
        f"profile field {name!r} looks sensitive: add consent handling (see issue 172), then add it to CONSENTED "
        "in tools/compliance_check.py and note it in COMPLIANCE.md"
        for name in sorted(names)
        if SENSITIVE_NAME.search(name) and name not in CONSENTED
    ]


def problems(root: Path = ROOT) -> list[str]:
    return required_problems(root) + banned_problems(root) + sensitive_field_problems(root)


def main(argv: list[str] | None = None) -> int:
    found = problems(ROOT)
    if found:
        print(f"compliance check: {len(found)} problem(s). See COMPLIANCE.md.", file=sys.stderr)
        for problem in found:
            print(f"  {problem}", file=sys.stderr)
        return 1
    print(f"compliance check: {len(REQUIRED)} required items present, no banned claims, no unconsented sensitive fields.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
