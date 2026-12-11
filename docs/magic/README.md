# Magic and casting (started 2026-11-09)

Owner (2026-11-09): magic and casting are part of the conversion. What is known so far:
- docs/armor/animation-port.md: Starfield's melee graph has CastSelf / CastTarget animation slots (events
  CastSelfStart / CastTargetStart) and Starborn powers cast with one gesture; full Skyrim magic (a spell per hand,
  charge / release, concentration, dual cast, wards) likely needs SFSE; supported idea: spells as hand "weapons".
- Record layouts (xEdit wbDefinitionsTES5 / wbDefinitionsSF1, read 2026-11-09; supported): both games keep SPEL
  (type, cast type, delivery) and MGEF (archetype, projectile, cast type, delivery). Starfield's archetype list keeps
  Skyrim's at the same numbers (Value Modifier, Calm, Frenzy, Invisibility, Light, Bound Weapon, Summon Creature,
  Telekinesis, Paralysis, Reanimate, Cloak, Slow Time, Spawn Hazard, Banish, ...) and replaces Werewolf / Vampire Lord /
  Grab Actor with its own (Damage, Immunity, Boostpack, Antigravity, Gravity Wielder, ...). Its MGEF DATA is laid out
  differently (archetype at 80, cast / delivery as bytes at 100 / 101), its projectiles add Plasma and Emitter.

scripts/magic/magic_survey.py (read-only) counts Skyrim's castable spells by school, archetype, cast type, delivery,
hand and projectile type, does the same for Starfield's, and per Skyrim archetype / way of casting says whether
Starfield has it and uses it: what can be carried over as data (effects, projectiles) and what needs new behaviour
(hand casting, concentration, charging). Its range checks test the layouts on the real files.

Next, once the survey is in: one Skyrim spell end to end (Flames or Firebolt) as the first test, by the cheapest
route the survey supports (a power with the Skyrim effect / projectile, then hand casting through the cast slots).

On hold (owner, 2026-11-09): spells as hand-equipped weapons (own weapon-type moveset, Skyrim casting clips, hand
flames from the fire conversion, magicka / both hands / dual cast in S2SCombat) is the preferred route over Starborn
powers, but the first spell test waits until the effects are known: the fire survey (Skyrim flame cards, particles)
and the magic survey (queue steps 3c / 3d) come first. Open then: a melee or a gun weapon as the spell's template.

## Hand casting, Skyrim's way (owner, 2026-12-08)
Owner: "equip a spell in each hand and cast it, whether it's a concentration spell like flame or a projectile with
the build up like magelight" - Skyrim's own casting, not Starborn powers. Spells as hand weapons (above) is dropped
as the main route: the engine still has Skyrim's per-hand casters (below), so the plan is to drive those.

What Starfield still has (2026-12-08, Starfield.exe 1.16 on the owner's install, `strings`-style scan, and
Starfield.esm / Data\Scripts\Source):
- **verified** (script source): `Actor.EquipSpell(Spell, aiSource)` / `UnequipSpell` / `GetEquippedSpell(aiSource)`
  with Skyrim's sources 0 = left hand, 1 = right hand, 2 = other; `Spell.Cast`, `RemoteCast`, `InterruptCast`.
- **verified** (exe strings): graph names `bWantCastLeft`, `bWantCastRight`, `bWantCastVoice` (next to `iWantBlock`,
  the player's input variables), `bLeftHandCasting`, `bRightHandCasting`, `fCastStrength`, events
  `SpellFireLeftHand`, `SpellFireRightHand`, `Voice_SpellFire_Event`, `CastEnd`; nodes `NPC L MagicNode [LMag]` /
  `NPC R MagicNode [RMag]`, sources `MagicLeft` / `MagicRight` / `MagicOther`, `MagicLeftCastingEquipSlot_DO`;
  classes `ActorMagicCaster` (RTTI ID 859067 in CommonLibSF), `FlameProjectile`, `ConeProjectile`, `BeamProjectile`,
  `BGSDualCastData`; settings `fMagicDualCasting{Cost,Effectiveness,Time}{Base,Mult}`, `fMagicWardPowerMax*`,
  `fMagicCasterPCSkillCost*`, `fPCBaseMagickaMult`, the AI's `fCombatMagicConcentration*`, `fCombatMagicWard*` and
  `CombatMagicCaster{Offensive,Ward,Light,Summon,...}`; text "You don't have enough Magicka", HUD
  `SetMagickaMeterPercent`; console `DualCast`, `CastImmediateOnSelf`.
- **verified** (Starfield.esm): Starborn powers are type-Spell records on the **LeftHand** slot
  (`ArtifactPowerSolarFlare_Spell` 002C5A59, aimed missile), so the player's left caster runs today. Equip slots
  RightHand 00013F42, LeftHand 00013F43, EitherHand 00013F44, BothHands 00013F45, Voice 00025BEE.
- Not in Starfield.esm: a Magicka actor value (only Health matched), any Concentration / Aimed spell, any Flame
  projectile record (survey-2026-12-08.md: Missile 158, Beam 81, Lobber 18, Cone 7, Emitter 1).
- Not in the exe: Skyrim's graph event names (`BeginCastRight`, `MRh_SpellFire_Event`, `MLh_WinStart`, ...).
  **Supported hypothesis**: the casters survive but the player's behaviour graph has no hand-casting states, so the
  graph side (charge / release / concentration clips, the fire events) is ours to supply.

Plan, each step tested in game before the next:
1. **Console probe (no build)**: does the right hand take a spell, and does anything fire it? Below.
2. **S2SCombat caster probe**: read the two `ActorMagicCaster`s (state, spell, charge) and set `bWantCastLeft/Right`
   from the attack inputs; log what the engine does on its own. Needs the caster layout from Ghidra (the ReVa MCP
   did not connect on 2026-12-08; scripts/re/ghidra_query.py works without it).
3. **S2SMagic.esm, two spells**: Skyrim's Flames (Concentration / Aimed / Flame, 59 Skyrim spells cast this way) and
   Magelight (Fire and Forget / Aimed / Missile, Light archetype, charged), converted SPEL / MGEF / PROJ, a Magicka
   actor value, hand art from the fire conversion.
4. **Casting moves**: Skyrim's magic clips through the stance / moveset system (charge, ready, release, concentrate,
   per hand and dual), sending `SpellFireLeftHand` / `SpellFireRightHand` at release; hold attack = charge, let go =
   fire; concentration fires while held and drains Magicka.
