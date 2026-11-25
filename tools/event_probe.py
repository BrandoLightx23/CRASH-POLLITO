"""Sonda de eventos: comprueba si los clicks llegan a la pagina y a Ruffle."""
import asyncio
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
        rect = await cdp.eval("""(function(){
            var c=document.querySelector('canvas');
            if(!c){var p=document.querySelector('ruffle-player');
                if(p&&p.shadowRoot)c=p.shadowRoot.querySelector('canvas');}
            if(!c)return null;
            var r=c.getBoundingClientRect();
            return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height});})()""")
        if not rect:
            print("no hay canvas todavia", flush=True)
            print("players:", await cdp.eval("document.querySelectorAll('ruffle-player').length"), flush=True)
            await asyncio.sleep(5)
            rect = await cdp.eval("""(function(){var c=document.querySelector('canvas');
                if(!c)return null;var r=c.getBoundingClientRect();
                return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height});})()""")
        info = json.loads(rect)
        scale = min(info["w"] / 750.0, info["h"] / 600.0)
        offx = info["x"] + (info["w"] - 750 * scale) / 2
        offy = info["y"] + (info["h"] - 600 * scale) / 2
        x = offx + 375 * scale
        y = offy + 418 * scale
        print("canvas:", info, "-> click en", round(x, 1), round(y, 1), flush=True)
        await cdp.click(x, y)
        await asyncio.sleep(2)
        print("eventos DOM:", await cdp.eval("JSON.stringify(window.__ev||null)"), flush=True)
        print("swfTrace:", await cdp.eval("JSON.stringify(window.__swfTrace||null)"), flush=True)
        print("players:", await cdp.eval(
            "document.querySelectorAll('ruffle-player').length + ' / canvas:' + document.querySelectorAll('canvas').length"),
            flush=True)
        # Where exactly is the canvas? any overlay?
        print("elementos sobre el canvas:", await cdp.eval("""(function(){
            var c=document.querySelector('canvas'); var r=c.getBoundingClientRect();
            var e=document.elementFromPoint(r.x+r.width/2, r.y+r.height/2);
            return e ? (e.tagName+' '+(e.id||'')+' '+(e.className||'')) : 'null';})()"""), flush=True)
    finally:
        ch.terminate()
        srv.terminate()


asyncio.run(main())
