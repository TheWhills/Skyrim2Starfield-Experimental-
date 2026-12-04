import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
from fo4sf import objectlod  # noqa: E402
import object_lod_snow_test as t  # noqa: E402


class SnowRetarget(unittest.TestCase):
    def setUp(self):
        self.objects = {"bases": [
            {"edid": "SKY_Rock", "model": "skyrim\rock.nif", "source": "meshes\rock.nif"},
            {"edid": "SKY_Rock_T0_0", "model": "skyrim\rock_snowab.nif", "source": "meshes\rock.nif|snow:ab"},
        ], "refs": [
            {"src": "1:Skyrim.esm", "base": 1, "pos": [10.1, 20.2, 3.3], "rot": [0, 0, 0.5], "scale": 1.5},
            {"src": "2:Skyrim.esm", "base": 0, "pos": [40.0, 20.0, 3.0], "rot": [0, 0, 0], "scale": 1.0},
        ]}
        self.formids = {"bases": {"SKY_Rock": "000800", "SKY_Rock_T0_0": "000900"}}

    def test_only_snow_instances_move(self):
        tg = t.snow_targets(self.objects, self.formids, 1)
        self.assertEqual(len(tg), 1)
        h = objectlod.model_hashes("skyrim\rock.nif")
        a = objectlod.instance_bytes([10.1, 20.2, 3.3], [0, 0, 0.5], 1.5)
        b = objectlod.instance_bytes([40.0, 20.0, 3.0], [0, 0, 0], 1.0)
        new, moved = t.retarget({0x01000800: (h, [a, b])}, tg)
        self.assertEqual(moved, 1)
        self.assertEqual(new[0x01000800], (h, [b]))
        self.assertEqual(new[0x01000900], (objectlod.model_hashes("skyrim\rock_snowab.nif"), [a]))
        self.assertEqual(list(new), sorted(new))

    def test_nothing_to_move_keeps_entries(self):
        h = objectlod.model_hashes("skyrim\rock.nif")
        b = objectlod.instance_bytes([40.0, 20.0, 3.0], [0, 0, 0], 1.0)
        e = {0x01000800: (h, [b])}
        new, moved = t.retarget(e, t.snow_targets(self.objects, self.formids, 1))
        self.assertEqual((new, moved), (e, 0))


if __name__ == "__main__":
    unittest.main()
