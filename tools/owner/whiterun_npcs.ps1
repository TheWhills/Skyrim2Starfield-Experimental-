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
# -NoRiverwood / -NoWhiterun skip a build; -ListOnly stops after step 1.
param(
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
if (-not $ListOnly -and (Get-Process Starfield -ErrorAction SilentlyContinue)) {
    Fail "Starfield is running: close it, then run again (fits already made are kept)"
}
$mods = "$env:LOCALAPPDATA\ModOrganizer\Starfield\mods"
$face = "$mods\S2S Face Test"
if (-not (Test-Path (Join-Path (Split-Path $Races) "race_heads.json"))) { $Races = "$mods\S2S Race Test\S2SRaceTest.esm" }
New-Item -ItemType Directory -Force $Work | Out-Null

# the children mods, found as docs/OWNER-SETUP.md 7k does
$skymods = "$env:LOCALAPPDATA\ModOrganizer\Skyrim Special Edition\mods"; $childmods = "C:\Modding\work\child mods"
$findmod = { param($file) @(Get-ChildItem $skymods -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName $file) } | ForEach-Object FullName) + @(Get-ChildItem -LiteralPath $childmods -Recurse -Depth 3 -Filter $file -File -ErrorAction SilentlyContinue | ForEach-Object DirectoryName) | Select-Object -First 1 }
$rsc = & $findmod "RSkyrimChildren.esm"; $rrsc = & $findmod "RealisticRSChildren.esp"
$rrsc47 = @(Get-ChildItem $skymods, $childmods -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "Realistic" -and $_.Name -match "4\.7|update" } | ForEach-Object FullName) | Select-Object -First 1
$ks = @(Get-ChildItem -LiteralPath $childmods -Recurse -Depth 4 -Filter "KS*Hairdo*.es?" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "SMP|Wigs" } | ForEach-Object DirectoryName | Select-Object -Unique)
$skyargs = @("--skyrim-mods-dir", $skymods); foreach ($m in @($ks) + @($rsc, $rrsc, $rrsc47)) { if ($m) { $skyargs += "--skyrim-mod"; $skyargs += $m } }

