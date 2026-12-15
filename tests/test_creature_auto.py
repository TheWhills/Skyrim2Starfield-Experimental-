"""fo4sf.creature_auto on synthetic data: clips found through a behaviour graph (references, mirrored clips), their
roles from names / states / events, feet counted in a standing pose, the template chosen, temperament from the AI data,
and a whole profile made and accepted by creature_profile; scripts/npc/creature_auto.py's slots and NPC templates."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in ("src", os.path.join("scripts", "armor"), os.path.join("scripts", "npc")):
    sys.path.insert(0, os.path.join(ROOT, p))
import numpy as np  # noqa: E402

from fo4sf import creature as C, creature_auto as A, creature_profile as CP  # noqa: E402


def use(name, clip=None, mirror=False, loop=False, speed=1.0, states=(), events=()):
    return A.Use(name, (clip or name).lower(), mirror, loop, speed, tuple(states), tuple(events))


def role(*a, **k):
    return A.role_of(use(*a, **k))[0]


class GraphTests(unittest.TestCase):
    def graphs(self):
        def sm(name, states, wildcard=None):
            return {"class": "hkbStateMachine", "name": name, "states": states, "wildcard": wildcard, "children": []}

        def st(name, i, gen):
            return {"class": "hkbStateMachineStateInfo", "name": name, "state_id": i, "generator": gen,
                    "transitions": None, "children": []}

        def clip(name, path, **k):
            return dict({"class": "hkbClipGenerator", "name": name, "animation": path, "mode": 0, "speed": 1.0,
                         "mirror": False, "children": []}, **k)
        root = {"events": ["GetUpStart", "go"], "root": 1, "nodes": {
            1: sm("Root", [2, 3], wildcard=9), 2: st("GetUp", 0, 4), 3: st("Move", 1, 5),
            4: {"class": "hkbBlenderGenerator", "children": [6, 7]},
            5: {"class": "hkbBehaviorReferenceGenerator", "behavior": "Behaviors\\Shared.hkx", "children": []},
            6: clip("GetUpLeft", "Animations\\GetUpL.HKX"), 7: clip("GetUpRight", "Animations\\GetUpL.HKX", mirror=True),
            9: {"class": "hkbStateMachineTransitionInfoArray", "children": [], "transitions": [
                {"event": 0, "to_state": 0}, {"event": 1, "to_state": 1}]}}}
        shared = {"events": [], "root": 1, "nodes": {1: clip("WalkForward", "Animations\\WalkForward.hkx", mode=1)}}
        return {"bearbehavior": root, "shared": shared}

    def test_clip_uses(self):
        got = A.clip_uses(self.graphs(), "Behaviors\\BearBehavior.hkx")
        self.assertEqual([(u.name, u.clip, u.mirror, u.loop) for u in got],
                         [("GetUpLeft", "getupl", False, False), ("GetUpRight", "getupl", True, False),
                          ("WalkForward", "walkforward", False, True)])
        self.assertEqual(got[0].events, ("GetUpStart",))
        self.assertEqual(got[2].events, ("go",))                  # the reference is entered by its state's event
        self.assertEqual(got[2].states, ("Root:Move",))

    def test_missing_reference(self):
        g = self.graphs()
        del g["shared"]
        self.assertEqual(len(A.clip_uses(g, "bearbehavior")), 2)


class StateEntryEventTests(unittest.TestCase):
    def test_flight_states(self):
        # Skyrim's dragon: ST_Flight announces FlightCruising, its inner ST_Hover FlightHovering (innermost wins), a
        # ground state nothing; a clip in two announcing states is left out; events outside `keep` are ignored
        def sm(name, states):
            return {"class": "hkbStateMachine", "name": name, "states": states, "wildcard": None, "children": states}

        def st(name, i, gen, enter=None):
            return {"class": "hkbStateMachineStateInfo", "name": name, "state_id": i, "generator": gen,
                    "transitions": None, "enter_events": enter, "children": [gen] + ([enter] if enter else [])}

        def clip(path):
            return {"class": "hkbClipGenerator", "name": path, "animation": "Animations\\" + path + ".HKX",
                    "children": []}

        def notify(*ev):
            return {"class": "hkbStateMachineEventPropertyArray", "children": [],
                    "events": [{"event": e, "payload": None} for e in ev]}
        g = {"events": ["FlightCruising", "FlightHovering", "SoundPlay", "FlightLanded"], "root": 1, "nodes": {
            1: sm("Root", [2, 3, 4, 13]),
            2: st("ST_Ground", 0, 10),
            3: st("ST_Flight", 1, 5, enter=20),
            4: st("ST_Land", 2, 12, enter=22),
            13: st("ST_Other", 3, 14, enter=23),
            5: sm("Flight", [6, 7]), 6: st("Cruise", 0, 11), 7: st("ST_Hover", 1, 8, enter=21),
            8: {"class": "hkbBlenderGenerator", "children": [9, 15]},
            9: clip("MTIdle_Hover"), 15: clip("Shared"), 10: clip("MTIdle"), 11: clip("MTForward_Glide"),
            12: clip("MTLandVertical"), 14: clip("Shared"),
            20: notify(2, 0), 21: notify(1), 22: notify(3), 23: notify(0)}}
        one, clash = A.state_entry_events({"dragonbehavior": g}, keep=("FlightCruising", "FlightHovering"))
        self.assertEqual(one, {"mtidle_hover": "FlightHovering", "mtforward_glide": "FlightCruising"})
        self.assertEqual(clash, {"shared": ["FlightCruising", "FlightHovering"]})
        self.assertEqual(A.FLIGHT_STATE_EVENTS[:2], ("FlightTakeOff", "FlightCruising"))


class RoleTests(unittest.TestCase):
    def test_words(self):
        self.assertEqual(A._words("TurnCannedL180Flee.hkx"), "turn canned l 180 flee")
        self.assertEqual(A._words("mtrunforwardleft"), "mt run forward left")
        self.assertEqual(A._words("trotforwardl"), "trot forward l")
        self.assertEqual(A._words("strafewleft"), "strafe left")
        self.assertEqual(A._words("howl"), "howl")

    def test_locomotion(self):
        self.assertEqual(role("WalkForward", loop=True), "walk_forward")
        self.assertEqual(role("RunForwardL", loop=True), "run_forward_left")
        self.assertEqual(role("WalkBackward", loop=True), "walk_backward")
        self.assertEqual(role("BackwardLeftSlow", "ww_walkbackwardleft", loop=True), "walk_backward_left")
        self.assertEqual(role("MTFastForward", "mtfastforward", loop=True), "run_forward")
        self.assertEqual(role("Left", "left", loop=True), "walk_strafe_left")
        self.assertEqual(role("SwimForward", loop=True), "swim_forward")

    def test_actions(self):
        self.assertEqual(role("TurnCannedL180"), "turn_left_180")
        self.assertEqual(role("TurnCannedR90[Mirrored]", "turncannedl90", mirror=True), "turn_right_90")
        self.assertEqual(role("TurnLoopingLeft", loop=True), "turn_left_loop")
        self.assertEqual(role("TurnCannedL180Flee"), "turn_left_180_flee")
        self.assertEqual(role("GetUpRight", "getupl", mirror=True), "getup_right")
        self.assertEqual(role("DeathPose", "death", states=["R:DeathState"], events=["deathStart"]), "death")
        self.assertEqual(role("StaggerBackLarge"), "stagger_back_large")
        self.assertEqual(role("Recoil"), "recoil")
        self.assertEqual(role("AggroWarning1"), "warn")
        self.assertEqual(role("Attack1", events=["attackStart_Attack1"]), "attack")
        self.assertEqual(role("AttackPowerForward", events=["attackStart_ForwardPower"]), "attack_power")
        self.assertEqual(role("Attack_ReleaseSpit", "attack_releasespit", events=["attackStart_Spit"]),
                         "attack_ranged")

    def test_reversal_is_no_gait(self):
        self.assertEqual(A.role_of(use("RunForward", "reversalrun", loop=True)), ("", {"skip": "reversal"}))

    def test_idles(self):
        self.assertEqual(role("Main_Idle", "mt_idle", loop=True), "idle")
        self.assertEqual(role("CombatIdle", loop=True), "idle_combat")
        self.assertEqual(role("IdleShake", "idleshake"), "flavor")

    def test_not_converted(self):
        for u, why in ((use("Paired_1HMKillMoveBearA"), "paired"), (use("Mag_FF_LH_In"), "magic"),
                       (use("CLIP_BigAah", "phoneme_bigaah"), "speech"), (use("1HMEquip"), "weapon")):
            got, extra = A.role_of(u)
            self.assertEqual((got, extra["skip"]), ("", why), u.name)

    def test_best_first(self):
        found, lost = A.roles([use("WalkFastForward", "walkforward", loop=True, speed=1.75),
                               use("WalkForward", loop=True, speed=1.5), use("Nonsense")])
        self.assertEqual([(e["clip"], e["name"]) for e in found["walk_forward"]], [("walkforward", "WalkForward")])
        self.assertEqual([u.name for u in lost], ["Nonsense"])
        self.assertEqual(A.roles([use("WalkForward")], have=lambda c: False)[0], {})

    def test_turns_that_do_not_turn(self):
        uses = [use("TurnCannedL90"), use("TurnLoopingLeft", "turnloopingl", loop=True),
                use("TurnLoopingRight", "turnloopingl", mirror=True, loop=True)]
        found, _ = A.roles(uses, yaw={"turncannedl90": 0.1, "turnloopingl": 90.0})      # the bear
        self.assertNotIn("turn_left_90", found)
        self.assertIn("turn_left_loop", found)
        self.assertIn("turn_right_loop", found)
        self.assertEqual(A.pick(found, "turn_right_loop")[0]["mirror"], True)


class SlotTests(unittest.TestCase):
    def test_choices(self):
        found = A.prepare(A.roles([
            use("Attack2", events=["attackStart_Attack2"]), use("Attack1", events=["attackStart_Attack1"]),
            use("AttackLeft1", events=["attackStart_AttackLeft1"]),
            use("AttackPowerForward", events=["attackStart_ForwardPower"]),
            use("AttackPowerStanding", events=["attackStart_StandingPower"])])[0])
        clip = lambda c: [e["clip"] for e in A.pick(found, c)]  # noqa: E731
        self.assertEqual(clip("attack")[0], "attack1")                   # in their own numbering, sided ones last
        self.assertEqual(clip("attack#1"), ["attack2"])
        self.assertEqual(clip("attack@left"), ["attackleft1"])
        self.assertEqual(clip("attack_power!moving"), ["attackpowerforward"])
        self.assertEqual(clip("attack_power!standing"), ["attackpowerstanding"])
        self.assertEqual(clip("attack#9"), [])

    def test_mirrored_slot(self):
        found, _ = A.roles([use("Idle", loop=True), use("TurnCannedL90"),
                            use("TurnCannedR90[Mirrored]", "turncannedl90", mirror=True)])
        s = A.fill_slots("quadrupeda", found)
        self.assertIn(("relaxed_turninplace_left90", "turncannedl90"), s["clips"])
        right = dict(s["mirrored"])
        self.assertEqual(dict(s["clips"])[right["relaxed_turninplace_right90"]], "turncannedl90")
        self.assertIn("walkforward", s["missing"])

    def test_flavours_stay_standing(self):
        found = A.prepare(A.roles([use("Idle_Shake"), use("Idle_SitDown"), use("Idle_LayLoop")])[0])
        self.assertEqual([e["clip"] for e in found["flavor"]], ["idle_shake"])


def body(legs, hips=1.0, foot=0.02):
    """names, parents, points of a body with `legs` legs (two joints and two toes each) in left / right pairs."""
    names, parents, pts = ["Root", "Pelvis", "Head"], [-1, 0, 1], [(0, 0, 0), (0, 0, hips), (0, 1, hips)]
    for k in range(legs):
        x, y = (-0.2 if k % 2 else 0.2), (k // 2) * 0.3
        base = len(names)
        names += [f"leg{k}", f"shin{k}", f"toe{k}a", f"toe{k}b"]
        parents += [1, base, base + 1, base + 1]
        pts += [(x, y, hips * 0.9), (x, y, hips * 0.5), (x * 1.1, y + 0.1, foot), (x * 0.9, y + 0.1, foot)]
    return names, parents, pts


class BodyTests(unittest.TestCase):
    def test_feet(self):
        for n in (2, 4, 6, 8):
            names, parents, pts = body(n)
            self.assertEqual(len(A.feet(names, parents, pts, 1)), n)     # toes join into one foot
        names, parents, pts = body(6, hips=5.0, foot=1.2)                # the netch: tentacles well off the ground
        self.assertEqual(A.feet(names, parents, pts, 1), [])

    def test_best_pose(self):
        names, parents, up = body(4)
        bear = [p if "0" not in n and "1" not in n else (p[0], p[1], p[2] + 1) for n, p in zip(names, up)]
        self.assertEqual(len(A.feet(names, parents, bear, 1)), 2)        # standing up, front paws in the air
        self.assertEqual(len(A.standing_feet(names, parents, [bear, up], 1)), 4)

    def test_template(self):
        walks = A.RACE_WALKS
        self.assertEqual(A.choose_template(4, walks, 5, 0.8)[0], "quadrupeda")
        self.assertEqual(A.choose_template(2, walks, 0, 0.29)[0], "critter")
        self.assertEqual(A.choose_template(4, walks, 8, 0.4)[0], "quadrupeda")   # the skeever bites
        self.assertEqual(A.choose_template(2, walks, 9, 1.1)[0], "bipeda")
        self.assertEqual(A.choose_template(6, walks, 5, 0.3)[0], "hexapoda")
        self.assertEqual(A.choose_template(8, walks, 5, 0.3)[0], "octopedea")
        self.assertEqual(A.choose_template(2, walks | A.RACE_FLIES, 9, 3.0)[0], "flyera")
        self.assertEqual(A.choose_template(0, A.RACE_SWIMS, 4, 0.2)[0], "swimmera")
        self.assertEqual(A.choose_template(0, walks, 4, 1.5)[0], "floatera")

    def test_mirror_partners_by_position(self):
        names, parents, pts = body(4)
        rel = [np.subtract(p, pts[q]) if q >= 0 else np.array(p, float) for p, q in zip(pts, parents)]
        q = np.tile([0.0, 0.0, 0.0, 1.0], (len(names), 1))
        cr = C.CreatureRig(names, parents, np.array(rel, float), q, list(range(len(names))), 0, 1)
        m = C.mirror_partners(cr)
        at = names.index
        self.assertEqual(m[at("Head")], at("Head"))
        for a, b in (("leg0", "leg1"), ("shin2", "shin3"), ("toe0a", "toe1a"), ("toe2b", "toe3b")):
            self.assertEqual((m[at(a)], m[at(b)]), (at(b), at(a)))
        # a bone hanging off one side leans the trunk's middle over: the legs still pair
        lop = list(pts) + [(1.5, 0, 1.0)] * 3
        rel = [np.subtract(p, lop[q]) if q >= 0 else np.array(p, float) for p, q in zip(lop, parents + [1, 1, 1])]
        more = C.CreatureRig(names + ["x1", "x2", "x3"], parents + [1, 1, 1], np.array(rel, float),
                             np.tile([0.0, 0.0, 0.0, 1.0], (len(lop), 1)), list(range(len(lop))), 0, 1)
        self.assertEqual(C.mirror_partners(more)[:len(m)], m)
        # names that say nothing, or the wrong side, do not matter; by name alone nothing here pairs
        self.assertEqual(C.rig_fields(cr)[0], list(range(len(names))))
        self.assertEqual(C.rig_fields(cr, by_position=True)[0], m)

    def test_lie_height(self):
        rng = np.random.default_rng(1)
        barrel = np.stack([rng.uniform(-0.3, 0.3, 4000), rng.uniform(-1, 1, 4000), rng.uniform(0.7, 1.2, 4000)], 1)
        legs = np.stack([rng.uniform(-0.9, 0.9, 900), rng.uniform(-1, 1, 900), rng.uniform(0, 0.4, 900)], 1)
        h = C.lie_height(np.concatenate([barrel, legs]), np.array([0, 0, 1.0]))
        self.assertAlmostEqual(h, 0.27, delta=0.02)                      # the barrel's half width, not the legs'


class TemperamentTests(unittest.TestCase):
    def kind(self, agg, conf, radius=0):
        return A.temperament([{"aggression": agg, "confidence": conf, "assistance": 1, "attack_radius": radius}])

    def test_kinds(self):
        self.assertEqual(self.kind(0, 4, 1500), ("predator", {"aggression": 1, "confidence": 4, "assistance": 1},
                                                 ["PredatorAFaction", "PlayerEnemyFaction"]))          # EncWolf
        self.assertEqual(self.kind(2, 4)[0], "predator")                                             # EncTroll
        self.assertEqual(self.kind(1, 4, 375)[0], "territorial")                                      # the mammoth
        self.assertEqual(self.kind(0, 0, 1500)[0::2], ("prey", ["PreyAFaction"]))                     # the deer
        self.assertEqual(self.kind(0, 0)[0::2], ("tame", ["PreyAFaction"]))                           # cow, chicken
        self.assertEqual(self.kind(0, 1)[0], "tame")                                                  # the horse
        self.assertEqual(self.kind(0, 3)[0], "neutral")
        self.assertEqual(A.temperament([{"factions": []}])[0], "neutral")                             # nothing known


class ProfileTests(unittest.TestCase):
    def info(self, **more):
        names, parents, pts = body(4)
        clips = ["mt_idle", "walkforward", "runforward", "turncannedl90", "attack1"]
        uses = [use("MT_Idle", loop=True), use("WalkForward", loop=True), use("RunForward", loop=True),
                use("TurnCannedL90"), use("TurnCannedR90[Mirrored]", "turncannedl90", mirror=True),
                use("Attack1", events=["attackStart_Attack1"])]
        return dict({"race": "BearBrownRace", "uses": uses, "have": set(clips), "names": names, "parents": parents,
                     "poses": [pts], "com": 1, "flags": A.RACE_WALKS, "height": 1.2, "yaw": {"turncannedl90": 90.0},
                     "npcs": [{"aggression": 0, "confidence": 4, "assistance": 2, "attack_radius": 1500}]}, **more)

    def test_profile(self):
        d, rep = A.make_profile(self.info(), 17)
        self.assertEqual(rep["status"], "ok")
        p = CP.from_dict(d)                                              # passes the hand-made profiles' checks
        self.assertEqual((p.name, p.display, p.template, p.form_slot), ("bearbrown", "Bear Brown", "quadrupeda", 17))
        self.assertTrue(p.generated)
        self.assertFalse(p.template_clips)
        self.assertEqual(p.height, 1.2)
        self.assertEqual(p.factions, ["PredatorAFaction", "PlayerEnemyFaction"])
        self.assertEqual(p.wild, "predator")
        self.assertEqual(p.turns["relaxed_turninplace_left30"], 30.0)
        self.assertEqual(p.turns["ready_turninplace_right180"], -180.0)
        self.assertEqual(dict(p.deaths)["death_left01"], -1)             # no death clip: fall-overs to each side
        self.assertEqual(dict(p.deaths)["death_right01"], 1)
        self.assertEqual(p.death_lie_m, "auto")

    def test_no_base_yet(self):
        names, parents, pts = body(8)
        d, rep = A.make_profile(self.info(names=names, parents=parents, poses=[pts]), 0)
        self.assertIsNone(d)
        self.assertIn("octopedea", rep["status"])

    def test_needs_to_move(self):
        d, rep = A.make_profile(self.info(uses=[use("MT_Idle", loop=True), use("Attack1")]), 0)
        self.assertIsNone(d)
        self.assertIn("no way to move", rep["status"])

    def test_slots_name_real_roles(self):
        """Every choice parses, and no template asks for the same descriptor twice."""
        for t, table in A.SLOTS.items():
            self.assertIn(t, CP.TEMPLATES)
            self.assertEqual(len({s for s, _c in table}), len(table))
            for _s, choices in table:
                for c in choices:
                    A.pick({}, c)

    def test_names(self):
        self.assertEqual(A.display_name("BearBrownRace"), "Bear Brown")
        self.assertEqual(A.display_name("DLC2BoarRace"), "Boar")
        self.assertEqual(A.display_name("FrostbiteSpiderRaceLarge"), "Frostbite Spider Large")


class ScriptTests(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("creature_auto_script", os.path.join(
            ROOT, "scripts", "npc", "creature_auto.py"))
        self.S = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.S)

    def test_slots_never_move(self):
        s = self.S.assign_slots(["B", "A", "Wolf"], {"Wolf": 1, "B": 16})
        self.assertEqual(s, {"Wolf": 1, "B": 16, "A": 17})

    def test_registry_matches_hand_made(self):
        import json
        with open(self.S.SLOTS_FILE, encoding="utf-8") as fh:
            kept = json.load(fh)
        self.assertEqual(len(set(kept.values())), len(kept))
        for race, p in self.S.hand_made().items():
            self.assertEqual(kept[race], p.form_slot)

    def npc(self, flags=0, template=0, aidt=None, race=5):
        u = lambda v: struct.pack("<I", v)  # noqa: E731
        acbs = bytearray(24)
        struct.pack_into("<H", acbs, 18, flags)
        subs = [(b"EDID", b"EncBear\0"), (b"ACBS", bytes(acbs)), (b"RNAM", u(race))]
        if template:
            subs.append((b"TPLT", u(template)))
        if aidt is not None:
            subs.append((b"AIDT", bytes(aidt[:6]) + bytes([aidt[6], 0]) + struct.pack("<3I", 0, 0, aidt[7])))
        return self.S.npc_info(subs, {})

    def test_ai_through_template(self):
        bear = self.npc(aidt=(0, 4, 50, 0, 0, 2, 1, 1500))
        cave = self.npc(flags=self.S.AI_DATA, template=1, aidt=(0, 0, 50, 0, 0, 0, 0, 0))
        self.assertNotIn("aggression", cave)                             # its own values do not count
        people = {1: bear, 2: cave}
        self.S.follow_templates(people)
        self.assertEqual((cave["confidence"], cave["attack_radius"]), (4, 1500))
        self.assertIsNone(self.npc(flags=self.S.TRAITS, template=1)["race"])
        self.assertEqual(self.npc(flags=self.S.TRAITS)["race"], 5)       # flags without a template mean nothing

    def test_typical(self):
        mk = lambda e: {"edid": e}  # noqa: E731
        npcs = [mk("AudioTemplateWolf"), mk("EncWolfRed"), mk("EncWolf"), mk("dunWolf"), mk("EncSummonWolf")]
        self.assertEqual(self.S.typical(self.S.real_npcs(npcs))["edid"], "EncWolf")


if __name__ == "__main__":
    unittest.main()
