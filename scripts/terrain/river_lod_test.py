r"""Test (2026-12-07): Tamriel's river water in object LOD (owner: "i want our rivers to show up through LOD ideally the
same way the oceans do"; docs/terrain/skyrim-tamriel.md "River water in object LOD"). Starfield's own object LOD never
lists a water activator (verified: 4,445 of its 4,448 object LOD files, 1,448,415 instances, 0 of the 42 water
activators; activators as such do occur), so what the game draws for one far away is unknown: real water, the water
mesh's placeholder material, or nothing. This adds every river piece (make_skyrim_objects.py lod --river-water) to the
staged exterior's existing object LOD files at --levels.
  round 1 (--surface water): the piece's own base (river_water_type.py's SKY_RiverWater, else vanilla
           Water16mClearLake) with Water\Water16m.nif. Owner, in game: the rivers drew far away in the right places,
           magenta (the mesh's placeholder material has nothing to draw outside the water system).
  round 2 (--surface own, default): a LOD-only STAT SKY_RiverLOD (one added to the staged plugin, a copy of one of its
           STATs with its own EditorID and model) with our own 16 m surface, 0.1 m under the water level: the distant
           sea's material (skyrimsea.write_material: flat colour, tiling wave normals, low roughness), --colour /
           --roughness.
  round 3 (owner on round 2: "water looks like static"): the surface's waves scroll one 16 m tile every
           --scroll-seconds (default 20; 0 = still) with a looping UV-offset controller in its .mat
           (convert_material.add_uv_scroll, built like vanilla NATerminalSignage02_Animated01.mat). Whether object LOD
           runs material controllers is what this round tests.

    apply    backs the LOD files up once (<staging>\lod_backup_before_river), then from that backup adds the river
             instances to the block files that exist (a block without a file is counted, not created). Run again:
             starts from the backup and reuses SKY_RiverLOD.
    restore  copies the backed-up LOD files back and removes the surface's files; SKY_RiverLOD stays in the plugin,
             unused.

    python -I scripts\terrain\river_lod_test.py apply --staging C:\Modding\staging\skyrim_all --content-resources <zip> ^
        --texconv <exe> [--levels 1,2,4] [--colour 2,5,6] [--roughness 60] [--scroll-seconds 20] [--wave-slope 0.3] [--surface own|water]
    python -I scripts\terrain\river_lod_test.py restore --staging C:\Modding\staging\skyrim_all
Reinstall afterwards (tools/owner/river_lod_test.ps1 does both). lod_snow_test.ps1 rewrites these files from its own
backup: run it before this test, not after.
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
STATE = "river_lod_test.json"                        # in the staging folder: the STAT and the surface's files
RIVER_EDID = "SKY_RiverWaterVanilla"                 # skyrimsea.VANILLA_WATER_EDID
RIVER_SRC = "river_water_vanilla:"
WATER16M_MODEL = "water\\water16m.nif"               # Water16mClearLake's MODL, relative to meshes\
LOD_EDID = "SKY_RiverLOD"
SURFACE_NAME = "riverlod"                            # skyrimsea.MODEL_DIR\riverlod.nif
MAT_REL = "materials/skyrim/distantsea/riverlod.mat"
TEX_REL = "textures/skyrim/distantsea/riverlod"
HALF_M = 8.0                                         # Water16m is 16 m square, centred (skyrimsea.WATER16M)
BELOW_M = 0.1                                        # under the real water where both draw


def write_surface(data: str, content_resources: str, texconv: str, colour, roughness: int,
                  scroll_seconds: float = 0.0, wave_slope: float = 0.6) -> tuple:
    """(model path under meshes\\, [files written, relative to Data, "/"]): the 16 m surface and its material."""
    from fo4sf import convert_static, skyrimsea
    material = skyrimsea.write_material(data, content_resources, texconv, tuple(colour), roughness,
                                        rel=MAT_REL, tex_rel=TEX_REL, wave_slope=wave_slope)
    if scroll_seconds > 0:
        scroll_material(os.path.join(data, *MAT_REL.split("/")), scroll_seconds)
    pos, uv, tris = skyrimsea.quads(-HALF_M, HALF_M, -HALF_M, HALF_M, -BELOW_M, 2 * HALF_M)
    model, _bounds = skyrimsea.write_model(data, SURFACE_NAME, pos, uv, tris, material)
    d, fn = convert_static.mesh_file_path(skyrimsea.mesh_bytes(pos, uv, tris)[0])
    files = [MAT_REL] + [f"{TEX_REL}_{k}.dds" for k in ("color", "normal", "rough")] + \
        ["meshes/" + model.replace("\\", "/"), f"geometries/{d}/{fn}.mesh"]
    return model, files


def scroll_material(path: str, seconds: float):
    """Make the .mat at path scroll its waves along the tile's y once every `seconds`."""
    from fo4sf import convert_material as cm
    with open(path, encoding="utf-8") as f:
        mat = json.load(f)
    cm.add_uv_scroll(mat, seconds)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(cm.dump_mat(mat))


