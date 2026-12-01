"""scripts/npc/flight_probe.py helpers on synthetic data: the CSFL decode (8 or fewer floats) and the RTTI scan."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import flight_probe as FP  # noqa: E402


class FlightProbeTests(unittest.TestCase):
    def test_csfl(self):
        v = FP.csfl(struct.pack("<8f", 0.52, 0.36, 0.85, 0.42, 1.0, 0.5, 0.5, 0.75))     # Skyrim's csDragon
        self.assertEqual(v["hover_chance"], 0.52)
        self.assertEqual(v["flying_attack_chance"], 0.75)
        self.assertEqual(list(FP.csfl(struct.pack("<7f", *range(7))))[-1], "perch_attack_time")   # 28-byte form

    def test_rtti_classes(self):
        blob = (b"\0.?AVFlightLandingHandler@@\0.?AVPlayerCharacter@@\0.?AVShipFlightThing@@\0"
                b".?AVPathBuilderFlyLandPath@PathBuilderFlight@@\0.?AVFlightLandingHandler@@\0")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.exe")
            with open(p, "wb") as fh:
                fh.write(blob)
            self.assertEqual(FP.rtti_classes(p), ["FlightLandingHandler", "PathBuilderFlyLandPath@PathBuilderFlight"])


if __name__ == "__main__":
    unittest.main()
