"""Every form field on the two pages has a label (issue 65)."""

from __future__ import annotations

import re

import pytest

from jobbot.paths import WEB

FIELD = re.compile(r"<(input|textarea|select)\b([^>]*)>")


def _unlabeled(html: str) -> list[str]:
    label_for = set(re.findall(r'<label[^>]*\bfor="([^"]+)"', html))
    missing = []
    for match in FIELD.finditer(html):
        attrs = match.group(2)
        kind = re.search(r'type="([^"]+)"', attrs)
        if kind and kind.group(1) in {"hidden", "button", "submit"}:
            continue
        if "aria-label" in attrs:
            continue
        field_id = re.search(r'id="([^"]+)"', attrs)
        if field_id and field_id.group(1) in label_for:
            continue
        opened = html.rfind("<label", 0, match.start())
        closed = html.rfind("</label>", 0, match.start())
        if opened > closed:
            continue
        missing.append(match.group(0))
    return missing


@pytest.mark.parametrize("page", ["index.html", "operator.html"])
def test_every_field_has_a_label(page):
    assert _unlabeled((WEB / page).read_text(encoding="utf-8")) == []
