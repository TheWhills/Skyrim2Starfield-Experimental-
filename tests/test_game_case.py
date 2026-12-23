"""scripts/harness/game_case.py: test cases for the hidden Starfield, on made-up plugins and a made-up game."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "scripts", "harness"), os.path.join(ROOT, "src")]

import game_case as G  # noqa: E402

STILL = "0.0 0.0 0.0 | 1 0 0 0 1 0 0 0 1"


def plugin(path, masters=(), flags=1):
    data = b"".join(b"MAST" + struct.pack("<H", len(m) + 1) + m.encode() + b"\0" for m in masters)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<4sIII", b"TES4", len(data), flags, 0) + bytes(8) + data)


class Clock:
    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


class Game:
    """A bridge whose gate rises 1 m a second from the moment its lever is activated."""

    def __init__(self, clock):
        self.clock, self.pulled, self.asked = clock, None, []
        self.walks = None                                    # the player walks 1 m a second along x, up to a wall at 3 m
        self.stuck = False

    def console(self, command):
        self.asked.append(command)
        if command.endswith(".activate player"):
            self.pulled = self.clock.now
        if "PathToReference" in command and not self.stuck:
            self.walks = self.clock.now
        return []

    def request(self, line):
        self.asked.append(line)
        if line == "nodes 14":
            x = 0.0 if self.walks is None else min(3.0, self.clock.now - self.walks)
            return [f"0 player | {x} 0 0 | 1 0 0 0 1 0 0 0 1", "<<ok>>"]
        if line == "nodes 01000009":
            return ["0 lever | 5.0 0 0 | 1 0 0 0 1 0 0 0 1", "<<ok>>"]
        up = 0.0 if self.pulled is None else min(3.0, self.clock.now - self.pulled)
        return ["0 gate | " + STILL, f"1 Gate01 | 0 0 {up} | 1 0 0 0 1 0 0 0 1", "<<ok>>"]


class Talker(Game):
    """Somebody 2 m away who greets at first, then offers two lines; "Yes." is answered for 3 s and sets stage 10."""

    def __init__(self, clock):
        super().__init__(clock)
        self.spoken, self.said, self.skipped, self.opened = 0, None, 0, None

    def console(self, command):
        self.spoken += command.endswith(".activate player")
        return super().console(command)

    def request(self, line):
        if line.startswith("nodes"):
            return [f"0 body | {2.0 if line == 'nodes 01000009' else 0.0} 0 0 | 1 0 0 0 1 0 0 0 1", "<<ok>>"]
        self.asked.append(line)
        over = self.said is not None and self.clock.now - self.said >= 3 - 2 * bool(self.skipped)
        if line == "answers":
            if self.spoken < 2 or over:
                return ["<<no dialogue>>", "<<ok>>"]
            self.opened = self.clock.now if self.opened is None else self.opened
            return ["<<no answers>>", "<<ok>>"] if self.said is not None else ["0 1 Yes.", "1 1 Yes. Not now", "2 0 Buy", "<<ok>>"]
        if line.startswith("answer "):
            if self.clock.now - self.opened > 0.5:           # like the menu's own timer: an early click counts for nothing
                self.said = self.clock.now
            return ["<<picked>>", "<<ok>>"]
        if line == "skip":
            self.skipped += 1
            return ["<<skipped>>", "<<ok>>"]
        if line.startswith("menu "):
            return ["open" if over and line == "menu BarterMenu" else "closed", "<<ok>>"]
        if line == "stage 01000001 10":
            return [str(int(over)), "<<ok>>"]
        return ["10 ended 110" if over else "0 running 111", "<<ok>>"]


class PlanTests(unittest.TestCase):
    def test_masters_first_and_their_own_masters_before_them(self):
        with tempfile.TemporaryDirectory() as d:
            for name, ms in (("Starfield.esm", ()), ("Hair.esm", ("Starfield.esm",)),
                             ("Town.esm", ("Starfield.esm", "Hair.esm")), ("Quests.esm", ("Town.esm",))):
                plugin(os.path.join(d, name), ms)
            find = lambda n: next((os.path.join(d, f) for f in os.listdir(d) if f.lower() == n.lower()), None)  # noqa: E731
            self.assertEqual([n for n, _p in G.closure("Quests.esm", find)],
                             ["Starfield.esm", "Hair.esm", "Town.esm", "Quests.esm"])
            plugin(os.path.join(d, "Bad.esm"), ("Gone.esm",))
            with self.assertRaises(SystemExit):
                G.closure("Bad.esm", find)

    def test_small_and_medium_plugins_take_no_index(self):
        flags = {"A.esm": 1, "Ships.esm": 1 | G.BLUEPRINT, "Medium.esm": 1 | G.MEDIUM, "Small.esm": 1 | G.SMALL, "B.esm": 1}
        index = G.load_index(list(flags), flags.get)
        self.assertEqual(index, {"a.esm": 0, "b.esm": 1, "ships.esm": 2})
        self.assertEqual(G.resolve("{B.esm:00ABC}.activate player", index), "01000ABC.activate player")
        with self.assertRaises(ValueError):
            G.resolve("{Small.esm:1}", index)

    def test_files_of_a_mod_and_of_the_games_data(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("data/Town.esm", "data/Town - Main.ba2", "data/Other - Main.ba2", "data/meshes/x.nif",
                      "mod/Hair.esm", "mod/meshes/h.nif", "mod/meta.ini", "mod/SFSE/p.dll", "face/Face.esm",
                      "face/meshes/f.nif"):
                os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
                open(os.path.join(d, f), "w").close()
            plugins = [("Town.esm", os.path.join(d, "data", "Town.esm")), ("Hair.esm", os.path.join(d, "mod", "Hair.esm")),
                       ("Face.esm", os.path.join(d, "face", "Face.esm"))]
            got = G.wanted_files(plugins, os.path.join(d, "data"), ["face.esm"])
            self.assertEqual(sorted(got), sorted(["Town.esm", "Town - Main.ba2", "Hair.esm",
                                                  os.path.join("meshes", "h.nif"), "Face.esm"]))


class CaseTests(unittest.TestCase):
    def play(self, text, game=Game):
        clock = Clock()
        game = game(clock)
        r = G.Run(None, game, {"b.esm": 1}, "", clock)
        r.check = lambda: None
        r.papyrus = lambda: "old line\n" + ("" if game.pulled is None else "gate Opening\n")
        out = sys.stdout
        sys.stdout = open(os.devnull, "w")
        try:
            return r.play(G.parse_case(text)), game
        finally:
            sys.stdout.close()
            sys.stdout = out

    def test_a_gate_that_opens_and_one_that_does_not(self):
        cases, game = self.play("cell Barrow\n"
                                "case at rest\nremember g {B.esm:1} Gate01\nstill g {B.esm:1} Gate01 0.05 for 3\n"
                                "case shut without a lever\nmoved g {B.esm:1} Gate01 2 within 5\nconsole never\n"
                                "case opens\nconsole {B.esm:2}.activate player\nmoved g {B.esm:1} Gate01 2 within 5\n"
                                "case does not hold still\nremember h {B.esm:1} Gate01\nstill h {B.esm:1} Gate01 0.05 for 1\n"
                                "case no such part\nremember n {B.esm:1} Nothing\n")
        self.assertEqual({k: c["ok"] for k, c in cases.items()},
                         {"start": True, "at rest": True, "shut without a lever": False, "opens": True,
                          "does not hold still": False, "no such part": False})
        self.assertNotIn("never", game.asked)               # a failed case ends there; the next one still runs
        self.assertIn("01000002.activate player", game.asked)

    def test_the_owners_game_comes_first(self):
        images = {4: "", 7: r"D:\S2S Test\Starfield.exe", 8: r"D:\Steam\Starfield\Starfield.exe", 9: r"C:\MO2\ModOrganizer.exe"}
        self.assertEqual(G.other_games(r"D:\S2S Test", images), [8])
        clock = Clock()
        r = G.Run(None, Game(clock), {}, "", clock)
        r.check = lambda: G.make_way("x", lambda root: [8])
        with self.assertRaises(G.OwnersGame):                # not a failed check: the whole run ends
            r.play([(1, "wait", ["1"])])

    def test_walking(self):
        text = "case {0}\n{0} {{B.esm:9}} {1} {2} 6\n"
        for step, near, word, ok in (("walk", 2.5, "within", True), ("walk", 1, "within", False),
                                     ("blocked", 1, "for", True), ("blocked", 2.5, "for", False)):
            cases, game = self.play(text.format(step, near, word))
            self.assertEqual(cases[step]["ok"], ok, (step, near))
            self.assertTrue(game.asked[-1].endswith("AIDriven\" 0"))      # the controls come back either way
        stuck = G.Run(None, Game(Clock()), {"b.esm": 1}, "", Clock())
        stuck.check, stuck.b.stuck = (lambda: None), True
        with self.assertRaises(G.Failed):                    # a player who never sets off proves no gate
            stuck.walk("{B.esm:9}", 1, 6, False)

    def test_a_floor_and_a_hole(self):
        class Spots(Game):
            """Solid ground at 0.0, but none at x = 5: there the player drops and the cell puts them back."""
            def request(self, line):
                at = {a.split()[1]: float(a.split()[2]) for a in self.asked if a.startswith("player.setpos")}
                self.asked.append(line)
                if at["x"] != 5:
                    return [f"0 player | {at['x']} {at['y']} 0.0 | 1 0 0 0 1 0 0 0 1", "<<ok>>"]
                z = -9.0 if self.asked.count(line) == 3 else 0.4
                return [f"0 player | 0 0 {z} | 1 0 0 0 1 0 0 0 1", "<<ok>>"]
        for x, ok in ((2, True), (5, False)):
            r = G.Run(None, Spots(Clock()), {}, "", Clock())
            r.check = lambda: None
            if ok:
                self.assertEqual(r.step("floor", [str(x), "1", "0.5", "for", "2"]), "stands at 0.00")
            else:
                with self.assertRaises(G.Failed):
                    r.step("floor", [str(x), "1", "0.5", "for", "2"])
        self.assertEqual(G.parse_case("floor 1 2 -3.5 for 2"), [(1, "floor", ["1", "2", "-3.5", "for", "2"])])

    def test_a_talk(self):
        go = "case a\ntalk {b.esm:9} within 20\noffered not now\nnotoffered goodbye\nsay yes.\nstage {b.esm:1} 10 within 1\nended {b.esm:1} within 1\n" \
            "reached {b.esm:1} 10 within 1\n"
        cases, game = self.play(go, Talker)
        self.assertTrue(cases["a"]["ok"], cases)
        self.assertEqual(game.spoken, 2)                    # the first time was only a greeting
        self.assertEqual(game.asked.count("answer 0"), 2)   # the first click came too early
        self.assertIn("answer 0", game.asked)               # the whole text goes before a part of another
        self.assertEqual(game.skipped, 0)
        self.assertTrue(self.play("case a\nunreached {b.esm:1} 10\n", Talker)[0]["a"]["ok"])
        self.assertFalse(self.play(go + "unreached {b.esm:1} 10\n", Talker)[0]["a"]["ok"])
        self.assertTrue(self.play("quick on\n" + go, Talker)[1].skipped)
        self.assertTrue(self.play(go + "menu BarterMenu within 2\n", Talker)[0]["a"]["ok"])
        self.assertIn("does not open", self.play(go + "menu Other within 2\n", Talker)[0]["a"]["steps"][-1][2])

    def test_a_talk_that_fails(self):
        start = "case a\ntalk {b.esm:9} within 20\n"
        for step, why in (("say Goodbye", "0 answers"), ("say yes", "2 answers"), ("say Buy", "cannot be chosen"),
                          ("offered Goodbye", "Yes. / Yes. Not now / Buy"), ("notoffered Buy", "offered"),
                          ("stage {b.esm:1} 10 within 1", "stage 0 running 111, wanted 10"), ("ended {b.esm:1} within 1", "wanted ended"),
                          ("reached {b.esm:1} 10 within 1", "stage 10 was not reached (now 0 running 111)")):
            case = self.play(start + step + "\n", Talker)[0]["a"]
            self.assertFalse(case["ok"], step)
            self.assertIn(why, case["steps"][-1][2])
        case = self.play("case a\ntalk {b.esm:9} within 3\n", Talker)[0]["a"]
        self.assertIn("offers nothing to say", case["steps"][-1][2])

    def test_a_save_that_was_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            r = G.Run(type("I", (), {"my_games": d}), Game(Clock()), {}, "", Clock())
            with self.assertRaises(G.Failed):
                r.save("x")
            os.makedirs(os.path.join(d, "Saves"))
            r.b.console = lambda c: open(os.path.join(d, "Saves", "x.sfs"), "w").close()
            self.assertIn("0 bytes", r.save("x"))

    def test_smooth_and_log_lines(self):
        cases, _game = self.play("case smooth\nconsole {B.esm:2}.activate player\nsmooth g {B.esm:1} Gate01 0.06 for 2\n"
                                 "logged opening\nquiet closing\n"
                                 "case later\nquiet opening\nlogged old line\n"
                                 "case jumps\nconsole {B.esm:2}.activate player\nsmooth g {B.esm:1} Gate01 0.01 for 2\n"
                                 "case stands\nwait 5\nsmooth g {B.esm:1} Gate01 0.06 for 1\n")
        self.assertEqual({k: c["ok"] for k, c in cases.items()},
                         {"start": True, "smooth": True, "later": False, "jumps": False, "stands": False})
        self.assertEqual(len(cases["later"]["steps"]), 2)      # only lines since the case began: the second one fails

    def test_turning(self):
        a = ((0, 0, 0), (1, 0, 0, 0, 1, 0, 0, 0, 1))
        b = ((0, 0, 0), (0, 1, 0, -1, 0, 0, 0, 0, 1))
        self.assertAlmostEqual(G.turn(a, b), 90.0)
        self.assertAlmostEqual(G.turn(a, a), 0.0)

    def test_a_wrong_line_is_refused(self):
        for bad in ("jump", "wait", "moved a b c 2 for 3", "still a b c 2 within 3", "walk a 2 for 3", "floor 1 2 3 within 2"):
            with self.assertRaises(ValueError):
                G.parse_case(bad)

    def test_only_our_scripts_errors_once(self):
        log = ("[12/22] error: Cannot call X on a None object\n[1] stack: [gate].Skyrim:NorLever01SCRIPT error\n"
               "[2] stack: [gate].Skyrim:NorLever01SCRIPT error\n[3] vanilla error\n")
        self.assertEqual(len(G.script_errors(log)), 1)



class FinderTests(unittest.TestCase):
    def test_a_build_by_path_goes_before_the_installed_one(self):
        with tempfile.TemporaryDirectory() as d:
            for folder in ("mods/Quests", "out", "data"):
                os.makedirs(os.path.join(d, folder))
            for at in ("mods/Quests/Quests.esm", "out/Quests.esm"):
                open(os.path.join(d, at), "wb").close()
            mods, data, fresh = (os.path.join(d, *x.split("/")) for x in ("mods", "data", "out/Quests.esm"))
            self.assertEqual(G.finder(mods, data)("Quests.esm"), os.path.join(mods, "Quests", "Quests.esm"))
            self.assertEqual(G.finder(mods, data, [fresh])("quests.esm"), fresh)


if __name__ == "__main__":
    unittest.main()
