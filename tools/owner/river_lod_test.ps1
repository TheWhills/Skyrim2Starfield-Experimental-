# Test (2026-12-07): Tamriel's river water in distant object LOD (scripts\terrain\river_lod_test.py). Round 1 (Starfield's
# water mesh) drew the rivers far away in the right places but magenta; round 2 (default) draws our own dark, glossy
# 16 m surface there instead (up close the real water is unchanged); round 3 (default) makes its waves scroll, one 16 m
# tile every -ScrollSeconds (0 = still as round 2). -Restore puts the LOD back as it was before the
# test. Both reinstall the exterior. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\river_lod_test.ps1 [-Restore] [-Colour "2,5,6"]
#       [-Roughness 60] [-ScrollSeconds 20] [-WaveSlope 0.3] [-Levels "1,2,4"] [-Surface own|water] [-NoInstall]
param(
    [switch]$Restore,
    [string]$Levels = "1,2,4",
    [string]$Surface = "own",
    [string]$Colour = "2,5,6",
    [int]$Roughness = 60,
    [double]$ScrollSeconds = 20,
    [double]$WaveSlope = 0.3,
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [string]$Texconv = "C:\Modding\tools\texconv.exe",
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
    foreach ($p in @("$SF\Tools\ContentResources.zip", $Texconv)) { if (-not (Test-Path $p)) { Fail "missing $p" } }
    python -I scripts\terrain\river_lod_test.py apply --staging $Staging --levels "$Levels" --surface $Surface `
        --colour "$Colour" --roughness $Roughness --scroll-seconds $ScrollSeconds --wave-slope $WaveSlope --content-resources "$SF\Tools\ContentResources.zip" --texconv $Texconv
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
