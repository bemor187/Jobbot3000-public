"""Rate limits, premium capacity, and the monthly refund rule."""

from __future__ import annotations

import os
from decimal import Decimal, InvalidOperation

from jobbot import store

TIERS = ("free", "self_serve", "premium")


def rate_limit(tier: str) -> int:
    defaults = {"free": "3", "self_serve": "30", "premium": "100"}
    raw = os.environ.get(f"JOBBOT_RATE_{tier.upper()}", defaults.get(tier, "3"))
    return max(0, int(raw))


# Monthly prices in US dollars (owner, 2026-12-13). JOBBOT_PRICE_SELF_SERVE and JOBBOT_PRICE_PREMIUM override them.
DEFAULT_PRICES = {"free": "0", "self_serve": "2", "premium": "4"}


def monthly_price(tier: str) -> str:
    """The tier's monthly price in dollars, as text with cents only when needed ("2", "4.50")."""
    default = DEFAULT_PRICES.get(tier, "0")
    if tier == "free":
        return "0"
    raw = os.environ.get(f"JOBBOT_PRICE_{tier.upper()}", default).strip()
    try:
        value = Decimal(raw or default)
    except InvalidOperation:
        value = Decimal(default)
    if not value.is_finite() or value < 0:
        value = Decimal(default)
    value = value.quantize(Decimal("0.01"))
    whole = value.to_integral_value()
    return str(whole) if value == whole else str(value)


def plans() -> list[dict]:
    return [
        {
            "tier": tier,
            "monthly_price_usd": monthly_price(tier),
            "packets_per_day": rate_limit(tier),
            "refund_guarantee": tier == "premium",
            "premium_monthly_capacity": capacity() if tier == "premium" else None,
        }
        for tier in TIERS
    ]


def capacity() -> int:
    return max(0, int(os.environ.get("JOBBOT_PREMIUM_MONTHLY_CAPACITY", "20")))


def new_profile_limit() -> int:
    """New profiles one client address may create in a day. The operator token skips it."""
    return max(1, int(os.environ.get("JOBBOT_MAX_NEW_PROFILES_PER_DAY", "5")))


def refund_evaluation(profile_id: str, period: str) -> dict:
    found = store.qualifying_jobs(profile_id, period)
    submitted = store.applied_count(profile_id, period)
    due = found == 0 and submitted == 0
    note = store.refund_note(profile_id, period)
    payments = store.payments_for(profile_id, period)
    premium = premium_during(profile_id, period, payments)
    if note:
        status = "issued"
    elif not premium:
        status = "not_premium"
        due = False
    elif due:
        status = "due"
    else:
        status = "not_due"
    return {
        "period": period,
        "matches_found": found,
        "applications_submitted": submitted,
        "refund_due": due and note is None,
        "status": status,
        "note": note or "",
        "premium_during_period": premium,
        "payments": payments,
        "rule": "Refund when no qualifying job was found and zero applications were submitted.",
    }


def premium_during(profile_id: str, period: str, payments: list[dict] | None = None) -> bool:
    """Premium at any point in the month, or a premium payment recorded for it."""
    if payments is None:
        payments = store.payments_for(profile_id, period)
    if any(item["plan"] == "premium" for item in payments):
        return True
    return "premium" in store.tiers_during(profile_id, period)


def refunds_for_period(period: str) -> list[dict]:
    """Every profile that was premium in the month, with its refund evaluation. Due rows first."""
    rows = []
    for profile_id in store.profile_ids():
        if not premium_during(profile_id, period):
            continue
        found = store.get_profile(profile_id)
        name = ((found or {}).get("profile") or {}).get("identity", {}).get("full_name") or ""
        evaluation = refund_evaluation(profile_id, period)
        rows.append(
            {
                "profile_id": profile_id,
                "profile_name": name,
                "matches_found": evaluation["matches_found"],
                "applications_submitted": evaluation["applications_submitted"],
                "status": evaluation["status"],
                "note": evaluation["note"],
                "paid": bool(evaluation["payments"]),
            }
        )
    order = {"due": 0, "issued": 1, "not_due": 2}
    return sorted(rows, key=lambda row: order.get(row["status"], 3))
