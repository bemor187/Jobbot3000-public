# Notes for coding agents

- Personal data stays out of git. Read `docs/KEEP_PRIVATE.md` first. Use the fictional profile (`engine/fixtures/example-profile.json`) in tests and docs; real files live in `~/.jobbot3000/private/`.
- Run `python3 tools/privacy_check.py --staged` before committing (the pre-commit hook does this once `git config core.hooksPath .githooks` is set). Never bypass it with `--no-verify`.
- Tests: `cd engine && .venv/bin/python -m pytest -q` and `.venv/bin/python -m ruff check .`
