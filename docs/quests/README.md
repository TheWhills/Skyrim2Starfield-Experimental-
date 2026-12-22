# Skyrim's quests, scripts and scripted events (2026-12-14)

Owner: "we havent touched quests and scripted events yet in our converter ... the end goal is a fully converted skyrim".
First step, agreed the same day: the foundations, aimed at one small quest, "A Lovely Letter" (FreeformRiverwood01).

**State: played to the end in game on 2026-12-14 (owner), one of the 8 endings:** Sven's letter, the lie to Camilla,
back to Sven, quest completed. No error from a quest script in the Papyrus log of that session. **All 8 endings play
through by themselves in the hidden game copy** (2026-12-22, one launch, 397 s; "To check in game" below).

## Commands
```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\quests.ps1
```
Converts the quest(s), plays them through offline and puts the MO2 mod "S2S Quests" in place (`-NoInstall`: only
C:\Modding\work\s2s\quests\out; `-Quest A,B`: others). Then enable it and SkyrimQuests.esm in MO2, below FO4Port.esm.
It reads the towns already installed and rebuilds none of them. First run 1 min 44 s (36 voice lines), later ones 6-9 s.

## How it works
| Part | File |
|---|---|
| Skyrim's script sources -> Starfield's | src/fo4sf/papyrus.py, scripts/quests/build_scripts.py |
| Script attachments (VMAD) | src/fo4sf/vmad.py |
| Quest, aliases, conditions, dialogue | src/fo4sf/questconv.py, skyrim_conditions.json |
| Playing it offline | src/fo4sf/questwalk.py |
| All of it, with voices | scripts/quests/convert_quest.py |

- **Plugin:** SkyrimQuests.esm. A converted record keeps Skyrim.esm's own number, so a rebuild never moves it and a save
  keeps its quests; records Skyrim does not have (player lines, scenes) get a number from a hash, from 0x200000 up.
- **Scripts** are Skyrim's own, recompiled in the namespace `Skyrim:` (17 of their names are Starfield's too, and a
  loose MQ106Script.pex would replace Starfield's main quest). What Starfield lacks goes to `Skyrim:Compat`, which
  writes "S2S: ... is not converted yet" to the Papyrus log when it is called.
- **Dialogue:** a top-level branch is a scene: player line, answer, then the follow-up topics as player choices.
- **Conditions:** numbers are the same in both games except where skyrim_conditions.json has no entry. Those mean
  something else in Starfield and are never copied: rewritten, or the line is left out and reported.
- **Start:** a quest the story manager starts when the player reaches a place starts with the game (no Skyrim place is a
  Location yet). Any other event is reported as not converted.
- **Aliases:** people are the ones the towns placed. An item meant to lie in a container that is not always loaded
  starts on the quest's first always-loaded person instead (the two letters: on Faendal). Nobody is reserved, or the
  towns' small talk and trade would lose them.
- **Nothing is lost silently:** every gap is in the printed list and <Work>\report.json. Nothing is installed when a
  quest has no ending, a dead end, or a script that fails.

## Measured (Skyrim.esm, offline)
- Scripts: 9,323 of 9,412 compile (as they are: 7,931 of 9,339). All of them: 1 min 35 s.
- Conditions: 77,802 of 82,873 have the same number and name; about 25 functions were renamed; the rest mean something
  else or are gone.
- "A Lovely Letter": 10 scenes, 21 states, 8 endings, 0 dead ends; 37 of 37 lines voiced.
- All 396 quests with objectives go through without an error; 37 have nothing missing on paper. About ten of those have
  dialogue of their own, e.g. The Spiced Wine, Dark Ancestor, A Bad Trade, Grin and Bear It, Payment Delivery. Not
  played through, offline or in game. What stops the others, most common first: people or things not placed yet (246),
  answers with no convertible condition (112), aliases that search a location (107), speakers who are no alias (107).

## To check in game
**In the hidden copy, 2026-12-22** (owner: "Yes"): scripts/harness/cases/lovely_letter.case, written by quest_case.py from
the offline routes, talks to the three people and picks their answers; no stage is set from outside.
```powershell
python scripts\harness\game_case.py run --case scripts\harness\cases\lovely_letter.case --instance-dir "D:\S2S Test Quests"
```
| Run | Result | Cause |
|---|---|---|
| first | 0 of 8 | the test clicked while the menu still ignores clicks |
| clicks until taken | 6 of 8 | the test read the current stage, which is the highest one: 105 hid stage 20 |
| asks whether a stage was reached | **8 of 8**, 397 s | |
| broken on purpose: Camilla's answer script (0005C836) taken away | ending 3 fails at stage 230, ending 4 passes | as it should |
| broken on purpose: the quest's own script taken away | ending 3 reaches 320 but fails at "ended" | as it should |
Every one of the 14 player lines is said, every stage of each way is reached and the quest stops at each end. Lines were
skipped as a player does by clicking, so voices are not checked. After a skipped reward the same line is offered once
more; picking it only closes the talk. Skyrim marks no stage of this quest as completing it, so ours ends unmarked too.

