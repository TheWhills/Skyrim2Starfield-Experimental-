// Inspect Starfield.esm: interior cells and their lighting templates, light records.
//   dotnet run -- <Starfield.esm> cells <substr>     interior cells (EditorID contains substr) + lighting template
//   dotnet run -- <Starfield.esm> lights <substr>    LIGH records (EditorID contains substr) + radius/colour
//   dotnet run -- <Starfield.esm> templates          lighting templates in use by interior cells (most used first)
// Terrain (read-only, docs/terrain/architecture.md):
//   wrld [substr]            every WRLD with terrain/planet/parent fields      sfbk [substr]   every SurfaceBlock (BTD path, sizes)
//   planetworlds             planets registering master worldspaces            wcells <WRLD> [out.tsv]   cells + ref positions
//   form <hex>... | form type:<TypePrefix> <EditorID substr>   one-level dump of any record      landcount
//   layers <WRLD> [layer substr]   refs per layer; refs (and their bases) of matching layers
//   list <TypePrefix> [EditorID substr]   FormKey + EditorID of every matching record (e.g. list Water)
//   lightstats [EditorID substr]   Starfield's lights grouped by type / flags / adaptive, with lumen / radius / falloff
//                                  spreads, and the three bases the interiors have used
//   imgsdump <out dir> [hex | EditorID substr]...   image spaces' REFL / RDIF blobs to files + their strings (default:
//                                                   the 15 most used by cells and the ones the interiors have tried)
// Note: opening a plugin other than Starfield.esm needs a master flag lookup (not implemented).
using Mutagen.Bethesda.Plugins.Cache;
using Mutagen.Bethesda.Starfield;

if (args.Length > 0 && args[0] == "members")   // members <type name>...: an enum's values or a type's properties
{                                              // (2026-12-01, owner: "probe starfields shaders and lights and shadow system")
    var all = AppDomain.CurrentDomain.GetAssemblies().Concat(new[] { typeof(StarfieldMod).Assembly }).Distinct()
        .SelectMany(a => { try { return a.GetTypes(); } catch (System.Reflection.ReflectionTypeLoadException e) { return e.Types.OfType<Type>().ToArray(); } });
    foreach (var name in args.Skip(1))
        foreach (var ty in all.Where(x => x.FullName == name || x.FullName == "Mutagen.Bethesda.Starfield." + name))
        {
            Console.WriteLine($"== {ty.FullName}");
            if (ty.IsEnum)
                foreach (var v in Enum.GetValues(ty)) Console.WriteLine($"  {v} = {Convert.ToInt64(v)}");
            else
                foreach (var p in ty.GetProperties().Where(p => p.DeclaringType == ty)) Console.WriteLine($"  {p.Name} : {p.PropertyType.Name}");
        }
    return;
}
if (args.Length > 0 && args[0] == "reflect")
{
    foreach (var asm in AppDomain.CurrentDomain.GetAssemblies().Concat(new[] { typeof(Mutagen.Bethesda.Plugins.ModKey).Assembly, typeof(StarfieldMod).Assembly }).Distinct())
        foreach (var ty in asm.GetTypes().Where(x => x.Name.Contains(args[1])))
            Console.WriteLine(ty.FullName);
    return;
}
using var mod = StarfieldMod.CreateFromBinaryOverlay(args[0], StarfieldRelease.Starfield);
var cells = mod.Cells.Records.SelectMany(b => b.SubBlocks).SelectMany(s => s.Cells).ToList();
var cache = mod.ToImmutableLinkCache();
string Name(Mutagen.Bethesda.Plugins.FormKey fk) =>
    cache.TryResolve<ILightingTemplateGetter>(fk, out var t) ? (t.EditorID ?? "") : "";

