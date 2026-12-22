# Owner's setup: folders, mod folders, working commands

The owner's own machine (Windows, PowerShell, Mod Organizer 2). Agents: read this before giving the owner a command,
and update it in the same commit whenever a folder or a working command changes. Paths use `$HOME` and
`$env:LOCALAPPDATA` so no user name is stored (scripts/guard.py rejects them).

## Paste first in every new PowerShell window

```powershell
cd "$HOME\Skyrim2Starfield-Experimental-"
git pull
$sky="C:\Games\Steam\steamapps\common\Skyrim Special Edition\Data"
$sf="D:\SteamLibrary\steamapps\common\Starfield"
$mods="$env:LOCALAPPDATA\ModOrganizer\Starfield\mods"
$armor="$mods\S2S Armor Test"
$calumi="$env:USERPROFILE\Modding\sf_animation_io\sf_animation_io-master\CALUMI.Animation.dll"   # hkx_to_af / furniture_anim_pack (owner, 2026-11-13)
$face="$mods\S2S Face Test"
$hairs="$mods\S2S Skyrim Hairs\S2SSkyrimHairs.esm"
$ms="$mods\More-Sliders Complete"
$cs="$ms\meshes\actors\human\characterassets"
```

Phone notifications: tools\owner\notify-profile.ps1 is loaded by the PowerShell profile (set up once, see
below), so every `python <script>.py ...` run sends "<script> <name>: done / FAILED" to the ntfy topic
skyrim-conversion-tj-92841, and `notify "..."` sends any message. The cloud session cannot reach ntfy.sh itself.

Once per PC:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Force $PROFILE | Out-Null }
Add-Content $PROFILE '. "$HOME\Skyrim2Starfield-Experimental-\tools\owner\notify-profile.ps1"'
```

Starfield must be closed while a script writes into the mods folders.

## What is where

| What | Where |
| --- | --- |
| Repository (branch `main`) | `$HOME\Skyrim2Starfield-Experimental-` |
| Skyrim SE Data | `C:\Games\Steam\steamapps\common\Skyrim Special Edition\Data` (`$sky`) |
| Starfield install | `D:\SteamLibrary\steamapps\common\Starfield` (`$sf`) |
| MO2 mods folder | `$env:LOCALAPPDATA\ModOrganizer\Starfield\mods` (`$mods`) |
| Start the game for tests (through MO2, not Steam) | `C:\Modding\MO2\ModOrganizer.exe "moshortcut://Starfield:sfse_loader"`. MO2's "SFSE" entry points at `D:\Program Files (x86)\Steam\steamapps\common\Starfield` (not the install) and fails with error 267 (2026-12-02) |
| Converted outfits: S2SArmorTest.esm, meshes, morphs, `gear_fit.json` | `$mods\S2S Armor Test` (`$armor`) |
| Test NPCs: S2SFaceTest.esm, `faces.json` (NPC ids), face textures | `$mods\S2S Face Test` (`$face`) |
| Race heads test: S2SRaceTest.esm, head morph.dat, `race_heads.json` (NPC ids) | `$mods\S2S Race Test` |
| Converted hair / beards: S2SSkyrimHairs.esm | `$mods\S2S Skyrim Hairs` (`$hairs`) |
| Helmets test pack (2026-12-04): S2SHelmets.esm, `helmet_pack.json` | `$mods\S2S Helmets` |
| Merged looks-menu lists: S2SLooksMenu.esm (written by race_heads / skyrim_hairs; enable it, load it last) | `$mods\S2S Looks Menu` |
| Voice test (a second S2SFaceTest.esm under Sound\Voice) | `$mods\S2S Voice Swap Test` |
| More Sliders (face-bone mod) | `$mods\More-Sliders Complete` (`$ms`, `$cs`) |
| Beard matches (beard_match.json) | `C:\Modding\work\beards` |
| Outfit debug meshes (fit_debug.zip per NPC) | `C:\Modding\work\debug_<npc>` (ralof, ysolda, nazeem, saadia) |
| Exterior objects work folder (export / convert for skyrim_all, Oct 16) | `C:\Modding\work\sky_all` |
| Alternate-texture variants of the exterior's objects (8n; its own convert) | `C:\Modding\work\sky_alt` |
| Installed exterior (Tamriel on the planet; matches the game's SkyrimTerrainTamriel.esm, height offset 385 m) | `C:\Modding\staging\skyrim_all` |
| Other exterior builds (older) | `C:\Modding\staging\skyrim_objects`, `C:\Modding\staging\skyrim_tamriel` |
| Walled cities (2026-11-25): staged city / its terrain / registration + gates plugin | `C:\Modding\staging\sky_whiterunworld`, `..\sky_whiterunworld_terrain`, `..\sky_worlds_register` |
| City objects work folder (export / convert, resumable) | `C:\Modding\work\city_whiterunworld` |
| Installed cities (manifest; undo: `cities.ps1 -Uninstall`) | `$sf\Data\SkyrimCities.deploy.json` |
| Lux in Skyrim (2026-12-02, the lighting reference; 121 files in `$sky`, two lines in Skyrim's plugins.txt). Undo: `python -I scripts\game\skyrim_mod.py uninstall --manifest C:\Modding\work\s2s\skyrim_mods\lux.json` (Skyrim closed) | `C:\Modding\work\s2s\skyrim_mods\lux.json` |
| Interior batches (checklist step 11, Oct 23) | `C:\Modding\work\s2s\interiors`, `C:\Modding\work\s2s\checklist` |
| Riverwood <-> inn door build | `C:\Modding\work\s2s\riverwood_doors` |
| Bleak Falls Barrow (2026-12-14, `tools\owner\riverwood_doors.ps1 -Plugin SkyrimBleakFalls.esm`, all switches under "Working commands"; manifest `$sf\Data\SkyrimBleakFalls.deploy.json`) | `C:\Modding\work\s2s\bleak_falls` |
| Whiterun's interiors (2026-11-29, `tools\owner\whiterun_interiors.ps1`; plugin SkyrimWhiterun.esm, manifest `$sf\Data\SkyrimWhiterun.deploy.json`) | `C:\Modding\work\s2s\whiterun_interiors` |
| Whiterun's people (2026-11-30, `tools\owner\whiterun_npcs.ps1`: town_npcs.md, item_convert / face_fit logs) | `C:\Modding\work\s2s\whiterun_npcs` |
| Exterior navmesh (export, survey, compare.html) | `C:\Modding\work\s2s\riverwood_doors\navmesh` |
| Voice lines (skyrim_voice.py --out: lines.json + .wem / .ffxanim) | `C:\Modding\work\voice` |
| Voice files as installed (face_fit copies them) | `$face\Sound\Voice\S2SFaceTest.esm\S2S_<voice type>_<NPC>` |

## Queue for the next session (written 2026-11-09, in this order)

Each step says what to send back. A: read-only, Starfield may stay open; B: builds, Starfield closed; C: in game.

1. `git pull`
2. Done 2026-11-09: race probe (good), beast probe (fixed), readiness, magic and fire surveys (docs/npc/races.md,
   "Owner's run of the probes").
3. Done 2026-11-09: mouth probe (teeth placed, jawOpen found; docs/npc/races.md).
4. B: Embry's outfit, then the faces of all seven test NPCs (the head transfer changed, so every face changes):
   ```powershell
   python -I scripts\armor\gear_fit.py --skyrim-data $sky --starfield $sf --npc Embry --name Embry_outfit --out $armor --add --debug-dir C:\Modding\work\debug_embry
   python -I scripts\npc\face_fit.py --skyrim-data $sky --starfield $sf --out $face --npc Ralof --npc Ysolda --npc Nazeem --npc Saadia --npc Orgnar --npc Delphine --npc Embry --test-plugin --hairs-plugin $hairs --outfits-plugin "$armor\S2SArmorTest.esm" --beard-map C:\Modding\work\beards\beard_match.json --voice-lines C:\Modding\work\voice
   ```
   Send faces.json (and gear_fit.json if Embry's run complains).
5. B: the Riverwood build with the scheduled NPCs (always after a face_fit run: its ids move):
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture
   ```
   Flames: hearths burn Skyrim's flame layout with Starfield's LayeredFireV2 by default (`-FlameStyle layered`); `-FlameStyle particles` places Starfield's FireMed02 instead (a full build;
   `-ParticleFire 1CEDAB:0.8` picks the fire and its size); `-FlameStyle layered`: Skyrim's hearth flames burning with
   Starfield's LayeredFireV2 material, no particle fire; `-CandleStyle starfield`: Starfield's candle flame mesh and
   material fitted to Skyrim's teardrop (models only); `starfield`
   plays Starfield's fire animation on Skyrim-placed cards; default `skyrim`: Skyrim's textures on cards; switching redoes only the flame models. For a change to models / textures / materials only
   (flames, not doors / NPCs / furniture / lights), add `-AssetsOnly`: convert + install, the plugin is reused (needs
   one full build first).
6. C: in game: Embry's shirt shows, Delphine's dress does not clip at the shoulders, the faces (compare with Skyrim),
   Orgnar still at the bar. New in this build: cooking pots, the alchemy lab and the enchanter are Starfield
   crafting furniture: does anyone cook at a pot, and what does E on a pot / the alchemy lab open? (If it breaks
   something, rebuild with `-NoCrafting`.) Screenshots.
6b. Done 2026-11-09: Delphine's shoulders fixed (armpit skin limited to the underside, none under tight sleeves).
   The iron armour was converted with the old armpit: refit it when it is next tested and check its armpit when aiming.
