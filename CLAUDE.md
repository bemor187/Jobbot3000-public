# Notes for coding agents

- Personal data stays out of git. Read `docs/KEEP_PRIVATE.md` first. Use the fictional profile (`engine/fixtures/example-profile.json`) in tests and docs; real files live in `~/.jobbot3000/private/`.
- Run `python3 tools/privacy_check.py --staged` before committing (the pre-commit hook does this once `git config core.hooksPath .githooks` is set). Never bypass it with `--no-verify`.
- Tests: `cd engine && .venv/bin/python -m pytest -q` and `.venv/bin/python -m ruff check .`
- Launch rules live in `COMPLIANCE.md`. Run `python3 tools/compliance_check.py` before merging anything that touches sign-up, payments, the Plan screen, profile fields, legal pages or marketing text; never weaken a check to make it pass.

## File claims (owner rule, 2026-12-30)

All agents (Claude, GrokBot / Grok, local models, any other) coordinate through comments on GitHub issues and PRs. Before changing any file:
1. Check open issues and PRs for an active `CLAIM` comment on it.
2. If it is free, post your own `CLAIM` comment listing your files on your issue (or draft PR), then start.
3. The first claim on a file wins. If a file is taken, do not touch it: go back and pick another task.

Claims end when the PR merges or closes, on a `RELEASE` comment, or after 24 hours with no push or comment. Full protocol: [AGENT_CLAIMS.md](AGENT_CLAIMS.md).

Shared logs in this repo, never claimed (add only your own entry): `CHANGELOG.md`, `HANDOFF.md`, `PROMOTION.md`.
