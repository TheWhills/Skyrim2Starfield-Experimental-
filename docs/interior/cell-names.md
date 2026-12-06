# Interior cell names (2026-12-06)

Owner: "at some point we'll need to name all the interior cells. Rn i dont think they have names so saves just say
you're in nirn but not which interior you're in."

## What the save shows

The save header (`Documents\My Games\Starfield\Saves\*.sfs`: `BCPS` header, zlib stream from offset 128 in the
current saves, `SFS_SAVEGAME` then the player name and the location text) holds the location as
`<planet> - <place>`. **Verified** (owner's saves, 2026-12-06, read-only):

| Where | Save text |
| --- | --- |
| our Tamriel exterior | `Nirn - Skyrim` |
| our Whiterun city | `Nirn - Whiterun` |
| our interiors (no FULL, no XLCN) | `Nirn` |
| vanilla | `Jemison - The Well`, `Akila - The Rock`, `Jemison - New Atlantis`, `The Unity` |

Our exterior worlds have both a name and a location with the same name (SkyrimTerrainTamriel.esm: WRLD SKY_Tamriel
FULL "Skyrim", XLCN 000802 -> LCTN SKY_TamrielLocation FULL "Skyrim", PNAM -> SNirn_PNirn_Surface "Nirn" in
SkyrimTerrainTamriel_Mars.esm; SkyrimTerrainWhiterunWorld.esm the same with "Whiterun"). So the save text alone does
not say whether `<place>` comes from the cell / world FULL or the location's FULL: **unresolved**.

## What vanilla interiors carry

**Verified** (Starfield.esm, every CELL with the interior flag; names from `strings/starfield_en.strings` in
`Starfield - Localization.ba2`): 369 interior cells have both FULL and XLCN, 52 FULL only, 199 XLCN only, 11,365
neither (storage / test cells). Named rooms match their location: CityAkilaCityTheRock (227BA5) FULL "The Rock", XLCN
016563 CityAkilaCityTheRockLocation FULL "The Rock" (its save: `Akila - The Rock`); CityNewAtlantisLodgeInt "The
Lodge" -> CityNewAtlantisLodgeLocation "The Lodge"; CityNewAtlantisWell "The Well" -> CityNewAtlantisWellLocation.
The location's parents lead to the planet: CityAkilaCityTheRockLocation -> CityAkilaCityLocation "Akila City" ->
SCheyenne_PAkila_Surface "Akila" -> SCheyenne_PAkila -> SCheyenne -> Universe (PNAM chain); its save reads
`Akila - The Rock`, so `<planet>` is the surface location's name and `<place>` the innermost name, not Akila City. All 6,017 LCTN records carry ANAM (actor fade
mult) = 1.0.

## What the converter writes now

Both, as vanilla's named interiors do, for every converted interior (skyriminterior.Source.cell_names, PluginSpike):

- the cell's FULL = the Skyrim cell's own FULL, or its location's name when the cell has none;
- XLCN = a location of ours per Skyrim location (`FO4Port_<Skyrim LCTN EditorID>`, FULL = the Skyrim location's
  name, ANAM 1.0), its parent the exterior world's location (SKY_TamrielLocation / SKY_WhiterunWorldLocation), so the
  chain reaches Nirn as the exterior's does.

Skyrim.esm is localized (**verified**: TES4 flag 0x80 on the owner's Skyrim.esm; CELL FULL is 4 bytes): the names
come from `strings\skyrim_english.strings` (loose or in the Skyrim archives, 30,301 strings). 583 of Skyrim.esm's 590
interior cells get a name this way, 560 a location. Our plugins are not localized: the names go in as text. No Skyrim
text is in the repository; the tests use their own.

Where Skyrim's cell and location names differ, the cell keeps its own and the location Skyrim's: WhiterunDragonsreachBasement
"Dragonsreach Dungeon" in "Whiterun Jail", WhiterunJorrvaskrBasement "Jorrvaskr Living Quarters" in "Jorrvaskr",
RiverwoodRiverwoodTrader "Riverwood Trader" in "Lucan's Dry Goods". Which of the two the save shows is the open
question above.

## Built (2026-12-06, read back from the plugins)

- FO4Port.esm (Riverwood, installed 11:57): 6 cells named, 6 locations parented to SkyrimTerrainTamriel.esm:000802.
  Built before the ANAM line: its locations have no ANAM (what the engine assumes then is **unresolved**).
- SkyrimWhiterun.esm (staged in C:\Modding\work\s2s\whiterun_interiors\convert, not installed: Starfield was started
  during the build): 26 cells named, 24 locations parented to SkyrimTerrainWhiterunWorld.esm:000802, no ANAM yet.
- Backup of both installed plugins before this change: C:\Modding\work\s2s\interior_names\backup_2026-12-06.

In game (not checked yet): save inside the Sleeping Giant Inn and inside Dragonsreach's dungeon. `Nirn - Sleeping
Giant Inn` either way; `Nirn - Dragonsreach Dungeon` means the save takes the cell's name, `Nirn - Whiterun Jail` the
location's.
