"""A converted creature as a race of its own (docs/npc/creatures.md, "own race"): S2SCreatures.esm with copies of a
vanilla creature's RACE, skin (ARMO), skin addon (ARMA) and NPC, every file path the copies name moved from the
vanilla creature's folder to ours (same relative path), so the converted skeleton, rig, clips and body sit beside the
vanilla ones instead of replacing them.

What is redirected (verified on CritterRace 000176B6 in the owner's probe, 2026-11-17): the race's ANAM skeleton,
NAM5 rig, DNAM default animation folder and its subgraph entries' SAPT folders; the addon's model paths (MOD2-MOD5).
Graph paths (NAM6, SGNM) stay the vanilla creature's: the same behaviour drives our clips. The race keeps its own
subgraph entries and no SRAC (subgraph template race), so the game needs this race's own animation data: animtables.py
writes it (before 2026-12-14 the Creation Kit's GenerateAnimInfo run over S2SCreatures.esm). A copied race without that data stood in the
reference pose (race_heads, 2026-11-09).
Records reference each other through 4-byte fields (RACE RNAM armor race and WNAM skin, ARMO RNAM and its addon,
ARMA RNAM, NPC RNAM / WNAM): every 4-byte field holding one of the vanilla FormIDs is pointed at our copy.
Starfield.esm is localized and this plugin is not: FULL becomes text, DESC is dropped (sfplugin).
"""
import struct
from typing import Sequence, Dict, List, Tuple

from . import sfplugin

RACE_PATHS = (b"ANAM", b"NAM5", b"DNAM", b"SAPT")
MODEL_PATHS = (b"MOD2", b"MOD3", b"MOD4", b"MOD5")


def redirect(path: str, old_prefix: str, new_prefix: str) -> str:
    """path with old_prefix (case-insensitive, either slash) replaced by new_prefix; unchanged when it does not start
    with it. The rest keeps its own case."""
    p = path.replace("/", "\\")
    old = old_prefix.replace("/", "\\").rstrip("\\") + "\\"
    if not p.lower().startswith(old.lower()):
        return path
    return new_prefix.replace("/", "\\").rstrip("\\") + "\\" + p[len(old):]


def _text(d: bytes) -> str:
    return d.split(b"\0", 1)[0].decode("utf-8", "replace")


def retarget_record(subs, fid_map: Dict[int, int], path_sigs, old_prefix: str, new_prefix: str, edid: str,
                    name=None, drop=(b"DESC", b"SRAC")) -> Tuple[List[Tuple[bytes, bytes]], List[str]]:
    """(subrecords, changes) of a copied record: EDID set, FULL set to `name` (text) when given, `drop` removed, the
    path fields `path_sigs` redirected, and every 4-byte field naming a FormID of fid_map pointed at its copy."""
    out, changes = [], []
    for s, d in subs:
        if s in drop:
            changes.append(f"{s.decode()} dropped")
            continue
        if s == b"EDID":
            out.append((s, sfplugin.zs(edid)))
            continue
        if s == b"FULL" and name is not None:
            out.append((s, sfplugin.zs(name)))
            continue
        if s in path_sigs:
            old = _text(d)
            new = redirect(old, old_prefix, new_prefix)
            if new != old:
                changes.append(f"{s.decode()} {old} -> {new}")
                d = sfplugin.zs(new)
        elif len(d) == 4:
            v, = struct.unpack("<I", d)
            if v in fid_map:
                changes.append(f"{s.decode()} {v:08X} -> {fid_map[v]:08X}")
                d = struct.pack("<I", fid_map[v])
        out.append((s, d))
    if name is not None and not any(s == b"FULL" for s, _d in out):
        out.insert(1, (b"FULL", sfplugin.zs(name)))
    return out, changes


def build_plugin(race, skin, addon, npc, info: Dict, old_prefix: str, new_prefix: str, name: str,
                 prefix: str = "S2S_Chicken") -> Tuple[bytes, Dict]:
    """S2SCreatures.esm bytes and a report for one creature. race / skin / addon / npc: the vanilla records as
    sfplugin.records gives them, (type, header, subs, FormID). New FormIDs: race, skin, addon, NPC = objects 0-3."""
    return build_plugin_multi([CreatureRecords(race, skin, addon, npc, old_prefix, new_prefix, name, prefix,
                                               (0, 1, 2, 3))], info)


