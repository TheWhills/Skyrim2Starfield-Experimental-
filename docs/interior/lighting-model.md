# Interior lighting: Skyrim's model, Starfield's, and how the converter should map one onto the other

Started 2026-11-21. Owner, with Skyrim / Starfield screenshot pairs of the inn, its stairs, a candle table, Faendal's
and Alvor's houses and a basement: "its inconsistently lit. If we brighten or darken it everywhere it wont look like
skyrim because like, the inn is super dark but faendals room looks less dark ... Its just not being lit the same", and:
"we need to figure out skyrims lighting vs starfields, so that the converter when expanded gets the lighting right for
other rooms we haven't seen yet". Goal: a rule that lights any converted room the way Skyrim does, with one global
brightness for taste, not per-room tuning.

## What the build does now (end of 2026-11-21; verified, the code)
Lights (PluginSpike SkyrimLight, per Skyrim light):
- a copy of LGT_Fire_Cauldron (3197A6, 4000 lm, 8 m) with Skyrim's radius and colour, 95 mired warmer
  (LIGHT_TEMPERATURE warm), a subtle 15 % flicker every 0.5 s (LIGHT_FLICKER subtle), FalloffExponent Skyrim's (no
  visible effect, measured below);
- lumens = 4000 x clamp(LIGHT_POWER 2 x max(fade, 1) x max(1, (radius / 8 m)^2), 1, LIGHT_MAX_SCALE 256)
  x the per-light distance fit (fit_scale, 0.25 .. 2; lightmodel.distance_fit); cell light_scale 1 under auto exposure;
- lights within 1 m of one already placed are dropped (LIGHT_MERGE_M); no area light yet (the sphere rows are a test).
Room light:
- lighting template 006658 with Skyrim's ambient / directional colours (CELL_AMBIENT skyrim);
- Skyrim's six directional ambient colours baked into a cube map as the cell's environment light
  (lightmodel.ambient_env x ENV_AMBIENT_SCALE 35; -AmbientScale; 75 before 17:18, 150 earlier).
Picture (one image space for the batch, FO4Port_IS_SkyrimAdapt; make_skyrim_interior.write_adapt_imagespace):
- a copy of DefaultImageSpace (000167) made to look like LGT_NoLut (no tone-map override, ColorLUT, bloom 4 / 4, grey
  tint): auto exposure EV100 0 .. 10, metering 90 .. 97 % of the histogram (-MeterDarks 90 -MeterBrights 3), adaptation
  speed 0.5 both ways (-AdaptSpeed), Cinematic Brightness 0.75 (-ExposureBrightness), compensation curve +0.5 (has no
  effect, verified); no Skyrim colour grade (--skyrim-grading opts in).
Not yet seen in game: Brightness 0.75 and adapt speed 0.5 (built 17:25 / 17:34, owner paused lighting at 17:49).
The rule before 2026-11-21 (lumens clamp 1 .. 16, image space 1C6C37, single ambient colour) is in Git history.

## Skyrim (vanilla SSE)
- **Point lights (verified):** Community Shaders' package/Shaders/Lighting.hlsl, the vanilla loop (without its light
  limit fix): `intensityFactor = saturate(dist / radius); if 1: skip; intensityMultiplier = 1 - intensityFactor^2;
  lightColor = PointLightColor * intensityMultiplier`, then the usual N.L. No inverse square; nothing past the radius.
- **Fade (supported):** the engine fills PointLightColor with colour x fade (the light limit fix's own path multiplies
  light.fade explicitly). The reference's XLIG "Fade 1.35+/-" offset (verified layout, xEdit) adds to it (supported).
- **Gamma space (verified for the vanilla path):** no linearisation of light or albedo; Community Shaders' linear
  lighting is an option of its own. So Skyrim's light, as seen, is light^2.2-ish in linear terms.
- **Ambient (verified that it is a 3 x 4 matrix on (N, 1)):** `DirectionalAmbient` in Lighting.hlsl. Built from the
  cell's six directional ambient colours (XCLL offsets 40 - 60, verified layout: xEdit wbDefinitionsTES5 /
  wbDefinitionsCommon wbAmbientColors; a lighting template's are in its DALC). How the six become the matrix:
  supported hypothesis, lightmodel.ambient_fit (constant = mean, N.x weight = (X+ - X-) / 2, ...).
- **Directional light:** XCLL directional colour x directional fade x N.L; its direction from the XCLL rotations
  (XY heading, Z elevation: hypothesis).
- **Inheritance:** XCLL Inherits flags (verified list, xEdit): 0x1 ambient, 0x2 directional colour, 0x20 directional
  rotation, 0x40 directional fade, ...; the six directional ambient colours follow 0x1 (supported).

## Starfield
- Physically based: lumens, metres, a falloff exponent, auto-exposure through the image space. **The falloff curve is
  unresolved.** Fallout 4's CK documents "Falloff Exponent: increases the intensity near the emitter; can achieve an
  inverse square falloff" (falloutck.uesp.net Light). Until measured, fo4sf.lightmodel uses H1, a windowed inverse
  square (E = lm / (4 pi d^2) x (1 - (d / R)^4)^2), as in other physically based engines.
- What a cell's AmbientColor does in Starfield, in what units, is unresolved too.

## First finding (worked, 2026-11-21): the falloff shape is less of the difference than it looks
Skyrim's light is gamma space. Linearised, (1 - (d / r)^2)^2.2 falls off nearly as fast as an inverse square: one
20 m light 4 m and 15 m from two objects gives near / far = 63 in Skyrim (linear) and 96 under H1, half a stop apart
(tests/test_lightmodel.py). So "bright at the source, dark further away" is not mainly the curve; the candidates for the
room-to-room difference are the parts we do not carry over: the six-colour ambient and the directional light (a big
share in a hall?), lights merged away, and the lumen rule (every light at least 8000 lm, the big ones capped). The
audit below measures each per room.

## The audit (scripts/interior/light_audit.py, read-only)
Per cell of the batch: Skyrim's lights (in use / disabled / off by default, radius, colour x fade), ambient, six
directional ambient colours, directional light, what comes from the template; the lights our build places, their
lumens, the Skyrim lights the merge drops; at the top of every placed object, Skyrim's light split into ambient /
directional / point-light shares, and ours / Skyrim's (point lights, H1) as a room median against the batch's
("vs batch", stops) and its spread inside the room (p90 / p10, stops). Output: the summary and
<work>\light_audit.json.

## Audit results, Riverwood (owner, 2026-11-21 12:18; ours under H1)
| cell | Skyrim lights | Skyrim light at objects p10 / med / p90 | ambient share | ours vs batch | spread in room |
|---|---|---|---|---|---|
| AlvorsHouse | 6 | 0.15 / 0.68 / 1.38 | 0.12 | +0.11 st | 2.6 st |
| FaendalsHouse | 5 | 0.21 / 0.77 / 1.24 | 0.11 | +0.71 st | 2.1 st |
| GerdursHouse | 6 | 0.42 / 0.65 / 1.28 | 0.11 | -0.23 st | 2.8 st |
| RiverwoodTrader | 5 | 0.47 / 0.78 / 1.54 | 0.10 | -0.12 st | 2.4 st |
| SleepingGiantInn | 8 | 0.11 / 0.31 / 0.84 | 0.20 | +0.15 st | 2.0 st |
| SvensHouse | 6 | 1.47 / 2.04 / 2.53 | 0.04 | -1.84 st | 3.5 st |

Read (verified from the output unless marked):
- Every room takes the same lighting template: ambient 45,48,48, the same six directional ambient colours, directional
  fade 0 (no directional light). Ambient is 4 - 20 % of the light; it does not make rooms differ.
- Every light is 512 units (7.3 m) except one 65.7 m light in Sven's house. Skyrim's brightness (colour x fade) runs
  0.85 - 2.91; ours are all 8000 lm, the 65.7 m one 64000 (the 16x cap; uncapped the rule would give 135x): Skyrim's
  differences between lights are flattened, and Sven's house is 1.8 stops darker than the rest relative to Skyrim.
- **Skyrim's own light on the inn's objects is half the houses' (median 0.31 against 0.65 - 0.78), yet the owner's
  Skyrim screenshot of the inn is bright.** Relative to Skyrim, ours puts the inn where the houses are (+0.15 st): we
  reproduce Skyrim's raw light about right (under H1), but Skyrim then brightens the dark inn and Starfield does not.
  Supported hypothesis: Skyrim's HDR eye adaptation (IMGS HNAM eye adapt strength / white; the cell's XCIM image space)
  raises a dark room's exposure more than our Starfield image space does. The audit now prints each cell's image space.
- Inside each room ours / Skyrim's spreads 2 - 3.5 stops: under H1, ours is much brighter right under a light and
  darker away from it (the owner, 11-16: "very bright right at the source").

## Skyrim's image space and eye adaptation (owner's second audit run, 12:23; Community Shaders ISHDR.hlsl)
- Every Riverwood room uses FarmInteriorIS (059B60): eye adapt speed 15, eye adapt strength 1.5, white 1.0, bloom 4;
  cinematic saturation 1.05, brightness 1.15, contrast 1.2; tint 5 % of (0.63, 0.39, 0.04) (verified, the audit).
- ISHDR.hlsl, the vanilla blend (verified): the frame is multiplied by avgValue.y / avgValue.x before the tonemap
  (avgValue.x = the eye's adapted average luminance, smoothed over time by the DOWNADAPT pass at the image space's
  adapt speeds; how the engine sets .y from eye adapt strength: unresolved). Reinhard with white point p:
  L (L p + 1) / (L + 1), which at p = 1 (FarmInteriorIS's white) is L: no highlight compression. Then saturation,
  5 % tint, x 1.15, contrast 1.2 about the average.
- Screens (owner's six pairs, 12:03; mean linear luminance of the middle of each frame, HUD cropped; framing differs
  a little between the games, so a stop or so is noise):

| scene | Skyrim geo-mean | Starfield geo-mean | Starfield vs Skyrim |
|---|---|---|---|
| inn, candle table | 0.007 | 0.0003 | -5.0 st |
| inn hall | 0.020 | 0.0008 | -4.7 st |
| inn stairs | 0.005 | 0.0002 | -4.6 st |
| basement | 0.010 | 0.0025 | -2.0 st |
| Faendal's bedroom | 0.011 | 0.006 | -0.9 st |
| a house with a hearth | 0.018 | 0.011 | -0.7 st |

- Read: on Skyrim's screens the inn is as bright as the houses although its raw light is half (mean linear 0.22 vs
  0.51 - 0.62): Skyrim's eye adaptation lifts it (supported). In Starfield the inn is 4 - 5 stops under Skyrim and the
  houses under one: Starfield does not adapt like Skyrim, and the inn loses about 2.5 stops more than the 1.3 stops
  adaptation explains - something in the big hall our model misses (the falloff at hall distances under H1, or what
  the screen sees: walls and pillars far from lights, against object tops sampled). Both need the measurements below.
- Starfield's image spaces are reflection blobs (Mutagen: IMGS = REFL / RFDP / RDIF), so their exposure settings are
  unresolved: SfInspect imgsdump writes them out for reading.

## Starfield's image space settings (owner's imgsdump, 12:30; names verified from the blobs' string tables)
TESImageSpace -> ImageSpaceSettings: OverallBlendAmount, UseOutdoorExposure; ExposureSettings: CameraExposureMode
(the strings AutoExposure, FixedValue, CameraExposure appear: three modes), AutoExposureSettings (EnableCompensationCurve,
ExposureCompensationCurve as a BSFloatCurve, ExposureMin, ExposureMax, AdaptSpeedDown, AdaptSpeedUp,
LuminanceHistogramSettings: IgnoredDarksPercentile, IgnoredBrightsPercentile), FixedValue (Exposure),
CameraExposureSettings (Aperture, Time, ...); SunAndSkySettings (IndirectLightingSkyTargetEv100, SkyLightingMultiplier,
...); BloomSettings; CinematicSettings (Saturation, Brightness, Contrast, TintColorValue, FadeColorValue, UseOutdoorLUT,
ColorGradingTexture, ColorGradingAmount); DepthOfFieldSettings. 10489 cells use DefaultImagespacePackin (06AD68, an
RDIF diff on DefaultImageSpace 000167); LGT_NoLut (ours) is a full REFL, used by 25 vanilla cells.
Values (verified, the owner's 15 blobs decoded by scripts/interior/sf_imagespace.py, every OBJT read to its last byte):
| image space | exposure mode | fixed EV | auto min / max | tone map | LUT |
|---|---|---|---|---|---|
| LGT_NoLut 1C6C37 (ours) | FIXED | 5.0 | 4 / 6 | ACESReference | ColorLUT |
| LGT_LUT_Int_Gen_v01..v05_curve (vanilla interiors) | FIXED | 3.5 | 4 / 6 | Hable (override) | LGT_LUT_Int_Generic_0x_curve |
| LGT_LUT_Int_AkilaCity_curve | FIXED | 3.5 | 5 / 7 | Hable | its own |
| DefaultImageSpace 000167 | AUTO | (5.0) | 4 / 6 | Hable | - |
| DefaultImageSpaceGenLUT 24A02A | AUTO | (15) | 13 / 15 | ACESReference | NaturalColorLUT |
**Our rooms' exposure is fixed: Starfield never brightens the dark inn** (verified). Vanilla interiors are fixed too,
at EV 3.5 (1.5 stops brighter than ours) with a Hable curve and a LUT.

## The rule now (2026-11-21): Skyrim's eye adaptation baked into each room's lights
- fo4sf.lightmodel.room_mean_linear: the room's mean Skyrim light (ambient + directional + point lights, luma, clipped
  at 1, linearised) at every placed object; adaptation_scale = (ADAPT_REF 0.55 / mean)^ADAPT_STRENGTH 1, within 1/8 - 8.
  ADAPT_REF: the Riverwood houses' mean (0.51 - 0.62), which sit within a stop of Skyrim's screens as built.
- skyriminterior.plugin_cell writes it to the cell JSON ("light_scale", "skyrim_mean_light"); PluginSpike multiplies
  the room's lumens by it (LIGHT_ADAPT 0 in lighting.json turns it off), one light base per room scale.
