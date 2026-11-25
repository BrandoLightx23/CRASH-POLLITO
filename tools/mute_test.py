"""Comprueba el toggle de musica del menu con RMS real.

1) RMS del tema al abrir el menu (debe ser > 0)
2) clic en el icono de musica -> RMS ~ 0
3) clic otra vez -> RMS > 0 (no queda silenciado para siempre)
"""
import json
import subprocess
import time

import numpy as np
from PIL import Image

PKG = "com.qcreativo.crashpollito"


def sh(*a):
    return subprocess.run(["adb"] + list(a), capture_output=True, text=True)


def shot(p):
    with open(p, "wb") as f:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=f, check=True)
    return np.array(Image.open(p).convert("RGB")).astype(int)


def forward():
    pid = None
    for line in sh("shell", "ps", "-A").stdout.splitlines():
        if PKG in line:
            pid = line.split()[1]
            break
    sh("forward", "--remove-all")
    if pid:
        sh("forward", "tcp:9222", "localabstract:webview_devtools_remote_%s" % pid)


def audio():
    r = subprocess.run(["python", "tools/cdp_eval.py",
                        "JSON.stringify(window.__audioSummary?window.__audioSummary():null)"],
                       capture_output=True, text=True)
    out = r.stdout.strip()
    try:
        v = json.loads(out)
        return json.loads(v) if isinstance(v, str) else v
    except Exception:
        return None


def summary(tag):
    a = audio()
    if a:
        print("%-22s peak=%.4f  no_silenciosas=%d/%d" % (tag, a["maxPeak"], a["nonSilent"], a["count"]))
    else:
        print("%-22s sin datos" % tag)
    return a


def icons(img):
    r, g, b = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    m = (r > 140) & (r < 225) & (g > 100) & (g < 185) & (b < 115) & (r > g + 25)
    m[:120, :] = False
    m[700:, :] = False
    m[:, :543] = False
    m[:, 950:] = False
    rows = m.sum(axis=1)
    bands, start, prev = [], None, None
    for i, v in enumerate(rows):
        if v > 10:
            if start is None:
                start = i
            prev = i
        elif start is not None:
            if prev - start > 8:
                bands.append((start, prev))
            start = None
    out = []
    for y0, y1 in bands:
        xs = np.nonzero(m[y0:y1 + 1, :].any(axis=0))[0]
        if len(xs) < 8:
            continue
        out.append((int((xs.min() + xs.max()) // 2), int((y0 + y1) // 2)))
    return out


def main():
    sh("shell", "am", "force-stop", PKG)
    sh("shell", "am", "start", "-n", PKG + "/.MainActivity")
    time.sleep(11)
    forward()
    img = shot("tools/shots/m_menu.png")
    ic = icons(img)
    print("iconos detectados (x,y):", ic)
    summary("musica al abrir")

    if ic:
        x, y = ic[0]
        sh("shell", "input", "tap", str(x), str(y))
        time.sleep(2.0)
        summary("tras tocar musica")
        sh("shell", "input", "tap", str(x), str(y))
        time.sleep(2.0)
        summary("tras volver a tocar")


if __name__ == "__main__":
    main()