class CreatureRecords(tuple):
    """One creature's entry for build_plugin_multi: (race, skin, addon, npc) vanilla records, (old_prefix, new_prefix)
    of its paths, its name, EditorID prefix, its four object indices in the plugin (creature_profile.form_objects:
    a fixed slot per creature, so FormIDs do not move when creatures are added), the NPC's AIDT bytes to set
    ({byte index: value}, creature_profile.AI_FIELDS), its factions (FormIDs; None keeps the copied NPC's), its
    graphs ({old NAM6 / SGNM path, lower case: ours}, graph_fork.record_paths; empty keeps the vanilla graphs) and its
    combat style ((Starfield CSTY record, Skyrim's CSFL bytes, object index), combat_style; None: the NPC's own) and the
    race's height factor (set_height), its bounds ((centre), (half size)) in metres for the NPC's OBND (None keeps
    the copied NPC's) and the wild animal's fields for its NPC (set_wild; None keeps the copied NPC's) and a ranged
    attack (set_ranged's spec; None: none) and the race's flight radius in metres (set_flight_radius; None keeps the
    template's) and its own speeds ([(template MOVT record, cruise m/s)], scaled_speeds / set_speeds; empty keeps the
    movement types' own) and the race's own unarmed weapon (FormID, creature_weapons.unarmed_record; None keeps the
    template's) and whether the race flies (set_flies: Skyrim's race has the Flies flag) and its converted shouts
    ({"spells": [FormID], "slot": the race's equip slot they need, "weights": the combat style's CSGD weapon weights
    or None}, fo4sf.creature_spells; None: none) and the race's melee attacks (race subrecords ATKD / ATKE / ATKW,
    fo4sf.creature_melee: Skyrim's, replacing the template's and kept when the ranged spec drops melee; None keeps the
    template's)."""
    def __new__(cls, race, skin, addon, npc, old_prefix, new_prefix, name, prefix, objects, ai=None, factions=None,
                graphs=None, style=None, height=1.0, bound=None, wild=None, ranged=None, flight_radius=None,
                movement=(), unarmed=None, flies=False, shouts=None, melee=None):
        return super().__new__(cls, (race, skin, addon, npc, old_prefix, new_prefix, name, prefix, tuple(objects),
                                     dict(ai or {}), None if factions is None else tuple(factions),
                                     dict(graphs or {}), style, float(height), bound, wild, ranged, flight_radius,
                                     tuple(movement or ()), unarmed, bool(flies), shouts,
                                     None if melee is None else tuple(melee)))


GRAPH_PATHS = (b"NAM6", b"SGNM")


def set_graphs(subs, graphs: Dict[str, str]):
    """(subs, changes) with every NAM6 / SGNM naming a key of graphs (lower case) set to its value; raises ValueError
    when the race names none of them (the copies would never play)."""
    if not graphs:
        return subs, []
    out, ch, used = [], [], False
    for s, d in subs:
        if s in GRAPH_PATHS:
            old = _text(d)
            new = graphs.get(old.lower())
            if new is not None:
                used = True
                ch.append(f"{s.decode()} {old} -> {new}")
                d = sfplugin.zs(new)
        out.append((s, d))
    if not used:
        raise ValueError(f"the race names none of the forked graphs {sorted(graphs)}")
    return out, ch


def set_height(subs, factor: float):
    """(subs, changes) with the RACE's male / female height (DAT2 floats at 0 and 4, xEdit SF1) times factor."""
    if abs(factor - 1.0) < 1e-6:
        return subs, []
    out, ch = [], []
    for s, d in subs:
        if s == b"DAT2" and len(d) >= 8:
            m, f = struct.unpack_from("<2f", bytes(d), 0)
            d = struct.pack("<2f", m * factor, f * factor) + bytes(d[8:])
            ch.append(f"DAT2 height {m:.3f} / {f:.3f} x {factor:.3f}")
        out.append((s, d))
    if not ch:
        raise ValueError("the race has no DAT2 to set its height in")
    return out, ch


SKYRIM_FLIGHT_RADIUS_AT = 112   # Skyrim RACE DATA: Flight Radius (xEdit TES5; after Aim Angle Tolerance), game units
FLIGHT_RADIUS_AT = 76           # Starfield RACE DAT2 float read into race+0x6c4 (parse order in FUN_140d30220)
SKYRIM_UNITS_PER_M = 70.0


def skyrim_flight_radius(data: bytes):
    """A Skyrim RACE DATA's flight radius in metres, or None when it has none (0: every Skyrim race but the three
    dragon races, 400 units)."""
    if len(data) < SKYRIM_FLIGHT_RADIUS_AT + 4:
        return None
    r = struct.unpack_from("<f", data, SKYRIM_FLIGHT_RADIUS_AT)[0]
    return r / SKYRIM_UNITS_PER_M if r > 0 else None


# Starfield MOVT SPED: 9 rows (forward, left, right, back, up, down, pitch, roll, yaw) of 7 floats (stand, walk, jog,
# run, sprint and two more); m/s and rad/s (supported: Human_Default_MT forward 0 / 1.09 / 3.05 / 5.0 / 7.7, docs/npc/
# creatures.md). Skyrim's (xEdit TES5, 40 / 44 bytes): left walk / run, right walk / run, forward walk / run, back
# walk / run, rotate in place walk / run, game units per second.
SPED_ROWS = ("forward", "left", "right", "back", "up", "down", "pitch", "roll", "yaw")
SPED_COLUMNS = 7
SPED_WALK, SPED_RUN, SPED_SPRINT = 1, 3, 4
SKYRIM_SPED_FORWARD_WALK = 4
SKYRIM_RACE_FLIES = 1 << 7          # Skyrim RACE DATA u32 @32 (xEdit TES5): bit 7 Flies
MOVEMENT_SIGS = (b"WKMV", b"RNMV", b"SWMV", b"FLMV", b"SNMV")
SKYRIM_FLYING_SIG = b"FLMV"