6c. Done 2026-11-09: crafting stations. Alchemy lab, enchanter and cooking pot each open a Starfield menu (Starfield's
   recipes; Skyrim's own recipes are a later step).
7. Done 2026-11-09: race heads in game. Altmer / Bosmer / Dunmer / Orc shapes on Starfield's head, pointed ears both
   sides (stronger-side symmetry), normal skin. Open: the Orc mouth hangs open (teeth / mouth do not follow).

7b. B + C: the Orc race. Done: S2S_OrcRace exists and its NPCs animate (2026-11-09). Now the player side: the race
   lists two Orc face presets, and an optional player patch (S2SOrcPlayer.esm) makes the player an Orc, as the Exo
   Race mod does (setrace on the player did not take). Starfield closed:
   ```powershell
   git pull origin main
   python -I scripts\npc\race_heads.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Race Test" --new-races Orc --player-race Orc
   ```
   S2SOrcPlayer.esm lands in the S2S Race Test mod folder: tick it in MO2's plugin list after S2SRaceTest.esm (off
   = human player as before). In game: a NEW game (character creation as an Orc: presets, the Orc blend in each
   region), then a test save: `player.getisrace xx00080F` and `showlooksmenu player 1`. Screenshots.
   2026-11-10: the patch works on an existing save (getisrace 1.00), but showlooksmenu crashes when hovering facial
   hair. Open: is it our race or the looks menu itself - the same save with S2SOrcPlayer.esm off (human player),
   other categories (hair, eyebrows) as the Orc, and what a vanilla beard head part names
   (`npc_record_diff.py --type HDPT --find beard --show beard`). The dump: every beard names its valid races as
   FLST HeadPartsHumanRace (0024A024), without our race. Fixed: race_heads adds the new races to that list; rerun
   the command above, then the looks menu again.
   Owner: no crash any more, but not Orc-looking and several Face controls locked. Now the Orc shape is baked into
   the race's own head (default --race-shape baked); rerun the command above (same command), then the looks menu.
   Its output lists the baked head files; the mod folder gains meshes\s2s\races\orc and geometries\.
   Owner: Orc head shows; face rows garbled ("U", "Z"), shape pads and eye shape locked, eyebrows clip, mouth open.
   Fixed the row names (localized labels) and the presets (they had been added as face dials); same command again.
   Then: the face parts (eyes, lashes, brows, beards, teeth, jewelry) baked per race and sex too (same command; the
   output prints how many parts and how long; --no-bake-parts to skip).
   All ten races at once (each its own race, baked head + parts, Skyrim height); --player-race picks which one you
   play (Orc, Altmer, Bosmer, Dunmer, Nord, ...):
   ```powershell
   python -I scripts\npc\race_heads.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Race Test" --new-races all --player-race Orc   (keep race_heads.json next to S2SRaceTest.esm: face_fit reads the race list from it)
   ```
   The Orc race now also gets Skyrim's orc mouth (teeth + tusks) as its teeth; the run uses texconv and
   <Starfield>\Tools\ContentResources.zip for its texture (--texconv / --content-resources if elsewhere). Check in
   game: tusks show, sit in the mouth, and drop with the jaw when talking.
   Dialogue that fits the story (2026-11-10: lines whose Skyrim conditions do not hold at the start of a new game -
   Delphine's dragon mounds, Embry's romance lines - are left out; docs/npc/voice-pipeline.md). Rerun the voice
   step (lines already converted are reused, so only new ones go through Wwise / lips), then face_fit (step 4's
   command) and the Riverwood build (step 5):
   ```powershell
   python -I scripts\npc\skyrim_voice.py --skyrim-data $sky --out C:\Modding\work\voice --npc Ralof --npc Ysolda --npc Nazeem --npc Saadia --npc Orgnar --npc Delphine --npc Embry --ffmpeg <ffmpeg.exe> --starfield $sf --wwise --lips
   ```
   Looks probe (read-only; send look_probe.md): skin tones and eye colours, and how the aliens mod adds its green skin
   (its .esm path from MO2; leave --plugin out if unsure):
   ```powershell
   python -I scripts\npc\look_probe.py --starfield $sf --out C:\Modding\work\races --plugin "<aliens mod>.esm"
   ```

