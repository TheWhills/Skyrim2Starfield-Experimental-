# Light lab (2026-12-01, owner: "Do we need to create a small contained room, and try to light it and compare to a small
# lit room in Skyrim so we can stop rerunning large stuff for lighting"): one Skyrim room (Breezehome) built alone into
# S2SLightLab.esm once per lighting variant (scripts\interior\light_lab.py), with the Whiterun build's exposure and flame
# settings. No doors, NPCs, furniture or items. In game: coc FO4Port_Lab_old / FO4Port_Lab_rig2 / ... (one per variant).
#   powershell -ExecutionPolicy Bypass -File tools\owner\light_lab.ps1
#   powershell -ExecutionPolicy Bypass -File tools\owner\light_lab.ps1 -LightsOnly -Variants "rig:3,rig:4"
# -LightsOnly: only the variant cells, the plugin and the install (a lighting change; about a minute). Needs one full
# run first. Starfield must be closed for the install (checked, never stopped). Undo:
#   python -I scripts\deploy_starfield.py uninstall --starfield "D:\SteamLibrary\steamapps\common\Starfield" --plugin S2SLightLab.esm
param(
    [string]$Cell = "WhiterunBreezehome",
    [string]$Variants = "old,rig:2,rig:4,rig:8",
    [string]$Plugin = "S2SLightLab.esm",
    [string]$Work = "C:\Modding\work\s2s\light_lab",
    [string]$SKY = "C:\Games\Steam\steamapps\common\Skyrim Special Edition\Data",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [string]$Texconv = "C:\Modding\tools\texconv.exe",
    [switch]$LightsOnly,
    # 2026-12-01 (owner: "Yes, measure it"): also the light falloff calibration cells, FO4Port_S2SLightCalib (Starfield's
    # default falloff) and FO4Port_S2SLightCalibFlat (the converted lights' flat settings); shots: scripts\game\calib_shot.ps1
    [switch]$Calib,
    # 2026-12-01 (owner: "Run the study"): the light study cell FO4Port_S2SLightStudy (spotlights, aiming, per-placement
    # overrides); shots: scripts\game\calib_shot.ps1 -Cell FO4Port_S2SLightStudy, then light_calib.py analyze --study
    [switch]$Study,
    [int]$StudyRound = 1,
    [switch]$Spread,
    # 2026-12-02: the spread room's pad set, shape (2026-12-01) or flags (LIGH flag candidates for no inverse square)
    [string]$SpreadPads = "shape",
    [switch]$NoInstall,
    # 2026-12-02 (owner: "It should become Skyrims Lux but let's make it reversible"): a lighting mod's interiors laid
    # over Skyrim.esm's (SkyLightTwin overlay JSON, fo4sf.lightoverlay); empty = vanilla. Use its own -Work folder, so
    # the vanilla lab stays as it is. Changing it needs a full run (the export), not -LightsOnly.
    [string]$LightingOverlay = "",
    # the Whiterun build's (riverwood_doors.ps1) defaults, so a variant here looks as it would there
    [double]$AmbientScale = 75,
    [double]$ExposureMin = 4,
    [double]$ExposureMax = 4,
    [double]$ExposureCompensation = 0.5,
    [double]$ExposureBrightness = 0.75,
    [double]$MeterDarks = 90,
    [double]$MeterBrights = 3,
    [double]$AdaptSpeed = 0.1,
    [string]$FlameStyle = "layered",
    [string]$CandleStyle = "soft",
    [double]$CandleExposure = 3
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
$env:PYTHONIOENCODING = "utf-8"
$inv = [cultureinfo]::InvariantCulture
$clock = [Diagnostics.Stopwatch]::StartNew()
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
function Step($t) { Write-Host ("`n== {0}  ({1:N0} s)" -f $t, $clock.Elapsed.TotalSeconds) -ForegroundColor Cyan }
if (-not (Test-Path $Texconv)) {
    $t = Get-ChildItem C:\Modding\tools -Recurse -Filter texconv*.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($t) { $Texconv = $t.FullName } else { Fail "texconv.exe not found (give -Texconv <path>)" }
}
$staging = Join-Path $Work "convert"
if ($LightsOnly -and -not (Test-Path (Join-Path $Work "exports\$Cell.json"))) { Fail "-LightsOnly needs one full run first" }
if (-not $LightsOnly) {
    Step "1. export $Cell (no doors to the outside)$(if ($LightingOverlay) { ', lighting overlay ' + $LightingOverlay })"
    $ovArgs = @(); if ($LightingOverlay) { $ovArgs = @("--lighting-overlay", $LightingOverlay) }
    & python -I scripts\interior\make_skyrim_interior.py batch --skyrim "$SKY\Skyrim.esm" --work $Work --cells $Cell `
        --ambient-scale $AmbientScale.ToString($inv) --exposure auto --starfield-esm "$SF\Data\Starfield.esm" `
        --exposure-min $ExposureMin.ToString($inv) --exposure-max $ExposureMax.ToString($inv) `
        --exposure-compensation $ExposureCompensation.ToString($inv) --exposure-brightness $ExposureBrightness.ToString($inv) `
        --meter-darks $MeterDarks.ToString($inv) --meter-brights $MeterBrights.ToString($inv) --adapt-speed $AdaptSpeed.ToString($inv) `
        @ovArgs
    if ($LASTEXITCODE -ne 0) { Fail "batch" }
    Step "2. convert its models (resumable)"
    & python -I scripts\terrain\make_skyrim_objects.py convert --work $Work --skyrim-data $SKY `
        --content-resources "$SF\Tools\ContentResources.zip" --texconv $Texconv --starfield-data "$SF\Data" --resume `
        --flame-style $FlameStyle --candle-style $CandleStyle --candle-exposure $CandleExposure.ToString($inv)
    if ($LASTEXITCODE -ne 0) { Fail "convert" }
}
Step "3. one cell per lighting variant: $Variants"
& python -I scripts\interior\light_lab.py make --work $Work --skyrim-data $SKY --cell $Cell --variants $Variants
if ($LASTEXITCODE -ne 0) { Fail "light_lab make" }
if ($Calib) {
    & python -I scripts\interior\light_calib.py make --work $Work
    if ($LASTEXITCODE -ne 0) { Fail "light_calib make" }
    & python -I scripts\interior\light_calib.py make --work $Work --flat
    if ($LASTEXITCODE -ne 0) { Fail "light_calib make --flat" }
}
if ($Spread) {
    & python -I scripts\interior\light_calib.py make --work $Work --spread --pads $SpreadPads
    if ($LASTEXITCODE -ne 0) { Fail "light_calib make --spread" }
}
if ($Study) {
    & python -I scripts\interior\light_calib.py make --work $Work --study --round $StudyRound
    if ($LASTEXITCODE -ne 0) { Fail "light_calib make --study" }
}
Step "4. $Plugin"
$env:STARFIELD_DATA = "$SF\Data"
$env:PLUGIN_NAME = $Plugin
& dotnet run --project dotnet\PluginSpike -- $staging (Join-Path $staging "manifest.json") ("@" + (Join-Path $Work "cells.txt"))
$rc = $LASTEXITCODE
Remove-Item Env:PLUGIN_NAME -ErrorAction SilentlyContinue
if ($rc -ne 0) { Fail "PluginSpike" }
if ($NoInstall) { Write-Host "built in $staging (not installed: -NoInstall)"; exit 0 }
Step "5. install $Plugin"
if (Get-Process Starfield -ErrorAction SilentlyContinue) { Fail "Starfield is running: close it, then run again with -LightsOnly" }
$manifest = [IO.Path]::GetFileNameWithoutExtension($Plugin) + ".deploy.json"
if (Test-Path "$SF\Data\$manifest") { & python -I scripts\deploy_starfield.py uninstall --starfield $SF --plugin $Plugin }
& python -I scripts\deploy_starfield.py install --staging $staging --starfield $SF --plugin $Plugin
if ($LASTEXITCODE -ne 0) { Fail "install" }
Write-Host ("`nlight lab built and installed in {0:N0} s. In game: coc FO4Port_Lab_<variant> ({1}); camera spots: {2}" -f `
    $clock.Elapsed.TotalSeconds, $Variants, (Join-Path $Work "lab_spots.json")) -ForegroundColor Green
