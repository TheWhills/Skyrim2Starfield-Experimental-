"""scripts/game/skyrim_mod.py: a mod installed into a Skyrim Data folder comes out again exactly (synthetic folders)."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "game"))
import skyrim_mod as SM  # noqa: E402


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def snapshot(root):
    out = {}
    for r, ds, fs in os.walk(root):
        for d in ds:
            out[os.path.relpath(os.path.join(r, d), root)] = None
        for n in fs:
            with open(os.path.join(r, n), "rb") as f:
                out[os.path.relpath(os.path.join(r, n), root)] = f.read()
    return out


class TestSkyrimMod(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        d = self.t.name
        self.data, self.src, self.src2 = (os.path.join(d, n) for n in ("Data", "modA", "modB"))
        self.ptxt = os.path.join(d, "plugins.txt")
        self.man = os.path.join(d, "work", "lux.json")
        put(os.path.join(self.data, "Skyrim.esm"), b"vanilla")
        put(os.path.join(self.data, "meshes", "a", "old.nif"), b"vanilla mesh")
        put(os.path.join(self.src, "Lux.esp"), b"lux")
        put(os.path.join(self.src, "meshes", "a", "old.nif"), b"lux mesh")
        put(os.path.join(self.src, "meshes", "b", "c", "new.nif"), b"new")
        put(os.path.join(self.src2, "Lux - Resources.esp"), b"res")
        put(os.path.join(self.src2, "meshes", "b", "c", "new.nif"), b"new from B")
        with open(self.ptxt, "w", encoding="utf-8") as f:
            f.write("# This file is used by Skyrim\n*S2SLightTwin.esp\n")
        self.before = snapshot(self.data)
        with open(self.ptxt, "rb") as f:
            self.ptxt_before = f.read()

    def tearDown(self):
        self.t.cleanup()

    def install(self):
        return SM.install(self.data, self.ptxt, self.man, [self.src, self.src2], ["Lux - Resources.esp", "Lux.esp"])

    def test_install_copies_backs_up_and_activates(self):
        r = self.install()
        self.assertEqual((r["files"], r["replaced"]), (4, 1))
        with open(os.path.join(self.data, "meshes", "a", "old.nif"), "rb") as f:
            self.assertEqual(f.read(), b"lux mesh")
        with open(os.path.join(self.data, "meshes", "b", "c", "new.nif"), "rb") as f:
            self.assertEqual(f.read(), b"new from B")                     # the later folder wins
        self.assertEqual(SM.read_lines(self.ptxt)[1:], ["*S2SLightTwin.esp", "*Lux - Resources.esp", "*Lux.esp"])
        self.assertEqual(SM.status(self.man)["plugins_active"], ["*Lux - Resources.esp", "*Lux.esp"])

    def test_uninstall_restores_everything(self):
        self.install()
        r = SM.uninstall(self.man)
        self.assertEqual((r["removed"], r["restored"], r["kept_changed"]), (3, 1, []))
        self.assertEqual(snapshot(self.data), self.before)
        self.assertEqual(SM.read_lines(self.ptxt), self.ptxt_before.decode().splitlines())
        self.assertFalse(os.path.exists(self.man))

    def test_changed_file_is_kept(self):
        self.install()
        put(os.path.join(self.data, "Lux.esp"), b"edited by the owner")
        r = SM.uninstall(self.man)
        self.assertEqual(r["kept_changed"], ["Lux.esp"])
        self.assertTrue(os.path.exists(os.path.join(self.data, "Lux.esp")))

    def test_no_second_install(self):
        self.install()
        with self.assertRaises(SystemExit):
            self.install()

    def test_plugin_already_listed_not_added_twice(self):
        with open(self.ptxt, "a", encoding="utf-8") as f:
            f.write("*Lux.esp\n")
        self.install()
        self.assertEqual(SM.read_lines(self.ptxt).count("*Lux.esp"), 1)
        with open(self.man, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["plugins_added"], ["*Lux - Resources.esp"])
        SM.uninstall(self.man)
        self.assertIn("*Lux.esp", SM.read_lines(self.ptxt))               # the owner's own line stays


if __name__ == "__main__":
    unittest.main()
