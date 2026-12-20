"""A converted creature's own attack records, so Starfield's combat AI sees Skyrim's attack distances.

Why (docs/spikes/dragon-expected-behaviour.md, "How Skyrim gets its distances", 2026-12-20): Starfield's combat AI
takes every flight distance (hover ring, dive point, ground walk) from the creature's combat items, as Skyrim's does.
While flying it only counts an item whose range plus the two bound radii beats fCombatFlightMinimumRange (24 m). The
vanilla creature flamethrower's projectile reaches 12 m (x fCombatProjectileMaxRangeMult 0.9 = 10.8 m), so the dragon's
breath never counted and every distance stayed 0. Verified in Starfield.exe 1.15.216: the item filter FUN_141bb6590,
the 24 m floor FUN_141e7ee20, the ranged range FUN_141c246f0 (0.9 x the ammo's projectile range when the weapon's
out-of-range damage multiplier, WDMG 0x0C = runtime +0x34, is > 0; agent Z corrected agent V's "0x24" by the WDMG reader
FUN_14087c7f0), the melee reach FUN_141c172f0 (fCombatDistance x melee struct +0x18 x actor scale).
The AI's optimal range (combat item +0x48, FUN_141bb5350) = min(lerp(min, max, 0.5), min(100, the distance where the
weapon's damage falls to 75 %: FUN_141e80de0 over the WDMG range min 0x04 / max 0x08 and that multiplier)); the hover
ring is that + the bound radii +- 4 m (run 74: the vanilla flamethrower's falloff 1 - 10 m gave 5.50, ring 6.8 - 14.8 m;
Skyrim's dragon hovers at 21.1 m).

General rule, for any creature:
* ranged attack (a profile breath with a Skyrim range): copies of its weapon, the weapon's ammo (WAM2) and the ammo's
  projectile (AMMO DNAM), under our own FormIDs; the projectile's range (PROD float 12, metres) = Skyrim's range / 0.9.
  The vanilla records stay as they are (other creatures share them).
* unarmed attack: a copy of the race's unarmed weapon (UNWP) whose melee reach (WMEL float at 5; the loader
  FUN_14087f8b0 stores the file's byte / float / float / u32 at +0x10 / +0x14 / +0x18 / +0x1c, checked) gives Skyrim's
  race unarmed reach (Skyrim RACE DATA float at 100, units / 70): reach / (fCombatDistance 2.0 x race height).
"""
from __future__ import annotations

import struct
from typing import Dict, List, Tuple

from fo4sf import sfplugin

WDMG_RANGE_MIN, WDMG_RANGE_MAX, WDMG_OUT_OF_RANGE = 0x04, 0x08, 0x0C   # floats (WDMG reader FUN_14087c7f0)
WEAPON_OBJECTS = 0x500       # a creature's attack records: object WEAPON_OBJECTS + form_slot * WEAPONS_PER_CREATURE ...
WEAPONS_PER_CREATURE = 4     # projectile, ammo, ranged weapon, unarmed weapon
SKYRIM_UNITS_PER_M = 70.0    # as skyrim_breath
PROJECTILE_RANGE_MULT = 0.9  # fCombatProjectileMaxRangeMult (exe default; Starfield.esm does not override it)
COMBAT_DISTANCE = 2.0        # fCombatDistance (Starfield.esm GMST; the exe default 128 is Skyrim-style units)
SKYRIM_UNARMED_REACH = 100   # Skyrim RACE DATA: unarmed reach float (DragonRace 256; its flight radius 400 at 112)


def form_ids(form_slot: int) -> Dict[str, int]:
    """{projectile, ammo, weapon, unarmed: FormID} of a creature's attack records (fixed per form_slot)."""
    base = WEAPON_OBJECTS + form_slot * WEAPONS_PER_CREATURE
    return {k: sfplugin.new_form_id(base + i) for i, k in enumerate(("projectile", "ammo", "weapon", "unarmed"))}


def skyrim_unarmed_reach(race_data: bytes):
    """Skyrim's race unarmed reach in metres from its RACE DATA, or None."""
    if len(race_data) < SKYRIM_UNARMED_REACH + 4:
        return None
    v = struct.unpack_from("<f", race_data, SKYRIM_UNARMED_REACH)[0]
    return v / SKYRIM_UNITS_PER_M if v > 0 else None


def _sub(subs, sig: bytes) -> bytes:
    d = next((bytes(d) for s, d in subs if s == sig), None)
    if d is None:
        raise ValueError(f"{sfplugin.edid(subs)} has no {sig.decode()}")
    return d


def _copy(rec, fid: int, edid: str, sig: bytes, data: bytes):
    typ, header, subs, _fid = rec
    return typ, header, [(s, sfplugin.zs(edid) if s == b"EDID" else data if s == sig else d) for s, d in subs], fid


