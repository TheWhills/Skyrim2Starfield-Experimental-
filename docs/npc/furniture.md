# Furniture and idle markers: Skyrim -> Starfield (started 2026-11-08)

Why: NPC packages run (docs/npc/schedules.md, Orgnar verified 2026-11-08), but every chair, bed, bench and the bar-lean
spot in the converted interiors is a static, so sandbox / sleep / sit packages have nothing to use and NPCs only wander.

## Format (xEdit wbDefinitionsTES5 / wbDefinitionsSF1, read 2026-11-08: supported)
- Skyrim FURN: KWDA, KNAM interaction keyword, MNAM (bits 0-23 active sit points; Has Lean / Sit / Sleep Marker),
  markers (ENAM index, NAM0 disabled entry points, FNMK keyword), FNPR (type 1 Sit / 2 Sleep / 4 Lean, entry points),
  XMRK. Marker POSITIONS are only in the NIF: BSFurnitureMarkerNode (NiExtraData: u32 count, then per marker offset
  3 floats, heading, animation type u16, entry points u16; niftools nif.xml, BS 100).
- Starfield FURN: MNAM (bits 0-19 interaction points; Is Sleep Furniture ...), FNPR (1 Sit / 2 Lay / 4 Lean), and
  SNAM Marker Parameters IN THE RECORD: per marker offset x/y/z, rotation z, keyword (the animation set), entry types,
  exit types (28 bytes from record version 555; Starfield's are 582). Also XMRK marker model, NNAM marker files,
  FTMP template. Record flag 0x800000 Is Marker = invisible marker furniture.
- IDLM: Skyrim = flags, count, timer, IDLE animations, model; Starfield adds keywords, Actor Action, Animation Flavor
  (QNAM) and Animation Archetype (PNAM) keywords.

So the Skyrim positions come from the NIFs and go into Starfield's SNAM; the animation keyword has to come from a
vanilla Starfield furniture of the same kind.

## Step 1: survey (scripts/interior/furniture_survey.py, read-only)
Skyrim furniture / idle markers placed in the batch's cells (record + NIF markers) and every Starfield FURN / IDLM
(SNAM, FNPR, keywords, marker-only, how many references use it), with Starfield candidates per Skyrim base (same
marker kinds, closest name). Decides between two plans:
- A: a Starfield FURN per Skyrim furniture base: our converted model, SNAM from the Skyrim NIF markers (units -> m),
  keyword / FNPR / MNAM from the matching vanilla furniture.
- B: keep the Skyrim model as a static and place a vanilla marker-only Starfield furniture at each Skyrim marker
  (world position and heading), if Starfield has marker-only chairs / beds / lean spots.

## Survey results (owner's run 2026-11-08: Riverwood's 6 interiors; Starfield.esm)
Skyrim (verified from the files): 26 FURN bases + 4 IDLM. Chairs (CommonChair01 F/L/R/FL/FR/LR variants differ only in
disabled entry sides, WoodenChair01, NobleChair01): one Sit marker at seat height 34 units (0.486 m), heading 0. Table
benches (FarmTableBench01 2, CommonTableOneBench 3, CommonTableTwoBenches 6 markers): seats at y +-83..86 units facing
the table. Beds (CommonBed01 L/R, CommonBedDouble01 2, NobleBedSingle01): Sleep at (0, -11, 37) units. Marker-only
CounterBarLeanMarker / CounterLeanMarker / LeanTableMarker / HammerTableMarker / InvisibleChairMarker*: Sit at the
origin, the animation chosen by keywords (isBarCounter, FurnitureCounterLeanMarker, isLeanTable, isHammerTable). Crafting:
CraftingCookingPotSm, alchemy / enchanting workbenches. IDLM: SweepIdleMarker x17, WarmHands x2, CrossedArms, Browse.
Starfield (verified): 899 FURN, 18 IDLM. The animation is picked by KWDA keywords (AnimFurnChair 9174 uses, AnimFurnBench
4838, AnimFurnStanding 4118, AnimFurnBed 1239, AnimFurnSitTable, AnimFurnRailLeanHands, AnimFurnStanding_Sweep, ...);
FNPR is Sit or absent (beds use FNPR Sit + MNAM Is Sleep Furniture); SNAM has 1 marker in 762 bases, its keyword is
null in all but a few scene ones, z = 0 in every base but one. Marker-only furniture (record flag Is Marker, model
Markers\InvisibleGeneric01.nif) covers chairs (NPCInvChairSit_Free), benches (NPCInvBenchSit), leaning on rails
(NPCRailLeanHands / Front / Back, offset y -0.3 m: the rail is at the origin), sweeping (NPCSweeping), arms crossed,
window shopping, standing. Skyrim-style idles are these furniture markers, not IDLM.

## Step 2: make_furniture.py + PluginSpike FURNITURE (2026-11-08)
Per Skyrim base, a copy of a vanilla Starfield furniture (make_furniture.TEMPLATES): chair -> NPCInvChairSit_Free,
bench -> NPCInvBenchSit, bed -> FoundCanvasCot01, lean counter / lean table -> NPCRailLeanHands, hammer table ->
NPCRepair_ToolStanding_Hammer, sweep -> NPCSweeping, arms crossed / browse / warm hands -> NPCStanding flavours. Real
furniture keeps our converted model; markers from the Skyrim NIF (x / y in metres, heading, z 0 like vanilla;
--marker-z skyrim to try Skyrim's seat height) with Skyrim's entry sides. Marker-type ones keep the template's markers
and invisible model. Crafting stations and quest furniture stay statics. The furniture reference replaces the static of
the same Skyrim reference; one an NPC package names is persistent. Unverified in game: seat / bed height, the lean
stand-off, rotation sign of SNAM (Mutagen exposes degrees). [Later: seat height right (2026-11-14), leans right
(2026-11-15); NPCs still sleep across their beds (open, 2026-11-15).]

## First in-game look (owner, 2026-11-08)
- Benches on the inn's tables missing. Cause (verified from the survey: record flags 10802010 on NPCInvBenchSit /
  NPCInvChairSit_Free): the copied marker-only templates keep the record flag Is Marker (0x800000), and markers are not
  drawn. Fixed: cleared (and the marker's bounds dropped) when our model replaces the template's.
- Orgnar leaned with the rail-lean animation at the counter's end, hands on the lower shelf. Starfield has bar furniture:
  NPCBartender_Standing (AnimFurnBartender) and NPCLeaningBartopFront / Back / Left / Right (AnimFurnLeaningBartop*),
  NPCDeskLean (AnimFurnDeskLean), all marker at the origin like Skyrim's. Now: isBarCounter -> bartender,
  FurnitureCounterLeanMarker -> bartop front, isLeanTable -> desk lean.
- `set gamehour to 2` is not a Starfield console variable (Unknown variable 'gamehour'); waiting needs a seat or bed.
Open question (owner): put Skyrim's own furniture animations through the animation converter. Use Starfield's where a
close one exists (sit, bench, bed, bartender, bartop lean, sweep); convert the Skyrim-only ones (stirring the cook pot,
alchemy / enchanting, hammer at the anvil, warming hands, eating at the table) when positions and heights are right.

## Second look (owner, 2026-11-08) and the next measurements
- Benches back (Is Marker fix verified). Orgnar with NPCBartender_Standing: "not quite on the bar, closer".
- Chairs and benches could not be used by the player. Changed: chairs and benches now copy real vanilla furniture
  (FoundCanvasChair01_Free 001BF52D, Bench_UtilityA02 001E426C: record flags 10000000, drawn and used everywhere)
  instead of the marker-only ones. A/B if they still cannot be used: FURNITURE_MODEL=vanilla keeps the vanilla model (a
  problem with our NIF: collision layer, no marker nodes) vs ours.
- How far a marker stands from the counter in front of it is measured, not guessed: furniture_standoff.py casts the
  marker's facing ray against the object bounds of the references around it, on each game's own placements (Starfield
  bartenders vs Skyrim's bar-lean markers). The difference goes into make_furniture.py --shift
  (riverwood_doors.ps1 -FurnShift "bartender=0,<dy>,0"), applied in PluginSpike to the template's markers.
Measured (owner's run 2026-11-08, furniture_standoff.py; verified on each game's data): Starfield's NPCBartender_Standing
(69 refs) and NPCLeaningBartopFront (57) stand at the counter face (0.00-0.03 m on straight counters), Skyrim's
CounterBarLeanMarker (24) / CounterLeanMarker (83) 0.32 / 0.31 m back from it; counter tops 1.10 m in both games, so
Starfield's bar animations fit Skyrim's counters as they are. make_furniture.DEFAULT_SHIFT moves bartender and
lean_counter markers 0.30 m forward.
Verified in game (owner, 2026-11-08, after the shift and the real chair / bench templates): Orgnar on the bar; the player
can sit on chairs and benches and use the beds.
With -Furniture, riverwood_doors.ps1 passes make_schedule --keep-furniture-only: Skyrim's Allow Wandering kept (Orgnar's is off).

## Crafting stations (2026-11-09; offline checks only)
Riverwood's interiors hold 5 cooking pots (Sven's, Faendal's, the Trader, ...), an alchemy lab and an enchanter (the
Sleeping Giant; owner's furniture survey). make_furniture now turns crafting stations into Starfield furniture
(--no-crafting / riverwood_doors.ps1 -NoCrafting keeps the old statics):
| Skyrim | Starfield template | animation keyword |
|---|---|---|
| cooking pot / spit | Invisible_GalleyWorkbench01 000EFC6F (marker-only; our pot as its model) | AnimFurnGalleyWorkbench, WorkbenchCookingKeyword |
| alchemy lab | WorkbenchChem 002B6A61 | AnimFurnPharmaWorkbench |
| enchanter, forge, smelter | WorkbenchIndustrial 001F50AD (no script; WorkbenchResearch has one; 2026-11-16: the forge is NPCStanding_WipeWall, Forge set) | AnimFurnIndustrialWorkbench |
| grindstone | WorkbenchWeapon 002B6A63 (2026-11-16: NPCStanding_WipeWall, NPC work furniture, Grindstone set) | AnimFurnWeaponWorkbench |
| armor table | WorkbenchArmor 002B6A62 | AnimFurnArmorWorkbench |
| anvil | NPCRepair_ToolStanding_Hammer 0000A4B0 (as the hammer table) | AnimFurnRepair_Tool_HammerStanding |
| tanning rack | NPCStanding_WipeWall 0003C420 (marker-only) | AnimFurnStanding_WipeWall |
Markers: the Skyrim NIF's (x / y / heading, z 0), except the marker-only hammer / wall-wipe, which keep the template's.
A station whose NIF has no marker stays a static (reported). To see in game: NPCs using the pots; what E on a pot /
alchemy lab opens (the copies keep the Starfield workbench data: likely Starfield's cooking / chem menus with
Starfield's recipes; Skyrim recipes are a later step).
Owner, 2026-11-09 (in game): the Sleeping Giant's alchemy lab shows "Pharmaceutical Lab", Use (E); pressing E does
nothing, no animation. Orgnar works behind the bar (bartender marker). Open: record (copy without VMAD / workbench
data) vs model / markers (Skyrim's one marker, wall-side table) vs reach; console A/B queued: vanilla WorkbenchChem
placed in the inn, and our copy placed on open floor.
A/B result (owner, same day): Starfield's own WorkbenchChem (player.placeatme 2B6A61) on the inn's open floor also
does nothing on E, while chairs, benches and beds there work for the player (2026-11-08). So not our copy, model or
markers: workbenches in this session (verified), cause open (the cell vs the character started by coc from the main
menu). Next A/B: the same placeatme in a vanilla cell, then from a normal save.
Owner, minutes later: moved, the vanilla lab works in the inn. So the spot decides (verified): the first one stood
between the hearth's stone edge and a pillar. Reading (supported): Starfield checks room around the workbench marker
before it plays the entry; our lab's Skyrim marker faces a tabletop pushed against the wall. Next: our copy on open
floor; if it works there, give crafting markers the clearance Starfield's own labs have (measured like the bar shift).
Our copy on open floor (owner, same evening): E does nothing either; in first person E moves the camera to the lab
(just above the alembic, at table height) looking away from it, and no menu comes up. So the player does enter our
marker, but stands at the tabletop's height (the marker z is set to 0 = the reference's height, the table top for a
tabletop station) and faces away. Reading (supported, not verified): the Skyrim marker's height and / or heading do not
fit the Starfield chem bench's entry, which then never reaches its menu. Checking the vanilla bench's SNAM against ours
(npc_record_diff --type FURN --pair) and the Skyrim marker in furniture.json before changing it.
Result (owner's npc_record_diff, verified): WorkbenchChem's SNAM is offset (0, -0.728, 0), rotation 0, entry / exit all
sides; ours (0, 0, 0), entry / exit Rear only. Workbench data equal; ours lacks FLLD (01000000, Mutagen did not
write it; unknown use). The owner's furniture_survey (2026-11-08) shows every Skyrim crafting NIF with one marker at the
origin, heading 0, entry Behind (cooking pot, alchemy lab and tabletop, enchanter): Skyrim's crafting animations do the
stand-off. So crafting stations now keep the template's markers (make_furniture SPECIAL), as the bar and idle markers do.
If the lab still opens nothing, FLLD is the next suspect.
Owner, 2026-11-09 after the rebuild (verified in game): E on the alchemy lab opens Starfield's Pharmaceutical Lab menu
(Starfield's medical recipes). FLLD not needed. Next: Skyrim's own recipes (COBJ by bench type) as the menu's content.
The enchanter (WorkbenchIndustrial copy) and a cooking pot in Sven's house (galley workbench copy) open their menus too
(owner, verified). All three crafting kinds in Riverwood work.

## Outdoors (2026-11-13)
Owner (in game): Riverwood's outdoor benches cannot be sat on and Alvor's forge is missing. Verified from the owner's
skipped.json / objects.json of the installed exterior: every outdoor furniture is a plain static (161 CommonChair01,
124 FarmBench01, 44 BlacksmithWorkbench01, 26 BlacksmithAnvil ... placed), and the smithing furniture whose model
name holds "Marker" was dropped as an editor marker (CraftingBlackSmithForge, Furniture\BlacksmithForgeMarker.nif
19x; CraftingSmelterMarker1 18x; CraftingTanningRackMarker 64x). Changes:
- exterior.MARKER_RE: only a markers folder or a file name starting with marker / xmarker is an editor marker (the
  forge, smelter and tanning rack come back on the next exterior rebuild).
- The Riverwood build with -Furniture (riverwood_doors.ps1; -NoOutdoorFurniture to skip): make_skyrim_interior.py
  batch --exterior-furniture <-NavAround> --exterior-radius <-NavRadius> lists Skyrim's outdoor FURN / IDLM references
  there (not initially disabled) in exterior_furniture.json and converts their models with the interiors;
  make_furniture.py makes them the same furniture as indoors (cell "exterior", persistent); PluginSpike places them in
  the exterior world's persistent cell (ExtPos) and disables the exterior's static copy of each (an Initially Disabled
  override, as for the load doors). No exterior rebuild. Unverified in game: placement, sitting, the forge's E.
  [Later: outdoor furniture placed and sat on (2026-11-14); the forge works with Alvor at it (2026-11-16).]
Owner, first outdoor look (2026-11-13): benches and chairs outside are ours (console: FURN refs in FO4Port.esm), NPCs
use the markers; the Sit / Sleep prompt only shows when looking at the furniture's very centre; a bench offers Sit
but sitting does nothing; one chair (against a wall, a post and the tanning rack beside it) offers nothing. Changed:
furniture with our model gets that model's object bounds (make_furniture.add_bounds from the batch's converted NIF;
before: empty bounds, a point). Open: the bench / chair entry (Skyrim's entry sides vs the wall, or the marker facing).
Owner, same day: `disable` in the console on the old exterior bench under ours, then Sit works (verified): the
Initially Disabled override had not taken in game, and the static's collision blocked the sit. PluginSpike now hides a
replaced exterior static (furniture and load doors) as xEdit's "Undelete and Disable References" does: Initially
Disabled, 1000 m lower, enable parent PlayerRef (000014) with "opposite of parent". Written without a compiler.
Riverwood's forge (owner's export of every forge / anvil / smelter in Tamriel, 2026-11-13): CraftingBlackSmithForge at
(20459, -45225) units, i.e. cell 4,-12, but listed under cell 0,0, as every persistent reference: Skyrim.esm gives the
world's persistent cell XCLC 0,0, and skyrimrefs took that as the references' cell, so a --cells / --around export
(exterior_furniture.json, skyrim_first_run --radius) left all persistent references out. Fixed: the persistent cell's
references take their cell from their position. Its fire (LightForgeFire01) is a light: exterior lights are not
translated yet, so the forge comes back unlit.
Owner's Riverwood build after the persistent-reference fix (2026-11-13, log verified): 92 outdoor references, the forge
in (CraftingBlackSmithForge -> WorkbenchIndustrial with blacksmithforgemarker.nif), 20 exterior statics hidden. But the
"Sit marker -> chair" fallback also took Skyrim's work / creature furniture: DragonPerchRockL02 x12, DragonPerchTower x4,
PickaxeMining* x5, WoodChoppingBlock x4, BucketCarry* x2, WoodPile x2, ResourceObjectSawmill, LeverPushAnimatingMetal
became FoundCanvasChair copies (with the canvas chair model where theirs did not convert). make_furniture
WORK_FURNITURE_RE now leaves those out (a real model stays the exterior's static) until Skyrim's animations are ported.

## Animations: Skyrim's own on our furniture (plan, 2026-11-13)
Owner: NPCs use the outdoor and indoor markers now, but with Starfield's animations and props (a datapad while
"standing", a rag at the tanning rack); convert Skyrim's so they look right, in the right spot.
Route (nothing new invented; both halves verified before): (1) a Skyrim clip decoded, retargeted and written as .af
plays correctly on the Starfield human rig (hkx_to_af; chair_idlearmscrossedvar1 seated correctly in game,
2026-10-19); (2) Starfield picks clip folders by keywords and an esm HumanRace entry with one keyword more than a
generated-table row wins (stances, verified in game 2026-10-23), followed by the Creation Kit's GenerateAnimInfo run.
So per furniture kind: our furniture copies get an S2S keyword; an entry cloned from the template's Furniture row(s)
with that keyword puts a folder of converted Skyrim clips first, written under the tags the template's graph already
plays (enter / idle loop / exit ...); tags our folder lacks fall back to Starfield's.
Steps:
1. Survey (scripts/armor/furniture_anim_survey.py, read-only): per template, its keywords, the matching Furniture rows,
   folders, clip tags and graph; per Skyrim base we convert, its IDLE events and the Skyrim behaviour clips.
2. Mapping table kind -> (Starfield tags, Skyrim clips): from the survey.
3. First kind end to end (sitting: bench and chair; the chair idle already converts): clips, keyword, entry, CK run.
4. Then lean, sweep, tanning rack, anvil, forge, chopping, cooking, ...; props (broom, hammer) after.
Survey result (owner's run, 2026-11-13, verified from furniture_anims.json): Starfield's furniture folders play one
tag set: EnterFromStand / Idle / Idle_Flavor01-06 / ExitToStand / QuickExitToStand (+ LookDirections), seats with
Front / Left / Right / Rear Enter / Exit variants, Camera and Talk_*; graph FurnitureHeadTracking_Wrapping.agx over
Furniture.agx. The generated table has no generic third-person chair / bench row (only AnimArchetypePirate ones):
those entries are HumanRace's own in Starfield.esm. Our races take HumanRace as subgraph template (SRAC), so a
HumanRace entry reaches our NPCs. Skyrim (mt_behavior.hkx): chair_frontentervar1 / chair_frontexit, chair_left / right
enter / exit, chair_idlebasevar1 (+ basevar2, shoulders, arms crossed / look down with transitions); benches use the
chair set; no entry from behind.
Built (first set, Sit; untested in game): stance_plugin.FURNITURE_SETS adds keyword S2S_AnimFurnSkyrimSit (fixed
FormID, index 16) and copies of every third-person chair / bench entry with it and furniture\s2s_sit first;
furniture_anim_pack.py converts the Skyrim set (one seat offset for the set: the Idle's --align-com, then --com-shift
for all; no root motion) into that folder under the chair descriptors; make_furniture --anim-plugin gives chair / bench
bases the keyword and PluginSpike adds it (FO4Port.esm then masters S2SStances.esm: it must load after it). Arms-crossed
/ look-down flavours wait for stitching their transitions; female clips use the male conversion for now.
First in-game look at the Sit set (owner, 2026-11-14, screenshots): the player sits on our bench with the Skyrim clips
playing, seat height right, but the arms are pulled back and twisted inward, hands by the hips (Skyrim's base chair
idle has them forward). Open: the clip itself (conversion) or the game after it (furniture graph layers / IK).
scripts/armor/af_pose.py prints a clip's joint world positions read back the game's way, for our Idle beside the
vanilla chair Idle. Also: one outdoor bench still has a terrain-plugin static (0400502E) under it.
Arms (2026-11-14, verified from the owner's af_pose and .afx dumps): our converted Idle has the wrists 0.15 m in front of
the spine at 0.57 m (forward on the thighs, as Skyrim), the vanilla chair Idle at 0.67 m beside the body (armrests).
Starfield's chair AND bench Idle descriptors carry bEnableHandIK over the whole clip, and we copied it: in game the
graph pulls the hands to IK targets of Starfield's furniture models (ours have none) -> arms back and twisted. Now
furniture_anim_pack leaves bEnableHandIK out of our descriptors (DROP_VARIABLES). Verified in game (owner,
2026-11-14): the hands rest forward on the thighs.
Hands in the thighs (owner, 2026-11-14, screenshot: better, but the hands clip into the legs). af_pose hands_on_thighs:
our Idle's wrists 0.047 / 0.063 m above the hip-knee line, slightly inside it; Starfield's chair Idle 0.129 / 0.136 m
above, 0.03 m outside (Starfield's thighs are thicker than Skyrim's). The pack now lifts hands resting on the thighs to
0.13 m above and 0.03 m outside (HAND_CLEARANCE, hkx_to_af --hand-clearance, retarget.lift_hands: two-bone arm IK, the
hand keeping its rotation, blended out when the hand leaves the thigh). Idle verified by af_pose: 0.130 / 0.133 above.
The first version lifted hands in the enters / exits by up to 0.196 m (owner's pack report): standing, the thigh points
down and a hanging hand counted as "over" it. Now only while seated (thigh near level), only hands on top of the thigh
line, and at most 0.10 m (Idle clips need 0.07-0.09); largest lift now 0.088 m. Verified in game (owner, 2026-11-14:
"that looks good").

Exterior statics under the outdoor furniture (2026-11-14). In game every outdoor bench / chair still had the exterior's
static under it (console on 0400502E: GetDisabled 0, original height; the game's z is the plugins' z - 200 m).
scripts/tools/ref_overrides.py on the installed plugins (verified): FO4Port.esm's copy belongs to
SkyrimTerrainTamriel.esm, is Initially Disabled, sunk to -615.12, enable parent PlayerRef with "opposite", sits in the
same world / block 0,-1 / sub-block 0,-1 / cell 001341 / temporary group as the original (cell record before it), and
FO4Port.esm loads after both terrain plugins; _Mars has no copy; staged and installed exterior identical (hash). On a
fresh `coc SKY_TamrielRiverwoodSpawn` from the main menu (no save) the static (040181E2) still stood under a chair. So the
game does not apply FO4Port.esm's overrides of those temporary references (cause unresolved). Fix:
scripts/terrain/apply_ref_overrides.py writes FO4Port.esm's hidden statics into the exterior plugin itself, in place
(Initially Disabled flag, FO4Port's sunk position; same record sizes, no FormID moves; one-time backup), into the
installed copy (correction 2026-11-14: at first also the staged copy, which put the load doors underground on the
next build; see "Doors underground" below); riverwood_doors.ps1 step 5 runs it after every install. Owner's run: 19
statics patched. Verified in game (owner, 2026-11-14): the statics are gone and the furniture can be sat on.

More sets (2026-11-14, after Sit was verified). The owner's survey of the template folders (furniture_anims.json):
leaningbartopfront, bartender, desklean, standing_sweep, standing_wipewall and the pharma / industrial / galley
workbenches all play Idle, Idle_Flavor01..NN (6 / 5 / 4 / 5 / 5 / 5 / 6 / 0), EnterFromStand, ExitToStand,
QuickExitToStand (sweep and wipe-wall also EnterInstant). furniture_anim_pack.standing_set fills them from one Skyrim idle
loop (mt_behavior's clips): RailLean (railleanidle / enter / exit), WallLean (wall_idleback*), Counter
(animobjectcounteridleloopright / enter / exit; the arms-on-counter and wiping loops are other poses, left for clip
stitching), LeanTable (idleleantable, _point as flavor, _enter / _exit), Sweep (animobjectsweepingidlebase, var1,
start; no Skyrim exit: Starfield's stays), Alchemy (craftingalchemybench stir / pound / tap, enter / exit), Enchant
(craftingenchantingbench idle / idlecircle / enter / exit, on the industrial workbench template), Cook
(craftingcookingpotstir / enter / exit), Tanning (craftingtanning idleb / idlea / enterb / exitb, wipe-wall template).
Every flavor slot is filled (a vanilla flavor would play Starfield's own pose mid-idle). make_furniture.ANIM_SET_RULES:
kind + EditorID -> set (the three lean markers share the lean_counter template but not their clips; the forge keeps
Starfield's). stance_plugin.FURNITURE_SETS: one keyword per set in this order (Sit's FormID unchanged), the set's
folder first in copies of the template keyword's entries. Offsets: COM_SHIFT keeps Sit's measured one; WallLean
(0, 0) (leaning back, while the template's actor faces a counter); the rest are aligned to their template's Idle.
Props (broom, ladle, scraper): unverified: Starfield's descriptor events are kept. Unverified in game.

Doors underground (owner, 2026-11-14, after the build with step 5: doors look wrong, none can be entered). The build
places each exterior load door at the staged exterior's static door (EXTERIOR_DIR); step 5 had also patched that staged
copy, so the rebuild read sunk statics and put the 7 load doors 1000 m down (and sank the statics again). Now step 5
patches only the installed copy, and PluginSpike stops if a staged door static is already disabled. Recovery: restore
both copies from their .before_ref_overrides backups (made on the first patch, i.e. the originals), rebuild.

Body shape (2026-11-14, owner: "the difference in body is going to cause issues with every animation, can we account
for that when we convert"). Plan: measure once how thick each body part is around its bone in both bodies
(fo4sf.bodyprofile: a radius grid per segment, by position along it and direction around it, from the skinned body in
its bind pose; scripts/armor/body_profiles.py), then in the retarget keep each hand's gap to the nearest body surface
(Skyrim's gap, on Starfield's surface) by two-bone arm IK, blended out as the hand leaves the body. Generalises
lift_hands (thighs only, tuned 0.13 m) to chest, belly, hips, the other arm.
Owner's first measurement (2026-11-14, body_profiles.json): Starfield's male body is NOT thicker. Mean radii Skyrim /
Starfield: chest 0.155 / 0.129, belly 0.142 / 0.127, thigh 0.090 / 0.083, upper arm 0.085 / 0.060, forearm 0.047 /
0.035 (Skyrim's skeleton ~8 % taller). The difference is proportion: Starfield's upper arm 0.27 m vs Skyrim's 0.33
(0.30 at Starfield's height), forearm 0.24 vs 0.23 (0.21), shoulder joint lower. Skyrim's arm rotations therefore land
the hand elsewhere relative to the body. Fixes to the measurement after that run: surfaces sampled by area (Skyrim's
body has 2453 vertices), hips measured hip joint to hip joint (Starfield's C_Hips -> C_Spine is 6 mm), points beyond
1.8x a segment's median distance dropped (armpit torso points on the upper arm), heights printed.
retarget.keep_contacts (hkx_to_af --body-profiles; furniture_anim_pack --body-profiles, which then drops
HAND_CLEARANCE): per frame and hand, each body segment near Skyrim's wrist (gap < 0.14 m, full below 0.06) pulls
Starfield's wrist to the same position along / direction around / gap from Starfield's segment surface; arm IK, hand
rotation kept. Unverified on real clips.
Owner's run with the fixed measurement and --body-profiles (2026-11-14): at equal height (Skyrim x0.896) the bodies
match within 10 % except the upper arm (Starfield 0.83x) and the pelvis (0.86x). keep_contacts: Sit 9 clips (thighs,
up to 0.156 m), WallLean 3 (forearms, belly, chest, hips; 0.139 m), Sweep 3 (0.12 m), RailLean 2 (0.092 m), the rest
under 0.04 m. Sit Idle by af_pose: hands 0.135 / 0.148 m above the hip-knee line, Starfield's chair Idle 0.129 / 0.136,
with no tuned value (lift_hands' 0.13 was set from that same chair). Unverified in game.

Shoulders and props (2026-11-15). Owner, in game: the tanner works 0.65 m from the rack holding a white cloth; seated
NPCs briefly hold the hands oddly; the wall lean's hands clip; "all animations seem to cause the shoulders to go
down". af_pose shoulders (owner's run): our sitting Idle 0.137 / 0.140 m below the neck, clavicle 10-11 deg below
level; Starfield's chair Idle 0.074 / 0.079 m, 7-9 deg above; our wall lean 0.151 m, 14 deg below; Starfield's bar
lean 0.014-0.027 m, 20-26 deg above. One systematic error: rest_alignment points Starfield's clavicle where Skyrim's
points, but the skeletons put the clavicle joint differently (37 deg apart at rest). Fix: a calibration from a pair of
clips doing the same thing (ours as converted without it, Starfield's), af_pose --calibrate-shoulders -> a body-frame
turn per clavicle (retarget.shoulder_calibration), applied in the retarget before the two-hand grip and the contacts
(apply_shoulder_offsets: the clavicle turns, its children keep their world rotations, so the shoulder joint moves and
the arm points as before); hkx_to_af / furniture_anim_pack --shoulder-calibration. First pair: Skyrim's seated idle
against Starfield's chair Idle; a neutral standing pair to check it against later. Calibrate from clips converted
WITHOUT the calibration (else it measures its own result). Tanning: COM_SHIFT (0, 0); the template's AnimObj* events
(AnimObjLoad / AnimObjDraw AnimObjectDishRag in standing_wipewall\enterfromstand.afx) are left out of every set but
Sweep (KEEP_PROPS). Unverified in game.
Owner's run with the calibration (2026-11-15): af_pose --calibrate-shoulders on our Sit Idle (converted without it)
against Starfield's chair Idle: turn 26.9 / 26.5 deg. After the pack with it: our Sit Idle's shoulders 0.085 / 0.082 m
below the neck, clavicle 5-6 deg above level (before 0.137 / 0.140 m, 10-11 deg below; Starfield's chair Idle 0.079 /
0.074, 7-9 above); the wall lean 0.089 / 0.082 m (before 0.151). Hands on the thighs unchanged (0.135 / 0.147 m), and
keep_contacts moves less (Sit up to 0.087 m, was 0.156; WallLean 0.075, was 0.139). Prop events left out: Sit 7
descriptors (Starfield's chair flavors carry props), Counter 3, Alchemy 2, Enchant 3, Cook 2, Tanning 4.

Lean spots on Skyrim's markers (2026-11-15, owner, in game with the calibrated shoulders: "leaning looks better" but
Hilde leaned facing along the walkway instead of at the rail, Hod stood ~0.3 m off the post). Their bases (SPECIAL
kinds: lean_counter, bartender, lean_table, sweep, scrape) kept the Starfield template's marker, right for Starfield's
own animations, not for Skyrim's clips (chairs and benches, on Skyrim's NIF markers, sit right). make_furniture now
stores skyrim_markers for those bases (the Skyrim NIF's furniture markers, or the reference itself for an idle
marker), and add_anim_keywords uses them when the base gets one of our animation keywords; crafting stations keep the
template's (Starfield's menu needs its marker). COM_SHIFT for RailLean / Counter / LeanTable / Sweep back to (0, 0):
Skyrim's clips at Skyrim's spots. Needs the pack for those sets and the Riverwood build. Unverified in game.
[Later: leans verified in game 2026-11-15, after Stand_Start and a 0.30 m shift.]
Owner's build after the switch (2026-11-15): every lean / counter / table / sweep base "1 markers from Skyrim"; model
cache "reused": 0 once more (the first build after the signature change; the next should reuse all 265).
Talking on our furniture (2026-11-15, owner: seated Hilde crossed her arms while talking, fine, then "puts them down
and they briefly go inside her body"): Starfield's own seated talk clips (furniture\common Idle_Dialogue01-07,
Talk_L01-L10, Talk_M01-M16, Talk_S01-S05) blended with our pose. The pack now writes, for every set, copies of its
own Idle under those 38 tags (TALK_SLOTS, talk_copies: descriptor with the tag and file name changed; the clip copied,
not converted again), found before Starfield's (our folder first). New files: needs the Creation Kit cache run.
Unverified in game.
Owner, in game after the talk slots (2026-11-15): seated Hilde still played Starfield's talk gesture (hand to chin, arm
across). On the owner's PC (verified): s2s_sit holds the 38 slot descriptors and clips (Idle copies, 4:54 / 4:10 PM),
and 8 AnimationFileData cache files name s2s_sit\talk_l01. So the gesture does not come through those furniture-graph
tags (supported). Suspect: a subgraph row of another role than Furniture (stance_plugin copies only Furniture rows)
that also matches chairs. scripts/armor/subgraph_rows.py lists every table row naming given keywords, any role.
Also seen: idle Hilde's shoulders low and hands sunk into her lap (a woman on the male conversion; the shoulder
calibration and body profiles are male), Hod still ~0.3 m off the post, Hilde slightly off the rail (facing now right).
Owner's checks (2026-11-15): subgraph_rows.py: "1607 rows; 5 match: Furniture 5" for AnimFurnChair / AnimFurnBench (no
other role, verified). The owner's survey (furniture_anims.json) shows the furniture graph linking NPC_IdlePartialBody
(variables iSyncPartialBodyBlend, iSyncInDialogueScene) and common\female holding IdlePartialBody, _Flavor01-04,
_Start, _Stop (common\pirate 01-02, plain common none): a woman's standing upper-body idles over our seated pose (hand to
chin, arms crossed; arms hanging into the lap = "shoulders down, hands inside her body"); men have none. So
TALK_SLOTS now also holds those 7 tags (PARTIAL_BODY_SLOTS), Idle copies like the talk ones. Supported, unverified in
game. Lean markers (owner's furniture.json): every lean / counter / table / sweep / tanning base's Skyrim marker is the
reference itself (offset 0; wall lean facing 0, rail lean 180), so Hod's remaining ~0.3 m is not the marker data.
Male player, hands into the body for a moment as he sits (owner, 2026-11-15): not the women's upper-body idles (men
have none). af_pose --gaps body_profiles.json checks each clip over all its frames: each hand's (wrist and palm)
smallest distance to the body's surface (Starfield's body profiles, posed by their joints; mean radius around the
axis) and the frames where it is inside; our sit enters against Starfield's chair EnterFromStand.
Owner's af_pose --gaps (2026-11-15): our sit enters (front / left / right) and Idle never put a hand inside the body
(closest +0.035 m); Starfield's chair EnterFromStand -0.001 m. Owner: the moment at the start of sitting looks like
the first conversion (arms back and twisted: the hand-IK pull). So a Starfield descriptor with bEnableHandIK still plays
there: the states we do not convert (Rear*, EnterInstant, LookDirections ...). The pack's copy step now copies every
such descriptor of the set's template folder and furniture\common into our folder with hand IK / prop events left out
(vanilla_leftovers; Starfield's clip with it; ones with nothing to leave out are not copied). Unverified in game.
Owner in game after the cleaned states (2026-11-15): Hod still ~a foot in front of the post, Hilde ~a foot back from
the rail; the seated player (already seated: the Wait prompt) every so often leans and drags the hands down into the
body: an idle flavor (af_pose --gaps had checked the enters and the Idle only). Suspect for the leans (supported):
Skyrim's enter clips carry root motion (to the wall / rail) that --no-root-motion drops; Hod too far forward and Hilde
too far back, each along the way they face, fits. scripts/armor/furniture_motion.py prints each set clip's root motion
end from Skyrim's animationdatasinglefile (DefaultMale, generators mapped through the behaviours).
Owner's results (2026-11-15): furniture_motion.py: Skyrim's chair front enter ends y +0.907 m turned 180 deg, rail
enter y +0.693, wall enter y +0.264 turned 180: Skyrim's marker is where the enter ENDS, so ours (no root motion, at
the marker from the start) stand where Skyrim's end; root motion does not explain the lean stand-off (corrected the
supposition above). Next suspect: the template's marker model (kept for the lean spots) and its own marker 0.3 m back;
needs the actors' getpos against the marker positions. Every Sit flavor checked by --gaps: never inside (closest
+0.050 m); test: flavors replaced by the Idle in place. The table's chair / bench rows are the pirate ones (generic
ones are HumanRace esm entries); benches read furniture\bench, women chair\female / bench\female first: the hand-IK
clean-up now scans those too (leftover_folders).
Owner's tests (2026-11-15): (1) flavors replaced by the Idle: the seated slump (arms straight, hands at the seat edge:
Starfield's chair pose made for armrests) still comes, so not our flavors. The pack now answers every template-folder
tag ours lack (chair, bench, their female folders, furniture\common) with the set's Idle unless it is an enter / exit
/ look / camera / flinch state (unanswered_tags; printed per set), those keep Starfield's clip cleaned of hand IK.
(2) Hod's getangle z 315.48 = his marker's heading 315.5 (console positions are in another frame than the plugin's, not
compared). The lean stand-off found: make_furniture.DEFAULT_SHIFT moves bartender / lean_counter markers +0.30 m along
the furniture's +y (measured 2026-11-08 for Starfield's bar-lean animation at the counter face), ahead of Hod (facing
0) and behind Hilde (facing 180): exactly the owner's "a foot". add_anim_keywords drops that default where our Skyrim
clips use Skyrim's markers (a --shift given on the command line stays). Needs the Riverwood build.
Owner's run (2026-11-15): Sit's only unanswered idle-like tag was Stand_Start (now our Idle; that is the Starfield
state behind the seated slump, supported); left to Starfield (cleaned of hand IK where it had it): Camera, EnterInstant,
LookDirections(_Head), RearEnterFromStand, RearQuickExitToStand, Flinch. Other sets: none idle-like unanswered. The
build put the lean / counter / table bases on Skyrim's markers without the 0.30 m default shift.
Owner in game (2026-11-15) after Stand_Start and the 0.30 m shift: the leans are right ("leaning on the wall
correctly", Hod and another NPC against their posts, verified). The seated arms-back moment still comes (player and
Hilde). scripts/armor/furniture_graph_probe.py: every tag the chair / bench graphs (and the graphs they link) play,
resolved through each HumanRace esm entry's and table row's folder chain against our folder, hand-IK descriptors
marked, to find what still plays Starfield's own clip.
Owner's furniture_graph_probe (2026-11-15): HumanRace's own chair / bench entries read chair\animflavor (32 tags),
chair\female\animflavor (27), bench\animflavor (18), bench\female\animflavor (23) BEFORE chair / bench; the wrapping
graph renames tags (prefix "Relaxed", suffixes PoseA / PoseB / PoseC) and plays GripOffset_LeftArm / _RightArm (no
folder answers those: nothing plays). So the seated arms-back moment: renamed states from animflavor (Starfield's
armrest pose), supported. The pack now scans the animflavor folders and answers a renamed tag whose base ours answer
with our clip of the base (base_tag: RelaxedEnterFromStand -> our EnterFromStand), other idle-like ones with the Idle.
Beds (owner, in game: NPCs sleep sideways): Skyrim's bed markers and the cot template's read alike (rotation 0, entry
left / right; Skyrim's double bed sleepers side by side along x, so the beds run along y), so Starfield's sleep
animation lies along the marker's x: make_furniture.DEFAULT_TURN bed -90 (the head pointed at the wall with the pillow
to the left: a quarter turn counter-clockwise from above; Bethesda's z is clockwise). --turn bed=90 / riverwood_doors
-FurnTurn "bed=90" if the head ends at the foot. Unverified in game. [Later: still sideways (Faendal, Delphine,
2026-11-15): open.]
Owner's anim_cache_clips (2026-11-15, after the CK cache run): the 8 cache files naming s2s_sit resolve 862 clips
elsewhere: 263 chair\animflavor, 181 chair\female\animflavor, 158 bench\animflavor, 136 bench\female\animflavor
(<mood>_<clip>.af: thinking, confident, crosslegs, executive, relaxed, tablet, analyzeangry, bored, depressed, fancy,
slouched, analyze, armscrossedcasual, recline, sandwich; each over idle / flavors / sit_start / stand_start / talk /
lookdirections), common (93: casting, ladders, locomotion, relaxed_idlepartialbody_<prop> incl. handsbehind,
armcrossed), common\female 7, common\pirate 5, and chair / bench EnterInstant, LookDirections(_Head),
RearEnterFromStand, furniture\common Camera / Flinch. Verified: so the brief upper-body takeover on our seat is a mood
variant (no descriptor of its own; found by file name along the chain). The pack now copies our clip of the base under
every such variant name into our folder (mood_variants); LookDirections variants stay Starfield's (no base of ours).
Verified (owner's anim_cache_clips on the regenerated CK cache, 2026-11-15): after mood_variants (Sit 352 variants,
the other sets 95-119 each, mostly the upper-body prop variants) the clips the s2s_sit cache files resolve elsewhere
fell from 862 to 121: the game does find mood variants by file name in our folder. In game unverified.
Owner's S2SCombat log (2026-11-15, player sitting on our chair): the sit-down sends LoadFurnitureGraph
'AnimTextData\Tables\Graphs\FurnitureRandomSitChair.agx' (an event our enter descriptors carry from Starfield's chair
template), then idleChairSitting, IdleFlavor (+2 s), FlavorEnd (+13 s), IdleFlavor (+14 s). So a second graph, Starfield's
random-sit chair graph, runs on our chairs with its own flavors; every earlier check covered FurnitureHeadTracking_Wrapping
only. furniture_graph_probe --graph FurnitureRandomSitChair resolves its tags.
Owner's listing of LoadFurnitureGraph payloads in Starfield's furniture descriptors (2026-11-15): FurnitureRandomSitChair
41 (bar stools, benches, chairs), FurnitureGenericSit 45 (executive chairs, character creation, console seats),
FurnitureFireWeapon 8, FurnitureSyncIdle 13. FurnitureRandomSitChair exposes one unnamed animation node and reacts to
IdleSitting (furniture_graph_probe --graph): its clips are chosen at run time. The Sit set's descriptors, ours and the
Starfield ones copied into our folder (EnterInstant: NPCs already seated when the cell loads), now load
FurnitureGenericSit instead (GRAPH_SWAP, swap_graph). Unverified in game.
Cause found (owner's search of every non-S2S mod, MO2 Overwrite and the game's Data, 2026-11-15): leftovers of the
first sitting tests replaced Starfield's own chair clips with the early (hand-IK, arms-back) conversion: MO2 mods
SkyrimChairs_replace (30 files: chair\Idle and chair\animflavor\<mood>_Idle) and SkyrimChairIdle_replace (chair and
chair\female Idle), and loose files in <Starfield>\Data\Meshes\actors\human\animations\furniture\chair (Idle.af / .afx,
female too; moved to C:\Modding\work\old_chair_test_backup). Every fall-back to a Starfield chair clip (the random-sit
graph's flavors, mood variants) played that old conversion: "the exact same way it always has". Also seen: about 25
old SkyrimMelee_* test mods each with meleeattacks.agx / player_melee.agx (the lowest enabled one wins). The Creation
Kit's DynamicIdleData (per set, the random idle lists) is now copied with the cache too. In game unverified.
Verified in game (owner, 2026-11-15): with SkyrimChairs_replace / SkyrimChairIdle_replace off and the loose chair files
moved out, the seated slump is gone ("appears fixed"). The talk / upper-body / mood-variant copies, the animflavor
answers and the FurnitureGenericSit swap stay: each keeps a Starfield clip from playing over ours, and sitting works
with them.
Owner in game (2026-11-15): Faendal now goes outside (work package verified); he still sleeps across the bed after the
-90 turn (to check: furniture.json's bed markers and the actor's vs the bed's getangle z). Embry sweeps with our Sweep
set but no broom in hand, arms placed for one. Owner's choice: convert Skyrim's broom now (not Starfield's sweep).
Needs: the broom NIF as a Starfield animation object, an ANIO record, our Sweep descriptors' AnimObjLoad / Draw naming
it, and the prop bone (Skyrim AnimObjectR -> R_AnimObject1, now in NOT_ANIMATED) keyed in the sweep clips.
scripts/armor/anim_object_probe.py gathers both games' facts first.
Skyrim's broom (2026-11-15, owner's anim_object_probe): Skyrim has no broom ANIO; its only broom mesh is
meshes\clutter\common\broom.nif (no Prn, collision). Skyrim's sweep clip (animobjectsweepingidlebase, 275 frames) holds
AnimObjectR (under NPC R Hand; rest t (0, -2.43, 7.16)) fixed at t (-24.62, -23.43, 14.21) units, q (-0.3023, -0.7091,
-0.551, -0.3199): the prop rides rigidly in the right hand ~0.53 m from the wrist (the handle held, the head below).
Starfield: AnimObjectBroom (00190D68) model AnimObjects\animobjectbroom.nif, Prn AnimObjectA (under Root); its sweep idle
keys AnimObjectA / C / D, R_AnimObject1 (under R_Wrist, identity rest) and Weapon; the template's enter / enterinstant
send AnimObjLoad / AnimObjDraw AnimObjectBroom, the exits AnimObjUnequipAll. Built: retarget.place_props (a Starfield prop
bone takes Skyrim's prop world rotation and its world offset from the hand, from the Starfield hand) via hkx_to_af
--prop AnimObjectR=R_AnimObject1 (the bone then written, not NOT_ANIMATED); furniture_anim_pack SET_PROPS (Sweep) and
PROP_SWAP (its AnimObj payloads AnimObjectBroom -> S2S_AnimObjectBroomSkyrim); stance_plugin.PROP_OBJECTS (ANIO copy of
AnimObjectBroom, model S2S\AnimObjects\BroomSkyrim.nif, FormID PROP_INDEX 48); anim_object_convert.py (Skyrim's broom
converted, root renamed, Prn R_AnimObject1, collision dropped). Assumption (supported): Skyrim's animation-object broom
had the clutter broom's geometry origin at AnimObjectR. Unverified in game.
Owner in game with the broom (2026-11-15): it appears and mostly follows the sweeping, but (1) the hands hold the
handle for seconds before it appears, and (2) at the end it detaches entirely. (1) the AnimObjLoad / AnimObjDraw frames
were Starfield's enter's; now frame 0 in our prop sets' descriptors (props_at_start). (2) Skyrim has no sweep exit, so
our set plays Starfield's exits, which key R_AnimObject1 for Starfield's setup (broom on AnimObjectA; its sweep idle holds
R_AnimObject1 1.16 m from the wrist): now, for sets with props, every non-additive Starfield clip of the template
folders is copied into ours (vanilla_leftovers force) and rewritten with the prop bone held at our Idle's hand pose
(pin_bone: CALUMI read-back, dense keys, root-motion header kept), until the exit's AnimObjUnequipAll; the mood
variants are made after that, so their exits use the pinned copies.
Owner in game (2026-11-15): Delphine also sleeps across her bed (Sleeping Giant), head off the side; her getangle z 180.
Needed next: the bed's getangle z (click the bed), to tell whether the sleeper follows bed + marker rotation at all.

## Smithing (2026-11-16)
Owner: "let's work through the smithing animations. These are going to be more complicated because in Skyrim the
character takes a sword, puts them in water trough, and also puts them in the forge, etc. There's hammering, it's a
whole thing. Right now, as in other places, there is a white outline of certain things around the smithing object."
So far the forge / smelter play Starfield's industrial workbench, the anvil Starfield's standing hammer table, the
grindstone Starfield's weapon bench (table above): Starfield's own animations and props. Skyrim's smithing is not
one idle loop like the sit / lean / sweep sets but a sequence of clips with props (hammer, tongs, the blade) loaded
and swapped between them. First the facts: scripts/armor/smithing_probe.py (read-only) prints the smithing stations'
records (models, keywords, markers and their animations; the matching IDLE and ANIO records: the props), every
behaviour state machine that plays smithing clips (states, the clips under each, transitions with their events: the
order the sequence runs in), the clips' triggers (AnimObjLoad / AnimObjDraw with the prop's name), and each clip
file's duration and annotations. skyrimbehavior now reads hkbClipTriggerArray (time, event, payload, flags) and
hkbStringEventPayload (data) (layout **verified** by the owner's run: event names and the payload
AnimObjectBlacksmithForgeIron come out as Skyrim's).

The "white outline" (owner's screenshots, 2026-11-16): big untextured grey shapes - a blade and a cone in the forge pit
(FURN 10000F54, our forge: model BlacksmithForgeMarker.nif) and a grey tangle of tool shapes by the anvil. Skyrim's
furniture marker models (*Marker.nif: the forge, smelter, hammer table / wall, ...; the station itself is a separate
static) hold editor-only helper geometry Skyrim does not draw (supported hypothesis). Now skyrimconvert leaves out every
shape of a *Marker.nif model and, in any model, shapes named or under a node named EditorMarker*
(skyrimnif.editor_marker_blocks); a model left with nothing becomes an empty model, so the furniture keeps its markers
and draws nothing. The build's stats count editor_marker_shapes. skyrimconvert.py changed: one full reconversion.
Correction (owner, 2026-11-16 11:36, after that build: 119 shapes dropped, and the forge is gone entirely, pit and
anvil too): BlacksmithForgeMarker.nif holds the real forge as well as the helpers, so "every shape of a *Marker.nif"
was wrong. Now (skyrimnif.editor_only): EditorMarker-named shapes anywhere, and in a *Marker.nif only untextured shapes
(a lighting shader with no diffuse, or no shader; effect shaders stay with the flame code). The stats line lists each
model's dropped shapes (editor_marker_models: name and reason) as evidence. Root motion of the smithing clips (owner's
furniture_motion --clips, **verified**): none for the forge, anvil and smelter loops (the forge's walk to the trough is
in the body's own track, so --no-root-motion keeps it); the grindstone enter / exit move 2 cm; CraftingSmelterPour
moves 0.985 m to the side and turns 106 deg (it is also the smelter's exit).
Owner's build with the corrected rule (2026-11-16 11:46): the forge pit and anvil are back, the grey shapes gone
(screenshot). **Verified** what they were (editor_marker_models): BlacksmithForgeMarker.nif holds an untextured
editor preview of a whole actor skeleton (NPC Root, COM, MagicNodes, weapon / shield / quiver / cloak / robe / tail
bone boxes, camera nodes), the props (BlacksmithNoviceHammer, BlacksmithForgeIron, AnimObjectR / L / A / B) and a
trigger plane: 71 shapes; plus EditorMarker shapes in the dummy weapons, Whiterun plaque triggers, bucket / log pile /
chopping block / lean / invisible chair markers.
Forge set (first smithing set, built 2026-11-16; untested in game): furniture_anim_pack SETS["Forge"] (folder
furniture\s2s_forge, the industrial workbench template): EnterFromStand = BlacksmithForgePull (iron out of the fire),
Idle = BlacksmithForgeHammer, Idle_Flavor01-06 = BlacksmithForgeTemper (to the trough and back to the hammering pose;
Discard is left out: it ends before a new Pull, so it would jump), Exit = BlacksmithForgeExit; COM_SHIFT (0, 0).
stance_plugin keyword S2S_AnimFurnSkyrimForge (FURN_INDEX + 10); make_furniture gives the forge the set and, for it
alone among crafting stations (SKYRIM_SPOT_SETS), Skyrim's own forge marker: the sequence (fire, anvil, trough) is laid
out around it. No props yet (the hands mime the hammer and the iron): next, Skyrim's hammer and hot iron as Starfield
animation objects (as the broom). Grindstone next too (its Starfield template folder first).
Forge pack (owner, 2026-11-16 11:53): 10 clips, 0 failed, with the shoulder calibration (26.9 / 26.5 deg) and body
profiles (hands moved at most 0.011 m); 20 files in s2s_forge. Forge props (owner's anim_object_probe, **verified**):
the clips key AnimObjectR, fixed in the right hand (the hammer: -0.16, -1.83, 5.96 units from it), and AnimObjectL: in
the Pull it starts in the fire (-120.9, -43.0, 218.1 units from the left hand) and travels 364 units into the hand; in
the Hammer / Temper it stays fixed 33 units (0.47 m) from the left hand (the iron held out). AnimObjectA / B never move.
Starfield's industrial template loads AnimObjectIndustrialWorkbench01 in Idle_Flavor02 only (left out with the other
prop events). Built: SET_PROPS Forge (AnimObjectR=R_AnimObject1, AnimObjectL=L_AnimObject1: place_props as for the
broom); SET_PROP_OBJECTS: our enter descriptors load and draw S2S_AnimObjectForgeHammerSkyrim and
S2S_AnimObjectForgeIronSkyrim at frame 0 (the iron then sits in the fire until the Pull lifts it), the exits unequip
all; stance_plugin.PROP_OBJECTS: their ANIO records (PROP_INDEX + 1 / + 2); anim_object_convert converts every
PROP_SOURCES model (Skyrim's AnimObjectBlacksmithForgeHammer / Iron.nif, the broom), the attach bone from the Skyrim
model's own Prn (AnimObjectR / L -> R_ / L_AnimObject1; printed) else the default. Unverified in game. [Later:
verified in game, the whole forge sequence with the hammer and the iron swap (2026-11-16 13:34, 17:15).]
Owner's run (2026-11-16 12:10, **verified** from its log): Skyrim's hammer model's Prn is AnimObjectR, the iron's
AnimObjectL (-> R_AnimObject1 / L_AnimObject1); both converted (the iron 2 shapes, one effect shape without a
material); the pack placed both props in every clip (hammer 2-8 cm from the right wrist; the iron 0.2-0.4 m from the
left one, 2.8 m away in the fire at the Pull's start); the build gave the forge "Skyrim animations (Forge), 1 markers
from Skyrim". In game unverified. Grindstone set (2026-11-16; the owner's folder listing has
workbench\weaponworkbench): Enter / Spin (Idle) / Exit of the sharpening wheel, on Skyrim's wheel marker
(SKYRIM_SPOT_SETS), every other idle-like slot answered with the Spin; no props (none found for the wheel).
Owner in game (2026-11-16 12:21-12:23): Alvor stands beside the forge and never uses it; for the player the
"Industrial Workbench" prompt shows only from one narrow angle and E does nothing (as Starfield's own chem bench on
2026-11-09). SfInspect (owner's, **verified**): WorkbenchIndustrial: Flags 0, keywords without FurnitureClassWork,
marker (0, -0.8, 0), activation angle 180; NPCRepair_ToolStanding_Hammer: Flags IgnoredBySandbox, IsMarker,
PackInUseOnly, marker model RepairToolHammer_Marker.nif. The furniture Riverwood's NPCs do work at in game (tanning
rack: NPCStanding_WipeWall; sweeping: NPCSweeping; Orgnar's bar: NPCBartender_Standing) all carry FurnitureClassWork
(owner's furniture_anims.md). So the forge and the grindstone are now NPC work furniture on the wall-wipe template
(make_furniture kinds "forge" / "grindstone"; the smelter stays the industrial workbench), their sets on its folder
(standing_wipewall: 5 flavors, EnterInstant = the Idle with the props loaded), the keywords' entries copied from
AnimFurnStanding_WipeWall's. Starfield's crafting menu at the forge is given up (it did not open). Supported
hypothesis: Alvor's SandboxWorking package picks FurnitureClassWork furniture.

Skyrim's smithing, **verified** from smithing_probe (owner, 2026-11-16; Skyrim.esm and mt_behavior.hkx):
| station (FURN) | model | enter idle | clips (state machine order) | props (ANIO) |
|---|---|---|---|---|
| CraftingBlackSmithForge 0CAE0B (NPC work) | BlacksmithForgeMarker.nif | IdleBlackSmithForgeEnter | BlacksmithForgePull 13.9 s (takes the iron from the fire; AnimObjDraw AnimObjectBlacksmithForgeIron at 2 s) -> BlacksmithForgeHammer 1.7 s (loop, CountDownTick) -> RandomTrough: BlacksmithForgeTemper 9.4 s (quench at 3.3 s, back to Hammer) or BlacksmithForgeDiscard 6.7 s (quench-drop, then BlacksmithForgeRestart -> Pull); exit BlacksmithForgeExit 2.0 s | AnimObjectBlacksmithForgeIron, AnimObjectBlacksmithForgeHammer |
| CraftingBlacksmithAnvil 01A2AD (player smithing) | BlacksmithAnvil.nif | IdleBlackSmithingEnterStart | BlackSmithAnvilEnter 1.0 s -> BlackSmithAnvilHammer 1.7 s <-> BlackSmithAnvilIdle 9.1 s; exit BlackSmithAnvilExit 1.0 s | BlackSmithHammerAnimObject, BlackSmithHotIronAnimObject |
| CraftingBlacksmithSharpeningWheel 06E9C2 | BlacksmithSharpeningWheelAnimating.nif | IdleSharpeningWheelStart | BlacksmithSharpeningWheelEnter 2.0 s -> Spin 9.1 s (loop); exit 2.0 s | - |
| CraftingSmelterMarker1 09C6CE | SmelterMarker.nif | IdleSmelterEnter | CraftingSmelterEnter 2.0 s -> CraftingSmelterShovel 6.0 s (loop) -> CraftingSmelterPour 12.3 s (also its exit) | - |
| HammerTableMarker / HammerWallMarker | *Marker.nif | IdleHammerTable / WallEnter | AOHammer(Wall)Enter -> Loop x2 -> Idle (9.1 s) -> Loop ...; exit | AnimObjectHammerTable / Wall |
| CraftingBlacksmithArmorWorkbench 0D932F | BlacksmithWorkbench01.nif | - | none found under the smithing names | - |
So the trough, the fire and the hammering the owner describes are the forge's NPC sequence (the forge marker covers
fire, anvil and trough), one long loop of clips; the anvil is the player's (and Alvor's) hammer-and-rest loop.
Plan: one set per station in furniture_anim_pack, as the earlier standing sets: Anvil (Enter, Idle = Hammer, flavors
= the 9 s rest, Exit), Forge (Enter = Pull, Idle = Hammer, flavors = Temper / Discard, Exit), Grindstone (Enter, Idle
= Spin, Exit), Smelter (Enter, Idle = Shovel, flavor = Pour, Exit = Pour). Two unknowns first: (1) whether the forge
clips walk (to the trough and back): furniture_motion.py --clips prints each clip's root-motion end and farthest point;
the earlier sets were converted without root motion; (2) where the props are loaded (none of the clips' own triggers
loads the hammer: the states' enter events, not read yet).
**Verified in game** (owner, 2026-11-16 13:34): "it's working!" (the forge on the wall-wipe NPC work template, Alvor
at it with Skyrim's clips). Missing: the sounds. Skyrim's come from the forge machine's clip triggers
(smithing_probe: SoundPlay.NPCHumanBlacksmithHammer / ...Distant on each blow, NPCHumanBlacksmithForgeQuench at 3.3 s
of the Temper, ...QuenchDrop in the Discard, OBJBlacksmithForge and NPCHumanBlacksmithForgeTake in the Pull); our
descriptors carry none. Starfield's own sound events in descriptors (name, payload kind) are read first:
scripts/armor/afx_events.py (read-only) lists the events of given furniture folders (the standing repair hammer
hammers too) and, over every .afx, the event names and the sound payloads matching hammer / metal / steam / water ...

**The fire and the bellows** (owner, 2026-11-16: "going back and forth between hammering and then putting the sword in
the trough ... in skyrim they usually also pull the ropes on the forge"). Supported hypothesis: Alvor is placed at the
forge, so he enters with EnterInstant (the Hammer) and the Pull, the only clip at the fire, never played; the flavors
were all Temper. Skyrim's other trough branch, Discard (drop the iron) then Pull (a new one from the fire, the bellows,
back to the hammering pose), is now one flavor: hkx_to_af takes CLIP A.hkx+B.hkx (retarget.concat: resampled, frames
appended, common bones, annotations shifted; the report's join_turn_deg is the largest bone turn across the cut, ~0
when the clips chain). Flavors: Temper, Discard + Pull, Temper, Discard + Pull, Temper. Unknown: whether Skyrim hides
the iron during the Discard (its iron bone jumps from the drop to the fire at the cut).
Owner's pack run (2026-11-16 13:44): Discard + Pull converted (201 + 417 frames) but join_turn_deg 103.6, which may be
a prop bone (the iron's AnimObjectL jumps from the drop to the fire) or a real body jump. join_turn_deg now counts body
bones only and join_worst names the three largest; clip_join.py (read-only) prints, for every ordered pair of the forge's
clips, how far B starts from where A ends, so which clip really follows the Discard is read rather than assumed.
Starfield's descriptors (afx_events, 20315 .afx): SoundPlay occurs 23 times, none in the repair-hammer, wall-wipe or
workbench folders and none with a hammer / metal / water payload; afx_events --name SoundPlay lists all 23.
clip_join (owner, 2026-11-16 13:49, **verified**): Pull > Hammer 0.0 deg, Hammer > Temper 0.0, Temper > Hammer 2.7,
Hammer > Hammer 1.3, Hammer > Discard 4.0, Temper > Discard 0.1: the hammering pose is shared. The Discard ends on no
clip's first pose (Discard > Pull 62.7 deg in the left arm and head, the closest; > Hammer 99.9); the Pull starts from
standing (Exit > Pull differs in the fingers and Camera3rd only). So Skyrim's Discard -> Restart -> Pull is a blending
transition, not a chain. The flavor now crossfades its join (JOIN_BLEND 0.8 s, an assumption: Skyrim's transition
length not read; hkx_to_af --join-blend, retarget.concat blend: prop bones take the Pull's keys through the overlap)
and swaps the iron (CLIP_EVENTS: AnimObjUnequip of the iron where the Pull part starts, AnimObjLoad + AnimObjDraw 2 s
into it, Skyrim's own draw time), so it does not fly from the drop to the fire.
Sounds: afx_events --name SoundPlay (verified): all 23 are grenade / mine throws, payload a name (WPNGrenadeThrow).
sound_records.py (read-only) finds which Starfield.esm record type holds that name and lists hammer / metal / steam /
water / fire EditorIDs of that type, the candidates for Skyrim's forge sounds.
Skyrim's own forge sounds (owner, 2026-11-16: "why can't we just grab the skyrim sounds ... We are already converted all
the voices"): the voices play without new sound records because a dialogue line's audio is found by file name
(Sound\Voice\<plugin>\<voice type>\<id>.wem, voice-pipeline.md) through events Starfield already has. A SoundPlay
payload instead names a sound record that points at a Wwise event in a soundbank; Skyrim's files need an event and a
bank of our own (Starfield.wproj, the Creation Kit's Wwise project, Wwise 2021.1.14 as for the voices) and a record in
our plugin naming it. Loose .wem files in Data\Sound\SoundBanks replace an existing sound by ID (Nexus guides), which
would change that sound everywhere. sound_records.py sections 4-5: a vanilla sound record's subrecords (its link to
Wwise) and Skyrim's forge sounds followed SOUN -> SNDR -> files.

**Grindstone set removed** (owner, 2026-11-16 14:58: "Can we remove the grindstone stuff for now"; the tanning rack
has not been used in game since the build that added it, 13:29, which also moved the forge onto the tanning rack's
wall-wipe template). The sharpening wheel is Starfield's weapon workbench again (make_furniture CRAFTING ->
weapon_bench, Starfield's animations, no Skyrim set), its keyword entry left out of stance_plugin (the last set, so no
other keyword's FormID moves), its set out of furniture_anim_pack. Its clips, for later: Enter / Spin / Exit of
blacksmithsharpeningwheel*.hkx on Skyrim's wheel marker. Unresolved: whether the tanning rack stopped because of the
grindstone, the forge sharing its template, or NPC save state; the owner's next test after this rebuild tells.

**Forced vs chosen** (owner, 2026-11-16 17:15-17:28, verified): with `cf "Actor.SnapIntoInteraction" <forge>` Alvor
plays the whole forge sequence (hammer, temper, Discard + Pull with the iron swap), so the clips, descriptors and cache
work. Without it he never walks to the forge on his work schedule (two in-game hours, after a coc, so not save state);
his package S2S_AlvorWork8x12 (formids.json 3763 = 0xEB3) is in FO4Port.esm. The forced path skips what the sandbox
checks (record flags, keywords, markers, entry sides, pathing, ownership). furniture_record_probe.py (read-only)
prints our forge / tanning records beside the vanilla wall-wipe template, and the sweep / rail lean (chosen on
schedules) beside theirs, with the differences.
package_coverage.py (read-only): per NPC and package, the location (reference / cell, Skyrim's radius) and the
furniture references inside it, to check whether a schedule's area holds the forge, the tanning rack or the rail
(owner: "do we know if their schedules are aligned to even work with that"). What changed for that furniture, by
commit: 11-14 sets added; 11-15 16:33 lean / counter / table / sweep / tanning on Skyrim's own markers, 17:51 the
bar-lean 0.30 m shift dropped; 11-16 11:25-11:39 untextured shapes of *Marker.nif models dropped (the tanning rack and
forge models are TanningRackMarker.nif / BlacksmithForgeMarker.nif; the last build dropped one shape, milllogpile's),
11:48 Forge set, 12:10 Grindstone set, 13:18 forge (and grindstone) moved onto the tanning rack's wall-wipe template,
15:02 Grindstone removed. The schedule conversion (make_schedule.py) last changed 11-15 18:30 (multi-location work and carry packages).
Owner, 17:32: with her chair disabled Hilde leans on her rail (the sandbox preferred the chair: rail lean works);
Alvor "seems to hit a weird walk before he goes back to his neutral position", an approach that fails. Skyrim's
crafting markers allow entry from Behind only, and the forge's own model stands around that spot; make_furniture
ANY_SIDE_SETS (Forge, Tanning) now lets those spots be entered from every side (supported hypothesis; the owner's
next build tests it: furniture records only, no animation or cache step).Owner, 17:34-17:35 (screenshot): Alvor standing between the trough and the rail behind the forge spot, "keeps
shifting his legs like he wants to move but is stuck": the approach point Behind the marker (toward the rail / post)
is where he stops, consistent with an unreachable or blocked entry side.
Owner, 17:49: "the tanning rack WAS being used before this" (the 13:18 move of the forge onto the tanning rack's
wall-wipe template). Supported hypothesis to test: a second furniture on that template stops NPCs walking into the
tanning rack. riverwood_doors -SkipKind forge (make_furniture --skip-kind) builds with the forge left a static: if Hilde
then tans by herself, sharing the template is the cause. Note on 13:34 ("it's working!"): an NPC who is in his work
package when the cell loads is placed into the furniture directly (EnterInstant), which may be what was seen; walking
in (EnterFromStand) is what fails now.
**Verified** (owner, 17:55, the -SkipKind forge build): "she used the tanning rack". Two of our sets on one Starfield
template (the forge and the tanning rack on NPCStanding_WipeWall / AnimFurnStanding_WipeWall) stop NPCs walking into
either (forced in, both play). Mechanism unresolved (one guess: the walk-in data is kept per template / animation
keyword, so one set's entry is used for the other). Each set gets its own template: work_templates.py (read-only)
lists Starfield's FurnitureClassWork furniture by animation keyword, the ones our sets use marked, for the forge's.
work_templates (owner, 18:03, verified): 65 FURN with FurnitureClassWork, 54 animation keywords; ours use WipeWall,
Sweep, Bartender. Standing candidates with a keyword of their own and enter / exit through geometry: NPCWelder
(0025B9D1, AnimFurnWelder), NPCRepairImpactWrench_Standing (0007BDAA, AnimFurnRepair_ToolStanding), NPCWipeTable
(003B2A66), NPCStandingRummage (00122F06). The header flags of NPCRepair_ToolStanding_Hammer (IgnoredBySandbox per
SfInspect) equal NPCStanding_WipeWall's (0x10812010), so that flag lives elsewhere in the record. Before moving the
forge, furniture_anim_survey --template FORMID=EDID reads the candidates' folders (slot names, flavor counts).
**The forge on its own template** (2026-11-16 18:06): furniture_anim_survey --template (owner's): the welder
(NPCWelder 0025B9D1, AnimFurnWelder, FurnitureClassWork, enter / exit through geometry) plays furniture\welder:
EnterFromStand, EnterInstant, ExitToStand, QuickExitToStand, Idle, Idle_Flavor01-04, LookDirections(_Head), on
FurnitureHeadTracking_Wrapping like the wall-wipe. The Forge set moves there (make_furniture "forge" -> NPCWelder,
stance_plugin Forge on AnimFurnWelder, the pack on furniture\welder with 4 flavors: Temper, Discard + Pull twice), and
the tanning rack has NPCStanding_WipeWall to itself again. Unresolved: whether Alvor then walks into the forge (the
rail / wall / counter leans share AnimFurnLeaningBartopFront and all work, so sharing alone may not be the whole story;
the forge's own walk-in, a 13.9 s Pull without root motion, is the other suspect).
Owner, 18:23-18:26: on the welder build Alvor stands at a PatrolIdleMarker (our "stand" furniture, hands behind his
back) most of his work day and never picks the forge; Hilde "still chooses the chair over everything when she can".
Two unverified levers: package Energy (make_schedule x 0.01 on the scale of ShopkeeperSchedules.esm, a mod; Starfield.esm's
own values never read: energy_survey.py) and Skyrim's idle-marker timers (IDLT, not carried into our furniture:
idle_marker_timers.py). Both read-only.
Owner, 18:44-18:46 (energy 50 build): Alvor now moves between spots (crossed arms at the bench, the forge spot, past
the tanning rack) and Hilde leans: the energy fix works. At the forge he stands on its spot in a neutral pose and never
starts; the console `activate <Alvor>` on the forge does nothing. Suspect: our walk-in, Skyrim's 13.9 s Pull as
EnterFromStand. A/B: furniture_anim_pack --vanilla-enter Forge leaves the welder's own walk-in (our props then load
only with EnterInstant; the hammer may be missing after a walk-in in that test).
Owner, 20:27 (invisible-marker A/B with energy 50, --vanilla-enter forge): Alvor still never works the (invisible)
forge or his tanning rack; Hilde sits. So neither the solid model nor our walk-in is the cause (the walk-in A/B:
"nothing"). Common to the forge and tanning racks and not to the bar (Orgnar uses it): FurnitureSpecial, which
Starfield's NPCBartender_Standing carries and Skyrim's crafting stations carry for the sandbox's "Allow Special
Furniture" (on in Alvor's and Hilde's packages). make_furniture SPECIAL_SETS (Forge, Tanning) -> extra_keywords
["FurnitureSpecial"], PluginSpike adds them by EditorID (supported hypothesis; next build tests it).
Owner, 20:37 (FurnitureSpecial build): neither Alvor nor Hilde uses the forge or a tanning rack; why Hilde tanned
now and then before is unknown. Tried and ruled out for choosing: package energy (fixed, verified otherwise: they now
rotate), template sharing (forge on its own), any-side entry, our walk-in, the solid model, FurnitureSpecial. Next,
evidence rather than guesses: work_spot_usage.py (read-only) finds how Starfield.esm itself gets NPCs onto its work
spots (actors' linked references and their keywords, packages naming the references, ownership). Fallback that does
not depend on the sandbox: a package of Alvor's that names the forge itself (Starfield's own template for "use this
furniture"), as Skyrim's working sandbox does in effect.
**Owner, 21:16 (FurnitureSpecial build, the welder's own walk-in): "he randomly just used it"** - Alvor walked into the
forge by himself and hammered (screenshot: hammer in hand, at the anvil), the first time on a schedule. One sighting:
FurnitureSpecial (the sandbox's "Allow Special Furniture") is the supported cause; repeated use over a work day, and
Hilde's tanning with her chair present, would confirm it. Then: our walk-in (the Pull) back without --vanilla-enter.Owner, 21:17 (same build): Alvor kneeling at his tanning rack, scraping (Skyrim's tanning clip), also the first time
by himself. Two different pieces chosen right after FurnitureSpecial went on them (never before in any build today):
FurnitureSpecial is the cause (supported, strongly). Open: whether other sets NPCs should pick by themselves (cooking
pot, alchemy, enchanting on Starfield workbench templates) need it too.
**Grindstone back** (owner, 21:19: "Let's add the grindstone now and the workbench so everything he can do is added"):
on a template of its own, NPCRepairImpactWrench_Standing (0007BDAA, AnimFurnRepair_ToolStanding, FurnitureClassWork;
furniture\repair_toolstanding: Enter / EnterInstant / Exit / QuickExit, Idle, 9 flavors), FurnitureSpecial, every
entry side, Skyrim's wheel marker; clips Enter 2.0 s / Spin 9.1 s (idle and all 9 flavors) / Exit 2.0 s.
The armor workbench next: smithing_probe found no clip under its own name (0D932F BlacksmithWorkbench01.nif); the
HammerTable markers' clips (AOHammer... enter / loop / idle / exit, prop AnimObjectHammerTable) are the candidate;
smithing_probe --match on them gives the file names before a Workbench set (template: NPCWipeTable, 003B2A66).
Owner, 21:24: the forge and tanning racks are seen in use only right after a passtime (placed straight in), never
walked into, and the forge stays "very very rare". Two problems, then: choosing (FurnitureSpecial) and walking in. Ours
are the only work spots with a solid model around the spot; Starfield's chairs with a model at the spot carry
IgnoreCollisionAtRefForInteractionsKeyword, now added to Forge / Tanning / Grindstone (SPECIAL_KEYWORDS). To see a
walk-in: after a passtime, watch in real time until he leaves the furniture and comes back.
workbench_probe (owner, 21:25, verified): Skyrim's CraftingBlacksmithArmorWorkbench 0D932F carries FurnitureSpecial (as
do the alchemy / enchanting benches and HammerTableMarker: Skyrim's crafting stations are special furniture, as our
fix assumed) and no clip of its own; IdleHammerTableEnter plays HammerTable_State: AOHammerEnter 1.0 s -> AOHammerLoop
1.3 s (x2; SoundPlay.NPCHumanBlacksmithRepairHammer / ...Distant at 0.17 and 0.77 s) -> AOHammerIdle 9.1 s -> Loop;
AOHammerExit 1.0 s; prop ANIO AnimObjectHammerTable (AnimObjects\BlacksmithNoviceHammerRoot.nif). **Workbench set**:
kind smith_table on NPCWipeTable (003B2A66, AnimFurnWipeTable, its own), idle = Loop, 3 flavors = the rest, Enter /
Exit, EnterInstant = Loop; prop S2S_AnimObjectHammerTableSkyrim (stance_plugin PROP_OBJECTS, last;
anim_object_convert); FurnitureSpecial + IgnoreCollision..., every side, Skyrim's marker.

Owner, 21:47-21:51 (Grindstone + Workbench build): Alvor is seen in the forge / workbench only right after a passtime
(screenshot: hammering at the armor workbench, the hammer prop in hand), never walking in; he "walks in circles around
his workstation" and then goes to the PatrolIdleMarker in front of the shed (our "stand", NPCStanding: Starfield's
hands-behind-the-back idle), where he stays "for a long time" (Skyrim's idle markers had IDLT timers, ours none). The
grindstone not seen in use yet. Two problems, as before: (1) choosing: the untimed stand spot takes most of his day;
(2) walking in: circling near the pieces fits an approach that fails at each entry side (every side allowed since
ANY_SIDE_SETS). Correction: the earlier solid-model (FURNITURE_MODEL=vanilla) and walk-in (--vanilla-enter) A/Bs ran
before FurnitureSpecial, when he never chose the pieces at all, so they could not show a walk-in either way; they do
not rule those causes out. Next build (records only): -SkipKind stand (fewer untimed spots, more attempts at the work
pieces) with FURNITURE_MODEL=vanilla (no solid model at the spots): if he then walks in, the model's collision blocks
the approach; if he still circles, our walk-in clips (no root motion: the approach starts on the marker itself) are next.
How Skyrim's sandbox chooses (owner, 21:53: "how Skyrim decides which thing they do, how often and when"). Creation Kit
wiki, Sandbox procedure (ck.uesp.net/wiki/Sandbox_Package, falloutck.uesp.net the same; documentation, not verified in
game): the sandbox lists nearby objects it may use (package flags: Sitting, Furniture, Special Furniture, Idle Markers,
Eating, Sleeping, Conversation; ownership; one actor per object), scores each (zero for the object just used), and
weights the score by the probability of its activity type (sleep, eat, furniture, idle marker, dialogue): the type just
done drops to zero and the others rise, "so the same kind of action is not selected repeatedly unless there is no other
option". It stays for fSandboxDurationBase * fSandboxDurationMult<Type> * (1 + Energy * fSandboxEnergyMult *
fSandboxEnergyMult<Type>), randomised by fSandboxDurationRangeMult (game hours); meals and sleep come at the
iSandbox... hours. Consequence for us (supported hypothesis): Skyrim's stand spots are idle markers (IDLM), ours are
furniture (make_furniture kind_of: every IDLM becomes a FURN, Starfield having 18 IDLM), so (1) Alvor's day no longer
alternates idle marker <-> furniture: the stand spot competes with the forge, grindstone, workbench and tanning rack
as the same type, and (2) it gets a furniture-length stay instead of an idle marker's. sandbox_settings.py (read-only)
prints both masters' sandbox GMSTs and the stay per type at an Energy; real values, not the wiki's example, decide
whether Starfield's durations differ too.
sandbox_settings (owner, 21:58, **verified** values): both masters nearly alike. fSandboxDurationBase 0.2 (Skyrim) /
0.25 (Starfield); type multipliers equal (Furniture 3.0, IdleMarker 1.5, Eat 1.5; Starfield adds Wandering 2.0);
fSandboxEnergyMultIdleMarker -0.05 in both; meal hours equal; distances the same in metres (Starfield 1.42875 = Skyrim
100 units). Neither master carries fSandboxEnergyMult, fSandboxEnergyMultFurniture or fSandboxDurationRangeMult
(engine defaults, unreadable), so the stays printed leave out Energy and randomness: Skyrim furniture 36 game minutes,
idle marker 18; Starfield 45 / 22.5. So Starfield's settings are not the difference (25% longer stays at most). The
difference that stands: our stand spots are furniture (45 min, same type as the work pieces) where Skyrim's are idle
markers (18 min, the other type, so the next pick favours furniture). Correction (CK wiki IdleMarker: the Idle Timer is
"how long to wait before picking a new idle", between the marker's animations): IDLT is not how long an actor stays at
the marker; the earlier note and the reply to the owner calling Skyrim's stand spots timed at a few seconds were wrong.
Owner, 22:00 (the -SkipKind stand + FURNITURE_MODEL=vanilla build; screenshots: forge, anvil and grindstone gone):
through ten `passtime 1` Alvor stays at one spot by the rail left of the shed's middle post, neutral pose, doing
nothing. That is where he stood at 17:34 and 21:47 (between the trough and the rail, behind the forge spot). With no
model there he is still stuck, so the model's collision is not what blocks him (supported). Left: our walk-in clips
(Skyrim's, no root motion: Pull 13.9 s for the forge; the one sighting of him working the forge with no passtime
first, 21:16, was on the --vanilla-enter Forge build). Next: GetSitting on him (in the furniture or not), then the
--vanilla-enter A/B for Forge, Grindstone and Workbench with the models back and the stand spots still off.
Owner, 22:02 (same build): GetSitting on Alvor (18000EB8) at that spot = 0.00: he is not in any furniture, standing
outside it (verified). Consistent with an entry he cannot start; the --vanilla-enter A/B above is the next test.
**How furniture is entered, Skyrim vs Starfield** (owner, 22:05: "investigate how the animations are entered into for
Skyrim vs Starfield"). Starfield, **verified** from the CK's animation cache (owner's AnimTextData of 14:48,
AnimationOffsets: per subgraph, each clip's path, then duration f32, flags u32, u32, a root-translation track u32 n x
(t, x, y, z), a rotation track u32 n x 5 f32, then u32 n events (time f32, length-prefixed name)):
- side-specific entries where the template has them (chair / bench / sittable: Front / Left / Right / Rear
  EnterFromStand), one EnterFromStand for the standing work and lean sets;
- vanilla seat entries carry root motion: chair EnterFromStand 7.33 s walks (-0.71, +0.89) m, bench front +0.93 m,
  bed +0.75 m; vanilla standing ones (furniture\standing 0.53 s, wallow, searchingfloor) move nothing;
- most carry SetPosBegin / SetPosEnd (chair 0.67 / 4.43 s): the window in which the engine moves the actor onto the
  marker (supported reading of the names).
- Ours: every s2s_* EnterFromStand moves nothing (Skyrim's clips, --no-root-motion) and has a SetPos window (forge
  13.87 s, 1.37 / 7.93 s; tanning and grindstone 2.0 s, 0.2 / 1.13 s; rail / wall lean 2.67 s, 0.23 / 1.9 s). Rail and
  wall leans are built the same way and work, so a motionless entry alone does not stop NPCs.
- Our markers: forge / tanning / grindstone at the reference's origin, entry Rear in Skyrim (0x0F every side since
  ANY_SIDE_SETS); the rail lean Rear turned 180 deg (works); vanilla templates allow every side (0xFFFFFFFF).
Skyrim, **verified** earlier (furniture_motion): chair enters move 0.7-0.9 m; the forge, anvil and smelter clips none,
the grindstone 2 cm: Skyrim's Alvor also has to stand on the forge spot itself. Open: whether that spot is on the
navmesh (Skyrim may slide actors onto off-navmesh spots, Starfield may not). furniture_navmesh.py (read-only) prints,
per work station and lean / sweep spot, whether the marker is on Skyrim's navmesh (ours is Skyrim's, converted), the
distance to the nearest navmesh, and 0.5 / 1.0 m out on each side.
furniture_navmesh (owner, 22:11, **verified**): every work station spot is ON Skyrim's navmesh (forge, armor
workbench, both grindstones, both tanning racks), and so is the floor 0.5-1.0 m behind each (Rear: on for all but the
Riverwood grindstone at 1.0 m). Several leans that NPCs do use are OFF it (rail leans 08B830 0.20 m, 08B821 0.04 m,
08B824 0.15 m; wall leans 10538E 0.19 m, 054381 0.11 m, 033DC8, 08B822). So the navmesh is not what keeps Alvor out
(hypothesis refuted). Also ruled out by the 22:00 build: the record flag Is Marker (FURNITURE_MODEL=vanilla keeps the
template's model and the flag, as the working leans have) with the solid model. The cache shows our station walk-ins
built like the working leans' (motionless, SetPos window; the sweep has none). Left: (a) Starfield's own walk-in
(--vanilla-enter A/B); (b) he is not trying the forge at all: the spot by the rail may be his work package's centre
(Location: XMarkerHeading 02C308, tanning rack 1.4 m and forge 2.2 m from it), where a sandboxing NPC stays when it has
nothing chosen. furniture_navmesh --ref 02C308 prints that marker's position and the furniture nearest it.
Owner, 22:16 (the --vanilla-enter Forge / Grindstone / Workbench build, models back, stand spots off; pack log:
"Starfield's own EnterFromStand copied", CK cache 789 / 792 / 8): Alvor "still just walking back and forth and not
entering any unless there's a passtime". So Starfield's own walk-in does not get him in either (now with FurnitureSpecial
on, a valid test): our walk-in clips are ruled out. Ruled out so far for walking in: navmesh, the model's collision and
Is Marker (22:00 build), our walk-in clips (this build), template sharing, entry sides. The sandbox does pick the
stations (a passtime places him in them). Next, evidence from Starfield itself: work_spot_usage.py (written 20:37,
never run; NPCWipeTable and NPCLeaningBartopFront added) on how Starfield.esm's own NPCs reach its welder / wall-wipe /
repair / wipe-table spots (packages naming the reference, actors' linked references and keywords, ownership).
furniture_navmesh --ref 02C308 (owner, 22:17, **verified** position): Alvor's work package centre is
RiverwoodBlacksmithWorkMarker at (20587, -45138, -81), on the navmesh, 1.39 m from his tanning rack, 2.20 m from the
forge, 3.2-3.3 m from the grindstone and armor workbench. The spot where he keeps standing (by the rail between the
tanning rack and the forge) fits it (supported, from the screenshots only): he idles at his work centre and walks
between it and the stations without entering, so the sandbox in real time either never commits to a station or gives
up at it; in a passtime (low process) it places him straight in. work_spot_usage.py next.
work_spot_usage (owner, 22:19, **verified**): Starfield.esm places 99 welders, 101 standing-repair spots, 45 wall-wipes,
35 wipe tables, 326 sweep spots. Few are reached by name: actors linking to one (XLKR, mostly the default keyword):
welder 6, repair 13, wall-wipe 2, wipe table 1, sweep 6; packages naming one, all with the Sit template and a
SingleRef input: bartender 12, welder 1 (UC07_Gel_Sit_Weld), repair 2, bar lean 2, sweep 1 (and one Sandbox naming a
location). The rest are left to sandboxes, if used at all. So Starfield's own way to put a worker on a work spot is a
Sit package naming the furniture (supported: no evidence yet how often its sandboxes use them).
**Sit-package A/B** (make_schedule --sit-at NPC=SKYRIMREF:HOUR:MINUTES, riverwood_doors -SitAt): adds a Starfield Sit
package (template from Starfield.esm, its SingleRef input = the furniture PluginSpike places for that Skyrim
reference, outdoors through IdFor("EXTFURN:...")) ahead of the NPC's own packages, with no vanilla A/B fallback.
-SitAt "Alvor=0D6987:8:720" sends Alvor into his forge for his work day: if he then walks in by himself, the walk-in
works and the sandbox's real-time choice is what fails (fix: Sit packages for his stations by time of day); if he
does not, the walk-in itself fails. Unverified in game; the C# case (PackageDataTarget / PackageTargetSpecificReference)
is not compiled here.
Owner's -SitAt "Alvor=0D6987:8:720" build (22:25, verified from the log): the C# compiled; S2S_AlvorSitAt0D6987
000FD7:FO4Port.esm, a copy of vanilla FC_Neon_AyumiKomikoDefaultPackage (Sit), input 0 -> furniture 000F54:FO4Port.esm
(the outdoor forge reference, EXTFURN:0D6987), first in Alvor's list ahead of S2S_AlvorWork8x12; no vanilla A/B
copy for it. In-game result pending (getiscurrentpackage 18000FD7 on 18000EB8 says whether it runs).
Owner, 22:31 (screenshot, **verified**): GetIsCurrentPackage 18000FD7 = 1 on Alvor (18000EB8): the Sit package naming
the forge runs, and he stands in the forge area (between the forge pit and the anvil table, neutral pose) without
entering. So walking in fails however he is sent (sandbox or a package naming the furniture); the sandbox's choice is
not the (only) problem. Forced in (SnapIntoInteraction) and placed in (passtime) both play, so the record and clips
work once inside: what fails is the approach / entry step. Next: where he stops against the marker (GetDistance /
GetHeadingAngle to the forge reference 18000F54): at the spot (the entry will not start) or short of it (cannot reach).
Owner, 22:32 (screenshot): after `moveto player` Alvor stays where he is put (in the road, greeting), with the Sit
package current: it never sets off for the forge. Suspect (supported hypothesis): the copied vanilla Sit package
(FC_Neon_AyumiKomikoDefaultPackage) keeps its own Location input(s), in Neon, unreachable from here. make_schedule now
sets every Location input of the Sit template to the furniture's spot (near_exterior_reference / near_reference,
radius 1 m) and notes the template's inputs (index:type) in the build log.
Owner, 22:38 (build log + screenshot, verified): the Sit template has no Location input (inputs 0:SingleRef, 1:Float,
2:Bool, 4:Bool, 6:TargetSelector, 8:Bool), so the location change did nothing (same plugin size, 1,082,559 bytes); the
Neon-location hypothesis is refuted. In game: "if I pass time he always works but he isn't going there himself"
(after `moveto player` and `evp` he stays put). So with the Sit package the forge is chosen every time (a passtime
places him in it), but in real time he does not set off. sit_package_survey.py (read-only) prints the Sit template's
input names and every vanilla Sit package's values (UC07_Gel_Sit_Weld, the welder worker, and the copied
FC_Neon_AyumiKomikoDefaultPackage shown in full), to find which input keeps ours from walking.
sit_package_survey (owner, 22:40, **verified**): Starfield's Sit template (00003896) inputs: 0 'Sit Target'
(SingleRef), 1 'ActualSeconds' (0 in all 946 with a value), 2 'StopMovement' (False in all), 4 'Eat?', 6 'Food Object',
8 'Create Fake Food?'. 979 packages use it, 840 with a specific reference. The copied FC_Neon_AyumiKomikoDefaultPackage
and the welder worker's UC07_Gel_Sit_Weld are identical but for the target. So our Sit package is set as Starfield's
own are, and the package is not what keeps Alvor still. With a package that always picks the forge, he does not even
set off: the procedure finds no way to get into it (supported reading: no reachable entry point), while placing him
(passtime) or snapping him in needs none. Left on the furniture side: the model (marker nodes, collision; the leans
and sweep that work use the template's marker model) or the record's markers. Next: the Sit package with
FURNITURE_MODEL=vanilla (template's model, our markers): walks in -> our converted model; still still -> the markers.
Owner, 22:45 (FURNITURE_MODEL=vanilla + Sit package build; screenshots): the forge invisible, Alvor standing in the
forge shed by the rail, neutral, not working. `help evaluatepackage 4` found nothing (my error: filter 4 searches forms,
functions are filter 1); `cf "Actor.EvaluatePackage"` on him gave no error (the Papyrus call exists). Pending the
owner's word on whether he walked there by himself after `moveto player`. If he did and stopped: with Starfield's
model too, the spot / markers are what fails. furniture_record_probe now pairs each station with its own template
(forge / NPCWelder, grindstone / NPCRepairImpactWrench_Standing, workbench / NPCWipeTable, tanning / NPCStanding_WipeWall)
and decodes SNAM (offset, rotation, keyword, entry / exit) and JNAM / GNAM / FNAM.
Owner, 22:46: "he still isn't entering the anim" (Starfield's model + the Sit package). The converted model is ruled
out as the blocker (with the package that always picks the forge). Left: the record's marker data against NPCWelder's
(furniture_record_probe), then the template / keyword pairing.
furniture_record_probe (owner, 22:47, the FURNITURE_MODEL=vanilla build, **verified**): our forge, grindstone, armor
workbench and tanning rack records equal their templates (NPCWelder, NPCRepairImpactWrench_Standing, NPCWipeTable,
NPCStanding_WipeWall) in header flags, model, MNAM, JNAM / GNAM (360), FNAM, XMRK and bounds. Differences: keywords
(+ our animation keyword, which the working leans and sweep also carry, + FurnitureSpecial,
+ IgnoreCollisionAtRefForInteractionsKeyword) and SNAM entry / exit sides (ours 0xF, the templates 0xFFFFFFFF; the
wipe table's 0xFFFFFFF3; the working leans 0x2 and sweep 0x1, so few sides alone do not stop NPCs); the workbench's
marker is at (-0.883, 0, 0) turned 90 deg (Skyrim's). make_furniture --plain-stations / riverwood_doors
-PlainStations (A/B): no FurnitureSpecial / IgnoreCollision and the template's entry sides, leaving only the
animation keyword and the spot different from Starfield's own. With the Sit package (which needs no FurnitureSpecial
to choose): walks in -> one of those two; still not -> the animation keyword's set (our walk-in through the
HumanRace entry) or the spot.
**Owner, 22:54: "this round it entered the animation"** (the -PlainStations build: no FurnitureSpecial, no
IgnoreCollisionAtRefForInteractionsKeyword, the template's entry sides 0xFFFFFFFF; Starfield's model
(FURNITURE_MODEL=vanilla); the Sit package naming the forge). First walk-in into the forge after a `moveto player`
(to be confirmed: walked in, not placed by a passtime). So one of those three record differences blocked the walk-in
(supported, strongly). Split next: our model back (FURNITURE_MODEL unset); then --station-keyword (-StationKeyword,
with -PlainStations: keywords the stations still get) FurnitureSpecial alone, which the sandbox needs to pick them
without a Sit package.
**Verified (owner, 23:01)**: build with our models, -PlainStations -StationKeyword FurnitureSpecial, no Sit package:
"he's entering animations now, and Hilde is using the tanning rack without a passtime". The walk-in blocker was
IgnoreCollisionAtRefForInteractionsKeyword or our every-side entry (0xF) (not split); FurnitureSpecial stays (the
sandbox's "Allow Special Furniture"). Now the default: SPECIAL_KEYWORDS = [FurnitureSpecial], the stations' markers
carry no sides so PluginSpike copies the template's (TEMPLATE_SIDES). -PlainStations / -StationKeyword stay for A/Bs.
Owner, 23:02: "he isn't using the hammer in the workstation": that build still has the --vanilla-enter walk-ins for
Forge / Grindstone / Workbench (Starfield's EnterFromStand with its prop events left out), so a walk-in loads no
hammer (only EnterInstant, after a passtime, has our AnimObjLoad). Our own walk-ins were never the blocker (the record
was): repack without --vanilla-enter.
Owner, 23:19 (our walk-ins back, verified): "the hammer is back". Walk-ins with our Skyrim clips work. Seen: "a lot of
the time he'll do the workbench or tanning rack, stop and then do it again; he doesn't necessarily move to the next
one". Reading (supported): with -SkipKind stand every choice near his work centre is furniture (one activity type), so
the sandbox's type rotation (CK wiki: the type just done drops to zero, the others rise) has nothing to rotate to,
and the nearest station scores best again after each stay (whether Starfield excludes the object just used is
unknown). Skyrim alternates furniture with idle markers (its stand spots are IDLM). Next: Skyrim's IDLM back as
Starfield idle markers (IDLM, the idle-marker type) instead of furniture or nothing.
Owner, 23:21-23:25: Alvor keeps choosing his tanning rack (1.39 m from his work centre); with the tanning rack and
armor workbench disabled and his AI reset (cf "Actor.EvaluatePackage" true) he still never goes to the forge or the
grindstone. **Grindstone, verified cause**: its template NPCRepairImpactWrench_Standing carries FNAM 2 (furniture_record_probe
22:47), which furniture_survey decodes as "Ignored By Sandbox" (xEdit's FURN FNAM flags): our copy inherited it.
make_furniture marks every station sandbox_usable; PluginSpike clears FNAM bit 1 through Mutagen's Furniture.Flags
(reflection; a missing property is reported). **Forge, unresolved**: the welder's FNAM is 0, and with a Sit package
naming it Alvor walks in (22:54), so the furniture can be entered; the sandbox does not pick it. Starfield.esm itself
names its welders through packages or linked references more than it leaves them to sandboxes (work_spot_usage).
Options: a Sit package for a slice of his work day (Starfield's own way, verified to walk in), or another template.
**Owner, 23:27: "I moved the forge and it started working, so its position is affecting it"** (moved in game; how far /
which way to be asked). So the forge record and clips are fine for the sandbox; where it stands decides. At its Skyrim
spot the work marker sits at the reference origin, inside the forge model's bounds (x -2.4..2.3 m, y -1.3..4.2 m:
pit, anvil, trough): supported reading, the model's own collision around the spot makes the sandbox reject it as
unreachable (a Sit package or a passtime does not test that). Earlier "model ruled out" tests used the invisible model
together with the other blockers (IgnoreCollision / 0xF sides) still on, so they did not separate this.
Owner's rebuild (2026-11-17 08:27 log, verified): "S2S_Furn_CraftingBlacksmithSharpeningWheel ... Ignored By Sandbox
cleared" (Mutagen's Furniture.Flags is the FNAM property, bit 1 found set and cleared); the four stations carry
+FurnitureSpecial only, our models, 1 Skyrim marker each; build and install OK. In game pending: does Alvor now pick
the grindstone by himself. The forge stays at its Skyrim spot until the owner says how far / which way moving it
made it work.
Owner, 2026-11-17 09:54: with Ignored By Sandbox cleared he still never uses the grindstone. Compared with the stations
he uses (furniture_record_probe 22:47, furniture.json): the grindstone's template differs in MNAM high bits, 0x40800001
(furniture_survey's SF names: "Enter With Weapon Drawn", "Has Model?") where the welder, wall-wipe and wipe-table have
0x40100001 ("Allow Cloth Sim", "Has Model?"); the impact-wrench template has the actor hold a tool (supported reading:
the sandbox would want a weapon drawn). PluginSpike now clears MNAM bit 23 on the stations too (log: "Enter With Weapon
Drawn cleared"). Skyrim side: forge, grindstone and tanning rack all have their one marker at the model's origin,
entry Rear (furniture.json skyrim_markers), the same as each other; the grindstone's Skyrim model is the animating
wheel (its spin is not converted), nothing in how NPCs pick it differs from the forge in Skyrim. If the flag is not it,
the forge's lesson applies (moved, the forge was used): test by moving the grindstone in game.

### Does Starfield have a built-in "don't reuse the last object" option? (2026-11-17)
- **Verified (owner's `sit_package_survey --template Sandbox`, Starfield.esm):** the Sandbox template 00002CB1 has 15
  inputs (Location, Unlock on Arrival, Allow Eating / Sleeping / Conversation / Idle Markers / Sitting / Special
  Furniture / Wandering, Wander Preferred Path Only, Energy, UseOwnedRefsOnly, Travel: Prefer Preferred Path,
  Restrict Sandbox Targets, Allowed Height Difference). None is a repeat, cooldown or last-used switch. 577 packages
  use it.
- **Verified:** input 24 'Restrict Sandbox Targets' is a TargetSelector that vanilla sets to a keyword on 9 packages
  (0018F691 x4, 0018F692 x3, 0028FBED x1, 0013036A x1); the other 568 leave it at "any object type". A
  keyword-restricted sandbox per time block is a possible native rotation (e.g. one block limited to the forge and
  grindstone). **Unresolved:** the keywords' names and which objects carry them (the survey now prints both).
- **Unresolved:** engine-only settings (not in Starfield.esm) for repeats; asked the owner for `help sandbox 2` in
  game.

## Skyrim's other work activities (2026-11-17, owner's smithing_probe --match run, work_probe.txt)
Owner: "are there other riverwood schedule animations we've yet to convert. such as log cutting, carrying logs, stuff
with the lumber mill, farming". **Verified** from the probe (Skyrim.esm + behaviours):
- Wood chopping: FURN WoodChoppingBlock (+Snow, COPY), keyword FurnitureWoodChoppingBlock, one marker; IDLE
  IdleWoodChopStart -> 0_Master FurnitureState -> Furniture_BehaviorGraph WoodChop_State: AnimObjectChopStart / Loop /
  Stop. IDLM ChoppingIdleMarker plays the same IdleWoodChopStart. Props by name in the graph: AnimObjectAxe,
  AnimObjectChopWoodLeft / Right.
- Woodpile: FURN WoodPile (WoodPickUp.nif, keyword WoodPickUp): WoodPickUp_State AOWoodPickUp; WoodPutDown_State
  AOWoodPutDown. Carrying between them is an arm offset over walking (MT_Behavior CarryLeft/RightArmBehavior:
  OffsetCarryLog, OffsetWoodPosture; ANIO AnimObjectCarryFirewood01-03): a layer, not furniture.
- Lumber mill: FURN ResourceObjectSawmill (MillLogPile.nif, keyword FurnitureResourceObjectSawmill): MillLoad_State
  AnimObjectMillLoadStart (loading a log). Levers: LeverPushAnimating* FURN, MT_LeverFloorPull.
- Buckets: FURN BucketCarryFill / PourMarker: OffsetCarryBucketFill / Pour, then the OffsetCarryBucket arm offset;
  ANIO AnimObjectBucket.
- Mining: FURN PickaxeMining Wall / Floor / Table: enter / loop / exit like our sit sets; triggers are sounds and
  AddToInventory at 4 s; ANIO AnimObjectPickAxeWall. No AnimObjLoad in these clips' triggers: the pickaxe is loaded
  elsewhere in the graph (unresolved where: state enter events are the likely place), so prop automation cannot rely
  on clip triggers alone.
- Farming: not furniture. IDLM IdleFarmingMarker plays IdleHoe and IdlePickup_Ground (MT_BehaviorGraph
  InteractionObjectState, one-shot idles); prop AnimObjectHoe. Whether Riverwood places any: unresolved.
- The run's --match missed the chop / woodpile / mill clips' own triggers and files (their names hold "Chop",
  "WoodPickUp", "MillLoad"); a rerun with those names is asked for.
schedule_readiness now takes --exterior (as the build passes make_schedule) and lists every package per NPC (time,
template, the object its area is centred on and that object's kind): the owner's first readiness.md counted outdoor
packages as "outside the converted cells" because the tool did not pass the exterior (make_schedule keeps them).
Owner's rerun (2026-11-17, work_probe2.txt + readiness.md with --exterior), **verified** from the output:
- Who does what (readiness, exterior passed): Hod HodSawmillSawLog8x11 and HodSawmillLoadLog8x11 are left out
  (conditions / quest-owned), HodSawmillSandbox8x11 converts (Sandbox near an XMarker). Faendal
  FaendalCarryFirewood 7 / 11 / 15 x2 h are CarryAndDropItem, converted to a plain Sandbox (the carrying is lost);
  FaendalWork7x12 and GerdurWorkPackage7x12 are SandboxWorkingMultiLocation -> Sandbox. Sigrid SigridHoeGarden8x8
  (SandboxWorking) is the farming. No converted package is centred on work furniture (all on XMarkers): those
  sandboxes find the chopping blocks / woodpile / mill pile / farming markers by themselves.
- Wood chop (0_Master WoodChopBehavior): AnimObjectChopStart -> 00NextClip -> AnimObjectChopLoop -> on
  IdleChairExitStart -> AnimObjectChopStop; Loop: AddToInventory 7.33 s, Stop: AnimObjectUnequip 0 s. No clip
  draws the axe or the wood (AnimObjectAxe / ChopWoodLeft / Right are payloads elsewhere in the graph).
- Woodpile: AOWoodPickUp (6.67 s): AnimObjDraw AnimObjectCarryFirewood01/02/03 at 1 s, AddToInventory 6 s,
  OffsetWoodStart at the end (then the arm offset while walking); AOWoodPutDown (2.83 s): AnimObjectUnequip,
  RemoveFromInventory, wood-drop sound.
- Mill load: AnimObjectMillLoadStart: AnimObjDraw AnimObjectHook 0.33 s and MillLogPileLoadStart 0 s (an event for
  the log pile's own animation).
- Farming: IdleHoe (6.67 s, hoe sounds) and IdlePickup_Ground (PickUp 1.33 s); the hoe is drawn elsewhere.
- smithing_probe fixes: section 3 took the _1stperson file where both exist (sorted paths; the 0.33 s / 2-frame
  mill-load and the chop clips' 7.33 s were first-person files): clip_file_index now prefers third person.
  skyrimbehavior now decodes a state's enter / exit events (hkbStateMachineEventPropertyArray, 16-byte
  hkbEventProperty: supported layout, synthetic test); the probe prints, per prop, where it is sent (clip trigger,
  state enter / exit, or the nearest named node pointing at it).
Owner's work_probe3 (2026-11-17), **verified**: state enter events decode (the 16-byte hkbEventProperty layout is
now verified on data: ids resolve to AnimObjLoad / AnimObjDraw with prop payloads). Props: AnimObjectAxe loaded and
drawn on entering WoodChop_State; AnimObjectChopWoodLeft / Right loaded there, drawn on entering the
AnimObjectChopLoop state; AnimObjectCarryFirewood01-03 loaded on entering WoodPickUp_State, drawn by AOWoodPickUp at
1 s; AnimObjectHoe loaded and drawn on entering the IdleHoe state; AnimObjectHook loaded on entering MillLoad_State,
drawn by AnimObjectMillLoadStart at 0.33 s; AnimObjectWoodScrap on a hammer-table loop state. So a prop conversion
reads state enter events as well as clip triggers. Third-person clip lengths: AnimObjectChopStart 1.30 s, Loop
10.90 s (annotations: NPCHumanWoodPlace 1.8 s, NPCHumanWoodChop 7.23 s), Stop 1.17 s; AnimObjectMillLoadStart
13.33 s; AOWoodPickUp 6.67 s; AOWoodPutDown 2.83 s; IdleHoe 6.67 s; OffsetCarryLog 10.0 s; OffsetWoodPosture 6.67 s.

## Alvor's work day as time blocks (2026-11-17 evening)
Owner, 22:53: back to the timed Sit packages instead of rebuilding Skyrim's idle markers (which was started: Starfield's
own NPC idles are marker furniture, its 18 IDLM barely used). Since the -PlainStations fix (23:01 the day before) a Sit
package naming a station sends him walking in, so one per station and time block covers the forge at its Skyrim spot
(the sandbox never picks it there), the grindstone (never picked) and the repeats. Build: riverwood_doors.ps1 -SitAt
"Alvor=0D6987:8:120","Alvor=01C785:10:60","Alvor=03550D:11:60","Alvor=0D6987:13:120","Alvor=105390:15:60",
"Alvor=03550D:16:60","Alvor=01C785:17:60","Alvor=0D6987:18:120" (forge 0D6987, grindstone 01C785, armor workbench
03550D, tanning rack 105390; 12-13 left to his own packages). Blocks run on UT (docs/terrain/skyrim-tamriel.md: the
package clock is UT; S2STimeSync unverified). Testing note: he finishes the clip he is in before a block change, and
the console passtime passes odd amounts on Nirn: watch in real time or use the Wait menu.
Owner, 23:02 (verified): "every time I passtime after moving him he uses the forge, and I even saw him enter it"; then
"he started using the workbench after a while": the blocks switch and he walks into the next station. Pending: the
grindstone (10-11, 17-18) and the tanning rack (15-16) blocks.
Owner, 23:02-23:04 (verified): with the blocks he also walks into the tanning rack; the grindstone not seen yet. Snapped
in (`cf "Actor.SnapIntoInteraction" <grindstone>`), Alvor sits at the wheel and plays Skyrim's sharpening clips, so the
grindstone's record and clips work; no sword in his hands: the Grindstone set has no Skyrim prop (SET_PROPS /
SET_PROP_OBJECTS hold the Sweep, Forge and Workbench only). Skyrim's graph has AnimObjectIronSword / IronDagger among its
prop payloads; which one the sharpening wheel loads, on which bone, and where (clip trigger or SharpeningWheel_State
enter event) is unread: smithing_probe --match SharpeningWheel and anim_object_probe --match IronSword asked for.
Still to see: whether he walks into the grindstone by himself in its block (10-11, 17-18 UT).
Owner, 23:06: with the other stations disabled in game, after a passtime he used the grindstone (placed in by the
passtime, not seen walking in). So the grindstone is chosen when it is the only station; the walk-in in real time
during its block is still to be seen.

sound_records (owner's run, 2026-11-20, verified): Starfield.esm's sound groups are WWED (489, EditorIDs like
WwiseEvent_PHY_Metal_Chains_Impact), SOUN 649, AMBS, ASPC, MUSC, MUST; no record has the EditorID WPNGrenadeThrow (the
SoundPlay payload of Starfield's throw animations), so the payload names a Wwise event directly or a WwiseEvent_ record
by part of its name (section 2b / 4 now print the related records' subrecords). Skyrim's forge: hammer (4 wav),
hammer distant (3), forge fire (1) found; quench / quench drop / take were looked up as sound\data\sound\... (their
ANAM starts with Data\Sound): fixed (sound_path).
sound_records second run (owner, 2026-11-20, verified): no EditorID contains WPNGrenadeThrow; a WWED record is EDID
plus WSED (16 bytes, a GUID); a SOUN record is OBND, ODTY, SMLS (40 bytes: two 16-byte ids, the second often zero)
and DEVT. So the throw animation's payload names a Wwise event itself, not a record. All Skyrim forge sounds found
(hammer 4, distant 3, quench 1, quench drop 2, take 2, forge fire 1). Next: wwise_probe.py (which bank holds an
event, by the FNV-1 hash of its name; whether banks are one per event, named by id) - decides whether our own event
can go in a bank of ours.
wwise_probe (owner, 2026-11-20, verified): the FNV-1 hash of "WPNGrenadeThrow" (2467229328) is an event in
sound/soundbanks/2439430599.bnk (1643 events): an animation's SoundPlay payload is a Wwise event name, hashed by the
game. Starfield has 33 .bnk (each file named by its bank id; 28 shared banks of hundreds to thousands of events,
five that hold only a header - 1490023241, 2542214846, 2852227221 among them), 19 .json beside them
(soundbanksinfo.json, plugininfo.json, one per bank) and 276,471 .wem. So "our own sound" = an event whose name we
pick (the payload in our converted animation) in a bank the game loads, with our .wem. Open: which banks the game
loads (all in the folder, or those listed in soundbanksinfo.json) - the json files say; and how to make the bank
(the Creation Kit's Wwise project, Content/Tools/wwise/Starfield/Starfield.wproj, or cloned vanilla objects).
Bank info files (owner's wwise_probe json, 2026-11-20, verified): soundbanksinfo.json lists 17 named banks (patch;
18 in the base archive): Init (1355168291) and Starfield_FX / UI / PHY / AMB / FST / OBJ / MUS / WPN / DRS / QST / NPC /
VEH / ITM / VOC, plus three empty ones - Starfield_XXX_Scratch (1490023241), Starfield_XXX (2542214846),
Starfield_ZZZ_Gamejam2022 (2852227221, base only). Each event: Id (= FNV-1 hash of its Name), Name, ObjectPath,
GUID and its streamed .wem files (e.g. WPNGrenadeThrow in Starfield_WPN, two WPN_Grenade_Throw_0N.wav). A WWED record's
WSED is that GUID as one little-endian 128-bit number (WwiseEvent_QST_UC08_Door_Remote_Unlock: WSED 8b 44 22 34 71 a7
4e 02 98 c9 d8 9f a7 ba ab be = {024EA771-3422-448B-BEAB-BAA79FD8C998}): records point at events by GUID, animations by
name. Bank version 140. Route for our sounds (proposal): the Creation Kit's Wwise project (Content\Tools\wwise\
Starfield\Starfield.wproj, opened in the Wwise version it was saved with), our events (named for Skyrim's sounds) put
in the empty Starfield_XXX_Scratch bank so the generated 1490023241.bnk replaces an empty vanilla one the game already
knows; media embedded in the bank. The owner's copy (verified 2026-11-20): <Starfield>\Tools\wwise\Starfield\Starfield.wproj (no Content folder; the
CK's tools sit in the game folder). Next: its Wwise version and work units.
Wwise project (owner, 2026-11-20, verified): Starfield.wproj is Wwise v2021.1.10 (schema 103), the full project
(Actor-Mixer / Events / SoundBanks work units, 618 files, no original .wav sources); the owner has Wwise 2021.1.14
(WWISEROOT). Starfield's own NPC furniture sounds are events like NPC_Human_FoodStation_Drawer_Close (Starfield_NPC,
13 m). **built:** scripts/armor/sound_bank.py - Skyrim's forge sounds (SOUN -> SNDR -> .wav) become Wwise events of the
Skyrim names (the clips' SoundPlay payloads), made over WAAPI in a copy of the project: a random container next to the
template event's container (its bus, attenuation and conversion inherited), the files imported in memory, a Play
event, included in Starfield_XXX_Scratch (empty in vanilla), generated with WwiseConsole generate-soundbank and copied
to <mod>\Sound\Soundbanks\1490023241.bnk. Unknown until in game: whether the game loads that bank, and the clips still
need SoundPlay events in our descriptors.
sound_bank in the CK project (owner, 2026-11-20, verified): the WAAPI part worked (five containers under
...\Food_Station\NPC_Human_FoodStation_LeftSide, an Actor-Mixer; the scratch bank created - the CK project's banks are
the 14 Starfield_* plus Starfield_XXX, no Scratch), but generate-soundbank stopped: "Trial mode: Maximum number of
media items exceeded (28451 out of the 200 permitted)" (and no licence for Convolution Reverb in Init). So the bank is
now built in a small project of our own (WwiseConsole create-new-project; 12 media, under the trial's 200): the CK
project is only read for the template sound's inherited output bus, spatialization and attenuation radius, and our
containers are routed to a bus of the same name (bus ids are name hashes, resolved against Starfield's own Init bank;
ours is not shipped). --in-ck-project keeps the old route for a licensed Wwise.
**Forge sound bank built** (owner, 2026-11-20 12:25, verified): sound_bank in our own project - template
NPC_Human_FoodStation_Drawer_Close plays on Bus_NPC_Human_CraftingWorkbenches (from Crafting_Workbenches_mixer),
3D position, attenuation SOM_m1_0013_Spread (13 m); generate-soundbank succeeded; S2S Sounds\Sound\Soundbanks\
1490023241.bnk (BKHD, DIDX, DATA, HIRC; 12 media; 5 events, all ours). Then af_writer.sound_events: Skyrim's
SoundPlay.<name> annotations become SoundPlay events (payload the name) added to every converted clip's descriptor
(vanilla templates have none, so added rather than matched). Next in game: the forge set rebuilt, Alvor at the forge
- hammer / quench / take sounds, or silence (then: the game does not load a bank it does not list, or the bus).
Owner's forge rebuild (2026-11-20 12:30, verified): every forge clip reported events 0 - the clip files carry no
SoundPlay annotations; Skyrim's forge sounds are clip triggers in its behaviour graph (smithing_probe). Now
furniture_anim_pack reads them (skyrim_clip_sounds: the character behaviours naming the set's clips;
trigger_sounds: event SoundPlay + string payload, or SoundPlay.<name>) and adds SoundPlay events at the clips' frames
(sound_event_rows: a joined clip's parts by part_starts; relative-to-end triggers from the part's end), next to
CLIP_EVENTS; the run prints "Skyrim's sound triggers in N descriptors: <names>".
Owner's run (2026-11-20 12:33, verified): "Skyrim's sound triggers in 7 descriptors: NPCHumanBlacksmithForgeQuench,
...QuenchDrop, ...ForgeTake, ...Hammer, ...HammerDistant, OBJBlacksmithForge"; 46 timed events in all (40 sounds + 6
prop events). OBJBlacksmithForge (the forge fire / bellows, triggered by a clip, so a one-shot here) is not in our bank
yet: silent until added (sound_bank --event).
In game after the sound triggers (owner, 2026-11-20 12:43): Alvor stands at the forge holding the hammer and does not
hammer. Two candidates, not yet told apart: the Creation Kit cache step (robocopy /MIR from an empty or missing
animinfo folder empties S2S AnimInfo) or the SoundPlay events in the descriptors. furniture_anim_pack --no-sounds
gives the descriptors without them for the A/B.
**How furniture clips play sound** (owner's descriptors, 2026-11-20 12:46, verified): the welder template's
EnterFromStand.afx has `<audios><audio><frame>139</frame><foley>ITM_Microscope_Up</foley></audio></audios>` - a Wwise
event name (Starfield_ITM) - and that sound played on our Pull ("it plays a sound but not the right one"); our
SoundPlay events in the same descriptor stayed silent. So Skyrim's sounds are now written as <audio> foley entries
(af_writer.add_audio; furniture_anim_pack.add_sound_audios, which also drops the template's own <audios> in a set with
Skyrim sounds), and the bank gets OBJBlacksmithForge too (three bellows one-shots in the Pull). Still unverified: that
our 1490023241.bnk is loaded (an <audio> naming our event is the test).
In game with <audio> foley (owner, 2026-11-20 12:56, verified): the forge clips play (hammering, the trough), the
welder's microscope sound is gone, and none of ours play. The S2S AnimInfo cache was regenerated (789 / 793 / 8
files). So the descriptor side works and our bank is not reached. Supported hypothesis: the game finds an event's bank
through soundbanksinfo.json (each bank lists its IncludedEvents; Starfield_XXX_Scratch lists none). sound_bank now
also writes <mod>\Sound\Soundbanks\soundbanksinfo.json (Starfield's, from the last WwiseSounds archive, with our events
in the scratch bank's IncludedEvents) and 1490023241.json (that bank alone, as the patch ships per-bank files).
Next if still silent: the bank may need explicit loading (a bank the game lists at start), or the bus.
Still silent with soundbanksinfo.json listing our events in the scratch bank (owner, 2026-11-20 13:01). Next two
tests, cheapest first: (1) a bank of a new name (--bank S2S_Sounds) added to soundbanksinfo.json as its own entry -
whether the game loads every bank that file lists (the scratch bank may be skipped by name); (2) fallback, the route
sound mods use (Nexus: loose <id>.wem in Data\Sound\Soundbanks replaces a streamed file): our <audio> foley names an
obscure vanilla event in a loaded bank, and Skyrim's sound, converted to .wem like the voices, replaces that event's
streamed file(s).
Bank of its own name (S2S_Sounds, listed in soundbanksinfo.json) also silent (owner, 2026-11-20 13:07): a new bank is
not loaded by being in Data or in that file. **built: sound_swap.py** (the sound mods' route): each Skyrim forge sound
replaces the streamed .wem files of a vanilla Starfield_NPC food-station event no other event shares (Stockpot_Fidget
3, FryPan_FidgetSizzle 3, Drawer_Close 2, Drawer_Open 2, Heat_Off 1; the distant hammer left out), converted as the
voices are; furniture_anim_pack --sound-map names those events in the forge's <audio> foley. Cost: a Starfield NPC
cooking at a food station would sound like a forge. The S2S_Sounds / scratch bank files are no longer needed.
Vanilla food-station events named in the forge's <audio> foley, their files replaced (sound_swap): still silent
(owner, 2026-11-20 13:28). Differences from the welder's foley that played: (1) our <audios> was appended after
<variables> (the shipped order is events, audios, variables) - add_audio / add_event now insert in that order;
(2) the welder's ITM_Microscope_Up may have a WWED record and the food-station events not (489 WWED records for
thousands of events): sound_records --wwed-list writes every WWED (EditorID, FormID, GUID) to check.
**Control test** (owner, 2026-11-20 13:36, verified): with <audios> now between <events> and <variables> (the shipped
order) and the hammer mapped to the welder's ITM_Microscope_Up, Alvor's hammer blows play it ("hearing starfield
sounds when he hammers"). So the descriptor order mattered: every earlier silent test (our bank in the scratch slot,
S2S_Sounds, the swapped food-station files) had <audios> after <variables> and proves nothing about the sound side.
Next, one run tests both routes: hammer -> our own bank's NPCHumanBlacksmithHammer (S2S_Sounds + soundbanksinfo.json),
quench / drop / take / bellows -> the swapped food-station events.
Control 2 (owner, 2026-11-20 13:51, verified): the unreplaced vanilla NPC_Human_FoodStation_Drawer_Close (Discard)
and ITM_Microscope_Up (take) play from the forge's <audio> foley; the three events whose .wem files sound_swap
replaced (hammer, quench, bellows) are silent. So vanilla NPC events play from our clips and the replacement files are
not decoded (Vorbis from convert-external-source vs whatever codec the bank names). wem_info.py prints a vanilla file's
header next to ours.
wem_info (owner, 2026-11-20 13:52, verified): the vanilla food-station files are RIFF PCM (fmt 0xFFFE, 24 bytes,
mono, 48000 Hz, 16-bit, then JUNK 4 and data); ours from convert-external-source were Vorbis, mono, 32000 Hz - not
decoded. sound_swap now writes PCM itself (pcm_wem: the vanilla fmt and JUNK chunks kept byte for byte, Skyrim's
samples mixed to the vanilla channel count, resampled linearly to its rate, 16-bit); no Wwise needed for this route.
**Verified in game** (owner, 2026-11-20 13:58: "WORKING"): Skyrim's forge sounds at Alvor's forge - sound_swap's PCM
files in S2S Sounds (the vanilla files' own format) behind the five food-station events, named in the forge
descriptors' <audios> (after <events>, before <variables>). furniture_anim_pack now uses sound_swap.SWAP by default.
Dead ends, for the record: a bank of our own (in the empty scratch slot or under its own name, with or without a
patched soundbanksinfo.json) is not loaded; Vorbis replacement files are not decoded where the bank expects PCM.
Next sound sets the same way: other animations' Skyrim triggers (grindstone, workbench, anvil) need more unshared
vanilla events of the right length in SWAP.
Owner, 2026-11-20 14:00: "sometimes it hammers twice before he does it again". Supported cause: the 45 talk /
upper-body slots are copies of the Idle descriptor (talk_copies), <audios> included, and play on top of the Idle, so
each blow sounded twice whenever one ran. The copies now have no <audios>. If it remains: Skyrim's Idle carries two
hammer triggers (frames 7 and 30 of 52) - whether the clip strikes twice is to be checked against the motion.
All sets' sounds (owner, 2026-11-20 14:00: "can we go ahead and do the others too"): sound_swap now collects the
Skyrim sound triggers of every set's clips (set_clips + furniture_anim_pack.skyrim_clip_sounds), keeps the forge's
fixed table (SWAP) and gives every other sound the next free vanilla event of a pool (pool_events: Starfield_NPC
one-shots under Crafting_Events / Furniture, 7 m or more, files no other event uses; by name), distant variants left
out. It prints the sounds per set; furniture_anim_pack reads the map from <work>\..\sound_swap\sound_swap.json.
Cost grows with it: those Starfield stations (pharma, research, industrial ...) play Skyrim sounds.
**Grindstone silent** (owner, 2026-11-20 14:08: "Grindstone isnt playing its own sound??"). Expected from the code:
Skyrim's sharpening-wheel clips have no sound (owner's smithing_probe, verified: Enter triggers only 00NextClip, Exit
only IdleFurnitureExit, Spin none; none of the three has annotations), so skyrim_clip_sounds found nothing for the
Grindstone set and its descriptors kept the repair_toolstanding template's own <audios>. Supported hypothesis:
Skyrim plays the wheel's sound from the wheel object (BlacksmithSharpeningWheelAnimating.nif, an animated model with
a graph of its own) or a sound record outside the character graph. object_sound_probe.py reads the model (graph,
text keys), the non-character graphs matching sharpen / grind / wheel (triggers, state events), their clips'
annotations and the matching SOUN / SNDR records; asked for. Next: those sounds on the Grindstone set's descriptors
through sound_swap like the others.
Owner's object_sound_probe (2026-11-20 14:14, verified): the wheel model names
meshes\furniture\clutter\blacksmithsharpeningwheelanimating\behaviors\behavior00.hkx (Idle 2.0 s / Spin 9.13 s
states; text keys start 0, end 9.1333). Its Spin state plays SoundPlay.NPCHumanBladeGrindPedalLP on enter and
SoundStop on exit; its Spin clip triggers SoundPlay.NPCHumanBladeGrindLPM at 0, stopped on entering Idle. Files:
npc_human_bladegrind_pedal_lp.wav (184650 bytes), npc_human_bladegrind_lpm.wav (272412 bytes). **Built:**
furniture_anim_pack.OBJECT_SOUNDS adds both to the character's Spin clip (skyrim_clip_sounds -> with_object_sounds), so
the Grindstone Idle and its 9 flavors get two <audio> foley entries at frame 0; sound_swap gives them pool events and
tiles each loop to 9.1333 s (LOOPS, tile), so one Spin plays one clip-long one-shot. Cost: walking away mid-Spin
lets the sound finish (up to 9 s). In game unverified.
Grindstone sound heard at the tanning rack (owner, 2026-11-20 18:07, verified): the Tanning set has no Skyrim sound,
so its descriptors keep the wall-wipe template's own <audios>, and one of those events was in the pool sound_swap
handed the grindstone loops to. sound_swap now keeps every <foley> event of our sets' template folders out of the
pool (template_foley; printed), and removes the .wem files of earlier runs before writing (a vanilla event no longer
ours plays its own sound again).

## Beds along x (2026-11-30)
Owner: NPCs in Riverwood "still sleep at a horizontal angle as opposed to across the bed", and in the houses with
children (Alvor's, Gerdur's) the NPCs do not sleep at night.
- **Verified** (the installed FO4Port.esm / SkyrimWhiterun.esm, SNAM read raw): every bed marker holds -1.5708 rad,
  i.e. the -90 deg turn of 2026-11-15 is in the records (Mutagen's RotationZ is degrees, stored as radians; the survey's
  "rot_z_deg" reads the same field). So the turn reached the game and changed nothing: sideways at 0 and at -90.
- **Verified** (model_bounds.py on the game's models): every vanilla bed runs along its own x - FoundCanvasCot01
  2.18 x 1.02 m (marker 0), Bed_Single01 2.16 x 1.07 m (marker 180), Bed_Double01 2.31 x 2.10 m with its two sleepers
  side by side at y +-0.5 (markers 180); the Bed_Marker.nif figure lies along x. No vanilla bed turns its marker a
  quarter. Skyrim's beds run along y.
- Delphine slept at getangle z 180 = her bed's own heading (NobleBedSingle01, 180 deg in furniture.json), not bed +
  marker (supported: one reading; the sleeper's facing seems to come from the reference).
- **Verified** (furniture.json): the two houses where nobody sleeps are the only ones with a double bed
  (CommonBedDouble01); every other house has single beds. Our double bed was the single cot's record with a second
  marker: Starfield's own double bed (Bed_Double01, 27 uses) is its own template with two marker files.
- Change (make_furniture --bed-layout along_x, default): beds laid out as Starfield's. The model turned a quarter
  (sfnif.turned_copy: each root child, shapes and collision bodies, turned; `<model>_s2sbed.nif` in the staging), the
  reference turned back by the same angle (PluginSpike FurnRot: frame_turn_deg added to its z), so the bed stands as
  before; markers at Skyrim's spots in that frame with Skyrim's heading; single beds the cot's sides, double beds copy
  Bed_Double01 with one side per sleeper. -FurnTurn "bed=90" still flips the head end; --bed-layout marker_turn is the
  old rule. Unverified in game. Open: whether Starfield's child race uses beds at all (Dorthe's and Frodnar's are single
  beds of the same bases the adults use elsewhere).

## Invisible sit markers stay invisible (2026-12-04)
- Owner, in game: Starfield's canvas camp chair on a stump by Riverwood's river, on a bed, in a Whiterun room.
- **Verified** (furniture.json of both batches): every one is a Skyrim sit marker with no model of its own (FURN with the
  record flag Is Marker): Riverwood's InvisibleChairMarker (3 outdoors) and InvisibleChairMarkerChild / FChild (one each
  in a house); Whiterun's KneelingMarker, PrayCrouchedMarker, SitCrossLeggedMarker(NoSandbox), SitLedgeMarker,
  SoldierWallIdle, HammerWallMarker, InvisibleChairMarkerF. Since the 2026-11-08 switch of chairs to the drawn
  FoundCanvasChair01_Free, a base with no model of ours kept the template's model (PluginSpike), the canvas chair.
- Change: make_furniture.MARKER_TEMPLATES. A marker chair / bench copies Starfield's own invisible sit marker
  (NPCInvChairSit_Free 0005B0A6 / NPCInvBenchSit 000858F1: record flags 10802010, Markers\InvisibleGeneric01.nif, the
  same AnimFurnChair / AnimFurnBench keywords as the drawn ones; SfInspect, verified). Real chairs are unchanged.
- Skyrim's action markers (same day, owner: "Yes, do that"). Each has a plain Sit marker at the origin, and Skyrim picks
  the action by keyword (Skyrim.esm, verified): isKneeling, isIdlePrayCrouched, isSitCrossLegged, isSitLedge,
  isIdleSoldierWall, isHammerWall. Change (make_furniture.MARKER_KEYWORD_KINDS): each copies Starfield's own invisible
  marker for the same action, with that template's marker:

  | Skyrim keyword | Starfield template | Whiterun |
  |---|---|---|
  | isKneeling | NPCKneeling 00019270 | Jorrvaskr x2 |
  | isIdlePrayCrouched | NPCKneelingPraying 000361AF | Underforge x4 |
  | isSitCrossLegged | NPCSitOnGround 0026A0B8 | Jorrvaskr x1, outdoors x2 |
  | isSitLedge | NPCSitLedge 0002C601 | outdoors x1 (Ulfberth's) |
  | isIdleSoldierWall | NPCWallLeanBack 00252327 | Jarl's quarters x4, outdoors x1 |
  | isHammerWall | NPCRepair_ToolStanding_Hammer 0000A4B0 | outdoors x4 (Jon Battle-Born, Jenssen, Sigurd) |

  The hammer template is Ignored By Sandbox, so the wall-hammering copy clears that (SANDBOX_KINDS). Unverified in
  game: whether Starfield's markers stand where Skyrim's actors did (stand-off from the wall or ledge), and whether
  Skyrim's priests kneel facing the shrine.
- The rug in the Riverwood road in the same screenshots was FF01962A, a runtime reference made by the console's
  `player.placeatme 1a000803`. That was S2S_Chicken's ID in an older load order (creatures.md), so it is not part of the build.
