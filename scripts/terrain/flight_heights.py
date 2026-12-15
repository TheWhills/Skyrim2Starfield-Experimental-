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
import glob
import json
import os
import re
import struct
import sys
import zlib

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
    return [m.decode("utf-8") for m in re.findall(rb"MAST..([^\0]+)\0", head, re.S)]


def build(world_plugin: str, world: str, mhdt: bytes, info, cells=()) -> bytes:
    """The override plugin: `world`'s WRLD from world_plugin with mhdt, and its children group with cells
    [(header, subs, FormID, block label, sub-block label)] (already carrying their own MHDT) if any."""
    recs = [r for r in sfplugin.records(world_plugin, [b"WRLD"]) if sfplugin.edid(r[2]).lower() == world.lower()]
    if len(recs) != 1:
        raise SystemExit(f"{world_plugin}: {len(recs)} WRLD named {world}")
    typ, header, subs, fid = recs[0]
    masters = plugin_masters(world_plugin) + [os.path.basename(world_plugin)]
    wrld = sfplugin.record_bytes(typ, header, FH.with_mhdt(subs, mhdt), fid)
    if cells:
        wrld += cell_group(fid, cells)
    tail = struct.pack("<4sI4si", b"GRUP", 24 + len(wrld), b"WRLD", 0) + bytes(8) + wrld
    return sfplugin.build([], info, author="S2S flight heights", masters=masters, tail=tail,
                          tail_records=1 + len(cells))


def usable(plugin_path: str, masters) -> bool:
    """A record of this plugin keeps its FormIDs' meaning in a plugin with `masters` when the plugin's own masters
    and the plugin itself start that list in the same order."""
    own = [m.lower() for m in plugin_masters(plugin_path) + [os.path.basename(plugin_path)]]
    return own == [m.lower() for m in masters[:len(own)]]


# ------------------------------------------------------------------------------------------------- cell overrides
def world_cells(path: str, world_fid: int, want) -> dict:
    """{(x, y): (CELL header, [(sig, data)], FormID, block label, sub-block label)} of the exterior cells of world
    world_fid (this plugin's FormID) at the grid positions in want."""
    with open(path, "rb") as fh:
        d = fh.read()
    out = {}

    def walk(a, b, stack):
        j = a
        while j < b:
            typ, size = d[j:j + 4], struct.unpack_from("<I", d, j + 4)[0]
            if typ == b"GRUP":
                label, gtype = d[j + 8:j + 12], struct.unpack_from("<i", d, j + 12)[0]
                if gtype == 0 and label != b"WRLD":
                    j += size
                    continue
                walk(j + 24, j + size, stack + [(gtype, label)])
                j += size
                continue
            flags, fid = struct.unpack_from("<II", d, j + 8)
            if typ == b"CELL" and (1, struct.pack("<I", world_fid)) in stack:
                body = d[j + 24:j + 24 + size]
                if flags & sfplugin.COMPRESSED:
                    body = zlib.decompress(body[4:])
                subs = [(s, bytes(v)) for s, v in sfplugin.fo4land.iter_subrecords(body)]
                xclc = [v for s, v in subs if s == b"XCLC"]
                if xclc:
                    xy = struct.unpack_from("<ii", xclc[0], 0)
                    labels = dict(stack)
                    if xy in want and 4 in labels and 5 in labels:
                        out[xy] = (d[j:j + 24], subs, fid, labels[4], labels[5])
            j += 24 + size
    walk(struct.unpack_from("<I", d, 4)[0] + 24, len(d), [])
    return out


def winning_cells(load_order, find, world_fid: int, want):
    """{(x, y): (plugin name, cell)} of the last plugin in load_order holding each cell (find(name) -> path or None)."""
    win = {}
    for name in load_order:
        path = find(name)
        if path:
            for xy, cell in world_cells(path, world_fid, want).items():
                win[xy] = (name, cell)
    return win


