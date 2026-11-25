"""Inspecciona si los clips de poder llevan SONIDO en su propia linea de tiempo.

Los clips de poder se auto-reproducen al cargar el mundo cuando se les quita el
`stop()` del frame 1 (parche de los especiales). Si esos clips llevan sonido en
su timeline (StartSound / SoundStreamHead / SoundStreamBlock dentro de su
DefineSprite), al auto-reproducirse suenan desde el principio y siguen sonando
aunque se cambie de escenario, porque el canal no se para.

    python tools/clip_sounds.py CONTENIDO/c16.01.swf [mas.swf ...]
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abc_patch as A

SOUND_TAGS = {
    15: "StartSound",
    18: "SoundStreamHead",
    45: "SoundStreamBlock",
    14: "DefineSound",
    17: "SoundStreamHead2",
}

WORLD_CLASSES = {
    "c16.01": ["\u00a7_-16\u00a7", "\u00a7_-1O\u00a7", "\u00a7_-3b\u00a7", "\u00a7_-3S\u00a7"],
    "c26.05": ["\u00a7super\u00a7", "\u00a7_-1C\u00a7", "\u00a7_-1W\u00a7", "\u00a7_-2u\u00a7",
               "\u00a7_-3N\u00a7", "\u00a7_-e\u00a7"],
    "c36.07": ["\u00a7_-17\u00a7", "\u00a7_-1H\u00a7", "\u00a7_-33\u00a7", "\u00a7_-35\u00a7",
               "\u00a7_-A\u00a7", "\u00a7_-Y\u00a7"],
    "c46.08": ["especialAnillosAnim_35", "especialBatallaAnim_46", "especialDavinciAnim_43",
               "especialDragonAnim_99", "especialGargolasAnim_75", "especialPrincesaAnim_89"],
}


def scan_tags(body, start, end, found, depth=0):
    """Recorre tags dentro de [start,end) acumulando los de sonido por sprite."""
    pos = start
    while pos + 2 <= end:
        code_len = struct.unpack_from("<H", body, pos)[0]
        pos += 2
        code = code_len >> 6
        length = code_len & 0x3F
        if length == 0x3F:
            length = struct.unpack_from("<I", body, pos)[0]
            pos += 4
        if code == 0:
            return
        if code in SOUND_TAGS and depth > 0:
            found.append(SOUND_TAGS[code])
        if code == 39:                     # DefineSprite -> anidar
            scan_tags(body, pos + 4, pos + length, found, depth + 1)
        pos += length


def sprite_of(body, sprite_id):
    """Devuelve (inicio_payload, fin_payload) del DefineSprite con ese id."""
    for code, tstart, tend, _off in A.iter_tags(body):
        if code != 39:
            continue
        if struct.unpack_from("<H", body, tstart)[0] != sprite_id:
            continue
        return tstart, tend
    return None


def symbol_classes(body):
    """Mapa nombre_de_clase -> id de simbolo desde el tag SymbolClass (76)."""
    out = {}
    for code, tstart, tend, _off in A.iter_tags(body):
        if code != 76:
            continue
        count = struct.unpack_from("<H", body, tstart)[0]
        pos = tstart + 2
        for _ in range(count):
            sid = struct.unpack_from("<H", body, pos)[0]
            pos += 2
            end = body.index(b"\x00", pos)
            name = bytes(body[pos:end]).decode("utf-8", "replace")
            pos = end + 1
            out[name] = sid
    return out


def key(s):
    """Normaliza un nombre de clase quitando los caracteres ofuscados."""
    return "".join(ch for ch in s if ch.isalnum() or ch in "_.-")


def recuento_tags(body):
    """Cuenta tags de sonido en TODO el SWF (incluidos sprites anidados)."""
    total = {}

    def walk(start, end, depth):
        pos = start
        while pos + 2 <= end:
            code_len = struct.unpack_from("<H", body, pos)[0]
            pos += 2
            code = code_len >> 6
            length = code_len & 0x3F
            if length == 0x3F:
                length = struct.unpack_from("<I", body, pos)[0]
                pos += 4
            if code == 0:
                return
            if code in SOUND_TAGS:
                total[SOUND_TAGS[code]] = total.get(SOUND_TAGS[code], 0) + 1
            if code == 39:
                walk(pos + 4, pos + length, depth + 1)
            pos += length

    walk(A.rect_len(body) + 4, len(body), 0)
    return total


def analizar(path):
    world = os.path.splitext(os.path.basename(path))[0]
    clases = WORLD_CLASSES.get(world, [])
    version, body, compressed = A.swf_unpack(path)
    sym = symbol_classes(body)
    print("=" * 78)
    print("%s  (%d simbolos en SymbolClass)" % (path, len(sym)))
    print("  tags de sonido en el SWF: %s" % (recuento_tags(body) or "NINGUNO"))
    if not clases:
        print("  sin lista de clases para este mundo")
        return
    for cls in clases:
        k = key(cls).strip(".")
        cand = [n for n in sym if key(n).strip(".").endswith(k)]
        sid = sym[cand[0]] if len(cand) == 1 else None
        if sid is None:
            if cand:
                print("  %-30s AMBIGUO %s" % (cls, cand))
            else:
                print("  %-30s sin simbolo en SymbolClass" % cls)
            continue
        rango = sprite_of(body, sid)
        if rango is None:
            print("  %-30s simbolo %d sin DefineSprite (shape/otro)" % (cls, sid))
            continue
        found = []
        scan_tags(body, rango[0] + 4, rango[1], found)
        estado = ("SONIDO: " + ", ".join(sorted(set(found)))) if found else "sin sonido"
        frames = struct.unpack_from("<H", body, rango[0] + 2)[0]
        print("  %-30s simbolo %-5d frames %-4d %s" % (cls, sid, frames, estado))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analizar(p)
