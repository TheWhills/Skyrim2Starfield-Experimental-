// Plugin writer for converted assets (S2 -> WP-08 / WP-10).
//   dotnet run -- <output dir> <manifest.json> [cell.json ... | @cells.txt (one cell.json path per line)]
// Creates FO4Port.esm with one STAT per converted item and, for each cell export from dotnet/Fo4Export, an interior cell
// "FO4Port_<cell>" holding every reference whose model was converted, placed at the Fallout 4 position / 70 (metres), same rotation
// (radians) and scale. Initially-disabled FO4 references stay initially disabled.
//
// FormIDs are STABLE: <output dir>/formids.json maps an identity key to its FormID and is reused on every run, so adding or
// removing assets never renumbers existing records (saves and cross-references keep working). Keys:
//   STAT:<editor id>   CELL:<cell name>   REFR:<cell name>:<source FO4 FormKey>   (lights and COC markers use their source ref)
//   LOADDOOR:<editor id> (a converted model used by a linked load door)   NAVM:<cell name>:<source navmesh>
// <output dir>/source_map.json: source form key (Skyrim / FO4 reference, cell, navmesh) -> new FormKey, for the later steps
// (NPCs, packages, furniture) that refer to the source game's records.
using System.Text.Json;
using System.Globalization;
using Mutagen.Bethesda.Plugins;
using Mutagen.Bethesda.Plugins.Binary.Parameters;
using Mutagen.Bethesda.Plugins.Cache;
using Mutagen.Bethesda.Plugins.Records;
using Mutagen.Bethesda.Starfield;
using Noggog;

const float UnitsPerMetre = 70f;
const uint FirstId = 0x800;
// LIGH flag bit 64 drops a light's inverse square (measured 2026-12-02, lighting-model.md "Flag 64 drops the inverse
// square"); Mutagen names it DisableSpecular
const Light.Flag NoDistanceAttenuation = (Light.Flag)64;
var outDir = args[0];
Directory.CreateDirectory(outDir);

// PLUGIN_NAME (2026-11-29, owner: "can we do whiteruns interiors now"): a city's interiors in a plugin of their own
// (SkyrimWhiterun.esm), so the installed FO4Port.esm (Riverwood) and its FormIDs stay as they are. Default FO4Port.esm.
var pluginName = Environment.GetEnvironmentVariable("PLUGIN_NAME");
var modKey = ModKey.FromNameAndExtension(string.IsNullOrWhiteSpace(pluginName) ? "FO4Port.esm" : pluginName);
var sfEsm = ModKey.FromNameAndExtension("Starfield.esm");
var release = StarfieldRelease.Starfield;
var mod = new StarfieldMod(modKey, release);
mod.ModHeader.Flags |= StarfieldModHeader.HeaderFlag.Master;

// ---- stable FormID map ------------------------------------------------------------------------------------------------
var mapPath = Path.Combine(outDir, "formids.json");
var ids = File.Exists(mapPath)
    ? JsonSerializer.Deserialize<Dictionary<string, uint>>(File.ReadAllText(mapPath))!
    : new Dictionary<string, uint>();
var next = ids.Count == 0 ? FirstId : ids.Values.Max() + 1;
var usedThisRun = new HashSet<string>();
var sourceMap = new SortedDictionary<string, string>();      // source form key -> new FormKey (source_map.json)
// every navmesh written (interiors and exterior), for the NAVI entries and the load doors' XNDP: its key, geometry and
// parent (world + grid, or cell)
var navInfos = new List<(FormKey nav, NavmeshGeometry geo, FormKey? world, short gx, short gy, FormKey? cell)>();
// the Skyrim references make_furniture.py's furniture.json places, by cell ("exterior": EXTFURN further on; an
// interior: REFR:FO4Port_<cell>:<ref>): a package may only name furniture that is placed (2026-11-30)
Dictionary<string, string>? furnCellOf = null;
FormKey? PlacedFurnitureKey(string src)
{
    if (furnCellOf == null)
    {
        furnCellOf = new Dictionary<string, string>();
        var fp = Environment.GetEnvironmentVariable("FURNITURE");
        if (fp != null && File.Exists(fp))
            foreach (var r in JsonDocument.Parse(File.ReadAllText(fp)).RootElement.GetProperty("refs").EnumerateArray())
                furnCellOf[r.GetProperty("formkey").GetString()!] = r.GetProperty("cell").GetString()!;
    }
    if (!furnCellOf.TryGetValue(src, out var c)) return null;
    return c == "exterior" ? IdFor("EXTFURN:" + src) : IdFor($"REFR:FO4Port_{c}:{src}");
}
// the FormKey a later Id(key) will give, without claiming the key (a package naming furniture placed further on)
FormKey IdFor(string key)
{
    if (!ids.TryGetValue(key, out var v)) { v = next++; ids[key] = v; }
    return new FormKey(modKey, v);
}
FormKey Id(string key)
{
    if (!usedThisRun.Add(key)) throw new InvalidOperationException($"duplicate identity key {key}");
    if (!ids.TryGetValue(key, out var v)) { v = next++; ids[key] = v; }
    return new FormKey(modKey, v);
}

// ---- statics ----------------------------------------------------------------------------------------------------------
var items = new List<(string editorId, string model, string source, JsonElement? door)>();
using var manifestDoc = JsonDocument.Parse(File.ReadAllText(args[1]));
// sf_effects (2026-11-15, flames: make_skyrim_objects --flame-style particles): vanilla Starfield objects placed with every
// reference of a model, e.g. the particle fire FireMed01 (MSTT 00C78D, ParticleSystem_Component -> particles\fires\
// firemed01.psfx) where a Skyrim hearth's flame particles were; offset in metres, model space (rotated / scaled per ref)
var effectsBySource = new Dictionary<string, List<(FormKey[] fxKeys, P3Float offset, float[] fxScales)>>(StringComparer.OrdinalIgnoreCase);
// several "choices" (A/B, 2026-11-15): the k-th effect placed in the whole plugin takes choice k mod n, so the three fires
// of the Sleeping Giant's pit show three different Starfield fires side by side
int fxRotation = 0;
foreach (var it in manifestDoc.RootElement.GetProperty("items").EnumerateArray())
{
    items.Add((it.GetProperty("editor_id").GetString()!, it.GetProperty("model").GetString()!, it.GetProperty("source").GetString()!,
               it.TryGetProperty("door", out var dj) ? dj : null));
    if (it.TryGetProperty("sf_effects", out var fxj) && fxj.ValueKind == JsonValueKind.Array)
    {
        var list = new List<(FormKey[], P3Float, float[])>();
        foreach (var fx in fxj.EnumerateArray())
        {
            var o = fx.GetProperty("offset_m");
            var fxKeyList = new List<FormKey>();
            var fxScaleList = new List<float>();
            if (fx.TryGetProperty("choices", out var chj) && chj.ValueKind == JsonValueKind.Array)
                foreach (var ch in chj.EnumerateArray())
                {
                    fxKeyList.Add(new FormKey(sfEsm, Convert.ToUInt32(ch.GetProperty("base").GetString(), 16) & 0xFFFFFF));
                    fxScaleList.Add(ch.TryGetProperty("scale", out var chs) ? chs.GetSingle() : 1f);
                }
            else
            {
                fxKeyList.Add(new FormKey(sfEsm, Convert.ToUInt32(fx.GetProperty("base").GetString(), 16) & 0xFFFFFF));
                fxScaleList.Add(fx.TryGetProperty("scale", out var fsj) ? fsj.GetSingle() : 1f);
            }
            list.Add((fxKeyList.ToArray(), new P3Float(o[0].GetSingle(), o[1].GetSingle(), o[2].GetSingle()), fxScaleList.ToArray()));
        }
        if (list.Count > 0) effectsBySource[it.GetProperty("source").GetString()!.Replace('/', '\\')] = list;
    }
}

// source FO4 model -> (base record, origin offset in metres). Hinged doors become DOOR records animated by a vanilla door's
// graph / skeleton / animations; their NIF origin sits at a different point, so references are shifted by origin_offset.
var bySource = new Dictionary<string, (FormKey key, P3Float offset)>(StringComparer.OrdinalIgnoreCase);
var itemBySource = items.ToDictionary(i => i.source.Replace('/', '\\'), i => i, StringComparer.OrdinalIgnoreCase);
var statBySource = new Dictionary<string, Static>(StringComparer.OrdinalIgnoreCase);
int doors = 0;
foreach (var (editorId, model, source, door) in items)
{
    if (door is JsonElement d)
    {
        var rec = new Door(Id("DOOR:" + editorId), release)
        {
            // FO4PORT_DOOR_MODEL (test hook): use this model for every door, e.g. the vanilla template door's own NIF
            EditorID = editorId, Model = new Model { File = Environment.GetEnvironmentVariable("FO4PORT_DOOR_MODEL") ?? model },
            Name = "Door",
            SoundLevel = SoundLevel.Normal,                                     // DEVT 1, as vanilla doors
            FacingAxisOverride = Door.FacingAxisOverrideEnum.BasedOnBounds,     // trailing ANAM, as vanilla doors
        };
        if (d.TryGetProperty("bounds", out var bj))                            // vanilla doors have real bounds
            rec.ObjectBounds = new ObjectBounds
            {
                First = new P3Float(bj[0][0].GetSingle(), bj[0][1].GetSingle(), bj[0][2].GetSingle()),
                Second = new P3Float(bj[1][0].GetSingle(), bj[1][1].GetSingle(), bj[1][2].GetSingle()),
            };
        rec.Components.Add(new AnimationGraphComponent
        {
            ANAM = d.GetProperty("anim_graph").GetString(), BNAM = d.GetProperty("skeleton").GetString(),
            CNAM = d.GetProperty("animations").GetString(),
        });
        mod.Doors.Add(rec);
        var o = d.GetProperty("origin_offset");
        bySource[source.Replace('/', '\\')] = (rec.FormKey, new P3Float(o[0].GetSingle(), o[1].GetSingle(), o[2].GetSingle()));
        if (Environment.GetEnvironmentVariable("FO4PORT_DOOR_BASE") is string vb)   // test hook: place a vanilla DOOR instead
            bySource[source.Replace('/', '\\')] = (new FormKey(sfEsm, Convert.ToUInt32(vb, 16)), new P3Float(0, 0, 0));
        doors++;
        continue;
    }
    var stat = new Static(Id("STAT:" + editorId), release) { EditorID = editorId, Model = new Model { File = model } };
    mod.Statics.Add(stat);
    statBySource[source.Replace('/', '\\')] = stat;
    bySource[source.Replace('/', '\\')] = (stat.FormKey, new P3Float(0, 0, 0));
}
Console.WriteLine($"{items.Count - doors} statics, {doors} doors");

// FO4 / Starfield reference rotation (radians): Bethesda angles turn CLOCKWISE seen from the positive axis, so the matrix
// uses the negated angles; applied X, then Y, then Z. Rotates a door-local offset into the cell. (0 / 180 degree doors are
// the same either way; the 135 / 225 degree double doors in Parsons looked misplaced with the counter-clockwise version.
// To verify in game.)
static P3Float RotateOffset(P3Float v, P3Float r, float scale)
{
    double cx = Math.Cos(-r.X), sx = Math.Sin(-r.X), cy = Math.Cos(-r.Y), sy = Math.Sin(-r.Y), cz = Math.Cos(-r.Z), sz = Math.Sin(-r.Z);
    double x = v.X * scale, y = v.Y * scale, z = v.Z * scale;
    double y1 = y * cx - z * sx, z1 = y * sx + z * cx;           // about X
    double x2 = x * cy + z1 * sy, z2 = -x * sy + z1 * cy;          // about Y
    double x3 = x2 * cz - y1 * sz, y3 = x2 * sz + y1 * cz;         // about Z
    return new P3Float((float)x3, (float)y3, (float)z2);
}

// Optional per-cell lighting overrides: <output dir>/lighting.json = { "<cell>": { "LIGHTING_TEMPLATE": "06BCF8", ... },
// "*": { ...defaults for every cell... } }. Keys: LIGHTING_TEMPLATE, IMAGE_SPACE, OMNI_LIGHT, LIGHT_MERGE_M; for cells
// exported from Skyrim also SKYRIM_LIGHTS (0 = the plain omni), LIGHT_POWER, LIGHT_RADIUS_SCALE, LIGHT_TEMPERATURE
// (skyrim | warm | keep), LIGHT_MIRED_SHIFT (for warm), LIGHT_FLICKER (skyrim | template | subtle,
// with LIGHT_FLICKER_INTENSITY / _PERIOD), LIGHT_FALLOFF (keep | skyrim),
// CELL_AMBIENT (template | skyrim), AMBIENT_SCALE (see "Skyrim lights"
// below).
// Lookup order: cell entry, "*" entry, environment variable, built-in default.
var lightCfgPath = Path.Combine(outDir, "lighting.json");
var lightCfg = File.Exists(lightCfgPath)
    ? JsonSerializer.Deserialize<Dictionary<string, Dictionary<string, string>>>(File.ReadAllText(lightCfgPath))!
    : new Dictionary<string, Dictionary<string, string>>();
string Setting(string cell, string key, string fallback) =>
    lightCfg.TryGetValue(cell, out var c) && c.TryGetValue(key, out var v) ? v
    : lightCfg.TryGetValue("*", out var d) && d.TryGetValue(key, out var w) ? w
    : Environment.GetEnvironmentVariable(key) ?? fallback;

// ---- Skyrim lights (cell refs carrying a "light" object, from scripts/interior/make_skyrim_interior.py) -----------------
// One Starfield LIGH per distinct Skyrim light: a copy of the cell's OMNI_LIGHT base with the Skyrim radius (units / 70 =
// metres, x LIGHT_RADIUS_SCALE), colour, flicker, a colour temperature estimated from the colour (LIGHT_TEMPERATURE=keep
// leaves the template's) and luminous power = template lumens x LIGHT_POWER x max(fade, 1) x max(1, (radius / template
// radius)^2), clamped to 1x..16x of the template's (owner's first run: scaling below the template made the inn darker). Field names follow Mutagen's Starfield Light (DAT2: Radius, Color,
// FlickerPeriod, FlickerIntensityAmplitude, FlickerMovementAmplitude, PbrLightTemperatureK, PbrLuminousPowerLm); they are
// set by reflection so a renamed field is reported (lightNotes) instead of breaking the build.
// CELL_AMBIENT=skyrim (opt-in): the cell gets its own XCLL, copied field by field from its lighting template, with the
// Skyrim cell's ambient / directional colours (x AMBIENT_SCALE).
var sfData0 = Environment.GetEnvironmentVariable("STARFIELD_DATA");
IStarfieldModGetter? sfMod = null;          // Starfield.esm, read lazily (only when a Skyrim light or CELL_AMBIENT needs it)
ILinkCache? sfCache = null;
ILinkCache SfCache()
{
    if (sfCache != null) return sfCache;
    var esm = Path.Combine(sfData0 ?? throw new InvalidOperationException("set STARFIELD_DATA to the Starfield Data folder"), "Starfield.esm");
    var overlay = StarfieldMod.CreateFromBinaryOverlay(esm, release);    // as dotnet/SfInspect
    sfMod = overlay;
    return sfCache = overlay.ToImmutableLinkCache();
}
var lightNotes = new SortedSet<string>();
var lightBases = new Dictionary<string, FormKey>();
object? GetProp(object o, string name) => o.GetType().GetProperty(name)?.GetValue(o);
void SetProp(object o, string name, object value)
{
    var p = o.GetType().GetProperty(name);
    if (p == null || !p.CanWrite) { lightNotes.Add($"{o.GetType().Name}.{name}: no writable property, not set"); return; }
    var t = Nullable.GetUnderlyingType(p.PropertyType) ?? p.PropertyType;
    try
    {
        p.SetValue(o, t.IsInstanceOfType(value) ? value
                      : t.IsEnum && value is string es ? Enum.Parse(t, es)
                      : Convert.ChangeType(value, t, CultureInfo.InvariantCulture));
    }
    catch (Exception e) { lightNotes.Add($"{o.GetType().Name}.{name} ({t.Name}): {e.GetType().Name}, not set"); }
}
double ToDouble(object? v) => v == null ? 0 : Convert.ToDouble(v, CultureInfo.InvariantCulture);
// McCamy's approximation: sRGB colour -> correlated colour temperature (K), clamped to 1000..10000
static uint ColourTemperature(int r8, int g8, int b8)
{
    static double Lin(int c) { var v = c / 255.0; return v <= 0.04045 ? v / 12.92 : Math.Pow((v + 0.055) / 1.055, 2.4); }
    double r = Lin(r8), g = Lin(g8), b = Lin(b8);
    double X = 0.4124 * r + 0.3576 * g + 0.1805 * b, Y = 0.2126 * r + 0.7152 * g + 0.0722 * b, Z = 0.0193 * r + 0.1192 * g + 0.9505 * b;
    var sum = X + Y + Z;
    if (sum <= 1e-9) return 6500;
    double x = X / sum, y = Y / sum, n = (x - 0.3320) / (0.1858 - y);
    return (uint)Math.Clamp(449 * n * n * n + 3525 * n * n + 6823.3 * n + 5520.33, 1000, 10000);
}
// 2026-11-29 (owner, Warmaiden's: the window light "still looks white and fluorescent"): PbrLightTemperatureK has no
// visible effect on our lights (verified, same-spot screenshots: 4194 K -> 3242 K moved the lit wall's red / blue 1.07 ->
// 1.09, its colour mix unchanged), so the light's colour is all Starfield uses. LIGHT_COLOUR_GEL_MIRED: a fixed warming gel
// on the colour, the ratio of a black body `mired` warmer than 6500 K to 6500 K (Tanner Helland's fit, linear sRGB),
// normalised to its red: 30 mired = (1, 0.849, 0.751)
static double[] BlackBodyLinear(double kelvin)
{
    double t = kelvin / 100;
    double r = t <= 66 ? 255 : 329.698727446 * Math.Pow(t - 60, -0.1332047592);
    double g = t <= 66 ? 99.4708025861 * Math.Log(t) - 161.1195681661 : 288.1221695283 * Math.Pow(t - 60, -0.0755148492);
    double b = t >= 66 ? 255 : t <= 19 ? 0 : 138.5177312231 * Math.Log(t - 10) - 305.0447927307;
    static double Lin(double v) { v = Math.Clamp(v, 0, 255) / 255; return v <= 0.04045 ? v / 12.92 : Math.Pow((v + 0.055) / 1.055, 2.4); }
    return new[] { Lin(r), Lin(g), Lin(b) };
}
static (int, int, int) ColourGel(int r8, int g8, int b8, double mired)
{
    if (mired == 0) return (r8, g8, b8);
    var a = BlackBodyLinear(1e6 / (1e6 / 6500 + mired)); var w = BlackBodyLinear(6500);
    double[] gel = { a[0] / w[0], a[1] / w[1], a[2] / w[2] };
    var m = gel.Max();
    static double Lin(int c) { var v = c / 255.0; return v <= 0.04045 ? v / 12.92 : Math.Pow((v + 0.055) / 1.055, 2.4); }
    static int Srgb(double v) { v = Math.Clamp(v, 0, 1); return (int)Math.Round(255 * (v <= 0.0031308 ? 12.92 * v : 1.055 * Math.Pow(v, 1 / 2.4) - 0.055)); }
    return (Srgb(Lin(r8) * gel[0] / m), Srgb(Lin(g8) * gel[1] / m), Srgb(Lin(b8) * gel[2] / m));
}
// a temperature shifted by `mired` (1e6 / K) towards warm, clamped to 1000..10000 K
static uint WarmerTemperature(uint kelvin, float mired) =>
    (uint)Math.Clamp(Math.Round(1e6 / (1e6 / Math.Max(kelvin, 1u) + mired)), 1000, 10000);