5. Then: picking spells per hand (hotkeys first, a menu later), dual casting, wards, NPC casters (the AI's combat
   magic is still in the exe), the rest of Skyrim's spells by archetype (survey table).

### Step 1: console probe
Starfield running with S2SCombat; any weapon. Laser test spell `LC088_DefensiveBatteryFireProjectileSpell`
0021C90D (Fire and Forget / Aimed / Missile, EitherHand), `cf` = Starfield's CallFunction console command:
```
player.addspell 0021C90D
player.cf "Actor.EquipSpell" 0021C90D 1
player.cf "Actor.GetEquippedSpell" 1
```
Then draw, press and hold attack, let go. Note: is the right weapon replaced; does GetEquippedSpell return the
spell; does attack charge / fire it (laser from the hand?), or nothing; same with `0` (left hand) instead of `1`.

### Step 2: the casters in the code (Ghidra, 2026-12-08)
Headless Ghidra (`scripts/re/ghidra_query.py`, project `Starfiled 44`, program `Starfield.exe.1`, MD5 0a73ecdc =
the installed 1.16.244); Address Library IDs from `versionlib-1-16-244-0.bin`. Each function names itself in the game's
own magic debug log strings (FUN_1404fc550 "Request Cast", "Start Charge", ...). **Verified** (code):
- `Actor +0x308`: `ActorMagicCaster* [4]` by casting source (0 left, 1 right, 2 other); 0x141995d30 (ID 101844)
  returns one, making it (0x260 bytes) on first use.
