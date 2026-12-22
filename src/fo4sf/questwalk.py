"""Plays a converted quest offline: every order of dialogue choices, from the plugin as built (docs/quests/README.md).

Reads the plugin's own scenes, conditions and script names, and the converted script sources, so a mistake in any of
them shows. Simulated: stages, an alias's item given to someone, who is spoken to, the quest stopping. Not simulated:
combat, places, timers; a stage only those set is reported as not reached.
"""
import re
import struct
from typing import Dict, List, Tuple

from . import fo4land, vmad

SETSTAGE = re.compile(r"\bsetstage\s*\(\s*(\d+)", re.I)
GIVE = re.compile(r"(\S+)\.additem\s*\(\s*(\w+)\.getref", re.I)
FUNCTION = r"^[ \t]*function[ \t]+%s[ \t]*\(.*?^[ \t]*endfunction"


def functions(source: str, name: str) -> str:
    """The body of one function, comments gone."""
    source = re.sub(r";/.*?/;|;[^\n]*", "", source, flags=re.S)
    m = re.search(FUNCTION % re.escape(name), source, re.I | re.M | re.S)
    return m.group(0) if m else ""


def read(path: str) -> Dict:
    """{"quests", "scenes", "infos": {topic: [(FormID, subs)]}} of a plugin."""
    out = {"quests": {}, "scenes": [], "infos": {}, "books": set()}
    with fo4land.Plugin(path) as p:
        def walk(s, e, topic):
            for it in fo4land.iter_items(p.buf, s, e):
                if it[0] == "GRUP":
                    walk(it[1] + 24, it[2], struct.unpack("<I", it[3])[0] if it[4] == 7 else topic)
                    continue
                subs = [(a, bytes(d)) for a, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, it[1]))]
                if it[0] == b"QUST":
                    out["quests"][it[3]] = subs
                elif it[0] == b"SCEN":
                    out["scenes"].append((it[3], subs))
                elif it[0] == b"INFO":
                    out["infos"].setdefault(topic, []).append((it[3], subs))
        walk(p.body, len(p.buf), 0)
    return out


def fragments(data: bytes, quest: bool):
    """(script, {alias property: alias id}, [(stage or bit, function)]) of a Starfield VMAD."""
    r = vmad.Reader(data)
    r.scripts()
    if r.p >= len(r.d):
        return "", {}, []
    r.get("b")
    n = r.get("H") if quest else r.get("B")
    s = r.script(6, 2) if struct.unpack_from("<H", r.d, r.p)[0] else {"name": "", "properties": []}
    props = {p["name"].lower(): p["value"][1] for p in s["properties"] if p["type"] == vmad.OBJECT}
    out = []
    for i in range(n if quest else bin(n).count("1")):
        stage = r.get("HhiB")[0] if quest else r.get("b")
        r.text()
        out.append((stage, r.text()))
    return s["name"], props, out


