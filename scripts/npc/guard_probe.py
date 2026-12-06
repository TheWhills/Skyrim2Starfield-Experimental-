"""Guard and crime records of a plugin, FormIDs resolved to EditorIDs (2026-12-06, owner: "analyze how Starfield's
guards work and how Skyrim's work"; docs/npc/guards.md). Read-only, prints to stdout.

    python -I scripts\\npc\\guard_probe.py --plugin "$sky\\Skyrim.esm" --match "guard|crime|jail"
    python -I scripts\\npc\\guard_probe.py --plugin "$sky\\Skyrim.esm" --match "^CrimeFactionWhiterun " --types FACT --full
    python -I scripts\\npc\\guard_probe.py --plugin "$sf\\Data\\Starfield.esm" --fid 002B5BF7,00269BC0 --full

--match is a regex over "<EditorID> <FormID hex>" of top-level records of --types; --fid finds records anywhere
(nested groups too: placed references, quests' children) by FormID.
"""
import argparse
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

from fo4sf import fo4land, sfplugin  # noqa: E402

TYPES = ["FACT", "NPC_", "LVLN", "PACK", "OTFT", "CLAS", "KYWD", "FLST", "QUST", "ARMO", "WEAP", "VTYP", "CSTY",
         "GLOB", "LCRT", "SCEN", "DIAL"]


def fmt(data: bytes, names) -> str:
    """Short words as FormIDs (named where known), printable text as text, the rest as hex."""
    if len(data) % 4 == 0 and 0 < len(data) <= 64:
        words = struct.unpack(f"<{len(data) // 4}I", data)
        return " ".join(f"{names[v]}[{v:08X}]" if v in names else f"{v:08X}" for v in words)
    text = data.rstrip(b"\0")
    if text and all(32 <= c < 127 for c in text):
        return repr(text.decode("ascii"))
    return data[:64].hex() + ("..." if len(data) > 64 else "")


def print_record(typ: str, edid: str, fid: int, subs, names, full: bool):
    print(f"== {typ} {edid} [{fid:08X}]")
    if full:
        for s, d in subs:
            if s != b"EDID":
                print(f"   {s.decode(errors='replace')} ({len(d)}): {fmt(bytes(d), names)}")


def find_fids(path: str, want):
    """[(type, EditorID, FormID, subs)] of records anywhere in the plugin whose FormID is in want."""
    out = []
    with fo4land.Plugin(path) as p:
        stack = [(p.body, len(p.buf))]
        while stack:
            start, end = stack.pop()
            for it in fo4land.iter_items(p.buf, start, end):
                if it[0] == "GRUP":
                    stack.append((it[1] + 24, it[2]))
                elif it[3] in want:
                    subs = [(s, bytes(d)) for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, it[1]))]
                    out.append((it[0].decode() if isinstance(it[0], bytes) else it[0], sfplugin.edid(subs), it[3], subs))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin", required=True)
    ap.add_argument("--match", help="regex over '<EditorID> <FormID hex>' (top-level records)")
    ap.add_argument("--fid", help="comma-separated hex FormIDs, searched in every group")
    ap.add_argument("--types", default=",".join(TYPES), help="record types for --match and for naming FormIDs")
    ap.add_argument("--full", action="store_true", help="print every subrecord")
    a = ap.parse_args(argv)
    if not a.match and not a.fid:
        ap.error("--match or --fid")
    recs = sfplugin.records(a.plugin, [t.encode() for t in a.types.split(",")])
    names = {fid: sfplugin.edid(subs) for _t, _h, subs, fid in recs}
    if a.match:
        rx = re.compile(a.match, re.I)
        for typ, _h, subs, fid in recs:
            e = sfplugin.edid(subs)
            if rx.search(f"{e} {fid:08X}"):
                print_record(typ.decode(), e, fid, subs, names, a.full)
    if a.fid:
        for typ, e, fid, subs in find_fids(a.plugin, {int(x, 16) for x in a.fid.split(",")}):
            print_record(typ, e, fid, subs, names, a.full)


if __name__ == "__main__":
    main()
