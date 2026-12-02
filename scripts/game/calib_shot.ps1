# Light calibration cell, from straight above (scripts\interior\light_calib.py analyze): coc into the cell, no-clip (tcl)
# so the player hangs in the air, up over the middle of the grid, the camera turned straight down, HUD hidden, a
# screenshot of the game window. Starfield running in plain gameplay, the console's achievements warning cleared.
#   calib_shot.ps1 -Cell FO4Port_S2SLightCalibFlat -Out C:\Modding\work\s2s\light_lab\calib_flat.png
# -Y: the pitch stops just short of straight down (2026-12-01: a 75 m view centred north of the grid), so the camera
# stands south of the middle
param([Parameter(Mandatory)][string]$Cell, [Parameter(Mandatory)][string]$Out, [double]$Height = 75, [double]$Y = -12, [double]$X = 0,
      [int]$CocWaitMs = 20000)
$ErrorActionPreference = "Stop"
$env:LEGACY = '1'
$here = $PSScriptRoot
$i = Join-Path $here 'input.ps1'
function Send($seq) {
    powershell -NoProfile -ExecutionPolicy Bypass -File $i -Seq $seq | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "input guard stopped (exit $LASTEXITCODE)" }
}
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'console_open.ps1') | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Starfield console not opened safely (code $LASTEXITCODE): nothing typed" }
Send "type:coc $Cell|key:enter|wait:400|key:grave|wait:$CocWaitMs"
$h = $Height.ToString("0.#", [cultureinfo]::InvariantCulture); $y = $Y.ToString("0.#", [cultureinfo]::InvariantCulture); $x = $X.ToString("0.#", [cultureinfo]::InvariantCulture)
Send ("key:grave|wait:900|type:tgm|key:enter|wait:300|type:tcl|key:enter|wait:300|type:player.setpos x $x|key:enter|wait:300|" +
      "type:player.setpos y $y|key:enter|wait:300|type:player.setpos z $h|key:enter|wait:300|type:player.setangle z 0|" +
      "key:enter|wait:300|type:tm|key:enter|wait:300|key:grave|wait:1500")
# straight down: small mouse steps (large ones are dropped), past the clamp
Send ((@('move:0,60|wait:30') * 60) + @('wait:3000') -join '|')
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public class CalibDpi { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
'@
[CalibDpi]::SetProcessDPIAware() | Out-Null
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
"shot $Out"
Send "key:grave|wait:900|type:tm|key:enter|wait:300|type:tcl|key:enter|wait:300|type:tgm|key:enter|wait:300|key:grave|wait:500"
