"""Dragon-flight spike (read-only): how Skyrim's dragons fly and what of it Starfield's engine still has.

Prints, for both games: the combat styles' flight section (CSFL), the races' movement types (WKMV / RNMV / SWMV /
FLMV / SNMV -> MOVT) and Skyrim's race flags (DATA u32 @32, xEdit's TES5 layout: bit 6 Swims, 7 Flies, 8 Walks),
the flight / perch game settings, perch furniture, Skyrim's dragon behaviour graph (flight states, events, clips),
Starfield's flyer graphs (every tag at any depth) and FlyerA's descriptor folders, and which NPCs use the flyer race
with which combat style. docs/spikes/dragon-flight.md reads the result.

  python -I scripts\\npc\\flight_probe.py --skyrim-data "$sky" --starfield-data "$sf\\Data" --engine > C:\\Modding\\work\\flight_probe.txt
"""
import argparse
import os
import re
import struct
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))

FLIGHT_RX = re.compile(r"fly|flight|flying|hover|perch|land|takeoff|take_off|glide|soar|dive|bomb|dragon|airborne"
                       r"|crash|swoop|strafe", re.I)
# xEdit wbDefinitionsTES5 CSFL (32 bytes): 8 floats; Skyrim's 28-byte ones stop before the last
CSFL_FIELDS = ("hover_chance", "dive_bomb_chance", "ground_attack_chance", "hover_time", "ground_attack_time",
               "perch_attack_chance", "perch_attack_time", "flying_attack_chance")
MOVE_SIGS = (b"WKMV", b"RNMV", b"SWMV", b"FLMV", b"SNMV")
TES5_RACE_FLAGS = {6: "Swims", 7: "Flies", 8: "Walks", 9: "Immobile", 10: "NotPushable"}


def u32(d, o=0):
    return struct.unpack_from("<I", d, o)[0]


def csfl(d: bytes) -> dict:
    n = len(d) // 4
    vals = struct.unpack_from(f"<{n}f", d, 0)
    return {(CSFL_FIELDS[i] if i < len(CSFL_FIELDS) else f"f{i}"): round(v, 3) for i, v in enumerate(vals)}


def load(esm, types):
    from fo4sf import sfplugin
    by = {}
    for r in sfplugin.records(esm, types):
        by.setdefault(r[0], []).append(r)
    return by


def edids(by):
    from fo4sf import sfplugin
    return {r[3]: sfplugin.edid(r[2]) for rs in by.values() for r in rs}


def subs_of(r, sig):
    return [d for s, d in r[2] if s == sig]


