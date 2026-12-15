"""Creature profiles worked out from Skyrim's own data, with no per-creature setup (docs/npc/creatures.md, "Automatic
profiles"; owner, 2026-12-14: "ideally I want an auto converter like TES4 project does").

A hand-made profile says three things: which Starfield template the creature goes on, which Skyrim clip plays each of
the template's descriptors, and how its NPC behaves. Skyrim already holds all three:

* **clip roles.** A creature's behaviour graph plays each clip from a named state that events lead to
  (attackStart_Attack1, cannedTurnLeft90, staggerStart ...). `clip_uses` walks the graphs from the creature's root
  behaviour, through behaviour references, and `role_of` turns name + states + events into one role ("walk_forward",
  "turn_left_90", "attack"). File names are not trusted on their own: the bear's GetUpRight plays GetUpL.hkx mirrored.
* **body plan.** `feet` counts the limbs that reach the ground in the creature's standing idle (not in the skeleton's
  rest pose: the bear's stands upright there); the RACE record says whether it walks, swims or flies. `choose_template` picks the template from those.
* **behaviour.** The NPCs' AIDT and the factions say whether it is a predator, prey or neither.

SLOTS is the only table per template: descriptor -> roles in order of preference. `make_profile` fills every slot,
pairs mirrored clips with their left counterpart and reports what it could not find, so a fix here is a fix for every
creature on that template.
"""
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

LOOPING = 1                          # hkbClipGenerator mode


@dataclass(frozen=True)
class Use:
    """One way a graph plays a clip."""
    name: str                        # the clip generator's name
    clip: str                        # the animation's file stem, lower case
    mirror: bool
    loop: bool
    speed: float
    states: Tuple[str, ...]          # "Machine:State" from the root down
    events: Tuple[str, ...]          # the events that enter the nearest state that has any


def _stem(path: str) -> str:
    s = (path or "").replace("/", "\\").rsplit("\\", 1)[-1].lower()
    return s[:-4] if s.endswith(".hkx") else s


def clip_uses(graphs: Dict[str, Dict], root: str) -> List[Use]:
    """Every clip the graph `root` plays. graphs: {behaviour file stem, lower case: skyrimbehavior.read(...)}; a
    reference to a graph that is not there is skipped."""
    out, seen_use = [], set()

    def walk(g, o, states, events, seen):
        nodes, names = g["nodes"], g["events"]
        n = nodes.get(o)
        if n is None or (id(g), o) in seen:
            return
        seen = seen | {(id(g), o)}
        c = n["class"]
        if c == "hkbClipGenerator":
            u = Use(n.get("name") or "", _stem(n.get("animation")), bool(n.get("mirror")), n.get("mode") == LOOPING,
                    round(float(n.get("speed", 1.0)), 3), tuple(states), tuple(sorted(events)))
            if u not in seen_use:
                seen_use.add(u)
                out.append(u)
            return
        if c == "hkbBehaviorReferenceGenerator":
            ref = graphs.get(_stem(n.get("behavior")))
            if ref is not None:
                walk(ref, ref["root"], states, events, seen)
            return
        if c == "hkbStateMachine":
            into: Dict[int, set] = {}
            for arr in [n.get("wildcard")] + [nodes[s].get("transitions") for s in n["states"] if s in nodes]:
                for t in (nodes.get(arr, {}).get("transitions") or []):
                    if 0 <= t["event"] < len(names):
                        into.setdefault(t["to_state"], set()).add(names[t["event"]])
            for s in n["states"]:
                if s in nodes:
                    st = nodes[s]
                    walk(g, st.get("generator"), states + [f"{n.get('name')}:{st.get('name')}"],
                         into.get(st.get("state_id")) or events, seen)
            return
        for k in n["children"]:
            walk(g, k, states, events, seen)
    g = graphs.get(_stem(root))
    if g is not None:
        walk(g, g["root"], [], set(), frozenset())
    return out


# Graph events Starfield's flight code reacts to: its animation-event handlers set the actor's flight state on them
# (docs/spikes/dragon-flight.md, "What puts an actor into flight", verified in Starfield.exe 1.16.244: FlightTakeOff
# 1, FlightCruising 2, FlightHovering 3, FlightLanding 4, FlightPerching 5, FlightAction 6).
FLIGHT_STATE_EVENTS = ("FlightTakeOff", "FlightCruising", "FlightHovering", "FlightLanding", "FlightPerching",
                       "FlightAction")


