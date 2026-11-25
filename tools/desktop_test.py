"""Prueba de escritorio (Chrome + Ruffle web) para validar los poderes parcheados.

Sirve los assets de android/app/src/main/assets/www (los mismos que se
empaquetan en el APK) y los carga en Chrome con depuracion remota para
reproducir el flujo: menu -> selector -> mundo -> pulsar para coger poderes.

    python tools/desktop_test.py [segundos] [carpeta_www]
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

import websockets

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 8765
CDP_PORT = 9222
PROFILE = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "opencode", "chrome_profile")

# Coordenadas del juego (750x600) que se usaban en el dispositivo.
TAP_MENU = (375, 418)
TAP_NIVEL = (640, 266)
TAP_JUEGO = (320, 278)


def start_server(folder):
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                            cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    return proc


def start_chrome():
    # limpiar solo las instancias del perfil de pruebas (no tocar el Chrome del usuario)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                    "Where-Object { $_.CommandLine -like '*%s*' } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" % PROFILE],
                   capture_output=True, text=True)
    time.sleep(1.0)
    shutil.rmtree(PROFILE, ignore_errors=True)
    args = [CHROME,
            "--headless=new",
            "--remote-debugging-port=%d" % CDP_PORT,
            "--user-data-dir=%s" % PROFILE,
            "--window-size=1280,720",
            "--autoplay-policy=no-user-gesture-required",
            "--enable-unsafe-swiftshader",
            "--no-first-run", "--no-default-browser-check",
            "--disable-features=Translate",
            "http://127.0.0.1:%d/index.html?diag=1" % PORT]
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ws_url():
    for _ in range(40):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=5) as r:
                for t in json.load(r):
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.5)
    raise SystemExit("no se encontro la pagina en Chrome")


class CDP(object):
    def __init__(self, ws):
        self.ws = ws
        self.id = 0
        self.pending = {}
        self.events = asyncio.Queue()

    async def pump(self):
        try:
            while True:
                raw = await self.ws.recv()
                msg = json.loads(raw)
                if "id" in msg and msg["id"] in self.pending:
                    fut = self.pending.pop(msg["id"])
                    fut.set_result(msg)
                else:
                    await self.events.put(msg)
        except Exception:
            pass

    async def send(self, method, params=None):
        self.id += 1
        fut = asyncio.get_event_loop().create_future()
        self.pending[self.id] = fut
        await self.ws.send(json.dumps({"id": self.id, "method": method, "params": params or {}}))
        msg = await asyncio.wait_for(fut, timeout=30)
        if "error" in msg:
            raise RuntimeError("%s -> %s" % (method, msg["error"]))
        return msg.get("result", {})

    async def eval(self, expr):
        r = await self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        return r.get("result", {}).get("value")

    async def click(self, x, y):
        # movimiento previo: algunos botones AS3 solo reaccionan tras MOUSE_OVER
        for mx, my in ((x - 30, y - 30), (x - 10, y - 10), (x, y)):
            await self.send("Input.dispatchMouseEvent",
                            {"type": "mouseMoved", "x": mx, "y": my, "buttons": 0})
            await asyncio.sleep(0.05)
        # raton: 'buttons' debe indicar el boton pulsado (por defecto CDP envia 0)
        await self.send("Input.dispatchMouseEvent",
                        {"type": "mousePressed", "x": x, "y": y, "button": "left",
                         "buttons": 1, "clickCount": 1, "pointerType": "mouse"})
        await asyncio.sleep(0.08)
        await self.send("Input.dispatchMouseEvent",
                        {"type": "mouseReleased", "x": x, "y": y, "button": "left",
                         "buttons": 0, "clickCount": 1, "pointerType": "mouse"})
        await asyncio.sleep(0.08)
        if os.environ.get("CP_TOUCH"):
            for typ in ("touchStart", "touchEnd"):
                await self.send("Input.dispatchTouchEvent",
                                {"type": typ, "touchPoints": [{"x": x, "y": y}]})
                await asyncio.sleep(0.08)

    async def shot(self, path):
        import base64
        r = await self.send("Page.captureScreenshot", {"format": "png"})
        data = base64.b64decode(r["data"])
        open(path, "wb").write(data)
        return path


async def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 70.0
    www = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "android", "app", "src", "main", "assets", "www")

    server = start_server(www)
    chrome = start_chrome()
    log = []
    try:
        ws = await websockets.connect(ws_url(), max_size=None, open_timeout=30)
        cdp = CDP(ws)
        pump = asyncio.create_task(cdp.pump())
        await cdp.send("Runtime.enable")
        await cdp.send("Log.enable")
        await cdp.send("Page.enable")

        async def watch():
            while True:
                m = await cdp.events.get()
                meth = m.get("method")
                text = None
                if meth == "Runtime.consoleAPICalled":
                    p = m["params"]
                    text = "[%s] %s" % (p.get("type"), " ".join(
                        str(a.get("value", a.get("description", ""))) for a in p.get("args", [])))
                elif meth == "Runtime.exceptionThrown":
                    d = m["params"].get("exceptionDetails", {})
                    text = "[EXCEPTION] %s | %s" % (d.get("text"), d.get("exception", {}).get("description", ""))
                elif meth == "Log.entryAdded":
                    e = m["params"]["entry"]
                    text = "[log:%s] %s" % (e.get("level"), e.get("text"))
                if text:
                    log.append(text)
                    print(text[:220], flush=True)

        watcher = asyncio.create_task(watch())
        await asyncio.sleep(12)          # carga del menu

        rect = await cdp.eval("""(function(){
            var c=document.querySelector('canvas');
            if(!c){var p=document.querySelector('ruffle-player');
                if(p&&p.shadowRoot)c=p.shadowRoot.querySelector('canvas');}
            if(!c)return null;
            var r=c.getBoundingClientRect();
            return JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height});
        })()""")
        print("canvas:", rect, flush=True)
        info = json.loads(rect) if rect else {"x": 0, "y": 0, "w": 1280, "h": 720}
        scale = min(info["w"] / 750.0, info["h"] / 600.0)
        offx = info["x"] + (info["w"] - 750 * scale) / 2.0
        offy = info["y"] + (info["h"] - 600 * scale) / 2.0

        def pos(gx, gy):
            return offx + gx * scale, offy + gy * scale

        t0 = time.time()
        shots = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
        os.makedirs(shots, exist_ok=True)
        await cdp.shot(os.path.join(shots, "d0_menu.png"))
        print("-> menu", TAP_MENU, flush=True)
        x, y = pos(*TAP_MENU)
        await cdp.click(x, y)
        await asyncio.sleep(3.5)
        await cdp.shot(os.path.join(shots, "d1_selector.png"))
        print("-> nivel", TAP_NIVEL, flush=True)
        x, y = pos(*TAP_NIVEL)
        await cdp.click(x, y)
        await asyncio.sleep(4)
        await cdp.shot(os.path.join(shots, "d2_after_nivel.png"))
        await asyncio.sleep(9)
        await cdp.shot(os.path.join(shots, "d3_world.png"))
        i = 0
        while time.time() - t0 < secs:
            x, y = pos(*TAP_JUEGO)
            await cdp.click(x, y)
            await asyncio.sleep(0.8)
            i += 1
            if i % 8 == 0:
                await cdp.shot(os.path.join(shots, "d4_play_%02d.png" % i))
        await asyncio.sleep(2)
        await cdp.shot(os.path.join(shots, "d5_final.png"))
        watcher.cancel()
    finally:
        try:
            chrome.terminate()
        except Exception:
            pass
        server.terminate()

    especial = [l for l in log if "especial" in l.lower()]
    errores = [l for l in log if "1009" in l or "EXCEPTION" in l]
    print("=" * 70)
    print("lineas de consola: %d" % len(log))
    print("eventos 'especial': %d" % len(especial))
    for l in especial[:10]:
        print("   ", l[:160])
    print("errores (#1009 / excepciones): %d" % len(errores))
    for l in errores[:10]:
        print("   ", l[:160])
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "desktop_console.txt")
    open(out, "w", encoding="utf-8").write("\n".join(log))
    print("consola guardada en", out)


if __name__ == "__main__":
    asyncio.run(main())
