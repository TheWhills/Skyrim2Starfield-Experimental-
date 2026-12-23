"""The quick check of many quests in the hidden game copy (2026-12-22, scripts/harness/README.md): start each one, set every
stage it has, and write down what went wrong. It says a quest's records and scripts work, not that it can be played.

    python scripts\\harness\\quest_check.py --plugin <SkyrimQuests.esm built with --every-quest --asleep>
        --instance-dir <its hidden copy> [--quest <name> ...] [--again] [--limit N] [--minutes M]

Every quest starts from the same save, so one quest cannot spoil the next. After a crash the game is started again and the
quest gets a second try, first in the new game: a crash while a save is loaded comes from what an earlier quest did (docs/ai/
research-log.md, 2026-12-22), so the quest it hits need not be the one to blame. A second crash is written down with the stage that was being set. The answers so far are in
out/harness/quest_check/result.json; a later run does only what is missing there (--again: all, --quest: those).
"""
import argparse
import collections
import json
import os
import re
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

import bridge  # noqa: E402
import game_case as G  # noqa: E402
import test_instance as TI  # noqa: E402
from fo4sf import fo4land, questconv, sfplugin  # noqa: E402

SAVE = "s2s_check"
CELL = "CityNewAtlantisLodgeInt"                          # Starfield's own, small, none of our people in it
SHUT_DOWN = 0x4                                           # a stage that ends the quest: set last
START, SET, SETTLE, QUIET = 6.0, 1.0, 6.0, 0.75           # seconds: to start, for a stage to count, for scripts to end
LOADING = 20.0                                            # ... for a place a stage sends the player to


def quests(plugin: str) -> list:
    """[(editor ID without Skyrim_, local FormID, [stages, those that end the quest last])]"""
    out = []
    for _t, _h, subs, fid in sfplugin.records(plugin, [b"QUST"]):
        name = next((fo4land.zstring(d) for s, d in subs if s == b"EDID"), "")
        if name == questconv.MARKER or not any(s == b"QOBJ" for s, _d in subs):
            continue                                      # the others only work behind the quests of the journal
        rows = [struct.unpack_from("<HB", d) for s, d in subs if s == b"INDX"]
        order = [n for n, f in rows if not f & SHUT_DOWN] + [n for n, f in rows if f & SHUT_DOWN]
        out.append((name[7:] if name.startswith("Skyrim_") else name, fid & 0xFFFFFF, order))
    return sorted(out, key=lambda q: q[0].lower())


def marker(plugin: str) -> int:
    """The local FormID of the empty quest a test build has (convert_quest.py --asleep)."""
    for _t, _h, subs, fid in sfplugin.records(plugin, [b"QUST"]):
        if next((fo4land.zstring(d) for s, d in subs if s == b"EDID"), "") == questconv.MARKER:
            return fid & 0xFFFFFF
    raise SystemExit(f"{plugin} is no test build (convert_quest.py --every-quest --asleep)")


def at_start(errors: list, quest: str) -> list:
    """The lines of the errors written while the game loads its data that name this quest."""
    return [e for e in errors if re.search(rf"\bSkyrim_{re.escape(quest)}\b", e, re.I)]


def gaps(log: str) -> dict:
    """{quest: ["<what the game says> - <script>.<function>", each once]}: a script of ours used something that is not
    there (None). The message does not name the script, the stack under it does; so does the quest it ran for."""
    out, lines = {}, log.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^\[[^\]]*\]\s*(?:error|warning):\s*(.*)", line, re.I)
        if not m or lines[i + 1:i + 2] != ["stack:"]:
            continue
        stack = []
        for row in lines[i + 2:]:
            if not row.startswith("\t"):
                break
            stack.append(row)
        at = re.search(r"\.skyrim:([\w:]+\.\w+)\(\)", "\n".join(stack), re.I)
        quest = re.findall(r"\bSkyrim_(\w+) \(", "\n".join(stack))
        if not at or not quest or "S2S_" in m[1]:            # an update nobody listens to is no missing thing
            continue
        text = f"{re.sub(r'<[^>]*>|[(][0-9A-Fa-f]{8}[)]', '', m[1]).strip()} - {at[1]}"
        if text not in out.setdefault(quest[-1], []):
            out[quest[-1]].append(text)
    return out


def kind_of(line: str) -> str:
    """One name for the same error of many scripts: the message without its objects, numbers and script names."""
    text = re.sub(r"^\s*(error|warning):\s*", "", line.strip(), flags=re.I)
    text = re.sub(r"\s*stack:.*$", "", text, flags=re.I)
    text = re.sub(r"\[[^\]]*\]|\([0-9A-Fa-f]{8}\)|<[^>]*>", "", text)
    text = re.sub(r"skyrim:[\w:#]+", "<script>", text, flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"\b\d+\b", "N", text)).strip()[:160]


