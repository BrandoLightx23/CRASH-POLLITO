"""Prueba de entrada tactil: localiza los carteles por color y toca su centro.

Captura -> detecta carteles de madera dorada -> toca -> compara pixeles.
Incluye un control (dos capturas sin tocar) para descartar capturas cacheadas.

Uso: python tools/tap_test.py [--only 0]
"""
import subprocess
import sys
import time

import numpy as np
from PIL import Image


def shot(path):
    with open(path, "wb") as f:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=f, check=True)
    return np.array(Image.open(path).convert("RGB")).astype(int)


def gold_boxes(a):
    """Carteles de madera: dorado/marron calido, en la mitad inferior."""
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    mask = (r > 135) & (r < 215) & (g > 100) & (g < 175) & (b < 95) & (r > g + 20) & (g > b + 25)
    mask[:560, :] = False
    mask[:, :700] = False
    mask[:, 1800:] = False

    rows = mask.sum(axis=1)
    bands, start, prev = [], None, None
    for i, v in enumerate(rows):
        if v > 60:
            if start is None:
                start = i
            prev = i
        elif start is not None:
            if prev - start >= 12:
                bands.append((start, prev))
            start = None
    if start is not None and prev - start >= 12:
        bands.append((start, prev))

    boxes = []
    for y0, y1 in bands:
        sub = mask[y0:y1 + 1, :]
        xs = np.nonzero(sub.any(axis=0))[0]
        if len(xs) < 50:
            continue
        # puede haber varios carteles en la misma banda: separar por huecos
        gaps = np.nonzero(np.diff(xs) > 40)[0]
        chunks = np.split(xs, gaps + 1) if len(gaps) else [xs]
        for ch in chunks:
            if len(ch) < 40:
                continue
            boxes.append((int(ch.min()), int(y0), int(ch.max()), int(y1)))
    boxes.sort(key=lambda b: b[1])
    return boxes


def diff(a, b):
    d = np.abs(a - b).sum(axis=2)
    n = int((d > 30).sum())
    if n == 0:
        return 0, None
    ys, xs = np.nonzero(d > 30)
    return n, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def main():
    only = None
    if "--only" in sys.argv:
        only = int(sys.argv[sys.argv.index("--only") + 1])

    base = shot("tools/shots/tap_base.png")
    time.sleep(2.5)
    ctrl = shot("tools/shots/tap_ctrl.png")
    n, box = diff(base, ctrl)
    print("control (sin tocar, 2.5s): %d px distintos %s" % (n, box))

    boxes = gold_boxes(base)
    print("carteles detectados: %d" % len(boxes))
    for i, bx in enumerate(boxes):
        print("  [%d] x %d..%d y %d..%d  centro=(%d,%d)"
              % (i, bx[0], bx[2], bx[1], bx[3], (bx[0] + bx[2]) // 2, (bx[1] + bx[3]) // 2))

    targets = boxes if only is None else [boxes[only]] if only < len(boxes) else []
    for i, bx in enumerate(targets):
        cx, cy = (bx[0] + bx[2]) // 2, (bx[1] + bx[3]) // 2
        print("tocando centro (%d,%d) ..." % (cx, cy))
        subprocess.run(["adb", "shell", "input", "tap", str(cx), str(cy)], check=True)
        time.sleep(3.0)
        after = shot("tools/shots/tap_after_%d.png" % i)
        n, box = diff(base, after)
        print("  resultado: %d px distintos %s" % (n, box))


if __name__ == "__main__":
    main()
