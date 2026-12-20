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


def condition(expr: Optional[str]) -> str:
    """Skyrim expression -> the .agx spelling seen in Starfield's graphs."""
    if not expr:
        return ""
    s = expr.replace("&&", " !ampersand! ").replace("||", " | ").replace("==", "=")
    s = re.sub(r">=", " !greaterthan!= ", s)
    s = re.sub(r"<=", " !lessthan!= ", s)
    s = s.replace(">", " !greaterthan! ").replace("<", " !lessthan! ")
    return re.sub(r"\s+", " ", s).strip()


class Translator:
    def __init__(self, b: Dict, reader=None, prefix: str = "Graph", starts: Optional[Dict[str, str]] = None,
                 state_tags: bool = False):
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
            mods += [self.N[ch]["class"] for ch in gens if "Modifier" in self.N[ch]["class"]]
            nxt = [ch for ch in gens if "Modifier" not in self.N[ch]["class"]]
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
        if self.state_tags:
            tag = f"S2SSt{len(self.report['state_tags'])}"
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
            nodes.append({"kind": "anim", "tag": n.get("name")})
            self.report["clip_states"] += 1
            self.report["tags"][n.get("name")] = n.get("animation")
        elif c == "hkbStateMachine":
            nodes.append({"kind": "sm", "name": n.get("name"), "graph": self.machine(gen)})
        elif c == "hkbBlenderGenerator" and not self._parametric(n):
            # a non-parametric blender layers its children, each at its own weight (Skyrim's BLD_Hover: the body
            # machine and the neck machine, both weight 1): Starfield's Layer blend, Param = the child's weight
            # (28 shipped Layer blends; 1stperson_gun's Idle 1 / Sighted 0). Bone masks have no counterpart here
            # (unresolved): a layer covers the whole body. Before 2026-12-18 these became Standard blends with only
            # the first input on, so the dragon's neck machine (where the breath starts) never ran (run 32)
            kids = [self.N[ch] for ch in n.get("blend_children", []) if ch in self.N]
            nodes.append({"kind": "blend", "name": n.get("name") or "", "variable": "", "variable_type": "Layer",
                          "inputs": [f"input{i}" for i in range(len(kids))],
                          "input_params": [f"{k.get('weight', 0.0):g}" for k in kids]})
            self.report["blends"] += 1
            self.report["layer_blends"] = self.report.get("layer_blends", 0) + 1
            for i, k in enumerate(kids):
                child = self._tree_node(k.get("generator"), nodes, links)
                links.append((child, idx, {"data": True, "input": i}))
        elif c == "hkbBlenderGenerator":
            kids = [self.N[ch] for ch in n.get("blend_children", []) if ch in self.N]
            params = [k.get("weight", 0.0) for k in kids]
            var = self._bound(gen, "blendParameter")
            if not var:
                self.report["blends_without_variable"] += 1
            lo, hi = (min(params), max(params)) if params and max(params) > min(params) else (0.0, 1.0)
            # curve points are on the 0..1 scale of the node's range (Starfield's own: Speed 0..8, NPCHeadingOffset
            # -2..2 and TurnDeltaSmoothed -90..90 all have points 0..1; verified 2026-12-16, Creature_Flying.agx)
            norm = [(p - lo) / (hi - lo) for p in params]
            nodes.append({"kind": "blend", "name": n.get("name") or "", "variable": var, "range": (lo, hi),
                          "inputs": [f"input{i}" for i in range(len(kids))],
                          "curves": self._hats(norm) if len(set(params)) == len(params) else None})
            self.report["blends"] += 1
            for i, k in enumerate(kids):
                child = self._tree_node(k.get("generator"), nodes, links)
                links.append((child, idx, {"data": True, "input": i}))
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

    def machine(self, sm) -> Dict:
        n = self.N[sm]
        self.report["machines"] += 1
        states = [s for s in n["states"] if s in self.N]
        start = n["start_state"]
        want = self.starts.get(n.get("name"))
        if want:
            by_name = {self.N[s].get("name"): self.N[s]["state_id"] for s in states}
            if want not in by_name:
                raise ValueError(f"{n.get('name')}: no state {want} (has {sorted(by_name)})")
            start = by_name[want]
        states.sort(key=lambda s: self.N[s]["state_id"] != start)           # start state first
        index = {self.N[s]["state_id"]: i for i, s in enumerate(states)}
        nodes, links = [], []
        for s in states:
            st = self.N[s]
            self.report["states"] += 1
            gen, mods = self._unwrap(st.get("generator"))
            self.report["modifiers"].update(mods)
            c = self.N.get(gen, {}).get("class")
            # a state that plays a blend tree holds it (NT_BLEND_TREE_EMBEDDED), shared or not: shipped graphs have 295
            # such states and almost no state that is a graph ref to a blend tree; in game (2026-12-17) the dragon's
            # graph-ref Flap state stalled on re-entry (graph stepping, no motion, no clip markers)
            ref = None if c in ("hkbBlenderGenerator", "hkbManualSelectorGenerator") else self._ref_node(gen, None)
            if ref is not None:
                nodes.append(ref)
            elif c == "hkbClipGenerator":
                tag = self.N[gen].get("name") or st.get("name")
                nodes.append({"kind": "anim", "tag": tag})
                self.report["clip_states"] += 1
                self.report["tags"][tag] = self.N[gen].get("animation")
            elif c == "hkbStateMachine":
                nodes.append({"kind": "sm", "name": self.N[gen].get("name") or st.get("name"),
                              "graph": self.machine(gen)})
            elif c in ("hkbBlenderGenerator", "hkbManualSelectorGenerator"):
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

        def add(frm, t):
            to = index.get(t["to_state"])
            if to is None:
                return
            ev = self.E[t["event"]] if 0 <= t["event"] < len(self.E) else ""
            props = {"event": ev, "condition": condition(t.get("condition_expr")), "blend": self._blend(t.get("effect"))}
            if props["condition"]:
                self.report["conditions"] += 1
            if ev:
                self.report["events"][ev] += 1
            links.append((frm, to, props))
            self.report["links"] += 1
        for i, s in enumerate(states):
            for t in (self.N.get(self.N[s].get("transitions"), {}).get("transitions") or []):
                add(i, t)
        for t in (self.N.get(n.get("wildcard"), {}).get("transitions") or []):
            for i in range(len(states)):
                if index.get(t["to_state"]) != i:
                    add(i, t)
                    self.report["wildcard_links"] += 1
        out = {"nodes": nodes, "links": links}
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
              state_tags: bool = False):
    """(.agx model, report) for the state machine object `machine` (default: the graph's root, unwrapped).
    report["extra_graphs"] = {graph name: model} holds the shared parts, each its own .agx (<name>.agx).
    starts: {state machine name: state name} to start in instead of the machine's own start state.
    Each state keeps Skyrim's enter / exit events (report["sent_events"]: name -> count); state_tags adds an S2SSt<n>
    enter event to every state (report["state_tags"]: S2SSt<n> -> state name), for test builds that log the states."""
    t = Translator(b, reader, prefix=name.rsplit(".", 1)[0], starts=starts, state_tags=state_tags)
    root = machine
    if root is None:
        root, _ = t._unwrap(b["root"])
    if t.N.get(root, {}).get("class") != "hkbStateMachine":
        raise ValueError(f"not a state machine: {t.N.get(root, {}).get('class')}")
    t.shared.discard(root)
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
    return g, rep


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


