"""The left-hand copy's grip constant in the combat plugin (native/combat/src/left_copy.cpp, left_grip()) must be the
converter's left grip (fo4sf.skyrimweapon.left_grip_metres(): WeaponLeft's rest grip on L_Wrist), so the runtime copy
and the worn left blade sit in the same place."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import skyrimweapon  # noqa: E402

SRC = os.path.join(ROOT, "native", "combat", "src", "left_copy.cpp")


class LeftCopyGripTests(unittest.TestCase):
    def test_constant_matches_converter(self):
        with open(SRC, encoding="utf-8") as f:
            text = f.read()
        body = text[text.index("Xform left_grip()"):]
        body = body[:body.index("return g;")]
        nums = [float(v) for v in re.findall(r"-?\d+\.\d+", body)]
        self.assertEqual(len(nums), 12, body)
        rot, trans = skyrimweapon.left_grip_metres()
        for got, want in zip(nums[:9], rot):
            self.assertAlmostEqual(got, want, places=5)
        for got, want in zip(nums[9:], trans):
            self.assertAlmostEqual(got, want, places=5)

    def test_first_person_constant_matches_skeletonmap(self):
        """left_grip_first_person() is skeletonmap.LEFT_GRIP_FP (Starfield's right-hand sword grip mirrored, measured
        on the clips fp_mirror_pack.py builds) as a row-major rotation and metres."""
        from fo4sf import skeletonmap
        with open(SRC, encoding="utf-8") as f:
            text = f.read()
        body = text[text.index("Xform left_grip_first_person()"):]
        body = body[:body.index("return g;")]
        nums = [float(v) for v in re.findall(r"-?\d+\.\d+", body)]
        self.assertEqual(len(nums), 12, body)
        _h, t, q = skeletonmap.LEFT_GRIP_FP["weaponleft"]
        x, y, z, w = q
        n = (x * x + y * y + z * z + w * w) ** 0.5
        x, y, z, w = x / n, y / n, z / n, w / n
        rows = [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]
        for got, want in zip(nums[:9], rows):
            self.assertAlmostEqual(got, want, places=4)
        for got, want in zip(nums[9:], t):
            self.assertAlmostEqual(got, want, places=5)


if __name__ == "__main__":
    unittest.main()
