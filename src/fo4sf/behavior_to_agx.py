"""Prototype: translate a Skyrim behaviour graph (skyrimbehavior.read) into a Starfield .agx graph model
(agx_write.write), and report what did and did not carry over.

Mapping (both are nested state machines whose transitions fire on events, with conditions and blend times):
  hkbStateMachine                -> a graph (the file, or NT_STATE_MACHINE_EMBEDDED with a nested <graph>)
  hkbStateMachineStateInfo       -> one node of that graph; its generator decides the node:
     hkbClipGenerator             -> NT_ANIMATION_NODE, TagName = the clip generator's name (hkx_to_af writes the
                                     converted clip's .afx with the same tag, so they match by construction)
     hkbStateMachine              -> nested state machine
     wrappers (hkbModifierGenerator, BSiStateTaggingGenerator, BSIsActive / BSSynchronizedClipGenerator, ...)
                                  -> unwrapped to the generator they hold; the modifiers are reported, not translated
     hkbBlenderGenerator          -> NT_BLEND_TREE_EMBEDDED whose output (node 0) is an NT_BLEND_NODE: variable =
                                     the variable bound to blendParameter, range = the children's weights, one
                                     input per child with a triangle curve (weight 1 at its own parameter, 0 at its
                                     neighbours': the Skyrim blender's linear interpolation)
     hkbManualSelectorGenerator   -> NT_BLEND_TREE_EMBEDDED whose output is an NT_SWITCH_NODE on the variable bound
                                     to selectedGeneratorIndex (Variable Type Variable), one input per choice
     (inside a tree, children are translated the same way: clips, nested machines, nested blends / selectors)
     anything else (pose matching, cyclic blend transitions, ...) -> an empty state, reported
  transitions (per state and wildcard) -> links into the target node: Event (event name), Condition (expression,
     rewritten in the .agx spelling), Blend Time (hkbBlendingTransitionEffect duration @80, 0.2 s when 0 / absent);
     a wildcard transition becomes a link from every other state (no wildcard node is known in .agx)
  start state -> first node, marked <default_state> (the marker verified on vanilla graphs 2026-10-19)
  hkbBehaviorReferenceGenerator -> NT_GRAPH_REF naming the referenced behaviour (QuadrupedBehavior)
  a state machine / blend / selector used from more than one place -> its own graph (file), referenced by name with
     NT_GRAPH_REF where it is used (.agx has no in-file instancing; copying it everywhere blew the dragon graph up
     from 66 to 742 machines). A blend tree can be a whole graph: Player_Melee's root is one.
Airborne states (a Skyrim flight-state event on entry, see AIRBORNE_EVENTS) get Starfield's "Disable Foot IK" flag.
Not translated yet (reported): blend-weight variables that are not bound, modifiers (look-at, foot IK, ragdoll,
timers, expressions), clip triggers (they belong in the clip's .afx), nested-state transitions.
Condition spelling verified on vanilla graphs (2026-10-19): `=`, `!=`, `!greaterthan!`, `!greaterthan!=`,
`!lessthan!`, `!lessthan!=`, `!ampersand!`, `|`, parentheses. Supported hypothesis until a translated graph runs in
game: the event / variable names (Skyrim's are kept; docs/armor/animation-port.md maps them to Starfield's).
"""
import math
import re
from collections import Counter
from typing import Dict, List, Optional

WRAPPERS = {"hkbModifierGenerator": "generator", "BSiStateTaggingGenerator": "default", "BSSynchronizedClipGenerator":
            "clip", "BSOffsetAnimationGenerator": "default"}
TERMINAL = ("hkbClipGenerator", "hkbStateMachine", "hkbBlenderGenerator", "hkbManualSelectorGenerator",
            "hkbBehaviorReferenceGenerator")
EFFECT_DURATION = 80
# Skyrim's engine learns a flyer's flight state from these state-entry events (the dragon's ST_Flight sends
# FlightCruising, ST_Hover FlightHovering, ...); FlightLanded tells it the flyer is back on the ground
AIRBORNE_EVENTS = frozenset({"FlightTakeOff", "FlightCruising", "FlightHovering", "FlightLanding", "FlightPerching",
                             "FlightAction"})
LANDED_EVENTS = frozenset({"FlightLanded"})
# Skyrim marks states whose clip moves the actor (root motion) with bools its BSIsActiveModifiers set while the state
# runs (bIsActive0..4 bound to the variable), or a state machine's isActive bound to it; Starfield marks such graph nodes
# with flags (vanilla graphs: Animation Driven on 159 nodes, Allow Rotation on 40). The dragon's ST_Land (its whole
# landing), hover idle, ground attacks, stagger and perches are animation-driven in Skyrim; without the flag Starfield
# moved our landing dragon forward but not down and it touched down 23.5 m up (run 64, 2026-12-19)
SKYRIM_FLAG_VARIABLES = {"bAnimationDriven": "Animation Driven", "bAllowRotation": "Allow Rotation"}
# Skyrim's engine moves a flyer by its clip while it takes off or lands, whatever the graph's variables say: the
# dragon's take-off states announce FlightTakeOff and set no bAnimationDriven, yet MTTakeOffVertical lifts it. A state
# announcing one of these (and every state inside it) is animation-driven here; without it our dragon sat 5 s on the
# ground in fly state 1 and then climbed at path speed (run 66, 2026-12-19)
FLIGHT_EVENT_FLAGS = {"FlightTakeOff": ("Animation Driven",), "FlightLanding": ("Animation Driven",)}
# Starfield's combat AI starts no spell cast while its graph has an active "Animation Driven" (0x20) or "Allow Rotation"
# (0x80) node: FUN_1418e46e0, called at 0x141d3bd6a in FUN_141d3bc70, which the cast start FUN_141d3d6f0 calls
# (verified 2026-12-20, agent H and Claude). Skyrim casts from such states: its dragon hovers with bAnimationDriven on the
# hover idle while the neck machine beside it takes the shout start, and with the flag our dragon never breathed while
# hovering, only right after (run 80). So no node that is active while a state can take one of these events gets those
# two flags: the states taking it (and all inside them), the machines running beside them (all their states), and the
# states holding them; the other states of a machine taking it keep theirs (the hover's enter glide moves the dragon
# from its path's end to the hover point by its clip).
CAST_START_EVENTS = ("shoutStart",)
CAST_BLOCKING_FLAGS = ("Animation Driven", "Allow Rotation")
# Starfield keeps an actor's height while its graph's foot IK is on (the position write FUN_141b031f0 holds z unless an
# active node carries this flag; verified in game 2026-12-18, run 39: with the hold off the dragon's height followed its
# flight). Starfield's own jumping, ladder and mantling graphs set it; a flyer's airborne states get it here
NO_FOOT_IK = "Disable Foot IK"

# --- rules of a "complete" translation (translate(complete=True), the troll's, 2026-12-21). The dragon's graph was
# tuned in game without them, so they are off unless asked for and its output stays the same byte for byte.
CYCLIC = "BSCyclicBlendTransitionGenerator"          # eight walking directions around a circle: its child blender on
                                                     # the variable bound to fBlendParameter
# hkbStateMachine transition flags. Verified on the 82 creature behaviours (2026-12-21): the 233 transitions with a
# condition are exactly the ones without 0x100, and 0x2000 marks every transition whose nested state id is used.
# 0x20 / 0x200 are Havok's DISABLED / ALLOW_SELF_TRANSITION (supported: 2 and 75 transitions carry them)
T_DISABLED, T_NO_CONDITION, T_SELF, T_FROM_NESTED, T_TO_NESTED = 0x20, 0x100, 0x200, 0x1000, 0x2000
BLEND_SYNC, BLEND_PARAMETRIC = 1, 16
CLIP_FPS = 30
# What Skyrim's engine tells a walking graph by event, Starfield's engine tells it by variable: iSyncIdleLocomotion
# (0 standing, 1 moving) is one of the names in Starfield.exe's own list, 18 shipped graphs switch on it and only the
# cover graph writes it; standing turns go by NPCHeadingOffset (radians, + = target on the right) with these thresholds
# (Creature_IdleTurning, Creature_BleedOut). No shipped graph uses moveStart / turnLeft (0 of 347). A turn is held
# TURN_HOLD_S, since Starfield turns a standing actor in under a second (run 91)
TURN_HOLD_S = 0.5
ENGINE_CONDITIONS = {
    "movestart": "iSyncIdleLocomotion = 1",
    "movestop": "iSyncIdleLocomotion = 0",
    "turnleft": "NPCHeadingOffset !lessthan! -0.05 !ampersand! NodeActiveTime !greaterthan! 0.03",
    "turnright": "NPCHeadingOffset !greaterthan! 0.05 !ampersand! NodeActiveTime !greaterthan! 0.03",
    "turnstop": "NPCHeadingOffset !greaterthan!= -0.05 !ampersand! NPCHeadingOffset !lessthan!= 0.05 !ampersand! "
                f"NodeActiveTime !greaterthan! {TURN_HOLD_S:g}",
    # backing up: Skyrim's engine says so by event, Starfield's by the walking direction (0..1 clockwise from ahead);
    # the limits are Creature_NonStrafing_IdleLocomotion's own
    "movebackward": "Direction !lessthan!= 0.625 !ampersand! Direction !greaterthan!= 0.375",
    "moveforward": "(Direction !greaterthan! 0.75 | Direction !lessthan! 0.25)"}