def skyrim_flies(data: bytes) -> bool:
    """Whether a Skyrim RACE DATA has the Flies flag (DragonRace, AlduinRace, UndeadDragonRace)."""
    return len(data) >= 36 and bool(struct.unpack_from("<I", data, 32)[0] & SKYRIM_RACE_FLIES)


def skyrim_cruise(sped: bytes):
    """A Skyrim MOVT SPED's forward walk speed in m/s, or None when it does not walk forward (the dragon's hovering
    and perching types). A flyer's cruise: Skyrim's dragon flew at its Dragon_Flying_MT forward walk (2000 units/s =
    28.6 m/s; measured in Skyrim: median 30 m/s, max 43), not its run (7400)."""
    if len(sped) < 4 * (SKYRIM_SPED_FORWARD_WALK + 1):
        return None
    v = struct.unpack_from("<f", sped, 4 * SKYRIM_SPED_FORWARD_WALK)[0] / SKYRIM_UNITS_PER_M
    return v if v > 0 else None


def scaled_speeds(template, cruise: float):
    """(SPED bytes, change line): the template movement type's speed table with its forward walk / jog / run / sprint
    scaled together so that its run is `cruise` m/s. Starfield's combat AI moves a flyer at the run speed
    (FlyerA_Default_MT forward run 10.0: the dragon flew at exactly 10.0 m/s, runs 47 - 51), and Skyrim's dragon cruised
    at its forward walk (skyrim_cruise): so the template's run becomes Skyrim's cruise (FlyerA's 6 / 9.9 / 10 / 14 ->
    17.1 / 28.3 / 28.6 / 40.0 for the dragon; its measured top speed in Skyrim, 43). The other rows (sideways, up /
    down, turning) stay the template's."""
    subs = template[2]
    sped = next((bytes(d) for s, d in subs if s == b"SPED"), None)
    if sped is None or len(sped) != 4 * len(SPED_ROWS) * SPED_COLUMNS:
        raise ValueError(f"{sfplugin.edid(subs)} has no {4 * len(SPED_ROWS) * SPED_COLUMNS}-byte SPED")
    f = list(struct.unpack(f"<{len(SPED_ROWS) * SPED_COLUMNS}f", sped))
    run = f[SPED_RUN]
    if run <= 0:
        raise ValueError(f"{sfplugin.edid(subs)} has no forward run speed to scale")
    k = cruise / run
    before = f[SPED_WALK:SPED_SPRINT + 1]
    for c in range(SPED_WALK, SPED_SPRINT + 1):
        f[c] *= k
    line = (f"MTYP {sfplugin.edid(subs)}: forward walk / jog / run / sprint "
            + " / ".join(f"{x:.1f}" for x in before) + " -> " + " / ".join(f"{x:.1f}" for x in f[SPED_WALK:SPED_SPRINT + 1])
            + " m/s")
    return struct.pack(f"<{len(f)}f", *f), line


def skyrim_ground_speeds(walking: bytes, running: bytes = b""):
    """A ground creature's speeds in m/s from its Skyrim walking and (its RNMV, when another) running movement types'
    SPED: {"walk", "run", "back"}, or None when it does not walk forward."""
    def row(sped, k):
        return struct.unpack_from("<f", sped, 4 * k)[0] / SKYRIM_UNITS_PER_M if len(sped) >= 4 * (k + 1) else 0.0
    f = SKYRIM_SPED_FORWARD_WALK
    walk = row(walking, f)
    if walk <= 0:
        return None
    return {"walk": walk, "run": max(walk, row(running or walking, f + 1)), "back": max(row(walking, f + 2), 0.0)}


def ground_speeds(template, speeds: dict):
    """(SPED bytes, change line): the template movement type's table with Skyrim's forward walk and run (a creature on
    its own Skyrim graph: its clips were made for them; the first troll walked at 2.0 / 3.5 / 5.5 m/s on clips for 1.47 and
    3.85 and slid, 2026-12-21). Skyrim has no jog: half way between; no sprint: its run. Backwards: Skyrim's walk."""
    subs = template[2]
    sped = next((bytes(d) for s, d in subs if s == b"SPED"), None)
    if sped is None or len(sped) != 4 * len(SPED_ROWS) * SPED_COLUMNS:
        raise ValueError(f"{sfplugin.edid(subs)} has no {4 * len(SPED_ROWS) * SPED_COLUMNS}-byte SPED")
    f = list(struct.unpack(f"<{len(SPED_ROWS) * SPED_COLUMNS}f", sped))
    walk, run = speeds["walk"], speeds["run"]
    before, f[SPED_WALK:SPED_SPRINT + 1] = f[SPED_WALK:SPED_SPRINT + 1], [walk, (walk + run) / 2, run, run]
    back = SPED_ROWS.index("back") * SPED_COLUMNS
    if speeds.get("back"):
        f[back + SPED_WALK:back + SPED_RUN + 1] = [speeds["back"]] * 3
    line = (f"MTYP {sfplugin.edid(subs)}: forward walk / jog / run / sprint " + " / ".join(f"{x:.2f}" for x in before)
            + " -> " + " / ".join(f"{x:.2f}" for x in f[SPED_WALK:SPED_SPRINT + 1]) + " m/s (Skyrim's)")
    return struct.pack(f"<{len(f)}f", *f), line


