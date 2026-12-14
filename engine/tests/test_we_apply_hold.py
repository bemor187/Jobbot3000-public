"""We apply is held until a lawyer clears it (issue 177)."""

from __future__ import annotations

from jobbot import billing
from jobbot.paths import WEB
from test_engine import client, profile  # noqa: F401  (pytest fixtures)
from test_payments import stripe  # noqa: F401  (pytest fixture)


def test_we_apply_is_held_by_default(client, monkeypatch):
    monkeypatch.delenv("JOBBOT_WE_APPLY_OPEN", raising=False)
    by_tier = {plan["tier"]: plan for plan in client.get("/api/v1/plans").json()["plans"]}
    assert by_tier["premium"]["available"] is False
    assert by_tier["self_serve"]["available"] is True and by_tier["free"]["available"] is True
    monkeypatch.setenv("JOBBOT_WE_APPLY_OPEN", "1")
    assert billing.available("premium") is True


def test_checkout_refuses_we_apply_while_held(stripe, client, profile, monkeypatch):
    monkeypatch.delenv("JOBBOT_WE_APPLY_OPEN", raising=False)
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    refused = client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "premium", "consent": True})
    assert refused.status_code == 409
    assert not [seen for seen in stripe.seen if seen[1] == "/v1/checkout/sessions"]


def test_plan_screen_marks_held_plans():
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert "plan.available === false" in script and "Not yet available" in script
