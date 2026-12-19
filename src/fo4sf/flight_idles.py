"""Skyrim's flight idle trees for Starfield (docs/spikes/dragon-flight.md, "Why it hovers forever", 2026-12-15).

Starfield's flight AI sends no graph event by name: it performs actions (ActionFlyStart 0003B4E3, ActionFlyStop
0003B4E4, ActionHoverStart 0003B4E5, ActionHoverStop 0003B4E6 - the same FormIDs in Skyrim.esm and Starfield.esm) and
the event comes from the IDLE records under the action (verified, agent M). Skyrim.esm has the dragon's four trees
(FlyStartRootDragon 3B552, FlyStopRootDragon 3B554, HoverStartRootDragon 3B556, HoverStopRootDragon 3B558);
Starfield.esm has no IDLE under any of the four (checked 2026-12-15), so every flight action on a converted dragon
found nothing: ActionHoverStart falls back to setting the hover state itself, ActionHoverStop has no fallback, and the
dragon hovered forever.

Starfield's IDLE has Skyrim's layout (EDID, CTDA 32 bytes, DNAM the graph, ENAM the event, ANAM parent + previous
sibling, FNAM flags; vanilla Creature_Flying_Resurrect read 2026-12-15) and keeps Skyrim's condition indices (agent M,
verified for GetFlyingState 633, GetIsFlying 594, GetIsInjured 645, crash / hasty land requests 646 / 647).

What each action expects back is Starfield's code (agent M, decompiled): ActionHoverStart -> the graph hovers
(FlightHovering), ActionHoverStop -> it cruises (FlightCruising), ActionFlyStart -> by GetFlyingState: 2 cruise, 3 hover,
0 / 5 take off; ActionFlyStop -> it lands. state_events() sorts Skyrim's idle events that way; the converter gives the
graph a switch for the states it has (flight_graph) and writes only the idles whose events that graph handles.
"""
import struct
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

ACTIONS = {"ActionFlyStart": 0x3B4E3, "ActionFlyStop": 0x3B4E4, "ActionHoverStart": 0x3B4E5,
           "ActionHoverStop": 0x3B4E6}
GET_FLYING_STATE = 633
# condition functions whose index Starfield keeps (verified, agent M; 2026-12-19 from Starfield.exe's condition table
# FUN_1400bfd90: GetFlyingState 0x1279, GetIsHastyLandRequest 0x1287 = 0x1000 + index); an idle needing another is
# left out unless settle() works the condition out
KNOWN_CONDITIONS = {GET_FLYING_STATE, 594, 645, 646, 647}
# conditions on a Skyrim form or a function Starfield lacks, whose value for a converted creature is known offline
# (settle): GetIsID 72 and IsInList 372 keep their index in Starfield (0x1048, 0x1174, verified 2026-12-19) but name
# Skyrim forms the converter does not bring over; Skyrim's IsFurnitureAnimType 613 is not in Starfield.exe (its 613 is
# IsPlayerRadioOn, verified 2026-12-19)
GET_IS_ID, IS_IN_LIST, IS_FURNITURE_ANIM_TYPE = 72, 372, 613
_OPS = {0: lambda a, b: a == b, 1: lambda a, b: a != b, 2: lambda a, b: a > b, 3: lambda a, b: a >= b,
        4: lambda a, b: a < b, 5: lambda a, b: a <= b}
FLY_STATE = {2: "flight", 3: "hover"}            # GetFlyingState value -> the state an ActionFlyStart idle asks for
ACTION_STATE = {"ActionHoverStart": "hover", "ActionHoverStop": "flight"}


@dataclass
class Idle:
    fid: int
    edid: str
    event: str
    conditions: List[bytes]
    parent: int                     # the parent idle's FormID, or the action's for a root
    action: str                     # the action whose tree it is in
    graph: str = ""                 # DNAM, the behaviour graph it names (Skyrim leaves it empty on some children)
    children: List["Idle"] = field(default_factory=list)


def _sub(subs, sig) -> List[bytes]:
    return [bytes(d) for s, d in subs if s == sig]


def _text(subs, sig) -> str:
    v = _sub(subs, sig)
    return v[0].split(b"\0", 1)[0].decode("latin-1") if v else ""


def condition_function(ctda: bytes) -> int:
    return struct.unpack_from("<H", ctda, 8)[0]


