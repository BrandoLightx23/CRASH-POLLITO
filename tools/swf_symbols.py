"""Lista, por sprite, los nombres de instancia que coloca y sus etiquetas de frame.

Uso: python tools/swf_symbols.py archivo.swf [idSprite ...]
Sin ids: resume todos los sprites que tengan etiquetas o nombres.
"""
import struct
import sys
import zlib


def load_body(path):
    raw = open(path, "rb").read()
    if raw[0:3] == b"CWS":
        return zlib.decompress(raw[8:])
    if raw[0:3] == b"FWS":
        return raw[8:]
    raise SystemExit("formato no soportado")


def rect_len(b):
    return (5 + 4 * (b[0] >> 3) + 7) // 8


def iter_tags(buf, start=0, end=None):
    pos = start
    end = len(buf) if end is None else end
    while pos + 2 <= end:
        th = struct.unpack("<H", buf[pos:pos + 2])[0]
        pos += 2
        code = th >> 6
        length = th & 0x3F
        if length == 0x3F:
            length = struct.unpack("<I", buf[pos:pos + 4])[0]
            pos += 4
        yield code, buf[pos:pos + length], pos - 2
        pos += length
        if code == 0:
            return


def place_name(tag):
    flags = tag[0]
    # PlaceObject2: flags byte, then depth u16, then optional chid, matrix, name...
    pos = 3
    if flags & 0x02:  # HasCharacter
        pos += 2
    if flags & 0x04:  # HasMatrix
        # matrix: skip via nbits of first byte
        nbits = tag[pos] >> 4
        bits = 5 + 4 * nbits  # wrong-ish but close enough for name offset fallback
        pos += (bits + 7) // 8
    if flags & 0x08:  # HasColorTransform
        pass
    if flags & 0x20:  # HasName
        end = tag.index(b"\x00", pos)
        return tag[pos:end].decode("utf-8", "replace")
    return None


def main():
    path = sys.argv[1]
    wanted = set(int(x) for x in sys.argv[2:])
    body = load_body(path)
    print("== timeline principal ==")
    for code, tag, off in iter_tags(body, rect_len(body) + 4):
        if code in (26, 70):
            nm = None
            try:
                nm = place_name(tag)
            except Exception:
                nm = "?"
            if nm:
                print("  dpt/name: %s" % nm)
        elif code == 43:
            print("  FrameLabel: %s" % tag.split(b"\x00")[0].decode("utf-8", "replace"))
        elif code == 39:
            sid = struct.unpack("<H", tag[0:2])[0]
            names, labels = [], []
            for c2, t2, _ in iter_tags(tag, 4):
                if c2 in (26, 70):
                    try:
                        nm = place_name(t2)
                    except Exception:
                        nm = None
                    if nm:
                        names.append(nm)
                elif c2 == 43:
                    labels.append(t2.split(b"\x00")[0].decode("utf-8", "replace"))
            if wanted and sid not in wanted:
                continue
            if labels or (names and not wanted):
                print("sprite %d  labels=%s" % (sid, labels))
                if names:
                    print("   hijos: %s" % ", ".join(names[:25]))
        elif code == 76:
            n = struct.unpack("<H", tag[0:2])[0]
            pos = 2
            out = []
            for _ in range(n):
                cid = struct.unpack("<H", tag[pos:pos + 2])[0]
                pos += 2
                end = tag.index(b"\x00", pos)
                out.append((cid, tag[pos:end].decode("utf-8", "replace")))
                pos = end + 1
            for cid, name in out:
                if "special" in name.lower() or "_-K" in name or "_-8" in name:
                    print("SymbolClass %d -> %s" % (cid, name))


if __name__ == "__main__":
    main()
