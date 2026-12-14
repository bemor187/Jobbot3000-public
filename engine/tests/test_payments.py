"""Stripe Checkout in test mode, a signed webhook, and the monthly packet limit (issue 156)."""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from jobbot import billing, payments, store
from test_engine import _job, client, jobs, profile  # noqa: F401  (pytest fixtures)

WEBHOOK_SECRET = "whsec_" + "unit_test_value"


class FakeStripe(BaseHTTPRequestHandler):
    seen: list = []
    coupons: set = set()

    def log_message(self, *args):
        pass

    def _reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(length).decode())
        FakeStripe.seen.append(("POST", self.path, self.headers.get("Authorization"), form))
        if self.path == "/v1/billing_portal/sessions":
            self._reply({"id": "bps_1", "url": "https://billing.stripe.test/p/session/bps_1"})
            return
        if self.path == "/v1/coupons":
            FakeStripe.coupons.add(form["id"][0])
            self._reply({"id": form["id"][0]})
            return
        self._reply({"id": "cs_test_1", "url": "https://checkout.stripe.test/c/pay/cs_test_1"})

    def do_GET(self):
        FakeStripe.seen.append(("GET", self.path, self.headers.get("Authorization"), {}))
        coupon = self.path.rsplit("/", 1)[-1]
        if self.path.startswith("/v1/coupons/") and coupon in FakeStripe.coupons:
            self._reply({"id": coupon})
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_DELETE(self):
        FakeStripe.seen.append(("DELETE", self.path, self.headers.get("Authorization"), {}))
        self._reply({"id": self.path.rsplit("/", 1)[-1], "status": "canceled"})


@pytest.fixture()
def stripe(monkeypatch):
    FakeStripe.seen = []
    FakeStripe.coupons = set()
    monkeypatch.delenv("JOBBOT_LAUNCH_DISCOUNT_PERCENT", raising=False)
    monkeypatch.delenv("JOBBOT_LAUNCH_MONTHS", raising=False)
    monkeypatch.delenv("JOBBOT_STRIPE_COUPON", raising=False)
    monkeypatch.setenv("JOBBOT_WE_APPLY_OPEN", "1")  # these tests cover Stripe, not the hold (issue 177)
    server = HTTPServer(("127.0.0.1", 0), FakeStripe)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("JOBBOT_STRIPE_API_BASE", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("JOBBOT_STRIPE_SECRET_KEY", "sk_test_" + "unit")
    monkeypatch.setenv("JOBBOT_STRIPE_WEBHOOK_SECRET", WEBHOOK_SECRET)
    monkeypatch.setenv("JOBBOT_STRIPE_PRICE_SELF_SERVE", "price_self")
    monkeypatch.setenv("JOBBOT_STRIPE_PRICE_PREMIUM", "price_premium")
    yield FakeStripe
    server.shutdown()


def _signed(event: dict, secret: str = WEBHOOK_SECRET, stamp: int | None = None) -> tuple[bytes, dict]:
    payload = json.dumps(event).encode()
    stamp = stamp or int(time.time())
    signature = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, {"Stripe-Signature": f"t={stamp},v1={signature}", "Content-Type": "application/json"}


def _post_event(client, event, **kwargs):
    payload, headers = _signed(event, **kwargs)
    return client.post("/api/v1/stripe/webhook", content=payload, headers=headers)


def _completed(profile_id, plan="self_serve", event_id="evt_1"):
    return {
        "id": event_id,
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_1",
                "client_reference_id": profile_id,
                "metadata": {"profile_id": profile_id, "plan": plan},
                "subscription": "sub_1",
                "customer": "cus_1",
                "amount_total": 200,
            }
        },
    }


def test_payments_are_off_without_settings(client, profile):
    assert client.get("/api/v1/health").json()["payments"] is False
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    response = client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "self_serve", "consent": True})
    assert response.status_code == 503


