"""The logic Skyrim keeps in a behaviour graph's modifiers, for a runtime that evaluates it (owner: "Yes", 2026-12-17).

Skyrim's dragon computes its flight in its graph: hkbEvaluateExpressionModifiers run a speed model ("Speed =
clamp(Speed + (MaxAcc * TimeStep), ...)") and raise the wing events ("Flap if ((Speed < TargetSpeedDamped *
TargetSpeedThresholdMin) && (!IsFlapping))"); hkbEventDrivenModifiers switch some of them on and off on events
(EDM_Flap: FlapThrustBegin / FlapThrustEnd, markers in the wing clips); BSIsActiveModifiers set bools such as
IsFlapping while their state runs. Starfield's graph format has no arithmetic (its NT_ASSIGN_VARIABLE assigns,
increments or decrements constants; docs/spikes/dragon-expected-behaviour.md), so the converter writes this out as
data and an SFSE plugin evaluates it per frame.

extract(b) walks the graph from its root and returns, in evaluation order, every such modifier with the Skyrim
states that must all be active for it to run (outermost first), plus each state machine's states and parent state,
so the runtime can tell which modifiers are live from the states the graph reports (the S2SSt<n> enter events).
"""
from collections import Counter
from typing import Tuple, List, Dict, Optional

KINDS = ("hkbEvaluateExpressionModifier", "BSIsActiveModifier", "BSInterpValueModifier")
EVENT_MODES = ("send_once", "send_on_true", "send_on_false_to_true", "send_every_frame_once_true")


def _name(N, o) -> str:
    return (N.get(o) or {}).get("name") or ""


def extract(b: Dict, root: Optional[int] = None, starts: Optional[Dict[str, str]] = None) -> Dict:
    """{"modifiers": [...], "machines": {name: {"parent": state or None (the first), "parents": [every one],
    "states": [...]}}, "variables": {name: start
    value}, "other_modifiers": {class: count}} for behaviour graph b (skyrimbehavior.read), from root (default the
    graph's root). A modifier: {"name", "kind" ("expressions" / "is_active"), "states": [state names],
    "switch": {"on": event, "off": event, "default": bool} or None, "enable": bool, and "expressions": [{"text",
    "mode"}] or "bindings": [{"member", "variable"}]}. One entry per (modifier, state path).
    starts: {machine name: state} the translated graph starts in instead (behavior_to_agx.translate's starts), so the
    plugin's start states match the game's: the game sends a start state's enter tag before any sink can hear it."""
    N, E, V = b["nodes"], b["events"], b["variables"]
    out = {"modifiers": [], "machines": {}, "other_modifiers": Counter()}
    seen = set()

    def ev(i):
        return E[i] if 0 <= i < len(E) else None

    stack = set()                                        # nodes being walked: a pointer back up ends the branch

    def walk(o, path, switch):
        n = N.get(o)
        if n is None or (o, path, switch) in seen or o in stack:
            return
        seen.add((o, path, switch))
        stack.add(o)
        try:
            _walk(o, n, path, switch)
        finally:
            stack.discard(o)

    def _walk(o, n, path, switch):
        c = n["class"]
        if c == "hkbStateMachine":
            start = next((N[s].get("name") for s in n.get("states") or []
                          if s in N and n.get("start_state") is not None
                          and N[s].get("state_id") == n.get("start_state")), None)
            start = (starts or {}).get(n.get("name")) or start
            m = out["machines"].setdefault(n.get("name") or f"#{o}", {"parent": path[-1] if path else None,
                                                                    "start": start, "states": []})
            # a sub-graph Skyrim references from two states (the dragon's BHR_Shout: under the ground idle and the
            # ground combat standing shout) keeps every parent; S2SBehavior's states are active under any of them
            m.setdefault("parents", [])
            if (path[-1] if path else None) not in m["parents"]:
                m["parents"].append(path[-1] if path else None)
            for s in n.get("states") or []:
                if s in N and N[s].get("name") not in m["states"]:
                    m["states"].append(N[s].get("name"))
                walk(s, path, switch)
            return
        if c == "hkbStateMachineStateInfo":
            walk(n.get("generator"), path + (n.get("name") or f"#{o}",), switch)
            return
        if c == "hkbEventDrivenModifier":
            sw = (ev(n["activate_event"]), ev(n["deactivate_event"]), n["active_by_default"])
            walk(n.get("modifier"), path, sw)
            return
        if c in KINDS:
            entry = {"name": n.get("name") or "", "states": list(path), "enable": n.get("enable", True),
                     "switch": {"on": switch[0], "off": switch[1], "default": switch[2]} if switch else None}
            if c == "hkbEvaluateExpressionModifier":
                entry.update(kind="expressions", expressions=[
                    {"text": x["text"], "mode": EVENT_MODES[x["mode"]] if 0 <= x["mode"] < 4 else x["mode"]}
                    for x in (N.get(n.get("expressions")) or {}).get("expressions") or []])
            else:
                entry.update(kind="is_active" if c == "BSIsActiveModifier" else "interp", bindings=[
                    {"member": x["member"], "variable": V[x["variable"]] if 0 <= x["variable"] < len(V) else None}
                    for x in n.get("bindings") or [] if x.get("kind") == "variable"])
            out["modifiers"].append(entry)
        elif "Modifier" in c and c not in ("hkbModifierGenerator", "hkbModifierList"):
            out["other_modifiers"][c] += 1
        for ch in n.get("children") or []:
            walk(ch, path, switch)

    walk(b["root"] if root is None else root, (), None)
    out["variables"] = {v: val for v, val in zip(V, b.get("initial_values") or [0] * len(V))}
    out["other_modifiers"] = dict(out["other_modifiers"].most_common())
    return out