def state_entry_events(graphs: Dict[str, Dict], keep: Sequence[str] = FLIGHT_STATE_EVENTS
                       ) -> Tuple[Dict[str, str], Dict[str, List[str]]]:
    """({clip stem, lower case: event}, {clip stem: [events]} for clips left out): the events of `keep` that a Skyrim
    graph sends when a state is entered (the state's enter notify events; Skyrim's dragon announces ST_Flight with
    FlightCruising, ST_Hover with FlightHovering ...), given to every clip that state plays. A Starfield graph has no
    enter events on states, but a clip's descriptor can carry them at frame 0, so the converted clip announces the state
    instead. The innermost announcing state wins; a clip announced as two different states is left out."""
    want = {k.lower(): k for k in keep}
    found: Dict[str, set] = {}

    def walk(g, o, current, seen):
        nodes, names = g["nodes"], g["events"]
        n = nodes.get(o)
        if n is None or (id(g), o) in seen:
            return
        seen = seen | {(id(g), o)}
        c = n["class"]
        if c == "hkbClipGenerator":
            if current:
                found.setdefault(_stem(n.get("animation")), set()).add(current)
            return
        if c == "hkbBehaviorReferenceGenerator":
            ref = graphs.get(_stem(n.get("behavior")))
            if ref is not None:
                walk(ref, ref["root"], current, seen)
            return
        if c == "hkbStateMachineStateInfo":
            arr = nodes.get(n.get("enter_events"), {}).get("events") or []
            mine = [want[names[e["event"]].lower()] for e in arr
                    if 0 <= e["event"] < len(names) and names[e["event"]].lower() in want]
            walk(g, n.get("generator"), mine[0] if mine else current, seen)
            return
        for k in n["children"]:
            if nodes.get(k, {}).get("class") not in ("hkbStateMachineEventPropertyArray",
                                                      "hkbStateMachineTransitionInfoArray"):
                walk(g, k, current, seen)
    for g in graphs.values():
        walk(g, g["root"], None, frozenset())
    one = {c: next(iter(e)) for c, e in found.items() if len(e) == 1}
    return one, {c: sorted(e) for c, e in found.items() if len(e) > 1}


# ---- roles --------------------------------------------------------------------------------------------------------

# words that Skyrim's file names run together ("1hmfastforwardleft", "mtwalkbackwardl"); longest first
VOCAB = sorted("""walk run trot tort jog sprint canter gallop fast slow short forward backward back strafe left right turn
canned looping loop flee idle combat non attack power bash block equip unequip stagger recoil death getup start stop
enter exit large medium small standing warning aggro swim mt h2h hm hw magic mag bow default ranged""".split(),
               key=len, reverse=True)
_RUN = re.compile("|".join(VOCAB))


def _split(token: str) -> List[str]:
    """A run-together token as its vocabulary words, or the token itself when something is left over that is not a
    side letter or a number."""
    out, i = [], 0
    while i < len(token):
        m = _RUN.match(token, i)
        if m:
            out.append(m.group(0))
            i = m.end()
        elif token[i:] in ("l", "r"):
            out.append(token[i:])
            i += 1
        elif out and out[-1] == "strafe" and token[i] == "w":       # the chaurus: StrafeWLeft
            i += 1
        else:
            return [token]
    return out


def _words(s: str) -> str:
    """Lower case words split at case changes, digits, punctuation and vocabulary: TurnCannedL180Flee -> turn canned l
    180 flee, mtrunforwardleft -> mt run forward left."""
    s = re.sub(r"\.hkx", "", s, flags=re.I)
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    s = re.sub(r"([A-Za-z])(\d)", r"\1 \2", s)
    s = re.sub(r"(\d)([A-Za-z])", r"\1 \2", s)
    words = re.sub(r"[^a-z0-9]+", " ", s.lower()).split()
    out = " ".join(w for t in words for w in _split(t))
    return re.sub(r"\bh 2 h\b|\bh 2 hm?\b", "h2h", out).replace("tort", "trot")


def _side(words: Sequence[str]) -> Optional[str]:
    for w in words:
        if w in ("l", "left", "lt", "ccw"):
            return "left"
        if w in ("r", "right", "rt", "cw"):
            return "right"
    return None


GAITS = (("sprint", "sprint"), ("gallop", "run"), ("run", "run"), ("canter", "trot"), ("trot", "trot"),
         ("jog", "trot"), ("walk", "walk"))


# what a creature can do beyond moving, biting and dying: no template slot takes these yet, the report lists them
ABILITIES = (("speech", r"\b(phoneme|lip|mouth|snarl|face)\b"), ("magic", r"\b(mag|magic|mlh|mrh|mdh|con\w*|ff\w*|cast\w*|"
             r"summon|dispel|ward|shout|scream|spray|fire ?forget\w*)\b"),
             ("block", r"\b(block|bash)\b"), ("weapon", r"\b(equip|unequip|bow|bolt|crossbow)\b"),
             ("ambush", r"\b(ambush\w*|trap|pod|coffin|port|statue\w*|initialize)\b"),
             ("flight", r"\b(flight|glide|feather\w*|hover\w*|flap\w*|perch\w*|levitate|dive)\b"))


