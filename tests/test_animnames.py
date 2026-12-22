"""fo4sf.animnames: the clip tags and events a converted object's graph needs the game to list, on made-up tables
(2026-12-22)."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fo4sf import animnames as A  # noqa: E402

SHIPPED = {
    A.TABLES + A.ACTIONS: b"<root><table><entry><name>Open</name></entry></table></root>",
    A.TABLES + A.STATES: b"<root><table><entry><name>Opened</name></entry><entry><name>Spin</name></entry></table></root>",
    A.TABLES + A.EVENTS: b"<root><table><entry><name0>Open</name0><name1>Graph Event</name1><name2></name2></entry>"
                         b"<entry><name0>Engine</name0><name1>Special</name1><name2></name2></entry></table></root>"}


def clip(tag, moves, loop=False, events=()):
    t = np.zeros((3, 1, 3))
    if moves:
        t[:, 0, 2] = [0, 1, 2]
    return {"tag": tag, "loop": loop, "events": list(events), "sounds": [], "t": t, "q": np.tile([0.0, 0, 0, 1], (3, 1, 1))}


def gate(*clips, events=()):
    return {"clips": list(clips), "graph": {"name": "G", "nodes": [{"kind": "anim", "tag": c["tag"]} for c in clips],
                                            "links": [(0, 0, {"event": e}) for e in events]}}


class AnimNamesTests(unittest.TestCase):
    def setUp(self):
        self.k = A.known(SHIPPED.get)

    def test_only_unlisted_names_are_added(self):
        sf = gate(clip("OPEN", True, events=[(2, "Opening")]), clip("Side01", False, loop=True), events=["Opened", "Trigger01"])
        A.settle(sf, self.k)
        add, bad = A.missing([sf, sf], self.k)
        self.assertEqual(add, {A.ACTIONS: ["Side01"], A.STATES: [], A.EVENTS: ["Opened", "Opening", "Trigger01"]})
        self.assertEqual(bad, [])

    def test_a_script_event_the_game_does_not_wait_for_gets_a_name_of_ours(self):
        sf = gate(clip("OPEN", True), events=["Open"])
        A.settle(sf, self.k)
        self.assertEqual([p["event"] for _a, _b, p in sf["graph"]["links"]], ["S2SOpen"])
        self.assertEqual(A.missing([sf], self.k), ({A.ACTIONS: [], A.STATES: [], A.EVENTS: ["S2SOpen"]}, []))
        self.assertEqual(len(A.missing([gate(clip("Open", True), events=["Open"])], self.k)[1]), 1)     # not settled
        sends = gate(clip("OPEN", True, events=[(2, "Open")]), events=["Open"])                        # a clip needs it too
        A.settle(sends, self.k)
        self.assertEqual([p["event"] for _a, _b, p in sends["graph"]["links"]], ["Open", "S2SOpen"])

    def test_a_tag_plays_the_way_its_list_says(self):
        sf = gate(clip("Spin", True), clip("Wheel", True, loop=True), clip("Opened", False, loop=True))
        A.settle(sf, self.k)
        tags = ["Spin_Once", "Wheel_Loop", "Opened"]
        self.assertEqual([c["tag"] for c in sf["clips"]], tags)
        self.assertEqual([n["tag"] for n in sf["graph"]["nodes"]], tags)
        add, _bad = A.missing([sf], self.k)
        self.assertEqual((add[A.ACTIONS], add[A.STATES]), (["Spin_Once"], ["Wheel_Loop"]))

    def test_an_event_of_the_engine_is_reported(self):
        self.assertEqual(len(A.missing([gate(clip("Open", True), events=["Engine"])], self.k)[1]), 1)

    def test_fragment_reads_back_as_a_table(self):
        files = A.fragment("Mod", {A.ACTIONS: ["Turn01"], A.STATES: [], A.EVENTS: ["Turned01"]})
        self.assertEqual(sorted(files), [f"{A.FRAGMENTS}Mod/tables/{t}" for t in (A.ACTIONS, A.EVENTS)])
        back = A.known({**{k.replace(A.FRAGMENTS + "Mod/tables/", A.TABLES): v for k, v in files.items()},
                        A.TABLES + A.STATES: b"<root></root>"}.get)
        self.assertEqual((back.actions, back.events), ({"turn01"}, {"turned01": "Both"}))

    def test_no_table_is_an_error(self):
        with self.assertRaises(ValueError):
            A.known(lambda _k: None)


if __name__ == "__main__":
    unittest.main()
