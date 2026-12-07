import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
from fo4sf import objectlod  # noqa: E402
import object_lod_skyrim as ols  # noqa: E402


def objects():
    return {"bases": [
        {"edid": "SKY_Mountain", "model": "skyrim\\landscape\\mountain.nif", "source": "meshes\\mountain.nif"},
        {"edid": "SKY_Rock", "model": "skyrim\\landscape\\rock.nif", "source": "meshes\\rock.nif"},
        {"edid": "SKY_Pine", "model": "skyrim\\trees\\pine.nif", "source": "meshes\\pine.nif"},
        {"edid": "SKY_Trim_T0_0", "model": "skyrim\\trim_snowab.nif", "source": "meshes\\trim.nif|snow:ab"},
        {"edid": "SKY_Trim", "model": "skyrim\\trim.nif", "source": "meshes\\trim.nif"},
        {"edid": "SKY_Sea", "model": "skyrim\\sea.nif", "source": "sea"},
    ], "refs": [
        {"src": "000001:Skyrim.esm", "base": 0, "pos": [50.0, 50.0, 0.0], "rot": [0, 0, 0], "scale": 1.0},
        {"src": "000002:Skyrim.esm", "base": 1, "pos": [150.0, 50.0, 0.0], "rot": [0, 0, 0], "scale": 1.0},
        {"src": "000003:Skyrim.esm", "base": 2, "pos": [250.0, 50.0, 0.0], "rot": [0, 0, 0], "scale": 1.0},
        {"src": "000004:Skyrim.esm", "base": 3, "pos": [350.0, 50.0, 0.0], "rot": [0, 0, 0], "scale": 1.0},
        {"src": "sea:0", "base": 5, "pos": [0.0, 0.0, 0.0], "rot": [0, 0, 0], "scale": 1.0},
        {"src": "000099:Skyrim.esm", "base": 1, "pos": [0.0, 0.0, 0.0], "rot": [0, 0, 0], "scale": 1.0},
    ]}


SKY_BASES = {
    "100:Skyrim.esm": {"sig": "STAT", "flags": 0x8000, "mnam": ["LOD\\M_lod_0.nif", "LOD\\M_lod_1.nif", "", ""]},
    "101:Skyrim.esm": {"sig": "STAT", "flags": 0, "mnam": None},
    "102:Skyrim.esm": {"sig": "TREE", "flags": 0, "mnam": None},
    "103:Skyrim.esm": {"sig": "STAT", "flags": 0, "mnam": None},
}
SKY_REFS = {
    "000001:Skyrim.esm": {"base": "100:Skyrim.esm", "flags": 0},
    "000002:Skyrim.esm": {"base": "101:Skyrim.esm", "flags": 0},
    "000003:Skyrim.esm": {"base": "102:Skyrim.esm", "flags": 0},
    "000004:Skyrim.esm": {"base": "103:Skyrim.esm", "flags": 0x8000},
}


class LodModels(unittest.TestCase):
    def test_level_mapping_and_fallback(self):
        m = ols.lod_models(["LOD\\A_0.nif", "", "LOD\\A_2.nif", ""])
        self.assertEqual(m, {1: "meshes\\lod\\a_0.nif", 2: "meshes\\lod\\a_0.nif", 4: "meshes\\lod\\a_0.nif",
                             8: "meshes\\lod\\a_2.nif"})
        self.assertEqual(ols.lod_models(None), {})
        self.assertEqual(ols.lod_models(["", "", "", ""]), {})


class Select(unittest.TestCase):
    def test_skyrim_rule(self):
        o = objects()
        chosen, kinds = ols.select(o, SKY_BASES, SKY_REFS, {"000003:Skyrim.esm"}, [1, 2])
        got = dict(chosen)
        self.assertEqual(got[0][1], ("lod", "meshes\\lod\\m_lod_0.nif"))
        self.assertEqual(got[0][8], ("lod", "meshes\\lod\\m_lod_1.nif"))
        self.assertNotIn(1, got)                                   # rock without LOD: left out
        self.assertEqual(got[2], {1: ("base", 2), 2: ("base", 2)})  # tree: own model, tree levels only
        self.assertEqual(got[3][4], ("base", 3))                   # visible when distant snow variant: its own model
        self.assertEqual(set(got[4]), set(objectlod.LEVELS))        # our own sea piece: every level
        self.assertNotIn(5, got)                                   # Skyrim reference not in the records
        self.assertEqual(kinds["not in Skyrim's LOD (left out)"], 1)

    def test_full_models_where_no_lod_mesh_level(self):
        o = objects()
        chosen, _k = ols.select(o, SKY_BASES, SKY_REFS, set(), [1, 2], lod_mesh_levels=[8])
        got = dict(chosen)
        self.assertEqual(got[0][1], ("base", 0))                   # flagged static: its own full model near
        self.assertEqual(got[0][8], ("lod", "meshes\lod\m_lod_1.nif"))
        chosen, _k = ols.select(o, SKY_BASES, SKY_REFS, set(), [1, 2], lod_mesh_levels=[])
        self.assertEqual(set(dict(chosen)[0].values()), {("base", 0)})


