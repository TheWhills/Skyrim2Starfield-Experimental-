# Armor, skeletons and animation: what exists on branch `skyrim/armor`

Status (updated 2026-11-17): the table lists the first offline tools; since then clothing as items (2026-11-09) and
Skyrim weapon animations with root motion (2026-10-19, docs/armor/animation-port.md) are **verified in game**, see the
dated sections below. Labels as elsewhere.

| Piece | File | Status |
|---|---|---|
| Armor inventory (ARMO / ARMA: slots, armor type, worn / 1st-person / world models, races, weight slider) | `src/fo4sf/skyrimarmor.py` | layouts from xEdit wbDefinitionsTES5 (weight slider "Enabled" = DNAM bit 0x02); synthetic tests |
| Skinned (worn) Skyrim SE mesh reader: bones, bind transforms, per-vertex weights, body-part partitions | `src/fo4sf/skyrimskin.py` | layouts from niftools nif.xml; partition-palette bone indices **supported hypothesis**; synthetic tests |
| First-run report: armor step (inventory + parse of up to 400 worn meshes, bone names used, body parts, >80-bone shapes) | `scripts/skyrim_first_run.py` | the real-data check of both readers |
| Skyrim .hkx describe + track decoding (skeletons, animations, bindings, annotation events; spline tracks -> per-frame transforms), SE 64-bit and LE 32-bit | `src/fo4sf/skyrimhkx.py`, `src/fo4sf/hkxspline.py` | **verified** 2026-10-19 on 17 real files (PyNifly's test set: SE + LE humans, troll, skeever); threecomp40 rotations; threecomp48 unverified |
| Skyrim -> Starfield bone table (map / split / derived / world-solved / rest / unmapped, with reasons) | `src/fo4sf/skeletonmap.py`, `scripts/armor/bone_map_report.py` | covers both real skeletons completely; rest joints median 7.4 cm apart |
| Iron weapon test pack: Skyrim weapon models into Starfield's WEAPON frame, a minimal plugin writer, one-run PC script | `src/fo4sf/skyrimweapon.py`, `src/fo4sf/sfplugin.py`, `scripts/armor/weapon_test_pack.py` | synthetic end-to-end test; animation-port.md "Iron weapon test pack" |
| .hkx survey over the owner's BSAs | `scripts/armor/hkx_survey.py` | reports implausible values per file = wrong offsets |
| Skeleton / body / animation sample fetch (one zip to upload) | `scripts/armor/fetch_skeletons.py` | synthetic + smoke test on a real Starfield-format archive |
| .af round-trip survey through CALUMI | `scripts/armor/af_roundtrip_survey.py` | fake-backend tests; see af-format-status.md |
| Reference: a working community outfit | robes-of-oblivion-reference.md | verified from its files |
| Outfit Studio MCP probe (the armor conversion's engine: tools, argument schemas, reference templates, archive bodies; optional body load + render) | `scripts/armor/os_probe.py` | fake-server tests; decisions.md 2026-11-05 |
| Outfit Studio armor driver: a Skyrim NPC's default outfit (DOFT -> OTFT -> LVLI -> ARMO -> ARMA worn .nif) onto Starfield's body via MCP (import_from_game, scale / pose / unpose, fit_to_body keeping the old body's gap, copy_bone_weights, validate, render, export) | `scripts/armor/os_convert.py`, `scripts/armor/os_skeleton.py` | synthetic plugin + fake-server tests; route from Outfit Studio's guides (decisions.md 2026-11-06) |
| Outfit Studio -> real Starfield files: pulls the fitted gear over MCP (geometry, per-bone weights), calibrates Outfit Studio's units on the body against the game's naked .mesh, writes BSGeometry + .mesh (the hair writer) and S2SArmorTest.esm (ARMO / ARMA from Clothes_Nightwear_01 + an outfit) | `scripts/armor/os_export.py` | synthetic + fake-server tests; decisions.md 2026-11-06 |
| `scripts/armor/armor_check.py` | Diagnoses a converted armor: body bones whose bind disagrees with the skeleton or that move no body vertex, gear vertices on them, gear vertices far outside the body. |
| `scripts/armor/nif_dump.py` | Dumps the blocks of a vanilla armor NIF and of ours side by side (skin instance, bone data, bone names). |
| `scripts/npc/beard_match.py` | Matches each Skyrim beard to the closest-shaped Starfield beard (beard_match.json, for face_fit --beard-map). |
| `scripts/armor/gear_fit.py` | Fits a Skyrim NPC's outfit onto Starfield's body by skeleton and body shape (`fo4sf.gearfit`), no Outfit Studio; writes the armor mod: one NIF, addon and morph record (MRPH) per shape, so each piece follows the body sliders. |
| Starfield animation-system survey (graphs, descriptors, rigs, native behaviours) | `scripts/armor/sf_anim_survey.py` | synthetic test; plan: animation-port.md |
| HDT-SMP / FSMP physics configs: features, chains, mesh links, extra bones | `scripts/armor/smp_survey.py` | synthetic test; findings: animation-port.md "SMP config survey" |
| Starfield Havok cloth (BSClothExtraData, .hkx, BA2): bone-driving rigs, constraints, colliders | `scripts/armor/sf_cloth_survey.py` | synthetic test; findings: animation-port.md "Starfield cloth decoded" |
| Havok tagfile writer; SMP hair -> Starfield cloth (bone chains, links, local range, capsules); KS wig test pack | `src/fo4sf/hktagwrite.py`, `src/fo4sf/smpcloth.py`, `src/fo4sf/skyrimhair.py`, `scripts/armor/hair_pack.py` | synthetic tests; writer byte-identical on the OC cloth files; animation-port.md "SMP hair -> Starfield cloth" |

## Runs to do on the PC (each writes a report to paste back)
1. `python -I scripts\skyrim_first_run.py ...` (terrain, objects, now also armor).
2. `python -I scripts\armor\fetch_skeletons.py --skyrim-data ... --starfield-data ... --out C:\Modding\work\skeletons` -> upload the zip.
3. `python -I scripts\armor\hkx_survey.py --skyrim-data ... --out C:\Modding\work\hkx` -> report.txt.
4. `python -I scripts\armor\af_roundtrip_survey.py --dll <CALUMI.Animation.dll> --starfield-data ... --out C:\Modding\work\af_survey --limit 200`, then without --limit.
5. Outfit Studio v6.1.0 running with `--mcp` (Starfield target game, empty project): `python -I scripts\armor\os_probe.py --out C:\Modding\work\os_probe --load-body auto` -> zip the folder.

## Next, once the reports are in
Skeleton map (Skyrim bone -> Starfield bone(s), rest-pose offsets, length ratios) from the fetched skeletons; then the
armor fitting path (re-pose + body correction field, or body-surface weight transfer), then .hkx track decoding.

## Clothing as items, both sexes (owner 2026-11-09; verified in game the same day, see "first run" below)
Owner: today Ysolda's outfit is "Ysolda's outfit" for whoever wears it; eventually each Skyrim clothing piece is one
converted item, with the right ids, worn by every NPC who should wear it, male or female, each seeing its own version.
How both games do it (xEdit wbDefinitionsTES5 / wbDefinitionsSF1, verified field layout): an ARMO lists ARMA addons;
an ARMA holds a MALE and a FEMALE model (MOD2 / MOD3; first person MOD4 / MOD5) and the engine picks by the wearer's
sex. Starfield adds a body-slider morph per sex (NAM4 male world, NAM6 female world; NAM5 / NAM7 first person). Our
writer (os_export) now puts the same fitted model in MOD2 and MOD3 and the same MRPH in NAM4 and NAM6.
Plan:
1. Convert by record, not by NPC: per Skyrim ARMO one Starfield ARMO, per Skyrim ARMA its addon(s) with the Skyrim
   MALE model fitted to Starfield's male body in MOD2 + its morph in NAM4, the FEMALE model fitted to the female body in
   MOD3 + NAM6 (Skyrim ARMAs with one model for both: fitted twice). Fit bodies: the fixed per-sex ones (face_fit
   BODY_NPC) until outfits follow every body through the weight morphs.
2. Skyrim OTFT -> Starfield OTFT of the converted ARMOs (leveled lists later); a converted NPC's DOFT -> its Skyrim
   outfit's converted OTFT, so every NPC sharing an outfit wears the same items.
3. Stable ids: a mapping file (Skyrim form key -> our FormID) kept across rebuilds, so plugins referencing the items
   (NPCs, FO4Port.esm) do not move (face_fit's ids moving each run is the cautionary case).
4. Parts per biped slot (gear_fit.distinct_slots) decided once per ARMA for both sexes; when the male and female NIFs
   do not split the same way, addons per sex (one model filled) - whether an ARMA with only MOD2 shows nothing on a
   female is to check in game.
Test when built: Ysolda's dress item on a female and a male test NPC, each in their own fitted version.

Built (2026-11-09, `scripts/armor/item_convert.py`, synthetic tests in tests/test_item_convert.py; not run on game
data yet, owner queue step 9):
- `gear_fit.py --stage --sex male|female --armor <ARMO>` fits one item for one sex (the race's addon, NordRace by
  default; the male model when the addon has no female one) and writes only the part NIFs, morphs and textures
  (meshes\S2S\Items\<ARMO>_M|F\) and the parts list (gear_fit_<name>.json); no plugin.
- item_convert.py runs that for both sexes of every item (--armor, --outfit, or --npc for its default outfit), pairs
  the parts (skin piece with skin piece, then same shape name, then same slots; slots then made distinct over the
  pairs) and writes S2SClothes.esm with os_export.item_records: per pair one ARMA (MOD2 + NAM4 male, MOD3 + NAM6
  female, a MRPH per sex), per item an ARMO with Skyrim's name (S2S_<ARMO EditorID>), per outfit an OTFT
  (S2S_<OTFT EditorID>, one u32 per item in INAM; the per-NPC outfits held one), and with --test-npcs a male and a
  female NPC (copies of face_fit's body NPCs) wearing it. A part one sex lacks gets an ARMA with that sex's fields
  only (unresolved: what the other sex shows).
- Ids: S2SClothes_ids.json keeps every FormID by EditorID (never reused) and which records each Skyrim item / outfit
  wrote; rerunning an item replaces only its records, other items stay (--replace-all drops them).
- `face_fit.py --items-plugin S2SClothes.esm`: a test NPC wears the converted OTFT its Skyrim default outfit became
  (before --outfits-plugin's per-NPC outfit), so NPCs sharing a Skyrim outfit share the items.
- Open: skin pieces of two items in one outfit both sit on the skin template's slot (13), so only one may show;
  leveled outfit entries resolve as gear_fit does (first entry giving armor, all with Use All).

### Helmets, hoods and circlets (2026-12-04; offline only, in game unverified)

Owner: "it might be time to try our hand at helmets". Head gear stays out of the outfit fit (2026-11-08, the iron
helmet: the neck steps wrapped it like a collar, its eye-shadow shape drew as a band); it is converted the way
Starfield's hats are worn, by `scripts/armor/helmet_pack.py` (steps in `src/fo4sf/helmetfit.py`), into its own test
plugin S2SHelmets.esm:

- placed on Starfield's head of each sex by the measured head fit the Skyrim hairs and KS wigs use (verified on the
  head in game for those), its weights moved to the Starfield bones they map to (C_Head; neck bones for neck guards);
- pushed out of Starfield's head by `--gap` (3 mm) where the skulls differ (skyrimhair.push_out, one smooth field);
  `helmet_pack.json` gives per item and sex the points inside the head before and after;
- shapes with no texture (falling back to the neutral material) are left out: the iron helmet's eye-shadow band;
- the model and its `_facebones.nif` twin (what the player and named NPCs draw; the wigs were invisible without it);
  female face bones read as for the verified wigs, the male ones from the vanilla hat's own male file (unverified);
- one ARMO / ARMA per item copied from a vanilla hat (ArmorTypeApparelHead), male and female models, on the Hat
  slot; the hair hidden under helmets, hoods and masks (Skyrim slots 30 / 31 / 41), shown under circlets.

First run in game (owner, 2026-12-06, female; iron, Whiterun guard, college hood, farm hat, circlet, bronze dragon
priest mask): **verified** drawn and seated on the head, eye band gone, hair hidden under the helmets / hoods and shown
under the circlet; "mostly came out right". Two faults, fixed the same day (in game unverified): the guard helmet's
visor clipped the eyes (the eyeballs are their own head parts, not in the head mesh the push clears: now each is a
12 mm ball behind its lid opening, cleared by the same gap; the console table prints the closest visor point to the
eyes before -> after), and the mask (slot 30 only, Morph Hair + Hat) showed the hair (slot 30 now hides it).

Male character (owner, 2026-12-06): the nose came through the Krosis mask and the guard visor, and skin showed at
the visor's slit edges and the cheek. The head fit matches the cranium, so a face can stand past a plate whose
corners are all clear. Now (in game unverified) a skin point counts as through when a helmet face lies at most 10 mm
behind it and nothing of the helmet lies within 4 cm in front of it (seen skin, not the hidden inner parts Skyrim
helmets keep inside the head); only the plate round such spots moves out, to 2 mm clear, eased over 3 cm, at most
12 mm in all. Only plates whose outer side faces away from the head count: the owner's first run of this counted
169 points on the iron helmet (which looked right) and moved its plates 27 mm, most likely its lining under the
forehead skin; faces drawn facing the head are now left alone and reported as "lining under skin". The console table
adds per sex "skin through N -> M [where] (plate moved X mm), lining under skin L": helmets that looked right
should show 0 and no move; [where] names the regions (forehead, eyes, nose/cheeks/mouth, sides, top, back).
Male character after that (owner): female fixed, but the male nose still showed through Krosis and the guard visor
although the check read 0 after on the default face. The fit cannot see the wearer's face sliders, so face plates
are now kept `--face-gap` mm (default 5) off the face, from the hairline down (the nose then cleared; 25 mm above
the eyes had left the forehead through the top of Krosis); the rest of the helmet keeps 2 mm.

Helmets in the NPCs' outfits (2026-12-06, owner: "give the converted NPCs their helmets and hats, if they have one
in their skyrim outfit"): item_convert sends a Skyrim outfit's head items (helmetfit.is_head_gear) through the same
path (helmet_pack.HeadGear: head fit, face room, eye guard, `_facebones` twin, records copied from the vanilla hat)
instead of the body fit, with ids kept in S2SClothes_ids.json (S2S_<ARMO>, S2S_<ARMO>_Head_AA) and the item listed in
the outfit. `--all-outfits` rebuilds every outfit an earlier run wrote (adults' or children's by --race; a children's
outfit is known by its ChildRace addons); `--no-head-gear` keeps the old behaviour; `--helmets` still means the
outfit fit for head gear. Children's clothes get no head gear. In game unverified: NPCs wearing them (hair hidden
under the converted Skyrim hairs too?).
First run (owner's PC, `--all-outfits --reuse-staged`, 2026-12-06): 134 clothing fits reused, 5 head items converted
for both sexes (ClothesFarmHat02, ClothesBeggarHat, ArmorIronHelmet, ClothesCirclet03, ArmorHideHelmet) and listed in
their outfits (the farm "WithHat" outfits, BeggarWithHatOutfit, ArmorBandedIronAllOutfit, ArmorHideAllOutfit,
JarlClothesBalgruuf); 41 outfits kept their ids. The converted guards wear Skyrim's GuardWhiterunOutfitNoHelmet
(NoShield), so no guard helmet: that is Skyrim's own outfit, not a conversion gap.
In game (owner): Balgruuf wears his circlet; Farengar and Heimskr had no hoods. A hooded robe is a body item with a
second, head-only addon (Heimskr's ClothesMonkRobesHooded came out as skin + robe): that addon is now converted as
head gear onto the robe's own item (`S2S_<ARMO>_Head_AA`). Head gear an NPC carries in its inventory instead of its
outfit is named in the run's output with `--npc` ("carries head gear ... in its inventory"), not converted yet.
Owner's run (2026-12-06): both hoods are a robe's second addon (**verified** on the records): ClothesMonkRobesHooded
-> MonkHoodAA (Heimskr), EnchClothesMageRobesAppMagickaRate01 "Blue Mage Robes" -> MageHoodAA (Farengar, EditorID
FarengarSecretFire); both converted for both sexes, neither NPC carries head gear in its inventory. In game: both hoods
show (**verified**, owner). Olava's and Fralia's head gear does not (unresolved which case): the run now also
names head gear a leveled list in an outfit may give instead of the entry taken, follows inventory leveled lists,
`--dry-run` lists each outfit's items and each `--npc`'s inventory armor, and a mistyped `--npc` suggests EditorIDs.


Seated NPCs (owner 2026-12-14, Torvar, Aela): thigh skin through the armour, standing fine. Each fit now reports
a sitting check (`fo4sf.posecheck`: thighs 90 degrees forward, knees 90 back; skin under the gear at rest that comes
in front of it, and how much of that is on top of the thighs), listed per item at the end of an `item_convert` run.
Report only; the fix waits for its numbers.

Not yet: hoods and neck guards against the body (only the head is pushed
out of), face-shape (chargen) changes under a helmet. Command: docs/OWNER-SETUP.md.

### Clothing as items, first run (owner, 2026-11-09; verified in game)
item_convert on Ysolda: FarmClothesOutfit04 -> ClothesFarmClothes04 (S2S_Skin slot 13 + dress slots 3 / 5) and
ClothesFarmBoots04 (slot 7), male and female meshes per part, one OTFT. The male and female test NPCs each wear their
own sex's version; the player's dress in character creation follows the weight sliders (muscular / heavy). Seen: a
lighter band at the female test NPC's upper chest (skin piece against the neck; open), the dress's side slits as in
Skyrim's mesh. Next: face_fit --items-plugin so every NPC with this Skyrim outfit (Ysolda, Delphine) shares it.

### Skin pieces on boots and gloves (2026-11-09; in game unverified)
Owner: Orgnar in the converted barkeeper clothes showed skin through his shirt with the barkeeper shoes on, not
without them. Two causes in the code (verified by reading it; the owner's item_convert.json not seen): every skin
piece used the vanilla skin addon's slot 13, so the shoes' skin piece (Skyrim's shoe mesh has a bit of skin) claimed
the shirt's skin slot; and the armpit band (gear_fit.armpits) was added to every skin piece, shoes included, and
showed through the shirt. Now a skin piece on an item that does not cover the body (slot 3) takes the item's own
slots (os_export.item_records), and only body gear gets the armpit band (gear_fit.armpit_skin).
Owner, 2026-11-09 after rebuilding only the shoes and Nazeem's boots: all working (verified in game).

Reuse (2026-11-12, owner: "we're not reconverting an outfit if two people wear it ... one outfit that each character
that uses it gets ... with the male and female versions on the same outfit. That needs to be the process moving
forward"): item_convert.py is the outfit path for every converted NPC (face_fit.py --items-plugin; gear_fit's
per-NPC --name <NPC>_outfit only for tests). One run with many --npc converts each Skyrim item once per sex, however
many of them wear it (already so); now a later run also reuses an item / sex fit made before with the same inputs
(item, sex, race, --helmets, --fit-args) and the same fitting code (gear_fit.py, src/fo4sf/gearfit.py), its stage
report and _staging still there (_fit_cache.json in --out; --refit fits again; --replace-all starts over). Records and
FormIDs come out the same (tests/test_item_convert.py ReuseTests).


Owner 2026-11-12: the first all-NPC item_convert run took hours, refitting items already converted on 11-09 (the
cache started empty, and it was only written at the end of a run). Now each finished fit is saved as it ends (a
stopped run keeps it), each fit prints its time, and --reuse-staged takes every finished stage report already on disk
(older fits, a stopped run's) without the key check; a fit whose staged files are newer than its report (stopped
part-way) is fitted again. Speed itself not changed yet: the per-fit times decide what to make faster.

Speed (2026-11-12, owner: "what step takes the most time"). Measured on a synthetic fit (gear 5,000 vertices,
Starfield surface 20,000, Skyrim body 2,560; the real ones also run the neck steps and the slider morphs, not
measured here): 67 s, of which closest_on_mesh (the closest point on the body for every gear vertex, called ~15 times
per fit and 4 more per shape in slider_clearance) 29 s: a full distance matrix to every body vertex and a Python loop
per point; seen_from_outside 13 s: a z-buffer drawn one triangle at a time in Python. Both vectorised (closest_on_mesh
uses scipy's k-d tree when installed, numpy otherwise): 15 s, and the fit's output is identical to the bit
(compared on the whole synthetic fit; tests/test_gearfit.py SpeedEquivalenceTests against the old code). Next
largest: skyrimhair.nearest_surface (5 s, full distance matrix). item_convert's fit key now uses FIT_VERSION numbers
(gearfit.py, gear_fit.py, item_convert.py) instead of the source, so a change like this does not refit everything; a
change to what a fit produces must bump one.

Speed (2026-11-30, owner: "why the outfit converter takes so long ... without losing the shape or quality"). Profiled
on scripts/armor/fit_bench.py (real-size synthetic fit + slider morphs, neck steps included): the time was spread over
repeated work, not one costly step: the same meshes' seam links rebuilt 27 times per fit, per-vertex Python loops
(smoothing, arm shares of the whole body that were then dropped), full distance matrices for nearest points. Without
scipy, 55 % was the nearest-vertex search alone. Fixed without changing the result (docs/ai/optimization.md
2026-11-30): 97 s -> 73 s numpy-only, 40 s -> 18 s with scipy. Install scipy (`python -m pip install scipy`; the tools
print a note when it is missing).
Parallel (2026-11-30, owner: "both"): item_convert fits several item / sex versions at once, each in its own process
(`--jobs`, default auto: a quarter of the CPUs, at most 4; `--jobs 1` as before). Each fit's own output goes to
`--out/_logs/<item>_<M|F>.log`; the window shows one "fitted in N s  [k/n]" line per finished fit. Same plugin, ids
and cache as one after another (tests/test_item_convert.py ParallelTests); 4 fits ran in the time of one on a 4-core
test machine (docs/ai/optimization.md).
