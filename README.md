# debug-mcp-harness

A Claude Code skill for debugging **game mods, app plugins and interactive applications**
through a project-specific MCP debug server, instead of screenshots and simulated
mouse/keyboard input.

With the skill installed, Claude builds a small debug **bridge** inside your mod or plugin and
a thin **MCP adapter** in front of it. From then on it sets the camera, reads the inventory,
queries entities, pauses and steps time, waits for events and captures the app's own frame,
all as structured tool calls. That is exact, repeatable and cheap on tokens, and your screen
stays yours. It still takes real screenshots for visual and design work, where seeing what
the user sees is the point.

```
Claude Code ──stdio/MCP──▶ mcp_adapter.py ──TCP 127.0.0.1, NDJSON──▶ bridge inside the game/app
                                                                      (runs commands on the main thread)
```

## Install

### Option 1: Claude Code plugin (recommended, updatable)

Inside Claude Code:

```
/plugin marketplace add eternal-desires/debug-mcp-harness
/plugin install debug-mcp-harness@debug-mcp-harness
```

Or from a terminal:

```sh
claude plugin marketplace add eternal-desires/debug-mcp-harness
claude plugin install debug-mcp-harness@debug-mcp-harness
```

Update later with `claude plugin update debug-mcp-harness@debug-mcp-harness`.

### Option 2: one-line script (plain skill, no plugin system)

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/eternal-desires/debug-mcp-harness/main/install.ps1 | iex
```

macOS / Linux / WSL / Git Bash:

```sh
curl -fsSL https://raw.githubusercontent.com/eternal-desires/debug-mcp-harness/main/install.sh | sh
```

These copy the skill to `~/.claude/skills/debug-mcp-harness`. To install it into just the
current project (`./.claude/skills`, which you can commit for your team), add `--project`
(`| sh -s -- --project`) or set `$env:DMH_PROJECT = 1` before the PowerShell line.

### Option 3: manual

Copy [`skills/debug-mcp-harness`](skills/debug-mcp-harness) into `~/.claude/skills/` or
`<project>/.claude/skills/`.

Start a new Claude Code session after installing. Use only one install method, or the skill
will appear twice.

## Use

You don't have to invoke anything. Claude loads the skill when you ask it to test, debug or
verify a mod or plugin in the running program. To force it:

> Use the debug-mcp-harness skill to verify the new boss fight in game.

A typical first run in a project:

1. Claude adds a debug-only bridge to your mod (localhost only, behind a debug flag).
2. It copies `templates/mcp_adapter.py` into the project (e.g. `tools/mcp/`) and registers it
   in `.mcp.json`. The adapter needs Python 3.10+ and `pip install mcp` (1.x and 2.x both work).
3. It launches the game, confirms with `bridge_ping`, and works through `bridge_call` and the
   typed tools it adds as the session goes on.

The adapter also works as a CLI, which is handy from a session that started before it was
registered, and in scripts and CI:

```sh
python tools/mcp/debug_adapter.py ping
python tools/mcp/debug_adapter.py call teleport '{"x": 0, "y": 0, "z": 500}'
python tools/mcp/debug_adapter.py capture frame.png --max-size 1024
```

## What's inside

| Path | Contents |
|---|---|
| [`SKILL.md`](skills/debug-mcp-harness/SKILL.md) | Principle, workflow, bridge + adapter architecture, the tool catalogue (pose, inventory, in-process capture, entity queries, time control, event waits), autonomy and fallback rules |
| [`references/bridge-protocol.md`](skills/debug-mcp-harness/references/bridge-protocol.md) | Wire protocol, required commands, conventions for long-running commands, capture and events, threading |
| [`references/bridge-patterns.md`](skills/debug-mcp-harness/references/bridge-patterns.md) | Bridge hook points and frame capture for Minecraft (NeoForge/Fabric), Unity, Unreal/SML, Godot, Python-scriptable apps, Electron, native apps |
| [`references/non-game-hosts.md`](skills/debug-mcp-harness/references/non-game-hosts.md) | The same pattern for CAD, DAWs, image editors, Office, IDEs, OBS, mobile, home automation and more |
| [`templates/mcp_adapter.py`](skills/debug-mcp-harness/templates/mcp_adapter.py) | Ready-to-copy MCP adapter: generic `bridge_call`, `bridge_list_commands`, `capture_frame`, reconnects, timeouts, errors passed through verbatim |
| [`templates/reference_bridge.py`](skills/debug-mcp-harness/templates/reference_bridge.py) | Runnable fake app that speaks the protocol: a model for porting the bridge to Java/C#/C++/GDScript, and a test target |

## Safety

The bridge binds to `127.0.0.1` only and belongs in debug builds only. Don't use it in online
sessions, on public servers, or in games with anti-cheat.

## Development

```sh
pip install mcp
python tests/test_adapter.py
```

CI runs the end-to-end test on Linux and Windows against both mcp 1.x and 2.x. To check the
plugin manifests: `claude plugin validate .`

## License

[MIT](LICENSE)
