# Workspace switch gap

## Symptom

Switching between two workspaces showed a vertical strip of wallpaper between the old and the new workspace in the middle of the slide, even with `general:gaps_workspaces = 0`.

## Cause

Hyprland's `WorkspaceAnimationController` animates the leaving and entering workspaces as two separate render-offset animations:

- the entering workspace uses the `workspacesIn` leaf and starts at `+XDISTANCE`;
- the leaving workspace uses the `workspacesOut` leaf and moves toward `-XDISTANCE`.

They are not a single strip transform. Their positions only stay adjacent when both leaves have the same speed and the same curve. The plugin was following Undercover's 5 -> 4 ratio (`workspacesIn` speed 5 = 500 ms, `workspacesOut` speed 4 = 400 ms) with `macEase` on both. By the middle of the slide Out had travelled further than In, so the remaining gap was:

```text
gap = (progress_out - progress_in) * screenWidth
```

At 200 ms that was roughly 10% of the screen, which is the wallpaper strip seen in the recording. The same thing happens if In and Out use different curves even with equal speeds. A fast Out is fine for the scratchpad because the normal workspace behind it does not slide; it is wrong for a workspace pair that must move as one surface.

## Fix

All three workspace leaves now share the same speed, curve and style:

```lua
hl.curve("iosmWkIn", { type = "bezier", points = { { 0.25, 1 }, { 0.5, 1 } } })
hl.animation({ leaf = "workspaces",    enabled = true, speed = 5, bezier = "iosmWkIn", style = "slide" })
hl.animation({ leaf = "workspacesIn",  enabled = true, speed = 5, bezier = "iosmWkIn", style = "slide" })
hl.animation({ leaf = "workspacesOut", enabled = true, speed = 5, bezier = "iosmWkIn", style = "slide" })
```

- The separate `iosmWkOut` curve and the 80% Out duration are gone for workspaces.
- In spring mode all three leaves use the single `iosmWkSpring` curve and the same speed; the old `iosmWkSpringOut` curve is gone.
- The preview uses the same speed and curve for the workspace out phase as for the in phase.
- The scratchpad keeps its 80% close duration because it slides over a static background; only the workspace pair needed locking together.

## Verification

- Unit tests assert that `workspaces`, `workspacesIn` and `workspacesOut` have the same speed and curve in both bezier and spring modes, and that `iosmWkOut` / `iosmWkSpringOut` are no longer emitted.
- A 60 fps recording of a 1 -> 2 switch after the change shows the old and new workspaces meeting at a single moving seam with no wallpaper strip.
