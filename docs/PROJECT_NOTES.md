# Project notes

Notes on every part of Jobbot3000: what each folder and file is for, the engine's modules, the API, the tests and the process around them. For how to use it, read [GUIDE.md](GUIDE.md).

## Folders

| Folder | What is in it |
|---|---|
| `engine/` | The Python engine: API server, command line, generator, checks and storage |
| `engine/jobbot/` | The engine's modules (below) |
| `engine/tests/` | About 60 test files, run by pytest with no network and no model |
| `engine/fixtures/` | The sample profile (a fictional person, Jordan Rivera), the sample jobs and a long realistic posting. All made up. |
| `web/` | The web page (`index.html`, `app.js`, `styles.css`) and the operator page (`operator.*`). Plain HTML and JavaScript, no build step. The engine serves them. |
| `contracts/` | The API contract (`CONTRACT.md`, version 1.0.0) and JSON schemas for the profile, job posting, generate request and response, and application record |
| `docs/` | This file, the guide, the privacy and terms drafts, and `decisions/` |
| `docs/decisions/` | Decision records 0001-0009: shared contract, stack, refund rule, generation engine, manual apply, Pi review server, review service, confirmation email, prices |
| `ops/` | Runbooks: model on the Mac, backups, email, manual apply, the Pi review server |
| `ops/mac/` | launchd service for the Mac: install script, run script, plist and a settings template |
| `systemd/` | The unit for the Raspberry Pi review server |
| `.github/workflows/` | CI: the engine tests and a syntax check of the web scripts on every push and pull request |
| `data/` | Created at run time and ignored by git: the encrypted database, its key and the outbox |

Top-level documents: `README.md` (start here), `ARCHITECTURE.md` (design), `MILESTONES.md` (plan), `CHANGELOG.md` (history), `QA.md` (checks before merge), `GOALS.md`, `BUILDING_BLOCKS.md`, `AGILE.md` and `TEAMS.md` (how the work is split), `HANDOFF.md` (state for the next person or agent), `PROMOTION.md` (release notes for reviewers).

## Engine modules

About 4,900 lines in `engine/jobbot/`.

| Module | Notes |
|---|---|
| `api.py` | The FastAPI app: every route below, the per-plan limits, the operator token check, the new-profile limit per address, and serving `web/`. |
| `cli.py` | `python -m jobbot <command>`: `validate`, `parse`, `generate`, `model-check`, `mail-check`, `backup`, `restore`, `serve`. Also the start-up setting checks and the warning for an open operator route. |
| `generate.py` | The packet. Renders the verified template (resume, letter, notes, keyword map), talks to the local model over the Ollama or OpenAI-style protocol, trims long postings for the prompt, keeps the contact lines and the education section away from the model and puts them back, runs the honesty check, falls back to the template, and holds the one-at-a-time model gate where paid work goes first. |
| `honesty.py` | The deterministic honesty check: banned claims, employers, titles, dates, numbers, contact details, credentials and ID-shaped numbers. See GUIDE section 8. |
| `ats.py` | The ATS keyword report: the posting's terms that the profile backs, and which ones the draft uses. Never blocks. |
| `match.py` | Scores a posting against a profile and decides `to_apply`, `manual_review` or `skipped`: pay floor, commute area, excluded titles, relocation, clearance and fit. |
| `embed.py` | Local hashed embeddings (256 dimensions, SHA-256 token features). No model download. Used for fit scores and the keyword map. |
| `parse.py` | Text from PDF (pypdf), DOCX (python-docx) and TXT; a draft profile and the roles found, which the user must confirm. |
| `schema.py` | Loads the contract's JSON schemas and validates profiles, jobs and requests. |
| `store.py` | Encrypted SQLite: profiles, packets, applications, usage, payments noted by hand, refunds and loaded postings. Fernet encryption; the key is `data/.key` or `JOBBOT_DATA_KEY`. |
| `billing.py` | Daily packet limits per plan, premium capacity per month, and the refund rule (no job found and nothing submitted means the month is refunded). |
| `jobpool.py` | Postings the operator loads as CSV or JSON, de-duplicated, and the best of them for each premium profile. |
| `pdf.py` | Markdown to a simple US Letter PDF with fpdf2. Markdown stays the source of truth. |
| `mailer.py` | Sends an outbox confirmation by SMTP with the standard library. Off until the `JOBBOT_SMTP_*` settings are set. |
| `backup.py` | A consistent copy of the database and outbox into a dated folder with a checksum manifest; restore into an empty data folder. |
| `limits.py` | Request body size limits, applied before a route reads the body. |
| `paths.py` | Repository paths and the data folder (`JOBBOT_DATA_DIR`). |

## API routes

All under `http://127.0.0.1:8765`. "Operator" routes need the `x-jobbot-token` header when `JOBBOT_OPERATOR_TOKEN` is set. Shapes are in `contracts/`.

