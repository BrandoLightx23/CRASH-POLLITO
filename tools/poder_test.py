"""Banco de pruebas de poderes: ejecuta el harness AS3 en Ruffle web.

Para cada mundo (c16.01, c26.05, c36.07, c46.08) compara la version parcheada
con la original y comprueba si los clips de poder avanzan del frame 1 al frame
disparador:

    - con el parche (sin stop() en el frame 1) el clip avanza  -> F1 = 2
    - sin el parche el clip se congela en el frame 1            -> F1 = 1

    python tools/poder_test.py [parcheado|original|ambos]
"""
import asyncio
import os
import shutil
import subprocess
import sys
import time

import websockets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desktop_test as D

PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(PROYECTO, "android", "app", "src", "main", "assets", "www")
CONTENIDO = os.path.join(PROYECTO, "CONTENIDO")
TMP = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "opencode", "poder_test")

MUNDOS = {
    "c16.01": "arcoiris,convertible,ovni,turbina",
    "c26.05": "brujos,exorcista,fantasmas,jinete,kiss,vampiros",
    "c36.07": "bola,ice,motonieve,pinguinos,santa,zodiaco",
    "c46.08": "anillo,batalla,davinci,dragon,gargolas,princesa",
}

PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Test poderes</title>
<style>html,body{margin:0;background:#000;overflow:hidden}ruffle-player{display:block;width:100vw;height:100vh}</style>
<script src="ruffle/ruffle.js"></script>
</head><body>
<div id="container"></div>
<script>
  window.RufflePlayer = window.RufflePlayer || {};
  window.RufflePlayer.config = { autoplay:"on", unmuteOverlay:"hidden", letterbox:"on",
    scale:"showAll", forceScale:true, quality:"high", backgroundColor:"#000a1a",
    splashScreen:false, contextMenu:"off", allowScriptAccess:true, allowNetworking:"all", logLevel:"info" };
  var ruffle = window.RufflePlayer.newest();
  var player = ruffle.createPlayer();
  player.id = "ruffle";
  player.style.width = "100%"; player.style.height = "100%";
  document.getElementById("container").appendChild(player);
  var instance = player.ruffle();
  instance.traceObserver = function (m) { console.log("[SWF] " + m); };
  window.__sounds = []; window.__sndIdx = 0;
  (function(){
    var proto = AudioBufferSourceNode.prototype;
    var orig = proto.start;
    proto.start = function(){
      try {
        window.__sounds.push({ t: Math.round(performance.now()),
          d: this.buffer ? Math.round(this.buffer.duration * 1000) : -1,
          sr: this.buffer ? this.buffer.sampleRate : 0,
          ch: this.buffer ? this.buffer.numberOfChannels : 0 });
      } catch(e) {}
      return orig.apply(this, arguments);
    };
  })();
  setInterval(function(){
    var nuevos = window.__sounds.slice(window.__sndIdx);
    if (nuevos.length) { window.__sndIdx = window.__sounds.length; console.log("[AUDIO] " + JSON.stringify(nuevos)); }
  }, 500);
  instance.load({ url: "test_poder.swf",
    parameters: { w:"__MUNDO__", p:"__PODERES__" } })
    .catch(function (e) { console.error("LOAD_ERR", String(e)); });
</script></body></html>
"""


def preparar(variante, mundo, poderes=None):
    """Crea una carpeta de pruebas con el SWF del mundo segun la variante."""
    folder = os.path.join(TMP, variante + "_" + mundo)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    shutil.copy(os.path.join(PROYECTO, "tools", "test_poder.swf"), os.path.join(folder, "test_poder.swf"))
    if variante == "parcheado":
        origen = os.path.join(ASSETS, mundo + ".swf")
    else:
        origen = os.path.join(CONTENIDO, mundo + ".swf")
    shutil.copy(origen, os.path.join(folder, mundo + ".swf"))
    shutil.copytree(os.path.join(ASSETS, "ruffle"), os.path.join(folder, "ruffle"))
    lista = MUNDOS[mundo] if poderes is None else poderes
    html = PAGE.replace("__MUNDO__", mundo + ".swf").replace("__PODERES__", lista)
    open(os.path.join(folder, "index.html"), "w", encoding="utf-8").write(html)
    return folder


async def ejecutar(folder, segundos=25.0):
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(D.PORT), "--bind", "127.0.0.1"],
                            cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    ch = D.start_chrome()
    lineas = []
    try:
        ws = await websockets.connect(D.ws_url(), max_size=None, open_timeout=30)
        cdp = D.CDP(ws)
        asyncio.create_task(cdp.pump())
        await cdp.send("Runtime.enable")
        await cdp.send("Log.enable")
        await cdp.send("Page.enable")
        fin = time.time() + segundos
        while time.time() < fin:
            try:
                m = await asyncio.wait_for(cdp.events.get(), timeout=2.0)
            except asyncio.TimeoutError:
                continue
            meth = m.get("method")
            texto = None
            if meth == "Runtime.consoleAPICalled":
                p = m["params"]
                texto = " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", []))
            elif meth == "Log.entryAdded":
                texto = m["params"]["entry"].get("text", "")
            elif meth == "Runtime.exceptionThrown":
                d = m["params"].get("exceptionDetails", {})
                texto = "[EXCEPTION] " + str(d.get("text"))
            if texto:
                lineas.append(texto)
    finally:
        ch.terminate()
        srv.terminate()
    return [l.replace("color:", "|").split("|")[0].strip() for l in lineas]


async def main():
    variantes = sys.argv[1:] or ["parcheado", "original"]
    if variantes == ["ambos"]:
        variantes = ["parcheado", "original"]
    resumen = {}
    for v in variantes:
        for mundo in MUNDOS:
            folder = preparar(v, mundo)
            lineas = await ejecutar(folder)
            traces = [l for l in lineas if "TEST_" in l]
            resumen[(v, mundo)] = traces
            f1 = [t for t in traces if "_F1_" in t]
            print("[%-9s] %-8s %s" % (v, mundo, " ".join(f1) if f1 else "SIN DATOS"), flush=True)
    print("=" * 72)
    for (v, mundo), traces in resumen.items():
        print("\n[%s / %s]" % (v, mundo))
        for t in traces:
            print("   ", t[:170])


if __name__ == "__main__":
    asyncio.run(main())
