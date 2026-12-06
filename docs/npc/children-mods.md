# Children: which Skyrim child mod to convert from (2026-11-17)

Owner: "skyrims children are quite ugly, if we were gonna convert children in game it should be based on one of
these". Read here, for the format only (files unpacked outside the repo, nothing run from them): SkyChild 3.1
(Nexus 128779), RS Children Overhaul 1.1.3 + hotfix 1 (Nexus 2650), Realistic RS Children 4.5 + 4.7 update
(Nexus 39359). Facts below are **verified** from their files (our BSA / NIF / plugin readers) unless labelled.

| | RS Children Overhaul | Realistic RS Children | SkyChild |
|---|---|---|---|
| What it is | Skyrim's child races rebuilt: kids' skeletons (per sex), own head, hairs, eyes, brows, face marks, children's clothes; NPC faces | face-only overhaul ON TOP of RS Children Overhaul: a new face per child (freckles, moles, red noses), hair colours from the parents | standalone: four child races of its own (SkyChildNordRace ...), own skeletons, bodies, high-detail heads, clothes |
| Files | RSkyrimChildren.esm (8 RACE, 96 HDPT, 27 ARMO / 31 ARMA, 13 OTFT), RSChildren.esp (4 variants), 2 BSAs | RealisticRSChildren.esp (45 NPC_, 42 HDPT), 50 FaceGen meshes, 47 face textures, hair textures | SkyChild.esp (5 RACE, 43 NPC_, 17 HDPT, 19 ARMO / 24 ARMA), one BSA (457 MB unpacked, 454 textures) |
| Needs | Skyrim + Hearthfires + Dragonborn | Skyrim + DLC, USSEP, RS Children Overhaul, KS Hairdos (its hair head parts point at `KS Hairdo's\*.nif`, not shipped) | Skyrim + DLC only |
| Children with baked FaceGen | 44 (39 Skyrim, 4 Hearthfires, 1 Dragonborn) | 46 (41 / 4 / 1) | 44 (39 / 4 / 1) |
| Dorthe 013477 / Frodnar 01347E | both | both (race NordRaceChild 02C65B, height 1.0) | both (race SkyChildNordRace, skin ARMO of its own, no head parts: head from the race / FaceGen) |
| Head mesh (base for our face fit) | `ranaline\character assets\childhead.nif`: shape 'FemaleHead', 996 vertices / 1,706 triangles = Skyrim's adult female head topology | the same RS head | `skychild\malehead.nif` / `femalehead.nif`: 3,832 / 3,662 vertices (custom) |
| Races | overrides of the vanilla child races (Nord / Imperial / Redguard / Breton + vampires), skeletons `skeletonkids.nif` / `skeleton_female_kids.nif`, height 0.8 | the RS ones | new races, `skychild\skeleton.nif` / `skeleton_female.nif`, height 0.8 |

## What it means for our converter
* Faces: facefit takes FaceGen head minus the NPC's base head (same topology) and carries the difference onto
  Starfield's head through a geometric alignment (nearest vertices), so any of the three works once its base head is
  read. RS's base IS Skyrim's adult female head layout, the case the adult pipeline already handles; SkyChild's
  custom heads need nothing new in principle (supported), only a first check of the alignment.
* Starfield's child heads share the adult head's topology (races-roadmap I2), so the transfer target is known either
  way; body and skeleton come from Starfield's ChildRace (the mods' skeletons only matter for fitting their clothes).
* Hair: npc_hair converts each NPC's hair head-part MODL. Realistic RS Children's hair parts point into KS Hairdos
  (not in the mod: needs KS Hairdos installed, or the hair shapes taken from the FaceGen NIF, where they are baked in
  verified: e.g. Dorthe's 'MellowDUPLICATE001', 23,628 vertices). SkyChild's NPCs have no hair head parts: hair is
  only in the FaceGen NIF (SkyChildHairFemale ...), so the same FaceGen route is needed there.
* Load order: our Skyrim side reads Skyrim.esm (+ --skyrim-overrides for loose hair files). Any of these needs the
  mod's plugins (overrides over Skyrim.esm, later wins), BSAs and loose files read too: races-roadmap K ("build from
  the user's load order") for the Skyrim side.
* Clothes: RS Children Overhaul and SkyChild both bring children's clothes (outfits on the child body); Realistic
  RS Children uses RS's.

## Decision (owner, 2026-11-17): Realistic RS Children
Converted children take Realistic RS Children's faces over RS Children Overhaul's heads, races and clothes.
Plan, in order:
1. Skyrim load order on our Skyrim side: `--skyrim-mod <folder>` (repeatable, in load order): each folder's plugins
   override Skyrim.esm's records (later wins, FormIDs through each plugin's master list), its BSAs and loose files
   win over Skyrim's archives (as --skyrim-overrides does for loose files). Here: RS Children Overhaul (core +
   "Non Playable - USSEP" RSChildren.esp, the variant Realistic RS Children is made against: it lists USSEP as a
   master), then Realistic RS Children 4.5, then its 4.7 update. USSEP and KS Hairdos need not be read: no record we
   convert needs them (supported; the hair comes from the FaceGen NIF, step 3).
2. S2S_<Race>ChildRace per Skyrim child race over Starfield's ChildRace (races-roadmap I2 step 2), and face_fit for
   child NPCs: base head = the RS child head (Skyrim's adult female layout), FaceGen = Realistic RS Children's.
3. Hair from the FaceGen NIF's hair shapes (not the KS Hairdos head-part meshes).
4. Children's clothes from RS Children Overhaul's outfits; then voices and packages (races-roadmap I2 steps 5-7).
First target: Dorthe and Frodnar in Riverwood.

## Built 2026-11-19: step 1, Skyrim with mods over it
src/fo4sf/skyrimload.py (tests/test_skyrimload.py): LoadOrder(skyrim data, [mod folders]) reads Skyrim.esm, the
vanilla masters the mods name that are in Data, then each folder's plugins; one FormID space (top byte = index in
the order, Skyrim.esm 0), each plugin's FormIDs mapped through its masters, the last plugin's version of a record
wins (FormID fields of NPC_ / HDPT / RACE / OTFT / ARMO / ARMA rewritten: FID_FIELDS); FaceGen paths by the plugin
that defines the NPC; assets: the mods' BSAs after Skyrim's, their loose files over everything (case-insensitive).
face_fit takes `--skyrim-mods-dir <MO2 Skyrim mods> --skyrim-mod <folder>` (repeatable, in load order).
child_faces: a child's base head is its race's Face head part (child_faces.base_head_path), so RS's races use RS's
child head.
Checked on the mod files here (verified, with a stub Skyrim.esm): with RS Children Overhaul (core + Non Playable -
USSEP RSChildren.esp), Realistic RS Children 4.5 and 4.7: Dorthe and Frodnar come from RealisticRSChildren.esp on
NordRaceChild (RSChildren.esp's version: Face part 0RCOChildHeadNord, ranaline\character assets\childhead.nif from
RSChildren.bsa, 996 vertices); their FaceGen heads (loose in Realistic RS Children, under Skyrim.esm) have 996
vertices; their hair parts are KS Hairdos meshes (Mellow, Chain Reaction: not shipped, step 3); eyes and brows from
RSkyrimChildren.esm.
Next: the owner's face_fit run with Dorthe and Frodnar (OWNER-SETUP 7k), then hair from the FaceGen NIF (step 3).

