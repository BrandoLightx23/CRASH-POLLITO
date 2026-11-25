"""Evalua una expresion JS en el WebView via CDP.

Uso:
  python tools/cdp_eval.py "JSON.stringify(window.location.href)"
  python tools/cdp_eval.py --file expr.js
  python tools/cdp_eval.py --reload            # recarga la pagina
  python tools/cdp_eval.py --cdp Page.reload '{"ignoreCache":true}'
  python tools/cdp_eval.py --cdp Page.addScriptToEvaluateOnNewDocument @params.json
"""
import json
import sys
import urllib.request

import websockets

PORT = 9222


def ws_url():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % PORT, timeout=10) as r:
        targets = json.load(r)
    for t in targets:
        if t.get("type") == "page":
            return t["webSocketDebuggerUrl"]
    raise SystemExit("no page target")


def main():
    import asyncio

    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)

    async def run():
        async with websockets.connect(ws_url(), max_size=None, open_timeout=20) as ws:
            if args[0] == "--reload":
                await ws.send(json.dumps({"id": 1, "method": "Page.reload",
                                          "params": {"ignoreCache": True}}))
            elif args[0] == "--cdp":
                params = {}
                if len(args) > 2 and args[2].startswith("@"):
                    params = json.load(open(args[2][1:], "r", encoding="utf-8"))
                await ws.send(json.dumps({"id": 1, "method": args[1],
                                          "params": params}))
            else:
                if args[0] == "--file":
                    expr = open(args[1], "r", encoding="utf-8").read()
                else:
                    expr = args[0]
                await ws.send(json.dumps({
                    "id": 1,
                    "method": "Runtime.evaluate",
                    "params": {"expression": expr, "returnByValue": True,
                               "awaitPromise": True, "userGesture": True},
                }))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == 1:
                    res = msg.get("result", {})
                    if msg.get("error"):
                        print("ERROR:", json.dumps(msg["error"])[:2000])
                        return
                    if "exceptionDetails" in res:
                        print("EXCEPTION:", json.dumps(res["exceptionDetails"],
                                                       ensure_ascii=False)[:3000])
                        return
                    value = res.get("result", {}).get("value")
                    print(json.dumps(value, ensure_ascii=False, indent=2)
                          if not isinstance(value, str) else value)
                    return

    asyncio.run(run())


if __name__ == "__main__":
    main()
