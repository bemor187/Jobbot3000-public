"""The draft terms and privacy policy (docs/legal) and their versions (issue 171).

A version is a short hash of the document's text, so any edit is a new version and the
record of what an account agreed to always points at an exact text in git history.
"""

from __future__ import annotations

import hashlib

from jobbot.paths import ROOT

DOCUMENTS = {"terms": "TERMS_DRAFT.md", "privacy": "PRIVACY_POLICY_DRAFT.md"}
# Shown at /legal.html?doc=notices; not something people agree to, so it has no version on accounts.
NOTICES = "notices"
MIN_AGE = 18


def text(name: str) -> str:
    if name == NOTICES:
        return (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    return (ROOT / "docs" / "legal" / DOCUMENTS[name]).read_text(encoding="utf-8")


def version(name: str) -> str:
    return hashlib.sha256(text(name).encode("utf-8")).hexdigest()[:12]
