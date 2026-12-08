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
