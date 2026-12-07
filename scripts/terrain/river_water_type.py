r"""Tamriel's river water as another water type, on the already staged exterior, without restaging it (2026-12-07;
docs/terrain/skyrim-tamriel.md "River flow test"). Owner, after the river flow test: WaterOceanDark "is wayyy better
color wise for everything" (also the Whiterun pick, 2026-11-27).

The rivers are vanilla Water16mClearLake activators (039FD6, water type WTFM = WaterClearLake) placed by
make_skyrim_objects.py lod --river-water; a placed vanilla base cannot take another water type, so
  apply    adds one ACTI to the staged plugin: a byte copy of 039FD6 from Starfield.esm with its own EditorID and WTFM =
           --water-type (its FormIDs all point into Starfield.esm, the plugin's master 0, so they stay valid), points
           every river piece at it (esm_patch.set_ref_bases) and records it in objects.json (the base keeps "vanilla", so
           LOD and the test scripts treat it as before; "water_type" lets a restage write the same: TerrainOverlays).
           Run again with another type: the same ACTI's WTFM is changed in place. One-time backups (.before_river_water).
  restore  puts the plugin, objects.json and formids.json back from those backups.
Then reinstall the exterior (tools/owner/river_water.ps1 does all of it).

    python -I scripts\terrain\river_water_type.py apply --staging C:\Modding\staging\skyrim_all ^
        --starfield-data <Starfield>\Data [--water-type 0560D0] [--dry-run]
    python -I scripts\terrain\river_water_type.py restore --staging C:\Modding\staging\skyrim_all
"""
import argparse
import json
import mmap
import os
import shutil
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

from fo4sf import esm_patch, fo4land  # noqa: E402

BACKUP = ".before_river_water"
RIVER_EDID = "SKY_RiverWaterVanilla"                 # skyrimsea.VANILLA_WATER_EDID
RIVER_SRC = "river_water_vanilla:"                   # skyrimsea.VANILLA_WATER_SRC
TEMPLATE = "039FD6"                                  # Water16mClearLake
WATER_TYPES = {"0560D0": "WaterOceanDark", "0560CF": "WaterOceanClear", "0560D1": "WaterOceanAlgae",
               "062BE5": "WaterClearSterile", "01C0CC": "WaterClearLake", "190D1F": "WaterSilt", "000018": "WaterClear"}


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def save(path, value):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(path + ".tmp", path)


def read_record(buf, group: bytes, fid: int) -> tuple:
    """(header tuple, [(sig, data)]) of a top-group record, decompressed."""
    found = esm_patch.find_record(buf, group, fid)
    if found is None:
        raise ValueError(f"{fid:06X} is not in the {group.decode()} group")
    off, flags = found
    hdr = esm_patch._HDR.unpack_from(buf, off)
    data = bytes(buf[off + 24:off + 24 + hdr[1]])
    if flags & esm_patch.COMPRESSED:
        data = zlib.decompress(data[4:])
    return hdr, esm_patch._fields(data)


def water_record(template: tuple, fid: int, edid: str, water_type: int) -> bytes:
    """The template record (read_record) as a new uncompressed record: own FormID, EditorID and WTFM."""
    hdr, fields = template
    if b"WTFM" not in {s for s, _d in fields}:
        raise ValueError("the template has no WTFM")
    repl = {b"EDID": esm_patch.zstring(edid), b"WTFM": struct.pack("<I", water_type)}
    body = esm_patch._pack_fields([(s, repl.get(s, d)) for s, d in fields])
    typ, _size, flags, _fid, vc, fv, unk = hdr
    return esm_patch._HDR.pack(typ, len(body), flags & ~esm_patch.COMPRESSED, fid, vc, fv, unk) + body


def add_record(data: bytes, group: bytes, rec: bytes, before: bytes = b"STAT") -> bytes:
    """rec appended to the top group `group`; without one, a new top group in front of `before` (or WRLD). HEDR: the
    record (and group) counted, the next object ID past the record's."""
    buf = bytearray(data)
    count, nxt, _m = esm_patch.header(buf)
    tops = [it for it in fo4land.iter_items(buf, esm_patch.len_tes4(buf), len(buf)) if it[0] == "GRUP"]
    fid = struct.unpack_from("<I", rec, 12)[0]
    have = next((it for it in tops if it[3] == group), None)
    if have:
        _g, gstart, gend, _l, _t = have
        out = buf[:gend] + rec + buf[gend:]
        struct.pack_into("<I", out, gstart + 4, gend - gstart + len(rec))
        added = 1
    else:
        at = next((it for it in tops if it[3] in (before, b"WRLD")), None)
        if at is None:
            raise ValueError(f"no {before.decode()} or WRLD group")
        gstart = at[1]
        ghead = bytearray(buf[gstart:gstart + 24])
        struct.pack_into("<I", ghead, 4, 24 + len(rec))
        ghead[8:12] = group
        out = buf[:gstart] + ghead + rec + buf[gstart:]
        added = 2
    esm_patch._set_hedr(out, count + added, max(nxt, (fid & 0xFFFFFF) + 1))
    return bytes(out)