def role_of(u: Use) -> Tuple[str, Dict]:
    """(role, {"attack": event, "flee": ..., "side": ...}) of one use. "" = a clip no template asks for (paired kill
    moves, jumps, furniture), with its reason under "skip"."""
    name = _words(u.name)
    clip = _words(u.clip)
    here = name.split()
    state = _words(u.states[-1].split(":", 1)[-1]) if u.states else ""
    path = " ".join(_words(s.split(":", 1)[-1]) for s in u.states)
    events = [e.lower() for e in u.events]
    text = f"{name} {path}"
    if clip.startswith("paired") or "paired" in path or "killmove" in clip.replace(" ", ""):
        return "", {"skip": "paired"}
    if any(w in text for w in ("furniture", "ambush", "mount", "ragdoll")) and "get" not in name:
        # an idle played while ragdolled / under a rider still counts where the same clip is reached normally
        if not re.search(r"mount behavior|root state|default state", path) or "furniture" in text:
            return "", {"skip": "furniture / ragdoll"}
    if "reversal" in (u.name + u.clip).lower():          # the sabre cat's turn about at a run: it ends going back
        return "", {"skip": "reversal"}
    if re.search(r"\bget ?up\b", name) or re.search(r"\bget ?up\b", clip):
        side = _side([w for w in here if w not in ("get", "up")])
        return ("getup_" + side if side else "getup"), {}
    if re.search(r"\bdeath\b|\bdying\b|\bdie\b", text) or any(e.startswith("death") for e in events):
        side = _side(here) or _side(state.split())
        return "death", {"side": side}
    if any(w in text.split() for w in ("swim", "swimming")):
        return ("swim_forward" if "forward" in name or "idle" not in name else "swim_idle"), {}
    if any(w in text.split() for w in ("jump", "land", "landing", "fall", "takeoff")):
        return "", {"skip": "jump / fall"}
    if re.search(r"spit|release|\bcast|web|breath|shoot|spray", name + " " + clip) and \
            re.search(r"attack|spit", name + " " + clip) and "idle" not in clip:
        return "attack_ranged", {}
    atk = [e for e in u.events if e.lower().startswith("attackstart")]
    if atk or re.search(r"\battack\b", name):
        words = set(name.split()) | set(_words(" ".join(atk)).split()) if len(atk) == 1 else set(name.split())
        power = "power" in words
        return ("attack_power" if power else "attack"), {
            "attack": atk[0].split("_", 1)[-1] if len(atk) == 1 else u.name, "side": _side(name.split()),
            "moving": "forward" in words, "words": sorted(words)}
    if "stagger" in text or any(e.startswith("stagger") for e in events):
        size = "large" if "large" in name or "large" in clip else "medium" if "medium" in name else "small"
        return ("stagger_forward" if "forward" in name.split() else "stagger_back_" + size), {}
    if "recoil" in text:
        return "recoil", {}
    ability = next((k for k, rx in ABILITIES if re.search(rx, text) or re.search(rx, clip)), None)
    if ability:
        return "", {"skip": ability}
    if "bleedout" in text.replace(" ", ""):
        return "", {"skip": "bleedout"}
    if "aggro" in text or "warning" in name:
        return "warn", {}
    if not re.search(r"\bturn|\bidles?\b", name) and not any(w in name.split() for w, _g in GAITS) \
            and (re.search(r"\bturn|\bidles?\b", clip) or any(w in clip.split() for w, _g in GAITS)):
        # a terse generator name (the werewolf's "BackwardLeftSlow" plays WW_WalkBackwardLeft): the file says the gait
        here = [w for w in clip.split() if w != "ww"]
        name = " ".join(here)
    turn = re.search(r"\bturn", name)
    gait = None if "idle" in clip else next((g for w, g in GAITS if w in name.split()), None)
    if gait is None and not turn and "idle" not in clip and {"forward", "backward", "left", "right", "strafe"} & set(here) \
            and not {"start", "stop", "enter", "exit"} & set(here):
        gait = "run" if "fast" in here else "walk"       # a direction with no gait word: MTFastForwardLeft, LeftSlow
        if not {"forward", "backward", "back"} & set(here):
            return f"{gait}_strafe_{_side(here)}", {}
    if turn and gait is None:
        side = _side(here)
        deg = next((int(w) for w in here if w in ("45", "90", "135", "180")), None)
        if side and deg and not u.loop:
            return f"turn_{side}_{deg}" + ("_flee" if "flee" in text.split() and "flee" in name else ""), {}
        if side:
            return f"turn_{side}_loop", {}
        return "", {"skip": "turn without a side"}
    if gait:
        w = [x for x in here if x not in ("walk", "run", "trot", "jog", "sprint", "canter", "gallop", "fast", "slow")]
        if any(x in w for x in ("start", "stop", "end", "begin", "exit", "enter")):
            return "", {"skip": "start / stop"}
        if "forward" in w or "f" in w or "fwd" in w:
            side = _side(w)
            return f"{gait}_forward" + (f"_{side}" if side else ""), {}
        if any(x in w for x in ("backward", "back", "backwards", "b", "bwd")):
            side = _side(w)
            return f"{gait}_backward" + (f"_{side}" if side else ""), {}
        side = _side(w)
        return (f"{gait}_strafe_{side}" if side else f"{gait}_forward"), {}
    if re.search(r"\bidles?\b", text) or re.search(r"\bidles?\b", clip):
        combat = ("combat" in name.split() or "combat" in clip.split()
                  or ("combat" in path and "non combat" not in path))
        main = re.search(r"\bmt idle\b|\bmain idle\b|\bcombat idle\b|^idle$|\bdefault idle\b|^mtidle$", name) \
            or re.search(r"^mt idle$|^combat idle$|^idle$|^mt idle \w+$|^idle combat$", clip)
        if main and u.loop:
            return ("idle_combat" if combat else "idle"), {}
        return ("flavor_combat" if combat else "flavor"), {}
    return "", {"skip": "no rule"}