7d. B + C: Riverwood's NPCs on their own races (Faendal a Bosmer, the rest Nords, the Valerius siblings
   Imperials). After the race build with all races (step 7b's command with `--new-races all`), face_fit with
   `--races-plugin` (EditorIDs it cannot find are printed: tell me and I fix the list), then the Riverwood build:
   ```powershell
   python -I scripts\npc\face_fit.py --skyrim-data $sky --starfield $sf --out $face --npc Ralof --npc Ysolda --npc Nazeem --npc Saadia --npc Orgnar --npc Delphine --npc Embry --npc Faendal --npc Alvor --npc Sigrid --npc Hod --npc Gerdur --npc Sven --npc Hilde --npc CamillaValerius --npc LucanValerius --test-plugin --hairs-plugin $hairs --outfits-plugin "$armor\S2SArmorTest.esm" --beard-map C:\Modding\work\beards\beard_match.json --voice-lines C:\Modding\work\voice --races-plugin "$mods\S2S Race Test\S2SRaceTest.esm"
   ```
   In game: placeatme Faendal's test NPC (faces.json): Bosmer head and ears, his own face on top; a Nord looks like
   before. S2SRaceTest.esm must load before S2SFaceTest.esm.
7e. A (read-only): children (docs/npc/races-roadmap.md "Children"): Starfield's child race and child heads.
   ```powershell
   python -I scripts\npc\npc_record_diff.py --type RACE --a "$sf\Data\Starfield.esm" --b "$sf\Data\Starfield.esm" --find child --show ChildRace > child_race.txt
   python -I scripts\npc\npc_record_diff.py --type HDPT --a "$sf\Data\Starfield.esm" --b "$sf\Data\Starfield.esm" --find child --show child_head > child_parts.txt
   python -I scripts\npc\npc_record_diff.py --type RACE --a "$sky\Skyrim.esm" --b "$sky\Skyrim.esm" --find child --show ChildRace > sky_child_race.txt
   python -I scripts\npc\npc_record_diff.py --type ARMA --a "$sf\Data\Starfield.esm" --b "$sf\Data\Starfield.esm" --find child --show coracoe > child_outfit.txt
   ```
   Then, with the outfit's model path from child_outfit.txt (its MOD3 line, the female model):
   `python -I scripts\tools\model_bounds.py --sf-data "$sf\Data" --model "<that path>"` (does a vanilla child outfit
   stand ~1.5 m tall like an adult's, or child height?). Send the four .txt files and that output.
7f. A (read-only): loose items with physics (docs/interior/items.md): which vanilla items' bodies we can borrow.
   ```powershell
   python -I scripts\interior\item_physics_probe.py --sf-data "$sf\Data" --out C:\Modding\work\items
   ```
   Send C:\Modding\work\items\item_physics_probe.md.
7f2. A (read-only, 2026-11-20): the loose items' physics in full, and how sound records name Wwise events.
   ```powershell
   python -I scripts\interior\item_body_dump.py --sf-data "$sf\Data" --out C:\Modding\work\items
   python -I scripts\armor\sound_records.py --starfield "$sf" --skyrim-data "$sky" > sound_records.txt
   ```
   Send C:\Modding\work\items\item_bodies.md, item_bodies.json and sound_records.txt.
7g. A (read-only): what a creature is made of in both games, for the Riverwood chicken test
   (docs/research/tes4skyrim.md, "Suggested next steps"):
   ```powershell
   python -I scripts\armor\creature_probe.py --starfield-data "$sf\Data" --sf-race CritterRace --sf-race QuadrupedARace > critter_probe.txt
   ```
   Done 2026-11-17 (three runs; docs/npc/creatures.md). Next: the chicken's models and a vanilla creature
   skeleton.nif (what nodes and extra data a Starfield creature skeleton carries):
   ```powershell
   python -I scripts\armor\creature_probe.py --skyrim-data "$sky" --starfield-data "$sf\Data" --sf-race CritterRace > creature_models.txt
   ```
   Send creature_models.txt. (Done 2026-11-17; re-run the same command once more: it now prints how the critter's
   skeleton.nif nests and which bones its physics names; send it as creature_models2.txt.) Done. Next, which model
   the critter's body is (race / NPC skin -> armor -> model), Starfield only:
   ```powershell
   python -I scripts\armor\creature_probe.py --starfield-data "$sf\Data" --sf-race CritterRace > critter_skin.txt
   ```
   Send critter_skin.txt. (Done 2026-11-17.)
7h. B + C: the chicken in the critter's place (docs/npc/creatures.md, "The first test"). Starfield closed:
   ```powershell
   python -I scripts\npc\creature_build.py --skyrim-data "$sky" --starfield-data "$sf\Data" --calumi $calumi --out "$mods\S2S Chicken Test"
   ```
   Enable "S2S Chicken Test" in MO2 (loose files, no plugin). In game: `player.placeatme 2C180F`. Send
   "$mods\S2S Chicken Test\creature_build.json" and say what stands there (chicken? textured? idles / walks?).
   Disable the mod after: it replaces the critters' rig.
7i. B + C: bisect the chicken's distance freeze on the vanilla trilobite (docs/npc/creatures.md). Starfield closed,
   "S2S Chicken Test" disabled:
   ```powershell
   python -I scripts\npc\critter_roundtrip.py --starfield-data "$sf\Data" --calumi $calumi --what clips --out "$mods\S2S Critter Clip Test"
   python -I scripts\npc\critter_roundtrip.py --starfield-data "$sf\Data" --calumi $calumi --what rig --out "$mods\S2S Critter Rig Test"
   ```
   Enable ONE of the two at a time; in game `player.placeatme 2C180F` and walk off. Say which (if either) makes the
   vanilla trilobite freeze and slide a few feet away; send critter_roundtrip.json if it lists errors.
   [Later, 2026-11-17 19:11: done; the rig test froze, fixed by the per-bone rig fields (creatures.md fix 11).
   Delete the "S2S Critter Clip Test", "S2S Critter Rig Test" and "S2S Rig Fix A/B/C" mods.]
7j. B + C: the chicken as a race of its own (docs/npc/creatures.md, "own race"). Starfield closed; disable
   "S2S Chicken Test" (the critter-replacing build) and, for this test, "S2S AnimInfo" (the stance index; one loose
   index at a time):
   ```powershell
   python -I scripts\npc\creature_build.py --skyrim-data "$sky" --starfield-data "$sf\Data" --calumi $calumi --out "$mods\S2S Chicken Race" --own-race
   ```
   Enable "S2S Chicken Race" and S2SCreatures.esm in MO2. Then the Creation Kit index for the new folder: in MO2's
   executables, copy "CreationKit (1)" as "CreationKit (creatures)" with the argument
   `-GenerateAnimInfo:S2SCreatures.esm` instead of S2SStances.esm and the output folder
   `C:\Modding\work\s2s\animinfo_creatures`; run it, wait for it to close, then:
   ```powershell
   $src="C:\Modding\work\s2s\animinfo_creatures\Meshes\AnimTextData"; $dst="$mods\S2S Creature AnimInfo\Meshes\AnimTextData"
   robocopy "$src\AnimationFileData" "$dst\AnimationFileData" /MIR
   robocopy "$src\AnimationOffsets" "$dst\AnimationOffsets" /MIR /XF PersistantSubgraphInfoAndOffsetData.txt
   Get-ChildItem "$src\GeneratedSubgraphData" | Select-Object Name, Length
   ```
   Enable "S2S Creature AnimInfo". In game: `help S2S_Chicken 4` gives the NPC's FormID; `player.placeatme <id>`.
   Say whether it animates (or stands in the reference pose), and send creature_build.json and the
   GeneratedSubgraphData listing. A vanilla trilobite (`player.placeatme 2C180F`) should look like a trilobite again.
7k. B + C: Dorthe and Frodnar from Realistic RS Children (docs/npc/children-mods.md). Starfield closed. The three
   Skyrim mods are found by their files in MO2's Skyrim mods folder or C:\Modding\work\child mods (2026-11-19: the
   4.5 unpacked there was missed, an empty --skyrim-mod stopped the run); a mod not found is left out (check the
   printed paths). Hair textures: only the regular KS Hairdos SSE (Nexus SSE 6817, the one Realistic RS Children is
   made against), its .7z unpacked in C:\Modding\work\child mods and found by its plugin (KS Hairdo's.esp, loose files under
   Data) - no retextures, no SMP repack (2026-11-19, owner: the first search also took the Salt and Wind retextures and KS Hairdos SMP unasked):
   ```powershell
   git pull
   $skymods="$env:LOCALAPPDATA\ModOrganizer\Skyrim Special Edition\mods"; $childmods="C:\Modding\work\child mods"
   $findmod={ param($file) @(Get-ChildItem $skymods -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName $file) } | ForEach-Object FullName) + @(Get-ChildItem -LiteralPath $childmods -Recurse -Depth 3 -Filter $file -File -ErrorAction SilentlyContinue | ForEach-Object DirectoryName) | Select-Object -First 1 }
   $rsc=& $findmod "RSkyrimChildren.esm"; $rrsc=& $findmod "RealisticRSChildren.esp"
   $rrsc47=@(Get-ChildItem $skymods,$childmods -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "Realistic" -and $_.Name -match "4\.7|update" } | ForEach-Object FullName) | Select-Object -First 1
   Get-ChildItem -LiteralPath $childmods -Filter "*.7z" | Where-Object { $_.Name -match "KS.*Hairdo" -and $_.Name -notmatch "SMP|Salt|Sassy|Retex" -and -not (Test-Path -LiteralPath (Join-Path $childmods $_.BaseName)) } | ForEach-Object { New-Item -ItemType Directory -Path (Join-Path $childmods $_.BaseName) | Out-Null; tar -xf $_.FullName -C (Join-Path $childmods $_.BaseName) }
   $ks=@(Get-ChildItem -LiteralPath $childmods -Recurse -Depth 4 -Filter "KS*Hairdo*.es?" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "SMP|Wigs" } | ForEach-Object DirectoryName | Select-Object -Unique)
   $skyargs=@(); foreach ($m in @($ks) + @($rsc,$rrsc,$rrsc47)) { if ($m) { $skyargs += "--skyrim-mod"; $skyargs += $m } }
   "RS: $rsc`nRealistic: $rrsc`nupdate: $rrsc47`nKS Hairdos: $($ks -join ' | ')"
   python -I scripts\npc\face_fit.py --skyrim-data $sky --starfield $sf --out $face --npc Ralof --npc Ysolda --npc Nazeem --npc Saadia --npc Orgnar --npc Delphine --npc Embry --npc Faendal --npc Alvor --npc Sigrid --npc Hod --npc Gerdur --npc Sven --npc Hilde --npc CamillaValerius --npc LucanValerius --npc Dorthe --npc Frodnar --test-plugin --hairs-plugin $hairs --items-plugin "$mods\S2S Clothes\S2SClothes.esm" --outfits-plugin "$armor\S2SArmorTest.esm" --beard-map C:\Modding\work\beards\beard_match.json --voice-lines C:\Modding\work\voice --races-plugin "$mods\S2S Race Test\S2SRaceTest.esm" --texconv C:\Modding\tools\texconv.exe --skyrim-mods-dir $skymods @skyargs --child-shape-npc Frodnar --child-shape-npc Dorthe --shape-npc Faendal
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture
   ```
   (--shape-npc: Faendal's own head, 2026-11-19; his hairstyle from the hairs plugin is reshaped to it.)
   (--items-plugin: the shared item outfits every adult wears since 9c; 2026-11-19 a run without it left Hilde
   unclothed. --texconv: the children's own hair, from their FaceGen NIFs, since 2026-11-19.) KS Hairdos empty: the
   children's hair textures are missing (faces.json says which) - put KS Hairdos SSE's .7z (Nexus SSE 6817) in
   C:\Modding\work\child mods and run again. Send faces.json's child_hair, child_skin_tones and Dorthe / Frodnar rows. In game:
   Dorthe and Frodnar in Riverwood (or placeatme their test NPCs, faces.json "console"): child size, their own faces
   and hair, a lighter skin; clothes are still the template child's.
   2026-11-19: three light child tones (lightest body + a lighter face each); Frodnar (0A000814) gets the middle
   one, --child-controls adds "Frodnar (Face13)" (darker) and "Frodnar (Face22)" (lighter) - `help Frodnar 4`.
   Side by side in daylight: whose face matches his hands? (--child-shape-npc Frodnar: his
   feature-matched face shape; Dorthe waits.)
7l. B + C: women's faces and shoulders (docs/npc/races.md, 2026-11-19). Every adult's baked face is now recoloured
   to its body tone: run 7k's block again, then in game Hilde, Gerdur, Delphine, Ysolda, Sigrid: face vs neck / hands.
   Shoulders (Hilde, Gerdur, the barkeeper clothes): skin through the dress on the shoulder tops / upper back on
   NPCs standing. Cause (verified on the owner's staged files, 2026-11-19): the skin piece has the game body's own
   bone binds (since 11-07), the dresses binds from the skeleton; on the arm bones they differ (Biceps 22 mm), so in
   game the skin is drawn 9-14 mm from where the fit put it and comes through tight shoulders (Hilde's, Gerdur's;
   Ysolda's looser dress hides it). Fix: women's outfits take the body's binds too (the 12 mm raise is undone; men's
   outfits not touched, not refitted). The three that look wrong, female versions only, Starfield closed:
   ```powershell
   git pull
   python -I scripts\armor\item_convert.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Clothes" --armor ClothesFarmClothes02 --armor ClothesFarmClothes03 --armor ClothesBarKeeper
   ```
   Male versions print "fitted before, reused". Item ids stay the same, so no face_fit rerun is needed. In game:
   Hilde, Gerdur, Saadia standing: shoulders covered? Sleeves / arms still sitting right?
7m. B + C (2026-11-20): Gerdur's hands through her gloves (the gloves take the hands mesh's own binds, female only)
   and the face colour on everyone (yesterday's recolour, not built yet). Starfield closed:
   ```powershell
   git pull
   python -I scripts\armor\item_convert.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Clothes" --armor ClothesFarmGloves03
   ```
   It prints "hand bones on the hands mesh's own binds: up to N mm" (send N). Then 7k's block again (face colour).
   In game: Gerdur's hands vs gloves; Gerdur's / Delphine's face and neck vs the chest skin.
7n. B + C (2026-11-20): gloves Skyrim's way, both sexes (owner): items on Skyrim's hands slot hide Starfield's
   hands and bring a hand skin piece cut from them where Skyrim's glove shows skin. The three hand items, both
   sexes on purpose (--refit-male), Starfield closed:
   ```powershell
   git pull
   python -I scripts\armor\item_convert.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Clothes" --armor ClothesFarmGloves03 --armor ArmorHideGauntlets --armor PrisonerCuffs --refit --refit-male
   ```
   Each sex prints "hand skin: N of M Starfield hands vertices ... (naked hands hidden)". In game: Gerdur's gloves
   (fingertips show, nothing through the leather), Ralof's cuffs (whole hands), a man in the farm gloves; first
   person in gloves (hands may be missing).
7o. B + C (2026-11-20): the children's own clothes (RS Children Overhaul's, docs/npc/children-mods.md "Clothes").
   Starfield closed. 7k's block's first lines first (they set $skymods and $skyargs: the child mods), then:
   ```powershell
   git pull
   python -I scripts\armor\item_convert.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Clothes" --npc Dorthe --npc Frodnar --race NordRaceChild --skyrim-mods-dir $skymods @skyargs
   ```
   It prints the load order, "child body (0RCOSkinNakedChildren): ..." per fit and "children's clothes: addons on
   ChildRace ...". Then 7k's face_fit line and the Riverwood build again (the children's records now name those
   outfits; faces.json test_npc.outfit / item_outfit per child). In game: Dorthe and Frodnar in their own clothes -
   size, gaps or skin through them, the skin colour at the bare arms / neck.
7p. B + C (2026-11-20): wine bottle item test (docs/interior/items.md). Starfield closed:
   ```powershell
   git pull
   python -I scripts\interior\item_test.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Item Test"
   ```
   Enable **S2S Item Test**. In game `help S2S_ 4` lists the item; `player.placeatme <id>`: does it fall and settle,
   tip over when pushed, pick up (its Skyrim name), drop, drink? Send item_test.json from the mod folder.
8g. (2026-11-21) Ground textures fading instead of meeting in straight lines (Starfield closed):
   powershell -ExecutionPolicy Bypass -File tools\owner\terrain_blend.ps1
   (fast: only the ground texture layers are recomputed, heights kept; default -Blend smooth, Skyrim's own soft mix,
   verified 2026-11-22; -Blend noise / solid for the older looks; the terrain as built is kept in
   skyrim_all\btd_before_blend). For a wrong texture at a spot (the grey-blue "snow"): in game
   `player.getpos x` / `y`, then python -I scripts\terrain\ground_at.py --skyrim "$sky\Skyrim.esm" --terrain
   C:\Modding\staging\skyrim_all --pos <x> <y> --spawn-at 225.70 -627.74
8za. (2026-12-07) The sea round Skyrim as WaterOceanDark, the rivers' water (it is the planet's own ocean, which
   took WaterOceanClear from the vanilla biome it copies; make_planet.py now writes WaterOceanDark, this patches the
   current build in place). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\ocean_water.ps1
   In game: the sea from the coast (Solitude, Dawnstar, Winterhold), near and far. Undo: -Restore. Another type:
   -Water 0560CF (WaterOceanClear, before) / 0560D1 (WaterOceanAlgae).
8z. (2026-12-07) TEST: river water in distant LOD. Rounds 1-3 RESULTS: magenta; flat light blue and still; waves
   move, colour 2,5,6 matches the near water but a square grid shows. Round 4 (now the default): colour 2,5,6, the
   pieces exactly 16 m (no overlapping seams), calmer waves. Run lod_snow_test.ps1 before this, not after (it
   rewrites the same files). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\river_lod_test.ps1
   In game: look over a lake 1 km+ away. Send: is the grid gone, does it still match the near water. Tune:
   -WaveSlope 0.15 (calmer) / 0.6 (rounds 2-3), -ScrollSeconds 10 / 0, -Colour "R,G,B", -Roughness 0..255.
   Undo (the LOD as before the test):
   powershell -ExecutionPolicy Bypass -File tools\owner\river_lod_test.ps1 -Restore
8y. (2026-12-07) Tamriel's rivers as WaterOceanDark (the colour picked in the 8x test; patches the staged exterior and
   reinstalls it, nothing else changes). Undo the 8x test first if it is still installed (the script checks). Starfield
   closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\river_water.ps1
   In game: coc SKY_TamrielRiverwoodSpawn and look at the river. Another water type: -WaterType 0560CF (WaterOceanClear),
   0560D1 (WaterOceanAlgae), 01C0CC (WaterClearLake, as before). Undo (the staged exterior as it was, reinstalled):
   powershell -ExecutionPolicy Bypass -File tools\owner\river_water.ps1 -Restore
8x. (2026-12-07) TEST: does river water drift at all (Riverwood's river in four parts, upstream first, each its own
   colour; nothing else changes). First round (speed 1.5, a flow-map material) looked the same as the plain river.
   If the first round is still installed, undo it first (-Restore). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1
   In game: coc SKY_TamrielRiverwoodSpawn and walk the river; the command lists where each part is. Upstream ->
   downstream: speed 0 as now (WaterClearLake), speed 5 WaterSilt, speed 20 WaterOceanAlgae, speed 80
   WaterOceanDark. Send per colour: does the surface move, which way. Other speeds: -Speeds "0,10,40" (restore first).
   Undo (puts the river back exactly):
   powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1 -Restore
8w. (2026-12-07) TEST 3: snow rocks glossy black from afar: give the snow materials vanilla's distant material (snow
   only, owner chose the snow look). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\snow_lod_material.ps1
   Look at the cliff 0A00B486 and the snowy slopes from 100 m+: white instead of black?
   Undo: the same with -Restore.
   RESULT 2026-12-07: fixed (no more black from afar); keep it. snow_bake now writes the far material itself.
8v. (2026-12-06) TEST 2: snow rocks black from afar: far away the snow materials draw the rock layer. Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\snow_lod_layer.ps1 -Layer 0
   Undo: the same with -Layer 1. RESULT: no help; undone 2026-12-07 (it took the snow off nearby rocks).
8u. (2026-12-06) TEST: snow rocks black from afar. Only the RockL02 snow boulders, vertex alpha opaque. Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\snow_bake.ps1 -Model "Landscape\Rocks\RockL02.nif" -VertexAlpha opaque
   Look at the boulders (console player.moveto 0A018E40) up close and from 200 m+: still snowy near, still black far?
   Undo: the same command without -VertexAlpha opaque.
8t. (2026-12-04) TEST: snow on distant objects (object LOD draws the snow version wherever an object has snow up
   close; everything else in the LOD stays exactly as installed). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\lod_snow_test.ps1
   Undo (back to the LOD you had before the test, byte for byte):
   powershell -ExecutionPolicy Bypass -File tools\owner\lod_snow_test.ps1 -Restore
   Look from far away at snowy mountains and rocks; send whether they show snow, look plain, or go black.
8s. (2026-12-07) TEST: distant objects exactly as Skyrim's LOD (owner: "trees aren't a part of the LOD list", Bleak
   Falls' bridges missing from afar, "mountain rocks, cities, but not necsarrily everythinggggg"). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\object_lod.ps1
   (Skyrim's flagged statics drawn through Skyrim's LOD meshes, 665 converted into C:\Modding\work\sky_lod; Visible
   When Distant references with their own (snow) model; the 40,751 trees of Skyrim's tree LOD in the two nearest levels,
   -TreeLevels "1,2,4,8" for all, "" for none. Roads, tundra, rocks, dirt cliffs and snow drifts stay as the old LOD
   drew them (owner 2026-12-07; -Keep "" for Skyrim's rule only); other small pieces leave LOD as in Skyrim.
   Every object draws its own full model, as the old LOD did (Skyrim's low-poly LOD models looked blobby and floated
   over the ground near Whiterun; -LodMeshLevels "4,8" tries them in the far levels only).)
   Look at: trees from afar, Bleak Falls Barrow's bridges, Whiterun from the plains, frame rate.
   Undo (back to today's LOD exactly): the same with -Restore.
8r. (2026-11-25) Snow on rocks, baked into the objects (verified in game on the RockL02 boulders). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\snow_bake.ps1
   (all 4,880 snowy variants; Claude staged it on 2026-11-25; rerunning is safe: existing variants are kept,
   their models and snow materials refreshed.) Test boulders: console player.moveto 0A018E40 or 0A018194.
8q. (2026-11-25) Snow on rocks (Starfield's global snow layer on Skyrim's snowy cells). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\snow_layer.ps1      (-Off removes it)
   Result (2026-11-25): no snow in game; the engine ignores the cell layer outdoors. Removed again from the staging.
8p. (2026-11-25) Ground textures at Skyrim's size, gentler bumps (verified in game: matches the roads). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\ground_heights.ps1
   (Claude ran it with -NormalStrength 0.5. Other bump strengths: -NormalStrength 0.35 flatter, 0.7 more relief;
   always from the kept originals.)
8o. (2026-11-25) Exterior objects lit like Skyrim (the road's sheen in low sun). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\object_specular.ps1
   (converts every exterior object again with its Skyrim specular, sky_all then sky_alt, about an hour; copies the
   changed files into the staging; reinstall). Claude converts with -NoInstall while you play, then installs.
8n. (2026-11-25) Skyrim's snowy roads and ground-matched rock piles (alternate textures). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\alt_textures.ps1
   (1,002 mesh + texture variants for 25,935 placed objects, converted in C:\Modding\work\sky_alt, added to the
   staged exterior in place; reinstall. The exterior is now two archives: textures in
   "SkyrimTerrainTamriel_Mars - Main.ba2"). Claude ran it on 2026-11-25. In game: the road at Hollyfrost Farm (snow on
   the cobbles, snowy edges), snowy rock piles and drifts, mountain trims matching the ground. Missing textures
   everywhere (purple / white) would mean the second archive did not load: say so.
8m. (2026-11-24) Skyrim's grass on EVERY grassy texture (S2SGrass SFSE plugin, after 8l worked). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\grass_hook.ps1
   (builds S2SGrass.dll with xmake; terrain back to the converted textures; reinstall; grass mod with every texture's
   cover, S2SGrass.ini and S2SGrass.dll in its SFSE\Plugins). Start through SFSE. In game: the fall forest beside
   Riverwood, the Reach, marshes: grass where Skyrim has it? Send Documents\My Games\Starfield\SFSE\Logs\S2SGrass.log
   (lines "overlay palette ... given our ground cover"). -GrassOnly rebuilds only the grass mod.
   Second run (after the terrain fix: rock ground had drawn Nirn's vanilla ground): the same command, without -GrassOnly
   (it reinstalls the terrain).
   Third (look-alike twins kept grassy; terrain recomputed by Claude in the staging): the same command again.
   For a bare spot: player.getpos x / y there AND right after coc SKY_TamrielRiverwoodSpawn in the same session
   (ground_at.py --spawn-at; the shift changes between sessions).
8l. (2026-11-24) Skyrim's grass on all of Tamriel, 7 grass textures (after 8k worked). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\grass_tamriel.ps1
   (terrain: the 7 textures as slot placeholders everywhere; reinstall; grass mod with all 7 covers, own material,
   flat paths, clamp, no terrain tint). In game (S2S Grass Native on, coc SKY_TamrielRiverwoodSpawn): grass on fields,
   the pine forest floor, rocky ground, snowy grass, tundra, fall forest? -GrassOnly rebuilds only the grass mod;
   -Restore puts the terrain back. The 1 km test of 8k is included (it starts from the terrain before 8k).
8k. (2026-11-24) Grass test, one LDefault slot (docs/re/ground-cover-density.md route A). Starfield closed:
   powershell -ExecutionPolicy Bypass -File tools\owner\grass_slot_test.ps1
   (terrain: LFieldGrass02 painted as LDefault006Base in 1 km around Riverwood's bare forest flat, quadrant 58, 76;
   reinstall; grass mod rebuilt with only that texture's grass in the biome's Base slot, threshold 0.1). In game
   (S2S Grass Native on, coc SKY_TamrielRiverwoodSpawn): does grass grow ACROSS that flat now, and does the ground
   still look the same? -Restore puts the terrain back.
   Second run (after the first gave pale "snow" ground and no grass; terrain stays): add -GrassOnly. If the ground is
   field grass again but bare: -GrassOnly -Control (a vanilla moss cover instead of the Skyrim grass).
   Third run (second gave the same pale ground, no grass): -GrassOnly -Control (now also rewrites the mask's ANAM).
   Third run worked (vanilla grass across the field). Fourth: -GrassOnly (no -Control): our Skyrim grass, same route.
   Fourth gave bare field-grass ground. Fifth: -GrassOnly again (now without the template's water clamps).
8j. (2026-11-22) Grass test, terrain byte 6 (Starfield closed): powershell -ExecutionPolicy Bypass -File
   tools\owner\terrain_byte6.ps1 -Mask FlatOut ; -Restore undoes it. With S2S Grass Native (--control) on.
8i. (2026-11-22) Skyrim's grass as Starfield grass (wind, fade), through Nirn's own biome under Riverwood:
   python -I scripts\terrain\skyrim_grass_native.py --skyrim "$sky\Skyrim.esm" --skyrim-data $sky --starfield $sf
   --terrain C:\Modding\staging\skyrim_all --texconv C:\Modding\tools\texconv.exe --out "$mods\S2S Grass Native"
   Enable S2S Grass Native in MO2 with S2SGrass.esm after SkyrimTerrainTamriel_Mars.esm. --control instead grows a
   vanilla Jemison grass on every converted texture (tells our grass apart from the route).
   Working route (2026-11-23): add --biome-masks all --vanilla-paths --coverage 100 --vanilla-material auto (Skyrim
   shapes over the free vanilla grass paths, each family in the closest game grass material; terrain_byte6.ps1 first).
   Tuning: --density-scale N (Skyrim's density x N), --family-material forestgrass,fieldgrass=Bladed\GrassCityShort01
   (any material from grass_model_compare.py --list-materials, path under Materials\Landscape\Grass).
   Which grass should grow at a spot (read-only): in game `player.getpos x` / `y`, then
   python -I scripts\terrain\grass_at.py --skyrim "$sky\Skyrim.esm" --terrain C:\Modding\staging\skyrim_all
   --grass "$mods\S2S Grass Native" --skyrim-pos X Y   (Skyrim's own getpos at the spot)
   2026-11-23: ground textures and grass now read Skyrim as loaded (Update.esm + DLC over Skyrim.esm). To bring the
   installed terrain up to it: terrain_blend.ps1, then terrain_byte6.ps1 -Mask FlatOut, then the grass build again.
8h. (2026-11-22) Ground colour against Skyrim at a spot (read-only): in game `player.getpos x` / `y`, then
   python -I scripts\terrain\ground_tone.py --skyrim "$sky\Skyrim.esm" --terrain C:\Modding\staging\skyrim_all
   --pos X Y --spawn-at 225.70 -627.74 --radius 20
   Prints per Skyrim texture there: Skyrim's diffuse colour, the vertex colour Skyrim multiplies it by there, the
   Tamriel-wide tint our build bakes in, Skyrim's look against ours, and the area's mix both ways.
8f. (2026-11-21) Outdoor items: with -Items, Riverwood's outdoor food, drink, potions and clutter become real items
   too (step 1 prints "outdoor items around Riverwood: N references", step 2e "outdoors: N items", step 3 "outdoor
   items: N references ... statics hidden under them"). -NoOutdoorItems leaves them as statics.
8e. (2026-11-21) Light size (area lights) for the hot spots on walls / tables right at a light. Same as 8b, now 36
   tiles (6 x 6): fly a little higher (about 40 - 50 m) so all of them are in view. Rows 5 and 6 (nearest you on
   arrival) are sphere lights of 0.5 and 1.5 m; analyze prints them as test_a0.5 / test_a1.5 next to test_e1 (a point
   light). A fresh full build with -LightCalib is needed (the layout changed).
8d. (2026-11-21) Lighting: an auto exposure that can adapt per view (range 0 .. 10) with a working compensation
   (-ExposureCompensation, default -2; if everything gets brighter, use +2). Full build, then the inn shots + Faendal's.
8c. (2026-11-21) Lighting: each light fitted to the distance its light lands (from the calibration). Full build
   without -LightCalib, then the usual inn shots + Faendal's house. Off for comparison: LIGHT_DISTANCE_FIT 0 under "*"
   in C:\Modding\work\s2s\riverwood_doors\convert\lighting.json.
8b. (2026-11-21) Light falloff calibration (docs/interior/lighting-model.md). Build with the test cell, then in game:
   `coc FO4Port_S2SLightCalib`, `tfc`, fly straight up about 30 - 40 m above the middle of the grid of lit tiles (north,
   ahead of you when you arrive), look straight down so all 30 tiles are in view, `tm` (hide the HUD), screenshot.
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items -LightCalib
   Then: python -I scripts\interior\light_calib.py analyze --work C:\Modding\work\s2s\riverwood_doors --shot <screenshot.png>
8a. (2026-11-21) Lighting: exposure that adapts to what you look at, like Skyrim's (default; -Exposure fixed for
   the previous behaviour). Full build, then the same inn screenshots (hall, side room, bedroom, stairs, basement) and
   one house. Range: -ExposureMin 4 -ExposureMax 8: ExposureMin sets the level (higher
   = darker; at 1 the inn was 2 - 3.7 stops over Skyrim). -ExposureCompensation showed no effect.
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items
7z. (2026-11-21) Lighting: Skyrim's ambient as each room's environment light (docs/interior/lighting-model.md). A full
   build (step 1 writes it); then the same screenshots, the stairs and a dark corner most of all.
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items
   Brighter / darker corners: -AmbientScale 300 / 75 (default 150). Without it: ENV_AMBIENT 0 under "*" in lighting.json.
7y. (2026-11-21) Starfield's own lights (read-only), for the lighting work: send the printed output.
   dotnet run --project dotnet\SfInspect -- "$sf\Data\Starfield.esm" lightstats
7x. (2026-11-21) Lighting: each room's lights now carry Skyrim's eye adaptation (the inn brighter, Sven's dimmer;
   docs/interior/lighting-model.md). A plugin change: the full build. Then retake the same screenshots as the 12:03
   set (inn hall, candle table, stairs, bedroom, basement, hearth house), Skyrim's too if the framing differs.
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items
   To compare with the rule before: add LIGHT_ADAPT 0 under "*" in C:\Modding\work\s2s\riverwood_doors\convert\lighting.json.
7w. (2026-11-21) Starfield image spaces (read-only): their exposure settings, for the lighting work. Send the printed
   output and zip the folder:
   dotnet run --project dotnet\SfInspect -- "$sf\Data\Starfield.esm" imgsdump C:\Modding\work\imgs
7v. (2026-11-21) Lighting audit (read-only, no build, Starfield may stay open): how Skyrim lights each Riverwood
   room against what we place (docs/interior/lighting-model.md). Send the printed summary (or light_audit.json):
   python -I scripts\interior\light_audit.py --skyrim "$sky\Skyrim.esm" --work C:\Modding\work\s2s\riverwood_doors
7u. (2026-11-21) Soft candles v3: dimmer (no longer one clipped white blob), no pink edge. `-AssetsOnly` again;
   `-CandleExposure 2` (dimmer) or `4` (brighter) to try others, default 3 (was 5: "awfully white"):
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -AssetsOnly
7t. (2026-11-21) Soft candles v2: no longer see-through near walls / from above, warmer. Flame-only change, so
   `-AssetsOnly` is enough (Starfield closed):
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -AssetsOnly
7s. (2026-11-21) riverwood_doors.ps1 now prints a short summary per step, each step's time, and a time table at the
   end; the full output is in `C:\Modding\work\s2s\riverwood_doors\logs\riverwood_doors_last.log` (send that file
   when asked for the build output). `-FullLog` prints everything as before.
7r. B + C (2026-11-21): soft candle flames (our own smooth flame flipbook with a halo, the default -CandleStyle now)
   and the buzz (looping sounds taken off copied lights / furniture). A full build (the sound change is in the plugin):
   ```powershell
   git pull
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items
   ```
   Step 3's log ends with "looping sounds removed from copies of: ..." (or none). In game: candles, and is the buzz gone?
   `-CandleStyle skyrim` brings back Skyrim's own candle cards.
7q. B + C (2026-11-21): Riverwood's placed food, drink, potions, ingredients and clutter (plates, tankards, baskets ...)
   as real items (docs/interior/items.md
   "Placed items"): the full Riverwood build with `-Items`. Starfield closed:
   ```powershell
   git pull
   powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items
   ```
   Step 2e prints each Skyrim item, the vanilla Starfield item it copies (size vs size) and the skipped ones. In game:
   the Sleeping Giant Inn's bottles, bread, cabbages: do they stay put at load (not jump or fall through), sit on
   the tables at the right height, get knocked over, pick up with their Skyrim name, get eaten / drunk? Send
   `C:\Modding\work\s2s\riverwood_doors\items.json` and the 2e lines.
7c. C (2026-11-25): **Whiterun through its gate** (docs/terrain/skyrim-cities.md "Whiterun through its gate"). Already
   built and installed into Starfield\Data by Claude (nothing to run). In MO2: refresh (F5), tick
   **SkyrimTerrainWhiterunWorld.esm** and **SkyrimWorlds_Register.esm** and drag them right after
   SkyrimTerrainTamriel_Mars.esm (the register plugin after the city). In game: `coc SKY_TamrielRiverwoodSpawn`, then
   go to Whiterun's main gate (about 570 m north of the Riverwood arrival; or `player.setpos x 272`, `player.setpos y
   -106`, `player.setpos z 340`, unverified: the console may take other units), use the gate. Send: does the gate
   prompt show and load Whiterun; do you land just inside the gate on the ground; does the city look like Tamriel's
   ground and objects (textures, roads, snow-free); use the gate back out (lands outside Tamriel's gate); and
   does Tamriel still load as before (Riverwood's inn door too). `coc SKY_WhiterunWorldCell5M2Spawn` goes straight to the
   Plains District but may land under the terrace floor (`tcl`, fly up). A rebuild (Starfield closed):
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\owner\cities.ps1
   ```
   Undo: `powershell -ExecutionPolicy Bypass -File tools\owner\cities.ps1 -Uninstall` (puts Tamriel's gate back).
   After a reinstall of the exterior (alt_textures.ps1, snow_bake.ps1 ...) Tamriel's gate static shows again under the
   door: `python -I scripts\deploy_skyrim_city.py hide --starfield $sf` hides it again.
7d. B + C (2026-11-30): **Whiterun's people with their schedules, and Riverwood's beds** (docs/npc/schedules.md
   "Whiterun's people", docs/npc/furniture.md "Beds along x"). Claude already fitted the new outfit items and the
   faces while the game was open (cached); what is left needs Starfield closed (the game locks S2SClothes.esm /
   S2SFaceTest.esm). One command, about 20 - 40 min (fits already made are reused, nothing is refitted):
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1
   ```
   It lists who lives in Whiterun (C:\Modding\work\s2s\whiterun_npcs\town_npcs.md), writes the outfits not
   converted yet (only those: converted ones are reused, an outfit several NPCs wear is one outfit), runs face_fit with
   Riverwood's NPCs first and Whiterun's 63 after, then rebuilds Riverwood and Whiterun (with the city's navmesh).
   In game (MO2 refresh): Riverwood at night - do Alvor / Sigrid and Gerdur / Hod sleep in their double beds, and does
   everyone lie along the bed (head on the pillow)? If the head ends at the foot, add `-FurnTurn "bed=90"` to the
   Riverwood command. Whiterun by day: Ysolda / Nazeem / Carlotta in the market, Hulda at the Bannered Mare, Adrianne
   and Ulfberth at Warmaiden's, the Companions in Jorrvaskr; at night in their own beds. Send the names of anyone
   standing still, walking into walls, or missing.
   2026-12-07: it also places the hold's guards outside the walls (gate, stables, farms, Riverwood, the
   watchtowers) through the Riverwood build. FO4Port.esm then needs S2SWeapons.esm and S2SGuards.esm above it in
   MO2's load order: the script names any profile where they are below it (drag both above FO4Port.esm).
   2026-12-08: **the other walled cities' people**, one town at a time (Starfield closed; the city staged by cities.ps1):
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1 -Town Solitude
   ```
   (then `-Town Windhelm`, `-Town Riften`, `-Town Markarth`). Each builds the town's interiors and people into
   Skyrim<Town>.esm (installed into Starfield\Data; tick it in MO2 after SkyrimWhiterun.esm), its new faces into
   S2S Face Test and its guards into S2S Guards (Whiterun's kept). Lists: C:\Modding\work\s2s\<town>_npcs\town_npcs.md.
   Other towns' guards don't greet yet (the greetings are Whiterun Hold's). Undo one town:
   `python -I scripts\deploy_starfield.py uninstall --starfield $sf --plugin SkyrimSolitude.esm`.
   2026-12-08 (spacesuits, Starfield voices): **every town in one run** - each town's list, one outfit / face /
   guards run for all, the townsfolk's Skyrim lines (step 2b, only NPCs not converted yet), then every town plugin
   already installed takes the new faces in seconds (step 3c, refresh_town_npcs.py), then each town's build:
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1 -Town All
   ```
   Faces / outfits / voices changed but no town's interiors: add `-NoRiverwood -NoWhiterun` (no town is rebuilt;
   step 3c updates their people). The step times print at the end.
7e. C (2026-12-06): **containers you can open** (docs/interior/containers.md). Verified 2026-12-06: Riverwood's outdoor barrel and the Trader's owned chest open with their contents; still to check: storing, locks, sounds, Whiterun. Claude rebuilt and installed
   Riverwood (FO4Port.esm) and Whiterun (SkyrimWhiterun.esm) with Starfield closed, from branch claude/containers
   (it includes the interior names). Nothing to run; MO2 refresh (F5). In game, Riverwood: the Sleeping Giant Inn's
   barrels, chests and end tables, Alvor's / Gerdur's wardrobes and dressers, the barrels and sacks outside. Whiterun:
   Breezehome's chests, the Bannered Mare's barrels, Jorrvaskr's wardrobes, the market's barrels and sacks, the
   strongboxes (locked, Novice: digipick). Send: does each show an Open / Search prompt with its Skyrim name (Barrel,
   Chest, End Table ...); does the transfer menu open; are there items (food, potions, ingredients, clutter, credits)
   and can you take one and store one, and is it still there after leaving and coming back; does an owned one
   (Vilkas's, Skjor's or Aela's chests in Jorrvaskr's living quarters, the Riverwood Trader's chests) mark the item stolen; do you hear an open / close sound (barrels / chests: a crate
   sound, sacks: a rummage; borrowed, may sound wrong); is anything outdoors missing or doubled (the old static
   should be gone). Known: lids do not open (static models); wardrobes of clothes open nearly empty (clothing is not
   converted yet); most house containers are not owned (Skyrim owns the house cell, not the container). A later
   rebuild keeps containers by default; `-NoContainers` brings back the statics.
   2026-12-07: merged into main with the guards (a town build from main had dropped them), and Whiterun's
   outdoor items are on (the market's cabbages, buckets, baskets: real items as Riverwood's since 2026-11-21).
8. Done 2026-11-23 (verified: the new tag played): SAM one-tag test (docs/armor/animation-port.md, "SAM"). Needs SAM (Nexus 18674) and Address Library for
   SFSE Plugins enabled in MO2, the game started with sfse_loader.exe:
   ```powershell
   python -I scripts\armor\sam_test_pack.py --starfield-data "$sf\Data" --out "$mods\S2S SAM Test"
   ```
   Enable "S2S SAM Test" last (it ships MeleeAttacks.agx: disable our stance / combo packs for the test, or keep it
   below them), draw a one-handed melee weapon, attack once. The overhead power swing = SAM made our new tag play;
   a snap or nothing = it did not. Send a short clip or what you saw, and SFSE\Plugins\SfAnimIndexLoader.log (MO2:
   in the SAM mod folder or Overwrite).
8b. Done 2026-11-23 (verified: dodging works; with S2SStances.esm / S2SWeapons.esm unticked, vanilla weapon): dodges on SAM, own tags (scripts/armor/sam_dodge_pack.py; no Creation Kit run). Needs SAM, Address Library
   and the S2SCombat plugin (dodge key Left Alt, sDodgeEvents left at its default); stance / combo / dodge packs, "S2S
   SAM Test" and "S2S AnimInfo" disabled. $tk = the TK Dodge folder (StepDodge*.hkx + animationdatasinglefile.txt):
   ```powershell
   python -I scripts\armor\sam_dodge_pack.py --tk "$tk" --starfield-data "$sf\Data" --out "$mods\S2S SAM Dodge" --calumi "$calumi" --skyrim-data "$sky" --shoulder-calibration C:\Modding\work\shoulders.json
   ```
   Enable "S2S SAM Dodge" last, start with sfse_loader.exe, draw a one-handed melee weapon: Alt + W / S / A / D and
   Alt standing (back). Send what each did and SfAnimIndexLoader.log.
8c. Done 2026-11-23 (verified: dodges, left arm, sword grip, head): standalone dodge mod (S2SDodge.dll + the SAM dodge animations, native/combat/sfse/README.md "S2SDodge").
   Build the DLL (Visual Studio Build Tools + xmake, as for S2SCombat), then the mod:
   ```powershell
   cd "$HOME\Skyrim2Starfield-Experimental-\native\combat\sfse"; xmake build S2SDodge; cd "$HOME\Skyrim2Starfield-Experimental-"
   $dll = Get-ChildItem native\combat\sfse\build -Recurse -Filter S2SDodge.dll | Sort-Object LastWriteTime | Select-Object -Last 1
   if ($dll) { python -I scripts\armor\sam_dodge_pack.py --tk "$tk" --starfield-data "$sf\Data" --out "$mods\S2S Dodge" --calumi "$calumi" --skyrim-data "$sky" --dll $dll.FullName --shoulder-calibration C:\Modding\work\shoulders.json } else { "S2SDodge.dll was not built: see the xmake errors above" }
   ```
   MO2: "S2S Dodge" on (bottom), S2S Combat and the other dodge mods off, SAM + Address Library on. In game: Alt +
   W / S / A / D, Alt standing. Log: SFSE\Plugins\S2SDodge.log (MO2: the mod folder or Overwrite).
8d. B + C: dodge key in Mod Settings (OSF Settings, Nexus 18326, installed in MO2). Rebuild S2SDodge.dll and the mod
   (step 8c's commands), start the game, Pause > MOD SETTINGS > KEYBINDINGS: "S2S Dodge / Dodge" (default Left Alt).
   Rebind it, dodge with the new key; S2SDodge.log says "OSF Settings: dodge key set in Mod Settings". A schema error
   shows under MOD ISSUES (send its text).
9. Done 2026-11-09: clothing as items. Ysolda's FarmClothesOutfit04 (dress, boots) in S2S Clothes, male and female
   versions; both test NPCs wear it, and the player's dress follows the body sliders in character creation.
9b. Done 2026-11-09: Delphine (and Ysolda) wear the shared S2S_FarmClothesOutfit04 in the Riverwood build (in game:
   showinventory lists S2S_ClothesFarmClothes04 / S2S_ClothesFarmBoots04 worn from that outfit; shoulders clean).
9c. Done 2026-11-09: the other test NPCs' outfits as items (Ralof, Nazeem, Saadia + Orgnar, Embry), Riverwood rebuilt.
   Orgnar: skin through his shirt while wearing the barkeeper shoes, fine without them (owner).
9d. Done 2026-11-09: ClothesBarKeeperShoes and ClothesFineBoots02 rebuilt alone (--armor); Orgnar, Saadia, Nazeem
   right in game. All seven test NPCs wear shared item outfits.

10. B + C: weapon types with their own movesets (docs/armor/animation-port.md, "weapon types"). Install the two
   zips I sent (SkyrimMelee_LoreRim_greatsword_type.zip, SkyrimMelee_LoreRim_waraxe_type.zip) as MO2 mods, keep the
   sword stance pack v15 enabled, then (use your stance and iron weapon mod folders if they are named differently):
   ```powershell
   python -I scripts\armor\stance_plugin.py --starfield $sf --out "$mods\S2S Stances"
   python -I scripts\armor\weapon_test_pack.py --skyrim-data $sky --starfield $sf --texconv C:\Modding\tools\texconv.exe --out "$mods\S2S Iron Weapons" --stances-plugin "$mods\S2S Stances\S2SStances.esm"
   ```
   Then the Creation Kit cache run (docs/armor/animation-port.md, "The Creation Kit cache run"). In game: additem the
   iron greatsword, war axe and sword (`help "(Skyrim)" 4`). Greatsword = LoreRim's greatsword swings with both hands on
   the handle; war axe = its axe swings; sword unchanged; the stance keys change each. If greatsword and axe still swing
   like the sword, send weapon_test_pack.json and stance_plugin.json (in those mod folders).

11. B + C: race proportions test (docs/npc/races.md, "Race proportions"). Extract Racial Body Morphs - Extreme into
   its own folder (e.g. C:\Modding\work\rbm), then (`--calumi`: the CALUMI.Animation.dll hkx_to_af uses; optional):
   ```powershell
   python -I scripts\npc\skeleton_probe.py --starfield-data "$sf\Data" --race-mod C:\Modding\work\rbm --out C:\Modding\work\skeleton_probe --calumi <CALUMI.Animation.dll> --test-pack Orc --pack-out "$mods\S2S Skeleton Test"
   ```
   Enable "S2S Skeleton Test" (it replaces the human skeleton, so EVERY human, you too, gets Orc male / female
   proportions: upper body about 10 % bigger, wider shoulders, smaller head, shorter forearms). Look at yourself and
   NPCs standing, walking, running and swinging a weapon, clothes and armour on; then disable it and compare. Send
   skeleton_probe.md and screenshots of both. Normal-looking with it on = Starfield ignores the helpers (SFSE route);
   broken or crash = disable it and tell me.

## Working commands

Skyrim quests (2026-12-14, docs\quests\README.md; Starfield closed; then enable "S2S Quests" and SkyrimQuests.esm in MO2,
below the town plugins; SkyrimQuests.esm after SkyrimBleakFalls.esm, SAM on). With Bleak Falls Barrow's gates, levers and
puzzle pillars moving (works in the hidden test copy, 2026-12-22; `-NoInstall` builds into C:\Modding\work\s2s\quests\out only):

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\quests.ps1 -Objects SkyrimBleakFalls.esm -NoInstall
```

Bleak Falls Barrow with its campfire bandits, built but not installed (2026-12-22; about 4 min; leave `-NoInstall` out to
install, Starfield closed). The bandits come from the enemies.json of claude/bleak-enemies:

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Plugin SkyrimBleakFalls.esm -Cells "BleakFallsBarrow01,BleakFallsBarrow02" -Work C:\Modding\work\s2s\bleak_falls -Actors "MS13BanditCampfire01,MS13BanditCampfire02,MS13BanditCampfire03,MS13Arvel" -GuardFaces "C:\Modding\work\s2s\bleak_enemies\S2S Enemies\enemies.json" -NoTalk -NoVendors -Furniture -Items -NoOutdoorItems -NoOutdoorFurniture -NoOutdoorContainers -NoSpin -NoInstall
```

Converted outfit for a test NPC (one per NPC; `--add` keeps the other outfits in the plugin):

```powershell
python -I scripts\armor\gear_fit.py --skyrim-data $sky --starfield $sf --npc Saadia --name Saadia_outfit --out $armor --add --debug-dir C:\Modding\work\debug_saadia
```

Same for `Ralof`, `Ysolda`, `Nazeem` (`--name <NPC>_outfit`, `--debug-dir C:\Modding\work\debug_<npc>`). Options in
use: `--debug-steps` (the outfit after each fit step, in the zip), `--conform` (new fit method, A/B), `--curved`,
`--strap-gap <m>` (0 = off), `--round-bust` (female only; looked worse, off).

A Skyrim armor set instead of an NPC's outfit (the NPC only gives race and sex; add it in game with
`player.additem`, the id is printed at the end):

```powershell
python -I scripts\armor\gear_fit.py --skyrim-data $sky --starfield $sf --npc Ralof --armor ArmorIronCuirass --armor ArmorIronGauntlets --armor ArmorIronBoots --name IronArmor --full "Iron Armor (S2S)" --out $armor --add --debug-dir C:\Modding\work\debug_iron
```

Helmets, hoods and circlets as Starfield head apparel (2026-12-04, test pack; `--list` prints Skyrim's head items
with their EditorIDs; equip in game like a hat, the FormIDs are printed at the end and in `README.txt`):

```powershell
python -I scripts\armor\helmet_pack.py --skyrim-data $sky --list
```

```powershell
python -I scripts\armor\helmet_pack.py --skyrim-data $sky --starfield $sf --texconv C:\Modding\tools\texconv.exe --out "$mods\S2S Helmets" --armor ArmorIronHelmet --armor ArmorGuardHelmetFullWhiterun --armor ClothesCollegeHood --armor ClothesFarmHat01 --armor ClothesCirclet01 --armor ArmorDragonPriestMaskBronzeHelmet
```

Each run writes S2SHelmets.esm with exactly the `--armor` items given (the test set above; leaving one out removes it
from the plugin).

Helmets and hats on the converted NPCs (2026-12-06): item_convert now converts the head gear in a Skyrim outfit the
same way (helmet_pack's fit, its own models under `s2s\clothes\head`) and lists it in that outfit. To give every
adult outfit already in S2SClothes.esm its head gear, without fitting the clothes again (Starfield closed):

```powershell
python -I scripts\armor\item_convert.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Clothes" --all-outfits --reuse-staged
```

It prints one line per head item ("(head gear, hair hide|keep): ARMO ... (m: ok; f: ok)") and per outfit its items.
The outfits keep their ids, so no face_fit rerun is needed. The children's outfits are left alone (no head gear for
them). `--no-head-gear` leaves head gear out as before.

Test NPCs with their faces, converted hair, Starfield beards and their outfits:

```powershell
python -I scripts\npc\face_fit.py --skyrim-data $sky --starfield $sf --out $face --npc Ralof --npc Ysolda --npc Nazeem --npc Saadia --test-plugin --hairs-plugin $hairs --outfits-plugin "$armor\S2SArmorTest.esm" --beard-map C:\Modding\work\beards\beard_match.json --voice-lines C:\Modding\work\voice
```

 The NPCs' ids for `player.placeatme` are in
`$face\faces.json`.

Race survey (read-only; every Skyrim race against Starfield's character system; docs/npc/races.md):

```powershell
python -I scripts\npc\race_survey.py --skyrim-data $sky --starfield $sf --out C:\Modding\work\races
```

Race probe (read-only: Starfield's head morphs and regions, HumanRace-by-name counts, Skyrim race morphs moved onto
Starfield's head; opens as C:\Modding\work\races\race_view.html):

```powershell
python -I scripts\npc\race_probe.py --skyrim-data $sky --starfield $sf --out C:\Modding\work\races --skip refs
```

Race heads test (Skyrim race shapes as head morph keys, NPCs to spawn; then enable "S2S Race Test" and
S2SRaceTest.esm in MO2, spawn with the console lines it prints, xx = the plugin's load order index):

```powershell
python -I scripts\npc\race_heads.py --skyrim-data $sky --starfield $sf --out "$mods\S2S Race Test"
```

Default races HighElfRace, OrcRace, WoodElfRace, DarkElfRace (at most 4: one morph.dat holds 128 keys); `--races`
to pick others. If the race NPCs look like the control NPC (plain face), rerun with `--race-head` (HumanRace then uses
our head part and lists our keys; vanilla faces stay as they are since our morph.dat keeps every vanilla key).

Mouth probe (read-only: Skyrim's human / orc mouths placed on Starfield's head, jaw part marked, weights copied
from Starfield's teeth; opens as C:\Modding\work\races\mouth_view.html):

```powershell
python -I scripts\npc\mouth_probe.py --skyrim-data $sky --starfield $sf --out C:\Modding\work\races
```

Beast probe (read-only: Khajiit / Argonian heads warped onto the human one and given Starfield's face-bone weights,
their sliders, tail and skeleton bones, Starfield's morph records; opens as C:\Modding\work\races\beast_view.html):

```powershell
python -I scripts\npc\beast_probe.py --skyrim-data $sky --starfield $sf --out C:\Modding\work\races
```

`--skip refs` leaves out the HumanRace counts (unchanged since the first run). The transfer is the surface one
(fo4sf/headcorr.py, about 20 s per sex); `--transfer nearest` gives the old average to compare. face_fit uses the same
transfer (also `--transfer nearest` there).

Beard matches (rerun only when the matcher changes):

```powershell
python -I scripts\npc\beard_match.py --skyrim-data $sky --starfield $sf --out C:\Modding\work\beards
```

Riverwood <-> Sleeping Giant Inn load doors (interior batch with --exterior, convert, FO4Port.esm overriding the
installed exterior's door, install; Starfield closed):

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1
```

All of Riverwood's interiors (every interior cell whose EditorID starts with Riverwood):

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood"
```

Riverwood's interiors plus Skyrim's exterior navmesh around Riverwood (5 x 5 Skyrim cells; `-NavRadius` to change),
with the comparison (`C:\Modding\work\s2s\riverwood_doors\navmesh\compare.html`):

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh
```

Where Skyrim sits on the planet (sun path; show, then move: latitude, longitude in radians; Starfield closed):

```powershell
python -I scripts\terrain\set_planet_latlon.py --staging C:\Modding\staging\skyrim_all
python -I scripts\terrain\set_planet_latlon.py --staging C:\Modding\staging\skyrim_all --latlon 0.3 0 --starfield $sf
```

Which converted exterior object is this (console FormID of a clicked object, or everything near a spot from
`player.getpos x` / `y`):

```powershell
python -I scripts\terrain\which_ref.py --staging C:\Modding\staging\skyrim_all --ref <FormID>
python -I scripts\terrain\which_ref.py --staging C:\Modding\staging\skyrim_all --near <x> <y> --radius 6 --spawn-at 225.70 -627.74
```

The game reports positions in the planet's merged grid, not the exterior's own frame: `--spawn-at` is
`player.getpos x` / `y` right after `coc SKY_TamrielRiverwoodSpawn` (225.70, -627.74 on 2026-11-08; z 184.15 there
while the exterior's own height is about 382 m). terrain_view.py takes the same `--spawn-at`.

Terrain around a spot (the game's BTD heights vs Skyrim's ground, bumps, objects, water; 2-D map and 3-D view):

```powershell
python -I scripts\terrain\terrain_view.py --terrain C:\Modding\staging\skyrim_all --skyrim "$sky\Skyrim.esm" --pos <x> <y> --radius 40 --out C:\Modding\work\terrain_view.html
```

How Skyrim's collision for a model compares with the visible mesh and with our box collision (3-D + top-down excess):

```powershell
python -I scripts\terrain\collision_view.py --skyrim-data $sky --model meshes\Landscape\Roads\RoadStraightLongRamp01.nif --out C:\Modding\work\collision_view.html
```

The installed exterior with Skyrim's own collision instead of boxes (reconverts every outdoor model, then swaps the
meshes in the staging and reinstalls; long; Starfield closed):

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\exterior_collision.ps1
```

Since 2026-11-18 this also takes the mill water wheel's turning part out of the wheel model (and the white hidden
axle); the turning part is placed by the next riverwood_doors.ps1 run (spin_parts.py, `-NoSpin` to leave it out;
`-ExteriorWork` if the exterior's work folder is not C:\Modding\work\sky_all).

NPC schedules, step 1 (read-only survey of an NPC's AI packages and Starfield's package templates):

```powershell
python -I scripts\npc\package_survey.py --skyrim "$sky\Skyrim.esm" --npc Orgnar --starfield "$sf\Data\Starfield.esm" --out C:\Modding\work\packages
```

NPCs with their Skyrim AI packages (docs/npc/schedules.md): every riverwood_doors.ps1 run places all twelve Riverwood
adults by default (Orgnar, Delphine, Embry, Faendal, Alvor, Sigrid, Hod, Gerdur, Sven, Hilde, Camilla and Lucan
Valerius; since 2026-11-15, after a command naming only three dropped the rest), indoors or, if Skyrim starts them
outdoors, in the world at their Skyrim spot. `-Actors A,B` for others, `-NoActors` for none.

In game, NPC selected in the console: `getiscurrentpackage <id>` (1 = running; ids are printed by the build, FO4Port's
load slot is 05, e.g. `getiscurrentpackage 05000E64`). `getcurrentaiprocedure` is not a reliable check (vanilla NPCs show -1).

Furniture survey (read-only; Skyrim's chairs / beds / lean spots in the batch and Starfield's furniture; docs/npc/furniture.md):

```powershell
python -I scripts\interior\furniture_survey.py --skyrim "$sky\Skyrim.esm" --skyrim-data "$sky" --starfield "$sf\Data\Starfield.esm" --work C:\Modding\work\s2s\riverwood_doors --out C:\Modding\work\furniture
```

Furniture NPCs can use (chairs, benches, beds, lean counters, sweeping spots) in the same build (Starfield closed):

```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture
```

Skyrim's own furniture animations (sitting, leaning, counters, sweeping, alchemy, enchanting, cooking, tanning;
docs/npc/furniture.md). Starfield closed. Only the steps whose input changed need rerunning:

1. Stance plugin (new or changed animation sets: their keywords; Skyrim's prop objects, e.g. the broom's ANIO):
   ```powershell
   python -I scripts\armor\stance_plugin.py --starfield $sf --out "$mods\S2S Stances"
   ```
   Skyrim's props as Starfield animation objects (once; the sweeping broom), into the furniture animations' mod:
   ```powershell
   python -I scripts\armor\anim_object_convert.py --skyrim-data $sky --starfield $sf --texconv C:\Modding\tools\texconv.exe --out "$mods\S2S Furniture Anims"
   ```
2. Body profiles (once; again only if the bodies change), then the clips, with the hands kept on the body:
   ```powershell
   python -I scripts\armor\body_profiles.py --skyrim-data $sky --starfield $sf --out C:\Modding\work\body_profiles
   python -I scripts\armor\furniture_anim_pack.py --calumi $calumi --skyrim-data $sky --starfield $sf --out "$mods\S2S Furniture Anims" --work C:\Modding\work\furniture_anim_pack --body-profiles C:\Modding\work\body_profiles\body_profiles.json --shoulder-calibration C:\Modding\work\shoulders.json
   ```
   Changes to the copy step only (descriptor clean-up, talk slots): add `--copy-only` (reuses the conversion in --work).
   Skyrim's furniture sounds (every set's clip triggers: forge, workbench, sitting ...; once, and again after a
   Starfield update or a new set): each replaces the audio files of an unshared vanilla NPC crafting / furniture
   sound (sound_swap.py; docs/npc/furniture.md), in a mod of their own - enable **S2S Sounds** in MO2. Run it before
   the clips (or rerun the clips with `--copy-only` after it): furniture_anim_pack reads its map from
   C:\Modding\work\sound_swap\sound_swap.json.
   ```powershell
   python -I scripts\armor\sound_swap.py --skyrim-data $sky --starfield $sf --work C:\Modding\work\sound_swap --mod "$mods\S2S Sounds"
   ```
   A station whose Skyrim clips carry no sound (the grindstone: its sound is the wheel object's own) - where it comes
   from, read-only:
   ```powershell
   python -I scripts\armor\object_sound_probe.py --skyrim-data $sky > C:\Modding\work\object_sound_probe.txt
   ```
3. Creation Kit animation cache: only when sets, folders or descriptors (.afx) changed, not for clip-only changes.
   `Remove-Item -Recurse -Force C:\Modding\work\s2s\animinfo`, run **CreationKit (1)** from MO2, wait for it to close, then:
   ```powershell
   $src="C:\Modding\work\s2s\animinfo\Meshes\AnimTextData"; $dst="$mods\S2S AnimInfo\Meshes\AnimTextData"
   robocopy "$src\AnimationFileData" "$dst\AnimationFileData" /MIR
   robocopy "$src\AnimationOffsets" "$dst\AnimationOffsets" /MIR /XF PersistantSubgraphInfoAndOffsetData.txt
   robocopy "$src\DynamicIdleData" "$dst\DynamicIdleData" /MIR
   ```
   Keep no other mod or loose file under `meshes\actors\human\animations\furniture\` (2026-11-15: the old
   SkyrimChairs_replace / SkyrimChairIdle_replace tests and loose chair Idle files in the game's Data played the first,
   broken sitting conversion whenever the game fell back to a Starfield chair clip).
4. The Riverwood build above (furniture keywords), when sets were added. Its step 5 hides the exterior statics under
   the outdoor furniture and doors in the installed exterior plugin only (never the staged copy the build reads).
Scheduled NPCs with their own face, hair, outfit and voice: fit them first (outfit, voice lines, face-test NPC; the
face_fit run must list every NPC wanted, old and new, since it rewrites S2SFaceTest.esm), then the build above. The
build overrides each NPC's face-test record (FO4Port.esm masters S2SFaceTest.esm: in MO2's plugin list FO4Port.esm must
sit below it). Rebuild FO4Port.esm after every face_fit run (face_fit's ids move). `$env:ACTOR_LOOK="generic"` = the
old generic copies.

`-MarkerZ skyrim` puts the markers at Skyrim's seat height instead of the floor. `-FurnShift "bartender=0,0.2,0"` moves a kind's markers
(metres, +y = facing); furniture_standoff.py measures how far (vanilla placements vs Skyrim's):

```powershell
python -I scripts\interior\furniture_standoff.py --esm "$sf\Data\Starfield.esm" --base NPCBartender_Standing --base NPCLeaningBartopFront --out C:\Modding\work\furniture\standoff_sf.json
python -I scripts\interior\furniture_standoff.py --esm "$sky\Skyrim.esm" --base CounterBarLeanMarker --base CounterLeanMarker --units 70 --out C:\Modding\work\furniture\standoff_sky.json
```
