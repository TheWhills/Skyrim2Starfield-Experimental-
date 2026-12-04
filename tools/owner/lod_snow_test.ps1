# Test (2026-12-04): distant objects (object LOD) draw the snow version of every object that has one up close; the
# rest of the LOD stays exactly as installed (scripts\terrain\object_lod_snow_test.py). -Restore puts the LOD back as
# it was before the test. Both reinstall the exterior. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\lod_snow_test.ps1 [-Restore] [-NoInstall]
param(
    [switch]$Restore,
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [switch]$NoInstall
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
if (-not $NoInstall -and (Get-Process Starfield -ErrorAction SilentlyContinue)) { Fail "Starfield is running: close it first" }
$cmd = if ($Restore) { "restore" } else { "apply" }
python -I scripts\terrain\object_lod_snow_test.py $cmd --staging $Staging
if ($LASTEXITCODE -ne 0) { Fail "object_lod_snow_test $cmd" }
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
if ($Restore) { Write-Host "`nObject LOD is back to how it was before the test." -ForegroundColor Green }
else { Write-Host "`nIn game: snowy mountains / rocks from far away (Throat of the World, the road to Helgen). Black = say so; -Restore undoes it." -ForegroundColor Green }
