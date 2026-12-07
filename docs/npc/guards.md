# Guards: how Skyrim's and Starfield's work, and how we convert them

Owner (2026-12-06): "get guards working for our converter ... analyze how Starfield's guards work and how Skyrim's work
and see if we can get guards in our game". Labels: **verified** (seen in the files, command given), **supported**
(strong evidence), **unresolved** (to test in game). Offline reading only so far, nothing tested in game yet.

Probe (read-only): `python -I scripts\npc\guard_probe.py --plugin <esm> --match <regex> [--types FACT,...] [--full]`,
or `--fid <hex,...>` for records in nested groups (placed references, quests).

## Where we are
`town_npcs.py` holds back all 34 of Whiterun's guard references (C:\Modding\work\s2s\whiterun_npcs\town_npcs.json,
**verified**): every one is enable-parented (status "quest"), because the civil war swaps an Imperial set for a Sons set.
Each base is also templated onto a leveled list, so it has no face of its own.
2026-12-07: the hold's guards outside the walls (gate, stables, farms, Riverwood, Rorikstead, the watchtowers) are placed by the
Riverwood build at their posts: "Guards outside the city" below.

## Skyrim (Skyrim.esm, verified)
A guard is built from four layers of records:

| Layer | Example (Whiterun) | What it carries |
|---|---|---|
| Placed base, one per post | `GuardWhiterunImperialPatrolDay1` [000D314C], `...PostDay2`, `...Gate`, `...Jail`, `...GuardhouseSleep` | own packages (PKID: `GuardWhiterunPatrolDayPatrolA` + `GuardWhiterunDaySleepA`; gate: `WhiterunGateGuardForcegreet` / `...Travel`), outfit `GuardWhiterunOutfit`, sleep outfit `GuardSleepOutfit`, CRIF `CrimeFactionWhiterun`, TPLT -> hold template |
| Hold template | `GuardWhiterunImperialTemplate` [000EA0A2] | factions, outfit, TPLT -> `LvlGuardImperial` |
| Side template | `LvlGuardImperial` [0001FC62] | TPLT -> leveled list `LCharGuardImperial` |
| Leveled faces | `LCharGuardImperial` [000E7B2C]: 9 NPCs `EncGuardImperialM01MaleNordCommander` ... `M09MaleGuard` | face (head parts, hair colour), voice (MaleNordCommander / MaleGuard; FLST `GuardVoiceTypes` adds FemaleNord), class, combat style `csHumanMeleeLvl2`, default packages `DefaultGuardPackages` (patrol linked ref, sandbox 512) |

Factions on every Whiterun guard: `CrimeFactionWhiterun`, `CrimeFactionImperial`, `GuardFactionWhiterun`,
`IsGuardFaction`, `GuardDialogueFaction`, the civil-war ones (`CWImperialFaction`, `CWImperialFactionNPC`,
`CWWhiterunGuardNeutralFaction`). Gear: `GuardWhiterunOutfit` -> LVLI `OutfitListGuardWhiterun` = Whiterun cuirass,
Stormcloak boots, Whiterun shield, a helmet list.

The crime faction, `CrimeFactionWhiterun` [000267EA]:
- DATA flags 0x9040 (0x40 = track crime, xEdit TES5).
- CRVA (20 bytes): arrest 1, attack on sight 1, murder 1000, assault 40, trespass 5, pickpocket 25, steal x0.5,
  escape 100, werewolf 1000.
- JAIL = an XMarkerHeading ref [000267E5] (the cell the player is put in), WAIT = `WhiterunJailFollowerWaitMarker`,
  STOL = the stolen-goods chest [0009DC64], PLCN = `WhiterunJailEvidenceChest` (owned by the crime faction), JOUT =
  `BeggarOutfit` (jail clothes), CRGR = FLST `CrimeFactionsList` (every hold).
- Arrest / pay / jail dialogue: topics `DGCrimeForcegreetTopic`, `DGCrimePayFine`, `DGCrimeGoToJail`,
  `DGCrimeResistArrest`, `DGCrimeWantedTopic`; jail time and escape: quests `JailQuest`, `EscapeJailQuest`.