def set_speeds(subs, overrides):
    """(subs, changes) with the RACE's own speeds for movement types: for each (MOVT FormID, SPED bytes, change line) an
    MTYP + SPED pair, replacing the race's pair for that type or else added after RBPC (where LarvaARace, the one
    Starfield.esm race with one, has it), else at the end. Starfield picks an actor's movement type by the name its
    graph reports (FUN_1418ed290; the dragon's: FlyerADefault -> FlyerA_Default_MT, whatever the race's WKMV / FLMV
    say) and then takes the race's own speeds for that exact type when the race has them (FUN_140d34920; RACE load
    FUN_140d30cc0 reads MTYP and the SPED right after it), so only this race's actors change."""
    out, ch = list(subs), []
    for fid, sped, line in overrides:
        mtyp = struct.pack("<I", fid)
        at = next((i for i, (s, d) in enumerate(out) if s == b"MTYP" and bytes(d) == mtyp), None)
        if at is not None and at + 1 < len(out) and out[at + 1][0] == b"SPED":
            out[at + 1] = (b"SPED", sped)
        else:
            rb = [i for i, (s, _d) in enumerate(out) if s == b"RBPC"]
            at = rb[-1] + 1 if rb else len(out)
            out[at:at] = [(b"MTYP", mtyp), (b"SPED", sped)]
        ch.append(line)
    return out, ch


RACE_FLAGS_AT = 32                  # Starfield RACE DAT2: u64 flags at 32 (scripts/game/actor_probe.py RACE_FLAGS)
RACE_FLIES = 1 << 7                 # Flies, as Skyrim's bit 7; the actor's race-flags copy +0x4b0 bit 0x80 follows it


def set_flies(subs):
    """(subs, changes) with the RACE's Flies flag set (DAT2 flags bit 7). Skyrim's flying races have it; no vanilla
    Starfield race does. Since 2026-12-15 the dragon flew in every test with it, set by the probe plugin's race override
    (S2SProbe.esm, `--race-flag S2S_DragonRace:Flies`), which also masked every later race change; the converter sets
    it itself now (2026-12-20)."""
    out, ch = [], []
    for s, d in subs:
        if s == b"DAT2" and len(d) >= RACE_FLAGS_AT + 8:
            old = struct.unpack_from("<Q", bytes(d), RACE_FLAGS_AT)[0]
            if not old & RACE_FLIES:
                d = bytes(d[:RACE_FLAGS_AT]) + struct.pack("<Q", old | RACE_FLIES) + bytes(d[RACE_FLAGS_AT + 8:])
                ch.append(f"DAT2 flags {old:X} -> {old | RACE_FLIES:X} (Flies)")
            else:
                ch.append("DAT2 flags: Flies already set")
        out.append((s, d))
    if not ch:
        raise ValueError("the race has no DAT2 to set its flags in")
    return out, ch


def set_flight_radius(subs, metres):
    """(subs, changes) with the RACE's flight radius (DAT2 float at FLIGHT_RADIUS_AT) set to metres; None keeps it.
    Starfield's flight combat hover-point search (FUN_140bc2400, from the hover behaviour FUN_141d30880) keeps only
    spots whose terrain, over a square of this radius (x reference scale) around them, lies below the target's height
    + fCombatHoverHeightMax (24 m) - this radius: the template flyer's 20 m left 4 m and no hover on Skyrim's ground
    (agent S, 2026-12-18; supported hypothesis until a hover is seen)."""
    if metres is None:
        return subs, []
    out, ch = [], []
    for s, d in subs:
        if s == b"DAT2" and len(d) >= FLIGHT_RADIUS_AT + 4:
            old = struct.unpack_from("<f", bytes(d), FLIGHT_RADIUS_AT)[0]
            d = bytes(d[:FLIGHT_RADIUS_AT]) + struct.pack("<f", metres) + bytes(d[FLIGHT_RADIUS_AT + 4:])
            ch.append(f"DAT2 flight radius {old:.2f} -> {metres:.2f} m")
        out.append((s, d))
    if not ch:
        raise ValueError("the race has no DAT2 to set its flight radius in")
    return out, ch


def set_bounds(subs, bound):
    """(subs, changes) with the NPC's OBND (Starfield: 6 floats, min and max in metres) set to bound (centre, half)."""
    if bound is None:
        return subs, []
    lo, hi = [c - h for c, h in zip(*bound)], [c + h for c, h in zip(*bound)]
    out, ch = [], []
    for s, d in subs:
        if s == b"OBND" and len(d) == 24:
            ch.append("OBND " + " ".join(f"{v:.2f}" for v in struct.unpack("<6f", bytes(d))) + " -> "
                      + " ".join(f"{v:.2f}" for v in lo + hi))
            d = struct.pack("<6f", *lo, *hi)
        out.append((s, d))
    if not ch:
        raise ValueError("the NPC has no 24-byte OBND")
    return out, ch


