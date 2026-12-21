"""Skyrim's four-legged animals: behaviour kept in several files, clips played mirrored, plain turning clips, what a
creature does while it stands (skyrimidles). Hand-made graphs and records, no game data."""
import os
import struct
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import creature_build as B  # noqa: E402
from fo4sf import agx_write, behavior_to_agx as T, skyrimbehavior as SB, skyrimidles as SI  # noqa: E402
from test_complete_graph import bound, clip, graph, machine, node, state, to, transitions  # noqa: E402


class LinkedFilesTests(unittest.TestCase):
    def read(self, files, load=None):
        class Reader:
            def __init__(self, data):
                self.data = data

            def u(self, _fmt, o, off):
                return self.data, o, off
        with mock.patch.object(SB, "read", lambda d: dict(files[d], checks=[])), mock.patch.object(SB, "_Reader", Reader):
            return SB.read_linked(b"wolf", load or (lambda n: n.split(".")[0].lower().encode()))

    def files(self):
        return {b"wolf": graph({1: machine("Root", [2]), 2: state(0, 3),
                                3: node(SB.REFERENCE, "Ref", behavior="Quad.hkx")},
                               ["roar", "stop"], ["iKind"], [10]),
                b"quad": graph({1: machine("Quad", [2, 3], sync_variable=1), 2: state(0, 4, 6), 3: state(1, 5),
                                4: clip("Idle"), 5: clip("Run", bindings=bound("playbackSpeed", 1)),
                                6: transitions(dict(to(1, 0), effect=7)), 7: node("hkbBlendingTransitionEffect")},
                               ["stop", "go"], ["iKind", "Speed"], [0, 2.5])}

    def test_one_tree_with_names_joined(self):
        b, r = self.read(self.files())
        step = SB.FILE_STEP
        self.assertEqual((b["files"], b["events"]), (["Quad.hkx"], ["roar", "stop", "go"]))
        self.assertEqual((b["variables"], b["initial_values"]), (["iKind", "Speed"], [10, 2.5]))     # the wolf's 10
        self.assertEqual((b["nodes"][3]["class"], b["nodes"][3]["generator"]), ("hkbModifierGenerator", step + 1))
        t = b["nodes"][step + 6]["transitions"][0]
        self.assertEqual((t["event"], t["to_state"], t["effect"]), (1, 1, step + 7))
        self.assertEqual(b["nodes"][step + 5]["bindings"][0]["variable"], 1)
        self.assertEqual(r.u("<f", step + 7, 8), (b"quad", 7, 8))
        self.assertEqual(r.u("<f", 7, 8), (b"wolf", 7, 8))

    def test_a_missing_file_is_an_error(self):
        with self.assertRaisesRegex(SB.BehaviorError, "Quad.hkx"):
            self.read(self.files(), lambda n: None)

    def test_wrapper_inside_a_wrapper(self):
        b = graph({1: machine("M", [2]), 2: state(0, 3), 3: node("hkbModifierGenerator", "A", [6, 4]),
                   4: node("hkbModifierGenerator", "B", [5]), 5: clip("Run"), 6: node("hkbModifierList")})
        g, _r = T.translate(b, complete=True)
        self.assertEqual(g["nodes"][0]["tag"], "Run")
        g, _r = T.translate(b)                                   # the dragon's translation is left as it was
        self.assertEqual(g["nodes"][0]["kind"], "empty")


