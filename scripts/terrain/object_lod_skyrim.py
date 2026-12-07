r"""Object LOD with exactly what Skyrim puts in distant LOD, on an already staged exterior, in place (2026-12-04;
docs/terrain/skyrim-objects.md "What Skyrim puts in distant LOD", "Object LOD rework"). Replaces the object LOD files
of `make_skyrim_objects.py lod` (same manifest, same layout: src/fo4sf/objectlod.py); FormIDs, grass, water, the
planet stay as installed.

Which references (Skyrim's own rule, read from the official masters and Skyrim's shipped tree LOD):
  * statics whose Skyrim base has "Has Distant LOD" (STAT flag 0x8000) and LOD models (MNAM): their own full model
    (2026-12-07), or in the levels of --lod-mesh-levels Skyrim's own low-poly LOD model, converted (one LOD-only STAT each in the plugin; never placed). Skyrim's snow versions
    (_HeavySN, _LightSN) have LOD models of their own, so nothing draws the two-layer snow material from afar;
  * references marked Visible When Distant (REFR flag 0x8000) whose base has no LOD model: their own model (a
    snow_bake variant draws its snow model: its materials carry the far material since 2026-12-07);
  * trees in Skyrim's tree LOD (meshes\terrain\tamriel\trees\*.btt, by reference): their own converted model, in the
    levels of --tree-levels (Skyrim draws them as billboards; we have none yet);
  * our own additions without a Skyrim source (distant sea, river meshes): every level, as before.
Everything else (ordinary rocks, RockCliffs, drifts, roads, shrubs ...) leaves object LOD, as in Skyrim.

Level mapping: our levels 1 / 2 / 4 / 8 cells use Skyrim MNAM level 0 / 0 / 1 / 2 (an empty level uses the one before).

    python -I scripts\terrain\object_lod_skyrim.py --staging C:\Modding\staging\skyrim_all --out C:\Modding\work\sky_lod ^
        --skyrim-data <Skyrim Data> --content-resources <zip> --texconv <exe> --starfield-data <Starfield Data> ^
        [--tree-levels 1,2] [--dry-run]
Reinstall afterwards (tools/owner/object_lod.ps1 does both). The first run backs up the object LOD as installed
(<staging>\lod_backup_before_skyrim_rule) and the plugin / objects.json / formids.json (*.before_object_lod);
--restore puts all of them back (a snow_bake / alt_textures run after the first run is undone with them). Rerun after anything that adds or repoints bases
(snow_bake.ps1, alt_textures.ps1): converted LOD models are reused from --out.
"""
import argparse
import json
import os
import re
import shutil
import struct
import sys
from collections import Counter, defaultdict
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

from fo4sf import bsa, esm_patch, exterior, fo4land, nif as nifmod, objectlod, skyrimrefs  # noqa: E402
import alt_textures_patch as atp  # noqa: E402
import skyrim_lod_survey as survey  # noqa: E402

LEVEL_MNAM = {1: 0, 2: 0, 4: 1, 8: 2}
LOD_SRC = "lod:"                               # objects.json source of a LOD-only base: "lod:" + Skyrim LOD mesh
LOD_EDID = "SKY_LOD_"
BACKUP = ".before_object_lod"
SNAPSHOT_DIR = "lod_backup_before_skyrim_rule"   # the object LOD files as they were, for --restore


def snapshot(staging: str, world: str) -> int:
    """Copy the installed object LOD (its manifest and every file it lists) to <staging>\\SNAPSHOT_DIR, once.
    Returns the number of files copied (0 when a snapshot exists)."""
    data, snap = os.path.join(staging, "Data"), os.path.join(staging, SNAPSHOT_DIR)
    if os.path.isdir(snap):
        return 0
    manifest = f"{world.lower()}.objectlod.json"
    rels = atp.load(os.path.join(data, manifest))
    for rel in rels + [manifest]:
        dst = os.path.join(snap, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(data, *rel.split("/")), dst)
    return len(rels) + 1


