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
// overlay <out.json> <plugin>... (2026-12-02, owner: "It should become Skyrims Lux but let's make it reversible"): the
// lighting a lighting mod (Lux) leaves in every interior cell it touches, plugins in load order (Skyrim.esm first), in
// the shape fo4sf.lightoverlay applies to an interior export: per cell its XCLL / lighting template / image space and
// every placed light with its base resolved through the whole load order; the image spaces those cells use. Only the
// converter's --lighting-overlay reads it: without that flag the build stays on vanilla Skyrim.
if (args.Length >= 3 && args[0] == "overlay")
{
    var mods = args.Skip(2).Select(p => SkyrimMod.CreateFromBinaryOverlay(p, SkyrimRelease.SkyrimSE)).ToList();
    var lcAll = mods.ToImmutableLinkCache();
    var names = mods.Select(m => m.ModKey.FileName.String).ToList();
    int[] Rgb(Color c) => new[] { (int)c.R, c.G, c.B };
    object Amb6(IAmbientColorsGetter a) => new Dictionary<string, int[]> {
        ["x+"] = Rgb(a.DirectionalXPlus), ["x-"] = Rgb(a.DirectionalXMinus), ["y+"] = Rgb(a.DirectionalYPlus),
        ["y-"] = Rgb(a.DirectionalYMinus), ["z+"] = Rgb(a.DirectionalZPlus), ["z-"] = Rgb(a.DirectionalZMinus) };
    var cellKeys = new List<FormKey>();
    foreach (var m in mods.Skip(1))
        foreach (var blk in m.Cells.Records)
            foreach (var sub in blk.SubBlocks)
                foreach (var c in sub.Cells)
                    if (c.Flags.HasFlag(Cell.Flag.IsInteriorCell) && !cellKeys.Contains(c.FormKey)) cellKeys.Add(c.FormKey);
    var cellsOut = new SortedDictionary<string, object>(StringComparer.OrdinalIgnoreCase);
    var imageSpaces = new SortedDictionary<string, object>();
    int unresolvedAll = 0;
    foreach (var ck in cellKeys)
    {
        ICellGetter? win = null; string winMod = "";
        var refs = new Dictionary<FormKey, (IPlacedObjectGetter r, string placedBy, string lastBy)>();
        foreach (var m in mods)
            foreach (var blk in m.Cells.Records)
                foreach (var sub in blk.SubBlocks)
                    foreach (var c in sub.Cells.Where(c => c.FormKey == ck))
                    {
                        win = c; winMod = m.ModKey.FileName;
                        foreach (var r in c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>())
                            refs[r.FormKey] = (r, refs.TryGetValue(r.FormKey, out var old) ? old.placedBy : m.ModKey.FileName, m.ModKey.FileName);
                    }
        if (win == null || string.IsNullOrEmpty(win.EditorID)) continue;
        var cellLights = new List<object>();
        var added = new Dictionary<string, int>();
        var unresolvedKeys = new SortedSet<string>();
        int unresolved = 0;
        foreach (var (r, placedBy, lastBy) in refs.Values)
        {
            if (!r.Base.TryResolve(lcAll, out var b)) { unresolved++; unresolvedKeys.Add(r.Base.FormKey.ToString()); continue; }
            var p = r.Placement;
            if (b is ILightGetter L && p != null)
            {
                cellLights.Add(new
                {
                    formkey = r.FormKey.ToString(), placed_by = placedBy, last_by = lastBy, base_editor_id = L.EditorID ?? "",
                    base_formkey = L.FormKey.ToString(), base_by = L.FormKey.ModKey.FileName.String,
                    radius = L.Radius, color = Rgb(L.Color), flags = (int)L.Flags, fade = L.FadeValue, fov = L.FOV,
                    falloff_exponent = L.FalloffExponent, flicker_period = L.FlickerPeriod,
                    flicker_intensity = L.FlickerIntensityAmplitude, flicker_movement = L.FlickerMovementAmplitude,
                    model = L.Model?.File.ToString() ?? "", xrds = r.Radius, xlig_fade = r.LightData?.FadeOffset,
                    xlig_fov = r.LightData?.FovOffset, record_flags = r.MajorRecordFlagsRaw, deleted = r.IsDeleted,
                    enable_parent = r.EnableParent == null ? null : new { reference = r.EnableParent.Reference.FormKey.ToString(), flags = (int)r.EnableParent.Flags },
                    pos = new[] { p.Position.X, p.Position.Y, p.Position.Z }, rot = new[] { p.Rotation.X, p.Rotation.Y, p.Rotation.Z },
                    scale = r.Scale ?? 1f
                });
            }
            else if (placedBy != names[0])
            {
                var k = $"{b.GetType().Name.Replace("BinaryOverlay", "")} {b.EditorID}";
                added[k] = added.GetValueOrDefault(k) + 1;
            }
        }
        unresolvedAll += unresolved;
        var X = win.Lighting;
        object? xcll = X == null ? null : new
        {
            ambient = Rgb(X.AmbientColor), directional = Rgb(X.DirectionalColor), fog_near_color = Rgb(X.FogNearColor),
            directional_rotation = new[] { X.DirectionalRotationXY, X.DirectionalRotationZ }, directional_fade = X.DirectionalFade,
            directional_ambient = Amb6(X.AmbientColors), fog_far_color = Rgb(X.FogFarColor),
            light_fade_begin = X.LightFadeBegin, light_fade_end = X.LightFadeEnd, inherits = (int)X.Inherits
        };
        object? tmpl = null;
        if (win.LightingTemplate.TryResolve(lcAll, out var t))
            tmpl = new { editor_id = t.EditorID, formkey = t.FormKey.ToString(), ambient = Rgb(t.AmbientColor), directional = Rgb(t.DirectionalColor),
                         directional_rotation = new[] { t.DirectionalRotationXY, t.DirectionalRotationZ }, directional_fade = t.DirectionalFade,
                         directional_ambient = Amb6(t.DirectionalAmbientColors) };
        string? ims = null;
        if (win.ImageSpace.TryResolve(lcAll, out var im))
        {
            ims = im.FormKey.ToString();
            if (!imageSpaces.ContainsKey(ims))
            {
                var d = new Dictionary<string, object?> { ["editor_id"] = im.EditorID ?? "" };
                if (im.Hdr is { } h) d["hdr"] = new { eye_adapt_speed = h.EyeAdaptSpeed, bloom_scale = h.BloomScale, white = h.White, eye_adapt_strength = h.EyeAdaptStrength };
                if (im.Cinematic is { } cn) d["cinematic"] = new { saturation = cn.Saturation, brightness = cn.Brightness, contrast = cn.Contrast };
                if (im.Tint is { } tn) d["tint"] = new[] { tn.Amount, tn.Color.R / 255f, tn.Color.G / 255f, tn.Color.B / 255f };
                imageSpaces[ims] = d;
            }
        }
        cellsOut[win.EditorID] = new { formkey = ck.ToString(), winner = winMod, xcll, template = tmpl, image_space = ims,
                                       unresolved, unresolved_bases = unresolvedKeys, lights = cellLights, other_refs_added = added };
    }
    var jo = new JsonSerializerOptions { WriteIndented = true, NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowNamedFloatingPointLiterals };
    File.WriteAllText(args[1], JsonSerializer.Serialize(new { schema = 1, plugins = names, cells = cellsOut, image_spaces = imageSpaces }, jo));
    Console.WriteLine($"{args[1]}: {cellsOut.Count} interior cells from {string.Join(" + ", names)}, {imageSpaces.Count} image spaces, {unresolvedAll} references with an unresolved base");
    return 0;
}
// lights <out.json> <EditorID substring> <plugin>... (2026-12-02, owner: "Could you just look at Lux and see if it teaches
// us anything"): the interior cells whose EditorID holds the substring, as the plugins (in load order) leave them: the
// winning cell record (template, XCLL), every placed light (base fields, the reference's XRDS / XLIG / flags, which
// plugin placed it and which last touched it) and a count of the other references by base record type and plugin
if (args.Length >= 4 && args[0] == "lights")
{
    var mods = args.Skip(3).Select(p => SkyrimMod.CreateFromBinaryOverlay(p, SkyrimRelease.SkyrimSE)).ToList();
    var lcAll = mods.ToImmutableLinkCache();
    string Fk(FormKey k) => k.ToString();
    var cellsOut = new List<object>();
    var cellKeys = new List<FormKey>();
    foreach (var m in mods)
        foreach (var blk in m.Cells.Records)
            foreach (var sub in blk.SubBlocks)
                foreach (var c in sub.Cells)
                    if ((c.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase) && !cellKeys.Contains(c.FormKey))
                        cellKeys.Add(c.FormKey);
    foreach (var ck in cellKeys)
    {
        ICellGetter? win = null; string winMod = "";
        var refs = new Dictionary<FormKey, (IPlacedObjectGetter r, string placedBy, string lastBy)>();
        foreach (var m in mods)
            foreach (var blk in m.Cells.Records)
                foreach (var sub in blk.SubBlocks)
                    foreach (var c in sub.Cells.Where(c => c.FormKey == ck))
                    {
                        win = c; winMod = m.ModKey.FileName;
                        foreach (var r in c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>())
                            refs[r.FormKey] = (r, refs.TryGetValue(r.FormKey, out var old) ? old.placedBy : m.ModKey.FileName, m.ModKey.FileName);
                    }
        if (win == null) continue;
        var cellLights = new List<object>();
        var others = new Dictionary<string, int>();
        int unresolved = 0;
        foreach (var (r, placedBy, lastBy) in refs.Values)
        {
            if (!r.Base.TryResolve(lcAll, out var b)) { unresolved++; continue; }
            if (b is ILightGetter L)
            {
                var p = r.Placement;
                cellLights.Add(new
                {
                    @ref = Fk(r.FormKey), placedBy, lastBy, @base = L.EditorID, baseKey = Fk(L.FormKey),
                    radius = L.Radius, colour = new[] { (int)L.Color.R, L.Color.G, L.Color.B }, fade = L.FadeValue,
                    flags = L.Flags.ToString(), fov = L.FOV, model = L.Model?.File.ToString(),
                    xrds = r.Radius, xligFade = r.LightData?.FadeOffset, xligFov = r.LightData?.FovOffset,
                    disabled = r.MajorRecordFlagsRaw & 0x800, deleted = r.IsDeleted, enableParent = r.EnableParent != null,
                    pos = p == null ? null : new[] { p.Position.X, p.Position.Y, p.Position.Z },
                    rot = p == null ? null : new[] { p.Rotation.X, p.Rotation.Y, p.Rotation.Z }
                });
            }
            else
            {
                var k = $"{b.GetType().Name.Replace("BinaryOverlay", "")} {placedBy} {b.EditorID}";
                others[k] = others.GetValueOrDefault(k) + 1;
            }
        }
        var X = win.Lighting;
        object? tmpl = null;
        if (win.LightingTemplate.TryResolve(lcAll, out var t))
            tmpl = new { t.EditorID, key = Fk(t.FormKey), amb = new[] { (int)t.AmbientColor.R, t.AmbientColor.G, t.AmbientColor.B },
                         dir = new[] { (int)t.DirectionalColor.R, t.DirectionalColor.G, t.DirectionalColor.B },
                         t.DirectionalFade, t.FogNear, t.FogFar, t.LightFadeStartDistance, t.LightFadeEndDistance };
        cellsOut.Add(new
        {
            cell = win.EditorID, key = Fk(ck), winner = winMod, flags = win.Flags.ToString(), template = tmpl,
            imageSpace = win.ImageSpace.FormKey.ToString(),
            xcll = X == null ? null : new { inherits = X.Inherits.ToString(), amb = new[] { (int)X.AmbientColor.R, X.AmbientColor.G, X.AmbientColor.B },
                                           dir = new[] { (int)X.DirectionalColor.R, X.DirectionalColor.G, X.DirectionalColor.B }, X.DirectionalFade,
                                           X.FogNear, X.FogFar, X.LightFadeBegin, X.LightFadeEnd },
            unresolved, lights = cellLights, others
        });
    }
    File.WriteAllText(args[1], JsonSerializer.Serialize(cellsOut, new JsonSerializerOptions { WriteIndented = true }));
    Console.WriteLine($"{args[1]}: {cellsOut.Count} cells");
    // the cells' lighting templates and image spaces in Mutagen's own print (every field)
    var printed = new HashSet<FormKey>();
    using var txt = new StreamWriter(Path.ChangeExtension(args[1], ".records.txt"));
    foreach (var ck in cellKeys)
    {
        if (!lcAll.TryResolve<ICellGetter>(ck, out var c)) continue;
        var jo = new JsonSerializerOptions { WriteIndented = true, ReferenceHandler = System.Text.Json.Serialization.ReferenceHandler.IgnoreCycles,
                                             NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowNamedFloatingPointLiterals };
        if (c.LightingTemplate.TryResolve(lcAll, out var t) && printed.Add(t.FormKey))
            txt.WriteLine($"== {t.EditorID} {t.FormKey}\n" + JsonSerializer.Serialize((LightingTemplate)t.DeepCopy(), jo));
        if (c.ImageSpace.TryResolve(lcAll, out var im) && printed.Add(im.FormKey))
            txt.WriteLine($"== {im.EditorID} {im.FormKey}\n" + JsonSerializer.Serialize((ImageSpace)im.DeepCopy(), jo));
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
