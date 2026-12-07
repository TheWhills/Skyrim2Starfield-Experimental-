r"""The planet ocean's water type in the staged build, in place (2026-12-07, owner: "can we make the ocean the color of
the water i like"). The sea round Skyrim is the planet's own ocean (docs/terrain/skyrim-tamriel.md "Custom planet"),
whose water comes from its ocean biome's INAM (a WATR): make_planet.py copied OceanLife04's, WaterOceanClear 0560CF,
and now writes WaterOceanDark 0560D0 (--ocean-water). This changes the INAM of the planet plugin's <Name>OceanNoCoating
biome without a planet rebuild; the record keeps its size. Backup <plugin>.before_ocean_water once.

    python -I scripts\terrain\ocean_water_type.py --staging C:\Modding\staging\skyrim_all [--water 0560D0]
    python -I scripts\terrain\ocean_water_type.py --staging C:\Modding\staging\skyrim_all --restore
Reinstall afterwards (tools/owner/ocean_water.ps1 does both).
"""
import argparse
import json
import os
import shutil
import struct
import sys

SUFFIX = "OceanNoCoating"
COMPRESSED = 0x40000


def biomes(buf: bytes, off: int = 0, end: int = None):
    """(record offset, EditorID, {subrecord: data offset}) of every BIOM, groups walked."""
    end = len(buf) if end is None else end
    while off < end:
        typ, size = struct.unpack_from("<4sI", buf, off)
        if typ == b"GRUP":
            yield from biomes(buf, off + 24, off + size)
            off += size
            continue
        if typ == b"BIOM":
            flags = struct.unpack_from("<I", buf, off + 8)[0]
            if flags & COMPRESSED:
                raise ValueError(f"compressed BIOM at {off}")
            o, edid, subs = off + 24, "", {}
            while o < off + 24 + size:
                s, n = struct.unpack_from("<4sH", buf, o)
                subs.setdefault(s, o + 6)
                if s == b"EDID":
                    edid = buf[o + 6: o + 6 + n].rstrip(b"\0").decode("latin1")
                o += 6 + n
            yield off, edid, subs
        off += 24 + size


def set_ocean_water(plugin: bytes, water: int) -> tuple:
    """(new plugin bytes, EditorID, old water) for the one <Name>OceanNoCoating biome."""
    hits = [(e, subs) for _o, e, subs in biomes(plugin, 24 + struct.unpack_from("<I", plugin, 4)[0])
            if e.endswith(SUFFIX)]
    if len(hits) != 1:
        raise ValueError(f"expected one *{SUFFIX} biome, found {[e for e, _s in hits]}")
    edid, subs = hits[0]
    if b"INAM" not in subs:
        raise ValueError(f"{edid} has no INAM (water type)")
    at = subs[b"INAM"]
    old = struct.unpack_from("<I", plugin, at)[0]
    return plugin[:at] + struct.pack("<I", water) + plugin[at + 4:], edid, old


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staging", required=True)
    ap.add_argument("--water", default="0560D0", help="Starfield.esm WATR hex (default WaterOceanDark)")
    ap.add_argument("--restore", action="store_true", help="put the plugin back from its backup")
    a = ap.parse_args(argv)
    with open(os.path.join(a.staging, "overlays_params.json"), encoding="utf-8-sig") as f:
        prm = json.load(f)
    if not prm.get("mars"):
        sys.exit("the build has no planet plugin (overlays_params.json 'mars')")
    path = os.path.join(a.staging, prm["mars"]["plugin"])
    backup = path + ".before_ocean_water"
    if a.restore:
        if not os.path.exists(backup):
            sys.exit(f"no backup {backup}: nothing to restore")
        shutil.copy2(backup, path)
        print(f"{path}: restored")
        return
    with open(path, "rb") as f:
        plugin = f.read()
    new, edid, old = set_ocean_water(plugin, int(a.water, 16))
    if new == plugin:
        print(f"{edid}: water already {old:06X}")
        return
    if not os.path.exists(backup):
        shutil.copy2(path, backup)
    if os.path.exists(path):                        # staging files may be hard links: never write through one
        os.remove(path)
    with open(path, "wb") as f:
        f.write(new)
    print(f"{edid}: water {old:06X} -> {int(a.water, 16):06X}")


if __name__ == "__main__":
    main()
