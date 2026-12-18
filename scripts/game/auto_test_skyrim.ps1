<#
Skyrim SE side of the dragon comparison (owner, 2026-12-18: "maybe we need to go in and trace a skyrims dragon behavior
in game so you can compare, because im not sure you fully know how a skryim dragon acts"). Same shape as
auto_test.ps1 (Starfield), no keystrokes:

  1. writes S2SDragonTrace_auto.ini next to the plugin's log (Documents\My Games\Skyrim Special Edition\SKSE), so the
     S2SDragonTrace SKSE plugin, at the main menu, runs `cow Tamriel 4 -2` (the Whiterun plain, the cell of the
     Starfield test spot) and, -Delay s after that loading screen closes, `tgm` and `player.placeatme <Spawn>`;
  2. starts Skyrim through MO2 (SKSE, profile -Profile: a clean profile with only SKSE, Address Library, Crash
     Logger and S2S Dragon Trace, so no mod changes the dragon);
  3. watches -Secs seconds after the spawn (or until the game closes);
  4. copies the logs into C:\Modding\work\s2s\tests\<date>_skyrim_<tag>\ and writes summary.txt (fly states over time,
     distance / height from the player, every animation event, crash log);
  5. closes the Skyrim it started (unless -Keep) and renames the ini to .off.

  powershell -ExecutionPolicy Bypass -File scripts\game\auto_test_skyrim.ps1 -Tag dragon01
#>
param(
    [Parameter(Mandatory = $true)][string]$Tag,
    [string]$Spawn = '0001CA03',        # EncDragon01Fire (Skyrim.esm): the ordinary fire dragon, combat style csDragon
    [string]$Go = 'cow Tamriel 4 -2',
    [string]$Profile = 'S2S Dragon Trace',
    [int]$Distance = 1750,              # spawn distance in units (25 m)
    [int]$Delay = 8,                    # seconds after the loading screen before the spawn
    [int]$Clear = 300,                  # metres: other actors this close to the player are disabled (run 6: guards
                                        # joined and killed the dragon in 93 s); 0 = leave them
    [int]$Fight = 0,                    # 1: `startcombat player` on the dragon 2 s after the spawn (run 8: no target
                                        # for 246 s)
    [int]$Aggression = 2,               # the spawned dragon's Aggression (2 = very aggressive: alone with the player
                                        # it never attacked at its own 1, run 7); -1 = leave it
    [int]$Secs = 240,
    [int]$LoadTimeout = 300,
    [switch]$Keep
)
$ErrorActionPreference = 'Stop'
$docs = Join-Path $env:USERPROFILE 'Documents\My Games\Skyrim Special Edition'
$skse = Join-Path $docs 'SKSE'
$log = Join-Path $skse 'S2SDragonTrace.log'
$ini = Join-Path $skse 'S2SDragonTrace_auto.ini'
$out = Join-Path 'C:\Modding\work\s2s\tests' ((Get-Date -Format 'yyyy-MM-dd_HHmm') + "_skyrim_$Tag")

if (Get-Process SkyrimSE -ErrorAction SilentlyContinue) { throw 'Skyrim is running: close it first' }
# an open MO2 takes the shortcut itself: fine if it is the Skyrim instance with the test profile selected
$open = Get-Process ModOrganizer -ErrorAction SilentlyContinue
if ($open) {
    $sel = Select-String -Path (Join-Path $env:LOCALAPPDATA 'ModOrganizer\Skyrim Special Edition\ModOrganizer.ini') -Pattern 'selected_profile=@ByteArray\((.*)\)'
    if (-not ($open | Where-Object { $_.MainWindowTitle -like 'Skyrim Special Edition*Mod Organizer*' }) -or $sel.Matches[0].Groups[1].Value -ne $Profile) {
        throw "Mod Organizer is open but not on Skyrim with profile '$Profile': close it or switch it first" }
}
New-Item -ItemType Directory -Force $out | Out-Null
@"
; S2S dragon trace auto test ($Tag): written by scripts/game/auto_test_skyrim.ps1, renamed to .off when the test ends
go=$Go
spawn=$Spawn
delay=$Delay
distance=$Distance
clear=$Clear
fight=$Fight
aggression=$Aggression
"@ | Set-Content -Encoding ascii $ini

$events = [System.Collections.Generic.List[string]]::new()
function Note([string]$what) { $line = "$(Get-Date -Format 'HH:mm:ss') $what"; $events.Add($line); Write-Host $line }

$sk = $null
try {
    $mo = Start-Process 'C:\Modding\MO2\ModOrganizer.exe' -ArgumentList '-p', "`"$Profile`"", '"moshortcut://Skyrim Special Edition:SKSE"' -PassThru
    $deadline = (Get-Date).AddSeconds(150)
    while (-not $sk -and (Get-Date) -lt $deadline) { Start-Sleep 2; $sk = Get-Process SkyrimSE -ErrorAction SilentlyContinue | Select-Object -First 1 }
    if (-not $sk) { throw 'Skyrim did not start' }
    Note "started (pid $($sk.Id))"

    $spawned = $null; $start = $sk.StartTime
    while ($true) {
        Start-Sleep 2
        if ($sk.HasExited -or -not (Get-Process -Id $sk.Id -ErrorAction SilentlyContinue)) { Note 'Skyrim CLOSED'; break }
        if (-not $spawned) {
            if ((Test-Path $log) -and (Get-Item $log).LastWriteTime -gt $start -and
                (Select-String -Path $log -Pattern 'tracking ' -SimpleMatch -Quiet)) { $spawned = Get-Date; Note 'dragon seen' }
            elseif (((Get-Date) - $start).TotalSeconds -gt $LoadTimeout) { Note "no dragon after $LoadTimeout s"; break }
        } elseif (((Get-Date) - $spawned).TotalSeconds -ge $Secs) { Note "watched $Secs s"; break }
    }
} finally {
    if (Test-Path $ini) { Move-Item -Force $ini "$ini.off" }
    if ($sk -and -not $Keep -and -not $sk.HasExited) { Stop-Process -Id $sk.Id; Start-Sleep 5; Note 'closed the test game' }
    if ($mo -and -not $Keep -and (Get-Process -Id $mo.Id -ErrorAction SilentlyContinue)) { Stop-Process -Id $mo.Id; Note 'closed the MO2 it started' }

    if (Test-Path $log) { Copy-Item $log $out }
    Get-ChildItem $skse -Filter 'crash-*.log' -ErrorAction SilentlyContinue | Where-Object { $sk -and $_.LastWriteTime -gt $sk.StartTime } |
        Copy-Item -Destination $out
    $sum = [System.Collections.Generic.List[string]]::new()
    $sum.Add("Skyrim dragon trace $Tag, spawn $Spawn after '$Go', profile '$Profile', watch $Secs s"); $sum.Add('')
    $sum.AddRange($events); $sum.Add('')
    $crash = Get-ChildItem $out -Filter 'crash-*.log'
    if ($crash) { $sum.Add("CRASH: $($crash.Name -join ', ')"); Get-Content $crash[0].FullName -TotalCount 40 | ForEach-Object { $sum.Add('  ' + $_) } }
    $l = Join-Path $out 'S2SDragonTrace.log'
    if (Test-Path $l) {
        $lines = Get-Content $l
        $sum.Add('setup:'); $lines | Where-Object { $_ -match 'loaded|auto test|console:|menu:|tracking|logged' } | ForEach-Object { $sum.Add('  ' + $_) }
        # once-a-second lines: fly state runs, distance and height ranges
        $rows = foreach ($x in $lines) {
            if ($x -match ' t ([\d.]+) \| pos .* \| dist ([\d.]+) m flat ([\d.]+) m up ([-\d.]+) m \| speed ([\d.]+) m/s \| fly (\d) \| combat (\d)') {
                [pscustomobject]@{ t = [double]$Matches[1]; dist = [double]$Matches[2]; flat = [double]$Matches[3]; up = [double]$Matches[4]
                                   speed = [double]$Matches[5]; fly = [int]$Matches[6]; combat = [int]$Matches[7] } } }
        if ($rows) {
            $sum.Add(''); $sum.Add('fly states (0 none/ground, 1 take-off, 2 cruising, 3 hovering, 4 landing, 5 perching, 6 action):')
            $run = $null
            foreach ($r in $rows) {
                if (-not $run -or $run.fly -ne $r.fly) { if ($run) { $sum.Add(('  t {0,6:N0}-{1,4:N0} s  fly {2}  dist {3:N0}-{4:N0} m  up {5:N0}..{6:N0} m' -f $run.t0, $run.t1, $run.fly, $run.dmin, $run.dmax, $run.umin, $run.umax)) }
                             $run = [pscustomobject]@{ fly = $r.fly; t0 = $r.t; t1 = $r.t; dmin = $r.dist; dmax = $r.dist; umin = $r.up; umax = $r.up } }
                else { $run.t1 = $r.t; $run.dmin = [math]::Min($run.dmin, $r.dist); $run.dmax = [math]::Max($run.dmax, $r.dist)
                       $run.umin = [math]::Min($run.umin, $r.up); $run.umax = [math]::Max($run.umax, $r.up) }
            }
            if ($run) { $sum.Add(('  t {0,6:N0}-{1,4:N0} s  fly {2}  dist {3:N0}-{4:N0} m  up {5:N0}..{6:N0} m' -f $run.t0, $run.t1, $run.fly, $run.dmin, $run.dmax, $run.umin, $run.umax)) }
            $sum.Add(''); $sum.Add('seconds per fly state:')
            $rows | Group-Object fly | Sort-Object Name | ForEach-Object { $sum.Add("  fly $($_.Name): $($_.Count) s, closest $(($_.Group | Measure-Object dist -Minimum).Minimum) m") }
        }
        $sum.Add(''); $sum.Add('animation events (graph -> = the graph sent it, to graph <- = the AI / engine asked for it), counts:')
        $lines | ForEach-Object { if ($_ -match '(graph -> \S+ \S+|to graph <- \S+ -> \S+)') { $Matches[1] -replace 'graph -> \S+ ', 'graph -> ' } } |
            Group-Object | Sort-Object Count -Descending | ForEach-Object { $sum.Add(('  {0,5}  {1}' -f $_.Count, $_.Name)) }
    }
    $sum | Set-Content -Encoding utf8 (Join-Path $out 'summary.txt')
    Write-Host "logs and summary: $out"
}
