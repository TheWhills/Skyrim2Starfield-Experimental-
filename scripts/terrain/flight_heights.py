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

--cells: every exterior cell of the world in that range gets its own MHDT (the planet world reads cells', not the
world's), on the load order's winning copy of the cell, whichever plugin it comes from (a town plugin's under its own
master list too): its FormIDs are translated into the output's masters, which add each winning plugin after the world
plugin's (so the output loads after every copy it replaces). Rebuild after any plugin that copies the world's cells is
rebuilt. For the whole of SKY_Tamriel: --cells -60 60 -50 50.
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


def build(world_plugin: str, world: str, mhdt: bytes, info, cells=(), masters=None) -> bytes:
    """The override plugin: `world`'s WRLD from world_plugin with mhdt, and its children group with cells
    [(header, subs, FormID, block label, sub-block label)] (already carrying their own MHDT, FormIDs in the output's
    numbering) if any. masters: the output's (default the world plugin's masters and itself; more may follow)."""
    recs = [r for r in sfplugin.records(world_plugin, [b"WRLD"]) if sfplugin.edid(r[2]).lower() == world.lower()]
    if len(recs) != 1:
        raise SystemExit(f"{world_plugin}: {len(recs)} WRLD named {world}")
    typ, header, subs, fid = recs[0]
    base = plugin_masters(world_plugin) + [os.path.basename(world_plugin)]
    masters = list(masters) if masters else base
    if [m.lower() for m in masters[:len(base)]] != [m.lower() for m in base]:
        raise ValueError("the output's masters must start with the world plugin's masters and the world plugin")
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


def plugin_names(path: str) -> list:
    """The files a plugin's FormID index bytes name: its masters, then itself."""
    return plugin_masters(path) + [os.path.basename(path)]


def local_fid(names, form) -> int:
    """form (file name, object id) in the numbering of a plugin whose FormID index bytes name `names`; KeyError when
    that plugin does not see the file."""
    low = [n.lower() for n in names]
    if form[0].lower() not in low:
        raise KeyError(f"{form[0]} is not among {names}")
    return (low.index(form[0].lower()) << 24) | (form[1] & 0xFFFFFF)


def translate(fid: int, src_names, out_names) -> int:
    """A FormID of the plugin naming src_names, in the plugin naming out_names (KeyError: out does not see its file)."""
    i = fid >> 24
    if i >= len(src_names):
        raise KeyError(f"FormID {fid:08X}: index {i} past the plugin's {len(src_names)} files")
    return local_fid(out_names, (src_names[i], fid))


# A converted exterior cell's fields (every one seen in the 5,755 SKY_Tamriel cell copies of the 2026-12-20 load order:
# DATA, XCLC, XCLW, XILS, XCWT, MHDT, EDID): those holding no FormID, those that are one FormID, those that are a list.
CELL_PLAIN = {b"EDID", b"FULL", b"DATA", b"XCLC", b"XCLW", b"XILS", b"MHDT"}
CELL_FORMID = {b"XCWT", b"XLCN", b"LTMP", b"XEZN", b"XCAS", b"XCMO", b"XCIM", b"XOWN"}
CELL_FORMID_LIST = {b"XCLR"}


def remap_cell(subs, fid: int, src_names, out_names):
    """(subs, FormID) of a cell of the plugin naming src_names, in the plugin naming out_names. ValueError on a field
    this does not know (it might hold a FormID), KeyError when out does not see a file the cell refers to."""
    out = []
    for s, d in subs:
        if s in CELL_FORMID and len(d) == 4:
            d = struct.pack("<I", translate(struct.unpack("<I", d)[0], src_names, out_names))
        elif s in CELL_FORMID_LIST and len(d) % 4 == 0:
            d = b"".join(struct.pack("<I", translate(v, src_names, out_names))
                         for v in struct.unpack(f"<{len(d) // 4}I", d))
        elif s not in CELL_PLAIN:
            raise ValueError(f"cell {fid:08X}: field {s.decode(errors='replace')} not known")
        out.append((s, d))
    return out, translate(fid, src_names, out_names)


def cell_files(subs, fid: int, src_names) -> set:
    """The files (lower case) a cell's FormIDs refer to."""
    fids = [fid] + [struct.unpack("<I", d)[0] for s, d in subs if s in CELL_FORMID and len(d) == 4]
    for s, d in subs:
        if s in CELL_FORMID_LIST and len(d) % 4 == 0:
            fids += list(struct.unpack(f"<{len(d) // 4}I", d))
    return {src_names[f >> 24].lower() for f in fids if f >> 24 < len(src_names)}


def winning_cells(load_order, find, world, want, skip=()):
    """{(x, y): (plugin name, its file names, cell)} of the last plugin in load_order holding each cell of `world`
    (file name, object id) - matched by the file that owns the world, so another world with the same raw FormID (a
    town's own worldspace) is not taken for it. find(name) -> path or None; plugins named in skip are left out (the
    output itself, from an earlier build)."""
    win = {}
    skip = {n.lower() for n in skip}
    for name in load_order:
        path = find(name)
        if not path or name.lower() in skip:
            continue
        names = plugin_names(path)
        try:
            local = local_fid(names, world)
        except KeyError:
            continue
        for xy, cell in world_cells(path, local, want).items():
            win[xy] = (name, names, cell)
    return win


def out_masters(base, win, order) -> list:
    """The output's masters: base (the world plugin's masters and itself, first, so its WRLD keeps its FormIDs), then
    in load order every other plugin a winning cell comes from or refers to (so the output loads after each winning
    copy and sees every file its FormIDs name)."""
    have = {m.lower() for m in base}
    need = set()
    for name, names, (_h, subs, fid, _b, _s) in win.values():
        need |= {name.lower()} | cell_files(subs, fid, names)
    extra = [n for n in order if n.lower() in need and n.lower() not in have]
    return list(base) + extra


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
        base = plugin_names(a.world_plugin)
        world = (base[world_fid >> 24], world_fid)
        ceiling = FH.skyrim_point_ceiling(FH.read(sky), offset, origin, a.z_shift)
        win = winning_cells(order, lambda n: where.get(n.lower()), world, want, skip=[os.path.basename(a.out)])
        masters = out_masters(base, win, order)
        skipped = []
        for (x, y), (name, names, (header, subs, fid, block, sub)) in sorted(win.items()):
            try:
                subs, fid = remap_cell(subs, fid, names, masters)
            except (KeyError, ValueError) as e:
                skipped.append(f"{x},{y} ({name}: {e})")
                continue
            data_c = FH.cell_mhdt(lambda px, py: (lambda h: offset + a.z_shift if h is None else h)(ceiling(px, py)), x, y)
            cells.append((header, FH.with_cell_mhdt(subs, data_c), fid, block, sub))
        by = {}
        for name, _n, _c in win.values():
            by[name] = by.get(name, 0) + 1
        print(f"{len(cells)} cells get their own MHDT (winning copies: {by}); skipped: {skipped}")
    out = build(a.world_plugin, a.world, data, sfplugin.header_info(a.starfield_esm), cells,
                masters if a.cells else None)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as fh:
        fh.write(out)
    x0, y0, x1, y1 = (int(v) for v in __import__("struct").unpack_from("<4h", data, 0))
    print(f"{a.out}: {a.world} with {src}'s {a.skyrim_world} MHDT -> cells x {x0}..{x1}, y {y0}..{y1}, "
          f"{len(data)} bytes, height offset {offset} m, origin {origin}; masters {plugin_masters(a.out)}")


if __name__ == "__main__":
    main()