def plugin_side(label, esm, lines, is_skyrim):
    from fo4sf import sfplugin
    by = load(esm, [b"RACE", b"CSTY", b"GMST", b"MOVT", b"FURN", b"KYWD", b"NPC_"])
    ed = edids(by)
    lines.append(f"===== {label}: {os.path.basename(esm)}")
    # combat styles: the flight section
    styles = by.get(b"CSTY", [])
    sizes = Counter(len(subs_of(r, b"CSFL")[0]) for r in styles if subs_of(r, b"CSFL"))
    lines.append(f"-- CSTY: {len(styles)}, CSFL sizes {dict(sizes)}")
    vals = Counter()
    for r in styles:
        c = subs_of(r, b"CSFL")
        if not c:
            continue
        v = csfl(c[0])
        vals[tuple(v.values())] += 1
        name = sfplugin.edid(r[2])
        if FLIGHT_RX.search(name) or "flyer" in name.lower():
            lines.append(f"   {name}: {v}")
    common = vals.most_common(3)
    lines.append(f"   most common CSFL values: " + "; ".join(f"{n}x {dict(zip(CSFL_FIELDS, k))}" for k, n in common))
    # races: movement types, Skyrim flags
    movt = {r[3]: r for r in by.get(b"MOVT", [])}
    lines.append("-- RACE movement types (and TES5 flags)")
    for r in sorted(by.get(b"RACE", []), key=lambda r: sfplugin.edid(r[2])):
        mv = {s.decode(): ed.get(u32(d), f"{u32(d):08X}") for s, d in r[2] if s in MOVE_SIGS and len(d) == 4}
        flags = ""
        if is_skyrim:
            d = subs_of(r, b"DATA")
            if d and len(d[0]) >= 36:
                f = u32(d[0], 32)
                flags = " flags " + ",".join(n for b, n in TES5_RACE_FLAGS.items() if f & (1 << b))
        if mv.get("FLMV") or "Flies" in flags or FLIGHT_RX.search(sfplugin.edid(r[2]) or "") or \
                (not is_skyrim and any(k in sfplugin.edid(r[2]) for k in ("Flyer", "Floater", "Manta", "QuadrupedA"))):
            lines.append(f"   {sfplugin.edid(r[2])}: {mv}{flags}")
    for r in by.get(b"MOVT", []):
        name = sfplugin.edid(r[2])
        if FLIGHT_RX.search(name):
            lines.append(f"   MOVT {name}: " + ", ".join(f"{s.decode()} {len(d)}B" for s, d in r[2] if s != b"EDID")
                         + "  SPED " + " ".join(f"{x:.1f}" for d in subs_of(r, b"SPED")
                                                 for x in struct.unpack_from(f"<{len(d)//4}f", d)))
    # game settings
    g = [sfplugin.edid(r[2]) for r in by.get(b"GMST", [])]
    fl = sorted(x for x in g if re.search(r"fly|flight|hover|perch|dragon|landing|takeoff|dive", x, re.I))
    lines.append(f"-- GMST: {len(g)}, flight / perch ones ({len(fl)}): {', '.join(fl)}")
    # perches
    lines.append("-- FURN perches")
    for r in by.get(b"FURN", []):
        name = sfplugin.edid(r[2])
        if "perch" in name.lower():
            kw = [ed.get(k, f"{k:08X}") for k in sfplugin.keywords(r[2])]
            model = next((d.split(b"\0")[0].decode("latin-1") for s, d in r[2] if s == b"MODL"), "")
            lines.append(f"   {name} {r[3]:08X} model {model} keywords {kw}")
    kws = sorted(sfplugin.edid(r[2]) for r in by.get(b"KYWD", []) if re.search(r"perch|fly|flight", sfplugin.edid(r[2]), re.I))
    lines.append(f"-- KYWD perch / flight ({len(kws)}): {', '.join(kws[:60])}")
    # NPCs of flying races, their combat style
    fly_races = {r[3] for r in by.get(b"RACE", []) if re.search(r"Dragon|Flyer", sfplugin.edid(r[2]))}
    cstys = {r[3] for r in styles}
    uses = Counter()
    for r in by.get(b"NPC_", []):
        rn = subs_of(r, b"RNAM")
        if not rn or u32(rn[0]) not in fly_races:
            continue
        cs = [ed[u32(d)] for s, d in r[2] if len(d) == 4 and u32(d) in cstys]
        uses[(ed.get(u32(rn[0])), tuple(cs))] += 1
    lines.append("-- NPC_ of dragon / flyer races: (race, combat styles) x count")
    for (race, cs), n in uses.most_common(20):
        lines.append(f"   {race} {list(cs)} x{n}")
    return by


