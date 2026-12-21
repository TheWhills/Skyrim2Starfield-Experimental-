# Creatures: the Riverwood chicken first

Goal: Skyrim's creatures in Starfield on their own skeletons (no retarget), the approach tes4skyrim takes for
Oblivion / Morrowind creatures (docs/research/tes4skyrim.md). The chicken comes first: 33 bones, 20 clips, ambient.
Probe: `scripts/armor/creature_probe.py` (read-only).

## Every Skyrim creature: where it stands (Claude, 2026-12-21)
Source: `creature_auto.py` over Skyrim.esm, Update, Dawnguard, HearthFires and Dragonborn (161 races), the installed
S2SCreatures.esm, and the in-game notes below. About 60 % of the list has never been built.

| | races |
|---|---|
| Creature races an NPC uses | **112** |
| Built and installed | **43** (42 animals + the dragon) |
| Seen in game, of those 42 | **9** (list below) |
| Not built: no Starfield body set up | **68** (3 of them dragons) |
| Left out on purpose | 1 (DLC2FakeCoffinRace, a quest prop without a body) |
| Creature races no NPC uses | 10 (last table) |
| People's races, not creatures | 39 |

**Installed since 2026-12-21 13:28:** all 42 animals on their own Skyrim graphs (`C:\Modding\work\s2s\creatures_all_b\final`, rules and first run below; the files they replaced are in
`stale\creatures_before_all_b_2026-12-21`). "Seen in game" in the table is from the earlier build on Starfield's graphs unless it says own graph.

**Missing on every built animal:** its own Skyrim sounds; the foot-plant block in its clips (byte 50 is 0 in both builds, so feet may drag: the fix,
af_writer.foot_plant_preamble, is on claude/items and covers human legs only). Every animal has Skyrim's reach and those of Skyrim's attacks that its graph plays. Fur layers (wolf's mane,
cow's back) are drawn as solid plates: their materials have the cutout (HasOpacity, threshold), the game does not show it; not looked into. Only the wolf and chicken were seen dying; one dead deer was seen. "Seen" is
one or two runs each, so *supported* unless it says verified.

### Built (42 animals)
| Skyrim races | base | Skyrim temperament | seen in game | missing / to check |
|---|---|---|---|---|
| WolfRace | QuadrupedA | hunts | **verified:** walks, runs, goes limp when killed; charges from 15 m and attacks. Own graph: stands and moves by the player, 4 bites landed, 4 again in the third run | fur plates; few of its attacks land |
| BearBlackRace | QuadrupedA | hunts | charges from 15 m and attacks. Own graph: 12 hits with 5 attacks in 26 s, then none for 140 s; without the stamina cost 21 hits in 2 min | small dark slits in the fur; death |
| BearBrownRace, BearSnowRace | QuadrupedA | hunts | no | everything (same clips as the black bear) |
| TrollRace | QuadrupedA | hunts | on its own Skyrim graph: idles, walks, runs, turns and attacks, "looks right to me" (owner, 2026-12-21, third run) | why it sometimes stands by the player without attacking; blocking, bleed-out |
| TrollFrostRace, DLC1TrollRaceArmored, DLC1TrollFrostRaceArmored | QuadrupedA | hunts | no | everything |
| ChaurusRace | QuadrupedA | hunts | model, idle, walk, turn | charge not tried since the wild-animal fix; its spit (a clip is mapped, no projectile) |
| ChaurusReaperRace, DLC1_BF_ChaurusRace | QuadrupedA | hunts | no | everything; the spit |
| MammothRace | QuadrupedA | territorial | model, idle, walk, turn | warning, then charge |
| DeerRace | QuadrupedA | flees | idles, grazes, lies down, flees from 12 m; lies on its side when dead | - |
| ElkRace, WhiteStagRace, DLC1DeerGlowRace | QuadrupedA | flees | no | everything |
| CowRace | QuadrupedA | tame | walks about, ignores the player. Own graph: walks, turns, comes back | fur plates; death |
| ChickenRace | Critter | tame | **verified:** idles, walks, turns, dies | falls stiffly |
| HareRace | Critter | flees | model, idle, walk, turn | fleeing not tried since the fix |
| FoxRace, GoatRace | QuadrupedA | flees | no | everything |
| GoatDomesticsRace | QuadrupedA | neutral, from an audio-only NPC | no | everything; should be tame |
| HorseRace, CartHorseRace | QuadrupedA | tame | no | everything; no walk-back clip; riding |
| SabreCatRace, SabreCatSnowyRace, DLC1SabreCatGlowRace | QuadrupedA | hunts | no | everything |
| SkeeverRace, SkeeverWhiteRace | QuadrupedA | hunts | no | everything |
| HorkerRace, DLC2BoarRace | QuadrupedA | territorial | no | everything |
| DLC2MountedRieklingRace | QuadrupedA | hunts | no | everything; the rider's weapon |
| DogRace, DogCompanionRace, DA03BarbasDogRace, DLC1HuskyBareRace, DLC1HuskyArmoredRace, DLC1HuskyArmoredCompanionRace | QuadrupedA | neutral | no | everything; following the player |
| MG07DogRace | QuadrupedA | hunts | no | wears the base creature's skin (Skyrim's is effect shaders only) |
| C06WolfSpiritRace, DLC1DeathHoundRace | QuadrupedA | hunts | no | everything |
| DLC1DeathHoundCompanionRace | QuadrupedA | neutral | no | everything; following the player |

### Not built (68)
The base is a proposal. Starfield's animal bases that can sidestep (HexapodA, OctopedeA, MantidA, Terrormorph) suit Skyrim's
bipeds and spiders, which strafe; BipedA and QuadrupedA cannot (their graph is Creature_NonStrafing; verified).

| Skyrim races | proposed base | what the converter still needs |
|---|---|---|
| GiantRace, C00GiantOutsideWhiterunRace, DLC2GhostFrostGiantRace | two legs: BipedA or Terrormorph | the base; the club |
| WerewolfBeastRace, DLC2WerebearBeastRace | two legs | the base; runs on all fours |
| DLC1GargoyleRace, DLC1GargoyleVariantBossRace, DLC1GargoyleVariantGreenRace | two legs | the base; breaking out of stone |
| DwarvenCenturionRace, DLC1LD_ForgemasterRace | two legs | the base; steam breath |
| AtronachFrostRace, AtronachFlameRace, DLC2LurkerRace | two legs | the base; ranged magic (flame, lurker) |
| SprigganRace, SprigganMatronRace, SprigganEarthMotherRace, DLC2SprigganBurntRace, HagravenRace | two legs | the base; spells |
| DraugrRace, DraugrMagicRace, DLC2HulkingDraugrRace, DLC2AshSpawnRace | two legs | the base; **weapons in the hand**, bows, shields, shouts |
| SkeletonRace, SkeletonNecroRace, SkeletonArmorRace, RigidSkeletonRace, DLC2RigidSkeletonRace, DLC1BlackSkeletonRace, DLC1SoulCairnSkeletonArmorRace, DLC1SoulCairnSkeletonNecroRace, DLC1SoulCairnKeeperRace | two legs | the same as the draugr (same graph) |
| FalmerRace, FalmerFrozenVampRace, DLC2RieklingRace | two legs | the base; weapons in the hand |
| MudcrabRace | HexapodA | the base (sideways walking); hiding as a rock |
| FrostbiteSpiderRace, FrostbiteSpiderRaceLarge, FrostbiteSpiderRaceGiant, DLC2ExpSpiderBaseRace, DLC2ExpSpiderPackmuleRace | OctopedeA | the base; the poison spit |
| DLC2AshHopperRace | HexapodA | the base; counted as 8 legs, it has 6 (its teeth count as feet) |
| DwarvenSpiderRace | HexapodA | the base; counted as legless, it has 6 (its hips are only 0.18 m up) |
| DLC2DwarvenBallistaRace | QuadrupedA or HexapodA | counted as legless, it has 4 feet; the bolt shot |
| DwarvenSphereRace | two legs | counted as legless: it rolls on a wheel and unfolds to fight; blade and crossbow |
| DragonPriestRace, DLC2AcolyteDragonPriestRace, SkeletonNecroPriestRace, DLC2SeekerRace | FloaterA | counted as two-legged, they float; spells |
| DLC1VampireBeastRace (vampire lord) | two legs | the base; switching between walking and floating; spells |
| WispRace, WispShadeRace, AtronachStormRace, dlc2AshGuardianRace | FloaterA | the base; ranged magic |
| IceWraithRace, DLC2dunKarstaagIceWraithRace, MagicAnomalyRace, dlc2SpectralDragonRace | FloaterA | the base |
| WitchlightRace, SprigganSwarmRace, DLC1SoulCairnSoulWispRace, DLC2dunInstrumentsRace | FloaterA | the base; a body made of effects (one or two bones) |
| DLC2NetchRace, DLC2NetchCalfRace | FloaterA | counted as two-legged, they float 5 m up |
| DLC1ChaurusHunterRace | FlyerA or FloaterA | counted as two-legged: it hovers at 2 m and flies in fights |
| SlaughterfishRace | SwimmerA | the base; needs water that Starfield's swimmers path in (unresolved) |
| AlduinRace, UndeadDragonRace, DLC1UndeadDragonRace | the dragon's | after the dragon works: they use its graph and its rules |

### Creature races no NPC uses (10)
DLC01SoulCairnBonemanRace, testDraugrRace (draugr graph); DLC1HuskyBareCompanionRace, ccBGSSSE035_NixHoundCompanionRace,
ccBGSSSE036_BoneWolfCompanionRace (dog); DLC2MudcrabSolstheimRace; DLC2ThirskRieklingRace; SwarmRace (witchlight);
DragonBlackRace, DLC2DragonBlackRace. The converter skips a race without an NPC, because temperament comes from one. Each shares
a skeleton with a race above, so it can follow at no extra cost with that race's temperament.

