# 0003 — When the monthly refund is due

Date: 2026-12-12
Status: accepted

## Context

The docs disagree. README and the project brief say a full refund when no jobs are found and no applications are submitted. TEAMS.md says zero applications submitted is enough. BUILDING_BLOCKS.md says "no jobs found / no work done."

## Decision

Follow the user brief and the README. For a billing period `YYYY-MM`, a refund is due only when both counts are zero:

- qualifying jobs, status `to_apply` or `manual_review`
- rows in status `applied`

Skipped jobs do not count as found. `package_ready` without a recorded confirmation does not count as submitted. A human marks the refund sent. The app does not move money.

## Consequences

A quiet month with no matches is refundable. A month where we found fits and the person chose not to submit is not. Billing code and the Plan screen use this same function.

## Update 2026-12-12: premium only

The guarantee is part of the premium plan. The owner decided on 2026-12-12 that both the operator refund list and the per-profile check cover premium profiles only. A free or self-serve profile gets `status: not_premium` and is never due. The check uses the profile's current tier because tier history is not stored, so a profile that left premium is judged by its tier today. A refund already recorded still shows as `issued`.

## Update 2026-12-13: the plan held that month

Tier changes are now stored with their month (issue #109). A month counts as premium when the profile was premium at any point in it, or when a premium payment is recorded for it. A profile that left premium in December is still judged as premium for November and for December. A profile that joined premium in December is not premium for November. Profiles saved before tier history was kept have no rows, so their current tier stands in, as before.
