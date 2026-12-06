"""Interior cell names (2026-12-06): the Skyrim cell's FULL and its location (XLCN -> LCTN) in the export and the cell
JSON PluginSpike reads, from a localized plugin (string table, loose) and an unlocalized one (inline text)."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from fo4sf import skyriminterior  # noqa: E402
from test_fo4land import grup, rec  # noqa: E402

INN, CELLAR, BARE = 0x2000, 0x2100, 0x2200
INN_LOC, TOWN_LOC = 0x5000, 0x5001
LOCALIZED = 0x80


def z(s):
    return s.encode() + b"\0"


def strings_table(entries):
    """A .STRINGS file: count, data size, (id, offset) per string, then zero-terminated strings."""
    data, index = b"", b""
    for sid, raw in entries.items():
        index += struct.pack("<II", sid, len(data))
        data += raw + b"\0"
    return struct.pack("<II", len(entries), len(data)) + index + data


def build(localized):
    def full(sid, text):
        return (b"FULL", struct.pack("<I", sid) if localized else z(text))

    tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.71, 0, 0x800))])
    if localized:
        tes4 = tes4[:8] + struct.pack("<I", LOCALIZED) + tes4[12:]
    lctn = grup(b"LCTN", 0, [
        rec(b"LCTN", TOWN_LOC, [(b"EDID", z("RiverwoodLocation")), full(10, "Riverwood")]),
        rec(b"LCTN", INN_LOC, [(b"EDID", z("RiverwoodSleepingGiantInnLocation")), full(11, "Sleeping Giant Inn"),
                                (b"PNAM", struct.pack("<I", TOWN_LOC))])])
    inn = rec(b"CELL", INN, [(b"EDID", z("RiverwoodSleepingGiantInn")), full(12, "Sleeping Giant Inn"),
                             (b"DATA", b"\x01\x00"), (b"XLCN", struct.pack("<I", INN_LOC))])
    # no FULL of its own: takes the location's name
    cellar = rec(b"CELL", CELLAR, [(b"EDID", z("RiverwoodInnCellar")), (b"DATA", b"\x01\x00"),
                                   (b"XLCN", struct.pack("<I", INN_LOC))])
    bare = rec(b"CELL", BARE, [(b"EDID", z("BareRoom")), (b"DATA", b"\x01\x00")])
    cells = grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [inn, cellar, bare])])])
    return tes4 + lctn + cells


class CellNameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, localized, strings=None):
        esm = os.path.join(self.tmp.name, "Skyrim.esm")
        with open(esm, "wb") as f:
            f.write(build(localized))
        if strings is not None:
            os.makedirs(os.path.join(self.tmp.name, "strings"), exist_ok=True)
            with open(os.path.join(self.tmp.name, "strings", "skyrim_english.strings"), "wb") as f:
                f.write(strings_table(strings))
        return esm

    def test_localized_names_from_the_string_table(self):
        esm = self.write(True, {10: b"Riverwood", 11: b"Sleeping Giant Inn", 12: b"The Sleeping Giant"})
        exp = skyriminterior.export_interior(esm, "RiverwoodSleepingGiantInn")
        self.assertEqual(exp["name"], "The Sleeping Giant")
        self.assertEqual(exp["location"], {"formkey": "005000:Skyrim.esm",
                                           "editor_id": "RiverwoodSleepingGiantInnLocation",
                                           "name": "Sleeping Giant Inn"})
        cell = skyriminterior.plugin_cell(exp, [])
        self.assertEqual((cell["name"], cell["location"]), (exp["name"], exp["location"]))
        # no FULL of its own: the location's name
        self.assertEqual(skyriminterior.export_interior(esm, "RiverwoodInnCellar")["name"], "Sleeping Giant Inn")
        # neither: nothing written, the cell JSON carries no name / location
        bare = skyriminterior.export_interior(esm, "BareRoom")
        self.assertEqual((bare["name"], bare["location"]), (None, None))
        self.assertNotIn("name", skyriminterior.plugin_cell(bare, []))
        self.assertNotIn("location", skyriminterior.plugin_cell(bare, []))

    def test_unlocalized_plugin_names_inline(self):
        esm = self.write(False)
        exp = skyriminterior.export_interior(esm, "RiverwoodSleepingGiantInn")
        self.assertEqual((exp["name"], exp["location"]["name"]), ("Sleeping Giant Inn", "Sleeping Giant Inn"))

    def test_missing_string_table_leaves_cells_unnamed(self):
        esm = self.write(True)
        exp = skyriminterior.export_interior(esm, "RiverwoodSleepingGiantInn")
        self.assertIsNone(exp["name"])
        self.assertEqual(exp["location"]["editor_id"], "RiverwoodSleepingGiantInnLocation")

    def test_strings_table_windows_1252_text(self):
        raw = strings_table({1: "Ysolda's House".encode(), 2: "Ma\xefsa".encode("cp1252")})
        self.assertEqual(skyriminterior.read_strings(raw), {1: "Ysolda's House", 2: "Ma\xefsa"})


if __name__ == "__main__":
    unittest.main()
