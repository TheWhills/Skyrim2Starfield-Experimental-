# What our dragon should do: Skyrim's dragon, item by item (Claude, 2026-12-16)

**Why (owner, 2026-12-16):** "are u actually comparing what the dragon is doing to how it should behave based on its
ai it has rn". Until now the in-game runs were judged against "it shouldn't freeze" and Skyrim from memory. This list
is the yardstick: what Skyrim's dragon does, the numbers behind it, and which part of our dragon provides it. Every
test is judged against it. Labels per docs/ai/research-log.md.

## The three parts of a dragon's AI

* **Engine code** (both games): `CombatBehaviorTreeFlight`, the flight path requests (orbit, hover, dive, land,
  take-off), the Flight* animation-event handlers. 37 of Skyrim's 41 flight classes are in Starfield.exe under the
  same names (verified, dragon-flight.md); no Starfield content uses them, so they are dormant and untested there.
* **Data that steers the code:** the race (Flies flag, movement types), the combat style's flight section (CSFL),
  game settings (fCombat*), idle records (FlyStart / FlyStop / HoverStart / HoverStop trees), perch furniture.
* **The animation graph:** DragonBehavior.hkx in Skyrim. The engine sends it events (TakeOff, HoverStart,
  FlyStopDefault ...) and it answers with Flight* events (FlightTakeOff, FlightHovering, FlightLand, FlightLandEnd ...)
  that move the engine to its next state. Ours is Starfield's flyer graph (creature_flying.agx) with Skyrim's clips,
  plus a Hover / Flight switch (2026-12-15). It has no take-off, landing, perch or ground-combat states.

## The numbers (verified 2026-12-16)

| | Skyrim (csDragon) | Skyrim (csDragonCharGenNoLand) | ours (S2S_Dragon_CombatStyle) |
|---|---|---|---|
| hover chance | 0.52 | 0.52 | 0.52 |
| dive-bomb chance | 0.36 | 0.36 | 0.36 |
| ground-attack chance | 0.85 | **0** | **0** (no landing graph yet) |
| hover time | 0.42 (9.5 s) | 0.42 | 0 (= Starfield's minimum 10 s, the same seconds; creature_race.hover_time) |
| ground-attack time | 1.0 | 0 | 0 |
| perch-attack chance / time | 0.5 / 0.5 | 0.5 / 0.5 | 0.5 / 0.5 (no perches exist) |
| flying-attack chance | 0.75 | 0.75 | 0.75 |

Read from Skyrim.esm / S2SCreatures.esm CSTY records. The chances pick between each setting's Min and Max (names
fCombat<X>ChanceMin / Max: supported hypothesis, the readers were not traced).

Game settings that bound them (Starfield.exe built-in defaults, read from the setting initialisers 2026-12-16;
Starfield.esm overrides none of them; Skyrim.esm overrides three):

| setting | Starfield (m, s) | Skyrim.esm |
|---|---|---|
| fCombatOrbitDistance | 64 m | 4000 units = 57 m |
| fCombatOrbitTimeMin / Max | 3 / 12 s | |
| fCombatHoverTimeMin / Max | 10 / 120 s | 5.5 s / (exe 15 s) |
| fCombatHoverHeightMin / Max | 0 / 24 m | |
| fCombatHoverLOSLostTimeLimit | 5 s | |
| fCombatGroundAttackTimeMin / Max | 7.5 / 15 s | |
| fCombatPerchAttackTimeMin / Max | 4 / 15 s | 4 s |
| fCombatLandingSearchDistance / ZoneDistance | 96 / 96 m | |
| fCombatDiveBombSlowDownDistance | 16 m | |
| fCombatFlightMinimumRange | 24 m | |
| fCombatFlyingAttackTargetDistanceThreshold | 4 m | |

## Expected behaviour, item by item

Status: **works** (seen in game), **untested**, **broken** (seen wrong), **missing** (nothing provides it).

| # | Skyrim's dragon does | driven by | ours | status |
|---|---|---|---|---|
| 1 | Starts on the ground or a perch and **takes off** when it enters combat | engine take-off request -> graph TakeOff -> FlightTakeOff | spawns already flying; graph has no TakeOff state | missing |
| 2 | **Circles** the target about 57 m out, 3-12 s at a time | engine orbit path, fCombatOrbit* | engine present | untested (seen: passes at 5 m, and 9 min held 500-740 m straight above the player, 2026-12-16) |
| 3 | **Dive passes** at the target (36 % of attack choices) | engine dive path, CSFL dive bomb | engine present | partly seen: dives to the player's feet and pull-outs 5 m up (2026-12-15), the pull-out freezes |
| 4 | **Hovers** near the target (52 %), about 10 s, turning to face it | engine hover request -> graph HoverStart / HoverStop -> FlightHovering | Hover state added 2026-12-15, idles HoverStart / HoverStop written | untested (no hover seen since the fix) |
| 5 | **Breathes fire or frost** while hovering, and on fly-bys (75 % flying attack) | shout spell on the NPC, graph Shout_Hover* / flight shout states | breath clip and event work from the console (2026-12-14); no spell the AI uses in combat | missing in combat |
| 6 | **Lands** in a clear spot near the target (85 %) and **fights on the ground** 7.5-15 s: bite, tail, wing, breath | engine landing request -> FlyStop* idles -> graph Land -> FlightLand / FlightLandEnd | style set to no landing; no Land / Ground states | missing |
| 7 | **Takes off again** after the ground time | as 1 | as 1 | missing |
| 8 | **Perches** on towers, word walls, rocks and attacks from there (50 %, 4-15 s) | perch furniture + FlyStopPerch* idles + graph Perch states | no perches converted | missing |
| 9 | **Crash-lands when badly hurt**, fights on the ground, dies there (MTDeathIntro), soul absorb | FlyStopInjured / FlyStopCrash idles, graph Land injured / crash, dragonActorScript | none | missing |
| 10 | **Grabs and kills** a victim in flight | Flight kill grab states + FlightActionGrab handlers | handlers absent from Starfield.exe | not possible without engine work |
| 11 | Plays a hit reaction and carries on (**never freezes**) | graph flinch / stagger states | borrowed flyer branches; stand-in clips 2026-12-16 | broken (57 s freeze in combat at a pull-out point, 2026-12-16 07:29) |
| 12 | Stays **near its fight**; if it loses the target, searches then returns to its spot | engine combat search | engine present | broken (out of range it climbs 40 m per step without limit, 2026-12-16) |
| 13 | **Never bites in flight and never chases close in the air** (owner, 2026-12-18: "a dragon never does the thing while flying where it flies down and tries to bite the player, biting ONLY happens while landed", and ours gets closer / chases more than Skyrim's). In the air it keeps its distance: circles, hovers and breathes from range; bite / tail / wing attacks only on the ground | flight combat tree choices (hover, dive bomb, flying attack with the ranged breath), landing for melee | ours swoops at the player down to 1–5 m about every 12 s (runs 14–17): hover always fails (no hover path), so every attack choice falls to dive bomb / flying attack; no ranged attack, so flying attacks and hover points are at the player; no landing (style NoLand) | broken |

## How each test is judged from now on

A run reports, for each item it touches: what the list says should happen, what the logs show, and the verdict.
A baseline run of a vanilla Starfield flyer (same spot, same logging) shows what Starfield's own AI does with its
own graph, so a difference can be put on our conversion or on the dormant engine code.

## Plan

Stage B replaces the borrowed graph with Skyrim's DragonBehavior translated (src/fo4sf/behavior_to_agx.py): items
1, 4, 6, 7, 9 and 11 depend on it. Then the breath spell (5), the full combat style csDragon (6), perches (8).

## Stage B: what translating Skyrim's graph takes (checked 2026-12-16)

* **The translator works on the whole graph** (verified, offline): `scripts/armor/behavior_to_agx.py` on
  DragonBehavior.hkx in 0.8 s: 61 graph files, 66 machines, 218 states (217 with a clip, 2 pose-matching states
  empty), 404 transitions (188 from wildcards), 29 blends, 6 switches. Not carried over: 118 modifiers (expressions
  that set variables, look-at, foot IK, events sent on leaving a state). Never loaded in game.
* **Where it plugs in:** Skyrim's root (BHR_Master) only adds death / ragdoll, which Starfield's Creature_Root does
  itself. Its main machine BHR_Default (ground, take-off, flight, hover, land, perch, kill grab) takes the place of
  our S2S_Dragon_Flying, the graph behind the dragon's input on Creature_Flying's rig switch
  (creature_build.rig_graph). The race, plugin records and AnimInfo graph name stay. BHR_Default starts on the ground.
* **Clips:** the translated graph names its 212 clips by Skyrim's clip generators (CLIP_Hover_Exit_Default ...);
  none of our 61 converted dragon clips carry those names (ours use FlyerA's tags). The build's own_clips step
  (tag, a Starfield descriptor to copy, a Skyrim clip) converts them, generated from the translation instead of
  listed by hand. Paired kill moves live in SharedKillMoves and are left out.
* **Idles:** flight_idles.records writes the Skyrim idles whose events the graph handles; with the full graph that is
  take-off and landing too. Open: the landing / perch idles test condition functions 72, 372 and 613, which
  KNOWN_CONDITIONS does not list; they are left out until their Starfield indices are checked.
* **Events from Starfield's engine** (attack, stagger, death, flinch) must reach Skyrim's names (staggerStart,
  injureStart ...); the names the engine sends are not yet listed.

B1, the first in-game gate: the dragon on the translated BHR_Default with its own clips, flight / hover / take-off
idles, still the no-landing combat style. Judged against items 1, 2, 4 and 11 above.

## Stage B1 built (2026-12-16, owner: "yes"; creatures_auto15, not installed, not tested in game)

- **What:** the dragon profile's `rig_graph.skyrim_graph` translates BHR_Default (DragonBehavior.hkx, Skyrim's whole
  ground / take-off / flight / hover / land / perch machine) into 57 graphs (S2S_Dragon_BHR_Default and its shared
  parts). S2S_Dragon_Flying keeps Starfield's Alive / Dead switch; its Alive input (node 3, Starfield's equip / cripple
  / stagger / flinch / melee / dodge / ranged / pathing chain) is now a graph ref to S2S_Dragon_BHR_Default. Death stays
  Starfield's. Skyrim's own stagger and injure states (ST_Flight_Stagger / ST_Flight_Injure) take the place of
  Starfield's flinch branch, the one the freezes sat in.
