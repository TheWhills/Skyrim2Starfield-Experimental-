"""Skyrim exterior references -> the placement export the object pipeline reads (docs/CELL-EXPORT.md, schema v2), so
exterior.select / exterior.place / dotnet/TerrainOverlays take Skyrim objects exactly as they take FO4's.

Read straight from Skyrim.esm with fo4land's record walker (24-byte headers, zlib records, WRLD -> blocks -> CELL ->
persistent / temporary children). Per reference: FormKey "XXXXXX:Skyrim.esm", base type in Mutagen's names (STAT ->
Static, TREE -> Tree, ...), base EditorID / FormKey / model (MODL; armour's world model MOD2), position and rotation
(DATA, game units and radians), scale (XSCL), the raw record flags and the 0x800 initially-disabled mask, persistence
(0x400 or the worldspace's persistent cell), the exterior cell (XCLC, or floor(position / 4096) for persistent refs)
and the enable parent (XESP). Placed actors (ACHR) go to deferred_refs: NPCs are not translated.

Alternate textures (2026-11-25, docs/terrain/skyrim-objects.md "Snowy roads"): a base's MODS swaps the texture set of
named shapes of its model (RoadChunkM01Snow: the plain road mesh with snow textures). alternate_textures reads them as
the game loads them (Skyrim.esm, then Update.esm and the DLC masters overriding records and adding texture sets);
export_world puts them on each reference as "alt_textures".
"""
import hashlib
import json
import math
import os
import struct

from fo4sf import fo4land

SIG_TYPES = {
    "STAT": "Static", "MSTT": "MovableStatic", "TREE": "Tree", "FLOR": "Flora", "FURN": "Furniture", "DOOR": "Door",
    "ACTI": "Activator", "CONT": "Container", "MISC": "MiscItem", "LIGH": "Light", "TXST": "TextureSet",
    "IDLM": "IdleMarker", "SOUN": "SoundMarker", "ASPC": "AcousticSpace", "ALCH": "Ingestible", "WEAP": "Weapon",
    "AMMO": "Ammunition", "ARMO": "Armor", "BOOK": "Book", "INGR": "Ingredient", "KEYM": "Key", "SLGM": "SoulGem",
    "SCRL": "Scroll", "APPA": "AlchemicalApparatus", "ADDN": "AddonNode", "ARTO": "ArtObject", "HAZD": "Hazard",
    "EXPL": "Explosion", "PROJ": "Projectile", "SCOL": "StaticCollection", "NPC_": "Npc", "LVLN": "LeveledNpc",
}
# what Skyrim places outdoors that becomes a plain Starfield static (visuals + collision, no function)
CONVERT_TYPES = ("Static", "StaticCollection", "MovableStatic", "Tree", "Flora", "Furniture", "Door", "Activator",
                 "Container", "MiscItem", "Ingestible", "Weapon", "Ammunition", "Armor", "Book", "Ingredient", "Key",
                 "SoulGem", "Scroll", "AlchemicalApparatus")
PLACED = (b"REFR", b"ACHR", b"PGRE", b"PHZD", b"PMIS", b"PARW", b"PBEA", b"PFLA", b"PCON", b"PBAR")
DELETED, PERSISTENT, DISABLED = 0x20, 0x400, 0x800


# the official masters in the game's load order: later records override earlier ones (alternate_textures)
LOAD_ORDER = ("Skyrim.esm", "Update.esm", "Dawnguard.esm", "HearthFires.esm", "Dragonborn.esm")
TXST_SLOTS = 8                                  # TX00..TX07 = BSShaderTextureSet slots 0..7 (diffuse, normal, ...)


def formkey(fid: int, plugin: str = "Skyrim.esm") -> str:
    return f"{fid & 0xFFFFFF:06X}:{plugin}"