var soundsCleared = new SortedSet<string>();         // looping sounds taken off copied Starfield lights / furniture
// 2026-11-21 (docs/interior/lighting-model.md): the cell JSON's "light_scale" = Skyrim's eye adaptation for that room
// (fo4sf.lightmodel.adaptation_scale): our image space holds a fixed exposure, so the room's lights carry it instead.
// Set per cell before its lights are made; LIGHT_ADAPT 0 ignores it
float cellLightScale = 1f;
// spot: "" (a point light as before) or "down" / "up" (2026-11-30: Skyrim's shadow lights as Starfield shadow spotlights,
// fo4sf.lightmodel.shadow_aim); radiusCapM / lmScale: the small non-shadow glow kept under a low ("up") one
FormKey SkyrimLight(string cell, JsonElement L, FormKey template, string spot = "", float radiusCapM = 0f, double lmScale = 1.0)
{
    float F(string k, float d) => L.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetSingle() : d;
    var c = L.GetProperty("color");
    int cr = c[0].GetInt32(), cg = c[1].GetInt32(), cb = c[2].GetInt32();
    float power = float.Parse(Setting(cell, "LIGHT_POWER", "1"), CultureInfo.InvariantCulture);
    float rscale = float.Parse(Setting(cell, "LIGHT_RADIUS_SCALE", "1"), CultureInfo.InvariantCulture);
    var temperature = Setting(cell, "LIGHT_TEMPERATURE", "skyrim");
    // "warm": the colour's temperature shifted LIGHT_MIRED_SHIFT mired warmer (a fixed CTO-gel-like shift). Skyrim's colours
    // read as warm in its sRGB lighting but as near-white at their own temperature in Starfield's (owner 2026-11-16,
    // Faendal's house: fill lights 198,162,100 = 3623 K "white and strong"); 95 mired puts Skyrim's fire light 173,103,52
    // (2321 K) on Starfield's own fire lights' 1900 K (LGT_Fire_Candle / _Cauldron) and the fill lights at ~2700 K
    float miredShift = float.Parse(Setting(cell, "LIGHT_MIRED_SHIFT", "95"), CultureInfo.InvariantCulture);
    var radiusExp = Setting(cell, "LIGHT_RADIUS_EXPONENT", "keep");
    var distAtt = Setting(cell, "LIGHT_DISTANCE_ATTENUATION", "on");
    var gelMired = double.Parse(Setting(cell, "LIGHT_COLOUR_GEL_MIRED", "0"), CultureInfo.InvariantCulture);
    // 2026-12-01 (owner: "Yes do that now", Dragonsreach's missing window daylight and fire pit glow): the light's
    // "role" (fo4sf.lightmodel.light_role). daylight: DAYLIGHT_COOL_MIRED, when set, replaces the warming gel with a
    // cooling one (that many mired bluer); lumens x DAYLIGHT_POWER. hearth: lumens x HEARTH_POWER. Unset: as before.
    var role = L.TryGetProperty("role", out var rv) && rv.ValueKind == JsonValueKind.String ? rv.GetString()! : "";
    double roleLm = 1.0;
    if (role == "daylight")
    {
        var cool = Setting(cell, "DAYLIGHT_COOL_MIRED", "");
        if (cool != "") gelMired = -double.Parse(cool, CultureInfo.InvariantCulture);
        roleLm = double.Parse(Setting(cell, "DAYLIGHT_POWER", "1"), CultureInfo.InvariantCulture);
    }
    else if (role == "hearth") roleLm = double.Parse(Setting(cell, "HEARTH_POWER", "1"), CultureInfo.InvariantCulture);
    // owner 2026-11-16 on LGT_Fire_Cauldron as the base: "very flickery and incredibly dark". LIGHT_FLICKER template: the
    // base's own flicker (Starfield's fire: period 1 s, its effect sequence) instead of Skyrim's (0.33 s, and a movement
    // in Skyrim units that was written as metres: 2 - 16 m of jitter); LIGHT_FALLOFF skyrim: Skyrim's falloff exponent
    // (1 on every Riverwood light) instead of the base's 2 (light dies off faster: the dark room)
    // LIGHT_FLICKER subtle (owner 10:53 on "template": "going from dark to light because of the flicker as opposed to a
    // subtle flicker": the base's flicker sequence swings the whole light, amplitude 1.33): the base's effect sequence is
    // removed and the plain flicker (FlickerEffect Flicker, as LGT_MemorialFire) runs at LIGHT_FLICKER_INTENSITY, period
    // LIGHT_FLICKER_PERIOD, no movement
    var flickerMode = Setting(cell, "LIGHT_FLICKER", "skyrim");
    float flickerIntensity = float.Parse(Setting(cell, "LIGHT_FLICKER_INTENSITY", "0.15"), CultureInfo.InvariantCulture);
    float flickerPeriod = float.Parse(Setting(cell, "LIGHT_FLICKER_PERIOD", "0.5"), CultureInfo.InvariantCulture);
    var falloffMode = Setting(cell, "LIGHT_FALLOFF", "keep");
    float radius = Math.Max(F("radius", 300f) / UnitsPerMetre, 1f) * rscale, fade = Math.Max(F("fade", 1f), 0.05f);
    if (radiusCapM > 0f) radius = Math.Min(radius, radiusCapM);
    if (radiusCapM < 0f) radius = -radiusCapM;      // a negative cap: this reach exactly (WINDOW_SPOT_RADIUS_M)
    // 2026-12-01 (owner on Skyrim's pillar shadows: "Do that now"): SHADOW_SPOT_RADIUS_SCALE lengthens a shadow spot's
    // reach (Starfield's radius window ends it about where Skyrim's light still casts the pillars' long shadows)
    if (spot != "") radius *= float.Parse(Setting(cell, "SHADOW_SPOT_RADIUS_SCALE", "1"), CultureInfo.InvariantCulture);
    // a shadow spotlight's lumens: x SHADOW_SPOT_LUMENS (lighting.json, default 0.37 = a 150 degree cone's solid angle
    // over the full sphere, supported hypothesis that Starfield's lumens spread over the cone: the same light per area)
    // 2026-12-02: a lighting mod's own spotlight ("spot", fo4sf.lightoverlay) as a study spot of its cone: lumens x the
    // cone's share of the sphere (as SHADOW_SPOT_LUMENS: Starfield spreads a spot's lumens over its cone, supported)
    double spotLm = spot == "" ? 1.0
        : spot.StartsWith("study:") ? (L.TryGetProperty("spot", out var modSpotL) && modSpotL.ValueKind == JsonValueKind.Object
                                       && modSpotL.TryGetProperty("cone_fraction", out var cf) ? cf.GetDouble() : 1.0)
        : double.Parse(Setting(cell, "SHADOW_SPOT_LUMENS", "0.37"), CultureInfo.InvariantCulture);
    float spotFov = float.Parse(Setting(cell, "SHADOW_SPOT_FOV", "150"), CultureInfo.InvariantCulture);
    bool flicker = L.TryGetProperty("flicker", out var fl) && fl.ValueKind == JsonValueKind.True;
    var falloffOverride = Setting(cell, "LIGHT_FALLOFF_EXPONENT", "");
    bool contactShadows = Setting(cell, "CONTACT_SHADOWS", "0") == "1";
    float spotAreaM = float.Parse(Setting(cell, "SHADOW_SPOT_AREA_M", "0"), CultureInfo.InvariantCulture);
    // the cap on (power x fade x area): 16 before 2026-11-21 held Sven's 65.7 m light to 64000 lm where the rule gives
    // 135x (the audit: his house 1.8 stops under the rest); LIGHT_MAX_SCALE, default 256
    double maxScale = double.Parse(Setting(cell, "LIGHT_MAX_SCALE", "256"), CultureInfo.InvariantCulture);
    // 2026-12-02 (owner: "Yes" - can a light drop the inverse square; TiledDeferredLight has a per-light path without it):
    // the cell JSON's "light_flags" ORs raw LIGH flag bits into the base (the spread room's flag pads; vanilla's direct
    // spots carry 193 = 1 + 64 + 128, bit 1 unnamed in Mutagen)
    int extraFlags = L.TryGetProperty("light_flags", out var lfv) && lfv.ValueKind == JsonValueKind.Number ? lfv.GetInt32() : 0;
    var key = string.Create(CultureInfo.InvariantCulture,
        $"LIGH:{template.ID:X6}:{radius:0.00}:{cr},{cg},{cb}:{fade:0.###}:{power:0.###}:{temperature}:{miredShift:0.#}:{(flicker ? 1 : 0)}:{flickerMode}:{flickerIntensity:0.###}:{flickerPeriod:0.###}:{falloffMode}:{F("falloff_exponent", 1f):0.###}:{cellLightScale:0.###}:{maxScale:0.#}:{F("calib_lumens", 0f):0.#}:{(Setting(cell, "LIGHT_DISTANCE_FIT", "1") != "0" ? F("fit_scale", 1f) : 1f):0.##}:{F("area_radius_m", 0f):0.###}:{Setting(cell, "LIGHT_RULE", "match")}:{F("match_scale", -1f):0.####}:{radiusExp}:{gelMired:0.#}:{distAtt}:{spot}:{spotLm:0.###}:{spotFov:0.#}:{lmScale:0.###}:{role}:{roleLm:0.###}:{falloffOverride}:{(contactShadows ? 1 : 0)}:{spotAreaM:0.##}:{extraFlags}");
    if (lightBases.TryGetValue(key, out var have)) return have;
    if (!SfCache().TryResolve<ILightGetter>(template, out var tpl))
        throw new InvalidOperationException($"OMNI_LIGHT {template} is not a LIGH in Starfield.esm");
    var nl = (Light)tpl.Duplicate(Id(key));
    // 2026-11-21 (owner: "an ambient electrical buzz i hear, cant trace it"): a Starfield light can carry its own looping
    // sound (LLSH); Skyrim's lights make none
    if (nl.SoundReference != null) { nl.SoundReference = null; soundsCleared.Add($"light {tpl.EditorID}"); }
    nl.EditorID = $"FO4Port_SkyLight_{lightBases.Count:D3}";
    double tplRadius = ToDouble(GetProp(nl, "Radius")), tplLm = ToDouble(GetProp(nl, "PbrLuminousPowerLm"));
    SetProp(nl, "Radius", radius);
    var oldColour = GetProp(nl, "Color") is System.Drawing.Color oc ? oc : System.Drawing.Color.White;
    var (gr, gg, gb) = ColourGel(cr, cg, cb, gelMired);
    SetProp(nl, "Color", System.Drawing.Color.FromArgb(oldColour.A, gr, gg, gb));
    if (temperature == "warm") SetProp(nl, "PbrLightTemperatureK", WarmerTemperature(ColourTemperature(cr, cg, cb), miredShift));
    else if (temperature != "keep") SetProp(nl, "PbrLightTemperatureK", ColourTemperature(cr, cg, cb));
    // 2026-11-29 (owner: the window light's "obvious circular shape"): LIGHT_RADIUS_EXPONENT (lighting.json; "keep" = the
    // base's 4) into RadiusFalloutExponent, the exponent of Starfield's radius window (1 - (d/R)^n): 2 is Skyrim's own
    // window shape, without the hard rim of 4 (supported hypothesis, fo4sf.lightmodel.SF_RADIUS_EXPONENT)
    if (radiusExp != "keep") SetProp(nl, "RadiusFalloutExponent", float.Parse(radiusExp, CultureInfo.InvariantCulture));
    // 2026-11-29 (owner: "the whites are just too concentrated"): LIGHT_DISTANCE_ATTENUATION off sets the light's
    // no-inverse-square flag, so it is its radius window alone, Skyrim's flat shape (fo4sf.lightmodel.SF_DISTANCE_ATTENUATION).
    // 2026-12-02 (owner: "Yes, switch it"): measured in the spread cell, that is LIGH flag 64 (Mutagen's name:
    // DisableSpecular), not 128 (Mutagen's DisableDistanceAttenuation: no change on an omni, cuts a spot to a disc)
    if (distAtt == "off") nl.Flags |= NoDistanceAttenuation;
    if (extraFlags != 0) { nl.Flags |= (Light.Flag)extraFlags; nl.EditorID += $"_F{extraFlags}"; }
    if (tplLm > 0)
    {
        // bigger than the template: more lumens to reach as far; smaller: the template's (scaling down made the inn darker)
        var area = tplRadius > 0 ? Math.Max(1.0, Math.Pow(radius / tplRadius, 2)) : 1.0;
        double lm;
        // 2026-11-29 (owner, Whiterun: "so much of it looks like spotlights"): LIGHT_RULE "match" (default) - the lumens
        // that match Skyrim's seen light where this light lands, relative to the 8 m reference (fo4sf.lightmodel.
        // match_scale), with no floor at the template; "area" (or no match_scale in the cell JSON) - the rule before
        if (Setting(cell, "LIGHT_RULE", "match") == "match" && F("match_scale", -1f) > 0f)
            lm = tplLm * Math.Clamp(power * F("match_scale", 1f), 1.0 / 64.0, maxScale) * cellLightScale;
        else
        {
            lm = tplLm * Math.Clamp(power * Math.Max(fade, 1f) * area, 1.0, maxScale) * cellLightScale;
            // 2026-11-21: fitted at the distance the light lands (fo4sf.lightmodel.distance_fit, the calibration cell's
            // measured falloff); LIGHT_DISTANCE_FIT 0 in lighting.json turns it off
            if (Setting(cell, "LIGHT_DISTANCE_FIT", "1") != "0") lm *= F("fit_scale", 1f);
        }
        // the light calibration cell (scripts/interior/light_calib.py): exact lumens, no rule
        if (F("calib_lumens", 0f) > 0f) lm = F("calib_lumens", 0f);
        lm *= spotLm * lmScale * roleLm;
        SetProp(nl, "PbrLuminousPowerLm", (uint)Math.Round(lm));
    }
    else lightNotes.Add($"template {template} has no PbrLuminousPowerLm: power not scaled");
    if (flickerMode == "subtle")
    {
        if (GetProp(nl, "Components") is System.Collections.IList comps)
            for (int ci = comps.Count - 1; ci >= 0; ci--)
                if (comps[ci]?.GetType().Name.Contains("EffectSequence") == true) comps.RemoveAt(ci);
        SetProp(nl, "FlickerEffect", flicker ? "Flicker" : "None");
        SetProp(nl, "FlickerPeriod", flickerPeriod);
        SetProp(nl, "FlickerIntensityAmplitude", flicker ? flickerIntensity : 0f);
        SetProp(nl, "FlickerMovementAmplitude", 0f);
    }
    else if (flicker && flickerMode != "template")
    {
        SetProp(nl, "FlickerPeriod", F("flicker_period", 0.2f));
        SetProp(nl, "FlickerIntensityAmplitude", F("flicker_intensity", 0.2f));
        SetProp(nl, "FlickerMovementAmplitude", F("flicker_movement", 0f) / UnitsPerMetre);   // Skyrim units -> metres
    }
    if (falloffMode == "skyrim") SetProp(nl, "FalloffExponent", F("falloff_exponent", 1f));
    // 2026-12-01 (owner: "probe starfields shaders and lights and shadow system"): LIGHT_FALLOFF_EXPONENT forces
    // FalloffExponent (vanilla: 2 / 1, a few 0.2 - 0.75); CONTACT_SHADOWS 1 gives the light the ContactShadowComponent
    // most vanilla lights carry (copied from LGT_Interior_Omni_NS_Warm_003_4k 12A754; LGT_Fire_Cauldron has none);
    // SHADOW_SPOT_AREA_M makes a shadow spot a diffuse Rectangle area light that wide and high (vanilla AreaRect softboxes)
    if (falloffOverride != "") SetProp(nl, "FalloffExponent", float.Parse(falloffOverride, CultureInfo.InvariantCulture));
    if (contactShadows && GetProp(nl, "Components") is System.Collections.IList cl0
        && !cl0.Cast<object>().Any(o => o.GetType().Name.Contains("ContactShadow"))
        && SfCache().TryResolve<ILightGetter>(new FormKey(sfEsm, 0x12A754), out var csTpl)
        && csTpl.Components.OfType<IContactShadowComponentGetter>().FirstOrDefault() is { } csGetter)
        cl0.Add(csGetter.DeepCopy());
    if (spot != "" && spotAreaM > 0f)
    {
        nl.AreaLight ??= new AreaLight();
        nl.AreaLight.Type = AreaLight.TypeOption.Rectangle;
        nl.AreaLight.Width = spotAreaM;
        nl.AreaLight.Height = spotAreaM;
        nl.AreaLight.IsDiffuse = true;
    }
    // 2026-11-21 (owner: walls right at a light far too bright): a light's size (FLAD AreaLight, Type Sphere) from the
    // cell JSON's area_radius_m; the calibration cell's rows 4, 5 measure what it does to the falloff near the light
    if (F("area_radius_m", 0f) > 0f)
    {
        nl.AreaLight ??= new AreaLight();
        nl.AreaLight.Type = AreaLight.TypeOption.Sphere;
        nl.AreaLight.Radius = F("area_radius_m", 0f);
    }
    if (spot.StartsWith("study:"))
    {
        // the light study cell (light_calib.py --study): "study:<LightType>:<fov>", exact lumens (calib_lumens)
        var parts = spot.Split(':');
        SetProp(nl, "Type", parts[1]);
        SetProp(nl, "FOV", float.Parse(parts[2], CultureInfo.InvariantCulture));
        SetProp(nl, "InnerFOV", 0f);
        nl.EditorID += "_Study";
    }
    else if (spot != "")
    {
        SetProp(nl, "Type", "ShadowSpotlight");
        SetProp(nl, "FOV", spotFov);
        SetProp(nl, "InnerFOV", 0f);
        nl.EditorID += "_ShadowSpot";
    }
    mod.Lights.Add(nl);
    lightBases[key] = nl.FormKey;
    if (lightBases.Count <= 12)
        Console.WriteLine(string.Create(CultureInfo.InvariantCulture,
            $"  light {nl.EditorID}: radius {tplRadius:0.##} -> {GetProp(nl, "Radius")} m, lumens {tplLm:0} -> {GetProp(nl, "PbrLuminousPowerLm")}, " +
            $"colour {cr},{cg},{cb} -> {gr},{gg},{gb}, {GetProp(nl, "PbrLightTemperatureK")} K, falloff {GetProp(nl, "FalloffExponent")} / radius {GetProp(nl, "RadiusFalloutExponent")}{(distAtt == "off" ? " no distance attenuation" : "")}, flicker {(flicker ? flickerMode : "none")} " +
            $"{GetProp(nl, "FlickerPeriod")} s x{GetProp(nl, "FlickerIntensityAmplitude")} move {GetProp(nl, "FlickerMovementAmplitude")} " +
            $"({GetProp(nl, "FlickerEffect")}, {(GetProp(nl, "Components") as System.Collections.ICollection)?.Count ?? 0} components), " +
            $"area {nl.AreaLight?.Type} {nl.AreaLight?.Radius:0.##} m"));
    return nl.FormKey;
}
// 2026-12-01 (owner: "Yes, Dragonsreach first"): a light of the room's Starfield rig (fo4sf.lightmodel.starfield_rig,
// the cell JSON's "sf_rig"): a copy of the vanilla kit light it names (template: a down / wash spotlight or a glow omni,
// as the Lodge uses them) with the rig's colour (through LIGHT_COLOUR_GEL_MIRED, as every converted light: Starfield shows
// Skyrim's colours too white, 2026-11-29), lumens x RIG_POWER (lighting.json, default 1), radius and cone. Everything else
// - falloff, distance attenuation, shadows, volumetrics, flags - stays the kit light's own.
FormKey RigLight(string cell, JsonElement s)
{
    var tplKey = new FormKey(sfEsm, Convert.ToUInt32(s.GetProperty("template").GetString()!, 16));
    var c = s.GetProperty("color");
    int cr = c[0].GetInt32(), cg = c[1].GetInt32(), cb = c[2].GetInt32();
    var gelMired = double.Parse(Setting(cell, "LIGHT_COLOUR_GEL_MIRED", "0"), CultureInfo.InvariantCulture);
    double power = double.Parse(Setting(cell, "RIG_POWER", "1"), CultureInfo.InvariantCulture);
    double lm = s.GetProperty("lumens").GetDouble() * power;
    float radius = s.GetProperty("radius_m").GetSingle();
    float? fov = s.TryGetProperty("fov", out var fv) && fv.ValueKind == JsonValueKind.Number ? fv.GetSingle() : null;
    var key = string.Create(CultureInfo.InvariantCulture, $"RIG:{tplKey.ID:X6}:{cr},{cg},{cb}:{gelMired:0.#}:{lm:0}:{radius:0.0}:{fov:0.#}");
    if (lightBases.TryGetValue(key, out var have)) return have;
    if (!SfCache().TryResolve<ILightGetter>(tplKey, out var tpl))
        throw new InvalidOperationException($"rig template {tplKey} is not a LIGH in Starfield.esm");
    var nl = (Light)tpl.Duplicate(Id(key));
    if (nl.SoundReference != null) { nl.SoundReference = null; soundsCleared.Add($"light {tpl.EditorID}"); }
    nl.EditorID = $"FO4Port_RigLight_{lightBases.Count:D3}";
    var oldColour = GetProp(nl, "Color") is System.Drawing.Color oc ? oc : System.Drawing.Color.White;
    var (gr, gg, gb) = ColourGel(cr, cg, cb, gelMired);
    SetProp(nl, "Color", System.Drawing.Color.FromArgb(oldColour.A, gr, gg, gb));
    SetProp(nl, "PbrLuminousPowerLm", (uint)Math.Max(1, Math.Round(lm)));
    SetProp(nl, "Radius", radius);
    if (fov is float f) SetProp(nl, "FOV", f);
    mod.Lights.Add(nl);
    lightBases[key] = nl.FormKey;
    return nl.FormKey;
}
void SkyrimAmbient(Cell cell, string src4, JsonElement sl, FormKey templateKey)
{
    if (!SfCache().TryResolve<ILightingTemplateGetter>(templateKey, out var tpl))
    {
        lightNotes.Add($"lighting template {templateKey} not found: CELL_AMBIENT ignored");
        return;
    }
    var cl = new CellLighting();
    foreach (var p in typeof(CellLighting).GetProperties().Where(p => p.CanWrite))
    {
        var name = p.Name switch { "LightFadeBegin" => "LightFadeStartDistance", "LightFadeEnd" => "LightFadeEndDistance", var n => n };
        var v = GetProp(tpl, name);
        if (v != null && (Nullable.GetUnderlyingType(p.PropertyType) ?? p.PropertyType).IsInstanceOfType(v)) p.SetValue(cl, v);
    }
    var scale = float.Parse(Setting(src4, "AMBIENT_SCALE", "1"), CultureInfo.InvariantCulture);
    System.Drawing.Color Col(JsonElement a, object? old) => System.Drawing.Color.FromArgb(old is System.Drawing.Color o ? o.A : 0,
        (int)Math.Clamp(a[0].GetInt32() * scale, 0, 255), (int)Math.Clamp(a[1].GetInt32() * scale, 0, 255), (int)Math.Clamp(a[2].GetInt32() * scale, 0, 255));
    if (sl.TryGetProperty("ambient", out var amb)) SetProp(cl, "AmbientColor", Col(amb, GetProp(cl, "AmbientColor")));
    if (sl.TryGetProperty("directional", out var dir)) SetProp(cl, "DirectionalColor", Col(dir, GetProp(cl, "DirectionalColor")));
    cell.Lighting = cl;
    Console.WriteLine($"  cell lighting: template {templateKey} values + Skyrim ambient {amb} x{scale}");
}

// ---- navmeshes ----------------------------------------------------------------------------------------------------------
// cell.json "navmeshes": Skyrim navmeshes already translated to Starfield's layout (src/fo4sf/skyrimnavmesh.py: version 17,
// Skyrim units, Skyrim form keys, links leaving the cell cut). Here: positions / grid to metres, the parent = this cell,
// edge links -> this cell's new navmeshes, door links -> the converted door references (a door that was not placed loses
// its link; the triangles stay). Mutagen's Starfield NavmeshGeometry: names and layout checked against Mutagen's dev source
// (Oct 2026; alpha.67 has no tag): NavmeshGeometry.xml / NavmeshTriangle.cs / TeleportDestination.cs / Door.xml.
string WriteNavmeshes(Cell cell, string cellName, JsonElement root, Dictionary<string, FormKey> placedBySource)
{
    if (!root.TryGetProperty("navmeshes", out var navs) || navs.ValueKind != JsonValueKind.Array) return "";
    var keys = new Dictionary<string, FormKey>();
    foreach (var n in navs.EnumerateArray())
    {
        var nk = n.GetProperty("formkey").GetString()!;
        keys[nk] = Id($"NAVM:{cellName}:{nk}");
        sourceMap[nk] = keys[nk].ToString();
    }
    int written = 0, triangles = 0, doorsKept = 0, doorsLost = 0;
    foreach (var n in navs.EnumerateArray())
    {
        var src = n.GetProperty("formkey").GetString()!;
        var (geo, t, dk, dl) = NavGeometry(n.GetProperty("geometry"),
            new CellNavmeshParent { Parent = new FormLink<ICellGetter>(cell.FormKey) }, keys,
            door => placedBySource.TryGetValue(door, out var placedDoor) ? placedDoor : null);
        triangles += t; doorsKept += dk; doorsLost += dl;
        cell.NavigationMeshes.Add(new NavigationMesh(keys[src], release) { NavmeshGeometry = geo });
        navInfos.Add((keys[src], geo, null, 0, 0, cell.FormKey));
        written++;
    }
    return written == 0 ? "" : $"; navmeshes {written} ({triangles} triangles, door links {doorsKept} kept / {doorsLost} to doors not placed)";
}

// One navmesh's geometry from its JSON (positions in Skyrim units -> metres, links -> `keys`, doors -> doorOf or lost).
// Shared by the interiors (cell parent) and the exterior (world + grid parent, EXTERIOR_NAVMESH).
(NavmeshGeometry geo, int triangles, int doorsKept, int doorsLost) NavGeometry(JsonElement g, ANavmeshParent parent,
    Dictionary<string, FormKey> keys, Func<string, FormKey?> doorOf)
{
    int triangles = 0, doorsKept = 0, doorsLost = 0;
    var geo = new NavmeshGeometry
    {
        NavmeshVersion = 17,
        CrcHash = 0xA5E9A03C,                                                      // PathingCell
        Parent = parent,
    };
    foreach (var v in g.GetProperty("vertices").EnumerateArray())
        geo.Vertices.Add(new NavmeshVertex
        {
            Point = new P3Float(v[0].GetSingle() / UnitsPerMetre, v[1].GetSingle() / UnitsPerMetre, v[2].GetSingle() / UnitsPerMetre),
            Unknown = unchecked((int)v[3].GetUInt32()),
        });
    foreach (var t in g.GetProperty("triangles").EnumerateArray())
    {
        var tv = t.GetProperty("v"); var te = t.GetProperty("e");
        geo.Triangles.Add(new NavmeshTriangle
        {
            Vertices = new P3Int16(unchecked((short)tv[0].GetUInt16()), unchecked((short)tv[1].GetUInt16()), unchecked((short)tv[2].GetUInt16())),
            EdgeLink_0_1 = unchecked((short)te[0].GetUInt16()),
            EdgeLink_1_2 = unchecked((short)te[1].GetUInt16()),
            EdgeLink_2_0 = unchecked((short)te[2].GetUInt16()),
            Height = t.GetProperty("height").GetSingle(),
            Unknown = t.GetProperty("unknown").GetByte(),
            Flags = (NavmeshTriangle.Flag)t.GetProperty("flags").GetInt32(),
            CoverFlags = t.GetProperty("cover").GetUInt16(),
        });
        triangles++;
    }
    foreach (var l in g.GetProperty("edge_links").EnumerateArray())
        geo.EdgeLinks.Add(new EdgeLink
        {
            Unknown = l.GetProperty("type").GetInt32(),
            Mesh = new FormLink<INavigationMeshGetter>(keys[l.GetProperty("navmesh").GetString()!]),
            TriangleIndex = l.GetProperty("triangle").GetInt16(),
            Unknown2 = (sbyte)l.GetProperty("edge").GetInt32(),
        });
    foreach (var d in g.GetProperty("door_links").EnumerateArray())
    {
        var door = d.GetProperty("door").GetString() ?? "";
        if (doorOf(door) is not FormKey doorKey) { doorsLost++; continue; }
        geo.DoorTriangles.Add(new DoorTriangle
        {
            TriangleBeforeDoor = d.GetProperty("triangle").GetInt16(),
            Unknown = unchecked((int)0xE48B73F3),                                      // PathingDoor
            Door = new FormLink<IPlacedObjectGetter>(doorKey),
        });
        doorsKept++;
    }
    var grid = g.GetProperty("grid");
    geo.GridSize = grid.GetProperty("divisor").GetUInt32();
    var size = grid.GetProperty("size"); var b = grid.GetProperty("bounds");
    geo.GridMaxDistance = new P2Float(size[0].GetSingle() / UnitsPerMetre, size[1].GetSingle() / UnitsPerMetre);
    geo.GridMin = new P3Float(b[0].GetSingle() / UnitsPerMetre, b[1].GetSingle() / UnitsPerMetre, b[2].GetSingle() / UnitsPerMetre);
    // FLT_MAX (vanilla exterior grids' top, "nothing above") stays FLT_MAX instead of being scaled
    float M(float v) => v >= 3.0e38f ? float.MaxValue : v / UnitsPerMetre;
    geo.GridMax = new P3Float(M(b[3].GetSingle()), M(b[4].GetSingle()), M(b[5].GetSingle()));
    // Mutagen's Starfield GridArrays is not per cell: one flat Int16 run (each cell's u32 count as two Int16, then its
    // triangles) read to the end, then Int32 Unknown3. cell.json carries that run ("grid_raw", skyrimnavmesh.grid_shorts).
    var gridRun = new NavmeshGridArray();
    foreach (var x in g.GetProperty("grid_raw").EnumerateArray()) gridRun.GridCell.Add(x.GetInt16());
    geo.GridArrays.Add(gridRun);
    geo.Unknown3 = g.GetProperty("tail_int32").GetInt32();
    return (geo, triangles, doorsKept, doorsLost);
}

// ---- load doors -------------------------------------------------------------------------------------------------------
// cell.json refs with "teleport" {door, cell, pos, rot, flags} (make_skyrim_interior.py batch: Skyrim load doors whose
// destination door is in another cell of the batch). Their base must be a DOOR, so a converted static model used by a load
// door also gets a DOOR record (no animation graph: Skyrim load doors do not open, they load). LOADDOOR_TEMPLATE=<hex>:
// copy that vanilla Starfield DOOR instead (sounds, keywords) with the model swapped and its animation graph removed.
// The teleport itself is set after every cell is placed (the destination may come later), as XTEL: destination door,
// position / 70, rotation, flags. Mutagen's Starfield TeleportDestination as in its Skyrim one; unverified until built.
var loadDoorBases = new Dictionary<string, FormKey>(StringComparer.OrdinalIgnoreCase);
// Starfield's walk-in load door for caves (DOOR AutoloadDoor_Cave, verified in Starfield.esm: FNAM 02 Automatic, model
// autoloadmarker01.nif as Skyrim's AutoLoadDoor01; its 92 vanilla references carry only XTEL / XNDP / DATA / XSCL).
// Skyrim's walk-in doors become it on both sides: outside (EXTERIOR_DOORS "auto") and inside ("auto_door", 2026-12-14)
var autoloadDoorCave = new FormKey(sfEsm, 0x24F9CE);
int autoDoors = 0;
FormKey LoadDoorBase(string source, FormKey fallback)
{
    if (loadDoorBases.TryGetValue(source, out var have)) return have;
    if (!itemBySource.TryGetValue(source, out var it) || it.door != null) return loadDoorBases[source] = fallback;  // rigged: already a DOOR
    Door rec;
    if (Environment.GetEnvironmentVariable("LOADDOOR_TEMPLATE") is string tplHex)
    {
        if (!SfCache().TryResolve<IDoorGetter>(new FormKey(sfEsm, Convert.ToUInt32(tplHex, 16)), out var tpl))
            throw new InvalidOperationException($"LOADDOOR_TEMPLATE {tplHex} is not a DOOR in Starfield.esm");
        rec = (Door)tpl.Duplicate(Id("LOADDOOR:" + it.editorId));
        for (int i = rec.Components.Count - 1; i >= 0; i--)
            if (rec.Components[i] is AnimationGraphComponent) rec.Components.RemoveAt(i);
    }
    else rec = new Door(Id("LOADDOOR:" + it.editorId), release) { Name = "Door", SoundLevel = SoundLevel.Normal };
    rec.EditorID = "LD_" + it.editorId;
    rec.Model = new Model { File = it.model };
    mod.Doors.Add(rec);
    return loadDoorBases[source] = rec.FormKey;
}
var placedAll = new Dictionary<string, PlacedObject>();                     // every placed reference by source form key
var pendingTeleports = new List<(PlacedObject obj, JsonElement teleport)>();

// ---- cells ------------------------------------------------------------------------------------------------------------
static bool tele0(JsonElement r) => r.TryGetProperty("teleport", out var t) && t.ValueKind == JsonValueKind.Object;
P3Float Pos(JsonElement p) => new(p[0].GetSingle() / UnitsPerMetre, p[1].GetSingle() / UnitsPerMetre, p[2].GetSingle() / UnitsPerMetre);
P3Float Rot(JsonElement o) => new(o[0].GetSingle(), o[1].GetSingle(), o[2].GetSingle());
// a furniture reference's rotation: its Skyrim one, plus its base's frame_turn_deg (make_furniture.py, 2026-11-30: a bed
// whose model was turned to run along x stands turned back by the same angle, so it looks as before; Bethesda's z,
// clockwise, radians in the record)
P3Float FurnRot(JsonElement r, JsonElement bases)
{
    var rot = Rot(r.GetProperty("rot"));
    if (bases.TryGetProperty(r.GetProperty("base").GetString()!, out var fb) && fb.TryGetProperty("frame_turn_deg", out var ft)
        && ft.ValueKind == JsonValueKind.Number)
        rot = new P3Float(rot.X, rot.Y, rot.Z + (float)(ft.GetDouble() * Math.PI / 180.0));
    return rot;
}

// ---- NPCs with their schedules (2026-11-08, owner: "try an NPC with their schedule"; docs/npc/schedules.md) -----------
// ACTORS = scripts/npc/make_schedule.py's actors.json: per NPC a vanilla Starfield NPC to copy (face_fit's template for
// it), the Skyrim cell and spot, and its packages translated to Starfield templates. Each package is a copy of a vanilla
// package that uses the same template (so every input the template has keeps a valid vanilla value), with the Skyrim
// schedule and speed and the translated inputs (by UNAM index). The NPC copy gets those packages only (AI-package template
// flag cleared, its scripts dropped) and is placed in the cell as a persistent ACHR.
var actorsPath = Environment.GetEnvironmentVariable("ACTORS");
JsonElement? actorsRoot = actorsPath == null ? null : JsonDocument.Parse(File.ReadAllText(actorsPath)).RootElement.Clone();
// 2026-11-17 (schedule_readiness: DorthePlay is a sandbox near Frodnar, an NPC): a package location near an NPC follows
// that NPC, as in Skyrim, instead of a marker where it first stood: every actor's ACHR FormKey is reserved here (IdFor;
// PlaceActor's Id gives the same one), so a package can name an actor placed later
var actorTargets = new Dictionary<string, FormKey>();
if (actorsRoot is JsonElement actorsForTargets)
    foreach (var actorRow in actorsForTargets.GetProperty("actors").EnumerateArray())
    {
        var atCell = actorRow.GetProperty("cell").GetString()!;
        var atCellName = atCell == "exterior" ? "exterior" : "FO4Port_" + atCell;
        actorTargets[actorRow.GetProperty("source").GetString()!] = IdFor($"ACHR:{atCellName}:{actorRow.GetProperty("skyrim").GetString()}");
    }
var sfActors = actorsPath == null ? null : StarfieldMod.CreateFromBinaryOverlay(
    Path.Combine(sfData0 ?? throw new InvalidOperationException("ACTORS needs STARFIELD_DATA"), "Starfield.esm"), release);
// package template -> a vanilla package using it to copy: one without an owner quest, scripts or conditions, and with no
// input that names a quest alias (2026-11-08: the first build copied the first user of each template; in game all three
// NPCs wandered the room instead of following their packages, as an NPC does when none of its packages can run)
var vanillaPackage = new Dictionary<FormKey, IPackageGetter>();
bool CleanPackage(IPackageGetter vp)
{
    if (!vp.OwnerQuest.IsNull || vp.VirtualMachineAdapter != null || vp.Conditions.Count > 0) return false;
    foreach (var d in vp.Data.Values)
    {
        if (d is IPackageDataTargetGetter t && t.Target is IPackageTargetAliasGetter) return false;
        if (d is IPackageDataLocationGetter l && l.Location.Target is ILocationFallbackGetter fb
            && fb.Type is LocationTargetRadius.LocationType.AliasForReference or LocationTargetRadius.LocationType.AliasForLocation
                or LocationTargetRadius.LocationType.AliasForCollection) return false;
    }
    return true;
}
if (sfActors != null)
{
    var fallback = new Dictionary<FormKey, IPackageGetter>();
    var clean = new Dictionary<FormKey, IPackageGetter>();
    foreach (var vp in sfActors.Packages)
    {
        if (vp.Type != Package.Types.Package || vp.PackageTemplate.IsNull) continue;
        var tk = vp.PackageTemplate.FormKey;
        fallback.TryAdd(tk, vp);
        if (!CleanPackage(vp)) continue;
        clean.TryAdd(tk, vp);
        // best: clean AND its location is "near editor location" (works for any NPC where it is placed): the A/B test
        // below gives the NPC this vanilla package unchanged as a fallback after ours
        if (!vanillaPackage.ContainsKey(tk) && vp.Data.Values.Any(d => d is IPackageDataLocationGetter l
                && l.Location.Target is ILocationFallbackGetter fb && fb.Type == LocationTargetRadius.LocationType.NearEditorLocation))
            vanillaPackage[tk] = vp;
    }
    foreach (var (tk, vp) in clean) vanillaPackage.TryAdd(tk, vp);
    foreach (var (tk, vp) in fallback)
        if (vanillaPackage.TryAdd(tk, vp)) Console.WriteLine($"package template {tk}: no clean vanilla package; copying {vp.EditorID}");
}
// XMarker: make_schedule.py looks it up in Starfield.esm ("xmarker" in actors.json); 0x3B as Skyrim's / FO4's otherwise
var xMarker = new FormKey(sfEsm, actorsRoot is JsonElement axr && axr.TryGetProperty("xmarker", out var xmj) && xmj.ValueKind == JsonValueKind.String
    ? Convert.ToUInt32(xmj.GetString(), 16) & 0xFFFFFF : 0x00003B);

