"""fo4sf.animtables and scripts/npc/creature_tables.py on synthetic tables shaped like Starfield's. The set numbers
checked are the Creation Kit's own for two of the vanilla / our creature sets."""
import os
import re
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
from fo4sf import animtables as T, creature_profile as CP  # noqa: E402
import creature_tables as tool  # noqa: E402

GRAPH = "AnimTextData\\Tables\\Graphs\\Creature_NonStrafing.agx"
OLD, NEW = "Actors\\QuadrupedA", "Actors\\S2S\\Wolf"
VAN = "Actors\\QuadrupedA\\Animations\\"
OURS = "actors\\s2s\\wolf\\animations\\"


def file_data(sid, paths):
    return ("\n".join(["3", "1", str(sid), str(len(paths))] + paths) + "\n").encode()


def shipped():
    """The template's three tables, keyed as in the archive."""
    sid = T.set_id(GRAPH, [VAN])
    offsets = T.Offsets(GRAPH, [("Bite", VAN + "Bite"), ("Dodge", VAN + "Dodge"), ("Shared", "Actors\\Any\\Shared")],
                        [T.ClipData(VAN + "Bite", 2.0, 0x4000A0, ((2.0, 0.0, 5.0, 0.0),), (),
                                    ((1.0, "weaponSwing"), (1.0, "HitFrame"))),
                         T.ClipData(VAN + "Dodge", 1.0, 2 << 32 | 0x20),
                         T.ClipData("Actors\\Any\\Shared", 3.0, 0x10)])
    return sid, {T.table_key(T.FILE_DATA, sid): file_data(sid, [VAN + "Bite.af", VAN + "Dodge.af", VAN + "Gone.af"]),
                 T.table_key(T.OFFSETS, sid): T.offsets_bytes(offsets),
                 T.table_key(T.IDLES, sid): T.idles_bytes([VAN + "Howl", VAN + "Gone"])}


def own(**clips):
    return {OURS + k.lower(): v for k, v in clips.items()}


