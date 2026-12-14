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
target="$agents/$label.plist"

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

sed -e "s|__REPO__|$repo|g" -e "s|__HOME__|$HOME|g" "$here/$label.plist" > "$target"
plutil -lint "$target" >/dev/null

domain="gui/$(id -u)"
launchctl bootout "$domain/$label" 2>/dev/null || true
launchctl bootstrap "$domain" "$target"
echo "Loaded $label. Logs: $HOME/Library/Logs/jobbot3000/serve.log"
echo "Check it with: launchctl print $domain/$label | grep state"
