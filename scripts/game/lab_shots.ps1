# Light lab screenshots (scripts\interior\light_lab.py): the same camera spots in each lab cell, or in Skyrim's own room,
# saved as <Out>\<Tag>_<spot>.png for `light_lab.py measure`.
#   Starfield:  lab_shots.ps1 -Spots <lab work>\lab_spots.json -Out <dir> -Cell FO4Port_Lab_rig4 -Tag rig4
#   Skyrim:     lab_shots.ps1 -Game Skyrim -Spots <lab work>\lab_spots.json -Out <dir> -Cell WhiterunBreezehome -Tag skyrim
# The game must be running (borderless) in plain gameplay or, for Skyrim, at the main menu. The HUD is hidden (tm) for
# the shots and shown again at the end. Positions: Starfield takes metres, Skyrim units (x 70). Each spot: setpos, the
# heading, the camera levelled, LabWaitMs to settle (lights fade in, the exposure is fixed), a screenshot.
param(
    [ValidateSet("Starfield", "Skyrim")][string]$Game = "Starfield",
    [Parameter(Mandatory)][string]$Spots,
    [Parameter(Mandatory)][string]$Out,
    [Parameter(Mandatory)][string]$Cell,
    [Parameter(Mandatory)][string]$Tag,
    [int]$CocWaitMs = 20000,
    [int]$LabWaitMs = 3000,
    [string]$Only = ""            # spot names, comma separated (default: all)
)
$ErrorActionPreference = "Stop"
$env:LEGACY = '1'
$here = $PSScriptRoot
$i = Join-Path $here 'input.ps1'
$shot = Join-Path $here 'shot.ps1'
$proc = $(if ($Game -eq "Skyrim") { "SkyrimSE" } else { "Starfield" })
$scale = $(if ($Game -eq "Skyrim") { 70.0 } else { 1.0 })
$inv = [cultureinfo]::InvariantCulture
New-Item -ItemType Directory -Force $Out | Out-Null
function Send($seq) {
    powershell -NoProfile -ExecutionPolicy Bypass -File $i -Proc $proc -Seq $seq | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "input guard stopped (exit $LASTEXITCODE): is $proc in front?" }
}
$data = Get-Content $Spots -Raw | ConvertFrom-Json
$list = @($data.spots)
if ($Only) { $want = $Only.Split(','); $list = @($list | Where-Object { $want -contains $_.name }) }
if ($Game -eq "Starfield") {
    powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'console_open.ps1') | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Starfield console not opened safely (code $LASTEXITCODE): nothing typed" }
    Send "type:coc $Cell|key:enter|wait:400|key:grave|wait:$CocWaitMs"
} else {
    Send "key:grave|wait:900|type:coc $Cell|key:enter|wait:400|key:grave|wait:$CocWaitMs"
}
Send "key:grave|wait:900|type:tgm|key:enter|wait:300|type:tm|key:enter|wait:300|key:grave|wait:700"
foreach ($s in $list) {
    $x = ($s.x * $scale).ToString("0.##", $inv); $y = ($s.y * $scale).ToString("0.##", $inv)
    $z = (($s.z + 0.1) * $scale).ToString("0.##", $inv); $h = ([double]$s.heading).ToString("0.#", $inv)
    Send ("key:grave|wait:900|type:player.setpos x $x|key:enter|wait:300|type:player.setpos y $y|key:enter|wait:300|" +
          "type:player.setpos z $z|key:enter|wait:300|type:player.setangle z $h|key:enter|wait:300|" +
          "type:player.setangle x 0|key:enter|wait:400|key:grave|wait:1200")
    if ($Game -eq "Starfield") {
        # setangle x turns the actor, not the first-person camera's own pitch (route_run.ps1): look fully up, then down
        # the calibrated amount to level
        Send 'move:0,-2500|wait:250|move:0,-2500|wait:300|move:0,700|wait:500'
    }
    Start-Sleep -Milliseconds $LabWaitMs
    $png = Join-Path $Out ("{0}_{1}.png" -f $Tag, $s.name)
    powershell -NoProfile -ExecutionPolicy Bypass -File $shot -Out $png | Out-Null
    "shot $png"
}
Send "key:grave|wait:900|type:tm|key:enter|wait:300|type:tgm|key:enter|wait:300|key:grave|wait:500"