def turns_enough(role: str, yaw: float) -> bool:
    """Whether a clip's root turn (degrees, left +) does what its turn role says: the right way, and at least half of
    its angle (the bear's TurnCannedL90 turns 0.1 degrees: its looping turn does the turning)."""
    m = re.match(r"turn_(left|right)_(\d+|loop)", role)
    if not m:
        return True
    want = 20 if m.group(2) == "loop" else int(m.group(2)) / 2
    return (yaw if m.group(1) == "left" else -yaw) >= want


def roles(uses: Sequence[Use], have=None, yaw: Optional[Dict[str, float]] = None
          ) -> Tuple[Dict[str, List[Dict]], List[Use]]:
    """({role: [{"clip", "mirror", "name", ...}] best first}, [uses without a role]). have(stem) -> whether the
    creature has the clip's file; yaw {clip: degrees its root turns}, when known, drops turns that do not turn. Best: played at its own speed (|speed - 1| small, no Fast / Slow variant), not
    mirrored; one entry per (clip, mirror)."""
    out: Dict[str, Dict] = {}
    lost = []
    for k, u in enumerate(uses):
        if not u.clip or (have is not None and not have(u.clip)):
            continue
        role, extra = role_of(u)
        if not role:
            if extra.get("skip") == "no rule":
                lost.append(u)
            continue
        if yaw is not None and not turns_enough(role, yaw.get(u.clip, 0.0) * (-1 if u.mirror else 1)):
            continue
        variant = 1 if re.search(r"fast|slow|short", u.name.lower()) else 0
        rank = (u.mirror, variant, abs(u.speed - 1.0), k)
        e = dict(extra, clip=u.clip, mirror=u.mirror, name=u.name, speed=u.speed, rank=rank)
        key = (u.clip, u.mirror, e.get("attack"), e.get("side"))
        old = out.setdefault(role, {}).get(key)
        if old is None or rank < old["rank"]:
            out[role][key] = e
    return {r: sorted(v.values(), key=lambda e: e["rank"]) for r, v in out.items()}, lost


# ---- slots: which roles play a template's descriptors --------------------------------------------------------------
# Each entry: (descriptor, choices in order). A choice is a role, a role with "#n" (its n-th clip: attack#1 the second
# attack), "@left" / "@right" (its clips of that side) or "!moving" / "!standing" (power attacks that lunge or not).
def _both(slot: str, role: str, *more: str) -> List[Tuple[str, Tuple[str, ...]]]:
    return [(slot.format(s), tuple(r.format(s) for r in (role,) + more)) for s in ("left", "right")]


_TURNS = [e for pre in ("relaxed_", "ready_") for d, deg in ((30, 90), (90, 90), (180, 180))
          for e in _both(pre + "turninplace_{}" + str(d), "turn_{}_" + str(deg),
                         *(("turn_{}_loop", "turn_{}_180") if deg == 90 else ("turn_{}_90", "turn_{}_loop")))]
