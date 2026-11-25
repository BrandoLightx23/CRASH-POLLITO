"""Prueba de flujo completo en el dispositivo.

- Musica del menu: RMS real (no "canal creado").
- Toggle de musica: silencia y vuelve a sonar.
- JUGAR -> selector.
- Los 4 escenarios cargan.
- Tocar dentro del mundo provoca cambios (MOUSE_DOWN/MOUSE_UP del MovieClip raiz).
"""
import json
import subprocess
import time

from PIL import Image
import numpy as np

PKG = "com.qcreativo.crashpollito"
ADB = ["adb"]


def sh(*args):
    return subprocess.run(ADB + list(args), capture_output=True, text=True)


def shot(path):
    with open(path, "wb") as f:
        subprocess.run(ADB + ["exec-out", "screencap", "-p"], stdout=f, check=True)
    return np.array(Image.open(path).convert("RGB")).astype(int)


def diff(a, b):
    d = np.abs(a - b).sum(axis=2)
    n = int((d > 30).sum())
    if n == 0:
        return 0, None
    ys, xs = np.nonzero(d > 30)
    return n, [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def forward():
    ps = sh("shell", "ps", "-A").stdout
    pid = None
    for line in ps.splitlines():
        if PKG in line:
            parts = line.split()
            if len(parts) > 1:
                pid = parts[1]
                break
    sh("forward", "--remove-all")
    if pid:
        sh("forward", "tcp:9222", "localabstract:webview_devtools_remote_%s" % pid)
    return pid


def js(expr):
    r = subprocess.run(["python", "tools/cdp_eval.py", expr], capture_output=True, text=True)
    out = r.stdout.strip()
    try:
        return json.loads(out) if out else None
    except json.JSONDecodeError:
        return out


def audio():
    val = js("JSON.stringify(window.__audioSummary?window.__audioSummary():null)")
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except json.JSONDecodeError:
            return None
    return val


def tap(x, y, wait=2.0):
    sh("shell", "input", "tap", str(x), str(y))
    time.sleep(wait)


def restart():
    sh("shell", "am", "force-stop", PKG)
    sh("shell", "am", "start", "-n", PKG + "/.MainActivity")
    time.sleep(11)
    forward()


def gold_icons(img, x0=543, x1=950, y0=100, y1=700):
    r, g, b = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    m = (r > 140) & (r < 220) & (g > 100) & (g < 180) & (b < 110) & (r > g + 25)
    m[:y0, :] = False
    m[y1:, :] = False
    m[:, :x0] = False
    m[:, x1:] = False
    rows = m.sum(axis=1)
    boxes, start, prev = [], None, None
    for i, v in enumerate(rows):
        if v > 12:
            if start is None:
                start = i
            prev = i
        elif start is not None:
            if prev - start > 10:
                boxes.append((start, prev))
            start = None
    if start is not None and prev - start > 10:
        boxes.append((start, prev))
    out = []
    for y0b, y1b in boxes:
        sub = m[y0b:y1b + 1, :]
        xs = np.nonzero(sub.any(axis=0))[0]
        if len(xs) < 10:
            continue
        out.append(((int(xs.min()) + int(xs.max())) // 2, (y0b + y1b) // 2, int(xs.min()), int(xs.max()), y0b, y1b))
    return out


def main():
    report = {}

    restart()
    base = shot("tools/shots/f_menu.png")
    report["menu_audio"] = audio()
    icons = gold_icons(base)
    report["iconos"] = icons

    if icons:
        mx, my = icons[0][0], icons[0][1]
        tap(mx, my, 1.8)
        report["tras_click_icono1"] = audio()
        after1 = shot("tools/shots/f_mute1.png")
        report["cambio_mute1"] = diff(base, after1)
        tap(mx, my, 1.8)
        report["tras_click_icono1_otra_vez"] = audio()

    # JUGAR
    tap(1200, 809, 2.5)
    sel = shot("tools/shots/f_selector.png")
    report["selector_cambio"] = diff(base, sel)

    worlds = {
        "clasico": (866, 479),
        "halloween": (1268, 479),
        "hielo": (1677, 479),
        "medieval": (1281, 837),
    }
    for name, (wx, wy) in worlds.items():
        restart()
        tap(1200, 809, 2.2)
        before = shot("tools/shots/f_%s_before.png" % name)
        tap(wx, wy, 8.0)
        after = shot("tools/shots/f_%s_world.png" % name)
        n, box = diff(before, after)
        entry = {"tap": [wx, wy], "cambio_px": n, "zona": box, "audio": audio()}
        # tocar dentro del mundo para disparar MOUSE_DOWN/MOUSE_UP
        w0 = shot("tools/shots/f_%s_w0.png" % name)
        tap(1100, 500, 2.5)
        w1 = shot("tools/shots/f_%s_w1.png" % name)
        n2, box2 = diff(w0, w1)
        entry["toque_en_mundo"] = {"cambio_px": n2, "zona": box2, "audio": audio()}
        report[name] = entry
        print(name, json.dumps(entry, ensure_ascii=False))

    print(json.dumps(report, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
