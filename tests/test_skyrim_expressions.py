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
        1: node("hkbStateMachine", "Root", [10, 11], states=[10, 11], start_state=0),
        10: node("hkbStateMachineStateInfo", "ST_Flight", [20], generator=20, state_id=0),
        11: node("hkbStateMachineStateInfo", "ST_Ground", [60], generator=60, state_id=1),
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
        self.assertEqual(list(by), ["EEM_Wing_State", "AccelerationModifier", "Interp", "BSIsActiveModifier_Flap"])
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
        self.assertEqual(by["Interp"]["kind"], "interp")
        self.assertEqual(x["machines"], {"Root": {"parent": None, "parents": [None], "start": "ST_Flight",
                                                  "states": ["ST_Flight", "ST_Ground"]},
                                         "Cruise": {"parent": "ST_Flight", "parents": ["ST_Flight"], "start": None,
                                                    "states": ["ST_Flap"]}})
        self.assertEqual(x["other_modifiers"], {})
        self.assertEqual(x["variables"], {"Speed": 0, "IsFlapping": 0})
        s = SX.summary(x)
        self.assertEqual((s["modifiers"], s["expressions"], s["events_raised"], s["switched"]), (4, 3, ["Flap"], 1))

    def test_shared_node_listed_per_path(self):
        b = dragonish()
        b["nodes"][11]["generator"] = 20                 # ST_Ground runs the same modifier generator
        b["nodes"][11]["children"] = [20]
        paths = [m["states"] for m in SX.extract(b)["modifiers"] if m["name"] == "EEM_Wing_State"]
        self.assertEqual(paths, [["ST_Flight"], ["ST_Ground"]])

    def test_machine_under_two_states_keeps_both_parents(self):
        # Skyrim's dragon uses one shout sub-graph (BHR_Shout) from the ground idle and the ground combat standing
        # shout; with only the first parent, S2SBehavior never saw the combat breath's inhale (run 83)
        b = dragonish()
        b["nodes"][11]["generator"] = 20                 # ST_Ground runs the same generator, Cruise machine included
        b["nodes"][11]["children"] = [20]
        x = SX.extract(b)
        self.assertEqual((x["machines"]["Cruise"]["parent"], x["machines"]["Cruise"]["parents"]),
                         ("ST_Flight", ["ST_Flight", "ST_Ground"]))
        lines = SX.program(dict(x, race="R"), {"S2SSt0": "ST_Flight"}).splitlines()
        self.assertIn("machine Cruise ST_Flight|ST_Ground -", lines)
        self.assertIn("machine Root - ST_Flight", lines)


    def test_compile_and_evaluate(self):
        k, name, post = SX.compile_expression(
            "Speed = clamp(Speed + (MaxAcc * TimeStep), Speed, max(Speed, TargetSpeedDamped * TargetSpeedMaxScale))")
        self.assertEqual((k, name), ("assign", "Speed"))
        v = {"Speed": 100, "MaxAcc": 1000, "TimeStep": 0.1, "TargetSpeedDamped": 150, "TargetSpeedMaxScale": 1}
        self.assertEqual(SX.evaluate(post, v), 150.0)                          # capped at the target
        k, name, post = SX.compile_expression("turnRight if (TurnDelta < -(TurnMin) )  && (!IsTurningRight)")
        self.assertEqual((k, name, post), ("event", "turnRight",
                                           ["$TurnDelta", "$TurnMin", "neg", "<", "$IsTurningRight", "!", "&&"]))
        self.assertEqual(SX.evaluate(post, {"TurnDelta": -5, "TurnMin": 1}), 1.0)
        self.assertEqual(SX.evaluate(post, {"TurnDelta": -5, "TurnMin": 1, "IsTurningRight": 1}), 0.0)
        cases = {"a = 2 + 3 * 4 - -1": 15.0, "a = .25 - 1e-3": 0.249, "a = cond(0, 1, 2) * !0": 2.0,
                 "a = 1 < 2 == 1": 1.0, "a = 1 || 0 && 0": 1.0, "a = fabs(-3) + min(4, 5) / 0": 3.0,
                 "a = clamp(7, 0, 5)": 5.0, "a=1": 1.0}
        for text, want in cases.items():
            self.assertAlmostEqual(SX.evaluate(SX.compile_expression(text)[2], {}), want, msg=text)
        for bad in ("a = (1", "a = foo(1)", "a = clamp(1, 2)", "just words", "a = 1 $ 2"):
            with self.assertRaises(SX.ExpressionError, msg=bad):
                SX.compile_expression(bad)

    def test_extract_starts(self):
        # the translated graph may start a machine elsewhere (creature spec "starts"); the plugin must agree
        x = SX.extract(dragonish(), starts={"Root": "ST_Ground"})
        self.assertEqual(x["machines"]["Root"]["start"], "ST_Ground")

    def test_engine_move_events(self):
        """Starfield sends no moveStart / moveStop (run 89): a graph that takes them gets them raised from Speed alone
        on the ground by one always-live modifier, and only then; turning on the spot is no move (run 90)."""
        x = SX.extract(dragonish())
        plain = SX.program(x, {"S2SSt0": "ST_Flight"}).splitlines()
        self.assertFalse([ln for ln in plain if "S2SMov" in ln or "moveStart" in ln])
        lines = SX.program(x, {"S2SSt0": "ST_Flight"}, engine_moves=True).splitlines()
        self.assertIn("var S2SMoving 0.0", lines)
        self.assertIn("input S2SMoveSpeed graph Speed 1.0", lines)
        self.assertFalse([ln for ln in lines if "S2SHeadingOffset" in ln])
        i = lines.index("mod S2S_EngineMoveEvents 0 - - 0 1")
        self.assertLess(max(k for k, ln in enumerate(lines) if ln.startswith(("var ", "input "))), i)
        self.assertEqual(lines[i + 2:i + 4], ["event moveStart send_on_false_to_true $S2SMoving",
                                              "event moveStop send_on_false_to_true $S2SMoving !"])
        self.assertEqual(lines[-1], "end")
        post = lines[i + 1].split()[2:]
        self.assertIn("input S2SFlyState fly_state", lines)
        moving = lambda speed, fly=0: SX.evaluate(post, {"S2SMoveSpeed": speed, "S2SFlyState": fly})
        self.assertEqual(moving(0.0), 0)                       # standing, or turned on the spot
        self.assertEqual(moving(0.05), 0)                      # a creep
        self.assertEqual(moving(5.0), 1)                       # walking
        self.assertEqual(moving(5.0, 1), 0)                    # taking off
        self.assertEqual(moving(28.0, 2), 0)                   # flying

    def test_turn_hold(self):
        """Starfield's code turn ends within a second (run 91): TurnDelta is held for the turn clips' length, by a
        modifier ahead of Skyrim's EEM_Turn."""
        text = "\n".join(["S2SBehavior 1", "race R", "var TurnMin 0.1", "var TimeStep 0.0", "var TurnDelta 0.0",
                          "input TimeStep time_step", SX.TURN_INPUT, "mod EEM_Turn 0 - - 0 1",
                          "event turnLeft send_on_true $TurnDelta $TurnMin >", "end"]) + "\n"
        self.assertEqual(SX.with_turn_hold(text, 0.0), text)
        self.assertEqual(SX.with_turn_hold(text.replace("var TurnMin 0.1\n", ""), 1.3), text.replace("var TurnMin 0.1\n", ""))
        lines = SX.with_turn_hold(text, 1.3).splitlines()
        self.assertNotIn(SX.TURN_INPUT, lines)
        self.assertIn("input S2STurnRaw graph NPCHeadingOffset -1.0", lines)
        i = lines.index("mod S2S_HoldTurn 0 - - 0 1")
        self.assertLess(i, lines.index("mod EEM_Turn 0 - - 0 1"))
        self.assertLess(max(k for k, ln in enumerate(lines) if ln.startswith("var ")), i)
        code = {ln.split()[1]: ln.split()[2:] for ln in lines[i + 1:i + 4]}
        v = {"TurnMin": 0.1, "TimeStep": 0.1, "S2STurnRaw": 0.0, "S2STurnHeld": 0.0, "S2STurnTime": 0.0}
        held = []
        for raw in [0.5, 0.3, 0.05, 0.0] + [0.0] * 12:          # Starfield's offset gone after 0.3 s
            v["S2STurnRaw"] = raw
            for name in ("S2STurnTime", "S2STurnHeld", "TurnDelta"):
                v[name] = SX.evaluate(code[name], v)
            held.append(round(v["TurnDelta"], 2))
        self.assertEqual(held[:4], [0.5, 0.3, 0.3, 0.3])           # kept after the offset is gone
        self.assertEqual(sum(1 for h in held if h), 13)            # 13 steps of 0.1 s = 1.3 s, then
        self.assertEqual(held[-2:], [0.0, 0.0])                    # 0: turnStop

    def test_program(self):
        x = SX.extract(dragonish())
        x["race"] = "S2S_DragonRace"
        x["variables"].update({"TimeStep": 0, "TargetSpeed": 0, "DistToGoal": 5, "iState": 0})
        x["modifiers"][0]["expressions"].append({"text": "iState = 3", "mode": "send_once"})
        x["modifiers"][0]["expressions"].append({"text": "bad = (", "mode": "send_once"})
        text = SX.program(x, {"S2SSt0": "ST_Flight", "S2SSt7": "ST_Flap"}, declared={"speed": "Float", "istate": "Integer", "isflapping": "Boolean"},
                          graph_reads={"IsFlapping"})
        lines = text.splitlines()
        self.assertEqual(lines[:2], ["S2SBehavior 1", "race S2S_DragonRace"])
        self.assertIn("var DistToGoal 100000.0", lines)                       # a constant input
        self.assertIn("input TimeStep time_step", lines)
        self.assertIn("input TargetSpeed graph Speed 70.0", lines)
        self.assertIn("input TurnDelta graph NPCHeadingOffset -1.0", [ln for ln in SX.program(dict(x, variables=dict(x["variables"], TurnDelta=0)), {}).splitlines()])
        self.assertIn("output IsFlapping IsFlapping bool", lines)                  # set, declared and read by the graph
        self.assertFalse([ln for ln in lines if ln.startswith("output iState")])                       # declared, but the graph doesn't read it
        self.assertFalse([ln for ln in lines if ln.startswith("output Speed")])                         # an input's source
        self.assertIn("machine Root - ST_Flight", lines)
        self.assertIn("state ST_Flap Cruise S2SSt7", lines)
        self.assertIn("state ST_Ground Root -", lines)
        i = lines.index("mod EEM_Wing_State 1 ST_Flight - - 0 1")
        self.assertEqual(lines[i + 1], "assign Speed $Speed $Drag - #0.0 $Speed clamp/3")
        self.assertEqual(lines[i + 2], "event Flap send_on_true $Speed $TargetSpeed < $IsFlapping ! &&")
        self.assertEqual(lines[i + 3], "assign iState #3.0")
        self.assertTrue(lines[i + 4].startswith("skip "))
        self.assertIn("mod AccelerationModifier 1 ST_Flight FlapThrustBegin FlapThrustEnd 0 1", lines)
        self.assertIn("mod BSIsActiveModifier_Flap 2 ST_Flight ST_Flap - - 0 1", lines)
        self.assertEqual(lines[lines.index("mod BSIsActiveModifier_Flap 2 ST_Flight ST_Flap - - 0 1") + 1],
                         "active IsFlapping")
        self.assertEqual(lines[-1], "end")


if __name__ == "__main__":
    unittest.main()
