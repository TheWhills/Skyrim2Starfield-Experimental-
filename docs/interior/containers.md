# Containers the player can open

2026-12-06, owner: "still need to get containers acting as such." Skyrim's chests, barrels, sacks, wardrobes, dressers,
end tables, cupboards, urns, strongboxes and satchels in the converted towns were plain statics: they could not be
activated. Every one the converter places is now a Starfield container (CONT) with Skyrim's contents where the
converter makes those items. A converter default for every interior and the town around it, not a per-cell table.

Code: `scripts/interior/containers.py` (Skyrim side), `make_skyrim_interior.py batch` (writes `containers.json`),
`dotnet/PluginSpike` `CONTAINERS` (the records), `tools/owner/riverwood_doors.ps1` (switches). Test:
`tests/test_containers.py`.

## What it was

`make_skyrim_interior.py batch` selects `skyrimrefs.CONVERT_TYPES` (Container included) and converts the models;
PluginSpike placed every reference that was not a light, door, vendor chest, furniture or item as the STAT of its model.
So a Skyrim CONT reference was a STAT reference: visible, solid, not activatable. Outdoors (the exterior plugins) the
same: statics from the exterior conversion. Only vendors' merchant chests became CONT (an invisible copy of
`Vendor_PD_GeneralGoodsContainer01`, docs/npc/vendors.md).

What the towns hold (the owner's work folders, 2026-12-06, read from Skyrim.esm):
- Riverwood's 6 interiors: 62 container references (20 barrels, 17 chests, end tables, cupboards, dressers, wardrobes,
  sacks).
- Whiterun's interiors: 532 references of 53 bases (13 empty in Skyrim: urns, coffins, the player's chest, evidence
  chests ...); 48 with an owner of their own (XOWN), 7 locked (XLOC).

## Evidence

