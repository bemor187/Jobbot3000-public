# QA

Every change goes through the same checks before it merges. GitHub runs them on each pull request and on `main` (`.github/workflows/qa.yml`).

## Run them locally

From `engine/`:

```text
python -m pip install -r requirements.txt ruff
python -m ruff check .
python -m pytest -q
```

From the repo root:

```text
for f in web/*.js; do node --check "$f"; done
```

On Windows, run the `node --check` line once per file in `web/`.

## Before a merge

1. The issue's acceptance criteria are met.
2. The change has a test that fails without it, where it can be tested.
3. Lint and the full test suite pass, here and on the pull request.
4. The diff is read through a second time for bugs, leftover debug code, secrets and changes outside the issue.
5. The pull request links its issue (`Closes #N`), and HANDOFF, CHANGELOG or README are updated when behaviour or setup changes.

The live model test (`JOBBOT_LIVE_OLLAMA=1`) stays a manual step on a machine with a model. See `engine/README.md`.
