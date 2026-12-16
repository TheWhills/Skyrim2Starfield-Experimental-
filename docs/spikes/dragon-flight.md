# Spike: Skyrim's dragon flight in Starfield (Claude, 2026-11-30)

**Question (owner):** dragons must eventually do exactly what Skyrim's do (fly with wing movement, take off, land,
hover, perch, breathe). Which Starfield base should the dragon be built on, and does that need engine work?

**Method (read-only, no disassembly):** `scripts/npc/flight_probe.py --engine` (8.4 s) over Skyrim.esm / Starfield.esm,
Skyrim's DragonBehavior.hkx, Starfield's graphs (.agx) and descriptors, and both executables' strings (MSVC RTTI
class names, plain names). Output read from the owner's install; labels per docs/ai/research-log.md.

## Findings

**Skyrim: most of a dragon's behaviour is data (verified).**
* DragonRace / AlduinRace / UndeadDragonRace: race flags Flies, Walks, NotPushable; movement types
  Dragon_Default_MT for walk / run / swim / sneak and **Dragon_Flying_MT** for FLMV; also Dragon_Hovering_MT and
  Dragon_Perching_MT (MNAM DragonDefault / DragonFlying / DragonHovering / DragonPerching).
* DragonBehavior.hkx: 482 events, 153 variables, 66 state machines, 218 states, 214 clips. The top level switches
  on the movement state: graph variables iState_DragonDefault / Flying / Hovering / Perching = the movement types'
  MNAM. Machines for TakeOff (default, vertical, from each perch), Flight (cruise, flap, glide, feather, shout),
  Hover (idle, turns, shout), Land (default, injured, hasty, crash, per perch), Perch (tower, amp, rock, word-wall,
  tower attack, lake dive), flight kill grab, furniture (trap, mound, nest).
* Combat styles: 11 dragon styles; the flight section CSFL (8 floats, xEdit's TES5 names: hover chance, dive-bomb
  chance, ground-attack chance, hover time, ground-attack time, perch-attack chance, perch-attack time, flying-attack
  chance), e.g. csDragon 0.52 / 0.36 / 0.85 / 0.42 / 1.0 / 0.5 / 0.5 / 0.75; 38 dragons use csDragon.
* Perches: furniture DragonPerchRockL02, DragonPerchTower, DragonPerchWordwall (models under
  Furniture\DragonFurniture), linked by keywords LinkDragonPerch(1-3).
* Engine-only (the code, steered by the data above): 41 flight classes in SkyrimSE.exe, e.g.
  CombatBehaviorTreeFlight, CombatPathRequestFlight / Landing / Hover / FlyingAttack, PathBuilderFly{TakeOff, Land,
  Hover, Orbit, Action}Path, FlightTakeOff / Cruising / Hovering / Landing / Perching / Land / LandEnd /
  CrashLandStart handlers, BGSProcedureHover / FlightGrab, DiveBombSpeedController, bhkCharacterStateFlying.

**Starfield: the same flight code is in the executable (supported hypothesis: present, not shown to run).**
* 37 of Skyrim's 41 flight classes are in Starfield.exe under the same names, among them every one listed above
  except: DragonCameraState (Starfield: FlightCameraState), FlightActionGrab / Release handlers (the flight kill
  grab), DiveBombSpeedController (Starfield: DiveBombPathController).
* Settings: fDragonLandingZoneClearRadius, fCombatHoverTimeMin, fCombatPerchAttackTimeMin are strings in both
  executables (built-in defaults; Skyrim.esm overrides the last two, Starfield.esm does not); every one of Starfield's
  161 combat styles still has the 32-byte CSFL (121 all zero, 39 with Skyrim's generic flyer values 0.5 / 1.0 / 0.5 /
  0.5 / 0.5 / 0.5 / 0.5 / 0.75), including cs_CCT_Flyer_Flanking_Balanced.
* **No Starfield content uses it** (verified): no .agx graph names the events LandEnd, FlightCrashLandStart, Hover,
  Perch, Glide or DiveBomb; TakeOff / Land appear only in ship graphs (ship code). Dormant code can be broken.
* The movement-state switch exists in Starfield's graph format (verified): NT_ASSIGN_ISTATE nodes map a movement
  type's MNAM to a graph state, e.g. human_root.agx HumanDefault 0 ... HumanSwimming 8, NPCZeroG 18 (20 states);
  creature_root.agx FlyerADefault 0, CreatureFlyingDefault 0. So a dragon graph with DragonDefault / DragonFlying /
  DragonHovering / DragonPerching states can be expressed (Skyrim's iState_<MNAM> variables, Starfield's table).

**Starfield's flyer (FlyerARace: Cassowary, Bat ... 14 audio-template NPCs) is not a dragon (verified).**
* One movement type, FlyerA_Default_MT, for both WKMV and FLMV: it does not switch between ground and air.
* Graph creature_flying.agx: Idle, Walk / Run (4 directions, start / stop), SoarForward, PitchUp / PitchDown,
  TurnLeft / Right, LeanRight; no take-off, landing or hover tags. 38 descriptors.
* Its landing is furniture: CreatureFlyerAPerchStanding (AnimFurnPerchStanding, enter / exit through geometry;
  descriptors furniture\perchstanding EnterFromStand / Idle / ExitToStand), the same idea as Skyrim's perches, but
  entered by the furniture system, not by the flight AI's land path.

## Verdict

* **No engine reverse-engineering to understand Skyrim's dragons**: the behaviour is in data (graph, movement types,
  combat styles, perches) and the code's interface is visible from names.
* **Template: neither FlyerA nor QuadrupedA as they are.** A Skyrim-like dragon needs its own race with its own graph:
  Skyrim's DragonBehavior translated (src/fo4sf/behavior_to_agx.py exists, never yet loaded in game), four movement
  types (Default / Flying / Hovering / Perching) with the race's FLMV, a combat style with csDragon's CSFL, and the
  perches as furniture. Everything a ground dragon on QuadrupedA builds (skeleton, body, ragdoll, clips, size) is
  reused; only the race's graph, movement types and descriptor tags change. **Go**, with three gates, each a small
  in-game test before the next is built:
  1. **A graph of our own loads.** A race pointed at a new .agx (first a renamed copy of a vanilla graph with one
     change) animates after the CK GenerateAnimInfo run. Everything after depends on this; never tested so far.
  2. **The dormant flight AI runs.** A flying-capable race (FLMV to a flying MOVT, a CSFL with hover / landing on)
     takes off, hovers and lands on its own in combat; console checks for the movement type. If it never leaves
     one state: the SFSE plugin (native/combat) drives the movement state (the classes it would call are named
     above), or the dragon flies Starfield's way (always airborne + perches).
  3. **The graph / engine events match.** The flight handlers react to the translated graph's TakeOff / LandEnd /
     FlightCrashLandStart; where a name differs, the SFSE plugin or the graph bridges it.
* Breath (shout spells), the flight kill grab (its handlers are gone in Starfield), killmoves and the soul absorb stay
  separate pieces after flight.

## Gate 1 built (2026-11-30, offline; in-game test OWNER-SETUP 8v)
* `src/fo4sf/graph_fork.py`: a chain of vanilla graphs copied under new names, references between them rewritten
  (<Name>, swap-graph "Graph Name" rows with .agx, "Graph Ref" values without; any case), nothing else touched;
  `swap_tags` exchanges two TagName values (the visible change).
* CritterRace's chain (verified from the files): NAM6 Critter_Root -> swap graph Critter_NonStrafing.agx (also the
  race's SGNM) -> graph ref Critter_NonStrafing_Pathing -> Critter_NonStrafing_IdleLocomotion (WalkForward,
  RunForward, JogForward ... tags). Template.graph_chain records it.
* `creature_build.py --own-graph chicken --graph-test-swap WalkForward,RunForward`: S2S_Chicken_<graph>.agx under
  meshes\animtextdata\tables\graphs, the chicken race's NAM6 / SGNM pointed at them (creature_race.set_graphs).
  Read back: each copy differs from its vanilla graph only in the renamed names (2 / 3 / 3 / 1 rewritten) and, in
  IdleLocomotion, WalkForward <-> RunForward; the race's NAM6 and the first SGNM renamed, Furniture.agx kept; the
  wolf's files and the chicken's others are identical to the build without --own-graph (33 s, chicken + wolf).
* Expected in game: strolling with the run clip and running with the walk clip = passed; unchanged = inconclusive;
  reference pose / crash = our graph did not load.

## Gate 1, first test (2026-12-01): frozen
* The CK GenerateAnimInfo run indexed our graphs (verified, its output): AnimationOffsets\4179524354.txt names
  S2S_Chicken_Critter_Root.agx; AnimationFileData / AnimationOffsets\5372663776848301737.txt list the chicken's 31
  clips under S2S_Chicken_Critter_NonStrafing.agx. Table names are (clip folder hash << 32) | graph hash: the chicken's
  folder 1250920765, graphs 1286000297 (ours) / 4632244 (vanilla Critter_NonStrafing).
* It also wrote AnimEventInfo and ClipGeneratorData for both new graphs, which the 7j copy lines left behind (verified).
  Vanilla ships both for 45 graphs, Critter_Root (3018115481) and Critter_NonStrafing (4632244) among them, and the
  DLCs ship them for each graph they add (SFBGS004 / 047 / 050). Vanilla also has an empty DynamicIdleData\3018115481
  ("Version 1") for Critter_Root, which the CK did not write for our root.
* **Supported hypothesis:** the frozen chicken is the graph without those tables. All three were added to "S2S Creature
  AnimInfo" (copies of the CK's two; the empty idle table like vanilla's). Retest: still frozen in the rest pose.
