"""Skyrim's animated objects (gates, levers, traps, puzzle rings, coffin lids): what moves, when, and on which event.

A model with a BSBehaviorGraphExtraData names a Havok project; from there (each path relative to the project's folder):
  project.hkx   hkbProjectStringData.characterFilenames (hkArray @48)
  character.hkx hkbCharacterStringData.rigName (@168), behaviorFilename (@184)
  behavior.hkx  the graph (skyrimbehavior.read): one state machine, a clip per state
  clip .hkx     bone tracks in game units (skyrimhkx.decode_clip)
Read on PortcullisLarge01 2026-12-21: states Closed (first frame of Open, held), Open, Opened, Close; events Open /
Opening / Close / Closing / Opened, the names the Papyrus scripts play and wait for.

`load` gives that as one plain dict, independent of the target engine:
  {"project", "rig", "behavior", "bones": [{"name", "parent", "t", "q"}], "events_in": [names a script can play],
   "states": [{"name", "clip" (or None), "hold" (seconds into the clip, for a still pose; else None), "loop", "speed",
               "sends": [(seconds, event)], "enter": [events], "go": [(event, state index)]}], "start": state index,
   "any": [(event, state index)], "clips": {path: decoded clip}, "problems": [...]}

`starfield` turns it into what Starfield plays: one clip per state (a held pose is a two-frame clip of its own) and an
.agx state machine with Skyrim's state and event names, so a converted script's PlayAnimation("Open") and
PlayAnimationAndWait("Open", "Opening") need no change. A clip's events go into its descriptor at Skyrim's times, the end
event on the last frame, as Starfield's own do (stage2transition.afx sends Done on frame 170 of 171; its script waits
for Done).
"""
import re
import struct
from typing import Callable, Dict, List, Optional

import numpy as np

from . import nif, skyrimbehavior, skyrimhkx

GRAPH_BLOCK = b"BSBehaviorGraphExtraData"
UNIT = 1.0 / 70.0                                           # game units -> metres
FPS = 30.0
ROOT = "S2SAnimRoot"                                         # a still bone over Skyrim's, as vanilla rigs have one
SINGLE, LOOPING, USER = 0, 1, 2                             # hkbClipGenerator.mode
HOLDERS = {"hkbModifierGenerator", "BSiStateTaggingGenerator", "BSIsActiveModifier", "BSCyclicBlendTransitionGenerator"}


class ObjectError(ValueError):
    pass


def project_path(data: bytes) -> Optional[str]:
    """The behaviour project a model names (relative to meshes), None for a model without one."""
    if GRAPH_BLOCK not in data:
        return None
    n = nif.parse(data)
    for i in range(len(n.blocks)):
        if n.type_of(i) in ("BSBehaviorGraphExtraData", b"BSBehaviorGraphExtraData"):
            k, = struct.unpack_from("<i", n.blocks[i], 4)
            s = n.strings[k]
            return s.decode("latin-1") if isinstance(s, bytes) else s
    return None


def _strings(r, cls: str):
    return next((o for o, c in r.objs if c == cls), None)


def _find(read, folder: str, path: str) -> bytes:
    data = read(folder + path)
    if data is None:
        raise ObjectError(f"missing {folder}{path}")
    return data


def _clip_of(nodes: Dict, g: Optional[int], problems: List[str], where: str) -> Optional[Dict]:
    """The clip a state plays, through the wrappers that change nothing here."""
    seen = set()
    while g is not None and g not in seen:
        seen.add(g)
        n = nodes[g]
        if n["class"] == "hkbClipGenerator":
            return n
        kids = [k for k in n["children"] if nodes[k]["class"].endswith("Generator") or nodes[k]["class"] == "hkbStateMachine"]
        if n["class"] in HOLDERS and len(kids) == 1:
            g = kids[0]
            continue
        problems.append(f"{where}: {n['class']} not read")
        return None
    return None