### Which dragon work the other creatures get (2026-12-21, owner: "make sure we are building based on what will be the best long term for a converter")
There are two ways to animate a converted creature, and only the dragon uses the second:
* **A, clips on Starfield's graph** (all 42 animals): Skyrim's clips fill the slots of a Starfield animal's graph. It moves and fights soon,
  but only as that Starfield animal can: what has no slot (blocking, bleed-out, ambush, weapon stances, most attacks) is dropped.
* **B, Skyrim's own graph translated** (the dragon: behavior_to_agx, skyrim_expressions, S2SBehavior.dll): the creature keeps its own
  states, attacks and events. Starfield supplies the AI and the race.

| dragon work | the other creatures today |
|---|---|
| rig, size, ragdoll, animation tables without the kit, stand-ins for missing clips, wild-animal fields | have it |
| Skyrim's reach (own unarmed weapon) | 30 of 42 |
| graph translation, clip events and hit times, graph logic, turn hold, move events from Speed | no: a hand-written `rig_graph` in dragon.json switches it on |
| Skyrim's attacks on the race | no: needs B |
| spells and shouts the AI casts | no: needs a hand-written `breath` |
| combat style from Skyrim | no: only its flight section is converted |
| S2SFlight, hover ring, forced breath, bank / pitch blends | dragon only, and should stay so |

