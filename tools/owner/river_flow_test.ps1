# River flow test (2026-12-07): Riverwood's river in three parts along its flow (scripts\terrain\river_flow_test.py):
# upstream a water type that drifts downstream, middle unchanged, downstream a water material with a flow map.
# Adds S2SRiverFlowTest.esm + its archive and hides the original water pieces there; -Restore undoes all of it.
# Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1 [-Restore] [-Speed 1.5]
param(
    [switch]$Restore,
    [double]$Speed = 1.5,
    [string]$Work = "C:\Modding\work\river_test",
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield"
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
if (Get-Process Starfield -ErrorAction SilentlyContinue) { Fail "Starfield is running: close it first" }
if ($Restore) {
    python -I scripts\terrain\river_flow_test.py restore --starfield $SF --work $Work
    if ($LASTEXITCODE -ne 0) { Fail "restore" }
    Write-Host "`nRiverwood's river is back as it was." -ForegroundColor Green
    exit 0
}
python -I scripts\terrain\river_flow_test.py apply --staging $Staging --starfield $SF --work $Work `
    --content-resources "$SF\Tools\ContentResources.zip" --speed $Speed
if ($LASTEXITCODE -ne 0) { Fail "apply" }
Write-Host "`nIn game: coc SKY_TamrielRiverwoodSpawn, look at the river. South-west of the spawn (upstream) = drifting" -ForegroundColor Green
Write-Host "water type; at the spawn = unchanged; north-east (towards the bridge / downstream) = flow-map material." -ForegroundColor Green
Write-Host "Undo: powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1 -Restore" -ForegroundColor Green