def load(read: Callable[[str], Optional[bytes]], project: str) -> Dict:
    """read(path under meshes) -> bytes or None. Raises ObjectError when a file of the chain is missing."""
    project = project.replace("/", "\\")
    folder = project.rsplit("\\", 1)[0] + "\\" if "\\" in project else ""
    r = skyrimbehavior._Reader(_find(read, "", project))
    ps = _strings(r, "hkbProjectStringData")
    chars = r.string_array(ps, 48) if ps is not None else []
    if not chars:
        raise ObjectError(f"{project}: names no character")
    r = skyrimbehavior._Reader(_find(read, folder, chars[0]))
    cs = _strings(r, "hkbCharacterStringData")
    if cs is None:
        raise ObjectError(f"{chars[0]}: no character strings")
    rig, behavior = r.string(cs, 168), r.string(cs, 184)
    if not rig or not behavior:
        raise ObjectError(f"{chars[0]}: rig {rig!r}, behaviour {behavior!r}")
    out = {"project": project, "rig": folder + rig, "behavior": folder + behavior, "problems": [], "clips": {}}
    sk = skyrimhkx.describe(_find(read, folder, rig))["skeletons"]
    if not sk:
        raise ObjectError(f"{rig}: no skeleton")
    out["bones"] = [{"name": n, "parent": p, "t": pose["t"], "q": pose["q"]}
                    for n, p, pose in zip(sk[0]["bones"], sk[0]["parents"], sk[0]["reference_pose"])]
    names = [b["name"] for b in out["bones"]]
    g = skyrimbehavior.read(_find(read, folder, behavior))
    nodes, ev = g["nodes"], g["events"]
    name = lambda i: ev[i] if 0 <= i < len(ev) else None                      # noqa: E731
    root = nodes.get(g["root"])
    while root and root["class"] in HOLDERS:
        k = [k for k in root["children"] if nodes[k]["class"].endswith("Generator") or nodes[k]["class"] == "hkbStateMachine"]
        root = nodes[k[0]] if len(k) == 1 else None
    if root is None or root["class"] != "hkbStateMachine":
        raise ObjectError(f"{behavior}: starts with {root and root['class']}, not a state machine")
    ids = {nodes[s]["state_id"]: i for i, s in enumerate(root["states"])}
    out["start"] = ids.get(root["start_state"], 0)

    def go(array):
        rows = []
        for t in (nodes.get(array, {}).get("transitions") or []):
            if name(t["event"]) is None or t["to_state"] not in ids:
                continue
            if t["condition_expr"]:
                out["problems"].append(f"transition on {name(t['event'])} asks {t['condition_expr']!r}: always taken here")
            rows.append((name(t["event"]), ids[t["to_state"]]))
        return rows

    out["any"] = go(root["wildcard"])
    out["states"] = []
    for s in root["states"]:
        st = nodes[s]
        state = {"name": st["name"] or f"State{st['state_id']}", "clip": None, "hold": None, "loop": False, "speed": 1.0,
                 "sends": [], "go": go(st["transitions"]),
                 "enter": [name(e["event"]) for e in nodes.get(st["enter_events"], {}).get("events", [])
                           if name(e["event"])]}
        c = _clip_of(nodes, st["generator"], out["problems"], state["name"])
        if c and c["animation"]:
            path = folder + c["animation"]
            if path.lower() not in out["clips"]:
                data = read(path)
                if data is None:
                    out["problems"].append(f"{state['name']}: clip {c['animation']} missing")
                else:
                    try:
                        out["clips"][path.lower()] = skyrimhkx.decode_clip(data, names)
                    except skyrimhkx.HkxError as e:
                        out["problems"].append(f"{state['name']}: {c['animation']}: {e}")
            clip = out["clips"].get(path.lower())
            if clip:
                state["clip"] = path.lower()
                state["loop"], state["speed"] = c["mode"] == LOOPING, c["speed"]
                if c["mode"] == USER or not c["speed"]:
                    state["hold"] = min(max(c["start_time"], 0.0), clip["duration"])
                for t in nodes.get(c["triggers"], {}).get("triggers", []):
                    if name(t["event"]) and state["hold"] is None:
                        at = clip["duration"] + t["time"] if t["relative_to_end"] else t["time"]
                        state["sends"].append((round(min(max(at, 0.0), clip["duration"]), 4), name(t["event"])))
        out["states"].append(state)
    own = {e for s in out["states"] for _t, e in s["sends"]} | {e for s in out["states"] for e in s["enter"]}
    asked = {e for s in out["states"] for e, _i in s["go"]} | {e for e, _i in out["any"]}
    out["events_in"] = sorted(asked - own) + sorted(asked & own)
    return out


