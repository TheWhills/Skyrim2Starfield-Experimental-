# The planet ocean round Skyrim as WaterOceanDark, the rivers' water (2026-12-07, scripts\terrain\ocean_water_type.py):
# patches the staged planet plugin's ocean biome in place, then reinstalls the exterior. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\ocean_water.ps1 [-Water 0560D0] [-Restore]
param(
    [switch]$Restore,
    [string]$Water = "0560D0",
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield"
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
if (Get-Process Starfield -ErrorAction SilentlyContinue) { Fail "Starfield is running: close it first" }
if ($Restore) { python -I scripts\terrain\ocean_water_type.py --staging $Staging --restore }
else { python -I scripts\terrain\ocean_water_type.py --staging $Staging --water $Water }
if ($LASTEXITCODE -ne 0) { Fail "ocean_water_type" }
if (Test-Path "$SF\Data\SkyrimExterior.deploy.json") {
    python -I scripts\deploy_skyrim_exterior.py uninstall --starfield $SF --staging $Staging
    if ($LASTEXITCODE -ne 0) { Fail "uninstall" }
}
python -I scripts\deploy_skyrim_exterior.py install --staging $Staging --starfield $SF
if ($LASTEXITCODE -ne 0) { Fail "install" }
if (Test-Path "$SF\Data\FO4Port.esm") {      # hide the statics FO4Port.esm replaces again (as river_lod_test.ps1)
    $extPlugin = (Get-Content "$Staging\formids.json" -Raw | ConvertFrom-Json).plugin
    python -I scripts\terrain\apply_ref_overrides.py --from "$SF\Data\FO4Port.esm" --into "$SF\Data\$extPlugin"
    if ($LASTEXITCODE -ne 0) { Fail "apply_ref_overrides" }
}
Write-Host "`nIn game: look at the sea from the coast (Solitude, Dawnstar, Winterhold) near and far." -ForegroundColor Green
