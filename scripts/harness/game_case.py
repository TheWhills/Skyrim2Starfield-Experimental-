"""Test cases for converted Skyrim content, played in the hidden Starfield (test_instance.py) through S2SBridge.

    python scripts/harness/game_case.py build --starfield $sf --mods $mods --plugin SkyrimQuests.esm
    python scripts/harness/game_case.py run --case scripts/harness/cases/bleak_falls.case

`build` makes an instance of its own (`<drive>\\S2S Test Quests`) with everything the plugin's masters need, found by
reading the master lists: each from the folder of `--fresh <path>` (a build not installed), its MO2 mod folder, or from the game's Data with the archives named after it. It
keeps what is already there and current, so a rebuild after a conversion copies only what changed. `--records-only
<plugin>` leaves that plugin's loose files out (a town the case never enters).

A case is a text file, one step a line (# comments):
    cell <EDID>                     coc there, wait until the player stands in it
    console <command>               `{Plugin.esm:00ABCD}` anywhere stands for that record's FormID in this game
    wait <seconds>                  real seconds
    case <name>                     starts a named check; a case fails with its first failed step and the rest go on
    remember <name> <ref> <node>    where a part of an object is now
    moved <name> <ref> <node> <metres> within <seconds>      it is that far from there (and stays); rotation: turned
    still <name> <ref> <node> <metres> for <seconds>         it never gets further than that from there
    turned <name> <ref> <node> <degrees> within <seconds>    it is turned at least that much against then
    smooth <name> <ref> <node> <metres> for <seconds>        it goes no further than that between two looks 0.05 s apart
    smoothturn <name> <ref> <node> <degrees> for <seconds>   the same for turning
    walk <ref> <metres> within <seconds>    the player walks there by themself (the game's pathing) and gets that near
    blocked <ref> <metres> for <seconds>    the player tries the same and never gets that near
    floor <x> <y> <z> for <seconds>         the player, put there (metres), lands within a metre below it and stays
    talk <ref> within <seconds>     the player goes to them and speaks to them, until they offer something to say
    offered <text> / notoffered <text>      among what the player can say now
    say <text>                      picks that line (its text or a part only it has), then waits until the talk goes on or ends
    quick on|off                    lines are skipped like a player does by clicking (off: heard to their end)
    stage <quest> <n> within <seconds>      the quest's current stage: the highest it has reached
    reached <quest> <n> within <seconds> / unreached <quest> <n>    whether it has been through that stage
    ended <quest> within <seconds>          the quest no longer runs
    menu <name> within <seconds>            that menu opens (BarterMenu: the trade window)
    save <name> / load <name>       a save of the hidden copy's own; load waits until the player stands again
    logged <text> / quiet <text>    the Papyrus log has a line with that text since the case began (3 s) / has none
    shot <file name>
"""
import argparse
import json
import math
import os
import re
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(REPO, "src")]
import bridge  # noqa: E402
import hidden_launch  # noqa: E402
import test_instance as TI  # noqa: E402
from fo4sf import fo4land  # noqa: E402

OUT = os.path.join(REPO, "out", "harness")
FALL = 1.0                                               # metres under a "floor" step's spot that count as fallen
LOOK = 0.05                                              # seconds between two looks of "smooth"
REF = re.compile(r"\{([^:{}]+\.es[mpl]):([0-9A-Fa-f]{1,6})\}", re.I)
SMALL, MEDIUM = 0x100, 0x400                             # TES4 flags of the plugins that take no full load index
BLUEPRINT = 0x800                                        # ... and of BlueprintShips-*: loaded after every other
TEXT_STEPS = ("console", "case", "logged", "quiet", "say", "offered", "notoffered")   # the rest of the line is one text
NEAR = 4.0                                               # metres: near enough to speak to somebody
SPEECH = 90.0                                            # seconds one answer may last
LOOSE = ("meshes", "geometries", "materials", "textures", "sound", "scripts", "animtextdata")


# ---- what an instance needs (pure parts tested in tests/test_game_case.py) ----

def masters(path: str) -> list:
    with open(path, "rb") as fh:
        head = fh.read(24)
        data = fh.read(struct.unpack_from("<I", head, 4)[0])
    return [bytes(d).rstrip(b"\0").decode("latin-1") for s, d in fo4land.iter_subrecords(data) if s == b"MAST"]


