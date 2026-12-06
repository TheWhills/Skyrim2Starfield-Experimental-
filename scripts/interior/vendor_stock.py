"""A vendor's stock: its Skyrim merchant chest down to the items (2026-12-04, owner: "Yes, stock next";
docs/npc/vendors.md "Stock").

collect(ix, chest_refs) walks each merchant chest reference (its base CONT's CNTO) and every leveled item list under it
(LVLI: LVLD chance none, LVLF flags, LVLO level / item / count) to the items, and returns
    {"chests": {<chest ref key>: {"base", "edid", "entries": [{"ref", "count"}]}},
     "lists":  {<key>: {"edid", "flags", "chance_none", "global", "entries": [{"level", "ref", "count"}]}},
     "leaves": {<key>: {"type", "edid", "model", "stock": bool}}}
keys as the cell exports write them ("078C0B:Skyrim.esm"). "stock" marks the items this step converts (STOCK_TYPES: food,
drink, potions, ingredients, clutter, books, soul gems, as make_items.py's items); the batch adds their models to the
conversion, make_items.py makes them items, PluginSpike rebuilds the lists. Weapons, armour, ammunition, torches, keys
are left out (they need equipping: a step of their own) and counted.
"""
import struct
from typing import Dict, Iterable, List

# Skyrim record type -> the cell export's reference type the model conversion knows (make_items.ITEM_TYPES)
STOCK_TYPES = {"ALCH": "Ingestible", "INGR": "Ingredient", "MISC": "MiscItem", "BOOK": "MiscItem", "SLGM": "MiscItem"}
LVLO = struct.Struct("<HHIHH")          # Skyrim LVLO: level, unused, item, count, unused (12 bytes)


def vendor_chests(vendors) -> List[str]:
    """The merchant chests of a vendors JSON's "vendors" (2026-12-04): each vendor's shops' chests (vendors.py
    "factions"), or its own "chest" (the one-vendor test's file); each chest once, in order."""
    out = []
    for v in vendors:
        for c in ([f["chest"] for f in v["factions"]] if "factions" in v else [v["chest"]]):
            if c not in out:
                out.append(c)
    return out


def key_of(fid: int) -> str:
    return f"{fid & 0xFFFFFF:06X}:Skyrim.esm"


def fid_of(key: str) -> int:
    return int(key.split(":")[0], 16)


def _first(subs, sig):
    return next((bytes(d) for s, d in subs if s == sig), None)


def _zs(b) -> str:
    return (b or b"").split(b"\0")[0].decode("latin-1")


def collect(ix, chest_refs: Iterable[str]) -> Dict:
    """The stock under the merchant chest references (keys); ix: fo4sf.packages.Index of Skyrim.esm (subs / kind)."""
    out = {"chests": {}, "lists": {}, "leaves": {}, "missing": []}
    stack = []
    for ck in chest_refs:
        ref = fid_of(ck)
        if ref not in ix.records:
            out["missing"].append(ck)
            continue
        name = _first(ix.subs(ref), b"NAME")
        base = struct.unpack_from("<I", name)[0] if name and len(name) == 4 else None
        if base is None or ix.kind(base) != "CONT":
            out["missing"].append(ck)
            continue
        entries = []
        for s, d in ix.subs(base):
            if s == b"CNTO" and len(d) >= 8:
                item, count = struct.unpack_from("<Ii", d)
                entries.append({"ref": key_of(item), "count": count})
                stack.append(item)
        out["chests"][ck] = {"base": key_of(base), "edid": ix.edid(base), "entries": entries}
    while stack:
        fid = stack.pop()
        k = key_of(fid)
        if k in out["lists"] or k in out["leaves"]:
            continue
        kind = ix.kind(fid) if fid in ix.records else None
        if kind is None:
            out["missing"].append(k)
            continue
        subs = list(ix.subs(fid))
        if kind == "LVLI":
            lvld, lvlf, lvlg = _first(subs, b"LVLD"), _first(subs, b"LVLF"), _first(subs, b"LVLG")
            entries = []
            for s, d in subs:
                if s == b"LVLO" and len(d) >= LVLO.size:
                    level, _u, item, count, _u2 = LVLO.unpack_from(d)
                    entries.append({"level": level, "ref": key_of(item), "count": count})
                    stack.append(item)
            out["lists"][k] = {"edid": _zs(_first(subs, b"EDID")), "flags": lvlf[0] if lvlf else 0,
                               "chance_none": lvld[0] if lvld else 0,
                               "global": key_of(struct.unpack_from("<I", lvlg)[0]) if lvlg and len(lvlg) == 4 else None,
                               "entries": entries}
        else:
            out["leaves"][k] = {"type": kind, "edid": _zs(_first(subs, b"EDID")), "model": _zs(_first(subs, b"MODL")),
                                "stock": kind in STOCK_TYPES and bool(_first(subs, b"MODL"))}
    return out


def summary(stock: Dict) -> str:
    by = {}
    for v in stock["leaves"].values():
        by.setdefault((v["type"], v["stock"]), 0)
        by[(v["type"], v["stock"])] += 1
    made = ", ".join(f"{t} {n}" for (t, s), n in sorted(by.items()) if s)
    left = ", ".join(f"{t} {n}" for (t, s), n in sorted(by.items()) if not s)
    return (f"{len(stock['chests'])} chests, {len(stock['lists'])} lists, {len(stock['leaves'])} items "
            f"(converted: {made or 'none'}; left out: {left or 'none'})")