def summary(x: Dict) -> Dict:
    """Counts for a build report."""
    exprs = [e for m in x["modifiers"] for e in m.get("expressions") or []]
    return {"modifiers": len(x["modifiers"]), "expressions": len(exprs),
            "events_raised": sorted({e["text"].split(" if ", 1)[0].strip() for e in exprs if " if " in e["text"]}),
            "switched": sum(1 for m in x["modifiers"] if m["switch"]), "machines": len(x["machines"]),
            "other_modifiers": x["other_modifiers"]}


# --- the expressions as programs (owner: "Yes", 2026-12-17: an SFSE plugin, S2SBehavior, runs them) ----------------
# Skyrim's expression language (hkbExpressionDataArray text): "Var = <expr>" or "Event if <expr>"; numbers, variable
# names, ( ), ! and unary -, * /, + -, < > <= >=, == !=, &&, ||, and the functions below. Compiled to postfix tokens
# the plugin evaluates on a stack: "#<number>", "$<variable>", an operator, "neg", or "<function>/<arguments>".
FUNCTIONS = {"clamp": 3, "cond": 3, "fabs": 1, "abs": 1, "min": 2, "max": 2, "sqrt": 1, "sin": 1, "cos": 1}
_BINARY = [("||",), ("&&",), ("==", "!="), ("<", ">", "<=", ">="), ("+", "-"), ("*", "/")]


class ExpressionError(ValueError):
    pass


def _tokens(text: str):
    import re
    out = []
    for m in re.finditer(r"\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)|([A-Za-z_]\w*)|(<=|>=|==|!=|&&|\|\||[-+*/<>!(),]))",
                         text):
        if m.group(1):
            out.append(("num", m.group(1)))
        elif m.group(2):
            out.append(("name", m.group(2)))
        else:
            out.append(("op", m.group(3)))
    if "".join(t[1] for t in out) != "".join(text.split()):
        raise ExpressionError(f"can't read: {text!r}")
    return out


def _parse(toks):
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else (None, None)

    def take(want=None):
        t = peek()
        if t[0] is None or (want and t[1] != want):
            raise ExpressionError(f"expected {want or 'more'} at token {pos[0]}")
        pos[0] += 1
        return t

    def level(i):
        if i == len(_BINARY):
            return unary()
        out = level(i + 1)
        while peek()[0] == "op" and peek()[1] in _BINARY[i]:
            op = take()[1]
            out = out + level(i + 1) + [op]
        return out

    def unary():
        t = peek()
        if t == ("op", "!"):
            take()
            return unary() + ["!"]
        if t == ("op", "-"):
            take()
            return unary() + ["neg"]
        if t == ("op", "+"):
            take()
            return unary()
        return atom()

    def atom():
        kind, val = take()
        if kind == "num":
            return ["#" + repr(float(val))]
        if kind == "op" and val == "(":
            out = level(0)
            take(")")
            return out
        if kind == "name":
            if peek() == ("op", "("):
                if val not in FUNCTIONS:
                    raise ExpressionError(f"unknown function {val}")
                take("(")
                args = [level(0)]
                while peek() == ("op", ","):
                    take(",")
                    args.append(level(0))
                take(")")
                if len(args) != FUNCTIONS[val]:
                    raise ExpressionError(f"{val} takes {FUNCTIONS[val]} arguments, got {len(args)}")
                return [t for a in args for t in a] + [f"{val}/{len(args)}"]
            return ["$" + val]
        raise ExpressionError(f"unexpected {val!r}")

    out = level(0)
    if pos[0] != len(toks):
        raise ExpressionError(f"unexpected {toks[pos[0]][1]!r} at token {pos[0]}")
    return out


