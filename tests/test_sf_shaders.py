"""scripts/re/sf_shaders.py: Starfield's shader library records and their DXBC variants (2026-12-02)."""
import os
import struct
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts", "re"))

import sf_shaders as S  # noqa: E402


def dxbc(payload: bytes) -> bytes:
    size = 32 + len(payload)
    return b"DXBC" + b"\0" * 20 + struct.pack("<I", size) + b"\0" * 4 + payload


def record(name: str) -> bytes:
    return struct.pack("<I", len(name) + 1) + name.encode() + b"\0" + b"\x0b\0\0\0"


class SfShaderTests(unittest.TestCase):
    def test_variants_grouped_under_their_record(self):
        data = (b"\0" * 8 + record("TiledDeferredLight") + dxbc(b"a" * 10) + b"D3\"\x11" + b"\0" * 20
                + dxbc(b"b" * 4) + record("HDRComposite") + dxbc(b"c" * 6))
        by = S.blobs_by_record(data)
        self.assertEqual(sorted(by), ["HDRComposite", "TiledDeferredLight"])
        self.assertEqual(len(by["TiledDeferredLight"]), 2)
        o, size = by["HDRComposite"][0]
        self.assertEqual(data[o:o + 4], b"DXBC")
        self.assertEqual(size, 38)
        self.assertEqual([n for _, n in S.records(b"\x05\0\0\0Abcd\0")], ["Abcd"])   # the length counts the NUL
        self.assertEqual(S.records(b"\x04\0\0\0Abcd\0"), [])


if __name__ == "__main__":
    unittest.main()
