"""fo4sf.magicnodes and scripts/magic/magic_nodes.py: Skyrim's hand magic nodes placed on synthetic Starfield
skeletons by the hand's own shape (no game data)."""
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "magic"))
from fo4sf import magicnodes as MN, nif, racebones as RB  # noqa: E402
import skyrim_fixtures as F  # noqa: E402
import magic_nodes as P  # noqa: E402

TURN_Z = (0, -1, 0, 1, 0, 0, 0, 0, 1)      # 90 deg about Z


def skyrim_skeleton(mag=(0.5, -4.0, 9.0)):
    """Both hands at the root's level (units): knuckles 10 units along +Z, index / ring 2 units to either side,
    magic node `mag` from the hand (mirrored in X on the right)."""
    n = F.SseNif()
    root = n.reserve("NiNode")
    ids = {}
    for s, x0, sign in (("L", 0.0, 1.0), ("R", 30.0, -1.0)):
        ids[s] = [n.reserve("NiNode") for _ in range(5)]
        hand, mid, idx, ring, magn = ids[s]
        n.node(hand, f"NPC {s} Hand [{s}Hnd]".encode(), [mid, idx, ring, magn], t=(x0, 0, 0))
        n.node(mid, f"NPC {s} Finger20 [{s}F20]".encode(), [], t=(0, 0, 10))
        n.node(idx, f"NPC {s} Finger10 [{s}F10]".encode(), [], t=(2 * sign, 0, 10))
        n.node(ring, f"NPC {s} Finger30 [{s}F30]".encode(), [], t=(-2 * sign, 0, 10))
        n.node(magn, MN.NODE[s].encode(), [], t=(mag[0] * sign, mag[1], mag[2]))
    n.node(root, b"NPC Root [Root]", ids["L"][:1] + ids["R"][:1])
    return n.bytes()


def starfield_skeleton(with_ring=True):
    """Each wrist turned 90 deg about Z, its hand the Skyrim one at 1 cm per unit (hand length 0.1 m); "Ref_L/R" sit
    where the magic node belongs (Skyrim's offset at that scale, in the wrist's frame)."""
    n = F.SseNif()
    root = n.reserve("NiNode")
    wrists = []
    for s, x0, sign in (("L", 0.5, 1.0), ("R", -0.5, -1.0)):
        k = [n.reserve("NiNode") for _ in range(5 if with_ring else 4)]
        wrists.append(k[0])
        n.node(k[1], f"{s}_Middle1".encode(), [], t=(0, 0, 0.1))
        n.node(k[2], f"{s}_Index1".encode(), [], t=(0.02 * sign, 0, 0.1))
        n.node(k[3], f"Ref_{s}".encode(), [], t=(0.005 * sign, -0.04, 0.09))
        if with_ring:
            n.node(k[4], f"{s}_Ring1".encode(), [], t=(-0.02 * sign, 0, 0.1))
        n.node(k[0], f"{s}_Wrist".encode(), k[1:], t=(x0, 0, 1.0), r=TURN_Z)
    n.node(root, b"Root", wrists)
    return n.bytes()


def world_of(data, name):
    return MN._world(data)[name][0]


class MagicNodeTests(unittest.TestCase):
    def test_placed_by_the_hand_not_the_world(self):
        """The Starfield wrists are turned 90 deg: the node keeps its place relative to the hand, in the wrist's own
        axes (Skyrim's offset, at the Starfield hand's size)."""
        nodes = {h["side"]: h for h in MN.placements(skyrim_skeleton(), starfield_skeleton())}
        self.assertEqual(nodes["L"]["bone"], "L_Wrist")
        self.assertEqual(nodes["L"]["name"], "NPC L MagicNode [LMag]")
        for a, b in zip(nodes["L"]["offset_m"], (0.005, -0.04, 0.09)):
            self.assertAlmostEqual(a, b, places=4)
        for a, b in zip(nodes["R"]["offset_m"], (-0.005, -0.04, 0.09)):
            self.assertAlmostEqual(a, b, places=4)
        self.assertEqual(nodes["L"]["hand_coords"][0], nodes["R"]["hand_coords"][0])

    def test_added_node_lands_where_it_belongs(self):
        sf = starfield_skeleton()
        out = MN.add_nodes(sf, MN.placements(skyrim_skeleton(), sf))
        for s in "LR":
            for a, b in zip(world_of(out, MN.NODE[s]), world_of(out, f"Ref_{s}")):
                self.assertAlmostEqual(a, b, places=4)
        f = nif.parse(out)
        names = RB._names(f)
        par = RB._parents(f, names)
        lmag = [i for i, n in names.items() if n == MN.NODE["L"]][0]
        self.assertEqual(names[par[lmag]], "L_Wrist")
        self.assertEqual(nif.node_children(f, lmag), [])                     # a leaf
        for k in ("L_Middle1", "L_Index1", "Ref_L"):                         # the wrist keeps its children
            self.assertEqual(world_of(out, k), world_of(sf, k))

    def test_adding_twice_changes_nothing(self):
        sf = starfield_skeleton()
        nodes = MN.placements(skyrim_skeleton(), sf)
        once = MN.add_nodes(sf, nodes)
        self.assertEqual(MN.add_nodes(once, nodes), once)

    def test_missing_bones_are_reported(self):
        with self.assertRaisesRegex(ValueError, "L_Ring1"):
            MN.placements(skyrim_skeleton(), starfield_skeleton(with_ring=False))
        with self.assertRaisesRegex(ValueError, "Nope"):
            MN.add_nodes(starfield_skeleton(), [{"name": "X", "bone": "Nope", "offset_m": [0, 0, 0]}])

    def test_build_writes_the_mod(self):
        sky, sf = skyrim_skeleton(), starfield_skeleton()
        have_sky = {P.SKY_3RD: sky, P.SKY_1ST: sky}                          # no female Skyrim skeleton
        have_sf = {k: sf for k in list(P.SKELETONS)[:4]}                     # no crowd skeletons

        def read(table):
            def r(rel):
                if rel not in table:
                    raise KeyError(rel)
                return table[rel]
            return r

        with tempfile.TemporaryDirectory() as out:
            rep = P.build(read(have_sky), read(have_sf), out)
            self.assertEqual(sorted(rep["skeletons"]), sorted(have_sf))
            for rel in have_sf:
                with open(os.path.join(out, *rel.split("/")), "rb") as fh:
                    self.assertIn(MN.NODE["R"], RB._names(nif.parse(fh.read())).values())
            self.assertEqual(rep["skeletons"][list(have_sf)[1]]["from"], P.SKY_3RD_FEMALE)
            self.assertTrue(any("placed from" in n for n in rep["notes"]))     # female -> male Skyrim skeleton
            self.assertEqual(sum("left out" in n for n in rep["notes"]), len(P.SKELETONS) - 4)   # the rest
            self.assertIn("meshes/actors/human/characterassets/skeleton_facebones.nif", P.SKELETONS)
            with open(os.path.join(out, "magic_nodes.json"), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["skeletons"].keys(), rep["skeletons"].keys())


if __name__ == "__main__":
    unittest.main()
