"""scripts/magic/cast_pack.py on a synthetic MeleeActions-like graph and CastTarget-like descriptor (no game files)."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "magic"))
from fo4sf import af_writer, agx_edit, agx_write  # noqa: E402
import cast_pack as C  # noqa: E402

CAST_AFX = (b"<root>\r\n\t<is_state>0</is_state>\r\n\t<tag>S2S_MRh_Release</tag>\r\n"
            b"\t<filename>S2S_MRh_Release.af</filename>\r\n\t<rampout>7</rampout>\r\n\t<events>\r\n"
            b"\t\t<event><frame>4</frame><name>SpellFireLeftHand</name><payload></payload></event>\r\n\t</events>\r\n"
            b"\t<variables>\r\n\t\t<variable><name>bLeftHandCasting</name><start>0</start><end>25</end></variable>\r\n"
            b"\t\t<variable><name>bWeaponLeftToLAnimObject</name><start>0</start><end>16</end></variable>\r\n"
            b"\t</variables>\r\n</root>")


def event_sheet(kind, names):
    sh = ET.Element("property_sheet")
    ET.SubElement(sh, "num_columns").text = "4"
    for head in ("", kind, "", ""):
        col = ET.SubElement(sh, "column")
        ET.SubElement(col, "header").text = head
        ET.SubElement(col, "types").text = "2"
    for n in names:
        row = ET.SubElement(sh, "row")
        for t, v in (("2", ""), ("3", "True"), ("2", n), ("2", "")):
            p = ET.SubElement(row, "prop")
            ET.SubElement(p, "type").text = t
            ET.SubElement(p, "value").text = v
    return sh


def actions_graph() -> bytes:
    idle = {"nodes": [{"kind": "empty"}], "links": []}
    g = {"name": "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\MeleeActions.agx", "default": 2,
         "nodes": [{"kind": "anim", "tag": "CastSelf"},
                   {"kind": "anim", "tag": "CastTarget", "props": {"Sync System": "SyncCastPower"}},
                   {"kind": "sm", "name": "IdleTimer", "graph": idle}],
         "links": [(0, 0, {"event": "CastSelfStart", "blend": 0}), (1, 1, {"event": "CastTargetStart", "blend": 0}),
                   (0, 2, {"blend": 0.3}), (1, 2, {"blend": 0.3})]}
    raw = agx_write.write(g)
    root = agx_edit.load(raw)
    m = agx_edit.machine(root)
    node = m.findall("node")[1]
    node.append(event_sheet("Enter Events", ["BeginCastLeft"]))
    node.append(event_sheet("Exit Events", ["CastEnd"]))
    for f in ("Block POV Switch", "Is Attack Not Ready", "Should Pivot to Camera"):     # vanilla CastTarget's flags
        agx_edit.add_flag(node, f)
    return agx_edit.dump(root, raw)


def fp_actions_graph() -> bytes:
    """1stPerson_MeleeActions-like: an empty Animation "None" is the idle every action ends in (verified 2026-12-10 on
    the vanilla file: CastTarget -> None event-less, None -> None on ActionInterrupt)."""
    g = {"name": "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\1stPerson_MeleeActions.agx", "default": 0,
         "nodes": [{"kind": "anim", "tag": "None"},
                   {"kind": "anim", "tag": "CastTarget", "props": {"Sync System": "SyncCastPower"}},
                   {"kind": "anim", "tag": "CastSelf", "props": {"Sync System": "SyncCastPower"}}],
         "links": [(1, 1, {"event": "CastTargetStart", "blend": 0}), (2, 2, {"event": "CastSelfStart", "blend": 0}),
                   (1, 0, {"blend": 0.3}), (2, 0, {"blend": 0.3}), (0, 0, {"event": "ActionInterrupt"})]}
    raw = agx_write.write(g)
    root = agx_edit.load(raw)
    node = agx_edit.machine(root).findall("node")[1]
    node.append(event_sheet("Enter Events", ["BeginCastLeft"]))
    node.append(event_sheet("Exit Events", ["CastEnd"]))
    return agx_edit.dump(root, raw)


def write_clips(clips, clip_dir, frames=(131, 101, 116, 26, 201)):
    src = os.path.join(clips, *clip_dir)
    os.makedirs(src)
    rows = []
    for s, n in zip(C.STATES, frames):
        t = C.tag("Right", s)
        with open(os.path.join(src, t + ".af"), "wb") as fh:
            fh.write(b"AF")
        with open(os.path.join(src, t + ".afx"), "wb") as fh:
            fh.write(CAST_AFX.replace(b"S2S_MRh_Release", t.encode()))
        rows.append({"frames": n, "replaces": "/".join(clip_dir) + f"/{t}.af"})
    import json
    with open(os.path.join(clips, "report.json"), "w") as fh:
        json.dump(rows, fh)


def flags(node):
    return [f.text for f in node.iter("flag")]


class CastPackTests(unittest.TestCase):
    def test_graph_states_and_links(self):
        data, rep = C.build_graph(actions_graph())
        g = agx_edit.machine(agx_edit.load(data))
        nodes = g.findall("node")
        st = rep["hands"]["Right"]["states"]
        self.assertEqual(len(nodes), 3 + 5)
        idx = {k: v["index"] for k, v in st.items()}
        t = agx_edit.transitions(g)
        for name, ev in (("Charge", "S2S_CastRightCharge"), ("Ready", "S2S_CastRightReady"),
                         ("Release", "S2S_CastRightRelease")):
            self.assertIn((idx[name], idx[name], ev, ""), t)             # any state -> the move on our event
        self.assertIn((idx["Charge"], idx["ChargeLoop"], "", ""), t)     # precharge runs into the charge loop
        self.assertIn((idx["Release"], idx["Idle"], "", ""), t)          # release clip ends -> the ready stance
        self.assertIn((idx["Idle"], idx["Idle"], "S2S_CastRightStop", ""), t)     # stop -> the stance from anywhere
        self.assertFalse(any(d == 2 and e == "S2S_CastRightStop" for _s, d, e, _c in t))
        self.assertFalse(any(s == idx["Release"] and d == 2 for s, d, _e, _c in t))  # no longer to IdleTimer
        for loop in ("Ready", "ChargeLoop", "Idle"):                     # the loops and the stance stay
            self.assertFalse(any(s == idx[loop] and not e for s, _d, e, _c in t))
        self.assertEqual(flags(nodes[idx["Idle"]]), [])                  # no pivot to camera, attacks allowed
        self.assertIn("Should Pivot to Camera", flags(nodes[idx["Release"]]))   # a cast under way keeps them
        for name, i in idx.items():
            rows = agx_edit._rows(nodes[i])
            self.assertEqual(rows["TagName"], C.tag("Right", name))
            self.assertEqual(rows.get("Sync System", ""), "")
            values = [v.text for v in nodes[i].iter("value")]
            self.assertNotIn("BeginCastLeft", values)
            self.assertEqual("CastEnd" in values, name == "Release")
        tpl = [v.text for v in nodes[1].iter("value")]                    # vanilla CastTarget untouched
        self.assertIn("BeginCastLeft", tpl)
        self.assertEqual(agx_edit._rows(nodes[1])["Sync System"], "SyncCastPower")
        with self.assertRaises(agx_edit.AgxEditError):                    # applying twice is refused
            C.build_graph(data)

    def test_first_person_graph_ends_in_none(self):
        """1stPerson_MeleeActions: the same five states, leaving to its "None" idle state on the same links."""
        data, rep = C.build_graph(fp_actions_graph(), idle_state=C.FP_IDLE)
        g = agx_edit.machine(agx_edit.load(data))
        self.assertEqual(len(g.findall("node")), 3 + 5)
        idx = {k: v["index"] for k, v in rep["hands"]["Right"]["states"].items()}
        t = agx_edit.transitions(g)
        self.assertIn((idx["Charge"], idx["Charge"], "S2S_CastRightCharge", ""), t)
        self.assertIn((idx["Release"], idx["Idle"], "", ""), t)
        self.assertIn((idx["Idle"], idx["Idle"], "S2S_CastRightStop", ""), t)
        self.assertFalse(any(s in idx.values() and d == 0 for s, d, _e, _c in t))     # none back to "None"
        with self.assertRaises(agx_edit.AgxEditError):                    # the 3rd-person idle is not there
            C.build_graph(fp_actions_graph())

    def test_both_hands(self):
        data, rep = C.build_graph(actions_graph(), hands=("Right", "Left"))
        self.assertEqual(len(agx_edit.machine(agx_edit.load(data)).findall("node")), 3 + 10)
        self.assertEqual(rep["hands"]["Left"]["states"]["Idle"]["tag"], "S2S_MLh_Idle")
        self.assertEqual(rep["hands"]["Left"]["states"]["Release"]["tag"], "S2S_MLh_Release")

    def test_descriptor(self):
        rel = C.hand_descriptor(CAST_AFX, "Right", 25, release=True)
        self.assertEqual(af_writer.event_frame(rel, "SpellFireRightHand"), C.RELEASE_FIRE_FRAME)
        self.assertIsNone(af_writer.event_frame(rel, "SpellFireLeftHand"))
        self.assertNotIn(b"bLeftHandCasting", rel)
        self.assertNotIn(b"bWeaponLeftToLAnimObject", rel)
        self.assertIn(b"<name>bRightHandCasting</name><start>0</start><end>25</end>", rel)
        self.assertIn(b"<tag>S2S_MRh_Release</tag>", rel)
        loop = C.hand_descriptor(CAST_AFX, "Right", 115, release=False)
        self.assertNotIn(b"SpellFire", loop)                              # charge / ready clips never fire
        self.assertNotIn(b"<events>", loop)
        self.assertIn(b"<end>115</end>", loop)
        stance = C.hand_descriptor(CAST_AFX, "Right", 200, release=False, casting=False)
        self.assertNotIn(b"HandCasting", stance)                          # the ready stance is not a cast
        self.assertNotIn(b"<variables>", stance)
        ET.fromstring(stance.decode("utf-8"))
        self.assertNotIn(b"SpellFire", stance)
        short = C.hand_descriptor(CAST_AFX, "Left", 3, release=True)
        self.assertEqual(af_writer.event_frame(short, "SpellFireLeftHand"), 3)    # never past the last frame
        ET.fromstring(rel.decode("utf-8"))

    def test_fragment(self):
        files = C.fragment_files(("Right",))
        root = "meshes/animtextdata/fragments/S2SMagic/"
        clips = files[root + "animations.txt"].decode().split("\r\n")
        self.assertIn("Meshes\\actors\\human\\animations\\melee\\unarmed\\player\\S2S_MRh_Release.af", clips)
        self.assertEqual(len([c for c in clips if c]), 10)
        tags = ET.fromstring(files[root + "tables/anim_actions.xtbl"])
        self.assertEqual([e.findtext("name") for e in tags.iter("entry")],
                         [C.tag("Right", s) for s in C.STATES])
        evs = ET.fromstring(files[root + "tables/anim_events.xtbl"])
        rows = [(e.findtext("name0"), e.findtext("name1"), e.findtext("name2")) for e in evs.iter("entry")]
        self.assertEqual(rows, [(e, "Graph Event", "True") for e in C.hand_events("Right")])

    def test_fragment_first_person(self):
        files = C.fragment_files(("Right",), first_person=True)
        clips = files["meshes/animtextdata/fragments/S2SMagic/animations.txt"].decode().split("\r\n")
        self.assertIn("Meshes\\actors\\human\\_1stperson\\animations\\melee\\unarmed\\S2S_MRh_Release.afx", clips)
        self.assertIn("Meshes\\actors\\human\\animations\\melee\\unarmed\\player\\S2S_MRh_Release.af", clips)
        self.assertEqual(len([c for c in clips if c]), 20)
        tags = ET.fromstring(files["meshes/animtextdata/fragments/S2SMagic/tables/anim_actions.xtbl"])
        self.assertEqual(len(list(tags.iter("entry"))), 5)                # tags once, both views share them

    def test_convert_first_person(self):
        import types
        seen = []
        real = C.subprocess.run
        C.subprocess.run = lambda cmd, check: seen.append(cmd)
        try:
            C.convert(types.SimpleNamespace(calumi="c.dll", skyrim_data="sky", starfield_data="sf"), ("Right",), "out",
                      "first")
        finally:
            C.subprocess.run = real
        cmd = seen[0]
        self.assertIn("--first-person", cmd)
        self.assertNotIn("--upright-body", cmd)
        reps = [cmd[i + 1] for i, x in enumerate(cmd) if x == "--replace"]
        self.assertEqual(reps[3], "meshes\\actors\\character\\_1stperson\\animations\\mrh_release.hkx::"
                         + C.FP_VANILLA_AFX + "::S2S_MRh_Release")

    def test_convert_asks_for_upright_body(self):
        import types
        seen = []
        real = C.subprocess.run
        C.subprocess.run = lambda cmd, check: seen.append(cmd)
        try:
            C.convert(types.SimpleNamespace(calumi="c.dll", skyrim_data="sky", starfield_data="sf"), ("Right",), "out")
        finally:
            C.subprocess.run = real
        cmd = seen[0]
        self.assertIn("--upright-body", cmd)
        self.assertIn("--no-root-motion", cmd)
        reps = [cmd[i + 1] for i, x in enumerate(cmd) if x == "--replace"]
        self.assertEqual(len(reps), 5)
        self.assertTrue(reps[3].endswith("mrh_release.hkx::" + C.VANILLA_AFX + "::S2S_MRh_Release"))
        self.assertTrue(reps[4].endswith("mrh_idle.hkx::" + C.VANILLA_AFX + "::S2S_MRh_Idle"))

    def test_main_from_clips(self):
        with tempfile.TemporaryDirectory() as tmp:
            clips = os.path.join(tmp, "clips")
            src = os.path.join(clips, *C.CLIP_DIR)
            os.makedirs(src)
            rows = []
            for s, n in zip(C.STATES, (131, 101, 116, 26, 201)):
                t = C.tag("Right", s)
                with open(os.path.join(src, t + ".af"), "wb") as fh:
                    fh.write(b"AF")
                with open(os.path.join(src, t + ".afx"), "wb") as fh:
                    fh.write(CAST_AFX.replace(b"S2S_MRh_Release", t.encode()))
                rows.append({"frames": n, "replaces": f"meshes/actors/human/animations/melee/unarmed/player/{t}.af"})
            import json
            with open(os.path.join(clips, "report.json"), "w") as fh:
                json.dump(rows, fh)
            graph = os.path.join(tmp, "meleeactions.agx")
            with open(graph, "wb") as fh:
                fh.write(actions_graph())
            out = os.path.join(tmp, "pack")
            self.assertEqual(C.main(["--clips", clips, "--graph", graph, "--out", out]), 0)
            dst = os.path.join(out, *C.CLIP_DIR)
            with open(os.path.join(dst, "S2S_MRh_ReadyLoop.afx"), "rb") as fh:
                ready = fh.read()
            self.assertIn(b"<end>115</end>", ready)
            self.assertNotIn(b"SpellFire", ready)
            with open(os.path.join(dst, "S2S_MRh_Idle.afx"), "rb") as fh:
                self.assertNotIn(b"bRightHandCasting", fh.read())
            self.assertTrue(os.path.exists(os.path.join(out, *C.GRAPH_REL)))
            self.assertTrue(os.path.exists(os.path.join(out, "meshes", "animtextdata", "fragments", "S2SMagic",
                                                        "tables", "anim_events.xtbl")))

    def test_main_first_person(self):
        with tempfile.TemporaryDirectory() as tmp:
            clips, fp_clips = os.path.join(tmp, "clips"), os.path.join(tmp, "fp_clips")
            write_clips(clips, C.CLIP_DIR)
            # hkx_to_af writes the 1st-person clips beside their template, casttarget.afx (common), not FP_CLIP_DIR
            fp_src = tuple(C.FP_VANILLA_AFX.split("\\")[:-1])
            self.assertNotEqual(fp_src, C.FP_CLIP_DIR)
            write_clips(fp_clips, fp_src, frames=(121, 61, 116, 26, 121))
            graph, fp_graph = os.path.join(tmp, "meleeactions.agx"), os.path.join(tmp, "fp.agx")
            with open(graph, "wb") as fh:
                fh.write(actions_graph())
            with open(fp_graph, "wb") as fh:
                fh.write(fp_actions_graph())
            out = os.path.join(tmp, "pack")
            self.assertEqual(C.main(["--clips", clips, "--graph", graph, "--fp-clips", fp_clips, "--fp-graph",
                                     fp_graph, "--first-person", "--out", out]), 0)
            with open(os.path.join(out, *C.FP_CLIP_DIR, "S2S_MRh_Release.afx"), "rb") as fh:
                rel = fh.read()
            self.assertEqual(af_writer.event_frame(rel, "SpellFireRightHand"), C.RELEASE_FIRE_FRAME)
            with open(os.path.join(out, *C.FP_CLIP_DIR, "S2S_MRh_Idle.afx"), "rb") as fh:
                self.assertIn(b"<is_state>", fh.read())
            with open(os.path.join(out, *C.FP_GRAPH_REL), "rb") as fh:
                g = agx_edit.machine(agx_edit.load(fh.read()))
            self.assertEqual(len(g.findall("node")), 3 + 5)
            self.assertTrue(os.path.exists(os.path.join(out, *C.GRAPH_REL)))
            with open(os.path.join(out, "meshes", "animtextdata", "fragments", "S2SMagic", "animations.txt")) as fh:
                self.assertIn("_1stperson", fh.read())


if __name__ == "__main__":
    unittest.main()
