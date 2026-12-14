"""Operator page (issue 29). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import re

from jobbot.paths import WEB
from test_engine import client  # noqa: F401  (pytest fixture)


def test_operator_page_is_served(client):
    page = client.get("/operator.html")
    assert page.status_code == 200
    assert 'src="/operator.js"' in page.text
    for asset in ("/operator.js", "/operator.css", "/styles.css"):
        assert client.get(asset).status_code == 200


def test_operator_script_keeps_the_token_out_of_storage_and_calls_known_routes(client):
    script = (WEB / "operator.js").read_text(encoding="utf-8")
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert "innerHTML" not in script
    routes = set(re.findall(r"/api/v1/[a-z/]+", script))
    known = {route.path for route in client.app.routes if hasattr(route, "path")}
    for route in routes:
        prefix = route.rstrip("/")
        assert any(path.startswith(prefix) for path in known), route
