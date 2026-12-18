import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src"), os.path.join(ROOT, "scripts", "npc")]

from fo4sf import animtables as AT, animeventinfo as AEI  # noqa: E402
import creature_tables as CT  # noqa: E402

FLY = "AnimTextData\\Tables\\Graphs\\Creature_Flying.agx"
ROOT_G = "AnimTextData\\Tables\\Graphs\\Creature_Root.agx"


class RootFlightTables(unittest.TestCase):
    """The flight path builders look a hover idle up under the race's root graph only (run 20, 2026-12-18): the
    root graph gets the event records, and its clip table (root_set_id: graph + folder) the clips they name."""

    def test_root_graph_gets_records_and_clips(self):
        p = SimpleNamespace(name="dragon", plugin_folder="Actors\\S2S\\Dragon")
        fi = {"graph": FLY, "root_graph": ROOT_G, "clips": {"HoverStart": "CLIP_Hover_Enter"}}
        reps = {"dragon": {"flight_idles": fi}}
        self.assertEqual(AT.root_set_id(ROOT_G), 2256628916)    # Starfield's own Creature_Root set (no folder)
        root_sid = AT.root_set_id(ROOT_G, "Actors\\S2S\\Dragon\\Animations")
        self.assertEqual(root_sid, 3838532341)                   # what the dragon's lookup searched in game
        index = {}
        with tempfile.TemporaryDirectory() as out:
            own = AT.Offsets(FLY, [("CLIP_Hover_Enter", "Hover\\Enter"), ("CLIP_Other", "Other")],
                             [AT.ClipData("Hover\\Enter", 2.0, 0), AT.ClipData("Other", 1.0, 0)])
            own_key = AT.table_key(AT.OFFSETS, AT.set_id(FLY, ["Actors\\S2S\\Dragon\\Animations"]))
            os.makedirs(os.path.join(out, *own_key.split("/")[:-1]))
            with open(os.path.join(out, *own_key.split("/")), "wb") as fh:
                fh.write(AT.offsets_bytes(own))
            CT.write_event_info([p], reps, index.get, index, out)
            graphs = set()
            for name in os.listdir(os.path.join(out, *AEI.DIR.strip("/").split("/"))):
                with open(os.path.join(out, *AEI.DIR.strip("/").split("/"), name), "rb") as fh:
                    t = AEI.parse(fh.read())
                graphs.add(t.graph)
                self.assertEqual([r.event for r in t.records], ["HoverStart"])
            self.assertEqual(graphs, {FLY, ROOT_G})
            with open(os.path.join(out, *AT.table_key(AT.OFFSETS, root_sid).split("/")), "rb") as fh:
                t = AT.parse_offsets(fh.read())
            self.assertEqual(t.graph, ROOT_G)
            self.assertEqual(t.tags, [("CLIP_Hover_Enter", "Hover\\Enter")])     # only the named clip
            self.assertEqual([c.path for c in t.clips], ["Hover\\Enter"])
            from fo4sf import animfiledata                       # and its file data under the same number
            with open(os.path.join(out, *AT.table_key(AT.FILE_DATA, root_sid).split("/")), "rb") as fh:
                fd = animfiledata.parse(fh.read())
            self.assertEqual((fd.set_id, fd.paths), (str(root_sid), ["Hover\\Enter.af"]))
            from fo4sf import clipgendata as CG                   # and the root graph's clip name list
            with open(os.path.join(out, *f"{CG.DIR}2256628916.txt".split("/")), "rb") as fh:
                cg = CG.parse(fh.read())
            self.assertEqual((cg.graph, [c[:2] for c in cg.clips]), (ROOT_G, [("CLIP_Hover_Enter", "CLIP_Hover_Enter")]))

    def test_clip_names_round_trip(self):
        from fo4sf import clipgendata as CG
        shipped = CG.to_bytes(CG.Table(ROOT_G, [("A", "A_anim", CG.PLAIN_TAIL)]))
        self.assertEqual(CG.to_bytes(CG.parse(shipped)), shipped)
        t, added = CG.with_clips(CG.parse(shipped), ["a", "B"])
        self.assertEqual((added, [c[0] for c in t.clips]), (["B"], ["A", "B"]))
        with self.assertRaises(ValueError):
            CG.parse(shipped + b"\x01")


if __name__ == "__main__":
    unittest.main()
