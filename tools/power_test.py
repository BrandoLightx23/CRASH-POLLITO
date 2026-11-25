"""Juega solo y captura en vivo los eventos de especial/poder por CDP."""
import asyncio, json, random, subprocess, sys, time, urllib.request, websockets

PKG = "com.qcreativo.crashpollito"; PORT = 9222
KEYS = ("especial", "ESPECIAL")

def sh(*a): return subprocess.run(["adb"] + list(a), capture_output=True, text=True)

def forward():
    pid = None
    for line in sh("shell", "ps", "-A").stdout.splitlines():
        if PKG in line: pid = line.split()[1]; break
    sh("forward", "--remove-all")
    if pid: sh("forward", "tcp:9222", "localabstract:webview_devtools_remote_%s" % pid)

def ws_url():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % PORT, timeout=10) as r:
        for t in json.load(r):
            if t.get("type") == "page": return t["webSocketDebuggerUrl"]
    raise SystemExit("no page")

async def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 80.0
    forward()
    ws = await websockets.connect(ws_url(), max_size=None, open_timeout=20)
    await ws.send(json.dumps({"id": 0, "method": "Runtime.enable"}))
    await ws.send(json.dumps({"id": 1, "method": "Log.enable"}))
    t0 = time.time(); hits = []

    async def taps():
        rnd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 5)
        while time.time() - t0 < secs:
            sh("shell", "input", "tap",
               str(rnd.choice([700, 900, 1100, 1300, 1500, 1700])),
               str(rnd.choice([350, 480, 620, 760])))
            await asyncio.sleep(1.4)

    async def listen():
        while time.time() - t0 < secs:
            try: raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError: continue
            m = json.loads(raw)
            if m.get("method") != "Runtime.consoleAPICalled": continue
            txt = " ".join(str(a.get("value", "")) for a in m["params"].get("args", []))
            if any(k in txt for k in KEYS):
                hits.append(txt.replace("color:", "|").split("|")[0].strip())
                print("  [%5.1fs] %s" % (time.time() - t0, hits[-1][:150]), flush=True)

    await asyncio.gather(taps(), listen())
    print("--- %d eventos ---" % len(hits))

asyncio.run(main())
