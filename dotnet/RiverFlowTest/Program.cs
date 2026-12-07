// River flow test plugin (2026-12-07; docs/terrain/skyrim-tamriel.md "River flow test").
//   dotnet run -c Release -- <params.json>
// params: {"starfield_data", "exterior" (plugin file name), "planet" (plugin file name or null), "world" (EditorID),
//          "out" (path of the test plugin, e.g. ...\S2SRiverFlowTest.esm), "water_template" (WATR hex in Starfield.esm),
//          "activator_template" (ACTI hex in Starfield.esm),
//          "variants": [{"name", "velocity": [x, y, z] | null, "material": "materials\\...mat" | null,
//                        "water_template": WATR hex, optional (default the top-level one; the copy's colour)}],
//          "pieces": [{"ref": hex local FormID in the exterior plugin, "variant": name}]}
// Writes one plugin: per variant a copy of the water type (LinearVelocity set when given) and a copy of the water
// activator (its water type, and WaterMaterial when given); per piece a new reference of its variant's activator at the
// piece's own position / rotation / scale, in an override of the piece's exterior cell. The pieces themselves are hidden
// in the installed exterior plugin by scripts\terrain\river_flow_test.py (another plugin's overrides of the exterior's
// temporary references are not applied by the game: apply_ref_overrides.py, 2026-11-14), not here.
using System.Text.Json;
using Mutagen.Bethesda.Plugins;
using Mutagen.Bethesda.Plugins.Binary.Parameters;
using Mutagen.Bethesda.Plugins.Cache;
using Mutagen.Bethesda.Plugins.Records;
using Mutagen.Bethesda.Starfield;
using Noggog;

var prm = JsonDocument.Parse(File.ReadAllText(args[0])).RootElement;
string S(string k) => prm.GetProperty(k).GetString()!;
var release = StarfieldRelease.Starfield;
var data = S("starfield_data");
var sfEsm = ModKey.FromNameAndExtension("Starfield.esm");
var extKey = ModKey.FromNameAndExtension(S("exterior"));
ModKey? planetKey = prm.TryGetProperty("planet", out var pj) && pj.ValueKind == JsonValueKind.String
    ? ModKey.FromNameAndExtension(pj.GetString()!) : null;
var outPath = S("out");
var modKey = ModKey.FromNameAndExtension(Path.GetFileName(outPath));
var mod = new StarfieldMod(modKey, release);
mod.ModHeader.Flags |= StarfieldModHeader.HeaderFlag.Master;
uint next = 0x800;
FormKey NewKey() => new(modKey, next++);

using var sf = StarfieldMod.CreateFromBinaryOverlay(Path.Combine(data, "Starfield.esm"), release);
var masters = new Cache<IModMasterStyledGetter, ModKey>(x => x.ModKey);
masters.Set(new KeyedMasterStyle(sfEsm, MasterStyle.Full));
masters.Set(new KeyedMasterStyle(extKey, MasterStyle.Full));
var rp = new BinaryReadParameters { MasterFlagsLookup = masters };
using var ext = StarfieldMod.CreateFromBinaryOverlay(Path.Combine(data, extKey.FileName), release, rp);
using var planet = planetKey == null ? null
    : StarfieldMod.CreateFromBinaryOverlay(Path.Combine(data, planetKey.Value.FileName), release, rp);

var watrTpl = sf.Waters.First(w => w.FormKey.ID == Convert.ToUInt32(S("water_template"), 16));
var actiTpl = sf.Activators.First(a => a.FormKey.ID == Convert.ToUInt32(S("activator_template"), 16));
var wprop = typeof(Mutagen.Bethesda.Starfield.Activator).GetProperty("WaterType")
            ?? typeof(Mutagen.Bethesda.Starfield.Activator).GetProperty("Water")
            ?? throw new InvalidDataException("Mutagen Activator has no WaterType / Water link (WTFM)");

