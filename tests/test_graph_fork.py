"""fo4sf.graph_fork on a synthetic three-graph chain shaped like CritterRace's (root with a swap-graph list, a graph
ref, an animation node), and creature_race.set_graphs on the race's NAM6 / SGNM."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import creature_race, graph_fork as G, sfplugin  # noqa: E402

NAME = "<Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\{}.agx</Name>\r\n"
ROW = "\t\t<row>\r\n\t\t\t<prop> <type>2</type> <value>{}</value> </prop>\r\n\t\t\t<prop> <type>2</type> <value>{}</value> </prop>\r\n\t\t</row>\r\n"
GRAPHS = {
    "Critter_Root": ("<root>\r\n" + NAME.format("Critter_Root") + "<node><node_type>NT_SWAP_GRAPH</node_type>"
                     + ROW.format("", "Critter_NonStrafing.agx") + ROW.format("", "Critter_Strafing.agx")
                     + "</node></root>\r\n").encode(),
    "Critter_NonStrafing": ("<root>\r\n" + NAME.format("Critter_NonStrafing") + "<node><node_type>NT_GRAPH_REF</node_type>"
                            + ROW.format("Graph Ref", "Critter_NonStrafing_Pathing") + "</node>"
                            + ROW.format("Blend Tree Name", "Critter_NonStrafing") + "</root>\r\n").encode(),
    "Critter_NonStrafing_Pathing": ("<root>\r\n" + NAME.format("Critter_NonStrafing_Pathing")
                                    + "<node><node_type>NT_ANIMATION_NODE</node_type>"
                                    + ROW.format("TagName", "WalkForward") + "</node>"
                                    + "<node><node_type>NT_ANIMATION_NODE</node_type>"
                                    + ROW.format("TagName", "RunForward") + "</node>"
                                    + ROW.format("Description", "WalkForward") + "</root>\r\n").encode(),
}


class GraphForkTests(unittest.TestCase):
    def test_fork(self):
        out, mapping, counts = G.fork(GRAPHS, "S2S_Chicken_")
        self.assertEqual(sorted(out), ["S2S_Chicken_Critter_NonStrafing", "S2S_Chicken_Critter_NonStrafing_Pathing",
                                       "S2S_Chicken_Critter_Root"])
        root = out["S2S_Chicken_Critter_Root"].decode()
        self.assertIn("Graphs\\S2S_Chicken_Critter_Root.agx</Name>", root)
        self.assertIn("<value>S2S_Chicken_Critter_NonStrafing.agx</value>", root)     # swap list, .agx kept
        self.assertIn("<value>Critter_Strafing.agx</value>", root)                    # not in the chain: vanilla
        self.assertIn("\r\n", root)                                                  # line ends kept
        ns = out["S2S_Chicken_Critter_NonStrafing"].decode()
        self.assertIn("<value>S2S_Chicken_Critter_NonStrafing_Pathing</value>", ns)   # graph ref, no .agx
        self.assertEqual(counts["S2S_Chicken_Critter_NonStrafing"], 3)                # name, ref, blend tree name
        path, n = G.swap_tags(out["S2S_Chicken_Critter_NonStrafing_Pathing"], "WalkForward", "RunForward")
        self.assertEqual(n, 2)
        text = path.decode()
        self.assertLess(text.index("RunForward"), text.index("<value>WalkForward</value> </prop>\r\n\t\t</row>\r\n</node>"))
        self.assertIn(ROW.format("Description", "WalkForward"), text)                # not a TagName: untouched
        paths = G.record_paths(mapping)
        self.assertEqual(paths["animtextdata\\tables\\graphs\\critter_nonstrafing.agx"],
                         "AnimTextData\\Tables\\Graphs\\S2S_Chicken_Critter_NonStrafing.agx")

    def test_wrapper(self):
        tpl = ("<root>\r\n" + NAME.format("Critter_Wrapping_FloaterA")
               + "<node><node_type>NT_GRAPH_REF</node_type>"
               + ROW.format("Graph Ref", "Critter_Strafing")
               + "\t\t<row>\r\n\t\t\t<prop> <type>2</type> <value>Wrapped Graph</value> </prop>\r\n"
                 "\t\t\t<prop> <type>3</type> <value>True</value> </prop>\r\n\t\t</row>\r\n</node>"
               + ROW.format("Blend Tree Name", "Wrapping_Floater") + "</root>\r\n").encode()
        out = G.wrapper(tpl, "S2S_Chicken_Wrapping", "Critter_NonStrafing").decode()
        self.assertIn("Graphs\\S2S_Chicken_Wrapping.agx</Name>", out)
        self.assertIn("<value>Critter_NonStrafing</value>", out)
        self.assertNotIn("Critter_Strafing", out)
        self.assertIn("<value>S2S_Chicken_Wrapping</value>", out)                          # blend tree name
        self.assertIn("<value>True</value>", out)
        with self.assertRaisesRegex(ValueError, "0 wrapped"):
            G.wrapper(GRAPHS["Critter_NonStrafing"], "X", "Y")                               # a plain graph ref

    def test_wrapper_output(self):
        """The FloaterA shape: wrapped ref (1), two assigns (2, 3), merge (4) of 1-3; our node goes in as 4, the merge
        becomes 5, links 4 where it linked 1 and gets the wrapped ref back as a fourth input (vanilla wrappers keep it
        on the output path)."""
        def node(kind, body):
            return f"<node>\r\n\t<node_type>{kind}</node_type>\r\n\t<guid>g-{kind}</guid>\r\n{body}</node>\r\n"
        link = ("\t<input> <name>Input{0}</name> <id>{0}</id> <idx>{1}</idx>\r\n\r\n\t\t<link>\r\n\t\t\t<node>{0}"
                "</node> <output>0</output> <hidden>False</hidden>\r\n\t\t</link>\r\n </input>\r\n")
        outp = "\t<output> <name>Out</name> <id>4</id> <idx>0</idx>\r\n </output>\r\n"
        ref = ROW.format("Graph Ref", "Critter_Strafing") + ("\t\t<row>\r\n\t\t\t<prop> <type>2</type> <value>Wrapped "
                                                              "Graph</value> </prop>\r\n\t\t\t<prop> <type>3</type> "
                                                              "<value>True</value> </prop>\r\n\t\t</row>\r\n")
        tpl = ("<root>\r\n" + NAME.format("Critter_Wrapping_FloaterA") + node("NT_GRAPH_REF", ref)
               + node("NT_ASSIGN_VARIABLE", "") + node("NT_ASSIGN_VARIABLE", "")
               + node("NT_MERGE_NODE", link.format(1, 0) + link.format(2, 1) + link.format(3, 2) + outp)
               + "</root>\r\n").encode()
        ours = node("NT_ANIMATION_NODE", ROW.format("TagName", "UpperBody_BoneWeights"))
        out = G.wrapper(tpl, "S2S_ChickenB_Wrapping", "Critter_NonStrafing",
                        G.set_prop(ours, "TagName", "WalkForward")).decode()
        spans = G.top_nodes(out)
        self.assertEqual([out[s:e].split("<node_type>")[1].split("<")[0] for s, e in spans],
                         ["NT_GRAPH_REF", "NT_ASSIGN_VARIABLE", "NT_ASSIGN_VARIABLE", "NT_ANIMATION_NODE",
                          "NT_MERGE_NODE"])
        merge = out[spans[4][0]:spans[4][1]]
        self.assertEqual(re.findall(r"<node>(\d+)</node>", merge), ["4", "2", "3", "1"])
        self.assertIn("<input> <name>input4</name> <id>5</id> <idx>3</idx>", merge)       # ids 1-4 taken (Out is 4)
        self.assertLess(merge.index("input4"), merge.index("<output> <name>"))
        self.assertIn("<value>WalkForward</value>", out[spans[3][0]:spans[3][1]])
        self.assertNotIn("g-NT_ANIMATION_NODE", out)                                     # a guid of its own
        self.assertIn("<value>Critter_NonStrafing</value>", out[spans[0][0]:spans[0][1]])  # the slot still wrapped
        with self.assertRaisesRegex(ValueError, "no property"):
            G.set_prop(ours, "Graph Ref", "X")
        # SwimmerA's shape: the output merge is node 1 (links 4, 2, 3), the wrapped ref node 4. Our node goes after
        # the last node (5) and no template index moves; ours_last merges it as a fourth input
        tpl2 = ("<root>\r\n" + NAME.format("Creature_Wrapping_SwimmerA")
                + node("NT_MERGE_NODE", link.format(4, 0).replace("Input4", "Input1").replace("<id>4</id>", "<id>1</id>")
                       + link.format(2, 1) + link.format(3, 2) + outp)
                + node("NT_ASSIGN_VARIABLE", "") + node("NT_ASSIGN_VARIABLE", "") + node("NT_GRAPH_REF", ref)
                + "</root>\r\n").encode()
        out = G.wrapper(tpl2, "S2S_WolfB_Wrapping", "Creature_NonStrafing", ours, ours_last=True).decode()
        spans = G.top_nodes(out)
        self.assertEqual([out[s:e].split("<node_type>")[1].split("<")[0] for s, e in spans],
                         ["NT_MERGE_NODE", "NT_ASSIGN_VARIABLE", "NT_ASSIGN_VARIABLE", "NT_GRAPH_REF",
                          "NT_ANIMATION_NODE"])
        self.assertEqual(re.findall(r"<node>(\d+)</node>", out[spans[0][0]:spans[0][1]]), ["4", "2", "3", "5"])
        self.assertIn("<value>Creature_NonStrafing</value>", out[spans[3][0]:spans[3][1]])
        self.assertTrue(out.endswith("</node>\r\n</root>\r\n"))
        # the default form: ours takes Input1, the wrapped ref merged last
        out = G.wrapper(tpl2, "S2S_WolfB_Wrapping", "Creature_NonStrafing", ours).decode()
        self.assertEqual(re.findall(r"<node>(\d+)</node>", out[slice(*G.top_nodes(out)[0])]), ["5", "2", "3", "4"])

    def test_tolink(self):
        _o, mapping, _c = G.fork(GRAPHS, "S2S_Chicken_")
        data, n = G.renamed_tolink(b"Critter_NonStrafing.agx\nFurniture.agx\n", mapping)
        self.assertEqual(data, b"S2S_Chicken_Critter_NonStrafing.agx\nFurniture.agx\n")   # Furniture stays vanilla
        self.assertEqual(n, 1)
        data, n = G.renamed_tolink(b"critter_nonstrafing.agx\r\n", mapping)                  # any case, CRLF kept
        self.assertEqual((data, n), (b"S2S_Chicken_Critter_NonStrafing.agx\r\n", 1))
        self.assertEqual(G.tolink_key("Critter_Root"), "meshes/animtextdata/tables/graphs/critter_root_tolink.txt")

    def test_race_graphs(self):
        subs = [(b"EDID", sfplugin.zs("CritterRace")),
                (b"NAM6", sfplugin.zs("AnimTextData\\Tables\\Graphs\\Critter_Root.agx")),
                (b"SGNM", sfplugin.zs("AnimTextData\\Tables\\Graphs\\Critter_NonStrafing.agx")),
                (b"SGNM", sfplugin.zs("AnimTextData\\Tables\\Graphs\\Furniture.agx"))]
        _o, mapping, _c = G.fork(GRAPHS, "S2S_Chicken_")
        out, ch = creature_race.set_graphs(subs, G.record_paths(mapping))
        vals = [d.rstrip(b"\0").decode() for s, d in out[1:]]
        self.assertEqual(vals, ["AnimTextData\\Tables\\Graphs\\S2S_Chicken_Critter_Root.agx",
                                "AnimTextData\\Tables\\Graphs\\S2S_Chicken_Critter_NonStrafing.agx",
                                "AnimTextData\\Tables\\Graphs\\Furniture.agx"])
        self.assertEqual(len(ch), 2)
        self.assertEqual(creature_race.set_graphs(subs, {}), (subs, []))
        with self.assertRaisesRegex(ValueError, "names none"):
            creature_race.set_graphs(subs[:1], G.record_paths(mapping))


NL = "\r\n"


def _anim(tag, mirror):
    return (f"<node>{NL}\t<node_type>NT_ANIMATION_NODE</node_type>{NL}\t<property_sheet>{NL}"
            + ROW.format("TagName", tag) + ROW.format("Mirror", mirror) + f"\t</property_sheet>{NL}</node>{NL}")


def _input(name, i, node):
    return (f"\t<input> <name>{name}</name> <id>{i + 1}</id> <idx>{i}</idx>{NL}{NL}\t\t<link>{NL}"
            f"\t\t\t<node>{node}</node> <output>0</output> <hidden>False</hidden>{NL}\t\t</link>{NL} </input>{NL}")


# Creature_Flying's shape (2026-12-09): animation nodes (one nested in an embedded graph), then the rig switch last,
# its default input and one folder input, a Rig Name sheet with a row per input.
FLYING = ("<root>" + NL + NAME.format("Creature_Flying")
          + _anim("TurnRight", "False") + _anim("TurnRight", "True")
          + f"<node>{NL}\t<node_type>NT_BLEND_TREE_EMBEDDED</node_type>{NL}<graph>{NL}"
          + _anim("LeanRight", "True") + f"</graph>{NL}</node>{NL}"
          + f"<node>{NL}\t<node_type>NT_RIG_SWITCH</node_type>{NL}" + _input("", 0, 1)
          + _input("Actors\\FlyerA\\Animations", 1, 2)
          + f"\t<output> <name>Out</name> <id>3</id> <idx>0</idx>{NL} </output>{NL}"
          + f"\t<property_sheet>{NL}\t\t<num_columns>1</num_columns>{NL}"
          + f"\t\t<column> <header>Rig Name</header> <types>2</types> </column>{NL}"
          + f"\t\t<row>{NL}\t\t\t<prop> <type>2</type> <value></value> </prop>{NL}\t\t</row>{NL}"
          + f"\t\t<row>{NL}\t\t\t<prop> <type>2</type> <value>Actors\\FlyerA\\Animations</value> </prop>{NL}\t\t</row>{NL}"
          + f"\t</property_sheet>{NL}</node>{NL}</root>{NL}").encode()
RIG = "Actors\\S2S\\Dragon\\Animations"


class RigBranchTests(unittest.TestCase):
    def test_add_rig_input(self):
        out, idx = G.add_rig_input(FLYING, RIG, "S2S_Dragon_Flying", "guid-1")
        self.assertEqual(idx, 5)                                   # 4 top-level nodes, the new ref 5th (1-based)
        text = out.decode()
        spans = G.top_nodes(text)
        self.assertEqual(len(spans), 5)
        ref = text[spans[-1][0]:spans[-1][1]]
        self.assertIn("<node_type>NT_GRAPH_REF</node_type>", ref)
        self.assertIn("<value>S2S_Dragon_Flying</value>", ref)
        self.assertIn("<guid>guid-1</guid>", ref)
        rig = text[spans[3][0]:spans[3][1]]
        self.assertIn(f"<input> <name>{RIG}</name> <id>4</id> <idx>2</idx>", rig)   # ids 1-3 taken, idx after 1
        self.assertRegex(rig, re.compile(re.escape(RIG) + r"</name>.*?<node>5</node>", re.S))
        self.assertIn(f"<value>{RIG}</value>", rig)                # the Rig Name row
        self.assertLess(rig.index(f"<name>{RIG}</name>"), rig.index("<output> <name>Out</name>"))
        # everything before the rig switch and both old inputs stay byte for byte
        self.assertTrue(out.startswith(FLYING[:FLYING.index(b"<node_type>NT_RIG_SWITCH")]))
        self.assertIn(_input("Actors\\FlyerA\\Animations", 1, 2), text)
        self.assertIn("\r\n", text)
        with self.assertRaisesRegex(ValueError, "already"):
            G.add_rig_input(out, RIG.lower(), "X", "g")
        with self.assertRaisesRegex(ValueError, "no top-level NT_RIG_SWITCH"):
            G.add_rig_input(GRAPHS["Critter_Root"], RIG, "X", "g")

    def test_keep_reachable_drops_what_nothing_links_to(self):
        def node(name, links=()):
            ins = "".join(f"\t<input> <name>i{k}</name> <id>{k}</id> <idx>{k}</idx>\n\n\t\t<link>\n"
                          f"\t\t\t<node>{j}</node> <output>0</output> <hidden>False</hidden>\n\t\t</link>\n </input>\n"
                          for k, j in enumerate(links))
            return f"<node>\n\t<node_type>NT_X</node_type>\n\t<name>{name}</name>\n{ins}</node>\n"
        nested = ("<node>\n\t<node_type>NT_STATE_MACHINE_EMBEDDED</node_type>\n\t<name>sm</name>\n<graph>\n"
                  "<node>\n\t<node_type>NT_A</node_type>\n\t<input> <name></name>\n\t\t<link>\n"
                  "\t\t\t<node>7</node> <output>0</output> <hidden>False</hidden>\n\t\t</link>\n </input>\n</node>\n"
                  "</graph>\n</node>\n")
        # 1: switch -> 2 (ref) and 4 (sm); 3: orphan feeding nothing; 5: output -> 1
        text = "<root>\n<Link_Style>0</Link_Style>\n" + node("switch", [2, 4]) + node("ref") + node("orphan", [2]) + \
            nested + node("out", [1]) + "</root>\n"
        data = text.encode()
        self.assertEqual(G.sinks(data), [2, 4])
        kept, dropped = G.keep_reachable(data, 4)
        self.assertEqual(dropped, [2])
        self.assertEqual(G.sinks(kept), [3])
        t = kept.decode()
        names = [re.search(r"<name>(\w+)</name>", t[a:b]).group(1) for a, b in G.top_nodes(t)]
        self.assertEqual(names, ["switch", "ref", "sm", "out"])
        blocks = [t[a:b] for a, b in G.top_nodes(t)]
        self.assertEqual(G.links_from(blocks[0]), [1, 2])      # 4 -> 3 after the drop
        self.assertEqual(G.links_from(blocks[3]), [0])
        self.assertIn("<node>7</node>", blocks[2])                      # the embedded graph's own links untouched

    def test_equip_merge_body(self):
        def node(kind, name, links=(), ref=""):
            ins = "".join(f"\t<input> <name>Input{k + 1}</name> <id>{k}</id> <idx>{k}</idx>\n\n\t\t<link>\n"
                          f"\t\t\t<node>{j}</node> <output>0</output> <hidden>False</hidden>\n\t\t</link>\n </input>\n"
                          for k, j in enumerate(links))
            val = f"\t<prop> <type>2</type> <value>{ref}</value> </prop>\n" if ref else ""
            return f"<node>\n\t<node_type>{kind}</node_type>\n\t<name>{name}</name>\n{ins}{val}</node>\n"
        def graph(*nodes):
            return ("<root>\n<Link_Style>0</Link_Style>\n" + "".join(nodes) + "</root>\n").encode()
        # 1: alive switch -> 2 (EquipMerge); 2: merge of 3 (body) and 4 (equip ref)
        g = graph(node("NT_SWITCH_NODE", "Switch", [2]), node("NT_MERGE_NODE", "Merge", [3, 4]),
                  node("NT_SWITCH_NODE", "Switch"), node("NT_GRAPH_REF", "SM", ref=G.EQUIP_GRAPH))
        self.assertEqual(G.input_source(g, 0, "Input1"), 1)
        self.assertEqual(G.equip_merge_body(g, 1), 2)
        swapped = graph(node("NT_SWITCH_NODE", "Switch", [2]), node("NT_MERGE_NODE", "Merge", [4, 3]),
                        node("NT_SWITCH_NODE", "Switch"), node("NT_GRAPH_REF", "SM", ref=G.EQUIP_GRAPH))
        self.assertEqual(G.equip_merge_body(swapped, 1), 2)
        self.assertIsNone(G.equip_merge_body(g, 0))                     # not a merge
        other = graph(node("NT_SWITCH_NODE", "Switch", [2]), node("NT_MERGE_NODE", "Merge", [3, 4]),
                      node("NT_SWITCH_NODE", "Switch"), node("NT_GRAPH_REF", "SM", ref="Creature_Flinches"))
        self.assertIsNone(G.equip_merge_body(other, 1))                 # no equip ref: replace the merge as before
        # replacing the body keeps the merge and the equip ref reachable
        out = G.replace_node(g, 2, G.graph_ref_node("S2S_X", "guid", "\n"))
        kept, dropped = G.keep_reachable(out, 0)
        self.assertEqual(dropped, [])
        self.assertIn(G.EQUIP_GRAPH, kept.decode())

    def test_input_source_and_replace_node(self):
        # the rig switch's default input links node 1 (1-based), the FlyerA one node 2
        self.assertEqual(G.input_source(FLYING, 3, ""), 0)
        self.assertEqual(G.input_source(FLYING, 3, "Actors\\FlyerA\\Animations"), 1)
        with self.assertRaisesRegex(ValueError, "no input Nope"):
            G.input_source(FLYING, 3, "Nope")
        ref = G.graph_ref_node("S2S_Dragon_BHR_Default", "guid-2", NL)
        out = G.replace_node(FLYING, 1, ref)
        text = out.decode()
        spans = G.top_nodes(text)
        self.assertEqual(len(spans), 4)                            # same count: every link keeps its index
        self.assertEqual(text[spans[1][0]:spans[1][1]], ref)
        self.assertIn("<value>S2S_Dragon_BHR_Default</value>", ref)
        self.assertEqual(text[spans[0][0]:spans[0][1]], FLYING.decode()[slice(*G.top_nodes(FLYING.decode())[0])])
        self.assertEqual(G.input_source(out, 3, "Actors\\FlyerA\\Animations"), 1)
        # add_rig_input still writes the same graph ref node
        added, _i = G.add_rig_input(FLYING, RIG, "S2S_Dragon_Flying", "guid-1")
        last = added.decode()[slice(*G.top_nodes(added.decode())[-1])]
        self.assertEqual(last, G.graph_ref_node("S2S_Dragon_Flying", "guid-1", NL))

    def test_self_named(self):
        out = G.self_named(FLYING, "S2S_Dragon_Flying").decode()
        self.assertIn("<Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\S2S_Dragon_Flying.agx</Name>", out)
        self.assertEqual(out.count("<Name>"), 1)
        self.assertEqual(len(out), len(FLYING.decode()) + len("S2S_Dragon_Flying") - len("Creature_Flying"))

    def test_unmirror(self):
        out, n = G.unmirror(FLYING, "turnright", "TurnLeft")       # tag matched in any case
        self.assertEqual(n, 1)
        text = out.decode()
        self.assertIn(_anim("TurnRight", "False"), text)            # the right turn stays
        self.assertIn(_anim("TurnLeft", "False"), text)             # the mirrored copy: its own left clip
        self.assertNotIn(_anim("TurnRight", "True"), text)
        out, n = G.unmirror(out, "LeanRight", "LeanLeft")           # nested in an embedded graph too
        self.assertEqual(n, 1)
        self.assertIn(_anim("LeanLeft", "False"), out.decode())
        self.assertEqual(G.unmirror(out, "LeanRight", "LeanLeft")[1], 0)


if __name__ == "__main__":
    unittest.main()
