"""Card payments through Stripe Checkout, in test mode only (issue 156, part of issue 2).

Off until JOBBOT_STRIPE_SECRET_KEY, JOBBOT_STRIPE_WEBHOOK_SECRET and a price id for each paid
plan are set. Live keys are refused: the owner has not chosen to take real payments yet.
Keys come from settings and never go in git.

Flow: the app asks Stripe for a Checkout page for one profile and plan and sends the person
there. Stripe calls the webhook when the payment completes, a renewal is paid or the
subscription ends; the webhook is signed, checked, and handled once per event. Only the
webhook changes a tier, so a person cannot give themselves a paid plan from the browser.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from jobbot import store

PLANS = ("self_serve", "premium")
TOLERANCE_SECONDS = 300


class PaymentError(Exception):
    """Payments are off or Stripe refused. The message is safe to show."""


def _api_base() -> str:
    return os.environ.get("JOBBOT_STRIPE_API_BASE", "https://api.stripe.com").rstrip("/")


def secret_key() -> str:
    return os.environ.get("JOBBOT_STRIPE_SECRET_KEY", "").strip()


def webhook_secret() -> str:
    return os.environ.get("JOBBOT_STRIPE_WEBHOOK_SECRET", "").strip()


def price_id(plan: str) -> str:
    return os.environ.get(f"JOBBOT_STRIPE_PRICE_{plan.upper()}", "").strip()


def live_key_set() -> bool:
    return secret_key().startswith(("sk_live_", "rk_live_"))


def status() -> dict:
    """For /health: on only with a test key, a webhook secret and both prices."""
    key = secret_key()
    problems = []
    if not key:
        problems.append("JOBBOT_STRIPE_SECRET_KEY is not set")
    elif live_key_set():
        problems.append("a live Stripe key is set; only test keys (sk_test_) are accepted")
    elif not key.startswith(("sk_test_", "rk_test_")):
        problems.append("JOBBOT_STRIPE_SECRET_KEY is not a Stripe test key")
    if not webhook_secret():
        problems.append("JOBBOT_STRIPE_WEBHOOK_SECRET is not set")
    for plan in PLANS:
        if not price_id(plan):
            problems.append(f"JOBBOT_STRIPE_PRICE_{plan.upper()} is not set")
    return {"enabled": not problems, "mode": "test", "problems": problems}


def _post(path: str, fields: dict, method: str = "POST") -> dict:
    data = urllib.parse.urlencode(fields).encode("utf-8") if fields else None
    request = urllib.request.Request(f"{_api_base()}{path}", data=data, method=method)
    request.add_header("Authorization", f"Bearer {secret_key()}")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            message = json.loads(error.read().decode("utf-8")).get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            message = ""
        raise PaymentError(f"Stripe refused the request (HTTP {error.code}). {message}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise PaymentError("Stripe could not be reached. Try again in a minute.") from None


def _first_subscription(profile_id: str) -> bool:
    """True when this profile has never had a Stripe subscription, so the launch offer applies."""
    with store.connect() as connection:
        row = connection.execute("SELECT 1 FROM stripe_subscriptions WHERE profile_id = ? LIMIT 1", (profile_id,)).fetchone()
    return row is None


def _get(path: str) -> dict | None:
    """GET from Stripe. None on 404."""
    request = urllib.request.Request(f"{_api_base()}{path}", method="GET")
    request.add_header("Authorization", f"Bearer {secret_key()}")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise PaymentError(f"Stripe refused the request (HTTP {error.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise PaymentError("Stripe could not be reached. Try again in a minute.") from None


def launch_coupon() -> str | None:
    """The Stripe coupon for the launch offer (percent off for the first months), made once if missing.
    JOBBOT_STRIPE_COUPON names a coupon made by hand instead. None when the offer is off."""
    from jobbot import billing

    percent, months = billing.launch_percent(), billing.launch_months()
    if percent == 0:
        return None
    named = os.environ.get("JOBBOT_STRIPE_COUPON", "").strip()
    if named:
        return named
    coupon_id = f"jobbot-launch-{percent}off-{months}mo"
    if _get(f"/v1/coupons/{coupon_id}") is None:
        _post(
            "/v1/coupons",
            {
                "id": coupon_id,
                "percent_off": str(percent),
                "duration": "repeating",
                "duration_in_months": str(months),
                "name": f"Launch offer: {percent}% off the first {months} months",
            },
        )
    return coupon_id


def checkout_url(profile_id: str, plan: str, return_base: str, consent_at: str = "") -> str:
    """A Stripe Checkout page for a monthly subscription to the plan."""
    current = status()
    if not current["enabled"]:
        raise PaymentError("Card payments are not set up on this server.")
    if plan not in PLANS:
        raise PaymentError("plan must be self_serve or premium")
    base = return_base.rstrip("/")
    fields = {}
    coupon = launch_coupon() if _first_subscription(profile_id) else None
    if coupon:
        fields["discounts[0][coupon]"] = coupon
    session = _post(
        "/v1/checkout/sessions",
        {
            **fields,
            "mode": "subscription",
            "line_items[0][price]": price_id(plan),
            "line_items[0][quantity]": "1",
            "client_reference_id": profile_id,
            "metadata[profile_id]": profile_id,
            "metadata[plan]": plan,
            "subscription_data[metadata][profile_id]": profile_id,
            "subscription_data[metadata][plan]": plan,
            "metadata[renewal_terms_agreed_at]": consent_at,
            "subscription_data[metadata][renewal_terms_agreed_at]": consent_at,
            "success_url": f"{base}/?checkout=success",
            "cancel_url": f"{base}/?checkout=cancelled",
        },
    )
    url = session.get("url")
    if not url:
        raise PaymentError("Stripe did not return a checkout page.")
    return url


def verify(payload: bytes, header: str, now: float | None = None) -> dict:
    """The event, if the Stripe-Signature header matches the webhook secret and is recent."""
    secret = webhook_secret()
    if not secret:
        raise PaymentError("Webhook secret is not set.")
    parts = {}
    signatures = []
    for item in (header or "").split(","):
        name, _, value = item.strip().partition("=")
        if name == "v1":
            signatures.append(value)
        elif name:
            parts[name] = value
    try:
        stamp = int(parts.get("t", ""))
    except ValueError:
        raise PaymentError("Bad signature header.") from None
    if abs((now or time.time()) - stamp) > TOLERANCE_SECONDS:
        raise PaymentError("Signature is too old.")
    expected = hmac.new(secret.encode("utf-8"), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, given) for given in signatures):
        raise PaymentError("Signature does not match.")
    return json.loads(payload.decode("utf-8"))


def _first_time(event_id: str) -> bool:
    with store.connect() as connection:
        try:
            connection.execute("INSERT INTO stripe_events (id, received_at) VALUES (?, ?)", (event_id, store.now_stamp()))
        except Exception:  # sqlite3.IntegrityError: seen before
            return False
    return True


def _remember_subscription(subscription_id: str, profile_id: str, plan: str, state: str, customer_id: str | None = None) -> None:
    with store.connect() as connection:
        connection.execute(
            """
            INSERT INTO stripe_subscriptions (subscription_id, profile_id, plan, status, updated_at, customer_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(subscription_id) DO UPDATE SET status = excluded.status, plan = excluded.plan,
              updated_at = excluded.updated_at, customer_id = COALESCE(excluded.customer_id, stripe_subscriptions.customer_id)
            """,
            (subscription_id, profile_id, plan, state, store.now_stamp(), customer_id),
        )


def customer_for(profile_id: str) -> str | None:
    """The Stripe customer of the profile's latest subscription, if any."""
    with store.connect() as connection:
        row = connection.execute(
            "SELECT customer_id FROM stripe_subscriptions WHERE profile_id = ? AND customer_id IS NOT NULL ORDER BY updated_at DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
    return row["customer_id"] if row else None


def portal_url(profile_id: str, return_url: str) -> str:
    """Stripe's hosted Customer Portal: cancel, change card, see receipts (issue 170)."""
    if not status()["enabled"]:
        raise PaymentError("Card payments are not set up on this server.")
    customer = customer_for(profile_id)
    if not customer:
        raise PaymentError("There is no paid plan to manage on this profile.")
    session = _post("/v1/billing_portal/sessions", {"customer": customer, "return_url": return_url})
    url = session.get("url")
    if not url:
        raise PaymentError("Stripe did not return a page to manage the plan.")
    return url


def _subscription(subscription_id: str) -> dict | None:
    with store.connect() as connection:
        row = connection.execute("SELECT * FROM stripe_subscriptions WHERE subscription_id = ?", (subscription_id,)).fetchone()
    return dict(row) if row else None


def subscriptions_for(profile_id: str) -> list[dict]:
    with store.connect() as connection:
        rows = connection.execute(
            "SELECT * FROM stripe_subscriptions WHERE profile_id = ? AND status != 'canceled'", (profile_id,)
        ).fetchall()
    return [dict(row) for row in rows]


def _amount(cents: object) -> str:
    try:
        return f"{int(cents) / 100:.2f}"
    except (TypeError, ValueError):
        return "0.00"


def handle(event: dict) -> str:
    """Apply one verified event. Returns what was done, for the log and the tests."""
    event_id = str(event.get("id") or "")
    if not event_id or not _first_time(event_id):
        return "duplicate"
    kind = event.get("type")
    data = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed":
        metadata = data.get("metadata") or {}
        profile_id = data.get("client_reference_id") or metadata.get("profile_id")
        plan = metadata.get("plan")
        if plan not in PLANS or not profile_id or store.get_profile(profile_id) is None:
            return "ignored"
        if data.get("subscription"):
            customer = str(data["customer"]) if data.get("customer") else None
            _remember_subscription(str(data["subscription"]), profile_id, plan, "active", customer)
        store.set_tier(profile_id, plan)
        store.record_payment(
            profile_id, store.current_period(), plan, _amount(data.get("amount_total")), f"Stripe checkout {data.get('id', '')}"
        )
        return f"{profile_id} now {plan}"
    if kind == "invoice.paid" and data.get("billing_reason") == "subscription_cycle":
        known = _subscription(str(data.get("subscription") or ""))
        if not known:
            return "ignored"
        store.record_payment(
            known["profile_id"], store.current_period(), known["plan"], _amount(data.get("amount_paid")), f"Stripe renewal {data.get('id', '')}"
        )
        return f"{known['profile_id']} renewed"
    if kind == "customer.subscription.deleted":
        known = _subscription(str(data.get("id") or ""))
        if not known:
            return "ignored"
        _remember_subscription(known["subscription_id"], known["profile_id"], known["plan"], "canceled")
        if store.get_profile(known["profile_id"]) is not None and not subscriptions_for(known["profile_id"]):
            store.set_tier(known["profile_id"], "free")
        return f"{known['profile_id']} back to free"
    return "ignored"


def cancel_for_profile(profile_id: str) -> list[str]:
    """Cancel the profile's Stripe subscriptions before its data is deleted. Returns problems."""
    problems = []
    for row in subscriptions_for(profile_id):
        if not secret_key() or live_key_set():
            problems.append(f"Subscription {row['subscription_id']} could not be cancelled here; cancel it in Stripe.")
            continue
        try:
            _post(f"/v1/subscriptions/{urllib.parse.quote(row['subscription_id'])}", {}, method="DELETE")
        except PaymentError as exc:
            problems.append(f"Subscription {row['subscription_id']}: {exc} Cancel it in Stripe.")
    return problems
