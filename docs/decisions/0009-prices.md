# 0009: Prices

Date: 2026-12-13

## Decision

- Free: free, 3 packets a day.
- Self-serve: $2 a month (US dollars).
- Premium: $4 a month (US dollars), with the monthly refund guarantee.

The owner set the two prices on 2026-12-13. Premium capacity stays at the default of 20 packets a month (`JOBBOT_PREMIUM_MONTHLY_CAPACITY`).

## How it is used

`engine/jobbot/billing.py` holds the defaults. `JOBBOT_PRICE_SELF_SERVE` and `JOBBOT_PRICE_PREMIUM` change them without a code change. `GET /api/v1/plans` returns them, and the Plan screen shows them.

No card is charged yet. A payment provider is still open (issue #2).
