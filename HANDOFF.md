# Handoff

**Claim rule (owner, 2026-12-30):** before changing any file, check open issues and PRs for an active `CLAIM` comment on it and post your own `CLAIM` comment first. The first claim on a file wins; if it is taken, pick another task. Rules: `AGENT_CLAIMS.md`. Shared logs (`CHANGELOG.md`, `HANDOFF.md`, `PROMOTION.md`) are never claimed: add only your own entry.

## Goal

Ship a local self-serve loop (profile to tailored resume and cover letter) and a written manual-apply process for the premium tier. No paid model tokens. No automated Indeed or LinkedIn submission.

## Done

- Contract v1.0.0 in `contracts/`. PR PR 1 (original private repository) merged into `main` on 2026-12-12 as `945a235`, after PRs #11 to #16, #21 to #24, #27, #28 and #30 merged into it. Contract version stays 1.0.0.
- Engine in `engine/`. `python -m pytest` on `main` at `70af39c` on 2026-12-12: 183 passed, 1 skipped (the live model test), 1 Starlette deprecation warning.
- Mobile UI in `web/`, including several job decisions on the phone, one profile question at a time, and saved packets per profile.
- Resume upload splits into employers that the user confirms (issue #5).
- A model draft that names an unknown employer is rejected (PR #14).
- Confirmation email code is in `engine/jobbot/mailer.py`. It is off until the `JOBBOT_SMTP_*` variables are set on the host. See decision 0008.
- PDF downloads are built in memory, and deleting a profile also removes its outbox files.
- API responses are tested against the contract schemas.
- The Plan screen links to the operator page, and the operator page links back (PR #33).
- Store connections close after each call (PR #36).
- Operator routes `GET /api/v1/operator/queue` and `GET /api/v1/operator/refunds/{period}` (premium only), and the operator page at `/operator.html`. Both need `x-jobbot-token` when `JOBBOT_OPERATOR_TOKEN` is set.
- When `JOBBOT_OPERATOR_TOKEN` is set, only the operator can move a profile to `self_serve` or `premium` (PR #40). After payment, the operator sends `PATCH /api/v1/profiles/{id}/tier` with the token. The token is compared in constant time (PR #39). A profile update that leaves `tier` out keeps the current tier (PR #43).
- `options.tier` on generate can't raise a profile above its stored tier without the operator token (PR #50).
- The refund guarantee is premium only, on the Plan screen check and `mark-refund` as well as the operator list (PR #48, decision 0003 update). Tier changes are kept by month, so a month is judged by the plan held during it (issue #109). Profiles saved before that have no history and use their current tier.
- The operator notes payments taken outside the app with `POST /api/v1/operator/payments` or the Payments form on the operator page. It moves no money and changes no tier (issue #109).
- Billing routes check `YYYY-MM` the same way, and a refund can't be marked for a month that hasn't started (PR #46).
- Confirming an application twice leaves the first outbox record alone (PR #52).
- The main page renders job text with `textContent`, not `innerHTML` (PR #54).
- A broken PDF or DOCX upload gets 422, and a DOCX that expands past `JOBBOT_MAX_DOCX_BYTES` (default 50 MB) gets 413 (PR #56).
- One address can make 5 new profiles a day (`JOBBOT_MAX_NEW_PROFILES_PER_DAY`), so fresh profiles can't reset the free limit. The operator token skips it. Behind a reverse proxy, set `JOBBOT_TRUST_PROXY=1` so the real address is used (issue #108).
- Paid work gets the local model before free work. A free request waits up to `JOBBOT_FREE_WAIT_SECONDS` (default 30), then gets the template.
- The operator loads postings found by hand on the operator page (Jobs section) and sees the best ones for each premium profile, with a button to queue each (issue #110). No job board is searched.
- A person can see their access code (the profile ID) on the Setup screen and open the profile on another device with it. People send it with payment so the operator can set the tier (issue #117). The code is the only key to a profile, as before.
- On the M3 Mac, `sh ops/mac/install-service.sh` keeps Jobbot3000 running at login with settings in `~/.jobbot3000/jobbot.env` (issue #118). It has not been run on the Mac yet.
- Backups: `python -m jobbot backup --to DIR` and `restore --from DIR`, steps and a daily cron line in `ops/BACKUP.md` (issue #111). No backup job is scheduled on any host yet.
- Decisions 0001 to 0009, privacy and terms drafts, manual apply steps, changelog, promotion note.
- No model is set up yet, and a better machine is planned (owner, 2026-12-12). Model work is tested against fake servers on 127.0.0.1:
  - An odd model reply falls back to the template instead of failing generate (PR #68).
  - `JOBBOT_MODEL_API=openai` uses an OpenAI-style local server such as llama.cpp, LM Studio or vLLM. Ollama stays the default (PR #72).
  - `JOBBOT_MODEL_TIMEOUT_SECONDS` (default 120; was 45 until llama-3.1-8b on the M3 needed 45-75s) limits one rewrite (PR #74).
  - `python -m jobbot model-check` reports the setup and runs one test rewrite through the honesty check (PR #76). Run it first on the new machine.
  - The ask box on the main page can have the local model word an answer from the profile's own lines. An answer that adds a number, a name or a banned claim is replaced by the profile's lines (PRs #82, #84).
  - Model-worded answers have their own daily limit, 3, 30 or 100 by plan, separate from packets (owner, 2026-12-12; PR #86). The usage route and plan line show them (PR #88).
- "Download my data" saves everything stored for a profile as one JSON file (PR #90).
- Ask questions are limited to 500 characters and operator notes to 1000 (PR #94). Job fields stay on one line in the confirmation email (PR #96).
- The confirmation email is tested over a real SMTP connection to a local test server (PR #70). It still stays off until a mailbox is set.
- Review server on the Pi named web is `jobbot-review.service` (enabled, `Restart=always`). Last checked 2026-12-12 at http://<pi-tailnet-ip>:8765 , before PR #1 merged. It has not been redeployed from `main` since. See `ops/REVIEW.md` and decision 0007.

## Next

- Choose a payment provider. Issue #2. Blocked on the owner.
- Send confirmations from the owner's Gmail address (chosen 2026-12-13, kept out of the repository): the owner creates a Gmail app password, then follow `ops/EMAIL.md` and run `python -m jobbot mail-check --to ...`. Issue #3. Do not invent SMTP secrets.
- The model will run on the owner's M3 Mac, which already has LM Studio (owner, 2026-12-13): follow `ops/MODEL_ON_MAC.md`, run `python -m jobbot model-check`, then the live test. Issue #4.
- The Pi review setup is expected to be redone (owner, 2026-12-12), so it is not being kept up to date. Its unit file sets no operator token.

## Open issues

- issue 2 (original private repository) payment provider
- issue 3 (original private repository) SMTP on the host
- issue 4 (original private repository) live model test

## Review

http://<pi-tailnet-ip>:8765 on the tailnet. The unit starts on boot and after a crash. Decision: `docs/decisions/0007-review-service.md`.
