"""A Skyrim creature's shout as a Starfield spell its combat AI casts (docs/spikes/dragon-expected-behaviour.md,
"Can Starfield's combat AI cast a converted shout?", 2026-12-20).

Skyrim's dragon carries no weapon: its breath is a shout in its spell list that the combat AI casts, in flight too,
with nothing drawn (Skyrim.esm EncDragon* SPLO; the Skyrim trace's BeginCastVoice before any weaponDraw). Starfield
kept that combat magic (agent S, decompiled; key lines rechecked):
* the combat inventory takes spells from the NPC's spell list (SPLO) when their type is 0 (Spell) - Power, Voice and
  the other types are refused (FUN_141bb59c0) - and their equip slot's parent is in the race's slot list (QNAM);
* the Voice slot (EQUP 00025BEE, parent AltAttackSlot2 00136256) is casting source 2: the cast performs
  ActionArtifactPower, whose creature idle under Creature_Root_ArtifactPower_Root (0006A365) sends the root graph
  CastTargetStart for an aimed spell (Starfield.esm IDLE 0006A366, condition 572 on source 2);
* the caster releases the spell only on the graph event SpellFireLeftHand in its ready state (FUN_141748410).
Starfield's Starborn powers are such spells (AIPower_*: type 0, fire-and-forget, aimed, Voice slot, in the NPC SPLO).

So the conversion is data and graph names, no plugin logic:
* spell_records: a copy of the Starborn AIPower_ParticleBeam spell and its effect, firing our breath projectile (at
  Skyrim's range, creature_weapons.projectile_record), cost 0;
* add_spells / the race's AltAttackSlot2 slot (creature_race.set_ranged_slot) / Skyrim's combat style weights
  (csDragon CSGD: magic 10, the rest 1);
* cast_idles: our idle under the artifact-power root sending the graph Skyrim's shoutStart (the inhale) for our race,
  placed before the vanilla CastTarget idle (an override of that idle's previous sibling only);
* fire_event_aliases: every clip annotation Skyrim's graph casts on (Voice_SpellFire_Event, the exhale) also writes
  SpellFireLeftHand at the same frame.
* cast_nodes: the node the caster fires from. It looks it up by name in the actor's 3D per casting source
  (FUN_1417455d0: 0 "NPC L MagicNode [LMag]", 1 "NPC R MagicNode [RMag]", else "WeaponLeft"; names set by
  FUN_140039830 / 860 / 890), and an aimed spell with a projectile does not start when it is missing (FUN_141d3a780 ->
  FUN_140ff97d0). Every vanilla human skeleton has WeaponLeft, no creature skeleton does, and Skyrim's dragon casts
  from its head magic node ([Hmag]), so a converted Voice caster gets an empty WeaponLeft node on the bone its breath
  leaves from (run 76: the spell was in the combat inventory and never cast).
Unresolved until a game run: whether the combat AI runs its magic step while the flight tree hovers, and the ready
state's timeout (DAT_145f38080) against Skyrim's 0.9 s inhale.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Sequence, Tuple

from fo4sf import sfplugin

VOICE_SLOT = 0x025BEE          # EQUP Voice (PNAM AltAttackSlot2)
ALT_ATTACK_SLOT2 = 0x136256    # EQUP AltAttackSlot2: the race's QNAM must list it for a Voice spell (FUN_141bb63e0)
TEMPLATE_SPELL = "AIPower_ParticleBeam"
SPELL_OBJECTS = 0x700          # object SPELL_OBJECTS + form_slot * SPELLS_PER_CREATURE: effect, spell, cast idle
SPELLS_PER_CREATURE = 3
ARTIFACT_POWER_ROOT = 0x06A365      # IDLE Creature_Root_ArtifactPower_Root (parent: ActionArtifactPower 00013008)
VANILLA_CAST_TARGET = 0x06A366      # IDLE Creature_Root_ArtifactPower_CastTarget (first child, sends CastTargetStart)
GET_IS_RACE = 69                    # condition index kept by Starfield (22 GetIsRace conditions on a RACE in its esm)
CAST_START = "shoutStart"           # Skyrim's graph event for the inhale (skyrim_breath.EVENTS[0])
SKYRIM_FIRE = "Voice_SpellFire_Event"
STARFIELD_FIRE = "SpellFireLeftHand"
MGEF_PROJECTILE = 0x3C              # MGEF DATA: the projectile (25 vanilla effects name one there)
# SPIT (27 bytes, read against the AIPower_* spells): cost, flags, type, charge time, cast type, target type,
# cast duration, range, casting perk
SPIT = struct.Struct("<IIBfBBffI")
# the caster's fire node per casting source (FUN_1417455d0); our spells are Voice-slot spells: source 2
CAST_NODE_BY_SOURCE = {0: "NPC L MagicNode [LMag]", 1: "NPC R MagicNode [RMag]", 2: "WeaponLeft", 3: "WeaponLeft"}
VOICE_SOURCE = 2
SPELL_TYPE_SPELL, FIRE_AND_FORGET, AIMED = 0, 1, 2


def form_ids(form_slot: int) -> Dict[str, int]:
    """{effect, spell, idle: FormID} of a creature's spell records (fixed per form_slot)."""
    base = SPELL_OBJECTS + form_slot * SPELLS_PER_CREATURE
    return {k: sfplugin.new_form_id(base + i) for i, k in enumerate(("effect", "spell", "idle"))}