// Face-test NPCs (2026-11-08, owner: "get them working like the others. with their voices"): face_fit.py --test-plugin's
// S2SFaceTest.esm holds each fitted NPC (face, Skyrim hair, outfit, name, voice type; its Skyrim greetings are conditioned
// GetIsID on THAT record, scripts/npc/npc_voice.py). So the NPC is not copied: FO4Port.esm overrides it (packages, AI
// flags) and places it; the face plugin and its masters become FO4Port's masters (all full masters: sfplugin writes
// them so). ACTOR_LOOK=generic: the earlier generic copy of the vanilla template instead (A/B).
var faceMods = new Dictionary<string, IStarfieldModGetter>(StringComparer.OrdinalIgnoreCase);
var extraMasters = new List<ModKey>();                 // face plugins and their masters, for the write's load order
var animMasters = new List<ModKey>();                  // furniture animation keywords' plugin (S2SStances.esm): loads last
IStarfieldModGetter? FacePlugin(string path)
{
    if (faceMods.TryGetValue(path, out var have)) return have;
    if (!File.Exists(path)) return null;
    var masters = MastersOf(path);
    var lookup = new Cache<IModMasterStyledGetter, ModKey>(x => x.ModKey);
    foreach (var mk in masters) lookup.Set(new KeyedMasterStyle(mk, MasterStyle.Full));
    var fm = StarfieldMod.CreateFromBinaryOverlay(path, release, new BinaryReadParameters { MasterFlagsLookup = lookup });
    foreach (var mk in masters.Append(fm.ModKey))
        if (mk != sfEsm && !extraMasters.Contains(mk)) extraMasters.Add(mk);
    return faceMods[path] = fm;
}

// Outdoor package spots (2026-11-12, owner: "walk around riverwood, go inside and outside"): make_schedule.py --exterior's
// near_exterior_reference: an XMarker at the Skyrim spot in the exterior world's persistent cell (ExtPos: the overlay
// frame), made once per Skyrim reference, placed by the exterior block below (needs EXTERIOR_DIR and its doors/navmesh).
var extMarkers = new List<(PlacedObject m, JsonElement pos)>();
var extMarkerFor = new Dictionary<string, FormKey>();

// Package spots in another cell (2026-12-04, owner: "why isnt it just converting which cell to be in from skyrim"; Sven
// slept all day, Severio's evening was in his own house): make_schedule gives a near_reference / in_cell target the
// Skyrim cell it is in, and that cell is always in the batch. The stand-in XMarker for an editor marker goes into THAT
// cell (built now, or held until it is), one per Skyrim reference; in_cell points at that cell (IdFor: our cells' FormKey
// comes from Skyrim's cell name). Until then both used the NPC's own cell: the inn's spot inside Sven's house.
var builtCells = new Dictionary<string, Cell>(StringComparer.OrdinalIgnoreCase);              // Skyrim cell EditorID -> our cell
var cellLocations = new Dictionary<string, Location>();                 // Skyrim LCTN form key -> our location
var pendingMarkers = new Dictionary<string, List<PlacedObject>>(StringComparer.OrdinalIgnoreCase);
var pendingActors = new Dictionary<string, List<PlacedNpc>>(StringComparer.OrdinalIgnoreCase);   // copies starting in a cell not built yet
var pendingExtActors = new List<(PlacedNpc, JsonElement)>();                                    // copies starting outdoors
var markerFor = new Dictionary<string, FormKey>();                                            // Skyrim ref -> its stand-in XMarker
FormKey CellMarker(string skyCell, string srcRef, JsonElement v)
{
    if (markerFor.TryGetValue(srcRef, out var known)) return known;
    var m = new PlacedObject(Id($"REFR:FO4Port_{skyCell}:{srcRef}:marker"), release)
        { Base = new FormLinkNullable<IPlaceableObjectGetter>(xMarker), Position = Pos(v.GetProperty("pos")), Rotation = Rot(v.GetProperty("rot")) };
    m.MajorRecordFlagsRaw |= 0x400;                                                           // persistent, as package targets are
    if (builtCells.TryGetValue(skyCell, out var built)) built.Persistent.Add(m);
    else
    {
        if (!pendingMarkers.TryGetValue(skyCell, out var list)) pendingMarkers[skyCell] = list = new List<PlacedObject>();
        list.Add(m);
    }
    markerFor[srcRef] = m.FormKey;
    sourceMap[srcRef] = m.FormKey.ToString();
    return m.FormKey;
}

// Linked references (2026-12-06, owner: Whiterun's guards "all congrogate in one area, dont seem to follow the actual
// routine"; scripts/npc/ref_links.py, docs/npc/guards.md): Skyrim stores its guards at a holding spot and sends each to
// its post / round through the placed reference's keyword-less linked reference, the patrol markers chained on the
// same way; Starfield's Patrol and Travel templates read the NPC's linked reference too (verified: Patrol [00002CE0]
// Path Start, Travel [00002CB0] Place to Travel; 2069 of 2080 vanilla PatrolIdleMarker links keyword-less).
// actors.json "links": {Skyrim source: {kind, cell, pos, rot, links: [next source]}}: each node placed once (LINKMARK:
// Starfield's PatrolIdleMarker for an idle marker, XMarkerHeading for a post, XMarker; furniture: the copy this build
// places, made persistent) with its own links; actors' "links" and patrol starts ("chain_ref") point into them.
var linkNodes = new Dictionary<string, JsonElement>(StringComparer.OrdinalIgnoreCase);
if (actorsRoot is JsonElement lnr && lnr.TryGetProperty("links", out var lnj) && lnj.ValueKind == JsonValueKind.Object)
    foreach (var kv in lnj.EnumerateObject()) linkNodes[kv.Name] = kv.Value.Clone();
var linkFurniture = new HashSet<string>(linkNodes.Where(kv => kv.Value.GetProperty("kind").GetString() == "furniture").Select(kv => kv.Key),
                                        StringComparer.OrdinalIgnoreCase);
FormKey SfMarkerBase(string prop, uint fallback) => new(sfEsm, actorsRoot is JsonElement mr && mr.TryGetProperty(prop, out var mj)
    && mj.ValueKind == JsonValueKind.String ? Convert.ToUInt32(mj.GetString(), 16) & 0xFFFFFF : fallback);
var patrolMarkerBase = SfMarkerBase("patrol_marker", 0x002CE2);      // Starfield.esm PatrolIdleMarker (IDLM)
var xMarkerHeading = SfMarkerBase("xmarker_heading", 0x000034);       // Starfield.esm XMarkerHeading (STAT)
var linkFor = new Dictionary<string, FormKey>(StringComparer.OrdinalIgnoreCase);
int linkMarkersPlaced = 0, linksWritten = 0;
// 2026-12-06 (owner, second guard run): a keyworded link a converted package reads (Whiterun's porch round:
// DragonsreachPorchPatrol) gets a keyword of ours, S2S_<Skyrim keyword>, on the link and on the package's target
var linkKeywords = new Dictionary<string, FormKey>(StringComparer.OrdinalIgnoreCase);
FormKey LinkKeyword(string skyKeyword)
{
    if (linkKeywords.TryGetValue(skyKeyword, out var kk)) return kk;
    var kw = new Keyword(Id($"KYWD:link:{skyKeyword}"), release) { EditorID = "S2S_" + skyKeyword };
    mod.Keywords.Add(kw);
    sourceMap["KYWD:" + skyKeyword] = kw.FormKey.ToString();
    return linkKeywords[skyKeyword] = kw.FormKey;
}
void AddLink(IList<LinkedReferences> to, FormKey target, string? keyword = null)
{
    var kwKey = keyword is null ? (FormKey?)null : LinkKeyword(keyword);
    if (to.Any(l => l.Reference.FormKey == target && (kwKey is null ? l.KeywordOrReference.IsNull : l.KeywordOrReference.FormKey == kwKey))) return;
    var l = new LinkedReferences();
    l.Reference.SetTo(target);
    if (kwKey is FormKey kf) l.KeywordOrReference.SetTo(kf);
    to.Add(l);
    linksWritten++;
}
FormKey? LinkNode(string src, List<string> notes)
{
    if (linkFor.TryGetValue(src, out var known)) return known;
    if (!linkNodes.TryGetValue(src, out var node)) { notes.Add($"link {src}: not in actors.json links; no link"); return null; }
    var kind = node.GetProperty("kind").GetString();
    var nodeCell = node.GetProperty("cell").GetString()!;
    if (kind == "furniture")
    {
        if (placedAll.TryGetValue(src, out var fpo))
        {
            linkFor[src] = fpo.FormKey;
            foreach (var nx in node.GetProperty("links").EnumerateArray())
                if (LinkNode(nx.GetString()!, notes) is FormKey nk) AddLink(fpo.LinkedReferences, nk);
            return fpo.FormKey;
        }
        if (PlacedFurnitureKey(src) is FormKey later)
        {
            // placed further on (a cell not built yet): linked to, its own onward links left out
            notes.Add($"link {src}: furniture placed later ({later}); its onward links left out");
            return linkFor[src] = later;
        }
        notes.Add($"link {src}: furniture not placed by this build; a heading marker at its spot instead");
    }
    var mbase = kind == "patrol" ? patrolMarkerBase : kind == "marker" ? xMarker : xMarkerHeading;
    var m = new PlacedObject(Id($"LINKMARK:{src}"), release)
        { Base = new FormLinkNullable<IPlaceableObjectGetter>(mbase), Rotation = Rot(node.GetProperty("rot")) };
    m.MajorRecordFlagsRaw |= 0x400;                                       // persistent, as package targets are
    linkFor[src] = m.FormKey;                                             // before its links: chains loop
    if (nodeCell == "exterior") extMarkers.Add((m, node.GetProperty("pos").Clone()));
    else
    {
        m.Position = Pos(node.GetProperty("pos"));
        if (builtCells.TryGetValue(nodeCell, out var built)) built.Persistent.Add(m);
        else
        {
            if (!pendingMarkers.TryGetValue(nodeCell, out var list)) pendingMarkers[nodeCell] = list = new List<PlacedObject>();
            list.Add(m);
        }
    }
    sourceMap["LINK:" + src] = m.FormKey.ToString();
    linkMarkersPlaced++;
    foreach (var nx in node.GetProperty("links").EnumerateArray())
        if (LinkNode(nx.GetString()!, notes) is FormKey nk) AddLink(m.LinkedReferences, nk);
    return m.FormKey;
}

// The jail (2026-12-06, owner: "i can pay a fine but when they try to take me to jail they just keep entering
// dialogue"; make_schedule.py jails(), docs/npc/guards.md stage 2): the guards' crime faction (guard_convert.py's, in
// S2SGuards.esm) had no prison (PRIS), so "go to jail" had nowhere to go. actors.json "jails": per faction Skyrim's
// prison spot (its JAIL marker's teleport destination), the followers' wait marker and the stolen-goods chest. Placed
// here as Starfield's PrisonMarker [00000004] (the same hard-coded door base as Skyrim's, verified both games) and an
// XMarkerHeading, and this plugin overrides the faction with one PRIS entry: prison marker, companion wait marker,
// the chest for both contraband containers; no ship landing marker (Skyrim has none; unresolved what the engine does).
var prisonMarkerBase = SfMarkerBase("prison_marker", 0x000004);
bool jailsPlaced = false;
void PlaceJails()
{
    if (jailsPlaced || actorsRoot is not JsonElement jr || !jr.TryGetProperty("jails", out var jj) || jj.ValueKind != JsonValueKind.Array) return;
    jailsPlaced = true;
    foreach (var j in jj.EnumerateArray())
    {
        var fj = j.GetProperty("faction");
        var fpath = fj.GetProperty("path").GetString()!;
        var fkey = new FormKey(ModKey.FromNameAndExtension(fj.GetProperty("plugin").GetString()!),
                               Convert.ToUInt32(fj.GetProperty("form_id").GetString(), 16) & 0xFFFFFF);
        var vf = FacePlugin(fpath)?.Factions.FirstOrDefault(f => f.FormKey == fkey);
        if (vf == null) { Console.WriteLine($"jail: faction {fkey} not in {fpath}; no prison"); continue; }
        Cell? CellOf(JsonElement row) => builtCells.TryGetValue(row.GetProperty("cell").GetString()!, out var bc) ? bc : null;
        FormKey? Mark(JsonElement row, FormKey mbase)
        {
            if (row.ValueKind != JsonValueKind.Object) return null;
            var src = row.GetProperty("source").GetString()!;
            var m = new PlacedObject(Id($"JAIL:{src}"), release)
                { Base = new FormLinkNullable<IPlaceableObjectGetter>(mbase), Rotation = Rot(row.GetProperty("rot")) };
            m.MajorRecordFlagsRaw |= 0x400;
            if (row.GetProperty("cell").GetString() == "exterior") extMarkers.Add((m, row.GetProperty("pos").Clone()));
            else if (CellOf(row) is Cell bc) { m.Position = Pos(row.GetProperty("pos")); bc.Persistent.Add(m); }
            else { Console.WriteLine($"jail: {src}'s cell {row.GetProperty("cell").GetString()} not built; not placed"); return null; }
            sourceMap["JAIL:" + src] = m.FormKey.ToString();
            return m.FormKey;
        }
        if (Mark(j.GetProperty("prison"), prisonMarkerBase) is not FormKey prison) continue;
        var wait = j.TryGetProperty("wait", out var wj) ? Mark(wj, xMarkerHeading) : null;
        FormKey? contraband = null;
        if (j.TryGetProperty("contraband", out var cj) && cj.ValueKind == JsonValueKind.Object
            && placedAll.TryGetValue(cj.GetProperty("source").GetString()!, out var chest))
        {
            contraband = chest.FormKey;
            // persistent, as anything a record names (it was placed as a cell's temporary reference)
            if ((chest.MajorRecordFlagsRaw & 0x400) == 0 && CellOf(cj) is Cell cc && cc.Temporary.Remove(chest))
            {
                chest.MajorRecordFlagsRaw |= 0x400;
                cc.Persistent.Add(chest);
            }
        }
        var fac = (Faction)vf.DeepCopy();
        var pr = new FactionPrisons();
        pr.PrisonDoorMarker.SetTo(prison);
        if (wait is FormKey wk) pr.CompanionWaitMarker.SetTo(wk);
        if (contraband is FormKey ck) { pr.InventoryContraband.SetTo(ck); pr.CargoContraband.SetTo(ck); }
        fac.Prisons = new ExtendedList<FactionPrisons> { pr };                // guard_convert drops CrimeFactionUC's (none)
        mod.Factions.Add(fac);
        Console.WriteLine($"jail: {vf.EditorID} {fkey} overridden with a prison: PrisonMarker {prison} in "
            + $"{j.GetProperty("prison").GetProperty("cell").GetString()}, wait marker {(wait?.ToString() ?? "none")}, "
            + $"contraband chest {(contraband?.ToString() ?? "none")}; no ship landing marker");
    }
}

// Packages Skyrim shares between NPCs (2026-11-12, owner's Riverwood build: AlvorSigridDortheEat20x1 is Alvor's, Sigrid's
// and Dorthe's; the second copy stopped the build on a duplicate EditorID): built once and linked from each NPC, as in
// Skyrim. When the same package comes out different for another NPC (its converted inputs, or its cell for "in cell"),
// that NPC gets its own copy, EditorID + "_" + its Skyrim EditorID.
var builtPackages = new Dictionary<string, (FormKey key, string sig)>();

// exterior (2026-11-15, owner: only Embry, Delphine and Orgnar in game, "not the rest of Riverwood"): an NPC Skyrim
// places outdoors goes into the world's persistent cell at ExtPos (posOf); its package targets resolve against every
// reference this build placed (indoors or out); one with no placed reference keeps the package near its editor location.
var placedActorRef = new Dictionary<string, FormKey>(StringComparer.OrdinalIgnoreCase);   // Skyrim NPC -> our ACHR (vendors' aliases)
var placedActorAt = new Dictionary<string, (Cell cell, P3Float pos)>(StringComparer.OrdinalIgnoreCase);   // and where (vendors' outdoor chests)
void PlaceActor(Cell cell, string cellName, JsonElement ac, Dictionary<string, FormKey> placedBySource,
                Func<JsonElement, P3Float>? posOf = null, bool exterior = false)
{
    var sk = ac.GetProperty("skyrim").GetString()!;
    INpcGetter? faceNpc = null;
    var lookNote = "";
    if (ac.TryGetProperty("face_npc", out var fnj) && fnj.ValueKind == JsonValueKind.Object
        && Environment.GetEnvironmentVariable("ACTOR_LOOK") != "generic")
    {
        var fpath = fnj.GetProperty("path").GetString()!;
        var fkey = new FormKey(ModKey.FromNameAndExtension(Path.GetFileName(fpath)),
                               Convert.ToUInt32(fnj.GetProperty("form_id").GetString(), 16) & 0xFFFFFF);
        var fm = FacePlugin(fpath);
        faceNpc = fm?.Npcs.FirstOrDefault(n => n.FormKey == fkey);
        lookNote = faceNpc != null ? $"its face-test NPC {faceNpc.EditorID} {fkey}, overridden"
            : fm == null ? $"{fpath} not found: generic copy" : $"no NPC {fkey} in {fpath}: generic copy";
    }
    Npc npc;
    if (faceNpc != null)
    {
        // an override: a deep copy with the same FormKey (face, hair, outfit, voice, greetings stay its own). DeepCopy, as
        // the worldspace override below; GetOrAddAsOverride is not reachable from this file's usings (2026-11-08 build)
        npc = (Npc)faceNpc.DeepCopy();
        mod.Npcs.Add(npc);
    }
    else
    {
        var tplKey = new FormKey(sfEsm, Convert.ToUInt32(ac.GetProperty("template_npc").GetString(), 16) & 0xFFFFFF);
        var vnpc = sfActors!.Npcs.FirstOrDefault(n => n.FormKey == tplKey);
        if (vnpc == null) { Console.WriteLine($"actor {sk}: template NPC {tplKey} not in Starfield.esm; not placed"); return; }
        npc = (Npc)vnpc.Duplicate(Id("NPC_:" + sk));
        npc.EditorID = "S2S_" + sk;
        npc.Name = ac.GetProperty("name").GetString();
        lookNote = (lookNote.Length > 0 ? lookNote + "; " : "") + $"copy of {vnpc.EditorID} {tplKey}";
        mod.Npcs.Add(npc);
    }
    npc.VirtualMachineAdapter = null;
    npc.UseTemplateActors &= ~Npc.TemplateActorType.AiPackages;
    // the vanilla NPC face_fit copies is a character-creation preset (ChargenPreset...): its "IsCharGenFacePreset" flag
    // (and "SimpleActor", if set) are cleared so it is a normal AI actor. 2026-11-08: Orgnar copied from one ran no AI
    // procedure at all (GetCurrentAIProcedure -1; a vanilla New Atlantis guard reports 11), not even a vanilla package.
    var oldFlags = npc.Flags;
    npc.Flags &= ~(Npc.Flag.IsCharGenFacePreset | Npc.Flag.SimpleActor);
    var npcNote = $"flags {oldFlags} -> {npc.Flags}; template actors {npc.UseTemplateActors}; default template {(npc.DefaultTemplate.IsNull ? "none" : npc.DefaultTemplate.FormKey.ToString())}";
    npc.Packages.Clear();
    var notes = new List<string>();
    foreach (var pj in ac.GetProperty("packages").EnumerateArray())
    {
        var edid = pj.GetProperty("edid").GetString()!;
        var pkSig = cellName + "|" + pj.GetRawText();
        if (builtPackages.TryGetValue(edid, out var sharedPk))
        {
            if (sharedPk.sig == pkSig)
            {
                npc.Packages.Add(new FormLink<IPackageGetter>(sharedPk.key));
                notes.Add($"{edid} {sharedPk.key}: shared, built for an earlier NPC");
                continue;
            }
            notes.Add($"{edid}: differs from the earlier NPC's (inputs or cell): own copy {edid}_{sk}");
            edid = $"{edid}_{sk}";
        }
        var tkey = new FormKey(sfEsm, Convert.ToUInt32(pj.GetProperty("sf_template_form").GetString(), 16) & 0xFFFFFF);
        if (!vanillaPackage.TryGetValue(tkey, out var vp)) { notes.Add($"{edid}: no vanilla package uses template {tkey}"); continue; }
        var pk = (Package)vp.Duplicate(Id("PACK:" + edid));
        pk.EditorID = edid;
        pk.VirtualMachineAdapter = null;
        pk.OwnerQuest.SetToNull();
        pk.Conditions.Clear();
        var sch = pj.GetProperty("schedule");
        pk.ScheduleMonth = (sbyte)sch.GetProperty("month").GetInt32();
        pk.ScheduleDayOfWeek = (Package.DayOfWeek)sch.GetProperty("day_of_week").GetInt32();
        pk.ScheduleDate = (byte)sch.GetProperty("date").GetInt32();
        pk.ScheduleHour = (sbyte)sch.GetProperty("hour").GetInt32();
        pk.ScheduleMinute = (sbyte)sch.GetProperty("minute").GetInt32();
        pk.ScheduleDurationInMinutes = sch.GetProperty("duration_min").GetInt32();
        pk.PreferredSpeed = (Package.Speed)pj.GetProperty("speed").GetInt32();
        var unplaced = false;
        foreach (var ip in pj.GetProperty("inputs").EnumerateObject())
        {
            var idx = sbyte.Parse(ip.Name);
            var v = ip.Value;
            if (!pk.Data.TryGetValue(idx, out var d)) { notes.Add($"{edid}: input {idx} not in the vanilla package"); continue; }
            switch (v.GetProperty("kind").GetString())
            {
                case "bool" when d is PackageDataBool b: b.Data = v.GetProperty("value").GetBoolean(); break;
                case "float" when d is PackageDataFloat f: f.Data = v.GetProperty("value").GetSingle(); break;
                case "int" when d is PackageDataInt i: i.Data = (uint)v.GetProperty("value").GetInt32(); break;
                case "location" when d is PackageDataLocation l:
                {
                    var old = l.Location.Radius;
                    ALocationTarget target;
                    switch (v.GetProperty("type").GetString())
                    {
                        case "near_reference":
                            var srcRef = v.GetProperty("source").GetString()!;
                            if (actorTargets.TryGetValue(srcRef, out var actorRefKey))
                            {
                                target = new LocationTarget { Link = new FormLink<IPlacedGetter>(actorRefKey) };
                                notes.Add($"{edid}: near the NPC {srcRef} ({actorRefKey}): follows them, as in Skyrim");
                                break;
                            }
                            var ownSky = exterior ? null : cellName.StartsWith("FO4Port_") ? cellName["FO4Port_".Length..] : cellName;
                            var refCell = v.TryGetProperty("cell", out var rcj) && rcj.ValueKind == JsonValueKind.String ? rcj.GetString() : null;
                            if (refCell != null && !string.Equals(refCell, ownSky, StringComparison.OrdinalIgnoreCase)
                                && (!exterior || builtCells.ContainsKey(refCell)))
                            {
                                // in another cell (the inn, the temple): its persistent reference there, else a stand-in in that cell
                                var crossKey = placedAll.TryGetValue(srcRef, out var cpo) && (cpo.MajorRecordFlagsRaw & 0x400) != 0
                                    ? cpo.FormKey : CellMarker(refCell, srcRef, v);
                                target = new LocationTarget { Link = new FormLink<IPlacedGetter>(crossKey) };
                                notes.Add($"{edid}: near {srcRef} in Skyrim's cell {refCell} ({crossKey})");
                                break;
                            }
                            if (exterior && !placedBySource.ContainsKey(srcRef))
                            {
                                notes.Add($"{edid}: {srcRef} not placed by this build (outdoor NPC): near its editor location");
                                target = new LocationFallback { Type = LocationTargetRadius.LocationType.NearEditorLocation };
                                break;
                            }
                            if (!placedBySource.TryGetValue(srcRef, out var refKey))
                                // not placed by us (an editor marker): a Starfield XMarker at its spot, persistent as package targets are
                                placedBySource[srcRef] = refKey = CellMarker(ownSky ?? cellName, srcRef, v);
                            target = new LocationTarget { Link = new FormLink<IPlacedGetter>(refKey) };
                            break;
                        case "near_exterior_reference":
                        {
                            var srcX = v.GetProperty("source").GetString()!;
                            if (actorTargets.TryGetValue(srcX, out var actorExtKey))
                            {
                                target = new LocationTarget { Link = new FormLink<IPlacedGetter>(actorExtKey) };
                                notes.Add($"{edid}: near the NPC {srcX} ({actorExtKey}): follows them, as in Skyrim");
                                break;
                            }
                            if (linkNodes.ContainsKey(srcX) && LinkNode(srcX, notes) is FormKey lnk)
                            {
                                target = new LocationTarget { Link = new FormLink<IPlacedGetter>(lnk) };
                                break;
                            }
                            if (!extMarkerFor.TryGetValue(srcX, out var mk))
                            {
                                var m = new PlacedObject(Id($"EXTMARK:{srcX}"), release)
                                    { Base = new FormLinkNullable<IPlaceableObjectGetter>(xMarker), Rotation = Rot(v.GetProperty("rot")) };
                                m.MajorRecordFlagsRaw |= 0x400;
                                extMarkers.Add((m, v.GetProperty("pos").Clone()));
                                extMarkerFor[srcX] = mk = m.FormKey;
                                sourceMap[srcX] = m.FormKey.ToString();
                            }
                            target = new LocationTarget { Link = new FormLink<IPlacedGetter>(mk) };
                            break;
                        }
                        case "in_cell":
                        {
                            // Skyrim's cell, which make_schedule keeps only when it is in the batch (Severio's evening:
                            // WhiterunBelethorsGeneralGoods, as Skyrim has it); outdoors, a cell this build made
                            var inCell = v.GetProperty("cell").GetString()!;
                            if (exterior && !builtCells.ContainsKey(inCell))
                            {
                                target = new LocationFallback { Type = LocationTargetRadius.LocationType.NearEditorLocation };
                                notes.Add($"{edid}: in {inCell}, not built: near its editor location");
                                break;
                            }
                            var inKey = IdFor("CELL:FO4Port_" + inCell);
                            target = new LocationCell { Link = new FormLink<ICellGetter>(inKey) };
                            notes.Add($"{edid}: in Skyrim's cell {inCell} ({inKey})");
                            break;
                        }
                        case "near_package_start": target = new LocationFallback { Type = LocationTargetRadius.LocationType.NearPackageStart }; break;
                        case "near_editor_location": target = new LocationFallback { Type = LocationTargetRadius.LocationType.NearEditorLocation }; break;
                        case "near_self": target = new LocationFallback { Type = LocationTargetRadius.LocationType.NearSelf }; break;
                        default: notes.Add($"{edid}: location {v.GetProperty("type").GetString()} not handled"); continue;
                    }
                    // Starfield's PLDT radius is a float (xEdit SF1); Mutagen keeps the raw u32
                    var r = v.GetProperty("radius_m").GetSingle();
                    notes.Add($"{edid}: location radius {r} m (the vanilla value's raw bits {old:X8} = {BitConverter.UInt32BitsToSingle(old)} as a float)");
                    l.Location = new LocationTargetRadius { Target = target, Radius = BitConverter.SingleToUInt32Bits(r), CollectionIndex = l.Location.CollectionIndex };
                    break;
                }
                // 2026-12-06: the NPC's own linked reference (Patrol's Path Start, Sit's Sit Target): the ACHR gets
                // Skyrim's links below
                case "linked_ref" when d is PackageDataTarget lt:
                {
                    var lref = new PackageTargetLinkedReference();
                    var lkw = v.TryGetProperty("keyword", out var lkj) && lkj.ValueKind == JsonValueKind.String ? lkj.GetString() : null;
                    if (lkw != null) lref.Keyword.SetTo(LinkKeyword(lkw));
                    lt.Target = lref;
                    notes.Add($"{edid}: input {idx} -> the NPC's linked reference" + (lkw != null ? $" of keyword S2S_{lkw}" : ""));
                    break;
                }
                // a patrol starting at a named marker (make_schedule: Nazeem's, Ysolda's walks): that marker, chained on
                case "chain_ref" when d is PackageDataTarget ct:
                {
                    var csrc = v.GetProperty("source").GetString()!;
                    if (LinkNode(csrc, notes) is not FormKey ck) { notes.Add($"{edid}: input {idx}: no marker for {csrc}; vanilla kept"); break; }
                    var cr = new PackageTargetSpecificReference();
                    cr.Reference.SetTo(ck);
                    ct.Target = cr;
                    notes.Add($"{edid}: input {idx} -> the patrol marker {ck} (Skyrim {csrc}) and its chain");
                    break;
                }
                // make_schedule --sit-at (2026-11-16): a Sit package's furniture, a Skyrim reference this build places
                // (interior: placedBySource; outdoors: the EXTFURN reference placed further on, same FormKey via IdFor)
                case "ref" when d is PackageDataTarget pt:
                {
                    var srcF = v.GetProperty("source").GetString()!;
                    var placedKey = placedBySource.TryGetValue(srcF, out var inKey) ? inKey : PlacedFurnitureKey(srcF);
                    if (placedKey is not FormKey fk)
                    {
                        // 2026-11-30: never a Sit / UseIdleMarker package on its vanilla target (Whiterun's stall keepers
                        // walked to a chair in Neon): no furniture placed for it, no package
                        notes.Add($"{edid}: input {idx}: Skyrim {srcF} is not placed as furniture in this build; package left out");
                        unplaced = true;
                        break;
                    }
                    if (pt.Target is PackageTargetSpecificReference sr) sr.Reference.SetTo(fk);
                    else
                    {
                        var nr = new PackageTargetSpecificReference();
                        nr.Reference.SetTo(fk);
                        pt.Target = nr;
                    }
                    notes.Add($"{edid}: input {idx} -> furniture {fk} (Skyrim {srcF})");
                    break;
                }
                default: notes.Add($"{edid}: input {idx} is {d.GetType().Name}, not {v.GetProperty("kind").GetString()}; vanilla kept"); break;
            }
        }
        if (unplaced) continue;
        mod.Packages.Add(pk);
        npc.Packages.Add(new FormLink<IPackageGetter>(pk.FormKey));
        builtPackages.TryAdd(pj.GetProperty("edid").GetString()!, (pk.FormKey, pkSig));
        // PSDT month as written: Starfield's 0 = any month (make_schedule.sf_schedule); vanilla's for comparison
        notes.Add($"{edid} {pk.FormKey} (copy of vanilla {vp.EditorID} {vp.FormKey}); schedule month {pk.ScheduleMonth} "
            + $"(vanilla {vp.ScheduleMonth}) hour {pk.ScheduleHour} for {pk.ScheduleDurationInMinutes} min");
        sourceMap["PACK:" + edid] = pk.FormKey.ToString();
    }
    // A/B (2026-11-08: Orgnar's package never ran: GetIsCurrentPackage 0, GetCurrentAIProcedure -1): after ours, the
    // vanilla package ours was copied from, unchanged. If the NPC then runs that one, the NPC is fine and our edits make
    // ours invalid; if it runs neither, the NPC copy itself does not run packages. ACTOR_AB=0 leaves it out.
    if (Environment.GetEnvironmentVariable("ACTOR_AB") != "0")
        foreach (var pj in ac.GetProperty("packages").EnumerateArray())
        {
            // packages make_schedule adds (--sit-at: "skyrim" null) get no vanilla fallback: a vanilla Sit package names
            // some vanilla furniture elsewhere
            if (pj.TryGetProperty("skyrim", out var skj) && skj.ValueKind == JsonValueKind.Null) continue;
            // nor a Sit / UseIdleMarker package (2026-11-30): its vanilla copy names a vanilla reference elsewhere
            // (Carlotta, Fralia, Anoriath, Jenassa: FC_Neon_AyumiKomikoDefaultPackage, a chair in Neon)
            var sft = pj.TryGetProperty("sf_template", out var sftj) ? sftj.GetString() : null;
            if (sft == "Sit" || sft == "UseIdleMarker") continue;
            var tkey = new FormKey(sfEsm, Convert.ToUInt32(pj.GetProperty("sf_template_form").GetString(), 16) & 0xFFFFFF);
            if (vanillaPackage.TryGetValue(tkey, out var vp0) && !npc.Packages.Any(l => l.FormKey == vp0.FormKey))
            {
                npc.Packages.Add(new FormLink<IPackageGetter>(vp0.FormKey));
                notes.Add($"A/B: vanilla {vp0.EditorID} {vp0.FormKey} added unchanged after ours (console: getiscurrentpackage 00{vp0.FormKey.ID:X6})");
            }
        }
    var achr = new PlacedNpc(Id($"ACHR:{cellName}:{sk}"), release)
        { Base = new FormLinkNullable<INpcGetter>(npc.FormKey), Position = (posOf ?? new Func<JsonElement, P3Float>(Pos))(ac.GetProperty("pos")), Rotation = Rot(ac.GetProperty("rot")) };
    achr.MajorRecordFlagsRaw |= 0x400;
    cell.Persistent.Add(achr);
    placedActorRef[sk] = achr.FormKey;
    placedActorAt[sk] = (cell, achr.Position);
    sourceMap[ac.GetProperty("source").GetString()!] = achr.FormKey.ToString();
    // its Skyrim links (2026-12-06), and Skyrim's other copies of it in the same cell, each with its own (a guard
    // placed once per post: Dragonsreach's six)
    void LinkActor(PlacedNpc who, JsonElement row)
    {
        if (!row.TryGetProperty("links", out var lj) || lj.ValueKind != JsonValueKind.Array) return;
        foreach (var l in lj.EnumerateArray())
            if (LinkNode(l.GetProperty("target").GetString()!, notes) is FormKey lk)
                AddLink(who.LinkedReferences, lk, l.TryGetProperty("keyword", out var kj) && kj.ValueKind == JsonValueKind.String ? kj.GetString() : null);
    }
    LinkActor(achr, ac);
    int copies = 0;
    if (ac.TryGetProperty("more", out var morej) && morej.ValueKind == JsonValueKind.Array)
        foreach (var mo in morej.EnumerateArray())
        {
            var msrc = mo.GetProperty("source").GetString()!;
            // 2026-12-06 (owner: "in skyrim they all already are usually at their spots"): a copy starts at its own
            // post (make_schedule: "cell" / "pos"), which may be in another cell than the first (Dragonsreach's posts:
            // the hall and the Jarl's quarters)
            var mcell = mo.TryGetProperty("cell", out var mcj) && mcj.ValueKind == JsonValueKind.String ? mcj.GetString()! : null;
            var here = mcell == null || mcell == ac.GetProperty("cell").GetString();
            var copy = new PlacedNpc(Id($"ACHR:{cellName}:{sk}:{msrc}"), release)
            {
                Base = new FormLinkNullable<INpcGetter>(npc.FormKey), Rotation = Rot(mo.GetProperty("rot")),
            };
            copy.MajorRecordFlagsRaw |= 0x400;
            if (here)
            {
                copy.Position = (posOf ?? new Func<JsonElement, P3Float>(Pos))(mo.GetProperty("pos"));
                cell.Persistent.Add(copy);
            }
            else if (mcell == "exterior") pendingExtActors.Add((copy, mo.GetProperty("pos").Clone()));
            else
            {
                copy.Position = Pos(mo.GetProperty("pos"));
                if (builtCells.TryGetValue(mcell!, out var mbuilt)) mbuilt.Persistent.Add(copy);
                else
                {
                    if (!pendingActors.TryGetValue(mcell!, out var plist)) pendingActors[mcell!] = plist = new List<PlacedNpc>();
                    plist.Add(copy);
                }
                notes.Add($"its copy {msrc} starts at its post in {mcell}");
            }
            LinkActor(copy, mo);
            sourceMap[msrc] = copy.FormKey.ToString();
            copies++;
        }
    if (copies > 0) notes.Add($"{copies} more of it placed (Skyrim's other copies in this cell)");
    if (achr.LinkedReferences.Count > 0) notes.Add($"linked to {string.Join(", ", achr.LinkedReferences.Select(l => l.Reference.FormKey.ToString()))}");
    sourceMap["NPC_:" + sk] = npc.FormKey.ToString();
    Console.WriteLine($"actor {sk}: NPC {npc.FormKey} ({lookNote}), {npc.Packages.Count} packages, placed {achr.FormKey} in {cellName}");
    Console.WriteLine("  " + npcNote);
    foreach (var n in notes) Console.WriteLine("  " + n);
}