def lod_stat(plugin: bytes, objects: dict, formids: dict, model: str, known=None) -> tuple:
    """(plugin, raw FormID) of the LOD-only STAT: `known` (hex, an earlier run's) when the plugin still has it, else a
    new copy of one of the plugin's own STATs with EditorID LOD_EDID and the surface's model."""
    _c, _n, masters = esm_patch.header(plugin)
    if known:
        fid = (masters << 24) | int(known, 16)
        if esm_patch.find_record(plugin, b"STAT", fid) is not None:
            return plugin, fid
    tpl = next(((masters << 24) | int(formids["bases"][b["edid"]], 16) for b in objects["bases"]
                if b.get("model") and not (b.get("vanilla") or b.get("door") or b.get("load_door")
                                           or b.get("anim_template") or b.get("water_template"))
                and b["edid"] in formids["bases"]), None)
    if tpl is None:
        raise ValueError("no STAT of the plugin's own to copy")
    obnd = struct.pack("<6f", -HALF_M, -HALF_M, -BELOW_M, HALF_M, HALF_M, -BELOW_M)    # the surface, not the template's
    plugin, fids = esm_patch.add_records(plugin, b"STAT", [(tpl, {b"EDID": esm_patch.zstring(LOD_EDID),
                                                                 b"OBND": obnd, b"MODL": esm_patch.zstring(model)})])
    return plugin, fids[0]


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


def river_instances(objects: dict, scale=None) -> list:
    """[(cell, instance bytes)] of every river piece; scale (when given) replaces the reference's own: the pieces sit
    on an exact 16 m grid and the real water's 1.03 overlap draws every seam twice far away (round 3: a visible
    grid)."""
    out = []
    for r in objects["refs"]:
        if (r.get("src") or "").startswith(RIVER_SRC):
            out.append((objectlod.cell_of(r["pos"]),
                        objectlod.instance_bytes(r["pos"], r.get("rot") or [0, 0, 0], float(scale or r.get("scale") or 1.0))))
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
    plugin_path = os.path.join(a.staging, prm["plugin"])
    with open(plugin_path, "rb") as f:
        plugin = f.read()
    _c, _n, masters = esm_patch.header(plugin)
    state_path = os.path.join(a.staging, STATE)
    state = load(state_path) if os.path.exists(state_path) else {}
    if a.surface == "water":
        fid, label = river_base(objects, masters)
        model = WATER16M_MODEL
    else:
        model, written = write_surface(data, a.content_resources, a.texconv, a.colour, a.roughness,
                                       a.scroll_seconds, a.wave_slope)
        new_plugin, fid = lod_stat(plugin, objects, load(os.path.join(a.staging, "formids.json")), model,
                                   state.get("stat"))
        if new_plugin != plugin:
            if not os.path.exists(plugin_path + ".before_river_lod"):
                shutil.copy2(plugin_path, plugin_path + ".before_river_lod")
            put(plugin_path + ".tmp", new_plugin)
            os.replace(plugin_path + ".tmp", plugin_path)
        state = {"stat": f"{fid & 0xFFFFFF:06X}", "files": sorted(set(state.get("files", [])) | set(written))}
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        label = f"{LOD_EDID} {state['stat']} (colour {','.join(map(str, a.colour))}, roughness {a.roughness}, " + \
            (f"waves scroll every {a.scroll_seconds:g} s)" if a.scroll_seconds > 0 else "waves still)")
    rivers = river_instances(objects, 1.0 if a.surface == "own" else None)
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
        got, r = add_rivers(entries, (x0, y0), a.levels, fid, objectlod.model_hashes(model), rivers)
        new.update({(name,) + k: v for k, v in got.items()})
        rep.update({f"{name} {k}": v for k, v in r.items()})
    for key, rel in files.items():                     # every file from the backup, the river ones rewritten
        out = objectlod.nif_bytes(objectlod.node_bytes(new[key])) if key in new else \
            open(os.path.join(backup, *rel.split("/")), "rb").read()
        dst = os.path.join(data, *rel.split("/"))
        if open(dst, "rb").read() != out:
            put(dst, out)
            rep["files rewritten"] += 1
    print(f"{len(rivers):,} river pieces, base {label} ({fid:08X}), model {model}; "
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
    state_path = os.path.join(a.staging, STATE)
    gone = 0
    if os.path.exists(state_path):
        for rel in load(state_path).get("files", []):
            p = os.path.join(data, *rel.split("/"))
            if os.path.exists(p):
                os.remove(p)
                gone += 1
    print(f"restored {n:,} LOD files from {backup}; removed {gone} surface files ({LOD_EDID} stays in the plugin, "
          f"unused)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("apply", "restore"))
    ap.add_argument("--staging", required=True)
    ap.add_argument("--levels", type=lambda v: [int(x) for x in v.replace(",", " ").split()], default=[1, 2, 4])
    ap.add_argument("--surface", choices=("own", "water"), default="own",
                    help="own: our surface (round 2); water: Starfield's water mesh (round 1, magenta far away)")
    ap.add_argument("--content-resources", default="")
    ap.add_argument("--texconv", default="")
    ap.add_argument("--colour", type=lambda v: [int(x) for x in v.split(",")], default=[2, 5, 6],
                    help="R,G,B sRGB (owner, round 3: 2,5,6 matches the near water; the sea's 12,34,46 drew light teal)")
    ap.add_argument("--roughness", type=int, default=60, help="0..255, low = glossy")
    ap.add_argument("--scroll-seconds", type=float, default=20.0,
                    help="the waves move one 16 m tile every this many seconds (0 = still, as round 2)")
    ap.add_argument("--wave-slope", type=float, default=0.3,
                    help="wave normal strength (the sea's 0.6 = rounds 2-3; lower = calmer, the 16 m repeat shows less)")
    a = ap.parse_args(argv)
    if a.cmd == "apply" and a.surface == "own" and not (a.content_resources and a.texconv):
        sys.exit("apply needs --content-resources and --texconv for the surface's material")
    return cmd_apply(a) if a.cmd == "apply" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