def _sub(subs, sig) -> bytes:
    return next((bytes(d) for s, d in subs if s == sig), b"")


def spell_records(template_spell, template_effect, projectile_fid: int, fids: Dict[str, int], prefix: str,
                  skyrim_shout: str = "") -> Tuple[List, List[str]]:
    """([effect, spell] copies, changes): the template spell (a Starborn AIPower) as a type-0 fire-and-forget aimed
    spell in the Voice slot costing 0, whose one effect is a copy of the template's firing projectile_fid."""
    efid = [struct.unpack_from("<I", d)[0] for s, d in template_spell[2] if s == b"EFID"]
    if efid != [template_effect[3]]:
        raise ValueError(f"{sfplugin.edid(template_spell[2])}: its effects {efid} are not just "
                         f"{sfplugin.edid(template_effect[2])}")
    data = _sub(template_effect[2], b"DATA")
    if len(data) < MGEF_PROJECTILE + 4:
        raise ValueError(f"{sfplugin.edid(template_effect[2])}: DATA of {len(data)} bytes")
    eff_subs = [(s, sfplugin.zs(f"{prefix}_BreathEffect") if s == b"EDID" else
                 data[:MGEF_PROJECTILE] + struct.pack("<I", projectile_fid) + data[MGEF_PROJECTILE + 4:]
                 if s == b"DATA" else d) for s, d in template_effect[2]]
    spit = _sub(template_spell[2], b"SPIT")
    if len(spit) != SPIT.size:
        raise ValueError(f"{sfplugin.edid(template_spell[2])}: SPIT of {len(spit)} bytes")
    cost, flags, _typ, charge, _cast, _target, dur, rng, perk = SPIT.unpack(spit)
    etyp = _sub(template_spell[2], b"ETYP")
    if not etyp or struct.unpack_from("<I", etyp)[0] != VOICE_SLOT:
        raise ValueError(f"{sfplugin.edid(template_spell[2])}: not in the Voice slot")
    new_spit = SPIT.pack(0, flags, SPELL_TYPE_SPELL, charge, FIRE_AND_FORGET, AIMED, dur, rng, perk)
    sp_subs = [(s, sfplugin.zs(f"{prefix}_BreathSpell") if s == b"EDID" else new_spit if s == b"SPIT" else
                struct.pack("<I", fids["effect"]) if s == b"EFID" else d) for s, d in template_spell[2]]
    eff = (template_effect[0], template_effect[1], eff_subs, fids["effect"])
    spell = (template_spell[0], template_spell[1], sp_subs, fids["spell"])
    return [eff, spell], [
        f"{prefix}_BreathEffect: copy of {sfplugin.edid(template_effect[2])} firing {projectile_fid:08X}",
        f"{prefix}_BreathSpell: copy of {sfplugin.edid(template_spell[2])} (cost {cost} -> 0), fire-and-forget, "
        f"aimed, Voice slot" + (f"; Skyrim's {skyrim_shout}" if skyrim_shout else "")]