**Does B fit the others? (verified offline, nothing built):** the dragon's translator, unchanged, takes 70 of the 86 creature behaviour
files. 3 of the 16 failures are distance-LOD files. 12 of the other 13 pass once a condition may stand in its own parentheses (scratch
patch; this includes the four-legged graph shared by ten folders, and the draugr's: 231 clips). The horse compares two variables.
Still empty after translation: `BSCyclicBlendTransitionGenerator` in 23 files that translate, 29 times in the draugr's. A ground creature on B moves
and fights in game (the troll, one run, below). The dragon's own ground walk does not work yet; that was traced to
path finding, not to its graph.

**The troll on B, first run (2026-12-21 11:43, supported: one run).** Owner: "the attack looks right, it idles (sometimes looks frozen) and
when it walks it slides a bit". The shots show about 5 s of creeping, then one fixed pose for 82 s, until the player moved. Fixed as
rules for every translated graph (these did not cure it, see the second run):
* **Turns:** Skyrim ends a walk or turn blend with a copy of its slowest clip at 1/20 speed; its `TurnDelta` is a turn rate (verified: the
  180 degree clip lasts 1 s and sits at 180, the 90 degree one at half speed at 90), and we fed it Starfield's angle left. Now those copies are left
  out, the clip nearest the angle plays at full speed and ends on the heading (NT_SET_ORIENT, as every shipped creature turn has).
* **Sliding:** Starfield's own walks all stand behind an NT_SPEED_SCALE, which fits the clip to the actor's speed (verified, 45 nodes); ours had
  none. And the troll moved at its template's 2.0 / 5.5 m/s on clips made for 1.47 / 3.85. Now a speed scale stands around each walk, and the race
  carries Skyrim's walk, run and back speeds, read from the movement type its own graph names (iState_TrollDefault).
* The rules also run on the other creatures' graphs (offline): 83 of 86 files translate, 150 walks and 40 turns wrapped. The sphere and
  the ballista get no speed scale yet.
* `--behavior-log troll` makes a test build whose plugin log names the troll's states, speed and heading, so a freeze names itself.

**Second run (2026-12-21 12:02, with the state log): looping clips played one round and held their last frame.** While the troll ran at a
steady 3.85 m/s its foot events came for one round of the clip after each start and then stopped, for 10 s and more (3 walks, 1 chase); it stood
in H2H_IdleStanding for the last 107 s without visible movement. Speeds were right (walk and run up to 3.85 m/s). It bashed three times and
attacked once, then did not attack again although the player stood 15 degrees off its facing: not explained.
* **Cause (verified in Starfield.exe 1.16.244):** every clip name has a play-once byte. The reader gives 1 to the names of `anim_actions.xtbl` and 0 to those of
  `anim_states.xtbl`; none of the 9,760 shipped play-once clips is in the second. We listed all new names in the first, and SAM, which brings them in,
  gives every name 1 whichever table it is in (its source, TagRegistrar.cpp). That this byte is what stopped our clips: supported (cured in the third run).
* **Fix:** creature_tables lists a complete translation's looping clips (is_state 1 in the .afx, 42 for the troll) in
  `anim_states.xtbl`; the new plugin S2SAnimTags registers those names with 0. The dragon's 38 looping clips have the same byte; they are
  left as they are for its own session to decide.

**Third run (2026-12-21 12:22, looping names registered as looping; supported: one run).** Owner: "looks right to me". The plugin registered the 42 names
before SAM did. Of the seconds the troll moved through at over 1 m/s, 44 of 49 had foot events (second run: 4 of 18); the longest gap, 4 s, is the owner's open
console, which pauses the game. 15 hit frames (5 before), 12 bashes, two kinds of attack, no crash. Seen in the log, open:
* For the last 11 s it stood in H2H_IdleStanding with the player 20 degrees off its facing and did not attack, as in the second run. Not explained. It was
  out of the picture, so the shots do not show whether a long idle keeps moving; the owner's word is the evidence for the idle.
* With detection switched off (`tdetect`) it walked slowly at a boulder for 27 s until it was hit. Path finding or the search package: not looked into.

**What the troll on B is.** `creature_build.py --own-race --skyrim-graph troll` needs nothing in
the troll's profile. Verified on the built files: 98 states and 14 graph files, 100 clip names (82 since the near-stopped copies are left out) that all have a clip, every graph
reference resolves, no condition on a variable Starfield lacks; all 17 of Skyrim's troll attacks are on the race, each pointing at its
own clip. The rules (behavior_to_agx `complete`, off for the dragon, whose 38 graphs come out byte-identical):
* The state graph is Skyrim's; death, knock-down, bleed-out, stun and draw / sheathe around it stay Starfield's.
* Skyrim's moveStart / moveStop and turnLeft / turnRight events become conditions on what Starfield's engine sets itself
  (iSyncIdleLocomotion, NPCHeadingOffset), so a ground creature needs no plugin program (supported, not seen in game).
* Transitions into a nested state start there (attack B is not attack A), direction blends close their circle, clips keep Skyrim's
  speed and crop, blended walks keep step by foot.
* A creature's input is added to the shared vanilla graph on top of the ones already there; the vanilla part stays as shipped.

Known gaps: a layer on a few bones is left out (the combat idle over the troll's combat turn); random starts take the first (the recoils);
stagger sizes are assumed to be 0 / 1 / 2. On `complete`, 79 of 82 creature files translate; the
other 3 are distance-LOD files without a state machine.

**All 42 animals on B (2026-12-21; owner: "I'd say rebuild").** What the other animals
needed beyond the troll, each a rule for every translated creature (tests/test_linked_graph.py; the dragon's 38 graphs stay byte-identical):
* **Behaviour in several files.** Ten four-legged families are `<X>Behavior -> QuadrupedBehavior -> ForwardLocomotion + NonCombatIdle` (verified on the
  files). They are read as one tree, events and variables joined by name; the animal's own file sets the start values, so the shared graph knows it is
  a wolf (iCharacterSelector 10) or a cow (1). A wrapper right inside a wrapper is followed too: before, most of the bear's graph was lost.
* **Mirrored clips are mirrored.** The four-legged animals' right turns and some right attacks and recoils are the left clip played mirrored. The build now writes a
  mirrored clip for each (verified on the built files: deer, cow and wolf turn +90 left, -90 right).
* **Plain turning clips** end on the heading like every shipped creature turn (a set orient around them; the troll's blended turns had it already).
* **`iState` is held.** Skyrim's is the species' movement number, Starfield's its engine's movement type: the graph no longer reads or writes it.
* **Backing up** goes by Starfield's walking direction, with the limits of Starfield's own animal graph.
* **Run and walk limits** (runStart above 425 units/s, walkStart below 375) are asked of Starfield's Speed directly. With this none of the 42 needs a S2SBehavior program.
* **Grazing, howling, looking around.** Skyrim's engine starts these from its IDLE records, and Starfield never sends those names. The graph now raises them itself with timers
  around the standing clip, as Starfield's own graphs do (SoarStart, GrazeStop). Chance, pause and race come from the records (`skyrimidles`): deer graze and forage, only
  wolves howl, bears dig and shake, cows moo, goats lie down. How often Skyrim draws an idle is in no record: 8 s is chosen.
* **Combat stance.** The animals' combat walk and idle hang on combatStanceStart, which Skyrim sends when an actor draws (ActionDraw, ten families). It is
  now Starfield's draw event (Equip / Unequip), like the troll's weapons. That Starfield sends it to an unarmed animal: supported by the troll only.
* **Attacks** are those of Skyrim's race that the creature's graph plays. Skyrim lists more: the wolf's four single swings, the deer's ten lunges, the cart horse's nine have
  no transition in their graph (verified), and the boar's and horker's right swing hangs on bMirroredAttack, which nothing in the graph changes. Chicken and hare have none.
* **Warnings.** The event Skyrim sends to warn someone off (ActionIdleWarn: growl, stamp, roar) is now Starfield's threat display (DynamicThreat). The two horses, the skeevers and
  the tame goat have none in Skyrim. Whether Starfield's AI sends it to our races: not seen.

**First run of four of them (2026-12-21 13:28, supported: one run; cow, deer, bear, wolf at Riverwood, 183 s).** No crash. Read from 135 shots, the hit log and the attack picker log
(`tests\2026-12-21_1328_animals_own_graph`):
* Cow: walks away, turns, walks back, its legs in step. Not in the picture after 14 s. Deer: never in the picture, so nothing is known about it.
* Bear: from 13 s on 12 hits with five of its seven attacks (AttackStart_ForwardPower, StandingPower, ForwardPowerShort, Attack1, Attack2). Then it stood by the player to the end, breathing,
  without an attack, as the troll had. Wolf: stood and moved beside the player, 4 hits in the last 10 s (first written down as 3). No warning, howl or grazing was seen, in either direction no evidence.
* **Why it stops (code verified, cure not yet run in game):** the AI went on asking for an attack about four times a second and the picker returned none. Its filter (FUN_141d42df0) lets an
  actor whose value has run out use only attacks that cost nothing. All 396 attacks Starfield ships cost 0, Skyrim's cost 1, and we had copied the 1. That the value had run out: supported
  (the picks stop after 12 and never return). Now a translated creature's attacks cost nothing, and Skyrim's power (4) and turning (0x10) flags are kept, which Starfield's own attacks
  carry in the same places. The wolf was given an attack 59 times (logged picks) and hit the player 4 times: not explained; the log records hits on the
  player only, so its target may have been another animal.

**Second run, with the cost and flags changed (2026-12-21 13:41, installed; `tests\2026-12-21_1341_animals_no_stamina`): the game crashed 33 s after the spawn, so the change is neither
confirmed nor refuted.**
* **It crashed in our own S2SCombat.dll, not because of the attack data (verified: the game's dump, the plugin's debug file and a test that reproduces it).** The owner did not close it.
  Starfield writes a dump into its own folder (`Starfield_12-21-18-44.dmp`, the name in UTC) although neither Windows nor S2SCrashLog recorded anything: access violation reading -7 at
  S2SCombat.dll+66d65 = `rtti_class_name` (controller.cpp:274), from `ActorSlots` and the hit handler (Hooks.cpp:343, 388).
* Cause: when a hit's target is not an actor, the plugin searches the hit event's words for actors, for a log line. One word pointed at an object whose first 8 bytes are 1; the class
  name is looked up at 1 - 8, and the check "may this be read" added the length to that address, which wraps to 1 and passes. The hit was the bear's (its weapon 17000D43 is in the event).
* Any creature can set it off: eight of the dragon's runs did the same search 30 times and got away with it. Fix (length compared without adding, no class below address 0x10000, test):
  built from the camera-lock line, installed 2026-12-21 14:28, not yet committed there (patch in the shared note).
* Deer, first time in the picture: stands, stretches its neck and calls, runs off past the player at 5 s. Bear: charges in, 1 hit (AttackLeft1). Wolf: 2 hits with Attack1 at 28 s; in the first
  run its first hit came after 3 min.

**Third run, same creatures, with the fixed S2SCombat.dll (2026-12-21 14:28; `tests\2026-12-21_1428_animals_hit_fix`): 285 s after the spawn, no crash (supported: one run).**
* Crash fix: two hits on something that is no actor went through the search that crashed before.
* Bear: 21 hits from 14:31:07 to 14:33:04 with four attacks (Attack2, StandingPower, ForwardPowerShort, AttackLeft1); the picker gave it 25 attacks over the two minutes. At Skyrim's cost it
  got 12 in 26 s and then none in 140 s. So the missing stamina cost is the cure: supported.
* Wolf: 4 attacks picked, 4 hits, the last at 14:31:45; then none although it asked on for over a minute. Unresolved (the bear often stands between it and the player; its strike angle is
  Skyrim's 35 degrees).
* From 14:33:05 to the end neither attacks: both pace to and fro in front of the player and the AI asks for an attack 12 times in 110 s instead of four times a second. Every hit had moved
  the player (the view shifts at the hits), at last behind a small tree by the wall. Hypothesis: they have no path to that spot. Not shown to be wrong with the animals.
* Deer: walks, looks round, gallops off at 5 s. Bear and wolf walk and turn with their legs in step.

Still missing on B: what an idle does outside the standing state is left out, because the animal could not leave it when attacked (dogs sitting, lying and barking; chickens, hares and
chaurus sleeping; bears lying); 90 and 180 degree fixed turns, swimming and the horse's sprint are in the graph but nothing starts them; Starfield's own hiding is gone with its body
graph; the get-up after a fall is Starfield's; clips are registered by name for all creatures together, and five names loop in one animal and play once in another (Main_Idle:
goat, mammoth). Each of the five sends its own end on its last frame, so none should repeat, but a sixth might not (creatures_all_b/names.py lists them); some walking clips curve (the cow's side walks carry 88 degrees), not seen in game.

DLC races are now read everywhere. In the next build the 12 creatures without Skyrim's reach get it (42 of 42).

### Order proposed
1. General groundwork: the converter works out the `rig_graph` settings by itself, the parentheses fix, the cyclic blend, DLC races read
   everywhere, the body-plan rule for the eleven races counted wrongly above. With tests.
2. **Prove B on the troll** (done: holds, third run above; the other 41 are rebuilt on it; bear, wolf and cow seen in one run)**:** it is built the A way and was seen attacking, so the two can be compared. If B holds, it becomes the default
   and A the fallback; if not, stay on A and say why.
3. The new bodies on the way that won: mudcrab, spiders, ash hopper, dwarven spider; then two legs without weapons; then FloaterA; then
   SwimmerA. Then rebuild the 42 animals the same way.
4. Spit, spells and breath as one general rule (creature_spells, taken from Skyrim's records instead of a hand-written `breath`).
5. Weapon users last (16 races): B brings their weapon stances and swings; holding the weapon is unresolved.

## What the probes showed (owner's runs, 2026-11-17)
* Verified: Skyrim ChickenRace 000A919D: skeleton 'NPC Root [Root]' 33 bones + a 7-bone ragdoll skeleton, one
  behaviour (ChickenBehavior.hkx), 20 clips (list in docs/research/tes4skyrim.md).
* Verified: a Starfield creature RACE names ANAM skeleton .nif, NAM5 .rig, NAM6 root graph, DNAM default folder, then
  SGNM subgraph + SAPT folders. Graphs are shared by many skeletons (Creature_Root: 13 races; Critter_Root: 4).
* Verified: CritterRace 000176B6 (Critter_Root -> Critter_NonStrafing -> pathing / idle locomotion / idle turning,
  deaths, staggers, attacks, ranged attack, tunneling, look-at, flinches, jumping, knockdowns; Furniture) has 54 clips
  in Actors\Critter\Animations under PLAIN tags (no Relaxed_ / Ready_ prefixes, unlike QuadrupedA's 159). Its
  Critter_NonStrafing switches by prefix Idle / Attacking and by suffix on iSyncIdleWalkRun (Idle / Walk / Run).
* Verified: QuadrupedARace (Creature_Root -> Creature_NonStrafing, 22 subgraphs incl. graze, hide, bleed-out,
  dodges) has 159 clips, Relaxed_ / Ready_ prefixed idles and turns, Graze_ / Hide_ / BleedOut_ sets: the template for
  Riverwood's bigger animals later (cow, goat, horse, dog: unresolved which fits each).
* Verified (second run, nested nodes read): Critter_NonStrafing_IdleLocomotion plays WalkForward, JogForward,
  RunForward (and Walk / Jog / RunBackward; only WalkBackward ships); Creature_IdleTurning plays Idle and
  TurnInPlace_Left / Right 30 / 90 / 180; Critter_Root plays FurnitureDeath; NPC_Jumping the Jump* set. Idle_Flavor*,
  Idle_Feeding, Warn, Diversion, Ambush are named by no graph node: supported, they come through IDLE records
  (DynamicIdle / IdleFlavor events), so the chicken's flavour idles need IDLE forms too.
* Verified: CritterRace's rig has its own 30 bones (COM, C_spine1-2, C_Head1, C_hips1 / C_Hips2, six legs of 2-3
  bones, antennae of 3): no human bone names, so a creature rig is just its own bone table.
* The minimum clip set for the first test: Idle, WalkForward, JogForward, RunForward, TurnInPlace_Left / Right
  30 / 90 / 180 (graph-driven, no IDLE records needed).
* Correction: the first probe read only a graph's top-level nodes, so locomotion tags inside embedded state machines
  were missing; fixed (deep_tags_refs). The race's own folder is its real clip list either way.

## Chicken clip -> Critter tag (proposed; supported, not tested)
| Critter tag (state = loops) | Skyrim chicken clip |
|---|---|
| Idle (state) | MT_Idle |
| WalkForward (state) | WalkForward |
| RunForward (state), JogForward (state) | RunForward (Jog: the same clip; speed to tune) |
| TurnInPlace_Left90 / _Left180 | TurnLCannedL90 / TurnLCannedL180 |
| TurnInPlace_Right90 / _Right180 | the left turns mirrored (our converter has no mirror yet) |
| TurnInPlace_Left30 / _Right30 | unresolved: a cropped 90 or the 90 itself |
| RunDeparture_Left180 (state) | TurnCannedFleeL180 |
| Warn (state) | AggroWarning1 |
| Idle_Flavor01..04 | Idle_Fulbody1, Idle_Fulbody2, Idle_Fulbody3, Idle_Head1 |
| Idle_Feeding (state) | unresolved (a pecking clip: look at the Fulbody idles first) |
| GetUp_Front / GetUp_Back | GETUP (GETUPStance: unresolved) |
| furniture Idle / EnterFromStand / ExitToStand | Idle_Sitd1 / Idle_SitdownStart / Idle_Setgetup: sitting as a critter "furniture" (a rest spot), with Idle_SitdHeadturn / Idle_SitdPeck unplaced; or Idle_FlavorLoop01..04 (unresolved which) |
| Death_* | none: Skyrim's chicken dies by ragdoll (Starfield ragdoll on a new skeleton: unresolved) |
| Stagger*, MeleeAttack*, FireSingle, Tunnel*, Ambush, Diversion, WalkBackward, Jump* | none (a chicken doesn't do these; the graph only plays them when asked) |
Skyrim's TurnLoopingL has no Critter tag (Critter's idle turning graph plays the TurnInPlace set).

## Reuse found for step 1 (2026-11-17)
* sfnif.build_skinned_nif takes bone NAMES and per-bone binds, nothing human-specific (used by worn gear, hair and
  rigid weapons), and sfmesh writes per-vertex bone weights: the chicken's mesh can be written against its own
  33 bones. skyrimskin.skinned_shapes reads Skyrim's bones, binds and weights.
* Missing: a Starfield skeleton.nif for the chicken (a copy of the critter's shell, see Models), and a rig + clips
  written without retargeting (af_writer already writes any named bone list through CALUMI). The probe now prints a vanilla
  creature skeleton.nif's nodes and extra data (to copy what it carries) and checks the chicken's own models.

## Models (owner's run, 2026-11-17)
* Verified, Skyrim chicken.nif: one skinned BSTriShape 'chicken', 509 vertices, 650 triangles, 32 bones (all but
  the root), 0 unweighted vertices, at most 4 influences, weights from NiSkinData; one texture set + an alpha
  property (cut-out feathers, supported). Our skin reader takes it cleanly.
* Verified, Skyrim skeleton.nif: 35 NiNodes (Character01 > NPC Root [Root] > the 32 bones, MagicEffectsNode),
  BSBoneLOD, SkeletonID, and a ragdoll of 7 capsule rigid bodies with 6 ragdoll constraints.
* Verified, Starfield CritterRace skeleton.nif is a thin shell: 4 NiNodes (Critter_mrRigRoot, Root, COM,
  CharacterController), BSXFlags, two NiStringExtraData 'sgoKeep', two bhkNPCollisionObject -> bhkPhysicsSystem.
  Its 30 bones are only in the .rig (whose first bone is COM). Supported: Starfield builds a creature's bones from
  its .rig at load, so the chicken's skeleton.nif can be a copy of this shell, and its 33 bones go in the .rig.
  Unresolved: how the 4 nodes nest, and what the two physics systems are (ragdoll / controller capsule): the probe
  now prints the node tree and the bone names inside each physics blob.

* Verified (third run): the critter shell nests Critter_mrRigRoot (BSBound 'BBX', BSXFlags) > Root ('sgoKeep') >
  COM at (0, -0.113, 0.149) m ('sgoKeep'; collision: a hknpPhysicsSystem with one hknpSphereShape body), and
  Critter_mrRigRoot > CharacterController (collision: one hknpCapsuleShape body). Neither physics blob names a bone:
  no multi-bone ragdoll, so the shell can be copied to another creature as it is (creature.shell_skeleton renames the
  root and moves COM).

## The first test: the chicken in the critter's place (decided 2026-11-17)
A race of our own with its own animation folders meets the problem race_heads met (docs/npc/races.md: a copied race
with its own subgraph entries stood in the reference pose; the precomputed animation data is per race): it would need
the Creation Kit's animation-info generation or a SAM fragment first. So the skeleton question is asked without it:
the chicken's files replace the critter's own, at the critter's paths (skeleton.nif shell, skeleton.rig, the clips
under the critter's file names and descriptors, its body model), as loose files in a test mod. The index still
lists every file (same names), so any critter (placeatme) shows the chicken, or the failure is the skeleton itself.
Second test, after: the chicken as its own race (index via CK or SAM).
Core: src/fo4sf/creature.py (rig fold, clips, skinned mesh, shell; tests/test_creature.py); build:
scripts/npc/creature_build.py (loose files, no plugin; tests/test_creature_build.py incl. a fake-games run).
* Verified (fourth run): CritterRace's skin is Skin_Critter_Trilobite -> AA_Critter_Trilobite, MOD2
  Actors\Critter\Mesh\Critter_Trilobite\Critter_Trilobite.nif; trident, thorn and spaceroach critters have their own
  skins on the same race and rig; Traits_Critter_Trilobite 002C180F is the NPC to place.
* The test replaces the trilobite's model, so trilobites show the chicken; the other three lose their bones while the
  mod is on. Right turns keep the critter's clips (the chicken has left turns only; no mirror yet): during them the
  chicken stands in its rest pose. Unresolved: whether root motion is needed (clips play in place); the critter-sized
  sphere / capsule; the units differ by 0.01 % (mesh 1/70, rig 0.0142875: negligible).
In game, success: a chicken, its feathers textured, idling, walking and running without stretching or exploding.
Failure modes and what they mean: invisible (the mesh or its bones not found), a tangle of stretched triangles (rig
and bind disagree: creature_build.json bind_vs_rig), frozen in rest pose while moving (clips not found or not
matching the rig), a crash at load (the shell or rig rejected).

## What the test needs (in order)
1. The chicken mesh as a Starfield skinned mesh bound to its own bones, plus a Starfield skeleton.nif of those
   33 bones. Unresolved: our skinned-mesh path (gearfit / sfmesh) binds to Starfield's human skeleton; a
   keep-the-source-skeleton mode is new work.
2. A .rig from that skeleton.nif (hkx_to_af --own-rig exists; verified on doors that a custom .rig plays).
3. The clips converted without retargeting (hkx_to_af retargets onto the human today: a same-skeleton mode is new),
   each with an .afx under its Critter tag, in a new folder (Actors\S2SChicken\Animations).
4. The folder registered in the animation index: a new folder needs a clip-list entry (SAM page: an
   animations_<number>.txt for the graph's list), or the Creation Kit's animation-info generation. Tags already
   exist, so no new tags are needed. Verified earlier (2026-10-19): a loose clip the index doesn't list is not found.
5. A RACE copied from CritterRace with ANAM / NAM5 / DNAM / SAPT pointed at the chicken, an NPC_ using it, and one
   placed in Riverwood.
Success in game: the chicken stands, idles and walks with its own skeleton (no stretching), i.e. Starfield takes a
new creature skeleton on an existing graph.

## First in-game run (owner, 2026-11-17 14:02)
* Build: 36 files, all 15 clips, nothing missing. In game, `placeatme 2C180F`: the creature is heard but nothing is
  seen. Supported: the actor exists (its sounds play), its body is not drawn.
* Candidates: (1) loose .mesh files not loaded (loose animations load on this install, 2026-11-15, but our gear and
  hair always shipped in BA2s: loose geometries never tested); (2) the skin's bones not found (our bone names COM,
  Spine ... vs what the engine builds from the .rig); (3) a difference from the vanilla creature model's layout.
  Next: `creature_probe.py --model` prints the vanilla trilobite model and ours side by side.
* Verified (owner's creature_build.json): the chicken's bind pose matches the rig on every bone (0 mm, under 0.1 deg);
  all 15 clips written (26-201 frames).
* Verified (owner's model compare, 2026-11-17 14:08): the vanilla body Critter_Trilobite.nif carries its OWN bone
  nodes: 29 NiNodes (ExportScene, COM_Twin, C_spine1 ... ProjectileNode), 28 'sgoKeep' + one 'ParentBoneName'
  NiStringExtraData, BSSkin::Instance (skeleton root 0, 26 bones) and a SkinAttach whose 26 names are all EMPTY, plus
  a ragdoll (bhkRagdollSystem, 5 bhkNPCollisionObject); 4 LODs, tangents on every vertex. Ours was worn-gear style (one
  node, names only, bone refs -1): the cause of the invisible body (supported).
* Fix: creature.build_body_nif writes the vanilla layout: ExportScene > COM_Twin > the rig's bones at rest, each with
  'sgoKeep'; the skin instance points at those nodes; empty SkinAttach names; tangents from the Skyrim mesh. Not
  copied yet: ProjectileNode / ParentBoneName, the ragdoll, LODs 1-3.
* Second in-game run (owner, 14:18): still heard, not seen, with our own bone nodes in the body.
* Verified (model compare 2): the vanilla body's COM_Twin sits at the model's ORIGIN (0, 0, 0) and carries
  NiStringExtraData ParentBoneName = COM (not sgoKeep); its children (C_spine1 at 0, C_hips1 at 0, ...) are in COM's
  frame; BSXFlags 0x1004A; the skin's 26 bone refs do not include COM_Twin. Ours had COM_Twin at the COM's height in
  the actor's space, sgoKeep on it, BSXFlags 0x10000. Supported: the body is hung off the skeleton's COM bone by
  ParentBoneName, so a body without it is never attached (not drawn).
* Fix 2: the body is written in COM's space (creature.to_com_space: vertices, normals, tangents, bind worlds),
  COM_Twin at the origin with ParentBoneName = COM, BSXFlags 0x1004A. `--vanilla-material` gives the chicken the
  trilobite's material to rule the converted (loose) material out.
* **Verified in game (owner, 2026-11-17 14:27, screenshots): the chickens are drawn**, textured with their own
  converted material, at a chicken's size, on Starfield's critter graph. Starfield takes a creature skeleton of our
  own: a rig from Skyrim's skeleton plus a body carrying its own bone nodes in COM's space (fix 2 was the one).
  The owner: "their movement is awfully strange".
* Known gaps that would show as strange movement: (1) no root motion: our clips play in place, while Starfield keeps
  root motion in the .af header and a Root track (humans, 2026-10-19) and the critter rig has no Root bone
  (unresolved where a creature's lives); (2) right turns are the critter's clips (no chicken bones: rest pose);
  (3) jog = run clip; (4) the critter's speeds vs the chicken's stride; (5) Skyrim plays right turns as mirrored
  left ones (supported by its "[mirror" generators). Next: `creature_probe.py --motion` prints the chicken's motion
  data and the vanilla critter clips' headers / COM tracks.
* Owner, 14:29 (screenshots): the chickens move, but "not quite upright, they almost pedal their legs forward": the
  body sits tilted back with the legs out in front. Supported cause: the shell's COM node kept the critter's rotation
  (critter bones run along x; creature.shell_skeleton set only COM's position), while the rig and the body assume the
  chicken's COM rest rotation; the engine placing COM by the shell node turns the whole chicken by the difference.
  Fix 3: the shell's COM gets the chicken's COM rest rotation (com_rest_q in creature_build.json); the probe's node
  tree prints node rotations, to compare with the critter's COM.
* Owner, 14:38 (after fix 3, screenshot): still tilted back, legs pedalling in front. Fix 3 did land (shell compare:
  our COM q (-0.469, 0, 0, 0.883), i.e. -56 deg about x = the chicken's Pelvis rest), so the shell rotation was not
  the cause.
* Verified (owner's motion probe): the vanilla critter's shell COM is unrotated and its clips hold COM level
  (yaw ~0, height 0.144-0.157 m in idle / walk / jog / run / turns); its moving clips have a Root track (walk, jog,
  run, turns, flee) and carry their motion in the header (walk +0.504 m over 40 frames, jog +0.600, run +0.650,
  TurnInPlace_Left90 +90 deg, Right90 -90 deg, RunDeparture_Left180 -0.783 m and +180 deg); idles have no Root.
  Skyrim's chicken (animationdatasinglefile, ChickenProject): walk 0.496 m in 1.0 s, run 3.600 m in 1.0 s, canned
  turns +90 / +180 deg in place, flee turns also move (L90: x -1.274 m; L180: y -0.890 m); idles none. Its behaviour
  plays the right turns and two idles as mirrored left ones (8 "[mirror]" generators). Same sign convention as
  Starfield's headers (left = +yaw).
* Fix 4 (supported, to test): COM levelled like the critter's (creature_rig level_com: the Pelvis rest rotation moved
  out of COM into its children, world pose unchanged; the shell COM and the body's COM space follow), a Root bone
  above COM in the rig, and every moving clip gets Skyrim's root motion as its Root track and header
  (creature_build: root_motion_m_deg in creature_build.json). Hypothesis for the tilt: the engine does not compose
  COM's clip keys with a rotated COM rest the way af_writer assumes (rest-relative keys, verified on human bones
  whose root carries no such rotation); with COM at identity both readings agree.
* Owner, 17:35 (screenshots beside Skyrim's chicken): fix 4 works, they "move right"; but the body looks "almost
  missing a piece or underbelly": a hard edge down the breast, hollow between the legs. Not a rig problem (the pose
  and stride match Skyrim's). Candidates: (1) faces Skyrim draws double-sided (SLSF2_Double_Sided) culled in
  Starfield: the creature mesh path never added back faces, unlike statics (skyrimconvert.with_back_faces);
  (2) the alpha cutout removing more than Skyrim's test does. Fix 5: back faces added when Skyrim's shader is
  double-sided (--double-sided auto|on|off), the shader / alpha flags recorded in creature_build.json
  ("skyrim_shader"), and --opaque to rule the cutout out.
* Owner, 17:43 / 17:46: the json shows Skyrim's chicken shader is NOT double-sided (alpha test at 128, no blend), and
  --opaque changed nothing: neither the culling nor the cutout. Cause found (verified by a test that fails on the
  old code): since fix 4 COM rests level, but the body's COM bind was still the Skyrim Pelvis bind (pitched -56 deg),
  so at rest every vertex weighted to COM (belly, lower breast) was swung 56 deg up into the body. Fix 6: every bind
  from the rig's rest pose in COM's space (creature.rest_worlds); the mesh's own binds agree with the rig on all other
  bones within 0.1 deg. tests/test_creature.py checks that each bone's rest world cancels its bind.
* **Verified in game (owner, 2026-11-17 17:51, screenshot): the whole chicken shows** (full breast and belly) and it
  moves right: upright, walking and running with Skyrim's root motion. The first Skyrim creature works in
  Starfield on its own skeleton, in the critter's place. Open: right turns (mirror; meanwhile the critter's clips,
  rest pose), its own race (animation index via CK or SAM) so critters stay critters, Skyrim's ragdoll death, the
  flavour idles' IDLE records, the sitting set, then Riverwood's other animals.
* Owner, 17:52: a little way off the chicken's legs stop and it slides; close up the legs animate again. Supported
  cause: distance animation LOD (Skyrim's chicken skeleton has BSBoneLOD; the critter shell has none, so Starfield's
  bone LOD likely lives in the .rig): our rig, written through CALUMI (rotation, translation, name, parent only),
  leaves any per-bone LOD / flag field at its default, so at distance only the root moves. Next: creature_probe.py
  --rig lays a vanilla rig and ours open field by field (96-byte records) to find it. Less likely: the body has one
  mesh LOD where the trilobite has four.
* Owner's rig dump (vanilla critter, vanilla human, ours), 17:55. Verified (same offsets in all three files): bone
  k's record has, after three -1 fields, a 32-bit index at byte 152 + 96 k and a small level at 156 + 96 k. Vanilla:
  Root -1 / 0; critter COM, spine and legs level 2, back-leg tips 1, antenna tips 0; human 4 down to 0 (camera
  bones); records sorted by level; the index a permutation of the bone numbers within level groups (meaning
  unresolved). Ours (CALUMI): -1 / 0 on every bone. Supported: the level is the bone's animation LOD, so at a distance
  only Root moved and the chicken slid with still legs. Fix 7: creature_build patches the rig after CALUMI (creature.
  set_rig_lod: Root -1 / 0, every other bone index = its own number, level 2; --rig-lod N; the record layout is
  checked first). To verify in game: legs keep walking at a distance.
* Owner, 18:08 / 18:12: with the rig levels set (creature_build.json: lod_level 2, no note) the legs still stop a few
  feet off: the rig field is not (alone) the cause. Clip compare (vanilla critter WalkForward.af vs ours): the same
  header layout and root motion; vanilla keys 31 tracks over 40 frames, ours 33 over 31; per-bone track lists in
  both; nothing that reads as per-LOD clip data (unresolved, not decoded further). The body models do differ: the
  vanilla trilobite fills LOD0-3 (each skinned, 26 bones), ours only LOD0. Supported: a small creature switches to
  LOD1 within a few feet (screen size), and an empty slot is drawn unskinned at rest, riding the moving actor.
  Fix 8: the body fills all four LOD slots with its mesh (--body-lods, default 4). Real lower-detail meshes later.
* Owner, 18:18: with LOD0-3 filled the legs still stop ~5 ft off. Next hypothesis (supported, not verified): a clip
  takes the rig's per-bone levels when CALUMI writes it against the rig, and fix 7 patched the rig only AFTER all 15
  clips were written (against the unpatched rig, every bone level 0). The vanilla walk clip has bone lists near its
  start that ours lays out differently (clip compare, 18:12). Fix 9: creature_build makes the rig first (with the
  first clip), patches its levels, then writes every clip against the patched rig.
* Owner, 18:23: fix 9 (rig patched before the clips) did not help. 18:25, the control: the VANILLA trilobite (mod off)
  keeps walking with its legs from afar. Verified: the freeze comes from our files, not from critter-sized creatures.
  Fixes 7-9 (rig levels, LOD0-3 slots, rig before clips) each left it unchanged; the rig fields' meaning is
  unresolved. Next: CALUMI / sf_animation_io's own code (owner's copy) for the rig and clip fields, and whether only
  the legs or the whole bird freezes (per-bone vs whole-body).

* Owner, 18:33: the WHOLE chicken freezes and slides, not just the legs, so the per-bone levels (fixes 7-9) were
  never the cause. Read (not run) the owner's sf_animation_io-master: its ExportRig adds the rig package and then
  maps bones into it (SFBGSRigPackage_AddBoneNameToMapC; key 0 = Root, 9 = COM, ...), and its docs say "at least,
  the Root bone should be mapped as Root"; rigs also carry a precision (DEFAULT / FIRST_PERSON / SHIP). Ours added
  an empty package: no Root / COM mapping, zero precision (the zeroed header values in the rig compare, supported).
  Fix 10 (supported, not verified): af_writer.copy_rig_package gives our rig the vanilla critter rig's bone-map keys
  for the bones both name (Root, COM), its mannequin flag and its precision, as rig_prefix already did for the human
  rig. The per-bone level patch (fix 7) is now off by default (--rig-lod 0); --no-rig-package builds the old rig.
* Owner, 18:48: fix 10 built (creature_build.json: package_keys Root 0, COM 9) and the whole chicken still freezes
  afar. Ruled out offline: the body's bounding sphere (0 radius, FLT_MAX box) is the same in the vanilla trilobite
  (model_compare). CALUMI's README lists "full .af/.rig decoding" as planned, so it may not write something the game
  uses at a distance. Next, a bisect on the VANILLA trilobite with nothing of the chicken's
  (scripts/npc/critter_roundtrip.py): `--what clips` (the critter's own clips read and rewritten by CALUMI against
  the vanilla rig) and `--what rig` (the vanilla rig copied by CALUMI). Whichever one makes the vanilla trilobite
  freeze afar is the part CALUMI writes wrong; if neither does, the cause is in our rig's bones or the shell.
* Owner, 19:00: clip test keeps animating afar; rig test (the vanilla rig copied by CALUMI, clips vanilla) freezes
  and slides like the chicken. Verified: the freeze comes from the rig CALUMI writes, not from its clips nor from
  anything of the chicken's. CALUMI's copy keeps names, parents, rest pose, bone-map keys, mannequin flag and
  precision (rig_prefix), so the lost data is elsewhere in the rig. Next: a byte diff of the vanilla rig against
  CALUMI's copy (critter_roundtrip --what rig now saves both), then write the chicken rig with what is missing.
* 19:04, byte diff of the vanilla critter rig against CALUMI's copy (same 3717 bytes; owner's files, not in Git).
  Verified layout: header, then 96-byte bone records from byte 128 (record k at 128 + 96k): +0 name offset, +8
  parent, +12/+16/+20 -1 (both), +48 local rotation (x, y, z, w), +80 local translation (both, equal to float
  rounding). What CALUMI does not write:
  - +24 mirror partner index (R_FrontLegA1 7 <-> L_FrontLegA1 5; centre bones themselves). CALUMI -1.
  - +28 level: Root 5, COM 4, C_spine1/2 3, the body 2, leg tips and antenna2 1, antenna3 0. CALUMI 0. (Fix 7
    wrote Root 0 and every other bone 2 here, and k at +24.)
  - +40 float: Root/COM 1, spines 2, legs 5, head 10, antenna1 20, back-leg C 30, antenna2 45, the tips 60.
    CALUMI 0. Meaning unresolved (grows toward the extremities: a size or distance per bone?).
  - +64 a second rotation per bone: equal to +48 for COM; otherwise vanilla's and CALUMI's differ, and neither is
    the parent-composed rest rotation in the conventions tried (unresolved).
  - header: bytes 24-47 hold one 8-byte value three times in vanilla (30 90 c8 21 f5 fd ff ff), CALUMI zeros;
    byte 65 is 01 in vanilla, where CALUMI writes "CALUMIDVRSJOJO".
  Restoring all three groups from vanilla gives the vanilla file but for 24 rounding bytes. Bisect sent to the
  owner: A header only, B +24/+28/+40 only, C +64 only (one mod each on the vanilla trilobite).
* Owner, 19:11: of the three, only B (+24 mirror, +28 level, +40 weight restored from vanilla) keeps the vanilla
  trilobite animating afar; A (header) and C (+64 rotation) do not. Verified: the distance freeze is those per-bone
  fields. Why fix 7 failed (supported): it wrote Root level 0 (vanilla Root 5) and no mirror / weight.
  Fix 11: creature.rig_fields gives every bone vanilla's pattern and creature_build writes it into the chicken's rig
  (creature.set_rig_fields; replaces set_rig_lod / --rig-lod). Mirror: the left/right partner by name. Level: Root
  5, COM 4, trunk 3, else min(2, deepest - depth below COM); this reproduces all 31 vanilla critter levels. Weight:
  1 / 2 / 5 / 30 / 60 by role and level (vanilla's own values are hand-set; meaning unresolved). Chicken: body and
  legs 2, head 1, comb and wattles 0 (like the trilobite's antenna tips: may stop far off).
* Owner, 19:20: with fix 11 the head animates afar, the legs still do not. The vanilla rigs list their bones sorted
  by level, highest first (critter 5, 4, 3, 3, 2 x 19, 1 x 6, 0 x 2); ours listed the chicken's legs (2) after its
  head (1) and comb / wattles (0). Supported hypothesis: far off the game animates only the leading run of bones
  down to some level, so a level-0 bone ends the run and every bone after it stays still. Fix 12:
  creature.sorted_by_level reorders the chicken's rig (stable, parents stay first) before anything is written; the
  body's skin, binds and clips follow the rig by name.
* Owner, 19:25: fix 12 works: the chicken keeps walking with its legs at a distance. Verified in game: a rig written
  by CALUMI needs (1) each record's mirror / level / weight (creature.rig_fields, set_rig_fields) and (2) its bones
  sorted by level, highest first (sorted_by_level). Fixes 7-10 (old level patch, LOD0-3 body slots, rig before clips,
  rig package) stay in but were not the cause. Applies to every creature rig we build with CALUMI.
* Owner, 19:28: right turns move the legs oddly (they were still the trilobite's clips). Fix 13: the critter's
  turninplace_right30 / 90 / 180 and rundeparture_right180 get the chicken's left-turn clips mirrored across the
  actor's YZ plane (creature.mirror_clip: each bone takes its rig_fields partner's model-space pose reflected, with
  the partners' rest-frame difference kept; Root's turn and sideways drift flip), as Skyrim's "[mirror]" generators
  play them. creature_build.json marks them "mirrored". Offline checks only.
* Owner, 19:28: next, the chicken as its own race and its death ragdoll. Built (offline checks only):
  `creature_build --own-race` writes the same files under actors\s2s\chicken (each critter path moved, same relative
  path: creature_race.redirect) plus S2SCreatures.esm: copies of CritterRace, Skin_Critter_Trilobite, its addon
  AA_Critter_Trilobite and Traits_Critter_Trilobite (S2S_ChickenRace / _Skin / _SkinAA / S2S_Chicken, objects
  0x800-0x803) with the race's ANAM / NAM5 / DNAM / SAPT and the addon's model paths redirected, graphs (NAM6, SGNM)
  kept, every 4-byte field naming one of the four vanilla FormIDs pointed at its copy, FULL as text, DESC and SRAC
  dropped. The race keeps its own subgraph entries, so it needs its own animation data: the Creation Kit's
  GenerateAnimInfo run over S2SCreatures.esm (OWNER-SETUP 7j); without it a copied race stood in the reference pose
  (race_heads, 2026-11-09). Every critter descriptor the chicken has no clip for gets its idle (clips_idle_filled),
  so no tag the critter graph asks for is missing from our folder.
  Unresolved: whether the CK's run over S2SCreatures.esm alone keeps the stance sets (the test disables the stance
  index); whether our race needs the CK's GeneratedSubgraphData table (the listing tells).
* Owner, 19:52: verified in game: S2S_Chicken (1A000803 in the owner's load order) spawns and walks as its own race
  after the CK run over S2SCreatures.esm (S2S Creature AnimInfo: AnimationFileData + AnimationOffsets only; the CK's
  GeneratedSubgraphData tables, ours included, were header-only stubs and were left out). The chicken's folder is
  listed in one set file of the generated index. `help S2S_Chicken 4` lists the race, skin and addon but not the NPC.
  (The trilobite still showed the chicken because the critter-replacing test mod was still enabled.)
* Owner, 19:56: killed, the chicken freezes standing (no ragdoll in its body). Read the vanilla trilobite body
  (owner's file, not in Git), verified: one bhkRagdollSystem block (u32 size + Havok tagfile, root hknpRagdollData)
  and five bhkNPCollisionObject (target node i32, flags u16 0x80, system block i32, body index u32) on COM_Twin (0),
  C_hips1 (1), C_spine1 (2), C_Hips2 (3), C_spine2 (4). hknpRagdollData: 5 materials, 5 motionProperties, 5
  bodyCinfos (COM a sphere, the others capsules, C_spine2 a compound of two capsules; all at the bone's own frame:
  position 0, orientation identity, motionType 2, mass 2 each), 4 constraintCinfos (hkpRagdollConstraintData: pivot
  frames A / B, twist / cone / plane limits, position motors off, friction), an unnamed 5-bone hkaSkeleton (parents
  -1, 0, 0, 1, 2) and boneToBodyMap 0-4. hktagwrite round trip (root type hknpRagdollData): every value read back
  equal; the byte order of items differs from Havok's own (the writer is breadth-first per element), so a game check
  first: the trilobite with its ragdoll rewritten (S2S Ragdoll Writer Test). Skyrim's chicken ragdoll lives in its
  skeleton.nif (7 bhkRigidBody + bhkCapsuleShape on bhkBlendCollisionObject, 6 bhkRagdollConstraint);
  creature_probe --extract-skyrim copies it out.
* Owner, 20:09-20:10: writer test 1 (the trilobite's ragdoll rewritten): killed, it stayed standing and animated or
  flipped over and spun. Verified offline: the vanilla ragdoll puts every array item on 16 bytes and every object on
  8; ours had hkFloat3 hull vertices and the compound shape's instances (SIMD transforms, read in place) on 4.
  hktagwrite.Writer now takes least alignments (array 16 / object 8 for ragdolls; the cloth default unchanged).
  Writer test 2 (same edit, vanilla alignment) sent; result pending.
* Fix 14 (built, offline checks only): the chicken's ragdoll. creature_ragdoll reads Skyrim's (skeleton.nif:
  7 capsule bodies on Pelvis, Neck0-2, HEAD, Right / LeftAnkle, 6 ragdoll constraints, child = A, parent = B, masses
  10 / 5, cone 0.377, planes +-0.26 (ankles +-0.17), twist +-0.70 (ankles +-0.17), friction 10), moves every point
  and axis into the rig bone's frame (identity for all but COM, which takes the pelvis' 56 deg pitch), and writes an
  hknpRagdollData on the vanilla trilobite's (ids, filter, motion properties, motors, friction atoms from its root and
  first capsule body / first constraint), plus a bhkRagdollSystem and one bhkNPCollisionObject per body in the
  chicken's body NIF (COM's on COM_Twin). Checked on the owner's files: every joint's pivot is the same model-space
  point from both bodies and both twist axes agree at rest; the Skyrim nodes sit on the rig bones (0 mm).
  creature_build.json "ragdoll" lists the bodies; --no-ragdoll builds without.
* Owner, 20:17-20:20: a killed vanilla trilobite flips onto its back (its normal death); with writer test 2 (its own
  ragdoll rewritten by hktagwrite with vanilla alignment) the corpse moves on the ground when shot, i.e. the ragdoll
  is live. Verified: our ragdoll writer works in game (test 1, 4-byte arrays, had it spin).
* Owner, 22:38 / 22:42: the chicken's ragdoll is live (moves when hit) but it dies standing, and seems to finish its
  animation first. Supported: the critter graph plays a death clip and the body keeps that clip's last pose until
  hit (the vanilla trilobite's death clips flip it over); ours were the idle (201 frames, filled in), so death played
  the whole idle and held it standing. Fix 15 (offline checks only): the eight critter death descriptors get a
  fall-over clip (creature.death_clip, 21 frames from the idle's first pose: COM rolls 85 deg about the forward axis
  onto the side named in creature_build.DEATHS and sinks to 0.09 m, the neck droops, eased in), and the ragdoll's
  masses, inertia and joint friction are scaled to a 2 kg chicken (Skyrim's bodies add up to 40 kg).
* Owner, 22:47: verified in game: the chicken dies now (falls over, ragdoll after). It falls "a bit like an object"
  and rocks when it lands rather than looking like it has weight; good enough for now. Tuning ideas, not done: a
  settle at the end of the fall-over (a small overshoot and back), legs and neck going slack during the fall, more
  joint friction (the scaled 0.5 Nm lets it rock), or a slower start.

## Profiles: one build for every creature; the wolf on QuadrupedA (Claude, 2026-11-30)
Owner: the chicken works; should the index come from SAM instead of the CK run, does this carry over to wolves, and
keep mass conversion in mind. Probes run by Claude on the owner's install (game files read, nothing written there).
* **SAM vs the CK run (supported, from earlier verified findings):** keep the CK. A new race brings its own subgraph
  set, whose list the game finds by a 64-bit number we cannot compute (animation-port.md); SAM only adds to lists that
  exist, and S2SStances.esm without the CK output stood in the relaxed pose with SAM installed (decisions.md
  2026-11-23). Creatures use the graph's existing tags, so SAM's gain (new tags) does not apply, and it adds SFSE,
  Address Library and Steam-only. With one plugin for every creature (below), the CK runs once for all of them.
* **Build:** creature_build.py runs the same steps for any creature from a profile (scripts/npc/creatures/<name>.json)
  on a template (creature_profile.TEMPLATES: critter, quadrupeda). Verified offline: the chicken's 101 own-race files
  and its 52 in-place files are byte-identical to the build before the change (the json report differs).
  `--creature x --creature y --own-race` (or `--all`) puts every creature in one S2SCreatures.esm, each in a fixed
  form slot (chicken 0x800-0x803, wolf 0x804-0x807). `--list` shows profiles and templates.
* **Skyrim side from the RACE (verified on 12 races):** creature_profile.resolve_skyrim finds the project, folder,
  skeleton .hkx, skeleton NIF, behaviours and clip list (project > character file) and the body (the race's skin
  addon) for chicken, wolf, dog, horse, brown bear, deer, skeever, goat, cow, mudcrab, sabre cat and troll. The addon
  must be the race's own: the chicken's skin lists the highland cow's addon first. So a new profile needs little more
  than the race, the template and the clips that differ.
* **Clips:** each descriptor lists Skyrim clip names in order; the template (quadrupeda) carries shared defaults
  (MT_Idle, WalkForward, TurnCannedL90 ...), a profile's suffix (_Wolf) is tried first. Wolf: 54 of QuadrupedA's
  descriptors get a real clip, the other 75 hold the idle (--own-race fill); root motion read from Skyrim (walk 1.28 m,
  trot 1.84 m, run 4.29 m per cycle, turns +-90 / +-180 deg, both getups). Supported risk: the fill also gives the idle
  to lookdirections and *_boneweights, which may not be ordinary clips (the chicken's fills worked in game).
* **QuadrupedA template (read from the game files):** shell QuadrupedA_mrRigRoot > Root > COM plus CharacterBumper /
  AlwaysOnCharacterBumper / CharacterController (4 collision objects); rig 73 bones; 159 descriptors under Relaxed_ /
  Ready_ / BleedOut_ / Graze_ / Hide_ prefixes; skin Skin_QuadrupedA_AkilaApex (5 skinned shapes, a 31-body ragdoll).
  Starfield.esm has no plain QuadrupedA NPC (only a templated quest one): the trilobite's Traits NPC is copied and
  rebound to our race / skin (unresolved: what else of a critter it brings, e.g. AI, combat style).
* **Rig levels (verified by reading the vanilla rigs):** QuadrupedA's rig is Root 5, COM, spine and all four legs 4,
  then 3 to 0, sorted by level (creature.read_rig_fields; creature_probe --rig now prints these fields). The critter
  rule (body 2) would put a quadruped's legs two levels under vanilla; with the template's body level 4
  (rig_fields body_level) Root, COM, spine and legs equal vanilla on its own hierarchy and no bone is lower; the critter
  is still reproduced exactly. Mirrors match on all 73.
* **Bodies with several shapes:** the wolf has a body and a fur shape (vanilla QuadrupedA bodies have five):
  creature.skinned_files_multi writes one geometry per shape on shared bone nodes, each with its own material.
* **Ragdoll joints (verified offline):** the wolf's skeleton NIF has 9 bhkRagdollConstraint and 12
  bhkLimitedHingeConstraint (legs) joints. A hinge holds the same 8 vectors as two frames, A's (axis, perp,
  axis x perp, pivot) and B's, then min / max angle and friction (all 12: orthonormal, right-handed, axes agreeing in
  world to about 2 deg, rest angles 0 - 6 deg inside the limits). Starfield's vanilla QuadrupedA ragdoll has an
  hkpLimitedHingeConstraintData (1 of its 30 joints; angLimit about column 0 from column 1), so hinges are written on
  that template joint (a template without one, the critter's, refuses them). Before this the reader took every joint
  as a ragdoll joint: hinges would have come out with wrong axes and limits, without an error.
* **Skyrim's wolf pivots disagree (verified):** every joint's A pivot is the child's origin (the joint), but 11 of the
  21 B pivots sit 20 - 115 mm away in world (Spine3, both front legs' three joints, both back legs' upper two); the
  bodies themselves sit on their nodes (0.00 mm). Supported guess: the ragdoll was authored on other bone lengths (the
  dog's?). The B pivot is now moved onto A's when they differ by more than 1 mm (creature_build.json "pivot_fix_mm"), so
  the solver does not yank the legs together when the ragdoll takes over. The chicken's agree (its build unchanged).
* **The wolf's ragdoll as built, read back (2026-11-30):** 22 bodies (64 kg, Skyrim's masses), 12 hinges + 9 ragdoll
  joints; both pivots of every joint meet within 0.001 mm in the body's space; hinge rest angles inside their limits;
  the spine / shoulder ragdoll joints' twist axes differ by 6 - 9.5 deg at rest, inside their 15 - 25 deg cones (as in
  Skyrim). Not tested in game.
* **Behaviours for root motion:** the wolf's are in "behaviors wolf\", next to the dog's "behaviors\"; the build reads
  the character file's own behaviour folder (the old scan matched only "\behaviors\" and would have read the dog's).
* **Wolf, offline build (2026-11-30):** 266 files, 129 clips, nothing missing; bind pose vs rig within 0.09 deg on
  every bone; rig package Root / COM keys from the vanilla QuadrupedA rig. Not tested in game (OWNER-SETUP 8s).
  Known gaps before it is a real wolf: attack hit events (attacks play but deal no damage),
  combat records (attack data, combat style), its sounds, the 75 idle-filled descriptors.
* **Owner, 2026-11-30, verified in game (S2S Creatures, CK index over S2SCreatures.esm):** the wolf spawns
  (`player.placeatme <index>000807`; `help S2S_Wolf` lists only race, skin and addon, as the chicken's did), walks and
  runs correctly, and goes limp when killed (the hinge ragdoll works). Seen: it is neutral to the player (supported:
  the borrowed Traits_Critter_Trilobite NPC brings a critter's factions / aggression), and its sounds may not be a
  wolf's (unresolved: the QuadrupedA / critter sound data, nothing of Skyrim's wolf audio is converted). Attacks not
  seen yet (it never fights).
* **Why it was neutral, and the fix (Claude, 2026-11-30, offline; not yet tested in game, OWNER-SETUP 8t):** read
  from Starfield.esm (scratchpad npc_probe / fact_probe): the borrowed Traits_Critter_Trilobite has AIDT
  `00 00 32 03 00 01 00` (aggression 0, unaggressive), one faction (CreatureFaction) and **ATKR = CritterRace**: the
  wolf took its attack data from the critter race (4 attacks, MeleeAttack01 / 02) instead of its own QuadrupedA copy
  (21 attacks, MeleeAttack_Bite01 ... whose descriptors our clips fill). Hostile vanilla creatures: a PCM predator
  NPC (MantidARace) has AIDT `01 04 ...` and PredatorAFaction + PlayerEnemyFaction (PlayerEnemyFaction: enemy of
  PlayerFaction; PredatorAFaction: enemy of PreyAFaction). AIDT layout = supported hypothesis (FO4's order:
  aggression, confidence, energy, morality, mood, assistance; values fit every NPC looked at). Skyrim's EncWolf:
  confidence 4 (foolhardy), CreatureFaction / PredatorFaction / WolfFaction. Now:
  * profiles take `"ai"` (AIDT fields by name) and `"factions"` (Starfield FACT EditorIDs, replacing the NPC's); the
    wolf: aggression 1, confidence 4, assistance 1, PredatorAFaction + PlayerEnemyFaction. The chicken keeps the
    trilobite's (its plugin records unchanged);
  * the NPC's ATKR, when it has one, is pointed at our race (the chicken's already was: its race copy is CritterRace's);
  * QuadrupedA's claw / head / tail / turning attacks got bite clips (Attack1 / Attack2 / AttackPowerStanding):
    left to the idle they stood 4.4 s with the hit mid-idle;
  * Skyrim's HitFrame / preHitFrame / weaponSwing annotations go into the attack descriptors in place of the vanilla
    ones, which were only scaled to our clip length: Attack1 hits at 0.433 s = frame 13 of 26 (the scaled vanilla
    HitFrame fell on 9). MeleeAttackPower01's three vanilla hits are anchored on our one (18, then 20, 23).
  Rebuild (chicken + wolf, 38 s): the chicken's files are byte-identical; 30 wolf clip files and the wolf's NPC changed.
  Still open: the wolf's sounds (Skyrim's NPCWolfAttackA ... are sound annotations, not converted), combat style.
* **Creatures and stances / furniture in one game (2026-11-30, offline, verified on the owner's two mods):** the CK run
  over S2SStances.esm (S2S AnimInfo, 1589 files) and the one over S2SCreatures.esm (S2S Creature AnimInfo, 357) share
  347 file names, all vanilla tables (none names an s2s folder) both runs rewrote: 191 byte-identical, 156 the same
  entries in another order or letter case (AnimationOffsets: FurnitureHeadTracking_Wrapping's EnterFromStand /
  ExitToStand swapped; turret / ModelA / ModelS FireAuto paths in another case), 0 conflicts
  (scripts\npc\animinfo_merge.py; equivalence without decoding AnimationOffsets fully: supported hypothesis). Our
  tables are in one cache each (617 stance files, 2 creature files), so both mods can be enabled together (OWNER-SETUP
  8u); the 7j advice to disable S2S AnimInfo was caution, not a measured clash. Not yet confirmed in game.

## Automatic profiles: every creature from Skyrim's own files (Claude, 2026-12-14)
Owner: "ideally I want an auto converter like TES4 project does". scripts/npc/creature_auto.py (rules in
src/fo4sf/creature_auto.py) writes the profiles creature_build.py builds from, with no per-creature setup. When one
creature comes out wrong, the shared rule is fixed, never that creature. The rules:
* **Which creatures:** every race whose behaviour project lies outside actors\character\, with the DLC. A race keeps its
  form slot for good (scripts/npc/creature_slots.json); chicken, wolf and dragon keep their hand-made profiles and
  FormIDs unless --no-hand-made.
* **Base:** feet counted in standing poses (first frame of the idle / combat idle / walk, and the rest pose; the pose
  showing the most), with the race's flies / swims / walks flags. Small animals that never attack take the critter.
* **Clips:** from the behaviour graph (the state a clip plays in, the events leading there, its name), not from file
  names alone: the bear's GetUpRight plays GetUpL.hkx mirrored. Mirrored = hkbClipGenerator flags byte @115 bit 4
  (verified on 5 graphs). A turn clip must turn its root at least half its angle: the bear's TurnCannedL90 turns 0.1
  degrees, so its looping turn is used. One turn clip fills the 30 / 90 / 180 slots, scaled (`turns`).
* **Left / right bones** are paired by position (creature.mirror_partners), not by name: Skyrim's names paired 4 of the
  bear's bones and none of the boar's, so their mirrored clips were wrong. Hand-made creatures keep their rigs.
* **Temperament:** aggression, confidence and aggro radius of the race's own NPCs, through their templates. Attack radius
  >= 1000 with confidence >= 2, or aggression >= 2: hunts the player; confidence 0 - 1: flees with a radius, tame without; a
  smaller radius: territorial. What each kind gets: "Behaving like a wild animal" below.
* **No death clip:** it falls over to each side and lies at the height its mesh needs, at most half its hip height.
* **Not converted** (skipped, named in the report): magic, shields, weapons, ambush poses, speech, flight, kill moves.

**Speed needs no step on QuadrupedA (verified 2026-12-14, offline):** QuadrupedARace has no movement type at all (no
WKMV); its clips' root motion carries the speed, and that equals Skyrim's MOVT: bear 0.85 / 9.12 / back 0.74 m/s, mammoth
0.88 / 5.71, deer 2.43 / 11.9. Corrects the earlier note that it uses WKMV. CritterRace does have one
(CritterDefault_MT: walk 0.33, run 1.33); Skyrim's hare is 1.27 / 3.49. Whether that record limits a critter is
unresolved. Starfield's 252-byte SPED reads as 9 rows (forward, left, right, back, up, down, pitch, roll, yaw) of 7 floats
(stand, walk, jog, run, sprint, two more; m/s and rad/s): supported by Human_Default_MT's values.
* **Size (2026-12-14):** the shell's BSBound and the NPC's OBND come from Skyrim's own skeleton, not the base creature's.
* **First batch (2026-12-14, offline):** 42 of 44 built; the rest: a Dragonborn prop without a body (DLC2FakeCoffinRace,
  left out) and the horker (a mesh bone its skeleton lacks; now dropped when it carries little weight; its box-shaped
  ragdoll parts become capsules). Second batch: all 43 build. Checked: turns,
  speeds, binds, ragdolls, textures. Fixed as shared rules: the sabre cat ran on its turn-about clip (backwards), the
  trolls' left / right bones did not pair, glow shapes (the death hound's eyes) got the base creature's skin. Known:
  horses have no walk-back clip; MG07DogRace (a ghost, effect shaders only) wears the base creature's skin.

## Animation tables without the Creation Kit (Claude, 2026-12-14)
creature_build.py --own-race now writes the races' animation tables into the mod (meshes\animtextdata), so adding a
creature needs no GenerateAnimInfo run and no animinfo_add_clips.py after it. A creature keeps its template's graph and
descriptors, so its tables are the template's shipped ones with the folder moved; lengths, movement and events come from
our clips. Format and evidence: src/fo4sf/animtables.py. Checked offline against the kit's output (research-log.md,
2026-12-14); also built: troll, horker, hare, sabrecat from automatic profiles. **Verified in game 2026-12-14:** deer, bear,
chaurus, wolf, mammoth and hare stand, idle, walk and turn with them.
* An older "S2S Creature AnimInfo" hides these tables when it wins in MO2: keep "S2S Creatures" above it. **Do not just
  switch it off** (2026-12-14, files compared): 358 of its 400 tables are the kit's for vanilla sets and furniture, 127
  of them different from "S2S AnimInfo"'s, so stances and furniture could change.
* DynamicIdleData (the wolf's threats and howls) is written as well; the kit writes it, our install steps never copied it.
* Still the kit: a race on a graph of its own (--own-graph), because the game ships no tables for that graph.

## Behaving like a wild animal (Claude, 2026-12-14)
**In game (the 43-creature build, Whiterun gate, god mode; Claude ran it, owner: "can you do these tests?"):**
* **Work (verified):** model, size, fur, idles, walking and turning with the tables written without the kit: deer (looks
  round, grazes, lies down, gets up), bear, chaurus, wolf, mammoth, hare (sits up, sniffs). Hostility: red ring and name.
  The dragon killed a deer placed beside it, and the dead deer lies on its side.
* **Do not (verified):** bear, wolf and chaurus turn and step next to the player but never come from 13 m: they turn away,
  walk into rocks or on the spot. The deer and the hare stay where they were placed. Minor: small dark slits in the bear's
  fur close up.
* **Control:** Starfield's own mantis (001791AE) charged from the same spot, so the ground is fine. **Correction:** "our
  ground has no navmesh there" (said during the test) was wrong.

**Cause (supported hypothesis; the fields are verified in Starfield.esm, their effect on ours not yet in game):** the NPCs we
copy lack what all 946 PCM_ planet animals have: combat packages (ECOR DefaultCombatMasterPackageList), a fighting style
(ZNAM), reaction distances (RDSA), and the ActorTypePrey / Predator / Critter keyword the roaming packages (CCT_*Sandbox*,
CCT_PredatorFindPrey) ask for with HasKeyword. The dragon had no default packages (DPLT) either.

**Rule (creature_race.set_wild, creature_profile.WILD):** a profile's `wild` kind gives its NPC those fields:
| kind | from Skyrim | gets |
|---|---|---|
| predator | aggression >= 2, or radius >= 1000 with confidence >= 2 | the mantis's style, cs_CCT_Flanking_Offensive |
| territorial | a shorter radius (mammoth, horker, boar) | that style, Prey_Territorial's distances |
| prey | confidence 0 - 1 and a radius (deer, elk, hare, fox) | Prey_AlwaysFlee's distances |
| tame | confidence 0 - 1, no radius (cow, chicken, horse) | no distances |
| neutral | the rest (dogs) | the style only |
All kinds: ECOR, DPLT, class GenericCombatant, the keyword; their own package (PKID) goes, because without conditions it
hides the default list. AIDT byte 6 is 1 exactly where an NPC has RDSA (7131 of 7131, verified). The dragon keeps its own
combat style. Next test: does the bear charge, does the deer run, do the hare and deer roam, does the dragon come?
* **Built (offline):** C:\Modding\work\s2s\creatures_auto4, 43 of 43. Against the installed build only the plugin differs, in it only
  the 43 NPC_ records; no FormID moved. Not installed.
* **First in-game try (2026-12-14, 16:54): the save never finished loading** (5 minutes, CPU busy, no reads; the world cell was
  there, the loading screen stayed). Another session had loaded the same save at 16:29 in about 20 s; only S2SCreatures.esm
  changed in between. Cause **unresolved**: the plugin (supported hypothesis) or a one-off stall. Its groups are whole and every
  FormID it names exists. The installed mod is back on the earlier plugin. Bisection: C:\Modding\work\s2s\creature_variants
  (a_no_radii: without RDSA; c_style_only: fighting style only).
* **Second in-game try (2026-12-14, 17:03): `coc SKY_TamrielRiverwoodSpawn` from the main menu loads** with the same plugin, so
  the plugin alone does not stop a load (corrects the hypothesis above). Why the save stalled stays **unresolved** (the save
  together with the plugin, or a one-off).
* **Verified in game (Riverwood road, god mode, one animal of each):** the black bear and the wolf, placed 15 m away, run in and
  attack; the deer, 12 m away, looks up and runs out of sight in about 5 s; a cow walks about for a minute and ignores the player.
  With the earlier plugin the bear and wolf never came from 13 m and the deer never left its spot. **Supported hypothesis:** the
  new fields are the cause (the earlier test was at the Whiterun gate, so the place changed too). Hare not tested again.
