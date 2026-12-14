# Keeping Jobbot3000 running

For a server other people use, three things: the process restarts by itself, something outside checks that it answers, and the data is backed up every day.

## 1. Restart on its own

- **Mac:** `sh ops/mac/install-service.sh` loads two launchd agents: `com.jobbot3000.serve` (starts at login, restarts after a crash) and `com.jobbot3000.backup` (daily at 03:15). Logs are in `~/Library/Logs/jobbot3000/`.
- **Linux:** the templates in `systemd/`: `jobbot.service` (restart on failure) plus `jobbot-backup.service` and `jobbot-backup.timer`. Replace `<user>` and `<repo>`, put the settings in `/etc/jobbot3000/jobbot.env` (mode 600), then:

  ```text
  sudo cp systemd/jobbot.service systemd/jobbot-backup.* /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable --now jobbot jobbot-backup.timer
  ```

For hosted use, put it behind an HTTPS reverse proxy (Caddy or nginx), keep `JOBBOT_HOST=127.0.0.1`, and set `JOBBOT_TRUST_PROXY=1`, `JOBBOT_ACCOUNTS=1` and `JOBBOT_OPERATOR_TOKEN`.

## 2. Health checks

- `GET /api/v1/health`: always 200, with what is on (model, email, accounts, payments).
- `GET /api/v1/ready`: **200 only when the database opens, writes, reads back and passes SQLite's quick check, the key decrypts, and the disk has over 100 MB free**; otherwise 503. The model is reported but does not fail it, since packets fall back to the template.

Point an uptime monitor (any service that polls a URL) at `/api/v1/ready` and alert on anything but 200. On the machine itself:

```text
curl -fsS http://127.0.0.1:8765/api/v1/ready
```

## 3. Backups

Daily at 03:15, newest 14 kept, key left out (see [BACKUP.md](BACKUP.md)). By hand:

```text
.venv/bin/python -m jobbot backup --to /path/to/backups --keep 14
```

`--keep` only removes folders this tool wrote (`jobbot-backup-*` with a manifest). Keep the key (`data/.key` or `JOBBOT_DATA_KEY`) in a separate safe place, and copy the backup folder off the machine now and then. Practise a restore once, as BACKUP.md describes.
