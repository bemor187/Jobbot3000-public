# 0001 — Shared contract is JSON Schema plus one generate handoff

Date: 2026-12-12
Status: accepted

## Context

Team A and Team B need to work at the same time. TEAMS.md lists four shared items: the master profile, the document format, a generate handoff, and the Pi review host. No schema was written yet.

## Decision

Contract version 1.0.0 lives in `contracts/`. The profile, job, generate envelope, generate response, and manual-apply record are JSON Schema draft 2020-12. Markdown is the document source of truth and PDF is a rendering. The handoff is `POST /api/v1/generate` and the same call through `python -m jobbot.cli generate`.

## Consequences

Either track can ship against fixtures that validate. A breaking change requires a new `schema_version` and a contract issue. The Pi is the review host, not part of the schema.
