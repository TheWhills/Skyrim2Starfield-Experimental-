"""fo4sf.skyrimobject / questobjects / sfnif.build_object_nif: Skyrim's moving objects for Starfield, on made-up data
(2026-12-21, docs/quests/README.md "Objects that move")."""
import math
import os
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fo4sf import agx_write, nif, questobjects as QO, sfnif, skyrimconvert, skyrimobject as O  # noqa: E402

GATE = 70.0 * 2                                           # the gate rises 2 m (140 game units) in 1 s


def clip(rise):
    """A one-bone clip: the bone goes up `rise` game units over 31 frames (30 fps)."""
    return {"fps": 30.0, "duration": 1.0, "frames": 31, "bones": ["Gate"],
            "tracks": [[((0.0, 0.0, rise * f / 30), (0.0, 0.0, 0.0, 1.0), (1, 1, 1)) for f in range(31)]]}


def portcullis():
    """Skyrim's portcullis graph as skyrimobject.load gives it (states and events of NorPortcullisGate01)."""
    up = {k: dict(clip(GATE)) for k in ("open",)}
    down = clip(GATE)
    down["tracks"] = [list(reversed(down["tracks"][0]))]
    state = lambda name, c, hold=None, sends=(), go=(): {                                   # noqa: E731
        "name": name, "clip": c, "hold": hold, "loop": False, "speed": 1.0, "sends": list(sends), "enter": [],
        "go": list(go)}
    return {"bones": [{"name": "Gate", "parent": -1, "t": (0.0, 0.0, 10.0), "q": (0.0, 0.0, 0.0, 1.0)}],
            "clips": {"open": up["open"], "close": down},
            "states": [state("Closed", "open", 0.0, go=[("Open", 2)]),
                       state("Close", "close", sends=[(0.0, "SoundPlay.GateClose"), (1.0, "Closing")], go=[("Closing", 0)]),
                       state("Open", "open", sends=[(0.0, "SoundPlay.GateOpen"), (1.0, "Opening")], go=[("Opening", 3)]),
                       state("Opened", "close", 0.0, go=[("Close", 1)])],
            "start": 0, "any": [("Opened", 3)], "events_in": ["Close", "Open", "Opened"], "problems": []}


class StarfieldSideTests(unittest.TestCase):
    def setUp(self):
        self.sf = O.starfield(portcullis(), "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\S2S_Gate.agx")

    def test_rig_has_a_still_root_and_rests_as_the_start_state(self):
        self.assertEqual(self.sf["bones"], [O.ROOT, "Gate"])
        self.assertEqual(self.sf["parents"], [-1, 0])
        self.assertAlmostEqual(self.sf["rest_t"][1][2], 0.0)          # Closed: the open clip's first frame, held

    def test_clips_metres_events_and_held_poses(self):
        c = {x["tag"]: x for x in self.sf["clips"]}
        self.assertEqual(len(c["Closed"]["t"]), 2)                     # a held pose: two equal frames, looping
        self.assertTrue(c["Closed"]["loop"])
        self.assertEqual(len(c["Open"]["t"]), 31)
        self.assertAlmostEqual(c["Open"]["t"][-1][1][2], 2.0, places=5)
        self.assertEqual(c["Open"]["events"], [(30, "Opening")])       # the end event on the last frame
        self.assertEqual(c["Open"]["sounds"], [(0, "GateOpen")])
        self.assertAlmostEqual(c["Opened"]["t"][0][1][2], 2.0, places=5)

    def test_a_script_opens_and_closes_it(self):
        self.assertEqual(O.play(self.sf, ["Open"]), ["Closed", "Open", "Opened"])
        self.assertEqual(O.play(self.sf, ["Opened", "Close"]), ["Closed", "Opened", "Close", "Closed"])
        self.assertEqual(O.play(self.sf, ["Close"]), ["Closed"])       # nothing to close: it stays

    def test_graph_links(self):
        g = self.sf["graph"]
        self.assertEqual(g["default"], 0)
        self.assertIn((0, 2, {"event": "Open", "blend": 0.0}), g["links"])
        self.assertIn((1, 3, {"event": "Opened", "blend": 0.0}), g["links"])   # from anywhere but itself
        self.assertNotIn((3, 3, {"event": "Opened", "blend": 0.0}), g["links"])

    def test_every_way_into_a_state_has_its_own_input(self):
        """The game takes only the first link of an input (Bleak Falls' gates rose and never reached Opened)."""
        root = ET.fromstring(agx_write.write(self.sf["graph"]))
        opened = root.findall("node")[3].findall("input")
        self.assertEqual([len(i.findall("link")) for i in opened], [1] * 4)      # Opening, and Opened from three states
        self.assertEqual([i.findtext("idx") for i in opened], ["0", "1", "2", "3"])

    def test_a_state_without_a_clip_is_refused(self):
        m = portcullis()
        m["states"][1]["clip"] = None
        with self.assertRaises(O.ObjectError):
            O.starfield(m, "x.agx")

    def test_tags_are_unique_file_names(self):
        self.assertEqual(O.tag_of("Turn 01", ["Turn_01"]), "Turn_01_2")

    def test_furniture_lever_plays_the_players_event(self):
        m = portcullis()
        m["states"][0]["go"] = [("LeverPushStart", 1), ("Lever_PlayerPush", 2)]
        self.assertEqual(QO.play_event(m), "Lever_PlayerPush")