def flags(path: str) -> int:
    with open(path, "rb") as fh:
        return struct.unpack_from("<I", fh.read(12), 8)[0]


def closure(plugin: str, find) -> list:
    """[(name, path)] of the plugin and its masters, each after its own; find(name) -> path or None."""
    out = {}

    def need(name, by):
        if name.lower() in out:
            return
        path = find(name)
        if not path:
            raise SystemExit(f"{name} (needed by {by}) is in no mod folder and not in the game's Data")
        for m in masters(path):
            need(m, name)
        out[name.lower()] = (name, path)
    need(plugin, "the command line")
    return list(out.values())


def load_index(order: list, flag) -> dict:
    """{plugin (lower case): its FormID's top byte} in load order; flag(name) -> TES4 flags. Small and medium plugins
    share one top byte each and are not listed; blueprint plugins come last (seen in game 2026-12-22: ShatteredSpace
    is 01 although BlueprintShips-Starfield stands before it)."""
    full = [n for n in order if not flag(n) & (SMALL | MEDIUM)]
    full.sort(key=lambda n: bool(flag(n) & BLUEPRINT))
    return {n.lower(): i for i, n in enumerate(full)}


def resolve(text: str, index: dict) -> str:
    """`{Plugin.esm:00ABCD}` -> the FormID in this load order."""
    def one(m):
        if m.group(1).lower() not in index:
            raise ValueError(f"{m.group(1)} is not loaded (or takes no full index)")
        return "%02X%06X" % (index[m.group(1).lower()], int(m.group(2), 16))
    return REF.sub(one, text)


def parse_nodes(lines: list) -> dict:
    """{node name: ((x, y, z), 9 rotation numbers)} of a `nodes` reply; the first of a name counts."""
    out = {}
    for line in lines:
        bits = line.split(" | ")
        if len(bits) != 3:
            continue
        name = bits[0].split(" ", 1)[1] if " " in bits[0] else ""
        out.setdefault(name, (tuple(map(float, bits[1].split())), tuple(map(float, bits[2].split()))))
    return out


def parse_answers(lines: list):
    """[(index, can be chosen, text)] of an `answers` reply; None: no talk; []: somebody speaks."""
    if any(s == "<<no dialogue>>" for s in lines):
        return None
    out = []
    for line in lines:
        m = re.match(r"(\d+) ([01]) (.*)$", line)
        if m:
            out.append((int(m.group(1)), m.group(2) == "1", " ".join(m.group(3).split())))
    return out


def pick(answers: list, text: str) -> int:
    """The index of the one answer with that text, or with it as a part; raises ValueError."""
    want = " ".join(text.split()).lower()
    hits = [a for a in answers if a[2].lower() == want] or [a for a in answers if want in a[2].lower()]
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} answers are \"{text}\"; offered: " + (" / ".join(a[2] for a in answers) or "nothing"))
    if not hits[0][1]:
        raise ValueError(f"\"{hits[0][2]}\" cannot be chosen")
    return hits[0][0]


def distance(a, b) -> float:
    return math.dist(a[0], b[0])


def turn(a, b) -> float:
    """Degrees between two rotations (9 numbers each)."""
    trace = sum(x * y for x, y in zip(a[1], b[1]))
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1) / 2))))


def parse_case(text: str) -> list:
    """[(line number, step, [arguments])]."""
    out = []
    counts = {"cell": 1, "wait": 1, "case": 1, "remember": 3, "moved": 6, "still": 6, "turned": 6, "shot": 1,
              "smooth": 6, "smoothturn": 6, "logged": 1, "quiet": 1,
              "walk": 4, "blocked": 4, "floor": 5, "talk": 3, "offered": 1, "notoffered": 1, "say": 1, "quick": 1,
              "stage": 4, "ended": 3, "reached": 4, "unreached": 2, "save": 1, "load": 1,
              "menu": 3}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        step, _, rest = line.partition(" ")
        args = [rest.strip()] if step in TEXT_STEPS else rest.split()
        want = 1 if step == "console" else counts.get(step)
        if want is None or len(args) != want or not args[0]:
            raise ValueError(f"line {n}: {line}")
        if step in ("moved", "turned") and args[4] != "within" \
                or step in ("still", "smooth", "smoothturn") and args[4] != "for" \
                or step == "floor" and args[3] != "for" \
                or step in ("talk", "ended", "menu") and args[1] != "within" or step in ("stage", "reached") and args[2] != "within" \
                or step == "quick" and args[0] not in ("on", "off") \
                or step in ("walk", "blocked") and args[2] != {"walk": "within", "blocked": "for"}[step]:
            raise ValueError(f"line {n}: {line}")
        out.append((n, step, args))
    return out