switch (args[1])
{
    case "cells":
        foreach (var c in cells.Where(c => (c.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase)).Take(40))
            Console.WriteLine($"{c.EditorID}  {c.FormKey}  template={c.LightingTemplate.FormKey} {Name(c.LightingTemplate.FormKey)}  refs={c.Temporary.Count}");
        break;
    case "templates":
        foreach (var g in cells.Where(c => !c.LightingTemplate.IsNull).GroupBy(c => c.LightingTemplate.FormKey)
                     .OrderByDescending(g => g.Count()).Take(25))
            Console.WriteLine($"{g.Count(),5}  {g.Key}  {Name(g.Key)}  e.g. {g.First().EditorID}");
        break;
    case "statics":
        foreach (var s in mod.Statics.Where(s => (s.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase)).Take(30))
            Console.WriteLine($"{s.EditorID}  {s.FormKey}  model={s.Model?.File}");
        break;
    case "doors":
        foreach (var d in mod.Doors.Where(d => (d.Model?.File?.ToString() ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase)).Take(3))
        {
            Console.WriteLine($"== {d.EditorID} {d.FormKey} model={d.Model?.File}");
            foreach (var p in d.GetType().GetProperties())
            {
                object? v; try { v = p.GetValue(d); } catch { continue; }
                var s = v switch { null => "null", string str => str, System.Collections.IEnumerable e and not string => "[" + string.Join(", ", e.Cast<object>().Take(6)) + "]", _ => v.ToString() };
                if (s != null && s.Length > 160) s = s.Substring(0, 160);
                Console.WriteLine($"   {p.Name} = {s}");
            }
        }
        break;
    case "agc":
        foreach (var d in mod.Doors.Where(d => (d.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase)).Take(int.Parse(args.Length > 3 ? args[3] : "3")))
        {
            Console.WriteLine($"== {d.EditorID} {d.FormKey} model={d.Model?.File} flags={d.Flags}");
            foreach (var c in d.Components)
                foreach (var p in c.GetType().GetProperties())
                {
                    object? v; try { v = p.GetValue(c); } catch { continue; }
                    Console.WriteLine($"   {c.GetType().Name.Replace("BinaryOverlay","")}.{p.Name} = {v}");
                }
        }
        break;
    case "celldump":
        foreach (var c in cells.Where(c => string.Equals(c.EditorID, args[2], StringComparison.OrdinalIgnoreCase)).Take(1))
            foreach (var p in c.GetType().GetProperties())
            {
                object? v; try { v = p.GetValue(c); } catch { continue; }
                if (v == null || p.Name is "Temporary" or "Persistent" or "NavigationMeshes") continue;
                var s = v.ToString() ?? ""; if (s.Length > 140) s = s.Substring(0, 140);
                Console.WriteLine($"   {p.Name} = {s}");
            }
        break;
    case "graphs":   // every DOOR grouped by animation graph (ANAM) + skeleton: which vanilla doors slide, swing, lift
        foreach (var g in mod.Doors.Select(d => (d, agc: d.Components.OfType<IAnimationGraphComponentGetter>().FirstOrDefault()))
                     .Where(x => x.agc != null).GroupBy(x => x.agc!.ANAM ?? "").OrderByDescending(g => g.Count()))
        {
            Console.WriteLine($"{g.Count(),5}  {g.Key}");
            foreach (var x in g.Take(4))
                Console.WriteLine($"         {x.d.EditorID}  {x.d.FormKey}  {x.d.Model?.File}  rig={x.agc!.BNAM}");
        }
        break;
    case "doorprops":
        foreach (var p in typeof(Mutagen.Bethesda.Starfield.Door).GetProperties()) Console.WriteLine($"{p.PropertyType} {p.Name}");
        break;
    case "imgs":
        {
            var useCount = cells.Where(c => !c.ImageSpace.IsNull).GroupBy(c => c.ImageSpace.FormKey).ToDictionary(g => g.Key, g => g.Count());
            foreach (var i in mod.ImageSpaces.OrderByDescending(i => useCount.GetValueOrDefault(i.FormKey)).Take(30))
                Console.WriteLine($"{useCount.GetValueOrDefault(i.FormKey),5}  {i.FormKey}  {i.EditorID}");
        }
        break;
    case "lightstats":   // lightstats [EditorID substr]: how Starfield's own lights are set (2026-11-21, lighting-model.md)
        {
            var sub = args.Length > 2 ? args[2] : "";
            var ls = mod.Lights.Where(l => (l.EditorID ?? "").Contains(sub, StringComparison.OrdinalIgnoreCase)).ToList();
            Console.WriteLine($"# {ls.Count} LIGH");
            foreach (var g in ls.GroupBy(l => $"type={l.Type} flags=[{l.Flags}] adaptive={l.UseAdaptiveLighting} majorAdaptive={(l.MajorFlags & Light.MajorFlag.AdaptiveLighting) != 0}")
                         .OrderByDescending(g => g.Count()))
            {
                static string Q(IEnumerable<double> xs)
                {
                    var v = xs.OrderBy(x => x).ToList();
                    if (v.Count == 0) return "-";
                    double P(double q) => v[(int)Math.Round((v.Count - 1) * q)];
                    return $"{P(0.1):0.##} / {P(0.5):0.##} / {P(0.9):0.##}";
                }
                Console.WriteLine($"{g.Count(),6}  {g.Key}");
                Console.WriteLine($"        lumens p10/50/90 {Q(g.Select(l => (double)l.PbrLuminousPowerLm))}  radius {Q(g.Select(l => (double)l.Radius))}" +
                                  $"  falloff exp {Q(g.Select(l => (double)l.FalloffExponent))}  radius falloff exp {Q(g.Select(l => (double)l.RadiusFalloutExponent))}" +
                                  $"  adaptive Ec {Q(g.Select(l => (double)l.AdaptiveLightEc))} EV100 {Q(g.Select(l => (double)l.AdaptiveLightEv100Min))}..{Q(g.Select(l => (double)l.AdaptiveLightEv100Max))}");
                foreach (var l in g.Take(3))
                    Console.WriteLine($"        e.g. {l.FormKey.ID:X6} {l.EditorID}  {l.PbrLuminousPowerLm} lm  {l.Radius:0.##} m  falloff {l.FalloffExponent:0.##}/{l.RadiusFalloutExponent:0.##}  shadowOffset {l.ShadowOffset:0.##}  layer {l.Layer}");
            }
            foreach (var id in new uint[] { 0x3197A6, 0x3197A4, 0x03D38C })
                foreach (var l in mod.Lights.Where(l => l.FormKey.ID == id))
                    Console.WriteLine($"## {id:X6} {l.EditorID}: type {l.Type} flags [{l.Flags}] major [{l.MajorFlags}] {l.PbrLuminousPowerLm} lm {l.Radius:0.##} m " +
                                      $"falloff {l.FalloffExponent}/{l.RadiusFalloutExponent} adaptive {l.UseAdaptiveLighting} Ec {l.AdaptiveLightEc} EV100 {l.AdaptiveLightEv100Min}..{l.AdaptiveLightEv100Max} " +
                                      $"near clip {l.NearClip} shadowOffset {l.ShadowOffset} layer {l.Layer} volumetric {l.VolumetricLightIntensityScale}");
        }
        break;
    case "lightrefs":   // lightrefs <EditorID substr>: how interiors orient placed lights of matching bases (rotation
        {               // histogram, degrees; 2026-11-30: which way a Starfield spotlight points)
            var bases = mod.Lights.Where(l => (l.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase))
                .ToDictionary(l => l.FormKey, l => l.EditorID ?? "");
            var hist = new Dictionary<string, (int n, double h)>();
            var rows = new List<string>();                  // [out.tsv] (5th argument): height, rotation x y z (radians), base
            int n = 0;
            foreach (var c in cells)
            {
                var all = c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>().ToList();
                if (all.Count < 20) continue;
                var zs = all.Select(o => (double)o.Position.Z).OrderBy(z => z).ToList();
                double lo = zs[(int)(zs.Count * 0.05)], hi = zs[(int)(zs.Count * 0.95)];
                if (hi - lo < 1) continue;
                foreach (var r in all)
                {
                    if (r.Base.IsNull || !bases.ContainsKey(r.Base.FormKey)) continue;
                    string D(float rad) => ((int)Math.Round(rad * 180 / Math.PI / 15) * 15 % 360 + 360) % 360 + "";
                    var k = $"x {D(r.Rotation.X)} y {D(r.Rotation.Y)}";
                    var rel = (r.Position.Z - lo) / (hi - lo);
                    if (args.Length > 3 && args[3] == "top" && rel < 0.9) continue;      // only the lights at the top
                    if (args.Length > 3 && args[3] == "bottom" && rel > 0.1) continue;   // only the lights at the bottom
                    var hv = hist.GetValueOrDefault(k);
                    hist[k] = (hv.n + 1, hv.h + rel); n++;
                    rows.Add($"{rel:0.###}	{r.Rotation.X}	{r.Rotation.Y}	{r.Rotation.Z}	{bases[r.Base.FormKey]}");
                }
            }
            Console.WriteLine($"{bases.Count} bases, {n} placed; rotation x / y (z ignored), 15 degree bins; mean height in the cell's 5 - 95 % z range:");
            foreach (var kv in hist.OrderByDescending(kv => kv.Value.n).Take(12)) Console.WriteLine($"  {kv.Value.n,6}  {kv.Key}  height {kv.Value.h / kv.Value.n:0.00}");
            if (args.Length > 4) File.WriteAllLines(args[4], rows);
        }
        break;
    case "lightflags":  // lightflags <flag name>: the lights carrying a Light.Flag, by type / falloff, with examples (2026-12-02,
        {               // owner: "Yes" - test whether a light can drop the inverse square; TiledDeferredLight has the path)
            var want = Enum.Parse<Light.Flag>(args[2]);
            var with = mod.Lights.Where(l => l.Flags.HasFlag(want)).ToList();
            Console.WriteLine($"{with.Count} of {mod.Lights.Count} lights carry {want}");
            foreach (var g in with.GroupBy(l => $"{l.Type} [{l.Flags}] falloff {l.FalloffExponent:0.##}/{l.RadiusFalloutExponent:0.##}").OrderByDescending(g => g.Count()))
                Console.WriteLine($"  {g.Count(),4}  {g.Key}  e.g. " + string.Join(", ", g.Take(4).Select(l =>
                    $"{l.FormKey.ID:X6} {l.EditorID} {l.PbrLuminousPowerLm} lm r {l.Radius:0.#} fov {l.FOV:0}")));
        }
        break;
    case "sunprobe":    // sunprobe: interior cells' sun / sky flags with their directional light, and area lights by shape
        {               // (2026-12-01, owner: "probe starfields shaders and lights and shadow system")
            var interiors = cells.Where(c => ((int)(c.Flags ?? 0) & 1) != 0).ToList();
            Console.WriteLine($"{interiors.Count} interior cells");
            foreach (var f in new[] { Cell.Flag.ShowSky, Cell.Flag.UseSkyLighting, Cell.Flag.SunlightShadows })
            {
                var with = interiors.Where(c => (c.Flags ?? 0).HasFlag(f)).ToList();
                Console.WriteLine($"-- {f}: {with.Count}");
                foreach (var c in with.Take(12))
                {
                    var L = c.Lighting;
                    Console.WriteLine($"   {c.EditorID} {c.FormKey} flags={(int)c.Flags} template={Name(c.LightingTemplate.FormKey)} " +
                        (L == null ? "no XCLL" : $"dir={L.DirectionalColor.R},{L.DirectionalColor.G},{L.DirectionalColor.B} rotXY={L.DirectionalRotationXY} rotZ={L.DirectionalRotationZ} fade={L.DirectionalFade} type={L.InteriorType}"));
                }
            }
            // XCLL's unnamed Int32 (Skyrim / FO4 keep their template-inherit bits at the end of XCLL) and the directional
            var withL = interiors.Where(c => c.Lighting != null).ToList();
            Console.WriteLine($"-- interiors with XCLL: {withL.Count}; Unknown1: " + string.Join(", ", withL.GroupBy(c => c.Lighting!.Unknown1)
                .OrderByDescending(g => g.Count()).Take(10).Select(g => $"0x{g.Key:X} x{g.Count()}")));
            Console.WriteLine("   directional set (not black): " + withL.Count(c => c.Lighting!.DirectionalColor.R + c.Lighting.DirectionalColor.G + c.Lighting.DirectionalColor.B > 0)
                + ", e.g. " + string.Join("; ", withL.Where(c => c.Lighting!.DirectionalColor.R + c.Lighting.DirectionalColor.G + c.Lighting.DirectionalColor.B > 0)
                    .Take(6).Select(c => $"{c.EditorID} {c.Lighting!.DirectionalColor.R},{c.Lighting.DirectionalColor.G},{c.Lighting.DirectionalColor.B} 0x{c.Lighting.Unknown1:X} tpl={Name(c.LightingTemplate.FormKey)}")));
            var areas = mod.Lights.Where(l => l.AreaLight != null).GroupBy(l => l.AreaLight!.Type).ToList();
            foreach (var g in areas)
            {
                Console.WriteLine($"-- AreaLight {g.Key}: {g.Count()} LIGH");
                foreach (var l in g.Take(8))
                    Console.WriteLine($"   {l.EditorID} {l.FormKey.ID:X6} {l.Type} w={l.AreaLight!.Width} h={l.AreaLight.Height} r={l.AreaLight.Radius} diffuse={l.AreaLight.IsDiffuse} lm={l.PbrLuminousPowerLm} radius={l.Radius} flags={(int)l.Flags}");
            }
            var bd = mod.Lights.Where(l => l.Barndoors != null && l.Barndoors.HasBarndoor).ToList();
            Console.WriteLine($"-- barndoors: {bd.Count}; flag 0x1000 on {mod.Lights.Count(l => ((int)l.Flags & 0x1000) != 0)} LIGH, e.g. " +
                string.Join(", ", mod.Lights.Where(l => ((int)l.Flags & 0x1000) != 0).Take(6).Select(l => $"{l.EditorID} {l.Type}")));
        }
        break;
    case "lightdump":   // lightdump <out.tsv>: every LIGH, each scalar field (reflection), + where interiors place it
        {               // (2026-11-30, owner: "have we looked at all of starfields lights to see hue, color, spread")
            var uses = new Dictionary<Mutagen.Bethesda.Plugins.FormKey, List<string>>();
            foreach (var c in cells)
                foreach (var r in c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>())
                {
                    if (r.Base.IsNull) continue;
                    if (!uses.TryGetValue(r.Base.FormKey, out var lst)) uses[r.Base.FormKey] = lst = new List<string>();
                    lst.Add($"{c.EditorID}|{Name(c.LightingTemplate.FormKey)}");
                }
            var props = typeof(ILightGetter).GetProperties().Concat(typeof(ILightGetter).GetInterfaces().SelectMany(i => i.GetProperties()))
                .GroupBy(p => p.Name).Select(g => g.First()).Where(p => p.GetIndexParameters().Length == 0)
                .OrderBy(p => p.Name).ToList();
            string Cell(object? v) => v switch
            {
                null => "",
                System.Drawing.Color col => $"{col.R},{col.G},{col.B}",
                string s => s.Replace('\t', ' '),
                Mutagen.Bethesda.Plugins.IFormLinkGetter fl => fl.IsNull ? "" : fl.FormKey.ToString(),
                System.Collections.IEnumerable e => "[" + string.Join(";", e.Cast<object?>().Take(8).Select(x => x?.ToString())) + "]",
                _ => v.ToString()!.Replace('\t', ' ').Replace('\n', ' ')
            };
            using var w = new StreamWriter(args[2]);
            w.WriteLine(string.Join('\t', new[] { "FormID", "interior_uses", "top_cells" }.Concat(props.Select(p => p.Name))));
            foreach (var l in mod.Lights)
            {
                var u = uses.GetValueOrDefault(l.FormKey) ?? new List<string>();
                var top = string.Join(";", u.GroupBy(x => x).OrderByDescending(g => g.Count()).Take(4).Select(g => $"{g.Key}x{g.Count()}"));
                var vals = props.Select(p => { try { return Cell(p.GetValue(l)); } catch (Exception e) { return "ERR " + e.GetType().Name; } });
                w.WriteLine(string.Join('\t', new[] { l.FormKey.ID.ToString("X6"), u.Count.ToString(), top }.Concat(vals)));
            }
            Console.WriteLine($"{mod.Lights.Count} LIGH, {props.Count} fields -> {args[2]}");
        }
        break;
    case "imgsdump":   // imgsdump <out dir> [hex form id | EditorID substr]...: IMGS REFL / RDIF blobs + their strings
        {                  // (2026-11-21, docs/interior/lighting-model.md: Starfield's exposure settings, unresolved)
            var outDir = args[2];
            Directory.CreateDirectory(outDir);
            var sel = args.Skip(3).ToList();
            var useCount = cells.Where(c => !c.ImageSpace.IsNull).GroupBy(c => c.ImageSpace.FormKey).ToDictionary(g => g.Key, g => g.Count());
            var picked = sel.Count == 0
                ? mod.ImageSpaces.OrderByDescending(i => useCount.GetValueOrDefault(i.FormKey)).Take(15)
                    .Concat(mod.ImageSpaces.Where(i => new uint[] { 0x1C6C37, 0x122393, 0x0606C1, 0x03D206 }.Contains(i.FormKey.ID)))
                : mod.ImageSpaces.Where(i => sel.Any(q => i.FormKey.ID.ToString("X6").Equals(q.TrimStart('0').PadLeft(6, '0'), StringComparison.OrdinalIgnoreCase)
                                                         || (i.EditorID ?? "").Contains(q, StringComparison.OrdinalIgnoreCase)));
            foreach (var i in picked.Distinct())
            {
                Console.WriteLine($"== {i.FormKey.ID:X6} {i.EditorID}  used by {useCount.GetValueOrDefault(i.FormKey)} cells  parent {i.ReflectionParent.FormKey}");
                foreach (var (tag, blob) in new[] { ("REFL", i.Reflection), ("RDIF", i.ReflectionDiff) })
                {
                    if (blob is not { } b) continue;
                    var bytes = b.ToArray();
                    File.WriteAllBytes(Path.Combine(outDir, $"{i.FormKey.ID:X6}_{i.EditorID}_{tag}.bin"), bytes);
                    var words = new List<string>();
                    var cur = new System.Text.StringBuilder();
                    foreach (var by in bytes)
                    {
                        if (by >= 0x20 && by < 0x7F) { cur.Append((char)by); continue; }
                        if (cur.Length >= 4) words.Add(cur.ToString());
                        cur.Clear();
                    }
                    if (cur.Length >= 4) words.Add(cur.ToString());
                    Console.WriteLine($"   {tag} {bytes.Length} bytes: {string.Join(" | ", words.Take(80))}");
                }
            }
        }
        break;
    case "wrld":     // read-only: every WRLD with its terrain/planet/parent fields (reflection dump; [substr] filters EditorID)
        {
            var filter = args.Length > 2 ? args[2] : "";
            var skip = new HashSet<string> { "TopCell", "SubCells", "LargeReferences", "Version2", "VersionControl", "FormVersion", "IsCompressed", "IsDeleted", "MajorFlags", "MajorRecordFlagsRaw", "SubCellsTimestamp", "SubCellsUnknown", "TopCellTimestamp", "Timestamp" };
            Console.WriteLine($"# WRLD count={mod.Worldspaces.Count}");
            foreach (var w in mod.Worldspaces.Where(w => (w.EditorID ?? "").Contains(filter, StringComparison.OrdinalIgnoreCase)))
            {
                var nCells = w.SubCells.SelectMany(b => b.Items).SelectMany(s => s.Items).Count();
                Console.WriteLine($"== {w.EditorID} {w.FormKey} subcells={nCells} topcell={(w.TopCell != null)}");
                foreach (var p in w.GetType().GetProperties())
                {
                    if (skip.Contains(p.Name) || p.GetIndexParameters().Length > 0) continue;
                    object? v; try { v = p.GetValue(w); } catch (Exception e) { v = "ERR " + e.GetType().Name; }
                    if (v == null) continue;
                    var s = v switch { string str => str, System.Collections.IEnumerable e and not string => "[" + string.Join(", ", e.Cast<object>().Take(8)) + "]", _ => v.ToString() ?? "" };
                    if (s.Length == 0 || s == "[]" || s == "Null" || s.EndsWith(":Null")) continue;
                    if (p.Name == "Name") s = s.Split(',').Skip(2).FirstOrDefault()?.Trim(' ', ']') ?? s;   // English name only
                    if (s.Length > 200) s = s.Substring(0, 200) + "...";
                    Console.WriteLine($"   {p.Name} = {s.Replace("\n", " ").Replace("\r", "")}");
                    // one level deeper for nested overlay structs (LandDefaults, MapData, Parent, Components, ...)
                    var nested = v is System.Collections.IEnumerable en && v is not string ? en.Cast<object>().Where(o => o.GetType().Namespace?.StartsWith("Mutagen") == true).ToList()
                               : (v.GetType().Namespace?.StartsWith("Mutagen.Bethesda.Starfield") == true ? new List<object> { v } : new List<object>());
                    foreach (var o in nested)
                        foreach (var q in o.GetType().GetProperties())
                        {
                            if (q.GetIndexParameters().Length > 0 || q.Name is "StaticRegistration" or "Registration") continue;
                            object? qv; try { qv = q.GetValue(o); } catch (Exception e) { qv = "ERR " + e.GetType().Name; }
                            if (qv == null) continue;
                            var qs = qv is System.Collections.IEnumerable qe && qv is not string ? "[" + string.Join(", ", qe.Cast<object>().Take(12)) + "]" : qv.ToString() ?? "";
                            if (qs.Length > 160) qs = qs.Substring(0, 160) + "...";
                            Console.WriteLine($"      {o.GetType().Name.Replace("BinaryOverlay", "")}.{q.Name} = {qs}");
                        }
                }
            }
        }
        break;
    case "list":     // read-only: list <TypePrefix> [EditorID substr] -> FormKey + EditorID of every match (max 500)
        {
            var tp = args[2]; var sub = args.Length > 3 ? args[3] : "";
            int n = 0;
            foreach (var r in mod.EnumerateMajorRecords().Where(r => r.GetType().Name.StartsWith(tp)
                         && (r.EditorID ?? "").Contains(sub, StringComparison.OrdinalIgnoreCase)))
            {
                if (n++ >= 500) { Console.WriteLine("... (more)"); break; }
                Console.WriteLine($"{r.FormKey}  {r.EditorID}");
            }
            Console.WriteLine($"{Math.Min(n, 500)} {tp} records");
        }
        break;
    case "form":     // read-only: form <hexid>... -> record type, EditorID and a one-level property dump
        {
            // form <hex>...           by FormID
            // form type:<TypePrefix> <EditorID substr>   e.g. form type:Planet Jemison
            Func<Mutagen.Bethesda.Plugins.Records.IMajorRecordGetter, bool> pick;
            if (args[2].StartsWith("type:"))
            {
                var tp = args[2].Substring(5); var sub = args.Length > 3 ? args[3] : "";
                pick = r => r.GetType().Name.StartsWith(tp) && (r.EditorID ?? "").Contains(sub, StringComparison.OrdinalIgnoreCase);
            }
            else
            {
                var want = args.Skip(2).Select(a => Convert.ToUInt32(a, 16) & 0xFFFFFF).ToHashSet();
                pick = r => want.Contains(r.FormKey.ID);
            }
            foreach (var r in mod.EnumerateMajorRecords().Where(pick).Take(12))
            {
                Console.WriteLine($"== {r.FormKey} {r.GetType().Name.Replace("BinaryOverlay", "")} {r.EditorID}");
                if (r is ICellGetter or IWorldspaceGetter) continue;   // use celldump / wrld for those
                foreach (var p in r.GetType().GetProperties())
                {
                    if (p.GetIndexParameters().Length > 0 || p.Name is "StaticRegistration" or "Registration") continue;
                    object? v; try { v = p.GetValue(r); } catch (Exception e) { v = "ERR " + e.GetType().Name; }
                    if (v == null) continue;
                    var s = v is System.Collections.IEnumerable en && v is not string ? "[" + string.Join(", ", en.Cast<object>().Take(16)) + "]" : v.ToString() ?? "";
                    if (s.Length == 0 || s == "[]") continue;
                    if (s.Length > 240) s = s.Substring(0, 240) + "...";
                    Console.WriteLine($"   {p.Name} = {s}");
                    if (v is System.Collections.IEnumerable en2 && v is not string)
                        foreach (var o in en2.Cast<object>().Where(o => o.GetType().Namespace?.StartsWith("Mutagen.Bethesda.Starfield") == true).Take(6))
                            foreach (var q in o.GetType().GetProperties().Where(q => q.GetIndexParameters().Length == 0 && q.Name != "StaticRegistration"))
                            {
                                object? qv; try { qv = q.GetValue(o); } catch { continue; }
                                if (qv == null) continue;
                                var qs = qv is System.Collections.IEnumerable qe && qv is not string ? "[" + string.Join(", ", qe.Cast<object>().Take(12)) + "]" : qv.ToString() ?? "";
                                if (qs.Length > 160) qs = qs.Substring(0, 160) + "...";
                                Console.WriteLine($"      {o.GetType().Name.Replace("BinaryOverlay", "")}.{q.Name} = {qs}");
                            }
                }
            }
        }
        break;
    case "sfbk":     // read-only: every SurfaceBlock (SFBK): BTD path (ANAM), category (NAM1), water height, nested DNAM/ENAM items
        {
            string Flat(object? o)
            {
                if (o == null) return "null";
                if (o is string s0) return s0;
                if (o is System.Collections.IEnumerable e && o is not string) return "[" + string.Join(",", e.Cast<object>().Take(16)) + "]";
                if (o.GetType().Namespace?.StartsWith("Mutagen.Bethesda.Starfield") == true)
                    return "{" + string.Join(" ", o.GetType().GetProperties().Where(q => q.GetIndexParameters().Length == 0 && q.Name != "StaticRegistration")
                        .Select(q => { object? v = null; try { v = q.GetValue(o); } catch { } return $"{q.Name}={(v is System.Collections.IEnumerable ve && v is not string ? "[" + string.Join(",", ve.Cast<object>().Take(16)) + "]" : v)}"; })) + "}";
                return o.ToString() ?? "";
            }
            var filter = args.Length > 2 ? args[2] : "";
            var blocks = mod.EnumerateMajorRecords().Where(r => r.GetType().Name.StartsWith("SurfaceBlock") && (r.EditorID ?? "").Contains(filter, StringComparison.OrdinalIgnoreCase)).ToList();
            Console.WriteLine($"# SFBK count={blocks.Count}");
            foreach (var b in blocks)
            {
                var t = b.GetType();
                string P(string n) { var p = t.GetProperty(n); object? v = null; try { v = p?.GetValue(b); } catch { } return Flat(v); }
                var meta = b.GetType().GetProperty("Components")?.GetValue(b) is System.Collections.IEnumerable comps ? string.Join(" ", comps.Cast<object>().Select(Flat)) : "";
                Console.WriteLine($"{b.FormKey}\t{b.EditorID}\tANAM={P("ANAM")}\tNAM1={P("NAM1")}\tWHGT={P("WHGT")}\tHNAM={P("HNAM")}\tINAM={P("INAM")}\tNAM5={P("NAM5")}\tDNAM={P("DNAM")}\tENAM={P("ENAM")}\tNAM3={P("NAM3")}\tNAM4={P("NAM4")}\tFNAM={P("FNAM")}\tMETA={meta}");
            }
        }
        break;
    case "wcells":   // read-only: wcells <WRLD EditorID> [out.tsv] -> per exterior cell: grid and ref position ranges; optional per-ref TSV
        {
            var w = mod.Worldspaces.First(x => string.Equals(x.EditorID, args[2], StringComparison.OrdinalIgnoreCase));
            var sub = w.SubCells.SelectMany(b => b.Items).SelectMany(s => s.Items).ToList();
            using var tsv = args.Length > 3 ? new StreamWriter(args[3]) : null;
            tsv?.WriteLine("cellx\tcelly\tref\tbase\tbasetype\tbaseedid\tx\ty\tz");
            var all = sub.Concat(w.TopCell != null ? new[] { w.TopCell } : Array.Empty<ICellGetter>());
            foreach (var c in all)
            {
                var refs = c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>().ToList();
                var g = c.Grid?.Point;
                if (refs.Count > 0)
                    Console.WriteLine($"{c.FormKey} grid={g} flags={c.Flags} refs={refs.Count} x=[{refs.Min(r => r.Position.X):F1},{refs.Max(r => r.Position.X):F1}] y=[{refs.Min(r => r.Position.Y):F1},{refs.Max(r => r.Position.Y):F1}] z=[{refs.Min(r => r.Position.Z):F1},{refs.Max(r => r.Position.Z):F1}]");
                if (tsv != null)
                    foreach (var r in refs)
                    {
                        var bt = cache.TryResolve(r.Base.FormKey, out var baseRec) ? baseRec : null;
                        tsv.WriteLine($"{g?.X}\t{g?.Y}\t{r.FormKey}\t{r.Base.FormKey}\t{bt?.GetType().Name.Replace("BinaryOverlay", "")}\t{bt?.EditorID}\t{r.Position.X}\t{r.Position.Y}\t{r.Position.Z}");
                    }
            }
        }
        break;
    case "layers":   // read-only: layers <WRLD EditorID> [layer substr] -> refs per layer; for matching layers each ref's base
        {
            var w = mod.Worldspaces.First(x => string.Equals(x.EditorID, args[2], StringComparison.OrdinalIgnoreCase));
            var sub = w.SubCells.SelectMany(b => b.Items).SelectMany(s => s.Items).ToList();
            var all = sub.Concat(w.TopCell != null ? new[] { w.TopCell } : Array.Empty<ICellGetter>());
            var want = args.Length > 3 ? args[3] : "";
            var per = new Dictionary<string, int>();
            int shown = 0;
            foreach (var c in all)
                foreach (var r in c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>())
                {
                    var ln = r.Layer.IsNull ? "(none)" : (cache.TryResolve<ILayerGetter>(r.Layer.FormKey, out var l) ? l.EditorID ?? "?" : r.Layer.FormKey.ToString());
                    per[ln] = per.GetValueOrDefault(ln) + 1;
                    if (want.Length > 0 && ln.Contains(want, StringComparison.OrdinalIgnoreCase) && shown < 40)
                    {
                        var b = cache.TryResolve(r.Base.FormKey, out var br) ? br : null;
                        string model = "";
                        if (b != null)
                        {
                            var mp = b.GetType().GetProperty("Model")?.GetValue(b);
                            model = mp?.GetType().GetProperty("File")?.GetValue(mp)?.ToString() ?? "";
                        }
                        Console.WriteLine($"  [{ln}] ref {r.FormKey} flags=0x{r.MajorRecordFlagsRaw:X} cell {c.Grid?.Point} pos ({r.Position.X:F1}, {r.Position.Y:F1}, {r.Position.Z:F1}) scale {r.Scale} " +
                                          $"base {r.Base.FormKey} {b?.GetType().Name.Replace("BinaryOverlay", "")} {b?.EditorID} flags=0x{b?.MajorRecordFlagsRaw:X} model={model}");
                        shown++;
                    }
                }
            foreach (var kv in per.OrderByDescending(kv => kv.Value).Take(40))
                Console.WriteLine($"{kv.Value,7}  {kv.Key}");
        }
        break;
    case "planetworlds": // read-only: planets (PNDT) that register master worldspaces (lat/long) + their surface tree
        {
            var wr = mod.Worldspaces.ToDictionary(w => w.FormKey, w => w.EditorID);
            var planets = mod.Planets.ToList();
            Console.WriteLine($"# PNDT count={planets.Count} with SurfaceTree={planets.Count(p => !p.SurfaceTree.IsNull)} with MasterWorldspaces={planets.Count(p => p.MasterWorldspaces.Count > 0)}");
            foreach (var p in planets.Where(p => p.MasterWorldspaces.Count > 0))
                foreach (var m in p.MasterWorldspaces)
                    Console.WriteLine($"{p.EditorID}\t{p.Name}\t{m.Worldspace.FormKey}\t{wr.GetValueOrDefault(m.Worldspace.FormKey)}\tlat={m.Latitude:F4}\tlon={m.Longitude:F4}\tsurfaceTree={p.SurfaceTree.FormKey}");
            var registered = planets.SelectMany(p => p.MasterWorldspaces.Select(m => m.Worldspace.FormKey)).ToHashSet();
            Console.WriteLine($"# worldspaces registered as master: {registered.Count} of {wr.Count}");
        }
        break;
    case "landcount": // read-only: count LAND records anywhere in the worldspace cells (FORMAT-GAP says 0)
        {
            int land = 0, ext = 0;
            foreach (var w in mod.Worldspaces)
                foreach (var c in w.SubCells.SelectMany(b => b.Items).SelectMany(s => s.Items).Concat(w.TopCell != null ? new[] { w.TopCell } : Array.Empty<ICellGetter>()))
                {
                    ext++;
                    var lp = c.GetType().GetProperty("Landscape");
                    if (lp != null && lp.GetValue(c) != null) land++;
                }
            Console.WriteLine($"exterior cells={ext} cells with Landscape={land} (Landscape property on cell type: {typeof(ICellGetter).GetProperty("Landscape") != null})");
        }
        break;
    case "cellaudit":   // cellaudit <out dir> <cell EditorID>...: how one vanilla interior is lit (2026-12-01, owner: "can we
        {               // audit starfield cells for lighting, like akila, the lodge especially")
            // Per cell: the cell's own lighting fields, its lighting template, every light it places (pack-ins expanded,
            // three levels deep, transforms applied), room size, and the other non-static things it places
            // (volumetrics, flares, particles...). Writes <out>/<cell>.txt (report) and <out>/<cell>_lights.tsv.
            var outDir = args[2];
            Directory.CreateDirectory(outDir);
            static double[] Rot(float x, float y, float z)   // exterior.ref_matrix: R = Rz(-z) Ry(-y) Rx(-x), row-major
            {
                double cx = Math.Cos(-x), sx = Math.Sin(-x), cy = Math.Cos(-y), sy = Math.Sin(-y), cz = Math.Cos(-z), sz = Math.Sin(-z);
                double[] rx = { 1, 0, 0, 0, cx, -sx, 0, sx, cx }, ry = { cy, 0, sy, 0, 1, 0, -sy, 0, cy }, rz = { cz, -sz, 0, sz, cz, 0, 0, 0, 1 };
                return Mul(rz, Mul(ry, rx));
            }
            static double[] Mul(double[] a, double[] b)
            {
                var m = new double[9];
                for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) m[i * 3 + j] = a[i * 3] * b[j] + a[i * 3 + 1] * b[3 + j] + a[i * 3 + 2] * b[6 + j];
                return m;
            }
            static double[] Ap(double[] m, double[] v) => new[] { m[0] * v[0] + m[1] * v[1] + m[2] * v[2], m[3] * v[0] + m[4] * v[1] + m[5] * v[2], m[6] * v[0] + m[7] * v[1] + m[8] * v[2] };
            string Dump(object o, int max = 160)
            {
                var sb = new System.Text.StringBuilder();
                foreach (var p in o.GetType().GetProperties())
                {
                    if (p.GetIndexParameters().Length > 0 || p.Name is "StaticRegistration" or "Registration" or "Temporary" or "Persistent" or "NavigationMeshes") continue;
                    object? v; try { v = p.GetValue(o); } catch { continue; }
                    if (v == null) continue;
                    var s = v is System.Collections.IEnumerable en && v is not string ? "[" + string.Join(", ", en.Cast<object>().Take(12)) + "]" : v.ToString() ?? "";
                    if (s.Length == 0 || s == "[]" || s == "Null") continue;
                    if (s.Length > max) s = s.Substring(0, max) + "...";
                    sb.AppendLine($"   {p.Name} = {s}");
                    if (v is not string && v.GetType().Namespace?.StartsWith("Mutagen.Bethesda.Starfield") == true && v is not System.Collections.IEnumerable && !p.PropertyType.Name.Contains("FormLink"))
                        foreach (var q in v.GetType().GetProperties().Where(q => q.GetIndexParameters().Length == 0 && q.Name != "StaticRegistration"))
                        {
                            object? qv; try { qv = q.GetValue(v); } catch { continue; }
                            if (qv == null) continue;
                            var qs = qv is System.Collections.IEnumerable qe && qv is not string ? "[" + string.Join(", ", qe.Cast<object>().Take(12)) + "]" : qv.ToString() ?? "";
                            if (qs.Length > max) qs = qs.Substring(0, max) + "...";
                            sb.AppendLine($"      .{q.Name} = {qs}");
                        }
                }
                return sb.ToString();
            }
            var refProps = typeof(IPlacedObjectGetter).GetProperties().Where(p => p.GetIndexParameters().Length == 0 && p.Name is not
                ("Position" or "Rotation" or "Base" or "FormKey" or "EditorID" or "StaticRegistration" or "Registration" or "MajorFlags" or "FormVersion"
                 or "Version2" or "VersionControl" or "IsCompressed" or "IsDeleted" or "MajorRecordFlagsRaw" or "StarfieldMajorRecordFlags" or "Placement")).ToList();
            static string Flat(string s) => s.Replace("\r", "").Replace("\n", " ").Replace("   ", " ").Trim();
            string RefExtras(IPlacedObjectGetter r)
            {
                var parts = new List<string>();
                foreach (var p in refProps)
                {
                    object? v; try { v = p.GetValue(r); } catch { continue; }
                    if (v == null) continue;
                    var s = v is System.Collections.IEnumerable en && v is not string ? "[" + string.Join(",", en.Cast<object>().Take(6).Select(o => o.GetType().Namespace?.StartsWith("Mutagen.Bethesda.Starfield") == true ? "{" + Flat(Dump(o, 60)) + "}" : o.ToString())) + "]" : v.ToString() ?? "";
                    if (s.StartsWith("Mutagen.")) s = Dump(v, 60).Replace("\r", "").Replace("\n", " ").Replace("   ", " ").Trim();
                    if (s is "" or "[]" or "Null" or "0" or "False") continue;
                    parts.Add($"{p.Name}={s}".Replace('\t', ' '));
                }
                return string.Join(" | ", parts);
            }
            foreach (var cellName in args.Skip(3))
            {
                var c = cells.FirstOrDefault(c => string.Equals(c.EditorID, cellName, StringComparison.OrdinalIgnoreCase));
                if (c == null) { Console.WriteLine($"{cellName}: no such cell"); continue; }
                // every placed object, pack-ins expanded: (ref, world position, world rotation matrix, path)
                var placed = new List<(IPlacedObjectGetter r, double[] pos, double[] rot, string path)>();
                void Walk(IEnumerable<IPlacedObjectGetter> refs, double[] p0, double[] r0, string path, int depth)
                {
                    foreach (var r in refs)
                    {
                        if (r.Base.IsNull) continue;
                        var lp = Ap(r0, new double[] { r.Position.X, r.Position.Y, r.Position.Z });
                        var wp = new[] { p0[0] + lp[0], p0[1] + lp[1], p0[2] + lp[2] };
                        var wr = Mul(r0, Rot(r.Rotation.X, r.Rotation.Y, r.Rotation.Z));
                        placed.Add((r, wp, wr, path));
                        if (depth < 3 && cache.TryResolve<IPackInGetter>(r.Base.FormKey, out var pk) && !pk.Cell.IsNull
                            && cache.TryResolve<ICellGetter>(pk.Cell.FormKey, out var pc))
                            Walk(pc.Temporary.Concat(pc.Persistent).OfType<IPlacedObjectGetter>(), wp, wr, path + "/" + pk.EditorID, depth + 1);
                    }
                }
                Walk(c.Temporary.Concat(c.Persistent).OfType<IPlacedObjectGetter>(), new double[3], new double[] { 1, 0, 0, 0, 1, 0, 0, 0, 1 }, "", 0);
                var rep = new System.Text.StringBuilder();
                rep.AppendLine($"# {c.EditorID} {c.FormKey}: {placed.Count} placed objects (pack-ins expanded)");
                // room size: 5 - 95 % of every placed object's position (game units, as stored)
                double Pct(IEnumerable<double> xs, double q) { var v = xs.OrderBy(x => x).ToList(); return v.Count == 0 ? 0 : v[(int)Math.Round((v.Count - 1) * q)]; }
                var px = placed.Select(p => p.pos[0]).ToList(); var py = placed.Select(p => p.pos[1]).ToList(); var pz = placed.Select(p => p.pos[2]).ToList();
                double x0 = Pct(px, .05), x1 = Pct(px, .95), y0 = Pct(py, .05), y1 = Pct(py, .95), z0 = Pct(pz, .05), z1 = Pct(pz, .95);
                // floor area: 2 x 2 unit tiles holding any placed object
                var occupied = placed.Select(p => ((int)Math.Floor(p.pos[0] / 2), (int)Math.Floor(p.pos[1] / 2))).ToHashSet();
                rep.AppendLine($"extent 5-95 %: x {x1 - x0:0.#}  y {y1 - y0:0.#}  z {z1 - z0:0.#}; occupied 2 x 2 tiles {occupied.Count} (~{occupied.Count * 4} square units)");
                rep.AppendLine("## cell fields"); rep.Append(Dump(c));
                if (!c.LightingTemplate.IsNull && cache.TryResolve<ILightingTemplateGetter>(c.LightingTemplate.FormKey, out var lt))
                { rep.AppendLine($"## lighting template {lt.EditorID}"); rep.Append(Dump(lt)); }
                // lights
                var lrows = new List<string> { "path\tbase\ttype\tlumens\tradius\tfov\tinner_fov\tcolor\ttempK\tflags\tflicker\tvolumetric\tx\ty\tz\trel_h\taim_x\taim_y\taim_z\tref_extras" };
                var lights = new List<(ILightGetter l, double[] pos, double[] aim, IPlacedObjectGetter r, string path)>();
                var other = new Dictionary<string, int>();
                var fixtures = new Dictionary<string, int>();
                foreach (var (r, pos, rot, path) in placed)
                {
                    if (cache.TryResolve<ILightGetter>(r.Base.FormKey, out var l))
                    {
                        var aim = Ap(rot, new double[] { 1, 0, 0 });   // spot axis: local +X (supported hypothesis, lighting-model.md)
                        lights.Add((l, pos, aim, r, path));
                        continue;
                    }
                    if (!cache.TryResolve<IStarfieldMajorRecordGetter>(r.Base.FormKey, out var b)) continue;
                    var ty = b.GetType().Name.Replace("BinaryOverlay", "");
                    if (ty is not ("Static" or "PackIn" or "MoveableStatic" or "Furniture" or "Container" or "MiscItem" or "Door" or "Book" or "Weapon" or "Armor" or "Ingestible" or "Key" or "Npc" or "Activator"))
                        other[ty + " " + b.EditorID] = other.GetValueOrDefault(ty + " " + b.EditorID) + 1;
                    var ed = b.EditorID ?? "";
                    if (System.Text.RegularExpressions.Regex.IsMatch(ed, "light|lamp|candle|fire|torch|lantern|sconce|chandelier|glow|emissive|flare|ray|fog|dust|haze|volum", System.Text.RegularExpressions.RegexOptions.IgnoreCase))
                        fixtures[ty + " " + ed] = fixtures.GetValueOrDefault(ty + " " + ed) + 1;
                }
                foreach (var (l, pos, aim, r, path) in lights)
                    lrows.Add(string.Join('\t', new object?[] { path, l.EditorID, l.Type, l.PbrLuminousPowerLm, l.Radius, l.FOV, l.InnerFOV,
                        $"{l.Color.R},{l.Color.G},{l.Color.B}", l.PbrLightTemperatureK, l.Flags, l.FlickerEffect, l.VolumetricLightIntensityScale,
                        pos[0].ToString("0.##"), pos[1].ToString("0.##"), pos[2].ToString("0.##"), (z1 > z0 ? (pos[2] - z0) / (z1 - z0) : 0).ToString("0.##"),
                        aim[0].ToString("0.##"), aim[1].ToString("0.##"), aim[2].ToString("0.##"), RefExtras(r) }.Select(o => (o?.ToString() ?? "").Replace('\t', ' '))));
                File.WriteAllLines(Path.Combine(outDir, c.EditorID + "_lights.tsv"), lrows);
                double area = Math.Max(1, occupied.Count * 4);
                double lmSum = lights.Sum(x => (double)x.l.PbrLuminousPowerLm);
                rep.AppendLine($"## lights: {lights.Count} ({lights.Count / area * 100:0.#} per 100 square units of occupied floor), lumens sum {lmSum:0} ({lmSum / area:0.#} per square unit)");
                foreach (var g in lights.GroupBy(x => x.l.Type.ToString()).OrderByDescending(g => g.Count()))
                {
                    static string Aim(double[] a) => a[2] < -0.7 ? "down" : a[2] > 0.7 ? "up" : "side";
                    var lm = g.Select(x => (double)x.l.PbrLuminousPowerLm).ToList(); var rd = g.Select(x => (double)x.l.Radius).ToList();
                    rep.AppendLine($"  {g.Key}: {g.Count()}, lumens p10/50/90 {Pct(lm, .1):0}/{Pct(lm, .5):0}/{Pct(lm, .9):0}, radius {Pct(rd, .1):0.#}/{Pct(rd, .5):0.#}/{Pct(rd, .9):0.#}" +
                                   $", fov {string.Join(" ", g.GroupBy(x => x.l.FOV).OrderByDescending(h => h.Count()).Take(4).Select(h => $"{h.Key}x{h.Count()}"))}" +
                                   $", aim {string.Join(" ", g.GroupBy(x => Aim(x.aim)).Select(h => $"{h.Key}x{h.Count()}"))}" +
                                   $", height {Pct(g.Select(x => z1 > z0 ? (x.pos[2] - z0) / (z1 - z0) : 0), .5):0.##}, in pack-ins {g.Count(x => x.path != "")}");
                }
                rep.AppendLine("## light bases (most placed first)");
                foreach (var g in lights.GroupBy(x => x.l.FormKey).OrderByDescending(g => g.Count()))
                {
                    var l = g.First().l;
                    rep.AppendLine($"  {g.Count(),4}  {l.EditorID}  {l.Type} {l.PbrLuminousPowerLm} lm  r {l.Radius:0.#}  fov {l.FOV}/{l.InnerFOV}  gobo {(l.Gobo == null || l.Gobo == "" ? "-" : l.Gobo)}  rgb {l.Color.R},{l.Color.G},{l.Color.B}  {l.PbrLightTemperatureK} K  [{l.Flags}]  flicker {l.FlickerEffect}  vol {l.VolumetricLightIntensityScale}  falloff {l.FalloffExponent:0.##}/{l.RadiusFalloutExponent:0.##}");
                }
                rep.AppendLine("## light fixtures / effects by name (non-light bases)");
                foreach (var kv in fixtures.OrderByDescending(kv => kv.Value).Take(40)) rep.AppendLine($"  {kv.Value,4}  {kv.Key}");
                rep.AppendLine("## other non-static bases placed");
                foreach (var kv in other.OrderByDescending(kv => kv.Value).Take(40)) rep.AppendLine($"  {kv.Value,4}  {kv.Key}");
                File.WriteAllText(Path.Combine(outDir, c.EditorID + ".txt"), rep.ToString());
                Console.WriteLine($"{c.EditorID}: {placed.Count} placed, {lights.Count} lights -> {outDir}");
            }
        }
        break;
    case "lights":
        foreach (var l in mod.Lights.Where(l => (l.EditorID ?? "").Contains(args[2], StringComparison.OrdinalIgnoreCase)).Take(40))
            Console.WriteLine($"{l.EditorID}  {l.FormKey}  radius={l.Radius}  color={l.Color}  model={l.Model?.File}");
        break;
}
