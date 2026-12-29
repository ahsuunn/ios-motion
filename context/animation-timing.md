# Scratchpad animation timing: source check and justification

Date: 2026-12-29
Scope: `ahsuunn.ios-motion` v0.2.0, Tahoe default preset, scratchpad (`special:scratchpad`) opening.

## What was found

The animation felt slow at 0.50 s in / 0.40 s out. The live values were the Tahoe preset exactly as configured:

```text
specialWorkspace      speed 5    bezier iosmSpIn  style slidevert
specialWorkspaceIn    speed 5    bezier iosmSpIn  style slide bottom
specialWorkspaceOut   speed 4    bezier iosmSpOut style slide bottom
```

Hyprland speed is in deciseconds (100 ms each), so 5 = 500 ms and 4 = 400 ms.

## Verification against omarchy-undercover

`omarchy-undercover/configs/hypr/mac-mode.lua` lines 188-190:

```lua
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 5, bezier = "macFluid", style = "slidevert" })
hl.animation({ leaf = "specialWorkspaceIn", enabled = true, speed = 5, bezier = "macSpring", style = "slide bottom" })
hl.animation({ leaf = "specialWorkspaceOut", enabled = true, speed = 4, bezier = "macEase", style = "slide bottom" })
```

So the plugin's pre-change default matched Undercover's Lua source: same 5/4 speed, same `slide bottom` style, same curves (`macSpring` = `0.1, 0.9, 0.2, 1.0`, `macEase` = `0.25, 1.0, 0.5, 1.0`). Nothing in the plugin had slowed the animation relative to Undercover.

The reason it still felt slow is what Omarchy itself used before the plugin. `/usr/share/omarchy/default/hypr/qconsole.lua` lines 200-201 set global special workspace animations:

```lua
hl.animation({ leaf = "specialWorkspaceIn", enabled = true, speed = 3, bezier = "easeOutQuint", style = "slide top" })
hl.animation({ leaf = "specialWorkspaceOut", enabled = true, speed = 2, bezier = "easeOutQuint", style = "slide bottom" })
```

That was 300 ms in / 200 ms out. Switching to Undercover's 500 ms / 400 ms made the opening 67% longer and the closing twice as long as the animation the desktop had before.

Hyprland 0.57.2 (commit `11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947`) confirms which leaves drive the toggle:

- `src/animation/WorkspaceAnimationController.cpp` lines 25-31: the animation name is `specialWorkspaceIn` or `specialWorkspaceOut` depending on direction, and that config is applied to the workspace's alpha and render offset before the animation starts.
- `src/output/Monitor.cpp` lines 1435-1442: `setSpecialWorkspaceVisualState` uses the same In/Out leaves for the monitor fade, dim, and blur.
- `src/output/Monitor.cpp` lines 1461 and 1559: the out and in paths call `startAnimation` for the special workspace.

The `specialWorkspace` base leaf is only inherited fallback; the toggle itself reads `specialWorkspaceIn` / `specialWorkspaceOut`.

### Why the 500 ms curve feels even slower

`macSpring` is extremely front-loaded:

| Time | Travel reached |
| --- | --- |
| 10% (50 ms at 500 ms) | 58.5% |
| 20% (100 ms) | 79.4% |
| 30% (150 ms) | 88.8% |
| 50% (250 ms) | 96.6% |
| 70% (350 ms) | 99.2% |
| 100% (500 ms) | 100% |

Most of the motion happens in the first 100 ms, then the sheet spends roughly half the duration settling the last 3% (about 26 logical px on an 864 px high desktop). On top of that, the close is 400 ms, so a full toggle cycle is about 900 ms. A 60 fps screen recording of the live Tahoe toggle showed movement spread over about 27 frames (roughly 0.45 s of visible change), which matches `speed = 5` and rules out a stuck or double-length animation.

After the change to 0.32 s, a second 60 fps recording showed active motion on frames 40-58 (about 0.317 s), matching `speed = 3.2`.

## Deliberate changes relative to the sources

1. **Tahoe scratchpad speed lowered to 0.32 s in / 0.26 s out.**
   - Undercover: 0.50 s / 0.40 s. Omarchy's previous special workspace animation: 0.30 s / 0.20 s.
   - Justification: 0.50 s felt sluggish against the desktop's previous 0.30 s animation, and the last ~3% of the `macSpring` travel is a long invisible tail. At 0.32 s, `macSpring` reaches 96.6% travel at about 160 ms; the old `easeOutQuint` at 0.30 s reached 96.6% at about 150 ms. Closing at 0.26 s stays faster than the original 0.50 s close and close to the old 0.20 s out. Curve, direction, style, and the scratchpad 80% out ratio are unchanged. The workspace switch initially also copied Undercover's 500 ms / 400 ms timing, then was changed to matched In/Out durations to remove the gap between workspaces; see `context/workspace-gap.md`.
   - Exact Undercover timing remains one drag away: set **Scratchpad > Speed** to `0.50 s` (out becomes 0.40 s), or set `scratchpad.speedMs` to `500` in `~/.config/omarchy-ios-motion/settings.json` and restart the shell.
2. **Base `specialWorkspace` leaf uses the preset's in-curve instead of `macFluid`.**
   - Justification: no observable effect on the toggle in Hyprland 0.57.2 because the toggle and the monitor fade/dim/blur read `specialWorkspaceIn` / `specialWorkspaceOut` (source references above). Keeping one in-curve per preset keeps the Lua generator and the preview simple. Undercover's base leaf still exists as the fallback in its own config.
3. **Scratchpad close speed is 80% of its open speed; workspace In/Out are matched.**
   - Undercover uses 5 -> 4 for both workspace and special workspace (80%). The plugin applies that ratio to the scratchpad close only, because the scratchpad slides over a static background and can exit faster without exposing a seam. Workspace switch leaves use the same speed, curve and style in both directions so the old and new workspaces stay locked together; see `context/workspace-gap.md`. Changing the workspace speed changes both sides together.
4. **iOS and Snappy presets are additions, not Undercover values.**
   - iOS: workspace 0.42 s; scratchpad 0.48 s with a cubic bezier control point at y = 1.28, giving about 2.6% overshoot on open. Justification: the user asked for an iOS feel; UIKit sheets are springy, and a visible overshoot needs a control point above 1.
   - Snappy: workspace 0.24 s; scratchpad 0.26 s, no spring. Justification: an explicit fast option for when the Tahoe curve still feels too relaxed.
5. **The in-panel preview samples the bezier in JavaScript instead of using QML `Easing.Bezier`.**
   - Justification: QML's bezier easing clamps y control points to the 0..1 range, which hides the iOS overshoot. Sampling the same cubic-bezier math used by Hyprland keeps the preview faithful to the real animation.

## How this was checked

```bash
cat ~/.config/omarchy-ios-motion/settings.json
cat ~/.local/state/omarchy/toggles/hypr/ios-motion.lua
hyprctl animations | grep -A5 -E 'name: (specialWorkspaceIn|specialWorkspaceOut)$'
```

Source references live in the cloned upstream tree under `~/.hermes/cache/scratch/omarchy-undercover` and the Hyprland v0.57.2 source under `~/.hermes/cache/scratch/Hyprland` for this session; the file and line numbers above are from those checkouts.
