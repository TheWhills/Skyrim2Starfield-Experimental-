"""Read-only survey: which of Tamriel's placed objects Skyrim itself draws in distant LOD, against what our object LOD
(make_skyrim_objects.py lod, src/fo4sf/objectlod.py) puts in today. Writes nothing but the report (--out).

Reads the official masters (Skyrim, Update, Dawnguard, HearthFires, Dragonborn; later records win):
  * base records: record header flags (STAT/TREE/... 0x8000 = "Has Distant LOD" in xEdit's TES5 definitions), STAT MNAM
    (4 x 260-byte LOD model paths, levels 0..3), and whether those LOD models exist in the archives / loose files;
  * Tamriel's placed references: base, record flags (0x8000 "Visible When Distant", 0x10000 "Is Full LOD" in xEdit's
    TES5 REFR flags), deleted / disabled;
  * Skyrim's own shipped LOD: meshes\\terrain\\tamriel\\objects\\*.bto, trees\\*.btt, lodsettings\\tamriel.lod,
    textures\\terrain\\lodgen\\* (tree billboards), counted from the archives;
  * our staged objects.json (refs carry their Skyrim source formkey) with the current size / plant filter.
The flag meanings come from xEdit's definitions (supported, not verified here); the counts are measured.

  python -I scripts/terrain/skyrim_lod_survey.py --skyrim-data "<Skyrim SE>\\Data" [--staging <staged exterior>]
      [--out report.json]
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from fo4sf import bsa, fo4land, objectlod, skyrimrefs  # noqa: E402

HAS_DISTANT_LOD = 0x8000           # base record header flag (STAT, TREE, MSTT, ACTI, ...)
VISIBLE_DISTANT = 0x8000           # REFR record header flag
IS_FULL_LOD = 0x10000              # REFR record header flag
BASE_SIGS = ("STAT", "MSTT", "TREE", "FLOR", "SCOL", "ACTI", "FURN", "DOOR", "CONT", "LIGH")


def masters_of(p):
    return [fo4land.zstring(d) for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, 0)) if s == b"MAST"]


def keyer(masters, name):
    def key(fid):
        i = fid >> 24
        return skyrimrefs.formkey(fid, masters[i] if i < len(masters) else name)
    return key


def read_bases(p, key, out):
    want = {s.encode() for s in BASE_SIGS}
    for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
        if item[0] != "GRUP" or item[3] not in want:
            continue
        for typ, off, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
            if typ == "GRUP":
                continue
            if flags & skyrimrefs.DELETED:
                out.pop(key(fid), None)
                continue
            edid, model, mnam = "", "", None
            for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off)):
                if s == b"EDID":
                    edid = fo4land.zstring(d)
                elif s == b"MODL" and not model:
                    model = fo4land.zstring(d)
                elif s == b"MNAM" and typ == b"STAT" and len(d) >= 4 * 260:
                    mnam = [fo4land.zstring(d[i * 260:(i + 1) * 260]) for i in range(4)]
            out[key(fid)] = {"sig": typ.decode(), "edid": edid, "model": model, "flags": flags, "mnam": mnam}


def find_world(p, edid):
    for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
        if item[0] == "GRUP" and item[3] == b"WRLD":
            wfid = None
            for sub in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
                if sub[0] != "GRUP":
                    typ, off, _f, fid = sub
                    if typ == b"WRLD":
                        e = next((fo4land.zstring(d) for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off))
                                  if s == b"EDID"), "")
                        wfid = fid if e.lower() == edid.lower() else None
                elif wfid is not None and sub[4] == 1:
                    return sub[1] + 24, sub[2]
    return None


def walk_refs(p, start, end, key, out):
    for item in fo4land.iter_items(p.buf, start, end):
        if item[0] == "GRUP":
            walk_refs(p, item[1] + 24, item[2], key, out)
            continue
        typ, off, flags, fid = item
        if typ != b"REFR":
            continue
        k = key(fid)
        if flags & skyrimrefs.DELETED:
            out.pop(k, None)
            continue
        base = None
        for s, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off)):
            if s == b"NAME" and len(d) >= 4:
                base = key(struct.unpack_from("<I", d)[0])
                break
        out[k] = {"base": base, "flags": flags}


def read_btt(d: bytes) -> dict:
    """Skyrim tree LOD block (.btt) -> {reference FormID: tree type}. Layout (verified: all 329 Tamriel files parse
    to their last byte): u32 type count; per type u32 type index (the .lst atlas entry), u32 instance count, then
    32 bytes per instance: f32 x, y, z, f32 rotation, f32 scale, u32 reference FormID, u32 0, u32 0."""
    out, o = {}, 4
    for _ in range(struct.unpack_from("<I", d, 0)[0]):
        t, c = struct.unpack_from("<II", d, o)
        o += 8
        for _ in range(c):
            out[struct.unpack_from("<I", d, o + 20)[0]] = t
            o += 32
    if o != len(d):
        raise ValueError(f"btt: {len(d) - o} bytes left over")
    return out


def archive_lod_files(data_dir):
    arch = bsa.SkyrimArchives(data_dir)
    names = set()
    for a in arch.archives:
        names.update(a.names)
    for root, _d, files in os.walk(data_dir):       # loose files (mods may add LOD)
        rel = os.path.relpath(root, data_dir).lower()
        if rel.startswith(("meshes\\terrain", "meshes\\lod", "lodsettings", "textures\\terrain\\lodgen")):
            names.update(bsa.norm(os.path.join(rel, f)) for f in files)
    return arch, names


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--world", default="Tamriel")
    ap.add_argument("--staging", default="", help="staged exterior (objects.json) to compare our object LOD with")
    ap.add_argument("--sizes", default="8,12,24,48", help="our --object-lod-sizes, for the comparison")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    bases, refs = {}, {}
    for name in skyrimrefs.LOAD_ORDER:
        path = os.path.join(a.skyrim_data, name)
        if not os.path.isfile(path):
            continue
        with fo4land.Plugin(path) as p:
            key = keyer(masters_of(p), name)
            read_bases(p, key, bases)
            span = find_world(p, a.world)
            if span:
                walk_refs(p, span[0], span[1], key, refs)
        print(f"read {name}: {len(bases):,} bases, {len(refs):,} {a.world} references so far")

    arch, files = archive_lod_files(a.skyrim_data)
    rep = {"world": a.world}

    # --- base records
    per_sig = collections.defaultdict(collections.Counter)
    mnam_missing, mnam_examples = collections.Counter(), []
    for k, b in bases.items():
        c = per_sig[b["sig"]]
        c["records"] += 1
        if b["flags"] & HAS_DISTANT_LOD:
            c["has_distant_lod_flag"] += 1
        if b["mnam"] is not None:
            c["with_mnam"] += 1
            if any(b["mnam"]):
                c["with_mnam_paths"] += 1
                for lvl, m in enumerate(b["mnam"]):
                    if m and ("meshes\\" + bsa.norm(m)) not in files and bsa.norm(m) not in files:
                        mnam_missing[lvl] += 1
                if len(mnam_examples) < 15 and b["flags"] & HAS_DISTANT_LOD:
                    mnam_examples.append({"base": k, "edid": b["edid"], "model": b["model"], "mnam": b["mnam"]})
        if b["flags"] & HAS_DISTANT_LOD and not (b["mnam"] and any(b["mnam"])):
            c["flag_without_lod_models"] += 1
    rep["bases"] = {s: dict(c) for s, c in sorted(per_sig.items())}
    rep["mnam_paths_missing_in_archives_per_level"] = dict(mnam_missing)
    rep["mnam_examples"] = mnam_examples

    # --- references of the world
    by_class = collections.Counter()
    sig_counts = collections.defaultdict(collections.Counter)
    in_skyrim_lod = set()
    for k, r in refs.items():
        b = bases.get(r["base"])
        if b is None:
            continue
        sc = sig_counts[b["sig"]]
        sc["refs"] += 1
        has_flag = bool(b["flags"] & HAS_DISTANT_LOD)
        has_models = bool(b["mnam"] and any(b["mnam"]))
        if has_flag:
            sc["base_has_distant_lod"] += 1
        if has_flag and has_models:
            sc["base_flag_and_lod_models"] += 1
        if r["flags"] & VISIBLE_DISTANT:
            sc["ref_visible_when_distant"] += 1
        if r["flags"] & IS_FULL_LOD:
            sc["ref_is_full_lod"] += 1
        if r["flags"] & skyrimrefs.DISABLED:
            sc["ref_initially_disabled"] += 1
        # object LOD (.bto): base flagged with LOD models, or the reference marked Visible When Distant (supported:
        # the .bto are merged meshes without reference ids, so this is the record-side rule, not read from them)
        if b["sig"] != "TREE" and ((has_flag and has_models) or r["flags"] & VISIBLE_DISTANT):
            in_skyrim_lod.add(k)
    rep["references"] = {s: dict(c) for s, c in sorted(sig_counts.items())}

    # --- Skyrim's own shipped LOD files for this world
    w = a.world.lower()
    pre = {"objects_bto": f"meshes\\terrain\\{w}\\objects\\", "trees_btt": f"meshes\\terrain\\{w}\\trees\\",
           "terrain_btr": f"meshes\\terrain\\{w}\\{w}.", "lodgen_billboards": "textures\\terrain\\lodgen\\",
           "lod_textures": f"textures\\terrain\\{w}\\"}
    shipped = {}
    for label, prefix in pre.items():
        hits = [n for n in files if n.startswith(prefix)]
        ext = collections.Counter(os.path.splitext(n)[1] for n in hits)
        shipped[label] = {"files": len(hits), "extensions": dict(ext), "examples": sorted(hits)[:5]}
    shipped["lodsettings"] = sorted(n for n in files if n.startswith("lodsettings\\") and w in n)
    lod = arch._read(f"lodsettings\\{w}.lod")
    if lod:
        shipped["lodsettings_bytes"] = lod.hex()
    btt = next((n for n in sorted(files) if n.startswith(pre["trees_btt"]) and n.endswith(".btt")), None)
    if btt:
        d = arch._read(btt)
        shipped["btt_sample"] = {"name": btt, "size": len(d), "head_hex": d[:96].hex()}
    # tree billboards: textures\terrain\lodgen\<plugin>\<tree model>_<formid>.dds (name layout to check)
    bb = [n for n in files if n.startswith(pre["lodgen_billboards"])]
    shipped["lodgen_billboard_examples"] = sorted(bb)[:10]
    rep["shipped"] = shipped

    # trees: Skyrim's tree LOD lists each tree reference by FormID (verified: every shipped .btt parses to the byte)
    tree_refs = {}
    for n in sorted(files):
        if n.startswith(pre["trees_btt"]) and n.endswith(".btt"):
            tree_refs.update(read_btt(arch._read(n)))
    names = list(skyrimrefs.LOAD_ORDER)
    per_base, unmatched = collections.Counter(), 0
    for rid in tree_refs:
        k = skyrimrefs.formkey(rid, names[rid >> 24] if (rid >> 24) < len(names) else "?")
        r = refs.get(k)
        if r is None:
            unmatched += 1
            continue
        in_skyrim_lod.add(k)
        per_base[bases.get(r["base"], {}).get("edid")] += 1
    placed = collections.Counter(bases[r["base"]]["edid"] for r in refs.values()
                                 if r["base"] in bases and bases[r["base"]]["sig"] == "TREE")
    rep["trees"] = {"btt_references": len(tree_refs), "unmatched": unmatched, "tree_refs_placed": sum(placed.values()),
                    "bases_in_tree_lod": {e: [n, placed.get(e, 0)] for e, n in per_base.most_common()},
                    "placed_tree_bases_not_in_tree_lod": [[e, n] for e, n in placed.most_common() if e not in per_base]}

    # --- our staged object LOD
    if a.staging:
        o = json.load(open(os.path.join(a.staging, "objects.json"), encoding="utf-8"))
        sizes = [float(v) for v in a.sizes.split(",")]
        ours = collections.Counter()
        missing_ex = collections.Counter()
        extra_ex = collections.Counter()
        for r in o["refs"]:
            src = r.get("src")
            b = o["bases"][r["base"]]
            size = objectlod.base_size(b)
            size = None if size is None else size * float(r.get("scale") or 1.0)
            plant = objectlod.is_plant(b)
            ours_in = (not plant) and size is not None and size >= min(sizes)
            sky_in = src in in_skyrim_lod
            ours["both" if ours_in and sky_in else "ours_only" if ours_in else "skyrim_only" if sky_in else "neither"] += 1
            if sky_in and not ours_in:
                missing_ex[("plant " if plant else "") + (bases.get(refs.get(src, {}).get("base"), {}).get("edid") or b["edid"])] += 1
            if ours_in and not sky_in:
                extra_ex[bases.get(refs.get(src, {}).get("base"), {}).get("edid") or b["edid"]] += 1
        rep["ours_vs_skyrim"] = {"counts": dict(ours), "skyrim_lod_but_not_ours_top": missing_ex.most_common(40),
                                 "ours_but_not_skyrim_lod_top": extra_ex.most_common(40)}

    text = json.dumps(rep, indent=1)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print("report:", a.out)
    for s, c in rep["references"].items():
        print(f"{s}: {c}")
    print("trees:", {k: v for k, v in rep["trees"].items() if k != "placed_tree_bases_not_in_tree_lod"})
    for k in ("objects_bto", "trees_btt", "lodgen_billboards"):
        print(k, rep["shipped"][k]["files"], rep["shipped"][k]["extensions"])
    if "ours_vs_skyrim" in rep:
        print("ours vs skyrim:", rep["ours_vs_skyrim"]["counts"])


if __name__ == "__main__":
    main()
