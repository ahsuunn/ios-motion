# Security hardening from marketplace review

The marketplace security review on issue #20076 reported three Medium items against commit `ed9451b`. This records what changed and why.

## 1. Bounded settings reads and helper deadline

- `scripts/motion.py` reads `settings.json` and `ios-motion.lua` through `read_bounded`: only regular files, at most 64 KiB, no symlink or FIFO reads. Stdin JSON is also capped at 64 KiB and must be a JSON object.
- Settings files must be a JSON object that matches the plugin schema, or carry `"managedBy": "ahsuunn.ios-motion"`. Files written from 0.3.2 onward include the marker; earlier plugin settings without the marker are still accepted when they contain the `workspace` and `scratchpad` objects.
- `Panel.qml` starts a 5 second deadline when `boot` or `save` starts. If the helper is still running at the deadline, the panel stops the Process, shows the failed status, and queues one retry of a pending save. A blocked settings path can no longer leave the panel stuck with `saveProc.running` set forever.
- `apply_lua` keeps its existing 4 second `hyprctl eval` timeout.

## 2. File ownership before overwrite or removal

- The generated toggle file begins with the managed header `-- Managed by the Omarchy plugin ahsuunn.ios-motion. Do not edit by hand.` Before writing, the helper checks that an existing toggle file is a regular file with that header. A user-maintained `ios-motion.lua` is refused instead of overwritten.
- Before replacing `settings.json`, the helper checks the marker or legacy plugin schema. A foreign or corrupt file is refused and left untouched.
- `motion.py cleanup` removes only the owned toggle file and owned settings file. It removes the config directory only when it is empty; other files in `~/.config/omarchy-ios-motion` stay in place.
- `uninstall.sh` now calls `motion.py cleanup` instead of `rm -f` and `rm -rf` on fixed paths.

## 3. Installer scope

- `install.sh` refuses to run if the destination is a symlink or a non-empty directory whose `manifest.json` does not declare `ahsuunn.ios-motion`.
- The rsync into the plugin directory no longer uses `--delete`. It overwrites only files supplied by the checkout and leaves unrelated files in that directory alone.

## Verification

`python3 -m unittest discover -s tests` now covers 16 tests, including oversized settings, wrong JSON type, FIFO settings paths, oversized stdin, refusal to replace unmanaged settings or toggle files, cleanup preserving user files and foreign toggles, and the installer refusing an unmanaged directory.