| Route | What it does |
|---|---|
| `GET /api/v1/health` | Contract version, whether the model answers, the protocol, storage, whether a token is required, whether email is on |
| `GET /api/v1/plans` | Plans, prices and daily limits |
| `GET /api/v1/demo-profile` | The sample profile |
| `GET /api/v1/sample-jobs` | The sample postings |
| `POST /api/v1/parse` | Upload a resume; returns its text, a draft profile and the roles found |
| `POST /api/v1/profiles` | Save a confirmed profile; returns its id (the access code) |
| `GET`, `PUT`, `DELETE /api/v1/profiles/{id}` | Read, replace or delete a profile and everything stored for it |
| `PATCH /api/v1/profiles/{id}/tier` | Change the plan; paid plans need the operator token when one is set |
| `GET /api/v1/profiles/{id}/export` | Everything stored for a profile, as JSON |
| `POST /api/v1/ask` | Answer a question from the profile only, optionally worded by the model and fact-checked |
| `POST /api/v1/match` | Score up to 20 postings for a profile |
| `POST /api/v1/generate` | Write a packet, for a saved profile or a profile sent in the body |
| `GET /api/v1/documents`, `GET /api/v1/documents/{id}` | A profile's saved packets, and one packet |
| `GET /api/v1/documents/{id}/resume.pdf`, `/cover-letter.pdf` | PDF downloads |
| `POST`, `GET /api/v1/applications` | Queue a premium application for a person to submit; list them |
| `POST /api/v1/applications/{id}/confirm` | Operator: record what was submitted; writes the confirmation to the outbox |
| `POST /api/v1/applications/{id}/send-email` | Operator: send that confirmation by email |
| `GET /api/v1/operator/queue` | Operator: the premium queue across profiles |
| `POST`, `GET /api/v1/operator/jobs`, `DELETE /api/v1/operator/jobs/{id}` | Operator: load, list and remove postings found by hand |
| `GET /api/v1/operator/matches` | Operator: the best loaded postings for each premium profile |
| `POST /api/v1/operator/payments`, `GET /api/v1/operator/payments/{id}` | Operator: note a payment taken outside the app. Nothing here moves money. |
| `GET /api/v1/billing/{id}/{period}`, `POST …/mark-refund` | The refund decision for a month, and marking it refunded |
| `GET /api/v1/operator/refunds/{period}` | Operator: the month's refunds |
| `GET /api/v1/usage/{id}` | Packets used today against the limit |

## How a packet is decided and written

1. `match.decide` scores the posting and may skip it (no documents).
2. `generate.template_packet` renders the resume, letter and notes from the profile only, with the strongest matching bullets first, and builds the keyword map of posting lines to profile evidence.
3. If the model is up, `_ollama_draft` sends the template without its header and education section, and the core of the posting, and asks for JSON with `resume_markdown` and `cover_letter_markdown` (with a JSON schema on the OpenAI protocol).
4. The profile's header, contact lines and education section are put back, and any contact or schooling line the model wrote is dropped.
5. `honesty.check_documents` checks the draft. If it fails, the template is used and the reasons go in the notes.
6. The final documents are checked again. A template that fails is an error, never a packet.
7. The ATS keyword report is added to the notes.

Measured on a 16 GB M3 with Llama 3.1 8B (4-bit MLX) in LM Studio: 35 to 70 seconds a draft, most of it spent writing. The default limit is 120 seconds.

## Tests and CI

- `engine/tests/` holds about 250 test functions (over 300 cases with parameters). Run them with `.venv/bin/python -m pytest -q`, about 50 seconds.
- Fake model servers on 127.0.0.1 stand in for Ollama and OpenAI-style servers. `conftest.py` clears the model settings from your shell for every test except the live one.
- `test_ollama_check.py::test_live_ollama_rewrite_and_planted_employer` runs against a real model when `JOBBOT_LIVE_OLLAMA=1`.
- Notable files: `test_honesty_facts.py` (each kind of invented fact), `test_model_api.py` (OpenAI protocol, contact and education lines), `test_core_posting.py` (trimming), `test_ats.py`, `test_model_reply_shapes.py` (how small models wrap JSON), `test_contract_responses.py` (responses against the schemas).
- CI (`.github/workflows/qa.yml`) runs ruff, the tests on Python 3.12 and `node --check` on the web scripts. A pull request is merged only when it is green.

## Process

- One pull request per change, each with an issue, merged only with CI green.
- Every change records what was measured, on what machine, in its pull request and in `CHANGELOG.md`.
- `QA.md` lists the checks before merge. `HANDOFF.md` is kept current for whoever picks the work up next.

## Known limits

- No card payments yet (issue #2); payments are noted by hand by the operator.
- Confirmation email is written but off until a mailbox is set (issue #3).
- The web page doesn't show the packet notes yet (issue #145).
- Users have no passwords: the access code is the key to a profile. Keep the server on a private network.
- The honesty check is rules, not understanding: it stops invented facts of the kinds it knows, and a refused draft always falls back to the template.