class BuildItems(unittest.TestCase):
    def test_lod_base_and_fallback(self):
        o = objects()
        o["bases"].append({"edid": "SKY_LOD_M_lod_0", "model": "skyrim\\lod\\m_lod_0.nif", "source": "lod:x"})
        chosen = [(0, {1: ("lod", "meshes\\lod\\m_lod_0.nif"), 8: ("lod", "meshes\\lod\\m_lod_1.nif")})]
        fids = {0: 0x10, 6: 0x20}
        items, rep = ols.build_items(o, chosen, {"meshes\\lod\\m_lod_0.nif": 6}, fids, 1)
        self.assertEqual(len(items), 1)
        per = items[0][3]
        self.assertEqual(per[1][0], 0x01000020)
        self.assertEqual(per[1][1], objectlod.model_hashes("skyrim\\lod\\m_lod_0.nif"))
        self.assertEqual(per[8][0], 0x01000010)                    # level 8 mesh not converted: own base
        self.assertEqual(rep["LOD mesh not converted: own model instead"], 1)

    def test_plan_items_levels(self):
        h = objectlod.model_hashes("a\\b.nif")
        items = [([50.0, 50.0, 0.0], [0, 0, 0], 1.0, {1: (0x01000001, h), 2: (0x01000001, h)}),
                 ([950.0, 50.0, 0.0], [0, 0, 0], 1.0, {8: (0x01000002, h)})]
        st = {}
        lodset, levels = objectlod.plan_items(items, stats=st)
        self.assertEqual(lodset, (0, 0, 10))
        self.assertEqual(st, {1: 1, 2: 1, 4: 0, 8: 1})
        self.assertEqual(list(levels[1]), [(0, 0)])
        self.assertEqual(list(levels[8][(8, 0)]), [0x01000002])


class SnapshotRestore(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as st:
            data = os.path.join(st, "Data")
            os.makedirs(os.path.join(data, "lodsettings"))
            files = {"lodsettings/w.lod": b"old", "w.objectlod.json": json.dumps(["lodsettings/w.lod"]).encode(),
                     "../P.esm": b"plugin", "../objects.json": b"{}", "../formids.json": b"{}"}
            for rel, b in files.items():
                with open(os.path.join(data, *rel.split("/")), "wb") as f:
                    f.write(b)
            self.assertEqual(ols.snapshot(st, "W"), 2)
            self.assertEqual(ols.snapshot(st, "W"), 0)                 # once only
            for n in ("P.esm", "objects.json", "formids.json"):        # what main() backs up, then changes
                p = os.path.join(st, n)
                os.replace(p, p + ols.BACKUP)
                with open(p, "wb") as f:
                    f.write(b"new")
            objectlod.write(data, ["W"], (0, 0, 10), {}, os.path.join(data, "w.objectlod.json"))
            with open(os.path.join(data, "lodsettings", "w.lod"), "rb") as f:
                self.assertNotEqual(f.read(), b"old")
            self.assertEqual(ols.restore(st, "W", "P.esm"), 1)
            for rel, b in files.items():
                with open(os.path.join(data, *rel.split("/")), "rb") as f:
                    self.assertEqual(f.read(), b, rel)


class KeepOld(unittest.TestCase):
    def test_kept_in_old_levels(self):
        o = objects()
        o["bases"].append({"edid": "SKY_RoadStraight01", "model": "skyrim\road.nif", "source": "meshes\road.nif"})
        o["refs"].append({"src": "000005:Skyrim.esm", "base": 6, "pos": [450.0, 50.0, 0.0], "rot": [0, 0, 0], "scale": 1.0})
        o["refs"].append({"src": "000006:Skyrim.esm", "base": 6, "pos": [550.0, 50.0, 0.0], "rot": [0, 0, 0], "scale": 1.0})
        chosen = [(0, {1: ("lod", "x")})]
        old = {ols.place_key([450.0, 50.0, 0.0], 1.0): {1, 4}, ols.place_key([150.0, 50.0, 0.0], 1.0): {1}}
        from collections import Counter
        kinds = Counter()
        n = ols.keep_old(o, chosen, old, ols.KEEP_DEFAULT, kinds)
        self.assertEqual(n, 2)                                     # the road and the old rock (SKY_Rock matches)
        got = dict(chosen)
        self.assertEqual(got[6], {1: ("base", 6), 4: ("base", 6)})  # the old LOD's levels
        self.assertEqual(got[1], {1: ("base", 1)})
        self.assertNotIn(7, got)                                   # a road the old LOD did not draw
        self.assertEqual(ols.keep_old(o, chosen, old, ols.KEEP_DEFAULT, kinds), 0)


if __name__ == "__main__":
    unittest.main()
