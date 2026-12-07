# Skyrim's Tamriel as native Starfield terrain (core64 recipe, Skyrim source)

Branch `skyrim/terrain-tamriel`, stacked on `claude/terrain-core64-objects` (86e214a). Status (updated 2026-11-17):
**run on the real Skyrim.esm and verified in game** since 2026-10-15: Tamriel on Mars, then Riverwood on Jemison
(2026-10-16) with Skyrim's own ground textures and the river at Skyrim's level; details in the dated sections below
(the first status, "synthetic plugins only, not run in game", was the state before those runs).
Labels as elsewhere: **verified** = measured here, number given; **supported** = supported hypothesis; **unresolved**.

## What it is
core64 (commonwealth-scale.md 6a, core64c.md) proved in game that one overlay worldspace with its own BTD, registered
on Mars, carries Fallout 4's terrain at FO4 height / 70 within 0.01 m. Nothing in that pipeline is specific to
Fallout 4 except where the heights come from. Skyrim stores exterior terrain the same way (LAND/VHGT: f32 offset,
33 x 33 signed-byte gradients, height = 8 x (offset + gradient sum), 4,096-unit cells, 24-byte record headers, zlib
records), so `fo4land`'s reader reads `Skyrim.esm` unchanged. This branch adds:

| File | What |
|---|---|
| `src/fo4sf/skyrimland.py` | Every Tamriel cell: decoded VHGT, LAND extent (read from the file, not a fixed square), cells without LAND, WRLD DNAM default land/water height, exterior cell EditorIDs as landmarks (`Riverwood`, or `X,Y`) |
| `scripts/terrain/make_skyrim_overlay.py` | `info` (Skyrim.esm only) / `build` (the core64 recipe with Skyrim names) / `check` |
| `scripts/terrain/make_cw_overlays.py` | Source made a parameter: world name, LAND grid, fill height for missing cells, landmarks, arrival, display name. **Fallout 4 defaults unchanged** (Commonwealth, -96..95, missing cell = error, Red Rocket); `parser()` factored out of `main()` |
| `dotnet/TerrainOverlays/Program.cs` | Optional per-overlay `name` in `overlays_params.json` for the WRLD/LCTN name; without it the FO4 name as before. **Not compiled here** (NuGet unreachable from the build machine); 4-line change, types checked by reading |
| `tests/test_skyrimland.py` | 9 synthetic-fixture tests: a Skyrim-shaped Tamriel (compressed CELL/LAND, named cells, a cell without LAND, persistent cell), the full build, the offline check |

Cells without LAND (none in a synthetic full map; the real count is what `info` reports) take the WRLD default land
height **only on vertices no real cell covers**: a real neighbour keeps its own shared edge (merge_cells alone lets the
south / west cell win shared edges, which put a 56 m error on the neighbours in the first test run).

## Numbers (verified on synthetic data)
- Synthetic Tamriel at an assumed real extent (Skyrim cells x -57..61, y -43..50, 11,186 cells, 94 x 119):
  **one 73 x 73-cell overlay (7.3 km)**, under the 100 x 100 vanilla maximum. `info` 0.7 s; `build` 33 s, peak RSS
  2.6 GB; BTD 147 MB (real terrain compresses worse: plan for ~180 MB from experiment 2's 33 KB per cell);
  height step 9.7 mm over -207..427 m; offline check **161 of 161 PASS**, 30 plan points, worst point error 9.4 mm.
- Every BTD sample equals the bilinear resample of the Skyrim vertex grid / 70 within one quantisation step
  (test 1). Skyrim vertices decode within 0.5 m, median < 5 cm (the 1.83 m grid is resampled onto 0.78 m, so quad
  kinks are not exact; plan points use only vertices that decode within one step, as for FO4).
- The real Tamriel extent, holes and height range are **unresolved** until `info` runs on Skyrim.esm.

## Hypotheses this inherits
- **H (supported for Skyrim)**: Skyrim units / 70 = metres, as for FO4 (same Bethesda unit). The ray probes test it.
- Local frame = Skyrim position / 70 from Skyrim's origin (pad `origin`, as core64). Skyrim's map is not centred on
  its origin, so the square overlay is sized by the farther side.
- Outside Skyrim's LAND rectangle (Skyrim has no ground there) each vertex takes the nearest edge height eased
  (smoothstep) to the worldspace's default land height over `--edge-falloff-cells` (default 4 cells = 234 m), then
  stays flat at that height to the square's edge. This replaced repeating the edge height outwards (streaks in the
  north / south strips, and walls where the edge is a mountain: Starfield blends an overlay's edge into the planet,
  starfield-community-notes.md). The overlay mask blends its outer cell ring into procedural Mars terrain.
  Unresolved: the planet's own height there; a flat border at Skyrim's default height is the neutral guess.
- Mars registration: experiment 2b's (latitude 0.3, longitude -1.2 -> planet cell (-12, -27)), verified in game.
  **Never install with another terrain experiment** (every Mars plugin overrides MarsPlanetData).

## Ground textures (`--land-textures`; supported hypothesis, not in-game tested)
Without the option the BTD carries one plain ground texture (LDirtFootprints01, as every terrain experiment so far).
With it, Skyrim's own texture painting is carried over (`src/fo4sf/landtex.py`, tests in `tests/test_landtex.py`):

1. **Skyrim layers -> weights.** Each LAND's BTXT (base per quadrant) and ATXT + VTXT (layers with per-vertex opacity)
   become an effective weight per Skyrim LTEX at every vertex (layers draw in order over the base).
2. **Skyrim LTEX -> Starfield LTEX.** Every Skyrim texture gets a category from its EditorID and diffuse path (snow,
   ice, road, gravel, rock, sand, mud, ash, forest floor, grass, dirt); every category gets the first Starfield.esm
   LTEX whose EditorID names it (else LDirtFootprints01). The result goes to `ltex_mapping.json` next to the build,
   with each texture's share of the map: **edit it and pass it back with `--ltex-mapping`** (per category, or per
   Skyrim EditorID). Choosing good Starfield textures is a look-and-adjust step.
3. **Encoding.** Weights are resampled onto the 0.78 m BTD grid in 64-row bands. Per 50 m quadrant: the most-used
   texture is the base (byte 5), up to five more are overlays (bytes 0-4, least used on top), and 3-bit alphas per
   sample are solved top-down so the stacked blend reproduces Skyrim's weights (synthetic round trip: mean error under
   5 %; a quadrant needing more than six textures drops the rest, reported as `weight_beyond_six_layers_max`).

