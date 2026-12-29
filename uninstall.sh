#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Stop the active widget first so no pending save can recreate files after
# cleanup. Disabling does not remove the checkout or its cleanup helper.
if command -v omarchy >/dev/null 2>&1 && command -v jq >/dev/null 2>&1; then
  if omarchy plugin list --json 2>/dev/null | jq -e --arg id "$ID" '
    .[] | select(.id == $id and .enabled == true)
  ' >/dev/null 2>&1; then
    if ! omarchy plugin disable "$ID" >/dev/null 2>&1; then
      echo "Could not disable $ID; aborting before cleanup." >&2
      exit 1
    fi
  fi
fi

# Let any helper started before disabling finish (or hit the panel deadline).
helper_done=0
if command -v pgrep >/dev/null 2>&1; then
  for _ in $(seq 1 12); do
    if ! pgrep -f -- '/ahsuunn\.ios-motion/scripts/motion\.py (boot|save)$' >/dev/null 2>&1; then
      helper_done=1
      break
    fi
    sleep 0.5
  done
else
  sleep 1
  helper_done=1
fi
if [[ "$helper_done" -ne 1 ]]; then
  echo "A motion helper is still running; plugin was disabled but not removed." >&2
  exit 1
fi

if [[ ! -f "$ROOT/scripts/motion.py" ]]; then
  echo "Helper not found; plugin was not removed and settings/toggle were left in place." >&2
  exit 1
fi

if cleanup_output="$(timeout 5s python3 -S "$ROOT/scripts/motion.py" cleanup 2>&1)"; then
  :
else
  echo "$cleanup_output" >&2
  echo "Cleanup was incomplete; plugin was disabled but not removed so cleanup can be retried." >&2
  exit 1
fi

omarchy plugin remove "$ID" --yes 2>/dev/null || true
hyprctl reload >/dev/null 2>&1 || true

echo "Removed $ID. Workspace animations are back to Omarchy defaults."
