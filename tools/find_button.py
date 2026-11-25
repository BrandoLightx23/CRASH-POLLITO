"""Localiza el texto crema de los carteles del menu en una captura del dispositivo.

El escenario Ruffle ocupa x 543..1893, y 0..1080 en una captura 2436x1080
(escenario 750x600 escalado 1.8). Imprime coordenadas de dispositivo del
centro del texto de cada cartel.
"""
import sys

import numpy as np
from PIL import Image

GAME_X0, GAME_Y0, SCALE = 543, 0, 1.8


def bbox_of(mask, y0, x0):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return (int(xs.min()) + x0, int(ys.min()) + y0,
            int(xs.max()) + x0, int(ys.max()) + y0)


def main(path):
    img = Image.open(path).convert("RGB")
    a = np.array(img).astype(int)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]

    # Texto de los carteles: crema calido (las nubes son casi blancas, b alto)
    cream = (r > 230) & (g > 205) & (b > 140) & (b < 225) & (r - b > 40)

    for label, y0, y1 in (("JUGAR", 640, 860), ("INSTRUCCIONES", 860, 1000)):
        sub = cream[y0:y1, GAME_X0:1900]
        box = bbox_of(sub, y0, GAME_X0)
        if not box:
            print("%s: sin texto" % label)
            continue
        cx = (box[0] + box[2]) // 2
        cy = (box[1] + box[3]) // 2
        sx = (cx - GAME_X0) / SCALE
        sy = (cy - GAME_Y0) / SCALE
        print("%s texto x %d..%d y %d..%d -> centro dispositivo (%d,%d) = escenario (%.0f,%.0f)"
              % (label, box[0], box[2], box[1], box[3], cx, cy, sx, sy))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tools/shots/baseline.png")
