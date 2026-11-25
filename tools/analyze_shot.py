"""Localiza las zonas de boton (carteles naranjas / texto claro) en una captura.

Uso: python tools/analyze_shot.py tools/shots/baseline.png
"""
import sys

import numpy as np
from PIL import Image


def clusters(mask, min_px=400):
    """Agrupa filas contiguas con pixeles y devuelve cajas (x0,y0,x1,y1)."""
    rows = np.nonzero(mask.any(axis=1))[0]
    if len(rows) == 0:
        return []
    boxes = []
    start = prev = rows[0]
    for r in rows[1:]:
        if r - prev > 6:
            boxes.append((start, prev))
            start = r
        prev = r
    boxes.append((start, prev))
    out = []
    for y0, y1 in boxes:
        sub = mask[y0:y1 + 1]
        xs = np.nonzero(sub.any(axis=0))[0]
        if len(xs) == 0:
            continue
        if sub.sum() < min_px:
            continue
        out.append((int(xs.min()), int(y0), int(xs.max()), int(y1), int(sub.sum())))
    return out


def main(path):
    img = Image.open(path).convert("RGB")
    a = np.array(img).astype(int)
    h, w = a.shape[:2]
    print("size=%dx%d" % (w, h))
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]

    orange = (r > 140) & (r > g + 45) & (g > b)
    bright = (r > 205) & (g > 195) & (b > 150)

    print("-- naranjas --")
    for box in clusters(orange):
        print("   x %d..%d  y %d..%d  px=%d  centro=(%d,%d)"
              % (box[0], box[2], box[1], box[3], box[4],
                 (box[0] + box[2]) // 2, (box[1] + box[3]) // 2))
    print("-- claros --")
    for box in clusters(bright, 200):
        print("   x %d..%d  y %d..%d  px=%d  centro=(%d,%d)"
              % (box[0], box[2], box[1], box[3], box[4],
                 (box[0] + box[2]) // 2, (box[1] + box[3]) // 2))

    # Recorte del tercio central para inspeccion visual
    crop = img.crop((int(w * 0.28), int(h * 0.45), int(w * 0.75), int(h * 0.95)))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.NEAREST)
    out = path.replace(".png", "_crop.png")
    crop.save(out)
    print("crop -> %s (%dx%d)" % (out, crop.width, crop.height))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tools/shots/baseline.png")
