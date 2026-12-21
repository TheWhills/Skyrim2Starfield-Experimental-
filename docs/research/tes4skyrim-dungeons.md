# tes4skyrim, third read: what helps a Skyrim dungeon (Bleak Falls Barrow, 2026-12-14)

Owner (2026-12-14): "can we do a more thorough check in tes4skyrim, beyond what we've recorded to see if they have
specifics that will help us". Read from `C:\Modding\reference\tes4skyrim` at commit `4015fe0`, read only, nothing of it
run. Follows [tes4skyrim.md](tes4skyrim.md) (2026-11-17) and tes4skyrim-comparison.md (2026-12-08); only what is new is
here. Their target engine is our source, so their vanilla-Skyrim censuses describe the files we convert.

Labels: **verified** = checked here on Skyrim.esm / its NIFs / Starfield.esm / Starfield's .psc sources; **theirs** =
their measurement or claim, not repeated by us; **unresolved** = needs a test. Nothing here was tested in Starfield.
Paths without a folder are under their `docs/commentary/`.

## What Bleak Falls holds (verified, Skyrim.esm cells 000371DE and 000371DD)
- 3,802 references, 52 placed actors: 24 draugr (5 of all actors are initially disabled, all draugr), 15 skeevers, 3
  bandits, Arvel, a frost troll (enable parent 00108A5C), one frostbite spider, 7 corpses. 22 actors carry masterAmbushScript.
- 120 references with a trigger primitive (XPRM), 28 with activate parents (XAPR), 70 with linked references, 6 with
  an enable parent, 5 locked; none is open by default (ONAM 0). 27 are in a lighting room (XLRM), 43 carry XRMR.
- Every moving object but the doors and dart ports has a behaviour graph (BSBehaviorGraphExtraData): portcullises,
  lever, pull bar, pull chains, pillars, the claw door's wheels / keyhole / base, sarcophagus lids, blades, oil lamps,
  oil pools, the pressure plate, the wall trap, webs, dust drops. None has a Havok constraint. The doors are NIF
  sequences. One .hkx graph -> .agx path therefore covers most of them.
- Collision layers: gates, pillars, wheels and lids 2 (animstatic); swinging blades and the wall trap 14 (trap);
  webs and oil lamps 20; the plate, wall trap, dust and web triggers are phantoms on layer 12 inside the model.

## Gaps in our converter this shows
| # | Skyrim | Ours (verified by search of src, scripts, dotnet) | Next |
|---|---|---|---|
| 1 | Obstacle flag (base record flags 0x02000000) keeps actors from walking into a closed gate; theirs: one walked in and stayed (tes5_import_navmesh.md:4573-4655). Here: NorPortcullis, NorPortcullisLarge01, FXspiderWebKitDestructible, RuinsPot03 | **done 2026-12-14** (interiors): skyrimrefs.obstacle_bases -> the converted base's flag | Mutagen names the bit "Obstacle" in both games (verified); Starfield.esm sets it on 88 of 1,771 MSTT, 5 of 1,463 ACTI, 2 of 20,607 STAT. Whether NPCs path round one of our statics with it: unresolved, needs the game |
| 2 | XAPR / XAPD activate parents: activating the parent activates this reference after a delay (tes4_export_falloutnv.md:642-651) | **read since 2026-12-14**: skyriminterior.activation_links -> work\activation_links.json, with the ends the build does not place | Starfield has no such field (see "Wiring" below): it needs both ends as activators first |
| 3 | Trigger phantoms (layer 12) inside plate / tripwire / trap models | `meshcollision.NON_SOLID_LAYERS` drops layer 12 | Right for solid collision; they need to come out as triggers. Cheap first version: an XPRM box of the phantom's size |
| 4 | Hidden parts a script or clip shows later (NiVisController: bat group, keyhole; hidden blocks in webs, oil pool, lid) | `skyrimnif.hidden_blocks` leaves them out for good | Keep them for models that get a graph |

