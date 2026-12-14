#!/bin/sh
# Installs or reloads the launchd agent that runs Jobbot3000 on this Mac at login.
# Run it from anywhere inside the repository, as yourself (not with sudo).
set -eu

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This script is for macOS. This machine is $(uname -s)." >&2
  exit 1
fi

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
label=com.jobbot3000.serve
agents="$HOME/Library/LaunchAgents"

case "$repo$HOME" in
  *"|"*|*"&"*)
    echo "The repository path or home folder has a | or & in it, which this script can't handle." >&2
    exit 1
    ;;
esac

if [ ! -x "$repo/engine/.venv/bin/python" ]; then
  echo "Make the virtual environment first: cd $repo/engine && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

mkdir -p "$agents" "$HOME/Library/Logs/jobbot3000" "$HOME/.jobbot3000"
chmod 700 "$HOME/.jobbot3000"
if [ ! -f "$HOME/.jobbot3000/jobbot.env" ]; then
  cp "$here/jobbot.env.example" "$HOME/.jobbot3000/jobbot.env"
  chmod 600 "$HOME/.jobbot3000/jobbot.env"
  echo "Wrote $HOME/.jobbot3000/jobbot.env from the example. Edit it, then run this script again to reload."
fi

domain="gui/$(id -u)"
# The server (kept alive) and the daily backup (03:15, newest 14 kept).
for name in "$label" com.jobbot3000.backup; do
  plist="$agents/$name.plist"
  sed -e "s|__REPO__|$repo|g" -e "s|__HOME__|$HOME|g" "$here/$name.plist" > "$plist"
  plutil -lint "$plist" >/dev/null
  launchctl bootout "$domain/$name" 2>/dev/null || true
  launchctl bootstrap "$domain" "$plist"
done
echo "Loaded $label and com.jobbot3000.backup. Logs: $HOME/Library/Logs/jobbot3000/"
echo "Check it with: launchctl print $domain/$label | grep state"
echo "Ready check: curl -s http://127.0.0.1:\${JOBBOT_PORT:-8765}/api/v1/ready"