// ---- furniture (2026-11-08, owner: NPC packages run but "without markers and anims its harder to tell"; docs/npc/furniture.md)
// FURNITURE = scripts/interior/make_furniture.py's furniture.json: per Skyrim FURN / IDLM base a vanilla Starfield furniture
// to copy (its keywords pick the animation: AnimFurnChair, AnimFurnBed, AnimFurnRailLeanHands, AnimFurnStanding_Sweep ...),
// our converted model (or the template's invisible one) and the markers (SNAM: offset m, rotation degrees as Mutagen
// exposes it, entry / exit sides; FNPR one per marker as the template's; MNAM interaction points 0..n-1). Its references
// replace the cell.json static of the same Skyrim reference.
var furnPath = Environment.GetEnvironmentVariable("FURNITURE");
JsonElement? furnRoot = furnPath == null ? null : JsonDocument.Parse(File.ReadAllText(furnPath)).RootElement.Clone();
var furnRefs = new HashSet<string>();
if (furnRoot is JsonElement fr0)
    foreach (var r in fr0.GetProperty("refs").EnumerateArray()) furnRefs.Add(r.GetProperty("formkey").GetString()!);
var furnBases = new Dictionary<string, FormKey?>();
var furnNotes = new SortedSet<string>();
// ---- furniture ownership (2026-11-30, owner: Irileth sat on Balgruuf's throne) ----------------------------------------
// make_furniture.py's "owner" per reference (Skyrim's XOWN): an NPC we place -> that NPC's record (its face-test NPC, or
// the copy PlaceActor makes); a faction -> a faction of ours, S2S_<Skyrim EditorID>, which the NPCs who are in it in
// Skyrim join (after placement, below). Skyrim's throne belongs to JobJarlFaction (Balgruuf), most beds to a person or
// a household faction. Unplaced owners (Lydia, quest people): the reference stays unowned.
var npcRecordFor = new Dictionary<string, FormKey>(StringComparer.OrdinalIgnoreCase);
if (actorsRoot is JsonElement actorsForOwners)
    foreach (var a in actorsForOwners.GetProperty("actors").EnumerateArray())
    {
        var ask = a.GetProperty("skyrim").GetString()!;
        npcRecordFor[ask] = a.TryGetProperty("face_npc", out var af) && af.ValueKind == JsonValueKind.Object
                             && Environment.GetEnvironmentVariable("ACTOR_LOOK") != "generic"
            ? new FormKey(ModKey.FromNameAndExtension(Path.GetFileName(af.GetProperty("path").GetString()!)),
                          Convert.ToUInt32(af.GetProperty("form_id").GetString(), 16) & 0xFFFFFF)
            : IdFor("NPC_:" + ask);
    }
var ownerFactions = new Dictionary<string, Faction>(StringComparer.OrdinalIgnoreCase);
int ownedByNpc = 0, ownedByFaction = 0, ownerNotPlaced = 0;
Faction FactionFor(string edid)
{
    if (!ownerFactions.TryGetValue(edid, out var fc))
    {
        fc = new Faction(Id("FACT:" + edid), release) { EditorID = "S2S_" + edid };
        mod.Factions.Add(fc);
        ownerFactions[edid] = fc;
    }
    return fc;
}
void SetOwner(PlacedObject o, JsonElement r)
{
    if (!r.TryGetProperty("owner", out var ow) || ow.ValueKind != JsonValueKind.Object) return;
    var oedid = ow.GetProperty("edid").GetString()!;
    if (ow.GetProperty("type").GetString() == "NPC_")
    {
        if (!npcRecordFor.TryGetValue(oedid, out var nk)) { ownerNotPlaced++; return; }
        o.Ownership = new Ownership { Owner = new FormLink<IOwnerGetter>(nk) };
        ownedByNpc++;
    }
    else
    {
        o.Ownership = new Ownership { Owner = new FormLink<IOwnerGetter>(FactionFor(oedid).FormKey) };
        if (ow.TryGetProperty("rank", out var rk) && rk.ValueKind == JsonValueKind.Number) o.FactionRank = rk.GetInt32();
        ownedByFaction++;
    }
}
// ---- vendors (2026-12-04, owner: "Test one vendor first"; docs/npc/vendors.md) -----------------------------------------
// VENDORS: a JSON {"vendors": [{npc, faction, chest, hours, container_template, player_line, response_lines}]} (npc and
// faction: Skyrim EditorIDs; chest: the Skyrim merchant chest reference as the cell exports name it). Each vendor gets
// what Starfield's own vendors have (read from Starfield.esm, AkilaCity_Aggie_TL01_Vendor and its faction):
// - the vendor faction: our S2S_<Skyrim faction> (the NPC joins it as any faction of ours, below), vendor flag, VENC the
//   stock container, open hours as given, trading everything (no VEND list, "buys / sells everything not in the list");
// - the stock container: a copy of a vanilla vendor's (its invisible marker model, its leveled list), persistent, in
//   place of the Skyrim chest's static;
// - a scene in the quest S2S_Vendors, as Starfield's vendor scenes are: flags 0x2814, condition GetIsAliasRef the vendor,
//   action 1 the player's line (alias -2), action 2 the NPC's answer, whose INFOs carry the vanilla VendorInfoScript (on
//   the line's end it opens the barter menu with the dialogue target; no Papyrus of ours).
// Voice (2026-12-04, owner: "he doesn't actually say 'take a look'"): an answer line {text, skyrim_info} with
// VENDOR_VOICE (skyrim_voice.py --info's --out folder) gets its converted Skyrim audio: <VENDOR_VOICE>\lines\
// <skyrim_voice_type>\<skyrim_info>_1.wem (+ .ffxanim) copied to <out>\sound\voice\<our plugin>\<the NPC's
// Starfield voice type>\<id>.wem, the id (our INFO's FormID without its plugin byte, as npc_voice.py does) in the
// response's TRDA. deploy_starfield.py packs sound\ into "<plugin> - Voices_en.ba2", uncompressed, as the DLCs' are.
var vendorsPath = Environment.GetEnvironmentVariable("VENDORS");
JsonElement? vendorsRoot = vendorsPath == null ? null : JsonDocument.Parse(File.ReadAllText(vendorsPath)).RootElement.Clone();
// All vendors (2026-12-04, owner: "Can we add all of that for all vendors in riverwood and whiterun, we'll need to adjust
// for open and close hours as well"): scripts/npc/vendors.py writes each vendor with its shops, "factions": [{faction,
// chest, chest_edid, hours}] (Adrianne trades for two factions with one chest; Lucan and Camilla share one faction and
// chest), and "hours" (the shops' merged hours: the trade scene's time condition). A vendor without "factions" (the
// one-vendor test's file) is one shop from its own faction / chest / hours. One container per chest, whoever comes first.
IEnumerable<(string faction, string chest, string chestEdid, JsonElement hours)> Shops(JsonElement v)
{
    if (v.TryGetProperty("factions", out var fl))
        foreach (var f in fl.EnumerateArray())
            yield return (f.GetProperty("faction").GetString()!, f.GetProperty("chest").GetString()!,
                          f.TryGetProperty("chest_edid", out var ce) ? ce.GetString() ?? "" : "", f.GetProperty("hours"));
    else
        yield return (v.GetProperty("faction").GetString()!, v.GetProperty("chest").GetString()!, "", v.GetProperty("hours"));
}
var vendorChests = new Dictionary<string, JsonElement>();   // Skyrim chest reference -> the first vendor trading from it
var vendorChestRefs = new Dictionary<string, FormKey>();    // Skyrim chest reference -> our container reference
if (vendorsRoot is JsonElement vr0)
    foreach (var v in vr0.GetProperty("vendors").EnumerateArray())
        foreach (var shop in Shops(v)) vendorChests.TryAdd(shop.chest, v.Clone());
FormKey VendorContainer(string chest, JsonElement v)
{
    var npc = v.GetProperty("npc").GetString()!;
    var chestEdid = Shops(v).First(x => x.chest == chest).chestEdid;
    var tk = new FormKey(sfEsm, Convert.ToUInt32(v.GetProperty("container_template").GetString(), 16) & 0xFFFFFF);
    if (!SfCache().TryResolve<IContainerGetter>(tk, out var tpl))
        throw new InvalidOperationException($"VENDORS: container_template {tk} is not a CONT in Starfield.esm");
    var c = (Container)tpl.Duplicate(Id("CONT:vendor:" + chest));
    c.EditorID = "S2S_VendorChest_" + (chestEdid != "" ? chestEdid : npc);
    c.VirtualMachineAdapter = null;
    StockContainer(c, chest);   // Skyrim's stock, when items.json has it
    mod.Containers.Add(c);
    Console.WriteLine($"vendors: {npc}'s stock container {c.EditorID} {c.FormKey}, a copy of {tpl.EditorID} ({c.Items?.Count ?? 0} entries)");
    return c.FormKey;
}
Furniture.EntryParameterType Sides(JsonElement arr)
{
    Furniture.EntryParameterType t = 0;
    foreach (var e in arr.EnumerateArray())
        t |= e.GetString() switch
        {
            "Front" => Furniture.EntryParameterType.Front, "Rear" => Furniture.EntryParameterType.Behind,
            "Right" => Furniture.EntryParameterType.Right, "Left" => Furniture.EntryParameterType.Left,
            _ => Furniture.EntryParameterType.Other,
        };
    return t;
}
FormKey? FurnitureBase(string key)
{
    if (furnBases.TryGetValue(key, out var have)) return have;
    var b = furnRoot!.Value.GetProperty("bases").GetProperty(key);
    var bedid = b.GetProperty("edid").GetString()!;
    var tk = new FormKey(sfEsm, Convert.ToUInt32(b.GetProperty("template").GetString(), 16) & 0xFFFFFF);
    if (!SfCache().TryResolve<IFurnitureGetter>(tk, out var tpl))
    {
        furnNotes.Add($"{bedid}: template {tk} is not a FURN in Starfield.esm; left out");
        return furnBases[key] = null;
    }
    var f = (Furniture)tpl.Duplicate(Id("FURN:" + key));
    // 2026-11-21 (owner: an electrical buzz in the interiors): Starfield's workbenches (the industrial / chem benches our
    // enchanting / alchemy tables copy, the welder, the impact wrench) hum through their looping sound (ALSH); Skyrim's
    // furniture makes none of its own (its work sounds come from the animations, sound_swap)
    if (f.LoopingSound != null) { f.LoopingSound = null; soundsCleared.Add($"furniture {tpl.EditorID}"); }
    f.EditorID = "S2S_Furn_" + bedid;
    f.VirtualMachineAdapter = null;
    var modelNote = "template's model";
    // FURNITURE_MODEL=vanilla (A/B): keep the vanilla template's own model, to tell a problem with our converted NIF
    // (collision layer, no marker nodes) from one with the record (owner 2026-11-08: chairs / benches could not be used)
    if (b.GetProperty("model").ValueKind == JsonValueKind.String && Environment.GetEnvironmentVariable("FURNITURE_MODEL") != "vanilla")
    {
        var src = "meshes\\" + b.GetProperty("model").GetString()!.TrimStart('\\');
        if (itemBySource.TryGetValue(src, out var it))
        {
            // model_turned (make_furniture.py, 2026-11-30): a bed's model turned to run along x as Starfield's beds do
            // (written next to ours in the staging, packed with it); its references are turned back (FurnRot)
            var mfile = b.TryGetProperty("model_turned", out var mt) && mt.ValueKind == JsonValueKind.String
                ? mt.GetString()! : it.model;
            f.Model = new Model { File = mfile };
            modelNote = mfile;
            // the marker-only templates (NPCInvChairSit_Free, NPCInvBenchSit) carry the record flag Is Marker (0x800000), and
            // the game does not draw markers: owner 2026-11-08, the benches were missing. Bounds as our statics (none) instead
            // of the invisible marker's.
            f.MajorRecordFlagsRaw &= ~0x800000;
            // our model's bounds (make_furniture.py from the converted NIF): with none (2026-11-13, owner) the Sit /
            // Sleep prompt only came up when looking at the furniture's very centre
            f.ObjectBounds = b.TryGetProperty("bounds", out var fbb) && fbb.ValueKind == JsonValueKind.Array
                ? new ObjectBounds
                {
                    First = new P3Float(fbb[0][0].GetSingle(), fbb[0][1].GetSingle(), fbb[0][2].GetSingle()),
                    Second = new P3Float(fbb[1][0].GetSingle(), fbb[1][1].GetSingle(), fbb[1][2].GetSingle()),
                }
                : new ObjectBounds();
        }
        else modelNote = $"template's model ({src} not converted)";
    }
    var ms = b.GetProperty("markers");
    var nMk = ms.GetArrayLength();
    if (nMk > 0)
    {
        var t0 = tpl.MarkerParameters?.FirstOrDefault();
        var e0 = tpl.MarkerEntryPoints?.FirstOrDefault();
        var allSides = t0?.EntryTypes ?? (Furniture.EntryParameterType)0x1F;
        f.MarkerParameters = new ExtendedList<FurnitureMarkerParameters>();
        f.MarkerEntryPoints.Clear();
        foreach (var m in ms.EnumerateArray())
        {
            var o = m.GetProperty("offset_m");
            var sides = Sides(m.GetProperty("entry"));
            if (sides == 0) sides = allSides;
            var mp = new FurnitureMarkerParameters
            {
                Offset = new P3Float(o[0].GetSingle(), o[1].GetSingle(), o[2].GetSingle()),
                RotationZ = m.GetProperty("rot_deg").GetSingle(),
                EntryTypes = sides, ExitTypes = sides,
            };
            if (t0 != null) mp.Keyword.SetTo(t0.Keyword.FormKeyNullable);
            f.MarkerParameters.Add(mp);
            if (e0 != null)
                f.MarkerEntryPoints.Add(new FurnitureMarkerEntryPoints
                    { Type = e0.Type, EntryPoints = (Furniture.EntryPointType)((int)sides & 0x0F) });
        }
        // MNAM: interaction points 0..n-1 (low 20 bits), the template's flags kept. Set through reflection: the flags enum's
        // type name is not used anywhere else here
        var pi = typeof(Furniture).GetProperty("MarkerFlags")!;
        var et = Nullable.GetUnderlyingType(pi.PropertyType) ?? pi.PropertyType;
        // as Int64: an int-backed enum with bit 31 (Is Sleep Furniture, beds) is negative; ToUInt64 would throw
        var old = pi.GetValue(f) is object ov ? Convert.ToInt64(ov) : 0L;
        pi.SetValue(f, Enum.ToObject(et, (old & ~0xFFFFFL) | ((1L << Math.Min(nMk, 20)) - 1)));
    }
    // sandbox_usable (make_furniture.py, 2026-11-16): clear FNAM bit 1 "Ignored By Sandbox" a template may carry
    // (NPCRepairImpactWrench_Standing, the grindstone's: NPCs never picked it). Through reflection: the property holding
    // FNAM is looked up by name, and reported if Mutagen has none
    if (b.TryGetProperty("sandbox_usable", out var sbu) && sbu.ValueKind == JsonValueKind.True)
    {
        var fp = typeof(Furniture).GetProperty("Flags");
        if (fp == null) furnNotes.Add($"{f.EditorID}: no Flags property (FNAM); Ignored By Sandbox left as the template's");
        else
        {
            var ft = Nullable.GetUnderlyingType(fp.PropertyType) ?? fp.PropertyType;
            var fv = fp.GetValue(f) is object fo ? Convert.ToInt64(fo) : 0L;
            if ((fv & 2) != 0)
            {
                fp.SetValue(f, Enum.ToObject(ft, fv & ~2L));
                modelNote += ", Ignored By Sandbox cleared";
            }
        }
        // 2026-11-17 (owner: the grindstone still never used): its template's MNAM also has bit 23, "Enter With Weapon
        // Drawn" (furniture_survey's names; the impact-wrench template has the actor hold a tool). Skyrim's grindstone needs
        // no weapon: cleared like FNAM's flag
        var mp = typeof(Furniture).GetProperty("MarkerFlags");
        if (mp != null)
        {
            var mt = Nullable.GetUnderlyingType(mp.PropertyType) ?? mp.PropertyType;
            var mv = mp.GetValue(f) is object mo ? Convert.ToInt64(mo) : 0L;
            if ((mv & 0x00800000L) != 0)
            {
                mp.SetValue(f, Enum.ToObject(mt, mv & ~0x00800000L));
                modelNote += ", Enter With Weapon Drawn cleared";
            }
        }
    }
    // shift_m (make_furniture.py --shift): every marker moved in the furniture's frame (furniture_standoff.py measures it)
    if (b.TryGetProperty("shift_m", out var sh) && f.MarkerParameters != null)
        foreach (var smp in f.MarkerParameters)
            smp.Offset = new P3Float(smp.Offset.X + sh[0].GetSingle(), smp.Offset.Y + sh[1].GetSingle(), smp.Offset.Z + sh[2].GetSingle());
    // anim_keyword (make_furniture.py --anim-plugin, 2026-11-13): a keyword from S2SStances.esm whose HumanRace entries put
    // a folder of converted Skyrim clips first for this furniture (docs/npc/furniture.md "Animations")
    if (b.TryGetProperty("anim_keyword", out var akw) && akw.ValueKind == JsonValueKind.String)
    {
        f.Keywords ??= new ExtendedList<IFormLinkGetter<IKeywordGetter>>();
        var akk = FormKey.Factory(akw.GetString()!);
        f.Keywords.Add(akk.ToLink<IKeywordGetter>());
        // a master of FO4Port.esm now: the write sorts masters against the load order given (owner 2026-11-13:
        // MissingModException S2SStances.esm without this)
        if (!animMasters.Contains(akk.ModKey)) animMasters.Add(akk.ModKey);
        modelNote += $", Skyrim animations ({b.GetProperty("anim_set").GetString()} {akw.GetString()})";
    }
    // extra_keywords (make_furniture.py, 2026-11-16): Starfield.esm keywords by EditorID added to the copy, e.g.
    // FurnitureSpecial, which Starfield's bartender furniture carries and Skyrim's crafting stations carry for the
    // sandbox's "Allow Special Furniture" (owner, in game: Alvor and Hilde never chose the forge / tanning racks)
    if (b.TryGetProperty("extra_keywords", out var xk) && xk.ValueKind == JsonValueKind.Array)
        foreach (var xe in xk.EnumerateArray())
        {
            var xedid = xe.GetString()!;
            if (!SfCache().TryResolve<IKeywordGetter>(xedid, out var xkw))
                throw new InvalidOperationException($"extra_keywords: no KYWD {xedid} in Starfield.esm");
            f.Keywords ??= new ExtendedList<IFormLinkGetter<IKeywordGetter>>();
            if (!f.Keywords.Any(k => k.FormKey == xkw.FormKey)) f.Keywords.Add(xkw.FormKey.ToLink<IKeywordGetter>());
            modelNote += $", +{xedid}";
        }
    mod.Furniture.Add(f);
    if (furnBases.Count < 40)
        furnNotes.Add($"{f.EditorID} {f.FormKey}: copy of {tpl.EditorID} ({b.GetProperty("kind").GetString()}), {modelNote}, " +
                      (nMk > 0 ? $"{nMk} markers from Skyrim" : "the template's markers"));
    return furnBases[key] = f.FormKey;
}

// ---- placed items (2026-11-21, owner: Riverwood's wine, bread, cabbages and potions as real items; docs/interior/items.md
// "Placed items"). ITEMS = scripts/interior/make_items.py's items.json: per Skyrim ALCH / INGR base a vanilla Starfield ALCH
// (the donor: same kind, closest size) to copy with the Skyrim name, our model (<model>_item.nif: the donor's dynamic body
// on it) and our bounds; its references replace the cell.json static of the same Skyrim reference, shifted by
// origin_offset_m (our geometry was moved onto the donor's body). A base whose donor is missing leaves its refs static.
var itemsPath = Environment.GetEnvironmentVariable("ITEMS");
JsonElement? itemsRoot = itemsPath == null ? null : JsonDocument.Parse(File.ReadAllText(itemsPath)).RootElement.Clone();
var itemRefs = new Dictionary<string, JsonElement>();
if (itemsRoot is JsonElement ir0)
    foreach (var r in ir0.GetProperty("refs").EnumerateArray()) itemRefs[r.GetProperty("formkey").GetString()!] = r.Clone();
