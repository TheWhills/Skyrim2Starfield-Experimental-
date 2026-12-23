"""fo4sf.papyrus: Skyrim's Papyrus for Starfield (2026-12-14, owner: quests and scripted events), on made-up scripts."""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fo4sf import papyrus as P  # noqa: E402

SF = {
    "ScriptObject": "Scriptname ScriptObject Native Hidden\nFunction GotoState(string s) native\n"
                    "Event OnInit()\nEndEvent\nEvent OnTimer(int aiTimerID)\nEndEvent\n"
                    "Event OnHit(ObjectReference akTarget, ObjectReference akAggressor, Form akSource, bool abPower)\nEndEvent\n",
    "Form": "Scriptname Form extends ScriptObject Native Hidden\n",
    "ObjectReference": "Scriptname ObjectReference extends Form Native Hidden\nFunction Delete() native\n"
                       "Function SetOpen(bool abOpen = true) native\nint Function Get() native\n"
                       "float Function GetValue(ActorValue av) native\nEvent OnActivate(ObjectReference akActionRef)\nEndEvent\n",
    "Actor": "Scriptname Actor extends ObjectReference Native Hidden\nEvent OnDeath(ObjectReference akKiller)\nEndEvent\n",
    "Quest": "Scriptname Quest extends Form Native Hidden\nFunction SetStage(int i) native\n",
    "ReferenceAlias": "Scriptname ReferenceAlias extends Form Native Hidden\nEvent OnAliasInit()\nEndEvent\n"
                      "Event OnDeath(ObjectReference akKiller)\nEndEvent\n",
    "Game": "Scriptname Game Native Hidden\nActor Function GetPlayer() native global\n",
    "WwiseEvent": "Scriptname WwiseEvent extends Form Native Hidden\nint Function Play(ObjectReference r) native\n",
    "MQ106Script": "Scriptname MQ106Script extends Quest\n",
}
SKY = {
    "Form": "Scriptname Form Hidden\nFunction RegisterForUpdate(float f) native\n",
    "ObjectReference": "Scriptname ObjectReference extends Form Hidden\nfloat Function GetAV(string s) native\n",
    "Actor": "Scriptname Actor extends ObjectReference Hidden\nFunction UnlockWord(int w) native\n",
    "Quest": "Scriptname Quest extends Form Hidden\nFunction SetStage(int i) native\n",
    "ReferenceAlias": "Scriptname ReferenceAlias extends Form Hidden\n",
    "Game": "Scriptname Game Hidden\nFunction ShowTrainingMenu(Actor a) native global\nActor Function GetPlayer() native global\n",
    "Sound": "Scriptname Sound extends Form Hidden\nint Function Play(ObjectReference r) native\n",
}