def set_water_type(data: bytes, fid: int, water_type: int) -> bytes:
    """WTFM of the plugin's own ACTI fid changed in place."""
    buf = bytearray(data)
    found = esm_patch.find_record(buf, b"ACTI", fid)
    if found is None:
        raise ValueError(f"ACTI {fid:08X} not in the plugin")
    off, flags = found
    if flags & esm_patch.COMPRESSED:
        raise ValueError(f"ACTI {fid:08X} is compressed")
    size = struct.unpack_from("<I", buf, off + 4)[0]
    p, end = off + 24, off + 24 + size
    while p + 6 <= end:
        sig, n = bytes(buf[p:p + 4]), struct.unpack_from("<H", buf, p + 4)[0]
        if sig == b"WTFM" and n == 4:
            struct.pack_into("<I", buf, p + 6, water_type)
            return bytes(buf)
        p += 6 + n
    raise ValueError(f"ACTI {fid:08X} has no WTFM")


def patch(plugin: bytes, objects: dict, formids: dict, template: tuple, water_type: str) -> tuple:
    """(plugin, objects, formids, report). The rivers' base (RIVER_EDID) gets "water_type" and "patched_base"."""
    objects = dict(objects, bases=[dict(b) for b in objects["bases"]])
    bi = next((i for i, b in enumerate(objects["bases"]) if b.get("edid") == RIVER_EDID), None)
    if bi is None:
        raise ValueError(f"no {RIVER_EDID} base in objects.json (built without lod --river-water)")
    base = objects["bases"][bi]
    if base.get("vanilla", "").upper() != TEMPLATE:
        raise ValueError(f"the rivers are {base.get('vanilla')}, not the 16 m pieces {TEMPLATE} (lod --river-water-cells?)")
    _count, nxt, masters = esm_patch.header(plugin)
    wt = int(water_type, 16)
    name = WATER_TYPES.get(water_type.upper(), water_type.upper())
    if base.get("patched_base"):
        fid = (masters << 24) | int(base["patched_base"], 16)
        plugin = set_water_type(plugin, fid, wt)
        base["water_type"] = water_type.upper()
        return plugin, objects, formids, {"activator": f"{fid:08X} (kept)", "water type": name, "references": 0}
    fid = (masters << 24) | (nxt & 0xFFFFFF)
    plugin = add_record(plugin, b"ACTI", water_record(template, fid, "SKY_RiverWater", wt))
    ids = formids["refs"]
    to_set = {(masters << 24) | int(ids[r["src"]], 16): fid for r in objects["refs"]
              if r["base"] == bi and (r.get("src") or "").startswith(RIVER_SRC) and r["src"] in ids}
    plugin, n, missing = esm_patch.set_ref_bases(plugin, to_set)
    if missing:
        raise ValueError(f"{len(missing)} river pieces not in the plugin, e.g. {missing[0]:08X}")
    base["water_type"] = water_type.upper()
    base["patched_base"] = f"{fid & 0xFFFFFF:06X}"
    return plugin, objects, formids, {"activator": f"{fid:08X} (new)", "water type": name, "references": n}


def cmd_apply(a):
    prm = load(os.path.join(a.staging, "overlays_params.json"))
    paths = {k: os.path.join(a.staging, n) for k, n in
             (("plugin", prm["plugin"]), ("objects", "objects.json"), ("formids", "formids.json"))}
    with open(paths["plugin"], "rb") as f:
        plugin = f.read()
    with open(os.path.join(a.starfield_data, "Starfield.esm"), "rb") as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as sf:
        template = read_record(sf, b"ACTI", int(TEMPLATE, 16))
    out, objects, formids, rep = patch(plugin, load(paths["objects"]), load(paths["formids"]), template, a.water_type)
    print(f"river water: activator {rep['activator']}, water type {rep['water type']} ({a.water_type.upper()}), "
          f"{rep['references']:,} river pieces pointed at it")
    if a.dry_run:
        return 0
    for p in paths.values():
        if not os.path.exists(p + BACKUP):
            shutil.copy2(p, p + BACKUP)
    with open(paths["plugin"] + ".tmp", "wb") as f:
        f.write(out)
    os.replace(paths["plugin"] + ".tmp", paths["plugin"])
    save(paths["objects"], objects)
    save(paths["formids"], formids)
    print(f"patched {paths['plugin']}; reinstall the exterior. Backups: *{BACKUP}")
    return 0


def cmd_restore(a):
    prm = load(os.path.join(a.staging, "overlays_params.json"))
    n = 0
    for name in (prm["plugin"], "objects.json", "formids.json"):
        p = os.path.join(a.staging, name)
        if os.path.exists(p + BACKUP):
            shutil.copy2(p + BACKUP, p)
            os.remove(p + BACKUP)
            n += 1
    print(f"restored {n} files in {a.staging}; reinstall the exterior")
    return 0 if n else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("apply", "restore"))
    ap.add_argument("--staging", required=True)
    ap.add_argument("--starfield-data", default="")
    ap.add_argument("--water-type", default="0560D0", help="WATR hex in Starfield.esm (default WaterOceanDark)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "apply" and not a.starfield_data:
        sys.exit("apply needs --starfield-data")
    return cmd_apply(a) if a.cmd == "apply" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
