r"""Test (2026-12-07): Tamriel's river water in object LOD (owner: "i want our rivers to show up through LOD ideally the
same way the oceans do"; docs/terrain/skyrim-tamriel.md "River water in object LOD"). Starfield's own object LOD never
lists a water activator (verified: 4,445 of its 4,448 object LOD files, 1,448,415 instances, 0 of the 42 water
activators; activators as such do occur), so what the game draws for one far away is unknown: real water, the water
mesh's placeholder material, or nothing. This adds every river piece (make_skyrim_objects.py lod --river-water) to the
staged exterior's existing object LOD files at --levels, as its own base (river_water_type.py's SKY_RiverWater when
the staging was patched, else vanilla Water16mClearLake) with the activator's model, Water\Water16m.nif.

    apply    backs the LOD files up once (<staging>\lod_backup_before_river), then from that backup adds the river
             instances to the block files that exist (a block without a file is counted, not created). Run again:
             starts from the backup.
    restore  copies the backed-up LOD files back.

    python -I scripts\terrain\river_lod_test.py apply|restore --staging C:\Modding\staging\skyrim_all [--levels 1,2,4]
Reinstall afterwards (tools/owner/river_lod_test.ps1 does both). The plugin is not touched. lod_snow_test.ps1 rewrites
these files from its own backup: run it before this test, not after.
"""
import argparse
import json
import os
import shutil
import struct
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

from fo4sf import esm_patch, nif as nifmod, objectlod  # noqa: E402

BACKUP_DIR = "lod_backup_before_river"
RIVER_EDID = "SKY_RiverWaterVanilla"                 # skyrimsea.VANILLA_WATER_EDID
RIVER_SRC = "river_water_vanilla:"
WATER16M_MODEL = "water\\water16m.nif"               # Water16mClearLake's MODL, relative to meshes\


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def river_base(objects: dict, plugin_index: int) -> tuple:
    """(raw base FormID as object LOD stores it, label): our patched copy if any, else the vanilla activator (master 0
    = Starfield.esm)."""
    b = next((b for b in objects["bases"] if b.get("edid") == RIVER_EDID), None)
    if b is None:
        raise ValueError(f"no {RIVER_EDID} in objects.json (built without lod --river-water)")
    if b.get("patched_base"):
        return (plugin_index << 24) | int(b["patched_base"], 16), f"SKY_RiverWater {b['patched_base']}"
    return int(b["vanilla"], 16), f"vanilla {b['vanilla']}"


def river_instances(objects: dict) -> list:
    """[(cell, instance bytes)] of every river piece."""
    out = []
    for r in objects["refs"]:
        if (r.get("src") or "").startswith(RIVER_SRC):
            out.append((objectlod.cell_of(r["pos"]),
                        objectlod.instance_bytes(r["pos"], r.get("rot") or [0, 0, 0], float(r.get("scale") or 1.0))))
    return out


def add_rivers(files: dict, origin, levels, fid: int, hashes, rivers) -> tuple:
    """files {(level, bx, by): entries (objectlod.parse_node)} -> ({key: new entries} for the files that changed,
    Counter). The river base goes in sorted among the file's bases, as objectlod.plan writes them."""
    out, rep = {}, Counter()
    for cell, inst in rivers:
        for level in levels:
            key = (level,) + objectlod.block_of(cell, origin, level)
            if key not in files:
                rep[f"level {level}: no LOD file for the block (left out)"] += 1
                continue
            entries = out.get(key)
            if entries is None:
                entries = out[key] = {k: (h, list(i)) for k, (h, i) in files[key].items()}
            if fid in entries and entries[fid][0] != hashes:
                raise ValueError(f"base {fid:08X} already in {key} with another model")
            entries.setdefault(fid, (hashes, []))[1].append(inst)
            rep[f"level {level}"] += 1
    return {k: dict(sorted(v.items())) for k, v in out.items()}, rep


