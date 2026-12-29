# Python helper performance

## What actually runs where

- **Model and UI:** `Model.js` runs in the Omarchy shell (QML JavaScript). Presets, normalization, speed and style options, and the live preview bezier sampling are all JS inside the panel.
- **Persistence and apply:** `scripts/motion.py` is a short-lived helper started by Quickshell `Process` when the panel boots or a setting changes. It validates the JSON, builds the Hyprland Lua, calls `hyprctl eval`, and writes `settings.json` plus the Omarchy toggle file.
- **Animation playback:** Hyprland's C++ compositor runs the curves. Python is not involved while a workspace switch or scratchpad toggle is animating.

So the "motion model" is not on Python; only the save/apply bridge is.

## Measured cost on this machine

Measurements on Omarchy 4.6.3, Hyprland 0.57.2, Python 3.14.9, 1920x1080 at 1.25 scale:

| Step | Time |
| --- | --- |
| `python3 -c pass` startup | ~50-70 ms (~30 ms with `-S`) |
| motion.py imports + normalize + Lua build | ~15-25 ms total |
| atomic write of settings and toggle file | ~2-12 ms (two fsyncs) |
| `hyprctl eval` directly | ~7-8 ms |
| `hyprctl eval` immediately after writing the toggle file | ~80-100 ms |
| full `motion.py save` before the change | ~225 ms average (194-247 ms, 5 runs) |
| full `motion.py save` after the change | ~100 ms average (60-155 ms, 6 runs) |

The odd row is the toggle file write: on this desktop writing the file stirs a config watcher, and the next `hyprctl eval` waits while Hyprland processes that activity. Because `run()` used to write both files before calling `hyprctl eval`, every save paid that wait before the live rule landed.

## Change made

1. `run()` now calls `apply_lua()` first, then writes `settings.json` and the toggle file. The files still end up identical; the live animation change now lands early instead of after persistence. If a write fails, the result reports `ok: false` with `applied` set to what actually happened.
2. Quickshell starts the helper as `python3 -S` to skip the `site` module; the script only imports the standard library.

Effect: the user-visible latency from moving a control to Hyprland using the new rule drops from roughly 225 ms to roughly 100 ms, with most of that being interpreter startup. The QML side never blocks; `Process` is asynchronous, slider drags debounce at 110 ms, and a running process queues one latest payload instead of starting overlapping ones.

## Alternatives considered

| Option | Startup | Verdict |
| --- | --- | --- |
| Keep Python stdlib, `-S`, apply-before-write | ~30 ms startup, ~100 ms full save | **Chosen.** Zero extra dependencies, robust JSON validation and atomic `0600` writes, easy unit tests. |
| POSIX `sh` + `jq` | ~4 ms jq + shell | Saves about 30-50 ms of interpreter time, but JSON validation, clamping, Lua generation and atomic writes all move into jq/shell. More fragile and harder to test for a latency saving below 0.05 s. Not worth it unless Python must be removed. |
| Long-lived Python helper reading JSON lines from stdin | avoids ~30 ms per change | Removes startup only, adds process lifecycle, restart and framing logic to the panel. The remaining `hyprctl eval` call still dominates. Not worth it. |
| Compiled Go/Rust helper | ~1-3 ms | Fastest, but needs per-architecture builds, release artifacts and a build step for a personal plugin. Overkill. |
| Generate Lua in QML JS and drop Python entirely | avoids interpreter | Quickshell has no native file write, so a shell helper is still needed to persist files and call `hyprctl`; validation and generation would be duplicated in JS. Not simpler. |
| Lua inside Hyprland only | none | Hyprland cannot write the user settings file for the panel; persistence still needs an external helper. Not possible alone. |

## Verdict

Keep Python. It is not the animation runtime and it is not the bottleneck; it is a background save helper around 100 ms end to end after the reorder, and most of that is interpreter startup. Migrating to another language would buy tens of milliseconds at the cost of validation/testing robustness or a build pipeline. The only sensible non-Python path would be `sh` + `jq`, and it is not worth the fragility for this use.

If tuning ever feels laggy while dragging, the next lever would be a long-lived helper process or reducing debounce, not replacing the language.

## Verify

```bash
python3 -m unittest discover -s tests
time (python3 -S scripts/motion.py save < ~/.config/omarchy-ios-motion/settings.json >/dev/null)
```

The unit tests cover the Lua output, styles, clamping and overshoot; the timing command only measures the background helper, not the compositor animation.
