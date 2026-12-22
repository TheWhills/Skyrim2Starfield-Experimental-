"""Writes the test case of a converted quest: every way to every ending, as the offline player (fo4sf.questwalk) finds it.

    python scripts/harness/quest_case.py --plugin C:\\Modding\\work\\s2s\\quests\\out\\SkyrimQuests.esm ^
        --source C:\\Modding\\work\\s2s\\quests\\src --quest FreeformRiverwood01 --cell SKY_TamrielRiverwoodSpawn ^
        --out scripts/harness/cases/lovely_letter.case

Each ending starts from one save made before the quest's first word, so a single launch plays them all
(game_case.py run). A step is: speak to that person, say that line, and the quest must reach that stage. Nothing sets a
stage from outside. Where several lines do the same, the endings take turns, so each is said once. The people are the quest's aliases with a fixed reference; what the offline player cannot do
(fights, places) is not in the routes either.
"""
import argparse
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(REPO, "src")]
from fo4sf import fo4land, questwalk  # noqa: E402
from game_case import masters  # noqa: E402


def record(fid: int, order: list) -> str:
    """A FormID of the plugin as a case writes it: {its plugin:number}. order: its masters, then itself."""
    return "{%s:%06X}" % (order[min(fid >> 24, len(order) - 1)], fid & 0xFFFFFF)


def people(quest: list) -> dict:
    """{alias id: (name, FormID)} of the aliases with a fixed reference."""
    out, alias, name = {}, None, ""
    for s, d in quest:
        if s in (b"ALST", b"ALLS"):
            alias, name = struct.unpack("<I", d)[0], ""
        elif s == b"ALID":
            name = fo4land.zstring(d)
        elif s == b"ALFR":
            out[alias] = (name, struct.unpack("<I", d)[0])
    return out


def line(plugin: dict, topic: int) -> str:
    """What the player says with that topic."""
    for _fid, subs in plugin["infos"].get(topic, []):
        for s, d in subs:
            if s == b"NAM1" and fo4land.zstring(d).strip():
                return " ".join(fo4land.zstring(d).split())
    raise ValueError(f"topic {topic:08X} has no text")


def spoken(walk, label: str) -> tuple:
    """(alias spoken to, [the player's lines]) of a move of the offline player: "scene", "scene > 1", "scene > 1 > 2"."""
    name, *numbers = label.split(" > ")
    scene = next(s for s in walk.scenes if s["name"] == name)
    npc, said, answer = scene["npc"], [line(walk.p, scene["topics"][0])], scene["topics"][1]
    for n in numbers:
        starts = [struct.unpack("<I", d)[0] for _f, subs in walk.p["infos"].get(answer, []) for s, d in subs if s == b"TSCE"]
        scene = next((s for s in walk.scenes if s["id"] in starts), scene)
        ask, answer = scene["choices"][int(n) - 1]
        said.append(line(walk.p, ask))
    return npc, said


def case(plugin: dict, order: list, quest: int, source, cell: str, hour: float = 12.0) -> str:
    walk = questwalk.Walk(plugin, quest, source)
    result, who, q = walk.play(), people(plugin["quests"][quest]), record(quest, order)
    edid = fo4land.zstring(dict(plugin["quests"][quest])[b"EDID"])
    out = [f"# {edid}: every way to every ending. Written by scripts/harness/quest_case.py from {order[-1]}; do not edit.",
           "console tgm", f"cell {cell}", f"console set gamehour to {hour:g}", "wait 3", f"stage {q} 0 within 5", "quick on",
           "save s2s_start"]
    used = collections.Counter()
    for n, route in enumerate(result["routes"], 1):
        moves = []
        for labels, stages in route:
            label = min(labels, key=lambda s: used[s])
            used[label] += 1
            moves.append((*spoken(walk, label), stages))
        lost = sorted({m[0] for m in moves} - set(who))
        if lost:
            raise ValueError(f"alias {lost} has no fixed reference: who that is only the game knows")
        out += ["", f"case ending {n}: " + ", ".join(f"{who[npc][0]} {'/'.join(map(str, st))}" for npc, _s, st in moves),
                "load s2s_start"] + [f"unreached {q} {st}" for st in sorted({s for m in moves for s in m[2]})]
        for npc, said, stages in moves:
            out.append(f"talk {record(who[npc][1], order)} within 60          # {who[npc][0]}")
            out += [f"say {text}" for text in said]
            if stages:
                out += [f"reached {q} {st} within 10" for st in stages]
        out.append(f"ended {q} within 10")
    bad = [s for s in out[1:] if s.startswith("say ") and "#" in s]
    if bad:
        raise ValueError(f"a case cannot hold a line with #: {bad}")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plugin", required=True)
    ap.add_argument("--source", required=True, help="the converted scripts' sources (<work>\\src)")
    ap.add_argument("--quest", required=True, help="its editor ID")
    ap.add_argument("--cell", required=True, help="where the player starts (coc)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    plugin = questwalk.read(a.plugin)

    def source(name):
        path = os.path.join(a.source, *name.split(":")) + ".psc"
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    quest = next((f for f, subs in plugin["quests"].items() if fo4land.zstring(dict(subs)[b"EDID"]).lower() in
                  (a.quest.lower(), "skyrim_" + a.quest.lower())), None)
    if quest is None:
        raise SystemExit(f"{a.quest} is not in {a.plugin}")
    text = case(plugin, masters(a.plugin) + [os.path.basename(a.plugin)], quest, source, a.cell)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(f"{a.out}: {text.count(chr(10) + 'case ')} endings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