TURN_EVENTS = ("turnleft", "turnright")
# an idle Skyrim's engine starts (skyrimidles) that only loops, until the engine sends its stop: ended after this long
# (Creature_Graze's own GrazeStop timer)
IDLE_STAYS_S = (10.0, 60.0)
IDLE_STOP = re.compile(r"stop|exit|out$|end$", re.I)
ENGINE_START_VARIABLES = ("isyncidlelocomotion",)     # a machine starting where one of these says reads it ("Variable")
GRAPH_BUILTINS = frozenset({"nodeactivetime", "syncelapsedtime"})    # condition words no variable table lists
# declared iSync* variables no shipped graph reads or writes and Starfield.exe does not name: where a machine keeps its
# state while it does not run (Skyrim's syncVariableIndex: currentDefaultState brings a staggered troll back to its
# combat state instead of its relaxed one)
SPARE_SYNC_VARIABLES = ("iSyncStateAB", "iSyncTransitions")
# Skyrim's IsAttacking (a BSIsActiveModifier's) is Starfield's AttackStart / AttackStop, which every shipped melee node
# sends on entry / exit (Creature_Melee, 2026-12-16)
ATTACK_VARIABLE, ATTACK_EVENTS = "IsAttacking", ("AttackStart", "AttackStop")
# Skyrim closes a walking or turning blend with a copy of its slowest clip played at 1/20 speed for speeds near nothing.
# Starfield needs none: its speed scale slows the walk down, its turns end on their own
SLOW_COPY = 0.25
MASK_KEEPS = 0.5             # a layer whose bone weights average less covers part of the body only


def condition(expr: Optional[str], strict: bool = False) -> str:
    """Skyrim expression -> the .agx spelling seen in Starfield's graphs. strict: a second comparison left without its
    variable ("(staggerMagnitude > .3 , < .7)", in most creature graphs) gets it back, joined with and."""
    if not expr:
        return ""
    if strict:
        expr = re.sub(r"([A-Za-z_]\w*)(\s*(?:<=|>=|<|>)\s*-?[0-9.]+)\s*,\s*(?=[<>])", r"\1\2 && \1 ", expr)
    s = expr.replace("&&", " !ampersand! ").replace("||", " | ").replace("==", "=")
    s = re.sub(r">=", " !greaterthan!= ", s)
    s = re.sub(r"<=", " !lessthan!= ", s)
    s = s.replace(">", " !greaterthan! ").replace("<", " !lessthan! ")
    return re.sub(r"\s+", " ", s).strip()