var itemBases = new Dictionary<string, (FormKey key, P3Float offset)?>();
var itemNotes = new SortedSet<string>();
(FormKey key, P3Float offset)? ItemBase(string key)
{
    if (itemBases.TryGetValue(key, out var have)) return have;
    var b = itemsRoot!.Value.GetProperty("bases").GetProperty(key);
    var bedid = b.GetProperty("edid").GetString()!;
    var tk = new FormKey(sfEsm, Convert.ToUInt32(b.GetProperty("donor").GetString(), 16) & 0xFFFFFF);
    var name = b.GetProperty("name").GetString()!;
    var bb = b.GetProperty("bounds");
    var bounds = new ObjectBounds
    {
        First = new P3Float(bb[0][0].GetSingle(), bb[0][1].GetSingle(), bb[0][2].GetSingle()),
        Second = new P3Float(bb[1][0].GetSingle(), bb[1][1].GetSingle(), bb[1][2].GetSingle()),
    };
    var model = new Model { File = b.GetProperty("model").GetString()! };
    // Skyrim's price and weight (2026-12-04, owner: "Yes, Skyrim prices"; docs/npc/vendors.md "Prices"): Skyrim's gold
    // counts 1:1 as credits; an items.json from before make_items.py wrote them keeps the donor's.
    int? skValue = b.TryGetProperty("skyrim_value", out var svj) ? svj.GetInt32() : null;
    float? skWeight = b.TryGetProperty("skyrim_weight", out var swj) ? swj.GetSingle() : null;
    FormKey made;
    string tplEdid;
    // record (make_items.py): ALCH for food / drink / potions, MISC for clutter (2026-11-21, owner: "lets do clutter next")
    if (b.TryGetProperty("record", out var recj) && recj.GetString() == "MISC")
    {
        if (!SfCache().TryResolve<IMiscItemGetter>(tk, out var mtpl))
        {
            itemNotes.Add($"{bedid}: donor {tk} is not a MISC in Starfield.esm; left static");
            return itemBases[key] = null;
        }
        var misc = (MiscItem)mtpl.Duplicate(Id("MISC:" + key));
        misc.EditorID = "S2S_Item_" + bedid;
        misc.Name = name;
        misc.ShortName = null;                       // the donor's NNAM (inventory short name) would show instead
        misc.FeaturedItemMessage.SetToNull();        // no donor pickup message
        misc.Model = model;
        misc.ObjectBounds = bounds;
        if (skValue is int mv) misc.Value = Math.Max(0, mv);
        if (skWeight is float mw) misc.Weight = mw;
        mod.MiscItems.Add(misc);
        made = misc.FormKey;
        tplEdid = mtpl.EditorID ?? tk.ToString();
    }
    else
    {
        if (!SfCache().TryResolve<IIngestibleGetter>(tk, out var tpl))
        {
            itemNotes.Add($"{bedid}: donor {tk} is not an ALCH in Starfield.esm; left static");
            return itemBases[key] = null;
        }
        var ing = (Ingestible)tpl.Duplicate(Id("ALCH:" + key));
        ing.EditorID = "S2S_Item_" + bedid;
        ing.Name = name;
        // the donor's DESC is a string id into Starfield.esm's tables; ours is not localized (item_test, 2026-11-21: "Oõ▮")
        ing.Description = "";
        ing.Model = model;
        ing.ObjectBounds = bounds;
        if (skValue is int iv) ing.Value = (uint)Math.Max(0, iv);
        if (skWeight is float iw) ing.Weight = iw;
        mod.Ingestibles.Add(ing);
        made = ing.FormKey;
        tplEdid = tpl.EditorID ?? tk.ToString();
    }
    var o = b.GetProperty("origin_offset_m");
    if (itemBases.Count < 120)
        itemNotes.Add($"S2S_Item_{bedid} {made}: copy of {tplEdid} ({b.GetProperty("kind").GetString()}), \"{name}\"" +
                      (skValue is int nv ? $", {nv} credits, {skWeight:0.##} kg" : ""));
    return itemBases[key] = (made, new P3Float(o[0].GetSingle(), o[1].GetSingle(), o[2].GetSingle()));
}

// ---- vendors' stock (2026-12-04, owner: "Yes, stock next"; docs/npc/vendors.md "Stock") ---------------------------------
// items.json "stock" (make_items.py, from vendor_stock.py): a merchant chest's CNTO and the Skyrim leveled lists under
// it, rebuilt as Starfield LVLI (S2S_<EditorID>; chance none in percent and flags 0x1 / 0x2 / 0x4, which mean the same in
// both games; each entry's level and count) whose entries are our items (ItemBase), the lists under them, or Starfield's
// Credits (00000F) for Skyrim's gold. An entry whose item was not made (weapons, armour, ammunition: a step of their
// own) is left out, and a list left empty with it. The vendor's container gets the chest's entries in place of its
// template's list.
var stockLists = new Dictionary<string, FormKey?>();
var stockLeftOut = new SortedDictionary<string, SortedSet<string>>();
var credits = new FormKey(sfEsm, 0x00000F);
FormKey? StockRef(string key)
{
    var st = itemsRoot!.Value.GetProperty("stock");
    if (st.GetProperty("lists").TryGetProperty(key, out var lj)) return StockList(key, lj);
    if (!st.GetProperty("leaves").TryGetProperty(key, out var leaf)) return null;
    var edid = leaf.GetProperty("edid").GetString()!;
    if (edid.StartsWith("Gold0", StringComparison.OrdinalIgnoreCase)) return credits;
    if (itemsRoot.Value.GetProperty("bases").TryGetProperty(key, out _) && ItemBase(key) is { } ib) return ib.key;
    var t = leaf.GetProperty("type").GetString()!;
    if (!stockLeftOut.TryGetValue(t, out var set)) stockLeftOut[t] = set = new SortedSet<string>();
    set.Add(edid);
    return null;
}
FormKey? StockList(string key, JsonElement lj)
{
    if (stockLists.TryGetValue(key, out var have)) return have;
    stockLists[key] = null;                                     // a list inside itself: that entry left out
    var entries = new List<LeveledItemEntry>();
    foreach (var e in lj.GetProperty("entries").EnumerateArray())
        if (StockRef(e.GetProperty("ref").GetString()!) is FormKey fk)
            entries.Add(new LeveledItemEntry
            {
                Level = (short)e.GetProperty("level").GetInt32(), Count = (short)e.GetProperty("count").GetInt32(),
                Reference = new FormLink<IItemGetter>(fk),
            });
    if (entries.Count == 0) return null;
    var l = new LeveledItem(Id("LVLI:" + key), release)
    {
        EditorID = "S2S_" + lj.GetProperty("edid").GetString(),
        ChanceNone = lj.GetProperty("chance_none").GetInt32(),
        Flags = (LeveledItem.Flag)(lj.GetProperty("flags").GetInt32() & 0x7),
        Entries = new ExtendedList<LeveledItemEntry>(),
    };
    l.Entries.AddRange(entries);
    mod.LeveledItems.Add(l);
    return stockLists[key] = l.FormKey;
}
void StockContainer(Container c, string chestKey)
{
    if (itemsRoot is not JsonElement ir || !ir.TryGetProperty("stock", out var st)
        || !st.GetProperty("chests").TryGetProperty(chestKey, out var cj)) return;
    c.Items = new ExtendedList<ContainerEntry>();
    int lists0 = mod.LeveledItems.Count, items0 = itemBases.Count;
    foreach (var e in cj.GetProperty("entries").EnumerateArray())
        if (StockRef(e.GetProperty("ref").GetString()!) is FormKey fk)
            c.Items.Add(new ContainerEntry { Item = new ContainerItem { Item = new FormLink<IItemGetter>(fk), Count = e.GetProperty("count").GetInt32() } });
    Console.WriteLine($"vendors: {c.EditorID} stocked as Skyrim's {cj.GetProperty("edid").GetString()}: {c.Items.Count} of " +
                      $"{cj.GetProperty("entries").GetArrayLength()} entries, {mod.LeveledItems.Count - lists0} lists, " +
                      $"{itemBases.Count - items0} more items; left out: " +
                      (stockLeftOut.Count == 0 ? "nothing" : string.Join(", ", stockLeftOut.Select(kv => $"{kv.Key} {kv.Value.Count}"))));
}

// ---- containers (2026-12-06, owner: "still need to get containers acting as such"; docs/interior/containers.md) -----
// CONTAINERS = make_skyrim_interior.py batch's containers.json (scripts/interior/containers.py): every Skyrim CONT
// reference the batch converts is placed as a Starfield CONT of our converted model, so the player can open it, in place
// of the plain static it used to be (same reference FormID, same place). Per Skyrim CONT base one CONT, a copy of
// CONTAINER_TEMPLATE (default REOverlayContainerHuman 226AF5: no animation graph, no components; NTRM
// nativeTerminalContainer - every openable vanilla CONT has it, the display cases a display terminal - and keyword
// IsChestForStatTracking, as 311 of Starfield's 707 CONT): the Skyrim name, our model, Skyrim's bounds (/70 to metres),
// its DATA flags (respawns, show owner: the same bits in both games), no forced location, Skyrim's contents rebuilt as the
// vendors' stock is (ITEMS "stock": the items make_items.py made; empty but working without ITEMS), and open / close
// sounds borrowed from a vanilla container of the same kind (CONTAINER_SOUNDS: box 0C66D1 Loot_Storage_Miscbox02_Common,
// soft 142547 Loot_Storage_CreaturePile01_Common; unheard in game). Each reference gets Skyrim's owner (SetOwner) and its
// lock (XLOC; key-locked ones pickable as Master: keys are not converted). CONTAINERS unset: containers stay statics.
var contPath = Environment.GetEnvironmentVariable("CONTAINERS");
JsonElement? contRoot = contPath != null && File.Exists(contPath) ? JsonDocument.Parse(File.ReadAllText(contPath)).RootElement.Clone() : null;
var contRefs = new Dictionary<string, JsonElement>();
if (contRoot is JsonElement cr0)
    foreach (var kv in cr0.GetProperty("refs").EnumerateObject()) contRefs[kv.Name] = kv.Value.Clone();
var contBases = new Dictionary<string, FormKey?>();
var contNotes = new SortedSet<string>();
int contPlaced = 0, contLocked = 0, contStocked = 0;
var contTemplate = new FormKey(sfEsm, Convert.ToUInt32(Environment.GetEnvironmentVariable("CONTAINER_TEMPLATE") ?? "226AF5", 16) & 0xFFFFFF);
var contSounds = new Dictionary<string, FormKey> { ["box"] = new FormKey(sfEsm, 0x0C66D1), ["soft"] = new FormKey(sfEsm, 0x142547) };
FormKey? ContainerBase(string baseKey, string srcModel)
{
    if (contBases.TryGetValue(baseKey, out var have)) return have;
    if (!contRoot!.Value.GetProperty("bases").TryGetProperty(baseKey, out var b) || !itemBySource.TryGetValue(srcModel, out var mi) || mi.door != null)
    {
        contNotes.Add($"{baseKey}: no converted model / base record: left static");
        return contBases[baseKey] = null;
    }
    if (!SfCache().TryResolve<IContainerGetter>(contTemplate, out var tpl))
        throw new InvalidOperationException($"CONTAINERS: template {contTemplate} is not a CONT in Starfield.esm");
    var c = (Container)tpl.Duplicate(Id("CONT:" + baseKey));
    var edid = b.GetProperty("edid").GetString()!;
    c.EditorID = "S2S_Cont_" + edid;
    c.Name = b.GetProperty("name").GetString() ?? edid;
    c.Model = new Model { File = mi.model };
    if (b.TryGetProperty("bounds_m", out var bb) && bb.ValueKind == JsonValueKind.Array)
        c.ObjectBounds = new ObjectBounds
        {
            First = new P3Float(bb[0][0].GetSingle(), bb[0][1].GetSingle(), bb[0][2].GetSingle()),
            Second = new P3Float(bb[1][0].GetSingle(), bb[1][1].GetSingle(), bb[1][2].GetSingle()),
        };
    c.Flags = (Container.Flag)(b.GetProperty("flags").GetInt32() & 0x7);
    c.ForcedLocations = null;                   // the template's FTYP (a random-encounter location ref type)
    c.VirtualMachineAdapter = null;
    c.Destructible = null;
    c.Items = new ExtendedList<ContainerEntry>();
    c.OpenSound = null;
    c.CloseSound = null;
    if (b.TryGetProperty("sound", out var sj) && sj.ValueKind == JsonValueKind.String && contSounds.TryGetValue(sj.GetString()!, out var sk)
        && SfCache().TryResolve<IContainerGetter>(sk, out var sdon))
    {
        c.OpenSound = sdon.OpenSound?.DeepCopy();
        c.CloseSound = sdon.CloseSound?.DeepCopy();
    }
    if (b.TryGetProperty("stock_ref", out var stj) && stj.ValueKind == JsonValueKind.String && itemsRoot is JsonElement)
    {
        StockContainer(c, stj.GetString()!);
        if (c.Items.Count > 0) contStocked++;
    }
    mod.Containers.Add(c);
    if (contBases.Count < 80)
        contNotes.Add($"{c.EditorID} {c.FormKey}: \"{c.Name}\", {c.Items.Count} entries, flags {c.Flags}, sound {(sj.ValueKind == JsonValueKind.String ? sj.GetString() : "none")}");
    return contBases[baseKey] = c.FormKey;
}
void SetLock(PlacedObject o, JsonElement cref)
{
    if (!cref.TryGetProperty("lock", out var lk) || lk.ValueKind != JsonValueKind.Object) return;
    o.Lock = new LockData
    {
        Level = (LockLevel)lk.GetProperty("level").GetInt32(),
        Flags = lk.GetProperty("leveled").GetBoolean() ? LockData.Flag.LeveledLock : 0,
    };
    contLocked++;
}

// 2026-11-21 (docs/interior/lighting-model.md): Skyrim adapts its exposure to what the camera sees; a fixed exposure
// with a per-room light scale cannot (the inn's bedroom 1 stop over Skyrim while its hall is 2 under). With
// <out>/imagespace_skyrim_adapt.bin (make_skyrim_interior batch --exposure auto: LGT_NoLut's settings with Starfield's
// auto exposure between --exposure-min and --exposure-max) every cell gets a copy of LGT_NoLut carrying that blob
FormKey? adaptIs = null;
var adaptPath = Path.Combine(outDir, "imagespace_skyrim_adapt.bin");
if (File.Exists(adaptPath))
{
    var isTpl = new FormKey(sfEsm, 0x1C6C37);
    if (SfCache().TryResolve<IImageSpaceGetter>(isTpl, out var isGetter))
    {
        var nis = (ImageSpace)isGetter.Duplicate(Id("IMGS:skyrim_adapt"));
        nis.EditorID = "FO4Port_IS_SkyrimAdapt";
        nis.Reflection = new Noggog.MemorySlice<byte>(File.ReadAllBytes(adaptPath));
        mod.ImageSpaces.Add(nis);
        adaptIs = nis.FormKey;
        Console.WriteLine($"image space {nis.EditorID} {nis.FormKey}: LGT_NoLut with auto exposure ({adaptPath})");
    }
    else Console.WriteLine($"WARNING: LGT_NoLut {isTpl} not found: cells keep their image space");
}
var cellPaths = args.Skip(2).SelectMany(a => a.StartsWith('@')
    ? File.ReadAllLines(a[1..]).Select(l => l.Trim()).Where(l => l.Length > 0)
    : new[] { a }).ToList();
