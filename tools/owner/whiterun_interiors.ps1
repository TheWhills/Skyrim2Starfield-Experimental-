# Whiterun's interiors (2026-11-29, owner: "can we do whiteruns interiors now, then try to get NPCs"): every interior
# whose load door opens on WhiterunWorld (Breezehome, the Bannered Mare, Jorrvaskr, Dragonsreach, the houses ...) and
# the rooms one door further (Jorrvaskr's living quarters, the Hall of the Dead's catacombs), converted as Riverwood's
# (riverwood_doors.ps1: lights, fires, furniture, items, navmesh) into their own plugin SkyrimWhiterun.esm, its doors
# linked both ways with the city's doors. FO4Port.esm (Riverwood) is not rebuilt or touched.
# Needs the city installed (tools\owner\cities.ps1). Starfield must be closed for the install (checked, never stopped).
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_interiors.ps1
# Any riverwood_doors.ps1 switch passes through, e.g. -NoInstall, -AssetsOnly, -FullLog.
# 2026-11-30 (owner: "get whiterun NPCs in game now that we have interiors set up, with their schedules"): Whiterun's
# people with their Skyrim schedules (make_schedule.py, as Riverwood's), indoors and in the city, and the city's own
# navmesh (Skyrim's WhiterunWorld navmesh, cells 4..8 x -3..1) so they can walk between the houses. The list is
# scripts\npc\town_npcs.py's: every unique NPC Skyrim places in these interiors or the city, not the quest-only ones
# (guards, Lydia: initially disabled / enable-parented). Their faces, outfits and voices come from face_fit's
# S2SFaceTest.esm, as Riverwood's: tools\owner\whiterun_npcs.ps1 makes them and then runs this build. -NoActors builds without them,
# -NoCityNavmesh without the city navmesh. Undo:
#   python -I scripts\deploy_starfield.py uninstall --starfield "D:\SteamLibrary\steamapps\common\Starfield" --plugin SkyrimWhiterun.esm
param(
    [string]$City = "C:\Modding\staging\sky_whiterunworld",
    [string]$Work = "C:\Modding\work\s2s\whiterun_interiors",
    [string[]]$Actors = @(
        # town_npcs.py "place" (2026-11-30)
        "Uthgerd", "CarlottaValentia", "WhiterunTempleSicklyFarmer", "AcolyteJenssen", "WhiterunTempleWoundedSoldier",
        "DanicaPureSpring", "Ulfberth", "AdrianneAvenicci", "AlfhildBattleBorn", "IdolafBattleBorn",
        "BergritteBattleBorn", "OlfridBattleBorn", "JonBattleBorn", "Fianna", "Gerda", "OlavatheFeeble", "Saadia",
        "Brenuin", "Mikael", "Sinmir", "Hulda", "HirelingJenassa", "Ahlam", "Nazeem", "Elrindir", "Anoriath",
        "Heimskr", "Irileth", "Hrongar", "FarengarSecretFire", "ProventusAvenicci", "BalgruuftheGreater", "Arcadia",
        "Ysolda", "Brill", "VignarGrayMane", "Amren", "Saffir", "CommanderCaius", "Tilma", "Torvar", "NjadaStonearm",
        "Ria", "Athis", "AelaTheHuntress", "Vilkas", "Farkas", "Skjor", "KodlakWhitemane", "Andurs", "SeverioPelagia",
        "Sigurd", "Belethor", "EorlundGrayMane", "FraliaGrayMane", "AvulsteinGrayMane", "OlfinaGrayMane",
        # town_npcs.py "child"
        "Braith", "Dagny", "Frothar", "LarsBattleBorn", "MilaValentia", "Nelkir"),
    [switch]$NoActors,
    [switch]$NoCityNavmesh,
    # guard_convert.py's guards.json (2026-12-06, docs/npc/guards.md): with the guards in -Actors (whiterun_npcs.ps1
    # passes both)
    [string]$GuardFaces = ""
)
$ErrorActionPreference = "Stop"
# by name (a hashtable splat binds switches; strings like "-Navmesh" in an array would arrive as plain arguments)
$extra = @{}
if ($NoActors) { $extra.NoActors = $true } else {
    $extra.Actors = $Actors
    # 2026-12-07: guards whose post is in Tamriel (the gate guards, outside the gate) are the Riverwood build's
    if ($GuardFaces) { $extra.GuardFaces = $GuardFaces; $extra.PostsElsewhere = @("Tamriel") }
}
# Skyrim's WhiterunWorld navmesh: 44 records in cells x 4..7, y -3..0 (verified 2026-11-30: 60 Starfield navmeshes,
# 37 door links, nothing unreadable)
# the city's outdoor furniture too (2026-11-30, owner: the market NPCs don't use their stalls): Warmaiden's forge,
# grindstones, smelter, workbench and tanning rack, the Skyforge, the stalls' counter-lean spots, wall leans, browse
# markers, benches - each with our Skyrim animations as indoors. Its world and area are the navmesh's (-NavWorld /
# -NavAround / -NavRadius), so it is set even with -NoCityNavmesh
$extra.NavWorld = "WhiterunWorld"; $extra.NavAround = "6,-1"; $extra.NavRadius = 2
if (-not $NoCityNavmesh) { $extra.Navmesh = $true }
# the city's outdoor items too (2026-12-07, owner: "riverwood has its items in its exterior i.e. cabbages, buckets etc,
# but whiterun doesnt"): the switch that kept them statics was left over from the first build (2026-11-29), when the city had no -NavAround
# area; Riverwood's food, drink, potions and clutter outdoors have been real items since 2026-11-21
# @args: the other switches, passed on as switches (a plain param block, no [Parameter()]: PowerShell keeps them in $args)
& (Join-Path $PSScriptRoot "riverwood_doors.ps1") -Plugin SkyrimWhiterun.esm -FromWorld WhiterunWorld -Depth 1 `
    -Exterior $City -Work $Work -NoSpin -Furniture -Items @extra @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "`nIn game: walk in through Whiterun's gate and use a house door (Warmaiden's, then Breezehome, on the left; the" -ForegroundColor Green
Write-Host "Drunken Huntsman on the right); or coc FO4Port_WhiterunBreezehome / FO4Port_WhiterunBanneredMare." -ForegroundColor Green
if (-not $NoActors) { Write-Host "NPCs: e.g. Ysolda and Nazeem in the market by day, Hulda behind the Bannered Mare's bar, Adrianne at Warmaiden's forge." -ForegroundColor Green }