def condition_value(ctda: bytes) -> float:
    return struct.unpack_from("<f", ctda, 4)[0]


def condition_param(ctda: bytes) -> int:
    return struct.unpack_from("<I", ctda, 12)[0]


def settle(ctda: bytes, lists: Dict[int, Iterable[int]] = None, own: Iterable[int] = ()) -> Optional[bool]:
    """The condition's result for a converted creature when it is known offline, else None. The creature is built
    from a race, so it is none of Skyrim's own forms except `own` (its Skyrim NPC / race FormIDs, if any); no Skyrim
    form a condition names is converted with it, and no furniture is:
      GetIsID(Skyrim form) -> 1 only for `own` (the dragon perches test perch furniture: 0);
      IsInList(Skyrim FLST) -> 1 only when `own` meets the list (lists: {FLST FormID: member FormIDs}; Skyrim's
        DragonAlwaysCombatLandsList holds quest dragons only: 0);
      IsFurnitureAnimType -> 0 (in no furniture; Starfield has no such function).
    A condition using a global for its value (flag 0x04) is not settled."""
    if ctda[0] & 0x04:
        return None
    f, param, own = condition_function(ctda), condition_param(ctda), set(own)
    if f == GET_IS_ID:
        v = 1.0 if param in own else 0.0
    elif f == IS_IN_LIST and lists is not None and param in lists:
        v = 1.0 if own & set(lists[param]) else 0.0
    elif f == IS_FURNITURE_ANIM_TYPE:
        v = 0.0
    else:
        return None
    op = _OPS.get(ctda[0] >> 5)
    return None if op is None else op(v, condition_value(ctda))


def resolve(conditions: Sequence[bytes], lists=None, own=()) -> Tuple[Optional[bool], List[bytes]]:
    """(result, conditions to write): False when the settled conditions make the idle never play, else None with the
    conditions left to test in game (the settled-true OR groups dropped). Bethesda's order: an OR flag (0x01) joins a
    condition to the next, OR groups are ANDed."""
    groups, cur = [], []
    for c in conditions:
        cur.append(c)
        if not c[0] & 0x01:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    keep: List[bytes] = []
    for g in groups:
        vals = [settle(c, lists, own) for c in g]
        if any(v is True for v in vals):
            continue
        if all(v is False for v in vals):
            return False, []
        rest = [c for c, v in zip(g, vals) if v is None]
        if rest:
            rest[-1] = bytes([rest[-1][0] & ~0x01]) + rest[-1][1:]
        keep += rest
    return None, keep


def read_trees(idle_records: Iterable[Tuple]) -> List[Idle]:
    """The idle trees under ACTIONS, roots in record order, each idle's children in their sibling order (ANAM's
    previous-sibling links). idle_records: (type, header, subs, FormID) of Skyrim.esm's IDLEs."""
    recs = {}
    for _t, _h, subs, fid in idle_records:
        anam = _sub(subs, b"ANAM")
        parent, prev = struct.unpack_from("<II", anam[0]) if anam and len(anam[0]) >= 8 else (0, 0)
        recs[fid] = (subs, parent, prev)
    by_action = {v: k for k, v in ACTIONS.items()}

    def ordered(fids):
        prev_of = {f: recs[f][2] for f in fids}
        out, have = [], set(fids)
        start = [f for f in fids if prev_of[f] not in have]
        nxt = {prev_of[f]: f for f in fids if prev_of[f] in have}
        for s in start:
            f = s
            while f is not None and f not in out:
                out.append(f)
                f = nxt.get(f)
        return out + [f for f in fids if f not in out]

    kids: Dict[int, List[int]] = {}
    for f, (_s, parent, _p) in recs.items():
        kids.setdefault(parent, []).append(f)

    def make(f, action):
        subs, parent, _p = recs[f]
        node = Idle(f, _text(subs, b"EDID"), _text(subs, b"ENAM"), _sub(subs, b"CTDA"), parent, action,
                    _text(subs, b"DNAM"))
        node.children = [make(c, action) for c in ordered(kids.get(f, []))]
        return node
    roots = []
    for afid, action in by_action.items():
        roots += [make(f, action) for f in ordered(kids.get(afid, []))]
    return roots


