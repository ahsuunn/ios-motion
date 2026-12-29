# Scratchpad preview direction

## What was wrong

The preview drew the scratchpad as a bottom-anchored iOS sheet: opening grew the sheet from the bottom edge, and closing shrank it back toward the bottom. That made "From bottom" play up and then down.

In practice Hyprland's `specialWorkspaceOut` keeps the same `slide bottom` style and moves the old workspace toward `-Y`, so closing continues upward and leaves out the top. The preview was reversing the exit.

## Hyprland source

`Hyprland/src/animation/WorkspaceAnimationController.cpp` parses the style argument inside `Animation::Workspace::startAnimation`:

```cpp
const auto ANIMSTYLE = style.value_or(ws->m_alpha->getStyle());
bool vert = ANIMSTYLE.starts_with("slidevert") || ANIMSTYLE.starts_with("slidefadevert");

CVarList args(ANIMSTYLE, 0, 's');
if (args.size() > 1) {
    const auto ARG2 = args[1];
    if (ARG2 == "top") {
        left = false;
        vert = true;
    } else if (ARG2 == "bottom") {
        left = true;
        vert = true;
    } ...
}
```

In the vertical slide branch:

```cpp
const auto YDISTANCE = (PMONITOR->m_size.y + *PWORKSPACEGAP) * (movePerc / 100.F);
ws->m_alpha->setValueAndWarp(1.F);

if (IN) {
    ws->m_renderOffset->setValueAndWarp(Vector2D(0.0, left ? YDISTANCE : -YDISTANCE));
    *ws->m_renderOffset = Vector2D(0, 0);
} else
    *ws->m_renderOffset = Vector2D(0.0, left ? -YDISTANCE : YDISTANCE);
```

`slide bottom` sets `left = true` and `vert = true`:

- In: render offset starts at `+YDISTANCE` (below the screen) and animates to `0`, so the sheet enters from the bottom moving up.
- Out: render offset animates from `0` to `-YDISTANCE`, so the leaving workspace keeps moving up and exits out the top.

`slide top` sets `left = false`: in starts at `-YDISTANCE` and moves down to `0`, out goes to `+YDISTANCE` (exits out the bottom). `fade` only animates alpha.

The plugin writes `specialWorkspaceIn` and `specialWorkspaceOut` with the selected style; the base `specialWorkspace` leaf is fallback. So both leaves use `slide bottom` or `slide top`, and the exit always continues in the same direction as the entrance.

## New preview

`components/MotionPreview.qml` now draws the scratchpad as Hyprland sees it: a full-height special workspace surface over a still normal desktop.

- `bottom`: `y = (animIsIn ? 1 : -1) * height * (1 - progress)` — enters from below, exits above.
- `top`: `y = (animIsIn ? -1 : 1) * height * (1 - progress)` — enters from above, exits below.
- `fade`: no offset, alpha follows `progress`.

`progress` stays unclamped for the slide offset so a bezier with control point above 1 (the iOS preset) or a native spring still shows its overshoot in the preview. The background desktop uses `MiniDesktop` variant 0; the moving scratchpad uses variant 1 with its own indigo gradient, so the direction is visible while animating.

## Verification

A 60 fps recording of the panel preview with **Scratchpad → From bottom** selected showed:

- Opening frames: the scratchpad-coloured lower third appears first while the top third is still the normal desktop; the boundary moves upward.
- Closing frames: the bottom third returns to the desktop first while the top stays scratchpad-coloured; the surface is leaving through the top.

Static stills from the recording also confirmed the final scratchpad state fills the canvas and the closed state shows the normal desktop, with no sheet-like card remaining.
