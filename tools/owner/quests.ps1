# Skyrim quests for Starfield (2026-12-14, docs\quests\README.md): converts the quests named into SkyrimQuests.esm with
# their scripts and voices, plays them through offline, and puts the result into the MO2 mod folder "S2S Quests". Then
# enable "S2S Quests" and SkyrimQuests.esm in MO2, below FO4Port.esm. Starfield must be closed.
#   powershell -ExecutionPolicy Bypass -File tools\owner\quests.ps1
#   ... -Quest FreeformRiverwood01,<another>    ... -NoInstall (only <Work>\out)
#   ... -Objects SkyrimBleakFalls.esm: that dungeon's gates, levers, pull chains and puzzle pillars move (docs\quests\README.md)
#   ... -EveryQuest -Work "D:\S2S Quest Check": all quests with objectives, silent and asleep, for the quick check in the
#       hidden copy (scripts\harness\quest_check.py). Never installed.
param(
    [string[]]$Quest = @("FreeformRiverwood01"),
    [string]$Sky = "C:\Games\Steam\steamapps\common\Skyrim Special Edition\Data",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [string]$Mods = "$env:LOCALAPPDATA\ModOrganizer\Starfield\mods",
    [string]$S2S = "C:\Modding\work\s2s",                # the town builds' work folders (their source_map.json)
    [string]$Work = "C:\Modding\work\s2s\quests",
    [string]$Wwise = "C:\Audiokinetic\Wwise_2021.1.14.8108\Authoring\x64\Release\bin\WwiseConsole.exe",
    [string]$Objects = "",                                # a town plugin whose moving objects come along
    [string]$Calumi = "$env:USERPROFILE\Modding\sf_animation_io\sf_animation_io-master\CALUMI.Animation.dll",
    [switch]$NoInstall,
    [switch]$EveryQuest,
    [switch]$Force                                        # install even when a quest cannot be played through
)
$ErrorActionPreference = "Stop"
if ($EveryQuest) { $NoInstall = $true; $Force = $true }
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
if (-not $NoInstall -and (Get-Process Starfield -ErrorAction SilentlyContinue)) { Fail "close Starfield first" }
$face = "$Mods\S2S Face Test\S2SFaceTest.esm"
foreach ($p in "$Sky\Skyrim.esm", "$Sky\Source\Scripts", "$SF\Data\Starfield.esm", $face) {
    if (-not (Test-Path $p)) { Fail "missing $p" }
}
# every town installed: FO4Port.esm (Riverwood) and Skyrim<Town>.esm, in the game's Data folder or an MO2 mod
$towns = @()
foreach ($d in Get-ChildItem $S2S -Directory | Where-Object { $_.Name -in "riverwood_doors", "bleak_falls" -or $_.Name -like "*_interiors" }) {
    $map = "$($d.FullName)\convert\source_map.json"
    $esm = Get-ChildItem "$($d.FullName)\convert" -Filter *.esm -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $esm -or -not (Test-Path $map)) { continue }
    $at = @("$SF\Data\$($esm.Name)") + @(Get-ChildItem $Mods -Directory | ForEach-Object { "$($_.FullName)\$($esm.Name)" }) |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($at) { $towns += @("--town", "$at|$($d.FullName)\convert") }
}
# Skyrim's weapons and clothes, for rewards (a plugin only becomes a master when something of it is used)
foreach ($p in "$Mods\S2S Skyrim Weapons\S2SSkyrimWeapons.esm", "$Mods\S2S Clothes\S2SClothes.esm") {
    if (Test-Path $p) { $towns += @("--items", $p) }
}
if (-not $towns) { Fail "no town plugin installed (tools\owner\riverwood_doors.ps1 first)" }
Write-Host "towns: $(@($towns -eq '--town').Count)"
$ff = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ff) {
    $ff = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
}
$voice = @()
if ($EveryQuest) { }
elseif ($ff -and (Test-Path $Wwise)) { $voice = @("--ffmpeg", $ff, "--wwise", $Wwise, "--lips") }
else { Write-Host "no ffmpeg / Wwise found: lines not converted before stay silent" -ForegroundColor Yellow }
$out = if ($NoInstall) { "$Work\out" } else { "$Mods\S2S Quests" }
$a = @("scripts\quests\convert_quest.py", "--skyrim-data", $Sky, "--starfield", $SF, "--face", $face, "--work", $Work,
       "--out", $out) + $towns + $voice
if ($EveryQuest) { $a += @("--every-quest", "--asleep") } else { foreach ($q in $Quest) { $a += @("--quest", $q) } }
if ($Objects) {
    if (-not (Test-Path $Calumi)) { Fail "missing $Calumi (writes the animations)" }
    $a += @("--objects", $Objects, "--calumi", $Calumi)
}
if ($Force) { $a += "--force" }
python @a
if ($LASTEXITCODE -ne 0) { Fail "see the lines above and $Work\report.json" }
if (-not $NoInstall) { Write-Host "enable 'S2S Quests' and SkyrimQuests.esm in MO2, below FO4Port.esm" -ForegroundColor Green }