# ---- the instance ----

def finder(mods: str, data: str, fresh=()):
    """find(name) for closure: the mod folders (a plugin in several: the one named after it, else the newest). fresh:
    plugins by path, taken from there (a build that is not installed)."""
    where, given = {}, {os.path.basename(p).lower(): os.path.abspath(p) for p in fresh}
    for mod in sorted(os.listdir(mods)):
        folder = os.path.join(mods, mod)
        for f in os.listdir(folder) if os.path.isdir(folder) else []:
            if f.lower().endswith((".esm", ".esp", ".esl")):
                where.setdefault(f.lower(), []).append(os.path.join(folder, f))

    def find(name):
        if name.lower() in given:
            return given[name.lower()]
        found = where.get(name.lower(), [])
        plain = lambda s: re.sub(r"\W", "", s).lower()                                            # noqa: E731
        named = [p for p in found if plain(os.path.basename(os.path.dirname(p))) == plain(name[:-4])]
        if found:
            return (named or [max(found, key=os.path.getmtime)])[0]
        path = os.path.join(data, name)
        return path if os.path.exists(path) else None
    return find


def wanted_files(plugins: list, data: str, records_only=()) -> dict:
    """{path in Data (lower case): source} of the plugins with their archives and, from a mod folder, the assets."""
    out = {}
    skip = {n.lower() for n in records_only}
    for name, path in plugins:
        folder, stem = os.path.dirname(path), os.path.splitext(name)[0].lower() + " - "
        out[name] = path
        for f in os.listdir(folder):
            if f.lower().endswith(".ba2") and f.lower().startswith(stem):
                out[f] = os.path.join(folder, f)
        if os.path.normcase(folder) == os.path.normcase(data) or name.lower() in skip:
            continue
        for part in os.listdir(folder):
            if part.lower() in LOOSE and os.path.isdir(os.path.join(folder, part)):
                for d, _s, names in os.walk(os.path.join(folder, part)):
                    for f in names:
                        out[os.path.relpath(os.path.join(d, f), folder)] = os.path.join(d, f)
    return out


def current(src: str, dst: str) -> bool:
    try:
        a, b = os.stat(src), os.stat(dst)
    except OSError:
        return False
    return a.st_size == b.st_size and abs(a.st_mtime - b.st_mtime) < 2