def test_live_keys_are_refused(stripe, monkeypatch, client):
    monkeypatch.setenv("JOBBOT_STRIPE_SECRET_KEY", "sk_live_" + "unit")
    current = payments.status()
    assert current["enabled"] is False
    assert any("live" in problem for problem in current["problems"])
    assert client.get("/api/v1/health").json()["payments"] is False


def test_checkout_asks_stripe_for_a_subscription_page(stripe, client, profile):
    assert client.get("/api/v1/health").json()["payments"] is True
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    response = client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "premium", "consent": True})
    assert response.status_code == 200, response.text
    assert response.json()["url"].startswith("https://checkout.stripe.test/")
    method, path, auth, form = stripe.seen[-1]
    assert (method, path, auth) == ("POST", "/v1/checkout/sessions", "Bearer sk_test_unit")
    assert form["discounts[0][coupon]"] == ["jobbot-launch-50off-3mo"]
    assert form["mode"] == ["subscription"]
    assert form["line_items[0][price]"] == ["price_premium"]
    assert form["client_reference_id"] == [profile_id]
    assert form["success_url"][0].endswith("/?checkout=success")
    # Asking for checkout changes nothing; only the webhook does.
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "free"


def test_checkout_rejects_free_and_unknown_plans(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    assert client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "free", "consent": True}).status_code == 422
    assert client.post("/api/v1/checkout", json={"profile_id": "nope", "plan": "premium", "consent": True}).status_code == 404


def test_paid_webhook_sets_the_tier_and_records_the_payment_once(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    first = _post_event(client, _completed(profile_id))
    assert first.status_code == 200, first.text
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "self_serve"
    assert _post_event(client, _completed(profile_id)).json()["result"] == "duplicate"
    paid = store.payments_for(profile_id, store.current_period())
    assert [(row["plan"], row["amount"]) for row in paid] == [("self_serve", "2.00")]


def test_renewal_and_cancellation(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    _post_event(client, _completed(profile_id, plan="premium"))
    renewal = {
        "id": "evt_2",
        "type": "invoice.paid",
        "data": {"object": {"id": "in_1", "subscription": "sub_1", "billing_reason": "subscription_cycle", "amount_paid": 400}},
    }
    assert _post_event(client, renewal).json()["result"] == f"{profile_id} renewed"
    assert len(store.payments_for(profile_id, store.current_period())) == 2
    ended = {"id": "evt_3", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_1"}}}
    assert _post_event(client, ended).json()["result"] == f"{profile_id} back to free"
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "free"


@pytest.mark.parametrize("problem", ["wrong secret", "old", "no header", "tampered"])
def test_forged_or_stale_webhooks_are_refused(stripe, client, profile, problem):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    event = _completed(profile_id, plan="premium")
    if problem == "wrong secret":
        response = _post_event(client, event, secret="whsec_" + "other")
    elif problem == "old":
        response = _post_event(client, event, stamp=int(time.time()) - 3600)
    elif problem == "no header":
        response = client.post("/api/v1/stripe/webhook", content=json.dumps(event).encode())
    else:
        payload, headers = _signed(event)
        response = client.post("/api/v1/stripe/webhook", content=payload.replace(b"premium", b"self_serve"), headers=headers)
    assert response.status_code == 400
    assert client.get(f"/api/v1/profiles/{profile_id}").json()["tier"] == "free"


def test_deleting_a_profile_cancels_its_subscription(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    _post_event(client, _completed(profile_id))
    deleted = client.delete(f"/api/v1/profiles/{profile_id}")
    assert deleted.status_code == 200
    assert deleted.json()["warnings"] == []
    assert ("DELETE", "/v1/subscriptions/sub_1", "Bearer sk_test_unit", {}) in stripe.seen


def test_monthly_limit(client, profile, jobs, monkeypatch):
    monkeypatch.setenv("JOBBOT_RATE_FREE", "100")
    monkeypatch.setenv("JOBBOT_MONTHLY_FREE", "2")
    assert next(plan for plan in billing.plans() if plan["tier"] == "free")["packets_per_month"] == 2
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    period = store.current_period()
    with store.connect() as connection:
        connection.execute("INSERT INTO usage (profile_id, day, count) VALUES (?, ?, 2)", (profile_id, f"{period}-01"))
    body = {"profile_id": profile_id, "job": _job(jobs, "CNC Machinist"), "options": {"use_ollama": False}}
    response = client.post("/api/v1/generate", json=body)
    assert response.status_code == 429
    assert "Monthly limit" in response.json()["detail"]
    month = client.get(f"/api/v1/usage/{profile_id}").json()["month"]
    assert month == {"used": 2, "limit": 2, "remaining": 0}


def test_launch_coupon_is_made_once_and_only_for_a_first_subscription(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "self_serve", "consent": True})
    made = [form for method, path, _, form in stripe.seen if (method, path) == ("POST", "/v1/coupons")]
    assert made == [
        {
            "id": ["jobbot-launch-50off-3mo"],
            "percent_off": ["50"],
            "duration": ["repeating"],
            "duration_in_months": ["3"],
            "name": ["Launch offer: 50% off the first 3 months"],
        }
    ]
    client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "premium", "consent": True})
    assert sum(1 for method, path, _, _ in stripe.seen if (method, path) == ("POST", "/v1/coupons")) == 1

    # After a subscription, a later checkout pays full price.
    _post_event(client, _completed(profile_id))
    client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "premium", "consent": True})
    assert "discounts[0][coupon]" not in stripe.seen[-1][3]


