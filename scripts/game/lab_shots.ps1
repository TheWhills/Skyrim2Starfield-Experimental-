# Light lab screenshots (scripts\interior\light_lab.py): the same camera spots in each lab cell, or in Skyrim's own room,
# saved as <Out>\<Tag>_<spot>.png for `light_lab.py measure`.
#   Starfield:  lab_shots.ps1 -Spots <lab work>\lab_spots.json -Out <dir> -Cell FO4Port_Lab_rig4 -Tag rig4
#   Skyrim:     lab_shots.ps1 -Game Skyrim -Spots <lab work>\lab_spots.json -Out <dir> -Cell WhiterunBreezehome -Tag skyrim
# The game must be running (borderless) in plain gameplay or, for Skyrim, at the main menu. Starfield: the helmet
# flashlight off (hold F; owner 2026-12-01: "the helmet flashlight is on" - its blue-white pools were in the shots), and
# the console's achievements warning cleared once per session (it swallows the first command). The HUD is hidden (tm) for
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
$proc = $(if ($Game -eq "Skyrim") { "SkyrimSE" } else { "Starfield" })
$scale = $(if ($Game -eq "Skyrim") { 70.0 } else { 1.0 })
$inv = [cultureinfo]::InvariantCulture
New-Item -ItemType Directory -Force $Out | Out-Null
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public class LabWin {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [StructLayout(LayoutKind.Sequential)] public struct PT { public int X, Y; }
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref PT p);
}
'@
[LabWin]::SetProcessDPIAware() | Out-Null
function Capture($png) {
    # the game window's client area at its own resolution (a window smaller than the screen: no desktop in the shot)
    $hw = (Get-Process $proc | Select-Object -First 1).MainWindowHandle
    $r = New-Object LabWin+RECT; [LabWin]::GetClientRect($hw, [ref]$r) | Out-Null
    $p = New-Object LabWin+PT; [LabWin]::ClientToScreen($hw, [ref]$p) | Out-Null
    $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($p.X, $p.Y, 0, 0, $bmp.Size)
    $bmp.Save($png, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
}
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
# Starfield: the HUD hidden (tm) for the shots; Skyrim's HUD is a compass the measurement crops off, and its console
# is invisible while menus are hidden (tm), which left it out of step (2026-12-01): kept on there
$tm = $(if ($Game -eq "Starfield") { "type:tm|key:enter|wait:300|" } else { "" })
Send "key:grave|wait:900|type:tgm|key:enter|wait:300|$($tm)key:grave|wait:700"
foreach ($s in $list) {
    $x = ($s.x * $scale).ToString("0.##", $inv); $y = ($s.y * $scale).ToString("0.##", $inv)
    $z = (($s.z + 0.1) * $scale).ToString("0.##", $inv); $h = ([double]$s.heading).ToString("0.#", $inv)
    Send ("key:grave|wait:900|type:player.setpos x $x|key:enter|wait:300|type:player.setpos y $y|key:enter|wait:300|" +
          "type:player.setpos z $z|key:enter|wait:300|type:player.setangle z $h|key:enter|wait:300|" +
          "type:player.setangle x 0|key:enter|wait:400|key:grave|wait:1200")
    if ($Game -eq "Starfield") {
        # setangle x does not move the first-person camera's pitch; big mouse moves are dropped (2026-12-01: -2500 did
        # nothing), small ones are not: 30 x 60 up (clamps at the top), then 7 x 60 down = level (calibrated in game)
        Send ((@('move:0,-60|wait:30') * 30) + @('wait:300') + (@('move:0,60|wait:40') * 7) + @('wait:500') -join '|')
    }
    Start-Sleep -Milliseconds $LabWaitMs
    $png = Join-Path $Out ("{0}_{1}.png" -f $Tag, $s.name)
    Capture $png
    if ($Game -eq "Starfield") {
        # the helmet flashlight (owner 2026-12-01: "the helmet flashlight is on"; something in a run turns it on): a
        # second shot with it toggled (hold F), toggled back after; the flashlight only adds light, so the shot whose
        # middle is darker is the one without it
        $alt = $png -replace '\.png$', '_alt.png'
        Send 'hold:f,1200|wait:1500'
        Capture $alt
        Send 'hold:f,1200|wait:1200'
        $keep = & python -c "import sys,numpy as n;from PIL import Image;m=lambda f:n.asarray(Image.open(f).convert('L'),float);a,b=m(sys.argv[1]),m(sys.argv[2]);h,w=a.shape;c=lambda x:x[h//4:3*h//4,w//3:2*w//3].mean();print('alt' if c(b)<c(a) else 'main')" $png $alt
        if ("$keep".Trim() -eq 'alt') { Move-Item -Force $alt $png; "  (flashlight was on: kept the shot without it)" } else { Remove-Item $alt }
    }
    "shot $png"
}
Send "key:grave|wait:900|$($tm)type:tgm|key:enter|wait:300|key:grave|wait:500"