- Global thresholds: `CrimePettyCrimeThreshold`, `CrimeArrestOnSight(Non)ViolentThreshold`.

## Starfield (Starfield.esm, verified)
Same engine shape, sci-fi content. A New Atlantis guard, `UC_NA_Guard_Patrol` [0019D1D7] / `UC_NA_GuardMale01`
[00052C14]:
- Factions (SNAM, 5 bytes: FormID + rank): `CrimeFactionUC`, `GuardFaction` [000A179C], `NewAtlantisFaction`,
  `UCSecurityFaction`. CRIF `CrimeFactionUC`.
- Template: TPLT `LvlSecurity_UC_*` plus TPTA (per-trait template actors; Skyrim has only one TPLT).
- Voice `UCSecurityMale01` / `Female01`, class `CrimsonFleetClass` (yes, on a UC guard; `SecurityGuardClass` exists
  but the guards checked don't use it), combat style `csHuman_Ranged`, outfit `Outfit_UCPolice_with_Helmet`, packages
  `default_PatrolLinkedRef_weaponDrawn` or a hold-position package.

The crime faction, `CrimeFactionUC` [0005BD93]:
- DATA 0x9041 (Skyrim's flags plus 0x1). DNAM `FactionTypeUnitedColonies`. CRGR `FactionSharedCrimeList`.
- CRVA (24 bytes): Skyrim's layout plus one float at the end (0.0045). Values: murder 15000, assault 650, trespass 350,
  pickpocket 500, steal x0.5, escape 1500, then 1500 (Skyrim's werewolf slot). Bounties are about 15x Skyrim's.
- No JAIL / WAIT / STOL / PLCN / JOUT. Instead **PRIS**, a list of references: `PrisonMarkerNewAtlantis` (an
  XMarkerHeading, NAME 0x04, like Skyrim's JAIL), `PrisonMarker_Companion_NewAtlantis` (an XMarker, NAME 0x34, like
  Skyrim's WAIT), `NewAtlantisContrabandContainerRef` / `...CargoContainerRef` (owned by `NewAtlantisFaction`), the
  landing marker `NewAtlantisShipLandingMarker`, and the same set for other cities (Cydonia, Gagarin, ...). The
  Skyrim -> Starfield mapping is one to one apart from the ship and contraband entries (Starfield-only).
- Arrest dialogue: quest `DialogueCrimeGuards` [00269BC0] with stages "Try to arrest", "Resist arrest", "Go to jail",
  a script (`DialogueCrimeGuardsQuestScript`), and globals `CrimeBountyAmount`, `CrimeBribeAmount`. Its two quest
  conditions are condition function 125 (IsGuard in the TES5 / FO4 function table) == 1 and GetInFaction
  `GuardFaction` [000A179C] == 1.

## What that means for the converter
Supported: a converted guard gets Starfield's arrest dialogue and crime handling for free if it (1) is in
`GuardFaction`, (2) passes IsGuard, (3) has a crime faction (CRIF and SNAM) that tracks crime and has a PRIS list.
Skyrim's per-hold factions (`GuardFactionWhiterun`, `IsGuardFaction`, `GuardDialogueFaction`) only matter to Skyrim's
own quests and dialogue conditions.

Unresolved: what makes IsGuard true in Starfield. It is not the class: CLAS DATA is FFFC0000 on both
`SecurityGuardClass` and `CrimsonFleetClass`, and Skyrim's `GuardImperial` and `SoldierImperialNotGuard` have the same
first word too. Likely membership in the crime faction you sit in as a guard, or something the engine sets from the
NPC record. The safe way round it: **copy a vanilla Starfield guard record** (`UC_NA_Guard_Patrol`) as the template,
as face_fit already copies a Starfield NPC, and change only face, name, outfit, voice, packages and crime faction.
Whatever makes it a guard is then kept. The first in-game test settles it (below).

### Proposed stages
1. **Guards stand in Whiterun.** New converter step `guard_convert` (or a mode of town_npcs / face_fit):
   - `S2S_CrimeFactionWhiterun`: copy `CrimeFactionUC`, CRVA from Skyrim's values (bounty scale to decide, below),
     relations (XNAM) mapped where the target faction is converted, else dropped.
   - The 9 leveled faces (`EncGuardImperialM01..M09`) fitted by face_fit like any NPC, in an S2S leveled list that
     replaces Skyrim's `LCharGuardImperial`.
   - One NPC per placed Skyrim base, copied from `UC_NA_Guard_Patrol`: factions = S2S crime faction + `GuardFaction`,
     CRIF = S2S crime faction, TPLT = the S2S leveled list (trait flags as the vanilla guard uses them), outfit from
     item_convert (`OutfitListGuardWhiterun`; sword and shield from the weapon pack), packages from make_schedule
     (posts are sandbox / hold-position, patrols are the open "patrol routes" item in RIVERWOOD-COMPLETE.md).
   - Civil war: place the Imperial set (Skyrim's starting state), leave the Sons set out.
2. **Crime works.** PRIS for the S2S crime faction: Skyrim's JAIL / WAIT markers and the evidence chest of
   `WhiterunDragonsreachBasement` (already in Whiterun's interior batch) through the converted references' FormIDs.
   In-game test: pickpocket or steal in sight of a converted guard -> bounty in the Starfield UI -> the guard
   force-greets with pay / jail / resist -> "go to jail" puts the player at the converted jail marker.
3. **Skyrim's guard voices.** `DialogueCrimeGuards`' lines are spoken in Starfield's security voices. Skyrim's DGCrime
   and `DialogueGuardsGeneral` lines (MaleGuard / MaleNordCommander / FemaleNord) go through the voice pipeline
   (docs/npc/voice-pipeline.md) as new responses on the same quest, conditioned on our voice types.
4. **Fighting.** Guards fight with Starfield's melee AI and the converted weapons until the combat plugin
   (docs/armor/combat-plugin-spec.md) gives them Skyrim's.

## Stage 1, built (2026-12-06)
Owner: "Yes, start stage 1". One command does it, after the faces and outfits it needs:
`powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1` (Starfield closed; then enable "S2S Guards"
in MO2 after S2S Face Test).
- town_npcs.py: a guard is a non-unique NPC in IsGuardFaction (its own factions or its template's) whose reference a
  new game shows (`shown_at_start`: the enable parent's initial state; verified, Whiterun: the Imperial set's markers
  CWGarrisonEnableMarkerImperialWhiterun(Exterior) start enabled, flags 0x400, the Sons set's disabled, 0xC00). Unique
  NPCs in IsGuardFaction (the Companions, Commander Caius) stay as themselves. Whiterun (verified on the owner's files):
  18 guards, the 16 Imperial posts and patrols, the jail guard and the Imperial field officer outside the city; their
  faces: the 9 of LCharGuardImperial plus the gate guards' and the officer's own (12 face_fit fits); their outfit
  GuardWhiterunOutfit needs 2 new items (the Whiterun shield and helmet; cuirass and boots are converted).
- guard_convert.py writes S2SGuards.esm: S2S_CrimeFactionWhiterun (and S2S_CrimeFactionImperial for the officer) and
  one S2SGuard_<post> per guard. Verified offline with stand-in faces: Mutagen reads every record, factions /
  crime faction / GuardKeyword / sword / outfit / voice resolve to the right plugins.
- make_schedule.py takes several --faces (faces.json, guards.json): verified offline, all 18 placed; patrols and posts
  keep their own Skyrim packages (Patrol, Travel to their post, Sleep), the rest a sandbox at their spot (their packages
  are the civil war's or point outside the converted area).
- Fixed on the way: skyrimnpc.TEMPLATE_AI_PACKAGES was 0x10 (that is AI Data); 0x20. With 0x10 every templated guard
  took its template's civil-war package. No NPC placed before is affected (77 checked).

Open in stage 1 (unresolved until the owner's run): whether the game treats our guards as guards (test: pickpocket or
steal in sight of one and watch for the bounty and the force-greet); patrol routes (Patrol Start is kept vanilla: no
linked patrol markers yet); the jail (stage 2: PRIS empty, so "go to jail" has nowhere to send the player).

### Owner's first run (2026-12-06)
Seen in game: a crime adds "650 BOUNTY ADDED TO WHITERUN" and the guard force-greets with pay / go quietly / resist;
paying works (credits removed). So **verified**: the game treats our guards as guards. Wrong, and why:
- **Blue Stormcloak cuirass, no yellow** (fixed): Skyrim's hold guard armour is the Stormcloak mesh with the hold's
  texture set swapped in by the addon (StormcloakCuirassWhiterunAA: MO2S 'StormCloak' -> StormCloakWhiteRun
  [000215A3], MO3S 'StormcloakF' -> [0002150E]; the helmet the same with StormCloakHelmWhiterun [000215DE]; verified).
  gear_fit ignored addon swaps; now skyrimarmor reads MO2S / MO3S, os_convert.worn_meshes carries them and gear_fit
  applies them (skyrimconvert.alt_texture_blocks / swap_textures, as for placed objects). Fits made without their swaps
  are refitted (item_convert, also with --reuse-staged): the two guard pieces and ClothesFarmClothesVariant02 / 04 and
  ClothesFineClothes02Variant, which also showed their base colours.
- **No helmets** (fixed): item_convert ran without --helmets. whiterun_npcs.ps1 now converts the guards' outfits
  once more with --helmets (ArmorGuardHelmetFullWhiterun through OutfitListHoldGuardHelmetsWhiterun). The shield has
  no skinned shape (Skyrim holds it on the forearm), so it gives no worn item: a weapon-side job.
- **UC lines** (fixed, offline): "UC Security! Stand down!" is INFO 00289242 in DialogueGenericGuards, selected by
  GetIsVoiceType VoicesDialogueGuards_UC; the voice copied from UC_NA_GuardMale01 (UCSecurityMale01) was the only tie.
  Guards now get GenericMaleEvenToned [00013AD2] / GenericFemaleEvenToned [00013ADD]: in
  VoicesDialogueArrestingGuards_ALL [000AA20A] with every faction-free arrest line recorded (supported, audio found per
  line). They lose Starfield's guard barks (hello, combat); Skyrim's own lines are stage 3. Freestar and Neon voices name
  their force too.
- **All in one spot** (open, supported): the 16 outdoor guards' editor positions sit within ~14 x 12 m by
  CWGarrisonEnableMarkerImperialWhiterun, north of Dragonsreach. The packages that should move them fail: patrols are
  DefaultPatrolLinkedRef copies but SkyrimWhiterun.esm has no linked refs (XLKR) at all and the PatrolIdleMarkers are
  placed as plain furniture without their chains; Skyrim's "Patrol Start" input is "Path Start" in Starfield; the patrol
  radius is written in Skyrim units (150, vanilla 2.0); gate / exterior posts point into Tamriel or
  WhiterunDragonsreachWorld (not converted); CWPatrolAndGuardWhileHoldContested and the SitTarget sleep have no
  template (fallback sandbox there); the A/B default DefaultStayAtEditorLocation holds the posts. Fix: patrol markers
  as Starfield's PatrolIdleMarker [00002CE2] with their XLKR chains, linked refs on the guards' ACHRs, the input alias
  and radius in make_schedule, nearest-Whiterun stand-ins for posts outside the converted area.
- **"Go quietly" loops back into dialogue** (open, supported): stage 2, PRIS is empty so the arrest has no prison.

### Posts, patrols and the jail (2026-12-06, owner: "Yes": merge, then patrols and the jail)
Built on branch claude/guard-patrols; verified offline on the owner's files (make_schedule + PluginSpike into a scratch
copy of whiterun_interiors), not yet in game.
- **Linked references** (scripts/npc/ref_links.py): Skyrim sends each guard from the holding spot to its post or round
  by the placed ACHR's keyword-less XLKR, and the markers chain on the same way (WhiterunGuardPatrolMarker1 > 5b > ... >
  back to 1, 21 markers). Starfield reads it the same way (verified, Starfield.esm: Patrol [00002CE0] Path Start
  defaults to Linked reference; Travel's Place to Travel to Near linked reference; 2069 of 2080 vanilla
  PatrolIdleMarker [00002CE2] links have no keyword, XLKR = keyword u32 + reference u32). make_schedule writes each
  actor's links and every marker on its chains (actors.json "links"); PluginSpike places them (LINKMARK: Starfield's
  PatrolIdleMarker for an idle marker, XMarkerHeading [00000034] for a post, XMarker; furniture on a chain, e.g. the
  Jarl's quarters' SoldierWallIdle, is the copy this build places, made persistent) with their links, and gives the
  ACHRs theirs. Whiterun: 102 markers, 138 links, 41 linked ACHRs. Keyworded links (CWLinkGuardContested1,
  DragonsreachPorchPatrol, the field officer's map / bed) are the civil war's and quests': left out.
- **Templates:** CWPatrolAndGuardContestedHold (Skyrim's hold guards' package outside the civil war: PathStart =
  linked reference, PointRadius 128) -> Starfield's Patrol; SitTarget (the guardhouse's bed and chair) -> Sit on the
  linked reference. Patrol Start -> Path Start; Patrol Radius / PointRadius in metres (150 units = 2.14 m; it was
  written as 150). A guard with no package left (the jail guards) patrols its linked reference. A post Skyrim gives as
  a single marker is a Patrol along one point, as in Skyrim (supported hypothesis: Starfield holds a patrol at its
  last point the way Skyrim does; check in game).
- **All copies:** Skyrim places most guards more than once (Dragonsreach: six posts and the Jarl's quarters round from
  one base). Every copy a new game shows, in the same cell, is placed with its own links (13 more: 30 guards in all);
  one whose link is outside the converted area while the first has one is left out (GuardWhiterunImperialExterior's
  post B and round B, by the stables).
- **Outside the walls:** a guard's post in Tamriel gets a stand-in where one comes in through the nearest load door
  (that door's destination's XTEL; within 4096 units): the gate guards and Exterior post A stand inside the main gate.
  Townsfolk keep their own stand-in (near home).
- **Force-greets left out:** a ForceGreet's Topic is not converted, so the copy kept its vanilla package's
  (RI06_Sean_SceneInterruptedForceGreetPKG), and, always on and first, held the gate guard at the holding spot. Only he
  had one.
- **The jail:** Starfield's PRIS entry is five references (verified, CrimeFactionUC: prison marker, ship landing
  marker, ship-cargo contraband, inventory contraband, companion wait marker; Mutagen FactionPrisons). Skyrim's
  CrimeFactionWhiterun has JAIL = a PrisonMarker door [00000004] by Dragonsreach whose XTEL leads to
  WhiterunPrisonMarker in WhiterunDragonsreachBasement; Starfield's PrisonMarkerNewAtlantis is the same base [00000004]
  placed in the prison itself (verified both). So PluginSpike places Starfield's PrisonMarker at WhiterunPrisonMarker's
  spot, an XMarkerHeading at WhiterunJailFollowerWaitMarker, and SkyrimWhiterun.esm overrides S2S_CrimeFactionWhiterun
  (S2SGuards.esm cannot master SkyrimWhiterun.esm, which masters it) with one PRIS entry: those two and the stolen-goods
  chest (STOL) for both contraband containers. No landing marker (Skyrim has none; unresolved what the engine does with
  an empty one). The Imperial faction's prisons are outside the converted area: none.
- **Townsfolk too:** Nazeem, Ysolda, Lars, Idolaf, Olfrid, Vignar, Brenuin, Amren, Belethor, Olfina, Mila, Adrianne and
  Braith walk their Skyrim routes now (their Patrol Start was kept vanilla before, the radius 150 m).
- In game: guards leave the holding spot for the gate, Dragonsreach's posts and the Jarl's quarters, the market, the
  barracks; the day / night patrols walk their rounds; "go quietly" puts the player in Dragonsreach's jail.

### Owner's second run (2026-12-06)
Seen in game (screenshots): the yellow Whiterun armour is right; no guard says anything; a helmet "came out wrong" (the
face shows through the full helmet's face guard); the guards walk from one spot to their posts after a new game ("in
skyrim they all already are usually at their spots"); posts not exactly Skyrim's ("on both sides of the gate or at
the entrance to dragonsreach"), two guards standing together in the middle of the inner gate. Fixed on branch
claude/guard-posts (verified offline: make_schedule + PluginSpike into a scratch copy of whiterun_interiors, the
plugin read back; not yet in game):
- **Start at the post** (make_schedule start_of): a non-unique guard is placed where its link leads (its post, its
  round's first marker, its guardhouse bed / chair, a gate stand-in), else where its first package goes, instead of
  Skyrim's holding spot (kept in actors.json as "editor"). Skyrim's guards are already there because the game moves
  unloaded actors to their package spot before the player arrives; ours load with Whiterun. Copies start at their own
  posts, also in another cell (PluginSpike: Dragonsreach's six start in the hall and the Jarl's quarters). A day and a
  night guard of one post start 0.9 m apart. Unique NPCs in IsGuardFaction (the Companions, Caius) are unchanged.
- **Gate guards on both sides** (ref_links.mirrored): Skyrim's two gate guards stand outside the gate, one north
  (SoldierWallIdle 000F50D5) and one south (WhiterunGateGuard2Marker), 280 units either side (verified, Skyrim.esm).
  Both used to get the one arrival spot inside the gate. Now each post keeps its distance out from the gate and its
  side, mirrored through the door (WhiterunWorld shares Tamriel's coordinates, so this is the inner face of the same
  wall), turned the same way relative to the gate: they stand 8 m apart inside, facing into town (both spots on
  Skyrim's navmesh, checked). Posts farther than 1024 units from a door get no stand-in: GuardWhiterunImperialExterior
  (post A by the stables, 2800 units out; his rounds farther) is no longer placed, as he is not in the town in Skyrim.
- **Dragonsreach** (verified, Skyrim.esm): the hall and Jarl's quarters posts are GuardWhiterunImperialDragonsreach's
  six copies (now starting there). The "porch" guards patrol the Great Porch behind Dragonsreach
  (WhiterunDragonsreachWorld, not converted) through a keyworded link, DragonsreachPorchPatrol; the lower round ends at
  WhiterunGuardPostMarker1 below Dragonsreach's stairs (also the night post). Keyworded links a converted package
  reads are now kept (PluginSpike makes the keyword S2S_DragonsreachPorchPatrol), and a chain that starts outside the
  area starts where it comes in: the lower porch guard stands at PostMarker1 by day. The upper porch guard's round is
  all on the porch: he sandboxes in the barracks (his next package). Their package's condition, GetDisabled
  MQDisableClutter == 0, is now read from the marker's start state (enabled; supported hypothesis that a settled game
  has it enabled too); the same rule gives Heimskr his evening "go home" package (CWHeimskrNewHome starts disabled),
  which Skyrim runs from the start.
- Not changed: nobody stands right at Dragonsreach's front doors in Skyrim's data either (no post there; the nearest is
  PostMarker1, 1100 units down the stairs).
- **Voices**: stage 3 below (greetings); combat barks and Skyrim's arrest lines are still Starfield's.
- **Helmet** (open): head gear has never had a fitting step of its own (decisions.md 2026-11-08: helmets "a separate
  step, worn the way Starfield's hats are"); --helmets fits it like body armour, so the full helmet's face guard sits
  on Skyrim's head shape and Starfield's face shows through it.

## Stage 3, built: Skyrim's greetings (2026-12-07, owner: "none of them have voicelines")
- **Why the voice pipeline found none** (verified, Skyrim.esm): guards' greetings are chosen by GetInFaction
  GuardDialogueFaction, not by GetIsID or voice type ("I used to be an adventurer like you..." is INFO 00020954, that
  condition only), so skyrim_voice.py's own pick, made for the townsfolk, takes none of them.
- **scripts/npc/guard_voice.py** picks the HELO lines of DialogueGuardsGeneral, DialogueWhiterun and
  DialogueGuardsHBlocker that a placed Whiterun guard (GuardWhiterunImperialPatrolDay1 with its template's factions)
  says at the start of a game (skyrimdialog.verdict, as for the townsfolk). Where the guard stands is now a rule
  (World.place): GetInCurrentLoc is true in WhiterunLocation and its parents and false elsewhere, so Dawnstar's and
  Windhelm's lines are out; a place inside the town (Dragonsreach), time of day, and the rest of what stays undecided
  are left out until they are Starfield conditions. Only GetRandomPercent is kept. Result per voice (MaleGuard,
  MaleNordCommander; the same 24 INFOs, all with audio): 11 of DialogueWhiterun (the shops, the Bannered Mare,
  Breezehome's tip is General's, "Cause trouble in Whiterun..."), 11 of DialogueGuardsGeneral (the arrow in the knee,
  the sweetroll, "No lollygaggin'."), 2 of DialogueGuardsHBlocker. Left out, e.g.: 6 GetCurrentTime lines, 8
  GetInCurrentLoc ones elsewhere, quest-stage and civil-war lines (verdict).
  skyrim_voice.py --info converts exactly those (ffmpeg, Wwise, lips) into C:\Modding\work\voice_guards.
- **guard_convert.py --voice-lines** writes them into S2SGuards.esm: quest S2S_SkyrimGuardGreetings, topic
  S2S_SkyrimGuardGreetings_Hellos (HELO, as npc_voice's), one INFO per line and Skyrim voice, its condition GetIsID
  of every guard with that Skyrim voice, OR'd (each face's own Skyrim voice: M01-M04 MaleNordCommander, M05-M09 and
  the gate guards MaleGuard). The audio is copied to `Sound\Voice\S2SGuards.esm\<Starfield voice>\<id>.wem` /
  `.ffxanim`. The guards keep Starfield's GenericMaleEvenToned for the arrest lines, so the folder is that voice's.
  Verified offline (the owner's inputs into a scratch folder, read back): 48 INFOs, 9 + 8 GetIsID OR chains, 96 files.
  The Legate (MaleCommander) gets none.
- **Supported hypothesis, not yet in game:** Starfield finds a plugin's voice files under its own plugin folder for a
  vanilla voice type (the townsfolk's lines use S2S voice types of their own). If the guards stay silent, that is the
  first thing to check.
- tools/owner/whiterun_npcs.ps1 runs guard_voice.py before guard_convert (converted lines reused).

### Decisions for the owner
- Bounty amounts: Skyrim's numbers (steal a 10-gold item = 5 bounty) or scaled to Starfield's credits (x15)?
  Stage 1 uses Skyrim's (guard_convert --bounty starfield keeps CrimeFactionUC's).
- Stage 2 before stage 3, i.e. crime with Starfield's security voices first?

## Guards outside the city (2026-12-07, owner: "theyre contained to whiterun, i know theres other ones by tht exterior gate, riverwood, etc.")

**Where Skyrim keeps them** (verified, Skyrim.esm, probes over Tamriel's placed references): Tamriel is the outdoor
world and WhiterunWorld the walled city, with the same coordinates. Whiterun Hold's guards outside the walls are
placed in Tamriel inside WhiterunHoldLocation: the stables' Exterior guards, the farms' (GuardWhiterunImperialTemplate),
Riverwood's three, Rorikstead's, the Western Watchtower's day and night guards, Pelagia farm's HoldGeneric guard and
Whitewatch Tower's (CityGeneric). The two gate guards are the exception: Skyrim stores them in WhiterunWorld, by the
gate, and sends them to posts in Tamriel (GuardWhiterunImperialGate: a sit on SoldierWallIdle 0F50D5; Gate2: a travel
to WhiterunGateGuard2Marker 0D8F0A). The civil war's camps (MilitaryCamp* locations) are left out, and so is any base
that also has a camp copy (Legate Quentin Cipius).

**What the converter does now:**
- `town_npcs.py --outside-guards Tamriel [--hold WhiterunHoldLocation]` adds those guards (rows with `world`). plan's
  `actors` (the city's build) leaves them out; `outside_actors` lists the town's guards and the outside ones for the
  outdoor build.
- `make_schedule.py --posts-elsewhere <world>`: a guard whose post (post_of: where the first package that runs at the
  start of a game goes, else its plain link) is in a world another build places is left to that build. The city's
  build (`--posts-elsewhere Tamriel`) leaves out the two gate guards: before, they got a stand-in inside the gate. The
  Riverwood build, which writes the Tamriel exterior into FO4Port.esm (`--posts-elsewhere WhiterunWorld`), places them
  at their posts outside the gate. A furniture post there becomes a Travel to the furniture's spot (SoldierWallIdle is
  not placed by that build). A guard only in WhiterunWorld whose post is in the city is not placed outdoors.
- Enable parents are followed recursively (ref_links.shown_at_start). Whitewatch Tower's Stormcloak set hangs on
  dunTundraWatchtowerPOISonsEnableMarker, whose parent CWGarrisonEnableMarkerImperialCampWhiterun starts disabled. One
  level counted them as shown.
- `guard_convert.py` keeps last run's FormIDs and faces (guards.json in --out) when guards are added. Taking faces in
  turn again would have given every city guard a new one. New guards take the least-used face of their list.
  Riverwood's GuardRiverwoodImperial02 has a face of its own: face_fit fits it as for any NPC, then guard_convert
  makes it a guard.
- Greetings per guard (`guard_voice.py --guards-from town_npcs.json`): the town tips ("Need a blade? ... Adrianne")
  need GetInFaction GuardFactionWhiterun. The farms', watchtowers' and Whitewatch's guards have it (24 lines);
  Riverwood's (12) and Rorikstead's (13) do not. Their template flags (0xFDB) lack Use Factions (0x4), so their own
  factions count, not the template's. Before, guard_speaker merged both.
- `whiterun_npcs.ps1` runs it all: step 4a passes `-GuardFaces`, `-PostsElsewhere WhiterunWorld` and the
  outside_actors to riverwood_doors.ps1; whiterun_interiors.ps1 gets `-PostsElsewhere Tamriel` with -GuardFaces.

**Two fixes found on the way:**
- Both gate guards have faces of their own, so faces.json lists them too. `load_faces` let the first file win, which
  placed them as their face-test NPCs (S2SFaceTest 0600086C / 0600086D): no guard faction, crime faction or
  greetings. A file naming its own plugin (guards.json) now wins.
- town_npcs.py crashed on main since `IC.skyrim_outfits` returns three values (head-gear change); fixed.

**Load order:** FO4Port.esm now has S2SGuards.esm (and S2SWeapons.esm) as masters. In MO2 both must load above
FO4Port.esm. whiterun_npcs.ps1 checks every profile's loadorder.txt and names the ones to drag.

**Verified offline** (owner's inputs into a scratch folder, plugin read back): 25 guards outdoors in FO4Port.esm, all
on S2SGuards records. The gate guards are at Skyrim (19129, -7151) and (19150, -7709), outside the gate. The 14
townsfolk are unchanged; the city's actors.json is unchanged apart from the two gate guards. guard_convert over the
owner's guards.json changes no existing FormID or face. 49 greeting INFOs.

**Unresolved / not done:** the outdoor navmesh covers only Riverwood's area (radius 2), so the farm, watchtower,
stables and gate guards stand at their posts and do not walk their rounds yet. Not tested in game.
