// SkyLightTwin (2026-12-01, owner: "What tests can we run to definitely figure out the rest of the lighting unknowns" -
// "Yes build it"): a Skyrim SE test plugin from a JSON spec (scripts/interior/light_calib.py make --twin), the Skyrim
// twin of Starfield's light-spread cell: floor pads and ladders of vanilla Skyrim statics under lights copied from a
// vanilla Skyrim light (radius, colour, fade, shadow flag set per light), in one interior cell that takes its lighting
// template and image space from the spec. Usage:
//   dotnet run --project dotnet\SkyLightTwin -- <spec.json> <out.esp> <Skyrim.esm>
using System.Drawing;
using System.Globalization;
using System.Text.Json;
using Mutagen.Bethesda;
using Mutagen.Bethesda.Plugins;
using Mutagen.Bethesda.Plugins.Records;
using Mutagen.Bethesda.Skyrim;
using Noggog;

// cells <Skyrim.esm> <EditorID substring>: interior cells' flags, lighting template, image space and XCLL (2026-12-02,
// owner: "Can you figure out how Skyrim handles that window boost. Is it based on time of day, location, type of window")
if (args.Length >= 3 && args[0] == "cells")
{
    using var esm = SkyrimMod.CreateFromBinaryOverlay(args[1], SkyrimRelease.SkyrimSE);
    var lc = esm.ToImmutableLinkCache();
    foreach (var blk in esm.Cells.Records)
        foreach (var sub in blk.SubBlocks)
            foreach (var c in sub.Cells.Where(c => (c.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase)))
            {
                var L = c.Lighting;
                var ltName = c.LightingTemplate.TryResolve(lc, out var t) ? t.EditorID : c.LightingTemplate.FormKey.ToString();
                var ims = c.ImageSpace.TryResolve(lc, out var im) ? im.EditorID : c.ImageSpace.FormKey.ToString();
                Console.WriteLine($"{c.EditorID,-36} flags [{c.Flags}] template {ltName} imagespace {ims} skyregion {c.SkyAndWeatherFromRegion.FormKey}" +
                    (L == null ? "  no XCLL" : $"  XCLL inherits [{L.Inherits}] amb {L.AmbientColor.R},{L.AmbientColor.G},{L.AmbientColor.B} dir {L.DirectionalColor.R},{L.DirectionalColor.G},{L.DirectionalColor.B} rot {L.DirectionalRotationXY}/{L.DirectionalRotationZ} fade {L.DirectionalFade}"));
            }
    return 0;
}
if (args.Length < 3) { Console.Error.WriteLine("usage: SkyLightTwin <spec.json> <out.esp> <Skyrim.esm>"); return 2; }
var spec = JsonDocument.Parse(File.ReadAllText(args[0])).RootElement;
var skyKey = ModKey.FromNameAndExtension("Skyrim.esm");
using var sky = SkyrimMod.CreateFromBinaryOverlay(args[2], SkyrimRelease.SkyrimSE);
var mod = new SkyrimMod(ModKey.FromFileName(Path.GetFileName(args[1])), SkyrimRelease.SkyrimSE);
FormKey Sk(string hex) => new FormKey(skyKey, Convert.ToUInt32(hex, 16));
const float D2R = (float)(Math.PI / 180);

var tplKey = Sk(spec.GetProperty("light_template").GetString()!);
var tpl = sky.Lights.FirstOrDefault(l => l.FormKey == tplKey)
          ?? throw new InvalidOperationException($"light template {tplKey} not in Skyrim.esm");
var bases = new Dictionary<string, FormKey>();
FormKey LightBase(JsonElement L)
{
    var c = L.GetProperty("color");
    uint radius = (uint)Math.Round(L.GetProperty("radius").GetDouble());
    float fade = L.GetProperty("fade").GetSingle();
    bool shadow = L.TryGetProperty("shadow", out var sh) && sh.GetBoolean();
    var key = string.Create(CultureInfo.InvariantCulture, $"{radius}:{c[0]},{c[1]},{c[2]}:{fade:0.#####}:{shadow}");
    if (bases.TryGetValue(key, out var have)) return have;
    var nl = (Light)tpl.Duplicate(mod.GetNextFormKey());
    nl.EditorID = $"S2STwinLight{bases.Count:D3}";
    nl.Radius = radius;
    nl.Color = Color.FromArgb(0, c[0].GetInt32(), c[1].GetInt32(), c[2].GetInt32());
    nl.FadeValue = fade;
    nl.FalloffExponent = 1f;
    nl.FlickerIntensityAmplitude = 0f;
    nl.FlickerMovementAmplitude = 0f;
    // a plain, steady light: the template's flicker / pulse / spot bits off; shadow: Skyrim's omni shadow light
    nl.Flags = shadow ? Light.Flag.ShadowOmnidirectional : 0;
    mod.Lights.Add(nl);
    bases[key] = nl.FormKey;
    return nl.FormKey;
}

