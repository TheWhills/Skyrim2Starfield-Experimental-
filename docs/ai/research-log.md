# Research log

New findings go here (newest first). Each entry: question, method, evidence, **status**: verified /
supported hypothesis / unresolved. Older research lives in docs/JOURNAL.md and docs/spikes/; link, don't copy.

## 2026-12-23 Claude: the crash on loading a save, second part: people whose record is in two plugins
- Question: yesterday's fix (next entry) avoided two script calls; with Skyrim's "unique" mark back on our people the full
  check crashed 6 times again (+1921965 and +1919632, a person whose base record is blank). Why only our people?
- Method: hidden copy, Starfield 1.16.244. A script flips "protected" on the base record of 246 people of four towns, then
  a save is loaded; the plugins are varied. **It depends on the launch, not on the number of loads**: 20 clean loads in one
  launch said nothing, so a variant counts only over several launches.
- **Verified**:

| Where a person's NPC_ record is | Launches | Loads |
|---|---|---|
| S2SFaceTest.esm and a copy (override) in the town, as built | 1 of 1 crashes; 6 crashes in 7 launches of the check of all quests | on the 1st |
| the same, every NPC_ compressed as in Starfield.esm (7,131 of 7,131) | 1 of 1 crashes | on the 1st |
| the same, copies without packages and factions | 1 of 1 crashes | on the 1st |
| the copy in a plugin of its own right after the town | 3 of 5 crash (2 of them in the check of all quests) | one launch had 20 clean loads |
| no copy at all | 0 of 8 | 24 |
| no copy; schedules and factions from a role in a town quest | 0 of 8 | 24 |
- **Verified in the code** (disassembly, Starfield.exe+60DBE0, +609D20): the load goes through a hash table of plugins keyed
  by each plugin's address in memory, reads the changed records of one plugin after the other, and only then sets the
  records up, in the order they were read. The order of the plugins thus differs at every start of the game.
- **Supported hypothesis**: a person is set up while the copy of their record has been emptied and not yet completed. Not
  followed to the end: it does not explain why a copy in the town itself crashed in every launch.
- Starfield's own people did not crash when copied in a later plugin (45 people, 12 loads), but in one launch only: not
  settled. Not the cause: compression, packages, factions, the header's ONAM list, quest roles marked "essential" (DA02
  alone: 13 loads clean).
- Fix: townfinish.give_roles. The town's copies go; a quest of the town that starts with the game holds a role per placed
  person with the same packages and factions, as Starfield's own quests do (ALFR + ALFC + ALPC). In game: 193 of 193
  people are in their town faction; 238 of 246 run a package of their town, the other 8 Starfield's 0000268B, which is the
  last of their own list; the same after a load. At 8:00, 11:48 and 23:00 no one runs a package of another hour; 130 of 246
  do something else at 23:00 than at 8:00. Damage of 99,999: 3 essential and 2 protected people go down at health -30 and
  live, 3 ordinary ones die. The check of all 396 quests: one launch, no crash; Riverwood's three shopkeepers still open
  the trade window (cases/riverwood_shops.case). Yesterday's script rules stay.

## 2026-12-22 Claude: why loading a save after certain quests crashed the game
- Question: what in C03, DA11 and dunAnsilvundQST does it (the entry below)?
- Method: crash dumps (objects on the crashed stack, disassembly with dumpbin); then single actions and single stages in the
  hidden copy, Starfield 1.16.244, each followed by loads.
- **Verified**, two causes. (1) Starfield.exe+BE17BF: a script variable whose type is a quest's stage script
  (dunAnsilvundKeyAliasScript.myQuestScript, QF_dunAnsilvundQST_0003D721); in the dump that type is already freed when the
  variable is cleared. Any stage whose fragment has finished does it. (2) +1919632 and +1921965: a person without a race is
  read or set up (Aela 26003D3A, Verulus 19000D14); in one dump the base record is blank at that moment.
- Actions, up to 12 times with a load after each. Crashed at the 3rd load: ActorBase.SetProtected on Verulus, Actor.SetRace(None)
  on Aela. Clean: ActorBase.SetEssential on Verulus, Actor.SetEssential + SetProtected on Verulus, SetRace to a real race on
  Aela, kill, addtofaction; the first two on Starfield's own people (Sarah: SetEssential, SetRace(None); CF_Delgado:
  SetProtected, SetRace(None)).
- **Supported hypothesis**: a script's change to a base record (or to no race) makes the game read the record again during
  the load, and a person set up before that is done has no race; it depends on timing.
- **Unresolved**: why only our people and not Starfield's own; SetEssential on a base is replaced as a precaution only.
- Fix (papyrus.py, general): such a variable is a Quest, cast where used; SetRace never passes None; essential / protected
  is said to the person. After it: 60 loads after the same quests and stages, no crash; quest_check of 30
  quests in one launch, no crash, results as before.

## 2026-12-22 Claude: loading a save after certain quests crashes the game
- Question: are the crashes of the quick check caused by many loads (the entry below) or by quests?
- Method: quest_check.py with C02, C03, C04, DA11, DA11Intro, dunAnsilvundQST, dunBleakFallsBarrowQST only; then each stage of
  the three alone, followed by a load.
- **Verified** in the hidden copy: the game went at the load after C03, after DA11 and after dunAnsilvundQST, in the full run
  and again in the short one. Alone: dunAnsilvundQST stage 1 (moves the player to nothing, shows an objective), DA11 stage
  60; no single stage of C03. This **corrects** "repeated save loading" below.
- Dumps: reads of null at Starfield.exe+BE17BF, +1919632, +1921965. **Unresolved**: what in those quests does it.
- **Verified**: Starfield.esm has no INGR, SLGM or SCRL record; a LVLI entry is level, item, count and a chance byte (12
  bytes), LVLD a float.

## 2026-12-22 Claude: what stops a converted quest from starting
- Question: which of the 396 quests with objectives start, and what do the others lack?
- Method: scripts/harness/quest_check.py in the hidden copy, Starfield 1.16.244.
- **Verified** in game: a quest with a needed (not optional) alias that creates its thing (ALCO) at an alias that stays
  empty (ALCA) does not start; 17 did not, all 17 start once that alias is optional.
