# Whiterun's interiors (2026-11-29, owner: "can we do whiteruns interiors now, then try to get NPCs"): every interior
# whose load door opens on WhiterunWorld (Breezehome, the Bannered Mare, Jorrvaskr, Dragonsreach, the houses ...) and
# the rooms one door further (Jorrvaskr's living quarters, the Hall of the Dead's catacombs), converted as Riverwood's
# (riverwood_doors.ps1: lights, fires, furniture, items, navmesh) into their own plugin SkyrimWhiterun.esm, its doors
# linked both ways with the city's doors. FO4Port.esm (Riverwood) is not rebuilt or touched.
# Needs the city installed (tools\owner\cities.ps1). Starfield must be closed for the install (checked, never stopped).
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_interiors.ps1
# Any riverwood_doors.ps1 switch passes through, e.g. -NoInstall, -AssetsOnly, -FullLog.
# No NPCs yet (-NoActors): Whiterun's people are the next step. Undo:
#   python -I scripts\deploy_starfield.py uninstall --starfield "D:\SteamLibrary\steamapps\common\Starfield" --plugin SkyrimWhiterun.esm
param(
    [string]$City = "C:\Modding\staging\sky_whiterunworld",
    [string]$Work = "C:\Modding\work\s2s\whiterun_interiors"
)
$ErrorActionPreference = "Stop"
# @args: the other switches, passed on as switches (a plain param block, no [Parameter()]: PowerShell keeps them in $args)
& (Join-Path $PSScriptRoot "riverwood_doors.ps1") -Plugin SkyrimWhiterun.esm -FromWorld WhiterunWorld -Depth 1 `
    -Exterior $City -Work $Work -NoActors -NoSpin -Furniture -Items -NoOutdoorFurniture -NoOutdoorItems @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "`nIn game: walk in through Whiterun's gate and use a house door (Warmaiden's, then Breezehome, on the left; the" -ForegroundColor Green
Write-Host "Drunken Huntsman on the right); or coc FO4Port_WhiterunBreezehome / FO4Port_WhiterunBanneredMare." -ForegroundColor Green