def parse_mods(d: bytes) -> list:
    """[(3D name, texture set FormID as stored, 3D index)] of a MODS field: u32 count, then per entry u32 name length,
    the name (no terminator), u32 TXST FormID, u32 3D index (verified on RoadChunkM01Snow 000B23F4: 2 entries,
    'RoadChunkM01:2' -> 00000891 index 1, 'RoadChunkM01:0' -> 00100618 index 0)."""
    if len(d) < 4:
        return []
    n, p, out = struct.unpack_from("<I", d)[0], 4, []
    for _ in range(n):
        if p + 4 > len(d):
            break
        ln = struct.unpack_from("<I", d, p)[0]
        if p + 4 + ln + 8 > len(d):
            break
        name = bytes(d[p + 4:p + 4 + ln]).split(b"\0", 1)[0].decode("cp1252", "replace")
        fid, index = struct.unpack_from("<II", d, p + 4 + ln)
        out.append((name, fid, index))
        p += 4 + ln + 8
    return out


def _texture_path(t: str) -> str:
    t = t.replace("/", "\\").lstrip("\\")
    return t if not t or t.lower().startswith("textures\\") else "textures\\" + t


def alternate_textures(data_dir: str, plugins=LOAD_ORDER, wanted_sigs=tuple(SIG_TYPES)) -> dict:
    """{base formkey: [{"name", "index", "textures": [8 paths, '' = none]}]} for every base whose winning record (the
    last plugin of `plugins` found in data_dir that has it) carries MODS; texture sets resolve the same way. FormIDs are
    read through each plugin's master list. Entries whose texture set is missing are left out."""
    want = {s.encode() for s in wanted_sigs if s != "TXST"}
    present = [n for n in plugins if os.path.isfile(os.path.join(data_dir, n))]
    mods, txst = {}, {}
    for name in present:
        with fo4land.Plugin(os.path.join(data_dir, name)) as p:
            masters = [fo4land.zstring(d) for sig, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, 0))
                       if sig == b"MAST"]

            def key(fid):
                i = fid >> 24
                return formkey(fid, masters[i] if i < len(masters) else name)

            for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
                if item[0] != "GRUP" or (item[3] not in want and item[3] != b"TXST"):
                    continue
                for typ, off, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
                    if typ == "GRUP":
                        continue
                    fields = [] if flags & DELETED else list(fo4land.iter_subrecords(fo4land.record_data(p.buf, off)))
                    if typ == b"TXST":
                        tex = [""] * TXST_SLOTS
                        for sig, d in fields:
                            if sig[:2] == b"TX" and sig[2:].isdigit() and int(sig[2:]) < TXST_SLOTS:
                                tex[int(sig[2:])] = _texture_path(fo4land.zstring(d))
                        txst[key(fid)] = tex
                        continue
                    entries = None                  # an override without MODS removes the earlier swaps
                    for sig, d in fields:
                        if sig == b"MODS":
                            entries = [(n, key(t), i) for n, t, i in parse_mods(d)]
                    mods[key(fid)] = entries
    out = {}
    for base, entries in mods.items():
        got = [{"name": n, "index": i, "textures": list(txst[t])} for n, t, i in entries or () if t in txst]
        if got:
            out[base] = got
    return out


