# 0009: Prices

Date: 2026-12-13, changed 2026-12-14

## Decision

- Free: free, 3 packets a day.
- Self-serve: $9 a month (US dollars).
- Premium: $49 a month (US dollars), with the monthly refund guarantee.
- Launch offer: 50% off each subscriber's first 3 months, so $4.50 and $24.50 a month. The full price starts with the fourth month. It applies to a profile's first subscription only.

The owner set these prices on 2026-12-14, replacing $2 and $4 from 2026-12-13. Prices will change as the product grows. Premium capacity stays at the default of 20 packets a month (`JOBBOT_PREMIUM_MONTHLY_CAPACITY`); no per-subscriber application limit is set for now.

## How it is used

`engine/jobbot/billing.py` holds the defaults. `JOBBOT_PRICE_SELF_SERVE` and `JOBBOT_PRICE_PREMIUM` change the full prices, `JOBBOT_LAUNCH_DISCOUNT_PERCENT` (0 turns the offer off) and `JOBBOT_LAUNCH_MONTHS` change the offer, all without a code change. `GET /api/v1/plans` returns each plan's full price and its `launch_offer`, and the Plan screen shows a 50% OFF badge, the full price crossed out beside the sale price, and "First 3 months, then $9 a month" (or $49).

With Stripe on (test mode, issue #156), checkout for a profile's first subscription carries a coupon of 50% off, repeating for 3 months. The app makes that coupon in Stripe once (`jobbot-launch-50off-3mo`) unless `JOBBOT_STRIPE_COUPON` names one made by hand. The Stripe prices themselves must be $9 and $49 a month, matching these defaults.