By the owner, 2026-12-14: Sven's side with the lie (Sven > 1, Camilla "I have a letter from Faendal. (Lie)", Sven's
reward). What the hidden copy cannot tell:
1. The voices, and whether the people look right while they talk.
2. The objectives and their markers on screen; the letters' text.
3. The 25 credits.

Proven by that run: the choice action in a plugin of ours, an item created on a person and handed over by script, stages
set by answers, the end of the quest. Not reported either way: voices, objective text and markers, the 25 credits, whether
it starts on an older save. Not used by this quest and unproven: scenes that start scenes (deeper trees), timers.

## Every quest started once: the quick check (2026-12-22, owner: "Yes")
All 396 quests with objectives in one test plugin (D:\S2S Quest Check, never installed), each started from the same save in
the hidden copy, every one of its stages set, the script log read. It says the records and scripts work; **not** that a
quest can be played.
```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\quests.ps1 -EveryQuest -Work "D:\S2S Quest Check"
python scripts\harness\quest_check.py --plugin "D:\S2S Quest Check\out\SkyrimQuests.esm" --instance-dir "D:\S2S Quest Check\game"
```
| Result | Quests |
|---|---|
| clean | 68 |
| starts and reaches every stage, but a script used somebody or something that is not there | 289 |
| starts and reaches every stage, other script errors (22 unheard updates, 10 references not loaded) | 32 |
| one stage not reached | 4 |
| does not start | 3 |
| crashes the game (twice, the second time in a new game) | 0 |

Put together from three runs of one day (47 min for all, then the failed ones and those whose logs were lost): the first
count did not see the "None object" errors, whose line does not name the script.

What it found and what became of it:
| Found | Quests | |
|---|---|---|
| A thing the quest needs is made at somebody who is not in the world: Starfield does not start the quest at all | 17 | fixed: the thing stays away, the quest starts |
| 40 scripts did not compile, and every script that names one of them failed with it | not counted | 39 fixed by general rules (papyrus.py: updates asked of another script, events written as functions, self-only functions, parameters that no longer fit, `var` as a name); left: DLC2MQ06MiraakBossBattle |
| References a script needs exist only while their cell is loaded (23: statues, levers, stands) | 10 | open: the town builds must make them persistent, as Skyrim does |
| An update that nobody listens to, in Skyrim either | 20 | harmless |
| The same, but a second script on that person does listen (SwapJobAliasScript) | Favor255, Favor258 | open: the call must reach every script of the form |
| Not started: C00, C00VilkasTrainingQuest, MQ101 | 3 | open, cause unknown |
| One stage not reached: CWResolution01 205, DA15 10 (both passed in another run), FreeformRiften20 250, TG02B 200 | 4 | open, cause unknown |

What the scripts miss most, by empty script properties (offline report): quests without objectives that hold others
together (465: DarkBrotherhood, CW, DialogueFavorGeneric, TGRShell ...), placed references (1,069), leveled lists and
misc items, rewards among them (218), scenes (125). By quests that need them: Nazir 22, the player as a unique person 11
(Starfield's player is the forced reference 14), Tolfdir 11, Astrid 11, the Thieves Guild's safe 10, Esbern 10.

## Objects that move (2026-12-21, Golden Claw, part 1)
Owner: "yes, start on golden claw". First piece: Bleak Falls Barrow's gates, levers and puzzles. **Run in the hidden game
copy 2026-12-22: 16 of 16 checks pass** (below); not yet seen by the owner.
```powershell
powershell -ExecutionPolicy Bypass -File tools\owner\quests.ps1 -Objects SkyrimBleakFalls.esm -NoInstall
```
| Part | File |
|---|---|
| Skyrim's object graph (project, character, skeleton, behaviour) -> rig, clips, Starfield graph | src/fo4sf/skyrimobject.py |
| The model: parts under their bone, moving bodies keyframed | sfnif.build_object_nif, skyrimconvert.convert_object_sse |
| Which placed ones, the activators and the references | src/fo4sf/questobjects.py |
| Files (.nif, .rig, .af/.afx, .agx), checked by reading them back | scripts/quests/build_objects.py |
| Parents that open a gate; a furniture lever's animation | scripts/quests/papyrus/S2SActivateParents.psc, S2SPlayOnActivate.psc |

- **Graph:** Skyrim's own, state for state: each state's clip at 30 fps, a held pose is a 2-frame looping clip, the
  events Skyrim sends at a time (`Opening`, `Done` ...) are .afx events on that frame; the start state is the rest pose.
  The scripts stay Skyrim's (`PlayAnimationAndWait("Open", "Opening")`). Sounds (`SoundPlay.*`) are listed, not played yet.
- **Which:** an object moves when its model converts; the references are the town's own (same numbers, overridden in
  SkyrimQuests.esm), or placed anew when the town left them out and everything they hang on is there (links, activate
  parents, script properties). What one needs that is missing keeps it and what hangs on it out, with the reason.