Owner's first run (2026-11-19, verified from its output): load order Skyrim, Update, Dawnguard, HearthFires,
Dragonborn, RSkyrimChildren.esm, RSChildren Patch - BS Bruma.esp, RSChildren.esp, RealisticRSChildren.esp (BS
Bruma's masters and USSEP not loaded); Dorthe / Frodnar fitted on RS's child head (996 vertices). But their FaceGen
heads carry a near-identity skin transform where RS's child head carries the head bone's (120 units up), so in model
space each face sat 120 units below its base (checked on the mod files). Fixed: the FaceGen's mesh-local points go
through the BASE head's matrix (child_faces.facegen_points); the faces then differ from the base by 0.57 / 0.43 units
rms (Dorthe / Frodnar), about 9 / 7 mm. The fit cache now keys adults without the child code (a child change refits
only children).


## Built 2026-11-19: step 3, hair from the FaceGen NIF; the child skin tone by lightness
Owner's in-game check after the fix (verified): Frodnar is child-sized with his own face, but wears the template
child's curly hair and outfit, and his skin is darker than Realistic RS Children's Frodnar (owner's Skyrim
screenshot: fair skin, blue eyes, blond chin-length hair, grey tunic).

Hair (scripts/npc/child_hair.py, face_fit.add_child_hair_files; tests/test_child_hair.py). Verified on the mod
files: a FaceGen NIF holds every head part as a shape named after the part's EditorID (Frodnar:
0ChainReactionDUPLICATE001 + its HL copy + 0_HAIRLINE_Male_Human_CurlyScalpDUPLICATE002; Dorthe: 0MellowDUPLICATE001
+ HL + 0_HAIRLINE_Female_Human_StraightDUPLICATE001), in model space with an identity skin transform, in the same
space as the FaceGen face taken through the base head's matrix (hair z 115..133 units over a face at 110..132).
So a child's hair = the shapes named after its hair head part and that part's extra parts, placed by the child's
own face alignment (Skyrim model -> Starfield child model: a scale and shift; checked exact on Frodnar's NIF), then
skyrim_hairs.build_part with the vanilla Skyrim hairs' settings (no hairline lift / volume / drape: the hair was
made for this head; KS's HL copy dropped, cards outward, followed and pushed out against the child's baked head,
Starfield's hair shader, _facebones twin from the template child hair's twin), on Starfield's child skeleton
(Actors\Child\CharacterAssets\skeleton.nif). Written as S2S_ChildHair_<EditorID>, a copy of the template child's own
hair head part; the colour is the NPC's Skyrim hair colour matched to a Starfield name (as the adults). Packed as
S2SFaceTest - Main.ba2 / - Textures.ba2. Needs --texconv; without it the children keep the template's hair
(reported). Rebuilt every run (not in the fit cache).
Textures: Realistic RS Children ships only 5 KS Hairdos textures (Bourbon, Dune, Fusion, North, Sabrina; verified);
Chain Reaction, Mellow and the KS hairline scalps come from KS Hairdos (SSE: Nexus 6817; the SMP version and
retextures use the same texture paths), added with --skyrim-mod. A child whose textures are missing keeps the
template's hair and the report says which file.
Unverified until the owner's run: that the child skeleton's C_Head matches the child head mesh's space (the report
gives C_Head and each hair's fit gaps), that Starfield's child hairs have a _facebones twin to copy (reported under
child_hair.facebones), and how the hair looks.

