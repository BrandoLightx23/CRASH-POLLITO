"""Round-trip de P-Code con FFDec: exporta, reimporta y compara."""
import os
import shutil
import subprocess
import sys

FFDEC = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "opencode", "ffdec", "ffdec.jar")
WORK = os.path.join(os.environ["LOCALAPPDATA"], "Temp", "opencode", "pc")


def java(args):
    p = subprocess.run(["java", "-jar", FFDEC] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def main():
    swf = sys.argv[1]
    script = sys.argv[2]          # pcode file
    name = sys.argv[3]            # scriptName para -replace
    idx = sys.argv[4]             # methodBodyIndex
    outdir = os.path.join(WORK, "rt")
    shutil.rmtree(outdir, ignore_errors=True)
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, "out.swf")
    rc, so, se = java(["-replace", "script", swf, out, name, script, idx])
    print("rc=%s" % rc)
    if so.strip():
        print("OUT:", so.strip()[:3000])
    if se.strip():
        print("ERR:", se.strip()[:3000])
    if not os.path.exists(out):
        print("NO SE GENERO LA SALIDA")
        return
    print("salida: %d bytes (original %d)" % (os.path.getsize(out), os.path.getsize(swf)))
    # reexportar pcode y comparar
    exp = os.path.join(WORK, "rt_exp")
    shutil.rmtree(exp, ignore_errors=True)
    rc2, so2, se2 = java(["-format", "script:pcode", "-export", "script", exp, out])
    print("re-export rc=%s" % rc2)
    if rc2 != 0:
        print(so2[-2000:], se2[-2000:])


if __name__ == "__main__":
    main()
