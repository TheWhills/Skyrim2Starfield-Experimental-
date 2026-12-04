r"""Test (2026-12-04): object LOD draws the snow version of every object that has one up close (snow_bake.py), and
nothing else changes. Edits the staged exterior's existing object LOD files in place (the set of objects, the plain
models of everything else, levels and layout stay as they are; docs/terrain/skyrim-objects.md "Snow in object LOD
test"); `restore` puts the files back exactly.

    apply    backs the LOD files up once (<staging>\lod_backup_before_snow, listed by Data\<world>.objectlod.json),
             then in every LOD block moves each instance that stands where a snow_bake reference stands (same
             position and scale, float32) from its old base to the reference's snow base (FormID + model hashes).
             Files nothing moved in are not rewritten. Run again after a new snow_bake: it starts from the backup.
    restore  copies the backed-up LOD files back.

    python -I scripts\terrain\object_lod_snow_test.py apply|restore --staging C:\Modding\staging\skyrim_all
Reinstall afterwards (tools/owner/lod_snow_test.ps1 does both). The plugin is not touched: the snow bases exist.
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

BACKUP_DIR = "lod_backup_before_snow"
SNOW = "|snow:"


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def place_key(pos, scale) -> bytes:
    """Position and scale as object LOD stores them (float32), the identity of an instance."""
    return struct.pack("<4f", pos[0], pos[1], pos[2], scale)


def snow_targets(objects: dict, formids: dict, plugin_index: int) -> dict:
    """{place_key: (raw snow base FormID, model hashes)} for every reference on a snow_bake variant."""
    out = {}
    for r in objects["refs"]:
        b = objects["bases"][r["base"]]
        if SNOW not in (b.get("source") or "") or b["edid"] not in formids["bases"]:
            continue
        fid = (plugin_index << 24) | int(formids["bases"][b["edid"]], 16)
        out[place_key(r["pos"], float(r.get("scale") or 1.0))] = (fid, objectlod.model_hashes(b["model"]))
    return out


def retarget(entries: dict, targets: dict) -> tuple:
    """entries {raw FormID: (hashes, [instance bytes])} -> (new entries sorted by FormID, instances moved)."""
    out, moved = {}, 0
    for fid, (h, inst) in entries.items():
        for i in inst:
            t = targets.get(i[48:64])
            if t and t[0] != fid:
                out.setdefault(t[0], (t[1], []))[1].append(i)
                moved += 1
            else:
                out.setdefault(fid, (h, []))[1].append(i)
    return dict(sorted(out.items())), moved


def lod_files(staging: str, world: str) -> list:
    manifest = os.path.join(staging, "Data", f"{world.lower()}.objectlod.json")
    if not os.path.isfile(manifest):
        sys.exit(f"no object LOD manifest {manifest}")
    return [rel for rel in load(manifest) if rel.lower().endswith(".nif")]


def put(dst: str, data: bytes):
    if os.path.exists(dst):                    # staging files may be hard links: never write through one
        os.remove(dst)
    with open(dst, "wb") as f:
        f.write(data)


def cmd_apply(a, world):
    data = os.path.join(a.staging, "Data")
    backup = os.path.join(a.staging, BACKUP_DIR)
    files = lod_files(a.staging, world)
    if not os.path.isdir(backup):
        for rel in files:
            dst = os.path.join(backup, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(data, *rel.split("/")), dst)
        print(f"backed up {len(files):,} LOD files to {backup}")
    objects = load(os.path.join(a.staging, "objects.json"))
    formids = load(os.path.join(a.staging, "formids.json"))
    prm = load(os.path.join(a.staging, "overlays_params.json"))
    with open(os.path.join(a.staging, prm["plugin"]), "rb") as f:
        _c, _n, masters = esm_patch.header(f.read(4096))
    targets = snow_targets(objects, formids, masters)
    rep = Counter()
    for rel in files:
        src = open(os.path.join(backup, *rel.split("/")), "rb").read()
        block = nifmod.parse(src).blocks[0]
        entries = objectlod.parse_node(block)
        if objectlod.nif_bytes(objectlod.node_bytes(entries)) != src:
            sys.exit(f"{rel}: our writer does not reproduce this file; nothing changed after it")
        new, moved = retarget(entries, targets)
        rep["instances"] += sum(len(v[1]) for v in entries.values())
        out = objectlod.nif_bytes(objectlod.node_bytes(new)) if moved else src
        dst = os.path.join(data, *rel.split("/"))
        if open(dst, "rb").read() != out:
            put(dst, out)
            rep["files rewritten"] += 1
        rep["instances on snow models"] += moved
        rep["files with snow"] += bool(moved)
    print(f"{len(targets):,} snow references; {rep['instances on snow models']:,} of {rep['instances']:,} LOD "
          f"instances now draw the snow model, in {rep['files with snow']:,} of {len(files):,} files "
          f"({rep['files rewritten']:,} rewritten)")


def cmd_restore(a, world):
    data = os.path.join(a.staging, "Data")
    backup = os.path.join(a.staging, BACKUP_DIR)
    if not os.path.isdir(backup):
        sys.exit(f"no backup {backup}: nothing to restore")
    n = 0
    for rel in lod_files(a.staging, world):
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
    a = ap.parse_args(argv)
    world = load(os.path.join(a.staging, "overlays_params.json"))["overlays"][0]["world"]
    (cmd_apply if a.cmd == "apply" else cmd_restore)(a, world)
    return 0


if __name__ == "__main__":
    sys.exit(main())
