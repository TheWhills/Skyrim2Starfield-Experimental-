# Optimization log

Ongoing (AGENTS.md "Keep optimizing"). Every entry: date, agent, what, **measured before / after** (same command,
same input), and the commit. Use the `optimization` label on the issue or PR.

## Baselines (measured 2026-10-09 on the owner's PC; Ryzen 9 7950X3D, RTX 4070 Ti 12 GB, 32 GB)

| What | Command | Measured | Source |
|---|---|---|---|
| Full conversion build, 15 cells / 4,014 models | `scripts/convert_batch.py --cell-json merged.json` (no `--resume`) | 311–373 s | Claude, journal 2026-10-09 |
| Plugin write, 15 cells | `dotnet/PluginSpike` | ~10 s (not timed precisely) | Claude |
| Unit tests (241) | `python -m unittest discover -s tests` | 2.4 s | Claude |
| Deploy + launch + load cell | `research/s1/cycle.ps1` | ~3 min | Claude |
| Parsons route run, 45 routes | `scripts/game/route_run.ps1` | ~2 min per door route (prompt search + console checks) | Claude, in progress |
| Guardian status (one sample) | `guardian.py status` | 1.1 s | Claude |
| Remote usage report, 24 h | `remote_usage.py` | 2.7 s | Claude |
| Local model tokens per task | `guardian.py report` | no data yet (no model) | n/a |

## Candidates (not done; each needs a before/after)
- Build: `--resume` checkpoints (Codex) instead of full rebuilds when only a few models change. The last six
  Claude rebuilds were full (~6 min each) for changes touching 2–118 models.
- Route runs: the prompt search takes up to 9 screenshot+OCR rounds per door; start the tilt from the last
  successful pitch per cell.
- Remote usage: Codex 102 M input tokens in 24 h, 96% cached; Claude 160 M cache reads; Grok 73 M input.
  Long single sessions dominate. Shorter sessions with handoff notes may cut cached-context cost; measure first.

## Entries

### 2026-10-09 Claude: model load without memory mapping (local team)
Before: `lms load qwen3-14b --gpu max` -> LM Studio held 10.5 GB of system RAM for a model fully in VRAM; RAM 88.2%,
the guardian held every request (restrict/block). After: `tools/ai-team/load_model.py` (tryMmap=false,
keepModelInMemory=false) -> LM Studio 5.4 GB, RAM 71.4%, VRAM unchanged (10,890 -> 10,930 MiB). Requests admitted.

### 2026-10-09 Claude: 32K context at the cost of 16K (local team)
OpenCode's own system prompt + tools is ~12K tokens; at 16K context it compacted and re-continued in a loop.
Before: 16K, f16 KV cache, VRAM 10,952 MiB. After: 32K, q8_0 K/V cache + flash attention, VRAM 11,061 MiB (90.1%,
below the 92% restrict level with a resident model). Twice the context for +109 MiB.

### 2026-10-09 Claude: wake remote agents with a fresh session, not a fork
Before: `wake_agent.py` forked Codex's last session; one headless turn reported **5,677,999 tokens used** (the
whole long session history replayed) and, in the default read-only sandbox, could not fix or post anything.
After: default is a fresh session with a short brief pointing at #32 / handoff / AGENTS.md, with workspace-write +
network. `--fork` stays available when the old context is really needed. After (measured): the next fresh-session wake fixed the bug it was briefed on, ran the tests and the guard, and
opened PR #34 using **54,793 tokens** (99% less than the fork's 5,677,999).

