"""Skyrim behaviour graphs (hk_2010.2.0-r1 .hkx, hkbBehaviorGraph): read the structure a translator / generator needs.

Layouts (64-bit Skyrim SE; offsets are the game's). Worked out 2026-10-19 from the data: pointer fixups inside each
object tell which field points to what (state list, generator, clip path, string arrays), and integers were checked
against those (a transition's toStateId names a state of its machine). Verified by `checks` over the 118 vanilla
behaviour graphs Pandora ships as templates (they carry 8 extra leading bytes per object: `bias`, detected per file
from hkRootLevelContainer's first pointer). Fields not listed here are not read.
  hkbNode (all generators / modifiers): variableBindingSet ptr @16, name char* @56
  hkbBehaviorGraph: rootGenerator @128, data (hkbBehaviorGraphData) @136
  hkbBehaviorGraphData: variableInfos @32, characterPropertyInfos @48, eventInfos @64, stringData @120
  hkbBehaviorGraphStringData: eventNames @16, attributeNames @32, variableNames @48, characterPropertyNames @64
  hkbStateMachine: eventToSendWhenStateOrTransitionChanges.id @72, startStateId @104, returnToPreviousStateEventId
    @108, randomTransitionEventId @112, transitionToNextHigherStateEventId @116, ...LowerStateEventId @120,
    syncVariableIndex @124, wrapAroundStateId u8 @132, maxSimultaneousTransitions i8 @133, startStateMode u8 @134,
    selfTransitionMode u8 @135, states (ptr array) @144, wildcardTransitions @160
  hkbStateMachineStateInfo: enterNotifyEvents @64, exitNotifyEvents @72, transitions @80, generator @88, name @96,
    stateId @104, probability f32 @108, enable u8 @112
  hkbStateMachineTransitionInfoArray: transitions (inline array of 72-byte records) @16; record: triggerInterval
    (enterEventId, exitEventId, enterTime, exitTime) @0, initiateInterval @16, transition (effect) ptr @32,
    condition ptr @40, eventId @48, toStateId @52, fromNestedStateId @56, toNestedStateId @60, priority i16 @64,
    flags i16 @66
  hkbClipGenerator: animationName @72, triggers @80, cropStart @88, cropEnd @92, startTime @96, playbackSpeed @100,
    enforcedDuration @104, userControlledTimeFraction @108, animationBindingIndex i16 @112, mode u8 @114,
    flags u8 @115
  hkbBlenderGenerator: blendParameter f32 @76, flags i16 @90 (16 = parametric), children (ptr array) @96;  hkbBlenderGeneratorChild: generator @48,
    boneWeights ptr @56 (hkbBoneWeightArray: f32 per bone @48), weight f32 @64
  BSEventOnDeactivateModifier: enable u8 @72, event id i32 @80
  hkbBehaviorReferenceGenerator: behaviorName char* @72 (e.g. Behaviors\\QuadrupedBehavior.hkx)
  hkbVariableBindingSet: bindings (40-byte records: memberPath char* @0, variableIndex i32 @28, bindingType i8 @33)
  hkbExpressionDataArray: 24-byte records @16 (expression char* @0, eventMode i8 @16); hkbEvaluateExpressionModifier:
    enable u8 @72, expressions @80; hkbEventDrivenModifier: modifier @80, activate / deactivate event i32 @88 / @92,
    activeByDefault u8 @96
  hkbClipTriggerArray: triggers @16 (32-byte records: localTime f32 @0, event id i32 @8, payload ptr @16, flags u8
    @24..26);  hkbStringEventPayload: data char* @16 (2026-11-16, supported, not yet checked on game data)
Every other object is kept generically: its class, name (when it is an hkbNode) and the objects it points to, in
field order, so the whole tree can be walked.
"""
import struct
from typing import Dict, List, Optional

from . import hkpackfile

NODE_NAME, NODE_BINDINGS = 56, 16
TRANSITION_SIZE = 72
EXPRESSION_SIZE = 24
EVENT_PROPERTY_SIZE = 16
TRIGGER_SIZE = 32
BINDING_SIZE = 40
CLIP_MIRROR = 4                     # hkbClipGenerator flags bit: the clip is played mirrored (2026-12-14: set on the
                                    # 15 [Mirrored] clips of bear / wolf / giant / horse and the bear's GetUpRight)