def add_spells(subs, spells: Sequence[int]):
    """(NPC subs, changes) listing spells too: SPLO after RNAM / the SPLOs already there, as the Starborn NPCs list
    their powers (EncStarborn08: RNAM, SPLO x14, ECOR)."""
    have = [struct.unpack_from("<I", d)[0] for s, d in subs if s == b"SPLO"]
    new = [f for f in spells if f not in have]
    if not new:
        return list(subs), []
    at = max((i for i, (s, _d) in enumerate(subs) if s in (b"RNAM", b"SPLO")), default=None)
    if at is None:
        raise ValueError("the NPC has no RNAM to place its spells after")
    out = list(subs[:at + 1]) + [(b"SPLO", struct.pack("<I", f)) for f in new] + list(subs[at + 1:])
    return out, [f"SPLO + {f:08X}" for f in new]


def cast_nodes(parent_bone: str) -> List[Tuple[str, str]]:
    """[(node, parent bone)]: the empty node a Voice-slot spell fires from, on the bone the breath leaves from (for
    fo4sf.creature.build_body_nif's extra_nodes)."""
    if not parent_bone:
        raise ValueError("a cast node needs the bone the breath leaves from")
    return [(CAST_NODE_BY_SOURCE[VOICE_SOURCE], parent_bone)]


def condition(function: int, value: float, param1: int = 0, op: int = 0) -> bytes:
    """A 32-byte CTDA (vanilla layout: op, value, function, params 1 / 2, run on, reference, param 3 -1)."""
    return struct.pack("<B3xfH2xIIIIi", op, value, function, param1, 0, 0, 0, -1)


def cast_idles(vanilla_cast_target, header: bytes, fid: int, prefix: str, graph_path: str, race_fid: int,
               event: str = CAST_START) -> Tuple[List, List[str]]:
    """([our idle, the vanilla CastTarget idle re-linked], changes): our idle under the artifact-power root, for our
    race only (GetIsRace), sending the graph event (Skyrim's inhale) to graph_path (the race's root graph, where the
    action's idle is looked up); the vanilla CastTarget idle, unchanged but for its previous sibling, now follows
    ours so ours is tried first."""
    anam = _sub(vanilla_cast_target[2], b"ANAM")
    parent, prev = struct.unpack("<II", anam)
    if parent != ARTIFACT_POWER_ROOT or prev != 0:
        raise ValueError(f"{sfplugin.edid(vanilla_cast_target[2])}: not the first idle under the artifact-power root "
                         f"(ANAM {parent:08X} {prev:08X})")
    ours = (b"IDLE", header, [(b"EDID", sfplugin.zs(f"{prefix}_Root_ArtifactPower_Shout")),
                              (b"CTDA", condition(GET_IS_RACE, 1.0, race_fid)),
                              (b"DNAM", graph_path.encode("latin-1") + b"\0"),
                              (b"ENAM", event.encode("latin-1") + b"\0"),
                              (b"ANAM", struct.pack("<II", ARTIFACT_POWER_ROOT, 0)),
                              (b"FNAM", b"\0")], fid)
    relinked = (vanilla_cast_target[0], vanilla_cast_target[1],
                [(s, struct.pack("<II", parent, fid) if s == b"ANAM" else d) for s, d in vanilla_cast_target[2]],
                vanilla_cast_target[3])
    return [ours, relinked], [f"{prefix}_Root_ArtifactPower_Shout: ActionArtifactPower -> {event} on {graph_path} "
                              f"for race {race_fid:08X}, before {sfplugin.edid(vanilla_cast_target[2])}"]


def fire_event_aliases(events: Sequence[Tuple[int, str]]) -> List[Tuple[int, str]]:
    """[(frame, SpellFireLeftHand)] for each (frame, name) whose name is Skyrim's voice-cast event, the moment the
    exhale releases the spell (Starfield's caster waits for that name)."""
    have = {(f, n) for f, n in events}
    return [(f, STARFIELD_FIRE) for f, n in events
            if n.strip().lower() == SKYRIM_FIRE.lower() and (f, STARFIELD_FIRE) not in have]