## 2026-11-03 skyrim_hairs --diagnose: hair texture conversions and repeated shaping (Claude)
Owner: the Nord / Imperial --diagnose run (48 hairstyles x 3 copies, 61c5ff1) was still going after 15+ minutes.
Causes: every Skyrim-blended hairline got its own full-atlas conversion (region keyed by its exact UV points), the
'rough' copies re-converted every texture under a new name, and each copy re-ran the whole shaping (follow head,
conform, layers, fit report) on ~10k tessellated vertices. Now: regions keyed by the 1/16-texture cells they touch
(hairlines sampling the same part share one material), setting-only copies write a new .mat on the same textures
(skyrim_hairs.settings_variant), and the copies reuse the hairstyle's shaped mesh. Measured (scratchpad
bench_hairmats.py: 12 blended hairline shapes in one area of a 1024x1024 texture, each with a 'rough' copy, texconv
stubbed): before 24 texture conversions, 11.6 s; after 4 conversions, 1.9 s. Shaping per hairstyle in --diagnose:
3 runs -> 1 (by construction; not timed on the owner's data).

## 2026-11-05 strand cards: skip smoothing lines that are clearly taken, and fewer copies on request (Claude)
Owner: the round 7 build (--strand-cards, three card copies per hairstyle) took about an hour; the first hair builds
took ~2 minutes (no cards, no tessellation). Profile (scratchpad hash_cards.py, the test shell, 5 layers, 3500 card
cap): ~85% of traced lines are rejected by the spacing test, after smoothing each; vertex offsets were re-summed
per card. Now a raw trace on >= 80% kept cells is dropped before smoothing (PRE_OCCUPIED) and offsets are a running
count. Measured: dense 4.48 s -> 3.73 s, thin 4.40 s -> 3.50 s with scipy; 14.6 s -> 12.0 s numpy-only (cards
1654 -> 1674 / 1674 -> 1665: a few lines the old order smoothed then rejected are now dropped first, so the rng draws
shift; same method). Bigger levers, not code: scipy installed (cKDTree; 4.5 s vs 14.6 s here, the gap grows with
the hair's size) and --strand-copies (build only the copies being judged: each grows its own cards).

## 2026-11-15 Skyrim model checkpoints: hash only the converter's own modules (Claude)
Owner: "we don't want to rebuild unnecessary steps". The Riverwood build's step 2 (make_skyrim_objects convert
--resume) printed "reused": 0 and reconverted all 265 models (71.8 s, owner's log 2026-11-14) although no model or
converter code had changed: the checkpoint signature hashed every src/fo4sf/*.py, so the day's retarget /
bodyprofile commits invalidated every model. Now it hashes only the modules the conversion imports (converter_modules:
the import closure of skyrimconvert, convert_static, bsa, checkpoints; checked against sys.modules after importing
them: nothing loaded is missing, 6 lazily imported extras are hashed too). Before: 265 converted, 71.8 s on a build
with no converter change. After: one more full conversion (the signature's file list changed), then expected 265
reused on the next builds; to be confirmed from the owner's next two build logs.
Measured (owner's Riverwood build log, 2026-11-15, after commits to retarget / furniture / af_pose only): step 2
"reused": 229 of 235 assets, "seconds": 18.0 (before: 0 reused, 71.8 s). The remaining 6 and the 30 failures
(15 "no triangle geometry", 15 effect-shader-only shapes: models with nothing to convert, retried each build) are not
checkpointed; 265 vs 235 is the models / assets count of the batch.

## 2026-11-15: flame iterations rebuilt everything
Owner: "are we doing the thing where we're running more steps than needed for the test again". Yes: each flame test ran
the full riverwood_doors.ps1 (interior export, all model conversion, navmesh, NPCs, furniture, plugin build, install),
and every flame change reconverted all ~265 models (skyrimfire.py was in the global checkpoint signature through
skyrimconvert's imports; -FlameStyle too). Changes:
* `make_skyrim_objects.py`: skyrimfire and the flame style left the global signature (FLAME_MODULES); a model the
  flame code touches (flame shapes / cards, skipped effect shapes, AddOnNodes) carries `flame_key` (skyrimfire digest +
  style) and is redone alone when it changes; the convert summary reports `flame_models_redone`.
* `riverwood_doors.ps1 -AssetsOnly`: convert (resume) + install only; the plugin from the last full build is reused.
  Both modes now print their total seconds.
Measured: before = the owner's full build 2026-11-15 22:57 with every model reconverting (the converter itself had
changed): **117 s** (convert 68.1 s of it, 265 models, reused 0). Full build with the
checkpoints reused (2026-11-16, -FlameStyle particles, 229 of 235 models reused, convert 22.8 s): **72 s**. After =
the next -AssetsOnly flame run ("assets-only build: N s") - pending. This commit itself changes skyrimconvert.py and
make_skyrim_objects.py, so the next build reconverts every model once more.
First -AssetsOnly run (owner, 2026-11-16 10:14): **81 s** with every model reconverted again (convert 64.6 s, reused 0,
224 assets): the commit before it had changed skyrimconvert.py (layered fire), which is in the global signature. Still
below the 117 s full build with everything reconverting (no export / navmesh / NPCs / plugin). Rule for flame rounds:
keep the change in skyrimfire.py (per-model flame_key) when it can live there; the tint / candle-size round after it
touches only skyrimfire.py, so the next -AssetsOnly run redoes the flame models alone - its time is the "after".
After (owner, 2026-11-16 10:19, -AssetsOnly, skyrimfire.py-only change): reused 196, flame_models_redone 25, convert
**21.5 s** (before: 64.6 s with everything reconverted; 68.1 s inside the 117 s full build). Convert is now 3x faster for
a flame round. The total "assets-only build: N s" line was cut off in the paste; the rest of the run is install only.

## Riverwood build: flame methods out of the global signature, quieter window, step times (2026-11-21)
Owner: "does it need to do all of this every time we test". Measured before (owner's build 10:59, after the soft-candle
commit put flame code in skyrimconvert.py): full build **145 s**, convert 76.5 s with "reused": 0 (all 250 models
reconverted); the build before it (10:21, nothing in the converter changed): **62 s**, convert 7.3 s, reused 249. The
window: 823 lines.
Changes: (1) the converter's flame methods moved to src/fo4sf/skyrimflames.py (FlameMixin), which is in
make_skyrim_objects.FLAME_MODULES: a flame change now redoes the flame models only (as skyrimfire changes did,
2026-11-16: convert 64.6 s -> 21.5 s); (2) riverwood_doors.ps1 runs every python / dotnet step through Run: full output
to <Work>\logs\riverwood_doors_last.log, the window filtered by tools/owner/log_noise.txt (the 10:59 log: 823 -> about
105 lines, every FAIL / error / WARNING kept), -FullLog prints everything; (3) each step's time and a table at the end.
This commit changes skyrimconvert.py once more (the methods left it), so the next build reconverts everything one last
time. After: the first build after a flame-only change (its step table: "2. convert" time and reused count) - pending.
Owner's first run after it (2026-11-21 11:20, -AssetsOnly with the soft candle v2 change): window 20 lines; convert
70 s (every model, the expected one-time reconvert), install 5 s, total 87 s. The 12 s outside the steps: the
navmesh_defaults.json search of all of C:\Modding ran before the -AssetsOnly branch; moved into step 1 (the full build
only). After for the flame-only case: still the next flame change.
Owner's run 2026-11-21 11:49 (-AssetsOnly, soft v3): convert **74 s**, every model again. Cause: the soft v3 commit
added --candle-exposure to make_skyrim_objects.py, and the whole script file was in the checkpoint signature. Now only
the convert path counts (convert_source: cmd_convert, the functions it reaches, the constants they read, compared as an
ast without comments or line numbers): new options in main and the lod / stage / check commands no longer reconvert.
The signature's shape changed with it, so the next build reconverts once more. After (-CandleExposure N, flame_key only):
pending.
After (owner, 2026-11-21 12:52, full build with the lighting change: skyriminterior / lightmodel / PluginSpike, no
converter change): convert step **15 s** (200 / 265 models at 11 s: checkpoints reused) against 70 - 77 s in the three
runs that reconverted everything; full build **80 s** (before: 145 s). The window: about 130 lines with step times.
Regression (owner, 2026-11-21 13:12): convert **73 s**, every model again: the ambient-cube commit added a DDS writer to
src/fo4sf/textures.py, which skyrimconvert imports (in the checkpoint signature). Rule from it: code the converter does
not run goes in a module it does not import (the cube writer is used only by make_skyrim_interior). Not moved back:
moving it would change textures.py again and cost one more full reconvert.


## 2026-11-22: terrain_blend with aligned texture positions
- Owner's terrain_blend.ps1: 8.2 min (one pass) -> 14.7 min (two passes, raster slot plan). The map-wide slot plan
  adds about 32 s per 144 x 144-quadrant tile (synthetic, measured here); owner's run: 15.5 min (from 14.7).
- terrain_blend.ps1 -Blend smooth: 4.7 min on the owner's machine (noise 15.5 min, same input).

## 2026-11-24: native left weapon, per-frame cost (S2SCombat timing report, iPerfSeconds = -1)
- Before (owner's run 14:55-15:00, same save, menu closed): left weapon off: plugin 6-8 us per frame, game frames
  10-13 ms; left weapon on: plugin **20-40 ms** per frame (avg 20132 / 40479 us), game frames **29-47 ms**. Cause
  (supported hypothesis): FindHandNodes (sfse/src/Game.cpp) walked the player's 3D (up to 4000 nodes, a VirtualQuery
  each) every frame while a hand node was missing; the follower (bLeftEquipGrip) calls it each frame.
- Change: the found nodes stand for the same 3D; a missing one is searched for at most every 2 s (logged once).
- After (owner's run 15:10, same test): **worse**, plugin 1.9 ms then **58 ms** per frame, game frames 67 ms; no
  node was missing, so the walk was not it (hypothesis wrong). Next suspect: Player3D() takes the read lock on the
  player's 3D every frame (FollowBone already limits it to twice a second for that reason). Change: the found nodes
  are used without the lock, the root checked twice a second and after menus / equips / draws, dropped on a load;
  the report now times the follower and the lookups separately.
- After (owner's run 15:34): game frames back to **11-12 ms** (left off: 7.5 ms), no climb; the owner saw no big drop.
  The follower still took **~5-6 ms per call** and each Player3D lookup **~19 ms** (21 lookups = 400 ms per 10 s).
  Next suspect: Readable() = one VirtualQuery per check, which measures the whole region (large game pools).
  Change: readable regions kept for 2 s per thread; the report counts the checks, VirtualQuery calls and their time.
- After (owner's run 15:41, left weapon on): follower **~0.4 ms** per frame (346 ms / 787 calls; before ~5-6 ms),
  plugin 0.2-0.4 ms per frame, game frames **~10 ms**, max 26-30 ms. Verified: 199 VirtualQuery calls took 381 ms
  (~2 ms each). Left: the root check (twice a second) still ~12 ms each (cache misses). Change: 64 regions for 10 s,
  root check every 2 s (menus / equips / draws / loads still check at once).
- After (owner's run 15:53, left weapon on, two 10 s windows): follower **0.10-0.12 ms** per frame (102 ms / 678,
  128 ms / 1047), plugin 106-129 us per frame, 44-46 VirtualQuery per 10 s (~3 ms each), Player3D 6-11 per 10 s
  (~8-12 ms each, event-triggered); game frames **9.6-9.7 ms**, max 29 / 91 ms. Left weapon off in the same run:
  7.3 ms. The remaining ~2.3 ms per frame is not the plugin's own time (unresolved: the game with a second weapon
  model, or the moved model; bLeftEquipGrip = 0 would tell).
- bLeftEquipGrip = 0 (owner's run 16:01, follower off): left weapon on **9.9 ms** per frame, plugin 43 us; left off
  in the same run 6.1 ms. So the gap is not the follower (supported: one 10 s window each; frame times also vary
  9.7-10.1 ms with the left weapon off in menus). The grip is back on (the axe swung outward again without it).

## 2026-11-25 Claude: city archive without Tamriel's files
- What: `scripts\deploy_skyrim_city.py` packs only the city files that the installed exterior's archives do not hold
  (same path; Tamriel's copy is the one used).
- Before / after (same staging C:\Modding\staging\sky_whiterunworld, counted by pack_plan): 2,260 files, 693 MB ->
  977 files, 152 MB packed (-78 %); Archive2 + copy of the archive: under 3 s. The 1,283 files left out (541 MB) are
  already loaded with Tamriel. Also: the city's ground textures are not converted again (terrain cut from Tamriel's:
  the terrain build took 4.8 s); its 319 models converted in 112 s, a rebuild with --resume in 17 s.

### 2026-12-06 Claude: model checkpoints shared between checkouts of the same code
- What: the model checkpoint signature (make_skyrim_objects / convert_batch) named each code file by its absolute path,
  so a build from another checkout or worktree of byte-identical code (the s2s-containers worktree vs the main
  checkout) matched no checkpoint and converted every model again. It now names them by their path in the repo
  (checkpoints.code_key, "src/fo4sf/nif.py"); a code change still invalidates. Commit 364c111b.
- Before / after (Riverwood's convert step as riverwood_doors.ps1 runs it, `make_skyrim_objects.py convert --work
  C:\Modding\work\s2s\riverwood_doors --resume ...`, 400 models, last checkpoints written from another folder):
  before "reused": 0, 119.4 s (owner's build 2026-12-06; Whiterun the same: 0 reused, 254.3 s); after, converted from
  the s2s-checkpoint-paths worktree then run from the main checkout: "reused": 399, 13.0 s (-89 %).
  The one-time cost of the new key: one full convert per work folder (Riverwood 140.8 s from the worktree).
## 2026-11-30 Claude: outfit fits (gear_fit / item_convert), where the time goes
Owner: "why our Skyrim to Starfield outfit converter takes so long ... whether there's any way to cut back on that
without losing the shape or quality". Measured with the new `scripts/armor/fit_bench.py` (synthetic, real-size: the
fit + slider morphs of a dress ~5k vertices and two boots 2.4k each on a ~20k-vertex Starfield body, ~8k Skyrim body,
both heads, 3 slider keys; the neck steps run). One thread (OMP/OPENBLAS_NUM_THREADS=1), cloud container, same input.

Where the time went before (cProfile, scipy installed, 49 s profiled): seam_tris / part_links 10.8 s (the same few
meshes re-linked 27 times; a full distance matrix each time), closest_on_mesh 7.7 s, body_weights_near 6.2 s (an arm
share worked out for all ~20k body vertices, then dropped: limb matching is off), smooth_moves 5.8 s (a Python loop
per vertex, neighbours rebuilt per call), nearest_surface 5.2 s (full distance matrix), slider morphs 10.3 s.
Without scipy, one routine was 55 % of the run: _k_nearest's full distance matrix against the body (59 s of 108 s).

Changes (no FIT_VERSION bump: the result is the same):
- seam_tris, _neighbours cached per mesh by content (read-only results); part_links by a grid of reach-sized cells
  (vectorised over all vertices) and connected parts by label propagation, not a Python union-find.
- smooth_moves and final_relax's spread vectorised in the same summation order as the loops; closest_on_mesh's
  per-point depth dot product as one batched matmul (same bits).
- body_weights_near / fit: the per-vertex arm share only when limb matching is on; the skin-piece test against
  Skyrim's body done once per shape, not twice.
- nearest_surface (skyrimhair; also used by hair): with scipy, the 8 nearest by k-d tree, then the same distance
  formula and the lowest index among equals (seam copies). morph_deltas: its dict filling without a per-vertex test.

| Run (fit + slider morphs) | Before | After |
|---|---|---|
| numpy only | 97.0 s | 72.7 s |
| scipy installed | 36.9 - 40.3 s | 17.9 - 19.0 s |

Result: numpy-only identical to the bit (positions, weights, morph files); with scipy positions and morph files
identical, weights within 2.4e-13 (nearest_surface's rounding). tests/test_gearfit.py SpeedEquivalenceTests holds the
old loops as references. Biggest single lever left on the owner's side: scipy (not in docs/SETUP.md until now; the
tools now print a note when it is missing): 97.0 s -> 17.9 s together with this commit. Not measured: a real
item_convert run (BSA reads, texconv, writing are not in the benchmark); the per-fit "fitted in N s" lines of the next
run are the real before / after. Next candidates: fits of different items / sexes in parallel processes (independent;
item_convert runs them one after another), closest_on_mesh (now the largest, 6 s, ~110 calls).

### 2026-11-30 Claude: item_convert fits in parallel (--jobs)
Owner, after the Whiterun adults run (114 item / sex fits, 1.5 h, 53 s per fit on average, one after another on a
16-core PC): "both" (the speed-up above and fitting several at once). item_convert now works out first which fits can
be reused, then fits the rest `--jobs` at a time, each in a fresh process (spawn, one fit per process), with the fit's
console output in `--out/_logs/<item>_<M|F>.log` and "--- <item> (<sex>): fitted in N s  [k/n]" in the window as each
one finishes; the items are put together afterwards exactly as before. `--jobs auto` (default): a quarter of the
logical CPUs, at most 4 (the owner's 32 threads: 4); `--jobs 1`: the old one-after-another path.
Safety: the male and female fits of an item convert the same textures into the shared _staging, so texture and
material writes are now whole-file (pipeline.publish: own temp file, then rename, retried while Windows holds the
file); a dying worker (out of memory) stops the run before the plugin is written, finished fits kept.
Same result: tests/test_item_convert.py ParallelTests (the same plugin bytes, ids and fit cache with --jobs 2 as with
--jobs 1); numpy's thread count does not change a fit (fit_bench with 4 BLAS threads = 1 thread, to the bit).
Measured (cloud container, 4 cores, fit_bench with scipy): one fit alone 18.5 - 19.0 s; 4 at once 19.7 s wall, each
18.4 - 18.7 s, so 4 fits in the time of one. One fit's geometry peaks at 0.33 GB (the real fit adds Skyrim's armour
records, archive indexes and textures; not measured). Expected on the owner's run (not measured): about 4x on top of
the per-fit speed-up, so the 1.5 h Whiterun adults run would be roughly 10 - 15 min; the next run's start / end times
and per-fit lines are the measurement.

### 2026-12-06 Claude: helmet skin-through rays on a grid (helmetfit.ray_hits_grid)
helmetfit.face_through casts two rays per head point near the helmet (12 mm inward, 4 cm outward). Testing every
ray against every helmet face was too slow for a real helmet; ray_hits_grid buckets the faces into 2 cm cells and
tests each ray only against the faces round its midpoint (exact for rays up to 2 cells long).
Measured (cloud container, same input: an 8064-face sphere shell r = 106 mm, 12 800 rays from r = 102 mm, 4 cm
outward): ray_hits 18.11 s -> ray_hits_grid 0.40 s, identical hits and face indices (7500 hits). Test:
tests/test_helmet_pack.py FitTests.test_grid_rays_match_all_faces. Not measured: a whole helmet_pack run with the
new check (the owner's next run prints it; the face_through rounds add to the per-item time).

### 2026-12-07 Claude: face_fit fits NPCs in parallel (--jobs)
Owner, while the own-heads run took about 1.5 h for 81 faces: "get faces done not one at a time". face_fit now works
out first which NPCs' fits can be reused (fit cache), then fits the rest in worker processes (spawn, each set up from
the same arguments as main: FitState / fit_state), in the order they finish; the report keeps the NPCs' order, so the
record ids stay. Default from the command line: half the logical CPUs, at most 8 (one fit process holds about 1 GB,
peak 0.97 GB measured); numpy's BLAS threads per worker = CPUs / workers. `--jobs 1`: one after another in this process
(also the default when main() is called with arguments: the tests patch the fitting in-process). The fit cache is now
saved (whole-file: temp + rename) after every finished NPC, so a run that stops part-way keeps its fits.
Measured (owner's PC, 16 logical CPUs, same command and input: 8 adults Hod, Alvor, Sven, Nazeem, Ysolda, Irileth,
Gerdur, Skjor, own heads, `--refit`-free fresh --out, the S2SRaceTest races plugin; another session's city build was
running during both): one after another 737 s (92 s a face) -> 8 at once 227 s (28 s a face), 3.2x. Same result: all
64 files written (heads, _facebones twins, .mesh, paint and frame .npz, previews) byte-identical; the report differs
only in the last digits of the dial fit's diagnostics (rms_after, max_change_m: BLAS summation order).
Tests: tests/test_face_fit_jobs.py. Fit cache keys unchanged (no fit code moved into the key).

### 2026-12-08 Claude: town NPCs refreshed after face_fit instead of rebuilt (refresh_town_npcs.py)
Owner, after Gerdur, Embry, Anoriath and Irileth showed up in spacesuits: "why do we always have to rebuild
EVERYTHING". A town plugin overrides each face NPC it places, so any face_fit change (here: face_fit's head / hair /
outfit records renumbered when a later city's people were added) needed every town holding those NPCs rebuilt.
refresh_town_npcs.py rewrites only those overrides from the current face plugin, keeping the town's schedule,
factions and flags; whiterun_npcs.ps1 runs it after every face_fit (step 3c) for every town plugin installed.
Measured (owner's PC, same input: copies of the six installed town plugins, the S2SFaceTest.esm of 12:08):
refresh of all six 0.7 s (99 stale overrides fixed). The rebuild it replaces: Riften's town build alone 369 s
(today's rerun), the four cities' whole runs 49 + 48 + 23 + 80 min. Correctness (verified on the copies): Markarth
(built from that face plugin) unchanged byte for byte; afterwards every override matches the face plugin; every other
top group byte-identical; PKID / SNAM / VMAD / ACBS flags unchanged on all NPCs. Tests: tests/test_refresh_town_npcs.py.
Not yet measured: `-Town All` against one run per town on the same input (the owner's game was running; next
rebuild prints the step times).
The fix run itself (owner's PC, 2026-12-08 13:46-14:07, `whiterun_npcs.ps1 -Town All -NoRiverwood -NoWhiterun`: the
five towns' lists, outfits, one face_fit run for 340 NPCs with 994 greeting lines attached, guards, the refresh):
21 min; step times lists 17 s, outfits 70 s, face_fit 1154 s, guards 7 s, refresh of six plugins 1 s (all 301 face
NPCs and 33 guards updated, afterwards 0 stale). The same repair by rebuilding: the six towns' builds on top of the
face run (today's per-town runs 23-80 min each).

### 2026-12-10 Claude: stair-ramp code checked per model, not in the global model signature
Owner, before rebuilding for the new stair ramps: "will this rebuild ANYTHING else ... I don't want to get stuck in a
hours long process". stairramp.py was in make_skyrim_objects' checkpoint signature, so any stair change reconverted
every model of every build. Now it is out (STAIR_MODULES, like the flame modules); each native-collision model's
checkpoint keeps the digest of its ramps (stair_key + stairramp.ramp_digest), and on a stair change only models whose
ramps differ are reconverted (the check reads the model's collision and builds its ramps: no conversion).
scripts/terrain/checkpoint_migrations.json keeps the checkpoints made before this change (checkpoints.signature_matches).
Measured (owner's PC, same command as riverwood_doors.ps1 -AssetsOnly's convert step, same input: two copies of
darkwatercrossing_interiors' work folder as built 2026-12-09): main (2c4ce190) 81.0 s, 0 of 190 reused; this branch
12.6 s, 188 reused (157 after the stair check), 1 reconverted for its ramps; run again 11.9 s, no stair checks.
Same result: all 929 .nif / .mesh / .mat files byte-identical between the two copies.
Dry run over every installed build's checkpoints (no writes, 10 s for 3115 models): the 26 town interior builds
reconvert 0-19 models each (65 in all) instead of all ~11,300; the five cities and the open-world exterior were built
from older converter code (skyrimconvert / skyrimnif changed since) and reconvert fully either way.
Tests: tests/test_stair_key.py.

### 2026-12-14 Claude: light rays through an index of the room (lightmodel.ray_hits)
Bleak Falls' first build spent 1,340 of 1,591 s in step 1: every light ray was tested against every collision triangle
(9,000 in a Dawnstar house, 173,265 and 317,447 in Bleak Falls' two levels). Now the room's triangles are sorted into
blocks of 48 neighbours and gearfit.ray_hits gets only those whose block the ray passes through. gearfit itself is
unchanged (the gear and face fits use it, their cache keys hold).
Measured (owner's PC, same input): a ray 47.6 -> 1.5 ms (BleakFallsBarrow01), 24.4 -> 0.9 ms (02), 0.6-1.2 -> 0.25-0.36
ms (five Dawnstar rooms); starfield_rig for 02 under cProfile 249 -> 20 s; clear_of_surfaces 3.8 -> 0.1 s a light;
riverwood_doors.ps1 step 1 for both levels 1,340 -> 101 s, the whole build 1,591 -> 314 s (other work ran on the PC
during both). Same result: 8,300 random rays bit-identical; both cells' JSON (2,180 fill lights, moved lights, fits)
identical apart from the new obstacle marks. Tests: tests/test_lightmodel.py RoomRaysTest.

### 2026-12-20 Claude: one_face fits many NPCs in one run (`--npc` repeatable)
One process per NPC rebuilt Starfield's population (138 - 446 vanilla faces, built and measured), the Skyrim
population and its modes for every NPC. one_face.py now takes `--npc` many times and keeps them per sex / ancestry
set / race (fit_npc's cache). Measured (owner's PC, same settings `--race-shape 1 --exaggerate 1.5 --feature-weight 2`,
Skyrim populations already cached): Hulda, Ria, Brenuin one process each 67 + 49 + 47 = 163 s -> one run 106 s (Ria,
the second European woman, 18.8 s); sliders and blends identical for all three. Whole Whiterun (52 human NPCs, five
Skyrim populations read for the first time, women and men as two runs at once): 1730 s wall. For comparison, not the
same input: face_fit's own-head route took 92 s a face one at a time, 28 s with 8 jobs (2026-12-07 above).
Next (not done): a per-NPC fit cache key, a feature Jacobian computed once per sex instead of by finite differences
per NPC, `--jobs`, the Starfield population saved to disk, optional sheets.