def restore(staging: str, world: str, plugin: str) -> int:
    """Put back the object LOD of snapshot() and the plugin / objects.json / formids.json of BACKUP: the files this
    script wrote are removed first. Returns the number of LOD files put back."""
    data, snap = os.path.join(staging, "Data"), os.path.join(staging, SNAPSHOT_DIR)
    manifest = f"{world.lower()}.objectlod.json"
    if not os.path.isfile(os.path.join(snap, manifest)):
        sys.exit(f"no snapshot {snap}: nothing to restore")
    objectlod.remove(data, os.path.join(data, manifest))
    rels = atp.load(os.path.join(snap, manifest))
    for rel in rels + [manifest]:
        dst = os.path.join(data, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst):                # staging files may be hard links: never write through one
            os.remove(dst)
        shutil.copy2(os.path.join(snap, *rel.split("/")), dst)
    for path in (os.path.join(staging, n) for n in (plugin, "objects.json", "formids.json")):
        if os.path.isfile(path + BACKUP):
            os.remove(path)
            shutil.copy2(path + BACKUP, path)
    return len(rels)


def read_skyrim(skyrim_data: str, world: str = "Tamriel"):
    """(bases, refs, tree reference formkeys) of Skyrim's world: survey.read_bases / walk_refs over the official
    masters (later records win) and the references Skyrim's shipped tree LOD lists."""
    bases, refs = {}, {}
    for name in skyrimrefs.LOAD_ORDER:
        path = os.path.join(skyrim_data, name)
        if not os.path.isfile(path):
            continue
        with fo4land.Plugin(path) as p:
            key = survey.keyer(survey.masters_of(p), name)
            survey.read_bases(p, key, bases)
            span = survey.find_world(p, world)
            if span:
                survey.walk_refs(p, span[0], span[1], key, refs)
    arch = bsa.SkyrimArchives(skyrim_data)
    prefix = f"meshes\\terrain\\{world.lower()}\\trees\\"
    names = list(skyrimrefs.LOAD_ORDER)
    trees = set()
    for a in arch.archives:
        for n in a.names:
            if n.startswith(prefix) and n.endswith(".btt"):
                for rid in survey.read_btt(arch._read(n)):
                    trees.add(skyrimrefs.formkey(rid, names[rid >> 24] if (rid >> 24) < len(names) else "?"))
    return bases, refs, trees


def lod_models(mnam) -> dict:
    """{our level: Skyrim LOD mesh path ('meshes\\...', lower case)} from a STAT's 4 MNAM paths (LEVEL_MNAM; an
    empty Skyrim level uses the one before it); {} without any."""
    paths = [(m or "").strip() for m in (mnam or [])]
    out = {}
    for level, i in LEVEL_MNAM.items():
        j = min(i, len(paths) - 1)
        while j >= 0 and not paths[j]:
            j -= 1
        if j >= 0:
            m = paths[j].replace("/", "\\").lower().lstrip("\\")
            out[level] = m if m.startswith("meshes\\") else "meshes\\" + m
    return out


KEEP_DEFAULT = r"^SKY_(Road|Rock|DirtCliff|SnowDrift)|Tundra"   # owner 2026-12-07: roads, tundra, rocks, dirt
                                                                   # cliffs, snow drifts stay as the old LOD had them


def place_key(pos, scale) -> bytes:
    """Position and scale as object LOD stores them (float32, instance bytes 48..64): an instance's identity."""
    return struct.pack("<4f", pos[0], pos[1], pos[2], scale)


def old_levels(staging: str, world: str) -> dict:
    """{place_key: {level}} of the object LOD from before the first run (the snapshot, else the installed one)."""
    snap = os.path.join(staging, SNAPSHOT_DIR)
    root = snap if os.path.isdir(snap) else os.path.join(staging, "Data")
    out = defaultdict(set)
    for rel in atp.load(os.path.join(root, f"{world.lower()}.objectlod.json")):
        name = rel.rsplit("/", 1)[-1]
        if not name.lower().endswith(".nif"):
            continue
        level = int(name.split(".")[-4])
        with open(os.path.join(root, *rel.split("/")), "rb") as f:
            block = nifmod.parse(f.read()).blocks[0]
        for _fid, (_h, inst) in objectlod.parse_node(block).items():
            for i in inst:
                out[bytes(i[48:64])].add(level)
    return out


def keep_old(objects: dict, chosen: list, old: dict, pattern: str, kinds: Counter) -> int:
    """Add to `chosen` the references Skyrim's rule left out whose base EditorID matches `pattern` and that the old
    object LOD drew: their own model, in the levels the old LOD had them. Returns how many."""
    rx, have, n = re.compile(pattern, re.I), {ri for ri, _per in chosen}, 0
    for ri, r in enumerate(objects["refs"]):
        if ri in have or not rx.search(objects["bases"][r["base"]]["edid"]):
            continue
        levels = old.get(place_key(r["pos"], float(r.get("scale") or 1.0)))
        if levels:
            chosen.append((ri, {lv: ("base", r["base"]) for lv in sorted(levels)}))
            n += 1
    kinds["kept from the old LOD (--keep)"] += n
    return n