_TERM = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:(!greaterthan!=|!lessthan!=|!greaterthan!|!lessthan!|!=|=)"
                   r"\s*(-?[0-9.]+))?\s*$")
_OPS = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, "!greaterthan!": lambda a, b: a > b,
        "!lessthan!": lambda a, b: a < b, "!greaterthan!=": lambda a, b: a >= b, "!lessthan!=": lambda a, b: a <= b}


def _decide(cond: str, frozen) -> Optional[str]:
    """cond (agx spelling) with each term on a frozen variable decided: the condition left, "" if it always holds,
    None if it never does. frozen(name) -> start value, or None for a variable the game knows."""
    keep = []
    for alt in cond.split(" | "):
        terms, dead = [], False
        for term in alt.split(" !ampersand! "):
            names = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", re.sub(r"![a-z]+!", " ", term))
            if not any(frozen(n) is not None for n in names):
                terms.append(term.strip())
                continue
            m = _TERM.match(term)
            if not m:
                raise ValueError(f"condition {cond!r}: cannot decide {term!r} on a variable Starfield does not have")
            v = frozen(m.group(1))
            ok = bool(v) if m.group(2) is None else _OPS[m.group(2)](v, float(m.group(3)))
            if not ok:
                dead = True
                break
        if dead:
            continue
        if not terms:
            return ""
        keep.append(" !ampersand! ".join(terms))
    return " | ".join(keep) if keep else None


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
        if not name or name.lower() in declared:
            return None
        return float(initial.get(name, 0) or 0)

    def walk(graph):
        if graph.get("type") == "blendtree":
            _freeze_tree(graph, frozen, counts)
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
        for link in graph.get("links", []):
            props = link[2] if len(link) > 2 else {}
            out.update(w for w in re.findall(r"[A-Za-z_]\w*", props.get("condition") or "")
                       if w not in ("lessthan", "greaterthan", "ampersand"))

    walk(g)
    return out


def retarget(g: Dict, variables: Dict) -> Counter:
    """Rename the graph's variables (blends, switches, conditions; nested graphs too) in place to the ones Starfield
    sets: variables = {Skyrim name: Starfield name, or {"variable", "range", "curve": "abs_sine"}}. Skyrim computes
    its damped / blended variables in modifiers this translator leaves out (TurnDeltaDamped, FlightPitchBlend), so
    without this a blend sits at its default forever. Returns how often each name was replaced."""
    counts = Counter()
    names = {k: (v if isinstance(v, str) else v["variable"]) for k, v in variables.items()}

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
            counts[v] += 1
        links = []
        for frm, to, props in graph.get("links", []):
            c = props.get("condition")
            if c:
                new = re.sub(r"[A-Za-z_][A-Za-z0-9_]*", lambda m: names.get(m.group(0), m.group(0)), c)
                if new != c:
                    counts.update(w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", c) if w in names)
                    props = dict(props, condition=new)
            links.append((frm, to, props))
        graph["links"] = links
    walk(g)
    return counts