def for_folder(roots: Sequence[Idle], folder: str) -> List[Idle]:
    """The trees whose root names a behaviour graph in `folder` (a Skyrim actor folder, "actors\\dragon\\"): Skyrim
    files a creature's flight idles under its own graph (FlyStartRootDragon: Actors\\Dragon\\Behaviors\\
    DragonBehavior.hkx)."""
    f = folder.lower().replace("/", "\\").rstrip("\\") + "\\"
    return [r for r in roots if r.graph.lower().replace("/", "\\").startswith(f)]


def walk(roots: Sequence[Idle]):
    for r in roots:
        yield r
        yield from walk(r.children)


def asked_state(idle: Idle) -> Optional[str]:
    """The flight state the AI expects after it plays this idle: the action's (hover / flight), or for ActionFlyStart
    the GetFlyingState == value its conditions test; None for take-off and landing (states not built yet)."""
    if idle.action in ACTION_STATE:
        return ACTION_STATE[idle.action]
    if idle.action == "ActionFlyStart":
        for c in idle.conditions:
            if condition_function(c) == GET_FLYING_STATE and (c[0] >> 5) == 0:     # == value
                return FLY_STATE.get(int(condition_value(c)))
    return None


def state_events(roots: Sequence[Idle]) -> Dict[str, List[str]]:
    """{"hover": [events], "flight": [events]}: the idle events that ask for each state, in tree order."""
    out: Dict[str, List[str]] = {"hover": [], "flight": []}
    for i in walk(roots):
        s = asked_state(i)
        if i.event and s in out and i.event not in out[s]:
            out[s].append(i.event)
    return out


def records(roots: Sequence[Idle], handled: Iterable[str], graph_path: str, header: bytes, first_fid: int,
            prefix: str, master_actions: Dict[str, int] = None, lists: Dict[int, Iterable[int]] = None,
            own: Iterable[int] = ()) -> Tuple[List[Tuple], List[str]]:
    """([(b"IDLE", header, subs, FormID)], [notes]): the idles whose event the graph handles, and their ancestors (the
    event-less group nodes), as Starfield IDLEs: EDID prefix + Skyrim's, the CTDAs as they are, DNAM graph_path,
    ENAM the event, ANAM (new parent or the action, previous kept sibling), FNAM 0. FormIDs first_fid upwards in tree
    order. Conditions settle() works out are dropped when true; an idle they make false is left out (noted), and so is
    one whose remaining conditions use a function Starfield may not keep."""
    handled = set(handled)
    master_actions = master_actions or ACTIONS
    notes: List[str] = []

    conds: Dict[int, List[bytes]] = {}

    def keep(i: Idle) -> bool:
        never, rest = resolve(i.conditions, lists, own)
        conds[i.fid] = rest
        if never is False:
            if i.event in handled or any(keep(c) for c in i.children):
                notes.append(f"{i.edid}: never true for the converted creature (settled offline), left out")
            return False
        bad = [condition_function(c) for c in rest if condition_function(c) not in KNOWN_CONDITIONS]
        if bad:
            if i.event in handled or any(keep(c) for c in i.children):
                notes.append(f"{i.edid}: conditions {bad} not known in Starfield, left out")
            return False
        return i.event in handled or any(keep(c) for c in i.children)

    out: List[Tuple] = []
    nxt = [first_fid]

    def emit(nodes: Sequence[Idle], parent_fid: int):
        prev = 0
        for i in nodes:
            if not keep(i):
                continue
            fid = nxt[0]
            nxt[0] += 1
            subs = [(b"EDID", (prefix + i.edid).encode("latin-1") + b"\0")]
            subs += [(b"CTDA", c) for c in conds[i.fid]]
            subs += [(b"DNAM", graph_path.encode("latin-1") + b"\0")]
            if i.event:
                subs.append((b"ENAM", i.event.encode("latin-1") + b"\0"))
            subs += [(b"ANAM", struct.pack("<II", parent_fid, prev)), (b"FNAM", b"\0")]
            out.append((b"IDLE", header, subs, fid))
            prev = fid
            emit(i.children, fid)
    by_action: Dict[str, List[Idle]] = {}
    for r in roots:
        by_action.setdefault(r.action, []).append(r)
    for action, nodes in by_action.items():
        emit(nodes, master_actions[action])
    return out, list(dict.fromkeys(notes))
