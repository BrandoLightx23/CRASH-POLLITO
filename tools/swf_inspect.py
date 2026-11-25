"""Inspecciona enlaces de sonido (SymbolClass / ExportAssets / DefineSound) en SWF.

Uso: python tools/swf_inspect.py archivo.swf [archivo2.swf ...]
No modifica nada; solo lee y reporta.
"""
import struct
import sys
import zlib


def load_body(path):
    raw = open(path, "rb").read()
    sig = raw[0:3]
    if sig == b"FWS":
        return raw[8:], raw[3], len(raw)
    if sig == b"CWS":
        return zlib.decompress(raw[8:]), raw[3], len(raw)
    if sig == b"ZWS":
        # LZMA: 4 bytes comp length + 5 bytes props, luego stream raw
        import lzma
        data = raw[12:]
        dec = lzma.LZMADecompressor(format=lzma.FORMAT_RAW,
                                    filters=[{"id": lzma.FILTER_LZMA1,
                                              "dict_size": 1 << 24}])
        return dec.decompress(data), raw[3], len(raw)
    raise SystemExit("firma desconocida %r" % sig)


def rect_len(body):
    nbits = body[0] >> 3
    total_bits = 5 + 4 * nbits
    return (total_bits + 7) // 8


def iter_tags(body):
    pos = rect_len(body) + 4  # RECT + frameRate(2) + frameCount(2)
    n = len(body)
    while pos + 2 <= n:
        code_len = struct.unpack("<H", body[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        length = code_len & 0x3F
        if length == 0x3F:
            if pos + 4 > n:
                return
            length = struct.unpack("<I", body[pos:pos + 4])[0]
            pos += 4
        yield code, body[pos:pos + length], pos
        pos += length
        if code == 0:
            return


def read_cstr(buf, pos):
    end = buf.index(b"\x00", pos)
    return buf[pos:end].decode("utf-8", "replace"), end + 1


def parse_symbol_class(body):
    """SymbolClass: UI16 count, then (UI16 id, null-terminated name)."""
    count = struct.unpack("<H", body[0:2])[0]
    pos = 2
    out = []
    for _ in range(count):
        cid = struct.unpack("<H", body[pos:pos + 2])[0]
        pos += 2
        name, pos = read_cstr(body, pos)
        out.append((cid, name))
    return out, pos, len(body)


def parse_export_assets(body):
    count = struct.unpack("<H", body[0:2])[0]
    pos = 2
    out = []
    for _ in range(count):
        cid = struct.unpack("<H", body[pos:pos + 2])[0]
        pos += 2
        name, pos = read_cstr(body, pos)
        out.append((cid, name))
    return out, pos, len(body)


def parse_define_sound(body):
    """Heuristica: reporta los primeros bytes y ambos layouts candidatos."""
    sid = struct.unpack("<H", body[0:2])[0]
    fmt = body[2]
    return sid, fmt, body[:16].hex(" "), len(body)


def find_mp3_sync(body):
    idx = body.find(b"\xff\xfb")
    if idx < 0:
        idx = body.find(b"\xff\xf3")
    return idx


def inspect(path):
    body, version, file_size = load_body(path)
    print("=" * 78)
    print("%s  (v%d, %d bytes, cuerpo %d)" % (path, version, file_size, len(body)))
    codes = {}
    for code, tag, pos in iter_tags(body):
        codes[code] = codes.get(code, 0) + 1
        if code == 76:
            try:
                syms, consumed, total = parse_symbol_class(tag)
                ok = "OK" if consumed == total else "DESALINEADO(%d/%d)" % (consumed, total)
                print("  [76 SymbolClass] %s  %d entradas:" % (ok, len(syms)))
                for cid, name in syms:
                    print("       id=%-5d %s" % (cid, name))
            except Exception as exc:
                print("  [76 SymbolClass] ERROR %s  head=%s" % (exc, tag[:40].hex(" ")))
        elif code == 56:
            try:
                exps, consumed, total = parse_export_assets(tag)
                print("  [56 ExportAssets] %d entradas (%d/%d bytes):" % (len(exps), consumed, total))
                for cid, name in exps:
                    print("       id=%-5d %s" % (cid, name))
            except Exception as exc:
                print("  [56 ExportAssets] ERROR %s" % exc)
        elif code == 14:
            sid, fmt, head, length = parse_define_sound(tag)
            sync = find_mp3_sync(tag)
            print("  [14 DefineSound] id=%d fmt=0x%02x len=%d mp3_sync@%s head=%s"
                  % (sid, fmt, length, sync, head))
        elif code in (72, 82):
            print("  [%d DoABC] len=%d" % (code, len(tag)))
            raw = tag
            for needle in (b"\xc2\xa7const\xc2\xa7", b"\xc2\xa7var\xc2\xa7"):
                if needle in raw:
                    print("       contiene %s" % needle.decode("utf-8", "replace"))
        elif code == 9:
            rgb = struct.unpack("<I", tag[0:3] + b"\x00")[0]
            print("  [9 SetBackgroundColor] #%06x" % rgb)
    print("  tags: %s" % ", ".join("%d x%d" % (k, v) for k, v in sorted(codes.items())))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        inspect(p)