### Wiring (verified 2026-12-14)
- Skyrim.esm holds 4,388 activate-parent links on 3,884 references (3,172 of them in interiors). Starfield.esm has none on
  its 3,291,860 references, and Mutagen's Starfield PlacedObject has no such property.
- Starfield does the job with a shipped script on the parent, `DefaultActivateLinkedRefOnActivate` (43 uses in
  Starfield.esm; 3 more of `...OnTrigger` for trigger boxes), and a linked reference (XLKR) to the child. The script has no
  delay: Skyrim's delays (a draugr wakes 0, 2, 3, 4 or 5 s after its trigger) need a script of ours.
- Bleak Falls: two pull chains raise the portcullis (1.5 s), the lever the large one, the pull bar the secret door (1 s),
  two pull chains and two trigger boxes the six blades, the pressure plate the wall trap; pillars and the claw door's parts
  report to an XMarker that runs the puzzle; eight trigger boxes wake 15 draugr and the spider.

## Scripts: Starfield against Skyrim (verified on both games' .psc sources, by name; signatures only where said)
34 of Bleak Falls' scripts were compared. 26 call only base functions and events that exist in Starfield too, among them
BladeTrap, DartTrap, TrapOilPool, TrapFallingOilLampColLayer, TrapSwingingWall, TrapLever, defaultPuzzlePillarScript,
the Hall of Stories disks and keyhole, NorPortcullisSCRIPT. What the others need:
| Skyrim | Starfield |
|---|---|
| `SetAV("Aggression", x)` / `SetActorValue` (string) | `SetValue(ActorValue, x)`: an ActorValue property instead of a name |
| `RegisterForSingleUpdate` / `OnUpdate` | `StartTimer` / `OnTimer` |
| `OnTrapHit` | gone; `OnTrapHitStart` and `ProcessTrapHit` are still there with the same parameters |
| `OnTrigger` | gone; `OnTriggerEnter` / `OnTriggerLeave` |
| `OnHit` | one hit per `RegisterForHitEvent`, and its parameters changed; an object that has not registered gets none. A script that only declares OnHit compiles and never wakes |
| `GetActorBase`, `HasLOS`, `Sound.StopInstance`, `Game.TeachWord` | no function of that name |
- "Exists by name" is not "works": whether Starfield's engine sends `OnTrapHitStart`, and for which layer, is
  **unresolved**. Test it with one swinging blade first; the fallback is a trigger volume and scripted damage.
- `DefaultActivateSelf` exists in Starfield with another parent and other properties: prefix every converted script.
- Starfield ships `MasterAmbushAnimationScript` (an object plays "Reset", then "Open" when activated), Skyrim's coffin
  lid pattern under its old name. No Starfield.esm base record uses it.
- `WaitFor3DLoad()` is native in Starfield. Theirs: an animation call on an object without 3D is lost
  (script_convert.md:6236-6252).

