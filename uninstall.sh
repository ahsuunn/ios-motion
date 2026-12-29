#!/usr/bin/env bash
set -euo pipefail

ID="ahsuunn.ios-motion"
CFG="${XDG_CONFIG_HOME:-$HOME/.config}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}"

omarchy plugin disable "$ID" 2>/dev/null || true
omarchy plugin remove "$ID" --yes 2>/dev/null || true

rm -f "$STATE/omarchy/toggles/hypr/ios-motion.lua"
rm -rf "$CFG/omarchy-ios-motion"
hyprctl reload >/dev/null 2>&1 || true

echo "Removed $ID. Workspace animations are back to Omarchy defaults."
