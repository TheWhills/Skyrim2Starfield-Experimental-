"""fo4sf.behavior_to_agx + agx_write on the synthetic behaviour graph of test_skyrimbehavior (no game data)."""
import os
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fo4sf import agx, agx_write, behavior_to_agx as T, skyrimbehavior as SB  # noqa: E402
from test_skyrimbehavior import graph  # noqa: E402


class BehaviorToAgxTests(unittest.TestCase):
    def test_condition_spelling(self):
        self.assertEqual(T.condition("(staggerDirection < .25) || (staggerDirection > .75)"),
                         "(staggerDirection !lessthan! .25) | (staggerDirection !greaterthan! .75)")
        self.assertEqual(T.condition("a >= 1 && b == 0"), "a !greaterthan!= 1 !ampersand! b = 0")
        self.assertEqual(T.condition(None), "")
        self.assertEqual(T.condition("Speed <= 0.05 && x != 1"), "Speed !lessthan!= 0.05 !ampersand! x != 1")

    def test_translate_states_clips_and_transition(self):
        data = graph()
        b = SB.read(data)
        g, rep = T.translate(b, name="Test.agx", reader=SB._Reader(data))
        self.assertEqual([n.get("tag") for n in g["nodes"]], ["IdleClip", "WalkClip"])    # start state first
        self.assertEqual(g["links"], [(0, 1, {"event": "moveStart", "condition": "", "blend": 0.2})])
        self.assertEqual((rep["states"], rep["clip_states"], rep["links"]), (2, 2, 1))
        self.assertEqual(rep["tags"], {"IdleClip": "Animations\\Idle.hkx", "WalkClip": "Animations\\Walk.hkx"})
        out = agx_write.write(g)
        self.assertTrue(out.startswith(b"<root>\r\n<Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\Test.agx</Name>"))
        s = agx.summary(agx.read_graph(out))
        self.assertEqual((s["tags"], s["events"]), (["IdleClip", "WalkClip"], ["moveStart"]))
        walk = ET.fromstring(out.decode()).findall("node")[1]
        link = walk.find("input").find("link")
        self.assertEqual((link.findtext("node"), link.findtext("output")), ("1", "0"))   # 1-based: from node 0

    def test_shared_blend_tree_state_is_embedded(self):
        # two states play the same blender: each state holds its own embedded copy, no graph-ref state (shipped graphs
        # embed; the dragon's graph-ref Flap state stalled on re-entry in game)
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)
        N = {
            1: node("hkbStateMachine", "Cruise", [10, 11], states=[10, 11], start_state=0, wildcard=None),
            10: node("hkbStateMachineStateInfo", "ST_Flap", [20], state_id=0, generator=20, transitions=None),
            11: node("hkbStateMachineStateInfo", "ST_Flap2", [20], state_id=1, generator=20, transitions=None),
            20: node("hkbBlenderGenerator", "BLD_Flap", [21], blend_children=[21],
                     bindings=[{"member": "blendParameter", "variable": 0, "kind": "variable"}]),
            21: node("hkbBlenderGeneratorChild", None, [50], generator=50, weight=0.0),
            50: node("hkbClipGenerator", "Flap", [], animation="Animations\\Flap.hkx"),
        }
        g, rep = T.translate({"nodes": N, "events": [], "variables": ["Bank"], "root": 1}, name="D.agx")
        self.assertEqual([n["kind"] for n in g["nodes"]], ["blendtree", "blendtree"])
        self.assertEqual([n["name"] for n in g["nodes"]], ["BLD_Flap", "BLD_Flap"])

    def test_non_parametric_blend_is_a_layer_blend(self):
        # Skyrim's BLD_Hover (flags 0): body machine and neck machine, both weight 1. Both must run (the breath starts
        # in the neck machine), so it becomes a Layer blend with each child's weight; a parametric one (flag 16) stays
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)
        N = {
            1: node("hkbStateMachine", "Hover", [10], states=[10], start_state=0, wildcard=None),
            10: node("hkbStateMachineStateInfo", "ST_Hover", [20], state_id=0, generator=20, transitions=None),
            20: node("hkbBlenderGenerator", "BLD_Hover", [21, 22], blend_children=[21, 22], blend_flags=0),
            21: node("hkbBlenderGeneratorChild", None, [50], generator=50, weight=1.0),
            22: node("hkbBlenderGeneratorChild", None, [51], generator=51, weight=1.0),
            50: node("hkbClipGenerator", "Body", [], animation="Animations\\Body.hkx"),
            51: node("hkbClipGenerator", "Neck", [], animation="Animations\\Neck.hkx"),
        }
        g, rep = T.translate({"nodes": N, "events": [], "variables": [], "root": 1}, name="H.agx")
        blend = g["nodes"][0]["graph"]["nodes"][0]
        self.assertEqual((blend["variable_type"], blend["input_params"]), ("Layer", ["1", "1"]))
        self.assertEqual(rep["layer_blends"], 1)
        out = agx_write.write(g).decode()
        self.assertIn("<value>Layer</value>", out)
        params = [r.findall("prop")[1].findtext("value") for r in ET.fromstring(out).iter("row")
                  if r.findall("prop") and r.findall("prop")[0].findtext("value") in ("input0", "input1")]
        self.assertEqual(params, ["1", "1"])
        N[20]["blend_flags"] = 16 | 1
        g, rep = T.translate({"nodes": N, "events": [], "variables": [], "root": 1}, name="H.agx")
        self.assertNotEqual(g["nodes"][0]["graph"]["nodes"][0].get("variable_type"), "Layer")

    def test_blend_selector_shared_and_behavior_reference(self):
        # a hand-made graph model (the shape skyrimbehavior.read returns)
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)
        N = {
            1: node("hkbStateMachine", "Root", [10, 11, 12], states=[10, 11, 12], start_state=0, wildcard=None),
            10: node("hkbStateMachineStateInfo", "Move", [20], state_id=0, generator=20, transitions=None),
            11: node("hkbStateMachineStateInfo", "Pick", [30], state_id=1, generator=30, transitions=None),
            12: node("hkbStateMachineStateInfo", "Ref", [40], state_id=2, generator=40, transitions=None),
            20: node("hkbBlenderGenerator", "Speed", [21, 22, 23], blend_children=[21, 22, 23],
                     bindings=[{"member": "blendParameter", "variable": 0, "kind": "variable"}]),
            21: node("hkbBlenderGeneratorChild", None, [50], generator=50, weight=0.0),
            22: node("hkbBlenderGeneratorChild", None, [51], generator=51, weight=0.5),
            23: node("hkbBlenderGeneratorChild", None, [60], generator=60, weight=1.0),
            30: node("hkbManualSelectorGenerator", "Choose", [50, 60],
                     bindings=[{"member": "selectedGeneratorIndex", "variable": 1, "kind": "variable"}]),
            40: node("hkbBehaviorReferenceGenerator", "Ref", [], behavior="Behaviors\\QuadrupedBehavior.hkx"),
            50: node("hkbClipGenerator", "Walk", [], animation="Animations\\Walk.hkx"),
            51: node("hkbClipGenerator", "Jog", [], animation="Animations\\Jog.hkx"),
            60: node("hkbStateMachine", "Shared", [61], states=[61], start_state=0, wildcard=None),
            61: node("hkbStateMachineStateInfo", "S", [52], state_id=0, generator=52, transitions=None),
            52: node("hkbClipGenerator", "Run", [], animation="Animations\\Run.hkx"),
        }
        b = {"nodes": N, "events": [], "variables": ["Speed", "iPick"], "root": 1}
        g, rep = T.translate(b, name="Beast.agx")
        move, pick, ref = g["nodes"]
        self.assertEqual((move["kind"], pick["kind"], ref), ("blendtree", "blendtree",
                                                            {"kind": "ref", "graph_ref": "QuadrupedBehavior"}))
        tree = move["graph"]
        self.assertEqual(tree["nodes"][0]["kind"], "blend")                       # the output is node 0
        self.assertEqual((tree["nodes"][0]["variable"], tree["nodes"][0]["range"]), ("Speed", (0.0, 1.0)))
        self.assertEqual(tree["nodes"][0]["curves"], [[(0.0, 1.0), (0.5, 0.0)], [(0.0, 0.0), (0.5, 1.0), (1.0, 0.0)],
                                                      [(0.5, 0.0), (1.0, 1.0)]])
        self.assertEqual(tree["nodes"][3], {"kind": "ref", "graph_ref": "Beast_Shared"})   # used twice: own graph
        self.assertIn((3, 0, {"data": True, "input": 2}), tree["links"])
        sw = pick["graph"]["nodes"][0]
        self.assertEqual((sw["kind"], sw["variable"], sw["inputs"]), ("switch", "iPick", ["Walk", "Shared"]))
        self.assertEqual(list(rep["extra_graphs"]), ["Beast_Shared"])
        self.assertEqual(rep["extra_graphs"]["Beast_Shared"]["nodes"], [{"kind": "anim", "tag": "Run"}])
        out = agx_write.write(g)
        root = ET.fromstring(out.decode())
        bt = root.findall("node")[0]
        self.assertEqual(bt.findtext("node_type"), "NT_BLEND_TREE_EMBEDDED")
        blend = bt.find("graph").findall("node")[0]
        # every input on one grid of points (shared_grid): the three hats are written with 3 points each
        self.assertEqual([len(bi.findall("point")) for bi in blend.findall("blendInput")], [3, 3, 3])
        self.assertEqual([i.findtext("name").strip() for i in blend.findall("input")], ["input0", "input1", "input2"])
        self.assertIsNone(blend.find("input").find("link").find("property_sheet"))   # data links carry no sheet
        agx_write.write(rep["extra_graphs"]["Beast_Shared"])

    def test_nested_machine_and_link_bounds(self):
        g = {"name": "X.agx", "nodes": [{"kind": "sm", "name": "Inner", "graph": {
            "nodes": [{"kind": "anim", "tag": "A"}, {"kind": "empty"}], "links": [(0, 1, {"event": "go"})]}}],
             "links": []}
        root = ET.fromstring(agx_write.write(g).decode())
        inner = root.find("node").find("graph")
        self.assertEqual(len(inner.findall("node")), 2)
        with self.assertRaises(ValueError):
            agx_write.write({"name": "Y.agx", "nodes": [{"kind": "empty"}], "links": [(0, 3, {})]})

    def test_default_state_flags_and_start_method(self):
        g = {"name": "X.agx", "default": 1, "start_method": "Sync", "start_variable": "iSyncIdleWalkRun",
             "nodes": [{"kind": "anim", "tag": "A"}, {"kind": "anim", "tag": "B", "flags": ["Animation Driven"]}],
             "links": [], }
        out = agx_write.write(g).decode()
        self.assertIn("<node>\r\n<default_state>True</default_state>\r\n\t<node_type>NT_ANIMATION_NODE", out)
        self.assertEqual(out.count("<default_state>"), 1)
        root = ET.fromstring(out)
        a, b = root.findall("node")
        self.assertIsNone(a.find("default_state"))
        self.assertEqual(b.findtext("default_state"), "True")
        self.assertIsNone(a.find("flags"))                                   # vanilla omits empty flags
        self.assertEqual(b.find("flags").findtext("flag"), "Animation Driven")
        sheets = root.findall("property_sheet")             # the graph's own five, after its nodes
        self.assertEqual([[c.findtext("header") for c in sh.findall("column")] for sh in sheets],
                         [["Property", "Value"], ["", "State Name", "Node ID"],
                          ["", "Non Instanced", "Enter Events", "Payload"],
                          ["", "Non Instanced", "Exit Events", "Payload"], ["", "Swap Graph Events", "Blend Time"]])
        self.assertEqual([[p.findtext("value") for p in r.findall("prop")] for r in sheets[1].findall("row")],
                         [["", n.findtext("property_sheet/row/prop[2]/value") or "", str(i)]
                          for i, n in enumerate(root.findall("node"))])
        self.assertIn("</node>\r\n\t<property_sheet>", out)       # one tab in, as the shipped files
        sheet = sheets[0]
        rows = {r.findall("prop")[0].findtext("value"): r.findall("prop")[1] for r in sheet.findall("row")}
        self.assertEqual((rows["Start Selection Method"].findtext("value"),
                          rows["Start Selection Method"].findtext("listindex")), ("Sync", "1"))
        self.assertEqual(rows["Start Selection Variable"].findtext("value"), "iSyncIdleWalkRun")
        nested = {"name": "Y.agx", "nodes": [{"kind": "blendtree", "name": "T", "graph": {
            "nodes": [{"kind": "anim", "tag": "Out"}], "links": []}}], "links": []}
        self.assertEqual(agx_write.write(nested).decode().count("<default_state>"), 1)   # root only, not the tree
        with self.assertRaises(ValueError):
            agx_write.write({"name": "Z.agx", "default": 4, "nodes": [{"kind": "empty"}], "links": []})