def build(a) -> int:
    starfield = os.path.abspath(a.starfield)
    data = os.path.join(starfield, "Data")
    inst = TI.Instance(a.instance_dir or os.path.join(os.path.splitdrive(starfield)[0] + os.sep, "S2S Test Quests"))
    if TI.running_pid(inst):
        raise SystemExit("the instance's game is running: stop it first")
    roots = [n for n in os.listdir(starfield) if os.path.isfile(os.path.join(starfield, n))]
    fresh = ([a.plugin] if os.path.dirname(a.plugin) else []) + a.fresh
    plugins = closure(os.path.basename(a.plugin), finder(a.mods, data, fresh))
    ours = [(n, p) for n, p in plugins if n.lower() not in {m.lower() for m in TI.BASE_MASTERS}]
    files = {f: os.path.join(starfield, f) for f in TI.vanilla_files(roots, os.listdir(data), [])}
    files.update({os.path.join("Data", k): v for k, v in wanted_files(ours, data, a.records_only).items()})
    for p in a.sfse:
        files[os.path.join("Data", "SFSE", "Plugins", os.path.basename(p))] = os.path.abspath(p)
    have = {}
    if os.path.exists(inst.state):
        with open(inst.state, encoding="utf-8") as fh:
            have = json.load(fh).get("files", {})
    for rel in set(have) - set(files):                    # placed by an earlier build, wanted no more
        if os.path.exists(os.path.join(inst.root, rel)):
            os.remove(os.path.join(inst.root, rel))
    stale = {r: s for r, s in files.items() if not current(s, os.path.join(inst.root, r))}
    copied = 0
    for rel, src in stale.items():
        copied += TI._place(src, os.path.join(inst.root, rel), True) == "copy"
    with open(os.path.join(inst.root, "steam_appid.txt"), "w") as fh:
        fh.write(TI.STEAM_APP_ID)
    ini = ["StarfieldCustom.ini:Papyrus:bEnableLogging=1", "StarfieldCustom.ini:Papyrus:bEnableTrace=1",
           "StarfieldCustom.ini:Papyrus:bLoadDebugInformation=1"] + a.ini
    TI.write_profile(inst, [n for n, _p in ours], ini, a.prefs_from)
    official = TI.official_masters(os.listdir(data))
    order = official + [n for n, _p in ours]
    at = {n.lower(): p for n, p in ours}
    index = load_index(order, lambda n: flags(at.get(n.lower()) or os.path.join(data, n)))
    with open(inst.state, "w", encoding="utf-8") as fh:
        json.dump({"starfield": starfield, "sfse_dll": TI.sfse_dll(roots), "plugins": [n for n, _p in ours],
                   "index": index, "files": files, "ini": ini}, fh, indent=1)
    print(f"instance ready: {inst.root} ({len(files)} files, {len(stale)} new or changed, {copied} of them copied)")
    print("plugins: " + ", ".join(n for n, _p in ours))
    return 0


# ---- a run ----

class Failed(Exception):
    pass


