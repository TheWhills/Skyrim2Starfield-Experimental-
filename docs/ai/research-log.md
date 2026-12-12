# Research log

New findings go here (newest first). Each entry: question, method, evidence, **status**: verified /
supported hypothesis / unresolved. Older research lives in docs/JOURNAL.md and docs/spikes/; link, don't copy.

## 2026-12-08 Claude: how Starfield's hand casters work (step 2)
- Question: what moves a hand's caster from a request to a fired spell, and what can a plugin call?
- Method: headless Ghidra (scripts/re/ghidra_query.py) on the owner's analysed 1.16.244 project: the users of
  bWantCastLeft/Right and SpellFire*Hand, ActorMagicCaster's vtable and constructor, every write of its state field;
  Address Library IDs from versionlib-1-16-244-0.bin. Details: docs/magic/README.md "Step 2".
- Evidence: Actor +0x308 casters by source; states 0-9 named by the game's own debug strings; request -> spell
  check -> bWantCast<hand> -> charge (the caster's update moves it to Ready); Ready -> Start Cast only on the hand's
  SpellFire animation event; concentration recast by the update.
- Status: layout, states and functions **verified** (code); "the player's graph never sends SpellFire" and "Actor
  +0x328 holds the hands' selected spells" **supported hypothesis**; whether the probe's casts fire in game
  **unresolved** (S2SCombat [Casting] probe).

## 2026-12-08 Claude: does Starfield keep Skyrim's per-hand spell casting
- Question: can the player equip a spell per hand and cast it Skyrim's way (concentration, charged projectiles), or
  is everything Starborn-power style?
- Method: Starfield.exe 1.16 scanned for casting strings; Data\Scripts\Source\Actor.psc; scripts/magic/
  magic_survey.py and a SPEL listing on Starfield.esm. Details and the plan: docs/magic/README.md "Hand casting".
- Evidence: Actor.EquipSpell(spell, 0 left / 1 right / 2 other); exe names bWantCastLeft / bWantCastRight,
  SpellFireLeftHand / SpellFireRightHand, NPC L / R MagicNode, ActorMagicCaster, FlameProjectile, dual-cast and ward
  settings, Magicka texts; Starborn powers are LeftHand-slot spells. Skyrim's graph event names are absent.
- Status: casters and API **verified** present; "the player graph lacks hand-casting states" **supported
  hypothesis**; whether the right hand takes and fires a spell **unresolved** (console probe, step 1).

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

## 2026-12-08 One-arm casting: masks, layer order, Skyrim's arm weights (Claude)

Owner: "Are there things we need to research before we'd be able to cast one arm while the other holds something
else?" Details: docs/magic/README.md "One arm casts, the other holds something".

- **Verified (Player_Melee.agx):** the only arm layer is Copy Bone Weights (BoneWeightsAction) under Switch
  Idle / Attacking; MeleeAttacks is full body with nothing above it. Same in NPC_Melee.
- **Verified (exe 0x14229edb0):** Copy Bone Weights multiplies the layered pose's per-bone floats by the summed mask
  poses' per-bone floats. **Supported hypothesis:** a bone listed in a mask clip has weight 1.
- **Verified (clips):** Starfield's mask clips list no arm bones (Weapon, hand IK targets, spine); its Starborn cast
  clips are full body per grip; its NPC partial-body clips (artifact, coffee cup) hold one arm only and are layered
  by a Layer blend in NPC_Melee, not in Player_Melee.
- **Verified (subgraph table):** the player's graph follows the weapon's keywords only (no magic rows).
- **Verified (Skyrim behaviours):** per-arm masks are hkbBoneWeightArray (99 floats, +48) on blend children, e.g.
  MLh_1HM_AttackState_Blend keeps the left hand / LMag from the magic pose during a sword attack.
- **Unresolved:** Skyrim's BSBoneSwitchGenerator bone data; what Copy Bone Weights gives a bone a mask omits; the
  grip IK on the casting arm; LMag / RMag on Starfield's rig.

## 2026-12-08 One-arm casting: grip IK, equip slots, magic nodes (Claude)

Owner: "yes" (items 5 to 7). Details: docs/magic/README.md "Grip IK, equip slots, where the spell starts".

- **Verified (graphs):** third-person Player_Melee has no arm IK; Player_Gun's Two Bone IK per arm turns off with
  bNoLeftHandIK / bNoRightHandIK, which clips set in their .afx variable windows.
- **Verified (.afx):** Starfield's power cast clip sends SpellFireLeftHand at frame 7 and sets bLeftHandCasting and
  bNoLeftHandIK: the clip fires the hand's caster, Skyrim's way.
- **Verified (Starfield.esm):** guns use BothHandsLeftOptional (RightHand + LeftHandOptional), blades and unarmed
  BothHands (RightHand + LeftHand), powers LeftHand; our 8 converted weapons BothHands. **Supported hypothesis:** a
  left-hand spell can knock off a BothHands weapon; not checked in game.
- **Verified (exe 0x1417455d0, 0x141758740):** the caster finds `NPC L/R MagicNode [LMag/RMag]` by name in the
  actor's 3D and launches from it, else from the actor; Starfield's human skeleton NIFs have no such node.
- **Unresolved:** where a spell starts today (the probe shows it); whether EquipSpell(left) unequips a BothHands blade.
- Correction (owner: "i thought we had it as a weapon now?"): the left blade is a native LeftHand weapon on the
  unmerged branch claude/left-hand-copy-test, not main's ARMO; that branch verified that a BothHands weapon is bumped by
  a LeftHand equip and sets per-hand slots in memory. README updated.

## 2026-12-08 In-game probe: hand requests refused by the caster's cast check
- **verified** (S2SCombat.log 17:37-17:38, Numpad 1/3 with 0021C90D, sheathed and drawn): every RequestCast returned
  false, state None -> None, the caster made on demand; the player heard a sound each time.
- **verified** (Ghidra, Starfield.exe 1.16.244): RequestCast 0x141756e70 sets state 1, then calls vtable +0x20
  (0x141747ac0), which runs the cast check vtable +0x58 (0x141746f30); on failure 0x1417453e0 interrupts with a reason
  (for the player, 0x141a52790 gets the reason: the fail feedback) and the request returns false.
- **verified**: reason strings (0x1404fc490) are Skyrim's 1-7 (magicka, power once a day, ranged under water, multiple
  casts, item charge, casting while shouting, shouting while casting) plus 8 "Insufficient Star Power".
- **verified**: the cost actor value (0x14176bb20) for spell types 0 and 3 is default object +0x4a0, the one whose
  shortfall gives reason 8, so plain spells spend star power; staff/scroll types use +0x158 / +0x238 (reason 5).
- **unresolved**: which part of the check fails for 0021C90D (cost, or a per-effect archetype check at 0x145fb4e00).
  The probe now logs the check's reason, the cost and the player's value; bCastSkipChecks sets caster +0x258 bit 1
  (the check's own early pass) to see the rest of the cast.

## 2026-12-08 In-game probe with bCastSkipChecks: both hands cast
- **verified** (S2SCombat.log 18:27-18:29): check reason 8 "star power" for 0021C90D: cost 69.0 of actor value
  00000385, player had 60.0. With the caster's skip bit (+0x258 bit 1): request accepted, None -> Ready at once (no
  charge time), StartCast on key up: Ready -> None, star power spent each cast (60 -> 2.4 -> -6.5 -> -73 -> -138),
  bWantCastLeft/Right set and cleared by the caster. Both hands, sheathed and drawn.
- **verified**: every fire was followed within 20 ms by a TESHitEvent with the player as attacker (targets 23000E75,
  19005477, or none); an NPC was injured. The owner's first-person screenshot (sword drawn): no bolt in flight, but an
  orange-brown smoke cloud where the crosshair pointed, for Numpad 1 and 3 alike. Supported hypothesis: that is the
  spell's impact (or explosion) art, and the cast aims along the camera as the player's casters should.
- **verified**: the skip bit does not stay set (flags read 0 at each later request).
- **unresolved**: why some requests were refused even with the skip bit (the first right press; three left presses
  during IdleFlavorLarge). Supported hypothesis: the graph does not take bWantCast in some states (0x1418ec580).
- **unresolved**: the launch point (no MagicNode in the skeleton) and why nothing is seen (this turret spell's
  projectile art, or a start inside the body).

## 2026-12-08 Magic nodes in game: the caster finds them, the fire still looks central
- **verified** (S2SCombat.log 18:57-18:58, Solar Flare 002C5A59, S2S Magic Nodes enabled): on each fire the caster's
  own lookup (vtable +0x78) returned 'NPC L MagicNode [LMag]' / 'NPC R MagicNode [RMag]': a loose skeleton.nif
  override is read, and the nodes are found by name. Owner: "the ball comes from the center of the character",
  maybe the left.
- **verified**: the 3D in the player's loadedData (root 'HumanExportRoot') held L_Wrist / R_Wrist but no MagicNode; the
  caster's nodes sat 0.23 / 0.37 m from those wrists (our node is 0.14 m from its own wrist): they belong to another
  3D. HumanRace (0000347D) ANAM = Actors\Human\CharacterAssets\skeleton.nif / Female\skeleton.nif (both overridden).
- Correction (owner: "i hadnt done it in third person just now"): those casts were all in first person. So the caster
  used the 1st-person 3D's nodes in first person, as Skyrim does; loadedData's 3D is the 3rd-person one, and it held
  no MagicNode. **Unresolved:** whether the 3rd-person 3D gets the nodes and the lookup uses them in third person; the
  probe now walks both 3Ds (actor vtable +0x558, flag "not +0x568") and logs +0x568.
- **verified** (log 19:01, third person): the caster's lookup found no node ("launches from the actor"); the owner saw
  the ball from the character's centre. Starfield.exe holds the strings "_faceBones" / "_faceBones.nif", and the
  archives hold skeleton_facebones.nif beside each 3rd-person skeleton.nif (162 vs 116 nodes, male). **Supported
  hypothesis:** faced actors (the player, named NPCs) are built from skeleton_facebones.nif; magic_nodes.py now writes
  those four too (10 skeletons).
- **verified** (log 19:09, third person, skeleton_facebones.nif patched): every fire's caster node was the hand's own
  MagicNode in the 3rd-person 3D (loadedData's, 253 nodes; actor +0x568 = true, so the lookup asks +0x558 for flag
  false = 3rd person; flag true = the 1st-person 3D, 132 nodes, which also holds both nodes). LMag sat 0.14 m from
  L_Wrist, as built. So faced actors are built from skeleton_facebones.nif, and the casts now leave the hands in both
  views.

## 2026-12-08 The block / punch on a hand cast: the caster's hand action
- Owner: "it plays a punching animation on numpad 3 and a block on numpad 1".
- **verified** (Ghidra): Start Charge (0x141757260) calls ActorMagicCaster slot 5 (+0x28, 0x141744ff0, ID 96375,
  "Cast Action %s for source %s ... Action '%s'"), which performs the default-object action at table 0x1459188a0
  (per source 4 enums: left 33-36, right 37-40) through 0x141744c80; on success it goes to Ready (0x1417572e0, ID
  96609), on failure it drops the cast (0x14175a160): the requests "refused" during IdleFlavorLarge. Column 3 (+0xC)
  is sent on fail / end (0x1417453e0, 0x1417452c0, 0x141745580). Starfield.esm has AACT ActionLeft/Right Attack, Ready,
  Release, Interrupt (supported hypothesis: the columns in that order).
- **verified**: no Starfield graph or table names bWantCastLeft/Right (only bLeftHandCasting, in the power clips and the
  event controllers), so the graph variables the caster sets (0x1418ec580) play nothing; 0x1418c3910's task only plays
  the hand's casting art for a spell held at actor +0x328.
- bCastNoHandAction (default 1): slot 5 replaced for the player's two hands by the original's success path without the
  action (Ready at once); every other caster runs the original. In-game check pending.

## 2026-12-09 bCastNoHandAction in game: no block / punch (Claude's own run)
- Cast keys moved to - (12) and = (13) (owner on a keyboard without a numpad); the game reports both as 'Unmapped'.
- **verified** (S2SCombat.log 13:29-13:30, third person, Sven and Hilde's house, input.ps1 + shot.ps1): each press
  logged "<hand>'s cast action skipped ... state 3", the request went 0 -> 3 (Ready) at once, the release fired from the
  hand's own node: left 'NPC L MagicNode [LMag]' (-8.68 -0.08 0.57), right 'NPC R MagicNode [RMag]' (-8.21 -0.28 0.56),
  player at (-8.45 -0.19 -0.23): ~0.8 m above the feet, ~0.25 m to each side, 0.06-0.14 m from the wrists.
- **verified** (screenshots 0.7 s into the charge, at the release and after): the arms hang still for both hands, no
  block, no punch; the burst lands at the crosshair. The ball's flight is too fast to catch at shot.ps1's ~5 frames/s.
- Seen: the body does not turn toward the aim (camera swung 90 deg, the ball still went along the camera), and with no
  casting animation the hands hang at the hips, so the ball leaves from hip height. Both belong to the casting
  animation step.

## 2026-12-09 The body turns toward the aim while a hand casts (fCastTurnRate)
- Change: while a cast key is held or the hand's cast runs, S2SCombat turns the player's heading (angle.z) toward the
  third-person camera's yaw (ThirdPersonState rotation, the lock-on's verified read; combat::cast_turn_yaw closes
  rate x dt of the gap, default 12/s, lands within 0.01 rad). Off while the lock-on holds the view or outside the
  third-person camera.
