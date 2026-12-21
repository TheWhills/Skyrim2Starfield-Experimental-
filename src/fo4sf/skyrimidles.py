"""What a Skyrim creature does while it stands around (grazes, howls, scratches), from Skyrim's IDLE records.

Skyrim's engine picks these: a standing creature runs the IDLE tree under ActionIdle whose DNAM is its behaviour file
and sends the graph the picked record's event (idleDeerFeedingStart); chances are GetRandomPercent conditions, the pause
before a repeat is the record's replay delay. Starfield's engine runs its own tree and never sends those names, so a
translated graph raises them itself, with timers around the standing clip (behavior_to_agx, `idles`), the way shipped
graphs drive themselves (Creature_Flying raises and takes SoarStart, Creature_Graze GrazeStop after 10 to 60 s)."""
from __future__ import annotations

import struct
from typing import Dict, List, Tuple

ACTION, WARN = "ActionIdle", "ActionIdleWarn"
# condition functions: GetRandomPercent, IsInCombat, GetGraphVariableInt, GetIsRace
RANDOM, IN_COMBAT, GRAPH_INT, IS_RACE = 77, 289, 675, 69
_OPS = {0: lambda a, b: a == b, 1: lambda a, b: a != b, 2: lambda a, b: a > b, 3: lambda a, b: a >= b,
        4: lambda a, b: a < b, 5: lambda a, b: a <= b}
# how often Skyrim draws a new idle is in no record: chosen, about one standing clip's length
DRAW_S = 8.0
GLOBAL_VALUE = 50.0                                  # a chance kept in a global (the troll's): taken as half
SOONEST_S = 4.0


def _text(b: bytes) -> str:
    return b.split(b"\0")[0].decode("latin-1")


def _conditions(subs) -> List[Tuple[int, float, int, int]]:
    """(operator, value, function, first parameter) of each condition; one compared with a global (0x4) gets GLOBAL_VALUE."""
    return [(v[0] >> 5, GLOBAL_VALUE if v[0] & 4 else struct.unpack_from("<f", v, 4)[0],
             struct.unpack_from("<H", v, 8)[0], struct.unpack_from("<I", v, 12)[0])
            for k, v in subs if k == b"CTDA" and len(v) >= 16]


def chance(conds, is_race=lambda fid: True) -> float:
    """How often (0..1) an idle's conditions let it play for a creature standing out of combat (is_race(form id): it is
    of that race); a condition on anything but chance, combat, race and graph variables at rest counts as holding."""
    p = 1.0
    for op, value, func, param in conds:
        if func == RANDOM:
            share = min(max(value / 100.0, 0.0), 1.0)
            p *= {2: 1.0 - share, 3: 1.0 - share, 4: share, 5: share}.get(op, 0.0)
        elif func in (IN_COMBAT, GRAPH_INT) and op in _OPS and not _OPS[op](0.0, value):
            return 0.0
        elif func == IS_RACE and op in _OPS and not _OPS[op](float(is_race(param)), value):
            return 0.0
    return p


def read(records, behavior: str, race: str = "", action: str = ACTION) -> Dict[str, Tuple[float, float]]:
    """{event: (soonest, latest) seconds} for the idles of behaviour file `behavior` (its path's end) that Skyrim plays
    under ActionIdle for a creature of `race` (its editor ID: only wolves howl, not the foxes and death hounds that
    share their behaviour), or under another `action` (warning). records: (type, header, subrecords, form id) of IDLE, AACT and RACE."""
    want = behavior.replace("/", "\\").rsplit("\\", 1)[-1].lower()
    idles, actions, races = {}, {}, {}
    for t, _h, subs, fid in records:
        d = {}
        for k, v in subs:
            d.setdefault(k, bytes(v))
        if t == b"AACT":
            actions[fid] = _text(d.get(b"EDID", b""))
        elif t == b"RACE":
            races[fid] = _text(d.get(b"EDID", b"")).lower()
        elif t == b"IDLE" and _text(d.get(b"DNAM", b"")).replace("/", "\\").rsplit("\\", 1)[-1].lower() == want:
            data = d.get(b"DATA", b"")
            idles[fid] = {"event": _text(d.get(b"ENAM", b"")), "conds": _conditions(subs),
                          "parent": struct.unpack_from("<I", d[b"ANAM"])[0] if len(d.get(b"ANAM", b"")) >= 4 else 0,
                          "replay": struct.unpack_from("<H", data, 4)[0] if len(data) >= 6 else 0}

    def is_race(fid):
        return not race or races.get(fid) == race.lower()
    parents = {i["parent"] for i in idles.values()}
    out: Dict[str, Tuple[float, float]] = {}
    for fid, i in sorted(idles.items()):
        if not i["event"] or fid in parents:
            continue
        p, up, seen = chance(i["conds"], is_race), i["parent"], {fid}
        while up in idles and up not in seen:
            seen.add(up)
            p *= chance(idles[up]["conds"], is_race)
            up = idles[up]["parent"]
        if p <= 0 or actions.get(up) != action:
            continue
        soon = max(SOONEST_S, float(i["replay"]))
        span = (soon, round(soon + 2 * DRAW_S / p, 1))
        if i["event"] not in out or span[1] < out[i["event"]][1]:
            out[i["event"]] = span
    return out


def warning(records, behavior: str, race: str = "") -> str:
    """The event Skyrim's engine sends such a creature to warn someone off (ActionIdleWarn: a wolf growls, a mammoth
    stamps, a troll roars), the likeliest when there are several; "" without one."""
    got = read(records, behavior, race, WARN)
    return min(got, key=lambda e: (got[e][1], e)) if got else ""