class Log:
    """The Papyrus log, read on from where the last look ended."""

    def __init__(self, path):
        self.path, self.at = path, 0

    def size(self):
        return os.path.getsize(self.path) if os.path.exists(self.path) else 0

    def new(self) -> str:
        if self.size() < self.at:
            self.at = 0
        if not self.size():
            return ""
        with open(self.path, "rb") as fh:
            fh.seek(self.at)
            raw = fh.read()
        self.at += len(raw)
        return raw.decode("utf-8", "replace")


class Check:
    def __init__(self, br, top, log, marker, clock=time):
        self.b, self.top, self.log, self.clock = br, top, log, clock
        self.marker = f"{top:02X}{marker:06X}"
        self.now = ""                                     # what is being done, for the report of a crash

    def ask(self, line) -> str:
        return " ".join(bridge.console_result(self.b.request(line)))

    def until(self, seconds, test) -> bool:
        end = self.clock.time() + seconds
        while not test():
            if self.clock.time() >= end:
                return False
            self.clock.sleep(0.05)
        return True

    def quiet(self):
        """Until no script writes to the log any more (at most SETTLE)."""
        end, size, since = self.clock.time() + SETTLE, self.log.size(), self.clock.time()
        while self.clock.time() < end and self.clock.time() - since < QUIET:
            self.clock.sleep(0.1)
            if self.log.size() != size:
                size, since = self.log.size(), self.clock.time()

    def running(self, form) -> bool:
        return " running" in " " + self.ask("stage " + form)

    def start(self, form) -> bool:
        self.b.console("startquest " + form)
        return self.until(START, lambda: self.running(form))

    def fresh(self):
        """Back to the save. The marker quest runs before and not after: only then the save was really loaded."""
        self.now = "loading the save"
        if not self.start(self.marker):
            raise bridge.BridgeError("the marker quest does not start")
        self.b.console("load " + SAVE)
        if not self.until(60, lambda: not self.running(self.marker)):
            raise bridge.BridgeError("the save was not loaded")
        if not self.until(60, lambda: bool(G.parse_nodes(self.b.request("nodes 14")))):
            raise bridge.BridgeError("the player is not there after loading the save")
        self.quiet()                                      # loading writes the start errors of every quest again

    def set(self, form, n) -> bool:
        """Again and again while the quest runs: the game drops a setstage while it loads the place an earlier stage sent
        the player to (DA15, 2026-12-23)."""
        end = self.clock.time() + LOADING
        while True:
            self.b.console(f"setstage {form} {n}")
            if self.until(SET, lambda: self.ask(f"stage {form} {n}") == "1"):
                return True
            if self.clock.time() >= end or not self.running(form):
                return False

    def quest(self, name, local, stages) -> dict:
        form, began = f"{self.top:02X}{local:06X}", self.clock.time()
        self.log.new()
        self.now = "starting it"
        got = {"started": self.start(form), "missed": [], "ended_by": []}
        last = None
        for n in stages:
            self.now = f"stage {n}"
            if not self.set(form, n):
                # a stage before this one may have ended the quest, as in Skyrim. startquest does not bring such a
                # quest back (its stages stay done): the rest starts again from the save
                again = got["started"] and last is not None and not self.running(form)
                if again:
                    got["ended_by"].append(last)
                    self.fresh()
                    self.now = f"stage {n}"
                if not (again and self.start(form) and self.set(form, n)):
                    got["missed"].append(n)
            last = n
        self.now = "after its last stage"
        self.quiet()
        got["state"] = self.ask("stage " + form)
        text = self.log.new()
        got["errors"] = G.script_errors(text)
        got["gaps"] = {q.lower(): v for q, v in gaps(text).items()}.get(name.lower(), [])
        got["stages"], got["seconds"] = len(stages), round(self.clock.time() - began, 1)
        return got


def verdict(r) -> str:
    if r.get("crash"):
        return "crash"
    if not r["started"]:
        return "not started"
    if r["missed"]:
        return "stage missing"
    if r["errors"] or r.get("at_start"):
        return "script errors"
    return "things missing" if r.get("gaps") else "clean"


def settle(results: dict) -> dict:
    """The results with every message about a property or script that could not be bound given to the quest it names:
    the game writes those whenever a save is loaded, for all quests at once."""
    bound = re.compile(r"cannot be bound|Unable to bind", re.I)
    lines = {e for r in results.values() for e in r.get("errors", []) + r.get("at_start", []) if bound.search(e)}
    return {n: {**r, "errors": [e for e in r.get("errors", []) if not bound.search(e)],
                "at_start": sorted(at_start(sorted(lines), n))} for n, r in results.items()}