- **verified** (Claude's run 13:40, S2SCombat.log + shot.ps1): "body turns toward the aim: camera yaw -90.3 deg, body
  358.1 deg"; 0.7 s into the charge the body faced the camera's way (side view before), the ball burst at the
  crosshair, the right MagicNode moved to the new right side (-8.35 0.21 0.58, player at -8.44 -0.04). The body
  rotates in place without a turning step clip (feet slide); the body stays turned after the cast.

## 2026-12-09 New graph event names: declared through a SAM anim_events.xtbl fragment, they work
Test (Claude's runs 13:47 and 13:53): vanilla MeleeActions.agx plus one clone of CastTarget (BeginCastLeft removed, so
it can be told apart) entered by an any-state link on the new event S2S_CastTest; S2SCombat [Keys] sends
CastTargetStart on "," and S2S_CastTest on "." ("taken by the graph" / "not taken" in the log).
- **verified**, undeclared: "S2S_CastTest -> not taken by the graph", CastTargetStart "taken" (control: BeginCastLeft,
  SpellFireLeftHand, CastEnd). Worse, the link on the unknown name acted as event-less: the clone played on its own,
  back to back every ~1.7 s (SpellFireLeftHand / CastEnd with no BeginCastLeft) from the moment the melee graph started
  (13:47:43). So a graph naming an undeclared event is not just silent: that transition fires by itself.
- **verified**, declared: Meshes\AnimTextData\Fragments\S2SMagic\tables\anim_events.xtbl with one row in the vanilla
  format (`<entry><name0>S2S_CastTest</name0><name1>Graph Event</name1><name2>True</name2></entry>`, as
  CastTargetStart's row in Starfield - Animations.ba2). SAM 4.0 (tool version 6) logged "tables : accroche posée sur
  le lecteur anim_events ... fragments : S2SMagic"; no self-start after the graph started; "." gave "S2S_CastTest ->
  taken by the graph" and one SpellFireLeftHand + CastEnd.
- Side effect to know: with any fragment present SAM merges and writes the full index into MO2's Overwrite (it took the
  loose animationfiledata / animationoffsets / animeventinfo already there as its base, "copie sauvegardée").
- Consequence: our casting states can use their own events (S2S_...), declared in the same fragment as their new clip
  tags; no borrowed NPC event names (the dodge's workaround, decisions.md 2026-10-23).

## 2026-12-09 Right-hand casting moves in game: the graph and the fire work, the whole-body clips hunch
Test (Claude's runs 14:41-14:44, save S2SCastTest in Sven and Hilde's House): cast_pack.py's four right-hand states and
clips installed in "S2S Magic Nodes", S2SCombat with bCastAnimations = 1; "=" held 1.5-2.5 s, third person.
- **verified**: every move is taken by the graph in order ("S2S_CastRightCharge / Ready / Release taken by the
  graph"); Ready comes 0.45 s after the request (fCastChargeTime 0.5); after the release the character returns to idle.
- **verified**: the release clip's own SpellFireRightHand fires the spell: 0.14-0.17 s after S2S_CastRightRelease the
  caster goes Ready -> None and the plugin logs "the game fired it itself" (it never needed the timeout). The missile
  (ArtifactPowerSolarFlare_Spell) hit the wall at the screen's centre, where the camera aims.
- **verified**, the problem: during the charge and ready moves the torso bends far forward (head down near the camera's
  height, both arms in front), looking like ~45 degrees; it straightens at the end of the release.
- **supported hypothesis**, why: Skyrim's casting stance is a whole-body pose. Measured on mrh_readyloop frame 0 against
  the upright last frame of mrh_release (Skyrim skeleton, world): COM turned 40 degrees (mostly yaw, ~17 degrees
  forward pitch), pelvis 61, Spine2 57, head only 10 (it looks ahead while the body turns side-on); COM 7 units lower
  (bent knees). Starfield layers the clip over its own legs and hips through Player_Melee's upper-body Copy Bone
  Weights, so the twist and lean meant to sit on bent legs land on straight ones. Which bones the mask takes (COM,
  pelvis?) is **unresolved**.
- Next: a cut of the clips for the upper-body layer, the arm (clavicle down) from Skyrim and the spine kept near
  Starfield's own cast pose (the open question in decisions.md 2026-12-09, now answered: the whole-body clips do not
  work as they are).

## 2026-12-09 Upright casting clips in game: no hunch (retarget.upright_body)
Test (Claude's run 15:08, coc qasmoke, third person from behind): the four right-hand clips converted again with
hkx_to_af --upright-body (COM, pelvis, spine and legs at the Skyrim rest pose; arms, head and the rest keep their world
rotation), same graph, tags and events.
- **verified**: no forward lean in the charge, ready or release moves; the legs stand as before. The ready pose holds
  the right hand raised and cocked by the shoulder; the release throws it forward, the left arm swings out; the
  character returns to idle after.
- **verified**: moves taken in order (Charge 15:08:05.795, Ready +0.52 s, Release on letting go), the release clip's
  SpellFireRightHand fired the caster 0.11 s after the release event; the missile hit the crate straight ahead.
- **unresolved**: whether .af files replaced while the game runs are picked up (not tested (the game had been closed before the copy);
  the clips above loaded after a relaunch).
- Not yet looked at: the moves from the side or the front (the camera stays behind the body, which turns to the aim),
  first person, the left hand, concentration.

## 2026-12-09 Casting arm too close to the body; swapping clips under the running game hangs it
- **verified** (owner's front camera with tfc, Claude's cast 15:10, coc qasmoke): with the arms at their plain world
  rotation (retarget.upright_body's first form) the ready pose pressed the right upper arm against the side of the chest,
  forearm upright, hand by the helmet like a wave. Skyrim's arm is posed for a chest turned side-on (Spine2 yawed ~88
  degrees from its rest facing in mrh_readyloop); kept in world space it folds into an upright chest.
- Offline, Skyrim units, measured from the pelvis-neck line: Skyrim's ready elbow 35 out, hand 29 right / 12.5 forward /
  8 below the head (chest frame). World rotation kept: elbow 28 out. Pose relative to the chest kept: elbow 34 out but
  the hand at chin height and the throw (mrh_release frame 13) 5 units ABOVE the head (the chest leans 17 degrees in
  Skyrim). Arm world rotation turned back by the chest's twist (the form now in upright_body): elbow 36 out, hand
  29 / 16 / 7 below the head, throw 10 below the head (Skyrim 13). Not yet seen in game.
- **supported hypothesis**: replacing .af files while the game runs hangs or crashes it. Clips swapped at ~15:13; the next
  cast (15:14:11) logged "S2S_CastRightCharge taken by the graph" (its clip, S2S_MRh_PreCharge, one of the swapped
  files) and nothing after; the game was gone, no crash log. Do not swap clips under a running game: relaunch.


## 2026-12-10 Casting arm turned back by the chest's twist, seen from the front
Test (Claude's run 13:12, relaunch through MO2, coc qasmoke, tfc camera flown in front of the character): the four
right-hand clips from upright_body's current form (arm world rotation turned back by the chest's twist), loaded at
launch.
- **verified**: moves taken in order: Charge 13:12:36.207, Ready +0.46 s, Release on letting go (37.675), the release
  clip's SpellFireRightHand 0.17 s later, the caster left Ready on it (the game fired), CastEnd, back to idle. No hang:
  clips loaded at launch work (unlike the swap under the running game, 2026-12-09).
- **verified** (front shots): the right elbow stands out from the side in the ready pose; the upper arm is no longer
  pressed against the chest. The hand sits by the chin, in front of the helmet's right edge, not as far out beside the
  head as the offline numbers suggest (29 right of the head) - perspective from a camera slightly to the character's
  left may account for part of it (unresolved). The release pushes the hand forward in front of the chest.
- The missile went to the free camera's crosshair (behind the character), as tfc moves the aim; not a fault of the clips.
- Not yet looked at: first person, the left hand, concentration.

## 2026-12-10 Head at rest, the magic-ready stance, a cast key held into the console
Owner's run 13:16 and Claude's run 13:43 (relaunch through MO2, coc qasmoke, tfc camera in front, then the normal
third-person camera; plugin f3db5bea, clips from upright_body bcddb747, cast pack 5f69d12e).
- **verified** (log 13:16): '-' (left cast key) went down at 13:16:18.245, the console opened 1.4 s later, no key up
  was ever logged; the hand stayed "held" and the plugin's cast turn kept turning the body to the camera (one "body
  turns" line, logged on the start of a turn only). Fixed: a blocking menu opening over a held cast key lets it go and
  cancels the cast (HandCast::cancel).
- **verified** (front shots 13:43): with the neck and head at rest the head stays straight over the upright chest
  through the charge, ready and release (owner's "the head also moved weird" was the neck keeping Skyrim's world
  rotation: ~60 degrees twist, ~48 degrees bend, an ~85 degree swing in the release).
- **verified**: moves in order (Charge 13:43:24.98, Ready +0.43 s, Release 26.950 on letting go, the clip's
  SpellFireRightHand 0.17 s later, CastEnd), then the new Idle state: the character holds Skyrim's magic-ready stance
  (mrh_idle, right hand raised in front of the chest) for at least 5 s instead of dropping to the plain idle.
- **verified**: in the stance (fists holstered) the third-person camera turned ~90 degrees and the body did not follow
  in 2.5 s; no "body turns" line after the cast. The '=' key up arrived (held 1.83 s).
- **verified**: holding R drew the fists (BeginWeaponDraw, weaponDraw) and ended the stance; with the fists drawn the
  body faced the camera's aim (Starfield's own drawn-weapon behaviour, no plugin turn logged); holding R again
  sheathed them (BeginWeaponSheathe, UnequipComplete) into the plain idle.
- Seen: the casts ran with the fists holstered. With nothing drawn the stance has no end of its own (Skyrim's ends when
  the spells are put away). Not yet looked at: a punch over the stance, first person, the left hand, concentration.

## 2026-12-10 Spell weapon, right hand (offline)
- **verified** (Starfield - Animations.ba2's generated humanrace.txt): 8 third-person player AnimUnarmed Weapon rows,
  all Player_Melee.agx (Player_Melee_ZeroG_Wrapping.agx in zero-g), folders melee\unarmed\player (+ female /
  armorbulky), melee\unarmed, melee\common, common. No first-person unarmed player rows in that table.
- **verified** (Starfield.esm): the only WEAP with AnimUnarmed is UnarmedHuman (000001F4): no FULL, no MODL, WFLG byte 4
  = 1 (meaning unresolved). The spell weapon copies the Cutlass instead (playable, as the iron weapons).
- **verified** (Skyrim archives): mrh_ / mlh_ equip, unequip, idle; mag_walk* / mag_run* (8 directions each),
  magcast_* (the casting variants), magic_sprintforward.
- Built: S2SStances.esm with S2S_AnimMagicRight (01000838), 8 entries first, S2S_SpellWeaponRight (0100083A); against
  the installed plugin only those two records and the race differ (the other 775 entries unchanged). 45 clips converted,
  none failed (Skyrim's mrh_equip 11 frames against the vanilla equip's 28; mag_runforward 20 against ready_jogforward's
  49). S2SCombat built with the attack button as the right cast key while the spell weapon is drawn.
- **unresolved** until the cache run and the game test: the weapon without a model, the loops' pace, the layering.

## 2026-12-10 Spell weapon, right hand, first game test (Claude's run 14:08, owner: "yes do all 4")
Installed: S2SStances.esm with the spell weapon, the 45 clips in "S2S Magic Nodes", S2SCombat 3f77b554, the Creation
Kit's GenerateAnimInfo over S2SStances.esm (226 s; 797 AnimationFileData files against 789: the 8 new entries, which
list melee\s2s_magic\right\*.af first) copied into "S2S AnimInfo". Launched through MO2, coc qasmoke.
- **verified**: `help S2S_SpellWeaponRight 4` -> WEAP 1200083A 'Spell (right hand)'; player.additem / equipitem:
  "Spell (right hand) was equipped", the HUD shows a melee icon. No model, no crash.
- **verified** (log): the plugin's poll found the keyword on the right-hand weapon once the console closed.
- **verified**: R drew it (BeginWeaponDraw, weaponDraw, WPN_Unarmed_EquipUp) into Skyrim's magic-ready pose (right hand
  raised in front, wide stance; shots 0.9-3 s after the press).
- **verified**: left mouse held 1.9 s while drawn: PrimaryAttack taken by the plugin, Charge / Ready / Release / the
  release clip's SpellFireRightHand / CastEnd, the spell fired (particles in the release shot); no weaponSwing or
  HitFrame (no punch). The graph logged AttackStart / AttackEnd at the charge.
- **verified**: run forward / back / strafe while drawn: footsteps (FootLeft / FootRight, run foley), no slide seen.
  The camera angle (behind) does not show the arms well enough to judge the mag_* clips.
- **verified**: holding R (a tap is reload) sheathed it (BeginWeaponSheathe, WPN_Unarmed_ReadyToRelaxed,
  UnequipComplete).
- **verified**, needs fixing: a few seconds after the draw the character stands arms down, and the magic pose comes
  back now and then (IdleFlavor events every ~10 s); the same alternation continues after sheathing, where Skyrim
  shows the plain idle. So the relaxed_* tags (mapped to the magic clips) play with the weapon put away, and the
  drawn character's own idle after the first seconds is not one of the replaced tags. **unresolved**: which tags
  Player_Melee.agx plays for the drawn-relaxed and the sheathed idle (to read from the graph before the next build).

## 2026-12-10 Spell weapon: the Ready / Relaxed mood (offline, Starfield - Animations.ba2)
- **verified** (ActorStateController.agx, the variable combiner writing iSyncRelaxReadySneak): Relaxed (0) on
  RelaxedStart and Unequip; Ready (1) on ReadyStart, MeleeAttackStart / PowerStart / SprintStart, SightedStart,
  CastTargetStart, CastSelfStart, CoverEnd and the cover entries; Alert (3) on AlertStart; Sneak (2) on SneakStart.
  Player_Melee.agx and Biped_IdleLocomotion.agx pick the Relaxed / Ready / Sneak tag prefix by it.
- So the Relaxed_ clips are the sheathed weapon's as well as a drawn one's after it relaxes: the spell weapon pack
  keeps them vanilla (27 Ready_ clips) and S2SCombat sends ReadyStart while the spell weapon is drawn and the mood
  reads Relaxed or Alert. Owner (2026-12-10): the cast should start from the magic stance, not from standing; with
  the drawn idle kept Ready it does (the cast states layer over the idle). **unresolved** until the next game test.
  Our log shows only events the graph sends out (ReadyStart on the draw), not RelaxedStart coming in.

## 2026-12-10 Spell weapon: the Ready mood kept, game test (qasmoke, 14:42-14:46)
- **verified**: drawn, the graph's iSyncRelaxReadySneak fell to Relaxed (0) about every 11 s (14:42:47, 14:42:58,
  14:43:38, ...); each time S2SCombat's ReadyStart was taken, and 8 front shots over 30 s all show Skyrim's magic
  stance (the arms-down idle of the first test is gone). Sheathed: Vanilla Relaxed idle, arms down (4 shots).
- **verified (regression)**: from the kept Ready stance the attack button also started the game's unarmed attack
  (AttackStart, weaponSwing, HitFrame, a two-punch combo that walked the player forward); the cast's Charge move was
  taken but Ready and Release were refused by the graph, the spell still fired. The = cast key (not an attack) cast
  cleanly (Charge / Ready / Release taken, SpellFireRightHand). Cause: Plugin::OnButton's answer is only seen by the
  UI receiver; Hooks.cpp ControlsInput, which feeds the game's controls, hid only the power key and clash keys.
  **supported hypothesis**: the first test punched not because the attack in the Relaxed mood was refused.
- Fix (built, not yet in game): ControlsInput hides PrimaryAttack / left mouse (press, repeats, release) from the
  game's controls while the spell weapon is drawn (Plugin::IsSpellAttackButton / SpellWeaponDrawn).

## 2026-12-10 Spell weapon: attack button kept from the controls, game test (qasmoke, 15:07-15:10)
- **verified**: three left-mouse casts from the drawn spell weapon: each Charge / Ready / Release taken by the graph,
  SpellFireRightHand, CastEnd; no AttackStart, weaponSwing or HitFrame, the player stays in place. The first cast
  started from Skyrim's wide magic stance (shots).