def select(objects: dict, bases: dict, refs: dict, trees: set, tree_levels, lod_mesh_levels=objectlod.LEVELS) -> tuple:
    """([(ref index, {level: ("lod", Skyrim LOD mesh) or ("base", base index)})], Counter of kinds). Skyrim's rule
    (module docstring); references with a Skyrim source that Skyrim leaves out are not listed."""
    out, kinds = [], Counter()
    for ri, r in enumerate(objects["refs"]):
        src = r.get("src") or ""
        sky = refs.get(src)
        if sky is None:
            if ":" in src and src.rsplit(":", 1)[1].lower().endswith((".esm", ".esp")):
                kinds["skyrim reference not in the world's records (left out)"] += 1
                continue
            if r["base"] < len(objects["bases"]) and not objects["bases"][r["base"]].get("vanilla"):
                out.append((ri, {lv: ("base", r["base"]) for lv in objectlod.LEVELS}))
                kinds["our own addition (sea, rivers)"] += 1
            continue
        b = bases.get(sky["base"]) or {}
        if src in trees:
            out.append((ri, {lv: ("base", r["base"]) for lv in tree_levels}))
            kinds["tree (Skyrim tree LOD)"] += 1
            continue
        models = lod_models(b.get("mnam")) if b.get("sig") == "STAT" and b.get("flags", 0) & survey.HAS_DISTANT_LOD \
            else {}
        if models:
            out.append((ri, {lv: ("lod", m) if lv in lod_mesh_levels else ("base", r["base"])
                             for lv, m in models.items()}))
            kinds["static with Skyrim LOD model"] += 1
        elif sky["flags"] & survey.VISIBLE_DISTANT:
            out.append((ri, {lv: ("base", r["base"]) for lv in objectlod.LEVELS}))
            kinds["visible when distant, own model"] += 1
        else:
            kinds["not in Skyrim's LOD (left out)"] += 1
    return out, kinds


def convert(a, meshes: list, done: dict) -> dict:
    """Convert the Skyrim LOD meshes not yet in `done` ({mesh: item}) into <out>\\convert; returns done updated."""
    import make_skyrim_objects as M
    from fo4sf import convert_static, skyrimconvert
    todo = [m for m in meshes if m not in done]
    if not todo:
        return done
    staging = os.path.join(a.out, "convert")
    os.makedirs(staging, exist_ok=True)
    ns = SimpleNamespace(starfield_data=a.starfield_data, collision_template=None, box_collision=False,
                         stair_ramp_layer=31, max_texture=None)
    conv = skyrimconvert.SkyrimConverter(bsa.SkyrimArchives(a.skyrim_data), staging, a.texconv, a.content_resources,
                                         convert_static.collision_template_from_nif(M.box_template_nif(ns)),
                                         prefix=M.ASSET_PREFIX, sf_mesh_template=M.mesh_template(ns),
                                         stair_layer=M.stair_layer(ns))
    conv.skyrim_specular = True
    conv.split_spin = False
    for i, m in enumerate(todo, 1):
        r = conv.convert_nif(m)
        done[m] = ({"model": r["out_name"].replace("/", "\\") + ".nif"} if r["ok"] else {"failed": str(r["reason"])})
        if i % 50 == 0 or i == len(todo):
            print(f"  converted {i:,} / {len(todo):,} LOD meshes")
            save_json(os.path.join(a.out, "lod_items.json"), done)
    return done


def lod_editor_id(mesh: str) -> str:
    stem = os.path.splitext(mesh.rsplit("\\", 1)[-1])[0]
    return exterior.plugin_editor_id(re.sub(r"[^A-Za-z0-9_]", "_", stem), LOD_EDID)[:96]