def directional_materials(data_dir: str, plugins=LOAD_ORDER) -> dict:
    """{STAT formkey: {"max_angle", "material": MATO formkey, "edid": the MATO's EditorID}} for every static whose
    winning record's DNAM names a directional material (Skyrim's snow on the tops of rocks: SnowMaterialObject1P ...).
    STAT DNAM (verified 2026-11-25 on RoadChunkM01Snow and Tamriel's rocks): f32 max angle (degrees, 90 typical), u32
    MATO FormID (0 = none); Update.esm's 12-byte form adds a u32."""
    present = [n for n in plugins if os.path.isfile(os.path.join(data_dir, n))]
    dnam, mato = {}, {}
    for name in present:
        with fo4land.Plugin(os.path.join(data_dir, name)) as p:
            masters = [fo4land.zstring(d) for sig, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, 0))
                       if sig == b"MAST"]

            def key(fid):
                i = fid >> 24
                return formkey(fid, masters[i] if i < len(masters) else name)

            for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
                if item[0] != "GRUP" or item[3] not in (b"STAT", b"MATO"):
                    continue
                for typ, off, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
                    if typ == "GRUP":
                        continue
                    fields = [] if flags & DELETED else list(fo4land.iter_subrecords(fo4land.record_data(p.buf, off)))
                    if typ == b"MATO":
                        data = next((bytes(d) for s, d in fields if s == b"DATA" and len(d) >= 8), b"")
                        mato[key(fid)] = (next((fo4land.zstring(d) for s, d in fields if s == b"EDID"), ""),
                                          [round(float(v), 4) for v in struct.unpack_from("<7f", data)] if len(data) >= 28 else None)
                        continue
                    d = next((d for s, d in fields if s == b"DNAM" and len(d) >= 8), None)
                    ang, m = struct.unpack_from("<fI", d) if d is not None else (0.0, 0)
                    dnam[key(fid)] = (round(float(ang), 3), key(m)) if m else None
    # MATO DATA (verified on SnowMaterialObject1P, 48 bytes): falloff scale 0.35, falloff bias 0.4, noise UV scale,
    # material UV scale, projection vector (0, 0, -1), normal dampener, single-pass colour, single-pass flag
    out = {}
    for b, v in dnam.items():
        if v:
            edid, fall = mato.get(v[1], ("", None))
            out[b] = {"max_angle": v[0], "material": v[1], "edid": edid}
            if fall:
                out[b]["falloff"] = fall[:2]
                out[b]["projection"] = fall[4:7]
    return out


def alt_id(alt) -> str:
    """Short stable identity of a list of alternate textures (8 hex digits; '' for none)."""
    if not alt:
        return ""
    norm = sorted([e["name"].lower(), int(e["index"]), [t.lower() for t in e["textures"]]] for e in alt)
    return hashlib.sha1(json.dumps(norm).encode()).hexdigest()[:8]


def read_bases(p: fo4land.Plugin, wanted_sigs=tuple(SIG_TYPES)) -> dict:
    """{form id: (type, editor id, model)} of every base record of the wanted signatures (top groups only)."""
    want = {s.encode() for s in wanted_sigs}
    out = {}
    for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
        if item[0] != "GRUP" or item[3] not in want:
            continue
        for typ, off, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
            if typ == "GRUP" or flags & DELETED:
                continue
            edid, model, mod2 = "", "", ""
            for sig, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off)):
                if sig == b"EDID":
                    edid = fo4land.zstring(d)
                elif sig == b"MODL" and not model and typ != b"ARMO":
                    # ARMO's MODL entries are its armature FormIDs (4 bytes), not paths: reading them as text produced
                    # 75 garbage model names on the owner's Skyrim SE. Its world model is MOD2. Paths end in .nif.
                    cand = fo4land.zstring(d)
                    if cand.lower().endswith(".nif"):
                        model = cand
                elif sig == b"MOD2" and not mod2:
                    mod2 = fo4land.zstring(d)
            out[fid] = (SIG_TYPES.get(typ.decode("ascii"), typ.decode("ascii")), edid, model or mod2)
    return out


# base record flag 0x02000000 "Obstacle": actors path round the object while it stands (a portcullis, a web over a
# doorway). Named so for these signatures in Mutagen's Skyrim enums, and for STAT / ACTI / MSTT / FURN in its Starfield
# ones; Starfield.esm sets it on 88 of 1,771 MSTT and 5 of 1,463 ACTI (2026-12-14). Other signatures use the bit otherwise.
OBSTACLE = 0x02000000
OBSTACLE_SIGS = ("ACTI", "CONT", "MSTT", "STAT")


def obstacle_bases(p: fo4land.Plugin) -> set:
    """Form ids of the base records Skyrim marks as obstacles (OBSTACLE)."""
    want, out = {s.encode() for s in OBSTACLE_SIGS}, set()
    for item in fo4land.iter_items(p.buf, p.body, len(p.buf)):
        if item[0] != "GRUP" or item[3] not in want:
            continue
        for typ, _off, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
            if typ != "GRUP" and flags & OBSTACLE and not flags & DELETED:
                out.add(fid)
    return out


