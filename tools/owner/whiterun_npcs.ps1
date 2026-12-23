# Whiterun's people with their Skyrim schedules (2026-11-30, owner: "get whiterun NPCs in game now that we have
# interiors set up, with their schedules ... if they wear an outfit we've already converted then put them in it
# without rerunning any outfit conversion, if the NPC wears one we haven't converted then ONLY convert the needed
# ones"). Starfield must be closed (checked, never stopped). One command, each step only what is missing:
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1
#  1. scripts\npc\town_npcs.py: every unique NPC Skyrim places in Whiterun's converted interiors and city, its outfit,
#     and what S2S Clothes / S2S Face Test already hold (C:\Modding\work\s2s\whiterun_npcs\town_npcs.md).
#  2. item_convert.py for the outfits not converted yet, and only those: an item converted before is reused as it is
#     (--reuse-staged: "fitted before, reused"); an outfit several NPCs wear is one outfit (S2S_<outfit>) they all wear.
#     Children through the children mods (as Riverwood's, docs/OWNER-SETUP.md 7o).
#  3. face_fit.py: Riverwood's NPCs first, in their order (their record ids stay), then Whiterun's; children with
#     their child shape (as Dorthe / Frodnar). Each NPC's fit is cached: unchanged ones are not fitted again.
#     With the faces Whiterun's guards take (2026-12-06: the 9 of Skyrim's LCharGuardImperial, the gate guards' own).
# 3b. scripts\npc\guard_convert.py (2026-12-06, owner: "get guards working", docs/npc/guards.md stage 1): the guards a
#     new game shows (Whiterun's Imperial set) as S2SGuards.esm in "S2S Guards" (enable it in MO2, after S2S Face
#     Test): each with a face from its Skyrim face list, its Skyrim outfit (step 2), a converted iron sword (S2S Iron
#     Weapons), Starfield's guard faction / keyword / voice, and the town's crime faction with Skyrim's bounties.
#     Before it, scripts\npc\guard_voice.py (2026-12-07): Skyrim's guard greetings ("arrow in the knee" ...) in their
#     own Skyrim voices, written into S2SGuards.esm with their audio (Sound\Voice\S2SGuards.esm\...).
#  4. The Riverwood build (FO4Port.esm masters S2SFaceTest.esm: rebuilt after every face_fit run; it also takes the
#     new bed layout), then the Whiterun build with its people (tools\owner\whiterun_interiors.ps1).
#     2026-12-07 (owner: guards "contained to whiterun, i know theres other ones by that exterior gate, riverwood,
#     etc."): step 1 also lists the guards Skyrim places outside, in Whiterun Hold (Riverwood, the farms, the
#     watchtowers, Rorikstead, Whitewatch); the Riverwood build places them, and the gate guards and the stables guard
#     outside the gate, each at its Skyrim post. FO4Port.esm then masters S2SGuards.esm: MO2 must load S2SWeapons.esm
#     and S2SGuards.esm before FO4Port.esm (checked below).
# -NoRiverwood skips Riverwood's build, -NoWhiterun the towns' builds; -ListOnly stops after step 1.
# 2026-12-08 (owner: "can we do the npcs for the other city", then "just go down the list"): -Town Solitude / Windhelm /
#     Riften / Markarth does another walled city the same way. Step 1 lists its interiors before they are built (the
#     ones riverwood_doors.ps1 -FromWorld <Town>World -Depth 1 converts; for Whiterun the same 26 as built, verified);
#     step 4 builds its interiors, people, furniture, items and city navmesh into Skyrim<Town>.esm, as
#     whiterun_interiors.ps1 does Whiterun's (-NoWhiterun skips that build). Riverwood is not rebuilt for another town.
#     Every town's faces stay in S2SFaceTest.esm (the NPCs fitted before first: their record ids stay) and every town's
#     guards in S2SGuards.esm (guard_convert.py --town-npcs, once per town built); the guards' Skyrim greetings are
#     Whiterun Hold's only for now, other towns' guards are silent. Needs the city staged (tools\owner\cities.ps1).
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1 -Town Solitude
# 2026-12-08 (owner: "if anything ever needs to be rebuilt it will be much faster?"): -Town All rebuilds every town in
#     one run: each town's list, then ONE outfit run, ONE face_fit run and ONE guards run for all of them, then Riverwood
#     and each town's interiors (before: one whole run per town, the outfits / faces / guards redone in each). The step
#     times print at the end (docs/ai/optimization.md has the measured before / after).
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1 -Town All
# 2026-12-08 (owner: "Should we do the lesser cities (winterhold, dawnstar, dragonsbridge etc)", "Yes start with
#     dawnstar"): -Town Dawnstar does a town on Skyrim's open map (Tamriel), Riverwood's way: its interiors by name
#     ($OpenTowns: Find), its people outdoors by Skyrim's location (town_npcs.py --location DawnstarLocation), and its
#     interiors, people, outdoor furniture / items / containers and the navmesh around it (Nav) into its own
#     Skyrim<Town>.esm on the installed exterior (C:\Modding\staging\skyrim_all; no city staging needed, no turning
#     parts: FO4Port.esm has them). Its guards and their greetings as the cities' (DawnstarLocation, DialogueDawnstar).
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1 -Town Dawnstar
# 2026-12-08 (owner: "just merge it and then go ahead and do the others, so at least the face fit for all can be cached
#     and we can get everything in game"): every town on the open map ($OpenTowns: its interiors, the ones in
#     <Town>Location in Skyrim.esm, its dungeons left out; its outdoor area around Nav, Radius cells each side, covering
#     its exterior cells plus one, no two towns' areas overlapping, Riverwood's and Dawnstar's included; its dialogue
#     quest), and -Town takes several towns ("Solitude,Winterhold"), one outfit / face_fit / guards run for all of them.
#     A town's list leaves out the NPCs another town's list places (town_npcs.py --taken: Rorikstead's guards are
#     Whiterun Hold's, placed by Riverwood's build).
#   powershell -ExecutionPolicy Bypass -File tools\owner\whiterun_npcs.ps1 -Town "Winterhold,Falkreath"
param(
    # one town, several separated by commas, or All (checked against $AllTowns below)
    [string]$Town = "Whiterun",
    [string]$SKY = "C:\Games\Steam\steamapps\common\Skyrim Special Edition\Data",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [string]$Work = "C:\Modding\work\s2s\whiterun_npcs",
    [string]$Interiors = "C:\Modding\work\s2s\whiterun_interiors",
    [string]$City = "C:\Modding\staging\sky_whiterunworld",
    # the race build's own folder (2026-11-30): its race_heads.json lists the elves' / Orc's own skin tones (Dunmer
    # grey-blue ...); the copy in MO2's "S2S Race Test" is from the build before tones (Nov 11), so face_fit read none
    # and gave Irileth, Jenassa, Athis a human tone. The plugin is the same file in both places (verified, md5)
    [string]$Races = "C:\Modding\work\races\heads\S2SRaceTest.esm",
    # the guards' converted greetings (scripts\npc\guard_voice.py --out)
    [string]$GuardVoice = "C:\Modding\work\voice_guards",
    # NPCs with a head of their own (face_fit --shape-npc, docs/npc/races.md "Own heads for adults": their Skyrim face
    # fitted, the eye openings at their own Skyrim slant, their own hair): Faendal since 2026-11-19; 2026-11-30 (owner:
    # "elves for now") Whiterun's elves - Irileth, Athis, Jenassa (Dunmer), Elrindir, Anoriath (Bosmer)
    # 2026-12-07 (owner: "Yes, all NPCs"): face_fit gives every adult its own head by default; this list only
    # matters with face_fit --dial-faces
    [string[]]$ShapeNpcs = @("Faendal", "Irileth", "Athis", "HirelingJenassa", "Elrindir", "Anoriath"),
    [switch]$ListOnly,
    [switch]$NoRiverwood,
    [switch]$NoWhiterun
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
$env:PYTHONUNBUFFERED = "1"
function Fail($m) { Write-Host $m -ForegroundColor Red; exit 1 }
$clock = [Diagnostics.Stopwatch]::StartNew()
$stepTimes = [ordered]@{}
$lastStep = $null; $lastAt = 0
function Step($name) {
    # each step's time, printed at the end (2026-12-08: the measured before / after of -Town All)
    if ($lastStep) { $stepTimes[$lastStep] = $clock.Elapsed.TotalSeconds - $script:lastAt }
    $script:lastStep = $name; $script:lastAt = $clock.Elapsed.TotalSeconds
    Write-Host $name -ForegroundColor Cyan
}
function Times {
    if ($lastStep) { $stepTimes[$lastStep] = $clock.Elapsed.TotalSeconds - $script:lastAt; $script:lastStep = $null }
    Write-Host "step times:"
    foreach ($k in $stepTimes.Keys) { Write-Host ("{0,8:N0} s  {1}" -f $stepTimes[$k], $k) }
    Write-Host ("all: {0:N0} s" -f $clock.Elapsed.TotalSeconds)
}
# each town's city navmesh area: Skyrim's <Town>World navmesh covers these cells (verified 2026-12-08, Skyrim.esm:
# Whiterun x 4..7 y -3..0, Solitude -17..-13 / 24..27, Windhelm 31..34 / 8..10, Riften 41..43 / -25..-23, Markarth
# -44..-43 / -1..1); -NavRadius 2 around these covers each
$NavAt = @{ Whiterun = "6,-1"; Solitude = "-15,25"; Windhelm = "32,9"; Riften = "42,-24"; Markarth = "-43,0" }
# towns on the open map (Tamriel): their interiors' EditorIDs (Dawnstar: not the Dark Brotherhood's sanctuary, a dungeon
# outside the town), the cell their navmesh / outdoor furniture is built around and how many cells each side (Dawnstar,
# verified: Skyrim's 12 exterior cells in DawnstarLocation are x 6..8, y 23..27; 2 around 7,25 covers them) and their
# dialogue quest (small talk; Mixwater Mill has none). The others (2026-12-08, verified in Skyrim.esm): the interiors
# whose XLCN is in <Town>Location, without Ivarstead's Shroud Hearth Barrow and Winterhold's College Midden (dungeons);
# Helgen (a ruin) and Riverwood (FO4Port.esm) are not here
$OpenTowns = [ordered]@{
    Dawnstar = @{ Find = "^Dawnstar(?!Sanctuary)"; Nav = "7,25"; Radius = 2; Quest = "DialogueDawnstar" }
    Winterhold = @{ Find = "^(WinterholdJarlsLonghouse|WinterholdKorirshouse|WinterholdRanmirshouse|WinterholdTheFrozenHearth|WinterholdTheFrozenHearthCellar)$"; Nav = "27,24"; Radius = 3; Quest = "DialogueWinterhold" }
    Falkreath = @{ Find = "^(FalkreathBarracks|FalkreathBarracksJail|FalkreathCorpselightFarm|FalkreathDeadMansDrink|FalkreathDengeirsHall|FalkreathGraveConcoctions|FalkreathGrayPineGoods|FalkreathHouseofArkay|FalkreathJarlsLonghouse|FalkreathLodsHouse)$"; Nav = "-8,-22"; Radius = 3; Quest = "DialogueFalkreath" }
    Morthal = @{ Find = "^(MorthalAlvasHouse|MorthalAlvasHouseCellar|MorthalFalionsHouse|MorthalGuardhouse|MorthalGuardhouseJail|MorthalHighmoonHall|MorthalJorgenandLamisHouse|MorthalMoorsideInn|MorthalThaumaturgistsHut|MorthalThonnirsHouse)$"; Nav = "-10,16"; Radius = 3; Quest = "DialogueMorthal" }
    DragonBridge = @{ Find = "^(DragonBridgeFarm|DragonBridgeFourShieldsTavern|DragonBridgeHorgeirsHouse|DragonBridgeLumberCamp|DragonBridgePenitusOculatusOutpost)$"; Nav = "-26,19"; Radius = 2; Quest = "DialogueDragonBridge" }
    Rorikstead = @{ Find = "^(RoriksteadCowflopFarm|RoriksteadFrostfruitInn|RoriksteadLemkilsFarm|RoriksteadRoriksManor)$"; Nav = "-21,1"; Radius = 2; Quest = "DialogueRorikstead" }
    Ivarstead = @{ Find = "^(IvarsteadFellstarFarm|IvarsteadKlimmeksHouse|IvarsteadVilemyrInn)$"; Nav = "18,-17"; Radius = 3; Quest = "DialogueIvarstead" }
    Karthwasten = @{ Find = "^(KarthwastenEnmonsHouse|KarthwastenFennsGulchMine|KarthwastenHall|KarthwastenMinersBarracks|KarthwastenSanuarachMine)$"; Nav = "-33,9"; Radius = 3; Quest = "DialogueKarthwasten" }
    ShorsStone = @{ Find = "^(ShorsStoneFilnjarsHouse|ShorsStoneOdfelsandGrogmarsHouse|ShorsStoneRedbellyMine|ShorsStoneSylgjasHouse)$"; Nav = "39,-16"; Radius = 2; Quest = "DialogueShorsStone" }
    Kynesgrove = @{ Find = "^(KynesgroveBraidwoodInn|KynesgroveSteamscorchGullyMine)$"; Nav = "33,2"; Radius = 3; Quest = "DialogueKynesgrove" }
    DarkwaterCrossing = @{ Find = "^(DarkwaterCrossingGoldenrockMine|DarkwaterCrossingVernersHouse)$"; Nav = "29,-9"; Radius = 2; Quest = "DialogueDarkwaterCrossing" }
    Stonehills = @{ Find = "^(StonehillsMine|StonehillsSorlisHouse)$"; Nav = "-3,15"; Radius = 2; Quest = "DialogueStonehills" }
    SoljundsSinkhole = @{ Find = "^(SoljundsSinkhole01|SoljundsSinkholeMinersHouse)$"; Nav = "-29,1"; Radius = 1; Quest = "DialogueSoljundsSinkhole" }
    OldHroldan = @{ Find = "^(OldHroldanInn)$"; Nav = "-29,-3"; Radius = 2; Quest = "DialogueOldHroldan" }
    HeartwoodMill = @{ Find = "^(HeartwoodMill)$"; Nav = "32,-24"; Radius = 1; Quest = "DialogueHeartwoodMill" }
    AngasMill = @{ Find = "^(AngasMillAerisHouse|AngasMillCommonHouse)$"; Nav = "26,8"; Radius = 2; Quest = "DialogueAngasMill" }
    HalfMoonMill = @{ Find = "^(HalfMoonMill)$"; Nav = "-11,-15"; Radius = 1; Quest = "DialogueHalfMoonMill" }
    MixwaterMill = @{ Find = "^(MixwaterMillGilfresHouse|MixwaterMillWorkersHouse)$"; Nav = "26,-2"; Radius = 1; Quest = "" }
    LeftHandMine = @{ Find = "^(LeftHandMine|LeftHandMineDaighresHouse|LeftHandMineMinersBarracks|LeftHandMineSkaggisHouse)$"; Nav = "-41,-1"; Radius = 2; Quest = "DialogueLeftHandMine" }
}
$AllTowns = @("Whiterun", "Solitude", "Windhelm", "Riften", "Markarth") + @($OpenTowns.Keys)
$Towns = @(if ($Town -eq "All") { $AllTowns } else { $Town.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ } })
foreach ($t in $Towns) {
    if ($AllTowns -notcontains $t) { Write-Host "-Town $t`: not a town here ($($AllTowns -join ', '), All)" -ForegroundColor Red; exit 1 }
}
$bound = $PSBoundParameters
function Get-TownDirs($name) {
    # a town's folders: Whiterun's are this script's -Work / -Interiors / -City (their defaults); another town's are
    # C:\Modding\work\s2s\<town>_npcs / _interiors and C:\Modding\staging\sky_<town>world, or -Work / -Interiors /
    # -City when it is the only town of the run
    $low = $name.ToLower()
    $d = @{ Name = $name; World = "$($name)World"; Nav = $NavAt[$name]
            Work = "C:\Modding\work\s2s\$($low)_npcs"; Interiors = "C:\Modding\work\s2s\$($low)_interiors"
            City = "C:\Modding\staging\sky_$($low)world" }
    if ($OpenTowns.Contains($name)) {
        $d.World = "Tamriel"; $d.Find = $OpenTowns[$name].Find; $d.Nav = $OpenTowns[$name].Nav
        $d.Radius = $OpenTowns[$name].Radius; $d.Quest = $OpenTowns[$name].Quest
        $d.Location = "$($name)Location"; $d.City = "C:\Modding\staging\skyrim_all"
    }
    if ($name -eq "Whiterun") { $d.Work = $Work; $d.Interiors = $Interiors; $d.City = $City }
    elseif ($Towns.Count -eq 1) {
        if ($bound.ContainsKey("Work")) { $d.Work = $Work }
        if ($bound.ContainsKey("Interiors")) { $d.Interiors = $Interiors }
        if ($bound.ContainsKey("City")) { $d.City = $City }
    }
    $d
}
$dirs = [ordered]@{}
foreach ($t in $Towns) {
    $dirs[$t] = Get-TownDirs $t
    if (-not (Test-Path (Join-Path $dirs[$t].City "formids.json"))) {
        Fail "no staged $($dirs[$t].World) at $($dirs[$t].City) (tools\owner\cities.ps1 -Cities $($dirs[$t].World) first)"
    }
}
# every town's list (town_npcs.json), this run's and the ones built before: guard_convert.py keeps all their guards
$townListOf = [ordered]@{}
foreach ($tn in $AllTowns) {
    $tw = if ($dirs.Contains($tn)) { $dirs[$tn].Work } else { (Get-TownDirs $tn).Work }
    $townListOf[$tn] = Join-Path $tw "town_npcs.json"
}
$townLists = @($townListOf.Values | Select-Object -Unique)
if (-not $ListOnly -and (Get-Process Starfield -ErrorAction SilentlyContinue)) {
    Fail "Starfield is running: close it, then run again (fits already made are kept)"
}
$mods = "$env:LOCALAPPDATA\ModOrganizer\Starfield\mods"
$face = "$mods\S2S Face Test"
if (-not (Test-Path (Join-Path (Split-Path $Races) "race_heads.json"))) { $Races = "$mods\S2S Race Test\S2SRaceTest.esm" }

