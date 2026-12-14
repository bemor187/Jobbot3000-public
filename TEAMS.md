# Dual-Team Development Plan

Jobbot3000 is structured so two teams (or agents) can work independently toward the same goal while sharing a minimal contract.

## Team A — Core Engine & Operations
**Focus:** Local AI, data model, generation, matching, and the manual apply workflow.

Responsibilities:
- Structured master profile schema (from the owner's earlier Indeed applicant system, kept outside the repository).
- Local resume/PDF parsing.
- Ollama integration and tailored resume + cover letter generation (start from the Resume Matcher fork).
- Local embeddings + job matching.
- Internal tools for the "We Apply For You" tier (generate materials, track submissions, trigger confirmation emails).
- Capacity tracking and the refund logic (zero applications submitted = full refund).
- Enforce verified-content-only rules from the legacy extract.

Can develop and test largely offline or on the Pi via Tailscale.

## Team B — User Experience & Product Surface
**Focus:** Mobile-friendly web app, onboarding, self-serve delivery, and commercial packaging.

Responsibilities:
- Responsive web UI that works on phones (low-friction profile setup: upload + short conversation).
- Dashboard for viewing/editing profile, downloading documents, and reviewing matches.
- Self-serve materials delivery and basic rate limits / free-slow tier.
- Hosting and internal review on the Pi named "web" via Tailscale.
- Payment collection and user-facing "no jobs found = refund" messaging.
- Upsell paths.

## Shared Contract (keeps teams independent)
1. **Master profile JSON schema** — agreed structure for skills, programs, work history, preferences (salary, commute, location, availability, etc.).
2. **Generated document format** — Markdown or PDF output for tailored resume and cover letter.
3. **Handoff interface** — simple API endpoint or file-based exchange: "generate materials for this profile + job description."
4. **Review environment** — Pi "web" + Tailscale for serving files and reviewing the web UI securely.

## User Side Status
The user-facing experience is still in design:
- Must be low-friction and mobile-friendly.
- Profile setup collects the rich data already present in the legacy extract with minimal user effort.
- Generated documents and matches are reviewable on the Pi via Tailscale before public launch.

## Why this duality works
- Team A owns the hard technical core and the manual process that already exists in the Grok bot extract.
- Team B owns the product surface and can iterate on UX independently.
- Convergence points are the shared schema, document format, and the two commercial tiers.
- No team blocks the other for long periods.

## Plan updates for duality
The original milestones remain valid. They are simply assigned to tracks:
- Milestones 1, 2, 4, 5 → primarily Team A
- Milestones 3, 6, 7 → primarily Team B
- Milestone 8 is joint.

No major architectural changes required. The local/self-hosted design and privacy rules stay the same. The Pi + Tailscale is added as the internal review and file-sharing layer.