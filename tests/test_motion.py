import importlib.util
import unittest
from pathlib import Path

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
            'leaf = "workspacesOut", enabled = true, speed = 4, bezier = "iosmWkOut", style = "slide"',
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
        self.assertIn(
            'hl.curve("iosmWkSpringOut", { type = "spring", mass = 1, stiffness = 246.74, damping = 28.903 })',
            lua,
        )
        for leaf, units in (("workspaces", "5"), ("workspacesIn", "5")):
            self.assertIn(
                f'leaf = "{leaf}", enabled = true, speed = {units}, spring = "iosmWkSpring", style = "slide"',
                lua,
            )
        self.assertIn(
            'leaf = "workspacesOut", enabled = true, speed = 4, spring = "iosmWkSpringOut", style = "slide"',
            lua,
        )
        self.assertNotIn('leaf = "workspaces", enabled = true, speed = 5, bezier = "iosmWkIn"', lua)
        self.assertNotIn('leaf = "workspacesIn", enabled = true, speed = 5, bezier = "iosmWkIn"', lua)
        self.assertNotIn('leaf = "workspacesOut", enabled = true, speed = 4, bezier = "iosmWkOut"', lua)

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


if __name__ == "__main__":
    unittest.main()