SM_MODES = {0: "default", 1: "sync", 2: "random", 3: "chooser"}


class BehaviorError(ValueError):
    pass


class _Reader:
    def __init__(self, data: bytes):
        if data[:8] != hkpackfile.MAGIC:
            raise BehaviorError("not a Havok binary packfile")
        self.pf = hkpackfile.Packfile(data)
        if self.pf.ptr_size != 8:
            raise BehaviorError("only 64-bit (SE) behaviour files are read")
        s = self.pf.data_section
        self.s = s
        self.objs = sorted(self.pf.objects())
        self.cls = {o: c for o, c in self.objs}
        self.ends = {o: e for (o, _), e in zip(self.objs, [o for o, _ in self.objs[1:]] + [s.end])}
        self.ptr = {k: v for k, v in s.local.items()}
        self.ptr.update({k: v[1] for k, v in s.glob.items() if v[0] == self.pf.sections.index(s)})
        root = next((o for o, c in self.objs if c == "hkRootLevelContainer"), None)
        self.bias = 0
        if root is not None and root not in self.ptr and root + 8 in self.ptr:
            self.bias = 8                                  # Pandora's template copies

    def at(self, o, off):
        return o + self.bias + off

    def p(self, o, off) -> Optional[int]:
        return self.ptr.get(self.at(o, off))

    def u(self, fmt, o, off):
        return self.pf.unpack(fmt, self.at(o, off))

    def cstr(self, t) -> Optional[str]:
        if t is None:
            return None
        a = self.s.start + t
        e = self.pf.data.find(b"\0", a, min(a + 512, self.s.start + self.s.end))
        if e < a:
            return None
        b = self.pf.data[a:e]
        return b.decode("latin-1") if all(32 <= c < 127 for c in b) else None

    def string(self, o, off):
        return self.cstr(self.p(o, off))

    def array(self, o, off):
        """(element data offset, count) of the hkArray at o + off."""
        d = self.p(o, off)
        n, = self.u("<i", o, off + 8)
        return d, (n if d is not None else 0)

    def ptr_array(self, o, off) -> List[Optional[int]]:
        d, n = self.array(o, off)
        return [self.ptr.get(d + 8 * k) for k in range(n)] if d is not None else []

    def string_array(self, o, off) -> List[str]:
        d, n = self.array(o, off)
        return [self.cstr(self.ptr.get(d + 8 * k)) or "" for k in range(n)] if d is not None else []

    def children(self, o) -> List[int]:
        """Objects this object points to, in field order (object range only, so arrays written after it count)."""
        out = []
        for k in sorted(x for x in self.ptr if o <= x < self.ends[o]):
            t = self.ptr[k]
            if t in self.cls and t != o and t not in out:
                out.append(t)
        return out


def _bindings(r: _Reader, o) -> List[dict]:
    bs = r.p(o, NODE_BINDINGS)
    if bs is None or r.cls.get(bs) != "hkbVariableBindingSet":
        return []
    d, n = r.array(bs, 16)
    out = []
    for k in range(n if d is not None else 0):
        b = d + BINDING_SIZE * k
        path = r.cstr(r.ptr.get(b))
        var, = r.pf.unpack("<i", b + 28)
        kind, = r.pf.unpack("<b", b + 33)
        out.append({"member": path, "variable": var, "kind": "character_property" if kind == 1 else "variable"})
    return out


VARIABLE_REAL = 4                                    # hkbVariableInfo type: 0 bool, 1-3 int8/16/32, 4 real, 5+ pointer...