class FourLeggedTests(unittest.TestCase):
    def test_plain_turn_ends_on_the_heading(self):
        b = graph({1: machine("M", [2, 3, 4]), 2: state(0, 10, 20), 3: state(1, 11), 4: state(2, 12), 10: clip("Idle"),
                   11: clip("TurnL"), 12: machine("Right", [5]), 5: state(0, 13), 13: clip("TurnR", mirror=True),
                   20: transitions(to(1, 0), to(2, 1))}, ["turnLeft", "turnRight"])
        g, rep = T.translate(b, complete=True, state_tags=True)
        idle, left, right = g["nodes"]
        self.assertEqual((idle["kind"], left["kind"], right["kind"]), ("anim", "blendtree", "sm"))
        self.assertEqual([n["kind"] for n in left["graph"]["nodes"]], ["set_orient", "anim"])
        self.assertTrue(left["enter_events"])                    # stays on the state, not on the clip inside
        self.assertNotIn("enter_events", left["graph"]["nodes"][1])
        self.assertEqual(right["graph"]["nodes"][0]["kind"], "blendtree")
        self.assertEqual((left["user_id"], rep["turns_ended_on_heading"], rep["mirrored_clips"]), (1, 2, ["TurnR"]))
        agx_write.write(g)

    def test_backing_up_by_direction(self):
        b = graph({1: machine("M", [2, 3]), 2: state(0, 10, 20), 3: state(1, 11, 21), 10: clip("Walk"), 11: clip("Back"),
                   20: transitions(to(1, 0)), 21: transitions(to(0, 1))}, ["moveBackward", "moveForward"])
        g, rep = T.translate(b, complete=True)
        got = [p["condition"] for _f, _t, p in g["links"]]
        self.assertIn("Direction !lessthan!= 0.625", got[0])
        self.assertTrue(got[1].startswith("(") and "|" in got[1])
        self.assertEqual(rep["events"], {})

    def test_speed_limits_become_conditions(self):
        text = ("event runStart send_on_false_to_true $Speed #350.0 >\nevent walkStart send_on_false_to_true $Speed "
                "#447.9 <\nevent odd send_on_false_to_true $Other #1 >\nevent two send_on_false_to_true $Speed #70 >\n"
                "event two send_on_false_to_true $Speed #140 >\n")
        asked = B.speed_conditions(text)
        self.assertEqual(asked, {"runstart": "Speed !greaterthan! 5", "walkstart": "Speed !lessthan! 5"})
        inner = {"nodes": [], "links": [(0, 1, {"event": "RunStart", "condition": "a = 1 | b = 1"})]}
        g = {"nodes": [{"kind": "sm", "graph": inner}], "links": [(0, 0, {"event": "roar", "condition": ""})]}
        self.assertEqual(T.events_to_conditions(g, asked), 1)
        self.assertEqual(inner["links"][0][2], {"event": "", "condition": "(a = 1 | b = 1) !ampersand! Speed "
                                                                          "!greaterthan! 5"})
        self.assertEqual(g["links"][0][2]["event"], "roar")

    def test_a_stance_is_drawn_like_a_weapon(self):
        b = {"events": ["combatStanceStart", "CombatStanceStop", "go"]}
        B.rename_behavior_events(b, B.DRAW_EVENTS)
        self.assertEqual(b["events"], ["Equip", "Unequip", "go"])

    def test_a_race_gets_only_the_attacks_its_graph_plays(self):
        inner = {"nodes": [], "links": [(0, 1, {"event": "MeleeBite", "condition": ""}), (1, 0, {"data": True, "input": 0})]}
        self.assertEqual(B.awaited_events([{"nodes": [{"kind": "sm", "graph": inner}], "links": [(0, 0, {"event": "Go"})]}]),
                         {"meleebite", "go"})
        race = (b"RACE", b"", [x for e in (b"MeleeBite", b"MeleeLunge") for x in ((b"ATKD", bytes(44)), (b"ATKE", e + b"\0"))], 1)
        weapon = (b"WEAP", b"", [(b"ETYP", struct.pack("<I", 7))], 9)
        p = mock.Mock(skyrim={"race": "WolfRace"})
        p.name = "wolf"

        def attacks(rep, race=race):
            with mock.patch.object(B, "skyrim_race", lambda *_a: race):
                got = B.melee_entries([p], "data", {"wolf": {"records": [weapon], "unarmed": 9}}, {"wolf": rep})
            return None if "wolf" not in got else [d for k, d in got["wolf"] if k == b"ATKE"]
        clips, whole = {"clips": {"MeleeBite": "Bite"}}, {"skyrim_graph": {"complete": True}}
        rep = dict(whole, melee_clips=clips)
        self.assertEqual(attacks(rep), [b"MeleeBite\0"])
        self.assertEqual(rep["melee_attacks"]["no_clip"], ["MeleeLunge"])
        self.assertEqual(attacks({"melee_clips": clips}), [b"MeleeBite\0", b"MeleeLunge\0"])       # the dragon's: as before
        self.assertEqual(attacks(dict(whole), (b"RACE", b"", [], 1)), [])                         # a chicken fights nobody
        self.assertIsNone(attacks({}))                                          # on Starfield's graph: the template's

    def test_species_number_is_never_starfields(self):
        self.assertIn("istate", B.ENGINE_ONLY)
        g = {"nodes": [{"kind": "anim", "tag": "A"}] * 2, "links": [(0, 1, {"condition": "iState = 50"})]}
        T.freeze_undeclared(g, {"istate"} - B.ENGINE_ONLY, {"iState": 100.0})
        self.assertEqual((g["links"], T.variables_read(g)), ([], set()))

    def standing(self, idle_state_takes_walk=True):
        """Root -> (stand: idles | walk), the deer's shape: grazing loops, looking around ends by itself."""
        return graph({1: machine("Root", [2, 3], wildcard=40), 2: state(0, 10, 20 if idle_state_takes_walk else None),
                      3: state(1, 11), 11: clip("Lie", mode=1), 40: transitions(to(1, 4)), 20: transitions(to(1, 0)),
                      10: machine("Idles", [5, 6, 7], wildcard=21), 5: state(0, 12), 6: state(1, 13), 7: state(2, 14),
                      12: clip("Stand", mode=1), 13: clip("Graze", mode=1), 14: clip("Look", mode=0),
                      21: transitions(to(1, 1), to(2, 2), to(0, 3))},
                     ["moveStart", "graze", "look", "IdleStop", "lie"])

    def test_standing_idles_are_timed(self):
        g, rep = T.translate(self.standing(), complete=True, idles={"graze": (4.0, 36.0), "LOOK": (5.0, 20.0),
                                                                    "lie": (1.0, 2.0)})
        stand, graze, look = g["nodes"][0]["graph"]["nodes"]
        self.assertEqual([n["kind"] for n in stand["graph"]["nodes"]], ["timer", "timer", "anim"])
        self.assertEqual(sorted(n["props"]["Event Name"] for n in stand["graph"]["nodes"][:2]), ["graze", "look"])
        self.assertEqual(graze["graph"]["nodes"][0]["props"],
                         {"Min time": "10", "Max time": "60", "Event Name": "IdleStop"})
        self.assertEqual((look["kind"], rep["idles_left_out"]), ("anim", ["lie"]))      # lying down is not left by walking
        self.assertIn("graze", rep["sent_events"])
        xml = agx_write.write(g)
        self.assertEqual(xml.count(b"NT_TIMER_EVENT"), 3)

    def test_no_idles_without_a_way_to_walk_off(self):
        _g, rep = T.translate(self.standing(False), complete=True, idles={"graze": (4.0, 36.0)})
        self.assertEqual((rep["idles"], rep["idles_left_out"]), ({}, ["graze"]))


