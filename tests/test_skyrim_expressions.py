"""fo4sf.skyrim_expressions on hand-made graph models (the shape skyrimbehavior.read returns; no game data)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import skyrim_expressions as SX  # noqa: E402


def node(c, name=None, children=(), **kw):
    return dict({"class": c, "name": name, "children": list(children)}, **kw)


def dragonish():
    # Root machine: ST_Flight (a modifier generator: EEM_General + an event-driven Acceleration modifier around a
    # cruise machine whose Flap state sets IsFlapping) and ST_Ground (a clip)
    N = {
        1: node("hkbStateMachine", "Root", [10, 11], states=[10, 11]),
        10: node("hkbStateMachineStateInfo", "ST_Flight", [20], generator=20),
        11: node("hkbStateMachineStateInfo", "ST_Ground", [60], generator=60),
        20: node("hkbModifierGenerator", "MG", [21, 30], ),
        21: node("hkbModifierList", "ML", [22, 24, 26]),
        22: node("hkbEvaluateExpressionModifier", "EEM_Wing_State", [23], expressions=23, enable=True),
        23: node("hkbExpressionDataArray", None, [], expressions=[
            {"text": "Speed = clamp(Speed - Drag, 0, Speed)", "mode": 0},
            {"text": "Flap if ((Speed < TargetSpeed) && (!IsFlapping))", "mode": 1}]),
        24: node("hkbEventDrivenModifier", "EDM_Flap", [25], modifier=25, activate_event=0, deactivate_event=1,
                 active_by_default=False, enable=True),
        25: node("hkbEvaluateExpressionModifier", "AccelerationModifier", [27], expressions=27, enable=True),
        27: node("hkbExpressionDataArray", None, [], expressions=[{"text": "Speed = Speed + MaxAcc", "mode": 0}]),
        26: node("BSInterpValueModifier", "Interp", []),
        30: node("hkbStateMachine", "Cruise", [31], states=[31]),
        31: node("hkbStateMachineStateInfo", "ST_Flap", [32], generator=32),
        32: node("hkbModifierGenerator", "MG2", [33, 60]),
        33: node("BSIsActiveModifier", "BSIsActiveModifier_Flap", [],
                 bindings=[{"member": "bIsActive0", "variable": 1, "kind": "variable"}]),
        60: node("hkbClipGenerator", "Clip", []),
    }
    return {"nodes": N, "events": ["FlapThrustBegin", "FlapThrustEnd"], "variables": ["Speed", "IsFlapping"],
            "initial_values": [0, 0], "root": 1}


class SkyrimExpressionsTests(unittest.TestCase):
    def test_extract(self):
        x = SX.extract(dragonish())
        by = {m["name"]: m for m in x["modifiers"]}
        self.assertEqual(list(by), ["EEM_Wing_State", "AccelerationModifier", "BSIsActiveModifier_Flap"])  # walk order
        wing = by["EEM_Wing_State"]
        self.assertEqual((wing["kind"], wing["states"], wing["switch"], wing["enable"]),
                         ("expressions", ["ST_Flight"], None, True))
        self.assertEqual(wing["expressions"][1], {"text": "Flap if ((Speed < TargetSpeed) && (!IsFlapping))",
                                                  "mode": "send_on_true"})
        self.assertEqual(by["AccelerationModifier"]["switch"], {"on": "FlapThrustBegin", "off": "FlapThrustEnd",
                                                                "default": False})
        flap = by["BSIsActiveModifier_Flap"]
        self.assertEqual((flap["kind"], flap["states"], flap["bindings"]),
                         ("is_active", ["ST_Flight", "ST_Flap"], [{"member": "bIsActive0", "variable": "IsFlapping"}]))
        self.assertEqual(x["machines"], {"Root": {"parent": None, "states": ["ST_Flight", "ST_Ground"]},
                                         "Cruise": {"parent": "ST_Flight", "states": ["ST_Flap"]}})
        self.assertEqual(x["other_modifiers"], {"BSInterpValueModifier": 1})
        self.assertEqual(x["variables"], {"Speed": 0, "IsFlapping": 0})
        s = SX.summary(x)
        self.assertEqual((s["modifiers"], s["expressions"], s["events_raised"], s["switched"]), (3, 3, ["Flap"], 1))

    def test_shared_node_listed_per_path(self):
        b = dragonish()
        b["nodes"][11]["generator"] = 20                 # ST_Ground runs the same modifier generator
        b["nodes"][11]["children"] = [20]
        paths = [m["states"] for m in SX.extract(b)["modifiers"] if m["name"] == "EEM_Wing_State"]
        self.assertEqual(paths, [["ST_Flight"], ["ST_Ground"]])


if __name__ == "__main__":
    unittest.main()
