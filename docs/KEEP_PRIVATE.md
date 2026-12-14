# Keeping personal files and details off GitHub

Jobbot3000 works with real resumes, so it sits next to private data all the time. This page covers where that data lives and the checks that keep it out of git.

## Where private things live

Keep them outside the repository, in `~/.jobbot3000/private/` (folder mode 700, files 600):

| File | What it holds |
| --- | --- |
| `profile.json` | Your real profile. Point the CLI at it: `jobbot generate --profile ~/.jobbot3000/private/profile.json ...` |
| `terms.txt` | Names and words that must never be committed, one per line (`#` starts a comment). |
| `notes.md` | Host names, addresses, users and accounts for your own machines. |
| `*.service`, scripts | Filled-in copies of templated ops files (for example `systemd/jobbot-review.service` with your user). |

The repository only holds fictional samples (`engine/fixtures/example-profile.json` is "Jordan Rivera") and templates with placeholders such as `<pi-user>`, `<pi-tailnet-ip>` and `you@gmail.com`.

## The guard: `tools/privacy_check.py`

A standard-library script that looks for:

- **Your private terms**, from `~/.jobbot3000/private/terms.txt`, `JOBBOT_PRIVATE_TERMS_FILE` or `JOBBOT_PRIVATE_TERMS`. Matching ignores case and spacing.
- **Email addresses**, except `example.*` domains, GitHub noreply, the commit attribution address and entries in `.privacy-allow`.
- **Phone numbers**, except fake `555` numbers.
- **Private network addresses**: 10/8, 172.16/12, 192.168/16 and the Tailscale range 100.64/10.
- **Secrets**: GitHub, AWS, OpenAI, Google and Slack tokens, private keys, and filled-in `*_PASSWORD=`, `*_SECRET=`, `*_TOKEN=`, `*_API_KEY=` settings.
- **Private files**: `.env` files (but `.example` copies are allowed), keys, databases, PDFs and Word files, and anything under `data/`, `private/`, `profiles/` or `resumes/`.

```bash
python3 tools/privacy_check.py --staged    # what you are about to commit
python3 tools/privacy_check.py --all       # every tracked file
python3 tools/privacy_check.py --history   # every commit ever made (slow)
```

### Where it runs

1. **Pre-commit and pre-push hooks.** Turn them on once per clone:
   ```bash
   git config core.hooksPath .githooks
   ```
   A commit or push with a problem is stopped, and the script says which file and line. Fix it; do not use `--no-verify`.
2. **CI.** The test suite runs `--all` on every pull request (`test_the_repository_is_clean`). CI has no private terms, so it checks the patterns, files and secrets only. Your terms list only works on your machine.
3. **Tests.** `engine/tests/test_privacy_check.py` covers the rules and checks that `.gitignore` still lists the private paths.

### When it flags something that is fine

- Use a fake value: a `555` phone, an `example.com` email, `100.64.0.7`.
- If it is truly public and needed, add the exact value on its own line to `.privacy-allow`, with a comment saying why.

## Rules for people and agents

- Never commit a real resume, profile, posting from a real application, `.env` file, database or backup.
- Write tests and docs with the fictional profile, never with your own details.
- Before making the repository public, run `--history`. Old commits keep whatever they once held, even after later commits remove it.
- Commit author emails are public on GitHub. Use your GitHub noreply address (`git config user.email <id>+<user>@users.noreply.github.com`) and turn on "Keep my email addresses private" in GitHub settings.