class ObjectNifTests(unittest.TestCase):
    def shape(self, name):
        return sfnif.StaticShape(name, b"0123456789abcdef0123\\0123456789abcdef0123", 3, 3,
                                 "materials\\x.mat", (0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0, 1.0, 1.0, 1.0))

    def test_bones_carry_their_parts_and_bodies(self):
        half = math.sqrt(0.5)
        f = sfnif.build_object_nif(b"Lever", [(b"S2SAnimRoot", -1, (0, 0, 0), (0, 0, 0, 1)),
                                              (b"Lever01", 0, (0.0, 0.0, 1.0), (half, 0.0, 0.0, half))],
                                   {1: [self.shape(b"Handle")]}, [self.shape(b"Base")], {1: b"BODY"}, [b"STILL"])
        n = nif.parse(nif.serialize(f))
        names = {i: n.strings[struct.unpack_from("<i", n.blocks[i])[0]] for i in range(len(n.blocks))
                 if n.type_of(i) == "NiNode"}
        self.assertEqual(sorted(names.values()), [b"Collision0", b"Lever", b"Lever01", b"S2SAnimRoot"])
        lever = next(i for i, v in names.items() if v == b"Lever01")
        kids = nif.node_children(n, lever)
        self.assertEqual([n.type_of(k) for k in kids], ["BSGeometry"])
        self.assertEqual(sum(n.type_of(i) == "NiStringExtraData" for i in range(len(n.blocks))), 2)   # bones only
        self.assertEqual(sum(n.type_of(i) == "bhkPhysicsSystem" for i in range(len(n.blocks))), 2)
        t, r, _s = nif._av_transform(n.blocks[lever])
        self.assertAlmostEqual(t[2], 1.0)
        self.assertAlmostEqual(r[5], -1.0, places=5)               # 90 degrees about x: row 2 column 3

    def test_bone_parts_found_under_their_node(self):
        f = sfnif.build_object_nif(b"Gate", [(b"S2SAnimRoot", -1, (0, 0, 0), (0, 0, 0, 1)),
                                             (b"Gate01", 0, (0, 0, 0), (0, 0, 0, 1))],
                                   {1: [self.shape(b"Bars")]}, [self.shape(b"Frame")])
        n = nif.parse(nif.serialize(f))
        owners = skyrimconvert.bone_owners(n, ["S2SAnimRoot", "Gate01"])
        geo = {n.strings[struct.unpack_from("<i", n.blocks[i])[0]]: owners.get(i) for i in range(len(n.blocks))
               if n.type_of(i) == "BSGeometry"}
        self.assertEqual(geo, {b"Bars": 1, b"Frame": None})

    def test_the_models_name_is_not_a_bone(self):
        with self.assertRaises(ValueError):
            sfnif.build_object_nif(b"Gate", [(b"Gate", -1, (0, 0, 0), (0, 0, 0, 1))], {}, [])


class LeftOutTests(unittest.TestCase):
    def test_a_gate_stays_out_with_what_it_hangs_on(self):
        # keyhole (1, left out) needs the claw (9, not converted); the rings (2, 3) and the base (4) hang on the keyhole
        needs = {1: {9, 4}, 2: {1}, 3: {1}, 4: set(), 5: {6}}      # 5: a portcullis that needs a placed lever 6
        there = lambda n, kept: n in kept or n == 6                # noqa: E731
        out = QO.unopenable(needs, placed=set(), there=there)
        self.assertEqual(sorted(out), [1, 2, 3, 4])
        self.assertEqual(out[1], "9")
        self.assertEqual(out[4], "needed by one that stays out")

    def test_a_placed_one_always_stays(self):
        out = QO.unopenable({1: {9}}, placed={1}, there=lambda n, kept: False)
        self.assertEqual(out, {})


if __name__ == "__main__":
    unittest.main()
