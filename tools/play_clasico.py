"""Abre el escenario clasico en el dispositivo y captura consola + capturas.

    python tools/play_clasico.py [segundos]
"""
import asyncio
import json
import subprocess
import sys
import time
import urllib.request

import websockets

PKG = "com.qcreativo.crashpollito"
PORT = 9222
IGNORE = ("symphonia", "mpa:", "audio", "[log:warn]", "[log:verbose]", "Unknown tag code")


def sh(*a):
    return subprocess.run(["adb"] + list(a), capture_output=True, text=True)


def shot(p):
    with open(p, "wb") as f:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=f, check=True)


def forward():
    pid = None
    for l in sh("shell", "ps", "-A").stdout.splitlines():
        if PKG in l:
            pid = l.split()[1]
            break
    sh("forward", "--remove-all")
    if pid:
        sh("forward", "tcp:9222", "localabstract:webview_devtools_remote_%s" % pid)


def ws_url():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % PORT, timeout=10) as r:
        for t in json.load(r):
            if t.get("type") == "page":
                return t["webSocketDebuggerUrl"]
    raise SystemExit("no page")


async def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
    sh("shell", "am", "force-stop", PKG)
    sh("shell", "am", "start", "-n", PKG + "/.MainActivity")
    await asyncio.sleep(11)
    forward()
    ws = await websockets.connect(ws_url(), max_size=None, open_timeout=20)
    await ws.send(json.dumps({"id": 0, "method": "Runtime.enable"}))
    await ws.send(json.dumps({"id": 1, "method": "Log.enable"}))
    t0 = time.time()
    lineas = []

    async def pasos():
        await asyncio.sleep(0.5)
        sh("shell", "input", "tap", "1200", "809")
        await asyncio.sleep(3.0)
        shot("tools/shots/cl0_selector.png")
        sh("shell", "input", "tap", "866", "479")
        for i in range(int(secs / 3)):
            await asyncio.sleep(3.0)
            shot("tools/shots/cl_%02d.png" % i)

    async def escuchar():
        while time.time() - t0 < secs:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            m = json.loads(raw)
            meth = m.get("method")
            texto = None
            if meth == "Runtime.consoleAPICalled":
                p = m["params"]
                texto = "[%s] %s" % (p.get("type"), " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", [])))
            elif meth == "Runtime.exceptionThrown":
                d = m["params"].get("exceptionDetails", {})
                texto = "[EXCEPTION] %s | %s" % (d.get("text"), d.get("exception", {}).get("description", ""))
            elif meth == "Log.entryAdded":
                e = m["params"]["entry"]
                texto = "[log:%s] %s" % (e.get("level"), e.get("text"))
            if texto and not any(k in texto for k in IGNORE):
                lineas.append(texto)
                print(texto.replace("color:", "|").split("|")[0].strip()[:190], flush=True)

    await asyncio.gather(pasos(), escuchar())
    print("--- %d lineas ---" % len(lineas))
    open("tools/shots/clasico_console.txt", "w", encoding="utf-8").write("\n".join(lineas))


asyncio.run(main())