_STAND = ("idle", "idle_combat")
SLOTS: Dict[str, List[Tuple[str, Tuple[str, ...]]]] = {
    "critter": [
        ("idle", _STAND), ("walkforward", ("walk_forward", "trot_forward", "run_forward")),
        ("walkbackward", ("walk_backward",)), ("jogforward", ("run_forward", "trot_forward", "walk_forward")),
        ("runforward", ("run_forward", "trot_forward", "walk_forward")),
        *_both("turninplace_{}30", "turn_{}_90", "turn_{}_loop"),
        *_both("turninplace_{}90", "turn_{}_90", "turn_{}_loop"),
        *_both("turninplace_{}180", "turn_{}_180", "turn_{}_90", "turn_{}_loop"),
        *_both("rundeparture_{}180", "turn_{}_180_flee", "turn_{}_180", "turn_{}_90", "turn_{}_loop"),
        ("warn", ("warn",)), ("idle_flavor01", ("flavor#0",)), ("idle_flavor02", ("flavor#1", "flavor#0")),
        ("idle_flavor03", ("flavor#2", "flavor#0")), ("idle_flavor04", ("flavor#3", "flavor#1", "flavor#0")),
        ("getup_front", ("getup_left", "getup_right", "getup")), ("getup_back", ("getup_left", "getup_right", "getup")),
        ("staggerbackwardmedium", ("stagger_back_medium", "stagger_back_small", "stagger_back_large")),
        ("staggerbackwardsmall", ("stagger_back_small", "stagger_back_medium")),
        ("staggerforwardlarge", ("stagger_forward",)), ("staggerforwardsmall", ("stagger_forward",)),
        ("meleeattack01", ("attack",)), ("meleeattack02", ("attack#1", "attack")),
        ("meleeattack03", ("attack#2", "attack")), ("meleeattackpower01", ("attack_power", "attack")),
        *[(d, ("death",)) for d in ("death_backward01", "death_forward01", "death_left01", "death_moving_forward01")],
        ("death_right01", ("death@right", "death")),
    ],
    # the wolf's verified map (creature_profile.TEMPLATE_CLIPS), as roles
    "quadrupeda": [
        ("idle", _STAND), ("relaxed_idle", _STAND), ("relaxed_idle_pose", _STAND),
        ("ready_idle", ("idle_combat", "idle")), ("ready_idle_pose", ("idle_combat", "idle")),
        ("walkforward", ("walk_forward", "trot_forward", "run_forward")),
        ("walkbackward", ("walk_backward",)),
        ("jogforward", ("trot_forward", "run_forward", "walk_forward")),
        ("runforward", ("run_forward", "trot_forward", "walk_forward")),
        ("sprint", ("sprint_forward", "run_forward", "trot_forward", "walk_forward")),
        *_both("walkforward_turn{}", "walk_forward_{}", "walk_forward"),
        *_both("walkforward_turn{}tight", "walk_forward_{}", "walk_forward"),
        *_TURNS,
        *_both("rundeparture_{}180", "turn_{}_180_flee", "turn_{}_180", "turn_{}_90", "turn_{}_loop"),
        *[(d, ("death",)) for d in ("death_backward01", "death_backward02", "death_backward03", "death_forward01",
                                    "death_left01", "death_moving_forward01", "death_runningforward01")],
        ("death_right01", ("death@right", "death")),
        ("staggerbackwardlarge", ("stagger_back_large", "stagger_back_medium", "stagger_back_small")),
        ("staggerbackwardmedium", ("stagger_back_medium", "stagger_back_small", "stagger_back_large")),
        ("staggerbackwardsmall", ("stagger_back_small", "stagger_back_medium", "stagger_back_large")),
        ("staggerforward", ("stagger_forward",)), ("recoil01", ("recoil",)), ("recoil02", ("recoil",)),
        ("flinch_head01", ("recoil", "idle")), ("flinch_torso01", ("recoil", "idle")),
        ("getup_left", ("getup_left", "getup", "getup_right")), ("getup_right", ("getup_right", "getup", "getup_left")),
        ("threat_intimidate01", ("warn", "flavor_combat")), ("threat_assess01", ("warn#1", "warn", "flavor_combat")),
        ("relaxed_idle_flavor01", ("flavor#0",)), ("relaxed_idle_flavor02", ("flavor#1",)),
        ("relaxed_idle_flavor03", ("flavor#2",)), ("relaxed_idle_flavor04", ("flavor#3",)),
        ("ready_idle_taunt01", ("flavor_combat",)),
        ("meleeattack_bite01", ("attack",)), ("meleeattack_bite02", ("attack#1", "attack")),
        ("meleeattack_claw01", ("attack#2", "attack")), ("meleeattack_claw02", ("attack#3", "attack#1", "attack")),
        ("meleeattack_head01", ("attack",)), ("meleeattack_head02", ("attack#1", "attack")),
        ("meleeattack_tail01", ("attack#1", "attack")), ("meleeattack_tail02", ("attack",)),
        ("firesingle_mouth1", ("attack_ranged",)), ("firesingle_mouth2", ("attack_ranged",)),
        *_both("meleeattack_{}90", "attack@{}", "attack"),
        ("meleeattack_left180", ("attack@left", "attack#1", "attack")),
        ("meleeattack_right180", ("attack@right", "attack#1", "attack")),
        ("meleeattackpower01", ("attack_power!standing", "attack_power", "attack")),
        ("meleeattackpower_bite01", ("attack_power!moving", "attack_power", "attack")),
        ("meleeattackpower_claw01", ("attack_power!standing", "attack_power", "attack")),
        ("meleeattackpower_head01", ("attack_power!standing", "attack_power", "attack")),
        ("meleeattackpower_tail01", ("attack_power!standing", "attack_power", "attack")),
    ],
}
# without these the creature slides, stands in its reference pose or cannot turn: the report calls them out
ESSENTIAL = ("idle", "walkforward", "runforward", "turninplace_left90", "turninplace_right90",
             "relaxed_turninplace_left90", "relaxed_turninplace_right90")
