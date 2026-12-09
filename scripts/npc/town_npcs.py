"""Who lives in a converted town, and what each still needs before it can be placed with its schedule (read-only).

    python -I scripts\\npc\\town_npcs.py --skyrim-data "$sky" --work C:\\Modding\\work\\s2s\\whiterun_interiors ^
        --exterior C:\\Modding\\staging\\sky_whiterunworld --clothes "$mods\\S2S Clothes" --faces "$face\\faces.json" ^
        --out C:\\Modding\\work\\s2s\\whiterun_interiors\\town_npcs

2026-11-30 (owner: "get whiterun NPCs in game now that we have interiors set up, with their schedules ... if they
wear an outfit we've already converted then put them in it without rerunning any outfit conversion, if the NPC wears
one we haven't converted then ONLY convert the needed ones ... reusing it" when several wear the same). Every NPC Skyrim
places (ACHR) in the batch's interiors (<work>\\cells.txt) or in the converted exterior's cells (<exterior>\\formids.json,
as make_schedule --exterior reads it), with:
  - what it is: unique or not, a leveled-list base (guards, bandits: no face of their own), its traits from a template,
    its race (children: a child race), initially disabled / with an enable parent (quest people);
  - its default outfit as item_convert.py resolves it (skyrim_outfits: the same armor list) and, per item, whether
    S2SClothes already holds it (S2SClothes_ids.json: S2S_<ARMO EditorID>), and the outfit itself (S2S_<OTFT>);
  - whether face_fit has made its face-test NPC (faces.json).
Writes town_npcs.json and town_npcs.md, and the command lines that do only what is missing: item_convert for the
outfits not converted yet (items converted before are reused there: "fitted before, reused"), face_fit with the NPCs
it has plus the new ones (existing first: face_fit numbers its records in order, so the old ids stay), and the
-Actors list for the town build.

2026-12-07 (owner: "theyre contained to whiterun, i know theres other ones by that exterior gate, riverwood, etc."):
with --outside-guards WORLD --hold LOCATION, also the guards Skyrim places in WORLD (Tamriel) at the start of a game
in LOCATION (WhiterunHoldLocation: Riverwood's, the farms', the watchtowers', Rorikstead's; not the civil war's camps),
status "guard" with "world": WORLD. guard_convert builds them with the town's guards; plan "outside_actors" lists them
and the town's guards for the build of WORLD (whose make_schedule places those whose post is there).

2026-12-08 (owner: "Should we do the lesser cities (winterhold, dawnstar, dragonsbridge etc)", "Yes start with
dawnstar"): a town on Skyrim's open map (Tamriel) has no worldspace of its own, so --from-world and the staged
city's cells do not fit. --find REGEX picks its interiors by EditorID (as riverwood_doors.ps1 -Find builds them) and
--location LCTN --location-world WORLD its people outdoors: a reference in WORLD whose own location (XLCN), else its
cell's, else that of the exterior cell under its position, is LCTN or inside it (Dawnstar, verified: 12 exterior
cells in DawnstarLocation; Leif Wayfinder, Guthrum, Ravam Verethi and the guards outdoors, all with their own XLCN).
2026-12-08 (owner: "just merge it and then go ahead and do the others"): --taken LIST (another town's town_npcs.json,
repeatable) marks the NPCs that town already places as status "elsewhere" (not placed here): Rorikstead's guards are
Whiterun's list's outside guards, placed by Riverwood's build.
"""
import argparse
import json
import os
import struct
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))

from fo4sf import packages, skyrimnpc  # noqa: E402
import ref_links  # noqa: E402

UNIQUE = 0x20                         # ACBS flags (xEdit TES5: Unique)
INITIALLY_DISABLED = 0x800            # placed reference record flag
IDS = "S2SClothes_ids.json"
# 2026-12-06 (owner: "get guards working", docs/npc/guards.md): every Skyrim guard is in IsGuardFaction (on the guard
# record or through its template's factions); Starfield's own marker is GuardFaction, set by guard_convert.py
GUARD_FACTION = "IsGuardFaction"
XESP_OPPOSITE = 0x1                   # enable parent flag: "set enable state to opposite of parent"
MAX_CHAIN = 8                         # template / leveled-list depth: Skyrim's chains are 2-4 deep; loops end here