def test_coupon_settings(stripe, client, profile, monkeypatch):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    monkeypatch.setenv("JOBBOT_STRIPE_COUPON", "owner-made-coupon")
    client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "premium", "consent": True})
    assert stripe.seen[-1][3]["discounts[0][coupon]"] == ["owner-made-coupon"]
    monkeypatch.setenv("JOBBOT_LAUNCH_DISCOUNT_PERCENT", "0")
    client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "premium", "consent": True})
    assert "discounts[0][coupon]" not in stripe.seen[-1][3]


def test_checkout_needs_the_renewal_consent(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    refused = client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "self_serve"})
    assert refused.status_code == 422
    assert "renewal terms" in refused.json()["detail"]
    assert not [seen for seen in stripe.seen if seen[1] == "/v1/checkout/sessions"]
    client.post("/api/v1/checkout", json={"profile_id": profile_id, "plan": "self_serve", "consent": True})
    form = stripe.seen[-1][3]
    assert form["metadata[renewal_terms_agreed_at]"][0]


def test_customer_portal_for_cancelling_online(stripe, client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    none_yet = client.post("/api/v1/billing-portal", json={"profile_id": profile_id})
    assert none_yet.status_code == 409
    _post_event(client, _completed(profile_id))
    opened = client.post("/api/v1/billing-portal", json={"profile_id": profile_id})
    assert opened.status_code == 200, opened.text
    assert opened.json()["url"].startswith("https://billing.stripe.test/")
    method, path, _, form = stripe.seen[-1]
    assert (method, path) == ("POST", "/v1/billing_portal/sessions")
    assert form["customer"] == ["cus_1"]
    assert form["return_url"][0].endswith("/")
    assert client.post("/api/v1/billing-portal", json={"profile_id": "nope"}).status_code == 404


def test_portal_is_off_without_payments(client, profile):
    profile_id = client.post("/api/v1/profiles", json={"profile": profile}).json()["id"]
    assert client.post("/api/v1/billing-portal", json={"profile_id": profile_id}).status_code == 503


def test_plan_screen_shows_renewal_terms_and_a_cancel_button():
    from jobbot.paths import WEB

    page = (WEB / "index.html").read_text(encoding="utf-8")
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'id="renewal-consent" type="checkbox">' in page and "checked" not in page.split('id="renewal-consent"')[1].split(">")[0]
    assert ">Manage or cancel plan<" in page
    assert "renews automatically every month" in script
    assert "then ${full}" in script
    assert "consent: true" in script
