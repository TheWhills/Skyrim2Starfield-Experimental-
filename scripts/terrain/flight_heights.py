"""Skyrim's flight-height data (WRLD MHDT) on a converted worldspace, as a small override plugin.

    python -I scripts\\terrain\\flight_heights.py --skyrim-data "<Skyrim SE>\\Data" --world-plugin <winning plugin>
        --world SKY_Tamriel --params <overlay build>\\overlays_params.json --starfield-esm <Starfield.esm>
        --out <folder>\\S2SFlightHeights.esm

Without MHDT Starfield's CanFlyHere is false and its flight path lookup finds no heights (src/fo4sf/flight_heights.py,
docs/spikes/dragon-flight.md). --world-plugin: the last plugin in the load order that holds the world's WRLD (town
plugins copy it); the output holds that record with Skyrim's MHDT added, its masters that plugin's masters plus the
plugin, so the record's FormIDs keep their meaning. Load it after that plugin. Skyrim's MHDT comes from the last of
Update / Dawnguard / Dragonborn that has one (Skyrim.esm has none). Height offset and origin: the overlay's
(overlays_params.json: height_offset_m, origin_cw_m of the overlay whose world it is).
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
from fo4sf import flight_heights as FH  # noqa: E402
from fo4sf import sfplugin  # noqa: E402

SKYRIM_ORDER = ("Skyrim.esm", "Update.esm", "Dawnguard.esm", "HearthFires.esm", "Dragonborn.esm")


def skyrim_mhdt(data_dir: str, world: str = "Tamriel"):
    """(plugin, MHDT bytes) of the last Skyrim master whose `world` WRLD has one."""
    found = None
    for name in SKYRIM_ORDER:
        path = os.path.join(data_dir, name)
        if not os.path.exists(path):
            continue
        for _t, _h, subs, _f in sfplugin.records(path, [b"WRLD"]):
            if sfplugin.edid(subs).lower() == world.lower():
                m = [d for s, d in subs if s == b"MHDT"]
                if m:
                    found = (name, m[0])
    if found is None:
        raise SystemExit(f"no {world} MHDT in {data_dir}")
    return found


def overlay_frame(params_path: str, world: str):
    """(height offset m, origin m) of the overlay that builds `world`."""
    with open(params_path, encoding="utf-8") as fh:
        p = json.load(fh)
    ovs = p["overlays"] if isinstance(p["overlays"], list) else [p["overlays"]]
    for o in ovs:
        if o.get("world", "").lower() == world.lower():
            return float(o.get("height_offset_m") or 0.0), tuple(float(v) for v in o.get("origin_cw_m", (0, 0)))
    raise SystemExit(f"no overlay builds {world} in {params_path}")


def plugin_masters(path: str) -> list:
    with open(path, "rb") as fh:
        head = fh.read(65536)
    return [m.decode("utf-8") for m in re.findall(rb"MAST..([^\0]+)\0", head)]


def build(world_plugin: str, world: str, mhdt: bytes, info) -> bytes:
    """The override plugin: `world`'s WRLD from world_plugin with mhdt."""
    recs = [r for r in sfplugin.records(world_plugin, [b"WRLD"]) if sfplugin.edid(r[2]).lower() == world.lower()]
    if len(recs) != 1:
        raise SystemExit(f"{world_plugin}: {len(recs)} WRLD named {world}")
    typ, header, subs, fid = recs[0]
    masters = plugin_masters(world_plugin) + [os.path.basename(world_plugin)]
    return sfplugin.build([(typ, header, FH.with_mhdt(subs, mhdt), fid)], info, author="S2S flight heights",
                          masters=masters)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--skyrim-world", default="Tamriel")
    ap.add_argument("--world-plugin", required=True)
    ap.add_argument("--world", default="SKY_Tamriel")
    ap.add_argument("--params", help="overlays_params.json of the world's overlay build (height offset, origin)")
    ap.add_argument("--height-offset", type=float)
    ap.add_argument("--starfield-esm", required=True, help="Starfield.esm (HEDR / form version)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    offset, origin = overlay_frame(a.params, a.world) if a.params else (0.0, (0.0, 0.0))
    if a.height_offset is not None:
        offset = a.height_offset
    src, sky = skyrim_mhdt(a.skyrim_data, a.skyrim_world)
    data = FH.from_skyrim(FH.read(sky), offset_m=offset, origin_m=origin)
    out = build(a.world_plugin, a.world, data, sfplugin.header_info(a.starfield_esm))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as fh:
        fh.write(out)
    x0, y0, x1, y1 = (int(v) for v in __import__("struct").unpack_from("<4h", data, 0))
    print(f"{a.out}: {a.world} with {src}'s {a.skyrim_world} MHDT -> cells x {x0}..{x1}, y {y0}..{y1}, "
          f"{len(data)} bytes, height offset {offset} m, origin {origin}; masters "
          f"{plugin_masters(a.world_plugin) + [os.path.basename(a.world_plugin)]}")


if __name__ == "__main__":
    main()