def _initial_values(r, gd, count: int) -> List:
    """Each variable's start value (hkbBehaviorGraphData.variableInitialValues' word values, a float for a real
    variable by variableInfos' type): what the graph reads until something sets the variable. Verified on Skyrim's
    dragonbehavior.hkx (2026-12-16): defaultBlend 0.6, MaxSpeed 7500.0, iState_DragonHovering 2, iInjured 0;
    infos are 6 bytes (role, flags, type at 4). Zeros when the file has none."""
    vi = r.p(gd, 112) if gd is not None else None
    if vi is None or r.cls.get(vi) != "hkbVariableValueSet":
        return [0] * count
    d, n = r.array(vi, 16)
    di, ni = r.array(gd, 32)
    out = []
    for k in range(count):
        if d is None or k >= n:
            out.append(0)
            continue
        real = di is not None and k < ni and r.pf.unpack("<b", di + 6 * k + 4)[0] == VARIABLE_REAL
        out.append(r.pf.unpack("<f" if real else "<i", d + 4 * k)[0])
    return out


def read(data: bytes) -> Dict:
    """{"name", "events": [...], "variables": [...], "initial_values": [...], "character_properties": [...], "root": obj id, "nodes":
    {obj id: {...}}, "bias", "checks": [...]} for the first hkbBehaviorGraph in the file."""
    r = _Reader(data)
    graphs = [o for o, c in r.objs if c == "hkbBehaviorGraph"]
    if not graphs:
        raise BehaviorError("no hkbBehaviorGraph (" + ", ".join(sorted(set(r.cls.values()))[:8]) + " ...)")
    g = graphs[0]
    gd = r.p(g, 136)
    sd = r.p(gd, 120) if gd is not None else None
    if sd is None or r.cls.get(sd) != "hkbBehaviorGraphStringData":
        sd = next((o for o, c in r.objs if c == "hkbBehaviorGraphStringData"), None)
    events = r.string_array(sd, 16) if sd is not None else []
    variables = r.string_array(sd, 48) if sd is not None else []
    props = r.string_array(sd, 64) if sd is not None else []
    initial = _initial_values(r, gd, len(variables))
    nodes, checks = {}, []
    for o, c in r.objs:
        n = {"class": c, "children": r.children(o)}
        if c.startswith(("hkb", "BS")) and c not in ("hkbBehaviorGraphStringData", "hkbBehaviorGraphData",
                                                     "hkbVariableValueSet", "hkbVariableBindingSet",
                                                     "hkbStateMachineTransitionInfoArray", "hkbClipTriggerArray",
                                                     "hkbStateMachineEventPropertyArray", "hkbBoneWeightArray",
                                                     "hkbBoneIndexArray", "hkbExpressionDataArray",
                                                     "hkbStringEventPayload", "hkbExpressionCondition",
                                                     "hkbBlendingTransitionEffect", "hkbCharacterStringData",
                                                     "hkbProjectStringData", "hkbCharacterData", "hkbProjectData"):
            n["name"] = r.string(o, NODE_NAME)
            b = _bindings(r, o)
            if b:
                n["bindings"] = b
        if c == "hkbStateMachine":
            n.update(start_state=r.u("<i", o, 104)[0], wildcard=r.p(o, 160),
                     states=[x for x in r.ptr_array(o, 144) if x is not None],
                     start_mode=SM_MODES.get(r.u("<B", o, 134)[0]), self_transition=r.u("<B", o, 135)[0],
                     sync_variable=r.u("<i", o, 124)[0])
        elif c == "hkbStateMachineStateInfo":
            n.update(name=r.string(o, 96), state_id=r.u("<i", o, 104)[0], generator=r.p(o, 88),
                     transitions=r.p(o, 80), enter_events=r.p(o, 64), exit_events=r.p(o, 72),
                     enable=bool(r.u("<B", o, 112)[0]))
        elif c == "hkbStateMachineTransitionInfoArray":
            d, cnt = r.array(o, 16)
            tr = []
            for k in range(cnt if d is not None else 0):
                b = d + TRANSITION_SIZE * k
                ev, to, fnest, tnest = r.pf.unpack("<4i", b + 48)
                prio, flags = r.pf.unpack("<hH", b + 64)
                cond = r.ptr.get(b + 40)
                tr.append({"event": ev, "to_state": to, "to_nested": tnest, "from_nested": fnest, "priority": prio,
                           "flags": flags, "effect": r.ptr.get(b + 32), "condition": cond,
                           "condition_expr": r.cstr(r.ptr.get(r.at(cond, 16))) if cond is not None else None})
            n["transitions"] = tr
        elif c == "hkbClipGenerator":
            crop0, crop1, start, speed = r.u("<4f", o, 88)
            n.update(animation=r.string(o, 72), triggers=r.p(o, 80), crop=(crop0, crop1), start_time=start,
                     speed=speed, mode=r.u("<B", o, 114)[0], mirror=bool(r.u("<B", o, 115)[0] & CLIP_MIRROR))
        elif c == "hkbBlenderGenerator":
            # flags i16 @90 (indexOfSyncMasterChild i16 @88): FLAG_PARAMETRIC_BLEND 16. Verified 2026-12-18 on
            # DragonBehavior.hkx: BLD_Hover (body + neck layers, both weight 1, bone masks) has 0, the turn blend
            # BLD_Hover_Enter_Default 49 (sync | parametric | pose matching)
            n.update(blend_parameter=r.u("<f", o, 76)[0], blend_children=[x for x in r.ptr_array(o, 96) if x],
                     blend_flags=r.u("<h", o, 90)[0])
        elif c == "hkbBehaviorReferenceGenerator":
            n.update(behavior=r.string(o, 72))
        elif c == "hkbBlenderGeneratorChild":
            # boneWeights (hkbBoneWeightArray: hkArray<f32> @48) @56: per bone of the skeleton, how much this child
            # moves it (2026-12-21, trollbehavior.hkx: the combat idle over the turn weighs five spine bones of 55)
            n.update(generator=r.p(o, 48), weight=r.u("<f", o, 64)[0])
            bw = r.p(o, 56)
            if bw is not None and r.cls.get(bw) == "hkbBoneWeightArray":
                d, cnt = r.array(bw, 48)
                if d is not None and cnt > 0:
                    n["bone_weights"] = list(r.pf.unpack(f"<{cnt}f", d))
        elif c == "BSEventOnDeactivateModifier":
            # hkbModifier: enable u8 @72; the event it sends when its state ends, id i32 @80 (2026-12-21, the troll's
            # attackStop_OnDeactivateModifier: 104 = attackStop)
            n.update(enable=bool(r.u("<B", o, 72)[0]), event=r.u("<i", o, 80)[0])
        elif c == "hkbClipTriggerArray":
            # triggers (hkArray @16) of 32-byte hkbClipTrigger: localTime f32 @0, event (hkbEventProperty: id i32 @8,
            # payload ptr @16), relativeToEndOfClip u8 @24, acyclic @25, isAnnotation @26 (2026-11-16, smithing_probe;
            # supported: hk_2010 class layout, checked on data by the event ids landing in the event list)
            d, cnt = r.array(o, 16)
            n["triggers"] = []
            for k in range(cnt if d is not None else 0):
                b = d + TRIGGER_SIZE * k
                t, = r.pf.unpack("<f", b)
                ev, = r.pf.unpack("<i", b + 8)
                rel, acyc, ann = r.pf.unpack("<3B", b + 24)
                n["triggers"].append({"time": round(t, 4), "event": ev, "payload": r.ptr.get(b + 16),
                                      "relative_to_end": bool(rel), "acyclic": bool(acyc), "annotation": bool(ann)})
        elif c == "hkbStateMachineEventPropertyArray":
            # a state's enter / exit events (2026-11-17: Skyrim's pickaxe, axe and hoe props are named in the graph
            # but in no clip trigger): hkArray<hkbEventProperty> @16, each 16 bytes: id i32 @0, payload ptr @8
            # (supported: hk_2010 hkbEventBase layout; checked on data by ids landing in the event list)
            d, cnt = r.array(o, 16)
            n["events"] = []
            for k in range(cnt if d is not None else 0):
                b = d + EVENT_PROPERTY_SIZE * k
                ev, = r.pf.unpack("<i", b)
                n["events"].append({"event": ev, "payload": r.ptr.get(b + 8)})
        elif c == "hkbExpressionDataArray":
            # hkArray<hkbExpressionData> @16, 24 bytes each: expression char* @0, assignment variable / event index
            # i32 @8 / @12 (-1 in the files: the game parses the text), eventMode i8 @16 (0 send once, 1 send on true,
            # 2 send on false-to-true, 3 send every frame once true). Verified 2026-12-17 on dragonbehavior.hkx: all
            # 38 arrays read as text such as "Flap if ((Speed < TargetSpeedDamped * ...) && (!IsFlapping))", mode 1
            d, cnt = r.array(o, 16)
            n["expressions"] = []
            for k in range(cnt if d is not None else 0):
                b = d + EXPRESSION_SIZE * k
                n["expressions"].append({"text": r.cstr(r.ptr.get(b)) or "", "mode": r.pf.unpack("<b", b + 16)[0]})
        elif c == "hkbEvaluateExpressionModifier":
            # hkbModifier: enable u8 @72; expressions (hkbExpressionDataArray) @80 (verified as above)
            n.update(expressions=r.p(o, 80), enable=bool(r.u("<B", o, 72)[0]))
        elif c == "hkbEventDrivenModifier":
            # hkbModifierWrapper: modifier @80; activateEventId i32 @88, deactivateEventId i32 @92, activeByDefault u8
            # @96 (verified on the dragon: EDM_Flap wraps AccelerationModifier, FlapThrustBegin / FlapThrustEnd)
            a, dd = r.u("<ii", o, 88)
            n.update(modifier=r.p(o, 80), activate_event=a, deactivate_event=dd,
                     active_by_default=bool(r.u("<B", o, 96)[0]), enable=bool(r.u("<B", o, 72)[0]))
        elif c == "hkbStringEventPayload":
            n["data"] = r.string(o, 16)                 # hkStringPtr data after hkReferencedObject
        nodes[o] = n
    # checks: every transition targets a state of its machine (or a nested / wildcard case), event ids in range
    for o, n in nodes.items():
        if n["class"] != "hkbStateMachine":
            continue
        ids = {nodes[s]["state_id"] for s in n["states"] if s in nodes and "state_id" in nodes[s]}
        if n["start_state"] not in ids and ids:
            checks.append(f"{n.get('name')}: start state {n['start_state']} not among {sorted(ids)[:8]}")
        arrays = [nodes[s].get("transitions") for s in n["states"] if s in nodes] + [n.get("wildcard")]
        for a in arrays:
            for t in (nodes.get(a, {}).get("transitions") or []):
                if t["to_state"] not in ids:
                    checks.append(f"{n.get('name')}: transition to {t['to_state']} not among {sorted(ids)[:8]}")
                if not (-1 <= t["event"] < max(len(events), 1)):
                    checks.append(f"{n.get('name')}: event id {t['event']} out of range ({len(events)})")
    for o, n in nodes.items():
        if n["class"] == "hkbClipGenerator" and not (n.get("animation") or "").lower().endswith(".hkx"):
            checks.append(f"clip {n.get('name')}: animation {n.get('animation')!r}")
    return {"name": r.string(g, NODE_NAME), "events": events, "variables": variables, "initial_values": initial,
            "character_properties": props,
            "root": r.p(g, 128), "nodes": nodes, "bias": r.bias, "checks": checks}