## Ambushes
Their project has nothing on ambush furniture, coffins or alcoves. **Verified** in Starfield.esm: it has ready ambush
furniture per creature body: AmbushFurn_Octopede_JumpDown01 / _StandExit01 / _Underground01 (the giant spider's drop),
AmbushFurn_QuadA_JumpDown01, AmbushFurn_QuadrupedA_Underground_FrontExitToStand (skeevers), generic CreatureAmbush_*,
and the keywords AnimFurnAmbush, LinkAmbushTrigger. Nothing for a humanoid in a coffin was found.
- Theirs (tes5_import_package.md:1770-1847): an actor off screen starts where its first valid package puts it, not where
  it was placed. A draugr in a coffin then needs a hold / furniture package first in its list, not only the script.
- Fallback without furniture, theirs (tes5_import_package.md:263-269): hold position, weapon drawn, no alert; normal
  combat AI does the waking.

## Draugr
- Theirs: the draugr is its own skeleton with one graph, its stances (hand to hand, one-handed, two-handed, bow) picked
  by the weapon type in the right hand, 23 animation sets; a weapon type without a state never attacks. Our automatic
  creature profiles skip weapon clips, so the plain creature route loses the choice of weapon.
- They never put a draugr on a human rig, so "draugr as a humanoid race" (our plan to try first) is untested by anyone.
- The weapon nodes (WEAPON, SHIELD, WeaponSword / Axe / Mace / Back / Bow, QUIVER) must stay on the rig: without them
  the weapon lies at the feet (asset_convert_creature.md:3050-3092).
- Bows are draw, hold, release, not a swing; the graph has to answer each step (asset_convert_creature.md:2598-2637).

## Enemies in general (theirs unless marked)
- Copy the whole AIDT: aggression 0 attacks nobody, 1 enemies, 2 neutrals too, 3 everyone; an aggro radius makes even
  aggression 0 attack (tes5_import_actors.md:146-192, 259-264). Keep the groups' faction relations, or bandits, draugr
  and skeevers may fight each other.
- Confidence below 4 runs away when its health is low against the player's (tes5_import_actors.md:302-322).
- A combat style more defensive than offensive backs out of its own reach (tes5_import_actors.md:503-545).
- DNAM health is a cache. Real health is race base + offset, plus level and class only with auto-calc
  (tes5_import_actors.md:879-934; their formula matched 935 of 935).
- With Starfield's per-slot templates, point inventory, combat style, AI data and race at the same list: a mixed roll
  gave a dog a robot's weapons (tes5_import_falloutnv_actors.md:26-39).
- Hit events only in attack clips: one in a recoil clip left a troll "mid-attack" for good
  (asset_convert_creature.md:3028-3048). Ours: in today's automatic build the skeever and troll files listed with a
  HitFrame were all MeleeAttack* (**verified**, the list was cut at 60 files).
- Ragdolls: bodies - 1 joints, no overlapping neighbours-but-one at rest, inertia axes within about 6.5 to 1. Their "drop
  finger bodies" rule took a spider's legs off (asset_convert_creature.md:3599-3620).

## Rooms
- A model's body moves only when its base record is a movable static or an item, whatever the NIF says: 208 statics carry
  free bodies meant to stay still (asset_convert_collision.md:1490-1510).
- Effect meshes: take each shape's own soft-fade distance and emissive. Fog fades over about 1.4 m, flames not at all;
  forced white made fog up to 12.8 times too bright (asset_convert_shader.md:130-212, asset_convert_nif.md:278-358).
- Navmesh drop-downs are typed edge links (1 ledge up, 2 ledge down), always in pairs (tes5_import_navmesh.md:366-414). Our
  translation keeps the type. Whether Starfield honours it is unresolved.
- A load door's navmesh triangle must lie on the landing's side of the door (tes5_import_navmesh.md:2438-2463).

## Testing
- A failure seen at raised game speed counts only when it repeats at normal speed (headless_testing.md:444).
- A console command that "worked" proves nothing until its effect is read back (game_bridge/README.md:144-181).
- An unbound script property stops the function at its first use, so later lines never run: search the log for
  "Unable to bind script" (tes5_import_dialogue.md:217, script_convert.md:721-763).

## They have nothing on
Coffins and alcoves, the claw door and pillar puzzle, portcullises as such, dart traps, burning oil, room bounds and
portals, encounter zones beyond our notes, dungeon respawn, guard and patrol packages.

## Order for Bleak Falls from this
1. Carry the obstacle flag and the activate parents (done 2026-12-14; the links as data only).
2. One swinging blade: graph, layer 14 body, BladeTrap script. It answers whether `OnTrapHitStart` still fires.
3. One portcullis with its lever: graph to .agx, activate parent, obstacle flag.
4. The spider and skeevers on Starfield's own ambush furniture.
5. One draugr as a humanoid race, standing, before any coffin.