class Translator:
    def __init__(self, b: Dict, reader=None, prefix: str = "Graph", starts: Optional[Dict[str, str]] = None,
                 state_tags: bool = False, complete: bool = False, taken=(), idles: Optional[Dict] = None):
        self.idles = dict(idles or {})                   # {event of a standing idle: (soonest, latest) seconds}
        self.timers: Dict[int, List[tuple]] = {}         # clip generator -> [(event, soonest, latest)] sent around it
        self.clip_tags: Dict[int, str] = {}              # complete: clip generator -> its node's tag
        self.taken = {t.lower() for t in taken}          # tags it may not use (descriptors the build writes itself)
        self.complete = complete                         # carry over what the first (dragon) translation left out
        self._scaled = False                             # inside a speed scale (one around a whole walk)
        self._sync = False                               # inside a sync blend: its clips keep step
        self._tag_of: Dict[int, str] = {}                # complete: one S2SSt tag per Skyrim state, however often emitted
        self.b, self.N, self.E = b, b["nodes"], b["events"]
        self.state_tags = state_tags                     # test builds: every state also sends S2SSt<n> on entry
        self.r = reader
        self.starts = dict(starts or {})                 # {state machine name: state to start in instead}
        self.prefix = re.sub(r"[^A-Za-z0-9_]", "", prefix) or "Graph"
        uses = Counter()
        for n in self.N.values():                        # how often each (unwrapped) generator is used
            for ch in n["children"]:
                g, _m = self._unwrap(ch) if self.N[ch]["class"] in WRAPPERS or self.N[ch]["class"] in TERMINAL \
                    else (None, [])
                if g is not None:
                    uses[g] += 1
        self.shared = {g for g, k in uses.items() if k > 1 and self.N[g]["class"] in
                       ("hkbStateMachine", "hkbBlenderGenerator", "hkbManualSelectorGenerator")}
        self.graph_names, self.pending, self.extra = {}, [], {}
        self.report = {"states": 0, "clip_states": 0, "machines": 0, "empty_states": Counter(), "modifiers": Counter(),
                       "links": 0, "wildcard_links": 0, "events": Counter(), "conditions": 0, "blend_default": 0,
                       "tags": {}, "blends": 0, "switches": 0, "blends_without_variable": 0, "graph_refs": 0,
                       "behavior_refs": Counter(), "sent_events": Counter(), "state_tags": {}, "state_names": [],
                       "no_foot_ik_states": 0, "skyrim_flag_states": {}}
        if complete:
            self.report.update(engine_conditions=Counter(), nested_starts=0, masked_layers_left_out=[],
                               disabled_transitions=0, from_nested_transitions=0, start_variables=Counter(),
                               mirrored_clips=[], random_starts=[],
                               unreachable_states=0, sync_tags=set(), slow_copies_left_out=[], speed_scales=0,
                               turns_by_angle=0, turns_ended_on_heading=0, idles={}, idles_left_out=[])

    def _blend(self, effect) -> float:
        if effect is not None and self.r is not None and self.N.get(effect, {}).get("class") == "hkbBlendingTransitionEffect":
            d, = self.r.u("<f", effect, EFFECT_DURATION)
            if 0 < d < 10:
                return round(float(d), 3)
        self.report["blend_default"] += 1
        return 0.2

    def _unwrap(self, o):
        """(final generator object, [modifier classes passed])."""
        mods, seen = [], set()
        while o is not None and o in self.N and o not in seen:
            seen.add(o)
            n = self.N[o]
            c = n["class"]
            if c in TERMINAL:
                return o, mods
            if c not in WRAPPERS:
                return o, mods
            gens = [ch for ch in n["children"] if self.N[ch]["class"] not in ("hkbVariableBindingSet",)]
            # a wrapper can stand right inside another one (the bear's reference to QuadrupedBehavior); the dragon's
            # translation loses what is under those and keeps doing so (its graphs were tuned in game)
            is_mod = {ch: "Modifier" in self.N[ch]["class"]
                      and not (self.complete and self.N[ch]["class"] in WRAPPERS) for ch in gens}
            mods += [self.N[ch]["class"] for ch in gens if is_mod[ch]]
            nxt = [ch for ch in gens if not is_mod[ch]]
            o = nxt[0] if nxt else None
        return o, mods

    def _takes_cast(self, st) -> bool:
        """Whether a machine of Skyrim state st's own (reached through its wrappers, modifier lists and blends, not
        through the states of those machines) has a transition, wildcard or not, on a CAST_START_EVENTS event."""
        stack, seen = [st.get("generator")], set()
        while stack:
            o = stack.pop()
            if o is None or o in seen or o not in self.N:
                continue
            seen.add(o)
            n = self.N[o]
            if n["class"] == "hkbStateMachine":
                arrays = [self.N.get(self.N[s].get("transitions"), {}) for s in n.get("states", []) if s in self.N]
                arrays.append(self.N.get(n.get("wildcard"), {}))
                for a in arrays:
                    for t in a.get("transitions") or []:
                        if 0 <= t["event"] < len(self.E) and self.E[t["event"]] in CAST_START_EVENTS:
                            return True
            elif n["class"] != "hkbStateMachineStateInfo":
                stack += n.get("children", [])
        return False

    def _skyrim_flags(self, st) -> List[str]:
        """Starfield flags (SKYRIM_FLAG_VARIABLES) for Skyrim state st: the bools that its wrapper modifiers'
        BSIsActiveModifiers set while it runs, and its state machine's isActive binding."""
        found, stack, seen = [], [st.get("generator")], set()
        while stack:
            o = stack.pop()
            if o is None or o in seen or o not in self.N:
                continue
            seen.add(o)
            c = self.N[o]["class"]
            if c == "BSIsActiveModifier":
                found += [self.b["variables"][b["variable"]] for b in self.N[o].get("bindings", [])
                          if b["member"].startswith("bIsActive") and b["kind"] == "variable"
                          and 0 <= b["variable"] < len(self.b["variables"])]
            elif c in WRAPPERS or c == "hkbModifierList":
                stack += self.N[o]["children"]
            elif c == "hkbStateMachine":
                found.append(self._bound(o, "isActive"))
        return sorted({SKYRIM_FLAG_VARIABLES[v] for v in found if v in SKYRIM_FLAG_VARIABLES})

    def _bound(self, o, member):
        for b in self.N[o].get("bindings", []):
            if b["member"] == member and b["kind"] == "variable" and 0 <= b["variable"] < len(self.b["variables"]):
                return self.b["variables"][b["variable"]]
        return ""

    @staticmethod
    def _hats(params):
        """Triangle curves: input k weighs 1 at its parameter and falls to 0 at its neighbours' parameters."""
        order = sorted(range(len(params)), key=lambda k: params[k])
        curves = [None] * len(params)
        for pos, k in enumerate(order):
            pts = []
            if pos > 0:
                pts.append((params[order[pos - 1]], 0.0))
            pts.append((params[k], 1.0))
            if pos < len(order) - 1:
                pts.append((params[order[pos + 1]], 0.0))
            curves[k] = pts
        return curves

    def _ref_name(self, gen):
        if gen not in self.graph_names:
            base = re.sub(r"[^A-Za-z0-9_]", "", self.N[gen].get("name") or "") or f"Node{gen}"
            name = f"{self.prefix}_{base}"
            while name in self.graph_names.values():
                name += "_"
            self.graph_names[gen] = name
            self.pending.append(gen)
        return self.graph_names[gen]

    def _notify(self, ref) -> List[str]:
        """The event names of a state's hkbStateMachineEventPropertyArray (enter or exit events), in order."""
        return [self.E[e["event"]] for e in (self.N.get(ref) or {}).get("events") or []
                if 0 <= e["event"] < len(self.E)]

    def _state_events(self, st, node):
        """Skyrim's own enter / exit events of state st onto its node (the dragon's ST_Flight sends FlightCruising,
        ST_Hover FlightHovering, ST_Land FlightLanding: how Skyrim's engine and scripts learn the flight state), and
        with state_tags an S2SSt<n> enter event, report["state_tags"][S2SSt<n>] = the state's name."""
        enter, leave = self._notify(st.get("enter_events")), self._notify(st.get("exit_events"))
        if st.get("name") not in self.report["state_names"]:
            self.report["state_names"].append(st.get("name") or "")
        if self.complete:
            on, off = self._modifier_events(st)
            enter += [e for e in on if e.lower() not in {x.lower() for x in enter}]
            leave += [e for e in off if e.lower() not in {x.lower() for x in leave}]
        if self.state_tags:
            tag = self._tag_of.get(id(st)) or f"S2SSt{len(self.report['state_tags'])}"
            if self.complete:                            # its copies (nested starts) are one state to S2SBehavior
                self._tag_of[id(st)] = tag
            self.report["state_tags"][tag] = st.get("name") or ""
            # first: in game (2026-12-17) a state's FlightCruising arrived at the Papyrus probe and its S2SSt tag after
            # it never did. The actor's own event sink hears every enter event of a state (run 58, 2026-12-19:
            # FlightLanded after S2SSt55, EnableBumper and MTState of one state), so Skyrim's events lose nothing here
            enter.insert(0, tag)
        if enter:
            node["enter_events"] = enter
        if leave:
            node["exit_events"] = leave
        self.report["sent_events"].update(enter + leave)

    def _modifier_events(self, st):
        """(enter, exit events) of state st from its wrapper modifiers: what a BSEventOnDeactivateModifier sends when
        the state ends (attackStop), and AttackStart / AttackStop while its BSIsActiveModifier sets IsAttacking."""
        on, off, stack, seen = [], [], [st.get("generator")], set()
        while stack:
            o = stack.pop()
            if o is None or o in seen or o not in self.N:
                continue
            seen.add(o)
            n = self.N[o]
            c = n["class"]
            if c == "BSEventOnDeactivateModifier":
                if n.get("enable", True) and 0 <= n.get("event", -1) < len(self.E):
                    off.append(self.E[n["event"]])
            elif c == "BSIsActiveModifier":
                if any(b["kind"] == "variable" and b["member"].startswith("bIsActive")
                       and 0 <= b["variable"] < len(self.b["variables"])
                       and self.b["variables"][b["variable"]] == ATTACK_VARIABLE for b in n.get("bindings", [])):
                    on.append(ATTACK_EVENTS[0])
                    off.append(ATTACK_EVENTS[1])
            elif c in WRAPPERS or c == "hkbModifierList":
                stack += n["children"]
        return on, sorted({e.lower(): e for e in off}.values())

    def _nested(self, s, t) -> Optional[int]:
        """The nested state transition t starts state s's own machine in (flag 0x2000), or None: its usual start."""
        if not t["flags"] & T_TO_NESTED:
            return None
        gen, _m = self._unwrap(self.N[s].get("generator"))
        n = self.N.get(gen, {})
        if n.get("class") != "hkbStateMachine":
            return None
        ids = {self.N[x]["state_id"] for x in n["states"] if x in self.N}
        k = t["to_nested"]
        if k not in ids or (k == n["start_state"] and not self._bound(gen, "startStateId")):
            return None
        return k

    def _start_rule(self, sm, out: Dict):
        """Where machine sm starts, when Skyrim lets a variable say it: its startStateId is bound to one (read:
        "Variable" for the ones Starfield's engine sets, ENGINE_START_VARIABLES), or it keeps its state in one while it
        does not run (syncVariableIndex: "Sync", kept on exit)."""
        n = self.N[sm]
        k = n.get("sync_variable")
        V = self.b["variables"]
        var = self._bound(sm, "startStateId")
        if n.get("start_mode") == "sync" and k is not None and 0 <= k < len(V):
            out.update(start_variable=V[k], start_method="Sync", start_keep=True)
        elif var.lower() in ENGINE_START_VARIABLES:
            out.update(start_variable=var, start_method="Variable")
        elif var:                                            # nothing sets it here: the state its start value names
            v = dict(zip(V, self.b.get("initial_values") or [])).get(var, 0)
            out["default"] = next((i for i, x in enumerate(out["nodes"]) if x["user_id"] == v), 0)
        elif n.get("start_mode") == "random":
            self.report["random_starts"].append(n.get("name") or "")
        if out.get("start_variable"):
            self.report["start_variables"][out["start_variable"]] += 1

    def _ref_node(self, gen, here):
        """An NT_GRAPH_REF for a shared generator (not the one being emitted as a graph root), else None."""
        if gen in self.shared and gen != here:
            self.report["graph_refs"] += 1
            return {"kind": "ref", "graph_ref": self._ref_name(gen)}
        if self.N.get(gen, {}).get("class") == "hkbBehaviorReferenceGenerator":
            beh = (self.N[gen].get("behavior") or "").replace("\\", "/").split("/")[-1].rsplit(".", 1)[0]
            self.report["behavior_refs"][beh] += 1
            return {"kind": "ref", "graph_ref": beh}
        return None

    @staticmethod
    def _parametric(n: Dict) -> bool:
        """Skyrim's FLAG_PARAMETRIC_BLEND (16). A node read without flags (older readers, test fixtures) counts as
        parametric, the translation every blend had before the flag was read."""
        return n.get("blend_flags") is None or bool(n["blend_flags"] & 16)

    def _clip_tag(self, gen, name) -> str:
        """A complete translation's tag for clip generator gen: its name as a file name (the troll's are called
        "H2HAttackRightA.HKX"), one tag per generator (two can share a name and play different clips)."""
        if gen not in self.clip_tags:
            base = re.sub(r"[^A-Za-z0-9_]", "", re.sub(r"\.hkx", "", name or "", flags=re.I)) or f"Clip{gen}"
            tag, k = base, 2
            while tag.lower() in self.taken:
                tag, k = f"{base}_{k}", k + 1
            self.taken.add(tag.lower())
            self.clip_tags[gen] = tag
        return self.clip_tags[gen]

    def _clip_node(self, gen, tag) -> Dict:
        """An animation node for clip generator gen. A complete translation keeps its playback speed (Speed
        Multiplier: shipped nodes hold plain numbers such as 0.8 there), its crop and start time (Crop Start / End
        Frames), and marks the clips of a sync blend SyncFootsteps, as the shipped walking blends are."""
        if self.complete:
            tag = self._clip_tag(gen, tag)
        node = {"kind": "anim", "tag": tag}
        self.report["clip_states"] += 1
        self.report["tags"][tag] = self.N[gen].get("animation")
        if not self.complete:
            return node
        n, props = self.N[gen], {}
        speed = n.get("speed", 1.0)
        if speed > 0 and abs(speed - 1.0) > 1e-3:
            props["Speed Multiplier"] = f"{speed:.4g}"
        crop = n.get("crop") or (0.0, 0.0)
        for name, sec in (("Crop Start Frames", crop[0] + max(n.get("start_time") or 0.0, 0.0)),
                          ("Crop End Frames", crop[1])):
            if sec > 0:
                props[name] = str(int(round(sec * CLIP_FPS)))
        if self._sync:
            props["Sync System"] = "SyncFootsteps"
            self.report["sync_tags"].add(tag)
        if n.get("mirror"):
            self.report["mirrored_clips"].append(tag)
        if props:
            node["props"] = props
        return node

    def _timed_clip(self, gen, tag, nodes, links) -> int:
        """Clip generator gen into a blend tree's nodes, behind the timers that send its events; returns the index of
        the outermost node."""
        top = len(nodes)
        for ev, lo, hi in self.timers.get(gen, ()):
            nodes.append({"kind": "timer", "props": {"Min time": f"{lo:g}", "Max time": f"{hi:g}", "Event Name": ev}})
        nodes.append(self._clip_node(gen, tag))
        links += [(i + 1, i, {"data": True, "input": 0}) for i in range(top, len(nodes) - 1)]
        return top

    def _taken_by(self, m, s) -> List[tuple]:
        """[(event, target state object)] machine m takes in state s: the state's own transitions, then its wildcards."""
        by_id = {self.N[x]["state_id"]: x for x in self.N[m]["states"] if x in self.N}
        return [(self.E[t["event"]], by_id[t["to_state"]]) for a in (self.N[s].get("transitions"), self.N[m].get("wildcard"))
                for t in (self.N.get(a) or {}).get("transitions") or []
                if 0 <= t["event"] < len(self.E) and t["to_state"] in by_id and not t["flags"] & T_DISABLED]

    def _standing(self, root):
        """([(machine, state)], clip generator) the graph rests in: from root through every machine's start state."""
        value = dict(zip(self.b["variables"], self.b.get("initial_values") or []))
        path, o, seen = [], root, set()
        while o is not None:
            gen, _m = self._unwrap(o)
            n = self.N.get(gen, {})
            c = n.get("class")
            if gen in seen or c is None:
                break
            seen.add(gen)
            if c == "hkbClipGenerator":
                return path, gen
            if c == "hkbStateMachine":
                by_id = {self.N[x]["state_id"]: x for x in n["states"] if x in self.N}
                var = self._bound(gen, "startStateId")
                k = value.get(var, 0) if var else n["start_state"]
                s = by_id.get(k, by_id.get(n["start_state"]))
                if s is None:
                    break
                path.append((gen, s))
                o = self.N[s].get("generator")
            elif c == "hkbBlenderGenerator":
                o = next((self.N[k].get("generator") for k in n.get("blend_children", []) if k in self.N), None)
            elif c == "hkbManualSelectorGenerator":
                gens = [x for x in n["children"] if self.N[x]["class"] != "hkbVariableBindingSet"]
                k = value.get(self._bound(gen, "selectedGeneratorIndex"), 0)
                o = gens[int(k) if 0 <= int(k) < len(gens) else 0] if gens else None
            else:
                break
        return path, None

    def _plan_idles(self, root):
        """Put a timer around the standing clip for each of Skyrim's standing idles (self.idles) the graph takes while
        it stands, and one around each clip such an idle loops, sending what ends it. Only what a machine inside the
        standing state takes: walking (moveStart) ends that. A dog's lying down is a state of the whole graph that waits
        for the engine's IdleStop, so it would lie on under an attack: left out, reported."""
        path, clip = self._standing(root)
        walks = [i for i, (m, s) in enumerate(path) if any(e.lower() == "movestart" for e, _t in self._taken_by(m, s))]
        takes = {}
        for m, s in path[walks[-1] + 1:] if walks else []:
            for e, to in self._taken_by(m, s):
                if to != s:
                    takes.setdefault(e.lower(), (e, m, s, to))
        for ev, (lo, hi) in sorted(self.idles.items()):
            got = takes.get(ev.lower())
            if clip is None or got is None:
                self.report["idles_left_out"].append(ev)
                continue
            e, m, s, to = got
            self.timers.setdefault(clip, []).append((e, lo, hi))
            self.report["idles"][e] = [lo, hi]
            back = next((x for x, t in self._taken_by(m, to) if t == s), "")
            self._stop_loops(self.N[to].get("generator"), back, set())
        for tl in self.timers.values():
            self.report["sent_events"].update(e for e, _lo, _hi in tl)

    def _stop_loops(self, o, stop: str, seen):
        """Timers sending `stop` (or a nearer state's own way out, IDLE_STOP) around the clips under generator o that
        loop with nothing else playing beside them that would end."""
        gen, _m = self._unwrap(o)
        n = self.N.get(gen, {})
        if gen in seen:
            return
        seen.add(gen)
        if n.get("class") == "hkbStateMachine":
            for s in n["states"]:
                if s in self.N:
                    own = [self.E[t["event"]] for t in (self.N.get(self.N[s].get("transitions")) or {}).get("transitions")
                           or [] if 0 <= t["event"] < len(self.E)]
                    self._stop_loops(self.N[s].get("generator"), next((e for e in own if IDLE_STOP.search(e)), stop), seen)
            return
        clips, todo = [], [gen]
        while todo:
            x = self._unwrap(todo.pop())[0]
            c = self.N.get(x, {}).get("class")
            if c == "hkbClipGenerator":
                clips.append(x)
            elif c == "hkbStateMachine":                 # beside the others in a blend: its own states end or loop
                self._stop_loops(x, stop, seen)
            elif c in ("hkbBlenderGenerator", "hkbManualSelectorGenerator"):
                todo += [self.N[k].get("generator") if self.N[k]["class"] == "hkbBlenderGeneratorChild" else k
                         for k in self.N[x]["children"] if self.N[k]["class"] != "hkbVariableBindingSet"]
        if clips and stop and all(self.N[x].get("mode") == 1 for x in clips):
            self.timers.setdefault(min(clips), [(stop,) + IDLE_STAYS_S])

    def _orient(self, node: Dict) -> Dict:
        """A standing turn's state so that it ends on the creature's heading (a set orient around what it plays), as
        every turn in the shipped creature graphs does (Creature_IdleTurning, Critter_IdleTurn). Skyrim's four-legged
        animals loop a plain clip there; _turn has done the ones that blend theirs."""
        if node["kind"] == "sm":
            node["graph"]["nodes"] = [self._orient(x) for x in node["graph"]["nodes"]]
            return node
        end = {"kind": "set_orient"}
        if node["kind"] == "anim":
            keep = {k: node.pop(k) for k in ("enter_events", "exit_events", "user_id", "skyrim_flags", "takes_cast")
                    if k in node}
            node = dict({"kind": "blendtree", "name": node["tag"], "graph": {
                "type": "blendtree", "nodes": [end, node], "links": [(1, 0, {"data": True, "input": 0})]}}, **keep)
        elif node["kind"] == "blendtree" and not any(x["kind"] == "set_orient" for x in node["graph"]["nodes"]):
            g = node["graph"]
            g["nodes"] = [end] + g["nodes"]
            g["links"] = [(1, 0, {"data": True, "input": 0})] + [(a + 1, b + 1, p) for a, b, p in g["links"]]
        else:
            return node
        self.report["turns_ended_on_heading"] += 1
        return node

    def _param_blend(self, gen, nodes, links, var: str, cyclic: bool = False) -> int:
        """A blend on a variable: one input per child, weight 1 at its own parameter, 0 at its neighbours'. cyclic: the
        parameters run around a circle of 0..1 (walking directions), so the first input also weighs 1 at the end, as
        in the shipped Direction blends."""
        n = self.N[gen]
        kids = [self.N[ch] for ch in n.get("blend_children", []) if ch in self.N]
        what = drives(var) if self.complete else ""
        if what == "NPCHeadingOffset" and kids:
            return self._turn(n, self._without_slow(kids), nodes, links, var)
        if (cyclic or what in ("Speed", "Direction")) and self.complete and not self._scaled:
            at = len(nodes)                              # one speed scale around the whole walk, as shipped
            nodes.append({"kind": "speed_scale"})
            self.report["speed_scales"] += 1
            self._scaled = True
            links.append((self._param_blend(gen, nodes, links, var, cyclic), at, {"data": True, "input": 0}))
            self._scaled = False
            return at
        still = False
        if what == "Speed":
            fast = self._without_slow(kids)
            still, kids = len(fast) < len(kids), fast
            if len(kids) == 1:
                was, self._sync = self._sync, self._sync or bool((n.get("blend_flags") or 0) & BLEND_SYNC)
                child = self._tree_node(kids[0].get("generator"), nodes, links)
                self._sync = was
                return child
        idx = len(nodes)
        params = [k.get("weight", 0.0) for k in kids]
        if not var:
            self.report["blends_without_variable"] += 1
        lo, hi = (min(params), max(params)) if params and max(params) > min(params) else (0.0, 1.0)
        around = cyclic and len(set(params)) == len(params) > 1 and min(params) == 0 and max(params) < 1
        if around:
            lo, hi = 0.0, 1.0
        if still:                                        # from standing still up to its own speed: the slowest clip left
            lo = min(lo, 0.0)
        # curve points are on the 0..1 scale of the node's range (Starfield's own: Speed 0..8, NPCHeadingOffset
        # -2..2 and TurnDeltaSmoothed -90..90 all have points 0..1; verified 2026-12-16, Creature_Flying.agx)
        norm = [(p - lo) / (hi - lo) for p in params]
        curves = self._hats(norm) if len(set(params)) == len(params) else None
        if around:
            first, last = params.index(min(params)), params.index(max(params))
            curves[last].append((1.0, 0.0))
            curves[first] += [(norm[last], 0.0), (1.0, 1.0)]
        nodes.append({"kind": "blend", "name": n.get("name") or "", "variable": var, "range": (lo, hi),
                      "inputs": [f"input{i}" for i in range(len(kids))], "curves": curves})
        self.report["blends"] += 1
        was, self._sync = self._sync, self._sync or bool(self.complete and (n.get("blend_flags") or 0) & BLEND_SYNC)
        for i, k in enumerate(kids):
            child = self._tree_node(k.get("generator"), nodes, links)
            links.append((child, idx, {"data": True, "input": i}))
        self._sync = was
        return idx

    def _without_slow(self, kids) -> List[Dict]:
        """A walking or turning blend's children less the near-stopped copies of another child's clip (SLOW_COPY)."""
        def clip(k):
            c = self.N.get(self._unwrap(k.get("generator"))[0], {})
            return ((c.get("animation") or "").lower(), c.get("speed", 1.0)) if c.get("class") == "hkbClipGenerator" \
                else ("", 1.0)
        clips = [clip(k) for k in kids]
        slow = [bool(a) and s < SLOW_COPY and any(a == b and v >= SLOW_COPY for b, v in clips) for a, s in clips]
        self.report["slow_copies_left_out"] += [self.N[self._unwrap(k["generator"])[0]].get("name") or ""
                                                for k, x in zip(kids, slow) if x]
        return [k for k, x in zip(kids, slow) if not x]

    def _turn(self, n, kids, nodes, links, var) -> int:
        """A standing turn. Skyrim blends its clips by the turn rate its engine wants (the clips' own: 90 degrees in one
        second at 90, 180 in one at 180); Starfield's engine gives the angle left, and its graphs pick the clip that
        turns about that far and end it on the heading (a set orient). So: the clip nearest the angle, one at a time,
        full speed as written, no foot sync between them."""
        at = len(nodes)
        nodes.append({"kind": "set_orient"})
        self.report["turns_by_angle"] += 1
        kids = sorted(kids, key=lambda k: abs(k.get("weight", 0.0)))
        size = [abs(k.get("weight", 0.0)) for k in kids]
        was, self._sync = self._sync, False
        if len(set(size)) < len(size) or len(kids) == 1:
            top = self._tree_node(kids[0].get("generator"), nodes, links)
        else:
            top, end = len(nodes), size[-1]
            left = kids[-1].get("weight", 0.0) > 0
            half = [(a + b) / 2 / end for a, b in zip(size, size[1:])]
            e, curves = 0.005, []
            for i in range(len(kids)):
                c = ([(0.0, 1.0)] if i == 0 else [(0.0, 0.0), (half[i - 1] - e, 0.0), (half[i - 1] + e, 1.0)]) + (
                    [(1.0, 1.0)] if i == len(kids) - 1 else [(half[i] - e, 1.0), (half[i] + e, 0.0), (1.0, 0.0)])
                curves.append(c if left else [(1.0 - x, w) for x, w in reversed(c)])
            nodes.append({"kind": "blend", "name": n.get("name") or "", "variable": var,
                          "range": (0.0, end) if left else (-end, 0.0), "inputs": [f"input{i}" for i in range(len(kids))],
                          "curves": curves})
            self.report["blends"] += 1
            for i, k in enumerate(kids):
                links.append((self._tree_node(k.get("generator"), nodes, links), top, {"data": True, "input": i}))
        self._sync = was
        links.append((top, at, {"data": True, "input": 0}))
        return at

    def _whole_layers(self, kids) -> List[Dict]:
        """A complete translation's layers of a non-parametric blend, less the clips and blends whose bone weights leave
        most of the body out (the troll's combat turn: its legs turn, the combat idle sits on five spine bones).
        Starfield's layer blend has no bone weights here, so such a layer would cover the whole body: the troll would
        not step while turning. A state machine stays: it can take events (the dragon's neck machine)."""
        def partial(k):
            w = k.get("bone_weights")
            c = self.N.get(self._unwrap(k.get("generator"))[0], {}).get("class")
            return bool(w) and c != "hkbStateMachine" and sum(w) / len(w) < MASK_KEEPS
        keep = [k for k in kids if not partial(k)]
        if not keep:
            return kids
        self.report["masked_layers_left_out"] += [self.N.get(k.get("generator"), {}).get("name") or "" for k in kids
                                                  if partial(k)]
        return keep

    def _cyclic_child(self, gen):
        """The blender a cyclic blend transition generator plays, or None."""
        return next((ch for ch in self.N[gen]["children"] if self.N[ch]["class"] == "hkbBlenderGenerator"), None)

    def _tree_node(self, o, nodes, links, here=None) -> int:
        """Translate generator o into a node of a blend tree (data-flow) graph; returns its index."""
        gen, mods = self._unwrap(o)
        self.report["modifiers"].update(mods)
        n = self.N.get(gen, {})
        c = n.get("class")
        idx = len(nodes)
        ref = self._ref_node(gen, here)
        if ref is not None:
            nodes.append(ref)
            return idx
        if c == "hkbClipGenerator":
            return self._timed_clip(gen, n.get("name"), nodes, links)
        elif self.complete and c == CYCLIC and self._cyclic_child(gen) is not None:
            return self._param_blend(self._cyclic_child(gen), nodes, links, self._bound(gen, "fBlendParameter"), True)
        elif c == "hkbStateMachine":
            nodes.append({"kind": "sm", "name": n.get("name"), "graph": self.machine(gen)})
        elif c == "hkbBlenderGenerator" and not self._parametric(n):
            # a non-parametric blender layers its children, each at its own weight (Skyrim's BLD_Hover: the body
            # machine and the neck machine, both weight 1): Starfield's Layer blend, Param = the child's weight
            # (28 shipped Layer blends; 1stperson_gun's Idle 1 / Sighted 0). Bone masks have no counterpart here
            # (unresolved): a layer covers the whole body. Before 2026-12-18 these became Standard blends with only
            # the first input on, so the dragon's neck machine (where the breath starts) never ran (run 32)
            kids = [self.N[ch] for ch in n.get("blend_children", []) if ch in self.N]
            if self.complete:
                kids = self._whole_layers(kids)
                if len(kids) == 1:
                    return self._tree_node(kids[0].get("generator"), nodes, links)
            nodes.append({"kind": "blend", "name": n.get("name") or "", "variable": "", "variable_type": "Layer",
                          "inputs": [f"input{i}" for i in range(len(kids))],
                          "input_params": [f"{k.get('weight', 0.0):g}" for k in kids]})
            self.report["blends"] += 1
            self.report["layer_blends"] = self.report.get("layer_blends", 0) + 1
            for i, k in enumerate(kids):
                child = self._tree_node(k.get("generator"), nodes, links)
                links.append((child, idx, {"data": True, "input": i}))
        elif c == "hkbBlenderGenerator":
            return self._param_blend(gen, nodes, links, self._bound(gen, "blendParameter"))
        elif c == "hkbManualSelectorGenerator":
            gens = [ch for ch in n["children"] if self.N[ch]["class"] not in ("hkbVariableBindingSet",)]
            var = self._bound(gen, "selectedGeneratorIndex")
            nodes.append({"kind": "switch", "name": n.get("name") or "", "variable": var,
                          "variable_type": "Variable" if var else "Event",
                          "inputs": [self.N[g].get("name") or f"case{i}" for i, g in enumerate(gens)]})
            self.report["switches"] += 1
            for i, g2 in enumerate(gens):
                child = self._tree_node(g2, nodes, links)
                links.append((child, idx, {"data": True, "input": i}))
        else:
            nodes.append({"kind": "empty"})
            self.report["empty_states"][c or "none"] += 1
        return idx

    def _machine_as_root(self, sm) -> Dict:
        self.shared.discard(sm)                         # emitting it here: no self-reference
        try:
            return self.machine(sm)
        finally:
            self.shared.add(sm)

    def _reachable(self, sm, states, start_id) -> List[int]:
        """The states (first: the start) a transition can lead to; all of them when a variable says where sm starts.
        A nested attack copy keeps its one attack instead of all fourteen."""
        n = self.N[sm]
        if not states or (start_id is None and (n.get("start_mode") == "sync" or self._bound(sm, "startStateId"))):
            return states
        by_id = {self.N[s]["state_id"]: s for s in states}

        def targets(a):
            return [by_id[t["to_state"]] for t in self.N.get(a, {}).get("transitions") or []
                    if t["to_state"] in by_id and not t["flags"] & T_DISABLED]
        todo, seen = [states[0]] + targets(n.get("wildcard")), set()
        while todo:
            s = todo.pop()
            if s not in seen:
                seen.add(s)
                todo += targets(self.N[s].get("transitions"))
        self.report["unreachable_states"] += len(states) - len(seen)
        return [s for s in states if s in seen]

    def machine(self, sm, start_id: Optional[int] = None) -> Dict:
        """State machine sm as a graph; start_id: start in that state (a transition's nested target) whatever the
        machine itself says."""
        n = self.N[sm]
        was, self._sync = self._sync, False
        self.report["machines"] += 1
        states = [s for s in n["states"] if s in self.N]
        start = n["start_state"]
        want = self.starts.get(n.get("name"))
        if want:
            by_name = {self.N[s].get("name"): self.N[s]["state_id"] for s in states}
            if want not in by_name:
                raise ValueError(f"{n.get('name')}: no state {want} (has {sorted(by_name)})")
            start = by_name[want]
        if start_id is not None:
            start = start_id
        states.sort(key=lambda s: self.N[s]["state_id"] != start)           # start state first
        if self.complete:
            states = self._reachable(sm, states, start_id)
        variants = {s: [None] for s in states}               # {state: the nested starts it is entered with}
        if self.complete:
            into = {s: [] for s in states}
            by_id = {self.N[s]["state_id"]: s for s in states}
            for a in [self.N[s].get("transitions") for s in states] + [n.get("wildcard")]:
                for t in self.N.get(a, {}).get("transitions") or []:
                    s = by_id.get(t["to_state"])
                    if s is not None and not t["flags"] & T_DISABLED and self._nested(s, t) not in into[s]:
                        into[s].append(self._nested(s, t))
            for i, s in enumerate(states):
                plain = [None] if i == 0 or None in into[s] or not into[s] else []
                variants[s] = plain + [k for k in into[s] if k is not None]
                self.report["nested_starts"] += len(variants[s]) - len(plain)
        flat = [(s, k) for s in states for k in variants[s]]
        index, at = {}, {}
        for i, (s, k) in enumerate(flat):
            index.setdefault(self.N[s]["state_id"], i)
            at[self.N[s]["state_id"], k] = i
        nodes, links = [], []
        for s, nested in flat:
            st = self.N[s]
            self.report["states"] += 1
            gen, mods = self._unwrap(st.get("generator"))
            self.report["modifiers"].update(mods)
            c = self.N.get(gen, {}).get("class")
            # a state that plays a blend tree holds it (NT_BLEND_TREE_EMBEDDED), shared or not: shipped graphs have 295
            # such states and almost no state that is a graph ref to a blend tree; in game (2026-12-17) the dragon's
            # graph-ref Flap state stalled on re-entry (graph stepping, no motion, no clip markers)
            ref = None if c in ("hkbBlenderGenerator", "hkbManualSelectorGenerator") or nested is not None else \
                self._ref_node(gen, None)
            if ref is not None:
                nodes.append(ref)
            elif c == "hkbClipGenerator":
                tag = self.N[gen].get("name") or st.get("name")
                if gen in self.timers:
                    tnodes, tlinks = [], []
                    self._timed_clip(gen, tag, tnodes, tlinks)
                    nodes.append({"kind": "blendtree", "name": tag,
                                  "graph": {"type": "blendtree", "nodes": tnodes, "links": tlinks}})
                else:
                    nodes.append(self._clip_node(gen, tag))
            elif c == "hkbStateMachine":
                nodes.append({"kind": "sm", "name": self.N[gen].get("name") or st.get("name"),
                              "graph": self.machine(gen, nested)})
            elif c in ("hkbBlenderGenerator", "hkbManualSelectorGenerator") or (
                    self.complete and c == CYCLIC and self._cyclic_child(gen) is not None):
                tnodes, tlinks = [], []
                self._tree_node(gen, tnodes, tlinks, here=gen)
                nodes.append({"kind": "blendtree", "name": self.N[gen].get("name") or st.get("name"),
                              "graph": {"type": "blendtree", "nodes": tnodes, "links": tlinks}})
            else:
                nodes.append({"kind": "empty"})
                self.report["empty_states"][c or "none"] += 1
            self._state_events(st, nodes[-1])
            own_flags = sorted(set(self._skyrim_flags(st)).union(
                *(FLIGHT_EVENT_FLAGS.get(e, ()) for e in self._notify(st.get("enter_events")))))
            if own_flags:
                nodes[-1]["skyrim_flags"] = own_flags
            if self._takes_cast(st):
                nodes[-1]["takes_cast"] = True

        turning = set()                                      # the states a standing turn plays in

        def add(frm, t):
            to = index.get(t["to_state"])
            if to is None:
                return
            ev = self.E[t["event"]] if 0 <= t["event"] < len(self.E) else ""
            expr = t.get("condition_expr")
            if self.complete:
                if t["flags"] & T_DISABLED:
                    self.report["disabled_transitions"] += 1
                    return
                to = at[t["to_state"], self._nested(flat[to][0], t)]
                if to == frm:
                    return
                self.report["from_nested_transitions"] += bool(t["flags"] & T_FROM_NESTED)
                expr = None if t["flags"] & T_NO_CONDITION else expr
            props = {"event": ev, "condition": condition(expr, self.complete), "blend": self._blend(t.get("effect"))}
            told = ENGINE_CONDITIONS.get(ev.lower()) if self.complete else None
            if told:                                 # Starfield's engine says it by a variable, not by the event
                props["condition"] = f"({props['condition']}) !ampersand! {told}" if props["condition"] else told
                props["event"] = ""
                self.report["engine_conditions"][ev] += 1
                if ev.lower() in TURN_EVENTS:
                    turning.add(to)
                ev = ""
            if props["condition"]:
                self.report["conditions"] += 1
            if ev:
                self.report["events"][ev] += 1
            links.append((frm, to, props))
            self.report["links"] += 1
        for i, (s, _k) in enumerate(flat):
            for t in (self.N.get(self.N[s].get("transitions"), {}).get("transitions") or []):
                add(i, t)
        for t in (self.N.get(n.get("wildcard"), {}).get("transitions") or []):
            for i, (s, _k) in enumerate(flat):
                # a state's own wildcard leaves it alone, unless it may restart itself (from one nested start to another)
                if self.N[s]["state_id"] != t["to_state"] or (self.complete and t["flags"] & T_SELF):
                    add(i, t)
                    self.report["wildcard_links"] += 1
        for i in turning:
            nodes[i] = self._orient(nodes[i])
        out = {"nodes": nodes, "links": links}
        if self.complete:
            ids = {self.N[s]["state_id"] for s in states}
            free = max(ids | {0}) + 1
            for i, (s, k) in enumerate(flat):            # a start variable's value names a node by this id
                own = self.N[s]["state_id"]
                nodes[i]["user_id"] = own if index[own] == i else free
                free += index[own] != i
            if start_id is None and not want:
                self._start_rule(sm, out)
        self._sync = was
        sources = sorted({frm for frm, _to, props in links if props["event"] in CAST_START_EVENTS})
        if sources:
            out["cast_sources"] = sources          # mark_skyrim_flags reads and removes it
        return out