def skyrim_graph(sky_data, lines):
    from fo4sf import bsa, skyrimbehavior
    sky = bsa.SkyrimArchives(sky_data, loose=False)
    data = sky._read(r"meshes\actors\dragon\behaviors\dragonbehavior.hkx")
    b = skyrimbehavior.read(data)
    s = skyrimbehavior.summary(b)
    lines.append(f"===== Skyrim DragonBehavior.hkx: {s}")
    ev = [e for e in b["events"] if FLIGHT_RX.search(e or "")]
    lines.append(f"-- flight events ({len(ev)} of {len(b['events'])}): {', '.join(ev)}")
    va = [v for v in b["variables"] if FLIGHT_RX.search(v or "")]
    lines.append(f"-- flight variables ({len(va)} of {len(b['variables'])}): {', '.join(va)}")
    lines.append(f"-- all variables: {', '.join(b['variables'])}")
    sms = [n for n in b["nodes"].values() if n["class"] == "hkbStateMachine"]
    for sm in sms:
        names = [st.get("name") for st in sm.get("states_info", []) or []] if sm.get("states_info") else None
        lines.append(f"   state machine {sm.get('name')}: {len(sm['states'])} states"
                     + (f": {', '.join(n for n in names if n)}" if names else ""))
    states = [n.get("name") for n in b["nodes"].values() if n["class"] == "hkbStateMachineStateInfo"]
    fs = [x for x in states if x and FLIGHT_RX.search(x)]
    lines.append(f"-- flight states ({len(fs)} of {len(states)}): {', '.join(fs)}")
    clips = [n.get("animation") or n.get("animationName") for n in b["nodes"].values() if n["class"] == "hkbClipGenerator"]
    lines.append(f"-- clip generators: {len(clips)}")


def starfield_graphs(sf_data, lines):
    import sf_anim_survey as SAS
    from creature_probe import deep_tags_refs
    arcs = SAS.archives(sf_data)
    index = {}
    for _label, ar in arcs:
        for i, n in enumerate(ar.names):
            index.setdefault(SAS.norm(n), (ar, i))

    def read(k):
        k = SAS.norm(k)
        hit = index.get(k) or index.get("meshes/" + k)
        return hit[0].read(hit[1]) if hit else None
    lines.append("===== Starfield flyer graphs (every tag at any depth)")
    seen, todo = set(), ["animtextdata/tables/graphs/creature_flying.agx"]
    while todo:
        g = todo.pop(0)
        if g in seen:
            continue
        seen.add(g)
        d = read(g)
        if d is None:
            lines.append(f"   {g}: not found")
            continue
        tags, refs = deep_tags_refs(d)
        lines.append(f"   {g}: tags ({len(tags)}): {', '.join(dict.fromkeys(tags))}; refs {refs}")
        for r in refs:
            if "flying" in r.lower() or "fly" in r.lower():
                todo.append("animtextdata/tables/graphs/" + os.path.basename(r.replace("\\", "/")).lower())
    keys = [k for k in index if k.startswith("meshes/actors/flyera/animations/") and k.endswith(".afx")]
    folders = Counter(os.path.dirname(k)[len("meshes/actors/flyera/animations"):] or "/" for k in keys)
    lines.append(f"-- FlyerA descriptors: {len(keys)} in {len(folders)} folders: "
                 + ", ".join(f"{f} {n}" for f, n in sorted(folders.items())))
    names = Counter(os.path.basename(k)[:-4] for k in keys)
    lines.append(f"   flight-ish descriptor names: {', '.join(sorted(n for n in names if FLIGHT_RX.search(n)))}")
    lines.append(f"   all names: {', '.join(sorted(names))}")
    perch = sorted(k for k in index if "perch" in k and k.endswith((".afx", ".agx", ".nif")))
    lines.append(f"-- files naming perch ({len(perch)}): {', '.join(perch[:40])}")


# ---- the engine side, from the executables' strings (no disassembly) -----------------------------------------------

RTTI_RX = re.compile(rb"\.\?A[VU]([A-Za-z0-9_@]{3,120})@@")
RTTI_KEY = re.compile(rb"Flight|Flying|Fly[A-Z@]|Hover|Perch|Dragon|Landing|TakeOff|Takeoff|DiveBomb|Glide", re.I)


def rtti_classes(exe: str):
    """Class names (MSVC RTTI type descriptors) about flight, ships / space left out."""
    with open(exe, "rb") as fh:
        data = fh.read()
    out = []
    for m in RTTI_RX.finditer(data):
        n = m.group(1)
        if RTTI_KEY.search(n) and b"Ship" not in n and b"Space" not in n:
            out.append(n.decode("latin-1"))
    return list(dict.fromkeys(out))