def cell_group(world_fid: int, cells) -> bytes:
    """The world's children group holding cells [(header, subs, FormID, block label, sub-block label)], grouped into
    their exterior blocks and sub-blocks (labels as the source plugins had them)."""
    blocks = {}
    for header, subs, fid, block, sub in sorted(cells, key=lambda c: (c[3], c[4], c[2])):
        blocks.setdefault(block, {}).setdefault(sub, []).append(sfplugin.record_bytes(b"CELL", header, subs, fid))

    def grup(label: bytes, gtype: int, body: bytes) -> bytes:
        return struct.pack("<4sI4si", b"GRUP", 24 + len(body), label, gtype) + bytes(8) + body
    body = b"".join(grup(b, 4, b"".join(grup(s, 5, b"".join(recs)) for s, recs in subs.items()))
                    for b, subs in blocks.items())
    return grup(struct.pack("<I", world_fid), 1, body)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--skyrim-world", default="Tamriel")
    ap.add_argument("--world-plugin", required=True)
    ap.add_argument("--world", default="SKY_Tamriel")
    ap.add_argument("--params", help="overlays_params.json of the world's overlay build (height offset, origin)")
    ap.add_argument("--height-offset", type=float)
    ap.add_argument("--starfield-esm", required=True, help="Starfield.esm (HEDR / form version)")
    ap.add_argument("--cells", type=int, nargs=4, metavar=("X0", "X1", "Y0", "Y1"),
                    help="also give these exterior cells (overlay grid) their own MHDT; the planet world copies no "
                         "world MHDT but reads cells'")
    ap.add_argument("--z-shift", type=float, default=0.0,
                    help="metres added to cell ceilings: the planet world's height shift (-200 for Nirn, measured)")
    ap.add_argument("--load-order", help="plugins.txt (to find each cell's winning plugin)")
    ap.add_argument("--plugin-dir", action="append", default=[],
                    help="folders holding plugins; later ones win (game Data, then MO2 mods by priority)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    offset, origin = overlay_frame(a.params, a.world) if a.params else (0.0, (0.0, 0.0))
    if a.height_offset is not None:
        offset = a.height_offset
    src, sky = skyrim_mhdt(a.skyrim_data, a.skyrim_world)
    data = FH.from_skyrim(FH.read(sky), offset_m=offset, origin_m=origin)
    cells = []
    if a.cells:
        x0, x1, y0, y1 = a.cells
        want = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
        where = {}
        for folder in a.plugin_dir:
            for path in glob.glob(os.path.join(folder, "*.es[mp]")):
                where[os.path.basename(path).lower()] = path
        with open(a.load_order, encoding="utf-8") as fh:
            order = [ln[1:].strip() for ln in fh if ln.startswith("*")]
        world_fid = [r[3] for r in sfplugin.records(a.world_plugin, [b"WRLD"])
                     if sfplugin.edid(r[2]).lower() == a.world.lower()][0]
        masters = plugin_masters(a.world_plugin) + [os.path.basename(a.world_plugin)]
        ceiling = FH.skyrim_point_ceiling(FH.read(sky), offset, origin, a.z_shift)
        skipped = []
        for (x, y), (name, (header, subs, fid, block, sub)) in sorted(
                winning_cells(order, lambda n: where.get(n.lower()), world_fid, want).items()):
            if not usable(where[name.lower()], masters):
                skipped.append(f"{x},{y} ({name})")
                continue
            data_c = FH.cell_mhdt(lambda px, py: (lambda h: offset + a.z_shift if h is None else h)(ceiling(px, py)), x, y)
            cells.append((header, FH.with_cell_mhdt(subs, data_c), fid, block, sub))
        print(f"{len(cells)} cells get their own MHDT; skipped (winning plugin's masters differ): {skipped}")
    out = build(a.world_plugin, a.world, data, sfplugin.header_info(a.starfield_esm), cells)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as fh:
        fh.write(out)
    x0, y0, x1, y1 = (int(v) for v in __import__("struct").unpack_from("<4h", data, 0))
    print(f"{a.out}: {a.world} with {src}'s {a.skyrim_world} MHDT -> cells x {x0}..{x1}, y {y0}..{y1}, "
          f"{len(data)} bytes, height offset {offset} m, origin {origin}; masters "
          f"{plugin_masters(a.world_plugin) + [os.path.basename(a.world_plugin)]}")


if __name__ == "__main__":
    main()