def compile_expression(text: str):
    """("assign", variable, postfix) for "Var = expr", ("event", name, postfix) for "Event if expr"."""
    import re
    m = re.match(r"^\s*([A-Za-z_]\w*)\s+if\b(.*)$", text)
    if m:
        return "event", m.group(1), _parse(_tokens(m.group(2)))
    m = re.match(r"^\s*([A-Za-z_]\w*)\s*=(?!=)(.*)$", text)
    if m:
        return "assign", m.group(1), _parse(_tokens(m.group(2)))
    raise ExpressionError(f"neither an assignment nor an event: {text!r}")


def evaluate(postfix, values: Dict[str, float]) -> float:
    """The reference evaluator (the plugin's does the same): a missing variable reads 0, division by 0 gives 0."""
    import math
    st = []
    for t in postfix:
        if t[0] == "#":
            st.append(float(t[1:]))
        elif t[0] == "$":
            st.append(float(values.get(t[1:], 0.0)))
        elif t == "neg":
            st.append(-st.pop())
        elif t == "!":
            st.append(0.0 if st.pop() != 0 else 1.0)
        elif "/" in t and t != "/":
            name, n = t.split("/")
            a = [st.pop() for _ in range(int(n))][::-1]
            st.append({"clamp": lambda: min(max(a[0], a[1]), a[2]), "cond": lambda: a[1] if a[0] != 0 else a[2],
                       "fabs": lambda: abs(a[0]), "abs": lambda: abs(a[0]), "min": lambda: min(a),
                       "max": lambda: max(a), "sqrt": lambda: math.sqrt(max(a[0], 0.0)),
                       "sin": lambda: math.sin(a[0]), "cos": lambda: math.cos(a[0])}[name]())
        else:
            b, a = st.pop(), st.pop()
            st.append({"+": a + b, "-": a - b, "*": a * b, "/": a / b if b != 0 else 0.0,
                       "<": float(a < b), ">": float(a > b), "<=": float(a <= b), ">=": float(a >= b),
                       "==": float(a == b), "!=": float(a != b), "&&": float(a != 0 and b != 0),
                       "||": float(a != 0 or b != 0)}[t])
    if len(st) != 1:
        raise ExpressionError(f"bad postfix {postfix}")
    return st[0]


# What Skyrim's engine set each frame, by graph variable name (the same names in every creature's graph), and where
# the plugin takes it from in Starfield: the frame time, a Starfield graph variable (times a scale: Skyrim units are
# 1/70 m, Starfield's metres), the actor's vertical move direction, or a constant. Supported hypothesis: Starfield's
# graph Speed is the actor's speed in m/s (the probe read ~10 while the dragon cruised); TurnDelta / PitchDelta /
# Direction / Injured mean the same in both (unverified units). A variable not named here keeps its Skyrim start value.
UNITS_PER_METRE = 70.0
INPUTS = {
    "TimeStep": ("time_step",),
    "TargetSpeed": ("graph", "Speed", UNITS_PER_METRE),
    # Skyrim's ground and hover graphs turn on their own rule (EEM_Turn: turnLeft while TurnDelta > TurnMin, turnRight
    # below -TurnMin, turnStop once within it). Starfield's TurnDelta channel fills only a graph that names the
    # variable, and the converted ones don't (run 89: none in 241 lines), so the rule never fired. Starfield's
    # NPCHeadingOffset is the heading left to turn while it turns a standing actor (run 89: -1.59 .. +1.70 rad, negative
    # with the target on the left); Skyrim's TurnDelta is positive turning left (its turnLeft test), hence -1
    # (supported: the sign follows Havok's z-up counter-clockwise convention; unchecked in game).
    "TurnDelta": ("graph", "NPCHeadingOffset", -1.0),
    "PitchDelta": ("graph", "PitchDelta", 1.0),
    "Direction": ("graph", "Direction", 1.0),
    "Injured": ("graph", "Injured", 1.0),
    "MoveDirZ": ("move_dir_z",),
    "DistToGoal": ("const", 100000.0),         # no goal distance in Starfield yet: far away, so no feather stop
    "HasTweenSpeed": ("const", 0.0),
    "TweenSpeed": ("const", 0.0),
    "IsShouting": ("const", 0.0),
    "IsIdle": ("const", 0.0),
    "bWantCastVoice": ("const", 0.0),
    "bHeadTracking": ("const", 1.0),
}