# the children mods, found as docs/OWNER-SETUP.md 7k does
$skymods = "$env:LOCALAPPDATA\ModOrganizer\Skyrim Special Edition\mods"; $childmods = "C:\Modding\work\child mods"
$findmod = { param($file) @(Get-ChildItem $skymods -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName $file) } | ForEach-Object FullName) + @(Get-ChildItem -LiteralPath $childmods -Recurse -Depth 3 -Filter $file -File -ErrorAction SilentlyContinue | ForEach-Object DirectoryName) | Select-Object -First 1 }
$rsc = & $findmod "RSkyrimChildren.esm"; $rrsc = & $findmod "RealisticRSChildren.esp"
$rrsc47 = @(Get-ChildItem $skymods, $childmods -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "Realistic" -and $_.Name -match "4\.7|update" } | ForEach-Object FullName) | Select-Object -First 1
$ks = @(Get-ChildItem -LiteralPath $childmods -Recurse -Depth 4 -Filter "KS*Hairdo*.es?" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "SMP|Wigs" } | ForEach-Object DirectoryName | Select-Object -Unique)
$skyargs = @("--skyrim-mods-dir", $skymods); foreach ($m in @($ks) + @($rsc, $rrsc, $rrsc47)) { if ($m) { $skyargs += "--skyrim-mod"; $skyargs += $m } }

