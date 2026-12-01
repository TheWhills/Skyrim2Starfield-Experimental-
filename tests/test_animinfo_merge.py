"""scripts/npc/animinfo_merge.py on synthetic caches: reordered / re-cased tables are equivalent, a table with other
content is a conflict, and the merge writes the union."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import animinfo_merge as M  # noqa: E402

FD = os.path.join("Meshes", "AnimTextData", "AnimationFileData")
OFS = os.path.join("Meshes", "AnimTextData", "AnimationOffsets")


def put(root, sub, name, data: bytes):
    os.makedirs(os.path.join(root, sub), exist_ok=True)
    with open(os.path.join(root, sub, name), "wb") as fh:
        fh.write(data)


class MergeTests(unittest.TestCase):
    def test_compare_and_merge(self):
        with tempfile.TemporaryDirectory() as d:
            a, b, out = (os.path.join(d, x) for x in ("a", "b", "out"))
            enter = b"\x0fEnterFromStand\x00\x07a/enter\x00"
            exit_ = b"\x0cExitToStand\x00\x06a/exit\x00"
            put(a, OFS, "1.txt", b"V5\n" + enter + exit_)
            put(b, OFS, "1.txt", b"V5\n" + exit_ + enter)                         # another order
            put(a, OFS, "2.txt", b"V5\n\x0eActors/T/Fire\x00")
            put(b, OFS, "2.txt", b"V5\n\x0eactors/t/fire\x00")                    # another case
            put(a, FD, "1.txt", b"1\nx\nactors/Sandwich.af\nactors/b.af\n")
            put(b, FD, "1.txt", b"1\nx\nactors/b.af\nactors/sandwich.af\n")
            put(a, FD, "same.txt", b"s")
            put(b, FD, "same.txt", b"s")
            put(a, FD, "stance.txt", b"s2s_sit")
            put(b, FD, "wolf.txt", b"s2s/wolf")
            rep = M.compare(a, b)
            self.assertEqual(len(rep["identical"]), 1)
            self.assertEqual(len(rep["equivalent"]), 3)
            self.assertEqual(rep["conflict"], [])
            self.assertEqual([os.path.basename(x) for x in rep["only_a"] + rep["only_b"]], ["stance.txt", "wolf.txt"])
            self.assertEqual(M.merge(a, b, out, rep), 6)
            self.assertTrue(os.path.exists(os.path.join(out, FD, "wolf.txt")))
            with open(os.path.join(out, OFS, "1.txt"), "rb") as fh:
                self.assertTrue(fh.read().startswith(b"V5\n\x0f"))                 # A's copy kept
            put(b, OFS, "1.txt", b"V5\n" + exit_ + b"\x0fEnterFromStand\x00\x07a/other\x00")
            rep = M.compare(a, b)
            self.assertEqual(len(rep["conflict"]), 1)
            with self.assertRaisesRegex(ValueError, "differ"):
                M.merge(a, b, os.path.join(d, "out2"), rep)


if __name__ == "__main__":
    unittest.main()