Write-Host "1. who lives in Whiterun, and what is missing" -ForegroundColor Cyan
& python -I scripts\npc\town_npcs.py --skyrim-data $SKY --work $Interiors --exterior $City --clothes "$mods\S2S Clothes" `
    --faces "$face\faces.json" --out $Work --outside-guards Tamriel @skyargs | Select-String -Pattern "^(Status|New items|Items already|Adults whose|Children per|-Actors)"
if ($LASTEXITCODE -ne 0) { Fail "town_npcs" }
$plan = (Get-Content (Join-Path $Work "town_npcs.json") -Raw | ConvertFrom-Json).plan
if ($ListOnly) { Write-Host "-> $Work\town_npcs.md"; exit 0 }

Write-Host "2. outfits not converted yet ($($plan.new_items.Count) new items; converted ones reused)" -ForegroundColor Cyan
$adults = @($plan.item_convert_npcs)
if ($adults.Count -gt 0) {
    $ia = @(); foreach ($n in $adults) { $ia += @("--npc", $n) }
    & python -I scripts\armor\item_convert.py --skyrim-data $SKY --starfield $SF --out "$mods\S2S Clothes" --reuse-staged @ia
    if ($LASTEXITCODE -ne 0) { Fail "item_convert (adults)" }
}
# guards' outfits once more, for their head gear (2026-12-06, owner: "none of them are wearing their helmets"; the
# Whiterun helmet ArmorGuardHelmetFullWhiterun comes through OutfitListHoldGuardHelmetsWhiterun); their other items are
# reused. 2026-12-07: no --helmets any more - that sent the helmet through the body-armour fit (the face showed through
# its face guard); head gear now goes item_convert's default helmet path (helmet_pack: worn like Starfield's hats)
$guardOutfits = @((Get-Content (Join-Path $Work "town_npcs.json") -Raw | ConvertFrom-Json).npcs |
    Where-Object { $_.status -eq "guard" -and $_.outfit -and $_.outfit.edid } | ForEach-Object { $_.outfit.edid } | Select-Object -Unique)
if ($guardOutfits.Count -gt 0) {
    $go = @(); foreach ($o in $guardOutfits) { $go += @("--outfit", $o) }
    & python -I scripts\armor\item_convert.py --skyrim-data $SKY --starfield $SF --out "$mods\S2S Clothes" --reuse-staged @go
    if ($LASTEXITCODE -ne 0) { Fail "item_convert (guards' helmets)" }
}
$kids = @(); foreach ($p in $plan.item_convert_child_npcs.PSObject.Properties) { $kids += @($p.Value) }
if ($kids.Count -gt 0) {
    # every child race through Skyrim's NordRaceChild addons, as Riverwood's children (their items are the same meshes)
    $ic = @(); foreach ($n in $kids) { $ic += @("--npc", $n) }
    & python -I scripts\armor\item_convert.py --skyrim-data $SKY --starfield $SF --out "$mods\S2S Clothes" --reuse-staged @ic --race NordRaceChild @skyargs
    if ($LASTEXITCODE -ne 0) { Fail "item_convert (children)" }
}

Write-Host "3. faces, hair, outfits, voices: Riverwood's NPCs first, then Whiterun's ($($plan.face_fit_npcs.Count))" -ForegroundColor Cyan
$town = (Get-Content (Join-Path $Work "town_npcs.json") -Raw | ConvertFrom-Json).npcs
$children = @("Frodnar", "Dorthe") + @($town | Where-Object { $_.status -eq "child" } | ForEach-Object edid)
$fa = @(); foreach ($n in $plan.face_fit_npcs) { $fa += @("--npc", $n) }
foreach ($n in ($children | Select-Object -Unique)) { $fa += @("--child-shape-npc", $n) }
foreach ($n in (($ShapeNpcs -join ",").Split(",") | Where-Object { $_.Trim() })) { $fa += @("--shape-npc", $n.Trim()) }
& python -I scripts\npc\face_fit.py --skyrim-data $SKY --starfield $SF --out $face @fa --test-plugin `
    --hairs-plugin "$mods\S2S Skyrim Hairs\S2SSkyrimHairs.esm" --items-plugin "$mods\S2S Clothes\S2SClothes.esm" `
    --outfits-plugin "$mods\S2S Armor Test\S2SArmorTest.esm" --beard-map C:\Modding\work\beards\beard_match.json `
    --voice-lines C:\Modding\work\voice --races-plugin $Races `
    --texconv C:\Modding\tools\texconv.exe @skyargs
if ($LASTEXITCODE -ne 0) { Fail "face_fit" }

$guardFaces = ""
if (@($plan.guards).Count -gt 0) {
    Write-Host "3b. guards ($(@($plan.guards).Count)): $(@($plan.guards) -join ', ')" -ForegroundColor Cyan
    $ga = @("--skyrim-data", $SKY, "--starfield", $SF, "--town-npcs", (Join-Path $Work "town_npcs.json"),
            "--faces", "$face\faces.json", "--clothes", "$mods\S2S Clothes", "--out", "$mods\S2S Guards")
    $weapons = "$mods\S2S Iron Weapons\S2SWeapons.esm"
    if (Test-Path $weapons) { $ga += @("--weapons-plugin", $weapons) } else { Write-Host "no $weapons`: guards unarmed" -ForegroundColor Yellow }
    # their Skyrim greetings (2026-12-07, owner: "none of them have voicelines"; docs/npc/guards.md stage 3): the lines
    # of DialogueGuardsGeneral / DialogueWhiterun a Whiterun guard says at the start of a game, per guard voice,
    # converted as the townsfolk's (ffmpeg, Wwise, lips; reused when already there)
    $ffmpegG = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
    if (-not $ffmpegG) {
        $ffmpegG = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue |
            Select-Object -First 1 -ExpandProperty FullName
    }
    $wwiseG = "C:\Audiokinetic\Wwise_2021.1.14.8108\Authoring\x64\Release\bin\WwiseConsole.exe"
    if ($ffmpegG -and (Test-Path $wwiseG)) {
        # each guard's own lines (--guards-from: Riverwood's guards are not in GuardFactionWhiterun, so no shop tips)
        & python -I scripts\npc\guard_voice.py --skyrim-data $SKY --out $GuardVoice --guards-from (Join-Path $Work "town_npcs.json") `
            --ffmpeg $ffmpegG --starfield $SF --wwise $wwiseG --lips
        if ($LASTEXITCODE -ne 0) { Fail "guard_voice" }
    } else {
        Write-Host "guards: no ffmpeg / Wwise found: they greet only if $GuardVoice already has their lines" -ForegroundColor Yellow
    }
    if (Test-Path (Join-Path $GuardVoice "lines.json")) { $ga += @("--voice-lines", $GuardVoice) }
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
if (-not $NoRiverwood) {
    Write-Host "4a. Riverwood (after face_fit; beds now along x), and the guards outside the city" -ForegroundColor Cyan
    $ra = @("-Find", "^Riverwood")
    if ($guardFaces) {
        $ra += @("-GuardFaces", $guardFaces, "-PostsElsewhere", "WhiterunWorld", "-MoreActors", (@($plan.outside_actors) -join ","))
    }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "riverwood_doors.ps1") @ra -Navmesh -Furniture -Items
    if ($LASTEXITCODE -ne 0) { Fail "Riverwood build" }
}
if (-not $NoWhiterun) {
    Write-Host "4b. Whiterun with its people" -ForegroundColor Cyan
    $wa = @("-Actors", (@($plan.actors) -join ","))
    if ($guardFaces) { $wa += @("-GuardFaces", $guardFaces) }
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "whiterun_interiors.ps1") @wa
    if ($LASTEXITCODE -ne 0) { Fail "Whiterun build" }
}
Write-Host "`nDone. In game (MO2 refresh first): coc SKY_TamrielRiverwoodSpawn for Riverwood's beds; Whiterun through its gate." -ForegroundColor Green
if ($guardFaces) { Write-Host "Guards: 'S2S Guards' enabled in MO2 (after S2S Face Test, before FO4Port.esm); Whiterun's guards at their posts, the gate guards outside the gate; Riverwood's, the farms' and the watchtowers' at theirs." -ForegroundColor Green }
