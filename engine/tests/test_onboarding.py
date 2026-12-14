"""First-run guide on the main page (issue 158). The browser test clicks through it."""

from __future__ import annotations

from jobbot.paths import WEB


def test_guide_lists_the_steps_and_can_be_dismissed():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    start = page.index('id="welcome"')
    guide = page[start : page.index("</section>", start)]
    for step in ("Profile.", "Job.", "Packet.", "Notes.", "Download."):
        assert step in guide
    assert 'id="welcome-sample"' in guide and 'id="welcome-dismiss"' in guide
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'localStorage.setItem("jobbot.welcomeDone", "1")' in script
    assert "showWelcome();" in script
