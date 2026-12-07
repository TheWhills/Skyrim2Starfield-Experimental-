"""River water in object LOD test (2026-12-07, scripts/terrain/river_lod_test.py): the river base, the pieces added to
the existing block files at the wanted levels, blocks without a file left out. Synthetic data only."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))

from fo4sf import esm_patch, fo4land, objectlod  # noqa: E402
import river_lod_test as t  # noqa: E402


def objects(patched=True):
    b = {"edid": t.RIVER_EDID, "vanilla": "039FD6", "model": ""}
    if patched:
        b.update(water_type="0560D0", patched_base="03A44B")
    return {"bases": [{"edid": "SKY_Rock", "model": "r.nif"}, b],
            "refs": [{"src": "000E07:Skyrim.esm", "base": 0, "pos": [50.0, 50.0, 0.0]},
                     {"src": "river_water_vanilla:0", "base": 1, "pos": [50.0, 50.0, 380.0], "rot": [0, 0, 0],
                      "scale": 1.03},
                     {"src": "river_water_vanilla:1", "base": 1, "pos": [950.0, 50.0, 380.0], "rot": [0, 0, 0],
                      "scale": 1.03}]}


class RiverLod(unittest.TestCase):
    def test_base(self):
        self.assertEqual(t.river_base(objects(), 1)[0], 0x0103A44B)
        self.assertEqual(t.river_base(objects(False), 1)[0], 0x00039FD6)          # vanilla: master 0

    def test_add_to_existing_blocks(self):
        rock = (objectlod.model_hashes("r.nif"), [b"\0" * 64])
        files = {(1, 0, 0): {0x01000801: rock}, (2, 0, 0): {0x01000801: rock}}   # no level-1 file for cell 9
        rivers = t.river_instances(objects())
        self.assertEqual([c for c, _i in rivers], [(0, 0), (9, 0)])
        h = objectlod.model_hashes(t.WATER16M_MODEL)
        new, rep = t.add_rivers(files, (0, 0), [1, 2], 0x0103A44B, h, rivers)
        self.assertEqual(len(new[(1, 0, 0)][0x0103A44B][1]), 1)
        self.assertEqual(len(new[(2, 0, 0)][0x0103A44B][1]), 1)                 # cell 9 is not in block (0, 0) of 2
        self.assertEqual(list(new[(1, 0, 0)]), [0x01000801, 0x0103A44B])        # sorted by FormID
        self.assertEqual(files[(1, 0, 0)][0x01000801][1], [b"\0" * 64])         # input not changed
        self.assertEqual(rep["level 1: no LOD file for the block (left out)"], 1)
        self.assertEqual(rep["level 1"], 1)

    def test_scale(self):
        self.assertAlmostEqual(struct.unpack("<16f", t.river_instances(objects())[0][1])[15], 1.03, places=6)
        self.assertEqual(struct.unpack("<16f", t.river_instances(objects(), 1.0)[0][1])[15], 1.0)


class LodStat(unittest.TestCase):
    def plugin(self):
        rec = struct.Struct("<4sIIIIHH")

        def record(typ, fid, *fields):
            body = b"".join(s + struct.pack("<H", len(d)) + d for s, d in fields)
            return rec.pack(typ, len(body), 0, fid, 0, 581, 0) + body
        tes4 = record(b"TES4", 0, (b"HEDR", struct.pack("<fII", 0.96, 2, 0x900)), (b"MAST", b"Starfield.esm\0"),
                      (b"DATA", bytes(8)))
        stat = record(b"STAT", 0x01000801, (b"EDID", b"SKY_Rock\0"), (b"OBND", bytes(24)), (b"MODL", b"r.nif\0"))
        return tes4 + struct.pack("<4sI4sIII", b"GRUP", 24 + len(stat), b"STAT", 0, 0, 0) + stat

    def test_added_once(self):
        o = {"bases": [{"edid": "SKY_Rock", "model": "r.nif"}], "refs": []}
        f = {"bases": {"SKY_Rock": "000801"}}
        p, fid = t.lod_stat(self.plugin(), o, f, "skyrim\\distantsea\\riverlod.nif")
        self.assertEqual(fid, 0x01000900)
        fl = dict(esm_patch._fields(fo4land.record_data(p, esm_patch.find_record(p, b"STAT", fid)[0])))
        self.assertEqual(fl[b"EDID"], b"SKY_RiverLOD\0")
        self.assertEqual(fl[b"MODL"], b"skyrim\\distantsea\\riverlod.nif\0")
        self.assertEqual(struct.unpack("<6f", fl[b"OBND"])[:2], (-8.0, -8.0))
        p2, fid2 = t.lod_stat(p, o, f, "x.nif", known="000900")                  # a re-run reuses it
        self.assertEqual((p2, fid2), (p, fid))


class Scroll(unittest.TestCase):
    def mat(self):
        return {"Objects": [
            {"Components": [{"Type": "BSComponentDB::CTName", "Index": 0, "Data": {"Name": "X"}},
                            {"Type": "BSMaterial::LayerID", "Index": 0, "Data": {"ID": "res:L"}}]},
            {"ID": "res:L", "Components": [{"Type": "BSMaterial::UVStreamID", "Index": 0, "Data": {"ID": "res:U"}}]},
            {"ID": "res:U", "Components": []}], "Version": 1}

    def test_controller(self):
        from fo4sf import convert_material as cm
        m = self.mat()
        self.assertTrue(cm.add_uv_scroll(m, 20))
        comps = m["Objects"][0]["Components"]
        self.assertEqual([c["Type"] for c in comps], ["BSComponentDB::CTName", "BSBind::DirectoryComponent",
                                                     "BSBind::ControllerComponent", "BSMaterial::LayerID"])
        node = comps[1]["Data"]["upDir"]["Data"]["Data"]["Children"]["Data"][0]["Data"]
        self.assertEqual(node["Key"], "OffsetUVStreamA")
        self.assertEqual(node["Value"]["Data"]["Data"]["StreamID"]["Data"]["ID"], "res:U")
        mp = comps[2]["Data"]["upControllers"]["Data"]["Data"]["MappingsA"]["Data"][0]["Data"]
        self.assertEqual(mp["Address"]["Data"]["Path"]["Data"], ["OffsetUVStreamA"])
        curve = mp["Controller"]["Data"]["Data"]["Curve"]["Data"]
        y = [(c["Data"]["Input"], c["Data"]["Value"]) for c in curve["YCurve"]["Data"]["Controls"]["Data"]]
        self.assertEqual(y, [("0", "0"), ("20", "1")])
        self.assertIsNone(curve["XCurve"]["Data"]["Controls"]["Data"])                 # x does not move
        self.assertEqual(mp["Controller"]["Data"]["Data"]["Loop"], "true")
        self.assertFalse(cm.add_uv_scroll(m, 20))                                    # once only
        self.assertEqual(len(m["Objects"][0]["Components"]), 4)


if __name__ == "__main__":
    unittest.main()
