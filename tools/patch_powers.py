"""Parcheador nativo de los poderes de Crash Pollito.

Que arregla
-----------
Los clips de animacion de los poderes (hijos de `especialesAnim2`) ejecutan
`stop();` en su frame 1. En Flash, `gotoAndPlay(1)` NO reejecuta el script del
frame destino, asi que el clip sigue hasta el frame disparador, que llama a
`comienzaEspecial()`. En Ruffle el goto SI reejecuta el script, el `stop()` del
frame 1 congela el clip, nunca se llama `comienzaEspecial()`, el pollito queda
oculto y la partida se bloquea.

Como
-----
Se localiza el cuerpo de bytes del metodo `frame1` de cada clip de poder (con
el export `script:hex` de FFDec, que da el bytecode exacto) dentro del ABC del
SWF y se sustituyen los 5 bytes de la llamada

    findpropstrict <stop>      5D nn
    callpropvoid <stop>, 0     4F nn 00

por 5 NOP (02). La longitud del ABC no cambia (no hay que recalcular offsets),
el balance de pila se mantiene (findpropstrict +1 / callpropvoid -1) y el frame
1 queda sin `stop()`, igual que en Flash.

Uso
---
    python tools/patch_powers.py export   <dir_swf> <dir_hex>
    python tools/patch_powers.py patch    <dir_swf> <dir_hex> <dir_out>
"""
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abc_patch as A

FFDEC = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "opencode", "ffdec", "ffdec.jar")

# Clases de los clips de animacion de poder, por mundo. Son las que tienen
# `stop();` en el frame 1 y `comienzaEspecial()` en el frame disparador.
WORLD_CLASSES = {
    "c16.01": ["§_-16§", "§_-1O§", "§_-3b§", "§_-3S§"],
    "c26.05": ["§super§", "§_-1C§", "§_-1W§", "§_-2u§", "§_-3N§", "§_-e§"],
    "c36.07": ["§_-17§", "§_-1H§", "§_-33§", "§_-35§", "§_-A§", "§_-Y§"],
    "c46.08": ["especialAnillosAnim_35", "especialBatallaAnim_46", "especialDavinciAnim_43",
               "especialDragonAnim_99", "especialGargolasAnim_75", "especialPrincesaAnim_89"],
}

HEX_RE = re.compile(r"\b([0-9a-f]{2})\b")


def export_hex(src_dir, out_dir):
    """Exporta el bytecode (script:hex) de cada SWF con FFDec."""
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    for world in WORLD_CLASSES:
        swf = os.path.join(src_dir, world + ".swf")
        dest = os.path.join(out_dir, world)
        os.makedirs(dest)
        cmd = ["java", "-jar", FFDEC, "-format", "script:hex", "-export", "script", dest, swf]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise SystemExit("FFDec fallo en %s:\n%s\n%s" % (swf, p.stdout, p.stderr))
        n = sum(len(f) for _, _, f in os.walk(dest))
        print("  %s: %d scripts exportados" % (world, n))


def hex_files(out_dir, world):
    """Mapa 'paquete.clase' -> ruta del .hex"""
    base = os.path.join(out_dir, world)
    found = {}
    for dp, dn, fn in os.walk(base):
        for f in fn:
            if not f.endswith(".hex"):
                continue
            pkg = os.path.basename(dp)
            cls = f[:-4]
            found["%s.%s" % (pkg, cls)] = os.path.join(dp, f)
    return found


def frame_body(path, func="frame1"):
    """Extrae los bytes del cuerpo del metodo indicado del export hex."""
    text = open(path, encoding="utf-8", errors="replace").read()
    pos = text.find("function %s(" % func)
    if pos < 0:
        return None
    h = text.find("#hexdata", pos)
    if h < 0:
        return None
    end = text.find("end ; code", h)
    body = text[h + len("#hexdata"):end]
    return bytes(int(x, 16) for x in HEX_RE.findall(body))


def stop_call_pattern(body):
    """Localiza 'findpropstrict stop / callpropvoid stop,0' dentro del cuerpo.

    Devuelve (offset, largo) del bloque a neutralizar, o None.
    """
    for i in range(len(body) - 4):
        if body[i] == 0x5D and body[i + 2] == 0x4F and body[i + 3] == body[i + 1] and body[i + 4] == 0x00:
            # el multiname debe ser el mismo en las dos instrucciones
            return i, 5
    return None


def patch_world(world, src_dir, hex_dir, out_dir):
    src = os.path.join(src_dir, world + ".swf")
    classes = WORLD_CLASSES[world]
    hmap = hex_files(hex_dir, world)
    version, body, compressed = A.swf_unpack(src)
    body = bytearray(body)
    report = []
    patched_total = 0
    for cls in classes:
        # la clase puede estar en la raiz o en un subpaquete
        cand = [k for k in hmap if k.endswith("." + cls)]
        if not cand:
            report.append("    %-28s CLASE NO ENCONTRADA" % cls)
            continue
        if len(cand) > 1:
            report.append("    %-28s AMBIGUA (%s)" % (cls, cand))
            continue
        hpath = hmap[cand[0]]
        code = frame_body(hpath)
        if not code:
            report.append("    %-28s sin frame1" % cls)
            continue
        hit = stop_call_pattern(code)
        if hit is None:
            report.append("    %-28s frame1 sin stop() (len=%d)" % (cls, len(code)))
            continue
        # localizar el cuerpo dentro del ABC del SWF
        found = []
        for code_tag, tstart, tend, _off in A.iter_tags(body):
            if code_tag != 82:
                continue
            tag = bytes(body[tstart:tend])
            pstart, abcdata = A.doabc_payload(tag)
            pos = abcdata.find(code)
            while pos >= 0:
                found.append((tstart + pstart + pos, tstart + pstart + pos + len(code)))
                pos = abcdata.find(code, pos + 1)
        if len(found) != 1:
            report.append("    %-28s cuerpo(frame1) encontrado %d veces" % (cls, len(found)))
            continue
        start, end = found[0]
        off, size = hit
        # neutralizar findpropstrict+callpropvoid -> NOP
        for k in range(size):
            body[start + off + k] = 0x02
        patched_total += 1
        report.append("    %-28s stop() neutralizado (abc+%d, %d bytes -> nop)" %
                      (cls, start + off, size))
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, world + ".swf")
    open(dst, "wb").write(A.swf_pack(version, bytes(body), compressed))
    return patched_total, report, dst


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        raise SystemExit(1)
    cmd = sys.argv[1]
    if cmd == "export":
        export_hex(sys.argv[2], sys.argv[3])
        return
    if cmd == "patch":
        src_dir, hex_dir, out_dir = sys.argv[2], sys.argv[3], sys.argv[4]
        total = 0
        for world in WORLD_CLASSES:
            n, rep, dst = patch_world(world, src_dir, hex_dir, out_dir)
            total += n
            print("  %s -> %s" % (world, dst))
            for line in rep:
                print(line)
        print("total de parches: %d" % total)
        return
    raise SystemExit("comando desconocido: %s" % cmd)


if __name__ == "__main__":
    main()