def projectile_record(projectile, range_m: float, fid: int, prefix: str):
    """(copy of the projectile whose range makes the AI's range (0.9 x projectile range, FUN_141c246f0 - the same for
    weapons and aimed spells) Skyrim's range_m, change text). Refuses a falling projectile (its AI range is ballistic)."""
    prod = _sub(projectile[2], b"PROD")
    if len(prod) < 16:
        raise ValueError(f"{sfplugin.edid(projectile[2])}: PROD of {len(prod)} bytes")
    if struct.unpack_from("<f", prod, 4)[0] > 0:
        # a falling projectile's AI range is speed^2 / (g x gravity), not its range field (FUN_141c19f40)
        raise ValueError(f"{sfplugin.edid(projectile[2])}: has gravity, its range field would not count")
    old = struct.unpack_from("<f", prod, 12)[0]
    new = range_m / PROJECTILE_RANGE_MULT
    rec = _copy(projectile, fid, f"{prefix}_AttackProjectile", b"PROD", prod[:12] + struct.pack("<f", new) + prod[16:])
    return rec, (f"{prefix}_AttackProjectile: copy of {sfplugin.edid(projectile[2])}, range {old:.2f} -> {new:.2f} m "
                 f"(AI range {range_m:.2f} m)")


def ranged_records(weapon, ammo, projectile, range_m: float, fids: Dict[str, int], prefix: str) -> Tuple[List, List[str]]:
    """([projectile, ammo, weapon] copies, changes): the weapon fires our ammo, the ammo our projectile, whose range
    makes the AI's range (0.9 x projectile range) Skyrim's range_m."""
    proj, proj_change = projectile_record(projectile, range_m, fids["projectile"], prefix)
    dnam = _sub(ammo[2], b"DNAM")
    if struct.unpack_from("<I", dnam, 0)[0] != projectile[3]:
        raise ValueError(f"{sfplugin.edid(ammo[2])}: DNAM does not name {sfplugin.edid(projectile[2])}")
    am = _copy(ammo, fids["ammo"], f"{prefix}_AttackAmmo", b"DNAM", struct.pack("<I", fids["projectile"]) + dnam[4:])
    wam2 = _sub(weapon[2], b"WAM2")
    if struct.unpack_from("<I", wam2, 0)[0] != ammo[3]:
        raise ValueError(f"{sfplugin.edid(weapon[2])}: WAM2 does not name {sfplugin.edid(ammo[2])}")
    wdmg = _sub(weapon[2], b"WDMG")
    if len(wdmg) < 0x10 or struct.unpack_from("<f", wdmg, WDMG_OUT_OF_RANGE)[0] <= 0:
        # then the AI's max range is also capped by the WDMG range max (FUN_141c246f0)
        raise ValueError(f"{sfplugin.edid(weapon[2])}: WDMG out-of-range damage multiplier is not > 0")
    fall = struct.unpack_from("<2f", wdmg, WDMG_RANGE_MIN)
    # Skyrim's breath does full damage over its whole range: the falloff starts and ends at that range, so the AI's
    # optimal range is the half-way point of it (lerp term), not the vanilla weapon's short falloff
    wdmg = wdmg[:WDMG_RANGE_MIN] + struct.pack("<2f", range_m, range_m) + wdmg[WDMG_RANGE_MAX + 4:]
    wp = _copy(weapon, fids["weapon"], f"{prefix}_Attack", b"WAM2", struct.pack("<I", fids["ammo"]) + wam2[4:])
    wp = (wp[0], wp[1], [(sg, wdmg if sg == b"WDMG" else d) for sg, d in wp[2]], wp[3])
    changes = [proj_change,
               f"{prefix}_AttackAmmo: copy of {sfplugin.edid(ammo[2])} firing it",
               f"{prefix}_Attack: copy of {sfplugin.edid(weapon[2])} loading it, damage falloff "
               f"{fall[0]:.2f} - {fall[1]:.2f} -> {range_m:.2f} - {range_m:.2f} m (AI optimal range {range_m / 2:.2f} m)"]
    return [proj, am, wp], changes


def unarmed_record(weapon, reach_m: float, height: float, fid: int, prefix: str):
    """(copy of the race's unarmed weapon with Skyrim's reach, change)."""
    wmel = _sub(weapon[2], b"WMEL")
    if len(wmel) < 9:
        raise ValueError(f"{sfplugin.edid(weapon[2])}: WMEL of {len(wmel)} bytes")
    old = struct.unpack_from("<f", wmel, 5)[0]
    new = reach_m / (COMBAT_DISTANCE * (height or 1.0))
    rec = _copy(weapon, fid, f"{prefix}_Unarmed", b"WMEL", wmel[:5] + struct.pack("<f", new) + wmel[9:])
    return rec, (f"{prefix}_Unarmed: copy of {sfplugin.edid(weapon[2])}, reach {old:.3f} -> {new:.3f} "
                 f"({reach_m:.2f} m at height {height:.2f})")


def set_unarmed(subs, fid: int):
    """(race subs, changes) with UNWP pointing at fid."""
    for i, (s, d) in enumerate(subs):
        if s == b"UNWP":
            return subs[:i] + [(s, struct.pack("<I", fid))] + subs[i + 1:], \
                [f"UNWP {struct.unpack_from('<I', d)[0]:08X} -> {fid:08X}"]
    raise ValueError("the race has no UNWP")