class AnimTableTests(unittest.TestCase):
    def test_set_numbers(self):
        self.assertEqual(T.set_id(GRAPH, ["Actors\\QuadrupedA\\Animations"]), 4409411589184849435)
        self.assertEqual(T.set_id(GRAPH, ["actors/s2s/wolf/animations/"]), 6421996091148502555)
        two = T.set_id(GRAPH, ["a\\b", "c\\d"])                         # several folders: joined with "|", in order
        self.assertEqual(two >> 32, T.path_hash("a\\b|c\\d"))
        self.assertNotEqual(two, T.set_id(GRAPH, ["c\\d", "a\\b"]))
        with self.assertRaisesRegex(ValueError, "needs an animation folder"):
            T.set_id(GRAPH, [])

    def test_offsets_round_trip(self):
        t = T.Offsets("G.agx", [("Tag", "a\\b")], [T.ClipData(
            "a\\b", 1.5, 2 << 32 | 0x400020, ((0.5, 1.0, 2.0, 3.0),), ((1.5, 0.0, 0.0, 1.0, 0.0),), ((0.5, "FootLeft"),))])
        data = T.offsets_bytes(t)
        self.assertEqual(T.parse_offsets(data), t)
        self.assertEqual(data[:10], b"V5\n\x06G.agx\0")                   # the length byte counts the NUL
        self.assertIn(struct.pack("<fII", 1.5, 0x400020, 2), data)     # flags: low half first
        for bad, why in ((data[:-3], "ends early|no string"), (data + b"\0", "1 bytes left over"), (b"V4\n", "not a V5")):
            with self.assertRaisesRegex(ValueError, why):
                T.parse_offsets(bad)
        with self.assertRaisesRegex(ValueError, "too long"):
            T.offsets_bytes(t._replace(graph="x" * 300))
        self.assertEqual(T.parse_idles(T.idles_bytes(["a", "b"])), ["a", "b"])
        with self.assertRaisesRegex(ValueError, "not a DynamicIdleData"):
            T.parse_idles(b"3\n1\n")

    def test_root_keys(self):
        f = np.arange(31) / 30.0
        straight = np.stack([f * 0, f, f * 0], axis=1)
        mk, tk = T.root_keys(straight, None)
        self.assertEqual((len(mk), tk), (1, ()))                       # one line: the last frame only
        self.assertEqual(mk[0], (1.0, 0.0, 1.0, 0.0))
        bent = np.stack([f * 0, np.minimum(f, 0.5), f * 0], axis=1)    # runs, then stands
        frames = [round(k[0] * 30) for k in T.root_keys(bent, None)[0]]
        self.assertEqual(frames[-1], 30)
        self.assertLessEqual(abs(frames[0] - 15), 2)                   # as far as the line holds within the tolerance
        self.assertEqual(T.root_keys(straight * 0, np.tile([0, 0, 0, 1.0], (31, 1))), ((), ()))      # stays at rest
        half = np.radians(90 * f) / 2
        turn = np.stack([f * 0, f * 0, np.sin(half), np.cos(half)], axis=1)
        _mk, tk = T.root_keys(None, turn)
        self.assertEqual(len(tk), 1)                                   # an even turn is one slerp
        np.testing.assert_allclose(tk[0], (1.0, 0, 0, np.sqrt(0.5), np.sqrt(0.5)), atol=1e-9)

    def test_clip_events(self):
        ev = [(30, "HitFrame", "4"), (30, "WeaponSwing", "4"), (3, "AnimObjLoad", "Welder"), (2, "AnimObjUnequipAll", "")]
        self.assertEqual(T.clip_events(ev, [(1.0, "weaponSwing"), (1.2, "HitFrame")]),
                         ((2 / 30, "AnimObjUnequipAll.(null)"), (3 / 30, "AnimObjLoad.Welder"), (1.0, "weaponSwing"),
                          (1.0, "HitFrame")))
        self.assertEqual(T.clip_events([(15, "HitFrame", "1")]), ((0.5, "HitFrame"),))

    def test_retarget_set(self):
        _sid, files = shipped()
        root = (np.stack([np.zeros(31), np.linspace(0, 1, 31), np.zeros(31)], axis=1), None)
        clips = own(Bite=T.OwnClip("Bite", 31, [(12, "HitFrame", "4"), (6, "WeaponSwing", "4")], lambda: root),
                    Howl=T.OwnClip("Howl", 61), S2S_Dive=T.OwnClip("S2S_Dive", 10), Death=T.OwnClip("Death", 10),
                    Unused=T.OwnClip("Unused", 10))
        out, rep = T.retarget_set(GRAPH, [NEW + "\\Animations"], OLD, NEW, clips, files.get, also=["S2S_Dive"],
                                  same_graph={"death", "notours"})
        sid = 6421996091148502555
        self.assertEqual(set(out), {T.table_key(f, sid) for f in (T.FILE_DATA, T.OFFSETS, T.IDLES)})
        self.assertEqual(out[T.table_key(T.FILE_DATA, sid)],            # Dodge / Gone: no file of ours; Unused: not asked
                         file_data(sid, [OURS + "Bite.af", OURS + "S2S_Dive.af", OURS + "Death.af"]))
        self.assertEqual(T.parse_idles(out[T.table_key(T.IDLES, sid)]), [OURS + "Howl"])
        t = T.parse_offsets(out[T.table_key(T.OFFSETS, sid)])
        self.assertEqual(t.tags, [("Bite", OURS + "Bite"), ("Shared", "Actors\\Any\\Shared")])
        bite, shared = t.clips
        self.assertEqual((bite.seconds, bite.flags, len(bite.moves)), (1.0, 0x4000A0, 1))
        self.assertEqual([(round(x * 30), n) for x, n in bite.events], [(6, "weaponSwing"), (12, "HitFrame")])
        self.assertEqual(shared.seconds, 3.0)                          # a clip outside the template's folder stays
        self.assertEqual((rep["clips_added"], rep["clips_left_out"], rep["offset_clips_left_out"]),
                         (["S2S_Dive", "Death"], ["Dodge.af", "Gone.af"], ["Dodge"]))
        self.assertEqual(rep["offset_clips_added"], [])                 # S2S_Dive has no events: no timing line

    def test_retarget_set_times_new_event_clips(self):
        # a clip of ours with events the template never listed (the dragon's FireSingle_Mouth1): tag + timing line,
        # as vanilla SwimmerA lists its own (flags 0x400000, WeaponFire by time)
        _sid, files = shipped()
        clips = own(Bite=T.OwnClip("Bite", 31), FireSingle_Mouth1=T.OwnClip(
            "FireSingle_Mouth1", 122, [(41, "WeaponFire", "5"), (50, "WeaponFire", "5")]))
        out, rep = T.retarget_set(GRAPH, [NEW + "\\Animations"], OLD, NEW, clips, files.get, also=["FireSingle_Mouth1"], timed=["FireSingle_Mouth1"])
        t = T.parse_offsets(out[T.table_key(T.OFFSETS, 6421996091148502555)])
        self.assertIn(("FireSingle_Mouth1", OURS + "FireSingle_Mouth1"), t.tags)
        fire = next(c for c in t.clips if c.path.endswith("FireSingle_Mouth1"))
        self.assertEqual((round(fire.seconds, 4), fire.flags, fire.moves), (round(121 / 30, 4), 0x400000, ()))
        self.assertEqual([(round(x * 30), n) for x, n in fire.events], [(41, "WeaponFire"), (50, "WeaponFire")])
        self.assertEqual(rep["offset_clips_added"], ["FireSingle_Mouth1"])

    def test_retarget_set_times_clips_by_event(self):
        # a clip of ours carrying a flight-state event (Skyrim's state announcements, creature_auto.state_entry_events)
        # gets its line without being named; one with only other events does not
        _sid, files = shipped()
        clips = own(Bite=T.OwnClip("Bite", 31, [(3, "FootLeft", "")]),
                    HoverTurn=T.OwnClip("HoverTurn", 40, [(0, "FlightHovering", "")]))
        out, rep = T.retarget_set(GRAPH, [NEW + "\\Animations"], OLD, NEW, clips, files.get, also=["HoverTurn", "Bite"],
                                  timed_events=["FlightHovering"])
        t = T.parse_offsets(out[T.table_key(T.OFFSETS, 6421996091148502555)])
        hover = next(c for c in t.clips if c.path.endswith("HoverTurn"))
        self.assertEqual([(round(x * 30), n) for x, n in hover.events], [(0, "FlightHovering")])
        self.assertEqual(rep["offset_clips_added"], ["HoverTurn"])

    def test_retarget_set_lists_attack_clips_by_hit(self):
        # a Skyrim attack clip of ours (CLIP_Ground_Combat_Attack_Bite): listed for its HitFrame with vanilla's
        # attack-clip flags, where Starfield's attack picker reads its hit time (FlyerA MeleeAttack_Head01: 0x400030)
        _sid, files = shipped()
        clips = own(Bite=T.OwnClip("Bite", 31), SkyBite=T.OwnClip("SkyBite", 91, [(43, "PreHitFrame", ""),
                                                                                  (47, "HitFrame", "")]))
        out, rep = T.retarget_set(GRAPH, [NEW + "\\Animations"], OLD, NEW, clips, files.get, also=["SkyBite"],
                                  timed_events=T.HIT_EVENTS)
        bite = next(c for c in T.parse_offsets(out[T.table_key(T.OFFSETS, 6421996091148502555)]).clips
                    if c.path.endswith("SkyBite"))
        self.assertEqual(bite.flags, T.ATTACK_CLIP_FLAGS)
        self.assertEqual([(round(x * 30), n) for x, n in bite.events], [(43, "PreHitFrame"), (47, "HitFrame")])
        self.assertEqual(rep["offset_clips_added"], ["SkyBite"])

    def test_retarget_set_added_clip_keeps_travel(self):
        # an added line carries its clip's own travel: Starfield's landing path ends the clip's travel short of the
        # landing point (the dragon's landing approach, 29 m forward and 29 m down)
        _sid, files = shipped()
        n = 31
        travel = np.stack([np.zeros(n), np.linspace(0, 29.3, n), np.linspace(0, -29.3, n)], axis=1)
        rest = np.tile([0.0, 0.0, 0.0, 1.0], (n, 1))
        clips = own(Bite=T.OwnClip("Bite", 31), Land=T.OwnClip("Land", n, [(0, "FlightLanding", "")],
                                                                   lambda: (travel, rest)))
        out, rep = T.retarget_set(GRAPH, [NEW + "\\Animations"], OLD, NEW, clips, files.get, also=["Land"],
                                  timed_events=["FlightLanding"])
        land = next(c for c in T.parse_offsets(out[T.table_key(T.OFFSETS, 6421996091148502555)]).clips
                    if c.path.endswith("Land"))
        self.assertEqual([round(x, 3) for x in land.moves[-1]], [1.0, 0.0, 29.3, -29.3])
        self.assertEqual(land.turns, ())

    def test_retarget_set_skips_and_refuses(self):
        _sid, files = shipped()
        out, rep = T.retarget_set(GRAPH, [NEW + "\\Animations"], OLD, NEW, {}, files.get)
        self.assertEqual((out, rep["skipped"]), ({}, "none of our clips"))
        with self.assertRaisesRegex(ValueError, "ships no tables for S2S_Own.agx"):
            T.retarget_set("AnimTextData\\Tables\\Graphs\\S2S_Own.agx", [NEW + "\\Animations"], OLD, NEW, {}, files.get)

    def test_graph_stems(self):
        a, b, other = T.set_id(GRAPH, ["a"]), T.set_id(GRAPH, ["b"]), T.set_id("other.agx", ["a"])
        files = {T.table_key(T.FILE_DATA, a): file_data(a, ["a\\Idle.af", "x.agx"]),
                 T.table_key(T.FILE_DATA, b): file_data(b, ["b\\Death.af"]),
                 T.table_key(T.FILE_DATA, other): file_data(other, ["a\\No.af"])}
        self.assertEqual(T.graph_stems(GRAPH, [a, b, other], files.get), {"idle", "death"})