def shown_at_start(disabled: bool, parent_disabled=None, opposite: bool = False) -> bool:
    """Whether a placed reference is there in a new game: not initially disabled, and its enable parent (if any) in the
    state that shows it (parent enabled, or parent disabled with "opposite of parent"). Whiterun's guards (verified,
    Skyrim.esm): the Imperial set's parents CWGarrisonEnableMarkerImperialWhiterun(Exterior) start enabled (record flags
    0x400), the Sons set's CWGarrisonEnableMarkerSonsWhiterun(Exterior) start disabled (0xC00); none uses opposite.
    One level only (a parent's own parent is not followed)."""
    if disabled:
        return False
    if parent_disabled is None:
        return True
    return bool(parent_disabled) == bool(opposite)


def enable_state(sky, subs, flags):
    """(shown at start, has an enable parent) of a placed reference."""
    xesp = next((d for s, d in subs if s == b"XESP" and len(d) >= 4), None)
    if xesp is None:
        return shown_at_start(bool(flags & INITIALLY_DISABLED)), False
    parent, = struct.unpack_from("<I", xesp, 0)
    opp = len(xesp) >= 5 and bool(xesp[4] & XESP_OPPOSITE)
    prec = sky.records.get(parent)
    # the parent's state at the start, its own parents followed (ref_links.shown_at_start, 2026-12-07)
    pdis = (not ref_links.shown_at_start(sky, parent)) if prec else False
    return shown_at_start(bool(flags & INITIALLY_DISABLED), pdis, opp), True


def in_location(sky, loc, want, parents):
    """Whether location `loc` is `want` or inside it (LCTN parents {FormID: parent})."""
    seen = set()
    while loc and loc not in seen:
        if loc == want:
            return True
        seen.add(loc)
        loc = parents.get(loc)
    return False


def location_parents(sky):
    """{LCTN FormID: parent LCTN FormID} (PNAM)."""
    out = {}
    for f in sky.by_type.get(b"LCTN", []):
        pn = next((struct.unpack_from("<I", d)[0] for sg, d in sky.subs(f) if sg == b"PNAM" and len(d) >= 4), None)
        if pn:
            out[f] = pn
    return out


def _u32(sky, fid, sig):
    return next((struct.unpack_from("<I", d)[0] for sg, d in sky.subs(fid) if sg == sig and len(d) >= 4), None)


CELL_SIZE = 4096.0                    # Skyrim exterior cell, game units


