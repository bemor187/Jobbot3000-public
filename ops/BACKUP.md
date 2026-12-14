# Backup and restore

Everything Jobbot3000 stores is in the data folder (`data/`, or `JOBBOT_DATA_DIR`):

- `jobbot.sqlite`: profiles, packets, applications, payments, all encrypted.
- `outbox/`: confirmation files.
- `.key`: the key that decrypts the database. Without it nothing can be read.

Losing the database or the key loses every user's data.

## Back up

From `engine/`:

```text
python -m jobbot backup --to /path/to/backups
```

This writes a folder such as `jobbot-backup-20261213-0400` with a consistent copy of the database (safe while the server runs), the outbox and a `manifest.json` with a checksum.

The key is left out by default, so a stolen backup folder can't be read. Keep one copy of `data/.key` (or the `JOBBOT_DATA_KEY` value) somewhere separate, such as a password manager. To put the key in the backup too:

```text
python -m jobbot backup --to /path/to/backups --include-key
```

Only do that when the backup itself is stored somewhere safe, because anyone with that folder can read every profile.

## Run it daily

macOS or Linux, with `crontab -e` (03:15 every day):

```text
15 3 * * * cd /path/to/Jobbot3000/engine && .venv/bin/python -m jobbot backup --to /path/to/backups >> /path/to/backups/backup.log 2>&1
```

Windows: in Task Scheduler, make a daily task that runs `.venv\Scripts\python.exe -m jobbot backup --to D:\jobbot-backups` with `engine` as the start folder.

Add `--keep 14` to keep only the newest 14 backup folders. The Mac service installer and the Linux timer in `systemd/` do this daily; see [ALWAYS_ON.md](ALWAYS_ON.md).

## Restore

Restore only goes into a data folder that has no database, so it can't overwrite live data. Stop the server, move the current data folder aside (or set `JOBBOT_DATA_DIR` to a new folder), then:

```text
python -m jobbot restore --from /path/to/backups/jobbot-backup-20261213-0400
```

It checks the checksum and SQLite's integrity check first. A key in the backup is copied in when the data folder has none, and the restore stops if the data folder already holds a different key. At the end it says whether the key in place can read the restored profiles. If it says no key is in place, put the saved `.key` file in the data folder (or set `JOBBOT_DATA_KEY`) before starting the server. Starting the server without it makes a new key that can't read the old data.
