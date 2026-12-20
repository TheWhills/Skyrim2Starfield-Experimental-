<#
In-game creature test with no keystrokes (owner, 2026-12-17: "we need a faster way of testing").

Console Command Runner (an installed SFSE plugin) runs the commands: when the game's data has loaded (the main menu
is already up by then, and its open event comes before any plugin listens: run 1, 2026-12-17) it loads the test save,
and when that loading screen closes it raises the player's health and spawns the creature by the player. So a
window that pops up in front of the game can't break the run, and nothing types into the game. This script:
  1. writes that config into the S2S Probe mod (a test-only mod) as S2S_AutoTest.toml;
  2. starts Starfield through MO2;
  3. watches the game for -Secs seconds after the spawn (or until it closes), noting when each step happened; when
     the player falls through the ground in the first -FallWindow seconds, closes the game and starts it again;
  4. copies every log the test needs into C:\Modding\work\s2s\tests\<date>_<tag>\ and writes summary.txt there;
  5. closes the Starfield it started (unless -Keep) and turns the config off again (renamed to .off).

Make the save once: at the test spot, console  save S2SDragonTest  (done 2026-12-17 on the plain by Whiterun).

  powershell -ExecutionPolicy Bypass -File scripts\game\auto_test.ps1 -Tag dragon_v2
#>
param(
    [Parameter(Mandatory = $true)][string]$Tag,
    [string]$Spawn = '1700081B',            # base form to place (the converted dragon)
    [string]$Save = 'S2SDragonTest',
    [string]$Coc = '',                      # start in this cell from the main menu instead of loading $Save
                                            # (e.g. SKY_TamrielRiverwoodSpawn: Riverwood, where the exterior has navmesh)
    [int]$Secs = 180,                       # how long to watch after the spawn
    [int]$LoadTimeout = 300,                # from launch to the spawn
    [switch]$Keep,                          # leave the game running at the end
    [int]$Tries = 2,                        # launches when the player falls through the ground right after the load
    [int]$FallWindow = 20,                  # seconds after the spawn in which such a fall restarts the run
    [double]$FallLimit = 20,                # metres of drop that count as a fall
    [switch]$AllowProbeOverride,            # a test variant: S2SProbe.esm overrides S2SCreatures.esm records on
                                            # purpose (noted in summary.txt); without it a stale probe stops the run
    [switch]$FallGuard                      # run 'tcl' after the load (the player fell through the ground in 2 of 6
                                            # runs). Off by default: with tcl on, the spawned dragon's controller
                                            # never ran its flight step and it never moved (all 4 tcl runs, every
                                            # run without it moved; 2026-12-17)
)
$ErrorActionPreference = 'Stop'
$mods = Join-Path $env:LOCALAPPDATA 'ModOrganizer\Starfield\mods'
$ccrDir = Join-Path $mods 'S2S Probe\SFSE\Plugins\ConsoleCommandRunner'
$toml = Join-Path $ccrDir 'S2S_AutoTest.toml'
$docs = Join-Path $env:USERPROFILE 'Documents\My Games\Starfield'
$sfseLogs = Join-Path $docs 'SFSE\Logs'
$papyrus = Join-Path $docs 'Logs\Script\Papyrus.0.log'
$out = Join-Path 'C:\Modding\work\s2s\tests' ((Get-Date -Format 'yyyy-MM-dd_HHmm') + "_$Tag")

if (Get-Process Starfield -ErrorAction SilentlyContinue) { throw 'Starfield is running: close it first' }
# the probe plugin copies whole NPC / RACE records when built; a stale one masks every later build in game (2026-12-20:
# the 12-15 probe hid the dragon's speeds, flight radius and weapons for five days). Rebuild it with actor_probe.py.
$probeEsm = Join-Path $mods 'S2S Probe\S2SProbe.esm'
if (Test-Path $probeEsm) {
    python -I (Join-Path $PSScriptRoot 'actor_probe.py') --check $probeEsm --plugin (Join-Path $mods 'S2S Creatures\S2SCreatures.esm')
    if ($LASTEXITCODE -ne 0) {
        if (-not $AllowProbeOverride) { throw 'S2SProbe.esm no longer matches S2SCreatures.esm: rebuild it (scripts\game\actor_probe.py) first' }
        Write-Warning 'S2SProbe.esm overrides S2SCreatures.esm on purpose (-AllowProbeOverride): a test variant'
    }
}
if (-not $Coc -and -not (Test-Path (Join-Path $docs "Saves\$Save.sfs"))) { Write-Warning "no save $Save.sfs yet: LoadGame will fail" }
$startCmd = if ($Coc) { "coc $Coc" } else { "LoadGame $Save" }
New-Item -ItemType Directory -Force $out, $ccrDir | Out-Null

