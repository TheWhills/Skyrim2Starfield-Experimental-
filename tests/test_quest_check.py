"""scripts/harness/quest_check.py: every quest started and all its stages set, on a made-up plugin and a made-up game."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "scripts", "harness"), os.path.join(ROOT, "src"), os.path.join(ROOT, "tests")]

import bridge  # noqa: E402
import quest_check as C  # noqa: E402
from fo4sf import sfplugin  # noqa: E402
from test_game_case import Clock  # noqa: E402


class Game:
    """Quest 5 starts; its stage 20 never counts, 25 sends the player away (4 s of loading), 30 writes an error half a second later, 40 crashes the game."""

    def __init__(self, clock, log):
        self.clock, self.log, self.on, self.done, self.late, self.asked = clock, log, False, set(), None, []
        self.marked, self.loaded, self.away = False, None, 0.0

    def console(self, line):
        self.asked.append(line)
        if line == "startquest 02000005":
            self.on = not self.done                          # one that ended does not come back
        if line == "startquest 02000009":
            self.marked = True
        if line.startswith("load"):
            self.loaded = self.clock.now + 1                 # the load takes a second
        if line.startswith("setstage"):
            n = int(line.split()[2])
            if n == 40:
                raise bridge.BridgeError("pipe closed")
            if self.on and self.clock.now >= self.away:
                self.done |= {n} - {20}
                self.away = self.clock.now + 4 if n == 25 else self.away
            self.on = self.on and n != 35                    # 35 ends the quest
            if n == 30:
                self.late = self.clock.now + 0.5
        return []

    def request(self, line):
        if self.late is not None and self.clock.now >= self.late:
            self.late = None
            with open(self.log, "ab") as fh:
                fh.write(b"[12/22/2026 - 01:00:00PM] error: Cannot call Enable() on a None object\n"
                         b"[12/22/2026 - 01:00:00PM] error: [Skyrim:QF_A (02000005)] cannot find 12\nother line\n")
        if self.loaded is not None and self.clock.now >= self.loaded:
            self.loaded, self.on, self.marked, self.done = None, False, False, set()
        if line == "nodes 14":
            return ["0 player | 0.0 0 0 | 1 0 0 0 1 0 0 0 1", "<<ok>>"]
        _w, form, *n = line.split()
        if n:
            return [str(int(int(n[0]) in self.done)), "<<ok>>"]
        if form == "02000009":
            return [f"0 {'running' if self.marked else 'ended'} 1", "<<ok>>"]
        return [f"{max(self.done, default=0)} {'running' if self.on and form == '02000005' else 'ended'} 111", "<<ok>>"]


class QuestCheckTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "Papyrus.0.log")
        self.clock = Clock()
        self.game = Game(self.clock, self.path)
        self.check = C.Check(self.game, 2, C.Log(self.path), 9, clock=self.clock)

    def test_a_quest_with_a_stage_that_fails_and_a_late_error(self):
        r = self.check.quest("A", 5, [10, 20, 30])
        self.assertEqual((r["started"], r["missed"], r["stages"], r["state"]), (True, [20], 3, "30 running 111"))
        self.assertEqual(r["errors"], [" error: [Skyrim:QF_A (02000005)] cannot find 12"])
        self.assertEqual(C.verdict(r), "stage missing")
        self.assertEqual(C.verdict({**r, "missed": []}), "script errors")
        self.assertEqual(C.verdict({**r, "missed": [], "errors": []}), "clean")

    def test_a_stage_set_while_a_place_loads_is_set_again(self):
        self.assertEqual(self.check.quest("A", 5, [10, 25, 50, 60])["missed"], [])
        self.assertGreater(self.game.asked.count("setstage 02000005 50"), 1)
        self.assertEqual(self.game.asked.count("setstage 02000005 60"), 1)

    def test_what_a_script_did_not_find_counts_for_the_quest_it_ran_for(self):
        log = ("[12/22/2026 - 01:00:00PM] error: Cannot call Enable() on a None object, aborting function call\nstack:\n"
               '\t[ (00000014)].Actor.Enable() - "<native>" Line ?\n'
               '\t[Skyrim_A (02000005)].Skyrim:QF_A_01.Fragment_4() - "QF_A_01.psc" Line 68\n') * 2
        other = log.replace("Skyrim:QF_A_01", "Bethesda").replace("Skyrim_A", "SQ_Env")
        self.assertEqual(C.gaps(log + other + "[x] error: no stack\n"),
                         {"A": ["Cannot call Enable() on a None object, aborting function call - QF_A_01.Fragment_4"]})
        self.assertEqual(C.verdict({"started": True, "missed": [], "errors": [], "gaps": ["x"]}), "things missing")

    def test_a_quest_that_does_not_start_and_a_crash(self):
        self.assertEqual(C.verdict(self.check.quest("B", 6, [])), "not started")
        with self.assertRaises(bridge.BridgeError):
            self.check.quest("A", 5, [10, 40])
        self.assertEqual(self.check.now, "stage 40")

    def test_the_next_quest_starts_from_the_save(self):
        self.check.quest("A", 5, [10])
        self.check.fresh()
        self.assertEqual(self.game.asked[-2:], ["startquest 02000009", "load s2s_check"])
        self.assertFalse(self.game.on)

    def test_a_quest_that_ends_midway_is_started_again_for_the_rest(self):
        r = self.check.quest("A", 5, [10, 35, 50, 60])
        self.assertEqual((r["missed"], r["ended_by"], self.game.done), ([], [35], {50, 60}))
        self.assertEqual(self.game.asked.count("load s2s_check"), 1)

    def test_errors_while_the_data_loads_belong_to_the_quest_they_name(self):
        lines = ["Unable to bind script Skyrim:X to Skyrim_C05 (2706E805)", "... on quest Skyrim_C0 (27000001) ..."]
        self.assertEqual(C.at_start(lines, "C05"), lines[:1])

    def test_the_log_is_read_on_and_starts_again_with_a_new_game(self):
        log = C.Log(self.path)
        self.assertEqual(log.new(), "")
        for text, mode in ((b"one\ntwo\n", "wb"), (b"three\n", "ab"), (b"x\n", "wb")):
            with open(self.path, mode) as fh:
                fh.write(text)
            self.assertEqual(log.new(), text.decode())

    def test_the_stages_that_end_a_quest_come_last(self):
        idx = lambda n, f: (b"INDX", struct.pack("<HBB", n, f, 0))                      # noqa: E731
        path = os.path.join(os.path.dirname(self.path), "q.esm")
        with open(path, "wb") as fh:
            fh.write(sfplugin.build([(b"QUST", bytes(24), [(b"EDID", b"Skyrim_A\0"), idx(5, 4), idx(10, 2), idx(20, 0),
                                       (b"QOBJ", bytes(2))], 0x01000005),
                                     (b"QUST", bytes(24), [(b"EDID", b"Skyrim_Behind\0"), idx(1, 0)], 0x01000006),
                                     (b"QUST", bytes(24), [(b"EDID", b"S2SCheckMarker\0")], 0x01000009)], {"hedr_version": 0.96, "form_version": 581}, masters=("Starfield.esm",)))
        self.assertEqual(C.quests(path), [("A", 5, [10, 20, 5])])
        self.assertEqual(C.marker(path), 9)

    def test_the_same_error_of_two_quests_counts_twice_under_one_name(self):
        e = " error: Property %s on script skyrim:%s attached to Skyrim_%s (0D00%04X) cannot be bound"
        r = {n: {"started": True, "missed": [], "errors": [e % ("P", n, n, i)]} for i, n in enumerate(("a", "b"))}
        r["d"] = {"started": True, "missed": [], "errors": r["a"]["errors"] + r["b"]["errors"]}    # a save was loaded
        r["c"] = {"started": True, "missed": [], "errors": [], "crash": "game gone at stage 40"}
        out = C.summary(r)
        self.assertEqual(out[0], "4 quests: 2 script errors, 1 clean, 1 crash")
        self.assertEqual(out[1], "     1 quests: Property P on script <script> attached to Skyrim_a cannot be bound")
        self.assertEqual(out[3], "  crash: c game gone at stage 40")


if __name__ == "__main__":
    unittest.main()
