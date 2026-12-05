---
name: debug-mcp-harness
description: Build a project-specific MCP debug server (in-process bridge + stdio adapter) to observe and drive a game mod, plugin or interactive app through structured tools instead of screenshots and simulated mouse/keyboard. Use whenever you need to test, debug or verify a game mod (Minecraft, Unity/BepInEx, Unreal/SML, Godot, etc.) or an app plugin/add-on (Blender, DAWs, Office, IDEs, Electron, OBS) in the running program, before reaching for computer-use or screen capture, and when an existing debug bridge needs new tools.
---

# Debugging through purpose-built MCP tools

## Core principle

When debugging an interactive application or game mod, do not rely on screen capture and
simulated mouse/keyboard input as your primary way to observe and control it. Build a
**project-specific MCP debug server** that exposes the application's internal state and
actions as structured tools. This gives exact, repeatable results, uses far fewer tokens, and
leaves the user's screen alone.

**Screenshots are still the right tool when the visual output *is* the thing under test:**
layout, UI/HUD design, rendering, art, animation, or visual bugs. For any design work, always
verify with screenshots so you see what the user will see. Everything else (state, logic,
numbers, events, "did X happen") goes through tools.

## Workflow

1. **Recon what the test needs.** List the facts you must observe and the actions you must
   perform to prove the feature works. Each one is a candidate tool.
2. **Check for an existing bridge** in the project (look for `debug-bridge`, `.mcp.json`,
   a `tools/mcp/` folder, or notes in CLAUDE.md / memory). Extend it rather than starting over.
3. **Build the bridge + adapter** (architecture below). Start from
   [templates/mcp_adapter.py](templates/mcp_adapter.py) and the protocol in
   [references/bridge-protocol.md](references/bridge-protocol.md). Engine- and host-specific
   bridge code: [references/bridge-patterns.md](references/bridge-patterns.md).