* **Second gap (verified, archives):** a root graph comes with `<graph>_tolink.txt`, the graphs it links in, one
  `<file>.agx` per line: critter_root_tolink.txt = Critter_NonStrafing.agx, Furniture.agx (the race's SGNM list);
  25 such files in Starfield - Animations.ba2 (human_root's lists 17), and the DLCs ship one with each wrapping graph
  they add (SFBGS050 creature_strafing_minibotg_wrapping_tolink.txt = Creature_Strafing.agx). Our root had none, so
  (supported hypothesis) it never linked our NonStrafing copy. graph_fork.renamed_tolink copies it with the names
  pointed at our copies; rebuilt; retest after a fresh CK run: still frozen (2026-12-01, owner's screenshot).
* Ruled out by reading (verified): no other companion file of the critter graphs exists in any archive; the copies name
  no vanilla chain member any more (left: internal names Critter_Attacks, CritterDefault ...); the CK's
  PersistantSubgraphInfoAndOffsetData.txt (left out of the mod) lists our clip table, but the chicken's earlier table
  was never in the vanilla list either and played.
* **Third hypothesis (supported, testing):** the game finds graphs by listing its archives, so a loose file with a new
  name is never seen (a loose file overriding an archived name would be). Every new graph the DLCs add is archived.
  Test: the five files packed into S2SCreatures - Main.ba2 (Archive2): still frozen (owner: archive listed and ticked,
  game started after it). Archiving is not it.
* Starfield.exe strings (verified): no "tolink" at all (the _tolink.txt files are CK-side; adding ours was harmless
  and useless); graphs by name "AnimTextData\Tables\Graphs\%s.agx"; folder strings "Meshes\AnimTextData\Tables\
  Graphs\" and "Data\Meshes\...\Graphs\"; per-graph folders AnimEventInfo / ClipGeneratorData / GeneratedSubgraphData
  read by the game; also "Meshes/AnimTextData/BehaviorClipInformationAndSubgraphAnimationOffsetsSingleFile.txt"
  (not shipped by vanilla).
* **Split test (pending):** (a) chicken on the renamed copies, no swap; (b) vanilla trilobite with a loose
  vanilla-named Critter_NonStrafing_IdleLocomotion.agx, walk / run swapped. (a) moves = the swap froze it;
  (a) frozen + (b) swapped = loose .agx are read, renaming is what breaks; (b) unchanged = the game does not use
  a loose .agx edit at all (graphs from somewhere else); (b) frozen = a TagName swap freezes any graph.

## Gate 1, the cause (2026-12-03)
* Split test (owner): the chicken on the renamed chain **without** the swap is still frozen; the vanilla trilobite
  with a loose vanilla-named Critter_NonStrafing_IdleLocomotion.agx (swap) animates. So the swap does not freeze a
  graph; our renamed root is what fails.
* **Verified (plugins):** no race in Starfield.esm, ShatteredSpace.esm or SFBGS004 / 047 / 050 points NAM6 at a root of
  its own: they keep Human_Root, Creature_Root, Critter_Root or ModelA_Root. New graphs come only as race subgraphs
  (SGNM) that **wrap** a vanilla one: FloaterARace = Critter_Root + Critter_Wrapping_FloaterA (NT_GRAPH_REF
  Critter_Strafing with "Wrapped Graph" True, two NT_ASSIGN_VARIABLE, NT_MERGE_NODE; 7.5 KB), SwimmerARace =
  Creature_Root + Creature_Wrapping_SwimmerA, SFBGS022_MiniBotARace = Creature_Root +
  Creature_Strafing_MinibotG_Wrapping (the wrapped Creature_Strafing plus additive layers).
* **Supported hypothesis:** roots are fixed; a creature's own behaviour goes in a wrapping subgraph. Test built
  (graph_fork.wrapper, creature_build --own-graph NAME=wrap / wrap-copy): chicken A = Critter_Root + a FloaterA clone
  wrapping vanilla Critter_NonStrafing; chicken B (new profile chickenb) = the same wrapper around our renamed
  NonStrafing chain with walk / run swapped. If B plays our chain, the dragon's translated graph goes in the same
  place: a wrapper on Creature_Root (or Critter_Root) that references it.
* **Result (owner, 2026-12-03):** chicken A **moves** (our own wrapper S2S_Chicken_Wrapping loads and plays the wrapped
  vanilla graph; still the trilobite's sounds). Chicken B (wrapper around our renamed chain) frozen. The CK indexed A
  and B alike (verified, its output): clip tables keyed by the wrapper's hash (folder << 32 | wrapper), headed by the
  wrapped graph; for B it followed our copy and listed its 6 clip generators. So the index is not it; at run time a
  wrapper around a new-named graph does not play (either the root matches its swap slot by the wrapped graph's name,
  or a graph is only loaded when a record or the root's list names it: unresolved).
* **Next split (built):** chicken B = A's wrapper with one animation node of ours (TagName WalkForward, cloned from
  Critter_NonStrafing's top-level animation node) as the merge's first input in place of the wrapped ref (the ref
  stays, unlinked); chicken C (new profile chickenc, slot 3) = the same with a plain graph ref (Wrapped Graph False)
  to our renamed copy of the NonStrafing chain (walk / run swapped). B walking in place = content inside our wrapper
  plays (the dragon's graph can be inlined there); C with swapped legs = new-named graphs load when referenced from a
  wrapper of a vanilla graph (the dragon's graph can stay its own files).
* **Result (owner, 2026-12-03):** A moves as before; **B and C frozen**. What the CK made of them (verified, its
  output at 15:21): B's and C's clip tables are A's with their own folder, headed by Critter_NonStrafing only. The CK
  followed C's tolink (Critter_NonStrafing), not its plain ref: our copy got no tables at all. B's AnimEventInfo /
  ClipGeneratorData (3012489496) were still the morning's, naming the old copy: **the CK does not rewrite an existing
  AnimEventInfo / ClipGeneratorData file** (C's, new, was written). So C's copy was never indexed, and B ran with stale
  tables: neither result says anything about inline content or new names yet.
* **What every vanilla wrapper has that B and C lacked (verified, SFBGS050 - Main.ba2):** the wrapped ref stays on the
  path to the output. MiniBot's Creature_Strafing_MinibotG_Wrapping: wrapped ref (1) -> embedded state machine
  (TagName AdditivePose) -> merge (1, 2) -> switch ReadyRelaxSneakSwitch (merge, 1) -> final merge (switch, embedded
  blend tree AdditiveWheelControl / Spin): content of its own **inside** the wrapper, wrapped graph still played.
  FloaterA's: merge (1, assign, assign). B and C left the ref unlinked.
* **Third split (built, gate1e):** B and C as before but the merge gets the wrapped ref back as a fourth input (our
  node Input1, then the two assigns, then the wrapped ref); C's tolink lists our copy as well, so the CK indexes it.
  The stale and partial CK files (AnimEventInfo / ClipGeneratorData 3012489496 and 780210286) moved to
  C:\Modding\work\s2s\animinfo_stale\2026-12-03_gate1d, so the CK writes them anew. Readings: B walks in place / C
  strolls on running legs = our content plays beside the wrapped graph; B / C move like A = the merge takes the
  wrapped graph's pose (our input is there but not shown; next: order or a switch, as MiniBot); frozen = not the
  missing ref.
* **Result (owner, 2026-12-03, after Claude mirrored the AnimEventInfo / ClipGeneratorData the robocopy had not
  carried):** **B frozen**, **C moves** (trilobite sounds). The CK (15:51) wrote no AnimEventInfo / ClipGeneratorData
  for B at all and indexed only Critter_NonStrafing under C (our tolink line for the copy ignored: the CK follows the
  wrapped ref, not tolink). An animation node at the wrapper's top level breaks the graph (supported: B is the only
  variant the CK skipped). C's walk / run swap was too subtle to see (Skyrim's chicken gaits look alike).
* **Fourth reading (built, gate1f):** C's copy with WalkForward, JogForward and RunForward all retagged
  Idle_Flavor01 (hand-edited in the scratch build, three TagName values, CRLF kept; no CK rerun: the wrapper's set
  already lists Idle_Flavor01.af). C gliding along while doing its idle flavour = our renamed graph plays through the
  wrapper; C moving like A = the merge shows only the wrapped graph.
* **Result (owner, 2026-12-06):** C "appears to walk like A, but it's hard to tell", then "**C is taking smaller
  steps**". Supported hypothesis: the merge blends our copy (idle flavour) with the wrapped graph's walk, damping
  the steps; unresolved until a clip that cannot be mistaken.
* **Fifth reading (built, gate1g, Claude ran the CK through MO2 and copied all four table folders):** B and C both
  wrap-ref to copies of their own whose six gait tags (walk / jog / run, forward / backward) all play Death_Left01;
  B merges our ref first (Input1), C last (hand-edited: Input1 = wrapped ref, input4 = ours). A chicken that lies
  over or slumps while moving = our copy plays; which of B / C shows it more = which merge input wins.
* **Result (owner, 2026-12-06, screenshots):** A and C walk around normally; **B stays in place, upright, animating**
  (not frozen, never lies over). C (ours last) = no visible effect. B (ours first) differs from A and C, and from
  gate1f's ours-first chicken, which still walked (smaller steps) when its copy's gaits were Idle_Flavor01: the only
  change between the two is the clip our copy's gait nodes name. **Supported:** with our ref as the merge's first
  input, our renamed copy's gait nodes play and drive the chicken (a death clip has no forward motion, so it never
  gets going); the wrapped graph is still blended in (no full death pose seen). **Unresolved:** blend vs take-over,
  and what B's in-place motion is exactly (the owner's view; next time Claude captures a shot burst with
  scripts/game/shot.ps1 while the owner keeps B in view).
* **Note:** gate1d's "wrapped ref left out = frozen" is confounded: the mod then lacked C's AnimEventInfo /
  ClipGeneratorData (the robocopy had not carried them) and B's were stale.
* **Take-over test (built, gate1h; `--own-graph X=wrap-own`, graph_fork.wrapper keep_wrapped=False):** B and C merge
  only our ref (Input1) and the two assigns; the wrapped ref stays in the file, unlinked. B's copy: all six gaits
  Death_Left01 (scratch edit); C's copy: as vanilla. Clean tables: B's / C's AnimEventInfo / ClipGeneratorData set
  aside (C:\Modding\work\s2s\animinfo_stale\2026-12-06_gate1g), CK run and all four folders copied by Claude.
  Readings: C moves normally = our graph alone can drive the creature (the dragon's form); C frozen = the wrapped ref
  must stay in the output (then B / C blend is the most we get from a merge; next: MiniBot's switch). B falls over /
  lies when moving = full take-over, no blend.
  CK run 2026-12-06 13:47 (verified, its output): clip tables for B / C as before (headed Critter_NonStrafing), but
  **no AnimEventInfo / ClipGeneratorData for either take-over wrapper** (it wrote B's for gate1g's merge-with-wrapped
  form at 13:05, and none for gate1e's inline animation node). Claude put the set-aside ones (same wrapper names, the
  same six events, linked Critter_NonStrafing) into "S2S Creature AnimInfo" so missing tables do not confound.
* **Result (owner + Claude's shot burst, 2026-12-06):** **B and C both walk normally** (B's six shots over ~4 s:
  upright, legs mid-stride, moving along the kerb; no death pose). So with the wrapped ref out of the merge our copy
  shows **nothing**, though its gaits name Death_Left01. Read together (supported hypothesis):
  - a wrapper whose output does not reach its wrapped ref is not used: the slot plays the vanilla graph (gate1h), or
    with tables missing the creature freezes (gate1d);
  - with both in the merge our copy does play but **blended** with the wrapped graph: idle-flavour gaits gave smaller
    steps (gate1f), death gaits cancelled the forward motion, chicken upright in place (gate1g); ours last showed
    nothing visible (gate1g C).
* **Next:** keep the wrapped ref on the output path but at zero weight, so our graph makes the whole pose: find a
  vanilla node that selects or weights its inputs by a value we can fix (MiniBot's NT_SWITCH_NODE on a variable, a
  blend node's weight), from the vanilla graphs' node types and properties, then build it.
* **Vanilla switch nodes (verified, all .agx in Starfield - Animations.ba2 + DLC archives):** 433 NT_SWITCH_NODE,
  Variable Type Event (174) / Variable (172) / Event and Variable (87); Tag Alteration Do Nothing / Prefix / Suffix
  (Prefix renames the tags below it: MiniBot's ReadyRelaxSneakSwitch). A second sheet has one row per input: name,
  Def. (the input active at start, e.g. 1stPerson_Movement's OnGround True / Jumping False), SM Evt, Param, Tag,
  Event List (the events that select it: JumpStart,JumpFall). 190 NT_BLEND_NODE (Parametric / Layer / Standard,
  weight from a variable).
* **Zero-weight test (built, gate1i; `--own-graph X=wrap-switch`, graph_fork.event_switch):** wrapped ref (1),
  assigns (2, 3), our ref (4), an event switch S2SOwnGraphSwitch (5: input S2SOwn -> 4, Def. True; S2SVanilla -> 1,
  on event S2S_VanillaGraphStart, which nothing sends; Do Nothing, blend 0), merge (6: switch, assigns). B's copy:
  death gaits (scratch edit); C's: as vanilla. B lying / falling when moving = our graph makes the whole pose; C
  moving normally = the form works for a normal graph; walking like vanilla = the switch is not used either.
  CK run 14:06: again no event tables for B / C (the set-aside ones restored by the install script).
* **Result (owner + Claude's 8-shot burst, 2026-12-06):** **C walks around normally; B stays on the spot, upright,
  turning in place** (no forward travel in ~5 s, small turns, never lies over). Unlike gate1h (wrapped ref out:
  both walk like vanilla), the switch form is used: B's movement comes from our copy, whose gaits give no forward
  motion, while its idle / turning (the vanilla Creature_IdleTurning ref inside our copy, untouched) plays; C's copy
  with vanilla gaits walks normally. **Supported: our renamed graph drives the creature through the switch wrapper,
  the wrapped graph at zero weight.** The death pose itself never shows because the actor never enters a gait (the
  pathing presumably needs the clip's forward motion). **Unresolved:** a visual proof of no blending; the cleanest:
  in our copy of Critter_NonStrafing, point the Alive / Knockdown / Death switch's Alive input at Death (the copy's
  node 3): full control = the chicken lies as dead while alive.
* **Full-control test (built, gate1j = gate1i + two scratch rewires in our copies, no CK change):** B's
  IdleLocomotion switch sends Idle to the locomotion state machine (its gaits all Death_Left01), so the standing
  chicken plays the death clip too; C's Critter_NonStrafing switch sends Alive to Death (Critter_Deaths). Reading:
  either chicken lying or keeling over while alive = our graph makes the whole pose (no blend with the wrapped
  graph); upright and normal = something else still drives it.
* **Result (owner + Claude's 8-shot burst, 2026-12-06):** **B in place doing its idles, upright; C walks around
  normally, upright** (both side by side in the shots). C's Alive -> Death rewire shows nothing, B's idle -> death-gait
  rewire shows nothing: **the pose is not made by our copy** (correction of the gate1i reading "our renamed graph
  drives the creature"). What our copy does change: B's gaits (Death_Left01 since gate1g) keep it from travelling.
  Supported hypothesis: our copy is loaded and its locomotion clips feed movement (pathing / speed), while the pose
  comes from the graph the CK tables name: the set for (folder, wrapper) lists the graph file and clips to load
  (AnimationFileData: count, then AnimTextData\Tables\Graphs\Critter_NonStrafing.agx, then the .af files), and the CK
  always names the wrapped vanilla graph there.
* **Table test (built, gate1k):** B's copy also gets Alive -> Death; B's tables in "S2S Creature AnimInfo"
  (AnimationFileData 5325167058098254104, AnimEventInfo 3012489496) hand-edited to name
  S2S_ChickenB_Critter_NonStrafing.agx (originals in C:\Modding\work\s2s\animinfo_stale\2026-12-06_gate1j_tables).
  B lying as dead = the tables decide which graph makes the pose (we can write them ourselves); unchanged = not the
  tables either.
* **Result (owner, screenshot, 2026-12-06):** **B upright and stiff (frozen)**, where gate1j's B idled. So the set's
  table does decide which graph makes the pose, and a table naming our renamed copy freezes the creature, like
  every renamed graph so far. Tables restored to the CK's after the test.
* **How the DLC adds graphs (verified, SFBGS050 - Main.ba2):** every set table and AnimEventInfo names only vanilla
  graphs (NPC_Gun, Player_Gun, 1stPerson_Gun, Furniture, Creature_Strafing); the wrappers' own content is inline
  (MiniBot: embedded state machine + blend tree) or a plain ref merged after the wrapped graph:
  SFBGS050_Player_Revolver_Wrapping = Player_Gun (wrapped) + merge (1, plain ref SFBGS050_RevolverAssembly), the
  new graph (switch, cumulative animation, embedded state machine; tags Idle / FireSingle / BoltCharge) never named
  in a table. That is our gate1g C form; there our copy showed nothing over the full-body wrapped graph (the
  revolver's graph presumably moves bones Player_Gun leaves alone).
* **Next candidate:** content inline in the wrapper as embedded state machines (MiniBot's form), so the CK indexes
  its clip generators under the wrapper's own set; then make it the pose source over the wrapped graph.
* **Embedded test (built, gate1l; `--own-graph X=embed-switch` / `embed-merge`, graph_fork.embed_blend_tree):** no
  copies. An NT_BLEND_TREE_EMBEDDED in the wrapper laid out as MiniBot's AdditiveWheelControl (header, Blend Tree
  Name sheet, `<graph>`, Link_Style, inner nodes, empty Blend Tree Name and Swap Graph Events sheets) holding one
  animation node, TagName Death_Left01. B: behind the event switch (default) as gate1i; C: merged after the wrapped
  graph (revolver order). graph_fork.wrapper now renames the template (wrapped ref, Name, Blend Tree Name) before
  inserting our node (it had renamed the embedded tree's names too; caught by the unit test). Readings: B and / or C
  keeling over = content inside the wrapper draws the pose (the dragon's graph goes in inline); which of the two =
  switch or merge; frozen = the embedded tree breaks the graph; upright = not drawn.
  CK run (2026-12-06 15:14, **verified**): no AnimEventInfo / ClipGeneratorData for B or C again (the set-aside ones
  restored); B's set table (AnimationFileData 5325167058098254104) is byte-identical to gate1j's (1656 bytes, still
  names Critter_NonStrafing.agx, 32 clips). Death_Left01 was in it already (the chicken's own converted clips), so
  the set table is not what decides this round; AnimationOffsets for B and C name no Death_ clip (as before).
  In game (2026-12-07, owner + shot burst): **B and C both lie on their backs, legs up, head down** (owner: "both
  ragdolled"). First round in which our content changed the pose, in both forms (switch default and merged last).
  **Supported hypothesis:** the embedded tree's clip draws the pose: the legs stay rigid straight up across a 6 s
  burst while the owner hits them, which a physics ragdoll would let fall; a held last frame of a death clip would not.
  Not yet excluded: the graph breaking into a ragdoll. Next, without a rebuild: on B, `sae S2S_VanillaGraphStart`
  (the switch's other input) should stand it back up and walk it, which a broken graph would not; then embed a
  non-death clip (WalkForward: walking in place upright) to settle it.
  **Correction (same day, verified by console):** `sae S2S_VanillaGraphStart` on B: "The anim event
  'S2S_VanillaGraphStart' was not processed by the graph." Control `sae StaggerStart` (an Event List entry of
  Critter_NonStrafing's Idle/Stagger switch): processed on A, **not processed on B nor on C**. C runs the wrapped
  graph first, so its vanilla part should have taken it. Read as: the embedded tree stops the whole graph in both
  forms and the lying chickens are a broken graph (supported hypothesis; the clip reading above is withdrawn).
  **Open confound:** a dead actor's root sits in Critter_Root's Dead branch, which would leave Stagger and our
  wrapper inactive too, and the owner had punched B and C before (a chicken dies of one punch). Next: a fresh,
  untouched C, `getdead`, then `sae StaggerStart`.
  Fresh C (FF019B28, 2026-12-07, owner's console): `GetDead >> 0.00`; the **first** `sae StaggerStart` printed no
  error (processed) but showed nothing (on A the stagger shakes the screen); the **second** was "not processed".
  So C's graph runs and its vanilla part takes events: the broken-graph reading is **not** supported for C, and the
  earlier rejections may be repeat sends (Critter_NonStrafing's switch stays in Stagger until StaggerStop /
  StaggerEnd). Unresolved: whether A also rejects a second StaggerStart; B's first event on a fresh spawn. C's pose
  in the shot: upright but hunched forward, head down.
  Follow-up (owner, same day): on **A** a second StaggerStart straight after the first is "not processed" too, then
  the screen shakes (the stagger plays) and StaggerStart is taken again. On **C** the screen never shakes and no
  StaggerStart is taken after the first; after `resurrect` the first one is taken again (resurrect resets the
  actor, so weak evidence). **Supported hypothesis:** C's graph runs and its switches take events, but with our
  embedded tree merged last the wrapped graph's clips do not play: the stagger clip never shows, its end event
  (StaggerStop / StaggerEnd) never comes, and Critter_NonStrafing's switch stays in Stagger. So the pose is ours,
  and the earlier "broken graph" reading is withdrawn for C. Unresolved: why B's switch ignores our own event
  (S2S_VanillaGraphStart); whether the lying / hunched pose is Death_Left01 itself. Next: embed a clip that cannot
  pass for a ragdoll (Idle_Flavor01, upright: a chicken gliding along while doing its idle = our clip).
* **Wolf test (built, gate1m, 2026-12-07):** the chicken is too hard to read in game (owner), so gate 1 moves to the
  wolf, whose template (QuadrupedA) is the ground dragon's too. QuadrupedARace: NAM6 Creature_Root, SGNM
  Creature_NonStrafing (verified, Starfield.esm); FlyerA and MantaA (the flying races) share Creature_Root. Template
  wrapper: SwimmerARace's Creature_Wrapping_SwimmerA (merge as node 1 of wrapped ref Creature_Flying + two assigns;
  graph_fork.wrapper now finds the output merge as the merge no node links, and puts ours after the last node when
  that merge is not last). wolfb (slot 4, NPC 0x813): embed-merge with Threat_Intimidate01 (Skyrim's AggroWarning1
  snarl, an unprefixed tag) merged after the wrapped graph; the plain wolf (0x807) is the control; the chickens go
  back to the plain wrapper. Readings: wolf B snarling in place or gliding along while snarling = our clip owns the
  pose (gate 1 passes in the wrapper form); moving like the plain wolf = not shown; frozen / limp = broken. Console:
  `sae StaggerStart` on each (taken once then stuck = vanilla clips not playing under ours, as chicken C).
  CK run (2026-12-07 19:32, verified): **the first AnimEventInfo / ClipGeneratorData the CK wrote for a wrapper with
  content of ours** (113531762, 38 events, S2S_WolfB_Wrapping over Creature_NonStrafing); wolf B's set
  (AnimationFileData 14699098212837645170, 114 clips) lists only clips the wrapped chain plays: **Threat_Intimidate01
  is not in it** (the chicken's Death_Left01 happened to be). So the embedded clip is switched to
  StaggerBackwardLarge (in the set; Skyrim's StaggerBackLarge, upright; the plain wolf plays it only when hit); the
  set and event tables do not depend on the embedded tag, so only the wrapper was replaced (no CK rerun).
  CK warnings for the gate1l run (EditorWarnings.txt, 15:14): nothing about our graphs (only vanilla ANIMATION
  notes). Critter_Root / Critter_NonStrafing animation nodes all leave Speed Multiplier empty (no Speed variable).
  Diff against MiniBot's (Creature_Strafing_MinibotG_Wrapping, the smallest top-level embedded tree in a shipped
  wrapper; verified, scratch embed_diff.py): container identical (header, Out id 1, Blend Tree Name sheet, `<graph>`,
  Link_Style 0, empty Blend Tree Name and Swap Graph Events sheets, CRLF throughout); inner animation node identical
  but for TagName and Speed Multiplier (theirs `Speed`, ours empty as in Critter_NonStrafing's node); theirs ends in
  a one-input switch after the animation node. MiniBot's wrapper ships AnimEventInfo / ClipGeneratorData
  (4049124629) naming only the wrapped graph's event clips, not Spin: the inline clip is not looked up there.
* **Wolf test, result (owner, 2026-12-07 21:4x):** "the plain wolf moves and runs but wolf b just stands there with
  his animations". Shot burst (10 shots over ~9 s, scratch shots1m_game, tgm on): wolf B stands on the spot facing
  the camera, legs braced, head low, mouth open; between shots only the head and neck shift (pixel diff ~1-3k px,
  all on the wolf). It never shows the big backward stagger. **Verified:** wolf B's wrapper changes the creature
  (the plain wolf, same race template and AI, runs), so the game loads and runs our wrapper and its added node.
  **Supported hypothesis:** with our embedded tree merged after the wrapped graph, the wrapped graph's poses still
  show (the stance looks like a wolf's combat stance, not a stagger frame), but locomotion stops. This is chicken C
  again (stuck in place, one StaggerStart then nothing). **Unresolved:** whether StaggerBackwardLarge plays once at
  spawn and then holds; whether wolf B turns to face the player (AI running, movement blocked) or not at all. The
  empty Speed Multiplier is not the cause by itself: vanilla Creature_NonStrafing_IdleLocomotion leaves it empty on
  11 nodes (scratch speed2.py).
  Follow-up (owner, same evening): wolf B is hostile; when the player comes close **it attacks and turns to face the
  player**. So its AI runs and the wrapped graph's in-place clips (attacks, turning) play under our merge; only
  travel is missing. The chicken C reading "the wrapped graph's clips do not play" is too strong: on the wolf they
  do. **Supported hypothesis:** with our node merged last, the pose comes from the wrapped graph but the motion
  (translation) does not reach the actor, either because the merge takes it from our node (whose clip may not
  resolve) or because the SwimmerA-based wrapper itself stops it (its two assigns are only look-at limits and blend
  times, verified). Next: wolf B embeds RunForward (forward motion, in the set): sliding forward all the time = our
  clip's motion is used (gate 1 passes); and a plain-wrapper wolf (no node of ours) as the control for the wrapper.
* **Gate 1n (built and installed 2026-12-07 21:52):** wolf B embed-merge with RunForward; wolf C (slot 5, NPC 0x817)
  the plain QuadrupedA wrapper (SwimmerA-based, no node of ours) over Creature_NonStrafing. CK run (verified): wolf
  C's AnimEventInfo / ClipGeneratorData 2613819908 and set 5789627587047963140 (114 clips) written. Readings: wolf C
  stands still = the wrapper stops travel (our node not to blame); wolf C runs and wolf B slides forward all the time
  = our clip's motion is used (gate 1 passes); wolf C runs and wolf B still stands = our clip does not resolve.
  Result (owner, 2026-12-08): "they all run and move around" (plain wolf, B and C). **Verified:** the plain
  SwimmerA-based wrapper does not stop travel (C). Wolf B travels with RunForward where in 1m it stood with
  StaggerBackwardLarge. **Correction (same day):** that is not a one-variable change. In 1m the CK ran while the
  wrapper named Threat_Intimidate01 and the tag was swapped afterwards without a rerun; in 1n the CK ran with
  RunForward in place (wolf B's AnimationOffsets rewritten 21:51). So 1m's standing wolf may be stale tables as much
  as the stagger clip; "the game resolves our embedded clip" is **unresolved**, not verified.
  Check (owner): `tai` on each: **all three freeze**, wolf B included; no forward slide. Read as: tai stops the
  actor's movement altogether in Starfield, so the check does not separate them (unresolved whether the graph keeps
  animating under tai). **Status of gate 1:** our content has changed movement (gate1i / 1j / 1m) and once the pose
  (gate1l, chickens on their backs: a death clip, so a ragdoll is not excluded); an upright pose made by our clip
  has not been seen.
* **Gate 1o (built and installed 2026-12-08 18:03):** both test wolves embed JumpRunForwardFallLoop (the mid-air
  fall loop: upright, legs stretched, nothing a ragdoll or a normal wolf shows on the ground; in both sets). Wolf B
  embed-switch (our tree the switch's default, the wrapped graph behind S2S_VanillaGraphStart), wolf C embed-merge;
  the plain wolf is the control. CK run twice: the first left the wolves' AnimEventInfo / ClipGeneratorData from
  earlier rounds (it does not rewrite existing ones); those were set aside (C:\Modding\work\s2s\animinfo_stale\
  2026-12-08_gate1o_wolf_events) and the second run wrote them fresh (18:03). **Verified:** the fresh tables equal the
  old ones (AnimEventInfo identical; ClipGeneratorData the same entries in another order), so the event tables do
  not depend on the wrapper's content (merge or switch, embedded clip); the 1m confound is only AnimationOffsets.
  Readings: a test wolf in the mid-air pose on the ground = our clip draws the pose (gate 1 passes, in that form);
  both normal = our clip does not draw the pose in either form.
  Result (owner, 2026-12-08): "A was normal, B just stood in its standing idle, and C kindve slid slightly moving its
  legs". Neither test wolf ever showed the mid-air pose. B (our tree the switch's default) stands in the vanilla
  standing idle and does not travel; C (merged) slides a little with its legs moving. **Supported hypothesis, now
  over six rounds (gate1i, 1j, 1k, 1m, 1n, 1o):** the wrapper's own content changes how the actor travels (stuck,
  sliding) but never draws the pose: even with the switch on our branch, B's pose is the vanilla idle. The pose
  comes from the graph the set tables name (the wrapped vanilla graph, gate1j / 1k), and a table naming a graph of
  ours freezes the actor (gate1k). Only gate1l's lying chickens ever changed the pose, with a death clip (ragdoll
  not excluded). What does draw the pose (verified, split test 2026-12-03): a loose vanilla-named graph (the
  trilobite's Critter_NonStrafing_IdleLocomotion.agx with walk / run swapped) and, every creature so far, vanilla
  graph tags filled with our clips per race. **Gate 1 verdict (proposed):** own content in a wrapper is a dead end
  for the pose; the dragon goes on a vanilla flying graph (FlyerA's) with Skyrim's dragon clips under its tags, and
  any behaviour it lacks is added to a loose override of that vanilla graph, behind a variable or event only the
  dragon sets.

## Gate 2 (2026-12-08, owner: "Yes, start gate 2")
* **Gate 2a (built and installed 18:51):** Skyrim's dragon (DragonRace, dragon.nif, its 84-bone skeleton) on
  FlyerARace's vanilla graphs (Creature_Root / Creature_Flying), no graph of ours: creature_profile template
  `flyera` (read from Starfield.esm / Animations.ba2 / the rig: shell FlyerA_mrRigRoot, body level 4, 38
  descriptors; the Bat's audio-template NPC 0x229011 borrowed), scripts/npc/creatures/dragon.json (slot 6, NPC
  0x81B). Clips: Idle MTIdle_Hover, SoarForward MTForward_Glide, RunForward MTFastForward_Flap, WalkForward
  MTFeatherSlow, PitchUp / Down MTAscend_Climb / MTDescend_Dive, TurnLeft / Right MTBankLeft / Right, the power
  attack Shout_HoverExhaleFlame (no fire), staggers / hits the hover and flight hits, deaths MTDeathIntro. The perch
  furniture is left out (the build writes descriptors flat by name: its Idle would replace the hover idle). CK run
  (verified): the dragon's set AnimationFileData 14572916692505685073 (34 clips) and AnimationOffsets written; no
  AnimEventInfo needed (vanilla Creature_Flying's ship). Question: does it fly the FlyerA way (always airborne),
  and do its wings move with the clips.
* **Gate 2a result (owner, 5 screenshots, 2026-12-08):** **the dragon is in and flies**: wings flapping, gliding,
  banking, high over the valley, Skyrim's dragon body and wings intact in forward flight. Only when it flaps in one
  place (hovering, turning to the player) "the wing glitches out": shot 1 shows both wings folded to thin poles.
  **Cause (verified, Animations.ba2 + CALUMI read-back):** 13 of FlyerA's 38 descriptors carry `<flag>Additive</flag>`
  (WalkLeft / WalkRight / WalkBackward and their starts, RunForward_Start, WalkForward_Start, TurnLeft / TurnRight,
  LeanRight, PitchUp / PitchDown); vanilla ones are one-frame poses on a few bones (TurnRight 15, LeanRight COM +
  C_spine, PitchUp COM only) whose untouched bones sit at the rig's rest. Our build put full Skyrim poses there
  (the hover idle in the strafe slots, the banks and climb / dive in the turn / pitch slots), which the engine added
  on top of the hover. **Fix (2026-12-08):** every additive slot gets the rest pose (creature.additive_neutral, the
  default for all creatures: QuadrupedA's flinches / LookDirections and Critter's Idle_FlavorLoops had the same
  fault). Supported hypothesis: Starfield adds the difference from the rig's rest. Clip contents only (same names):
  no CK run; installed. Next: real bank / pitch deltas in those slots.
* **2c (2026-12-08), turning while hovering** (owner: "the hover looks fine its the turning while hovering"). Two
  causes, both fixed, installed, not yet retested:
  * Descriptor events were scaled by the largest event frame instead of the vanilla clip's length, so every loop's
    mid-cycle SyncRightFoot sat on our last frame (dragon Idle 30 of 30; vanilla 13 of 26). Fix: af_writer.af_frames
    reads the length from the .af header (u16 at byte 44; **verified** against CALUMI read-back on five FlyerA clips;
    the format word at byte 40 is 5 on all 17821 actor clips). Applies to every creature.
  * WalkForward was MTFeatherSlow, which holds the wings still (wing tip height 199-204 over 41 frames; the hover
    sweeps -179 to 495). FlyerA blends Idle and WalkForward by speed, and a hovering turn has a little speed. Now the
    flap (MTFastForward_Flap, 31 frames like the hover).

## Flight AI in Starfield.exe (2026-12-08, headless Ghidra)
Starfield 1.16.244 (MD5 0a73ecdc1d54b14a91818cddeb03aa9e, the installed exe), the owner's analysed project
`Starfiled 44`, scripts/re/ghidra_query.py (read-only). Owner's question: would the Fallout 4 decomp help? We already
have Starfield's own binary analysed, so the question went straight to it.
* **verified (RTTI names in the binary):** Skyrim's dragon flight stack is present:
  * path requests `PathingRequestFly`, `FlyAction`, `FlyHover`, `FlyLand`, `FlyOrbit`, `FlyTakeOff`; movement
    messages `MovementMessageTakeOff`, `MovementMessageBeginLandingApproach`;
  * package procedures `BGSProcedureOrbit`, `BGSProcedureHover`, `BGSProcedureFlightGrab` (with exec states);
  * combat: `CombatBehaviorTreeFlight` (vtable 0x144cec668, referenced in FUN_1401d91b0), `CombatPathRequestFlight`,
    `Hover`, `Landing`, `FlyingAttack`;
  * settings `fCombatDiveBombChanceMin/Max`, `fCombatDiveBombSlowDownDistance`, `fCombatHoverChanceMin/Max`,
    `fCombatFlyingAttackChanceMin/Max`, `fCombatFlyingAttackTargetDistanceThreshold`, `fCombatPerchAttackTimeMax`,
    `fFlyingActorDefaultTurningSpeed`.
  * Fly / FlyAction / FlyHover request vtables are referenced from FUN_140ea4910, FUN_140ea49b0, FUN_140ea4e70,
    FUN_140eaad70, FUN_140ea55e0, FUN_141d319d0 (code that builds them).
* **unresolved:** whether this runs for a creature today, and what switches an actor onto the flight combat tree
  (in Skyrim: the race's flight flag plus the combat style's flight values, hover / dive bomb / ground attack / perch
  chances). FlyerA flies low and straight at the player, which looks like its combat style's values, not missing code.
* (Most of this list was already in the Findings above from flight_probe's RTTI scan; what is new is below.)
* **What sends an actor into flight combat (verified, decompiled):** FUN_1401d91b0 only registers the tree under the
  name "Flight". `CombatBehaviorTreeMovement` (FUN_141d84110) builds a "Flight Link" value node: FUN_1418db1e0(actor)
  OR `ActorState::GetFlyState() != <constant>`. FUN_1418db1e0 is true when actor+0x4b0 has bit 0x80, the graph bool
  `Injured` is false, actor+0xfc has bit 7 set and bit 4 clear, and the actor value at slot 0x21 (`Health`) is > 0.
  * **supported hypothesis:** bit 0x80 is the race's "Flies" flag (Skyrim's RACE DATA bit 7, same value); not traced
    to where +0x4b0 is filled. The fly-state constant was not read (likely "none").
  * So the switch is not a special setting: a creature that flies and is healthy is on the flight tree. FlyerA flies,
    so our dragon almost certainly already runs it.
* **What steers it is the combat style's CSFL** (the fCombat*Min/Max settings are only registered in their
  initialisers here; their readers were not found by xref, they are probably read through the tree's expressions).
  * Our dragon NPC (copied from the Bat audio template) has **no combat style**: no FlyerARace NPC in Starfield.esm
    has one (verified, flight_probe). The CCT flyers' cs_CCT_Flyer_Flanking_Balanced is referenced by no NPC_ record.
  * Starfield has no default-object combat style for NPCs (DFOB: only the player bot and power armour styles).
  * **supported hypothesis:** without one, the engine uses a built-in default with the record defaults every generic
    style carries: hover 0.5, **dive bomb 1.0**, ground attack 0.5, hover time 0.5, ground attack time 0.5, perch
    0.5 / 0.5, flying attack 0.75. A dive-bomb chance of 1.0 fits the owner's report ("so low and right at me").
    Skyrim's csDragon: hover 0.52, dive bomb 0.36, ground attack 0.85, hover time 0.42, ground attack time 1.0,
    perch 0.5 / 0.5, flying attack 0.75.
  * Landing (Skyrim's ground attack) also needs what FlyerA lacks: separate ground / flying movement types and a
    graph with take-off and landing (Findings above), so a combat style alone can make it circle and hover more, not
    land.
* Next: the dragon gets its own CSTY (a copy of cs_CCT_Flyer_Flanking_Balanced, CSFL = csDragon's) and the NPC points
  at it; in game: does it orbit and hover instead of diving straight in. Then the movement types and landing graph.

## Switching between landing and flying (2026-12-08, owner: "getting it to switch between landing and flying like Skyrims")
* **Engine side present (verified, FUN_141adfe20):** the animation-event handlers Skyrim's dragon graph drives are
  registered by name in Starfield's handler factory (`IHandlerFunctor<Actor,BSFixedString>`): FlightTakeOff,
  FlightCruising, FlightHovering, FlightLanding, FlightPerching, FlightLand, FlightLandEnd, FlightAction,
  FlightActionEntryEnd, FlightActionEnd, FlightCrashLandStart (each `...Handler`), plus TakeOffInitiateComplete.
  **unresolved:** which graph event names reach which handler (no event-to-handler table in Starfield.esm or the
  archives; the handler names are only in code) and what each handler does.
* **Graph side: the one-graph route is closed.** Skyrim does it inside one graph (DragonBehavior switches on the
  movement type). **Correction (same day, owner asked whether this was fully confirmed):** it was first written
  here as "gate 1 showed a graph of our own content never draws", which overstates gate 1. What gate 1 supports
  (six rounds, never verified; several rounds confounded by stale CK tables, and `tai` did not separate them) is
  narrower: content in a **wrapper**, or a **new-named** graph, has not drawn the pose. A graph edited under a
  **vanilla name** (a loose override) did draw (verified, the trilobite split test, 2026-12-03), but that test only
  swapped two tags; adding new states or nodes to a vanilla-named override is untested. Why a new-named graph
  freezes (gate1k) was never traced in the code; with the Ghidra project it can be. So two routes stay open: a
  loose override of Creature_Flying.agx with landing / take-off states behind a variable only the dragon sets (the
  gate 1 verdict's own fallback; it touches every FlyerA creature's graph and needs the CK tables for the new tags),
  and the two-subgraph route below.
* **Candidate route with vanilla graphs only (supported hypothesis):** Starfield races list several subgraphs, each
  with its own animation folder (verified, Starfield.esm): `SGNM` graph, `SAPT` folder(s), `SRAF` flags (01 / 02 / 06
  / 07 seen), optional `SAKD` / `STKD` keywords (QuadrupedARace's bask furniture is picked by STKD AnimFurnBask).
  Creature_Root's Swap Graph node lists Creature_Flying, Creature_NonStrafing, Creature_Strafing, Furniture and Ambush.
  A dragon race could carry Creature_Flying with `...\Dragon\Flying` (the current clips) and Creature_NonStrafing with
  `...\Dragon\Ground` (the ground dragon's QuadrupedA-style clips), and swap between them on landing / take-off.
  Unknown: what picks an entry (the SRAF values, actor keywords), whether a swap happens while the actor is loaded,
  and whether a movement-type change (FLMV <-> WKMV) or a keyword can trigger it.
* Next (offline, Ghidra): the code that reads a race's SGNM / SAPT / SRAF / SAKD entries and picks one, and when it
  runs again; and the FlightLandEnd / FlightTakeOff handlers (do they change the movement type).

## Why a new-named graph freezes: first trace (2026-12-08, headless Ghidra; owner: "Yes")
Starfield 1.16.244, project `Starfiled 44`, scripts/re/ghidra_query.py. Not answered yet; what the code shows so far:
* **How graphs get loaded (verified, decompiled):**
  * At startup FUN_142211350 lists the resource directory `Meshes\AnimTextData\Tables\Graphs\` (an
    `SDirectory2::TDirectoryIDIterator`) and queues every `.agx` (callback FUN_142219580 -> FUN_1422b3340), then a
    second list kept by `AnimationFileListener` (+0xc8 count / +0xd0 data).
  * `AnimationFileListener` (vtable 0x144d58420, callback FUN_1422ab9a0) reacts to archives registered later whose
    name is `Starfield - Animations.ba2` or matches `.* - Main[0-9]*\.ba2`: it collects the ids of their
    AnimationOffsets and AnimationStanceData files and the paths of their `.afx` / `.rig` files (that second list).
    Their `.agx` files pass its first extension test but are **not** stored.
  * A graph is looked up by name in the loaded-graph map (FUN_142216cf0: `AnimTextData\Tables\Graphs\%s.agx`, map at
    +0x80; no load there). On demand, the per-set job FUN_1422c5620 reads `AnimationOffsets\<set id>.txt` by name
    (FUN_1422b6540, so loose tables are found) and queues the files it names through the same loader (FUN_1422b3580).
  * Our loose new-named wrappers do load and run (gate 1n wolf C, chicken A), so a loose new name in that folder is
    reachable (supported: by the startup listing or the on-demand path; which one is not traced).
* **Ruled out (verified):** the global tables `anim_*.xtbl` (Animations.ba2; SFBGS050 ships none) name no graph, so
  a graph-name registry there is not it.
* **Found on the way (verified, archives):** `GeneratedSubgraphData\<race>.txt` (28 vanilla races, 5 in SFBGS050)
  lists a race's subgraphs as Role / Perspective / Actor keyword(s) / Target keyword(s) / graph / animation folders.
  HumanRace has 1607 rows, its MT role picked by actor keyword (AnimArchetypeAngry, Injured ...) with per-keyword
  folders under NPC_MT_Wrapping.agx; QuadrupedARace's Weapon role by AnimArchetypeCreatureSmall, furniture by
  target keyword. So **shipped races pick subgraphs by actor keywords**, which backs the two-subgraph landing route.
  Our S2S races have no such file, and our CK output has no AnimationStanceData (vanilla: one per set, 1889); our
  creatures animate without both.
* **Still unresolved:** the cause of the freeze. Candidates left: a graph referenced only from inside another graph
  is never queued (no record, no table names it); per-graph data keyed by the graph's hash that only vanilla names
  have. Cheapest decisive check (one in-game test): the loose override that worked (the trilobite's
  Critter_NonStrafing_IdleLocomotion.agx), with one Graph Ref pointed at a byte-identical copy of its child under a
  new name. Frozen = new names referenced from inside a graph are the problem; normal = they are not, and the
  earlier freezes came from the root or the tables.
* **New-name test (built and installed 2026-12-08, owner: "Yes"):** chain Critter_NonStrafing -> graph ref
  Critter_NonStrafing_Pathing -> graph ref Critter_NonStrafing_IdleLocomotion (verified, Animations.ba2). The CK
  tables of Critter_NonStrafing (ClipGeneratorData / AnimEventInfo 4632244) name only Critter_NonStrafing.agx, not its
  children (verified), so no CK run. Loose, in "S2S Creature AnimInfo\Meshes\AnimTextData\Tables\Graphs": the vanilla
  Critter_NonStrafing_Pathing.agx with only its Graph Ref value changed to S2S_Test_IdleLocomotion (one line; the
  state-name label left as is), and S2S_Test_IdleLocomotion.agx, byte-identical to the vanilla IdleLocomotion (its
  internal <Name> still the vanilla path). Affects every critter on Critter_NonStrafing (trilobites, the chickens).
  In game: vanilla trilobite `player.placeatme 2C180F`. Walks and idles normally = a new-named graph referenced from
  inside a graph loads and plays; frozen = it does not (then a control: the same Pathing override with the vanilla
  ref, to rule out the override itself). Remove both files after the test.
  **Result (owner, 2026-12-08, screenshot):** the vanilla trilobite "isnt moving": it sits still on the ground. Both
  files moved to C:\Modding\work\s2s\animinfo_stale\2026-12-08_newname_test. **Control (installed):** the same loose
  Critter_NonStrafing_Pathing.agx byte-identical to vanilla (ref unchanged). Trilobite moves = the new name alone
  freezes it (verified once the control passes); still = a loose override of this graph freezes on its own.
  **Control result (owner, 2026-12-08): "it moved like it should".** **Verified:** a loose graph under a new name,
  named only by a Graph Ref in another graph, freezes the actor; the same graph under its vanilla name plays.
  (Narrowed by the header test below: only while the copy's `<Name>` header still names the vanilla file.)
  **Supported hypothesis (code + all gate 1 results):** a Graph Ref only looks the name up among loaded graphs
  (FUN_142216cf0); graphs are loaded by the startup listing of the graphs folder (through the file index) or on
  demand when a set's tables name them; the listener for `- Main` archives skips `.agx`. So a new name is loaded only
  when a table names it (our wrappers; gate1k's renamed copy, whose own children then failed). Unverified link: that
  the startup listing misses loose files. Next: Ghidra on what feeds the index; then a startup-archive test (the
  copy packed in an archive on sResourceArchiveList).
  **Ghidra, what lists folders (verified):** only six functions call FindFirstFile*: crash dumps (`*.dmp`), saves
  (`.sfs`), a Radeon developer panel probe, and a generic folder lister (FUN_1428e1a10). The loose-file location
  (`BSResource::LooseFileLocation`, vtable 0x144d9d0b8) has a recursive scan through it (slot FUN_1427fac10 ->
  FUN_1427f9b30, a visitor called per file); its other slots open / stat / delete single files. **Unresolved:**
  whether that scan ever feeds the directory index the startup graph listing reads; the in-game result says the
  listing missed our loose new name.
  **Startup-archive test (built, not installed: it changes the owner's StarfieldCustom.ini):** S2SGraphTest.ba2
  (Archive2, General, uncompressed; one file, the byte-identical copy as S2S_Test_IdleLocomotion.agx) for
  sResourceArchiveList (in StarfieldCustom.ini, which MO2 uses: LocalSettings=false), plus the renamed-ref
  Pathing override again. Scratch install_archive_test.ps1 (ini backed up first) / uninstall_archive_test.ps1.
  Trilobite moves = a new-named graph loads when archived at startup (a shipping route for our own graphs);
  frozen = the folder listing is not the cause.
  **Startup-archive result (2026-12-09, run by Claude; owner: "Yes install and test step 2"): frozen.** Started
  through MO2 (sfse_loader), loaded the Sven and Hilde's house autosave, `player.placeatme 2C180F`. Over about 20 s
  the trilobite stays upright in one pose; across shots 1.2 to 2 s apart, its box (860,160)-(1130,710) changes no more
  than the still wall behind it: mean grey difference 0.18 to 0.21 against 0.20 for the wall. The one larger
  difference was a subtitle crossing the box. The game read the archive: its last-access time 11:39:01 is 38 s after
  the game started (11:38:23; last-access updates are on). That shows the file was read, not that it was parsed
  (supported). **Verified:** a new-named graph named only by a Graph Ref also freezes when it sits in an archive on
  sResourceArchiveList. So loose versus archived is not the cause, and the startup folder listing is ruled out as the
  only gap. **Supported hypothesis (the remaining one):** a graph is loaded only when the startup listing or a set's
  tables name it. Our table-named wrappers play; this ref-only child and gate 1k's children did not. Next decisive
  check: the same renamed child, named in the CK tables as well, for example by its own ClipGeneratorData /
  AnimEventInfo entry. Undone: ini identical to its backup. The archive and the override are in
  `2026-12-08_newname_test\after_archive_test`; the graphs folder holds no critter override.
  **Correction (same day):** that table check does not exist. Each set's AnimationOffsets names exactly one graph,
  the set's own (V5, one length-prefixed graph path, then its clip entries; verified on
  6651465342780878516, Critter / Critter_NonStrafing). The root's AnimEventInfo / ClipGeneratorData 4632244 do not
  name Pathing or IdleLocomotion either. So no table names any vanilla child graph. The "table" hypothesis above is
  withdrawn. A confound both earlier tests shared: the renamed copy was byte-identical, so its `<Name>` header still
  read `...\Graphs\Critter_NonStrafing_IdleLocomotion.agx`.
* **Header test (2026-12-09, run by Claude; owner: "yes"):** the same loose pair as the first new-name test, but the
  copy's line 2 changed to `<Name>Data\Meshes\AnimTextData\Tables\Graphs\S2S_Test_IdleLocomotion.agx</Name>`. It is
  the only changed line (54950 -> 54939 bytes), with no archive, no ini change and no CK run. Same save and the same
  `player.placeatme 2C180F`. (The game asked about a different Creations load order this time; Claude chose
  "Current", which keeps the MO2 order.) **Result: the trilobite walks.** In an 8-shot burst 1.2 s apart it lies flat
  in its normal pose, turns and walks out of frame within about 4 s (scratch n_sheet.png).
  **Verified:** a new-named graph named only by a Graph Ref loads and plays, loose, when its `<Name>` header names
  its own file. With the header still naming the vanilla file it freezes. **Correction:** the earlier "verified: a
  loose graph under a new name ... freezes" holds only for a copy whose header was not renamed. The archive test's
  conclusion (archive vs loose is not the cause) stands, for the same reason. **Supported hypothesis (not traced in
  code):** the game registers a loaded graph under its `<Name>` header, not its file name, and a Graph Ref looks up
  that map (FUN_142216cf0). graph_fork already renames the header, so gate 1's freezes are not explained by this.
  They had other causes: the renamed roots (roots are fixed) and gate1k's set table.
  **What it opens:** the dragon's own graph can be new-named files, referenced by a Graph Ref from a loose override
  of a vanilla graph (as Pathing here), as long as each header names its file. Not yet shown: that the copy's own
  content plays. It was byte-identical to vanilla apart from the header, so a moving trilobite cannot tell.
  Cheapest check: the same pair with the copy's WalkForward / RunForward retagged to an unmistakable clip. Test
  files moved to `2026-12-08_newname_test\after_name_test`; the graphs folder holds no critter override.
* **Content test (2026-12-09, run by Claude; owner: "Yes"):** the header-test pair, with all six gait tags in the copy
  (Walk / Jog / Run, Forward / Backward) set to Death_Left01. That clip is in the Critter set
  6651465342780878516. Idle comes from a Graph Ref to the shared Creature_IdleTurning, so it stays vanilla. Six lines
  changed, nothing else. Same save, "Current" load order again, `player.placeatme 2C180F`. **Result: the trilobite
  never travels.** It stays on one spot for about 40 s over two bursts (12 shots 0.7 s apart, then 12 more after a
  second placeatme; only one trilobite was in view). It is not frozen: its box changes 1.2 to 1.9 grey levels between
  shots, against 0.3 for the wall; the frozen copy changed no more than the wall. In the header test (gaits vanilla,
  otherwise identical) it walked out of frame within 4 s. **Supported hypothesis:** the copy's own gait nodes play.
  The death clip has no forward motion, so it never gets going, as gate1g's chicken did. **Not verified:** the pose
  could not be read from the first-person view straight down (shell top only); `tfc` for a side view did not take.
  There is one control sample, and when a critter starts wandering varies. A decisive next form, readable from
  above: gaits set to TurnInPlace_Right90 (in the set), so a trilobite that tries to walk spins on the spot, plus
  the header-only copy re-run in the same session as the control. Test files moved to
  `2026-12-08_newname_test\after_content_test`.
* **Spin test (2026-12-09, run by Claude; owner: "Yes"):** the header-test pair with all six gait tags set to
  TurnInPlace_Right90 (in the Critter set; six lines changed). One script runs each session (scratch
  run_trilo.ps1): install, MO2 launch, "Current" load order, spawn, shots, close, files set aside. Three sessions:
  * **spin_test** (shots 0.8 s apart): the trilobite is leaving the top edge in shot 1 and gone by shot 2.
  * **control2** (the header-only copy, shallower view, shots 0.4 s apart): only a glimpse at the edge in shot 4.
  * **spin2** (a 9.5 frames/s capture, scratch fastcap.py, spin copy again): over 0 to 4 s it travels in a straight
    line out of frame, keeping the same heading throughout (antennae up-left), and never spins.
  **Verified:** the trilobite travels and keeps its heading with turn-in-place clips under every gait tag. So its
  travel and heading do not come from the gait clips (supported: the controller moves it), and travel cannot show
  whether the copy's clips play. **Correction:** the content test's "supported hypothesis" (the death gaits kept it
  from travelling) is withdrawn. That trilobite probably just was not wandering then. Its pose was never readable
  from above, and the gaits only play while it moves. **Status:** loading a new-named child graph is verified (header
  test). Whether its own clips play is **unresolved**: the trilobite seen from above cannot show it. Next: a creature
  whose gait pose reads from the side (the wolf on Creature_NonStrafing, or the dragon itself), with a clip whose
  pose is unmistakable while it moves. Test files in `after_spin_test`, `after_control2` and `after_spin2`.
* **Wolf test (2026-12-09, run by Claude; owner: "Yes"):** the same form on Creature_NonStrafing, used by the plain
  S2S wolf (NPC 0x807, `player.placeatme 16000807`). Its set 6421996091148502555 (folder actors\s2s\wolf, 114
  clips) names Creature_NonStrafing.agx and lists JumpRunForwardFallLoop. The chain is
  Creature_NonStrafing_Pathing -> Graph Ref Creature_NonStrafing_IdleLocomotion (verified, Animations.ba2), like the
  critter's. Loose: Creature_NonStrafing_Pathing.agx with its Graph Ref value changed to S2S_Test_WolfLoco (line
  674; the second occurrence, a label, left as is), and S2S_Test_WolfLoco.agx, the vanilla IdleLocomotion with its
  `<Name>` header renamed and all ten gait tags set to JumpRunForwardFallLoop: Walk / Jog / Run Forward, Walk / Jog
  / Run Backward and the four WalkForward_Turn* (11 lines). In game: tgm, `player.placeatme 16000807`, then the
  player backs away so the hostile wolf follows. Filmed at about 10 frames/s (scratch wolf6d_*).
  **Result:** the wolf travels about 1 to 2 m toward the camera over 9 consecutive frames (~0.9 s) in **one held
  pose**: forelegs stretched down and forward together, hind legs back, no stepping from frame to frame. A run cycle
  would show the legs in a new phase every frame. Standing and attacking, it looks normal (vanilla clips, not ours).
  **Verified (shots):** while travelling, the wolf's legs are driven by our new-named, Graph-Ref-only graph. That
  graph is a loose file whose `<Name>` header names it, referenced from a loose override of a vanilla graph. Its own
  clips play. **Supported:** the held pose is JumpRunForwardFallLoop (it matches the clip; not compared frame by
  frame, and no same-session vanilla-run control shot). So the route is open: the dragon's own graph can be
  new-named files under a vanilla graph, as long as every header names its own file. Note for the session script:
  Starfield relaunched itself once (the first PID died), so the script waited on the wrong process. The run was
  finished by hand in the same game. Files in `2026-12-08_newname_test\after_wolf6`; the graphs folder is empty.

## The dragon's own graph: mapping (2026-12-09, offline; owner: "yes")
Read from Animations.ba2 (scratch fly_chain.py, creature_flying.agx), the dragon profile and Skyrim's
DragonBehavior.hkx (behavior_dump.py, scratch dragon_bhv\). All **verified** from the files unless marked.
* **Starfield's flying graph.** Creature_Flying.agx (326 KB) holds nearly everything inline: 38 animation nodes,
  8 state machines, 8 blend trees. Its Graph Refs: Creature_Flying_Walk (four times; Walk 4 directions plus starts),
  Creature_Melee, Creature_Actions (FireSingle_Mouth1 / Mouth2 / Tail), Creature_Dodges, Creature_IdleTurning,
  Creature_Staggers / Flinches / LimbCripple / EquipUnequip.
  * Variables it reads: Speed, Direction, VerticalDirection (Down / Middle / Up blends for PitchDown / PitchUp),
    TurnDeltaSmoothed, NPCHeadingOffset, iTurnType, bCombatWalk, bUseSoaring, iSyncRelaxReadySneak.
  * Events: SoarStart / SoarStop, DeathStart, DeathMovingStart, IdleFlavorLarge.
  * No take-off, landing or hover states. FlyerA is always airborne.
* **The insertion point: a rig switch at the top of Creature_Flying.** Its 25 top-level nodes end in an
  NT_RIG_SWITCH, the graph's output. Each input is named for an animation folder:
  * `""` (default) goes straight to the merge holding the whole graph;
  * `Actors\FlyerA\Animations`, `Actors\MantaA\Animations` and `Actors\SwimmerA\Animations` each reach the same
    merge through an NT_RAGDOLL_GET_UP.
  So **one added input** for the dragon's folder, `actors\s2s\dragon\animations` (its set 14572916692505685073
  names Creature_Flying.agx, 34 clips), linked to a new NT_GRAPH_REF, gives the dragon a whole graph of its own.
  FlyerA, MantaA and SwimmerA keep theirs byte for byte. That needs a loose override of Creature_Flying.agx (a
  vanilla name: verified to work) plus our new-named graphs (headers naming their files: verified, wolf).
  **Supported hypothesis:** the rig name is matched against the actor's animation folder; the case and exact
  spelling of the match are untested.
* **The dragon today** (dragon.json): Skyrim clips under FlyerA tags. Idle MTIdle_Hover; Soar MTForward_Glide;
  Walk / Run MTFastForward_Flap; side and back MTIdle_Hover; Pitch Up / Down MTAscend_Climb / MTDescend_Dive; Turn
  / Lean MTBankLeft / Right; three melee and the breath (MeleeAttackPower01 = Shout_HoverExhaleFlame); staggers,
  hits, death MTDeathIntro, get-up MTLand_CrashLongGetUp.
* **Skyrim's DragonBehavior** (482 events, 153 variables, 66 machines, 218 states, 214 clips). Under BHR_Master
  (Default / ragdoll / death), BHR_Default runs the loop:
  * **ST_Ground** (BHR_Ground: default, bleed-outs, mounts, summon), via TakeOff / TakeOff_Vertical to
  * **ST_TakeOff** (9 variants: default, vertical, one per perch), via TakeOff_to_WingState to
  * **ST_Flight** (BHR_Flight: default, stagger, injure). HoverStart / HoverStartSafe go to
  * **ST_Hover** (BHR_Hover: enter default / vertical, idle, exit, injured, stagger); HoverToCruise goes back.
  * FlyStopDefault / Injured / Crash / Hasty / Perch* go to **ST_Land** (15 variants); LandEnd goes to Ground,
    PerchLandEnd to **ST_Perch** (tower, amp, rock, tower attack, lake dive).
  * Also ST_Furniture (trap, mound, nest), ST_Flight_Kill_Grab, paired kill moves.
  * Top-level wildcards: FlyStartCruise to Flight, FlyStartHover to Hover.
  * Its locomotion variables are Skyrim's (Speed, Direction, Pitch, TurnDelta, IsFlapping / Gliding / Feathering,
    iState_Dragon*). Starfield's AI feeds Creature_Flying's set above. Overlap: Speed, Direction.
* **Plan, smallest in-game step first:**
  1. **Rig branch (built next, then one in-game test):** the Creature_Flying override with the dragon's rig input
     going to S2S_Dragon_Flying. That is a copy of Creature_Flying with its header renamed, the rig switch's default
     input kept, and one unmistakable change: Idle set to a ground clip. The dragon showing that change while bats
     and other flyers stay vanilla means the rig branch and the root-level ref work. A frozen dragon means the rig
     name does not match.
  2. **Clip tables:** our graph's new tags need their clips in the dragon's set (AnimationFileData lists the .af files
     the set loads). Two options: run the CK, or hand-add the lines (gate1k edited that table by hand). The open
     question is whether the CK follows a rig input's Graph Ref.
  3. **Flight and hover from DragonBehavior** (behavior_to_agx.py on BHR_Flight / BHR_Hover), its blends rebound to
     Starfield's variables (Speed, Direction, VerticalDirection, TurnDeltaSmoothed), so Starfield's flight AI
     drives it as it drives FlyerA today.
  4. **Ground, take-off and landing:** the Ground / TakeOff / Land machines, entered on Skyrim's events (TakeOff,
     FlyStop*, LandEnd). Check by hand first with `sae TakeOff` / `sae FlyStopDefault` on the dragon. Whether
     Starfield's flight AI sends them (gate 3) and switches the movement type stays the open question; the SFSE
     plugin is the fallback.

## Step 1, the rig branch: in game (2026-12-09, owner: "yes")
* **Built** (scratch gtest\build_dragon_rig.py, files read back):
  * The loose Creature_Flying.agx is vanilla plus 39 lines: rig switch input 5 `Actors\S2S\Dragon\Animations`
    (the race's DNAM / SAPT spelling) linked to a new node 26, NT_GRAPH_REF `S2S_Dragon_Flying`, and the matching
    Rig Name row. FlyerA's, MantaA's, SwimmerA's and the default inputs are untouched.
  * S2S_Dragon_Flying.agx is vanilla Creature_Flying with its `<Name>` naming its own file. Its TagName values are
    retagged to get-up clips already in the dragon's set (no table edit): Idle to GetUp_Back, RunForward (2) and
    SoarForward to GetUp_Front. Both get-up tags are Skyrim's MTLand_CrashLongGetUp.
* **In game** (the owner's running game, 13:50 launch; `coc SKY_TamrielRiverwoodSpawn`, `tgm`,
  `player.placeatme 1600081B`):
  * The dragon spawned and drew with no freeze or crash, first in the Riverwood house, then outdoors.
  * In combat it stayed on the ground beside the player, legs planted, never taking off.
  * With `tcai`, a dragon lay belly-down, a foreclaw pushing off the ground and a wing sweeping over it. That cycle
    repeated every 2 - 3 s for 15 s (frames dragonrig5_f000 - f048). **Correction (same day, owner):** this was
    written as the second dragon, spawned 30 m away. The owner saw on screen that the second dragon was never in frame
    and the first one covered most of the screen. So these frames are the first dragon, at arm's length, only in
    pieces.
  * Gate 2a's dragon, on the vanilla graph with the same clips, hovered and flew (MTIdle_Hover /
    MTFastForward_Flap) and never lay on the ground. A crash get-up comes only from our retag.
* **Supported hypothesis (corrected from "verified", same day): the rig branch works.** That would mean the
  dragon's animation folder picked the new rig switch input, and the Graph Ref loaded a new-named, self-naming
  **whole flying graph** (not only a child), playing our tags from the dragon's existing set, with no table changes.
  For it: the dragon stayed on the ground in and out of combat (gate 2a's flew), and the close-up pieces fit the
  get-up clip. Against certainty: the pose was matched by eye from partial close-up views, never seen whole.
  * To verify: one whole-body view from a distance (tfc, or the player moved off before the spawn), next to the
    clip itself.
  * Caveats: there was no same-session vanilla control, because a graph cannot be unloaded inside one game.
  * Bats and the other FlyerA creatures were not looked at in game. Their branch is byte-for-byte vanilla.
  * The camera stayed close; the third-person camera sat against the dragon.
* Game state left as found: `tcai` and `tgm` were toggled back. The two dragons are still placed near Riverwood's
  spawn in that running game (not saved by us). The graphs were moved to
  `animinfo_stale\2026-12-09_dragon_rig\after_dragonrig1`; the graphs folder is empty.
* Session-script fix (scratch run_trilo.ps1): it now takes the Starfield process that stays up 20 s, because the
  first one dies on the relaunch. The first console use in a game shows the achievements prompt, which swallows the
  typed commands. After `coc` the console can be left open (game paused), so check with a shot before typing.
* Next: plan step 2, the tables for new tags (does the CK follow a rig input's Graph Ref?), then step 3, flight and
  hover from DragonBehavior under the rig branch.

## Step 2, tables for a tag only our graph uses (2026-12-09, owner: "yes")
* **Test files** (scratch gtest\dragon_tag): the step 1 Creature_Flying override, and S2S_Dragon_Flying with
  only its idle retagged, to a new tag `S2S_DragonTestIdle`. That tag's clip, `S2S_DragonTestIdle.af`, is a copy of
  GetUp_Back.af (Skyrim's MTLand_CrashLongGetUp). Its .afx is Idle's with the tag and file renamed (is_state 1).
* **The Creation Kit does not index it (verified, its output).** MO2 "Creature Anim add"
  (`-GenerateAnimInfo:S2SCreatures.esm`) ran for 372 s, with the old output moved to
  `animinfo_stale\2026-12-09_dragon_tag\animinfo_creatures_before`.
  * The dragon's set 14572916692505685073 still lists the same 34 clips. Only the path case changed:
    `Actors\S2S\Dragon\Animations` instead of lower case.
  * Its AnimationOffsets file is byte-identical. No output file names S2S_DragonTestIdle or S2S_Dragon_Flying.
  * The CK follows Creature_Flying's ordinary Graph Refs (the Walk / Melee clips are listed) but not a rig switch
    input's.
* **A hand-added line: unresolved (corrected the same day, owner watching live).** The installed dragon table was
  edited by hand: count 34 to 35, plus `actors\s2s\dragon\animations\S2S_DragonTestIdle.af` appended. The
  original is in `installed_before`.
  * In game: owner's save, `coc SKY_TamrielRiverwoodSpawn`, `tgm`, `tcai`, `player.placeatme 1600081B`.
  * Views: `tcl` plus `player.setpos z` about 30 m above it (step2top_*), then from the side at about 15 m
    (step2whole_*, step2_restore).
  * First written here as "verified: the whole dragon lay on its belly doing the get-up", from those frames.
    **Withdrawn.** The owner, watching the game, saw it alternate between two states:
    * a hover with the wings moving;
    * a pose where it goes slightly back, wings outstretched and still, body still, only the head moving.
  * The frames fit that reading: rows with wings raised and moving, rows with wings flat and still.
  * Still wings and body with a moving head looks like a held pose plus head-tracking. That may be what a tag
    without a playable clip does, i.e. the new tag did **not** play. The flapping hover would be other tags (walk /
    side / back are MTIdle_Hover in dragon.json).
  * The get-up clip itself moves the body (pushing off the ground), which the owner did not see.
  * Not settled: what a missing tag looks like in this graph. Needed: a control (the same graph without the
    hand-added line), and the get-up clip viewed on its own.
  * Step 1 goes back to **supported hypothesis**: its pose reading has the same weakness. What stands is only that
    the dragon on our graph did not fly or hover like gate 2a in combat. Even that is now in doubt, since the owner
    saw a hover with wing movement here.
* **Owner's screenshots and reading (same evening):**
  * Three phone captures show two states. In the still one the wings are held out flat, the head is low and the body
    is raised above the rocks. In the other the wings are raised and the head is up.
  * The owner, from playing Skyrim: "it looked like the normal hover and would switch to the crash landing anim for
    a few seconds and back again".
  * An earlier entry here guessed the still state was the glide pose (MTForward_Glide). **Withdrawn after
    measuring the clips.** Scratch dragon_clips\clip_motion.py gives the mean bone rotation per 0.5 s from
    Skyrim's .hkx:
    * MTForward_Glide: 1.33 s, wings about 1 deg, neck / head **0 deg**, body about 0. A held pose; the head does
      not move.
    * MTIdle_Hover: 1.0 s loop, wings 28 deg (flapping), neck / head 4, body 15.
    * MTLand_CrashLongGetUp: 3.73 s. Wings 6 - 8 deg in the middle with big moves at the start and around 2.5 s;
      neck / head 6 - 12 deg throughout; body 8 - 26.
  * The owner's still state (wings out and still, head moving, a few seconds) matches the crash get-up, not the
    glide. The flapping state between matches the hover, which dragon.json gives the Walk* / side / back tags the
    dragon plays when it repositions.
  * **Supported hypothesis (strong; owner's eyes plus clip timing):** the new tag `S2S_DragonTestIdle` (the get-up
    copy) played from the hand-added AnimationFileData line, inside our own graph.
    * In the vanilla graph the idle is MTIdle_Hover. The get-up tags are reached only through Ragdoll Get Up after a
      ragdoll, and no ragdoll happened (`tcai`, no hits).
    * So this also supports step 1.
    * To verify: the four-version test (vanilla control; Idle and the locomotion tags on the death clip through an
      existing tag; through a new tag with the hand line; without the line), watched live.
* So far: new tags behind the rig input are not indexed by the CK (verified). A hand-written AnimationFileData
  line is enough for a clip without offset data: supported hypothesis (above). AnimationOffsets may be needed for
  clips with event data.
* State after: `tcl` / `tcai` / `tgm` toggled back in the running game (dragon left placed, not saved).
  * Test graphs, clip and edited table were moved to `animinfo_stale\2026-12-09_dragon_tag\after_step2`. The
    original table was restored (count 34); the graphs folder is empty.
  * The new CK output stays in `C:\Modding\work\s2s\animinfo_creatures` and is not installed. It has 179 / 183
    sets against the previous run's 191 / 196; the difference is not looked into.
* Session notes: on the title screen, a mouse resting over the menu pins NEW, so move it away before pressing Up.
  The first console use shows the achievements prompt. Typing works while it shows, but `coc` only runs once the
  console is closed and the prompt accepted (E).
* Next: a discriminating test before step 3. Use idle tags whose playback is unmistakable even from a distance,
  e.g. Idle swapped to an existing, already-indexed death clip that ends lying still, versus the new tag. Add a
  control with the vanilla graph, and have the owner watch live rather than relying on frames alone.

## Step 3, Skyrim's flight blends in our graph (2026-12-09, owner: "just go to step 3")
* **Skyrim's cruise** (dragonbehavior.hkx, BHR_Flight_Default_Cruise; verified, read from the file): a state machine
  Flap / Glide / Feather, switched by the events Flap / Glide / Feather that Skyrim's AI sends.
  * Flap: a blend on FlightPitchBlend of a TurnDeltaDamped blend (MTBankRight / MTFastForward_Flap / MTBankLeft) and
    the climb set (MTAscend_ClimbBankRight / MTAscend_Climb / MTAscend_ClimbBankLeft).
  * Glide: the same on the glide set (MTForward_GlideBankRight / MTForward_Glide / MTForward_GlideBankLeft) and the
    dive set (MTDescend_DiveBankRight / MTDescend_Dive / MTDescend_DiveBankLeft).
  * Feather: MTFeatherSlow and its banks. Hurt variants on iInjured. A neck state machine (shouts, roar) over all.
* **Starfield's flyer** (Creature_Flying.agx; verified, read from the file): one forward clip, with turning, leaning
  and pitch laid over it as additive layers.
  * Locomotion: Speed blends Walk (graph ref Creature_Flying_Walk) and Run. Run merges a bUseSoaring switch
    (RunForward, or a state machine alternating RunForward / SoarForward on timers), the start clips and a
    Direction blend.
  * An additive pitch blend on VerticalDirection (PitchUp / None / PitchDown) is merged on top.
  * Pathing merges an additive lean on TurnDeltaSmoothed (-90..90: LeanRight / None / mirrored LeanRight) and
    additive turns on NPCHeadingOffset.
  * The dragon's additive slots hold the rest pose (gate 2: a full Skyrim pose added on the hover broke the wings),
    so in game those layers add nothing. That is why the dragon flew straight-winged into turns.
* **Mapping:** Skyrim's full-pose form, driven by the variables Starfield's graph already reads. They are assumed to
  be the ones the flight AI sets; only the game can show it.
  * TurnDeltaSmoothed takes the place of TurnDeltaDamped, with the bank clips in the vanilla lean blend's order
    (right input first).
  * VerticalDirection takes the place of FlightPitchBlend: dive / level / climb on the "Up and Down" blend's
    DownFull / Middle / UpFull.
  * RunForward is the flap; SoarForward is the glide. Both dive and climb the same way (Skyrim's glide has no climb;
    a climbing glider flaps).
* **Built** (offline):
  * `flight_graph.flight_graph` replaces every unmirrored RunForward and SoarForward animation node in our copy
    (three places: Locomotion's Run, and the flap and soar states of its state machine) with an embedded blend tree.
    The tree holds three bank blends (copies of Pathing's lean blend) and a pitch blend over them (a copy of
    Locomotion's "Up and Down" blend), and the pitch blend is its output.
  * The replacement is a single node, so no index or link elsewhere changes. The vanilla blend curves are kept
    (lean: full bank at +-90 with a narrow dead zone).
  * `graph_fork.add_rig_input` gives Creature_Flying the dragon's rig input (step 1's change, now in the build).
  * dragon.json `own_clips`: 10 clips under tags of our own (S2S_FlapBankRight, S2S_Dive, ...). The climb and flap
    banks copy RunForward's descriptor, the dive and glide ones SoarForward's (full-body; the Pitch / Lean / Turn
    descriptors are additive, and the build refuses those).
  * `rig_graph` applies the graph in every own-race build.
  * `scripts/npc/animinfo_add_clips.py` adds the 10 table lines the CK skips (step 2's hand edit, as a tool that
    backs the table up first). It must be run after every GenerateAnimInfo run.
  * Tests: test_flight_graph, test_animfiledata, and new cases in test_graph_fork / test_creature_profile /
    test_creature_build (all synthetic).
* **Build and install:**
  * `creature_build --own-race --all` ran into `C:\Modding\work\s2s\creatures_step3` (3 min 45 s). The dragon has 35
    mapped clips plus the 10 own clips: 31 frames for the flap banks, 41 for the rest. None carries events, so
    AnimationOffsets does not come up for these clips.
  * Compared with the installed "S2S Creatures": the dragon's plugin entry and its 35 clips are identical. The
    plugin's chicken / wolf entries differ (the installed one keeps gate 1's wrapper graphs for chicken, chickenb,
    chickenc, wolfb and wolfc, which this build had no `--own-graph` for).
  * So only the 20 new clip files, the two graphs (creature_flying.agx with the rig input, s2s_dragon_flying.agx)
    and the dragon's report were installed. The installed plugin was kept.
  * `animinfo_add_clips.py` added the 10 lines to set 14572916692505685073 (34 -> 44 clips).
  * Originals are in `animinfo_stale\2026-12-09_step3` (the old report, and `table_before\`).
* What the in-game test asks: does the dragon bank into turns, climb and dive with Skyrim's clips? Or does it hold a
  pose, freeze, or bank the wrong way (a sign error in the right-first order)? It is not run yet; the owner is asked
  first.
* **In game (2026-12-09 / 13, owner: "Close Starfield and do the test", then the owner playing and watching):**
  * The first save put the player under the map; a second `coc SKY_TamrielRiverwoodSpawn` loaded Riverwood
    properly.
  * The dragon placed with our graph loaded, with no freeze. It hovered, fought and chased the player, wings moving.
  * It stayed low and close the whole time. It never cruised at speed, so the bank / climb / dive trees had little
    or no chance to play, and no frame shows a bank. Not verified either way.
  * Owner: on a change of direction it "flapped its wings glitchly like slightly going down and then immediately
    back up". Owner: "that turning wing issue has been there this whole time". So it predates step 3: it is gate 2's
    hover-turn problem, not the new banks.
  * Owner: "it did not look like it had the dragon AI". Expected: the AI is still FlyerA's (close, low); Skyrim's
    circling / strafing / landing is later work.
* **Measured offline** (scratch dragon_clips\wing_phase.py, wing bones' local rotations against
  MTFastForward_Flap at the same fraction of the cycle):
  * MTBankRight / Left: about 20 deg off the flap, and no cycle shift does much better (18 deg). They beat in step
    with the flap and hold another pose.
  * MTIdle_Hover: 15 deg off the flap.
  * The banks also turn NPC COM by about 45 deg against the flap's (a body roll), so a bank would be plain to see.
* **Supported hypothesis for the hover-turn glitch:** a hovering turn runs through Pathing's Idle branch.
  * Its NPCHeadingOffset turns are additive (rest pose for the dragon, so they add nothing).
  * The Speed blend (Idle / Locomotion, 0..5) leans toward the walk (the flap) whenever the dragon moves a little.
  * Hover and flap are 15 deg apart in the beat, so the wings dip and snap back instead of the dragon turning.
* Next: hover turns (3b).

## Step 3b, Skyrim's hover turns (2026-12-13, owner: "yes")
* **Read (verified, from the files):**
  * FlyerA's TurnLeft / TurnRight descriptors are flagged `Additive` and `Motion Driven`. Idle and WalkForward are
    `Motion Driven` and full-body, with SyncLeftFoot / SyncRightFoot events.
  * The full-body turn path (Pathing's iTurnType switch, Fullbody -> Creature_IdleTurning.agx) plays
    TurnInPlace_Left / Right 30 / 90 / 180, which FlyerA has none of (its 37 descriptors). So a flyer turns on the
    Additive input: the NPCHeadingOffset blend (-2..2, TurnLeft / None / TurnRight) merged over the Idle state
    machine (supported).
  * The dragon's TurnLeft / TurnRight hold the rest pose, so its hover turn has neither a turn pose nor a turn's root
    motion. If the vanilla turns turn the actor by their root motion (`Motion Driven`), that may be part of the
    glitch (supported hypothesis).
  * The hover idle is the Idle state's animation node (Pathing > Idle state machine > Idle), beside an "Every N
    Events" modifier (IdleCount -> IdleFlavor, the roar).
* **Measured** (wing_phase.py against MTIdle_Hover): MTFlightHoverTurnLeft90 / Right90 are 0.0 deg from the hover in
  the wings at every point of the beat (31 frames each). The turn is all body and root, so they blend with the hover
  without a dip.
* **Built:**
  * `flight_graph.blend_tree` and the `blends` entry of rig_graph replace the hover's Idle node with a blend on
    NPCHeadingOffset (a copy of Pathing's turn blend [20, 8]) of S2S_HoverTurnLeft / Idle / S2S_HoverTurnRight.
    The roar modifier and the additive layer stay as they are.
  * Two own clips (MTFlightHoverTurnLeft90 / Right90) on the idle's descriptor (full-body, Motion Driven), with
    Skyrim's root motion as the build writes it.
  * The walk (the flap) is left alone, so this test changes only the turn.
* **Build and install:**
  * `--own-race --all` into `C:\Modding\work\s2s\creatures_step3b`.
  * Built .af headers (rootmotion.read_header): S2S_HoverTurnLeft yaw +90.0 deg, S2S_HoverTurnRight -90.0 deg, no
    translation. The dragon's TurnLeft slot: 0.
  * Against the installed mod: 4 new clip files, the dragon's graph and report changed; the plugin differs only in
    gate 1's chicken / wolf wrappers again, so the installed plugin was kept.
  * Installed: the 4 clips, s2s_dragon_flying.agx, the report. `animinfo_add_clips.py` added 2 lines (44 -> 46).
    Originals in `animinfo_stale\2026-12-13_step3b`.
* What the in-game test asks:
  * Does a hovering turn now rotate the dragon smoothly with Skyrim's turn, wings keeping the hover beat, with no
    dip?
  * Or does it spin too far or too fast? That would mean the clip's root motion and the AI's own turning add up.
  * Not run yet; the owner is asked first. The game must be restarted to load the new graph.
* **In game (2026-12-13, owner: "Yes, run it"; owner watching live):**
  * Fresh launch through MO2, the save in Riverwood, `tgm`, `player.placeatme 1600081B 1 2000 0`.
  * The first console use showed the achievements box. Confirming it left the console open, so the next keys went
    in out of step: `tgm` twice (on, then off), two dragons, the player killed, the save reloaded. Then sent one
    command at a time with a shot of the console between (god mode enabled, placeatme accepted).
  * The dragon came through the village gate and hovered near the ground, facing different ways between frames
    (step3b_t*). No frozen or broken pose.
  * **Owner: "the turn is the same it's always been and I didn't notice anything different at all."** So 3b did not
    touch the glitch.
* **What that points to (supported hypothesis, not tested):** the glitch is not in the standing hover.
  * The dragon turns while it moves (repositioning near the player). That runs the directional walk blends, where
    dragon.json gives WalkForward / RunForward (+ _start) MTFastForward_Flap but WalkLeft / WalkRight /
    WalkBackward (+ _start) MTIdle_Hover.
  * Flap and hover are 15 deg apart in the wings at every shift (measured above). A change of direction crossfades
    between them, and the _start clips restart a cycle, which would look like a short dip and back.
  * Also possible: our graph is not what plays at all (steps 1 and 2 are supported, not verified). Step 3 and 3b
    both changed nothing visible, which fits either reading. Our own full-body clips for MTFlightHoverTurnLeft90 / Right90, in place of the
  additive NPCHeadingOffset turns (graph_fork.unmirror is ready for the left clip).

## Unresolved
* Whether Starfield's flight AI still works (gate 2) and which events its handlers listen to (gate 3).
* Whether the same holds for a new-named graph with new structure (nodes of ours, not a retagged vanilla copy).
  Verified so far: loading by a Graph Ref with the `<Name>` header renamed, and its clips playing (trilobite and
  wolf, 2026-12-09). Supported, not verified: a whole flying graph of ours for the dragon only, through
  Creature_Flying's rig switch (step 1), and new tags playing from hand-written table lines (step 2; owner saw the
  crash get-up in place of the idle).
* Whether a hand-added clip with event data also needs AnimationOffsets entries (the CK does not write them for
  tags behind the rig input).
* Step 3: whether the flight AI sets TurnDeltaSmoothed and VerticalDirection for the dragon in the ranges the
  copied blends expect (-90..90, -1..1), which sign of TurnDeltaSmoothed is a right turn, and whether embedded blend
  trees of ours inside Locomotion and its state machine play.
* Starfield's RACE DATA flags (a "Flies" bit) and its larger MOVT layout (252-byte SPED for FlyerA vs Skyrim's 40).
* How big actors path and collide (the capsule from the skeleton shell; shared with the ground dragon).


## Step 3c, the turn-in-place clips FlyerA lacks (2026-12-13)
* **Owner (watching live):** "the turn acts like a hover, and its wings never go all the way down because it's
  repositioning it and resetting its anim, it looks like, as opposed to having an actual turn animation".
* **Read (verified, from the files):**
  * Every side / back / start / turn / lean slot of the dragon is a 2-frame rest-pose additive (build report:
    `skyrim: None, frames: 2`), as FlyerA's are additive. Only Idle (hover) and Walk / Run (flap) are full body.
  * Creature_Flying_Walk.agx: any direction is WalkForward full body plus the Direction additives and start
    additives, so nothing there restarts a full clip.
  * Pathing's iTurnType switch: `Fullbody` (0) is the Graph Ref to Creature_IdleTurning, `Additive` (1) is the
    merge holding the Idle state machine (where 3b went). Nothing in Creature_Flying sets iTurnType.
  * Creature_IdleTurning: TurnRight / TurnLeft state machines playing TurnInPlace_Right / Left 30 / 90 / 180 (with
    SET_ORIENT modifiers), and an Idle state whose Idle node has `Randomize Start Point = True` and no sync.
  * FlyerA has none of the six TurnInPlace descriptors. FloaterA and MantaA (Starfield's floating creatures) have
    all six: not states, flag `Turn Animation`, SetOrientBegin / SetOrientEnd, and turning by exactly their angle
    (.af header yaw 30 / 90 / 180, no translation). MantaA: Begin 0, End 40 / 60 / 78.
* **Supported hypothesis:** the dragon's turns go Fullbody (iTurnType 0 by default). Each turn enters a state whose
  clip it does not have, and coming back restarts the hover at a random point. That is the owner's "resetting its
  anim" with no turn clip, and it is why 3b (on the Additive branch) changed nothing.
* **Built** (`--own-race --creature dragon` into `C:\Modding\work\s2s\creatures_step3c`):
  * own_clips may name another creature's descriptor as `<folder>/<stem>`. Its timing is rescaled to the clip, its
    sounds dropped.
  * `own_turns` + `rootmotion.scale_turn`: the Root turn of a clip scaled to the given degrees, every frame in
    proportion, the rest of the rotation kept.
  * The dragon: TurnInPlace_Left / Right 30 / 90 / 180 from MTFlightHoverTurnLeft90 / Right90 on MantaA's
    descriptors. Report: 31 frames each, turns 30 / 90 / 180 / -30 / -90 / -180; .af headers the same.
    SetOrientEnd rescaled (Left30: 21 of 30, Right180: 24 of 30).
  * The hover turns beat with the hover in the wings (0.0 deg, measured in 3b), so the turn itself does not dip.
* **Installed:** the 12 files and the report into "S2S Creatures"; the dragon-only plugin was not installed (the
  graph and every other file are unchanged). `animinfo_add_clips.py` added 6 lines (46 -> 52). Originals in
  `animinfo_stale\2026-12-13_step3c`.
* What the in-game test asks:
  * Does a hovering dragon now turn with a turn clip instead of resetting its hover?
  * Does it turn the right way and by the right amount?
  * The Idle that comes back after a turn still starts at a random point (vanilla Creature_IdleTurning). If that
    still shows as a jump, the next step is our own copy of that graph.
* **In game (2026-12-13, owner: "Yes, run it"; owner watching live): "NOW IT TURNS SMOOTHLY".**
  * Fresh launch through MO2, the save in Riverwood, `tgm`, `player.placeatme 1600081B 1 2000 0`.
  * **Verified (owner's eyes, before / after):** the turn-in-place clips fix the turn. Against the 3b run, where the
    owner saw no change, only the 12 clip files and their 6 table lines differ (plus the report, which the game does
    not read).
  * **So also verified:** a clip whose table line was written by `animinfo_add_clips.py`, with no CK run and no
    AnimationOffsets entry, plays in game (step 2's open question, for clips with these events).
  * **Supported, not verified:** that iTurnType is Fullbody for the dragon. The clips are played by
    Creature_IdleTurning, which only that input reaches in the graphs read here.
  * **Not shown by this:** that the dragon runs on our own graph. Vanilla Creature_Flying and our copy both refer to
    Creature_IdleTurning, so this fix would work on either. Step 3's banks are still unseen.
  * Not reported on: a jump as a turn ends (the random start point), the 30 / 180 deg amounts.
* Console note: the first console use shows the achievements box, but the console behind it has the keyboard. Type
  the commands, close the console, then press E for the box. E first is typed into the console.


## Dragon AI 1, a combat style of its own (2026-12-13, owner: "Now can we give it dragon ai")
* **Read (verified, from the records):**
  * Our dragon NPC (copy of AudioTemplate_Creature_FlyerA_Bat) has no ZNAM. All 4112 NPC_ references to a CSTY in
    Starfield.esm are ZNAM, each right before NAM5.
  * cs_CCT_Flyer_Flanking_Balanced 00295BA3: CSFL 0.5 / 1.0 / 0.5 / 0.5 / 0.5 / 0.5 / 0.5 / 0.75.
  * Skyrim's CSFL (hover, dive bomb, ground attack chance, hover, ground attack time, perch attack chance / time,
    flying attack chance):
    * csDragon 0.52 / 0.36 / 0.85 / 0.42 / 1.0 / 0.5 / 0.5 / 0.75 (39 of 43 dragon NPCs);
    * csDragonCharGenNoLand: the same with ground attack chance and time 0;
    * csDragonNoLanding: that, with dive bomb 0.73.
  * The other sections differ in size between the games (CSGD 40 / 60 bytes, CSCR 16 / 52), so they stay Starfield's.
* **Settings (verified, strings in Starfield.exe):** fCombatHover{Chance,Time,Height}Min / Max, HoverStrafe*,
  fCombatOrbit{Distance,TimeMin,TimeMax}, fCombatDiveBomb*, fCombatGroundAttack{Chance,Time}Min / Max, fCombatPerch*,
  fCombatFlyingAttack*. Starfield.esm sets none of them; Skyrim.esm sets fCombatOrbitDistance 4000,
  fCombatHoverTimeMin 5.5, fCombatPerchAttackTimeMin 4. Supported: the CSFL value picks between Min and Max.
* **Built:** profile `combat_style` {"template": Starfield CSTY, "skyrim": Skyrim CSTY}. `creature_race.combat_style`
  copies the template with Skyrim's CSFL as <prefix>_CombatStyle (object 0x400 + form_slot, so no FormID moves), and
  `set_combat_style` gives the NPC its ZNAM. The dragon: cs_CCT_Flyer_Flanking_Balanced + csDragonCharGenNoLand, since
  our graph has no landing for the AI to ask for. csDragon once it has.
* **Found for the next step (verified, records): the dragon is far too slow to cruise.** Skyrim's Dragon_Flying_MT is
  2000 / 7400 units/s (28.6 / 105.7 m/s at 0.0142875 m per unit), turning 1.57 rad/s. FlyerA_Default_MT's SPED runs
  6 - 14 m/s. That fits step 3's banks never being seen. A movement type of our own must keep MNAM FlyerADefault
  (creature_root.agx maps that name to a graph state).
* **Build and install:** `--own-race --all` with `--own-graph` chicken / chickenb / chickenc / wolfb / wolfc `=wrap`
  (the installed mod's options) into `C:\Modding\work\s2s\creatures_ai1`. Against the installed mod every file is
  byte-identical but the plugin and the dragon's report. The plugin differs by one record (CSTY 01000C06
  S2S_Dragon_CombatStyle) and one field (the dragon's ZNAM). Installed those two; originals in
  `animinfo_stale\2026-12-13_ai1`. No animation data changes, so no table step.
* What the in-game test asks:
  * Does it hover, strafe or circle and keep its distance for a while, instead of always coming straight in low?
  * If nothing changes: the CSFL does not steer this creature, and the next look is in the code (which tree runs).
  * Not expected yet: landing, fire from the breath attack, cruising speed.
  * Not run yet; the owner is asked first.
* **Correction (2026-12-13, owner: "Stop spawning it so far away I've been respawning it near me"):** the 3b, 3c and
  AI 1 runs placed the dragon with `placeatme 1600081B 1 2000 0`. Starfield's unit is the metre, so that is probably
  2 km away (supported; the engine's reading of the argument was not checked). The dragons seen in those runs were
  likely the ones the owner spawned, not "the dragon that came through the village gate". The results stand: they are
  the owner's own view of the same installed files. From now on: plain `player.placeatme 1600081B`, after `tgm`.
* AI 1 run started (owner: "Yes"): launched through MO2, `tgm` enabled, the owner spawning it near and watching. Result
  not in yet.
* **Result (2026-12-14, owner):** "it would chase me like normal but was freezing periodically, and then would appear
  somewhere differnt, at one point it looked like it flew up sligtly and froze and then appearwd somewhere else".
  So it is not stuck. Whether the combat style changed anything (hover, orbit, distance) is not answered.

## The periodic freeze and jump: the glide carried the body away (2026-12-14)
* **Verified (offline, .af headers):** 37 of FlyerA's 38 clips end where they start; only the power attack travels
  (19.8 m, Animation Driven). The movement type moves a flyer. All of the dragon's clips match but one: SoarForward
  (Skyrim's MTForward_Glide) ended 29.26 m ahead after 1.33 s (about 22 m/s).
* **Verified (Creature_Flying.agx):** in fast flight with bUseSoaring the graph alternates RunForward and SoarForward by
  timers: SoarStart after 3 - 6 s, SoarStop after 2 - 5 s.
* **Supported hypothesis:** each glide holds the wings still (the freeze) and pulls the body ahead of the actor, then
  puts it back (the jump). The clip is from 2026-12-08, so this is older than the combat style. In game not yet tested.
* **Fix (shared rule):** Template.in_place (flyera): a flyer's clips keep their turn and lose their travel. Rebuilt with
  `--own-race --creature dragon` into C:\Modding\work\s2s\creatures_glide: against the installed mod only SoarForward.af
  differs (and the plugin, which holds only the dragon there: do not install it). No animation table step.
* What the in-game test asks: in a long chase, does it glide without jumping? If it still jumps, the next suspects are
  the actor itself being moved (flight path) and the animation detail at a distance.
* **Result of the glide fix (2026-12-14, in game; owner):** still freezes: "preriodially when im in aposition it will
  freeze, and then once i move around neough it will appear somewhere different". **Correction: the glide was not the
  cause of the freeze.** The fix stays (it matches every other FlyerA clip).
* **Verified (screenshots, 11 in 33 s, owner's view still):** the dragon hung mid wing-beat, no pixel of it moving, while
  the sun and the trees moved. Between shots 11 and 12 (3 s, same view) it was gone and the HUD's combat ring went off.
* **Verified (files):** the dragon carried FlyerA's box (BSBound half size 0.64 x 1.29 x 0.68 m; NPC OBND +-1.44 m from
  the bat) where its mesh is 24 x 19 m and Skyrim's own BSBound 9.1 x 10.1 x 5.5 m. Its per-bone culling spheres are right.
* **Open, two readings:** (a) the actor flies on and only its picture stops, because the game takes the small box as out
  of view; (b) the actor itself is stuck and then moved. Against (a): it let go while the view stood still. Test:
  `getpos` on the frozen dragon twice, 5 s apart.
* **Built:** own_bounds (the dragon, and every generated creature): Skyrim's BSBound in the shell and the NPC's OBND.
  `--own-race --all` in C:\Modding\work\s2s\creatures_bounds: against the installed mod only the dragon's skeleton.nif and
  its OBND in the plugin differ. Not installed.
* **In game with the box installed (2026-12-14, Claude; 4 spots, 150 shots): still there, and (b) is right.** Twenty to fifty
  metres from the player the dragon keeps beating its wings, faces the player, half sunk in the ground, and its body stays
  on one spot for 20 - 60 s: between trees, on open ground and at the gate alike. The actor stays; the picture runs.
  Next to the player it moves, turns and attacks (it killed a deer). So the size box was not the cause either; it stays.
* **Control:** Starfield's own hostile flyer LvlMantaA (001F981E, style csMantaA), placed on the dragon's spot, sat 18 s, then
  rose and flew about. It did not charge within a minute.
* **Supported hypothesis:** the same gap as the ground animals' (docs/npc/creatures.md, "Behaving like a wild animal"): no
  combat packages and no default packages, so far from a target it has nothing to do. The manta has the default list (DPLT).
  Built with those; in game not yet tested.
* **With the wild-animal fields (2026-12-14, Riverwood road, 30 m away):** the dragon stayed on one spot for about 10 s (20 - 60 s
  before), then left it. The threat ring put it about 45 degrees right of the road, by the river, where it did not move again for
  about a minute; trees and a boulder hid it. No attack seen. **Unresolved:** one run, no clear view; repeat on open ground.
* **Open plain by Whiterun, a new dragon 25 m away (2026-12-14, 17:30, night, god mode). Verified (one run):** it takes off
  within a second or two, climbs, turns over the plain; it does not sink into the ground or flap there as before. Then it hangs in
  the air: about 10 s on one spot, then on a second one, wings beating, facing the player, for the rest of the pictures (over
  20 s in the first series, and still on one spot in the next). The threat ring shows it hostile. It never came down and no
  attack was seen. **Unresolved:** why it hovers there. To check offline first: how Starfield's own flyers leave a hover and
  attack (flight data, combat style, attack distance) against the dragon's records; it has no ranged attack yet (no fire breath).

## Climbing, diving and the long hover (2026-12-14, owner: "going up and down animations are just the normal forward one")
* **The climb clip could never play (verified, creature_flying.agx and Starfield.exe).** Step 3 copied Starfield's "Up and
  Down" blend for Skyrim's dive / level / climb sets. That blend is a switch at -0.854 and 0.6875 of VerticalDirection, and the
  vanilla copy around our trees leaves them for Creature_Flying_Walk at the same two values.
* **VerticalDirection (verified, Starfield.exe AnimationVerticalDirectionChannel, RVA 0xB959D0):** clamp(pitch * -2 / pi, -1, 1),
  the path's angle over 90 degrees. So the switch sat at 62 degrees up and 77 down.
* **Skyrim (verified, dragonbehavior.hkx):** FlightPitchBlendTarget = fabs(MoveDirZ), the sine of that angle; the blends go from
  level at 0 to climb / dive at 1.
* **The clips do not lean the body (measured, pelvis to neck, mean over the clip):** flap 7.6, glide 8.2, climb -2.9, dive -2.8,
  hover 32.7 degrees. In the 17:30 pictures the dragon rose with a level body, so Starfield does not lean the actor either.
  **Starfield's flyers lean with the additive PitchUp / PitchDown (verified, CALUMI):** FlyerA and MantaA turn COM by exactly
  +90 / -90 degrees about the side axis, blended straight on VerticalDirection, so the body follows the path. Ours held the
  rest pose (additive_neutral) and added nothing.
* **The hover (verified, records and both exes):** CSFL's hover time picks between fCombatHoverTimeMin and Max. Skyrim: 5.5 - 15 s.
  Starfield: 10 - 120 s. csDragon's 0.42 is 9.5 s there and 56 s here, which fits the long hang seen in game. The other times
  (ground attack, perch) have nearly the same range in both.
* **Built, as rules:** flight_graph.pitch_curves (sine weights on every flight tree); `middle_only` (the trees stay at every angle);
  `walk_refs` (the walk below 2 m/s and the combat walk, plain level flap until now, fly on the same tree); `additive_pitch`
  (the combat walk lies outside Locomotion's lean); creature.additive_pitch for FlyerA / MantaA; creature_race.hover_time
  (seconds for seconds: csDragon gives 0 = 10 s).
* **Unresolved until the game shows it:** whether the lean looks right on the Skyrim rig, straight up (90 degrees, vanilla levels out
  there), and whether a dragon that leaves its hover sooner attacks. It still has no fire breath.
* **Built (offline):** C:\Modding\work\s2s\creatures_auto5, 43 of 43. Against creatures_auto4 (installed) four files differ: the
  plugin (one value, the dragon's hover time 0.42 -> 0), PitchUp.af, PitchDown.af (COM reads back as FlyerA's) and
  s2s_dragon_flying.agx. Not installed.
* **In game (2026-12-14 19:51, installed, coc, god mode, Whiterun plain, 25 m, daylight):** it took off at once and climbed
  nose-up, body near vertical with the climb wings (verified, pictures eb02-eb05); last time it rose level. Then it flew out,
  came back and hovered facing the player. Owner: "now its stuck orbiting again after moving around, and when it moves it
  ocassionalyl freezes and reappears further out", "its turning to face me while orbitting but it doesnt move around again".
  * Why it does not attack from the hover (supported hypothesis): its race has only melee attacks (13 ATKE, bites, head, tail,
    wing); the hover sits out of melee reach, and Skyrim's dragon attacks from there with its breath (a shout spell), which
    ours lacks. Ground attack chance is 0 on purpose (csDragonCharGenNoLand: no landing yet).
  * Why it stays in the hover past the 10 s minimum: **unresolved**.
  * The freeze and jump: **unresolved**. The flight clips carry no root motion (report: none); a suspect is the full-body
    turn graph (MantaA's TurnInPlace with SetOrientBegin / End) taking over in flight. Not checked.
* **The freeze, a lead (2026-12-14, owner: "When it flies around sometimes it freezes and reappears further down"):** our
  MeleeAttackPower01 is Shout_HoverExhaleFlame, 3 s, full body, Animation Driven, no movement (our AnimationOffsets: 0 moves);
  FlyerA's own lunges 19.8 m in 1.4 s (vanilla table 13288084991208156241, 9 moves; verified). If the flying AI uses it on a
  pass, the dragon would hang still for 3 s and then snap to its path. **Supported hypothesis**, not seen in a picture.
  The flight clips are not the cause: FlyerA's RunForward / WalkForward / SoarForward / Idle carry no movement either (verified).
* **How Skyrim does it (verified, dragonbehavior.hkx; owner: "but are these things how it works in skryim"):**
  * In flight the breath is a neck branch inside the cruise blend: Shout_FlightInhale / Shout_FlightExhaleFlame under
    BLD_Flight_Default_Cruise > BHR_Flight_Default_Cruise_Neck > Flight_Default_Cruise_Neck_Shout > BHR_Flight_Shout. The
    wings and body keep flying; only the neck breathes. Hovering the same: Shout_HoverExhaleFlame under BLD_Hover >
    BHR_Hover_Idle_Neck. Started by the shout events (shoutStart, shoutRelease, shoutStop): it is a shout spell.
  * Skyrim's dragon has no melee attack in flight. Its melee (bite, tail, wings) is on the ground after landing.
  * MTAttack_FlightPounce / FlightPounceApproach are a landing, not an attack: ST_Land_Hasty_Approach and
    ST_Land_Hasty_TouchDown under ST_Land.
  * **Correction:** my proposal that same day, to give the attack Starfield's lunge movement and to consider the pounce
    approach, does not follow Skyrim and is dropped. Skyrim's way: no lunge; the breath on the neck over the flight cycle,
    as a ranged attack (a spell) once the breath work exists.

## Fire breath, the Skyrim way (2026-12-14, owner: "yes" to "start on the fire breath the Skyrim way, offline")
* **Skyrim (verified, Skyrim.esm and dragonbehavior.hkx; scratch agentC):** each dragon NPC carries two shouts
  (DragonFireBreathShout01 -> SPEL VoiceDragonFire01: concentration, aimed, 2.4 s, PROJ DragonFireProjectile02 type Flame,
  range 2000 units = 28.6 m, relaunched every 0.1 s; and a fireball). The AI's ActionVoice starts IDLE DragonVoiceStart
  (shoutStart), ActionVoiceRelease shoutRelease. The neck state machine plays Shout_FlightInhale (1 s) then
  Shout_FlightExhaleFlame (3 s, annotation Voice_SpellFire_Event at 0.333 s; that it casts: supported) on bones 57 - 72
  only (NPC Neck1 - 5, NeckHub, Head, Jaw, Tongue, lips, brows); the body child of BLD_Flight_Default_Cruise / BLD_Hover
  keeps the other 66 bones flying.
* **Starfield ranged creatures (verified, Starfield.esm; scratch agentB):** ranged attacks are weapons in the race's
  CreatureRanged* equip slots, never race attack data. No flying race uses one. CreatureRangedAttack_Mouth1_Fire
  [WEAP 000297F6] + AmmoCreatureFire [AMMO 000297F4] -> Creature_Flamethrower_Projectile [PROJ 003CC1E9], a cone; NPCs
  carry them as CNTO (EncOctopedeA_Exocrawler_Small01Template). The race lists QNAM CreatureRangedMouth1 [EQUP 001F680A]
  (MantaA, OctopedeA; FlyerA does not). Creature_Flying.agx #16 RangedCombatBlend plays Creature_Actions'
  FireSingle_Mouth1 on FireSingleStart_Mouth1 until WeaponFireEnd; WeaponFire (payload 5) in the clip's descriptor fires.
  The vanilla clips are full body (MantaA's wings included).
* **Per-bone layering (verified, graphs and .af bytes; scratch agentA):** NT_COPY_BONE_WEIGHTS (16 graphs, not
  Creature_Flying) layers by a *_BoneWeights clip whose .af bone table holds the mask (runs of excluded / included bones;
  CALUMI cannot write one). The same RangedCombatBlend shape (#10 FlinchBlend) plays head-only Additive flinches.
* **Built (rules, profile `breath`):** the clip is FireSingle_Mouth1, the inhale then the exhale (6-frame blend) as an
  **additive layer on the neck branch only** (creature.neck_bones, additive_layer: key = mean(flap)^-1 * shout), over
  whatever the body flies; descriptor = QuadrupedA's FireSingle_Mouth1 without its sound, flag Additive, WeaponFire at
  frames 41, 50 ... 113 (the cast, then every 0.3 s for 2.4 s). The race gets the CreatureRangedMouth1 slot and loses its
  13 melee attacks (Skyrim's dragon has none in flight; ours froze 3 s on them). The NPC carries the fire weapon and ammo,
  the combat style cs_CCT_PrimaryRanged's CSRA / CSLR. The body gets a ProjectileNode under NPC Head MagicNode [Hmag]
  (FlyerA's sits under C_Head, sgoKeep = sgoKeepBone).
* **Open, for the game to show:** whether the AI fires from the air; whether the additive neck reads as Skyrim's breath
  (the additive convention is a supported hypothesis); whether one WeaponFire gives a cone burst so nine make a stream;
  where the flame leaves and which way it points; damage (Skyrim: 20 per tick at rank 1); fire visuals are Starfield's
  creature flamethrower, not Skyrim's MAGdragonFire01.nif; no fireball yet.

## In game, auto6 (2026-12-14, owner: "install it and test when the build finishes")
* Installed the six dragon files (only they differ from auto5); launched through MO2, god mode, plain by Whiterun, dragon at
  25 m. Took off, flew out, came back and hovered over the player facing them, wings flapping (shots gtest/auto6).
* **Correction:** the freeze is not the 3 s hover-bite clip. With all 13 race attacks gone it still froze twice in place,
  far out (owner's photos: about 100 m away, mid-flap), then reappeared elsewhere and hovered for the rest of the run
  (owner: "Froze in these two positions and then reappeared and started hovering"). Both freezes were far from the player
  (supported hypothesis: distance-related, e.g. reduced updates for distant actors; unresolved).
* **No breath seen:** in 34 shots the head stays level and no flame shows. A heat warning (thermometer, red ring) showed
  on the compass after the player moved; that it came from the dragon is unresolved.

### Why it never breathed, and the freeze far out (offline, 2026-12-14; owner: "yes"; scratch agentD / agentE)
* **Combat weights (verified values, supported cause):** our style's CSGD weapon weights (floats 3 - 8: melee, magic,
  ranged, shout, unarmed, staff) were 1 1 0.2 1 1 1, as in cs_CCT_PrimaryRanged and the flanking styles;
  cs_CCT_Dueling_Balanced_Ranged_Only has 0 0 10 0 0 0. The race keeps its unarmed weapon (UNWP 001E4235) but has no
  attack data, so a melee-weighted dragon closes in and never attacks: what the game showed. **Fix (rule):** breath
  `weights_style` -> CSGD floats 3 - 8 from that style (creature_race.set_weights).
* **Slot bone (verified):** the new slot's ZNAM was copied from FlyerA's last (C_Spine3); the dragon's rig, skeleton
  and body have no such bone (bones: NPC Spine3, NPC Head, NPC Jaw, NPC Head MagicNode [Hmag]). Vanilla names a real bone
  per slot (SwimmerA C_Neck, MantaA C_spine4). **Fix (rule):** the slot's ZNAM is the ProjectileNode's bone. FlyerA's other
  slots (C_Spine3 / C_Tail) and the quadrupeds' (C_Spine5 / C_Tail1) name bones Skyrim rigs lack too (unresolved
  whether that matters; their melee hits in game).
* Ruled out (verified): the NPC has no template and carries the weapon + ammo; keywords match the vanilla ranged races;
  the graph routes FireSingleStart_Mouth1 (vanilla animeventinfo for Creature_Flying lists it). Still open: whether the
  flight combat tree (CombatBehaviorTreeFlight in Starfield.exe: Hover, Orbit, DiveBomb, FlyingAttack ...) ever runs
  the gun tree; Creature_Flying has no aim (DirectAt) node, the ground creature graphs have one.
* **Freeze far out (supported hypotheses, ranked):** (1) the flight controller detaches and flight pathing waits
  fDetachedFlightPathingStartDelay:Pathfinding = 2 s / fDetachedFlightPathingDelay:Pathfinding = 4 s (verified: read by
  the function logging "Flight Controller Detached"; new in Starfield, not in SkyrimSE.exe); (2) movement / update LOD by
  screen size and distance ([Actor] bUseMovementLOD, [General] bUseHighProcessDynamicRates, bone LOD past ~88 m). No race
  or NPC flag keeps an actor fully updated; FlyerA's and our race flags are identical (Size Large; Skyrim's dragon: Extra
  Large, Flies, Not Pushable, Always Use Proxy Controller; no vanilla Starfield race sets Flies). Telling them apart needs
  one ini line at a time in a test (owner's decision).

### auto7 in game, and a probe instead of screenshots (2026-12-15, owner: "yes")
* Installed auto7 (only the plugin differs: the slot's ZNAM NPC Head MagicNode [Hmag], CSGD weights 0 0 10 0 0 0). The
  dragon took off, looped, hovered 30 - 40 m off facing the player; **no breath** in 30 shots over ~40 s.
* **Correction:** the heat warning (thermometer on the compass) is the area's, not the breath: it shows before the dragon
  does anything (auto7 shots d9 / d10); the ring turning red ~10 s in is most likely combat starting.
* Owner: screenshots keep losing the dragon. **scripts/game/actor_probe.py** builds S2SProbe.esm (an override of the
  creature's NPC_ with the S2S_ActorProbe script) that logs to the Papyrus log every 0.25 s its position, distance,
  height, flying, combat state and target, and every animation event of a list (FireSingleStart_Mouth1, WeaponFire ...)
  the graph sends: whether the AI ever asks for the breath, and whether a freeze stops the actor or only its drawing.

### First probe run (2026-12-15, owner: "its on and i started the game")
Probe on the dragon spawned 25 m from the player on the Whiterun plain (god mode), no input after the spawn; log lines
`S2SProbe <seconds> ...` in Papyrus.0.log 12:06:12 - 12:07:50. **Verified** (log):
* All 24 events registered (none refused), so the graph accepts FireSingleStart_Mouth1 / WeaponFire. In 98 s the only
  animation event was `weaponDraw` (51.3 s). **No FireSingleStart_Mouth1, WeaponFire or any attack event**: the AI never
  asked for the breath.
* 0 - 51 s: combat state 0, no target. It flew straight away from the player, climbing, at 9.9 m/s (25 m -> 258 m out,
  0 -> 64 m up). Not combat: idle flight.
* **The freeze is the actor, not its drawing:** 11.4 - 21.7 s the position does not change (107 m out) while the reported
  speed stays 9.3; then it jumps 86 m in one 0.4 s tick (107 -> 193 m). Again 24 - 32 s (196 m), then a 32 m jump.
  3D stays loaded throughout. From 33 s on it moves smoothly at 230 - 258 m, so distance alone isn't the trigger.
* 51.1 s: combat state 2 (searching), target the player (00000014), 180 m out, 64 m up; 84.4 s: state 1 (in combat).
  From 51.7 s to the end (46 s) **position fixed and speed 0**: in combat it doesn't move or attack at all.
* `IsFlying()` is false the whole time, also 64 m up (no vanilla Starfield race sets the Flies flag; ours doesn't).
* **The breath works when asked (verified, owner: "yes"):** `prid FF01A341` (the ref id from the probe's init line, no
  clicking) + `sae FireSingleStart_Mouth1` at 12:25, dragon still frozen 180 m out in combat: once the console closed the
  graph sent 9 `WeaponFire` (1190.9 - 1193.5 s, ~0.3 s apart, the 9 fire moments of FireSingle_Mouth1) and then
  `weaponFireEnd`. Animation side, slot routing and fire timings are fine. Not seen: whether a flame projectile came out
  (the dragon was off-screen, south of the player, at night). The fault is the flying AI never choosing the attack, and
  standing still in combat.

### Probe run 2: race flag Flies (2026-12-15, owner: "yes")
S2SProbe.esm with a RACE override of S2S_DragonRace setting DAT2 flags bit 7 (Flies; `actor_probe.py --race-flag
S2S_DragonRace:Flies`, read back: only that bit differs, 0x2420400108819 -> ...899). Same spawn, no input after it,
12:36:09 - 12:37:40. **Verified** (log): **no change that matters.**
* `IsFlying()` still false the whole run (so in Starfield it doesn't read the race's Flies flag, or the flag is not bit 7:
  unresolved which).
* Flew straight away, climbing, smoothly to 206 m out / 36 m up; at 22.3 s the probe got `unload` then `load 3D=true`
  (3D reloaded); from 23.8 s to the end (67 s) the position never changed while the reported speed stayed 9.9.
* Never entered combat (state 0 for 90 s), no animation events at all.
* So far: Flies doesn't switch on flight combat, and the far-out stall is not the race flag. The installed probe
  plugin still carries the flag (the run-1 plugin is in stale\2026-12-15_S2SProbe_before_flies).

### Skyrim's dragon: data, not scripts; Starfield keeps the flight API (2026-12-15, owner: "Are trying to hard to ride on starfields AI instead of coverting over skryims")
* **Verified (Skyrim Scripts.zip, dragonActorSCRIPT.psc, 258 lines):** the dragon's actor script drives no movement.
  It plays effects on graph events (DragonLandEffect / ForcefulLandEffect / TakeoffEffect / TailAttackEffect / Wing
  attacks / PassByEffect / KnockbackEvent: camera shake, impact sets, KnockAreaEffect, the fly-by sound), registers
  dragon attacks with the WI quest, and on death runs MQKillDragon's deathSequence (soul absorb). Flight, landing,
  hover, perch and breath are engine code steered by the race, movement types, DragonBehavior graph, csDragon's CSFL
  and the shout spells (Findings above). DragonPerchScript / defaultDragonSetLandingMarker are 19 / 12 lines.
* **Verified (Starfield Data\Scripts\Source\Actor.psc):** Starfield keeps Skyrim's flight Papyrus API, all native:
  CanFlyHere, GetFlyingState (0 not flying, 1 taking off, 2 cruising, 3 hovering, 4 landing), IsAllowedToFly,
  IsFlying, SetAllowFlying(abAllowed, abAllowCrash, abAllowSearch), Get / SetForcedLandingMarker.
* Course change: convert DragonRace's own data (movement types, csDragon, DragonBehavior, shouts, perches, the
  effects script) instead of patching FlyerA's behaviour. A new-named graph is not a blocker (header test, 2026-12-09).
  Open: what puts an actor into flight state in Starfield (Ghidra trace running). The probe now also logs
  GetFlyingState / IsAllowedToFly / CanFlyHere.

### What puts an actor into flight in Starfield (2026-12-15, headless Ghidra, agent F; owner: "Yes")
Starfiled 44 / Starfield.exe.1 (1.16.244); command files and outputs in the session scratch agentF\q1-q16 / r1-r16.
* **Fly state (verified):** 3 bits at actor+0xf8 (mask 0x1c000): 0 none, 1 taking off, 2 cruising, 3 hovering,
  4 landing, 5 perching, 6 action. Papyrus IsFlying (0x141fd1280) = state not 0 and not 5; GetFlyingState
  (0x141fd10f0) returns it.
* **Only graph events and AI procedures set it (verified):** the single writer FUN_141944c20 is called by the
  animation-event handlers FlightTakeOff -> 1, FlightCruising -> 2, FlightHovering -> 3, FlightLanding -> 4,
  FlightPerching -> 5, FlightAction -> 6, (FlightLand, supported) -> 0; by the package procedures Travel / FlightGrab /
  two others (-> 2, perch -> 5, gated by IsAllowedToFly); by the path requests FlyHover (-> 3 if its action fails),
  FlyLand (-> 4), FlyAction (-> 6). A FlyTakeOff path request only performs the take-off action and **waits for the
  graph** to send FlightTakeOff / FlightCruising. No race flag, movement type or character-controller code writes it.
* **Allowed to fly (verified):** IsAllowedToFly = actor+0x4b0 bit 0x80 (the race flags, copied from race+0x730 = RACE
  DAT2 u64 at byte 32, through an NPC-level mask; so **Flies = DAT2 byte 32 bit 7 is correct**), graph bool Injured
  false, actor+0xfc bit 7 set (every actor at init; SetAllowFlying toggles it) and bit 4 clear (set by an actor-value
  callback, which value unresolved), Health > 0. Combat's Flight Link (supported) = IsAllowedToFly paired with fly
  state != 0.
* **Verdict:** IsFlying false was expected: FlyerA's graph never sends the Flight* events (supported: vanilla flyers
  read false too). Skyrim's DragonBehavior is exactly what sends them (its take-off / cruise / hover / land states),
  so the faithful route is data: Skyrim's race flags (Flies) + Skyrim's graph with its Flight* events + the
  take-off / land actions (AACT ActionTakeOff / ActionLand ... exist in Starfield.esm; which default-object slots
  +0x2b8 / +0x2c0 hold unresolved). No script; SetAllowFlying(true) adds nothing (already set). Fallback only: an SFSE
  call to FUN_141944c20.

### Stage A: Skyrim's flight-state events on the dragon's clips (2026-12-15, owner: "yes")
* **How Skyrim's graph sends them (verified, DragonBehavior.hkx via skyrimbehavior.read):** as state **enter notify
  events**: ST_Flight FlightCruising (32 clips), ST_Hover FlightHovering (21), the nine ST_TakeOff_* FlightTakeOff,
  ST_Land FlightLanding (52), the touch-downs FlightLanded, ST_Perch FlightPerching (25), ST_Flight_Kill_Grab
  FlightAction (7); FlightLandEnd comes from clip triggers, FlightCrashLandStart from transitions.
* **Starfield graphs have no state enter events (verified, 347 vanilla .agx):** their event senders are clip events
  (descriptor `<events>`, read through AnimationOffsets), `Send Event On End`, NT_TIMER_EVENT and NT_EVENT_CONTROLLER
  (catch one event, send another). So the rule puts a state's announcement on its clips at frame 0.
* **Rule (creature_auto.state_entry_events, creature_build.with_flight_event):** every clip a Skyrim state plays gets
  that state's flight-state event (FLIGHT_STATE_EVENTS, the ones Starfield's handlers act on), the innermost
  announcing state wins, a clip announced as two states is left out (none in DragonBehavior: 131 clips, 0 clashes).
  The dragon's clips: MTIdle_Hover FlightHovering; MTForward_Glide, MTFastForward_Flap, MTAscend_Climb,
  MTDescend_Dive, MTBank* FlightCruising. Additive slots, death fall-overs and the breath layer get none.
  animtables.retarget_set(timed_events=...) gives an added clip carrying one its AnimationOffsets line.
* Next: build (auto8), check the descriptors and tables, install with the owner's OK, probe run with the race's
  Flies flag (probe override) and the flight state logged.
* **auto8 built (43/43), verified:** only the dragon's files differ from auto7 (36 descriptors + its AnimationOffsets;
  S2SCreatures.esm byte-identical). 22 Skyrim clips carry an event: FlightCruising (glide / flap / climb / dive / banks,
  flight hits and roar), FlightHovering (hover idle, hover turns, hover staggers, the hover exhale), and
  MTLand_CrashLongGetUp FlightLanding (it ends Skyrim's crash landing; here the get-ups after a knock-down use it).
  AnimationOffsets: FlyerA's lists only the attacks and the breath (vanilla: Idle / Soar / Walk are not listed, yet their
  descriptors carry Sync events), so the 19 added own clips got lines and the template clips (Idle, SoarForward ...)
  did not. **Supported hypothesis:** runtime events come from the descriptor and the table is the AI's timing; the probe
  now registers the Flight* events, so the run shows which clips' events arrive (listed vs not).

### Stage A in game (2026-12-15 14:04, owner: "yes")
auto8's 37 dragon files installed (auto7's in stale\2026-12-15_S2SCreatures_before_auto8), probe script with flight
state / allowed / can-fly and the six Flight* events, probe plugin with the race's Flies flag. Same spawn, no input after
it, 100 s logged. **Verified** (log):
* `IsAllowedToFly()` **true** every line: the race's Flies flag reaches the actor (Ghidra's reading confirmed in game).
* `CanFlyHere()` **false** every line (245 of 245). Starfield reads it from the cell / worldspace (agent F:
  FUN_1418db280, `+0x380 != 0`), not the actor: our converted Tamriel worldspace says no flying here. Unresolved: which
  WRLD / CELL field that is, and whether take-off and flight combat check it.
* `GetFlyingState()` 0 throughout; **no Flight* event arrived** (none of the six, all registered), although the hover
  idle (FlightHovering at frame 0, not in AnimationOffsets) played at spawn. Same course as before otherwise: flew off
  climbing, stalled at 103 m (12 - 20 s), jumped to 183 m, combat state 2 at 27 s with weaponDraw, state 1 at 60 s,
  then still for 70 s at 178 m.
* Open: whether descriptor events reach the actor only through AnimationOffsets (the breath's WeaponFire did, with its
  line), or whether the table-listed clips (banks, climbs, turns) simply never played.

### Why no Flight event arrived, and what "can fly here" reads (2026-12-15, headless Ghidra, agent G; owner: "yes")
Command files / outputs: session scratch agentG\q1-q10 / r1-r10, scripts scan.py, wrld.py, skywrld.py, ctda.py.
* **Clip events need a registered name (verified).** The .afx parser FUN_142230530 looks every `<event>` name up in
  the animation event registry (FUN_1422173d0 on DAT_1461dd750) and keeps it only if found. The registry is filled
  only from `anim_events.xtbl` (loader FUN_14220fd40 -> FUN_1422149e0; name1 Graph Event / Game Event / Both /
  Special). The vanilla table (889 entries, checked by Claude) has WeaponFire as `Both` and **no Flight* name at
  all** (nor TakeOffInitiateComplete, FlightLandEnd ...): exactly the probe's result (WeaponFire arrived, no Flight*).
  The AnimationOffsets loaders never consult the registry (supported: the table line is not what delivered
  WeaponFire). Fix: register the names in an anim_events fragment, as the installed S2S Magic Nodes mod does
  (`meshes\animtextdata\fragments\S2SMagic\tables\anim_events.xtbl`, read through SAM).
* **CanFlyHere (verified):** FUN_1418db280 = exterior cell (`cell+0x48 & 1` clear) and its worldspace's +0x380 set;
  +0x380 is the WRLD's **MHDT** (max height data) subrecord, loaded by FUN_140bb5f60 / reloaded on worldspace change
  (FUN_140bc1c90). None of Starfield.esm's 433 WRLD records has MHDT (CanFlyHere is false everywhere in vanilla), nor
  do ours (SKY_Tamriel in SkyrimTerrainTamriel(_Mars).esm / SkyrimWorlds_Register.esm, the city worlds). Skyrim's
  Tamriel MHDT is in Update.esm / Dawnguard / Dragonborn: 45608 bytes = int16 minX -57, minY -43, maxX 62, maxY 51,
  then 4 bytes per cell (2 x 2 quadrants), the layout Starfield reads.
* CanFlyHere itself is called only by the Papyrus native and the condition functions (no data uses it), so false does
  not block take-off. **Supported:** the max-height lookup FUN_140bc1e30 (cell MHDT, else the worldspace's) feeds
  FUN_141d319d0 (builds PathingRequestFly) and the combat aim tracker, so without MHDT flight combat likely gets no
  fly points: a candidate for "stands still in combat" and the stalls. Unresolved: the height unit conversion.

### Both fixes built (2026-12-15, owner: "yes"), offline, not yet in game
* **Event registration (converter):** creature_tables.write ships `meshes\animtextdata\fragments\S2SCreatures\tables\
  anim_events.xtbl` naming the flight events our clips carry, as `Both` like WeaponFire (event_fragment /
  events_to_register; test_animtables). For the dragon (auto8 clips): FlightCruising, FlightHovering, FlightLanding.
* **Flight heights (scripts/terrain/flight_heights.py, src/fo4sf/flight_heights.py, tests/test_flight_heights.py):**
  Skyrim's Tamriel MHDT (Dragonborn.esm's; Skyrim reads its bytes **unsigned**, quadrant qx + 2qy with qx 0 = west /
  qy 0 = south, verified: ceiling >= the quadrant's LAND maximum in 11,185 of 11,186 cells) moved onto SKY_Tamriel:
  Skyrim units / 70 + the overlay's 385 m, each 50 m quadrant the highest Skyrim ceiling it overlaps, rounded up to
  Starfield's 256 m steps. Starfield reads the bytes **signed** (MOVSX at 0x140bc20a4) and picks the byte from
  |x| mod 100 (so halves swap in negative cells; constants 0.01 / 100 / 0.02 read from the exe). Result: cells
  x -34..36, y -26..30, 16,196 bytes, ceilings 256 - 1,024 m; never below Skyrim's at 20,000 random points (mean
  131 m above). Written as S2SFlightHeights.esm: the game's winning SKY_Tamriel record (SkyrimBleakFalls.esm's, town
  plugins copy it) with MHDT added, byte-identical otherwise; masters = that plugin's + it.
* **Unresolved, logged next run:** the probe's positions at the Whiterun gate test spot read z 116 - 175 m, but the
  installed terrain (SkyrimTerrainTamriel - Main.ba2) is 470 - 535 m at those x / y and the Whiterun gate is not at
  Skyrim x 2,652 m in the Skyrim / 70 frame: game positions may not be the plugin frame there, or the actor is in
  another worldspace. The probe now logs the worldspace, cell and player position on load. CanFlyHere only needs an
  MHDT on the actor's worldspace; the ceilings' placement depends on that frame.
* Converter follow-up: the terrain / town builders should carry the MHDT themselves (every town plugin copies the
  WRLD and would drop an override's MHDT).

### Event registration in game (2026-12-15 14:51, owner: "ticked and started")
Installed: the anim_events fragment (S2S Creatures), the probe script logging world / cell / player, S2SFlightHeights.esm
(ticked by the owner, after SkyrimBleakFalls.esm). Same spot, spawn, no input after it, 100 s. **Verified** (log):
* **The flight events arrive now:** FlightHovering at 1.3 - 2.5 s, then FlightCruising every second for the whole
  run. `IsFlying()` **true** and `GetFlyingState()` 3 (hovering) then **2 (cruising)** from 3 s on: registering the
  names was the missing piece; the dragon is in Starfield's flight state for the first time.
* **But it never moved:** position 2565.03 / -806.19 / 116.65 on all 245 lines (spawn point, 25 m from the player,
  same height), graph Speed 6.8 - 10 throughout. Combat 2 then 1 at 30 s; no attack events.
* **The worldspace is the planet's:** `NirnPlanetWorld157133510438593312 (FF01396A)`, cell `Surface (200012B3)` -
  a runtime world (FF FormID), not SKY_Tamriel. So S2SFlightHeights.esm (on SKY_Tamriel) does not apply: CanFlyHere
  false on every line, for the player too.
* **Game positions are the plugin frame shifted:** at Riverwood (spawn marker 263.3 / -674.7 / 384.8 in the plugin)
  `getpos` read 2663.31 / -1374.74 / 182.93: +2,400 m x, -700 m y, about -202 m z. With that shift the test spot
  (2,652 / -807.5) is Skyrim cell (4, -2): Whiterun, as named; the earlier "terrain 470 m vs z 116" mismatch was the
  frame, not the terrain.
* Supported hypothesis: once flying, the dragon moves only along flight paths, and those need the world's max-height
  data (PathingRequestFly reads it; agent G), which the runtime planet world lacks - before, not flying, FlyerA's
  ground-style movement still moved it. Next: how a runtime planet world gets +0x380 (copied from a WRLD record such
  as the overlay's or a template, or never), else the combat DLL sets it.

### Where the planet world could get flight heights (2026-12-15, headless Ghidra, agent I; owner: "yes")
Command files / outputs: session scratch agentI\q1-q7 / r1-r7 (cellmhdt.py, findcell.py, riprefs.py).
* **The planet world is a runtime copy (verified):** instanced from a template WRLD (FUN_140ad0400 ->
  FUN_140bb8c20 -> FUN_14132b870 -> FUN_14132dea0, DisposableInstancedFormDB); a planet's PNDT CNAM entries (lat, lon,
  WRLD; Nirn's names SKY_Tamriel, Jemison's NewAtlantis) each make one. Its constructor FUN_140bb3cd0 zeroes +0x380,
  and the reload FUN_140bc1c90 scans only the world's own file records (none for an FF form; supported). So no
  plugin record gives the planet world an MHDT; CanFlyHere stayed false with SKY_Tamriel's in place (observed).
* The overlay's CELL forms are reused in the planet world (supported: game cell 200012B3 = SkyrimTerrainTamriel.esm
  CELL 0x12B3 at (1, -2); the dragon's position minus the 2400 / -700 m shift lies in it).
* **Per-cell MHDT exists (verified):** the CELL loader FUN_140ae6830 reads a CELL `MHDT` (float base + 50 x 50 bytes,
  2 m grid, height = base + 2 x byte) and the lookup FUN_140bc1e30 checks it before the world's; 4 NewAtlantis cells
  in Starfield.esm carry one. Unresolved: whether the cell's stored grid coordinates match the planet frame, which
  the lookup needs.
* **DLL route (verified hook):** the one call to the reload is at 0x14057fd4b in SetWorldSpace (`49 8B CD E8`, call
  -> 0x140bc1c90, checked by Claude from the exe bytes). A wrapper calls it, then, if the new world's +0x380 is 0 and
  it is a converted planet world, stores a buffer allocated with the game's MemoryManager (FUN_1422c7ad0 on
  DAT_145e603c0, freed by FUN_1422c7560 on leaving). The data must be in the planet frame: cells +24 x / -7 y, bytes
  re-picked where a cell changes sign, heights -202 m. Unresolved: whether that offset is the same on every landing.

### Per-cell flight heights test plugin (2026-12-15, owner: "yes"), offline
flight_heights.py `--cells X0 X1 Y0 Y1 --z-shift -200 --load-order <plugins.txt> --plugin-dir ...` also overrides
those SKY_Tamriel cells with a CELL MHDT (after XCLC, 2,504 bytes as vanilla): Skyrim's ceiling over each 2 m square
(its 4 corners and centre), in the planet world's height frame (overlay heights - 200 m, measured at Riverwood:
ground 382.8 m in the plugin, getpos z 182.93), base = the lowest ceiling (lowered so the highest fits 255 steps;
nothing is ever lowered below Skyrim's). Each cell is the load order's winning copy, byte-identical apart from the
MHDT; cells whose winning plugin has another master list are skipped (no FormID remapping). Built for x -4..6,
y -7..3 around the Whiterun test spot: 102 cells, 19 skipped (Markarth / Riften / Windhelm / Solitude / FO4Port
copies, e.g. (0, -2), (1, -1)); the test cell (1, -2) has base 119 m, ceiling 123 - 127 m at the dragon's spawn
(it stood at 116.6 m). Same file name as before (S2SFlightHeights.esm), so no MO2 change. Fixed on the way: the
master-list reader skipped a master whose name is 9 characters (size byte 0x0A = newline; re.S).

### Per-cell heights in game (2026-12-15 15:26, owner: "yes")
S2SFlightHeights.esm with the 102 cell MHDTs installed (the world-only build in stale\2026-12-15_FlightHeights_before_cells).
Same run, no input after the spawn, 92 s. **Verified** (log): world NirnPlanetWorld (FF013AB0 this time), cell
Surface 200012B3 (= the overridden cell (1, -2)); FlightHovering at 1.3 s, FlightCruising every second, fly true,
fly state 2, allowed true, canfly false (expected: CanFlyHere reads only the world's MHDT), combat 1 at 30.7 s.
**The dragon still never moved** (2565.03 / -806.19 / 116.65 on every line, graph speed 9.9 - 10). So either the
cell data is not found in the planet world (the grid question agent I left open), or the max heights are not what
holds a cruising flyer in place. Unresolved; the code path that moves a flying actor decides it.

### What moves a cruising flyer (2026-12-15, headless Ghidra, agent J; owner: "yes")
Command files / outputs: session scratch agentJ\q1-q17 / r1-r17 (names.py, race.py, movt.py, npc.py, flst.py).
* **Verified:** entering a fly state (FUN_141944c20 -> FUN_1419470c0) switches the actor's movement controller
  (actor+0x240) to the flight agent sets: with the race's Flies bit, sets holding "Path Follower Flight" (FUN_141ab7b70
  / FUN_141ab7e60: controller+0x5c == 2 -> the full set with planner output, +0xc0 = 3; else a set with no handler,
  +0xc0 = 0xb). The flight path follower's update FUN_142771e80 starts `if (path == 0) { out.speed = current speed;
  return; }`: **with no path a cruising actor stands still and still reports its speed** - exactly what the log shows.
* Paths: the procedures' path helper FUN_141a9d720 builds a PathingRequestFly whenever the fly state is not 0 / 5;
  PathBuilderFlyPath (FUN_140ea9eb0) needs only the actor (height-smoothed in high process, else straight) and reads
  **no MHDT and no navmesh**. The fDetachedFlightPathing* ini settings belong to the virtual path follower: not it.
* **Movement type is not it (verified):** our race's movement subrecords equal FlyerARace's (FlyerA_Default_MT, SPED
  6.0 / 9.9 / 10 / 14, which is the logged Speed); Starfield has no fly MOVT (43 MOVT records).
* Max heights matter for combat hover / orbit points only (FUN_140bc2400 via FUN_141d319d0 / FUN_141d30880 builds
  candidates from cells with a CELL MHDT); whether an overlay cell's stored grid is in the planet frame stays
  unresolved (if not, every candidate is ~2.4 km off).
* Out of combat the dragon runs DefaultMasterPackageList_Creature (sandbox / wander): either it never asks for a path
  while flying, or a path exists and the no-handler set is active. Skyrim's dragon NPCs (EncDragon01Fire etc.) carry
  no packages at all (checked by Claude): Skyrim's engine flies them itself.
* **Test built:** the probe now asks the creature, 6 s in, to PathToReference the player (Actor.psc:490; the same path
  request) and logs the result and position. Moves -> the movement works and the dragon needs flying AI (Skyrim's
  default flight behaviour or Travel / Orbit / Hover procedures); does not move -> the controller side (read
  actor+0x240 +0xc0 / +0x5c with a tiny DLL).

### Path-to-player test in game (2026-12-15 16:01, owner: "yes")
Probe with the 6 s PathToReference(player, 1.0, 1.0, 10 m). Same spot, no input after the spawn. **Verified** (log):
`path to player: start, fly state 2` at 7.48 s, `result 1` at 7.55 s - it returned within 0.07 s with the dragon
still 25.05 m away (target radius 10 m) and **no movement** before or after (2564.98 / -806.19 / 116.65 on every
line, 92 s; combat 2 at 20 s, 1 at 20.6 s). So even an explicit path request ends at once without moving it: not
(only) missing AI packages. Per agent J this points at the movement controller side (which agent set is active,
actor+0x240 +0xc0: 3 full flight set / 0xb no handler; +0x5c), or the request failing at once. Unresolved: what
PathToReference's 1 means in Starfield (Actor.psc gives no codes).

### S2SFlightDiag: a read-only SFSE diagnostic (2026-12-15, owner: "yes build it")
native/combat/sfse/flightdiag (target S2SFlightDiag, not built by a plain `xmake`), kept out of S2SCombat.dll on purpose
(the installed one is from the unmerged casting line). It swaps one vtable slot - MovementAgentPathFollowerFlight's speed
update (secondary vtable 0x144d986f0 slot 2 = FUN_142771e80; slot content checked in Starfield.exe 1.16.244 and again at
load) - for a function that calls the original and counts, and once a second logs every high-process actor in a fly
state: fly state, position, movement controller +0x5c / +0xc0 / +0xc4, and for each follower that ran: updates, how many
had a path (+0x20), its state (+0x18), the path's +0x98 and goal. Log: Documents\My Games\Starfield\SFSE\Logs. Reads
only; no game data changes.

### S2SFlightDiag in game (2026-12-15 16:26, owner: "yes")
Same test (probe + S2SFlightDiag, no input after the spawn, ~55 s logged). **Verified** (SFSE log): the flight path
follower runs for one agent the whole time, 120 updates a second, **every one with a path**, follower state 1, path
+0x98 = 1.0. The AI keeps making flight paths: wander goals around the spawn 42 m up (2478.86 / -801.68 / 158.69,
2510 / -820, 2505 / -839, 2497 / -873, 2545 / -842), then at the combat start goals at the player (2590 / -807.5 /
117.8) and near him (2653.9 / -810.9 / 131.3). The probe log shows the dragon at 2565.03 / -806.19 / 116.65 the whole
time, fly state 2, combat at 40 s. So **the AI and the path side work; the paths are never turned into motion.**
With state 1 (and +0x98 != 0) FUN_142771e80 takes its first branch, which only tweens a speed; steering and moving are
other agents' work. That fits agent J's "flight set without a handler" (controller +0xc0 = 0xb, chosen when controller
+0x5c != 2) - supported hypothesis: the diagnostic's own actor scan logged "0 flying actors" every second (it walks
ProcessLists' high actor handles and reads actor +0xf8; one of those is wrong for this build), so the controller values
were not read. Next: find what sets controller +0x5c (offline), and fix the scan (log the list sizes, find the actor
another way).

### Why the paths never become motion (2026-12-15, headless Ghidra, agent K; owner: "Yes")
Command files / outputs: session scratch agentK\q1-q11 / r1-r11 (al.py / al2.py read the address library).
* **Verified:** controller +0x5c is a byte, 1 = virtual (detached) controller, 2 = AI-driven (FUN_141922740 /
  FUN_141922590: a loaded high-process NPC gets 2, so the dragon very likely has the full flight set 3, not 0xb; not
  yet seen in game). Follower state 1 = normal following (2 / 3 = arrive / done), so state 1 is not the fault.
* **Verified:** a fly state other than 0 / 5 makes FUN_1419470c0 set the character controller (actor +0x228 -> +8 ->
  +0x458) wanted state +0x328 = 4, Flying. **bhkCharacterStateFlying's step (vtable 0x144d65978 slot 8, at
  0x144d659b8) is 0x1402b56d0 = `c2 00 00` (ret 0), an empty function** (checked by Claude in Starfield.exe), while
  OnGround (0x1423f0bc0), Floating (0x1423f1d90, which turns wanted velocity +0xb0 into output velocity +0xd0) and
  Spaceship (0x1423b8270) have real steps. The only agent that drives a flying controller, MovementAgentFlightController,
  is in the player's sets only. **Supported hypothesis:** nothing in Starfield moves a flying NPC; vanilla flyers never
  enter a fly state (no Flight* events registered) and move on the ground sets with the Standard handler - which is
  how our dragon moved before its Flight events were registered.
* Fix options: (1) data only - drop the Flight* events again: the dragon moves like vanilla flyers, but loses Skyrim's
  flight states (no IsFlying, no 3D flight paths, height only from the graph); (2) faithful - an SFSE step for the Flying
  state (swap that one vtable slot for a step that turns wanted velocity into output velocity without gravity, like
  Floating's).
* S2SFlightDiag fixed: ProcessLists' high actors are at +0x60 (CommonLibSF's +0x58 holds a zeroed u32 - the "0 flying
  actors"), +0x5c read as a byte, and it now logs the character controller's wanted state and both velocities.

### Fixed S2SFlightDiag in game (2026-12-15 16:55, owner: "Yes")
Same test, ~70 s. **Verified** (SFSE log): the dragon is found (FF019286, base 1700081B), fly state 3 then 2, movement
controller mode 2 (AI-driven) and **set 3 - the full flight set** (agent K right, the 0xb theory wrong), flying byte 1.
Character controller (+0x228 -> +8 -> +0x458): **+0x328 = 6** (not the 4 agent K expected - the state enum or offset is
off by something; unresolved), +0xb0 constant 1.00 / -0.05 / 0.00 (so not a wanted velocity), and **+0xd0 a real,
changing velocity of ~10 m/s toward each path goal**: -9.38 / -0.78 / +2.47 while the goal was west and 42 m up,
+9.7 / +1.9 / +1.5 and +9.97 / -0.80 / -0.05 after the combat goals east. The follower ran with a path all along.
Position: 2565.03 / -806.19 / 116.65 on every line (both logs). So **the whole AI and movement chain works down to a
velocity on the character controller; that velocity is never integrated into the position** - consistent with the
flying state's empty step, but the exact missing step (what turns +0xd0 into motion in the other states) is not traced.

### Why the velocity is never applied, and the fix (2026-12-15, headless Ghidra, agent L; owner: "Yes")
Command files / outputs: session scratch agentL\q1-q8 / r1-r8 (scan.py: every write to +0x328).
* **Verified** (byte checks by Claude in Starfield.exe): character states 0 OnGround, 1 Jumping, 2 InAir, 3 Climbing,
  **4 Flying** (vtable 0x144d65978, step = 0x1402b56d0 `c2 00 00`), 5 Swimming, **6 Floating** (0x144d69800, step
  0x1423f1d90), 7 Spaceship; 0xb = nothing pending. ctrl +0x2e8 = current state, **+0x328 = pending state**, committed
  only by FUN_1423ad7b0 (`40 53 48 83 ec 40 83 b9 28 03 00 00 0b ...`), which every state's step calls - Climbing's whole
  step is `cmp [rdx+0x328], 0xb; je; mov rcx, rdx; jmp commit`.
* The logged 6 is the engine's own request: FUN_1418f2f40 at 0x1418f3be5 (`41 c7 85 28 03 00 00 06 00 00 00`) asks for
  Floating every frame for a weightless actor (actor vfunc 0x3c0 = FUN_141960ab0). Flying's empty step never commits
  it, so the controller stays Flying, where FUN_1423ad990 takes a kinematic branch (sets +0xd0 = disp / dt - our logged
  10 m/s - but no input velocity, no collision move); why that branch's transform set doesn't move the actor is
  unresolved and does not matter for the fix.
* **Fix built: S2SFlight.dll** (native/combat/sfse/flight, `xmake build S2SFlight`): Flying's step slot becomes
  Climbing's commit, so the engine's Floating request goes through and the normal branch moves the NPC with Floating's
  physics (vertical input kept, no gravity while weightless) and collision. It refuses to patch unless the Flying slot,
  the empty step, the commit function, Floating's step slot and the request write all match 1.16.244.
* Open: what makes the dragon weightless (actor +0x4b0 bit 34 or gravity x 0); landing via FUN_1419470c0(0) skips
  FUN_14179a2d0 (run only when the previous state was 4). S2SFlightDiag now also logs the current state and +0x110.

### S2SFlight in game: the dragon flies (2026-12-15 17:34, owner: "Yes")
S2SFlight.dll + the updated diagnostic, same test, no input after the spawn, ~60 s, 26 screenshots. **Verified:**
* S2SFlight's checks all passed at load ("flying character state step installed"). From the first second the character
  controller's current state is **6 (Floating)**, nothing pending (0xb), +0x110 = 0 (no gravity).
* **The dragon moves** (both logs): it took off and flew at ~10 m/s toward its wander goals, climbing from 116.6 to
  158.6 m in game z (42 m up, the planner's flight height), turning as the goals changed (2565 -> 2513 / -764 / 155.7 ->
  2391.8 / -696.0 / 163.2). Screenshots show it taking off, flapping and flying across the sky.
* It spotted the player at ~11 s (combat 2, then 1 at 16 s) but kept flying away; at ~30 s, 232 m out and 46.6 m up,
  it switched to **hovering** (fly state 3, agent set 4, speed 0, FlightHovering events every second, slowly turning)
  and stayed there for the rest of the run, combat 2 (searching). No attack events, no breath (232 m is far outside its
  range). Open: why flight combat keeps its distance / loses the target, and the hover point choice (agent J: combat
  hover / orbit points come from cells with a CELL MHDT, possibly in the wrong frame).

### Why it hovers forever, and what the graph translation needs (2026-12-15, agent M + Claude; owner: "Yes")
Agent M command files / outputs: session scratch agentM\q1-q11 / r1-r11 (strs.py, dotab.py, aact.py, skyidle*.py).
* **Verified:** Starfield's flight code sends no graph event by name (none of Skyrim's dragon event names is a string in
  the exe). The AI performs **actions** - ActionFlyStart 0003B4E3, ActionFlyStop 0003B4E4, ActionHoverStart 0003B4E5,
  ActionHoverStop 0003B4E6, the same FormIDs as Skyrim - and the graph event comes from IDLE records under them.
  **Checked by Claude:** Skyrim.esm has the four dragon trees under those actions (FlyStartRootDragon 3B552,
  FlyStopRootDragon 3B554, HoverStartRootDragon 3B556, HoverStopRootDragon 3B558); **Starfield.esm has no IDLE under
  any of them.** Starfield IDLEs: EDID, CTDA (32 bytes), DNAM (graph path, e.g. AnimTextData\Tables\Graphs\
  Creature_Flying.agx), ENAM (event), ANAM (parent, previous), FNAM - Skyrim's layout. Condition indices carry over
  (GetFlyingState 633, GetIsInjured 645, crash / hasty land requests 646 / 647).
* So every flight action the AI performs on our dragon finds no idle. HoverStart falls back to setting fly state 3
  itself (FUN_141946c80 at 0x141946e2f); **HoverStop has no fallback** (FUN_141946eb0). CombatBehaviorHover
  (FUN_141d319d0) ends a hover after a CSFL-scaled timer by queuing a take-off request, which in state 3 becomes
  ActionHoverStop - nothing happens, the dragon hovers forever. That is the bug seen at 17:34.
* Skyrim's trees (scratch dragon_bhv\skyrim_flight_idles.txt): FlyStart -> TakeOff / TakeOff_Vertical (state 0 or
  perch 5), FlyStartHover (state 3), FlyStartCruise (state 2); FlyStop -> FlyStopDefault(Safe), FlyStopInjured(Safe),
  FlyStopCrash, FlyStopHasty(Vertical), FlyStopPerch* (perch furniture); HoverStart -> HoverStart, HoverStartSafe;
  HoverStop -> HoverStop, HoverStopVertical. DragonBehavior's BHR_Default (scratch dragon_bhv\flight_events_map.txt):
  ST_Ground, ST_TakeOff, ST_Flight, ST_Hover, ST_Land, ST_Perch, ST_Flight_Kill_Grab, switched by exactly those events
  (FlyStartCruise / FlyStartHover from anywhere, HoverStart Flight->Hover, HoverStop -> hover exit -> HoverToCruise ->
  Flight, FlyStop* Flight->Land, TakeOff Ground/Perch->TakeOff, LandEnd Land->Ground).
* Graph -> game: FlightTakeOff (1), FlightCruising (2), FlightHovering (3), FlightLanding (4), FlightPerching (5),
  FlightAction (6), and **FlightLand** for touchdown (Skyrim's FlightLanded has no Starfield handler), FlightLandEnd.
  Starfield pushes Direction, VerticalDirection, Speed, Pitch, Roll, TurnDelta, PitchDelta (+ smoothed) to the graph.
* Our graph (FlyerA's Creature_Flying copy) has no flight states at all: hover idle vs flight locomotion is picked by
  Speed in blend trees, so no event could switch them. Translation plan: (1) the converter writes Skyrim's four IDLE
  trees with DNAM = the dragon's graph and the events kept; (2) the dragon graph gets a top state machine with
  Skyrim's states - first Hover and Flight (the current hover idle and locomotion trees), switched by FlyStartHover /
  HoverStart(Safe) and FlyStartCruise / HoverStop(Vertical); then TakeOff, Land, Ground, Perch from Skyrim's clips;
  (3) every event registered in anim_events.xtbl; the state-entry clips keep announcing Flight*.
* **Built (2026-12-15, offline, creatures_auto9 via the new --reuse):** S2SCreatures.esm = auto8's records + 9 IDLEs
  (S2S_Dragon_FlyStartRootDragon 01001180 ... HoverStopVertical 01001188; under ActionFlyStart / HoverStart /
  HoverStop, DNAM AnimTextData\Tables\Graphs\Creature_Flying.agx, Skyrim's CTDAs); s2s_dragon_flying.agx [20, 18] is
  now an event switch: Idle (hover idle) on FlyStartHover, HoverStart, HoverStartSafe; Locomotion (default) on
  FlyStartCruise, HoverStop, HoverStopVertical, blend 0.5 s; the six registered in anim_events.xtbl. Every other file
  byte-identical to auto8. Take-off / landing / perch idles left out (no graph states yet). Not tested in game.
* **In game (2026-12-15 18:25, creatures_auto9 installed, owner: "Yes, install and test"; no input after the spawn):**
  verified from S2SFlightDiag.log and the probe's Papyrus log. The dragon spawns cruising (fly state 2, the switch's
  default; before, the hover idle put it in 3 at once), floats (char state 6) and follows flight paths (the follower
  ran ~120 times a second, every update with a path). It found the player at 18 s, was in combat (1) from 20 s, and
  flew passes at the player for a minute: 8.7 m, 5.2 m, 14 m away at the player's height, turning back each time,
  never further than ~100 m. It never hovered in this run, so HoverStart / HoverStop were not exercised; no breath.
  (The probe's old path-to-player call still ran once at 7.5 s; the passes came from the combat AI after 20 s.)
* **The freeze, pinned down:** at 66.3 s the probe's OnLoad fired (its "registered" line: the dragon's 3D was loaded
  again, 59 m from the player), and from that moment the graph sent no more events (FlightCruising every second until
  65.1 s, none after), the position and the character controller's output velocity stayed exactly the same for the rest
  of the run (70 s), while the AI went on: combat 1, the follower updating with a path, Speed ~10. So after that 3D
  reload the dragon's animation graph no longer runs, and nothing moves it. Run 2 (2026-12-15, "flies" test) froze the
  same way right after a 3D reload at 22 s. A reload at 17.4 s in this run did not freeze it. **Unresolved:** what
  reloads the 3D of an actor in view, and why the graph does not start again afterwards.
* **Why a 3D reload (agent N, 2026-12-15; scratch agentN q1-q13 / r1-r13):** OnLoad / OnUnload come from one event,
  TESObjectLoadedEvent (sink FUN_1420e8640). It is sent by the base Set3D FUN_140b40430 when the new root is set and the
  parent cell (actor +0xB0) has state +0x4f == 10 (**checked by Claude** in the decompile: `param_1[0x16]` / `+ 0x4f ==
  '\n'`), and by the cell change on a move FUN_140b48ca0 (cells found from X / Y only, 100 m), which detaches havok
  (vfunc +0x518) and re-attaches it (vfunc +0x520 = FUN_141939630) only while the process level (process +0xe7) is
  below 2. The re-attach reuses the controller at process data +0x458, re-adds it to the world only when its +0x10
  differs, and skips actors whose life state (+0x290) is 2 or 4 (**checked**: `((int)param_1[0x52] - 2U &
  0xfffffffd) == 0`). The sky-cell distance unload is fSkyCellRefProcessDistanceMult x 100 = 1000 m, so not at 59 m.
  Supported: the 59 m OnLoad was a cell crossing or a cell-state change; the graph manager (process data +0x250)
  belongs to the process, not to the 3D. Unresolved: why the graph stopped and why the 17 s reload did not freeze it.
* **S2SFlightDiag v3 (built, not installed):** a "load:" line per flying actor each second: parent cell (FormID, state,
  sky-cell flag), loaded data / 3D root / its no-animation bit, form flags, the process-list skip bit, life state,
  process level, graph manager (graphs, active), the controller's physics world and owner, and CHANGED: which of 3D /
  controller / world / graph / cell differ from the second before.
* **In game with S2SFlightDiag v3 (2026-12-15 19:02, owner: "yes"; no input after the spawn):** the dragon cruised and
  made passes at the player again for 1 min 50 s, then froze at 19:04:44 at 2564.57 / -751.78 / 121.73 - **within 3 m
  of the 18:26 freeze (2562.11 / -754.54 / 122.47)**, about 55 m north of the player and ~5 m above his height. Verified
  from the log: in the second it stopped, nothing in the "load:" line changed (same parent cell FF0139E4, the world's
  persistent sky cell, state 10; same loaded data, 3D root, graph manager, controller; no-animation bit clear; process
  level 0; life state 0). The graph's FlightCruising stopped (last at 19:04:43), the position and the controller's output
  velocity froze, the follower kept updating with a path. The probe's OnLoad came 3 s **after** the freeze (19:04:47)
  with the 3D unchanged, so the reload is a consequence, not the cause. **Supported hypothesis:** something at that spot
  (the ground or a converted object ~5 m above the player's footing) stops the dragon when it flies into it; unresolved
  why the animation graph stops too.
* **How the 19:04 freeze ended (same run, verified from S2SFlightDiag.log; nothing was sent to the game):** after 96 s
  still, the engine moved the dragon 150 m in one second (19:06:21, 2564 / -752 / 121.7 -> 2653 / -871 / 121.7, then
  211.8 the next second); its graph sent FlightCruising again at once. It froze again 33 m from the player at 2557.7 /
  -803.5 / **121.5**, and after 66 s (losing the player, combat 0) was moved 330 m away and 330 m up (19:07:47, z 449),
  flying normally since. **All three freezes today were at z 121.5 - 122.5** with the player's feet at 116.6 on a flat
  plain, each right after a flight path aimed at the player's feet: supported hypothesis, the dive takes the dragon's
  body (about 5 m from centre to belly) into the ground and it sticks; the jumps look like the engine's stuck-actor
  recovery. The stuck-attack idea (AttackEnd never sent) is less likely and was not tested (the dragon was flying again
  when checked).
* **Ground contact (agent O, 2026-12-15; scratch agentO q1-q11 / r1-r11):** the controller's +0x320 bit 0x100 is
  "supported" (set from the support query each frame), +0x170 the ground normal; the Floating step 0x1423f1d90 commits
  OnGround only when **both** 0x100 and 0x8000 ("has gravity") are set (**checked by Claude**: its first bytes are
  `mov ecx,[rdx+0x320] ... and eax,0x8100; cmp eax,0x8100; jne`). A weightless flyer (0x8000 clear, the engine asks for
  Floating every frame) touching ground therefore keeps floating and keeps writing its output velocity - so ground
  contact alone should not stop the step (supported). What does stop it: +0x320 bit 0x20000 "keyframed" (set by the
  graph's DisableCollision event), a no-collision byte +0x4b4, the actor move FUN_1418eae50 (Actor vtable slot 212,
  **checked**) not running. No stuck-actor recovery exists in the code (unresolved what moved the dragon 150 / 330 m;
  candidate: the detached flight controller, which jumps a flyer along its path after 2 + 4 s). Unresolved: what stops
  the graph.
* **S2SFlightDiag v4 (built, not installed):** a "ground:" line per flyer each second: calls this second of the actor's
  move, the controller update and the Floating step (vtable counters, hooked on the first logging tick, after
  S2SFlight's load check of the Floating slot; the three slots **checked** in the exe), the controller's vtable and
  +0x320 flags (supported / gravity / keyframed), +0x324, ground normal, +0x4b4 / +0x4b5, actor +0x37c and +0x4b0.
* **In game with S2SFlightDiag v4 (2026-12-15 19:45, owner: "yes"; no input after the spawn):** the dragon flew passes
  for 67 s and froze at 19:46:12 at 2563.58 / -769.13 / 121.64. Verified from the log: **in the frozen seconds the
  actor's per-frame move (Actor vtable slot 212) is not called at all (0 calls / s, 109-120 before) and neither is the
  controller's Floating step (0, 109-120 before)**, while the flight path follower keeps running 113-120 times a second
  with a path; the graph's FlightCruising stopped at the same moment. **It was not touching the ground**: supported 0
  in every frozen second, ground normal up, no keyframe bit, +0x4b4 0, gravity 0, nothing in the load / cell / 3D /
  graph line changed. **Correction:** the earlier "dives into the ground" hypothesis was wrong. The freeze heights
  (121.5 - 122.5) are the AI's pull-out / orbit points (this path's goal 2563.64 / -748.52 / 122.11), and each freeze
  came the moment the dragon reached one and the AI switched to the next path (here at 19:46:11, toward the player's
  feet). The "registered" probe lines every ~16 s are the probe's own re-registration, not reloads. Unresolved: what
  stops calling the actor's move and graph update for this actor (the caller of slot 212 decides it).
* **What stops the update (agent P, 2026-12-15; scratch agentP q1-q25 / r1-r25):** the actor's move (slot 212) has one
  caller, the actor's transform-delta event sink (Actor+0x38, vtable 0x144cb9f58 slot 1 = 0x1412b0170), fed by
  AnimationManager::Update (0x14221f6e0, vtable 0x144d4e678 slot 7) from the graph update, which Actor::UpdateAnimation
  (0x1418f1920, Actor vtable slot 228) runs. So the move and the Floating step only run downstream of the animation
  update: no graph update, no move, no clip events - matching the v4 log. The per-actor job FUN_141a850a0 skips
  UpdateAnimation when actor+0x378 bit 21 is set, which it writes every frame through FUN_14195acd0(actor,
  `bMinimalUpdateOnFullOcclusion:AI` && actor+0x4d8 bit 0x4 "fully occluded"). **Checked by Claude in Starfield.exe:**
  the call site bytes at 0x141a85408 (`cmp byte [0x145f44530],dil; ... call 0x14195acd0`), the setting's name, the
  target's first bytes and the three vtable slots. Supported hypothesis: the dragon's pull-out point lies inside an
  occlusion / room volume the player's list holds, so it is put on minimal update and can never fly out. Not in the
  owner's inis (default on). Unresolved: whether this is the gate that fires (the v4 "skip" field read +0x37c, the
  wrong dword), and the 66-96 s jump.
* **The fix and diagnostic v5 (built 2026-12-15, owner: "Yes, build both"; not installed):** S2SFlight now also wraps
  the minimal-update call at 0x141a85424 (refused unless the 33 bytes from 0x141a85408 and the target's first 14 bytes
  match): an actor in a fly state (actor+0xf8 bits 0x1c000) is never put on minimal update; everything else unchanged.
  Once a second it logs how many frames it refused for a flyer and how many of those had the fully-occluded bit.
  S2SFlightDiag v5 adds a "gate:" line per flyer: animation updates this second (Actor slot 228 counter), the minimal bit
  actor+0x378 bit 21 (the v4 "skip" field read +0x37c, corrected), the occlusion bits +0x4d8, the line-of-sight timer
  +0x2bc, byte +0xd2, form flags 0x20 / 0x800, +0x208 bits 0 / 26 and the setting byte.
* **In game with the minimal-update guard and diagnostic v5 (2026-12-15 20:25, owner: "Yes, install and test"; no
  input after the spawn):** the dragon flew passes for 1 min 41 s and froze at 20:26:51 at 2578.04 / -765.15 / 120.96,
  again one second after the AI switched from the pull-out goal (2593.30 / -740.86 / 123.12) to a path toward the
  player's feet. Verified from the logs: **the minimal-update gate never fired** (minimal bit 0 throughout, the occlusion
  bits only ever 0 or 0x1 "3D not visible", never 0x4; S2SFlight logged no override), and **the animation update kept
  running 109-119 times a second through the freeze**, +0xd2 = 2, form flags clear. Yet the move and the Floating step
  dropped to 49 then 0 calls / s and the graph's FlightCruising stopped, exactly as before. So agent P's gate is
  **ruled out**: the animation update runs but the graph produces no motion (no transform-delta event, so no move) and
  no clip events - supported hypothesis: the graph has switched into a state that plays nothing (for example FlyerA's
  attack branch with no attack clip, the AI starting an attack as it turns back toward the player). Also at the freeze:
  the controller's +0x320 bit 0x40000 cleared (0x46240009 -> 0x46200009). The guard stays harmless (it changes nothing
  unless the gate fires) but is not the fix.
* **Same run, after the freeze (owner: "Yes, send them" for prid / sae AttackEnd / sae FlyStartCruise):** by the time
  the console was ready the dragon had freed itself (20:29:27, after 155 s, with a 230 m jump; the controller's +0x320
  bit 0x40000 came back on at the release as it had gone off at the freeze). Watched 4 more minutes to send the events
  at the next freeze; none came (it flew high, 800-1000 m). Nothing was sent.
* **Automatic freeze check in the probe (built 2026-12-15, owner: "Yes, build it"; not installed):** Starfield's
  Papyrus has no SendAnimationEvent (only Actor.PlayIdle / PlaySubGraphAnimation, checked in Actor.psc), so
  actor_probe.py --idle-event writes standalone IDLEs into S2SProbe.esm (no parent, no conditions, DNAM the creature
  plugin's own IDLE graph - Creature_Flying.agx, ENAM the event): 02000800 AttackEnd, 02000801 FlyStartCruise. The
  probe script watches its creature every 0.25 s: in a fly state and not moved for 3 s it PlayIdles AttackEnd and logs
  the result, 5 s later FlyStartCruise if still stuck, and logs "moving again" with the stage when it moves. The old
  path-to-player request at 6 s is removed. The probe's RACE and NPC_ overrides are identical to the installed probe's.
  Untested: whether PlayIdle of a parentless IDLE reaches the graph.
* **In game with the probe's freeze check (2026-12-15 20:52, owner: "Yes"; no input after the spawn):** one freeze,
  20:53:17 - 20:54:16 (about 59 s, freed by itself with a 230 m jump, then out of combat). The check fired 3 s in, but
  **PlayIdle returned false for both idles** (AttackEnd, FlyStartCruise): the game refused the parentless IDLEs, so
  nothing reached the graph and the stuck-attack test is still open. Seen again in the diagnostic, both at this freeze
  and the 20:26 one: at the freeze the controller's +0x320 bit 0x40000 and the actor's +0x4d8 bit 0x1 go off, at the
  release both come back on, while the animation update keeps running 117-120 / s; the graph sends no FlightCruising
  for the whole freeze. Next: send the events from SFSE (the graph holder's notify call) instead of PlayIdle.
* **S2SFlightDiag v6 (built 2026-12-15, owner: "Yes"; not installed):** the freeze check moves into the diagnostic,
  which sends graph events the way the console's sae does: the graph holder's NotifyAnimationGraphImpl (holder vtable
  slot 1). Checked in the game's RTTI: Actor's base IAnimationGraphManagerHolder sits at +0x60 (base class 16, vtable
  0x144cb8d18), as CommonLibSF's layout has it. A flyer whose position has not changed for 3 logging ticks (3 s) gets
  AttackEnd, 5 s later FlyStartCruise; each logs whether the graph accepted it, and "moving again" logs the stage.
* **In game with diagnostic v6 (2026-12-15 21:06, owner: "Yes"; no input after the spawn):** two freezes. **The graph
  refused every event sent to a frozen dragon** (NotifyAnimationGraphImpl returned 0 for AttackEnd and FlyStartCruise),
  and **the first freeze came out of combat** (21:06:57 - 21:07:04, 15 s after the spawn, at a wander point 36 m above
  the player; combat began only at 21:07:31). So the **stuck-attack idea is ruled out**: freezes happen without any
  attack. The second (21:08:18, at a pull-out point in combat) lasted 67 s and ended one second after the dragon lost
  the player (combat 0 at 21:09:24, moving 21:09:25, a 290 m jump up) - as at 19:07:45 / 19:07:47. Each time: the
  animation update keeps running ~120 / s, the graph sends nothing, refuses events and produces no motion; the
  controller's +0x320 bit 0x40000 goes off. Supported hypothesis: the graph itself is not being stepped (agent P:
  AnimationManager::Update returns early when graph +0x280 or +0x2a8 is 0), though the actor's animation update calls it.
* **S2SFlightDiag v7 (built 2026-12-15, owner: "Yes"; not installed):** a "graph" line per flyer each second: how
  often AnimationManager::Update (0x14221f6e0, vtable slot 0x144d4e6b0) ran for the actor's active graph (process data
  +0x250 -> +0x40[+0x78]), how often the actor's transform-delta sink (0x1412b0170, slot 0x144cb9f60, keyed this -
  0x38) got a motion event, and the fields the graph update returns early on (agent P's decompile r4.txt lines
  293-303: +0x280 / +0x2a8 null; 0 <= +0x2dc, +0x2e0 < +0x2dc, +0x2e8 == +0x2f8), plus +0x2e4, +0x270, +0x3bc.
* **In game with diagnostic v7 (2026-12-15 21:40, owner: "Yes"; no input after the spawn):** two freezes (21:41:57 -
  21:42:54, 56 s, at a pull-out point 5 m above the player; 21:44:45 - 21:44:51, 6 s, out at 36 m), events again refused
  (accepted 0). **Verified: the actor's transform-delta sink gets no motion events during a freeze** (deltas 113-119 / s
  while flying, 0 frozen, 23 in the second it came loose) while its animation update keeps running 119-120 / s - so the
  graph stops producing motion. **My graph read was wrong:** process data +0x250 -> +0x40[active] gave 0x7FF79FA8E678,
  an address inside the game image, not a graph (its "+0x280 / +0x2a8" read the strings "Twist" / "C_Waist"), so the
  "steps" count (keyed by that) and the skip fields of this run mean nothing. Fix: take the graph from the motion event
  itself (its source is the graph's event source, graph +0x78 per agent P) and log the step count for that graph.
* **In game with diagnostic v7b (2026-12-15 22:01, owner: "Yes"; no input after the spawn):** the graph read now works
  (the graph that sends the dragon's motion events, 0x2A09CA97E60; its update counted 111-120 / s). One freeze,
  22:03:32 - 22:04:32 (59 s, at a pull-out point 5 m above the player, in combat), ended again one second after the
  dragon lost the player (combat 0 at 22:04:30). **Verified: during the freeze the graph keeps stepping (112-117 / s)
  but sends no motion event (deltas 0) and no clip event, and refuses AttackEnd / FlyStartCruise**; none of its update's
  early-return conditions holds (+0x280 / +0x2a8 set, +0x2dc -1, +0x2e8 = +0x2f8 = 84 as when flying). So the graph is
  updated normally and simply produces nothing. Supported hypothesis: it has moved into a node with nothing to play and
  no way out (a dead end in the graph), entered by an event sent to it just before the freeze.
* **S2SFlightDiag v8 (built 2026-12-15, owner: "Yes"):** logs every event sent to a flyer's graph through the Actor's
  graph holder (Actor+0x60 vtable 0x144cb8d18 slot 1 = 0x140f09f60, checked in the exe), with its name, the call's
  third argument and the result, repeats folded. **Caveat on the v6 / v7 "refused" results:** that function takes a
  third argument (it reads r8 as a byte: `movzx edi, r8b`), which CommonLibSF's one-argument declaration does not pass,
  so the freeze check sent it a random byte - the "accepted 0" results may not mean the graph refused the events.
* **In game with diagnostic v8 (2026-12-15 22:23, owner: "Yes"; no input after the spawn):** three freezes (22:23:45,
  65 s; 22:25:22, 3 s; 22:26:22, still frozen at the end), each at a pull-out point ~5 m above the player. **The graph
  holder's notify (Actor+0x60 slot 1) carried no event from the game at all in 4 minutes** - only the diagnostic's own
  AttackEnd / FlyStartCruise (both returned 0, sent with the right third argument 0). So the game's AI does not send
  events through that function; its actions reach the graph by another path, which this hook cannot see. The freeze's
  trigger is still unresolved; ruled out: an event sent through the Actor's graph holder.
* **Static check of the dragon's graph (2026-12-15, owner: "Yes check the graph"; offline):** the graph
  (s2s_dragon_flying.agx, from FlyerA's) stacks override switches above the flight/Pathing tree: Death, Cripple
  (exit CriticalHitEnd), Stagger (StaggerEnd), Flinch blend, MeleeAttackSwitch (exit AttackEnd), DodgesAndEvades (exit
  **ActionEnd**), RangedCombatBlend. While a switch is on its override side, the dragon's motion comes only from that
  branch. Checked every tag reachable through the graph and its vanilla sub-graphs against the dragon's 53 clips:
  **Creature_Dodges has 5 states and the dragon has a clip for none** (DodgeLeft/Right/Back, EvadeLeft/Right). Each
  dodge state leaves only when its clip ends, and ActionEnd is sent only on reaching the sub-graph's end state - so a
  dodge event puts the graph into a state with nothing to play and no way out: no motion, no events, which is the
  freeze as logged. The freeze check never sent ActionEnd (it sent AttackEnd / FlyStartCruise), consistent with it not
  freeing the dragon. Starfield.esm has the five dodge idles (Creature_DodgeLeft 0x19267 etc., DNAM Creature_Root.agx).
  Also missing: 21 of Creature_Melee's 24 tags (exit AttackEnd), FireSingle_Mouth2 / FireSingle_Tail, and 15 run /
  stop tags of the Pathing tree. **Supported hypothesis**, not verified: that the freezes are dodges. Unexplained by
  it: the one short (7 s) freeze out of combat.
* **In game with diagnostic v9 (2026-12-15 22:43, owner: "Yes"; no input after the spawn):** three freezes (22:44:09,
  7 s; 22:45:03, 58 s; 22:47:18, still frozen at the end). ActionEnd, then AttackEnd, then FlyStartCruise, now sent
  with the notify call's third argument set: all returned 0 and none freed the dragon. **Unresolved:** whether this
  call delivers events at all - it has returned 0 every time and was never tried on a moving dragon, while the
  console's `sae` did deliver FireSingleStart_Mouth1 to this dragon earlier (verified). So the dodge hypothesis is
  neither confirmed nor ruled out by this run.
* **Console test on a frozen dragon (2026-12-15 22:51, owner: "Do it"):** froze 22:50:45 at a pull-out point;
  `prid FF0185E6`, `sae ActionEnd` -> the console printed "The anim event 'ActionEnd' was not processed by the graph";
  `sae AttackEnd` -> no such message (processed), but the dragon stayed frozen (deltas 0 four seconds later). The
  console's sae reports per event whether the graph took it. **Supported: the freeze is not a dodge** - in the dodge
  branch the DodgesAndEvades switch listens for ActionEnd. The diagnostic's own sends (always "0") were not a reliable
  signal.
* **Freeze cause found (verified, console test 2026-12-15 22:58, owner: "Yes"):** dragon frozen at a pull-out point
  22:58:08; `sae StaggerEnd` and `sae CriticalHitEnd`: "not processed by the graph", still frozen; **`sae FlinchEnd`:
  processed, and the dragon moved within the same second** (deltas 0 -> 113). **Correction:** my previous entry said
  AttackEnd was processed - wrong; the console's "not processed" message for it had not printed yet when I took the
  screenshot (it shows in the next one). So the dragon freezes in the **flinch** branch: FlinchBlend (Enable FlinchStart,
  Disable FlinchEnd) hands the body to Creature_Flinches, whose impact selector picks a Flinch_* clip by body part and
  direction; the dragon has no Flinch_* clip, so nothing plays and FlinchEnd (sent only on reaching the end state after
  the clip) never comes. My offline tag scan missed this because it did not read NT_ANIMATION_IMPACT_SELECTOR tables.
  Still unknown: what sends FlinchStart at the pull-out points (the player in god mode does not attack).
* **Stand-in clips in game (2026-12-16 03:45, creatures_auto10, commit 74be53cb; no input after the spawn, 4 min):**
  the converter now gives every clip tag the dragon's graphs can reach a clip (fo4sf.graph_tags; 69 stand-ins, the
  10 Flinch_* tags borrow its CriticalHit clips = MTFlight_Hit, 91 frames, in place). Result: the dragon flew the whole
  4 minutes (motion reports 113-121/s every second) except **one 5 s stop at 03:45:38-43** (motion reports 0, then it
  flew on by itself, freeze check stage 1, its sent events did nothing as before). A 3 s in-place hit clip with no
  root motion plus blends fits a flinch that now ends (**supported hypothesis**: what started it is not logged).
  **Not settled:** the dragon never went into combat this run (combat 0 on all 610 probe lines; it wandered 25-424 m
  away and never saw the player), and every long freeze (56-155 s) was in combat at a pull-out point. The out-of-combat
  freezes before were short too (7 s on 12-15 21:06). So the long-freeze fix still needs a run in combat.
* **Forced-combat test did not happen; unloaded flyer climbs (verified, S2SProbe Papyrus log, 2026-12-16).**
  At 04:36:32 the dragon (FF019D4D) wandered 938 m from the player and was unloaded (probe: `unload`, `3D false`).
  From then on its position stayed fixed in x/y but rose in 40 m steps, about 1.3 m/s, for 2 h 40 min while the
  game ran: 190 m at 04:36:32, 11 950 m at 07:16, 12 390 m at 07:19. The diagnostic stops logging an unloaded flyer,
  so S2SFlightDiag.log has no lines after 04:36:32. `prid FF019D4D` + `startcombat player` at 07:16:17 put it in
  combat with the player for about 10 s (probe `combat 2` at 07:16:20, `combat 0` at 07:16:30), 12 km away and unloaded,
  so the in-combat flinch freeze is still untested.
  Supported hypothesis: the low-detail movement of an unloaded flying actor keeps adding height (40 m per step), so
  any dragon that flies out of the loaded area drifts upward without limit. Unresolved: which code adds the 40 m.
* **Stand-in clips did not stop the in-combat freeze (verified, probe22 logs, 2026-12-16 07:28-07:32).**
  Fresh dragon FF01C3F6 spawned by the player (07:28:43), `startcombat player` at 07:29:01, no other input.
  Graph motion deltas dropped to 0 for 57 s (07:29:48-07:30:45, combat 1/2, ended when combat went to 0) and again
  from 07:32:00 (still frozen at 07:32:33). Both at the same point, 2550.1 -757.9 122.0 and 2551.5 -758.6 121.9,
  5 m above the player, the usual pull-out point. Shorter stops: 12 s right after the spawn, 9 s at 07:29:06.
  So either the flinch stand-ins are not being picked by the graph, or this freeze is a different branch. Unresolved.
* **FlinchEnd retest spoiled by my own input (2026-12-16 08:35).** The freeze watcher (deltas 0 for 2 s, then console
  `prid` + `sae FlinchEnd`) fired at 08:35:39 while a separate `startcombat` console sequence was being typed; the two
  key streams mixed, the console received `hEnd` ("Script command not found") and stray keys opened outpost placement
  mode (nothing placed: "Area is restricted"). Usable reading: a 3 s stop at 08:35:38-40 that ended on its own before
  any input, consistent with the stand-in flinch clip (3 s) now finishing (supported hypothesis). The 57 s freeze at
  07:29:48 remains unexplained. Rule for next runs: one input sender at a time; the watcher only acts on a stop of
  5 s or more, so a flinch that ends by itself is not counted.
* **No long freeze in 10 min of combat, but no attack runs either (2026-12-16 08:37-08:48).** After `startcombat player`
  the dragon FF01C3F6 stayed in combat (Papyrus combat state 1) the whole time but held 490-740 m straight above the
  player (x/y within about 20 m) and never came down; the graph produced motion every second except one 1 s blip at
  the command. So the pull-out freeze could not happen and the FlinchEnd check was not sent. Unresolved: why a dragon
  in combat stays hundreds of metres above its target (it got there after the 07:32 freeze ended).

* **Stage B1 built (2026-12-16, creatures_auto15, offline):** Skyrim's BHR_Default translated behind the copy's Alive
  input; 192 clips under Skyrim's names; details and gate in dragon-expected-behaviour.md, "Stage B1 built".
