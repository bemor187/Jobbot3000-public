"""Monthly prices for the paid tiers (issue 99)."""

from __future__ import annotations

from pathlib import Path

from jobbot import billing
from test_engine import client  # noqa: F401  (pytest fixture)

ROOT = Path(__file__).resolve().parents[2]


def test_default_prices(monkeypatch):
    monkeypatch.delenv("JOBBOT_PRICE_SELF_SERVE", raising=False)
    monkeypatch.delenv("JOBBOT_PRICE_PREMIUM", raising=False)
    assert billing.monthly_price("free") == "0"
    assert billing.monthly_price("self_serve") == "2"
    assert billing.monthly_price("premium") == "4"


def test_price_settings(monkeypatch):
    monkeypatch.setenv("JOBBOT_PRICE_PREMIUM", "4.5")
    assert billing.monthly_price("premium") == "4.50"
    monkeypatch.setenv("JOBBOT_PRICE_PREMIUM", "not a number")
    assert billing.monthly_price("premium") == "4"
    monkeypatch.setenv("JOBBOT_PRICE_PREMIUM", "-1")
    assert billing.monthly_price("premium") == "4"
    monkeypatch.setenv("JOBBOT_PRICE_FREE", "9")
    assert billing.monthly_price("free") == "0"


def test_plans_route(client, monkeypatch):
    monkeypatch.delenv("JOBBOT_PRICE_SELF_SERVE", raising=False)
    monkeypatch.delenv("JOBBOT_PRICE_PREMIUM", raising=False)
    body = client.get("/api/v1/plans").json()
    assert body["currency"] == "USD"
    by_tier = {plan["tier"]: plan for plan in body["plans"]}
    assert list(by_tier) == ["free", "self_serve", "premium"]
    assert by_tier["self_serve"]["monthly_price_usd"] == "2"
    assert by_tier["premium"]["monthly_price_usd"] == "4"
    assert by_tier["premium"]["refund_guarantee"] is True
    assert by_tier["self_serve"]["refund_guarantee"] is False
    assert by_tier["premium"]["premium_monthly_capacity"] == billing.capacity()
    assert by_tier["free"]["packets_per_day"] == billing.rate_limit("free")


def test_plan_screen_and_terms_show_prices():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    terms = (ROOT / "docs" / "TERMS.md").read_text(encoding="utf-8")
    assert 'data-price="self_serve">$2 a month<' in html
    assert 'data-price="premium">$4 a month<' in html
    assert 'api("/api/v1/plans")' in script
    assert "$2 a month" in terms and "$4 a month" in terms
    assert "prices are not final" not in terms