Skin tone: Frodnar's Skyrim skin (tint 183,156,145) gives STON 2 on the adult scale, child tone 0 (the lightest of
three), and Dorthe's 0 too; but Starfield's adult tone slots are not in brightness order (races.md 2026-11-11), so
slot 0 need not be the lightest child tone (supported hypothesis for the darker skin). face_fit now orders
ChildRace's body tone group's textures by median lightness (child_hair.child_tone_slots, the BSTT string of the
sex -> its AVMD's VNAM textures) and gives each child the slot of its rank; faces.json: child_skin_tones and each
child's child_tone.
Owner's run 2026-11-19 (verified from faces.json): load order with KS Hairdos SMP, the Salt and Wind retextures and
Realistic RS Children 4.5 from C:\Modding\work\child mods. Dorthe's hair built (Mellow + its straight hairline, the
HL copy dropped; Skyrim HairColor06Auburn -> Starfield "Amber"; median gap to her baked head 8-16 mm by region,
Skyrim's own 13-20 mm). The template hair whose _facebones twin was copied is Human_Female_Hair_Bob (Bob_F, an adult
hair worn by the template child COM_Quest_Sona); Starfield's child skeleton has C_Head where the adult one has it
(0, -0.0018, 1.6323 m), so the adult face-bone frames fit. Frodnar's was skipped: KS Hairdos SMP has no
textures\ks hairdo's\hairline\scalp.dds (his scalp layer). Now a layer whose texture is missing is left out
(faces.json hair.left_out) and the hair built without it; only a missing hair texture keeps the template's hair.
Skin tones: ChildRace's body groups (Child_Male_Body_Skin_Tones / Child_Female_Body_Skin_Tones, the same three
textures) by median: slot 1 (164,126,103), slot 0 (139,109,82), slot 2 (79,65,49), so slot 0 was the middle one
(the darker skin seen on Frodnar); both children now STON 1.
Correction (owner, 2026-11-19): that run's KS textures came from KS Hairdos SMP plus the Salt and Wind retextures
(and VIGILANT - Alessia Replacer), which the search took because they hold textures\KS Hairdo's - not asked for.
Realistic RS Children is made against the regular KS Hairdos SSE; the search now takes only that, its .7z unpacked
in C:\Modding\work\child mods and found by its plugin (no retextures, no SMP repack).
Owner, 2026-11-19 (in game, KS Hairdos SSE build): "Is Frodnar using a black ethnic template? His features seem
that way." His test NPC copied EncChild01Template, picked by EditorID alone; the face skin (Dermaesthetic layer)
comes from the template, and the adults' templates have been picked by face skin ethnicity since 2026-11-12, the
children's not. Now child_faces.pick_child_template prefers (owner, same day: "all children should get the european
face style because skyrim's sliders work on the default european looking base"; every race, Redguard too) templates whose face layers name european, then ones naming none; faces.json lists
every child template with its face skin (child_templates) and each child's (test_npc.face_skin). Unverified: how
Starfield's child face textures are named (the regex looks for european / african / asian anywhere in them). The
rest of the look is the head: Starfield's Child_Head_Boy plus only Frodnar's difference from RS's base child head.
Owner's faces.json after that (2026-11-19, verified): none of the 22 vanilla child templates (11 per sex:
EncChildFaceM01-06 / F01-06, EncChild01Template, HT_GenericKid_M01 ...) has a face layer at all, so the template's
face skin is not what made Frodnar look African; the template pick by ethnicity stays (harmless) but decides
nothing. What a child's face is made of is then its head part (ours: Child_Head_Boy + his own difference), its STON
and the race's face tone textures. faces.json now lists each child template's STON, hair colour and head parts
(how vanilla children differ from each other: perhaps a face head part of their own) and ChildRace's face tone group
(FSTT) next to the body one (the face's slots may run another way than the body's). Frodnar's hair colour came out
HairColor01PlatinumBlond -> "Platinum" (same name), measured (117, 90, 61), a light blond; in game his hair read
grey-white: unresolved (Dorthe's "Amber" shows whether a child's hair takes its colour at all).
Owner's childlooks (2026-11-19, verified): the 22 vanilla child templates carry no face head part, no face layer
and no face field at all (only MRSV on the two audio-only ones); they differ ONLY by STON (0 / 1 / 2), hair head
part and hair colour (e.g. EncChildFaceM01 / HT_GenericKid_M01: STON 2, Afro_Curls, Brown; EncChildFaceF03 / F06:
STON 1, Bob, Platinum). So every vanilla child wears the race's one child head, and its ethnic look is the face
tone of its STON plus its hair. ChildRace's FSTT string (SimpleGroup_FaceSkinTones_Child_Female) matched no AVMD by
EditorID / TNAM / YNAM: the lookup now tries every text field and else lists the child AVMD EditorIDs.
--child-controls: each child also as copies with Starfield's own child head (our Face part left out) and with its
head at STON 0 / 1 / 2, to tell in game what the head shape does from what the tone does.
Owner's survey of every ChildRace NPC (2026-11-19, verified, 45 listed): the generic children (EncChildFace*,
LvlChild*, colonist / tourist kids) have no face head part and no face layer - only STON, hair and hair colour.
Cora Coe has head parts of her own (Human_Child_Head_CoraCoe, her own brows and lashes). Three children carry a face
skin layer, all with ADULT Dermaesthetic textures: UC_NA_BobbyKatz (European_Male_Md1_Sk1, STON 0),
UC_NH_SylvieMunich (European_Female_md1_Sk1 + ComplexionMask1 Blemishes_FullFace2, STON 0) and UC_CY_TayeImani
(European_Male_yo1_Sk3, STON 2); with it come MNAM / NNAM / VNAM, which the others lack. So a generic child shows the
race's default face skin, and a child can wear an adult European face skin. Built: our children take Bobby Katz's /
Sylvie Munich's face layer block (child_faces.FACE_DONORS, with_face_block: TNAM QNAM INTV MNAM NNAM VNAM, placed
where the donor has it); --child-controls adds NoFaceSkin (without it) next to VanillaHead / Tone0-2. ChildRace's
FSTT names a complex group listing SimpleGroup_FaceSkinTones_Child_Female: the tone report now follows it.
Unverified: what MNAM / NNAM / VNAM hold, and whether the layer changes a child's face in game.
Child face tones (owner's run 2026-11-19, verified): ChildRace's FSTT -> SimpleGroup_FaceSkinTones_Child_Male /
_Female, textures female_child_01_head(_sk2 / _sk3)_color.dds for both sexes, medians slot 0 (189,143,115), 1
(172,126,98), 2 (106,74,57): the face's slots run lightest-first, the body's do not (1, 0, 2). One STON picks both:
STON 1 gives face (172,126,98) with body (164,126,103), a match; STON 0 a much lighter face (189,143,115) on a
darker body (139,109,82). So the lightest child stays STON 1 (as vanilla's blonde girls EncChildFaceF03 / F06).

## 2026-11-19: the face transfer is what distorts the children (owner, in game)
Owner's control NPCs: only "VanillaHead" (Starfield's child head with the European face skin, Frodnar's hair) looked
decent; with Frodnar's transferred face (any tone) he read African - broad nose, wide cheeks, heavy features. So the
transfer, not the template / skin / tone. Rendered here from the mod files (verified): RS Children Overhaul's base
child head has ADULT proportions (adult nose and jaw; it is Skyrim's adult female head layout), and Realistic RS's
Frodnar is a real child's face, so "FaceGen minus base" is mostly "make an adult face a child's" (front mean 5 mm,
max 17 mm); added onto Starfield's head, which is already a child's, and with the two heads 8.5 mm rms apart after
the alignment, the moves land beside the features they belong to (supported hypothesis for the distortion).
Owner's choice: option 2 for the long run - line the features up (eyes, nose, mouth, chin) and carry the child's own
shape over rather than its difference from an adult-proportioned base.
Tool: --preview-npc <EditorID> (or --preview) on a child writes faces_preview/<EditorID>_child.png (solid renders,
facepreview.render: the Skyrim FaceGen head placed by the alignment, Starfield's child head, ours; front /
three-quarter / side; the moves as heat) and <EditorID>_child.npz (Starfield's head mesh-local + node + triangles,
Skyrim's base and FaceGen heads in Skyrim model units + triangles, the alignment, the moves), so fitting changes can
be tried and drawn outside the game.

## 2026-11-19: option 2 built - the child's own shape, feature by feature (fo4sf.childshape)
`face_fit --child-shape-npc Frodnar` (repeatable; other children keep the difference transfer; Dorthe not yet,
owner). Tried and drawn here on the owner's Frodnar shapes (faces_preview .npz, kept out of the repository) before
use, each version judged on renders (Skyrim face / Starfield head / old transfer / new):
- landmarks (verified on the shapes): Starfield's eye openings and lip loop are open-edge loops of its head
  (unwelded: 58-vertex eye loops at x +-0.04, z 1.684; lip loop z 1.608); the FaceGen eyes come from its eyes shape
  (stored in the head bone's frame, identity bind), the mouth from its welded open loops; nose tip, nasion, chin and
  forehead on the midline. Before: eyes 7 mm apart from Starfield's, chin 13 mm, nasion 10 mm.
- prealign: move + scale (no turn), eyes weighted 4x (scale 1.09 for Frodnar): the eyeballs are head parts placed
  for Starfield's sockets.
- fit: coarse-to-fine closest-point pulls smoothed over the mesh (400..100 passes), only where the Skyrim surface
  faces the same way; then three rounds along the normals of a smoothed copy, around the nose only; the moves
  Taubin-smoothed at the end. Eye sockets and the socket walls behind them locked; lips and the mouth's inside do not
  pull; the ears take part in the coarsest round only (size / place, not their folds); the face fades out before
  the ears, the crown and the neck. Target: the FaceGen head welded, subdivided twice, Taubin-smoothed.
- what the tries showed: fine rounds everywhere copied Realistic RS's sculpted creases (frown line, eye bags) as a
  bumpy texture; sliding sideways made lumps; a 14 + 12 mm eye lock left the lids Starfield's ("the eyes are
  unchanged", owner) - now 10 + 12 mm; locking only the opening let the socket walls behind it be pulled forward.
- result on Frodnar: within about +-2 mm of his Skyrim face over most of it (p5 / p95 -2.4 / +2.3 mm), chin tip
  1 mm, the under-chin still ~3.6 mm fuller; nose 31 / 42 mm wide at 10 / 14 mm behind the tip (his 30 / 34,
  Starfield's 35 / 44). 15-50 s per child.
Owner's notes on the first new version (12:04): not smooth, nose too wide, eyes unchanged, chin bold, ears
different - all addressed above except the last few mm of nose wing and under-chin. In-game check pending.
Owner in game on that (12:46): "that nose is still big and he's not quite white skinned".
- Nose: the fit left the wings and the cheek beside them at Starfield's width (38 / 46 / 49 mm across at 12 / 16 /
  20 mm behind the tip; his 32 / 36 / 41). childshape.narrow_nose now scales the nose region across to his widths
  at those depths (smoothly by depth, feathered 6 mm; only narrowing): 33 / 37 / 40 mm. VERSION 7.
- Skin: Starfield's child tones are only three and the lightest face tone is (172,126,98); the face skin layer is
  Bobby Katz's European_Male_Md1_Sk1 (an adult tone name). --child-controls now also writes one copy per European
  face skin the game's NPCs use for the sex (young yo1 phenotype first, else md1; lowest Sk numbers first:
  faces.json child_skin_choices) to pick the lightest in game. Which Sk is lightest is unverified.
- Owner asked whether face sliders work on children: no vanilla child uses them (no dials, blends or baked faces on
  any of the 51), but the child head has the adult layout and its chargen morph points at the adult morph.dat
  (races-roadmap), so they may; untested. The baked head stays (exact shape).
Owner (12:59): "the hands look lighter than the face, all those faces came out the same color" - the European face
skin copies changed nothing, so the face skin layer does nothing on a child NPC (as on adult NPCs: a non-player
face is its pre-built face textures; a new NPC has none and the game draws a default one). Now each child's test NPC
gets baked face textures as the adults do (face_fit.child_baked_face): a European HumanRace template with a baked
face picked by skin (pick_template), its textures copied under the child's FormID (the child head has the adult
head's layout), the colour texture matched to the median of the child's own body tone (the hands'). faces.json:
test_npc.baked_face. Unverified: that the game uses baked face textures on a ChildRace NPC, and that the adult
face textures sit right on the child head's UVs.
- child_skin_preview.py (owner's run): the adult template picked for Frodnar (ChargenPresetMale16) has light
  stubble painted into its face texture; Starfield's own child face tone textures are a painted child face in the
  child head's layout (a possible face source later).
In game (owner, 13:09-13:16): the feature-matched shape reads as him. (I first read these screenshots as the baked
face showing; it does not - see 13:37 below.)
Owner: "his skin is too dark, he needs to be nord looking ... those hands are pale white and the face isn't". The
body / hands (STON 1, Starfield's lightest child body) are pale; the face, matched to that body texture's median
(164,126,103), came out tan-orange. Measured on the owner's daylight screenshot: the face about 2-3x darker than the
hands in linear light and more saturated (blue / red about half the hands'). Guess: the game multiplies a child's
baked face colour by the face tone texture of its STON (vanilla child face tones run lighter than the body ones:
slot 0 face (189,143,115) vs body (139,109,82)), so the face colour should be the body tone divided by the face
tone. Tried (commit 7edd96e, never run): the face colour = body tone / face tone, with lighter copies to compare.
Owner (13:23): "why isnt it following how our npcs faces are done" - right: the adult test NPCs' faces are the
European template nearest their Skyrim skin tone with its baked face as it is, recoloured (human_face_colour, to the
adult body tone of their STON) only when the template's tone is 3 or more steps away. The child baked face had
instead always been recoloured to the child body texture's median, which is what made it tan-orange. Now
child_baked_face does exactly what the adults get: template by the child's adult-scale tone (target_skin), the
same human_face_colour rule; the divide mode and its controls are gone. faces.json: test_npc.baked_face
{template, adult_ston, recoloured}. The child body stays Starfield's child tone of the matching rank (STON 1, the
lightest, for Frodnar). Unverified in game; the adult template may carry light stubble (ChargenPresetMale16).
Owner (13:37), after that run: "his face is the same its always been". With the preview sheet: the adult template's
face texture has clear painted stubble, never seen in game, and the face never changed across three face-colour
builds - so a ChildRace NPC does not draw baked face textures; its face is the child face tone texture of its STON.
ChildRace's tones pair body and face by index: index 1 is the lightest body (the pale hands) but the middle, orange
face (172,126,98); index 0 has the lightest face (189,143,115) but a darker body. Also: the body texture's plain
median (164,126,103) is pulled down by its grey background and painted grey underwear; its skin alone is lighter
and pinker (child_hair.skin_median: pixels with saturation >= 0.12).
Now child_hair.light_child_tone adds a 4th child tone (index 3; AVMD overrides of ChildRace's tone groups in
S2SFaceTest.esm, the alien mods' way of adding tones): body / hands = the lightest vanilla body / hands texture;
face = the lightest vanilla face texture recoloured so its skin matches that body's skin, written as
textures/s2s/children/tones/<sex>_face_light_color.dds. Children of the lightest rank (Frodnar) get STON 3.
faces.json: child_light_tone {index, groups, textures}. Unverified: the game taking a 4th child tone (adult groups
took appended tones, 2026-11-11). The baked face files are still written (harmless).
Owner's run (14:35): child_light_tone built (index 3, Frodnar STON 3, both face textures written), but "hes still
not white". The lightest body's skin is (172,125,95) - the same colour the face got - yet in game the body reads
"pale white" and the face tan: the game draws a face texture much darker / more orange than the same colour on the
body. Now three light tones (indices 3 / 4 / 5), each the lightest body with a face recoloured to the body skin
times child_hair.FACE_HUE (1, 1.3, 1.8: the measured hue gap) times 1.3 / 1.7 / 2.2 (linear light): faces
(193,159,141) / (218,179,160) / (244,201,179) for Frodnar. Children of the lightest rank get the middle one (STON 4);
--child-controls now makes only the copies at the other two strengths (Frodnar (Face13), (Face22)), added after
every new record. faces.json: child_light_tone {index, main, indices, groups}. Unverified.
Owner (16:08, after the three light tones): "looks much better skin wise. he does look kind've creepy, like in the
eyes"; reference shot of Realistic RS Frodnar (blue eyes, golden hair, freckles); "the eyes and eyebrows are
defintely too high compared to skyrim". Found:
- Eye colour: children never got ECOL (adults do, face_colors); his Realistic RS eyes are 0RCOChildEyesBlue. Now
  write_child_npc sets ECOL from the Skyrim eyes head part (face_fit.skyrim_eye_colour, shared with the adults);
  faces.json test_npc.eyes. Unverified that ChildRace draws ECOL.
- Hairline: the face shape scales the Skyrim face 1.09x onto Starfield's (prealign), but the hair was placed with
  the face alignment alone, 1.09x smaller: it sat low on his forehead, so the eyes and brows read high. The hair now
  takes the same move (childshape.prealign report "matrix"; child_hair.build_child_hair pre): about 5-11 mm higher.
- Under the eyes: the Realistic RS face's creases came through as bags (preview, measured). childshape VERSION 8
  smooths the moves within 34 mm under and beside each eye (smooth_under_eyes, 40 passes; the eye lock kept).
- Not changed: the eye openings stay Starfield's (the eyeballs and brows are separate head parts the face mesh does
  not move); after the prealign Skyrim's eyes are within 1-4 mm of Starfield's in height, but 3 mm closer to the
  middle each. Moving the eyes / brows means our own eye and brow head parts: later.
Owner (16:32): "Don't do brow fix" - BCOL for children reverted (4e84cc0); his Skyrim face paint carried onto the
Starfield head: yes.
Owner's whiteface finding (16:26): his look comes from Starfield's painted child face, lightened. Next: carry his
Skyrim facetint onto the Starfield head (closest points of the fitted shape -> Skyrim UVs) as his own face tone.
Face paint (fo4sf.childpaint, 2026-11-19): his Skyrim facetint on the Starfield head. face_fit.child_paint_points
(at the fit, --child-shape-npc children): per Starfield head vertex the Skyrim UV at the closest point of its fitted
place on the prealigned FaceGen face, a weight (the face; not the eye sockets' or mouth's insides; fading from 4 to
8 mm off the Skyrim face); saved as out/_child_paint/<edid>.npz with the head's UVs (its .mesh uv1) and triangles.
At the tone build (child_paint_face): the tint (facegendata/facetint/<plugin>/<FormID>.dds, through texconv when
BC7) read through those UVs per pixel, over its own skin median, to the power 0.8, multiplies the main light face
(Face17) with its painted features blurred away under the paint; each lightest-rank child with paint gets a tone of
its own (after the levels; child_light_tone.children {edid: STON}). Checked offline on Frodnar's real meshes and
tint: lips, cheeks, nose and freckles land in place (preview, per vertex). Starfield's UV convention is not
assumed: childpaint.upright_uv turns either side's v when its eyes sit below its mouth in UV (Frodnar's Skyrim
UVs: upright, no turn; faces.json child.paint.uv_flipped). Unverified: the result in game. faces.json: child.paint {file, tint, vertices_painted,
tint_skin_linear}, child_light_tone.children.
Owner's run (16:52): the paint built - child.paint {vertices_painted 10546, uv_flipped none, tint read
(tint_skin_linear 0.63/0.52/0.47)}, child_light_tone.children {Frodnar: 6}; adults' fits reused (16 unchanged).
In game (owner): "does look like it took" - blue eyes, his own face skin (night shot, flashlight).
Owner (16:53-16:55): "what is it that is causing him to look kind've off. or other raced, is it the mouth?",
"maybe he needs some smoothing overall?". Side by side with the Realistic RS shot: his eyes sit wider apart
(Starfield's eyeballs, 81 vs 76.5 mm after the prealign), his mouth corners turn down (the lips keep Starfield's
shape: MOUTH_FREE), his brows are Starfield's thin dark arched part, and the fitted surface carries the Realistic
RS sculpt's creases (forehead, cheeks, around the mouth), which read as aged. childshape v9: FACE_SMOOTH 80 passes
over the moves on the whole head at the end (0.65 mm rms change on Frodnar, nose widths unchanged; preview checked).
Owner (17:00): "maybe we need to darken/pinken the lips and cheek" - pale in game: the blur under the paint takes
Starfield's own lip colour, and the tint's lips / cheeks are only a little redder than its skin. childpaint v2:
paint_factor = the tint ratio's lightness ^ 0.9 times its colour (ratio over lightness) ^ 2.0: lips, cheeks and
nose tip pinker, freckles about as before (preview paint_v2, per vertex).
Owner (17:06, the v9 preview): "whats causing the bottom to not be smooth like the top". Measured (surface minus
its own smoothing, along the normals): the extra bumps sit on a ring around each eye - the locked sockets don't move
while the face 22 mm out moves 1.4 mm, over a 12 mm fade - and in folds copied from the Skyrim sculpt (nasolabial,
under the lips). childshape v10: EYE_FADE 25 mm, FACE_SMOOTH 200 passes (UNDER_EYE 45 mm to reach past the fade):
both gone on the preview (fadecmp2), nose widths unchanged (26.9/32.8/36.6/40.0 mm).
Owner's reference (17:07, a photo-real boy): almond, slightly hooded eyes, straight brows close above them, full
neutral lips, freckles, ruddy cheeks. Still different on ours: Starfield's eye openings (round, more white showing:
the lids are locked to Starfield's) and its brows.
Owner (17:20): "his lips still look light, and off in a way and his eyes could stand to be slightly more almondy";
(17:22) a goal image (our in-game shot made photo-real): the same face shape; the gap is the surface - skin
detail, crisp freckles, rosy lips, soft blond-brown brows, a clean hairline, lightly pink lower lids.
- childpaint v3: LIP_TINT (0.80, 0.56, 0.58) linear on the lips (an ellipse around the mouth centre,
  lip_eye_weights), no colour boost within 20 mm of the eyes (the raw-red lower lids at CHROMA 2); npz lips / eyes.
- childshape v11: almond_moves - each upper lid edge vertex 12% of the way to the lower edge below it, most at the
  middle (sine), forward by an r=12 mm eyeball's sagitta, lid skin within 8 mm following: 1.45 / 1.34 mm lower on
  Frodnar (openings 29.5 x 12.2 / 30.4 x 11.4 mm; Starfield's eye rims are the unwelded open loops, doubled).
Owner (17:29): "could we slightlyyy tan his skin a bit". child_hair.CHILD_TAN (0.90, 0.84, 0.78) linear on a painted
child's own tone: its face and its own copies of the lightest body / hands texture
(textures/s2s/children/tones/<edid>_bstt / _hstt_color.dds, uncompressed), so face and hands stay matched; Frodnar's
body skin (172,125,95) -> about (163,115,84). child_light_tone.children report: tan.
Owner (17:34, ours next to the goal shot): "so how do we get ours to look more like the other one". Ours: cheeks and
nose blush-red, skin airbrushed. childpaint v4: CHROMA 2.0 -> 1.4 (the lips keep LIP_TINT); under the paint only
the features between GRAIN (0.4% of the size) and BLUR (2%) are softened - the fine grain of Starfield's face
texture is kept (it was blurred away). Left: crisp freckles (the tint is too coarse: would need generated detail
where it has freckles), brows (hair colour: owner said no earlier), eye wetness / lashes / hair strands (shaders).
Owner (17:36): "the mouth just looks so different to me ... the mouth specifically". Close-up: the goal's lips have a
crisp edge (vermilion border, cupid's bow, colour stopping at the skin); ours none - the blur under the paint took
Starfield's painted lip outline, and LIP_TINT is a soft ellipse. childpaint v5: no softening on the lips (the paint
layer's lip weight), so Starfield's painted outline stays crisp under the lip colour.
Owner (17:40): "will that fix how the color ... isnt applied to the whole lip shape" - no: LIP_TINT was a soft
ellipse. childpaint v6: the lips are found on Starfield's face texture itself (lip_mask: redness, red over green,
inside a lip area 28 x 12 mm around the mouth centre; from its skin's 25th to its lips' 95th percentile,
smoothstepped), and get LIP_TINT and no softening over exactly that shape, edge to edge. Lip geometry is still
Starfield's (the goal's fuller upper lip / bow: a later shape step).
Dorthe (owner, 17:49: "lets try dorthe"), offline fit first: max move 25.6 mm, ripples - Starfield's girl head has a
20-vertex loop by the nose (6 mm off the midline, in front of the 84-vertex mouth) and starfield_eyes_mouth took it
for the mouth (37 mm high). Now the largest midline loop below the eyes (childshape v12): max 13.0 mm, rms 3.9 mm,
prealign 1.11, nose widths 25.1/32.8/37.2/41.0 vs her 25.1/32.5/37.4/41.9 mm. Frodnar unchanged (one loop).
Owner (18:07, Dorthe from behind): "what is this bulb in her hair". The hair had been placed with the face shape's
whole prealign move (scale 1.11 for Dorthe): scaled about the face, its back stood ~1 cm off her head. Now the
hair only rises with the forehead (childshape v13 prealign hair_lift_m: Frodnar 7.6 mm, Dorthe 16 mm), capped at
HAIR_LIFT_MAX 8 mm (the hair moves rigidly; nothing pulls it back onto the crown). face_fit.hair_lift_matrix.
Dorthe in game otherwise (owner): "Dorthe looks good"; her own tone 6, Frodnar 7.

## 2026-11-20: Clothes (owner: "let's do the children's outfits")
Until now every child wore its vanilla template child's outfit. RS Children Overhaul's own clothes, read here from
its plugin and BSA (verified, Skyrim.esm stubbed):
- **Sizes:** its child body (ranaline\character assets\malebody_1.nif: z 0.163..1.631 m, pelvis joint 0.985 m),
  child head (childhead.nif, z 1.57..1.88 m) and clothes (childrenclothes\m\torso01_1.nif z 0.07..1.61 m, pelvis
  0.985 m) are ADULT-sized on adult binds; the kids' skeleton (skeletonkids.nif) shrinks them - as Starfield's child
  outfits are adult-sized on its child skeleton (Outfit_Child_CoraCoe, 1.52 m, 11-12). So a child item is fitted
  like an adult one, from the child's body instead of Skyrim's adult body, onto Starfield's body.
- **Records:** the child races' skin is 0RCOSkinNakedChildren: 0RCONakedTorsoChild (malebody_0 / femalebody_0),
  0RCONakedHandsChild, 0RCONakedFeetChild, addons on DefaultRace naming the child races; the clothes' addons the
  same (ChildTorso01AA overridden to RS's childrenclothes meshes, 0RCOClothes* for its own). The torso NIFs carry
  underwear shapes ('Trousers 2', 'Up'). Outfits: Dorthe 0006D92E (Skyrim's), Frodnar 0RCOClothesOBlacksmithVar
  (Realistic RS Children's override; RS's own esp gives 0RCOClothesOBlacksmith).
- **Starfield's child body:** ChildRace's skin WNAM 00015510; of the 15 ARMA naming "child" only the hands are a
  child body part (aa_child_hands), so supported hypothesis: the child body is the adult naked body on the child
  skeleton (as Playable Children builds it). Our child items are fitted to the adult body on that basis.

Built: gear_fit.py / item_convert.py --skyrim-mod (+ --skyrim-mods-dir), the Skyrim armor read through the load
order (skyrimarmor.read_armor_load_order; LVLI entries remapped too); a child --race (gear_fit.is_child_race) fits
from that race's own skin and Face head part (gear_fit.race_skin_models; the torso's largest shape only,
body_shapes); the items' addons and armors get RNAM ChildRace (os_export.item_records race=); face_fit gives each
child its converted Skyrim outfit (write_child_npc: npc_item_outfit; faces.json test_npc.outfit). Fit keys of runs
without mods are unchanged (no adult refit). Offline on the real RS files: both sexes' body, hands, feet and head
resolve and exist in its BSA; Frodnar's blacksmith clothes, shoes, ClothesChild01 and the headscarf find their
child addons. Unverified: the fit itself (needs Starfield's body), in game: size, skin colour of the skin piece (the
adult body's material on a child tone), Starfield's child hands under gloves (the hand skin piece is cut from the
adult hands).
In game (owner, 2026-11-20 15:04-15:11, verified): Dorthe and Frodnar wear their clothes at the right size, but with
them on their head, hair and neck are gone; unequipall brings Dorthe's head back, and the shoes alone (two parts on
slot 7) hide it as the dress does (slots 3 / 5 / 13). Owner's child_slots.txt: Starfield's child addons (Cora Coe,
the Akila / New Atlantis outfits, the spacesuit parts) have RNAM ChildRace, one slot, no NAM4 / NAM6 morph and no
MODL additional race; ours had both (from the nightwear template: MODL 001EE4DA). ChildRace names only biped slots
0-6, 29, 31, 32, 35-38 and 63 (HumanRace names 7-28 too). Since the shoes' slot is not the dress's, the shared cause
is supported as the morph or the additional race: children's addons now have neither (os_export.item_records with
race=). If heads still go, next suspects are the slots ChildRace does not name (7, 10-15, 13).
Without the morphs and MODL (owner, 15:15, verified): still headless, Dorthe and Frodnar. So children's items are now
built from Starfield's own child outfit records: Clothes_Child_CoraCoe_NOTPLAYABLE for the armor, its addon for
every part (skin pieces too, on slot 13), our models in MOD2 / MOD3 (MOD3 after MOD2's first FLLD, as two-sex vanilla
addons; os_export.part_templates child=, child_models). If heads still go, the records are ruled out and the part
NIFs (written from the adult nightwear model) or the slots are next: model_bounds.py --archive reads our parts from
the mod's BA2 to compare with the vanilla child outfit's.
Copied from the vanilla child outfit's records (owner, 15:24, verified): still headless. Records ruled out as far
as they can be copied; left: our slots or our meshes (the meshes have the vanilla layout: build_skinned_nif, no bone
nodes). child_slot_test.py writes S2SChildTest.esm, four one-addon copies of the Cora Coe outfit: its own mesh on
slot 3 (control) and on slot 7, our shoes and our dress mesh on slot 3, to tell the two apart in game.
child_slot_test in game (owner, 15:32-15:33, verified): Starfield's child outfit on slot 3 - head stays; the same
outfit on slot 7 - head gone; our dress mesh on slot 3 - shown, head stays (our shoes on slot 3 hide the body, as
slot 3 does). So the meshes are fine and a slot ChildRace does not name hides the child's head (7; the dress's 13
too). **Built:** a child item is one addon: its parts (per sex) merged into one model
(item_convert.merge_child_item, sfnif.merge_skinned_nifs; meshes\S2S\Items\<item>_<M|F>\S2S_Child.nif) on a slot
ChildRace names by the Skyrim item's main slot (item_convert.CHILD_SLOTS: body 3, feet 37, hands 6, others
29 / 35 / 5); the body skin piece only in items on slot 3, which hide the child's body. Slot 3 verified; 37 / 6 / 29
/ 35 / 5 named on ChildRace but unverified.
Merged child items in game (owner, 15:41-15:44, verified): heads back; Dorthe's dress right; Frodnar's whole
blacksmith outfit and shoes show, but his bare forearms and shins are tan-orange against pale hands, with dark rings
at the cuffs / hems. unequipall on a child (verified): Starfield's child has NO naked body - head and hands only (and
the game then dresses it in a vanilla child outfit). So a child's body is seen only where clothes carry skin (our
skin pieces, Naked_M_Body.mat, taking the child's BSTT tone), and ChildRace's lightest body texture
(172,125,95 by skin_median) is darker and more orange than its lightest hands. child_hair.light_child_tone: a painted
child's own body tone texture is now recoloured to its own hands' skin colour (report: children.<edid>.body_as_hands).
Supported, not verified: that the skin pieces take the BSTT tone at all (if the forearms stay tan after this, they do
not, and the skin piece needs a material of its own). The dark rings: open.
After the body tone matched to the hands (owner, 15:55, verified): Frodnar's forearms and shins still tan-orange,
a black hole in one shin, dark rings at the cuffs. So the skin piece does not take the child's BSTT tone (it shows
Naked_M_Body.mat's default), and with no child body behind it every gap shows black. **Built:** children's items
keep RS Children Overhaul's own skin shapes (its clothes carry 'Arms', 'malebody_0 0' modelled to meet the cloth;
gear_fit --keep-skin, their textures converted like the cloth) and get no skin piece (--no-skin-piece):
item_convert.CHILD_FIT_ARGS, added for a child --race (children's fits redone once: new fit key). Unverified: the RS
skin's colour next to Starfield's child hands, and the neck skin of the shirts against the child head's neck.
(child_hair's body-to-hands recolour stays: harmless, and right if a child body is ever drawn.)
RS's own skin kept (owner, 16:06, verified): no more hole or black rings, but the forearms and shins read as pale
grey sleeves / socks - Skyrim's skin textures are near-neutral and tinted by the engine's skin tint, converted as
they are they look like grey cloth. **Built:** gear_fit --child-skin (in CHILD_FIT_ARGS): the kept skin shapes'
colour recoloured (SkyrimConverter albedo_target) to Starfield's lightest ChildRace hands texture tanned by
CHILD_TAN, as the children's own hand tones are (gear_fit.child_skin_colour; report gear_fit_*.json child_skin).
Unverified in game.
RS skin recoloured on a plain converted material (owner, 16:25, verified): blotchy orange forearms, shins and neck,
far from the pale hands - no skin shading, RS's texture detail recoloured. **Built instead:** a child item's skin
piece is Starfield's WHOLE body, uncut (gear_fit run child_body: the body the child lacks, as the adults always have
theirs; no gaps, so no black), on a copy of the body's own material from ContentResources.zip whose colour texture
is the body's own recoloured to child_skin_colour (gear_fit.child_skin_material: materials\s2s\children\
child_skin_<m|f>.mat, textures\s2s\children\skin). Kept only in items on slot 3 (merge_child_item). If the body
material is not in ContentResources.zip the piece keeps the body's own material (printed, report child_skin.why).
CHILD_FIT_ARGS now --child-skin alone (RS skin shapes dropped again).
Whole-body child skin (owner, 16:54, verified): limbs the right (slim) shape, no gaps; colour still tan-orange. The
report said why: the body material names its colour texture "Data\Textures\Actors\human\Naked_Body\
nakedbodym_sk3_color.dds" and child_skin_material read that path as it stood (KeyError), so the piece kept the body's
own material. gear_fit.material_texture_key now turns such a path into the archive key and keeps its prefix for ours.
Owner's run 17:21 (verified from its output): the child skin material is made (child_skin_m / _f.mat) and worn, but
its colour (164, 115, 84) - child_skin_colour, the tone group's lightest hands tanned - is the lightest child BODY
texture tanned to the unit (172,125,95 * CHILD_TAN), and in game the shins still read tan-orange beside pale hands.
Now the colour comes from what the hands are drawn with: Child_Hands.nif's material (from ContentResources.zip), its
colour texture's skin median (gear_fit.child_hands_colour; printed with each "child skin piece:" line; the tone
group's colour only when that cannot be read). Unverified in game.
Owner's run 17:33 (verified): the child hands' material draws a whole child BODY texture
(Data\Textures\Actors\Human\Naked_Body\Female\female_child_01_body_color.DDS), skin median (156, 107, 82) - as
tan as our copies - yet the hands look pale in game. So the colour is made by their material and the child's hand
tone, not the texture: the child skin piece now wears the child hands' own material (gear_fit.choose_child_skin;
the recoloured copy only when the hands' material cannot be read). Supported: the child body texture shares the
adult body's UV layout (it is a whole body texture); unverified in game.
**Verified in game** (owner, 2026-11-20 18:03: "looks right now"): Dorthe and Frodnar in their own RS clothes, heads
on, bare skin matching their hands - each child item one merged addon on a ChildRace-named slot (body 3, shoes 37),
built on Starfield's child outfit records, carrying Starfield's whole body uncut on the child hands' own material
(female_child_01_body.mat). Slots 37 (shoes) verified with it; 6 / 29 / 35 / 5 (hands, other items) still unverified.

2026-12-04 owner (Riverwood, in game): Dorthe "has a mole" and Frodnar "a beard shadow". Cause (verified,
faces.json + Starfield.esm): child_baked_face copies an adult template's pre-built face textures, and those carry
everything on that face. Dorthe's CF_KlaudiaSwist has Moles_Cheek_L, blush, lipstick, eye shadow and eyeliner layers;
Frodnar's ChargenPresetMale16 wears Human_Male_Beard_BeardStache. Children now take the face only from a template
with no facial hair part and no face layer but Dermaesthetic (child_face_templates: 72 of 1,255 baked faces); offline
pick: boys ChargenPresetFemale04_Swap (STON 0-3), girls ChargenPresetFemale04 / ChargenPresetMale16_Swap /
ChargenPresetMale03_Swap by tone. Textures only: no record changes, so no town rebuild. In game unverified.
Correction (same day, owner: "we haddd children looking fine"; his old Frodnar shot shows the v6 painted face). The
paint and the donor textures were not what changed. **Verified:** S2SFaceTest.esm wrote each child's face layer block
(FACE_DONORS: Dermaesthetic, plus Blemishes_FullFace2 on the girls) under the child template's EDCT 0: Dorthe EDCT 0
with 2 layers, Frodnar EDCT 0 with 1. The town builds re-save every NPC through Mutagen, which recounts EDCT:
FO4Port.esm (2026-12-04 09:14) has Dorthe 2 and Frodnar 1, and SkyrimWhiterun.esm has Braith 2 and Nelkir 1.
**Supported:** with a live Dermaesthetic layer the game draws the NPC's baked face texture rather than STON's face
(races.md 2026-11-30, the elves). For the children that is child_baked_face's adult template. The owner's screenshots
match those donors exactly: Dorthe's single left-cheek mole and eyeliner are CF_KlaudiaSwist's, Frodnar's stubble
and joined brows are ChargenPresetMale16's (BeardStache, Eyebrow_Connected). With EDCT 0 (test NPCs from
S2SFaceTest.esm) the game read no layers and drew the painted tone. **Now:** children carry no face layer at all, with
EDCT 0 (child_faces.without_face_layers), so no later save can switch one on. 164a99f0's bare donors stay in place;
they matter only if a baked face is ever drawn again. cb18f068 (paint without dirt) was reverted in 31fa253f.
Needs face_fit and then the Riverwood and Whiterun builds (record change). In game unverified.

