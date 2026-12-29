import contextlib
import importlib.util
import io
import json
import os
import shutil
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
    TOKEN = "a" * 32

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
        motion.config_dir().mkdir(parents=True, exist_ok=True)
        motion.lua_path().parent.mkdir(parents=True, exist_ok=True)

    def write_owner(self, token=None):
        token = token or self.TOKEN
        motion.owner_path().write_text(
            json.dumps({"managedBy": motion.PLUGIN_ID, "token": token}),
            encoding="utf-8",
        )
        return token

    def owned_settings(self, token=None):
        token = token or self.TOKEN
        settings = dict(TAHOE)
        settings.update({"managedBy": motion.PLUGIN_ID, "ownerToken": token})
        return settings

    def run_motion(self, command, payload=None):
        stdin = io.StringIO(json.dumps(payload) if payload is not None else "")
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", stdin), mock.patch.object(
            motion, "apply_lua", return_value=(True, "")
        ), contextlib.redirect_stdout(out):
            rc = motion.run(command)
        return rc, json.loads(out.getvalue())

    def test_settings_size_type_owner_and_non_regular_checks(self):
        token = self.write_owner()
        path = motion.settings_path()
        path.write_text(json.dumps(self.owned_settings(token)), encoding="utf-8")
        self.assertEqual(motion.inspect_settings()[0], "owned")

        path.write_bytes(path.read_bytes() + b" " * motion.MAX_SETTINGS_BYTES)
        self.assertEqual(motion.inspect_settings()[0], "foreign")
        self.assertIsNone(motion.read_saved())

        path.write_text("[]", encoding="utf-8")
        self.assertEqual(motion.inspect_settings()[0], "foreign")

        # Marker or token alone is not enough.
        path.write_text(json.dumps(TAHOE), encoding="utf-8")
        self.assertEqual(motion.inspect_settings()[0], "foreign")
        path.write_text(json.dumps({"managedBy": motion.PLUGIN_ID, "ownerToken": "b" * 32, **TAHOE}), encoding="utf-8")
        self.assertEqual(motion.inspect_settings()[0], "foreign")

        # A symlink is foreign even when its target is a valid owned file.
        target = Path(self.tmp.name) / "valid-target.json"
        target.write_text(json.dumps(self.owned_settings(token)), encoding="utf-8")
        path.unlink()
        os.symlink(target, path)
        self.assertEqual(motion.inspect_settings()[0], "foreign")
        self.assertIsNone(motion.read_saved())
        path.unlink()
        self.assertTrue(target.exists())

        os.mkfifo(path)
        self.assertEqual(motion.inspect_settings()[0], "foreign")
        self.assertIsNone(motion.read_saved())
        path.unlink()

        huge = "{" + " " * motion.MAX_SETTINGS_BYTES + "}"
        with mock.patch.object(sys, "stdin", io.StringIO(huge)):
            self.assertIsNone(motion.read_stdin_json())

    def test_huge_integer_and_invalid_base_preset(self):
        self.assertFalse(motion.is_number(10**400))
        state = motion.normalize(
            {"workspace": dict(TAHOE["workspace"], speedMs=10**400), "scratchpad": TAHOE["scratchpad"]},
            TAHOE,
        )
        self.assertEqual(state["workspace"]["speedMs"], 500)
        for bad in ("__proto__", "constructor", "toString", "", 123):
            state = motion.normalize(
                {"preset": "custom", "basePreset": bad, "workspace": TAHOE["workspace"], "scratchpad": TAHOE["scratchpad"]},
                TAHOE,
            )
            self.assertEqual(state["basePreset"], "tahoe")

    def test_refuses_unmanaged_settings_and_toggle(self):
        self.write_owner()
        motion.settings_path().write_text('{"theme": "user"}\n', encoding="utf-8")
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged settings file", result["error"])
        self.assertEqual(motion.settings_path().read_text(encoding="utf-8"), '{"theme": "user"}\n')
        motion.settings_path().unlink()

        # A toggle that only copies the header, without the owner token, is foreign.
        motion.lua_path().write_text(motion.MANAGED_LUA_HEADER + "\n", encoding="utf-8")
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged toggle file", result["error"])
        self.assertEqual(motion.lua_path().read_text(encoding="utf-8"), motion.MANAGED_LUA_HEADER + "\n")
        self.assertFalse(motion.settings_path().exists())

    def test_unmanaged_or_corrupt_owner_record_is_refused(self):
        motion.owner_path().write_text("not json", encoding="utf-8")
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged ownership record", result["error"])
        self.assertFalse(motion.settings_path().exists())
        motion.owner_path().unlink()

        motion.owner_path().write_text(json.dumps({"managedBy": motion.PLUGIN_ID, "token": "short"}), encoding="utf-8")
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged ownership record", result["error"])

    def test_writes_owner_token_and_cleanup_preserves_user_files(self):
        rc, result = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 0)
        self.assertTrue(result["ok"])
        owner = json.loads(motion.owner_path().read_text(encoding="utf-8"))
        self.assertEqual(owner["managedBy"], motion.PLUGIN_ID)
        self.assertRegex(owner["token"], r"^[0-9a-f]{32}$")
        saved = json.loads(motion.settings_path().read_text(encoding="utf-8"))
        self.assertEqual(saved["managedBy"], motion.PLUGIN_ID)
        self.assertEqual(saved["ownerToken"], owner["token"])
        lua = motion.lua_path().read_text(encoding="utf-8")
        self.assertTrue(lua.startswith(motion.MANAGED_LUA_HEADER + "\n" + motion.lua_owner_line(owner["token"]) + "\n"))
        self.assertEqual(motion.inspect_lua(), "owned")

        user_file = motion.config_dir() / "notes.txt"
        user_file.write_text("keep me", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = motion.cleanup()
        result = json.loads(out.getvalue())
        self.assertEqual(rc, 0)
        self.assertFalse(motion.settings_path().exists())
        self.assertFalse(motion.lua_path().exists())
        self.assertFalse(motion.owner_path().exists())
        self.assertEqual(user_file.read_text(encoding="utf-8"), "keep me")
        self.assertTrue(motion.config_dir().exists())
        self.assertFalse(any("notes.txt" in item for item in result["removed"]))

    def test_cleanup_preserves_foreign_toggle(self):
        self.write_owner()
        motion.lua_path().write_text("-- user toggle\n", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = motion.cleanup()
        result = json.loads(out.getvalue())
        self.assertEqual(rc, 1)
        self.assertFalse(result["ok"])
        self.assertTrue(motion.lua_path().exists())
        self.assertTrue(motion.owner_path().exists())
        self.assertIn(str(motion.lua_path()), result["preserved"])

    def test_cleanup_keeps_owner_when_owned_file_removal_fails(self):
        rc, _ = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 0)
        parent = motion.lua_path().parent
        parent.chmod(0o500)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = motion.cleanup()
        finally:
            parent.chmod(0o700)
        result = json.loads(out.getvalue())
        self.assertEqual(rc, 1)
        self.assertFalse(result["ok"])
        self.assertTrue(motion.lua_path().exists())
        self.assertTrue(motion.owner_path().exists())
        self.assertIn(str(motion.owner_path()), result["preserved"])

    def legacy_files(self, settings=None):
        state = motion.normalize(settings or TAHOE, TAHOE)
        legacy_settings = dict(state)
        legacy_settings["managedBy"] = motion.PLUGIN_ID
        return legacy_settings, motion.build_lua(state, None)

    def test_migrates_legacy_0_3_2_files_on_upgrade(self):
        raw = dict(TAHOE)
        raw["wraparound"] = True
        raw["workspace"] = dict(TAHOE["workspace"], speedMs=640, style="fade", spring=True, springBounce=12)
        raw["scratchpad"] = dict(TAHOE["scratchpad"], speedMs=440, style="top", spring=False)
        legacy_settings, legacy_lua = self.legacy_files(raw)
        motion.settings_path().write_text(json.dumps(legacy_settings), encoding="utf-8")
        motion.lua_path().write_text(legacy_lua, encoding="utf-8")
        rc, result = self.run_motion("boot", TAHOE)
        self.assertEqual(rc, 0, result)
        self.assertTrue(result["ok"])
        owner = json.loads(motion.owner_path().read_text(encoding="utf-8"))
        saved = json.loads(motion.settings_path().read_text(encoding="utf-8"))
        self.assertEqual(saved["ownerToken"], owner["token"])
        self.assertEqual(saved["workspace"]["speedMs"], 640)
        self.assertEqual(saved["workspace"]["style"], "fade")
        self.assertTrue(saved["workspace"]["spring"])
        self.assertEqual(saved["workspace"]["springBounce"], 12)
        self.assertEqual(saved["scratchpad"]["speedMs"], 440)
        self.assertEqual(saved["scratchpad"]["style"], "top")
        self.assertFalse(saved["scratchpad"]["spring"])
        self.assertTrue(saved["wraparound"])
        self.assertTrue(motion.lua_path().read_text(encoding="utf-8").startswith(
            motion.MANAGED_LUA_HEADER + "\n" + motion.lua_owner_line(owner["token"]) + "\n"
        ))
        self.assertEqual(motion.inspect_lua(), "owned")

    def test_legacy_lua_mismatch_is_refused(self):
        legacy_settings, legacy_lua = self.legacy_files(TAHOE)
        motion.settings_path().write_text(json.dumps(legacy_settings), encoding="utf-8")
        edited = legacy_lua + "-- user edit\n"
        motion.lua_path().write_text(edited, encoding="utf-8")
        rc, result = self.run_motion("boot", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged toggle file", result["error"])
        self.assertEqual(motion.lua_path().read_text(encoding="utf-8"), edited)
        self.assertFalse(motion.owner_path().exists())

    def test_legacy_settings_without_marker_is_refused(self):
        motion.settings_path().write_text(json.dumps(TAHOE), encoding="utf-8")
        rc, result = self.run_motion("boot", TAHOE)
        self.assertEqual(rc, 1)
        self.assertIn("unmanaged settings file", result["error"])
        self.assertFalse(motion.owner_path().exists())

    def test_owner_present_recovers_partial_legacy_migration(self):
        token = self.write_owner()
        legacy_settings, legacy_lua = self.legacy_files(TAHOE)
        motion.settings_path().write_text(json.dumps(legacy_settings), encoding="utf-8")
        motion.lua_path().write_text(legacy_lua, encoding="utf-8")
        rc, result = self.run_motion("boot", TAHOE)
        self.assertEqual(rc, 0, result)
        saved = json.loads(motion.settings_path().read_text(encoding="utf-8"))
        self.assertEqual(saved["ownerToken"], token)
        self.assertTrue(motion.lua_path().read_text(encoding="utf-8").startswith(
            motion.MANAGED_LUA_HEADER + "\n" + motion.lua_owner_line(token) + "\n"
        ))
        self.assertEqual(json.loads(motion.owner_path().read_text(encoding="utf-8"))["token"], token)

    def test_owner_present_recovers_after_settings_write_only(self):
        token = self.write_owner()
        legacy_settings, _ = self.legacy_files(TAHOE)
        migration_state = motion.normalize(TAHOE, TAHOE)
        owned = dict(migration_state)
        owned["managedBy"] = motion.PLUGIN_ID
        owned["ownerToken"] = token
        motion.settings_path().write_text(json.dumps(owned), encoding="utf-8")
        motion.lua_path().write_text(motion.build_lua(migration_state, None), encoding="utf-8")
        rc, result = self.run_motion("boot", TAHOE)
        self.assertEqual(rc, 0, result)
        self.assertTrue(motion.lua_path().read_text(encoding="utf-8").startswith(
            motion.MANAGED_LUA_HEADER + "\n" + motion.lua_owner_line(token) + "\n"
        ))

    def make_uninstall_sandbox(self):
        rc, _ = self.run_motion("save", TAHOE)
        self.assertEqual(rc, 0)
        root = Path(self.tmp.name) / "plugin"
        (root / "scripts").mkdir(parents=True)
        shutil.copy2(ROOT / "uninstall.sh", root / "uninstall.sh")
        shutil.copy2(ROOT / "scripts" / "motion.py", root / "scripts" / "motion.py")
        fakebin = Path(self.tmp.name) / "bin"
        fakebin.mkdir(exist_ok=True)
        omarchy = fakebin / "omarchy"
        omarchy.write_text(
            "#!/usr/bin/env python3\n"
            "import os, shutil, sys\n"
            "args = sys.argv[1:]\n"
            "cfg = os.path.join(os.environ.get('XDG_CONFIG_HOME', ''), 'omarchy-ios-motion', 'settings.json')\n"
            "lua = os.path.join(os.environ.get('XDG_STATE_HOME', ''), 'omarchy', 'toggles', 'hypr', 'ios-motion.lua')\n"
            "owner = os.path.join(os.environ.get('XDG_CONFIG_HOME', ''), 'omarchy-ios-motion', 'owner.json')\n"
            "log = os.environ.get('FAKE_OMARCHY_LOG')\n"
            "if args[:2] == ['plugin', 'list']:\n"
            "    if os.environ.get('FAKE_OMARCHY_LIST_FAIL') == '1':\n"
            "        sys.stderr.write('shell unavailable\\n')\n"
            "        sys.exit(1)\n"
            "    if os.environ.get('FAKE_OMARCHY_LIST_EMPTY') == '1':\n"
            "        sys.exit(0)\n"
            "    if os.environ.get('FAKE_OMARCHY_LIST_MALFORMED') == '1':\n"
            "        print('{}')\n"
            "        sys.exit(0)\n"
            "    if os.environ.get('FAKE_OMARCHY_LIST_BAD_ENTRIES') == '1':\n"
            "        print('[\"x\"]')\n"
            "        sys.exit(0)\n"
            "    if os.environ.get('FAKE_OMARCHY_LIST_EMPTY_ARRAY') == '1':\n"
            "        print('[]')\n"
            "        sys.exit(0)\n"
            "    print('[{\"id\": \"ahsuunn.ios-motion\", \"enabled\": true}]')\n"
            "elif args[:2] == ['plugin', 'disable']:\n"
            "    if os.environ.get('FAKE_OMARCHY_DISABLE_FAIL') == '1':\n"
            "        sys.exit(1)\n"
            "    if log:\n"
            "        with open(log, 'a') as f:\n"
            "            f.write('disable settings=%s lua=%s owner=%s\\n' % (os.path.exists(cfg), os.path.exists(lua), os.path.exists(owner)))\n"
            "elif args[:2] == ['plugin', 'remove']:\n"
            "    if log:\n"
            "        with open(log, 'a') as f:\n"
            "            f.write('remove settings=%s lua=%s owner=%s\\n' % (os.path.exists(cfg), os.path.exists(lua), os.path.exists(owner)))\n"
            "    shutil.rmtree(os.environ.get('FAKE_PLUGIN_ROOT', ''), ignore_errors=True)\n",
            encoding="utf-8",
        )
        hyprctl = fakebin / "hyprctl"
        hyprctl.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        omarchy.chmod(0o755)
        hyprctl.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = str(fakebin) + os.pathsep + env.get("PATH", "")
        env["FAKE_PLUGIN_ROOT"] = str(root)
        return root, env

    def test_uninstall_cleans_before_removing_installed_checkout(self):
        root, env = self.make_uninstall_sandbox()
        log = Path(self.tmp.name) / "omarchy.log"
        env["FAKE_OMARCHY_LOG"] = str(log)
        result = subprocess.run(
            ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Removed ahsuunn.ios-motion", result.stdout)
        self.assertFalse(root.exists())
        self.assertFalse(motion.settings_path().exists())
        self.assertFalse(motion.owner_path().exists())
        self.assertFalse(motion.lua_path().exists())
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertIn("disable settings=True lua=True owner=True", lines)
        self.assertIn("remove settings=False lua=False owner=False", lines)
        self.assertLess(lines.index("disable settings=True lua=True owner=True"),
                        lines.index("remove settings=False lua=False owner=False"))

    def test_uninstall_aborts_before_removing_checkout_on_cleanup_failure(self):
        root, env = self.make_uninstall_sandbox()
        parent = motion.lua_path().parent
        parent.chmod(0o500)
        try:
            result = subprocess.run(
                ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=env
            )
        finally:
            parent.chmod(0o700)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(root.exists())
        self.assertTrue(motion.lua_path().exists())
        self.assertTrue(motion.owner_path().exists())
        self.assertIn("plugin was disabled but not removed", result.stderr)

    def test_uninstall_aborts_when_plugin_query_fails(self):
        root, env = self.make_uninstall_sandbox()
        env["FAKE_OMARCHY_LIST_FAIL"] = "1"
        result = subprocess.run(
            ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=env
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not query plugin state", result.stderr)
        self.assertTrue(root.exists())
        self.assertTrue(motion.settings_path().exists())
        self.assertTrue(motion.lua_path().exists())
        self.assertTrue(motion.owner_path().exists())

    def test_uninstall_aborts_on_empty_or_malformed_plugin_list(self):
        root, env = self.make_uninstall_sandbox()
        cases = [
            ("FAKE_OMARCHY_LIST_EMPTY", "Plugin list was empty"),
            ("FAKE_OMARCHY_LIST_MALFORMED", "not a valid array of plugin entries"),
            ("FAKE_OMARCHY_LIST_BAD_ENTRIES", "not a valid array of plugin entries"),
        ]
        for flag, message in cases:
            case_env = dict(env)
            case_env[flag] = "1"
            result = subprocess.run(
                ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=case_env
            )
            self.assertNotEqual(result.returncode, 0, flag)
            self.assertIn(message, result.stderr)
            self.assertTrue(root.exists())
            self.assertTrue(motion.settings_path().exists())
            self.assertTrue(motion.lua_path().exists())
            self.assertTrue(motion.owner_path().exists())

    def test_uninstall_accepts_valid_empty_plugin_array(self):
        root, env = self.make_uninstall_sandbox()
        env["FAKE_OMARCHY_LIST_EMPTY_ARRAY"] = "1"
        result = subprocess.run(
            ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(root.exists())
        self.assertFalse(motion.settings_path().exists())
        self.assertFalse(motion.lua_path().exists())
        self.assertFalse(motion.owner_path().exists())

    def test_uninstall_aborts_when_disable_fails(self):
        root, env = self.make_uninstall_sandbox()
        env["FAKE_OMARCHY_DISABLE_FAIL"] = "1"
        result = subprocess.run(
            ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=env
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not disable", result.stderr)
        self.assertTrue(root.exists())
        self.assertTrue(motion.settings_path().exists())
        self.assertTrue(motion.lua_path().exists())
        self.assertTrue(motion.owner_path().exists())

    def test_uninstall_aborts_when_helper_check_errors(self):
        root, env = self.make_uninstall_sandbox()
        fakebin = Path(env["PATH"].split(os.pathsep)[0])
        pgrep = fakebin / "pgrep"
        pgrep.write_text("#!/usr/bin/env bash\nexit 2\n", encoding="utf-8")
        pgrep.chmod(0o755)
        result = subprocess.run(
            ["bash", str(root / "uninstall.sh")], capture_output=True, text=True, env=env
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not check for running motion helpers", result.stderr)
        self.assertTrue(root.exists())
        self.assertTrue(motion.settings_path().exists())
        self.assertTrue(motion.lua_path().exists())
        self.assertTrue(motion.owner_path().exists())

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

    def test_install_script_refuses_symlink_in_managed_directory(self):
        dest = Path(os.environ["XDG_CONFIG_HOME"]) / "omarchy" / "plugins" / "ahsuunn.ios-motion"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "manifest.json").write_text(json.dumps({"id": "ahsuunn.ios-motion"}), encoding="utf-8")
        (dest / "outside").symlink_to(Path(self.tmp.name) / "outside")
        result = subprocess.run(
            [str(ROOT / "install.sh")], capture_output=True, text=True, env=os.environ
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("symlinks", result.stderr)
        self.assertTrue((dest / "outside").is_symlink())

    def test_uninstall_cleanup_has_deadline(self):
        script = (ROOT / "uninstall.sh").read_text(encoding="utf-8")
        self.assertIn("timeout 5s python3 -S", script)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_model_js_rejects_prototype_and_invalid_presets(self):
        script = """
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync(process.argv[1], 'utf8').replace(/^\\.pragma library\\n/, '');
const ctx = {}; vm.createContext(ctx); vm.runInContext(source, ctx);
for (const id of ['__proto__', 'constructor', 'toString', '', 123]) {
  if (ctx.validPreset(id) !== 'tahoe') process.exit(2);
  if (ctx.stateForPreset(id).workspace.speedMs !== 500) process.exit(3);
}
if (ctx.validPreset('ios') !== 'ios' || ctx.stateForPreset('ios').workspace.speedMs !== 420) process.exit(4);
"""
        result = subprocess.run(
            ["node", "-e", script, str(ROOT / "Model.js")], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
