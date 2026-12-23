# Headless Starfield test instance (Windows)

An isolated Starfield that a script launches, checks and stops on its own: no window on the owner's screen, no
sound, no input, nothing written to the real install, the MO2 setup, the player's INIs, saves or logs. It sits next
to `scripts/game` (which drives the owner's own foreground game by keystrokes and OCR) as the route to unattended,
parallel, crash-captured test runs.

Ported from **tes4skyrim** (bryantmh, MIT), where the same design runs Skyrim SE in automated quest runs:
`tools/live/hidden_launch.py`, `tools/live/crash_capture.py`, `tools/live/test_instance.py`,
`game_bridge/sandbox/sandbox.cpp`. Its design notes: `docs/commentary/headless_testing.md` in that repo.

| File | Does |
|---|---|
| `test_instance.py` | `build` the instance from hard links + sandbox profile; `launch`, `smoke`, `shot`, `status`, `stop` |
| `hidden_launch.py` | create the game suspended on its own desktop, inject DLLs (sfse_loader's stub, ordinal 1 = StartSFSE), resume; PrintWindow screenshots |
| `sandbox/sandbox.cpp` | `S2SSandbox.dll`, injected before SFSE: redirects Documents and LocalAppData (shell32 export table + already-bound import slots) to the instance's `_profile`, and mutes the process's audio session |
| `crash_capture.py` | cdb attach that catches fast-fail aborts too, full minidump, offline `--analyze`, `--snapshot` for hangs, `--watch` a test folder |

## Use

Once: build the sandbox (Visual Studio with the C++ workload) and install the Windows SDK's Debugging Tools
(for `cdb.exe`), then prove the crash capture without the game:

```powershell
scripts\harness\sandbox\build.bat
python -I scripts\harness\crash_capture.py --selftest
```

Then (Starfield may stay open; the instance is a separate copy):

```powershell
python -I scripts\harness\test_instance.py build --starfield $sf
python -I scripts\harness\test_instance.py smoke --crash
```

`build` puts the instance at `<Starfield's drive>\S2S Test` (hard links need the same drive; `--instance-dir` to
move it) and links: `Starfield.exe`, the game-root DLLs except proxy loaders (dxgi, winhttp, version, ...),
`Starfield.ccc`, the official masters (Starfield, Constellation, OldMars, BlueprintShips, ShatteredSpace, SFBGS*)
and their `.ba2`, the SFSE runtime DLL and the Address Library bins. No other SFSE plugin and no mod, unless named:
`--mod "$armor"` links an MO2 mod folder into the instance's Data (copied when the mod is on another drive) and
enables its plugins. `--ini StarfieldCustom.ini:General:iFPSClamp=6` adds any sandbox INI setting.
**Re-run `build` after every conversion run**: a script that writes a new file leaves the instance's link on the
old one.

`smoke` exits 0 only when every check passes and writes `out\harness\smoke.json` + `smoke.png`:

| Check | Means |
|---|---|
| `window` | the game made a window on the hidden desktop within `--timeout` |
| `alive_after_settle` | still running after `--settle` seconds |
| `screenshot_not_black` | PrintWindow returned an image with mean brightness >= 3 (`smoke.json` has the value) |
| `sandbox_redirected` | `S2SSandbox.log`: all 3 shell32 exports repointed |
| `sfse_log_in_sandbox` | SFSE wrote its log into the sandbox profile, so SFSE ran and was redirected |
| `player_profile_untouched` | the owner's own StarfieldCustom/Prefs.ini, sfse.txt and Plugins.txt kept size and time |

## What is verified

- **Verified (offline, this repo's tests):** the remote stub equals `sfse_loader/Inject.cpp`'s `kCode` and the
  block layout equals `InjectDLLThreadData` (ianpatt/sfse source); `StartSFSE` is ordinal 1 (`sfse/sfse.def`);
  sfse_loader sets `SteamGameId`/`SteamAppID` to 1716740 (`sfse_loader/main.cpp`), as `launch` does.
- **Verified in game (owner's first smoke, 2026-11-12, SFSE 0.2.21 / sfse_1_16_244):** the hidden-desktop launch
  with the sandbox then SFSE injected; window after 4.1 s at 640x360 (`iSize W/H` honoured); still running after
  30 s on the hidden desktop; sandbox log "export table: 3 of 3"; SFSE logged into the sandbox with no problem
  lines; the owner's StarfieldCustom/Prefs.ini, sfse.txt and Plugins.txt unchanged.
- **Open:** the PrintWindow screenshot was all black. Either PrintWindow cannot read Starfield's D3D12 swap chain,
  or the game does not present on a hidden desktop. `smoke --visible` (same run on the owner's desktop) tells them
  apart. Fallback either way: capture inside the game from the bridge plugin (swap-chain Present hook).
- **Unverified:** `sIntroSequence`, `bAlwaysActive`, the audio mute, cdb capture on Starfield.

### 2026-12-21: speed check, two `smoke --visible` runs (owner: "Yes")

Test mod `C:\Modding\work\s2s\harness\S2S Harness Clock` (outside Git): Console Command Runner with
`S2S_Harness.toml` (DataLoaded: `coc QASmoke`; loading screen closed: `tgm`), S2SClock.dll
(`native/combat/sfse/clock`, `xmake build S2SClock`: fps, GameHour, TimeScale and the game's speed against real
time, one line per second, in `SFSE\Logs\S2SClock.log`) and the Address Library bin.

- **Verified: the instance needs the Address Library.** The first run stopped at SFSE's dialog "DLL plugins you have
  installed require a new version of the Address Library": the owner's versionlib bins live in an MO2 mod, not in
  the game's Data, so `build` links none. Adding `versionlib-1-16-244-0.bin` to the test mod fixed it.
- **Verified: `screenshot_not_black` passed on that dialog** (415x166, brightness 196): the window search took the
  dialog for the game. The check has to require the game's own window (class / size).
- **Verified: S2SClock runs in the instance.** Main menu after 47 s, about 815 fps, GameHour constant at 8.0 (no
  game time passes in menus); TimeScale read 20, then 15 once `coc` began.
- **Verified: `coc QASmoke` from the main menu crashed the instance** 17 s later: access violation reading 0 at
  Starfield.exe+1a3934f (`D:\S2S Test\Starfield_12-22-00-11.dmp`). Why is **unresolved**: QASmoke itself, the
  sandbox profile (no saves, no character), or the runner's timing. The same runner's `coc` into Riverwood works in
  the owner's own game (scripts/game/auto_test.ps1). So the screenshot and the speed questions are both still open.

### 2026-12-21, later: `coc` fixed; hidden screenshot and 40x speed (owner: "Yes" to two more runs)

- A third visible run, `coc CityNewAtlantisLodgeInt` (Starfield.esm has no QASmoke), crashed at the same
  Starfield.exe+1a3934f. **Cause (verified by the fix):** `build` linked no Starfield.ini, the engine's base INI
  (archive lists among it). `vanilla_files` now links it; the next run loaded the Lodge without a crash.
- **Verified: the hidden desktop renders and PrintWindow captures it.** Hidden run, 640x360: the screenshot shows the
  Lodge hall with the HUD (mean brightness 45.8). The black screenshot of 2026-11-12 was taken at the main menu.
- **Verified: game time runs 40x real speed** with `--ini StarfieldCustom.ini:General:iFPSClamp=6`: S2SClock read
  about 2,160 fps and GameHour advancing 0.167 h per real second at TimeScale 15 (8.00 -> 18.76 in 65 s), 39.0-40.2x
  every second, the speed following the frame rate (2,107 fps -> 39.0x). So each frame advances a fixed step of
  about 1/54 s, not the 1/6 s Skyrim's iFPSClamp=6 gives. That the step comes from iFPSClamp is a **supported
  hypothesis**: no hidden run without it has been measured yet (at the main menu, without time passing, the instance
  drew 800 fps). Window after 5.2 s; the Lodge loaded 9 s after the main menu.

### 2026-12-21: speed calibration (owner: "Yes"), four hidden runs in the Lodge, 45 s each

| `iFPSClamp` | fps (median) | game speed (median) | step per frame |
|---|---|---|---|
| (none) | 2,114 | 0.96x | (real time) |
| 60 | 2,159 | 4.0x | 1/539 s |
| 30 | 2,038 | 7.6x | 1/270 s |
| 15 | 2,050 | 15.2x | 1/135 s |
| 6 | 2,160 | 40.0x | 1/54 s |

**Verified:** Starfield honours `iFPSClamp=N` as a fixed step of **1/(9N) s per frame** (Skyrim's is 1/N), so the
speed is fps / (9N) and follows the frame rate: the same N runs slower in a heavier scene. All five runs: no crash,
screenshot not black. Without the setting the game runs at real speed (0.96x: S2SClock reads correctly).
To aim for a speed S at a frame rate F: N = F / (9 S).

### S2SBridge: console commands over a named pipe (works in game, 2026-12-22)

`native/combat/sfse/bridge` (`xmake build S2SBridge`) serves `\\.\pipe\s2s_bridge` (the instance sets its own name,
`bridge.instance_pipe(root)`, through S2S_BRIDGE_PIPE). Requests: `ping`, `console <command>`; each reply ends with
`<<end>>`. Commands run on the main thread through the game's console executor, called as Console Command Runner
v1.11 calls it (read from its DLL: `CCRUtility::ConsoleExecute` passes `*REL::ID(938528)` and the text to
`REL::ID(113576)`); output comes from a sink on ConsoleLog's add-line event, whose text field the plugin finds at
run time (layout not in CommonLibSF; **unverified** until the first run logs "console text found at event offset").
Client: `scripts/harness/bridge.py` (`Bridge(pipe).console(...)`, `.getpos()`), and
`test_instance.py console "<command>" ...` for a running instance. Synthetic tests: tests/test_harness_bridge.py.

In game 2026-12-22: commands run; the reply holds the command's echo, not a value it prints (`getpos` gives no number).
So v2 adds `nodes <FormID>`: the reference's scene nodes with world position (metres) and rotation; that is what the
cases measure.

### Cases: play and measure (game_case.py, 2026-12-22)

A case file (`cases/*.case`) lists what the player does and what must move; the steps are in game_case.py's docstring.
The copy is its own, `<drive>:\S2S Test Quests`. `--plugin` takes a path too, so a build is tested before it is installed;
a town's build goes in with `--fresh <Work>\convert\<Plugin>.esm --records-only <Plugin>.esm` after its archives are packed
(`python scripts\deploy_starfield.py pack --staging <Work>\convert --starfield $sf --plugin <Plugin>.esm`: installs nothing).
animated objects need SAM and S2SAnimTags as `--sfse`.

```powershell
$M = "$env:LOCALAPPDATA\ModOrganizer\Starfield\mods"; $H = "C:\Modding\work\s2s\harness\S2S Harness Clock\SFSE\Plugins"
python scripts\harness\game_case.py build --starfield $sf --mods $M --plugin C:\Modding\work\s2s\quests\out\SkyrimQuests.esm --records-only S2SFaceTest.esm --records-only S2SGuards.esm --instance-dir "D:\S2S Test Quests" --sfse "$H\versionlib-1-16-244-0.bin" --sfse "$H\S2SClock.dll" --sfse "C:\Modding\work\s2s\harness\S2S Harness Bridge\SFSE\Plugins\S2SBridge.dll" --sfse "$M\SAM - Starfield Animation Merger\SFSE\Plugins\SfAnimIndexLoader.dll" --sfse "$M\S2S Creatures\SFSE\Plugins\S2SAnimTags.dll"
python scripts\harness\game_case.py run --case scripts\harness\cases\bleak_falls.case --instance-dir "D:\S2S Test Quests"
```

- **Steam must be running** (checked first): with Steam closed the hidden game starts it on the hidden desktop, where it
  fails and puts an error box (0xc0000142) on the user's screen.
- **Never next to another Starfield:** it refuses to start, and closes its own copy when one is started during a run.
- `--keep` leaves the game open; `run --attach` plays another case in it, saving the start.
- **A quest's case is written, not typed** (quest_case.py, 2026-12-22): every way to every ending that the offline player
  finds, each from one save made before the first word. Lines that do the same take turns, so each is said.
```powershell
python scripts\harness\quest_case.py --plugin C:\Modding\work\s2s\quests\out\SkyrimQuests.esm --source C:\Modding\work\s2s\quests\src --quest FreeformRiverwood01 --cell SKY_TamrielRiverwoodSpawn --out scripts\harness\cases\lovely_letter.case
```
- **Talking (bridge v3):** `answers` lists what the dialogue menu offers, `answer <n>` clicks it (the list's own
  onEntryPress), `skip` goes to the next line. The menu ignores clicks for a moment after it opens: click until the list
  is gone. `stage <quest>` reads the current stage and whether it runs, `stage <quest> <n>` whether that stage was reached.
  The current stage is the highest one: a lower stage set later never shows there, so cases ask `reached`.
- `menu <name>` says whether that menu is open (`BarterMenu`: the trade window); 2026-12-23.
- **The clock:** `set gamehour to 12` and `set timescale to 1` on the console change nothing in the hidden copy (hour 8.1
  after both; the letter quest's case has such a line, without effect). A script's SetValue on the globals does: TimeScale
  (0000003A) 1500 passes 15 hours in 36 s, then back to 1; people change their packages on the way (2026-12-23).
- **Saves** go to the copy's own profile. The game writes none while somebody talks. `resetquest` + `startquest` do not
  bring a quest's first lines back; a save does, in about 2 s.
- Next: claude/headless-test-instance has a bridge (its own v2, 393c4300) whose console replies hold the printed values
  (`getitemcount`); merged in here, cases could check what a quest gives (the letter quest's 25 credits).
- **Many quests at once** (quest_check.py, 2026-12-22; docs/quests/README.md): every quest started from one save, all its
  stages set, the log read. `--failed` does those that failed again. Learned on the way:
  - `startquest` does not bring back a quest that ended; a save does.
  - Whether a save was loaded shows only by something that was different before: an empty marker quest of the test build.
  - Loading a save writes the binding errors of all quests again: such a line counts for the quest it names.
  - "Cannot call X() on a None object" does not name the script; the stack under it does.
  - Loading a save dozens of times crashes the game now and then (4 times in 396 quests, after 14 to 58 loads;
    another time 108 loads went well): a quest
    gets a second try in a new game before it is blamed.
- Bleak Falls: 105 s for 10 checks at normal speed, of which about 60 s start and load. Not tried yet at higher speed.

## Next (not in this change)

1. `smoke --visible`: whether the black screenshot is the capture or the hidden desktop.
2. **Speed:** whether Starfield honours `iFPSClamp` (tes4skyrim's speed-up on Skyrim: each frame advances a fixed
   1/N s; N=6 ran ~11x). Try `build --ini StarfieldCustom.ini:General:iFPSClamp=6` and compare game time.
3. **Bridge:** an SFSE plugin (CommonLibSF, as `native/combat`) with a named pipe that runs console commands on the
   main thread and returns their output, replacing the OCR route for `coc`, `player.setpos`, `getpos`, saves.
   Its addresses come from Ghidra on the current `Starfield.exe`, via the Address Library.
