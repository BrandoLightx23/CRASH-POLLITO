"""Acota los StartSound en bucle infinito de los clips de especiales.

Que arregla
-----------
Los clips de animacion de los poderes (`especialesAnim2.<tipo>`) arrancan un
sonido con `loopCount = 32767` (bucle "infinito") y lo paran con otro StartSound
`syncStop` mas adelante en su propia linea de tiempo:

    ovni (727)       sound 720 @frame 44   syncStop @frame 59
    turbina (710)    sound 708 @frame 39   syncStop @frame 54
    convertible (756) sound 755 @frame 11  syncStop @frame 168

El mismo patron se repite en los clips de especial de c26.05, c36.07 y c46.08
(bucle en el frame 10 y syncStop en el ultimo frame del clip).

Ruffle no aplica ese `syncStop`: cuando el especial termina y `terminaEspecial()`
quita `especialesAnim2` del escenario, el bucle sigue sonando para siempre. El
sintoma reportado es "con el poder de ovni en Clasico, al terminar la animacion
el efecto de sonido se queda sonando".

Como
----
Se limita el bucle en el propio dato del sonido, sin depender de `syncStop`:

* `loopCount` pasa de 32767 al numero de repeticiones que dura la ventana del
  clip (1 para ovni/turbina, 4 para convertible).
* En ovni y turbina se fija ademas `outPoint` (muestras a 44100 Hz) al final de
  la ventana, de modo que el sonido calla justo cuando arranca el "outro". En
  turbina el campo ya existia; en ovni se agrega (el tag crece 4 bytes y se
  recalculan los largos del DefineSprite y del archivo).

Nada de esto toca el ABC ni los frame scripts: son datos de tag, iguales en
Flash (donde ademas el `syncStop` original corta antes) y en Ruffle.

Uso
---
    python tools/patch_soundloops.py <swf_entrada> <swf_salida>
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abc_patch as A

# (sprite, soundId, loopCount, outPoint en muestras o None)
# Los outPoint recortan el sonido a la ventana real del clip (ovni/turbina duran
# 0.6 s entre el bucle y su syncStop); en el resto basta con acotar las vueltas:
# loopCount = ceil(ventana / duracion) + 1, calculado a 25 fps.
PATCHES = {
    "c16.01": [
        (727, 720, 1, 26460),   # ovni        (44 -> 59 = 15 frames a 25 fps = 0.6 s)
        (710, 708, 1, 26460),   # turbina     (39 -> 54 = 15 frames)
        (756, 755, 4, None),    # convertible (11 -> 168 = 157 frames; 4 x 1.854 s)
    ],
    "c26.05": [
        (706, 704, 4, None),    #  10 -> 149 = 5.56 s; sonido 2.42 s
        (791, 769, 8, None),    #  10 -> 167 = 6.28 s; sonido 0.92 s
        (857, 843, 4, None),    #  10 -> 133 = 4.92 s; sonido 2.43 s
        (902, 901, 7, None),    #  10 -> 148 = 5.52 s; sonido 1.02 s
    ],
    "c36.07": [
        (595, 564, 5, None),    #  11 -> 164 = 6.12 s; sonido 1.72 s
        (677, 673, 4, None),    #  10 -> 163 = 6.12 s; sonido 2.31 s
        (704, 692, 4, None),    #  10 -> 114 = 4.16 s; sonido 1.54 s
        (724, 723, 4, None),    #  10 -> 133 = 4.92 s; sonido 1.70 s
    ],
    "c46.08": [
        (685, 628, 11, None),   #  10 -> 208 = 7.92 s; sonido 0.85 s
        (720, 628, 10, None),   #  10 -> 187 = 7.08 s; sonido 0.85 s
        (720, 718, 8, None),    #  10 -> 187 = 7.08 s; sonido 1.02 s
        (720, 719, 5, None),    #  10 -> 187 = 7.08 s; sonido 2.30 s
        (809, 804, 4, None),    #  10 -> 157 = 5.88 s; sonido 1.99 s
        (846, 628, 9, None),    #  10 -> 170 = 6.40 s; sonido 0.85 s
        (939, 873, 11, None),   #  10 -> 157 = 5.88 s; sonido 0.60 s
    ],
}


def split_tags(body, start):
    """Devuelve (prefijo, [(code, payload), ...]) de una lista de tags SWF."""
    pos = start
    prefix = body[:pos]
    tags = []
    while pos + 2 <= len(body):
        cl = struct.unpack_from("<H", body, pos)[0]
        pos += 2
        code = cl >> 6
        length = cl & 0x3F
        if length == 0x3F:
            length = struct.unpack_from("<I", body, pos)[0]
            pos += 4
        tags.append((code, bytes(body[pos:pos + length])))
        pos += length
        if code == 0:
            break
    if pos != len(body):
        raise SystemExit("tags mal formados: %d bytes sobrantes" % (len(body) - pos))
    return prefix, tags


def encode_tag(code, payload):
    if len(payload) < 0x3F:
        return struct.pack("<H", (code << 6) | len(payload)) + payload
    return struct.pack("<HI", (code << 6) | 0x3F, len(payload)) + payload


def read_soundinfo(payload):
    sound_id = struct.unpack_from("<H", payload, 0)[0]
    pos = 2
    flags = payload[pos]
    pos += 1
    info = {
        "soundId": sound_id,
        "flags": flags,
        "syncStop": (flags >> 5) & 1,
        "syncNoMultiple": (flags >> 4) & 1,
        "hasEnvelope": (flags >> 3) & 1,
        "hasLoops": (flags >> 2) & 1,
        "hasOutPoint": (flags >> 1) & 1,
        "hasInPoint": flags & 1,
    }
    if info["hasInPoint"]:
        info["inPoint"] = struct.unpack_from("<I", payload, pos)[0]
        pos += 4
    if info["hasOutPoint"]:
        info["outPoint"] = struct.unpack_from("<I", payload, pos)[0]
        pos += 4
    if info["hasLoops"]:
        info["loopCount"] = struct.unpack_from("<H", payload, pos)[0]
        pos += 2
    info["tail"] = bytes(payload[pos:])
    return info


def write_soundinfo(info):
    flags = 0
    flags |= (info["hasInPoint"] & 1)
    flags |= (info["hasOutPoint"] & 1) << 1
    flags |= (info["hasLoops"] & 1) << 2
    flags |= (info["hasEnvelope"] & 1) << 3
    flags |= (info["syncNoMultiple"] & 1) << 4
    flags |= (info["syncStop"] & 1) << 5
    out = struct.pack("<HB", info["soundId"], flags)
    if info["hasInPoint"]:
        out += struct.pack("<I", info["inPoint"])
    if info["hasOutPoint"]:
        out += struct.pack("<I", info["outPoint"])
    if info["hasLoops"]:
        out += struct.pack("<H", info["loopCount"])
    return out + info["tail"]


def patch_sprite(payload, sprite_id, sound_id, loops, out_point, report):
    sound_id_stored, frame_count = struct.unpack_from("<HH", payload, 0)
    if sound_id_stored != sprite_id:
        raise SystemExit("DefineSprite inesperado")
    prefix, subtags = split_tags(payload[4:], 0)
    found = 0
    new_subtags = []
    for code, data in subtags:
        if code == 15 and struct.unpack_from("<H", data, 0)[0] == sound_id:
            info = read_soundinfo(data)
            if info["hasLoops"] or info["hasOutPoint"]:
                already = info.get("loopCount") == loops
                if out_point is not None and info.get("outPoint") != out_point:
                    already = False
                if already:
                    found += 1
                    report.append("    sprite %d sound %d: ya acotado"
                                  % (sprite_id, sound_id))
                else:
                    info["loopCount"] = loops
                    info["hasLoops"] = 1
                    msg = "loopCount %d" % loops
                    if out_point is not None:
                        info["hasOutPoint"] = 1
                        info["outPoint"] = out_point
                        msg += ", outPoint %d" % out_point
                    data = write_soundinfo(info)
                    found += 1
                    report.append("    sprite %d sound %d: %s"
                                  % (sprite_id, sound_id, msg))
        new_subtags.append((code, data))
    if found != 1:
        raise SystemExit("esperaba 1 StartSound de %d en sprite %d, encontre %d"
                         % (sound_id, sprite_id, found))
    body = struct.pack("<HH", sound_id_stored, frame_count)
    for code, data in new_subtags:
        body += encode_tag(code, data)
    return body


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        raise SystemExit(1)
    src, dst = sys.argv[1], sys.argv[2]
    world = os.path.basename(src).rsplit(".", 1)[0]
    patches = PATCHES.get(world)
    if not patches:
        raise SystemExit("sin parches definidos para %s" % world)

    version, body, compressed = A.swf_unpack(src)
    prefix, tags = split_tags(body, A.rect_len(body) + 4)
    report = []
    for sid, snd, loops, out in patches:
        hit = 0
        for i, (code, data) in enumerate(tags):
            if code == 39 and struct.unpack_from("<H", data, 0)[0] == sid:
                tags[i] = (code, patch_sprite(data, sid, snd, loops, out, report))
                hit += 1
                break
        if not hit:
            raise SystemExit("no encontre el DefineSprite %d" % sid)

    new_body = prefix + b"".join(encode_tag(c, d) for c, d in tags)
    open(dst, "wb").write(A.swf_pack(version, new_body, compressed))
    print("  %s -> %s (%d -> %d bytes)" % (src, dst, len(body), len(new_body)))
    for line in report:
        print(line)


if __name__ == "__main__":
    main()