class Walk:
    def __init__(self, plugin: Dict, quest: int, source):
        """source(script name) -> its Papyrus source."""
        self.p, self.quest, self.source = plugin, quest, source
        subs = plugin["quests"][quest]
        self.stages = [struct.unpack("<H", d[:2])[0] for s, d in subs if s == b"INDX"]
        self.created, self.holder, alias = {}, {}, None
        for s, d in subs:
            if s in (b"ALST", b"ALLS"):
                alias, = struct.unpack("<I", d)
            elif s == b"ALCO":
                self.created[alias], = struct.unpack("<I", d)
            elif s == b"ALCA" and alias in self.created:
                self.holder[alias] = struct.unpack("<I", d)[0] & 0xFFFF
        raw = next((d for s, d in subs if s == b"VMAD"), None)
        self.script, _props, frags = fragments(raw, True) if raw else ("", {}, [])
        self.stage_code = {st: functions(source(self.script), fn) for st, fn in frags}
        self.problems: List[str] = []
        self.scenes = []
        for fid, ss in plugin["scenes"]:
            if next((d for s, d in ss if s == b"PNAM"), b"") == struct.pack("<I", quest):
                topics = [struct.unpack("<I", d)[0] for s, d in ss if s == b"DATA"]
                asks = [struct.unpack("<I", d)[0] for s, d in ss if s == b"ESCE"]
                says = [struct.unpack("<I", d)[0] for s, d in ss if s == b"ESCS"]
                npc = struct.unpack("<i", next(d for s, d in ss if s == b"ALID"))[0]
                self.scenes.append({"id": fid, "name": fo4land.zstring(dict(ss)[b"EDID"]), "topics": topics, "npc": npc,
                                    "choices": list(zip(asks, says)), "cond": [d for s, d in ss if s == b"CTDA"]})

    def holds(self, conds: List[bytes], state, npc: int) -> bool:
        done, where, _running = state
        ok, group = True, None
        for d in conds:
            op, value = d[0], struct.unpack_from("<f", d, 4)[0]
            func, _pad, p1, p2, run_on, ref, p3 = struct.unpack_from("<HHIIIIi", d, 8)
            if func == 566:
                got = float(p1 == npc)
            elif func == 59 and p1 == self.quest:
                got = float(p2 in done)
            elif func == 47 and run_on == 2 and ref == 0x14:
                got = float(sum(1 for a, b in self.created.items() if b == p1 and dict(where).get(a) == "player"))
            else:
                self.problems.append(f"condition {func} is not simulated (taken as met)")
                got = value
            hit = {0: got == value, 1: got != value, 2: got > value, 3: got >= value, 4: got < value, 5: got <= value}[op >> 5]
            group = hit if group is None else group or hit
            if not op & 1:
                ok, group = ok and group, None
        return ok and (group is None or group)

    def run(self, code: str, props: Dict[str, int], state, npc: int):
        done, where, running = state
        where = dict(where)
        for who, what in GIVE.findall(code):
            a = props.get(what.lower())
            if a is None:
                self.problems.append(f"{what} is empty when it is given to {who}")
                continue
            where[a] = "player" if "getplayer" in who.lower() else npc
        if re.search(r"(^|[^.\w])stop\s*\(\s*\)", code, re.I | re.M):
            running = False
        state = (done, tuple(sorted(where.items())), running)
        for n in SETSTAGE.findall(code):
            n = int(n)
            if n not in self.stages:
                self.problems.append(f"stage {n} is set but the quest does not have it")
            if n not in state[0] and state[2]:
                state = (state[0] | {n}, state[1], state[2])
                state = self.run(self.stage_code.get(n, ""), {}, state, npc)
        return state

    def say(self, topic: int, state, npc: int):
        """The first answer whose conditions hold: (its name, the state after it, the scene it starts)."""
        for fid, subs in self.p["infos"].get(topic, []):
            if self.holds([d for s, d in subs if s == b"CTDA"], state, npc):
                raw = next((d for s, d in subs if s == b"VMAD"), None)
                if raw:
                    script, props, frags = fragments(raw, False)
                    for _bit, fn in frags:
                        body = functions(self.source(script), fn)
                        if not body:
                            self.problems.append(f"{script}.{fn} not found")
                        state = self.run(body, props, state, npc)
                nxt = next((struct.unpack("<I", d)[0] for s, d in subs if s == b"TSCE"), 0)
                return fid, state, nxt
        return None, state, 0

    def play(self) -> Dict:
        """routes: per ending the moves [([names of the moves that do the same], [stages it sets])]."""
        start = (frozenset(), tuple(sorted(self.holder.items())), True)
        seen, todo, gained, ways = {start: []}, [start], {start: []}, {}
        endings, dead, routes = [], [], []
        while todo:
            state = todo.pop(0)
            path = seen[state]
            moves = []
            for sc in self.scenes:
                if not sc["cond"] or not self.holds(sc["cond"], state, sc["npc"]):
                    continue
                fid, after, nxt = self.say(sc["topics"][1], state, sc["npc"])
                if fid is None:
                    self.problems.append(f"{sc['name']}: shows with no answer to give after {path or 'the start'}")
                    continue
                moves += self.follow(sc, after, nxt, sc["name"])
            fresh = [(n, s) for n, s in moves if s != state]
            if not state[2]:
                endings.append((path, sorted(state[0])))
                routes.append(gained[state])
                continue
            if not fresh:
                dead.append((path, sorted(state[0])))
            for name, after in fresh:
                ways.setdefault((state, after), []).append(name)
                if after not in seen:
                    seen[after] = path + [name]
                    gained[after] = gained[state] + [(ways[state, after], sorted(after[0] - state[0]))]
                    todo.append(after)
        reached = set().union(*[s[0] for s in seen])
        return {"states": len(seen), "endings": endings, "routes": routes, "dead_ends": dead, "reached": sorted(reached),
                "not_reached": sorted(set(self.stages) - reached), "problems": sorted(set(self.problems))}

    def follow(self, sc, state, nxt, name) -> List[Tuple[str, tuple]]:
        scene = next((x for x in self.scenes if x["id"] == nxt), None) if nxt else sc
        if not scene or not scene["choices"] or name.count(">") > 8:
            return [(name, state)]
        out = []
        for n, (_ask, answer) in enumerate(scene["choices"]):
            fid, after, deeper = self.say(answer, state, sc["npc"])
            if fid is not None:
                label = f"{name} > {n + 1}"
                out += self.follow(sc, after, deeper, label) if deeper else [(label, after)]
        return out or [(name, state)]
