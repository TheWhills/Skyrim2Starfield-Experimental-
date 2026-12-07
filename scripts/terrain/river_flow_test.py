r"""River flow test (2026-12-07; docs/terrain/skyrim-tamriel.md "River flow test"): Riverwood's river in one part per
--speeds value along its flow, upstream first, to see whether a water type's LinearVelocity (NAM0) moves the surface
(docs "Flowing water in Starfield"). Each part has its own colour so the parts can be told apart in game:
  speed 0   unchanged (the vanilla pieces as installed: WaterClearLake), for comparison
  others    a copy of a differently coloured vanilla water type (COLOURS, in order) with NAM0 = speed, downstream
First round (speed 1.5 on WaterClearLake, a flow-map water material downstream): no visible difference (owner, in game).
The pieces are the exterior's placed Water16mClearLake squares (make_skyrim_objects.py lod --river-water) at one level
within --radius of --centre; downstream = from the highest to the lowest level near the centre (water runs downhill).

    apply    writes S2SRiverFlowTest.esm (dotnet\RiverFlowTest: copies of the water types / activator, a new reference
             per piece) into Starfield\Data, adds it at the end of Plugins.txt, and hides the original pieces in the
             INSTALLED exterior plugin (Initially Disabled, sunk 1000 m; their flags and positions kept in
             <work>\river_test_state.json).
    restore  puts the pieces' flags and positions back, removes the plugin (and the first round's archive) and its
             Plugins.txt line.

    python -I scripts\terrain\river_flow_test.py apply --staging C:\Modding\staging\skyrim_all --starfield <Starfield> ^
        --work C:\Modding\work\river_test [--speeds 0,5,20,80] [--dry-run]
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

from fo4sf import fo4land  # noqa: E402
import apply_ref_overrides as aro  # noqa: E402

PLUGIN = "S2SRiverFlowTest.esm"
ARCHIVE = "S2SRiverFlowTest - Main.ba2"      # first round only (its flow-map material); restore removes a leftover
STATE = "river_test_state.json"
WATER_CLEAR_LAKE = "01C0CC"
WATER16M_CLEAR_LAKE = "039FD6"
VANILLA_WATER_SRC = "river_water_vanilla:"
# the moving parts' colours, in order: vanilla water types (Starfield.esm WATR) that look apart; the river is
# WaterClearLake; WaterOceanDark is the owner's pick for Tamriel's rivers (Whiterun, 2026-11-27)
COLOURS = [("190D1F", "WaterSilt"), ("0560D1", "WaterOceanAlgae"), ("0560D0", "WaterOceanDark"),
           ("062BE5", "WaterClearSterile"), ("0560CF", "WaterOceanClear")]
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


def compass(axis) -> str:
    """The nearest of eight compass directions for a unit (x east, y north) vector."""
    names = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]
    return names[round(math.degrees(math.atan2(axis[1], axis[0])) / 45.0) % 8]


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


def split(pieces: list, axis, n: int, level=None) -> list:
    """The pieces at `level` (default: the level most pieces share) in n runs along the axis, upstream first."""
    if level is None:
        counts = defaultdict(int)
        for r in pieces:
            counts[round(r["pos"][2], 1)] += 1
        level = max(counts, key=counts.get)
    main = sorted((r for r in pieces if round(r["pos"][2], 1) == level),
                  key=lambda r: r["pos"][0] * axis[0] + r["pos"][1] * axis[1])
    k = len(main)
    return [main[i * k // n:(i + 1) * k // n] for i in range(n)]


def variants(speeds, axis) -> list:
    """[(name, water type hex or None, velocity or None)] per speed, upstream first: speed 0 = the pieces as they are
    (no copy); the others a copy of the next COLOURS water type with LinearVelocity = speed downstream."""
    if len([s for s in speeds if s]) > len(COLOURS):
        raise ValueError(f"at most {len(COLOURS)} moving speeds (one colour each)")
    out, colours = [], iter(COLOURS)
    for s in speeds:
        if not s:
            out.append(("Speed0_WaterClearLake", None, None))
            continue
        hx, edid = next(colours)
        out.append((f"Speed{s:g}_{edid}".replace(".", "p"), hx, [round(axis[0] * s, 4), round(axis[1] * s, 4), 0.0]))
    return out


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
    vs = variants(a.speeds, axis)
    parts = split(pieces, axis, len(vs))
    print(f"{len(pieces)} water pieces within {a.radius:g} m of {a.centre}; downstream ({axis[0]:.3f}, {axis[1]:.3f}) "
          f"= {compass(axis)}")
    legend = []
    for (name, hx, vel), v in zip(vs, parts):
        d = [(r["pos"][0] - a.centre[0]) * axis[0] + (r["pos"][1] - a.centre[1]) * axis[1] for r in v]
        where = ", ".join(f"{abs(x):.0f} m {'downstream' if x >= 0 else 'upstream'}" for x in (min(d), max(d)))
        legend.append(f"{name}: {len(v)} pieces, from {where} of the spawn"
                      + ("" if vel else " (unchanged)"))
        print("  " + legend[-1])
    if a.dry_run:
        return 0
    stage = os.path.join(work, "Data")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    moving = [(name, hx, vel, v) for (name, hx, vel), v in zip(vs, parts) if vel]
    params = {"starfield_data": data, "exterior": exterior,
              "planet": planet if os.path.isfile(os.path.join(data, planet)) else None, "world": world,
              "out": os.path.join(stage, PLUGIN), "water_template": WATER_CLEAR_LAKE,
              "activator_template": WATER16M_CLEAR_LAKE,
              "variants": [{"name": name, "velocity": vel, "water_template": hx} for name, hx, vel, _v in moving],
              "pieces": [{"ref": formids["refs"][r["src"]], "variant": name} for name, _h, _vel, v in moving
                         for r in v]}
    save(os.path.join(work, "params.json"), params)
    subprocess.run(["dotnet", "run", "-c", "Release", "--project", os.path.join(REPO, "dotnet", "RiverFlowTest"), "--",
                    os.path.join(work, "params.json")], check=True)
    if a.build_only:
        print(f"built {os.path.join(stage, PLUGIN)}; nothing installed")
        return 0
    shutil.copy2(os.path.join(stage, PLUGIN), os.path.join(data, PLUGIN))
    ids = [int(p["ref"], 16) for p in params["pieces"]]
    before = hide(os.path.join(data, exterior), ids)
    save(os.path.join(work, STATE), {"exterior": exterior, "pieces": before, "legend": legend,
                                     "parts": {name: [r["pos"] for r in v] for (name, _h, _vel), v in zip(vs, parts)}})
    set_plugin_line(True)
    print(f"installed {PLUGIN}; {len(before)} original pieces hidden in {exterior}; Plugins.txt: *{PLUGIN}")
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
    ap.add_argument("--centre", type=float, nargs=2, default=(225.70, -627.74), help="Riverwood spawn")
    ap.add_argument("--radius", type=float, default=300.0)
    ap.add_argument("--speeds", type=lambda v: [float(x) for x in v.replace(",", " ").split()], default=[0, 5, 20, 80],
                    help="one river part per value, upstream first: LinearVelocity length (0 = unchanged)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--build-only", action="store_true", help="build the plugin and archive into --work only")
    a = ap.parse_args(argv)
    if a.cmd == "apply" and not a.staging:
        sys.exit("apply needs --staging")
    return cmd_apply(a) if a.cmd == "apply" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