# Skyrim's engine sends a creature's graph moveStart when it starts moving and moveStop when it stops (the dragon's
# ground graph walks, and turns with its walking clips, only on them: trace dragon03_aggro, 6 of each on the ground);
# Starfield's engine sends neither (0 uses in its 347 graphs) and feeds values instead: the Speed channel (m/s) and,
# when it turns an actor that stands, NPCHeadingOffset (radians left to turn; run 89: -1.59 .. +1.70 for under a
# second while it snapped the landed dragon round by code). A graph that takes them gets them raised from those:
# moving = Speed above MOVE_SPEED or the heading offset above MOVE_TURN (chosen: a creep or a few degrees is not a
# move; Skyrim's own thresholds are not known).
MOVE_EVENTS = ("moveStart", "moveStop")
MOVE_SPEED = 0.1                      # m/s
MOVE_TURN = 0.35                      # radians, 20 degrees


def move_lines() -> Tuple[List[str], List[str], List[str]]:
    """(var lines, input lines, modifier lines) raising Skyrim's moveStart / moveStop from Starfield's values, as one
    always-live modifier (no states on its path)."""
    var = ["var S2SMoveSpeed 0.0", "var S2SHeadingOffset 0.0", "var S2SMoving 0.0"]
    inp = ["input S2SMoveSpeed graph Speed 1.0", "input S2SHeadingOffset graph NPCHeadingOffset 1.0"]
    mod = ["mod S2S_EngineMoveEvents 0 - - 0 1",
           f"assign S2SMoving $S2SMoveSpeed #{MOVE_SPEED} > $S2SHeadingOffset fabs/1 #{MOVE_TURN} > ||",
           "event moveStart send_on_false_to_true $S2SMoving",
           "event moveStop send_on_false_to_true $S2SMoving !"]
    return var, inp, mod


TURN_INPUT = "input TurnDelta graph NPCHeadingOffset -1.0"


def with_turn_hold(text: str, seconds: float) -> str:
    """The program with its TurnDelta held for `seconds` once a turn starts. Starfield turns a standing actor by code
    in under a second, so NPCHeadingOffset (TurnDelta's source, INPUTS) drops below TurnMin at once and Skyrim's
    EEM_Turn sent turnStop before its turn clip had played (run 91: Turn_Right_State left within the second). In
    Skyrim the clip turns the creature, so TurnDelta stays until the clip has. Held = the offset while it is above
    TurnMin, else the last held value until `seconds` (the turn clips' length) have passed, then 0; one always-live
    modifier ahead of the others writes TurnDelta from it. Unchanged when the program has no such input, no TurnMin or
    no TimeStep."""
    lines = text.splitlines()
    if TURN_INPUT not in lines or seconds <= 0 or not {"var TurnMin", "var TimeStep"} <= {
            " ".join(ln.split()[:2]) for ln in lines}:
        return text
    lines[lines.index(TURN_INPUT)] = "input S2STurnRaw graph NPCHeadingOffset -1.0"
    first_mod = next(i for i, ln in enumerate(lines) if ln.startswith("mod ") or ln == "end")
    lines[first_mod:first_mod] = [
        "mod S2S_HoldTurn 0 - - 0 1",
        "assign S2STurnTime $S2STurnHeld fabs/1 #0.0 > $S2STurnTime $TimeStep + #0.0 cond/3",
        f"assign S2STurnHeld $S2STurnTime #{float(seconds)!r} >= #0.0 $S2STurnRaw fabs/1 $TurnMin > $S2STurnRaw "
        "$S2STurnHeld cond/3 cond/3",
        "assign TurnDelta $S2STurnHeld"]
    lines[2:2] = ["var S2STurnRaw 0.0", "var S2STurnHeld 0.0", "var S2STurnTime 0.0"]
    return "\n".join(lines) + "\n"


