"""Parcheador ABC de Crash Pollito.

Problema que arregla
--------------------
Los clips de animacion de los poderes (hijos de `especialesAnim2`) tienen un
`stop();` en su frame 1 y un `stop(); MovieClip(this.root).comienzaEspecial();`
en el frame que dispara el especial. El controlador de especiales arranca el
poder con `especialesAnim2.<tipo>.gotoAndPlay(1)`.

En Flash, `gotoAndPlay(1)` NO reejecuta el script del frame destino: el clip
sigue reproduciendose hasta el frame que llama a `comienzaEspecial()`.

En Ruffle, `gotoAndPlay(1)` SI ejecuta el script del frame destino, asi que el
`stop()` del frame 1 congela el clip en el frame 1, nunca se llega a
`comienzaEspecial()`, el pollito queda oculto y el juego se queda congelado.

Este parche neutraliza ese `stop()` del frame 1 (los bytes de la llamada se
sustituyen por NOP) para que el clip se comporte como en Flash. La longitud del
ABC no cambia, por lo que no hay que recalcular ningun offset.

Uso
---
    python tools/abc_patch.py inspect  <swf> ...
    python tools/abc_patch.py dump     <swf> <Clase> <frame1>
    python tools/abc_patch.py patch    <swf_entrada> <swf_salida> <clase> [clase...]
    python tools/abc_patch.py patchall <directorio_swfs> <directorio_salida>
"""
import os
import struct
import sys
import zlib


# ---------------------------------------------------------------- SWF --------

def swf_unpack(path):
    raw = open(path, "rb").read()
    sig = raw[0:3]
    if sig == b"FWS":
        return raw[3], raw[8:], False
    if sig == b"CWS":
        return raw[3], zlib.decompress(raw[8:]), True
    if sig == b"ZWS":
        raise SystemExit("ZWS (LZMA) no soportado: %s" % path)
    raise SystemExit("firma SWF desconocida %r en %s" % (sig, path))


def swf_pack(version, body, compressed):
    header = b"FWS" if not compressed else b"CWS"
    header += bytes([version])
    header += struct.pack("<I", 8 + len(body))
    if not compressed:
        return header + body
    return header + zlib.compress(body, 9)


def rect_len(body):
    nbits = body[0] >> 3
    return ((5 + 4 * nbits) + 7) // 8


