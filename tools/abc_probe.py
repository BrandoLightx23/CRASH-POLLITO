"""Sondeo del constant pool ABC: busca la combinacion correcta de tamanos.

El constant pool AVM2 es:
    int_count u30, int[] s32 (4 bytes)
    uint_count u30, uint[] u32 (4 bytes)
    double_count u30, double[] f64 (8 bytes)
    string_count u30, string[] (u30 len + bytes)
    namespace_count u30, ns[] (u8 kind + u30 name)
    ...
"""
import struct
import sys

sys.path.insert(0, "tools")
import abc_patch as A


def u30_at(d, p):
    b0 = d[p]
    p += 1
    if b0 & 0x80 == 0:
        return b0, p
    if b0 & 0x40 == 0:
        return ((b0 & 0x3F) << 8) | d[p], p + 1
    if b0 & 0x20 == 0:
        return ((b0 & 0x1F) << 16) | (d[p] << 8) | d[p + 1], p + 2
    return ((b0 & 0x0F) << 24) | (d[p] << 16) | (d[p + 1] << 8) | d[p + 2], p + 3


def load_abc(path):
    version, body, compressed = A.swf_unpack(path)
    for code, tstart, tend, _off in A.iter_tags(body):
        if code == 82:
            tag = bytes(body[tstart:tend])
            pstart, data = A.doabc_payload(tag)
            return bytearray(data), pstart, tag
    raise SystemExit("sin DoABC en %s" % path)


def probe(path):
    d, pstart, tag = load_abc(path)
    print("ABC %s: %d bytes" % (path, len(d)))
    for intw in ("u30", "s32"):
        for uintw in ("u30", "u32"):
            p = 4
            try:
                ni, p = u30_at(d, p)
                for _ in range(ni):
                    p += 1 if intw == "u30" else 4
                nu, p = u30_at(d, p)
                for _ in range(nu):
                    if uintw == "u30":
                        _, p = u30_at(d, p)
                    else:
                        p += 4
                nd, p = u30_at(d, p)
                p += 8 * nd
                sc, p = u30_at(d, p)
            except IndexError:
                print("  ints=%-3s uints=%-3s -> desborde" % (intw, uintw))
                continue
            # parsear strings
            q = p
            strings = []
            ok = True
            for _ in range(sc):
                try:
                    ln, q2 = u30_at(d, q)
                except IndexError:
                    ok = False
                    break
                if q2 + ln > len(d):
                    ok = False
                    break
                strings.append(bytes(d[q2:q2 + ln]).decode("utf-8", "replace"))
                q = q2 + ln
            if not ok:
                print("  ints=%-3s uints=%-3s -> pool rota (sc=%d)" % (intw, uintw, sc))
                continue
            clean = all(all(32 <= ord(ch) < 127 or ch in "\t\n" for ch in s) for s in strings)
            print("  ints=%-3s uints=%-3s -> int=%d uint=%d dbl=%d string_count=%d start=%d end=%d clean=%s"
                  % (intw, uintw, ni, nu, nd, sc, p, q, clean))
            if clean and strings:
                print("      [0]=%r [1]=%r ... [-1]=%r" % (strings[0], strings[1], strings[-1]))
                # buscar nombres de namespace conocidos
                for probe_name in ("flash.display", "_-1L", "adobe.utils", "comienzaEspecial", "frame1", "stop"):
                    if probe_name in strings:
                        print("      contiene %-18s -> indice %d" % (probe_name, strings.index(probe_name)))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        probe(p)