def _machine_graph():
    """BHR-like: a root machine whose own start is Ground, a Flight state whose blend runs on a -45..45 variable,
    a pitch blend on 0..1, and a condition naming a Skyrim variable."""
    def node(c, name=None, children=(), **kw):
        return dict({"class": c, "name": name, "children": list(children)}, **kw)
    N = {
        1: node("hkbStateMachine", "Root", [10, 11], states=[10, 11], start_state=3, wildcard=None),
        10: node("hkbStateMachineStateInfo", "ST_Flight", [20], state_id=1, generator=20, transitions=None),
        11: node("hkbStateMachineStateInfo", "ST_Ground", [50], state_id=3, generator=50, transitions=12),
        12: node("hkbStateMachineTransitionInfoArray", None, [], transitions=[
            {"to_state": 1, "event": 0, "condition_expr": "iInjured == 0 && TurnDeltaDamped > 5", "effect": None}]),
        20: node("hkbBlenderGenerator", "Pitch", [21, 22], blend_children=[21, 22],
                 bindings=[{"member": "blendParameter", "variable": 1, "kind": "variable"}]),
        21: node("hkbBlenderGeneratorChild", None, [30], generator=30, weight=0.0),
        22: node("hkbBlenderGeneratorChild", None, [51], generator=51, weight=1.0),
        30: node("hkbBlenderGenerator", "Bank", [31, 32, 33], blend_children=[31, 32, 33],
                 bindings=[{"member": "blendParameter", "variable": 0, "kind": "variable"}]),
        31: node("hkbBlenderGeneratorChild", None, [52], generator=52, weight=-45.0),
        32: node("hkbBlenderGeneratorChild", None, [53], generator=53, weight=0.0),
        33: node("hkbBlenderGeneratorChild", None, [54], generator=54, weight=45.0),
        50: node("hkbClipGenerator", "GroundIdle", [], animation="Animations\\Idle.hkx"),
        51: node("hkbClipGenerator", "Climb", [], animation="Animations\\Climb.hkx"),
        52: node("hkbClipGenerator", "BankL", [], animation="Animations\\BankL.hkx"),
        53: node("hkbClipGenerator", "Flap", [], animation="Animations\\Flap.hkx"),
        54: node("hkbClipGenerator", "BankR", [], animation="Animations\\BankR.hkx"),
    }
    return {"nodes": N, "events": ["TakeOff"], "variables": ["TurnDeltaDamped", "FlightPitchBlend"], "root": 1}