var cell = new Cell(mod.GetNextFormKey(), SkyrimRelease.SkyrimSE)
{
    EditorID = spec.GetProperty("cell").GetString(),
    Flags = Cell.Flag.IsInteriorCell,
};
if (spec.TryGetProperty("lighting_template", out var lt) && lt.GetString() is { Length: > 0 } ltHex) cell.LightingTemplate.SetTo(Sk(ltHex));
if (spec.TryGetProperty("image_space", out var isp) && isp.GetString() is { Length: > 0 } isHex) cell.ImageSpace.SetTo(Sk(isHex));
// the cell's own lighting (spec "cell_lighting"): ambient, directional, directional ambient cube, no fog, nothing
// inherited from the template (2026-12-01: Dragonsreach's template fog hid the pads from 18 m up)
if (spec.TryGetProperty("cell_lighting", out var cl) && cl.ValueKind == JsonValueKind.Object)
{
    Color C(string k) { var a = cl.GetProperty(k); return Color.FromArgb(0, a[0].GetInt32(), a[1].GetInt32(), a[2].GetInt32()); }
    var dal = cl.GetProperty("directional_ambient");
    Color D(string k) { var a = dal.GetProperty(k); return Color.FromArgb(0, a[0].GetInt32(), a[1].GetInt32(), a[2].GetInt32()); }
    cell.Lighting = new CellLighting
    {
        AmbientColor = C("ambient"), DirectionalColor = C("directional"), FogNearColor = Color.Black, FogFarColor = Color.Black,
        FogNear = 0f, FogFar = 1_000_000f, FogClipDistance = 1_000_000f, FogPower = 1f, FogMax = 0f,
        DirectionalRotationXY = 0, DirectionalRotationZ = 0, DirectionalFade = 1f,
        LightFadeBegin = 100_000f, LightFadeEnd = 200_000f, Inherits = 0,
        AmbientColors = new AmbientColors
        {
            DirectionalXPlus = D("x+"), DirectionalXMinus = D("x-"), DirectionalYPlus = D("y+"), DirectionalYMinus = D("y-"),
            DirectionalZPlus = D("z+"), DirectionalZMinus = D("z-"), Specular = Color.Black, Scale = 1f,
        },
    };
}

P3Float V(JsonElement a) => new(a[0].GetSingle(), a[1].GetSingle(), a[2].GetSingle());
int statics = 0, lights = 0;
foreach (var s in spec.GetProperty("statics").EnumerateArray())
{
    var rot = s.TryGetProperty("rot_deg", out var rd) ? V(rd) : new P3Float(0, 0, 0);
    var po = new PlacedObject(mod.GetNextFormKey(), SkyrimRelease.SkyrimSE)
    {
        Base = new FormLinkNullable<IPlaceableObjectGetter>(Sk(s.GetProperty("base").GetString()!)),
        Placement = new Placement { Position = V(s.GetProperty("pos")), Rotation = new P3Float(rot.X * D2R, rot.Y * D2R, rot.Z * D2R) },
        Scale = s.TryGetProperty("scale", out var sc) ? sc.GetSingle() : 1f,
    };
    cell.Temporary.Add(po);
    statics++;
}
foreach (var L in spec.GetProperty("lights").EnumerateArray())
{
    var po = new PlacedObject(mod.GetNextFormKey(), SkyrimRelease.SkyrimSE)
    {
        Base = new FormLinkNullable<IPlaceableObjectGetter>(LightBase(L)),
        Placement = new Placement { Position = V(L.GetProperty("pos")), Rotation = new P3Float(0, 0, 0) },
    };
    cell.Temporary.Add(po);
    lights++;
}
var id = cell.FormKey.ID;
mod.Cells.Records.Add(new CellBlock
{
    BlockNumber = (int)(id % 10), GroupType = GroupTypeEnum.InteriorCellBlock,
    SubBlocks = { new CellSubBlock { BlockNumber = (int)(id / 10 % 10), GroupType = GroupTypeEnum.InteriorCellSubBlock, Cells = { cell } } },
});
mod.WriteToBinary(args[1]);
Console.WriteLine($"{Path.GetFileName(args[1])}: cell {cell.EditorID} with {statics} statics, {lights} lights ({bases.Count} light records)");
return 0;
