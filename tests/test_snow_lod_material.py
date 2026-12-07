import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
from fo4sf import convert_material as cm  # noqa: E402
import snow_lod_material  # noqa: E402

L1, LOD, LL, LM = "res:00000001:1:1", "res:00000002:1:1", "res:00000003:1:1", "res:00000004:1:1"


def name(n):
    return {"Data": {"Name": n}, "Index": 0, "Type": "BSComponentDB::CTName"}


def ref(t, i, idx=0):
    return {"Data": {"ID": i}, "Index": idx, "Type": t}


def template():
    return {"Objects": [
        {"Components": [name("Tmpl"), ref("BSMaterial::LayerID", L1, 1), ref("BSMaterial::LODMaterialID", LOD, 2)],
         "Parent": "2LayerStandard.mat"},
        {"ID": L1, "Parent": "res:99999999:1:1", "Components": []},
        {"ID": LOD, "Parent": "1LayerStandard.mat", "Components": [name("Tmpl_VeryLow"), ref("BSMaterial::LayerID", LL)],
         "Edges": [{"To": "<this>"}]},
        {"ID": LL, "Parent": L1, "Components": [ref("BSMaterial::MaterialID", LM)], "Edges": [{"To": LOD}]},
        {"ID": LM, "Parent": "res:99999998:1:1", "Edges": [{"To": LL}]},
    ]}


def built(n="Snow_x"):
    """What build_snow_mat leaves: the template remapped, without the far material."""
    return {"Objects": [
        {"Components": [name(n), ref("BSMaterial::LayerID", cm._new_id(L1, n), 1)], "Parent": "2LayerStandard.mat"},
        {"ID": cm._new_id(L1, n), "Parent": "res:99999999:1:1", "Components": []},
    ]}


class AddLodMaterial(unittest.TestCase):
    def test_far_material_inherits_our_snow_layer(self):
        m = built()
        self.assertTrue(cm.add_lod_material(m, template()))
        objs = {o.get("ID"): o for o in m["Objects"]}
        lod = cm._new_id(LOD, "Snow_x")
        self.assertIn(ref("BSMaterial::LODMaterialID", lod, 2), m["Objects"][0]["Components"])
        self.assertEqual(objs[cm._new_id(LL, "Snow_x")]["Parent"], cm._new_id(L1, "Snow_x"))
        self.assertEqual(objs[cm._new_id(LM, "Snow_x")]["Parent"], "res:99999998:1:1")   # vanilla parent kept
        self.assertEqual(objs[lod]["Components"][0]["Data"]["Name"], "Snow_x_VeryLow")
        self.assertEqual(objs[cm._new_id(LL, "Snow_x")]["Edges"], [{"To": lod}])
        self.assertEqual(len(m["Objects"]), 5)
        self.assertFalse(cm.add_lod_material(m, template()))                          # once only

    def test_foreign_material_refused(self):
        m = built()
        m["Objects"][1]["ID"] = "res:0000FFFF:1:1"
        with self.assertRaises(ValueError):
            cm.add_lod_material(m, template())

    def test_patched_text(self):
        text = cm.dump_mat(built())
        new = snow_lod_material.patched(text, template())
        self.assertEqual(len(json.loads(new)["Objects"]), 5)
        self.assertEqual(snow_lod_material.patched(new, template()), new)


if __name__ == "__main__":
    unittest.main()
