"""Juega el mundo de hielo paso a paso capturando consola y capturas.

Uso: python tools/play_ice.py [--seconds 60]
"""
import argparse
import asyncio
import json
import subprocess
import time
import urllib.request

import websockets

PKG = "com.qcreativo.crashpollito"
PORT = 9222
IGNORE = ("symphonia", "mpa:", "audio", "WARN", "warn")


def sh(*a):
    return subprocess.run(["adb"] + list(a), capture_output=True, text=True)


def shot(path):
    with open(path, "wb") as f:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=f, check=True)


def ws_url():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % PORT, timeout=10) as r:
        for t in json.load(r):
            if t.get("type") == "page":
                return t["webSocketDebuggerUrl"]
    raise SystemExit("no page target")


def forward():
    pid = None
    for line in sh("shell", "ps", "-A").stdout.splitlines():
        if PKG in line:
            pid = line.split()[1]
            break
    sh("forward", "--remove-all")
    if pid:
        sh("forward", "tcp:9222", "localabstract:webview_devtools_remote_%s" % pid)


async def watch(ws, seconds, sink):
    end = time.time() + seconds
    while time.time() < end:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
        except asyncio.TimeoutError:
            continue
        msg = json.loads(raw)
        m = msg.get("method")
        text = None
        if m == "Runtime.consoleAPICalled":
            p = msg["params"]
            text = "[%s] %s" % (p.get("type"), " ".join(
                str(a.get("value", a.get("description", ""))) for a in p.get("args", [])))
        elif m == "Runtime.exceptionThrown":
            d = msg["params"].get("exceptionDetails", {})
            text = "[EXCEPTION] %s | %s" % (d.get("text"),
                                            d.get("exception", {}).get("description", ""))
        elif m == "Log.entryAdded":
            e = msg["params"]["entry"]
            text = "[log:%s] %s" % (e.get("level"), e.get("text"))
        if text and not any(k in text for k in IGNORE):
            print(text, flush=True)
            sink.append(text)


async def play(ws_closed=False):
    sh("shell", "am", "force-stop", PKG)
    sh("shell", "am", "start", "-n", PKG + "/.MainActivity")
    await asyncio.sleep(11)
    forward()
    sh("shell", "input", "tap", "1200", "809")
    await asyncio.sleep(2.5)
    shot("tools/shots/ice_0_selector.png")
    sh("shell", "input", "tap", "1677", "479")
    await asyncio.sleep(9)
    shot("tools/shots/ice_1_loaded.png")
    # 1) fijar angulo   2) lanzar   3..) toques en vuelo
    for i, delay in enumerate([0.7, 1.6, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]):
        await asyncio.sleep(delay)
        sh("shell", "input", "tap", "1100", "500")
        shot("tools/shots/ice_t%02d.png" % i)
        print("  [tap %02d]" % i, flush=True)
    await asyncio.sleep(2)
    shot("tools/shots/ice_9_final.png")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=55)
    args = ap.parse_args()
    sink = []
    ws = await websockets.connect(ws_url(), max_size=None, open_timeout=20)
    await ws.send(json.dumps({"id": 0, "method": "Runtime.enable"}))
    await ws.send(json.dumps({"id": 1, "method": "Log.enable"}))
    await asyncio.gather(play(), watch(ws, args.seconds, sink))
    print("--- %d lineas capturadas ---" % len(sink))
    open("tools/shots/ice_console.txt", "w", encoding="utf-8").write("\n".join(sink))


asyncio.run(main())
