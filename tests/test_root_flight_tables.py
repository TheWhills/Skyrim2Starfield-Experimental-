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
    root graph gets the event records, and its clip table (set id H(root), no folders) the clips they name."""

    def test_root_graph_gets_records_and_clips(self):
        p = SimpleNamespace(name="dragon", plugin_folder="Actors\\S2S\\Dragon")
        fi = {"graph": FLY, "root_graph": ROOT_G, "clips": {"HoverStart": "CLIP_Hover_Enter"}}
        reps = {"dragon": {"flight_idles": fi}}
        shipped_root = AT.offsets_bytes(AT.Offsets(ROOT_G, [], []))
        root_sid = AT.path_hash(AT.norm(ROOT_G))
        self.assertEqual(root_sid, 2256628916)          # Starfield's own Creature_Root set (no folders)
        index = {AT.table_key(AT.OFFSETS, root_sid): shipped_root}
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


if __name__ == "__main__":
    unittest.main()
