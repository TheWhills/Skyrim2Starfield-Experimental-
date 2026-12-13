"""fo4sf.flight_graph on a synthetic graph shaped like Creature_Flying: a forward clip nested in an embedded blend tree
beside a three-input lean blend and a three-input pitch blend, plus a mirrored copy of the forward clip."""
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import flight_graph as F, graph_fork as G  # noqa: E402

NL = "\r\n"
ROW = "\t\t<row>\r\n\t\t\t<prop> <type>2</type> <value>{}</value> </prop>\r\n\t\t\t<prop> <type>2</type> <value>{}</value> </prop>\r\n\t\t</row>\r\n"


def anim(tag, mirror="False"):
    return (f"<node>{NL}\t<node_type>NT_ANIMATION_NODE</node_type>{NL}\t<guid>g-{tag}-{mirror}</guid>{NL}"
            f"\t<property_sheet>{NL}" + ROW.format("TagName", tag) + ROW.format("Sync System", "SyncFootsteps")
            + ROW.format("Mirror", mirror) + f"\t</property_sheet>{NL}</node>{NL}")


def blend(name, var, inputs, targets):
    ins = "".join(f"\t<input> <name>{n}</name> <id>{i + 1}</id> <idx>{i}</idx>{NL}{NL}\t\t<link>{NL}"
                  f"\t\t\t<node>{t}</node> <output>0</output> <hidden>False</hidden>{NL}\t\t</link>{NL} </input>{NL}"
                  for i, (n, t) in enumerate(zip(inputs, targets)))
    return (f"<node>{NL}\t<node_type>NT_BLEND_NODE</node_type>{NL}\t<guid>g-{name}</guid>{NL}{ins}"
            f"\t<property_sheet>{NL}" + ROW.format("Name", name) + ROW.format("Variable Name", var)
            + f"\t</property_sheet>{NL}</node>{NL}")


INNER = (anim("Idle") + blend("Lean", "TurnDeltaSmoothed", ["TurnRight", "Idle", "TurnLeft"], [1, 1, 1])
         + blend("Up and Down", "VerticalDirection", ["DownFull", "Middle", "UpFull"], [1, 1, 1]) + anim("RunForward"))
GRAPH = ("<root>" + NL + "<Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\Creature_Flying.agx</Name>" + NL
         + G.embed_blend_tree("Pathing", INNER, "g-path", NL) + anim("RunForward", "True") + "</root>" + NL).encode()
SETS = [["DiveR", "Dive", "DiveL"], ["FlapR", "RunForward", "FlapL"], ["ClimbR", "Climb", "ClimbL"]]
SPEC = {"bank_blend": [0, 1], "pitch_blend": [0, 2], "flight": {"RunForward": SETS}}


