"""Out-of-game skin preview: an NPC's face, body and hands textures on Starfield's own meshes, side by side under one
light, with each texture's skin colour as a swatch (2026-11-30, owner: "is there a way for us to look OUT of game at
the textures and how they're shaded next to each other" - after a 20-minute rebuild showed Jenassa's hands bluer than
her face).

What it shows: the colours the game is given (each texture, its skin pixels' median: adult_paint.skin_mask), drawn
with plain Lambert shading. What it cannot show: Starfield's skin shader (subsurface, material settings) and the game's
lighting / exposure - textures that match here and still differ in game point at the shader.

  python -I scripts\\npc\\skin_preview.py --mod "<MO2 mods>\\S2S Face Test" --starfield-data "<Starfield>\\Data"
      --texconv C:\\Modding\\tools\\texconv.exe --out C:\\Modding\\work\\s2s\\skin_preview.png
      [--npc HirelingJenassa ...] [--compare <folder>: the same paths under another folder, drawn as a second row]

Per NPC (default: those with a tone of their own, faces.json race.skin.own_tone): the face is its baked face colour
(textures/actors/character/facecustomization/S2SFaceTest.esm/<id>_color.dds: what the game draws on an own head with
its skin layer), body / hands its tone textures (textures/s2s/faces/tones/<edid>_{body,hands}_color.dds).
"""
import argparse
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in ("src", os.path.join("scripts", "npc"), os.path.join("scripts", "armor")):
    if os.path.join(ROOT, p) not in sys.path:
        sys.path.insert(0, os.path.join(ROOT, p))

from fo4sf import facefit, facepreview, sfmesh  # noqa: E402

PANEL = 300
LIGHT = np.array([0.35, -0.8, 0.45])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


from adult_paint import body_mesh, hands_mesh, mesh_uv, sample, skin_uvs  # noqa: E402,F401


def draw(pts, tris, colour, yaw):
    """A panel: the mesh seen after turning by yaw, its vertex colours times Lambert light (with some ambient)."""
    n = facepreview.vertex_normals(pts, tris)
    _p, r = facepreview._view(pts, yaw)
    nn = n @ r.T
    nn = np.where((nn[:, 1] < 0)[:, None], -nn, nn)
    shade = 0.35 + 0.65 * np.clip(nn @ np.array([LIGHT[0], abs(LIGHT[1]), LIGHT[2]]), 0, 1)
    p, _r = facepreview._view(pts, yaw)
    lo, hi = p.min(0), p.max(0)
    span = max(hi[0] - lo[0], hi[2] - lo[2]) * 1.05
    cx, cz = (hi[0] + lo[0]) / 2, (hi[2] + lo[2]) / 2
    bounds = ((cx - span / 2, cx + span / 2), (cz - span / 2, cz + span / 2))
    return facepreview.render(pts, tris, PANEL, yaw, bounds, color=np.clip(colour * shade[:, None], 0, 255))


def swatch(rgb, label):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (PANEL // 2, PANEL), tuple(int(v) for v in rgb))
    d = ImageDraw.Draw(img)
    d.rectangle([0, PANEL - 34, PANEL // 2, PANEL], fill=(0, 0, 0))
    d.text((4, PANEL - 32), label, fill=(255, 255, 255))
    d.text((4, PANEL - 18), str(tuple(int(v) for v in rgb)), fill=(255, 255, 255))
    return np.asarray(img)


def npc_textures(folder, row):
    """{part: path} of an NPC's face (baked colour), body and hands textures under folder."""
    fid = int(row["test_npc"]["form_id"], 16) & 0xFFFFFF
    t = os.path.join(folder, "textures")
    return {"face": os.path.join(t, "actors", "character", "facecustomization", "S2SFaceTest.esm", f"{fid:08x}_color.dds"),
            "body": os.path.join(t, "s2s", "faces", "tones", f"{row['edid'].lower()}_body_color.dds"),
            "hands": os.path.join(t, "s2s", "faces", "tones", f"{row['edid'].lower()}_hands_color.dds")}


def row_image(meshes, textures, label, texconv):
    """One row: face / body / hands front and back, then the three skin swatches."""
    import adult_paint
    import race_heads
    panels, swatches = [], []
    for part in ("face", "body", "hands"):
        with open(textures[part], "rb") as fh:
            tex = race_heads.decode_any_dds(fh.read(), texconv)
        pts, tris, uv = meshes[part]
        col = sample(tex, uv)
        panels += [draw(pts, tris, col, 0), draw(pts, tris, col, 180)]
        # the swatch: the median of what the mesh draws where it is skin (adult_paint.skin_uvs: a saturation test
        # misses grey elf skin) - the measure adult_paint matches the parts by
        swatches.append(swatch(np.median(sample(tex, skin_uvs({part: meshes[part]})[part]), axis=0),
                               f"{label} {part}"))
    return np.concatenate(panels + swatches, axis=1)


def main(argv=None):
    from PIL import Image
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mod", required=True, help="the face plugin's mod folder (faces.json, textures/)")
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--texconv", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--npc", action="append", default=[])
    ap.add_argument("--compare", default="", help="a folder with the same texture paths: a second row per NPC")
    a = ap.parse_args(argv)
    with open(os.path.join(a.mod, "faces.json"), encoding="utf-8") as fh:
        rows = json.load(fh)["npcs"]
    want = {n.lower() for n in a.npc}
    rows = [r for r in rows if (r["edid"].lower() in want) if want] if want else \
        [r for r in rows if isinstance(((r.get("race") or {}).get("skin") or {}).get("own_tone"), dict)]
    meshes_by_sex, out_rows = {}, []
    for r in rows:
        female = bool(r.get("female"))
        if female not in meshes_by_sex:
            meshes_by_sex[female] = {"body": mesh_uv(body_mesh(a.starfield_data, female)),
                                     "hands": mesh_uv(hands_mesh(a.starfield_data, female))}
        head_rel = next(f for f in r["own_head"]["files"] if f.endswith(".mesh"))
        with open(os.path.join(a.mod, *head_rel.split("/")), "rb") as fh:
            head = mesh_uv(sfmesh.parse(fh.read()))
        meshes = dict(meshes_by_sex[female], face=head)
        out_rows.append(row_image(meshes, npc_textures(a.mod, r), f"{r['edid']} installed", a.texconv))
        if a.compare:
            out_rows.append(row_image(meshes, npc_textures(a.compare, r), f"{r['edid']} new", a.texconv))
        print(f"  {r['edid']}")
    img = np.concatenate(out_rows, axis=0)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    Image.fromarray(img).save(a.out)
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
