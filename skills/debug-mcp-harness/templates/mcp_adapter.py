"""Generic MCP adapter for an in-process debug bridge.

Copy into the project (e.g. tools/mcp/debug_adapter.py), then register it in .mcp.json:

    {
      "mcpServers": {
        "game-debug": {
          "command": "python",
          "args": ["tools/mcp/debug_adapter.py"],
          "env": {"BRIDGE_PORT": "47800", "BRIDGE_NAME": "game-debug"}
        }
      }
    }

Requires: pip install mcp   (Python 3.10+; works with mcp 1.x and 2.x)

Speaks the newline-delimited JSON protocol in references/bridge-protocol.md to a bridge
listening on 127.0.0.1. Ships the generic tools (ping, list_commands, call, capture) plus
one typed example; add typed tools for commands you use often.

CLI mode (no MCP client needed): use it from a shell in a session that started before the
adapter was registered, or in scripts and CI:

    python debug_adapter.py ping
    python debug_adapter.py list
    python debug_adapter.py call set_view '{"yaw": 90, "pitch": 0}' [--timeout 30]
    python debug_adapter.py capture out.png [--max-size 1024]
"""

from __future__ import annotations

import asyncio
import base64
import itertools
import json
import os
import sys
from pathlib import Path
from typing import Any

try:  # mcp >= 2.0 renamed FastMCP to MCPServer
    from mcp.server.mcpserver import Image, MCPServer as FastMCP
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP, Image
    from mcp.server.fastmcp.exceptions import ToolError

HOST = os.environ.get("BRIDGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("BRIDGE_PORT", "47800"))
NAME = os.environ.get("BRIDGE_NAME", "debug-bridge")
DEFAULT_TIMEOUT = float(os.environ.get("BRIDGE_TIMEOUT", "10"))

mcp = FastMCP(NAME)


class BridgeError(ToolError):
    """ToolError so the SDK shows the bridge's message (and trace) to the model verbatim."""


class Bridge:
    """One lazily (re)connected socket; calls are serialized."""

    def __init__(self) -> None:
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self._ids = itertools.count(1)

    async def _connect(self) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(HOST, PORT, limit=64 * 1024 * 1024), timeout=3
            )
        except (OSError, asyncio.TimeoutError) as e:
            raise BridgeError(
                f"Cannot reach bridge at {HOST}:{PORT} ({e}). Is the app running with the "
                f"debug bridge enabled?"
            ) from e

    async def _close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = self._writer = None

    async def call(self, cmd: str, args: dict[str, Any] | None = None,
                   timeout_s: float | None = None) -> Any:
        args = args or {}
        # Long-running commands carry their own timeout_s; give them headroom.
        timeout = timeout_s or DEFAULT_TIMEOUT
        if isinstance(args.get("timeout_s"), (int, float)):
            timeout = max(timeout, float(args["timeout_s"]) + 5)

        async with self._lock:
            for attempt in (1, 2):  # retry once on a dropped connection (app restarted)
                if self._writer is None:
                    await self._connect()
                req_id = next(self._ids)
                line = json.dumps({"id": req_id, "cmd": cmd, "args": args}) + "\n"
                try:
                    assert self._writer and self._reader
                    self._writer.write(line.encode())
                    await self._writer.drain()
                    while True:
                        raw = await asyncio.wait_for(self._reader.readline(), timeout)
                        if not raw:
                            raise ConnectionResetError("bridge closed the connection")
                        resp = json.loads(raw)
                        if resp.get("id") == req_id:
                            break  # skip stale replies from timed-out earlier calls
                except asyncio.TimeoutError:
                    await self._close()
                    raise BridgeError(f"'{cmd}' timed out after {timeout:.0f}s")
                except (ConnectionError, OSError) as e:
                    await self._close()
                    if attempt == 2:
                        raise BridgeError(f"Connection lost during '{cmd}': {e}") from e
                    continue
                if not resp.get("ok"):
                    msg = resp.get("error", "unknown error")
                    if resp.get("trace"):
                        msg += "\n" + resp["trace"]
                    raise BridgeError(msg)
                return resp.get("result")


bridge = Bridge()


# ---------------------------------------------------------------- generic tools

@mcp.tool()
async def bridge_ping() -> Any:
    """Check the app is running and the debug bridge is reachable. Returns app, version, pid."""
    return await bridge.call("ping")


@mcp.tool()
async def bridge_list_commands() -> Any:
    """List every command the bridge supports, with descriptions and arguments.
    Call this first, and again after the mod is rebuilt, to discover new commands."""
    return await bridge.call("list_commands")


@mcp.tool()
async def bridge_call(command: str, args: dict[str, Any] | None = None,
                      timeout_s: float = DEFAULT_TIMEOUT) -> Any:
    """Run any bridge command by name (see bridge_list_commands). Returns the command's JSON
    result; actions return the resulting state. Use for commands without a typed tool."""
    return await bridge.call(command, args, timeout_s)


@mcp.tool()
async def capture_frame(max_size: int = 1024) -> Image:
    """Capture the app's own rendered frame from inside the process (not the desktop), so it
    works when the window is in the background or minimized. Use only for visual checks."""
    res = await bridge.call("capture_frame", {"max_size": max_size}, timeout_s=20)
    if isinstance(res, dict) and res.get("png_base64"):
        return Image(data=base64.b64decode(res["png_base64"]), format="png")
    if isinstance(res, dict) and res.get("path"):
        return Image(data=Path(res["path"]).read_bytes(), format="png")
    raise BridgeError(f"capture_frame returned no image: {res!r}")


# ---------------------------------------------------------------- typed tools
# Promote frequently used commands here. Keep names/args identical to the bridge command.

@mcp.tool()
async def set_view(yaw: float, pitch: float, roll: float | None = None) -> Any:
    """Set the player/camera rotation in degrees. Returns the resulting pose."""
    args: dict[str, Any] = {"yaw": yaw, "pitch": pitch}
    if roll is not None:
        args["roll"] = roll
    return await bridge.call("set_view", args)


# ---------------------------------------------------------------- CLI mode

def _cli(argv: list[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog=Path(sys.argv[0]).name, description="Call the debug bridge directly.")
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("ping")
    sub.add_parser("list")
    c = sub.add_parser("call")
    c.add_argument("command")
    c.add_argument("args", nargs="?", default="{}", help="JSON object")
    c.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    cap = sub.add_parser("capture")
    cap.add_argument("out", help="PNG path to write")
    cap.add_argument("--max-size", type=int, default=1024)
    a = ap.parse_args(argv)

    async def go() -> Any:
        if a.op == "ping":
            return await bridge.call("ping")
        if a.op == "list":
            return await bridge.call("list_commands")
        if a.op == "call":
            return await bridge.call(a.command, json.loads(a.args), a.timeout)
        res = await bridge.call("capture_frame", {"max_size": a.max_size}, timeout_s=20)
        data = (base64.b64decode(res["png_base64"]) if res.get("png_base64")
                else Path(res["path"]).read_bytes())
        Path(a.out).write_bytes(data)
        return {k: v for k, v in res.items() if k != "png_base64"} | {"saved": str(Path(a.out).resolve())}

    try:
        print(json.dumps(asyncio.run(go()), indent=2))
        return 0
    except BridgeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(_cli(sys.argv[1:]))
    mcp.run()  # stdio
