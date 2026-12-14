# Architecture

One self-hosted Python service, a plain web page, and an optional local model. All processing happens on the host. No profile data goes to a paid AI service.

## Components

| Part | Built with | Notes |
|---|---|---|
| Web page | Plain HTML and JavaScript in `web/` | One column, large controls, works on phones. No build step. |
| API and generator | Python, FastAPI, uvicorn (`engine/jobbot/`) | One process. The contract is `contracts/CONTRACT.md` 1.0.0. |
| Local model | LM Studio, Ollama, llama.cpp or vLLM | Optional. Tested with Llama 3.1 8B (4-bit MLX) in LM Studio on a 16 GB M3. Paid AI hosts are refused. |
| Parsing | pypdf, python-docx | Text and suggested roles only. Nothing is stored until the user confirms it. |
| Matching | Local hashed embeddings plus rules | 256-dimension SHA-256 token features. No model download and no vector database. |
| Honesty and ATS checks | Plain Python rules | Deterministic. No model involved. |
| Storage | SQLite with Fernet encryption | Key in `data/.key` or `JOBBOT_DATA_KEY`, never in git. Deleting a profile removes its rows. |
| PDF | fpdf2 | Rendered from the Markdown, which stays the source of truth. |
| Email | Standard library SMTP | Off until a mailbox is configured. |

## Data flow

1. **Profile.** A resume upload is parsed into text and suggested roles. The user ticks and fixes the roles and confirms each line. The confirmed profile is stored encrypted, once.
2. **Decision.** A posting is scored against the profile: pay floor, commute area, excluded titles, relocation, clearance, fit. A hard stop skips it.
3. **Template.** The resume, cover letter and notes are rendered from profile facts only, with the bullets that best match the posting first. A keyword map links posting lines to profile evidence, and lines with none become gaps.
4. **Rewrite.** If a local model answers, it rewrites the template for the posting. It gets the template without the name, contact lines and education, and only the core of a long posting, and must answer in JSON.
5. **Put back and check.** The profile's own header and education are put back. The honesty check compares every employer, title, date, number, contact detail and credential with the profile. A failing draft is dropped for the template, and the notes say why.
6. **Report.** The ATS keyword report goes in the notes. The packet is saved, encrypted, and the day's usage is counted.
7. **Premium.** A person submits the application by hand from the operator page, records what was sent, and a confirmation with the exact documents goes to the outbox (and by email when it is on).

## Design choices

- **The model is a rewriter, not a source.** Facts come only from the confirmed profile. The model may reorder and reword; the honesty check decides whether its words are used. The template is always a valid answer.
- **Hold back what the model gets wrong.** Small models filled contact placeholders with invented ones and reworded "no degree" away, so those lines never reach the model.
- **Rules over a second model.** A model-built evidence map before drafting was measured and dropped: no gain in 16 drafts, and a second call would add 20 to 40 seconds (issue #143).
- **One model call at a time.** A gate serializes model calls; paid work goes first and free requests fall back to the template after a short wait.
- **Local by default.** The server binds to 127.0.0.1. Reaching it from elsewhere is a choice (Tailscale, a reverse proxy) and warns if the operator routes would be open.

## Capacity

- One rewrite takes 35 to 70 seconds on a 16 GB M3; the limit is 120 seconds, then the template is used.
- The premium tier is limited by a person's time: 5 to 15 minutes per application once the materials exist, 20 packets a month by default.

## Where to look

- Module by module: [docs/PROJECT_NOTES.md](docs/PROJECT_NOTES.md)
- Using it: [docs/GUIDE.md](docs/GUIDE.md)
- Decisions: [docs/decisions/](docs/decisions/)