GRAPH_DIR = "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\"


def mark_airborne(g: Dict, extra: Dict[str, Dict]) -> int:
    """Give a flyer's airborne states "Disable Foot IK" (NO_FOOT_IK); returns how many got it. A state is airborne when it
    sends one of Skyrim's flight-state events on entry (AIRBORNE_EVENTS), or sits inside an airborne state, until a
    state reports the flyer landed (LANDED_EVENTS). A shared graph (its own file, used through NT_GRAPH_REF) is airborne
    when every reference to it is."""
    count = 0

    def walk(graph, air, refs, mark):
        nonlocal count
        state_level = graph.get("type") != "blendtree"
        for n in graph.get("nodes", []):
            ev = set(n.get("enter_events") or [])
            a = ((air or bool(ev & AIRBORNE_EVENTS)) and not (ev & LANDED_EVENTS)) if state_level else air
            if mark and a and state_level and n["kind"] != "blend" and NO_FOOT_IK not in n.get("flags", []):
                n.setdefault("flags", []).append(NO_FOOT_IK)
                count += 1
            if n["kind"] in ("sm", "blendtree") and n.get("graph"):
                walk(n["graph"], a, refs, mark)
            elif n["kind"] == "ref" and n.get("graph_ref") in extra:
                refs.setdefault(n["graph_ref"], []).append(a)

    air_of = {name: False for name in extra}
    for _ in range(len(extra) + 1):          # airborne-ness only grows, so this settles
        refs: Dict[str, List[bool]] = {}
        walk(g, False, refs, False)
        for name, sub in extra.items():
            walk(sub, air_of[name], refs, False)
        new = {name: bool(refs.get(name)) and all(refs[name]) for name in extra}
        if new == air_of:
            break
        air_of = new
    walk(g, False, {}, True)
    for name, sub in extra.items():
        walk(sub, air_of[name], {}, True)
    return count


