# Changelog

## [Unreleased]

### Added

- COMPLIANCE.md, the release checklist from the launch compliance review, and `tools/compliance_check.py`, run by the test suite: it fails when a required piece goes missing (footer links, sign-up agreement, renewal consent, cancel button, We apply hold, live-key refusal), when a banned claim appears, or when a sensitive-looking profile field has no consent handling (issue #176).
- MIT LICENSE in this repository, THIRD_PARTY_NOTICES.md (dependency licenses, fpdf2's LGPL-3.0, the Llama 3.1 Community License) shown at /legal.html?doc=notices, and "Built with Llama" in the footer and README (issue #175).
- Terms and privacy templates updated from the compliance review: 18 and over, US only, cancel online, sensitive answers optional and never sold, Section 8 matching how manual apply works, a We apply authorization clause marked for a lawyer, and Florida law with a lawyer note (issue #174).
- Wording that is true for hosted accounts too: the README and promotion copy no longer say the resume never leaves the machine, and the page says "in your account" and "on our server" instead of "on this machine" when accounts are on (issue #173).
- Citizenship, work-authorization, veteran and EEO answers are used only when the person ticks an optional consent on the profile screen (`work_authorization.share_sensitive`). Without it they stay out of the resume, letter and notes, and the honesty check refuses a draft that states them. The unused `sms_consent` field is gone from the sample and marked unused (issue #172).
- Sign-up asks for one box: 18 or older and agreement to the Terms and Privacy Policy, both linked. Sign-up is refused without it, and each account stores when it agreed and the version (a hash) of each document; `/api/v1/account` shows both against the current versions (issue #171).
- Cancel online: a Manage or cancel plan button opens Stripe's Customer Portal. Before checkout the Plan screen shows the renewal terms (launch price for 3 months, then the full price, renews monthly until cancelled) with an unticked box that checkout requires (issue #170).
- The We apply plan shows as not yet available and cannot be bought until a lawyer clears it; `JOBBOT_WE_APPLY_OPEN=1` opens it (issue #177).
- New prices: self-serve $9 and premium $49 a month, with a launch offer of 50% off each subscriber's first 3 months ($4.50 and $24.50). The Plan screen shows a 50% OFF badge, the full price crossed out beside the sale price and "First 3 months, then $9/$49 a month". Stripe checkout adds a matching 3-month 50% coupon to a profile's first subscription (decision 0009).
- Draft terms of service and privacy policy in `docs/legal/`, matched to what the app stores and does, for the owner and a lawyer to review (issue #160). They are stand-in templates with no prices, linked from the page footer and shown at `/legal.html`.
- A browser click-through test in headless Chromium (Playwright): first-run guide, sample profile, packet with notes and downloads, and the hosted sign-up, sign-in and account deletion. Skipped until `requirements-dev.txt` and Chromium are installed (issue #159). The sign-out button no longer spans the page, and a skipped job no longer shows an empty letter box.
- A first-run guide on the main page: the five steps from profile to download, a button to try it with the sample profile, and a Got it that is remembered (issue #158).
- Always-on pieces: `GET /api/v1/ready` (200 only when the database, key and disk are fine), `backup --keep N`, a daily backup agent on the Mac, Linux systemd units for the server and a backup timer, and ops/ALWAYS_ON.md (issue #157).
- Card payments through Stripe Checkout in test mode, off until the keys are set (live keys refused), with a signed webhook that sets the plan, records payments and renewals, returns a cancelled subscription to free, and cancels the subscription when a profile is deleted. A monthly packet limit per plan sits next to the daily one (issue #156, part of #2).
- Accounts for hosted use, off unless `JOBBOT_ACCOUNTS=1`: sign-up and sign-in with an email and password, a session cookie, one profile per account, every profile-scoped route limited to its owner, a sign-in screen, and account deletion that removes everything (issues #154, #155). Self-hosted use is unchanged.
- The packet page shows the notes (keyword coverage, gaps and checks) in a fold-out box, with a Notes .md download (issue #145).
- A guard that keeps personal files and details off GitHub: `tools/privacy_check.py` with pre-commit and pre-push hooks (`git config core.hooksPath .githooks`), a CI check (inside the test suite), a wider `.gitignore`, and `docs/KEEP_PRIVATE.md`. Private terms are read from `~/.jobbot3000/private/terms.txt`, which never enters the repository. The Pi review unit is now a template, and the deployment-specific registration script was removed.
- A complete README, a step-by-step guide (`docs/GUIDE.md`), notes on every folder, module, route and setting (`docs/PROJECT_NOTES.md`), and an architecture page that matches what was built.
- Several job decisions on the phone, one profile question at a time, and a list of saved packets for one profile.
- Resume upload split into employers that the user confirms.
- Confirmation email from the outbox, off until the `JOBBOT_SMTP_*` variables are set. See decision 0008.
- Operator routes for the premium queue across profiles and for a month's refunds (premium only), and an operator page at `/operator.html`, linked from the Plan screen.
- Paid work uses the local model before free work. Free requests fall back to the template after `JOBBOT_FREE_WAIT_SECONDS`.
- Tests that check API responses against the contract schemas.
- When `JOBBOT_OPERATOR_TOKEN` is set, only the operator can move a profile to a paid tier. The Plan screen says so when a pick is refused.

### Changed

- The sample profile is now a fictional person, Jordan Rivera, with made-up employers, schools, credits and dates. The owner's real profile, the legacy extract, the Pi's address and user, and the sender email are kept outside the repository (issue #150).
- Model replies are read when a small local model puts a sentence around the JSON, wraps it in a code block, or leaves raw line breaks in the strings. The first live run on the M3 (LM Studio, llama-3.1-8b-instruct) got no usable draft (issue #4).
- The rewrite prompt gets only the core of a long job posting (over 1,500 characters): summary, responsibilities, requirements and pay. About-us, benefits, culture, safety and EEO sections are left out. The honesty check, gap sentence and keyword map still read the whole posting (issue #139).
- The model no longer words education. The template's Education section is held back from the prompt and put back after the rewrite, and resume lines or letter sentences the model writes about schooling are dropped. A stated gap such as "I do not hold a bachelor's degree" stays (issue #144).
- ATS keyword check: the packet notes say how many of the posting's terms that the profile backs the resume and letter use, and list the ones not used. `model-check` compares the model draft with the template. It never blocks a draft and never suggests a term the profile doesn't back (issue #141).
- Tests clear the local model settings, so the suite passes in a shell that exports the Mac's LM Studio settings. Only the live test uses them (issue #137).
- `jobbot serve` listens where `JOBBOT_HOST` and `JOBBOT_PORT` say when `--host`/`--port` are not given, and refuses a bad `JOBBOT_PORT` (issue #135).
- "Write the packet" is turned off while a packet is being written, and the page counts the seconds and says the local model usually takes 30 to 90. A second click used to queue a second rewrite.
- When the model's draft fails the honesty check, the packet notes say why under "Model draft refused", and the web page says the packet is the template because the draft failed the check. Before, the draft was dropped without a word.
- The template cover letter no longer repeats its first proof sentence (issue #129).
- The model no longer sees or writes the name and contact lines. They come from the profile and are put back on the resume and under the letter, and any contact line the model writes is dropped. On the M3, llama-3.1-8b had filled `{{PHONE}}` and `{{EMAIL}}` with made-up ones in most drafts, so the honesty check sent them to the template. Now 4 of 4 live drafts pass, and each takes about 35 seconds instead of 45-65.
- The honesty check refuses a resume or letter with an email, phone number or web address that is not on the profile, a title that is not one of that employer's titles, a month and year that is not a profile date, a number that is not in the profile or the posting, or a degree, diploma, certification or license that is not on the profile. Coursework without a degree must say so (issues #124-#128).
- On the OpenAI protocol, rewrites and answers ask for a JSON schema (`response_format`). Without it llama-3.1-8b-instruct in LM Studio wrote the draft twice, as prose and then as JSON, and took about 90 seconds. A server that refuses the schema is asked again without it.
- `JOBBOT_MODEL_TIMEOUT_SECONDS` defaults to 120 seconds, up from 45. llama-3.1-8b-instruct (4-bit MLX) on the base M3 takes 45 to 75 seconds for one rewrite, so at 45 most drafts fell back to the template.
- `model-check` says why a test rewrite was refused, and `--show-reply` prints the model's raw reply to the sample job.
- The Mac settings name the model loaded in LM Studio, `llama-3.1-8b-instruct`, so `model-check` uses it and not whatever LM Studio lists first.
- PDF downloads are built in memory. No plain copy is left in `data/tmp`.
- Deleting a profile also removes its outbox files.
- `confirmation_note` and `email_path` on the application record may be null. The contract stays 1.0.0.

### Fixed

- A model draft that names an employer not on the profile is rejected.
- SQLite connections are closed after each store call instead of waiting for garbage collection.
- The operator token is compared in constant time.
- A profile update that leaves `tier` out keeps the current tier instead of moving to free.
- The per-profile refund check and `mark-refund` cover premium profiles only, like the operator refund list.
- `options.tier` on generate can no longer raise a profile above its stored tier without the operator token.
- Confirming an application twice no longer overwrites the outbox record from the first confirmation.
- The main page shows job titles, companies and decisions as text, so HTML in a pasted job posting can't run on the page.
- A broken PDF or DOCX upload gets a plain 422 instead of a server error, and a DOCX that expands past `JOBBOT_MAX_DOCX_BYTES` is refused.
- `jobbot serve` warns at startup when it listens beyond this machine without `JOBBOT_OPERATOR_TOKEN`.
- Request bodies over `JOBBOT_MAX_BODY_BYTES` (default 1 MB) get 413 before a route reads them. Uploads keep their 8 MB limit.
- `jobbot serve` refuses to start when a number setting such as `JOBBOT_PREMIUM_MONTHLY_CAPACITY` is not a usable whole number, and names it.
- An odd reply from the local model (a list, a number, a missing field, or a model list in another shape) now falls back to the template. Before, it failed the whole generate request.
- Email tests now also send over a real SMTP connection to a small server on 127.0.0.1, so the message on the wire and the error paths are checked without a mailbox.
- The local model can be any server with the OpenAI-style API (llama.cpp, LM Studio, vLLM) with `JOBBOT_MODEL_API=openai`. Ollama stays the default, and the local-only and paid-host limits are unchanged.
- `JOBBOT_MODEL_TIMEOUT_SECONDS` sets how long one model rewrite may take (default 45 seconds, as before).
- `jobbot model-check` checks the local model setup and runs one test rewrite through the honesty check.
- The main page says "the local model" instead of "Ollama", and `/api/v1/health` adds `model_api`. The contract notes that `ollama` names mean the local model under either protocol.
- `POST /api/v1/ask` can let the local model phrase the answer from the matching profile lines with `options.use_model`. The answer is checked for numbers, names and banned claims, and the profile-only answer is kept when it fails. Off by default.
- The Profile screen has an ask box for questions about the saved profile, with a tick box to let the local model word the answer.
- Model-worded answers on `/api/v1/ask` have their own daily limit (3, 30 or 100 by plan, separate from packets). Past it, the profile-only answer comes back with `model_limit_reached`.
- The usage route and the plan line on the page also show today's model-worded answers.
- "Download my data" saves everything stored for a profile as one JSON file (`GET /api/v1/profiles/{id}/export`).
- Ask questions are limited to 500 characters and confirmation and refund notes to 1000, so a pasted page can't go into the model prompt or the outbox file.
- A job title, company or URL with line breaks stays on one line in the confirmation file and email subject.
- Prices are set: self-serve $2 a month and premium $4 a month. The Plan screen shows them, and `GET /api/v1/plans` returns them.
- `python -m jobbot mail-check [--to ADDRESS]` checks the email settings and sends one test message. `ops/EMAIL.md` covers sending from Gmail with an app password.
- `ops/MODEL_ON_MAC.md` covers running the local model on the M3 Mac, with Jobbot3000 on the Mac or on another machine over the tailnet.
- LM Studio on the M3 works as the model server (`JOBBOT_MODEL_API=openai`, port 1234), and `JOBBOT_MODEL_API_KEY` sends a token to a server that asks for one. `ops/MODEL_ON_MAC.md` covers LM Studio first.
- One client address can make at most `JOBBOT_MAX_NEW_PROFILES_PER_DAY` new profiles a day (default 5), so the free daily limit can't be bypassed with fresh profiles. The operator token skips it, the address is stored only as a keyed hash, and `X-Forwarded-For` is used only with `JOBBOT_TRUST_PROXY=1`.
- Each tier change is kept with its month. The refund check and the operator refund list judge a month by the plan the profile held during it, not its plan today, so a profile that left premium still gets its premium months judged.
- The operator can note a payment taken outside the app for a profile and month (`POST /api/v1/operator/payments`, and a form on the operator page). A premium payment makes that month premium for the refund check. Notes are encrypted. Export and deletion include payments and tier history.
- `python -m jobbot backup --to DIR` copies the database (safely while the server runs) and the outbox into a dated folder, with the key only when `--include-key` is given. `python -m jobbot restore --from DIR` restores into an empty data folder and never overwrites a database. See `ops/BACKUP.md`.
- The operator can load postings found by hand (CSV or a JSON list) and see the best of them for each premium profile, then queue one, on the operator page or with `/api/v1/operator/jobs` and `/api/v1/operator/matches`. Nothing searches job boards. Listing matches records nothing, so it doesn't change the refund check.
- The Setup screen shows a saved profile's access code with a copy button, and "I have an access code" opens a profile on another device. The Plan screen asks people to send the code when they pay, so the operator knows which profile to turn on.
- `ops/mac/install-service.sh` installs a launchd agent that runs Jobbot3000 on the M3 Mac at login and after a crash, with settings in `~/.jobbot3000/jobbot.env`. See `ops/MODEL_ON_MAC.md`.
- Billing routes refuse a malformed month such as `2026-13`, and a refund can't be marked for a month that has not started.

## [0.1.0] - 2026-12-12

### Added

- Shared contract v1.0.0 for the master profile, a job posting, the generate handoff, and the manual-apply record.
- Local PDF and DOCX parsing that returns a draft the user confirms.
- Template resumes and cover letters with a deterministic banned-claim and date check. Ollama is used only when it is up and its draft passes the same check.
- Local hashed embeddings and the legacy match weights. No paid model and no job-board scraping.
- Mobile web UI for the profile, one pasted job, the packet, daily limits, and the refund rule.
- Premium queue: `package_ready` until a person records a confirmation, then an outbox file with the exact documents.
- Profile deletion and Fernet encryption at rest.

### Ops

- Internal review copy on the Pi named web, port 8765, as `jobbot-review.service` with `Restart=always`. Overseer's fleet list includes that unit. See `ops/REVIEW.md`.

### Not in this version

- Card payments.
- SMTP. The confirmation is a file.
- A live Ollama model on the build machine.