4. **Register the adapter** in the project's `.mcp.json` (or `claude mcp add`), launch the
   app, and confirm with `bridge_ping`. A session that was already running when the adapter
   was registered won't see its tools until it restarts. Until then, drive the bridge from the
   shell with the adapter's CLI mode: `python debug_adapter.py ping | list | call <cmd> '<json>'
   | capture out.png`. It speaks the same protocol, so nothing changes when the MCP tools arrive.
5. **Iterate with `bridge_call`** while the command set is in flux. Promote stable, frequently
   used commands to typed tools; they take effect after the MCP server reconnects.
6. **Verify the feature end to end** with the tools, using screenshots only for the visual
   parts. Close the loop: an action tool's returned state is your evidence. Turn repeated
   checks into scripts that call the adapter's CLI and exit non-zero on failure (e.g. place a
   hologram at each test spot and assert its disqualifiers). They run in seconds, where a
   screenshot loop takes minutes, and they keep working as regression tests.
7. **Leave it reusable.** Keep the bridge, adapter and a short tool list in the repo, and note
   in project memory how to launch and connect, so the next session starts instantly.

## Architecture: bridge + adapter

Most mods and plugins cannot speak MCP directly, so split the work:

- **In-process bridge.** A small debug-only component inside the mod/plugin. It listens on
  `127.0.0.1` (TCP, WebSocket or named pipe), speaks newline-delimited JSON, and **marshals
  every command onto the application's main/game thread** (most engines crash or corrupt state
  if touched from a socket thread).
- **MCP adapter.** A thin stdio MCP server (Python template provided) that Claude Code launches.
  It translates tool calls into bridge requests and handles timeouts, reconnects and images.

Rules for both halves:

- **Generic escape hatch first.** Tool schemas load at session start, so ship
  `bridge_call(command, args)` and `bridge_list_commands` on day one. New bridge commands are
  then usable immediately without reconnecting; typed tools come later for ergonomics.
- **Structured returns.** Exact values in JSON, never prose. Every *action* returns the
  resulting state (final pose, updated inventory, entity ID spawned) so no follow-up read is
  needed to confirm it.
- **Deterministic and absolute.** Prefer `set_x(value)` over `nudge_x(delta)`. Everything that
  runs over time takes a `timeout` and reports whether it completed.
- **Observe more than you drive.** Reading state is always safe. Driving the game's own
  interactive tools from code (build guns, placement modes, editor gizmos, anything normally
  fed by player input) can crash inside vanilla code that assumes a real input sequence. To
  set up a test, use the game's server-side spawn or construct APIs; to check a tool, let the
  user or real input drive it and have the bridge read the result (e.g. hologram validity and
  its disqualifiers). If a drive command crashes, remove it rather than patching around it.
- **Fail loudly.** Unknown command, bad argument, exception on the main thread: return
  `ok: false` with the message and stack trace. Never swallow errors into a "success".
- **Safe and contained.** Bind to localhost only. Compile the bridge out of release builds or
  gate it behind a debug flag/system property. Never use it in online sessions, on public
  servers, or in games with anti-cheat; use offline play or a local/dedicated test server.
- **Expect launchers to drop arguments.** Steam relaunches a game started from its exe without
  your switch. Accept an enable file in the per-user saved folder as a second trigger, log
  which trigger turned the bridge on, and delete the file after testing
  ([references/bridge-patterns.md](references/bridge-patterns.md#turning-the-bridge-on-when-launch-arguments-get-lost)).

## Tool catalogue

Treat these as a starting point, not a checklist. Build what the current task needs.

### 1. Camera and character pose
Instead of moving the mouse to look around, expose `set_view(yaw, pitch, roll?)` and
`teleport(x, y, z, dimension?)`. For movement over time add
`move_over_time(target_pos?, target_view?, duration_s, easing)`. Return the final pose.

### 2. Inventory and items
Instead of reading the inventory off the screen, expose `get_inventory`,
`give_item(id, count, nbt/components?)`, `remove_item`, `equip(slot)` and
`use_item(slot | held, target?)`, all returning structured slot data.

### 3. In-process frame capture (optional)
Build this only when exclusive fullscreen, overlays, occlusion or minimization make normal
capture unreliable. Read the frame from inside the app (render-target / backbuffer readback),
save a PNG, and return the path. It captures only the app, never whatever the user is doing
on their desktop, and lets the app keep running in the background or minimized while the
user keeps using their machine. Downscale by default (e.g. longest side 1024) to save tokens.

### 4. Entity and world queries
`query_entities(radius?, type?, tag?, limit)` returning IDs, positions, health, AI/state
machine state and relevant properties. `raycast_from_camera(max_dist)` answers "what exactly is
the player looking at". `get_block/get_tile(pos)`, `spawn(type, pos, props?)` and
`despawn(id)` let you set up a test case directly instead of hunting for one.

### 5. Time control and determinism
`pause`, `resume`, `step(ticks | frames)`, `set_timescale(x)`, `set_rng_seed(seed)`,
`set_world_time(t)`, plus `save_snapshot(name)` and `load_snapshot(name)`. These make bugs
reproducible, let you inspect a single frame, and reset to a known state between test runs.

### 6. Event stream and condition waits
`get_logs(level?, filter?, since_cursor?)` and `subscribe_events(types)` /
`poll_events(cursor)` for game events, and
`wait_for(condition, timeout_s)` that blocks until something happens, e.g. "boss entered
phase 2", "item added to slot 3", "machine reached 100% progress". This replaces repeatedly
screenshotting to see whether something has occurred. Conditions can be a small expression
evaluated on the main thread each tick, or a named predicate implemented in the bridge.

### Also commonly worth having
- `run_console_command(cmd)`: passthrough to the game's own command/console system. Give it
  a fallback that works with no player or world loaded (main menu, loading screen), so the
  bridge can get itself into a game.
- `load_save(name)` / `open_map(map, options)`: start every test from a known save without
  clicking through menus. Pair it with `wait_for` on "player pawn exists".
- `get_perf()`: FPS, frame time, tick time, memory, so you can catch regressions.
- `ui_state()` / `ui_click(element_id)`: open screens and widget tree by ID, not coordinates.
- `reload_assets()` / hot-reload hooks where the engine supports them.

## Beyond game modding

The same pattern works for any host with a plugin, scripting or automation API: game engine
editors, Blender/CAD, DAWs, image editors, Office add-ins, IDE extensions, Electron/web apps,
OBS, mobile debug builds, and (via OS accessibility APIs) apps with no plugin API at all.
See [references/non-game-hosts.md](references/non-game-hosts.md) for where the bridge lives in
each and which tools pay off. If the host already ships an MCP server (e.g. Blender), use it
and only add what is missing.

## Autonomy and fallback

- You do not need permission to build or use these debug tools against the user's own
  development/test instance. Actions that reach outside the project (sending, publishing,
  account or system changes) still need the user's approval as usual.
- Do not request screen/desktop control (computer-use) unless genuinely necessary: OS dialogs,
  launchers, installers, anti-cheat-protected clients, or validating the real input path.
- Injected state bypasses real input handling. For input-sensitive features (keybinds,
  controller support, mouse look), verify at least once with real input.
- The goal is a working end result that holds up to what the user asked for. These tools are
  how you prove it, so report what you verified and how.
