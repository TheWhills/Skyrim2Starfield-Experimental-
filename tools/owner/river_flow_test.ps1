# River flow test (2026-12-07): Riverwood's river in one part per speed along its flow, upstream first
# (scripts\terrain\river_flow_test.py): speed 0 unchanged, every other speed a differently coloured water type that
# drifts downstream at that speed. Adds S2SRiverFlowTest.esm and hides the original water pieces there; -Restore
# undoes all of it. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1 [-Restore] [-Speeds "0,5,20,80"]
param(
    [switch]$Restore,
    [string]$Speeds = "0,5,20,80",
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
python -I scripts\terrain\river_flow_test.py apply --staging $Staging --starfield $SF --work $Work --speeds "$Speeds"
if ($LASTEXITCODE -ne 0) { Fail "apply" }
Write-Host "`nIn game: coc SKY_TamrielRiverwoodSpawn and walk along the river: each part listed above has its own colour." -ForegroundColor Green
Write-Host "Undo: powershell -ExecutionPolicy Bypass -File tools\owner\river_flow_test.ps1 -Restore" -ForegroundColor Green
