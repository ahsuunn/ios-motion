#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v omarchy >/dev/null 2>&1 || \
  ! command -v jq >/dev/null 2>&1 || \
  ! command -v pgrep >/dev/null 2>&1; then
  echo "Cannot verify plugin and helper state: omarchy, jq and pgrep are required; plugin was not removed." >&2
  exit 1
fi

# Stop the active widget first so no pending save can recreate files after
# cleanup. Disabling does not remove the checkout or its cleanup helper.
if ! plugin_json="$(omarchy plugin list --json 2>/dev/null)"; then
  echo "Could not query plugin state; plugin was not removed." >&2
  exit 1
fi
if [[ -z "${plugin_json//[[:space:]]/}" ]]; then
  echo "Plugin list was empty; plugin was not removed." >&2
  exit 1
fi
if ! printf '%s' "$plugin_json" | jq -e '
  type == "array" and
  all(.[]; type == "object" and (.id | type) == "string" and (.enabled | type) == "boolean")
' >/dev/null 2>&1; then
  echo "Plugin list was not a valid array of plugin entries; plugin was not removed." >&2
  exit 1
fi
if ! plugin_state="$(printf '%s' "$plugin_json" | jq -er --arg id "$ID" '
  [.[] | select(.id == $id) | .enabled] as $states
  | if ($states | length) == 0 then "absent"
    elif ($states | length) == 1 then ($states[0] | tostring)
    else "invalid"
    end
' 2>/dev/null)"; then
  echo "Could not parse plugin state; plugin was not removed." >&2
  exit 1
fi
case "$plugin_state" in
  true)
    if ! omarchy plugin disable "$ID" >/dev/null 2>&1; then
      echo "Could not disable $ID; aborting before cleanup." >&2
      exit 1
    fi
    ;;
  false|absent)
    # Not enabled, or not known to the shell: no active widget to stop.
    ;;
  *)
    echo "Unexpected plugin state for $ID; plugin was not removed." >&2
    exit 1
    ;;
esac

# Let any helper started before disabling finish (or hit the panel deadline).
# pgrep returns 0 on a match, 1 when nothing matches, and 2 or 3 on an error;
# only exit 1 proves there is no in-flight helper.
helper_done=0
for _ in $(seq 1 12); do
  pgrc=0
  pgrep -f -- '/ahsuunn\.ios-motion/scripts/motion\.py (boot|save)$' >/dev/null 2>&1 || pgrc=$?
  if [[ "$pgrc" -eq 1 ]]; then
    helper_done=1
    break
  fi
  if [[ "$pgrc" -ne 0 ]]; then
    echo "Could not check for running motion helpers; plugin was disabled but not removed." >&2
    exit 1
  fi
  sleep 0.5
done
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
