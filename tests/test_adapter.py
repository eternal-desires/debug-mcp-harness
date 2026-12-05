"""End-to-end test: MCP client -> templates/mcp_adapter.py -> templates/reference_bridge.py.

    pip install mcp
    python tests/test_adapter.py

Exits non-zero on the first failed check. Works with mcp 1.x and 2.x.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "skills" / "debug-mcp-harness" / "templates"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def is_error(res) -> bool:
    return bool(getattr(res, "is_error", getattr(res, "isError", False)))


def text(res) -> str:
    return " ".join(getattr(c, "text", "") for c in res.content)


def data(res):
    """Decode a tool's JSON result. List results arrive as one text block per item."""
    blocks = [json.loads(c.text) for c in res.content if getattr(c, "text", None)]
    return blocks[0] if len(blocks) == 1 else blocks


async def run(port: int, bridge_up: bool) -> None:
    params = StdioServerParameters(
        command=sys.executable, args=[str(TEMPLATES / "mcp_adapter.py")],
        env={**os.environ, "BRIDGE_PORT": str(port)},
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            async def call(name, args=None):
                return await s.call_tool(name, args or {})

            if not bridge_up:
                res = await call("bridge_ping")
                assert is_error(res) and "Cannot reach bridge" in text(res), text(res)
                print("ok  unreachable bridge reports a clear error")
                return

            names = {t.name for t in (await s.list_tools()).tools}
            assert {"bridge_ping", "bridge_list_commands", "bridge_call", "capture_frame",
                    "set_view"} <= names, names
            print("ok  tools listed")

            res = await call("bridge_ping")
            assert not is_error(res) and data(res)["app"] == "reference-bridge"
            print("ok  ping")

            cmds = {c["name"] for c in data(await call("bridge_list_commands"))}
            assert {"give_item", "wait_for_tick", "capture_frame"} <= cmds, cmds
            print("ok  list_commands")

            pose = data(await call("set_view", {"yaw": 400, "pitch": -100}))
            assert pose["yaw"] == 40 and pose["pitch"] == -90, pose
            print("ok  typed tool returns resulting state")

            inv = data(await call("bridge_call", {
                "command": "give_item", "args": {"id": "diamond", "count": 3}}))
            assert inv["inventory"]["diamond"] == 3, inv
            ev = data(await call("bridge_call", {
                "command": "poll_events", "args": {"since": 0}}))
            assert any(e["type"] == "item_added" for e in ev["events"]), ev
            print("ok  generic call + events")

            res = await call("bridge_call", {"command": "boom"})
            assert is_error(res) and "intentional failure" in text(res), text(res)
            res = await call("bridge_call", {"command": "nope"})
            assert is_error(res) and "Unknown command" in text(res), text(res)
            print("ok  bridge errors reach the model verbatim")

            done = data(await call("bridge_call", {
                "command": "wait_for_tick", "args": {"tick": 20, "timeout_s": 5}}))
            assert done["completed"] is True, done
            await call("bridge_call", {"command": "set_paused", "args": {"paused": True}})
            late = data(await call("bridge_call", {
                "command": "wait_for_tick", "args": {"tick": 10**9, "timeout_s": 1}}))
            assert late["completed"] is False, late
            print("ok  wait_for completes and times out")

            res = await call("capture_frame", {"max_size": 32})
            img = res.content[0]
            assert img.type == "image" and len(img.data) > 50, img.type
            print("ok  capture_frame returns an image")


def cli(port: int) -> None:
    env = {**os.environ, "BRIDGE_PORT": str(port)}
    adapter = str(TEMPLATES / "mcp_adapter.py")

    def run_cli(*args):
        return subprocess.run([sys.executable, adapter, *args], env=env, capture_output=True, text=True)

    r = run_cli("ping")
    assert r.returncode == 0 and json.loads(r.stdout)["app"] == "reference-bridge", r.stderr
    r = run_cli("call", "give_item", '{"id": "plate", "count": 2}')
    assert r.returncode == 0 and json.loads(r.stdout)["inventory"]["plate"] == 2, r.stderr
    r = run_cli("call", "nope")
    assert r.returncode == 1 and "Unknown command" in r.stderr, (r.returncode, r.stderr)
    out = Path(__file__).parent / "out" / "frame.png"
    out.parent.mkdir(exist_ok=True)
    r = run_cli("capture", str(out), "--max-size", "16")
    assert r.returncode == 0 and out.read_bytes()[1:4] == b"PNG", r.stderr
    print("ok  CLI mode: ping, call, error exit code, capture")


def main() -> None:
    port = free_port()
    asyncio.run(run(port, bridge_up=False))

    bridge = subprocess.Popen([sys.executable, str(TEMPLATES / "reference_bridge.py"), str(port)],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.1)
        asyncio.run(run(port, bridge_up=True))
        cli(port)
    finally:
        bridge.terminate()
    print("all checks passed")


if __name__ == "__main__":
    main()
