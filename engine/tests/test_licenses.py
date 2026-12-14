"""License files and attribution (issue 175)."""

from __future__ import annotations

import re

from jobbot.paths import ROOT, WEB
from test_engine import client  # noqa: F401  (pytest fixture)


def test_license_and_notices_cover_every_runtime_package():
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8").lower()
    for line in (ROOT / "engine" / "requirements.txt").read_text(encoding="utf-8").splitlines():
        name = re.split(r"[<>=\[;]", line.strip())[0].lower()
        if name:
            assert name in notices, name
    assert "lgpl-3.0" in notices and "llama 3.1 community license" in notices


def test_built_with_llama_is_shown(client):
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert "Built with Llama" in page and 'href="/legal.html?doc=notices"' in page
    assert "Built with Llama" in (ROOT / "README.md").read_text(encoding="utf-8")
    served = client.get("/api/v1/legal/notices")
    assert served.status_code == 200 and "Third-party notices" in served.text