The byte layout is verified (architecture.md 1.4); its MEANING is a **supported hypothesis** taken from fo76utils,
which renders Starfield terrain: overlay byte i pairs with weight bits 3i..3i+2, the base is the last valid byte, and
layers are tested top-down from byte 0 (btdfile.cpp `getCellTextureSet` / `getCellLandTexture`, landtxt.cpp). Vanilla
surveys so far only saw single-texture quadrants. Also unresolved: whether the worldspace must list its LTEX (only
TempJemisonWorld has `LandscapeTextures`). In game: if the ground looks like the mapping (snow on the mountains,
roads where Skyrim's are), the hypothesis holds; if layers appear in the wrong places, the byte / bit pairing differs.
Cost on a Tamriel-sized map: about 5 s extra.

**First in-game test (owner, 2026-10-15, Riverwood):** the layers were carried over (patterns follow the terrain) but
the ground rendered pale pink-white everywhere. The automatic picks took the alphabetically first Starfield LTEX whose
EditorID contains the category word, which can be a test or unused record. The build now surveys the LTEX tables of
every vanilla BTD (`landtex.vanilla_usage`: headers only, the vanilla terrain archives store BTDs uncompressed) and
picks, per category, the matching LTEX that vanilla terrain uses most; a category with no vanilla-used match takes the
plain ground (LDirtFootprints01). The picks and their vanilla BTD counts are printed and kept in `ltex_mapping.json`.
`scripts\terrain\survey_ltex.py` prints the whole usage table, the unused LTEX and each record's fields.

### Skyrim's own ground textures (`--skyrim-ground`; in game since 2026-10-16, see "Riverwood on Jemison")
The BTD's LTEX table stores raw FormIDs, and a new LTEX in a mod plugin has no fixed FormID at run time, so
`src/fo4sf/skyrimground.py` reuses spare Starfield.esm LTEX records instead: ones no vanilla BTD lists and no BIOM / GCVR
/ PNDT / SFBK record names. The most-covering Skyrim landscape texture sets (TXST TX00 diffuse, TX01 normal; flat normal
when absent) are converted like object textures, with the material cloned from the plain ground's own vanilla material
(LDirtFootprints01's BNAM, read from ContentResources.zip) instead of the object template. dotnet/TerrainOverlays
overrides each chosen record (same FormKey, vanilla material type and friction kept) with BNAM pointing at the new
material (`ltex_overrides` in overlays_params.json). Skyrim textures beyond the spare records borrow the converted one of
their category with the most coverage. Vanilla planets do not use the overridden records, so they look the same.
Build: `make_skyrim_overlay.py build ... --skyrim-ground --content-resources <Starfield>\Tools\ContentResources.zip
--texconv <texconv.exe>` (implies `--land-textures`); textures and materials are staged under the build's `Data`.

## Not included
Objects (statics, trees, buildings: now on branch `skyrim/objects`, [skyrim-objects.md](skyrim-objects.md)), water (Tamriel's sea
and lakes are dry basins at Mars gravity), grass, object LOD, navmesh,
actors. The walled cities (separate WRLDs): branch `skyrim/cities`, [skyrim-cities.md](skyrim-cities.md).

## Running it (Windows; outputs stay outside the repo)

    python scripts\terrain\make_skyrim_overlay.py info --skyrim "<Skyrim Special Edition>\Data\Skyrim.esm" --find river
    python scripts\terrain\make_skyrim_overlay.py build --skyrim "<...>\Skyrim.esm" --sf-data "<Starfield>\Data" ^
        --out C:\Modding\staging\skyrim_tamriel
    dotnet run --project dotnet\TerrainOverlays -c Release -- "<Starfield>\Data\Starfield.esm" C:\Modding\staging\skyrim_tamriel
    python scripts\terrain\make_skyrim_overlay.py check --sf-data "<Starfield>\Data" --out C:\Modding\staging\skyrim_tamriel

Options: `--cells X0 X1 Y0 Y1` (a smaller Skyrim cell rectangle, e.g. a first test of one hold), `--arrival
<cell EditorID | X,Y>` (default `Riverwood`; falls back to the overlay centre if no such cell), `--landmark ...`
(repeatable, extra probe targets), `--display-name`, and any `make_cw_overlays.py build` option (`--mask-writer
builtin` without texconv, `--no-mars`, `--ray-distances ...`). Negative coordinates work as `--landmark -30,-20`. `--land-textures` (+ `--ltex-mapping <edited json>`) adds Skyrim's ground
textures (section above).

Install by hand (game closed; the runner's `exp_install.py --pack` on `claude/integration-1011` does the same): pack
the staged `Data\Terrain`, `Data\meshes`, `Data\textures` into `SkyrimTerrainTamriel - Main.ba2` with
`Archive2.exe Terrain,meshes,textures -create=<...>\SkyrimTerrainTamriel - Main.ba2 -root=<staged>\Data
-format=General -compression=None`, copy it, `SkyrimTerrainTamriel.esm` and `SkyrimTerrainTamriel_Mars.esm` to the game's
Data folder and add both to `Plugins.txt` (`*` prefix). In game: `tgm`, `coc SKY_TamrielRiverwoodSpawn`, then the
points in `README.txt` / `plan.json`. Keep every `player.setpos` move within about 2 cells (200 m) per axis
(core64c.md teleport rule); longer jumps raised "Boundary Reached" and hung.

## Reading the result
| Observation | Meaning |
|---|---|
| Arrival and probes at Skyrim height / 70 (within 0.5 m) | Skyrim terrain loads as native Starfield terrain; H holds for Skyrim |
| Heights scaled by a constant factor | Skyrim's unit differs from FO4's (refutes H for Skyrim) |
| Probes far from the arrival hang at the drop height | streaming distance, as measured for core64; compare per ray |
| No ground at the arrival | compare with core64 on the same install (the records are the same code path) |

**First in-game test of `--skyrim-ground` (owner, 2026-10-15):** built and installed cleanly (55 spare Starfield LTEX
records, 55 of Skyrim's 66 ground textures in use converted, 10 borrowing). The ground went from plain to a detailed
reddish dirt that does not look like Riverwood. Not yet known whether that is Skyrim's texture tinted (the Mars sky
turns Skyrim's green pines brown-grey too; Starfield may also tint terrain with the planet's ground colour) or the
overrides not taking effect. `--skyrim-ground-test` paints a magenta / green checkerboard into every converted ground
texture to tell the two apart. Grass is separate: Skyrim's grass is GRAS objects scattered over grass textures, not
translated yet.
Checkerboard result (owner, same day): the checkers cover the ground with Skyrim's layout, so the overridden LTEX records
and cloned materials are what the terrain draws. Colours are washed toward pink (Mars light) but recognisable; a white
speckle overlays them (likely template texture slots left at the vanilla files); one texture repeat is about 4 m
(Skyrim's is about 10 m). Riverwood's green comes largely from Skyrim's LAND vertex colours (VCLR) and grass objects,
neither translated yet. The build now prints the template's texture slots and writes it to ground_template.mat.json.
The template (owner's `ground_template.mat.json`, `Materials\Terrain\DirtFootprints01.mat`) uses shader model
`Terrain1Layer` with five texture slots (Albedo 0, Normal 1, Roughness 3, AmbientOcclusion 5, Height 6) and a
`BSMaterial::TerrainSettingsComponent` (TilingDistance 3.2 m, MaxDisplacement 0.24, RotationAngle 148, BlendSoftness
0.28, DisplacementMidpoint 0.504). The speckle was the vanilla footprint AO / height maps left in slots 5 / 6. Skyrim
ground materials now get a shared white AO and mid-grey (flat) height map, MaxDisplacement 0, and TilingDistance 9.75 m
(Skyrim repeats a landscape texture ~6 times per 4,096-unit cell; `--skyrim-ground-tiling` to change).

### Another planet (`--planet`; owner's idea: Jemison, away from New Atlantis; verified in game 2026-10-16, below)
Mars's atmosphere and weather tint everything (stone, wood and snow share the ground's sepia cast). Owner's SfInspect
dumps: the Mars template world `LC172World` carries the Mars biome `2A3777` and no climate; its location
`LC172WorldLocation` sits under `SSol_PMars_Surface` (01B736). Jemison registers only `NewAtlantis` (stored latitude
0.7111, longitude 2.2810 rad; SfInspect prints the two swapped), which uses biome `1CBD6A` and climate `24E982`; the
Jemison surface location is `SAlphaCentauri_PJemison_Surface` (01AB2B).
`make_skyrim_overlay.py build --planet JemisonPlanetData --latlon -0.3 -0.8606 --biome 1CBD6A --climate 24E982
--location-parent 01AB2B` registers the overlay on Jemison half a turn of longitude from New Atlantis and keeps the
generic Mars overlay records as templates, replacing only the world's biome / climate and the location's parent
(`world_overrides`, `location_parent` in overlays_params.json; `--template-*` still swap whole records).
First Jemison test (owner): HUD read JEMISON, so the registration took; but it was night (half a turn of longitude from
New Atlantis: opposite local time) and the player floated in an ocean with Skyrim's mountains rising out of it (Jemison
has a sea level; Mars has none, and Riverwood sits near 0 m in the overlay frame). Next: same longitude as New Atlantis,
another latitude (`--latlon -0.6 2.281`), and `--height-offset <m>` (terrain + objects lifted together; objects through
`height_offset_m` in overlays_params.json, applied in make_skyrim_objects.to_local) so Skyrim's sea (-14000 units =
-200 m) meets Jemison's sea level, measured with `player.getpos z` at the water surface.

**Riverwood on Jemison (owner, 2026-10-16):** `--planet JemisonPlanetData --latlon -0.6 2.281 --biome 1CBD6A --climate
24E982 --location-parent 01AB2B --height-offset 185` (Jemison's sea level measured at about -15 m in the overlay frame
with `player.getpos z`; Skyrim's sea is -200 m): daylight, blue sky with clouds, the HUD reads JEMISON, Riverwood dry
and in place, colours close to Skyrim's (green pines, grey stone, pale thatch). Mars's atmosphere was the sepia cast.
Remaining on the ground: hard-edged blobs where Skyrim textures blend (snow over dirt), from the flat height maps that
Terrain1Layer blends by. Each Skyrim ground material now gets a height map from its own detail
(`skyrimground.height_from_diffuse`: luminance high-pass, mean 128, fixed spread, so no texture always wins), with
MaxDisplacement still 0; `--skyrim-ground-flat-height` restores the flat maps.
Detail height maps did not change the specks (owner's next close-ups), so the cause is the encoding: 3-bit alphas
that the renderer reads as a probability (fo76utils' rule, now matching what is seen) turn Skyrim's faint, wide layers
(a 15-30 % dusting of snow or gravel) into hard-edged scattered specks. `--ltex-blend solid` (now the default) snaps
each alpha to 0 or 7 at one half: a sample shows the layer that covers most of what is left there, faint layers give
way to the ones below. `--ltex-blend dither` keeps the old encoding.
Solid blending did not remove the specks either (owner, same day), so they are most likely inside one texture or its
conversion, not the blend. `scripts\terrain\ground_at.py --pos X Y` (from `player.getpos x / y`) prints the Skyrim LTEX
layers at that spot and what the staged BTD draws there, and with `--zip` exports those Skyrim textures as PNG previews.
`ground_at.py` at a white-blob spot (owner, merge shift (600, -1300) m): Skyrim paints 100 % `LDirt02` there and the
BTD draws `LDirt02` as base with every overlay at alpha 0, so the blobs are not blending. Skyrim's `Dirt02.dds` has no
blobs; its alpha is a speckled specular mask. Suspect: the colour texture kept that alpha (BC1 keeps 1-bit alpha) and
Terrain1Layer reads albedo alpha. Ground colours are now written opaque (`--skyrim-ground-keep-alpha` keeps it);
`--skyrim-ground-flat-normal` exists to rule the normal maps in or out if blobs remain.
Owner's test with the alpha forced to 1: the specks were gone but the whole Dirt02 area turned into one pale, smooth,
sky-reflecting patch. So Terrain1Layer reads albedo alpha as a smooth, frost-like sheen: Skyrim's specular alpha (bright
specks) drew the blobs, alpha 1 everywhere drew the patch, and the alpha-0 areas between the blobs looked like proper
dirt. Default is now alpha 0 (`--skyrim-ground-alpha zero`), written as BC3 because BC1 turns alpha-0 texels black.
Correction (owner's alpha-0 test: still one pale patch): the alpha was a red herring. BC1 turned every low-alpha texel of
Dirt02 black, so the "proper dirt" between the old blobs was black texels and the blobs were the texture's real colour,
drawn pale and sky-reflecting. A very dark albedo reading as a mirror points at roughness: the object converter's
uniform roughness (190 / 255) is apparently read the other way round by the terrain shader. Skyrim ground materials now
keep the vanilla dirt's own roughness map (`--skyrim-ground-roughness vanilla`, default; `uniform` for the old value).
Alpha stays 0 in BC3 (harmless, and BC1's black texels are avoided).
`dds_info.py` (owner): vanilla `DirtFootprints01_color` is BC1_UNORM_SRGB 2048 px averaging sRGB (144, 109, 90); our
`ldirt02_color` is BC3_UNORM_SRGB 1024 px averaging (44, 43, 36), normal BC5_SNORM and roughness BC4 like vanilla. The
file is right; the colour is about a third as bright. Skyrim draws its ground dark and brightens it with vertex colour;
under Starfield's PBR a near-black ground is dominated by the sky's Fresnel reflection, which explains the pale,
detail-less, sky-tinted patch and why alpha and roughness changes did nothing while the brighter pine-needle textures
looked fine. Each Skyrim ground colour is now scaled in linear light to a mean luminance of 0.15
(`--skyrim-ground-brightness`, vanilla dirt about 0.17; 0 = off), hue and detail kept.

### Colour tests: the BTD texture index rule (2026-10-16)
`--skyrim-ground-colours` painted six Skyrim textures solid. The pale patch (base LDirt02 by `ground_at.py`) never
took LDirt02's colour; cyan (LDirt02) showed on a hillside, blue (LFieldGrass02NoGrass) in the river, and skipping
one LTEX slot (`--skyrim-ground-skip-slots 00030139`) changed which texture filled the patch. Reading quadrant byte
b as table entry b - 1 instead of n - b (the Fallout 76 rule from fo76utils) mirrors the sorted table, which fits
all three: LDirt02 (entry 0) showed the last entry, which the slot skip replaced. **Supported hypothesis**: the build
now writes `--ltex-index head` (b = index + 1); `--ltex-index tail` rebuilds the old way for comparison. Next test:
the same colour build with head, expecting cyan on the village paths, red under the pines, magenta/yellow in the river.
Follow-up with `ground_at.py` at the old pale spot (getpos 866.21, -1956.37): Skyrim paints LDirt02 100 %, the
build had five overlays at alpha 0 and LDirt02 as a byte-5 base, and the game showed blue = overlay 4. So Starfield
reads only bytes 0..4 and the base is the last valid one among them (**supported hypothesis**). The build now writes
at most four overlays and the base right after them (single texture: `1 0 0 0 0 0 0 0`, vanilla's form).
**Verified in game (2026-10-16):** with the head index rule and the base inside bytes 0..4 the colour test put every
painted texture where Skyrim paints it (LDirt02 cyan under the tree at getpos 866, -1956), and the normal build shows
Skyrim's own ground textures there (dirt, pine needles, riverbed). Still missing: Skyrim's per-vertex land colour
(VCLR, which tints the textures warmer / greener in Skyrim), grass (GRAS) and the river water.
Side-by-sides with Skyrim (same Riverwood spots) showed our ground far paler and greyer. Now: `--skyrim-ground-brightness`
defaults to 0 (Skyrim's own colours; the 0.15 scaling was added for the patch that turned out to be the index bug),
and `--skyrim-ground-tint vertex` (default) multiplies each Skyrim ground texture by the mean LAND VCLR vertex colour
where Skyrim paints it, the way Skyrim tints per vertex (one tint per texture: an approximation).
Grass-field close-up (2026-10-16): Skyrim's LFieldGrass texture drew as a smooth, wet-looking dark sheet with only its
flowers visible. The roughness / colour-alpha defaults were chosen while the index bug drew other textures, so they
are reset: `--skyrim-ground-roughness matte` (default; a fully rough map, Skyrim's ground has no sheen) and
`--skyrim-ground-alpha one` (default; BC1 like the vanilla dirt). `vanilla` / `zero` remain for comparison.
**Verified in game (2026-10-16):** with colour alpha zero (BC3) the Skyrim ground lost its texture and went dark a few
metres away while objects with the same texture kept it; rebuilt with `--skyrim-ground-alpha one` (BC1, the new
default) and `--skyrim-ground-roughness matte`, the distant darkening is gone. Terrain1Layer reads the albedo alpha;
keep it at 1 like the vanilla dirt.

## Water (`--skyrim-water`, 2026-10-16)
Skyrim's rivers and lakes are cell water: DATA flag 0x2 and an XCLW level per cell (the sea is the worldspace
default). Starfield keeps the same cell fields (Mutagen Starfield Cell.xml: XCLW, XCWT, HasWater) and its worlds list
cells with their own level (WRLD XCLW CellWaterHeightLocations + WHGT WaterHeights; New Atlantis lists 8 cells in the
owner's dump). `build --skyrim-water` gives each 100 m Starfield cell the Skyrim level that keeps most of Skyrim's wet /
dry LAND vertices inside it right (src/fo4sf/skyrimwater.py); TerrainOverlays sets HasWater, WaterHeight, Water
(`--skyrim-water-form`, default WATR 01C0CC WaterClearLake) and fills the world's two lists. Sea-level cells stay the planet ocean.
**Supported hypothesis**, not yet seen in game. Not included: Skyrim's placed waterfalls / flowing-water effect meshes.
**Verified in game (2026-10-16):** Riverwood's river fills its channel at Skyrim's level. Water type: the owner
compared WaterClear 000018 (bright lagoon green), WaterOceanDark 0560D0, WaterClearLake 01C0CC and WaterSilt 190D1F
and picked WaterClearLake, now the default. `SfInspect list Water` lists the 15 Starfield.esm WATR records.
Owner's wider Jemison views (2026-10-16): (1) far away, Skyrim grass showed orange / purple sand and dirt showed snow:
the distant terrain draws with something tied to the LTEX record, not to the override's material, so it shows the
spare records' VANILLA looks (LSandRipple01_Orange, LSandRough03_Purple, LSnowLumpy01, ...). Spare records are now
matched by ground kind (skyrimground.slot_score: same category, related one, coloured variants last); the build prints
how many matched. **Supported hypothesis.** (2) Flat water sheets hung in the air beside mountain lakes: a cell now
refuses any level that floods more than 2 % of ground Skyrim keeps dry. (3) Water default is now WaterOceanDark
0560D0 (owner's final pick). (4) Mountains look bare and white because only the cells around Riverwood have objects:
Skyrim covers its mountains with mountain / cliff meshes; widen `make_skyrim_objects.py export --radius`.
**Correction (2026-10-16):** the orange ground (owner's close-up at getpos 911.74, -1783.52: boot prints) is
Starfield's own LDirtFootprints01, the plain-ground fallback. Skyrim's engine-default land texture (BTXT FormID 0) and
the Skyrim textures beyond the spare records mapped to it, near and far; the "distant view shows the record's vanilla
look" idea above was wrong for that. With `--skyrim-ground` every category and the default now map to a converted
Skyrim texture (default: LDirt02), so no vanilla Starfield ground remains.
Whole-map test (2026-10-16, 218,217 objects, 3.49 GiB): the sea and Solitude's docks had no water (the planet ocean
does not draw inside the overlay), and pale flat sheets hung in the sky. `--skyrim-water-sea` gives sea-level cells
water too; `ground_at.py` now prints the water level of the Starfield cell at a position, to trace the sky sheets.
Distant water sheets (2026-10-16): cell-sized flat water planes far away and in the sky, gone up close (where each
cell's own XCLW water is right). Suspect: the world-level CellWaterHeightLocations / WaterHeights lists, whose
coordinates are not cell coordinates (New Atlantis lists (5, -6) .. (3, -4)). TerrainOverlays now leaves them empty
unless "water": {"world_lists": true}. **Supported hypothesis.**
**Verified in game (2026-10-16):** with the world-level lists off the distant / sky sheets are gone, and with
sea-level cells written the ocean and Solitude's docks have water. `--skyrim-water-sea` is now on by default
(`--no-skyrim-water-sea` to leave the sea to the planet).

**Sea past Skyrim's ground (2026-10-17):** the pale flat-topped cliff the owner saw past the coast was our own fill,
not Jemison: outside Skyrim's LAND rectangle (and in its holes) the overlay took the world's default land height
(-2048 units = -29 m, +185 m offset = ~155 m above Jemison's sea), a plateau rising from the sea. `--outside-fill sea`
(now the default) fills there with sea floor `--sea-floor-depth` (40 m) below Skyrim's sea level, and with
`--skyrim-water` every overlay cell reaching past Skyrim's ground gets sea water (skyrimwater.outside_sea).
`--outside-fill land` restores the old plateau. The overlay stays 73 x 73 cells (vanilla's largest BTD is 100 x 100).

**Toward a custom planet (owner's decision, 2026-10-17):** the ocean spot gave the planet's sea to the horizon but an
olive "underwater" effect on every object and no cell water; the land spot has neither problem but shows Jemison's
land past the map. Owner's plan: an own planet whose biome map is land exactly under Skyrim and ocean elsewhere,
small enough (biome pixels ~ radius / 81 on the 256 x 256 polar maps, a supported estimate) for the map to follow the
coast. First step: `scripts/tools/dump_records.py` prints vanilla PNDT / STDT / BIOM records to clone from.

**Custom planet, first version (`scripts/terrain/make_planet.py`):** owner's choices: a new planet **Nirn** in Alpha
Centauri. After `lod`, make_planet.py replaces the planet plugin's content (the `_Mars` plugin TerrainOverlays wrote,
masters Starfield.esm + the terrain plugin) with a clone of JemisonPlanetData as a new planet (FormID 02000800): EDID
NirnPlanetData, FULL / ANAM "Nirn", radius `--radius-km` (200), slot `--slot` (30) in Jemison's star system, orbit
distances x `--orbit-scale` (1.3), PPBD only OceanLife04 95 % + ForestDeciduousLifeJemison 5 %, CNAM = our world at
the overlay's lat / lon. Biome map `Data\planetdata\biomemaps\nirn.biom` (packed: deploy DATA_DIRS now includes
planetdata): a land disc of `--land-px` (3) pixels round the centre of both pole maps, ocean elsewhere, so the overlay
goes on a pole (`--latlon -1.5707963 0`): the map projection is not verified, the poles are the only points whose pixel
is certain. Re-run make_planet.py after every lod / stage (they rewrite the planet plugin). Unknowns: whether the
engine finds the biome map by ANAM, a 200 km planet's look on the ground, the location parent (still Jemison's
surface), the Magnus mod's own nirn.biom (conflict if both are installed).
Nirn tests (owner, 2026-10-17): HUD reads NIRN, the coating is gone and the river is real water (Skyrim on land), but
no sea and empty generated land round the map; not at 200 km, not at 7484 km, not with an all-ocean map, and a
frozen-only map (`--only-biome 0FD00D`) gave no snow: the engine did not read biomemaps\nirn.biom (packed, the
install listed planetdata). SFStarEditor (github.com/tridashafox/SFStarEditor) says a planet defined in an ESM takes
its map from biomemaps\<plugin>.esm\<planet>.biom (unverified there); make_planet.py now writes both paths.
Biome map read once written under biomemaps\SkyrimTerrainTamriel_Mars.esm\ (owner: a frozen-only map put snow on all of
Skyrim's ground). A forest land disc at the pole gave forest / savanna as far as the owner flew (the disc's ground
size is not what the radius / 128 estimate says, or biomes blend far); an all-ocean map at 7,484 km gave the planet's
sea (Riverwood flooded at offset 185, as at Jemison's ocean spot). The coatings are the biomes' global-layer
material, BIOM EFSD: OceanLife04 gl_slimeocean01.mat, FrozenLife07 gl_snow_heavy_01.mat, the forest biome none.
make_planet.py now clones OceanLife04 into the planet plugin as <Name>OceanNoCoating (02000801) without EFSD and uses
it for the planet's ocean (PPBD + map; `--keep-ocean-coating` for the vanilla one). Unverified: whether a plugin's
biome map names its own biomes by plugin-local FormID (02000801 written).
Ocean water type (2026-12-07, owner: "can we make the ocean the color of the water i like"). **Verified**
(Starfield.esm, all 431 BIOM records): a biome's INAM is its water type (a WATR); every Ocean* biome names one:
OceanLife04 (our ocean's source) 0560CF WaterOceanClear, OceanLife01/05/06, OceanNoLife01 and OceanLifeVoliiAlpha
0560D0 WaterOceanDark, OceanLife07/08 0560D1 WaterOceanAlgae; DesertRockyLife06 190D1F WaterSilt. JNAM is the
surface material (OceanLife04: materials/water/waterchoppylarge.mat, waves and foam only, no colour); WNAM / UNAM are
floats. make_planet.py now writes WaterOceanDark into NirnOceanNoCoating (`--ocean-water`, '' keeps WaterOceanClear);
scripts/terrain/ocean_water_type.py patches a built plugin in place. In game unverified.
All-ocean Nirn with the coating-free ocean biome, Skyrim lifted 395 m (owner, 2026-10-18): the planet's sea all round
to the horizon, surf on the beaches; but rivers and lakes gone (our cell water does not draw over an ocean biome, as
at Jemison's ocean spot). `lod --river-water` places the vanilla placeable water activator Water50mClearLake (05486F,
found by find_water_objects.py) at each river / lake cell's level, scaled x2.02 to the 100 m cell; objects.json bases
may now name a vanilla base ("vanilla": hex), which TerrainOverlays places without a record of ours. Unverified: the
activator's plane size / origin (50 m, centred assumed).
Vanilla water activators measured (owner's model_bounds.py runs): Water\Water50m.nif is a 50 m square centred on its
origin, Water\Water16m.nif a 16 m square centred within 0.12 m; so the 50 m pieces sat right, but one level per 100 m
cell covered banks and slopes beside the rivers (owner: "not following the way Skyrim water was"). The overlay build
now also writes `water.pieces`: 16 m squares where >= 15 % of Skyrim's LAND vertices lie under their cell's water
level, at the level most of them share (skyrimwater.water_pieces); `lod --river-water` places Water16mClearLake
(039FD6) on each (`--river-water-cells` for the old 50 m per cell).

## Skyrim's water survey: sea vs rivers (2026-12-07)
`scripts/terrain/skyrim_water_survey.py --skyrim-data <Skyrim SE Data> --out <json>` (read-only, ~5 s; official masters,
later records win; field names from xEdit TES5, so **supported**; counts **verified**).
* **Sea:** the world's default water. Tamriel WRLD NAM2 (water) and NAM3 (LOD water) = DefaultWater 000018, DNAM
  default water height and NAM4 LOD water height -14,000 units (-200 m). 10,432 of Tamriel's 11,187 cells use it (no
  XCWT, XCLW 0x7F7FFFFF = the default level). Every cell has DATA flag 0x2 (has water).
* **Rivers are their own water types, per cell (XCWT):** RiverWaterFlow (Update.esm 001232) 604 cells (424 at their
  own level, 180 at sea level: the lower courses and mouths); fixed-direction variants RiverWaterFlowNE 9 / SE 1;
  DefaultWaterFlowBlend (Update.esm 001235) 14 cells, mostly at sea level (river meets sea); DefaultVolcanicWater
  39 (Eastmarch hot springs, -145 .. -169 m); DefaultCreekWater, MurkyWater, marsh, a dungeon camp: 1 - 2 each.
  81 cells hold DefaultWater at their own level (still lakes and pools).
* **Flow maps (verified files):** `textures\water\skyrim.esm\flow.<x>.<y>.dds`, 641 of them, one per cell, 64 x 64,
  6 mips, uncompressed 32-bit BGRA. 594 of the 604 RiverWaterFlow cells have one (and all 14 FlowBlend cells, 24
  default-type cells). Texels without water hold B 255, G 0, R 120, A 255; on the water G and R vary (G 24 .. 172,
  R 203 .. 255 in flow.-16.11): the flow direction / speed, exact encoding **unresolved**. 573 placed
  CellWaterCurrentMarker statics (marker_current01.nif) along the rivers: the Creation Kit's input for those maps,
  **supported hypothesis**. Only one cell has XWCN / XWCU (cell water currents).
* **Water types:** RiverWaterFlow FNAM 0x08, DefaultWaterFlowBlend 0x18, DefaultWater 0x00 (flag meaning: flow
  related, **supported**); RiverWaterFlow and FlowBlend name `textures\water\RiverFlow.dds` besides DefaultWater.dds.
  NAM0 (linear velocity): DefaultWater (0.22, 0.22), RiverWaterFlow (0, 0) (its motion comes from the flow map),
  RiverWaterFlowNE (2.54, 1.35), RiverWaterFlowSE (1.8, -2.2), creeks / marsh / volcanic small values.
* **Placed water (Tamriel):** 178 water activators: Water1024 planes with a type (RiverFlowNE 39, Creek 29,
  Volcanic 19, DefaultWater 15, CreekFlowSW 9 ...), tundra stream water meshes with CreekWaterFlow (27), horse
  troughs 29. The white water is separate effects: 4,143 water-ish placements: splash particles (578), rapids
  (FXrapidsFallsLine01 212, FXrapidsBig01 126, FxRapidsRingHeavy 114, FXRapids / 02 128, FXrapidsRocks01 71),
  waterfalls (body / skirt / thin / spray ~400), mist (~450), salmon jumping (89); plus riverbed rocks and trims
  (RockPile*RiverBottom / RiverbedEdge, MountainTrim*Riverbed).
* **Ours today (staged exterior):** every river / lake cell is WaterClearLake (a still lake type), then 16 m vanilla
  water squares on all-ocean Nirn; the exterior build skipped 6,776 effect placements (about 3,500 of them river
  splash / rapids / mist / waterfalls), 337 water planes (149 Water1024) and the water sound markers
  (skipped.json). Of Skyrim's flowing look we have none.

## Flowing water in Starfield: what the engine offers (research, 2026-12-07)
Read from Starfield.esm (raw subrecords), ContentResources.zip (48,459 .mat), all 50 `Starfield - *.ba2` name lists
and Starfield.exe strings. **Verified** unless labelled.
* **No per-cell flow maps.** No `textures\water\<plugin>\flow.*` in any archive; no water type names a texture.
  Starfield's 15 WATR have EDID FULL ANAM FNAM WASH YNAM DATA DNAM (152 bytes) GNAM NAM0 NAM1 + curve refs
  (ENAM HNAM JNAM LNAM MNAM QNAM UNAM); the only motion field is NAM0 (linear velocity, a fixed vector per type):
  WaterOceanClear (0.25, -0.15), WaterOceanDark / Algae / Nitrogen (+-0.26, -0.15), WaterSilt (0.13, -0.10),
  WaterClearLake and WaterClear (0, 0). So in Starfield a water type moves one way everywhere, as Skyrim's own
  RiverWaterFlowNE / SE types do.
* **Water materials** (`Materials\Water\*.mat`, 18): WaterSettingsComponent (edge falloff, depth blur, refraction,
  LowLOD), WaterFoamSettingsComponent (shore foam mask, noise, WaveAmplitude / WaveDistortionAmount ...),
  WaterGrimeSettingsComponent; none has a flow component. A placed water activator can name its own WaterMaterial
  (Water16m1mDepthFountain -> watersmooth.mat).
* **Generic material flow:** BSMaterial::FlowSettingsComponent (FlowMap texture, FlowSpeed, FlowExtent, FlowUVScale,
  target UV stream / layer) in 661 materials (lava puddles, effects, fountain streams use
  textures\effects\waterflowgentle_*). That the water shader honours it on a water material: **unresolved**.
* **Unreferenced:** `textures\water\defaultflow_normal.dds` (Textures10.ba2), named by no .mat and no exe string:
  purpose **unresolved** (a leftover of Skyrim's flow system, supported hypothesis).
* **Physics currents survive:** Starfield.esm statics CellWaterCurrentMarker 000061, WaterCurrentMarker 000062,
  WaterCurrentZoneMarker 0000C4; exe ExtraWaterCurrentZoneData, console ToggleWaterCurrentGeometry ("Displays or hides
  water current geometry"), fDefaultWaterfallCurrentVelocity:HAVOK. They push actors / objects; no visual link known.
* **Ways to flowing rivers:** (A) river water types of our own, cloned with NAM0 set per direction (e.g. 8 compass
  directions), each 16 m water piece using the one its river runs along (direction from Skyrim's flow map or the
  current markers); needs NAM0 to move the surface visibly in game (untested; the ocean types' 0.25 is slow).
  (B) a river water material with a FlowSettingsComponent and flow maps converted from Skyrim's (untested, may draw
  nothing). (C) Skyrim's rapids / splash / mist effects on top, independent of A / B.

**River flow test (2026-12-07, scripts/terrain/river_flow_test.py + dotnet/RiverFlowTest; owner:
tools/owner/river_flow_test.ps1).** Riverwood's 381.4 m stretch (67 of the 94 vanilla 16 m water pieces within 300 m
of the spawn) in thirds along the flow; downstream (0.727, 0.687) = from the 393.6 m pieces to the 366.7 m ones, north-
east as Skyrim's White River. Upstream 22 pieces: (A) a copy of WaterClearLake with LinearVelocity 1.5 downstream
(1.09, 1.03, 0) on a copy of Water16mClearLake; middle 22: unchanged; downstream 23: (B) WaterClearLake on a copy of
Water16mClearLake with WaterMaterial = a copy of vanilla WaterSmooth.mat (own ids) + FlowSettingsComponent on its Layer1
UV stream (as Lava_Puddle_02.mat), FlowSpeed 1, a uniform 4 x 4 flow map R 255 G 128 (+U; the piece's UV direction is
not known). The new references live in S2SRiverFlowTest.esm (masters Starfield, exterior, planet; cell overrides as
PluginSpike's); the originals are hidden in the installed exterior plugin (Initially Disabled, sunk 1000 m), their
flags / DATA kept in C:\Modding\work\river_test\river_test_state.json. Offline: 45 of 45 pieces placed in 6 cells;
hide + restore on a copy of the installed plugin gave the same bytes.
**In game (owner, 2026-12-07):** the test pieces were in place (their console IDs differ from the exterior's), and
"it all looks the same": no visible drift at LinearVelocity 1.5, and the flow-map material looked like the plain
water. Unresolved: whether NAM0 moves the surface at any speed; the flow-map route is dropped for now.
Second round (owner: "give the different water speeds different colors", as the Whiterun water-type test did): the
same stretch in four runs along the flow, upstream first, each a copy of a differently coloured vanilla WATR with
NAM0 downstream: speed 0 unchanged (WaterClearLake, 16 pieces, 157 m to 32 m upstream of the spawn), 5 WaterSilt
(17, 22 m upstream to 47 m downstream), 20 WaterOceanAlgae (17, 48 to 139 m downstream), 80 WaterOceanDark (17, 149 to
263 m downstream); `--speeds` / `-Speeds` picks them, `river_flow_test.COLOURS` the colours. Offline: 51 of 51 pieces
placed in 6 cells.
**In game (owner, 2026-12-07, screenshots by day and night):** speed 0 (WaterClearLake, dark clear green) and 5
(WaterSilt, murky olive) move alike; 20 (WaterOceanAlgae, bright green) moves differently from the silt; 80
(WaterOceanDark) "looks very similar to the bright green water in terms of flow". **Supported hypothesis:** NAM0
LinearVelocity does not visibly move the surface (20 and 80 alike); the livelier surface is the ocean types' own
waves. No water-type setting gives a river a direction; Skyrim's sense of flow is its white-water effects (above).
Colour: WaterOceanDark "is wayyy better color wise for everything" (owner; also the Whiterun pick, 2026-11-27).
**Rivers as WaterOceanDark (owner: "Yes, switch rivers", 2026-12-07).** The 3,446 river pieces were vanilla
Water16mClearLake 039FD6 placed as is (WTFM WaterClearLake 01C0CC). scripts/terrain/river_water_type.py patches the
staged exterior: one ACTI SKY_RiverWater, a byte copy of 039FD6 (873 bytes, uncompressed in Starfield.esm; its FormIDs
point into Starfield.esm, the exterior's master 0) with WTFM WaterOceanDark 0560D0, in a new ACTI top group before
STAT; every river piece's NAME pointed at it (esm_patch.set_ref_bases); objects.json keeps "vanilla" on the base (LOD and
the test scripts unchanged) and adds "water_type" / "patched_base". Offline on a copy of the staged plugin: 3,446 of
3,446 pieces moved, none left on 039FD6, no duplicate FormIDs, HEDR count / next ID updated. A restage does the same:
`make_skyrim_objects.py lod --river-water-type` (default 0560D0) and TerrainOverlays copies the activator for a
vanilla base with "water_type". Owner: tools/owner/river_water.ps1 (OWNER-SETUP 8y). Installed by the owner the same
day (the staged plugin carries the ACTI); not yet judged in game.
**River water in object LOD (2026-12-07; owner: rivers should show far away "ideally the same way the oceans do").**
- The ocean is the planet's own (one level, engine-drawn, also on the surface map); the rivers are 300+ m above it.
- **Verified** (Starfield.exe strings): [Water] bUseWaterLOD, fWaterLODFadeDist, fWaterLODFadeEndDist,
  fWaterMaterialLODDistance, bReflectLODObjects; water shader variants named LOW_LOD. Owner's console: 1 / 50 / 200 /
  10. Raising the three distances (setini 5000 / 20000 / 2000) changed nothing for the rivers (owner, in game).
- **Verified** (Starfield.esm): Water16mClearLake carries a BGSLodOwner_Component (REFL: BGSLodOwnerComponent,
  MeshLODDistanceOverride, ConfigurableLODData, DistantLODs, Reduction 40.0); its meaning for water: unresolved.
- **Verified** (Starfield - MeshesPatch.ba2, every meshes\terrain\<world>\objects\*.nif, 4,445 of 4,448 read): object
  LOD lists 1,448,415 instances of 2,311 bases; activators occur (Ind_Switch_*, CrateLaserCutter01) but none of the 42
  water activators. Format note: after an entry's instances a u32 counts 16-byte material overrides (fid, two hashes,
  "mat\0"); our writer always writes 0 there.
- Test (scripts/terrain/river_lod_test.py, owner tools/owner/river_lod_test.ps1, OWNER-SETUP 8z): every river piece
  added to the existing LOD files at levels 1 / 2 / 4 as SKY_RiverWater with Water\Water16m.nif (offline on a copy:
  3,446 per level under both LOD world names, SKYTamriel and SKY_Tamriel; 1,028 files rewritten; restore byte-identical).
  **In game (owner's screenshot over Whiterun, 2026-12-07):** the rivers drew far away in the right places, magenta.
  **Supported hypothesis:** Water16m.nif's placeholder material has nothing to draw outside the water system (the
  real water comes from the activator's water type), so LOD cannot show real water this way.
- Round 2 (`--surface own`, the default now): a LOD-only STAT SKY_RiverLOD (a copy of one of the plugin's STATs with its
  own EditorID, OBND +-8 m and model) drawing our own 16 m surface 0.1 m under the water level, with the distant sea's
  material (flat colour 12, 34, 46, tiling wave normals, roughness 60; `-Colour` / `-Roughness`). The wave repeat is 16 m
  (one per piece; the sea's 48 m needs UVs across pieces). Offline on a copy: STAT 03A44C added once (a re-run reuses
  it), 3,446 instances per level and world name, restore byte-identical and the 6 surface files removed. Unresolved:
  whether LOD animates a material (the waves are still otherwise).
  **In game (owner's screenshot from the air over a lake town, 2026-12-07):** the far lakes are covered where the
  pieces are, but in a flat light blue, not the dark 12, 34, 46, and "static". **Unresolved:** where the light blue
  comes from (sky reflection on the glossy surface is one candidate; `-Roughness 200` tells).
- Round 3 (default since 2026-12-07): the same surface, its waves scrolling one 16 m tile every `--scroll-seconds`
  (20; 0 = still). **Verified** (ContentResources.zip, 48,459 .mat files): vanilla materials animate themselves with
  `BSBind` controllers on the root object (401 use a Float2DCurveController); NATerminalSignage02_Animated01.mat
  scrolls its UV stream's Offset 0 -> 1 over 20 s, looping, through a DirectoryComponent entry "OffsetUVStreamA"
  (MaterialUVStreamPropertyNode, BindingType Offset). `convert_material.add_uv_scroll` builds the same two components.
  Unresolved: whether object LOD runs material controllers.
  **In game (owner, 2026-12-07):** the far waves "kinda" move (**supported**: object LOD runs the controller); colour
  12, 34, 46 drew light teal (same hue, several times brighter than the real water); `-Colour 2,5,6` matches the near
  water, but a square grid shows across the lakes.
- Round 4 (default): colour 2, 5, 6; LOD pieces at scale 1.0 instead of the real water's 1.03 (the pieces sit on an
  exact 16 m grid, centres at 8 m: the overlap drew every seam twice, the likely grid); calmer waves (`--wave-slope`
  0.3, the sea's 0.6 before) so the 16 m repeat shows less.
Distance and map (owner, same day): the sea shows on the surface map and from afar, the rivers do not. **Verified**
(code): the sea is the planet's own ocean, drawn by the engine; the rivers are placed Water16mClearLake activators,
left out of object LOD by both builders (the installed size rule needs bounds, which the vanilla-water base has
none of; object_lod_skyrim.select skips bases marked `vanilla`). **Supported hypothesis:** the surface map draws
terrain and the planet ocean only, no placed objects. Unresolved: whether object LOD can draw a water material.

**Landing on Nirn (2026-10-18):** from the owner's survey_markers.py run of NewAtlantis (landing pads =
ShipLandingMarker_80m_Large FURN 00007145; map markers = MapMarker STAT 00000010 with XMRK, FNAM 0x13 on the
spaceport's, FULL, TNAM, VNAM, UNAM, VISI, XLKR to the pad; chain CityNewAtlantisLocation -> PJemison_Surface ->
PJemison -> SAlphaCentauri, Jemison's locations carrying XNAM 011720 (system) / YNAM 3 (slot)): the overlay build
writes `landing`, the flattest dry 80 m square within 1.5 km of the arrival (src/fo4sf/skyrimsite.py; Skyrim's LAND
heights), and make_planet.py adds to the planet plugin: SNirn_PNirn / _Surface / _Orbit (clones of Jemison's, YNAM =
the slot, orbit without its LCSR / LCEP), an override of our world's location with PNAM -> SNirn_PNirn_Surface, and in
an override of our world's persistent cell a landing marker and a map marker ("Skyrim", flags 0x13, type 4, linked
to the pad). Not yet seen in game.
**Verified in game (2026-10-18, owner):** with `--height-offset 385` on all-ocean Nirn (radius 7484 km) the planet's
sea meets Skyrim's coast ("the sea appears to work now"; calibration: at 395, Riverwood spawn read z 193.03 and the
sea surface -16.13, so Skyrim's coast sat ~10 m above the planet sea). Landing from space on Nirn works: the ship
landed at the generated pad (483.7 m from the Riverwood arrival, ground range 4.8 m over 80 m).
Sun path: at the pole (--latlon -1.5707963 0) the owner found the sun's position "a little strange" (supported
hypothesis: at a pole the sun circles near the horizon instead of rising in the east and setting in the west). With
the all-ocean biome map (--land-px 0) the pole is no longer needed, so the next test moves the overlay to lat 45 deg N
(--latlon 0.7853982 0); make_planet.py now warns about a non-pole latitude only when a land disc is used.
Owner, 2026-11-08, on the installed exterior: the sun "never really gets above you in the sky" (the pole's sun path,
if the build is still at -1.5707963). `scripts/terrain/set_planet_latlon.py` shows the planet record's master
worldspace entry (latitude / longitude) and moves it in place (planet plugin in the staging folder, the installed copy
when it is the same file, overlays_params.json), no rebuild: sea all round needs the all-ocean biome map (installed
Nirn: --land-px 0). Unresolved: whether the planet template (Jemison) has an axial tilt that also moves the noon sun.

Day length, tilt and the sun (2026-11-12, owner: "make the planet a 24 hour planet", NPC schedules run on 24 h).
Owner's dump of Earth / Mars / Luna / Jemison PNDT: ENAM (72 bytes) = six f64 (apoapsis, periapsis, ?, eccentricity,
inclination rad, semi-major axis km), then f32 axial tilt rad (Earth 23.0 deg, Mars 25.0, Jemison 5.0, Luna 7.0),
f32 rotation in turns per Earth day (Earth 1.0, Mars 0.96, Jemison 0.48, Luna 0 = tidally locked), f32 (Luna pi,
others 0), f32 0, u32 1, u32 0. Supported (tilts, inclinations, axes match the real planets); the in-game day length
read from it unverified. Nirn, a Jemison copy, therefore had a ~50-hour day and 5 deg tilt. set_planet_latlon.py
--day-hours / --axial-tilt-deg patch them in place (kept in overlays_params.json "planet"); make_planet.py writes
them (default now 24 h; tilt the template's unless given). Sun path = latitude (CNAM) + tilt + time of year: noon
sun height ~ 90 deg - |latitude| (+- tilt with the season); at the pole it circles the horizon. Unverified: whether
NPC package hours follow the planet's local day.

Local time vs the schedules' clock (2026-11-13, owner's tests on Nirn after the 24 h patch): local time and UT moved
together (+30 min each: the 24 h day works) but local ran 6 h 20 min ahead, later 6 h 10 min (a few minutes' drift
a day: the planet turns once per 24 h and also moves along its orbit); GetCurrentTime (the game hour the package /
time-of-day conditions use) = UT (7.21 at 07:12 UT). So NPC schedules run on UT while the sun follows local time.
Fix: S2STimeSync.esm, one start-game-enabled quest (a DialogueGeneric copy, as the voice quest) running
S2S_LocalTimeSync.psc: on game load and every 10 real seconds (a game-hour timer left a coc unsynced), only on Nirn, Game.SetLocalTime(game hour) when they differ
by more than 3 minutes. Built by tools\owner\time_sync.ps1 (Creation Kit Papyrus compiler + time_sync.py; the quest's
script block copied from a vanilla one-script quest, only the name ours). Unverified: the compile (Planet type,
GetCurrentPlanet, SetLocalTime's parameters), the quest starting in an existing save, SetLocalTime's cost. The console
passtime N passed odd amounts (1 -> 30 min, later 1 -> 5.5 h): use the Wait menu for timing tests.

Evenings (2026-11-20, owner: "the sun sets between 15:00 and 16:00 ... do the planet tilt, so that the sun sets round
6-7PM or even 7-8PM, it gets sooo dark"): axial tilt 0 (set_planet_latlon --axial-tilt-deg 0) makes the day 12 hours
at every latitude all year (sun up at local 6:00, down at 18:00; the early sunset was Earth's 23 deg tilt in winter at
Skyrim's latitude), and S2S_LocalTimeSync now keeps the sun SunLagHours = 1.5 behind the game clock: sunrise 7:30,
sunset 19:30 on the schedules' clock. Unverified in game (and the time sync itself still is).

Landing elsewhere (2026-11-15, owner: "could we change our landing spot on the planet to the Throat of the World").
scripts/terrain/set_landing.py: a Skyrim location's world location marker (LCTN MNAM) or --at X Y gives the place;
skyrimsite.flat_site picks the flattest dry 80 m square within --radius (default 600 m: the summit is steep, the
printed ground range says how rough the square is; Riverwood's pad: 4.8 m); the planet plugin's SKY_NirnLandingMarker
and SKY_NirnMapMarker move there in place (staged copy, and with --starfield the installed one when identical), and
overlays_params.json "landing" is updated (old ones kept in "landing_history"). No terrain rebuild, FormIDs unchanged.
Without --apply it only prints. Unverified on the owner's data.

## Bethesda's Creation Kit wiki (owner's copies, 2026-11-20): "Creating Overlays and World Spaces", "Distant LOD"
- Confirms (verified, official): an overlay's outer ring of cells is a blend zone where no assets or biome markers
  may be placed ("a 3x3 overlay will have only one cell of usable space"); matches uOverlayMergeZoneSize 1
  (commonwealth-scale.md). Ours keep it empty: Tamriel's flat border band past Skyrim's land, the cities' 4-cell
  parent ring (skyrim-cities.md).
- The recommended maximum overlay size is 6 x 6 cells (a recommendation: our much larger Tamriel overlay loads).
- A unique overlay's worldspace location is parented to the planet's Surface location; interior locations to the
  worldspace's location (as overlay_records.py does).
- Distant LOD: `CreationKit.exe -MockWorldSpaceLOD:<plugin> <World1>,<World2>` writes Meshes\Terrain\... LOD NIFs and
  LODSettings\...; objects need a layer with LOD enabled (Layers window). Our objectlod.py writes that same layout
  (skyrim-objects.md: verified in game).
- New to us: console `awpb <WorldSpace> <Planet> <biome index>` places a worldspace on a planet in one of its biomes
  and lands the player near its centre (e.g. `awpb OEBB003World Jemison 2`): a quick in-game check of a city
  overlay without a registration plugin. Untried.
- Loose files: [Archive] bInvalidateOlderFiles=1 in StarfieldCustom.ini (we pack archives; not needed).

### Straight borders between ground textures (2026-11-21, owner: "spots ... supposed to fade ... got off like squares")
- Cause (supported hypothesis, matches the screenshots): `--ltex-blend solid` cut each layer at alpha one half, and
  Skyrim's weights, bilinear between LAND vertices 1.83 m apart, cross one half along straight lines, so every smooth
  Skyrim fade became a dead-straight border (forest floor against dirt, snow against grass).
- Now `--ltex-blend noise` (default): Skyrim's weights are read at a smoothly shifted spot (up to `--ltex-warp` 3.5 m,
  `landtex.warp_offsets`, the same shift for every texture) and each sample takes one texture by summing the quadrant's
  kept textures in a fixed order (by form id) until they pass one shared coherent noise threshold (`landtex.blend_noise`,
  6 m patches with 2 m detail). Still only alpha 0 or 7 per sample (what rendered clean); borders wander in natural
  curves and wide fades become irregular patches covering about each texture's weight. Both fields depend on the world
  position only, so they continue across quadrants (whose stacks differ) and tiles. Synthetic checks: tests/test_landtex.py
  (a sharp border bends by metres, a 100 m fade covers its weight, two halves encoded apart match the whole).
- Installed without a full re-stage: `tools\owner\terrain_blend.ps1` runs `scripts\terrain\refresh_btd.py recompute`:
  the installed exterior (skyrim_all, 2026-10-16) predates build_command.txt, so the texture layers are recomputed from
  Skyrim.esm with the staging's own ltex_mapping.json, ltex_overrides (overlays_params.json), LTEX tables and tiles.
  A spot check first encodes 24 bands the old way (solid; --check-blend) and needs 98 % of samples to draw what the
  installed BTD draws, else nothing is written. Heights kept byte for byte; the BTDs as built are copied to
  <staging>\btd_before_blend. (`rebuild` / `splice` remain for stagings that have build_command.txt.)
- The owner's skyrim_all has no ltex_mapping.json either (owner 18:49). Then the mapping is read off the installed
  terrain: for each Skyrim LTEX, the texture the staged BTD draws most where Skyrim paints it at 95 % or more (else where
  it is the largest layer), over 48 sampled bands; the spot check uses other bands. Synthetic check: the learnt mapping
  gives the same BTD as the saved one (tests/test_landtex.py).
- Unresolved: the flat grey-blue "snow" patches the owner saw where Skyrim paints grey gravel and rock near Riverwood
  (owner 18:31): a texture mapping or conversion problem, not the blend; `ground_at.py` at such a spot says which
  Skyrim LTEX it is and what the BTD draws.
- Owner's run (2026-11-21 19:13, verified): no ltex_mapping.json, so the mapping was learnt off the installed terrain:
  66 of 66 Skyrim textures (LSnow01 3.4 M samples, the engine default 1.4 M, LSnowRocks01 0.8 M, ...); spot check of 24
  other bands encoded the old way: 100.0 % of samples draw what the installed terrain draws; noise blend (warp 3.5 m)
  written into the BTD and its meshes copy, heights kept; at most 4.8 % of a quadrant's weight is past its five layers
  (where a quadrant has more than five textures the extra ones give way: a possible straight 50 m quadrant edge, open).
  Reinstall and the 53 hidden statics re-patched; 8.4 min in all. In game: pending.

### Grey strips along Skyrim cell edges (2026-11-21 19:38, verified offline)
- Owner's spot (game -1967.16, 747.84): which_ref.py: no object within 6 m (not a mesh); ground_at.py: Skyrim paints
  0.54 LReachGrass01NoGrass, 0.42 LReachDirt01, 0.04 LDirt01, 0.01 LRocks01NoRocks at the nearest vertex (row 31 of 33,
  next to the cell's north edge), the build draws LRocks01NoRocks at alpha 7 (the grey-blue "snow" is that rock texture).
- Cause (verified on a synthetic two-cell case): landtex.merged_grid wrote each cell's 33 x 33 weights into the merged
  grid, but a cell without a texture wrote nothing for it, so on the vertex row / column two cells share, that texture
  kept the earlier cell's value while the later cell's own textures were written over it: two textures both at 100 % on
  the edge line, a vertex-wide (1.8 m) straight strip along a 58.5 m cell edge. Fixed: a cell with data writes zeros for
  textures it lacks (consistent_edges), so the cell written last owns the shared edge for every texture.
- Every build since October had it (the spot check passed because the check used the same stitching). refresh_btd.py
  recompute now writes the fixed stitching and spot-checks against the terrain as built (the btd_before_blend copy
  once a recompute replaced it) with the old stitching (consistent_edges=False).
- Owner in game after the fixed stitching (20:48): the grey-blue strip and long straight borders are still there, with
  the noise blend visible on parts of the same edges (so the new BTD is in use). The cell-edge fix was real but not the
  cause of these; still open: a dropped texture at a 50 m quadrant edge (five textures per quadrant), a real Skyrim rock
  area whose converted texture looks pale and sky-tinted (as LDirt02 did in October), or something else.
  `ground_at.py --map 15` now prints side-by-side character maps (Skyrim's strongest texture / what the BTD draws, the
  same letter for a Skyrim texture and its converted slot, quadrant and Skyrim cell edges marked, each nearby
  quadrant's five textures) to tell these apart.
- Owner's ground_at --map at the strip (20:58, verified): Skyrim itself paints LRocks01NoRocks over much of this area
  (both maps agree on where), every nearby quadrant holds it (not the five-texture limit), and the strip is a 2 - 3 m
  band of rock on the north side of a Skyrim cell edge where Skyrim's rock stops sharply at the edge. The warp (3.5 m on
  12 m waves) slid that straight edge sideways instead of bending it. Now WARP_M 1.5 m on 5 m / 1.8 m waves: on a sharp
  synthetic edge the border stays within 4 samples (3 m) of Skyrim's, average offset under 1.5 samples (test).
- Still to compare with Skyrim: how LRocks01NoRocks looks (pale, smooth, sky-tinted grey-blue here; Skyrim's is grey
  gravel, mostly under grass objects, which are not converted yet).

### Pale grey band and missing pale ground (2026-11-22)
- Owner's ground_at at the band (game -1955.40, 749.15): Skyrim paints LRocks01NoRocks at 100 % (the area: it and
  LRocks01, on spare slots 00030138 LRockSedCracked01 and 000557E2 LRockWorn01). Our converted
  textures\skyrim\ground\lrocks01norocks_color.dds (owner's zip, verified): dark detailed gravel, sRGB mean (39, 40, 41),
  linear luminance 0.027; in game the band is pale, smooth, blue-grey with crack lines. Supported hypothesis: the game
  does not draw our material for these slots (their vanilla records' look), not a blend or texture-content problem.
- Owner's "snowy in Skyrim, not here" spot (game -1843.91, 847.80): Skyrim 0.52 LReachDirt01, 0.34 LReachMossyRocks01,
  0.15 LRiverMud01; the build's map matches Skyrim's layout; in game the ground there is dark. Our rock-type textures are
  all dark (NoRocks variants: linear luminance 0.024 - 0.044); possibly the per-texture mean vertex tint
  (--skyrim-ground-tint vertex) darkening pale Skyrim textures. Unresolved without Skyrim's own textures to compare.
- Test: scripts\terrain\ground_colour_test.py / tools\owner\terrain_colour_test.ps1 paint the staged colour textures of
  LRocks01NoRocks magenta, LRocks01 cyan, LReachMossyRocks01 yellow and reinstall; -Restore undoes it.
- Owner's colour tests (2026-11-22, verified in game): magenta (LRocks01NoRocks, slot 00030138) and cyan (LRocks01,
  000557E2) show where Skyrim paints them (the pale "snowy" mound by the cliff in Skyrim is our magenta, so that
  texture is far too dark: dark gravel, linear luminance 0.027, against Skyrim's pale ground: tint / brightness, open).
  Red / green / orange / blue / yellow (LReachGrass01, LReachGrass01NoGrass, LReachDirt01, LDirt01,
  LReachMossyRocks01) were painted the same way but appear nowhere, and the grey band at -1955.40, 749.15 stayed grey
  with all eight painted. Not water (owner). Supported hypothesis: for those slots the game does not use our material
  (the band: the vanilla look of one slot, e.g. 0019E83A LSandRipple01_Pale for LReachGrass01; the forest floor:
  possibly 00048350 LGrassClover01_Red's own clover). `scripts/terrain/ltex_winner.py` lists, per overridden slot,
  every plugin in the load order with that LTEX and its BNAM, to see whether another plugin wins.
- ltex_winner.py on the owner's install (2026-11-22, verified): 55 of 55 overridden LTEX win with our BNAM (only
  Starfield.esm and SkyrimTerrainTamriel.esm define them; no DLC or other plugin touches them). So the load order is not
  why five painted textures never showed. Next: `ground_material_check.py` reads each material from the installed
  archive, checks its textures are there, and lists resource IDs shared between our ground materials.
- ground_material_check.py on the owner's install (2026-11-22, verified): all 55 materials in the archive, every
  texture they name present, no resource ID shared. Next suspect (supported hypothesis): loose files in Data
  (textures\skyrim\ground, materials\skyrim\ground) left by earlier ground tests, which win over the archive and so
  ignore both the paint and later conversions; the checker now lists them.
- Loose files: none (owner's run, 2026-11-22). So the archive holds what we expect and nothing overrides it, yet five
  painted textures never appear: supported hypothesis, the terrain draws other textures than ground_at's reading of the
  BTD predicts at those places (e.g. our LPineForest forest floor where Skyrim paints Reach dirt / grass; the band one
  more texture). Test: `ground_colour_test.py label` (terrain_colour_test.ps1 -Label) gives every converted ground
  texture its own name in black letters, so each patch in game names the texture drawn.

### The grey-blue "snow" band: quadrant byte blending at 50 m edges (2026-11-22)
- Label test (every converted ground texture shows its name, verified in game): the band reads LGRASSSNOW01NOGRASS,
  the forest floor around it LPINEFOREST..., neither painted by Skyrim there. ground_at at band spots: rows 5505 - 5507,
  i.e. the first 2 - 3 sample rows of quadrant row 86; inside quadrants (row 5534) the label matches the file's head
  reading. Band spot: active byte 1 = 47 here, 7 in the quadrant to the south; LGrassSnow01NoGrass (entry 24) and
  LPineForest03 (entry 23) lie between, as an engine blending the two quadrants' bytes near their shared edge would draw
  (supported hypothesis; unverified how wide or how it weighs).
- Fix: --ltex-blend noise now plans byte positions per quadrant with its neighbours (landtex.plan_slots: shared
  textures keep the neighbour's position, unused positions copy the neighbour's byte, all five bytes filled, byte 4 the
  base) and encodes edge-aware (encode_band_aligned: within EDGE_SAMPLES 4 of an edge a sample uses only positions whose
  byte equals the neighbour's). Two passes per tile (quadrant texture sets, then samples). Test: a synthetic two-quadrant
  band where every sample within 4 of the edge uses a byte equal across it.
- Owner's next look (2026-11-22 12:26 - 12:33, verified in game): the snow band is gone and the ground layout follows
  Skyrim's, but straight-edged patches of one texture remain along quadrant edges (grey at -1846.08, 849.67; the
  riverbank grass ending in a straight line at -1848.57, 913.23). ground_at at the grey patch: 3 rows into quadrant
  (88, 35) [28, 15, 31, 39, 41], south neighbour [45, 51, 50, 39, 28]: only byte 3 (MossyRocks, 7 % there) equal, so the
  edge rule forced the whole 3 m strip to it (verified from the map). Cause: positions planned quadrant by quadrant
  drift (ReachDirt byte 0 here, byte 4 south).
- Now: landtex.plan_slots gives each texture one position for the tile where it can (greedy colouring of textures
  by how much they meet, same quadrant must differ), then swaps positions within quadrants (with sideways steps) to
  line up shared textures weighted by their share of both quadrants. Around Riverwood about ten textures meet in
  neighbouring quadrants, more than five positions can separate, so minor ones may still differ; the dominant one
  lines up (test with the owner's quadrants). The build prints how many edge samples still drew another texture.
  144 x 144 quadrants: 32 s.
- Owner's run with the map-wide positions (2026-11-22 12:58, verified): 0.63 % of samples near quadrant edges drew
  another texture than Skyrim's to avoid an edge blend; spot check 100 %; 15.5 min in all. In game: pending.

### How vanilla Starfield terrain lays out its texture bytes (2026-11-22, open)
- The edge rule our fixes follow (neighbouring quadrants' bytes blended near their shared edge) is inferred from the
  owner's in-game readings. `scripts/terrain/vanilla_btd_survey.py` reads a sample of Bethesda's own BTDs and
  reports whether neighbouring quadrants keep shared textures at the same byte, whether a texture keeps one position
  per file, which alphas they use, and by distance to an edge how often a byte that differs from the neighbour's is
  drawn: if vanilla avoids those near edges, that is the rule and its width.
- First survey run (owner, 2026-11-22 13:15): 2004 vanilla BTDs; the 12 read were mostly procedural source tiles
  with no LTEX table (canyons / fields / hills / mountains ...: 92.6 % of quadrants use one byte, neighbours 97.5 %
  identical), so the edge table (differing positions drawn 20.2 % at every distance, no dip) does not speak for
  hand-made worlds with LTEX tables. Worth noting (verified, those tiles): partial alphas 1..6 are common (bytes 1 - 3:
  about 35 % of samples), i.e. vanilla terrain does use in-between blends. The survey now skips tiles without an LTEX
  table and reads the largest hand-made worlds, with a per-file near / far edge line.
- Survey of the 12 largest hand-made vanilla worlds (owner, 2026-11-22 13:17, verified): neighbouring quadrants'
  maps identical 95 %, shared textures at the same byte 97.7 %, each texture at one position 96 % (Bethesda keeps one
  list order across a world). Differing positions are drawn as often near edges as far from them (19.5 % / 19.4 %): no
  edge avoidance in vanilla (mismatches are rare there, so this neither proves nor rules out the blending). Partial
  alphas 1..6 on most samples (byte 1: 20 % zero, 21 % full, the rest between). Bytes 5..7 are filled in 96.6 % of
  quadrants (their use unresolved; in October a base at byte 5 did not show).
- So: aligned positions are what vanilla does (kept), and in-between blends are normal. `--ltex-blend smooth` writes
  Skyrim's own mix as alphas at the aligned positions (no noise, no warp); October's "specks" from partial alphas were
  seen while the index bug drew wrong textures, so they are retested this way (terrain_blend.ps1 -Blend smooth).
- Owner's smooth run (2026-11-22 13:37, verified): 0.50 % of Skyrim's mix near edges moved to other textures; 4.7 min
  in all (noise: 15.5 min; no noise / warp fields); archive 4,241 MB (from 4,203: partial alphas compress less).
- In game (owner's side-by-sides with Skyrim, 2026-11-22 18:48, verified): riverbank by the bridge, the clearing by the
  stairs, the fallen log, the village by the big tree and the cliff slope show soft fades, no 50 m straight edges or
  square patches and no specks (October's specks were the index bug, not partial alphas). `smooth` is now the default
  (make_skyrim_overlay.py --ltex-blend, refresh_btd.py --blend, terrain_blend.ps1 -Blend); noise / solid stay as options.

### Ground colour against Skyrim (2026-11-22, open)
- Same screenshots: where Skyrim's Riverwood ground is green and fairly bright (grass, moss, clover forest floor),
  ours is dark grey-brown: dirt, a near-black cracked rock texture with black splotches (riverbank, log, village
  corner, cliff), and pale blue-white sky-reflecting patches under the trees by the log (as LRocks01NoRocks drew at the
  band: a near-black albedo dominated by the sky's reflection). The layout matches Skyrim (label tests), so what
  differs is each texture's colour / brightness, not where it is.
- Candidates (unresolved): (a) Skyrim multiplies each texture by the local vertex colour (VCLR), greener around
  Riverwood; we bake one Tamriel-wide mean per texture, which can be darker and browner here; (b) Skyrim's diffuse
  textures are darker than Starfield's PBR albedos (vanilla dirt luminance about 0.17, our NoRocks textures
  0.024 - 0.044) and Skyrim's lighting brightens them; (c) a conversion problem in some textures (the black splotches).
- `scripts/terrain/ground_tone.py --pos X Y --radius 20` (read-only) prints per Skyrim texture around a spot its
  diffuse colour, the local vertex colour, the baked tint, Skyrim's look there against our staged texture, and the
  area's mix both ways: (a) shows as here differing from baked, (b) as a dark diffuse with ours close to it, (c) as
  ours far from diffuse x baked.
