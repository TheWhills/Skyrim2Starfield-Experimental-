# Skyrim's dragon in Starfield: status and plan (Claude, 2026-12-20)

One page to start from. Detail and evidence: [dragon-expected-behaviour.md](dragon-expected-behaviour.md) (the
running log, runs 1 - 73) and [dragon-flight.md](dragon-flight.md) (the engine). Labels as docs/ai/research-log.md:
verified, supported, unresolved.

## The goal

The converter turns Skyrim's dragon, and every other Skyrim creature, into a Starfield creature that behaves the way
it did in Skyrim. Skyrim's dragon is not scripted. It is **engine flight-AI code plus data**: race, combat style,
attacks (bite, breath shout), the behaviour graph and its clips. Starfield.exe still has that engine code: 37 of
Skyrim's 41 flight classes are there under the same names (verified), but Starfield ships no creature that uses it.
So the conversion is **Skyrim's data into the records that code reads**, plus native fixes only where Starfield's copy
of the code has a gap.

## Where we are, against Skyrim's measured dragon

Skyrim's own dragon, logged in Skyrim for 9 minutes (run 9, 2026-12-18, verified):

| | Skyrim (measured) | Ours (last good runs: 66 - 73) |
|---|---|---|
| Flight animation (flap, glide, feather) | - | **works**, Skyrim's graph converted (S2SBehavior runs its speed expressions) |
| Take-off | vertical, climbs away | **works**: 30 m in 4 s (run 67) |
| Landing | 15 landings, touches down 7 - 9 m from the player | **partly**: lands, but 4.8 m away; some landing paths stall in the air (run 66) |
| On the ground | 10 - 18 s: breath, 1 - 4 bites (every ~3.8 s), then take-off | **partly**: 10 - 15 s, one breath, no bites, no walking, then take-off |
| Hover | ~10 s, 21.1 m out, 8 - 21 m up, breathes once | **patched**: seen a few times, only with S2SFlight's hover-ring patch |
| Breath | the AI chooses it (19 in 9 min: 9 hovering, 10 on the ground) | **forced**: S2SBehavior fires it; the AI never chooses it |
| Cruise | median 30 m/s, 18 - 75 m out, 11 - 53 m up | **wrong**: 10 m/s until run 72 (22.9 m/s now); dives to the player's feet; often flies 200 m+ off and loses combat |
| Bites in flight | never | none (the race has no melee attacks) |

Roughly 3 of 7 behaviours right; the AI's own choices (when to hover, breathe, land, bite) are not Skyrim's yet.

## The open question (run 73)

Giving the dragon Skyrim's attack distances (converter rule, 2026-12-20: its own breath projectile at 28.6 m AI range,
its unarmed weapon at Skyrim's 3.66 m reach) **seems to stop the flight AI**: ~107 s of free-flying combat in each
of runs 72 and 73 without one flight-tree step, against 1 s in run 71 (supported, not verified: the dragon was also
stuck in a mountain for 39 - 85 s in both runs, and the owner had to move it by console in run 73). The speeds and flight radius are ruled out (run 73, variant A). Unresolved:
which of the two weapons does it, and why. Supported guess: a ranged item that counts in flight (28.6 + 5.34 m > the
24 m flight minimum) sends Starfield's combat tree to another branch. This matters: Skyrim's AI gets every flight
distance (hover ring, dive point, walk, landing) from these attacks, so they have to work.

## What went wrong in the method (and the fix)

- **A stale test plugin masked five days of work.** S2SProbe.esm (built 12-15) overrode the dragon's race and NPC
  with that day's copies, so the race speeds, flight radius and weapons the converter wrote never reached the game,
  and the Flies flag came from the probe, not the converter. Fixed: the converter sets Flies; `actor_probe.py --check`
  plus auto_test.ps1 refuse a stale probe (a deliberate variant needs `-AllowProbeOverride`).
- **Symptom patches instead of conversion.** Some native fixes make one thing look right without converting Skyrim's
  behaviour (list below). They stay until the data does the job, then go.
- **Too many one-question game runs.** 73 runs at ~6 minutes each, plus dozens of diagnostic builds; many narrowed a
  question by one step.

## Native code: what it is for