def exe_strings(exe: str):
    with open(exe, "rb") as fh:
        return {s.lower() for s in re.findall(rb"[\x20-\x7e]{3,80}", fh.read())}


def engine_side(sky_root: str, sf_root: str, sky_data: str, sf_data: str, lines):
    sky_exe, sf_exe = os.path.join(sky_root, "SkyrimSE.exe"), os.path.join(sf_root, "Starfield.exe")
    a, b = rtti_classes(sky_exe), rtti_classes(sf_exe)
    lines.append(f"===== engine: flight classes (RTTI) Skyrim {len(a)}, Starfield {len(b)}")
    lines.append(f"   in both ({len(set(a) & set(b))}): {', '.join(x for x in a if x in b)}")
    lines.append(f"   Skyrim only: {', '.join(x for x in a if x not in b)}")
    lines.append(f"   Starfield only: {', '.join(x for x in b if x not in a)}")
    from fo4sf import bsa, skyrimbehavior
    sky = bsa.SkyrimArchives(sky_data, loose=False)
    g = skyrimbehavior.read(sky._read(r"meshes\actors\dragon\behaviors\dragonbehavior.hkx"))
    S, F = exe_strings(sky_exe), exe_strings(sf_exe)
    for kind in ("events", "variables"):
        names = [x for x in g[kind] if x]
        known = [x for x in names if x.lower().encode() in S]
        lines.append(f"   dragon graph {kind}: {len(names)}; named in SkyrimSE.exe {len(known)}; of those not in "
                     f"Starfield.exe: {[x for x in known if x.lower().encode() not in F]}")
    import xml.etree.ElementTree as ET
    import sf_anim_survey as SAS
    lines.append("===== Starfield graphs: iState tables (movement type MNAM -> graph state) and flight events")
    events = ("TakeOff", "Land", "LandEnd", "FlightCrashLandStart", "Hover", "Perch", "Glide", "DiveBomb")
    users = {e: set() for e in events}
    for _label, ar in SAS.archives(sf_data):
        for i, name in enumerate(ar.names):
            k = SAS.norm(name)
            if not k.endswith(".agx"):
                continue
            text = ar.read(i).decode("utf-8-sig", "replace")
            for e in events:
                if re.search(r">\s*" + e + r"\s*<", text):
                    users[e].add(k)
            if "NT_ASSIGN_ISTATE" not in text:
                continue
            for n in ET.fromstring(text).iter("node"):
                if n.findtext("node_type") != "NT_ASSIGN_ISTATE":
                    continue
                for ps in n.findall("property_sheet"):
                    if any("iState" in (c.findtext("header") or "") for c in ps.findall("column")):
                        rows = [[x.findtext("value") for x in r.findall("prop")][1:] for r in ps.findall("row")]
                        lines.append(f"   {k}: {rows}")
    for e in events:
        lines.append(f"   graphs naming event {e}: {sorted(users[e])[:6]}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--engine", action="store_true",
                    help="also the executables' flight classes and the graph / engine name contract (slower)")
    a = ap.parse_args(argv)
    lines = []
    plugin_side("Skyrim", os.path.join(a.skyrim_data, "Skyrim.esm"), lines, True)
    try:
        skyrim_graph(a.skyrim_data, lines)
    except Exception as e:                                   # noqa: BLE001  (report, keep the rest)
        lines.append(f"Skyrim graph unreadable: {type(e).__name__}: {e}")
    plugin_side("Starfield", os.path.join(a.starfield_data, "Starfield.esm"), lines, False)
    starfield_graphs(a.starfield_data, lines)
    if a.engine:
        engine_side(os.path.dirname(os.path.normpath(a.skyrim_data)), os.path.dirname(os.path.normpath(a.starfield_data)),
                    a.skyrim_data, a.starfield_data, lines)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