def mark_skyrim_flags(g: Dict, extra: Dict[str, Dict]) -> Dict[str, int]:
    """Give each state Skyrim marked (its node's "skyrim_flags", Translator._skyrim_flags) those flags, and every state
    inside it too; a shared graph (NT_GRAPH_REF) gets a flag when every reference to it carries it. Nodes active while
    a state can take a cast start get none of CAST_BLOCKING_FLAGS (CAST_START_EVENTS): in a state that takes one
    ("takes_cast", Translator._takes_cast), the machine taking it (its "cast_sources") clears its source states and
    all inside them, the other machines there clear all theirs, and every state holding such a state clears its own
    node. Removes the marks; returns {flag: states given it}, plus "cast kept clear": states left without a blocking
    flag they would have had."""
    count: Counter = Counter()
    blocking = set(CAST_BLOCKING_FLAGS)
    memo: Dict[int, bool] = {}

    def holds_cast(graph) -> bool:
        if id(graph) not in memo:
            memo[id(graph)] = False
            memo[id(graph)] = any(n.get("takes_cast") or (n.get("graph") and holds_cast(n["graph"]))
                                  or (n["kind"] == "ref" and n.get("graph_ref") in extra
                                      and holds_cast(extra[n["graph_ref"]]))
                                  for n in graph.get("nodes", []))
        return memo[id(graph)]

    def walk(graph, have, mode, refs, mark):
        """mode: "" as usual, "scope" inside a state taking a cast, "blocked" active while a cast can be taken."""
        state_level = graph.get("type") != "blendtree"
        sources = graph.get("cast_sources")
        for i, n in enumerate(graph.get("nodes", [])):
            raw = (have | set(n.get("skyrim_flags") or ())) if state_level else have
            m = mode
            if state_level and mode == "scope":
                m = "blocked" if sources is None or i in sources else ""
            takes = state_level and bool(n.get("takes_cast")) and m != "blocked"
            holds = state_level and m != "blocked" and (takes or bool(n.get("graph") and holds_cast(n["graph"]))
                                                        or (n["kind"] == "ref" and n.get("graph_ref") in extra
                                                            and holds_cast(extra[n["graph_ref"]])))
            clear = m == "blocked" or holds
            here = raw - blocking if clear else raw
            inner = "blocked" if m == "blocked" else ("scope" if takes else ("" if state_level else m))
            if mark:
                n.pop("skyrim_flags", None)
                n.pop("takes_cast", None)
                if state_level and n["kind"] != "blend":
                    if clear and raw & blocking:
                        count["cast kept clear"] += 1
                    for f in sorted(here):
                        if f not in n.get("flags", []):
                            n.setdefault("flags", []).append(f)
                            count[f] += 1
            if n["kind"] in ("sm", "blendtree") and n.get("graph"):
                walk(n["graph"], raw, inner, refs, mark)
            elif n["kind"] == "ref" and n.get("graph_ref") in extra:
                refs.setdefault(n["graph_ref"], []).append((frozenset(raw), inner))
        if mark:
            graph.pop("cast_sources", None)

    def weakest(modes):
        return "blocked" if all(x == "blocked" for x in modes) else (
            "scope" if all(x in ("scope", "blocked") for x in modes) else "")

    holds_cast(g)
    for sub in extra.values():
        holds_cast(sub)
    have_of = {name: (frozenset(), "") for name in extra}
    for _ in range(2 * len(extra) + 2):      # flags (before clearing) only grow: this settles
        refs: Dict[str, List[tuple]] = {}
        walk(g, frozenset(), "", refs, False)
        for name, sub in extra.items():
            walk(sub, *have_of[name], refs, False)
        new = {name: (frozenset.intersection(*[h for h, _ in refs[name]]), weakest([x for _, x in refs[name]]))
               if refs.get(name) else (frozenset(), "") for name in extra}
        if new == have_of:
            break
        have_of = new
    walk(g, frozenset(), "", {}, True)
    for name, sub in extra.items():
        walk(sub, *have_of[name], {}, True)
    return dict(count)