def set_ai(subs, ai: Dict[int, int]):
    """(subs, changes) with the AIDT bytes ai {index: value} set; raises ValueError without an AIDT long enough."""
    if not ai:
        return subs, []
    out, ch, done = [], [], False
    for s, d in subs:
        if s == b"AIDT":
            if max(ai) >= len(d):
                raise ValueError(f"AIDT of {len(d)} bytes, byte {max(ai)} asked")
            b = bytearray(d)
            for i, v in sorted(ai.items()):
                if b[i] != v:
                    ch.append(f"AIDT[{i}] {b[i]} -> {v}")
                b[i] = v
            d, done = bytes(b), True
        out.append((s, d))
    if not done:
        raise ValueError("the NPC has no AIDT")
    return out, ch


def set_factions(subs, factions):
    """(subs, changes) with every SNAM (faction u32, rank s8) replaced by `factions` at rank 0, where the first stood
    (after ACBS when there were none)."""
    old = [struct.unpack_from("<I", d)[0] for s, d in subs if s == b"SNAM"]
    new = [(b"SNAM", struct.pack("<Ib", f, 0)) for f in factions]
    out, placed = [], False
    for s, d in subs:
        if s == b"SNAM":
            if not placed:
                out += new
                placed = True
            continue
        out.append((s, d))
        if s == b"ACBS" and not old:
            out += new
            placed = True
    if not placed:
        raise ValueError("the NPC has neither SNAM nor ACBS to place factions after")
    return out, [f"SNAM {' '.join(f'{f:08X}' for f in old) or '-'} -> {' '.join(f'{f:08X}' for f in factions) or '-'}"]


# fCombatHoverTimeMin / Max, seconds: what the hover time (CSFL float 3, 0..1) picks between. Verified 2026-12-14:
# SkyrimSE.exe's default 7.5 / 15, Skyrim.esm's GMST sets the first to 5.5; Starfield.exe's defaults, no GMST. The other
# times (ground attack, perch) have the same range in both games but for half a second.
HOVER_SECONDS = {"skyrim": (5.5, 15.0), "starfield": (10.0, 120.0)}


def hover_time(value: float) -> float:
    """Skyrim's CSFL hover time as the Starfield value giving the same seconds, 0..1 (csDragon: 0.42 = 9.5 s, which is
    under Starfield's 10 s, so 0; copied as it was it made the dragon hang in the air for 56 s)."""
    (a, b), (c, d) = HOVER_SECONDS["skyrim"], HOVER_SECONDS["starfield"]
    return min(1.0, max(0.0, (a + value * (b - a) - c) / (d - c)))


def combat_style(template, csfl: bytes, edid: str, fid: int):
    """A CSTY record of ours: the vanilla Starfield one (template) under our EditorID and FormID, its flight section
    CSFL (8 floats, the same record in both games: hover, dive bomb, ground attack chance, hover, ground attack time,
    perch attack chance / time, flying attack chance) replaced by Skyrim's, the hover time in seconds (hover_time). The other sections differ between the
    games and stay the template's. Skyrim's 28-byte CSFL (no flying attack chance) keeps the template's last float."""
    typ, header, subs, _fid = template
    old = next((bytes(d) for s, d in subs if s == b"CSFL"), None)
    if old is None or len(old) != 32:
        raise ValueError(f"{sfplugin.edid(subs)} has no 32-byte CSFL")
    if len(csfl) not in (28, 32):
        raise ValueError(f"a CSFL of {len(csfl)} bytes, not 28 or 32")
    new = bytes(csfl) + old[len(csfl):]
    new = new[:12] + struct.pack("<f", hover_time(struct.unpack_from("<f", new, 12)[0])) + new[16:]
    out = [(s, sfplugin.zs(edid) if s == b"EDID" else new if s == b"CSFL" else d) for s, d in subs]
    return typ, header, out, fid


def set_combat_style(subs, fid: int):
    """(subs, changes) with the NPC's combat style ZNAM set to fid: in place, else right before NAM5, where every one of
    Starfield.esm's 4112 NPC_ ZNAMs stands (verified 2026-12-13)."""
    d = struct.pack("<I", fid)
    for i, (s, old) in enumerate(subs):
        if s == b"ZNAM":
            was = struct.unpack("<I", old)[0]
            return subs[:i] + [(s, d)] + subs[i + 1:], [f"ZNAM {was:08X} -> {fid:08X}"]
    at = next((i for i, (s, _d) in enumerate(subs) if s == b"NAM5"), None)
    if at is None:
        raise ValueError("the NPC has neither ZNAM nor NAM5 to place a combat style at")
    return subs[:at] + [(b"ZNAM", d)] + subs[at:], [f"ZNAM - -> {fid:08X}"]


