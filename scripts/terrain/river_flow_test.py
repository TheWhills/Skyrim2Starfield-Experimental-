r"""River flow test (2026-12-07; docs/terrain/skyrim-tamriel.md "River flow test"): Riverwood's river in three parts
along its flow, to see which way Starfield water can flow (docs "Flowing water in Starfield"):
  upstream third    "Drift"   a copy of WaterClearLake whose LinearVelocity (NAM0) points downstream (--speed)
  middle third      unchanged (the 16 m vanilla pieces as installed), for comparison
  downstream third  "FlowMap" WaterClearLake on a copy of vanilla WaterSmooth.mat with a FlowSettingsComponent and a
                    uniform flow map (does a water material flow at all; its direction on the piece is not known)
The pieces are the exterior's placed Water16mClearLake squares (make_skyrim_objects.py lod --river-water) at one level
within --radius of --centre; downstream = from the highest to the lowest level near the centre (water runs downhill).

    apply    writes S2SRiverFlowTest.esm (dotnet\RiverFlowTest: copies of the water type / activator, a new reference
             per piece) and "S2SRiverFlowTest - Main.ba2" (the material, the flow map) into Starfield\Data, adds the
             plugin at the end of Plugins.txt, and hides the original pieces in the INSTALLED exterior plugin (Initially
             Disabled, sunk 1000 m; their flags and positions kept in <work>\river_test_state.json).
    restore  puts the pieces' flags and positions back, removes the plugin, the archive and its Plugins.txt line.

    python -I scripts\terrain\river_flow_test.py apply --staging C:\Modding\staging\skyrim_all --starfield <Starfield> ^
        --content-resources <zip> --work C:\Modding\work\river_test [--speed 1.5] [--dry-run]
    python -I scripts\terrain\river_flow_test.py restore --starfield <Starfield> --work C:\Modding\work\river_test
Starfield must be closed (tools\owner\river_flow_test.ps1 [-Restore]).
"""
import argparse
import json
import math
import os
import shutil
import struct
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, HERE)

from fo4sf import convert_material as cm, fo4land  # noqa: E402
import apply_ref_overrides as aro  # noqa: E402

PLUGIN = "S2SRiverFlowTest.esm"
ARCHIVE = "S2SRiverFlowTest - Main.ba2"
STATE = "river_test_state.json"
WATER_CLEAR_LAKE = "01C0CC"
WATER16M_CLEAR_LAKE = "039FD6"
VANILLA_WATER_SRC = "river_water_vanilla:"
MAT_REL = "materials/skyrim/water/riverflowtest.mat"
FLOW_REL = "textures/skyrim/water/riverflowtest_flow.dds"
SMOOTH = "Materials/Water/WaterSmooth.mat"
DISABLED = 0x800
SINK_M = 1000.0


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def save(path, value):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, indent=1)
    os.replace(path + ".tmp", path)


# ------------------------------------------------------------------------------------------------------ selection
def near_pieces(objects: dict, centre, radius: float) -> list:
    return [r for r in objects["refs"] if (r.get("src") or "").startswith(VANILLA_WATER_SRC)
            and math.hypot(r["pos"][0] - centre[0], r["pos"][1] - centre[1]) <= radius]


def flow_axis(pieces: list):
    """Unit (x, y) from the centroid of the highest-level pieces to that of the lowest (water runs downhill)."""
    by = defaultdict(list)
    for r in pieces:
        by[round(r["pos"][2], 1)].append(r["pos"])
    if len(by) < 2:
        raise ValueError("all pieces at one level: no downhill direction")
    hi, lo = by[max(by)], by[min(by)]
    (x0, y0), (x1, y1) = [tuple(sum(p[i] for p in g) / len(g) for i in range(2)) for g in (hi, lo)]
    d = math.hypot(x1 - x0, y1 - y0)
    return (x1 - x0) / d, (y1 - y0) / d


