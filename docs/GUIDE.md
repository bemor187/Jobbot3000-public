# Jobbot3000 guide

Everything you need to install, run and use Jobbot3000, in order. Commands are for macOS and Linux. On Windows use `.venv\Scripts\python` where this guide says `.venv/bin/python`.

1. [Install](#1-install)
2. [Run a local model](#2-run-a-local-model)
3. [Check the model](#3-check-the-model)
4. [Start the server](#4-start-the-server)
5. [Make a profile](#5-make-a-profile)
6. [Write a packet](#6-write-a-packet)
7. [Read the packet](#7-read-the-packet)
8. [The honesty check](#8-the-honesty-check)
9. [The ATS keyword report](#9-the-ats-keyword-report)
10. [Plans, limits and the operator page](#10-plans-limits-and-the-operator-page)
11. [Your data: export, delete, back up](#11-your-data-export-delete-back-up)
12. [Run it as a service on a Mac](#12-run-it-as-a-service-on-a-mac)
13. [Use the API directly](#13-use-the-api-directly)
14. [Settings](#14-settings)
15. [Run the tests](#15-run-the-tests)
16. [Troubleshooting](#16-troubleshooting)

## 1. Install

You need Python 3.11 or newer and git.

```text
git clone <this repository> Jobbot3000
cd Jobbot3000/engine
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Check it:

```text
.venv/bin/python -m pytest -q
```

Expect about 300 passed and 1 skipped in under a minute. The skipped one is the live model test (step 15).

## 2. Run a local model

The model is optional. Without one, every packet is the verified template, which is already tailored by rules. With one, the model rewrites the template for the posting, and the honesty check decides whether its draft is used.

### LM Studio (what the project is tested with)

1. Install LM Studio from https://lmstudio.ai.
2. Download `llama-3.1-8b-instruct`. The tested build is the 4-bit MLX one, about 4.5 GB.
3. Load it. A context length of 8192 is enough.
4. Open the Developer tab and start the server. It listens on `http://127.0.0.1:1234`.
5. Tell Jobbot3000 where it is, in the shell you run Jobbot3000 from:

```text
export JOBBOT_MODEL_API=openai
export JOBBOT_OLLAMA_URL=http://127.0.0.1:1234
export JOBBOT_OLLAMA_MODEL=llama-3.1-8b-instruct
```

`JOBBOT_OLLAMA_MODEL` must be the model's id as LM Studio lists it. Without it, Jobbot3000 uses the first model LM Studio lists, which may not be the one you loaded. The settings keep "OLLAMA" in their names for history; they work for any server.

### Ollama

```text
ollama pull llama3.1:8b
```

Ollama is the default protocol, on `http://127.0.0.1:11434`, so you only need `JOBBOT_OLLAMA_MODEL=llama3.1:8b`.

### Other servers

llama.cpp's `llama-server`, vLLM and Ollama's `/v1` endpoint speak the OpenAI-style API: set `JOBBOT_MODEL_API=openai` and `JOBBOT_OLLAMA_URL` to the server. If the server needs a token, set `JOBBOT_MODEL_API_KEY`; it is sent as a bearer token and never printed.

The model server must be on the same machine. A server elsewhere needs `JOBBOT_ALLOW_REMOTE_OLLAMA=1`, and known paid AI hosts are refused either way.

## 3. Check the model

```text
.venv/bin/python -m jobbot model-check
```

It prints the protocol, the server, whether it answers, the models it lists, the one it will use, and the result of one test rewrite of the sample profile for the sample CNC Machinist job:

```text
Result: llama-3.1-8b-instruct answered in 36.4s and passed the honesty check.
ATS keywords: the draft uses 7 of 7 posting terms the profile backs (template: 7).
```

It exits 0 only when the test rewrite passed the honesty check, which means packets would use the model. When it fails it says why. Add `--show-reply` to see the model's raw reply; it only ever contains the sample profile, so it is safe to paste into an issue.

## 4. Start the server

```text
.venv/bin/python -m jobbot serve
```

Open http://127.0.0.1:8765. To listen elsewhere, pass `--host` and `--port`, or set `JOBBOT_HOST` and `JOBBOT_PORT`. Listening beyond this machine without `JOBBOT_OPERATOR_TOKEN` prints a warning, because anyone who can reach the port could then use the operator routes. Users have no passwords: a profile is reached by its access code. Keep the server on a private network such as Tailscale, or behind a reverse proxy.

A bad setting stops the server at start with a line such as `Setting error: JOBBOT_PORT is 'http'. It must be a whole number, 1 or more.`

## 5. Make a profile

The **Setup** tab has three ways in.

**Use the sample profile.** Loads a ready-made profile so you can try everything at once. Its phone, email and street address are placeholders such as `{{PHONE}}`.

**Upload a resume.** Pick a PDF, DOCX or TXT file. It is read on the server, never sent to a model:

1. Each job found in the file is listed. Tick the ones that are right and fix anything that is wrong. Only ticked jobs are saved. Leave a date empty if you aren't sure of it.
2. Answer the short questions: name, city, yearly pay floor, latest employer and title, what you did there (one fact per line), and skills and programs.
3. Check **Confirmed lines**. Delete anything you don't want claimed. These lines are the only facts the model may use.
4. Press **Save on this machine** (**Save to my account** on a hosted server).

**Answer the questions without a file.** Skip the upload and answer the same questions.

After saving you get an **access code**. It is your profile's id: keep it. Open **I have an access code** on another device to reach the same profile.

**Ask about this profile** answers questions such as "Have I used SolidWorks?" from the profile only. If the profile doesn't say, the answer says so.

## 6. Write a packet

1. Go to **Job**.
2. Paste a posting: title, company, location and the full description. Long postings are fine; only their core goes to the model (step 7).
3. Optionally press **Score the sample jobs for this profile** to see how the sample postings rank.
4. Press **Write the packet**.

The button turns off while the packet is written, and the status line counts the seconds. With Llama 3.1 8B on an M3, expect 30 to 90 seconds. Without a model it takes about a second.

Each profile has a daily limit (step 10). A repeat request for the same job and profile returns the saved packet unless the profile changed.

## 7. Read the packet

The **Packet** tab shows:

- **The decision:** `to_apply` (score at least 7, no hard stop), `manual_review` (a person should decide), or `skipped` (a hard stop such as pay under the floor, out of area, an excluded title, relocation or a clearance requirement). A skipped job gets no documents.
- **Where the text came from:** "rewritten by llama-3.1-8b-instruct, honesty check passed", "template (the model's draft failed the honesty check)", or "template" when no model answered.
- **The resume and the letter.** Download them as Markdown, or the resume as PDF.
- **Saved packets** for this profile.

Each packet also has notes. The web page doesn't show them yet (issue #145); they are in the API response's `notes_markdown`:

- the decision and its reasons,
- **Gaps:** posting lines with no verified evidence. Don't treat them as experience.
- your form answers (pay, education, clearance, sponsorship and so on),
- the profile's honesty rules,
- **Model draft refused**, when it was, with up to eight reasons,
- **ATS keywords** (step 9).

What the model is given: the template resume without its name, contact lines and education section, and the core of the posting. Postings over 1,500 characters are trimmed to the summary, responsibilities, requirements and pay; about-us, benefits, culture, safety and EEO sections are left out. The checks still read the whole posting.

## 8. The honesty check

Every draft, from the model or the template, is checked before it is returned. A model draft that fails is dropped and the template is used. The template itself must pass, or the request fails, so a profile can't produce a packet that breaks its own rules.

| What | The rule |
|---|---|
| Banned claims | Terms in the profile's `honesty.never_claim`, `not_held` and `needs_confirmation` lists may not appear unless negated ("I have not done PLC work") |
| Employers | Every role heading names an employer on the profile |
| Titles | Every title on a role heading is one of that employer's titles |
| Dates | Each "Month YYYY" is a start or end date on the profile; years next to an employer match it; a role with `omit_dates` shows none |
| Numbers | Every number, percent and dollar amount appears in the profile or the posting |
| Contact details | Every email, phone number and web address is on the profile or the posting; placeholders pass |
| Credentials | A degree, diploma, certification or license must be one on the profile, unless negated; coursework without a degree must say so |
| ID numbers | Nothing shaped like a Social Security number |

The model also never sees or writes your name, contact lines or education. They are put back from the profile after the rewrite. Small models were caught filling `{{PHONE}}` with made-up numbers and rewording "College Coursework (no degree)" in ways that dropped "no degree".

The check is deterministic: plain rules in `engine/jobbot/honesty.py`, no model.

## 9. The ATS keyword report

Applicant tracking systems rank resumes on the posting's terms. The notes end with:

```text
## ATS keywords

The posting names 20 terms your profile backs. The resume and letter use 19 of them.

Not used yet. Add one only where it is true of your own work:

- models
```

The terms are the posting's words that your profile's skills and programs back. A term your profile doesn't back is never suggested; those are listed under Gaps. The report never blocks a packet. `model-check` prints the same count for the model's draft next to the template's.

## 10. Plans, limits and the operator page

| Plan | Packets a day | Model access |
|---|---|---|
| Free / slow | 3 (`JOBBOT_RATE_FREE`) | Waits up to 30s for the model (`JOBBOT_FREE_WAIT_SECONDS`), then uses the template |
| You apply (self-serve) | 30 (`JOBBOT_RATE_SELF_SERVE`) | Goes before free requests |
| We apply (premium) | 100 (`JOBBOT_RATE_PREMIUM`) | Goes before free requests; a person submits for you |

Pick a plan on the **Plan** tab. When `JOBBOT_OPERATOR_TOKEN` is set, only the operator can move a profile to a paid plan, after payment. Payments themselves are not built into the app yet.

The operator page is http://127.0.0.1:8765/operator.html. With `JOBBOT_OPERATOR_TOKEN` set, it asks for the token and sends it as the `x-jobbot-token` header. It shows:

- the premium queue across all profiles, with each packet to submit by hand,
- **Jobs:** paste postings as CSV or JSON, then **Show matches for premium profiles** and **Queue this job**,
- the month's refunds: a premium profile with no job found and nothing submitted in a month is owed that month back.

The by-hand steps are in [ops/MANUAL_APPLY.md](../ops/MANUAL_APPLY.md). Premium capacity defaults to 20 packets a month (`JOBBOT_PREMIUM_MONTHLY_CAPACITY`).

## 11. Your data: export, delete, back up

- **Download my data** (Plan tab) gives the whole profile as JSON.
- **Delete this profile** removes its rows: the profile, its packets, applications, usage and refund records.
- Profiles and packets are stored encrypted in `data/jobbot.sqlite`. The key is `data/.key`, or `JOBBOT_DATA_KEY` if set. Without the key the database can't be read, so keep a copy of it somewhere separate.

Back up and restore:

```text
.venv/bin/python -m jobbot backup --to /path/to/backups
.venv/bin/python -m jobbot restore --from /path/to/backups/jobbot-backup-20261213-0400
```

The backup leaves the key out unless you add `--include-key`. Details and a daily schedule: [ops/BACKUP.md](../ops/BACKUP.md).

### Hosted use: accounts

By default Jobbot3000 is self-hosted: whoever can reach the server owns every profile, and a profile id works as an access code. To serve other people, start it with `JOBBOT_ACCOUNTS=1` and a `JOBBOT_OPERATOR_TOKEN`, behind HTTPS:

- People create an account with an email and a password (10 characters or more), ticking one box to confirm they are 18 or older and agree to the Terms and Privacy Policy, and sign in. The account stores when it agreed and the version of each document. The session is an HttpOnly, Secure, SameSite=Lax cookie.
- Each account has one profile. Every profile, packet, PDF, application, usage and billing route answers only for the signed-in owner (or the operator token); anything else gets 404.
- Upload, profile creation and generation need a signed-in account.
- The email is stored encrypted with a keyed hash for lookup; the password as salted scrypt; the session token only as a hash.
- "Delete my account and all my data" on the Plan screen asks for the password, then removes the account, its sessions and its profile with every packet, application and record.
- Without the operator token set, operator routes are closed in this mode.

## 12. Run it as a service on a Mac

To start Jobbot3000 at login and again after a crash, once step 1 is done:

```text
sh ops/mac/install-service.sh
```

Run it from the repository folder, as yourself. It copies the settings template to `~/.jobbot3000/jobbot.env` the first time, writes a launchd agent and starts it. Put every setting in that file, one `NAME=value` per line, then run the script again to reload. Logs are in `~/Library/Logs/jobbot3000/serve.log`.

```text
launchctl print gui/$(id -u)/com.jobbot3000.serve | grep state   # running?
launchctl kickstart -k gui/$(id -u)/com.jobbot3000.serve          # restart
launchctl bootout gui/$(id -u)/com.jobbot3000.serve               # stop
```

More, including reaching the Mac's model from another machine: [ops/MODEL_ON_MAC.md](../ops/MODEL_ON_MAC.md). A Linux unit for a Raspberry Pi is in `systemd/`.

## 13. Use the API directly

Everything the web page does is an HTTP call. The contract, with JSON schemas, is [contracts/CONTRACT.md](../contracts/CONTRACT.md). A packet without saving a profile:

```text
curl -s http://127.0.0.1:8765/api/v1/demo-profile > profile.json
curl -s http://127.0.0.1:8765/api/v1/sample-jobs > jobs.json
python3 - <<'EOF' > request.json
import json
profile = json.load(open("profile.json"))
job = json.load(open("jobs.json"))[0]
print(json.dumps({"profile": profile, "job": job, "options": {"use_ollama": True}}))
EOF
curl -s -X POST http://127.0.0.1:8765/api/v1/generate -H 'Content-Type: application/json' -d @request.json
```

The answer has `generator` (`ollama` when the model's draft was used, `template` otherwise), `model`, `ollama_rejected`, `honesty`, `decision`, `keyword_map` and `documents` with `resume_markdown`, `cover_letter_markdown` and `notes_markdown`.

The command line can do the same offline:

```text
.venv/bin/python -m jobbot validate --profile profile.json
.venv/bin/python -m jobbot parse --file resume.pdf
.venv/bin/python -m jobbot generate --profile profile.json --job job.json --out packet/
.venv/bin/python -m jobbot generate --profile profile.json --job job.json --out packet/ --no-ollama
```

## 14. Settings

All settings are environment variables. Number settings are checked when `serve` starts.

| Setting | Default | What it does |
|---|---|---|
| `JOBBOT_MODEL_API` | `ollama` | `ollama` or `openai` (LM Studio, llama.cpp, vLLM) |
| `JOBBOT_OLLAMA_URL` | `http://127.0.0.1:11434` (`:8080` with `openai`) | The model server |
| `JOBBOT_OLLAMA_MODEL` | first listed | The model id |
| `JOBBOT_MODEL_API_KEY` | none | Bearer token for the model server |
| `JOBBOT_MODEL_TIMEOUT_SECONDS` | 120 | How long one rewrite may take before the template is used |
| `JOBBOT_ALLOW_REMOTE_OLLAMA` | off | Allow a model server on another machine |
| `JOBBOT_HOST`, `JOBBOT_PORT` | `127.0.0.1`, `8765` | Where `serve` listens |
| `JOBBOT_DATA_DIR` | `data/` | Database, key and outbox |
| `JOBBOT_DATA_KEY` | `data/.key` | Encryption key, in place of the key file |
| `JOBBOT_OPERATOR_TOKEN` | none | Required for operator routes and paid plan changes |
| `JOBBOT_RATE_FREE`, `_SELF_SERVE`, `_PREMIUM` | 3, 30, 100 | Packets a day per plan |
| `JOBBOT_FREE_WAIT_SECONDS` | 30 | How long a free request waits for the model |
| `JOBBOT_PREMIUM_MONTHLY_CAPACITY` | 20 | Premium packets a month |
| `JOBBOT_MAX_NEW_PROFILES_PER_DAY` | 5 | New profiles per client address a day |
| `JOBBOT_ACCOUNTS` | off | `1` for hosted use: sign-up, sign-in, one profile per account (see "Hosted use" in section 11) |
| `JOBBOT_SESSION_DAYS` | 30 | How long a sign-in lasts |
| `JOBBOT_COOKIE_SECURE` | on | Session cookie over HTTPS only; `0` only for plain-HTTP testing |
| `JOBBOT_MAX_SIGNIN_FAILURES_PER_DAY` | 20 | Failed sign-ins per client address a day |
| `JOBBOT_MONTHLY_FREE`, `_SELF_SERVE`, `_PREMIUM` | 20, 300, 1000 | Packets a month per plan, next to the daily limit |
| `JOBBOT_PRICE_SELF_SERVE`, `_PREMIUM` | 9, 49 | Full monthly prices in US dollars (decision 0009) |
| `JOBBOT_LAUNCH_DISCOUNT_PERCENT`, `JOBBOT_LAUNCH_MONTHS` | 50, 3 | Launch offer on a first subscription; `0` percent turns it off |
| `JOBBOT_STRIPE_COUPON` | made by the app | A Stripe coupon id to use for the launch offer instead |
| `JOBBOT_WE_APPLY_OPEN` | off | `1` lets people buy the We apply plan; held until a lawyer clears it |
| `JOBBOT_STRIPE_SECRET_KEY` | off | Stripe **test** key (`sk_test_`); live keys are refused. See ops/PAYMENTS.md |
| `JOBBOT_STRIPE_WEBHOOK_SECRET` | off | Signing secret of the Stripe webhook endpoint |
| `JOBBOT_STRIPE_PRICE_SELF_SERVE`, `_PREMIUM` | off | Stripe price ids of the monthly plans |
| `JOBBOT_PUBLIC_URL` | request address | Where Stripe sends people back after checkout |
| `JOBBOT_TRUST_PROXY` | off | Use `X-Forwarded-For` behind a reverse proxy |
| `JOBBOT_MAX_BODY_BYTES`, `JOBBOT_MAX_DOCX_BYTES` | built in | Upload size limits |
| `JOBBOT_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_FROM`, `_SECURITY` | off | Confirmation email; see [ops/EMAIL.md](../ops/EMAIL.md) |

## 15. Run the tests

```text
.venv/bin/python -m pytest -q
```

The suite needs no model: fake model servers stand in, and the model settings in your shell are ignored. To check a real model, with the settings from step 2 exported:

```text
JOBBOT_LIVE_OLLAMA=1 .venv/bin/python -m pytest -k live_ollama -s
```

It drafts a packet with the real model, prints any honesty violations, checks that a planted invented employer is caught, and checks that a failing draft falls back to the template.

The browser click-through test (`tests/test_browser.py`) runs the real page in headless Chromium: the first-run guide, the sample profile, a packet with notes and downloads, and, with accounts on, sign-up, sign-out, sign-in and account deletion. It is skipped until Playwright is installed:

```text
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
```

## 16. Troubleshooting

| You see | Do this |
|---|---|
| `model-check`: "Answering: no" | Start the model server, and check the URL and port. LM Studio's server must be started in its Developer tab, not only the model loaded. |
| `model-check`: "no answer within 120s" | The model is too slow for the limit. Raise `JOBBOT_MODEL_TIMEOUT_SECONDS`, load a smaller model, or close what else is using the machine. |
| `model-check`: "failed the honesty check" | That's the check working. The reasons are listed; `--show-reply` shows the raw reply. Packets will use the template until the model does better. |
| `model-check` uses the wrong model | Set `JOBBOT_OLLAMA_MODEL` to the exact id `model-check` lists. |
| "the server answered HTTP 400" | Read the message after it. "context length exceeded" means the model's context is too small: load it with 8192 or more. |
| Packets always say "template" | Run `model-check`. If it passes, check that the server process has the same settings as your shell; the service reads `~/.jobbot3000/jobbot.env`. |
| The resume shows `{{PHONE}}` | The profile has placeholders. Put your real phone and email in the profile. |
| `serve`: "Setting error: …" | The named setting has a bad value. Fix or unset it. |
| `serve`: "address already in use" | Another server is on 8765. Stop it, or use `--port`. |
| The page doesn't come up from the service | Read `~/Library/Logs/jobbot3000/serve.log`. launchd retries every 10 seconds after a setting error. |
| 429 when saving a profile | The new-profile limit per address was reached. Wait a day, or use the operator token. |
| 413 when uploading | The file is over the upload limit. |
| Tests fail only with model settings exported | Pull the latest code; the suite now clears them. |
