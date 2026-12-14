"""The operator page is linked from the Plan screen and back (issue 32). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from test_engine import client  # noqa: F401  (pytest fixture)


def test_plan_screen_links_to_operator_page_and_back(client):
    main = client.get("/")
    assert main.status_code == 200
    assert 'id="operator-link" href="/operator.html"' in main.text
    assert 'id="queue-list"' in main.text
    operator = client.get("/operator.html")
    assert operator.status_code == 200
    assert 'id="main-link" href="/"' in operator.text
