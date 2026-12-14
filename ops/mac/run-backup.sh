#!/bin/sh
# Daily backup for the launchd agent com.jobbot3000.backup. Keeps the newest JOBBOT_BACKUP_KEEP
# backups (default 14) in JOBBOT_BACKUP_DIR (default ~/.jobbot3000/backups). The key is left out.
set -eu

repo=$(cd "$(dirname "$0")/../.." && pwd)
env_file=${JOBBOT_ENV_FILE:-"$HOME/.jobbot3000/jobbot.env"}
if [ -f "$env_file" ]; then
  set -a
  . "$env_file"
  set +a
fi

target=${JOBBOT_BACKUP_DIR:-"$HOME/.jobbot3000/backups"}
mkdir -p "$target"
chmod 700 "$target"
cd "$repo/engine"
exec "$repo/engine/.venv/bin/python" -m jobbot backup --to "$target" --keep "${JOBBOT_BACKUP_KEEP:-14}"