def _parse_ref(data: bytes):
    r = {"base": None, "pos": None, "rot": None, "scale": 1.0, "xesp": None, "xtel": None, "xapr": [], "xapd": 0}
    for sig, d in fo4land.iter_subrecords(data):
        if sig == b"NAME" and len(d) >= 4:
            r["base"] = struct.unpack_from("<I", d)[0]
        elif sig == b"DATA" and len(d) >= 24:
            v = struct.unpack_from("<6f", d)
            r["pos"], r["rot"] = list(v[:3]), list(v[3:])
        elif sig == b"XSCL" and len(d) >= 4:
            r["scale"] = struct.unpack_from("<f", d)[0]
        elif sig == b"XESP" and len(d) >= 5:
            parent, flags = struct.unpack_from("<IB", d)
            r["xesp"] = (parent, flags)
        elif sig == b"XAPR" and len(d) >= 8:             # an activate parent: activating it activates this, delay s later
            r["xapr"].append(struct.unpack_from("<If", d))
        elif sig == b"XAPD" and len(d) >= 1:             # flag 1: only through its parents, not by hand
            r["xapd"] = d[0]
        elif sig == b"XTEL" and len(d) >= 28:            # load door: destination door, landing pos / rot, flags
            door, *pr = struct.unpack_from("<I6f", d)
            r["xtel"] = (door, list(pr[:3]), list(pr[3:]), struct.unpack_from("<I", d, 28)[0] if len(d) >= 32 else 0)
    return r


def disabled_by_parent(refs) -> dict:
    """{formkey: enable-parent formkey} of the references Skyrim starts DISABLED through their enable parent (XESP): a
    child is enabled when its parent is (or, with the "opposite" flag 0x1, when its parent is not); the parent's own
    state follows the same rule up the chain, a reference without a parent is enabled unless Initially Disabled. A
    parent missing from `refs` leaves its children as they are. 2026-11-26 (owner's Whiterun): the Battle for
    Whiterun's barricades, rubble and smoke hang on XMarker 0376E0 (Initially Disabled), the destroyed Grey-Mane house
    on 0FC90B, Jorrvaskr's funeral on 0BBCEA, repair scaffolding on 0FC8F1; all were placed as if enabled."""
    by = {r.get("formkey"): r for r in refs if r.get("formkey")}
    memo = {}

    def enabled(fk, depth=0):
        if fk in memo:
            return memo[fk]
        r = by.get(fk)
        if r is None or depth > 64:
            return None                                 # unknown (outside the export) or a loop
        memo[fk] = None                                 # cycle guard while resolving
        ep = r.get("enable_parent")
        p = enabled(ep["reference"], depth + 1) if ep else None
        on = (p != bool(ep.get("flags", 0) & 1)) if p is not None else not r.get("disabled")
        memo[fk] = on
        return on

    out = {}
    for fk, r in by.items():
        ep = r.get("enable_parent")
        if ep and enabled(fk) is False and enabled(ep["reference"]) is not None:
            out[fk] = ep["reference"]
    return out