class FlightGraphTests(unittest.TestCase):
    def test_node_at(self):
        self.assertIn("<value>Lean</value>", F.node_at(GRAPH, [0, 1]))
        self.assertIn("<value>True</value>", F.node_at(GRAPH, [1]))
        with self.assertRaisesRegex(ValueError, "no node 5"):
            F.node_at(GRAPH, [0, 5])

    def test_relinked(self):
        b = F.relinked(blend("B", "V", ["a", "b"], [1, 2]), [7, 9])
        self.assertEqual(re.findall(r"<node>(\d+)</node>", b), ["7", "9"])
        with self.assertRaisesRegex(ValueError, "2 links, 1 targets"):
            F.relinked(b, [1])

    def test_flight_graph(self):
        out, counts = F.flight_graph(GRAPH, "S2S_Dragon_Flying", SPEC)
        self.assertEqual(counts, {"RunForward": 1})                   # the mirrored copy is left alone
        text = out.decode()
        ET.fromstring(text)                                            # well-formed
        self.assertIn("Graphs\\S2S_Dragon_Flying.agx</Name>", text)
        self.assertIn(anim("RunForward", "True"), text)
        # the replaced node is still the 4th node of Pathing, now a blend tree; Pathing still has 4 nodes
        self.assertEqual(len(G.top_nodes(F.node_at(out, [0]).split("<graph>", 1)[1])), 4)
        tree = F.node_at(out, [0, 3])
        self.assertIn("<node_type>NT_BLEND_TREE_EMBEDDED</node_type>", tree)
        self.assertIn("<value>S2S_Flight_RunForward</value>", tree)
        inner = [F.node_at(out, [0, 3, k]) for k in range(13)]
        tags = [re.search(r"TagName</value> </prop>\s*<prop> <type>2</type> <value>([^<]*)", n) for n in inner]
        self.assertEqual([t.group(1) if t else None for t in tags],
                         ["DiveR", "Dive", "DiveL", None, "FlapR", "RunForward", "FlapL", None,
                          "ClimbR", "Climb", "ClimbL", None, None])
        for k, first in ((3, 1), (7, 5), (11, 9)):                     # bank blends: their three clips
            self.assertIn("<value>TurnDeltaSmoothed</value>", inner[k])
            self.assertEqual(re.findall(r"<node>(\d+)</node>", inner[k]), [str(first), str(first + 1), str(first + 2)])
        self.assertIn("<value>VerticalDirection</value>", inner[12])   # the pitch blend last: the tree's output
        self.assertEqual(re.findall(r"<node>(\d+)</node>", inner[12]), ["4", "8", "12"])
        self.assertIn("SyncFootsteps", inner[0])                       # the forward clip's own properties
        guids = re.findall(r"<guid>([^<]*)</guid>", tree)
        self.assertEqual(len(guids), len(set(guids)))
        self.assertEqual(F.flight_graph(GRAPH, "S2S_Dragon_Flying", SPEC)[0], out)   # byte-stable rebuild
        self.assertEqual(F.tags_of(SPEC), [t for s in SETS for t in s])

    def test_blends(self):
        # step 3b's form: one clip (here Idle) replaced by a blend of three, the turn blend copied; flight first
        spec = dict(SPEC, blends={"Idle": {"blend": [0, 1], "tags": ["TurnL", "Idle", "TurnR"]}})
        out, counts = F.flight_graph(GRAPH, "S2S_Dragon_Flying", spec)
        self.assertEqual(counts, {"RunForward": 1, "Idle": 1})
        ET.fromstring(out.decode())
        tree = F.node_at(out, [0, 0])
        self.assertIn("<value>S2S_Blend_Idle</value>", tree)
        inner = [F.node_at(out, [0, 0, k]) for k in range(4)]
        tags = [re.search(r"TagName</value> </prop>\s*<prop> <type>2</type> <value>([^<]*)", n) for n in inner]
        self.assertEqual([t.group(1) if t else None for t in tags], ["TurnL", "Idle", "TurnR", None])
        self.assertEqual(re.findall(r"<node>(\d+)</node>", inner[3]), ["1", "2", "3"])
        self.assertIn("<value>TurnDeltaSmoothed</value>", inner[3])
        flight_only = F.flight_graph(GRAPH, "S2S_Dragon_Flying", SPEC)[0]
        self.assertEqual(F.node_at(out, [0, 3]), F.node_at(flight_only, [0, 3]))  # the flight tree unchanged
        self.assertEqual(F.tags_of(spec), [t for s in SETS for t in s] + ["TurnL", "Idle", "TurnR"])
        only = {"blends": spec["blends"]}                               # blends alone need no bank / pitch paths
        self.assertEqual(F.flight_graph(GRAPH, "X", only)[1], {"Idle": 1})
        with self.assertRaisesRegex(ValueError, "in both"):
            F.flight_graph(GRAPH, "X", dict(spec, blends={"runforward": spec["blends"]["Idle"]}))
        with self.assertRaisesRegex(ValueError, "3 inputs, 2 tags"):
            F.flight_graph(GRAPH, "X", {"blends": {"Idle": {"blend": [0, 1], "tags": ["A", "B"]}}})

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "no unmirrored animation node plays Soar"):
            F.flight_graph(GRAPH, "X", dict(SPEC, flight={"Soar": SETS}))
        with self.assertRaisesRegex(ValueError, "2 sets given"):
            F.flight_graph(GRAPH, "X", dict(SPEC, flight={"RunForward": SETS[:2]}))
        with self.assertRaisesRegex(ValueError, "not 3"):                # an animation node is no bank blend
            F.flight_graph(GRAPH, "X", dict(SPEC, bank_blend=[0, 0]))


if __name__ == "__main__":
    unittest.main()
