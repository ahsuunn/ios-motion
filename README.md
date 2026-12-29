# Motion for Omarchy

An Omarchy shell plugin that tunes Hyprland's **workspace switch** and **scratchpad** (special workspace) animations from an iOS-style settings sheet. The default is the macOS Tahoe feel from [omarchy-undercover](https://github.com/MISTERNEGATIVE21/omarchy-undercover): a smooth horizontal workspace slide and a scratchpad sheet that springs up from the bottom edge.

<p align="center">
  <img src="preview.png" width="360" alt="Motion panel">
</p>

## Demo

<p align="center">
  <img src="assets/demo.gif" alt="Full-screen Hyprland capture of a workspace slide between two desktops, then the scratchpad opening from the bottom and closing out the top">
</p>

Full-screen 60 fps capture on a real Omarchy desktop, using new demo windows (fastfetch, Folio and Zed) instead of personal apps: a workspace switch between two workspaces, then the scratchpad **From bottom** opens from the bottom and closes out the top. The MP4 keeps the full 60 fps; the GIF above is a smaller inline copy. [Watch the MP4](assets/demo.mp4).

## Features

- **iOS-style panel** on the bar: grouped cards, segmented controls, green switches, a large title, and a live preview that uses the exact cubic bezier values written to Hyprland. Spring curves with a control point above 1 are sampled directly in the preview, so the overshoot you see is the overshoot Hyprland plays. The scratchpad preview draws a full-height special workspace over a still desktop and follows Hyprland's real direction: **From bottom** opens upward from the bottom and closes upward out the top, **From top** is the vertical mirror, and **Fade** crossfades; see [`context/scratchpad-preview.md`](context/scratchpad-preview.md).
- **Three presets**:
  - **Tahoe** (default): the macOS Undercover curves. Workspace slide `0.25, 1.0, 0.5, 1.0` at `0.50 s`; scratchpad `slide bottom` at `0.32 s` in / `0.26 s` out with `0.10, 0.90, 0.20, 1.0` on open and `0.25, 1.0, 0.5, 1.0` on close. This is Undercover's curves and style with the scratchpad speed shortened from its `0.50 s` because `0.50 s` was slower than the desktop's previous `0.30 s` special workspace animation; see [`context/animation-timing.md`](context/animation-timing.md). Set the Speed slider to `0.50 s` for the exact Undercover timing.
  - **iOS**: springy sheet. Workspace slide `0.22, 1.0, 0.36, 1.0` at `0.42 s`; scratchpad at `0.48 s` with a `2.6%` overshoot on open.
  - **Snappy**: short and direct. Workspace `0.24 s`; scratchpad `0.26 s`, no spring.
- **Per animation controls**: speed (`0.12 s` to `1.20 s`), style (workspace: Slide / Fade / Slide + Fade; scratchpad: From bottom / From top / Fade), and spring switches for both. The workspace switch has an optional **native Hyprland spring** (`type = "spring"`) with a **Bounce** slider (0-40%); presets carry Tahoe 8%, iOS 15%, Snappy 2%. Undercover's own workspace switch uses `macEase`, not a spring, so this is off by default to keep Tahoe faithful. The scratchpad spring stays on for Tahoe. Scratchpad closing speed is 80% of its opening speed; workspace In/Out use matched speed and curve so the slide stays seamless; see [`context/workspace-gap.md`](context/workspace-gap.md) and [`context/workspace-spring.md`](context/workspace-spring.md).
- **Wraparound toggle**: the panel exposes Hyprland's `workspace_wraparound`, off by default so workspace 2 enters from the right and the desktop slides left; see [`context/workspace-direction.md`](context/workspace-direction.md).
- **Applies immediately** through `hyprctl eval` and **persists** in Omarchy's Hyprland toggle directory, so it survives `hyprctl reload` and the next login.
- **Follows the theme**: dark and light iOS palettes are chosen from the current Omarchy theme background.
- **Keyboard shortcuts** for everything the mouse can do.

## Install

With the Omarchy plugin manager:

```bash
omarchy plugin add https://github.com/ahsuunn/ios-motion --enable --yes
omarchy bar put ahsuunn.ios-motion --section left --after rob.scratchpad
```

From a local checkout:

```bash
./install.sh
```

Requirements: Omarchy 4.5+ with the Lua Hyprland config (`hl.animation` / `hl.curve`), Quickshell shell plugins, `python3`, `bash`, `rsync`, `jq`, coreutils `timeout`, procps `pgrep`, and Hyprland 0.56+ for the optional native workspace spring. The installer and uninstaller run as the current user without sudo or pkexec.

## Usage

Left-click the speedometer glyph on the bar to open the panel. It can also be opened from a hotkey or terminal:

```bash
omarchy-shell ahsuunn.ios-motion toggle
```

Inside the panel:

| Key | Action |
| --- | --- |
| `R` | Reset to the Tahoe preset |
| `1` / `2` / `3` | Tahoe / iOS / Snappy |
| `W` / `S` | Preview workspace switch / scratchpad |
| `P` | Replay the preview |
| `T` | Cycle the style of the previewed animation |
| `B` | Toggle spring for the previewed animation |
| `[` / `]` | Speed -/+ 50 ms for the previewed animation |
| `Esc` | Close |

