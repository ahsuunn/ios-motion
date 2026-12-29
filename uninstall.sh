#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Clean owned plugin files before touching the checkout. If this script is run
# from the installed plugin directory, removing the plugin first would delete
# the helper this uninstaller needs to finish or retry cleanup.
if [[ ! -f "$ROOT/scripts/motion.py" ]]; then
  echo "Helper not found; plugin was not removed and settings/toggle were left in place." >&2
  exit 1
fi

if cleanup_output="$(timeout 5s python3 -S "$ROOT/scripts/motion.py" cleanup 2>&1)"; then
  :
else
  echo "$cleanup_output" >&2
  echo "Cleanup was incomplete; plugin was not removed so cleanup can be retried." >&2
  exit 1
fi

omarchy plugin disable "$ID" 2>/dev/null || true
omarchy plugin remove "$ID" --yes 2>/dev/null || true
hyprctl reload >/dev/null 2>&1 || true

echo "Removed $ID. Workspace animations are back to Omarchy defaults."