def translate(b: Dict, machine=None, name: str = "Translated.agx", reader=None, starts: Optional[Dict[str, str]] = None,
              state_tags: bool = False, complete: bool = False, taken=(), idles: Optional[Dict] = None):
    """(.agx model, report) for the state machine object `machine` (default: the graph's root, unwrapped).
    report["extra_graphs"] = {graph name: model} holds the shared parts, each its own .agx (<name>.agx).
    starts: {state machine name: state name} to start in instead of the machine's own start state.
    Each state keeps Skyrim's enter / exit events (report["sent_events"]: name -> count); state_tags adds an S2SSt<n>
    enter event to every state (report["state_tags"]: S2SSt<n> -> state name), for test builds that log the states.
    complete: also carry over what the dragon's translation leaves out: cyclic direction blends, transitions into a
    nested state (one copy of the target state per nested start), clip speeds, crops and foot sync, start variables,
    the events a state's modifiers send, and Starfield's own walking / turning variables in place of the events
    Skyrim's engine sends (ENGINE_CONDITIONS); report["clip_tags"] = {clip generator: its tag}, none in taken.
    idles (complete): {event: (soonest, latest) s} of the idles Skyrim's engine starts on a standing creature
    (skyrimidles.read), which the graph then starts itself."""
    t = Translator(b, reader, prefix=name.rsplit(".", 1)[0], starts=starts, state_tags=state_tags, complete=complete,
                   taken=taken, idles=idles)
    root = machine
    if root is None:
        root, _ = t._unwrap(b["root"])
    if t.N.get(root, {}).get("class") != "hkbStateMachine":
        raise ValueError(f"not a state machine: {t.N.get(root, {}).get('class')}")
    t.shared.discard(root)
    if complete and idles:
        t._plan_idles(root)
    g = t.machine(root)
    g["name"] = GRAPH_DIR + name
    while t.pending:
        gen = t.pending.pop(0)
        gname = t.graph_names[gen]
        if t.N[gen]["class"] == "hkbStateMachine":
            sub = t._machine_as_root(gen)
        else:
            nodes, links = [], []
            t._tree_node(gen, nodes, links, here=gen)
            sub = {"type": "blendtree", "nodes": nodes, "links": links}
        sub["name"] = GRAPH_DIR + gname + ".agx"
        t.extra[gname] = sub
    rep = t.report
    rep["no_foot_ik_states"] = mark_airborne(g, t.extra)
    rep["skyrim_flag_states"] = mark_skyrim_flags(g, t.extra)
    rep["empty_states"], rep["modifiers"] = dict(rep["empty_states"]), dict(rep["modifiers"].most_common(20))
    rep["events"], rep["behavior_refs"] = dict(rep["events"].most_common()), dict(rep["behavior_refs"])
    rep["sent_events"] = dict(rep["sent_events"].most_common())
    rep["extra_graphs"] = t.extra
    if complete:
        rep.update(engine_conditions=dict(rep["engine_conditions"]), start_variables=dict(rep["start_variables"]),
                   sync_tags=sorted(rep["sync_tags"]), clip_tags=dict(t.clip_tags))
    return g, rep


