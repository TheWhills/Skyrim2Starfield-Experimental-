"""A Skyrim creature's breath (its voice attack), read from Skyrim's data, for the S2SBehavior plugin to run.

Skyrim's dragon breathes because its engine's combat AI casts the race's shout: it sends the graph `shoutStart`
(inhale), `shoutRelease` (exhale) and `shoutStop`, and the exhale clip's `Voice_SpellFire_Event` starts the
concentration spell's flame. Starfield's flying AI never fires a ranged weapon (docs/spikes/dragon-expected-behaviour.md,
runs 28 - 30), so the plugin makes that decision the way Skyrim's AI did and fires the flame itself.

From the data (general rule, any race whose NPCs carry a concentration shout with a projectile):
* the shout: the SHOU most of the race's NPCs list (SPLO) whose first word's spell is a concentration cast;
* `stream`: the spell's cast duration (SPIT, seconds), how long the flame runs after the exhale;
* `range`: the spell's projectile range (PROJ DATA, Skyrim units / 70 = metres);
* `recovery`: the shout's first word recovery (SHOU SNAM, seconds).

Timings of Skyrim's engine that no record holds, measured on Skyrim's own dragon (2026-12-18, run 9, 9 min, 19
breaths; S2SDragonTrace): the exhale follows the inhale after 0.9 s; a hover breath starts 3.1 s after the hover starts
(10 of 10 hovers); a ground breath no sooner than 5.3 s after landing and 16.5 s after the last breath.
"""
from __future__ import annotations

import os
import struct
from collections import Counter
from typing import Dict, List, Optional, Sequence

from fo4sf import sfplugin

SKYRIM_UNITS_PER_M = 70.0
ENGINE = {"release": 0.9, "hover_delay": 3.1, "ground_delay": 5.3, "pacing": 16.5}   # measured, see above
EVENTS = ("shoutStart", "shoutRelease", "shoutStop")
FLAME_EVENT = "Voice_SpellFire_Event"
CONCENTRATION = 2


def _u32s(b: bytes):
    return [struct.unpack_from("<I", b, o)[0] for o in range(0, len(b) - 3, 4)]


def read(skyrim_data: str, race_edid: str) -> Optional[Dict]:
    """The race's breath from Skyrim.esm, or None when its NPCs carry no concentration shout with a projectile."""
    esm = os.path.join(skyrim_data, "Skyrim.esm")
    if not race_edid or not os.path.isfile(esm):
        return None
    want = [b"RACE", b"NPC_", b"SHOU", b"SPEL", b"MGEF", b"PROJ"]

    def find(records):
        recs = {fid: (t, subs) for t, _h, subs, fid in records}
        return recs, next((fid for fid, (t, s) in recs.items() if t == b"RACE"
                           and (sfplugin.edid(s) or "").lower() == race_edid.lower()), None)
    recs, race = find(sfplugin.records(esm, want))
    if race is None:                                     # a DLC's race
        from . import skyrimload
        recs, race = find(skyrimload.vanilla_records(skyrim_data, want))
    if race is None:
        return None
    shouts = Counter()
    for fid, (t, subs) in recs.items():
        if t != b"NPC_" or struct.unpack_from("<I", next((v for k, v in subs if k == b"RNAM"), b"\0" * 4))[0] != race:
            continue
        for k, v in subs:
            if k == b"SPLO" and recs.get(struct.unpack_from("<I", v)[0], (None,))[0] == b"SHOU":
                shouts[struct.unpack_from("<I", v)[0]] += 1
    for shou, _n in shouts.most_common():
        snam = next((v for k, v in recs[shou][1] if k == b"SNAM"), None)
        if not snam or len(snam) < 12:
            continue
        spell, recovery = struct.unpack_from("<I", snam, 4)[0], struct.unpack_from("<f", snam, 8)[0]
        sp = recs.get(spell)
        spit = next((v for k, v in sp[1] if k == b"SPIT"), None) if sp and sp[0] == b"SPEL" else None
        if not spit or len(spit) < 28 or struct.unpack_from("<I", spit, 16)[0] != CONCENTRATION:
            continue
        stream = struct.unpack_from("<f", spit, 24)[0]
        rng = None
        for k, v in sp[1]:
            if k != b"EFID":
                continue
            mg = recs.get(struct.unpack_from("<I", v)[0])
            data = next((d for kk, d in mg[1] if kk == b"DATA"), b"") if mg and mg[0] == b"MGEF" else b""
            for u in _u32s(data):
                pj = recs.get(u)
                if pj and pj[0] == b"PROJ":
                    pd = next((d for kk, d in pj[1] if kk == b"DATA"), b"")
                    if len(pd) >= 16:
                        rng = struct.unpack_from("<f", pd, 12)[0] / SKYRIM_UNITS_PER_M
                    break
            if rng:
                break
        if not rng:
            continue
        return {"shout": sfplugin.edid(recs[shou][1]), "spell": sfplugin.edid(sp[1]), "stream": round(stream, 3),
                "range": round(rng, 2), "recovery": round(recovery, 3)}
    return None


def lines(breath: Dict, weapon: str, ammo: str, every: float, graph_events, follow: Sequence[str] = ()) -> str:
    """The program's breath lines (S2SBehavior's program.h `Breath`); "" when the translated graph has no shout
    events (nothing would play the inhale / exhale). follow: the graph's inhale states (inhale_states) when the
    combat AI casts the converted shout (fo4sf.creature_spells) and its idle starts the inhale: the plugin then only
    times the release and the stop from the graph entering one, as Skyrim's engine did after its shoutStart, and fires
    nothing itself."""
    have = {e.lower() for e in graph_events or ()}
    if not breath or not all(e.lower() in have for e in EVENTS[:2]):
        return ""
    out = [f"breath events {' '.join(EVENTS)}", f"breath flame {FLAME_EVENT}",
           f"breath stream {breath['stream']!r}", f"breath range {breath['range']!r}",
           f"breath recovery {breath['recovery']!r}"]
    out += [f"breath {k} {v!r}" for k, v in ENGINE.items()]
    def fid(v):   # the profile's form ids come as hex text or already as ints
        return f"{v:08X}" if isinstance(v, int) else (str(v) if v else "0")
    if follow:
        out.append("breath follow " + " ".join(follow))
    elif weapon:
        out.append(f"breath weapon {fid(weapon)} {fid(ammo)} {every!r}")
    return "\n".join(out) + "\n"


def inhale_states(program: str) -> List[str]:
    """The program's states that play a shout's inhale: Skyrim's dragon graph names them <...>Shout_Inhale_<shout>
    (ST_Flight_Shout_Inhale_Firebreath, ST_Shout_Inhale_Fireball, ST_Hover_Shout_Inhale_Firebreath ...), in the
    program's `state <name> <machine> <tag>` lines."""
    out = []
    for line in program.splitlines():
        w = line.split()
        if len(w) >= 2 and w[0] == "state" and "inhale" in w[1].lower() and w[1] not in out:
            out.append(w[1])
    return out


def into_program(program: str, extra: str) -> str:
    """The program with the breath lines before its closing `end` (S2SBehavior's parser stops reading there; lines
    after it were never read: run 31, 2026-12-18)."""
    if not extra:
        return program
    body = program.rstrip("\n")
    if body.endswith("\nend") or body == "end":
        return body[:-len("end")] + extra + "end\n"
    return program + extra