- `ActorMagicCaster` (vtable 0x144ca2c98, ID 448530, = CommonLibSF's): +0x128 the spell being cast, +0x130 state,
  +0x134 timer, +0x140 next concentration tick, +0x1C0 the actor, +0x254 source byte, +0x168 its animation-event sink
  (vtable ID 448524, ProcessEvent 0x141748410 ID 96405).
- States: 0 none, 1 Request Cast, 2 Start Charge, 3 Start Ready, 4 Start Cast, 5 Release Cast, 6 concentrating,
  7 spell disabled, 8 "Already Casting a different spell", 9 interrupted.
- 0x141756e70 (ID 96607) `(caster, spell, target, flag)`: sets the spell, state 1, calls vtable +0x20 (0x141747ac0):
  the spell check (cost etc.; on failure "Cast Fail Reason") then graph `bWantCast<hand>` = true (0x1418ec580, ID
  100597) and Start Charge. The caster's update 0x141757660 counts the charge time down to Start Ready, interrupts a
  spell kept Ready too long, and while concentrating casts again at intervals (Release Cast 0x141757a50).
- 3 -> 4 only on the animation event `SpellFireLeftHand` / `SpellFireRightHand` (the sink: tag == the hand's event and
  state 3 -> Start Cast 0x141757380, ID 96610). Interrupt: 0x141757ef0 (ID 96617). The finish (vtable +0x40)
  sets `bWantCast<hand>` back to false.
- The game's own left-hand cast (0x14199c6c0, likely the Starborn power) asks caster 0 for the spell at Actor +0x328.
  **Supported hypothesis**: Actor +0x328 .. +0x340 are Skyrim's selected spells (left, right, other, power).

So the engine charges, fires, concentrates and spends by itself; what the player lacks is the graph that answers
`bWantCast<hand>` and sends `SpellFire<hand>` (**supported hypothesis**, step 2's probe checks it).

### Step 2 probe: S2SCombat [Casting] (branch claude/hand-casting)
`s2s/hand_cast.h` (tests/test_hand_cast.cpp) decides per hand from the key and the caster state; Plugin::TickCasting
calls the three functions above (Game.cpp "Hand casting"). In S2SCombat.ini `[Casting]`: `bCastProbe = 1`,
Numpad 1 = left hand, Numpad 3 = right hand (hold to charge, let go to fire; concentration: hold to keep casting),
`uCastSpellRight = 0021C90D` (the laser test spell), left = the spell the game holds for the left hand.
In game: optionally `player.cf "Actor.EquipSpell" 0021C90D 0` for the left hand; hold Numpad 3, let go; hold
Numpad 1, let go. Log lines start `casting:` (S2SCombat.log). What they answer:
- `request ...: accepted (state 0 -> 2)` and `Charging -> Ready` on its own: the engine charges for the player.
  `refused` / state stays 0: the spell check failed (Magicka? Starfield.esm has no Magicka actor value).
- `fire: state 3 -> 4`, then Casting / Released: the cast went out (a laser from the hand, or from where?).
- `graph: bWantCastRight 1` while charging: the caster set the graph variable (the player's graph has it).
- `player's spell pointers:` lines after an EquipSpell: where the game keeps each hand's spell.

### One arm casts, the other holds something: research (2026-12-08, reading only)
Owner: "Are there things we need to research before we'd be able to cast one arm while the other holds something
else?" Items 1 to 4 of that list (masks, layer order, which graph runs, Skyrim's way), read from the game files and
the exe; nothing changed in game.

**Starfield's layering (Player_Melee.agx, NPC_Melee.agx, Starfield - Animations.ba2):**
- **Verified** (graph tree): in Player_Melee the arm layer is one `Copy Bone Weights` node (Control Variable
  `BoneWeightsAction`): base = locomotion (`Biped_IdleLocomotion`, `SprintEvents`, `Jumping`), layered =
  `MeleeActions` (block, equip, grenade, **CastSelf / CastTarget**), masks = the `BoneWeights` graph. It sits under
  `Switch Idle / Attacking`; the `Attacking` side is `MeleeAttacks` **full body, with no layer above it**. The same
  in NPC_Melee.
- **Verified** (exe, Copy Bone Weights evaluate 0x14229edb0, weights 0x1422a02e0): each pose carries a float per
  bone (pose +8, count +0xcc). The node sums the mask inputs' per-bone floats (each times its blend weight), then
  multiplies the layered pose's per-bone floats by that sum before blending it over the base.
- **Verified** (Calumi read of the clips): the masks are ordinary one-frame clips, found by tag through the item's
  animation folders (`UpperBody_BoneWeights` exists both in `common` and in `melee\unarmed`). `upperbody` lists
  Weapon, WeaponLeft, R_HandIk, L_HandIk, DirectAt, C_Waist; `spine` adds C_Spine..C_Spine2; `zerog` adds COM, hips,
  thighs; `unarmed upperbody` lists spine, chest, both wrists, all fingers. No clavicle or arm bone in any of them.
- **Supported hypothesis:** a bone's mask weight is 1 when the mask clip lists it (key values unused), and the arms
  follow by IK to Weapon / the hand IK targets. Not checked: what a bone the clip leaves out gets (0 assumed).
- **Verified** (clips): Starfield's own Starborn cast clips exist per grip - `melee\onehanded\player`,
  `melee\unarmed\player`, `gun\grippistol|griprifle|gripheavy\player`, `sneak_` and `zerog_` variants, 1st person
  per grip - so the game already casts with a weapon in hand. Each is a **full-body** clip (63 bones, legs included),
  narrowed by the upper-body mask; so the right arm moves too. Not a one-arm cast.
- **Verified** (NPC_Melee tree + clips): Starfield has a real one-arm layer: `Blend 'PartialBody' (Type=Layer)` over
  the NPC's idle / walking with `NPC_IdlePartialBody` (event controller on `iSyncPartialBodyState`; suffixes
  DataSlate, Artifact, CoffeeCup, Briefcase, ...). Its clips hold one arm only: `relaxed_idlepartialbody_artifact`
  = 23 bones, L_Clavicle, L_Biceps, L_Forearm, L_Wrist, L_Arm, left fingers, L_AnimObject1/2; `_coffeecup` = the
  same for the right arm. **Supported hypothesis:** the Layer blend takes per-bone weights from the bones a clip
  holds, so a clip with only the casting arm's bones masks itself. Player_Melee has no such node.

**Which graph runs (HumanRace generated subgraph table, 1,607 rows):**
- **Verified:** player rows are chosen by the equipped weapon's keywords only: AnimOneHanded / AnimKnife / AnimSword
  / AnimUnarmed (and bulky armour, female, zero-G variants) -> Player_Melee.agx (ZeroG: Player_Melee_ZeroG_Wrapping);
  guns -> Player_Gun.agx. No row names a spell or magic keyword.
- **Supported hypothesis:** with a spell in a hand the graph is still the weapon's (empty hand = AnimUnarmed ->
  Player_Melee), so the casting layer has to live in Player_Melee (and Player_Gun later), not in a graph of its own.

**Skyrim's way (Skyrim - Animations.bsa, character behaviours, hkbBoneWeightArray decoded at +48, 99 bones):**
- **Verified:** one arm is masked by per-bone weight arrays on blend children: e.g. `MLh_1HM_Idle_Blend` (spell in
  left hand, sword in right): one child = right clavicle / arm 0.5, forearm, hand, fingers, RMag, Weapon; the other =
  the rest of the body. `MLh_1HM_AttackState_Blend` (sword attack with a spell held): left hand, fingers, LMag and
  the shield node from the magic pose, everything else from the attack. `MRh_Shd_Blend`, `MRh_Torch_Blend`, the staff
  turns and `Equal_Magic_Blend` (dual: each side's arm, spine / head 0.5 each) work the same way; the torch arm fades
  0.5 at the clavicle to 0.85 at the hand.
- **Unresolved:** the BSBoneSwitchGenerator bone data (e.g. `MagicCast_UpperBody_BoneSwitchGen`, the cast-while-
  walking switch) - its weight arrays did not decode at the same offset.

**What this means for the build:**
1. The arm mask is solved by clip content: casting clips hold only the casting arm's bones (clavicle to fingers,
   the AnimObject and magic node), like Starfield's artifact clip. No new mask format needed.
2. The layer has to go **above** `Switch Idle / Attacking` in Player_Melee, so a sword attack in one hand and a held
   or casting spell in the other both play (Skyrim's `MLh_1HM_AttackState_Blend`). That is a graph edit
   (agx_write writes these graphs; docs/armor/animation-port.md), driven by the caster state from S2SCombat through
   graph variables.
3. Starfield's own `CastTarget` / `CastSelf` stay for Starborn powers; ours are separate states.

Items 5 to 7 (grip IK, equip slots, magic nodes) follow below.

### Grip IK, equip slots, where the spell starts (2026-12-08, reading only)
**Grip IK and aim (item 5):**
- **Verified** (all graphs in Starfield - Animations.ba2): third-person Player_Melee has **no** arm IK node; its arm
  bones come from the clips. Player_Gun has `Two Bone IK 'RightArm IK'` (R_Biceps / R_Forearm / R_Wrist to
  R_HandIk, off while `bNoRightHandIK`) and `'LeftArm IK'` (the same on the left, `bNoLeftHandIK`); 1stPerson_Melee
  has the right one only. NPC_Gun and the furniture / vehicle wrappers have them too.
- **Verified** (.afx descriptors): clips switch these off themselves through their variable windows (367 clips set
  `bNoLeftHandIK`, 91 `bNoRightHandIK`). Starfield's own power cast `gun\grippistol\player\casttarget.afx`:
  event **`SpellFireLeftHand` at frame 7**, `bLeftHandCasting` frames 0-47, `bNoLeftHandIK` 0-35,
  `bWeaponLeftToLAnimObject` 0-30 (the melee one has the same, less the IK line).
- So: Starfield's power clip is Skyrim's pipeline already: the clip's SpellFire event moves the hand's caster from
  Ready to Start Cast (the step the S2SCombat probe does by hand). Our casting clips carry the same descriptor lines
  (`SpellFireLeftHand` / `SpellFireRightHand` at the release frame, `bLeft/RightHandCasting`, `bNoLeft/RightHandIK`
  over the cast; af_writer already writes events and variable windows). Nothing to turn off by code.

**Equip slots (item 6), Starfield.esm EQUP / WEAP / SPEL:**
- **Verified:** `BothHands` (00013F45) = RightHand + LeftHand; `BothHandsLeftOptional` (0004334D) = RightHand +
  `LeftHandOptional` (0004334E), a slot of its own. Vanilla guns and a few melee weapons use BothHandsLeftOptional
  (94: Razorback, Cutter, Grendel, Eon, Breach, Kodama, Coachman, Maelstrom, ...); vanilla blades (Wakizashi, Tanto,
  Cutlass), `UnarmedHuman` and 13 others BothHands; 184 DefaultSlot (ship and turret weapons). Spells: EitherHand
  478, **LeftHand 69** (the powers), Voice 35. **Our 8 converted weapons (S2SWeapons.esm) are all BothHands.**
- **Supported hypothesis** (slots, not the equip code): a gun leaves the LeftHand slot free, which is why powers sit
  in the left hand with a gun out; a BothHands blade (ours) claims it, so `EquipSpell(left)` may knock the blade off.
  (That branch's per-hand slots are the fix if it does; BothHandsLeftOptional, as the guns have, would be the other.) A right-hand spell takes the
  weapon's RightHand: spell right means no weapon right, as in Skyrim. Correction (owner, same day): the left blade
  is a real weapon now, not the ARMO of main - branch claude/left-hand-copy-test (not merged; verified in game
  2026-11-24) equips it natively in the LeftHand slot and gives the records their own hand slot in memory
  (`bLeftEquipHandSlots`: right weapon RightHand, left LeftHand). Its notes also **verify** the BothHands clash for
  weapons: "a LeftHand equip bumped the right weapon". So the slots already work per hand: spell right + blade left =
  right weapon off, spell in RightHand; spell left + blade right = left weapon off, spell in LeftHand. Whether
  EquipSpell bumps a weapon the same way is still the in-game check.
- Check in game with the probe: sword drawn, `player.cf "Actor.EquipSpell" 0021C90D 0`, see whether the sword stays.

**Where the spell starts (item 7):**
- **Verified** (exe): `ActorMagicCaster` vtable slot +0x78 (0x1417455d0) finds the hand's node **by name in the
  actor's 3D**: source 0 -> `NPC L MagicNode [LMag]`, 1 -> `NPC R MagicNode [RMag]`, else the head's; the result is
  cached at caster +0x1C8 (slot +0x80 clears it). The cast (0x141758740) takes the launch point from that node's
  world position; when there is none it takes a position from the caster's reference (+0x70: the actor).
- **Verified** (Starfield - Meshes01.ba2): `actors\human\characterassets\skeleton.nif` and `skeleton_facebones.nif`
  hold no node with "MagicNode" in its name. **Supported hypothesis:** today the player's spells start at the
  actor's position, not the hand. The probe's laser will show where.
- Fix: two empty nodes named `NPC L MagicNode [LMag]` / `NPC R MagicNode [RMag]` under L_Wrist / R_Wrist (Skyrim has
  them in the palms), in the 3rd- and 1st-person skeletons. Any node with that name in the 3D works, since the lookup
  is by name.
- The cache keeps the 3D of the view at the first lookup (the player's actor vtable +0x568 picks the 1st- or
  3rd-person 3D through +0x558). A node cached in first person stayed in use in third person, so the spell left the
  1st-person skeleton's hand, beside the body, not the hand seen. The plugin now clears the cache (+0x1C8 = 0, what
  slot +0x80 does) before each hand request and fire (`refreshes_magic_node`), and logs on each request which 3D the
  node came from.
- **Correction (games 11-13, 2026-12-10):** the cache was not why the spell weapon's ball left the left hand. Its
  launch goes through the aimed cast 0x14175d170, which never asks the caster's hand node; its origin fell by the
  left hand. The plugin wraps both calls into the projectile cast 0x14175db40 (+1759FEF from the hand cast,
  +175DAF5 from the aimed cast; bytes checked) and, for the player's hand casters in third person, sets the origin
  to that hand's MagicNode in the 3rd-person 3D (`hand_launch`). Verified in game 13: the ball
  starts at the right hand. In first person the aimed cast started at the eye (owner's casts: right -0.10 forward
  +0.36 up 1.6-1.7); there the origin is now the hand node the caster's lookup finds in the 1st-person 3D (not yet
  run in game). First-person hand animations are still to come.

Next to build, in order: the S2SCombat probe in game (answers the open checks above), then the magic nodes, then the
first one-arm clip set with its layer in Player_Melee.

## Hand magic nodes (step 1, 2026-12-08)

The probe in game (research log 2026-12-08) showed both hands' casters cast once the cast check is skipped: Starfield's
spells cost star power (reason 8); the laser test spell hit where the crosshair pointed, its bolt unseen.

- `fo4sf/magicnodes.py` + `scripts/magic/magic_nodes.py` add `NPC L MagicNode [LMag]` / `NPC R MagicNode [RMag]` as
  leaf NiNodes under L_Wrist / R_Wrist of Starfield's ten human skeletons (3rd and 1st person, male and female, crowd;
  skeleton.nif and skeleton_facebones.nif, which faced actors such as the player are built from),
  written as the loose-file mod `S2S Magic Nodes`:

      python -I scripts\magic\magic_nodes.py --skyrim-data $sky --starfield-data "$sf\Data" --out "$mods\S2S Magic Nodes"

