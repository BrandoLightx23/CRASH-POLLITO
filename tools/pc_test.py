"""Experimento en PC: mismos SWF, mismo Ruffle, raton real via CDP.

Sirve assets/www con http.server, abre Chrome (headless) y hace clic en JUGAR
para comprobar si el menu responde. Mide tambien audio y eventos DOM.

Uso:
  python tools/pc_test.py                     # origen http://127.0.0.1:8808
  python tools/pc_test.py --host www.qcreativo.com
"""
import argparse
import asyncio
import base64
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import websockets

WWW = os.path.join("android", "app", "src", "main", "assets", "www")
HTTP_PORT = 8808
CDP_PORT = 9333
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
STAGE_POINT = (365, 449)  # centro del cartel JUGAR en coordenadas de escenario


def wait_port(port, timeout=25):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            s = socket.create_connection(("127.0.0.1", port), 0.5)
            s.close()
            return True
        except OSError:
            time.sleep(0.2)
    return False


def page_ws():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=10) as r:
        for t in json.load(r):
            if t.get("type") == "page":
                return t["webSocketDebuggerUrl"]
    raise SystemExit("no page target")


class Session:
    def __init__(self, ws):
        self.ws = ws
        self.n = 0

    async def call(self, method, params=None):
        self.n += 1
        mid = self.n
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == mid:
                if msg.get("error"):
                    print("  CDP error", method, msg["error"])
                    return {}
                return msg.get("result", {})

    async def js(self, expr):
        res = await self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                                   "awaitPromise": True, "userGesture": True})
        if "exceptionDetails" in res:
            return "EXC: " + str(res["exceptionDetails"].get("exception", {}).get("description"))
        return res.get("result", {}).get("value")

    async def shot(self, path):
        res = await self.call("Page.captureScreenshot", {"format": "png"})
        if "data" in res:
            open(path, "wb").write(base64.b64decode(res["data"]))

    async def click(self, x, y):
        for t in ("mouseMoved", "mousePressed", "mouseReleased"):
            await self.call("Input.dispatchMouseEvent", {
                "type": t, "x": x, "y": y, "button": "left", "clickCount": 1,
                "pointerType": "mouse"})


async def run(url, outdir, wait):
    async with websockets.connect(page_ws(), max_size=None, open_timeout=30) as ws:
        s = Session(ws)
        await s.call("Page.enable")
        await s.call("Runtime.enable")
        await s.call("Emulation.setDeviceMetricsOverride", {
            "width": 1280, "height": 720, "deviceScaleFactor": 1, "mobile": False})
        probe = open("tools/probe.js", encoding="utf-8").read()
        await s.call("Page.addScriptToEvaluateOnNewDocument", {"source": probe})
        await s.call("Page.navigate", {"url": url})
        print("cargando", url)
        time.sleep(wait)

        info = await s.js("""(function(){
          var p=document.getElementById('ruffle');
          var r=p&&p.ruffle?p.ruffle():null;
          var c=p&&p.shadowRoot&&p.shadowRoot.querySelector('canvas');
          var rect=c?c.getBoundingClientRect():null;
          return JSON.stringify({hasPlayer:!!p, ready:r?r.readyState:null,
            meta:r?r.metadata:null, rect:rect?[rect.x,rect.y,rect.width,rect.height]:null});
        })()""")
        print("estado:", info)

        geo = json.loads(await s.js("""(function(){
          var p=document.getElementById('ruffle');
          var c=p&&p.shadowRoot&&p.shadowRoot.querySelector('canvas');
          var b=c.getBoundingClientRect();
          var scale=Math.min(b.width/750,b.height/600);
          var ox=b.x+(b.width-750*scale)/2, oy=b.y+(b.height-600*scale)/2;
          return JSON.stringify({x:ox+%d*scale, y:oy+%d*scale, scale:scale, ox:ox, oy:oy});
        })()""" % STAGE_POINT))
        print("punto de clic:", geo)

        await s.shot(os.path.join(outdir, "pc_before.png"))
        print("audio antes:", await s.js("JSON.stringify(window.__audioSummary?window.__audioSummary():null)"))
        await s.click(geo["x"], geo["y"])
        time.sleep(3.5)
        await s.shot(os.path.join(outdir, "pc_after.png"))
        print("eventos:", await s.js("JSON.stringify(window.__evSummary?window.__evSummary():null)"))
        print("audio despues:", await s.js("JSON.stringify(window.__audioSummary?window.__audioSummary():null)"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--wait", type=float, default=9)
    ap.add_argument("--outdir", default="tools/shots")
    args = ap.parse_args()

    server = subprocess.Popen([sys.executable, "-m", "http.server", str(HTTP_PORT),
                               "--bind", "127.0.0.1", "--directory", WWW],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    chrome = subprocess.Popen([
        CHROME, "--headless=new", "--no-sandbox", "--disable-gpu-sandbox",
        "--use-gl=swiftshader", "--enable-unsafe-swiftshader",
        "--remote-debugging-port=%d" % CDP_PORT,
        "--host-resolver-rules=MAP www.qcreativo.com 127.0.0.1",
        "--window-size=1280,720", "--user-data-dir=tools/chrome-profile",
        "--autoplay-policy=no-user-gesture-required", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_port(CDP_PORT):
            raise SystemExit("chrome no arranco")
        if not wait_port(HTTP_PORT):
            raise SystemExit("servidor no arranco")
        url = "http://%s:%d/index.html" % (args.host, HTTP_PORT)
        asyncio.run(run(url, args.outdir, args.wait))
    finally:
        chrome.terminate()
        server.terminate()


if __name__ == "__main__":
    main()
