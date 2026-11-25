"""Lista los objetos de poder (items 'especial') colocados en la linea de tiempo de cada mundo.

Para cada SWF de mundo:
  1. lee el SymbolClass (cid -> clase)
  2. recorre DefineSprite/PlaceObject2 del SWF y cuenta las instancias colocadas
  3. informa de cuantas instancias hay de cada clase de item de poder

Uso: python tools/poder_items.py
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swf_inspect import load_body, iter_tags, parse_symbol_class

PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENIDO = os.path.join(PROYECTO, "CONTENIDO")
DEC = os.path.join(CONTENIDO, "decompiled")

MUNDOS = ["c16.01", "c26.05", "c36.07", "c46.08"]


def items_por_clase(mundo):
    """Devuelve {clase completa: subtipo} de los items de poder del mundo."""
    salida = {}
    for dp, dn, fn in os.walk(os.path.join(DEC, mundo)):
        for f in fn:
            if not f.endswith(".as"):
                continue
            p = os.path.join(dp, f)
            t = open(p, encoding="utf-8", errors="replace").read()
            m = re.search(r'public var subtipo:String\s*=\s*"([^"]+)"', t)
            if not m:
                continue
            pkg = re.search(r"package\s+([^\s{]+)", t)
            cls = re.search(r"class\s+([^\s(:]+)", t)
            if pkg and cls:
                salida["%s.%s" % (pkg.group(1), cls.group(1))] = m.group(1)
    return salida


def skip_matrix(buf, pos):
    """MATRIX: 5 bits translate + 5 bits scale + dos terminos de nbits."""
    nbits = buf[pos] >> 3
    total_bits = 5 + 2 * nbits + 5 + 2 * nbits
    return pos + (total_bits + 7) // 8


def parse_place_object2(tag):
    """PlaceObject2: devuelve (flags, depth, character_id_o_None)."""
    flags = tag[0]
    depth = struct.unpack("<H", tag[1:3])[0]
    pos = 3
    cid = None
    if flags & 0x02:
        cid = struct.unpack("<H", tag[pos:pos + 2])[0]
        pos += 2
    if flags & 0x08:
        pos = skip_matrix(tag, pos)
    if flags & 0x40:
        pos += 1
        pos += 4
    if flags & 0x80:
        pos += 2
    return flags, depth, cid


def placed_characters(body):
    """Recorre el SWF y devuelve la lista de character ids colocados (con su sprite contenedor)."""
    resultado = []
    for code, tag, pos in iter_tags(body):
        if code == 26:  # PlaceObject2 en la linea principal
            flags, depth, cid = parse_place_object2(tag)
            if cid is not None:
                resultado.append((cid, "raiz", depth))
        elif code == 39:  # DefineSprite
            sid = struct.unpack("<H", tag[0:2])[0]
            frame_count = struct.unpack("<H", tag[2:4])[0]
            p = 4
            while p < len(tag):
                tl = struct.unpack("<H", tag[p:p + 2])[0]
                p += 2
                tcode = tl >> 6
                tlen = tl & 0x3F
                if tlen == 0x3F:
                    tlen = struct.unpack("<I", tag[p:p + 4])[0]
                    p += 4
                sub = tag[p:p + tlen]
                p += tlen
                if tcode == 26:
                    flags, depth, cid = parse_place_object2(sub)
                    if cid is not None:
                        resultado.append((cid, "sprite%d" % sid, depth))
                elif tcode == 0:
                    break
    return resultado


def main():
    for mundo in MUNDOS:
        path = os.path.join(CONTENIDO, mundo + ".swf")
        body, version, size = load_body(path)
        simbolos = {}
        for code, tag, pos in iter_tags(body):
            if code == 76:
                syms, _, _ = parse_symbol_class(tag)
                simbolos = {cid: name for cid, name in syms}
                break
        items = items_por_clase(mundo)
        placed = placed_characters(body)
        cuenta = {}
        for cid, donde, depth in placed:
            nombre = simbolos.get(cid)
            if nombre in items:
                cuenta.setdefault(nombre, []).append((donde, depth))
        print("=" * 70)
        print("%s  (%d clases en SymbolClass, %d instancias colocadas)" % (mundo, len(simbolos), len(placed)))
        for clase, subtipo in sorted(items.items(), key=lambda kv: kv[1]):
            lista = cuenta.get(clase, [])
            print("   %-12s %-24s x%d   %s" % (subtipo, clase, len(lista),
                                               ", ".join("%s:d%d" % (d, dp) for d, dp in lista[:12])))


if __name__ == "__main__":
    main()
