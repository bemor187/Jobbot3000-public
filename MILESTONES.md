# Milestones

Use GitHub Issues + Milestones to track these. Order is suggested; adjust as needed.

**Team ownership (for independent work):**
- Team A (Core Engine & Operations): Milestones 1, 2, 4, 5
- Team B (User Experience & Product Surface): Milestones 3, 6, 7
- Joint: Milestone 8

See TEAMS.md for the full dual-team plan, shared contract, and Pi/Tailscale notes.

## Milestone 1: Foundation (Team A)
- [x] Private repo with goals, architecture, and process docs (done)
- [x] Structured master profile schema (skills, programs/tools, work history, preferences: salary, commute, location, etc.)
- [x] Local resume parsing (PDF/DOCX → structured data). v1 returns text plus a draft. The user confirms lines before they are stored.
- [ ] Basic local LLM setup that can answer questions about a profile. The ask route answers from the profile with no network. The local model (Ollama, or an OpenAI-style server with `JOBBOT_MODEL_API=openai`) is called for tailoring when it is up. No model is set up yet, so that path is tested against fake servers only. `python -m jobbot model-check` checks a real one. Model-worded answers in the ask box are fact-checked and have their own daily limit.

## Milestone 2: Generation Engine (Team A)
- [x] Generate tailored resume from master profile + job description (local model only)
- [x] Generate tailored cover letter
- [x] Template-based structure so only variable parts need generation
- [x] Caching of generated documents

### Draft quality with the local model (Team A)

Measured on the M3 with LM Studio and llama-3.1-8b-instruct (2026-12-14). A draft takes 35-70s; most of it is writing, not reading the prompt.

- [x] Resume input stays structured. PDF and DOCX are parsed to text, then to profile lines the user confirms (Milestone 1). The model sees only a resume rendered from the confirmed profile, never the PDF. Nothing to add.
- [x] Long postings trimmed to their core for the prompt: summary, responsibilities, requirements, pay (issue #139, PR #140). A 4,025-character posting went from a 7,237- to a 4,389-character prompt. Draft time stayed about the same (57s against 60s); the gain is room in the 8,192-token context.
- [x] ATS keyword check on the finished draft, separate from the honesty check (issue #141, PR #142). It reports which of the posting's profile-backed terms the resume and letter use. It costs 0.3 ms and never blocks a draft. Live drafts matched the template (7/7).
- [ ] Show the packet notes on the web page (issue #145). The ATS section and the reasons a model draft was refused are in the notes, which only the API and `model-check` show today.
- Not done: a two-step "fact-lock" prompt (issue #143, closed). A second model call would add about 20-40s a draft. A one-call fact sheet built from `keyword_map` gave no gain in 16 interleaved drafts (honesty 7/8 with it, 8/8 without; same ATS coverage; time within noise). The honesty check and the contact lines kept from the model hold the facts instead. Code on the `fact-sheet` branch.
- [x] The education lines are locked like the contact lines: the model never words them (issue #144). Before, 2 of about 22 live drafts were refused for "completed coursework" without "no degree".

## Milestone 3: Web Interface (Team B)
- [x] Mobile-friendly signup and profile setup (upload + short form, sample profile)
- [x] Dashboard showing profile, matches, and generated documents
- [x] Works well on phones (one column, large controls)
- [x] Reviewable on the Pi "web" via Tailscale. Checked 2026-12-12 at http://<pi-tailnet-ip>:8765 (port 8765, nginx untouched). See `ops/REVIEW.md`.

## Milestone 4: Self-Serve Tier ("You Apply, We Supply") (Team A + B)
- [x] Job matching (local hashed embeddings plus the legacy weights)
- [x] Deliver tailored materials to the user
- [x] Basic usage limits / credits (3 / 30 / 100 per day)

## Milestone 5: Manual Apply Tier ("We Apply For You") (Team A)
- [x] Internal workflow for generating materials and tracking submissions. Operator page at `/operator.html` lists the queue across profiles and the month's refunds.
- [x] Finding jobs for premium profiles: the operator loads postings found by hand and sees the best matches per profile (issue #110).
- [ ] Email confirmation of every application (job link + exact documents used). The outbox file is written and the email code is merged. It stays off until the host has a mailbox setting (issue #3).
- [x] Capacity tracking so we do not oversell (default 20 premium packets a month)

## Milestone 6: Billing & Guarantee (Team B)
- [ ] Payment for packages or monthly plans. Needs a provider choice.
- [x] "No jobs found / no applications submitted = full refund for that month" logic and process
- [x] Clear user-facing policy text

## Milestone 7: Free / Slow Tier (Team B)
- [x] Rate-limited or queued free generations
- [x] Clear upsell path to paid tiers

## Milestone 8: Launch Readiness (Joint)
- [x] Data deletion flow
- [x] Basic privacy policy and terms (drafts in docs/, not a legal review)
- [x] Pricing set: self-serve $9 and premium $49 a month, with 50% off each subscriber's first 3 months (owner, 2026-12-14; was $2 and $4 on 2026-12-13). Premium capacity stays at the default of 20 packets a month.
- [ ] First real users (even if manual onboarding)

## Non-Technical Ongoing
- Manual application process documentation
- Pricing experiments
- Marketing ideas (once product works)