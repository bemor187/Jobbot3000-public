# Card payments (Stripe, test mode)

Jobbot3000 can take card payments for the two paid plans through Stripe Checkout. Only Stripe **test mode** is supported: a live key (`sk_live_`) is refused and payments stay off. Turning on real payments is the owner's decision and needs a code change.

## What you need (owner steps)

1. A Stripe account. In the dashboard, stay in **Test mode**.
2. Two products with a **monthly recurring price** each, at the full price: "You apply" (`self_serve`) at $9 and "We apply" (`premium`) at $49. Copy each price id (`price_...`). Do not discount the prices themselves: the launch offer (50% off the first 3 months) is a coupon the app adds at checkout, made in Stripe the first time it is needed, or name your own with `JOBBOT_STRIPE_COUPON`.
3. A webhook endpoint pointing at `https://<your host>/api/v1/stripe/webhook`, sending `checkout.session.completed`, `invoice.paid` and `customer.subscription.deleted`. Copy its signing secret (`whsec_...`).
4. Your test secret key (`sk_test_...`).
5. **Customer Portal** (Settings → Billing → Customer portal): turn on *Cancel subscriptions* (at the end of the billing period), *Update payment methods* and *Invoice history*. The app's **Manage or cancel plan** button opens it, so people can cancel online.
6. **Customer emails** (Settings → Customer emails): turn on receipts for successful payments and the reminder before a subscription renews. Stripe then sends the receipt with the price, and the renewal reminders. Before changing a price for existing subscribers, email them 7 to 30 days ahead.

## Settings

Put these in the service's environment file, never in git:

```text
JOBBOT_STRIPE_SECRET_KEY=<sk_test_ key>
JOBBOT_STRIPE_WEBHOOK_SECRET=<whsec_ secret>
JOBBOT_STRIPE_PRICE_SELF_SERVE=<price id>
JOBBOT_STRIPE_PRICE_PREMIUM=<price id>
JOBBOT_PUBLIC_URL=https://<your host>
```

`/api/v1/health` reports `"payments": true` once all of them are set with a test key.

## Trying it on one machine

With the Stripe CLI: `stripe listen --forward-to localhost:8765/api/v1/stripe/webhook` prints a webhook secret to use. Pick a paid plan on the Plan screen, pay with the test card `4242 4242 4242 4242`, any future date and any CVC, and the plan changes when the webhook arrives.

## How it behaves

- Picking a paid plan first shows the renewal terms (launch price, then full price, renews monthly until cancelled, cancel online any time) with an unticked box. Checkout refuses to start until it is ticked, and the time of agreement is stored on the Stripe checkout and subscription.
- Picking a paid plan then opens Stripe Checkout. The plan changes only when the signed webhook confirms the payment, so the browser cannot grant itself a plan.
- Each payment and renewal is recorded with the profile and month (the same records the refund check uses).
- When a subscription ends, the profile returns to the free plan.
- Deleting a profile or account cancels its subscription first. If Stripe cannot be reached, the delete still happens and the response says to cancel it in Stripe.
- Without these settings, plan changes stay an operator step (`JOBBOT_OPERATOR_TOKEN`), as before.
