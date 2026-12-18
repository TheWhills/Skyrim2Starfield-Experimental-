import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from fo4sf import animeventinfo as AEI  # noqa: E402

SHIPPED = ("V2\r\nAnimTextData\\Tables\\Graphs\\Creature_Flying.agx\r\n\r\n2\r\n"
           "FireSingleStart_Mouth1\r\n0\r\n1\r\nFireSingle_Mouth1\r\n"
           "DodgeBackStart\r\n0\r\n1\r\nDodgeBack\r\n").encode()


def graph():
    """A Skyrim behaviour as skyrimbehavior.read gives it: a machine whose wildcard sends HoverStart to a hover state
    (a nested machine starting on its enter clip) and whose flight state sends FlyStop to a land state (a blend)."""
    nodes = {
        1: {"class": "hkbStateMachine", "name": "Top", "states": [2, 3, 4], "start_state": 0, "wildcard": 10},
        2: {"class": "hkbStateMachineStateInfo", "name": "ST_Flight", "state_id": 0, "generator": 20,
            "transitions": 11},
        3: {"class": "hkbStateMachineStateInfo", "name": "ST_Hover", "state_id": 1, "generator": 30},
        4: {"class": "hkbStateMachineStateInfo", "name": "ST_Land", "state_id": 2, "generator": 40},
        10: {"class": "hkbStateMachineTransitionInfoArray", "transitions": [{"event": 0, "to_state": 1}]},
        11: {"class": "hkbStateMachineTransitionInfoArray", "transitions": [{"event": 1, "to_state": 2}]},
        20: {"class": "hkbClipGenerator", "name": "CLIP_Flap"},
        30: {"class": "hkbStateMachine", "name": "Hover", "states": [31, 32], "start_state": 5},
        31: {"class": "hkbStateMachineStateInfo", "name": "ST_Idle", "state_id": 4, "generator": 34},
        32: {"class": "hkbStateMachineStateInfo", "name": "ST_Enter", "state_id": 5, "generator": 33},
        33: {"class": "hkbClipGenerator", "name": "CLIP_Hover_Enter"},
        34: {"class": "hkbClipGenerator", "name": "CLIP_Hover_Idle"},
        40: {"class": "hkbBlenderGenerator", "name": "Land", "blend_children": [41]},
        41: {"class": "hkbBlenderGeneratorChild", "generator": 42},
        42: {"class": "BSCyclicBlendTransitionGenerator", "name": "wrap", "children": [43]},
        43: {"class": "hkbClipGenerator", "name": "CLIP_Land_Approach"},
    }
    return {"nodes": nodes, "events": ["HoverStart", "FlyStop", "Unused"]}


class AnimEventInfoTest(unittest.TestCase):
    def test_round_trip(self):
        t = AEI.parse(SHIPPED)
        self.assertEqual(t.graph, "AnimTextData\\Tables\\Graphs\\Creature_Flying.agx")
        self.assertEqual(t.wrapped, "")
        self.assertEqual(t.records[0], AEI.Record("FireSingleStart_Mouth1", "0", ("FireSingle_Mouth1",)))
        self.assertEqual(AEI.to_bytes(t), SHIPPED)

    def test_event_clips_follow_the_target_state_to_its_first_clip(self):
        clips = AEI.event_clips(graph(), ["HoverStart", "FlyStop", "Unused"])
        self.assertEqual(clips, {"HoverStart": "CLIP_Hover_Enter", "FlyStop": "CLIP_Land_Approach"})

    def test_records_are_added_and_shipped_ones_kept(self):
        t, added = AEI.with_events(AEI.parse(SHIPPED), "ignored",
                                   {"HoverStart": "CLIP_Hover_Enter", "dodgebackstart": "Ours"})
        self.assertEqual(added, ["HoverStart"])
        self.assertEqual([r.event for r in t.records], ["FireSingleStart_Mouth1", "DodgeBackStart", "HoverStart"])
        self.assertEqual(t.records[1].clips, ("DodgeBack",))
        back = AEI.parse(AEI.to_bytes(t))
        self.assertEqual(back.records[2], AEI.Record("HoverStart", "0", ("CLIP_Hover_Enter",)))

    def test_new_table_when_nothing_ships(self):
        t, added = AEI.with_events(None, "AnimTextData\\Tables\\Graphs\\X.agx", {"FlyStop": "CLIP_Land_Approach"})
        self.assertEqual(added, ["FlyStop"])
        self.assertTrue(AEI.to_bytes(t).startswith(b"V2\r\nAnimTextData\\Tables\\Graphs\\X.agx\r\n\r\n1\r\nFlyStop"))

    def test_shipped_for_matches_the_graph_line(self):
        files = {AEI.DIR + "1.txt": SHIPPED.replace(b"Creature_Flying", b"Other"), AEI.DIR + "2.txt": SHIPPED}
        key, t = AEI.shipped_for("animtextdata/tables/graphs/creature_flying.agx", files, files.get)
        self.assertEqual(key, AEI.DIR + "2.txt")
        self.assertEqual(len(t.records), 2)


if __name__ == "__main__":
    unittest.main()