- Placement by the hand's own shape, not world axes (the rest poses differ): a frame from the wrist, the middle
  knuckle, and index minus ring knuckle; Skyrim's node in that frame, in hand lengths, rebuilt on Starfield's hand.
  Skyrim's node sits 1.06 hand lengths along the fingers and 0.5 out from the palm (3rd person; 0.96 / 0.37 in 1st);
  on Starfield's male skeleton that is 14.3 cm from the wrist (Skyrim's: 13.9 cm). Offsets in magic_nodes.json.
- Test spell now ArtifactPowerSolarFlare_Spell 002C5A59 (Starfield's own, a visible fire missile), with
  `bCastSkipChecks = 1` in the installed ini (the star power cost).
- **Unresolved, the in-game check:** whether the casts now leave the matching hand (3rd person shows it), in 1st
  person too, and whether the game reads a loose skeleton.nif override at all.

## Casting moves (2026-12-09, right hand built, not yet in game)

Skyrim's right-hand fire and forget clips (mrh_precharge 4.33 s once, mrh_chargeloop 3.33 s loop, mrh_readyloop 3.83 s
loop, mrh_release 0.83 s, mrh_idle 6.7 s loop) are converted by `scripts/magic/cast_pack.py` (through `scripts/armor/hkx_to_af.py`, beside
the vanilla `melee\unarmed\player\casttarget.af`, CastTarget's descriptor as the template) and played by five new
states in `MeleeActions.agx`, copies of the vanilla CastTarget (upper-body layer, pivot to camera) without its
BeginCastLeft, its sync group and, except on the release, its CastEnd:

| state | tag | entered on | leaves |
| --- | --- | --- | --- |
| Charge | S2S_MRh_PreCharge | S2S_CastRightCharge (any state) | at its end, to ChargeLoop |
| ChargeLoop | S2S_MRh_ChargeLoop | from Charge | loops |
| Ready | S2S_MRh_ReadyLoop | S2S_CastRightReady (any state) | loops |
| Release | S2S_MRh_Release | S2S_CastRightRelease (any state) | at its end, to Idle |
| Idle | S2S_MRh_Idle | from Release; S2S_CastRightStop (any state) | loops; the graph's own any-state links (Unequip, Equip, BlockStart, CastTargetStart, throws, IdleStop, ActionInterrupt) or the next Charge |

Idle is Skyrim's magic-ready stance (added 2026-12-10, owner: "yes"). Skyrim's magicbehavior.hkx (read 2026-12-10,
**verified** from the file): mrh_release's triggers are MRh_SpellFire_Event and MRh_WinStart at 0.167 s, MRh_WinEnd at
0.833 s and MRh_Equipped_Event at its end, which takes MRh_ReadyCast_Behavior back to MRh_Ready_State (mrh_idle); a
press during the release goes straight to a new precharge (MRh_SpellAimedStart); CastStop (NotCasting going true)
leaves the casting state for the magic-ready state. The character stays in that stance until the spells are put away.
Our Idle state drops CastTarget's "Should Pivot to Camera", "Is Attack Not Ready" and "Block POV Switch" flags and
carries no casting variable. Unresolved: whether Starfield's ground punches (not in this machine) play over the stance.

The release descriptor carries SpellFireRightHand at frame 5 (Skyrim's MRh_SpellFire_Event at 0.167 s) and
bRightHandCasting over the clip; the others carry no fire event. Tags, events and the clip list are declared in one SAM
fragment, `Meshes\AnimTextData\Fragments\S2SMagic`.

S2SCombat (`[Casting] bCastAnimations`, `fCastChargeTime`, `fCastFireTimeout`): Charge on the press, Ready once the
caster is ready and the charge time has passed, Release on letting go of a ready spell, Stop on a cancelled cast. A
fire and forget spell then fires when the release clip's SpellFireRightHand arrives, after the timeout, at once when the
graph refuses the release event, or not at all if the caster already left Ready (the game fired it itself, which the
log reports). Concentration spells get only the Charge and Stop moves for now.

Open (in game): whether the loop states loop; the stance from the front, and what ends it. Next: the left hand (mlh_, with MLh_PreReady), concentration
(Mx_PreAimedCon, the AimedConcentration loop), first person.


## Spell weapon (2026-12-10, right hand, first game test done)

Owner, 2026-12-10: "can we get spells as their own weapon". In Skyrim a spell in a hand is drawn and sheathed like a
weapon (mrh_equip / mrh_unequip), the drawn character stands in the magic-ready pose (mrh_idle) and walks and runs with
the mag_* clips, and the hand's attack button charges and casts. Starfield picks the player's drawn set by the weapon's
keywords (the generated table's Weapon rows; an esm entry with one keyword more wins, verified for the stances), so a
spell is a weapon of its own:

* **S2SStances.esm** (`scripts/armor/stance_plugin.py`, `MAGIC_HANDS`; it is the one HumanRace override): the keyword
  `S2S_AnimMagicRight` (01000838) and, per third-person player AnimUnarmed row (8: male / female, bulky armor, zero-g),
  a copy with that keyword added to the weapon keywords and `melee\s2s_magic\right` first (then the unarmed folders).
  The weapon `S2S_SpellWeaponRight` "Spell (right hand)" (0100083A): a copy of the vanilla Cutlass (the iron weapons'
  template) without its model, object templates, attach points, naming rules and description; AnimOneHanded,
  AnimSword and WeaponTypeMelee1H swapped for AnimUnarmed, WeaponTypeUnarmed and the hand's keyword. FormIDs are fixed
  per hand from `MAGIC_INDEX` (the left hand's keyword and weapon are reserved after the right's).
* **Clips** (`scripts/magic/spell_weapon_pack.py`, 27 clips): mrh_equip -> equip; mrh_unequip -> unequip,
  ready_unequip; mrh_idle -> ready_idle, ready_idle_taunt01 / 02; mag_walk* -> ready_walk*; mag_run* -> ready_jog*
  and ready_run*; magic_sprintforward -> sprint. Ready_ only: Starfield's mood variable iSyncRelaxReadySneak
  (ActorStateController.agx, **verified** from the file: Relaxed on RelaxedStart and Unequip, Ready on ReadyStart,
  attacks and CastTargetStart / CastSelfStart, Sneak, Alert on AlertStart) picks the Relaxed_ or Ready_ clips, and the
  Relaxed_ ones are also the sheathed weapon's (first game test: the magic pose showed sheathed). Each through `hkx_to_af --replace ... --into` with
  the vanilla unarmed descriptor (player folder first) under the vanilla file name and tag, in place (no root motion:
  Starfield moves the player). Tags without a vanilla descriptor are left out (ready_jogforwardleft and the relaxed
  forward-left walk / jog / run): those, the start / stop steps, turns, jumps and hit reactions fall back to the
  fists' clips.
* **S2SCombat** (`[Casting] bSpellWeaponAttack`, `sSpellWeaponKeyword`): every 0.5 s it asks whether the right-hand
  weapon carries the keyword (Papyrus GetEquippedWeapon + HasKeyword); drawn (weaponDraw / weaponSheathe, or
  IsWeaponDrawn when it comes on) the attack button (PrimaryAttack: left mouse, right trigger) is the right hand's
  cast key and is kept from the game (no punch); the casting moves above play from it. `combat::SpellAttack` keeps a
  press and its release together. Skyrim never relaxes a drawn spell: while the spell weapon is drawn and the graph's
  iSyncRelaxReadySneak reads Relaxed (0) or Alert (3), S2SCombat sends ReadyStart (`combat::SpellReadyKeeper`, at most
  every 0.5 s), so the character stays in the magic stance and every cast starts from it (the cast states are an
  upper-body layer over that idle; from the relaxed arms-down idle the cast started from a plain standing pose).
  The attack button is kept from the game's controls too (Hooks.cpp ControlsInput), not only from the UI: in the
  second game test the kept Ready stance let the press start Starfield's unarmed punch combo.
* **Casting moves under the spell weapon:** the pack also writes the five casting clips (S2S_MRh_PreCharge,
  ChargeLoop, ReadyLoop, Release, Idle) into the spell weapon's folder from Skyrim's clips as they are, without
  cast_pack's --upright-body (which sets hips, spine and legs to rest for Starfield's straight-legged idle). Standing,
  the cast layer shows the clip's legs too (third game test: from the first cast on, the stance became the upright
  clip's straight legs with the hand at the chest, until a new draw). Under the spell weapon the idle is Skyrim's
  stance, so Skyrim's own casting clips fit it; other weapons keep cast_pack's upright set (melee\unarmed\player).

Needs the Creation Kit's GenerateAnimInfo run over S2SStances.esm (a new folder; as for the stances) before the clips
are found. Unresolved until the game test: whether a weapon without a model draws and sheathes cleanly, whether the
converted loops play at the right pace for the player's speed, whether the stance and the cast moves layer as with the
fists. Skyrim's PC buttons are per hand (left mouse the left hand, right mouse the right); with one spell weapon the
attack button casts it. Next: the left hand (mlh_, its own weapon and keyword), a spell in each hand, sword + spell.


## First person (2026-12-10, right hand, game 15 done)

Owner: in first person the spell weapon showed no hand moves and the ball did not leave the drawn fist. First person
has its own graph (`1stPerson_MeleeActions.agx`, idle state "None") and its own skeleton, so the S2S_Cast* events
did nothing there (research log, 2026-12-10). The packs now build both views with `--first-person`:

* **Casting moves:** `cast_pack.py --first-person` converts Skyrim's `_1stperson` mrh_ clips (through
  `hkx_to_af --first-person`: Skyrim's skeletonfirst.hkx, Starfield's `_1stperson` skeleton, no foot plant, each hand
  anchored to the camera bone so it is drawn where Skyrim draws it) and adds the same five states, events and tags to
  `1stPerson_MeleeActions.agx` (template: its CastTarget, beside `_1stperson\animations\common\casttarget.af`). The
  clips go to `_1stperson\animations\melee\unarmed`; the S2SMagic fragment lists that folder too.
* **Spell weapon:** `spell_weapon_pack.py --first-person` writes 19 1st-person clips (equip, unequip, idle and the
  idle flavours, walk / run in four directions, sprint) and the five casting clips into
  `_1stperson\animations\melee\s2s_magic\right`.
* **S2SStances.esm:** `stance_plugin.py` adds, per 1st-person AnimUnarmed weapon row (flags `01 00 01 00`), a copy
  with the hand's keyword and `_1stperson\...\melee\s2s_magic\right` first. Rebuild it, then run the Creation Kit's
  GenerateAnimInfo over it again (a new folder).

```powershell
python scripts\magic\cast_pack.py --calumi <CALUMI.Animation.dll> --skyrim-data <Skyrim SE Data> --starfield-data <Starfield Data> --out <S2S Magic Nodes mod folder> --first-person
```

```powershell
python scripts\magic\spell_weapon_pack.py --calumi <CALUMI.Animation.dll> --skyrim-data <Skyrim SE Data> --starfield-data <Starfield Data> --out <S2S Magic Nodes mod folder> --first-person
```

Where the ball starts: the plugin moves the first-person launch to the 1st-person RMag (game 14). With the vanilla
fists pose that node is inward of the drawn fist, so the ball showed just right of the centre; with these clips the
right wrist, RMag's parent, is at the casting hand (offline: the ready hand 31° right and 25° down of the view centre,
the release palm ~16° right and ~6° down). The launch log now prints the launch point and the 1st-person Camera,
wrists and MagicNodes in the camera's own frame. No FOV conversion is needed (fFPGeometryFOV is never read).

