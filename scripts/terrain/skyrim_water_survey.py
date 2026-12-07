"""Read-only survey: how Skyrim does its sea, rivers and lakes (docs/terrain/skyrim-tamriel.md "Skyrim's water survey").
Writes nothing but the report (--out).

Reads the official masters (Skyrim, Update, Dawnguard, HearthFires, Dragonborn; later records win) and the archives:
  * the world record: every subrecord (default water NAM2, LOD water NAM3, DNAM default land / water heights ...);
  * every cell of the world: DATA flags (0x2 has water), XCLW water level, XCWT water type, any other field, grouped
    by water type and by level (at the world's default water height = sea level; else inland);
  * every WATR record: subrecord list, texture paths, flags, NAM0 / NAM1 velocities (xEdit TES5 names);
  * placed references in the world whose base is water-ish: activators with a water type (WNAM), and any base whose
    EditorID or model names water, river, rapid, foam, falls, stream, whitewater, fluid, mist or splash;
  * archive / loose files under textures\\water and any file with "flow" in its name.
Field meanings follow xEdit's TES5 definitions (supported); counts are measured.

  python -I scripts/terrain/skyrim_water_survey.py --skyrim-data "<Skyrim SE>\\Data" [--world Tamriel] [--out r.json]
"""
import argparse
import collections
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from fo4sf import bsa, fo4land, skyrimrefs  # noqa: E402

WATERISH = re.compile(r"water|river|rapid|foam|falls|stream|whitewater|fluid|mist|splash", re.I)
NO_WATER = 0x7F7FFFFF                         # XCLW / DNAM bit pattern for "no water" (as fo4land reads it)


def masters_of(p):
    return [fo4land.zstring(d) for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, 0)) if s == b"MAST"]


def keyer(masters, name):
    def key(fid):
        i = fid >> 24
        return skyrimrefs.formkey(fid, masters[i] if i < len(masters) else name)
    return key


def f32(d, off=0):
    if len(d) < off + 4 or struct.unpack_from("<I", d, off)[0] == NO_WATER:
        return None
    v = struct.unpack_from("<f", d, off)[0]
    return None if abs(v) > 1e30 else round(v, 3)


def strings_in(d: bytes):
    """Printable path-like strings in a subrecord (texture names)."""
    return [s.decode("cp1252") for s in re.findall(rb"[ -~]{5,}", bytes(d)) if b"." in s or b"\\" in s]


def read_records(p, key, sigs, out):
    """{formkey: (sig, header flags, [(sub sig, bytes)])} for top-level records of `sigs`; later plugins override."""
    want = {s.encode() for s in sigs}
    for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
        if item[0] != "GRUP" or item[3] not in want:
            continue
        for typ, off, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
            if typ == "GRUP":
                continue
            k = key(fid)
            if flags & skyrimrefs.DELETED:
                out.pop(k, None)
                continue
            out[k] = (typ.decode(), flags, [(s.decode("ascii", "replace"), bytes(d))
                                           for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off))])


def find_world(p, edid):
    """(WRLD formid, WRLD fields, children group start, end) or None."""
    for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
        if item[0] == "GRUP" and item[3] == b"WRLD":
            cur = None
            for sub in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
                if sub[0] != "GRUP":
                    typ, off, _f, fid = sub
                    if typ == b"WRLD":
                        fields = list(fo4land.iter_subrecords(fo4land.record_data(p.buf, off)))
                        e = next((fo4land.zstring(d) for s, d in fields if s == b"EDID"), "")
                        cur = (fid, fields) if e.lower() == edid.lower() else None
                elif cur is not None and sub[4] == 1:
                    return cur[0], cur[1], sub[1] + 24, sub[2]
    return None