def set_wild(subs, wild: Dict):
    """(subs, changes) of an NPC with a wild animal's fields, wild = {"combat": ECOR FormID, "default": DPLT, "class":
    CNAM, "keyword": added to KWDA, "style": ZNAM or None (kept), "reaction": RDSA bytes or None (removed)}.

    Its own packages (PKID) go: every PCM_ animal runs on the default list alone, and the trilobite's
    DefaultSandboxCurrentLocation, which has no conditions, would hide the list. AIDT byte 6 is 1 exactly where an NPC
    has RDSA (all 7131 in Starfield.esm). Places read from the same file: ECOR before PRKZ / PRPS, RDSA after AIDT,
    KSIZ / KWDA after that, DPLT before EDCT / CRIF."""
    u = lambda v: struct.pack("<I", v)  # noqa: E731
    ch, out = [], []
    gone = [s for s, _d in subs if s == b"PKID"]
    if gone:
        ch.append(f"PKID: {len(gone)} removed")
    keys = [v for s, d in subs if s == b"KWDA" for v in struct.unpack(f"<{len(d) // 4}I", d)]
    if wild["keyword"] not in keys:
        keys.append(wild["keyword"])
        ch.append(f"KWDA + {wild['keyword']:08X}")
    reaction = wild.get("reaction")
    old_list = {s: struct.unpack("<I", d)[0] for s, d in subs if s in (b"ECOR", b"DPLT", b"CNAM")}
    for s, d in subs:
        if s in (b"PKID", b"RDSA", b"KSIZ", b"KWDA", b"ECOR", b"DPLT"):
            continue
        if s in (b"PRKZ", b"PRPS") and not any(x == b"ECOR" for x, _d in out):
            out.append((b"ECOR", u(wild["combat"])))
        if s in (b"EDCT", b"CRIF") and not any(x == b"DPLT" for x, _d in out):
            out.append((b"DPLT", u(wild["default"])))
        if s == b"CNAM":
            d = u(wild["class"])
        if s == b"AIDT":
            if len(d) < 7:
                raise ValueError(f"AIDT of {len(d)} bytes, no reaction flag")
            d = bytes(d[:6]) + bytes([reaction is not None]) + bytes(d[7:])
            out += [(s, d)] + ([(b"RDSA", bytes(reaction))] if reaction is not None else [])
            out += [(b"KSIZ", u(len(keys))), (b"KWDA", struct.pack(f"<{len(keys)}I", *keys))]
            continue
        out.append((s, d))
    have = {s for s, _d in out}
    missing = [s.decode() for s in (b"ECOR", b"DPLT", b"CNAM", b"AIDT") if s not in have]
    if missing:
        raise ValueError(f"the NPC has no place for {' / '.join(missing)}")
    for s, key in ((b"ECOR", "combat"), (b"DPLT", "default"), (b"CNAM", "class")):
        if old_list.get(s) != wild[key]:
            ch.append(f"{s.decode()} {old_list.get(s, 0):08X} -> {wild[key]:08X}")
    if reaction is not None:
        ch.append(f"RDSA {len(reaction) // 80} reaction radii, AIDT[6] 1")
    if wild.get("style"):
        out, c2 = set_combat_style(out, wild["style"])
        ch += c2
    return out, ch


ATTACK_SIGS = (b"ATKD", b"ATKE", b"ATKW", b"ATKT", b"ATKS")


def set_ranged_slot(subs, slot: int, melee: bool = True, bone: str = None):
    """(race subs, changes) with one more equip slot (QNAM slot + ZNAM, the ZNAM copied from the last slot's), as
    MantaA / OctopedeA list CreatureRangedMouth1 [001F680A] after FlyerA's five (verified 2026-12-14); melee False
    drops the attack data (ATKD / ATKE / ATKW ...): Skyrim's dragon has no melee in flight (dragonbehavior.hkx).
    bone: the slot's ZNAM (a bone of the creature's rig; vanilla names a real one per slot: SwimmerA C_Neck, MantaA
    C_spine4), else the last slot's is copied."""
    ch = []
    have = [struct.unpack("<I", d)[0] for s, d in subs if s == b"QNAM" and len(d) == 4]
    out = [(s, d) for s, d in subs if melee or s not in ATTACK_SIGS]
    if len(out) != len(subs):
        ch.append(f"attacks: {sum(1 for s, _d in subs if s == b'ATKD')} removed")
    if slot not in have:
        last = max((i for i, (s, _d) in enumerate(out) if s == b"QNAM"), default=None)
        if last is None:
            raise ValueError("the race has no equip slots (QNAM) to add to")
        znam = out[last + 1] if last + 1 < len(out) and out[last + 1][0] == b"ZNAM" else None
        at = last + (2 if znam else 1)
        if bone:
            znam = (b"ZNAM", bone.encode("latin-1") + b"\0")
        out = out[:at] + [(b"QNAM", struct.pack("<I", slot))] + ([znam] if znam else []) + out[at:]
        ch.append(f"QNAM + {slot:08X}" + (f" on {bone}" if bone else ""))
    return out, ch


