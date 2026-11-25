"""Barrido de coordenadas: busca la zona del boton JUGAR que responde."""
import asyncio
import hashlib
import json
import os
import sys

import websockets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desktop_test as D


async def main():
    www = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                        "android", "app", "src", "main", "assets", "www"))
    srv = D.start_server(www)
    ch = D.start_chrome()
    try:
        ws = await websockets.connect(D.ws_url(), max_size=None, open_timeout=30)
        cdp = D.CDP(ws)
        asyncio.create_task(cdp.pump())
        await cdp.send("Runtime.enable")
        await cdp.send("Log.enable")
        await cdp.send("Page.enable")
        await asyncio.sleep(12)
        rect = await cdp.eval("""(function(){var c=document.querySelector('canvas');
            if(!c){var p=document.querySelector('ruffle-player');
                if(p&&p.shadowRoot)c=p.shadowRoot.querySelector('canvas');}
            if(!c)return null;var r=c.getBoundingClientRect();
            return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height});})()""")
        info = json.loads(rect)
        scale = min(info["w"] / 750.0, info["h"] / 600.0)
        offx = info["x"] + (info["w"] - 750 * scale) / 2
        offy = info["y"] + (info["h"] - 600 * scale) / 2

        import base64
        async def snap():
            r = await cdp.send("Page.captureScreenshot", {"format": "png"})
            return hashlib.md5(base64.b64decode(r["data"])).hexdigest()

        base = await snap()
        print("hash inicial:", base, flush=True)
        for gy in range(380, 470, 15):
            for gx in range(300, 460, 20):
                x = offx + gx * scale
                y = offy + gy * scale
                await cdp.click(x, y)
                await asyncio.sleep(0.25)
                h = await snap()
                if h != base:
                    print("CAMBIO en juego (%d,%d) -> canvas (%.0f,%.0f)" % (gx, gy, x, y), flush=True)
                    base = h
                    break
    finally:
        ch.terminate()
        srv.terminate()


asyncio.run(main())