foreach (var cellPath in cellPaths)
{
    using var cdoc = JsonDocument.Parse(File.ReadAllText(cellPath));
    var root = cdoc.RootElement;
    var src4 = root.GetProperty("cell").GetString()!;
    var cellName = "FO4Port_" + src4;
    cellLightScale = Setting(src4, "LIGHT_ADAPT", "1") != "0" && root.TryGetProperty("light_scale", out var lsc)
                     && lsc.ValueKind == JsonValueKind.Number ? lsc.GetSingle() : 1f;
    if (cellLightScale != 1f)
        Console.WriteLine(string.Create(CultureInfo.InvariantCulture,
            $"cell {cellName}: lights x{cellLightScale:0.###} (Skyrim's eye adaptation; room mean light {(root.TryGetProperty("skyrim_mean_light", out var sml) ? sml.GetSingle() : 0f):0.###})"));
    var cell = new Cell(Id("CELL:" + cellName), release) { EditorID = cellName, Flags = Cell.Flag.IsInteriorCell };
    builtCells[src4] = cell;
    if (pendingMarkers.Remove(src4, out var heldMarkers))
    {
        foreach (var hm in heldMarkers) cell.Persistent.Add(hm);
        Console.WriteLine($"cell {cellName}: {heldMarkers.Count} package spots of NPCs in other cells");
    }
    if (pendingActors.Remove(src4, out var heldActors))
    {
        foreach (var ha in heldActors) cell.Persistent.Add(ha);
        Console.WriteLine($"cell {cellName}: {heldActors.Count} NPCs placed from other cells' rows start here (at their posts)");
    }
    // 2026-12-06 (owner: "saves just say you're in nirn but not which interior you're in"): the Skyrim cell's name as the
    // cell's FULL and its Skyrim location as a location of ours (XLCN), one per Skyrim location; vanilla named interiors
    // carry both (docs/interior/cell-names.md). Parent: the exterior world's location (below), so the planet chain holds.
    if (root.TryGetProperty("name", out var cnj) && cnj.ValueKind == JsonValueKind.String && cnj.GetString() is { Length: > 0 } cname)
        cell.Name = cname;
    if (root.TryGetProperty("location", out var locj) && locj.ValueKind == JsonValueKind.Object
        && locj.GetProperty("formkey").GetString() is { Length: > 0 } lkey)
    {
        if (!cellLocations.TryGetValue(lkey, out var loc))
        {
            // ANAM 1.0 as vanilla's CityAkilaCityTheRockLocation and our SKY_TamrielLocation
            loc = new Location(Id("LCTN:" + lkey), release) { EditorID = "FO4Port_" + locj.GetProperty("editor_id").GetString(), ActorFadeMult = 1f };
            if (locj.TryGetProperty("name", out var locNameJ) && locNameJ.ValueKind == JsonValueKind.String && locNameJ.GetString() is { Length: > 0 } lname)
                loc.Name = lname;
            else if (cell.Name != null) loc.Name = cell.Name.String;
            mod.Locations.Add(loc);
            cellLocations[lkey] = loc;
        }
        cell.Location.SetTo(loc.FormKey);
    }
    var ltHex = Setting(src4, "LIGHTING_TEMPLATE", "06BCF8");   // KreetBase01LGTtemplate (underground); ShipInteriorLT 006658 is brighter
    cell.LightingTemplate.SetTo(new FormKey(sfEsm, Convert.ToUInt32(ltHex, 16)));
    // exposure + reflections like the vanilla underground interior DR017UndergroundInterior (25CAA7): without these the cell
    // reflects a bright default sky and auto-exposure washes everything out
    cell.ImageSpace.SetTo(new FormKey(sfEsm, Convert.ToUInt32(Setting(src4, "IMAGE_SPACE", "122393"), 16)));
    if (adaptIs is FormKey aIs && Setting(src4, "ADAPT_IS", "1") != "0") cell.ImageSpace.SetTo(aIs);   // ADAPT_IS 0: the calibration cell
    cell.EnvironmentMap = Environment.GetEnvironmentVariable("ENV_MAP") ?? "Data\\Textures\\cubemaps\\blackcube.dds";
    // 2026-11-21: Skyrim's ambient as the cell's environment light (make_skyrim_interior.write_ambient_cube; ENV_AMBIENT
    // 0 in lighting.json keeps the black cube)
    if (Environment.GetEnvironmentVariable("ENV_MAP") == null && Setting(src4, "ENV_AMBIENT", "1") != "0"
        && root.TryGetProperty("env_map", out var envMap) && envMap.ValueKind == JsonValueKind.String)
    {
        cell.EnvironmentMap = envMap.GetString();
        Console.WriteLine($"cell {cellName}: environment light {cell.EnvironmentMap} (Skyrim's ambient {(root.TryGetProperty("env_ambient", out var ea) ? string.Join(", ", ea.EnumerateArray().Select(x => x.GetDouble().ToString("0.###", CultureInfo.InvariantCulture))) : "?")})");
    }
    var cocMarker = new FormKey(sfEsm, 0x000032);                                        // COCMarkerHeading
    var omni = new FormKey(sfEsm, Convert.ToUInt32(Setting(src4, "OMNI_LIGHT", "03D38C"), 16)); // LGT_ShipInterior_Omni_NS_Neutral_2k
    var merge = float.Parse(Setting(src4, "LIGHT_MERGE_M", "3"), System.Globalization.CultureInfo.InvariantCulture);
    if (root.TryGetProperty("skyrim_lighting", out var skyLighting) && skyLighting.ValueKind == JsonValueKind.Object
        && Setting(src4, "CELL_AMBIENT", "template") == "skyrim")
        SkyrimAmbient(cell, src4, skyLighting, new FormKey(sfEsm, Convert.ToUInt32(ltHex, 16)));
    // 2026-12-01 (owner: "probe starfields shaders and lights and shadow system"): an interior sun. SUN_LEVEL (0 - 255)
    // sets the cell's directional light to a warm white of that level, SUN_XY / SUN_Z its rotation (XCLL
    // DirectionalRotationXY / Z, degrees), and the cell gets Cell.Flag.SunlightShadows (vanilla: 31 space cells only;
    // unresolved whether it shades an ordinary interior). Needs the cell's own lighting (CELL_AMBIENT skyrim).
    if (cell.Lighting is CellLighting sunCl && Setting(src4, "SUN_LEVEL", "") is var sunLevel && sunLevel != "")
    {
        var lv = float.Parse(sunLevel, CultureInfo.InvariantCulture);
        sunCl.DirectionalColor = System.Drawing.Color.FromArgb(0, (int)Math.Clamp(lv, 0, 255), (int)Math.Clamp(lv * 0.95f, 0, 255), (int)Math.Clamp(lv * 0.88f, 0, 255));
        sunCl.DirectionalRotationXY = (int)float.Parse(Setting(src4, "SUN_XY", "0"), CultureInfo.InvariantCulture);
        sunCl.DirectionalRotationZ = (int)float.Parse(Setting(src4, "SUN_Z", "45"), CultureInfo.InvariantCulture);
        sunCl.DirectionalFade = 1f;
        if (Setting(src4, "SUN_SHADOWS", "1") != "0") cell.Flags |= Cell.Flag.SunlightShadows;
        Console.WriteLine($"cell {cellName}: interior sun {sunCl.DirectionalColor.R},{sunCl.DirectionalColor.G},{sunCl.DirectionalColor.B} rotation {sunCl.DirectionalRotationXY} / {sunCl.DirectionalRotationZ}, flags {cell.Flags}");
    }
    var lit = new List<P3Float>();
    var placedBySource = new Dictionary<string, FormKey>();               // Skyrim / FO4 ref -> its new reference
    int lights = 0, placed = 0, skipped = 0, disabled = 0, innerDoors = 0, gates = 0, effectRefs = 0, itemsPlaced = 0;
    int shadowSpots = 0, windowSpots = 0;
    // 2026-12-01: LIGHT_RIG "starfield" (lighting.json) with the cell JSON's "sf_rig": the rig replaces the converted lights
    // "add" (2026-12-01, light lab round 4): the rig's lights (its fill lights) beside the converted lights, which stay
    var rigMode = Setting(src4, "LIGHT_RIG", "skyrim");
    JsonElement? rigLights = (rigMode == "starfield" || rigMode == "add") && root.TryGetProperty("sf_rig", out var rigj)
        && rigj.ValueKind == JsonValueKind.Object && Environment.GetEnvironmentVariable("FO4PORT_NO_LIGHTS") != "1"
        ? rigj.GetProperty("lights") : null;
    foreach (var r in root.GetProperty("refs").EnumerateArray())
    {
        var src = r.GetProperty("formkey").GetString()!;
        var model = r.GetProperty("model").GetString() ?? "";
        PlacedObject? obj = null;
        if (r.GetProperty("base_editor_id").GetString() == "COCMarkerHeading")            // arrival point for `coc`
        {
            obj = new PlacedObject(Id($"REFR:{cellName}:{src}"), release)
                { Base = new FormLinkNullable<IPlaceableObjectGetter>(cocMarker), Position = Pos(r.GetProperty("pos")), Rotation = Rot(r.GetProperty("rot")) };
        }
        else if (r.GetProperty("type").GetString() == "Light")
        {
            if (Environment.GetEnvironmentVariable("FO4PORT_NO_LIGHTS") == "1") continue;
            if (rigLights is JsonElement && rigMode == "starfield") continue;   // a rig room: its rig lights it (below)
            var pos = Pos(r.GetProperty("pos"));
            if (lit.Any(q => Math.Abs(q.X - pos.X) < merge && Math.Abs(q.Y - pos.Y) < merge && Math.Abs(q.Z - pos.Z) < merge)) continue;
            lit.Add(pos);
            bool skyLight = r.TryGetProperty("light", out var lj) && lj.ValueKind == JsonValueKind.Object
                            && Setting(src4, "SKYRIM_LIGHTS", "1") != "0";
            // 2026-11-30: a Skyrim shadow light as a Starfield shadow spotlight (SHADOW_LIGHTS spot, the default; "omni"
            // keeps the point light), aimed down (rotation 0, 270, 0 degrees) or up (0, 90, 0): a spotlight shines along
            // its local +X (supported hypothesis, fo4sf.lightmodel.shadow_aim)
            // 2026-12-03 (owner: "Yes test it", lighting-model.md "Warmth"): SHADOW_LIGHTS "hang" makes only the hanging
            // shadow lights spots (aimed down); a low one (a hearth, aimed up under "spot") stays a point light, so its
            // fire's orange reaches the floor round it as in Skyrim, and gets no glow
            var shadowMode = Setting(src4, "SHADOW_LIGHTS", "spot");
            var spot = skyLight && (shadowMode == "spot" || shadowMode == "hang") && lj.TryGetProperty("shadow_spot", out var ss)
                       && ss.ValueKind == JsonValueKind.String && (shadowMode == "spot" || ss.GetString() == "down") ? ss.GetString()! : "";
            // 2026-12-01 (owner: "Run the study"): the light study cell's lights (light_calib.py --study): "study_spot"
            // {type, fov, rot_deg} and per-placement overrides "ref" {fade, fov, end_cap, radius} (vanilla: the Lodge's
            // 494 of 498 placed lights carry them)
            JsonElement studySpot = default, studyRef = default;
            bool isStudySpot = skyLight && lj.TryGetProperty("study_spot", out studySpot) && studySpot.ValueKind == JsonValueKind.Object;
            // 2026-12-02 (owner: "It should become Skyrims Lux but let's make it reversible"): a lighting mod's shadow
            // spotlight ("spot" {fov, rot_deg}, fo4sf.lightoverlay) keeps its own aim and cone: a ShadowSpotlight placed with
            // the Skyrim reference's rotation (both games' spots shine along local +X: supported hypothesis)
            if (!isStudySpot && skyLight && lj.TryGetProperty("spot", out var modSpot) && modSpot.ValueKind == JsonValueKind.Object)
            {
                using var sd = JsonDocument.Parse(string.Create(CultureInfo.InvariantCulture,
                    $"{{\"type\":\"ShadowSpotlight\",\"fov\":{modSpot.GetProperty("fov").GetDouble()},\"rot_deg\":{modSpot.GetProperty("rot_deg").GetRawText()}}}"));
                studySpot = sd.RootElement.Clone();
                isStudySpot = true;
            }
            if (isStudySpot)
                spot = string.Create(CultureInfo.InvariantCulture, $"study:{studySpot.GetProperty("type").GetString()}:{studySpot.GetProperty("fov").GetSingle():0.###}");
            // a study spot may name its own base (a vanilla spotlight, not the omni turned into one)
            var baseTpl = isStudySpot && studySpot.TryGetProperty("template", out var stp) && stp.ValueKind == JsonValueKind.String
                ? new FormKey(sfEsm, Convert.ToUInt32(stp.GetString()!, 16)) : omni;
            var lightBase = skyLight ? SkyrimLight(src4, lj, baseTpl, spot) : omni;
            obj = new PlacedObject(Id($"REFR:{cellName}:{src}"), release) { Base = new FormLinkNullable<IPlaceableObjectGetter>(lightBase), Position = pos };
            if (isStudySpot)
            {
                var rd = studySpot.GetProperty("rot_deg");
                obj.Rotation = new P3Float((float)(rd[0].GetDouble() * Math.PI / 180), (float)(rd[1].GetDouble() * Math.PI / 180), (float)(rd[2].GetDouble() * Math.PI / 180));
            }
            else if (spot != "") { obj.Rotation = new P3Float(0f, (float)(spot == "down" ? 1.5 * Math.PI : 0.5 * Math.PI), 0f); shadowSpots++; }
            if (skyLight && lj.TryGetProperty("ref", out studyRef) && studyRef.ValueKind == JsonValueKind.Object)
            {
                float R(string k) => studyRef.TryGetProperty(k, out var v) ? v.GetSingle() : 0f;
                obj.Lighting = new PlacedObjectLighting { Fade1PlusMinus = R("fade"), Fov90PlusMinus = R("fov"), EndDistanceCap = R("end_cap"),
                                                          ShadowDepthBias = R("bias") };
                if (studyRef.TryGetProperty("radius", out var rr)) obj.Radius = rr.GetSingle();
            }
            // 2026-12-01 (owner: "Build it"; lighting-model.md "Light spread across a floor"): a window light (role
            // daylight with "window_aim", fo4sf.lightmodel.window_aim) as a shadow spot tilted into the room - the Lodge's
            // window light. WINDOW_SPOTS off (default) | add (beside the converted light) | replace; WINDOW_SPOT_FOV (90),
            // WINDOW_SPOT_LUMENS (x the light's own lumens, default 1; a spot is ~4x an omni on its axis)
            var winMode = Setting(src4, "WINDOW_SPOTS", "off");
            if (skyLight && winMode != "off" && lj.TryGetProperty("window_aim", out var wa) && wa.ValueKind == JsonValueKind.Object)
            {
                var wfov = float.Parse(Setting(src4, "WINDOW_SPOT_FOV", "90"), CultureInfo.InvariantCulture);
                var wlm = double.Parse(Setting(src4, "WINDOW_SPOT_LUMENS", "1"), CultureInfo.InvariantCulture);
                // WINDOW_SPOT_RADIUS_M (0 = the Skyrim light's own reach; 2026-12-01: Dragonsreach's 3 - 7 m left small patches)
                var wrad = float.Parse(Setting(src4, "WINDOW_SPOT_RADIUS_M", "0"), CultureInfo.InvariantCulture);
                var wBase = SkyrimLight(src4, lj, omni, string.Create(CultureInfo.InvariantCulture, $"study:ShadowSpotlight:{wfov:0.#}"), -wrad, wlm);
                var wr = wa.GetProperty("rot_deg");
                var wpos = wa.TryGetProperty("pos", out var wp) && wp.ValueKind == JsonValueKind.Array ? Pos(wp) : pos;   // inside the room
                var wo = new PlacedObject(Id($"REFR:{cellName}:{src}:window"), release)
                {
                    Base = new FormLinkNullable<IPlaceableObjectGetter>(wBase), Position = wpos,
                    Rotation = new P3Float((float)(wr[0].GetDouble() * Math.PI / 180), (float)(wr[1].GetDouble() * Math.PI / 180), (float)(wr[2].GetDouble() * Math.PI / 180))
                };
                windowSpots++;
                if (winMode == "replace") { obj = wo; spot = ""; }
                else { cell.Temporary.Add(wo); lights++; }
            }
            if (spot == "up")
            {
                // the floor round a low shadow light (its cone shines up): a non-shadow point light of the same colour,
                // reach SHADOW_GLOW_RADIUS_M (2.5), lumens x SHADOW_GLOW_LUMENS (0.5)
                var glow = SkyrimLight(src4, lj, omni, "", float.Parse(Setting(src4, "SHADOW_GLOW_RADIUS_M", "2.5"), CultureInfo.InvariantCulture),
                                       double.Parse(Setting(src4, "SHADOW_GLOW_LUMENS", "0.5"), CultureInfo.InvariantCulture));
                var go = new PlacedObject(Id($"REFR:{cellName}:{src}:glow"), release) { Base = new FormLinkNullable<IPlaceableObjectGetter>(glow), Position = pos };
                cell.Temporary.Add(go);
                lights++;
            }
            lights++;
        }
        else if (vendorChests.TryGetValue(src, out var vch))
        {
            // a vendor's stock chest (VENDORS): our invisible stock container where Skyrim hid its chest, persistent
            obj = new PlacedObject(Id($"REFR:{cellName}:{src}"), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(VendorContainer(src, vch)),
                Position = Pos(r.GetProperty("pos")), Rotation = Rot(r.GetProperty("rot")),
            };
            vendorChestRefs[src] = obj.FormKey;
        }
        else if (furnRefs.Contains(src)) continue;                  // placed below as furniture
        else if (itemRefs.TryGetValue(src, out var itr) && ItemBase(itr.GetProperty("base").GetString()!) is { } ib)
        {
            // an item (ITEMS): the copied ALCH, Skyrim's place shifted by the model's origin offset
            var iscale = itr.GetProperty("scale").GetSingle();
            var irot = Rot(itr.GetProperty("rot"));
            var ipos = Pos(itr.GetProperty("pos"));
            var ioff = RotateOffset(ib.offset, irot, iscale);
            obj = new PlacedObject(Id($"REFR:{cellName}:{src}"), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(ib.key),
                Position = new P3Float(ipos.X + ioff.X, ipos.Y + ioff.Y, ipos.Z + ioff.Z),
                Rotation = irot,
            };
            if (Math.Abs(iscale - 1f) > 1e-4) obj.Scale = iscale;
            if (itr.GetProperty("no_settle").GetBoolean()) obj.MajorRecordFlagsRaw |= 0x20000000;   // Don't Havok Settle, as in Skyrim
            itemsPlaced++;
        }
        else
        {
            var srcModel = "meshes\\" + model.TrimStart('\\');
            if (model.Length == 0 || !bySource.TryGetValue(srcModel, out var bas)) { skipped++; continue; }
            // Skyrim's Obstacle mark (a portcullis, a web over a doorway): NPCs path round it; the same bit in Starfield
            if (r.TryGetProperty("obstacle", out var obj0) && obj0.ValueKind == JsonValueKind.True
                && statBySource.TryGetValue(srcModel, out var obst) && (obst.MajorRecordFlagsRaw & 0x2000000) == 0)
            {
                obst.MajorRecordFlagsRaw |= 0x2000000;
                Console.WriteLine($"obstacle: {obst.EditorID} (Skyrim's {r.GetProperty("base_editor_id").GetString()})");
            }
            var tele = r.TryGetProperty("teleport", out var tj) && tj.ValueKind == JsonValueKind.Object;
            // a Skyrim door that is not a load door (room doors) would be a solid static here: it cannot open, and NPCs
            // walk into it, the navmesh passing through (owner 2026-11-08, Sleeping Giant Inn). Left out: an open
            // doorway, until doors that open are converted. INNER_DOORS=static keeps them.
            if (!tele && r.GetProperty("type").GetString() == "Door" && Setting(src4, "INNER_DOORS", "open") != "static")
            { innerDoors++; continue; }
            // a gate Skyrim opens by script (skyriminterior.is_gate: portcullis, claw door, secret door): the same, until
            // gates and their levers work (2026-12-14, Bleak Falls; INNER_DOORS=static keeps them shut)
            if (!tele && r.TryGetProperty("gate", out var gj) && gj.ValueKind == JsonValueKind.True
                && Setting(src4, "INNER_DOORS", "open") != "static")
            {
                gates++;
                Console.WriteLine($"gate left out: {r.GetProperty("base_editor_id").GetString()} {src}");
                continue;
            }
            if (tele && r.TryGetProperty("auto_door", out var adj) && adj.ValueKind == JsonValueKind.True)
            {
                bas = (autoloadDoorCave, new P3Float(0, 0, 0));          // the marker itself: no model offset
                autoDoors++;
            }
            else if (tele) bas = (LoadDoorBase(srcModel, bas.key), bas.offset);
            // a Skyrim container (CONTAINERS): our CONT of the same model in place of the static
            JsonElement contRef = default;
            var isCont = !tele && contRefs.TryGetValue(src, out contRef)
                && ContainerBase(contRef.GetProperty("base").GetString()!, srcModel) is FormKey;
            if (isCont) bas = (contBases[contRef.GetProperty("base").GetString()!]!.Value, bas.offset);
            var scale = r.GetProperty("scale").GetSingle();
            var rot = Rot(r.GetProperty("rot"));
            var pos = Pos(r.GetProperty("pos"));
            var off = RotateOffset(bas.offset, rot, scale);
            obj = new PlacedObject(Id($"REFR:{cellName}:{src}"), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(bas.key),
                Position = new P3Float(pos.X + off.X, pos.Y + off.Y, pos.Z + off.Z),
                Rotation = rot,
            };
            if (Math.Abs(scale - 1f) > 1e-4) obj.Scale = scale;
            if (tele) pendingTeleports.Add((obj, tj.Clone()));
            if (isCont) { SetOwner(obj, contRef); SetLock(obj, contRef); contPlaced++; }
            placed++;
            if (!tele && effectsBySource.TryGetValue(srcModel, out var fxs))
            {
                int fxIndex = 0;
                foreach (var (fxKeys, fxOff, fxScales) in fxs)
                {
                    var fxPick = fxRotation++ % fxKeys.Length;
                    var fxKey = fxKeys[fxPick];
                    var fxScale = fxScales[fxPick];
                    var fo2 = RotateOffset(fxOff, rot, scale);
                    var fxo = new PlacedObject(Id($"REFR:{cellName}:{src}:fx{fxIndex++}"), release)
                    {
                        Base = new FormLinkNullable<IPlaceableObjectGetter>(fxKey),
                        Position = new P3Float(pos.X + fo2.X, pos.Y + fo2.Y, pos.Z + fo2.Z),
                        Rotation = rot,
                    };
                    if (Math.Abs(scale * fxScale - 1f) > 1e-4) fxo.Scale = scale * fxScale;
                    if (r.TryGetProperty("disabled", out var fxd) && fxd.GetInt32() != 0) fxo.MajorRecordFlagsRaw |= 0x800;
                    cell.Temporary.Add(fxo);
                    effectRefs++;
                    Console.WriteLine($"  fire {fxKey} x{scale * fxScale:0.##} in {cellName} at {fxo.Position.X:0.00}, {fxo.Position.Y:0.00}, {fxo.Position.Z:0.00} m");
                }
            }
        }
        if (r.TryGetProperty("disabled", out var dis) && dis.GetInt32() != 0)
        {
            obj.MajorRecordFlagsRaw |= 0x800;                                              // Initially Disabled, as in FO4
            disabled++;
        }
        // load doors are persistent, as in Skyrim: in the cell's persistent group AND with the record's Persistent flag
        // (0x400). Mutagen sets the group only; the flag-less doors of the owner's Oct 2026 run teleported once, then lost
        // their prompt until a reload and sent the return trip to the wrong end (scripts/interior/door_survey.py).
        if (tele0(r)) { obj.MajorRecordFlagsRaw |= 0x400; cell.Persistent.Add(obj); }
        else if (vendorChestRefs.ContainsKey(src)) { obj.MajorRecordFlagsRaw |= 0x400; cell.Persistent.Add(obj); }   // a vendor's VENC
        else cell.Temporary.Add(obj);
        placedBySource[src] = obj.FormKey;
        placedAll[src] = obj;
        sourceMap[src] = obj.FormKey.ToString();
    }
    if (root.TryGetProperty("cell_formkey", out var cfk) && cfk.ValueKind == JsonValueKind.String)
        sourceMap[cfk.GetString()!] = cell.FormKey.ToString();
    int furnPlaced = 0;
    if (furnRoot is JsonElement frc)
        foreach (var r in frc.GetProperty("refs").EnumerateArray())
        {
            if (r.GetProperty("cell").GetString() != src4) continue;
            var fb = FurnitureBase(r.GetProperty("base").GetString()!);
            if (fb is not FormKey fbk) continue;
            var src = r.GetProperty("formkey").GetString()!;
            var fo = new PlacedObject(Id($"REFR:{cellName}:{src}"), release)
                { Base = new FormLinkNullable<IPlaceableObjectGetter>(fbk), Position = Pos(r.GetProperty("pos")), Rotation = FurnRot(r, frc.GetProperty("bases")) };
            SetOwner(fo, r);
            var sc = r.GetProperty("scale").GetSingle();
            if (Math.Abs(sc - 1f) > 1e-4) fo.Scale = sc;
            // a reference an NPC package names is persistent, as package targets are (XMarker above)
            // and furniture a guard's linked reference names (2026-12-06: the guardhouse's bed and chair, the jail's chairs)
            if (r.GetProperty("persistent").GetBoolean() || linkFurniture.Contains(src)) { fo.MajorRecordFlagsRaw |= 0x400; cell.Persistent.Add(fo); }
            else cell.Temporary.Add(fo);
            placedBySource[src] = fo.FormKey;
            placedAll[src] = fo;
            sourceMap[src] = fo.FormKey.ToString();
            furnPlaced++;
        }
    if (rigLights is JsonElement rig)
    {
        var rigKinds = new SortedDictionary<string, int>();
        int ri = 0;
        foreach (var s in rig.EnumerateArray())
        {
            var kind = s.GetProperty("kind").GetString()!;
            var ro = s.GetProperty("rot");
            var o = new PlacedObject(Id($"REFR:{cellName}:rig:{ri++}"), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(RigLight(src4, s)),
                Position = Pos(s.GetProperty("pos")),
                Rotation = new P3Float(ro[0].GetSingle(), ro[1].GetSingle(), ro[2].GetSingle()),
            };
            cell.Temporary.Add(o);
            rigKinds[kind] = rigKinds.GetValueOrDefault(kind) + 1;
            lights++;
        }
        Console.WriteLine($"  Starfield rig: {string.Join(", ", rigKinds.Select(kv => $"{kv.Value} {kv.Key}"))} ({(rigMode == "add" ? "beside" : "in place of")} the converted lights)");
    }
    if (furnPlaced > 0) Console.WriteLine($"  furniture: {furnPlaced} references");
    if (itemsPlaced > 0) Console.WriteLine($"  items: {itemsPlaced} references (ALCH / MISC copies, dynamic)");
    var navNote = WriteNavmeshes(cell, cellName, root, placedBySource);
    if (actorsRoot is JsonElement ar)
        foreach (var ac in ar.GetProperty("actors").EnumerateArray())
            if (ac.GetProperty("cell").GetString() == src4) PlaceActor(cell, cellName, ac, placedBySource);
    var cid = cell.FormKey.ID;
    var block = new CellBlock { BlockNumber = (int)(cid % 10), GroupType = GroupTypeEnum.InteriorCellBlock };
    var sub = new CellSubBlock { BlockNumber = (int)((cid / 10) % 10), GroupType = GroupTypeEnum.InteriorCellSubBlock };
    sub.Cells.Add(cell);
    block.SubBlocks.Add(sub);
    mod.Cells.Records.Add(block);
    if (shadowSpots > 0) Console.WriteLine($"  {shadowSpots} shadow spotlights (Skyrim's shadow lights)");
    if (windowSpots > 0) Console.WriteLine($"  {windowSpots} window spotlights (tilted into the room, WINDOW_SPOTS {Setting(src4, "WINDOW_SPOTS", "off")})");
    Console.WriteLine($"cell {cellName} {cell.FormKey}: placed {placed} references + {lights} lights ({disabled} initially disabled), skipped {skipped}"
        + (effectRefs > 0 ? $", {effectRefs} Starfield effects (particle fires)" : "")
        + (innerDoors > 0 ? $", {innerDoors} room doors left out (open doorways)" : "")
        + (gates > 0 ? $", {gates} gate parts left out (nothing opens them yet)" : "") + navNote);
}

// ---- exterior load doors (2026-11-08, owner: "get the Riverwood inn connected to Riverwood") -------------------------
// EXTERIOR_DIR: the staged exterior that is installed (owner: C:\Modding\staging\skyrim_all): formids.json (Skyrim ref ->
// our FormID in the exterior plugin, the world), overlays_params.json (the overlay frame, the planet plugin) and the
// plugins themselves. EXTERIOR_DOORS: make_skyrim_interior.py batch --exterior's exterior_doors.json.
// No exterior rebuild: FO4Port.esm (mastering the exterior and planet plugins) overrides the world, its persistent cell
// and the cells of the doors: the exterior's static door reference is disabled (an override with Initially Disabled)
// and a persistent load door of ours (a DOOR with the static's model, at its place) is added to the persistent cell
// with XTEL to our interior door; our interior door gets XTEL back to it, its landing point converted to the overlay
// frame as make_skyrim_objects.py to_local does (Skyrim units / 70 - origin_cw_m, z + height_offset_m). If the exterior
// was staged with --interiors (already a persistent load door there), that reference is overridden with the XTEL instead.
// Written without a compiler (no NuGet in the cloud workspace); Mutagen names as used elsewhere in this file and in
// dotnet/TerrainOverlays.
// An exterior static that our load door / furniture replaces: Initially Disabled alone did not take (owner 2026-11-13,
// in game: the old bench still stood under ours, its collision stopping the sit; console `disable` on it fixed
// sitting). So as xEdit's "Undelete and Disable References" does: disabled, sunk 1000 m, and enable parent = the
// player with "opposite of parent" (the player is always enabled, so it stays disabled in any save).
// 2026-11-14: the exterior plugin itself now carries the hidden statics (scripts/terrain/apply_ref_overrides.py, run after
// each install), so a static read from it may already be disabled and sunk: sink it only once.
void HideExteriorStatic(PlacedObject o)
{
    var already = (o.MajorRecordFlagsRaw & 0x800) != 0;
    o.MajorRecordFlagsRaw |= 0x800;                                            // Initially Disabled
    if (!already) o.Position = new P3Float(o.Position.X, o.Position.Y, o.Position.Z - 1000f);
    o.EnableParent = new EnableParent { Flags = (EnableParent.Flag)1 };       // Set Enable State to Opposite of Parent
    o.EnableParent.Reference.SetTo(new FormKey(sfEsm, 0x000014));              // PlayerRef
}
var extDir = Environment.GetEnvironmentVariable("EXTERIOR_DIR");
var extDoorsPath = Environment.GetEnvironmentVariable("EXTERIOR_DOORS");
var extNavPath = Environment.GetEnvironmentVariable("EXTERIOR_NAVMESH");   // make_skyrim_navmesh.py export's exterior_navmesh.json
JsonElement extIds = default;
ModKey? extKey = null, planetKey = null;
float extOx = 0, extOy = 0, extOz = 0;
var extDoorFor = new Dictionary<string, FormKey>();          // Skyrim exterior door ref -> the load door the interior uses
var extLoadDoors = new List<PlacedObject>();                  // those load doors (for XNDP)
if (extDir != null)
{
    extIds = JsonDocument.Parse(File.ReadAllText(Path.Combine(extDir, "formids.json"))).RootElement.Clone();
    extKey = ModKey.FromNameAndExtension(extIds.GetProperty("plugin").GetString()!);
    var prmRoot = JsonDocument.Parse(File.ReadAllText(Path.Combine(extDir, "overlays_params.json"))).RootElement.Clone();
    var ovp = prmRoot.GetProperty("overlays")[0];
    extOx = ovp.GetProperty("origin_cw_m")[0].GetSingle();
    extOy = ovp.GetProperty("origin_cw_m")[1].GetSingle();
    extOz = ovp.TryGetProperty("height_offset_m", out var hoj) && hoj.ValueKind == JsonValueKind.Number ? hoj.GetSingle() : 0f;
    if (prmRoot.TryGetProperty("mars", out var mj) && mj.ValueKind == JsonValueKind.Object
        && File.Exists(Path.Combine(extDir, mj.GetProperty("plugin").GetString()!)))
        planetKey = ModKey.FromNameAndExtension(mj.GetProperty("plugin").GetString()!);
}
P3Float ExtPos(JsonElement p) => new(p[0].GetSingle() / UnitsPerMetre - extOx, p[1].GetSingle() / UnitsPerMetre - extOy,
                                     p[2].GetSingle() / UnitsPerMetre + extOz);
int extIn = 0, extInLost = 0, extInClosed = 0, extInAuto = 0;
if (extDir != null && (extDoorsPath != null || extNavPath != null))
{
    // their masters' styles (Mutagen needs them to read a plugin with masters; as dotnet/ReferenceLinks/PluginReader.cs):
    // Starfield.esm, and for the planet plugin the exterior plugin; both full masters (TerrainOverlays sets the flag)
    var extMasters = new Cache<IModMasterStyledGetter, ModKey>(x => x.ModKey);
    extMasters.Set(new KeyedMasterStyle(sfEsm, MasterStyle.Full));
    extMasters.Set(new KeyedMasterStyle(extKey!.Value, MasterStyle.Full));
    var readParams = new BinaryReadParameters { MasterFlagsLookup = extMasters };
    using var ext = StarfieldMod.CreateFromBinaryOverlay(Path.Combine(extDir, extKey.Value.FileName), release, readParams);
    using var planet = planetKey == null ? null
        : StarfieldMod.CreateFromBinaryOverlay(Path.Combine(extDir, planetKey.Value.FileName), release, readParams);
    var worldEdid = extIds.GetProperty("world").GetString();
    var wg = ext.Worldspaces.First(w => w.EditorID == worldEdid);
    // the world record and its persistent cell from the last plugin that has them (the planet plugin overrides the
    // persistent cell: landing pad, map marker), copied without cells / references: an override replaces the record,
    // other plugins' references stay. OFST / CLSZ index the exterior file's own layout: left out of the override.
    var wLast = (IWorldspaceGetter?)planet?.Worldspaces.FirstOrDefault(w => w.FormKey == wg.FormKey) ?? wg;
    var wo = wLast.DeepCopy(new Worldspace.TranslationMask(defaultOn: true) { SubCells = false, TopCell = false });
    wo.OffsetData = null;
    wo.CellSizeData = null;
    var topLast = wLast.TopCell ?? wg.TopCell!;
    var tco = topLast.DeepCopy(new Cell.TranslationMask(defaultOn: true) { Persistent = false, Temporary = false });
    wo.TopCell = tco;
    var cellMask = new Cell.TranslationMask(defaultOn: true) { Persistent = false, Temporary = false, NavigationMeshes = false };
    var want = new Dictionary<FormKey, (string src, JsonElement tele)>();
    // doors Skyrim places Initially Disabled (exterior_doors "disabled"; 2026-12-08: Riften's Ratway porthole into
    // the Thieves Guild, opened by a quest): left closed, as a new game shows them
    var wantDisabled = new HashSet<FormKey>();
    // walk-in doors the exterior has no reference for (exterior_doors "auto"; 2026-12-08: Dawnstar's mines)
    var wantAuto = new List<(string src, JsonElement tele, JsonElement auto)>();
    if (extDoorsPath != null)
    foreach (var d in JsonDocument.Parse(File.ReadAllText(extDoorsPath)).RootElement.Clone().GetProperty("doors").EnumerateArray())
    {
        var src = d.GetProperty("src").GetString()!;
        if (extIds.GetProperty("refs").TryGetProperty(src, out var v))
        {
            var wk = new FormKey(extKey.Value, Convert.ToUInt32(v.GetString(), 16));
            want[wk] = (src, d.GetProperty("teleport"));
            if (d.TryGetProperty("disabled", out var dis) && dis.ValueKind == JsonValueKind.True) wantDisabled.Add(wk);
        }
        else if (d.TryGetProperty("auto", out var au)) wantAuto.Add((src, d.GetProperty("teleport"), au));
        else extInLost++;                                        // not placed out there (outside the region / not converted)
    }
    var cellOverrides = new Dictionary<FormKey, Cell>();
    var blocksO = new Dictionary<(int, int), WorldspaceBlock>();
    var subsO = new Dictionary<(int, int), WorldspaceSubBlock>();
    var newDoorBases = new Dictionary<string, FormKey>(StringComparer.OrdinalIgnoreCase);
    // an override of an exterior cell (without its references / navmeshes: ours are added to it), in override copies of
    // its block and sub-block; one per cell, shared by the doors and the navmeshes
    Cell CellOverride(IWorldspaceBlockGetter blk, IWorldspaceSubBlockGetter sb, ICellGetter c)
    {
        if (cellOverrides.TryGetValue(c.FormKey, out var co)) return co;
        if (!blocksO.TryGetValue((blk.BlockNumberX, blk.BlockNumberY), out var bo))
        {
            bo = new WorldspaceBlock { BlockNumberX = blk.BlockNumberX, BlockNumberY = blk.BlockNumberY, GroupType = GroupTypeEnum.ExteriorCellBlock };
            blocksO[(blk.BlockNumberX, blk.BlockNumberY)] = bo;
            wo.SubCells.Add(bo);
        }
        if (!subsO.TryGetValue((sb.BlockNumberX, sb.BlockNumberY), out var so_))
        {
            so_ = new WorldspaceSubBlock { BlockNumberX = sb.BlockNumberX, BlockNumberY = sb.BlockNumberY, GroupType = GroupTypeEnum.ExteriorCellSubBlock };
            subsO[(sb.BlockNumberX, sb.BlockNumberY)] = so_;
            bo.Items.Add(so_);
        }
        co = c.DeepCopy(cellMask);
        so_.Items.Add(co);
        cellOverrides[c.FormKey] = co;
        return co;
    }
    void Link(PlacedObject o, JsonElement t)
    {
        o.TeleportDestination = new TeleportDestination
        {
            Door = new FormLink<IPlacedObjectGetter>(placedAll[t.GetProperty("door").GetString()!].FormKey),
            Position = Pos(t.GetProperty("pos")),            // the landing point inside: interior units / 70
            Rotation = Rot(t.GetProperty("rot")),
            Flags = (TeleportDestination.Flag)t.GetProperty("flags").GetInt32(),
        };
    }
    // already a persistent load door out there (exterior staged with --interiors): override it with the teleport
    foreach (var r in wg.TopCell!.Persistent)
        if (want.TryGetValue(r.FormKey, out var w1) && r is IPlacedObjectGetter pg && placedAll.ContainsKey(w1.tele.GetProperty("door").GetString()!))
        {
            var o = (PlacedObject)pg.DeepCopy();
            o.MajorRecordFlagsRaw |= 0x400;
            Link(o, w1.tele);
            tco.Persistent.Add(o);
            extDoorFor[w1.src] = o.FormKey;
            extLoadDoors.Add(o);
            want.Remove(r.FormKey);
            extIn++;
        }
    // a static door in an exterior cell: disabled, and our persistent load door put in its place
    foreach (var blk in wg.SubCells)
        foreach (var sb in blk.Items)
            foreach (var c in sb.Items)
                foreach (var r in c.Temporary)
                {
                    if (!want.TryGetValue(r.FormKey, out var w2) || r is not IPlacedObjectGetter sg) continue;
                    if (wantDisabled.Contains(r.FormKey) && (sg.MajorRecordFlagsRaw & 0x800) != 0)
                    {
                        want.Remove(r.FormKey); extInLost++; extInClosed++;   // Skyrim's own flag, not a hide
                        continue;
                    }
                    if (!placedAll.ContainsKey(w2.tele.GetProperty("door").GetString()!)) { extInLost++; continue; }
                    FormKey dkey;
                    if (ext.Doors.Any(x => x.FormKey == sg.Base.FormKey)) dkey = sg.Base.FormKey;   // already a DOOR there
                    else
                    {
                        var stat = ext.Statics.FirstOrDefault(x => x.FormKey == sg.Base.FormKey);
                        var model = stat?.Model?.File?.ToString();
                        if (stat == null || model == null) { extInLost++; continue; }   // not one of our bases
                        if (!newDoorBases.TryGetValue(model, out dkey))
                        {
                            var drec = new Door(Id("EXTDOOR:" + model), release)
                            {
                                EditorID = "LD_Ext_" + (stat.EditorID ?? "Door"),
                                Model = new Model { File = model }, Name = "Door", SoundLevel = SoundLevel.Normal,
                            };
                            if (stat.ObjectBounds != null) drec.ObjectBounds = stat.ObjectBounds.DeepCopy();
                            mod.Doors.Add(drec);
                            newDoorBases[model] = dkey = drec.FormKey;
                        }
                    }
                    // a staged static already hidden in place (apply_ref_overrides run on the staged copy before
                    // 2026-11-14) would put the door underground: refuse rather than build doors nobody can use
                    if ((sg.MajorRecordFlagsRaw & 0x800) != 0)
                        throw new InvalidOperationException($"{w2.src}: the staged exterior's door static {sg.FormKey} is " +
                            "already disabled (sunk): restore the staged exterior plugin from its .before_ref_overrides copy");
                    var nd = new PlacedObject(Id("EXTREF:" + w2.src), release)
                    {
                        Base = new FormLinkNullable<IPlaceableObjectGetter>(dkey),
                        Position = sg.Position, Rotation = sg.Rotation,
                    };
                    if (sg.Scale is float sc && Math.Abs(sc - 1f) > 1e-4) nd.Scale = sc;
                    nd.MajorRecordFlagsRaw |= 0x400;                        // persistent, as every vanilla load door
                    Link(nd, w2.tele);
                    tco.Persistent.Add(nd);
                    extDoorFor[w2.src] = nd.FormKey;
                    extLoadDoors.Add(nd);
                    // the exterior's static copy of it: Initially Disabled, in an override of its cell
                    var co = CellOverride(blk, sb, c);
                    var off = (PlacedObject)sg.DeepCopy();
                    HideExteriorStatic(off);
                    co.Temporary.Add(off);
                    want.Remove(r.FormKey);
                    extIn++;
                }
    extInLost += want.Count;                                         // listed, placed, but not found in the world
    // Skyrim's walk-in load doors (an invisible marker, left out of the exterior): Starfield's own walk-in door at the
    // Skyrim spot, persistent as every vanilla load door
    foreach (var (asrc, atele, auto) in wantAuto)
    {
        if (!placedAll.ContainsKey(atele.GetProperty("door").GetString()!)) { extInLost++; continue; }
        var ad = new PlacedObject(Id("EXTAUTO:" + asrc), release)
        {
            Base = new FormLinkNullable<IPlaceableObjectGetter>(autoloadDoorCave),
            Position = ExtPos(auto.GetProperty("pos")), Rotation = Rot(auto.GetProperty("rot")),
        };
        var asc = auto.GetProperty("scale").GetSingle();
        if (Math.Abs(asc - 1f) > 1e-4) ad.Scale = asc;
        ad.MajorRecordFlagsRaw |= 0x400;
        Link(ad, atele);
        tco.Persistent.Add(ad);
        extDoorFor[asrc] = ad.FormKey;
        extLoadDoors.Add(ad);
        extIn++; extInAuto++;
    }
    if (extDoorsPath != null)
        Console.WriteLine($"exterior doors into the interiors: {extIn} made load doors (override of {wg.EditorID}), {extInLost} not" +
                          (extInClosed > 0 ? $" ({extInClosed} of them Initially Disabled in Skyrim: left closed)" : "") +
                          (extInAuto > 0 ? $"; {extInAuto} of the made ones walk-in (Starfield's AutoloadDoor_Cave)" : ""));
    foreach (var (em, ep) in extMarkers) { em.Position = ExtPos(ep); tco.Persistent.Add(em); }
    if (extMarkers.Count > 0)
        Console.WriteLine($"outdoor package spots: {extMarkers.Count} markers in {wg.EditorID}'s persistent cell");
    extMarkers.Clear();

    // ---- outdoor furniture (2026-11-13, owner: Riverwood's benches cannot be sat on, the forge is missing) ----------
    // furniture.json refs with cell "exterior" (make_skyrim_interior.py batch --exterior-furniture -> make_furniture.py):
    // the same furniture bases as indoors (model converted in this batch), each reference persistent in the world's
    // persistent cell at its Skyrim spot (ExtPos); the exterior's static copy of the same Skyrim reference (formids.json),
    // if it has one, gets an Initially Disabled override in its cell, as the doors above.
    if (furnRoot is JsonElement fre)
    {
        int extFurn = 0, extFurnNoBase = 0, extFurnOff = 0;
        var furnOff = new HashSet<FormKey>();
        foreach (var fr in fre.GetProperty("refs").EnumerateArray())
        {
            if (fr.GetProperty("cell").GetString() != "exterior") continue;
            var fbo = FurnitureBase(fr.GetProperty("base").GetString()!);
            if (fbo is not FormKey fbok) { extFurnNoBase++; continue; }
            var fsrc = fr.GetProperty("formkey").GetString()!;
            var fpo = new PlacedObject(Id("EXTFURN:" + fsrc), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(fbok),
                Position = ExtPos(fr.GetProperty("pos")), Rotation = FurnRot(fr, fre.GetProperty("bases")),
            };
            SetOwner(fpo, fr);
            var fsc = fr.GetProperty("scale").GetSingle();
            if (Math.Abs(fsc - 1f) > 1e-4) fpo.Scale = fsc;
            fpo.MajorRecordFlagsRaw |= 0x400;                                  // persistent
            tco.Persistent.Add(fpo);
            placedAll[fsrc] = fpo;
            sourceMap[fsrc] = fpo.FormKey.ToString();
            if (extIds.GetProperty("refs").TryGetProperty(fsrc, out var fid))
                furnOff.Add(new FormKey(extKey!.Value, Convert.ToUInt32(fid.GetString(), 16)));
            extFurn++;
        }
        foreach (var blk in wg.SubCells)
            foreach (var sb in blk.Items)
                foreach (var c in sb.Items)
                    foreach (var tr in c.Temporary)
                    {
                        if (!furnOff.Contains(tr.FormKey) || tr is not IPlacedObjectGetter tsg) continue;
                        var toff = (PlacedObject)tsg.DeepCopy();
                        HideExteriorStatic(toff);
                        CellOverride(blk, sb, c).Temporary.Add(toff);
                        furnOff.Remove(tr.FormKey);
                        extFurnOff++;
                    }
        foreach (var pr in wg.TopCell!.Persistent)
        {
            if (!furnOff.Contains(pr.FormKey) || pr is not IPlacedObjectGetter psg) continue;
            var poff = (PlacedObject)psg.DeepCopy();
            HideExteriorStatic(poff);
            tco.Persistent.Add(poff);
            furnOff.Remove(pr.FormKey);
            extFurnOff++;
        }
        if (extFurn + extFurnNoBase > 0)
            Console.WriteLine($"outdoor furniture: {extFurn} references in {wg.EditorID}'s persistent cell, {extFurnOff} exterior " +
                              $"statics disabled under them, {furnOff.Count} statics not found, {extFurnNoBase} with no furniture base");
    }

    // ---- outdoor items (2026-11-21, owner: "lets add items to riverwood exterior too") ------------------------------
    // items.json refs with cell "exterior" (make_skyrim_interior.py batch --exterior-items -> make_items.py): the same
    // item bases as indoors, each reference persistent in the world's persistent cell at its Skyrim spot (ExtPos, shifted
    // by the model's origin offset as indoors); the exterior's static copy of the same Skyrim reference (formids.json)
    // hidden as under the outdoor furniture.
    if (itemsRoot is JsonElement ire)
    {
        int extItems = 0, extItemsNoBase = 0, extItemsOff = 0;
        var itemOff = new HashSet<FormKey>();
        foreach (var itr in ire.GetProperty("refs").EnumerateArray())
        {
            if (itr.GetProperty("cell").GetString() != "exterior") continue;
            if (ItemBase(itr.GetProperty("base").GetString()!) is not { } eib) { extItemsNoBase++; continue; }
            var isrc = itr.GetProperty("formkey").GetString()!;
            var iscale = itr.GetProperty("scale").GetSingle();
            var irot = Rot(itr.GetProperty("rot"));
            var ipos = ExtPos(itr.GetProperty("pos"));
            var ioff = RotateOffset(eib.offset, irot, iscale);
            var ipo = new PlacedObject(Id("EXTITEM:" + isrc), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(eib.key),
                Position = new P3Float(ipos.X + ioff.X, ipos.Y + ioff.Y, ipos.Z + ioff.Z),
                Rotation = irot,
            };
            if (Math.Abs(iscale - 1f) > 1e-4) ipo.Scale = iscale;
            ipo.MajorRecordFlagsRaw |= 0x400;                                  // persistent
            if (itr.GetProperty("no_settle").GetBoolean()) ipo.MajorRecordFlagsRaw |= 0x20000000;   // Don't Havok Settle
            if (itr.GetProperty("disabled").GetBoolean()) ipo.MajorRecordFlagsRaw |= 0x800;
            tco.Persistent.Add(ipo);
            placedAll[isrc] = ipo;
            sourceMap[isrc] = ipo.FormKey.ToString();
            if (extIds.GetProperty("refs").TryGetProperty(isrc, out var iid))
                itemOff.Add(new FormKey(extKey!.Value, Convert.ToUInt32(iid.GetString(), 16)));
            extItems++;
        }
        foreach (var blk in wg.SubCells)
            foreach (var sb in blk.Items)
                foreach (var c in sb.Items)
                    foreach (var tr in c.Temporary)
                    {
                        if (!itemOff.Contains(tr.FormKey) || tr is not IPlacedObjectGetter tsg) continue;
                        var toff = (PlacedObject)tsg.DeepCopy();
                        HideExteriorStatic(toff);
                        CellOverride(blk, sb, c).Temporary.Add(toff);
                        itemOff.Remove(tr.FormKey);
                        extItemsOff++;
                    }
        foreach (var pr in wg.TopCell!.Persistent)
        {
            if (!itemOff.Contains(pr.FormKey) || pr is not IPlacedObjectGetter psg) continue;
            var poff = (PlacedObject)psg.DeepCopy();
            HideExteriorStatic(poff);
            tco.Persistent.Add(poff);
            itemOff.Remove(pr.FormKey);
            extItemsOff++;
        }
        if (extItems + extItemsNoBase > 0)
            Console.WriteLine($"outdoor items: {extItems} references in {wg.EditorID}'s persistent cell, {extItemsOff} exterior " +
                              $"statics hidden under them, {itemOff.Count} statics not found, {extItemsNoBase} with no item base");
    }

    // ---- outdoor containers (2026-12-06; containers.json "exterior": batch --exterior-containers) --------------------
    // the town's barrels, crates and sacks outdoors: our CONT (ContainerBase, the model converted in this batch) placed
    // persistent in the world's persistent cell at the Skyrim spot, with the owner and lock; the exterior's static copy
    // of the same Skyrim reference (formids.json) hidden, as under the outdoor items.
    if (contRoot is JsonElement cre && cre.TryGetProperty("exterior", out var cext) && cext.ValueKind == JsonValueKind.Object)
    {
        int extCont = 0, extContNoBase = 0, extContOff = 0;
        var contOff = new HashSet<FormKey>();
        foreach (var cr in cext.GetProperty("refs").EnumerateArray())
        {
            var csrc = cr.GetProperty("formkey").GetString()!;
            var cmodel = "meshes\\" + (cr.GetProperty("model").GetString() ?? "").TrimStart('\\');
            if (!contRefs.TryGetValue(csrc, out var cref) || ContainerBase(cref.GetProperty("base").GetString()!, cmodel) is not FormKey cbk)
            { extContNoBase++; continue; }
            var cpo = new PlacedObject(Id("EXTCONT:" + csrc), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(cbk),
                Position = ExtPos(cr.GetProperty("pos")), Rotation = Rot(cr.GetProperty("rot")),
            };
            var csc = cr.GetProperty("scale").GetSingle();
            if (Math.Abs(csc - 1f) > 1e-4) cpo.Scale = csc;
            SetOwner(cpo, cref);
            SetLock(cpo, cref);
            cpo.MajorRecordFlagsRaw |= 0x400;                                  // persistent
            tco.Persistent.Add(cpo);
            placedAll[csrc] = cpo;
            sourceMap[csrc] = cpo.FormKey.ToString();
            if (extIds.GetProperty("refs").TryGetProperty(csrc, out var cid))
                contOff.Add(new FormKey(extKey!.Value, Convert.ToUInt32(cid.GetString(), 16)));
            extCont++;
        }
        foreach (var blk in wg.SubCells)
            foreach (var sb in blk.Items)
                foreach (var c in sb.Items)
                    foreach (var tr in c.Temporary)
                    {
                        if (!contOff.Contains(tr.FormKey) || tr is not IPlacedObjectGetter tsg) continue;
                        var toff = (PlacedObject)tsg.DeepCopy();
                        HideExteriorStatic(toff);
                        CellOverride(blk, sb, c).Temporary.Add(toff);
                        contOff.Remove(tr.FormKey);
                        extContOff++;
                    }
        foreach (var pr in wg.TopCell!.Persistent)
        {
            if (!contOff.Contains(pr.FormKey) || pr is not IPlacedObjectGetter psg) continue;
            var poff = (PlacedObject)psg.DeepCopy();
            HideExteriorStatic(poff);
            tco.Persistent.Add(poff);
            contOff.Remove(pr.FormKey);
            extContOff++;
        }
        if (extCont + extContNoBase > 0)
            Console.WriteLine($"outdoor containers: {extCont} references in {wg.EditorID}'s persistent cell, {extContOff} exterior " +
                              $"statics hidden under them, {contOff.Count} statics not found, {extContNoBase} with no container base");
    }

    // ---- NPCs that start outdoors (2026-11-15; make_schedule.py: cell "exterior") ----------------------------------
    if (actorsRoot is JsonElement extActors)
    {
        var everywhere = new Dictionary<string, FormKey>();
        foreach (var kv in sourceMap) everywhere[kv.Key] = FormKey.Factory(kv.Value);
        int outdoorActors = 0;
        foreach (var ac in extActors.GetProperty("actors").EnumerateArray())
            if (ac.GetProperty("cell").GetString() == "exterior")
            {
                PlaceActor(tco, "exterior", ac, everywhere, ExtPos, exterior: true);
                outdoorActors++;
            }
        PlaceJails();                                                   // its outdoor wait marker goes out with these
        foreach (var (em, ep) in extMarkers) { em.Position = ExtPos(ep); tco.Persistent.Add(em); }
        foreach (var (ea, ep) in pendingExtActors) { ea.Position = ExtPos(ep); tco.Persistent.Add(ea); }
        if (pendingExtActors.Count > 0) Console.WriteLine($"outdoor NPCs: {pendingExtActors.Count} copies placed from interior rows start outdoors (at their posts)");
        pendingExtActors.Clear();
        if (outdoorActors > 0)
            Console.WriteLine($"outdoor NPCs: {outdoorActors} in {wg.EditorID}'s persistent cell ({extMarkers.Count} more package spots)");
        extMarkers.Clear();
    }

    // ---- turning parts (2026-11-18, owner: Riverwood's mill water wheel should spin) ---------------------------------
    // SPIN_PARTS: scripts/terrain/spin_parts.py's spin_parts.json (positions already in the exterior's frame, metres;
    // radians). Each base: a copy of the vanilla turning record "template" (its BGSAnimationGraph_Component
    // SimpleIdleLoop01 + generic rig + rotate_y01) with the part's model and bounds; each reference persistent in the
    // world's persistent cell, as the outdoor furniture. Verified 2026-11-18: the mill wheel turns (STAT 12F12F copy).
    if (Environment.GetEnvironmentVariable("SPIN_PARTS") is string spinPath && File.Exists(spinPath))
    {
        var spinRoot = JsonDocument.Parse(File.ReadAllText(spinPath)).RootElement.Clone();
        SfCache();
        var spinBases = new List<FormKey>();
        foreach (var sbj in spinRoot.GetProperty("bases").EnumerateArray())
        {
            // template: a vanilla turning STAT whose Properties (PRPS) entry, actor value 001B220E, is the graph's play
            // rate (AK_FanWall01_Blade_Lazy 1A6C70: 0.75; the Akila ceiling fans 0.1 / 0.25 / 0.5 / 0.75, wall fan 1.5,
            // _OFF 0: owner's dump 2026-11-18). "speed": our rate, written into that entry (SpinRate).
            var stid = Convert.ToUInt32(sbj.GetProperty("template").GetString(), 16);
            var sedid = sbj.GetProperty("edid").GetString()!;
            var sbb = sbj.GetProperty("bounds");
            var sbounds = new ObjectBounds
            {
                First = new P3Float(sbb[0][0].GetSingle(), sbb[0][1].GetSingle(), sbb[0][2].GetSingle()),
                Second = new P3Float(sbb[1][0].GetSingle(), sbb[1][1].GetSingle(), sbb[1][2].GetSingle()),
            };
            var stpl = sfMod!.Statics.FirstOrDefault(st => st.FormKey.ID == stid)
                       ?? throw new InvalidDataException($"spin template {stid:X6} is not a static in Starfield.esm");
            var srec = (Static)stpl.Duplicate(Id("SPINSTAT:" + sedid));
            srec.EditorID = sedid;
            srec.Model = new Model { File = sbj.GetProperty("model").GetString()! };
            srec.ObjectBounds = sbounds;
            if (sbj.TryGetProperty("speed", out var spdj) && spdj.ValueKind == JsonValueKind.Number)
                SpinRate(srec, spdj.GetSingle());
            mod.Statics.Add(srec);
            spinBases.Add(srec.FormKey);
        }
        int spinRefs = 0;
        foreach (var srj in spinRoot.GetProperty("refs").EnumerateArray())
        {
            if (srj.TryGetProperty("disabled", out var sdj) && sdj.ValueKind == JsonValueKind.True) continue;
            var sp = srj.GetProperty("pos");
            var spo = new PlacedObject(Id("SPINREF:" + srj.GetProperty("src").GetString()!), release)
            {
                Base = new FormLinkNullable<IPlaceableObjectGetter>(spinBases[srj.GetProperty("base").GetInt32()]),
                Position = new P3Float(sp[0].GetSingle(), sp[1].GetSingle(), sp[2].GetSingle()),
                Rotation = Rot(srj.GetProperty("rot")),
            };
            var ssc = srj.GetProperty("scale").GetSingle();
            if (Math.Abs(ssc - 1f) > 1e-4) spo.Scale = ssc;
            spo.MajorRecordFlagsRaw |= 0x400;                                  // persistent
            tco.Persistent.Add(spo);
            spinRefs++;
        }
        Console.WriteLine($"turning parts: {spinRefs} references of {spinBases.Count} copies of a vanilla turning static " +
                          $"in {wg.EditorID}'s persistent cell");
    }

    // ---- exterior navmeshes (2026-11-08, owner: "convert the exterior mesh"; docs/terrain/exterior-navmesh.md) -------
    // make_skyrim_navmesh.py export: Skyrim's navmeshes around a place, in the overlay frame (Skyrim units), split at the
    // 100 m Starfield cells, each piece with its Starfield cell. Each goes into an override of that exterior cell, parent
    // = the world + the cell's grid. NVNM stores the grid as Y then X (xEdit wbDefinitionsSF1 / TES5: 'Grid Y', 'Grid X')
    // and Mutagen's P2Int16 Coordinates reads the first short as X, so Coordinates = (Y, X) to write the bytes as the
    // game does (supported; make_skyrim_navmesh.py compare checks the written bytes against the cell's XCLC, and
    // navmesh_survey.py --exterior checks the order on vanilla navmeshes). Door links -> the load doors made above.
    if (extNavPath != null)
    {
        var cellAt = new Dictionary<(int, int), (IWorldspaceBlockGetter blk, IWorldspaceSubBlockGetter sb, ICellGetter c)>();
        foreach (var blk in wg.SubCells)
            foreach (var sb in blk.Items)
                foreach (var c in sb.Items)
                    if (c.Grid != null) cellAt[(c.Grid.Point.X, c.Grid.Point.Y)] = (blk, sb, c);
        var navRoot = JsonDocument.Parse(File.ReadAllText(extNavPath)).RootElement.Clone();
        var navKeys = new Dictionary<string, FormKey>();
        foreach (var n in navRoot.GetProperty("navmeshes").EnumerateArray())
        {
            var k = n.GetProperty("key").GetString()!;
            navKeys[k] = Id("EXTNAVM:" + k);
            sourceMap[k] = navKeys[k].ToString();
        }
        int navWritten = 0, navTris = 0, navNoCell = 0, navDoorsKept = 0, navDoorsLost = 0;
        var navCells = new HashSet<(int, int)>();
        foreach (var n in navRoot.GetProperty("navmeshes").EnumerateArray())
        {
            var k = n.GetProperty("key").GetString()!;
            var cxy = n.GetProperty("cell");
            int cx = cxy[0].GetInt32(), cy = cxy[1].GetInt32();
            if (!cellAt.TryGetValue((cx, cy), out var at)) { navNoCell++; continue; }   // outside the exterior's cells
            var parent = new WorldspaceNavmeshParent
            {
                Parent = new FormLink<IWorldspaceGetter>(wg.FormKey),
                Coordinates = new P2Int16((short)cy, (short)cx),
            };
            var (geo, t, dk, dl) = NavGeometry(n.GetProperty("geometry"), parent, navKeys,
                door => extDoorFor.TryGetValue(door, out var ourDoor) ? ourDoor : null);
            CellOverride(at.blk, at.sb, at.c).NavigationMeshes.Add(new NavigationMesh(navKeys[k], release) { NavmeshGeometry = geo });
            navInfos.Add((navKeys[k], geo, wg.FormKey, (short)cx, (short)cy, null));
            navWritten++; navTris += t; navDoorsKept += dk; navDoorsLost += dl;
            navCells.Add((cx, cy));
        }
        Console.WriteLine($"exterior navmeshes: {navWritten} in {navCells.Count} cells ({navTris} triangles; door links {navDoorsKept} " +
                          $"to our load doors, {navDoorsLost} to other doors dropped), {navNoCell} outside the exterior's cells");
    }
    mod.Worldspaces.Add(wo);
    if (!wo.Location.IsNull)
        foreach (var l in cellLocations.Values) l.ParentLocation.SetTo(wo.Location.FormKey);
    Console.WriteLine($"interior locations: {cellLocations.Count}, parent {(wo.Location.IsNull ? "none (the world has no location)" : wo.Location.FormKey.ToString())}");
}

int teleLinked = 0, teleLost = 0, teleOut = 0, teleOutLost = 0;
foreach (var (obj, t) in pendingTeleports)
{
    if (t.TryGetProperty("cell", out var tc) && tc.GetString() == "exterior")
    {
        if (!extDoorFor.TryGetValue(t.GetProperty("door").GetString()!, out var outDoor)) { teleOutLost++; continue; }
        obj.TeleportDestination = new TeleportDestination
        {
            Door = new FormLink<IPlacedObjectGetter>(outDoor),
            Position = ExtPos(t.GetProperty("pos")),
            Rotation = Rot(t.GetProperty("rot")),
            Flags = (TeleportDestination.Flag)t.GetProperty("flags").GetInt32(),
        };
        teleOut++;
        continue;
    }
    if (!placedAll.TryGetValue(t.GetProperty("door").GetString()!, out var dest)) { teleLost++; continue; }   // its model failed
    obj.TeleportDestination = new TeleportDestination
    {
        Door = new FormLink<IPlacedObjectGetter>(dest.FormKey),
        Position = Pos(t.GetProperty("pos")),
        Rotation = Rot(t.GetProperty("rot")),
        Flags = (TeleportDestination.Flag)t.GetProperty("flags").GetInt32(),
    };
    teleLinked++;
}
if (extDir == null && furnRoot is JsonElement freW
    && freW.GetProperty("refs").EnumerateArray().Any(x => x.GetProperty("cell").GetString() == "exterior"))
    Console.WriteLine("WARNING: outdoor furniture not placed (no EXTERIOR_DIR with EXTERIOR_DOORS / EXTERIOR_NAVMESH)");
foreach (var (pc, pl) in pendingMarkers)
    Console.WriteLine($"WARNING: {pl.Count} package spots in {pc}, a cell this build did not make: those packages point at nothing");
foreach (var (pc, pl) in pendingActors)
    Console.WriteLine($"WARNING: {pl.Count} NPC copies start in {pc}, a cell this build did not make: not placed");
if (pendingExtActors.Count > 0)
    Console.WriteLine($"WARNING: {pendingExtActors.Count} NPC copies start outdoors but this build made no exterior: not placed");
PlaceJails();                                                           // no exterior: interior markers only
if (linkMarkersPlaced + linksWritten > 0)
    Console.WriteLine($"linked references: {linkMarkersPlaced} patrol / post markers placed, {linksWritten} links written (Skyrim's XLKR, ref_links.py)");
if (extMarkers.Count > 0)
    Console.WriteLine($"WARNING: {extMarkers.Count} outdoor package spots not placed (no EXTERIOR_DIR with EXTERIOR_DOORS / EXTERIOR_NAVMESH): those packages point at nothing");
if (teleOut + teleOutLost > 0)
    Console.WriteLine($"doors out to the exterior: {teleOut} linked, {teleOutLost} not (" +
                      (extDir == null ? "no EXTERIOR_DIR / EXTERIOR_DOORS" : "its exterior door was not made a load door") + ")");
if (pendingTeleports.Count > 0)
    Console.WriteLine($"load doors: {teleLinked} linked, {teleLost} lost (destination door not placed); {loadDoorBases.Count} door models" +
                      (autoDoors > 0 ? $"; {autoDoors} walk-in (Starfield's AutoloadDoor_Cave)" : ""));

// ---- door test cell (FO4PORT_DOORTEST=<door editor id>) ------------------------------------------------------------------
// One 8x8 m vanilla platform, the converted door at the origin (facing +X like an FO4 door with no rotation), the vanilla
// Akila door 0AA24A 3 m to the side for comparison, and a COC marker 1.5 m in front of the converted door, facing it.
if (Environment.GetEnvironmentVariable("FO4PORT_DOORTEST") is string testDoor)
{
    var cell = new Cell(Id("CELL:FO4Port_DoorTest"), release) { EditorID = "FO4Port_DoorTest", Flags = Cell.Flag.IsInteriorCell };
    cell.LightingTemplate.SetTo(new FormKey(sfEsm, 0x006658));
    cell.ImageSpace.SetTo(new FormKey(sfEsm, 0x122393));
    cell.EnvironmentMap = "Data\\Textures\\cubemaps\\blackcube.dds";
    var entry = items.First(i => i.editorId == testDoor);
    var (doorKey, doorOff) = bySource[entry.source.Replace('/', '\\')];
    PlacedObject P(string key, FormKey b, P3Float pos, P3Float rot) =>
        new(Id("REFR:FO4Port_DoorTest:" + key), release) { Base = new FormLinkNullable<IPlaceableObjectGetter>(b), Position = pos, Rotation = rot };
    var zero = new P3Float(0, 0, 0);
    cell.Temporary.Add(P("floor", new FormKey(sfEsm, 0x050776), new P3Float(-2, 0, 0), zero));  // NA_Transit_PlatformA_Str08x08_01: x -2..6, top z 0
    cell.Temporary.Add(P("door", doorKey, doorOff, zero));
    cell.Temporary.Add(P("vanilla", new FormKey(sfEsm, 0x0AA24A), new P3Float(0, 3, 0), zero));
    cell.Temporary.Add(P("coc", new FormKey(sfEsm, 0x000032), new P3Float(-1.5f, 0, 0.1f), new P3Float(0, 0, (float)(Math.PI / 2))));
    cell.Temporary.Add(P("light", new FormKey(sfEsm, 0x03D38C), new P3Float(-1, 1.5f, 3), zero));
    var cid = cell.FormKey.ID;
    var block = new CellBlock { BlockNumber = (int)(cid % 10), GroupType = GroupTypeEnum.InteriorCellBlock };
    var sub = new CellSubBlock { BlockNumber = (int)((cid / 10) % 10), GroupType = GroupTypeEnum.InteriorCellSubBlock };
    sub.Cells.Add(cell);
    block.SubBlocks.Add(sub);
    mod.Cells.Records.Add(block);
    Console.WriteLine($"door test cell {cell.FormKey} with {testDoor}");
}

if (lightBases.Count > 0) Console.WriteLine($"{lightBases.Count} Starfield lights made from Skyrim lights");
foreach (var note in lightNotes) Console.WriteLine($"  light note: {note}");

// ---- pathing registration (2026-11-08; method from tes4skyrim's Skyrim findings, docs/terrain/exterior-navmesh.md) --------
// Skyrim's pathfinder only uses a navmesh that is also listed in the Navmesh Info Map (NAVI, one record in the master,
// which every plugin overrides with entries for its own navmeshes; the game merges the overrides), and a load door is
// a pathing node only with XNDP (door -> the navmesh triangle in front of it). Starfield has both (xEdit SF1; door_survey:
// 576 of 619 vanilla load doors carry XNDP). Assumed to work the same in Starfield (supported); NAVI=off skips it.
// XNDP: each load door of ours that a navmesh's door triangle names.
var doorTri = new Dictionary<FormKey, (FormKey nav, short tri)>();
foreach (var ni in navInfos)
    foreach (var dt in ni.geo.DoorTriangles)
        doorTri.TryAdd(dt.Door.FormKey, (ni.nav, dt.TriangleBeforeDoor));
int xndp = 0;
foreach (var o in placedAll.Values.Concat(extLoadDoors))
    if (o.TeleportDestination != null && doorTri.TryGetValue(o.FormKey, out var nt))
    {
        o.NavigationDoorLink = new NavigationDoorLink { NavMesh = new FormLink<INavigationMeshGetter>(nt.nav), TeleportMarkerTriangle = nt.tri };
        xndp++;
    }
if (navInfos.Count > 0) Console.WriteLine($"XNDP (door -> navmesh) on {xndp} load doors");
// NAVI: an override of Starfield.esm's NAVI (its version and precomputed pathing NVPP kept) holding one NVMI per navmesh
// of ours: flags 0, approx location = the vertices' mean, edge links = the other navmeshes its edge links name, door
// links = its door triangles' doors, no traversals / island, the pathing cell, then the unknown tail Starfield's own
// entries end with most often (navmesh_survey.py). Mutagen keeps the part after the door links as raw bytes, so the
// pathing cell's FormIDs are written by hand with the master index of the written file (second pass below).
NavigationMeshInfoMap? naviO = null;
var naviBody = new List<(NavigationMapInfo info, (FormKey nav, NavmeshGeometry geo, FormKey? world, short gx, short gy, FormKey? cell) ni)>();
byte[] naviTail = new byte[] { 0, 0, 0, 0, 0 };
if (navInfos.Count > 0 && Environment.GetEnvironmentVariable("NAVI") != "off" && sfData0 != null)
{
    using var sfm = StarfieldMod.CreateFromBinaryOverlay(Path.Combine(sfData0, "Starfield.esm"), release);
    var vn = sfm.NavigationMeshInfoMaps.FirstOrDefault();
    if (vn == null) Console.WriteLine("NAVI: Starfield.esm has none; not written");
    else
    {
        // tail after the pathing cell: navmesh_survey.py --exterior parsed Starfield.esm's 56,631 NVMI (xEdit layout):
        // 44,710 end 00 00000000 (unknown byte 0, empty array); ShatteredSpace.esm the same (22,249 of 29,270).
        // (Reading it here from Mutagen's raw Unknown matched the layout in only 748 of 20,000 and gave 0F00000000.)
        Console.WriteLine($"NAVI: vanilla {vn.FormKey} ({vn.MapInfos.Count} entries); ours end {Convert.ToHexString(naviTail)}");
        naviO = (NavigationMeshInfoMap)vn.DeepCopy();
        naviO.MapInfos.Clear();                                       // ours only: the game merges the overrides
        foreach (var ni in navInfos)
        {
            float sx = 0, sy = 0, sz = 0;
            foreach (var v in ni.geo.Vertices) { sx += v.Point.X; sy += v.Point.Y; sz += v.Point.Z; }
            int nv = Math.Max(1, ni.geo.Vertices.Count);
            var data = new byte[20];
            BitConverter.GetBytes(sx / nv).CopyTo(data, 4);
            BitConverter.GetBytes(sy / nv).CopyTo(data, 8);
            BitConverter.GetBytes(sz / nv).CopyTo(data, 12);
            var info = new NavigationMapInfo { NavigationMesh = new FormLink<INavigationMeshGetter>(ni.nav), Data = data };
            foreach (var m in ni.geo.EdgeLinks.Select(l => l.Mesh.FormKey).Where(m => m != ni.nav).Distinct().OrderBy(m => m.ID))
                info.MergedTo.Add(new FormLink<INavigationMeshGetter>(m));
            foreach (var d in ni.geo.DoorTriangles.Select(dt => dt.Door.FormKey).Distinct().OrderBy(d => d.ID))
                info.LinkedDoors.Add(new LinkedDoor { Type = 0xE48B73F3, Door = new FormLink<IPlacedObjectGetter>(d) });
            naviO.MapInfos.Add(info);
            naviBody.Add((info, ni));
        }
        mod.NavigationMeshInfoMaps.Add(naviO);
    }
}
// the raw part of each NVMI: no traversals, no island, pathing cell (FormIDs with the written file's master indices)
void FillNavi(IReadOnlyList<ModKey> masters)
{
    uint Raw(FormKey k)
    {
        int idx = k.ModKey == modKey ? masters.Count : masters.ToList().IndexOf(k.ModKey);
        if (idx < 0) throw new InvalidOperationException($"NAVI: {k.ModKey} is not a master of {modKey}");
        return ((uint)idx << 24) | (k.ID & 0xFFFFFF);
    }
    foreach (var (info, ni) in naviBody)
    {
        var u = new List<byte>();
        u.AddRange(BitConverter.GetBytes(0u));                    // traversals
        u.Add(0);                                                 // no island data
        u.AddRange(BitConverter.GetBytes(0xA5E9A03Cu));           // PathingCell
        if (ni.world is FormKey w)
        {
            u.AddRange(BitConverter.GetBytes(Raw(w)));
            u.AddRange(BitConverter.GetBytes(ni.gy));             // grid Y, then X (as in NVNM)
            u.AddRange(BitConverter.GetBytes(ni.gx));
        }
        else
        {
            u.AddRange(BitConverter.GetBytes(0u));
            u.AddRange(BitConverter.GetBytes(Raw(ni.cell!.Value)));
        }
        u.AddRange(naviTail);
        info.Unknown = u.ToArray();
    }
}
// MAST entries of a written plugin, in order (its TES4 header's subrecords)
List<ModKey> MastersOf(string file)
{
    var b = File.ReadAllBytes(file);
    var res = new List<ModKey>();
    int size = BitConverter.ToInt32(b, 4), p = 24, end = 24 + size;
    while (p + 6 <= end)
    {
        var sig = System.Text.Encoding.ASCII.GetString(b, p, 4);
        int len = BitConverter.ToUInt16(b, p + 4);
        if (sig == "MAST") res.Add(ModKey.FromNameAndExtension(System.Text.Encoding.UTF8.GetString(b, p + 6, len).TrimEnd('\0')));
        p += 6 + len;
    }
    return res;
}
if (naviO != null) FillNavi(new[] { sfEsm, extKey, planetKey }.Where(k => k != null).Select(k => k!.Value).ToList());

// the Starfield voice type of an NPC we made (its face-test record's, or a vanilla one): the voice folder's name
string? VoiceTypeEdid(FormKey npcKey)
{
    var rec = mod.Npcs.FirstOrDefault(n => n.FormKey == npcKey);
    if (rec == null || rec.Voice.IsNull) return null;
    var vk = rec.Voice.FormKey;
    foreach (var fm in faceMods.Values)
        if (fm.VoiceTypes.FirstOrDefault(x => x.FormKey == vk) is { } vt) return vt.EditorID;
    return SfCache().TryResolve<IVoiceTypeGetter>(vk, out var svt) ? svt.EditorID : null;
}
// a converted Skyrim voice line (skyrim_voice.py: <folder>\lines\<Skyrim voice type>\<INFO>_<n>.wem, + .ffxanim) copied
// to <out>\sound\voice\<our plugin>\<the NPC's Starfield voice type>\<soundId>.wem; false when it is not there
bool CopyVoice(string? folder, string? skyVt, string? skyInfo, int number, string? vtEdid, uint soundId)
{
    if (folder == null || skyVt == null || skyInfo == null || vtEdid == null) return false;
    var wem = Path.Combine(folder, "lines", skyVt, $"{Convert.ToUInt32(skyInfo, 16):X8}_{number}.wem");
    if (!File.Exists(wem)) return false;
    var vdir = Path.Combine(outDir, "sound", "voice", modKey.FileName.String.ToLowerInvariant(), vtEdid.ToLowerInvariant());
    Directory.CreateDirectory(vdir);
    File.Copy(wem, Path.Combine(vdir, $"{soundId:x8}.wem"), true);
    var lip = Path.ChangeExtension(wem, ".ffxanim");
    if (File.Exists(lip)) File.Copy(lip, Path.Combine(vdir, $"{soundId:x8}.ffxanim"), true);
    return true;
}
// vendors (VENDORS, above): each vendor's faction, alias and trade scene, once its chest and the NPC are placed
if (vendorsRoot is JsonElement vr1)
{
    var vq = new Quest(Id("QUST:S2S_Vendors"), release)
    {
        // one per plugin (FO4Port.esm's Riverwood, SkyrimWhiterun.esm's ...): the plugin in the EditorID, so two never clash
        EditorID = "S2S_Vendors_" + Path.GetFileNameWithoutExtension(modKey.FileName.String),
        // as Starfield's dialogue quests (DialogueFCAkilaCity: flags 0x10011, Start Game Enabled among them; priority 15)
        Data = new QuestData { Flags = (Quest.Flag)0x10011, Priority = 15 },
    };
    // Mutagen leaves some of a new record's lists null (2026-12-04: Quest.Aliases): each one made before use
    vq.Aliases ??= new();
    var emotion = new FormKey(sfEsm, 0x0C8670);   // the vanilla vendor answers' emotion keyword
    var vendorVoice = Environment.GetEnvironmentVariable("VENDOR_VOICE");
    uint aliasId = 0;
    foreach (var v in vr1.GetProperty("vendors").EnumerateArray())
    {
        var npc = v.GetProperty("npc").GetString()!;
        if (!placedActorRef.TryGetValue(npc, out var actorRef))
        {
            Console.WriteLine($"vendors: {npc} left out (not placed in this build)");
            continue;
        }
        var shopNotes = new List<string>();
        foreach (var shop in Shops(v))
        {
            if (!vendorChestRefs.TryGetValue(shop.chest, out var chestRef))
            {
                // a chest outside the converted interiors (Skyrim's outdoor stalls: Carlotta, Anoriath, Fralia in
                // WhiterunWorld, Eorlund at the Skyforge, Alvor in Tamriel's persistent cell): our invisible stock
                // container goes with the vendor, persistent, in the cell the vendor is placed in, 10 m under the
                // vendor's spot (Starfield's vendor containers are persistent references nobody reaches; where they
                // stand does not matter: supported hypothesis, the in-game check)
                var (acell, apos) = placedActorAt[npc];
                var oref = new PlacedObject(Id($"REFR:vendorchest:{shop.chest}"), release)
                {
                    Base = new FormLinkNullable<IPlaceableObjectGetter>(VendorContainer(shop.chest, v)),
                    Position = new P3Float(apos.X, apos.Y, apos.Z - 10f),
                };
                oref.MajorRecordFlagsRaw |= 0x400;
                acell.Persistent.Add(oref);
                vendorChestRefs[shop.chest] = chestRef = oref.FormKey;
                shopNotes.Add($"chest {shop.chest} not in a converted cell: placed under {npc}");
            }
            var fac = FactionFor(shop.faction);
            fac.Flags |= Faction.FactionFlag.Vendor;
            fac.MerchantContainer.SetTo(chestRef);
            fac.VendorValues = new VendorValues
            {
                // Skyrim's hours (Starfield's own vendors are all 0-24); the scene's time condition does the closing
                StartHour = (ushort)shop.hours[0].GetInt32(), EndHour = (ushort)shop.hours[1].GetInt32(),
                BuySellEverythingNotInList = true, BuysNonStolenItems = true,
            };
            shopNotes.Add($"{fac.EditorID} {fac.FormKey} from {chestRef}, {shop.hours[0]}-{shop.hours[1]}");
        }
        var hrs = v.TryGetProperty("hours", out var hj) ? hj : Shops(v).First().hours;
        var aid = aliasId++;
        // the vendor by its placed reference (persistent); the vanilla ones name a unique actor
        vq.Aliases.Add(new QuestReferenceAlias { ID = aid, Name = npc, ForcedReference = new FormLinkNullable<IPlacedGetter>(actorRef) });
        DialogTopic SceneTopic(string what) => new(Id($"DIAL:vendor:{npc}:{what}"), release)
        {
            EditorID = $"S2S_Vendor_{npc}_{what}", Quest = new FormLink<IQuestGetter>(vq.FormKey), Priority = 50,
            Category = DialogTopic.CategoryEnum.Scene, Subtype = DialogTopic.SubtypeEnum.CustomScene,
            SubtypeName = DialogTopic.SubtypeNameEnum.CustomScene,
        };
        var playerTopic = SceneTopic("Player");
        var pinfo = new DialogResponses(Id($"INFO:vendor:{npc}:player"), release) { Flags = new DialogResponseFlags() };
        pinfo.Responses.Add(new DialogResponse { ResponseText = v.GetProperty("player_line").GetString()! });
        playerTopic.Responses.Add(pinfo);
        var npcTopic = SceneTopic("Trade");
        int li = 0;
        var vtEdid = npcRecordFor.TryGetValue(npc, out var npcKey) ? VoiceTypeEdid(npcKey) : null;
        var skyVt = v.TryGetProperty("skyrim_voice_type", out var svj) ? svj.GetString() : null;
        int voiced = 0;
        foreach (var line in v.GetProperty("response_lines").EnumerateArray())
        {
            var text = line.ValueKind == JsonValueKind.String ? line.GetString()! : line.GetProperty("text").GetString()!;
            var skyInfo = line.ValueKind == JsonValueKind.Object && line.TryGetProperty("skyrim_info", out var sij) ? sij.GetString() : null;
            var ninfo = new DialogResponses(Id($"INFO:vendor:{npc}:{li++}"), release)
            {
                Flags = new DialogResponseFlags { Flags = 2 },   // random, as the vanilla answers
                VirtualMachineAdapter = new DialogResponsesAdapter { Version = 6, ObjectFormat = 2 },
            };
            ninfo.VirtualMachineAdapter.Scripts.Add(new ScriptEntry { Name = "VendorInfoScript", Flags = ScriptEntry.Flag.Local });
            var resp = new DialogResponse { ResponseText = text, Emotion = new FormLink<IKeywordGetter>(emotion) };
            var soundId = ninfo.FormKey.ID & 0xFFFFFF;
            if (CopyVoice(vendorVoice, skyVt, skyInfo, 1, vtEdid, soundId))
            {
                resp.WEMFile = soundId;
                voiced++;
            }
            ninfo.Responses.Add(resp);
            npcTopic.Responses.Add(ninfo);
        }
        // the last random answer: Random End too (flags 0x22), as the vanilla vendor answers
        if (npcTopic.Responses.Count > 0) npcTopic.Responses[^1].Flags = new DialogResponseFlags { Flags = 0x22 };
        vq.DialogTopics.Add(playerTopic);
        vq.DialogTopics.Add(npcTopic);
        var sc = new Scene(Id($"SCEN:vendor:{npc}"), release)
        {
            EditorID = $"S2S_Vendor_{npc}_TL01", Flags = (Scene.Flag)0x2814,
            Quest = new FormLinkNullable<IQuestGetter>(vq.FormKey), LastActionIndex = 2,
        };
        sc.Actions ??= new();
        sc.Phases.Add(new ScenePhase { Name = "", EditorWidth = 500 });
        sc.Phases.Add(new ScenePhase { Name = "", EditorWidth = 500 });
        sc.Actors.Add(new SceneActor { ID = aid, Flags = SceneActor.Flag.NoCommandState, BehaviorFlags = (SceneActor.BehaviorFlag)266 });
        sc.Actors.Add(new SceneActor { ID = 0xFFFFFFFE, Flags = SceneActor.Flag.NoCommandState, BehaviorFlags = (SceneActor.BehaviorFlag)266 });
        var playerAct = new DialogueSceneAction
        {
            Topic = new FormLinkNullable<IDialogTopicGetter>(playerTopic.FormKey), LoopingMax = 10, LoopingMin = 1, Name = "",
            AliasID = -2, Index = 1, Flags = 0, StartPhase = 0, EndPhase = 0, HNAM = new HeadTracking(),
        };
        (playerAct.HNAM.Aliases ??= new()).Add((int)aid);
        sc.Actions.Add(playerAct);
        sc.Actions.Add(new DialogueSceneAction
        {
            Topic = new FormLinkNullable<IDialogTopicGetter>(npcTopic.FormKey), LoopingMax = 10, LoopingMin = 1, Name = "",
            AliasID = (int)aid, Index = 2, Flags = 0, StartPhase = 1, EndPhase = 1, HNAM = new HeadTracking(),
        });
        sc.Conditions.Add(new ConditionFloat
        {
            CompareOperator = CompareOperator.EqualTo, ComparisonValue = 1,
            Data = new GetIsAliasRefConditionData { FirstParameter = (int)aid, RunOnType = Condition.RunOnType.Subject },
        });
        sc.Conditions.AddRange(OpenHours(hrs[0].GetInt32(), hrs[1].GetInt32()));
        vq.Scenes.Add(sc);
        Console.WriteLine($"vendors: {npc}: {string.Join("; ", shopNotes)}; open {hrs[0]}-{hrs[1]}; " +
                          $"scene {sc.EditorID} {sc.FormKey}: \"{v.GetProperty("player_line").GetString()}\"; " +
                          $"{npcTopic.Responses.Count} answers, {voiced} voiced (voice type {vtEdid ?? "none"}{(vendorVoice == null ? ", no VENDOR_VOICE" : "")})");
    }
    if (vq.Scenes.Count > 0) mod.Quests.Add(vq);
}
// ---- small talk (2026-12-04, owner: "add the actual dialogue menu to NPCs, nothing tied to quests but generic ones",
// "Yes, one NPC first"; docs/npc/small-talk.md). TALK = scripts/npc/small_talk.py's JSON: per NPC its plain Skyrim
// questions (top-level branches of the town dialogue quests, no follow-up choice), each built as the vendors' trade line
// is (a scene in S2S_Talk_<plugin>: flags 0x2814, GetIsAliasRef the NPC, the player's line, then the NPC's answer) without
// VendorInfoScript. An answer is one INFO with Skyrim's responses in order (Adrianne: four lines). Each line its own
// voice file, as Starfield's: in Starfield.esm all 11,564 multi-response INFOs have a distinct TRDA sound ID per
// response, none equal to the INFO's FormID (verified 2026-12-04); ours: the INFO's for the first line, a FormID of
// this plugin's (Id "VOICE:...", no record) for each further one. TALK_VOICE: small_talk.py --voice-out's folder.
var talkPath = Environment.GetEnvironmentVariable("TALK");
if (talkPath != null)
{
    var talkRoot = JsonDocument.Parse(File.ReadAllText(talkPath)).RootElement;
    var talkVoice = Environment.GetEnvironmentVariable("TALK_VOICE");
    var tq = new Quest(Id("QUST:S2S_Talk"), release)
    {
        EditorID = "S2S_Talk_" + Path.GetFileNameWithoutExtension(modKey.FileName.String),
        Data = new QuestData { Flags = (Quest.Flag)0x10011, Priority = 15 },   // as the vendors' (DialogueFCAkilaCity)
    };
    tq.Aliases ??= new();
    var talkEmotion = new FormKey(sfEsm, 0x0C8670);
    uint taid = 0;
    foreach (var t in talkRoot.GetProperty("talk").EnumerateArray())
    {
        var npc = t.GetProperty("npc").GetString()!;
        if (!placedActorRef.TryGetValue(npc, out var actorRef))
        {
            Console.WriteLine($"talk: {npc} left out (not placed in this build)");
            continue;
        }
        var aid = taid++;
        tq.Aliases.Add(new QuestReferenceAlias { ID = aid, Name = npc, ForcedReference = new FormLinkNullable<IPlacedGetter>(actorRef) });
        var vtEdid = npcRecordFor.TryGetValue(npc, out var npcKey) ? VoiceTypeEdid(npcKey) : null;
        var skyVt = t.GetProperty("skyrim_voice_type").GetString();
        foreach (var x in t.GetProperty("topics").EnumerateArray())
        {
            var key = x.GetProperty("skyrim_topic").GetString()!;
            DialogTopic SceneTopic(string what) => new(Id($"DIAL:talk:{npc}:{key}:{what}"), release)
            {
                EditorID = $"S2S_Talk_{npc}_{key}_{what}", Quest = new FormLink<IQuestGetter>(tq.FormKey), Priority = 50,
                Category = DialogTopic.CategoryEnum.Scene, Subtype = DialogTopic.SubtypeEnum.CustomScene,
                SubtypeName = DialogTopic.SubtypeNameEnum.CustomScene,
            };
            var playerTopic = SceneTopic("Player");
            var pinfo = new DialogResponses(Id($"INFO:talk:{npc}:{key}:player"), release) { Flags = new DialogResponseFlags() };
            pinfo.Responses.Add(new DialogResponse { ResponseText = x.GetProperty("player_line").GetString()! });
            playerTopic.Responses.Add(pinfo);
            var npcTopic = SceneTopic("Answer");
            int lines = 0, voiced = 0;
            foreach (var an in x.GetProperty("answers").EnumerateArray())
            {
                var skyInfo = an.GetProperty("skyrim_info").GetString()!;
                var ninfo = new DialogResponses(Id($"INFO:talk:{npc}:{key}:{skyInfo}"), release)
                {
                    Flags = new DialogResponseFlags { Flags = 2 },   // random among the answers, as the vendors'
                };
                int li = 0;
                foreach (var ln in an.GetProperty("lines").EnumerateArray())
                {
                    var n = ln.GetProperty("number").GetInt32();
                    var soundId = li++ == 0 ? ninfo.FormKey.ID & 0xFFFFFF : Id($"VOICE:talk:{npc}:{skyInfo}:{n}").ID & 0xFFFFFF;
                    var resp = new DialogResponse { ResponseText = ln.GetProperty("text").GetString()!, Emotion = new FormLink<IKeywordGetter>(talkEmotion) };
                    if (CopyVoice(talkVoice, skyVt, skyInfo, n, vtEdid, soundId)) { resp.WEMFile = soundId; voiced++; }
                    ninfo.Responses.Add(resp);
                    lines++;
                }
                npcTopic.Responses.Add(ninfo);
            }
            if (npcTopic.Responses.Count > 0) npcTopic.Responses[^1].Flags = new DialogResponseFlags { Flags = 0x22 };
            tq.DialogTopics.Add(playerTopic);
            tq.DialogTopics.Add(npcTopic);
            var sc = new Scene(Id($"SCEN:talk:{npc}:{key}"), release)
            {
                EditorID = $"S2S_Talk_{npc}_{key}", Flags = (Scene.Flag)0x2814,
                Quest = new FormLinkNullable<IQuestGetter>(tq.FormKey), LastActionIndex = 2,
            };
            sc.Actions ??= new();
            sc.Phases.Add(new ScenePhase { Name = "", EditorWidth = 500 });
            sc.Phases.Add(new ScenePhase { Name = "", EditorWidth = 500 });
            sc.Actors.Add(new SceneActor { ID = aid, Flags = SceneActor.Flag.NoCommandState, BehaviorFlags = (SceneActor.BehaviorFlag)266 });
            sc.Actors.Add(new SceneActor { ID = 0xFFFFFFFE, Flags = SceneActor.Flag.NoCommandState, BehaviorFlags = (SceneActor.BehaviorFlag)266 });
            var playerAct = new DialogueSceneAction
            {
                Topic = new FormLinkNullable<IDialogTopicGetter>(playerTopic.FormKey), LoopingMax = 10, LoopingMin = 1, Name = "",
                AliasID = -2, Index = 1, Flags = 0, StartPhase = 0, EndPhase = 0, HNAM = new HeadTracking(),
            };
            (playerAct.HNAM.Aliases ??= new()).Add((int)aid);
            sc.Actions.Add(playerAct);
            sc.Actions.Add(new DialogueSceneAction
            {
                Topic = new FormLinkNullable<IDialogTopicGetter>(npcTopic.FormKey), LoopingMax = 10, LoopingMin = 1, Name = "",
                AliasID = (int)aid, Index = 2, Flags = 0, StartPhase = 1, EndPhase = 1, HNAM = new HeadTracking(),
            });
            sc.Conditions.Add(new ConditionFloat
            {
                CompareOperator = CompareOperator.EqualTo, ComparisonValue = 1,
                Data = new GetIsAliasRefConditionData { FirstParameter = (int)aid, RunOnType = Condition.RunOnType.Subject },
            });
            tq.Scenes.Add(sc);
            Console.WriteLine($"talk: {npc}: \"{x.GetProperty("player_line").GetString()}\" -> scene {sc.EditorID} {sc.FormKey}, " +
                              $"{npcTopic.Responses.Count} answers, {lines} lines, {voiced} voiced (voice type {vtEdid ?? "none"}{(talkVoice == null ? ", no TALK_VOICE" : "")})");
        }
    }
    if (tq.Scenes.Count > 0) mod.Quests.Add(tq);
}
// The shop's hours as scene conditions (2026-12-04, owner: "adjust for open and close hours"): Skyrim offers the trade
// line only while GetOffersServicesNow (the faction's VENV hours and place) holds; Starfield's vendors are all open 0-24
// (146 vendor factions in Starfield.esm, two at 0-0) and only 5 of its scenes use GetOffersServicesNow, so the hours are
// spelled out with GetCurrentTime (game hour): start <= hour < end, or past midnight (start > end) hour >= start OR
// hour < end. 0-24 needs none.
static List<Condition> OpenHours(int start, int end)
{
    var cs = new List<Condition>();
    if (start == 0 && end >= 24) return cs;
    ConditionFloat Hour(CompareOperator op, int h) => new()
    {
        CompareOperator = op, ComparisonValue = h,
        Data = new GetCurrentTimeConditionData { RunOnType = Condition.RunOnType.Subject },
    };
    if (start <= end)
    {
        if (start > 0) cs.Add(Hour(CompareOperator.GreaterThanOrEqualTo, start));
        if (end < 24) cs.Add(Hour(CompareOperator.LessThan, end));
    }
    else
    {
        var a = Hour(CompareOperator.GreaterThanOrEqualTo, start);
        a.Flags |= Condition.Flag.OR;
        cs.Add(a);
        cs.Add(Hour(CompareOperator.LessThan, end));
    }
    return cs;
}
// owner factions' members (2026-11-30): each placed NPC joins the furniture-owning factions it is in in Skyrim
// (make_schedule.py "factions"), at its Skyrim rank
if (actorsRoot is JsonElement actorsForFactions && ownerFactions.Count > 0)
{
    int joined = 0;
    foreach (var a in actorsForFactions.GetProperty("actors").EnumerateArray())
    {
        if (!a.TryGetProperty("factions", out var fl) || !npcRecordFor.TryGetValue(a.GetProperty("skyrim").GetString()!, out var nk))
            continue;
        var placedNpc = mod.Npcs.FirstOrDefault(n => n.FormKey == nk);
        if (placedNpc == null) continue;
        foreach (var fj in fl.EnumerateArray())
            if (ownerFactions.TryGetValue(fj.GetProperty("skyrim").GetString()!, out var ofc)
                && !placedNpc.Factions.Any(x => x.Faction.FormKey == ofc.FormKey))
            {
                placedNpc.Factions.Add(new RankPlacement { Faction = new FormLink<IFactionGetter>(ofc.FormKey), Rank = (sbyte)fj.GetProperty("rank").GetInt32() });
                joined++;
            }
    }
    Console.WriteLine($"furniture owners: {ownedByNpc} references owned by an NPC, {ownedByFaction} by {ownerFactions.Count} factions " +
                      $"({joined} memberships added), {ownerNotPlaced} owned by NPCs not placed (left unowned)");
}
mod.ModHeader.Stats.NextFormID = next;
var path = Path.Combine(outDir, modKey.FileName);
var sfData = Environment.GetEnvironmentVariable("STARFIELD_DATA") ?? throw new InvalidOperationException("set STARFIELD_DATA to the Starfield Data folder");
var loadOrder = new[] { (ModKey?)sfEsm, extKey, planetKey }.Where(k => k != null).Select(k => k!.Value)
    .Concat(extraMasters).Concat(animMasters).Distinct().ToArray();
var knownMasters = loadOrder.Select(k => new KeyedMasterStyle(k, MasterStyle.Full)).ToArray();
void WriteMod()
{
    if (extKey == null && extraMasters.Count == 0 && animMasters.Count == 0)
        mod.BeginWrite.ToPath(path).WithLoadOrderFromHeaderMasters().WithDataFolder(sfData)
            .WithKnownMasters(knownMasters).Write();
    else
        // with the exterior overrides: the masters' load order given (as TerrainOverlays writes its planet plugin); the
        // header-master route only knew Starfield.esm and threw on the exterior plugin's records
        // the face-test plugins live in MO2's mods folder, not Data: their load order is given, not read from Data
        mod.BeginWrite.ToPath(path).WithLoadOrder(loadOrder)
            .WithKnownMasters(knownMasters).Write();
}
WriteMod();
if (naviO != null)
{
    // second pass: the NVMI pathing cells with the master indices the written file really has
    var written = MastersOf(path);
    FillNavi(written);
    WriteMod();
    Console.WriteLine($"NAVI override: {naviBody.Count} navmeshes registered (masters {string.Join(", ", written)})");
}
File.WriteAllText(mapPath, JsonSerializer.Serialize(ids.OrderBy(kv => kv.Value).ToDictionary(kv => kv.Key, kv => kv.Value),
    new JsonSerializerOptions { WriteIndented = true }));
File.WriteAllText(Path.Combine(outDir, "source_map.json"), JsonSerializer.Serialize(sourceMap, new JsonSerializerOptions { WriteIndented = true }));
foreach (var fnote in furnNotes) Console.WriteLine("furniture: " + fnote);
foreach (var inote in itemNotes) Console.WriteLine("items: " + inote);
foreach (var cnote in contNotes) Console.WriteLine("containers: " + cnote);
if (contRoot != null)
    Console.WriteLine($"containers: {contBases.Count(kv => kv.Value != null)} CONT bases, {contPlaced} indoor references (+ outdoor above), " +
                      $"{contStocked} bases with Skyrim's contents{(itemsRoot == null ? " (no ITEMS: all empty)" : "")}, {contLocked} locked");
Console.WriteLine(soundsCleared.Count > 0 ? "looping sounds removed from copies of: " + string.Join(", ", soundsCleared)
                                         : "looping sounds: none on the copied lights / furniture");
Console.WriteLine($"wrote {path} ({new FileInfo(path).Length:N0} bytes); {ids.Count} stable FormIDs in {mapPath}; source_map.json");

// The play rate of a turning part (2026-11-18): the first Properties (PRPS) entry of a record copied from a vanilla
// turning STAT, set by reflection so it does not depend on Mutagen's member types (layout in Starfield.esm, verified
// on the owner's dump: actor value 001B220E, float rate, 0).
static void SpinRate(object rec, float rate)
{
    var props = rec.GetType().GetProperty("Properties")
                ?? throw new InvalidDataException($"{rec.GetType().Name} has no Properties in this Mutagen");
    var plist = props.GetValue(rec) as System.Collections.IList;
    if (plist == null || plist.Count == 0)
        throw new InvalidDataException("the spin template has no Properties (PRPS) entry to set the rate in");
    var p0 = plist[0]!;
    var vp = p0.GetType().GetProperty("Value") ?? throw new InvalidDataException("ObjectProperty has no Value");
    vp.SetValue(p0, Convert.ChangeType(rate, vp.PropertyType, System.Globalization.CultureInfo.InvariantCulture));
}