- **Clips:** every clip generator of the machine is converted under its own name (192; looping ones on RunForward's
  descriptor, one-shots on Idle_Flavor01's); the 9 paired kill moves are left out. The dragon's table holds them
  (314 clips).
- **Variables** (Skyrim's damped ones come from modifiers the translator leaves out): TurnDeltaDamped ->
  TurnDeltaSmoothed (degrees, both), DirectionDamped -> Direction (0..1, both), FlightPitchBlend -> VerticalDirection
  on |sin| curves (flight_graph.pitch_curves' rule). iInjured, TweenEntryDirection and iCombat stay unset (0: not
  injured, from the front). Supported hypothesis until it flies.
- **Start state:** ST_Flight, not Skyrim's ST_Ground: a placed dragon is airborne in Starfield, and with no landing
  yet it would never reach the ground to take off. Take-off is wired (TakeOff / TakeOff_Vertical idles, the take-off
  clips) but is only reached once landing works.
- **Idles:** 13 (fly start to cruise / hover / take-off / perch, hover start / stop). The landing idles (FlyStop*) wait
  for conditions 72 / 372 / 613 to be checked in Starfield.
- **Translator fix:** blend curve points are on the 0..1 scale of the node's range (verified on Creature_Flying:
  Speed 0..8, TurnDeltaSmoothed -90..90 both use 0..1 points); the translator wrote raw weights, which only matched for
  0..1 blends.
- **In-game gate:** items 2 (cruise), 4 (hover), 11 (no freeze); item 1 (take-off) needs B2's landing first.

### B1 in game (2026-12-16 14:43, creatures_auto15 installed; owner: "Yes")
- Spawned 25 m from the player (FF018FCE): it stands on the ground in its bind pose (wings flat out, neck straight up)
  and never moves: position the same for 2 minutes, fly state 0, not flying; the probe re-registers its animation
  events every ~17 s. `startcombat player` put it in combat 2 for 11 s, then 0; nothing moved. **Verified: the
  translated graph plays nothing** (the old copy's Alive chain played; only that input changed).
- Not known yet why: the writer's state-machine graphs have never run in game (behavior_to_agx's "not yet tested").
  Next: compare agx_write's output with vanilla state-machine graphs reached by a graph ref, and an in-game bisect with
  one translated machine of one clip behind the same input.
- **Format gap found (verified 2026-12-16, Creature_Melee / GunActions / Creature_Staggers .agx):** a vanilla
  state-machine graph ends with five graph-level property sheets: Property / Value, a **State Name / Node ID table
  naming every state**, and empty Enter Events, Exit Events and Swap Graph Events sheets; it also has a
  `<Category>` line. agx_write writes only the first sheet and no category. The state-name table is the first suspect
  for a machine that plays nothing.
- **Second B1 run (15:07, creatures_auto16: the five graph sheets and Category added): still the bind pose**, never
  moves, combat 2 from `startcombat player` with speed 0. So the graph sheets were not the (only) cause.
- **Offline after it (verified 2026-12-16):** the start chain resolves (BHR_Default -> BHR_Flight -> Flight_Default ->
  Cruise -> BLD_Flight_Default_Flap, all 9 flap clips present as .afx). The remaining layout gap: in the shipped
  graphs 2052 of 2055 states carry their own **Enter Events and Exit Events sheets** (Creature_Melee's MeleeAttack01
  sends AttackStart / AttackStop from them); none of our 211 states had them. The writer now writes them, and every
  state of the rebuilt dragon (creatures_auto17) has a layout seen in the shipped files (122 animation, 66 graph-ref,
  20 embedded-machine, 3 embedded-tree states). Not yet run in game.
- **Third B1 run (15:26, creatures_auto17, every state with its Enter / Exit Events sheets): still the bind pose**,
  speed 0 in combat. **Verified: the sheet layout is not the cause.** Next: a minimal in-game bisect (one state machine
  from our writer with one flap clip behind the same input), to tell a writer / graph-ref problem from one inside
  the translated graph.
- **Bisect 1 (15:35): S2S_Dragon_BHR_Default replaced by a one-state machine from our writer playing
  CLIP_Flight_Default_Flap_Default: still the bind pose.** So the translated graph's content is not (alone) the cause.
  Checked offline after it: the clip's .af / .afx match a working clip's layout (Idle); the new graph-ref node in the
  parent matches a vanilla one (Creature_Flying's Creature_EquipUnequip ref) row for row; repeated input / output ids
  are normal (vanilla has them); the offsets table (one set, Creature_Flying) holds all 148 CLIP_ tags. **Unresolved:**
  whether the parent's changed slot, our state machines, the new clips or the changed tables / plugin stop the set.
  Next split: put back only the pre-B1 parent graph (stale 2026-12-16_before_b1) with every other B1 file kept.
- **Bisect 2 (15:45): the pre-B1 parent S2S_Dragon_Flying with every other B1 file kept (tables with 314 clips,
  event list, plugin, the 57 graphs on disk): the dragon flies as before** (FlightCruising every second, climbs to
  40 m, engages the player). **Verified: B1's tables, event list and plugin are fine; the bind pose comes from the
  re-pointed Alive slot or what is behind it** (our state machines or the new CLIP_ clips). Next: the B1 parent with
  a one-state machine playing the old, working Idle tag behind the slot.
- **Bisect 3 (15:57): the B1 parent with a one-state machine from our writer playing the old, working Idle tag:
  still the bind pose.** So the new CLIP_ clips are not the cause; left: the re-pointed slot or our writer's state
  machines. Offline: Starfield ships Test_Fins.agx, a one-state machine playing Idle; ours differs only in name,
  category, positions, guid, an unlinked input, and four rows every other shipped animation state has. Next: Test_Fins
  itself, renamed S2S_Dragon_BHR_Default, behind the slot (staged in C:\Modding\work\s2s\b1_bisect4).
- **Bisect 4 (16:11): Starfield's own Test_Fins.agx (a one-state machine playing Idle), only renamed
  S2S_Dragon_BHR_Default, behind the slot: still the bind pose.** **Verified: our writer is not the cause; nothing
  plays from that slot.** Offline: the slot's graph-ref node is identical in style to the one in the root
  Creature_Flying that reaches S2S_Dragon_Flying (which works), and a switch input feeding a graph ref to a state
  machine is vanilla (MeleeAttackSwitch's Melee input -> Creature_Melee in this very graph). Differences left: our
  targets are new, loose, state-machine graphs one level down; S2S_Dragon_Flying is a new loose blend tree. Next
  split: the slot pointing at the archive's own Test_Fins by name (no loose file).
- **Bisect 5 (16:29): the slot pointing at the archive's own Test_Fins by name: still the bind pose.** So nothing
  plays from that slot whatever is behind it. **Cause found offline (supported hypothesis, not yet run):** shipped
  Creature_Flying has exactly one node no other node links to (node 25, its Rig Switch: the output); B1's copy had
  three (the old EquipMerge's inputs, node 2 Creature_EquipUnequip and node 14 CrippleSwitch, were left unlinked by
  the swap). Fix: graph_fork.keep_reachable drops every node the output does not reach and renumbers the links;
  creature_build runs it after the swap (refuses a copy without exactly one output) and reports the dropped nodes.
  Rebuilt dragon (creatures_auto18): S2S_Dragon_Flying keeps 10 nodes, one output.
- **Pruned main graph + Skyrim's translated graph (creatures_auto18, 16:44): Starfield closed within a second of
  the spawn**, no crash log, no Windows error event; the probe logged only its init (no 3D load line). Every earlier
  B1 run loaded the dragon fine (bind pose). **Supported hypothesis:** the pruned slot now reaches the graph behind
  it, and something in the translated Skyrim graph crashes the engine when it starts. Next split: Test_Fins behind
  the pruned main graph (plays Idle = the slot is fixed and the crash is in the translated graph).
- **Repeat (17:29): same, Starfield closed within 3 s of the spawn** (probe init only). **Verified reproducible.**
  Offline: the 57 translated graphs use only node types and property names shipped graphs use; every graph ref
  resolves (loose or archive); no graph-ref cycles or self refs. Still unchecked: values (empty blend Variable
  Names on 8 nodes, an "Event" variable type, the 9 paired kill-move tags with no clip).
- **Pruned main graph + Test_Fins behind the slot (17:45): the dragon plays Idle (FlightHovering event at 2.2 s),
  flies (fly true, fstate 3) and climbs; no crash.** **Verified: pruning the nodes the swap left unlinked fixed the
  slot** (the same Test_Fins played nothing behind the unpruned graph, bisects 4 and 5). **So the spawn crash is in
  the translated Skyrim graph** (S2S_Dragon_BHR_Default and the 56 graphs under it). Next: halve it.
- **Bisect 6 (17:59): the slot pointing straight at the translated flight branch (S2S_Dragon_BHR_Default_BHR_Flight)
  closed the game within 4 s of the spawn too. Verified: the crash is in the flight branch.** Offline: every shipped
  blend tree has Link_Style 0 (183 files, 586 embedded) and every shipped state machine 1 (163 of 164, 445 embedded);
  agx_write gave every graph 1, so 19 of our 20 blend trees (the flight branch's Flap, Glide and Feather among them)
  were off. **Supported hypothesis:** that is the crash. Fix: the writer gives blend trees 0 (creatures_auto19, 21
  files change; every graph's Link_Style now matches its kind).
- **Link_Style fix in game (creatures_auto19, 18:13), whole translated graph behind the slot: Starfield still closed
  within 3 s of the spawn. Verified: Link_Style was not (or not the only) cause** (the fix stays: it matches every
  shipped graph). No writer state machine has played in game yet: bisect 3's one-state Idle machine was tested only
  behind the unpruned slot, where even Test_Fins played nothing.
- **Run 1 (18:25): our writer's one-state machine playing the old Idle tag, behind the pruned slot: plays and flies
  (FlightHovering every second, climbs to 40 m), no crash. Verified: the writer's state machines work in game.**
- **Run 2 (18:32): the same machine playing the new CLIP_Flight_Default_Flap_Default: no crash, but the bind pose
  (fly false). Verified: the newly converted Skyrim clips do not play, though the clip is listed in the dragon's
  AnimationFileData and AnimationOffsets (1.0 s, events FlightCruising/Sync*), and its .af/.afx exist next to
  Idle.af.** Offline: the dragon's offsets table does not list "Idle" at all (neither does the old S2S Creature
  AnimInfo copy, 3 tags), so offsets do not decide whether a tag plays; no mod ships animationfiles.txt. How the game
  maps a tag to a clip file, and why Idle resolves while the CLIP_ names do not, is **unresolved**. The crash is a
  separate fault (the clip alone gives the bind pose, not a crash). Run 3 not used: with no new clip playing, the
  flap blend tree on its own could not tell the two faults apart.
- **Why the new clips play nothing (verified offline 2026-12-16):** the flap clip decodes like Idle (83 bones,
  31 frames, about 50 moving; .afx differs only in tag, events and foley). A graph animation node plays a TagName only
  if the game's tag registry has it, and the game fills it only from its archive's anim_actions / anim_states.xtbl
  (SAM test 2026-11-23, docs/armor/animation-port.md). "Idle" is a shipped name; none of our 148 CLIP_ names is.
  SAM's log for the 18:26 run: it declared S2S Magic's 10 tags and none for S2SCreatures (the fragment held only
  anim_events.xtbl). Fix: creature_tables writes fragments\S2SCreatures\tables\anim_actions.xtbl naming every
  TagName in the mod's graphs that the shipped tables lack (case ignored; "None" left out; an earlier build's names
  kept on --reuse). Dragon build creatures_auto20: 201 names (195 CLIP_ plus the 5 paired kill moves); that file is
  the only change.
- **Name list in game (creatures_auto20):** SAM's log: "S2SCreatures\tables\anim_actions.xtbl : 201 tags", 211
  declared before the first graph. (a) **Whole translated graph (18:56): still closes the game 3 s after the spawn.**
  (b) Flap-only one-state graph: the first try died on the loading screen into Riverwood before any spawn (18:58, not
  the dragon); the retry (19:06): **the new clip plays: the dragon flies (fly true, climbs to 40 m, speed 9.9), the
  graph steps and sends motion 120 times a second, engages the player after 16 s.** **Verified: declaring the names
  fixed the bind pose.** Open: the probe logged no FlightCruising events from the flap clip (Idle's FlightHovering
  did arrive in run 1). The crash remains, in the flight branch, now with every name declared.
- **Bisect 8 (20:58, creatures_auto20): slot pointed straight at S2S_Dragon_BHR_Default_BLD_Flight_Default_Flap,
  the flap blend tree alone (14 nodes: blends on VerticalDirection / TurnDeltaSmoothed, a switch, 9 clips): Starfield
  closed 4 s after the spawn. Verified: the crash is in that one blend tree.** The series stopped there (runs on the
  cruise machine and flight default not needed).
- **Likely cause, found offline (2026-12-16):** Starfield declares every graph variable in
  meshes\animtextdata\tables\anim_variables.xtbl (404 entries, name and type: Float / Integer / Boolean / Vector).
  The flap tree's switch reads Skyrim's iInjured, which that table lacks and no shipped graph uses; the blends'
  VerticalDirection and TurnDeltaSmoothed are declared. Across all 57 translated graphs four variables are undeclared:
  iInjured (switches in flap, glide, feather and two turns), iCombat (two transition conditions in ground default),
  TweenEntryDirection (blends in 10 hover-entry and landing approaches) and TweenEntryDirectionFlightKillGrab. SAM
  merges only anim_events, anim_syncs, anim_actions and anim_states (strings in SfAnimIndexLoader.dll), so a variable
  cannot be declared the way the names were. **Supported hypothesis:** a node reading an undeclared variable crashes
  the graph's start.
- **Fix (converter rule):** skyrimbehavior now reads each variable's start value (hkbBehaviorGraphData's
  variableInitialValues, 6-byte variableInfos with the type at 4; verified on dragonbehavior.hkx: defaultBlend 0.6,
  MaxSpeed 7500, iState_DragonHovering 2; all four undeclared ones start at 0). behavior_to_agx.freeze_undeclared holds
  every variable Starfield does not declare at that value: a switch becomes the branch it picks, a blend the input
  weighed most (unreachable nodes dropped, node 0 stays the output), and a transition condition is decided (the term
  goes if it holds, the transition if it cannot). creature_build reads Starfield's anim_variables.xtbl for it and
  reports variables_held. Dragon build creatures_auto21 (59 s): iInjured 5, iCombat 2, TweenEntryDirection 10,
  TweenEntryDirectionFlightKillGrab 1 held; no undeclared variable left; every blend tree has one output; 17 graphs
  and the name list change (146 names: the injured clips are no longer played). Cost: the dragon never uses Skyrim's
  injured flight set or combat-only ground turns until those states get Starfield variables. Not yet in game.
- **Load-order check (2026-12-16, offline, MO2 profile Default):** no enabled mod above S2S Creatures replaces a
  dragon file (only S2S Beast Test's 4 neutral material / texture files overlap, unrelated); SAM's overwrite output
  holds 10 animationfiledata sets (S2S Magic / humans), not the dragon's. Only S2SProbe.esm overrides the dragon's
  records: its RACE differs from S2SCreatures' only by the Flies flag (DAT2 0x80) and its NPC_ only by the probe
  script, so both match the B1 plugin otherwise. SFSE plugins that run on every actor's animation: S2SFlight and
  S2SFlightDiag (ours, S2S Probe), S2SCombat (ours) and OSF Animation 1.4 (hooks AnimationManager::Update and
  BGSModelNode::Update; it also installs a crash catcher that wrote a dump on 12-07 but nothing for today's crashes,
  so the spawn crash skips ordinary exception handling, as a stack overflow would; **unresolved**). All of them were
  loaded in the runs where Test_Fins and the one-state flap graph played and flew.
- **Rebuild in game (creatures_auto21, 20 files, whole translated graph in the slot):** run 1 (22:06, load order as
  is): Starfield closed 3 s after the spawn. Run 2 (22:47, S2SFlightDiag moved to stale\2026-12-16_run2_no_diag, OSF
  Animation unticked by the owner; neither wrote a log that session): closed 3 s after the spawn too. **Verified:
  holding the undeclared variables did not stop the crash, and neither the diagnostic nor OSF Animation causes it.**
  The variable rule stays (it matches what the game can read). Still loaded: S2SFlight, S2SCombat (ours). Next:
  the fixed flap blend tree alone behind the slot, then its parts.
- **Run A (23:11): a minimal writer blend tree (one blend on TurnDeltaSmoothed over two Idle animation nodes, the tag
  that plays in run 1 of bisect 7) as S2S_Dragon_BHR_Default: Starfield closed 3 s after the spawn. Verified: any
  blend tree from our writer crashes the game, whatever it plays** (the series stopped there).
- **Cause, found offline (verified against every shipped graph, 347 files):** all 182 shipped blend nodes carry a
  second property sheet, one row per input (unnamed name column, Param, SM Evt, Enable Events, Disable Events); all
  434 shipped switch nodes carry one per case (Def., SM Evt, Param = the variable value that picks the case, Tag,
  Event List). Our writer wrote neither. Also, every shipped blend on a variable with weight curves is "Parametric"
  (126 of 126, divisions 1-32); "Standard" (divisions 0) is only used without a variable or curves. Ours were
  Standard with divisions 0. **Supported hypothesis:** the game reads the missing input sheet and crashes (the crash
  skips ordinary exception handling).
- **Fix (writer):** blends get the input sheet (Param 0 on Parametric, a Standard blend's first input 1, the rest
  0), Parametric with divisions 4 when they have a variable and curves; switches get the case sheet (Param 0, 1,
  2 ...). Dragon build creatures_auto22: 8 graph files change (8 Parametric, 5 Standard blends without a variable;
  no switches left after the variable rule); every blend has its sheet. Writer test graph rebuilt in
  C:\Modding\work\s2s\b1_bisect9b. Not yet in game.
- **B1 on the fixed writer (creatures_auto22, 2026-12-17 01:31, whole translated graph in the slot, no input after
  the spawn; S2SFlightDiag and OSF Animation still out): no crash. Verified: Starfield runs Skyrim's translated dragon
  graph.** Over 3 min 25 s:
  - the graph sent 246 "FlightCruising" messages (the event Skyrim's flap clips carry), about one per 1.3 s;
  - it took off, climbed to ~37 m, cruised out to ~170 m, turned back and engaged the player by itself (01:31:50);
  - in combat it circled the player 33-55 m out at ~10 m/s for the remaining 3 minutes, **without freezing** (the
    borrowed graph froze within 1-2 minutes in every combat run);
  - **unresolved:** its height stayed at exactly z 149.819321 from 01:31:45 to the end (no climb or dive at all,
    unlike every run on the borrowed graph); it never hovered, never made an attack pass and never breathed (hover
    and attacks are not wired to the AI yet); whether the wings visibly flap and bank is not seen (the dragon was out
    of frame).
  - The tiny writer blend tree run was not needed.
- **Owner, watching the 01:31 run: "it is randomly playing these like almost maybe death or something like
  animations".** Offline map of what the translated flight branch can play (verified from the translated model):
  - BHR_Flight: the cruise graph, plus CLIP_Flight_Injure on "injureStart" and CLIP_Flight_Stagger on "staggerStart".
    No Starfield graph or table uses either event, so Starfield's engine doesn't send them; these states only play if
    something of ours sends them. Same for "roarStart" (neck roar).
  - BHR_Flight_Default: cruise, and CLIP_Flight_Default_FeatherStop on "FlightCruiseToFeatherStop" (a Skyrim event,
    unused by Starfield; probably sent by the clips' own annotations, unverified).
  - Cruise: flap / feather / glide on Skyrim's "Flap" / "Feather" / "Glide" events (same, from annotations).
  - BLD_Flight_Default_Cruise layers a neck state machine over the body. Skyrim limits that layer to the neck bones;
    ours is a plain blend without a variable, the neck input at weight 0, and the neck machine's default state is
    empty (bind pose). The neck roar / shout can't show this way. Starfield's "Layer" blend type is the likely
    equivalent (unverified).
  - **Unresolved:** which clip the owner saw. Candidates: glide / feather / dive / featherstop clips that look wrong
    after conversion, the left / right blends, or the empty neck input mixing in the bind pose.
- **State logging (owner: "Yes", 2026-12-17).** Verified offline: Skyrim's dragon states carry their own enter / exit
  events (hkbStateMachineEventPropertyArray), and the converter dropped them. ST_Flight sends FlightCruising,
  ST_Hover FlightHovering, ST_Land FlightLanding, the touch-down states FlightLanded, the take-offs FlightTakeOff, the
  ground attacks attackStop on exit, ST_Ground_Combat WeaponDraw. General rule now (behavior_to_agx `_state_events`):
  every translated state keeps them, and the build registers the ones the game's anim_events.xtbl lacks (FlightLanded,
  FlightActionEnd, KillMoveStart, MTState, Up, summonStop). Test builds (`creature_build --state-tags`) also give
  every state an "S2SSt<n>" enter event (report skyrim_graph.state_tags maps each to its state; 211 for the dragon),
  and the probe registers S2SSt0..399, so the Papyrus log says which Skyrim state the dragon enters, by time.
  Build creatures_auto23 (41 files differ from auto22: graphs and the event fragment; all 58 graphs read back).
- **State-logged run (auto23, spawned 08:16:43, owner watching; 3 min 20 s, no input after the spawn).** No crash; it
  took off, climbed and engaged the player at 08:17:11. The state tags (verified) show where the death-like look comes
  from: in the first 30 s the dragon entered **ST_Flight_Injure** (Skyrim's wounded-flight clip, MTFlight_Hit) 13 times,
  and it flicked between ST_Flight_Default_Flap and _Feather several times within one second, with
  ST_Flight_Default_FeatherStop entered 69 times. Counts over the run: Flap 178, Feather 161, Cruise 81,
  FeatherStop 69, Injure 13, Glide 0, Stagger 0. Skyrim enters those states only on the events "injureStart",
  "Flap", "Feather" and "FlightCruiseToFeatherStop"; no converted clip carries injureStart (checked every dragon .afx),
  and Starfield's anim_events.xtbl registers none of them, nor did our fragment. The one registered event among these
  links, "staggerStart", never fired. **Supported hypothesis:** a link whose event name is not in the registry fires
  without its event. Rule (creature_tables.write): every event a translated graph's transitions wait for is
  registered when the game lacks it (72 names for the dragon). Build creatures_auto24: only the event fragment differs
  from auto23. Not yet tested in game.
- **Registered-events run (auto24, spawned 08:33:50, owner watching, 3 min 20 s, no input after the spawn).** No crash;
  engaged the player at 08:34:06. **Verified:** no state tag fired at all after the spawn: no ST_Flight_Injure, no
  flap / feather flicking, no FeatherStop. So the earlier misfires were the unregistered link events (hypothesis
  confirmed). The dragon now stays in its start state (Flap) for the whole run, because nothing sends Flap / Feather /
  Glide. FlightCruising came 80 times (from the flap clip). In combat it circled the player mostly 2-5 m above them
  (28 m for about 40 s); the earlier runs held ~37 m. Unresolved why.
- **Who sends Flap / Feather / Glide in Skyrim (verified from dragonbehavior.hkx's strings):** the graph itself, in
  hkbEvaluateExpressionModifiers. It runs its own speed model and raises the wing events from it:
  - `Speed = clamp(Speed + (MaxAcc * TimeStep), ...)`, `Speed = clamp(Speed - (MaxDec * TimeStep), ...)`,
    drag `Speed - 0.5 * Speed^2 * Drag * 0.00001 * TimeStep`, `MaxSpeedDamped` from PathAngle = |TurnDelta| +
    |PitchDelta|, `TargetSpeedDamped` from TargetSpeed / TweenSpeed / DistToGoal;
  - `Flap if (Speed < TargetSpeedDamped * TargetSpeedThresholdMin) && !IsFlapping`, `Feather if (Speed >
    TargetSpeedDamped * TargetSpeedThresholdMax) && !IsFeathering`, `Glide` in between;
  - `FlightCruiseToFeatherStop if HasTweenSpeed && TweenSpeed < 5 && DistToGoal < 2048 && Speed > 500` and back;
  - `FlightPitchBlendTarget = fabs(MoveDirZ)`, `moveStart / moveStop` from Speed against fMinSpeed.
  The parser keeps these modifiers but not their expression data (hkbExpressionDataArray), and the translator drops
  modifiers. Inputs like TargetSpeed, DistToGoal, TweenSpeed, MoveDirZ, TurnDelta and PitchDelta come from Skyrim's engine.
- **Starfield's graph format can't hold this (verified on the 347 shipped graphs):** NT_ASSIGN_VARIABLE only does
  Assign / Increment / Decrement with constants (292 / 9 / 1), and there's no arithmetic node. NT_EVALUATE_CONDITION_VARIABLE
  sets a bool from a condition, and links can carry conditions; whether conditions allow arithmetic (`a * b`) is
  unresolved.
- **Option 1, offline steps (owner: "Yes", 2026-12-17): Skyrim's graph logic as data, plus how a plugin sets graph values.**
  - **Parser (verified on dragonbehavior.hkx):** hkbExpressionDataArray = 24-byte records @16 (expression char* @0,
    eventMode i8 @16); hkbEvaluateExpressionModifier: enable @72, expressions @80; hkbEventDrivenModifier: modifier
    @80, activate / deactivate event @88 / @92, activeByDefault @96. All 38 arrays read as text; EDM_Flap wraps
    AccelerationModifier on FlapThrustBegin / FlapThrustEnd, EDM_Feather DecelerationModifier on FeatherBegin / FeatherEnd.
    Also found: "injureStart if (Injured)" (EEM_Injured), so Skyrim's wounded flight follows the graph bool Injured.
  - **fo4sf.skyrim_expressions.extract:** every expression and BSIsActive modifier in evaluation order, with the
    Skyrim states that must all be active for it to run, its event switch, each machine's states and parent state,
    and the graph's variables with start values. Dragon: 283 modifiers, 394 expressions, 66 machines. Raised events:
    Flap, Feather, Glide, FlightCruiseToFeatherStop / FeatherStopToCruise, injureStart, moveStart / Stop / Forward /
    Back, turnLeft / Right / Stop, BeginCastVoice, EndResetTween. Not covered (counted in the report):
    BSEventOnDeactivate 41, BSTweener 20, BSInterpValue 16, BSModifyOnce 5, and a few others.
    creature_build writes it to SFSE/Plugins/S2SBehavior/<Race EDID>.json (S2S_DragonRace.json, 152 KB).
  - **Clip markers (verified, general rule):** Skyrim's graph puts its own triggers on 163 of the dragon's clips
    (FeatherBegin, FlapThrustEnd, BeginLand, HoverIdle, LandEnd, ...), and the clips' annotations carry more
    (FlapThrustBegin). af_writer keeps only the events it maps (HitFrame ...), so all of these were dropped. Now each
    clip of a translated Skyrim graph keeps the triggers (relative-to-end times counted back from the end) and the
    annotations that name a graph event, written into its .afx and registered. Partner ("2_...") and sound
    ("SoundPlay.X") names are left out. Dragon: 217 triggers; the flap clip has FlapThrustBegin at frame 9 and
    FlapThrustEnd at 27, the feather clip FeatherBegin at 2. Build creatures_auto26: 161 clip descriptors, the event
    fragment and the new data file differ from auto24.
  - **Graph values from native code (headless Ghidra, agent Q, Starfield 1.16.244; the setter and getter call sites
    checked):** the holder is Actor+0x60 (vtable 0x144cb8d18). Getters are holder virtuals: slot 18 (+0x90) float,
    19 int, 20 bool, `bool (holder*, BSFixedString*, T* out)`; true = found, out not written otherwise. Setters are plain
    functions: float 0x140f0a450 `(holder*, BSFixedString*, float in XMM2, bool alsoSubgraphs)`, int 0x140f0a370, bool
    0x140f0a2b0 `(holder*, BSFixedString*, bool)`; Papyrus passes alsoSubgraphs 0. A setter writes every graph of the
    manager, returns true whenever there is a manager, and **creates an unknown float variable** (supported hypothesis
    from 0x14222b1f0), so check names with the getter first. All access is under the manager's re-entrant lock
    (manager+0x68). Calling from the main thread during an actor update is supported hypothesis (Papyrus and ~24
    engine callers use the same path). Query files: session scratch agentQ\r1-r14.

- **S2SBehavior plugin, written and built (owner: "Yes", 2026-12-17). Not installed, not tested in game.**
  - **Converter (general rule):** fo4sf.skyrim_expressions.program compiles every expression to postfix and writes
    SFSE/Plugins/S2SBehavior/<Race EDID>.txt next to the .json:
    - variables with Skyrim start values;
    - inputs: TimeStep = frame time; TargetSpeed = Starfield graph Speed x 70; TurnDelta, PitchDelta, Direction and
      Injured read from Starfield's graph; MoveDirZ from the actor's movement; DistToGoal 100000; HasTweenSpeed,
      TweenSpeed, IsShouting, IsIdle and bWantCastVoice 0; bHeadTracking 1 (mappings and units: supported hypothesis);
    - outputs: values the modifiers set that the translated graph reads and Starfield declares, with the declared
      type;
    - machines with start states, states with their S2SSt tag, modifiers with paths, switches and lines.
    BSInterpValueModifier is now read too (result moves from source toward target by gain per second: supported
    hypothesis). State tags are now on for every translated Skyrim graph (--state-tags is kept for old command lines).
  - **Dragon (creatures_auto27):** 394 expressions all compile, 1 smoother skipped (no bound gain), 7 inputs,
    **0 outputs**: every value the translated graph reads from these modifiers is a Skyrim-only variable, already
    frozen to its start value (an undeclared variable closes the game). So the plugin's effect on the dragon is the
    events it raises (Flap, Feather, Glide, FlightCruiseToFeatherStop / FeatherStopToCruise, injureStart, turn and
    move events, EndResetTween) and the switches those events drive.
  - **Plugin (native/combat/sfse/behavior, `xmake build S2SBehavior`, separate from S2SCombat):** at data load it reads
    the programs, finds each race by editor ID, checks its game addresses (first bytes of notify, the three setters
    and the animation update; holder vtable slots 1 / 18 / 19 / 20; Starfield 1.16.244) and stays off when one doesn't
    match. It hooks the Actor's animation update (slot 228, as S2SFlightDiag counted it); for an actor whose race has a
    program it reads the inputs, runs one step, writes outputs only to variables the graph has, and sends the raised
    events. State changes come back through the actor's animation event sink (hooked once, from the first converted
    creature's own sink vtable, on the main thread). It logs once a second per creature to S2SBehavior.log: frames,
    graph events heard, live modifiers, active leaf states, Speed / TargetSpeed / IsFlapping..., and events sent.
    **Caution:** S2SFlightDiag hooks the same animation-update slot. Whichever loads second refuses, so keep the
    diagnostic out while testing this.
  - **Core test (native/combat/tests/test_behavior_program.cpp, `xmake run test_behavior_program [program]`):**
    parsing, operators, switches, state tracking, IsActive reset, modifier restart; all pass. On the dragon's
    program: 153 variables, 71 modifiers (shared nodes merged), 218 states, 0 unread lines.
    - 300 frames in the start states: 20 modifiers live, no events.
    - In ST_Flight_Default_Cruise with a target speed of 1400: Flap once, then nothing more, because speed only
      grows between the flap clip's FlapThrustBegin / End markers (the game sends those; the test has no graph).
    - EndResetTween goes out every frame in flight, as in Skyrim (that modifier sits under ST_Flight with no
      switch).
  - **Staged:** C:\Modding\work\s2s\S2S Behavior\SFSE\Plugins\S2SBehavior.dll; the program comes with the S2S Creatures
    build (creatures_auto27). Build output moved to stale\2026-12-17_s2sbehavior_build (the guard walks every file).
  - **In-game run 1 (owner: "yes", 2026-12-17, creatures_auto27 + S2SBehavior v1 installed in S2S Creatures, S2SFlightDiag
    out). Verified:**
    - The plugin loaded the dragon's program (race S2S_DragonRace 17000818, 0 unread lines) and hooked the animation
      update.
    - The dragon spawned at 09:49:24 and **Starfield closed 3 s later**, with no crash log and no Windows error event.
    - "animation event sink hooked" never appeared, so it died in the plugin's first steps on the dragon, before
      the main thread ran its queued task. The logs flush on every line (CommonLibSF flush_on info), so the missing
      lines are real.
    - S2SCombat's log shows animation events arriving on many different threads: actors' animation updates run in
      parallel worker jobs. So v1 read graph values and sent events from inside those jobs. S2SFlightDiag did the same
      calls safely, but from main-thread tasks.
  - **v2 (built, not tested):** all game calls now happen in one main-thread task a frame. A timer thread queues it,
    and it walks ProcessLists' high actors, as S2SFlightDiag did. The animation-update hook is gone, so it no longer
    clashes with S2SFlightDiag. Actors without a graph yet are skipped. Each phase logs its first success ("first step:
    reading inputs", "inputs read", "program step done", "events sent"), so a crash shows where.
    Staged: C:\Modding\work\s2s\S2S Behavior v2\SFSE\Plugins\S2SBehavior.dll.

## Faster testing (owner, 2026-12-17: "we need a faster way of testing, and a more efficient way to get to the bottom of the issues")
- **Why:** each in-game test took 10–15 min and often failed for reasons that had nothing to do with the creature:
  typed console input went astray (a Windows svchost.exe error box took the focus and the keys went into the Skills
  menu), and the game closed with no crash log, so every crash had to be bisected. Both happened today.
- **No keystrokes (scripts/game/auto_test.ps1):** Console Command Runner, an installed SFSE plugin (v1.11; triggers
  DataLoaded, GameLoaded, OnMenuOpenCloseEvent, OnKeyPress, OnItemEquipped, OnQuestStage), runs the console
  commands from S2S_AutoTest.toml in the S2S Probe mod:
  - main menu opens → `load S2SDragonTest`;
  - loading screen closes → `player.setav health 100000`, `player.placeatme <creature> 1 25 0`.
  The script launches through MO2, watches for the creature, then watches Secs more or until the game closes. It
  collects the logs into C:\Modding\work\s2s\tests\<date>_<tag>\ with a summary.txt (timeline, menus, crash log,
  S2SBehavior, probe, commands run), closes the game it started, and renames the config to .off.
  - **Why it's safe from pop-ups:** the game keeps running when it isn't in front (StarfieldCustom.ini
    bAlwaysActive=1), and nothing is typed.
  - **Menu order (S2SCombat log, verified):** main menu closes → loading screen opens → loading screen closes → HUD
    opens.
  - **Still needed once:** the save S2SDragonTest at the test spot.
- **Crash logger (native/combat/sfse/crashlog, S2SCrashLog.dll, staged in C:\Modding\work\s2s\S2S CrashLog):** a
  vectored exception handler, which runs before any other handler. On access violations, stack overflows, illegal
  instructions and similar, it writes SFSE/Logs/S2SCrashLog.log: the faulting module + offset (Starfield.exe also as
  its Ghidra address), the address read or written, the registers, and the unwound call stack. It only logs: at most
  40 entries, 2 per faulting address, flushed each time, written with Win32 calls on a pre-opened file. If the crash
  is a fast-fail or a plain process kill, nothing runs, so an empty crash log is itself a clue. Not yet tried in game.
- **Auto test run 1 (2026-12-17 10:44, S2SBehavior v2 + S2SCrashLog installed; the save S2SDragonTest made once by
  typed input, on the plain by Whiterun). Verified:**
  - Console Command Runner read S2S_AutoTest.toml, but **no save was loaded in 5 min**.
  - The main menu opens about a minute before data load ends (Scaleform up at 10:45:13). Console Command Runner, like
    S2SCombat and OSF UI, starts listening for menus only at data load (10:46:03), so the "main menu opens" trigger
    never fires.
  - The exe's console table lists SaveGame (short "save") and LoadGame. Whether "load" is a short form is unresolved.
  - Fix: the load goes on Console Command Runner's DataLoaded trigger, as `LoadGame S2SDragonTest`.
  - The game didn't crash. S2SCrashLog wrote only its start line, so nothing faulted in 5 min at the menu.
- **Auto test run 2 (2026-12-17 10:55, `auto_test.ps1 -Tag behavior_v2_run2`): the automatic start works.**
  Launch to closed took 295 s, with no typing. DataLoaded ran `LoadGame S2SDragonTest`, the loading screen closed at
  10:56:44, the dragon was placed and seen at 10:56:47, and it was watched for 180 s.
  - **S2SBehavior v2 ran for 3 min without a crash.** Its event sink was hooked, it ran ~95 steps a second on the
    dragon (FF017265), and S2SCrashLog logged no fault.
  - **But it never left its start states** (ST_Ground_Idle...): it heard 0–8 graph events a second and **no
    S2SSt tag**, so it sent nothing.
  - The probe, registered for all 400 tags, heard FlightCruising 42 times and also no tag.
  - The dragon itself took off, climbed to ~38 m, went into combat with the player and cruised at 10 m/s.
  - **Cause (supported hypothesis):** only a state's first enter event reaches the actor. Every build since auto23
    lists FlightCruising first and S2SSt<n> second. In auto23 the tags did arrive, and also in vanilla states have up
    to 24 enter events, but whether any after the first reach a script is unverified.
  - **Next (built, staged, not tested):** creatures_auto28 puts the tag first (21 graph files change). S2SBehavior v3
    (C:\Modding\work\s2s\S2S Behavior v3) also logs the names of the events it hears each second, so the next run
    settles it.
- **Auto test run 3 (2026-12-17 14:35, auto28 + S2SBehavior v3, 291 s, no typing): spoiled after 12 s, two findings.**
  - **Spoiled:** 0.5 s after the load the player fell through the ground at the test spot (615 m in 12 s, at free-fall
    rate), then a loading screen came, and the dragon was unloaded. Run 2 loaded the same save fine, so the cause is
    unresolved (collision not ready at load?). auto_test.ps1 now marks such a run "SPOILED" at the top of
    summary.txt (a loading screen after the HUD opened, or the player's z dropping over 30 m) and prints it.
  - **Verified:** the converted clip markers arrive. In the first 2 s the plugin heard FlapThrustBegin x2,
    FlapThrustEnd x2, FeatherEnd, AllowFlapExit_Begin / _End, FlightCruising and SoundPlay.
  - **Verified: the "only the first enter event" hypothesis was wrong.** With the tag listed first, no S2SSt tag
    arrived either. The real cause: since auto24 the graph never changes state after the spawn (run auto24 above), and
    the start states' enter tags are sent when the graph starts, before any sink is attached. The plugin's program
    started BHR_Default in ST_Ground (Skyrim's own start), but the translated graph starts it in ST_Flight (creature
    spec "starts"). So the plugin sat in ground states while the dragon flew, and ran none of the flight logic.
  - **Fix (general rule):** skyrim_expressions.extract takes the same starts as the translator, and creature_build
    passes spec["starts"]. creatures_auto29: only the program files change. BHR_Default now starts in ST_Flight, down
    to ST_Flight_Default_Flap, which is where the flap clip that sends FlightCruising plays. The tag-first order stays
    (harmless).
- **Auto test run 4 (2026-12-17 17:04, auto29 programs + S2SBehavior v3, 294 s, no typing, not spoiled, no crash):
  Skyrim's own flight logic changed the dragon's state for the first time.**
  - **Verified:** the plugin started in ST_Flight_Default_Flap. Skyrim's speed model raised **Glide** (x5) and
    FlightFeatherStopToCruise, and the graph went into **ST_Flight_Default_Glide**: its tag S2SSt180 arrived.
  - **Then it was stuck in Glide for 3 min.** With no thrust, the plugin's Speed fell 692 → 187 against a target of
    about 700. From then on it sent **Flap every frame** (~94 a second: mode send_on_true, still true because the Flap
    state's tag never came). The graph never entered Flap (no S2SSt178, no FlapThrustBegin after the first second),
    although the cruise graph has a Glide → Flap link on "Flap" and Flap is registered.
  - **Supported hypothesis:** an event repeated every frame restarts the 0.6 s transition each time, so it never
    finishes. Skyrim ignores the repeat; whether Starfield does is unknown.
  - The dragon itself: engaged the player at about 17 s, then circled 43–56 m away for the rest of the run at a
    constant 42 m above them (the flat height, still unresolved).
  - **Next (built, staged in C:\Modding\work\s2s\S2S Behavior v4, not tested):**
    - a repeat gate: each event is sent again only after 1 s;
    - each log line also lists which sent events the graph accepted (notify's return value), so the next run shows
      whether Flap is refused or restarted.
- **Auto test run 5 (2026-12-17 17:22, S2SBehavior v4 with the repeat gate, 294 s, not spoiled, no crash).**
  - **Verified:** the graph accepted Glide (notify returned true) and went into Glide. From then on it refused every Flap
    (sent once a second, accepted 0 of ~178) and stayed in Glide while the plugin's Speed fell 565 → 170. So the
    repeat wasn't the cause: the graph doesn't take Flap from Glide at all.
  - **Cause (verified in the files; the in-game effect is a supported hypothesis):** agx_write put all of a state's
    incoming transitions in ONE <input>: Flap's input held Feather→Flap first and Glide→Flap second. No shipped graph
    ever does that: 6,539 inputs, each with 0 or 1 link. Each incoming transition has its own input. The game seems to
    use only an input's first link. That fits the run: Flap→Glide (first on Glide's input) worked, and Glide→Flap
    (second on Flap's input) didn't. Every Skyrim state with more than one way in was affected, for every converted
    creature.
  - **Fix (writer, general rule):** each incoming state-machine transition gets its own input (blend-tree data links
    unchanged). Test test_one_link_per_input. The full suite has only the three known unrelated failures; the guard
    passes. creatures_auto30: 15 dragon graph files change; links per input are now 1 (441) or 0 (120).
- **Auto test run 6 (2026-12-17 17:44, auto30 with one link per input, S2SBehavior v4, 298 s, not spoiled, no crash):
  Skyrim's own wing logic now drives the dragon's states (verified).**
  - The graph accepted Flap 17, Glide 17 and Feather 8 times, and entered each state, each time with its tag (S2SSt178
    / 180 / 179 heard 17 / 17 / 8 times). Time per state: Flap 135 s, Glide 41 s, Feather 5 s. So the writer fix
    worked: Glide → Flap now goes through.
  - **The freeze is back** (probe freeze check): the dragon hung in the air for 46 s from 17:46:30, and again later
    (positions unchanged for tens of seconds, then jumps). It never went into combat.
  - **When it froze:** 3 s after the graph accepted Flap and entered ST_Flight_Default_Flap. From then on the plugin
    heard no clip marker at all (no FlapThrustBegin / End, no FlightCruising), so the flap clip wasn't advancing. Even
    before that, markers came in bursts (one at :21, then four at once at :26), which fits an animation update that's
    skipped and then catches up.
  - The probe's AttackEnd and FlyStartCruise didn't free it. Sending them made the states flick within 2 s
    (179 / 178 / 180) without movement.
  - Because there's no thrust (thrust only runs between FlapThrustBegin / End markers), the plugin's Speed sinks in
    Flap too.
  - **Supported hypothesis:** the actor's animation update stops or is skipped (the update-skip found with
    S2SFlightDiag earlier); a frozen graph sends no markers and doesn't move the dragon. Unresolved why it starts
    after entering Flap.
- **Auto test run 7 (2026-12-17 17:52, run 6's setup plus S2SFlightDiag v9 back in S2S Probe): spoiled.** The player
  fell through the ground again (615 m, then a loading screen at 17:54:42), the second time in 6 runs.
  - **The 12 s before that (verified):** the dragon's animation update ran 156–172 times a second without a break.
    The reduced-update flag (actor+0x378 bit 21) was never set. Meanwhile the plugin heard no clip marker for 4 s
    (17:54:33–36).
  - So, at least here, the graph was being updated while the flap clip sent nothing. That weakens the "skipped
    update" explanation of the freeze, but it needs an unspoiled run to settle.
  - **Fall guard:** auto_test.ps1 now runs `tcl` before the other post-load commands, so the player can't fall
    (-NoFallGuard to skip it; later made opt-in as -FallGuard, see the correction after run 11).
- **Auto test run 8 (2026-12-17 17:58, fall guard on, S2SFlightDiag v9, 294 s, not spoiled, no crash): frozen the
  whole run, and the diagnostic shows how (verified).**
  - The dragon never left its spawn point (2565.06, -806.19, 116.65) and never went into combat. The probe's and the
    diagnostic's freeze kicks (ActionEnd / AttackEnd / FlyStartCruise) were all refused.
  - The plugin saw Flap (start) → Glide → Flap (S2SSt178 / 180 twice each, Glide and Flap accepted twice), then
    nothing.
  - The diagnostic, every second: **graph steps 120, motion deltas 0**, controller move calls 0, animation updates
    120, reduced-update flag never set, path follower updating with a goal. In the first two seconds there were
    deltas 88–89 and move calls 88–89, and they dropped to 0 at 18:00:13, right after the dragon re-entered Flap.
  - So the freeze isn't a skipped update. The graph is stepped, but the state it's in produces no motion and no clip
    markers.
  - **Supported hypothesis:** re-entering a state that is a graph ref (NT_GRAPH_REF to a separate blend-tree file)
    stalls. The dragon had 38 graph-ref states (13 of them pointing at blend trees, including Flap / Glide / Feather).
    The shipped graphs have 295 states that hold an embedded blend tree, and almost no graph-ref states: about 21
    transitions into one across all 347 files.
  - **Rule (translator, general):** a state that plays a blender or selector holds an embedded copy
    (NT_BLEND_TREE_EMBEDDED), even when other states share it. Test test_shared_blend_tree_state_is_embedded. The full
    suite has only the three known unrelated failures; the guard passes.
  - **creatures_auto31:** the dragon has 39 graph files (was 58; 19 blend-tree files are no longer used) and 36 files
    change. Its states: 73 animation, 25 graph ref (state machines only), 20 embedded state machine, 14 embedded blend
    tree. The S2SSt numbers shift, and the program is rebuilt with them.
- **Auto test run 9 (2026-12-17 21:44, auto31 installed, the 19 unused graphs moved to
  stale/2026-12-17_before_auto31/unused, fall guard on, S2SFlightDiag v9, 300 s, not spoiled, no crash): frozen
  again, 2 s after the spawn. The embedding rule did not fix the freeze.**
  - Same shape as run 8 (verified): the graph started in Flap (FlapThrustBegin, AllowFlapExit, FlightCruising heard), the
    plugin's speed model sent Glide then Flap in the first second (both accepted; S2SSt182 then S2SSt180 heard), and
    from 21:46:05 on: graph steps 113–120 a second, **motion deltas 0**, move calls 0, no clip marker for the rest of
    the run. The dragon never left its spawn point.
  - **The pattern across runs 6, 8 and 9 (verified from the plugin logs):** every time the graph goes *into* Flap by a
    transition, the clip markers stop (run 6: 18 s in Flap after Glide → Flap with 0 markers, while Glide had sent
    4–13 a second). Going into Glide works the first time. Flap is the only state that had already been active (it
    is the start state) when it was entered again.
  - **Ruled out offline:** the transitions into Flap and into Glide are written the same way (Event, 0.6 s Smooth,
    sync group followed: 1,744 of 1,753 shipped transitions follow it too); the Flap and Glide blend trees have the
    same structure, variables (VerticalDirection, TurnDeltaSmoothed) and curves; our animation nodes' settings match
    the shipped majority on every property; nothing else in the dragon's graphs reacts to Flap. The +0x208 bit 0
    reading toggles on its own and doesn't track the freeze.
  - **Supported hypothesis:** going back into a state that was active before plays nothing. Unresolved: whether it
    is any re-entered state or Flap only.
  - **Test staged (not installed), C:\Modding\work\s2s\test_glide_default:** the same cruise graph with Glide as the
    start state (only the default-state marker moves) and the plugin program starting in Glide. If Flap then plays
    when first entered and Glide dies when re-entered, it's re-entry; if Flap dies anyway, it's Flap.
- **Auto test run 10 (2026-12-17 22:09, the staged Glide-start test: cruise graph default moved to Glide, program
  start Glide; backups in stale/2026-12-17_before_glide_start; 298 s, not spoiled, no crash): it's re-entry, not Flap
  (supported hypothesis, now strong).**
  - Second 1: the plugin sent Flap, the graph went Glide → Flap, **Flap's first entry by a transition played**
    (FlapThrustBegin / FlapThrustEnd / AllowFlapExit markers, motion deltas 94 then 76).
  - Second 2: Glide (re-entered) then Flap (re-entered) were accepted (S2SSt182, S2SSt180 heard). From 22:11:37 on:
    graph steps 120 a second, **motion deltas 0**, no clip markers for the rest of the run; the dragon never left its
    spawn point.
  - Together with runs 6, 8 and 9: a state entered for the first time plays; a state entered again after being
    active plays nothing and stops all motion. The shipped graphs re-enter states all the time, so something in how
    our writer writes states (or their clips) differs. Unresolved: what.
  - **Also found (supported hypothesis):** in the shipped graphs a state's link from itself means "from any state"
    (colorintensitychange.agx: Unpowered / Powered; creature_flying.agx: DeathStart / DeathMovingStart each go into
    their state from itself). Useful for Skyrim's wildcard transitions later.
- **Why re-entry froze it: blend curves not on one grid (Ghidra trace, agent R, 18 runs, scratch agentR/report.md;
  key line checked by Claude in Starfield.exe 2026-12-17).**
  - **Verified:** every transition builds the target state's nodes afresh (new instance number at state-machine
    instance +0x4c, 0x1422a96b0; the evaluation cache 0x14221d800 misses; GetInstance 0x14226c330), so a re-entered
    state starts cold. The BlendNodeInstance constructor (0x1422956b0, checked by Claude: the loop at the end) zero-fills
    the weights, clamps the variable to Range Min / Max, then finds its place by scanning **input 0's points only** and
    reads every other input's weights at the same point indices. A value past input 0's last point finds nothing and
    returns with every weight 0; a child with weight 0 is never evaluated (0x14226bff0), so the state plays nothing,
    sends no markers and gives no motion. The update (0x142295c10) recomputes with the same search.
  - **Our turn blends broke that:** the three hat curves on TurnDeltaSmoothed (-45..45) put input 0's points only at
    0 and 0.5. Any blend built while TurnDeltaSmoothed > 0 got weights 0, 0, 0 (5 blends in the cruise graph, 1 in
    ground locomotion). The start state was built at TurnDeltaSmoothed 0, which is why it played. All 182 shipped
    multi-input blends have the same Ranges on every input, 0 to 1 (verified by agent R).
  - **Ruled out (verified):** port `<id>` / `<idx>` and a link's `<output>` are never read by the loader; output 0 of an
    embedded state is not special; user_id, guid, Sync Only Transition Out, Update Ref Count When Inactive don't affect
    re-entry. A link's `<node>N` is the 1-based source; a link from the state itself goes into the "from any state"
    list (+0xb8).
  - **Rule (writer, general):** agx_write.shared_grid puts every blend's curves on one grid: the union of all inputs'
    Ranges plus 0 and 1, each input's weight from its own curve (its end weight outside it). Test
    test_blend_curves_share_one_grid. Full suite: only the three known unrelated failures.
  - **creatures_auto32:** 2 graph files change (cruise, ground locomotion); all 8 curved multi-input blends in the
    dragon's 39 graphs are on one grid starting at 0 and ending at 1. Not tested in game.
  - **Unresolved:** TurnDeltaSmoothed's units (shipped direction blends use radians, ours ±45).
- **Auto test run 11 (2026-12-17 23:17, auto32 installed: the 2 grid-fixed graphs + the Flap-start program; backups
  in stale/2026-12-17_before_auto32; 306 s, not spoiled, no crash): the graph freeze is gone (verified).**
  - The graph gave motion every frame for the whole 3 minutes (deltas 107–121 a second, never 0) and clip markers
    through about 40 Flap / Glide switches, including many re-entries; in runs 9 and 10 the markers stopped for good at
    the first re-entry. The dragon went into combat with the player after about 10 s and kept turning toward it.
  - **But it never left its spawn point**, and the controller's flight (Floating) step never ran.
- **Correction (verified across all 10 auto test runs): the 'tcl' fall guard stops the dragon moving.** In the four
  runs with tcl (runs 8–11) the dragon had one position the whole run and the Floating step ran 0 times; in every
  run without it the dragon moved (26–424 positions, up to 205 m) and run 7's diagnostic showed the Floating step
  running 57–162 a second. So "never left its spawn point" in runs 8, 9 and 10 came from the test setup, not the
  graph; the graph part of those runs (motion deltas and markers stopping at re-entry) stands, and auto32 fixes it.
  auto_test.ps1: the fall guard is now opt-in (-FallGuard); a fall shows as SPOILED and the run is repeated.
- **Auto test run 12 (2026-12-18 00:04, auto32 as run 11, fall guard off; 298 s, not spoiled, no crash): the dragon
  flies on Skyrim's graph and Skyrim's flight logic for the whole run with no freeze (verified).**
  - It took off, climbed about 42 m in 9 s, went into combat with the player after about 17 s and circled 45–64 m
    from the player for the rest of the 3 minutes (418 distinct positions).
  - Graph motion every second (182 of 182), the controller's flight step in 181 of 182; the diagnostic's freeze check
    never fired.
  - Skyrim's wing logic drove about 40 state changes: Flap accepted 27 times, Glide 20, Feather 6, re-entries included.
  - **Still open:** the height stays flat (162.10, 45.6 m above the player, from 17 s on); no hover, landing or breath
    yet (nothing sends them).
- **Why it never hovers (2026-12-18, Ghidra trace, agent S, 17 runs, scratch agentS/report.md; CanFly and the busy
  check decompiled again and checked by Claude).**
  - **Verified (last run's S2SFlightDiag event log):** in 3 minutes the AI sent the dragon's graph one event, IdleTaunt.
    No HoverStart, no dive, no landing request; fly state 2 throughout. So the flight combat AI never asked; our graph
    is ready for it (Flight -> Hover on HoverStart / HoverStartSafe / FlyStartHover, all registered; all 23 hover clips
    announce FlightHovering; the IDLE route works, the taunt arrived through it).
  - **The tree (verified by agent S, FUN_141d2ea70):** a selector re-checked every second: while **CanFly** holds,
    Orbit (fCombatOrbitDistance 64 m: the 45–64 m circle seen) then a weighted Attack Selector — hover (CSFL 0.52),
    dive bomb (0.36), ground attack (0, never), perch (0.5, fails without perches), flying attack (0.75). If CanFly
    fails while flying it runs the crash-land sequence, whose land nodes fail without landing spots, falling back to
    another orbit. An Orbit ends only when its path ends or its timer runs out **and the busy check is false**.
  - **CanFly FUN_1418db1e0 (checked by Claude):** race flag +0x4b0 0x80, graph bool "Injured" (string set in
    FUN_14003a1f0) false or absent, actor +0xfc bit 0x80 set and bit 0x10 clear, health > 0.
  - **Busy FUN_14198be00 (checked by Claude, first half):** an item state, any of four magic casters (+0x308..+0x320)
    with caster +0x128 set, graph-manager flag 0x1000 via FUN_140f0c480, and more (agent S: +0xfc bit 0x100, flag
    0x20000000).
  - **Hover itself, once picked (agent S, verified in its report):** exterior cell, fewer than 2 actors hovering, a hover
    point from cells with MHDT within the combat ranges, terrain below target height + 24 m − R (R = race DAT2 float
    at 76 × scale; ours is 20.0, so 4 m of margin on flat ground: tight, probably not the blocker), line of sight.
  - Since a dive can't fail to start and none came in 2.5 minutes, the Attack Selector was most likely never reached:
    the Orbit never ended (busy) or CanFly was false (crash-land loop). Unresolved which.
  - **S2SFlightDiag v10 (built, staged in C:\Modding\work\s2s\S2S FlightDiag v10, not installed):** one "decision:"
    line per flyer per second: CanFly and busy (the game's own functions, called on the main thread) with their
    inputs (race flag, +0xfc bits, the four casters' +0x128, graph flags 0x1000 / 0x20000000).
- **Auto test run 13 (2026-12-18 08:31, S2SFlightDiag v10, same dragon files as run 12; owner: "Yes").** Verified (log):
  in all 183 decision lines **CanFly 1 and busy 0** (race Flies 1, +0xfc 0x2080: allow-flying set, bit 0x10 clear,
  not blocking; no caster busy; graph flags clear). So neither suspected gate blocks the flight tree. The dragon
  entered combat at ~48 s and hung 40 m above and ~13 m beside the player at one height (z 156.427) for the rest of
  the run, fly state 2, its path follower holding a path; the AI again sent only IdleTaunt.
- **The likely gate, one level up (verified in the exe by Claude, FUN_141d84110):** the combat Movement tree is a
  selector re-checked every 0.25 s whose children, in order, are "Cannot Move" (MovementIdle + TrackTarget: stand
  and face the target), then "Flight Link" (CanFly or fly state != 0 → the Flight tree), then Find Valid Location,
  Flee, Hide, Search, Ranged Movement, Close Movement. "Cannot Move" runs when NOT Actor vfunc +0x618
  (FUN_1418e4440): vfunc +0x610 (FUN_1418e4320: an actor value at AV slot +0x270 > 0, movement-controller agent set,
  state bits at +0xf8) and !(+0x37c bit 15; ours 0x810020: clear) and !FUN_1419160b0(actor, 1) (the character
  controller's support surface). Idling in place facing the player is what run 13 showed (supported hypothesis).
- **S2SFlightDiag v11 (built, staged C:\Modding\work\s2s\S2S FlightDiag v11, not installed):** adds a "movement:" line
  per second: canmove (+0x618), its inputs (+0x610, +0x37c bit 15, the surface check) and the controller's agent set.
- **Auto test run 14 (2026-12-18 08:43, S2SFlightDiag v11, same dragon files; owner: "Yes").** Verified (log):
  **canmove 1** in every line (vfunc +0x610 1, +0x37c bit 15 clear, surface check 0, controller agent set 3), CanFly 1,
  busy 0. So the "Cannot Move" branch is not it either. **This run the dragon made attack passes:** in combat from
  ~27 s it swooped at the player about 20 times, down to 2–5 m over the ground at 5–60 m, pulling up and sometimes
  climbing to 12–27 m (height no longer flat), always fly state 2, the AI sending only IdleTaunt. So the Attack
  Selector runs (run 13's hang was a different, unexplained case). It never hovered: the hover child (weight 0.52)
  fails when picked and the selector falls through to the next (agent S: a hover start that finds no point fails
  silently).
- **Flight radius rule (converter, 2026-12-18):** the race's DAT2 float at 76 (race+0x6c4, the hover-point search's
  clearance R) was FlyerA's 20 m. The search keeps a spot only if the terrain over a square of R around it lies below
  the target's height + 24 m − R: 4 m of room on Skyrim's ground (its MHDT ceilings include rocks). Skyrim's
  DragonRace (and UndeadDragonRace, the only Skyrim races with one) has a flight radius of 400 units (RACE DATA float
  at 112) = 5.71 m. creature_race.set_flight_radius / skyrim_flight_radius, creature_build.flight_radii: every
  creature whose Skyrim race has a flight radius gets it in metres; the rest keep the template's. Dragon rebuilt as
  creatures_auto33: only S2SCreatures.esm differs from the installed files, by those 4 bytes ("DAT2 flight radius
  20.00 -> 5.71 m"). Whether it lets the dragon hover is a supported hypothesis until a run shows fly state 3.
- **Auto test run 15 (2026-12-18 09:03, auto33: flight radius 5.71 m; owner: "yes"; the first try at 08:58 was
  SPOILED, the player fell 616 m through the ground, and was repeated).** Verified (log): the same as run 14, about
  15 attack passes down to 1–5 m at the player, climbs to 20 m, fly state 2 throughout, **no hover**, no graph event
  from the AI at all. So the flight radius was not (the only) blocker.
- **Hover start, read again (verified by Claude):** the Hover node's start (vtable 0x144cec188 slot 2, FUN_141d36ee0)
  raises a global hovering count (DAT_1461f2b0c) and calls FUN_141d30880, which goes on only with an exterior
  worldspace and count < 2; its exit (slot 3, FUN_141d36f50) lowers the count again, so a failed start does not leak
  it. The point search FUN_140bc2400 is called at 0x141d30d4b with (worldspace, centre, clearance in xmm2, xmm3,
  two stack floats, out {count +0}); each candidate is checked at 0x141d31006 (FUN_1410f0640, line of sight).
- **S2SFlightDiag v12 (built, staged C:\Modding\work\s2s\S2S FlightDiag v12, not installed):** logs every hover start
  (with the hovering count), every point search (worldspace, centre, clearance, arguments, number of candidates) and
  every candidate check (point, accepted / refused). No "hover: start" lines = the tree never picks hover; a start
  with no search = worldspace / count; 0 candidates = the height data or the frame; all refused = line of sight.
- **Auto test run 16 (2026-12-18 09:13, S2SFlightDiag v12; owner: "Install and run it").** Verified (log): **the AI
  picks hover** - 5 hover starts in 2.5 minutes of combat (09:16:17, :31, :48, 09:17:01, 09:17:48), each with the
  hovering count 0 before, a point search finding 12-14 candidates and all 8 tried candidates accepted (line of
  sight fine); the start leaves the count at 1, so the hover node runs, and ends 12-17 s later. So the weighted
  attack choice does reach hover (owner's question "you're sure the AI SHOULD be picking hover?": yes, now seen),
  and the start, the height data and line of sight are not the blockers. Fly state stayed 2 and no HoverStart event
  reached the graph: the hover never got from "go to the point" to "hover here".
  - **Where the points are:** the search ring is -4 / +4 m around the player (args -4.00 4.00: the combat
    inventory's range min / max, both 0, -/+ the 4 m buffer), so every hover point is within ~4 m horizontally of the
    player, 10-24 m up (z 127-140, player 116.6). Clearance 0.00: the search was given R = 0 (scale x actor +0x3dc),
    not the race's flight radius - unresolved which field that is.
  - **What the dragon did during hover #1 (09:16:17-:31):** it came over the player (horizontal ~6 m) but stayed at
    exactly 42.05 m above him (z 158.7) for 8 s, then flew off. It never descended the 18-30 m to the points. The flat
    height seen since run 12 is what stops the hover (supported hypothesis): the hover's approach path does not move
    the dragon vertically.
  - Next (offline): the hover update FUN_141d319d0 - its arrival test (distance / height to the point) and its give-up
    timer; and why the flight movement keeps the height on this path (dives do change it).
  - Skyrim note: with its breath (range 2000 units = 28.6 m) the combat inventory's range would put Skyrim's hover
    ring about 25-33 m out instead of over the player's head.
- **What turns a started hover into hovering (2026-12-18, Ghidra, agent S report2, 18 runs; scratch agentS/report2.md;
  the call sites below checked by Claude).**
  - **Verified (agent S):** the hover node's update FUN_141d319d0 has no arrival test of its own: it waits for its
    combat path (state at *(*node)+0x14: 1..4 running, 6 failed, else arrived), then runs a hover timer
    rand(fCombatHoverTimeMin, lerp(Min, Max, CSFL hover time)) = exactly 10 s for us (CSFL hover time 0), then
    queues a take-off (FUN_1419459e0): the "flew off" seen. Fly state 3 comes only from HoverStart FUN_141946c80,
    whose one caller is the actor's path-complete handler FUN_14194fd30 (call at 0x14194fe2c, checked), and only
    for a finished PathingRequestFlyHover. HoverStart performs ActionHoverStart (our HoverStart / HoverStartSafe
    IDLEs under S2S_Dragon_HoverStartRootDragon, parent 0003B4E5, graph Creature_Flying.agx) and sets fly state 3
    itself only if that fails.
  - **Verified (agent S; call at 0x140eb4dfe checked):** the hover path is built by PathBuilderFlyHoverPath
    FUN_140eac9a0, which lists the clips of ActionHoverStart's IDLEs for the actor (conditions, clip, root motion)
    and builds one fly path per clip to "hover point minus the clip's root motion"; **no clip -> no path (returns
    0)**. Supported hypothesis: our IDLEs give it no clip (their event leads into a translated state machine, not a
    clip, or the graph path no longer matches), so no hover path is ever built or completed and HoverStart never
    runs.
  - Unresolved: why the node then counted the path as arrived (it ran its 10 s timer), and why the dragon kept 42 m.
  - **S2SFlightDiag v13 (built, staged C:\Modding\work\s2s\S2S FlightDiag v13, not installed):** adds the hover
    node's combat-path state changes, the hover path builder's result (built / NO PATH) and every HoverStart call
    with the fly state before and after.
- **Auto test run 17 (2026-12-18 09:38, S2SFlightDiag v13; owner: "Install and run it").** Verified (log): 9 hover
  starts; **the hover path builder FUN_140eac9a0 returned 0 ("NO PATH") every time**, the hover's combat path went
  state 1 -> 6 (failed) within 8 ms, so the hover node failed at once and the attack selector picked another child
  (the dive passes). HoverStart was never called; fly state 2 throughout. So the builder's missing clip is the
  blocker (agent S's prime suspect, now verified). Correction: the 12–17 s between hover starts in run 16 are the
  orbit / dive phases, not a 10 s hover timer (the hover node never got that far).
  - The IDLEs' graph (DNAM Creature_Flying.agx) matches the race's SGNM, so it is the step from IDLE (event HoverStart
    / HoverStartSafe) to a clip with root motion that finds nothing in our translated graph (unresolved how the game
    resolves it: FUN_14062d840 / FUN_14062e860).

## Skyrim yardstick: tracing the vanilla dragon in Skyrim (2026-12-18)

Owner: "maybe we need to go in and trace a skyrims dragon behavior in game so you can compare, because im not sure you
fully know how a skryim dragon acts". Until now the expected behaviour above came from Skyrim's data files (combat
style, graph, scripts) plus general knowledge, never from a measured Skyrim run - which is how the in-flight swoops
(item 13) were counted as progress. Built, not yet run:

- **S2SDragonTrace** (native/skyrim/dragontrace, SKSE, CommonLibSSE-NG 3.7.0 from xmake-repo, Address Library;
  Skyrim SE 1.6.1170 here). Once a second, every flying-race actor in high process: position, distance from / height
  over the player in metres (units / 70, as S2SProbe), speed, fly state 0-6, combat and target, health. Every
  animation event its graph sends (BSAnimationGraphEvent sink) and every event sent to its graph (hook on
  Character's IAnimationGraphManagerHolder::NotifyAnimationGraph, vtable 3 slot 1), with accepted / refused; runs of
  one event fold into a count. Log: Documents\My Games\Skyrim Special Edition\SKSE\S2SDragonTrace.log.
- **Automatic run** (scripts/game/auto_test_skyrim.ps1, no keystrokes): the plugin reads S2SDragonTrace_auto.ini;
  at the main menu it runs `cow Tamriel 4 -2` (the Whiterun plain: the cell of the Starfield test spot), and after
  that loading screen `tgm` and `player.placeatme 0001CA03 1 1750 0` (EncDragon01Fire, csDragon, lands). The script
  starts Skyrim through MO2 (SKSE shortcut, profile "S2S Dragon Trace"), watches 240 s, closes what it started, and
  writes summary.txt: fly-state runs with distance / height ranges, seconds per state, event counts.
- **Clean profile needed:** the "No Mods" profile has 67 mods on (Dragon Riding Overhaul, Pandora, MCO, OAR, TK
  Dodge ...), several of which can change a dragon. The yardstick run uses a profile with only SKSE FILES, Address
  Library, Crash Logger and S2S Dragon Trace (installed in MO2 from C:\Modding\work\s2s\S2S Dragon Trace.zip).
- Unproven until it runs: that CommonLibSSE-NG 3.7.0's member offsets (actor runtime data, fly state) hold on
  1.6.1170, and that `cow` works from the main menu.
- **Skyrim runs 1-2 (2026-12-18 10:08 / 10:14), no dragon yet.** The profile "S2S Dragon Trace" (owner) has only the
  S2S Dragon Trace mod on; Address Library's 1.6.1170 file and Crash Logger were copied into that mod, so it needs
  nothing else. Run 1: the plugin loaded, but CommonLibSSE-NG 3.7.0's `log_directory()` gives `My Games\Skyrim.INI`
  on 1.6.1170 (a folder dozens of the owner's other plugins also log into), so the auto-test ini was never found and
  the game sat at the main menu. Fixed: the plugin builds the path from the Documents folder. Run 2: crashed at the
  main menu running `cow` - Crash Logger: SkyrimSE.exe 69036+0x53 `call [rdi+0x10]`, called from NG's
  `RE::Script::CompileAndRun` (verified from the call stack). v3 (staged in C:\Modding\work\s2s\S2S Dragon Trace v3,
  not installed) uses no console commands: the `go` command becomes the game's own sStartingConsoleCommand (set in
  memory at kInputLoaded; no ini file changed), and after that loading screen the plugin sets the player's health to
  100000 and places the dragon natively (PlaceObjectAtMe + SetPosition, 1750 units ahead).
- **Skyrim run 3 (10:18, v3): still no dragon.** The plugin found sStartingConsoleCommand and set it in memory at
  kInputLoaded (10:18:42, the main menu opened at 10:18:46), but the game never ran it and sat at the main menu for
  5 minutes. So the game takes the starting command before SKSE's kInputLoaded, or copies it (unresolved). Next: the
  documented way, `sStartingConsoleCommand=cow Tamriel 4 -2` under [General] in the test profile's own
  skyrimcustom.ini (the profile has LocalSettings=true and an empty skyrimcustom.ini), which needs the owner's OK.
  (The runner copied run 2's crash log into this run's folder; it now only takes crash logs newer than the game it
  started.)
- **Skyrim run 4 (10:27): sStartingConsoleCommand in the test profile's skyrimcustom.ini (owner: "Yes, add it and
  run") was not taken either** - the main menu stayed up 5 minutes. Removed again (the profile's skyrimcustom.ini is
  back to empty). **Cause of run 2's crash (verified in the Address Library file):** NG 3.7.0 calls the game's script
  compiler by ID 21890, which is not in versionlib-1-6-1170-0.bin (21891 = 0x33d880, 441582 = 0x33d6a0); from 1.6.1130
  the compiler is ID 441582, as ConsoleUtilSSE NG calls it. v4 (staged in C:\Modding\work\s2s\S2S Dragon Trace v4)
  calls 441582 itself and goes back to running `cow Tamriel 4 -2` 3 s after the main menu opens; the spawn stays
  native.
- **Skyrim run 5 (10:35, v4): the automatic setup works end to end, but the world was paused.** `cow Tamriel 4 -2` ran
  from the main menu (the 441582 compiler, no crash), the loading screen closed 3.9 s later, and 8 s after that the
  plugin set the player's health and placed EncDragon01Fire (FF000804, DragonRace) 24.9 m ahead. For 242 s it stayed
  exactly there on the ground: fly 0, combat 0, no target, speed 0, and not one animation event in either direction.
  Supported hypothesis: Skyrim stops the game world while its window is not in front (bAlwaysActive is not set in
  the test profile's skyrimprefs.ini, so it is 0), and the test window starts behind the app - the loader's task
  queue and the menus still ran, AI and animation did not. Next: `bAlwaysActive=1` under [General] in the test
  profile's skyrimprefs.ini (needs the owner's OK).

### Measured: Skyrim's own dragon (run 6, 2026-12-18 10:41, tests\2026-12-18_1041_skyrim_dragon01f) - verified, one run

Vanilla Skyrim SE 1.6.1170, test profile (bAlwaysActive=1 added to its skyrimprefs.ini with the owner's OK; only
the S2S Dragon Trace mod on), EncDragon01Fire placed 25 m ahead of the player on the plain outside Whiterun (cell
4, -2). Two Whiterun guards (ACHR 00078781 / 00078782, base GuardWhiterunImperialExterior 001000EC) joined in; the
dragon split its attention between them and the player, and they killed it at t 93 s, so this is one 93-second
fight. Times are from the spawn.

| t (s) | What Skyrim's dragon did | Distance from player / height above player |
|---|---|---|
| 0-8 | stood on the ground (not in combat) | 25 m / 0 |
| 7.9 | AI: `TakeOff_Vertical` -> FlightTakeOff; combat from 9.7 | |
| 11 | climbing, `roarStart` in the air | 44 m / 36 m |
| 12-17 | cruised away, 24-35 m/s, flapping | out to 128 m / 51 -> 13 m |
| 17.2 | AI: `HoverStart` -> FlightHovering, flew back in while hovering | 129 -> 87 m / 10 m |
| 20.8-24.4 | **fire breath while hovering** (shoutStart, shoutRelease, Voice_SpellFire_Event) at a guard | 87 m / 10 m |
| 24.4-26 | AI: `HoverStop` -> HoverToCruise, roar | |
| 27-29 | **pass by** (DragonPassByEffect) | closest 22 m / 21 m |
| 30.8 | AI: `HoverStartSafe`, hover, breath at a guard 34.6-38.2, `HoverStop` 38.3 | 65 -> 55 m / 37 -> 15 m |
| 40-45 | pass by, cruise | 37-76 m / 11-25 m |
| 45.1 | AI: `FlyStopHasty` -> FlightLanding, **landed at 46.5** | 29 -> 9.5 m / 15 -> -2 m |
| 48.9-52.6 | on the ground: weaponDraw, **breath on the ground** at the player | 7.8 m |
| 53.2 | AI: **`attackStartBite`** (HitFrame 54.8) - on the ground | 7.8 m |
| 56.9 | AI: `TakeOff_Vertical`, breath while climbing (60.0) | 8 -> 45 m / up to 33 m |
| 62-65 | pass by, cruise, roar | 35-68 m / 25-28 m |
| 66.3-77.2 | AI: `HoverStart`, hover 11 s, breath at a guard 69.8-73.3, `injureStart` 75.1 | 67 -> 30 m / 21 m |
| 78.7-81 | HoverToCruise, roar, pass by | 38-51 m / 19-22 m |
| 81.3 | AI: **`FlyStopInjured`** at 26 % health -> crash landing (FlightForcefulLandStart) | 38 -> 9.7 m |
| 86.2, 90.0 | AI: `attackStartBite` twice, on the ground | 7.4-7.8 m |
| 93.0 | AI: `deathStart`, ragdoll | |

What this settles about Skyrim's dragon (compare items 1-13 above):
- **It never bit in the air.** All 3 bites (`attackStartBite`) came after landing, at 7.4-7.8 m. In flight it never
  came closer than 19.6 m (cruise) / 29.8 m (hover) to the player; its flying passes go over at 20-30 m height.
- **Breath is its flying attack**: 5 breaths, 3 of them while hovering (30-87 m away, 10-21 m up), one while climbing
  after take-off, one on the ground. Each: shoutStart -> shoutRelease ~0.8 s later -> Voice_SpellFire_Event, about
  3.5 s, then shoutStop.
- **Hover**: 3 hovers in 93 s (AI `HoverStart` / `HoverStartSafe`), 7-11 s each, entered from cruise at 65-130 m and
  closed in to 30-87 m while hovering, height 10-21 m; ended by AI `HoverStop` -> graph HoverToCruise.
- **Landing**: twice - once by choice (`FlyStopHasty`, t 45, landed 9.5 m from the player, stayed ~11 s: breath +
  bite, then `TakeOff_Vertical`) and once forced at 26 % health (`FlyStopInjured`, crash landing, fought on the ground
  until death).
- **Cruise**: 23-39 m/s, out to 128 m and back; heights 10-51 m above the player.
- Events the AI sends to the graph (all accepted): TakeOff_Vertical, HoverStart, HoverStartSafe, HoverStop,
  FlyStopHasty, FlyStopInjured, shoutStart / shoutRelease / shoutStop, roarStart (refused 317 times while busy,
  accepted 5), attackStartBite, moveStart / moveStop, Equip, IdleBase, deathStart. The graph's own flight events:
  FlightTakeOff, FlightCruising, FlightHovering, HoverIdle, HoverToCruise, FlightLanding, BeginLand, FlightLanded,
  FlightLandEnd, FlightForcefulLandStart, Flap / Glide / Feather and the FlapThrust / AllowFlapExit markers.

Against ours in Starfield (runs 14-17): ours circles at 45-64 m, swoops to 1-5 m over and over, never hovers, never
breathes, never lands. Skyrim's dragon's pattern is: take off, cruise out, hover at range and breathe, pass over high,
land near the player to breathe and bite, take off again - and crash-land when badly hurt.
Next yardstick runs: a spot away from the Whiterun guards (or the guards set to ignore), so one run shows a long
fight against the player alone.
- **Skyrim run 7 (10:49, v5, other actors within 300 m disabled): the dragon never fought.** 15 actors were
  disabled (5 Whiterun guards, Jervar, Bjorlam, Skulvar Sable-Hilt, Severio Pelagia, Nimriel, a bandit, wolf, fox,
  2 horses). Alone with the player, EncDragon01Fire (AIDT aggression 1 = attacks enemies only, factions 00000013 and
  00032D9C) stood still for 303 s: combat 0, no events. So in run 6 the guards started the fight, not the dragon.
- **Skyrim run 8 (10:56, v6, same plus `startcombat player` on the dragon 2 s after the spawn): mostly no fight.**
  Combat 1 from t 2.9 s but **no target for 246 s**, standing still. At t 248 it got the player as target: Equip,
  `Takeoff` (not TakeOff_Vertical), climbed to 29 m, cruised out to 103 m at 22-33 m/s, came back, `FlyStopHasty`
  landed 6.5 m from the player at t 260, breathed and bit once. The log stops at t 267 (11:01:20), 34 s before the
  runner closed the game, with no crash log - unresolved (a hang, or the logger's tick stopped). Why the player was
  not a target for 4 minutes is unresolved; a cleaner trigger is to make the dragon very aggressive (aggression 2,
  attacks anything it sees) instead of forcing combat.

### Measured: Skyrim's own dragon, 10 minutes alone with the player (run 9, 2026-12-18 11:05) - verified, one run

tests\2026-12-18_1105_skyrim_dragon03_aggro. Same spot, the 15 other actors within 300 m disabled, the dragon's
Aggression set to 2 (very aggressive) so it starts the fight itself, player health 100000, the player never attacks.
**The first 61 s are a pause, not behaviour:** the Survival Mode question (ccQDRSSE001-SurvivalMode, a Creation Club
plugin in the game's own Data, loaded in every profile) opens on every new game and stops the world until it is
answered; the owner clicked No at about t 61. That box also explains runs 5, 7 and 8 (standing still, combat with
no target for 246 s). The logger only watched the main and loading menus, so it did not see it - it should answer
the box itself (to do).

From t 62 to 602 (540 s of fight), the AI sent the graph (all accepted): TakeOff_Vertical 13, FlyStopHasty 15,
HoverStart 8 + HoverStartSafe 2, HoverStopVertical 10, shoutStart 28 / shoutRelease 19 / shoutStop 19,
attackStartBite 32, roarStart 19 (accepted), moveStart / moveStop 6, Takeoff 2.

| | Skyrim's dragon, measured |
|---|---|
| Bites | **32, every one on the ground** (fly 0), 6.5-9.0 m from the player. None in the air. |
| Breath | 19: **9 while hovering**, 22-30 m from the player and 8-21 m above; **10 on the ground**, 7-9 m away. None while cruising. |
| Hover | 10, about 10-12 s each, every 20-120 s; entered from cruise 42-75 m out, closes to 22-30 m, ends with HoverStopVertical. |
| Landing | 15, all `FlyStopHasty`, started 38-47 m out and 22-28 m up; it lands 7-9 m from the player. |
| On the ground | 10-18 s each time: breath and 1-4 bites (one every ~3.8 s), then `TakeOff_Vertical`. |
| Cruise | median 30 m/s, max 43 m/s; 18-75 m from the player, 11-53 m up. |
| Closest in the air | 18.5 m (cruise or hover). |
| Rhythm | take off -> cruise ~6 s -> sometimes hover ~10 s with one breath -> land by the player -> breath and bites -> take off; about one landing every 25-45 s, one hover every 20-120 s. |

Our converted dragon in Starfield (runs 14-17) against this: no hover, no breath, no landing, no take-off from the
ground after the spawn; it circles 45-64 m out and swoops to 1-5 m. Items 2-5 and 13 of the checklist are now
measured targets, not readings of the data files. The AI-to-graph events above are the exact ones Starfield's AI has
to send our converted graph (HoverStart / HoverStartSafe / HoverStopVertical / FlyStopHasty / TakeOff_Vertical /
shoutStart / shoutRelease / shoutStop / attackStartBite).

### Hover: the missing AnimEventInfo record (2026-12-18, offline; agent trace report3, key lines checked by me)

- **How the flight AI finds a hover clip (verified, decompiled 1.15.216):** PathBuilderFlyHoverPath (FUN_140eac9a0)
  collects the IDLEs under ActionHoverStart that pass their conditions (FUN_14062d840), turns each into a clip
  (FUN_14062e860) and plans the approach from that clip's movement; with no clip it returns 0 ("NO PATH", runs 16-17,
  9 of 9). IDLE -> clip is `FUN_14030bbb0(graph = IDLE DNAM, event = IDLE ENAM)`: a table keyed by graph name, filled
  from every file in `Meshes\AnimTextData\AnimEventInfo\` (the file name is not the key); it returns the matching
  record's first clip name, or 0 when the graph or event has no record (checked at 0x14030bbb0 myself).
- **Why ours fails (supported):** vanilla's table for Creature_Flying.agx (1848208465.txt) lists 32 records (attacks,
  dodges, fire, casts) and **no HoverStart**; our mod shipped no AnimEventInfo. Our HoverStart IDLE (DNAM
  Creature_Flying.agx, ENAM HoverStart) therefore resolves to no clip.
- **Also found (verified):** Starfield's own flyers list no hover, landing or take-off clips at all (FlyerA 3 clips,
  MantaA 4, attacks only) - vanilla flyers apparently never take this path.
- **Fix (general converter rule, animeventinfo.py):** for each event our flight idles send, the first clip of the
  Skyrim state that event switches to (HoverStart / HoverStartSafe / FlyStartHover -> CLIP_Hover_Enter_Default,
  every FlyStop* -> CLIP_Land_Default_Approach (the land machine's start state; Skyrim picks the variant by
  variables), HoverStop -> CLIP_Hover_Exit_Default, HoverStopVertical -> CLIP_Hover_Exit_Vertical, TakeOff /
  TakeOff_Vertical -> CLIP_TakeOff_Default_Ground), added as records to a copy of the graph's shipped file under its
  own name (22 added, the 32 vanilla ones kept). All 22 clips are tags of the dragon's AnimationOffsets set. The
  reader/writer gives all 45 shipped files back byte for byte.
- creatures_auto34 (--reuse auto8 --creature dragon, 58 s): against the installed mod only
  `meshes\animtextdata\animeventinfo\1848208465.txt` is new. Not yet in game.
- **Still open (verified offline):** none of the dragon's 211 clips carries root motion in AnimationOffsets: the
  build keeps flyer clips in place, and clips from Skyrim's graph get empty move keys (animtables.py, `timed`
  branch). Skyrim's DragonProject motion data has it (hover enter 3584 units = 51 m forward over 2 s, landing approach
  29 m forward and 29 m down, vertical take-off 29 m up). The trace says missing motion does not fail the path
  build, so this run tests the lookup alone; the motion is the next step if the hover path then plans a zero-length
  approach.
- **Run 18 (11:38, auto34 = the AnimEventInfo records installed, diagnostic v13): still no hover.** 10 hover attempts in
  2.5 minutes of combat, each finding 7-14 spots, each "hover path builder -> NO PATH (0)", no HoverStart. Nothing
  crashed, not spoiled. So the missing record was not the only gate (or not the gate). The builder returns 0 both when
  it collects no clip and when no spot/clip pair passes its height tolerance and capsule check (trace report3), and
  v13 cannot tell which. Next: log the lookup itself (FUN_14030bbb0's graph / event / result, the clips
  FUN_14062d840 / FUN_14062e860 collect) to see whether a clip is now found; if it is, the zero root motion of
  CLIP_Hover_Enter_Default (Skyrim's moves 51 m forward) is the likely reason no spot passes.
- **Diagnostic v14 (built, staged in `C:\Modding\work\s2s\S2S FlightDiag v14`):** while the hover path builder runs,
  logs each step of the clip lookup: the clip-list call (0x140eacc78 -> FUN_14062f4e0), the IDLE pick (0x14062ef18 ->
  FUN_14062d840: the actor's graph names, how many IDLEs pass, each IDLE's form id, graph and GNAM), IDLE -> clip
  (0x14062ef29 -> FUN_14062e860: IDLEs in / left), the AnimEventInfo lookup (0x14062e8e0 -> FUN_14030bbb0: graph,
  event, result, clip) and the clip data lookup (0x14062ea87 -> FUN_1422b61e0: result). Call sites from Ghidra xrefs;
  each is checked byte for byte at load (WrapCall) and skipped with an error line if it is not that call.
- **v14 closed the game while loading (run 19, 11:47; my error, verified):** FUN_1422b61e0 takes five arguments (the
  fifth a 16-byte value passed by address, decompiled call at 0x14062ea87); v14's wrapper passed four, so the first
  idle whose clip was looked up during loading read a garbage fifth argument. All hooks had installed; S2SCrashLog
  logged nothing. v13 was put back at once (v14 in stale\2026-12-18_flightdiag_v14_crash). **v15** passes five; the
  other four wrappers were checked against their decompiled headers (9, 8, 2, 3 arguments; callers read the low byte
  of each result). Staged in `C:\Modding\work\s2s\S2S FlightDiag v15`.
- **Run 20 (11:52, diagnostic v15; no crash): the hover IDLEs are never picked, the new table is never asked.**
  11 hover attempts, all NO PATH. Each time (verified, log): the actor's graph list holds one entry,
  `Creature_Root.agx` (both strings), and the IDLE pick for ActionHoverStart (0003B4E5) returns 0 with 0 IDLEs, so
  the AnimEventInfo lookup and the clip data lookup never run. Why (decompiled, 0x14062f4e0): the hover builder calls
  the clip list with no subgraph key (param 7 = 0), and FUN_14062bf30 then gives only the race's root graph (NAM6).
  Our IDLEs are filed under `Creature_Flying.agx` (DNAM), so the per-graph IDLE table looked up by "Creature_Root.agx"
  has none. Our race's subgraph entries are byte-identical in shape to FlyerARace's and MantaARace's (NAM6
  Creature_Root, SGNM Creature_Flying flags 01, Furniture flags 07): vanilla flyers get the same root-only list here,
  and none of them has hover clips - Starfield kept Skyrim's hover path but nothing of Bethesda's uses it (supported).
- **So the hover IDLEs (and their AnimEventInfo record) must be filed under the root graph** the builder looks in,
  not the subgraph. Open before building: which clip data the lookup (FUN_1422b61e0) reads for the root graph's
  entry - the root graph's set with which animation folders - since the hover-enter clip has to be found there too.
- **Root-graph fix (auto35, built 2026-12-18, not yet in game).** Trace (agent report4, key points checked by me): the
  clip data lookup is keyed by a 64-bit set id, H(graph) | H(folders)<<32 (verified: our flying set's file name is
  exactly that), so a clip only in the flying set is never found under the root entry. Starfield ships the root set
  2256628916 = H("animtextdata\tables\graphs\creature_root.agx") with no folders (verified: the number is that hash;
  0 clips) and an empty Creature_Root AnimEventInfo, and files 47 creature action IDLEs under Creature_Root.agx (FNAM
  0). New general rule (creature_build / creature_tables): a creature whose flight graph is not its race's root graph
  also gets (1) its flight IDLE trees filed again under the root graph (13 more IDLEs for the dragon, `_Root_`), (2)
  the root graph's AnimEventInfo (vanilla 2256628916.txt copied, 22 records added), (3) the clips those records name
  in the root set's AnimationOffsets (vanilla 2256628916.txt + 6 clips; also under H(root)|H(our folder) in case the
  root entry carries our folders - unresolved which). Plugin diff vs installed: 13 IDLEs added, nothing else. Test:
  test_root_flight_tables. Unresolved: the trace says the per-graph IDLE table is built from IDLEs with FNAM bit 0,
  yet Starfield's own Creature_Root IDLEs have FNAM 0 and work - ours copy theirs.
- **Run 21 (12:21, auto35 + diagnostic v15; no crash): two steps further, stops at the clip data.** 7 hover attempts,
  all NO PATH. Each time (verified, log): the IDLE pick under Creature_Root.agx now finds our 2 IDLEs (17001195
  HoverStart, 17001196 HoverStartSafe), the AnimEventInfo lookup returns CLIP_Hover_Enter_Default for both, then the
  clip data lookup (FUN_1422b61e0) returns 0, though both candidate root sets (2256628916, 14572916692914105524) ship
  the clip. So the set id searched is a third value, or that set is never loaded (report4: sets are preloaded for the
  ids in races' subgraph data; our race has no Creature_Root subgraph record). **v16** logs the u64 set id the lookup
  searches (first 8 bytes of the IDLE-list entry); staged in `C:\Modding\work\s2s\S2S FlightDiag v16`.
- **Run 22 (12:30, diagnostic v16; no crash):** the clip data lookup searches set id **3838532341
  (0x00000000E4CB5AF5)** on every call - neither shipped candidate. High dword 0 (no folders); the low dword is no
  CRC (init 0 or zlib) of the graph paths in any form tried, the dragon folder, the skeleton path or the race EDID,
  and Starfield ships no table of that number. How the root entry's key is made is being traced (task 5).
- **The root table's number (agent report5; verified by hash, code claims supported):** the root graph's clip table is
  named CRC(lower(graph + "\" + the race's animation folder)), high half 0 (FUN_1422adad0; an empty folder gives
  CRC(graph) = Starfield's 2256628916). CRC("animtextdata\tables\graphs\creature_root.agx\actors\s2s\dragon\animations")
  = 3838532341, exactly what run 22 logged. It is loaded on demand for any key not yet loaded (FUN_1406c51b0).
  Starfield ships no such table for FlyerA, MantaA, Terrormorph or Human under their own folders (checked), so no
  vanilla creature gets root clips this way - fits that none hovers. **auto36:** animtables.root_set_id; the root clips
  go to that one table per creature; the two guesses (2256628916, 14572916692914105524) are dropped, so Starfield's
  shared Creature_Root table is no longer touched. Diff vs installed: only the new 3838532341.txt (6 clips).
- **Run 23 (12:45, auto36 table installed; no crash):** the lookup searched 3838532341 and the table now exists, but
  it still returned 0 on all 8 attempts. FUN_1422b61e0 (decompiled): set by number -> clip name in the set -> the
  clip's animation file -> that file's data (db+0x60). Starfield's data (checked): all 1889 clip tables that hold clips
  have an AnimationFileData table of the same number; the 12 without are empty root tables. Ours had none.
  **auto37:** the root table also gets its AnimationFileData (the 6 .af files, all present in the mod). Diff vs
  installed: only that new file. Supported, not proven: the lookup may still fail at loading or the name step.
- **Run 24 (13:05, auto37 file-data table installed; no crash):** unchanged - the clip data lookup for set 3838532341
  returned 0 on all 14 calls (7 attempts). So the missing file-data table was not (or not the only) cause. **v17**
  logs the four steps inside the lookup (FUN_1422b61e0; each a hash-map find whose miss is the map's end value at
  map+0x18): 1 set by number (FUN_1403499f0 at 0x1422b622c), 2 clip name in the set (FUN_140320770 at 0x1422b63c0),
  3 the clip's animation file (FUN_140320ef0 at 0x1422b6408), 4 that file's data (FUN_140320ef0 at 0x1422b64b5);
  only inside our hover build. Staged in `C:\Modding\work\s2s\S2S FlightDiag v17`.
- **Run 25 (13:14, v17; my error):** the game stopped while loading the save - SFSE logged "Failed to handle
  allocation request! Allocate Size: 14 Free Size: 2": 13 wrapped calls no longer fit the 128-byte hook space. No
  dragon. v16 put back at once (v17 in stale\2026-12-18_flightdiag_v17_nospace). **v17b** reserves 1024 bytes,
  nothing else changed; staged in `C:\Modding\work\s2s\S2S FlightDiag v17b`.
- **Run 26 (13:25, v17b; no crash, not spoiled): the lookup fails at step 2.** 18 of 18 calls: step 1 finds the set
  3838532341 (index 959), step 2 (FUN_140320770 at 0x1422b63c0) does not find "CLIP_Hover_Enter_Default" in the set's
  name map, though the file lists it as a tag. So that map is not filled from the tags as we write them (or under
  another key). Being traced (task 6).
- **Clip names (agent report6; key points checked in data):** the clip name map step 2 searches is filled only from
  `Meshes\AnimTextData\ClipGeneratorData\<CRC of graph path>.txt`, keyed by graph, first file per graph wins - never
  from AnimationOffsets. Starfield's root one, 2256628916.txt (Creature_Root.agx), is shipped with 0 entries
  (checked), and we never wrote ClipGeneratorData. Layout (V4: graph, u32 count, per clip name, animation name, f32
  speed + 14 bytes): the new reader (fo4sf/clipgendata) round-trips 19 of the 45 shipped files byte for byte and
  refuses the other 26 (entries with more data, not decoded) instead of guessing. **auto38:** the root graph's file
  copied under its own name with our 6 clip names added (name = animation name, speed 1.0). Diff vs installed: only
  that new file. It overrides Starfield's empty root list for every Creature_Root creature (adds names, removes none).
- **Run 27 (13:47, auto38 ClipGeneratorData installed; no crash, not spoiled): FIRST HOVER IN STARFIELD.** The
  clip lookup passed all four steps (set, name, file, file data) on 4 of 4 calls; the hover path was built (2), the
  path completed and the game sent HoverStart (accepted). The dragon slowed from 10 m/s to a stop, its graph went
  ST_Hover_Enter_Default -> ST_Hover_Idle_Default (9 s, FlightHovering events), the game sent HoverStop, the graph
  went ST_Hover_Exit_Default and back into Skyrim's flap / glide / feather cruise - no freeze. Differences from
  Skyrim (run 9): it hovered directly over the player at 42 m up (Skyrim: 22-30 m away, 8-21 m up - our hover spot
  follows the missing ranged attack); one hover in 3 minutes (Skyrim: about every 50 s); no breath yet.
- **Breath, Skyrim's sequence (run 9 trace, verified, 8 full breaths alike):** AI -> graph `shoutStart` (graph:
  BeginCastVoice, inhale) -> `shoutRelease` +0.9 s (exhale) -> graph `Voice_SpellFire_Event` +0.3 s (the flame
  starts) -> `shoutStop` +2.4 s (the concentration spell's 2.4 s). Our converted DragonBehavior has all the breath
  states on those events (BHR_Hover_Shout, BHR_Flight_Shout, BHR_Shout, perch / trap shouts: Shout_Inhale /
  Shout_Exhale, shoutRelease). Starfield's ranged attack instead asks for `FireSingleStart_Mouth1` (vanilla), which
  the converted graph does not use; the dragon carries the flamethrower (WEAP 000297F6 / AMMO 000297F4), CSGD weights
  ranged-only (0 0 10 0 0 0, checked in auto38), and in run 27 the AI sent no fire event at all (3 min). Being traced
  (task 7): what the flight AI runs to attack from the air and what gates it.
- **Why the AI never fires (agent report7, key points checked):** the flight tree (hover, orbit, dive bomb, flying
  attack) only moves the dragon; shots come from the combat tree's separate Action branch (verified, FUN_1410eb3d0):
  equipment selector -> Ranged -> Gun -> CombatBehaviorGunFire, which performs the fire action (default object 0x10 /
  0x12, supported: ActionFireSingle / FireAuto). The trace's first suspect (no fire IDLE under the root graph) is
  ruled out in data: Starfield.esm files ActionFireSingle -> Creature_FireSingleRoot -> Creature_FireSingleMouth1
  (ENAM FireSingleStart_Mouth1, one condition, function 747) under Creature_Root.agx, and root-graph actions do reach
  our dragon (IdleTaunt in run 27). GunFire's init (FUN_1410907a0, decompiled) stops silently at the first failing
  gate: ready (drawn, refire delay), ammo, target / timing, aim, aim on target, perform the action. The hover ring is
  the current combat item's range +-4 (supported: ~0 when the flamethrower is not the active item - fits hovering
  straight overhead). **v18** counts each gate (reached / passed); staged in `C:\Modding\work\s2s\S2S FlightDiag v18`.
- **Run 28 (14:07, v18; no crash, not spoiled): the fire step never runs.** 3 min of combat, 2 hovers (HoverStart /
  HoverStop accepted twice), IdleTaunt once; the gun fire gates were reached 0 times, no weaponDraw. So no gate
  blocks a shot: the AI never picks the ranged weapon (equipment selector -> Ranged -> Gun never chosen), which also
  fits the hover ring ~0 (straight overhead).
- **How Starfield gives creatures ranged attacks (data, verified):** no NPC carries CreatureRangedAttack_Mouth1_Fire;
  only OMOD 000297F8 mod_CCT_Attack_Spitter_Fire names it - DATA: attach point ap_CCT_Attack_1, add perk
  CCT_Scan_Attack_Spitter_Base_Perk, NINV AmmoCreatureFire, NINV the weapon - applied through planet creatures'
  object templates (OBTS, e.g. PCM_Bardeen_Bardeen-III_Predator02; 243 ranged attack OMODs). None of them goes on a
  flyer (FlyerA / Manta / Floater races: 0): Bethesda shipped no flying creature with a ranged attack. Unresolved:
  whether the Action tree's ranged branch runs at all while the flight movement tree is active, and whether the
  dragon's combat inventory holds the weapon (it never draws).
- **Why the AI never picks the flamethrower (agent report8, draw step decompiled and checked by Claude):** the combat
  tree runs Movement (flight) and Action side by side with no flight guard (verified); the Action tree's equip node
  (FUN_141c88210) asks the actor to draw (vfunc +0x9b0, arg 1) and goes on to the Gun / GunFire branch only once the
  weapon state (actor +0xfc & 7) is above 2 and FUN_14195ce80 passes (verified). **Runs 27 and 28 logged +0xfc = 0x2080
  every second (verified): weapon state 0, never even "want to draw".** Unresolved: whether the equip node runs and
  requests the draw (refused), or never runs (no combat item for the race's slots; slot list source unresolved).
  **v19** counts equip node runs, the dragon's draw requests (+0xfc before / after) and the drawn check; staged in
  `C:\Modding\work\s2s\S2S FlightDiag v19`.
- **Run 29 (14:21, v19; no crash, not spoiled; verified):** in 3 min (combat 1 for 284 probe readings, 2 for 72; two
  hovers, three taunts) the combat equip node ran **0 times** for any actor and the dragon's draw vfunc was never
  called; +0xfc stayed 0x2080. So the Action tree never starts an equip thread for the dragon: not a refused draw.
  Leading hypothesis (supported): the dragon's combat inventory has no equip slot that holds the flamethrower (threads
  = CombatInventory +0x98). Being traced (task 9): the actor -> combat inventory path, where the slot list comes from.
- **Equip slots compared (verified, auto38 vs Starfield.esm):** S2S_DragonRace has FlyerA's five slots (CreatureBase /
  Claw / Head / Mouth @ C_Spine3, CreatureTail @ C_Tail) plus CreatureRangedMouth1 @ NPC Head MagicNode [Hmag];
  QuadrupedARace has CreatureRangedMouth1 / 2 @ C_Spine5 and CreatureRangedTail @ C_Tail1. So the ranged slot is
  there; and since the equip node ran for no slot at all (not even the melee ones), the whole Action branch seems
  not to start for the dragon (unresolved why; task 9).
- **Where the AI's weapon list comes from (agent report9; slot fill FUN_140b601a0 decompiled and checked by Claude):**
  the equip node runs only for a combat-inventory slot that holds an item; slots are copied once, when combat starts,
  from the race the actor resolves to (vfunc +0x580): entries at race +0x5a8, count +0x5a0, 0x10 bytes each (verified;
  that this is the QNAM list is supported). A weapon becomes an item only if (verified per report9, not re-checked):
  the race's weapon-type mask (race +0x5b0) has its type bit (or it is the equipped weapon), its slot passes the slot
  test, and a ranged weapon with ammo has that ammo carried. **v20** logs every 5 s: the race's slots and weapon-type
  mask, the combat inventory's slots, usable masks and items (type, slot mask); reads are checked against committed
  memory. Staged in `C:\Modding\work\s2s\S2S FlightDiag v20`.
- **Run 30 (14:39, v20; no crash, not spoiled; verified): the dragon's weapon list is fine.** In combat its inventory
  holds 6 slots (29EAEC 29EAEB 56CBF 56CC0 2D01C9 1F680A, the race's six), usable mask FFFF, race weapon-type mask
  FFFFFFFF, and two items: the flamethrower 000297F6 (type 2, slot mask 0x20 = 1F680A) and the race's unarmed
  001E4235 (type 1, slot mask 1). Still 0 equip node runs, 0 draw requests. So the data the trace pointed at is
  right; the stop is inside the AI's Action branch before the equip node (unresolved: the per-slot pick list at
  inventory +0x120, or the Action resource never granted).
- **Plugin-driven breath (2026-12-18, owner: "Plugin-driven breath"; offline, not run in game yet).**
  * Converter (`fo4sf.skyrim_breath`, general rule): the race's NPCs' most common concentration shout with a
    projectile -> stream = SPIT cast duration, range = PROJ range / 70, recovery = SHOU recovery; for DragonRace
    DragonFireBreathShout01 / VoiceDragonFire01: 2.4 s, 28.57 m, 5 s (verified, read from Skyrim.esm). Engine timings
    no record holds, measured in run 9: release 0.9 s after the inhale, a hover breath 3.1 s into every hover, a
    ground breath >= 5.3 s after landing and 16.5 s after the last. Written as `breath ...` lines into the race's
    S2SBehavior program (only when the translated graph has shoutStart / shoutRelease).
  * S2SBehavior: `BreathRun` sends shoutStart -> shoutRelease -> shoutStop on those rules (combat, a target; no range
    check in a hover, whose wrong distance is a separate fault); from the exhale clip's Voice_SpellFire_Event (present
    in our converted exhale clips, verified) it fires the breath weapon every 0.3 s for the stream. Native test on a
    scripted fight: hover breath at 23.1 / 24.0 / 26.7 s, ground breaths 45.3 and 61.8 s, 24 flame shots.
  * The flame call (agent report10, checked by Claude): what Papyrus Weapon.Fire does - FUN_1418bdca0(*0x145e71728,
    {weapon, null}, source, default equip index *0x145e810c4, ammo) from its call site 0x1420c92b0 (checked at load);
    the engine picks the start point and aims at the combat target (supported); no drawn weapon needed (supported).
    Start point unresolved (maybe not the mouth); a launch preset with our own position and angles is the next step if
    it comes out wrong. Staged in `C:\Modding\work\s2s\S2S Breath v1` (S2SBehavior.dll + S2S_DragonRace.txt).
- **Run 31 (15:05, breath v1; no crash, not spoiled): no breath, a converter bug (verified).** The program file ends
  with `end` and S2SBehavior's parser stops reading there; the breath lines came after it, so the plugin never saw
  them (offline: the installed file parsed as `breath off`). Fixed: `skyrim_breath.into_program` writes them before
  `end` (test); auto40 differs from auto39 only in S2S_DragonRace.txt, which now parses as `breath on` (native test
  prints the parsed breath). Restaged in `C:\Modding\work\s2s\S2S Breath v1`.
- **Run 32 (15:38, breath v1 fixed data; spoiled by a 52 m player fall, logs still read): the breath decision ran, the
  graph refused it (verified).** S2SBehavior sent shoutStart / shoutRelease / shoutStop in 4 hovers, each 3.1 s into
  the hover while the graph was in hover idle (probe: S2SSt47 at 15:41:02, shoutStart 15:41:05.8); all 12 refused, so
  no flame was fired (0 shots). Cause (verified on Skyrim's data): shoutStart lives in BHR_Hover_Idle_Neck, the neck
  layer of BLD_Hover. Skyrim's BLD_Hover is a non-parametric blender (flags i16 @90 = 0; body machine and neck machine
  both weight 1, each with bone weights); BLD_Hover_Enter_Default is parametric (flags 49). The translator made every
  blender a one-input-at-a-time blend (Standard, Param 1 / 0), so the neck machine never ran.
  Fix (general rule): a blender without FLAG_PARAMETRIC_BLEND (16) becomes Starfield's Layer blend (28 shipped, e.g.
  1stperson_gun), each input at its child's weight. The dragon has 5, all body + neck: hover, flight cruise, ground
  idle, ground combat, furniture trap. Unresolved: Starfield's graphs have no bone-mask setting (survey of 347 vanilla
  graphs), so a layer covers the whole body; the neck idle states play the body's own subgraph except in cruise,
  whose neck idle is an empty node (vanilla uses an empty `None` tag as a do-nothing input in chargen's merge; supported,
  not checked in game). auto41 differs from auto40 in those 4 graphs; staged in `C:\Modding\work\s2s\S2S Layers v1`.
- **Run 33 (18:46, auto41 layer graphs installed, owner: "Yes"; no crash, not spoiled): the breath works end to end in
  the graph (verified, one run).** 3 hovers (18:48:42, 18:49:30, 18:49:58), 3 breaths: each shoutStart, shoutRelease
  and shoutStop accepted; the graph went BHR_Hover_Idle_Neck -> ST_Hover_Shout_Inhale_Firebreath ->
  ST_Hover_Shout_Exhale_Firebreath (S2SSt50, S2SSt53) and back to the neck idle (S2SSt47); the exhale clip sent
  Voice_SpellFire_Event and the plugin fired the flamethrower 24 times (8 per breath, 0 failed). Flight with the
  cruise neck layer stayed normal in the log (Flap / Glide accepted, speed 680-800, ST_Flight_Default_Glide +
  Flight_Default_Cruise_Neck_Idle); not seen on screen. Unresolved: whether the flame is visible, where it starts, and
  whether it reaches the player - the dragon breathed from 37 m straight overhead (probe: dist 37.6, up 37.4), beyond
  Skyrim's 28.6 m breath range. Next: the hover position (Skyrim: 22-30 m away, 8-21 m up, facing the target).
- **Hover position: Skyrim measured, Starfield traced (2026-12-18, owner: "Yes").**
  - **Skyrim (run 9 trace, 10 hovers, verified):** the dragon stops exactly 21.1 m from the player horizontally in
    every hover (7.9 - 20.9 m up; 3D 22.5 - 29.7 m). It arrives at ~20 m/s and slides ~50 m while braking (the
    hover-enter clip's own root motion: mtfeatherstop 3584 units = 51 m forward in 2 s, animationdatasinglefile), and
    climbs away to 30 - 40 m after HoverStopVertical.
  - **Ours (run 33, verified):** hover points within 2 - 4 m of the player horizontally, 10 - 16 m up; the dragon
    hovered at 37 m. It never went below 37 m after take-off (357 of 386 probe samples at 37 m, the rest climbing).
  - **Ring (agent T, Ghidra; loads checked by Claude, r19):** hover init FUN_141d30880 reads the CombatInventory
    (CombatController+0xa8) +0x164 / +0x168 and fCombatHoverOptimalRangeBufferDistance (4): min = +0x164 - 4 at
    0x141d30b1a, max = +0x168 + 4 at 0x141d30b1e; both 0 for the dragon (no combat item chosen). The point search
    FUN_140bc2400 (calls at 0x141d30d4b and the strafe re-search 0x141d31fbe; XMM3 min, 5th argument max) keeps MHDT
    samples whose horizontal distance to the target is in [min, max]; point z = max(rand(tz + fCombatHoverHeightMin,
    tz + Max), sample z) = 0 - 24 m up.
  - **Height hold (agent T, supported; the log values checked by Claude):** the flight AI asks the dragon down (path
    goals 121 - 131 m, output velocity z -70 to -113 m/s in hovers) but the actor stays at z 153.93. The hold began
    with controller flag cc+0x320 bit 0x40000 (18:48:13); from 18:48:22 bit 0x100 (supported) too, with a changing
    contact normal. No setting holds a cruise or minimum altitude (all 10,297 registered settings checked).
  - Not a cause: the converter zeroes flyer clips' travel on purpose (root_motion in_place; the glide carried the
    body 29 m ahead), so the 51 m braking slide is missing - to revisit once the hover spot is right.
  - **S2SFlightDiag v21 (built, staged C:\Modding\work\s2s\S2S FlightDiag v21, not installed):** both point searches
    get Skyrim's ring 21.1 +- 1 m; per second it logs the dragon's Floating steps (z moved up / down, output velocity
    z before / after the step, the flags, supported frames); EXPERIMENT from 60 s after the first flight: bits 0x100
    and 0x40000 are cleared before each of its steps (agent T's candidate fix), so one run shows the hold before and
    after.
- **Run 34 (19:49, S2SFlightDiag v21; owner: "Yes"; no crash, not spoiled).**
  - **Ring (verified):** both point searches used 20.1 - 22.1 m and found 48 - 50 candidates (12 with the old ±4 m);
    3 hovers built their paths and started (HoverStart). The hovering dragon was now 11 - 20 m out horizontally
    (probe), but still ~41 m up.
  - **Height (verified):** z stayed at 157.51 to the hundredth from 19:52:07 to the end, while x / y moved freely
    (hundreds of metres). The lock began in the very second bit 0x40000 first appeared (the climb at ~7 m/s stopped
    mid-second, z moved in 77 of 120 frames); before it, every step moved z. From then on, 0 frames moved z although
    the output velocity z ranged -125 to +50 m/s. Bit 0x100 (supported) came and went (0 - 121 frames a second) and
    is not what locks it.
  - **Experiment (verified):** clearing 0x100 / 0x40000 before each Floating step (from 19:53:00, 120 a second) changed
    nothing: the bit was set again before the next step, and z still never moved. So the step is not where the lock
    acts, or the bit is set again between the clear and the move.
  - Not the converted graph's events: nothing unusual reached the graph at the lock (Flap / Glide only).
  - **S2SFlightDiag v22 (built, staged C:\Modding\work\s2s\S2S FlightDiag v22, not installed):** for the flyer, every
    hooked per-frame function (Floating step, actor move, controller update, animation update, transform delta) reads
    bit 0x40000 before and after the original and counts sets / clears and frames where z changed; from 60 s the hold
    bits are also cleared right before the actor's move. One run names the function that sets it.
- **Run 35 (20:07, S2SFlightDiag v22; owner: "Yes"): the game closed 5 s after the spawn - my diagnostic's fault.**
  The last log line came at the first logging tick (when the hooks went live); no crash record. Cause (supported):
  the hooks pass the first four arguments through as integers, which keeps a float argument (xmm0-xmm3) only if
  nothing touches the float registers before the original is called; v22 read the position as a float before calling
  the animation update / actor move / graph update originals, which probably take a float frame time. v21 was put
  back at once (the crashed build in stale\2026-12-18_flightdiag_v22_crashed).
  **v22b (built, staged C:\Modding\work\s2s\S2S FlightDiag v22b, not installed):** those hooks call the original first
  again, untouched; the bit watch and the clearing run only around the Floating step and the transform-delta event
  (pointer arguments only; the move and the step run inside it), reading only integer bits before the original.
- **Run 36 (20:29, v22b; spoiled: a loading screen at 11 s, the player fell 616 m) and its repeat run 37 (20:34, v22b;
  not spoiled, no crash; owner: "Yes").** Verified (logs):
  - **Bit 0x40000 is not the cause.** In run 37 it was never set, yet the height still locked for stretches of 3 - 60 s
    (z unchanged to the hundredth while x / y moved; e.g. 130.95 from 20:37:48 to 20:38:06), and in run 36 it was set
    and the climb stopped the same second, as in run 34. Clearing it before the transform-delta event (38 - 120 a
    second from 20:37:13) changed nothing.
  - **Neither the transform-delta event (which runs the actor's move and the Floating step) nor the Floating step ever
    changed the dragon's z, nor set the bit**, even while it was climbing 4 m/s: 0 of ~20,000 calls. So the actor's
    position is written elsewhere (supported: the physics world's step / the sync from the character controller back
    to the actor).
  - **The height moves in two ways:** smoothly (most seconds while climbing or descending), or locked and then a jump
    of 7 - 18 m in one second to near the path goal's height (150.74 -> 132.92; 130.95 -> 138.40 with the goal at z
    138.00). Supported: the jumps are the engine snapping a stuck flyer along its path (agent O's "detached flight
    controller").
  - **Run 37's dragon came down:** it flew between 1.5 and 40 m above the player (z 118 - 157), hovered once 21.8 m
    up and 12 - 19 m out horizontally (Skyrim: 21.1 m out, 8 - 21 m up) with the 21 m ring, and breathed once
    (shoutStart accepted, 8 flame shots). Runs 33 / 34 locked at 37 / 41 m for the whole run, so the lock varies per
    run.
  - Next: trace where a flying actor's z is written from physics and what holds it (offline, Ghidra).
- **Where the height is held: the foot-IK hold (2026-12-18, agent U; the hold's instructions checked by Claude).**
  - Verified (code): physics writes an actor's position in one place, FUN_141b031f0(actor, xyz), called only at
    0x141954484 by the actor's bhkCharacterMoveFinishEvent sink FUN_141953f60. It stores x / y at +0x8c and z at
    +0x94 (0x141b033a0 / 0x141b033a8).
  - Verified (code, 0x141b0321c - 0x141b03301): it replaces the event's z with the actor's current z, while x / y still
    apply, when the controller is not keyframed (cc+0x320 bit 0x20000 clear), the active graph's foot-IK object
    (AnimationManager +0x2b8, BGSFootIkImplementation) reports "on" (byte +0x15) and the graph flags lack 0x200000000.
    Agent U: that bit is the AGX node flag "Disable Foot IK" (FUN_140202360), OR-ed in from the active nodes.
  - Supported: this is the lock. Grounded actors get z from the foot-IK solver; a flyer has none under it, so z stays.
    The z jumps are the hold dropping (the proxy kept integrating toward the goal). The byte is rewritten every graph
    update as "graph has foot-IK nodes (+0x3ba) and the body-LOD IK gate" (actor+0x208 bit 25, cleared beyond
    fActorFootIKDistanceSqr:IK = 625, 25 m from the camera). Creature_Root.agx, the dragon race's root graph, has
    NT_MULTI_FOOT_IK nodes (verified in the file). Unresolved: runs 33 / 34 locked with the dragon ~40 m above the
    player, beyond that 25 m - v23 logs the gate.
  - Vanilla: 11 graphs set "Disable Foot IK" (jumping, npc_jumping, gravdash, ladder, mantling, ...: on their embedded
    blend-tree nodes, verified); Starfield's flyer graphs (creature_flying*, floatera) set none.
  - v23 (staged): wraps the call at 0x141954484 for the dragon; logs per second the position writes, how often z was
    held and by how much, the foot-IK byte, the graph's IK nodes, the Disable Foot IK flag, the body-LOD bit and the
    player distance; 60 s after the first flight it clears the byte around each write (the v21 / v22 bit clearing is
    off). If z then follows the controller, the converter rule is "Disable Foot IK" on a flyer's flight states.
- **Run 38 (21:13, v23; clean, no crash; owner: "Yes"). Verified (logs): the foot-IK hold is the height lock.**
  - From 21:16:13 every one of the dragon's position writes (20 - 30 a second) kept its old z (149.89) while the
    physics' z moved away from it, by up to 34 m below (the controller was taking it down toward the player); before
    that, 0 of ~800 writes were held. Held writes matched the body-LOD foot-IK bit (actor+0x208 bit 25) one for one.
  - The bit was set with the player 33 - 161 m away, so the 25 m camera-distance gate is not what clears it here
    (unresolved: which distance it measures).
  - The experiment did not run: v23 read the graph manager at the wrong level (the holder's vfunc 0x18,
    FUN_1418f0fc0, returns the pointer stored at +0x250), so it never found the foot-IK object. v23b fixes the read
    and logs the graph's vtable if it is not an AnimationManager.
- **Run 39 (21:28, v23b; clean, no crash; owner: "Yes"). Verified (logs): switching the foot-IK hold off frees the
  dragon's height.**
  - Before the experiment (first 60 s) every position write was held once the foot-IK byte came on (from 21:30:18):
    z stuck at 158.40, then 120.45, then 163.49, up to 44.8 m from where the physics had it.
  - From 21:31:06 the byte was cleared around each of the dragon's writes (restored after): 0 writes held for the
    rest of the run (~2,000). The dragon then flew between 0 and 23 m above the player, came down to 8.7 m from them,
    and climbed and dived smoothly.
  - Its second hover (after the experiment) was 19.2 - 19.8 m out horizontally and 13 - 22 m up: Skyrim's is 21.1 m
    out and 8 - 21 m up. It breathed twice in the run (16 flame shots).
  - The graph had foot-IK nodes (+0x3ba) on every write and the "Disable Foot IK" flag on none; the byte followed the
    body-LOD bit exactly, with the player 9 - 86 m away.
  - Next: make it permanent as a general rule - "Disable Foot IK" on a flyer's flight states in the converted graph
    (how Starfield's own jumping, ladder and mantling graphs turn the hold off), with the plugin clearing the byte in
    flight only if the flag does not reach the graph.
- **The height and hover fixes made permanent (2026-12-18, built, not yet in game; owner: "Yes").**
  - Converter (behavior_to_agx.mark_airborne, general rule): a state that sends one of Skyrim's flight-state events on
    entry (FlightTakeOff / Cruising / Hovering / Landing / Perching / Action) is airborne, and so is everything inside
    it until a state sends FlightLanded; a shared graph is airborne when every reference to it is. Airborne states get
    Starfield's "Disable Foot IK" node flag. Dragon (auto42): 117 states in 21 graph files; the ground graphs keep foot
    IK. Nothing else in the build changed (plugin, clips, tables byte-identical to auto41).
  - Converter: a race whose Skyrim graph hovers (sends FlightHovering) gets SFSE/Plugins/S2SFlight/<race>.txt with
    `hover_ring 21.1` (Skyrim's measured hover distance; no record holds it).
  - S2SFlight (flight v2): the foot-IK hold switched off around the position write for any actor in a fly state (backup
    in case the flag does not reach the active graph), and the hover point search uses the data's ring +- 1 m when the
    search has no combat-item range ([-4, 4]: no item chosen). Both wrap call sites whatever already wraps them.
  - S2SFlightDiag v24: log only (hover searches, the hold, the "Disable Foot IK" flag on the active graph); its ring
    and foot-IK experiments are gone, and it logs around S2SFlight's wraps.
- **Run 40 (22:03, auto42 graphs + S2SFlight v2 + diag v24, no experiments; clean, no crash; owner: "Yes").**
  - Verified (logs): the converter's "Disable Foot IK" flag reached the dragon's active graph on every position write
    (2,600 of 2,600; graph flags +0x350 bit 0x200000000), and no write held the height all run (0). The dragon flew
    between z 117 and 154 (0 - 37 m above the player) from take-off on, came down to 4.5 m from the player, and
    climbed and dived freely. S2SFlight also cleared the foot-IK byte (13 - 15 writes a second) as its backup, so this
    run does not show the flag working alone; the code (the hold needs the flag missing) says it does.
  - Verified: every hover search used Skyrim's ring from the converted data (S2SFlight "hover ring used"; the
    candidates 20 - 22 m from the player).
  - Not reached: no hover this run. 2 hover starts and 4 strafes built paths; none completed (0 of 6; runs 37 and 39:
    1 of 10 and 2 of 10). The dragon braked from 10 m/s to 0.6 m/s about 5 m before the point and crawled (3.7 m ->
    2.5 m in 1.6 s) until the path was dropped ~15 s after it started. So no hover, no breath (0 shots).
  - Next: the hover arrival. Skyrim's dragon comes in at ~20 m/s and brakes over ~50 m with the hover-enter clip's
    own root motion (51 m); ours brakes on Starfield's path approach and times out.
- **Why hovers rarely start: the hover path ends in a full stop (2026-12-18, agent V; the store checked by Claude).**
  - Verified (code): the hover path builder FUN_140eac9a0 (called at 0x140eb4dfe) samples the hover clip's root
    motion (T over its length D) and ends the path T short of the hover point ("the clip carries the actor in"); it
    stores the clip speed |T.xy| / D at +0x1d0 and sets the goal speed +0x98 to 0 (0x140eacb56). With goal speed 0 the
    flight follower (MovementAgentPathFollowerFlight) eases in to walk x fFlightStopGoalEaseInScale (0.1) over the
    last fFlightDistToStopGoalForEaseIn (5.715 m), then turns until within 1 degree of the hover heading. That is run
    40's 0.6 m/s crawl. There is no arrival radius: progress must reach the spline's end.
  - Our hover clip has no root motion (the converter keeps flyer clips in place), so T = 0: the path ends on the hover
    point itself. Skyrim's mtfeatherstop carries its dragon ~51 m in 2 s.
  - Unresolved: what drops a running hover path after ~15 s (no timer in the follower or the combat path).
  - Step 1 (built, S2SFlight v3): hover paths get a goal speed (the clip speed, or 5 m/s when the clip does not
    travel), so the follower skips the crawl and the heading wait. Diagnostic v25 logs each path's end, hover point,
    goal speed and clip speed. Step 2 (next): Skyrim's hover-enter root motion in the clip data, with the state
    animation-driven, so the path ends ~51 m out and the clip brakes the dragon into the hover as in Skyrim.
- **Run 41 (23:04, S2SFlight v3 + diag v25; spoiled: loading screen and a 617 m player fall; repeated once at 23:09,
  clean, no crash; owner: "Yes").**
  - Verified: all 5 hover paths were given the 5 m/s arrival speed (the hover clip has no travel: clip speed 0), and
    each path ends on its hover point (path end = hover point), as agent V found.
  - Not reached: 0 of 5 completed, no hover, no breath. With the arrival speed the dragon no longer crawls into the
    point: it flies straight through it (0.2 m from it at 8.4 m/s), overshoots 30 - 40 m, then crawls at 0.6 m/s for
    ~5 s and speeds up on the next path. In run 39 the two hovers that did complete came after the dragon had stopped
    on the point and crawled there for 4 - 5 s (the heading turn), so the arrival speed took away the one way they
    completed, and the crawl now comes after the point.
  - Supported: the follower's progress is not tied to where the dragon is (agent V: it advances by speed x dt), so
    the path's end is not reached when the dragon passes the point. Unresolved: what ends the path past the point and
    why it never reports complete. Next: log the flight follower itself for hover paths (state, progress, spline
    length, goal speed, yaw against the hover heading), with the arrival speed off.
  - The height followed the flight all run (dz at the points within 1 m); the ring kept the points 20 - 22 m out.
- **Diagnostic v26 (built 2026-12-18, log only; S2SFlight v2 back in place, v3's arrival speed off; owner: "Yes").**
  - The flight follower on hover paths: on the speed step already hooked (FUN_142771e80, this = B + 0x38), after the
    game's own step, for requests with (req+0x8a & 0x1c) == 4: state, progress against the spline length, next node,
    goal speed, the speed out, the dragon's distance to the path end, its yaw off the hover heading (actor +0x88,
    supported), and the last chunk point against the path end (agent V: the follower only finishes when they are
    exactly equal). On a state change, a new request and every half second.
  - The hover node's exit (vtable 0x144cec188 slot 3, FUN_141d36f50, four integer arguments as decompiled): the
    combat path's state and the node's float at +0x14 (compared with a constant at the exit's start), read with
    integer moves before the game's exit runs and logged after it.
- **Run 42 (2026-12-19 08:05, diag v26, S2SFlight v2; clean, no crash; owner: "Yes").**
  - Verified: the flight follower does finish hover paths. 3 hover paths; in two of them the follower reached state 3
    (done) after the usual 0.6 m/s crawl, with the dragon 2.9 and 4.1 m from the path end and 6 - 10 degrees off the
    hover heading (+0xb0 was non-zero, so the follower's 1-degree wait does not apply). Within 0.15 s the hover node
    dropped its combat path and started a new one (state 1 -> 2), held it ~10 s, and exited. HoverStart never ran.
  - Wrong readings in v26 (not used): the spline-sample and chunk-point layouts (B+0x78 .. +0x90 are not begin / end
    pointers), and the speed step's second argument is not a float pointer.
  - Verified (decompiled by Claude, 2026-12-19): the actor's path-complete handler FUN_14194fd30(actor, event) reads
    the actor's current movement request (FUN_141994ed0 -> FUN_1412ab340, at 0x14194fd57) and skips everything when
    the finished request (event+0x10) is not that one; only then does it pick the branch by request type (FlyHover ->
    HoverStart at 0x14194fe2c). It is registered as a functor in FUN_1419502b0 (lea at 0x1419505fa).
  - Supported: the hover node's new combat path replaces the dragon's movement request before the completion reaches
    the handler, so HoverStart is skipped. Diagnostic v27 logs the finished and the current request in that handler.
- **Run 43 (2026-12-19 08:46, diag v27, S2SFlight v2; clean, no crash; owner: "Yes").**
  - Verified: the path-complete handler runs for every actor (945 lines; most are other NPCs' requests). For each of
    the dragon's 3 hover paths (matched by request pointer from the follower lines) the finished request was not the
    dragon's current request when the handler ran, 0.2 - 0.9 s after the follower finished: "DIFFERENT: HoverStart
    skipped" all 3 times. Cause of no hover found.
  - Verified (decompiled by Claude): HoverStart FUN_141946c80 reads the actor's current request again (FUN_1412ab340
    at 0x141946d60) and takes the hover IDLE (+0x1c8), heading (+0x50) and point (+0x1e0) only from a FlyHover request.
  - S2SFlight v4 (built): the fifth patch lets both reads see the finished FlyHover request for an actor in fly state 2
    (handler's current request released and cleared; HoverStart's swapped with reference counts kept). The handler is
    reached by pointing its per-actor registration (lea at 0x1419505fa in FUN_1419502b0, called from FUN_141893ee0)
    at a jump to S2SFlight. v3's arrival speed is removed. Bytes checked in Starfield.exe: the lea targets
    0x14194fd30; 0x14194fd57 and 0x141946d60 call 0x1412ab340.
- **Run 44 (09:12, S2SFlight v4 + diag v27; spoiled: loading screen and a 616 m player fall; repeated once at 09:16,
  clean, no crash; owner: "Yes").**
  - Not reached: the three hover paths finished (follower state 3) and the handler still saw a different current
    request: no hover. S2SFlight's handler was never called (0 hover paths finished through it), although its
    patch installed.
  - Supported (decompiled by Claude): FUN_1419502b0 builds a singleton (it stores itself in DAT_1461efeb0) and
    registers the handler functor then, at game start, before kPostDataLoad, when v4 patched the lea. S2SFlight v4b
    patches it at plugin load instead and logs whether the manager was already built.
- **Run 45 (2026-12-19 09:26, S2SFlight v4b + diag v27; clean, no crash, no fall; owner: "Yes").** Milestone.
  - Verified: the hover-start patch was in time ("manager not built yet") and every hover path started a hover: 4 of 4
    ("path complete -> HoverStart", fly state 3 in 57 probe samples), each about 38 s apart and 15 - 18 s long. Each
    played Skyrim's hover enter, hover idle with the neck layer, and hover exit.
  - Verified: 4 breaths, one per hover, ~5 s into it: shoutStart / shoutRelease / shoutStop all accepted, Skyrim's
    inhale and exhale states, the flame fired 4, 4, 4 and 3 times (0 failed). Expected ~8 a breath (2.4 s every
    0.3 s): unresolved, and whether the flame shows on screen is still unchecked.
  - Hover place, against Skyrim's (21.1 m out, 8 - 21 m up): 10 - 22 m out along the ground, 11 - 22 m up.
  - Test harness: auto_test.ps1 now restarts the game when the player falls through the ground in the first 20 s
    (4 of 46 runs had spoiled that way); not needed this run.
- **Landing turned on (2026-12-19, owner: "Yes"; creatures_auto43, built, not installed, not tested in game).**
  Instead of the behaviour plugin deciding landings (the plan before run 45), the converter now carries over the two
  parts of Skyrim's landing it had left out on purpose, so Starfield's own flight code (which has a FlyLand branch in
  the path-complete handler FUN_14194fd30, like the hover that now works) can land the dragon.
  - **Combat style:** the dragon copies Skyrim's `csDragon` instead of `csDragonCharGenNoLand`: CSFL ground-attack
    chance 0 -> 0.85, ground-attack time 0 -> 1.0 (the rest unchanged). Verified in auto43's S2S_Dragon_CombatStyle.
  - **Landing idles:** Skyrim's FlyStop tree under ActionFlyStop (FlyStopDefault / Safe, Crash, CrashHasty / Vertical,
    Injured / Safe) is now written. Its conditions, from SkyrimSE.exe's condition table (verified 2026-12-19): 72
    GetIsID, 372 IsInList, 613 IsFurnitureAnimType, 633 GetFlyingState, 645 GetIsInjured, 646 / 647 crash / hasty land
    request. Starfield.exe's table (FUN_1400bfd90, verified): GetIsID 0x1048, IsInList 0x1174, GetFlyingState 0x1279,
    GetIsHastyLandRequest 0x1287 (same indices); **613 is IsPlayerRadioOn** in Starfield, and IsFurnitureAnimType is
    not in Starfield.exe at all.
  - **General rule (flight_idles.settle / resolve):** a condition whose value is known offline for a creature
    converted from a race is worked out instead of copied: GetIsID(Skyrim form) = 0, IsInList(Skyrim FLST) = 0 unless
    the creature's own forms are in it (DragonAlwaysCombatLandsList holds only the quest dragons MQ101Alduin ...),
    IsFurnitureAnimType = 0 (no furniture converted). True ones are dropped, an idle they make false is left out. So
    the perch idles (GetIsID of perch furniture) and FlyStopHastyAlways (the always-lands list) are left out, and
    FlyStopDefault keeps only GetIsInjured / crash / hasty == 0.
  - auto43 against auto42: graphs, clips and animation tables byte-identical (the graph already handled every
    FlyStop event; FlyStopDefault plays CLIP_Land_Default_Approach). The plugin gains 16 idles; the hover idles shift
    FormIDs (built in tree order; nothing outside the build names them). Built with --profiles creature_profiles11
    (profiles10 + the new dragon.json).
  - Next: one test run judged against items 6 and 7 (lands near the target, fights on the ground 7.5 - 15 s, takes
    off again).
- **Run 46 (2026-12-19 10:03, auto43 installed: csDragon + landing idles; clean, no crash; owner: "Yes").**
  - Verified: **no landing**. Fly state stayed 2 / 3 (77 / 16 probe samples), no FlyStop* idle event, no Land / Ground
    graph state, no landing line in any log. 2 hovers (run 45: 4) and 1 breath (run 45: 4) in the same 3 minutes.
  - Player hold (probe): in place, 0 put-backs (the ground was ready this time).
  - Starfield.exe has the whole landing chain (strings / RTTI, verified): CombatBehaviorGroundAttack, CombatBehaviorLand,
    CombatBehaviorLandNearby, CombatPathRequestLanding, PathingRequestFlyLand / PathBuilderFlyLandPath,
    FlightLandingHandler, SearchForLandingSite, fCombatLandingSearchDistance / ZoneDistance / AvoidActorRadius,
    fDragonLandingZoneClearRadius, iFlightLandingSearchMaxAttempts, fFlightLandingSearchStartDist.
  - Supported hypothesis, not checked: the ground attack is now picked (fewer hovers in the same time) but finds no
    landing site, because the site search needs navmesh and the test spot by Whiterun has none (the converted
    exterior navmesh covers only Riverwood's 5 x 5 Skyrim cells, docs/terrain/exterior-navmesh.md).
- **How Starfield lands a flyer (Ghidra, 2026-12-19, after run 46; owner: "Yes").**
  - Verified: the flight combat tree FUN_141d2ea70 has an "Attack Selector" (weighted random) with Ground Attack,
    Hover, Dive Bomb, Perch Attack and Flying Attack. Ground Attack's weight FUN_141e7e220 = lerp(fCombatGroundAttack
    ChanceMin, Max, CSFL ground-attack chance at style+0x11c), the same form as Hover's (style+0x114). With csDragon it
    can now be picked. "Land Selector" (Land Nearby / Land Far / Wait to Land) belongs to the Crash Land Sequence only.
  - Verified: Ground Attack's start FUN_141d32de0 gives up when more than one actor is already in a ground attack or
    a land (counters DAT_1461f2b10 / b14), else asks FUN_141e61ee0(actor, ..., 0x404) for a
    **CombatPathRequestLanding** and adds the other combat actors (FUN_141d32c30) as places to avoid.
  - Verified: the landing path is a PathingRequestFlyLand (built in FUN_1419e8fe0 with the SearchForLandingSite flag,
    radius fFlightLandingSearchRadiusBaseDefault, iFlightLandingSearchMaxAttempts 5). Its builder
    PathBuilderFlyLandPath FUN_140eb0340 (factory FUN_140eb4b90) looks up the landing clips with the same IDLE / clip
    lookup as the hover builder, but for action **0x51** (FUN_14062f4e0 / FUN_14062fc20 in FUN_140eb0340; hover: 0x52), so it needs the
    landing idles under the root graph, which auto43 now has.
  - Navmesh: FUN_1419e8fe0 looks for a navmesh triangle at the landing point (FindTriangleForLocation filters) but
    falls back to the plain position when there is none (FUN_142672e80). So "no navmesh = no landing" is **not
    shown**; downgraded from supported hypothesis to unresolved.
  - Unresolved: whether run 46's dragon ever picked Ground Attack, and if so which step failed. The diagnostic logs the
    clip lookup only inside the hover builder, so a landing lookup would not show.
- **Diagnostic v28 (2026-12-19, owner: "Yes"; built, staged in `C:\Modding\work\s2s\S2S FlightDiag v28`, not
  installed).** Logs the landing chain, lines "land: ...": each Ground Attack start (the ground-attack / landing
  counters before and after, the landing path it got or "none (gave up)"), its path state changes and exit; the
  crash-land nodes' starts; the landing path builder FUN_140eb0340 (wrapped at 0x140eb4c1e) and its result, path end
  and point; its two clip lookups for action 0x51 (0x140eb06c3 FUN_14062fc20, 0x140eb0710 FUN_14062f4e0), and the
  IDLE / AnimEventInfo / clip data steps inside them (the v14 lines, labelled "hover:" but under a "land:" builder line).
  One run says whether Ground Attack is picked at all and which step stops the landing.
- **Run 47 (2026-12-19 10:19, diagnostic v28; clean, no crash; owner: "Yes").** The landing chain, verified:
  - **Ground Attack is picked**: 4 starts in 3 minutes (10:22:10, :30, :48, 10:23:52), each time with no other actor
    landing. Each start got a landing path: the builder found the landing clip (action 0x51 clip list -> 1) and built
    the path (state 1 -> 2, running).
  - **The landing path ends on the player's own spot** (path end 2590.0 -807.5 116.6 = the player's position; later
    2592.8 -806.8, 2588.8 -808.8, 2592.3 -809.5 as the player was nudged).
  - The dragon flies it: down from 93 m / 18 m up to 1.9 - 3.8 m from the player and ~1 m up, slowing to 0.6 m/s (the
    follower's ease-in), still in flight (fly state 2, flight glide / flap graph states, no FlyStop event, no landing
    clip). After 10 - 13 s the node drops the path (path 0) and the Ground Attack ends; back to flying.
  - So it never reaches the end (the player is standing on it) and never lands. In Skyrim the dragon lands at a clear
    spot near the target. Starfield's landing request carries SearchForLandingSite and FUN_1419e8fe0 looks for a
    navmesh triangle around the point, falling back to the plain point when there is none.
  - Supported hypothesis: no navmesh at the test spot -> no site search -> the landing point stays on the player.
    The converted exterior navmesh covers only Starfield cells x 1..4, y -9..-6 around Riverwood
    (riverwood_doors\navmesh\exterior_navmesh.json); the test spot (2590, -807) is outside it.
- **Run 48 (2026-12-19 10:31, Riverwood: new auto_test.ps1 -Coc SKY_TamrielRiverwoodSpawn, no save; clean; owner:
  "Can u coc riverwood for this test").** Same result as run 47 where the exterior has navmesh (Riverwood's villagers
  walk on it), so **navmesh is not shown to be the reason** (back to unresolved):
  - 6 Ground Attack starts in 3 minutes, every one built a landing path whose end is the player's own spot (2663.3
    -1374.7 182.9 = the player's position; Papyrus coordinates, not the console's).
  - The dragon flies it right onto the player: 64 m -> 1.2 m away, 6 m up -> 0, then creeps; fly state 2 throughout,
    no landing event, path dropped after 8 - 13 s. No hover at all this run.
  - Against Skyrim (trace above): Skyrim's dragon starts its landing (FlyStopHasty) 38 - 47 m out and 22 - 28 m up and
    the landing animation carries it down to 7 - 9 m from the player. Ours: the path end sits on the player instead of
    the landing animation's travel short of a spot 7 - 9 m away, so the landing animation never gets its start.
  - Next to check (offline): how the landing builder places the path end against the landing point and the landing
    clip's travel (the hover builder ends its path the clip's root travel short of the hover point, agent V), and
    whether our converted CLIP_Land_Default_Approach carries that travel.
- **Why the landing path ends on the player: the landing clip has no travel (2026-12-19, offline; owner: "Yes").**
  - Verified (code): the landing path builder FUN_140eb0340 does what the hover builder does: for each landing clip
    it reads the playback scale (FUN_140b380b0 at 0x140eb0788), the clip length (FUN_140ef6910, 0x140eb0794) and the
    clip's root travel from 0 to its end (FUN_140ef6080 -> FUN_140ef5b70, 0x140eb07b9), and ends the path that travel
    short of the landing point (hover: 0x140eaccf9 / cd05 / cd2a). The travel comes from the clip's move keys in
    AnimationOffsets.
  - Verified (data): in creatures_auto43's dragon table (animationoffsets\14572916692505685073.txt, Creature_Flying)
    none of the 211 clips has a move key, the 70 landing / hover-enter / take-off clips included: the FlyerA template
    is `in_place` (creature_profile.py: vanilla flyer clips never carry the body), so the build zeroes every clip's
    Root travel (creature_build.root_motion), and the clips added to the table get none (animtables `timed` branch).
    So the travel is 0 and the path ends on the landing point itself, the player's spot (runs 47, 48).
  - Skyrim's travel (animationdatasinglefile, DragonProject; 74 of the dragon's clips travel more than 0.5 m):
    land45approach 29.3 m forward and 29.3 m down; the turning variants the same with the turn (left90: 29.3 m left);
    landverticalapproach 29.3 m down; crashshortapproach 29.3 / -29.3, crashlongapproach 58.5 m / -29.3; takeoff45
    58.5 m forward and 29.3 m up, takeoffvertical 29.3 m up; hover enter (featherstop) 51 m forward. With it the path
    would end ~29 m before and ~29 m above the landing point, which is Skyrim's trace: the landing starts 38 - 47 m
    out and 22 - 28 m up.
  - Not known: whether Starfield then moves the actor along the clip's travel while it plays (animation-driven
    movement in flight). If it does not, the dragon would play the landing ~29 m short and up. One run shows it.
- **Converter rule: in-place flyers keep travel on play-once clips (2026-12-19, bd4dfa8a; owner: "Yes").**
  - Skyrim's graph says how each clip plays (hkbClipGenerator mode): of the dragon's 74 clips that travel, 68 play
    once (landing, take-off, hover enter, crash landing) and 6 loop (glide, glide hurt, ground walk). New
    creature_build.one_shot_clips: an `in_place` template keeps its loops in place (as before) but its play-once clips
    keep Skyrim's travel on Root; added AnimationOffsets lines now carry their clip's travel too (animtables, `timed`
    branch). Tests: test_one_shot_clips, test_retarget_set_added_clip_keeps_travel; 124 creature tests and guard pass.
  - creatures_auto44 (C:\Modding\work\s2s\creatures_auto44, 57 s; --reuse auto8 --creature dragon --profiles
    creature_profiles11). Against the installed auto43 only the 75 travelling clips (.af), the two AnimationOffsets
    tables and creature_build.json differ. The dragon's table: 72 of 211 clips with move keys (auto43: 0) -
    CLIP_Land_Default_Approach 29.3 m forward and 29.3 m down over 3.33 s, Land_Hasty_Approach the same over 1.33 s,
    Hover_Enter_Default 51.2 m forward, TakeOff_Default 58.5 m forward / 29.3 m up, TakeOff_Vertical 29.3 m up. The
    glide and flap clips stay without travel. Not installed.
- **Run 49 (2026-12-19 10:48, auto44 installed (77 files; the auto43 ones in stale\2026-12-19_creatures_before_auto44),
  Riverwood -Coc; clean, no crash; owner: "Yes").** The landing path now ends where Skyrim's starts, but the dragon
  still does not land:
  - Verified: 3 Ground Attack starts; each landing path now ends 29.3 m up and 29 m short of the landing point
    (end 2643.9 -1352.8 212.2, point 2663.3 -1374.7, ground 182.9) - the landing clip's travel. Hover and other
    paths unchanged.
  - The dragon flies there at 10 m/s, then the follower eases in (goal speed 0: 0.6 m/s over the last ~6 m, from
    8 m out at 10:51:13 to 0.7 m at 10:51:19.8). The Ground Attack node drops the path ~12 s after it started
    (10:51:19.88; also 12 s and 15 s for the other two), 0.7 - 1 m before its end, so the path never completes and
    the landing clip never starts. No crash, fly state 2 throughout.
  - So two things stand between the path and the landing: the arrival crawl (the builders set the goal speed to 0;
    the clip speed they compute, 29.3 m / 3.33 s = 8.8 m/s for the landing approach, is stored at +0x1d0), and the
    node's time limit (unresolved where it comes from). Skyrim's dragon arrives at speed and the landing clip carries
    it down.
- **S2SFlight v5: landing arrival speed (2026-12-19, built, staged in `C:\Modding\work\s2s\S2S Flight v5`, not
  installed; owner: "Yes").** The landing path builder FUN_140eb0340 stores the same fields as the hover builder
  (verified: goal speed `mov [rax+0x98], esi` at 0x140eb0586, clip speed `vmovss [rcx+0x1d0]` at 0x140eb1740). v5
  wraps its call at 0x140eb4c1e (diagnostic v28 wraps the same call; the wrappers chain) and, when the built path's
  clip speed is 0.1 - 100 m/s, sets the goal speed to it: the dragon should arrive at the landing approach's 8.8 m/s
  instead of crawling. Clips without travel keep 0. Logged once a second: "landing paths: N given the landing clip's
  speed ...". Everything else as v4b.
- **Run 50 (2026-12-19 11:16, S2SFlight v5 installed (v4b in stale\2026-12-19_flight_v4b), Riverwood -Coc; clean,
  no crash; owner: "Yes").** The crawl is gone; the landing still runs out of time:
  - Verified: 4 landing paths given the landing clip's speed (8.78 m/s) as goal speed; each ends 29.3 m up and
    ~29 m from the point. The follower flies the first at ~10 m/s from 101.6 m out to 5.5 m from its end in 12.4 s
    (11:19:01.9 -> 11:19:14.1, no slow-down), then the Ground Attack node drops it (12.5 s after its start; the
    others after 9.3, 10.7 s). Still no landing, fly state 2 throughout.
  - Why it is slow: the dragon flies at FlyerA's speed. Its race uses FlyerA_Default_MT for walking and flying
    (forward walk 6.0, run 9.9 m/s; probed today with flight_probe.py). Skyrim's DragonRace flies on
    Dragon_Flying_MT: forward walk 2000, run 7400 units/s (28.5 / 105 m/s) - the measured cruise median 30 m/s, max
    43 m/s (Skyrim trace). At 28.5 m/s the 100 m path takes ~3.5 s instead of 12.
  - Still unresolved: what ends the Ground Attack node after 9 - 15 s.
- **Converter rule: flyers get Skyrim's speeds (2026-12-19, 4c312211 + 22e3026b; owner: "Yes").** A creature whose
  Skyrim race has the Flies flag gets its own movement types: for each Skyrim movement type its race's WKMV / FLMV
  name, a copy of the template's MOVT (MNAM kept: the graph maps that name to a state) with its forward walk / jog /
  run / sprint scaled together so the run is Skyrim's forward walk speed (creature_race.movement_type). Why walk ->
  run: Starfield's combat AI flew the dragon at FlyerA's forward run (exactly 10.0 m/s, runs 47 - 50); Skyrim's
  dragon cruised at its Dragon_Flying_MT forward walk (2000 units/s = 28.6 m/s; measured median 30, max 43), not its
  run (7400). Starfield's SPED layout (9 rows x stand / walk / jog / run / sprint / 2 more) is a supported hypothesis
  (Human_Default_MT); only the forward row changes. Objects 0x600 + 2 x form_slot (FormIDs 0x01000E00 + ...).
  Tests: test_movement_types (with a combat style: the first build crashed on a variable name clash, fixed).
  - creatures_auto45 (57 s): against auto44 only S2SCreatures.esm and the report differ; in the plugin two new
    records, S2S_Dragon_Dragon_Default_MT 01000E0C (FlyerA 6 / 9.9 / 10 / 14 -> 3.3 / 5.4 / 5.5 / 7.7 m/s) and
    S2S_Dragon_Dragon_Flying_MT 01000E0D (-> 17.1 / 28.3 / 28.6 / 40.0 m/s), and S2S_DragonRace's WKMV / FLMV
    (000E66A5 -> 01000E0C / 01000E0D). Nothing else changed. Not installed.
  - Unresolved until a run: whether Starfield moves a flying actor with FLMV (FlyerARace has the same type in both,
    so it never told). If it uses WKMV, the dragon will fly at 5.5 m/s.
- **Run 51 (2026-12-19 11:35, auto45's S2SCreatures.esm installed (the previous one, = auto43 / auto44, in
  stale\2026-12-19_creatures_esm_before_auto45), Riverwood -Coc; clean, no crash; owner: "Yes").** No speed change:
  - Verified: the probe's speed stays 9 - 10 m/s (155 of 186 samples; none above 15), neither the new flying type's
    run (28.6) nor the walking type's (5.5). 4 Ground Attack starts, landing paths as in run 50 (end 29.3 m up,
    goal speed 8.78), each dropped 6 - 9.4 s after its start; no landing, fly state 2 throughout.
  - So the race's WKMV / FLMV do not set this actor's flying speed. Supported hypothesis: the movement type is found
    by its MNAM name (the graph names it; ours keep FlyerADefault, which finds FlyerA_Default_MT first), or the
    speed comes from elsewhere (the Floating character state S2SFlight puts flyers in, a cap in the follower).
    Next: trace where the flight follower / controller takes the actor's speed (Ghidra), before changing data again.
- **Where a flyer's speed comes from (2026-12-19, agent W, Ghidra; the starred claims checked by Claude).**
  - *The actor's movement type is picked by FUN_1418ed290: first by the name the animation graph reports
    (FUN_1419267c0) looked up in a name -> MOVT map (FUN_140c9e5d0, map DAT_145ed3078 keyed by MNAM, filled at each
    MOVT's init; on a duplicate name the last one wins); only when the graph reports no name or an unknown one, the
    race's WKMV / FLMV ... by the actor's state (FUN_141926910: 2 = FLMV when a fly state is set).
  - *Its speeds: FUN_140d34920(race, movt, out) copies the race's own override for that exact MOVT when the race has
    one (race+0x950 count, +0x958 entries of 0x108 bytes {MOVT*, 9 x 7 floats}), else the MOVT's SPED.
  - *RACE load FUN_140d30cc0 reads MTYP (0x140d32f99) and requires SPED right after it (0x140d33034). Starfield.esm
    has one such race: LarvaARace, MTYP 000177E7 + SPED (252 bytes) after RBPC.
  - The flight follower FUN_142771e80 takes forward walk (FUN_1426ccf80) or run (FUN_1426cd000), or a blend by speed
    index (FUN_1426cd920), from that table; no other speed cap there (agent W, not re-checked).
  - So run 51: the dragon's graph reports "FlyerADefault", the map returns FlyerA_Default_MT (supported: our copies
    with the same name would otherwise have given 28.6 or 5.5, never 10), and our race's WKMV / FLMV were never asked.
  - Smallest fix (data, this race only): an MTYP FlyerA_Default_MT + SPED pair on our race with Skyrim's flying
    speeds; FlyerA creatures keep theirs. Limit: while the graph's name wins, one table serves air and ground.
- **Converter rule changed: a flyer's speeds as a race override (2026-12-19, 82e74695; owner: "Yes").** Instead of
  movement types of its own (never asked, run 51), a creature whose Skyrim race flies gets, on its race, an MTYP + SPED
  pair for each movement type the template race names (FlyerA_Default_MT): the template's table with its forward walk /
  jog / run / sprint scaled so the run is the cruise of Skyrim's FLMV type (creature_race.scaled_speeds / set_speeds;
  after RBPC, as LarvaARace's). One table for air and ground. Test: test_race_speeds; 125 creature tests, guard ok.
  - creatures_auto46 (57 s): against auto44 (= the installed animations; the installed plugin is auto45's) only
    S2SCreatures.esm and the report differ; in the plugin no new record, S2S_DragonRace only: RBPC, MTYP 000E66A5,
    SPED (forward 0 / 17.1 / 28.3 / 28.6 / 40.0 / 1 / 1), VNAM; every other subrecord as auto44's. Not installed.
- **Run 52 (2026-12-19 12:02, auto46's S2SCreatures.esm installed (auto45's in stale\2026-12-19_creatures_esm_auto45),
  Riverwood -Coc; clean, no crash; owner: "Yes").**
  - Speed unchanged (verified): 168 of 194 probe samples 5 - 10 m/s, 24 at 10 - 15, none faster. The race's MTYP / SPED
    override did not reach the speed either. Unresolved why: the movement data cache (process +0x150, agent W) may
    hold FlyerA's table, the override may not match (MTYP resolution, actor+0x358 not our race), or the 10 m/s comes
    from somewhere else. Next: read the dragon's movement data in use in game instead of changing data again.
  - New (verified): the first landing path reached its end. The follower went to state 2 at 2.2 m from the end
    (12:05:37.0), the dragon passed 0.9 m from it, then drifted 4.8 - 5.9 m away; follower state 3 at 12:05:38.26 and
    the Ground Attack node dropped the path (9.6 s after its start). No landing IDLE / FlyStop event, fly state 2.
    Four non-hover requests finished at 12:05:37.8 - 38.0 with the actor's current request already a different one
    ("DIFFERENT"), the pattern that kept hovers from starting before S2SFlight v4 (its fix covers FlyHover requests
    only). Supported hypothesis: the landing is started by the same path-complete handler and is skipped the same way.
- **The landing start checks the same request twice (2026-12-19, decompiled by Claude).** The path-complete handler
  FUN_14194fd30 skips everything when the finished request is no longer the actor's current one (0x14194fd57), then
  starts by the request's type hash: FlyTakeOff -> FUN_141945d10 / FUN_141946eb0, FlyHover -> HoverStart
  FUN_141946c80, **FlyLand (FUN_140ea63d0, DAT_1461eae04) -> FUN_141945f40(actor, 0)** (call at 0x14194fe4f),
  FlyAction (FUN_140ea4ff0) -> FUN_141946320. The landing start reads the current request again (0x141946040) and
  lands only when that is a FlyLand request: the same two checks S2SFlight v4 lets a finished hover pass.
- **Diagnostic v29 (built, staged in `C:\Modding\work\s2s\S2S FlightDiag v29`, not installed; owner: "Yes").** Log
  only. Adds: (1) "speed:" every 5 s per flyer - the movement type the game picks (FUN_1418ed290, called), its own
  forward speeds, the race's MTYP / SPED overrides as loaded, and the movement data cache; (2) completion lines for
  landing requests too, each request's type by its hash; (3) "land: path complete -> landing start" around
  FUN_141945f40 and what its own request read returns.
- **Run 53 (2026-12-19 12:19, diagnostic v29 (v28 in stale\2026-12-19_diag_v28), auto46 plugin, S2SFlight v5,
  Riverwood -Coc; clean, no crash; owner: "Yes").** Both questions answered (verified):
  - **Landing: the dragon finished its landing path 8 times in 3 minutes** (12:22:06 - 12:24:08), and every time the
    actor's current request was already another one ("DIFFERENT"), so the handler skipped the landing start: the
    landing start FUN_141945f40 was never called. 18 Ground Attack starts. The same race that kept hovers from
    starting before S2SFlight v4; its fix covers FlyHover requests only.
  - **Speed: the game uses FlyerA_Default_MT's own table** (000E66A5: 0 / 6.0 / 9.9 / 10.0 / 14.0, the cache the
    same) and our race (17000818 in this load order) has **0 speed overrides loaded**: the MTYP / SPED pair in
    S2SCreatures.esm was not taken in. Unresolved why (LarvaARace has the same pair in Starfield.esm).
  - Also: diag v27's "(hover)" tag (request +0x8a & 0x1c == 4) also marks landing requests; v29's type by hash is the
    reliable one.
- **S2SFlight v6 (built, staged in `C:\Modding\work\s2s\S2S Flight v6`, not installed; owner: "Yes").** Seventh
  patch: the fifth patch's finished-hover handling now covers FlyLand requests too (type hash FUN_140ea63d0 /
  DAT_1461eae04), for an actor in fly state 2: the handler's request check (0x14194fd57) lets the finished landing
  path count, and the landing start's own read (0x141946040) is given the finished path, as HoverStart's is. Each
  start swaps only its own kind. Log line "flyers: N landing paths finished (M already replaced, K landing starts
  given the finished path)". Everything else as v5.
- **Run 54 (2026-12-19 12:30, S2SFlight v6 (v5 in stale\2026-12-19_flight_v5), diag v29, auto46 plugin, Riverwood
  -Coc; clean, no crash; owner: "Install and run"). FIRST LANDING (verified from the logs; not seen by eye).**
  - 12:33:13 the dragon finished a landing path whose request was already replaced; v6 gave the landing start the
    finished path ("1 landing starts given the finished path"), the landing start read a [land] request and the fly
    state went 2 -> 4.
  - Skyrim's graph went through its whole landing: ST_Land (S2SSt19) -> ST_Land_Default -> _Approach (12:33:15) ->
    _TouchDown (12:33:18) -> ST_Ground -> ST_Ground_Default -> ST_Ground_Idle (_Default, _Neck) -> _Standing ->
    _Standing_Default; FlightLanding twice.
  - The dragon came down from 67 m above the player to about the player's level and by 12:33:48 stood still 94.7 m
    from them for the rest of the run (90 s), in Skyrim's standing idle.
  - Not yet right: the fly state stayed 4 (landing) to the end - Starfield never finished the landing, so no ground
    combat (no walk, bite or breath on the ground) and no take-off. Next: what ends fly state 4 in Starfield (an
    animation event from the graph, a callback, or a timer) and whether our graph sends it.
- **Frame-rate drop (2026-12-19; owner: "FPS is TANKED"):** caused by S2SFlightDiag (measured, docs/ai/optimization.md:
  160 - 260 ms stall every 5 s with it, none without). Taken out of S2S Probe; S2SFrameRate v3 added to every test.
  Runs 55 - 57 (Riverwood): 55 with diag v29 - landings at 13:11:50 and 13:12:01 (fly state 4 to the end, as run 54);
  56 without diag - no landing in 3 minutes (fly state 2 throughout). One run each: chance or the diagnostic's
  stalls changing the timing, unresolved.
- **What ends the landing (2026-12-19, decompiled by Claude, verified; owner: "Yes" to the offline trace).** Starfield
  maps graph events to code by `Meshes/Responses/*.txt` ("event : handler" lines, parsed by FUN_141ade620 with
  strtok " : "; prefix string at FUN_1401cd4a0). Starfield's actorresponse.txt (Starfield - Animations.ba2) has the
  same flight lines as Skyrim's (Skyrim - Animations.bsa): FlightTakeOff / Cruising / Hovering / Landing / Perching ->
  their handlers, **FlightLanded -> FlightLandHandler**, FlightLandEnd -> FlightLandEndHandler, FlightAction...,
  FlightCrashLandStart. The handlers' functors (vtable slot 1): FlightTakeOff FUN_141ae6900 -> fly state 1, Cruising
  FUN_141ae6920 -> 2, Hovering FUN_141ae6940 -> 3, Landing FUN_141ae6960 -> 4, Perching FUN_141ae6980 -> 5,
  **FlightLand FUN_141ae69a0 -> 0 (on the ground)**, each through FUN_1418c45e0 -> the writer FUN_141944c20;
  FlightLandEnd FUN_141ae69c0 only resets a process value (FUN_141a09630(process, 0, actor)).
  - Skyrim's graph sends FlightLanded on entering 7 states (ST_Land_Default_TouchDown and the other touch-downs). Ours
    did too, but **second**, after the S2SSt test tag we put first (auto23 onward) - and only a state's first enter
    event reaches the game (supported, 2026-12-17; run 54 again: S2SSt55 arrived, FlightLanded never set state 0). The
    tag took the first place in 37 states: FlightLanded x7, FlightTakeOff x9, FlightCruising, FlightHovering,
    FlightLanding, FlightPerching, FlightAction, HeadTrackingOff x5, IdleStop x2, WeaponDraw / Sheathe, ... were unheard.
- **Converter rule: Skyrim's enter events first (2026-12-19).** behavior_to_agx: a state keeps Skyrim's own enter
  events in Skyrim's order; the S2SSt test tag goes only on states without one; a state with one is found by its
  first event where no other state's first event is the same (report state_tags_by_event); events after the first are
  reported (enter_events_unheard). Tests: test_skyrim_state_events_and_state_tags, test_first_enter_event_is_skyrims;
  creature, Skyrim and behaviour tests pass, guard ok.
  - creatures_auto47 (57 s, not installed): 41 files differ from auto46, graphs, tables and the behaviour program
    only (S2SCreatures.esm unchanged). FlightLanded is now the first (only) enter event of all 7 touch-down states;
    still unheard: idleChairGetUp x7, idleChairSitting, MTState (second of two Skyrim events). Trade-off: 185 S2SSt
    tags (was 211; renumbered), 10 states found by their own event, 43 states in the behaviour program have no tag
    (the take-offs and touch-downs that share FlightTakeOff / FlightLanded, the kill moves...) and count as always
    active, so 30 modifier lines run on a shorter state path than before.
- **Run 58 (2026-12-19 13:58, auto47 installed (auto46's 40 files in stale\2026-12-19_creatures_before_auto47),
  S2SFlight v6, no diagnostic, S2SFrameRate v3, Riverwood -Coc; clean, no crash, no frame over 50 ms; owner: "Yes").**
  - Landed again: 14:01:12 FlightLanding (ST_Land), approach, 14:01:16 Skyrim's ground idle (ST_Ground_Default,
    ST_Ground_Idle_Default, _Standing_Default, _Neck), where it stayed to the end. Fly state 4 from 14:01:15 to the
    end (330 of 413 samples): **still never 0**.
  - **Correction (verified):** S2SBehavior's animation-event sink heard FlightLanded at 14:01:15 (with BeginLand,
    FlightLandingEffect, FlightLanding, FlightForcefulLandStart, DragonLandEffect) and at 14:01:16 FlightLandEnd,
    LandEnd, MTState, EnableBumper, weaponSheathe and the S2SSt tags - several enter events of one state reach the
    actor (ST_Ground_Default's EnableBumper and MTState both). "Only a state's first enter event reaches the game"
    is wrong for the actor's event sink (the 2026-12-17 observation was the Papyrus probe's). So the auto47 rule was
    built on a wrong cause and did not end the landing; it also cost the behaviour program 43 state tags.
  - The fly-state writer FUN_141944c20 applies any new state unconditionally (only returns early when it is already
    that state), so either FlightLandHandler did not run for the dragon (response lookup) or something set 4 again
    after it (FlightLanding was heard in the same second). Unresolved; next: log the flight handlers' calls.
- **The event-order rule undone (2026-12-19; owner: "Yes").** behavior_to_agx and its test back to before 27443056
  (the S2SSt tag first again; its comment now says the actor's sink hears every enter event). creatures_auto48 (not
  installed) is byte-identical to creatures_auto46 (diff -rq: no difference).
- **S2SFlightEvents v1 (built, staged in `C:\Modding\work\s2s\S2S FlightEvents v1`, not installed).** Log only,
  nothing per frame: each call of the flight handlers' functors (vtable slot 1 of FlightTakeOff / Cruising /
  Hovering / Landing / Perching / Land / LandEnd Handler; actor, fly state before and after) and each fly-state write
  from the writer's 13 call sites (by site; old -> asked -> new). auto_test.ps1 collects S2SFlightEvents.log.
- **Run 59 (2026-12-19 14:15, auto48 = auto46 installed (auto47's files in stale\2026-12-19_creatures_auto47_files),
  S2SFlightEvents v1, S2SFlight v6, S2SFrameRate, no diagnostic, Riverwood -Coc; clean; owner: "Yes"). Cause found
  (verified).** The flight handlers run for the dragon (FlightCruisingHandler -> writer, queued, 0 -> 2 at 14:17:35;
  12 of 13 writer sites logged, 0x1418ccce7 is not a plain call). The landing: 14:18:14 landing start 2 -> 4, ST_Land
  (FlightLanding, 4 -> 4); **14:18:17.659 FlightLandHandler and then FlightLandingHandler in the same frame; queued
  writes 4 -> 0, then 0 -> 4**; 14:18:18 FlightLandEndHandler; fly state 4 to the end. The probe heard ST_Land's
  FlightLanding at 14:18:14 and another FlightLanding right after S2SSt55 (ST_Land_Default_TouchDown) with no state of
  its own: the clip's. creature_build.with_flight_event (written for clips under Starfield's graph, which has no enter
  events) gave 131 of the dragon's own clips their state's flight event at frame 0, mtland45approach FlightLanding
  among them, so the clip repeated FlightLanding after the touch-down's FlightLanded.
- **Converter rule: no clip copy of a flight event for clips Skyrim's translated graph plays (2026-12-19).**
  with_flight_event(graph_plays=True) leaves the clip unchanged (report flight_events_from_graph); used for the own
  clips the translated graph plays (sg clip_triggers). Test: test_with_flight_event. 125 creature tests, guard ok.
  creatures_auto49 (not installed): 152 files differ from auto48 (the own clips' descriptors and the animation
  tables); 131 clips left to the graph, 22 template-slot clips keep FlightCruising (mtascend_climb, mtbankleft ...);
  the landing clip's FlightLanding is gone from the tables.
- **Run 60 (2026-12-19 14:37, auto49 installed (auto48's 151 files in stale\2026-12-19_creatures_before_auto49),
  S2SFlightEvents v1, S2SFlight v6, Riverwood -Coc; clean, no crash, no frame over 50 ms; owner: "Yes"). Not a test of
  the fix: no landing.** Fly state 2 all run (434 samples), no landing path built, no Ground Attack, combat from about
  25 s; the dragon circled 14 - 86 m from the player. FlightCruisingHandler ran once (0 -> 2) instead of about 60
  times a second in run 59: the clip copies of FlightCruising are gone. Landings so far: runs 54, 55, 58, 59 landed;
  56 and 60 did not (3 minutes each). Unresolved whether chance or whether the per-frame FlightCruising mattered.
- **Run 61 (2026-12-19 14:43, same files as run 60; clean, no frame over 50 ms; owner: "Yes").** No landing again:
  fly state 2 all run (427 samples), no landing path, FlightCruisingHandler once. Two runs in a row without a landing
  since auto49 (before: 4 of 6 landed within 3 minutes). Supported hypothesis: removing the clip copies changed the
  AI's choice to land (the per-frame FlightCruising, or another clip-borne flight event); chance is not ruled out
  (about 1 in 9 at the earlier rate). Next: log the Ground Attack node's starts and exits (event-only) to see whether
  the AI still picks it.
- **Run 62 (2026-12-19 14:51, auto49, S2SFlightEvents v2 (adds the AI: Ground Attack start / exit, crash-land
  starts, the landing path builder's result), Riverwood -Coc; clean; owner: "Yes"). Cause of the missing landings
  (verified).** The AI picked Ground Attack 3 times (14:55:16, :46, :55); each time the landing path builder returned
  NO PATH and the node exited 7 ms later. auto49's animation offsets tables had lost the dragon's own clips (flying
  table 211 -> 63 clips, root table 6 -> 0): animtables.retarget_set lists an own clip there only when it is named
  (`timed`) or carries a flight-state event (`timed_events`), and the clip copies of the flight events, removed in
  auto49, were what qualified them. The landing path builder reads the landing clips' travel from that table.
- **Fix (2026-12-19):** creature_build names the clips of Skyrim's flight states (the translated graph's clips whose
  state sends a flight event; flight_event_of) in rep table_clips.timed; creature_tables passes them to retarget_set
  as `timed`. creatures_auto50 (not installed): both offsets tables have auto48's clip paths, tags, travel and flags
  (211 / 6 clips); the only difference is the dropped Flight* event copies (CLIP_Land_Default_Approach: no
  FlightLanding, keeps FlightLandingEffect and BeginLand, 20 move keys). auto50 vs auto49: the two offsets tables and
  the report. 125 creature + 21 table tests, guard ok.
- **Run 63 (2026-12-19 14:59, auto50 tables installed (auto49's in stale\2026-12-19_creatures_before_auto50),
  S2SFlightEvents v2, S2SFlight v6, Riverwood -Coc; clean, no frame over 50 ms; owner: "Yes"). First full landing
  (verified in the logs).** 15:02:04 Ground Attack, landing path built; 15:02:20 landing start (2 -> 4);
  15:02:23 FlightLandHandler 4 -> 0 and nothing set it back (no clip FlightLanding); 15:02:24 FlightLandEnd. Then
  fly state 0, IsFlying false, speed 0 for the remaining 2 min 10 s (302 samples), and Skyrim's ground combat:
  ST_Ground_Combat_Default_Standing_Idle, weaponDraw, 8 x ST_Shout_Inhale / Exhale_Firebreath. Still open: the
  dragon stood 23.8 m above the player's spot and 5 m beside it (z 206.7 against 182.9: a rock or roof, or not on the
  ground; unresolved without a look); S2SBehavior counted 8 breaths but 0 flame shots ("waiting: pacing"); no
  take-off again in 2 minutes; a second Ground Attack while on the ground asked for a landing path (built, then NO PATH).
  Earlier "landings" (runs 54 - 59) all ended flying with fly state 4; this is the first that stays landed.
- **Run 64 (2026-12-19 15:06, same files as run 63, 4 min, the owner watching; clean; owner: "Yes").** Same landing
  (Ground Attack, path built, landing start 15:08:59 29.5 m above the ground = the approach clip's drop, touch-down
  15:09:02, fly state 0 to the end). Owner (screenshot): "the dragon started landing but stopped in the air and then
  froze, never saw breathe attack" - the dragon hangs in its landing pose above the trees. Probe, 0.4 s samples:
  during the 3.33 s approach (clip travel 29.3 m forward, 29.3 m down) it moved ~22 m forward at 6 - 10 m/s but only
  5.6 m down (212.9 -> 207.3); FlightLanded came on time with the clip, 23.5 m up; then IsFlying false, speed 0 and
  no fall. Breath: 0 breaths ("out of range"). So Starfield did not move the actor by the clip's vertical travel.
- **Verified (Skyrim - Animations.bsa, dragonbehavior.hkx):** Skyrim marks the states whose clips move the dragon
  with BSIsActiveModifier_bAnimationDriven (bIsActive0 -> bAnimationDriven) in their modifier lists: ML_Land (ST_Land,
  the whole MT_Land_State_Behavior), ML_Hover_Idle / Injured / Stagger, ML_Stagger, ML_Ground_Injure, the 9 ground
  attacks, KillMove, Mount, BleedOut2, Summon, Perch, Furniture; BHR_BleedOut1's isActive -> bAnimationDriven;
  BHR_Hover_Idle's isActive and BSIsActiveModifier_bAllowRotation -> bAllowRotation. Starfield marks graph nodes with
  flags instead (vanilla .agx: Animation Driven 159 nodes, Allow Rotation 40, Motion Driven 8); FlyerA's one clip that
  travels (power attack, 19.8 m) is Animation Driven. Our landing clip and its states had only Motion Driven.
- **Converter rule (2026-12-19):** behavior_to_agx gives a state Skyrim marks with bAnimationDriven / bAllowRotation
  (Translator._skyrim_flags: its wrapper modifiers' BSIsActiveModifiers, its machine's isActive binding) Starfield's
  "Animation Driven" / "Allow Rotation", and every state inside it (mark_skyrim_flags; a shared graph when every
  reference carries the flag). Supported hypothesis, to test in game: the flag makes Starfield move the dragon by the
  clip's travel, down included. Unhandled: BSIsActiveModifier's bInvertActive (not read; the dragon's are not
  inverted in Skyrim's use). Test: test_skyrim_animation_driven_states_get_the_flag; 21 + 125 + 261 tests, guard ok.
  creatures_auto51 (not installed): Animation Driven on 137 states, Allow Rotation on 6; 28 graph files differ from
  auto50 (mt_land_state_behavior: 30 of 38 nodes flagged).
- **Run 65 (2026-12-19 15:18, auto51 installed (auto50's 28 graph files in stale\2026-12-19_creatures_before_auto51),
  4 min, the owner watching; clean, no crash; owner: "Yes"). The landing comes down (verified in the probe).**
  Landing start 15:21:22 28.7 m above the player's height; during the 3.3 s approach the dragon dropped 24.6 m at
  20 -> 1.4 m/s, Skyrim's braking curve (run 64: 5.6 m), and touched down at 15:21:25 4.1 m above the player's height
  and 13.5 m away; fly state 0, IsFlying false to the end (433 samples, 3 min). So "Animation Driven" on the states
  makes Starfield move the dragon by the clip's travel (supported: one run). On the ground: weaponDraw, then 12 x
  ST_Ground_Combat_Default_Standing_Shout (fire-breath inhale / exhale); no bite, tail or wing attack, no move toward
  the player, no take-off in 3 min. S2SBehavior: 12 breaths, 0 flame shots ("waiting: pacing").
- **Run 65, owner's view (screenshot: the dragon standing in its ground pose with its feet above the rocks):** "it
  lands a bit above the ground here, and then sometimes plays the dragon breath animation, but there's no walking
  animation, also sometimes the flying is clunky bc the dragon doesn't lean up or down when it does the up or down
  flying anim and sometimes it goes backwards a bit". Open, in the owner's order: (1) touch-down ends a few metres up
  and nothing settles it onto the ground (probe: z held at 187.1 for 3 min); (2) no ground movement: speed 0 on the
  ground, the AI's Ground Attack node exits at touch-down (a second one gets NO PATH) and nothing walks it toward the
  player; (3) no body pitch in climbs and dives; (4) brief backward moves in flight; plus (5) no flame (0 shots).
- **After landing: the AI's own ground visit was cut off (2026-12-19, offline; agent trace, the update's code checked
  by Claude in the decompile).**
  - Verified: the Ground Attack node's update FUN_141d33410 does Skyrim's whole visit. With no path request: fly
    state 0 -> (no take-off request current, FUN_141945c00) a ground phase of random(fCombatGroundAttackTimeMin,
    Min + (Max - Min) x style+0x124) s (+0x124: CSFL ground attack time, supported; our dragon keeps csDragon's 1.0);
    in it, while the target is farther than CombatController+0x160, a ground path FUN_141e43000(actor, target,
    +0x164, 4) (the walk); when the time is up and FUN_14198be00 false and CanFly (FUN_1418db1e0) true, take-off
    FUN_1419459e0. Fly state 2 with no request: FUN_140fbed50, the node ends as a success. A request whose state
    (+0x14) leaves 1 - 4 is released; 6 ends the node as failed.
  - Supported: run 65's node ended because the landing path finished (request released) one update before the
    path-complete handler's landing start (2 ms later), with the fly state still 2. Its exit FUN_141d36d60 never takes
    off. The flight tree's Attack Sequence runs only in fly state 2 and the Flight Link is `CanFly || fly != 0`
    (constant 0, verified), so a landed dragon that can fly stays on the flight tree with nothing to run: run 65's
    3 minutes standing still.
  - Height: S2SFlight v6 lifted the foot-IK height hold only in fly states != 0; landed, the hold was back, so z stayed
    where the landing ended (4 m up) and could never follow the ground. None of Creature_Root.agx's foot-IK leg sets
    (QuadrupedA/B/C, BipedA, HexapodA, HopperA, MantidA, Terrormorph, OctopedeA; casts 0.5 - 3 m) is the dragon's.
- **S2SFlight v7 (built, staged C:\Modding\work\s2s\S2S Flight v7, not installed):** (1) the Ground Attack update
  (vtable 0x144cec1e0 slot 4) is skipped, at most 1 s, while the node's landing path has just been released and the
  actor still cruises, so the landing start comes first and the node's own ground phase and take-off follow; logged
  each second. (2) The foot-IK hold is also off for actors of a flying race (actor+0x4b0 bit 0x80) in fly state 0.
  Skyrim's measured target: on the ground 10 - 18 s, 7 - 9 m from the player, breath and 1 - 4 bites, few steps, then
  TakeOff_Vertical.
- **Run 66 (2026-12-19 15:45, S2SFlight v7 installed (v6 in stale\2026-12-19_flight_v6), auto51, 4 min, the owner
  watching; clean, no crash; owner: "Yes"). First full ground visit (verified in the logs).** Ground Attack #1
  15:47:39 -> landing start 15:47:44 (this time the node needed no wait: "waited 0 updates") -> touch-down 15:47:48
  on the ground (z 183.0 = the player's, 1.2 m from the player) -> ground combat idle, one fire-breath shout
  (15:47:53) -> 15:47:57 ST_TakeOff_Default_Ground, FlightTakeOff (0 -> 1) -> 5 s still in fly state 1 at speed 0 ->
  15:48:03 cruising (1 -> 2), the node ends; climbs away at 10 m/s. Ground time 9.5 s (Skyrim 10 - 18 s). No walk
  (it landed on the player), no bite. Then Ground Attack #2 - #6 got NO PATH; #7 (15:49:35) built a path, but the
  dragon stopped 75.6 m out and 20.3 m up at a constant position from 15:49:51 to 15:50:43 (speed variable 6) until
  the node gave up (15:50:45); #8 at the end. Open: the landing point is on the player (Skyrim: 7 - 9 m away); the
  take-off waits 5 s on the ground; a landing path that stalls in the air.
- **Take-off and landing distance (2026-12-20, offline; owner: "let's keep going").**
  - Take-off (run 66: 5 s still on the ground in fly state 1, then climbing at path speed). Verified in
    dragonbehavior.hkx: the take-off states that announce FlightTakeOff (ST_TakeOff_Default_Air, ST_TakeOff_Vertical_Air
    and the 7 perch launches) carry no bAnimationDriven / bAllowRotation binding (the only bAnimationDriven setters are
    one shared BSIsActiveModifier and BHR_BleedOut1's isActive). Supported: Skyrim's engine moves a flyer by its clip
    in take-off as in landing (MTTakeOffVertical climbs). Rule (behavior_to_agx.FLIGHT_EVENT_FLAGS): a state announcing
    FlightTakeOff or FlightLanding, and every state inside it, is Animation Driven. auto52: 146 states (auto51: 137);
    only s2s_dragon_bhr_default_bhr_takeoff.agx changes (its 9 Air / launch states).
  - Landing distance. Verified (decompile): Ground Attack's start FUN_141d32de0 asks for the landing path
    (FUN_141e61ee0(actor, ..., 0x404)) and gives it one goal, the target's position with radius = combat inventory
    (CombatController+0xa8, FUN_14102f5c0) +0x16c, then adds every other combat actor whose radius (vfunc 0x5b0) is
    over fCombatLandingAvoidActorRadius (Starfield default 1.0 m) to avoid; the target and the player are left out.
    So the landing point sits on the target unless +0x16c is large. Unresolved: +0x16c's value for our dragon and how
    it is computed (its weapon's range is the likely source). Skyrim's DragonRace unarmed reach is 256 units (3.66 m;
    GiantRace 512, NordRace 96); our race's unarmed weapon is Starfield's 001E4235 (UNWP), UNAM 3.0.
  - S2SFlightEvents v3 (staged C:\Modding\work\s2s\S2S FlightEvents v3, not installed) logs the combat inventory's
    +0x150 - +0x17c at each Ground Attack start, so one run gives the radius.
  - Landing settings defaults (Starfield.exe initialisers): fCombatLandingAvoidActorRadius 1.0, fCombatLanding
    SearchDistance 96, ZoneDistance 96, fDragonLandingZoneClearRadius 256, fFlightLandingSearchStartDist 100.
- **Run 67 (2026-12-20 01:19, auto52 take-off graph + S2SFlightEvents v3 installed (auto51's file and v2 in
  stale\2026-12-20_before_auto52), S2SFlight v7, Riverwood, 4 min, unattended; clean; owner: "Yes").** Verified in the
  logs:
  - **Take-off now animation-driven:** fly state 1 at 01:22:26, the dragon rose 30 m in 4 s (up 1.0 -> 30.4, 12 - 18
    m/s) before cruising (run 66: 5 s still, then path speed). Matches Skyrim's vertical take-off.
  - **Landing radius:** combat inventory +0x16c = **5.34**, +0x160 = +0x164 = +0x168 = 0 (+0x158 34.05, +0x15c 1.0,
    +0x170 - +0x17c 1.59 8.00 8.00 10.80). Touch-down 4.8 m from the player (run 66: 1.2 m; Skyrim 7 - 9 m). The
    walk ranges are 0, so the ground phase's walk (target farther than +0x160) would aim at the target itself.
  - One full ground visit: landing start 01:22:07 (43 m out, 29 m up; Skyrim 38 - 47 m, 22 - 28 m), touch-down
    01:22:11, weapon draw, one fire-breath shout (01:22:16), 15.5 s on the ground (Skyrim 10 - 18 s), take-off.
    No bite, no walk.
  - After take-off the dragon flew 300 - 370 m away and stayed there; the probe saw it out of combat (combat 0) in 282
    of 386 samples after 01:22:40. Only one Ground Attack in 4 minutes. Unresolved: why it leaves combat.
- **Why the dragon left combat after take-off (2026-12-20, offline; owner: "Yes").**
  - Verified (run 67 probe): after take-off the dragon flew straight and level (up 30.4 m constant) at 10 m/s from 57
    m to 220 m in 17 s; at 220 m the probe saw combat 2 (searching) from 01:22:48, and combat 0 from 01:23:25 at 297 m.
    Run 66 never went past 115 m. Skyrim's cruise: 18 - 75 m from the player (run 9).
  - Verified (decompile, FUN_141d2ea70): the flight tree's "Attack Sequence Selector" runs "Orbit Distant"
    (CombatBehaviorOrbitDistant, vtable 0x144cec530, start FUN_141d36a10 -> FUN_141d35920) when its condition
    FUN_141d2e9b0 holds (the combat area CombatController+0x138, vfunc 0x30, asked about the target; the polarity of
    the unary expression is not read), else the "Attack Sequence" (fly state 2): "Orbit" (vtable 0x144cec4d8), then
    the weighted Attack Selector (Ground Attack, Hover, Dive Bomb, Perch Attack, Flying Attack).
  - Unresolved: which step flew the dragon away. S2SFlightEvents v4 (staged C:\Modding\work\s2s\S2S FlightEvents v4,
    not installed) logs the start of Orbit Distant, Orbit, Hover, Dive Bomb, Flying Attack, Perch Attack, Takeoff,
    Search and Flee with the dragon's position and fly state.
- **Run 68 (2026-12-20 01:55, S2SFlightEvents v4 installed (v3 in stale\2026-12-20_flightevents_v3), Riverwood, 4
  min, unattended; clean; owner: "Yes"). The fly-away is a Dive Bomb (verified in the logs).** Flight-tree steps:
  Orbit 01:57:32, Perch Attack + Dive Bomb 01:57:37, Orbit 01:57:52, Hover + Ground Attack 01:57:56 (landing,
  13 s on the ground, take-off 01:58:21 - 01:58:25), Orbit 01:58:25.9, **Dive Bomb 01:58:32.8**. No Orbit Distant,
  Flee or Search start at all.
  - Dive Bomb #1 started 140 m out and 93 m up and dove straight in to 7 m (10 m/s, 15 s).
  - Dive Bomb #2 started 117 m out, 73 m up, flying away; the dragon kept flying away and climbing for 15 s (to 263 m
    out, 119 m up), turned at 01:58:47, and at that moment the probe saw combat 2 (target lost); combat 0 from
    01:59:24 to the end. So the wind-up of a dive bomb begun while flying away carries the dragon past the range at
    which it keeps the player.
  - Verified (decompile): the dive bomb's start FUN_141d302e0 builds a DiveBombPathController (vtable 0x144cec608)
    path to the target's position plus an offset that uses the combat inventory's +0x164, which is 0 for our dragon
    (run 67); settings fCombatDiveBombOffsetPercent, fCombatDiveBombSlowDownDistance (16 m). Unresolved: what sets the
    15 s fly-out (the controller's update is not read) and whether the 0 ranges matter.
  - Speeds: our cruise is 10 m/s, Skyrim's median 30 m/s (run 9), so every out-and-back takes three times as long.
- **The dive bomb, read (2026-12-20, offline; owner: "Yes").** Verified (decompile):
  - Start FUN_141d302e0: dive point = the target's position (led by FUN_141c1b3d0 when a lead-time setting allows)
    plus a sideways offset random in +-(range x fCombatDiveBombOffsetPercent), range = combat inventory +0x164;
    arrival radius = range - offset. Flying (fly state not 0 / 5): path request FUN_141e5f4d0(actor, point, 4)
    (call at 0x141d3071c); on the ground FUN_141e5f800 (0x141d30730). With our dragon's +0x164 = 0 the point is the
    player itself, radius 0.
  - DiveBombPathController (vtable 0x144cec608) only picks the follower's speed mode: 1 within
    fCombatDiveBombSlowDownDistance of the target, else 4 (slot 7 FUN_141d30140).
  - Update FUN_141c3bf60 only watches the path request: state 6 fails the node, outside 1 - 4 ends it.
  - So nothing in the dive bomb itself sends the dragon away: run 68's 15 s straight climb away from the player is the
    flight path the request got (supported hypothesis: the flight path planner's way of turning a flyer that heads
    away; dive bomb #1, begun while turning, came straight in). Unresolved: the planner's turn rule, and whether the 0
    ranges matter there.
  - The combat inventory ranges +0x160 - +0x16c (0, 0, 0, 5.34 for our dragon) now feed three things that differ from
    Skyrim: the landing radius, the ground walk, and the dive point.
- **How Skyrim gets its distances, and why ours are 0 (2026-12-20, offline; owner: "How does Skyrim do it?" / "Yes").**
  Skyrim's dragon takes every flight distance from its combat items (bite 3.66 m, breath 28.6 m): run 9's hover
  21.1 m out, landings 7 - 9 m out, never under 18.5 m in the air. Starfield runs the same flight steps (supported:
  37 of 41 classes share names; Skyrim's versions not decompiled). Ours had empty selections. Trace by agent V
  (scratch agentV/report.md); the lines marked (checked) were re-read by Claude.
  - Verified: the CombatInventory update FUN_141bb6630 writes +0x16c = the two actors' bound radii (0x141bb6820,
    checked; so 5.34 is a radius, not an item range) and +0x170 the capsule radii (0x141bb6841, checked). It builds
    +0x160 / +0x164 / +0x168 only from two selection sets (+0xf8, +0x120); both empty -> jump at 0x141bb8081 to
    0x141bb8204, the three keep the constructor's 0 (checked).
  - Verified: an item enters a set only if its range + 0x16c > +0x184 (filter FUN_141bb6590, checked). +0x184 =
    max(+0x170, FUN_141e7ee20); for an actor with vfunc 0x618 true that is flying (actor+0xf8 & 0x1c000) that is
    floored at fCombatFlightMinimumRange (DAT_145edcc18, the setting registered as "fCombatFlightMinimumRange",
    checked) = 24 m.
  - Verified: a ranged item's range (FUN_141c246f0) for an NPC whose WDMG float at 0x24 is > 0 = 0.9
    (fCombatProjectileMaxRangeMult) x the projectile's range. Vanilla Creature_Flamethrower_Projectile 003CC1E9 PROD:
    gravity 0, speed 10, **range 12.0** (checked in Starfield.esm) -> 10.8 m, the logged +0x17c. 10.8 + 5.34 < 24, so
    the flame never qualifies in flight, nothing is selected, the Action tree's equip node never runs (runs 28 - 30)
    and the ranges stay 0. Supported: vfunc 0x618 is true for the dragon (fits run 67's landed draw).
  - Melee reach = fCombatDistance (Starfield.esm: 2.0) x the weapon's melee reach x actor scale (agent V, not
    re-checked); the reach subrecord is unresolved (WMEL candidate; unarmed 001E4235 holds filler there). A 3.66 m bite
    never qualifies in flight - the same rule as Skyrim's no flying bites.
  - Converter rule (proposed): a creature's ranged attack gets its own PROJ copy with range = Skyrim range / 0.9
    (dragon breath: 28.57 / 0.9 = 31.75 m), never the shared vanilla one; its unarmed weapon gets Skyrim's reach
    (race unarmed reach 256 units = 3.66 m -> 1.83 at fCombatDistance 2). Predicted (supported): the breath qualifies in
    flight (28.6 + 5.34 > 24), +0x160 ~ 34 m, a hover band near Skyrim's 21 m, so S2SFlight's hover-ring patch and
    the plugin-forced breath may become unnecessary. Not built yet.
- **Converter rule: Skyrim's attack distances (2026-12-20, offline; owner: "Yes"). Not installed.**
  - fo4sf.creature_weapons, called from creature_build.attack_entries for every creature with a Skyrim race:
    - Breath (a profile breath whose Skyrim shout has a range, skyrim_breath.read): copies of its weapon, the weapon's
      ammo (WAM2) and the ammo's projectile (AMMO DNAM - verified: 000297F4 DNAM names 003CC1E9; the weapon names no
      projectile itself), objects 0x500 + form_slot x 4. The projectile's PROD range = Skyrim's range / 0.9; the NPC
      carries the copies instead of the vanilla pair. Dragon: S2S_Dragon_AttackProjectile range 12 -> 31.74 (AI range
      28.57 m), _AttackAmmo, _Attack.
    - Unarmed: a copy of the template race's UNWP with Skyrim's race unarmed reach (Skyrim RACE DATA float at 100;
      DragonRace 256, its flight radius 400 at 112 confirms the layout) as WMEL reach = metres / (fCombatDistance 2.0 x
      race height). Verified (Ghidra): WMEL's loader FUN_14087f8b0 stores byte / float / float / u32 at +0x10 / +0x14 /
      +0x18 / +0x1c (compare / copy FUN_14087f7e0 / 810 use the same layout), and the reach read FUN_141c172f0 uses
      +0x18 = the float at file offset 5 (1.0 on Starfield's creature unarmed weapons; 0.6 human, 1.2 Wakizashi). So
      agent V's "filler" was the float at 1, not the reach. Dragon 1.0 -> 1.83 (3.66 m); every other converted
      creature too (wolf 0.46 = 0.91 m, bears 0.89, mammoth 0.91 ...), previously 1.0 = 2 m each - untested in game.
  - Supported: the AI range of a weapon whose WDMG float at 0x24 is > 0 ignores the weapon's own max range; the rule
    refuses other weapons and falling projectiles (their range is ballistic) rather than guess.
  - S2SBehavior's breath line keeps the vanilla weapon: the plugin looks FormIDs up as written, and our copies' IDs
    carry the plugin's index 01, not its place in the load order. If the AI now breathes on its own, the plugin's
    breath may double it (to check in game).
  - creatures_auto53 (--reuse auto8 --creature dragon, 60 s): against auto52 only S2SCreatures.esm (34 new records:
    the dragon's 4, 30 other unarmed copies; 32 races' UNWP; the dragon NPC's CNTO) and the report differ.
    tests/test_creature_weapons.py (5), 107 creature tests OK, guard ok. Full suite: 3 unrelated failures (test_stance
    fails without this change too; two Windows file locks in face-fit tests).
- **Run 69 (2026-12-20 09:46, auto53 installed = the dragon's own attack copies; Riverwood, 240 s; clean, no crash;
  owner: "Yes"). Verified (logs): the AI still rates the best item 10.80 m (+0x17c) - the vanilla projectile's 0.9 x
  12, not our copy's 0.9 x 31.74.**
  - Ground Attack #1 (09:49:19, fly state 2): +0x160 / +0x164 / +0x168 = 0 / 0 / 0 (nothing selected), landed (path
    built), 29 s in Ground Attack. Ground Attack #2 (09:49:52): 16.14 / 10.74 / 10.74 (= 5.34 + 10.80: the 10.8 m item
    was selected this time), landing path NO PATH; then Flying Attack, Hover and Dive Bomb started within 12 ms; no
    further AI step; S2SBehavior shows "no combat target" from 09:50:42 to the end (152 s). One plugin breath.
  - Unresolved: why 10.8 - the NPC carries only our copies (CNTO 01000D1A / 01000D19, checked in the esm), the
    ammo copy names our projectile (DNAM). Candidates: the game resolves the item's projectile elsewhere (weapon
    ammo component +0x20 override), the inventory holds another weapon, or our PROD range field is not runtime
    +0x184. **S2SFlightEvents v5** logs, at each Ground Attack start, every combat item's weapon / ammo / override /
    projectile FormIDs, the projectile's +0x184 / +0x17c, the item's ranges and inventory +0x184 / +0x188. Staged in
    `C:\Modding\work\s2s\S2S FlightEvents v5`, not installed.
- **Runs 70 / 71 (2026-12-20 09:55 / 10:02, FlightEvents v5; 70 spoiled: never in combat, 290 m off, repeated once).
  Verified (run 71 logs): the dragon's combat items in game are the VANILLA weapons - flamethrower 000297F6 (ammo
  000297F4, projectile 003CC1E9, range 12.00, gravity 0; item max 10.80, optimal 5.40) and unarmed 001E4235 (reach
  item +0x38 2.00) - and the flight floor +0x184 is 24.00, as traced. Not our copies.**
  - **Cause (verified): S2SProbe.esm, the test probe built 2026-12-15, overrides S2S_Dragon and S2S_DragonRace with
    whole copies of that day's records** and loads after S2SCreatures.esm. So since 12-15 every converter change to
    those two records was masked in game: the race's speeds (MTYP / SPED, auto46 - why "the race speed override
    wasn't loading" and the cruise stayed 10 m/s), its flight radius (DAT2: 20 m template, not 5.71), its unarmed
    weapon, and the NPC's inventory. The probe also carried the 12-15 experiment's Flies flag (DAT2 bit 7), which the
    converter never set: every test since has flown with it.
  - Fixes (2026-12-20): the converter sets Flies itself for a race whose Skyrim race has it
    (creature_race.set_flies, creature_build.flying_races; only S2S_DragonRace, flags 0x2420400108899 = the probe's).
    `actor_probe.py --check <S2SProbe.esm> --plugin <S2SCreatures.esm>` lists overrides that no longer match (VMAD,
    the race-flags word and IDLEs allowed); auto_test.ps1 runs it first and refuses a stale probe. Tests
    (test_set_flies, test_stale).
  - creatures_auto54 = auto53 + Flies. New probe (NPC override only, from auto54): `C:\Modding\work\s2s\S2S Probe esm
    auto54\S2SProbe.esm` (749 bytes), check passes. Neither installed.
  - Earlier conclusions that may change once unmasked: cruise speed, the hover spot search (flight radius), and every
    range result since 12-15.
- **Run 72 (2026-12-20 10:18, auto54 + the probe rebuilt from it = nothing masked any more; Riverwood, 240 s; clean,
  no crash; owner: "Yes"). Verified (logs):**
  - Cruise 22.85 m/s throughout (was 10 m/s in every run since 12-15): the race speeds now reach the game.
  - In combat most of the run (combat 1: 209 probe readings, 2: 248, 0: 116), but **no flight-tree step at all**:
    no Orbit, Hover, Dive Bomb, Ground Attack (run 71: Orbit 23 s after the spawn). No breath (0, "no breath in
    cruise"), no weapon draw. Long stretches at one spot in combat 2 (157 m out for ~40 s, 222 m out for ~30 s) while
    the probe's speed stays 22.8: the old far-out stall. 120 - 250 m from the player.
  - Four things changed at once against run 71: the race speeds, the flight radius (20 -> 5.71 m), the breath copy
    (31.74 m), Skyrim's bite reach. Unresolved which stops the flight tree.
  - **Variant A** to split them: `C:\Modding\work\s2s\S2S Probe variant A\S2SProbe.esm` overrides S2S_DragonRace
    with auto54's minus MTYP / SPED and with the flight radius 20 - the 12-15 probe's race exactly, except our
    unarmed weapon (checked). So the weapons stay new, the speeds and radius old. auto_test.ps1 -AllowProbeOverride
    runs it (noted in summary.txt). Not installed.
- **Run 73 (2026-12-20 10:25, variant A = old speeds and radius, new weapons; Riverwood, 240 s; clean; owner:
  "Yes"). Verified (logs): still no flight-tree step** (combat 1 / 2 for 339 probe readings, cruise back at 9.9 m/s,
  0 breaths, no draw). So the speeds and the flight radius are not what stops the flight tree: the new weapons are.
  - **Variant B** to tell which: `C:\Modding\work\s2s\S2S Probe variant B\S2SProbe.esm` = the 12-15 probe exactly
    (race and NPC checked), except the race's unarmed weapon is ours (Skyrim's reach). If the flight steps come back,
    the 31.74 m breath copy stops them (supported guess: a ranged item that qualifies in flight sends the combat tree
    elsewhere); if not, the unarmed weapon does. Not installed.
- **Correction to runs 72 / 73 (2026-12-20; owner: "i ... went into the console and had to move the dragon because it
  got stuck in a mountain").** Verified from the probe positions: in run 73 the dragon sat still in terrain from
  10:28:38 to 10:30:14 (the player walked up to it, 121 -> 13 m; the probe paused 49 s while the console was open; then
  a 25 m move); run 72 had three stuck stretches, 85 s in all, with no one moving it. Earlier runs were stuck at most
  17 s (run 71, landed). So "in combat for minutes, no flight step" overstated it. What stands, per run: combat time
  moving freely without any flight-tree step - run 72: 107 s, run 73: 106 s; run 71: 69 s moving, Orbit 1 s after
  combat began. **Supported hypothesis** (not verified): the new weapons stop the flight tree, and the stuck dragon is
  its result (a movement that isn't the flight tree's flying into the mountain - unresolved). Variant B's run must
  count stuck time before it can decide anything.
- **Why the new weapons stop the flight tree (trace, agent X, 2026-12-20; raw outputs in the session scratchpad
  agentX/x1-x9).** Verified by Claude at instruction level: Starfield's combat Movement tree FUN_141d84110 is a sequence
  whose step "Wait for Equip" (string at 0x144cf0e38, referenced at 0x141d842ef) uses FUN_141d840c0 (referenced at
  0x141d8429e), which is true - "still busy" - while `mh = *(*(actor+0x228)+8)` has `*(u64*)(mh+0x220)` or
  `*(u32*)(mh+0x3d0)` set, or while the weapon state `actor+0xfc & 7` is 1 and FUN_141913c00(actor) is true. Agent's
  reading (supported, not rechecked): the flight tree ("Flight Link") sits after that wait, so nothing in it runs until
  the equip finishes; the Action tree equips whatever the selection set +0x120 holds, so an item that counts in flight
  (the 28.57 m breath) starts an equip and a weapon draw, and an empty set (run 71) skips both.
  - **Supported hypothesis:** the dragon's draw never finishes in the air (no draw route in its flight states), the
    Movement tree waits forever, so no Orbit / Hover / Dive / Landing - runs 72 / 73. Fits run 69 too (GA #2 stopped
    once the 10.8 m item got picked on the ground).
  - To confirm: log `actor+0xfc & 7`, mh+0x220, mh+0x3d0 and FUN_141d840c0(actor) once a second (prediction: busy the
    whole time in combat with the new weapons; not busy with the old ones).
  - Fix directions: (1) give the converted graph a draw route in its flight states, so the AI equips the breath and
    then flies (Skyrim's dragon needs no draw: its breath is a shout); (2) a plugin that counts a flyer as drawn;
    (3) keep the breath short of the 24 m flight floor = run 71 (lands, no AI breath in the air).
- **Rollback (2026-12-20, owner: "Yes, roll back").** The game has run 71's setup again: S2SCreatures.esm = auto53,
  S2SProbe.esm = the 12-15 probe (it masks the dragon's race and NPC, so vanilla weapons, 10 m/s, 20 m radius; the
  auto54 plugin and probe variant A are in stale\2026-12-20_rollback_from_auto54_variantA). auto_test.ps1 needs
  -AllowProbeOverride with it. The converter's attack rule is now `--skyrim-attacks`, off by default (test
  SkyrimAttacksDefaultTests). creatures_auto55 = the converter as it stands (Flies on, vanilla flame and unarmed, own
  speeds and 5.71 m flight radius): not installed, never run - speeds and radius with the old weapons are untested.
- **Why the dragon can't draw in flight (Claude, 2026-12-20, offline; verified from the game's files).** Starfield's
  creature roots merge the body with a graph ref to Creature_EquipUnequip ("EquipMerge": Creature_Flying node 3 =
  Merge(node 14 body, node 2 ref); Starfield - Animations.ba2). That small graph answers the draw / sheathe: on the
  event "Equip" it enters a state that sends WeaponDraw, ReadyStart, EnableBumper; on "Unequip" one sending
  WeaponSheathe, RelaxedStart, DisableBumper (no clips). Our converter put Skyrim's graph in place of EquipMerge
  itself (rig_graph: the Alive input's source), so S2S_Dragon_Flying lost it: nothing answers "Equip" in any state.
  Only Skyrim's own ST_Ground_Combat sends WeaponDraw (on enter; ST_Ground_Idle sends WeaponSheathe), which is why the
  dragon drew on the ground (run 67) and never in the air. Supported (agent Y tracing): "Equip" is what the draw
  action sends and WeaponDraw is what finishes it.
  - Converter rule (graph_fork.equip_merge_body, used by rig_graph): when the replaced node is a Merge of the body and
    the Creature_EquipUnequip ref, only the body input is replaced; the merge and the ref stay (report
    graphs.kept_equip_unequip). Test test_equip_merge_body. creatures_auto56 = auto55 + this: only
    S2S_Dragon_Flying.agx differs (Alive -> Merge(S2S_Dragon_BHR_Default ref, Creature_EquipUnequip ref)).
    creatures_auto57 = auto56 built with --skyrim-attacks (its esm = auto54's). Neither installed.
- **How a draw finishes (trace, agent Y, 2026-12-20; addresses in the session scratchpad agentY/report.md).**
  DrawWeapon FUN_141913c50(actor, 1): states 2 / 3 return at once; else it performs the draw action (default object
  +0x200) through FUN_1419aa9a0 - accepted: state 2 (drawing); refused: state 1 (want to draw), retried every actor
  update (FUN_141914020). The action is refused when the actor has no equipped WEAP, or no IDLE for it under the
  actor's graph names has an event the graph takes (no default event). What finishes the draw: the animation event
  weaponDraw -> WeaponDrawHandler (meshes\responses\actorresponse.txt) -> state 3 for any NPC, pending draw or not.
  States (Skyrim's names, supported): 0 sheathed, 1 want to draw, 2 drawing, 3 drawn, 4 want to sheathe, 5 sheathing.
  - **Verified by Claude in Starfield.esm:** IDLE Creature_Draw 000546E2 (graph Creature_Root.agx, no conditions)
    sends "Equip"; Creature_Sheathe 0003BD8C sends "Unequip". The dragon's race root is Creature_Root, so the draw
    action sends "Equip" down to S2S_Dragon_Flying - where nothing answered it until today's rule kept
    Creature_EquipUnequip (Equip -> a state sending WeaponDraw first). So with the Skyrim-range breath: the draw was
    refused -> state 1 -> Wait for Equip forever (runs 72 / 73; supported, the state was not logged). With the rule:
    "Equip" accepted -> state 2 -> WeaponDraw -> state 3 -> the Movement tree goes on to the flight tree.
  - Test install: creatures_auto57 differs from the installed mod in two files only (S2SCreatures.esm = auto54's,
    S2S_Dragon_Flying.agx); the auto54 probe (stale\2026-12-20_probe_auto54) matches it. One change against run 72.
- **Run 74 (2026-12-20 11:18, auto57 = Skyrim's attack ranges + Creature_EquipUnequip kept; Riverwood 240 s; clean;
  owner watching: "shoot straight up ... start flying ... land, no walking ... a breath attack, took off and then flew
  a little until it stopped in the sky still looking like it's trying to fly", moving extremely fast, often flicking
  left and right).** Verified (logs): **the flight tree runs again with the Skyrim ranges** - Orbit 4, Hover 3, Dive
  Bomb 3, Perch Attack 3, Flying Attack 3, Ground Attack 4 (#1 landed, 11:21:24 - 11:21:49). In game now: our breath
  copy 17000D1A (range 31.74, AI 28.57 m) and our unarmed 17000D1B; the range object's max range +0x17c 28.57, walk
  +0x160 / +0x164 10.84 (were 0 or 10.8). The graph answered the draw at combat start (weaponDraw + ReadyStart from
  Creature_EquipUnequip, 11:21:18). AI breath: none seen in the logs (S2SBehavior's own breath 1, on the ground).
  - **Two in-combat freezes in the air**: 11:21:54 - 11:23:08 (74 s, 52 m from the player, 34 m up) and 11:23:42 -
    11:24:40 (58 s, 189 m out, 157 m up), each ended only when combat dropped. Each began the same way: Ground Attack
    built a landing path, then "NO PATH", then Hover / Dive Bomb / Perch / Flying Attack started within 25 ms, then no
    step. Weapon events: on landing Skyrim's own ST_Ground_Idle sent weaponSheathe (11:21:34; it does not move
    Creature_EquipUnequip back to Unequip, so a second "Equip" may go unanswered - supported); a second weaponDraw +
    ReadyStart at 11:23:28, i.e. the second freeze came with the weapon drawn. Unresolved: whether freeze 1 is Wait for
    Equip (a refused re-draw) and what freeze 2 is.
  - **S2SBehavior weapon-log build** (staged C:\Modding\work\s2s\S2S Behavior weaponlog; not installed; the installed
    one is d92c8cd6's, 12-18 15:05, and only this logging differs): logs once a second the weapon
    state (actor+0xfc & 7) with every change, the equip queue mh+0x220, pending mh+0x3d0 and how many frames Wait for
    Equip would block. Behaviour unchanged.
- **Hover distance and the instant quit (trace, agent Z, 2026-12-20; session scratchpad agentZ/report.md, z1-z18).**
  - Verified (Claude rechecked FUN_141e80de0): a ranged item's optimal range +0x48 (FUN_141bb5350) = min(lerp(min,
    max, 0.5), min(100, rangeFromDamage(0.75))); rangeFromDamage reads the weapon's damage data: WDMG 0x04 range min,
    0x08 range max, 0x0C out-of-range multiplier m (runtime +0x14 / +0x18 / +0x34; reader FUN_14087c7f0) and returns
    rmin + (1 - t)(rmax - rmin), t = (0.75 - m) / (1 - m). Our copy kept the vanilla flamethrower's 1 / 10 / 0.5:
    1 + 0.5 x 9 = 5.50, the logged +0x48, so the hover ring was [6.8, 14.8] m. Correction to agent V: the multiplier
    that sends the NPC max range to the projectile is WDMG 0x0C, not "0x24" (creature_weapons now checks 0x0C).
  - **Converter rule:** the breath copy's falloff covers its whole range (WDMG 0x04 = 0x08 = Skyrim's range; Skyrim's
    breath has no falloff), so the optimal range is half of it: 14.29 m, ring 5.34 + 14.29 +- 4 = [15.6, 23.6] m
    (Skyrim: 21.1 m). creatures_auto58 = auto57 + this: only S2S_Dragon_Attack differs. Not installed.
  - Why Hover quits within ~10 ms (verified code, cause supported): the hover init fails only on no exterior height
    data, a hovering count >= 2, or none of 8 shuffled ring points passing line of sight; else the update fails only
    when its path fails (path state 6). No weapon, item or distance gate. Dive Bomb / Flying Attack also fail only
    through their path; Perch needs a perch (none at Riverwood). Common step: the combat path update FUN_141e20380 sets
    state 6 when the movement path manager reports status 0 / -1 for the request. Unresolved which. The installed-
    elsewhere diagnostic S2SFlightDiag v29 (log only since v24) logs the hovering count, the point search, each line
    of sight result and the hover / landing path builder results - one run tells.
  - Why nothing runs for 60 - 75 s (supported, code): Flight Repeat restarts a failed Attack Selector every frame, so
    a failed attack alone should not stop the tree; best fit is CanFly going false (the !Flight Selector then runs the
    Crash Land sequence, unhooked) or Wait for Equip. The weapon-log S2SBehavior shows the latter.
- **Run 75 (2026-12-20 12:48, creatures_auto58 = the falloff rule; S2SFlightDiag v29 and the weapon-log S2SBehavior
  installed, replaced files in stale\2026-12-20_before_auto58; Riverwood; owner watching; the player died at
  12:53:11, which the script marks "spoiled" - the 2.5 min of combat before it count).** Logs
  C:\Modding\work\s2s\tests\2026-12-20_1248_auto58_hover_diag.
  - Seen (verified, logs): weapon drawn 12:51:23 (state 0 > 2 > 3); Ground Attack #1 12:51:28, landing path built,
    touch-down 12:51:36, S2SBehavior's breath on the ground 12:51:44 (1 breath), sheathed 12:51:38 (state 0, Skyrim's
    ST_Ground_Idle), take-off 12:51:46, Orbit 12:51:51, then Perch Attack, Flying Attack and Dive Bomb start within
    16 ms at 12:51:58. No Hover was picked all run, so the new hover ring is not judged yet.
  - **The hold (owner: "rock side to side in the same spot", two shots from above):** from 12:51:58 to the death
    (70 s) the dragon's position is identical to the centimetre (2604.21 -1324.76 215.57), fly state 2, output
    velocity 0, CanFly 1, weapon state 0, wait-for-equip busy 0 (so neither Crash Land nor Wait for Equip), the flight
    path follower ran for 0 agents, and its facing changed every second (forward 0.84/-0.54, 0.67/-0.74, 0.70/-0.71):
    it turns in place, which is the rocking. No flight-tree step started after Dive Bomb.
  - Supported: the last step started stays running. Dive Bomb's update FUN_141c3bf60 fails only on path state 6 and
    ends only outside states 1 - 4, so a path request that is never served (no follower) keeps it running forever;
    run 74's two holds also began with the last step of a failed burst (Dive Bomb at 11:21:53, Perch Attack at
    11:23:41). In run 68 (all ranges 0) dives were served and flown. Unresolved: the request's state during the hold
    and why nobody follows it (planner refusal without a failure state, the new dive point / arrival radius from
    +0x164, or something else).
  - Skyrim's csDragon does pick dives (CSFL 0.36) and perches (0.5), so leaving them out is not Skyrim's behaviour.
- **Does Skyrim equip the dragon's breath like our port does? No (verified, 2026-12-20; owner: "and youre sure
  skryim equips this like youre trying to do?").**
  - Skyrim.esm: DragonRace and every EncDragon NPC carry no weapon. The breath is a shout in the spell list
    (SPLO, e.g. EncDragon01Fire: DragonFireBreathShout01 000252C0 and DragonFireBallShout01 0004DBA5; stronger dragons
    add DragonUnrelentingForceShout 00016CF0), plus an unarmed-damage spell (crDragonUnarmedDamage02..05) for the bite.
  - Skyrim trace dragon03_aggro (2026-12-18 11:05, the 10-minute run 9): the dragon breathes in the air three times
    (BeginCastVoice 11:06:55, 11:07:15, 11:07:35) before any weaponDraw. weaponDraw comes only ~4 s after each landing
    (11:07:52, 11:09:10, 11:09:54, 11:10:15, ...), weaponSheathe once (11:07:51), and the voice casts go on in flight
    after every take-off with no draw or sheathe in between. So in Skyrim "drawn" is the ground-combat stance; the
    flying breath is a voice cast that needs nothing drawn.
  - Ours: the breath is a copy of Starfield's flamethrower weapon, which the AI must equip and draw (Wait for Equip,
    the Action tree's equip node, weapon state 3) and then fire through the gun-fire gates. In run 75 the gates show
    the AI never performs the fire action (perform fire action 0/84); the only breath was S2SBehavior's forced one.
    This is a stand-in, not Skyrim's mechanism. Unresolved: whether Starfield's combat AI can cast a spell or power
    as an attack (its Starborn enemies use powers), and whether it does so in flight - that would be the faithful
    conversion of a Skyrim shout.
- **Can Starfield's combat AI cast a converted shout? Yes, with conditions (trace, agent S, 2026-12-20; session
  scratchpad agentS/report.md, s1-s26; owner: "yes").**
  - Starfield kept Skyrim's combat magic: CombatInventoryItemMagic (vtbl 0x144cd44d8, item type 4), the Magic
    behaviour tree (FUN_141d39400: Cast Immediate / Cast Concentration). Spells come from the actor's added spells and
    the NPC_ / RACE SPLO; the gate FUN_141bb59c0 takes spell type 0 (Spell) or 5 only - Power, LesserPower, Ability and
    Voice types are refused (supported: vfunc 0x410 read by agent S). The spell's equip slot (or its parent) must be in
    the race's slot list (Voice 0x025BEE's parent is AltAttackSlot2). Cost 0 always passes. Ranges use the weapon
    function FUN_141c246f0 (0.9 x the projectile range, 200 cap).
  - Verified (data, Claude): Starfield's 17 AIPower_* spells (Starborn) are such spells in the NPC_ SPLO; in vanilla
    only human NPCs carry them, no creature.
  - Verified (Claude rechecked s20 / s26): the caster releases the cast only on the anim event SpellFireLeftHand
    (DAT_145e89f90; SpellFireRightHand for the right hand) while in its ready state (== 3, release FUN_141757380).
    Before that it sets the graph bool bWantCastLeft / bWantCastRight / bWantCastVoice (FUN_1418ec580). Skyrim's
    BeginCastVoice / VoiceSpellFireHandler are not in the exe.
  - Still needed: weapon state 3 (the Equip Magic node FUN_141c88330 calls DrawWeapon; update FUN_141c404b0 needs
    state > 2), as for the weapon breath. No flight or ground check in the cast chain (agent S); whether the Action side
    runs the Magic sequence while the flight tree hovers is unresolved, and so are two blockers (mh+0x510,
    FUN_1418e46e0) and the ready timeout.
  - **The fit with Skyrim's dragon graph (verified, creatures_auto58):** the converted graph already holds Skyrim's
    voice logic in S2SBehavior's data - "BeginCastVoice if ( bWantCastVoice && bVoiceReady )" - the same variable
    name Starfield's caster sets for a Voice-slot spell; BHR_Flight_Default sends shoutStart / shoutStartFireball into
    the flight shout graph (CLIP_Flight_Shout_Inhale/Exhale_Firebreath, _Fireball), which sends shoutRelease when the
    fire comes out.
  - **Conversion plan (supported, not built):** each Skyrim breath / fireball SHOU becomes a Starfield SPEL (type 0,
    fire-and-forget, aimed, cost 0, Voice slot) firing a fire projectile with Skyrim's range, in the race's spell list;
    the graph's shoutRelease also sends SpellFireLeftHand; the flamethrower weapon copy and S2SBehavior's forced breath
    go once the cast works. One run then answers the open in-flight question.
- **Built: the shout as a cast spell (2026-12-20, offline; owner: "yes build it"). Not installed, not run.**
  - Converter rule, `--skyrim-shouts` (off by default; fo4sf.creature_spells, creature_build.shout_entries), for each
    creature whose Skyrim race breathes (skyrim_breath.read):
    - S2S_<Name>_BreathSpell / _BreathEffect: copies of the Starborn AIPower_ParticleBeam and its effect. SPIT cost
      5 -> 0, type 0, fire-and-forget, aimed, Voice slot; the effect's DATA+0x3c fires our breath projectile at
      Skyrim's range (creature_weapons.projectile_record, shared with the weapon copy).
    - The NPC lists the spell (SPLO after RNAM, as EncStarborn08 lists its 14 powers); the race's QNAM gains
      AltAttackSlot2 00136256 (the Voice slot's parent); the combat style takes Skyrim's CSGD weights (csDragon:
      melee 1, magic 10, ranged 1, shout 1, unarmed 1, staff 1).
    - S2S_<Name>_Root_ArtifactPower_Shout: an IDLE under Creature_Root_ArtifactPower_Root (0006A365), condition
      GetIsRace (69) == our race, sending Skyrim's shoutStart (the inhale) to the race's root graph. The vanilla
      Creature_Root_ArtifactPower_CastTarget (0006A366) is overridden with only its previous sibling changed, so our
      idle is tried first. Its CTDA layout matches Starfield.esm byte for byte (verified, the vanilla condition).
    - Every exhale clip that carries Skyrim's Voice_SpellFire_Event also gets SpellFireLeftHand at the same frame
      (15 clips, frame 10), the event Starfield's caster releases on.
    - S2SBehavior `breath follow <inhale states>`: it no longer decides a breath or fires the flamethrower; when the
      graph enters an inhale state (the AI's cast started it) it sends shoutRelease after 0.9 s and shoutStop after
      the stream, as Skyrim's engine did. Native test (test_behavior_program) passes; staged at
      C:\Modding\work\s2s\S2S Behavior shouts.
  - creatures_auto59 (--skyrim-attacks --skyrim-shouts): S2SCreatures.esm = auto58 + 4 new records (spell, effect,
    our idle, the CastTarget override) and 3 changed (S2S_DragonRace, S2S_Dragon, S2S_Dragon_CombatStyle); every
    other record is auto58's. The program and the 15 exhale clips differ; nothing else.
  - Build note: the --reuse folder creatures_auto8 (the other creatures' reports) is no longer on disk, so this build
    held only the dragon. The all-creatures plugin was made by merging the dragon's records into auto58's
    (round trip of auto58 through sfplugin.build is byte-exact; merged records checked one by one against their
    source). The dragon-only plugin is in stale\2026-12-20_auto59_dragon_only. Until a reuse folder exists again,
    dragon builds need this merge.
  - Unresolved, for the run: whether the combat AI runs its magic step while the flight tree hovers; the Equip Magic
    node's weapon state 3; the ready timeout against Skyrim's 0.9 s inhale; whether a Voice-slot spell plays
    ActionArtifactPower on a creature whose root graph is ours. The flamethrower weapon copy stays in the inventory
    (with --skyrim-attacks) until the cast is seen working.
- **Run 76 (2026-12-20 13:42, creatures_auto59 = the shout as a cast spell, S2SBehavior in follow mode; S2SFlightDiag
  taken out; probe plugin rebuilt (auto_test refused the stale one); replaced files in stale\2026-12-20_before_auto59;
  Riverwood, 240 s; logs C:\Modding\work\s2s\tests\2026-12-20_1341_auto59_shout_spell).**
  - Works (verified): the spell is in the AI's combat inventory, first item: S2SFlightEvents lists 17000F13 before the
    unarmed weapon and the flamethrower copy at every Ground Attack. The weapon was drawn (state 3) for ~126 s.
  - Not working: no cast. The graph never entered a shout state, and S2SBehavior counted 0 breaths ("waiting for the
    AI's cast" all run). The spell item's numbers differ from the weapon's: +0x44 80.00 and +0x48 (the optimal
    range) 0.00, where the flamethrower copy has 28.57 / 14.28. Unresolved: whether the AI ever tried a cast (magic
    tree, Request Cast, ActionArtifactPower) or never picked the spell, and what fills a magic item's ranges.
  - Against the Skyrim table: one landing (touch-down 3 m from the player; Skyrim: 7-9 m, 15 landings), 13 s on the
    ground with no breath and no bite, take-off. Then the dragon lost the player again and again and flew off to 821 m.
  - Lost behaviour (supported, one run): out of combat for 234 of 538 probe lines and 821 m at most, against 27 of
    147 / 215 m (run 75, auto58) and 121 of 502 / 271 m (auto57). Candidates: Skyrim's combat style weights (ranged
    9.99 -> 1, magic 0 -> 10) or the spell in the inventory. S2SBehavior's own forced breath is gone by design in
    follow mode.
  - Build note: the installed S2S Creatures mod holds every creature's creature_build.<name>.json, so it can be the
    --reuse folder for the next dragon build instead of the merge.
- **Why the AI did not cast (trace agent T, 2026-12-20; session scratchpad agentT/report.md, t1-t15; owner: "Roll back
  and trace"). Rolled back first: auto58, the previous S2SBehavior and probe plugin reinstalled from
  stale\2026-12-20_before_auto59 (auto59's files in stale\2026-12-20_rollback_from_auto59), S2SFlightDiag out.**
  - Verified (Claude reread t12 / t14): the caster finds its fire node by name in the actor's 3D, by casting source
    (FUN_1417455d0 on caster +0x254): 0 "NPC L MagicNode [LMag]", 1 "NPC R MagicNode [RMag]", any other (our Voice
    spell: 2) "WeaponLeft" (strings set by FUN_140039830 / 860 / 890).
  - Verified (Claude reread t11): the Magic context constructor FUN_141d3a780 gives up (FUN_140ff97d0) when the
    spell's delivery is 2 (aimed), its effect has a projectile (+0x110) and the caster's node lookup (vfunc 0x78)
    returns nothing. Supported: vfunc 0x78 is the lookup above. Then no Request Cast, no bWantCastVoice - as in run 76.
  - Verified (data): WeaponLeft is in every vanilla human skeleton.nif (10 files) and in no creature skeleton
    (quadrupeds A-C, FlyerA); our dragon's rig has "NPC Head MagicNode [Hmag]" and no WeaponLeft.
  - Verified (agent T, insns 141bb6336-638e): the logged spell-item numbers were not ranges: +0x38 is the best
    effect, +0x40 the duration, +0x44 duration x magnitude (80), +0x48 the cost (0). The ranges are at +0x4c / +0x50
    (FUN_141c246f0, from the effect's projectile: 28.57 m max). Agent T found no race, keyword or "can cast" check in
    the selection and cast path; the combat style's magic weight multiplies the spell's score and its offensive value
    is the cast chance, so both must stay above 0.
  - Rule (creature_spells.cast_nodes, with --skyrim-shouts): an empty WeaponLeft node on the bone the breath leaves
    from (Skyrim's [Hmag]), written like the ProjectileNode. creatures_auto60 (--reuse from the installed S2S
    Creatures mod, 42 creatures, no merge needed): S2SCreatures.esm byte-identical to auto59's merged one; the only
    other changed file is the dragon's body model (WeaponLeft under "NPC Head MagicNode [Hmag]"). Not installed.
- **Run 77 (2026-12-20 14:22, creatures_auto60 = the shout as a spell + WeaponLeft, follow-mode S2SBehavior, probe
  plugin to match; replaced files in stale\2026-12-20_before_auto60; Riverwood, 240 s, unattended; logs
  C:\Modding\work\s2s\tests\2026-12-20_1422_auto60_weaponleft). First breath chosen by Starfield's AI.**
  - Verified (S2SBehavior, S2SFlightEvents, probe): Orbit 14:24:28, Perch Attack + Ground Attack 14:24:33 (landing
    path built), touch-down 14:24:42 **9 m from the player** (Skyrim 7 - 9 m), then at 14:24:46 the graph entered
    ST_Shout_Inhale_Firebreath on its own - S2SBehavior in follow mode only answered (shoutRelease 14:24:47,
    ST_Shout_Exhale_Firebreath, shoutStop 14:24:49.8). Take-off 14:24:56 after 14 s on the ground (Skyrim 10 - 18 s).
    So the cast now starts (the WeaponLeft fix; supported: one breath). Unresolved: whether the spell's projectile
    left on the exhale's SpellFireLeftHand (nothing logs projectiles; no shots this run).
  - Then the hold again (as run 75): Orbit 14:25:01, Hover + Flying Attack + Dive Bomb 14:25:05; the dragon stood
    still (speed 0) 33.9 m out, 25 m up from 14:25:10 to 14:26:12; combat 2 (searching) from 14:25:25, combat 0 from
    14:26:12, then it flew off (1009 m at the end, unloaded). No breath in the air, no second landing. Combat 0 in 321
    of 566 probe lines: the combat loss of run 76 follows the hold, not only the weights (supported).
  - The summary's "probe False" was its start check timing out; the probe ran (732 lines). S2SFlightDiag.log in the
    folder is a leftover from 13:27 (the diagnostic was not installed).
- **Why the dragon freezes in mid-air (trace agent W, 2026-12-20; session scratchpad agentW/report.md, w1-w12;
  owner: "Yes, trace the freeze").**
  - Verified (Claude reread w-files): when the movement controller re-picks its agents (FUN_142738c60, mode 1, called
    from the MotionDriven graph event's handler via FUN_142738ef0) it takes the flight choice (vf 0x40, FUN_141ab7e60:
    +0xc0 = 3, the set with "Path Follower Flight") only if the character state (vf 0xe8) is 4, else the default choice
    (vf 0x38, FUN_141ab7d80: +0xc0 = 2, the ground "Path Follower" set; 7 / 8 / 0xc for its other flags).
  - Verified: S2SFlight's founding patch gives the Flying state (4) a step that commits the engine's own Floating
    request, so a flying dragon is in state 6. Vanilla flyers stay in 4 and always get set 3.
  - Verified (run 75's S2SFlightDiag): set 3 from the spawn to the landing (12:50:56), set 0 through landing and
    take-off (Animation Driven states), then set 2 from 12:51:51 (first cruise after take-off) to the end; the flight
    path follower served 1 agent per second before the landing and 0 for the rest of the run (1075 calls). So after
    the first take-off no flight path is followed: Dive Bomb's path is neither flown nor failed (its update ends only
    on path state 6 or outside 1 - 4), the dragon hangs, and the combat is lost - runs 74, 75 and 77.
  - Verified (w1): the fly-state writer FUN_141944c20 counts an actor as flying when bits 0x1c000 are neither 0 nor
    0x14000. Supported: controller +0xb8 is the actor (FUN_141ab7b70 reads its +0x4b0 & 0x80).
  - Fix, S2SFlight v8 (built, staged C:\Modding\work\s2s\S2S Flight v8, not installed): MovementControllerNPC's
    default-choice slot (0x144cc0de8, checked to hold FUN_141ab7d80) is wrapped; for a flying actor (the writer's
    rule), in the branch that would give the plain ground set (+0x5c == 2, +0xc5 / c6 / c7 clear), it calls the
    flight choice instead. Everything else calls the original. Logged each second ("agent set: N re-picks gave a
    flying actor the flight set"). The run tells: set 3 after take-off in the log, the follower serving 1 agent, the
    dragon's height moving, dives flown and finished, more landings and hovers.
  - Unresolved: why Hover and Flying Attack failed at once in the burst; the on-landing cleanup FUN_14179a2d0 runs only
    in state 4 (skipped since the founding patch; not read).
- **Run 78 (2026-12-20 14:58, S2SFlight v8 installed (v7 in stale\2026-12-20_flight_v7), auto60, Riverwood, 240 s,
  unattended; the owner's open game was closed first at their word ("Close it"); logs
  C:\Modding\work\s2s\tests\2026-12-20_1458_flight_v8_agentset). The freeze is gone (verified, logs).**
  - S2SFlight: "agent set: 1 re-picks gave a flying actor the flight set" after each take-off (6 times). No hold: both
    Dive Bombs (15:02:09, 15:02:16) were flown and ended within 3 - 7 s, each followed by Orbit.
  - Against the Skyrim table (run 9; one run of ours, so supported):
    - Landings: 7 in 3.5 min of combat (Skyrim: 15 in 10 min). Touch-down 9.1 / 12.4 / 2.0 / 9.3 / 6.1 / 4.5 / 11.9 m
      from the player (Skyrim 7 - 9 m). Ground time 9 - 14 s (Skyrim 10 - 18 s), each ending in Skyrim's take-off.
    - Breaths, all cast by Starfield's AI (S2SBehavior in follow mode only times release and stop): 5 - four on the
      ground, one in flight (15:02:18, ST_Flight_Shout_Inhale/Exhale_Firebreath while gliding). Skyrim: 19 in 10 min
      (9 hovering, 10 on the ground).
    - Combat kept: combat 1 in 510 of 562 probe lines (run 77: 133 of 566). In flight 18 - 75 m from the player in
      189 of 246 samples, closer in 8, farther in 49, at most 211 m (Skyrim 18 - 75 m). Flight speed median 25.3 m/s,
      max 28.6 (Skyrim 30 / 43).
    - Missing: hovers (Hover started at 15:00:37 and 15:02:26 and failed at once, the next start following within
      1 ms), bites on the ground, walking. Unresolved whether the spell's projectile left (nothing logs it).
- **Run 79 (2026-12-20 15:05, S2SFlight v8 + S2SFlightDiag v29 for this run only (moved out after it, to
  stale\2026-12-20_diag_v29_after_run79), auto60, Riverwood, 240 s; owner: "Yes, run it with the diagnostic"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1505_v8_hover_diag). Why Hover fails at Riverwood (verified, logs).**
  - 6 hover starts, each with hovering count 0, and each point search around the player (centre 2663 -1375 183,
    clearance 0, ring 17.62 - 25.62 m from the AI's own item ranges, bound 206.93) returned **0 candidates**, so the
    line-of-sight check never ran and the hover quit at once. S2SFlight's ring override was not needed (used in 0
    searches): the AI's ring [17.6, 25.6] m already brackets Skyrim's 21.1 m.
  - At the Whiterun test spot (2590 -807.5) the same search found 12 - 14 candidates (run 16) and hovers ran (runs
    45+). Agent Z (FUN_140bc2400): the search walks the 100 m height cells and keeps 2 m samples whose height is under
    the bound, so 0 candidates means the height data, not line of sight.
  - Verified (S2SFlightHeights.esm read): it holds 102 cell MHDTs, x -4..6, y -7..3 in the plugin frame (game minus
    +2400 m x, -700 m y): the Whiterun test cell (1, -2) has one (base 119 m); Riverwood's cell (2, -7) (plugin
    263.3 / -674.7) has none. Supported: it is one of the 19 skipped cells whose winning plugin (a town plugin) has
    another master list (flight_heights.py does not remap FormIDs). Unresolved: what height the search then reads.
  - Fix direction (the converter follow-up noted on 2026-12-15): every cell the converter writes carries Skyrim's
    flight heights - the town / terrain builders write the MHDT into their own cells - or flight_heights.py learns to
    override a town plugin's cell. Then the next Riverwood run shows candidates and hovers.
- **Flight heights for every converted cell (2026-12-20, owner: "Yes"; built offline, not installed).**
  - scripts/terrain/flight_heights.py now takes each cell's winning copy whichever plugin it comes from: FormIDs are
    translated by file name into the output's masters (the world plugin's masters and itself first, then every
    winning plugin in load order), and the world is matched by the file that owns it, not the raw FormID - the old
    builder had matched Windhelm's own worldspace cells (SkyrimWindhelm.esm, raw 01000803 = its
    SkyrimTerrainWindhelmWorld.esm) as SKY_Tamriel's (0, -2) / (1, -1). A cell field it does not know is refused,
    not guessed (fields seen in all 5,755 copies: EDID DATA XCLC XCLW XILS XCWT MHDT; only XCWT holds a FormID).
    Test: test_cells_from_plugins_with_other_masters.
  - Verified (offline): rebuilding the old area (x -4..6, y -7..3) gives 121 cells instead of 102, the 102 old ones
    and the WRLD byte-identical to the installed plugin; Riverwood (2, -7) (FO4Port.esm's copy) gets base 188 m
    (ground there 183 m in game).
  - Whole world (--cells -60 60 -50 50, 381 s): all 5,329 SKY_Tamriel cells, none skipped (5,005 from
    SkyrimTerrainTamriel.esm, 324 from 21 town plugins and FO4Port.esm); 14.1 MB; 31 masters, each loading before
    S2SFlightHeights.esm in the Default profile. Staged C:\Modding\work\s2s\S2S FlightHeights world. Same file name,
    so no MO2 change. Rebuild it after any town or terrain plugin that copies these cells is rebuilt.
- **Run 80 (2026-12-20 15:37, whole-world S2SFlightHeights.esm installed (the 102-cell one in
  stale\2026-12-20_flightheights_102cells), S2SFlight v8, auto60, S2SFlightDiag v29 for this run only (out again,
  stale\2026-12-20_diag_v29_after_run80), Riverwood, 240 s; the owner's open game closed first at their word ("Yes");
  logs C:\Modding\work\s2s\tests\2026-12-20_1537_heights_world_hover). The dragon hovers (verified, logs).**
  - Every hover start's point search found 129 - 133 candidates (run 79: 0), all 8 tried accepted, a hover path built,
    flown, and HoverStart given at its end. Three hovers in Skyrim's own animations (ST_Hover_Enter_Default, then
    ST_Hover_Idle_Default + ST_Hover_Idle_Neck): 15:40:49 - 15:41:05, 15:41:25 - 15:41:41, 15:42:51 - 15:43:08, each
    12 - 15 s still in place (fly state 3, speed 0), 33 - 37 m out horizontally and 19 m up.
  - Against the Skyrim table (one run; supported): 3 hovers and 3 landings in ~3.5 min of combat (Skyrim per 10 min:
    10 hovers, 15 landings); hover time 12 - 15 s (Skyrim ~10 s); hover distance 33 - 37 m (Skyrim 21.1 m), height
    19 m (Skyrim 8 - 21 m). 5 breaths, all cast by the AI: 2 on the ground, 3 in flight right after each hover ended -
    none while hovering (Skyrim: 9 of 19 while hovering). Combat 1 in 264 of 276 lines; frame rate ~290 fps.
  - Unresolved: why the breath comes after the hover rather than during it; why the dragon holds 33 - 37 m out when
    the chosen hover point is ~24 m out (hover 3: path end 2588.3 -1383.9, hover point 2639.0 -1377.0).
- **Why the dragon never breathes while hovering (trace agent H, 2026-12-20; scratchpad w/agentH/report.md, h1-h11;
  owner: "Yes"). Fixed in the converter, built as auto61, not installed.**
  - Verified (Claude reread h10 and decompiled 0x1418e46e0): the AI's cast start FUN_141d3d6f0 calls FUN_141d3bc70
    (0x141d3d72a), which calls FUN_1418e46e0 at 0x141d3bd6a and gives up when it returns true. FUN_1418e46e0 =
    graph flag 0x20 (with variable DisableAnimationDriven) or 0x80 (DisableAllowRotation) on the actor's graph
    (FUN_140f0c500 on actor+0x60); the node-flag table FUN_140202360 names 0x20 "Animation Driven", 0x80 "Allow
    Rotation". So Starfield's AI starts no spell cast while the graph is animation-driven or allows rotation.
  - Verified (installed auto60 graphs): s2s_dragon_bhr_default_bhr_hover_idle.agx had Animation Driven on all three
    hover-idle animations (from Skyrim's bAnimationDriven, SKYRIM_FLAG_VARIABLES); the ground idle graph, from which
    breaths do start, has none. The hover neck state (active through every hover in run 80) takes shoutStart in
    the root graph, so the graph was never the gate; nor was the weapon (run 80: one cast with weapon state 0).
  - Supported (agent H): a range gate runs first (FUN_141b67bc0 at 0x141d3d71a: target within the radii + the item's
    max range, 0.9 x 31.744 = 28.57 m, ~33.9 m in all); run 80's hovers held 37.5 - 42 m (3D) from the player, so it
    may also have refused. Next run tells; the fix for that is the hover holding short of its point.
  - Converter rule (behavior_to_agx, CAST_START_EVENTS / CAST_BLOCKING_FLAGS, mark_skyrim_flags): nodes active while
    a state can take the cast start get neither flag - the states it is taken from (and all inside), the machines
    running beside them, and the states holding them (own node only); the other states of that machine keep theirs.
    Test test_states_that_take_a_cast_get_no_blocking_flags. A first, broader version cleared the whole hover
    state including the hover-enter glide (which carries the dragon from the path end ~70 m out to the hover point);
    that build went to stale\2026-12-20_auto61_broad_rule.
  - auto61 against auto60 (verified, XML diff by node): only flags change, in 7 graphs: the hover idle layer and its
    3 animations; the perch state's node, 4 perch idle animations and their shout machines; the furniture trap idle
    (and its holders). Hover enter / exit, landing (MT_Land_State_Behavior), take-off and ground graphs unchanged;
    no other file differs.
- **Run 81 (2026-12-20 16:25, auto61's 6 changed graphs installed (auto60's in stale\2026-12-20_before_auto61),
  S2SFlight v8, whole-world flight heights, no diagnostic, Riverwood, 240 s, unattended; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1625_auto61_hover_cast). The dragon breathes while hovering (verified, logs).**
  - 5 hovers (4 complete), each with one breath in Skyrim's hover-breath states (ST_Hover_Shout_Inhale/Exhale_
    Firebreath beside ST_Hover_Idle_Default), 2 s after the hover idle began; then Hover_Exit_Default. Plus 1 breath
    on the ground after a landing and 1 in flight: 6 breaths, all AI casts.
  - Hover placement: the hover-enter glide (still animation-driven) carries the dragon from ~72 m to ~32 m (3D); it
    then holds still ~4 s (the breath), then creeps ~1.7 m/s with one short hop (Starfield's hover; with the old flag
    it stood fully still, run 80) until the exit. Horizontal 22.8 - 26.0 m, 20 - 21 m up (Skyrim: 21.1 m, 8 - 21 m;
    run 80: 33 - 37 m). The range gate agent H suspected no longer bites at ~32 m (3D).
  - Against Skyrim (one run, supported): ~3.5 min of combat gave 5 hovers / 4 hover breaths / 2 landings (Skyrim per
    10 min: 10 / 9 / 15). Combat kept (505 of 561 lines), no crash.
  - Still open: the slow creep during the hover (Skyrim hovers in place, turning); fewer landings than Skyrim; bites on
    the ground; walking; whether the flame projectile leaves the mouth (nothing logs it).
- **Ground fight: why the landed dragon never bites (2026-12-20, run 81 logs + Skyrim trace dragon03_aggro +
  agent G's Ghidra trace, report and decompiles in the session scratchpad w\agentG).**
  - Ours (verified, run 81): at land end the converted graph enters Skyrim's non-combat ground idle, whose enter event
    `weaponSheathe` puts the weapon state to 0; it stays 0 for the whole 10 s on the ground (never 1 or 2, so nothing
    asks to draw), the graph sends nothing, the dragon breathes once (a spell needs no draw) and takes off. The bite
    transitions (attackStartBite...) live only in the ground COMBAT state, which the graph enters on `equip`.
  - Skyrim (verified, dragon03_aggro): the same `weaponSheathe` at FlightLandEnd, then the AI sends `Equip` 0.7 s later
    (graph -> weaponDraw) and stays drawn for the rest of the fight; 32 attackStartBite in 10 min. So the converted
    graph is faithful; the difference is the AI's redraw.
  - Starfield (agent G, my check of FUN_141c878a0, verified): only the Equip Weapon / Equip Magic nodes call DrawWeapon
    for an NPC, and a slot's thread goes back to its equip node only when the slot's selected item changes
    (FUN_141c878a0: set-B item for the slot differs and FUN_141bb90b0 allows the switch). A graph sheathe changes no
    item, so nothing redraws. The Ground Attack node is not the blocker (it releases its action block at touch-down).
  - Unresolved: whether the bite (slot CreatureBase, range 7.17 m) is selected at all on the ground (inventory +0x184
    there is unlogged) or its Equip Weapon start fails; in flight it is filtered by the 24 m flight floor, as Skyrim's
    no-flying-bites wants. One log-only probe settles it.
  - Fix options: (1) native, Skyrim's behaviour: a flyer NPC in combat, landed, weapon state 0 -> DrawWeapon(1), which
    sends Skyrim's own `Equip` to the graph (general rule for every flying creature); (2) graph: send the in-combat
    land exit straight to ground combat (changes Skyrim's graph); then the bite selection if the probe says (a).
- **S2SFlight v9 + S2SFlightEvents v6 built (2026-12-20; owner: "Yes"; staged C:\Modding\work\s2s\S2S Flight v9 and
  S2S FlightEvents v6, not installed).**
  - S2SFlight v9 (eighth patch): in the Ground Attack node's update (already wrapped, slot 0x144cec200), an actor whose
    vtable is Actor's (0x144cb9248, so never the player), of a flying race (+0x4b0 bit 0x80), landed (fly state 0)
    with its weapon away (+0xfc & 7 = 0) gets the game's DrawWeapon(actor, 1) (FUN_141913c50, checked to be Actor
    vtable +0x9b0 at 0x144cb9bf8; the equip node's own call). Expected, as Skyrim: weapon state 0 -> 2 -> 3, the graph
    hears Equip -> ground combat state, bites possible. Logs "ground attack: N draws asked ... (M started drawing)".
    (Checked on the way: CommonLibSF's Actor::IsInCombat index does not match 1.16.244's primary Actor vtable slot,
    FUN_1419836e0 there is not a getter, so it is not used.)
  - S2SFlightEvents v6 (log only): "ai: Equip Weapon start" for flyers (slot 0x144cddda8 -> FUN_141c40460) with the
    weapon state before / after; "ground:" lines every 0.5 s while a Ground Attack runs and its actor is landed:
    weapon state, action blocks, +0x184 / +0x170 / +0x178, sets A and B (items, slot masks, scores, reach), the
    AI-equipped list. Answers whether the bite is chosen on the ground (agent G's case a) or its equip fails (case b).
- **Run 82 (2026-12-20 17:14, S2SFlight v9 + S2SFlightEvents v6 installed (v8 / v5 in stale\2026-12-20_before_flight_v9),
  auto61, Riverwood, 240 s, unattended; owner closed their Starfield: "Yes, close it"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1714_v9_redraw_ground).**
  - Redraw works (verified): 5 landings, after each "1 draws asked ... (1 started drawing)"; the graph heard
    weaponDraw and entered Skyrim's ground COMBAT state (ST_Ground_Combat_Default_Standing_Idle) 1 s after touch-down
    in all 5 (run 81: the non-combat idle, never left). As Skyrim's Equip -> weaponDraw after its land end.
  - The bite is chosen on the ground (verified, "ground:" lines): +0x184 drops from 24.00 (flight floor) to 1.98 at
    touch-down; sets A and B then hold the bite 17000D1B (slot 0001, reach 3.66, score 5.46) next to the breath item
    17000F13 and the flame copy 17000D1A; the AI-equipped list has 3 items; Equip Weapon starts once per touch-down.
    Agent G's case (a) is ruled out.
  - Still no bite: no attackStart event in any log. In 3 of 5 ground visits the graph went to
    ST_Ground_Combat_Default_Standing_Shout + ST_Shout_Inhale_Firebreath (S2SSt193) 1 - 2 s after landing and stayed
    in the inhale 10 - 33 s, to take-off: no release, no exhale, S2SBehavior "0 breaths" on the ground (run 81's
    ground breath from the non-combat idle did release). The other 2 visits idled ~13 s in Standing_Idle.
  - Flight unchanged: 2 hover breaths (inhale -> exhale), 2 breath hits on the player (weapon 17000F13).
  - Open (unresolved): why the ground-combat breath never releases (Skyrim: shoutStart -> shoutRelease 1.2 s later);
    whether the AI asks the graph for an attack at all on the ground (no Starfield log shows events sent to the
    graph and refused, as the Skyrim trace's "to graph <- X -> refused" does).
- **Run 83 (2026-12-20 17:26, S2SFlightEvents v7 (events sent to flying-race actors' graphs, v6 in
  stale\2026-12-20_before_flightevents_v7), otherwise as run 82; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1726_events_v7_ground).** Verified from the log:
  - The AI never sends shoutRelease (anywhere). Its breath is shoutStart only (7 accepted: 4 hovering, 2 cruising,
    1 landed); S2SBehavior times the release when it sees an inhale state (breath "follow").
  - Ground breath stuck (cause verified): Skyrim's dragon graph uses one shout sub-graph (machine BHR_Shout) from
    four states - ground idle and ground combat, standing and neck. The program file gave a machine only the first
    parent the walk met (skyrim_expressions.extract's setdefault), so in ground combat S2SBehavior's state_active saw
    ST_Shout_Inhale_Firebreath as inactive, never released, and the graph sat in the inhale until take-off.
  - No bite: the AI never sent a melee attack event on the ground. Landed 2 - 6 m from the player, it fired the flame
    copy instead (FireSingleStart_Mouth1, refused by the graph, 77 times in one 10 s visit), as in the air. The flame
    copy (17000D1A) is our stopgap, not Skyrim's (Skyrim's breath is a shout only).
- **Fix: machines under several states (2026-12-20; owner: "Yes").** skyrim_expressions records every parent
  ("parents"), the program line is `machine NAME A|B|... start`, and S2SBehavior (build 2026-12-20b) treats a
  state as active when its machine is in it under any active parent. Tests: test_skyrim_expressions (6 OK, new
  test_machine_under_two_states_keeps_both_parents), test_behavior_program (C++, new test_two_parents, all passed;
  the rebuilt dragon program loads, flight results identical to the installed one). Dragon rebuild
  C:\Modding\work\s2s\creatures_auto62: only S2S_DragonRace.txt / .json differ from the installed auto61; five machines
  gain parents (BHR_Shout: 4; BHR_Ground_Locomotion: the ground combat locomotion too, which matters for walking).
  Staged: C:\Modding\work\s2s\S2S Behavior 2026-12-20b. Not installed.
- **Run 84 (2026-12-20 17:39, S2SBehavior 2026-12-20b + auto62's program (old ones in
  stale\2026-12-20_before_behavior_b), otherwise as run 83; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1739_behavior_b_parents).** The ground breath completes (verified).
  - 5 landings, all into Skyrim's ground combat state; in 2 of them the AI breathed (shoutStart, landed) and the graph
    ran inhale -> exhale -> back to Standing_Idle within ~4 s (run 82 / 83: stuck in the inhale until take-off).
  - 5 breaths in all, each released by S2SBehavior (5 shoutRelease accepted): 2 on the ground, 1 hovering, 2 in flight.
  - Still no bite and no walking: no melee attack event; on the ground the AI fired the flame copy 10 times
    (FireSingleStart_Mouth1, refused). The dragon stood still (speed 0) at 8 m and 1 m in two visits; one visit
    landed 56 m out. Combat 486 of 555 lines, no crash.
- **Run 85 (2026-12-20 17:52, creatures_auto63 = no breath weapon carried (rule drop_breath_weapons, commit a0e9ce9c;
  old plugin and probe in stale\2026-12-20_before_auto63), the probe rebuilt from it (C:\Modding\work\s2s\S2S Probe esm
  auto63, check passes; the installed probe script kept: it differs only in its compile stamp); owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1752_auto63_no_breath_weapon).** Verified from the logs:
  - Nothing lost without the weapon: 5 landings, 2 hovers each with a breath, 4 of 5 ground visits with a complete
    breath, 6 breaths; combat 518 of 542 lines. No FireSingleStart_Mouth1 any more.
  - Touch-down now 7.7 - 8.4 m from the player in every visit (Skyrim: 7 - 9 m; runs 82 - 84: 1 - 8 m). The landing
    radius no longer comes from the weapon copy.
  - On the ground the AI's sets hold the breath spell 17000F13 and the bite 17000D1B (reach 3.66; + radii 5.34 = 9.0 m),
    Equip Weapon starts once per touch-down; the dragon stands (speed 0) at ~8 m.
  - Still no bite: no melee attack event reaches the graph at all. Skyrim's dragon bit standing still at 6.9 - 8.7 m
    (trace dragon03_aggro: attackStartBite accepted at those distances). Unresolved: what Starfield needs for a
    creature's melee attack to reach its graph (race attack data -> attack action -> IDLE -> event?) and what the
    converter writes for it.
- **Why no melee attack reaches the graph (2026-12-20, agent M's Ghidra trace; report and decompiles in the session
  scratchpad w\agentM; my checks marked).**
  - Cause (verified, my check): the installed S2S_DragonRace has no attack data (no ATKD / ATKE / ATKW; UNWP only).
    The profile's breath has "melee": false, so creature_race.set_ranged_slot strips the template's attacks (written
    2026-12-14: "they froze it for 3 s in the air"). The NPC has no ATKR, so the attack map (race +0x240) is empty.
  - Chain (agent M, V; my checks marked): the melee tree runs (Ready Melee Weapon -> the InitializeMeleeGraph events
    seen), its Attack node (CombatBehaviorAttack, start FUN_141d43fd0) needs the picker FUN_141d42350, which returns
    null when the controller's max reach +0x84 < 0 (checked: 0x141d42350 line `if (*(float*)(ctl+0x84) < 0.0)
    return 0`); the list builder FUN_141d436e0 resets +0x80 / +0x84 to -FLT_MAX (checked: 0xff7fffff) and only
    attacks with hit-frame data raise it (FUN_141d3e850). No attacks -> nothing picked -> no action, no event.
  - What attack data must satisfy (agent M; checked: the name filter): the hit data comes from the race graph's
    AnimEventInfo records; the collector FUN_140632460 keeps only events whose name starts with "melee" or
    "syncAttack" (checked: _strnicmp "melee" 5 / "syncAttack" 10), so Skyrim's attackStartBite can't be an ATKE as is;
    the record's clip must carry a HitFrame event (else hit time 0, skipped); ATKW empty or the item's slot
    (CreatureBase for the bite). No IDLE needed (S): the ATKE event is sent as is (FUN_141b70050 +0x30).
  - Flight stays bite-free without the old removal (verified earlier): in the air the item filter's 24 m floor drops
    the bite (7.17 m), so the attack data can't fire there.
- **Melee attacks converted (2026-12-20, owner: "Yes"; creatures_auto64, built, not installed).** New rule
  (fo4sf.creature_melee, creature_build melee_entries / rename_behavior_events / graph_clip_events_into, creature_tables
  write_event_info, animtables HIT_EVENTS; tests test_creature_melee, test_animtables):
  - A creature that plays its Skyrim graph gets its Skyrim race's attacks (ATKD / ATKE) as race attack data, replacing
    the template's (kept even where the breath spec drops the template's in flight). ATKD keeps Skyrim's layout +
    one 0 float (supported: vanilla Left90 / Right90 carry -90 / 90 at float 4, Skyrim's attack angle); Skyrim FormIDs
    and flags cleared; ATKW = the unarmed weapon's ETYP (CreatureBase 0029EAEC, as FlyerA's MeleeAttack01).
  - Event names: attackStartBite -> MeleeAttackStartBite (the hit-data collector keeps only melee* / syncAttack*),
    renamed in the Skyrim behaviour before translation, so graph, registry and program agree.
  - Each attack's AnimEventInfo record (race graph Creature_Flying.agx) names the clip the graph starts on it
    (CLIP_Ground_Combat_Attack_Bite ...); those clips get a timing line with vanilla's attack-clip flags 0x400030 and
    their HitFrame.
  - Found on the way (verified, descriptors): Skyrim graph clips copied from a template descriptor without hit events
    (idle_flavor01) lost Skyrim's HitFrame / PreHitFrame / WeaponSwing and FootLeft / FootRight; now added
    (bite HitFrame 47 of 91 = 1.57 s, Skyrim's trace: HitFrame 1.6 s after attackStartBite). Walking, turning and
    furniture clips now carry foot events too.
  - auto64 vs installed: S2SCreatures.esm changes only S2S_DragonRace (8 attacks, angles 0 / +-25 bite, +-90 wing,
    +-135 / 180 tail); 21 clip descriptors, the offsets table (+22 tags), the event-info file (+8 records), the event
    registry and the ground graph differ. Probe still matches.
  - Unresolved: HitFrame payload (vanilla FlyerA's is "2", ours empty); meaning of offsets flags 0x10 / 0x20; whether
    the hit then lands damage (actorresponse HitFrame handler, not traced).
- **Run 86 (2026-12-20 18:45, creatures_auto64 = Skyrim's melee attacks installed (backup
  stale\2026-12-20_before_auto64, 26 files); Riverwood 240 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1845_auto64_melee). Verified from the logs; single run (supported for the
  counts):**
  - Still no melee attack event to the graph (no MeleeAttackStart*). No crash; combat 501 of 557 lines.
  - 7 landings (run 85: 5), 1 hover with a breath (2), 1 ground breath in 7 visits (4 of 5), 2 breaths in all (6).
  - On the ground the AI-equipped list held the bite alone in 18 of 129 snapshots (run 85: most of them) and the
    spell plus an empty entry in 104; the one visit with the bite equipped stood 10.5 m from the player (the bite
    reaches ~9.0 m), and the dragon did not walk closer. Target distance (+0x178, supported) per visit 4.5, 10.5, 10.1,
    22, 4.7, 3.0 m.
  - Unresolved: whether the attack picker sees the new attacks now (its list count / +0x84); the fewer ground breaths
    may be chance or the attack data taking the AI's ground turn. Next: log the picker (FUN_141d42350) - the probe
    agent M wrote down.
- **Run 87 (2026-12-20 19:00, auto64 + S2SFlightEvents v8 = the attack picker logged (commit 207f2394; v7 in
  stale\2026-12-20_before_flightevents_v8); Riverwood 240 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1900_auto64_picker). Verified from the logs:**
  - The melee Attack node runs: the picker was called 105 times from its attack-start site (0 from the other two)
    and picked nothing every time, the controller's +0x80 / +0x84 at -FLT_MAX: no attack had hit data.
  - 3 landings, 7 breaths (shoutStart accepted 7 times), hover breaths seen again - run 86's low breath count was
    chance (supported), not the attack data.
  - Cause (supported, by run 26's precedent and the data): the race graph's ClipGeneratorData
    (clipgeneratordata\1848208465.txt, Creature_Flying) lists only vanilla clip names; ours were never added, so the
    clip lookup of each attack's AnimEventInfo record found no clip and no HitFrame.
  - Format (verified, all 45 shipped files read byte for byte): an entry's 18 fixed bytes end in a u32 event count,
    then per event its name and 5 bytes (all 248 shipped: f32 0.0 and a byte 1; AttackEnd on every melee clip).
    clipgendata reads it now; creature_tables.write_attack_clip_names adds our attack clips with the table's own
    melee entry tail. creatures_auto65 = auto64 + that file (only change; 32 shipped entries kept).
- **Run 88 (2026-12-20 19:14, auto65 = + the race graph's clip-name table with our attack clips; Riverwood 240 s;
  owner: "Yes"; logs C:\Modding\work\s2s\tests\2026-12-20_1914_auto65_clipnames). Verified from the logs: THE DRAGON
  BITES.**
  - The picker now has hit data (+0x84 3.66 = the bite's reach) and picked 24 times in 237 calls; the graph accepted
    22 attacks (bite left 8, bite right 7, wing left 4, wing right 3), all landed (fly state 0). 14 attack states
    played across 4 of 5 ground visits (2, 4, 5, 0, 3 per visit; Skyrim: 1 - 4 bites per landing), Skyrim's clips
    (ST_Ground_Combat_Attack_Bite / _Left / _Right, Wing_Left / Right); the graph heard their HitFrame (48 lines).
    Attacks at 5.5 m (Skyrim 6.9 - 8.7). The refused ones are the AI repeating its request mid-attack, and 15
    bite requests during take-off (fly state 1), all refused: none in flight.
  - Ground visits 15 - 16 s (Skyrim 10 - 18 s). 5 landings, 3 breaths (one hover, one in flight, one on the
    ground; 3 shoutStart refused on the ground mid-attack). Combat 506 of 555 lines, no crash.
  - Unresolved: whether the hits damage (the test runs in god mode; no health logged); tail attacks never chosen
    (the player was never behind it); fewer ground breaths than Skyrim (1 of 5 visits).
- **Ground walking trace (2026-12-20, offline, owner: "Yes, trace the ground walking"):**
  - Skyrim (trace dragon03_aggro, verified): the landed dragon mostly stands (moving in 22 of 260 landed samples). On
    6 of its landings the engine sent moveStart and moveStop 17 ms apart, the graph answered TurnLeft / turnStop, and
    the dragon stepped ~2 m closer (9 m -> 7 m at ~2 m/s) while turning to face the player. Its other moveStarts
    came mid-attack and were refused. So Skyrim's "walking" is a turn-and-step after touch-down, not walking around.
  - Ours (run 88, verified): moving in 1 of 215 landed samples; the graph never entered a move or turn state.
  - Graph side (verified): Skyrim's converted ground graph (BHR_Ground_Combat_Default) leaves its standing idle only
    on the events moveStart, turnLeft, turnRight (and shouts); turnStop / moveStop bring it back. Starfield's engine
    sends none of them: 0 uses of moveStart / moveStop / turnLeft / turnRight / turnStop in all 347 vanilla graphs,
    0 received by our dragon in run 88. Starfield's creature graphs walk on a variable instead (blend tree with
    "Desired Speed Var" Speed over Idle / Walk / Run, creature_nonstrafing_idlelocomotion.agx) and turn in place on
    variables (ActiveTurnInPlace, NPCHeading / NPCHeadingOffset, "Is Using Code Driven Rotation",
    creature_idleturning.agx).
  - Engine side (supported): Starfield never asked the landed dragon to move: the graph's Speed (read by S2SBehavior
    as TargetSpeed) was 0.0 in all 91 landed seconds. Whether it asks it to turn is unresolved (no heading logged).
  - So two gaps: (1) Skyrim's graph needs move / turn events Starfield never sends - a converter rule can raise them
    from the variables Starfield does write (S2SBehavior's program already raises events from conditions, e.g.
    FlightCruiseToFeatherStop); (2) Starfield's ground-attack AI gives no move speed, so the step-in would not happen
    even then. Ours touches down at 5.5 m, already inside Skyrim's 7 m, so the turn matters more than the step.
- **Facing values Starfield gives a creature's graph (2026-12-20, offline, Ghidra; owner: "Yes"):**
  - Verified (decompile): no move or turn events; per-frame data channels instead. FUN_140b92d60 (TESObjectREFR)
    builds Speed (global 0x145e8a040), Direction (0x145e8a0a0), the vertical direction (0x145e8a0a8) and TurnDelta
    (0x145e8a048); FUN_1418ef9b0 (Actor) adds Pitch, PitchDelta, Roll, TurnDeltaSmoothed, SpeedSmoothed, TimeDelta,
    weapon speeds, bCCSupport / bCCOnStairs / fCCNormDotUp, iWantBlock, BoneWeightsAction. The movement update
    FUN_1412af0e0 writes NPCHeadingOffset (0 unless the actor's virtual +0x610 says otherwise) and NPCHeading = heading
    + offset straight into the graph (FUN_140f0a450 on actor+0x60).
  - Skyrim's engine never sent the dragon a turn event either (trace dragon03_aggro: only moveStart / moveStop, 6 of
    each accepted on the ground). Its TurnLeft / turnStop came out of its own graph: moveStart put it into
    BHR_Ground_Locomotion, a blend on Direction over CLIP_Ground_Locomotion_Forward / _Forward_TurnLeft /
    _Forward_TurnRight / _Backward, and that clip turned and stepped it ~2 m.
  - Our converted locomotion blend reads Direction, a channel Starfield fills, so only the trigger is missing: Skyrim's
    engine sends moveStart when the actor starts moving and moveStop when it stops. S2SBehavior's program can raise
    them from Speed / TurnDelta (it already reads both). Speed was 0 in all 91 landed seconds of run 88; TurnDelta,
    Direction and NPCHeadingOffset while landed are unresolved (not logged).
- **Run 89 (2026-12-20 19:52, auto65 + S2SBehavior 2026-12-20c = facing log; Riverwood 240 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_1952_auto65_facing; 2026-12-20b in stale\2026-12-20_before_behavior_20c).
  Verified from the logs:**
  - Starfield never asks the landed dragon to move: Speed 0.00 and Direction 0.00 in every landed second.
  - It does turn it, by code: the dragon touched down 60 - 91 degrees off the player each time. In the standing idle
    Starfield then set NPCHeadingOffset to the remaining angle (-1.29, -1.41, -1.59, +1.05, +1.70 rad) and the facing
    error went to 0 within a second (TurnDeltaSmoothed spiking to 40 - 56): a code-driven turn with no turn clip
    (vanilla turn nodes carry "Is Using Code Driven Rotation"). It happened only from the standing idle; through a
    chain of attacks it stayed 81 degrees off for 20 s (19:56:17 - :38), while the attack picker chose the matching
    side attacks (Tail_Left, Bite_Left, Wing_Left with the player at -81) - Skyrim's attack angles at work.
  - TurnDelta is "none" in all 241 lines: our graph has no TurnDelta variable (Starfield graph variables exist only
    where a node names one; the converted cruise blend names TurnDeltaSmoothed instead), so S2SBehavior's TurnDelta
    input - Skyrim's flight banking model - reads nothing. PitchDelta is likely the same (not logged); a lead for the
    owner's "doesn't lean up or down" (supported, unchecked).
  - 5 landings, 19 attacks accepted (bites, wing and tail attacks), 4 breaths, no crash.
  - So for the ground: no walk request exists to translate; the turn exists but snaps. Skyrim turns with a clip
    (moveStart into its locomotion blend, which emitted TurnLeft and stepped ~2 m).
- **Move events from Starfield's values (2026-12-20, converter rule; owner: "Yes"):** a converted Skyrim graph that
  takes moveStart and moveStop gets them from S2SBehavior: one always-live modifier (skyrim_expressions.move_lines)
  reads the Speed channel and NPCHeadingOffset, counts the creature as moving above 0.1 m/s or 20 degrees still to
  turn (chosen; Skyrim's own thresholds unknown), and raises moveStart when that turns true and moveStop when it
  turns false. Only the dragon's three ground graphs take these events, so in flight they are refused. Expected:
  when Starfield snaps the landed dragon round (run 89), the graph goes into Skyrim's walking blend and plays its
  turn / step clips instead of standing still while the body rotates. creatures_auto66 = auto65 + this (only the
  S2SBehavior program differs: 3 vars, 2 inputs, 1 modifier).
- **Run 90 (2026-12-20 20:08, auto66 = the move-event rule; Riverwood 240 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_2008_auto66_moveevents; auto65's program in stale\2026-12-20_before_auto66).
  Verified from the logs: A REGRESSION.**
  - The graph took the events (63 moveStart, 61 moveStop accepted) and played Skyrim's walking blend
    (ST_Ground_Locomotion_Forward), but they flickered: NPCHeadingOffset swings within each second (-0.23 .. 2.79 at
    the last landing), so "moving" flipped and S2SBehavior sent moveStart / moveStop about once a second each (its
    1 s repeat gate), the graph flipping between the standing idle and the walking blend.
  - The last landing (20:13:37, 28 m from the player) stuck: no position change for 63 s, facing 135 - 160 degrees
    away the whole time, to the end of the run. Starfield's turn never finished.
  - No attack was accepted (run 88: 22, run 89: 19): 9 requests with the weapon drawn refused during the first
    landing while the graph flipped; on landings 2 and 3 the weapon was away (weapon state 0) and the requests were
    refused (that part may be chance: S2SFlight's redraw asked once). 2 breaths, 4 landings.
  - Skyrim does it differently (trace dragon03_aggro): moveStart and moveStop arrive together, 17 ms apart, once
    per move - a pulse that starts the turn-and-step clip, not a held "moving" state. A better rule: one
    moveStart + moveStop pulse when Starfield starts a turn of more than 20 degrees from the standing idle, not
    again until the turn is done.
- **Rolled back, and Skyrim's own turn rule fed instead (2026-12-20; owner: "Yes"):** auto65's program is back in
  the game (auto66's in stale\2026-12-20_rollback_auto66). Reading the program again: Skyrim's ground graph turns by
  its own expression modifier EEM_Turn (ST_Ground_Default, enabled): turnLeft while TurnDelta > TurnMin (0.1),
  turnRight below -TurnMin, turnStop once within it - into BHR_Ground_Combat_Default_Standing's Turn_Left / Turn_Right
  states (CLIP_Ground_Standing_Turn_Left / _Right). Its move rule EEM_Move is disabled in Skyrim (the engine sends
  moveStart). The trace's "graph -> TurnLeft" was that rule. Our program has had it all along, but its TurnDelta
  input read a variable the graph lacks, so it never fired. Now TurnDelta reads NPCHeadingOffset x -1 (Skyrim's
  turnLeft test wants positive for left; Starfield's offset was negative with the target on the left, run 89;
  sign supported, unchecked in game). The held move rule is off (kept in skyrim_expressions.move_lines for
  reference). creatures_auto67 = auto65 + that one input line.
- **Run 91 (2026-12-20 20:36, auto67 = Skyrim's turn rule fed from NPCHeadingOffset; Riverwood 240 s; owner: "Yes";
  logs C:\Modding\work\s2s\tests\2026-12-20_2036_auto67_turnrule; auto65's program in stale\2026-12-20_before_auto67).
  Verified from the logs:**
  - The turn rule fires the right way: at 20:41:20, the player 19 degrees to the right (NPCHeadingOffset +0.34),
    EEM_Turn sent turnRight, the graph took it and entered ST_Ground_Combat_Default_Standing_Turn_Right_State
    (S2SSt198, FootFront heard), then turnStop in the same second back to the standing idle, and the next bite
    followed. The sign (TurnDelta = -NPCHeadingOffset) is right in this one case (supported).
  - The clip is cut short: Starfield finishes its code turn in under a second, the offset drops below TurnMin and
    turnStop follows at once. In Skyrim the turn clip turns the dragon, so TurnDelta stays until it has.
  - Only one turn chance: both landings touched down about 20 degrees off and went straight into attacks (Starfield
    sets the offset only from the standing idle). One more turnRight was sent at take-off and refused.
  - No flicker, no stuck dragon, no crash: 2 landings, 11 attacks accepted, 6 breaths.
- **Run 92 (2026-12-20 20:49, auto68 = turn hold 1.33 s; Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_2049_auto68_turnhold_10min; auto67's program in stale\2026-12-20_before_auto68).
  Verified from the logs, against Skyrim's 10 minutes (run 9):**
  - Turns: 20 turn events sent, 10 taken; the graph entered Standing_Turn_Left / _Right_State 10 times, each the
    right way (target -90 -> turnLeft, +93 -> turnRight). A turn mostly lasts under a second: the AI's next attack
    takes the graph out of the turn state (Skyrim's graph allows it), with the facing error gone (-90 -> +4 degrees
    within 2 s). Standing idle seconds facing more than 45 degrees off: 1 of 9.
  - Landings 9 (Skyrim 15); hovers 9 (Skyrim 10), with 9 hover breaths (Skyrim 9); ground breaths 2 (Skyrim 10);
    flight breaths 2; shoutStart accepted 13 (Skyrim 19 breaths).
  - Attacks accepted 35 (Skyrim 32 bites): bite 3, bite left 5, bite right 7, tail left 6, wing left 7, wing right 7.
    None in flight.
  - Combat 1306 of 1363 probe lines; never moved while landed (262 of 262 landed samples still); no crash.
- **Why the landed dragon never walks (2026-12-20, offline after run 92; owner: "It needs to be able to walk").**
  - Verified (decompile + instructions, FUN_141d33410 at 0x141d336c9 - 0x141d33760): in the Ground Attack node's ground
    phase, with no path of its own, the AI compares the squared distance to the target with the combat inventory's
    +0x160 squared (inventory = FUN_14102f5c0, combat context +0xa8) and, when farther, asks for a ground path
    FUN_141e43000(actor, target, +0x164, 4) (fly state 0 -> FUN_141e5ff30). That is its only walk.
  - Verified (run 92 log, "ai: Ground Attack start"): +0x160 = +0x164 = **21.62 m** (from the breath's range). The test
    player stands 5 - 8 m from where the dragon lands, so the walk never triggers. Run 92's five full landings kept the
    node from touch-down to its own take-off (12 - 16 s), so the walk step was live each time.
  - Run 90's 28 m landing did not walk because that node had already ended 3 s before touch-down (then Orbit / Hover
    in fly state 0).
  - Skyrim's ground graph walks only on moveStart / moveStop (ST_Ground_Locomotion_Forward; run 90 showed it plays),
    which Starfield never sends.
  - Unresolved: the walk speed. Skyrim's Dragon_Default_MT forward walk is 384 units/s = 5.5 m/s. Our race's speed pair
    FlyerA_Default_MT has forward walk 17.1, run 28.6 (the flight cruise); which column a ground path uses is not known.
- **Walk build (2026-12-20, auto69; built, not installed):**
  - Converter: moveStart / moveStop again (SX.move_lines, now on), raised from Speed > 0.1 m/s **and fly state 0**
    only (run 90 also used the heading offset, flickered, and its take-off state took a moveStart).
  - S2SBehavior 2026-12-20d: new program input `fly_state` (actor +0xf8 >> 14 & 7). Staged in
    C:\Modding\work\s2s\S2SBehavior 2026-12-20d.
  - Probe (S2S_ActorProbe.psc, compiled to C:\Modding\work\s2s\probe_walkcheck\Scripts): "walk check" - 3 s after
    each touch-down of a creature that has flown, the player is moved 40 m away from it, at most 4 times a run, so
    the AI's walk step has a reason to run. The probe plugin itself is unchanged.
  - Only S2S_DragonRace.txt differs from the installed mod (3 vars, 2 inputs, the move modifier).
- **Run 93 (2026-12-20 21:19, auto69 + S2SBehavior 2026-12-20d + the walk-check probe; Riverwood 600 s; owner:
  "Install and run"; logs C:\Modding\work\s2s\tests\2026-12-20_2119_auto69_walk_10min; the replaced files in
  stale\2026-12-20_before_auto69). SPOILED - says nothing about walking (verified from the logs).**
  - First landing 21:22:29, 5.9 m from the player. Walk check at 21:22:35 moved the player to 40 m with MoveTo, which
    brought up a loading screen. ConsoleCommandRunner runs the spawn command after every loading screen, so it
    placed another dragon. Each new dragon ran its own walk check after landing, so: 313 spawns (312 probe inits).
  - The original dragon (FF019543) stood still at 40 m in fly state 0 for 21 s (21:22:35 - :56), then took off.
    Among hundreds of new dragons, that is no evidence either way.
  - Fix (probe only): SetPosition instead of MoveTo (the player hold already uses it without a loading screen), plus a
    4 s guard that puts the player back if they fall more than 25 m. Compiled to
    C:\Modding\work\s2s\probe_walkcheck2\Scripts (the MoveTo build in stale\2026-12-20_probe_walkcheck_v1).
- **Run 94 (2026-12-20 21:43, as run 93 with the SetPosition walk check; Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_2143_auto69_walk2_10min). Flagged spoiled (loading screen), but readable
  (verified from the logs):**
  - The one 40 m SetPosition also brought up a loading screen (21:46:12). This time it caused only one extra spawn
    (2 probe inits; the second dragon never landed near the player).
  - The original dragon (FF019085) landed at 21:46:06, 6.7 m from the player, and bit (TailRight, BiteRight
    accepted). After the move it stood still in fly state 0 at 39.9 m for 7 s (speed 0, no attack requests), then got
    TakeOff (not TakeOff_Vertical) at 21:46:19.8, 13.7 s after touch-down, within its usual ground time. It did not
    walk.
  - Unresolved: whether the walk step asked for a ground path (not logged).
- **Walk log (2026-12-20, built, not installed). Question: with the player 40 m from the landed dragon, does the AI's
  walk step ask for a ground path, and is it built, run or failed?**
  - S2SFlightEvents v9 (staged in C:\Modding\work\s2s\S2S FlightEvents v9) wraps the walk step's two calls in
    FUN_141d33410: the distance check (0x141d336db, FUN_141c21dc0) and the ground path request (0x141d33708,
    FUN_141e43000). Logged: checks, how many were beyond +0x160, asks, built, each request and its state (+0x14),
    and the last request's state in the ground snapshot.
  - Probe: the walk check moves the player in 2 m steps (20 SetPosition calls, 0.05 s apart) to avoid the loading
    screen; compiled to C:\Modding\work\s2s\probe_walkcheck3\Scripts.
- **Run 95 (2026-12-20 22:04, logger v9 + stepped walk check; Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_2204_auto69_walk3_10min). Flagged spoiled; the walk lines are readable
  (verified from the logs):**
  - **Correction:** the walk distance is +0x160 = **33.91 m** with the breath selected, not 21.62 (that is +0x164,
    the walk's stop range; run 92's entry and the walk trace read the column one off). With the bite selected the
    pair is 9.00 / 7.17.
  - The walk step's distance check runs every frame on the ground (~110 a second). With the target 4 - 16 m away it
    never asked.
  - **The AI does ask to walk:** 648 ground path asks (FUN_141e43000, range 7.17, flags 4) from three dragons, each
    while landed with the bite selected (+0x160 9.00) and the target 18 - 25 m away. Every ask returned a request
    (state 0 at creation), and a new ask followed about a frame later, so the node released each request at once.
    Speed stayed 0, there was no move event, and the graph stayed in its standing / attack states.
  - Even 2 m SetPosition steps of the player brought up a loading screen (22:11:03). The spawn command repeated:
    98 probe inits, 196 placeatme. ConsoleCommandRunner has no run-once option (MaxFire in its DLL is a gamepad
    name).
- **Logger v10 + probe (2026-12-20, built, not installed). Question: why is each walk request released a frame after
  it is made?**
  - S2SFlightEvents v10 (staged in C:\Modding\work\s2s\S2S FlightEvents v10) adds the state each request ended in
    (read at the next ask) and counts the Ground Attack node's give-up check FUN_141c2c5b0 (0x141d335e2) by answer.
  - Probe (C:\Modding\work\s2s\probe_walkcheck4\Scripts): the first probed creature sets itself as the player's
    linked reference, and a later one that finds another live creature there deletes itself, so a loading screen
    adds no dragons.
- **Run 96 (2026-12-20 22:22, logger v10 + the spawn-guard probe; Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_2222_auto69_walk4_10min). Verified from the logs:**
  - **The landed dragon's walk paths fail.** At 22:25:54 the dragon (FF01B3FD) stood landed at 2690.2 -1381.9 183.8,
    15.3 m from the player, with the bite selected. That was before any player move or loading screen. It asked
    for a ground path 268 times in 5 s (range 7.17, flags 4).
  - How the earlier requests ended: **state 6 (failed) 180**, state 0 (released before starting) 63, state 4 once,
    unreadable 23. The give-up check FUN_141c2c5b0 answered false all 264 times. Speed stayed 0.
  - So the walk step works: it asks every frame, and the pathing fails. Unresolved: why a ground path fails for
    this actor at this spot (candidates: navmesh at the landing spot, the dragon's size class, the request's
    flags 4).
  - The walk check's 2 m SetPosition steps brought 19 loading screens; the spawn guard deleted every extra spawn
    (80). The walk check is not needed: the bite selection and a 15 m distance trigger the walk on their own.
- **Why the landed dragon's ground paths fail (2026-12-20, offline; owner: "Yes"). Trace by agent W (raw outputs in
  the session scratchpad agentW/w1-w21); the lines marked (checked) were re-read by Claude.**
  - Verified (agent): FUN_141e5ff30 builds CombatPathT<CombatPath, CombatPathRequestStandard, CombatPathDestinationRef>
    (vtable 0x144cfedf8). The flags argument's low 3 bits (4) pick a speed / mode from DAT_144a53c68 (which mode:
    unresolved). Slots: +0x28 update FUN_141e20280, +0x38 start FUN_141e1d550, +0x30 stop.
  - Verified (agent): state 6 comes from (a) the path follower reporting a failed search (-1, FUN_141e20920);
    (b) the path not held by the follower (0, FUN_141e20750), which fails when the start location is unresolved
    (no space / triangle), the goal is in an avoid sphere, or the request is still in state 1; (c) the combat area
    rejecting the goal; (d) the target lost. The combat-path layer has no "flying" or "too big" check: size and
    flight act inside the search.
  - Verified (checked): the actor counts as large (FUN_1418dadc0) when actor+0x4b0 bit 0x80000000000 is set, or
    when its larger bound half-size passes fPathingLargeActorRadius (a [Pathfinding] INI setting, string at
    0x144d97580). A large actor's start / goal triangle lookup (FindTriangleForLocationTraversableFilter
    FUN_14267fff0, checked) rejects any triangle whose runtime byte +0x14 has bit 0x01. Which record flag sets that
    runtime bit: unresolved.
  - The start location's type picks the builder: 2 -> spatial-graph (3D, flight) builder, anything else -> navmesh
    (agent; supported). If the landed dragon still holds a type-2 location, its ground path goes to the flight builder.
  - Data (verified, FO4Port.esm against Starfield.esm): run 96's spot (planet frame 2690.2 -1381.9; minus the session
    shift from the coc arrival, 290.2 -681.9 in the exterior's frame) lies on a converted Riverwood triangle (cell
    (2, -7), navmesh 0x9000e2f, flags 0x800). The navmesh is 1.8 - 1.9 m below where both the player and the dragon
    stand, so that gap is not dragon-specific. Our 11,256 triangles carry flags like vanilla's (0x800 on 99.6 %, 0x40
    7.6 %; vanilla 100 % / 20.7 %). Neither uses 0x10 (Skyrim's "no large creatures"). Vanilla has 0x1000 on 6.3 %;
    ours have none.
  - Next (not built): one log naming the failing branch - after start, the pathing request's (+0x78) location type
    (+0x40), resolved space / triangle (+0x28 / +0x38), traversal flags (+0x164) and radius (+0x148), and counts of
    FUN_141e20920 (search failed) against FUN_141e20750 (not held). Cheap cross-check: [Pathfinding]
    fPathingLargeActorRadius=50 in StarfieldCustom.ini (owner's ini).
- **Run 97 (2026-12-20 23:18, S2SFlightEvents v11; Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-20_2317_auto69_walk5_10min). Verified from the logs: the landed dragon's walk
  fails because its start location is still a flight-space location.**
  - All 444 failures of the dragon's walk requests took the "not held" branch (status 0 -> FUN_141e20750). The path
    search never ran (search failed 0).
  - In all 13 logged ones (the first 3, then one every 3 s), the pathing request's start location was **type 2** (the spatial graph, i.e. the 3D flight space;
    supported reading of the type value) and **unresolved** (FUN_1426731d0 false). The raw location had triangle
    word FFFFFFFF.
  - Pathing flags +0x164 = 0x1C: flying (0x04), 0x08 (actor vfunc 0x3c0), large actor (0x10). Radius 4.64 m.
  - So the landed dragon (fly state 0, standing on Riverwood's navmesh) still asks for its ground path from an
    air-space start location, and the request fails before any search.
  - Next: find what sets the movement agent's location space (agent vfunc +0x18; navmesh vs spatial graph) and why
    it stays in the spatial graph after a landing (offline trace).
- **Why the landed dragon's start location is in flight space (2026-12-21, offline; owner: "Yes"). Trace by agent W
  (scratchpad agentW/x7-x24); the lines marked (checked) were re-read by Claude.**
  - Verified (agent): the location type is not set by landing. Every query re-picks it from one predicate, actor
    vfunc 0x3c0 = FUN_141960ab0. When true, the actor gets a spatial-graph (flight space) location; when false, a
    navmesh one (FUN_141925480; the per-process cache re-resolves when that predicate changes). Nothing in the
    landing chain touches it.
  - Verified (checked): FUN_141960ab0 = vfunc 0x3b8 (FUN_1418dada0: actor+0x4b0 & 0x400000000, race-flags bit 34)
    || gravity == 0 (FUN_141945630: cell gravity x actor+0x3b0).
  - Verified (checked, data): S2S_DragonRace's DAT2 flags were 0x2420400108899: Flies (7) and **Floats (34)**, no
    Walks (8). The flags came from the FlyerARace template (0x2420400108819). In Starfield.esm, Floats is on 3 races
    (FloaterARace, FlyerARace, MantaARace). Skyrim's DragonRace DATA flags are 0x1158D80: Flies (7) and **Walks
    (8)**; Skyrim has no Floats.
  - Supported: bit 34 is the Floats flag (actor_probe.py's DAT2 table; the player's zero-g check FUN_141755720
    tests the same bit).
  - Converter rule (creature_race.set_flies, creature_build.flying_races): a flying race whose Skyrim race also
    walks gets Walks and loses Floats. A flyer that doesn't walk keeps the template's flags.
  - auto70 (C:\Modding\work\s2s\creatures_auto70): against the installed plugin, the only change is S2S_DragonRace's
    DAT2, 2420400108899 -> 2420000108999. The other 250 records and all other files are identical. S2SProbe.esm has
    no RACE override.
  - Floats also goes to the character controller (+0x4b4, FUN_141953f60). Whether flight, hover or landing height
    change without it: a game run decides.
- **Run 98 (2026-12-21 08:44, auto70: dragon race without Floats, with Walks; Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-21_0843_auto70_nofloat_10min). Regression, rolled back.**
  - Walking: on the first landing the walk request's start location came out as a navmesh location (type 0,
    resolved, triangle 0xEF). That one request was against the dragon's old cached spot. The next ones, at the real
    landing spot, were unresolved. All 699 still failed "not held" (status 0), search failed 0.
  - Landings: 2 touch-downs, 193 m and 161 m from the player and 120 m / 73 m above them. Runs 95 / 96 had 6-10
    touch-downs at 2-25 m. After the second, combat 0 / no target for the remaining 9 minutes. Standing idle, one 23 m
    slide downhill.
  - Closer look (owner asked whether the landing broke or the spot changed): the landing itself ran both times
    (Land Approach -> TouchDown -> ground standing; FlightLand / LandEnd handlers). What changed is the spot. On the
    first, the dragon touched down about 50 m above the ground and fell (z 303 -> 291 -> 253 in 2 s). Without Floats
    gravity acts; the earlier "lands a bit above the ground" was likely the same high touch-down, held in the air by
    Floats (supported, one run). After the second landing it took its first ground step under its own control:
    ST_Ground_Locomotion_Forward, Speed up to 8.6, about 2.3 m. No combat by then, so not toward the player.
  - So without Floats, flight / landing changes (where it lands and what it can see from there). Rolled back: the
    auto69 plugin is back in S2S Creatures (auto70 in stale\2026-12-21_auto70_rolled_back). The converter rule is
    reverted (the flag finding stays above).
  - Next: keep Floats for flight and make the "weightless" check (vfunc 0x3c0) false only while landed (fly state
    0), in S2SFlight. Separately: why a resolved start still gives "not held" (the follower didn't take the path).
- **Run 99 (2026-12-21 09:05, auto70 again, no Floats; Riverwood 600 s; owner: "Yes" to a rerun to tell randomness from
  the flag; logs C:\Modding\work\s2s\tests\2026-12-21_0904_auto70_nofloat_rerun). The flag, not chance: rolled back
  again.**
  - The flight looked normal: orbit, a 19 s hover (Hover Enter / Idle / Exit), cruise, Ground Attack, landing path
    built, Land Approach.
  - At touch-down (FlightLandHandler 09:06:56.5) the dragon was thrown: 3 s later it stood 1766 m from the player and
    1283 m up (1575.9 -830.9 1466.3), outside the loaded area (3D false). It spent the remaining 9 minutes there in
    Search.
  - Both no-Floats runs went wrong exactly at touch-down: a fall from about 50 m (run 98), then this throw. The 16
    landings in runs 95 / 96 (Floats on) touched down 2 - 25 m from the player. Verified from the logs; that the cause
    is gravity / the character controller meeting a touch-down that isn't at the ground is supported.
  - The probe's position doesn't update in flight (it repeats the spawn spot), so run 98's 160 m landing distances
    say where it ended up, not where it flew.
  - auto69 restored in S2S Creatures; the converter rule stays reverted. Any later "weightless off when landed" fix
    meets the same touch-down, so the touch-down has to be at the ground first.
- **Why the path follower drops the landed dragon's ground path (trace agent W follow-up #3, 2026-12-21; scratchpad
  agentW/y1-y17; owner: "Yes"). Lines marked (checked) were re-read by Claude.**
  - Verified (checked): status 0 is not "pending". The query FUN_142708a50 returns the arbiter's state for the request
    it holds, else -1. 0 = idle / failed / cleared (only FUN_142708e50 sets it, sending PathFailed or PathCleared),
    1 = searching, 2 = following. A search failure at the arbiter reads as 0, so "search failed 0" on the combat side
    hid it.
  - Verified (agent): the submit (FUN_142707dc0) has no fly-state, Floats or size checks. The arbiter and its follower
    live in the controller's agent set. The ground set (2) holds MovementAgentPathFollowerStandard. The flight set (3)
    holds only the flight follower. FUN_142738c60 (checked) picks the flight choice when the character state is 4,
    else the default choice.
  - Our own record (run 75, S2SFlightDiag above): set 3 until the landing, **set 0 through landing and the ground
    phase** (animation-driven states), set 2 only from the first cruise after take-off (and S2SFlight v8 now turns
    that into 3 for a flyer). The re-pick runs on a graph event (FUN_142738ef0 from the MotionDriven handler).
    Supported: the landed dragon sits on set 0 (no follower) or 3 (flight follower only), so no ground path is
    held.
  - S2SFlightEvents v12 (built, staged C:\Modding\work\s2s\S2S FlightEvents v12, not installed): the walk-branch
    lines also print the movement controller's agent set (+0xc0), +0xc4, its mode +0x5c and the fly state.
    Question for one run: which set is the landed dragon on when its walk path is dropped? If it isn't a ground set,
    the fix is to have the landed dragon's ground states re-pick (Motion Driven, or FUN_142738ef0 from S2SFlight once
    landed). If it is a ground set, the navmesh search itself fails (size / triangle filters, first trace).
- **Run 100 (2026-12-21 09:29, S2SFlightEvents v12, auto69 (Floats on); Riverwood 600 s; owner: "Yes"; logs
  C:\Modding\work\s2s\tests\2026-12-21_0928_auto69_agentset_10min). The agent set is not the blocker (verified,
  logs).**
  - 8 landings at 13 13 17 29 9 8 8 3 m from the player (the owner watched one). The summary's "spoiled" was the
    probe's walk check moving the player (loading screens; the owner saw the player backed up through repeated
    loads).
  - All 1569 walk requests failed "not held". In all 29 logged ones: **agent set +0xc0 2 (ground set, standard
    follower)**, mode 2, fly state 0, start resolved false, type 2.
  - So the follower is there. The request dies because its start is a flight-space location (Floats -> vfunc 0x3c0
    true). The run-75 "set 0 through landings" no longer holds (S2SFlight v8+).
  - Fix direction: keep Floats on the race and make vfunc 0x3c0 false for a flyer in fly state 0 (S2SFlight).
  - Probe: walk check off (WALK_MOVES_MAX 0), compiled to C:\Modding\work\s2s\probe_walkoff (not installed).
- **S2SFlight v10 (2026-12-21; built, staged C:\Modding\work\s2s\S2S Flight v10, not installed): a landed flyer is not
  weightless.** The weightless check (actor vfunc 0x3c0, FUN_141960ab0) is wrapped in the three actor vtables that
  hold it at +0x3c0 (0x144c7f120, 0x144cb9608, 0x144cbc808; each vtable's start, slot - 0x3c0, is referenced by its
  class constructor, checked). For an actor of a flying race (+0x4b0 bit 0x80) in fly state 0 it answers false;
  everyone else gets the original. The race keeps Floats, and the character controller's own copy of it (+0x4b4) is
  untouched, so flight and touch-down physics stay as with auto69. Direct calls to FUN_141960ab0 (FUN_141a3ce80,
  FUN_141755720, the player's zero-g check) are not affected. Logged each second ("weightless: N checks answered no
  for a landed flyer"). The run tells: walk requests with a resolved navmesh start, then search / follow (arbiter
  state 1 / 2), the dragon moving on the ground (Speed > 0, ST_Ground_Locomotion_Forward), landings unchanged.
- **Run 101 (2026-12-21 09:49, S2SFlight v10 + probe without the walk check, auto69; Riverwood 600 s; owner: "Yes";
  logs C:\Modding\work\s2s\tests\2026-12-21_0948_flight_v10_walk_10min). One step further: the start is on the
  navmesh; the path still dies (verified, logs).**
  - No loading screens (walk check off). 10 landings at 6 13 1 10 9 1 9 8 32 7 m. Combat 1 in 1213 of 1279 probe
    lines. Flight and landings look as with v9.
  - S2SFlight: 3 of 3 slots patched; "checks answered no for a landed flyer" in 172 one-second lines. Flyer checks
    in flight still answered yes.
  - All 14 logged walk requests: **start resolved true, type 0 (navmesh)**, triangles 0x32 / 0xB1, traversal +0x164
    0x14 (0x10 large actor + 0x04; the 0x08 from vfunc 0x3c0 is gone). Agent set 2 (once 0).
  - Still 1350 of 1350 "not held" (arbiter state 0 = it failed or cleared the path), search failed 0 on the combat
    side. The dragon never moved on the ground (2 of 261 landed samples with speed > 0.5; no ground locomotion state).
  - Left (first trace): the arbiter-level search fails. Candidates: the large-actor triangle filter (0x10;
    fPathingLargeActorRadius, triangle runtime bit 0x01), the 4.64 m radius, or the goal (the player) not
    resolving.
- **Run 102 (2026-12-21 10:04, [Pathfinding] fPathingLargeActorRadius=50 in the owner's StarfieldCustom.ini (owner:
  "Yes"; the ini was restored from stale\2026-12-21_ini_before_largeactor right after), S2SFlight v10, auto69;
  Riverwood 600 s; logs C:\Modding\work\s2s\tests\2026-12-21_1002_largeactor50_10min). Inconclusive: the AI never
  asked for a walk.**
  - 5 landings at 9 29 4 2 27 m. 0 ground path asks. In 30 of 33 walk checks the breath was the selected item
    (walk distance +0x160 33.91 m) with the player at most 28.8 m away. In the other 3 the bite was selected (9.00 m)
    with the player within it. In run 101 the bite was selected in 14 of 67 checks, which gave its asks.
  - So whether the large-actor filter blocks the search is still open. The AI's choice (breath vs bite) and the
    touch-down distance decide whether a walk is asked for at all.
- **Run 103 (2026-12-21 10:24, large-actor radius 50 again (owner: "Yes"; ini restored right after), S2SFlight v10,
  auto69; Riverwood 600 s, unattended; logs C:\Modding\work\s2s\tests\2026-12-21_1022_largeactor50_rerun). The first
  walk step toward the player; most paths still fail.**
  - The ini took effect: traversal +0x164 0x4 (no 0x10 large actor) on the logged requests.
  - 9 landings at 16 22 36 12 12 15 27 34 10 m. 2703 ground path asks. Earlier requests ended in state 6 (failed)
    2266, 0: 216, 4: 1, 5: 2, unreadable 217; "not held" 3561. Of the 31 logged, 20 had a resolved navmesh start
    (agent set 2 in 18, 0 in 2) and 11 did not: the dragon stood ~6 m above the player's height after some
    touch-downs ("up 6"), off the navmesh.
  - 10:32:06-07: ST_Ground_Locomotion_Forward (with the breath exhale), Speed up to 5.68 (Skyrim's walk: 5.5 m/s).
    The dragon moved 6.5 m toward the player (14.1 -> 7.4 m) and came down from 6 m above to the ground. The first
    ground move of ours toward the target (verified, logs).
  - Supported (one run against runs 100 / 101): the large-actor filter blocks part of the searches, but most still
    fail with it off. Not a fix as it stands: the radius is a global ini setting. Next: which arbiter call fails the
    rest (FUN_142708e50's callers: search result, follower, submit), and the touch-down that ends above the ground.
- **S2SFlightEvents v13 (2026-12-21; built, staged C:\Modding\work\s2s\S2S FlightEvents v13, not installed).** Asks
  which arbiter call ends the dragon's walk paths. All 10 call sites of FUN_142708e50 (the only setter of arbiter
  state 0; checked: +0x40 held request, +0x60 state) are wrapped: update FUN_142707540 x2, event FUN_1427095a0 x2,
  submit FUN_142707dc0, FUN_142708000 / 100 / 250, FUN_142709370 x2. Calls whose held request is one of the last 16
  walk asks' (each ask's pathing request, request vfunc +0x90) are counted per site and failed / cleared, with the
  arbiter's state before (1 searching, 2 following); logged every 3 s. Reading: update + state 1 = the search found
  no path; update or event + state 2 = the follower gave it up; submit = refused.
- **Run 104 (2026-12-21 11:05, S2SFlightEvents v13, S2SFlight v10, auto69, normal ini; Riverwood 600 s; owner: "Yes";
  logs C:\Modding\work\s2s\tests\2026-12-21_1103_arbiter_v13_10min). No answer: the AI never asked for a walk.**
  - 8 landings at 23 8 7 4 6 16 5 5 m; flight and landings as in runs 101 - 103. 0 ground path asks: every walk check
    had the breath selected (walk distance 33.91 m) with the player at most 23 m away.
  - The arbiter hook sits on 9 of 10 call sites (0x142708256, FUN_142708250, is not a plain call: a tail jump or
    different instruction; the other 9 cover the update, event, submit and stop paths).
  - Runs 102 and 104 (2 of the last 3) gave no walk asks. The question needs asks on demand, not more plain runs.
    Proposed: a test switch in the logger that sets the walk distance to the bite's 9 m for the dragon's checks
    (test build only).
- **S2SFlightEvents v14 TEST (2026-12-21; staged C:\Modding\work\s2s\S2S FlightEvents v14 TEST; owner: "Yes, add the
  walk switch and run it").** v13 plus a test switch (kForceWalk): for a landed actor of a flying race the Ground
  Attack walk check uses the bite's distances whatever item is selected - beyond 9 m the target counts as out of walk
  distance, and the path asked for ends 7.17 m from it. It changes what the AI asks for, so it is for tests only; the
  previous logger is in stale\2026-12-21_before_flightevents_v14.
- **Run 105 (2026-12-21 11:19, logger v14 TEST with the walk switch, S2SFlight v10, auto69, normal ini; Riverwood
  300 s; logs C:\Modding\work\s2s\tests\2026-12-21_1117_walkswitch_v14). The path search itself finds no path.**
  - Verified (logs): 131 walk requests failed; the arbiter counted 131 ends, **all at update 1 (0x1427075d1), failed
    1, state before 1 (searching)**. None from the submit, the follower or the event handler. The path never reached
    state 2 (following).
  - Verified (checked, decompile of FUN_142707540): that call is made when the search's posted result (FUN_142696f10)
    has a status other than 0 and there is no usable partial path. The status number says why; it is not logged yet.
  - All 6 logged requests started on the navmesh (type 0, resolved), with the large-actor bit 0x10 set; agent set 2 in
    3, 0 in 3. 5 landings at 18 4 2 4 5 m; the dragon never moved on the ground (0 of 23 landed samples).
  - Logger v13 (no walk switch) is back in S2S Probe.
  - Next: which statuses the search gives and when (offline), then the large-actor filter against our navmesh data.
    Run 103 (large-actor bit off) had 3 paths past the search and one real step, so the filter is part of it
    (supported).
- **Why the search finds no path (2026-12-21, offline; owner: "Yes, start the offline trace"): the dragon's race has no
  Walks flag.**
  - Verified (checked, decompile): FUN_141960940 sets traversal bit 0x01 only from actor+0x4b0 & 0x100 (race flag
    Walks). FUN_140fce210 copies it to search+0x9a. The edge test FUN_141e2f690, called for each neighbour at
    0x140fd7e03, returns 0 for a triangle that is not water (+0x14 & 4) when that byte is 0. So without Walks a path
    can enter no land triangle.
  - Verified (data): S2S_DragonRace 0x2420400108899 is the only one of our 43 races without Walks (copied from
    FlyerARace). Logged traversal bytes: 0x14 in run 105, 0x04 and 0x14 in run 103; 0x15 only in auto70's run 98.
  - Verified: the large-actor filter tests triangle byte +0x14 bit 0x01, which is 0 on all 11256 of our Riverwood
    triangles, so it cannot reject them. This corrects run 103's "large-actor filter blocks part of the searches".
  - Open: run 98 had Walks and one resolved start that still failed (auto70 also dropped Floats, and that start was the
    dragon's old spot). So Walks is necessary, not proven sufficient. Next suspect if it still fails: the 4.64 m
    radius in the smoother (agent W). The value to log is the builder's stage (+0x4c), vtable slot 0x144c299d0.
  - Rule (creature_race.set_flies, walks=True): a flying race whose Skyrim race also walks gets Walks and **keeps
    Floats** (auto70 changed both at once, so its failed touch-downs cannot be pinned on either). Vanilla has both on
    FloaterARace and MantaARace. Not tested in game.
  - Staged: C:\Modding\work\s2s\dragon_walks_plugin\S2SCreatures.esm = the installed plugin (with the other-creatures
    session's troll) with one byte changed, 0x2420400108899 -> 0x2420400108999. Installing a full build from this branch
    would undo that session's troll.
- **Run 106 (2026-12-21 12:38, dragon race with Walks + Floats, S2SFlight v10, S2SFlightEvents v13; Riverwood 600 s;
  owner: "Yes go ahead"; logs C:\Modding\work\s2s\tests\2026-12-21_1236_walks_flag_10min). Walks is not enough.**
  - Verified (logs): the traversal byte is now 0x15 in every logged request (Walks seen). 425 asks; 403 ended at the
    arbiter's update 1, failed, state searching; none reached following. The other 22 are not explained by the logs.
  - Verified (probe): 8 landings; the dragon moved at most 0.5 m in any of them. ST_Ground_Locomotion_Forward showed
    twice (12:43:37, 12:48:07), both right before a take-off, not as a walk.
  - No regression seen in this one run: landings 4 - 36 m from the player, no throw at touch-down (runs 98 and 99,
    without Floats, had that). Walks stays installed.
  - Asks came with the player 9.7 - 35.7 m away, starts mostly resolved (13 of 15 logged).
  - Next question, written before the diagnostic: at which builder stage (+0x4c) do these requests fail, and does the
    same request pass with a 2 m radius instead of 4.64 m?
- **S2SFlightEvents v15 TEST (2026-12-21; staged C:\Modding\work\s2s\S2S FlightEvents v15 TEST, not installed).** v14's
  walk switch plus the question written under run 106: it wraps the navmesh path builder's run (vtable slot 0x144c299d0 ->
  FUN_141e29710; slot content checked at load) and, for the dragon's walk requests, counts status (+0x48) by stage
  (+0x4c), with retries (+0x64) and blocked portals (+0x68). Every second walk request gets a 2 m radius (request
  +0x148) before its run, so one run compares both.
  - Verified (decompile of FUN_14110bb90): builder+8 is the request whose +0x148 radius goes to the smoother.
  - Reading: stage 0 = navmesh missing or no route between navmeshes; 2 = start or goal; 4 = A* found nothing; 5 =
    smoothing or goal check. If 2 m passes and 4.64 m fails, the radius is the cause; if both fail at the same stage, it
    is not.
- **Run 107 (2026-12-21 12:54, logger v15 TEST: walk switch, 2 m radius on every second walk request; dragon race with
  Walks + Floats; S2SFlight v10; Riverwood 300 s; owner: "Yes run it"; logs
  C:\Modding\work\s2s\tests\2026-12-21_1252_searchstage_v15). The landed dragon walked, and the search fails on room.**
  - Verified (probe, behaviour log): at the first landing (12:54:56) it went from 12.5 m to 7.9 m from the player (5.2 m
    net) in ST_Ground_Locomotion_Forward at 6.86 m/s (Skyrim 5.5). Between 12:54:59 and 12:55:02 it went **back and
    forth** over a line about 3.5 m long, with the target 39 to 90 deg off its facing. Cause unresolved.
  - Verified (log): that walk's path was built with the 2 m radius (ask 1, ok at stage 1, the straight-line shortcut),
    0.1 s after the same trip failed with 4.64 m (ask 0). One pair, so the radius as the cause there is supported.
  - Verified (log): own radius 1 ok, 140 failed; 2 m 2 ok, 138 failed. All failures at stage 4, retries 1, 9 - 19
    portals blocked. In FUN_14110df40 a retry happens only after smoothing failed and added blocked portals, so A* found
    a route first, the smoother could not fit the radius through it, and the retry had no route left.
  - All but one of those failures were at the fourth landing (12:58:38, 15.5 m from the player).
  - Navmesh check (offline, 0.25 m grid over 90 x 90 m of FO4Port.esm): distance to the nearest edge has median 1.41 m;
    38% of the ground has 2 m or more, 9% has 4.64 m or more. Fourth landing -> player: the start is 0.25 m from an edge
    and the player on one; the best route's middle has 2.57 m. So 4.64 m cannot fit there, and 2 m does not fit at the
    ends (supported: the smoother's handling of the end points was not read).
  - Landings 12.5, 2.9, 4.7 and 15.5 m from the player. Logger v13 is back in S2S Probe; Walks stays installed.
  - Proposed rule (S2SFlight v11): cap the radius at 1 m for a navmesh combat path of a flying race (traversal bit 0x04
    on CombatPathBuilderNavmeshStandard, slot 0x144c299d0). General for every flying creature; flight paths use another
    builder and keep the full radius. Cost: a landed dragon may brush past walls and trees.
- **S2SFlight v11 (2026-12-21; staged C:\Modding\work\s2s\S2S Flight v11; owner: "Yes").** The rule proposed under run
  107: a pathing request of a flying race (traversal bit 0x04) in the combat navmesh builder (slot 0x144c299d0, checked at
  load) is searched with a radius of at most 1 m. Flight paths use the spatial-graph builder and are not touched. It logs
  ground paths found / failed each second. v10 is in stale\2026-12-21_before_flight_v11.
- **Run 108 (2026-12-21 13:12, S2SFlight v11, logger v13, dragon race with Walks + Floats; Riverwood 300 s; owner:
  "Yes"; logs C:\Modding\work\s2s\tests\2026-12-21_1310_walkradius_v11). The 1 m radius was not really tested.**
  - Verified (log): 0 ground paths found, 36 failed (first at stage 5, then 4), all from one landing (13:15:47). The cap
    worked (own 4.64, searched with 1.00). In all five logged requests the start was not resolved on the navmesh.
  - Verified (offline): that landing (planet 2673.5 -1385.0 188.2, 5.3 m above the player) has no navmesh triangle under
    it. What the dragon stands on there is not identified (the buildings are in another plugin). The other landing was
    4.5 m from the player and did not ask for a walk. No landed movement.
  - No regression seen: 2 landings, 4.5 and 12 m away. One run.
- **Where the dragon lands (2026-12-21, offline; probe positions of 9 Riverwood runs, 100 - 108, against FO4Port.esm's
  navmesh; the last sample of each landing).** 59 landings: 35 within 1.5 m of a navmesh triangle, 8 above one by 1.8 -
  12.5 m, 16 with no triangle under them. So 24 of 59 landings end where no walk can start. This also fits the owner's
  "lands a bit above the ground". How the engine picks the touch-down spot is not traced yet.
- Correction to run 107: at its fourth landing the dragon did stand on the navmesh (0.1 m above it, same navmesh as the
  player, 19 triangles apart, narrowest portal 1.51 m), so that spot is a fair test for v11's radius.
