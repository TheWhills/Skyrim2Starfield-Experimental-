"""Skyrim's containers (chests, barrels, sacks, wardrobes, end tables, satchels ...) as Starfield containers the player
can open (2026-12-06, owner: "still need to get containers acting as such"; docs/interior/containers.md).

Until now every Skyrim CONT reference in a converted cell was placed as a plain static of its converted model: it could
not be activated. collect(ix, refs, names) reads what PluginSpike needs to place a CONT instead, for every container
reference the batch converts (indoors, and outdoors around the town with --exterior-containers):

    {"bases": {<CONT key>: {"edid", "name", "bounds_m": [[x, y, z], [x, y, z]], "flags", "sound", "stock_ref",
                            "entries"}},
     "refs":  {<REFR key>: {"base", "owner": {"edid", "type", "rank"?} | None, "lock": {"level", "leveled", "key"} | None}}}

Skyrim -> Starfield, with the evidence (docs/interior/containers.md "Evidence"):
  - DATA flags (Skyrim: u8 flags + f32 weight): 0x1 allow sounds when animation, 0x2 respawns, 0x4 show owner - the same
    three bits, with the same names, in Starfield's one-byte CONT DATA (Mutagen 0.54.3 Skyrim / 0.55 Starfield
    Container.Flag; Starfield.esm: DATA 02 on 320 of 707 CONT, 08 on 200 outpost harvesters, 00 on 187). Kept & 0x7.
  - CNTO (item FormID, count) and the leveled lists under them: walked by vendor_stock.collect from one reference of
    each base ("stock_ref"); PluginSpike rebuilds what make_items.py made (food, drink, potions, ingredients, clutter,
    books, soul gems; gold as credits). Weapons, armour, clothing, ammunition, keys, torches are left out (equipping is
    a step of its own), so a wardrobe of clothes opens empty.
  - OBND (Skyrim: 6 x int16 game units): / 70 to metres, as our converted models are scaled (make_items.U).
  - SNAM / QNAM open / close sounds (SOUN EditorIDs: DRScSackOpen, DRScBarrelOpenSD, DRScNobleGeneralOpen ...):
    Skyrim's sounds are not Wwise events, so "sound" names the kind (SOUND_KINDS) and PluginSpike borrows a vanilla
    Starfield container's WED0 / WED1 for it. What each sounds like is unverified until heard in game.
  - XOWN / XRNK (the reference's own owner): as furniture (make_furniture.ref_owner); NPCs not placed by the build own
    nothing.
  - XLOC (20 bytes: u8 level, 3 unused, u32 key, u8 flags, 3 unused, 8 unknown; verified on the 9 locked containers
    of Riverwood and Whiterun: levels 0 / 25, flags 0 / 4): Skyrim's levels 1 / 25 / 50 / 75 / 100 / 255 (requires
    key) are Starfield's LockLevel values 1 / 25 / 50 / 75 / 100 / 255 (Mutagen enums). Keys (KEYM) are not converted,
    so a lock that needs its key (255) becomes Master (100) - pickable instead of shut for good; a level-0 lock is no
    lock. Flags 0x4 (xEdit's "Leveled Lock" for Skyrim; Mutagen calls bit 0x1 that, unresolved which) -> Starfield's
    LeveledLock 0x1.
"""
import re
import struct
from typing import Dict, Iterable, Optional

U = 70.0                                     # Skyrim units per metre (make_items.U)
FLAG_MASK = 0x7                              # allow sounds when animation, respawns, show owner
LOCK_LEVELS = (1, 25, 50, 75, 100)           # Skyrim = Starfield LockLevel values
LOCK_REQUIRES_KEY, LOCK_MASTER = 255, 100
SKYRIM_LEVELED_LOCK, STARFIELD_LEVELED_LOCK = 0x4, 0x1
# Skyrim open-sound EditorID (SNAM) -> the kind of sound PluginSpike borrows from a vanilla Starfield container
SOUND_KINDS = (
    (r"sack|satchel|body", "soft"),          # sacks, satchels, corpses: a rummage
    (r"", "box"),                            # chests, barrels, drawers, wardrobes, pots: a lid / door
)


def key_of(fid: int) -> str:
    return f"{fid & 0xFFFFFF:06X}:Skyrim.esm"


def fid_of(key: str) -> int:
    return int(key.split(":")[0], 16)


def _first(subs, sig) -> Optional[bytes]:
    return next((bytes(d) for s, d in subs if s == sig), None)


def sound_kind(open_sound_edid: Optional[str]) -> Optional[str]:
    """The sound kind of a Skyrim open sound's EditorID (None: the container is silent in Skyrim too)."""
    if not open_sound_edid:
        return None
    for rx, kind in SOUND_KINDS:
        if re.search(rx, open_sound_edid, re.I):
            return kind
    return None