- The lumen cap goes from 16x to LIGHT_MAX_SCALE 256x (Sven's 65.7 m light: 135x by the rule).
- Expected (the audit's model): the inn's lights x2.5 (+1.3 stops), Sven's house x0.55 with its big light uncapped,
  the other houses within 0.2 stops of today. On the owner's screens the inn is about 3.9 stops darker than the houses
  relative to Skyrim: this explains 1.3 of them (supported hypothesis: full adaptation). The rest waits on the falloff
  measurement. The audit prints "before" (cap 16, no adaptation) and "now" per room against Skyrim's adapted screen.
- Owner's build (12:52, verified from its log): Alvor x1.086, Faendal x0.966, Gerdur x1.044, Trader x0.888, inn x2.498,
  Sven x0.552; 14 Starfield light bases.
- Owner's screens after it (12:58; same measure as the 12:03 table, framing close):

| scene | before | after | dark end (p10) | bright end (p90) |
|---|---|---|---|---|
| inn hall | -4.7 st | -2.6 st | -5.8 st | -1.1 st |
| bedroom (the house with the 65.7 m light: Sven's, supported) | -0.9 st | +1.1 st | -1.0 st | +2.1 st |
| inn stairs | -4.6 st | -4.5 st | -4.7 st | -1.6 st |
| basement | -2.0 st | -1.9 st | -5.1 st | +0.7 st |

  Read: the inn came up 2.1 stops (1.3 expected); the bedroom moved +2.0 (the model: +2.2 from the uncapped big light x
  the 0.55 adaptation) and now overshoots by a stop at its bright end. What stays: **places our lights do not reach at
  all** - the stairs, the dark end of every room (5 - 6 stops under Skyrim), while bright ends are within 1 - 2 stops.
- Why (verified for Skyrim, Lighting.hlsl's vanilla loop): `if (lightIndex < numShadowLights) lightShadow *=
  shadowColor[...]` - only the few shadow-casting lights are blocked by geometry; every other Skyrim light shines through
  walls, floors and pillars to its radius. Skyrim's stairwell is lit by the hall's lights through its walls. Whether our
  Starfield lights cast shadows (and so stop at walls) is unresolved: SfInspect lightstats shows how Starfield's lights
  are set (type Omnidirectional / ShadowSpotlight / NonShadowSpotlight, flags incl. DisableDistanceAttenuation,
  UseAdaptiveLighting with its EV100 range, RadiusFalloutExponent).
- A Skyrim light whose radius dwarfs its room (Sven's 65.7 m) acts as an even fill there; as a Starfield point light it
  floods the area near its position. Candidate: such lights become ambient / fill instead.

## Starfield's lights (owner's SfInspect lightstats, 13:03; field layout verified against xEdit wbDefinitionsSF1 LIGH DAT2)
- 1575 LIGH: types Omnidirectional / Shadow Spotlight / NonShadow Spotlight only. Omni "shadow" lights carry the
  undocumented flag 0x400 (xEdit "Unknown 10": GenLightOrangeShadow1) while the "_NS_" (non-shadow) omnis and our base
  LGT_Fire_Cauldron (3197A6: Omnidirectional, flags 0x1, 4000 lm, 8 m, falloff 2, radius falloff exponent 4, not
  adaptive) do not: supported hypothesis that our lights are non-shadow omnis, so not blocked by walls - the shadow
  question does not explain the unlit corners.
- Every vanilla light has RadiusFalloutExponent 4 (fits H1's (1 - (d / R)^4) window, supported). 3197A4
  LGT_Fire_Candle_Interior: 3000 lm, 2.5 m. Adaptive lights (UseAdaptiveLighting, the space-station / ship sets) pin
  EV100 3.5; ours (Cauldron) are not adaptive: their lumens are absolute.
- So the remaining candidate for the unlit corners: **ambient**. Skyrim's ambient lights every surface; our cells give
  Starfield a black environment cube (PluginSpike: a default sky "washed everything out" - so the cube does light the
  room, supported) and the cell's AmbientColor, whose effect in Starfield is unresolved.

## Skyrim's ambient as the cell's environment cube (2026-11-21)
- make_skyrim_interior batch writes <work>/convert/textures/skyrim/interiorambient/<cell>.dds (packed by the install):
  a cube map, R16G16B16A16_FLOAT, full mips, every face one colour = Skyrim's six directional ambient colours
  averaged, linearised, x the room's adaptation (light_scale), x ENV_AMBIENT_SCALE (38 = 1.2 x 2^5: what EV100 5 maps
  to white; a first guess, riverwood_doors -AmbientScale). PluginSpike sets the cell's environment map to it (ENV_AMBIENT
  0 in lighting.json keeps the black cube). One colour on every face until the D3D face order against Skyrim's
  X+ .. Z- is checked (Riverwood: Z+ 21 vs Z- 68, the sides 40 - 50).
- To check in game: the stairs and the dark corners lift, the lit parts stay; if nothing changes, the cube does not
  give diffuse light (then: fill lights).

## Next: measure Starfield's falloff (calibration cell, designed, not built yet)
A test cell with one light of known lumens and radius over a row of identical floor tiles at 0.5 - 8 m, and, outside
its radius, a "ladder": the same tile under small lights at 0.5 m with lumens stepping by half stops around what H1
predicts for each distance. In one screenshot from above (tfc, tm), the ladder tile that matches each row tile in
brightness gives the true falloff at that distance within half a stop, whatever the tonemapping does (matching equal
brightness needs no inverse tonemap). Repeated with falloff exponent 1 and 2. Then the converter's rule: per room,
solve each light's lumens (and an ambient fill) so ours matches Skyrim's linearised light at sample points, with one
global constant tuned once against the owner's same-spot screenshot pairs.

## Owner's screens with the ambient cube (13:17, all in the inn; same measure, vs Skyrim)
| scene | after the bake | with the cube | dark end | bright end |
|---|---|---|---|---|
| inn hall | -2.6 st | -1.7 st | -4.2 | -0.7 |
| inn side room | - | +0.4 st | -1.0 | +2.2 |
| inn bedroom | +1.1 st | +1.2 st | -0.1 | +2.1 |
| inn stairs | -4.5 st | -1.7 st | -4.8 | -0.2 |
| inn basement | -1.9 st | -0.6 st | -5.2 | +1.7 |
- Verified: the environment cube lights diffuse surfaces (the stairs +2.8 stops, the hall +0.9, the basement +1.3).
- The owner: the "bedroom" is the inn's, not Sven's (correcting the 12:58 reading). So inside one cell the small rooms
  are 1 - 2 stops over Skyrim and the hall / stairs under: no per-cell factor can fix that. Skyrim adapts to what the
  camera sees (ISHDR: the frame's own average), so its inn bedroom is darkened and its hall brightened per view.
- Vanilla image spaces all use AmbientOcclusion 7 and indirect diffuse 1 (not ours to change yet).

## Per-view exposure (2026-11-21): Starfield's auto exposure in a copy of LGT_NoLut
- sf_imagespace.patch rewrites leaf fields of a reflection blob (enum strings may change length; OBJT size follows;
  tested on a synthetic blob, checked on the owner's LGT_NoLut: only the three fields change). make_skyrim_interior
  batch --exposure auto reads LGT_NoLut's REFL from Starfield.esm, sets EXPOSURE_MODE_AUTO and ExposureMin / Max (EV100,
  default 3 .. 6.5: up to 2 stops brighter or 1.5 darker than the fixed 5), writes <work>/convert/
  imagespace_skyrim_adapt.bin; PluginSpike adds it as FO4Port_IS_SkyrimAdapt and every cell uses it. The per-room
  light scale is then 1 (skyrim_mean_light still recorded). riverwood_doors -Exposure auto (default) / fixed.
- Unresolved: Starfield's auto-exposure key (where it puts a room's average) and what its compensation curve does; the
  range limits bound it either way. Expected: inn hall / stairs up, inn bedroom / side room down, houses near today.
- Still open: the bright ends right under lights (+1.7 - 2.2 stops: inverse square near a light against Skyrim's flat
  (1 - (d/r)^2)), the falloff measurement.

## Owner's screens with auto exposure EV100 3 .. 6.5, compensation 0 (13:28; vs Skyrim; "fish on the wall" = Faendal's)
| scene | fixed + bake | auto | dark end | bright end | contrast (sd of log2 luminance) Skyrim / ours |
|---|---|---|---|---|---|
| inn hall | -1.7 | -0.5 | -2.0 | +0.6 | 1.5 / 2.6 |
| inn bedroom | +1.2 | +2.4 | +1.0 | +3.2 | 1.8 / 3.0 |
| inn stairs | -1.7 | +0.3 | -1.2 | +3.2 | 1.2 / 2.5 |
| inn basement | -0.6 | +0.7 | -1.2 | +2.7 | 1.4 / 2.9 |
| inn side room | +0.4 | +0.4 | -1.0 | +2.2 | 1.7 / 2.8 |
| Faendal's house | - | +2.5 | +1.9 | +2.8 | 1.6 / 2.0 |
- Read: every inn view moved by about the same amount (+1.2 .. +1.3 after the bake's -1.3 is taken out: +2.5 stops of
  exposure), the hall-to-bedroom gap unchanged (2.9 stops): **the auto exposure sat at its brightest limit (EV 3) in
  every view**, so no per-view adaptation happened; its key is brighter than Skyrim's.
- The compensation curve (USER chunk, a BSFloatCurve: input -3 .. 11, value -3 .. 3; LGT_NoLut has no controls, so its
  DefaultValue 0 applies; DefaultImageSpace has two controls at +0.5): sf_imagespace.patch now edits USER fields.
  Next build: compensation -3 (supported hypothesis: EV offset, negative = darker), range EV100 1 .. 8.
- Contrast: ours 2.0 - 3.0 against Skyrim's 1.2 - 1.8 in every view: hot spots under lights, darker corners (inverse
  square near a light; Starfield's AO 7). Colour: ours redder in the inn (r share 0.47 - 0.53 vs 0.35 - 0.47): the 95
  mired warm shift on lights already warm. Both next after the exposure.

## Owner's screens with compensation -3, range EV100 1 .. 8 (13:39)
| scene | comp 0, range 3 .. 6.5 | comp -3, range 1 .. 8 | change |
|---|---|---|---|
| inn hall | -0.5 | +2.2 | +2.7 |
| inn bedroom | +2.4 | +3.2 | +0.8 |
| inn stairs | +0.3 | +2.8 | +2.5 |
| inn basement | +0.7 | +3.5 | +2.8 |
| Faendal's house | +2.5 | +2.8 | +0.3 |
- Verified: compensation -3 brightened, so it is an EV100 offset (negative = lower EV = brighter), as EV100 itself.
- The views now moved by different amounts: the dark ones +2.5 - 2.8, the bright ones +0.3 - 0.8; the spread across
  views fell from 3.0 stops to 1.3 (Skyrim's per-view adaptation evens views the same way). Level: 2.9 stops over.
- Next: compensation 0, range 1 .. 8 (expected about 2.9 stops darker if the offset is linear: near Skyrim).

## Owner's screens with compensation 0, range 1 .. 8 (13:47; vs Skyrim)
| scene | comp -3 | comp 0 | dark end | bright end | contrast Skyrim / ours |
|---|---|---|---|---|---|
| inn hall | +2.2 | +2.1 | +0.9 | +2.8 | 1.5 / 2.1 |
| inn side room | - | +3.7 | +2.4 | +3.8 | 1.7 / 2.2 |
| inn bedroom | +3.2 | +2.8 | +1.6 | +3.4 | 1.8 / 2.8 |
| inn stairs | +2.8 | +2.4 | +1.4 | +3.7 | 1.2 / 1.7 |
| inn basement | +3.5 | +3.1 | +2.0 | +3.9 | 1.4 / 2.2 |
- Correction to the 13:39 reading: compensation -3 vs 0 differ by 0.3 stops at most - the curve's DefaultValue has no
  real effect (it has no controls; supported). What brightened the 13:39 build was the range: ExposureMin 3 -> 1.
- Supported hypothesis: Starfield's auto-exposure key is brighter than these rooms, so dark views sit at ExposureMin;
  brighter views partly adapt (hall-to-bedroom gap 0.7 stops now against 2.9 with the fixed exposure and per-room
  bake). ExposureMin is the level: next 4 (3 stops darker for views at the limit).
- Colour now close to Skyrim in the hall, bedroom, basement (red shares within 0.03); contrast still higher than
  Skyrim's everywhere (the falloff / hot spots near lights, next).
- One light base per Skyrim light kind now (4, was 14): with light_scale 1 the cells share bases.

## Owner's screens with ExposureMin 4, max 8 (13:56; vs Skyrim, all well framed)
| scene | EV min 3 (13:28) | EV min 4 | dark end | bright end | contrast Skyrim / ours |
|---|---|---|---|---|---|
| inn hall | -0.5 | -2.4 | -5.7 | -1.0 | 1.5 / 2.9 |
| inn bedroom | +2.4 | +0.8 | +0.1 | +1.3 | 1.8 / 2.5 |
| inn stairs | +0.3 | -2.5 | -4.8 | -0.8 | 1.2 / 2.6 |
| inn basement | +0.7 | -0.5 | -5.2 | +1.3 | 1.4 / 3.1 |
- Level: mean -1.2 stops (an ExposureMin near 3.4 would centre it). The real gap now is contrast: bright ends within
  -1 .. +1.3, dark ends 5 - 6 stops under. At the darker exposure ACES's toe crushes the shadows further (supported;
  Skyrim's Reinhard at white 1 has no toe) and the red share rises (hall 0.57 vs 0.47).
- Next: the fill (environment cube) x4: ENV_AMBIENT_SCALE / -AmbientScale 38 -> 150, ExposureMin kept at 4.

## Owner's screens with the fill x4 (AmbientScale 150, ExposureMin 4; 14:06; vs Skyrim)
| scene | overall | dark end | bright end | contrast Skyrim / ours | red share Skyrim / ours |
|---|---|---|---|---|---|
| inn hall | -0.6 | -1.0 | -0.2 | 1.5 / 1.8 | 0.47 / 0.50 |
| inn bedroom (two angles) | +1.4 .. +1.9 | +0.7 .. +1.2 | +1.8 | 1.8 - 2.2 / 2.2 | 0.45 / 0.47 |
| inn stairs | +0.7 | 0.0 | +1.8 | 1.2 / 1.6 | 0.35 / 0.36 |
| inn basement | +0.8 | +0.3 | +1.6 | 1.4 / 2.0 | 0.45 / 0.43 |
| inn side room (framing differs) | +1.8 | +1.3 | +2.3 | 1.7 / 1.9 | 0.37 / 0.44 |
- Verified: the fill closed the dark-end gap (5 - 6 stops -> within about 1) and contrast is within 0.1 - 0.6 of
  Skyrim's; colour within 0.03 red share except the side room.
- Left: small candle-lit rooms 1.5 - 2 stops over at their bright end while the big hall is at -0.2: light near a
  source too strong against far light (the falloff shape: H1 inverse square vs Skyrim's flat (1 - (d/r)^2)), the
  calibration cell's job. Defaults stand: AmbientScale 150, ExposureMin 4.
- Faendal's house, same build (owner 14:07): +1.8 overall, dark end +1.4, bright end +2.1, contrast 1.6 / 1.8, red
  share 0.43 / 0.48. The pattern across views: small rooms whose walls are 1 - 3 m from their lights (Faendal's, the
  inn bedroom, side room) +1.4 .. +1.9 everywhere in the view, the big hall -0.6. Supported: at short range our
  inverse-square lights are much stronger than Skyrim's flat (1 - (d/r)^2) curve relative to their light at 5 - 10 m,
  so the auto exposure (clamped at ExposureMin in every view, supported: views never darkened on their own) cannot even
  it out. The falloff calibration cell decides the per-light correction.

## The calibration cell (built 2026-11-21: scripts/interior/light_calib.py, riverwood_doors -LightCalib)
FO4Port_S2SLightCalib: 30 tiles of one converted Skyrim floor model (scaled to about 1.6 m), 10 m apart in a black
cell (fixed exposure LGT_NoLut EV 5, no environment light, no adaptation, template ambient only), each under its own
light (LGT_Fire_Cauldron copy, radius 8 m, white, no flicker, exact lumens via the cell JSON's calib_lumens). Rows 0 - 2:
the ladder, 2 m above, 4000 lm x 2^(k/2), k = -11 .. 6. Row 3: 4000 lm at 1, 1.5, 2, 3, 4, 6 m, falloff exponent 1
(ours); row 4: the same with exponent 2 (vanilla). analyze finds the 30 tiles in a straight-down screenshot, reads each
test tile's brightness off the ladder (equal brightness = equal light, whatever the tone curve) and prints
falloff(d) / falloff(2 m) against H1 and Skyrim. Known limits: specular highlights (light and camera both above),
the tile surface a few cm off the model origin (light heights measured from the origin).

## Calibration results (owner 2026-11-21 14:25 - 14:29; verified, three screenshots, one looking back from the north)
light_calib analyze on each (it finds the arrival tile and turns a view looking south round); falloff relative to 2 m:

| d (m) | shot 1 | shot 2 | shot 3 | model lm (1 - (d/8)^4) / (d^2 + 1.8) | Skyrim seen ((1 - (d/7.3)^2)^2.2, r 7.3) |
|---|---|---|---|---|---|
| 1 | 2.26 - 2.46 | 2.02 - 2.07 | 2.00 - 2.08 | 2.07 | 1.12 |
| 1.5 | 1.37 - 1.43 | 1.46 - 1.51 | 1.42 - 1.51 | 1.43 | 1.08 |
| 2 (self-check) | 1.03 - 1.08 | 1.02 - 1.04 | 1.04 - 1.09 | 1 | 1 |
| 3 | 0.58 - 0.62 | 0.50 - 0.53 | 0.47 - 0.49 | 0.53 | 0.73 |
| 4 | 0.32 - 0.35 | 0.28 - 0.30 | 0.27 - 0.30 | 0.31 | 0.50 |
| 6 | 0.13 | 0.10 - 0.11 | 0.11 - 0.12 | 0.105 | 0.10 |

- Starfield: E ~ lumens x (1 - (d / R)^4) / (d^2 + 1.8 m^2) (lightmodel.starfield_falloff). FalloffExponent 1 and 2 gave
  the same values (verified: rows 3 and 4 agree within the shots' spread).
- Against Skyrim's seen falloff, a Starfield light is about 2x too strong at 1 m relative to 4 m, matching the small
  rooms' +1.4 .. +1.9 stops against the hall.
- Fix (2026-11-21): per-light distance fit (lightmodel.distance_fit): lumens x g(D) / g(4 m), D = the median distance from
  the light to the room's objects in its radius, g = Skyrim's seen falloff / Starfield's. A light whose objects sit
  1.5 m away gets x0.41 (-1.3 stops); a hall light at 4 m x1. Clamped 0.25 .. 2; LIGHT_DISTANCE_FIT 0 in lighting.json
  turns it off; plugin_cell writes fit_scale / fit_distance_m per light. Expected: small rooms -1 .. -1.3 stops, the
  hall about unchanged. In game: pending.

## Distance fit in game (owner 2026-11-21 14:42, Faendal's house, same spot before / after)
- Before +1.8 stops vs Skyrim, after +1.5 (dark end +1.4 -> +1.2, bright end +2.1 -> +1.8). The fit lowered Faendal's
  lights by about 0.8 (median distances near 3 m: g(3) / g(4) = 0.83 for a 7.3 m light), and the view moved by about
  that: the exposure did not compensate, i.e. this view too sits at ExposureMin 4 (supported).
- Read across all runs: from ExposureMin 3 to 1 (13:28 -> 13:39) the bright views (Faendal, the inn bedroom) moved only
  0.3 - 0.8 stops while dark ones moved 2.5 - 2.8: the bright views were adapting, at about EV 2 - 2.6, and there sat
  about 2.5 stops over Skyrim. Starfield's auto exposure aims about 2.5 stops brighter than Skyrim's look, so with a
  minimum high enough to hold that down, every view is pinned and nothing adapts.
- The lever is the compensation curve. LGT_NoLut's curve has no controls (its DefaultValue changed nothing, verified);
  DefaultImageSpace 000167's has two (+0.5, verified). Now: our image space is a copy of DefaultImageSpace (AUTO), made to
  look like LGT_NoLut (no tone-map override, ColorLUT, bloom 4 / 4, grey tint), every curve control and the default set to
  ExposureCompensation (-2 first try; sign unresolved), range EV100 0 .. 10 so views adapt. sf_imagespace.patch edits
  LIST chunk entries ("LIST:BSFloatCurve::Control.Value").

## Auto exposure on DefaultImageSpace, compensation -2, range EV 0 .. 10 (owner 2026-11-21 14:51; vs Skyrim)
| view | before (EV min 4, LGT_NoLut) | now | dark end | bright end | contrast Skyrim / ours |
|---|---|---|---|---|---|
| inn hall | -0.6 | +2.2 | +2.5 | +1.9 | 1.5 / 1.2 |
| inn bedroom | +1.4 | +2.9 | +3.0 | +2.5 | 1.8 / 1.4 |
| Faendal's house | +1.5 | +2.4 | +2.8 | +2.2 | 1.6 / 1.3 |
- Verified: the views now adapt - their spread fell from 2.1 stops to 0.7 (the dark hall rose 2.8, Faendal 0.9).
- Level about 2.5 stops too bright. Either -2 pushed the wrong way (positive = darker) or the curve still does nothing
  and this is Starfield's own target; next build compensation +0.5 tells which (expected near Skyrim if a unit is a
  stop with positive = darker; unchanged if the curve is ignored - then Cinematic Brightness is the lever).
- Contrast now under Skyrim's (1.2 - 1.4): the fill (AmbientScale 150) is strong for adapted views; after the level.

## Compensation +0.5 (owner 14:55; vs Skyrim): the curve does nothing
| view | comp -2 | comp +0.5 | contrast Skyrim / ours |
|---|---|---|---|
| Faendal's house | +2.4 | +2.5 | 1.6 / 1.4 |
| inn hall | +2.2 | +2.1 | 1.5 / 1.2 |
| inn bedroom | +2.4 | +2.2 | 2.2 / 1.5 |
- Verified: the compensation curve has no visible effect (changes within 0.12 stops). The views adapt (spread 0.4 stops),
  2.1 - 2.5 over Skyrim: Starfield's own target. Next: Cinematic Brightness 0.25 (-2 stops if it scales linear light;
  sf_imagespace patches it; riverwood_doors -ExposureBrightness) and the fill 150 -> 75 (contrast under Skyrim's).

## Cinematic brightness 0.25, fill 75 (owner 16:12; vs the owner's Skyrim shots of the same spots)
| view | overall | dark end | bright end | contrast Skyrim / ours | red share Skyrim / ours |
|---|---|---|---|---|---|
| inn hall | -0.03 | +0.14 | -0.30 | 1.44 / 1.20 | 0.46 / 0.43 |
| inn bedroom (Skyrim from the doorway, a dark post in view) | +0.62 | +0.85 | +0.16 | 1.70 / 1.48 | 0.44 / 0.44 |
- Verified: Cinematic Brightness works as the level; with the auto exposure adapting per view the inn hall now matches
  Skyrim's level. These are the defaults (ExposureBrightness 0.25, AmbientScale 75, auto EV 0 .. 10).
- Left: contrast 0.2 - 0.25 under Skyrim's, the hall a little less warm, and the hot spots next to lights near walls
  (the near-field: next, the area-light test in the calibration cell).

## "Devoid of color and contrast" (owner 16:14): Brightness acts after the tone map
Measured (display values, middle of the frame): our brightest pixels stop at 0.48 (99.9th percentile; Skyrim 0.99), the
darkest sit higher (1st percentile 0.03 - 0.04 vs 0.016 - 0.027), the most saturated parts duller (90th percentile
saturation 0.39 - 0.47 vs 0.56 - 0.61). Verified reading: Cinematic Brightness scales the tone-mapped image, so 0.25
turns white into grey. Next: Brightness 1.0, the level from the auto exposure's metering instead (IgnoredDarksPercentile
85, IgnoredBrightsPercentile 5: it meters the 85 - 95 % band, about 2 stops above the middle in these scenes, so it
exposes about 2 stops darker before the tone map; vanilla 20 / 20). Supported hypothesis until the owner's screens.

## "Colors overall are different" (owner 16:17): Skyrim's final grade carried over
- Skyrim's interiors end with their image space's cinematic grade; Riverwood's FarmInteriorIS (verified, the audit):
  saturation 1.05, contrast 1.2, brightness 1.15, tint 5 % of (0.63, 0.39, 0.04) orange. We carried none of it, and our
  background light is Skyrim's ambient colour (45, 48, 48: cool grey), which Skyrim's orange tint warms.
- Starfield's image spaces (verified, 15 read): saturation / contrast / brightness 1 = neutral, tint w = amount (0 in
  all but LGT_LUT_Int_StarbornTemple, 0.26). make_skyrim_interior.grading_changes copies saturation, contrast and the
  tint (colour xyz, amount w) of the batch's most used Skyrim image space into our image space; not the brightness
  (after the tone map in Starfield). --no-skyrim-grading leaves it out. One image space for the batch for now; cells with
  other Skyrim image spaces (caves, castles) will want their own copies (open).
- Owner, 16:28: the grade is a filter on everything inside (a character's red hair changes walking in), not lighting.
  Decision: no screen filter by default (--skyrim-grading opts in). Interiors should share the exterior's colour
  pipeline (tone map, LUT, cinematic) and differ only in exposure; warmth comes from the lights' own colours (open:
  base our image space on the exterior's).

## Hot spots right at a light: light size (open, 2026-11-21)
- Owner: the wall behind a candle stand, the map under the chandelier: far too bright right at the light, the rest of
  the room right. Supported hypothesis: the shape of the falloff, not the level. Skyrim (1 - (d/r)^2) is nearly flat near
  a light (1 m vs 4 m, r 6 m: about 1.7x); Starfield's measured lm / (d^2 + 1.8 m^2) gives 6.4x. No single scale fixes
  both distances, and the distance fit (relative to 4 m) only moves the level.
- Test: the calibration cell's exponent-2 row (the exponent had no effect) became two rows of sphere lights (FLAD
  AreaLight, Type Sphere, radius 0.5 and 1.5 m; units supported hypothesis: metres). If a size flattens the curve near
  the light, the converter sizes each light from Skyrim's data by rule; if not (unresolved), the alternatives are a
  near-field cap by splitting a light, or moving its origin.
- Exposure is unchanged by owner's choice ("leave it like this for now", 16:53).

## Darker defaults (owner 17:18: "darken it a bit"; the earlier build "felt more real")
- Measured from the owner's hall shots (display luminance, percentiles 1 / 50): the earlier build 0.006 / 0.112, the
  current 0.062 / 0.224: shadows lifted about 10x (the ambient cube), mid-tones about one display step brighter.
- Defaults now: environment ambient 35 (was 75; lightmodel.ENV_AMBIENT_SCALE and -AmbientScale), metering 90 .. 97 %
  (was 85 .. 95; about 0.4 stops darker on the owner's shots). Rollback: -AmbientScale 75 -MeterDarks 85 -MeterBrights 5.

## "Darken the lights in general" (owner 17:25)
- Measured (display luminance, percentiles 1 / 50): hall 0.039 / 0.193 with the 17:18 defaults (was 0.062 / 0.224);
  the small rooms 0.022 / 0.225 and 0.003 / 0.212: still brighter than the build the owner found real (0.006 / 0.112).
- Dimming the lights does not darken a view the auto exposure adapts (it brightens back), so the lever is the picture:
  Cinematic Brightness (after the tone map, verified) default 0.75 (about -0.4 stops, whites at about 0.88; 0.25 was too
  much: whites at 0.48, "devoid of color and contrast"). -ExposureBrightness 1 restores.
- Owner 17:26: the picture changes at once on walking into a darker or lighter area. That is ours: the auto exposure
  (range EV 0 .. 10) on DefaultImageSpace's adaptation speed 2 both ways (Starfield's own interiors use a fixed
  exposure and never adapt). AdaptSpeedUp / Down now 0.5 (-AdaptSpeed; unit unresolved, supported: lower = slower).
  If the size of the change is the problem rather than its speed, the range narrows instead (-ExposureMin / -Max).

## Readings not recorded above (2026-11-21, owner's screenshots; display luminance unless said)
- 16:26, the hallway down from the inn: one step forward changed the picture a lot. Metered as the build did (85 .. 95 %
  band, geometric mean of linearised luminance) the two shots differ by 1.83 stops: the band is a tenth of the screen, so
  a lit doorway or wall edge moving into it swings the exposure. Wider bands swung these two shots more (70 / 2: 2.1,
  60 / 2: 2.6, 50 / 2: 6.4, vanilla 20 / 20: 5.8 stops): widening the metering is not the cure. Proposed, not built:
  limit the range (-ExposureMin / -Max) around a level worked out per room from Skyrim's brightness, with one image space
  per room (also needed for caves / castles with other Skyrim image spaces).
- 16:43, estimated darkening of each metering band against 85 / 5 on five views (hall, Faendal's, map room, hallway x2),
  from the screenshots (tone-mapped, so a lower bound): 87 / 5 +0.09 .. 0.12 stops, 85 / 3 +0.13 .. 0.16, 88 / 4 +0.20 ..
  0.27, 90 / 5 +0.23 .. 0.33, 88 / 3 +0.27 .. 0.36, 90 / 3 +0.39 .. 0.52, 92 / 3 +0.51 .. 0.68; even across views.
- 16:47, inn hall, "ours looks better but slightly washed out" against an earlier build the owner preferred (percentiles
  1 / 5 / 50 / 95): earlier 0.006 / 0.021 / 0.112 / 0.327, saturation 0.38, red / blue 1.65; that build 0.058 / 0.079 /
  0.209 / 0.451, saturation 0.26, red / blue 1.45. The 16:26 build with Skyrim's grade: 0.000 / 0.000 / 0.134 / 0.425,
  saturation 0.48. Reading (supported hypothesis): a level change scales everything, so lifted blacks and lost
  saturation point at an added grey light, the environment cube of Skyrim's cool ambient (45, 48, 48) at 75; that is
  also the likelier cause of the 16:12 "devoid of color" than the missing grade. Hence ambient 35 (17:18).
- 17:25, same hall after ambient 35 / metering 90 / 3: 0.039 / 0.059 / 0.193 / 0.435; bedroom 0.022 / 0.045 / 0.225 /
  0.43, side room 0.003 / 0.015 / 0.212 / 0.43: blacks back down, mid-tones still near 0.2 against the preferred 0.11.
- Owner's verdicts in order: 16:19 colours better with the grade, then 16:28 no screen filter (characters change colour
  inside); 16:43 "everything a tiny bit too light"; 16:53 "leave it like this for now" except the bright wall at the
  light; 17:18 darker please, the earlier build "felt more real"; 17:25 "darken the lights in general"; 17:26 the
  exposure jumps at every change of view; 17:49 lighting paused ("tired of doing lighting rn").

## Open (where lighting stands, 2026-11-21 evening)
1. In game: Brightness 0.75 and AdaptSpeed 0.5 (the 17:25 / 17:34 defaults), against the preferred older hall shot.
2. The calibration cell's sphere rows (test_a0.5, test_a1.5): a top-down screenshot + light_calib.py analyze, for the
   hot spots at walls / tables right at a light (falloff shape near a light, not level).
3. The exposure range per room from Skyrim's brightness (the hallway jump), one image space per room.
4. Our image space based on the exterior's (same tone map / LUT inside and out, only exposure differs).
5. The remaining warmth / saturation gap, from light colours and the ambient's share, not a screen filter.

## Matched lumens (2026-11-29, owner on Whiterun's interiors: "so much of it looks like spotlights on places")
- Whiterun's lights (verified, its batch's cell JSON): median radius 2.9 m (Riverwood's typical 7.3 m), fade 1.5, and
  distance_fit at its 2x limit in most rooms. The rule before gave every light under 8 m at least the template's lumens
  (x power x max(fade, 1)), and distance_fit referenced a light under 4.4 m to 0.9 R, where Skyrim's seen light is
  nearly zero and Starfield's (window (1 - (d/R)^4)) is not: so small lights got the 2x boost. The median light came out
  6x (2.5 stops) the reference light where Skyrim has it at 0.53x: bright discs on the wall beside every small light.
- Rule now (lightmodel.match_scale, PluginSpike LIGHT_RULE "match", the default): lumens = template x LIGHT_POWER x
  [Skyrim seen (fade x (1 - (d/r)^2))^2.2 / the same for the reference] x [Starfield's measured falloff at the reference
  / at d], d = where the light lands (the median distance to the room's objects in its radius, 0.3 m .. 0.9 r; half
  the radius when none), reference 8 m, fade 1, 4 m (keeps its old lumens), within 1/64 .. 64. Fade below 1 and the
  reference's XLIG fade offset now count. LIGHT_RULE "area" in lighting.json: the rule before. light_audit uses the same.
- Correction the same day (first build, verified from its cell JSON): Whiterun's fade-3 fill lights (11 - 12 m) came
  out 13 - 23x the reference (152,000 lm), because fade 3 near the light raised to 2.2 is 11x; and one Underforge light
  carries an XLIG fade offset of +12.26 (fade 13). Now the seen light is x^2.2 up to x = 1 and linear above (supported
  hypothesis: gamma is a display curve on 0 .. 1), and the effective fade is held at MATCH_FADE_MAX 3 (Whiterun's highest
  base fade): the fill lights at 6.5 - 15x (Amren's 54,000 lm, about the old rule's 59,000), the median small light
  0.48x, the Underforge light 1.35x.
- Expected (supported hypothesis): no bright discs at small lights; rooms lit mostly by small lights darker before the
  auto exposure, the ambient cube's share larger. Not changed: the disc's edge (Starfield's window is sharper than
  Skyrim's near the radius; RadiusFalloutExponent 4 on every vanilla light and DisableDistanceAttenuation are the
  unmeasured controls, a calibration-cell row each when needed), the auto exposure (range EV 0 .. 10).

## Room fills become ambient (2026-11-29, owner after the matched lumens: "it doesnt rlly look like a lit room, rather that theres a spotlight and few spots emitting light", Warmaiden's)
- The owner's screenshot (verified, its pixels linearised): median 0.0096, p97 0.127; the patch on the wall behind the
  ladder 0.096 against the left wall 0.0049 (4.3 stops). That patch is Warmaiden's WRWindowFill (2.9 m, fade 1.5,
  205,218,217) 0.1 m from the ladder, 2 m up; the house's own light, its hearth (WRFireLightNS 11 m fade 3 and
  WRFireLightShadow01 11 m fade 2), is 10 - 12 m away.
- Every Whiterun house is lit by such a hearth light: 11 m, fade 1.5 - 3, reaching 60 - 100 % of the house's objects
  (verified, the batch's exports; the halls' 7 - 12 m lights reach 2 - 40 %). Skyrim's light is nearly flat over its
  radius; a Starfield light is inverse-square (measured). The model (light_audit, whole-room measure below): 317 of the
  batch's 400 points that sit 1.3+ stops over their room's median are within about 2 m of such a light.
- Rule (lightmodel.fill_split, skyriminterior.plugin_cell): a light of 6 m or more that reaches 60 % of the room's
  objects (and at least 8 of them) splits, exactly in Skyrim's gamma-space model, into an even part, fade (1 - (F/r)^2) at F = the 90 % distance
  of the objects inside it, x 0.5 (mean N.L, supported hypothesis), which goes into the cell's environment cube at 150
  per linear unit; and a smaller light of radius F and fade fade (F/r)^2, its lumens matched at the 25 % distance of the
  objects inside it. Switched (initially disabled) and off-by-default lights stay as they are.
- Why 150 for the even part (not the cell ambient's 35): 150 is the scale whose owner's screen pairs (14:06 above) put
  the dark ends within about 1 stop of Skyrim and the contrast within 0.1 - 0.6 (verified). The physical estimate (lumens
  physical, a uniform cube giving E = pi L) is 20.1 per unit, 7.5x less: unresolved why (ambient occlusion, units). The
  cell's own ambient keeps 35 (the owner's darker taste).
- light_audit "whole room" (new): point lights + the cube (lightmodel.env_illuminance, the cube's effect scaled by what
  150 measured), against Skyrim's whole light, both linear, summed over a surface facing up and four facing sideways; the
  dark end (p10) and bright end (p90) of ours / Skyrim's against the room's median, in stops. Variants run (far /
  match quantile): 0.75 / 0.5, 0.75 / 0.25, 0.9 / 0.25 (best), 0.9 / 0.1, 0.6 / 0.1.
- Before / after on the 14 Whiterun houses with a fill (medians): bright end +1.69 -> +1.08 stops, spread 2.50 -> 1.78,
  dark end -0.69 -> -0.72; the 12 other rooms unchanged (spread 1.72). Per house (spread): Ysolda's 2.4 -> 0.7, Olava's
  2.9 -> 0.8, Battle-Born 2.7 -> 1.3, Breezehome 2.4 -> 1.7, Uthgerd's 2.6 -> 1.7, Severio's 2.8 -> 1.9, Warmaiden's
  2.9 -> 2.6 (its window fills stay); worse: Belethor's 2.4 -> 3.2, the Drunken Huntsman 2.1 -> 2.8. A model, not the
  game: in game pending (the same spot in Warmaiden's, and Breezehome).
- Not changed: the window fills' near-wall patch (a 2.9 m light 0.3 m from a wall: about 0.8 stops over Skyrim
  relative to where it lands), the auto exposure (metering the brightest 3 - 10 % of the screen keeps any such patch near
  the top of the picture and the rest under it), the cell's ambient 35.

## Correction: a light reference's XRDS is an offset to its base's radius (2026-11-29)
- Owner after the room fills (Warmaiden's): "the room overall is lit better. But theres still that white, spotlight
  looking light ... and the hearth is also like this bright centred light as opposed to how a hearth lights in skyrim".
- Looking at Warmaiden's lights: its hearth WRFireLightNS carries XRDS -578.6, WRFireLightShadow01 -397.5, a candle
  -12.79. No radius is negative. Survey of Skyrim.esm (every interior REFR whose base is a LIGH, 2 s): 9,717 carry
  XRDS, 2,474 of them negative, and base radius + XRDS is above 0 in all of them; per base the values centre near 0
  (base 256: -203 .. median +123; base 512: -427.5 .. median -156; base 128: -57 .. median +49), not on the base
  radius. **Supported hypothesis (strong): XRDS is added to the base's radius.** UESP and xEdit name the field
  "Radius"; the CK's own meaning is unresolved. (One value, 3,736,737, is junk.)
- What the build did until now (skyriminterior, since 2026-10-15): XRDS >= 64 units replaced the radius, smaller
  values were ignored (the Sleeping Giant's "pinpricks" were small offsets read as radii). So Whiterun's hearths came
  out 11 m where Skyrim draws them 2.7 - 9.8 m, and every light with an XRDS had the wrong radius. Now
  radius = max(20, base + XRDS) (the CK's minimum), "base_radius" and "ref_radius" kept in the export.
- What this corrects above: the room-fill numbers (the 11 m hearths reaching 60 - 100 % of their houses) were measured
  on the wrong radii. With the corrected radii only 5 Whiterun rooms have a fill (Arcadia's, the Drunken Huntsman,
  Heimskr's, the temple, Ysolda's); the model (whole-room measure) gives the houses' spread 2.06 stops median (21 rooms
  without a fill) and 1.44 (the 5 with), the fill split changing them by 0 .. 0.9. Riverwood's rules (eye adaptation
  reference, ambient scale 150 against the owner's screens, the distance fit) were tuned on Riverwood's radii as read
  then; FO4Port.esm is unchanged until it is rebuilt, and those tunings need re-checking then.
- Not changed: lights right against a surface (Warmaiden's window fill 3 cm from one, its hearth 14 cm inside the
  fireplace, measured on the cell's collision): a light that close puts a tight disc on the surface (half-brightness
  radius 0.06 m at 3 cm, 1 m at 1 m away, the measured falloff with a wall's N.L). Moving such lights into open space
  from the cell's collision (loads in 0.2 s per cell) is the next step if discs remain.

## Room ambient back to the measured 75 (2026-11-29, owner on Warmaiden's with the corrected radii: "look at this white light in the room")
- The owner's screenshot (linearised): room median 0.0075 (0.0096 in the first Whiterun shot), the window light's patch
  0.042 (0.096 before), neutral (red / blue 1.10) in a warm room (1.52). With Skyrim's radii Warmaiden's hearths reach
  too little of the house to be fills, so its ambient went back to the cell's own (cube 1.4) and the room darkened
  around the window light.
- The cell's ambient scale: 75 is what matched the owner's Skyrim shots with the views adapting (16:12 above,
  verified); 35 (17:18) was the owner's "darken it a bit", given while the lights' radii were misread. Now 75 again
  (lightmodel.ENV_AMBIENT_SCALE, riverwood_doors -AmbientScale; -AmbientScale 35 keeps the darker taste). The room
  fills' even part and the audit's model of the cube use the same measured 75 (lightmodel.ENV_MATCHED_SCALE; it was 150,
  the pinned-exposure match).
- The audit's whole-room measure, all Whiterun rooms (medians): ambient 35 -> 75: dark end -0.99 -> -0.46 stops, bright
  end +0.86 -> +0.78, spread 1.94 -> 1.31; Warmaiden's 1.51 -> 1.33 (150 would give 1.02 / 1.08: past the 16:12 match).
- Not changed: the window light itself (Skyrim's colour 205,218,217, fade 1.5; its patch is in Skyrim too by the model,
  +0.9 stops at most against the room), the auto exposure's metering of the brightest 3 - 10 % of the screen. A Skyrim
  screenshot of the same spot is what would tell the rest.

## Owner's same-spot pair in Warmaiden's, Skyrim vs ours (2026-11-29; ours: Skyrim's radii, ambient 35)
Linearised, each region against its own image's median (Skyrim 0.0232, ours 0.0102: ours -1.18 stops overall):

| region | Skyrim | ours | red / blue Skyrim / ours |
|---|---|---|---|
| wall by the windows (left of the ladder) | +1.67 | +2.82 | 1.80 / 1.05 |
| window glass | +1.86 | +0.57 | 2.25 / 0.97 |
| wall behind the counter | +2.47 | +1.47 | 2.26 / 1.84 |
| under-loft ceiling | -0.30 | +0.76 | 2.29 / 2.04 |
| floor in front | +0.37 | -1.29 | 1.94 / 1.69 |
| dark corner (middle) | -0.14 | -2.65 | 1.49 / 1.57 |
| rug | +2.27 | +2.97 | 2.35 / 2.11 |

- Verified (the pair): Skyrim's room is even (most regions within -0.3 .. +0.4 of its median, lit walls +1.7 .. +2.5);
  ours spans -2.65 .. +2.97. The darks are 1.7 - 2.5 stops too dark: the ambient. Now ENV_AMBIENT_SCALE 150 (the dark
  corner, lit by the ambient alone, needs 4 - 6x at 35; 75 was built but not shown).
- Verified: Skyrim's window glass glows (+1.86, warm-looking at the frame); ours is dark. The glass shape
  (WRIntWallStr01WinB.nif shape 3, WRWindows01.dds) is a lit shader with Own_Emit (SLSF1 A2400380, emissive colour
  0.882, 1, 1 x 1.5) and an environment map; the converter translates no emission on lit shaders yet (fires and water
  only). Next: emissive on Own_Emit lit shapes.
- The window light's wall is neutral in ours (red / blue 1.05) where Skyrim's is warm (1.80) and the other walls are
  1.84 - 2.26 in both: our window light (205,218,217 -> 4194 K) dominates its wall more than Skyrim's does (+2.82 vs
  +1.67). Expected to ease with the ambient; the colour temperature rule is next if it does not.
- Skyrim's whole picture is a little warmer (walls red / blue 2.2 vs 1.85).

## Window lights: warmer and without the hard rim (2026-11-29, owner after ambient 150: "its better ... that white light near the stairs is still not the right color and has more of an obvious circular shape ... so white and obviously doesnt fit a warm firelight room")
- The light is WRWindowFill (205,218,217, fade 1.5, 3.4 - 5.3 m with the XRDS offset). PluginSpike gives each light
  McCamy's temperature of its colour plus LIGHT_MIRED_SHIFT: 6994 K + 95 mired = 4194 K. The 2026-11-16 note: Starfield
  shows ~3600 K as white, so 4194 K is cold beside the hearths (2573 K).
- From the same-spot pair (red / blue, linearised): window-lit wall 1.05 ours vs 1.80 Skyrim, hearth-lit walls 1.85 vs
  2.26. Interpolating ours in mired (supported hypothesis: log(red / blue) about linear in mired over 238 - 389): +70
  mired on both puts the window wall near 1.36 and the hearth walls near 2.4. LIGHT_MIRED_SHIFT 95 -> 165 (window light
  3247 K, hearth 2178 K; make_skyrim_interior.INTERIOR_LIGHTING, an old stored 95 is updated).
- The rim: Starfield's radius window (1 - (d/R)^4) (fitted on the calibration cell, every vanilla light carries
  RadiusFalloutExponent 4) keeps 59 % of the light at 0.8 R and drops to 0 by R: a visible circle. Skyrim's seen light
  ((1 - (d/r)^2)^2.2) is at 10 % there. Now RadiusFalloutExponent 2 on our lights (LIGHT_RADIUS_EXPONENT, PluginSpike;
  lightmodel.SF_RADIUS_EXPONENT, so the lumens rule uses the same window): 36 % at 0.8 R, the rim much softer.
  **Supported hypothesis** that the field is that exponent (the name, and 4 matching the fitted window); unmeasured in
  game: the owner's next view of the window light shows it. Lumens: the median small light 0.475 -> 0.482 of the
  reference, the 11 m fade-3 light 6.81 -> 6.62.
- Not done: lights 3 cm from a wall (the window light by the ladder) still put their peak on that wall; moving such
  lights off their surface from the cell's collision is the next step if the circle stays.

## Correction: PbrLightTemperatureK does nothing visible on our lights; the warmth goes into the colour (2026-11-29)
- Owner after the 165-mired build: the window light "still looks white and fluorescent and circular". Same spot, same
  ambient (150), window light 4194 K -> 3242 K (verified in the build log): the lit wall's red / blue 1.07 -> 1.09, its
  colour mix unchanged (0.94, 1, 0.87, green highest); the hearth-lit wall 1.82 -> 1.77 at 2573 -> 2181 K. **Verified
  (two screenshots): the temperature field has no visible effect; the light's Color is what Starfield uses.** So the
  "warm" rule (LIGHT_MIRED_SHIFT, 2026-11-16) never did anything; its 2026-11-16 reading ("near-white at their own
  temperature") was the colour itself. The fluorescent look is Skyrim's 205,218,217 (green-cyan white).
- Now LIGHT_COLOUR_GEL_MIRED 30 (lighting.json, PluginSpike.ColourGel): the colour x a fixed warming gel, the ratio of
  a black body 30 mired warmer than 6500 K to 6500 K (Helland's fit, linear sRGB), normalised to red: x (1, 0.849,
  0.751), red / blue x1.33, the green no longer above the red (window light 205,218,217 -> about 205,201,190). Chosen so
  the window-lit wall goes 1.09 -> about 1.45 (Skyrim's ratio of that wall to its hearth-lit walls, 0.80, on ours) and
  the hearth-lit walls 1.77 -> about 2.3 (Skyrim 2.26). LIGHT_MIRED_SHIFT stays written (no effect).

## Lights moved off their surfaces (2026-11-29, the same view: "circular")
- Warmaiden's window light is 3 cm from the cell's collision, its fireplace light 14 cm (verified, rays against the
  collision). A light that close puts a tight bright disc on the surface: half the centre's brightness 6 cm out at 3 cm
  away, 1 m out at 1 m away (the measured falloff with a wall's N.L).
- Now (lightmodel.clear_of_surfaces, skyriminterior.collision_geometry, make_skyrim_interior batch; --keep-light-positions
  turns it off): a light of 2.5 m or more closer than 0.35 x its radius (at most 1 m) to the cell's Skyrim collision moves
  toward open space (64 rays; the ray directions weighted by how far each runs) until it is that far, at most 1.5 m and
  never past half way to what is ahead; a move that does not improve the clearance is undone. The cell JSON keeps
  "skyrim_pos", "moved_m", "clearance_m". Before the lumens are fitted, so they are fitted where the light now is.
- Whiterun: 115 lights moved over 26 cells; Warmaiden's window light 0.99 m (clearance 0.03 -> 1.11 m), its fireplace
  light 1.5 m (0.14 -> 0.87 m); Breezehome's hearth 0.84 m.
- Cost (measured, same 26 cells): +92 s per batch (Dragonsreach alone 11 s, 51,000 collision triangles), the ray casts in
  numpy; a bounding-box cull per ray would cut it if it matters.

## Flat lights: DisableDistanceAttenuation, window exponent 1 (2026-11-29, owner on Warmaiden's / the Bannered Mare / a hearth with a spit: "the whites are just too concentrated ... so bright right on the food ... right on the logs ... the room itself still isnt fully lit, very bright at the light spots and not so much in corners, and the exposure adjusting is making it hard to know what the lighting actually is")
- Starfield's LIGH flags (Mutagen Light.Flag, verified by reflection on Mutagen.Bethesda.Starfield 0.48.1):
  OffByDefault 32, DisableSpecular 64, **DisableDistanceAttenuation 128**, IsDirectSpotlight 256, UsePbrValue 512,
  FocusSpotlightBeam 1024, ExternallyControlled 8192. **Correction (2026-12-02, measured):** in game 64 is the one that
  drops the inverse square and 128 cuts a spot's pool to a disc; see "Flag 64 drops the inverse square". Starfield.esm (SfInspect lightstats): 33 lights carry 128, mostly
  with 64: the sun stand-in spotlights (LGT_Exterior_Sun_S_15k / _002 / _ExternalEmiitance), direct spots
  (LGT_Generic_DSpot_DS_01K_DirectSpot), gobo samples. Supported hypothesis: it removes the inverse square (the sun does
  not fall off), leaving the radius window.
- Skyrim's light is that: colour x fade x (1 - (d/r)^2), no inverse square. Our lights now carry the flag
  (LIGHT_DISTANCE_ATTENUATION off) and RadiusFalloutExponent 1 (LIGHT_RADIUS_EXPONENT 1): with no inverse square the
  window is the whole shape, and 1 is the exponent closest to Skyrim's seen (1 - (d/r)^2)^2.2 (0.50 vs 0.53 at half the
  radius, 0.20 vs 0.105 at 0.8; exponent 2 gives 0.75 / 0.36).
- Near a source (a hearth light, 5.6 m): light at 0.3 m against 3 m was 8x with the inverse square (3 stops), now 2x;
  Skyrim's 1.4x (fade 2, linear above 1). The audit's whole-room measure barely moves (spread 1.34 -> 1.27 stops at
  ambient 150; it samples object tops, not the surfaces at a light).
- Lumens: unresolved what the flag puts in place of 1 / (d^2 + 1.8); lightmodel.SF_FLAT_D2 assumes the near-field value
  1.8 m^2, and match_scale holds the reference light's measured illuminance (8 m, 4 m away, with attenuation), so a flat
  light gets the lumens that light its landing distance as the measured model said (the reference: x0.10). If flat
  lights come out uniformly too bright or dark against the ambient, LIGHT_POWER is the one knob.
- Exposure: AdaptSpeed 0.5 -> 0.1 (riverwood_doors -AdaptSpeed; lower = slower, supported), so walking up to a light
  does not re-expose the room at once; with the hot spots gone the metering (the brightest 3 - 10 %) has less to chase.
  A fixed exposure per room is the next step if it still pumps.
- distance_fit (LIGHT_RULE "area", the old rule) keeps the measured model (inverse square, exponent 4).

## Exposure pinned at EV 4 (2026-11-30, owner on the Drunken Huntsman, ours vs Skyrim: "the exposure reaction addition is doing a lot of the work and causing everything to look washed out, lets try without it")
- Measured on the pair (linearised sRGB, the Skyrim part of the frame, x < 1500, y < 840): medians about equal (ours
  0.023, Skyrim 0.026), but Skyrim's brights reach far higher (p99 0.48 vs 0.21) and are warmer (red / blue 2.94 vs
  1.87); the floor by the hearth p90 0.24 vs 0.036 (red / blue 5.0 vs 1.9). The level matches; the contrast and warm
  pools do not - Skyrim's come from the burning hearth.
- **Our hearth has no fire** (verified, WhiterunDrunkenHuntsman): the export holds FXfireWithEmbersLight x2 and
  FXfireWithEmbersLogs01 (MovableStatic, meshes\Effects\...), and exterior.classify skips every model under Effects\
  ("effect mesh"), so Whiterun's open hearths have only their light, logs and spit. Riverwood's hearths are
  FireplaceWood01Burning (converted with its flame cards). Next: let the fire effect meshes through.
- The exposure: riverwood_doors -ExposureMin 4 -ExposureMax 4 (the defaults now): every view at EV100 4, the level
  that matched Skyrim with ambient 150 at 14:06 (supported hypothesis: auto exposure held at its minimum is a fixed
  exposure; the views then did not adapt). Brightness 0.75, metering and adapt speed unchanged (no effect when pinned).
  One knob: higher = darker.

## Ambient 150 -> 75 (2026-11-30, owner on Whiterun with flat lights and EV 4: "ig its better but it almost still looks like everything has a biege filter on it compared to actually being lit by warm light")
- Measured on the owner's shot (linearised sRGB, region means): red / blue 1.94 on the far left wall, 1.79 on the lit
  back wall, 2.03 on the right wall, 1.81 on the rug - one hue lit and unlit (the even ambient, Skyrim's (57, 53, 49),
  carries it). On Skyrim's Drunken Huntsman shot the shadowed roof is 2.57 and the floor by the fire 4.97.
- Skyrim's Whiterun image space WhiteRunIntIS (036ED2, 21 of the 26 cells; verified, IMGS CNAM / TNAM): saturation 0.95,
  brightness 0.95, contrast 1.22, no tint. The warmth is the lights' and the fire's, and the contrast separates lit from
  unlit; no screen filter is needed (the 2026-11-21 decision stands).
- The 150 (2026-11-29) made up for corners the inverse-square lights did not reach; the flat lights reach them, so the
  ambient goes back to 75 (the 2026-11-21 16:12 match): about a stop off where only the ambient lights, little where a
  light does. riverwood_doors -AmbientScale 150 restores. The missing hearth fires (above) are the other half.

## Survey: every Starfield light against Whiterun's Skyrim lights (2026-11-30, owner: "have we looked at all of starfields lights to see hue, color, spread etc and which best match to skyrim??")
Source: `SfInspect lightdump <out.tsv>` (new): all 1575 LIGH of Starfield.esm, 56 fields by reflection, plus how often
interior cells place each (temporary + persistent placed objects). Skyrim side: the Whiterun batch's exports (24 light
bases, 337 references). Verified unless labelled.
- **How Starfield lights its interiors** (placements in interior cells): ShadowSpotlight 52,637 - FOV 150 (34k) or 120
  (13k), radius 8 m (48k), 8000 / 15000 lm most used; Omnidirectional 20,405 - small radii (2 m 6k, 5 m 4k, 3 m 3k);
  NonShadowSpotlight 6,620. Rooms are lit by wide shadow-casting spots; omnis are local glows. No vanilla omni is a plain
  shadow caster (the "Shadow" omnis GenLightShadow1 etc. carry flags 1 like any other; GenLightOrangeShadow1 1025).
  Ours: every light a non-shadow omni (a LGT_Fire_Cauldron copy) - light passes through furniture, pillars and walls
  and nothing is shaded: the even look.
- **Skyrim's Whiterun lights** (LIGH DATA flags, xEdit TES5 bit names, supported): shadow casters (Omni Shadow 0x1000)
  are the hearths WRFireLightShadow01 x17 (216, 170, 101, flicker), WRCandlePulseShadow x13 (pulse),
  WRChandlierFlickerShadow x12, DefaultTorch01_Fast x4, WRUderforgeOmniBrightShadow x3, WRTempleofKLightShadow x2,
  DefaultSunlight01Omni x3 - about 2 per room. Non-shadow: candles WRCandleFlickerNS x107 (254, 234, 152, flicker),
  window fills WRWindowFill x90 (205, 218, 217) and Warm x14, bounces x11, torches NS x15, WRInteriorLightYellow x6.
- **Colour**: Starfield's interior palette (by use): Warm_001 (250, 251, 230), _002 (250, 233, 207), _003
  (254, 233, 169), _006 (251, 203, 132), _007 (255, 223, 128), _011 (242, 197, 91), _008 / _012 (235, 170, 18).
  Skyrim's sit inside it: Yellow / bounce ~ _002, candles ~ _003 / _007, the hearth ~ _006. Starfield's fire lights
  are much deeper: LGT_Fire_* (254, 98, 22) at 1900 K, LGT_MemorialFire (198, 64, 19). Vanilla colours with a
  temperature follow Helland's black-body fit in sRGB exactly (3000 K = (255, 177, 109), 2700 K = (255, 166, 87)), so
  Color is authored as display sRGB.
- **Temperature**: PbrLightTemperatureK holds 5200 (508), a float-bit pattern 0x41200000 = 10.0 read as an integer
  (930: unset), a few real values (1900 fires, 2600 - 3500 warm spots). UsePbrValue (512) is on 186 lights, 150 of
  them with Color white (255, 255, 255): supported hypothesis that the temperature colours a light only with
  UsePbrValue, which our lights lack - why 2026-11-29's temperatures showed nothing.
- **Flicker**: FlickerEffect Flicker 9 / Pulse 5 / None 1561; the fire lights flicker through an EffectSequence
  component (period 1 s, amplitude 1.33). Ours already carry Skyrim's flicker (LIGHT_FLICKER subtle).
- **Matches** (to test in game): Skyrim's shadow lights -> a ShadowSpotlight, FOV 150, aimed away from the surface it
  hangs on or sits over (Starfield's room lights: down from ceilings); everything else stays a non-shadow omni. The
  colour stays Skyrim's (inside Starfield's own warm palette). Open: where a floor-level hearth's shadow spot aims;
  Starfield's limit on shadow lights in view.

## Open fires converted (2026-11-30, owner on Dragonsreach: "the lighting just isnt at all right, we need a way to make it look like ksyrims, not with filters, exposure etc. with ligthing")
- exterior.FIRE_EFFECT_MODEL_RE lets effects\FXfireWithEmbers* through the effect-mesh skip, and skyrimfire.FIRE_EFFECT
  takes their coal beds (FXembers) and logs (FXwoodBurning) as flames too. Build 21:33 (verified, manifest): all five
  fire models converted (FXfireWithEmbers01 11 shapes, _lite 3, 02 10, 03 2, Logs01 8), 77 references placed in 17
  cells (Dragonsreach 18). Not seen in game.

## Audit: how Starfield lights its own warm interiors (2026-12-01, owner: "can we audit starfield cells for lighting, like akila, the lodge especially, other places that might have warm lighting")
Source: `SfInspect cellaudit <out dir> <cell>...` (new): the cell's lighting fields, its lighting template, every placed
light with pack-ins expanded (three levels, transforms applied), the per-reference light overrides, and the other
non-static bases. Floor area = 2 x 2 m tiles that hold any placed object (multi-storey rooms count once). Verified
(Starfield.esm, read with Mutagen) unless labelled.

| room | lights | per 100 m2 | shadow spots | aim down / side / up (spots) | median light height |
|---|---|---|---|---|---|
| The Lodge (CityNewAtlantisLodgeInt) | 498 | 22 | 298 (+111 non-shadow spots, 89 omnis) | 154 / 192 / 63 | 0.93 |
| Akila Stoneroot Inn | 107 | 18 | 96 | 71 / 18 / 7 | 0.27 |
| Akila The Rock | 337 | 25 | 324 | 284 / 26 / 14 | 0.68 |
| Akila Coe Estate | 94 | 18 | 92 | 76 / 15 / 1 | 0.77 |
| Akila Cartwright Manor | 82 | 16 | 81 | 53 / 24 / 4 | 0.73 |
| Akila Langston Manor | 50 | 17 | 50 | 13 / 36 / 1 | 0.48 |
| Akila GalBank | 160 | 22 | 144 | 80 / 61 / 7 | 0.67 |
| Akila Coe Museum | 46 | 18 | 46 | 28 / 16 / 2 | 0.73 |
| Akila Sanctum Universum | 27 | 10 | 24 | 14 / 1 / 9 | 0.86 |
| New Atlantis Sanctum Universum | 50 | 13 | 25 | 22 / 10 / 0 | 0.44 |
| Sonny DiFalco Estate | 910 | 16 | 659 | 389 / 398 / 86 | 0.64 |
| Buried Temple 01 | 1141 | 9 | 812 | 285 / 527 / 203 | 0.52 |
| **Ours: Whiterun, 26 rooms** | 320 | **3.2** | 56 aimed (the rest non-shadow omnis) | | |
| **Ours: Dragonsreach** | 28 | **1.7** | 3 | | |

Aim: the spot's local +X in world space (the axis is a supported hypothesis, above); height: 0 = the room's 5 % z, 1 =
its 95 % z.
- **Lights, not ambient, light the room.** Every audited room's environment map is `blackcube.dds`; the cell ambient is
  the default (40, 36, 23) with no directional ambient in the template. The Lodge uses ShipInteriorLT (006658, ours too:
  all its ambient / directional colours 0). The fill we put in a cube map (ENV_AMBIENT_SCALE) is something no vanilla
  room does. Starfield's rooms get that fill from many lights instead.
- **5 - 8 times our density, nearly all shadow-casting spotlights.** 10 - 25 lights per 100 m2, 60 - 100 % of them
  ShadowSpotlight, base radius 8 m and FOV 150 (or 120). They aim down from the ceiling, sideways (wall washers) and up
  (bounce). In the Lodge, sideways is the largest group. The Lodge also has 64 green-tinted spots
  (LGT_Interior_Spot_SS_Green_002, (208, 240, 185)) among its warm ones. Supported hypothesis: these are hand-placed
  bounce light off its green walls, standing in for indirect light.
- **Every light is tuned where it is placed** (per-reference overrides; fractions over the 12 rooms):
  - a radius offset on most (the base 8 m becomes a median of 4 - 10.5 m);
  - a fade offset (Fade1PlusMinus, median +0.25 .. +1.0; that it multiplies the lumens like Skyrim's fade is a
    supported hypothesis);
  - an FOV offset;
  - area-light sizes (LightArea width / height, e.g. 1.9 x 1.9 m);
  - barndoors;
  - volumetric strength;
  - static shadow maps;
  - contact-shadow components.

  Lumens per m2 of floor: 420 - 2000, The Rock 11,700.
- **Colour.** Most lights are named Warm_001 .. _011. Most references also carry a LightColors override, whose fields
  Mutagen has not decoded: a colour such as (54, 253, 128, 255), a float of about -0.44, then 0xAB fill bytes.
  **Unresolved** what it does. Until it is decoded, the base colours are the known part.
- **Picture.** Each area has its own image space: LGT_LUT_Int_TheLodge_curve (10ED54) for the Lodge,
  LGT_LUT_Int_AkilaCity_curve (1BF2FB) for all of Akila's interiors, LGT_LUT_Int_Gen_v05_curve for New Atlantis's
  Sanctum. The Lodge also places 57 PostEffectVolume statics. What those volumes switch is **unresolved**.
- **Fixtures.** Light fixtures are ordinary statics next to the lights: the Lodge has NA_Lodge_Chandelier01 x5,
  LampFloor01 x21, CandleGen_* and LP_Lights_Vol_REF x4 (a volumetric light-shaft mesh, by name). Lights are placed
  directly in the cell, not inside pack-ins (0 of 498 in the Lodge).
- **What this means for Whiterun** (a proposal, to be confirmed with the owner):
  - Light each room as Starfield does: about 15 - 20 lights per 100 m2, mostly 8 m shadow spotlights with Starfield's
    warm bases. Place them where Skyrim's lights and fixtures are, plus down-lights under the ceiling, wall washers and
    warm bounce spots off the floor.
  - Use Skyrim's light positions and colours as the guide for where the warmth is, not as the lights themselves.
  - Drop the ambient cube (blackcube, as vanilla).
  - Use one of Starfield's warm interior image spaces (the Lodge's or Akila's) in place of our adapted DefaultImageSpace.

## The Starfield rig, Dragonsreach first (2026-12-01, owner: "Yes, Dragonsreach first")
Code: fo4sf.lightmodel.starfield_rig (Python, from the exported cell and its collision), PluginSpike RigLight and the
"sf_rig" placement. The switch is LIGHT_RIG starfield in lighting.json (make_skyrim_interior.STARFIELD_RIG_CELLS). The
rig room's converted Skyrim lights are not placed, and it has no ambient cube (ENV_AMBIENT 0) and no cell ambient of
Skyrim's (CELL_AMBIENT template).
- **Targets:** Skyrim's light on each floor point (5 per 3 m column and storey; a storey is a surface with 2.2 m or
  more open above it, found by casting down through the collision) and on each wall within 3 m of one. Skyrim's light
  there is skyrim_light_at with the cell's ambient (the rig must bring the ambient too), linearised, x RIG_K 63.1. RIG_K
  is the reference light's illuminance at 4 m per Skyrim's seen light there: the matched rule's scale, measured light
  falloff with distance attenuation.
- **Lights:**
  - "down": a copy of LGT_Interior_Spot_SS_Warm_006_8k (10ED80), FOV 150, hung 0.4 m under the ceiling (at most 6 m
    above the floor), aimed down. Its reach is the hang height + 1.5 m (the Lodge shortens its kit lights to a median
    4.3 m), so neighbours share the floor.
  - "wash": a copy of LGT_Interior_Spot_NS_Warm_011_8k (25658A), 1.2 m off the wall and at most 3 m up, aimed at it.
  - "glow": a copy of LGT_Interior_Omni_NS_Warm_003_4k (12A754) at each Skyrim light, radius 0.3 x Skyrim's (1.5 - 4 m),
    matching Skyrim's light at 1 m. Its share is taken off the targets first.

  Lumens are solved by weighted NNLS (Lee-Seung, 60 iterations; a column's five floor points weigh as much as one wall
  point). Shadow downlights stop at the collision (ray cast); lights under 300 lm are dropped. Colour: the lit points'
  Skyrim chroma as display sRGB, through the measured gel (LIGHT_COLOUR_GEL_MIRED 30). RIG_POWER in lighting.json
  scales every rig light. Each light's own falloff, attenuation, shadow, volumetrics and flags are left as Starfield's.
- **Dragonsreach, offline** (the Whiterun export and collision, 53 s): 181 lights (108 down, 45 wash, 28 glow, about
  11 per 100 m2, against 28 converted lights before). Lumens: down median 2300 (p90 10000), wash 860, glow 4000. The
  weighted fit is off by 40 % rms. The colours are near-white to warm (255, 255, 248 .. 255, 216, 144) before the gel,
  as Dragonsreach's own Skyrim lights are near-white (fill 235, 221, 199; window 205, 218, 217).
- **Assumptions to check in game:**
  - the spot axis (+X);
  - lumens spread over the cone;
  - RIG_K at the pinned EV 4 (too dark or too bright overall: RIG_POWER);
  - whether 108 shadow-casting spots in one hall cost too much.

### Rig v2 (2026-12-01, owner on v1 in game: "yeah that did not come out good")
v1 in game (the owner's screenshot, linear luminance p10 / 50 / 90): 0 / 0.0021 / 0.0482, against the build before it
0.0045 / 0.0136 / 0.0388 and a Skyrim screenshot of the hall 0.0091 / 0.0658 / 0.3266. So v1 was 2.7 stops darker at
the median than the build it replaced, with black gaps (p10 0) and bright pools: each washer drew an oval on its wall,
and the coal beds read as flat white slabs.
- **Brightness, RIG_GAIN 8 (3 stops):** v1 gave Dragonsreach 330 lm per m2 of floor. The audited warm rooms give
  420 - 1950 base (the Lodge 1684) and about 2700 with their per-reference fade (fade-weighted / base lumens 1.6 - 2.1).
  v2 offline: 3,240 lm per m2, 20 lights per 100 m2. The gain is a measured correction of RIG_K (supported hypothesis),
  not a change to the exposure (still EV100 4) or a filter.
- **Evener:**
  - downlights reach the hang height + 3 m, at least 6 m (v1 + 1.5, at least 4);
  - washers sit 2.5 m off the wall (v1 1.2), solved to the wall 1.5 m either side too;
  - "bounce" (new): per 6 m tile and storey, a copy of the down template 2.5 m over the floor (at most half the storey)
    aimed up at the ceiling, at most RIG_BOUNCE_MAX_LM 16000. Skyrim lights Dragonsreach's ceiling with its
    directional ambient from below (138, 121, 99). The Lodge has 63 up-aimed spots.
- **Coal beds and burning logs** (EMBERS_RE: FXembers, FXwoodBurning): kind "embers", 3 stops over the scene (the soft
  candle's value), not the hearth's 8.
- **Dragonsreach, offline v2:** 372 lights (102 down, 105 wash, 137 bounce, 28 glow). Lumens: down median 13000
  (p90 49000), wash 2400, bounce 16000 (most at the cap), glow 32000. Fit 52 % rms. Built in 106 s, against v1's 53 s
  (twice the shadow spots to ray-cast): a slower build step.

## Light lab (2026-12-01, owner: "create a small contained room, and try to light it and compare to a small lit room in Skyrim so we can stop rerunning large stuff for lighting")
Code: scripts/interior/light_lab.py, tools/owner/light_lab.ps1, scripts/game/lab_shots.ps1.
- **What it is:** one Skyrim room built alone into S2SLightLab.esm, once per lighting variant (`coc FO4Port_Lab_<variant>`).
  It has no doors, NPCs or furniture, and uses the Whiterun build's exposure and flame settings. A full build takes
  49 - 64 s; `-LightsOnly` reuses the conversion.
- **Camera spots:** the same four in every variant and in Skyrim, taken from the room's navmesh (flat walkable
  triangles, 1 m or more from anything at eye height):
  - entrance: Skyrim's arrival point;
  - room: the clear point nearest the lights' middle;
  - back: another view of the same storey;
  - upstairs.
- **Capture:** lab_shots.ps1 drives either game. Skyrim is plain, launched directly: no ENB DLL and no SKSE.
  - Starfield keeps the shot without the helmet flashlight. The owner saw it on, and something in a run turns it on.
  - Starfield levels the camera with small mouse steps: setangle x and large moves do not move its pitch.
  - Skyrim keeps its HUD on: with menus hidden its console cannot be seen and got out of step.
- **Measurement:** `light_lab.py measure` reports linear luminance p10 / 50 / 90, clipped and black shares,
  spottiness (the std in stops of a 16 x 9 block grid) and warmth, each against Skyrim's shot from the same spot.
- **Room:** Breezehome was tried first. Skyrim shows it unpurchased (fire out, cold window light), so the lab uses the
  Drunken Huntsman: 224 m2, 10 lights, a hearth.

### First result: the Drunken Huntsman, old lights vs the rig at gain 2 / 4 / 8 (verified, these shots)
| variant | median vs Skyrim (4 spots) | spottiness over Skyrim | black share (Skyrim 1 - 5 %) |
|---|---|---|---|
| old (converted Skyrim lights) | -1.29 .. +0.73 stops | -0.03 .. +0.23 | 1.6 - 7.8 % |
| rig 2 | -2.62 .. -0.05 | +1.11 .. +2.74 | 16 - 46 % |
| rig 4 | -1.53 .. +1.01 | +1.02 .. +2.96 | 10 - 38 % |
| rig 8 | -0.34 .. +2.12 | +0.83 .. +3.17 | 6 - 31 % |

- **Gain scales the light as expected:** about 1 stop per doubling (rig 2 -> 4 -> 8 medians).
- **The rig's shape is wrong at every gain.** Pools of light with black between them, 1 - 3 stops spottier than
  Skyrim. That is what the owner saw in Dragonsreach ("very blown out, bright, light spots are spotty").
- **The converted lights already have Skyrim's shape.** Their spottiness is within 0.25 stop of Skyrim's.
- **Their level is off:** the ground floor is 0.6 - 1.3 stops under Skyrim, upstairs 0.7 over. Supported hypothesis:
  the lights are too weak against the ambient cube. Next lab round: brighter lights and a lower ambient cube.

### Rounds 2 and 3: the converted lights' level (verified, these shots; owner: "do that")
Variants `old:power=P:ambient=A[:radius=R]`. Each is LIGHT_POWER P, the ambient cube at scale A and LIGHT_RADIUS_SCALE R.
The Whiterun build uses P 2, A 75, R 1. Median vs Skyrim in stops, at entrance / room / back / upstairs:

| variant | entrance | room | back | upstairs | spottiness over Skyrim |
|---|---|---|---|---|---|
| P2 A75 (Whiterun) | -0.99 | -1.29 | -0.64 | +0.73 | -0.04 .. +0.23 |
| P4 A45 | -1.51 | -1.74 | -1.17 | +0.24 | +0.03 .. +0.29 |
| P6 A45 | -1.48 | -1.72 | -1.15 | +0.30 | +0.04 .. +0.35 |
| P6 A30 | -1.87 | -2.10 | -1.56 | -0.06 | +0.12 .. +0.45 |
| P16 A30 | -1.72 | -2.04 | -1.45 | +0.23 | +0.22 .. +0.72 |
| P32 A30 | -1.57 | -1.96 | -1.33 | +0.52 | +0.29 .. +0.93 |
| P64 A30 | -1.37 | -1.92 | -1.15 | +0.88 | +0.44 .. +1.13 |
| P32 A30 R1.5 | -0.85 | -1.83 | -0.87 | +1.39 | +0.47 .. +1.22 |

- **The ambient cube sets the level of almost the whole picture.** A30 puts upstairs, lit mostly by ambient, on
  Skyrim's level.
- **More lumens barely light the ground floor.** P6 to P64 (+3.4 stops of lumens) raises its median only 0.2 - 0.5
  stop. Upstairs rises 0.9 and spottiness 0.3 - 0.7: each light brightens a pool near itself.
- **Skyrim's ground floor is 1.3 - 1.6 stops brighter than its upstairs; ours is level or darker.** Skyrim's
  lights reach across the room. Ours pool near the light, whatever the lumens (supported hypothesis: Starfield's
  falloff, not the lumens, is what differs).
- **No setting of these three matches both floors.** The nearest is P32 A30 R1.5 at the entrance and back
  (-0.85 / -0.87), but its upstairs is +1.39 and it is a stop spottier.

### Can Starfield's lights fall off like Skyrim's? Measured 2026-12-01 (owner: "is there a way to get lights that behave like skyrim into starfield?" - "Yes, measure it")
The calibration cell, twice in S2SLightLab.esm (light_lab.ps1 -Calib), one overhead shot each (scripts/game/calib_shot.ps1:
no-clip 75 m up, camera down), light_calib analyze:
- FO4Port_S2SLightCalib: Starfield's defaults (the template's radius window exponent 4, distance attenuation on);
- FO4Port_S2SLightCalibFlat: the converted lights' "flat" settings since 2026-11-29 (LIGHT_DISTANCE_ATTENUATION off =
  Light flag DisableDistanceAttenuation, LIGHT_RADIUS_EXPONENT 1).

Falloff relative to 2 m (point light; radius 8 m; the sphere rows of 0.5 and 1.5 m read the same within 0.1):

| d (m) | default | flat settings | default, 2026-11-21 | Skyrim (1 - (d/8)^2) |
|---|---|---|---|---|
| 1 | 2.25 | 2.47 | 2.0 - 2.5 | 1.05 |
| 1.5 | 1.52 | 1.58 | 1.37 - 1.51 | 1.03 |
| 3 | 0.50 | 0.42 | 0.47 - 0.62 | 0.92 |
| 4 | 0.29 | 0.19 | 0.27 - 0.35 | 0.80 |
| 6 | 0.114 | 0.044 | 0.10 - 0.13 | 0.47 |

- **Verified: DisableDistanceAttenuation does not remove the inverse square** on these omni lights. The flat cell
  fits lm (1 - d/8) / (d^2 + 1.8): 2.42 / 0.22 / 0.05 at 1 / 4 / 6 m.
- **The radius window exponent works.** Exponent 1 dims the far part of each light (-0.6 stop at 4 m, -1.4 at 6 m
  against the default 4). So the converted lights' flat settings since 2026-11-29 cut their reach. **Correction** of
  "Flat lights" above: the flag's effect was a supported hypothesis, now disproved, and exponent 1 is a step away
  from Skyrim's shape, not towards it.
- **Verified: a sphere area light of 0.5 or 1.5 m does not change the curve** (as PluginSpike sets AreaLight.Radius).
  Vanilla's per-reference LightArea (width / height) is unresolved.
- **So no setting of one Starfield light gives Skyrim's falloff.** It is nearly flat to half the radius, while
  Starfield's always falls as about 1 / d^2. Skyrim's broad, even light can only be approached by:
  - the default window (exponent 4: more reach than 1);
  - lights hung farther from what they light (1 / d^2 varies less across a room seen from 3 - 5 m than from 0.5 - 4 m);
  - many overlapping lights: Starfield's own rooms, 10 - 25 per 100 m2.

### Round 4: Starfield's default edge, and fill lights (verified, these shots; owner: "Yes, run round 4")
New variants:
- `old:...:edge=E` sets LIGHT_RADIUS_EXPONENT;
- `fill:<gain>:...` keeps the converted lights and adds the rig's fill omnis (lightmodel.starfield_rig fill=True:
  one per 3 m column and storey, 3 m over the floor, radius 6 m, no shadows, solved to Skyrim's light on floors, walls
  and ceilings; PluginSpike LIGHT_RIG "add"). The Huntsman: 20 - 22 fills, about 9 per 100 m2.

| variant | median vs Skyrim (entrance / room / back / upstairs) | spottiness over Skyrim | black (Skyrim 1 - 6 %) |
|---|---|---|---|
| P2 A75 (Whiterun) | -0.99 / -1.29 / -0.64 / +0.73 | -0.04 .. +0.23 | 2 - 8 % |
| P16 A30 edge 4 | -1.39 / -1.90 / -1.19 / +0.90 | +0.38 .. +1.06 | 5 - 24 % |
| P32 A30 edge 4 | -1.16 / -1.86 / -0.94 / +1.13 | +0.62 .. +1.26 | 5 - 24 % |
| fill 4, A30, edge 4 | +2.57 / +2.22 / +2.41 / +3.08 | -0.01 .. +0.40 | 0 - 1 % |
| fill 8, A30, edge 4 | +3.69 / +3.39 / +3.60 / +4.15 | -0.23 .. +0.31 | 0 - 1 % |
| fill 8, A15, edge 4 | +3.67 / +3.37 / +3.58 / +4.10 | -0.21 .. +0.32 | 0 - 1 % |

- **The fill lights give Skyrim's shape.** Spottiness is within 0.4 stop of Skyrim at every spot and the black share
  is Skyrim's. This is the first variant with both right.
- **The level scales as expected, a stop per doubling (4 -> 8: +1.1).** The rig's model puts them 2.6 stops too
  bright at gain 4, so the gain to match is about 4 / 2^2.5, roughly 0.7 (supported hypothesis, next round).
- **The ambient cube no longer matters at these levels:** A15 and A30 differ by 0.05 stop.
- **Upstairs runs 0.5 - 0.7 stop brighter than the ground floor against Skyrim.** Supported hypothesis: the
  non-shadow fills light through the floor between the storeys.
- **Starfield's default edge (exponent 4) did not help the converted lights alone.** They stay pooled.

### Round 5: the fill lights' level (verified, these shots; owner: "Yes, run round 5")
All with the converted lights at P2, edge 4. The rig's cut-off for small lights now scales with the gain
(RIG_MIN_LM x light_scale): at gain 0.5 the fixed 300 lm dropped 11 of 22 fills, a different layout.

| variant | median vs Skyrim (entrance / room / back / upstairs) | spottiness over Skyrim | black |
|---|---|---|---|
| fill 1, A30 | +0.60 / +0.36 / +0.52 / +1.47 | +0.13 .. +0.27 | 0 - 3 % |
| fill 0.7, A30 | +0.18 / -0.04 / +0.14 / +1.18 | +0.11 .. +0.25 | 0 - 3 % |
| fill 0.5, A30 | -0.14 / -0.36 / -0.15 / +0.92 | +0.11 .. +0.26 | 1 - 4 % |
| **fill 0.7, A15** | **+0.06 / -0.17 / -0.02 / +0.96** | **+0.11 .. +0.29** | **1 - 4 %** |

- **fill 0.7, A15, edge 4 matches Skyrim's ground floor** within 0.2 stop at all three spots, with Skyrim's shape. It
  is the best of the 22 variants tried.
- **Its upstairs is about a stop too bright** (every fill variant: +0.9 .. +1.5). Supported hypothesis: the ground
  floor's non-shadow fills light through the floor above.
- **Warmth:** red / blue at 0.86 - 1.12 of Skyrim's on the ground floor. Close, slightly cooler.

## Dragonsreach lab: window daylight and the fire pit (2026-12-01, owner: "Yes do that now")
Dragonsreach in game (fill 0.7, A15, edge 4) against Skyrim, four spots picked by `light_lab.camera_spots` from its
own export (entrance = the COC marker, room = a storeroom wall, back = the entrance hall, upstairs = the great hall):
**-0.29 / +0.24 / -0.75 / -0.97 stops** (verified, these shots: `C:\Modding\work\s2s\light_lab\dr`). Skyrim has two
things ours lacks: cool window light on the entrance-hall floor and the fire pit's warm glow in the great hall.
- Skyrim's window light is its own lights: 7 `WRWindowFill` (205, 218, 217) and 3 `WRUderforgeOmniBrightShadow`
  (255, 255, 255, shadow omni) under the windows; the pit has `WRFireLightNS` (216, 170, 101, 13.5 m). Our converted
  lights warm every colour (LIGHT_COLOUR_GEL_MIRED 30) and give the window ones little power.
- `lightmodel.light_role`: **daylight** = a steady white / cool light (blue >= 0.95 x red) or one named for a window or
  the sun; **hearth** = a fire light (not a candle) reaching 5 m or more. PluginSpike: DAYLIGHT_COOL_MIRED (a cooling
  gel in place of the warming one), DAYLIGHT_POWER, HEARTH_POWER; unset = as before.
- The lab on Dragonsreach itself (`light_lab.ps1 -Cell WhiterunDragonsreach -Work ...\light_lab_dr`; no NPCs) gives
  the same numbers as the game for the current setting (fill 0.7 row below = the in-game shots, to 0.02 stop).

| variant (A15, edge 4) | entrance | room | back | upstairs |
|---|---|---|---|---|
| fill 0.7 (in game now) | -0.29 | +0.23 | -0.75 | -0.95 |
| fill 0.7, day x3, cool 40, hearth x4 | -0.21 | +0.23 | -0.70 | -0.78 |
| fill 0.7, day x6, cool 60, hearth x8 | -0.10 | +0.23 | -0.64 | -0.60 |
| **fill 1.0, day x3, cool 40, hearth x4** | **+0.28** | **+0.42** | **-0.27** | **-0.47** |
| fill 1.4, day x3, cool 40, hearth x4 | +0.77 | +0.60 | +0.17 | -0.16 |
| fill 2.0, day x3, cool 40, hearth x4 | +1.35 | +0.82 | +0.68 | +0.23 |

- **The window and hearth lights alone move little** (x6 / x8: +0.2 .. +0.35 stop): a point light's falloff in
  Starfield (measured above) reaches little past a few metres. The fill lights, solved to Skyrim's light (colour
  included) at each floor and wall point, carry the broad part.
- **Chosen: fill 1.0, day x3, cool 40, hearth x4**, every spot within 0.5 stop of Skyrim. Warmth (red / blue) 0.95 of
  Skyrim's at the entrance, 1.10 in the great hall.
- **Still missing (seen, not fixed here):** Skyrim's lattice windows glow (window glass emission: commit d5f6d1d0,
  on another branch, not in this build), its pillars cast sharp shadows across the entrance floor, and its fire pit
  burns as one big bright flame where ours shows small flames.
- **In game (verified, 2026-12-01, `C:\Modding\work\s2s\light_lab\dr\new_*.png`):** SkyrimWhiterun.esm with this
  setting measures +0.28 / +0.41 / -0.28 / -0.48 (entrance / room / back / upstairs), the lab's numbers to 0.01 stop;
  black share down (great hall 9.5 % -> 6.8 %, Skyrim's 8.7 %).

## Dragonsreach lab: pillar shadows (2026-12-01, owner: "Do that now"; verified, these shots)
Skyrim's entrance has long, raking pillar shadows from its 3 shadow lights (`WRUderforgeOmniBrightShadow`, shadow omni).
Ours: those 3 are Starfield shadow spots aimed down (`SHADOW_LIGHTS` spot), but 207 non-shadow fill lights light the
floor evenly. Measure: `floor_range`, the floor band's p90 / p10 in stops (`light_lab.image_stats`; same textures in
both games). Skyrim: entrance 6.63, back 5.64. Ours: 3.46 / 4.38. Base: fill 1.0, A15, edge 4, day x3, cool 40, hearth x4.
New knobs: `nofill=R` (no fill light within R m of a shadow light: `starfield_rig(shadow_clear_m=)`), `spot=S`
(SHADOW_SPOT_LUMENS, default 0.37), `throw=T` (SHADOW_SPOT_RADIUS_SCALE, new in PluginSpike), `fov=F` (SHADOW_SPOT_FOV).

| variant | entrance floor / stops | back floor / stops |
|---|---|---|
| base (in game now) | 3.46 / +0.35 | 4.38 / -0.26 |
| nofill 4, spot 3 | 4.30 / +0.04 | 4.46 / -0.36 |
| nofill 4, spot 6, throw 2.5 | 4.49 / +0.05 | 4.49 / -0.34 |
| nofill 6, spot 1 | 4.69 / -1.12 | 3.94 / -0.84 |
| nofill 6, spot 6 | 6.04 / -0.91 | 3.87 / -0.77 |
| nofill 6, spot 6, fov 170 | 1.22 / +0.88 | 2.54 / +1.15 |
| nofill 9, spot 1.5 | 6.85 / -2.20 | 4.38 / -1.97 |

- **Skyrim's floor contrast comes only with the fills cleared 6 - 9 m round the shadow lights, and then the entrance is
  1 - 2 stops too dark.** The shadow spot gives a bright pool straight under it, the pillars round it go dark; no long
  raking shadows.
- **The shadow spot's reach is not the limit:** throw 2 / 2.5 (radius 9.4 -> 18.8 m) changed nothing (to 0.01). Its
  power barely moves the room (spot 3 -> 6: +0.01 .. +0.2). Supported hypothesis: Starfield's inverse-square falloff
  (measured above) keeps a light's effect near it, where Skyrim's broad falloff throws its shadows across the hall.
- FOV 170 broke the spot (flat and brighter: unresolved what the engine does past 150).
- Best balance: nofill 4, spot 3 (+0.85 stop of floor contrast at the entrance, brightness kept). Not applied: left
  to the owner.

## Probe: Starfield's lights, shadows and interior sun (2026-12-01, owner: "Just probe starfields shaders and lights and shadow system to see if we can figure out anything")
Sources: Mutagen's Starfield types (`SfInspect members <type>`, new), Starfield.esm (`SfInspect <esm> sunprobe`, new),
the earlier `lightdump` (1575 LIGH), the game's INIs (read only), and the Dragonsreach light lab against Skyrim's shots
(entrance / back; base = the in-game setting). Verified unless labelled.
- **What the data model offers.** Light types: Omnidirectional / ShadowSpotlight / NonShadowSpotlight only (no
  shadow-casting omni). Flags: CanBeCarried, OffByDefault, DisableSpecular, DisableDistanceAttenuation,
  IsDirectSpotlight, UsePbrValue, FocusSpotlightBeam, ExternallyControlled, plus unnamed 0x1000 on 4 LIGH
  (`LGT_Interior_Spot_SS_ExternalEmmitance`, `LGT_Exterior_Sun_S_ExternalEmiitance`, `LGT_CaveEntrance_Spot_LinkedDay_02 / 03`:
  supported hypothesis, lights that follow the daylight outside; placed 228 times). AreaLight None / Rectangle (201 LIGH,
  the `LGT_Interior_AreaRect_*` softboxes) / Sphere (13). Barndoors (310), gobos, VolumetricLightIntensityScale.
  ContactShadowComponent on 65,500 of 79,700 interior placements; our base `LGT_Fire_Cauldron` has none.
  Cell flags ShowSky (0 interiors), UseSkyLighting (250, pack-in storage and space cells), **SunlightShadows (31, all
  space cells)**. XCLL's unnamed Int32 is 0x79F on 11,430 of 11,985 interiors (supported hypothesis: FO4's inherit bits).
  INI: uShadows 4, uContactShadows 4, uVolumetricLighting 4 (all on).
- **Tested in the lab, against the base (entrance floor range 3.46, +0.35 stop):**

| knob (PluginSpike / lab param) | entrance floor / stops | change |
|---|---|---|
| interior sun 200, four rotations, SunlightShadows on / off (`SUN_*`; sun / xy / z / shade) | 3.46 / +0.35 | none (0.00) |
| contact shadows on the converted lights (`CONTACT_SHADOWS`; contact) | 3.46 / +0.35 | none (pixels 0.28 / 255) |
| FalloffExponent 0.5 / 0.2 (`LIGHT_FALLOFF_EXPONENT`; ex) | 3.50 / +0.36, 3.52 / +0.37 | +0.01 .. +0.02 stop |
| shadow spots as 2 m Rectangle area lights (`SHADOW_SPOT_AREA_M`; area), with nofill 4, spot 3 | 4.30 / +0.04 | none against nofill 4, spot 3 |

- **Read:** Starfield's falloff is fixed (FalloffExponent and the area shape leave the reach alone; with the earlier
  measurement: inverse square inside a (1 - (d / R)^4) window), and an ordinary interior gets no directional / sun
  light from its cell (supported hypothesis: the sun and its shadows are for sky-lit and space cells). So the long,
  raking shadows of Skyrim's few broad lights cannot be rebuilt from Starfield's light records: only shadow spots
  cast shadows, and their light stays near them.
- **Left untested:** the external-emittance / linked-day spots (0x1000) for window daylight that follows the time of
  day; volumetric beams (Skyrim's `FXAmbBeamXbDustBig02` dust shafts in Dragonsreach are not converted); a shader
  replacement (outside the plugin: out of scope).

## Light study: Starfield's spotlights, aiming and per-placement overrides (2026-12-01, owner: "Run the study")
Why: the Lodge's sunlight is no sun (lighting-model.md "Probe"), but warm shadow spots at the windows aimed into the
room, and 494 of its 498 placed lights carry per-placement overrides (`PlacedObject.Lighting`: Fov90PlusMinus,
Fade1PlusMinus, EndDistanceCap, ShadowDepthBias; plus Radius, barndoors, a static shadow map). Cell
`FO4Port_S2SLightStudy` (`light_calib.py make --study --round N`, `light_lab.ps1 -LightsOnly -Study -StudyRound N`,
shot with `calib_shot.ps1 -Cell FO4Port_S2SLightStudy`, read with `analyze --study`): the calibration ladder (rows 0 - 2)
and 18 test tiles, read as the light on a tile relative to a 4000 lm omni 2 m above, per lumen. Results in
`C:\Modding\work\s2s\light_lab_dr\light_study_round{1..5}.json`; rounds 1 - 3 had the lights 1.3 m off their tiles (the
lab batch's floor is a corner piece, `WRIntCastleFloorCapCor02`, 3.4 m off its origin unscaled; fixed for rounds 4 - 5),
so their spot and aim tiles are void. Verified unless labelled:
- **Spot brightness: about 4x an omni of the same lumens on its axis, whatever the cone** (150 / 120 / 90 degrees:
  3.98 / 3.97 / 3.88; 60: 3.58, 30: 2.09 where the tile reaches the cone's soft edge; FOV 150 6 m up: 4.07x the omni
  there). Starfield does not spread a spot's lumens over its cone (`SHADOW_SPOT_LUMENS` 0.37 assumed it did: our
  shadow spots give about 1.5x an omni on axis). Shadow and non-shadow spots alike; a vanilla spot base (12C555)
  behaves as our omni turned into a spot.
- **Aiming: a spot shines along local +X; (0, 270, 0) degrees is straight down; Y tilts it along x (300: 30 degrees
  east, 240: 30 west), X along y (+30: 30 degrees south, 330: 30 north; X 30 / Y 300: south-east).** Z applied with a
  tilt gives no pool on the tile (supported: Z turns before the tilt), so aim with X and Y.
- **Per-placement overrides** (`PlacedObject.Lighting`): Fade1PlusMinus is the light's multiplier, not an offset
  (0: off; 0.25 / 0.54 / 0.75 / 1 / 1.4 -> 0.26 / 0.54 / 0.79 / 1.03 / 1.41); an override left at 0 turns the light
  off. Fov90PlusMinus adds to the cone (150 - 30 = 120: 2.76 like a 120 spot). `PlacedObject.Radius` is an offset to
  the base's radius (-4 on 8 m: dark at 6 m; +4: 1.24x there). EndDistanceCap 2.2 / 4 / 6 and ShadowDepthBias 0.25:
  no visible change.
- **The omni's falloff, lights centred:** 6 m up 0.111 of the 2 m light; the measured model (1 - (d/R)^4) / (d^2 +
  1.8) gives 0.105, a plain inverse square 0.076: the softened curve holds.
- **For Dragonsreach:** Lodge-style window light is buildable: a warm shadow spot at each window, tilted into the hall
  with X / Y, its strength by Fade (no new light record per level). Not built yet.

## Light spread across a floor (2026-12-01, owner on the study's 1.6 m tiles: "Are those tiles big enough to see light fade and spread tho" - "Yes")
`FO4Port_S2SLightSpread` (`light_calib.py make --spread`, `light_lab.ps1 -LightsOnly -Spread`; shots
`calib_shot.ps1 -Cell FO4Port_S2SLightSpread -X <pad x> -Height 34 -Y -8`, read with `analyze --spread --shots <dir>`):
six 22 m pads (3 x 3 `WRIntCastleFloorWoodMid01Quad`, centred), one 4000 lm light each, each pad with its own
10-tile ladder (lumens doubling) so the shot reads light, not pixels; the pad's trapezoid (the camera a little off
vertical) is measured row by row. Results `C:\Modding\work\s2s\light_lab_dr\light_spread_result.json`, shots
`...\spread\spread_pad0..5.png`. Light on the floor (ladder units) r m out from under the light (verified):

| r m | omni 3 m up | 150 spot down 3 m up | 150 spot down 6 m up | 90 spot tilted 45 east, 3 m | the same, ref fade 0.5 |
|---|---|---|---|---|---|
| 0 | 59 | 242 | 68 | (dark) | (dark) |
| 2 | 36 | 117 | 55 | 147 (peak) | 72 |
| 4 | 14 | 24 | 29 | 59 | 29 |
| 6 | 5.7 | 5.8 | 12 | 18 | 9.0 |
| 8 | 2.5 | 1.3 | 4.1 | 8.3 | 4.2 |

- **A Starfield point light spreads across a floor as the measured model says** ((1 - (d/R)^4) / (d^2 + 1.8) x N.L,
  within 5 % to 9.5 m), **and as Skyrim's light of the same radius does, linearised, within 5 % to 6 m**; past 6 m
  Starfield keeps more (7 m: 0.069 of the centre, Skyrim 0.048). With the radius set the same, the fall-off shape is
  not what separates the two games (supported hypothesis: the difference is in what lights a room, how many and where,
  and the exposure / tone curve, not in one light's curve).
- **A 150 degree spot pointing down makes a pool**: 4.1x the omni under it, 2.6x at 3 m out, equal at 6 m, half at
  8 m - its light fades well inside the cone's edge. Hung at 6 m the same spot spreads wide and even (6 m out still
  18 % of its centre): Starfield's spots light rooms evenly only when hung high.
- **A tilted spot is a window light**: a 90 degree spot tilted 45 degrees lays a comet-shaped pool from 1 m out,
  brightest at 2 m, still 3.3x the omni's light at 8 m. The Lodge's look.
- **ref fade 0.5 halves the light everywhere** (0.47 - 0.50 at every distance): the pool's shape stays.
- **The omni's radius window**: R 8 matches R 12 to 4 m, then cuts it off by 7 m.

## Lodge-style window light in Dragonsreach (2026-12-01, owner: "Build it"; verified, light lab)
`lightmodel.window_aim`: a daylight light within WINDOW_NEAR_M (3 m) of a wall gets a shadow spot aimed away from that
wall, tilted 45 degrees down, WINDOW_INSET_M (1.5 m) into the room, hung WINDOW_HANG_M (6 m) over the floor (at most
0.5 m under the ceiling). PluginSpike `WINDOW_SPOTS` off (default) | add | replace, `WINDOW_SPOT_LUMENS` (x the
light's own), `WINDOW_SPOT_FOV`, `WINDOW_SPOT_RADIUS_M`; lab params win / wlm / wfov / wrad. Dragonsreach: 6 window
lights (the 3 WRUderforgeOmniBrightShadow are 3.5 - 6.8 m from any wall: hall lights, left as they are). Entrance /
back against Skyrim (floor range Skyrim 6.63 / 5.64):

| variant (replace) | entrance stops / floor | back stops / floor |
|---|---|---|
| none (in game now) | +0.35 / 3.46 | -0.26 / 4.38 |
| at the light (in the window recess), x1 - x3 | +0.24 / 3.49 | -0.31 / 4.2 |
| 1.5 m in, 2.8 m up, x9 - x81, reach 12 m | +0.25 .. +0.28 / 3.5 | -0.29 .. -0.31 / 4.3 |
| 1.5 m in, **6 m up**, x27, reach 14 m, FOV 90 | +0.24 / 3.57 | -0.31 / 4.2 |
| 1.5 m in, 6 m up, x27, FOV 120 | +0.27 / 3.84 | -0.31 / 4.2 |
| 1.5 m in, 6 m up, x81, FOV 120 | +0.29 / 4.22 | -0.28 / 4.19 |

- In the window recess the spots light nothing (x1 = x3): their own shadows from the lattice and wall. At 2.8 m up
  they light a small patch by the wall (their beams run into pillars and benches). Hung 6 m up they lay a large pool
  across the entrance floor and light the pillars from one side (x81).
- The pools come out white and hard-edged (x27 - x81), not Skyrim's soft cyan bands with pillar shadows: the room's
  floor contrast moves from 3.46 to 3.84 - 4.22 stops (Skyrim 6.63). Not applied to Dragonsreach (WINDOW_SPOTS off).

## The Skyrim twin: one Skyrim light measured in Skyrim (2026-12-02, owner: "What tests can we run to definitely figure out the rest of the lighting unknowns" - "Yes build it")
`S2SLightTwin.esp` (`light_calib.py make --twin` writes the spec, `dotnet/SkyLightTwin` builds it; installed in Skyrim's
Data with `*S2SLightTwin.esp` added to `%LOCALAPPDATA%\Skyrim Special Edition\plugins.txt`, the original kept as
`plugins.txt.s2s-backup-2026-12-01`; undo: delete the esp, restore the backup): the spread cell's layout in Skyrim -
the same 22 m pads (vanilla 0D06CF) and ladders (08780F x0.5; fade 0.0625 x 2^k), lights copied from
WRInteriorLightBounce01, Dragonsreach's own ambient / directional / directional-ambient values with no fog (through
the template the pads hazed out from 18 m up), image space 036ED2. Shots: `skyrim_calib_shot.ps1` (fov 110, 18 m up,
pitch 80; Skyrim's positive pitch looks down), read with `analyze --twin`. Verified, these shots
(`C:\Modding\work\s2s\light_lab_dr\twin\twin_pad0..5.png`):
- **Skyrim adds light in display (gamma) units.** Its ladder, converted to display values, steps exactly with fade
  (each doubling adds double the step: 0.007, 0.013, 0.026, 0.051, 0.111, 0.21, 0.41): display = albedo x (ambient +
  sum of lights). The ambient-only pad sits on the same line (0.150 against its intercept 0.157).
- **One Skyrim light's own light (display units, its ambient subtracted) is N.L x (1 - (d/R)^2) x fade**, the shader
  code's formula, within 0.02 at every distance (R 12: 1.0 / 0.82 / 0.66 / 0.55 / 0.45 / 0.34 / 0.26 / 0.19 / 0.13 /
  0.07 at 0 .. 10 m; R 8 likewise, cut at 7 m). Dragonsreach's ambient is flat: 0.15 in display units on this floor;
  a fade-1 white light 3 m up adds about 0.22 under it.
- **Starfield's tone curve is not Skyrim's:** on the spread cell's ladder each doubling of lumens raises the screen's
  linear value about 3x (display 1.65x) through the darks and mids (rolling off above linear 0.3): display ~
  light^0.72, where Skyrim's display is proportional to light.
- **Colour:** at the pad centres (wood floor, the room's warm ambient) white light r/b 1.47, window colour 1.42,
  hearth colour 2.18: the window light's colour barely shows; Skyrim's cyan entrance is not its window lights' colour.
- **Consequence (supported, the next test's to prove):** to put Skyrim's display value A + L(r) on screen through
  Starfield's curve, a Starfield light must add E(r) ~ (A + L(r))^1.39 - A^1.39 (1 / 0.72 = 1.39), not L^2.2 as the
  converter's linearisation assumes. Over an ambient the tail of that target falls about like L itself: far from a
  light Skyrim's dim light still lifts the floor visibly, which one Starfield point light (inverse square) does not -
  why the converted rooms looked spotty and needed the fill lights.

## The measured tone target in Dragonsreach (2026-12-02, owner: "Yes"; verified, light lab)
`lightmodel.starfield_rig(tone_exp=)` (lab param `tone`): the fill lights solved to Skyrim's display light ^ 1.39
(`TONE_EXP`, from the Skyrim twin and the spread cell's ladders) in place of ^ 2.2. At the same gain the solve keeps
261 fills (207), 618 k lm (492 k), fit 0.477 (0.513). Against Skyrim (stops; floor range; black share):

| variant (A15, edge 4, day x3, cool 40, hearth x4) | entrance | back | room | great hall | max off |
|---|---|---|---|---|---|
| fill 1.0, old target (in game now) | +0.35 | -0.26 | +0.42 | -0.47 | 0.47 |
| **fill 0.7, tone 1.39** | **-0.01** | **-0.34** | **+0.45** | **-0.17** | **0.45** |
| fill 1.0, tone 1.39 | +0.48 | +0.13 | +0.66 | +0.22 | 0.66 |
| fill 0.5, tone 1.39 | -0.45 | -0.74 | +0.28 | -0.50 | 0.74 |

- **fill 0.7, tone 1.39 balances the room best** (mean off 0.24 stop, was 0.38; the great hall -0.47 -> -0.17).
- **It is flatter than Skyrim:** floor range 2.8 - 3.8 stops (Skyrim 5.2 - 6.6), black share 1 - 4 % (Skyrim 3 - 12 %),
  the darks (p10) 2 - 3x Skyrim's. Skyrim's picture has deeper darks and brighter pools than any fill setting gives.
- **Colour, not light, is the largest difference left:** Skyrim's entrance is golden floor and greenish pillars, ours
  pale grey-beige under the same light: median saturation entrance 0.33 vs 0.24 (back 0.33 vs 0.30, great hall
  even). Supported hypothesis: the image space's grade or the converted albedo, to be measured next (not lighting).
- Not applied to Dragonsreach.

## Second room: the Bannered Mare (2026-12-02, owner: "can you check a different interior to see if the lighting we have is holding up"; verified, light lab)
`light_lab.ps1 -Cell WhiterunBanneredMare -Work ...\light_lab_bm`, spots kitchen (entrance) / main room / back (a wall
beside a window) / upstairs, Skyrim shot at the same spots (Skyrim: an NPC in front of the main-room camera). Stops
against Skyrim; warmth (red / blue of the mid-tones):

| setting | kitchen | main room | back | upstairs | warmth main room |
|---|---|---|---|---|---|
| in game now (converted lights, ambient 75) | +0.35 | -1.79 | -0.47 | -0.71 | 1.96 |
| Dragonsreach's (fill 1.0, day x3 cool 40, hearth x4) | +1.90 | +0.03 | +1.69 | +0.13 | 2.40 |
| newest (fill 0.7, tone 1.39, same boosts) | +1.77 | -0.12 | +1.65 | +0.11 | 2.13 |
| Skyrim | | | | | **3.98** |

- **The fill lights hold up in the open room:** the main room and upstairs come within 0.15 stop of Skyrim with either
  fill setting, where the in-game converted lights are 1.8 / 0.7 stops dark.
- **The window boost does not:** the kitchen and back spots, both beside the inn's 7 WRWindowFill lights, are 1.7 -
  1.9 stops too bright. DAYLIGHT_POWER x3 was tuned in Dragonsreach's tall hall; in a low inn the same lights sit
  close to the walls the camera sees (supported).
- **Colour again:** Skyrim's inn is orange (warmth 4.0 in the main room); ours 2.1 - 2.4, and the timber reads grey.
  The same gap as Dragonsreach's saturation: not the lights' level.
- Darks: black share 0.4 - 2 % (Skyrim 2 - 8 %): flatter than Skyrim, as in Dragonsreach.

## How Skyrim lights its windows (2026-12-02, owner: "Can you figure out how Skyrim handles that window boost. Is it based on time of day, location, type of window, specific location?"; verified from the data)
Sources: the Whiterun interiors batch's exports (26 cells, every light reference with its base and reference fields)
and Skyrim.esm's cells (`dotnet run --project dotnet\SkyLightTwin -- cells <Skyrim.esm> Whiterun`, new).
- **There is no window boost in Skyrim.** 114 window-type lights in Whiterun's interiors: WRWindowFill x90 (all with
  the base's colour 205, 218, 217 and fade 1.5), WRWindowFillWarm x14, WRUderforgeOmniBrightShadow x3 (Dragonsreach,
  white shadow omnis, fade 3), DefaultSunlight01Omni x3 / DefaultSunlightBounceAmb01(NS) x4 (shadow sun stand-ins in
  the Hall of the Dead and the Jarl's quarters).
- **Not time of day:** none of the 114 has an enable parent (what scripts switch lights with), none starts disabled,
  none is persistent; no Whiterun interior has Skyrim's Use Sky Lighting flag (only Show Sky on the above-ground rooms,
  which draws the sky through openings; basements, catacombs, the jail and the Jarl's quarters lack even that). Every
  room's base light is the one lighting template, WhiteRunIntLightingTemplate (Dragonsreach its own ambient 91, 80, 64).
- **Not the type of window:** one light record, WRWindowFill, for every window, the same colour and fade.
- **Per placement, by hand: the reach.** Each placed WRWindowFill carries a radius offset (XRDS) on the base's 2.9 m:
  Dragonsreach's hall windows reach 6.9 m (and one is faded x2: 3.0), the Jarl's quarters' 3.4 - 7.2 m, the Bannered
  Mare's 2.8 - 4.7 m, small houses 1.9 - 3.5 m. A window's light is as bright at the window in every room; the
  designer sets only how far it carries, by the size of the room.
- **So our DAYLIGHT_POWER x3 was not Skyrim's:** it made up, in Dragonsreach, for the converted lights' too-steep
  tail (the twin: Skyrim's light lifts the floor far from the light, a Starfield point light does not). Applied the same
  everywhere it triples every window light at the window - right for Dragonsreach's distant camera spots, 1.7 - 1.9
  stops too bright beside the Bannered Mare's short-reach windows. The fix to make is the conversion's tail per light
  (each light by its own reach and fade, through the twin's measured mapping), not a per-room boost.

## What Starfield's shaders say (2026-12-02, owner: "Should we look in ghidra to confirm all those tests for were done right?" - "Yes, read it")
Source: `Starfield - Shaders.ba2` -> shadersfx/shaderspc_dx12_105.fxp, 5794 DXIL variants (`scripts/re/sf_shaders.py`
lists records and writes out a record's variants; disassembled with the Windows SDK's `dxc -dumpbin`). Read:
TiledDeferredLight (580 variants; variant 002), HDRComposite (variant 014). Image space values from Starfield.esm's
IMGS reflection blobs (the decoder of "Starfield's image space settings" above).

**Light falloff (verified, TiledDeferredLight).** Per light and pixel, with d the distance:
`saturate(1 - (k d^2)^e)^2 x (flag ? 1 : 1 / (d^2 + 1))`; k and e come from the light's GPU record (k per light,
e a half float, the LIGH falloff exponent); the flag is bit 0 of the record's row 0 .w. With e = 4 (vanilla's
falloff exponent 4, so (d/R)^8 inside the window) this is the spread cell's measured curve within 0.02 (radius 12:
measured 0.369 / 0.236 / 0.096 / 0.042 at 3 / 4 / 6 / 8 m, shader 0.372 / 0.230 / 0.095 / 0.041; radius 8 likewise).
- So the measurements were right: an inverse square (d^2 + 1, the +1 keeping it finite at the light) under a window
  that is flat until near the radius. Skyrim's window is (1 - (d/R)^2) with no inverse square (the twin).
- **A no-distance-attenuation path exists** in the shader (flag set: the window alone, no inverse square, which is
  Skyrim's shape). The 2026-12-01 test of LIGH flag 128 (DisableDistanceAttenuation in Mutagen's names) saw no change.
  **Settled the same day: LIGH flag 64 sets it** (see "Flag 64 drops the inverse square" below).

**The picture after lighting (verified, HDRComposite variant 014), in order:**
1. scene + bloom x BloomScale x exposure;
2. the tone curve, chosen by the image space's CurveType: none (saturate), ACES fit `x(2.51x + 0.03) / (x(2.43x +
   0.59) + 0.14)`, **ACESReference** (the same with a white point W and toe E: `x((0.56/W + 2.43 + E/W^2)x + 0.03) /
   (x(2.43x + 0.59) + E)`, 1 at x = W), or **Hable**'s piecewise power curve (toe / linear / shoulder, from
   HableToeStrength / ToeLength / ShoulderStrength / ShoulderLength / ShoulderAngle; toe length ^ 2.2 as in Hable's
   published code). Applied per channel;
3. the image space's cinematic settings: saturation around Rec. 709 luma (0.2125, 0.7154, 0.0721), tint (colour x
   luma, by its alpha), brightness (x), contrast (around a mid value), fade colour;
4. an S-curve and a gamma encode `1.055 x^(1/g) - 0.055` from a second constant buffer (not image-space values;
   **supported hypothesis:** the game's display brightness / contrast options, so they shape every screenshot alike);
5. the 16^3 colour LUT (a 256 x 16 strip), blended by a mask texture, optionally renormalised to the LUT's black and
   white.

**Our rooms' image space, LGT_NoLut 1C6C37:** OverrideToneMapping false, so the curve is the global image space's
(GlobalImageSpace: ACESReference, W 11.2, E 0.7); cinematic all neutral (saturation, brightness, contrast 1, tint alpha
0); LUT ColorLUT.dds, read: the identity (grey 0.2 -> 51/255, warm (0.8, 0.53, 0.27) -> (204, 136, 68)).
- **The measured tone curve is ACESReference at E 0.7 (supported hypothesis, strong):** its linear slope is 1.7 - 1.8
  through the darks (x3.2 - 3.4 per doubling of light), 1.46 at linear 0.16, about 1.2 at 0.3, 1.0 at 0.4. The spread
  ladders read "about x3 per doubling through darks and mids, rolling off above linear 0.3" (display ~ light^0.72).
  Other toes miss: E 0.14 rolls off by 0.17 (slope 1.28), E 7 is x3.7 per doubling in the darks, E 0.022 never above
  x2.4. **Correction to "display ~ light^0.72" as a law:** it holds in the darks and lower mids only; the curve
  steepens slightly in the deepest darks and flattens above linear 0.3 (bright pools compress: a stop of light at
  linear 0.5 shows as about 0.75 stop).
- **Post-processing does not take the colour out (supported):** with a neutral cinematic block and the identity LUT
  the only colour change after lighting is the per-channel curve, which in the darks and mids *raises* saturation
  (slope > 1 per channel). The grey timber and the warmth gap (Bannered Mare 2.1 - 2.4 vs Skyrim's 4.0) come from
  before the tone curve: the lights' and ambient's colour, the materials, or the environment / indirect light.
- **Why the vanilla interior image spaces looked green-grey (verified):** LGT_LUT_Int_Gen_v01_curve (122393) uses
  Hable (toe 0.5 / 0.3, shoulder 9.9 / 0.8, angle 0.3) and the LUT LGT_LUT_Int_Generic_01_curve.dds, which pulls warm
  colours a long way to grey ((0.8, 0.53, 0.27) -> (0.71, 0.60, 0.42): red / blue 2.96 -> 1.67), lifts black to a green
  (5, 12, 0) and tints the whites blue (241, 246, 254). The 2026-11 switch to LGT_NoLut was right.
- **For a closer Skyrim look the image space is a lever (not yet tried):** Skyrim's display is about proportional to
  light and clips; an image space of our own could pick the curve (Hable's long linear section, or ACESReference with
  another E), and carry cinematic saturation / a warm LUT if the colour gap stays after the light colours are checked.

## Flag 64 drops the inverse square (2026-12-02, owner: "Should I test whether a light can drop the inverse-square fade?" - "Yes")
The spread cell (FO4Port_S2SLightSpread, `light_lab.ps1 -Spread -SpreadPads flags | flags2 | flags3`, PluginSpike
`light_flags` per test light), three rounds of pads, one overhead shot each (calib_shot.ps1), `light_calib.py analyze
--spread --pads ...`. Light under each pad read off its ladder (display -> linear by the ladder's own steps). Results:
`C:\Modding\work\s2s\light_lab_dr\light_spread_flags*_result.json`, shots in `spread_flags\`.

| pad (3 m up, R 12 unless said) | lumens | centre light | against its control |
|---|---|---|---|
| shadow spot FOV 150, control / flags 1 / 128 / 129 | 1 | 243 / 243 / 244 / 244 | 1.0 (profiles the same within 0.01) |
| omni, flags 1 / 129 | 1 | 60.5 / 60.2 | 1.0 |
| non-shadow spot FOV 150, control / 128 | 1/16 | 13.9 / 14.1 | 1.0 (128: pool cut to a disc) |
| the same, flags 64 | 1/16 | 163.8 | **11.8x** |
| the same, flags 193 (64 + 128 + 1: vanilla's direct spots) | 1/16 | 154.7 | **11.1x**, in 128's disc |
| omni, control / flags 64 | 1/16 | 3.55 / 38.9 | **11.0x** |
| omni 6 m up, flags 64 | 1/16 | 39.2 | 1.0x the 3 m one (inverse square: 0.27x) |
| omni R 6, flags 64 | 1/16 | 38.7 | the same centre, shorter reach |
| shadow spot, flags 64 | 1/16 | 162.9 | **10.7x** (control 243 / 16 = 15.2) |
| spots 6 m up, flags 128 (shadow / non-shadow) | 1 / 1/16 | 63.7 / 4.0 | 0.26 / 0.29x their 3 m pads: inverse square kept |

- **Verified: LIGH flag bit 64 sets the shader's no-distance-attenuation bit** on omni, shadow-spot and
  non-shadow-spot lights. 1 / (d^2 + 1) at 3 m predicts 10x; measured 10.7 - 11.8x (the ladder reads bright pools a
  little high). An omni's light no longer depends on its height (6 m = 3 m within 1 %).
- **Verified: the shape is then the window alone.** Omni R 12, flags 64, against `saturate(1 - (d/R)^8)^2 x N.L`:
  1.02 / 0.87 / 0.73 / 0.60 / 0.52 / 0.45 / 0.41 / 0.30 / 0.23 / 0.12 at 1 - 10 m out, model 0.95 / 0.83 / 0.71 / 0.60 /
  0.51 / 0.44 / 0.37 / 0.31 / 0.23 / 0.13 (within 0.04; with the inverse square 0.86 ... 0.01). Omni 6 m up: within 0.04
  too. R 6: 0.84 / 0.60 / 0.29 at 2 / 3 / 4 m, model 0.81 / 0.63 / 0.36 (supported: the hard rim reads a little short).
- A spot with 64 is the same times its cone's edge: shadow and non-shadow spots with 64 have the same profile
  (0.65 / 0.43 / 0.27 at 2 / 3 / 4 m, both).
- **Verified: 128 keeps the inverse square** (6 m pads 0.26 - 0.29x of 3 m) and **cuts a spot's pool to a disc** whose size
  follows the cone (about 3 m radius at FOV 150 from 3 m, about 0.5 m at FOV 90). No effect on an omni. Flag 1: no
  effect on either.
- **So Mutagen's names are off by one bit for these** (supported hypothesis, from these two bits only): 64 behaves as
  DisableDistanceAttenuation, 128 as a beam / disc mode (Mutagen's next name: IsDirectSpotlight). Vanilla's 29 lights
  with 128 are all direct spots / sun stand-ins (flags 193 / 129 / 705), most also with 64, which fits: a sun does not
  fall off.
- **Unresolved:** whether 64 also turns off specular (Mutagen's name for it; nothing shiny in the cell), and whether
  shadows still cast with it (no occluders in the cell).
- **What a flagged light's lumens mean (verified at the centre):** everywhere inside the window it lights as the
  unflagged light does at the light itself (1 / (0 + 1)). A light hung 3 m up needs about 1/10 the lumens with the flag
  to light the floor under it the same.

**Correction for the converter.** LIGHT_DISTANCE_ATTENUATION off (on in make_skyrim_interior's INTERIOR_LIGHTING since
2026-11-29) sets 128 (`Light.Flag.DisableDistanceAttenuation`): on omnis it does nothing (as the 2026-11-30 calibration
found), on spots it cuts the pool to a disc. The bit that does what the setting means is 64. Switching it is not a
drop-in: every converted light would come out about 10x (3+ stops) brighter at 3 m unless its lumens are rescaled, and
the window exponent then sets the whole shape (Skyrim's is (1 - (d/R)^2); Starfield's window with e = 1 is
(1 - (d/R)^2)^2 in light, and how that shows on screen through the tone curve is the twin's job). **Switched the same
day** (below).

## Dragonsreach with flag 64 (2026-12-02, owner: "Yes, switch it")
The converter now sets LIGH flag 64 for LIGHT_DISTANCE_ATTENUATION off (PluginSpike `NoDistanceAttenuation`), and
fo4sf.lightmodel's flat-light model is the measured one: the shader's window saturate(1 - (d/R)^(2e))^2 over
SF_FLAT_D2 1.0 (was the guess (1 - (d/R)^e) / 1.8), so match_scale gives a flat light its lumens by what it really does.
The model's inverse-square path (the calibration fit the reference lumens rest on) is unchanged.

Light lab on Dragonsreach (S2SLightLab.esm, the four camera spots of the tone round, light_lab.py measure;
shots and grids in `C:\Modding\work\s2s\light_lab_dr\flag64_cmp`), median light against Skyrim's, stops
(entrance / back / room / upstairs):

| variant | entrance | back | room | upstairs | warmth (Skyrim 1.86 / 1.94 / 2.29 / 2.39) |
|---|---|---|---|---|---|
| flag 128 (before): fill 0.7, exponent 4, day 3, hearth 4, tone 1.39 | -0.01 | -0.34 | +0.45 | -0.17 | 1.73 / 1.90 / 1.87 / 2.32 |
| flag 64, the same settings | +2.64 | +1.50 | +2.06 | +3.29 | 1.21 / 1.35 / 2.07 / 3.41 |
| flag 64, exponent 1 | +1.48 | +0.29 | +0.28 | +1.19 | 1.38 / 1.58 / 1.86 / 2.98 |
| **flag 64, exponent 1, day 1, hearth 1** (now the build's) | +0.60 | -0.04 | +0.29 | +0.35 | 1.57 / 1.74 / 1.86 / 2.49 |
| flag 64, exponent 1, converted lights alone (no fill rig) | +0.66 | -1.39 | -0.60 | +0.52 | 1.20 / 1.33 / 2.08 / 3.36 |

- **Verified in game:** the flag works in a real room: the same settings went 1.5 - 3.3 stops brighter. The window
  light now carries across the entrance hall (the carpet near white) and the hearth lights the whole upstairs.
- The daylight x3 / hearth x4 boosts (2026-12-01) were made up for the old steep tail, as the window-reach note above
  said; with flag 64 they overshoot, and at x1 the room lands within -0.04 .. +0.60 stop of Skyrim (mean |0.32|, the
  flag-128 setup |0.24|: about as close, with the light now reaching the far parts of the hall). Exponent 1 (Skyrim's
  window) beats 4 by 0.2 - 2.1 stops.
- The converted lights alone are 0.85 - 1 spottier than Skyrim and 6 - 17 % black: Skyrim's look still needs the fill
  (or Skyrim's ambient), flag or not.
- The build: make_skyrim_interior FILL_LIGHT_CELLS Dragonsreach = fill 0.7, ambient 15, tone 1.39 (now passed to the
  build's fill solve, as the lab did), DAYLIGHT_POWER 1, HEARTH_POWER 1, cool 40; FILL_LIGHTING exponent 1.
- **Unverified:** the other Whiterun interiors (no fill rig, INTERIOR_LIGHTING: flag 64 now, lumens by the new model).
  Their lights now reach as far as the model always assumed, so expect them brighter away from their lights than the
  last build; not measured yet. The entrance carpet reads near white in every Starfield variant (Skyrim: tan): a
  material / exposure question, not this flag.

## Three more Whiterun rooms with flag 64 (2026-12-02, owner: "Yes, measure them"; verified, light lab)
Light lab per room (`light_lab.ps1 -Cell <room>`, the room's four camera spots, `light_lab.py measure`), two variants
each: **old** = the converted lights as the next build makes them (INTERIOR_LIGHTING: flag 64, exponent 1, the new
lumens, ambient 75; no fill rig) and **fill** = Dragonsreach's build settings (fill 0.7, ambient 15, edge 1, day x1,
cool 40, hearth x1, tone 1.39). Skyrim shot at the same spots (Warmaiden's new, at noon with tdetect: at night the
lab's arrival is trespassing and a guard's arrest dialogue took the camera). Median light against Skyrim, stops:

| room (spots) | variant | 1 | 2 | 3 | 4 | mean abs |
|---|---|---|---|---|---|---|
| Bannered Mare (kitchen / main room / back / upstairs) | flag 128, in game now | +0.35 | -1.79 | -0.47 | -0.71 | 0.83 |
| | old, flag 64 | +0.68 | -1.60 | +0.39 | -0.22 | 0.72 |
| | fill | +1.34 | -0.16 | +0.96 | +0.32 | 0.70 |
| Drunken Huntsman (entrance / room / back / upstairs) | old, flag 64 | -0.90 | -1.06 | -0.57 | +1.07 | 0.90 |
| | fill | +0.42 | +0.37 | +0.28 | +1.38 | 0.61 |
| Warmaiden's (entrance / room / back / upstairs) | old, flag 64 | -1.20 | -1.07 | -1.55 | -0.07 | 0.97 |
| | fill | +0.08 | -0.33 | +0.31 | +0.21 | 0.23 |

- **Flag 64 alone does not light these rooms like Skyrim.** The converted lights now reach further, but the open
  floor stays about 1 stop dark (Bannered Mare main room -1.60, was -1.79; Drunken Huntsman and Warmaiden's ground
  floors -0.6 .. -1.6). Mean signed -0.51 stop over the 12 spots.
- **Dragonsreach's fill settings carry over:** Warmaiden's within 0.33 stop at all four spots, the Drunken Huntsman's
  ground floor within 0.42, the Bannered Mare's main room -0.16. Mean signed +0.43 (fill errs bright).
- **Where fill overshoots:** spots beside windows (Bannered Mare kitchen +1.34, back +0.96: both face its window
  fills) and the Drunken Huntsman's upstairs bedroom (+1.38; old already +1.07, so the converted lights themselves are
  bright there). Supported hypothesis: small rooms and window walls want less fill, as the Bannered Mare's window note
  above found with the old day x3.
- **Still flatter than Skyrim:** black share 0 - 2.5 % with fill (Skyrim 0 - 8 %), floor range 3.0 - 5.1 stops (Skyrim
  3.3 - 6.3). Skyrim's Bannered Mare main room stays far warmer (warmth 3.98 vs 2.14): the colour gap, not light level.
- **Seen in the grids:** Warmaiden's forge burns in Skyrim and is dark in ours (room spot); its hearth-lit wall at the
  entrance is orange in Skyrim, beige in ours. Not lighting level; not followed up.
- Shots, grids (rows Skyrim / old / fill) and measure.json: `C:\Modding\work\s2s\light_lab_bm\shots\flag64`,
  `C:\Modding\work\s2s\light_lab\shots\flag64`, `C:\Modding\work\s2s\light_lab_wm\shots\flag64`.
- Not changed in the build: these rooms still get the converted lights alone (no fill rig) at the next build.

## What Lux does to Whiterun's interiors (2026-12-02, owner: "Could you just look at Lux and see if it teaches us anything"; verified from the data, not seen in game)
Lux 7.0 (Nexus 43158, the owner's download; plugins only, read in place: `C:\Modding\work\s2s\lux_study`). Its Lux.esp
lists "Lux - Resources.esp" as a master; the archive's "Lux - Master plugin.esm" loaded under that name resolves all
but 3 of its references. Dump: `SkyLightTwin lights <out.json> Whiterun <Skyrim.esm> <Update.esm> <Dawnguard.esm>
<HearthFires.esm> <Dragonborn.esm> ["Lux - Resources.esp" Lux.esp]` (new command; every light of every matching cell as
the load order leaves it, plus the cells' templates and image spaces in `<out>.records.txt`). Vanilla vs Lux,
Whiterun's 27 interiors:

- **Lux re-lights every room from scratch.** It disables 313 of the 328 vanilla lights and places 429 of its own (444
  live). In the Bannered Mare only 11 of its 26 sit within 1 m of a vanilla light's spot.
- **Ambient cut to a quarter, and grey.** Every room's template becomes a Lux one (Lux_LTHouse{Dark,Bright,Brighter}
  Low{North,South,East,West}): ambient 10 / 15 / 20 grey and directional 20 / 30 / 40 grey (vanilla
  WhiteRunIntLightingTemplate: ambient 57, 53, 49, directional 64, 73, 74). The compass word is the directional
  light's rotation (XY 80 - 180, Z 200 - 315), so each room's dim key comes from its window side.
- **Its contrast comes from one or two shadow spotlights per room.** Lux_FarmSpot* hang under the roof (7 - 16 m),
  point down, fov 90 (+/-50 per placement), 205 grey, shadowed; radius 1024 plus a per-placement offset gives
  9 - 60 m, fade 5 plus an offset gives 1 - 12. Fade x radius^2 per room (Lux / vanilla): Bannered Mare 465 / 395, Drunken
  Huntsman 604 / 202, Warmaiden's 3248 / 183, Dragonsreach 59615 / 2450, Jorrvaskr 45765 / 488. Lux takes light out of the ambient and
  puts it into a shadowing key light. That is the depth our fill rig lacks: our fill is many unshadowed omnis, and
  the lab measures it flatter than Skyrim.
- **Its warmth is in the flames' own colour.** Candles and fires are 255, 143, 43 with reach 3.6 - 4 m (vanilla candle
  254, 234, 152 at 1.8 m; fire 216, 170, 101); chandeliers 255, 173, 100. Window fills are beige 180, 167, 137 or grey
  158 at 2.9 m (vanilla WRWindowFill 205, 218, 217, cyan). Large windows 512 (7.3 m) warm 255, 216, 176 or cold 168.
- **Neutral image space.** Lux_ISHouses: saturation / brightness / contrast 1 / 1 / 1, eye adaptation strength 1, bloom
  0.6 (vanilla WhiteRunIntIS: 0.95 / 0.95 / 1.22, strength 3). Like our pinned exposure, the look is left to the lights.
- **Geometry as lighting:** 268 Lux_Shadow (Lux_plane.nif, a bare plane; supported hypothesis: invisible shadow
  casters for the key spots), 1,900 dust beams (FXAmbBeamDust: visible light shafts), and 60 window panels.

What it teaches (supported hypotheses for our converter, none measured in Starfield):
1. Depth comes from a shadowing key light, not from more fill. In Starfield a shadow spot with flag 64, hung high
   and pointing down, is the same tool (flag 64 works on shadow spots, verified; a down spot 6 m up spreads evenly,
   verified). One or two per room in place of part of the fill rig is the experiment: it should lower the black-share
   and floor-range gap (fill 0 - 2.5 % / 3.0 - 5.1 stops against Skyrim's 0 - 8 % / 3.3 - 6.3).
2. Window lights stay short and are not cyan. This agrees with the window-reach note above and with the Bannered Mare
   kitchen overshoot: the fill and the window lights should not both carry the daylight.
3. Warmth is a light colour, not a grade. This is the lever for the warmth gap (Bannered Mare 2.1 vs 4.0). Vanilla's
   warmth comes from its warm ambient (57, 53, 49) and contrast 1.22, so matching vanilla means keeping its colours. Lux shows
   how far a saturated flame colour goes.
4. Using Lux itself would mean converting its plugin layer (the exporter reads Skyrim.esm alone), its 1,900 beams and 268
   shadow planes, and re-shooting every Skyrim reference with Lux. Lux's permissions would need checking before
   anything built from it is shared.

## The Bannered Mare with Lux (2026-12-02)

Owner: "It should become Skyrims Lux but let's make it reversible". `make_skyrim_interior.py --lighting-overlay`
(fo4sf.lightoverlay, decisions.md 2026-12-02) laid Lux over the Bannered Mare: template Lux_LTHouseDarkLowSouth
(ambient 10 grey), image space Lux_ISHouses, 18 vanilla lights removed, 26 Lux lights added (2 shadow spots:
Lux_FarmSpot150 / 100, 6.6 / 5.1 m up, FOV 130 / 85, aimed along their local +X: nearly level, towards -y), 135 other
Lux references (shadow planes, beams, panels) not converted. Light lab `light_lab.ps1 -Work ...\light_lab_lux_bm
-LightingOverlay ...\lux_overlay.json`, the same two variants and camera spots as "Three more Whiterun rooms with flag 64".
Shots: C:\Modding\work\s2s\light_lab_lux_bm\shots\lux\ (grid_lux_bm.jpg; luxcmp.py measures them).

Median luminance in stops against **vanilla** Skyrim (no Skyrim-with-Lux reference exists yet), the Claude app's panel
masked out of every shot (top right, 22 % x 53 %: it was on screen for the Lux shots):

| Ours | Entrance | Room | Back | Upstairs | Mean abs | p90 / p10 (stops) | Warmth (R / B) |
|---|---|---|---|---|---|---|---|
| Skyrim, vanilla | 0 | 0 | 0 | 0 | 0 | 5.1 | 2.39 |
| vanilla, lights only | +0.39 | -1.59 | +0.30 | -0.22 | 0.62 | 4.0 | 1.85 |
| vanilla + fill | +1.02 | -0.13 | +0.82 | +0.27 | 0.56 | 4.2 | 1.80 |
| Lux, lights only | -2.71 | -7.14 | -0.68 | -7.75 | 4.57 | 8.7 | 4.47 |
| Lux + fill | -0.32 | -2.64 | +0.06 | -2.47 | 1.37 | 6.7 | 2.34 |

- **Verified** (in game): converted as it stands, Lux's lights leave the room far darker than vanilla Skyrim: the
  main room and upstairs near black with the lights alone (-7 stops), -2.5 with the fill rig; contrast and warmth well
  above vanilla's (the flames' orange).
- **Supported hypothesis** (the light model): Lux's room is darker than vanilla's in Skyrim too, before eye adaptation:
  the model's room mean 0.055 against vanilla's 0.238 (-2.1 stops). Our converted Lux room is 2 - 5 stops under that,
  so part of the dark is ours: Starfield's fixed exposure (no eye adaptation, light_scale 1 in the lab), the two key
  spots (aim along +X: supported hypothesis, 348 of Lux's 666 spots point down that way; lumens x the cone's share) and
  Lux's shadow planes left out.
- **Unresolved (then):** how bright Skyrim-with-Lux really is at these spots. Answered below.

### Against Skyrim with Lux (2026-12-02, owner: "Should we compare Skyrim with lux and our lux next?")

Lux installed in Skyrim (Lux 7.0's required "Lux - Main Files" + Lux Via 2.2's optional resource pack, no ENB light:
`Lux - Resources.esp` and its two BSAs; nothing optional), reversibly with `scripts/game/skyrim_mod.py` (manifest
C:\Modding\work\s2s\skyrim_mods\lux.json; OWNER-SETUP "What is where"). Skyrim shot at the same four spots from the
main menu (`lab_shots.ps1 -Game Skyrim`, shots\skyrim_lux\), and ours retaken without the Claude panel
(shots\lux_clean\; the Lux lab build unchanged: the real Resources file leaves the Bannered Mare's lights as they
were). Median luminance in stops against **Skyrim with Lux** (luxcmp3.py, the same crop and panel mask for every set;
no mask changes no row by more than 0.45):

| | Entrance | Room | Back | Upstairs | Mean abs | p90 / p10 (stops) | Warmth (R / B) |
|---|---|---|---|---|---|---|---|
| Skyrim + Lux | 0 | 0 | 0 | 0 | 0 | 4.5 | 2.05 |
| Skyrim, vanilla | +2.03 | +2.55 | +1.18 | +2.95 | 2.18 | 5.1 | 2.39 |
| ours vanilla + fill (Whiterun now) | +3.04 | +2.42 | +2.00 | +3.22 | 2.67 | 4.2 | 1.80 |
| ours Lux, lights only | -0.87 | -5.59 | +0.49 | -4.79 | 2.94 | 8.6 | 7.79 |
| ours Lux + fill | +1.70 | -0.12 | +1.23 | +0.39 | 0.86 | 6.8 | 2.33 |

- **Verified:** Lux makes Skyrim's Bannered Mare 2.2 stops darker (1.2 - 3.0 by spot), as the light model said
  (-2.1, supported hypothesis above). Its wood stays brown and warm; its dust beams show as light shafts.
- **Verified:** with the fill rig our Lux conversion lands on Skyrim-with-Lux in the open room and upstairs (-0.12 /
  +0.39); the two spots facing the inn's windows are 1.2 - 1.7 stops too bright and grey-white, the same window
  overshoot as the vanilla conversion ("Second room" above). Lights alone stay far too dark (-5 stops in the room).
- **Verified:** our Lux + fill has more contrast than Skyrim's (6.8 against 4.5 stops p90 / p10: bright flames and
  windows, dark corners) and reads greyer in the timber despite a similar warmth number.
- Next, in this order: the window lights' reach / level in small rooms (both conversions), then the contrast (the
  fill under the flames), then Lux's dust beams and shadow planes (135 references not converted).

## Window lights out of the fill (2026-12-03, owner: "Yes" to tuning the window lights in small rooms; verified, light lab)

Cause (verified from the lab's rig): the fill omnis (`lightmodel.starfield_rig` fill=True) are solved to **all** of
Skyrim's light at each floor / wall / ceiling point, while the converted Skyrim lights stay beside them, so where a
converted light already gives its share the fill gives it again. In the Lux Bannered Mare the fill's brightest omni
(3500 of 19750 lm) hung 1.7 m from a window light, 7520 lm of the fill within 2.5 m of the 9 window lights. The window
lights alone come within 0.5 stop of Skyrim there.

Change: `starfield_rig(fill_without_daylight=True)` solves the fill to Skyrim's light without its window lights
(light_role "daylight"; they stay converted). Lab variant `noday=1` (`noday=2`: without every omni light). Lux Bannered
Mare: fill within 2.5 m of a window 7520 -> 3353 lm. Stops at the four spots (shots\windows\, wincmp*.py; a retake of
the old fill reproduced the earlier in-game shots to 0.01 stop):

| Against | Variant | Entrance | Room | Back | Upstairs | Mean abs | p90 / p10 |
|---|---|---|---|---|---|---|---|
| Skyrim + Lux | fill 0.7 (as before) | +1.93 | -0.09 | +1.26 | +0.59 | 0.97 | 6.8 |
| | **fill 0.7, no window lights** | +1.50 | -0.08 | +0.58 | +0.57 | **0.68** | 6.5 |
| | fill 1.0, no window lights | +1.82 | +0.34 | +0.60 | +0.99 | 0.94 | 5.8 |
| | fill 0.7, no omni lights | +0.19 | -1.92 | +0.57 | -0.68 | 0.84 | 8.9 |
| | fill 1.0, no omni lights | +0.34 | -1.58 | +0.59 | -0.22 | 0.68 | 8.4 |
| Skyrim, vanilla | converted lights alone (in game until now) | +0.69 | -1.60 | +0.39 | -0.21 | 0.72 | 3.9 |
| | fill 0.7 (as before) | +1.34 | -0.16 | +0.96 | +0.32 | 0.70 | 4.1 |
| | **fill 0.7, no window lights** | +1.07 | -0.15 | +0.40 | +0.30 | **0.48** | 4.2 |

- **Verified:** the window wall (back) drops 0.4 - 0.7 stop to within 0.6 of Skyrim in both, the room and upstairs
  do not move: the fill no longer lights the windows twice.
- **Verified:** the kitchen (entrance) stays 1.1 - 1.5 stops bright. Leaving every omni out of the fill fixes it
  (+0.2 / +0.3) but drops the main room 1.6 - 1.9 stops, because the converted Lux key spots under-deliver there
  (lights alone -6): the kitchen's remaining overshoot is the fill doubling the hearth / flames. The next lever is the
  converted lights doing their own share in the room (Lux's key spots), then every omni can leave the fill.
- **In the build:** first `make_skyrim_interior.FILL_LIGHT_CELLS` gave WhiterunBanneredMare this fill (gain 0.7,
  ambient 15, tone 1.39, exponent 1, day / hearth 1, `fill_without_daylight`). Later the same day (owner: "not
  handcrafted per cell"; "Yes, make it automatic") it became `make_skyrim_interior.FILL`, the default for every
  interior (docs/ai/decisions.md 2026-12-03), Dragonsreach included; `--no-fill` takes it out.
  Not yet seen in the installed Whiterun build (needs `whiterun_interiors.ps1` with Starfield closed).

## The fill for every interior, checked in the Whiterun build (2026-12-03)

The fill (`make_skyrim_interior.FILL`, decisions.md 2026-12-03) now goes to every interior; the Whiterun build gave
all 26 rooms one (7 lights in Olava's / Ysolda's houses .. 259 in Dragonsreach). Installed build, the lab spots of
four rooms (lab_shots.ps1 -Tag build, `C:\Modding\work\s2s\whiterun_check\<room>`), against the vanilla Skyrim shots
of the lab (stops; mean of |stops|):

| Room | entrance | room | back | upstairs | mean | the lab before (same spots) |
|---|---|---|---|---|---|---|
| Bannered Mare | +1.72 | +0.27 | +0.52 | +0.91 | 0.85 | fill without window lights 0.48 |
| Dragonsreach | -0.94 | -0.08 | -1.30 | +0.14 | 0.61 | fill with window lights 0.32 |
| Warmaiden's (new) | -0.44 | -0.45 | +0.29 | +0.16 | 0.34 | lights only 0.97, fill 0.23 |
| Drunken Huntsman (new) | +0.37 | +0.33 | +0.30 | +0.72 | 0.43 | lights only 0.90, fill 0.61 |

- **Verified:** the two rooms that had only their converted lights before come out within 0.3 - 0.4 stop mean of
  Skyrim with the shared setting, about what their own labs gave.
- **Verified:** Dragonsreach's window side (entrance, back) is 0.9 - 1.3 stops dark; with the window lights in its
  fill it was +0.60 / -0.04 in the lab. **Supported hypothesis:** its converted window lights do not carry the big
  hall's daylight on their own, so leaving them out of the fill over-corrects in large rooms (the next rule to find).
- **Unresolved:** the installed Bannered Mare is 0.13 / 0.65 / 0.42 / 0.60 stops (back / entrance / room / upstairs)
  brighter than the lab's shots of the same fill. Not the exposure: light_lab.ps1 and riverwood_doors.ps1 pass the
  same values (min = max 4, compensation 0.5, brightness 0.75, adapt 0.1). The build differs by NPCs, items,
  furniture, exterior doors and main's merged PluginSpike.
- Warmth (red / blue of the mid-tones) stays below Skyrim's near fires: the Bannered Mare's room 2.12 vs 3.98,
  Dragonsreach's entrance 1.45 vs 1.85.

## Warmth: where Skyrim's orange goes (2026-12-03, owner: "have we investigated warmth" - "Investigate warmth")
Warmth = red / blue of linear sRGB (light_lab.image_stats: the mid-tones; "bands": each quartile of a frame's own
luminance, top 10 % last). Shots: `C:\Modding\work\s2s\whiterun_check`, `light_lab_dr\colour`, `light_lab_bm\shots\shadows`.
- **Verified: the fill is not it.** Every lab room's converted lights alone and with the fill have the same warmth
  (the Bannered Mare's main room 2.05 / 2.14; Skyrim 3.98); the fill only dulls the top 10 % (the Drunken Huntsman's
  room 4.57 -> 2.64).
- **Verified: part of the gap is Skyrim's grade.** WhiteRunIntIS (036ED2; the Bannered Mare, Dragonsreach, the
  Drunken Huntsman) is saturation 0.95, brightness 0.95, contrast 1.22 about the eye's average, which spreads warm
  pixels warmer; Warmaiden's DefaultImageSpaceDungeon (0A2687) is neutral (verified, IMGS CNAM / TNAM). Undoing it on the
  Skyrim shots (about the frame's mean display luminance: supported, the pivot is the adapted average) moves Skyrim's
  main-room 3.98 to 3.22 (2.70 - 3.59 for a pivot x2 / x0.5); most other spots land within 0.25 of ours. Copying the
  grade stays out (2026-11-21 decision: no screen filter).
- **Verified: the textures are not it.** 12 Whiterun colour maps (wood floors, beams, plaster, stone) converted are
  byte-faithful: the same mean luminance, red / blue and saturation as Skyrim's DDS.
- **Verified: one converted light keeps its colour.** The Skyrim twin's pads in Starfield (light_calib --spread --pads
  colour: the same wood floor, flag 64, the build's light settings and gel), red / blue in rings from the pool's centre
  out: hearth colour Starfield 4.33 -> 3.23, Skyrim 4.22 -> 2.60; white 1.74 -> 1.69 vs 2.07 -> 2.38; window 1.67 ->
  1.59 vs 1.96 -> 2.37. The hearth is as orange as Skyrim's; neutral lights come out about 0.35 cooler. (Model: the
  tone curve would make a warm light warmer in our range, not cooler - ruled out.)
- **Verified: the shape is what differs.** Skyrim's warmth rises with brightness (the main room ungraded: darkest
  quarter 1.76 .. top 10 % 5.13: fire-lit pools orange, the ambient dark cool); ours is flat (2.16 .. 2.27, top 3.03).
  The hearths: every WRFireLightShadow01 in the Bannered Mare, the Drunken Huntsman and Warmaiden's hangs 1.0 - 1.5 m
  over the floor, so shadow_aim makes it a shadow spot aimed at the ceiling plus a glow of 2.5 m at half its lumens
  (PluginSpike SHADOW_GLOW_*): the floor and walls round the fire lose the hearth's 7 - 8 m of orange light.
- **The Bannered Mare lab, three ways** (stops on vanilla Skyrim at kitchen / main room / back / upstairs; warmth
  main room; main room by band, darkest quarter .. top 10 %):

| variant | stops | mean | warmth | bands |
|---|---|---|---|---|
| now (hearth spots up, fill without window lights) | +1.07 / -0.16 / +0.40 / +0.30 | 0.48 | 2.13 | 2.16 2.07 2.17 2.27 3.03 |
| hearths as point lights (`shadows=1`) | +1.60 / +0.96 / +0.40 / +0.49 | 0.86 | 2.77 | 2.21 2.65 2.83 3.18 2.98 |
| hearths as point lights, fill = Skyrim's ambient share only (`noday=2:shadows=1`) | +0.87 / +0.23 / +0.32 / -0.50 | 0.48 | 2.89 | 2.12 2.64 3.02 3.39 4.23 |
| Skyrim (graded / ungraded) | | | 3.98 / 3.22 | 2.24 2.90 4.57 5.09 5.60 / 1.76 2.36 3.74 4.37 5.13 |

- **Supported hypothesis (one room):** the converted lights carrying their own light, the hearths as full point lights,
  and the fill only for Skyrim's ambient share puts the warmth back where the fire is (the top band 3.0 -> 4.2) at the
  same brightness error. Costs the hearths' shadows (the up spots); Skyrim's hanging shadow lights would stay spots
  only if the rule is "low shadow lights stay point lights" (SHADOW_LIGHTS is all-or-nothing today). Not yet tried on
  other rooms or in the build; Dragonsreach's hearth (WRFireLightNS) is no shadow light and its window side already
  wants more fill, not less.

### The low-hearth rule on three lab rooms (2026-12-03, owner: "Yes test it"; verified, light lab)
PluginSpike `SHADOW_LIGHTS hang` (lab `shadows=2`): only the hanging shadow lights become spots (aimed down); a low one
stays a point light with no glow. The fill target: `fill_without_daylight "low"` (lab `noday=3`) leaves out the window
lights and those low shadow lights, every other Skyrim light stays in it. Shots: `light_lab_wm\shots\warmth`,
`light_lab_dr\shots\warmth`, `light_lab_bm\shots\shadows` (tag `low`). Stops on vanilla Skyrim at the four spots:

| room | variant | stops | mean | warmth (main spot) | fill lumens |
|---|---|---|---|---|---|
| Bannered Mare | now (`noday=1`) | +1.07 / -0.16 / +0.40 / +0.30 | 0.48 | 2.13 | 53,356 |
| | ambient share only (`noday=2:shadows=1`) | +0.87 / +0.23 / +0.32 / -0.50 | 0.48 | 2.89 | 12,247 |
| | **low rule** (`noday=3:shadows=2`) | +0.90 / +0.38 / +0.40 / -0.23 | **0.48** | **2.87** | 22,479 |
| Warmaiden's | now | +0.29 / -0.44 / -0.45 / +0.16 | 0.34 | 2.31 (back) | 27,676 |
| | ambient share only, chandelier still a spot (`noday=2:shadows=2`) | -2.10 / -0.46 / -1.99 / -1.27 | 1.46 | 2.18 | 6,034 |
| | ambient share only, all point lights (`noday=2:shadows=1`) | -0.81 / -0.43 / -1.29 / -1.12 | 0.91 | 2.38 | 6,034 |
| | **low rule** | +0.29 / -0.44 / -0.44 / +0.15 | **0.33** | 2.31 | 21,547 |
| Dragonsreach | now | -1.15 / -0.58 / +0.28 / +0.34 | 0.59 | | |
| | ambient share only (`noday=2`) | -1.18 / -0.61 / -0.13 / -0.28 | 0.55 | | |

(Warmaiden's spots: back / entrance / room / upstairs; Dragonsreach has no low shadow light, so the low rule is "now".)
- **Verified:** the ambient-share fill does not carry: Warmaiden's converted candles and chandelier do not bring Skyrim's
  light on their own (1 - 2 stops dark). The low rule keeps each room's error and gives the Bannered Mare the fire's
  warmth back: its main room by band 2.28 2.70 2.96 3.32 3.86 (now 2.16 .. 3.03, Skyrim 2.24 .. 5.60): it rises with
  brightness as Skyrim's does.
- **Unresolved:** Warmaiden's main room stays flat (1.87 .. 1.77, Skyrim 1.61 .. 2.74) under every variant; its warm top
  band is not its hearth (out of those spots). Neutral lights ~0.35 cooler than Skyrim's (above) remain.
- In the converter: `make_skyrim_interior.FILL` (fill_without_daylight "low", SHADOW_LIGHTS hang) for every interior;
  `--no-fill` keeps the old spots. Not yet in the installed Whiterun build.

### The low-hearth rule in the Whiterun build (2026-12-03, owner: "Yes" to rebuilding; verified, installed build)
The Whiterun build with b8de2028 (FILL: SHADOW_LIGHTS hang, fill_without_daylight "low"), the same spots as "The fill
for every interior" above (`C:\Modding\work\s2s\whiterun_check2\<room>`), stops on vanilla Skyrim; warmth main spot:

| Room | entrance | room | back | upstairs | mean (before) | warmth room: Skyrim / before / now |
|---|---|---|---|---|---|---|
| Bannered Mare | +0.90 | +0.38 | +0.39 | -0.23 | **0.48** (0.85) | 3.98 / 2.12 / 2.89 |
| Dragonsreach | -0.94 | -0.08 | -1.30 | +0.15 | 0.62 (0.61) | 2.29 / 1.83 / 1.83 |
| Warmaiden's | -0.43 | -0.45 | +0.28 | +0.15 | 0.33 (0.34) | 1.77 / 1.84 / 1.85 |
| Drunken Huntsman | -0.04 | -0.01 | -0.03 | +0.65 | **0.18** (0.43) | 2.15 / 2.09 / 2.35 |

- **Verified:** the Bannered Mare in the build now gives its lab's numbers (0.48; the build's 0.85 before was the
  unresolved lab-vs-build gap: gone with the hearths as point lights, cause still unresolved). The Drunken Huntsman,
  whose hearth is also low, comes within 0.05 stop of Skyrim at three spots and warmer at all four (back 2.17 -> 2.49,
  Skyrim 2.75). Dragonsreach and Warmaiden's are unchanged, as in the lab.
- Still open: Dragonsreach's window side (-0.9 / -1.3), Warmaiden's flat warmth, neutral lights ~0.35 cooler.

### Six more Whiterun rooms in the installed build (2026-12-03, owner: "can you check some of the other interiors like we have for the others")
The installed build of bd8ebaff, new camera spots from each room's own export (light_lab.camera_spots; Jorrvaskr, the
Temple, the catacombs and the Underforge have no upper storey), vanilla Skyrim (Lux taken out with skyrim_mod.py for the
shots and put back, 121 files) against `lab_shots.ps1 -Tag build`; `C:\Modding\work\s2s\whiterun_check3\<cell>`
(measure.json, grid_more_rooms.jpg). Stops on vanilla Skyrim; warmth (red / blue of the mid-tones) Skyrim / build:

| Room | entrance | room | back | upstairs | mean | warmth entrance | warmth room |
|---|---|---|---|---|---|---|---|
| Temple of Kynareth | -0.22 | +0.13 | +0.15 | | **0.17** | 1.69 / 1.65 | 1.57 / 1.47 |
| Hall of the Dead catacombs | -0.03 | +0.44 | -0.96 | | 0.48 | 2.17 / 2.20 | 2.39 / 2.83 |
| Underforge | +0.62 | +0.55 | +0.49 | | 0.55 | 1.59 / 1.42 | 1.67 / 1.42 |
| Jorrvaskr | -0.53 | -0.58 | +0.62 | | 0.58 | 3.64 / 2.23 | 4.22 / 2.63 |
| Belethor's | -1.27 | -0.26 | -1.56 | -0.47 | 0.89 | 2.56 / 1.47 | 1.97 / 1.68 |
| Breezehome (not comparable) | -0.01 | +0.28 | -0.44 | +2.55 | (0.82) | | |

- **Verified:** the Temple (big daylit hall, no fire) is within 0.22 stop at every spot, colour included.
- **Verified:** Jorrvaskr's fire pit lights Skyrim's hall orange (warmth 3.6 - 4.2); ours is 0.5 stop darker and much
  less warm (2.2 - 2.6). The fire pit is a low hearth, so since bd8ebaff it is a point light without the fill: the
  warmth gap of "Warmth" above, now in the room where it shows most.
- **Verified:** Belethor's window side is 1.3 - 1.6 stops dark (entrance, back look at the windows), the room middle
  -0.26: the same window-side shortfall as Dragonsreach. **Supported hypothesis:** one cause for both, the window
  lights left out of the fill (fill_without_daylight) not carrying Skyrim's daylight on the walls.
- **Verified:** the Underforge (a cave, no windows) is 0.5 - 0.6 stops bright everywhere and flatter: Skyrim's light
  shafts from the ceiling and the dark rock between them become an even grey. **Supported hypothesis:** the fill's
  ambient (15) is too high for caves; a cave rule from the cell's own data (no windows, rock) is the converter-side fix.
- **Verified (in game), unresolved cause:** in the catacombs, Skyrim's floor candle clusters
  (`Clutter\Ruins\RuinsFloorCandleLampSmOn.nif`, `RuinsFloorCandleLampMidOn02.nif`; 15 near the back spot) show as flat
  white-yellow glowing wax with no flames. Their glow raises the room spot (+0.44) and the warmth (back 2.32 / 3.80).
- **Verified, not a lighting result:** vanilla Skyrim's Breezehome is unfurnished with a cold hearth until it is bought:
  379 of its 465 placed references have an enable parent (the purchase and decoration markers), and the converter
  places them all, so the build is the furnished house with a fire. Its numbers compare different rooms.
- Shooting note: Skyrim's console got out of step on the second or third `coc` of a session (a long load, then a
  tutorial box or a book); one fresh Skyrim per room avoided it, and in the catacombs draugr hit the player before
  `tgm` (CocWaitMs 16000 there).
