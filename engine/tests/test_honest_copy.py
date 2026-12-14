"""Marketing and page wording true for self-hosted and hosted users (issue 173)."""

from __future__ import annotations

from jobbot.paths import ROOT, WEB


def test_no_self_hosting_claims_in_the_pitch():
    for name in ("README.md", "PROMOTION.md"):
        text = (ROOT / name).read_text(encoding="utf-8").lower()
        assert "never leaves the machine" not in text, name
        assert "runs on your own machine," not in text, name
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "never sent to an outside AI company" in readme


def test_page_wording_follows_the_mode():
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'state.hosted ? "in your account" : "on this machine"' in script
    assert '"Saved on this machine' not in script
    assert 'textContent = "Save to my account"' in script
