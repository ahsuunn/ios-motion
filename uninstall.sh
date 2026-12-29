#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

omarchy plugin disable "$ID" 2>/dev/null || true
omarchy plugin remove "$ID" --yes 2>/dev/null || true

# Remove only files whose managed header or schema this plugin recognises.
# User files in the settings directory are left untouched.
if [[ -f "$ROOT/scripts/motion.py" ]]; then
  timeout 5s python3 -S "$ROOT/scripts/motion.py" cleanup \
    || echo "Could not verify owned files within the deadline; left settings and toggle file in place." >&2
else
  echo "Helper not found; left settings and toggle file in place." >&2
fi

hyprctl reload >/dev/null 2>&1 || true

echo "Removed $ID. Workspace animations are back to Omarchy defaults."
