# Jobbot3000

Tailored resumes and cover letters written by a local model (on your own machine when you self-host, on our server for hosted accounts), with a deterministic honesty check that refuses anything not on your profile. Your data is never sent to an outside AI company.

Jobbot3000 keeps one confirmed master profile per person and writes a resume, a cover letter and a notes page for each job. A local model rewrites the verified template for the posting. Every draft then goes through a fact check. A draft that invents an employer, title, date, number, degree, certification or contact detail is thrown away, and the packet falls back to the verified template. No paid AI API is called, and no profile data leaves the server it runs on: your own machine when you self-host, or our server for hosted accounts.

## Highlights

- **Runs on a laptop.** Tested daily against Llama 3.1 8B (4-bit MLX) in LM Studio on a base 16 GB M3 MacBook. One rewrite takes about 35 to 70 seconds. Ollama, llama.cpp, vLLM and any OpenAI-style local server also work.
- **Honesty check that doesn't trust the model.** Contact details, employers, titles, month and year dates, every number, degrees, certifications and banned claims are compared with the profile. Contact lines and the education section are never shown to the model at all; they are put back from the profile after the rewrite.
- **ATS keyword check.** Reports which of the posting's terms that your profile backs the draft uses, and never suggests one it doesn't.
- **Falls back, never fails.** If the model is down, slow or dishonest, the packet is the verified template, and the notes say why.
- **Private by design.** Profiles and packets are encrypted at rest (Fernet, SQLite). Paid model hosts are refused even if someone configures one. Deleting a profile removes its rows.
- **Tested.** Over 300 tests run in about 50 seconds with no model. A live test checks a real model, including that a planted invented employer is caught.

## How a packet is made

```text
resume PDF/DOCX/TXT ──► parse ──► lines the user confirms ──► master profile (encrypted)
                                                                   │
job posting ──► match and decide (pay, commute, fit) ──────────────┤
                                                                   ▼
                                     verified template: resume, letter, notes, keyword map
                                                                   │
                       local model rewrite (JSON schema, trimmed posting, no contact or
                       education lines in the prompt)              │
                                                                   ▼
                                honesty check ── pass ──► model draft + profile header
                                      │                   and education put back
                                      └─ fail ──► template, with the reasons in the notes
                                                                   │
                                                          ATS keyword report in the notes
```

## Quick start (Mac with LM Studio)

1. Install [LM Studio](https://lmstudio.ai), download `llama-3.1-8b-instruct`, load it and start the server (port 1234).
2. Set up the engine (Python 3.11 or newer):

   ```text
   git clone <this repository> Jobbot3000
   cd Jobbot3000/engine
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   export JOBBOT_MODEL_API=openai
   export JOBBOT_OLLAMA_URL=http://127.0.0.1:1234
   export JOBBOT_OLLAMA_MODEL=llama-3.1-8b-instruct
   .venv/bin/python -m jobbot model-check
   .venv/bin/python -m jobbot serve
   ```

3. Open http://127.0.0.1:8765, click **Use the sample profile**, go to **Job**, and click **Write the packet**.

No model? Skip step 1 and the three `export` lines. Packets are then built from the verified template.

On Windows use `.venv\Scripts\python` in place of `.venv/bin/python`.

## Documentation

| Read this | For |
|---|---|
| [docs/GUIDE.md](docs/GUIDE.md) | The full step-by-step guide: setup, profiles, packets, the honesty check, ATS notes, the operator page, backups, running as a service, troubleshooting |
| [docs/PROJECT_NOTES.md](docs/PROJECT_NOTES.md) | Notes on every part of the project: folders, modules, API routes, settings, tests, CI |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the pieces fit and why |
| [contracts/CONTRACT.md](contracts/CONTRACT.md) | The API contract (1.0.0) and its JSON schemas |
| [ops/MODEL_ON_MAC.md](ops/MODEL_ON_MAC.md) | Running the model and the service on a Mac |
| [engine/README.md](engine/README.md) | Engine commands and model server settings |
| [docs/decisions/](docs/decisions/) | Decision records |
| [MILESTONES.md](MILESTONES.md), [CHANGELOG.md](CHANGELOG.md) | Plan and history |
| [QA.md](QA.md) | Checks every change passes before merge |

## Service tiers

The product is planned as three tiers:

- **Free / slow:** a few packets a day, and the local model only when paid work isn't using it.
- **You apply, we supply** (self-serve): job matches plus tailored materials; the user submits.
- **We apply for you** (premium): a person submits applications by hand with the tailored materials, and the user gets a confirmation with the exact documents used. If no jobs are found and nothing is submitted in a month, that month is refunded.

Indeed and LinkedIn applications are never automated.

## Status

Working: profiles, parsing, matching, packets with the local model, the honesty and ATS checks, PDF downloads, usage limits, the operator queue, refunds logic, backups, and the Mac service.

Not wired yet: card payments (issue #2) and sending the confirmation email, which is written and off until a mailbox is configured (issue #3). See [MILESTONES.md](MILESTONES.md).

## License

MIT. See [LICENSE](LICENSE). Third-party packages and the model keep their own licenses: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Built with Llama: drafts are written with Meta Llama 3.1 8B Instruct in testing (Llama 3.1 Community License).