def walk_world(p, start, end, key, cells, refs, cell=None):
    for item in fo4land.iter_items(p.buf, start, end):
        if item[0] == "GRUP":
            _g, off, gend, label, gtype = item
            # cell children groups (6) carry the cell id; block groups (4, 5) do not change the current cell
            walk_world(p, off + 24, gend, key, cells, refs,
                       key(struct.unpack("<I", label)[0]) if gtype in (6, 8, 9, 10) else cell)
            continue
        typ, off, flags, fid = item
        if typ == b"CELL":
            k = key(fid)
            if flags & skyrimrefs.DELETED:
                cells.pop(k, None)
                continue
            fields = [(s.decode("ascii", "replace"), bytes(d))
                      for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off))]
            cells[k] = fields
        elif typ == b"REFR":
            k = key(fid)
            if flags & skyrimrefs.DELETED:
                refs.pop(k, None)
                continue
            base, pos = None, None
            for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off)):
                if s == b"NAME" and len(d) >= 4:
                    base = key(struct.unpack_from("<I", d)[0])
                elif s == b"DATA" and len(d) >= 12:
                    pos = [round(v, 1) for v in struct.unpack_from("<3f", d)]
            refs[k] = {"base": base, "pos": pos, "cell": cell}


def cell_info(fields, key):
    d = {s: v for s, v in fields}
    xy = struct.unpack_from("<ii", d["XCLC"]) if len(d.get("XCLC", b"")) >= 8 else None
    flags = d.get("DATA", b"\0")
    flags = flags[0] | ((flags[1] << 8) if len(flags) >= 2 else 0)
    wtype = key(struct.unpack_from("<I", d["XCWT"])[0]) if len(d.get("XCWT", b"")) >= 4 else None
    level = f32(d["XCLW"]) if "XCLW" in d else "default"
    return {"xy": xy, "flags": flags, "has_water": bool(flags & 2), "level": level, "type": wtype,
            "edid": fo4land.zstring(d["EDID"]) if "EDID" in d else "", "sigs": sorted(d)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--world", default="Tamriel")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    recs, cells, refs, world = {}, {}, {}, None
    for name in skyrimrefs.LOAD_ORDER:
        path = os.path.join(a.skyrim_data, name)
        if not os.path.isfile(path):
            continue
        with fo4land.Plugin(path) as p:
            key = keyer(masters_of(p), name)
            read_records(p, key, ("WATR", "ACTI", "STAT", "MSTT", "TREE"), recs)
            w = find_world(p, a.world)
            if w:
                world = (name, [(s.decode("ascii", "replace"), bytes(d)) for s, d in w[1]], key)
                walk_world(p, w[2], w[3], key, cells, refs)
        print(f"read {name}: {len(cells):,} cells, {len(refs):,} references so far")
    if world is None:
        sys.exit(f"no world {a.world}")
    key = world[2]
    rep = {"world": a.world}

    # --- world record
    wf = dict(world[1])
    wrep = {"subrecords": [s for s, _d in world[1]]}
    for s in ("NAM2", "NAM3"):
        if len(wf.get(s, b"")) >= 4:
            fk = key(struct.unpack_from("<I", wf[s])[0])
            wrep[s] = {"water": fk, "edid": next((fo4land.zstring(d) for ss, d in recs.get(fk, ("", 0, []))[2]
                                                  if ss == "EDID"), "")}
    if "NAM4" in wf:
        wrep["NAM4_lod_water_height"] = f32(wf["NAM4"])
    if len(wf.get("DNAM", b"")) >= 8:
        wrep["DNAM_default_land_height"], wrep["DNAM_default_water_height"] = f32(wf["DNAM"]), f32(wf["DNAM"], 4)
    rep["world_record"] = wrep
    sea = wrep.get("DNAM_default_water_height")

    # --- cells
    edid_of = {k: next((fo4land.zstring(d) for s, d in v[2] if s == "EDID"), "") for k, v in recs.items()}
    by_type, by_kind, other_sigs = collections.Counter(), collections.Counter(), collections.Counter()
    levels = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    for k, fields in cells.items():
        c = cell_info(fields, key)
        if c["xy"] is None:
            continue
        for s in c["sigs"]:
            other_sigs[s] += 1
        if not c["has_water"]:
            by_kind["no water flag"] += 1
            continue
        # no XCLW, or XCLW 0x7F7FFFFF: the cell uses the world's default water height (DNAM)
        lv = sea if c["level"] in ("default", None) else c["level"]
        kind = "sea level" if (lv is not None and sea is not None and abs(lv - sea) < 1.0) else \
            "no level" if lv is None else "own level"
        t = edid_of.get(c["type"], c["type"] or "(none: world default)")
        by_kind[kind] += 1
        by_type[(kind, t)] += 1
        levels[t][lv if lv is None else round(lv / 70.0, 1)] += 1      # metres (70 units per metre, as our pipeline)
        if len(examples[(kind, t)]) < 4:
            examples[(kind, t)].append({"cell": c["xy"], "edid": c["edid"], "level_units": lv})
    rep["cells"] = {"by_kind": dict(by_kind),
                    "by_kind_and_type": [[k, t, n] for (k, t), n in by_type.most_common()],
                    "examples": {f"{k} | {t}": v for (k, t), v in examples.items()},
                    "levels_m_per_type_top": {t: c.most_common(12) for t, c in levels.items()},
                    "cell_subrecords": dict(other_sigs)}

    # --- water types used + every WATR
    used = {t for (_k, t) in by_type} | {wrep.get("NAM2", {}).get("edid"), wrep.get("NAM3", {}).get("edid")}
    watr = {}
    for k, (sig, flags, fields) in recs.items():
        if sig != "WATR":
            continue
        e = edid_of[k]
        d = {}
        for s, v in fields:
            d.setdefault(s, []).append(v)
        info = {"formkey": k, "subrecords": [s for s, _v in fields], "textures": sorted({t for s, v in fields
                                                                                         for t in strings_in(v)})}
        for s in ("NAM0", "NAM1"):
            if s in d and len(d[s][0]) >= 12:
                info[s] = [round(x, 3) for x in struct.unpack_from("<3f", d[s][0])]
        if "FNAM" in d:
            info["FNAM"] = d["FNAM"][0].hex()
        if "DNAM" in d:
            info["DNAM_bytes"] = len(d["DNAM"][0])
        info["used_in_world_cells"] = e in used
        watr[e] = info
    rep["watr"] = dict(sorted(watr.items(), key=lambda kv: not kv[1]["used_in_world_cells"]))

    # --- placed water-ish references
    placed = collections.Counter()
    acti_water = collections.Counter()
    for r in refs.values():
        b = recs.get(r["base"])
        if not b:
            continue
        sig, _fl, fields = b
        e = edid_of.get(r["base"], "")
        model = next((fo4land.zstring(v) for s, v in fields if s == "MODL"), "")
        wnam = next((v for s, v in fields if s == "WNAM" and len(v) >= 4), None) if sig == "ACTI" else None
        if wnam is not None:
            wt = edid_of.get(key(struct.unpack_from("<I", wnam)[0]), "?")
            acti_water[(e, wt, model)] += 1
        elif WATERISH.search(e) or WATERISH.search(model):
            placed[(sig, e, model)] += 1
    rep["placed_water_activators"] = [[e, wt, m, n] for (e, wt, m), n in acti_water.most_common()]
    rep["placed_waterish"] = [[s, e, m, n] for (s, e, m), n in placed.most_common(80)]
    rep["placed_waterish_total"] = sum(placed.values())

    # --- files
    arch = bsa.SkyrimArchives(a.skyrim_data)
    names = set()
    for ar in arch.archives:
        names.update(ar.names)
    water_tex = sorted(n for n in names if n.startswith("textures\\water\\"))
    flow = sorted(n for n in names if "flow" in n.rsplit("\\", 1)[-1])
    rep["files"] = {"textures_water": len(water_tex), "textures_water_list": water_tex[:80],
                    "flow_named": len(flow), "flow_named_list": flow[:80]}

    text = json.dumps(rep, indent=1, default=str)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print("report:", a.out)
    print("world:", wrep)
    print("cells:", dict(by_kind))
    for (k, t), n in by_type.most_common(15):
        print(f"  {k} | {t}: {n:,}")
    print("water activators placed:", sum(acti_water.values()), "waterish placed:", rep["placed_waterish_total"])
    print("textures\\water files:", len(water_tex), "flow-named files:", len(flow))


if __name__ == "__main__":
    main()
