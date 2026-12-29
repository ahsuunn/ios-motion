# Security hardening from marketplace review

The marketplace security review on issue #20076 reported Medium items in two rounds. This records what changed and why.

## First review round, commit ed9451b -> 0.3.2

- Initial hardening added bounded reads, panel helper deadlines, ownership checks and an installer guard.

## Re-review at d52da64 -> 0.3.3

### Bounded reads without a pathname TOCTOU

`scripts/motion.py` reads `settings.json`, `ios-motion.lua` and `owner.json` through `read_bounded`: only regular files, at most 64 KiB, opened with `O_NOFOLLOW` and `O_NONBLOCK` and checked again with `fstat` on the open descriptor. A symlink or FIFO cannot be followed or block the helper, and the file type cannot change between check and read. Stdin JSON is capped at 64 KiB and must be a JSON object.

`Panel.qml` starts a 5 second deadline when `boot` or `save` starts. If the helper is still running at the deadline, the panel stops the Process, shows the failed status, and queues one retry of a pending save. `uninstall.sh` now wraps `motion.py cleanup` in `timeout 5s`. `apply_lua` keeps its 4 second `hyprctl eval` timeout.

### Ownership record instead of generic markers

Generic marker checks were not strong enough: two JSON keys or a copied toggle header could still match a user-maintained file. The plugin now keeps an explicit random ownership record.

- `~/.config/omarchy-ios-motion/owner.json` contains `{"managedBy": "ahsuunn.ios-motion", "token": "<32 hex>"}`. It is written with the same 0600 atomic writer as settings. The token comes from `secrets.token_hex(16)`.
- `settings.json` carries both `managedBy` and `ownerToken` matching the ownership record. It must also contain the `workspace` and `scratchpad` objects. A settings file without the matching marker and token is foreign, including legacy 0.3.2 files that lack the token; it is preserved and refused rather than overwritten or removed.
- `ios-motion.lua` starts with the managed header and an `-- Owner token: <token>` line that must match the ownership record. A copied header without the token is foreign and is preserved.
- `motion.py cleanup` removes only owned files: settings and the toggle file only when they validate against the ownership record, and `owner.json` only when its record is valid. Other files in the config directory are left alone, and the directory is removed only when empty.
- No legacy schema or comment-only fallback accepts an existing settings or toggle file.

### Installer scope

- `install.sh` refuses a destination that is a symlink, a non-directory, not owned by the current user, missing a regular non-symlink `manifest.json` with id `ahsuunn.ios-motion`, or containing any symlink. Its rsync uses `--no-links` and no deletion option, so unrelated files in the plugin directory are preserved.
- `uninstall.sh` calls `timeout 5s python3 -S motion.py cleanup` instead of deleting fixed paths.

### Wider audit fixes

- `is_number` catches `OverflowError` from huge JSON integers, so a numeric field such as `speedMs: 10**400` falls back instead of crashing the helper.
- `basePreset` is restricted to the three known presets in both `Model.js` and `motion.py`; lookup uses an own-property check so values such as `__proto__`, `constructor` or `toString` cannot reach prototype members and break the panel.
- Every QML `Text` element uses `Text.PlainText`, including the play glyph in `Panel.qml`.
- README requirements now list `bash`, `rsync`, `jq` and coreutils `timeout`, and state that the installer and uninstaller run without sudo or pkexec.

### Third review round, 368766b -> 0.3.4

- **Upgrade migration.** A 0.3.2 install has no `owner.json` yet. On `boot` or `save`, when the ownership record is missing and legacy files exist, the helper recognizes the 0.3.2 settings only when they carry `version: 1`, `managedBy: "ahsuunn.ios-motion"`, the workspace/scratchpad objects and no `ownerToken`. It recognizes the 0.3.2 toggle only when it byte-matches `build_lua(state, None)` for the loaded state. If both checks pass, it creates the ownership record and rewrites settings and toggle with the token, preserving custom speeds, styles, spring and wraparound. A modified or mismatching toggle is refused and left in place, and settings without the plugin marker are not adopted.
- **Cleanup keeps the ownership record on partial failure.** `cleanup` collects failures from owned-file removal. If an owned toggle or settings file cannot be removed, `owner.json` is preserved so a later cleanup can still verify the remaining file. `cleanup` returns nonzero and prints `ok: false` with the reason; `uninstall.sh` only reports restored defaults when cleanup exits zero and otherwise prints the cleanup output and exits nonzero itself.

### Fourth review round, 2a155c3 -> 0.3.5

- **Recovery after a partial write.** The ownership record can be written before settings or Lua if a write is interrupted. When `owner.json` exists but `settings.json` or `ios-motion.lua` is still in the recognized 0.3.2 form, `boot` and `save` now recover that file using the existing token instead of treating it as permanently foreign. A mismatching toggle is still refused, and recovery preserves the original token and state.
- **Uninstall cleanup order.** `uninstall.sh` now runs `motion.py cleanup` before disabling or removing the plugin checkout. If cleanup fails, it prints the cleanup output and exits nonzero without removing the plugin, so the helper remains available for a retry.

### Fifth review round, 8eb49bb -> 0.3.6

- **Disable before cleanup.** `uninstall.sh` now disables the active widget first, then waits for any in-flight `motion.py boot` or `save` helper (up to 6 seconds, matching the panel deadline) before running cleanup. If the helper does not exit, or cleanup fails, the plugin is not removed and the helper stays available for a retry. This prevents a pending save from recreating settings or compositor rules after cleanup.

### Sixth review round, b785e31 -> 0.3.7

- **Fail closed when uninstall cannot verify state.** `uninstall.sh` now requires `omarchy`, `jq` and `pgrep` before doing anything; missing dependencies or a failed `plugin list --json` query or JSON parse abort before cleanup. Only an explicit `enabled: false` or absent plugin entry skips the disable call; an unexpected value aborts too.
- **Strict helper check.** The wait loop distinguishes `pgrep` exit 1 (no helper) from exit 2 or 3 (check error). A check error aborts before cleanup, and a helper that does not exit within 6 seconds still aborts.

### Seventh review round, 9ad2a28 -> 0.3.8

- **Validate the plugin-list payload.** `uninstall.sh` now rejects empty output and requires `omarchy plugin list --json` to be a JSON array whose elements are objects with a string `id` and boolean `enabled`. Only after that check is an absent entry accepted as "no active widget"; malformed containers, blank output and invalid entries abort before cleanup.

## Verification

`python3 -m unittest discover -s tests` covers 34 tests, including empty, malformed and invalid plugin-list payloads, valid empty plugin list handling, uninstall fail-closed cases for a failed plugin query, a failed disable and a helper-check error, disable-before-cleanup ordering, legacy 0.3.2 migration, partial migration recovery with an existing owner record, legacy toggle mismatch refusal, cleanup keeping the owner record after a failed owned removal, uninstaller cleanup before checkout removal, uninstaller abort on incomplete cleanup, oversized settings, wrong JSON type, symlink and FIFO targets, owner record corruption, marker/token mismatches, refusal to replace unmanaged settings or toggles, cleanup preserving user files and foreign toggles, oversized stdin, huge integers, invalid `basePreset` values, Model preset validation through Node, installer refusal of unmanaged directories and symlinks, and the uninstaller deadline.
