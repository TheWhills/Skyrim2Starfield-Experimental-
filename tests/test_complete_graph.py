"""The "complete" translation of a Skyrim behaviour graph (behavior_to_agx.translate(complete=True)) and what
creature_build --skyrim-graph builds around it, on hand-made graphs (no game data)."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import creature_build as B  # noqa: E402
from fo4sf import agx_write, animeventinfo as AEI, behavior_to_agx as T, creature_profile as CP  # noqa: E402
from fo4sf import graph_fork as G, skyrimload as SL  # noqa: E402


def node(c, name=None, children=(), **kw):
    return dict({"class": c, "name": name, "children": list(children)}, **kw)


def clip(name, **kw):
    return node("hkbClipGenerator", name, animation=f"Animations\\{name}.hkx", **kw)


def state(sid, gen, trans=None, **kw):
    return node("hkbStateMachineStateInfo", f"ST_{sid}_{gen}", [gen], state_id=sid, generator=gen, transitions=trans, **kw)


def machine(name, states, start=0, **kw):
    return node("hkbStateMachine", name, states, states=list(states), start_state=start,
                **dict({"wildcard": None}, **kw))


def to(state_id, event=-1, flags=T.T_NO_CONDITION, nested=0, cond=None):
    return {"event": event, "to_state": state_id, "to_nested": nested, "flags": flags, "effect": None,
            "condition_expr": cond}


def transitions(*t):
    return node("hkbStateMachineTransitionInfoArray", transitions=list(t))


def graph(nodes, events=(), variables=(), values=()):
    return {"nodes": nodes, "events": list(events), "variables": list(variables), "initial_values": list(values),
            "root": 1}


def bound(member, variable):
    return [{"member": member, "variable": variable, "kind": "variable"}]


class CompleteTranslationTests(unittest.TestCase):
    def test_off_by_default(self):
        b = graph({1: machine("M", [2]), 2: state(0, 3), 3: clip("Run.HKX", speed=2.0, crop=(0.5, 0.0))})
        g, rep = T.translate(b)
        self.assertEqual(g["nodes"], [{"kind": "anim", "tag": "Run.HKX"}])
        self.assertNotIn("engine_conditions", rep)

    def test_condition_repairs_a_missing_variable(self):
        e = "(staggerMagnitude > .3 , < .7)"
        self.assertEqual(T.condition(e, True),
                         "(staggerMagnitude !greaterthan! .3 !ampersand! staggerMagnitude !lessthan! .7)")
        self.assertIn(",", T.condition(e))                                       # the first translation's spelling

    def test_clip_tags_speed_and_crop(self):
        b = graph({1: machine("M", [2, 3, 4], sync_variable=-1), 2: state(0, 10, 20), 3: state(1, 11, 20), 4: state(2, 12, 20),
                   20: transitions(to(0, 0), to(1, 0), to(2, 0)),
                   10: clip("Attack.HKX", speed=1.5, crop=(0.5, 0.1), start_time=0.5), 11: clip("Attack"),
                   12: clip("Idle", mirror=True)}, ["go"])
        g, rep = T.translate(b, complete=True, taken={"idle"})
        self.assertEqual([n["tag"] for n in g["nodes"]], ["Attack", "Attack_2", "Idle_2"])
        self.assertEqual(rep["clip_tags"], {10: "Attack", 11: "Attack_2", 12: "Idle_2"})
        self.assertEqual(g["nodes"][0]["props"],
                         {"Speed Multiplier": "1.5", "Crop Start Frames": "30", "Crop End Frames": "3"})
        self.assertNotIn("props", g["nodes"][1])
        self.assertEqual(rep["mirrored_clips"], ["Idle_2"])

    def cyclic(self):
        return {1: machine("M", [2]), 2: state(0, 5),
                5: node(T.CYCLIC, "Turn", [6], bindings=bound("fBlendParameter", 0)),
                6: node("hkbBlenderGenerator", "Dirs", [7, 8, 9, 13], blend_children=[7, 8, 9, 13], blend_flags=17),
                7: node("hkbBlenderGeneratorChild", None, [10], generator=10, weight=0.0),
                8: node("hkbBlenderGeneratorChild", None, [11], generator=11, weight=0.25),
                9: node("hkbBlenderGeneratorChild", None, [12], generator=12, weight=0.5),
                13: node("hkbBlenderGeneratorChild", None, [14], generator=14, weight=0.75),
                10: clip("Fwd"), 11: clip("Right"), 12: clip("Back"), 14: clip("Left")}

    def test_cyclic_blend_closes_the_circle_and_keeps_step(self):
        g, rep = T.translate(graph(self.cyclic(), variables=["Direction"]), complete=True)
        tree = g["nodes"][0]["graph"]
        blend = next(n for n in tree["nodes"] if n["kind"] == "blend")
        self.assertEqual((blend["variable"], blend["range"]), ("Direction", (0.0, 1.0)))
        self.assertEqual(blend["curves"][0], [(0.0, 1.0), (0.25, 0.0), (0.75, 0.0), (1.0, 1.0)])   # ahead again at 1
        self.assertEqual(blend["curves"][3], [(0.5, 0.0), (0.75, 1.0), (1.0, 0.0)])
        self.assertEqual({n["props"]["Sync System"] for n in tree["nodes"] if n["kind"] == "anim"}, {"SyncFootsteps"})
        self.assertEqual(rep["sync_tags"], ["Back", "Fwd", "Left", "Right"])
        agx_write.write(g)

    def blend(self, variable, clips, flags=17, **kw):
        """State 0 plays a blend of (parameter, clip name, speed, file) by `variable`."""
        nodes = {1: machine("M", [2]), 2: state(0, 5),
                 5: node("hkbBlenderGenerator", "Move", [20 + i for i in range(len(clips))], blend_flags=flags,
                         blend_children=[20 + i for i in range(len(clips))], bindings=bound("blendParameter", 0), **kw)}
        for i, (at, name, speed, file) in enumerate(clips):
            nodes[20 + i] = node("hkbBlenderGeneratorChild", None, [40 + i], generator=40 + i, weight=at)
            nodes[40 + i] = node("hkbClipGenerator", name, animation=file, speed=speed)
        g, rep = T.translate(graph(nodes, variables=[variable]), complete=True)
        agx_write.write(g)
        return g["nodes"][0]["graph"], rep

    def test_a_walk_stands_behind_one_speed_scale(self):
        tree, rep = self.blend("Speed", [(5, "Slow", 0.05, "walk.hkx"), (100, "Walk", 1.0, "Walk.hkx"),
                                         (270, "Run", 1.0, "run.hkx")])
        kinds = [n["kind"] for n in tree["nodes"]]
        self.assertEqual((kinds.count("speed_scale"), rep["speed_scales"]), (1, 1))
        scale, blend = kinds.index("speed_scale"), kinds.index("blend")
        self.assertIn((blend, scale), [(a, b) for a, b, _p in tree["links"]])
        self.assertEqual(rep["slow_copies_left_out"], ["Slow"])
        self.assertEqual([n["tag"] for n in tree["nodes"] if n["kind"] == "anim"], ["Walk", "Run"])
        self.assertEqual(tree["nodes"][blend]["range"][0], 0.0)                  # below the walk: still the walk
        self.assertEqual(agx_write._curve_at(tree["nodes"][blend]["curves"][0], 0.0), 1.0)

    def test_a_slow_clip_of_its_own_stays(self):
        tree, rep = self.blend("Speed", [(5, "Creep", 0.1, "creep.hkx"), (100, "Walk", 1.0, "walk.hkx")])
        self.assertEqual(rep["slow_copies_left_out"], [])
        self.assertEqual([n["tag"] for n in tree["nodes"] if n["kind"] == "anim"], ["Creep", "Walk"])

    def test_a_turn_picks_the_clip_near_the_angle(self):
        for sign in (1, -1):
            tree, rep = self.blend("TurnDelta", [(9 * sign, "Slow", 0.05, "t90.hkx"), (90 * sign, "T90", 0.5, "t90.hkx"),
                                                 (180 * sign, "T180", 1.0, "t180.hkx")])
            blend = next(n for n in tree["nodes"] if n["kind"] == "blend")
            lo, hi = blend["range"]

            def weights(deg):
                x = (deg - lo) / (hi - lo)
                return [round(agx_write._curve_at(c, x), 2) for c in blend["curves"]]
            self.assertEqual([weights(sign * d) for d in (3, 90, 130, 140, 180)],
                             [[1, 0], [1, 0], [1, 0], [0, 1], [0, 1]])
            self.assertEqual((rep["turns_by_angle"], rep["slow_copies_left_out"], rep["speed_scales"]), (1, ["Slow"], 0))
            self.assertEqual([n["kind"] for n in tree["nodes"]].count("set_orient"), 1)
            self.assertEqual(rep["sync_tags"], [])                               # no foot sync between turns

    def test_pass_through_nodes_are_written_as_shipped(self):
        g = {"name": "T.agx", "nodes": [{"kind": "blendtree", "name": "T", "graph": {"nodes": [
            {"kind": "empty"}, {"kind": "anim", "tag": "Walk"}, {"kind": "speed_scale"}, {"kind": "set_orient"}],
            "links": [(1, 2, {"data": True, "input": 0}), (2, 3, {"data": True, "input": 0}),
                      (3, 0, {"data": True, "input": 0})]}}], "links": []}
        text = agx_write.write(g)
        text = text.decode("utf-8") if isinstance(text, bytes) else text
        root = ET.fromstring(text)
        for kind, inp, first in (("NT_SPEED_SCALE", "passthrough", ("Desired Speed Var", "Speed")),
                                 ("NT_SET_ORIENT", "Input", ("Name", "Set Orient"))):
            n = next(x for x in root.iter("node") if (x.findtext("node_type") or "") == kind)
            self.assertEqual(n.findtext("input/name").strip(), inp)
            self.assertEqual(n.findtext("output/name").strip(), "Out")
            row = n.find("property_sheet/row")
            self.assertEqual(tuple(p.findtext("value") for p in row.findall("prop")), first)

    def test_movement_names(self):
        self.assertEqual(B.skyrim_movement_name({"variables": ["iState", "iState_DogRun", "iState_DogDefault"],
                                                 "initial_values": [30, 31, 30]}), "DogDefault")
        self.assertEqual(B.skyrim_movement_name({"variables": ["Speed"], "initial_values": [0]}), "")
        row = ("<row><prop> <type>2</type> <value></value> </prop><prop> <type>2</type> <value>{}</value> </prop>"
               "<prop> <type>0</type> <value>{}</value> </prop></row>")
        sheet = ("<column> <header>iState Name</header> </column>" + row.format("Bleed", 1) + row.format("Usual", 0)
                 + "</property_sheet>")
        self.assertEqual(B.movement_name(sheet.encode()), "Usual")
        self.assertEqual(B.movement_name(b"<x/>"), "")

    def attacks(self):
        """Idle -> (attackB, nested state 1) / (attackA, the usual start) -> the Attack machine; ST 9 leads nowhere."""
        return graph({
            1: machine("M", [2, 3, 4]), 2: state(0, 10, 20), 3: state(1, 5), 4: state(9, 13),
            20: transitions(to(1, 0), to(1, 1, T.T_NO_CONDITION | T.T_TO_NESTED, nested=1),
                            to(9, 2, T.T_NO_CONDITION | T.T_DISABLED), to(1, 2, T.T_NO_CONDITION | T.T_DISABLED)),
            5: machine("Attack", [6, 7], self_transition=0), 6: state(0, 11), 7: state(1, 12),
            10: clip("Idle"), 11: clip("AttackA"), 12: clip("AttackB"), 13: clip("Never")},
            ["attackA", "attackB", "gone"])

    def test_nested_starts_and_unreachable_states(self):
        g, rep = T.translate(self.attacks(), complete=True)
        self.assertEqual([n["kind"] for n in g["nodes"]], ["anim", "sm", "sm"])      # one Attack per start, no ST 9
        starts = {link[2]["event"]: g["nodes"][link[1]]["graph"]["nodes"] for link in g["links"]}
        self.assertEqual({e: [n["tag"] for n in ns] for e, ns in starts.items()},
                         {"attackA": ["AttackA"], "attackB": ["AttackB"]})
        self.assertEqual((rep["nested_starts"], rep["disabled_transitions"]), (1, 1))
        self.assertEqual([n["user_id"] for n in g["nodes"]], [0, 1, 2])              # the copy has an id of its own

    def test_state_copies_share_one_state_tag(self):
        _g, rep = T.translate(self.attacks(), complete=True, state_tags=True)
        self.assertEqual(len(rep["state_tags"]), len(set(rep["state_tags"].values())))

    def test_engine_moves_become_conditions(self):
        b = graph({1: machine("M", [2, 3]), 2: state(0, 10, 20), 3: state(1, 11, 21), 10: clip("Idle"), 11: clip("Walk"),
                   20: transitions(to(1, 0, 0, cond="a == 1 || b == 1"), to(1, 1)), 21: transitions(to(0, 2))},
                  ["moveStart", "roar", "moveStop"])
        g, rep = T.translate(b, complete=True)
        got = [(p["event"], p["condition"]) for _f, _t, p in g["links"]]
        self.assertEqual(got, [("", "(a = 1 | b = 1) !ampersand! iSyncIdleLocomotion = 1"), ("roar", ""),
                               ("", "iSyncIdleLocomotion = 0")])
        self.assertEqual(rep["engine_conditions"], {"moveStart": 1, "moveStop": 1})
        self.assertEqual(rep["events"], {"roar": 1})

    def test_start_variables(self):
        states = {2: state(0, 10, 20), 3: state(4, 11, 20), 20: transitions(to(0, 0), to(4, 0)), 10: clip("A"), 11: clip("B")}
        b = graph(dict(states, **{}), ["go"], ["iSyncIdleLocomotion", "keep", "iPick"], [0, 0, 4])
        b["nodes"][1] = machine("M", [2, 3], bindings=bound("startStateId", 0))
        g, _r = T.translate(b, complete=True)
        self.assertEqual((g["start_variable"], g["start_method"]), ("iSyncIdleLocomotion", "Variable"))
        b["nodes"][1] = machine("M", [2, 3], start_mode="sync", sync_variable=1)
        g, _r = T.translate(b, complete=True)
        self.assertEqual((g["start_variable"], g["start_method"], g["start_keep"]), ("keep", "Sync", True))
        self.assertEqual([n["user_id"] for n in g["nodes"]], [0, 4])
        out = agx_write.write(g).decode()
        rows = [[p.findtext("value") for p in r.findall("prop")] for r in ET.fromstring(out).iter("row")]
        self.assertIn(["", "B", "4"], rows)                                          # named by Skyrim's state id
        self.assertIn(["Maintain Sync Selection Variable When Exiting", "True"], rows)
        self.assertEqual(T.freeze_undeclared(g, set(), {"keep": 4}), {"keep": 1})    # Starfield lacks it: its start value
        self.assertEqual((g.get("start_variable"), g["default"]), (None, 1))
        b["nodes"][1] = machine("M", [2, 3], bindings=bound("startStateId", 2))
        g, _r = T.translate(b, complete=True)
        self.assertEqual((g.get("start_variable"), g["default"]), (None, 1))         # iPick is 4 and nothing sets it

    def test_modifier_events(self):
        b = graph({1: machine("M", [2]), 2: state(0, 5), 5: node("hkbModifierGenerator", "MG", [6, 10]),
                   6: node("hkbModifierList", "L", [7, 8, 9]), 7: node("BSEventOnDeactivateModifier", "E", event=0, enable=True),
                   8: node("BSIsActiveModifier", "I", bindings=bound("bIsActive0", 0)),
                   9: node("BSEventOnDeactivateModifier", "Off", event=1, enable=False), 10: clip("Bite")},
                  ["bashStop", "never"], ["IsAttacking"])
        g, _r = T.translate(b, complete=True)
        self.assertEqual(g["nodes"][0]["enter_events"], ["AttackStart"])
        self.assertEqual(sorted(g["nodes"][0]["exit_events"]), ["AttackStop", "bashStop"])

    def test_a_layer_on_a_few_bones_is_left_out(self):
        n = {1: machine("M", [2]), 2: state(0, 5),
             5: node("hkbBlenderGenerator", "Layers", [6, 7], blend_children=[6, 7], blend_flags=0),
             6: node("hkbBlenderGeneratorChild", None, [10], generator=10, weight=1.0),
             7: node("hkbBlenderGeneratorChild", None, [11], generator=11, weight=1.0, bone_weights=[1.0] + [0.0] * 9),
             10: clip("Turn"), 11: clip("IdleSpine")}
        g, rep = T.translate(graph(n), complete=True)
        self.assertEqual([x.get("tag") for x in g["nodes"][0]["graph"]["nodes"]], ["Turn"])
        self.assertEqual(rep["masked_layers_left_out"], ["IdleSpine"])
        n[7]["bone_weights"] = [1.0] * 10                                             # the whole body: both layers
        g, _r = T.translate(graph(n), complete=True)
        self.assertEqual(g["nodes"][0]["graph"]["nodes"][0]["variable_type"], "Layer")


class ConditionTests(unittest.TestCase):
    def test_decide_follows_parentheses_and_two_variables(self):
        frozen = {"a": 1.0, "low": 2.0}.get
        self.assertEqual(T._decide("(a = 1 | x = 2) !ampersand! y = 3", frozen), "y = 3")
        self.assertEqual(T._decide("(a = 0 | x = 2 | z = 1) !ampersand! y = 3", frozen), "(x = 2 | z = 1) !ampersand! y = 3")
        self.assertIsNone(T._decide("a = 0 !ampersand! x = 2", frozen))
        self.assertEqual(T._decide("Speed !lessthan! low", frozen), "Speed !lessthan! 2")
        self.assertEqual(T._decide("a !greaterthan! low", frozen), None)

    def test_node_active_time_is_no_variable(self):
        g = {"nodes": [{"kind": "empty"}] * 2, "links": [(0, 1, {"event": "", "condition": "NodeActiveTime !greaterthan! 1"})]}
        self.assertEqual(T.freeze_undeclared(g, set(), {}), {})
        self.assertEqual(g["links"][0][2]["condition"], "NodeActiveTime !greaterthan! 1")

    def test_retarget_scales_and_turns_around(self):
        g = {"nodes": [{"kind": "blendtree", "graph": {"type": "blendtree", "links": [], "nodes": [
            {"kind": "blend", "variable": "TurnDelta", "range": (-90.0, 180.0), "curves": [[(0.0, 1.0), (0.25, 0.0)]]}]}}],
            "links": [(0, 0, {"event": "", "condition": "TurnDelta !greaterthan! 90 !ampersand! Pace !lessthan!= 70"})]}
        T.retarget(g, {"TurnDelta": {"variable": "Heading", "scale": -0.1}, "Pace": {"variable": "Speed", "scale": 1 / 70}})
        blend = g["nodes"][0]["graph"]["nodes"][0]
        self.assertEqual((blend["variable"], blend["range"], blend["curves"]),
                         ("Heading", (-18.0, 9.0), [[(0.75, 0.0), (1.0, 1.0)]]))
        self.assertEqual(g["links"][0][2]["condition"], "Heading !lessthan! -9 !ampersand! Speed !lessthan!= 1")

    def test_creature_variables(self):
        b = graph({1: machine("M", [], start_mode="sync", sync_variable=1)}, variables=["SampledSpeed", "currentDefaultState"])
        got = T.creature_variables(b, {"isyncstateab", "speed"})
        self.assertEqual(got, {"SampledSpeed": T.CREATURE_VARIABLES["SampledSpeed"], "currentDefaultState": "iSyncStateAB"})
        self.assertNotIn("currentDefaultState", T.creature_variables(b, {"currentdefaultstate"}))


class ReaderAndTableTests(unittest.TestCase):
    def test_event_clips_follow_the_nested_start(self):
        b = CompleteTranslationTests("attacks").attacks()
        self.assertEqual(AEI.event_clips(b, ["attackA", "attackB"]), {"attackA": "AttackA", "attackB": "AttackA"})
        self.assertEqual(AEI.event_clips(b, ["attackA", "attackB"], nested=True), {"attackA": "AttackA", "attackB": "AttackB"})

    def test_equip_body_wherever_the_merge_stands(self):
        def n(kind, links=(), ref=""):
            ins = "".join(f"\t<input> <name>Input{k + 1}</name> <id>{k}</id> <idx>{k}</idx>\n\n\t\t<link>\n"
                          f"\t\t\t<node>{j}</node> <output>0</output> <hidden>False</hidden>\n\t\t</link>\n </input>\n"
                          for k, j in enumerate(links))
            val = f"\t<prop> <type>2</type> <value>{ref}</value> </prop>\n" if ref else ""
            return f"<node>\n\t<node_type>{kind}</node_type>\n\t<name>N</name>\n{ins}{val}</node>\n"

        def g(*nodes):
            return ("<root>\n<Link_Style>0</Link_Style>\n" + "".join(nodes) + "</root>\n").encode()
        deep = g(n("NT_SWITCH_NODE", [2]), n("NT_SWITCH_NODE", [3]), n("NT_MERGE_NODE", [4, 5]), n("NT_SWITCH_NODE"),
                 n("NT_GRAPH_REF", ref=G.EQUIP_GRAPH))
        self.assertEqual(G.equip_body(deep), 3)
        with self.assertRaisesRegex(ValueError, "0 merges"):
            G.equip_body(g(n("NT_SWITCH_NODE")))

    def test_dlc_records_join_skyrims_own(self):
        from test_skyrimload import HDR, INFO, race
        from fo4sf import sfplugin
        with tempfile.TemporaryDirectory() as d:
            def write(name, recs, masters=()):
                with open(os.path.join(d, name), "wb") as fh:
                    fh.write(sfplugin.build(recs, INFO, masters=masters))
            write("Skyrim.esm", [(b"RACE", HDR, race("TrollRace", [0x10], [0x10]), 0x000800)])
            self.assertEqual([r[3] for r in SL.vanilla_records(d, [b"RACE"])], [0x000800])
            write("Dawnguard.esm", [(b"RACE", HDR, race("TrollRace", [0x99], [0x99]), 0x000800),
                                    (b"RACE", HDR, race("ArmoredTroll", [0x10], [0x01000900]), 0x01000801)], ("Skyrim.esm",))
            got = SL.vanilla_records(d, [b"RACE"])
            self.assertEqual([(sfplugin.edid(r[2]), r[3]) for r in got],
                             [("TrollRace", 0x000800), ("ArmoredTroll", 0x01000801)])
            self.assertEqual(SL.race_head_parts(got[0][2]), {False: [0x10], True: [0x10]})      # the DLC's change: out
            self.assertEqual(SL.race_head_parts(got[1][2]), {False: [0x10], True: [0x01000900]})


class BuilderTests(unittest.TestCase):
    def profile(self):
        return CP.from_dict({"name": "beast", "template": "quadrupeda", "form_slot": 0})

    def test_spec_names_the_templates_graph(self):
        s = B.creature_graph_spec(self.profile())
        self.assertEqual(s["graph"], CP.TEMPLATES["quadrupeda"].graph_chain[1])
        self.assertTrue(s["skyrim_graph"]["complete"])
        self.assertTrue(s["name"].startswith(self.profile().edid_prefix))

    def test_complete_graph_from_the_file(self):
        """The whole graph of the character's own behaviour file: no machine named, no moveStart waited for."""
        from test_skyrimbehavior import graph as hkx
        data, folder = hkx(), "meshes\\actors\\beast\\"
        path = folder + "behaviors\\beastbehavior.hkx"
        p = self.profile()
        import dataclasses
        p = dataclasses.replace(p, rig_graph=B.creature_graph_spec(p))
        clips = {n: folder + f"animations\\{n}.hkx" for n in ("idle", "walk")}
        xtbl = b"".join(b"<name0>%s</name0><name1>Float</name1>" % v for v in (b"Speed", b"iSyncIdleLocomotion"))

        class Sky:
            @staticmethod
            def _read(_path):
                return data
        sg = B.skyrim_graph(p, Sky, {path}, folder, clips, set(), {"idleclip"}, variables_xtbl=xtbl, state_tags=True,
                            root_hkx=path, like={"move": "runforward", "loop": "idle", "once": "bite"})
        self.assertEqual(sg["main"], p.edid_prefix + "_Skyrim")
        self.assertEqual(sorted(c[0] for c in sg["clips"]), ["IdleClip_2", "WalkClip"])     # idleclip is taken
        self.assertEqual({c[1] for c in sg["clips"]}, {"bite"})                              # neither loops
        self.assertEqual((sg["events"], sg["program_needed"]), ([], False))
        self.assertIs(sg["report"]["complete"], True)          # creature_tables sorts this creature's looping clips by it

    def test_foot_marks_only_where_there_are_none(self):
        from unittest import mock
        from fo4sf import af_writer, agx
        with mock.patch.object(agx, "read_descriptor", lambda a: {"events": a}), \
                mock.patch.object(af_writer, "add_event", lambda a, f, n: a + [(f, n, "")]):
            self.assertEqual(B.foot_sync_marks([], 30), [(1, "SyncRightFoot", ""), (16, "SyncLeftFoot", "")])
            own = [(4, "SyncLeftFoot", "")]
            self.assertEqual(B.foot_sync_marks(own, 30), own)

    def test_root_behavior(self):
        side = {"behaviors": ["a\\missing.hkx", "a\\troll.hkx"]}
        self.assertEqual(B.root_behavior(self.profile(), side, lambda n: n == "a\\troll.hkx"), "a\\troll.hkx")
        with self.assertRaisesRegex(ValueError, "no behaviour file"):
            B.root_behavior(self.profile(), side, lambda n: False)

    def test_program_only_when_something_waits_for_it(self):
        text = "input Speed\nevent Flap 1\nassign x 2\n"
        self.assertEqual(B.needed_program(text, []), ("input Speed\nassign x 2\n", False))
        self.assertEqual(B.needed_program(text, ["flap"]), (text, True))
        self.assertTrue(B.needed_program("output Pitch p\n", [])[1])

    def test_shared_read_prefers_this_build(self):
        with tempfile.TemporaryDirectory() as new, tempfile.TemporaryDirectory() as old:
            for root, data in ((old, b"old"), (new, b"new")):
                os.makedirs(os.path.join(root, "a"))
                with open(os.path.join(root, "a", "g.agx"), "wb") as fh:
                    fh.write(data)
            self.assertEqual(B.shared_read(new, old)("a/g.agx"), b"new")
            os.remove(os.path.join(new, "a", "g.agx"))
            self.assertEqual(B.shared_read(new, old)("a/g.agx"), b"old")
            self.assertIsNone(B.shared_read(new)("a/g.agx"))


if __name__ == "__main__":
    unittest.main()
