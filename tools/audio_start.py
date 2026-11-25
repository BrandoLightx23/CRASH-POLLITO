"""Comprueba si los sonidos en bucle cesan al empezar la partida (flecha amarilla).

    python tools/audio_start.py [escenario]

Fase A: carga el escenario y mide 8 s de sonido (estado "esperando tocar la flecha").
Fase B: toca la flecha / al pollito y mide 14 s mas.
Compara el ritmo de sonidos y guarda capturas para ver los metros.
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

HOOK = """
(function(){
  if (window.__audioHooked) return 'ya';
  window.__audioHooked = true;
  window.__sounds = []; window.__sndIdx = 0;
  var proto = AudioBufferSourceNode.prototype;
  var orig = proto.start;
  proto.start = function(){
    try {
      window.__sounds.push({ t: Math.round(performance.now()),
        d: this.buffer ? Math.round(this.buffer.duration * 1000) : -1 });
    } catch(e) {}
    return orig.apply(this, arguments);
  };
  window.__dumpSounds = function(){
    var n = window.__sounds.slice(window.__sndIdx);
    window.__sndIdx = window.__sounds.length;
    return JSON.stringify(n);
  };
  return 'ok';
})()
"""

TAP_ESCENARIO = {"onice": (1677, 479), "jaloguin": (1268, 479), "medieval": (1281, 837),
                 "clasico": (815, 399)}

# candidatos para la flecha amarilla "toca para jugar" (pantalla 2436x1080)
TAPS_FLECHA = [(652, 797), (660, 760), (700, 800), (780, 790), (620, 820)]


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


class CDP:
    def __init__(self, ws):
        self.ws = ws
        self.id = 0
        self.pending = {}
        self.events = asyncio.Queue()

    async def pump(self):
        async for raw in self.ws:
            m = json.loads(raw)
            if "id" in m and m["id"] in self.pending:
                self.pending.pop(m["id"]).set_result(m)
            elif "method" in m:
                await self.events.put(m)

    async def send(self, method, params=None):
        self.id += 1
        mid = self.id
        fut = asyncio.get_event_loop().create_future()
        self.pending[mid] = fut
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        return await asyncio.wait_for(fut, timeout=30)

    async def eval(self, expr):
        r = await self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        res = r.get("result", {})
        if "exceptionDetails" in res:
            return "EXC: " + str(res["exceptionDetails"].get("text"))
        return res.get("result", {}).get("value")


async def main():
    esc = sys.argv[1] if len(sys.argv) > 1 else "onice"
    sh("shell", "am", "force-stop", PKG)
    sh("shell", "am", "start", "-n", PKG + "/.MainActivity")
    await asyncio.sleep(9)
    forward()
    ws = await websockets.connect(ws_url(), max_size=None, open_timeout=20)
    cdp = CDP(ws)
    asyncio.create_task(cdp.pump())
    await cdp.send("Runtime.enable")
    print("hook:", await cdp.eval(HOOK), flush=True)
    await asyncio.sleep(2)
    sh("shell", "input", "tap", "1200", "809")          # boton JUGAR
    await asyncio.sleep(7)
    shot("tools/shots/start_selector.png")
    sh("shell", "input", "tap", str(TAP_ESCENARIO[esc][0]), str(TAP_ESCENARIO[esc][1]))
    await asyncio.sleep(6)
    shot("tools/shots/start_%s_antes.png" % esc)

    faseA = []
    t0 = time.time()
    for i in range(4):
        await asyncio.sleep(2)
        d = await cdp.eval("window.__dumpSounds()")
        faseA += json.loads(d) if d and d != "[]" else []
    print("FASE A (sin empezar): %d sonidos en %.0fs" % (len(faseA), time.time() - t0), flush=True)

    for (x, y) in TAPS_FLECHA:
        sh("shell", "input", "tap", str(x), str(y))
        await asyncio.sleep(1.2)
    shot("tools/shots/start_%s_tocada.png" % esc)

    faseB = []
    t1 = time.time()
    for i in range(7):
        await asyncio.sleep(2)
        d = await cdp.eval("window.__dumpSounds()")
        faseB += json.loads(d) if d and d != "[]" else []
    shot("tools/shots/start_%s_despues.png" % esc)
    print("FASE B (tras tocar): %d sonidos en %.0fs" % (len(faseB), time.time() - t1), flush=True)


asyncio.run(main())
