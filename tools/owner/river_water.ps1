# Tamriel's rivers as WaterOceanDark (2026-12-07, owner after the river flow test: "the dark water is wayyy better color
# wise for everything"): scripts\terrain\river_water_type.py patches the staged exterior (one water activator of ours,
# every river piece pointed at it), then the exterior is reinstalled. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\river_water.ps1 [-WaterType 0560D0] [-Restore] [-NoInstall]
# -WaterType: another vanilla water type (0560CF WaterOceanClear, 0560D1 WaterOceanAlgae, 062BE5 WaterClearSterile,
# 01C0CC WaterClearLake = as before). -Restore: the staged exterior as it was before the first run, reinstalled.
param(
    [string]$WaterType = "0560D0",
    [switch]$Restore,
    [switch]$NoInstall,
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield"
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; try { notify "river_water: FAILED - $t" } catch {}; exit 1 }
if (-not $NoInstall -and (Get-Process Starfield -ErrorAction SilentlyContinue)) { Fail "Starfield is running: close it first" }
if (Test-Path "C:\Modding\work\river_test\river_test_state.json") {
    Fail "the river flow test is still installed: first powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1 -Restore"
}
if ($Restore) {
    Step "1. the staged exterior as it was"
    python -I scripts\terrain\river_water_type.py restore --staging $Staging
    if ($LASTEXITCODE -ne 0) { Fail "restore (nothing to restore?)" }
} else {
    Step "1. the rivers' water type in the staged exterior"
    python -I scripts\terrain\river_water_type.py apply --staging $Staging --starfield-data "$SF\Data" --water-type $WaterType
    if ($LASTEXITCODE -ne 0) { Fail "apply" }
}
if ($NoInstall) { Write-Host "staged in $Staging (not installed: -NoInstall)"; exit 0 }
Step "2. reinstall the exterior"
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
Write-Host "`nIn game: coc SKY_TamrielRiverwoodSpawn and look at the river (and any lake / stream further out)." -ForegroundColor Green
try { notify "river_water: done" } catch {}
