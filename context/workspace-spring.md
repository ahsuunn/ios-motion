# Workspace spring option

## What Undercover actually has

`omarchy-undercover/configs/hypr/mac-mode.lua` lines 166-190 define four named curves and use `macSpring` only on some leaves:

```lua
hl.curve("macFluid",  { type = "bezier", points = { { 0.16, 1.0 }, { 0.3, 1.0 } } })
hl.curve("macEase",   { type = "bezier", points = { { 0.25, 1.0 }, { 0.5, 1.0 } } })
hl.curve("macSpring", { type = "bezier", points = { { 0.1, 0.9 }, { 0.2, 1.0 } } })

hl.animation({ leaf = "workspaces", enabled = true, speed = 5, bezier = "macEase", style = "slide" })
hl.animation({ leaf = "workspacesIn", enabled = true, speed = 5, bezier = "macEase", style = "slide" })
hl.animation({ leaf = "workspacesOut", enabled = true, speed = 4, bezier = "macEase", style = "slide" })
hl.animation({ leaf = "specialWorkspaceIn", enabled = true, speed = 5, bezier = "macSpring", style = "slide bottom" })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 5, bezier = "macSpring", style = "popin 82%" })
hl.animation({ leaf = "layersIn", enabled = true, speed = 4, bezier = "macSpring", style = "fade" })
```

So Undercover's workspace switch does **not** use `macSpring`; it uses `macEase` on all three workspace leaves. `macSpring` is used for the scratchpad in-leaf, window opening and layer opening. The plugin's Tahoe default therefore keeps the workspace on `macEase` and adds the spring effect as an explicit option rather than silently changing the Undercover default.

## Native Hyprland spring option

The Workspace switch card has **Spring switching**. It is off by default for every preset. When enabled it writes native Hyprland spring curves instead of the workspace bezier curves, and shows a **Bounce** slider below the switch.

```lua
hl.curve("iosmWkSpring", { type = "spring", mass = 1, stiffness = 157.914, damping = 23.122 })
hl.animation({ leaf = "workspaces", enabled = true, speed = 5, spring = "iosmWkSpring", style = "slide" })
hl.animation({ leaf = "workspacesIn", enabled = true, speed = 5, spring = "iosmWkSpring", style = "slide" })
hl.animation({ leaf = "workspacesOut", enabled = true, speed = 5, spring = "iosmWkSpring", style = "slide" })
```

- `type = "spring"` is Hyprland 0.56+ (the desktop runs 0.57.2); the Lua bindings accept `mass`, `stiffness` and `damping` (`src/config/lua/bindings/LuaBindingsConfigRules.cpp:342-394`).
- The Speed slider is the spring duration. Bounce is a 0-40% slider, shown only while Spring switching is on.
- Preset bounce values (lowered from the first draft): **Tahoe 8%**, **iOS 15%**, **Snappy 2%**.
- Mapping (mass 1), the SwiftUI-style duration/bounce relation used by Tricky Tiles:

```text
stiffness = (2 * pi / (speedMs / 1000))^2
damping   = 4 * pi * (1 - bounce / 100) / (speedMs / 1000)
damping ratio = 1 - bounce / 100
```

- Tahoe at 0.50 s and 8%: stiffness 157.914, damping 23.122, damping ratio 0.92, overshoot about 0.07%.
- iOS at 0.42 s and 15%: damping ratio 0.85, overshoot about 0.6%.
- Snappy at 0.24 s and 2%: damping ratio 0.98, almost no overshoot.
- All three workspace leaves use the same single spring curve and open speed. Hyprland animates In and Out separately, so any duration or curve difference between them exposes a gap between the old and new workspace mid-switch; see `context/workspace-gap.md`.
- Native spring duration comes from stiffness/damping, so Hyprland ignores `speed` for the actual settling time (verified with a soft test spring: speed 1 still ran about 1.1 s).
- Turning the switch off returns to the exact bezier rules.

The preview panel simulates the same closed-form spring (`Model.springProgressAt` / `Model.springSettleMs`) when the option is on, using the same duration/bounce mapping for both workspace directions.

## Verification

- `tests/test_motion.py` covers spring-on Lua output, the spring curve, all three workspace leaves sharing it, bounce clamping and the wraparound toggle.
- Live toggle through the panel wrote the curve above; `hyprctl animations` reported `spring:iosmWkSpring` for `workspaces`, `workspacesIn` and `workspacesOut`.
- Dragging the Bounce slider live changed `springBounce` (8 to 22) and the generated stiffness/damping; with spring off the Lua returns to `bezier = "iosmWkIn"`.