def summary(results: dict) -> list:
    """Lines: how many quests of each verdict, and the kinds of error by how many quests have them."""
    results = settle(results)
    n = collections.Counter(verdict(r) for r in results.values())
    out = [f"{len(results)} quests: " + ", ".join(f"{c} {k}" for k, c in n.most_common())]
    kinds = collections.Counter(k for r in results.values() for k in {kind_of(e) for e in r.get("errors", []) + r.get("at_start", [])})
    out += [f"  {c:4} quests: {k}" for k, c in kinds.most_common(40)]
    for name, r in sorted(results.items()):
        if verdict(r) in ("crash", "not started", "stage missing"):
            what = r.get("crash") or (f"stages {r['missed']}" if r["missed"] else "")
            out.append(f"  {verdict(r)}: {name} {what}".rstrip())
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plugin", required=True)
    ap.add_argument("--instance-dir", required=True)
    ap.add_argument("--quest", action="append", default=[])
    ap.add_argument("--again", action="store_true")
    ap.add_argument("--failed", action="store_true", help="again those that were not started, missed a stage or crashed")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=0, help="stop after the quest that passes this time")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--out", default=os.path.join(G.OUT, "quest_check"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    at = os.path.join(a.out, "result.json")
    results = {}
    if os.path.exists(at) and not a.again:
        with open(at, encoding="utf-8") as fh:
            results = json.load(fh)
    every = quests(a.plugin)
    unknown = {q.lower() for q in a.quest} - {n.lower() for n, _i, _s in every}
    if unknown:
        ap.error(f"not in the plugin: {', '.join(sorted(unknown))}")
    if a.failed:
        a.quest += [n for n, r in results.items() if verdict(r) in ("crash", "not started", "stage missing")]
    todo = [q for q in every if (q[0].lower() in {x.lower() for x in a.quest} if a.quest else q[0] not in results)]
    todo = todo[:a.limit] if a.limit else todo
    inst = TI.Instance(a.instance_dir)
    mark = marker(a.plugin)
    top = inst.load()["index"][os.path.basename(a.plugin).lower()]
    if not os.path.isdir(os.path.join(inst.root, "Data", "Scripts", "Skyrim")):
        raise SystemExit("the copy has none of the quests' scripts (Data\\Scripts\\Skyrim): fill it again")
    if not G.steam_ready():
        raise SystemExit("Steam is not running and signed in: start it first")
    if G.other_games(inst.root):
        raise SystemExit("another Starfield is running: close it first (the hidden copy never runs next to it)")
    began, launches = time.time(), 0

    def keep(name, r):
        results[name] = r
        with open(at + ".new", "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=1)
        os.replace(at + ".new", at)
        print(f"  {verdict(r):13} {name} ({r.get('stages', 0)} stages, {r.get('seconds', 0)} s, "
              f"{len(r.get('errors', []))} errors) {r.get('crash', '')}".rstrip(), flush=True)

    def over():
        return bool(a.minutes) and time.time() - began > a.minutes * 60
    crashed = set()                                       # quests that had their second chance
    unlucky = 0                                           # launches in a row that checked nothing
    try:
        while todo and unlucky < 2 and not over():
            launches += 1
            TI.launch(inst)
            check, name, did, start = None, None, 0, []
            log = Log(os.path.join(inst.my_games, "Logs", "Script", "Papyrus.0.log"))
            try:
                with G.connect(inst, a.timeout) as b:
                    time.sleep(8)                         # the main menu comes a little after the data
                    run = G.Run(inst, b, {}, a.out)
                    run.cell(CELL)
                    start = G.script_errors(log.new())
                    with open(os.path.join(a.out, "start_errors.txt"), "w", encoding="utf-8") as fh:
                        fh.write("\n".join(start))
                    run.save(SAVE)
                    print(f"launch {launches}: ready after {time.time() - began:.0f} s, {len(todo)} to check", flush=True)
                    check, first = Check(b, top, log, mark), True
                    while todo and not over():
                        G.make_way(inst.root)
                        if not first:
                            check.fresh()
                        name, local, stages = todo[0]
                        r = check.quest(name, local, stages)
                        keep(name, {**r, "at_start": at_start(start, name)})
                        first, name, did = False, None, did + 1
                        todo.pop(0)
            except G.OwnersGame:
                raise
            except (bridge.BridgeError, G.Failed, OSError) as err:
                gone = not TI.running_pid(inst)
                print(f"launch {launches} ended: {'the game crashed' if gone else err}", flush=True)
                if name and name not in crashed:
                    crashed.add(name)
                    did += 1
                elif name:                                # twice, the second time in a new game: this quest did it
                    keep(name, {"started": True, "missed": [], "stages": len(todo[0][2]),
                                "errors": G.script_errors(log.new()), "at_start": at_start(start, name),
                                "crash": f"{'game gone' if gone else 'game stuck'} at {check.now}"})
                    todo.pop(0)
                    did += 1
            finally:
                TI.stop(inst)
            unlucky = 0 if did else unlucky + 1
    except G.OwnersGame as err:
        print("stopped:", err)
    lines = summary(results)
    print("\n".join(lines[:60]))
    with open(os.path.join(a.out, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"{launches} launches, {time.time() - began:.0f} s; {len(todo)} left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
