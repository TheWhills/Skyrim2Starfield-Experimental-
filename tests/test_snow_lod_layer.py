import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
import snow_lod_layer  # noqa: E402


class SetLayer(unittest.TestCase):
    def test_switch_and_back(self):
        t = '{\n\t\t"MostSignificantLayer" : "MATERIAL_LAYER_1"\n}'
        new, n = snow_lod_layer.set_layer(t, 0)
        self.assertEqual((new, n), ('{\n\t\t"MostSignificantLayer" : "MATERIAL_LAYER_0"\n}', 1))
        self.assertEqual(snow_lod_layer.set_layer(new, 1)[0], t)
        self.assertEqual(snow_lod_layer.set_layer("{}", 0), ("{}", 0))


if __name__ == "__main__":
    unittest.main()
