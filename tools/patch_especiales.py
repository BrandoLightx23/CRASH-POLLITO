"""Parcheador de especiales de Crash Pollito (2 arreglos sobre los SWF de mundo).

1) CLIPS DE PODER: el clip nace parado
--------------------------------------
Los 22 clips de poder registran sus frames por codigo
(`addFrameScript(0, frame1, 1, frame2)`) y el `stop()` que los deja parados en el
frame 1 vive en el *frame script*, no en el constructor. El parche anterior
neutralizaba ese `stop()`: los clips entonces nacen reproduciendose, avanzan
solos al cargar el mundo y disparan su frame 2 con `this.root == null` -> 6
`#1009` y efectos de sonido sonando desde el principio del escenario.

Aqui se hace lo correcto:

  * el `stop()` del frame 1 se sigue neutralizando (si no, `gotoAndPlay(1)`
    del juego volveria a congelar el clip en Ruffle);
  * se INYECTA el mismo `stop()` (mismos 5 bytes, mismo multiname) al final del
    constructor, justo antes del `returnvoid`.

Resultado: el clip nace parado en el frame 1 (ni avanza ni suena ni lanza el
frame 2) y `gotoAndPlay(1)` del juego lo arranca como en Flash.

La insercion es de 5 bytes al final del codigo del constructor, asi que ningun
salto existente cambia de destino (todos apuntan hacia atras); solo se
reescriben el `code_length` del cuerpo y el `maxstack` (+1 para el
`findpropstrict stop`), y el largo del tag DoABC y del SWF.

2) LOS SEIS ESPECIALES DE CADA MUNDO
------------------------------------
Cada fabrica de especiales baraja `Math.floor(Math.random() * N)` con
`N = 4` cuando el mundo tiene **6** tipos: los indices 4 y 5 nunca salen
(On Ice: Pinguinos y Zodiaco; Jalogüin: Fantasmas y Kiss; Medieval: Dragon y
Anillo). Ademas el indice 3 esta bloqueado por una puerta por fecha
(`quitPublicidad = new Date().time > 1362636000000`, ya pasada), que lo
sustituye por una llamada recursiva (On Ice: Motonieve; Jalogüin: Jinete;
Medieval: Batalla).

  * `N` se sube de 4 a 6 en el inicializador estatico de la fabrica.
  * el double `1362636000000` del pool de constantes se cambia por `9e15`
    (misma longitud: 8 bytes), de modo que la puerta queda desactivada.

El Clasico (`c16.01`) ya tiene 4 tipos con `N = 4`: no se toca su fabrica.

Uso
---
    python tools/patch_especiales.py            # CONTENIDO -> assets/www
    python tools/patch_especiales.py --dry-run  # solo informa

Despues hay que acotar los bucles de sonido de los especiales (Ruffle ignora su
`syncStop` y el efecto sigue sonando al terminar la animacion):

    for w in c16.01 c26.05 c36.07 c46.08; do
        python tools/patch_soundloops.py android/app/src/main/assets/www/$w.swf /tmp/$w.swf
        mv /tmp/$w.swf android/app/src/main/assets/www/$w.swf
    done
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abc_patch as A
import patch_powers as PP

PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENIDO = os.path.join(PROYECTO, "CONTENIDO")
ASSETS = os.path.join(PROYECTO, "android", "app", "src", "main", "assets", "www")
HEX = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "opencode", "hex_all")

HEX_RE = re.compile(r"\b([0-9a-f]{2})\b")

# clase de la fabrica de especiales por mundo (None = no hay nada que subir)
FABRICAS = {
    "c16.01": None,
    "c26.05": "§try §",
    "c36.07": "§_-1Z§",
    "c46.08": "§_-0g§",
}

# constantes de la fabrica
N_VIEJO = 4
N_NUEVO = 6          # 6 tipos por mundo (el clasico solo tiene 4: su fabrica no se toca)
PUERTA = 1362636000000.0
PUERTA_NUEVA = 9.0e15


# ------------------------------------------------------------------ hex ------

def hex_blocks(path):
    """Bloques `#hexdata` de un export `script:hex`, con su cabecera de cuerpo."""
    cur = {}
    blocks = []
    buf = None
    for linea in open(path, encoding="utf-8", errors="replace").read().splitlines():
        s = linea.strip()
        if buf is not None:
            if s.startswith("end ; code"):
                blocks.append(dict(cur, bytes=bytes(int(x, 16) for x in HEX_RE.findall(" ".join(buf)))))
                buf = None
            else:
                buf.append(s)
            continue
        if s == "#hexdata":
            buf = []
        elif " function " in s or s.startswith("function "):
            nombre = s.split("function ", 1)[1].split("(")[0].strip()
            for marca in ("public ", "private ", "internal ", "protected "):
                nombre = nombre.replace(marca, "")
            cur = dict(cur, func=nombre.strip())
        elif s.startswith("maxstack "):
            cur = dict(cur, maxstack=int(s.split()[1]))
        elif s.startswith("localcount "):
            cur = dict(cur, localcount=int(s.split()[1]))
        elif s.startswith("initscopedepth "):
            cur = dict(cur, initscope=int(s.split()[1]))
        elif s.startswith("maxscopedepth "):
            cur = dict(cur, maxscope=int(s.split()[1]))
    return blocks


def leb(value):
    """u30 del ABC: LEB128 (bits bajos primero, 0x80 = continua).

    Ojo: `abc_patch.u30_bytes` codifica al reves (bits altos primero); en estos
    SWF 129 se escribe `81 01`, no `80 81`.
    """
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def locate(abc, code, blk):
    """Offset del cuerpo `code` dentro del ABC (cabecera de 5 u30 lo precede)."""
    pref = (leb(blk["maxstack"]) + leb(blk["localcount"]) +
            leb(blk["initscope"]) + leb(blk["maxscope"]) +
            leb(len(code)))
    salida = []
    pos = abc.find(code)
    while pos >= 0:
        if abc[pos - len(pref):pos] == pref:
            salida.append(pos)
        pos = abc.find(code, pos + 1)
    return salida


def hex_de_clase(mundo, cls):
    hmap = PP.hex_files(HEX, mundo)
    cand = [k for k in hmap if k.endswith("." + cls)]
    if len(cand) != 1:
        raise SystemExit("hex de %s: %d candidatos %s" % (cls, len(cand), cand))
    return hmap[cand[0]]


# --------------------------------------------------------------- parches -----

def parchear_clip(abc, mundo, cls, ops, notas):
    """Neutraliza el stop() del frame 1 e inyecta el mismo en el constructor."""
    hpath = hex_de_clase(mundo, cls)
    blocks = hex_blocks(hpath)

    f1 = []
    for b in blocks:
        if b.get("func") != "frame1":
            continue
        h = PP.stop_call_pattern(b["bytes"])
        pos = locate(abc, b["bytes"], b)
        if h is not None and len(pos) == 1:
            f1.append((b, h[0], pos[0]))
    ctor = []
    for b in blocks:
        if b.get("func") != cls:
            continue
        pos = locate(abc, b["bytes"], b)
        if len(pos) == 1:
            ctor.append((b, pos[0]))
    if len(f1) != 1 or len(ctor) != 1:
        notas.append("  %-28s frame1=%d constructor=%d localizados" % (cls, len(f1), len(ctor)))
        return False

    f1b, hit_off, pos1 = f1[0]
    code1 = f1b["bytes"]
    stop_bytes = code1[hit_off:hit_off + 5]
    ctor0, pos0 = ctor[0]
    code0 = ctor0["bytes"]
    if not code0 or code0[-1] != 0x47:
        notas.append("  %-28s constructor no termina en returnvoid" % cls)
        return False
    nuevo_len = len(code0) + 5
    if len(leb(nuevo_len)) != len(leb(len(code0))):
        notas.append("  %-28s code_length cambia de ancho" % cls)
        return False
    if ctor0["maxstack"] >= 0x7F:
        notas.append("  %-28s maxstack no cabe en 1 byte" % cls)
        return False
    lenlen = len(leb(len(code0)))
    code_len_pos = pos0 - lenlen
    scope = leb(ctor0["maxscope"]) + leb(ctor0["initscope"]) + leb(ctor0["localcount"])
    maxstack_pos = code_len_pos - len(scope) - len(leb(ctor0["maxstack"]))

    # frame 1: sin stop() (si no, gotoAndPlay(1) vuelve a congelar el clip)
    ops.append(("put", pos1 + hit_off, b"\x02" * 5))
    # constructor: stop() antes del returnvoid  -> el clip nace parado
    ops.append(("put", code_len_pos, leb(nuevo_len)))
    ops.append(("put", maxstack_pos, leb(max(ctor0["maxstack"] + 1, 4))))
    ops.append(("ins", pos0 + len(code0) - 1, stop_bytes))
    notas.append("  %-28s frame1 stop()->nop | constructor stop() inyectado (+5 B)" % cls)
    return True


def parchear_fabrica(abc, mundo, cls, ops, notas):
    """Sube la constante de la fabrica de 4 a 6."""
    hpath = hex_de_clase(mundo, cls)
    blocks = hex_blocks(hpath)
    if not blocks:
        notas.append("  fabrica %-22s sin inicializador estatico" % cls)
        return False
    ini = blocks[0]
    code = ini["bytes"]
    cands = []
    for i in range(len(code) - 2):
        if code[i] == 0x24 and code[i + 1] == N_VIEJO and code[i + 2] == 0x61:   # pushbyte 4; initproperty
            cands.append((i, 1))
        elif code[i] == 0x2D and code[i + 1:i + 5] == struct.pack("<i", N_VIEJO) and \
                i + 6 < len(code) and code[i + 5] == 0x61:                       # pushint 4; initproperty
            cands.append((i, 4))
    if len(cands) != 1:
        notas.append("  fabrica %-22s %d candidatos a '= 4'" % (cls, len(cands)))
        return False
    pos = locate(abc, code, ini)
    if len(pos) != 1:
        notas.append("  fabrica %-22s inicializador localizado %d veces" % (cls, len(pos)))
        return False
    off, ancho = cands[0]
    if ancho == 1:
        ops.append(("put", pos[0] + off + 1, bytes([N_NUEVO])))
    else:
        ops.append(("put", pos[0] + off + 1, struct.pack("<i", N_NUEVO)))
    notas.append("  fabrica %-22s constante %d -> %d" % (cls, N_VIEJO, N_NUEVO))
    return True


def parchear_puerta(abc, ops, notas):
    """Desactiva la puerta por fecha (`new Date().time > 1362636000000`)."""
    viejo = struct.pack("<d", PUERTA)
    n = abc.count(viejo)
    if n != 1:
        notas.append("  puerta por fecha: %d ocurrencias del double" % n)
        return False
    ops.append(("put", abc.find(viejo), struct.pack("<d", PUERTA_NUEVA)))
    notas.append("  puerta por fecha desactivada (%d -> %.3g)" % (PUERTA, PUERTA_NUEVA))
    return True


def aplicar(abc, mundo):
    """Devuelve (abc_nuevo, notas) o (None, []) si este DoABC no es el del mundo."""
    classes = PP.WORLD_CLASSES[mundo]
    # pre-chequeo barato: ?esta aqui el frame1 del primer clip?
    try:
        hpath = hex_de_clase(mundo, classes[0])
    except SystemExit as e:
        raise SystemExit(str(e))
    blocks = hex_blocks(hpath)
    f1 = [b for b in blocks if b.get("func") == "frame1"]
    if len(f1) != 1 or not locate(abc, f1[0]["bytes"], f1[0]):
        return None, []

    ops = []
    notas = []
    for cls in classes:
        parchear_clip(abc, mundo, cls, ops, notas)
    fabrica = FABRICAS.get(mundo)
    if fabrica:
        parchear_fabrica(abc, mundo, fabrica, ops, notas)
        parchear_puerta(abc, ops, notas)

    for tipo, off, data in sorted([o for o in ops if o[0] == "put"], key=lambda o: o[1]):
        abc[off:off + len(data)] = data
    for tipo, off, data in sorted([o for o in ops if o[0] == "ins"], key=lambda o: -o[1]):
        abc[off:off] = data
    return abc, notas


# --------------------------------------------------------------- SWF I/O -----

def tag_bytes(code, payload):
    n = len(payload)
    if n < 0x3F:
        return struct.pack("<H", (code << 6) | n) + payload
    return struct.pack("<H", (code << 6) | 0x3F) + struct.pack("<I", n) + payload


def construir(src, dst, mundo):
    version, body, comprimido = A.swf_unpack(src)
    body = bytes(body)
    prefijo = body[:A.rect_len(body) + 4]
    tags = [(c, body[s:e]) for c, s, e, _ in A.iter_tags(body)]
    hecho = False
    notas = []
    salida = bytearray(prefijo)
    for code, payload in tags:
        if code == 82 and not hecho:
            pstart, abcdata = A.doabc_payload(payload)
            nuevo, notas = aplicar(bytearray(abcdata), mundo)
            if nuevo is not None:
                payload = payload[:pstart] + bytes(nuevo)
                hecho = True
        salida += tag_bytes(code, payload)
    if not hecho:
        raise SystemExit("%s: no se encontro el DoABC del mundo" % mundo)
    out = A.swf_pack(version, bytes(salida), comprimido)
    open(dst, "wb").write(out)
    print("  %s -> %s (%d bytes)" % (os.path.basename(src), dst, len(out)))
    for n in notas:
        print(n)


def main():
    seco = "--dry-run" in sys.argv
    for mundo in PP.WORLD_CLASSES:
        src = os.path.join(CONTENIDO, mundo + ".swf")
        dst = os.path.join(ASSETS, mundo + ".swf")
        if seco:
            version, body, comprimido = A.swf_unpack(src)
            body = bytes(body)
            for code, s, e, _ in A.iter_tags(body):
                if code == 82:
                    pstart, abcdata = A.doabc_payload(body[s:e])
                    nuevo, notas = aplicar(bytearray(abcdata), mundo)
                    if nuevo is not None:
                        print("  [%s]" % mundo)
                        for n in notas:
                            print(n)
                        break
        else:
            construir(src, dst, mundo)


if __name__ == "__main__":
    main()