Game 15 (research log, **verified**): the 1st-person graph takes Charge / Ready / Release, the drawn right hand charges,
holds and pushes, and the ball leaves the drawn palm at the same spot on every cast (camera frame +0.15 right, 0.72
ahead, 0.13 down, within 2 mm over 7 casts). Open: a short tap also casts; the left hand (mlh_) is next.


## Left hand (2026-12-10, game 16: casts in both views)

Owner: "Can we try the left hand now, we're probably have to take how we added left handed weapons to achieve it".
The native left-hand blade (branch claude/left-hand-copy-test, merged; verified in game 2026-11-24) goes into
Starfield's own LeftHand equip slot (`iLeftEquipKey`, `sLeftEquipWeapon`), each record in its own hand slot
(`bLeftEquipHandSlots`), and Papyrus `GetEquippedWeapon(1)` names it. The left spell weapon takes the same path:

* **S2SStances.esm** (`MAGIC_HANDS = ("Right", "Left")`): the keyword `S2S_AnimMagicLeft` (01000839), the weapon
  `S2S_SpellWeaponLeft` "Spell (left hand)" (0100083B) as the right one but with ETYP **LeftHand** (00013F43;
  `MAGIC_WEAPON_SLOTS`), the left test spell `S2S_TestSpellLeft` (0100083D), and the left rows (3rd and 1st person,
  `melee\s2s_magic\left` first). The right weapon keeps the template's BothHands. Rebuilt, nothing existing changes
  (10 race entries and the three records added).