def iter_tags(body):
    """Devuelve (code, tag_start, tag_end, tag_offset_en_body)."""
    pos = rect_len(body) + 4
    n = len(body)
    while pos + 2 <= n:
        code_len = struct.unpack("<H", body[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        length = code_len & 0x3F
        if length == 0x3F:
            length = struct.unpack("<I", body[pos:pos + 4])[0]
            pos += 4
        start = pos
        yield code, start, start + length, pos
        pos += length
        if code == 0:
            return


def doabc_payload(tag):
    """Tag 82 DoABC: u32 flags + nombre null-terminated + ABC."""
    pos = 4
    end = tag.index(b"\x00", pos)
    pos = end + 1
    return pos, tag[pos:]


# ---------------------------------------------------------------- ABC --------

class Abc(object):
    def __init__(self, data):
        self.data = bytearray(data)
        self.pos = 0
        self._parse()

    # -- lectura --
    def u8(self):
        v = self.data[self.pos]
        self.pos += 1
        return v

    def u16(self):
        v = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return v

    def u30(self):
        b0 = self.data[self.pos]
        self.pos += 1
        if b0 & 0x80 == 0:
            return b0
        if b0 & 0x40 == 0:
            v = ((b0 & 0x3F) << 8) | self.data[self.pos]
            self.pos += 1
            return v
        if b0 & 0x20 == 0:
            v = ((b0 & 0x1F) << 16) | (self.data[self.pos] << 8) | self.data[self.pos + 1]
            self.pos += 2
            return v
        v = ((b0 & 0x0F) << 24) | (self.data[self.pos] << 16) | \
            (self.data[self.pos + 1] << 8) | self.data[self.pos + 2]
        self.pos += 3
        return v

    def s32(self):
        v = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return v

    def f64(self):
        v = struct.unpack_from("<d", self.data, self.pos)[0]
        self.pos += 8
        return v

    def cstr(self):
        end = self.data.index(b"\x00", self.pos)
        s = bytes(self.data[self.pos:end]).decode("utf-8", "replace")
        self.pos = end + 1
        return s

    # -- escritura --
    def write_u30(self, value):
        if value < 0x80:
            self.data[self.pos] = value
            self.pos += 1
        elif value < 0x4000:
            self.data[self.pos] = 0x80 | (value >> 8)
            self.data[self.pos + 1] = value & 0xFF
            self.pos += 2
        elif value < 0x200000:
            self.data[self.pos] = 0xC0 | (value >> 16)
            self.data[self.pos + 1] = (value >> 8) & 0xFF
            self.data[self.pos + 2] = value & 0xFF
            self.pos += 3
        else:
            self.data[self.pos] = 0xE0 | (value >> 24)
            self.data[self.pos + 1] = (value >> 16) & 0xFF
            self.data[self.pos + 2] = (value >> 8) & 0xFF
            self.data[self.pos + 3] = value & 0xFF
            self.pos += 4

    # -- parseo --
    def _parse(self):
        d = self.data
        self.u16()          # minor
        self.u16()          # major
        # constant pool
        n = self.u30()
        self.ints = [self.s32() for _ in range(n)]
        n = self.u30()
        self.uints = [self.u30() for _ in range(n)]
        n = self.u30()
        self.doubles = [self.f64() for _ in range(n)]
        n = self.u30()
        self.strings = []
        for _ in range(n):
            ln = self.u30()
            self.strings.append(bytes(d[self.pos:self.pos + ln]).decode("utf-8", "replace"))
            self.pos += ln
        n = self.u30()
        self.namespaces = []
        for _ in range(n):
            kind = self.u8()
            self.namespaces.append((kind, self.u30()))
        n = self.u30()
        self.ns_sets = []
        for _ in range(n):
            cnt = self.u30()
            self.ns_sets.append([self.u30() for _ in range(cnt)])
        n = self.u30()
        self.multinames = []
        for _ in range(n):
            kind = self.u8()
            if kind in (0x07, 0x0D):        # QName / QNameA
                self.multinames.append((kind, self.u30(), self.u30()))
            elif kind in (0x0F, 0x10):      # RTQName / RTQNameA
                self.multinames.append((kind, self.u30()))
            elif kind in (0x11, 0x12):      # Multiname / MultinameA
                self.multinames.append((kind, self.u30(), self.u30()))
            elif kind in (0x09, 0x0E):      # MultinameL / MultinameLA
                self.multinames.append((kind, self.u30()))
            elif kind == 0x1B:              # TypeName
                q = self.u30()
                cnt = self.u30()
                params = [self.u30() for _ in range(cnt)]
                self.multinames.append((kind, q, params))
            elif kind == 0x1C:              # MultinameLax
                self.multinames.append((kind, self.u30(), self.u30()))
            elif kind == 0x1D:              # MultinameAax
                self.multinames.append((kind, self.u30(), self.u30()))
            else:
                raise SystemExit("multiname kind desconocido 0x%02X" % kind)
        # method_info
        n = self.u30()
        self.methods = []
        for _ in range(n):
            pcount = self.u30()
            self.u30()                      # return type
            for _ in range(pcount):
                self.u30()
            name = self.u30()
            flags = self.u8()
            if flags & 0x08:                # HAS_OPTIONAL
                ocnt = self.u30()
                for _ in range(ocnt):
                    self.u30()              # default value
                    self.u30()              # param name
            if flags & 0x80:                # HAS_PARAM_NAMES
                for _ in range(pcount):
                    self.u30()
            self.methods.append({"name": name, "flags": flags})
        # metadata_info
        n = self.u30()
        for _ in range(n):
            self.u30()
            cnt = self.u30()
            for _ in range(cnt):
                self.u30()
            for _ in range(cnt):
                self.u30()
        # instance_info
        n = self.u30()
        self.instances = []
        for _ in range(n):
            name = self.u30()
            sup = self.u30()
            flags = self.u8()
            if flags & 0x08:
                self.u30()
            icnt = self.u30()
            for _ in range(icnt):
                self.u30()
            iinit = self.u30()
            tcnt = self.u30()
            traits = [self._read_trait() for _ in range(tcnt)]
            self.instances.append({"name": name, "super": sup, "iinit": iinit, "traits": traits})
        # class_info
        n = self.u30()
        self.classes = []
        for _ in range(n):
            cinit = self.u30()
            tcnt = self.u30()
            traits = [self._read_trait() for _ in range(tcnt)]
            self.classes.append({"cinit": cinit, "traits": traits})
        # script_info
        n = self.u30()
        self.scripts = []
        for _ in range(n):
            init = self.u30()
            tcnt = self.u30()
            traits = [self._read_trait() for _ in range(tcnt)]
            self.scripts.append({"init": init, "traits": traits})
        # method_body_info
        n = self.u30()
        self.bodies = []
        for _ in range(n):
            method = self.u30()
            self.u30()                      # max_stack
            self.u30()                      # local_count
            self.u30()                      # init_scope_depth
            self.u30()                      # max_scope_depth
            clen = self.u30()
            cstart = self.pos
            self.pos += clen
            ecnt = self.u30()
            for _ in range(ecnt):
                for _ in range(5):
                    self.u30()
            tcnt = self.u30()
            traits = [self._read_trait() for _ in range(tcnt)]
            self.bodies.append({"method": method, "code_start": cstart, "code_len": clen,
                                 "traits": traits})

    def _skip_value(self):
        kind = self.u8()
        if kind == 0x00:
            self.s32()
        elif kind == 0x01:
            self.pos += 4
        elif kind == 0x02:
            self.pos += 8
        elif kind in (0x03, 0x04, 0x05, 0x06):
            self.u30()
        else:
            raise SystemExit("valor desconocido 0x%02X" % kind)

    def _read_trait(self):
        name = self.u30()
        kind = self.u8()
        t = {"name": name, "kind": kind}
        if kind in (0, 6):                 # Slot / Const
            t["slot_id"] = self.u30()
            t["type_name"] = self.u30()
            vindex = self.u30()
            t["vindex"] = vindex
            if vindex != 0:
                t["vkind"] = self.u8()
        elif kind in (1, 2, 3, 4):         # Method / Getter / Setter
            t["disp_id"] = self.u30()
            t["method"] = self.u30()
        elif kind == 5:                    # Class
            t["slot_id"] = self.u30()
            t["classi"] = self.u30()
        elif kind == 7:                    # Function
            t["slot_id"] = self.u30()
            t["function"] = self.u30()
        else:
            raise SystemExit("trait kind desconocido %d" % kind)
        return t

    # -- consultas --
    def multiname_str(self, idx):
        """Devuelve (kind, ns_name, name) legible de un multiname."""
        if idx == 0 or idx > len(self.multinames):
            return ("?", "?", "?")
        m = self.multinames[idx - 1]
        kind = m[0]
        if kind in (0x07, 0x0D):
            ns, nm = m[1], m[2]
            return (kind, self.ns_name(ns), self.strings[nm] if nm < len(self.strings) else "?")
        if kind in (0x0F, 0x10):
            return (kind, "?", self.strings[m[1]] if m[1] < len(self.strings) else "?")
        if kind in (0x11, 0x12, 0x1C, 0x1D):
            nm = m[1]
            return (kind, "?", self.strings[nm] if nm < len(self.strings) else "?")
        if kind in (0x09, 0x0E):
            nm = m[1]
            return (kind, "?", self.strings[nm] if nm < len(self.strings) else "?")
        return (kind, "?", "?")

    def ns_name(self, idx):
        if idx == 0 or idx > len(self.namespaces):
            return ""
        kind, nidx = self.namespaces[idx - 1]
        if kind == 0x16:                   # PackageNamespace
            return self.strings[nidx] if nidx < len(self.strings) else ""
        return ""

    def class_name(self, idx):
        return self.multiname_str(idx)[2]

    def find_instance(self, name):
        for i, inst in enumerate(self.instances):
            if self.class_name(inst["name"]) == name:
                return i, inst
        return None, None

    def find_trait_method(self, inst, trait_name):
        for t in inst["traits"]:
            if "method" not in t:
                continue
            if self.strings[t["name"]] == trait_name:
                return t["method"]
        return None

    def body_for_method(self, method_idx):
        for b in self.bodies:
            if b["method"] == method_idx:
                return b
        return None

    def stop_multiname_indices(self):
        """Indices de multiname que apuntan al metodo 'stop'."""
        out = []
        for i, m in enumerate(self.multinames):
            kind = m[0]
            if kind in (0x07, 0x0D):
                nm = m[2]
            elif kind in (0x0F, 0x10, 0x09, 0x0E, 0x11, 0x12):
                nm = m[1]
            else:
                continue
            if nm < len(self.strings) and self.strings[nm] == "stop":
                out.append(i + 1)
        return out


# ------------------------------------------------------------ parcheado ------

def u30_bytes(value):
    if value < 0x80:
        return bytes([value])
    if value < 0x4000:
        return bytes([0x80 | (value >> 8), value & 0xFF])
    if value < 0x200000:
        return bytes([0xC0 | (value >> 16), (value >> 8) & 0xFF, value & 0xFF])
    return bytes([0xE0 | (value >> 24), (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF])


def find_stop_calls(abc, body):
    """Devuelve offsets (relativos al body) de las llamadas a stop()."""
    start = body["code_start"]
    code = bytes(abc.data[start:start + body["code_len"]])
    hits = []
    for midx in abc.stop_multiname_indices():
        for op in (0x4F, 0x46):           # callpropertyvoid / callproperty
            pattern = bytes([0xD0, op]) + u30_bytes(midx) + b"\x00"
            off = 0
            while True:
                idx = code.find(pattern, off)
                if idx < 0:
                    break
                hits.append((idx, len(pattern), midx, op))
                off = idx + 1
    hits.sort()
    # descarta solapes
    clean = []
    last_end = -1
    for h in hits:
        if h[0] >= last_end:
            clean.append(h)
            last_end = h[0] + h[1]
    return clean


def patch_class_stop(abc, class_name, trait_name="frame1"):
    """Neutraliza el stop() del trait indicado. Devuelve (n_parches, detalle)."""
    idx, inst = abc.find_instance(class_name)
    if inst is None:
        return 0, ["clase %s no encontrada" % class_name]
    midx = abc.find_trait_method(inst, trait_name)
    if midx is None:
        return 0, ["trait %s no encontrado en %s" % (trait_name, class_name)]
    body = abc.body_for_method(midx)
    if body is None:
        return 0, ["sin cuerpo para %s.%s" % (class_name, trait_name)]
    hits = find_stop_calls(abc, body)
    if not hits:
        return 0, ["sin stop() en %s.%s" % (class_name, trait_name)]
    if len(hits) > 1:
        return 0, ["%d llamadas a stop() en %s.%s (ambiguo)" % (len(hits), class_name, trait_name)]
    off, size, midx_m, op = hits[0]
    for k in range(size):
        abc.data[body["code_start"] + off + k] = 0x21      # nop
    return 1, ["%s.%s: stop() neutralizado en code+%d (%d bytes -> nop)" %
               (class_name, trait_name, off, size)]


# -------------------------------------------------------------- SWF I/O ------

def patch_swf(src, dst, class_names, trait_name="frame1", verbose=True):
    version, body, compressed = swf_unpack(src)
    body = bytearray(body)
    total = 0
    notes = []
    for code, tstart, tend, _off in list(iter_tags(body)):
        if code != 82:
            continue
        tag = bytes(body[tstart:tend])
        pstart, abcdata = doabc_payload(tag)
        abc = Abc(abcdata)
        patched = 0
        for cn in class_names:
            n, det = patch_class_stop(abc, cn, trait_name)
            patched += n
            notes.extend(det)
        if patched:
            newtag = tag[:pstart] + bytes(abc.data)
            assert len(newtag) == len(tag), "el ABC cambio de longitud"
            body[tstart:tend] = newtag
            total += patched
    out = swf_pack(version, bytes(body), compressed)
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    open(dst, "wb").write(out)
    if verbose:
        for n in notes:
            print("    " + n)
        print("    -> %d parche(s) | %s (%d bytes)" % (total, dst, len(out)))
    return total


def inspect_swf(path):
    version, body, compressed = swf_unpack(path)
    print("=" * 78)
    print("%s  (v%d, comprimido=%s, cuerpo %d)" % (path, version, bool(compressed), len(body)))
    for code, tstart, tend, _off in iter_tags(body):
        if code != 82:
            continue
        tag = bytes(body[tstart:tend])
        pstart, abcdata = doabc_payload(tag)
        abc = Abc(abcdata)
        print("  DoABC: %d bytes | %d metodos | %d clases | %d cuerpos" %
              (len(abcdata), len(abc.methods), len(abc.instances), len(abc.bodies)))
        for name in sorted(set(abc.class_name(i["name"]) for i in abc.instances)):
            if "Anim" in name or name.startswith("§_-17§") or name.startswith("§_-1H§"):
                pass
        objetivo = [c for c in ("comienzaEspecial",) if False]
        for cn in TARGET_CLASSES:
            idx, inst = abc.find_instance(cn)
            if inst is None:
                continue
            midx = abc.find_trait_method(inst, "frame1")
            bodyinfo = abc.body_for_method(midx) if midx is not None else None
            hits = find_stop_calls(abc, bodyinfo) if bodyinfo else []
            print("    %-28s frame1 -> %s stop() x%d" %
                  (cn, "metodo %d" % midx if midx is not None else "?", len(hits)))


def dump_method(path, class_name, trait_name):
    version, body, compressed = swf_unpack(path)
    for code, tstart, tend, _off in iter_tags(body):
        if code != 82:
            continue
        tag = bytes(body[tstart:tend])
        pstart, abcdata = doabc_payload(tag)
        abc = Abc(abcdata)
        idx, inst = abc.find_instance(class_name)
        if inst is None:
            continue
        midx = abc.find_trait_method(inst, trait_name)
        bodyinfo = abc.body_for_method(midx)
        code_bytes = bytes(abc.data[bodyinfo["code_start"]:bodyinfo["code_start"] + bodyinfo["code_len"]])
        print("clase %s trait %s metodo %d  code_len=%d" % (class_name, trait_name, midx, len(code_bytes)))
        print("  hex: " + code_bytes.hex(" "))
        for hit in find_stop_calls(abc, bodyinfo):
            print("  stop() en offset %d (len %d, multiname %d, opcode 0x%02X)" %
                  (hit[0], hit[1], hit[2], hit[3]))


# Clases a parchear por mundo (las que contienen el stop() del frame 1 y el
# MovieClip(this.root).comienzaEspecial() del frame disparador).
WORLD_CLASSES = {
    "c16.01": ["§_-16§", "§_-1O§", "§_-3b§", "§_-3S§"],
    "c26.05": ["§super§", "§_-1C§", "§_-1W§", "§_-2u§", "§_-3N§", "§_-e§"],
    "c36.07": ["§_-17§", "§_-1H§", "§_-33§", "§_-35§", "§_-A§", "§_-Y§"],
    "c46.08": ["especialAnillosAnim_35", "especialBatallaAnim_46", "especialDavinciAnim_43",
               "especialDragonAnim_99", "especialGargolasAnim_75", "especialPrincesaAnim_89"],
}

TARGET_CLASSES = sorted(set(sum(WORLD_CLASSES.values(), [])))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    cmd = sys.argv[1]
    if cmd == "inspect":
        for p in sys.argv[2:]:
            inspect_swf(p)
    elif cmd == "dump":
        dump_method(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "frame1")
    elif cmd == "patch":
        patch_swf(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif cmd == "patchall":
        src_dir, dst_dir = sys.argv[2], sys.argv[3]
        for world, classes in WORLD_CLASSES.items():
            src = os.path.join(src_dir, world + ".swf")
            dst = os.path.join(dst_dir, world + ".swf")
            print("  %s:" % world)
            patch_swf(src, dst, classes)
    else:
        raise SystemExit("comando desconocido: %s" % cmd)
