import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("motion", ROOT / "scripts" / "motion.py")
motion = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(motion)

TAHOE = {
    "version": 1,
    "preset": "tahoe",
    "basePreset": "tahoe",
    "workspace": {
        "speedMs": 500,
        "style": "slide",
        "inCurve": [0.25, 1.0, 0.5, 1.0],
        "outCurve": [0.25, 1.0, 0.5, 1.0],
    },
    "scratchpad": {
        "speedMs": 320,
        "style": "bottom",
        "spring": True,
        "inCurve": [0.10, 0.90, 0.20, 1.0],
        "outCurve": [0.25, 1.0, 0.5, 1.0],
    },
}


class MotionLuaTest(unittest.TestCase):
    def test_tahoe_lua_curves_and_timing(self):
        state = motion.normalize(TAHOE, TAHOE)
        lua = motion.build_lua(state)
        self.assertIn("hl.config({ animations = { workspace_wraparound = false } })", lua)
        self.assertIn('hl.curve("iosmWkIn", { type = "bezier", points = { { 0.25, 1 }, { 0.5, 1 } } })', lua)
        self.assertIn(
            'leaf = "workspacesIn", enabled = true, speed = 5, bezier = "iosmWkIn", style = "slide"',
            lua,
        )
        self.assertIn(
            'leaf = "workspacesOut", enabled = true, speed = 5, bezier = "iosmWkIn", style = "slide"',
            lua,
        )
        self.assertIn(
            'leaf = "specialWorkspaceIn", enabled = true, speed = 3.2, bezier = "iosmSpIn", style = "slide bottom"',
            lua,
        )
        self.assertIn(
            'leaf = "specialWorkspaceOut", enabled = true, speed = 2.56, bezier = "iosmSpOut", style = "slide bottom"',
            lua,
        )
        self.assertIn(
            'leaf = "specialWorkspace", enabled = true, speed = 3.2, bezier = "iosmSpIn", style = "slidevert"',
            lua,
        )

    def test_scratchpad_from_top(self):
        raw = {
            "workspace": TAHOE["workspace"],
            "scratchpad": dict(TAHOE["scratchpad"], style="top"),
        }
        lua = motion.build_lua(motion.normalize(raw, TAHOE))
        self.assertIn('leaf = "specialWorkspaceIn", enabled = true, speed = 3.2, bezier = "iosmSpIn", style = "slide top"', lua)
        self.assertIn('leaf = "specialWorkspace", enabled = true, speed = 3.2, bezier = "iosmSpIn", style = "slidevert"', lua)

    def test_scratchpad_fade(self):
        raw = {
            "workspace": TAHOE["workspace"],
            "scratchpad": dict(TAHOE["scratchpad"], style="fade"),
        }
        lua = motion.build_lua(motion.normalize(raw, TAHOE))
        self.assertIn('style = "fade"', lua)
        self.assertNotIn("slide bottom", lua)

    def test_workspace_style_passthrough(self):
        raw = {
            "workspace": dict(TAHOE["workspace"], style="slidefade"),
            "scratchpad": TAHOE["scratchpad"],
        }
        lua = motion.build_lua(motion.normalize(raw, TAHOE))
        self.assertIn('leaf = "workspaces", enabled = true, speed = 5, bezier = "iosmWkIn", style = "slidefade"', lua)

    def test_workspace_spring_uses_native_curve(self):
        raw = {
            "workspace": dict(TAHOE["workspace"], spring=True, springBounce=8, speedMs=500),
            "scratchpad": TAHOE["scratchpad"],
        }
        state = motion.normalize(raw, TAHOE)
        self.assertTrue(state["workspace"]["spring"])
        self.assertEqual(state["workspace"]["springBounce"], 8)
        lua = motion.build_lua(state)
        self.assertIn(
            'hl.curve("iosmWkSpring", { type = "spring", mass = 1, stiffness = 157.914, damping = 23.122 })',
            lua,
        )
        for leaf in ("workspaces", "workspacesIn", "workspacesOut"):
            self.assertIn(
                f'leaf = "{leaf}", enabled = true, speed = 5, spring = "iosmWkSpring", style = "slide"',
                lua,
            )
            self.assertNotIn(
                f'leaf = "{leaf}", enabled = true, speed = 5, bezier = "iosmWkIn"',
                lua,
            )
        self.assertNotIn("iosmWkSpringOut", lua)
        self.assertNotIn("iosmWkOut", lua)

    def test_workspace_spring_bounce_clamps_and_defaults_off(self):
        default_state = motion.normalize(TAHOE, TAHOE)
        self.assertFalse(default_state["workspace"]["spring"])
        self.assertEqual(default_state["workspace"]["springBounce"], 8)
        high = motion.normalize(
            {"workspace": dict(TAHOE["workspace"], springBounce=999), "scratchpad": TAHOE["scratchpad"]},
            TAHOE,
        )
        low = motion.normalize(
            {"workspace": dict(TAHOE["workspace"], springBounce=-5), "scratchpad": TAHOE["scratchpad"]},
            TAHOE,
        )
        self.assertEqual(high["workspace"]["springBounce"], 40)
        self.assertEqual(low["workspace"]["springBounce"], 0)

    def test_wraparound_toggle_defaults_off_and_passes_through(self):
        default_state = motion.normalize(TAHOE, TAHOE)
        self.assertFalse(default_state["wraparound"])
        lua = motion.build_lua(default_state)
        self.assertIn("hl.config({ animations = { workspace_wraparound = false } })", lua)
        wrapped = motion.normalize(dict(TAHOE, wraparound=True), TAHOE)
        self.assertTrue(wrapped["wraparound"])
        self.assertIn(
            "hl.config({ animations = { workspace_wraparound = true } })",
            motion.build_lua(wrapped),
        )

    def test_speed_is_clamped_and_rounded(self):
        raw = {
            "workspace": dict(TAHOE["workspace"], speedMs=5000),
            "scratchpad": dict(TAHOE["scratchpad"], speedMs=47),
        }
        state = motion.normalize(raw, TAHOE)
        self.assertEqual(state["workspace"]["speedMs"], 1200)
        self.assertEqual(state["scratchpad"]["speedMs"], 120)
        lua = motion.build_lua(state)
        self.assertIn("speed = 12,", lua)
        self.assertIn("speed = 1.2,", lua)

    def test_invalid_style_falls_back(self):
        raw = {
            "workspace": dict(TAHOE["workspace"], style="genie"),
            "scratchpad": dict(TAHOE["scratchpad"], style="spin"),
        }
        state = motion.normalize(raw, TAHOE)
        self.assertEqual(state["workspace"]["style"], "slide")
        self.assertEqual(state["scratchpad"]["style"], "bottom")

    def test_curve_allows_spring_overshoot(self):
        raw = {
            "workspace": TAHOE["workspace"],
            "scratchpad": dict(TAHOE["scratchpad"], inCurve=[0.20, 1.28, 0.35, 1.0]),
        }
        state = motion.normalize(raw, TAHOE)
        self.assertEqual(state["scratchpad"]["inCurve"], [0.2, 1.28, 0.35, 1.0])
        lua = motion.build_lua(state)
        self.assertIn("{ 0.2, 1.28 }, { 0.35, 1 }", lua)

    def test_custom_preset_and_base_are_preserved(self):
        raw = dict(TAHOE, preset="custom", basePreset="ios")
        state = motion.normalize(raw, TAHOE)
        self.assertEqual(state["preset"], "custom")
        self.assertEqual(state["basePreset"], "ios")


class MotionSecurityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = mock.patch.dict(
            os.environ,
            {
                "XDG_CONFIG_HOME": str(Path(self.tmp.name) / "config"),
                "XDG_STATE_HOME": str(Path(self.tmp.name) / "state"),
            },
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        motion.settings_path().parent.mkdir(parents=True, exist_ok=True)
        motion.lua_path().parent.mkdir(parents=True, exist_ok=True)

    def run_motion(self, command, payload=None):
        stdin = io.StringIO(json.dumps(payload) if payload is not None else "")
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", stdin), mock.patch.object(
            motion, "apply_lua", return_value=(True, "")
        ), contextlib.redirect_stdout(out):
            rc = motion.run(command)
        return rc, json.loads(out.getvalue())

    def test_settings_size_type_and_non_regular_checks(self):
        path = motion.settings_path()
        path.write_bytes(b'{"workspace":{},"scratchpad":{}}' + b" " * motion.MAX_SETTINGS_BYTES)
        self.assertEqual(motion.inspect_settings()[0], "foreign")
        self.assertIsNone(motion.read_saved())

        path.write_text("[]", encoding="utf-8")
        self.assertEqual(motion.inspect_settings()[0], "foreign")

        path.write_text(json.dumps(TAHOE), encoding="utf-8")
        self.assertEqual(motion.inspect_settings()[0], "owned")

        path.unlink()
        os.mkfifo(path)
        self.assertEqual(motion.inspect_settings()[0], "foreign")
        self.assertIsNone(motion.read_saved())
        path.unlink()

        huge = "{" + " " * motion.MAX_SETTINGS_BYTES + "}"
        with mock.patch.object(sys, "stdin", io.StringIO(huge)):
            self.assertIsNone(motion.read_stdin_json())

    def test_refuses_unmanaged_settings_and_toggle(self):
        motion.settings_path().write_text('{"theme": "user"}\n', encoding="utf-8")
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged settings file", result["error"])
        self.assertEqual(motion.settings_path().read_text(encoding="utf-8"), '{"theme": "user"}\n')
        motion.settings_path().unlink()

        motion.lua_path().write_text("-- user-maintained toggle\n", encoding="utf-8")
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged toggle file", result["error"])
        self.assertEqual(motion.lua_path().read_text(encoding="utf-8"), "-- user-maintained toggle\n")
        self.assertFalse(motion.settings_path().exists())

    def test_writes_marker_and_cleanup_preserves_user_files(self):
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 0)
        self.assertTrue(result["ok"])
        saved = json.loads(motion.settings_path().read_text(encoding="utf-8"))
        self.assertEqual(saved["managedBy"], motion.PLUGIN_ID)
        self.assertTrue(motion.lua_path().read_text(encoding="utf-8").startswith(motion.MANAGED_LUA_HEADER))

        user_file = motion.settings_path().parent / "notes.txt"
        user_file.write_text("keep me", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = motion.cleanup()
        result = json.loads(out.getvalue())
        self.assertEqual(rc, 0)
        self.assertFalse(motion.settings_path().exists())
        self.assertFalse(motion.lua_path().exists())
        self.assertEqual(user_file.read_text(encoding="utf-8"), "keep me")
        self.assertTrue(motion.settings_path().parent.exists())
        self.assertTrue(any("notes.txt" not in item for item in result["preserved"] + result["removed"]))

    def test_cleanup_preserves_foreign_toggle(self):
        motion.lua_path().write_text("-- user toggle\n", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = motion.cleanup()
        result = json.loads(out.getvalue())
        self.assertEqual(rc, 0)
        self.assertTrue(motion.lua_path().exists())
        self.assertIn(str(motion.lua_path()), result["preserved"])

    def test_install_script_refuses_unmanaged_directory(self):
        dest = Path(os.environ["XDG_CONFIG_HOME"]) / "omarchy" / "plugins" / "ahsuunn.ios-motion"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "notes.txt").write_text("keep me", encoding="utf-8")
        result = subprocess.run(
            [str(ROOT / "install.sh")], capture_output=True, text=True, env=os.environ
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not managed", result.stderr)
        self.assertEqual((dest / "notes.txt").read_text(encoding="utf-8"), "keep me")


if __name__ == "__main__":
    unittest.main()