- **Verified**: a script whose types include one that is missing does not link ("Unable to link types associated with
  function") and does nothing; one script that fails to compile takes along every script that names it.
- **Verified**: a script property that names a non-persistent reference is empty while its cell is not loaded
  ("<nullptr form> is not the right type").
- **Wrong, corrected above**: the four crashes come from loading a save many times, not from a quest (but 108 loads in one
  game went well once). Two dumps end at the
  same address (0x141921965, read of null + 0x730); the two quests blamed for them passed both times they were tried again.
- **Unresolved**: C00, C00VilkasTrainingQuest and MQ101 do not start although all their needed aliases can be filled.

## 2026-12-22 Claude: picking a dialogue answer and reading a quest's stage without input
- Question: how does a test talk to people in the hidden copy, where nobody clicks?
- Method: disassembly of interface/dialoguemenu.swf (AVM2) and of the console functions GetStage, GetStageDone and
  GetQuestRunning in Starfield.exe 1.16.244; then played in the hidden copy.
- Evidence, **verified** in game: DialogueList_mc (BSScrollingContainer) has public entryCount, GetDataForEntry(i)
  {sChoiceText, bCanBeChosen, uEntryID}, selectedIndex and onEntryPress; onEntryPress(null) takes the answer. A click counts
  for nothing while IgnoreListInputTimer runs. ProcessUserEvent("Accept", false) skips a line.
- TESQuest: current stage u16 at +0x328 (GetStage, 0x140C2E4F0), flags u32 at +0x114, bit 0 set and bit 7 clear = running
  (GetQuestRunning, 0x140C2E200), bit 1 = completed (GetQuestCompleted, 0x140C2E400; read in the code, not seen set).
  Stage done = REL::ID(68530), 0x140D0DBD0. CommonLibSF's TESQuest::data at +0x108 is wrong for this version.
- The current stage is the highest reached: with 105 done, setting 20 leaves it at 105.

## 2026-12-22 Claude: the floor beside Bleak Falls' first portcullis is a creek bed we leave out
- Question: why does the player fall through the floor on both sides of the first portcullis (hidden copy, 3 of 9 spots
  probed with player.setpos; the interior's reset puts them back every few seconds)?
- Method: rays down through Skyrim's own collision of every exported reference near it; the cell's REFRs in Skyrim.esm
  against the export; collision of the missing model; all MSTT placements in Skyrim.esm.
- Evidence: no exported object has a floor at those spots. The missing one is Effects\FXCreekFlatLong01.nif (MSTT 0236DE
  at 39.9 -116.9 -37.6): one layer 1 body, 702 triangles, 9.7 x 18 m. exterior.classify skips it as an effect
  (WATER_EFFECT_MODEL_RE knows waterfall / rapids / whitewater / water, not creek). Skyrim.esm places it 168 times
  indoors (the two bases that use it; the main one in 25 interiors) and 108 times outdoors.
- Fixed the same day (exterior.GROUND_EFFECT_MODEL_RE: FXCreekFlatLong and FXrapidsRocks convert, indoors too) and
  **verified** in the hidden copy: 13 spots over the creeks hold the player; the 11 compared lie within 0.07 m of Skyrim's collision
  (cases/creek_beds.case). The barrow's rebuild adds 1 model, 12 references and 18 files; every other file is identical.
- Not fixed: FXCreekFlatLarge.nif (8 outdoors) stays out, because its CurrentPlane helper sheets have no shader and
  would be drawn plain grey. Seven waterfall models that already convert have such sheets too (whether they show in game:
  **unresolved**). The outdoor world has 90 FXCreekFlatLong01 still missing until its objects are rebuilt; Markarth's
  Understone Keep has 6 FXrapidsRocks01.
- Status: the cause **verified** offline. Other effect models with a solid body: 19 bases, most of them fires,
  waterfalls and rapids (which convert) and spider webs.

## 2026-12-22 Claude: PlayAnimationAndWait returns at once for our gates' "Open" and "Close"
- Question: why does a gate used twice within half a second stay open while its script holds it for closed?
- Method: anim_events.xtbl (Starfield - Animations.ba2) for every event of the 207 Skyrim object graphs that convert;
  the gates' two events renamed to names listed as "Both"; the barrow played in the hidden copy before and after.
- Evidence: `Open`, `Close`, `Activate` are the only ones of kind "Graph Event" (90, 57 and 1 graphs), none sent by a clip.
  Before: "cannot currently process event" in the Papyrus log at every gate use, although the gate moves. After: no such
  line, the second use finds the script's state Busy, the gate opens once and closes on the next use
  (`game_case.py run --case scripts/harness/cases/bleak_falls.case`, out/harness/bleak_falls/result.json).
- Status: the rename cures it **verified** (in game, hidden copy); why it does **unresolved**: the kind
  fits all three names, but Starfield's own scripts wait on "Open" and "Close" once each (whether that waits: unknown).

## 2026-11-24 Claude: which grass model paths Starfield loads
- Question: why does a grass model load only at a path the game ships (owner's 2026-11-23 tests)?
- Method: Starfield.exe in Ghidra (ghidra_query.py): FUN_140625d40 (grass model load), FUN_140621660
  (BGSGrassManager construction), FUN_1427e19d0 (file index copy). Details: docs/re/ground-cover-density.md.
- Evidence: models are requested as meshes\landscape\cellgrass\<path after landscape\grass\>; cellgrass is filled
  once by copying the index entries of exactly meshes\landscape\grass\ and of sCellGrassSubdirectories ("Rocks,").
- Status: the path rule **verified** (code); 6 of the 12 "free" vanilla paths are nested and invisible, which
  explains slot-test runs 4-8 (bare) and confounds 2026-11-23's "our .mat is refused" (now **unresolved**); new flat
  files being visible depends on index timing (**supported hypothesis**, in-game test pending).

## 2026-11-24 Claude: where Starfield grows ground cover on an overlay world
- Question: why does ground cover on SKY_Tamriel grow in the same small patches whatever our BTD says, and do the
  ProcGen density maps decide it?
- Method: Starfield.exe 1.16.244 (MD5 0a73ecdc...) in the owner's analysed Ghidra project, queried headless with
  `scripts/re/ghidra_query.py`; followed BGSGrassManager's per-cell job, the terrain sampler, the planet palette and
  the overlay merge. Details, addresses, excerpts: docs/re/ground-cover-density.md.
- Evidence: 0x140bf45f0 is the GetBiomeMaskValue condition (the only density-map reader besides procedural block
  code); the grass path FUN_1406235b0 -> FUN_1409a8bd0 -> FUN_1409a0b50 / FUN_1409a07d0 reads the world's BTD (bytes
  0..4 and 6, 3-bit alphas, last layer = remainder); FUN_1409a9570 gives an overlay LTEX a GCVR only via an LDefault
  placeholder slot, replaced by the biome's slot.
- Status: density maps drive grass **refuted**; grass weight = BTD blend weight of a placeholder layer, byte 6 =
  remainder layer **verified** (code, and it explains all of the owner's 2026-11-22..24 tests); one biome per overlay
  from the anchor cell and GCVR +0x88 = threshold **supported hypothesis**; BIOM LNAM -> slot loader **unresolved**.

## 2026-10-12 Claude: correction, which teleports raise "Boundary Reached" in a merged overlay
- Question: core64c's first plan (PR #76) and PR #74's commonwealth-scale.md said a single teleport more than about
  4 cells from where the player stood raised "Boundary Reached", and that core64b's 300 m hops were verified safe.
  What do the runner reports actually show?
- Method: `scripts/terrain/teleport_audit.py` (new, synthetic test `test_teleport_audit`) rebuilds every teleport of
  the eight overlay queues (core64, core64b, exp2b, exp2b2, exp2b3, exp2c, exp2d, exp3) from spec.json + obs.json,
  hops as qstep.ps1 makes them, and judges it by the read that follows; counted only from a position where the
  previous teleport landed. qstep types setpos x, then y, then z, so each setpos moves one axis.
- Evidence (**verified** counts): of 145 teleports that moved the player at most 2 cells (100 m) along each axis, 144
  landed (the other in exp2b's second attempt, where the player fell through the world at most points); of 28 that
  moved 3 or more cells, 11 relocated the player 8.2 to 11.8 km further along that axis or hung at the drop height
  (all 6 in core64: 292.6 m east, 303.5 m south, 296.2 m west and three diagonals of 3 to 4 cells), 17 landed. In
  exp3, 250.5 and 267.0 m single-axis moves within 2 cells landed and a 248.7 m move across 3 cells hung. core64b's
  hops were at most 187.4 m per axis.
- Status: "about 4 cells" and "300 m hops are safe" **refuted**; a per-setpos distance limit (230 to 292 m, which
  core64 alone fits) **refuted** by exp3; "at most 2 cells per axis lands, 3 or more is a risk" **supported
  hypothesis**; the mechanism (a 5 x 5 loaded grid?) **unresolved**. core64c's plan now keeps every teleport within
  200 m per axis (docs/terrain/core64c.md "Teleport rule"); PR #74's commonwealth-scale.md still states the old claim.

## 2026-10-12 Claude: core64c, every Fallout4.esm exterior object of the 64-cell core on core64, staged
- Question: can ALL Fallout 4 exterior objects of the core (which covers the whole playable Commonwealth) go onto the
  core64 terrain as one experiment, how large is that, and what has to give? Write-up:
  [docs/terrain/core64c.md](../terrain/core64c.md).
- Method: `Fo4Land export-exterior` in 11 bands, `scripts/terrain/make_core64c.py` (select, measure, stage, check),
  `convert_batch.py --prefix fo4core --max-texture` (new: top mip levels dropped per texture kind, full and written
  size logged), `dotnet/TerrainOverlays` objects mode (new), synthetic tests `test_make_core64c`, `test_texture_cap`.
  Staged `C:\Modding\staging\terrain_core64c`. Not deployed, not run in game.
- Evidence:
  - **verified**: 706,579 FO4 references in the covered cells (701,754 placed objects + 4,825 actors / hazards /
    traps); 649,596 convert-eligible references of 11,887 models; 56,983 skipped with a reason (decals 13,118, lights
    6,275, idle markers 5,828, power lines 4,982, editor markers 13,542, actors 3,685, trigger volumes 2,414, effects
    2,087, water planes 721, ...); 11,769 models convert and 118 do not (exactly the dry run's prediction), so
    **648,358 references** are placed (1,238 more skipped as `conversion_failed`). Conversion 2,499 s, one process.
  - **verified** (directory listing): every large vanilla Starfield archive is 4,294,061,043 to 4,294,946,755 bytes,
    never 2^32 or more. **unresolved**: whether the engine reads past 4 GiB, and whether numbered per-plugin archives
    (`.* - Main[0-9]*\.ba2` in Starfield.exe) load.
  - **verified** (dry run of the converter's material logic over the FO4 texture archives' DX10 records): 2,632
    materials, 8,635 textures, 7.30 GiB at full resolution; the converted set at full resolution with meshes,
    geometries, terrain and materials is 8.47 GiB (an earlier "about 8.3 GiB" left out the terrain and materials).
    **supported** (estimate): a
    split into the 15 occupied 1.6 km regions needs 28.8 GiB (shared materials repeat) and the four central regions
    5.6 to 6.2 GiB each, so a region split does not fit 4 GiB archives either.
  - **verified**: with per-kind caps (color 1024, normal 512, rough 256, opacity 512 px; top mip levels dropped) the
    converted textures are 2.42 GiB (7.26 GiB before the caps, logged per texture); the Data tree is 3.63 GiB and
    Archive2 with the installer's arguments builds one stored archive of 3,899,305,077 bytes (51,821 entries, 0 packed).
  - **verified**: `FO4TerrainCore.esm` 46,114,630 B = core64's 4,102 records, all unchanged, + 11,699 STAT + 70 DOOR
    + 648,358 REFR in 1,708 cells (up to 6,049 per cell); BTD, mask and Mars plugin byte-identical to core64; 0 missing
    model, geometry, material or texture files.
  - **verified**: BTD minus FO4 LAND under all 648,358 origins: median 2.78 mm, p99 86.7 mm, max 3.19 m; 97.3 % within
    5 cm, 673 above 0.25 m. **supported**: the tail is steep FO4 relief (median 3.54 m per terrain quad there, 0.46 m
    overall: quarry walls, cliffs, terrain under building floors) rounded off by the 0.78 m BTD grid.
  - **verified**: plan of 3 entries (terrain probes clear of objects; the Sanctuary player house, Red Rocket shop and
    Concord museum roofs, 4.72 to 14.10 m above the terrain under the landing disc, each dropped on twice;
    informational probes, screenshot spots only with `stage --views`), every teleport at most 2 cells per axis with
    19 terrain waypoints and no runner hops (fix pass, entry below); the judged roofs equal FO4's own collision within
    0.045 mm (the museum's compound bodies through Codex's `fo4_compounds.decode_body`); 252 of 252 offline checks.
- Status: offline **verified**; everything in game **unresolved** (load and streaming of ~1,700 populated cells,
  frame time, whether objects merge with the terrain's offset everywhere, night-time screenshots).

## 2026-10-11 Claude: core64, one 64-cell Commonwealth overlay staged
- Question: does ONE large overlay (option a) load its real heights everywhere around a single arrival? exp2b (one
  29-cell overlay, stored BTD) read FO4 heights within 0.08 m and FO4 objects within 0.02 m in game; exp3 (four
  14-cell overlays) read real terrain only in the arrival tile, probes 500-700 m away in the neighbours hung at the
  drop height even after the runner's two 8 s re-reads, so separate overlays cannot be walked between.
- Method: `make_cw_overlays.py build --plan rays` (new: one overlay, `--world`, `--coc`, `--btd-copy-meshes`, ray
  entries), `dotnet/TerrainOverlays`, `make_cw_overlays.py check` (new: ray entry contract, COC marker, archive inputs,
  CNAM uniqueness), an Archive2 dry run into the scratch folder, 8 new synthetic tests (43 in test_overlay_grid).
- Evidence (**verified** offline, `C:\Modding\staging\terrain_core64`): FO4Core_Commonwealth, 64 x 64 cells = CW
  cells -32..31 (6.4 km, local frame = FO4 / 70), BTD 103,172,485 B, range -120 / 503 m (step 9.506 mm), Absolute
  (INAM 1, HNAM 0), mask ring 255 on all four edges (6400 px BC4, 20,480,128 B); FO4TerrainCore.esm 183,160 B (4,096
  cells), FO4TerrainCore_Mars.esm 6,512 B (MarsPlanetData CNAM 10 vanilla + 1 at exp2b's lat/long 0.3, -1.2, unique,
  nearest other entry 33,561 cells away). Check 208 of 208; 37 plan points decode within one step (worst 9.29 mm).
  Archive2 dry run: 3 entries, all stored (packed 0), byte-identical to the staged files, 226,825,369 B. Build 9.3 s,
  peak working set 2,049 MiB (commit 2,788 MiB); rebuild byte-identical.
- **unresolved** until the run: whether a 64-cell overlay activates and streams everywhere (6 entries, one direction
  each from the Red Rocket arrival, probes at 0 / 200 / 500 / 1000 / 2000 / 3000 m where inside, plus Sanctuary,
  Vault 111, the Sanctuary bridge and Concord).

## 2026-10-11 Claude: the whole Commonwealth at Starfield scale
- Question: can the whole Commonwealth (LAND 192 x 192 FO4 cells, 11.23 km) become native Starfield terrain with
  exact geography, as one overlay, a grid of overlays, a custom planet surface or static meshes, and what limits the
  size? Write-up: [docs/terrain/commonwealth-scale.md](../terrain/commonwealth-scale.md).
- Method: raw scans of Starfield.esm (PNDT, SFBK, SFPT, SFTR, WRLD) and the BTD header survey; INI defaults decoded
  from the setting initialisers in Starfield.exe and the CK (code that references each name string); Fallout4.esm
  placed-reference extents; fits of lat/long -> planet cell against the two measured registrations; vanilla overlay
  clusters under a true-scale model. Then `src/fo4sf/overlay_grid.py`, `scripts/terrain/make_cw_overlays.py`,
  `dotnet/TerrainOverlays`, `tests/test_overlay_grid.py` (35 after QA's review), and experiment 3 staged in
  `C:\Modding\staging\terrain_exp3`. Scratch scripts in `C:\Modding\research\terrain\scale\`.
- Evidence:
  - **verified**: overlay blocks are 3 to 14 cells (430: 207 / 121 / 77 of 3 / 4 / 5, two of 14); procedural surface
    blocks 14 (616) and 26 (217) cells; the 108 BTDs of 100 x 100 cells are editor / test worlds with the default
    -500 / 1000 range, none registered on a planet.
  - **verified** values (meaning supported): `uDefaultGameTerrainWidthInCells` 100, `uPlayableSpaceOverlayCellBuffer`
    5, `uOverlayMergeZoneSize` 1, `uBlockSize` 10, `uBlockMergeZoneSize` 2, `uPlanetBiomMapFaceDim` 256,
    `uAlignment:Overlay` 4; CK `iBlockCutRecommendedMaxDimensionExclusive` 6 (the "maximum recommended cut
    dimensions" message).
  - **verified**: PNDT `CNAM` = latitude first, then longitude, radians (Earth overlays at Kyoto, Hong Kong, Cairo, St.
    Louis, Orlando; CydoniaCity at real Cydonia). Mutagen's names are swapped.
  - **verified**: the playable Commonwealth (cells with >= 20 references) is FO4 x -34..31, y -39..31 = 39 x 42
    Starfield cells; the LAND grid is 114.
  - **unresolved**: the absolute lat/long -> planet cell rule (0 of 7 projections x 13 scales x 20 origin grids fit
    World01 (+30, -35), LC172World (-5, -23) and exp2b (-12, -27)). World01's (+30, -35) holds for the first attempt
    of all five registered runs only; the three second cocs in the same session arrived at non-whole-cell offsets
    (**unresolved**). **supported**: true planet scale locally, bounded only: Cydonia's 8 overlays fit one landing
    without overlap for scale 0.5 to about 1.1 to 1.2.
  - **verified** (raw BA2 headers): the terrain-only vanilla archives (Terrain01..04, TerrainPatch) store all 2,004 of
    their BTDs uncompressed; SFBGS00D Main stores its 108 BTDs uncompressed too, but stores all 11,974 of its entries
    that way, so it says nothing about BTDs in particular; Meshes01 is fully packed; our `--pack` archive held the BTD
    zlib-packed (27,375,606 of 27,612,888 bytes). exp2b attempt 1 (runner obs.json) read z = -116.00, the BTD
    minimum, at 14 of 14 probes, the spawn and the beyond probe outside the overlay; attempt 2 read its spawn mid-fall
    (-354.13), started every drop near -309 m, and 10 of 14 probes fell through (no evidence either way). **unresolved**: why the BTD
    read flat (packed BTDs not readable is one hypothesis; the BTD not used at all is not excluded; exp1c's flat -13.94
    is not raw 0 of its -500..1000 range). The installer stores archives uncompressed since `claude/test-queue`
    f210b91; the rerun exp2b3 is queued and gates experiment 3.
  - **verified** (runner obs.json): our persistent anchors read back their unmerged local position in 4 of 4 attempts
    (exp1d a1, a2; exp2b a1, a2); the vanilla LC172World anchor moved with its merge. So experiment 3 no longer reads
    one tile's anchor from another tile's landing (those "position" entries could not measure anything): every entry
    uses the coc'd tile's own spawn (x, y) and a z_ref probe, and three locate transects find where each tile really
    sits from the heights read (`make_cw_overlays.py analyse`; on simulated runs over the real BTDs it recovers H_ll,
    off-by-one, scale 0.5 and scale 1.2 placements uniquely).
  - **verified** offline: experiment 3 (2 x 2 tiles of 14 cells, Sanctuary / Vault 111 / Red Rocket), re-staged: 9
    entries, 115 points, 490 of 490 checks, worst point 5.167 mm (step 5.173 mm); BTDs and plugins byte-identical to
    the first staging; masks north / south symmetric (mask row order unresolved); synthetic test: four tiles side by
    side = one BTD of the region, sample for sample.
- Status: recommendation (one overlay of the playable core plus surroundings, grid of 14-cell overlays as fallback)
  is a **supported hypothesis** pending exp2b3 and exp3 in game. Why exp2b read flat, landing size, seam blending, the
  lat/long rule, large-overlay behaviour, the even-size grid origin and the mask row order are **unresolved**.

## 2026-10-11 Claude: terrain experiment 2c, the FO4 objects around Red Rocket on the native terrain
- Question: can the real FO4 exterior references (cells x -20..-15, y 16..21) be placed on the exp2b terrain so the
  runner measures object-on-terrain alignment, and what does the converted collision say they stand on?
  Write-up: [docs/terrain/experiment2c.md](../terrain/experiment2c.md).
- Method: new `dotnet/Fo4Land export-exterior` (Fo4Export's serializers compiled in unchanged), `src/fo4sf/exterior.py`
  (skip reasons, placement, surface queries), `src/fo4sf/sfbodies.py` (reads back converted collision),
  `convert_batch.py --prefix`, `dotnet/TerrainExp2` objects mode, `scripts/terrain/make_exp2c.py` (select / stage /
  check); synthetic tests `test_exterior`, `test_sfbodies`, `test_make_exp2c`, `test_batch_prefix`. Staged
  `C:\Modding\staging\terrain_exp2c`. Not deployed, not run in game.
- Evidence:
  - **verified**: export = 8,960 references + 48 actors, the same 9,008 FormIDs, cells and positions (0.004 units)
    as the raw Python reader; 496 persistent references live in the world's persistent cell.
  - **verified**: 8,069 placed (1,385 models), 939 skipped with a reason (decals, lights, power lines, markers,
    effects, triggers, actors, 15 models that do not convert, 2 water planes); trees convert (STAT + BSTriShape).
  - **verified**: converted collision read back = FO4's own (RedRExt_Workshop01: 5,898 triangles, 0 differ).
    Workshop01 has no floor; the shop floor is RedRExt_Workshop02 at origin + 0.0286 m. (Corrected in the fix pass:
    Workshop02 also holds the canopy roof; the COC marker stands 2 m above the terrain and the player falls 1.88 m onto
    the pump island, 0.117 m above the terrain.)
  - **verified**: clockwise heading (PluginSpike / routes.py): 33 references at floor height fall inside the shop
    footprint, 0 with the opposite sign.
  - **verified**: building z - BTD = -0.56 mm (FO4 LAND: 0.00 mm); BTD vs FO4 terrain under all 8,069 origins:
    median 1.43 mm, p99 56.6 mm, max 482 mm (sharp FO4 edge).
  - **verified**: raw walk: all 847 exp2b records unchanged, Mars plugin / BTD / mask byte-identical, 8,071 REFR in
    16 cells as written, 0 missing geometry / material / texture files; 109 checks PASS.
- Status: offline **verified**. Whether overlay references merge with the terrain's offset, texture archive needs,
  object bounds in exteriors and the capsule radius used for point choice are **unresolved** (in-game run pending).
- Fix pass after QA (same day): the first plan lost the runner's new `z_ref` key (its entries copied six keys by
  hand), judged points 0.10 to 0.31 m above the terrain that the 0.5 m tolerance cannot tell from terrain, and mixed
  terrain probes with object probes, while exp2b's first attempt read flat ground (-116.00, the BTD minimum, at all
  14 probes) with its anchor unmerged. Now (**verified** offline, `offline_check.json` 137 checks PASS):
  - every entry carries every key of the base entry and has its own terrain reference `zref_ground` as `z_ref`;
    four entries: terrain gate, object tops >= 1.0 m above the terrain, shop floor (informational), informational;
  - with the runner's own formula: entry 1 fails on flat ground (5.49 m), entry 2 fails without objects (15.99 m),
    entry 3 passes either way (0.142 m: informational); the integ runner plans all four tests with `z_ref`;
  - the judged tops and the floor equal FO4's own collision (source NIFs, `routes.collision_bodies`) within 0.035 mm,
    all on layer 1; the low-drop entry's teleport positions are clear with a 0.4 m x 1.8 m cylinder (walls included);
  - `exterior.place` takes the cell after the rigged-door hinge shift (door `077A83` moved from cell (-10, 10) to
    (-10, 11)); `check` tests every reference's cell against its written position;
  - re-staged on `terrain_exp2b2` (exp2b + BTD also under `meshes/terrain`); not queued until an exp2b-family run
    shows the BTD relief (**unresolved**: compressed BTD storage is the supported cause, PR #67).

## 2026-10-11 Claude: overlay record fixes
- Question: in which records do our terrain experiment plugins differ from vanilla unique overlays, and what must
  SFBK `FNAM` hold? Write-up: [docs/terrain/overlay-records.md](../terrain/overlay-records.md).
- Method: raw walks of Starfield.esm (SFBK, WRLD, LCTN, PNDT, STAT) and per-cell statistics of the raw u16 heights of
  every decodable vanilla BTD with 1..30 cells (1,711 SFBK; scratch scripts, outputs not in the repo); vanilla overlay
  masks decoded with the new BC4 decoder. Then `src/fo4sf/overlay.py`, `scripts/terrain/overlay_records.py`,
  `dotnet/TerrainExp1` overlay mode, `dotnet/TerrainExp2` params, `make_exp2.py restage`, `tests/test_overlay.py`.
  Staged `C:\Modding\staging\terrain_exp1d` and `terrain_exp2b`. Not deployed, not run in game.
- Evidence:
  - **verified**: `FNAM` = `DNAM.x * DNAM.y` u16 in all 1,730 vanilla SFBK with an FNAM. Value = raw height of each
    cell's south-west corner sample, cells from the south row: every cell exact in 1,464 of 1,711 records, 94.6 % of
    all cells; min / max / mean / median / midrange / centre / north-first order: 0 records exact. lc172world 9/9,
    akilacity 89 % of cells, NewAtlantis 91 %, lc001world 4/25.
  - **verified**: all 430 overlay WRLDs have `XLCN`; `LocTypeOverlay` on the location in 11 of the 72 registered
    ones (LC172World among them), city / settlement keywords on the rest. LC172WorldLocation: parent
    `SSol_PMars_Surface` 01B736.
  - **verified**: vanilla masks are DNAM cells x 100 px, legacy `BC4U`, one mip, in a General BA2; ours match the
    format. `INAM` 1 (Absolute) in 10 vanilla blocks, `HNAM` -239..0; 1,743 Relative.
  - **verified**: PNDT `CNAM` entry = f64 (Mutagen Longitude), f64 (Latitude), u32 WRLD; Mars 10 entries + ours.
  - **verified** (offline check, both folders PASS): FNAM 50 B / 1,682 B equal to the rule for every cell, XLCN ->
    LCTN (2CA99D, 01B736), INAM/HNAM 0/0 (exp1d) and 1/0 (exp2b), persistent XMarker anchor `01000800`
    (plan `02000800`), Mars entry, mask decodes exactly, plan points within one quantisation step.
- Status: records **verified** offline. Whether any of the four differences matters in game, the meaning of `HNAM`,
  the stale FNAM of 247 vanilla blocks, mask row order and the run-time load-order byte (02 assumed) are
  **unresolved**.

## 2026-10-11 Claude: terrain experiment 2 staged
- Question: can the real Commonwealth terrain around Red Rocket be one native Starfield BTD at absolute positions,
  ready for the unattended runner, whichever BTD lookup experiment 1 finds?
  Write-up: [docs/terrain/experiment2.md](../terrain/experiment2.md).
- Method:
  - `src/fo4sf/terrain_grid.py`: grid rule, choice of n, separable bilinear resampling with edge clamping, and
    interpolation rules for check points.
  - `scripts/terrain/make_exp2.py`: reads the FO4 cells with the PR #56 `fo4land` module, writes the BTD with
    `btd.py`, then `plan.json` and `expected.json`.
  - `dotnet/TerrainExp2`: writes the plugin from experiment 1's template.
  - Survey of the LTEX quadrant maps of the 753 top-level vanilla BTDs (scratch).
  - Staged in `C:\Modding\staging\terrain_exp2`. Not deployed.
- Evidence (**verified** offline):
  - n = 29: Starfield cells -14..14, samples -1400..1499.22 m. That covers the PR #56 patch plus 300 m.
  - FO4 cells x/y -24..25 (2,500) read, so the whole BTD holds real heights.
  - BTD 27,612,888 B. Heights -114.46..140.67 m, header -116/142, step 3.937 mm.
  - Base texture `001235C2` LDirtFootprints01: the base of 2,334,675 quadrants in vanilla BTDs, and the only texture
    of TempJemisonWorld.
  - Plugin 36,742 B, checked with a raw walk:
    - WRLD `FO4CW_Commonwealth`, overlay `BNAM` pointing to SFBK `ANAM Data\TERRAIN\FO4CW_Commonwealth.btd`
      (record path and name both match), `DNAM` 29 x 29, `ENAM` -116/142;
    - `NAM0`/`NAM9` raw -1400/1500 m (Mutagen shows metres / 4096);
    - 841 cells;
    - COC cell `FO4CW_RedRocketSpawn` (-10, 11) with a marker at (-989.03, 1147.20, 107.14).
  - 14 check points at FO4 vertices (Red Rocket, flat, slope, both seam kinds, resampled). The decoded BTD returns
    every expected height within 3.221 mm under bilinear and both triangle splits.
  - Over all 4,225 patch vertices: median error 1.58 cm, p99 13.4 cm, max 1.42 m at a 75 deg cliff.
  - Rebuilds are byte-identical.
  - SFBK `FNAM[0]` = the BTD's SW corner raw height in 3 of 3 vanilla blocks.
- Status:
  - BTD, plugin and plan are **verified** offline.
  - H (BTD z = FO4 z / 70) and the grid rule remain **supported hypotheses** until experiment 1 or 2 runs in game.
  - **Unresolved**: `FNAM[1..7]`, whether `SmallWorld` or 841 empty cells matter, FO4's triangle split, and cliff
    accuracy at a 0.78 m grid.
  - Next (plan): an exterior exporter for the Red Rocket statics. Fo4Export is interior-only.

## 2026-10-11 Claude: Starfield terrain architecture
- Question: how can native Starfield terrain carry the exact Commonwealth geography (S5 / WP-12)?
  Full write-up: [docs/terrain/architecture.md](../terrain/architecture.md).
- Method: raw record walk of both ESMs; new read-only SfInspect commands (`wrld`, `sfbk`, `planetworlds`, `wcells`,
  `form`); index-only listing of the terrain BA2s and a 44-byte header survey of all 2,112 `.btd`; BTD decoder after
  fo76utils (MIT) checked byte-for-byte on vanilla files; ref-vs-terrain fits; xEdit's Starfield definitions read for
  field names; FO4 `LAND.VHGT` decoded for all Commonwealth cells.
- Evidence: Starfield.esm has 0 `LAND` (Fallout4.esm 37,020). 430/433 WRLD point through an overlay component to an
  SFBK whose `ANAM` is `Data\TERRAIN\<EditorID>.btd`; 72 WRLD are registered by planets (`PNDT.MasterWorldspaces`,
  lat/long). BTD: 128 samples per 100 m cell, u16 heights linear in metres between a per-file min/max, LOD0-4,
  vanilla up to 100 x 100 cells. Commonwealth LAND: 192 x 192 cells, -118.86..641.03 m.
- Status: format, record chain and sizes **verified**; height scale in metres and grid alignment (BTD cell i = world
  cell i - n//2) **supported hypothesis** (pad at 111.4 m vs refs at 112-113.5 m; 130/133 NewAtlantis object cells inside
  the predicted footprint); whether a plugin worldspace with its own BTD loads, and whether it needs a planet entry,
  **unresolved** until experiment 1 (staged in `C:\Modding\staging\terrain_exp1`, not deployed). Recommendation:
  option A, a dedicated worldspace with a native BTD.

## 2026-10-11 Claude: FO4 terrain source patch
- Question: can we read absolute Fallout 4 terrain heights for a small patch, and prove them right, by reusing
  existing work before writing a LAND parser?
- Method:
  - Read fo76utils `fo4land` (MIT, commit `c52da18`) as the reference. It cannot be built here: there is no
    compiler or scons, and nothing was installed.
  - Wrote `src/fo4sf/fo4land.py`, which follows its VHGT algorithm, and `dotnet/Fo4Land`, a Mutagen-based second
    decode.
  - Extracted cells x -18..-17, y 18..19 of `Commonwealth` around the Red Rocket Truck Stop
    (REFR `000211C0`, `RedRExt_Workshop01`).
  - Details and commands: [docs/terrain/source-patch.md](../terrain/source-patch.md).
- Evidence (report.json; all **verified**):
  - Python vs Mutagen decode: max abs difference 0.0 over 4,356 vertices, and the same 1,315 refs.
  - All 1,315 temporary refs lie inside their XCLC cell (min margin 0.21 units).
  - Patch seams: max difference 0.0.
  - The Red Rocket floor z 7360 equals the terrain at its origin (residual 0). Over its footprint the max abs
    residual is 8 units.
  - 100 rocks, stumps, saplings and shrubs: z minus terrain median -7.4 units. Flipped or transposed grids give
    367-653.
  - Patch relief 1840 units, slope median 11.3 deg, max 76.5 deg.
  - Whole world: 36,864 cells. 649 of 73,344 neighbour seams (0.88%) do not match, the worst by 13,056 units in the
    far north-west (x -68..-62, y 76..77).
- Status: VHGT layout and orientation (row 0 = south, col 0 = west, height = 8 * (offset + accumulated gradient),
  origin = XCLC * 4096) are **verified** for Fallout4.esm.
  - The large maple trees sit 266 units deep. That they are planted deep on purpose is a **supported hypothesis**.
  - **Unresolved**: FO4's triangle split (bilinear vs either diagonal differs by up to 19 units at the refs),
    whether the big seams matter (are they in the playable area), and how any of this maps to Starfield terrain
    scale or format. 70 units/m is only the object scale.

## 2026-10-09 Claude: which FO4 collision bodies are movable?
- Question: how does an FO4 `bhkPhysicsSystem` mark a body as movable (pushable), so the converter can stop turning
  physics objects into fixed obstacles (Vault 114 door `05C7DC` is blocked by a ragdoll skeleton)?
- Method: compared `SkeletonClothed01.nif` (ragdoll) with `SubPlatformWall01.nif` (static) in the
  `hknpPhysicsSystemData` packfile, then scanned all 4,014 converted models (local script, not in the repo).
- Evidence: body cinfo +12 (u32) is a motion index: skeleton bodies 0..16 with 17 motion entries and 16 constraints
  (`hkpRagdollConstraintData`, `hkpLimitedHingeConstraintData`), layer 10; static wall `0x7FFFFFFF`, layer 1.
- Scan (motion index != 0x7FFFFFFF): 490 models / 5,340 placements with one moving body; 59 / 345 with several and no
  joints (cryo pods, roof hatches); 29 / 167 ragdolls with joints (skeletons, V111 gear-room gates, gurney).
- Status: "+12 = motion index, 0x7FFFFFFF = static": **supported hypothesis** (2 files). "Motion index means
  pushable": **refuted as stated**: placed Statics like `BldgShellWoodStairsRailing01` also have one, so it also covers
  keyframed / animated bodies. **Unresolved:** the motion entries' mass / motion type, which separates pushable
  (dynamic) from keyframed bodies.
- Follow-up (same day): system +32 holds motion *properties* (present only for dynamic bodies; values like 104.375 /
  31.57 / 0.1 / 0.05 identical in skeleton and pencil) and +48 the motion *cinfos*: u16 motion-properties id at +0,
  inverse mass f32 at +4. Skeleton: id 0, inverse mass 0.1 (10 kg); pencil: id 0, 2.0 (0.5 kg); stair railing and cryo
  pod: id 0xFFFF, inverse mass 0 (keyframed). Rule "dynamic = motion index != 0x7FFFFFFF, its cinfo id != 0xFFFF and
  inverse mass > 0": **supported hypothesis** (4 files, consistent across the scan). Rescan of 4,014 models: 373 single
  dynamic (4,642 placements: loose items), 22 multi-body without joints (156: breakable railings, gore), 29 ragdolls
  (167). Railings and cryo pods move to static, which is correct for them.

## 2026-10-09 Starfield `.af` animation header (door rigs)
- Question: what are the u16 fields at 0x28 of `open.af`?
- Method: compared four door families' `open.af` with their `characterassets\skeleton.rig` name tables
  (docs/spikes/WP-doors-research.md, "Header fields vs rig bone tables").
- Evidence: Akila 6 bones / field 6; generic 21/21; ship small 24/24; ship large 49/49.
- Status: field 2 = rig bone count: **verified** (4 of 4). Field 1 = format version: **supported hypothesis**.
  Field 3 = frame count: **supported hypothesis** (30 fps unconfirmed). Field 4: **unresolved**.

## 2026-10-09 FO4 precombine collision bodies with "shared vertex index out of range"
- Question: what primitive encoding do these `SCOL\CM*.NIF` bodies use?
- Evidence: 0 packed vertices, shared-index entries in triples (2130, start, x), primitives like (3,2,2,2);
  docs/JOURNAL.md "Precombine debris parts" and its correction.
- Status: **unresolved**. The "thin rods" reading was **refuted** (groups up to ~3 m in every axis).

## 2026-11-25 Skyrim's walled cities: land, gates (Claude)
- "Use Land Data" with own LAND: WhiterunWorld (PNAM 0x1, parent Tamriel) has 7 LAND records (cells 4..7, -3..-1), up
  to 1,056 units off Tamriel's; SolitudeWorld 20, RiftenWorld 12, WindhelmWorld 2; MarkarthWorld has no flag and 139
  (129 differ from Tamriel's, median 408 units, max 4,656). Which ground Skyrim draws in those cells: **supported
  hypothesis** the parent's (the flag; in cell (4, -1) the wall pieces sit 200 - 392 units above Tamriel's land and
  904 - 1,104 above the own LAND; make_skyrim_overlay.py worlds, scratch analysis of Skyrim.esm).
- Gate pairs (persistent doors with XTEL to each other, `fo4sf.worldgates.skyrim_gates`): Whiterun 1 (Tamriel 01B1F1
  <-> 01B1F3, WRDoorMainGate01), Solitude 3, Windhelm 2, Riften 4, Markarth 1: **verified** (Skyrim.esm SE).
- Starfield: a persistent load door from one of our plugins in another plugin's world, XTEL into a third world:
  exterior -> interior **verified** (Riverwood, 2026-11-08); exterior -> exterior **unresolved** (Whiterun, built).
- Nirn's PNDT (make_planet.py) has two CNAM fields: 20 bytes per master world (lat f64, lon f64, WRLD) and 1 byte
  ('02') in a later component: **verified** (staging SkyrimTerrainTamriel_Mars.esm).
- A city's terrain cut from Tamriel's BTD equals the same cells of Tamriel's file and the city's own rebuild within
  5 mm inside its land: **verified** offline (cells x -5..12, y -8..9).

## 2026-11-25 Whiterun's ground: meshes over the land, vertex-alpha layers (Claude)
- WhiterunWorld's ground-hugging references (flora, trees, rocks, markers; export of Skyrim.esm) stand a median 76 -
  492 units above Tamriel's LAND inside the walls (5,-2: 163; 6,-1: 279; 7,-1: 331): the city's floor is its WRTerrain
  meshes (43 references, 38 models), not the land: **verified**. Its own LAND equals Tamriel's in 5 of its 7 cells.
- Update.esm overrides Tamriel LAND in every cell 2..9 x -5..1 but changes heights only in (4,-1) and (5,-3), max 56
  units: **verified** (the terrain builds read Skyrim.esm only; open, small).
- Skyrim alpha test with Shader Flags 1 bit 3 Vertex_Alpha: texture alpha x vertex alpha against the threshold
  (WRMainRoadMarket:15 grass and :29 stone floor share one footprint; the grass is meant to show in patches): **supported
  hypothesis** (standard fixed-function behaviour; the owner's screenshots show the layer covering the stone).
- Shader Flags 2 bit 29 Tree_Anim (shapes under BSLeafAnimNode): vertex alpha is the sway weight, not opacity:
  **supported hypothesis** (WRTempleTree02:1 vertex alpha 0 on every vertex; TundraShrub01 mean 21 vs threshold 180).
- Starfield .mat AlphaSettingsComponent can take the vertex colour (Blender UseVertexColor, VertexColorChannel Alpha:
  DecalLabels01.mat, LeafDebrisPile01.mat): **verified** that it exists; how it combines with the opacity map
  **unresolved** (not used: the converter cuts the geometry instead).

## 2026-11-26 Skyrim: land hide flags, enable parents, root transforms (Claude)
- Skyrim CELL XCLC is 12 bytes: x, y, then land hide flags (bits 0-3, one per quadrant): **verified** (Skyrim.esm:
  WhiterunWorld 7 cells with bits set, 0x53d40f etc.; Tamriel none near Whiterun). Bit order SW, SE, NW, NE:
  **supported hypothesis** (floating references fall in hidden quadrants 920 / 1,229 in this order vs 717 / 767).
- The city BTD's sample (r, c) sits at shared metres (x0 * 100 + c * 100 / 128, y0 * 100 + r * 100 / 128), cells_cw
  x0 / y0: **verified** (median 4 mm against Tamriel's LAND; half a sample off gives 6 - 7 cm).
- Skyrim draws a placed model without its root node's transform: **verified** for WRCastleBridge01 (meets
  WRCastleEntrance01 within 1 unit only without it); assumed for the other 21 Whiterun models with a root transform.
- XESP enable parents: Whiterun's siege set hangs on initially disabled XMarker 0376E0 (106 references, 18 more with
  "opposite"): **verified** (export of Skyrim.esm).
- Owner's in-game check of the three fixes above: "It all looks right now" (2026-11-26): **verified** in game.
- Skyrim water in models: BSWaterShaderProperty shapes, the water type on the base (ACTI WNAM: WRWaterPool01 074EEA,
  WRStairsStreamLACT 085FC8, HorseTrough01 0F762D): **verified** (Skyrim.esm, NIFs). Starfield has no mesh water
  material in ContentResources (48,459 .mat; water-named ones are effects, puddles, refraction tanks); real water is
  WATR via placeable water activators: **supported hypothesis**. Vanilla effect material on a converted mesh for sloped
  streams (Waterfall_Outside_02.mat): drew nothing in game (owner 2026-11-26: the stepped channel empty).
- Vanilla `Water\Water16m.nif`: NiNode, BSXFlags, bhkNPCollisionObject + bhkPhysicsSystem, one BSGeometry (4 vertices,
  6 indices, flags 0x40) with NiIntegerExtraData "MaterialID" 0xA456F487 = sfnif.material_id of
  `Materials\Water\WaterPlaceholder.mat`: **verified** (Starfield - Meshes01.ba2). ACTI Water16mClearLake 039FD6: MODL,
  WTFM 01C0CC, BGSLodOwnerComponent (REFL, template "Reduction", base distance 40.0), KWDA 0C598C: **verified**.
- Scaled-down placeable water pieces turn to their distant (green) look close up: **supported hypothesis** (owner's
  screenshots: the ring's small squares green from a few metres, big pieces near only).
- Our own model on a copy of the vanilla water activator draws as water: **verified** in game (owner 2026-11-26: the
  pool and the Gildergreen's ring; the sloped streams nearly invisible).
- Vanilla water physics: Water16m.nif bhkPhysicsSystem = one hknpBoxShape (6,168 bytes, passes
  sfcollision.check_template), box (0, 0, -8) +- (8, 8, 8); Water16m1mDepth (0, 0, -0.5) +- (8, 8, 0.5); QuadDepth
  32 m: **verified**. That a reshaped copy gives splash / swimming: **unresolved** (installed).
- WATR: LinearVelocity per type (WaterOceanClear 0.25, -0.15, 0; WaterClearLake 0), colour from absorption /
  scattering / phytoplankton / sediment / yellow-matter curves (CURV FormIDs 2C3BC4..2C3BCA shared by the types read);
  DNAM 152 bytes, Mutagen 0.55 decodes 16: **verified** (SfInspect form).
- Skyrim's moving water look in Whiterun: FXWhiteWater01 foam shapes in the stream models, FXfluidTile01 sheets in
  effects\FXWaterfallThin*.nif with U/V offset controllers and vertex alpha: **verified** (NIFs).
- Whiterun places its water sounds as SOUN markers next to the falls and streams (AMBWaterfallSmallLP,
  AMBWaterfallSplatterSmall, AMBWaterfallRapidsSmall / Medium2D, AMBWaterStream01 / 02 / SmallWhiterunLP, AMBWaterDrain01LP,
  AMBSewerGrateLP), not in the fall meshes: **verified** (export.json). Starfield.esm sound markers AMB_TheWell_Waterfall_01
  / 02 234F7D / 234F7F, AMB_Ext_City_New_Atlantis_Water_A..D 07BAD7 / 07BADA / 07BB27 / 07BB2A,
  AMBExtCityAkilaWaterSewerGrate_marker 1E2870 exist: **verified** (SfInspect list); how they sound: **unresolved**.
- WRRapidRocks01's foam scroll is in a NiControllerSequence (controller -> NiBlendFloatInterpolator; the sequence's
  controlled block -> NiFloatInterpolator, V Offset 0 -> -1 over 5.333 s): **verified** (NIF, 29-byte controlled blocks).
- Skyrim's sloped stream water meshes have UVs running along the flow like their foam's (least-squares dv/dpos
  parallel): **verified**. Starfield water on them hides the foam above: **supported hypothesis** (owner's screenshots).
- Starfield water activators: Water16m1mDepthFountain 03084F and NA_Hard_CanalA_Pool_* set WaterMaterial
  materials/water/watersmooth.mat with WaterClearSterile 062BE5; Water16mClearLake 039FD6 sets none: **verified**
  (SfInspect form). That the fountain's settings soften the wading splash: **unresolved** (installed).
- Starfield SoundMarker records (234F7D, 07BAD7, 02BD83, 0A2581) hold object bounds, the sound reference (SMLS) and two
  unknown ints, no volume; a placed reference has no volume either as far as known: **supported hypothesis** (SfInspect
  form; REFR not searched for one). Whiterun's 38 mapped markers sit 5 - 10 m apart: **verified** (export.json); 20 m
  thinning leaves 9.
- Sloped stream WATER vertex alpha: WRStairsWater01River01 0..50 (mean 20), WRMainRoadPlainsRiver01 0..63 (mean 21);
  WRTerWind01Waterfall01 WATER 0..127 (mean 79), RGB (70, 102, 110): **verified** (NIFs, probe_uv). The converted sheet
  material (fxwatertile01_b550d9b7.mat) has AlphaBlenderSettings UseVertexColor true and AlphaTestThreshold 0.1:
  **verified**; that this cut the streams' sheet to nothing: **supported hypothesis** (owner: nothing visible).
- WRStairsWater01River01 on WRStairsWater01: water 1.2 cm, foam 2.1 cm (medians) above the channel's own triangles:
  **verified** (point-in-triangle over the source NIFs). Converted water effect materials carried the template's
  SoftEffect / SoftFalloffDepth 0.35: **verified** (.mat); that this faded the stream foam: **supported hypothesis**.
  Skyrim effect flags1: stream foam A0000038 (Soft_Effect clear), rapid rocks C0000078 (set): **verified**.
- Whiterun water heights: Water1024 x2 at 357.2 m (WaterOceanDark in the probe), WRWaterPool01 at 347.1 m
  (WaterOceanClear): **verified** (objects.json); the owner's "upper pool" read as the former.
- WRMainRoadPlainsRiver01 on WRMainRoadPlains: water 1.0 cm, foam 5.4 cm (medians) above the bed: **verified**
  (world-space point-in-triangle over the placed refs). Vertex alpha along it: WATER 11..31, Foam02 48..103 (stairs
  foam 127..151): **verified**. That the low foam alpha is why it looks faint: **supported hypothesis** (owner's
  screenshots, stair channels with the same materials now visible).
- Vanilla water effect materials (ContentResources.zip): Waterfall01.mat EffectSettings {BlendingMode
  DestinationInvertedSoftAdditive, SoftFalloffDepth 1.49}, no LayeredEmissivityComponent; RainRippleWater.mat
  SourceSoftAdditive, no EmissiveOnlyEffect; WaterJetTile_Ribbon_01 adaptive emittance; FiresGeneric (our effect
  template) EmissiveOnlyEffect true + adaptive emittance 5000: **verified**. Effect BlendingMode values in vanilla:
  SourceSoftAdditive 254, Additive 220, AlphaBlend 3, DestinationInvertedSoftAdditive 3, others 1: **verified**.
- Lit emission (2026-11-29, Claude; docs/interior/lit-emission.md). **Verified**:
  - WRIntWallStr01WinB shape 3 is environment-map type, SLSF1 A2400380, SLSF2 00008021, emissive (0.882, 1, 1) x 1.5.
  - Own_Emit is on 2,423 of 2,423 lit shapes of Whiterun's interiors batch, but only 88 shapes in 68 models have a
    non-black colour. In the exterior export, 41 shapes in 27 models do.
  - ColorEmissive.mat is the lit emissive shader model: 554 vanilla materials resolve to it, 317 of them with slot 7.
  - Vanilla `_emissive.dds` textures are BC1_UNORM_SRGB (151 of 151 sampled).
  - The converter writes the ColorEmissive layout on the real NIFs (offline, scratch staging).

  **Supported hypothesis**:
  - Skyrim's glow = albedo x EmitColor (x the glow map, Glowmap technique only), from Community Shaders'
    Lighting.hlsl. The later part of the file was read only as a summary.
  - LuminousEmittance is in nits on the same scale as our lights' lumens.

  **Unresolved**: how bright the glass looks in game.
- 2026-12-01 Starfield light / shadow probe (lighting-model.md "Probe: Starfield's lights, shadows and interior sun"):
  **verified** - interior directional with SunlightShadows, ContactShadowComponent, FalloffExponent 0.2 - 0.5 and
  Rectangle area shadow spots change nothing measurable in Dragonsreach's lab; **supported hypothesis** - Starfield's
  interior sun only lights sky-lit / space cells, XCLL's Unknown1 holds inherit bits (0x79F on 11,430 interiors),
  LIGH flag 0x1000 marks daylight-linked lights.
- 2026-12-01 light study (lighting-model.md "Light study"): **verified** - a spot is about 4x an omni of the same
  lumens on axis at any cone 90 - 150; spot axis local +X, (0, 270, 0) down, Y tilts along x, X along y;
  PlacedObject.Lighting.Fade1PlusMinus is a multiplier (0 = off), Fov90PlusMinus adds to the cone, PlacedObject.Radius
  offsets the radius. **Correction:** SHADOW_SPOT_LUMENS 0.37 assumed lumens spread over the cone (they are not).
- 2026-12-01 light spread across a floor (lighting-model.md "Light spread across a floor"): **verified** - a point
  light's spread matches the measured model and, at the same radius, Skyrim's linearised curve within 5 % to 6 m;
  a 150 degree down spot hung 3 m up pools (fades well inside its cone), hung 6 m up spreads evenly; a 45 degree
  tilted 90 degree spot lays a long raking pool; PlacedObject fade 0.5 halves the light at every distance.
- 2026-12-02 Skyrim twin (lighting-model.md "The Skyrim twin"): **verified** in Skyrim - light adds in display units
  (ladder linear in fade); a light's own display light is N.L x (1 - (d/R)^2) x fade (shader formula, within 0.02);
  Dragonsreach's ambient 0.15 display units. **Verified** in Starfield - display ~ light^0.72 (each lumen doubling x3
  linear) under image space 1C6C37. **Supported hypothesis:** a converted light should add (A + L)^1.39 - A^1.39, not
  L^2.2 (correction to lightmodel._seen_linear's use for converted lights / the rig's targets).
- 2026-12-02 Starfield's shaders read (lighting-model.md "What Starfield's shaders say"): **verified** - point-light
  falloff `saturate(1 - (k d^2)^e)^2 / (d^2 + 1)`, e = 4 matching the spread cell within 0.02; the shader has a
  no-inverse-square path (per-light bit), its record field **unresolved** (LIGH flag 128 showed no effect). **Verified**
  HDRComposite order: bloom, exposure, curve (none / ACES fit / ACESReference with W, E / Hable piecewise), cinematic
  (saturation, tint, brightness, contrast, fade), S-curve + gamma, 16^3 LUT. **Supported hypothesis (strong):** our
  1C6C37 rooms tone-map with GlobalImageSpace's ACESReference W 11.2 E 0.7, which reproduces the measured "x3 per
  doubling, rolling off above linear 0.3"; display ~ light^0.72 holds in darks / lower mids only (correction). LGT_NoLut's
  LUT is the identity and its cinematic block neutral, so the colour gap is upstream of post-processing (supported).
- 2026-12-02 light flags in game (lighting-model.md "Flag 64 drops the inverse square"): **verified** - LIGH flag 64
  removes the inverse square on omni, shadow-spot and non-shadow-spot lights (centre 10.7 - 11.8x the control at 3 m,
  1 / (d^2 + 1) predicts 10x; omni 6 m = 3 m; profile = the window `saturate(1 - (d/R)^8)^2 x N.L` within 0.04);
  flag 128 keeps the inverse square and cuts a spot's pool to a disc sized by its cone, nothing on an omni; flag 1 no
  effect. **Supported hypothesis:** Mutagen's names are one bit off here (64 = DisableDistanceAttenuation, 128 = beam
  / direct-spot mode). **Correction:** the converter's LIGHT_DISTANCE_ATTENUATION off sets 128, the wrong bit.
  **Unresolved:** whether 64 also drops specular or shadows.
- 2026-12-02 Dragonsreach with flag 64 (lighting-model.md "Dragonsreach with flag 64"): **verified** in game - the
  flag changes a real room (the 2026-12-01 settings +1.5 .. +3.3 stops); with Skyrim's window (exponent 1) and the
  daylight / hearth boosts back at x1 the lab lands -0.04 .. +0.60 stop on Skyrim at four spots. The other Whiterun
  rooms under flag 64: **unresolved** (not measured).
- 2026-12-02 three more Whiterun rooms with flag 64 (lighting-model.md "Three more Whiterun rooms with flag 64"):
  **verified** in game - the converted lights alone (flag 64) leave the Bannered Mare, the Drunken Huntsman and
  Warmaiden's about 1 stop under Skyrim on the open floor (mean signed -0.51 over 12 spots); Dragonsreach's fill
  settings bring them to mean |0.51| (Warmaiden's |0.23|), erring bright beside windows and in the Drunken Huntsman's
  bedroom (+1.0 .. +1.4). **Supported hypothesis:** the fill rig should go to every room, with less fill near windows
  and in small rooms; not built.
- 2026-12-02 Lux in Whiterun (lighting-model.md "What Lux does to Whiterun's interiors"): **verified** from the data -
  Lux disables 313 of 328 vanilla lights and places 429; templates ambient 10 - 20 grey (vanilla 57, 53, 49); one or two
  high, down-pointing shadow spots per room (9 - 60 m, fade 1 - 12) carry the light; flames 255, 143, 43; window fills
  beige / grey; image space neutral (contrast 1, adaptation 1). **Supported hypothesis:** a high shadow key spot per
  room (flag 64) would give our rooms Skyrim's depth better than more fill; not tried. Lux's look in game: not seen.

## 2026-12-02: what the downloaded Lux needs from `Lux - Resources.esp` (Claude)
- **Verified** (Mutagen `SkyLightTwin overlay` over Skyrim.esm + the archive's `Lux - Master plugin.esm` renamed to
  `Lux - Resources.esp` + Lux.esp; fo4land read of the renamed file): the archive's master plugin has masters
  Skyrim.esm and Dawnguard.esm, flags 0x201 (ESM, ESL), 13 STAT and 3 LIGH, own IDs 0x800 - 0x810. Across the 653
  interior cells Lux.esp touches, references to `Lux - Resources.esp` IDs it lacks stay unresolved (358 references;
  also Dragonborn 78, HearthFires 77, Dawnguard 31, those plugins not loaded). Whiterun: the Bannered Mare's base 000811
  only; the Drunken Huntsman, Warmaiden's, Dragonsreach and Jorrvaskr resolve fully.
- **Supported hypothesis:** the real `Lux - Resources.esp` is a separate Lux download that holds these records (and
  Lux's meshes: the archive has plugins only). **Unresolved:** what base 000811 is.
- **Verified** (later the same day): it is Lux Via's "Optional Lux Resource pack" (Nexus SSE 63588, 2.2; also inside
  Lux Via's main archive): `Lux - Resources.esp` (22 375 bytes, masters Skyrim.esm, flags 0x201) plus
  `Lux - Resources.bsa` and `Lux - Resources - Textures.bsa`. With it and Update / Dawnguard / HearthFires / Dragonborn
  loaded, `SkyLightTwin overlay` resolves every reference in the 725 cells (0 unresolved). The Bannered Mare's lights
  are unchanged by it; base 000811 resolves to two MoveableStatic Lux_LanternWhiterunHanging02. Note: with the DLC
  loaded the overlay also lists 72 cells only Update / the DLC edit (winner not Lux.esp).

## 2026-12-03 Warmth of the converted interiors (Claude)
- **Verified:** converted Whiterun colour textures equal Skyrim's (12 maps: mean luminance, red / blue, saturation).
- **Verified:** one converted hearth-coloured light on Skyrim's wood floor is as orange in Starfield as in Skyrim (red /
  blue at the pool's centre 4.33 vs 4.22); white and window lights come out about 0.35 cooler.
- **Verified:** WhiteRunIntIS's grade (contrast 1.22, saturation 0.95) accounts for part of Skyrim's warmth on the
  reference shots; the converted rooms' warmth is flat across brightness where Skyrim's rises with it.
- **Supported hypothesis:** the low hearth lights turned into upward shadow spots take the fire's orange off the floor
  and walls; the Bannered Mare lab with them as point lights and the fill for the ambient share only: main room warmth
  2.13 -> 2.89 (Skyrim ungraded 3.22) at the same 0.48 stop error. docs/interior/lighting-model.md "Warmth".

## 2026-12-03 The low-hearth rule on three lab rooms (Claude)
- **Verified (light lab, vanilla Skyrim shots):** low shadow lights kept as point lights (PluginSpike SHADOW_LIGHTS hang)
  and left out of the fill target with the window lights (fill_without_daylight "low"): Bannered Mare 0.48 stops mean
  (as now), main-room warmth 2.13 -> 2.87, warmth now rising with brightness; Warmaiden's 0.34 -> 0.33, warmth
  unchanged; Dragonsreach unchanged (no low shadow lights).
- **Verified:** the ambient-share-only fill (noday=2) that matched the Bannered Mare leaves Warmaiden's 1 - 2 stops dark
  (mean 1.46 / 0.91): the converted candles and chandelier do not carry Skyrim's light alone. Corrects the earlier
  one-room hypothesis. docs/interior/lighting-model.md "The low-hearth rule on three lab rooms".
- **Verified (installed Whiterun build, same spots):** with the rule, mean stops off vanilla Skyrim: Bannered Mare
  0.85 -> 0.48, Drunken Huntsman 0.43 -> 0.18 (warmer at all four spots), Dragonsreach 0.61 -> 0.62, Warmaiden's
  0.34 -> 0.33.
- **2026-12-03, six more Whiterun rooms (Claude), verified in game:** installed build vs vanilla Skyrim at the same
  spots, mean stops: Temple 0.17, catacombs 0.48, Underforge 0.55 (bright, flat), Jorrvaskr 0.58 (fire pit far less
  warm), Belethor's 0.89 (window side -1.3 / -1.6, as Dragonsreach). Unresolved: the catacombs' floor candle clusters
  render as flat glowing wax without flames. Breezehome not comparable (vanilla is unfurnished until bought; 379 of 465
  refs enable-parented, all converted). docs/interior/lighting-model.md "Six more Whiterun rooms".

## 2026-12-04 How vendors work in Skyrim and Starfield (Claude)
- **Verified** (Skyrim.esm, Starfield.esm): both games make a vendor from a faction with the vendor flag (DATA 0x4000)
  whose VENC names a placed, persistent, respawning container (the stock: Skyrim's hidden merchant chest, Starfield's
  invisible containermarker.nif container), VEND a keyword form list (what it trades) and VENV hours / radius / buy
  flags. Skyrim's radius is a u32 in units, Starfield's a float (supported: metres).
- **Verified**: Skyrim opens the menu from OfferServicesTopic (DialogueGeneric, 33 responses; generic one on
  GetInFaction JobMerchantFaction), whose fragment calls ShowBarterMenu (44 TIF fragments do).
- **Supported** (script string table): Starfield's vendor scenes give the NPC's answer the attached
  VendorInfoScript, which calls ShowBarterMenu on the player's dialogue target when the line ends.
- **Unresolved**: whether a topic-based player choice shows in Starfield's dialogue menu, or only scene player
  actions do. Details: docs/npc/vendors.md.

## 2026-12-06 Interior cell names on the save screen (Claude)
- **Verified** (owner's saves): the save's location text is `<planet> - <place>`; our interiors save as `Nirn` only
  (no FULL, no XLCN), our exteriors `Nirn - Skyrim` / `Nirn - Whiterun`.
- **Verified** (Starfield.esm + starfield_en.strings): 369 interior cells carry FULL and XLCN, 52 FULL only, 199 XLCN
  only; named rooms match their location (The Rock, The Lodge, The Well); all 6,017 LCTN have ANAM 1.0.
- **Verified** (owner's Skyrim.esm): localized (TES4 0x80), CELL FULL is a string id; 583 of 590 interiors named.
- **Unresolved**: whether the save's `<place>` is the cell's FULL or its location's; the converter writes both.
  docs/interior/cell-names.md.
- **Verified in game** (owner's load screen, 13:21): the installed build saves as `Nirn - Jorrvaskr` (was `Nirn`).
  Cell or location name: still unresolved (Jorrvaskr's hall has the same name for both).

## 2026-12-06 Containers the player can open (Claude)
- **Verified** (Starfield.esm, 707 CONT): 653 carry NTRM (`nativeTerminalContainer` 585, `nativeTerminalDisplayCase`
  68); DATA is one byte (02 / 08 / 00); open / close sounds are WED0 / WED1, absent on 444; 183 have no animation graph.
- **Verified** (Skyrim.esm, Riverwood + Whiterun's 594 container refs): CONT DATA u8 flags + f32; FULL a string id;
  SNAM / QNAM open / close SOUN; refs carry XOWN (67) and XLOC (9: 20 bytes, level u8 @0, key @4, flags u8 @8).
- **Supported hypothesis**: CONT DATA bits 0x1 / 0x2 / 0x4 mean the same in both games (Mutagen names them alike); lock
  levels 1 / 25 / 50 / 75 / 100 / 255 are the same values in both games; no activate node is needed in the NIF
  (converted doors and furniture activate).
- **Unresolved**: Skyrim's leveled-lock bit (xEdit 0x4, Mutagen 0x1); animated lids; how the borrowed sounds sound.
  docs/interior/containers.md.
- **Verified in game** (owner's screenshots, 2026-12-06): an outdoor Riverwood barrel opens (Red Apple x3, Take /
  Transfer) and the Riverwood Trader's chest shows its owned contents (credits, deer hide, paper, plate) with Steal.
  No activate node needed. Locks, sounds and persistence are not checked yet.

## 2026-12-07 Skyrim water and flowing water in Starfield (Claude)
- Skyrim water survey (2026-12-07, Claude; scripts/terrain/skyrim_water_survey.py, docs/terrain/skyrim-tamriel.md
  "Skyrim's water survey"). **Verified** (Skyrim.esm + Update / DLC, archives): Tamriel's sea = WRLD NAM2 / NAM3
  DefaultWater at -14,000 units; rivers = per-cell XCWT RiverWaterFlow (604 cells) with a per-cell 64 x 64 BGRA flow
  map `textures\water\skyrim.esm\flow.<x>.<y>.dds` (641 files, 594 of the river cells); 573 CellWaterCurrentMarker
  placements; white water / waterfalls are ~4,100 separate effect placements. **Supported:** the field names
  (xEdit TES5), that the markers feed the CK's flow maps. **Unresolved:** the flow map's channel encoding; whether
  Starfield water types can take a flow map or only a fixed LinearVelocity.
- Starfield flowing water (2026-12-07, Claude; docs/terrain/skyrim-tamriel.md "Flowing water in Starfield").
  **Verified:** no per-cell flow maps in any Starfield archive; WATR has no texture field, motion only NAM0 (fixed
  vector per type); water .mat files have no flow component; BSMaterial::FlowSettingsComponent exists (661 .mat,
  lava / effects); current markers and ExtraWaterCurrentZoneData remain in esm / exe. **Unresolved:** whether NAM0
  visibly moves the surface, whether a water material honours FlowSettingsComponent, what defaultflow_normal.dds is for.

## 2026-12-07 Starfield's looks-menu shape blends and the eye / mouth sliders on own heads (Claude)
- Owner's map (document "Starfield Looks Menu Shape Blends + Sliders", screenshots of each looks-menu section): each
  section has 9 shape blends mixing up to 100 %; preset 2 = blend 1 at 100 % ... 7 = blend 6, 8 = none, 9-11 = blends
  7-9; each section's refine panel lists its sliders (Eyes: down - up, narrow - wide, scale down - up, back - forward).
- **Verified** (Starfield.esm HumanRace): per sex one MPGN (section) and nine MPGM (head morph.dat keys) per section
  (Cheeks, Chin, Ears, Eyes, Forehead, Jaw, Mouth, Neck, Nose), men's Eyes: af_md1, as_md1, eu_md2, eu_ol1, eu_yo1,
  af_ol1, af_yo1, as_ol1, as_yo1; women's in another order. **Supported hypothesis:** the MPGM order is the refine
  panel's 1-9 (nine per section as in the screenshots; not compared blend by blend). fo4sf/looksmenu.py.
- **Verified** (face_fit's own slider head vs Skjor's own-head frame): the own head has the vanilla head's 15,370
  vertices in the same order and frame (0.000 mm apart), so sliders and blends fitted on it are the game's.
- Measured (childshape.feature_targets): Skyrim's FaceGen heads have no eye holes; the opening is what the lids
  leave of the eyeball from the front. Skjor's Skyrim openings 27.1 x 12.1 mm vs his own head's (Starfield's
  locked ones) 23.6 x 9.0, centres 2 mm further out; Hod 28.1 x 13.3 vs 23.3 x 9.2. Skyrim's FaceGen mouths are open
  (Skjor's lower lip 11-12 mm below the lip line), and prealign meets Starfield's lip line with the middle of that
  opening, so Skyrim's lips stand 2.8 mm (Skjor) / 8.8 mm (Hod) high: the mouth is compared at the same height.
- Fitted (face_fit.feature_sliders, kept when >= 0.3 mm and 15 % closer): Skjor Eyes 3.51 -> 2.64 mm rms (down -
  up -0.42, narrow - wide 1.0, scale 0.51, back - forward -0.22, Eyes blend 1 0.76, blend 3 0.14); Hod 4.48 -> 3.02
  (narrow - wide and scale 1.0, Eyes blend 1 1.0). Mouths not needed (Skjor 2.27 -> 1.94, Hod 3.05 -> 2.69).
- In game (owner's seven screenshots of S2SSkjorTest.esm 0x801 / 0x805-0x80A, 2026-12-07): **verified** - the looks-menu sliders reach an own head (Sliders Up / Down change his eyes and mouth as on Starfield's head; Down
  at -1 shows very wide eyes). **Supported:** shape blends reach it too (Skjor Blends and its Starfield-head control both show the parted, fuller Mouth blend 9 lips; different light). Skjor Looks: eyes more open and wider than plain Skjor. His blind eye's grey disc sits off centre and more so with the eye sliders (Down: the owner's relay calls it turned outward); **unresolved** why (the blind texture's disc vs Starfield's eye UVs, or the
  part not following the eye sliders).
- **Unresolved:** the order of the blends against the refine panel; the blind eye above;
  the mouth's height on own heads (prealign's mouth landmark is the open mouth's middle).

## 2026-12-07 Correction: Skyrim's eyes are smaller than Starfield's at the lid edge; what each slider and blend does (Claude)

Owner on the S2S Skjor Test: "Sliders Up" (eye sliders at +1) looked most like Skjor, and "we still dont have a good
way to match up shape blends, with sliders, with face shape".

- **Correction (verified, same command on both heads):** the eye measure behind `feature_sliders` (how much eyeball
  the lids leave showing, childshape.facegen_visible_eyes) made Skyrim's eyes bigger than Starfield's (about 27 x 12 mm
  for Skjor). Measured where the lids meet the eyeball (fo4sf/facefeatures.py; Skyrim's lid ring = the 12 head points
  per eye touching its eyes shape, the same indices on every FaceGen head: left 540 541 563 566 567 568 570 578 579 768
  805 847, right 80 83 109 110 113 114 115 124 125 341 387 429), they are smaller: Skjor 22.0 x 8.1 mm, Hod 21.6 x 6.8,
  Starfield's male head 24.7 x 10.5 (all at Starfield's eye spacing). So `feature_sliders` opened and widened eyes
  that should close and narrow; face_fit now runs it only with `--feature-sliders` (off by default).
- **Feature comparison (verified; `scratchpad feat_probe`, mm at Starfield's scale):** Skjor's brow sits 7.7 mm above
  his upper lid (Starfield 11.9, Hod 11.3): the hooded look. His eyes tilt up 6.8 deg (Starfield -2.8). His nose is
  narrower (22.1 vs 24.7), his cheekbones narrower (122 vs 136; his own head 128). Hod: mouth higher under the nose
  (26.9 vs 37.5), chin further back (-6.1 vs -2.2). Eye inner gap: Skyrim 41.6-41.8, Starfield 38.8.
- **What each slider and blend does (verified, docs/npc/looks-menu-map.md, `scripts/npc/looks_map.py`):** Eyes
  narrow - wide moves the eyes apart (+/-3.1 mm inner gap), not wider; Eyes down - up moves them up 4.0 / down 2.3;
  Eyes scale changes eye width by at most 1.2 mm. No slider or blend changes eye opening by more than 0.8 mm. The
  hooded look comes from Eyebrows down - up -1 (brow 2.9 mm lower) and Eyebrows back - forward (+2.3 / -5.3 mm brow
  depth). Eyes blend 9 tilts the eyes up 5.9 deg; Nose narrow - wide +1 moves at most 3.4 mm.
- **Unresolved:** fitting sliders and blends to these features per NPC; the scale (faces are compared at equal eye
  spacing, so eye spacing itself is not compared).

## 2026-12-07 What the own heads lack, and the looks menu fitted per NPC to it (Claude)

Owner: "Whatever you think makes npcs look the most similar to if they were in starfield and different from eachother".

- **Verified (offline, `scripts/npc/feature_calibrate.py` on 52 own heads, 27 men and 25 women from Skyrim.esm's Nord /
  Imperial / Breton / Redguard NPCs, S2SRaceTest race heads):** the own-head fit carries almost none of what sets a
  face apart from its race's Skyrim average in eye width, eye opening, brow height and mouth height (slope 0.00-0.11:
  those stay Starfield's whatever the face). It carries part of the nose (0.32-0.63), chin (0.25-0.78), eye tilt
  (0.28-0.74) and cheekbones (0.34-0.38). Skjor's low, forward brow is one of the lost ones.
- **Verified:** a fit straight to Skyrim's numbers gave every man the same blends (Eyes 8 and Mouth 6 in 5 of 5) and
  sliders: the Skyrim and Starfield measures differ by a constant (eye tilt +7 deg, mouth height -7 mm on average).
  Measuring each face against its own race's Skyrim average (2,124 Skyrim faces, about a minute) removes that.
- **Verified (offline, the 52):** fo4sf/featurefit.py with those differences: each NPC gets 1-14 sliders and 0-10
  shape blends, the remaining gap (in spreads of Skyrim's faces) down 20-65 % (e.g. Skjor 0.70 -> 0.38), the commonest
  blend on 9 of 27 men, the commonest sliders going up on some faces and down on others. Skjor: Eyebrows down - up
  -0.75, back - forward +0.94 (the hooded, deep-set look of the owner's Sliders Up), Mouth blends 2 and 5, Eyes
  blends 6 and 9 (part).
- **Fixed on the way:** sharing a section's 100 % clipped a blend at 1 first, so the solver could stop short.
- **Unresolved:** in game (S2S Feature Test); whether the map (measured on Starfield's plain head) holds on every own
  head (the fit measures the result again, a second round closes the rest).
- **In game (owner's screenshots, S2S Feature Test, each NPC next to its plain copy):** Hod, Ysolda, Gerdur, Irileth
  changed little; Alvor's face narrower; Skjor's brow lower and heavier, closer to Skyrim's; Aela wrong (as_yo1 and
  af_yo1 Eyes blends for her eye tilt: she no longer looked like herself). Owner: first "plain lowkey looks better", then
  "the not plain version looked more different between eachother".
- **Verified (offline, the 52, same measures):** how different two faces are, in spreads of Skyrim's faces, against
  the same two Skyrim faces: plain own heads 56-60 %, with the looks menu 73-74 %; whether the same pairs are alike as
  in Skyrim (correlation of the pair distances): plain 0.15-0.26, with the looks menu 0.75-0.77. Eye width variety:
  plain 2 % of Skyrim's (every own head keeps Starfield's eye holes), with the sliders 60-71 %.
- **Verified (offline, the 52):** blends only from the race's own Starfield ethnicity (Redguards af, the rest eu) keep
  that: 73 / 71 % (men / women; all nine blends 74 / 73 %, no blends 70 / 70 %), correlation 0.74 / 0.72. Now the fit's
  rule (featurefit.RACE_BLENDS); Aela gets eu Mouth and Nose blends only.

## 2026-12-08 Eyebrows: each NPC its own, in a darker colour on light hair (Claude)

Owner, on the plain own heads: "theyre all getting the same eyebrows" and "when their hair is blonde or grey it gives
them an eyebrow color thats too light".

- **Verified (S2SFaceTest.esm, 91 NPCs, through its masters):** every man wore S2S_<race>_Human_Male_Eyebrow_Stardard,
  every woman ..._Female_Eyebrow_ThickArched (8 none): the template NPC's brow, swapped for its race copy; the Skyrim
  brow was never read.
- **Verified (Skyrim.esm):** humans have one brow mesh per sex (MaleBrows.nif / FemaleBrows.nif) and 11 textures each
  (TXST; the alpha is the brow); BrowsMaleHumanoid12NoBrow / FemaleBrowsHuman12NoBrow have no model (156 NPCs, almost
  all encounter templates: warlocks, ghosts, vampires). **Verified (Starfield.esm):** one eyebrow_01.nif per sex, the
  style in HDPT NAM2 -> textures/actors/human/faces/eyebrows/<NAM2>_opacity.dds (BC4) and <NAM2>_<colour>_color.dds
  (BC1, in Starfield - Textures02.ba2, which hkx_to_af.vanilla_file does not search); 11 male, 12 female adult styles
  (DATA flags 2 / 4; the children's 1).
- **Verified (offline):** each brow's opacity laid on its face from the front in the eye-spacing frame
  (fo4sf/browmatch.py; picture: scripts/npc/brow_match.py --sheet) lands over the eyes in both games, as the textures
  show. Matched by thickness, amount, arch, slope, length, start and height, each standardised within its game: men
  01/03/09/10 -> Simple, 02/06 -> ThickArched, 04/11 -> ThinFlat, 05 -> Fluffy, 07 -> Connected, 08 -> Stern; women
  01/03/09 -> Simple, 02/05/11 -> Stern, 04 -> Fluffy, 06 -> Apart, 07/08/10 -> ThinFlat. Sliced (a shaved gap, nothing
  like it in Skyrim) was taking 04 and 07 and is left out.
- **Verified (Ralof's FaceGen head):** brows and hair share one "hair tint" shader colour, 2 x the CLFM hair colour
  (162, 154, 114 = 2 x 81, 77, 57; Ysolda, Fralia and a guard the same). Skyrim's brow textures (about 72, 66, 60 where
  opaque) are darker than its hair textures (HairLong.dds 119, 101, 90; all human hair parts 113, 97, 86), so under one
  tint the brow shows at about 0.69 of the hair. **Supported hypothesis:** the tint multiplies (so it cancels in the
  ratio); not checked in Skyrim's shader code.
- **Verified (Starfield.esm NPCs):** brow colours are named as hair colours and mostly match the hair (Brown 261 of
  342, Copper 107 of 114, Grey 35 of 41), but light hair gets darker brows (Platinum: Black 110 of 132).
- Rule (fo4sf.browmatch.brow_colour_name): the brow colour of the hair's name x Skyrim's ratio, the nearest natural
  Starfield brow colour (CIELAB) when 3 or more nearer than keeping the name: Platinum -> Blonde, Blonde -> DirtyBlonde,
  DirtyBlonde / Brown -> BlackBrown, Grey -> SaltAndPepper, White -> Grey, SaltAndPepper -> SaltAndBrown, Copper ->
  Amber; the dark ones keep theirs. A first try (Skyrim's texture x tint as an absolute colour) made almost every brow
  Black or Jet: Skyrim's lighting is not in those numbers, so absolute colours do not compare across the games.
- **Verified (in game, owner):** a standalone test mod (10 NPCs - Ralof, Aela, Skjor, Fralia, Eorlund, Olfina, Kodlak,
  Ysolda, Nazeem, Hulda - each beside an "old brows" copy with the shared brow in the hair colour): "they all look
  okay for now".

## 2026-12-08 The other walled cities' people (Claude)

Owner: "can we do the npcs for the other city", then "just go down the list" (Solitude, Windhelm, Riften, Markarth).

- **Verified (Skyrim.esm, fo4sf.exteriornavmesh.read_skyrim):** each city world's navmesh cells - WhiterunWorld 44
  navmeshes x 4..7 y -3..0, SolitudeWorld 47 x -17..-13 y 24..27, WindhelmWorld 17 x 31..34 y 8..10, RiftenWorld 23
  x 41..43 y -25..-23, MarkarthWorld 20 x -44..-43 y -1..1; none unreadable. -NavAround / -NavRadius 2 cover each.
- **Verified (Skyrim.esm):** skyriminterior.Source.from_world(<Town>World, 1), the cells riverwood_doors -FromWorld
  converts, gives for Whiterun exactly the 26 cells of the built batch (C:\Modding\work\s2s\whiterun_interiors\cells.txt);
  Solitude 24, Windhelm 22, Riften 28, Markarth 23. town_npcs.py --from-world lists a town's people from them before
  its interiors are built (Solitude: 71 placed, against 81 from the location-based list of 2026-12-07, which also had
  ships and other cells without a door into the city).
- Found in the scripts (no in-game check needed): a run for one town would have undone the others - guard_convert.py
  wrote S2SGuards.esm from one town's list (now --town-npcs once per town), and face_fit gave the child shape only to
  that town's children (now every child faces.json holds). The guards' Skyrim greetings were picked for Whiterun Hold;
  a guard the pick does not name now says none of them (before: all, so Solitude's guards would have given Whiterun's
  tips).
- **Verified (built and installed 2026-12-08, Starfield closed, from main):** Solitude 71 people placed (13 guards, 3
  children), Windhelm 50 (9, 2), Riften 100 (30, 4), Markarth 74 (13, 1); S2SFaceTest.esm 334 NPCs (18 children),
  S2SGuards.esm 91 guards (Whiterun's 26 kept). Two stops on the way, both fixed: PowerShell's names ignore case
  ($town took -Town's ValidateSet), and Riften's Ratway porthole (02D2DD, Initially Disabled in Skyrim.esm, flags
  0x40000C00) read as an old hide - now left closed. Build times: Solitude 49 min, Windhelm 48, Riften 23 (rerun),
  Markarth 80 (its face step writes all 334 NPCs).
- **Unresolved:** each city in game.

## 2026-12-08 Spacesuits and Starfield voices after the city runs (Claude)
Owner in game: Gerdur, Embry, Anoriath, Irileth in spacesuits; people with Starfield voices; Elda Early-Dawn says
her trade line but nothing else.
- **Verified (plugin reads, offline):** each town plugin holds an override of every face NPC it places (PluginSpike:
  a deep copy with the same FormKey, then the town's packages / factions / flags). face_fit numbers its own head /
  hair / outfit / voice records by position (`new_form_id(len(recs))`), so each later city run (more NPCs) moved
  them; the overrides of towns built earlier pointed at other records: Gerdur's and Embry's outfits at head parts
  (S2S_Head_IngeSixFingers, S2S_Head_AtAfAlan), Irileth's at S2S_Head_Freir, Riften's nine Thieves Guild outfits at
  nothing. Stale: Riverwood 5 of 14, Whiterun 22 of 63, Solitude 14 of 56, Windhelm 18 of 41, Riften 30 of 66;
  Markarth (built after the last face_fit run) 0 of 61. An outfit link that is not an outfit gives the default
  spacesuit (as 2026-11-06 with no outfit).
- **Verified:** the town build sets only PKID, SNAM and ACBS's flags on those overrides (Markarth's against the face
  plugin); links from them into other plugins are PNAM, DOFT, SOFT, RNAM, VTCK (Starfield.esm, S2SClothes.esm,
  S2SRaceTest.esm, S2SFaceTest.esm). PRPS entries are 12 bytes (actor value, f32, curve table).
- **Verified:** the four new cities' townsfolk had no Skyrim lines (0 of 224 fitted NPCs; Riverwood 12 of 12,
  Whiterun 58 of 63): skyrim_voice.py ran by hand for Riverwood / Whiterun only. Vendors' trade lines are converted by
  the town build itself (OfferServicesTopic per voice type), hence Elda's.
- Fix: scripts/npc/refresh_town_npcs.py (after every face_fit, whiterun_npcs.ps1 step 3c) and step 2b (voice lines for
  every town's NPCs). The guards plugin keeps its own ids (guard_convert reuses the previous run's), but the towns
  override its guards the same way and those copies froze its links into the face plugin: **verified** stale
  Riverwood 9 of 12, Whiterun 14 of 15, Solitude 5 of 10 (sleep outfits, heads); Windhelm, Riften, Markarth none.
  refresh_town_npcs.py --guards does them too (on copies: a second run finds nothing stale).
- **Verified (the voice run's lines.json):** after converting the four cities' 230 NPCs, 83 of the 308 still had no
  greeting (Elda, Calixto, most of Windhelm): their only start-of-game greetings are Skyrim's generic ones, whose quest
  conditions were 'unknown' to skyrimdialog and so dropped - DialogueGenericHello: function 700 == 0 (no parameter;
  name unresolved) and GetIsVoiceType DefaultNPCVoiceTypes; DialoguePlayerRelationshipHellos: function 50 == 1
  (GetTalkedToPC, Oblivion's index: supported hypothesis) and GetIsID player on the target. Both now verdict kind
  'fallback': skyrim_voice keeps those lines only for an NPC with no other greeting (Skyrim plays its low-priority
  generic greetings when nothing more specific applies); vendors.py leaves them out as before. Riften's jarl lines
  (function 606, the hold's ruler) stay out.
- **Verified (owner: "other guards dont have voices?"; built and installed 16:03, Starfield closed):** the guards'
  greetings had been picked for Whiterun Hold only, so the 65 guards of the four cities had none. whiterun_npcs.ps1 3b
  now picks per town (its location, DialogueGuardsGeneral + Dialogue<Town> + DialogueGuardsHBlocker, its own guards,
  the voices its guards' faces have) into voice_guards_<town>; guard_convert joins the folders. Picks: Solitude
  MaleGuard / MaleNordCommander 21, MaleSoldier 8, MaleCommander 2; Windhelm 24 per voice (FemaleNord too); Riften 17;
  Markarth 14, MaleCommoner 0 (no audio). S2SGuards.esm: 90 of 91 guards greet (lines per guard 2-24, 135 .wem); the
  one without is TreasCorpseMarkarthGuard, a corpse. The five civil-war commanders have 2 lines each (their voices'
  lines are mostly quest ones). Guard ids kept: the refresh afterwards found all six town plugins up to date.
  Run: 24 min, of it face_fit 987 s (nothing changed for it; the script has no switch to skip it), guards 385 s.
- **Verified (owner's screenshot + console inventory, Markarth City Guard):** guards wore Imperial light armour: the
  Reach outfit (06000C17, DOFT) unworn, S2S_GuardImperialOutfit (06000ADE) worn - the SOFT guard_convert left from
  the face NPC (EncGuardImperialM07MaleGuard's outfit). guard_convert now writes the guard's outfit as SOFT too (as
  face_fit does); S2SGuards.esm rebuilt 17:57, 91 of 91 guards SOFT = DOFT, 69 town guard overrides refreshed.
- **Verified (owner: the other cities' shopkeepers "i hear their generic lines"):** a town build packs each vendor
  trade answer / small-talk answer under sound\voice\<plugin>\<speaker's voice type at build time>. The four
  cities were built before their people had S2S_ voice types: their archives held everything under Starfield's
  generic types (Solitude 88 files, Windhelm 96, Riften 136, Markarth 104), while the NPCs now speak with
  S2S_<voice>_<NPC>, the folder the game looks in. refresh_town_voices.py moved 402 files (Riften's 22 for its three
  Argonian vendors stay: no face NPC, voice type unchanged) and repacked the four archives with Archive2 (3 s);
  Whiterun's and Riverwood's were already right. Also found: refresh_town_npcs had left the installed .esm files no
  longer matching their install manifests (uninstall keeps changed files, so a rebuild would have stopped); both
  tools now update the manifest; all six towns' manifests match again.
- **Unresolved:** in game after the refresh and the voice run.

## 2026-12-08: Dawnstar, the first town on the open map (owner: "Yes start with dawnstar")
- **Verified (Skyrim.esm):** a town in Tamriel has no worldspace of its own; DawnstarLocation covers 12 exterior cells
  (x 6..8, y 23..27). town_npcs.py --find '^Dawnstar(?!Sanctuary)' (15 interiors, the Dark Brotherhood's sanctuary
  left out) --location DawnstarLocation (outdoors: a reference's XLCN, else its cell's, else the cell under it) lists
  26 townsfolk and 9 guards (the Stormcloak set a new game shows; the Imperial set, the siege soldiers, Silus, the
  pirates and the DB contact wait for their quests). New items: the Pale guard cuirass / shield / helmet, Skald's circlet.
- **Verified (Skyrim.esm, Starfield.esm):** the two mines' outside doors are AutoLoadDoor01 (DOOR FNAM 0x02 Automatic,
  AutoLoadMarker01.nif), an invisible marker the exterior conversion leaves out, so 13 of 16 exterior doors linked.
  Starfield has the same: AutoloadDoor_Cave 0024F9CE (FNAM 02, autoloadmarker01.nif; its nif has no collision, only an
  EditorMarker; 92 vanilla references with only XTEL / XNDP / DATA / XSCL). PluginSpike now places it at the Skyrim
  spot: 15 of 16 linked (the 16th is the jail's PrisonMarker), 15 doors out linked, XNDP on 32 load doors.
- **Verified:** small talk used small_talk.py's default quests (DialogueWhiterun, DialogueRiverwood_Revised) for every
  town: Solitude, Windhelm, Riften and Markarth were built with 0 topics. riverwood_doors.ps1 -TalkQuests, and
  whiterun_npcs.ps1 passes Dialogue<Town>: Dawnstar 6 topics for 4 NPCs (Leigelf, Skald, Karita, Beitild), voiced.
  The four cities get theirs only when rebuilt.
- **Built and installed (Starfield closed):** whiterun_npcs.ps1 -Town Dawnstar, 2,484 s (face_fit 1,899 s: 27 new
  fits, 334 reused), then the plugin again with its small talk (about 4 min). SkyrimDawnstar.esm: 14 interiors, 121
  exterior navmeshes matching Skyrim's (13,755 triangles), 4 vendors (Frida, Seren, Rustleif, Madena), 10 NPCs outdoors,
  89 exterior statics hidden under its outdoor furniture / items / containers. Afterwards all seven town plugins'
  faces, guards and voice files up to date, their install manifests matching.
- **Unresolved:** in game (MO2: tick SkyrimDawnstar.esm); whether walking into a mine entrance loads the mine
  (Starfield's trigger size for AutoloadDoor_Cave is not known offline).

## 2026-12-09: every town on the open map, and the cities' small talk (owner: "go ahead and do the others")
- **Built and installed (Starfield closed):** whiterun_npcs.ps1 -Town with 22 towns in one run, 13,738 s (face_fit
  4,298 s, the 22 town plugins 7,374 s). New: SkyrimWinterhold / Falkreath / Morthal / DragonBridge / Rorikstead /
  Ivarstead / Karthwasten / ShorsStone / Kynesgrove / DarkwaterCrossing / Stonehills / SoljundsSinkhole / OldHroldan /
  HeartwoodMill / AngasMill / HalfMoonMill / MixwaterMill / LeftHandMine.esm; Solitude, Windhelm, Riften, Markarth
  rebuilt for their small talk (36 / 24 / 48 / 24 topics; they had 0). Exterior doors: every one linked except one
  each in Falkreath, Morthal and the cities (as Dawnstar's jail door); 6 walk-in mine entrances (Karthwasten 2,
  Shor's Stone, Darkwater Crossing, Stonehills, Soljund's Sinkhole 1 each).
- **Verified:** refresh_town_npcs.py --check over all 33 installed Skyrim / FO4Port plugins: every face NPC and guard
  up to date. Each town's install manifest (*.deploy.json) matches its files by sha256; the terrain plugins differ from
  theirs by design (step 5 hides statics in place, recorded under "hide").
- **Verified, fixed:** refresh_town_voices.py --check found 88 / 96 / 114 / 104 voice files of Solitude / Windhelm /
  Riften / Markarth under older voice types: whiterun_npcs.ps1 runs that refresh in 3c, before the towns are built
  (4b). Moved (all under their speakers' types after), and the script now runs it again over the towns it built (4c).
  The open towns had none to move.
- **Unresolved:** face_fit cannot fit the Argonians' FaceGen heads (1,219 vertices against the base head's 898 / 996):
  Gulum-Ei, Madesi, Jaree-Ra, Talen-Jei, Wujeeta, Keerava, Teeba-Ei (the beast-race work). Nothing in game yet: tick
  the 18 new plugins in MO2.

## 2026-12-10 Stairs: Starfield's stair helpers, why Skyrim flights got no ramp (Claude)
Owner: "some stairs are different heights or might not be getting flagged". Read-only probes over the game archives
(sfbodies + hknpLodShape variant 0 / hknpCompoundShape instances; skyrimnif.collision_bodies; stairramp).
- Starfield, 1086 meshes named stair / step / ramp: 371 carry a layer-31 helper, 41 have step runs and no helper:
  **verified**. Helpers lie parallel to the steps (dominant helper face vs atan(rise / run) of the steps under it:
  median +0.4 degrees, 322 models) at 7.5 - 45 degrees, none steeper (178 at 45): **verified**. New Atlantis lobby
  helpers pass through the nosings (0.000 - 0.002 m), industrial catwalk helpers 0.06 - 0.07 m above them: **verified**.
  The helperless flights have 0.2 m rises (305 of 380 risers; up to 0.28 only in test kit meshes): **verified**.
  Starfield's character controller climbs ~0.2 m steps on its own and not Skyrim's 0.23 - 0.35 m: **supported
  hypothesis** (with the owner's "runs into each step" before ramps); its step height is not measured.
- Skyrim, 234 stair / step models with collision, old stairramp: 141 got ramps over 1970 steps: **verified**.
  - The uphill sign was taken per step from its rectangle angle (modulo pi): parallel steps at 1 and 179 degrees had
    opposite normals, the chain broke after two steps and the steps after it never started a chain of their own.
    Detection changed with the model's rotation in 40 models; WHIntCastleHallStair01 and RiftenRWHallStairs01 got no
    ramp (16 steps once rotated), WRDunIntStairsDown01 4 of 17 steps: **verified** (same mesh at 0 / 30 / 45 / 90 deg).
  - One plane from the first to the last nosing: on uneven flights tread vertices stood up to 0.26 m above it
    (RTDockBldTallStairs01; WRIntCastleStairs01 rises 0.27 - 0.41): **verified**. 27 models got ramps over 40 degrees,
    up to 49.4 (RifRmSmSecondFloorStair01): **verified**.
  - Treads deeper than 0.70 m were not steps: Dawnguard tower 0.76, Imperial tower outside stairs 0.75 - 0.87:
    **verified**. Dawnguard's spiral (15 degrees per step) is beyond PARALLEL: **verified**, not handled.
- New stairramp (same 234 models): 157 models, 2523 steps; 3 still detect a different count when rotated
  (ImpHallStairs01/02 16 vs 19, MrkArnleifTradingSteps01 22 vs 24); no ramp steeper than 44 degrees; no tread vertex of
  a ramped step more than 0.035 m above its ramp (before: 26 models over 0.05 m); 206 of 262 ramps within 0.05 m of
  every nosing, the steepest flights lifted up to 0.63 m at their foot by the slope cap: **verified** (offline
  measure; walking them in game is not done).

## 2026-12-14 Quests and scripts: what carries over (Claude)
Read-only over Skyrim.esm, Starfield.esm, both games' script sources and the Creation Kit's compiler; last point in game.
- Skyrim's scripts through Starfield's compiler: 7,931 of 9,339 unchanged, 9,323 of 9,412 (with what they need) after
  papyrus.py: **verified** (compiles; behaviour in game is not tested).
- Condition functions: 77,802 of 82,873 CTDA keep number and name. Re-used numbers among the rest: 79 GetQuestVariable ->
  WouldBeStealing, 130 / 131 / 132 GetPCIsRace / Sex / InFaction, 630, 659: **verified** (Mutagen's enums of both games).
- GetInContainer (624) exists in Starfield but no CTDA of an INFO in Starfield.esm uses it; GetItemCount on the player has
  468 uses: **verified**. That 624 does not work there: **unresolved**; the converter asks the item count instead.
- A vanilla player-choice scene: action type 3, one ESCE (player topic) + ESCS (NPC topic) per choice, DTGT = the NPC's
  alias, and always VNAM; seen on all scenes with ESCE: **verified**. Ours work in game: **verified** (last point).
- VMAD: Starfield version 6, the fragment script with its properties inside the fragment block: **verified** (2FF30A,
  2E7CA5, 00118F; Mutagen reads ours back the same).
- OnHit, OnMagicEffectApply, OnItemAdded, OnItemRemoved need a registration call first: **supported hypothesis** (the
  functions and their use in Starfield's sources); papyrus.py adds it.
- A placed reference without the persistent flag cannot fill a forced alias while its cell is unloaded: **supported
  hypothesis** (Riverwood's holding chest 000C9F has no flag 0x400; the actors have).
- In game (owner, 2026-12-14): "got the letter, delivered it to camilla by lying about faendal and returned to sven and the
  quest completed". So our scenes with player choices, a script fragment on an answer, an alias item created on a person
  and given to the player, the item-count condition and the quest's end work: **verified** for that route. The session's
  Papyrus log has no line naming a `Skyrim:` script. Its "GetItemCount: Type mismatch" lines are in the three sessions
  before the quest mod as well (41, 41, 115, then 115): not from the quests.

## 2026-12-21: Skyrim's moving objects for Starfield (Claude)
- 381 of Skyrim's 420 object behaviour projects read (project -> character -> skeleton + graph); 207 convert, 174 have
  states with no clip (Gamebryo sequences, magic): **verified** offline (skyrimobject census, 7 s).
- Vanilla Starfield object graphs hold a pose with an anim node and send "Done" from an .afx event on the last frame
  (minebreakawaywall stage2transition: frame 170 of 171): **verified** (Starfield's files).
- Starfield's compiler refuses a script function that overrides a native one ("functions defined in non-native scripts
  cannot override functions in native scripts"): **verified** (default2StateActivator.SetOpen). Twelve of Skyrim's
  scripts do it; Get/Set inside a full property are accessors, not overrides.
- SkyrimBleakFalls.esm places town references at Skyrim's position / 70 with the same rotation (2,955 of about 3,000
  exact): **verified**.
- Starfield.esm's records carry form version 581 (the TES4 header's); questobjects had 555 hardcoded: corrected.
- Playing an event the current state has no transition for (default2StateActivator's OnLoad `close` while Closed) is
  ignored and PlayAnimationAndWait does not hang: **supported hypothesis**, to check in the Papyrus log.
- None of this is run in game yet: **unresolved**.

## 2026-12-22: Bleak Falls' moving objects in the hidden game copy (Claude)
- A graph node plays nothing when its TagName is in neither anim_actions.xtbl nor anim_states.xtbl, and an event missing
  from anim_events.xtbl fires no transition: **verified** in game on objects (pillars, levers and chain still without a
  SAM fragment naming them, moving with it; same build otherwise). Creatures showed the same on 2026-12-16.
- The game takes only the first link of a state's <input>; every shipped graph has one link per input: **verified** (7 of 9
  cases before, 10 of 10 after; the dragon branch found it on 2026-12-17).
- Vanilla objects have no per-set tables (animationfiledata, animationoffsets) for their clips, only lines in
  animationfiles.txt; ours play without either: **verified** (hash lookup of 6 objects; in game).
- The BGSAnimationGraph_Component of our activators equals the shipped one (ANAM, BNAM, CNAM; 267 ACTI): **verified**.
- BlueprintShips-* plugins (TES4 flag 0x800) load after every other full plugin: **verified** (ShatteredSpace is 01).
- Correction to 2026-12-21: an event the state has no transition for is refused with a Papyrus error line, and
  PlayAnimationAndWait returns at once, without a hang: **verified** (default2StateActivator's OnLoad `Close`).
- `Open` / `Close` move the gate but PlayAnimationAndWait reports them refused and does not wait: **verified**; that their
  kind "Graph Event" causes it: **supported hypothesis**.
- A hidden Starfield started while Steam is closed starts Steam on the hidden desktop, where it fails with 0xc0000142 and
  its error box shows on the user's screen: **verified** (event log 10:30:48). game_case checks Steam first.