def add_lod_bases(objects: dict, formids: dict, plugin: bytes, items: dict, template_base: dict) -> tuple:
    """One LOD-only STAT per converted Skyrim LOD mesh (a copy of a static of ours with its own EditorID and model;
    esm_patch.add_records), recorded in objects.json (source 'lod:' + mesh) / formids.json. Idempotent. Returns
    (plugin, {mesh: base index}, number added)."""
    have = {b["source"][len(LOD_SRC):]: i for i, b in enumerate(objects["bases"])
            if (b.get("source") or "").startswith(LOD_SRC)}
    _count, _next, masters = esm_patch.header(plugin)
    taken = {b["edid"].lower() for b in objects["bases"]}
    new = []
    for mesh in sorted(items):
        it = items[mesh]
        if mesh in have or "model" not in it or mesh not in template_base:
            continue
        tpl = objects["bases"][template_base[mesh]]
        if tpl["edid"] not in formids["bases"]:
            continue
        edid = lod_editor_id(mesh)
        while edid.lower() in taken:
            edid += "_"
        taken.add(edid.lower())
        new.append((mesh, edid, (masters << 24) | int(formids["bases"][tpl["edid"]], 16), it["model"]))
    if new:
        plugin, fids = esm_patch.add_records(plugin, b"STAT", [
            (tpl, {b"EDID": esm_patch.zstring(edid), b"MODL": esm_patch.zstring(model)})
            for _m, edid, tpl, model in new])
        for (mesh, edid, _tpl, model), fid in zip(new, fids):
            have[mesh] = len(objects["bases"])
            objects["bases"].append({"edid": edid, "model": model, "source": LOD_SRC + mesh, "lod_only": True})
            formids["bases"][edid] = f"{fid & 0xFFFFFF:06X}"
    return plugin, have, len(new)


def build_items(objects: dict, chosen: list, lod_base: dict, base_fids: dict, plugin_index: int) -> tuple:
    """objectlod.plan_items input from select()'s choice; a LOD mesh that did not convert falls back to the
    reference's own base. Returns (items, Counter of fallbacks)."""
    hashes, items, rep = {}, [], Counter()

    def entry(bi):
        if bi not in base_fids:
            return None
        if bi not in hashes:
            hashes[bi] = objectlod.model_hashes(objects["bases"][bi]["model"])
        return (plugin_index << 24) | base_fids[bi], hashes[bi]

    for ri, per in chosen:
        r = objects["refs"][ri]
        lv = {}
        for level, (kind, what) in per.items():
            bi = lod_base.get(what) if kind == "lod" else what
            if bi is None:
                rep["LOD mesh not converted: own model instead"] += 1
                bi = r["base"]
            e = entry(bi)
            if e:
                lv[level] = e
        if lv:
            items.append((r["pos"], r["rot"], float(r.get("scale") or 1.0), lv))
    return items, rep


