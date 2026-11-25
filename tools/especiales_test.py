"""Comprueba en Ruffle el estado de los especiales de cada mundo.

Para cada mundo, con los assets de `assets/www`:

  * frames de los clips despues de cargar el mundo (deben ser 1: nacen parados,
    sin auto-reproducirse y sin disparar su frame 2 con root nulo);
  * el array que baraja la fabrica (el `trace` de la fabrica al arrancar debe
    traer los 6 indices, todos distintos).

    python tools/especiales_test.py [mundo ...]
"""
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import poder_test as P

ARRAY_RE = re.compile(r"\b\d+(,\d+){3,}\b")


async def main():
    mundos = sys.argv[1:] or list(P.MUNDOS)
    for mundo in mundos:
        folder = P.preparar("parcheado", mundo, poderes="carga")
        lineas = await P.ejecutar(folder, segundos=16.0)
        print("=" * 74)
        print("[%s]" % mundo)
        frames = []
        for l in lineas:
            s = l.strip()
            if "TEST_" in s:
                s = s[s.find("TEST_"):]
                print("   " + s[:180])
                if "_F1_" in s:
                    frames.append(s)
            elif "[SWF]" in s or ARRAY_RE.search(s):
                print("   traza: " + s[-120:])


asyncio.run(main())
