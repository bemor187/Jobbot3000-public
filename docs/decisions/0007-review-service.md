# 0007 — Review server is a systemd unit

Date: 2026-12-12
Status: accepted

## Context

Decision 0006 started the review page with `nohup`. That process dies when the Pi reboots. A watchdog on the owner's network already restarts systemd units that are `inactive` or `failed`, at most three times an hour. It does not adopt a process that is not a unit. Its setup is kept outside the repository.

## Decision

1. The review server on the Pi named web is `jobbot-review.service` (`systemd/jobbot-review.service`). `Restart=always` covers a crash. `WantedBy=multi-user.target` covers a reboot.
2. The unit listens on `0.0.0.0:8765` from the existing review tree. nginx is not part of this unit and is not reloaded.
3. The old `nohup` process is not the service. It was stopped before the unit was enabled so port 8765 has one owner.
4. The watchdog lists `jobbot-review` for the review host (set 2026-12-12).

## Consequences

Checked on web the same day: the unit is `active` and `enabled`, health returned contract 1.0.0, and killing the main pid brought a new pid back with health ok. A reboot of web was not performed. After the watchdog edit, a dead review unit is restarted by it, up to three times an hour. Profiles stay in `~/review/Jobbot3000/data/`.
