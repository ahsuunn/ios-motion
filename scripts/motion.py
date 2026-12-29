#!/usr/bin/env python3
"""Persist and apply the iOS Motion workspace/scratchpad animation settings.

Reads a settings object from stdin (`boot` uses it only when no saved file
exists), validates it, writes the state file and the Omarchy Hyprland toggle
file, then applies the same Lua through `hyprctl eval` for an instant change.

Usage:
  motion.py boot < defaults.json
  motion.py save < settings.json

Prints one JSON object on stdout:
  {"ok": true, "applied": true, "state": {...}, "error": ""}
Any failure keeps the existing files untouched where possible and reports
`ok: false`.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

WORKSPACE_STYLES = {"slide", "fade", "slidefade"}
SCRATCHPAD_STYLES = {"bottom", "top", "fade"}
LUA_FILE_NAME = "ios-motion.lua"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "omarchy-ios-motion"


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "omarchy" / "toggles" / "hypr"


def settings_path() -> Path:
    return config_dir() / "settings.json"


def lua_path() -> Path:
    return state_dir() / LUA_FILE_NAME


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def read_stdin_json():
    raw = sys.stdin.read()
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def normalized_curve(value, fallback):
    if not isinstance(value, list) or len(value) != 4 or not all(is_number(v) for v in value):
        return list(fallback)
    return [
        round(clamp(float(value[0]), 0.0, 1.0), 4),
        round(clamp(float(value[1]), 0.0, 1.5), 4),
        round(clamp(float(value[2]), 0.0, 1.0), 4),
        round(clamp(float(value[3]), 0.0, 1.5), 4),
    ]


def normalize(raw, fallback):
    fallback = fallback if isinstance(fallback, dict) else {}
    src = raw if isinstance(raw, dict) else {}
    fb_ws = fallback.get("workspace") if isinstance(fallback.get("workspace"), dict) else {}
    fb_sp = fallback.get("scratchpad") if isinstance(fallback.get("scratchpad"), dict) else {}
    ws = src.get("workspace") if isinstance(src.get("workspace"), dict) else {}
    sp = src.get("scratchpad") if isinstance(src.get("scratchpad"), dict) else {}

    base_preset = src.get("basePreset") or fallback.get("basePreset") or "tahoe"
    if not isinstance(base_preset, str) or not base_preset.strip():
        base_preset = "tahoe"
    preset = src.get("preset") or fallback.get("preset") or base_preset
    if preset not in ("tahoe", "ios", "snappy", "custom"):
        preset = "tahoe"

    def speed(value, fb):
        fb = fb if is_number(fb) else 500
        value = value if is_number(value) else fb
        value = round(float(value) / 10.0) * 10
        return int(clamp(value, 120, 1200))

    def curve(value, fb):
        fb = fb if isinstance(fb, list) and len(fb) == 4 else [0.25, 1.0, 0.5, 1.0]
        return normalized_curve(value, fb)

    ws_speed = speed(ws.get("speedMs"), fb_ws.get("speedMs"))
    sp_speed = speed(sp.get("speedMs"), fb_sp.get("speedMs"))
    ws_style = ws.get("style") if ws.get("style") in WORKSPACE_STYLES else "slide"
    sp_style = sp.get("style") if sp.get("style") in SCRATCHPAD_STYLES else "bottom"
    sp_spring = sp.get("spring")
    if not isinstance(sp_spring, bool):
        sp_spring = bool(fb_sp.get("spring", True))
    ws_spring = ws.get("spring")
    if not isinstance(ws_spring, bool):
        ws_spring = bool(fb_ws.get("spring", False))
    ws_bounce = ws.get("springBounce")
    if not is_number(ws_bounce):
        ws_bounce = fb_ws.get("springBounce", 8)
    if not is_number(ws_bounce):
        ws_bounce = 8
    ws_bounce = int(round(clamp(float(ws_bounce), 0.0, 40.0)))
    wraparound = src.get("wraparound")
    if not isinstance(wraparound, bool):
        wraparound = bool(fallback.get("wraparound", False))

    ws_in = curve(ws.get("inCurve"), fb_ws.get("inCurve"))
    ws_out = curve(ws.get("outCurve"), ws_in)
    sp_in = curve(sp.get("inCurve"), fb_sp.get("inCurve"))
    sp_out = curve(sp.get("outCurve"), sp_in)

    return {
        "version": 1,
        "preset": preset,
        "basePreset": base_preset,
        "wraparound": wraparound,
        "workspace": {
            "speedMs": ws_speed,
            "style": ws_style,
            "spring": ws_spring,
            "springBounce": ws_bounce,
            "inCurve": ws_in,
            "outCurve": ws_out,
        },
        "scratchpad": {
            "speedMs": sp_speed,
            "style": sp_style,
            "spring": sp_spring,
            "inCurve": sp_in,
            "outCurve": sp_out,
        },
    }


def fmt(value: float) -> str:
    text = f"{float(value):.3f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def curve_line(name: str, points) -> str:
    return (
        f'hl.curve("{name}", {{ type = "bezier", points = '
        f"{{ {{ {fmt(points[0])}, {fmt(points[1])} }}, {{ {fmt(points[2])}, {fmt(points[3])} }} }} }})"
    )


def speed_units(speed_ms: int) -> str:
    return fmt(round(float(speed_ms) / 100.0, 2))


def scratchpad_styles(style: str):
    if style == "top":
        return "slidevert", "slide top"
    if style == "fade":
        return "fade", "fade"
    return "slidevert", "slide bottom"


def build_lua(state) -> str:
    ws = state["workspace"]
    sp = state["scratchpad"]
    ws_in_units = speed_units(ws["speedMs"])
    ws_out_units = speed_units(max(80, round(ws["speedMs"] * 0.8)))
    sp_in_units = speed_units(sp["speedMs"])
    sp_out_units = speed_units(max(80, round(sp["speedMs"] * 0.8)))
    sp_base_style, sp_slide_style = scratchpad_styles(sp["style"])

    lines = [
        "-- Managed by the Omarchy plugin ahsuunn.ios-motion. Do not edit by hand.",
        "-- Keep slide direction tied to workspace order; see context/workspace-direction.md.",
        "",
    ]

    # Hyprland flips the slide direction at the lowest/highest workspace pair
    # when workspace_wraparound is on. With only two workspaces every switch is
    # that pair, so 1 -> 2 would slide right. The panel exposes this switch;
    # it defaults to false for consistent order.
    lines.append(
        "hl.config({ animations = { workspace_wraparound = "
        f"{'true' if bool(state.get('wraparound', False)) else 'false'} }} }})"
    )
    lines.append("")

    lines.append(curve_line("iosmWkIn", ws["inCurve"]))
    lines.append(curve_line("iosmWkOut", ws["outCurve"]))
    lines.append(curve_line("iosmSpIn", sp["inCurve"]))
    lines.append(curve_line("iosmSpOut", sp["outCurve"]))

    ws_spring = bool(ws.get("spring", False))
    if ws_spring:
        # Native Hyprland spring curves. Duration is scale-normalised through
        # stiffness; bounce is the damping ratio complement (bounce 8 ->
        # damping ratio 0.92), matching the SwiftUI-style duration/bounce
        # mapping. The close curve uses 80% of the open duration, preserving
        # Undercover's faster exit.
        bounce = clamp(float(ws.get("springBounce", 8)), 0.0, 40.0) / 100.0
        for name, ms in (
            ("iosmWkSpring", ws["speedMs"]),
            ("iosmWkSpringOut", max(80, round(ws["speedMs"] * 0.8))),
        ):
            duration = max(0.05, ms / 1000.0)
            stiffness = (2.0 * math.pi / duration) ** 2
            damping = 4.0 * math.pi * (1.0 - bounce) / duration
            lines.append(
                f'hl.curve("{name}", {{ type = "spring", mass = 1, stiffness = {fmt(stiffness)}, '
                f'damping = {fmt(damping)} }})'
            )
    lines.append("")

    ws_in_timing = (
        f'spring = "iosmWkSpring"'
        if ws_spring
        else f'bezier = "iosmWkIn"'
    )
    ws_out_timing = (
        f'spring = "iosmWkSpringOut"'
        if ws_spring
        else f'bezier = "iosmWkOut"'
    )
    ws_out_units_use = ws_out_units
    lines.append(
        f'hl.animation({{ leaf = "workspaces", enabled = true, speed = {ws_in_units}, '
        f'{ws_in_timing}, style = "{ws["style"]}" }})'
    )
    lines.append(
        f'hl.animation({{ leaf = "workspacesIn", enabled = true, speed = {ws_in_units}, '
        f'{ws_in_timing}, style = "{ws["style"]}" }})'
    )
    lines.append(
        f'hl.animation({{ leaf = "workspacesOut", enabled = true, speed = {ws_out_units_use}, '
        f'{ws_out_timing}, style = "{ws["style"]}" }})'
    )
    lines.append("")

    lines.append(
        f'hl.animation({{ leaf = "specialWorkspace", enabled = true, speed = {sp_in_units}, '
        f'bezier = "iosmSpIn", style = "{sp_base_style}" }})'
    )
    lines.append(
        f'hl.animation({{ leaf = "specialWorkspaceIn", enabled = true, speed = {sp_in_units}, '
        f'bezier = "iosmSpIn", style = "{sp_slide_style}" }})'
    )
    lines.append(
        f'hl.animation({{ leaf = "specialWorkspaceOut", enabled = true, speed = {sp_out_units}, '
        f'bezier = "iosmSpOut", style = "{sp_slide_style}" }})'
    )
    lines.append("")
    return "\n".join(lines)


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def apply_lua(lua_text: str):
    """Apply the generated Lua live. Returns (applied, error)."""
    # hyprctl treats an argument beginning with "--" as a flag, so the
    # human-readable comment header stays in the file and out of eval.
    eval_text = "\n".join(
        line for line in lua_text.splitlines() if not line.lstrip().startswith("--")
    ).strip()
    try:
        result = subprocess.run(
            ["hyprctl", "eval", eval_text],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
    except FileNotFoundError:
        return False, "hyprctl not found"
    except Exception as exc:  # noqa: BLE001 - report to the panel, do not crash
        return False, str(exc)

    output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
    if result.returncode != 0 or "error:" in output.lower():
        return False, output.splitlines()[0][:200] if output else "hyprctl eval failed"
    return True, ""


def read_saved():
    try:
        with settings_path().open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def run(command: str) -> int:
    default_state = read_stdin_json()
    write_settings = False

    if command == "boot":
        saved = read_saved()
        candidate = saved if saved is not None else default_state
        # Fill anything missing from the UI's default state.
        if candidate is None:
            candidate = default_state or {}
        state = normalize(candidate, default_state or {})
        write_settings = saved is None or normalize(saved, default_state or {}) != state
    elif command == "save":
        if default_state is None:
            print(json.dumps({"ok": False, "applied": False, "state": {}, "error": "missing settings JSON"}))
            return 1
        previous = read_saved()
        base = previous if previous is not None else {}
        state = normalize(default_state, base)
        write_settings = True
    else:
        print(json.dumps({"ok": False, "applied": False, "state": {}, "error": "unknown command"}))
        return 2

    lua_text = build_lua(state)
    # Apply the live rule before writing the toggle file. Writing that file
    # stirs a config watcher on this desktop and makes the next hyprctl eval
    # wait about 80 ms, so the live change would otherwise land after the
    # persistence work. The files are written immediately afterwards.
    applied, error = apply_lua(lua_text)
    try:
        if write_settings:
            atomic_write(settings_path(), json.dumps(state, indent=2) + "\n")
        atomic_write(lua_path(), lua_text)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "applied": applied, "state": state, "error": str(exc)}))
        return 1

    print(json.dumps({"ok": True, "applied": applied, "state": state, "error": error}))
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("boot", "save"):
        print(json.dumps({"ok": False, "applied": False, "state": {}, "error": "usage: motion.py boot|save"}))
        return 2
    return run(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())