- **verified (open)**: after the first cast the idle is another pose (legs together, right hand at the chest) and
  stays so for 18 s and through the next two casts; the mood fell to Relaxed 2 s after CastEnd and the keeper's
  ReadyStart was taken. Sheathe gives the plain idle; a new draw brings the wide stance back. **unresolved**: which
  state or clip plays that pose (the cast states' exit, or ReadyStart taken in the post-cast state).
- The hidden attack button was logged with the power attack's message (once per held frame, up to iLogCommands);
  it now says so for the spell weapon.

## 2026-12-10 Spell weapon: the post-cast pose (offline)
- **verified** (cast_pack.py, retarget.upright_body): our cast states end in their own looping Idle state
  (S2S_MRh_Idle = mrh_idle converted with --upright-body: COM, pelvis, spine, legs, neck and head at rest on every
  frame). The pose after the cast in game 3 (straight legs together, upright, right hand at the chest) is that clip.
- **supported hypothesis**: standing, the MeleeActions layer (Copy Bone Weights over Biped_IdleLocomotion) gives the
  clip's legs too: the ReadyLoop frames (1.2 s into the hold) also show straight legs, while the base idle is
  Skyrim's wide stance. The README's assumption (bones a mask clip leaves out weigh 0) is in doubt.
- Fix: spell_weapon_pack.py writes Skyrim's unmodified casting clips under the same S2S_MRh_* tags into the spell
  weapon's folder (found first for it); other weapons keep the upright set. Built (64 files), not yet in game.
- Owner (watching game 3): the spell seemed to leave the left hand. The camera was in front of the character, so
  its right hand is on screen left, where the burst starts in all three release shots; the release clip sent
  SpellFireRightHand and the right caster fired. **unresolved** until a view from behind: the game fired it itself,
  so S2SCombat did not log the launch node this time.

## 2026-12-10 Spell weapon: the casting glow on the left hand (owner's shot from behind; Ghidra, Starfield.esm)
- Owner's in-game shot from behind (game 3): the glow sits on the character's LEFT hand while the right hand casts.
  (Correction of the entry above: the front-view reading 'most likely the right hand' was about the projectile's
  burst; the glow itself is on the left.)
- **verified** (S2S Magic Nodes magic_nodes.json): LMag is under L_Wrist, RMag under R_Wrist, both sexes and
  perspectives. The nodes are not swapped.
- **verified** (headless Ghidra, Starfiled 44 / Starfield.exe.1, md5 0a73ecdc): the caster's node lookup
  0x1417455d0 (vtable 0x144ca2c98 +0x78) picks LMag / RMag / the head node by the caster's source byte (+0x254).
  The other readers of the three BSFixedStrings (0x145e89db0/db8/dc0) are a node-tree walk that skips them
  (0x1403f1c20) and a head-node user (0x14175d170): no code picks the left magic node by itself.
- **verified** (Ghidra): Start Charge 0x141757260 = Cast Action (+0x28, 0x141744ff0), sounds (+0xE0 0x1417485a0,
  0x14175f7b0); 0x141745720 is the weapon-enchantment art; 0x141741010 is ActiveEffect save-game loading. The
  code that attaches the spell's casting art is **not found yet**.
- **verified** (MeleeActions.agx): the vanilla CastTarget state our cast states copy has only the enter event
  BeginCastLeft (removed in ours) and the exit event CastEnd: nothing in the graph puts effects on the left hand.
- **verified** (Starfield.esm): the test spell ArtifactPowerSolarFlare_Spell 002C5A59 has ETYP 00013F43 =
  LeftHand (EQUP 00013F42 RightHand, 00013F44 EitherHand, 00013F45 BothHands); effect 002C5A81, casting art
  ARTO 000C17B5 ArtifactPowerSolarFlareCastingFX_AO (FXAttachNode.nif, particles\powers\solarflarecasting.psfx
  on its AttachPoint), projectile 002C778A.
- **supported hypothesis**: the glow is this LeftHand power's casting art, placed on the left hand by the spell's
  slot (or by an art path that does not ask the casting caster). Test: a copy with ETYP RightHand
  (stance_plugin MAGIC_TEST_SPELL, S2S_TestSpellRight, not built into the installed plugin yet).

## 2026-12-10 Spell weapon game 4 (qasmoke, 15:37-15:40): own casting clips, right-hand test spell
- Installed: S2SStances.esm with S2S_TestSpellRight (1200083C in game, ETYP RightHand), uCastSpellRight =
  1200083C, the spell weapon pack with Skyrim's own casting clips, and the S2SMagic fragment listing them.
- **verified** (Creation Kit index, before the fragment change): the index lists none of our S2S_MRh_* clips, in
  any folder; they are found through the SAM fragment's clip list only. The fragment now lists the spell weapon's
  copies too (cast_pack.fragment_files extra_dirs).
- **verified** (shots from behind, 2 casts, and from the front, 1 cast): the legs stay in Skyrim's wide stance
  through charge, ready and release, the body turns side-on as in Skyrim, and 3.5 s after the release the stance
  is the drawn magic stance again (game 3's straight-legged post-cast pose is gone). Log: Charge / Ready / Release
  taken, request 1200083C accepted, SpellFireRightHand.
- **verified** (same shots): with the RightHand copy no glow shows on the left hand at any point; the release flash
  starts by the right hand beside the head. No glow shows on the right hand during the charge either.
- **supported hypothesis**: the left-hand glow of game 3 was the vanilla spell's LeftHand slot; the casting art
  (ARTO 000C17B5) is not shown for the right-hand copy at all. Where the game attaches casting art (and whether it
  does for a RightHand spell) is still **unresolved** (Ghidra: not found yet). Converted Skyrim spells will carry
  their own slot and art.

## 2026-12-10 Spell weapon game 5 (qasmoke, normal 3rd-person camera, burst capture ~110 frames/s)
- **Correction of game 4**: the release does NOT start at the right hand. Every frame from 3.33 to 3.72 s
  (about 8 ms apart, from behind) shows the projectile appear first beside the LEFT hand, which the release clip
  swings out and down (3444 ms), then cross behind the helmet to the right side (3485-3494 ms) and fly on to the
  target (3.62 s). Game 4's shots were too far apart and caught it only once it was on the right.
- **verified**: with the RightHand copy (1200083C, request accepted, SpellFireRightHand) the projectile still
  launches from the left hand. So the hand glow went away with the slot change, but the launch point did not move.
- **supported hypothesis**: the launch point comes from the caster's MagicNode choice (ActorMagicCaster slot +0x78
  = 0x1417455d0 picks L/R by the source byte +0x254), not from the spell's equip slot; the caster we cast through
  is the left one, or its source byte says left. Next: read which caster the plugin's right-hand request uses and
  what +0x254 holds for it.
- **verified**: the stance holds through the whole cast and returns after (same as game 4).

## 2026-12-10 Spell weapon game 6 (qasmoke, tfc camera front-right of the character, burst capture)
- Seen: with the camera in front, the projectile first shows (3421-3430 ms) just behind the RIGHT shoulder (the
  one with the blue patch) at head height, while the release swings the left arm out to the other side.
- This disagrees with game 5's back view (first seen at the left hand). One world point cannot be at both, so the
  launch point depends on the camera (with tfc the aim comes from the free camera; game 5 used the normal
  third-person camera), or one of the two views is misread. **Correction of game 5**: "launches from the left
  hand" is downgraded from verified to **unresolved**.
- **verified**: the stance holds through the cast and returns after, also from the front.

## 2026-12-10 Spell weapon game 7 (qasmoke, tfc camera straight in front, the character facing it)
- **verified** (every frame 3.29-3.52 s, about 12 ms apart): the release clip thrusts the RIGHT hand forward, palm
  open, and swings the left arm out to the side; the projectile appears at 3441 ms on the character's LEFT side,
  by the left hand at chest height, then flies off. Same as game 5's back view.
- **Correction of game 6**: its front-right view was misread (the body is side-on there and the sides are hard to
  tell apart). The launch is from the left hand, with the RightHand spell copy (1200083C) and the right-hand
  request.
- So the hand glow went with the spell's equip slot (game 4), but the launch point did not: it comes from the
  caster. Next: find which caster the plugin's right-hand cast goes through and what its source byte (+0x254,
  read by 0x1417455d0) holds.

## 2026-12-10 Why the right-hand spell leaves the left side: the caster's cached hand node
- **verified** (S2SCombat.log 15:45:41-44, the plugin's own fires of 1200083C): the caster's node was
  'NPC R MagicNode [RMag]', but the one in the 1st-person 3D (actor +0x568 = false, so the lookup asked +0x558 for
  flag true; 145 nodes), about 0.3 m from the 3rd-person RMag. On 12-08 in third person +0x568 was true and the
  3rd-person node was used.
- **verified** (Ghidra, Starfield 1.16.244): 0x1417455d0 returns caster +0x1C8 when set and only looks the node up
  when it is 0; 0x141745710 (caster vtable +0x80, its only reference) is the one place that zeroes it. So the 3D
  of the first lookup stays in use. In game 5 the view went to first person once (shot sw5_cam3).
- **supported hypothesis**: the projectile seen by the left side in games 5 and 7 left the 1st-person skeleton's
  right hand, which in third person sits beside the body, not the visible right hand.
- **unresolved**: what actor +0x568 is exactly (the decompiled player vtable slot at 0x144cbbcd0 +0x568 is a
  sub-object's, not the actor's); whether it reads false while tfc is on.
- Fix: the plugin clears caster +0x1C8 before each hand request and fire (hand_cast.h refreshes_magic_node, unit
  test magic_node_looked_up_again) and logs on each request which 3D the node is in. Not yet tested in game; the
  game must restart for the DLL.

## 2026-12-10 Spell weapon game 8 (fresh start, node cache cleared per cast, normal 3rd-person camera, from behind)
- Installed S2SCombat.dll A947F369 (cache clear + node log), iCastLog 400 -> 4000. Game restarted, coc qasmoke,
  tgm, spell weapon equipped, third person before the first cast.
- **verified** (log 16:10:34.584): request 1200083C accepted; "hand node 'NPC R MagicNode [RMag]' in the
  3rd-person 3D". The game fired it itself on SpellFireRightHand (16:10:36.935).
- Seen (every frame, about 10 ms apart): a flash at left-shoulder height by the swung-out left arm at 3481-3530 ms,
  nothing visible 3539-3593 ms, then the ball above the right side of the helmet at 3605 ms, flying on to the aim.
- **unresolved**: whether the left flash and the ball are one projectile (hidden by the body between) or two things
  (e.g. a release flash placed elsewhere and the projectile from the right hand). The node is only logged at the
  request; the game's own fire reads the cache later. A front view, or a log of +0x1C8 at the fire, will tell.

## 2026-12-10 Spell weapon game 9 (owner's front view, the character facing the camera, new DLL)
- **verified** (log 16:13:12 and 16:13:30): both requests found 'NPC R MagicNode [RMag]' in the 3rd-person 3D.
- **verified** (every frame 3.38-3.64 s, about 20 ms apart): the right hand thrusts forward, palm open; the ball
  appears at 3444 ms beside the helmet on the character's LEFT, at head height, and bursts close by.
- So the 1st-person node cache was real but is not the whole cause: with the 3rd-person right-hand node cached at
  the request, the ball still starts on the left, by the head. **unresolved**: what the game's own fire (on
  SpellFireRightHand) launches from: the cached node, a lookup redone after a clear, or a point that is not the
  hand node at all for the player in third person (the cast 0x141758740 reads the node; its other inputs are not
  read yet).
- Next (offline): read 0x141758740's launch point in Ghidra; log at the fire the cached node (+0x1C8), its world
  position, both wrists and the player's heading, so the side is computed instead of read off shots.

## 2026-12-10 The cast's launch point in the exe; a launch log
- **verified** (Ghidra, 0x141758740 the cast): the launch point is the caster's hand node (vtable +0x78) world
  position (+0xB0 / +0xB8), else the actor's; for a projectile spell it goes to 0x14175db40, which builds the
  launch data with it (0x1402d0620: origin x, y, z first, then the cell) and calls 0x141b3bd50 (supported
  hypothesis: the projectile launch, 6 callers) at 0x14175df17. Nothing on that path swaps the origin for the
  player; whether the launch itself moves it is **unresolved**.
- Added: the plugin routes that one call through a logger (offset hook, checked for the E8 call to 0x141b3bd50
  first) and logs each launch within 4 m of the player: the origin and the player's 3rd-person LMag / RMag /
  L_Wrist / R_Wrist, each as metres right / forward / up of the player in the player's frame (hand_cast.h
  body_offset, unit test launch_side_in_body_frame). One cast then says which side the projectile starts on, and
  whether it starts at the right-hand node. Not yet run in game.

## 2026-12-10 Spell weapon game 10: the launch log (S2SCombat.dll 220182FD, normal 3rd-person camera)
- Launch hook installed (the bytes at +175DF17 were the call to 0x141b3bd50).
- **verified** (log 16:23:07-16:23:09): request 1200083C found RMag in the 3rd-person 3D; at the fire
  (SpellFireRightHand 16:23:09.795) the launch point was right -0.39 forward -0.38 up 0.97 m of the player
  (heading 359 deg). The 3rd-person L_Wrist was right -0.34 forward -0.33 up 1.02, LMag right -0.35 forward -0.34
  up 0.88; R_Wrist right +0.18 forward +0.70 up 1.08, RMag right +0.17 forward +0.83 up 1.13. The projectile
  starts by the left hand, 1.3 m from the right-hand node.
- **supported hypothesis**: at the fire the lookup ran again (the cache emptied after the request) in the
  1st-person 3D, whose RMag sat within 0.13 m of the 3rd-person LMag in the 15:45 log. The launch point (the
  origin into the projectile launch) is the node position, so the projectile is not moved after the launch.
- Fix: the plugin wraps the caster's lookup (vtable slot 15, checked to be 0x1417455d0): for the player's hand
  casters with the camera not in first person, a node outside the 3rd-person 3D is replaced by that hand's
  3rd-person node and cached (hand_cast.h use_third_person_node, unit test
  third_person_node_replaces_first_person_one); each replacement is logged. Not yet run in game.

## 2026-12-10 Spell weapon game 11: the 3rd-person node swap (S2SCombat.dll E94597CA) did not take
- Both hooks installed (slot 15 was 0x1417455d0). **verified** (log 16:32:31-16:32:34): the launch point was again
  by the left hand (right -0.41 forward -0.36 up 0.97; 3rd-person LMag -0.36 -0.32 0.87, RMag +0.20 +0.81 1.12),
  and the swap never logged.
- **verified** (Ghidra): the cast 0x141758740 takes the origin from the caster's vtable +0x78 (the hooked slot),
  node +0xB0/+0xB8, else the actor's position; 0x14175db40 passes it unchanged through 0x1402d0620 to the launch
  0x141b3bd50. The other caller of 0x14175db40, 0x14175d170, aims from the head and the target and is not this
  path. Only one copy of each hand node shows under the 3rd-person root, so the 3D walk is not fooled by a
  1st-person skeleton hung below it.
- **unresolved**: which check let the left-hand node through (the camera read as first person, or the actor /
  source bytes). The wrap now logs every player hand-node lookup (hand, camera state index, node name, whether
  it is in the 3rd-person 3D, its place in the player's frame) for the next run.

## 2026-12-10 Spell weapon game 12: the launch does not come through the caster's hand-node lookup (S2SCombat.dll BE471083)
- **verified** (log 16:41:21-16:41:24): every player hand-node lookup returned the 3rd-person RMag, with camera state
  20 (kThirdPerson) and first person false, so the game 11 wrap had nothing to replace. The launch (16:41:24.352,
  right -0.40 forward -0.37 up 0.97, by the 3rd-person LMag) came before the fire's two right-hand lookups (.365),
  and no hand lookup ran between the request (16:41:21.875) and the launch. The game 11 hypothesis (the 1st-person
  node looked up again at the fire) is **wrong** for this launch.
- **verified** (Ghidra): the node lookup 0x1417455d0 picks its name by the source byte (0 -> 0x145e89db8, 1 ->
  0x145e89dc0, else 0x145e89db0); the aimed cast 0x14175d170 aims from the 0x145e89db0 node in the actor's vtable
  +0x560 3D (not the hand node), and is called from 0x141758740 (+1758906), 0x141757660 and 0x141746460. Its call
  into the projectile cast 0x14175db40 is at +175DAF5; the hand cast's own is at +1759FEF.
- **supported hypothesis**: this spell's launch goes through the aimed cast, whose origin falls back to a point by
  the left hand. Not yet shown which branch gives that point.
- Fix: both calls into 0x14175db40 are wrapped (bytes checked); for the player's left / right caster in third person
  the origin (argument 5) becomes that hand's MagicNode in the 3rd-person 3D (hand_cast.h
  launches_from_third_person_hand / hand_magic_node, unit test launch_moves_to_third_person_hand). Each cast logs
  the path, the old origin and the new one. Not yet run in game.