def program(x: Dict, state_tags: Dict[str, str], declared=(), renamed: Optional[Dict[str, str]] = None,
            graph_reads=None, engine_moves: bool = False) -> str:
    """The plugin's program text for an extract() result: variables with start values, inputs, outputs (variables
    the modifiers set that the game declares under the same name, with its type (declared: lower-case name ->
    "Float" / "Integer" / "Boolean", behavior_to_agx.declared_types; other types are not written), less the ones
    read as inputs and the ones
    `renamed` maps: the translated graph reads Starfield's own value for those, retarget; with graph_reads, only the
    ones the translated graph reads, so Starfield's own iState and the like stay the engine's),
    machines, states with their S2SSt tag (state_tags: tag -> state name; states without one are not in the
    translated graph and count as always active, so they leave the modifiers' paths), then each modifier and its
    lines. Expressions that don't compile are left out with a "skip" comment line. A modifier listed under several
    paths (a shared node) runs once a frame, when any of its paths is live. engine_moves (the translated graph takes
    moveStart / moveStop): those are raised from Starfield's values (move_lines)."""
    renamed = dict(renamed or {})
    tag_of = {name: tag for tag, name in state_tags.items()}
    vals = {k: float(v) for k, v in x["variables"].items()}
    for v, src in INPUTS.items():
        if src[0] == "const" and v in vals:
            vals[v] = src[1]
    lines = ["S2SBehavior 1", f"race {x.get('race', '-')}"]
    lines += [f"var {v} {repr(val)}" for v, val in vals.items()]
    mv_var, mv_in, mv_mod = move_lines() if engine_moves else ([], [], [])
    lines += mv_var
    sources = set()
    for v, src in INPUTS.items():
        if v not in vals or src[0] == "const":
            continue
        if src[0] == "graph":
            lines.append(f"input {v} graph {src[1]} {repr(float(src[2]))}")
            sources.add(src[1].lower())
        else:
            lines.append(f"input {v} {src[0]}")
    lines += mv_in
    body, assigned = [], []
    for m in x["modifiers"]:
        path = [st for st in m["states"] if st in tag_of]
        sw = m["switch"] or {}
        body.append(f"mod {m['name'] or '-'} {len(path)} {' '.join(path)}{' ' if path else ''}{sw.get('on') or '-'} "
                    f"{sw.get('off') or '-'} {int(bool(sw.get('default')))} {int(bool(m['enable']))}".replace("  ", " "))
        if m["kind"] == "expressions":
            for e in m["expressions"]:
                try:
                    kind, name, post = compile_expression(e["text"])
                except ExpressionError as err:
                    body.append(f"skip {err}".replace("\n", " "))
                    continue
                if kind == "assign":
                    body.append(f"assign {name} {' '.join(post)}")
                    assigned.append(name)
                else:
                    body.append(f"event {name} {e['mode']} {' '.join(post)}")
        elif m["kind"] == "is_active":
            for bnd in m["bindings"]:
                if bnd["variable"] and bnd["member"].startswith("bIsActive"):
                    body.append(f"active {bnd['variable']}")
                    assigned.append(bnd["variable"])
        else:
            b = {bnd["member"]: bnd["variable"] for bnd in m["bindings"]}
            if all(b.get(k) for k in ("result", "source", "target", "gain")):
                body.append(f"interp {b['result']} {b['source']} {b['target']} {b['gain']}")
                assigned.append(b["result"])
            else:
                body.append("skip interp without bound source / target / gain")
    kinds = {"float": "float", "integer": "int", "boolean": "bool"}
    want = {k.lower(): kinds.get(str(t).lower()) for k, t in dict(declared).items()}
    reads = None if graph_reads is None else {r.lower() for r in graph_reads}
    for v in dict.fromkeys(assigned):
        if want.get(v.lower()) and v.lower() not in sources and v not in renamed and (reads is None or v.lower() in reads):
            lines.append(f"output {v} {v} {want[v.lower()]}")
    for name, mc in x["machines"].items():
        parents = [q for q in mc.get("parents") or [mc["parent"]] if q]
        top = None in (mc.get("parents") or [mc["parent"]])
        lines.append(f"machine {name.replace(' ', '_')} {'|'.join(parents) if parents and not top else '-'} "
                     f"{mc.get('start') or '-'}")
        lines += [f"state {st} {name.replace(' ', '_')} {tag_of.get(st, '-')}" for st in mc["states"]]
    return "\n".join(lines + body + mv_mod + ["end"]) + "\n"