var variantBase = new Dictionary<string, FormKey>();
foreach (var v in prm.GetProperty("variants").EnumerateArray())
{
    var name = v.GetProperty("name").GetString()!;
    var acti = (Mutagen.Bethesda.Starfield.Activator)actiTpl.Duplicate(NewKey());
    acti.EditorID = "S2SRiverTest_" + name;
    if (v.TryGetProperty("velocity", out var vel) && vel.ValueKind == JsonValueKind.Array)
    {
        var tpl = v.TryGetProperty("water_template", out var wt) && wt.ValueKind == JsonValueKind.String
            ? sf.Waters.First(x => x.FormKey.ID == Convert.ToUInt32(wt.GetString(), 16)) : watrTpl;
        var w = (Water)tpl.Duplicate(NewKey());
        w.EditorID = "S2SRiverTestWater_" + name;
        w.LinearVelocity = new P3Float(vel[0].GetSingle(), vel[1].GetSingle(), vel[2].GetSingle());
        mod.Waters.Add(w);
        var link = wprop.GetValue(acti) ?? throw new InvalidDataException("Activator water link is null");
        link.GetType().GetMethod("SetTo", new[] { typeof(FormKey) })!.Invoke(link, new object[] { w.FormKey });
        Console.WriteLine($"  {name}: water type {w.FormKey} ({w.EditorID}, a copy of {tpl.EditorID}) velocity {w.LinearVelocity}");
    }
    if (v.TryGetProperty("material", out var mat) && mat.ValueKind == JsonValueKind.String)
    {
        acti.WaterMaterial = mat.GetString();
        Console.WriteLine($"  {name}: water material {acti.WaterMaterial}");
    }
    mod.Activators.Add(acti);
    variantBase[name] = acti.FormKey;
}

// the pieces' cells in the exterior plugin
var want = new Dictionary<uint, string>();
foreach (var p in prm.GetProperty("pieces").EnumerateArray())
    want[Convert.ToUInt32(p.GetProperty("ref").GetString(), 16)] = p.GetProperty("variant").GetString()!;
var wg = ext.Worldspaces.First(w => w.EditorID == S("world"));
var wLast = (IWorldspaceGetter?)planet?.Worldspaces.FirstOrDefault(w => w.FormKey == wg.FormKey) ?? wg;
var wo = wLast.DeepCopy(new Worldspace.TranslationMask(defaultOn: true) { SubCells = false, TopCell = false });
wo.OffsetData = null;
wo.CellSizeData = null;
var topLast = wLast.TopCell ?? wg.TopCell!;
wo.TopCell = topLast.DeepCopy(new Cell.TranslationMask(defaultOn: true) { Persistent = false, Temporary = false });
var cellMask = new Cell.TranslationMask(defaultOn: true) { Persistent = false, Temporary = false, NavigationMeshes = false };
var blocks = new Dictionary<(int, int), WorldspaceBlock>();
var subs = new Dictionary<(int, int), WorldspaceSubBlock>();
var cells = new Dictionary<FormKey, Cell>();
int placed = 0;
foreach (var blk in wg.SubCells)
foreach (var sb in blk.Items)
foreach (var c in sb.Items)
foreach (var r in c.Temporary)
{
    if (r is not IPlacedObjectGetter po || r.FormKey.ModKey != extKey || !want.TryGetValue(r.FormKey.ID, out var variant))
        continue;
    if (!cells.TryGetValue(c.FormKey, out var co))
    {
        if (!blocks.TryGetValue((blk.BlockNumberX, blk.BlockNumberY), out var bo))
        {
            bo = new WorldspaceBlock { BlockNumberX = blk.BlockNumberX, BlockNumberY = blk.BlockNumberY, GroupType = GroupTypeEnum.ExteriorCellBlock };
            blocks[(blk.BlockNumberX, blk.BlockNumberY)] = bo;
            wo.SubCells.Add(bo);
        }
        if (!subs.TryGetValue((sb.BlockNumberX, sb.BlockNumberY), out var so))
        {
            so = new WorldspaceSubBlock { BlockNumberX = sb.BlockNumberX, BlockNumberY = sb.BlockNumberY, GroupType = GroupTypeEnum.ExteriorCellSubBlock };
            subs[(sb.BlockNumberX, sb.BlockNumberY)] = so;
            bo.Items.Add(so);
        }
        co = c.DeepCopy(cellMask);
        so.Items.Add(co);
        cells[c.FormKey] = co;
    }
    co.Temporary.Add(new PlacedObject(NewKey(), release)
    {
        Base = new FormLinkNullable<IPlaceableObjectGetter>(variantBase[variant]),
        Position = po.Position,
        Rotation = po.Rotation,
        Scale = po.Scale,
    });
    placed++;
}
mod.Worldspaces.Add(wo);
mod.ModHeader.Stats.NextFormID = next;
var loadOrder = new[] { (ModKey?)sfEsm, extKey, planetKey }.Where(k => k != null).Select(k => k!.Value).ToArray();
mod.BeginWrite.ToPath(outPath).WithLoadOrder(loadOrder)
    .WithKnownMasters(loadOrder.Select(k => new KeyedMasterStyle(k, MasterStyle.Full)).ToArray()).Write();
Console.WriteLine($"wrote {outPath}: {variantBase.Count} variants, {placed} of {want.Count} pieces placed in {cells.Count} cells");
if (placed != want.Count) { Console.Error.WriteLine("not every piece was found in the exterior plugin"); return 1; }
return 0;
