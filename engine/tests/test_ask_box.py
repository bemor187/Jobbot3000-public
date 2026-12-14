"""The main page has an ask box for profile questions (issue 83)."""

from __future__ import annotations

import re

from jobbot.paths import WEB


def _page():
    return (WEB / "index.html").read_text(encoding="utf-8")


def _script():
    return (WEB / "app.js").read_text(encoding="utf-8")


def test_ask_box_is_labelled_and_hidden_until_a_profile_exists():
    page = _page()
    assert re.search(r'<div id="ask" class="hidden">', page)
    assert re.search(r"<label>Question <input id=\"ask-question\"", page)
    assert re.search(r'<label class="keep"><input id="ask-model" type="checkbox"> Let the local model word the answer</label>', page)
    assert 'id="ask-answer"' in page and 'aria-live="polite"' in page


def test_script_shows_and_hides_the_box_with_the_profile():
    script = _script()
    assert script.count('$("ask").classList.remove("hidden")') == 2
    assert '$("ask").classList.add("hidden")' in script


def test_script_sends_the_model_option_and_uses_text_not_html():
    script = _script()
    start = script.index("function showAnswer(")
    end = script.index("$(\"ask-button\").addEventListener")
    block = script[start : script.index("});", end) + 3]
    assert "innerHTML" not in block
    assert "options: { use_model: $(\"ask-model\").checked }" in block
    assert "/api/v1/ask" in block
    assert "ASK_REJECTED_NOTE" in block
    assert "did not pass the fact check" in script
