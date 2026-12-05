# Bridge protocol

The wire format between the in-process bridge (inside the mod/plugin) and the MCP adapter
([../templates/mcp_adapter.py](../templates/mcp_adapter.py)). Keep it this simple so a bridge
can be written in any language in under ~150 lines.

## Transport

- TCP on `127.0.0.1` only. Default port `47800`; override with an env var or system property
  (`DEBUG_BRIDGE_PORT`) so several apps can run at once. Never bind `0.0.0.0`.
- UTF-8, **one JSON object per line** (`\n`-terminated). No framing beyond that.
- One request in flight per connection is fine; the adapter serializes calls.
- Accept reconnects: the adapter reconnects whenever the app restarts.

## Request

```json
{"id": 17, "cmd": "set_view", "args": {"yaw": 90, "pitch": -10}}
```

## Response

```json
{"id": 17, "ok": true,  "result": {"yaw": 90.0, "pitch": -10.0, "pos": [12.5, 64.0, -3.2]}}
{"id": 17, "ok": false, "error": "Unknown command 'set_veiw'", "trace": "..."}
```

- `result` is any JSON value. Actions return the state *after* the action.
- `trace` (optional) carries the stack trace for exceptions thrown on the main thread.

## Required commands

| cmd | args | result |
|---|---|---|
| `ping` | none | `{"app": str, "version": str, "pid": int, "uptime_s": float}` |
| `list_commands` | none | `[{"name": str, "description": str, "args": {name: "type/meaning"}}]` |

`list_commands` is what makes the generic `bridge_call` tool usable: Claude reads it to
discover new commands without the MCP server being restarted.

## Conventions for common commands

- **Long-running commands** (`move_over_time`, `wait_for`, `step`) accept `timeout_s` and do
  not respond until done or timed out: `{"completed": bool, "elapsed_s": float, ...state}`.
  The adapter extends its socket read timeout to `timeout_s + 5`.
- **Frame capture** (`capture_frame`, args `max_size`) writes a PNG and returns
  `{"path": "<absolute path>", "width": int, "height": int}`; returning
  `{"png_base64": "..."}` instead is also accepted. Downscale inside the bridge.
- **Events/logs** use a ring buffer with a monotonically increasing cursor:
  `poll_events {"since": 120, "types": ["boss_phase"]}` returns
  `{"cursor": 135, "events": [{"seq": 121, "type": "...", "t": ..., "data": {...}}]}`.
- **Snapshots**: `save_snapshot {"name"}` / `load_snapshot {"name"}` return what was saved
  or restored (world/region, player state, RNG seed, time).

## Threading (the part that bites)

The socket listener runs on its own thread. **Never touch game/app state from it.** Push
each request onto a concurrent queue, drain the queue on the main/game thread once per
tick/frame, then send the response from wherever is safe (the socket write may be done from the
main thread or handed back to the listener). For `wait_for`, re-evaluate the condition each tick
on the main thread and reply when it is true or the deadline passes. Engine-specific hooks:
[bridge-patterns.md](bridge-patterns.md).
