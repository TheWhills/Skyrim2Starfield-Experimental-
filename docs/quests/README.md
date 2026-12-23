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
| Result | First check | With controllers, rewards and the player's role | With finished towns (2026-12-23) |
|---|---|---|---|
| clean | 68 | 96 | 100 |
| starts and reaches every stage, but a script used somebody or something that is not there | 289 | 270 | 277 |
| starts and reaches every stage, other script errors | 32 | 24 | 15 |
| one stage not reached | 4 | 2 (CWMission03 205, DA15 10) | 0 (3 in the full run; see below) |
| does not start | 3 | 4 (C00VilkasTrainingQuest, CR13; MQ101 and TGRGF did when tried again) | 4 (C00, C00VilkasTrainingQuest, CR13, MQ101) |
| crashes the game (twice, the second time in a new game) | 0 | 0 | 0 |
| log lines about something that is not there | 4,842 | 3,902 | 3,799 |

First check: put together from three runs of one day (47 min for all, then the failed ones and those whose logs were
lost); its first count did not see the "None object" errors, whose line does not name the script. Second: one run, 43 min.
Third: one run, one launch, 41 min, no crash (the run before, with two records per person, crashed 6 times); no property
of our scripts is left unbound any more (the log's 3,360 such lines are Starfield's own quests). CWMission03, DA15 and FreeformRiften17 missed stages in it: a stage sends the
player somewhere, and the game drops every setstage until that place is loaded. The check now repeats it; run again, the
three reach every stage (counted so in the table).
C00 started in one of three tries, MQ101 in two: starting is not reliable for them, cause unknown.

**Loading a save after certain quests crashed the game** (C03, DA11, dunAnsilvundQST; fixed by general rules in papyrus.py,
evidence in docs/ai/research-log.md, 2026-12-22):
- A script that keeps a quest's stage script in a variable keeps the quest instead (5 of Skyrim's 14,228 scripts).
- `SetRace` never passes on "no race", which a race that is not converted yet is (Aela as a werewolf): the person keeps theirs.
- "Essential" and "protected" are set on the person, not on their base record. A script that names only the base record finds
  the person through Starfield's `GetUniqueActor`, and most of our people lack Skyrim's "unique" mark (ACBS flags 0 or 5
  in S2SFaceTest.esm): for them nothing was set. Since 2026-12-23 the people have Skyrim's marks (next section).
- Checked in the hidden copy: 60 loads after the stages that crashed (C03, DA11 and dunAnsilvundQST), then the quick check of 30 quests (those that crashed and those whose own scripts changed) in one
  launch: no crash, the same results as in the table. The other 366 were not run again.

What it found and what became of it:
| Found | Quests | |
|---|---|---|
| A thing the quest needs is made at somebody who is not in the world: Starfield does not start the quest at all | 17 | fixed: the thing stays away, the quest starts |
| 40 scripts did not compile, and every script that names one of them failed with it | not counted | 39 fixed by general rules (papyrus.py: updates asked of another script, events written as functions, self-only functions, parameters that no longer fit, `var` as a name); left: DLC2MQ06MiraakBossBattle |
| References a script needs exist only while their cell is loaded (23: statues, levers, stands) | 10 | fixed 2026-12-23: the towns keep them loaded (below); an indoor reference only |
| An update that nobody listens to, in Skyrim either | 20 | harmless |
| The same, but a second script on that person does listen (SwapJobAliasScript) | Favor255, Favor258 | open: the call must reach every script of the form |
| Quests without objectives that hold others together were left out (465 empty script properties) | not counted | fixed: they come along (below) |
| Reward lists, gold and items were left out | not counted | fixed for what has an item (below) |
| The player as a unique person (NPC 000007) | 11 | fixed: the forced reference 000014 |

### What quests need of the towns (2026-12-23, owner: "Yes")
`scripts/interior/finish_town.py` is the last step of a town build (src/fo4sf/townfinish.py; about a second, IDs stay):
- **Kept loaded:** what Skyrim keeps loaded indoors (levers, chests, stands, beds: 2,185 references in 23 of 26 places).
- **Marks:** our people are unique, essential and protected as in Skyrim (458 records in S2SFaceTest.esm).
- **One record per person:** a town no longer copies people to give them schedules and factions; a role per placed person
  in its quest `S2S_Schedules_<Town>` does (653 people). Two records of one person crash the game when a save is loaded after
  a script changed them (docs/ai/research-log.md, 2026-12-23).
- **Installed 2026-12-23** (owner: "Back up and install"): 26 places in the game's Data and S2SFaceTest.esm in "S2S Face
  Test", the same bytes as tested. Before: C:\Modding\work\s2s\towns_before_finish (manifest.json says where each goes).
- **Tested in the hidden copy:** 8 launches with 3 loads each and all 396 quests without a crash; people's
  packages fit the hour at 8:00, 11:48 and 23:00 (246 people of four cities); essential and protected people go down and
  live; Riverwood's shops trade; the barrow (18 + 6 + the pull bar) and all 8 endings of the letter quest pass again.
  Not run: a complete town build with this step at its end; beds and sandboxing by eye; places other than those named.

### What comes along with a quest (2026-12-22, owner: "Yes")
- **Controllers** (`questconv.controllers`): every quest that the scripts or conditions of a quest name, and those they
  name in turn: 158 behind the 396. Their stages, roles and scripts convert, their dialogue does not yet (noted with the
  number of lines). Those that Skyrim starts with the game start with it, in the test build too.
- **Items** (`Converter.item`): the one a town, weapon or clothes plugin already has (--items); an enchanted one is given
  as its plain form; other plain things, keys, ingredients and potions are made under Skyrim's name, value and weight but
  **look like a plain Starfield item** (137 in all quests: dragon claws, house keys ...) until their models convert.
  Not converted: armour and weapons no plugin has (Thieves Guild and Dark Brotherhood armour, amulets, staves), arrows,
  scrolls. Each town plugin has its own copy of an item, so a quest that counts ingredients only knows one of them (open).
- **Reward lists** (`Converter.levelled`): Skyrim's levels, counts and chances; entries with no item yet are left out. Gold is
  Starfield's credits 1:1, as in the shops.
- **Names:** a script property named like one of Starfield's own scripts and reached into (MS01Script) becomes S2S_<name>,
  in the plugin too. Ingredient is Potion in scripts, SoulGem is MiscObject: the kinds our items have.
- Building all quests takes 54 s instead of 31. The letter quest names no controller and gives no new item: its plugin comes out byte for byte as
  the installed one.

What is missing most now: placed people and things (Enable on nothing in 168 quests, map markers 92), scenes (87),
armour, aliases filled by a place's own people (ALFA, ALFL).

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
2. From the quick check, what opens most quests for the least work: scenes, map markers (the towns' persistent references
   are done, above); then the controllers' dialogue and the items' own models.
3. The small quests that are ready on paper, then the four blockers above by how many quests each opens.