$plans = @{}; $rows = @{}
foreach ($t in $Towns) {
    $d = $dirs[$t]
    New-Item -ItemType Directory -Force $d.Work | Out-Null
    Step "1. who lives in $t, and what is missing"
    # Whiterun's list also has Whiterun Hold's guards outside (Riverwood, the farms, the watchtowers), placed by Riverwood's build
    $outside = @(); if ($t -eq "Whiterun") { $outside = @("--outside-guards", "Tamriel") }
    # where its people are: a walled city's worldspace and staged cells, or an open-map town's interiors and location
    $from = if ($d.Find) { @("--find", $d.Find, "--location", $d.Location, "--location-world", $d.World) } else { @("--from-world", $d.World, "--exterior", $d.City) }
    # the NPCs another town's list places stay that town's (Rorikstead's guards: Whiterun's outside guards)
    foreach ($other in $townListOf.Keys) { if ($other -ne $t -and (Test-Path $townListOf[$other])) { $from += @("--taken", $townListOf[$other]) } }
    & python -I scripts\npc\town_npcs.py --skyrim-data $SKY --work $d.Interiors @from `
        --clothes "$mods\S2S Clothes" --faces "$face\faces.json" --out $d.Work @outside @skyargs |
        Select-String -Pattern "^(Status|New items|Items already|Adults whose|Children per|-Actors)"
    if ($LASTEXITCODE -ne 0) { Fail "town_npcs ($t)" }
    $doc = Get-Content (Join-Path $d.Work "town_npcs.json") -Raw | ConvertFrom-Json
    $plans[$t] = $doc.plan; $rows[$t] = @($doc.npcs)
    if ($ListOnly) { Write-Host "-> $($d.Work)\town_npcs.md" }
}
if ($ListOnly) { exit 0 }
$allPlans = @($Towns | ForEach-Object { $plans[$_] })
$allRows = @($Towns | ForEach-Object { $rows[$_] })

$newItems = @($allPlans | ForEach-Object { @($_.new_items) } | Select-Object -Unique)
Step "2. outfits not converted yet ($($newItems.Count) new items; converted ones reused)"
# one item_convert run for every town's adults (2026-12-08: -Town All), one for the guards' outfits, one for children
$adults = @($allPlans | ForEach-Object { @($_.item_convert_npcs) } | Select-Object -Unique)
if ($adults.Count -gt 0) {
    $ia = @(); foreach ($n in $adults) { $ia += @("--npc", $n) }
    & python -I scripts\armor\item_convert.py --skyrim-data $SKY --starfield $SF --out "$mods\S2S Clothes" --reuse-staged @ia
    if ($LASTEXITCODE -ne 0) { Fail "item_convert (adults)" }
}
# guards' outfits once more, for their head gear (2026-12-06, owner: "none of them are wearing their helmets"; the
# Whiterun helmet ArmorGuardHelmetFullWhiterun comes through OutfitListHoldGuardHelmetsWhiterun); their other items are
# reused. 2026-12-07: no --helmets any more - that sent the helmet through the body-armour fit (the face showed through
# its face guard); head gear now goes item_convert's default helmet path (helmet_pack: worn like Starfield's hats)
$guardOutfits = @($allRows | Where-Object { $_.status -eq "guard" -and $_.outfit -and $_.outfit.edid } |
    ForEach-Object { $_.outfit.edid } | Select-Object -Unique)
if ($guardOutfits.Count -gt 0) {
    $go = @(); foreach ($o in $guardOutfits) { $go += @("--outfit", $o) }
    & python -I scripts\armor\item_convert.py --skyrim-data $SKY --starfield $SF --out "$mods\S2S Clothes" --reuse-staged @go
    if ($LASTEXITCODE -ne 0) { Fail "item_convert (guards' helmets)" }
}
$kids = @(); foreach ($p in $allPlans) { foreach ($k in $p.item_convert_child_npcs.PSObject.Properties) { $kids += @($k.Value) } }
$kids = @($kids | Select-Object -Unique)
if ($kids.Count -gt 0) {
    # every child race through Skyrim's NordRaceChild addons, as Riverwood's children (their items are the same meshes)
    $ic = @(); foreach ($n in $kids) { $ic += @("--npc", $n) }
    & python -I scripts\armor\item_convert.py --skyrim-data $SKY --starfield $SF --out "$mods\S2S Clothes" --reuse-staged @ic --race NordRaceChild @skyargs
    if ($LASTEXITCODE -ne 0) { Fail "item_convert (children)" }
}

# ffmpeg and Wwise for the voice lines (steps 2b and 3b)
$ffmpegG = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ffmpegG) {
    $ffmpegG = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
}
$wwiseG = "C:\Audiokinetic\Wwise_2021.1.14.8108\Authoring\x64\Release\bin\WwiseConsole.exe"
# 2b. the townsfolk's own Skyrim lines (2026-12-08, owner: people "have starfield voices too"; Elda Early-Dawn spoke
# only her trade line, which the town build converts itself): skyrim_voice.py for every NPC a town places (guards:
# guard_voice.py, 3b) not converted yet. Its lines.json holds only the NPCs of its last run, so the run lists the ones
# converted before as well (their audio is reused, not converted again). face_fit (3) attaches them.
$voiceDir = "C:\Modding\work\voice"
$voiceDone = @()
if (Test-Path "$voiceDir\lines.json") { $voiceDone = @((Get-Content "$voiceDir\lines.json" -Raw | ConvertFrom-Json).npcs | ForEach-Object npc) }
$voiceWant = @(foreach ($t in $Towns) {
    $townGuards = @($rows[$t] | Where-Object { $_.status -eq "guard" } | ForEach-Object edid)
    @($plans[$t].actors) | Where-Object { $_ -and $townGuards -notcontains $_ }
})
$voiceNew = @($voiceWant | Where-Object { $voiceDone -notcontains $_ } | Select-Object -Unique)
if ($voiceNew.Count -gt 0) {
    Step "2b. Skyrim voice lines for $($voiceNew.Count) NPCs (the $($voiceDone.Count) converted before are kept)"
    if ($ffmpegG -and (Test-Path $wwiseG)) {
        $va = @(); foreach ($n in (@($voiceDone) + $voiceNew | Select-Object -Unique)) { $va += @("--npc", $n) }
        & python -I scripts\npc\skyrim_voice.py --skyrim-data $SKY --out $voiceDir @va --ffmpeg $ffmpegG --starfield $SF --wwise $wwiseG --lips |
            Select-String -Pattern "^report|error"
        if ($LASTEXITCODE -ne 0) { Fail "skyrim_voice" }
    } else {
        Write-Host "no ffmpeg / Wwise found: $($voiceNew.Count) NPCs keep Starfield's voices" -ForegroundColor Yellow
    }
}

# one face_fit run for every town (2026-12-08: -Town All): each plan lists the NPCs fitted before first (faces.json's
# order: their record ids stay), then its town's new ones
$faceNpcs = @($allPlans | ForEach-Object { @($_.face_fit_npcs) } | Select-Object -Unique)
Step "3. faces, hair, outfits, voices: the NPCs fitted before first, then $($Towns -join ', ')'s ($($faceNpcs.Count))"
# every child fitted before keeps its child shape (2026-12-08: a run for one town fits every town's NPCs again from
# the cache; without this another town's children would be fitted as adults)
$fittedChildren = @()
if (Test-Path "$face\faces.json") {
    $fittedChildren = @((Get-Content "$face\faces.json" -Raw | ConvertFrom-Json).npcs | Where-Object { $_.child } | ForEach-Object edid)
}
$children = @("Frodnar", "Dorthe") + $fittedChildren + @($allRows | Where-Object { $_.status -eq "child" } | ForEach-Object edid)
$fa = @(); foreach ($n in $faceNpcs) { $fa += @("--npc", $n) }
foreach ($n in ($children | Select-Object -Unique)) { $fa += @("--child-shape-npc", $n) }
foreach ($n in (($ShapeNpcs -join ",").Split(",") | Where-Object { $_.Trim() })) { $fa += @("--shape-npc", $n.Trim()) }
& python -I scripts\npc\face_fit.py --skyrim-data $SKY --starfield $SF --out $face @fa --test-plugin `
    --hairs-plugin "$mods\S2S Skyrim Hairs\S2SSkyrimHairs.esm" --items-plugin "$mods\S2S Clothes\S2SClothes.esm" `
    --outfits-plugin "$mods\S2S Armor Test\S2SArmorTest.esm" --beard-map C:\Modding\work\beards\beard_match.json `
    --voice-lines $voiceDir --races-plugin $Races `
    --texconv C:\Modding\tools\texconv.exe @skyargs
if ($LASTEXITCODE -ne 0) { Fail "face_fit" }
# unique / essential / protected as in Skyrim (2026-12-23); the town builds do the same for the people they place
& python -I scripts\interior\finish_town.py --skyrim "$SKY\Skyrim.esm" --plugin "$face\S2SFaceTest.esm"
if ($LASTEXITCODE -ne 0) { Fail "finish_town" }

$guardFaces = ""
$guards = @($allPlans | ForEach-Object { @($_.guards) } | Select-Object -Unique)
if ($guards.Count -gt 0) {
    Step "3b. guards ($($guards.Count)): $($guards -join ', ')"
    $ga = @("--skyrim-data", $SKY, "--starfield", $SF, "--faces", "$face\faces.json", "--clothes", "$mods\S2S Clothes",
            "--out", "$mods\S2S Guards")
    foreach ($t in $townLists) { if (Test-Path $t) { $ga += @("--town-npcs", $t) } }
    $weapons = "$mods\S2S Iron Weapons\S2SWeapons.esm"
    if (Test-Path $weapons) { $ga += @("--weapons-plugin", $weapons) } else { Write-Host "no $weapons`: guards unarmed" -ForegroundColor Yellow }
    # their Skyrim greetings (2026-12-07, owner: "none of them have voicelines"; docs/npc/guards.md stage 3): the lines
    # of DialogueGuardsGeneral / the town's own quest a guard says at the start of a game, per guard voice, converted
    # as the townsfolk's (ffmpeg, Wwise, lips; reused when already there). 2026-12-08 (owner: "other guards dont have
    # voices?"): every town with a list, each picked for its own location, quest and guards (--guards-from: Riverwood's
    # guards are not in GuardFactionWhiterun, so no shop tips), in the voices its guards' faces have (the last guards
    # build's guards.json; Whiterun's two always), into its own folder; guard_convert joins them
    $faceVoices = @{}
    if (Test-Path "$mods\S2S Guards\guards.json") {
        foreach ($g in (Get-Content "$mods\S2S Guards\guards.json" -Raw | ConvertFrom-Json).npcs) { if ($g.skyrim_voice) { $faceVoices[$g.edid] = $g.skyrim_voice } }
    }
    foreach ($tn in $townListOf.Keys) {
        $list = $townListOf[$tn]
        if (-not (Test-Path $list)) { continue }
        $tGuards = @((Get-Content $list -Raw | ConvertFrom-Json).npcs | Where-Object { $_.status -eq "guard" } | ForEach-Object edid)
        if ($tGuards.Count -eq 0) { continue }
        $gvOut = if ($tn -eq "Whiterun") { $GuardVoice } else { "$($GuardVoice)_$($tn.ToLower())" }
        if ($ffmpegG -and (Test-Path $wwiseG)) {
            $gva = @("--skyrim-data", $SKY, "--out", $gvOut, "--guards-from", $list)
            if ($tn -ne "Whiterun") {
                $speaker = @($tGuards | Where-Object { $_ -like "Guard*" }) + $tGuards | Select-Object -First 1
                $gva += @("--location", "$($tn)Location", "--speaker", $speaker)
                foreach ($q in @("DialogueGuardsGeneral", "Dialogue$tn", "DialogueGuardsHBlocker")) { $gva += @("--quest", $q) }
            }
            # guard_voice.py's two (each with the Skyrim NPC that speaks it), then the other voices this town's guards'
            # faces have (Whiterun's commander CWFieldCOImperialWhiterun: MaleCommander, 0 lines with the two alone)
            $vo = @("MaleGuard=EncGuardImperialM05MaleGuard", "MaleNordCommander=EncGuardImperialM01MaleNordCommander")
            $vo += @($tGuards | ForEach-Object { $faceVoices[$_] } | Where-Object { $_ -and $_ -notin @("MaleGuard", "MaleNordCommander") } | Select-Object -Unique)
            foreach ($v in $vo) { $gva += @("--voice", $v) }
            Write-Host "guards' greetings: $tn" -ForegroundColor Cyan
            & python -I scripts\npc\guard_voice.py @gva --ffmpeg $ffmpegG --starfield $SF --wwise $wwiseG --lips |
                Select-String -Pattern "greetings|per guard|report"
            if ($LASTEXITCODE -ne 0) { Fail "guard_voice ($tn)" }
        }
        if (Test-Path (Join-Path $gvOut "lines.json")) { $ga += @("--voice-lines", $gvOut) }
        elseif (-not ($ffmpegG -and (Test-Path $wwiseG))) { Write-Host "guards: no ffmpeg / Wwise found: $tn's guards are silent" -ForegroundColor Yellow }
    }
    & python -I scripts\npc\guard_convert.py @ga
    if ($LASTEXITCODE -ne 0) { Fail "guard_convert" }
    $guardFaces = "$mods\S2S Guards\guards.json"
}

