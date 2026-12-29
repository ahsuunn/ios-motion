#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="${XDG_CONFIG_HOME:-$HOME/.config}"
DST="$CFG/omarchy/plugins/$ID"

if [[ -L "$DST" ]]; then
  echo "Refusing to install into symlink $DST." >&2
  exit 1
fi
if [[ -d "$DST" ]] && [[ -n "$(ls -A "$DST" 2>/dev/null)" ]]; then
  if [[ ! -f "$DST/manifest.json" ]] || ! jq -e --arg id "$ID" '.id == $id' "$DST/manifest.json" >/dev/null 2>&1; then
    echo "Refusing to install into $DST: directory is not managed by $ID." >&2
    exit 1
  fi
fi

mkdir -p "$DST"
# Keep unrelated files that may already live in the plugin directory; only
# overwrite the files this checkout provides.
rsync -a \
  --exclude '.git' \
  --exclude '.gitignore' \
  --exclude '.test-*' \
  --exclude 'tests' \
  --exclude '__pycache__' \
  "$SRC/" "$DST/"

if omarchy plugin list --json 2>/dev/null | jq -e --arg id "$ID" '
  .[] | select(.id == $id and .enabled == true)
' >/dev/null 2>&1; then
  echo "Installed $ID (already enabled)."
else
  omarchy-shell -q shell reloadPlugins || true
  sleep 0.5
  omarchy plugin enable "$ID" --section left --after rob.scratchpad 2>/dev/null \
    || omarchy plugin enable "$ID" --section left
  echo "Installed and enabled $ID."
fi

# A full shell restart is the only reliable way for an updated bar widget to
# pick up new QML and for the plugin's boot pass to see the new defaults.
omarchy restart shell >/dev/null 2>&1 || true
