# NPC schedules: Skyrim AI packages -> Starfield (started 2026-11-08)

Owner: "I'd like to go ahead and try an NPC with their schedule". First NPC: Orgnar (Sleeping Giant Inn), whose day
stays inside the inn. Prerequisites done: the inn converted with its navmesh, registered in NAVI, load doors with
XNDP (docs/terrain/exterior-navmesh.md); Ralof paths through Riverwood in game.

## Format (xEdit wbDefinitionsTES5 / wbDefinitionsSF1, read 2026-11-08: supported)
Both games' PACK records have the same shape: PKDT flags / type (18 package, 19 template), PSDT schedule (month, day
of week, date, hour, minute, duration in minutes), PKCU (input count, template, version), data inputs (ANAM type +
CNAM / PLDT / PTDA / STSC value, UNAM index + BNAM name), XNAM group, a template's procedure tree. Differences: PLDT
radius int (Skyrim) vs float + collection index (Starfield); Starfield adds FLAV. An NPC's PKID list runs top-down:
the first package whose schedule and conditions fit wins.

## Plan
1. `scripts/npc/package_survey.py` (this step): Orgnar's packages, templates, inputs (references resolved to base
   object / cell), where he stands, what he owns in the inn; Starfield's package templates with their inputs and use
   counts, matched to Skyrim's by EditorID.
2. Translate: each package -> Starfield PACK with the same schedule, the matched Starfield template, inputs remapped
   (Skyrim cell -> our cell, Skyrim reference -> our placed reference via source_map.json).
3. Place Orgnar in the converted inn (ACHR in FO4Port.esm, his face / outfit from the test NPC pipeline).
4. Furniture: the inn's beds / chairs / counter are statics in our conversion; sleeping, sitting and leaning need
   Starfield furniture (FURN with markers) or idle markers. Sandbox alone works without them.

## Orgnar (survey 2026-11-08, owner's run)
One package, OrgnarWorkInn0x24, all day (no schedule), Skyrim template SandboxWorking (travel, unlock doors, sandbox),
speed Run(2), values in UNAM order [0, 14, 1, 3, 4, 5, 6, 31, 7, 25, 27, 29]: Location = near XMarker 000BD056
(in the inn) radius 256 units (3.66 m); Unlock On Arrival no; Allow Eating yes; Sleeping no; Conversation yes; Idle
Markers yes; Sitting no; Special Furniture yes; Wandering no; Preferred Path no; Ride Horse no; Energy 1.0. Placed at
(-1312.8, 18.3, 0) in RiverwoodSleepingGiantInn; owns CounterBarLeanMarker (FURN) 0006DEB4.
Starfield: 122 package templates; Sandbox (00002CB1, 577 uses) has the same procedures (Travel, UnlockDoors, Sandbox)
and inputs by name (Location at 2, Unlock on Arrival? 12, Allow Eating 5, ... Energy 18).

## Step 2 (2026-11-08): make_schedule.py + PluginSpike ACTORS
`scripts/npc/make_schedule.py` writes <work>/actors.json: Skyrim template -> Starfield (SKY_TO_SF, else same EditorID),
inputs matched by normalized name, near-reference locations with the Skyrim ref and its spot. PluginSpike (ACTORS env):
a copy of the first vanilla package using that template (all other inputs keep vanilla values), schedule / speed from
Skyrim, conditions / quest / scripts dropped; the referenced ref -> our placed copy, else a Starfield XMarker (0x3B,
assumed as in Skyrim / FO4: unverified) placed persistent at its spot; radius written as float bits (xEdit SF1 says float;
Mutagen keeps u32; PluginSpike prints the vanilla value both ways). NPC: copy of face_fit's vanilla template for that NPC
(faces.json), name, packages = ours, AI-package template flag cleared, scripts dropped; placed as a persistent ACHR.
Not yet: his face / hair / outfit (the test NPC lives in S2SFaceTest.esm, an MO2 plugin), furniture (the bar-lean
marker is a static here), dialogue / vendor. `riverwood_doors.ps1 -Actors Orgnar` ran it (now all twelve adults by
default, 2026-11-15).

