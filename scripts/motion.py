#!/usr/bin/env python3
"""Persist and apply the iOS Motion workspace/scratchpad animation settings.

Reads a settings object from stdin (`boot` uses it only when no saved file
exists), validates it, writes the state file and the Omarchy Hyprland toggle
file, then applies the same Lua through `hyprctl eval` for an instant change.

Usage:
  motion.py boot < defaults.json
  motion.py save < settings.json
  motion.py cleanup

Prints one JSON object on stdout:
  {"ok": true, "applied": true, "state": {...}, "error": ""}
Any failure keeps the existing files untouched where possible and reports
`ok: false`.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

WORKSPACE_STYLES = {"slide", "fade", "slidefade"}
SCRATCHPAD_STYLES = {"bottom", "top", "fade"}
LUA_FILE_NAME = "ios-motion.lua"
OWNER_FILE_NAME = "owner.json"
PLUGIN_ID = "ahsuunn.ios-motion"
MAX_SETTINGS_BYTES = 64 * 1024
MAX_LUA_BYTES = 64 * 1024
OWNER_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")
MANAGED_LUA_HEADER = (
    "-- Managed by the Omarchy plugin ahsuunn.ios-motion. Do not edit by hand."
)


def lua_owner_line(token: str) -> str:
    return f"-- Owner token: {token}"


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


def owner_path() -> Path:
    return config_dir() / OWNER_FILE_NAME


def is_number(value) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def read_stdin_json():
    raw = sys.stdin.read(MAX_SETTINGS_BYTES + 1)
    if len(raw) > MAX_SETTINGS_BYTES or not raw.strip():
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def read_bounded(path: Path, max_bytes: int) -> bytes:
    """Read a small regular file without following symlinks or blocking on FIFOs."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a regular file")
        if info.st_size > max_bytes:
            raise ValueError("file too large")
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            raw = handle.read(max_bytes + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw) > max_bytes:
        raise ValueError("file too large")
    return raw


def inspect_owner():
    """Return ('missing' | 'owned' | 'foreign', token_or_none)."""
    path = owner_path()
    try:
        raw = read_bounded(path, 4096)
    except FileNotFoundError:
        return "missing", None
    except Exception:
        return "foreign", None
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return "foreign", None
    if not isinstance(data, dict) or data.get("managedBy") != PLUGIN_ID:
        return "foreign", None
    token = data.get("token")
    if not isinstance(token, str) or not OWNER_TOKEN_RE.fullmatch(token):
        return "foreign", None
    return "owned", token


def is_managed_settings(data, token: str) -> bool:
    return (
        isinstance(data, dict)
        and data.get("managedBy") == PLUGIN_ID
        and data.get("ownerToken") == token
        and isinstance(data.get("workspace"), dict)
        and isinstance(data.get("scratchpad"), dict)
    )


def path_exists_lstat(path: Path) -> bool:
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return True


def inspect_settings():
    """Return ('missing' | 'owned' | 'foreign', parsed_dict_or_None)."""
    path = settings_path()
    owner_status, token = inspect_owner()
    if owner_status != "owned":
        return ("foreign" if path_exists_lstat(path) else "missing"), None
    try:
        raw = read_bounded(path, MAX_SETTINGS_BYTES)
    except FileNotFoundError:
        return "missing", None
    except Exception:
        return "foreign", None
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return "foreign", None
    if not is_managed_settings(data, token):
        return "foreign", None
    return "owned", data


def inspect_lua():
    """Return 'missing', 'owned' or 'foreign' for the generated toggle file."""
    path = lua_path()
    owner_status, token = inspect_owner()
    if owner_status != "owned":
        return "foreign" if path_exists_lstat(path) else "missing"
    try:
        raw = read_bounded(path, MAX_LUA_BYTES)
    except FileNotFoundError:
        return "missing"
    except Exception:
        return "foreign"
    expected = f"{MANAGED_LUA_HEADER}\n{lua_owner_line(token)}\n".encode("utf-8")
    return "owned" if raw.startswith(expected) else "foreign"


def inspect_legacy_settings():
    """Recognize a 0.3.2 settings file so a normal upgrade can be migrated."""
    path = settings_path()
    if not path_exists_lstat(path):
        return "missing", None
    try:
        raw = read_bounded(path, MAX_SETTINGS_BYTES)
    except Exception:
        return "foreign", None
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return "foreign", None
    if not isinstance(data, dict) or data.get("version") != 1:
        return "foreign", None
    if data.get("managedBy") != PLUGIN_ID or "ownerToken" in data:
        return "foreign", None
    if not isinstance(data.get("workspace"), dict) or not isinstance(data.get("scratchpad"), dict):
        return "foreign", None
    return "owned", data


