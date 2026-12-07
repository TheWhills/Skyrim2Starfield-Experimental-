# Test (2026-12-07): Tamriel's river water in distant object LOD, to see what the game draws for a water piece far away
# (real water, a flat placeholder sheet, or nothing). Adds every river piece to the existing object LOD files
# (scripts\terrain\river_lod_test.py); -Restore puts the LOD back as it was before the test. Both reinstall the
# exterior. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\river_lod_test.ps1 [-Restore] [-Levels "1,2,4"] [-NoInstall]
param(
    [switch]$Restore,
    [string]$Levels = "1,2,4",
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [switch]$NoInstall
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
if (-not $NoInstall -and (Get-Process Starfield -ErrorAction SilentlyContinue)) { Fail "Starfield is running: close it first" }
if ($Restore) {
    python -I scripts\terrain\river_lod_test.py restore --staging $Staging
} else {
    python -I scripts\terrain\river_lod_test.py apply --staging $Staging --levels "$Levels"
}
if ($LASTEXITCODE -ne 0) { Fail "river_lod_test" }
if ($NoInstall) { exit 0 }
if (Test-Path "$SF\Data\SkyrimExterior.deploy.json") {
    python -I scripts\deploy_skyrim_exterior.py uninstall --starfield $SF --staging $Staging
    if ($LASTEXITCODE -ne 0) { Fail "uninstall" }
}
python -I scripts\deploy_skyrim_exterior.py install --staging $Staging --starfield $SF
if ($LASTEXITCODE -ne 0) { Fail "install" }
if (Test-Path "$SF\Data\FO4Port.esm") {      # hide the statics FO4Port.esm replaces again (as riverwood_doors.ps1)
    $extPlugin = (Get-Content "$Staging\formids.json" -Raw | ConvertFrom-Json).plugin
    python -I scripts\terrain\apply_ref_overrides.py --from "$SF\Data\FO4Port.esm" --into "$SF\Data\$extPlugin"
    if ($LASTEXITCODE -ne 0) { Fail "apply_ref_overrides" }
}
if ($Restore) { Write-Host "`nObject LOD is back to how it was before the river test." -ForegroundColor Green }
else { Write-Host "`nIn game: coc SKY_TamrielRiverwoodSpawn, then look along the river and the lakes from a hill, 1 km+ away. -Restore undoes it." -ForegroundColor Green }