@"
# S2S auto test ($Tag): written by scripts/game/auto_test.ps1, renamed to .off when the test ends
[[Event]]
    EventType  = "DataLoaded"
    Commands   = ['$startCmd']

[[Event]]
    EventType  = "OnMenuOpenCloseEvent"
    asMenuName = "LoadingMenu"
    abOpening  = false
    Commands   = [$(if ($FallGuard) { "'tcl', " } else { '' })'player.setav health 100000', 'player.placeatme $Spawn 1 25 0']
"@ | Set-Content -Encoding ascii $toml

$events = [System.Collections.Generic.List[string]]::new()
function Note([string]$what) { $line = "$(Get-Date -Format 'HH:mm:ss') $what"; $events.Add($line); Write-Host $line }
if ($AllowProbeOverride) { Note 'test variant: S2SProbe.esm overrides S2SCreatures.esm records on purpose (-AllowProbeOverride)' }

# an open MO2 takes the moshortcut itself; one of another game's instance ignores it (2026-12-18: the Skyrim MO2 was
# open and Starfield never started)
$other = Get-Process ModOrganizer -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -and $_.MainWindowTitle -notlike 'Starfield*' }
if ($other) { throw "another MO2 instance is open ('$($other[0].MainWindowTitle)'): close it first" }
$sf = $null
# the player now and then falls through the ground within 2 s of the load (2026-12-17 .. 19: 4 of 46 runs, 616 m each,
# to the world's floor, then the game's rescue loading screen; the ground's collision is not ready yet). Console Command
# Runner has no delay, so the spawn cannot wait for it; instead a fall in the first $FallWindow s closes the game and
# starts it again, up to $Tries launches, before any of the dragon's logs count.
function PlayerFell([datetime]$since) {
    if (-not (Test-Path $papyrus) -or (Get-Item $papyrus).LastWriteTime -lt $since) { return $null }
    $pz = @(Select-String -Path $papyrus -Pattern ' pos \S+ \S+ (\S+) dist \S+ up (\S+)' |
            ForEach-Object { [double]$_.Matches[0].Groups[1].Value - [double]$_.Matches[0].Groups[2].Value })
    if ($pz.Count -lt 2) { return $null }
    $drop = $pz[0] - ($pz | Measure-Object -Minimum).Minimum
    if ($drop -gt $FallLimit) { return $drop }
    return $null
}
try {
  for ($try = 1; $try -le $Tries; $try++) {
    $retry = $false
    if ($try -gt 1) { @(Get-Content "$toml.off") | Set-Content -Encoding ascii $toml }   # the config, on again
    Start-Process 'C:\Modding\MO2\ModOrganizer.exe' -ArgumentList 'moshortcut://Starfield:sfse_loader'
    $sf = $null
    $deadline = (Get-Date).AddSeconds(150)
    while (-not $sf -and (Get-Date) -lt $deadline) { Start-Sleep 2; $sf = Get-Process Starfield -ErrorAction SilentlyContinue | Select-Object -First 1 }
    if (-not $sf) { throw 'Starfield did not start' }
    Note "started (pid $($sf.Id))$(if ($try -gt 1) { " - launch $try" })"

    $spawned = $null; $closed = $null; $start = $sf.StartTime
    while ($true) {
        Start-Sleep 2
        if ($sf.HasExited -or -not (Get-Process -Id $sf.Id -ErrorAction SilentlyContinue)) { $closed = Get-Date; Note 'Starfield CLOSED'; break }
        if (-not $spawned) {
            $beh = Join-Path $sfseLogs 'S2SBehavior.log'
            # only this run's logs: the game rotates Papyrus.0.log and rewrites S2SBehavior.log when it starts
            $probe = (Test-Path $papyrus) -and (Get-Item $papyrus).LastWriteTime -gt $start -and
                     (Select-String -Path $papyrus -Pattern 'S2SProbe' -SimpleMatch -Quiet)
            $stepped = (Test-Path $beh) -and (Get-Item $beh).LastWriteTime -gt $start -and
                       (Select-String -Path $beh -Pattern 'first step' -SimpleMatch -Quiet)
            if ($probe -or $stepped) { $spawned = Get-Date; Note "creature seen (probe $probe, S2SBehavior $stepped)" }
            elseif (((Get-Date) - $start).TotalSeconds -gt $LoadTimeout) { Note "no creature after $LoadTimeout s"; break }
        } elseif (((Get-Date) - $spawned).TotalSeconds -le $FallWindow) {
            $fell = PlayerFell $start
            if ($fell -and $try -lt $Tries) {
                Note ('player fell through the ground ({0:N0} m) right after the load: closing the game and starting again' -f $fell)
                Move-Item -Force $toml "$toml.off"
                Stop-Process -Id $sf.Id; $sf.WaitForExit(30000) | Out-Null; Start-Sleep 5
                $retry = $true; break
            }
        } elseif (((Get-Date) - $spawned).TotalSeconds -ge $Secs) { Note "watched $Secs s"; break }
    }
    if (-not $retry) { break }
  }
} finally {
    if (Test-Path $toml) { Move-Item -Force $toml "$toml.off" }
    if ($sf -and -not $Keep -and -not $sf.HasExited) { Stop-Process -Id $sf.Id; Start-Sleep 5; Note 'closed the test game' }

    foreach ($f in 'S2SBehavior.log', 'S2SCrashLog.log', 'S2SFlight.log', 'S2SFlightDiag.log', 'S2SCombat.log', 'S2SFrameRate.log', 'S2SFlightEvents.log', 'ConsoleCommandRunner.log', 'sfse.txt') {
        $p = Join-Path $sfseLogs $f
        if ((Test-Path $p) -and (Get-Item $p).LastWriteTime -gt (Get-Date).AddMinutes(-60)) { Copy-Item $p $out }
    }
    if (Test-Path $papyrus) { Select-String -Path $papyrus -Pattern 'S2SProbe' -SimpleMatch | ForEach-Object Line | Set-Content -Encoding utf8 (Join-Path $out 'probe.txt') }

    $sum = [System.Collections.Generic.List[string]]::new()
    $sum.Add("auto test $Tag, spawn $Spawn $(if ($Coc) { "after coc $Coc" } else { "from save $Save" }), watch $Secs s"); $sum.Add('')
    $sum.AddRange($events); $sum.Add('')
    $menus = Join-Path $out 'S2SCombat.log'
    if (Test-Path $menus) { $sum.Add('menus:'); Select-String -Path $menus -Pattern "menu: '(MainMenu|LoadingMenu|HUDMenu)'" | ForEach-Object { $sum.Add('  ' + $_.Line) } }
    $c = Join-Path $out 'S2SCrashLog.log'
    if (Test-Path $c) { $sum.Add('crash log:'); Get-Content $c | Select-Object -First 80 | ForEach-Object { $sum.Add('  ' + $_) } }
    $b = Join-Path $out 'S2SBehavior.log'
    if (Test-Path $b) { $sum.Add('S2SBehavior (last 25):'); Get-Content $b | Where-Object { $_ -notmatch 'FHookStore' } | Select-Object -Last 25 | ForEach-Object { $sum.Add('  ' + $_) } }
    $pr = Join-Path $out 'probe.txt'
    if (Test-Path $pr) { $l = Get-Content $pr; $sum.Add("probe: $($l.Count) lines, first 10 and last 10:"); $l | Select-Object -First 10 | ForEach-Object { $sum.Add('  ' + $_) }; $l | Select-Object -Last 10 | ForEach-Object { $sum.Add('  ' + $_) } }
    $r = Join-Path $out 'ConsoleCommandRunner.log'
    if (Test-Path $r) { $sum.Add('console commands:'); Get-Content $r | Select-Object -Last 8 | ForEach-Object { $sum.Add('  ' + $_) } }
    # a spoiled run says so at the top: a loading screen after the game was entered (2026-12-17 14:37: the player fell
    # through the ground 0.5 s after the load, 620 m in 12 s, then a loading screen), or the player falling
    $spoiled = @()
    if (Test-Path $menus) {
        $m = @(Select-String -Path $menus -Pattern "menu: '(LoadingMenu|HUDMenu)' opened" | ForEach-Object { $_.Line })
        $hud = [array]::FindIndex([string[]]$m, [Predicate[string]]{ param($x) $x -match 'HUDMenu' })
        if ($hud -ge 0) { $m[($hud + 1)..($m.Count)] | Where-Object { $_ -match 'LoadingMenu' } | Select-Object -First 1 |
            ForEach-Object { $spoiled += "loading screen after entering the game: $_" } }
    }
    if (Test-Path $pr) {
        $pz = @(Get-Content $pr | ForEach-Object { if ($_ -match ' pos \S+ \S+ (\S+) dist \S+ up (\S+)') { [double]$Matches[1] - [double]$Matches[2] } })
        if ($pz.Count -gt 1) { $drop = $pz[0] - ($pz | Measure-Object -Minimum).Minimum
            if ($drop -gt 30) { $spoiled += ('player fell {0:N0} m (player z from the probe: dragon z - up)' -f $drop) } }
    }
    if ($spoiled) { $sum.Insert(0, ''); foreach ($x in $spoiled) { $sum.Insert(0, "SPOILED: $x") }
                    $spoiled | ForEach-Object { Write-Host "SPOILED: $_" } }
    $sum | Set-Content -Encoding utf8 (Join-Path $out 'summary.txt')
    Write-Host "logs and summary: $out"
}