class PapyrusTests(unittest.TestCase):
    def convert(self, name, text, **others):
        with tempfile.TemporaryDirectory() as d:
            for sub, files in (("sky", {**SKY, name: text, **others}), ("sf", SF)):
                os.mkdir(os.path.join(d, sub))
                for n, t in files.items():
                    with open(os.path.join(d, sub, n + ".psc"), "w", encoding="latin-1") as fh:
                        fh.write(t)
            lib = P.Library(os.path.join(d, "sky"), os.path.join(d, "sf"))
            self.notes = []
            self.missing = lib.missing()
            self.compat = P.compat_source(self.missing, lib)
            self.closure = P.closure([name], lib)
            return P.convert(name, lib, self.missing, self.notes)

    def test_a_name_starfield_has_too_goes_in_our_namespace(self):
        out = self.convert("MQ106Script", "Scriptname MQ106Script extends Quest\nMQ106Script Property MQ106Script Auto\n")
        self.assertIn("Scriptname Skyrim:MQ106Script extends Quest", out)
        self.assertIn("Skyrim:MQ106Script Property MQ106Script Auto", out)      # the property keeps its name

    def test_a_property_named_like_starfields_script_is_renamed_when_reached_into(self):
        """Starfield's compiler takes `MQ106Script.x` for its own script of that name (MS01Script, 2026-12-22)."""
        out = self.convert("A", "Scriptname A extends Quest\nB Property MQ106Script Auto\nFunction F()\n"
                                "MQ106Script.Market = 1\nEndFunction\n",
                           B="Scriptname B extends Quest\nint Property Market Auto\n")
        self.assertIn("Skyrim:B Property S2S_MQ106Script Auto", out)
        self.assertIn("\nS2S_MQ106Script.Market = 1", out)

    def test_ingredients_are_food_and_soul_gems_plain_things(self):
        out = self.convert("A", "Scriptname A extends Quest\nIngredient Property Root Auto\nSoulGem Property Gem Auto\n",
                           Ingredient="Scriptname Ingredient extends Form Hidden\n",
                           SoulGem="Scriptname SoulGem extends Form Hidden\n")
        self.assertIn("Potion Property Root Auto", out)
        self.assertIn("MiscObject Property Gem Auto", out)

    def test_actor_values_by_name_become_forms_and_comments_stay(self):
        out = self.convert("A", 'Scriptname A extends Quest\nFunction F(Actor a)\n; a.GetAV("Health")\n'
                                'float x = a.GetAV("Health")\nEndFunction\n')
        self.assertIn('a.GetValue(Skyrim:Compat.AV("Health"))', out)
        self.assertIn('; a.GetAV("Health")', out)

    def test_animation_events_go_by_our_graphs_names(self):
        out = self.convert("A", 'Scriptname A extends ObjectReference\nString Property openAnim = "open" Auto\nFunction F()\n'
                                'PlayAnimationAndWait(openAnim, "Opening")\nself.PlayAnimation("Close")\nEndFunction\n')
        self.assertIn('PlayAnimationAndWait(Skyrim:Compat.Anim(openAnim), "Opening")', out)
        self.assertIn('self.PlayAnimation(Skyrim:Compat.Anim("Close"))', out)
        self.assertIn('If asEvent == "open"\n        Return "S2SOpen"', self.compat)

    def test_update_becomes_a_timer(self):
        out = self.convert("A", "Scriptname A extends Quest\nEvent OnInit()\nRegisterForUpdate(5)\nEndEvent\n"
                                "Event OnUpdate()\nSetStage(10)\nEndEvent\n")
        self.assertIn("S2S_UpdateEvery(5)", out)
        self.assertRegex(out, r"Function S2S_OnUpdate\(\)\nSetStage\(10\)\nEndFunction")
        self.assertEqual(len(re.findall(r"Function S2S_OnUpdate\(\)", out)), 1)
        self.assertIn("Event OnTimer(int aiTimerID)", out)

    def test_an_update_asked_of_another_script(self):
        text = ('Scriptname A extends Quest\nQuest Property Q Auto\nFunction F()\nPlain p = Q as Plain\nClock c = Q as Clock\n'
                'p.RegisterForUpdate(5)\nc.RegisterForUpdate(6)\nGetOwningQuest().UnregisterForUpdate()\n(Q as Clock).UnregisterForUpdate()\nEndFunction\n')
        out = self.convert("A", text, Plain="Scriptname Plain extends Quest\nint Property N Auto\n",
                           Clock="Scriptname Clock extends Quest\nEvent OnUpdate()\nEndEvent\n")
        self.assertIn('Skyrim:Compat.CallTime(p, "S2S_UpdateEvery", 5)', out)      # Plain has no such function
        self.assertIn("c.S2S_UpdateEvery(6)", out)
        self.assertIn('Skyrim:Compat.CallNone(GetOwningQuest(), "S2S_UpdateStop")', out)
        self.assertIn("(Q as Skyrim:Clock).S2S_UpdateStop()", out)

    def test_an_event_written_as_a_function(self):
        out = self.convert("A", "Scriptname A extends ObjectReference\nFunction OnInit()\nint var = 1\nvar += 1\nEndFunction\n"
                                "Function OnUpdate()\nEndFunction\nFunction Mine()\nEndFunction\n")
        self.assertIn("Event OnInit()\nint S2S_var = 1\nS2S_var += 1\nEndEvent", out)
        self.assertEqual(out.count("Function S2S_OnUpdate()"), 1)
        self.assertIn("Function Mine()\nEndFunction", out)

    def test_an_update_event_called_on_an_engine_type(self):
        out = self.convert("A", "Scriptname A extends Quest\nFunction F(ObjectReference r)\nr.OnUpdate()\nOnUpdate()\nEndFunction\n")
        self.assertIn('Skyrim:Compat.CallNone(r, "S2S_OnUpdate")\nS2S_OnUpdate()\n', out)

    def test_a_wider_event_parameter_is_cast_back(self):
        out = self.convert("A", "Scriptname A extends ReferenceAlias\nEvent OnDeath(Actor akKiller)\nakKiller.Delete()\nEndEvent\n")
        self.assertIn("Event OnDeath(ObjectReference S2S_akKiller)", out)
        self.assertIn("Actor akKiller = S2S_akKiller as Actor", out)

    def test_a_hit_is_asked_for_and_its_parameters_go_by_name(self):
        out = self.convert("A", "Scriptname A extends ObjectReference\nEvent OnHit(ObjectReference akAggressor, Form akSource)\n"
                                "EndEvent\n")
        self.assertIn("Event OnHit(ObjectReference akTarget, ObjectReference akAggressor, Form akSource, bool abPower)", out)
        self.assertEqual(out.count("RegisterForHitEvent(Self)"), 2)             # at the start and again after each hit
        self.assertRegex(out, r"Event OnInit\(\)\n\s+S2S_Register\(\)")

    def test_an_actors_event_on_an_object_script_is_a_remote_event(self):
        out = self.convert("A", "Scriptname A extends ObjectReference\nEvent OnDeath(Actor akKiller)\nEndEvent\n")
        self.assertIn("extends ObjectReference", out)                           # it may be attached to a door as well
        self.assertIn("Event Actor.OnDeath(Actor akSender, ObjectReference S2S_akKiller)", out)
        self.assertIn('RegisterForRemoteEvent((Self as ObjectReference) as Actor, "OnDeath")', out)

    def test_a_function_without_twin_is_logged_not_lost(self):
        out = self.convert("A", "Scriptname A extends Quest\nFunction F()\nGame.GetPlayer().UnlockWord(3)\n"
                                "Game.ShowTrainingMenu(None)\nEndFunction\n")
        self.assertIn("Skyrim:Compat.actor_UnlockWord(Game.GetPlayer(), 3)", out)
        self.assertIn("Skyrim:Compat.game_ShowTrainingMenu(None)", out)
        self.assertIn("Function actor_unlockword(actor akSelf, int w) global", self.compat)
        self.assertTrue(any("unlockword" in n for n in self.notes))

    def test_state_of_another_script(self):
        out = self.convert("A", 'Scriptname A extends Quest\nB Property Other Auto\nObjectReference Property Thing Auto\n'
                                'Function F()\nOther.GotoState("x")\nThing.GotoState("y")\nGotoState("z")\nEndFunction\n',
                           B="Scriptname B extends ObjectReference\n")
        self.assertIn('Other.S2S_GotoState("x")', out)
        self.assertIn('Skyrim:Compat.CallText(Thing, "S2S_GotoState", "y")', out)
        self.assertIn('\nGotoState("z")', out)
        self.assertEqual(self.closure, ["a", "b"])

    def test_an_engine_function_of_its_own_is_renamed(self):
        lever = ("Scriptname Lever extends ObjectReference\nFunction SetOpen(bool b = true)\nEndFunction\n"
                 "Event OnActivate(ObjectReference r)\nSetOpen(false)\nself.SetOpen()\nEndEvent\n")
        out = self.convert("Lever", lever)
        self.assertIn("Function S2S_SetOpen(bool b = true)", out)
        self.assertIn("S2S_SetOpen(false)", out)
        self.assertIn("self.S2S_SetOpen()", out)
        other = self.convert("User", "Scriptname User extends ObjectReference\nLever Property L Auto\n"
                             "Function F(ObjectReference r)\nL.SetOpen()\n(r as Lever).SetOpen()\nr.SetOpen()\n"
                             "EndFunction\n", Lever=lever)
        self.assertIn("L.S2S_SetOpen()", other)
        self.assertIn("(r as Skyrim:Lever).S2S_SetOpen()", other)
        self.assertIn("r.SetOpen()", other)                   # the engine's, on an ObjectReference
        prop = self.convert("P", "Scriptname P extends ObjectReference\nint Property N\n  int Function Get()\n"
                            "    Return 1\n  EndFunction\nEndProperty\n")
        self.assertIn("int Function Get()", prop)               # a property's accessor, not the engine's Get

    def test_a_kept_stage_script_is_a_quest_until_it_is_used(self):
        stages = "Scriptname QF_K_01 extends Quest Hidden\nbool Property Done Auto\nFunction Check()\nEndFunction\n"
        out = self.convert("Key", "Scriptname Key extends ReferenceAlias\nQuest Property Q Auto\n"
                           "QF_K_01 Property Mine Auto Hidden\nEvent OnDeath(Actor a)\n  Mine = Q as QF_K_01\n"
                           "  Mine.Done = True\n  self.Mine.Check()\n  F(Mine)\nEndEvent\n"
                           "Function F(QF_K_01 x)\n  x.Check()\nEndFunction\n"
                           "Function G()\n  QF_K_01 Mine = Q as QF_K_01\n  Mine.Check()\nEndFunction\n", QF_K_01=stages)
        self.assertIn("Quest Property Mine Auto Hidden", out)
        self.assertIn("  Mine = Q as Skyrim:QF_K_01\n", out)
        self.assertIn("  (Mine as Skyrim:QF_K_01).Done = True\n", out)
        self.assertIn("  (Mine as Skyrim:QF_K_01).Check()\n", out)
        self.assertIn("  F((Mine as Skyrim:QF_K_01))\n", out)
        self.assertIn("Function F(Skyrim:QF_K_01 x)\n  x.Check()", out)         # only what a script keeps
        self.assertIn("  Skyrim:QF_K_01 Mine = Q as Skyrim:QF_K_01\n  Mine.Check()", out)
        self.assertTrue(any("Mine" in n for n in self.notes))

    def test_a_kept_script_of_another_kind_stays(self):
        out = self.convert("Key", "Scriptname Key extends ReferenceAlias\nBoss Property B Auto\nEvent OnDeath(Actor a)\n"
                           "  B.Go()\nEndEvent\n", Boss="Scriptname Boss extends Quest\nFunction Go()\nEndFunction\n")
        self.assertIn("Skyrim:Boss Property B Auto", out)
        self.assertIn("  B.Go()", out)

    def test_a_race_is_never_set_to_none(self):
        out = self.convert("W", "Scriptname W extends Actor\nRace Property Wolf Auto\nReferenceAlias Property A Auto\n"
                           "Function F(ObjectReference r)\n  (r as Actor).SetRace(Wolf)\n  A.GetActorRef().SetRace()\n"
                           "  SetRace(Wolf)\nEndFunction\n")
        self.assertIn("  Skyrim:Compat.SetRace((r as Actor), Wolf)\n", out)
        self.assertIn("  Skyrim:Compat.SetRace(A.GetActorRef())\n", out)
        self.assertIn("  Skyrim:Compat.SetRace(Self, Wolf)\n", out)
        body = self.compat.split("Function SetRace(")[1].split("EndFunction")[0]
        self.assertEqual(body.count(".SetRace("), 1)
        self.assertIn("If own && own != akOn.GetRace()\n        akOn.SetRace(own)", body)

    def test_essential_is_said_to_the_person_not_to_the_base_record(self):
        out = self.convert("E", "Scriptname E extends Actor\nActorBase Property B Auto\nReferenceAlias Property A Auto\n"
                           "Function F(ObjectReference r)\n  A.GetActorRef().GetActorBase().SetEssential(false)\n"
                           "  (r as Actor).GetLeveledActorBase().SetProtected()\n  GetActorBase().SetEssential()\n"
                           "  B.SetEssential(false)\n  B.SetProtected()\n  Actor x = r as Actor\n"
                           "  ((x.GetBaseObject())as ActorBase).SetEssential(false)\nEndFunction\n")
        self.assertIn("  A.GetActorRef().SetEssential(false)\n", out)
        self.assertIn("  (r as Actor).SetProtected(True)\n", out)
        self.assertIn("  SetEssential(True)\n", out)
        self.assertIn("  Skyrim:Compat.SetEssential(B, false)\n", out)
        self.assertIn("  Skyrim:Compat.SetProtected(B)\n", out)
        self.assertIn("  Actor x = r as Actor\n  Skyrim:Compat.SetEssential(((x.GetBaseObject())as ActorBase), false)\n", out)
        self.assertNotIn("akBase.Set", self.compat)

    def test_sound_is_a_wwise_event(self):
        out = self.convert("A", "Scriptname A extends Quest\nSound Property Boom Auto\n")
        self.assertIn("WwiseEvent Property Boom Auto", out)


if __name__ == "__main__":
    unittest.main()