def lod_files(staging: str, world: str) -> dict:
    """{(world file name, level, bx, by): rel path} from the LOD manifest (the LOD is written under more than one world
    name: SKYTamriel and SKY_Tamriel)."""
    manifest = os.path.join(staging, "Data", f"{world.lower()}.objectlod.json")
    if not os.path.isfile(manifest):
        sys.exit(f"no object LOD manifest {manifest}")
    out = {}
    for rel in load(manifest):
        if rel.lower().endswith(".nif"):
            name, level, bx, by = os.path.basename(rel)[:-4].rsplit(".", 3)
            out[(name.lower(), int(level), int(bx), int(by))] = rel
    return out


def put(dst: str, data: bytes):
    if os.path.exists(dst):                    # staging files may be hard links: never write through one
        os.remove(dst)
    with open(dst, "wb") as f:
        f.write(data)


def cmd_apply(a):
    prm = load(os.path.join(a.staging, "overlays_params.json"))
    world = prm["overlays"][0]["world"]
    data = os.path.join(a.staging, "Data")
    backup = os.path.join(a.staging, BACKUP_DIR)
    files = lod_files(a.staging, world)
    lodset = next(rel for rel in load(os.path.join(data, f"{world.lower()}.objectlod.json")) if rel.endswith(".lod"))
    with open(os.path.join(data, *lodset.split("/")), "rb") as f:
        x0, y0, _side = struct.unpack("<3i", f.read(12))
    if not os.path.isdir(backup):
        for rel in files.values():
            dst = os.path.join(backup, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(data, *rel.split("/")), dst)
        print(f"backed up {len(files):,} LOD files to {backup}")
    objects = load(os.path.join(a.staging, "objects.json"))
    with open(os.path.join(a.staging, prm["plugin"]), "rb") as f:
        _c, _n, masters = esm_patch.header(f.read(4096))
    fid, label = river_base(objects, masters)
    rivers = river_instances(objects)
    wanted = {(lv,) + objectlod.block_of(c, (x0, y0), lv) for c, _i in rivers for lv in a.levels}
    new, rep = {}, Counter()
    for name in sorted({k[0] for k in files}):
        entries = {}
        for key in wanted:
            rel = files.get((name,) + key)
            if rel is None:
                continue
            b = open(os.path.join(backup, *rel.split("/")), "rb").read()
            e = objectlod.parse_node(nifmod.parse(b).blocks[0])
            if objectlod.nif_bytes(objectlod.node_bytes(e)) != b:
                sys.exit(f"{rel}: our writer does not reproduce this file; nothing changed")
            entries[key] = e
        got, r = add_rivers(entries, (x0, y0), a.levels, fid, objectlod.model_hashes(WATER16M_MODEL), rivers)
        new.update({(name,) + k: v for k, v in got.items()})
        rep.update({f"{name} {k}": v for k, v in r.items()})
    for key, rel in files.items():                     # every file from the backup, the river ones rewritten
        out = objectlod.nif_bytes(objectlod.node_bytes(new[key])) if key in new else \
            open(os.path.join(backup, *rel.split("/")), "rb").read()
        dst = os.path.join(data, *rel.split("/"))
        if open(dst, "rb").read() != out:
            put(dst, out)
            rep["files rewritten"] += 1
    print(f"{len(rivers):,} river pieces, base {label} ({fid:08X}), model {WATER16M_MODEL}; "
          + "; ".join(f"{k}: {v:,}" for k, v in sorted(rep.items())))


def cmd_restore(a):
    prm = load(os.path.join(a.staging, "overlays_params.json"))
    data = os.path.join(a.staging, "Data")
    backup = os.path.join(a.staging, BACKUP_DIR)
    if not os.path.isdir(backup):
        sys.exit(f"no backup {backup}: nothing to restore")
    n = 0
    for rel in lod_files(a.staging, prm["overlays"][0]["world"]).values():
        src = os.path.join(backup, *rel.split("/"))
        dst = os.path.join(data, *rel.split("/"))
        b = open(src, "rb").read()
        if not os.path.exists(dst) or open(dst, "rb").read() != b:
            put(dst, b)
            n += 1
    print(f"restored {n:,} LOD files from {backup}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("apply", "restore"))
    ap.add_argument("--staging", required=True)
    ap.add_argument("--levels", type=lambda v: [int(x) for x in v.replace(",", " ").split()], default=[1, 2, 4])
    a = ap.parse_args(argv)
    return cmd_apply(a) if a.cmd == "apply" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
