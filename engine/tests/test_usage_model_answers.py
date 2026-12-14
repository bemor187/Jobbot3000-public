"""The usage route reports model-worded answers too (issue 87)."""

from __future__ import annotations

from pathlib import Path

from jobbot import store
from test_engine import client, profile  # noqa: F401  (pytest fixtures)

APP_JS = Path(__file__).resolve().parents[2] / "web" / "app.js"


def test_usage_reports_model_answers(client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    first = client.get(f"/api/v1/usage/{profile_id}").json()
    assert first["model_answers"] == {"used": 0, "limit": 2, "remaining": 2}
    store.bump_ask_usage(profile_id, store.today())
    store.bump_ask_usage(profile_id, store.today())
    store.bump_ask_usage(profile_id, store.today())
    later = client.get(f"/api/v1/usage/{profile_id}").json()
    assert later["model_answers"] == {"used": 3, "limit": 2, "remaining": 0}
    assert later["used"] == 0 and later["remaining"] == 2


def test_page_shows_model_answers_in_the_plan_line():
    script = APP_JS.read_text(encoding="utf-8")
    assert "usage.model_answers" in script
    assert "model-worded answers used" in script
    assert "if (result.model_usage) refreshPlan()" in script