# idles that leave the creature in another pose (sitting, lying) or are one part of a chain would pop in a slot that
# starts and ends standing
_POSED = re.compile(r"\b(sit|sitd|lay|lie|sleep|exit|enter|start|end|in|out|loop|down|set|dig\w*)\b|sit|lay")


def _natural(s: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s.lower())]


def prepare(found: Dict[str, List[Dict]]) -> Dict[str, List[Dict]]:
    """The roles with attacks and flavour idles put in the order the slots count in: attacks of no side first, plain
    before mirrored, in their own numbering (Attack1, Attack2); flavour idles that start and end standing, without
    the clips another role already plays."""
    out = {r: list(v) for r, v in found.items()}
    for r in ("attack", "attack_power"):
        if r in out:
            out[r] = sorted(out[r], key=lambda e: (e["mirror"], e.get("side") is not None, _natural(e["clip"])))
    used = {e["clip"] for r, v in found.items() if not r.startswith("flavor") for e in v}
    for r in ("flavor", "flavor_combat"):
        if r in out:
            keep, seen = [], set()
            for e in sorted(out[r], key=lambda e: (e["mirror"], _natural(e["clip"]))):
                if e["clip"] in used or e["clip"] in seen or e["mirror"] or _POSED.search(_words(e["clip"])):
                    continue
                seen.add(e["clip"])
                keep.append(e)
            out[r] = keep
    return out


def pick(found: Dict[str, List[Dict]], choice: str) -> List[Dict]:
    """The entries of one SLOTS choice, best first."""
    m = re.fullmatch(r"([a-z_0-9]+?)(?:#(\d+))?(?:@(left|right))?(?:!(moving|standing))?", choice)
    es = found.get(m.group(1), [])
    if m.group(3):
        es = [e for e in es if e.get("side") == m.group(3)]
    if m.group(4):
        es = [e for e in es if bool(e.get("moving")) == (m.group(4) == "moving")]
    if m.group(2):
        es = es[int(m.group(2)):int(m.group(2)) + 1]
    return es


def fill_slots(template: str, found: Dict[str, List[Dict]]) -> Dict:
    """{"clips": [(descriptor, clip)], "mirrored": [(descriptor, descriptor whose clip it mirrors)], "from": {...},
    "missing": [...]}: every slot of the template from the creature's roles. A mirrored clip needs a descriptor that
    plays it unmirrored (the build mirrors that one); without one the next choice is tried."""
    found = prepare(found)
    clips: Dict[str, str] = {}
    mirrored, why, missing, late = [], {}, [], []
    for slot, choices in SLOTS[template]:
        hit = next((((c, e)) for c in choices for e in pick(found, c)), None)
        if hit is None:
            missing.append(slot)
        elif hit[1]["mirror"]:
            late.append((slot, choices))
        else:
            clips[slot], why[slot] = hit[1]["clip"], hit[0]
    by_clip: Dict[str, str] = {}
    for slot, clip in clips.items():
        by_clip.setdefault(clip, slot)
    for slot, choices in late:
        for c, e in ((c, e) for c in choices for e in pick(found, c)):
            if not e["mirror"]:
                clips[slot], why[slot] = e["clip"], c
                break
            if e["clip"] in by_clip:
                mirrored.append((slot, by_clip[e["clip"]]))
                why[slot] = c + " (mirrored)"
                break
        else:
            missing.append(slot)
    return {"clips": list(clips.items()), "mirrored": mirrored, "from": why, "missing": missing}


# ---- body plan ------------------------------------------------------------------------------------------------------

