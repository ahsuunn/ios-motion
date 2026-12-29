# Workspace slide direction fix

Symptom: with only two workspaces, switching 1 -> 2 slides to the right, so workspace 2 appears from the left instead of entering from the right and sliding left.

## Cause

Hyprland 0.57.2 chooses the slide direction in `src/output/Monitor.cpp`:

```cpp
static bool shouldWraparound(const Workspace::WorkspaceIDContainer id1, const Workspace::WorkspaceIDContainer id2) {
    static auto PWORKSPACEWRAPAROUND = CConfigValue<Config::INTEGER>("animations:workspace_wraparound");
    if (!*PWORKSPACEWRAPAROUND)
        return false;
    // lowestID and highestID are collected over every existing numbered workspace
    return std::min(id1, id2) == lowestID && std::max(id1, id2) == highestID;
}
```

and then (line 1365):

```cpp
const auto ANIMTOLEFT = NEW_ID && OLD_ID && (shouldWraparound(*NEW_ID, *OLD_ID) ^ (*NEW_ID > *OLD_ID));
```

`left = true` means the incoming workspace starts at positive X (the right edge) and slides left, so the workspace with the higher number sits to the right. That is the wanted direction for 1 -> 2.

The problem is `workspace_wraparound` being enabled. When only workspaces 1 and 2 exist, every switch has the pair `{1, 2}` equal to `{lowestID, highestID}`, so `shouldWraparound` returns true for both directions. The XOR then flips the usual direction:

- 1 -> 2: `true ^ true` = `false` (slides right, workspace 2 enters from the left)
- 2 -> 1: `true ^ false` = `true` (slides left, workspace 1 enters from the right)

The desktop had `workspace_wraparound = true` from the Omaland managed block in `~/.config/hypr/looknfeel.lua`:

```lua
hl.config({
  animations = {
    workspace_wraparound = true,
  },
  ...
})
```

## Fix

The plugin's managed Lua now writes the configured value, defaulting to `false`:

```lua
hl.config({ animations = { workspace_wraparound = false } })
```

`~/.local/state/omarchy/toggles/hypr/ios-motion.lua` is loaded by `require("default.hypr.toggles")` after the user's `looknfeel.lua`, so this overrides the Omaland value for the session and on every config reload. With wraparound off:

- 1 -> 2: `false ^ true` = `true`, incoming workspace starts on the right and slides left
- 2 -> 1: `false ^ false` = `false`, incoming workspace starts on the left and slides right

The Workspace switch card exposes **Wraparound** as a panel toggle, off by default. Turning it on writes `workspace_wraparound = true` and restores Hyprland's edge-flip behavior (including the two-workspace inversion described above). The main Reset button and `R` shortcut return wraparound to off along with the Tahoe preset; switching numeric presets leaves the wraparound toggle alone.

## Justification

- The visible workspace order matches the animation: the higher workspace number lives on the right, so moving forward slides the screen left.
- Hyprland's wraparound only changes the direction of the edge transition between the lowest and highest workspace; with two workspaces it turns every switch into that edge transition and breaks direction for all of them. A static config cannot distinguish "two workspaces" from "wraparound wanted".
- Disabling it costs only the special direction flip when jumping between the first and last workspace on a larger grid; the motion and timing stay identical. Removing the plugin (or its toggle file) restores the previous `workspace_wraparound = true` setting.
- The panel toggle exists because the behaviour is a user preference, not an animation bug fix; the default stays off so the two-workspace direction is correct out of the box.

## Verify

```bash
hyprctl getoption animations:workspace_wraparound
# bool: false by default

grep workspace_wraparound ~/.local/state/omarchy/toggles/hypr/ios-motion.lua
# hl.config({ animations = { workspace_wraparound = false } })
```

The option is applied live by `hyprctl eval`, persists in `settings.json` as top-level `wraparound`, and reloads with the rest of the generated toggle file.