def set_weights(csgd: bytes, weights) -> bytes:
    """CSGD with its weapon weights (floats 3 - 8: melee, magic, ranged, shout, unarmed, staff; read against
    cs_CCT_Dueling_Balanced_Ranged_Only 0 0 10 0 0 0, csHuman_Ranged 0.2 0 1 0 0.1 0) replaced."""
    if len(csgd) < 36 or len(weights) != 6:
        raise ValueError(f"CSGD of {len(csgd)} bytes / {len(weights)} weights")
    return csgd[:12] + struct.pack("<6f", *weights) + csgd[36:]


def set_inventory(subs, items):
    """(NPC subs, changes) carrying items [(FormID, count)] too: COCT + CNTO after PRPS (before AIDT), where the
    vanilla inventories stand (EncOctopedeA_Exocrawler_Small01Template)."""
    old = [(struct.unpack_from("<I", d)[0], struct.unpack_from("<i", d, 4)[0]) for s, d in subs if s == b"CNTO"]
    new = old + [(f, n) for f, n in items if f not in [o for o, _n in old]]
    body = [(s, d) for s, d in subs if s not in (b"COCT", b"CNTO")]
    at = next((i for i, (s, _d) in enumerate(body) if s == b"AIDT"), None)
    if at is None:
        raise ValueError("the NPC has no AIDT to place its inventory before")
    # nothing to carry: no COCT either (vanilla NPCs without an inventory have none)
    inv = ([(b"COCT", struct.pack("<I", len(new)))] if new else []) + [(b"CNTO", struct.pack("<Ii", f, n)) for f, n in new]
    return body[:at] + inv + body[at:], [f"CNTO + {f:08X} x{n}" for f, n in new[len(old):]]


def _rebind(subs, sig: bytes, fid: int):
    """subs with the 4-byte subrecord sig set to fid (inserted after EDID when absent)."""
    out, done = [], False
    for s, d in subs:
        if s == sig and len(d) == 4:
            d, done = struct.pack("<I", fid), True
        out.append((s, d))
    if not done:
        out.insert(1, (sig, struct.pack("<I", fid)))
    return out


