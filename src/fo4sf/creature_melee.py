"""A creature's melee attacks as its Skyrim race lists them (ATKD / ATKE), written as Starfield race attack data.

Why (agent M's Ghidra trace, checked; docs/spikes/dragon-expected-behaviour.md 2026-12-20): Starfield's melee tree
picks an attack from the race's attack data (race +0x240) and sends its ATKE event to the graph as is (no IDLE). The
picker (FUN_141d42350) gives nothing while no attack has hit data, which comes from the race graph's AnimEventInfo
records: the collector FUN_140632460 keeps only events named "melee..." or "syncAttack..." (_strnicmp), and the record's
clip must carry a HitFrame. So Skyrim's attackStartBite becomes MeleeAttackStartBite in the attack data and in the
translated graph alike (creature_build.skyrim_graph renames the event), its clip keeps Skyrim's HitFrame, and
creature_tables writes the AnimEventInfo record (event -> the clip the graph starts on it).

ATKD: Starfield's 48 bytes keep Skyrim's 44-byte layout (damage mult, chance, spell, flags, attack angle, strike angle,
stagger, attack type, knockdown, recovery, stamina mult) plus one float, 0 in every vanilla race (supported: vanilla
MeleeAttack_Left90 / Right90 carry -90 / 90 at float 4, Skyrim's attack angle; Terrormorph's tail 5.0 at float 8,
knockdown). Skyrim FormIDs (spell, attack type) and flags mean nothing here and are cleared (named in the changes).
ATKW: the equip slot of the item the attack uses - the race's unarmed weapon's ETYP (vanilla FlyerA MeleeAttack01:
CreatureBase 0029EAEC, its unarmed weapon's slot)."""
import struct
from typing import Dict, List, Sequence, Tuple

ATTACK_SIGS = (b"ATKD", b"ATKE", b"ATKW", b"ATKT", b"ATKS")
PREFIXES = ("melee", "syncattack")          # what the hit-data collector keeps (FUN_140632460)
SKYRIM_ATKD = 44
STARFIELD_ATKD = 48
# As Starfield ships its own (396 attacks of 31 races, verified 2026-12-21): none costs stamina, Skyrim's flag 4 stands on
# power attacks only and 0x10 on every attack marked as turning (40, all at 90 degrees or more), no other flag is used.
# The cost matters: the picker's filter FUN_141d42df0 lets an actor whose value has run out use only attacks that cost
# nothing (verified in the code); the bear hit 12 times in 26 s at Skyrim's cost of 1, then never again in 140 s.
STAMINA, FLAGS, KEPT_FLAGS = 10, 3, 0x4 | 0x10
CLEARED = {2: "spell", 3: "flags", 7: "attack type"}       # float indices holding Skyrim FormIDs / flags


def starfield_event(name: str) -> str:
    """The attack event under a name Starfield's hit-data collector keeps: attackStartBite -> MeleeAttackStartBite;
    names already starting with melee / syncAttack stay."""
    if name.lower().startswith(PREFIXES):
        return name
    return "Melee" + name[:1].upper() + name[1:]


def skyrim_attacks(race_subs) -> List[Tuple[bytes, str]]:
    """[(ATKD bytes, ATKE event)] of a Skyrim RACE record's subrecords, in order (an ATKD then its ATKE)."""
    out, atkd = [], None
    for s, d in race_subs:
        if s == b"ATKD":
            atkd = bytes(d)
        elif s == b"ATKE" and atkd is not None:
            out.append((atkd, bytes(d).split(b"\0", 1)[0].decode("latin-1")))
            atkd = None
    return out


def attack_subs(attacks: Sequence[Tuple[bytes, str]], slot: int, as_shipped: bool = False) -> Tuple[list, List[str]]:
    """(race subrecords ATKD / ATKE / ATKW for each attack, changes). attacks: skyrim_attacks; slot: the ATKW;
    as_shipped: no stamina cost, and the power / turning flags kept (off for the dragon, as its attacks were built)."""
    subs, ch = [], []
    for atkd, event in attacks:
        if len(atkd) != SKYRIM_ATKD:
            raise ValueError(f"{event}: ATKD of {len(atkd)} bytes, Skyrim's is {SKYRIM_ATKD}")
        words = list(struct.unpack("<11I", atkd)) + [0]
        keep = words[FLAGS] & KEPT_FLAGS if as_shipped else 0
        cleared = [what for i, what in CLEARED.items() if words[i] != (keep if i == FLAGS else 0)]
        for i in CLEARED:
            words[i] = keep if i == FLAGS else 0
        if as_shipped:
            words[STAMINA] = 0
        name = starfield_event(event)
        f = struct.unpack("<12f", struct.pack("<12I", *words))
        subs += [(b"ATKD", struct.pack("<12I", *words)), (b"ATKE", name.encode("latin-1") + b"\0"),
                 (b"ATKW", struct.pack("<I", slot))]
        ch.append(f"attack {name} (Skyrim {event}): angle {f[4]:g}, strike angle {f[5]:g}, damage x{f[0]:g}, "
                  f"slot {slot:08X}" + (f"; cleared {', '.join(cleared)}" if cleared else ""))
    return subs, ch


def set_attacks(race_subs, subs) -> Tuple[list, List[str]]:
    """(race subs, changes) with its attack data replaced by subs: where the old attacks stood, or when it has none
    before its first NAM1 (where vanilla FlyerA's end)."""
    old = [i for i, (s, _d) in enumerate(race_subs) if s in ATTACK_SIGS]
    if old:
        at = old[0]
    else:
        at = next((i for i, (s, _d) in enumerate(race_subs) if s == b"NAM1"), None)
        if at is None:
            raise ValueError("the race has no attack data and no NAM1 to place attacks before")
    keep = [x for i, x in enumerate(race_subs) if i not in set(old)]
    at -= sum(1 for i in old if i < at)
    out = keep[:at] + list(subs) + keep[at:]
    n_old = sum(1 for s, _d in race_subs if s == b"ATKD")
    return out, [f"attacks: {n_old} -> {sum(1 for s, _d in subs if s == b'ATKD')} (Skyrim's)"]


def event_names(attacks: Sequence[Tuple[bytes, str]]) -> Dict[str, str]:
    """{Skyrim event: Starfield event} for the attacks whose name changes (the graph rename)."""
    return {e: starfield_event(e) for _a, e in attacks if starfield_event(e) != e}


def item_slot(weapon_subs) -> int:
    """A WEAP record's equip slot (ETYP)."""
    d = next((bytes(d) for s, d in weapon_subs if s == b"ETYP"), b"")
    if len(d) < 4:
        raise ValueError("the weapon has no equip slot (ETYP)")
    return struct.unpack_from("<I", d)[0]
