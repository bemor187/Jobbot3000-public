# Shared contract v1.0.0

This is the handoff between Team A (engine and operations) and Team B (product surface). Either side can change a track without waiting, as long as payloads still validate against these schemas.

Contract version: `1.0.0`. Bump the minor number when a field is added. Bump the major number when a field is renamed or removed.

## Files

| File | What it is |
| --- | --- |
| `master-profile.schema.json` | Profile stored once and reused for every job |
| `job-posting.schema.json` | One job the user pasted or an operator queued |
| `generate-request.schema.json` | Envelope for "make materials for this profile and job" |
| `generate-response.schema.json` | Markdown packet, honesty result, and match decision |
| `application-record.schema.json` | Manual-apply queue row |

JSON Schema draft 2020-12. The live HTTP shape is also at `GET /openapi.json` when the API is running.

## Master profile

Required objects: `identity.full_name`, `compensation` (annual floor and desired pay), `location.home_city`, `experience`, `education`, `skills`, `honesty`.

- Programs and tools are `skills[].items` plus the optional flat `programs` array.
- Each experience entry is an employer (or a non-employer project when `is_employer` is false), titles, and verified bullets.
- Set `omit_dates: true` when a start year is not confirmed. The generator must not print a year for that entry.
- `honesty.never_claim`, `honesty.not_held`, and `honesty.needs_confirmation` are banned claims unless the sentence negates them ("I do not have…", "entry level in…").
- `honesty.rules` is for humans and for the model prompt. The checker still enforces the lists.

Contact values may be placeholders such as `{{EMAIL}}`. Do not invent a real address, phone, or email.

An example that validates is `engine/fixtures/example-profile.json`. It is a fictional person, Jordan Rivera, with made-up employers, schools and dates; the street, ZIP, phone, and email are placeholders.

## Job posting

Required: `title`, `description`. Pay may be `pay_annual`, `pay_hourly`, or a `$70,000` / `$34/hr` phrase inside `description` or `pay_text`. `operator_approved: true` records a human override to prepare a packet even when the score or the floor would hold it.

## Generate handoff

Provide `profile` or `profile_id`, plus `job`.

### File

```text
python -m jobbot.cli generate --profile profile.json --job job.json --out ./out
```

The folder receives `resume.md`, `cover_letter.md`, `notes.md`, `result.json`, `resume.pdf`, and `cover_letter.pdf`.

### HTTP

`POST /api/v1/generate`

```json
{
  "contract_version": "1.0.0",
  "profile_id": "uuid",
  "job": {
    "title": "CNC Machinist",
    "company": "Example Shop",
    "location": "Fort Pierce, FL",
    "description": "Program and operate CNC mills. $75,000 per year."
  },
  "options": { "use_ollama": true }
}
```

`POST /api/v1/generate` also accepts a full `profile` object instead of `profile_id` for a stateless call. The stateless call does not write the database and does not count against a rate limit.

Other routes the UI uses:

| Method | Path | Role |
| --- | --- | --- |
| GET | `/api/v1/health` | Process up, contract version, whether the local model answered (`ollama`), which protocol it speaks (`model_api`: `ollama`, `openai`, or null for an unknown setting), whether email is configured (`email`) |
| GET | `/api/v1/demo-profile` | Sanitized example profile |
| GET | `/api/v1/sample-jobs` | Jobs for the review UI |
| POST | `/api/v1/parse` | Multipart `file` (PDF, DOCX, or TXT) to text, a draft profile, and suggested `roles` (one per job found, copied from the upload, each with `needs_review` reasons). Roles are not stored until the person ticks them. 413 over 8 MB or a DOCX that expands past `JOBBOT_MAX_DOCX_BYTES` (default 50 MB). 422 for a PDF or DOCX that can't be read |
| POST | `/api/v1/profiles` | Validate and store. Body `{ "profile", "tier" }`. A paid `tier` needs `x-jobbot-token` when `JOBBOT_OPERATOR_TOKEN` is set. 429 after `JOBBOT_MAX_NEW_PROFILES_PER_DAY` new profiles from one address in a day, unless the operator token is sent |
| GET | `/api/v1/profiles/{id}` | Decrypt and return |
| PUT | `/api/v1/profiles/{id}` | Replace profile JSON. Body `{ "profile", "tier"? }`. Leaving `tier` out keeps the current tier |
| PATCH | `/api/v1/profiles/{id}/tier` | `free`, `self_serve`, or `premium`. Moving to a paid tier needs `x-jobbot-token` when `JOBBOT_OPERATOR_TOKEN` is set |
| GET | `/api/v1/profiles/{id}/export` | Download everything stored for the profile as one JSON file |
| DELETE | `/api/v1/profiles/{id}` | Delete profile, documents, matches, applications, usage |
| POST | `/api/v1/ask` | Answer a question from the profile only. With `options.use_model: true` the local model may phrase the answer from the same profile lines (see Model answers) |
| POST | `/api/v1/match` | Score a list of jobs |
| GET | `/api/v1/documents?profile_id=` | That profile's saved packets, newest first: `id`, `title`, `company`, `decision`, `created_at` |
| GET | `/api/v1/documents/{id}` | Stored packet |
| GET | `/api/v1/documents/{id}/resume.pdf` | PDF rendered from the stored Markdown |
| GET | `/api/v1/documents/{id}/cover-letter.pdf` | PDF rendered from the stored Markdown |
| POST | `/api/v1/applications` | Premium queue. Builds a packet and sets `package_ready` |
| POST | `/api/v1/applications/{id}/confirm` | Human saw a confirmation. Sets `applied`, writes the outbox, and emails it when SMTP is set. Returns `email_status` |
| POST | `/api/v1/applications/{id}/send-email` | Operator retry. Emails the outbox file of an `applied` row that has not been sent |
| GET | `/api/v1/applications?profile_id=` | Queue for that profile |
| GET | `/api/v1/billing/{profile_id}/{period}` | Refund evaluation for `YYYY-MM`. `status` is `due`, `not_due`, `issued`, or `not_premium` for a profile that was not on the premium plan in that month. `premium_during_period` says whether it was, and `payments` lists payments recorded for the month (plan, amount, time, no note) |
| POST | `/api/v1/billing/{profile_id}/{period}/mark-refund` | Operator notes that the refund was sent. 409 for a month that has not started, a profile not on the premium plan, or a month that is not due |
| GET | `/api/v1/operator/queue` | Operator. Every `package_ready` row across profiles, oldest first, plus this month's `capacity`, `used`, and `applied_this_period`. No packet text |
| GET | `/api/v1/ready` | 200 `{ "ready": true, "checks" }` when the database writes and reads back, the key decrypts and the disk has room; 503 otherwise. The model is reported, not required |
| GET | `/api/v1/plans` | Each tier's monthly price in US dollars, packets a day, and whether the refund guarantee applies |
| GET | `/api/v1/usage/{profile_id}` | Packets and model-worded answers used today |
| GET | `/api/v1/operator/refunds/{period}` | Operator. Refund evaluation for every profile that was `premium` in `YYYY-MM`, rows with `status: due` first, each with `paid`. Same rule as the per-profile route |
| POST | `/api/v1/operator/jobs` | Operator. Load postings found by hand: `{ "jobs": [...] }` in the job-posting shape, or `{ "csv": "..." }` with `title` and `description` columns (`company`, `location`, `country`, `url`, `pay_text`, `category` optional). At most 500. Returns `added`, `duplicates`, `errors` (1-based `row` and message) and `total`. The same title, company, location and description is stored once |
| GET | `/api/v1/operator/jobs` | Operator. The loaded postings (id, title, company, time) |
| DELETE | `/api/v1/operator/jobs/{id}` | Operator. Remove a loaded posting |
| GET | `/api/v1/operator/matches?limit=5` | Operator. For each `premium` profile, the best loaded postings by match score (1 to 20, default 5), leaving out skipped ones and ones already queued for it. Empty when premium capacity is full. Records no matches, so it does not change the refund check |
| POST | `/api/v1/operator/payments` | Operator. Note a payment taken outside the app. Body `{ "profile_id", "period", "plan", "amount", "note"? }`, `plan` is `self_serve` or `premium`, `amount` in US dollars. Changes no tier and moves no money |
| POST | `/api/v1/checkout` | Body `{ "profile_id", "plan", "consent" }`; 422 unless `consent` is true (the renewal terms were agreed to), plan `self_serve` or `premium`. Returns `{ "url" }` of a Stripe Checkout page (test mode). 503 when payments are not set up. Changes no tier |
| POST | `/api/v1/billing-portal` | Body `{ "profile_id" }`. Returns `{ "url" }` of Stripe's Customer Portal to cancel, change the card or see receipts. 409 when the profile never paid, 503 when payments are off |
| POST | `/api/v1/stripe/webhook` | Stripe only. Signed with `JOBBOT_STRIPE_WEBHOOK_SECRET`; 400 on a bad or stale signature. Paid checkout sets the tier and records the payment, renewals record a payment, a cancelled subscription returns the profile to free. Each event is handled once |
| POST | `/api/v1/account/signup` | Only with `JOBBOT_ACCOUNTS=1` (else 404). Body `{ "email", "password", "agree", "adult" }`; both must be true (18 or older, agrees to the current terms and privacy policy, whose versions are stored). Sets the session cookie. 422 on a bad email, a short password or a taken email |
| POST | `/api/v1/account/signin` | Same body. 401 with one message for any wrong email or password; 429 after `JOBBOT_MAX_SIGNIN_FAILURES_PER_DAY` failures from one address |
| POST | `/api/v1/account/signout` | Ends the session |
| GET | `/api/v1/account` | `{ "email", "profile_id" }` for the signed-in account; 401 when signed out |
| DELETE | `/api/v1/account` | Body `{ "password" }`. Deletes the account, its sessions and its profile with everything under it |
| GET | `/api/v1/operator/payments/{profile_id}` | Operator. Every payment recorded for the profile, with notes |