class Run:
    def __init__(self, inst, br, index, out, clock=time):
        self.inst, self.b, self.index, self.out, self.clock = inst, br, index, out, clock
        self.kept, self.quick = {}, False
        self.papyrus = lambda: papyrus_log(inst)
        self.check = lambda: make_way(inst.root)            # before every step: the owner's own game comes first
        self.seen = 0                                       # characters of the Papyrus log before this case

    def nodes(self, ref):
        lines = bridge.console_result(self.b.request("nodes " + resolve(ref, self.index)))
        found = parse_nodes(lines)
        if not found:
            raise Failed(f"{ref}: {' '.join(lines) or 'no nodes'}")
        return found

    def part(self, ref, node):
        found = self.nodes(ref)
        if node not in found:
            raise Failed(f"{ref} has no part {node}: {', '.join(sorted(found))}")
        return found[node]

    def step(self, step, args):
        """What it did, for the report; raises Failed."""
        self.check()
        if step == "console":
            return " / ".join(self.b.console(resolve(args[0], self.index)))
        if step == "wait":
            end = self.clock.time() + float(args[0])
            while (left := end - self.clock.time()) > 0:
                self.clock.sleep(min(left, 2.0))
                self.check()
            return ""
        if step == "cell":
            return self.cell(args[0])
        if step == "shot":
            path, level = TI.shot(self.inst, os.path.join(self.out, args[0]))
            return f"{path} brightness {level:.1f}"
        if step in ("logged", "quiet"):
            return self.log_line(args[0], step == "logged")
        if step in ("walk", "blocked"):
            return self.walk(args[0], float(args[1]), float(args[3]), step == "walk")
        if step == "floor":
            return self.floor([float(v) for v in args[:3]], float(args[4]))
        if step == "talk":
            return self.talk(args[0], float(args[2]))
        if step == "say":
            return self.say(args[0])
        if step in ("offered", "notoffered"):
            return self.offered(args[0], step == "offered")
        if step == "quick":
            self.quick = args[0] == "on"
            return ""
        if step == "stage":
            return self.stage(args[0], r"%d\b" % int(args[1]), args[1], float(args[3]))
        if step in ("reached", "unreached"):
            return self.reached(args[0], int(args[1]), step == "reached", float(args[3]) if step == "reached" else 0)
        if step == "ended":
            return self.stage(args[0], r"\d+ ended", "ended", float(args[2]))
        if step == "menu":
            return self.menu(args[0], float(args[2]))
        if step in ("save", "load"):
            return self.save(args[0]) if step == "save" else self.load(args[0])
        name, ref, node = args[:3]
        if step in ("smooth", "smoothturn"):
            return self.smooth(ref, node, float(args[3]), float(args[5]), step == "smoothturn")
        if step == "remember":
            self.kept[name] = self.part(ref, node)
            return "at " + " ".join(f"{v:.2f}" for v in self.kept[name][0])
        if name not in self.kept:
            raise Failed(f"{name} was not remembered")
        limit, seconds = float(args[3]), float(args[5])
        measure = turn if step == "turned" else distance
        unit = "degrees" if step == "turned" else "m"
        end, most, got = self.clock.time() + seconds, 0.0, 0.0
        while True:
            got = measure(self.kept[name], self.part(ref, node))
            most = max(most, got)
            if step == "still" and got > limit:
                raise Failed(f"{node} moved {got:.2f} m")
            if step != "still" and got >= limit:
                return f"{got:.2f} {unit}"
            if self.clock.time() >= end:
                break
            self.clock.sleep(0.1)
        if step == "still":
            return f"at most {most:.2f} m"
        raise Failed(f"{node}: {most:.2f} {unit} in {seconds:g} s, wanted {limit:g}")

    def smooth(self, ref, node, limit, seconds, turning):
        """The largest step between two looks; a look that came late may show as many steps as it missed."""
        measure, unit = (turn, "degrees") if turning else (distance, "m")
        last, at = self.part(ref, node), self.clock.time()
        end, most, way = at + seconds, 0.0, 0.0
        while self.clock.time() < end:
            self.clock.sleep(LOOK)
            now, t = self.part(ref, node), self.clock.time()
            step = measure(last, now)
            most, way = max(most, step / max(1.0, (t - at) / LOOK)), way + step
            last, at = now, t
        if most > limit:
            raise Failed(f"{node} jumped {most:.2f} {unit} (of {way:.2f} in all)")
        if way < limit:
            raise Failed(f"{node} did not move")
        return f"{way:.2f} {unit} in steps of at most {most:.2f}"

    def place(self, ref):
        """Where somebody stands, or None while they have no 3D."""
        found = parse_nodes(self.b.request("nodes " + resolve(ref, self.index)))
        return next(iter(found.values()))[0] if found else None

    def talk(self, ref, seconds):
        """A passer-by walks on and may only greet: go to them and speak again every few seconds."""
        end, who, spoke = self.clock.time() + seconds, resolve(ref, self.index), -math.inf
        self.b.console("player.moveto " + who)
        moved, said = self.clock.time(), 0
        while self.clock.time() < end:
            self.clock.sleep(0.5)
            self.check()
            now, them, me = self.clock.time(), self.place(ref), self.place("14")
            offer = parse_answers(self.b.request("answers")) if said else None
            if offer:
                return "offers " + " / ".join(a[2] for a in offer)
            if not them or not me or now - moved < 1.5:
                continue
            if math.dist(them, me) > NEAR:
                if now - moved > 5:
                    self.b.console("player.moveto " + who)
                    moved = now
            elif offer is None and now - spoke > 4:
                self.b.console(who + ".activate player")
                spoke, said = now, said + 1
        raise Failed(f"{ref} offers nothing to say (spoken to {said} times)")

    def say(self, text):
        index = pick(parse_answers(self.b.request("answers")) or [], text)
        start = self.clock.time()
        while not self.taken(index):                        # the menu ignores clicks for a moment after it opens
            if self.clock.time() > start + 6:
                raise Failed("the menu does not take the answer")
        while self.clock.time() < start + SPEECH:
            self.clock.sleep(0.5)
            self.check()
            offer = parse_answers(self.b.request("answers"))
            took = f"{self.clock.time() - start:.0f} s, then "
            if offer is None:
                return took + "the talk ends"
            if offer:
                return took + "offers " + " / ".join(a[2] for a in offer)
            if self.quick:
                self.b.request("skip")
        raise Failed(f"no end of the answer in {SPEECH:g} s")

    def taken(self, index):
        """Clicks; True once the list is gone (it closes within 0.3 s when the click counts)."""
        got = self.b.request(f"answer {index}")
        if "<<picked>>" not in got:
            raise Failed(" ".join(got))
        end = self.clock.time() + 1
        while self.clock.time() < end:
            self.clock.sleep(0.05)
            if not parse_answers(self.b.request("answers")):
                return True
        return False

    def offered(self, text, wanted):
        offer = parse_answers(self.b.request("answers")) or []
        if any(" ".join(text.split()).lower() in a[2].lower() for a in offer) != wanted:
            raise Failed("offered: " + (" / ".join(a[2] for a in offer) or "nothing"))
        return ""

    def menu(self, name, seconds):
        end = self.clock.time() + seconds
        while bridge.console_result(self.b.request("menu " + name)) != ["open"]:
            if self.clock.time() >= end:
                raise Failed(f"{name} does not open within {seconds:g} s")
            self.clock.sleep(0.25)
        return "open"

    def stage(self, quest, pattern, wanted, seconds):
        end = self.clock.time() + seconds
        while True:
            got = bridge.console_result(self.b.request("stage " + resolve(quest, self.index)))
            if re.match(pattern, got[0] if got else ""):
                return "stage " + got[0]
            if self.clock.time() >= end:
                raise Failed(f"stage {' '.join(got)}, wanted {wanted}")
            self.clock.sleep(0.25)

    def reached(self, quest, stage, wanted, seconds):
        end = self.clock.time() + seconds
        while True:
            got = bridge.console_result(self.b.request(f"stage {resolve(quest, self.index)} {stage}"))
            if got == [str(int(wanted))]:
                return ""
            if self.clock.time() >= end:
                now = bridge.console_result(self.b.request("stage " + resolve(quest, self.index)))
                raise Failed(f"stage {stage} was {'not ' if wanted else ''}reached (now {' '.join(now)})")
            self.clock.sleep(0.25)

    def save(self, name):
        path = os.path.join(self.inst.my_games, "Saves", name + ".sfs")
        old = os.path.getmtime(path) if os.path.exists(path) else 0
        self.b.console("save " + name)
        end, size = self.clock.time() + 20, -1
        while self.clock.time() < end:
            self.clock.sleep(1)
            if os.path.exists(path) and os.path.getmtime(path) > old:
                if os.path.getsize(path) == size:           # written to its end
                    return f"{size:,} bytes"
                size = os.path.getsize(path)
        raise Failed("no save was written (the game refuses one during a talk)")

    def load(self, name):
        self.b.console("load " + name)
        self.clock.sleep(2)
        return self.arrive(f"save {name}")

    def walk(self, ref, near, seconds, wanted):
        """No key or mouse: the player is handed to the AI, as in Starfield's own scenes, and gets the controls back."""
        there = next(iter(self.nodes(ref).values()))[0]
        self.b.console('cgf "Game.SetPlayerAIDriven" 1')
        end, best, first, here = self.clock.time() + seconds, math.inf, None, None
        try:
            self.b.console(f'player.cf "Actor.PathToReference" {resolve(ref, self.index)} 1.0 1.0')
            while self.clock.time() < end and not (wanted and best <= near):
                self.clock.sleep(0.25)
                self.check()
                here = next(iter(self.nodes("14").values()))[0]
                first = first or here
                best = min(best, math.dist(here, there))
        finally:
            self.b.console('cgf "Game.SetPlayerAIDriven" 0')
        said = f"{best:.2f} m from it at the nearest, {math.dist(first, here):.2f} m walked"
        if (best <= near) != wanted:
            raise Failed(said)
        if not wanted and math.dist(first, here) < 0.5:
            raise Failed("the player did not walk at all, so nothing was blocked")
        return said

    def floor(self, spot, seconds):
        """Fallen counts at any look: a cell puts a player who fell out of it back at its start."""
        for axis, v in zip("xyz", spot):
            self.b.console(f"player.setpos {axis} {v:g}")
        end, low, here = self.clock.time() + seconds, math.inf, None
        while self.clock.time() < end:
            self.clock.sleep(0.2)
            here = next(iter(self.nodes("14").values()))[0]
            low = min(low, here[2])
            if low < spot[2] - FALL:
                raise Failed(f"fell to {low:.2f}")
        if math.dist(here[:2], spot[:2]) > FALL:
            raise Failed(f"ended up at {here[0]:.2f} {here[1]:.2f} {here[2]:.2f}")
        return f"stands at {here[2]:.2f}"

    def log_line(self, text, wanted):
        end = self.clock.time() + (3 if wanted else 0)
        while True:
            hit = next((s for s in self.papyrus()[self.seen:].splitlines() if text.lower() in s.lower()), None)
            if hit or self.clock.time() >= end:
                break
            self.clock.sleep(0.25)
        if bool(hit) != wanted:
            raise Failed(f"in the Papyrus log: {hit}" if hit else f"not in the Papyrus log: {text}")
        return hit or ""

    def cell(self, edid):
        """coc, then wait until the player has 3D and the position no longer jumps (the bridge answers in between)."""
        self.b.console("coc " + edid)
        return self.arrive(edid)

    def arrive(self, where):
        end, still, last = self.clock.time() + 120, 0, None
        while self.clock.time() < end:
            self.clock.sleep(1)
            self.check()
            lines = self.b.request("nodes 14")
            here = parse_nodes(lines)
            root = next(iter(here.values()))[0] if here else None
            still = still + 1 if root and last and math.dist(root, last) < 0.5 else 0
            last = root
            if still >= 3:
                return "player at " + " ".join(f"{v:.2f}" for v in root)
        raise Failed(f"the player never arrived in {where}")

    def play(self, steps) -> dict:
        cases, name, ok = {}, "start", True
        cases[name] = {"ok": True, "steps": []}
        for n, step, args in steps:
            if step == "case":
                name, ok, self.seen = args[0], True, len(self.papyrus())
                cases[name] = {"ok": True, "steps": []}
                continue
            if not ok:
                continue
            try:
                got = self.step(step, args)
            except (Failed, ValueError) as err:
                got, ok = f"FAILED: {err}", False
                cases[name]["ok"] = False
            cases[name]["steps"].append([n, f"{step} {' '.join(args)}", got])
            print(f"  [{name}] {step} {' '.join(args)}: {got}", flush=True)
            if name == "start" and not ok:
                break
        return cases