class SkyrimGraphStageBTests(unittest.TestCase):
    def test_start_state_by_name(self):
        g, _r = T.translate(_machine_graph(), name="D.agx")
        self.assertEqual(g["nodes"][0]["kind"], "anim")                  # Skyrim's own start: ST_Ground first
        g, _r = T.translate(_machine_graph(), name="D.agx", starts={"Root": "ST_Flight"})
        self.assertEqual(g["nodes"][0]["kind"], "blendtree")             # ST_Flight first, the default state
        self.assertEqual(g["links"], [(1, 0, {"event": "TakeOff", "blend": 0.2,
                                              "condition": "iInjured = 0 !ampersand! TurnDeltaDamped !greaterthan! 5"})])
        with self.assertRaisesRegex(ValueError, "no state ST_Hover"):
            T.translate(_machine_graph(), name="D.agx", starts={"Root": "ST_Hover"})

    def test_curves_on_the_unit_range(self):
        g, _r = T.translate(_machine_graph(), name="D.agx")
        bank = g["nodes"][1]["graph"]["nodes"][1]
        self.assertEqual((bank["variable"], bank["range"]), ("TurnDeltaDamped", (-45.0, 45.0)))
        self.assertEqual(bank["curves"], [[(0.0, 1.0), (0.5, 0.0)], [(0.0, 0.0), (0.5, 1.0), (1.0, 0.0)],
                                          [(0.5, 0.0), (1.0, 1.0)]])

    def test_retarget(self):
        g, _r = T.translate(_machine_graph(), name="D.agx")
        counts = T.retarget(g, {"TurnDeltaDamped": "TurnDeltaSmoothed",
                                "FlightPitchBlend": {"variable": "VerticalDirection", "range": [-1, 1],
                                                     "curve": "abs_sine"}})
        self.assertEqual(dict(counts), {"TurnDeltaDamped": 2, "FlightPitchBlend": 1})
        tree = g["nodes"][1]["graph"]["nodes"]
        pitch, bank = tree[0], tree[1]
        self.assertEqual((bank["variable"], bank["range"]), ("TurnDeltaSmoothed", (-45.0, 45.0)))
        self.assertEqual((pitch["variable"], pitch["range"]), ("VerticalDirection", (-1.0, 1.0)))
        level, climb = pitch["curves"]
        self.assertEqual(len(level), 17)
        self.assertEqual((level[0], level[8], level[16]), ((0.0, 0.0), (0.5, 1.0), (1.0, 0.0)))   # level at 0
        self.assertEqual((climb[0], climb[8], climb[16]), ((0.0, 1.0), (0.5, 0.0), (1.0, 1.0)))   # |sine| both ways
        self.assertAlmostEqual(climb[12][1], round(abs(__import__("math").sin(__import__("math").pi / 4)), 6))
        self.assertEqual(g["links"][0][2]["condition"],
                         "iInjured = 0 !ampersand! TurnDeltaSmoothed !greaterthan! 5")
        out = agx_write.write(dict(g, name="Data\\Meshes\\AnimTextData\\Tables\\Graphs\\D.agx"))
        self.assertIn(b"<value>VerticalDirection</value>", out)
        self.assertNotIn(b"FlightPitchBlend", out)


    def test_blend_tree_file_sheets_and_category(self):
        g = {"name": "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\D_Shared.agx", "type": "blendtree",
             "category": "Creatures", "nodes": [{"kind": "anim", "tag": "Out"}], "links": []}
        out = agx_write.write(g).decode()
        self.assertTrue(out.startswith("<root>\r\n<Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\D_Shared.agx</Name>"
                                       "\r\n<Category>Creatures</Category>\r\n<Link_Style>0</Link_Style>"))
        sheets = ET.fromstring(out).findall("property_sheet")
        self.assertEqual([[c.findtext("header") for c in sh.findall("column")] for sh in sheets],
                         [["Property", "Value"], ["", "Swap Graph Events", "Blend Time"]])
        self.assertEqual(sheets[0].find("row").findall("prop")[1].findtext("value"), "D_Shared")
        self.assertNotIn("<Category>", agx_write.write(dict(g, category=None)).decode())
        sm = agx_write.write({"name": "S.agx", "nodes": [{"kind": "anim", "tag": "A"}], "links": []}).decode()
        self.assertIn("<Link_Style>1</Link_Style>", sm)                  # state machines keep 1

    def test_blend_and_switch_input_sheets(self):
        # as every shipped blend / switch node: a curved blend on a variable is Parametric with divisions and an
        # input sheet (Param, SM Evt, Enable / Disable Events); a switch has a case sheet whose Param picks the case
        g = {"name": "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\T.agx", "type": "blendtree", "nodes": [
            {"kind": "blend", "name": "Turn", "variable": "TurnDeltaSmoothed", "range": (-45.0, 45.0),
             "inputs": ["L", "R"], "curves": [[(0.0, 1.0), (1.0, 0.0)], [(0.0, 0.0), (1.0, 1.0)]]},
            {"kind": "switch", "name": "Hurt", "variable": "iSyncInjured", "inputs": ["Ok", "Hurt"]},
            {"kind": "anim", "tag": "A"}, {"kind": "anim", "tag": "B"},
            {"kind": "blend", "name": "Plain", "inputs": ["X", "Y"]}, {"kind": "anim", "tag": "C"},
            {"kind": "anim", "tag": "D"}],
            "links": [(1, 0, {"data": True, "input": 0}), (4, 0, {"data": True, "input": 1}),
                      (2, 1, {"data": True, "input": 0}), (3, 1, {"data": True, "input": 1}),
                      (5, 4, {"data": True, "input": 0}), (6, 4, {"data": True, "input": 1})]}
        root = ET.fromstring(agx_write.write(g).decode())
        nodes = root.findall("node")

        def table(node, k):
            sh = node.findall("property_sheet")[k]
            return ([c.findtext("header") for c in sh.findall("column")],
                    [[p.findtext("value") for p in r.findall("prop")] for r in sh.findall("row")])

        def prop(node, name):
            for r in node.find("property_sheet").findall("row"):
                p = r.findall("prop")
                if p[0].findtext("value") == name:
                    return p[1].findtext("value"), p[1].findtext("listindex")
        turn, hurt, plain = nodes[0], nodes[1], nodes[4]
        self.assertEqual((turn.findtext("divisions"), prop(turn, "Variable Type")), ("4", ("Parametric", "1")))
        self.assertEqual(table(turn, 1), (["", "Param", "SM Evt", "Enable Events", "Disable Events"],
                                          [["L", "0", "False", "", ""], ["R", "0", "False", "", ""]]))
        self.assertEqual(table(hurt, 1), (["", "Def.", "SM Evt", "Param", "Tag", "Event List"],
                                          [["Ok", "False", "False", "0", "", ""],
                                           ["Hurt", "False", "False", "1", "", ""]]))
        self.assertEqual((plain.findtext("divisions"), prop(plain, "Variable Type")), ("0", ("Standard", "0")))
        self.assertEqual(table(plain, 1)[1], [["X", "1", "False", "", ""], ["Y", "0", "False", "", ""]])

    def test_blend_curves_share_one_grid(self):
        # Starfield's blend node scans input 0's points only and reads the other inputs at the same indices; a value
        # past input 0's last point leaves every weight 0 (0x1422956b0). So every input gets the same Ranges, 0 to 1
        hats = [[(0.0, 1.0), (0.5, 0.0)], [(0.0, 0.0), (0.5, 1.0), (1.0, 0.0)], [(0.5, 0.0), (1.0, 1.0)]]
        self.assertEqual(agx_write.shared_grid(hats), [[(0.0, 1.0), (0.5, 0.0), (1.0, 0.0)],
                                                       [(0.0, 0.0), (0.5, 1.0), (1.0, 0.0)],
                                                       [(0.0, 0.0), (0.5, 0.0), (1.0, 1.0)]])
        self.assertEqual(agx_write.shared_grid([[(0.25, 1.0), (0.75, 0.0)], []]),
                         [[(0.0, 1.0), (0.25, 1.0), (0.75, 0.0), (1.0, 0.0)], [(0.0, 0.0), (0.25, 0.0), (0.75, 0.0),
                                                                                (1.0, 0.0)]])
        self.assertEqual(agx_write.shared_grid([[], []]), [[], []])
        g = {"name": "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\T.agx", "type": "blendtree", "nodes": [
            {"kind": "blend", "name": "Turn", "variable": "TurnDeltaSmoothed", "range": (-45.0, 45.0),
             "inputs": ["L", "M", "R"], "curves": hats},
            {"kind": "anim", "tag": "A"}, {"kind": "anim", "tag": "B"}, {"kind": "anim", "tag": "C"}],
            "links": [(1, 0, {"data": True, "input": 0}), (2, 0, {"data": True, "input": 1}),
                      (3, 0, {"data": True, "input": 2})]}
        turn = ET.fromstring(agx_write.write(g).decode()).findall("node")[0]
        ranges = [[pt.findtext("Range") for pt in bi.findall("point")] for bi in turn.findall("blendInput")]
        self.assertEqual(ranges, [["0", "0.5", "1"]] * 3)

    def test_undeclared_variables_are_held_at_their_start(self):
        # Flap-like tree: node 0 a blend on a declared variable over [a switch on iInjured, a third clip];
        # the switch picks clip A (0) or B (1); and a blend on TweenEntryDirection nested in a machine
        tree = {"type": "blendtree", "nodes": [
            {"kind": "blend", "variable": "VerticalDirection", "range": (-1.0, 1.0), "inputs": ["input0", "input1"],
             "curves": [[(0.0, 1.0), (1.0, 0.0)], [(0.0, 0.0), (1.0, 1.0)]]},
            {"kind": "switch", "variable": "iInjured", "variable_type": "Variable", "inputs": ["Default", "Injured"]},
            {"kind": "anim", "tag": "A"}, {"kind": "anim", "tag": "B"}, {"kind": "anim", "tag": "C"}],
            "links": [(1, 0, {"data": True, "input": 0}), (2, 1, {"data": True, "input": 0}),
                      (3, 1, {"data": True, "input": 1}), (4, 0, {"data": True, "input": 1})]}
        root_frozen = {"type": "blendtree", "nodes": [
            {"kind": "blend", "variable": "TweenEntryDirection", "range": (-180.0, 180.0),
             "inputs": ["input0", "input1", "input2"],
             "curves": [[(0.0, 1.0), (0.5, 0.0)], [(0.0, 0.0), (0.5, 1.0), (1.0, 0.0)], [(0.5, 0.0), (1.0, 1.0)]]},
            {"kind": "anim", "tag": "Left"}, {"kind": "anim", "tag": "Front"}, {"kind": "anim", "tag": "Right"}],
            "links": [(1, 0, {"data": True, "input": 0}), (2, 0, {"data": True, "input": 1}),
                      (3, 0, {"data": True, "input": 2})]}
        g = {"nodes": [{"kind": "blendtree", "name": "Flap", "graph": tree},
                       {"kind": "blendtree", "name": "Enter", "graph": root_frozen},
                       {"kind": "anim", "tag": "Ground"}],
             "links": [(0, 1, {"event": "go", "condition": "", "blend": 0.2}),
                       (0, 2, {"event": "land", "condition": "iCombat = 1", "blend": 0.2}),
                       (1, 2, {"event": "land", "condition": "iCombat = 0", "blend": 0.2}),
                       (2, 0, {"event": "up", "condition": "Speed !greaterthan! 2 !ampersand! iCombat = 0",
                               "blend": 0.2})]}
        declared = T.declared_variables(b"<root><table><entry><name0>VerticalDirection</name0><name1>Float</name1>"
                                        b"</entry><entry><name0>Speed</name0><name1>Float</name1></entry>"
                                        b"</table></root>")
        self.assertEqual(declared, {"verticaldirection", "speed"})
        held = T.freeze_undeclared(g, declared, {"iInjured": 0, "TweenEntryDirection": 0.0, "iCombat": 0})
        self.assertEqual(held, {"iInjured": 1, "TweenEntryDirection": 1, "iCombat": 3})
        # the switch is gone, clip A feeds the blend's input 0; clip B is dropped
        self.assertEqual([n.get("tag") or n["kind"] for n in tree["nodes"]], ["blend", "A", "C"])
        self.assertEqual(sorted((f, t, p["input"]) for f, t, p in tree["links"]), [(1, 0, 0), (2, 0, 1)])
        # a held blend at node 0: its pick (Front, weight 1 at 0 degrees) becomes the whole tree
        self.assertEqual(root_frozen["nodes"], [{"kind": "anim", "tag": "Front"}])
        self.assertEqual(root_frozen["links"], [])
        # conditions: "iCombat = 1" can never hold (dropped), "iCombat = 0" always does (cleared), the AND keeps Speed
        self.assertEqual([(f, t, p["condition"]) for f, t, p in g["links"]],
                         [(0, 1, ""), (1, 2, ""), (2, 0, "Speed !greaterthan! 2")])
        agx_write.write(dict(tree, name="Data\\Meshes\\AnimTextData\\Tables\\Graphs\\T.agx"))   # still writable
        with self.assertRaises(ValueError):
            T.freeze_undeclared({"nodes": [{"kind": "anim", "tag": "X"}],
                                 "links": [(0, 0, {"event": "e", "condition": "iCombat + 1 = 2"})]}, declared, {})

    def test_states_carry_enter_and_exit_event_sheets(self):
        g = {"name": "X.agx", "nodes": [{"kind": "anim", "tag": "A", "enter_events": ["AttackStart"]},
                                        {"kind": "ref", "graph_ref": "Y"}], "links": [(0, 1, {})]}
        root = ET.fromstring(agx_write.write(g).decode())
        for node in root.findall("node"):
            heads = [[c.findtext("header") for c in sh.findall("column")] for sh in node.findall("property_sheet")]
            self.assertEqual(heads[-2:], [["", "Non Instanced", "Enter Events", "Payload"],
                                          ["", "Non Instanced", "Exit Events", "Payload"]])
        enter = root.findall("node")[0].findall("property_sheet")[-2]
        self.assertEqual([p.findtext("value") for p in enter.find("row").findall("prop")], ["", "False", "AttackStart", ""])
        tree = {"name": "T.agx", "type": "blendtree", "nodes": [{"kind": "anim", "tag": "Out"}], "links": []}
        self.assertNotIn("Enter Events</header>", agx_write.write(tree).decode().split("</node>")[0])

    def test_skyrim_state_events_and_state_tags(self):
        # Skyrim's state enter / exit events (hkbStateMachineEventPropertyArray) go onto the translated states
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)
        N = {
            1: node("hkbStateMachine", "Root", [10, 11], states=[10, 11], start_state=0, wildcard=None),
            10: node("hkbStateMachineStateInfo", "ST_Flight", [20], state_id=0, generator=20, transitions=None,
                     enter_events=30, exit_events=None),
            11: node("hkbStateMachineStateInfo", "ST_Bite", [21], state_id=1, generator=21, transitions=None,
                     enter_events=None, exit_events=31),
            20: node("hkbClipGenerator", "Fly", [], animation="Animations\\Fly.hkx"),
            21: node("hkbClipGenerator", "Bite", [], animation="Animations\\Bite.hkx"),
            30: node("hkbStateMachineEventPropertyArray", None, [], events=[{"event": 0, "payload": None}]),
            31: node("hkbStateMachineEventPropertyArray", None, [], events=[{"event": 1, "payload": None},
                                                                            {"event": 9, "payload": None}]),
        }
        b = {"nodes": N, "events": ["FlightCruising", "attackStop"], "variables": [], "root": 1}
        g, rep = T.translate(b, name="D.agx")
        fly, bite = g["nodes"]
        self.assertEqual((fly.get("enter_events"), fly.get("exit_events")), (["FlightCruising"], None))
        self.assertEqual((bite.get("enter_events"), bite.get("exit_events")), (None, ["attackStop"]))  # 9: no event
        self.assertEqual(rep["sent_events"], {"FlightCruising": 1, "attackStop": 1})
        self.assertEqual(rep["state_tags"], {})
        self.assertEqual(rep["state_names"], ["ST_Flight", "ST_Bite"])
        g, rep = T.translate(b, name="D.agx", state_tags=True)
        fly, bite = g["nodes"]
        self.assertEqual((fly["enter_events"], bite["enter_events"]), (["S2SSt0", "FlightCruising"], ["S2SSt1"]))
        self.assertEqual(rep["state_tags"], {"S2SSt0": "ST_Flight", "S2SSt1": "ST_Bite"})
        root = ET.fromstring(agx_write.write(g).decode())
        enter = root.findall("node")[0].findall("property_sheet")[-2]
        self.assertEqual([r.findall("prop")[2].findtext("value") for r in enter.findall("row")],
                         ["S2SSt0", "FlightCruising"])
    def test_airborne_states_disable_foot_ik(self):
        # a state entered with one of Skyrim's flight-state events is airborne, and so are the states nested in it until
        # one reports the flyer landed: they get "Disable Foot IK" (Starfield holds an actor's height while foot IK
        # is on); ground states keep foot IK
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)

        def ev(i):
            return node("hkbStateMachineEventPropertyArray", None, [], events=[{"event": i, "payload": None}])
        N = {
            1: node("hkbStateMachine", "Root", [10, 11], states=[10, 11], start_state=0, wildcard=None),
            10: node("hkbStateMachineStateInfo", "ST_Ground", [20], state_id=0, generator=20, transitions=None,
                     enter_events=None, exit_events=None),
            11: node("hkbStateMachineStateInfo", "ST_Flight", [2], state_id=1, generator=2, transitions=None,
                     enter_events=30, exit_events=None),
            2: node("hkbStateMachine", "Flight", [12, 13], states=[12, 13], start_state=0, wildcard=None),
            12: node("hkbStateMachineStateInfo", "ST_Hover", [21], state_id=0, generator=21, transitions=None,
                     enter_events=31, exit_events=None),
            13: node("hkbStateMachineStateInfo", "ST_Touchdown", [22], state_id=1, generator=22, transitions=None,
                     enter_events=32, exit_events=None),
            20: node("hkbClipGenerator", "Idle", [], animation="Animations\\Idle.hkx"),
            21: node("hkbClipGenerator", "Hover", [], animation="Animations\\Hover.hkx"),
            22: node("hkbClipGenerator", "Land", [], animation="Animations\\Land.hkx"),
            30: ev(0), 31: ev(1), 32: ev(2),
        }
        b = {"nodes": N, "events": ["FlightCruising", "FlightHovering", "FlightLanded"], "variables": [], "root": 1}
        g, rep = T.translate(b, name="D.agx")
        ground, flight = g["nodes"]
        hover, touchdown = flight["graph"]["nodes"]
        self.assertNotIn("flags", ground)
        self.assertEqual((flight["flags"], hover["flags"]), (["Disable Foot IK"], ["Disable Foot IK"]))
        self.assertNotIn("flags", touchdown)                 # FlightLanded: back on the ground, foot IK on
        self.assertEqual(rep["no_foot_ik_states"], 2)
        root = ET.fromstring(agx_write.write(g).decode())
        self.assertEqual([f.text for f in root.findall("node")[1].find("flags")], ["Disable Foot IK"])
        self.assertIsNone(root.findall("node")[0].find("flags"))

    def test_skyrim_animation_driven_states_get_the_flag(self):
        # Skyrim's ST_Land wraps its machine in a modifier generator whose BSIsActiveModifier sets bAnimationDriven while
        # it runs: it and the states inside get "Animation Driven"; a state machine whose isActive is bound to
        # bAllowRotation gets "Allow Rotation"; other states get neither (run 64: the landing touched down 23.5 m up)
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)

        def st(o, name, sid, gen):
            return node("hkbStateMachineStateInfo", name, [gen], state_id=sid, generator=gen, transitions=None,
                        enter_events=None, exit_events=None)
        N = {
            1: node("hkbStateMachine", "Root", [10, 11, 14], states=[10, 11, 14], start_state=0, wildcard=None),
            10: st(10, "ST_Ground", 0, 20),
            11: st(11, "ST_Land", 1, 40),
            14: st(14, "ST_Hover", 2, 3),
            40: node("hkbModifierGenerator", "MG_Land", [41, 2]),
            41: node("hkbModifierList", "ML_Land", [42]),
            42: node("BSIsActiveModifier", "BSIsActiveModifier_bAnimationDriven", [],
                     bindings=[{"member": "bIsActive0", "variable": 0, "kind": "variable"}]),
            2: node("hkbStateMachine", "Land", [12, 13], states=[12, 13], start_state=0, wildcard=None),
            12: st(12, "ST_Approach", 0, 21),
            13: st(13, "ST_TouchDown", 1, 22),
            3: node("hkbStateMachine", "Hover", [15], states=[15], start_state=0, wildcard=None,
                    bindings=[{"member": "isActive", "variable": 1, "kind": "variable"}]),
            15: st(15, "ST_HoverIdle", 0, 23),
            20: node("hkbClipGenerator", "Idle", [], animation="Animations\\Idle.hkx"),
            21: node("hkbClipGenerator", "Approach", [], animation="Animations\\Approach.hkx"),
            22: node("hkbClipGenerator", "TouchDown", [], animation="Animations\\TouchDown.hkx"),
            23: node("hkbClipGenerator", "HoverIdle", [], animation="Animations\\HoverIdle.hkx"),
        }
        b = {"nodes": N, "events": [], "variables": ["bAnimationDriven", "bAllowRotation"], "root": 1}
        g, rep = T.translate(b, name="D.agx")
        ground, land, hover = g["nodes"]
        self.assertNotIn("flags", ground)
        # the modifier generator and the state both reach Land, so it is a shared graph (its own file, as the dragon's
        # MT_Land_State_Behavior): its states get the flag through the reference
        self.assertEqual(land["kind"], "ref")
        inner = rep["extra_graphs"][land["graph_ref"]]["nodes"]
        self.assertEqual([n.get("flags") for n in [land] + inner], [["Animation Driven"]] * 3)
        self.assertEqual([n.get("flags") for n in [hover] + hover["graph"]["nodes"]], [["Allow Rotation"]] * 2)
        self.assertEqual(rep["skyrim_flag_states"], {"Animation Driven": 3, "Allow Rotation": 2})
        self.assertFalse(any("skyrim_flags" in n for n in [ground, land, hover] + inner))
        root = ET.fromstring(agx_write.write(g).decode())
        self.assertEqual([f.text for f in root.findall("node")[1].find("flags")], ["Animation Driven"])

    def test_states_that_take_a_cast_get_no_blocking_flags(self):
        # Starfield's AI starts no cast while an active node is Animation Driven or Allow Rotation (FUN_1418e46e0).
        # All three states here are driven in Skyrim. ST_Hover's machine takes shoutStart from ST_HoverIdle: ST_Hover and
        # ST_HoverIdle lose the flag (run 80: no breath while hovering) but ST_HoverEnter, the glide to the hover point,
        # and ST_HoverShout keep it. In ST_Ground the cast is taken deeper, by ST_GroundIdle's neck machine (a wildcard
        # into ST_NeckShout, so from ST_NeckIdle): ST_Ground, ST_GroundIdle and ST_NeckIdle lose it, ST_Bite and
        # ST_NeckShout keep it. ST_Land takes no cast.
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)

        def st(name, sid, gen, trans=None):
            return node("hkbStateMachineStateInfo", name, [gen], state_id=sid, generator=gen, transitions=trans,
                        enter_events=None, exit_events=None)

        def driven(name, gen, mods):
            return {gen: node("hkbModifierGenerator", "MG_" + name, [mods, gen + 1]),
                    mods: node("hkbModifierList", "ML_" + name, [mods + 1]),
                    mods + 1: node("BSIsActiveModifier", "BSIsActiveModifier_bAnimationDriven", [],
                                   bindings=[{"member": "bIsActive0", "variable": 0, "kind": "variable"}])}
        N = {
            1: node("hkbStateMachine", "Root", [10, 11, 12], states=[10, 11, 12], start_state=0, wildcard=None),
            10: st("ST_Hover", 0, 100),
            11: st("ST_Ground", 1, 200),
            12: st("ST_Land", 2, 300),
            101: node("hkbStateMachine", "Hover", [13, 14, 9], states=[13, 14, 9], start_state=2, wildcard=None),
            9: st("ST_HoverEnter", 2, 26),
            13: st("ST_HoverIdle", 0, 20, trans=50),
            14: st("ST_HoverShout", 1, 21),
            50: node("hkbStateMachineTransitionInfoArray", None, [], transitions=[{"event": 0, "to_state": 1}]),
            201: node("hkbStateMachine", "Ground", [15, 16], states=[15, 16], start_state=0, wildcard=None),
            15: st("ST_GroundIdle", 0, 3),
            16: st("ST_Bite", 1, 22),
            3: node("hkbStateMachine", "Neck", [17, 18], states=[17, 18], start_state=0, wildcard=51),
            17: st("ST_NeckIdle", 0, 23),
            18: st("ST_NeckShout", 1, 24),
            51: node("hkbStateMachineTransitionInfoArray", None, [], transitions=[{"event": 0, "to_state": 1}]),
            301: node("hkbStateMachine", "Land", [19], states=[19], start_state=0, wildcard=None),
            19: st("ST_TouchDown", 0, 25),
        }
        N.update(driven("Hover", 100, 102))
        N.update(driven("Ground", 200, 202))
        N.update(driven("Land", 300, 302))
        for i, clip in zip(range(20, 27), ["HoverIdle", "HoverShout", "Bite", "NeckIdle", "NeckShout", "TouchDown",
                                           "HoverEnter"]):
            N[i] = node("hkbClipGenerator", clip, [], animation=f"Animations\\{clip}.hkx")
        b = {"nodes": N, "events": ["shoutStart"], "variables": ["bAnimationDriven"], "root": 1}
        g, rep = T.translate(b, name="D.agx")

        def driven_flag(n):
            return "Animation Driven" in n.get("flags", [])

        def graph(n):
            return n["graph"] if n["kind"] == "sm" else rep["extra_graphs"][n["graph_ref"]]
        hover, ground, land = g["nodes"]
        self.assertFalse(driven_flag(hover))
        by_name = {n.get("tag") or n.get("name"): n for n in graph(hover)["nodes"]}
        self.assertEqual({k: driven_flag(v) for k, v in by_name.items()},
                         {"HoverEnter": True, "HoverIdle": False, "HoverShout": True})
        self.assertFalse(driven_flag(ground))
        idle, bite = graph(ground)["nodes"]
        self.assertFalse(driven_flag(idle))
        self.assertTrue(driven_flag(bite))
        self.assertEqual([driven_flag(n) for n in graph(idle)["nodes"]], [False, True])
        self.assertTrue(driven_flag(land))
        self.assertEqual([driven_flag(n) for n in graph(land)["nodes"]], [True])
        self.assertEqual(rep["skyrim_flag_states"]["cast kept clear"], 5)
        self.assertFalse(any("cast_sources" in x for x in [graph(hover), graph(ground), graph(idle)]))
        self.assertFalse(any("takes_cast" in n for n in [hover, ground, land, idle, bite]))

    def test_take_off_and_landing_states_are_animation_driven(self):
        # Skyrim's take-off states announce FlightTakeOff and set no bAnimationDriven; Skyrim's engine still moves the
        # dragon by the clip, so they and the states inside get "Animation Driven" (run 66: 5 s still in fly state 1);
        # a state announcing another flight event (FlightCruising) gets nothing from this rule
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)

        def st(name, sid, gen, enter=None):
            return node("hkbStateMachineStateInfo", name, [gen], state_id=sid, generator=gen, transitions=None,
                        enter_events=enter, exit_events=None)
        N = {
            1: node("hkbStateMachine", "Root", [10, 11, 12], states=[10, 11, 12], start_state=0, wildcard=None),
            10: st("ST_Ground", 0, 20),
            11: st("ST_TakeOff_Air", 1, 2, enter=30),
            12: st("ST_Flight", 2, 22, enter=31),
            2: node("hkbStateMachine", "TakeOffAir", [13], states=[13], start_state=0, wildcard=None),
            13: st("ST_Climb", 0, 21),
            20: node("hkbClipGenerator", "Idle", [], animation="Animations\\Idle.hkx"),
            21: node("hkbClipGenerator", "Climb", [], animation="Animations\\TakeOff.hkx"),
            22: node("hkbClipGenerator", "Flap", [], animation="Animations\\Flap.hkx"),
            30: node("hkbStateMachineEventPropertyArray", None, [], events=[{"event": 0, "payload": None}]),
            31: node("hkbStateMachineEventPropertyArray", None, [], events=[{"event": 1, "payload": None}]),
        }
        b = {"nodes": N, "events": ["FlightTakeOff", "FlightCruising"], "variables": [], "root": 1}
        g, rep = T.translate(b, name="D.agx")
        ground, take_off, flight = g["nodes"]
        self.assertNotIn("Animation Driven", ground.get("flags", []))
        self.assertNotIn("Animation Driven", flight.get("flags", []))
        self.assertIn("Animation Driven", take_off["flags"])
        self.assertIn("Animation Driven", take_off["graph"]["nodes"][0]["flags"])
        self.assertEqual(rep["skyrim_flag_states"], {"Animation Driven": 2})

    def test_shared_graph_used_only_in_flight_disables_foot_ik(self):
        # a machine used by two airborne states becomes its own file (NT_GRAPH_REF): its states are airborne too
        def node(c, name=None, children=(), **kw):
            return dict({"class": c, "name": name, "children": list(children)}, **kw)
        ev = node("hkbStateMachineEventPropertyArray", None, [], events=[{"event": 0, "payload": None}])
        N = {
            1: node("hkbStateMachine", "Root", [10, 11, 12], states=[10, 11, 12], start_state=0, wildcard=None),
            10: node("hkbStateMachineStateInfo", "ST_Ground", [20], state_id=0, generator=20, transitions=None,
                     enter_events=None, exit_events=None),
            11: node("hkbStateMachineStateInfo", "ST_Cruise", [2], state_id=1, generator=2, transitions=None,
                     enter_events=30, exit_events=None),
            12: node("hkbStateMachineStateInfo", "ST_Glide", [2], state_id=2, generator=2, transitions=None,
                     enter_events=30, exit_events=None),
            2: node("hkbStateMachine", "Wings", [13], states=[13], start_state=0, wildcard=None),
            13: node("hkbStateMachineStateInfo", "ST_Flap", [21], state_id=0, generator=21, transitions=None,
                     enter_events=None, exit_events=None),
            20: node("hkbClipGenerator", "Idle", [], animation="Animations\\Idle.hkx"),
            21: node("hkbClipGenerator", "Flap", [], animation="Animations\\Flap.hkx"),
            30: ev,
        }
        b = {"nodes": N, "events": ["FlightCruising"], "variables": [], "root": 1}
        g, rep = T.translate(b, name="D.agx")
        (sub,) = rep["extra_graphs"].values()
        self.assertEqual(g["nodes"][1]["kind"], "ref")
        self.assertEqual(sub["nodes"][0]["flags"], ["Disable Foot IK"])
        self.assertNotIn("flags", g["nodes"][0])
        self.assertEqual(rep["no_foot_ik_states"], 3)

    def test_one_link_per_input(self):
        # three states, each reachable from the other two: each incoming transition gets its own input (shipped
        # graphs never hold two links in one input; in game only the first of ours worked)
        g = {"name": "X.agx", "nodes": [{"kind": "ref", "graph_ref": n} for n in ("Flap", "Feather", "Glide")],
             "links": [(a, b, {"event": ("Flap", "Feather", "Glide")[b]}) for a in range(3) for b in range(3) if a != b]}
        root = ET.fromstring(agx_write.write(g).decode())
        for i, node in enumerate(root.findall("node")):
            inputs = node.findall("input")
            self.assertEqual([len(x.findall("link")) for x in inputs], [1, 1])
            self.assertEqual([x.findtext("idx") for x in inputs], ["0", "1"])
            srcs = sorted(int(x.find("link").findtext("node")) - 1 for x in inputs)
            self.assertEqual(srcs, [k for k in range(3) if k != i])

    def test_variables_read(self):
        g = {"nodes": [{"kind": "blendtree", "graph": {"type": "blendtree", "nodes": [{"kind": "blend", "variable": "Speed"}],
                                                       "links": []}}, {"kind": "anim", "tag": "A"}],
             "links": [(0, 1, {"event": "", "condition": "IsFlapping = 1 !ampersand! iState !greaterthan! 2"})]}
        self.assertEqual(T.variables_read(g), {"Speed", "IsFlapping", "iState"})


if __name__ == "__main__":
    unittest.main()
