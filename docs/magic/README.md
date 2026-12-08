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
