"""scripts/armor/hkx_to_af.py helpers that need no CALUMI: finding the vanilla clip a --replace targets."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
try:
    import hkx_to_af as H  # noqa: E402  (imports numpy)
except ImportError:                                      # pragma: no cover - environments without numpy
    H = None
import skyrim_fixtures as F  # noqa: E402

AFX = b"<root><is_state>1</is_state><tag>Idle</tag><filename>Idle.af</filename></root>"


@unittest.skipIf(H is None, "numpy not installed")
class VanillaFileTests(unittest.TestCase):
    def test_from_disk_and_from_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            loose = os.path.join(tmp, "x", "Meshes", "Actors", "Human", "Animations", "Furniture", "Chair")
            os.makedirs(loose)
            with open(os.path.join(loose, "idle.afx"), "wb") as fh:
                fh.write(AFX)
            data, rel = H.vanilla_file(os.path.join(loose, "idle.afx"), None)
            self.assertEqual((data, rel), (AFX, "meshes/actors/human/animations/furniture/chair/idle.afx"))
            sf = os.path.join(tmp, "Data")
            os.makedirs(sf)
            F.starfield_meshes_ba2(os.path.join(sf, "Starfield - Animations.ba2"), {
                "meshes\\actors\\human\\animations\\furniture\\chair\\idle.afx": AFX,
                "meshes\\actors\\human\\animations\\furniture\\chair\\female\\idle.afx": b"<root/>"})
            data, rel = H.vanilla_file("Meshes\\Actors\\Human\\Animations\\Furniture\\Chair\\Idle.afx", sf)
            self.assertEqual((data, rel), (AFX, "meshes/actors/human/animations/furniture/chair/idle.afx"))
            with self.assertRaises(SystemExit):
                H.vanilla_file("meshes/actors/human/animations/missing.afx", sf)
            with self.assertRaises(SystemExit):
                H.vanilla_file("meshes/actors/human/animations/missing.afx", None)

    def test_archive_opened_once(self):
        """2026-11-10: race_heads' face-part baking reads thousands of files; each read reopened every archive."""
        with tempfile.TemporaryDirectory() as tmp:
            F.starfield_meshes_ba2(os.path.join(tmp, "Starfield - Meshes01.ba2"), {
                "meshes\\a.nif": b"A", "geometries\\x\\y.mesh": b"M"})
            real, opened = H.ba2.Ba2, []

            def counting(path):
                opened.append(path)
                return real(path)
            H.ba2.Ba2 = counting
            try:
                for _ in range(3):
                    self.assertEqual(H.vanilla_file("meshes/A.nif", tmp)[0], b"A")
                    self.assertEqual(H.vanilla_file("geometries/x/y.mesh", tmp)[0], b"M")
                with self.assertRaises(SystemExit):
                    H.vanilla_file("meshes/missing.nif", tmp)
            finally:
                H.ba2.Ba2 = real
            self.assertEqual(len(opened), 1)





@unittest.skipIf(H is None, "numpy not installed")
class PropTests(unittest.TestCase):
    def test_parse_props(self):
        self.assertEqual(H.parse_props(["AnimObjectR=R_AnimObject1", " AnimObjectL = L_AnimObject1 "]),
                         {"AnimObjectR": "R_AnimObject1", "AnimObjectL": "L_AnimObject1"})
        self.assertEqual(H.parse_props([]), {})
        with self.assertRaises(SystemExit):
            H.parse_props(["AnimObjectR"])


@unittest.skipIf(H is None, "numpy not installed")
class FitTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(H.parse_fit(["MeleeBlock_Into=0.15", "1hm_idle=0.2"]), {"meleeblock_into": 0.15, "1hm_idle": 0.2})
        for bad in ["MeleeBlock_Into", "=0.1", "x=0", "x=fast"]:
            with self.assertRaises(ValueError):
                H.parse_fit([bad])

    def test_fit_clip(self):
        clip = {"frames": 61, "fps": 30.0, "annotations": [{"time": 1.0, "text": "x"}]}      # 2 s
        out = H.fit_clip(clip, 0.2)
        self.assertAlmostEqual(out["duration"], 0.2)
        self.assertAlmostEqual(out["fps"], 300.0)
        self.assertAlmostEqual(out["annotations"][0]["time"], 0.1)
        self.assertIs(H.fit_clip(clip, 0), clip)


class ClipPartsTest(unittest.TestCase):
    def test_clip_parts(self):
        self.assertEqual(H.clip_parts("m\\a\\x.hkx+y.hkx"), ["m\\a\\x.hkx", "m\\a\\y.hkx"])
        self.assertEqual(H.clip_parts("x.hkx+d/y.hkx"), ["x.hkx", "d/y.hkx"])
        self.assertEqual(H.clip_parts("m/x.hkx"), ["m/x.hkx"])

    def test_first_person_skeleton_sources(self):
        """--first-person: Skyrim's skeletonfirst.hkx and Starfield's _1stperson skeleton NIF / rig, not the
        3rd-person ones (the default rig pattern also matches the 1st-person rig)."""
        sky, nif_rx, rig_rx = H.skeleton_sources(True)
        self.assertTrue(sky.lower().endswith("_1stperson\characterassets\skeletonfirst.hkx"))
        self.assertTrue(nif_rx.search("meshes/actors/human/_1stperson/characterassets/skeleton.nif"))
        self.assertFalse(nif_rx.search("meshes/actors/human/characterassets/skeleton.nif"))
        self.assertTrue(rig_rx.search("meshes/actors/human/_1stperson/characterassets/skeleton.rig"))
        self.assertFalse(rig_rx.search("meshes/actors/human/characterassets/skeleton.rig"))
        self.assertFalse(rig_rx.search("meshes/actors/human/_1stperson/characterassets/female/skeleton.rig"))
        self.assertEqual(H.skeleton_sources(False), (H.SKY_SKELETON, H.SF_SKELETON_RX, H.SF_RIG_RX))


if __name__ == "__main__":
    unittest.main()