def legacy_lua_matches(state) -> bool:
    """The 0.3.2 toggle must match what that version generated for this state."""
    path = lua_path()
    if not path_exists_lstat(path):
        return True
    try:
        raw = read_bounded(path, MAX_LUA_BYTES)
    except Exception:
        return False
    return raw == build_lua(state, None).encode("utf-8")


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
    if not isinstance(preset, str) or preset not in ("tahoe", "ios", "snappy", "custom"):
        preset = "tahoe"
    if base_preset not in ("tahoe", "ios", "snappy"):
        base_preset = preset if preset in ("tahoe", "ios", "snappy") else "tahoe"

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


def build_lua(state, owner_token=None) -> str:
    ws = state["workspace"]
    sp = state["scratchpad"]
    ws_in_units = speed_units(ws["speedMs"])
    sp_in_units = speed_units(sp["speedMs"])
    sp_out_units = speed_units(max(80, round(sp["speedMs"] * 0.8)))
    sp_base_style, sp_slide_style = scratchpad_styles(sp["style"])

    lines = [MANAGED_LUA_HEADER]
    if owner_token:
        lines.append(lua_owner_line(owner_token))
    lines += [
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
    lines.append(curve_line("iosmSpIn", sp["inCurve"]))
    lines.append(curve_line("iosmSpOut", sp["outCurve"]))

    ws_spring = bool(ws.get("spring", False))
    if ws_spring:
        # Native Hyprland spring curves. Duration is scale-normalised through
        # stiffness; bounce is the damping ratio complement (bounce 8 ->
        # damping ratio 0.92), matching the SwiftUI-style duration/bounce
        # mapping.
        bounce = clamp(float(ws.get("springBounce", 8)), 0.0, 40.0) / 100.0
        duration = max(0.05, ws["speedMs"] / 1000.0)
        stiffness = (2.0 * math.pi / duration) ** 2
        damping = 4.0 * math.pi * (1.0 - bounce) / duration
        lines.append(
            f'hl.curve("iosmWkSpring", {{ type = "spring", mass = 1, stiffness = {fmt(stiffness)}, '
            f'damping = {fmt(damping)} }})'
        )
    lines.append("")

    # All three workspace leaves share one speed, curve and style. Hyprland
    # animates the leaving and entering workspaces on separate render offsets;
    # if Out finishes sooner than In (or uses another curve), their edges drift
    # apart and expose a vertical strip of wallpaper mid-switch. Keeping the
    # pair in lockstep makes the slide seamless.
    ws_timing = (
        f'spring = "iosmWkSpring"'
        if ws_spring
        else f'bezier = "iosmWkIn"'
    )
    for leaf in ("workspaces", "workspacesIn", "workspacesOut"):
        lines.append(
            f'hl.animation({{ leaf = "{leaf}", enabled = true, speed = {ws_in_units}, '
            f'{ws_timing}, style = "{ws["style"]}" }})'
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
    status, data = inspect_settings()
    return data if status == "owned" else None


def cleanup() -> int:
    """Remove only files this plugin owns; leave user files in place."""
    removed = []
    preserved = []
    failures = []
    lua_status = inspect_lua()
    if lua_status == "owned":
        try:
            lua_path().unlink()
            removed.append(str(lua_path()))
        except OSError:
            preserved.append(str(lua_path()))
            failures.append("toggle removal failed")
    elif lua_status == "foreign":
        preserved.append(str(lua_path()))
        failures.append("unmanaged toggle preserved")

    settings_status, _ = inspect_settings()
    if settings_status == "owned":
        try:
            settings_path().unlink()
            removed.append(str(settings_path()))
        except OSError:
            preserved.append(str(settings_path()))
            failures.append("settings removal failed")
    elif settings_status == "foreign":
        preserved.append(str(settings_path()))

    owner_status, _ = inspect_owner()
    if owner_status == "owned":
        if failures:
            # Keep the record so a later cleanup can verify the file that
            # could not be removed.
            preserved.append(str(owner_path()))
        else:
            try:
                owner_path().unlink()
                removed.append(str(owner_path()))
            except OSError:
                preserved.append(str(owner_path()))
                failures.append("ownership record removal failed")
    elif owner_status == "foreign":
        preserved.append(str(owner_path()))
        failures.append("unmanaged ownership record preserved")

    try:
        config_dir().rmdir()
    except OSError:
        pass
    ok = not failures
    print(json.dumps({
        "ok": ok,
        "removed": removed,
        "preserved": preserved,
        "error": "" if ok else "; ".join(failures),
    }))
    return 0 if ok else 1


def run(command: str) -> int:
    default_state = read_stdin_json()
    write_settings = False
    owner_status, token = inspect_owner()
    if owner_status == "foreign":
        print(json.dumps({
            "ok": False, "applied": False, "state": {},
            "error": "refusing to replace unmanaged ownership record",
        }))
        return 1

    legacy_settings = None
    legacy_recovered = False
    if owner_status == "missing":
        settings_exists = path_exists_lstat(settings_path())
        lua_exists = path_exists_lstat(lua_path())
        if settings_exists:
            legacy_status, legacy_data = inspect_legacy_settings()
            if legacy_status != "owned":
                print(json.dumps({
                    "ok": False, "applied": False, "state": {},
                    "error": "refusing to replace unmanaged settings file",
                }))
                return 1
            legacy_settings = legacy_data
        if settings_exists or lua_exists:
            # Migrate a recognized 0.3.2 install instead of leaving the old
            # toggle active. The Lua body is checked against the generated
            # output for the loaded state below.
            owner_status = "legacy"
    elif owner_status == "owned":
        # A previous migration or save may have been interrupted after the
        # ownership record was written. Allow the remaining recognized legacy
        # file to be completed instead of getting stuck as foreign.
        probe_status, _ = inspect_settings()
        if probe_status == "foreign":
            legacy_status, legacy_data = inspect_legacy_settings()
            if legacy_status == "owned":
                legacy_settings = legacy_data
                legacy_recovered = True

    if command == "boot":
        if owner_status == "owned":
            if legacy_recovered:
                settings_status, saved = "owned", legacy_settings
            else:
                settings_status, saved = inspect_settings()
        elif owner_status == "legacy":
            settings_status, saved = ("owned" if legacy_settings is not None else "missing"), legacy_settings
        else:
            settings_status, saved = "missing", None
        if settings_status == "foreign":
            print(json.dumps({
                "ok": False, "applied": False, "state": {},
                "error": "refusing to replace unmanaged settings file",
            }))
            return 1
        candidate = saved if saved is not None else default_state
        # Fill anything missing from the UI's default state.
        if candidate is None:
            candidate = default_state or {}
        state = normalize(candidate, default_state or {})
        if owner_status == "legacy" or legacy_recovered:
            write_settings = True
        else:
            write_settings = saved is None or normalize(saved, default_state or {}) != state
    elif command == "save":
        if default_state is None:
            print(json.dumps({"ok": False, "applied": False, "state": {}, "error": "missing settings JSON"}))
            return 1
        if owner_status == "owned":
            if legacy_recovered:
                previous = legacy_settings
            else:
                settings_status, previous = inspect_settings()
                if settings_status == "foreign":
                    print(json.dumps({
                        "ok": False, "applied": False, "state": {},
                        "error": "refusing to replace unmanaged settings file",
                    }))
                    return 1
        elif owner_status == "legacy":
            previous = legacy_settings
        else:
            previous = None
        base = previous if previous is not None else {}
        state = normalize(default_state, base)
        write_settings = True
    else:
        print(json.dumps({"ok": False, "applied": False, "state": {}, "error": "unknown command"}))
        return 2

    if owner_status == "legacy":
        if not legacy_lua_matches(state):
            print(json.dumps({
                "ok": False, "applied": False, "state": {},
                "error": "refusing to replace unmanaged toggle file",
            }))
            return 1
    elif owner_status == "owned":
        lua_status = inspect_lua()
        if lua_status == "foreign" and not legacy_lua_matches(state):
            print(json.dumps({
                "ok": False, "applied": False, "state": {},
                "error": "refusing to replace unmanaged toggle file",
            }))
            return 1

    if token is None:
        token = secrets.token_hex(16)
    lua_text = build_lua(state, token)
    # Apply the live rule before writing the toggle file. Writing that file
    # stirs a config watcher on this desktop and makes the next hyprctl eval
    # wait about 80 ms, so the live change would otherwise land after the
    # persistence work. The files are written immediately afterwards.
    applied, error = apply_lua(lua_text)
    try:
        if owner_status != "owned":
            atomic_write(
                owner_path(),
                json.dumps({"managedBy": PLUGIN_ID, "token": token}, indent=2) + "\n",
            )
        if write_settings:
            settings_payload = dict(state)
            settings_payload["managedBy"] = PLUGIN_ID
            settings_payload["ownerToken"] = token
            atomic_write(settings_path(), json.dumps(settings_payload, indent=2) + "\n")
        atomic_write(lua_path(), lua_text)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "applied": applied, "state": state, "error": str(exc)}))
        return 1

    print(json.dumps({"ok": True, "applied": applied, "state": state, "error": error}))
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("boot", "save", "cleanup"):
        print(json.dumps({"ok": False, "applied": False, "state": {}, "error": "usage: motion.py boot|save|cleanup"}))
        return 2
    if sys.argv[1] == "cleanup":
        return cleanup()
    return run(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())