def split(pieces: list, axis, level=None) -> dict:
    """{"Drift": [...], "control": [...], "FlowMap": [...]}: the pieces at `level` (default: the level most pieces
    share) in thirds along the axis, upstream first."""
    if level is None:
        counts = defaultdict(int)
        for r in pieces:
            counts[round(r["pos"][2], 1)] += 1
        level = max(counts, key=counts.get)
    main = sorted((r for r in pieces if round(r["pos"][2], 1) == level),
                  key=lambda r: r["pos"][0] * axis[0] + r["pos"][1] * axis[1])
    n = len(main)
    return {"Drift": main[:n // 3], "control": main[n // 3:2 * n // 3], "FlowMap": main[2 * n // 3:]}


# ------------------------------------------------------------------------------------------------------- material
def flow_dds(rg=(255, 128), size: int = 4) -> bytes:
    """A uniform flow map: DX10 DDS, R8G8B8A8_UNORM, one mip; R / G = the flow vector's U / V (128 = none)."""
    head = struct.pack("<4sIIIIIII44x", b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x8, size, size, size * 4, 0, 1)
    pf = struct.pack("<II4s20x", 32, 0x4, b"DX10")
    caps = struct.pack("<I16x", 0x1000)
    dx10 = struct.pack("<IIIII", 28, 3, 0, 1, 0)
    return head + pf + caps + dx10 + bytes([rg[0], rg[1], 0, 255]) * (size * size)


def flow_material(template: dict, flow_rel: str, speed: float) -> dict:
    """A copy of WaterSmooth.mat (own ids) with a FlowSettingsComponent on its root, flowing its first layer's UV
    stream (as vanilla Lava_Puddle_02.mat sets it)."""
    mat = cm.retextured(template, "S2SRiverFlowTest", lambda p: None, require=False)
    objs = mat["Objects"]
    root = next(o for o in objs if "ID" not in o)
    def name(o):
        return next((c["Data"]["Name"] for c in o.get("Components", []) if c["Type"] == "BSComponentDB::CTName"), "")
    layer1 = next(o for o in objs if name(o) == name(root) + "_Layer1")
    stream = next(c["Data"]["ID"] for c in layer1["Components"] if c["Type"] == "BSMaterial::UVStreamID")
    root["Components"].append({
        "Data": {"FlowExtent": "0.25",
                 "FlowMap": {"Data": {"FileName": cm.game_path(flow_rel)}, "Type": "BSMaterial::TextureFile",
                             "Version": 1},
                 "FlowSpeed": f"{speed:g}",
                 "FlowUVScale": {"Data": {"Value": {"Data": {"x": "1", "y": "1"}, "Type": "XMFLOAT2"}},
                                 "Type": "BSMaterial::Scale"},
                 "TargetUVStream": {"Data": {"ID": stream}, "Type": "BSMaterial::UVStreamID"},
                 "UVStreamTargetLayer": "Layer1"},
        "Index": 0, "Type": "BSMaterial::FlowSettingsComponent", "Version": 1})
    return mat


# ------------------------------------------------------------------------------------------- the installed exterior
def ref_records(path: str, ids) -> dict:
    """{local id: (record offset, header flags)} of the plugin's own references among ids."""
    out = {}
    with fo4land.Plugin(path) as p:
        n = len(aro.ref_overrides.masters(p))
        for typ, off, flags, fid, _chain in aro.ref_overrides.walk(p, p.body, len(p.buf)):
            if typ in aro.ref_overrides.REF_TYPES and fid >> 24 == n and (fid & 0xFFFFFF) in ids:
                out[fid & 0xFFFFFF] = (off, flags)
    return out


def hide(path: str, ids) -> dict:
    """Initially Disabled + sunk SINK_M for each reference; returns {local id hex: [flags, DATA hex]} as they were."""
    found = ref_records(path, set(ids))
    if len(found) != len(set(ids)):
        sys.exit(f"{len(set(ids)) - len(found)} pieces not in {path}")
    buf = bytearray(open(path, "rb").read())
    before = {}
    for lid, (off, flags) in found.items():
        if flags & fo4land.COMPRESSED:
            sys.exit(f"{lid:06X} is compressed")
        doff = aro.field_offset(buf, off, b"DATA")
        before[f"{lid:06X}"] = [flags, bytes(buf[doff:doff + 24]).hex()]
        struct.pack_into("<I", buf, off + 8, flags | DISABLED)
        z = struct.unpack_from("<f", buf, doff + 8)[0]
        struct.pack_into("<f", buf, doff + 8, z - SINK_M)
    with open(path + ".tmp", "wb") as f:
        f.write(buf)
    os.replace(path + ".tmp", path)
    return before


def unhide(path: str, before: dict) -> int:
    ids = {int(k, 16) for k in before}
    found = ref_records(path, ids)
    buf = bytearray(open(path, "rb").read())
    n = 0
    for lid, (off, _flags) in found.items():
        flags, data = before[f"{lid:06X}"]
        doff = aro.field_offset(buf, off, b"DATA")
        struct.pack_into("<I", buf, off + 8, flags)
        buf[doff:doff + 24] = bytes.fromhex(data)
        n += 1
    with open(path + ".tmp", "wb") as f:
        f.write(buf)
    os.replace(path + ".tmp", path)
    return n


def set_plugin_line(add: bool):
    import deploy_skyrim_exterior as dse
    pt = dse.plugins_txt_path()
    raw, lines = dse.read_plugins(pt)
    keep = [ln for ln in lines if ln.strip().lstrip("*").lower() != PLUGIN.lower()]
    dse.write_plugins(pt, keep + (["*" + PLUGIN] if add else []), raw)


# ---------------------------------------------------------------------------------------------------------- commands
def cmd_apply(a):
    work = os.path.abspath(a.work)
    os.makedirs(work, exist_ok=True)
    if os.path.exists(os.path.join(work, STATE)) and not (a.dry_run or a.build_only):
        sys.exit("the test is applied already: restore first")
    data = os.path.join(a.starfield, "Data")
    objects = load(os.path.join(a.staging, "objects.json"))
    formids = load(os.path.join(a.staging, "formids.json"))
    prm = load(os.path.join(a.staging, "overlays_params.json"))
    exterior, world = prm["plugin"], prm["overlays"][0]["world"]
    planet = os.path.splitext(exterior)[0] + "_Mars.esm"
    pieces = near_pieces(objects, a.centre, a.radius)
    axis = flow_axis(pieces)
    parts = split(pieces, axis)
    vel = [round(axis[0] * a.speed, 4), round(axis[1] * a.speed, 4), 0.0]
    print(f"{len(pieces)} water pieces within {a.radius:g} m of {a.centre}; downstream ({axis[0]:.3f}, {axis[1]:.3f});"
          + "".join(f" {k} {len(v)}" for k, v in parts.items()))
    for k, v in parts.items():
        xs, ys = [r["pos"][0] for r in v], [r["pos"][1] for r in v]
        print(f"  {k}: x {min(xs):g} .. {max(xs):g}, y {min(ys):g} .. {max(ys):g}, z {v[0]['pos'][2]:g}")
    if a.dry_run:
        return 0
    stage = os.path.join(work, "Data")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    template = cm.read_template_path(a.content_resources, SMOOTH)
    for rel, body in ((MAT_REL, cm.dump_mat(flow_material(template, FLOW_REL, a.flow_speed)).encode("utf-8")),
                      (FLOW_REL, flow_dds())):
        p = os.path.join(stage, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(body)
    params = {"starfield_data": data, "exterior": exterior,
              "planet": planet if os.path.isfile(os.path.join(data, planet)) else None, "world": world,
              "out": os.path.join(stage, PLUGIN), "water_template": WATER_CLEAR_LAKE,
              "activator_template": WATER16M_CLEAR_LAKE,
              "variants": [{"name": "Drift", "velocity": vel},
                           {"name": "FlowMap", "material": MAT_REL.replace("/", "\\")}],
              "pieces": [{"ref": formids["refs"][r["src"]], "variant": k} for k in ("Drift", "FlowMap")
                         for r in parts[k]]}
    save(os.path.join(work, "params.json"), params)
    subprocess.run(["dotnet", "run", "-c", "Release", "--project", os.path.join(REPO, "dotnet", "RiverFlowTest"), "--",
                    os.path.join(work, "params.json")], check=True)
    import deploy_skyrim_exterior as dse
    dse.build_archive(a.starfield, work, ["materials", "textures"], os.path.join(work, ARCHIVE))
    if a.build_only:
        print(f"built {os.path.join(stage, PLUGIN)} and {os.path.join(work, ARCHIVE)}; nothing installed")
        return 0
    for name in (PLUGIN, ARCHIVE):
        shutil.copy2(os.path.join(stage if name == PLUGIN else work, name), os.path.join(data, name))
    ids = [int(p["ref"], 16) for p in params["pieces"]]
    before = hide(os.path.join(data, exterior), ids)
    save(os.path.join(work, STATE), {"exterior": exterior, "pieces": before, "parts": {
        k: [r["pos"] for r in v] for k, v in parts.items()}, "velocity": vel})
    set_plugin_line(True)
    print(f"installed {PLUGIN} + {ARCHIVE}; {len(before)} original pieces hidden in {exterior}; Plugins.txt: *{PLUGIN}")
    return 0


def cmd_restore(a):
    work = os.path.abspath(a.work)
    sp = os.path.join(work, STATE)
    if not os.path.exists(sp):
        sys.exit("the test is not applied (no state file): nothing to restore")
    st = load(sp)
    data = os.path.join(a.starfield, "Data")
    n = unhide(os.path.join(data, st["exterior"]), st["pieces"])
    for name in (PLUGIN, ARCHIVE):
        p = os.path.join(data, name)
        if os.path.exists(p):
            os.remove(p)
    set_plugin_line(False)
    os.remove(sp)
    print(f"restored {n} of {len(st['pieces'])} pieces in {st['exterior']}; removed {PLUGIN}, {ARCHIVE} and its "
          f"Plugins.txt line")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("apply", "restore"))
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--staging", default="")
    ap.add_argument("--content-resources", default="")
    ap.add_argument("--centre", type=float, nargs=2, default=(225.70, -627.74), help="Riverwood spawn")
    ap.add_argument("--radius", type=float, default=300.0)
    ap.add_argument("--speed", type=float, default=1.5, help="Drift water type's LinearVelocity length")
    ap.add_argument("--flow-speed", type=float, default=1.0, help="FlowMap material's FlowSpeed")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--build-only", action="store_true", help="build the plugin and archive into --work only")
    a = ap.parse_args(argv)
    if a.cmd == "apply" and not (a.staging and (a.content_resources or a.dry_run)):
        sys.exit("apply needs --staging and --content-resources")
    return cmd_apply(a) if a.cmd == "apply" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
