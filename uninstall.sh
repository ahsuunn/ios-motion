#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

omarchy plugin disable "$ID" 2>/dev/null || true
omarchy plugin remove "$ID" --yes 2>/dev/null || true

# Remove only files whose ownership record this plugin can verify. User files
# and unverified content are left untouched.
cleanup_ok=0
if [[ -f "$ROOT/scripts/motion.py" ]]; then
  if cleanup_output="$(timeout 5s python3 -S "$ROOT/scripts/motion.py" cleanup 2>&1)"; then
    cleanup_ok=1
  else
    echo "$cleanup_output" >&2
    echo "Cleanup was incomplete; owned files or the ownership record were preserved." >&2
  fi
else
  echo "Helper not found; left settings and toggle file in place." >&2
fi

hyprctl reload >/dev/null 2>&1 || true

if [[ "$cleanup_ok" -eq 1 ]]; then
  echo "Removed $ID. Workspace animations are back to Omarchy defaults."
else
  echo "Removed $ID, but cleanup was incomplete; run the cleanup helper again before assuming defaults." >&2
  exit 1
fi