## Documents

Markdown is the source of truth. PDF is a rendering of that Markdown (US Letter, Helvetica).

Resume order: name, contact line, headline (`{job title} – {verified strengths}`), summary, experience (relevant roles first; weaker roles collapsed to an `Earlier:` line), skills, education.

Cover letter: date, greeting `Dear Hiring Team,`, three or four short paragraphs, sign-off. Do not open with "I am writing to express my interest." Do not invent a hiring manager's name.

`notes.md` carries the keyword map, gaps, pay and location checks, form answers, and anything the packet cannot answer truthfully.

PDF file name shape: `{Full_Name}_Resume_{Company}{Role}.pdf` and the same for `Cover_Letter`. Unique names matter because some applicant systems keep the uploaded file name.

A skipped job (out of area, excluded title, relocation, active clearance required, or pay under the floor) does not get a resume. The response still includes the decision. `documents` may be empty strings.

## Honesty

The returned packet must pass the checker or it is not returned.

The checker rejects:

- a `never_claim`, `not_held`, or `needs_confirmation` term that is not negated in the same sentence
- a year next to an employer that is not that employer's canonical start or end year
- any year next to an `omit_dates` entry
- an SSN-shaped number

The local model is optional. It is Ollama by default (`http://127.0.0.1:11434`), or an OpenAI-style local server with `JOBBOT_MODEL_API=openai` (`http://127.0.0.1:8080`). The names `ollama`, `use_ollama` and `ollama_rejected` stay in contract 1.0.0 and mean the local model, whichever protocol it speaks. If it is down, or its draft fails the checker, the engine keeps the deterministic template and sets `generator` to `template`. Paid hosts (OpenAI, Anthropic, Google Generative Language, OpenRouter, Groq) are refused even if someone points the URL at them.

## Matching

Local hashed embeddings (256 dimensions, SHA-256 token features, cosine similarity) feed `skill_match`. No model download is required. The score is the legacy weighted sum:

```text
0.35*skill_match + 0.20*pay + 0.20*location + 0.15*entry_accessibility + 0.10*skill_stacking
```

Status:

- `skipped` when the job is outside local-or-US-remote, the title hits an exclude keyword, relocation is required, an active clearance is required, or pay is under the floor
- `manual_review` when a human should decide (clearance mention, Part 107, FAA medical, a strict bachelor's requirement, three or more years in a weak skill, a strong remote-AI fit under the floor, or a score under 7)
- `to_apply` when the score is at least 7 and no trigger fired

`to_apply` means "prepare a packet." It never means "submit the application."

## Tiers, limits, refund

| Tier | Daily generations | Who submits |
| --- | --- | --- |
| `free` | 3 | The user |
| `self_serve` | 30 | The user |
| `premium` | 100 | A person on our side, after the packet is `package_ready` |

The local model takes one call at a time. Paid tiers (`self_serve`, `premium`) go before free requests that are waiting. A free request, or a stateless `/generate` call with a full `profile`, waits up to `JOBBOT_FREE_WAIT_SECONDS` (default 30) and then gets the verified template, with a line in `notes_markdown` saying why. When Ollama is down nobody waits.

Premium queue capacity defaults to 20 open packets per calendar month (`JOBBOT_PREMIUM_MONTHLY_CAPACITY`). Over capacity returns HTTP 409.

Refund for a `YYYY-MM` period is due only when both of these are zero:

- qualifying jobs (`to_apply` or `manual_review`)
- applications in status `applied`

Finding jobs and submitting none is not a refund. Submitting any application is not a refund. The rule is written up in `docs/decisions/0003-refund-rule.md`.

## Storage

Profiles and packets are Fernet-encrypted in SQLite. The key file is `data/.key` (or `JOBBOT_DATA_KEY`). It is gitignored. Deleting a profile deletes its rows. This is application-level encryption for a single-operator install, not a multi-tenant account system.

## Confirmation email

A confirmation is always written to `data/outbox/{id}.md`. The first line is `Subject: ...`. The rest is the body.

The file is also emailed when `JOBBOT_SMTP_HOST` and `JOBBOT_SMTP_FROM` are set. Optional: `JOBBOT_SMTP_PORT` (default 587), `JOBBOT_SMTP_USER`, `JOBBOT_SMTP_PASSWORD`, and `JOBBOT_SMTP_SECURITY` (`starttls` by default, `ssl`, or `none` for localhost only). These live on the host. They are never committed and never returned by the API.

The recipient is the profile's `identity.email`. A missing, placeholder, or malformed address is not sent. The engine never guesses an address.

`email_status` in the confirm response is `{ "sent": bool, "detail": str }`. The application row keeps `email_sent_at` and `email_error`. A failed send does not undo `applied` or the file. The operator can retry with `POST /api/v1/applications/{id}/send-email`.

## Not in v1

- Charging a card. The operator needs a payment provider before money moves.
- Attachments on the confirmation email. The resume and letter are in the plain-text body.
- Automated submission on Indeed, LinkedIn, or any other site.
- Scraping job boards. The user or operator pastes a description.

## Paid tiers

On `POST /api/v1/generate` with a `profile_id`, the stored tier sets the daily limit and model priority. `options.tier` can lower it for one call. Asking for a higher tier than the stored one needs `x-jobbot-token` when `JOBBOT_OPERATOR_TOKEN` is set.


When `JOBBOT_OPERATOR_TOKEN` is set, only a request with the operator token can move a profile onto `self_serve` or `premium`, on create, `PUT` or `PATCH`. Keeping the same tier or moving to `free` stays open. Without the token set, nothing is gated. The response is 401 `Operator token required`.

## Billing periods

Every billing route takes `YYYY-MM` with a month from `01` to `12`. Anything else gets 422 `Period must be YYYY-MM`.

## Request size

A request body over `JOBBOT_MAX_BODY_BYTES` (default 1 MB) gets 413 before the route reads it. `/api/v1/parse` allows up to 9 MB so its own 8 MB file check applies.

## Model answers

`POST /api/v1/ask` answers from matching profile lines, with `generator: "profile"`. When the request sets `options.use_model` to `true` and the local model is up, the model gets only the question and those lines and may phrase the answer. Its answer is used, with `generator: "model"` and `model`, only when:

- every number in it appears in the lines,
- every capitalized name after the first word of a sentence appears in the lines,
- it has no banned claim from the profile's honesty rules,
- it is 700 characters or shorter.

Otherwise the profile answer is returned with `model_rejected: true`. When no line matches, the model is not called and the answer is "The profile does not say. I will not guess." Model answers use the same one-at-a-time queue as packets, so free requests wait behind paid ones. The default is off.

Model-worded answers have their own daily limit per profile, with the same numbers as packets (`JOBBOT_RATE_FREE`, `JOBBOT_RATE_SELF_SERVE`, `JOBBOT_RATE_PREMIUM`, default 3, 30 and 100). They do not use up packets. An answer counts when the model worded it, including one that failed the check (`model_rejected`). When the limit is reached, the profile-only answer comes back with `model_limit_reached: true` and the model is not called. Every `use_model` response has `model_usage` with `tier`, `used` and `limit`. Profile-only answers have no limit. A question longer than 500 characters gets 422, and so does a confirmation or refund note longer than 1000. `GET /api/v1/usage/{profile_id}` also returns `model_answers` with `used`, `limit` and `remaining` for today.
