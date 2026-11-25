"""Captura consola y errores AS3 de Ruffle mientras se juega el mundo de hielo.

Uso: python tools/console_watch.py [--seconds 60] [--no-play]
"""
import argparse
import asyncio
import json
import subprocess
import sys
import time
import urllib.request

import websockets

PKG = "com.qcreativo.crashpollito"
PORT = 9222


def sh(*a):
    return subprocess.run(["adb"] + list(a), capture_output=True, text=True)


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


def start_ice():
    sh("shell", "am", "force-stop", PKG)
    sh("shell", "am", "start", "-n", PKG + "/.MainActivity")
    time.sleep(11)
    forward()
    sh("shell", "input", "tap", "1200", "809")   # JUGAR
    time.sleep(2.5)
    sh("shell", "input", "tap", "1677", "479")   # escenario HIELO
    time.sleep(9)


async def drive(taps):
    for delay, x, y in taps:
        await asyncio.sleep(delay)
        sh("shell", "input", "tap", str(x), str(y))
        print("  [tap] %d,%d" % (x, y), flush=True)


async def watch(seconds):
    url = ws_url()
    end = time.time() + seconds
    async with websockets.connect(url, max_size=None, open_timeout=20) as ws:
        await ws.send(json.dumps({"id": 0, "method": "Runtime.enable"}))
        await ws.send(json.dumps({"id": 1, "method": "Log.enable"}))
        while time.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            msg = json.loads(raw)
            method = msg.get("method")
            if method == "Runtime.consoleAPICalled":
                p = msg["params"]
                parts = []
                for a in p.get("args", []):
                    parts.append(a.get("value") if "value" in a else a.get("description", a.get("type", "")))
                print("[%s] %s" % (p.get("type"), " ".join(str(x) for x in parts)), flush=True)
            elif method == "Runtime.exceptionThrown":
                d = msg["params"].get("exceptionDetails", {})
                exc = d.get("exception", {})
                print("[EXCEPTION] %s | %s" % (d.get("text"), exc.get("description", "")), flush=True)
            elif method == "Log.entryAdded":
                e = msg["params"]["entry"]
                print("[log:%s] %s" % (e.get("level"), e.get("text")), flush=True)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=55)
    ap.add_argument("--no-play", action="store_true")
    args = ap.parse_args()

    start_ice()
    # secuencia: cerrar cartel, fijar angulo, cargar fuerza, lanzar, luego toques en vuelo
    taps = []
    if not args.no_play:
        taps = [(0.5, 1100, 500), (1.0, 1100, 500), (1.2, 1100, 500), (1.2, 1100, 500)]
        t = 0.8
        for _ in range(14):
            taps.append((t, 1100, 500))
    await asyncio.gather(drive(taps), watch(args.seconds))


if __name__ == "__main__":
    asyncio.run(main())
