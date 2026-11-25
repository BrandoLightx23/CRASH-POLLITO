"""Driver de diagnostico: inyecta la sonda, recarga, toca y reporta.

Ejemplos:
  python tools/diag.py --wait 12
  python tools/diag.py --wait 12 --tap 1151,780 --tapwait 4 --shot tools/shots/tap1.png
  python tools/diag.py --report-only
"""
import argparse
import asyncio
import base64
import json
import subprocess
import time
import urllib.request

import websockets

PORT = 9222
URL = "https://appassets.androidplatform.net/assets/www/index.html"


def ws_url():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % PORT, timeout=10) as r:
        for t in json.load(r):
            if t.get("type") == "page":
                return t["webSocketDebuggerUrl"]
    raise SystemExit("no page target")


def adb(*args):
    return subprocess.run(["adb"] + list(args), capture_output=True, text=True)


class Session:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0

    async def call(self, method, params=None):
        self.next_id += 1
        mid = self.next_id
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == mid:
                if msg.get("error"):
                    return {"__error__": msg["error"]}
                return msg.get("result", {})

    async def js(self, expr):
        res = await self.call("Runtime.evaluate", {
            "expression": expr, "returnByValue": True, "awaitPromise": True,
            "userGesture": True})
        if "__error__" in res:
            return {"error": res["__error__"]}
        if "exceptionDetails" in res:
            return {"exception": res["exceptionDetails"].get("text"),
                    "desc": res["exceptionDetails"].get("exception", {}).get("description")}
        return res.get("result", {}).get("value")

    async def shot(self, path):
        res = await self.call("Page.captureScreenshot", {"format": "png"})
        if "data" in res:
            open(path, "wb").write(base64.b64decode(res["data"]))
            print("  captura -> %s" % path)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=float, default=10)
    ap.add_argument("--tap")
    ap.add_argument("--tapwait", type=float, default=4)
    ap.add_argument("--shot")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--no-inject", action="store_true")
    ap.add_argument("--eval")
    args = ap.parse_args()

    async with websockets.connect(ws_url(), max_size=None, open_timeout=20) as ws:
        s = Session(ws)
        if not args.report_only:
            if not args.no_inject:
                src = open("tools/probe.js", encoding="utf-8").read()
                r = await s.call("Page.addScriptToEvaluateOnNewDocument", {"source": src})
                print("sonda registrada:", r)
            print("navegando a", URL)
            r = await s.call("Page.navigate", {"url": URL})
            print("navigate:", r)
            time.sleep(args.wait)

        if args.eval:
            print("eval:", json.dumps(await s.js(args.eval), ensure_ascii=False))

        print("--- AUDIO ---")
        print(json.dumps(await s.js("JSON.stringify(window.__audioSummary ? window.__audioSummary() : 'sin-sonda')"),
                         ensure_ascii=False))

        if args.tap:
            x, y = args.tap.split(",")
            print("tap en", x, y)
            adb("shell", "input", "tap", x, y)
            time.sleep(args.tapwait)

        print("--- EVENTOS ---")
        print(json.dumps(await s.js("JSON.stringify(window.__evSummary ? window.__evSummary() : 'sin-sonda')"),
                         ensure_ascii=False))
        print("--- AUDIO tras tap ---")
        print(json.dumps(await s.js("JSON.stringify(window.__audioSummary ? window.__audioSummary() : 'sin-sonda')"),
                         ensure_ascii=False))

        if args.shot:
            await s.shot(args.shot)


asyncio.run(main())
