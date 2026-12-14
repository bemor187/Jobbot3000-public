#!/bin/sh
# Starts the Jobbot3000 server for the launchd agent (com.jobbot3000.serve).
# Settings come from ~/.jobbot3000/jobbot.env, or the file named by JOBBOT_ENV_FILE.
# JOBBOT_HOST and JOBBOT_PORT in that file choose where it listens (default 127.0.0.1:8765).
set -eu

repo=$(cd "$(dirname "$0")/../.." && pwd)
env_file=${JOBBOT_ENV_FILE:-"$HOME/.jobbot3000/jobbot.env"}

if [ -f "$env_file" ]; then
  set -a
  . "$env_file"
  set +a
fi

python="$repo/engine/.venv/bin/python"
if [ ! -x "$python" ]; then
  echo "No virtual environment at $repo/engine/.venv. Make it first, as ops/MODEL_ON_MAC.md says." >&2
  exit 1
fi

cd "$repo/engine"
exec "$python" -m jobbot serve --host "${JOBBOT_HOST:-127.0.0.1}" --port "${JOBBOT_PORT:-8765}"