# What Skyrim's own damped / sampled variables are in Starfield, for every creature (a complete translation): speeds in
# m/s (Skyrim's units are 1/70 m), the walking direction 0..1 clockwise from ahead in both, the turn left to make as
# NPCHeadingOffset (radians, + right; Skyrim's TurnDelta: degrees, + left), the turn rate while moving as
# TurnDeltaSmoothed. staggerMagnitude (0..1, tested at .3 and .7) against Starfield's Small / Medium / Large as 0 / 1 / 2
# is unverified
_SPEED = {"variable": "Speed", "scale": 1.0 / 70.0}
CREATURE_VARIABLES = dict(
    {v: _SPEED for v in ("Speed", "SampledSpeed", "SpeedSampled", "SpeedDamped", "HorseSpeedSampled")},
    **{v: "Direction" for v in ("DirDamped", "DirectionDamped", "DirectionBlendA", "DirectionBlendB")},
    TurnDeltaDamped="TurnDeltaSmoothed", TurnDamped="TurnDeltaSmoothed",
    TurnDelta={"variable": "NPCHeadingOffset", "scale": -math.pi / 180.0},
    staggerMagnitude={"variable": "StaggerMagnitude", "scale": 2.1})


def drives(var: str) -> str:
    """The Starfield variable a creature graph's Skyrim variable becomes (CREATURE_VARIABLES), or ""."""
    s = CREATURE_VARIABLES.get(var, "")
    return s["variable"] if isinstance(s, dict) else s


def creature_variables(b: Dict, declared) -> Dict:
    """retarget's variables for creature behaviour b: CREATURE_VARIABLES the graph has, and a spare Starfield variable
    (SPARE_SYNC_VARIABLES) for each one a machine keeps its state in that Starfield does not declare."""
    out = {v: s for v, s in CREATURE_VARIABLES.items() if v in b["variables"]}
    spare = [s for s in SPARE_SYNC_VARIABLES if s.lower() in declared]
    for _o, n in sorted(b["nodes"].items()):
        k = n.get("sync_variable")
        if n["class"] == "hkbStateMachine" and n.get("start_mode") == "sync" and k is not None \
                and 0 <= k < len(b["variables"]):
            v = b["variables"][k]
            if v.lower() not in declared and v not in out and spare:
                out[v] = spare.pop(0)
    return out


def find_machine(b: Dict, name: str):
    for o, n in b["nodes"].items():
        if n["class"] == "hkbStateMachine" and n.get("name") == name:
            return o
    return None


def _at(points, v: float) -> float:
    """A blend input's weight at v (0..1 of its range): linear between its curve points, the end weights outside."""
    pts = sorted(points)
    if not pts:
        return 0.0
    if v <= pts[0][0]:
        return pts[0][1]
    for (x0, w0), (x1, w1) in zip(pts, pts[1:]):
        if v <= x1:
            return w0 if x1 == x0 else w0 + (w1 - w0) * (v - x0) / (x1 - x0)
    return pts[-1][1]


def events_to_conditions(g: Dict, conditions: Dict[str, str]) -> int:
    """Transitions on an event named in conditions {lower-case event: condition} take the condition instead, in place
    (nested graphs too); returns how many."""
    count, links = 0, []
    for n in g.get("nodes", []):
        if isinstance(n.get("graph"), dict):
            count += events_to_conditions(n["graph"], conditions)
    for frm, to, p in g.get("links", []):
        told = conditions.get((p.get("event") or "").lower())
        if told:
            own = p.get("condition")
            p = dict(p, event="", condition=f"({own}) !ampersand! {told}" if own else told)
            count += 1
        links.append((frm, to, p))
    g["links"] = links
    return count


def abs_sine_curves(curves, steps: int = 8):
    """A blend's curves moved onto a signed variable whose sine's size is the old variable: new point x (0..1 of
    -1..1) gives the old value |sin(90 deg * (2x - 1))|. Skyrim's FlightPitchBlend is fabs(MoveDirZ), the sine of the
    path's angle; Starfield's VerticalDirection is the angle over 90 degrees, -1..1 (flight_graph.pitch_curves)."""
    xs = [k / (2 * steps) for k in range(2 * steps + 1)]
    old = [abs(math.sin(math.pi / 2 * (2 * x - 1))) for x in xs]
    return [[(round(x, 6), round(_at(c, v), 6)) for x, v in zip(xs, old)] for c in curves]


def declared_variables(xtbl: bytes) -> set:
    """Lower-case names in Starfield's anim_variables.xtbl (<name0> name, <name1> type)."""
    return {m.lower() for m in re.findall(r"<name0>([^<]+)</name0>", xtbl.decode("utf-8", "replace"))}


def declared_types(xtbl: bytes) -> Dict[str, str]:
    """Lower-case name -> type ("Float", "Integer", "Boolean", "Vector"...) from Starfield's anim_variables.xtbl."""
    return {m.group(1).lower(): m.group(2) for m in
            re.finditer(r"<name0>([^<]+)</name0>\s*<name1>([^<]+)</name1>", xtbl.decode("utf-8", "replace"))}


_OPS = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, "!greaterthan!": lambda a, b: a > b,
        "!lessthan!": lambda a, b: a < b, "!greaterthan!=": lambda a, b: a >= b, "!lessthan!=": lambda a, b: a <= b}


_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER = re.compile(r"-?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")
_COMPARE = re.compile(r"\s*(!greaterthan!=|!lessthan!=|!greaterthan!|!lessthan!|!=|=)\s*")


def _split_top(s: str, sep: str) -> List[str]:
    """s split at sep where no parenthesis is open."""
    out, depth, last, i = [], 0, 0, 0
    while i < len(s):
        if s[i] == "(":
            depth += 1
        elif s[i] == ")":
            depth -= 1
        elif depth == 0 and s.startswith(sep, i):
            out.append(s[last:i])
            i += len(sep)
            last = i
            continue
        i += 1
    return out + [s[last:]]


def _bracketed(s: str) -> bool:
    """Whether one pair of parentheses holds all of s."""
    if not (s.startswith("(") and s.endswith(")")):
        return False
    depth = 0
    for i, c in enumerate(s):
        depth += (c == "(") - (c == ")")
        if depth == 0:
            return i == len(s) - 1
    return False


def _names(cond: str) -> List[str]:
    return _NAME.findall(re.sub(r"![a-z]+!", " ", cond))


