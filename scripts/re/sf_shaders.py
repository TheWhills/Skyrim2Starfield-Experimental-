"""Starfield's compiled shaders (2026-12-02, owner: "Yes, read it" - checking the light tests against the game's code).

Starfield - Shaders.ba2 holds one library, shadersfx/shaderspc_dx12_105.fxp: records named by a length-prefixed,
NUL-terminated string (the length counts the NUL), each followed by its compiled variants as DXBC containers (DXIL; the
container's total size is the uint32 at offset 24). This lists the records and writes a record's variants out for
`dxc -dumpbin` (Windows SDK) to disassemble.

    python -I scripts\\re\\sf_shaders.py list    --fxp <shaderspc_dx12_105.fxp> [--match Light]
    python -I scripts\\re\\sf_shaders.py extract --fxp <...> --name TiledDeferredLight --out <dir>
    python -I scripts\\re\\sf_shaders.py unpack  --ba2 "<Starfield>\\Data\\Starfield - Shaders.ba2" --out <dir>
"""
import argparse
import bisect
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

NAME_RX = re.compile(rb"([A-Za-z][A-Za-z0-9_]{2,80})\x00")


def records(data: bytes):
    """[(offset of the length field, name)] in file order."""
    out = []
    for m in NAME_RX.finditer(data):
        s, n = m.start(), len(m.group(1))
        if s >= 4 and struct.unpack_from("<I", data, s - 4)[0] == n + 1:
            out.append((s - 4, m.group(1).decode()))
    return out


def blobs_by_record(data: bytes):
    """{name: [(offset, size)]}: every DXBC container under the record before it."""
    recs = records(data)
    starts = [r[0] for r in recs]
    out = {}
    for m in re.finditer(b"DXBC", data):
        o = m.start()
        i = bisect.bisect_right(starts, o) - 1
        if i < 0 or o + 28 > len(data):
            continue
        size = struct.unpack_from("<I", data, o + 24)[0]
        if size < 32 or o + size > len(data):
            continue
        out.setdefault(recs[i][1], []).append((o, size))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("unpack", "list", "extract"))
    ap.add_argument("--ba2")
    ap.add_argument("--fxp")
    ap.add_argument("--name")
    ap.add_argument("--match", default="")
    ap.add_argument("--out", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "unpack":
        from fo4sf import ba2
        b = ba2.Ba2(a.ba2)
        os.makedirs(a.out, exist_ok=True)
        path = os.path.join(a.out, "shaderspc_dx12_105.fxp")
        with open(path, "wb") as fh:
            fh.write(b.read(0))
        print(path)
        return 0
    with open(a.fxp, "rb") as fh:
        data = fh.read()
    by = blobs_by_record(data)
    if a.cmd == "list":
        for name, bl in sorted(by.items()):
            if a.match.lower() in name.lower():
                print(f"{name:48} {len(bl):5} variants")
        return 0
    os.makedirs(a.out, exist_ok=True)
    for k, (o, size) in enumerate(by.get(a.name, [])):
        with open(os.path.join(a.out, f"{a.name}_{k:03d}.bin"), "wb") as fh:
            fh.write(data[o:o + size])
    print(f"{len(by.get(a.name, []))} variants of {a.name} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
