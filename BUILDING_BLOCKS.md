# Building Blocks for Jobbot3000

## Primary Recommendation: Resume Matcher

**Repository:** https://github.com/srbhr/Resume-Matcher  
**Stars:** ~29k  
**License:** Apache 2.0  
**Status:** Actively maintained (v1.4+ as of late 2026)

### Why it fits Jobbot3000
- Fully supports **Ollama** and any OpenAI-compatible local server. Resume and job data never leave the machine when using local models.
- Master resume → tailored resume + cover letter for a specific job description.
- Built-in fact-checking / guardrails that prevent the model from inventing employers, dates, metrics, or skills not present in the original.
- ATS-friendly PDF export with multiple templates.
- Application tracker board.
- Keyword matching and match scoring.
- Self-hosted (Docker or local Python + Node).
- Used by 200k+ job seekers; strong community and documentation.

### How we will use it
- Fork or clone as the generation/tailoring core.
- Point it at our local Ollama instance.
- Extend or wrap it with:
  - Our structured master profile schema (skills, programs, preferences for salary/commute/etc.).
  - Low-friction conversational onboarding.
  - The two commercial tiers (self-serve materials + manual “We Apply For You” workflow).
  - Email confirmation of submissions for the premium tier.
  - The “no jobs found / no work done = refund” guarantee logic.

### Setup notes
- Docker is the fastest path: `docker compose up -d` then connect Ollama at `http://host.docker.internal:11434`.
- Or run backend + frontend locally.
- Docs: https://resumematcher.fyi/docs/

## Other options considered
- Local Streamlit + Ollama resume tools (lighter but less complete).
- ATS Buddy and similar pure-local analyzers.
- Building from scratch on FastAPI + Ollama (more control, more work).

**Decision:** Start from Resume Matcher for the core tailoring engine, then layer Jobbot3000-specific product features (tiers, manual apply process, billing, mobile-friendly profile setup) on top or alongside it.

**Update (2026-12-12):** The first engine is in this repo, alongside the fork, not a vendor of it. It uses the same rule the fork is for: local Ollama only, and no invented employers, dates, metrics, or skills. See `docs/decisions/0004-generation-engine.md`.

## Legacy Indeed Applicant extract
The existing Grok bot work (master resume, configs, preferences, tailoring rules) was exported as the legacy Indeed applicant extract. It holds the owner's personal data, so it is kept outside the repository (see `docs/KEEP_PRIVATE.md`); its rules live on in the engine and the contract.