def _decide(cond: str, frozen) -> Optional[str]:
    """cond (agx spelling) with each term on a frozen variable decided: the condition left, "" if it always holds,
    None if it never does. frozen(name) -> start value, or None for a variable the game knows. Parentheses are
    followed; a comparison between a frozen variable and one the game knows keeps the known one against the frozen
    one's value (the horse's "Speed < fMinSpeed")."""
    cond = cond.strip()
    if not any(frozen(n) is not None for n in _names(cond)):
        return cond
    alts = _split_top(cond, "|")
    if len(alts) > 1:
        kept = []
        for a in alts:
            d = _decide(a, frozen)
            if d == "":
                return ""
            if d is not None:
                kept.append(d)
        return " | ".join(kept) if kept else None
    terms = _split_top(cond, "!ampersand!")
    if len(terms) > 1:
        kept = []
        for t in terms:
            d = _decide(t, frozen)
            if d is None:
                return None
            if d:
                kept.append(f"({d})" if len(_split_top(d, "|")) > 1 and len(terms) > 1 else d)
        if len(kept) == 1 and _bracketed(kept[0]):
            return kept[0][1:-1].strip()
        return " !ampersand! ".join(kept)
    if _bracketed(cond):
        return _decide(cond[1:-1], frozen)
    if cond.startswith("!") and not re.match(r"![a-z]+!", cond):
        raise ValueError(f"condition {cond!r}: cannot decide a negation on a variable Starfield does not have")

    def side(x):                                             # (value, None) or (None, text of what the game knows)
        x = x.strip()
        if _NUMBER.fullmatch(x):
            return float(x), None
        if _NAME.fullmatch(x):
            v = frozen(x)
            return (v, None) if v is not None else (None, x)
        raise ValueError(f"condition {cond!r}: cannot decide {x!r} on a variable Starfield does not have")
    parts = _COMPARE.split(cond)
    if len(parts) == 1:
        return "" if side(cond)[0] else None
    if len(parts) != 3:
        raise ValueError(f"condition {cond!r}: cannot decide it on a variable Starfield does not have")
    (va, na), (vb, nb) = side(parts[0]), side(parts[2])
    if na is None and nb is None:
        return "" if _OPS[parts[1]](va, vb) else None
    return f"{na if na is not None else format(va, 'g')} {parts[1]} {nb if nb is not None else format(vb, 'g')}"


def _freeze_tree(graph: Dict, frozen, counts: Counter):
    nodes, links = graph["nodes"], graph["links"]
    pick = {}
    for i, n in enumerate(nodes):
        v = n.get("variable")
        if n.get("kind") not in ("switch", "blend") or not v or frozen(v) is None:
            continue
        kids = {p["input"]: frm for frm, to, p in links if to == i and p.get("data")}
        if not kids:
            continue
        val = frozen(v)
        if n["kind"] == "switch":
            k = int(val) if int(val) in kids else min(kids)
        else:
            lo, hi = n.get("range") or (0.0, 1.0)
            x = (val - lo) / (hi - lo) if hi != lo else 0.0
            curves = n.get("curves")
            if curves:
                w = [_at(c, x) for c in curves]
                k = max((j for j in kids if j < len(w)), key=lambda j: (w[j], -j))
            else:
                k = min(kids)
        pick[i] = kids[k]
        counts[v] += 1
    if not pick:
        return

    def res(i):
        seen = set()
        while i in pick and i not in seen:
            seen.add(i)
            i = pick[i]
        return i
    kept = [(res(frm), to, p) for frm, to, p in links if to not in pick]
    root = res(0)
    up = {}
    for frm, to, _p in kept:
        up.setdefault(to, []).append(frm)
    order, todo = [], [root]
    while todo:
        i = todo.pop(0)
        if i in order:
            continue
        order.append(i)
        todo += sorted(up.get(i, []))
    order = [root] + sorted(i for i in order if i != root)
    new = {old: k for k, old in enumerate(order)}
    graph["nodes"] = [nodes[i] for i in order]
    graph["links"] = [(new[f], new[t], p) for f, t, p in kept if f in new and t in new]


def freeze_undeclared(g: Dict, declared, initial: Dict) -> Counter:
    """Hold every variable Starfield does not declare at its Skyrim start value, in place (nested graphs too).
    Starfield's graphs read only the variables its anim_variables.xtbl declares (404 in 1.16; SAM merges no
    variables), and a blend tree switching on one it lacks closed the game as the graph started (the dragon's
    BLD_Flight_Default_Flap on iInjured, docs/spikes/dragon-expected-behaviour.md, 2026-12-16). So a switch becomes
    the branch it picks at that value, a blend the input weighed most there (the rest is dropped; a blend tree's
    node 0 stays its output), and a transition condition is decided on it: the term goes if it holds, the transition
    if it cannot. declared: lower-case names the game has (declared_variables); initial: {Skyrim name: start value}.
    Returns how often each variable was held."""
    counts = Counter()

    def frozen(name):
        if not name or name.lower() in declared or name.lower() in GRAPH_BUILTINS:
            return None
        return float(initial.get(name, 0) or 0)

    def walk(graph):
        if graph.get("type") == "blendtree":
            _freeze_tree(graph, frozen, counts)
        v = graph.get("start_variable")
        if v and frozen(v) is not None:                      # a start variable: the state its start value names
            for k in ("start_variable", "start_method", "start_keep"):
                graph.pop(k, None)
            graph["default"] = next((i for i, n in enumerate(graph["nodes"]) if n.get("user_id") == int(frozen(v))),
                                    graph.get("default", 0))
            counts[v] += 1
        for n in graph.get("nodes", []):
            if isinstance(n.get("graph"), dict):
                walk(n["graph"])
        if graph.get("type") != "blendtree":
            links = []
            for frm, to, p in graph.get("links", []):
                c = p.get("condition")
                if c:
                    d = _decide(c, frozen)
                    if d != c:
                        counts.update(n for n in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", re.sub(r"![a-z]+!", " ", c))
                                      if frozen(n) is not None)
                    if d is None:
                        continue
                    p = dict(p, condition=d)
                links.append((frm, to, p))
            graph["links"] = links
    walk(g)
    return counts


def variables_read(g: Dict) -> set:
    """The variable names a translated graph model reads: blend / switch variables and the names in link conditions
    (nested graphs too)."""
    out = set()

    def walk(graph):
        for n in graph.get("nodes", []):
            if isinstance(n.get("graph"), dict):
                walk(n["graph"])
            if n.get("variable"):
                out.add(n["variable"])
        if graph.get("start_variable"):
            out.add(graph["start_variable"])
        for link in graph.get("links", []):
            props = link[2] if len(link) > 2 else {}
            out.update(w for w in re.findall(r"[A-Za-z_]\w*", props.get("condition") or "")
                       if w not in ("lessthan", "greaterthan", "ampersand"))

    walk(g)
    return out


def retarget(g: Dict, variables: Dict) -> Counter:
    """Rename the graph's variables (blends, switches, conditions; nested graphs too) in place to the ones Starfield
    sets: variables = {Skyrim name: Starfield name, or {"variable", "range", "curve": "abs_sine", "scale"}}; scale is what
    a Skyrim value is multiplied by to give Starfield's (a speed in units / s: 1/70), on blend ranges and on the
    numbers conditions compare the variable with; a negative one turns the blend around. Skyrim computes
    its damped / blended variables in modifiers this translator leaves out (TurnDeltaDamped, FlightPitchBlend), so
    without this a blend sits at its default forever. Returns how often each name was replaced."""
    counts = Counter()
    names = {k: (v if isinstance(v, str) else v["variable"]) for k, v in variables.items()}
    scales = {k: v["scale"] for k, v in variables.items() if isinstance(v, dict) and v.get("scale")}
    turned = {"!greaterthan!": "!lessthan!", "!lessthan!": "!greaterthan!"}

    def scaled(cond):
        for name, k in scales.items():
            def one(m, k=k):
                op = m.group(2)
                if k < 0:
                    op = re.sub(r"^!(?:greaterthan|lessthan)!", lambda o: turned[o.group(0)], op)
                return f"{m.group(1)} {op} {float(m.group(3)) * k:.4g}"
            cond = re.sub(r"\b(" + re.escape(name) + r")" + _COMPARE.pattern + "(" + _NUMBER.pattern + ")", one, cond)
        return cond

    def walk(graph):
        for n in graph.get("nodes", []):
            if isinstance(n.get("graph"), dict):
                walk(n["graph"])
            v = n.get("variable")
            if v not in variables:
                continue
            spec = variables[v]
            n["variable"] = names[v]
            if isinstance(spec, dict) and n.get("kind") == "blend":
                if spec.get("curve") == "abs_sine" and n.get("curves"):
                    n["curves"] = abs_sine_curves(n["curves"])
                if spec.get("range"):
                    n["range"] = tuple(float(x) for x in spec["range"])
                k = spec.get("scale")
                if k:
                    lo, hi = (x * k for x in n.get("range", (0.0, 1.0)))
                    if lo > hi:
                        lo, hi = hi, lo
                        n["curves"] = [[(1.0 - x, w) for x, w in reversed(c)] for c in n["curves"]] \
                            if n.get("curves") else n.get("curves")
                    n["range"] = (lo, hi)
            counts[v] += 1
        v = graph.get("start_variable")
        if v in names:
            graph["start_variable"] = names[v]
            counts[v] += 1
        links = []
        for frm, to, props in graph.get("links", []):
            c = props.get("condition")
            if c:
                was, c = c, scaled(c)
                if was != c:
                    props = dict(props, condition=c)
                new = re.sub(r"[A-Za-z_][A-Za-z0-9_]*", lambda m: names.get(m.group(0), m.group(0)), c)
                if new != c:
                    counts.update(w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", c) if w in names)
                    props = dict(props, condition=new)
            links.append((frm, to, props))
        graph["links"] = links
    walk(g)
    return counts