| piece | what it does | kind |
|---|---|---|
| S2SFlight patches 1, 2 | give Starfield's empty Flying controller state a step; keep flyers off minimal update | engine gap (no vanilla flyer uses it) - keep |
| S2SFlight patches 5, 6, 7 | let a finished hover / landing path start its hover / landing; landing arrival speed | engine gap - keep |
| S2SFlight patch 3 | foot-IK height hold off for flyers | backup for the converter's "Disable Foot IK" flag; the landed-flyer case is a workaround |
| S2SFlight patch 4 (hover ring) | hover 21 m out when the AI has no attack range | **symptom patch** - remove once the attacks give the range |
| S2SFlight Ground Attack wait | skips the Ground Attack step's update for 1 s after its landing request is released | **symptom patch** - recheck |
| S2SBehavior expressions | runs what Skyrim's graph computed (speed model, Flap / Feather / Glide) | conversion - keep |
| S2SBehavior breath | fires the flame on Skyrim's measured timing | **symptom patch** - remove once the AI chooses the breath |
| S2SFlightEvents v5, S2SFrameRate, S2SCrashLog, S2SProbe | test logging only | tools |

## Plan

1. **Answer run 73 offline.** One Ghidra trace: what the combat tree does with a flying actor whose combat inventory
   holds a ranged item that counts in flight, and with a long unarmed reach; where the flight tree is chosen. Then one
   confirming game run (variant B is staged if the trace can't separate the two weapons).
2. **Fix it as a data rule** where possible (weapon, combat style, race), so the AI picks the breath itself and takes
   its distances from it. Then remove the hover-ring patch and the forced breath, one at a time, each with one run.
3. **Ground fight:** melee attack data on the race so it bites on the ground only (Skyrim: 6.5 - 9 m), and walks.
4. **Landing distance** (body radius, 4.8 vs 7 - 9 m), cruise height and range, flying off.
5. Later: body pitch in climbs / dives, brief backward moves, flame visuals.

Working rules: judge every run against the table above; no new diagnostic without a question written down first;
engine questions are answered offline, game runs confirm; every fix becomes a converter rule for every creature.

## State right now

- Branch `claude/creature-profiles` (worktree %USERPROFILE%\s2s-creature-profiles), not pushed, not merged into main.
- Installed (MO2, Default profile), rolled back 2026-12-20 to run 71's setup: S2SCreatures.esm = creatures_auto53
  with the 12-15 S2SProbe.esm over it (vanilla weapons, so the flight AI runs: lands, takes off), S2SBehavior,
  S2SFlight v7, S2SFlightEvents v5, S2SFrameRate v3, S2SCrashLog, Console Command Runner. auto_test.ps1 needs
  -AllowProbeOverride with this probe. S2SFlightDiag is out.
- Converter: the Skyrim-range attacks are `--skyrim-attacks`, off by default, until a flyer can finish the weapon draw
  in the air (the trace: Starfield's combat movement waits for the draw before any flight step).
- Built, not installed: creatures_auto55 (the converter now: own speeds and radius, vanilla weapons; untested);
  probe variant B (C:\Modding\work\s2s\S2S Probe variant B).

## Commands

```
python -I scripts/npc/creature_build.py --skyrim-data "C:/Games/Steam/steamapps/common/Skyrim Special Edition/Data" --starfield-data "D:/SteamLibrary/steamapps/common/Starfield/Data" --calumi "%USERPROFILE%/Modding/sf_animation_io/sf_animation_io-master/CALUMI.Animation.dll" --out "C:/Modding/work/s2s/creatures_autoNN" --own-race --reuse "C:/Modding/work/s2s/creatures_auto8" --creature dragon --profiles "C:/Modding/work/s2s/creature_profiles11"
python -I scripts/game/actor_probe.py --plugin <S2SCreatures.esm> --npc S2S_Dragon --starfield "D:/SteamLibrary/steamapps/common/Starfield" --work <scratch> --out <folder>
python -I scripts/game/actor_probe.py --check <installed S2SProbe.esm> --plugin <installed S2SCreatures.esm>
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\game\auto_test.ps1 -Tag <tag> -Coc SKY_TamrielRiverwoodSpawn -Secs 240
```

Test logs: C:\Modding\work\s2s\tests\<date_time_tag>\ (summary.txt, probe.txt, S2SFlightEvents.log,
S2SBehavior.log). Ask the owner before every install and game run.
