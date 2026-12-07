import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
import river_flow_test as t  # noqa: E402


def piece(x, y, z, i):
    return {"src": f"river_water_vanilla:{i}", "pos": [x, y, z]}


class Selection(unittest.TestCase):
    def test_axis_downhill_and_thirds(self):
        ps = [piece(0, 0, 10.0, 0), piece(16, 0, 10.0, 1)]                      # upstream, high
        ps += [piece(32 + 16 * i, 0, 8.0, 10 + i) for i in range(9)]            # main stretch
        ps += [piece(200, 0, 5.0, 30)]                                          # downstream, low
        ax = t.flow_axis(ps)
        self.assertAlmostEqual(ax[0], 1.0, 3)
        parts = t.split(ps, ax)
        self.assertEqual([len(parts[k]) for k in ("Drift", "control", "FlowMap")], [3, 3, 3])
        self.assertLess(max(r["pos"][0] for r in parts["Drift"]), min(r["pos"][0] for r in parts["control"]))

    def test_one_level_has_no_axis(self):
        with self.assertRaises(ValueError):
            t.flow_axis([piece(0, 0, 1.0, 0), piece(16, 0, 1.0, 1)])

    def test_near_pieces_only_vanilla_water(self):
        o = {"refs": [piece(0, 0, 1.0, 0), {"src": "000E07:Skyrim.esm", "pos": [0, 0, 0]}, piece(900, 0, 1.0, 1)]}
        self.assertEqual(len(t.near_pieces(o, (0, 0), 300)), 1)


class Material(unittest.TestCase):
    def test_flow_dds(self):
        d = t.flow_dds((255, 128), 4)
        self.assertEqual(d[:4], b"DDS ")
        self.assertEqual(struct.unpack_from("<II", d, 12), (4, 4))
        self.assertEqual(d[84:88], b"DX10")
        self.assertEqual(struct.unpack_from("<I", d, 128)[0], 28)
        self.assertEqual(len(d), 148 + 4 * 16)
        self.assertEqual(d[148:152], bytes([255, 128, 0, 255]))

    def test_flow_component_on_layer1_stream(self):
        tpl = {"Objects": [
            {"Parent": "Data\MATERIALS\Water\WaterCalm.mat", "Components": [
                {"Type": "BSComponentDB::CTName", "Data": {"Name": "W"}, "Index": 0}]},
            {"ID": "res:00000001:0005EBF0:A23A50C9", "Parent": "x", "Components": [
                {"Type": "BSComponentDB::CTName", "Data": {"Name": "W_Layer1"}, "Index": 0},
                {"Type": "BSMaterial::UVStreamID", "Data": {"ID": "res:00000002:0005EBF0:A23A50C9"}, "Index": 0}]},
            {"ID": "res:00000002:0005EBF0:A23A50C9", "Parent": "y", "Components": [
                {"Type": "BSComponentDB::CTName", "Data": {"Name": "W_UVStreamA"}, "Index": 0}]}]}
        m = t.flow_material(tpl, "textures/a.dds", 2.0)
        root = m["Objects"][0]
        flow = root["Components"][-1]
        self.assertEqual(flow["Type"], "BSMaterial::FlowSettingsComponent")
        self.assertEqual(flow["Data"]["FlowSpeed"], "2")
        self.assertEqual(flow["Data"]["TargetUVStream"]["Data"]["ID"], m["Objects"][2]["ID"])
        self.assertNotEqual(m["Objects"][2]["ID"], "res:00000002:0005EBF0:A23A50C9")   # own ids


if __name__ == "__main__":
    unittest.main()