## 2026-12-10 Spell weapon game 13: the ball starts at the right hand (S2SCombat.dll 248F8A26)
- All three hooks installed (both projectile cast calls had the expected bytes).
- **verified** (log 16:48:28.775): the cast went through the aimed cast (0x14175d170); its origin was right -0.38
  forward -0.39 up 0.98 (by the left hand) and was moved to the 3rd-person RMag at right +0.14 forward +0.84 up 1.13;
  the launch log shows the projectile launched there. This also confirms the game 12 hypothesis: this spell's launch
  goes through the aimed cast.
- **verified** (burst from behind, 3512-3757 ms): the ball first shows on the character's right, by the outstretched
  right hand, and flies to the target; in games 4-9 it started beside the helmet on the left.
- Still open: the aimed cast's left-hand fallback itself (which branch gives that point) is not traced; first
  person is not checked; the vtable +0x78 wrap from game 11 never acted and only logs now.

## 2026-12-10 Spell weapon, first person (owner's casts, S2SCombat.dll 248F8A26)
- Owner: in first person (no hand animations yet) the spell "comes from the middle, maybe slightly to the left".
- **verified** (log 16:51:30-16:51:41): every first-person cast went through the aimed cast (source 1, first person
  true), origin left as the game gave it: right -0.08..-0.14 forward +0.33..+0.37 up 1.49-1.73 m, in front of the
  eye, slightly left of centre. It agrees with what the owner saw.
- Fix: in first person the origin becomes the hand's node as the caster's own lookup (vtable slot 15, cache +0x1C8
  cleared first as slot 16 does) finds it in the view's 3D, used only when it is outside the 3rd-person 3D
  (hand_cast.h hand_launch, unit test launch_moves_to_third_person_hand). Third person unchanged. Not yet run in game.

## 2026-12-10 Spell weapon game 14: first person from the 1st-person hand node (S2SCombat.dll A35D240B)
- Driving note: after ~10 s idle the spell weapon relaxes (WPN_Unarmed_ReadyToRelaxed, weaponSheathe); the next
  press only raises it (weaponDraw, no cast request). A short tap first, then the held cast, casts.
- **verified** (log 17:00:16-17:00:18): the request found RMag in the 1st-person 3D; at the fire (aimed cast) the
  origin moved from the eye point (right -0.10 forward +0.36 up 1.59) to the 1st-person RMag at right +0.08
  forward +0.40 up 1.59.
- **verified** (burst, first person, 3221-3466 ms): the ball appears just right of the screen centre and a little
  below it, then flies to the target; before, it started left of centre. It is not at the visible right fist, which
  is drawn low on the right of the screen.
- **supported hypothesis**: the 1st-person arms are drawn with their own field of view, so the hand node's world
  position does not project where the fist is drawn. Not checked: the FOV settings, or the arms' render camera.

## 2026-12-10 Spell weapon, first person: owner's 16 casts (S2SCombat.dll A35D240B)
- Owner: in first person the ball "is not coming from the same point each time".
- **verified** (log 17:07:04-17:07:20, 16 casts, body heading 0 throughout): in the player's frame the start point
  was the same within 2 cm on 15 casts (1st-person RMag right +0.06..+0.08 forward +0.36..+0.40 up 1.58-1.60),
  once 21 cm lower (17:07:17, up 1.38). The game's own aimed-cast origin was equally steady (right -0.09..-0.11
  forward +0.33..+0.36 up 1.59).
- **supported hypothesis**: the aimed-cast origin is the camera; the 1st-person RMag then sits ~0.17 m right of it
  and only ~0.04 m in front, beside the head and outside the view (the huge glow at 3221 ms in game 14). The ball
  first shows where its flight enters the view, which depends on the aim, so it looks like a different start
  each time. Not checked: the camera position at the fire, or the aim of each cast.

## 2026-12-10 First-person casting: the 1st-person graph, its events and the arms' FOV (offline)
- **verified** (Starfield - Animations.ba2, the graphs extracted with fo4sf.ba2): first person has its own graph
  chain, Human_1stPersonRoot.agx → 1stPerson_Melee.agx → 1stPerson_MeleeActions.agx. Its actions machine idles in
  a state named "None" (MeleeActions.agx's is "Idle") and has a CastTarget state playing
  `_1stperson\animations\common\casttarget.af`, the template for our states (scripts/magic/cast_pack.py VIEWS).
- **verified** (humanrace.txt, the generated subgraph table): the unarmed weapon's 1st-person row has the flags
  `01 00 01 00` (3rd person: `01 00 00 00`) and its own folders (`_1stperson\...\melee\unarmed`, `...\melee\common`);
  so the spell weapon's 1st-person clips need their own SAKD/STKD/SRAF entry (scripts/armor/stance_plugin.py
  first_person_weapon_rows).
- **verified** (owner's first-person casts, game 14 and the 16-cast run): the S2S_Cast* events the plugin sends did nothing in
  first person; the vanilla 1st-person graph has no state for them.
- **supported hypothesis** (Ghidra, Starfield.exe md5 0a73ecdc…, IAnimationGraphManagerHolder::NotifyAnimationGraph
  0x140f09f60): the notify asks the holder for one manager (vtable +0x18) and sends the event to that one only; in
  first person that is the 1st-person graph. So the same S2S_Cast* events reach the new 1st-person states.
  Not run in game yet.
- **verified** (Ghidra): `fFPGeometryFOV:Camera` (string 0x144c44dd0) is registered (0x14016db10, 0x143986e30) with
  the same default as `fFPWorldFOV:Camera` (85), and its value (0x145f274b0) has no reads; fFPWorldFOV's value
  (0x145f27450) is read by the camera code. So no separate arm FOV is in play by default.
- **verified** (vanilla `_1stperson\...\casttarget.af`/idle read back with CALUMI against the 1st-person rig, in the
  rig's own `Camera` bone frame): the idle R_Wrist sits 0.175 m right, 0.13 m down, 0.333 m ahead of the camera;
  that is where game 14's 1st-person RMag was logged relative to the eye, and where the fists are drawn.
- **Correction** of game 14's and the 16-cast entry's hypotheses ("the arms are drawn with their own FOV", "RMag sits
  beside the head, outside the view"): both are wrong by the above. The ball started at the RMag of the vanilla
  fists pose (inward of the fist, ~0.36 m ahead), which projects just right of centre; the drawn fists are lower and
  further out. With Skyrim's 1st-person casting clips the right wrist (RMag's parent) is moved to the casting hand,
  so the start point follows the drawn hand without an FOV conversion or a camera offset (unresolved until run).

## 2026-12-10 First-person casting clips (offline build, not run in game)
- New: hkx_to_af `--first-person` (Skyrim `_1stperson\...\skeletonfirst.hkx` → Starfield `_1stperson\...\skeleton
  .nif/.rig`, no foot plant) and retarget `first_person=True`, which anchors each hand to the camera bone: Skyrim's
  hand position in its Camera1st frame, scaled by the camera heights (0.97), is put into Starfield's Camera frame
  and reached by two-bone IK (src/fo4sf/retarget.py camera_anchor; test_retarget).
- **verified** (C:\Modding\work\s2s\fp_cast_stage, cast_pack.py `--first-person`, 5 casting clips, 0 failed; read
  back): right-wrist error to Skyrim's camera-relative hand 0.08 m before anchoring, 0.00 after (release peak
  0.04 m, the arm's reach). In the camera frame the ready loop's wrist is 0.27 right, 0.21 down, 0.45 ahead (31°
  right, 25° down: inside an 85° view, lower right); the release's palm (R_Middle1) reaches 0.20 right, 0.08 down,
  0.69 ahead (~16° right, ~6° down), as in Skyrim.
- **verified** (spell_weapon_pack.py `--first-person`): 19 1st-person spell-weapon clips (equip, unequip, idle and
  flavours, walk/run, sprint) written, 0 failed, under `_1stperson\animations\melee\s2s_magic\right`.
- The plugin's launch log now gives the launch point in the camera root's own frame and, in first person, the
  1st-person `Camera`, wrists and MagicNodes in that frame (Game.cpp LaunchReport; xform local_point,
  test_xform), so the next run shows where on screen the ball starts.
- Unresolved until run in game: that the 1st-person graph takes the S2S_Cast* events; that the drawn right hand
  charges and releases; that the ball leaves the drawn fist at the same screen spot each cast. Left hand not built.

## 2026-12-10 First-person casting, game 15: the drawn right hand casts and the ball leaves its palm (S2SCombat.dll D1700BB7)
Installed (owner: "yes"; the earlier game closed first): the 59 first-person files, 1stperson_meleeactions.agx and the
fragment's clip list into "S2S Magic Nodes" (the installed MeleeActions.agx kept: the rebuild differed only in five
state GUIDs), S2SStances.esm with the two 1st-person spell-weapon rows into "S2S Stances", the DLL, and the Creation
Kit's GenerateAnimInfo over S2SStances.esm (185 s; 799 AnimationFileData files against 797) mirrored into
"S2S AnimInfo". Backups: C:\Modding\work\s2s\backup_fp_cast_20261210_1747. Launched through MO2, coc qasmoke, first
person, spell weapon 1200083A drawn; four held casts (2.5 s) each after a short tap; full-screen bursts (~17 frames/s).
- **verified** (shot 18:10:18): drawn in first person, both hands come up open-palmed in Skyrim's magic-ready pose
  (the 1st-person spell-weapon idle); before, the fists.
- **verified** (log 18:10:21-18:11:27, 7 casts): S2S_CastRightCharge, S2S_CastRightReady and S2S_CastRightRelease
  "taken by the graph" in first person (before: not taken); the release clip's SpellFireRightHand arrived each time
  (~0.18 s after the release), so the 1st-person release clip plays and carries the fire event.
- **verified** (bursts A-D): the right hand curls while charging, holds in the ready loop and pushes forward on the
  release; the ball shows at the drawn right palm and flies to the crate.
- **verified** (launch log, new camera fields): all 7 launch points at the 1st-person RMag, in the camera root's frame
  (x right, y forward, z up) +0.151..+0.152, +0.719, -0.134..-0.136 m: the same spot within 2 mm each cast; R_Wrist at
  +0.18, +0.60, -0.17. Projected with the plain 85° view (2560x1440) that point falls on the drawn palm in every burst
  (A_release.png, ABCD_fire.png in C:\Modding\work\s2s\fp_game_shots). So the world FOV is the arms' FOV: no
  conversion and no camera offset needed (confirms the correction above).
- **verified** (log): the camera root sat at right -0.00 forward -0.05 up 1.67 in the player's frame; the game's own
  aimed-cast origin was right -0.27 forward +0.44 up 1.39 (moved to RMag as before).
- Seen, not this task's: a short tap (0.12 s) also casts (Charge, then Release before Ready; the game fires); the
  left hand shows only its fingers low on the left in the stance (left hand not built yet); no hand glow while
  charging (the spell has no hand effect).

## 2026-12-10 Left hand: built through the native left-hand weapon path (not run in game yet)
Owner: "Can we try the left hand now, we're probably have to take how we added left handed weapons to achieve it".
Branch claude/left-hand-casting (from claude/fp-cast-anims-7f830e 4ed27d21). docs/magic/README.md "Left hand".
- **verified** (installed S2SStances.esm, read back): the right spell weapon's ETYP is BothHands (00013F45, the
  Cutlass's), so the left copy needs its own slot; it gets LeftHand as the native left blade's records do.
- **verified** (rebuilt S2SStances.esm against the installed one): only additions (S2S_AnimMagicLeft 01000839,
  S2S_SpellWeaponLeft 0100083B, S2S_TestSpellLeft 0100083D, 785 -> 795 race entries, the old ones in order).
- **supported hypothesis**: the drawn set follows the right-hand weapon's keywords only, so the left rows may go
  unused; the casting states (S2S_MLh_*) are found through the fragment whatever the stance.
- Unresolved: everything in game (equip, button, cast moves, launch from LMag, first person).

## 2026-12-10 Left hand, game 16: both views cast from the left hand (S2SCombat.dll DE85205D)
Installed (owner: "Yes"; the earlier game closed first): S2SStances.esm with the left records into "S2S Stances",
the 132 left clips, both graphs with the S2S_MLh_* states and the fragment into "S2S Magic Nodes" (the graphs checked
first: a right-only rebuild equals the installed ones, GUIDs aside), the DLL, and GenerateAnimInfo over S2SStances.esm
(205 s; 809 AnimationFileData files against 799, the 10 new ones all naming s2s_magic\left) into "S2S AnimInfo".
sLeftEquipWeapon = 0x1200083B for the run, 0x0004F760 again after. Backups:
C:\Modding\work\s2s\backup_left_cast_20261210_2005. Launched through MO2, qasmoke, right spell weapon 1200083A
drawn, `/` (iLeftEquipKey).
- **verified** (log 20:17:34): the left equip put 1200083B into LeftHand (the right one re-equipped into RightHand, its
  slot set to RightHand in memory), no dual stance asked; GetEquippedWeapon(0) = 1200083A, (1) = 1200083B; the plugin's
  poll: "right hand holds one ..., left hand holds one".
- **verified** (log): right mouse (SecondaryAttack) while drawn is the left hand's cast key: S2S_CastLeftCharge /
  Ready / Release taken by the graph in both views, the release clip's SpellFireLeftHand arrives (~0.2 s after the
  release), the game fires the left caster's spell (002C5A59, the spell it holds for the left hand). The first press
  only drew the weapon (sheathed after ~10 s idle; the right hand does the same): a tap first, then the held cast.
- **verified** (first person, 5 casts, log + bursts L2-L4): the drawn left hand charges, holds and pushes forward;
  the ball leaves the left palm. Launch points at the 1st-person LMag in the camera's frame -0.134..-0.144 right,
  +0.733..+0.739 ahead, -0.041..-0.054 up (within ~1.3 cm); the right hand's (game 15) +0.15, +0.72, -0.13.
- **verified** (third person, 2 casts, log): the launch moves to the 3rd-person LMag (0.50-0.64 m left of the body,
  0.43-0.62 ahead, 1.22-1.44 up).
- **verified** (burst L5, from behind): in third person the left arm swings out to the side on the release (the hand
  ~0.6 m left at shoulder height) instead of thrusting forward; the ball starts there and curves in toward the aim.
