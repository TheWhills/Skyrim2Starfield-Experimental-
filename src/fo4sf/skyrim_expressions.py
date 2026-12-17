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
from typing import Dict, Optional

KINDS = ("hkbEvaluateExpressionModifier", "BSIsActiveModifier")
EVENT_MODES = ("send_once", "send_on_true", "send_on_false_to_true", "send_every_frame_once_true")


def _name(N, o) -> str:
    return (N.get(o) or {}).get("name") or ""


def extract(b: Dict, root: Optional[int] = None) -> Dict:
    """{"modifiers": [...], "machines": {name: {"parent": state or None, "states": [...]}}, "variables": {name: start
    value}, "other_modifiers": {class: count}} for behaviour graph b (skyrimbehavior.read), from root (default the
    graph's root). A modifier: {"name", "kind" ("expressions" / "is_active"), "states": [state names],
    "switch": {"on": event, "off": event, "default": bool} or None, "enable": bool, and "expressions": [{"text",
    "mode"}] or "bindings": [{"member", "variable"}]}. One entry per (modifier, state path)."""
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
            m = out["machines"].setdefault(n.get("name") or f"#{o}", {"parent": path[-1] if path else None, "states": []})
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
                entry.update(kind="is_active", bindings=[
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