if ($guardFaces) {
    # FO4Port.esm (Riverwood's build) places the guards outside the city: it masters S2SGuards.esm, which MO2 must load
    # first, with S2SWeapons.esm (its master); a plugin loaded before its master breaks the game's load
    foreach ($lo in Get-ChildItem "$env:LOCALAPPDATA\ModOrganizer\Starfield\profiles\*\loadorder.txt" -ErrorAction SilentlyContinue) {
        $order = @(Get-Content $lo.FullName | ForEach-Object { $_.Trim().ToLower() })
        $fo4 = [array]::IndexOf($order, "fo4port.esm")
        $late = @("s2sweapons.esm", "s2sguards.esm" | Where-Object { $fo4 -ge 0 -and [array]::IndexOf($order, $_) -gt $fo4 })
        if ($late.Count -gt 0) {
            Write-Host "MO2 profile $($lo.Directory.Name): $($late -join ', ') load after FO4Port.esm. In MO2's Plugins tab drag S2SWeapons.esm, then S2SGuards.esm, above FO4Port.esm (FO4Port.esm now needs them first)." -ForegroundColor Yellow
        }
    }
}
# 3c. every town plugin built before takes the new face records (2026-12-08, owner: Gerdur, Embry, Anoriath, Irileth
# "in a spacesuit", then "why do we always have to rebuild EVERYTHING"): a town plugin holds an override of each face
# NPC it places; face_fit numbers its head / hair / outfit / voice records by position, so a later run left the old
# overrides pointing at other records. refresh_town_npcs.py rewrites only those overrides (the face record, the town's
# schedule / factions / flags kept; verified on Markarth: no change where nothing was stale) - seconds, not a rebuild
Step "3c. town plugins built before: their face NPCs brought up to date"
$townPlugins = @(@("$SF\Data\FO4Port.esm") + @($AllTowns | ForEach-Object { "$SF\Data\Skyrim$($_).esm" }) | Where-Object { Test-Path $_ })
if ($townPlugins.Count -gt 0) {
    # and their guards (overrides of S2SGuards.esm's records the same way; guard_convert ran in 3b)
    $gp = @(); if (Test-Path "$mods\S2S Guards\S2SGuards.esm") { $gp = @("--guards", "$mods\S2S Guards\S2SGuards.esm") }
    & python -I scripts\npc\refresh_town_npcs.py --face "$face\S2SFaceTest.esm" @gp @townPlugins
    if ($LASTEXITCODE -ne 0) { Write-Host "refresh: some NPCs link into a master their town lacks: rebuild that town (above)" -ForegroundColor Yellow }
    # and their voiced answers (vendors' trade lines, small talk) moved under the voice type their speaker has now
    # (2026-12-08, owner: the other cities' shopkeepers "i hear their generic lines": the cities were built before
    # their people had their own voice types, so the audio sat under the old ones; refresh_town_voices.py, Archive2)
    & python -I scripts\npc\refresh_town_voices.py --face "$face\S2SFaceTest.esm" --mods $mods --starfield $SF @townPlugins
    if ($LASTEXITCODE -ne 0) { Fail "refresh_town_voices" }
}
# Riverwood's build places Whiterun Hold's guards outside the city: rebuilt with Whiterun, not for another town
if ($dirs.Contains("Whiterun") -and -not $NoRiverwood) {
    Step "4a. Riverwood (after face_fit; beds now along x), and the guards outside the city"
    $ra = @("-Find", "^Riverwood")
    if ($guardFaces) {
        $ra += @("-GuardFaces", $guardFaces, "-PostsElsewhere", "WhiterunWorld", "-MoreActors", (@($plans["Whiterun"].outside_actors) -join ","))
    }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "riverwood_doors.ps1") @ra -Navmesh -Furniture -Items
    if ($LASTEXITCODE -ne 0) { Fail "Riverwood build" }
}
$built = @()
foreach ($t in $Towns) {
    if ($NoWhiterun) { break }
    $d = $dirs[$t]
    if ($t -eq "Whiterun") {
        Step "4b. Whiterun with its people"
        $wa = @("-Actors", (@($plans[$t].actors) -join ","))
        if ($guardFaces) { $wa += @("-GuardFaces", $guardFaces) }
        & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "whiterun_interiors.ps1") @wa
        if ($LASTEXITCODE -ne 0) { Fail "Whiterun build" }
    } elseif ($d.Find) {
        Step "4b. $t on the open map: its interiors and people (Skyrim$t.esm)"
        # Riverwood's way (riverwood_doors.ps1 -Find), into its own plugin: the installed exterior's doors linked to its
        # interiors, the navmesh, outdoor furniture / items / containers around -NavAround; -NoSpin (FO4Port.esm has the
        # turning parts of the whole exterior)
        $ta = @("-Plugin", "Skyrim$t.esm", "-Find", $d.Find, "-Exterior", $d.City, "-Work", $d.Interiors,
                "-NavWorld", "Tamriel", "-NavAround", $d.Nav, "-NavRadius", "$($d.Radius)", "-Actors", (@($plans[$t].actors) -join ","))
        if ($d.Quest) { $ta += @("-TalkQuests", $d.Quest) }
        if ($guardFaces) { $ta += @("-GuardFaces", $guardFaces) }
        & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "riverwood_doors.ps1") @ta -NoSpin -Furniture -Items -Navmesh
        if ($LASTEXITCODE -ne 0) { Fail "$t build" }
    } else {
        Step "4b. $t's interiors with its people (Skyrim$t.esm)"
        # as whiterun_interiors.ps1: the interiors with load doors into the city and one door further, their furniture,
        # items, containers, the city's navmesh and outdoor furniture / items around -NavAround; the guards whose post
        # is in Tamriel are another build's; small talk from the town's own dialogue quest (2026-12-08: the cities and
        # Dawnstar had none: small_talk.py's default quests are Whiterun's and Riverwood's)
        $ta = @("-Plugin", "Skyrim$t.esm", "-FromWorld", $d.World, "-Depth", "1", "-Exterior", $d.City, "-Work", $d.Interiors,
                "-NavWorld", $d.World, "-NavAround", $d.Nav, "-NavRadius", "2", "-Actors", (@($plans[$t].actors) -join ","),
                "-TalkQuests", "Dialogue$t")
        if ($guardFaces) { $ta += @("-GuardFaces", $guardFaces, "-PostsElsewhere", "Tamriel") }
        & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "riverwood_doors.ps1") @ta -NoSpin -Furniture -Items -Navmesh
        if ($LASTEXITCODE -ne 0) { Fail "$t build" }
    }
    $built += "Skyrim$t.esm"
}
# 4c. the towns just built: their voiced lines under the voice type each speaker has (2026-12-09: Solitude, Windhelm,
# Riften and Markarth rebuilt in one run packed 88-114 files each under older voice types; 3c runs before 4b, so its
# voice refresh never saw the new builds. refresh_town_voices.py --check over all 33 town plugins: only those four)
$builtPlugins = @($built | ForEach-Object { "$SF\Data\$_" } | Where-Object { Test-Path $_ })
if ($builtPlugins.Count -gt 0) {
    Step "4c. the towns just built: voiced lines under their speakers' voice types"
    & python -I scripts\npc\refresh_town_voices.py --face "$face\S2SFaceTest.esm" --mods $mods --starfield $SF @builtPlugins
    if ($LASTEXITCODE -ne 0) { Fail "refresh_town_voices (4c)" }
}
Times
if ($built.Count -gt 0) {
    Write-Host "`nDone. In MO2: refresh (F5); $($built -join ', ') ticked, the cities after SkyrimWhiterun.esm. In game: Riverwood (coc SKY_TamrielRiverwoodSpawn), each city through its gate." -ForegroundColor Green
} else {
    Write-Host "`nDone. No town rebuilt; the installed towns' people and guards took the new faces / outfits / voices (3c). In MO2: refresh (F5)." -ForegroundColor Green
}
if ($guardFaces) { Write-Host "Guards: 'S2S Guards' enabled in MO2 (after S2S Face Test, before FO4Port.esm); each town's guards at their posts, Whiterun Hold's outside the walls." -ForegroundColor Green }