- **supported hypothesis**: the drawn set follows the right weapon only, so with the right spell weapon drawn the
  S2S_MLh_* tags are not found in s2s_magic\right and fall back to melee\unarmed\player, cast_pack's --upright-body
  set (made for Starfield's straight-legged idle), whose arm correction against the chest's side-on twist swings the
  left arm outward. Not checked offline yet.
- **verified** (log): the right hand still casts with the left spell weapon on (charge, ready, release from RMag).

## 2026-12-11 Left hand, game 17: the left cast in the magic stance (each spell weapon folder holds both hands' casts)
Owner on game 16's third-person burst: "the left cast isnt from the magic scombag stance and is just standing".
spell_weapon_pack.py now writes every built hand's five casting clips into each spell weapon folder (5338f1a2);
rebuilt, the 227 installed files came out byte-identical (fragment included: it already listed every hand's tags in
every folder) and 40 new files (the other hand's clips in the four folders) were added to "S2S Magic Nodes"; no
Creation Kit run (our S2S_ tags are found through the fragment). Owner: "yes". Launched through MO2, qasmoke, both
spell weapons on (sLeftEquipWeapon = 0x1200083B for the run, 0x0004F760 again after), third person.
- **verified** (burst M1, from behind): through charge, hold and release the body stays low on bent knees and turned,
  Skyrim's casting stance (game 16: straight legs); on the release the left arm thrusts forward and the ball appears in
  front of the body.
- **verified** (log, 6 third-person releases): the launch moves to the 3rd-person LMag in front of the body (right
  -0.24..+0.19, forward +0.82..+0.92, up 1.08..1.27; game 16: 0.50-0.64 m out to the left), SpellFireLeftHand each time.
  This confirms game 16's hypothesis: with the right spell weapon drawn the S2S_MLh_* tags were looked up in
  s2s_magic\right and fell back to cast_pack's upright set.
- The owner took over with a gamepad during the run (log: device 2 PrimaryAttack / SecondaryAttack / Jump); the
  first-person recheck was not done by Claude (first person's clips did not change except for the added copies).

## 2026-12-11 Spell weapon locomotion: Starfield's walk / run loops carry root motion, ours had none
Owner after game 17: "when moving around in third person with the spells drawn in the combat stance, the characters
legs start moving wierd and will not continue moving in the direction".
- **verified** (CALUMI read-back of Starfield - Animations.ba2, melee\unarmed\player): the third-person loops move the
  player through a Root track: Ready_WalkForward Root (0, 0, 0) -> (0, 2.91, 0) m in 81 frames, Ready_JogForward
  -> (0, 6.01, 0) in 49, Ready_WalkLeft -> (-2.59, 0, 0) in 74, Ready_WalkForward_Start -> (0, 2.25, 0); COM stays put.
  The game log of the owner's run shows StartMotionDriven 37 times while moving.
- **verified**: our copies (spell_weapon_pack, hkx_to_af --no-root-motion) have no Root track at all (62 tracks
  against vanilla's 66). The module doc's "the vanilla loops are in place" was wrong (corrected there).
- **verified**: the 1st-person loops (_1stperson\...\unarmed\walkforward.af, runforward.af) have no Root track; first
  person stays in place.
- Fix: the third-person walk / jog / run / sprint clips are converted with Skyrim's motion data
  (skyrim_anim_extract.py -> animationdatasinglefile.txt and behaviours; hkx_to_af --motion-data, found automatically):
  mag_walkforward 1.21 m per 48-frame loop (0.75 m/s; vanilla 1.08), mag_runforward 2.93 m per 20 frames (4.4 m/s;
  vanilla jog 3.7), mag_walkleft -1.04 m, mag_walkbackwardright (0.75, -0.75). Draw, stance and casting clips stay in
  place. **unresolved** until in game: whether the speed follows the clips (Skyrim's slower walk, faster run) or
  Starfield scales them, and whether the vanilla start / stop / turn clips (still from melee\unarmed) blend cleanly.

## 2026-12-11 First-person dual wield: what Skyrim and Starfield have, and the first build (offline, not run in game)
Owner: "first person dual wield to work like skyrim". Read offline, nothing installed or run.
- **verified** (Skyrim SE `Skyrim - Animations.bsa`, `meshes\actors\character\_1stperson\animations`, 751 clips): the
  1st-person dual clips are dw1hm1hmidle, dw1hm1hm_attackright, dw1hm1hm_powerattack, dw1hm1hm_specialattackpower,
  dw1hm1hmblockidle, dw1hm1hmblockbash / bashintro / bashpower, dw_1stp_turnleft / right, dw_attackpower{forward, stab,
  left, right, back, knifeslashcombo}, dw_sprintforwardsword, dw{walk,run}{forward,back,left,right}_attackright,
  dw_recoil*; plus 1hm_attackleft* / 1hmlefthand_*. No 1st-person dual equip or block-intro clip.
- **verified** (Skyrim `_1stperson\behaviors\1hm_behavior.hkx`, scripts/armor/behavior_dump.py): dual idle
  DW1HM1HMIdle; the right hand's attack AttackRight_State (1HM_AttackRight); the left hand's LeftHandAttack_State plays
  DW1HM1HM_AttackRight (walking / running variants DWWalk* / DWRun*_AttackRight) at leftWeaponSpeedMult;
  attackStartDualWield plays DW1HM1HM_PowerAttack; the player's dual power attacks are DW_AttackPowerForward /
  Stab / Right / Left (NPCs: DW1HM1HM_SpecialAttackPower).
- **verified** (Starfield `1stPerson_MeleeActions.agx`, `Starfield - Animations.ba2`): the 1st-person melee graph has
  its own combo (MeleeAttackCombo: MeleeAttack_A / B / C, InAir_A), MeleeAttackPower_A / B, MeleeAttackSprint, the
  Blocking blend tree; it takes MeleeAttackStart, MeleeAttackPowerStart, MeleeAttackSprintStart, BlockStart /
  BlockStop: the same events S2SCombat sends (sAttackEvent / sPowerAttackEvent). 1stPerson_Melee.agx has no
  MeleeAttacks subgraph (the 3rd-person ring/BFCO graph has no 1st-person counterpart).
- **verified** (generated humanrace.txt): 1st-person Weapon rows name no player archetype; the one-handed ones are
  [] / [AnimZeroG] x AnimOneHanded (+ AnimKnife / AnimSword / AnimSword+AnimTwoHandBlock), folders
  `_1stperson\animations\melee\onehanded[\sword...]`, then melee\common, common. 1st-person rows do match actor
  keywords (the AnimZeroG rows), so the player's S2S_StanceDual keyword can pick a 1st-person entry (**supported
  hypothesis** until seen in game).
- **verified** (Starfield `_1stperson` skeleton rig): it has Weapon and WeaponLeft under C_Chest, like the 3rd-person
  one; but it lists Weapon (14), R_HandIk (15), L_HandIk (16), WeaponLeft (17) BEFORE L_Wrist (28) and R_Wrist (36).
  retarget placed held bones only when their hand came first in the rig, so in any 1st-person clip the weapon bones
  stayed off the hands (no effect on the casting clips: those hold no weapon). Fixed: retarget.held_order runs the pass
  with held bones after their hands (test: test_weapon_listed_before_its_hand_is_still_held; 3rd-person output
  unchanged, its order is the rig's own).
- **unresolved**: whether the left blade shows in first person. All the plugin's left-weapon code (native LeftHand
  equip, left copy, LeftWeaponFollow, hand records) finds WeaponLeft in Player3D(), the 3rd-person 3D. New read-only
  log line in the left-equip report: "1st-person 3D: under WeaponLeft: ...; under Weapon: ..." (FirstPersonHandNodes)
  says whether the game hangs the LeftHand model under the 1st-person skeleton too.
- Built (offline): S2SStances.esm gets 8 first-person Dual entries (the 4 one-handed 1st-person rows, zero-g too, with
  S2S_StanceDual, folder `_1stperson\animations\melee\s2s_stances\dual` first); its report differs from the installed
  one only there. scripts/armor/fp_dual_pack.py converts the Skyrim clips into that folder under the vanilla
  one-handed names (table DUAL_FP; decisions.md 2026-12-11).

## 2026-12-11 First-person dual wield, game 18: the Dual clips play with two different weapons (S2SCombat.dll 986D1DC7, S2SStances.esm 52C9FBC2)
Owner: "Can we install and test". Installed (backup C:\Modding\work\s2s\backup_fp_dual_20261211_1148): the esm rebuilt
from this branch merged with claude/left-hand-casting (record for record the installed one + 8 first-person Dual rows),
the DLL from the same code, the 12 clips into SkyrimMelee_LoreRim_dual_stance_v3 (new `_1stperson` folder), Creation
Kit AnimInfo (817 entries; the Dual folder listed under 1stPerson_Melee.agx). qasmoke, first person, shots in
C:\Modding\work\s2s\fp_dual_game_shots.
- **verified** (log): with a different weapon in each hand (Cutlass 0026D8A5 right, RescueAxe 0004F760 left, native
  LeftHand equip) the game hangs the LeftHand model under the 1st-person skeleton's WeaponLeft too: "1st-person 3D:
  under WeaponLeft: WeaponLeft >Weapon >>RescueAxe_Fixed". So the native left weapon needs no plugin work to show in
  first person. With the same weapon in both hands (RescueAxe x2) the game builds no left model and the plugin's clone
  goes on the 3rd-person body only: 1st-person WeaponLeft empty.
- **verified** (shots, cutlass_rescueaxe_*.png): with the Cutlass + RescueAxe both blades show in first person, the
  idle is not the vanilla one (arms low, blades at the screen edges) and in the attacks the left fist swings the axe
  across to the right: Skyrim's left-hand attack (slot B). The 1st-person Dual rows keyed on the player's
  S2S_StanceDual keyword do work.
- **unresolved**: with RescueAxe in both hands the arms kept the vanilla idle and attacks, also after a sheathe / draw
  and a coc reload. That run's stance re-equip logged "unequip 0004F760: refused" (the weapon was never re-equipped
  with the keyword on); the Cutlass was equipped with the keyword already on. **Supported hypothesis:** the
  1st-person set is picked at a real equip.
- **Correction / verified** (owner): the view pitching and turning during those attacks was the owner's own input,
  not the clips (their Camera bone has no keys; C_Head / C_Neck / COM / C_Spine2 turn < 0.1 deg).
- Owner asked for the hands before and after attacking (before_attack.png, after_attack.png, attack_burst_2.png):
  - **verified** (shots): before the attack the arms were in Starfield's own one-handed pose and the left axe lay
    sideways under the open left hand (WeaponLeft where the vanilla clip leaves it; the plugin's grip follower works
    on the 3rd-person 3D only). **Supported hypothesis:** that was the lowered "relaxed" idle (relaxed_idle.afx, not
    replaced) after standing a while; after the attacks the Dual idle plays.
  - **verified** (shots + clip): in the Dual idle and most of the attacks the hands are below the screen; only the
    blades show. The converted Idle puts R_Wrist 0.235 m right, 0.282 m down, 0.283 m ahead of the Camera bone
    (L_Wrist -0.239, -0.297, 0.276): ~45 deg below the view centre, against a half vertical FOV of 27.3 deg (85 deg
    horizontal at 16:9). The casting ready hand sat ~25 deg down and showed. Whether Skyrim's own dual idle shows the
    fists (another arms FOV or camera point) is **unresolved**.
- **supported hypothesis** (owner's Skyrim dual-wield shot, 2026-12-11; Skyrim's own clip measured): Skyrim's
  dw1hm1hmidle has the hands 0.24 m right, 0.29 m ahead, 0.29 m below Camera1st (the conversion kept that within
  1 cm), yet in Skyrim the fists show at the bottom edge, 0.44-0.50 of the half-width out and 0.88 of the half-height
  down. Both fists (and their out/down ratio) fit a view point 0.31-0.35 m behind Camera1st at Starfield's 85 deg;
  an arms FOV alone would need ~125 deg. Starfield's 1st-person arm reaches 0.51 m from the shoulder, the full 0.7 m
  would need 0.62: retarget.camera_anchor(view_back) keeps each hand's distance and puts it on that line of sight
  (same screen place and look, drawn larger). fp_dual_pack VIEW_BACK = 0.33. Projected offline (16:9, 85 deg): the
  Dual idle wrists at x +0.42 / -0.43, y -0.89 / -0.95 (before: +-0.9, -1.9 to -2.1, off screen). Wide swings now
  meet the arm's reach on some frames (largest gap 0.15 m, dw1hm1hm_powerattack; before 0.08). Not in game yet;
  the casting clips keep view_back 0.

## 2026-12-11 First-person dual wield, game 19: the fists show as in Skyrim (view_back 0.33)
Owner: "Yes, install and test". Only the 12 clips swapped (same names; esm, AnimInfo and DLL as game 18; old clips in
C:\Modding\work\s2s\backup_fp_dual_clips1_*). qasmoke, Cutlass right, RescueAxe left (native LeftHand equip), shots
g19_*.png in C:\Modding\work\s2s\fp_dual_game_shots.
- **verified** (g19_dual_idle.png): after the first attack the Dual idle shows both fists at the bottom of the screen
  holding the blades upright, as the owner's Skyrim shot (offline projection said y -0.89 / -0.95).
- **verified** (g19_attacks.png): the attacks play on screen: the right arm sweeps the cutlass across, then the left
  fist brings the axe across (Skyrim's left-hand attack), back to the Dual idle.
- **verified** (log): the 1st-person 3D's WeaponLeft holds the RescueAxe again; stance re-equip "unequip refused",
  "equip done" as in game 18, and the Dual clips still played (so the refused unequip does not explain the
  RescueAxe-twice case).
- Still seen: before the first attack the arms are in Starfield's own one-handed pose with the left axe loose under
  the open hand (g19_before_attack.png), as in game 18.

## 2026-12-11 First-person dual wield: the twisted left fist, and the vanilla idles before the first attack
Owner, after game 19: "look at the left hands fingers and grip ... the left hand almost looks backwards or twisted";
and fix the pose before the first attack. Shot: g19_left_hand_twisted.png (the axe handle across the outside of the
fingers, the padded back of the glove on the inner side).
- **verified** (offline, game 19's Idle.af): inside each hand the clip was a perfect mirror (the weapon at the same
  grip, the fingers at the same places, mm); but the whole left hand was rolled 159 deg about the handle against the
  right hand mirrored across the view (blades 2 deg apart).
- **verified** (Skyrim, skeletonfirst.hkx and the 1st-person clips): Skyrim's own fists mirror each other within 6 deg
  in dw1hm1hmidle. Its 1st-person skeleton holds Shield in the left hand at another rest turn than the 3rd-person one
  ((0.5, -0.5, 0.5, 0.5) against (0.579, -0.579, 0.406, 0.406)), and its 1st-person clips move Shield and Weapon
  inside the hands. LEFT_WEAPON_AXES (calibrated on the 3rd-person Shield) is therefore wrong in first person; on
  dw1hm1hmidle the left weapon mirrors the right exactly when Shield takes the right weapon's axes
  (skeletonmap.LEFT_WEAPON_AXES_FP = WEAPON_AXES, 0 deg).
- **verified** (offline, all 12 clips): with those axes Skyrim's 1st-person clips still turn Shield half a turn about
  the blade in some clips (sprint, turns, most attacks: the aimed left hand 178 deg from Skyrim's own left hand; a
  blade looks the same either way). retarget(first_person) now aims each hand by whichever blade roll keeps it nearer
  Skyrim's hand (BLADE_HALF_ROLL): every clip's left hand is now 25-26 deg from Skyrim's (the right: 23-26 deg, as
  before), the idle and sprint fists mirror within 0-6 deg; the weapons stay within 1.7 cm of their grip.
- Before the first attack: 1st-person `melee\onehanded` has relaxed_idle, idle_flavor01-07, equip (and walk/run/sneak,
  pitch, block reactions) besides the replaced slots; the game-19 shot was taken 4 s after the draw. fp_dual_pack now
  also gives relaxed_idle and idle_flavor01-07 the Dual idle, and equip Skyrim's 1st-person 1hm_equip (no dual draw
  in Skyrim; the left fist holds its weapon). **Supported hypothesis** that one of these was the pose seen; walk / run
  / sneak stay vanilla (Skyrim's 1st-person walk cycles are one-handed). New file names in the Dual folder: AnimInfo
  must be regenerated. Not in game yet.

## 2026-12-11 First-person dual wield, game 20: the left fist mirrors the right, the Dual pose from the draw on
Owner: "Yes, install and test". The 21 clips of d168d8fc installed in the Dual folder (old ones in
C:\Modding\work\s2s\backup_fp_dual_clips2_1231, with the S2S AnimInfo before), the Creation Kit's AnimInfo run again
(817 entries; Relaxed_Idle, Idle_Flavor01-07 and Equip now listed for the 1st-person Dual folder) and copied in.
qasmoke, Cutlass right, RescueAxe left; shots g20_*.png in C:\Modding\work\s2s\fp_dual_game_shots.
- **verified** (g20_fists.png): the left fist is the mirror of the right: fingers round the handle, the back of the
  glove outward (game 19: rolled ~160 deg, the handle across the outside of the fingers).
- **verified** (g20_drawn_before_attack.png, g20_after_15s_30s.png): 4 s after the draw, before any attack, the Dual
  idle plays; it stays at 15 s and 30 s standing (no fall back to Starfield's one-handed pose). Which of relaxed_idle /
  idle_flavor* game 19 showed is still not known (both are replaced now).
- **verified** (g20_attacks.png): the attacks as in game 19, back to the Dual idle.
- **verified** (g20_sheathe_draw.png): holding R sheathes (a tap of R does not, it is WeaponReadyReload); the draw plays
  Skyrim's 1hm_equip (the right hand draws the cutlass across, the axe rises in the left fist below the screen), then
  the Dual idle.
- Still vanilla: walk / run / sneak, unequip, block reactions, look up/down (pitch) clips.
- Owner: "take more pictures during the attack, I think at the very end the wrist is twisting weird". Dense bursts
  (~18 shots/s, g20_attack_a_all_frames.png, g20_attack_a_end_twist.png): **verified** at the end of MeleeAttack_A
  the left axe comes back up head-inward and the wrist rolls it into the idle's place over ~0.25 s.
- **verified** (offline, clips3): the clip has no jump (max 7 deg per frame on the left wrist) and ends within 12 deg
  (about the handle) of the idle; but MeleeAttack_A is Skyrim's ONE-handed 1hm_attackright (what Skyrim's 1st-person
  behaviour plays for a right-hand attack when dual wielding): its left hand is empty, turns up to 50 deg about our
  handle from the idle mid-clip and rolls back over the last 12 frames (frames 27-39: 50, 45, 33, 18, 2 deg). Our left
  hand follows Skyrim's within 25 deg there, so the roll is Skyrim's empty hand, made visible with a weapon in it
  (and on screen with view_back). The other attacks start and end within 3 deg of the idle; mid-swing the left hand
  rolls 120-140 deg about the handle in B, C and the power attacks (Skyrim's motion too).
- Owner pointed at the swing's follow-through (1.52-1.74 s of the burst, g20_attack_a_right_wrist_fold.png): the
  RIGHT hand folds back at the wrist against the sleeve. **verified** (offline, the wrist's bend against its rest seat
  in the forearm, roll about the forearm left out): MeleeAttack_A's right wrist peaks at 124 deg (Skyrim's own
  1hm_attackright: 61; our clip before view_back, game 18: 71; Starfield's vanilla 1st-person meleeattack_a: 79).
  Cause: camera_anchor's re-aimed arm (view_back moves the wrist) kept the hand's world turn. Neither vanilla nor our
  clips key the forearm twist bones (R_Wrist_Twist*).
- Fix (retarget.camera_anchor bend_margin_deg, WRIST_BEND_MARGIN_DEG = 15): past 15 deg of extra bend the hand rides
  with the forearm. Offline (clips4), max wrist bend R/L: MeleeAttack_A 71/26 (was 124/26), C 102/87 (133/87),
  Sprint attack 71/61 (126/68), B 39/134 (74/167), power B 57/81 (60/117); the idle unchanged (43/43, same screen
  place), the grips within 1.7 cm. Still high and not from view_back: the left wrist in B (134) and the right in C
  (102) were as high before it (game 18: 127 / 106); not compared with Skyrim's own yet. Not in game yet.

## 2026-12-11 First-person dual wield, game 21: the right wrist after the swing
Owner: "Yes, install and test". The 21 clips of d51567e7 installed (same names, AnimInfo unchanged; the game-20 clips
in C:\Modding\work\s2s\backup_fp_dual_clips3_1257). qasmoke, Cutlass right, RescueAxe left; bursts ~18 shots/s.
- **verified** (g21_right_wrist_before_after.png): through the follow-through of the right swing the hand stays in
  line with the forearm; the fold-back of game 20 (1.58-1.74 s) is gone.
- **verified** (g21_left_swing_wrist.png): the LEFT swing (MeleeAttack_B, after A in a combo) folds the left wrist back
  at its end (2.70-2.76 s) as the axe swings up past the right: the left wrist's 134 deg peak measured offline, there
  before view_back too (127). Not compared with Skyrim's dw1hm1hm_attackright yet.
- Owner: "Yes, fix it" (the left wrist at the end of the left swing). **verified** (offline, dw1hm1hm_attackright, the
  left wrist's bend): Skyrim's own peaks at 95 deg; our retarget following Skyrim's hand 99; turning the hand to aim
  the blade 119; with camera_anchor's re-aim 134. The 15 deg camera_anchor limit measured against the aimed bend, so
  the aiming's +20 passed.
- Fix (retarget, first person only): FP_WRIST_OVER_SKYRIM_DEG = 10: the aimed hand bends the wrist at most 10 deg more
  than following Skyrim's hand would, and camera_anchor keeps that cap (bend_caps). Offline (clips5), max wrist bend
  R/L: B 39/109 (was 39/134), C 77/79 (102/87), A 62/26 (71/26), sprint attack 48/47 (71/61), power A 39/43 (39/67),
  power B 48/59 (57/81); idle, screen place, grips (<= 1.7 cm) unchanged. Cost: in the capped frames the blade no
  longer points as Skyrim's: against the game-21 clips the blade direction moves at most 15-49 deg (right) and
  37-67 deg (left) in the fastest frames of the attacks. Not in game yet.

## 2026-12-11 First-person dual wield, game 22: the left wrist cap in game
Owner: "Yes" (install and test 689a54a1). The 21 clips installed (same names; the game-21 clips in
C:\Modding\work\s2s\backup_fp_dual_clips4_1312). qasmoke, Cutlass right, RescueAxe left; combo and power attack filmed.
- **verified** (g22_left_swing_end_zoom.png, g22_left_swing_before_after.png): at the end of the left swing the fist
  still turns its knuckles to the camera (Skyrim's own wrist bends 95 deg there), but the axe handle now stands up over
  the fist instead of tipping back past it; the fold is smaller, not gone.
- **verified**: the combo plays right swing, left swing, back to the Dual idle; the right swing's follow-through stays
  straight (as game 21). The swing arcs show no visible jump from the capped frames.
- Correction (owner, on g22_left_swing_end_zoom.png: "none of that really is fixing what I'm talking about"): what
  looked wrong at the left wrist is its **roll** about the forearm (a twist), not its bend; the bend limits above
  measure bend only. **verified** (clips5, roll of L_Wrist against its rest seat about the forearm axis): Dual idle
  left -70 deg, right +70; left swing (B) down to -97; sprint attack right up to 131. Vanilla first person: idle left
  +18, right +45; meleeattack_a left -15..+9, right 13..65. No clip (vanilla or ours) keys L/R_Wrist_Twist(1,2), so
  the whole roll shows at the wrist skin.
- Fix: retarget.forearm_takes_roll (fp_dual_pack: --wrist-roll-max 30): past 30 deg the forearm turns about its own
  axis by the excess and the hand turns back, so the wrist's place and the hand's world rotation do not change.
  Offline (clips6): every wrist's roll within +-30 in all 21 clips; blades, grips (<= 1.8 cm), bend and the idle's
  screen place unchanged from clips5 (blade direction 0 deg). Not in game yet; the cost is a turned forearm/elbow.

## 2026-12-11 First-person dual wield, game 23: the wrist roll moved into the forearm
Owner: "Yes" (install and test 3edb0fc2). The 21 clips installed (same names; the game-22 clips in
C:\Modding\work\s2s\backup_fp_dual_clips5_1328). qasmoke, Cutlass right, RescueAxe left; combo filmed.
- **verified** (g23_left_swing_twist_zoom.png, same moments as the owner's crop of game 22): at the end of the left
  swing the sleeve now turns with the glove (its pad faces the camera like the back of the glove); the cuff no longer
  wrings between them. The fist and axe sit where they did.
- **verified** (g23_idle_compare.png): the Dual idle looks as before; the gloves and grips unchanged.
- unresolved: how the turned forearm looks at the elbow (off screen in these shots).
- Same game, the owner took the spacesuit off ("so we can see the hands"); combo filmed again (g23b_*.png).
  **verified**: with bare arms both wrists visibly bend too far: the right wrist folds down with skin creases through
  the follow-through of the right swing (2.20-2.37 s), the left is cocked back with the knuckles to the camera at the
  end of the left swing (3.25-3.31 s). In the left swing's wind-up (2.98-3.04 s) the left fingers are open, not round
  the handle. One shot before filming caught a non-Dual pose with both weapons floating away from the hands
  (g23b_bare_floating_weapons.png; what played there unresolved).
- Owner (on g23b_bare_left_swing.png): "its almost like it stops following through and starts bending and twisting".
  **verified** (offline, forearm direction in the camera's frame vs Skyrim's): camera_anchor's IK kept Starfield's
  elbow plane, so the forearm pointed up to 107 deg off Skyrim's in 1hm_attackright's follow-through (f22-30) and 40-50
  deg off at the end of the left swing; and the wrist limits (WRIST_BEND_MARGIN_DEG against the old seat,
  FP_WRIST_OVER_SKYRIM_DEG) then held the hands 95-106 deg off Skyrim's aim (1hm_attackright R 95, dw1hm1hm_powerattack
  L 106, 1hm_equip R 98): the hand stopped following the swing.
- Fix (fp_dual_pack: --follow-forearm): two_bone_ik takes a pole; camera_anchor puts the elbow on the side where the
  forearm points as Skyrim's (forearm within 2-12 deg of Skyrim's through the right follow-through); the old wrist
  limits are off in this mode and retarget.limit_wrist_bend cuts only bends past FP_WRIST_BEND_MAX_DEG = 85, before
  the weapons are re-seated. Offline (clips7): every hand within 3 deg of Skyrim's aim except the two the 85 deg limit
  cuts (left swing L 21, dw1hm1hm_powerattack R 48); wrist bend max 85 (was 109); roll within +-30; grips <= 1.7 cm;
  the idle's screen place unchanged; elbows below the camera (none higher than before). Not in game yet.

## 2026-12-11 First-person dual wield, game 24: the arms follow through
Owner: "Yes" (install and test 78b4a96e). The 21 clips installed (same names; the game-23 clips in
C:\Modding\work\s2s\backup_fp_dual_clips6_1407). qasmoke, suit off by console (player.unequipall), Cutlass right,
RescueAxe left; combo and power attack filmed.
- **verified** (g24_right_swing_before_after.png): through the right swing's follow-through the whole forearm now
  sweeps across to the left with the hand in line; in game 23 the forearm stayed up and the wrist folded down.
- **verified** (g24_left_swing_before_after.png): at the end of the left swing the arm sweeps to the right with the
  fist in line and the axe level; in game 23 the fist was cocked back with the knuckles to the camera.
- unresolved: the left fingers still look open in the left swing's wind-up (2.92-2.97 s), as in game 23.
- Owner (on g24_left_swing_before_after.png): "Look at the grip". g24_left_grip_zoom.png, **verified**:
  (1) at the start of the left swing (2.92-2.97 s, the cross-fade from MeleeAttack_A into B) the axe is out of the
  left hand, its handle inside the forearm, the fist empty. Offline: a 50/50 blend of A's locals with B's first frame
  puts WeaponLeft 2-9.5 cm off the grip (Weapon 20-30 cm), each clip alone <= 1.7 cm: the weapon nodes hang off
  C_Chest and blend apart from the hands. supported hypothesis: the game cross-fades in local space as measured.
  The plugin's LeftWeaponFollow (left model moved onto L_Wrist) only acts on the third-person 3D.
  (2) during the left swing the left fingers are half open. Offline: MeleeAttack_A (Skyrim's 1hm_attackright, whose
  left hand is empty) keeps the left fingertips 4.8 cm off the idle fist for the whole clip; B starts 3.8 cm open
  and closes by its end (Skyrim's own fingers).
- Owner (crop of 3.08 s and 3.20 s of the left swing): "the wrist here and the shot before it are very different".
  **verified** (offline, per-frame turn of the left hand in world): ours turns 61 then 51 deg per frame at
  MeleeAttack_B f9-f10 (about 140 deg over 0.1 s), and Skyrim's own NPC L Hand in dw1hm1hm_attackright turns the same
  (15 31 31 10 5 6 12 15 30 61 51 28 ...; ours 16 31 31 10 5 7 12 16 30 61 51 28 ...); likewise dw1hm1hm_powerattack
  (65 at f17 in both). Not a blade-roll flip of ours: the left hand follows Skyrim's whip of the hand at that moment.
  unresolved: whether it reads the same in Skyrim's own first person.
- Fixes for "Look at the grip" (built, offline only): (1) every first-person dual clip holds both hands' fingers at
  dw1hm1hmidle frame 0 (retarget.hold_pose, fp_dual_pack FIST_FROM): left fingertips now <= 0.1 cm off the idle fist
  in every clip (A was 4.8 cm, B 3.8 cm at its start); wrists and weapons-in-hand unchanged against clips7 (0.00 cm,
  <= 0.1 deg). (2) S2SCombat: bLeftEquipGripFirstPerson (default 1) moves the game's left model in the 1st-person 3D
  from WeaponLeft onto L_Wrist at the left grip, as bLeftEquipGrip does in the 3rd-person 3D. **verified** offline: the
  clips hold WeaponLeft at that grip in every frame (worst 1.7 deg / 1.2 cm; plugin left_grip() = skeletonmap.LEFT_GRIP
  to 4 decimals), so inside a clip nothing moves; only the cross-fades change. Not done: the right weapon (20-30 cm off
  halfway through the A->B blend, mostly off screen); the game finds its attach node "Weapon" by name.
- Casting session (2026-12-11) asked whether the 1st-person left-grip pin acts on the left spell weapon
  (S2S_SpellWeaponLeft 0x1200083B, Cutlass template): it would have (the follower ran on any native left weapon). The
  1st-person rig (fp_skeleton.rig) has no MagicNode bone, so 'NPC L MagicNode [LMag]' that the cast reads most likely
  comes with the weapon's model (supported hypothesis), which the pin moves. Now skipped while left_spell_ is set
  (combat::follow_call, test_left_copy follow_calls); a model held from before is let go of. The 3rd-person pin is
  unchanged (it already ran in the casting session's game tests).
- Game 25 (clips8 + S2SCombat da02fa03; qasmoke, bare arms, cutlass right, rescue axe left), **verified**: the log
  shows "left equip (1st person): left model 'S2SL_Weapon' (RescueAxe_Fixed) moved from WeaponLeft to L_Wrist at the
  grip: ok"; the drawn idle holds both weapons in closed fists; through the combo's left swing the axe stays in the
  left fist with the fingers wrapped round the handle, including the A->B cross-fade (2.92-2.98 s), where game 24 had
  the fist empty and the axe beside the forearm (g25_left_grip_before_after.png). Left spell weapon not tested here.
- Owner after game 25: the left grip "changes" mid swing (crop 3.17 -> 3.23 s) and "the right arm is like bending when
  it swings now". **verified** offline (clips8 = installed):
  (1) the follow_forearm pole put the elbow on the far side of the reach line where Skyrim's forearm direction asked
  for it: the right arm in the left swing had its hand rolled ~150 deg on the forearm (Skyrim ~75), and the pole
  crossed the reach line in several attacks, flipping the elbow's side half a turn between frames (forearm up to
  79-155 deg in one frame). (2) forearm_takes_roll did not unwrap the roll: passing +-180 flipped the forearm ~120 deg
  in one frame (right arm, left swing, f8). (3) the left hand in the left swing kept Skyrim's aim while its forearm
  lagged: the grip changed 62-70 deg in one frame (Skyrim's own hand turns 61 deg there, its forearm 26).
  Changes: the elbow's side now comes from Skyrim's bend plane (its hinge axis; FOLLOW_PLANE), swings at most 25 deg
  per frame about the reach line (POLE_TURN_MAX_DEG), and the upper arm is turned by matching its direction and hinge
  axis (_arm_turn) instead of one shortest turn; the roll is unwrapped; WRIST_ROLL_MAX 30 -> 60 (vanilla right wrist
  up to 65); the hand's turn away from Skyrim's pose is smoothed over 2 frames (HAND_SMOOTH). Results (clips10 vs
  clips8): forearm turn about its length mostly 0-22 deg (was 67-237, wrap included); left swing right arm: hand roll
  24-47 deg, forearm <= 11 deg/frame; left grip's fastest change 70 -> 47 deg/frame (the rest is Skyrim's strike);
  grips <= 4.3 deg / 1.7 cm; worse: both-hands attack left hand 83 deg in one frame (was 65; Skyrim's forearm jumps
  63 there). Starfield's twist bones are procedural (hkx_to_af: the rig's non-Default bones), so Skyrim's
  ForearmTwist keys cannot carry over. Not seen in game yet.
- Game 26 (clips10 = d2fffff4 installed; qasmoke, bare arms, cutlass right, rescue axe left; combo filmed every ~55 ms;
  backup of the clips8 files in C:\Modding\work\s2s\backup_fp_dual_clips8_1531). **verified** in game: the idle and the
  right swing are unchanged to the eye, both weapons stay in closed fists, no arm flips. **unresolved**: the left
  swing still ends with the left wrist curling the axe up and back between two frames (3160 -> 3215 ms; game 25 the
  same at 3172 -> 3227), the owner's "it like changes". Offline that frame is Skyrim's own strike (its hand turns 61 deg
  there); supported hypothesis to check next: in Skyrim the hand has left the screen by then, ours is still in view.
- Owner after game 26: is Skyrim's left hand already off screen when ours curls? **verified** offline
  (dw1hm1hm_attackright, both hands seen from Skyrim's view point 0.33 m behind Camera1st and from Starfield's Camera,
  half FOV 42.5 x 27.3 deg): the left hand sits at the same screen angle as Skyrim's in every frame (within 1 deg); it
  reaches the bottom edge at f14 (pitch -29) and goes on down (-56 at f19). The axe is what differs: within 10 deg of
  Skyrim's up to f11, then 19, 28 (f12-13, hand on screen), 42-85 (f14-22, hand off screen). Skyrim's axe follows the
  hand down and out of view; ours stays pointing up, so it is still in view at the bottom edge (game 26, 3269 ms). The
  cause is the 85 deg wrist bend cap (FP_WRIST_BEND_MAX_DEG): our forearm points up to 35-52 deg off Skyrim's there, and
  matching Skyrim's axe needs a 93-164 deg bend (Skyrim's own wrist: 72-95). Without the cap the axe stays within 10 deg
  of Skyrim's all the way. Following Skyrim's forearm direction instead (FOLLOW_PLANE off) keeps the bend at 75-106 but
  brings back forearm twists of 114-206 deg in other clips (right swing, left swing's right arm), so it is not the fix.
- Owner after game 26: "at the end of the swing, for both left and right, the position at the wrist changes and looks
  weird and wrong compared to the rest of the swing". **verified** offline (both arms seen from the two cameras, drawn
  per frame): at the end of the right swing our right forearm stood straight up from below the screen while Skyrim's
  comes across from the lower right, so the wrist bent 26 -> 85 deg to lay the blade across (Skyrim's wrist holds).
  Cause: relative to the camera Starfield's 1st-person shoulder sits ~10 cm lower and 7 cm further back than Skyrim's
  (arm lengths match within 2 cm), so no elbow position can point the forearm as Skyrim's (best case 31 deg off in the
  idle). Changes: with follow_forearm the collarbone turns (at most 45 deg, SHOULDER_TURN_MAX_DEG; not reached) so the
  shoulder sits toward Skyrim's place, and the elbow's side swings up to 60 deg from Skyrim's bend plane toward the side
  that points the forearm as Skyrim's (FOLLOW_DIR_MAX_DEG). Offline: forearm off Skyrim's idle 33 -> 9 deg, right swing
  median 31 -> 11, its wrist bend at the end 85 -> 58 max; blades on screen within the same few degrees; forearm turn
  about its length up to 89 deg (was 48) in the right swing. Left swing: its wrist still reaches 85 (Skyrim's own: 80-95).
  Tried and dropped: holding the hand on the forearm at the idle's offset (blades 30-40 deg off Skyrim's in whole swings
  and in the block). clips11: grips <= 4.4 deg / 1.6 cm; MeleeAttack_C right hand 67 deg in one frame (was 51).
- Game 27 (clips11 = d0b82714 installed; backup of clips10 in C:\Modding\work\s2s\backup_fp_dual_clips10_1610; same
  setup and filming as game 26). **verified** in game: the right forearm now comes across from the lower right through
  the end of the right swing and the wrist stays far straighter there (2105-2320 ms against game 26's 2110-2324); the
  idle unchanged to the eye. **unresolved**: the end of the left swing still flicks the axe up and back (3210 ms) and
  then lays it across a twisted wrist (3266 ms), as in game 26. Offline Skyrim's own left wrist bends 80-95 deg and
  rolls up to -83 there; ours bends to the 85 cap.
- Owner after game 27 (two crops of the left swing: mid swing the axe lies flat in a straight grip; ~55 ms later the
  hand has rolled over, palm toward the camera, axe head up behind the fist). **verified** offline: our left hand's
  turn, seen from the camera, stays within 3-22 deg of Skyrim's own left hand through the whole swing (calibrated on
  dw1hm1hmidle; f12-13, the crop: 17, 14), so the roll-over is Skyrim's own motion (its hand turns 61 deg in one frame
  at f9-10 and rolls to -83 deg on the forearm). Also **verified**: Skyrim's 1st-person clips hold the Shield node in
  the left hand at a fixed turn per clip, not animated within a clip: 0 deg (about the blade) against the dual idle in
  dw1hm1hmidle and dw1hm1hm_powerattack, 180 in dw1hm1hm_attackright and dw_sprintforwardsword, 159 in
  1hm_attackright, dw1hm1hmblockidle and 1hm_equip (the right Weapon node: 0 or 21). Our left weapon stays pinned at the
  idle's grip and takes the roll nearer Skyrim's hand, so it never spins in the fist between clips.

## 2026-12-11 First-person dual wield: Skyrim's own left swing, filmed (owner: "Load into Skyrim and see")
Skyrim SE vanilla (SkyrimSE.exe through Steam's launcher, no mods, no FOV set in Skyrim.ini / SkyrimPrefs.ini), coc
qasmoke from the main menu, iron sword right, iron war axe left (player.equipitem 00013790 0 left), first person,
right then left attack, full-screen burst (sky_fp K_*; C:\Modding\work\s2s\fp_dual_game_shots\
skyrim_vs_ours_left_swing.png against game 27).
- **verified** (Skyrim `_1stperson\behaviors\1hm_behavior.hkx`, hkbClipGenerator flags @115): no 1st-person
  attack clip is mirrored (flags 0 or 16 everywhere; DW_AttackRight plays DW1HM1HM_AttackRight unmirrored).
- **verified** (footage): Skyrim's left swing winds up out of view at the lower left, the fist rises to the top-left
  of the screen, sweeps across the upper half with the axe lying flat across the top of the fist (head trailing to the
  left, knuckles up), and leaves at the right edge at mid height, the axe still lying across. The view itself tilts
  and turns with the swing (no mouse input was sent). Ours (game 27) shows the axe already raised at the top-left at
  the start, sweeps at mid height, then stands the axe up behind a hand turned palm-to-camera at the upper right.
- **Correction:** the earlier entries' "ours stays within 3-22 deg of Skyrim's hand on screen" compared both against
  the offline view model (view point 0.33 m behind Camera1st, 85 deg, fitted on the owner's Skyrim shot). In game
  Skyrim's hand is ~20 deg higher through the sweep than that model puts it, and the view moves with the attack, so
  the model does not describe what Skyrim shows. **unresolved:** whether Skyrim's view follows Camera1st's keys (ours
  has none) or another camera; what view point and arm FOV Skyrim renders the arms with.
- **verified** (offline, same as above): the left weapon sits in Skyrim's hand at a fixed turn per clip about its
  handle (0 in the idle, 180 in DW1HM1HM_AttackRight); our plugin pins the axe at the idle's grip, so in the swing
  our axe head points the other way from Skyrim's.

## 2026-12-11 First-person dual wield: Skyrim's first-person view measured (owner: "Yes", match the footage)
Skyrim SE vanilla, qasmoke, iron sword + iron war axe, `sgtm 0.1`, a left and a right attack filmed full-screen
(sky_fp L_*, RR_*; Skyrim's client area 1920x1080 at the screen's origin, borderless).
- **verified** (footage, phase correlation of the ceiling band against the clip): the room turns with Camera1st's
  keys. dw1hm1hm_attackright's camera yaw (-9 then +10 deg) matches the left swing's shift to 0.9 px rms over 157
  shots at 374 ms per clip frame (0.1x of 30 fps would be 333: the left hand plays slower, leftWeaponSpeedMult
  supported hypothesis), 668 px per tan(yaw) on a 960-wide view: Skyrim's world FOV 71.4 deg horizontal (16:9).
  The right attack played 1hm_attackrightdiagonal (8.2 px rms; 1hm_attackright 26.9, other clips 48-67), not
  1hm_attackright: Skyrim's 1st-person right attack has that variant too.
- **verified** (behaviour flags, above): no 1st-person clip is mirrored.
- Fit (fists marked on a grid, ~20-30 px each): left fist dw1hm1hm_attackright f7-f11, right fist
  1hm_attackrightdiagonal f14-f16 (its timing left free: ~0.75x the yaw-fitted rate, the yaw too small to lock).
  View point at Camera1st (+-0.08 m ahead/behind), 0.06-0.08 m lower, arms hFOV 60-75 (flat minimum; 71.4 taken, the
  world's): 40-43 px rms; the old model (0.33 m behind at 85 deg) 136 px on the left swing alone. Eye at the camera
  bone's rest place fits better than at its moved place (1hm_attackrightdiagonal moves Camera1st 8.7 cm down): right
  18 against 52 px. **supported hypothesis**: Skyrim draws the arms from Camera1st's rest place, 8 cm lower, at its
  world FOV, turning with Camera1st.
- Converter (retarget.camera_anchor view_up / view_fov, fp_dual_pack VIEW_BACK 0, VIEW_UP -0.08, VIEW_FOV 71.4 / 85):
  each wrist goes where Skyrim's hand shows, on Starfield's screen at 85 deg, at its distance from Skyrim's view
  point; past the arm's reach it comes nearer along the same line of sight (_within_reach). Offline (wrist on
  Starfield's screen against Skyrim's hand node on Skyrim's, 960-wide px, median / max): idle 0/0, B left 5/21, A
  right 2/6, power forward 11/21 and 1/2, stab 2/11 and 7/23, sprint power 3/11 and 4/21; C (dw1hm1hm_powerattack)
  24/36 left, 37/41 right (unresolved). Every target reached (<= 0.1 mm).
- Not done: Skyrim's left weapon sits in the hand at a per-clip turn about its handle (180 deg in the left swing);
  our plugin holds the axe at the idle's grip, so the axe head still points the other way in the swing.
- Correction (casting session's question, 2026-12-11): the dual-wield hand rules in shared retarget code had been
  changing the first-person casting clips since claude/left-hand-casting (mrh_precharge / mrh_release: right fingers
  up to 18 mm, WEAPON and R_Wrist up to 10 deg; HandIk / WeaponLeft 3-6 deg in all ten). They now run only with
  retarget(fp_dual=True) / hkx_to_af --fp-dual (fp_dual_pack); a plain --first-person conversion is again the one
  verified in game (**verified** offline: all 10 mrh_/mlh_ clips equal to that branch's retarget, array for array).

## 2026-12-11 Game 28: first-person dual with Skyrim's measured view (owner: "Yes")
clips12 (8452ed3d) installed in SkyrimMelee_LoreRim_dual_stance_v3 (backup C:\Modding\work\s2s\backup_fp_dual_clips11_1750),
qasmoke, bare arms, cutlass right, rescue axe left (plugin: "moved from WeaponLeft to L_Wrist at the grip: ok"); the
three-click combo filmed ~60 ms apart (fp_dual12 T_*; game shots g28_*).
- **verified** (in game): the left swing enters at the top left with the axe flat across the fist, sweeps across the
  upper middle and leaves at the right edge with the axe still flat on top of the fist (2984-3281 ms); no wrist curl
  at the end (games 25-27 curled it up between two frames). The right swing does the same from the right, the blade
  level across the fist, leaving at the left edge (1959-2194 ms).
- **verified** (side by side with the Skyrim footage's idle): both fists below the bottom edge, only the weapons in
  view, at about the same places (left axe ~150 against ~180, right blade ~760 against ~790 px of 960).
- Open: the axe head is on the other side from Skyrim's in the left swing (Skyrim turns Shield 180 deg about the
  handle in that clip; the plugin holds the idle's grip); the third click started no third attack (as in game 26).
  Log: only the startup "Failed to dispatch message to all listeners".
- Correction (owner after game 28: "The wrist issue, the one I flagged this whole time has never been fixed"): the
  view fix did not touch it; my "should take care of most of the wrist curl" was wrong. Measured offline
  (scratchpad anat_bend.py / hand_vs_arm.py; bend from bone positions: forearm, hand, index / middle / pinky
  knuckles, so it means the same on both skeletons): Skyrim's 1st-person fist is always bent toward the palm (right
  swing ~42 deg throughout; left swing 15 -> 31 -> 55 deg), ours is held nearly straight (right 0-25, left -19 -> 3)
  and bends late and fast (left 3 -> 23 -> 52 deg in two frames on screen). Against Skyrim in the camera's frame our
  forearm is 1-15 deg off and our blade 1-14 deg off, but our hand 38-52 deg off, in every clip including the idle.
  **verified** (offline): the weapon sits 28 deg differently in the fist: Skyrim's blade in its hand's frame
  (fingers, thumb side, palm normal) is (0.43, 0.85, 0.30), ours (0.01, 0.99, 0.10). Aiming the blade at Skyrim's
  turns our hand ~40 deg off Skyrim's, so our wrist angle never matches Skyrim's. Keeping the copied wrist joint
  instead (no aim) gives flex 10-23 against Skyrim's 42: also not it.
- Steady wrist (owner: "it doesn't even need to match Skyrim, it just needs to follow through on that swing without
  tilting the wrist weird"): retarget.steady_wrist keeps each wrist's joint (hand against forearm) within 20 deg of
  the clip's first frame and turning at most 6 deg a frame (fp_dual_pack WRIST_HOLD / WRIST_RATE); the arm carries
  the weapon through. Offline (largest wrist turn in one frame while on screen, before -> after): left swing 39 -> 7,
  power attack 33 -> 7, right swing 15 -> 7, stab 14 -> 4; the wrist's whole movement in any attack <= 21 deg; idle
  unchanged. The blades no longer point exactly as Skyrim's at the end of a swing (by design). Not yet seen in game.

## 2026-12-11 Game 29: the steady wrist in game (owner: "Yes")
clips13 (698f1933) installed (backup C:\Modding\work\s2s\backup_fp_dual_clips12_1812); qasmoke, bare arms, cutlass +
rescue axe, the combo filmed ~57 ms apart (fp_dual13; g29_swings_before_after.png against game 28).
- **verified** (in game, left swing 3006-3285 ms): the hand keeps one grip from entering at the top left to leaving at
  the right edge, the axe trailing up and back the whole way; game 28's cock-back of the wrist in the last frame on
  screen (3226 ms) is gone. Right swing (1963-2134 ms): the hand holds one grip across and out at the left edge.
- Idle unchanged. Log: only the startup "Failed to dispatch message to all listeners"; left axe moved to L_Wrist ok.
- Open: the third click starts no third attack; the axe head side against Skyrim's (not needed: owner).
- Owner after game 29: "I think I did like it better before we changed the fov and position, but I like this wrist
  better". fp_dual_pack back to game 27's view (VIEW_BACK 0.33, no view_up / FOV remap) with the steady wrist kept
  (clips14; all 21 report view_back 0.33, view_fov None). Offline with that view, largest wrist turn in one frame on
  screen, before -> after: left swing 43 -> 7, right swing 21 -> 7, power attack 38 -> 7, power forward 19 -> 7,
  stab 10 -> 5; idle unchanged. The measured fit stays in retarget (view_up / view_fov) but is unused.

## 2026-12-11 Game 30: game 27's view with the steady wrist (owner: "Yes")
clips14 (f0bb062c) installed (backup C:\Modding\work\s2s\backup_fp_dual_clips13_1829); qasmoke, bare arms, cutlass +
rescue axe, the combo filmed ~55 ms apart (fp_dual14; g30_left_swing_vs_g27.png, g30_right_swing_all_frames.png).
- **verified** (in game): the idle is game 27's again (both fists at the bottom edge, both weapons upright). Left
  swing (2953-3286 ms): one grip from the top left to the right edge, the axe carried up-left -> upright -> up-right
  by the arm; game 27's bend-back of the wrist with the axe dropping behind the hand (3210-3266 ms) is gone. Right
  swing (1714-2316 ms): one grip, the cutlass carried from the right up and out at the top left.
- Log: only the startup "Failed to dispatch message to all listeners"; left axe moved to L_Wrist ok.
- Owner after game 30: "the sword isn't really swing it's mostly the arm now". The 20 deg hold took the wrist out of
  the swing. Offline (scratchpad swing_opts.py; blade turn summed over the frames on screen, wrist step = largest
  joint turn in one frame, bend = most wrist bend): left swing game 27 499 / 43 / 85, 20-6 354 / 7 / 37, 45-10
  412 / 11 / 50; power attack left 580 / 29 / 79, 386 / 5 / 44, 459 / 11 / 62. fp_dual_pack WRIST_HOLD 45,
  WRIST_RATE 10 (clips15). Not yet seen in game.

## 2026-12-11 Game 31: game 27's view, wrist 45 / 10 (owner: "Yes")
clips15 (ff65d9da) installed (backup C:\Modding\work\s2s\backup_fp_dual_clips14_1837); qasmoke, bare arms, cutlass +
rescue axe, the combo filmed ~57 ms apart (fp_dual15; g31_left_swing_compare.png against games 27 and 30,
g31_right_swing_compare.png against game 30).
- **verified** (in game): left swing (2928-3324 ms): the axe sweeps across flat as in game 27 (3045-3151) instead of
  riding upright with the arm (game 30), then rises up-left and upright as it leaves; game 27's bend-back with the axe
  dropping behind the hand (3210-3266) does not happen. Right swing (1757-2280 ms): the cutlass turns from upright to
  level across the screen and up to the top left, one grip.
- Log: only the startup "Failed to dispatch message to all listeners"; left axe moved to L_Wrist ok.

## 2026-12-11 Out-of-game first-person preview (scripts/armor/fp_preview.py)
Owner: "Do we have a way to render what it will look like out of game, like an animation tool?" - then "Yes" to a
side-by-side preview of game 18 / game 27 / now. The script reads each built .af back through CALUMI against the
game's 1st-person skeleton.rig, poses Starfield's 1st-person skeleton.nif and draws the arms, palm, finger stubs and
the two weapon nodes (a line along each node's +Z) from the Camera bone at 85 deg, builds side by side, as a GIF.
- **verified** (check_idle.png, against game 31's drawn shot): the idle's two weapons and fists land where the game
  draws them (within ~10 px on 640 px); weapon line lengths fitted to that shot (cutlass 0.70 m, axe 0.38 m).
- **verified** (MeleeAttack_B, now): the same course as game 31's footage - the axe flat across mid-swing, then upright
  and tipped right as the hand leaves the screen.
- Found on the way: the .af names the right weapon node "Weapon", the skeleton "WEAPON"; the preview matches names
  ignoring case.
- Limits: no skin or weapon models, no blending between clips, the clip's own frame timing only.

## 2026-12-11 Starfield's own 1st-person melee swings, mirrored to the left hand (preview only)
Owner: "we may just have to look at starfields normal melee swing and build one for the left hand".
- **verified** (CALUMI load_rig vs skeleton.nif): Starfield's 1st-person skeleton.rig rests Camera at
  (0.707, 0, 0, 0.707), the 1st-person skeleton.nif at (0.5, 0.5, 0.5, 0.5); every other bone checked agrees. Vanilla
  clips key Camera, ours do not, so the preview now moves every key onto the nif's rest (else vanilla views turn 90 deg).
- **verified** (nif rest pose): the 1st-person skeleton mirrors across world x = 0: L_/R_ positions match to 1 mm, rest
  rotations one fixed 180 deg turn about local z apart; WEAPON / WeaponLeft the same. fp_preview.mirror_pose mirrors a
  clip exactly (mirrored twice: 1e-5 m off).
- **verified** (preview): vanilla onehanded/ and onehanded/sword/ MeleeAttack_A/B/C play with the blade in the right
  fist (sword A and C diagonal chops, B a flat sweep); the vanilla left hand stays open and reaches to the middle in A.
  Mirrored with the right arm held at our dual idle, the left fist does the same swings opposite
  (left_swing_options.gif). Vanilla clips also key the unused WeaponLeft.
- **unresolved**: how they look in game; nothing built or installed from them.

## 2026-12-11 Left-hand attack from Starfield's sword MeleeAttack_A, mirrored (scripts/armor/fp_mirror_attack.py)
Owner: "Which probably translates the best to the left hand" -> sword A recommended (preview, right arm held at the
dual idle: A's axe kept 12 cm from the cutlass / right hand, C 5 cm, B 2 cm; the left fist on screen 18 / 21 / 10
frames) -> "Yes".
- Built against the game's 1st-person skeleton.rig (87 bones, the sides mirror at rest within 0.1 mm; 68-bone animated
  prefix as our other clips), Camera and the other never-animated bones left out as hkx_to_af does. 39 frames, read
  back within 0.1 mm. Descriptor: vanilla sword A's (WeaponSwing/PreHitFrame 10, HitFrame 15, AttackStateNextAttack
  22, its foley and windows), tag/filename MeleeAttack_B, HitReactionTransferVariable 2 (our B's).
- Staged as clips16 = clips15 with MeleeAttack_B replaced (C:\Modding\work\s2s\fp_dual_stage\clips16); preview
  new_left_swing.gif. **unresolved**: in game.

## 2026-12-11 Game 32: the left attack from Starfield's sword swing A, mirrored (owner: "Yes")
clips16 (a11af1bd: only MeleeAttack_B.af/.afx differ from clips15) installed (backup
C:\Modding\work\s2s\backup_fp_dual_clips15_1859); qasmoke, bare arms, cutlass + rescue axe, the combo filmed ~55 ms
apart (g32_new_left_swing.png, 2872-3482 ms).
- **verified** (in game): the left fist raises the axe up to the top left (2931-3264 ms), chops down across to the
  right (3317) and leaves at the bottom middle (3373), the course the preview showed; the cutlass stays upright in the
  right hand the whole swing. The axe sits in the fist at the idle's grip (the plugin's follower), the black grip end
  below the fist as in the idle.
- Log: the startup "Failed to dispatch message to all listeners" only; left axe moved to L_Wrist ok; the attack's
  events fired.

## 2026-12-11 First-person dual set from Starfield's own clips (fp_mirror_pack.py), plugin grip left_grip_first_person
Owner: "we stop using the Skyrim converted one and go back to starfields actual right hand animation and grip etc with
the left copied". Decision: docs/ai/decisions.md 2026-12-11.
- **verified** (archives): every Dual slot has a Starfield 1st-person clip of the same name under
  melee/onehanded/ (the sword overrides Equip, MeleeAttack_A/B/C, MeleeAttackPower_A).
- **verified** (built clips17, read back within 0.4 mm): the mirrored left grip (WeaponLeft on L_Wrist) is rigid,
  within 0.5 mm / 0.6 deg, in Idle, Relaxed_Idle, MeleeBlock_Idle, Sprint and every attack but Power_A; Starfield turns
  the weapon in the hand (20-25 deg, up to 61 mm) in Idle_Flavor01-07 and TurnLeft/Right, 70 deg in Power_A frames
  3-40. The plugin pins the left model at the rigid grip, so those turns do not show in the left hand.
- **verified** (rig): the mirrored grip is 16 mm / 175 deg from left_grip() (the grip the 3rd-person copy uses):
  without the new constant the left weapon would sit nearly turned round in the fist.
- **verified** (preview, closest approach): with "both" the fists met in Equip (2 cm), MeleeAttackPower (blades 0 cm)
  and MeleeAttackPower_B (fists 1 cm) - Starfield's own left hand comes to the middle there - so those three are
  "right"; the fists then stay 16-32 cm apart. Power_A "both" (a symmetric double strike) keeps the blades 18 cm apart.
  Blades pass close (1-4 cm, one frame) in MeleeAttack_A/B, MeleeAttackSprint, MeleeAttackPower_B, MeleeBlock_Idle
  (crossed guard).
- DLL dll4 (C:\Modding\work\s2s\fp_dual_stage\dll4) built with xmake; tests/test_left_copy_grip.py checks the
  constant against LEFT_GRIP_FP. **unresolved**: in game.
- **Correction** (the casting session, same day): CMake is here - Visual Studio 2022's own (Common7\IDE\
  CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe). All 9 native test programs built and passed with it,
  test_left_copy (the 1st-person pin leaves the left spell weapon alone: follow_call decides before FollowOnto, the
  grip only changes what a pinned model gets) and test_hand_cast included, plus a new check that
  left_grip_first_person() is a rotation ~175 deg from left_grip().

## 2026-12-11 First-person dual: the free arm leaves the view as Starfield's own does (clips18)
Owner: "Can we copy how the other arm leaves the frame?" In Starfield's one-handed attacks the free (left) hand drops
out of the view under the swing and comes back after it; our "right" / "left" slots held it at the idle.
- **verified** (preview, Starfield's clips): the left wrist leaves the view in sword A at frames 15-29, sword C 15-30,
  MeleeAttackPower_B 17-49, MeleeAttackSprint and Equip before/after the strike; in MeleeAttackPower it stays out.
- **verified** (preview): taking Starfield's own free arm frame by frame, with our held weapon in it, swung that weapon
  through the other blade's path: 1 cm apart while on screen in A, C, Equip and the mirrored left swing. Easing
  straight to the stretch's farthest-out pose (4 frames), holding it, easing back: 7-16 cm apart while either blade
  shows. That is fp_preview.leave_frame, used by fp_mirror_pack for every "right" and "left" slot; the fist keeps
  the held fingers and the weapon stays at the held grip (unit test LeaveFrame).
- Rebuilt: Equip, MeleeAttack_A/B/C, MeleeAttackSprint, MeleeAttackPower, MeleeAttackPower_B (clips18, read back
  within 0.3 mm); the "both" slots unchanged from clips17. **unresolved**: in game.

## 2026-12-11 Game 33: Starfield's own first-person dual set, the free arm leaving the view (owner: "Yes")
clips18 (f2fb493f) and S2SCombat dll4 (left_grip_first_person) installed; backup
C:\Modding\work\s2s\backup_fp_dual_clips16_1932 (clips16 + the previous DLL). Launched through MO2, coc qasmoke,
player.unequipall, Cutlass right, RescueAxe left (`/`), first person; the combo filmed ~65 ms apart
(C:\Modding\work\s2s\fp_dual_game_shots\g33_idle.png, g33_right_swing.png, g33_left_swing.png).
- **verified** (g33_idle.png): both fists hold their weapon in Starfield's grip, the left a mirror of the right; the
  axe sits in the left fist (plugin: "left equip (1st person) ... moved from WeaponLeft to L_Wrist at the grip: ok").
- **verified** (g33_right_swing.png): the cutlass rises to the top right and swings down to the left; the axe drops
  out at the bottom left under the swing (2032-2112 ms) and comes back with the cutlass after it (3541-3677 ms).
- **verified** (g33_left_swing.png): the axe rises to the top left and chops down to the bottom middle; the cutlass
  drops out at the bottom right (3004 ms) and comes back after (3610 ms).
- unresolved, seen: while the right arm is out, the cutlass's tip shows as a thin sliver at the bottom edge
  (3004-3541 ms); the held arm's farthest-out pose leaves the long blade pointing up.
- Log: the attacks' preHitFrame / HitFrame fired twice; the third click started no third attack (as in games 26-32).

## 2026-12-11 First-person dual: the free arm on Skyrim's timing, its blade hidden while out (clips19)
Owner asked when Skyrim's other hand moves, then "Yes" to its timing.
- **verified** (Skyrim footage sky_fp/RR_*, L_*; clip dw1hm1hm_attackright): Skyrim's free hand goes during the
  wind-up (clip frames 8-12 of 39, the strike 9-13), is out of view when the strike lands, and comes back after the
  attack ahead of the attacking hand (the free weapon first). Starfield's own free hand only goes with the strike
  (sword A: the strike frames 15-17, the free hand out 15-28).
- leave_frame(strike, back): out `ramp` (4) frames before the strike (strike_frame: the attacking wrist at half its
  top speed), back in view a few frames before the attacking hand returns (back_frame), not for an attacking hand
  that only shows mid-attack (MeleeAttackPower_B). Preview: sword A free arm out 7-29, back 30, the attacking hand
  33; C out 9-29 / 30 / 33; Power_B out 5-48 / 49 / 53.
- **verified** (preview): no frame of Starfield's free arm in sword A/C takes a held blade out of view (its hand is
  empty); with the early exit the cutlass showed at the bottom for frames 8-29. hide_turn: the smallest wrist turn
  that takes the wrist and a 0.7 m blade out of the view, applied while out and eased with the arm (33 deg in A/C).
  Blades 9-16 cm apart while either shows. Rebuilt the 7 "right"/"left" slots (clips19, read back within 0.3 mm).
  **unresolved**: in game.

## 2026-12-11 Game 34: the free arm on Skyrim's timing in game (owner: "Yes")
clips19 (bb38e9fe; MeleeAttack_A/B/C and MeleeAttackPower_B differ from clips18) installed, backup
C:\Modding\work\s2s\backup_fp_dual_clips18_2046; plugin unchanged (dll4). MO2, coc qasmoke, bare arms, Cutlass right,
RescueAxe left, two clicks filmed ~70 ms apart (fp_dual_game_shots\g34_right_swing.png, g34_left_swing.png).
- **verified**: right swing - the axe arm drops out at the bottom left (2080-2188 ms) while the cutlass is still
  rising (1961-2326), before the strike (2326-2411); game 33 dropped it with the strike.
- **verified**: left swing - the cutlass tips to the middle and drops out (2926-2990) while the axe winds up
  (2796-3059), before the chop (3122).
- **verified**: while both arms are out (2411-2650, 3179-3448) nothing shows; game 33 had the cutlass tip at the
  bottom edge (3004-3541 ms there).
- **verified**, not as intended: coming back after the left swing, the axe head shows first (3507), then the axe and
  the cutlass together (3577); the free hand is not ahead in game. The clip ends ~3 frames after the free arm is back
  and the game's blend to the idle brings both in at once. Also between the two swings (2725) both weapons peek in
  during the cross-fade.
- Log: two preHitFrame / HitFrame pairs, the axe on L_Wrist ok.