- **Activate parents** (a lever that opens a gate) are a script on the child, which listens for the parent's
  OnActivate and then activates itself after Skyrim's delay.
- **Scripts:** a script's own function with the name of an engine function (SetOpen on default2StateActivator, in 12
  of Skyrim's scripts) is renamed S2S_<name> with its calls; Starfield's compiler refuses the override.

Bleak Falls Barrow, measured: 13 objects of 8 kinds move: both portcullises (one placed anew), the lever, three pull
chains, the pull bar, the sarcophagus lid, the three puzzle pillars and their lever. 5 stay out: the claw door (needs
MS13, the Golden Claw and the door's light effect) with its base and three rings. Build with the quest: 11 s; all
clips read back within tolerance. Not covered yet: traps (blades, darts, oil, swinging walls, pressure plates), the
hidden cave door (Gamebryo controller sequence, no graph), webs, the word wall, 174 of 381 Skyrim object graphs whose
states have no clip (Gamebryo sequences, magic).

- **Names:** Starfield plays only clip tags and events on its own lists. Those it lacks go to
  `AnimTextData\Fragments\S2SQuests\tables` (src/fo4sf/animnames.py), which **SAM** adds to the game: SAM must be on, and
  S2SAnimTags (in "S2S Creatures") for moving loops. `Open`, `Close` and `Activate` are on its list as "Graph Event" only:
  the graph takes them, but PlayAnimationAndWait calls them refused and returns at once. Our graphs call them S2SOpen,
  S2SClose, S2SActivate, and the scripts ask `Skyrim:Compat.Anim` for the name (which passes any other through).

In the hidden game copy (scripts/harness/README.md "Cases"; owner: "Yes", 2026-12-22):
```powershell
python scripts\harness\game_case.py run --case scripts\harness\cases\bleak_falls.case --instance-dir "D:\S2S Test Quests"
```
| Run | Result | Cause |
|---|---|---|
| as installed 2026-12-21 | pillars, levers, chain still; each gate rose once and never closed | names not on Starfield's lists |
| with the name lists | 7 of 9 | a state's ways in shared one input: only the first worked (agx_write; the dragon had it too) |
| each way in its own input | **10 of 10**, 105 s | |
| `Open`, `Close`, `Activate` under names of our own | 13 of 14, 144 s | the lever check's limit (20 degrees in 0.05 s) was too tight: 21.2 measured, 18.7 in Skyrim's own clip; now 28 |
| the same with walking | **16 of 16**, 144 s | |
| with the creek beds as floor, walking through the first gate too | **18 of 18**, 176 s; cases/creek_beds.case 6 of 6, 117 s | |

Checked by measuring the parts: gates hang still when shut; a pull chain opens the first portcullis after its delay and
closes it again; wrong pillars leave the large one shut, the right ones and the lever open it; the wall lever closes it.
The sarcophagus lid swings open. A gate used again after 0.3 s takes the first use only and stays in step with its script.
The player, walked by the game's own pathing, is stopped by the shut large portcullis and gets through it when open; the
first one the same. The Sanctum's pull bar moves and comes back (cases/pull_bar.case).
Gates, a pillar and the wall lever move without jumps (largest step between two looks 0.05 s apart: 0.34 m, 10 degrees).

Open:
- Sounds and how it looks in motion are not checked. From the creek at 37 -101 one view shows grey gaps between the rocks
  (creek3.png): cause not looked into.
- Installed 2026-12-22 (owner: "install it once the tests pass"): SkyrimBleakFalls.esm with the creek beds, S2S Quests with
  the double-use fix. The files before: C:\Modding\work\s2s\bleak_falls\before_creek, ...\quests\before_double_use.
- Four script errors at load: the lever's refActOnFailure01-04 are the dart traps, not converted yet.

## Next
1. The scripted events, on Golden Claw (MS13): objects that move (part 1, above), then traps, triggers, ambushes, the
   claw door with the quest.
2. From the quick check, what opens most quests for the least work: quests without objectives, rewards (gold, items,
   leveled lists), the player as a unique person, persistent references in the towns; then scenes.
3. The small quests that are ready on paper, then the four blockers above by how many quests each opens.
