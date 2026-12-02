# Lit shapes that glow: Skyrim's Own_Emit -> Starfield's ColorEmissive (2026-11-29, Claude)

Why: the owner's same-spot pair in Warmaiden's (docs/interior/lighting-model.md, "Owner's same-spot pair in
Warmaiden's"): Skyrim's window glass +1.86 stops over the picture's median, ours +0.57. The glass is shape 3 of
`Architecture\WhiteRun\WRInteriors\WRIntWallStr01WinB.nif`: a lit shader with Own_Emit and an emissive colour. Until
now the converter gave lit shaders no emission; only fires and water effects glowed.

## Skyrim (what the glow is)
- **Verified** (skyrimnif.emissive / shader_info on the NIF): WinB's glass is a BSLightingShaderProperty of shader type 1
  (environment map), SLSF1 A2400380 (Own_Emit 0x400000 set), SLSF2 00008021 (no Glow_Map), emissive colour
  (0.882, 1, 1) x multiple 1.5. Textures WRWindows01 (+ _n, _g, ShinyGlass_e, WRWindows01_em). Its glass UVs sample
  a part of the atlas averaging sRGB (64, 60, 50).
- **Verified** (the survey below): Own_Emit alone means nothing. Skyrim sets it on nearly every lit shape, with a black
  emissive colour. So what glows is Own_Emit **and** colour x multiple > 0.
- **Supported hypothesis** (Skyrim Community Shaders' Lighting.hlsl, main branch, read 2026-11-29. The parts after
  about 80 kB of the file were read only as a summary): the glow map (slot 2) is sampled only when the lighting technique
  is Glowmap (the "glow" shader type, 2), not because of SLSF2 Glow_Map. `emitColor *= glowColor`, then
  `diffuseColor += emitColor`, then `color += diffuseColor * baseColor`. So the glow is **albedo x emissive colour x
  multiple (x glow map)**, in Skyrim's gamma-space units of light. EmitColor in the constant buffer is taken to hold the
  multiple already (not checked in the engine).
- So WinB's `_g` texture is not read by Skyrim (environment-map technique), and the whole glass glows at albedo x 1.5.
  WinA's glass (type 2, glow) glows through its `_g` mask at x 2.0.

## Starfield (what can glow)
All **verified** from the owner's ContentResources.zip and Starfield - Textures*.ba2, 2026-11-29:
- `Materials/Layered/ShaderModels/ColorEmissive.mat` is the lit single-layer shader model with emission:
  ShaderModelComponent "ColorEmissive", EmissiveSettingsComponent enabled (defaults: LuminousEmittance 139.243,
  clip 0.275, exposure offset -0.475), the Layered emissivity off, and a white slot-7 texture replacement.
- 554 vanilla materials with an enabled root EmissiveSettingsComponent resolve to it (317 with an emissive texture in
  slot 7). Another 348 resolve to 1LayerStandardDecalEmissive, 56 to 2LayerStandardEmissive and the rest to the
  vegetation, terrain and 3-layer variants.
- A plain child, `Materials/Actors/ModelA/ModelA_Industrial_01/ModelA_Indutrial_crates.mat`: root parented to
  ColorEmissive.mat; the layer, material, texture set, UV stream and blender parented to the shader model's own objects.
  Slots 0 colour, 1 normal, 3 rough, 4 metal, 5 AO, 7 `Crates_emissive.dds`. The slot-7 replacement is disabled.
  EmittanceSettings: LuminousEmittance 500, clip 0, exposure offset 0. AdaptiveEmittance is not set (the model's
  default, false).
- Emission is emissive texture x EmissiveTint x LuminousEmittance. Of the vanilla materials that set
  AdaptiveEmittance, 308 of 310 set it true. Common non-adaptive LuminousEmittance values are 50 - 300 (neon panels
  200 - 800).
- Vanilla `_emissive.dds` textures are BC1_UNORM_SRGB: 151 of 151 sampled.

## The translation (skyrimconvert, convert_material.build_emissive_mat)
- A shape glows when skyrimnif.emissive returns something: Own_Emit plus a non-black colour x multiple. The glow map
  is used only for shader type 2.
- **Emissive texture** `<stem>_emissive.dds`, BC1 sRGB: the Skyrim diffuse (x the shape's vertex-colour tint)
  x the glow map. The two are multiplied in gamma space, as Skyrim does without linear lighting.
  One texture per diffuse, glow map and tint: materials that differ only in colour or multiple share it.
  The colour texture cap applies to it.
- **Tint and emittance**: colour x multiple is linearised per channel as the light model linearises Skyrim's seen
  light (x^2.2 up to 1, linear above). LuminousEmittance = the largest channel x EMIT_SCALE, and the tint is the
  channels divided by it. EMIT_SCALE is `lightmodel.physical_env_scale()` (20.1 today): the luminance a white surface
  gets per linear unit of Skyrim light from our matched point lights. This assumes Starfield's lumens and
  LuminousEmittance (nits) are physical (**supported hypothesis**). With it, the glow sits against the room's lights
  as Skyrim's does. AdaptiveEmittance false: a fixed brightness that the eye adapts around, as Skyrim's.
- Names: a glowing shape's material gets `emit:<colour>x<multiple>[|glow:<map>]` in its identity, so a name of its
  own. Shapes without a glow keep their names exactly (tested).
- Cutouts keep their opacity and threshold. The vertex-alpha bands (_threshold_material) of a glowing cutout (candle
  wax) glow too.
- Alpha-blended decals with a glow (the alchemy bench's glass, x6) stay plain, counted in
  `stats["emissive_decals_skipped"]`. Vanilla's 1LayerStandardDecalEmissive is the candidate for them.
- If emission fails (missing glow map, ...), the plain material stays: `stats["emissive_failed"]` and
  `material_errors[...|emissive]`.
- `conv.lit_emission = False` turns all of this off (the materials as before).

## Survey: what starts glowing (verified; every model the exports place, every lit shape, 2026-11-29)
Whiterun's interiors batch (`C:\Modding\work\s2s\whiterun_interiors\exports\*.json`, 26 cells, 1,045 models):
2,423 lit shapes carry Own_Emit, and **88 shapes in 68 models** have a colour:
- Whiterun's interior windows, 37 shapes: WRWindows01, colour (0.882, 1, 1) or white.
  - Most are glow type with the `_g` mask, x 2.0 (x 1.5 in Dragonsreach's castle walls).
  - Seven are environment-map type without a mask, x 1.5: WinB, Jorrvaskr's, the shack alcove.
- Candles, 36 shapes (3 of them on the enchanting bench): Candles01 (1, 0.804, 0.463) x 0.87 - 1.9,
  alpha-tested 227; HornCandles01 x 1.
  Glazed candles, sconces, candlesticks, ruins lamps, the catacomb hall's x 4.
- The enchanting bench: runes (0, 1, 1) x 10 through a glow map, and its candles.
- Small items: chaurus eggs, deathbell, spriggan taproot, daedra heart, ectoplasm, sap, fire salts, soul gems x 0.47,
  Barenziah's jewellery box.
- The alchemy bench's glass (x 6): alpha-blended, so not translated (see above).

Whiterun's exterior (`C:\Modding\work\city_whiterunworld\export.json`, 339 models): **41 shapes in 27 models**.
These are the houses' windows (WRWindows01) and wood lattices (WRWoodLattice01), all glow type with a mask at x 2.5,
plus a few candlesticks and the Skyforge's hot iron. These glow on the city's next reconvert. A fixed emittance of a
few tens of nits is lost in daylight and shows at night (supported hypothesis, not seen in game).

Other converter users (gear, items, weapons) get the same rule. Skyrim's weapons in the batch have Own_Emit with
black colours, so they do not glow.

## Real-data check (offline, not in game; scratch staging)
SkyrimConverter.convert_nif on WRIntWallStr01WinB, WRIntWallStr01WinA and SilverCandleStick01: 3 emissive materials,
no errors, 5.4 s.
- WinB's glass: emittance 30.1, tint (0.882, 1, 1). Its emissive texture is its diffuse (glass region sRGB 64 / 60 / 50,
  linear 0.06 / 0.054 / 0.043).
- WinA's glass: emittance 40.2 through the mask (glass region sRGB 27 / 27 / 26).
- The candle wax: emittance 22.9, tint (1, 0.724, 0.215): orange.

## Expected in game (model, not seen)
- WinB's glass emits about 0.055 x 30 = 1.6 nits on top of its light, near neutral to slightly warm (r / b about 1.2).
- Relative to the room this is Skyrim's ratio, if the room's median sits where the light model puts it. The glass
  should come out about +1.9 to +2.4 stops over the median: Skyrim's +1.86, plus the window fill that already
  over-lights that wall in ours.
- If it reads too dim or too bright, EMIT_SCALE is the one number to move. The owner's same-spot pair decides.
- The next build reconverts every model, as any change to the converter modules does (checkpoint signature).
  Shapes without a glow come out unchanged.

## Dragonsreach: the glow measured, x30 (2026-12-01, owner: "Start with the window glass glow"; verified, light lab)
Dragonsreach's light lab (`light_lab.ps1 -Cell WhiterunDragonsreach`), the entrance spot, the castle windows
(`wrintcastlewallstrwin01` / `...double`, material `wrwindows01_07c68356`: emittance 16.08 at the physical scale):
- **At the physical scale the glass is no brighter than with no glow at all** (window area sRGB 83 vs 85). Skyrim's
  panes are near white and cyan: the brightest cool pixels sRGB p90 203, top 2 % (222, 248, 246); ours p90 93.
  The "Expected in game" model above is off by about 30x in our exposure.
- **`skyrimconvert.EMIT_GAIN` = 30** (emittance 482): p90 197, top 2 % (206, 211, 212). The brightness matches
  Skyrim's; ours is a neutral white where Skyrim's is slightly cyan.
- Candle wax now glows warm yellow (seen in the Bannered Mare, not measured against Skyrim).
- Shots: `C:\Modding\work\s2s\light_lab_dr\shots\{skyrim,glow,glow30}_entrance.png`.
- **In game (verified, 2026-12-01, `C:\Modding\work\s2s\light_lab\dr\glass_*.png`, SkyrimWhiterun.esm built with
  EMIT_GAIN 30):** the entrance's window glass p90 197 (the lab's 197, Skyrim's 203); the room's medians unchanged
  (+0.35 / +0.41 / -0.26 / -0.50 stops).
