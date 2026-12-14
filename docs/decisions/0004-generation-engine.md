# 0004 — Verified-content generator alongside the Resume Matcher fork

Date: 2026-12-12
Status: accepted

## Context

BUILDING_BLOCKS.md chooses the Resume Matcher fork as the tailoring core because it speaks Ollama and refuses invented employers, dates, metrics, and skills. The fork is a separate product (FastAPI, Next.js, Postgres, its own resume JSON). The legacy extract has a stricter prompt: canonical dates, a banned-claim list, gap sentences, and a manual submit step. Vendoring that application into this repo would block the shared contract on a second install.

## Decision

Jobbot3000 owns a small generator that implements the legacy prompt and the Resume Matcher anti-fabrication rule:

- The template selects, reorders, and rephrases only bullets and skills that are on the profile.
- Every packet runs a deterministic checker (banned claims, canonical years, SSN patterns) before it is stored.
- If Ollama is up, its draft is used only when that same checker passes. Otherwise the template is the packet and `generator` is `template`.
- Cover letters do not open with "I am writing to express my interest" and do not invent a recipient's name. That matches the fork's cover-letter guards (`COVER_LETTER_PROMPT` in the Resume Matcher repo).

The fork stays at github.com/bemor187/Resume-Matcher. We do not copy its tree. A later issue can adopt its PDF templates if we want them.

## Consequences

Generation works with Ollama stopped. We do not inherit the fork's UI or its database. Prompt wording can drift from upstream until someone diffs it on purpose.