def bounds_m(obnd: Optional[bytes]):
    """Skyrim OBND (6 x int16 game units) as [[x1, y1, z1], [x2, y2, z2]] metres; None without one."""
    if not obnd or len(obnd) < 12:
        return None
    v = struct.unpack_from("<6h", obnd)
    return [[round(x / U, 4) for x in v[:3]], [round(x / U, 4) for x in v[3:]]]


def lock_of(xloc: Optional[bytes]):
    """A reference's XLOC as {"level", "leveled", "key"} in Starfield's terms, or None (no lock / level 0)."""
    if not xloc or len(xloc) < 9:
        return None
    level, key, flags = xloc[0], struct.unpack_from("<I", xloc, 4)[0], xloc[8]
    if level == 0:
        return None
    out = {"level": level if level in LOCK_LEVELS else LOCK_MASTER, "leveled": bool(flags & SKYRIM_LEVELED_LOCK),
           "key": key_of(key) if key else None}
    if level == LOCK_REQUIRES_KEY or level not in LOCK_LEVELS:
        out["skyrim_level"] = level                       # 255: its key is not converted, so pickable as Master
    return out


def ref_owner(ix, fid):
    """The reference's own owner (XOWN; XRNK the faction rank), as make_furniture.ref_owner."""
    subs = ix.subs(fid)
    own = _first(subs, b"XOWN")
    if own is None or len(own) < 4:
        return None
    o = struct.unpack_from("<I", own)[0]
    kind = ix.kind(o) if o in ix.records else None
    if kind not in ("NPC_", "FACT") or not ix.edid(o):
        return None
    out = {"edid": ix.edid(o), "type": kind}
    rank = _first(subs, b"XRNK")
    if rank is not None and len(rank) >= 4 and kind == "FACT":
        out["rank"] = struct.unpack_from("<i", rank)[0]
    return out


def base_info(ix, base: int, names: Dict[int, str]) -> Dict:
    subs = list(ix.subs(base))
    edid = ix.edid(base) or key_of(base)
    full = _first(subs, b"FULL")
    name = None
    if full and len(full) == 4:                           # Skyrim.esm is localized: a string id
        name = names.get(struct.unpack_from("<I", full)[0])
    elif full:
        name = full.split(b"\0")[0].decode("cp1252", "replace")
    data = _first(subs, b"DATA")
    snd = _first(subs, b"SNAM")
    snd_edid = ix.edid(struct.unpack_from("<I", snd)[0]) if snd and len(snd) >= 4 else None
    return {"edid": edid, "name": name or edid, "bounds_m": bounds_m(_first(subs, b"OBND")),
            "flags": (data[0] if data else 0) & FLAG_MASK, "sound": sound_kind(snd_edid), "open_sound": snd_edid,
            "entries": sum(1 for s, _ in subs if s == b"CNTO")}


def collect(ix, ref_keys: Iterable[str], names: Optional[Dict[int, str]] = None) -> Dict:
    """bases / refs (module doc) of the container references `ref_keys`; references that are missing or whose base
    is not a CONT go to "missing". ix: fo4sf.packages.Index of Skyrim.esm."""
    names = names or {}
    out = {"bases": {}, "refs": {}, "missing": []}
    for rk in ref_keys:
        if rk in out["refs"]:
            continue
        ref = fid_of(rk)
        if ref not in ix.records:
            out["missing"].append(rk)
            continue
        subs = ix.subs(ref)
        nm = _first(subs, b"NAME")
        base = struct.unpack_from("<I", nm)[0] if nm and len(nm) == 4 else None
        if base is None or base not in ix.records or ix.kind(base) != "CONT":
            out["missing"].append(rk)
            continue
        bk = key_of(base)
        if bk not in out["bases"]:
            out["bases"][bk] = dict(base_info(ix, base, names), stock_ref=None)
        if out["bases"][bk]["stock_ref"] is None and out["bases"][bk]["entries"]:
            out["bases"][bk]["stock_ref"] = rk                # the stock is the base's: one reference walks it
        out["refs"][rk] = {"base": bk, "owner": ref_owner(ix, ref), "lock": lock_of(_first(subs, b"XLOC"))}
    return out


def stock_refs(cont: Dict):
    """The references whose base's contents vendor_stock.collect walks (one per base with CNTO)."""
    return [b["stock_ref"] for _, b in sorted(cont["bases"].items()) if b.get("stock_ref")]


def summary(cont: Dict) -> str:
    locked = sum(1 for r in cont["refs"].values() if r["lock"])
    owned = sum(1 for r in cont["refs"].values() if r["owner"])
    empty = sum(1 for b in cont["bases"].values() if not b["entries"])
    return (f"{len(cont['refs'])} container references of {len(cont['bases'])} bases ({empty} empty in Skyrim), "
            f"{owned} owned, {locked} locked" + (f"; {len(cont['missing'])} not read" if cont["missing"] else ""))