## Delphine and Embry (survey 2026-11-08) and the rules that came from them
Delphine: 14 packages, the first ones from the main quest (Sky Haven Temple practice / sandbox / sleep, return to
Riverwood) before her inn routine (DelphineInnServices6x18 SandboxAndKeepEyeOn, Eat 6 and 18, DelphineSleep0x6,
DefaultSandboxEditorLocation512NoWeapons). Embry: Sleep 0-7, Eat 7-8, Loiter 8-17 (Sandbox), inn 17-1 (Sandbox),
Patrol (default). make_schedule.py now: leaves out packages with conditions or an owner quest (their conditions are
not converted, and the first matching package wins: unconditioned quest packages would take over;
`--keep-conditioned` keeps them); leaves out packages whose location is outside the batch's interiors (Embry's daytime
loiter outside, until NPCs go outdoors); Skyrim Eat (no Starfield template) -> Sandbox with Allow Eating / Sitting on.

## First build with packages (owner's run 2026-11-08)
PluginSpike compiled and wrote Orgnar (1 package), Delphine (5: Eat 6 / 18, InnServices 6-18 SandboxAndKeepEyeOn,
Sleep 0-6, default sandbox) and Embry (4: Sleep 0-7, Eat 7-8, inn 17-1, Patrol default) into FO4Port.esm.
**Verified:** Starfield's PLDT radius is a float: the vanilla packages copied hold raw bits 40A00000 (5.0) and 40400000
(3.0). Vanilla NPC copies: ChargenPresetFemale04_Swap (030764, Ralof's face_fit template) for the men,
ChargenPresetFemale04 (050569) for Delphine. In-game behaviour: unverified.

## First in-game look (owner, 2026-11-08)
All three NPCs walked around the room; Orgnar did not keep to the bar. Reading: none of their packages ran, so each
fell back to its vanilla copy's default (an NPC wanders when no package in its list can run) (supported). Suspects:
the vanilla packages copied were the first users of each template, some owned by quests with alias inputs, made
invalid when the quest was dropped; and the XMarker 0x3B, assumed. Changed: PluginSpike copies a vanilla package with
no owner quest / scripts / conditions / alias inputs (prints which), make_schedule.py looks XMarker up in
Starfield.esm. Also: the inn's room doors were solid statics NPCs walked into (navmesh passes through); non-load doors
are now left out (open doorways; INNER_DOORS=static keeps them) until doors that open are converted.
In game check: select the NPC, `getiscurrentpackage <package id>` (ids printed by the build).
Owner, same evening: Orgnar "stood behind the bar for a second and then left". Reading (supported): his package ran,
but with wandering off and only furniture / idle markers allowed, his sandbox found nothing to use within 3.66 m (the
bar-lean marker and every chair / bed are statics here), so he left it. make_schedule.py now turns Allow Wandering on
for Starfield sandbox packages (inside their radius) until furniture is converted (`--keep-furniture-only` to keep
Skyrim's setting).
In game (owner, 2026-11-08, Orgnar selected): `getiscurrentpackage 05000E64` (our package) = 0, `getdistance` to the
bar marker 4.86 m, `getcurrentaiprocedure` = -1 (no procedure); `getcurrentaipackage` does not exist in Starfield's
console. Verified: his package does not run. The Sandbox template's Sandbox and Travel branches both read input 2
(survey PKC2), the one we fill. Next build: the vanilla package copied is preferably one located "near editor
location", and is also added unchanged after ours as an A/B (ACTOR_AB=0 to leave out): vanilla runs -> our edits break
ours; neither runs -> the NPC copy (a ChargenPreset NPC) does not run packages.
Control (owner, New Atlantis): a vanilla guard (NAGuard05Ref) reports `getcurrentaiprocedure` 11. Correction (same
day): a vanilla bartender who keeps to her bar (Nyssa Marcano) also reports -1, so -1 is not evidence of "no AI
procedure"; the earlier "verified" was wrong. `getiscurrentpackage <id>` is the check that stands. Suspect: the
NPC copied is a ChargenPreset record (flag IsCharGenFacePreset 0x4; maybe SimpleActor). PluginSpike now clears both on
the copy and prints the flags before / after, the template-actor flags and the default template.

## Cause found: the schedule month (2026-11-08)
Compared with NPC Routines Expanded (ShopkeeperSchedules.esm, owner's attachment: 297 working Starfield packages on 117
vanilla NPC overrides, added to their PKID lists). Every one of its packages, the always-on ones too, has PSDT month 0,
day of week -1, date 0; the always-on ones hour -1, minute -1, duration 0 (ours had the same apart from the month).
xEdit (wbDefinitionsCommon.pas wbPackagePSDTMonthValueToStr / wbPACKDateAfterLoad) stores the month one higher in records
of form version >= 122: 0 = any month, 1 = January. Starfield records are version 582 (the mod's PACK / NPC_ headers);
Skyrim's are below 122, where -1 = any. Mutagen writes ScheduleMonth raw (Package.xml Int8). So we wrote Skyrim's -1
into Starfield packages, which is no month at all, and none of our packages could ever be picked (verified: format and
the mod; the in-game result is the next test). That fits what the owner saw: every NPC fell through to the unchanged
vanilla package appended after ours (a near-editor-location sandbox), i.e. walked around the room.
Fixed: make_schedule.sf_schedule writes month + 1 (Skyrim's kept as skyrim_schedule); PluginSpike prints the month it
wrote next to the vanilla package's. Also Energy: the mod's sandboxes use 0.1-0.8 (186 of 191), Skyrim's scale is 0-100
(vanilla 50), so Skyrim's value x 0.01 (supported). **Corrected 2026-11-16** (owner's energy_survey.py on Starfield.esm,
verified): Starfield's own Sandbox packages use 50 in 519 of 577 (the rest 0-60, a few 200 / 500), Sleep and
SandboxAndKeepEyeOn 50: the same 0-100 scale as Skyrim's. Our 0.5 was next to no energy (Hilde never left her chair,
Alvor his standing spot); Skyrim's value is now kept as is.
In game: Orgnar selected, `getiscurrentpackage 05000E64` should now be 1; before the rebuild `getiscurrentpackage
0000268B` (the appended vanilla one) should be 1, which would confirm the fall-through.
Verified in game (owner, 2026-11-08 rebuild, build printed "schedule month 0"): Orgnar behind the bar,
`getiscurrentpackage 05000E64` = 1. The month was the cause. Next: furniture / idle markers (bar-lean marker, chairs,
beds) so the packages have something to use and the NPCs animate.

## Their own faces, hair, outfits and voices (2026-11-08)
Owner: "get them working like the others. with their voices, and see them in their schedules spots". face_fit.py
--test-plugin already makes each fitted NPC a real record in S2SFaceTest.esm (face dials, Skyrim hair / beard from
S2SSkyrimHairs.esm, outfit from S2SArmorTest.esm, Skyrim name, voice type with its Skyrim greetings; the greetings are
conditioned GetIsID on that record, npc_voice.py). A copy would lose the greetings (new FormID), so PluginSpike now
OVERRIDES that record (packages, AI flags as before) and places it; make_schedule.py writes "face_npc" (plugin, path,
form id from faces.json) when the NPC has its own test NPC, else notes it and the generic copy stays. ACTOR_LOOK=generic
for the old copy (A/B). FO4Port.esm then masters S2SFaceTest.esm and its masters (MO2 mods: FO4Port.esm must load after
them). face_fit numbers its NPCs by position: rebuild FO4Port.esm after every face_fit run.

## First look with their own looks (owner, 2026-11-08)
Orgnar's outfit good. Embry: shirt missing (bare chest cut where the skin piece ends), pants / boots / bracers show.
gear_fit.json (verified): his Skyrim farm clothes are one armor (farmerrobe_1.nif) with two shapes, robemorph (shirt)
and Pants, and both got that armor's Starfield slots [3, 5]; Orgnar's one-shape torso on [3, 5] showed whole.
Reading (supported): one addon per biped slot, the later one wins. gear_fit now gives each written part slots of its
own (distinct_slots: a part whose slots are taken moves to a free Vis Only slot 10-12 / 14-15).
Delphine: the dress Ysolda wears cleanly came through at the shoulders. faces.json (verified): Delphine's test NPC was
copied from CF_KlaudiaSwist (picked by skin tone), Ysolda's from ChargenPresetFemale04; outfits follow only the three
weight sliders. face_fit now gives every test NPC the body (MWGT, MRSV) of ChargenPresetFemale04_Swap (male) /
ChargenPresetFemale04 (female), the bodies the outfits were checked on (--body-npc to choose, 'none' for the
template's). In game unverified.

Second look (owner, 2026-11-09, after the fixed body): Embry's outfit good. Delphine's dress still shows skin on both
shoulders, now with the same body (MWGT of ChargenPresetFemale04) as Ysolda, so the body is ruled out (verified,
faces.json). The bare areas follow the stitched patches of the texture, not the body's shape: reading (supported, not
verified): the diffuse alpha is low in those patches and our material keeps Skyrim's alpha test, or Delphine's outfit
is a different mesh / texture variant than Ysolda's. scripts/armor/outfit_probe.py measures both (queue step 6b).
outfit_probe (owner's run, verified): both wear ClothesFarmClothes04, the same robef_1.nif, the same texture, no
alpha test, no alpha under the threshold anywhere: the texture hypothesis is dropped too. What differs is where each
was seen: Ysolda spawned from S2SFaceTest.esm, Delphine as FO4Port.esm's copy of her face-test NPC (Mutagen DeepCopy
in dotnet/PluginSpike at build time). Reading (supported): that copy is from before the body fix (Riverwood not rebuilt
after face_fit) or does not carry the body fields through. scripts/npc/npc_record_diff.py compares the two records.
npc_record_diff (owner's run, verified): FO4Port.esm's Delphine has MWGT [0.22, 0, 0] (CF_KlaudiaSwist's body) where
S2SFaceTest.esm now has [0.09, 0, 0] (ChargenPresetFemale04's), and both her and Orgnar's face dials (FMSI / FMRS)
differ: the Riverwood build is from the face_fit run before. The copy itself carries MWGT through (PKID differs as
expected: the build adds the packages). Fix: rebuild Riverwood after every face_fit run (as documented).
After the rebuild (owner, 2026-11-09, verified in game): Delphine still bare on the shoulder tops, Ysolda next to
her clean. Same Skyrim outfit (0009D5DF), mesh and texture, same body now; but each NPC has its own gear_fit
conversion in S2SArmorTest.esm (S2S_Ysolda_outfit_Outfit 03000811, S2S_Delphine_outfit_Outfit 030009C1), made in
different runs with different fit code. Next: refit Delphine's with today's gear_fit (as Embry's, which fixed his
shirt); outfit_probe now also lists each shape's openings and whether Skyrim's own body piece lies under them.
Lasting fix: step 9's clothes as items, one conversion per Skyrim outfit shared by everyone wearing it.
Refit with today's code (owner, 2026-11-09): still round bare patches on the shoulder tops. Owner: Ysolda's dress was
made before the iron-armour changes. Of those, the 2026-11-08 armpit change matches (verified in code, in game
unverified): gear_fit.armpits kept every body vertex within 8 cm of the torso / arm weight seam in the skin piece, and
that seam rings the whole shoulder, so the shoulder top was skin under a tight sleeve. Now only the lower half of each
side's seam and the body no higher than it.
Refit with that (owner, 2026-11-09): shoulder tops clean; a jagged bare patch left on the back of the upper arm under
the sleeve, still the armpit band. Now armpit skin on the arm (body arm share >= 0.5) is dropped where gear lies
tight over it (SKIN_UNDER_DEPTH or under the skin): a sleeve moves with the arm, so nothing opens there; the
torso-side armpit stays for armholes.
Owner, 2026-11-09 after that refit: Delphine's outfit fixed (verified in game).






## Readiness across the batch (2026-11-09; offline checks only)
scripts/npc/schedule_readiness.py runs make_schedule's own package conversion as a dry run for every NPC placed in
the batch's cells: per NPC the packages converted or left out and why (conditions / quest-owned, a location outside
the converted cells, no Starfield template, ...), the furniture kinds its packages point at (make_furniture's
kinds, "static" when there is none), whether face_fit made its face-test NPC (a faces.json `test_npc` that is a
string is the reason none was made), a status (ready / partial / blocked) and the -Actors list for
riverwood_doors.ps1. Writes readiness.json / readiness.md. To scale from three NPCs to the whole of Riverwood.

## Outdoors: in and out of the houses (2026-11-12)

Owner: "convert outside stuff, so that they can walk around Riverwood, go inside and outside". Until now a package
whose location was a reference outside the batch's interiors (Alvor's forge, Gerdur's mill, the market stalls) was
left out. make_schedule.py --exterior DIR (riverwood_doors.ps1 passes its -Exterior, the staged exterior with
formids.json) now keeps it when that reference's Skyrim cell holds references that were converted into the exterior:
the location becomes `near_exterior_reference` (its Skyrim spot, cell "exterior"). PluginSpike puts one XMarker per
such reference in the exterior world's persistent cell (ExtPos: the overlay frame, as the exterior load doors) and
points the package at it; the load doors (verified both ways) and the exterior navmesh carry the NPC between.
Without --exterior nothing changes (tests/test_make_schedule.py ExteriorTests). Unverified: the C# was not compiled
here (no NuGet access); whether the AI paths out through the converted doors in game. Still left out: packages near a
reference in an exterior cell that was not converted, and NPCs whose Skyrim start spot is outdoors.

Shared packages (2026-11-12, owner's 14-NPC Riverwood build stopped: "duplicate identity key
PACK:S2S_AlvorSigridDortheEat20x1"): Skyrim gives one package to several NPCs (the family meal: Alvor, Sigrid,
Dorthe); PluginSpike built it once per NPC under the same EditorID. Now the first NPC's copy is linked from the others
(as in Skyrim); if it comes out different for a later NPC (its converted inputs, or its cell for "in cell") that NPC
gets its own, EditorID_<NPC>. C# not compiled here (no NuGet).

NPCs that start outdoors (2026-11-15, owner: only Embry, Delphine and Orgnar were in game, "not the rest of
Riverwood"; the build had been given only those three). make_schedule.py: an NPC with no reference in the batch's
interior cells but one in a converted exterior cell (--exterior) gets cell "exterior" and its Skyrim spot;
PluginSpike places it in the world's persistent cell at ExtPos after the outdoor furniture, its package targets
resolved against every reference the build placed (indoors and out; one not placed: near its editor location).
OWNER-SETUP's Riverwood command now names all the adults face_fit fits (children are not converted yet).

## Work packages without a Starfield template (2026-11-15)
Owner: Sven and Faendal stay inside all day; Sven went to bed as Hilde left in the morning. Their actors.json
(owner's run): Faendal kept Eat 22-23, Sleep 23-4, Hunt 4-8 (outdoors); FaendalWork7x12 (SandboxWorkingMultiLocation)
and three FaendalCarryFirewood runs (CarryAndDropItem) were left out for want of a Starfield template, FaendalEatStump /
MS13 visit for their conditions: nothing from 8 to 22. Sven: PlayInn 10x16 (Sandbox near a reference in the inn),
Sleep 2x7, Breakfast 9x1 (his Skyrim day: asleep 2-9, so going to bed as Hilde starts her day at 8 is Skyrim's
schedule); SvenRiverwoodIntroPatrol left out (2 conditions). Now SandboxWorkingMultiLocation and CarryAndDropItem
become Starfield's Sandbox at their first location input (later ones skipped, noted). Open: Sven's inn package (house
-> exterior -> inn, interior to interior) did not move him; in game check with getcurrentaipackage at noon.

## Riverwood's left-out packages, by what their conditions are (2026-11-17, owner's readiness.md)
Function names 35 GetDisabled, 248 IsScenePlaying, 630 GetVMScriptVariable added to skyrimdialog (supported: xEdit
TES5 indices). Grouped by what a faithful conversion does with each (game-start readings from skyrimdialog):
- Keep, conditions hold in the conversion: DorthePlay (IsScenePlaying MQ102RalofGerdurScene == 0: no scene ever
  plays), LucanRiverwoodEatInn20x4 (GetDead CamillaValeriusREF == 0: a real condition on the converted Camilla),
  FrodnarPlayNearPlayer7x12 (GetDistance player to FrodnarPlayMarker < 1000 units: a real Starfield condition).
- Quest-only (false at game start, only during a quest): MQ102AlvorWork8x12 (MQ102A 10-40), Delphine's Sky Haven
  and MQ106 / MQ204 packages, FaendalMS13VisitCamilla7x2 (MS13 completed).
- Depends on which moment of Skyrim the conversion keeps: true at game start until the intro advances -
  HildeIntroSit, SvenRiverwoodIntroPatrol, DelphineStartInRoom; false at start, true for the rest of the game once
  MQ102 reaches 50 - FaendalEatStump12x1, GerdurVisitAlvor14xHalf. Owner's decision (same day): the moment a player
  sees most of the game (make_schedule --moment settled, docs/ai/decisions.md): the intro ones out, Faendal's stump
  meal and Gerdur's visit in; converting every package stays the end goal.
- Need a mechanism: HodSawmillSawLog8x11 / LoadLog8x11 (GetVMScriptVariable on ResourceObjectSawRiverwood == 2 / 0:
  the sawmill's script state), HodSleepingGiant19x3 (SandboxMultiLocation), SvenRiverwoodIntroPatrol's template
  (CWPatrolAndGuardContestedHold), Faendal's CarryAndDropItem, Faendal's / Gerdur's SandboxWorkingMultiLocation.
Owner's readiness after the settled moment (2026-11-17, verified from readiness.md): 7 NPCs ready (Camilla, Dorthe,
Embry, Gerdur, Lucan, Orgnar, Sigrid); left out: 12 not in settled Riverwood, 2 needing Starfield conditions
(FrodnarPlayNearPlayer, MQDelphineReturnToRiverwood), 2 needing the sawmill script (Hod), 1 without a template
(HodSleepingGiant19x3). Two fixes from reading it: (1) readiness showed GetVMScriptVariable's variable as a number;
the name is the CIS2 string after the CTDA (now shown). (2) DorthePlay is a sandbox near Frodnar, an NPC: PluginSpike
had no placed NPCs among package targets, so it became an XMarker where Frodnar first stood (indoors) or Dorthe's
editor location (outdoors). Now every actor's ACHR FormKey is reserved up front (actorTargets, IdFor with
PlaceActor's key) and a location near an NPC targets that ACHR, so it follows the NPC as in Skyrim (build log:
"near the NPC ... follows them"). Written without a compiler; unverified in game.
Owner's build after the settled moment (2026-11-17 12:00 log, verified): compiled; FaendalEatStump12x1,
GerdurVisitAlvor14xHalf, LucanRiverwoodEatInn20x4 converted ("its 1 conditions hold in settled Riverwood"). Dorthe and
Frodnar are not in the build (children are not converted yet), so the near-an-NPC path was not exercised. The log
showed two input losses: every Eat package listed "Eat Location (Location)" as kept vanilla (Skyrim's Eat names its
location so; Starfield's Sandbox calls it Location), so the stump / inn meals ran at the copied vanilla package's
location; and FaendalCarryFirewood had no inputs at all (Carry Start / End are references, not Locations; the earlier
note that it becomes a Sandbox at its first location was wrong). make_schedule.INPUT_ALIAS now maps Eat Location ->
Location and Carry Start -> Location (near that reference, CARRY_RADIUS_M 2 m: an assumption) until carry-and-drop is
rebuilt. Still kept vanilla and to convert: Patrol Start (Camilla, Embry, Hilde patrols: Skyrim's linked-ref patrol
chain), Sleep's bed search criteria, Eat's food / chair criteria, the multi-location times.

## Children on their schedules (2026-11-20, owner's next step 1)
riverwood_doors.ps1's default -Actors now includes Dorthe and Frodnar (face_fit's child test NPCs, built with
--child-shape-npc). Their Skyrim packages go through make_schedule like the adults'. Unverified: how child packages
(play, follow a parent) convert, and whether Starfield's child race uses the furniture the adults do. Clothes are
still the template child's until children's outfits are converted (next).
Children's schedules, read 2026-11-20 (owner's last readiness.md, verified): both are in the build. Dorthe 5/5
converted (DorthePlay 7:00 for 9 h near Frodnar - his placed actor, so she follows him; DorthHelpAlvorForge 16:00
for 3 h; the family meal 20:00; breakfast 6:00; sleep 0:00 for 8 h). Frodnar 5/6 (FrodnarPlay7x12 near a marker;
meals 6:00 and 12:00; sleep; a default sandbox); left out FrodnarPlayNearPlayer7x12 (GetDistance player to
FrodnarPlayMarker < 1000 units: a Starfield condition not written yet). Unverified in game: where they are by hour,
and DorthePlay following Frodnar.

## Whiterun's people (2026-11-30)
Owner: "get whiterun NPCs in game now that we have interiors set up, with their schedules", outfits converted before
worn as they are, only the missing ones converted, one outfit for everyone who wears it.
- scripts/npc/town_npcs.py (read-only): every NPC Skyrim places (ACHR) in Whiterun's converted interiors and city
  cells, its outfit as item_convert resolves it (with the children mods), and what S2S Clothes / S2S Face Test hold.
  **Verified** on the owner's files: 57 unique adults and 6 children to place; 50 left out as quest people (guards,
  Lydia, the civil war's: initially disabled or enable-parented) and 6 not unique (a cow, skeevers, corpses). 24 of the 63
  wear an outfit S2SClothes already has (nothing converted), 6 an outfit whose items are all converted (only the
  outfit record is added), the rest need 50 new items (armour sets, monk robes, the Jarl's clothes, ...).
- The fits ran with the game open (each item / face cached as it finishes); the plugins are written by
  tools/owner/whiterun_npcs.ps1 once Starfield is closed (it locks them).
- make_schedule on the 63 (dry run, verified): all placed (indoors), 199 packages. Left out: 24 quest-only at the
  settled moment, 5 whose place is outside the batch (Solitude's palace, the Battle-Born / Chillfurrow farms).
  Two rules added: SandboxMultiLocation (Kodlak's day; Riverwood's HodSleepingGiant19x3) -> Sandbox at its first
  location, as SandboxWorkingMultiLocation; and an NPC none of whose packages converted (Balgruuf, Irileth, Proventus:
  their own packages are the civil war's, the throne-room day comes from quest aliases, not converted) gets a sandbox
  around its own Skyrim spot instead of the copied template's default.
- The city's navmesh: Skyrim's WhiterunWorld navmesh is 44 records in cells x 4..7, y -3..0 (the staging's "cell"
  is another grid). make_skyrim_navmesh export --world-edid WhiterunWorld --around 6,-1 --radius 2 (verified offline:
  60 Starfield navmeshes, 37 door links, nothing unreadable); riverwood_doors.ps1 -NavWorld passes the world.
- Unverified in game: everything above. Open: voices (no Skyrim lines converted for Whiterun's NPCs yet: generic
  greetings), the guards (leveled / civil-war swapped), quest-alias packages (the Jarl's court).

## Whiterun, owner's first look (2026-11-30)
Owner: everyone is there; Irileth has a human skin colour and sits on the throne; the market people do not use their
stalls. Asked: are Whiterun's animations converted (stall leans, post leans, the forge)?
- Stalls, posts, forge: Whiterun's build left the city's outdoor furniture out (-NoOutdoorFurniture), and the
  outdoor export only read Tamriel. Verified (Skyrim.esm, WhiterunWorld cells 4..8 x -3..1): 165 outdoor furniture /
  idle markers - Warmaiden's forge, grindstones, smelter, armour workbench, tanning rack, the Skyforge, the stalls'
  CounterLeanMarker, WallLeanMarker, BrowseIdleMarker, benches, chairs. All kinds make_furniture already converts
  for Riverwood, and the Skyrim animation sets come with the furniture (keywords), indoors or out. Now: batch
  --exterior-world (riverwood_doors passes -NavWorld) and whiterun_interiors.ps1 builds them.
- Irileth's skin: face_fit read race_heads.json next to MO2's S2SRaceTest.esm, which is from Nov 11 (no race tones);
  the race build with the elves' tones (Nov 12) wrote C:\Modding\work\races\heads (same plugin, verified md5). So
  every Dunmer / Bosmer / Altmer NPC got a human tone (Irileth, Jenassa, Athis STON 5; Faendal too). whiterun_npcs.ps1
  now reads the race build's folder.
- The throne: Irileth (and Balgruuf) have no package of their own at the settled moment (civil-war ones; the court's
  day is quest aliases), so both sandbox around their spot, and sit in the nearest free seat. Skyrim's throne
  belongs to JobJarlFaction; none of Skyrim's ownership was converted. Now (verified on Skyrim.esm, Whiterun's
  furniture): reference ownership carried over - an NPC owner we place -> that NPC; a faction -> S2S_<faction>, which
  the NPCs in it in Skyrim join (make_schedule "factions"). Whiterun: beds 25 NPC-owned / 52 faction-owned, the
  throne JobJarlFaction. Cell-level ownership (whole houses) left out. Unverified in game: whether Starfield's
  sandbox / sleep honour it as Skyrim's do (supported: same engine line).
- Voices: skyrim_voice.py for all 78 NPCs (Riverwood's lines reused), then face_fit.

### Whiterun, owner's second look (2026-11-30, evening)
Owner: Saffir and Amren, Adrianne and Idolaf stand at one spot all day; no stall keeper seen at the market; no
Jenassa. Found from actors.json, the build log and the installed SkyrimWhiterun.esm (verified):
- **Intro scenes all day.** Each one's first package was a Skyrim scene-position Travel (WhiterunSaffirScenePosition,
  WhiterunAdrianneEstablishingScene ...) gated by DialogueWhiterun's script variables (EstablishScene_var,
  pAmrenScene_var == 0) and, for Saffir / Amren, GameHour 8-20. skyrimdialog read a quest script variable as 0 (the
  start) and GameHour as the start's hour, so the verdict was "keep" and they ran any time without conditions. Now,
  in the settled moment only: GetVMQuestVariable is the script's to answer ("script") and the clock globals
  (GameYear..GameDaysPassed) are time ("ambient"). Left out as a result: those four, Braith's and Lars' fight, Uthgerd's
  scene, Heimskr's jailed-after-siege. Riverwood's schedules unchanged (rerun offline, same packages).
- **Stall keepers and Jenassa walked to Neon.** Skyrim's Sit names its furniture as a specific reference (Search
  Criteria: Carlotta 02BE20, Anoriath 02BE21, Fralia 02BE2A, Jenassa's chair 0C7A9C); Starfield's Sit Target got
  nothing, so the copied vanilla package (FC_Neon_AyumiKomikoDefaultPackage) kept CF06_Chair01Ref, a chair in Neon,
  and the A/B fallback added that package again. make_schedule now sets Sit Target / UseIdleMarker's Marker from it
  (FURNITURE_TARGET) when it is FURN / IDLM furniture in a converted cell or the converted exterior; a Sit with no
  reference of its own (Ahlam's SitNearTree: by type) is left out. PluginSpike resolves the target in any cell of the
  build (PlacedFurnitureKey from furniture.json), leaves out a package whose furniture is not placed (Sigurd's chopping
  block 0CDD7A is not in furniture.json), and adds no vanilla A/B fallback for Sit / UseIdleMarker. Offline: 10 of 11
  Whiterun Sit / idle-marker targets placed (the three stalls, Carlotta's sweep marker, the temple beds, Jenassa's
  chair, Jon's, Olava's). Unverified in game.

## Sven and Severio sleep all day (2026-12-04)
Owner: "do you have any insight into why Servio Pelagio and Sven sleep all day", then "why isnt it just converting
which cell to be in from skyrim".
- **Cause 1, verified in the code: the plugin builder used the NPC's own cell.** make_schedule already gave each
  near_reference / in_cell target its Skyrim cell (Sven's inn package: RiverwoodSleepingGiantInn). PluginSpike ignored
  it:
  - The stand-in XMarker for an editor marker went into the NPC's own cell, at the target's coordinates. Sven's
    "around the inn, 10:00 for 16 h" pointed at a spot in his house, where the sandbox let him sleep.
  - in_cell pointed at the NPC's own cell. Severio's evening, WhiterunBelethorsGeneralGoods in Skyrim (sic), was his
    house.
  - Packages with a target in another interior cell: Whiterun 45 across 33 NPCs (the Bannered Mare, the temple, the
    Drunken Huntsman); Riverwood 6 across 6 NPCs (Sven, Alvor's tavern evening, Hod, Dorthe, Lucan, Camilla).
- **Cause 2, verified in the code: a package whose place is outside the batch was left out.** Severio's
  PelagiaFarmWork8x12 (8-20 near PelagiaFarmWorkArea, outside the walls) went. From 23:00 to 20:00 his only package
  was DefaultSleepPackageAnyTime.
- **Fix:**
  - PluginSpike CellMarker puts the stand-in XMarker into the target's Skyrim cell: added now if that cell is built,
    held until it is if not. One marker per Skyrim reference, the same FormID key as before. A persistent reference of
    ours already there is used as is.
  - in_cell points at `IdFor("CELL:FO4Port_" + cell)`. An outdoor NPC's targets in a built interior go there too,
    instead of near its editor location.
  - make_schedule keeps a package whose place is outside the batch. It sandboxes near the NPC's editor location
    (home), Skyrim's radius capped at STAND_IN_RADIUS_M 8 m, with `stand_in` saying why. schedule_readiness lists it as
    "near home for now". Once the place is converted, the package gets it back automatically.
- **Verified in game (owner, 2026-12-04):** Sven is at the inn during the day.
- Not yet seen in game: Severio at home by day and at Belethor's in the evening.
