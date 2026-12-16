import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from fo4sf import graph_tags as GT  # noqa: E402


def _row(*vals):
    return "<row>" + "".join(f"<prop> <type>2</type> <value>{v}</value> </prop>" for v in vals) + "</row>"


def _node(kind, props, table=None):
    sheets = "<property_sheet>" + "".join(_row(k, v) for k, v in props.items()) + "</property_sheet>"
    if table:
        heads, rows = table
        sheets += ("<property_sheet>" + "".join(f"<column> <header>{h}</header> <types>2</types> </column>"
                                                for h in heads)
                   + "".join(_row(*r) for r in rows) + "</property_sheet>")
    return f"<node><node_type>{kind}</node_type>{sheets}</node>"


def _graph(*nodes):
    return ("<graph>" + "".join(nodes) + "</graph>").encode("utf-8")


ROOT = _graph(
    _node("NT_ANIMATION_NODE", {"TagName": "Idle"}),
    _node("NT_GRAPH_REF", {"Graph Ref": "Flinches"}),
    _node("NT_RANDOM_ANIMATION_NODE", {"Name": "Random", "Enumerate Tag": "True"},
          (["", "Pick Weight", "Tag Name"], [["", "0", "Death_Backward"]])),
    _node("NT_RAGDOLL_GET_UP", {"Name": "Get Up"}, (["", "Anim Tag", "Orientation"], [["", "GetUp_Front", "90"]])),
    _node("NT_SWITCH_NODE", {"Name": "Switch", "Tag Alteration": "Prefix"},
          (["", "Def.", "Tag", "Event List"], [["Ready", "False", "Ready", "ReadyStart"]])))
FLINCHES = _graph(
    _node("NT_ANIMATION_IMPACT_SELECTOR", {"Name": "Flinch Selector"},
          (["", "Forward Tag Name", "Body Part"], [["", "Flinch_Head01", "HEAD_1"], ["", "Flinch_LeftArm", "LEFT_ARM_1"],
                                                    ["", "None", "TORSO"]])),
    _node("NT_ANIMATION_NODE", {"TagName": "Flinch_Torso01"}))


class RequestedTags(unittest.TestCase):
    def test_reads_every_kind_of_tag(self):
        tags, enum, refs = GT.requested(ROOT)
        self.assertEqual(tags, {"Idle", "GetUp_Front"})       # a switch's Tag column is a prefix, not a clip
        self.assertEqual(enum, {"Death_Backward"})
        self.assertEqual(refs, {"Flinches"})

    def test_impact_selector_tables(self):
        tags, _e, _r = GT.requested(FLINCHES)
        self.assertEqual(tags, {"Flinch_Head01", "Flinch_LeftArm", "Flinch_Torso01", "None"})

    def test_follows_graph_references(self):
        graphs = {"Root": ROOT, "Flinches": FLINCHES}
        tags, enum, seen = GT.reachable(["Root", "Missing"], graphs.get)
        self.assertEqual(seen, ["Root", "Flinches"])
        self.assertIn("Flinch_LeftArm", tags)


class StandIns(unittest.TestCase):
    HAVE = ["Idle", "CriticalHit", "CriticalHit_Arms", "CriticalHit_Torso", "StaggerLeft", "StaggerBackwardSmall",
            "MeleeAttack_Claw01", "MeleeAttackPower01", "FireSingle_Mouth1", "WalkLeft", "WalkLeft_Start",
            "RunForward", "Death_Backward01", "GetUp_Back"]

    def test_flinch_borrows_a_hit_of_its_body_part(self):
        picks, none = GT.stand_ins(["Flinch_LeftArm", "Flinch_Torso02", "Flinch_Head01"], [], self.HAVE)
        self.assertEqual(picks, {"Flinch_LeftArm": "CriticalHit_Arms", "Flinch_Torso02": "CriticalHit_Torso",
                                 "Flinch_Head01": "CriticalHit_Torso"})
        self.assertEqual(none, [])

    def test_recoil_comes_first(self):
        picks, _n = GT.stand_ins(["Flinch_Head01"], [], self.HAVE + ["Recoil01"])
        self.assertEqual(picks["Flinch_Head01"], "Recoil01")

    def test_kinds(self):
        picks, none = GT.stand_ins(
            ["DodgeLeft", "MeleeAttackPower_Bite01", "MeleeAttack_Tail01", "FireSingle_Tail", "RunLeft_Start",
             "RunBackward", "GetUp_Front", "TPose", "None", "Idle"], ["Death_Forward"], self.HAVE)
        self.assertEqual(picks, {"DodgeLeft": "StaggerLeft", "MeleeAttackPower_Bite01": "MeleeAttackPower01",
                                 "MeleeAttack_Tail01": "MeleeAttack_Claw01", "FireSingle_Tail": "FireSingle_Mouth1",
                                 "RunLeft_Start": "WalkLeft_Start", "RunBackward": "RunForward",
                                 "GetUp_Front": "GetUp_Back", "Death_Forward01": "Death_Backward01"})
        self.assertEqual(none, ["TPose"])

    def test_enumerated_tag_it_has(self):
        picks, none = GT.stand_ins([], ["Death_Backward"], self.HAVE)
        self.assertEqual((picks, none), ({}, []))

    def test_case_of_existing_tags(self):
        picks, _n = GT.stand_ins(["idle", "IDLE"], [], self.HAVE)
        self.assertEqual(picks, {})


if __name__ == "__main__":
    unittest.main()