Correction (2026-12-04, afternoon): dropping the face layers (1f37e36f) was wrong. With no layer, Frodnar
on our converted child race showed a plain tan face in game, not his painted tone. The owner compared it with the
old painted Frodnar: "one of these very clearly is missing what we did". What the record does now:
- **Verified:** S2S_NordChildRace is ChildRace's record byte for byte, apart from EditorID, name and RNAM
  (armor race = ChildRace). Its tone groups are ChildRace's AVMDs, which S2SFaceTest.esm extends; no later
  plugin overrides them.
- **Verified (owner's screenshot today):** Faendal, an own head with one live Dermaesthetic layer (EDCT 1) and his
  painted face written as his baked face (0ab2a313), shows his paint in game.
- **Built:** the children now work the same way. They keep only the donor's Dermaesthetic layer, with EDCT 1
  counted (child_faces.with_skin_layer_only), so a Mutagen re-save changes nothing. Their painted face (the light
  tone's face texture) replaces the donor's baked colour texture (face_fit.child_painted_bake). A child with no
  painted face (Nelkir and Frothar, STON 0) keeps the bare donor's colour; faces.json test_npc.baked_face.colour
  says which.
- **Unresolved:** why the same race data behaves unlike the Nov 19 ChildRace runs ("a ChildRace NPC does not draw
  baked face textures"). It may be the race's FormID, or something that changed since.
- **Verified in game (owner, 2026-12-04 13:00, after face_fit and both town builds):** "there we go, they look right":
  the children show their own painted faces again.
