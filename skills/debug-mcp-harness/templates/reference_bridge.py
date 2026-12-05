"""Reference bridge: a runnable, language-neutral model of what a real in-process bridge does.

Two uses:
  1. Test the MCP adapter without the real app:  python reference_bridge.py [port]
  2. A porting guide. The structure (listener thread -> queue -> drained on the "main
     thread" each tick -> reply) is what you reproduce in Java/C#/C++/GDScript.

The fake "game" has a player pose, an inventory, a tick counter, an event log and
wait_for, enough to exercise every adapter path, including long-running commands.
"""

from __future__ import annotations

import json
import os
import queue
import socket
import sys
import threading
import time
import traceback

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("DEBUG_BRIDGE_PORT", 47800))
TICK_S = 0.05

# ----- fake game state (only ever touched on the main thread) -----
state = {"tick": 0, "paused": False, "yaw": 0.0, "pitch": 0.0, "pos": [0.0, 64.0, 0.0],
         "inventory": {}, "events": [], "seq": 0}
started = time.time()


def emit(kind: str, data: dict) -> None:
    state["seq"] += 1
    state["events"].append({"seq": state["seq"], "type": kind, "tick": state["tick"], "data": data})
    del state["events"][:-1000]  # ring buffer


# ----- commands: run on the main thread; return result or raise -----
COMMANDS = {}


def command(desc: str, **args: str):
    def deco(fn):
        COMMANDS[fn.__name__] = (fn, desc, args)
        return fn
    return deco


@command("Bridge/app info")
def ping(a):
    return {"app": "reference-bridge", "version": "1.0", "pid": os.getpid(),
            "uptime_s": round(time.time() - started, 2)}


@command("List commands")
def list_commands(a):
    return [{"name": n, "description": d, "args": ar} for n, (_, d, ar) in COMMANDS.items()]


@command("Set camera rotation", yaw="float deg", pitch="float deg")
def set_view(a):
    state["yaw"] = float(a["yaw"]) % 360
    state["pitch"] = max(-90.0, min(90.0, float(a["pitch"])))
    return {"yaw": state["yaw"], "pitch": state["pitch"], "pos": state["pos"]}


@command("Give item", id="str", count="int")
def give_item(a):
    inv = state["inventory"]
    inv[a["id"]] = inv.get(a["id"], 0) + int(a.get("count", 1))
    emit("item_added", {"id": a["id"], "count": inv[a["id"]]})
    return {"inventory": inv}


@command("Get inventory")
def get_inventory(a):
    return {"inventory": state["inventory"]}


@command("Pause/resume ticking", paused="bool")
def set_paused(a):
    state["paused"] = bool(a["paused"])
    return {"paused": state["paused"], "tick": state["tick"]}


@command("Events since cursor", since="int")
def poll_events(a):
    since = int(a.get("since", 0))
    return {"cursor": state["seq"], "events": [e for e in state["events"] if e["seq"] > since]}


@command("Capture the app's own frame as PNG (here: a generated gradient)", max_size="int")
def capture_frame(a):
    import base64, struct, zlib
    w = h = min(int(a.get("max_size", 64)), 64)
    rows = b"".join(b"\x00" + b"".join(bytes((x * 4 % 256, y * 4 % 256, 128)) for x in range(w))
                    for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return {"png_base64": base64.b64encode(png).decode(), "width": w, "height": h}


@command("Fail on purpose (tests error path)")
def boom(a):
    raise ValueError("intentional failure")


# wait_for is long-running: it registers a waiter checked every tick instead of blocking.
waiters = []  # (deadline, predicate, reply_fn)


def pending_wait_for(a, reply):
    target = int(a["tick"])
    deadline = time.time() + float(a.get("timeout_s", 10))
    waiters.append((deadline, lambda: state["tick"] >= target, reply))


COMMANDS["wait_for_tick"] = (None, "Block until tick >= value", {"tick": "int", "timeout_s": "float"})
LONG_RUNNING = {"wait_for_tick": pending_wait_for}

# ----- plumbing -----
inbox: "queue.Queue[tuple[dict, callable]]" = queue.Queue()


def handle_client(conn: socket.socket) -> None:
    f = conn.makefile("rwb")
    lock = threading.Lock()

    def reply(obj):
        with lock:
            f.write((json.dumps(obj) + "\n").encode())
            f.flush()

    for raw in f:
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as e:
            reply({"id": None, "ok": False, "error": f"bad json: {e}"})
            continue
        inbox.put((req, reply))  # hand off; never touch state here
    conn.close()


def listener() -> None:
    srv = socket.create_server(("127.0.0.1", PORT))  # localhost only
    print(f"reference bridge listening on 127.0.0.1:{PORT}", flush=True)
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=handle_client, args=(conn,), daemon=True).start()


def main_loop() -> None:
    while True:
        # 1. drain requests on the main thread
        while not inbox.empty():
            req, reply = inbox.get_nowait()
            rid, cmd, args = req.get("id"), req.get("cmd"), req.get("args") or {}
            try:
                if cmd in LONG_RUNNING:
                    started_at = time.time()
                    LONG_RUNNING[cmd](args, lambda done, rid=rid, s=started_at, reply=reply: reply(
                        {"id": rid, "ok": True, "result": {"completed": done, "tick": state["tick"],
                                                            "elapsed_s": round(time.time() - s, 3)}}))
                elif cmd in COMMANDS:
                    reply({"id": rid, "ok": True, "result": COMMANDS[cmd][0](args)})
                else:
                    reply({"id": rid, "ok": False, "error": f"Unknown command '{cmd}'"})
            except Exception as e:
                reply({"id": rid, "ok": False, "error": f"{type(e).__name__}: {e}",
                       "trace": traceback.format_exc()})
        # 2. advance the game
        if not state["paused"]:
            state["tick"] += 1
        # 3. resolve waiters
        now = time.time()
        for w in waiters[:]:
            deadline, pred, reply = w
            if pred() or now >= deadline:
                waiters.remove(w)
                reply(pred())
        time.sleep(TICK_S)


if __name__ == "__main__":
    threading.Thread(target=listener, daemon=True).start()
    main_loop()
