# Skyrim twin of calib_shot.ps1 (2026-12-01, owner: "Yes build it"): the Skyrim light twin cell (S2SLightTwin.esp,
# scripts\interior\light_calib.py make --twin) from straight above: coc (from the main menu or in game), god mode,
# no-clip, over the pad, looking straight down, a screenshot of the game window's client area. Skyrim's HUD stays on
# (with tm its console is invisible and gets out of step, 2026-12-01).
#   skyrim_calib_shot.ps1 -X -7000 -Out C:\...\twin_pad0.png [-Coc]   (positions in Skyrim units)
param([Parameter(Mandatory)][double]$X, [Parameter(Mandatory)][string]$Out, [double]$Y = -560, [double]$Height = 2380,
      [double]$Pitch = 89, [string]$Cell = "S2SLightTwin", [switch]$Coc, [int]$CocWaitMs = 20000, [int]$SettleMs = 3000)
$ErrorActionPreference = "Stop"
$env:LEGACY = '1'
$i = Join-Path $PSScriptRoot 'input.ps1'
$inv = [cultureinfo]::InvariantCulture
function Send($seq) {
    powershell -NoProfile -ExecutionPolicy Bypass -File $i -Proc SkyrimSE -Seq $seq | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "input guard stopped (exit $LASTEXITCODE): is Skyrim in front?" }
}
if ($Coc) {
    Send "key:grave|wait:900|type:coc $Cell|key:enter|wait:400|key:grave|wait:$CocWaitMs"
    Send "key:grave|wait:900|type:tgm|key:enter|wait:300|type:tcl|key:enter|wait:300|key:grave|wait:700"
}
$x = $X.ToString("0.#", $inv); $y = $Y.ToString("0.#", $inv); $z = $Height.ToString("0.#", $inv); $p = $Pitch.ToString("0.#", $inv)
Send ("key:grave|wait:900|type:player.setpos x $x|key:enter|wait:300|type:player.setpos y $y|key:enter|wait:300|" +
      "type:player.setpos z $z|key:enter|wait:300|type:player.setangle z 0|key:enter|wait:300|" +
      "type:player.setangle x $p|key:enter|wait:400|key:grave|wait:$SettleMs")
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public class SkyCalibWin {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [StructLayout(LayoutKind.Sequential)] public struct PT { public int X, Y; }
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref PT p);
}
'@
[SkyCalibWin]::SetProcessDPIAware() | Out-Null
$hw = (Get-Process SkyrimSE | Select-Object -First 1).MainWindowHandle
$r = New-Object SkyCalibWin+RECT; [SkyCalibWin]::GetClientRect($hw, [ref]$r) | Out-Null
$pt = New-Object SkyCalibWin+PT; [SkyCalibWin]::ClientToScreen($hw, [ref]$pt) | Out-Null
$bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($pt.X, $pt.Y, 0, 0, $bmp.Size)
New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
"shot $Out"
