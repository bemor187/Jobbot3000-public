# 0006 — Pi review host

Date: 2026-12-12
Status: accepted

## Context

Milestone 3 asks for the phone UI to be reviewable on the Pi named web over Tailscale. That Pi already serves the nginx hub on port 80. `scripts/web-hub.sh` and `update.sh` on that host are for the hub, not for this app.

## Decision

1. The review copy lives in `~/review/Jobbot3000` on the Pi, user `<pi-user>`.
2. It listens on `0.0.0.0:8765`. nginx is not edited and is not reloaded.
3. The process is started with `nohup` from `engine/` and the pid is `~/review/jobbot.pid`. It does not survive a reboot. A systemd unit was not installed.
4. The checked URL on 2026-12-12 is http://<pi-tailnet-ip>:8765 . Health, the HTML page, `/favicon.ico` (204), and `/api/v1/sample-jobs` answered from this Windows host over Tailscale.
5. Ollama was not listening. Packets on that host use the verified template.
6. The review tree is a source tarball of the branch. It excludes `.git`, `engine/.venv`, `data/`, and pytest cache. The Fernet key is created on the Pi the first time a profile is saved. It is not copied from the build machine.

Restart steps are in `ops/REVIEW.md`.

## Consequences

A reboot of the Pi takes the review page down until someone runs the restart command. The hub on port 80 is unchanged.