def build_plugin_multi(creatures, info: Dict, extra: Sequence = ()) -> Tuple[bytes, Dict]:
    """S2SCreatures.esm bytes with every creature's four records (CreatureRecords), and a report {form_ids, changes}.
    Each creature's copies point at each other only (its own FormID map). The NPC copied may belong to another race
    than the template (Starfield.esm has no plain QuadrupedA NPC): its RNAM / WNAM are set to our race / skin, and its
    ATKR (the race whose attack data it uses) too when it has one: the borrowed trilobite's named CritterRace, whose
    4 attacks (MeleeAttack01 / 02) are not QuadrupedA's 21 (MeleeAttack_Bite01 ...). A creature with a combat style
    gets a CSTY of its own (<prefix>_CombatStyle) and its NPC's ZNAM points at it. extra: more records, written
    after the creatures' (their flight IDLEs); their FormIDs must not be taken."""
    rep = {"form_ids": {}, "changes": {}}
    recs, used = [], set()
    for race, skin, addon, npc, old_prefix, new_prefix, name, prefix, objects, ai, factions, graphs, style, height, bound, \
            wild, ranged, flight_radius, movement, unarmed, flies, shouts, melee in creatures:
        if len(objects) != 4 or len(set(objects)) != 4 or used & set(objects):
            raise ValueError(f"{prefix}: object indices {objects} are not 4 free slots")
        used |= set(objects)
        style_fid = None
        if style is not None:
            template, csfl, obj = style
            if obj in used:
                raise ValueError(f"{prefix}: combat style object {obj} is taken")
            used.add(obj)
            style_fid = sfplugin.new_form_id(obj)
        speeds = [(mt[3],) + (ground_speeds if isinstance(cruise, dict) else scaled_speeds)(mt, cruise)
                  for mt, cruise in movement]
        olds = [race[3], skin[3], addon[3], npc[3]]
        news = [sfplugin.new_form_id(i) for i in objects]
        fid_map = dict(zip(olds, news))
        for (typ, header, subs, _fid), new, edid, nm, paths in (
                (race, news[0], f"{prefix}Race", name, RACE_PATHS),
                (skin, news[1], f"{prefix}_Skin", None, ()),
                (addon, news[2], f"{prefix}_SkinAA", None, MODEL_PATHS),
                (npc, news[3], prefix, name, ())):
            s2, ch = retarget_record(subs, fid_map, paths, old_prefix, new_prefix, edid, nm)
            if typ == b"RACE":
                s2, c2 = set_graphs(s2, graphs)
                ch += c2
                s2, c2 = set_height(s2, height)
                ch += c2
                s2, c2 = set_flight_radius(s2, flight_radius)
                ch += c2
                if flies:
                    s2, c2 = set_flies(s2)
                    ch += c2
                if speeds:
                    s2, c2 = set_speeds(s2, speeds)
                    ch += c2
                if melee is not None:                    # Skyrim's attacks (creature_melee), before the ranged
                    from fo4sf import creature_melee     # slot could drop the template's
                    s2, c2 = creature_melee.set_attacks(s2, melee)
                    ch += c2
                if ranged is not None:
                    s2, c2 = set_ranged_slot(s2, ranged["slot"], ranged["melee"] or melee is not None, ranged.get("bone"))
                    ch += c2
                if unarmed is not None:
                    from fo4sf import creature_weapons
                    s2, c2 = creature_weapons.set_unarmed(s2, unarmed)
                    ch += c2
                if shouts is not None:                   # the spells' equip slot (its parent) in the race's list
                    s2, c2 = set_ranged_slot(s2, shouts["slot"])
                    ch += c2
            if typ == b"NPC_":
                rebind = [(b"RNAM", news[0]), (b"WNAM", news[1])]
                if any(s == b"ATKR" for s, _d in s2):
                    rebind.append((b"ATKR", news[0]))
                for sig, fid in rebind:
                    before = s2
                    s2 = _rebind(s2, sig, fid)
                    if s2 != before:
                        ch.append(f"{sig.decode()} -> {fid:08X} (rebound)")
                s2, c2 = set_bounds(s2, bound)
                ch += c2
                s2, c2 = set_ai(s2, ai)
                ch += c2
                if factions is not None:
                    s2, c2 = set_factions(s2, factions)
                    ch += c2
                if wild is not None:
                    s2, c2 = set_wild(s2, wild)
                    ch += c2
                if style_fid is not None:
                    s2, c2 = set_combat_style(s2, style_fid)
                    ch += c2
                if ranged is not None:
                    s2, c2 = set_inventory(s2, ranged["items"])
                    ch += c2
                if shouts is not None:
                    from fo4sf import creature_spells
                    s2, c2 = creature_spells.add_spells(s2, shouts["spells"])
                    ch += c2
            recs.append((typ, header, s2, new))
            rep["form_ids"][edid] = f"{new:08X}"
            rep["changes"][edid] = ch
        if style_fid is not None:
            edid = f"{prefix}_CombatStyle"
            rec = combat_style(template, csfl, edid, style_fid)
            if ranged is not None and ranged.get("style"):     # a ranged fighter's distances (CSRA / CSLR)
                rec = rec[:2] + ([(s, ranged["style"].get(s, d)) for s, d in rec[2]],) + rec[3:]
            if ranged is not None and ranged.get("weights"):   # its weapon weights (CSGD floats 3 - 8)
                rec = rec[:2] + ([(s, set_weights(d, ranged["weights"]) if s == b"CSGD" else d)
                                  for s, d in rec[2]],) + rec[3:]
            if shouts is not None and shouts.get("weights"):   # Skyrim's own weights (csDragon: magic 10)
                rec = rec[:2] + ([(s, set_weights(d, shouts["weights"]) if s == b"CSGD" else d)
                                  for s, d in rec[2]],) + rec[3:]
            recs.append(rec)
            rep["form_ids"][edid] = f"{style_fid:08X}"
            rep["changes"][edid] = [f"copy of {sfplugin.edid(template[2])}, CSFL " + " ".join(
                f"{v:.2f}" for v in struct.unpack(f"<{len(csfl) // 4}f", csfl))]
    taken = {r[3] for r in recs}
    for r in extra:
        if r[3] in taken:
            raise ValueError(f"{sfplugin.edid(r[2])}: FormID {r[3]:08X} is taken")
        taken.add(r[3])
        recs.append(r)
        rep["form_ids"][sfplugin.edid(r[2])] = f"{r[3]:08X}"
    return sfplugin.build(recs, info), rep


def find_chain(recs_by_type: Dict[bytes, list], race_edid: str, npc_fid: int):
    """(race, skin, addon, npc) records: the race by EditorID, its skin by WNAM, the skin's first addon (the first
    4-byte field naming an ARMA), the NPC by FormID. Raises KeyError naming what is missing."""
    race = next((r for r in recs_by_type.get(b"RACE", []) if sfplugin.edid(r[2]) == race_edid), None)
    if race is None:
        raise KeyError(f"RACE {race_edid}")
    wnam = next((struct.unpack("<I", d)[0] for s, d in race[2] if s == b"WNAM" and len(d) == 4), None)
    skin = next((r for r in recs_by_type.get(b"ARMO", []) if r[3] == wnam), None)
    if skin is None:
        raise KeyError(f"ARMO {wnam!r} (the race's skin)")
    arma = {r[3]: r for r in recs_by_type.get(b"ARMA", [])}
    addon = next((arma[v] for s, d in skin[2] if len(d) == 4 for v in struct.unpack("<I", d) if v in arma), None)
    if addon is None:
        raise KeyError("ARMA (the skin's addon)")
    npc = next((r for r in recs_by_type.get(b"NPC_", []) if r[3] == npc_fid), None)
    if npc is None:
        raise KeyError(f"NPC_ {npc_fid:08X}")
    return race, skin, addon, npc