GROUND_SHARE = 0.35                  # a limb's tip counts as a foot below this share of the hips' height
RACE_SWIMS, RACE_FLIES, RACE_WALKS, RACE_IMMOBILE = 0x40, 0x80, 0x100, 0x200     # Skyrim RACE DATA flags (@32)


def standing_feet(names: Sequence[str], parents: Sequence[int], poses, com: int) -> List[str]:
    """feet() of the pose that shows the most of them: the mudcrab's idle hides its legs, its walk does not."""
    return max((feet(names, parents, p, com) for p in poses), key=len)


def feet(names: Sequence[str], parents: Sequence[int], points, com: int) -> List[str]:
    """The limbs that reach the ground (points: bone positions of a standing pose), each by the name of its topmost bone: every chain end under the COM
    bone that is low and off the middle line, followed up while everything low below it stays on its side of the body
    (toes join into one foot, legs stay apart because their common bone carries both sides)."""
    n = len(names)
    kids: List[List[int]] = [[] for _ in range(n)]
    under = [False] * n
    for i in range(n):                                # parents precede children
        if parents[i] >= 0:
            kids[parents[i]].append(i)
            under[i] = under[parents[i]] or parents[i] == com
    top = float(points[com][2])
    if top <= 0:
        return []
    off = 0.02 * top
    reach = min(GROUND_SHARE * top, 0.25 + 0.15 * top)       # the netch floats 5 m up, its tentacles end at 1 m
    low = [i for i in range(n) if under[i] and not kids[i] and float(points[i][2]) < reach
           and abs(float(points[i][0])) > off]
    sides: Dict[int, set] = {}
    for i in low:
        s, j = float(points[i][0]) > 0, i
        while j >= 0:
            sides.setdefault(j, set()).add(s)
            j = parents[j]
    limbs = set()
    for i in low:
        j = i
        while parents[j] not in (-1, com) and len(sides[parents[j]]) == 1 and abs(float(points[parents[j]][0])) > off:
            j = parents[j]
        limbs.add(j)
    return [names[j] for j in sorted(limbs)]


def choose_template(legs: int, flags: int, attacks: int, hip_m: float) -> Tuple[str, str]:
    """(template key, reason). The keys of Starfield bases nobody has set up yet (bipeda, hexapoda ...) are returned
    too: the caller reports them instead of building."""
    if flags & RACE_FLIES:
        return ("flyera" if legs >= 2 else "floatera"), f"flies, {legs} legs"
    if flags & RACE_SWIMS and not flags & RACE_WALKS:
        return "swimmera", "swims only"
    if legs == 0:
        return "floatera", "no legs on the ground"
    if attacks == 0 and hip_m < 0.45:
        return "critter", f"small (hips at {hip_m:.2f} m), never attacks"
    if legs <= 3:
        return "bipeda", f"{legs} legs"
    if legs <= 5:
        return "quadrupeda", f"{legs} legs"
    return ("hexapoda" if legs <= 7 else "octopedea"), f"{legs} legs"


# ---- the NPC --------------------------------------------------------------------------------------------------------

ON_SIGHT = 1000                      # an attack radius from here up (Skyrim units, 14 m) is a hunter, not a warning


def temperament(npcs: Sequence[Dict]) -> Tuple[str, Dict[str, int], Optional[List[str]]]:
    """(kind, ai, factions) from Skyrim's NPCs of the race, the typical one first: [{"aggression", "confidence",
    "assistance", "attack_radius"}] (AIDT). The first that sets its own AI counts; one that takes it from its template
    leaves the fields out. Read from Skyrim.esm 2026-12-14: what makes a creature attack is aggression 2 and up (trolls,
    chaurus), or its aggro radius (wolf, bear, sabre cat 1500, skeever 1000; mammoth 375, horker 320, mudcrab 500).
    predator: Starfield's hostile creature (PredatorAFaction + PlayerEnemyFaction, the wolf's). prey (confidence 0-1):
    PreyAFaction. It runs from people only with a radius of its own (deer, elk, hare 1500-2048): without one it is
    tame (cow, chicken, horse). territorial: a short radius. neutral: fights back only. The kind is the profile's
    `wild` (creature_profile.WILD), which holds Starfield's reaction distances."""
    n = next((n for n in npcs if n.get("aggression") is not None), None)
    if n is None:
        return "neutral", {"aggression": 0, "confidence": 2, "assistance": 1}, None
    agg, conf, radius = int(n["aggression"]), int(n["confidence"]), int(n.get("attack_radius") or 0)
    ai = {"aggression": 0, "confidence": conf, "assistance": min(int(n["assistance"]), 2)}
    if agg >= 2 or (conf >= 2 and radius >= ON_SIGHT):
        ai["aggression"] = 1
        return "predator", ai, ["PredatorAFaction", "PlayerEnemyFaction"]
    if conf <= 1:
        return ("prey" if radius else "tame"), ai, ["PreyAFaction"]
    return ("territorial" if radius else "neutral"), ai, None