FILE_STEP = 1 << 32                                  # a linked file's object ids stand this far above the one before
_NODE_REFS = ("wildcard", "generator", "transitions", "enter_events", "exit_events", "triggers", "modifier", "expressions")
_NODE_LISTS = ("children", "states", "blend_children")
_EVENT_IDS = ("event", "activate_event", "deactivate_event")
REFERENCE = "hkbBehaviorReferenceGenerator"


class _LinkedReader:
    """_Reader.u for the object ids of a linked behaviour (read_linked)."""
    def __init__(self, readers):
        self.readers = readers

    def u(self, fmt, o, off):
        return self.readers[o // FILE_STEP].u(fmt, o % FILE_STEP, off)


def references(b: Dict) -> List[str]:
    """The behaviour files a read behaviour plays (hkbBehaviorReferenceGenerator), sorted."""
    return sorted({n.get("behavior") or "" for n in b["nodes"].values() if n["class"] == REFERENCE})


def _shifted(b: Dict, step: int, events: List[int], variables: List[int]) -> Dict[int, Dict]:
    """b's nodes with their object ids moved up by step, event and variable indices replaced through the two maps."""
    def oid(x):
        return None if x is None else x + step

    def idx(i, table):
        return table[i] if isinstance(i, int) and 0 <= i < len(table) else i

    def entry(e):
        e = dict(e)
        if "event" in e:
            e["event"] = idx(e["event"], events)
        for k in ("payload", "effect", "condition"):
            if k in e:
                e[k] = oid(e[k])
        return e
    out = {}
    for o, n in b["nodes"].items():
        n = dict(n)
        for k in _NODE_REFS + _NODE_LISTS + ("events",):
            v = n.get(k)
            if isinstance(v, int):
                n[k] = oid(v)
            elif isinstance(v, list):
                n[k] = [entry(x) if isinstance(x, dict) else oid(x) for x in v]
        for k in _EVENT_IDS:
            if k in n:
                n[k] = idx(n[k], events)
        if "sync_variable" in n:
            n["sync_variable"] = idx(n["sync_variable"], variables)
        if "bindings" in n:
            n["bindings"] = [dict(x, variable=idx(x["variable"], variables)) if x["kind"] == "variable" else x
                             for x in n["bindings"]]
        out[oid(o)] = n
    return out


def read_linked(data: bytes, load):
    """(behaviour, reader) of a file with every behaviour file it plays put in its place, one tree as the game runs it
    (Skyrim's ten four-legged families: <X>Behavior -> QuadrupedBehavior -> ForwardLocomotion and NonCombatIdle).
    load(name) gives a referenced file's bytes, by the name the reference has, or None (a BehaviorError). Events and
    variables are the same in two files when their names are; the file that plays the other one sets the start values:
    the shared QuadrupedBehavior starts with iCharacterSelector 0 and the wolf's, dog's, cow's own root with 10, 3, 1.
    A reference becomes a plain wrapper around the other file's root. b["files"]: the files put in, in order."""
    b = read(data)
    readers, names = [_Reader(data)], {}
    todo = references(b)
    b["files"] = []
    while todo:
        name = todo.pop(0)
        key = name.lower().replace("/", "\\")
        if key in names:
            continue
        raw = load(name)
        if raw is None:
            raise BehaviorError(f"plays {name}, which is not there")
        c = read(raw)
        step = FILE_STEP * len(readers)
        readers.append(_Reader(raw))
        maps = {}
        for kind in ("events", "variables"):
            have = {}
            for i, x in enumerate(b[kind]):
                have.setdefault(x, i)
            table = []
            for i, x in enumerate(c[kind]):
                if x not in have:
                    have[x] = len(b[kind])
                    b[kind].append(x)
                    if kind == "variables":
                        b["initial_values"].append(c["initial_values"][i])
                table.append(have[x])
            maps[kind] = table
        b["nodes"].update(_shifted(c, step, maps["events"], maps["variables"]))
        b["checks"] += [f"{name}: {x}" for x in c["checks"]]
        b["files"].append(name)
        names[key] = c["root"] + step
        todo += references(c)
    for n in b["nodes"].values():
        if n["class"] == REFERENCE:
            root = names[(n.get("behavior") or "").lower().replace("/", "\\")]
            n.update({"class": "hkbModifierGenerator", "generator": root, "children": [root]})
    return b, _LinkedReader(readers)


def summary(b: Dict) -> Dict:
    cls = {}
    for n in b["nodes"].values():
        cls[n["class"]] = cls.get(n["class"], 0) + 1
    sms = [n for n in b["nodes"].values() if n["class"] == "hkbStateMachine"]
    tr = sum(len(n.get("transitions") or []) for n in b["nodes"].values()
             if n["class"] == "hkbStateMachineTransitionInfoArray")
    return {"name": b["name"], "events": len(b["events"]), "variables": len(b["variables"]),
            "state_machines": len(sms), "states": sum(len(n["states"]) for n in sms), "transitions": tr,
            "clips": cls.get("hkbClipGenerator", 0), "classes": len(cls), "checks": len(b["checks"])}
