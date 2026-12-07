# Test (2026-12-07): snow rocks glossy black from afar. Puts vanilla's distant material (snow layer only) back into every
# staged snow material (scripts\terrain\snow_lod_material.py), then reinstalls the exterior. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\snow_lod_material.ps1
#   Undo: the same with -Restore.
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
python -I scripts\terrain\snow_lod_material.py $cmd --staging $Staging --content-resources "$SF\Tools\ContentResources.zip"
if ($LASTEXITCODE -ne 0) { Fail "snow_lod_material $cmd" }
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
Write-Host "`nIn game: the snowy rocks and cliffs from 100 m+ away (e.g. the cliff 0A00B486): snow-white now instead of glossy black?" -ForegroundColor Green