Starfield.esm (owner's copy, `fo4sf.sfplugin.records`, 707 CONT):
- **Verified**: every CONT has OBND, ODTY, MODL, FLLD, DATA, STOP; 653 have NTRM. NTRM is `nativeTerminalContainer`
  (585) or `nativeTerminalDisplayCase` (68); the 54 without are display stands / weapon racks. So the transfer menu
  comes with NTRM `nativeTerminalContainer`: the template keeps it.
- **Verified**: DATA is one byte: 02 on 320, 08 on 200 (outpost harvesters), 00 on 187. Mutagen 0.55 names the bits
  0x1 AllowSoundsWhenAnimation, 0x2 Respawns, 0x4 ShowOwner; Mutagen 0.54.3 names Skyrim's CONT DATA flag bits
  exactly the same. **Supported hypothesis** (same names in both readers): the bits carry over as they are (`& 0x7`).
- **Verified**: open / close sounds are WED0 / WED1 (Mutagen `OpenSound` / `CloseSound`, Wwise GUID pairs); 444 CONT
  have none. 524 CONT carry a `BGSAnimationGraph_Component` (lids, doors); 183 do not, and those open too
  (non-animated ones with sounds: `Loot_Storage_CreaturePile01_Common` 142547, the LC116 toolboxes).
- **Verified**: contents are COCT + CNTO (item FormID u32, count i32), as in Skyrim; most name a leveled list.
- **Verified**: keyword `IsChestForStatTracking` on 311.
- Template: `REOverlayContainerHuman` 226AF5: OBND, ODTY, FULL, MODL (SetDressing\AmmoBox02.nif), COCT/CNTO, DATA 00,
  KWDA IsChestForStatTracking, FTYP, NTRM nativeTerminalContainer, STOP; no components, no script. The copy drops FTYP
  (a random-encounter location ref type) and its items.

Skyrim.esm (owner's copy, the 594 container references of both towns):
- **Verified**: CONT has EDID, OBND (6 x int16 units), FULL (a string id: Skyrim.esm is localized), MODL, MODT, DATA
  (u8 flags + f32 weight: 00 / 01 / 02 / 04 seen), COCT + CNTO, SNAM / QNAM (open / close SOUN: DRScSackOpen,
  DRScNobleGeneralOpen, DRScBarrelOpenSD, DRScDrawerEndTableOpenSD, DRScDrawerDresserOpenSD, DRScPotOpen,
  DRScBodyNPCOpenSD; 201 references' bases have none).
- **Verified**: the references carry NAME, DATA, XSCL, XOWN (67: 35 NPC, 32 faction), XLOC (9), XESP, XLKR, XLRT.
- **Verified**: XLOC is 20 bytes, u8 level at 0, u32 key at 4, u8 flags at 8; seen: level 25 flags 0 / 4, level 0
  with a key. Mutagen's Skyrim LockLevel (1, 25, 50, 75, 100, requires key = 255 as a byte) and Starfield's LockLevel
  (Novice 1, Novice25 25, Advanced 50, Expert 75, Master 100, RequiresKey 255) have the same values.
- **Unresolved**: which XLOC flag bit is "leveled lock" in Skyrim (xEdit: 0x4; Mutagen: 0x1). The converter reads 0x4,
  the bit the data uses, and writes Starfield's LeveledLock 0x1 (Mutagen).

Activation and the model:
- **Supported hypothesis**: no activate node is needed. The CONT uses the same converted model (its collision from the
  converter) as the static; doors (DOOR) and furniture (FURN) made from converted models of the same kind are activated
  in game (verified earlier: load doors, chairs, beds, the forge).
- **Unresolved**: Skyrim chests' lids open by NiControllerManager sequences (Open / Close); our models are static, so
  the lid stays shut while the menu opens. Animated lids would need a Starfield animation graph, as `native_door.py`
  does for doors: a step of its own.

## What the converter does now

Batch (`make_skyrim_interior.py batch`, default; `--no-containers` leaves statics):
- every converted Container reference of the batch's cells -> `containers.py collect` -> `<work>\containers.json`:
  per Skyrim base its EditorID, name (strings file), bounds in metres (OBND / 70), DATA flags & 0x7, sound kind
  (`soft` for sacks / satchels / bodies, `box` for the rest, none when Skyrim has none) and one reference to walk its
  contents; per reference its base, owner (XOWN / XRNK, as furniture) and lock;
- `--exterior-containers <cell> --exterior-world --exterior-radius`: the outdoor ones too ("exterior" in the JSON),
  their models converted with the batch;
- `--container-stock`: the contents walked as the vendors' stock (`vendor_stock.collect`, one reference per base) into
  `stock.json`, the items' models converted; `make_items.py` makes them.

PluginSpike (`CONTAINERS=<work>\containers.json`):
- one CONT per Skyrim base (`S2S_Cont_<EditorID>`, id `CONT:<base>`): a copy of `CONTAINER_TEMPLATE` (226AF5) with the
  Skyrim name, our model, Skyrim's bounds, flags, no FTYP / script / destruction, Skyrim's contents rebuilt as leveled
  lists of our items (ITEMS "stock"; gold as credits; weapons, armour, clothing, ammunition, keys left out), open / close
  sounds copied from `Loot_Storage_Miscbox02_Common` 0C66D1 (box) or `Loot_Storage_CreaturePile01_Common` 142547
  (soft);
- indoors: the reference keeps its id (`REFR:<cell>:<Skyrim ref>`, the same FormID as the static before), place,
  rotation, scale and Initially Disabled flag; base swapped to the CONT; owner (SetOwner) and lock (SetLock: a lock
  that needs its key becomes Master, pickable, since keys are not converted; level 0 = no lock);
- outdoors: `EXTCONT:<Skyrim ref>` persistent in the world's persistent cell at the Skyrim spot, the exterior's static
  of the same Skyrim reference hidden (step 5 writes that into the exterior plugin), as the outdoor items.

`riverwood_doors.ps1` (and so `whiterun_interiors.ps1`): on by default; with `-Items` the contents too; outdoor
containers around `-NavAround`; `-NoContainers` / `-NoOutdoorContainers` to leave them out.

## What stays open
- Contents: only what the converter makes as items (food, drink, potions, ingredients, clutter, books, soul gems, gold
  as credits). Wardrobes / dressers of clothes open empty or nearly so until clothing and weapons are converted.
- Ownership: only a reference's own XOWN (owners an NPC of the build, or a faction of ours; Skyrim's Player-owned ones,
  the inn's rented-room chest, Breezehome's chest and the thieves' caches, stay unowned: free to use).
  Skyrim's cell ownership (a whole house) is not carried, so most house
  containers are free to take (as for furniture).
- Lids do not animate; sounds are borrowed and unheard in game.
- Merchant chests that are not a vendor's (no NPC placed) open as ordinary containers where Skyrim hid them.

## Builds (2026-12-06, offline check of the staged plugins against the installed ones)

| | Riverwood (FO4Port.esm) | Whiterun (SkyrimWhiterun.esm) |
|---|---|---|
| container references | 62 indoors + 23 outdoors, 21 bases | 532 indoors + 33 outdoors, 58 bases |
| CONT records (incl. vendors') | 22, all NTRM nativeTerminalContainer | 62, all NTRM nativeTerminalContainer |
| references on our CONT | 86 (60 were STAT with the same FormID, 3 vendors') | 569 (526 were STAT, 10 vendors') |
| same position / rotation (DATA) as the installed static | 60 of 60 | 526 of 526 |
| outdoor statics hidden | 23 of 23 | 30 of 33 (3 have no exterior static) |
| owned / locked | 12 / 0 | 48 / 7 (level 25) |
| bases with Skyrim's contents | 14 | 35 |
| installed references missing from the build | 0 | 0 |
| interior names kept (CELL FULL) | 6 | 26 |

Build time (same command, `riverwood_doors.ps1 -Find "^Riverwood" -Navmesh -Furniture -Items`, owner's PC): step 1
(batch) 38 s -> 56 s (the containers' records and Skyrim's strings are read); step 2 (convert) 207 s once for the 209
new item models the contents need, resumable afterwards; step 3 (PluginSpike) 22 s. Whiterun: convert 252 s once (151
new models). The vendors' and containers' stock walks 1,524 Skyrim leveled lists for Riverwood; PluginSpike writes only
the lists left non-empty (LVLI 50 -> 170 in Riverwood, 106 -> 206 in Whiterun).

Caution: step 5 of the build hides the replaced outdoor statics in the exterior plugins in place. A later town build
from a branch without this change places no outdoor containers, and the statics stay hidden: the outdoor barrels and
sacks would be gone until the exterior is reinstalled. Build the towns from a branch that has it.

## In game (owner's screenshots, 2026-12-06)

**Verified**:
- Riverwood, outdoors: a barrel shows the quick-look panel "BARREL" with "Red Apple (3)" (Skyrim's
  LItemBarrelFoodSame70 rebuilt) and Take (E) / Transfer (R). So the outdoor container is placed and activates, and
  the converted model's collision is enough to activate it (no activate node).
- The Riverwood Trader: a chest owned by the Riverwood Trader's household shows "CHEST" with Credits (2), Deer Hide,
  Roll of Paper and Wooden Plate, each marked as owned (red), and Steal (E) / Transfer (R). Skyrim's XOWN and its gold
  (as credits) carry over.

Still to check: storing an item and finding it again after leaving, the strongboxes' locks (Whiterun), the open /
close sounds, and Whiterun's containers.