class OwnersGame(bridge.BridgeError):
    """Another Starfield runs: two do not fit in this PC's memory (0.5 GB was left, 2026-12-22), and it may be played."""


def other_games(root: str, images=None) -> list:
    """Pids of every Starfield that does not run from the folder `root`."""
    if images is None:
        images = {pid: hidden_launch.process_image(pid) for pid in process_ids()}
    return sorted(pid for pid, image in images.items() if image and not hidden_launch.under(image, root)
                  and re.split(r"[\\\\/]", image)[-1].lower() == "starfield.exe")


def process_ids() -> list:
    import ctypes
    from ctypes import wintypes
    ids, got = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    if not ctypes.WinDLL("psapi").EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(got)):
        raise OSError("the running programs could not be listed")
    return [p for p in ids[:got.value // ctypes.sizeof(wintypes.DWORD)] if p]


def make_way(root: str, others=other_games):
    pids = others(root)
    if pids:
        raise OwnersGame(f"another Starfield is running (pid {', '.join(map(str, pids))}): the hidden copy makes way")


def steam_ready() -> bool:
    """Steam runs and is signed in. Without it Starfield starts Steam (on the hidden desktop, where nobody can see
    or close it) and quits within a second, with no window, log or dump (2026-12-22)."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as key:
            pid, user = (winreg.QueryValueEx(key, n)[0] for n in ("pid", "ActiveUser"))
    except OSError:
        return False
    return bool(user) and os.path.basename(hidden_launch.process_image(pid) or "").lower() == "steam.exe"


def connect(inst, timeout: float):
    """The bridge, or BridgeError as soon as the game is gone."""
    end = time.time() + timeout
    while True:
        try:
            return bridge.Bridge(bridge.instance_pipe(inst.root), 0)
        except bridge.BridgeError:
            make_way(inst.root)
            if not TI.running_pid(inst):
                raise bridge.BridgeError("the game quit before its data was loaded")
            if time.time() > end:
                raise
            time.sleep(1)


def papyrus_log(inst) -> str:
    path = os.path.join(inst.my_games, "Logs", "Script", "Papyrus.0.log")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def script_errors(log: str) -> list:
    """Error lines of our scripts (the namespace Skyrim:), each once, without its time."""
    out = []
    for line in log.splitlines():
        text = re.sub(r"^\[[^\]]*\]", "", line)
        if re.search(r"skyrim:", text, re.I) and re.search(r"error|cannot|unable|warning|not converted", text, re.I):
            if text not in out:
                out.append(text)
    return out


def run(a) -> int:
    with open(a.case, encoding="utf-8") as fh:
        steps = parse_case(fh.read())
    inst = TI.Instance(a.instance_dir)
    state = inst.load()
    out = os.path.join(OUT, os.path.splitext(os.path.basename(a.case))[0])
    os.makedirs(out, exist_ok=True)
    if not steam_ready():
        raise SystemExit("Steam is not running and signed in: start it first (the game would only start it and quit)")
    if other_games(inst.root):
        raise SystemExit("another Starfield is running: close it first (the hidden copy never runs next to it)")
    before = {p: TI.file_state(p) for p in TI.player_profile_files()}
    started = time.time()
    if not a.attach:
        TI.launch(inst)
    cases, crashed, trouble, way = {}, False, "", False
    try:
        with connect(inst, a.timeout) as b:
            print(f"bridge after {time.time() - started:.0f} s: {b.ping()}")
            if not a.attach:
                time.sleep(a.menu)                        # the main menu comes a little after the data
            r = Run(inst, b, state["index"], out)
            cases = r.play(steps)
    except (bridge.BridgeError, OSError) as err:
        trouble, way = str(err), isinstance(err, OwnersGame)
        print("run broken off:", trouble)
    finally:
        crashed = not TI.running_pid(inst)
        if way or not a.keep:
            TI.stop(inst)
    log = papyrus_log(inst)
    with open(os.path.join(out, "papyrus.log"), "w", encoding="utf-8") as fh:
        fh.write(log)
    errors = script_errors(log)
    touched = [p for p, s in before.items() if TI.file_state(p) != s]
    good = bool(cases) and all(c["ok"] for c in cases.values()) and not crashed and not trouble
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump({"ok": good, "seconds": round(time.time() - started, 1), "crashed": crashed, "trouble": trouble,
                   "cases": cases, "script_errors": errors, "player_files_changed": touched}, fh, indent=1)
    print(f"\n{sum(c['ok'] for c in cases.values())} of {len(cases)} cases pass; {time.time() - started:.0f} s; "
          f"{'GAME CRASHED; ' if crashed else ''}{len(errors)} script error lines; papyrus log {len(log):,} bytes")
    for name, c in cases.items():
        print(f"  {'PASS' if c['ok'] else 'FAIL'} {name}" + ("" if c["ok"] else ": " + c["steps"][-1][2]))
    for e in errors[:12]:
        print("  - " + e[:220])
    if touched:
        print("  your own profile files changed during the run: " + ", ".join(touched))
    return 0 if good else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--starfield", required=True)
    b.add_argument("--mods", required=True, help="MO2's mods folder")
    b.add_argument("--plugin", required=True, help="its name in the mods, or the path of a build not installed")
    b.add_argument("--sfse", action="append", default=[], help="an SFSE plugin DLL or Address Library bin")
    b.add_argument("--records-only", action="append", default=[], help="a plugin whose loose files stay out")
    b.add_argument("--fresh", action="append", default=[], help="the path of another plugin's build not installed")
    b.add_argument("--instance-dir")
    b.add_argument("--ini", action="append", default=[])
    b.add_argument("--prefs-from", default=os.path.join(os.path.expanduser("~"), "Documents", "My Games", "Starfield",
                                                        "StarfieldPrefs.ini"))
    r = sub.add_parser("run")
    r.add_argument("--case", required=True)
    r.add_argument("--instance-dir", required=True)
    r.add_argument("--timeout", type=float, default=180)
    r.add_argument("--menu", type=float, default=8, help="seconds from the data being loaded to the main menu")
    r.add_argument("--keep", action="store_true")
    r.add_argument("--attach", action="store_true", help="play in the instance's game that runs already (--keep)")
    a = ap.parse_args(argv)
    return {"build": build, "run": run}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