# ---- the profile ----------------------------------------------------------------------------------------------------

def display_name(race: str) -> str:
    """BearBrownRace -> Bear Brown, DLC2BoarRace -> Boar: the race's EditorID without its DLC prefix and "Race"."""
    s = re.sub(r"^(DLC\d+|dlc\d+|DLC\d+_BF_)", "", race)
    s = re.sub(r"Race", "", s)
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s).strip(" _")
    return (s[:1].upper() + s[1:]).replace("_", " ") or race


def make_profile(info: Dict, slot: int) -> Tuple[Optional[Dict], Dict]:
    """(profile dict for creature_profile.from_dict or None, report) of one creature. info: {"race", "uses", "have"
    (clip stems), "names", "parents", "poses" (bone positions in metres: idle first, walk), "com", "flags", "npcs", "height", "skyrim" {}}."""
    found, lost = roles(info["uses"], have=lambda c: c in info["have"], yaw=info.get("yaw"))
    limbs = standing_feet(info["names"], info["parents"], info["poses"], info["com"])
    hip = float(info["poses"][0][info["com"]][2])
    attacks = len(found.get("attack", [])) + len(found.get("attack_power", []))
    template, reason = choose_template(len(limbs), info["flags"], attacks, hip)
    skipped = Counter(role_of(u)[1].get("skip") for u in {u.clip: u for u in info["uses"]}.values()
                      if not role_of(u)[0])
    kind, ai, factions = temperament(info["npcs"])
    rep = {"race": info["race"], "template": template, "template_reason": reason, "feet": limbs,
           "hips_m": round(hip, 3), "attacks": attacks, "temperament": kind,
           "roles": {r: [e["clip"] + (" (mirrored)" if e["mirror"] else "") for e in v] for r, v in
                     sorted(found.items())},
           "not_converted": {str(k): v for k, v in sorted(skipped.items(), key=lambda x: str(x[0]))},
           "no_rule": sorted({u.clip for u in lost})}
    if template not in SLOTS:
        rep["status"] = f"base {template} is not set up yet"
        return None, rep
    s = fill_slots(template, found)
    rep.update(slots=len(s["clips"]) + len(s["mirrored"]), slots_from=s["from"], slots_missing=s["missing"],
               essential_missing=[m for m in s["missing"] if m in ESSENTIAL])
    if not found.get("idle") and not found.get("idle_combat") or not any(
            found.get(g + "_forward") for g in ("walk", "trot", "run")):
        rep["status"] = "no idle or no way to move found in its graphs"
        return None, rep
    display = display_name(info["race"])
    d = {"name": re.sub(r"[^a-z0-9]", "", display.lower()), "display": display, "template": template,
         "form_slot": slot, "generated": True, "template_clips": False,
         "notes": f"generated from Skyrim's own data (creature_auto): {reason}; {kind}",
         "skyrim": dict(info.get("skyrim") or {}, race=info["race"]),
         "clips": [[a, b] for a, b in s["clips"]], "mirrored": [list(x) for x in s["mirrored"]],
         "turns": {a: (1 if "left" in a else -1) * int(re.search(r"\d+$", a).group(0))
                   for a in s["from"] if re.search(r"turninplace|rundeparture", a)},
         "ai": ai, "wild": kind}
    if factions is not None:
        d["factions"] = factions
    if abs(float(info.get("height", 1.0)) - 1.0) > 0.005:
        d["height"] = round(float(info["height"]), 3)
    if template == "critter":
        head = max(float(p[2]) for p in info["poses"][0])
        d["ragdoll_kg"] = max(0.5, round(16.5 * head ** 3, 1))        # the chicken: 0.5 m tall, 2 kg
    if not found.get("death"):
        side = {"critter": ("backward02", "backward03")}.get(template, ())
        names = [x for x, _c in SLOTS[template] if x.startswith("death_")] + ["death_" + x for x in side]
        d["deaths"] = [[x, -1 if "left" in x else 1 if "right" in x or k % 2 else -1] for k, x in enumerate(names)]
        d["death_lie_m"] = "auto"
        necks = [n for n in info["names"] if "neck" in n.lower()][:3]
        d["death_droop"] = [[n, a] for n, a in zip(necks, (-25.0, -20.0, -15.0))]
    rep["status"] = "ok" if not rep["essential_missing"] else "ok, but: " + ", ".join(rep["essential_missing"])
    return d, rep