* **Clips:** `cast_pack.py` and `spell_weapon_pack.py` with `--hand Right --hand Left --first-person`: Skyrim's mlh_
  casting clips as S2S_MLh_* states (SpellFireLeftHand, bLeftHandCasting) beside the right hand's in both graphs, and
  the mlh_ draw / stance / walk clips in the left folders.
* **S2SCombat** (`sSpellWeaponKeywordLeft = S2S_AnimMagicLeft`): every 0.5 s it asks `GetEquippedWeapon(1)` for the
  left keyword as it asks `(0)` for the right one. While the left spell weapon is drawn the aim / block button
  (SecondaryAttack: right mouse, left trigger) is the left hand's cast key, kept from the game (no block, no timed
  block window); the attack button stays the right hand's (`combat::spell_button_hand`). Skyrim PC has the mouse
  buttons the other way round; this keeps the right hand's button where it was. The left equip gives a left spell
  weapon no dual stance (it is no blade). The launch already follows the hand: source 0 goes to LMag in third person
  and to the caster's 1st-person node in first person (`hand_launch`).

To put it on: add 0x1200083B (S2SStances.esm at load order 12), set `sLeftEquipWeapon = 0x1200083B`, and press
`iLeftEquipKey` (53, the / key) with any weapon or the right spell weapon drawn; press again to take it off.

Unresolved until the game test: whether the stance rows follow a left-hand weapon's keywords at all (the drawn set is
picked from the right weapon's: with fists right, the left hand's mlh_ stance may not show), whether the left hand's
casting states play over the right weapon's stance, whether both hands' casting can overlap (one upper-body state at a
time: a left cast ends a right one's moves).

Game 16 (research log, **verified**): the left equip and the plugin's poll find both spell weapons, right mouse casts
the left hand in both views, and the ball leaves the left hand node: in first person from the drawn left palm, the
same spot each cast (camera frame 0.14 left, 0.74 ahead, 0.05 down), in third person from the 3rd-person LMag. Open:
in third person the left arm swings out to the side on the release instead of thrusting forward (supported
hypothesis: the left casting clips come from cast_pack's upright-body set, since the drawn set follows the right
weapon); a left-only draw (fists right) not tried.

Game 17 (2026-12-11, **verified**): each spell weapon folder now holds both hands' casting clips
(`spell_weapon_pack.folder_cast_hands`), so with the right spell weapon drawn the left cast plays Skyrim's own mlh_
clips: the body stays in the bent-knee casting stance and the left arm thrusts forward; the ball starts in front of
the body. Still open: a left-only draw (fists right), both hands at once.