Changing a motion control switches the preset label to **Custom** and remembers which preset it was tuned from; **Reset** returns to Tahoe and turns Wraparound off. The sheet scrolls with the mouse wheel or a drag when the Spring, Bounce and Wraparound rows make it taller than the screen.

## How it works

- Settings and the ownership record live in `~/.config/omarchy-ios-motion/` (`settings.json` and `owner.json`).
- The plugin writes the Hyprland rules to `~/.local/state/omarchy/toggles/hypr/ios-motion.lua`. Omarchy's `require("default.hypr.toggles")` loads every `.lua` in that directory after the user's `looknfeel.lua`, so these rules win over Omarchy defaults and reload with the config. When omarchy-undercover is disguised, its own `undercover.lua` loads later alphabetically and takes over until you return to Omarchy.
- Each change is also sent to the running compositor with `hyprctl eval`, so no reload is needed and there is no flicker.
- `scripts/motion.py` validates the input, writes the owned files atomically with `0600` permissions, and reports whether the live apply succeeded. It runs as `python3 -S` and calls `hyprctl eval` before writing the toggle file, because writing that file makes the next eval wait about 80 ms on this desktop; see [`context/python-helper-performance.md`](context/python-helper-performance.md). If Hyprland is unreachable the setting is still saved and the footer says it applies on the next reload.
- Speed in Lua is Hyprland's tenths of a second (`500 ms` becomes `speed = 5`). Scratchpad `From bottom` writes `slide bottom` for the in/out leaves and `slidevert` for the base leaf, matching how Undercover drives the sheet; `From top` uses `slide top`.
- Styles for the workspace switch are `slide`, `fade`, and `slidefade`.
- With **Spring switching** on, the workspace leaves use native `type = "spring"` curves with `mass = 1` and stiffness/damping derived from the Speed slider and the Bounce slider (damping ratio = 1 - bounce/100). All three workspace leaves share one speed and curve so the incoming and outgoing desktops stay adjacent; see [`context/workspace-gap.md`](context/workspace-gap.md). The preview simulates the same closed-form spring; see [`context/workspace-spring.md`](context/workspace-spring.md).
- Hyprland's `workspace_wraparound` is written from the panel toggle, default `false`, so the higher-numbered workspace enters from the right and the screen slides left, including when only two workspaces exist; see [`context/workspace-direction.md`](context/workspace-direction.md).
- Managed files are checked before overwrite or removal: `settings.json` must carry `managedBy` and `ownerToken` matching an `owner.json` record, the toggle file must carry the managed header and the same owner token, and a helper that runs past 5 seconds is stopped by the panel. The uninstaller runs its cleanup helper with a 5 second deadline. The installer refuses unmanaged plugin directories and symlinks and does not delete unrelated files; see [`context/security-hardening.md`](context/security-hardening.md). Upgrading from 0.3.2 migrates recognized settings and toggle files to the ownership record; an interrupted migration recovers on the next boot using the existing token. If cleanup cannot remove an owned file, the ownership record is kept; the uninstaller disables the widget first, waits for in-flight helpers, runs cleanup before removing the plugin, and aborts when cleanup or any verification step fails.

## Files

| Path | Purpose |
| --- | --- |
| `manifest.json` | Omarchy plugin manifest (`ahsuunn.ios-motion`, bar widget) |
| `BarWidget.qml` | Bar glyph and panel loader |
| `Panel.qml` | iOS settings sheet, state, IPC, presets |
| `Model.js` | Preset curves, validation, bezier sampling for the preview |
| `components/IosSegmented.qml` | iOS segmented control |
| `components/IosSlider.qml` | iOS slider |
| `components/IosSwitch.qml` | iOS switch |
| `components/MotionPreview.qml` | Live workspace / scratchpad preview |
| `components/MiniDesktop.qml` | Abstract mini desktop inside the preview |
| `scripts/motion.py` | Validation, persistence, Lua generation, `hyprctl eval` |
| `i18n/en.json` | Panel strings |
| `tests/test_motion.py` | Unit tests for normalization and Lua output |
| `install.sh` / `uninstall.sh` | Local install and clean removal |
| `assets/demo.gif` / `assets/demo.mp4` | Full-screen capture of the workspace slide and scratchpad animation on the real desktop |

## Verify

```bash
omarchy plugin validate .
omarchy agent look plugin .
python3 -m unittest discover -s tests -v
hyprctl animations | grep -A5 -E 'name: (workspaces|specialWorkspaceIn)$'
```

## Uninstall

```bash
./uninstall.sh
```

That disables and removes the plugin, deletes the toggle file and the saved settings, and reloads Hyprland so the stock Omarchy animations return.

## Credits

- Preset curves and the Tahoe feel are adapted from [omarchy-undercover](https://github.com/MISTERNEGATIVE21/omarchy-undercover) by misternegative21 (GPL-3.0-or-later).
- Built with the Omarchy plugin guidance and Apple design tokens from the Apple design-system reference (SF-style type, `#007AFF` / `#0A84FF` accent, `#34C759` / `#30D158` switch, grouped inset cards).

## License

GPL-3.0-or-later. See `LICENSE`.