# ------------------------------------------------------------------------------------------------------- Starfield side
def pose(model: Dict, clip: Optional[str], seconds: float):
    """(B, 3) metres, (B, 4) x y z w: every bone's place against its parent at that time of a clip."""
    t = np.array([[c * UNIT for c in b["t"]] for b in model["bones"]], float)
    q = np.array([b["q"] for b in model["bones"]], float)
    c = model["clips"].get(clip)
    if c:
        at = {b["name"]: i for i, b in enumerate(model["bones"])}
        x = min(max(seconds * (c["fps"] or FPS), 0.0), c["frames"] - 1)
        lo = int(x)
        hi, f = min(lo + 1, c["frames"] - 1), x - lo
        for name, track in zip(c["bones"], c["tracks"]):
            if name not in at:
                continue
            (t0, q0, _s), (t1, q1, _s1) = track[lo], track[hi]
            q0, q1 = np.array(q0, float), np.array(q1, float)
            q1 = -q1 if np.dot(q0, q1) < 0 else q1
            t[at[name]] = [(a + (b - a) * f) * UNIT for a, b in zip(t0, t1)]
            q[at[name]] = q0 + (q1 - q0) * f
    return t, q / np.linalg.norm(q, axis=1, keepdims=True)


def tag_of(name: str, used=()) -> str:
    """A state's name as a clip tag / file name, not one of `used`."""
    base = re.sub(r"[^0-9A-Za-z_]", "_", name) or "State"
    tag, k = base, 2
    while tag.lower() in {u.lower() for u in used}:
        tag, k = f"{base}_{k}", k + 1
    return tag


def starfield(model: Dict, graph_name: str) -> Dict:
    """{"bones", "parents", "rest_t", "rest_q" (the rig, ROOT first, resting as the start state stands), "clips":
    [{"tag", "t" (F, B, 3), "q" (F, B, 4), "loop", "events": [(frame, name)], "sounds": [(frame, name)]}],
    "graph": agx_write model}. Raises ObjectError when a state plays a clip that was not read."""
    states = model["states"]
    if not states:
        raise ObjectError("no states")
    dead = [s["name"] for s in states if not s["clip"]]
    if dead:
        raise ObjectError(f"states without a clip: {', '.join(dead)}")
    first = states[model["start"]]
    rest = pose(model, first["clip"], first["hold"] or 0.0)
    out = {"bones": [ROOT] + [b["name"] for b in model["bones"]],
           "parents": [-1] + [b["parent"] + 1 for b in model["bones"]], "clips": []}
    root_t, root_q = np.zeros((1, 3)), np.array([[0.0, 0.0, 0.0, 1.0]])
    out["rest_t"], out["rest_q"] = np.vstack([root_t, rest[0]]), np.vstack([root_q, rest[1]])
    tags = []
    for s in states:
        tag = tag_of(s["name"], tags)
        tags.append(tag)
        if s["hold"] is not None:
            frames = [pose(model, s["clip"], s["hold"])] * 2
        else:
            n = max(1, int(round(model["clips"][s["clip"]]["duration"] / abs(s["speed"]) * FPS)))
            times = [k / FPS * abs(s["speed"]) for k in range(n + 1)]
            frames = [pose(model, s["clip"], x) for x in (times if s["speed"] > 0 else times[::-1])]
        last, events, sounds = len(frames) - 1, [], []
        for at, ev in sorted(s["sends"]):
            f = min(last, int(round(at / abs(s["speed"]) * FPS)))
            head, dot, sound = ev.partition(".")
            if dot:
                sounds.append((f, sound)) if head == "SoundPlay" else None
            else:
                events.append((f, ev))
        out["clips"].append({"tag": tag, "loop": s["loop"] or s["hold"] is not None, "events": events, "sounds": sounds,
                             "t": np.stack([np.vstack([root_t, t]) for t, _q in frames]),
                             "q": np.stack([np.vstack([root_q, q]) for _t, q in frames])})
    links, seen = [], set()
    for i, s in enumerate(states):
        for ev, j in s["go"] + [(e, j) for e, j in model["any"] if j != i]:
            if (i, ev) not in seen:                           # a state's own way out goes before one from anywhere
                seen.add((i, ev))
                links.append((i, j, {"event": ev, "blend": 0.0}))
    out["graph"] = {"name": graph_name, "default": model["start"], "links": links,
                    "nodes": [{"kind": "anim", "tag": tags[i], "enter_events": [e for e in s["enter"] if "." not in e]}
                              for i, s in enumerate(states)]}
    return out


def play(sf: Dict, events) -> List[str]:
    """The state tags a converted graph passes through when a script plays these events, each clip run to its end (a dry
    run of the graph: what plays, and that it comes to rest)."""
    g = sf["graph"]
    go = {(a, p["event"]): b for a, b, p in g["links"]}
    at = g["default"]
    out = [sf["clips"][at]["tag"]]
    for ev in events:
        todo, steps = [ev], 0
        while todo and steps < 50:
            steps += 1
            to = go.get((at, todo.pop(0)))
            if to is None:
                continue
            at = to
            out.append(sf["clips"][at]["tag"])
            todo = [e for _f, e in sf["clips"][at]["events"]]
    return out