def af(frames):
    """The header bytes af_writer.af_frames reads."""
    data = bytearray(64)
    struct.pack_into("<H", data, 40, 5)
    struct.pack_into("<H", data, 44, frames)
    return bytes(data)


AFX = ("<animation><tag>{0}</tag><filename>{0}.af</filename><events><event><frame>6</frame><name>HitFrame</name>"
       "<payload>4</payload></event></events></animation>")


class CreatureTablesTests(unittest.TestCase):
    def test_tag_fragment_declares_only_new_names(self):
        # a graph plays a TagName only if the game's registry has it: names its own tables lack go in SAM's fragment
        def node(tag):
            return ("<row>\r\n\t\t\t<prop> <type>2</type> <value>TagName</value> </prop>\r\n"
                    f"\t\t\t<prop> <type>2</type> <value>{tag}</value> </prop>\r\n\t\t</row>")
        graphs = [("<root>" + node("Idle") + node("CLIP_Flap") + node("None") + "</root>").encode(),
                  ("<root><graph>" + node("clip_flap") + node("CLIP_Glide") + "</graph></root>").encode()]
        shipped = tool.shipped_tags(lambda key: b"<root><table><entry><name>IDLE</name></entry></table></root>"
                                    if key.endswith("anim_actions.xtbl") else None)
        self.assertEqual(shipped, {"idle"})
        self.assertEqual(tool.tags_to_declare(graphs, shipped), ["CLIP_Flap", "CLIP_Glide"])
        out = tool.tag_fragment(["CLIP_Glide", "CLIP_Flap", "CLIP_Flap"]).decode()
        self.assertEqual(out, "<root>\r\n<table>\r\n\t<entry><name>CLIP_Flap</name></entry>\r\n"
                              "\t<entry><name>CLIP_Glide</name></entry>\r\n</table>\r\n</root>\r\n")
        self.assertTrue(tool.TAG_FRAGMENT.endswith("fragments/S2SCreatures/tables/anim_actions.xtbl"))

    def test_looping_names_go_in_the_states_table(self):
        # Starfield: anim_actions = plays once, anim_states = loops; only the complete translations' clips are sorted, an
        # earlier build's names stay in the table they were in
        def names(root, fragment):
            path = os.path.join(root, *fragment.split("/"))
            return re.findall(r"<name>([^<]+)<", open(path).read()) if os.path.isfile(path) else None
        with tempfile.TemporaryDirectory() as mod, tempfile.TemporaryDirectory() as old:
            for folder, clips in (("troll", {"T_Run": 1, "T_Bite": 0}), ("dragon", {"D_Glide": 1})):
                d = os.path.join(mod, "meshes", "actors", folder, "animations")
                os.makedirs(d)
                for tag, loops in clips.items():
                    with open(os.path.join(d, tag + ".afx"), "w") as fh:
                        fh.write(f"<root><is_state>{loops}</is_state><tag>{tag}</tag><filename>{tag}.af</filename></root>")
            self.assertEqual(tool.looping_tags(mod, "actors\\troll"), {"t_run"})
            gdir = os.path.join(mod, "meshes", "animtextdata", "tables", "graphs")
            os.makedirs(gdir)
            with open(os.path.join(gdir, "g.agx"), "w") as fh:
                fh.write("".join("<value>TagName</value> </prop>\n<prop> <type>2</type> <value>%s</value>" % x
                                 for x in ("T_Run", "T_Bite", "D_Glide")))
            for fragment, had in ((tool.TAG_FRAGMENT, ["T_Run", "Old_Bite"]), (tool.STATE_FRAGMENT, ["Old_Idle"])):
                path = os.path.join(old, *fragment.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as fh:
                    fh.write(tool.tag_fragment(had))
            profiles = [types.SimpleNamespace(name=n, plugin_folder="actors\\" + n, edid_prefix=n) for n in ("troll", "dragon")]
            reps = {"troll": {"skyrim_graph": {"complete": True}}, "dragon": {"skyrim_graph": {}}}
            with mock.patch.multiple(tool, race_sets=lambda _p: {}, shipped_sets=lambda _i: {}, write_event_info=mock.DEFAULT,
                                     creature_tables=lambda *_a: ({}, {}, [])):
                tool.write(mod, profiles, lambda _k: None, {}, {}, reps, keep_events_from=old)
            self.assertEqual(names(mod, tool.TAG_FRAGMENT), ["D_Glide", "Old_Bite", "T_Bite"])
            self.assertEqual(names(mod, tool.STATE_FRAGMENT), ["Old_Idle", "T_Run"])

    def test_event_fragment(self):
        # the flight events our clips carry, registered as Both (the game drops unregistered clip event names)
        clips = [T.OwnClip("Idle", 30, [(0, "FlightHovering", ""), (0, "SyncLeftFoot", "")]),
                 T.OwnClip("Soar", 30, [(0, "flightcruising", "")]), T.OwnClip("Bite", 30, [(5, "HitFrame", "")])]
        names = tool.events_to_register(clips)
        self.assertEqual(names, ["FlightCruising", "FlightHovering"])
        self.assertEqual(tool.event_fragment(names + ["FlightCruising"]).decode(),
                         "<root>\n<table>\n"
                         "\t<entry><name0>FlightCruising</name0><name1>Both</name1><name2></name2></entry>\n"
                         "\t<entry><name0>FlightHovering</name0><name1>Both</name1><name2></name2></entry>\n"
                         "</table>\n</root>\n")
        self.assertEqual(tool.EVENT_FRAGMENT, "meshes/animtextdata/fragments/S2SCreatures/tables/anim_events.xtbl")

    def test_shipped_events(self):
        # the game's own event names (lower case), so the fragment only adds the ones it lacks
        table = b"<root>\n<table>\n\t<entry><name0>WeaponDraw</name0><name1>Both</name1></entry>\n</table>\n</root>\n"
        self.assertEqual(tool.shipped_events(lambda k: table if k == tool.SHIPPED_EVENT_TABLE else None), {"weapondraw"})
        self.assertEqual(tool.shipped_events(lambda k: None), set())
        self.assertEqual(tool.SHIPPED_EVENT_TABLE, "meshes/animtextdata/tables/anim_events.xtbl")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mod = self.tmp.name
        d = os.path.join(self.mod, "meshes", "actors", "s2s", "wolf", "animations")
        os.makedirs(d)
        for stem in ("Bite", "Dodge", "NoDescriptor"):
            with open(os.path.join(d, stem + ".af"), "wb") as fh:
                fh.write(af(31))
            if stem != "NoDescriptor":
                with open(os.path.join(d, stem + ".afx"), "w") as fh:
                    fh.write(AFX.format(stem))
        self.wolf = CP.load(os.path.join(ROOT, "scripts", "npc", "creatures", "wolf.json"))

    def run_write(self, graph=GRAPH, extra_rep=None, extra_files=None):
        _sid, files = shipped()
        files.update(extra_files or {})
        root = (np.stack([np.zeros(31), np.linspace(0, 1, 31), np.zeros(31)], axis=1), None)
        reps = {"wolf": dict({"written": [], "notes": []}, **(extra_rep or {}))}
        with mock.patch.object(tool, "race_sets", lambda _p: {"S2S_WolfRace": [(graph, [NEW + "\\Animations"])]}):
            need = tool.write(self.mod, [self.wolf], files.__getitem__, files, {"wolf": {"bite": root, "dodge": None}},
                              reps)
        return need, reps["wolf"]

    def test_write(self):
        need, rep = self.run_write()
        self.assertEqual(need, [])
        self.assertEqual(len(rep["tables"]), 1)
        key = T.table_key(T.OFFSETS, 6421996091148502555)
        self.assertIn(key, rep["written"])
        with open(os.path.join(self.mod, *key.split("/")), "rb") as fh:
            t = T.parse_offsets(fh.read())
        clips = {c.path: c for c in t.clips}
        self.assertEqual(len(clips[OURS + "Bite"].moves), 1)            # the build's Root track
        self.assertEqual(clips[OURS + "Dodge"].moves, ())
        self.assertEqual([n for _t, n in clips[OURS + "Dodge"].events], ["HitFrame"])

    def test_skyrim_graph_events_registered(self):
        # a translated graph's state events and transition events, less the ones the game registers already
        vanilla = b"<root>\n<table>\n\t<entry><name0>staggerStart</name0><name1>Both</name1></entry>\n</table>\n</root>\n"
        self.run_write(extra_rep={"skyrim_graph": {"sent_events": {"FlightLanded": 7, "S2SSt0": 1},
                                                   "events": ["injureStart", "StaggerStart", "Flap", ""]}},
                       extra_files={tool.SHIPPED_EVENT_TABLE: vanilla})
        with open(os.path.join(self.mod, *tool.EVENT_FRAGMENT.split("/")), "rb") as fh:
            names = re.findall(r"<name0>([^<]+)</name0>", fh.read().decode())
        self.assertEqual(names, ["Flap", "FlightLanded", "S2SSt0", "injureStart"])

    def test_own_graph_needs_the_kit(self):
        need, rep = self.run_write("AnimTextData\\Tables\\Graphs\\S2S_Wolf_Wrapping.agx")
        self.assertEqual((need, rep["tables"], rep["written"]), (["wolf"], [], []))
        self.assertIn("ships no tables", rep["notes"][0])

    def test_compare(self):
        self.run_write()
        root = os.path.join(self.mod, "meshes", "animtextdata")
        sid = "6421996091148502555"
        self.assertEqual(tool.compare_set(root, root, sid), [])
        with tempfile.TemporaryDirectory() as kit:
            for family in (T.FILE_DATA, T.OFFSETS):
                os.makedirs(os.path.join(kit, family))
            with open(os.path.join(root, T.OFFSETS, sid + ".txt"), "rb") as fh:
                t = T.parse_offsets(fh.read())
            t.clips[0] = t.clips[0]._replace(seconds=2.0, flags=0, moves=(), events=())
            with open(os.path.join(kit, T.OFFSETS, sid + ".txt"), "wb") as fh:
                fh.write(T.offsets_bytes(t))
            with open(os.path.join(kit, T.FILE_DATA, sid + ".txt"), "wb") as fh:
                fh.write(file_data(sid, [OURS.upper() + "Bite.af"]))
            found = "\n".join(tool.compare_set(root, kit, sid))
        for what in ("only ours actors\\s2s\\wolf\\animations\\dodge.af", "1.000 s, the kit 2.000", "flags 4000a0",
                     "the events differ", "movement keys at frames [30], the kit []"):
            self.assertIn(what, found)

    def test_dense(self):
        np.testing.assert_allclose(tool.dense([(1, (0, 1, 0)), (3, (0, 3, 0))], 5, (0, 0, 0))[:, 1], [1, 1, 2, 3, 3])
        np.testing.assert_allclose(tool.dense([], 2, (0, 0, 0, 1)), [[0, 0, 0, 1]] * 2)
        q = tool.dense([(0, (0, 0, 0, 1)), (2, (0, 0, 0, -1))], 3, (0, 0, 0, 1))    # the same rotation, other sign
        np.testing.assert_allclose(np.abs(q[:, 3]), 1)

    def test_shipped_sets(self):
        self.assertEqual(tool.shipped_sets(["meshes/animtextdata/animationfiledata/12.txt",
                                            "meshes/animtextdata/animationfiledata/animationfiles.txt",
                                            "meshes/animtextdata/animationoffsets/13.txt"]), [12])


if __name__ == "__main__":
    unittest.main()