def save_json(path, value):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, indent=0)
    os.replace(path + ".tmp", path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("--staging", "--out", "--skyrim-data"):
        ap.add_argument(k, required=True)
    for k in ("--content-resources", "--texconv", "--starfield-data"):
        ap.add_argument(k, default="")
    ap.add_argument("--world", default="Tamriel", help="Skyrim worldspace EditorID")
    ap.add_argument("--lod-mesh-levels", default="",
                    help="levels (1,2,4,8) where flagged statics draw Skyrim's low-poly LOD model; elsewhere their own "
                         "full model, as the old LOD (default '': full models everywhere; owner 2026-12-07: Skyrim's "
                         "LOD models looked blobby and speckled)")
    ap.add_argument("--tree-levels", default="1,2", help="object LOD levels (1,2,4,8) trees go in; '' = no trees")
    ap.add_argument("--lod-rotation", default="zyx+")
    ap.add_argument("--dry-run", action="store_true", help="only count what goes in")
    ap.add_argument("--no-apply", action="store_true", help="convert the LOD meshes only; the staging is left as it is")
    ap.add_argument("--keep", default=KEEP_DEFAULT,
                    help="regex on base EditorIDs Skyrim's rule leaves out but the old LOD keeps ('' = none)")
    ap.add_argument("--restore", action="store_true",
                    help="put back the object LOD, plugin, objects.json and formids.json from before the first run")
    a = ap.parse_args(argv)
    tree_levels = [int(v) for v in a.tree_levels.split(",") if v.strip()]
    if any(v not in objectlod.LEVELS for v in tree_levels):
        sys.exit(f"--tree-levels: each of {objectlod.LEVELS}")
    os.makedirs(a.out, exist_ok=True)
    obj_path, fid_path = (os.path.join(a.staging, n) for n in ("objects.json", "formids.json"))
    prm = atp.load(os.path.join(a.staging, "overlays_params.json"))
    world = prm["overlays"][0]["world"]
    if a.restore:
        n = restore(a.staging, world, prm["plugin"])
        print(f"restored {n:,} object LOD files and the plugin / objects.json / formids.json from before the first run")
        return 0
    objects, formids = atp.load(obj_path), atp.load(fid_path)

    bases, refs, trees = read_skyrim(a.skyrim_data, a.world)
    print(f"Skyrim: {len(refs):,} {a.world} references, {len(trees):,} in its tree LOD")
    lod_mesh_levels = [int(v) for v in a.lod_mesh_levels.split(",") if v.strip()]
    chosen, kinds = select(objects, bases, refs, trees, tree_levels, lod_mesh_levels)
    if a.keep:
        keep_old(objects, chosen, old_levels(a.staging, world), a.keep, kinds)
    for k, n in kinds.most_common():
        print(f"  {k}: {n:,}")
    meshes = sorted({m for _ri, per in chosen for kind, m in per.values() if kind == "lod"})
    print(f"{len(meshes):,} Skyrim LOD meshes")
    if a.dry_run:
        return 0
    if not (a.content_resources and a.texconv and a.starfield_data):
        sys.exit("--content-resources, --texconv and --starfield-data are needed to convert the LOD meshes")

    items_path = os.path.join(a.out, "lod_items.json")
    done = atp.load(items_path) if os.path.isfile(items_path) else {}
    done = convert(a, meshes, done)
    failed = {m: v["failed"] for m, v in done.items() if "failed" in v and m in meshes}
    for m, why in list(failed.items())[:8]:
        print(f"  not converted: {m}: {why}")
    print(f"{len(meshes) - len(failed):,} of {len(meshes):,} LOD meshes converted")
    if a.no_apply:
        return 0

    template_base = {}
    for _ri, per in chosen:
        for kind, m in per.values():
            if kind == "lod" and m not in template_base:
                template_base[m] = objects["refs"][_ri]["base"]
    plugin_path = os.path.join(a.staging, prm["plugin"])
    with open(plugin_path, "rb") as f:
        plugin = f.read()
    plugin2, lod_base, added = add_lod_bases(objects, formids, plugin,
                                             {m: done[m] for m in meshes if m in done}, template_base)
    n = atp.copy_new(os.path.join(a.out, "convert"), os.path.join(a.staging, "Data"),
                     os.path.join(a.out, "copied.txt"))
    n_snap = snapshot(a.staging, world)
    if n_snap:
        print(f"object LOD as installed backed up ({n_snap:,} files) to {os.path.join(a.staging, SNAPSHOT_DIR)}")
    for path in (plugin_path, obj_path, fid_path):
        if not os.path.exists(path + BACKUP):
            shutil.copy2(path, path + BACKUP)
    if plugin2 != plugin:
        with open(plugin_path + ".tmp", "wb") as f:
            f.write(plugin2)
        os.replace(plugin_path + ".tmp", plugin_path)
    atp.save(obj_path, objects)
    atp.save(fid_path, formids)
    print(f"{added:,} LOD-only STATs added ({len(lod_base):,} in all), {len(failed)} LOD meshes failed; Data: "
          f"{n['copied']:,} new files ({n['bytes'] / 1e6:,.1f} MB)")

    _count, _next, masters = esm_patch.header(plugin2)
    base_fids = {i: int(formids["bases"][b["edid"]], 16) for i, b in enumerate(objects["bases"])
                 if b["edid"] in formids["bases"]}
    items, rep = build_items(objects, chosen, lod_base, base_fids, masters)
    for k, v in rep.items():
        print(f"  {k}: {v:,}")
    counts = {}
    lodset, levels = objectlod.plan_items(items, a.lod_rotation, stats=counts)
    if lodset is None:
        sys.exit("object LOD: no references")
    data = os.path.join(a.staging, "Data")
    names = list(dict.fromkeys([world.replace("_", ""), world]))
    nfiles = objectlod.write(data, names, lodset, levels, os.path.join(data, f"{world.lower()}.objectlod.json"))
    per_level = defaultdict(int, counts)
    print(f"object LOD: lodsettings {lodset}; references per level: "
          + ", ".join(f"{lv}: {per_level[lv]:,}" for lv in objectlod.LEVELS) + f"; {nfiles:,} files written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
