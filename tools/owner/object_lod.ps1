# Distant-object LOD with exactly what Skyrim puts in LOD (2026-12-04): Skyrim's flagged statics through Skyrim's own
# LOD models, Visible When Distant references, the trees of Skyrim's tree LOD (scripts\terrain\object_lod_skyrim.py),
# written into the staged exterior in place; then reinstalls it. Starfield must be closed.
# Rerun after anything that adds or repoints objects (snow_bake.ps1, alt_textures.ps1): converted LOD meshes are reused.
#   powershell -ExecutionPolicy Bypass -File tools\owner\object_lod.ps1 [-TreeLevels "1,2"] [-NoInstall]
#   Undo (the object LOD as it was before the first run): the same with -Restore.
param(
    [string]$TreeLevels = "1,2",
    [string]$LodMeshLevels = "",
    [string]$Keep = "^SKY_(Road|Rock|DirtCliff|SnowDrift)|Tundra",
    [string]$Out = "C:\Modding\work\sky_lod",
    [string]$Staging = "C:\Modding\staging\skyrim_all",
    [string]$SKY = "C:\Games\Steam\steamapps\common\Skyrim Special Edition\Data",
    [string]$SF = "D:\SteamLibrary\steamapps\common\Starfield",
    [string]$Texconv = "C:\Modding\tools\texconv.exe",
    [switch]$NoInstall,
    [switch]$Restore
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Repo
function Fail($t) { Write-Host "FAILED: $t" -ForegroundColor Red; exit 1 }
if (-not $NoInstall -and (Get-Process Starfield -ErrorAction SilentlyContinue)) { Fail "Starfield is running: close it first" }
$a = @("--staging", $Staging, "--out", $Out, "--skyrim-data", $SKY, "--content-resources",
       "$SF\Tools\ContentResources.zip", "--texconv", $Texconv, "--starfield-data", "$SF\Data", "--tree-levels", $TreeLevels, "--keep=$Keep", "--lod-mesh-levels=$LodMeshLevels")
if ($Restore) { $a += "--restore" }
python -I scripts\terrain\object_lod_skyrim.py @a
if ($LASTEXITCODE -ne 0) { Fail "object_lod_skyrim" }
if ($NoInstall) { exit 0 }
if (Test-Path "$SF\Data\SkyrimExterior.deploy.json") {
    python -I scripts\deploy_skyrim_exterior.py uninstall --starfield $SF --staging $Staging
    if ($LASTEXITCODE -ne 0) { Fail "uninstall" }
}
python -I scripts\deploy_skyrim_exterior.py install --staging $Staging --starfield $SF
if ($LASTEXITCODE -ne 0) { Fail "install" }
if (Test-Path "$SF\Data\FO4Port.esm") {      # hide the statics FO4Port.esm replaces again (as riverwood_doors.ps1)
    $extPlugin = (Get-Content "$Staging\formids.json" -Raw | ConvertFrom-Json).plugin
    python -I scripts\terrain\apply_ref_overrides.py --from "$SF\Data\FO4Port.esm" --into "$SF\Data\$extPlugin"
    if ($LASTEXITCODE -ne 0) { Fail "apply_ref_overrides" }
}
Write-Host "`nIn game: look out from the Throat of the World / High Hrothgar (mountains, Whiterun, forests);" -ForegroundColor Green
Write-Host "snowy mountain trims should no longer be black from afar." -ForegroundColor Green