class SkyrimIdleRecordTests(unittest.TestCase):
    @staticmethod
    def cond(func, op, value, param=0, flags=0):
        return b"CTDA", struct.pack("<B3xfHHI", op << 5 | flags, value, func, 0, param) + b"\0" * 16

    def idle(self, fid, event, parent, *conds, replay=0, file=b"Actors\\Deer\\DeerBehavior.hkx"):
        return (b"IDLE", b"", [(b"EDID", b"I%d\0" % fid), (b"DNAM", file + b"\0"), (b"ENAM", event + b"\0"),
                               (b"ANAM", struct.pack("<II", parent, 0)), *conds,
                               (b"DATA", struct.pack("<4BH", 0, 0, 0, 0, replay))], fid)

    def records(self):
        act = [(b"AACT", b"", [(b"EDID", n + b"\0")], i) for i, n in ((1, b"ActionIdle"), (2, b"ActionTalk"))]
        race = [(b"RACE", b"", [(b"EDID", b"WolfRace\0")], 3)]
        rnd = SI.RANDOM
        return act + race + [
            self.idle(10, b"", 1, self.cond(SI.IN_COMBAT, 0, 0.0)), self.idle(20, b"", 1, self.cond(SI.IN_COMBAT, 0, 1.0)),
            self.idle(30, b"", 1, self.cond(SI.IS_RACE, 0, 1.0, 3)),
            self.idle(11, b"feed", 10, self.cond(rnd, 4, 50.0)), self.idle(12, b"look", 10, self.cond(rnd, 2, 80.0), replay=20),
            self.idle(13, b"half", 10, self.cond(rnd, 4, 0.0, flags=4)),
            self.idle(21, b"fight", 20), self.idle(31, b"howl", 30), self.idle(41, b"bark", 2),
            self.idle(51, b"other", 10, file=b"Actors\\Cow\\H-CowBehavior.hkx")]

    def test_chances_and_pauses(self):
        got = SI.read(self.records(), "meshes\\actors\\deer\\behaviors\\deerbehavior.hkx", "FoxRace")
        self.assertEqual(sorted(got), ["feed", "half", "look"])
        self.assertEqual(got["feed"], (SI.SOONEST_S, SI.SOONEST_S + 2 * SI.DRAW_S / 0.5))
        self.assertEqual(got["half"], got["feed"])                                      # a chance kept in a global
        self.assertEqual(got["look"][0], 20.0)
        self.assertGreater(got["look"][1], 90.0)

    def test_the_warning(self):
        act = [(b"AACT", b"", [(b"EDID", b"ActionIdleWarn\0")], 5)]
        recs = self.records() + act + [self.idle(61, b"roar", 5), self.idle(62, b"flail", 5, self.cond(SI.RANDOM, 4, 20.0))]
        self.assertEqual(SI.warning(recs, "DeerBehavior.hkx"), "roar")
        self.assertEqual(SI.warning(self.records(), "DeerBehavior.hkx"), "")
        self.assertNotIn("roar", SI.read(recs, "DeerBehavior.hkx"))

    def test_a_dlc_idle_finds_its_action(self):
        from fo4sf import skyrimload
        got = skyrimload.rewrite(b"IDLE", [(b"ANAM", struct.pack("<II", 0x01000010, 0))], lambda f: f + 0x01000000 if f else 0)
        self.assertEqual(got, [(b"ANAM", struct.pack("<II", 0x02000010, 0))])
        conds = [self.cond(SI.IS_RACE, 0, 1.0, 0x01000020), self.cond(SI.RANDOM, 4, 50.0, 0x01000020)]
        got = skyrimload.rewrite(b"IDLE", conds, lambda f: f + 0x01000000)
        self.assertEqual([c[3] for c in SI._conditions(got)], [0x02000020, 0x01000020])       # only the race is a form

    def test_only_wolves_howl(self):
        self.assertIn("howl", SI.read(self.records(), "DeerBehavior.hkx", "WolfRace"))


if __name__ == "__main__":
    unittest.main()
