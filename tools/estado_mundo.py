"""Traza el estado interno del mundo en Ruffle: distancia, umbral de sonido,
oyentes ENTER_FRAME y frames de los clips de poder tras la carga.

Sirve para distinguir si un especial se dispara solo al cargar el mundo
(`comienzaEspecial()` deja un oyente extra en `nave` y anima los clips) o si el
mundo queda limpio.

    python tools/estado_mundo.py [mundo] [parcheado|original ...]
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import poder_test as P


async def main():
    mundo = sys.argv[1] if len(sys.argv) > 1 else "c16.01"
    variantes = sys.argv[2:] or ["parcheado", "original"]
    for variante in variantes:
        folder = P.preparar(variante, mundo, poderes="carga")
        lineas = await P.ejecutar(folder, segundos=14.0)
        print("=" * 72)
        print("[%s / %s]" % (variante, mundo))
        for l in lineas:
            if "TEST_" in l:
                print("   " + l[l.find("TEST_"):][:170])


asyncio.run(main())
