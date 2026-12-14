"""Monthly prices for the paid tiers (issue 99) and the launch offer (decision 0009)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jobbot import billing
from test_engine import client  # noqa: F401  (pytest fixture)

ROOT = Path(__file__).resolve().parents[2]
PRICE_SETTINGS = ("JOBBOT_PRICE_SELF_SERVE", "JOBBOT_PRICE_PREMIUM", "JOBBOT_LAUNCH_DISCOUNT_PERCENT", "JOBBOT_LAUNCH_MONTHS")


@pytest.fixture(autouse=True)
def _default_price_settings(monkeypatch):
    for name in PRICE_SETTINGS:
        monkeypatch.delenv(name, raising=False)


def test_default_prices():
    assert billing.monthly_price("free") == "0"
    assert billing.monthly_price("self_serve") == "9"
    assert billing.monthly_price("premium") == "49"


def test_price_settings(monkeypatch):
    monkeypatch.setenv("JOBBOT_PRICE_PREMIUM", "4.5")
    assert billing.monthly_price("premium") == "4.50"
    monkeypatch.setenv("JOBBOT_PRICE_PREMIUM", "not a number")
    assert billing.monthly_price("premium") == "49"
    monkeypatch.setenv("JOBBOT_PRICE_PREMIUM", "-1")
    assert billing.monthly_price("premium") == "49"
    monkeypatch.setenv("JOBBOT_PRICE_FREE", "9")
    assert billing.monthly_price("free") == "0"


def test_launch_offer_is_half_price_for_three_months():
    assert billing.launch_offer("self_serve") == {"percent_off": 50, "months": 3, "intro_monthly_price_usd": "4.50"}
    assert billing.launch_offer("premium") == {"percent_off": 50, "months": 3, "intro_monthly_price_usd": "24.50"}
    assert billing.launch_offer("free") is None


def test_launch_offer_settings(monkeypatch):
    monkeypatch.setenv("JOBBOT_LAUNCH_DISCOUNT_PERCENT", "0")
    assert billing.launch_offer("premium") is None
    monkeypatch.setenv("JOBBOT_LAUNCH_DISCOUNT_PERCENT", "25")
    monkeypatch.setenv("JOBBOT_LAUNCH_MONTHS", "2")
    assert billing.launch_offer("premium") == {"percent_off": 25, "months": 2, "intro_monthly_price_usd": "36.75"}
    monkeypatch.setenv("JOBBOT_LAUNCH_DISCOUNT_PERCENT", "nonsense")
    assert billing.launch_offer("premium")["percent_off"] == 50


def test_plans_route(client):
    body = client.get("/api/v1/plans").json()
    assert body["currency"] == "USD"
    by_tier = {plan["tier"]: plan for plan in body["plans"]}
    assert list(by_tier) == ["free", "self_serve", "premium"]
    assert by_tier["self_serve"]["monthly_price_usd"] == "9"
    assert by_tier["premium"]["monthly_price_usd"] == "49"
    assert by_tier["self_serve"]["launch_offer"]["intro_monthly_price_usd"] == "4.50"
    assert by_tier["premium"]["launch_offer"]["intro_monthly_price_usd"] == "24.50"
    assert by_tier["free"]["launch_offer"] is None
    assert by_tier["premium"]["refund_guarantee"] is True
    assert by_tier["self_serve"]["refund_guarantee"] is False
    assert by_tier["premium"]["premium_monthly_capacity"] == billing.capacity()
    assert by_tier["free"]["packets_per_day"] == billing.rate_limit("free")


def test_plan_screen_shows_the_offer():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
    for full, intro in (("9", "4.50"), ("49", "24.50")):
        assert f'<s class="was">${full}</s> <strong class="now">${intro}</strong> a month' in html
        assert f"First 3 months, then ${full} a month" in html
    assert html.count('<span class="sale-badge">50% OFF</span>') == 2
    assert "$2 a month" not in html and "$4 a month" not in html
    assert 'api("/api/v1/plans")' in script and "renderPrice(label, plan)" in script
    assert "`First ${offer.months} months, then $${plan.monthly_price_usd} a month`" in script
    assert ".sale-badge" in styles and "font-weight: 800" in styles


def test_terms_quote_the_new_prices_and_when_full_price_starts():
    terms = (ROOT / "docs" / "TERMS.md").read_text(encoding="utf-8")
    assert "$9 a month" in terms and "$49 a month" in terms
    assert "$4.50" in terms and "$24.50" in terms
    assert "after those 3 months" in terms
    assert "$2 a month" not in terms and "$4 a month" not in terms
    template = (ROOT / "docs" / "legal" / "TERMS_DRAFT.md").read_text(encoding="utf-8")
    assert "full price starts automatically" in template