def location_refs(sky, world, loc):
    """{ACHR FormID} placed in `world` (WRLD FormID) inside location `loc` (LCTN FormID): the reference's own
    location (XLCN), else its cell's, else the location of the exterior cell of `world` under its position (DATA)."""
    parents = location_parents(sky)
    grid = {}
    for c in sky.by_type.get(b"CELL", []):
        if sky.world_of_cell.get(c) != world:
            continue
        d = next((d for sg, d in sky.subs(c) if sg == b"XCLC" and len(d) >= 8), None)
        if d is not None:
            grid[struct.unpack_from("<ii", d)] = _u32(sky, c, b"XLCN")
    out = set()
    for r in sky.by_type.get(b"ACHR", []):
        if sky.world_of(r) != world:
            continue
        where = _u32(sky, r, b"XLCN") or _u32(sky, sky.cell_of.get(r, 0), b"XLCN")
        if not where:
            d = next((d for sg, d in sky.subs(r) if sg == b"DATA" and len(d) >= 12), None)
            if d is not None:
                x, y = struct.unpack_from("<ff", d)
                where = grid.get((int(x // CELL_SIZE), int(y // CELL_SIZE)))
        if where and in_location(sky, where, loc, parents):
            out.add(r)
    return out


def outside_guard_refs(sky, world, hold, skip_prefix=("MilitaryCamp",)):
    """{ACHR FormID} of the guards Skyrim places in `world` (WRLD FormID) inside location `hold` (LCTN FormID): the
    reference's own location (XLCN), else its cell's; non-unique NPCs in IsGuardFaction; a location whose EditorID
    starts with skip_prefix (the civil war's camps) left out. Whether a new game shows them is the row's
    shown_at_start."""
    parents = location_parents(sky)
    xlcn = lambda f: next((struct.unpack_from("<I", d)[0] for sg, d in sky.subs(f)   # noqa: E731
                           if sg == b"XLCN" and len(d) >= 4), None)
    out, guard = set(), {}
    for r in sky.by_type.get(b"ACHR", []):
        if sky.world_of(r) != world:
            continue
        base = next((struct.unpack_from("<I", d)[0] for sg, d in sky.subs(r) if sg == b"NAME" and len(d) == 4), None)
        if base is None or sky.kind(base) != "NPC_":
            continue
        if base not in guard:
            n = skyrimnpc.parse_npc(sky.subs(base), base)
            guard[base] = not n.get("flags", 0) & UNIQUE and any(
                sky.edid(f) == GUARD_FACTION for f, _r in own_factions(sky, base))
        if not guard[base]:
            continue
        loc = xlcn(r) or xlcn(sky.cell_of.get(r, 0))
        if not loc or not in_location(sky, loc, hold, parents):
            continue
        if (sky.edid(loc) or "").startswith(tuple(skip_prefix)):
            continue
        out.add(r)
    return out


def template_chain(sky, fid, flag):
    """[parsed NPC] from fid down its templates while each uses `flag` from its template (an NPC_ template only)."""
    out = []
    seen = set()
    while fid is not None and fid not in seen and len(out) < MAX_CHAIN and sky.kind(fid) == "NPC_":
        seen.add(fid)
        n = skyrimnpc.parse_npc(sky.subs(fid), fid)
        out.append(n)
        fid = n["template"] if n["template"] and n["template_flags"] & flag else None
    return out


def own_factions(sky, fid):
    """[(faction FormID, rank)] an NPC really has: its template's when it uses the template's factions."""
    chain = template_chain(sky, fid, skyrimnpc.TEMPLATE_FACTIONS)
    return chain[-1]["factions"] if chain else []


def leveled_npcs(sky, fid, depth=0):
    """EditorIDs of the NPCs a leveled character list (LVLN) can give, nested lists followed, in list order."""
    out = []
    if depth > MAX_CHAIN:
        return out
    for s, d in sky.subs(fid):
        if s != b"LVLO" or len(d) < 8:
            continue
        ref, = struct.unpack_from("<I", d, 4)                # level u16, pad u16, reference u32, count u16, pad
        k = sky.kind(ref)
        if k == "NPC_":
            e = sky.edid(ref)
            if e and e not in out:
                out.append(e)
        elif k == "LVLN":
            out += [e for e in leveled_npcs(sky, ref, depth + 1) if e not in out]
    return out


def face_npcs(sky, fid):
    """EditorIDs of the NPCs whose face a templated NPC shows: down its traits templates to an NPC with its own face
    (one), or to a leveled list (each it can give; Whiterun's Imperial guards: LCharGuardImperial, 9 faces)."""
    seen = set()
    while fid is not None and fid not in seen and len(seen) < MAX_CHAIN:
        seen.add(fid)
        k = sky.kind(fid)
        if k == "LVLN":
            return leveled_npcs(sky, fid)
        if k != "NPC_":
            return []
        n = skyrimnpc.parse_npc(sky.subs(fid), fid)
        if not (n["template"] and n["template_flags"] & skyrimnpc.TEMPLATE_TRAITS):
            return [n["edid"]] if n["edid"] else []
        fid = n["template"]
    return []


def batch_cell_names(work):
    """EditorIDs of the batch's interior cells (<work>\\cells.txt: one cell.json path per line)."""
    out = set()
    path = os.path.join(work, "cells.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and os.path.exists(line):
                    with open(line, encoding="utf-8") as c:
                        out.add(json.load(c)["cell"])
    return out


def world_cell_names(esm, world, depth=1):
    """EditorIDs of the interiors whose load doors open on `world` and `depth` doors further: the cells
    riverwood_doors.ps1 -FromWorld converts (skyriminterior.Source.from_world), for a town not built yet."""
    from fo4sf import fo4land, skyriminterior
    with fo4land.Plugin(esm) as p:
        return set(skyriminterior.Source(p).from_world(world, depth))


def find_cell_names(esm, find):
    """EditorIDs of the interiors whose EditorID matches the regex `find`: the cells riverwood_doors.ps1 -Find
    converts (skyriminterior.pick_cells)."""
    from fo4sf import fo4land, skyriminterior
    with fo4land.Plugin(esm) as p:
        return set(skyriminterior.pick_cells(skyriminterior.Source(p), find=find))


def town_cell_names(work, esm, from_world="", depth=1, find=""):
    """The batch's cells (<work>\\cells.txt) or, with none there yet, the cells the build will convert: a --from-world's
    (2026-12-08: another city's people listed before its interiors are built) or a --find's (a town on the open map)."""
    cells = batch_cell_names(work)
    if not cells and from_world:
        cells = world_cell_names(esm, from_world, depth)
    if not cells and find:
        cells = find_cell_names(esm, find)
    return cells


def converted_ids(clothes_dir):
    """{EditorID lower} of every record S2SClothes holds (its ids file), or None without one."""
    path = os.path.join(clothes_dir or "", IDS)
    if not clothes_dir or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return {k.lower() for k in (json.load(fh).get("ids") or {})}


def fitted_faces(faces):
    """[EditorID] of the NPCs faces.json has a face-test NPC for, in its order."""
    return [r["edid"] for r in (faces or {}).get("npcs", []) if isinstance(r.get("test_npc"), dict) and r.get("edid")]


def is_child_race(race_edid):
    return "child" in (race_edid or "").lower()


def classify(row):
    """'place' (a unique NPC of its own), 'child' (placed after the children's outfits / faces), or why it waits:
    'leveled' (a leveled-list base: guards, no face of their own), 'quest' (initially disabled or enable-parented:
    appears with a quest), 'not unique' (a generic NPC: several references share one record). A guard (in
    IsGuardFaction) that a new game shows is 'guard' (guard_convert.py builds it; enable-parented or not); one the
    game hides (Whiterun's Sons set until the civil war) stays 'quest'."""
    if row["leveled"]:
        return "leveled"
    # unique NPCs in IsGuardFaction (verified, Whiterun: the Companions - Aela, Kodlak, Vilkas, Farkas, Skjor -, Commander
    # Caius) keep their own face and are placed as themselves
    if row.get("guard") and row.get("shown_at_start") and not row.get("unique"):
        return "guard"
    if row["disabled"] or row["enable_parent"]:
        return "quest"
    if not row["unique"]:
        return "not unique"
    return "child" if row["child"] else "place"


PLACED = ("place", "child", "guard")


def taken_npcs(paths):
    """{EditorID lower} of the NPCs other towns' lists (town_npcs.json) place: status place / child / guard."""
    out = set()
    for p in paths:
        if p and os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                out |= {r["edid"].lower() for r in json.load(fh).get("npcs", []) if r.get("status") in PLACED}
    return out


def outfit_status(outfit, have):
    """(items [{edid, converted}], outfit converted?) against S2SClothes' ids (None: unknown)."""
    if not outfit:
        return [], None
    items = [{"edid": e, "converted": None if have is None else f"s2s_{e}".lower() in have} for e in outfit["items"]]
    return items, None if have is None else f"s2s_{outfit['edid']}".lower() in have


def plan(rows, faces_order):
    """The command arguments that do only what is missing: {"item_convert_npcs", "item_convert_child_npcs" {race:
    [npc]}, "new_items" [ARMO], "reused_items" [ARMO], "face_fit_npcs", "actors"}."""
    placed = [r for r in rows if r["status"] in ("place", "child")]
    guards = [r for r in rows if r["status"] == "guard"]
    need_outfit = [r for r in placed + guards if r["outfit"] and r["outfit_converted"] is False]
    adults = [r["edid"] for r in need_outfit if not r["child"]]
    kids = {}
    for r in need_outfit:
        if r["child"]:
            kids.setdefault(r["race"], []).append(r["edid"])
    new_items, reused = [], []
    for r in need_outfit:
        for it in r["items"]:
            (reused if it["converted"] else new_items).append(it["edid"])
    known = {e.lower() for e in faces_order}
    face = list(faces_order) + [r["edid"] for r in placed if r["edid"].lower() not in known]
    # guards have no face of their own: the faces their leveled list gives are fitted (once each), after the rest
    guard_faces = []
    for r in guards:
        guard_faces += [e for e in r.get("guard_faces") or [] if e not in guard_faces]
    have = {e.lower() for e in face}
    face += [e for e in guard_faces if e.lower() not in have]
    # 2026-12-07: guards only placed in another world (town_npcs --outside-guards) go to that world's build, with the
    # town's guards (its make_schedule places those whose post is there: Whiterun's gate guards, outside the gate)
    return {"item_convert_npcs": adults, "item_convert_child_npcs": kids,
            "new_items": sorted(set(new_items)), "reused_items": sorted(set(reused) - set(new_items)),
            "face_fit_npcs": face, "actors": [r["edid"] for r in placed + guards if not r.get("world")],
            "guards": [r["edid"] for r in guards], "guard_faces": guard_faces,
            "outside_actors": [r["edid"] for r in guards if not r.get("unpicked_outside_references")]}


def report_md(rows, p, notes):
    st = Counter(r["status"] for r in rows)
    lines = ["# NPCs in the town and what each still needs", "",
             "Status: " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())), ""]
    for n in notes:
        lines.append(f"- note: {n}")
    lines += ["", "| NPC | status | where | race | outfit | outfit converted | new items | face fitted |",
              "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["status"], r["edid"].lower())):
        new = [i["edid"] for i in r["items"] if i["converted"] is False]
        lines.append(f"| {r['edid']} | {r['status']} | {r['cell']} | {r['race']} | {(r['outfit'] or {}).get('edid', '')} "
                     f"| {r['outfit_converted']} | {', '.join(new)} | {r['face_fitted']} |")
    lines += ["", f"New items to fit: {len(p['new_items'])} ({', '.join(p['new_items'])})",
              f"Items already converted, reused: {len(p['reused_items'])}",
              f"Adults whose outfit item_convert makes: {', '.join(p['item_convert_npcs']) or 'none'}",
              f"Children per race: {json.dumps(p['item_convert_child_npcs'])}",
              f"face_fit --npc ({len(p['face_fit_npcs'])}): {', '.join(p['face_fit_npcs'])}",
              f"Guards, guard_convert.py ({len(p.get('guards', []))}): {', '.join(p.get('guards', [])) or 'none'}; "
              f"their faces: {', '.join(p.get('guard_faces', [])) or 'none'}",
              f"-Actors ({len(p['actors'])}): {','.join(p['actors'])}"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True, help="Skyrim's Data folder (Skyrim.esm)")
    ap.add_argument("--work", required=True, help="the interior batch work folder (cells.txt)")
    ap.add_argument("--from-world", default="", metavar="WORLD",
                    help="with no cells.txt in --work yet: the interiors whose load doors open on WORLD (and --depth "
                         "doors further), as riverwood_doors.ps1 -FromWorld will build them")
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--find", default="", metavar="REGEX",
                    help="with no cells.txt in --work yet: the interiors whose EditorID matches (riverwood_doors.ps1 "
                         "-Find), for a town on the open map")
    ap.add_argument("--location", default="", metavar="LCTN",
                    help="the NPCs placed outdoors in --location-world inside this location (a town on the open map: "
                         "DawnstarLocation), instead of --exterior's cells")
    ap.add_argument("--location-world", default="Tamriel", metavar="WORLD")
    ap.add_argument("--taken", action="append", default=[], metavar="LIST",
                    help="another town's town_npcs.json (repeatable): the NPCs it places are 'elsewhere' here")
    ap.add_argument("--exterior", default="", help="the town's staged exterior (formids.json): NPCs placed outdoors too")
    ap.add_argument("--clothes", default="", help="the S2S Clothes mod folder (S2SClothes_ids.json)")
    ap.add_argument("--faces", default="", help="face_fit.py's faces.json")
    ap.add_argument("--skyrim-mods-dir", default="", help="as item_convert.py: Skyrim mods whose outfits / NPC "
                                                          "overrides win (the children mods)")
    ap.add_argument("--skyrim-mod", action="append", default=[], help="as item_convert.py (repeatable)")
    ap.add_argument("--outside-guards", default="", metavar="WORLD",
                    help="also the guards Skyrim places in this worldspace (Tamriel) inside --hold")
    ap.add_argument("--hold", default="WhiterunHoldLocation", help="with --outside-guards: the location they are in")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    import make_schedule as MS
    import item_convert as IC
    esm = os.path.join(a.skyrim_data, "Skyrim.esm")
    notes = []
    cells = town_cell_names(a.work, esm, a.from_world, a.depth, a.find)
    if not cells:
        ap.error(f"no cells in {a.work}\\cells.txt" + (f" and no interiors with doors into {a.from_world}"
                                                      if a.from_world else "")
                 + (f" and no interiors matching {a.find!r}" if a.find else ""))
    have = converted_ids(a.clothes)
    if have is None:
        notes.append("no S2SClothes_ids.json: which outfits are converted is unknown")
    faces = None
    if a.faces and os.path.exists(a.faces):
        with open(a.faces, encoding="utf-8") as fh:
            faces = json.load(fh)
    faces_order = fitted_faces(faces)
    sky = packages.Index(esm)
    try:
        ext = set()
        if a.exterior:
            fp = os.path.join(a.exterior, "formids.json")
            if os.path.exists(fp):
                ext = MS.exterior_cells(sky, fp)
            else:
                notes.append(f"no {fp}: outdoor NPCs left out")
        cell_ids = {f for f in (sky.find_edid(b"CELL", c) for c in cells) if f is not None}
        here = set()
        if a.location:
            lworld = sky.find_edid(b"WRLD", a.location_world)
            lfid = sky.find_edid(b"LCTN", a.location)
            if lworld is None or lfid is None:
                ap.error(f"no worldspace {a.location_world} or location {a.location} in Skyrim.esm")
            here = location_refs(sky, lworld, lfid)
        outside, oworld = set(), None
        if a.outside_guards:
            oworld = sky.find_edid(b"WRLD", a.outside_guards)
            hold = sky.find_edid(b"LCTN", a.hold)
            if oworld is None or hold is None:
                ap.error(f"no worldspace {a.outside_guards} or location {a.hold} in Skyrim.esm")
            outside = outside_guard_refs(sky, oworld, hold)
        found = {}
        # the town's own first, then the outside ones a new game shows (a base's row is its first reference's)
        for r in sorted(sky.by_type.get(b"ACHR", []),
                        key=lambda r: (r in outside, r in outside and not ref_links.shown_at_start(sky, r))):
            c = sky.cell_of.get(r)
            if c not in cell_ids and c not in ext and r not in outside and r not in here:
                continue
            subs = sky.subs(r)
            base = next((struct.unpack_from("<I", d)[0] for s, d in subs if s == b"NAME" and len(d) == 4), None)
            if base is None:
                continue
            flags = sky.records[r][2]
            where = sky.edid(c) if c in cell_ids else f"exterior {sky.edid(c) or f'{c:08X}'}"
            if r in outside:
                where = f"{a.outside_guards} {sky.edid(c) or f'{c:08X}'}"
            row = found.get(base)
            if row is not None:                    # placed more than once: keep the first, count the rest
                row["references"] += 1
                if r in outside:
                    row["outside_references"] = row.get("outside_references", 0) + 1
                continue
            shown, parented = enable_state(sky, subs, flags)
            row = {"base": f"{base:08X}", "references": 1, "cell": where, "ref": f"{r:06X}",
                   **({"world": a.outside_guards, "outside_references": 1} if r in outside else {}),
                   "disabled": bool(flags & INITIALLY_DISABLED), "enable_parent": parented,
                   "shown_at_start": shown, "leveled": sky.kind(base) != "NPC_"}
            if row["leveled"]:
                row.update(edid=sky.edid(base) or row["base"], female=None, unique=False, race=None, child=False,
                           templated=False, outfit_fid=None)
            else:
                n = skyrimnpc.parse_npc(sky.subs(base), base)
                row.update(edid=n["edid"], female=n["female"], unique=bool(n.get("flags", 0) & UNIQUE),
                           race=sky.edid(n["race"]) if n["race"] else None,
                           templated=bool(n["template"] and n["template_flags"] & skyrimnpc.TEMPLATE_TRAITS),
                           outfit_fid=n["outfit"])
                row["child"] = is_child_race(row["race"])
                row["guard"] = any(sky.edid(f) == GUARD_FACTION for f, _r in own_factions(sky, base))
                if row["guard"]:
                    row["guard_faces"] = face_npcs(sky, base)
            found[base] = row
        if outside:
            # bases with a reference in that world that was not picked (Legate Quentin Cipius's war camp): its build
            # would place that one too, so they stay with the town's build only (plan "outside_actors")
            for r in sky.by_type.get(b"ACHR", []):
                if r in outside or sky.world_of(r) != oworld:
                    continue
                base = next((struct.unpack_from("<I", d)[0] for sg, d in sky.subs(r) if sg == b"NAME" and len(d) == 4),
                            None)
                if base in found:
                    found[base]["unpicked_outside_references"] = found[base].get("unpicked_outside_references", 0) + 1
    finally:
        sky.close()
    rows = list(found.values())
    # outfits exactly as item_convert resolves them (its armor list per outfit)
    named = [r["edid"] for r in rows if not r["leveled"] and r["outfit_fid"]]
    source = esm
    if a.skyrim_mod:                           # the load order item_convert.py reads with the same options
        from fo4sf import skyrimload
        source = skyrimload.LoadOrder(a.skyrim_data, skyrimload.mod_folders(a.skyrim_mods_dir, a.skyrim_mod))
        notes.append("Skyrim load order: " + ", ".join(source.loaded()))
    outfits, onotes, _carried = IC.skyrim_outfits(source, (), named) if named else ([], [], {})
    notes += [n for n in onotes if "no default outfit" not in n]
    arm = {}
    if outfits:
        from fo4sf import skyrimarmor
        inv = skyrimarmor.read_armor_load_order(source) if source is not esm else skyrimarmor.read_armor(esm)
        arm = {fid: x.get("edid") for fid, x in inv["armo"].items()}
    by_npc = {}
    for o in outfits:
        info = {"edid": o["edid"], "items": [arm.get(f) or f"{f:08X}" for f in o["armor"]], "skipped": o["skipped"]}
        for npc in o["npcs"]:
            by_npc[npc.lower()] = info
    fitted = {e.lower() for e in faces_order}
    # the list being rewritten is not "another town" (its own earlier run)
    own = os.path.normcase(os.path.abspath(os.path.join(a.out, "town_npcs.json")))
    taken = taken_npcs([t for t in a.taken if os.path.normcase(os.path.abspath(t)) != own])
    for r in rows:
        r["outfit"] = by_npc.get(r["edid"].lower())
        r["items"], r["outfit_converted"] = outfit_status(r["outfit"], have)
        r["face_fitted"] = r["edid"].lower() in fitted
        r["status"] = classify(r)
        if r["status"] in PLACED and r["edid"].lower() in taken:
            r["status"] = "elsewhere"
        r.pop("outfit_fid", None)
    p = plan(rows, faces_order)
    if taken:
        notes.append("placed by another town (--taken): " + (", ".join(r["edid"] for r in rows if r["status"] == "elsewhere")
                                                            or "none"))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "town_npcs.json"), "w", encoding="utf-8") as fh:
        json.dump({"npcs": rows, "plan": p, "notes": notes}, fh, indent=1)
    md = report_md(rows, p, notes)
    with open(os.path.join(a.out, "town_npcs.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(md)
    print(f"-> {os.path.join(a.out, 'town_npcs.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
