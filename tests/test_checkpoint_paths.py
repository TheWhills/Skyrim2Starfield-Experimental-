"""Model checkpoints are shared between checkouts of the same code (2026-12-06): a signature names code files by their
path inside the repository, not by the folder the build ran from. Synthetic files only."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "terrain"))
from fo4sf import checkpoints  # noqa: E402
import make_skyrim_objects as objects  # noqa: E402

spec = importlib.util.spec_from_file_location("paths_batch", ROOT / "scripts" / "convert_batch.py")
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


class CodeKeyTests(unittest.TestCase):
    def test_inside_the_root_is_relative_outside_is_absolute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "repo")
            (root / "src" / "fo4sf").mkdir(parents=True)
            inside = root / "src" / "fo4sf" / "nif.py"
            outside = Path(tmp, "texconv.exe")
            inside.write_text("x")
            outside.write_text("y")
            self.assertEqual(checkpoints.code_key(inside, root), "src/fo4sf/nif.py")
            self.assertEqual(checkpoints.code_key(outside, root), str(outside.resolve()))


class SignatureTests(unittest.TestCase):
    def skyrim_args(self, tmp):
        tools = Path(tmp, "tools")
        tools.mkdir(exist_ok=True)
        for name in ("texconv.exe", "ContentResources.zip", "box.nif"):
            (tools / name).write_bytes(name.encode())
        sky = Path(tmp, "skyrim")
        sky.mkdir(exist_ok=True)
        return SimpleNamespace(skyrim_data=str(sky), texconv=str(tools / "texconv.exe"),
                               content_resources=str(tools / "ContentResources.zip"),
                               collision_template=str(tools / "box.nif"), starfield_data="", box_collision=False,
                               max_texture=None)

    def test_two_checkouts_of_the_same_code_have_one_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.skyrim_args(tmp)
            sigs = []
            for name in ("Skyrim2Starfield-Experimental-", "s2s-containers"):
                repo = Path(tmp, name)
                shutil.copytree(ROOT / "src" / "fo4sf", repo / "src" / "fo4sf",
                                ignore=shutil.ignore_patterns("__pycache__"))
                with patch.object(objects, "REPO", str(repo)):
                    sigs.append(objects.checkpoint_signature(a))
            self.assertEqual(sigs[0], sigs[1])
            keys = [k for k in sigs[0]["content"] if k.endswith(".py")]
            self.assertIn("src/fo4sf/nif.py", keys)
            self.assertFalse([k for k in keys if ":" in k or k.startswith("/")], keys)

    def test_changed_code_still_changes_the_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = self.skyrim_args(tmp)
            repo = Path(tmp, "repo")
            shutil.copytree(ROOT / "src" / "fo4sf", repo / "src" / "fo4sf", ignore=shutil.ignore_patterns("__pycache__"))
            with patch.object(objects, "REPO", str(repo)):
                before = objects.checkpoint_signature(a)
                with open(repo / "src" / "fo4sf" / "nif.py", "a", encoding="utf-8") as fh:
                    fh.write("\n# changed\n")
                after = objects.checkpoint_signature(a)
            self.assertNotEqual(before["content"]["src/fo4sf/nif.py"], after["content"]["src/fo4sf/nif.py"])

    def test_fo4_batch_names_its_code_inside_the_repository(self):
        a = SimpleNamespace(fo4_data="", starfield_data="", texconv="t", content_resources="c", collision_template="x",
                            prefix="fo4port")
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(batch.checkpoints, "digest", return_value="d"), \
                patch.object(batch.checkpoints, "archive_identity", return_value={}):
            a.fo4_data = tmp
            keys = list(batch.checkpoint_signature(a)["content"])
        self.assertIn("scripts/convert_batch.py", keys)
        self.assertIn("src/fo4sf/checkpoints.py", keys)


if __name__ == "__main__":
    unittest.main()