def export_world(esm: str, world: str = "Tamriel", cells=None, plugin_name: str = "Skyrim.esm",
                 alt_plugins=LOAD_ORDER) -> dict:
    """The schema-v2 export of every placed reference in the worldspace (or only exterior cells inside the inclusive
    rectangle cells = (x0, x1, y0, y1); persistent references are kept when their position lies inside it).
    alt_plugins: the plugins next to esm whose alternate textures apply (alternate_textures; () = none)."""
    alts = alternate_textures(os.path.dirname(os.path.abspath(esm)), alt_plugins) if alt_plugins else {}
    def inside(xy):
        return cells is None or (cells[0] <= xy[0] <= cells[1] and cells[2] <= xy[1] <= cells[3])

    refs, deferred, stats = [], [], {"cells": 0, "deleted": 0, "no_base": 0}
    with fo4land.Plugin(esm) as p:
        bases = read_bases(p)
        _wfid, start, end, _fields = p.find_world(world)

        def walk(s, e, cell, top=True):
            for item in fo4land.iter_items(p.buf, s, e):
                if item[0] == "GRUP":
                    _g, off, gend, label, gtype = item
                    if gtype in (4, 5):
                        walk(off + 24, gend, None, top=False)
                    elif gtype == 6 and cell is not None and struct.unpack("<I", label)[0] == cell["fid"]:
                        walk(off + 24, gend, cell, top=top)
                    elif gtype in (8, 9) and cell is not None:
                        children(off + 24, gend, cell, gtype == 8)
                    continue
                typ, off, _flags, fid = item
                if typ != b"CELL":
                    continue
                xy = None
                for sig, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off)):
                    if sig == b"XCLC" and len(d) >= 8:
                        xy = struct.unpack_from("<ii", d)
                # the world's persistent cell (its CELL outside the exterior blocks): Skyrim.esm gives it XCLC 0,0,
                # so its references must take their cell from their position (2026-11-13: Riverwood's forge, a
                # persistent reference at cell 4,-12, was filed under 0,0 and left out of a --cells / --around export)
                if top:
                    xy = None
                cell = {"fid": fid, "xy": xy}
                if xy is not None:
                    stats["cells"] += 1

        def children(s, e, cell, persistent_group):
            for item in fo4land.iter_items(p.buf, s, e):
                if item[0] == "GRUP":
                    continue
                typ, off, flags, fid = item
                if typ not in PLACED:
                    continue
                if flags & DELETED:
                    stats["deleted"] += 1
                    continue
                r = _parse_ref(fo4land.record_data(p.buf, off))
                if r["pos"] is None:
                    continue
                xy = cell["xy"] if cell["xy"] is not None else (int(math.floor(r["pos"][0] / 4096.0)),
                                                                int(math.floor(r["pos"][1] / 4096.0)))
                if not inside(xy):
                    continue
                btype, bedid, model = bases.get(r["base"], (None, "", ""))
                entry = {"formkey": formkey(fid, plugin_name), "type": btype or "?", "base_editor_id": bedid,
                         "base_formkey": formkey(r["base"], plugin_name) if r["base"] else None, "model": model,
                         "pos": r["pos"], "rot": r["rot"], "scale": r["scale"], "disabled": flags & DISABLED,
                         "record_flags": flags, "persistent": bool(persistent_group or flags & PERSISTENT),
                         "exterior_cell": list(xy),
                         "enable_parent": None if r["xesp"] is None else
                         {"reference": formkey(r["xesp"][0], plugin_name), "flags": r["xesp"][1]}}
                alt = alts.get(entry["base_formkey"]) if entry["base_formkey"] else None
                if alt:
                    entry["alt_textures"] = alt
                if r["xtel"] is not None:
                    entry["teleport_destination"] = {"door": formkey(r["xtel"][0], plugin_name), "pos": r["xtel"][1],
                                                     "rot": r["xtel"][2], "flags": r["xtel"][3]}
                if typ == b"ACHR":
                    entry["reason"] = "placed actor: NPCs are not translated (terrain and objects only)"
                    deferred.append(entry)
                elif btype is None:
                    stats["no_base"] += 1
                    entry["reason"] = f"base {entry['base_formkey']} is not a placeable record read here"
                    deferred.append(entry)
                elif typ != b"REFR":
                    entry["reason"] = f"{typ.decode()} (placed hazard / projectile / beam): not translated"
                    deferred.append(entry)
                else:
                    refs.append(entry)

        walk(start, end, None)
    return {"schema_version": 2, "cell": world, "worldspace": world, "source": plugin_name,
            "cells_filter": list(cells) if cells else None, "refs": refs, "deferred_refs": deferred, "stats": stats}
