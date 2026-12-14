# 0005 — Manual apply process

Date: 2026-12-12
Status: accepted

## Context

Premium means a person submits applications. Indeed and LinkedIn must not be automated. The legacy bot logged `applied` only after a confirmation was seen, and it kept the exact resume and letter used.

## Decision

1. Matching and generation never open a browser and never post a form.
2. The premium queue writes status `package_ready` and the Markdown that would be sent.
3. Status `applied` is set only by `POST /api/v1/applications/{id}/confirm` after the operator types what they saw on the confirmation screen.
4. That call writes `data/outbox/{id}.md` with the job URL and the exact documents. It does not send email.
5. Credentials for employer sites are not stored. The operator signs in themselves.

The operator steps are in `ops/MANUAL_APPLY.md`.

## Consequences

SMTP credentials and a payment provider are still required before a customer is charged or emailed. The queue, the confirmation record, and the refund counts work without them.
