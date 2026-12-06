r"""Test (2026-12-06): which layer the snow materials draw at distance. Every snow material (snow_bake.py,
convert_material.build_snow_mat: a clone of vanilla CaveSmoothSnow01) carries LevelOfDetailSettings
MostSignificantLayer MATERIAL_LAYER_1 (the snow layer) from its template; the snow rocks draw black from afar and right
up close (owner). This sets it to --layer 0 (our object's own maps) or back to 1 in the staged exterior's
materials\skyrim\snow\**\*.mat, text in place (nothing else in the files changes). Reinstall afterwards
(tools/owner/snow_lod_layer.ps1). A later snow_bake.ps1 run copies its own materials again (layer 1).

    python -I scripts\terrain\snow_lod_layer.py --staging C:\Modding\staging\skyrim_all --layer 0|1
"""
import argparse
import os
import re
import sys

KEY = re.compile(r'("MostSignificantLayer"\s*:\s*")MATERIAL_LAYER_(\d)(")')


def set_layer(text: str, layer: int) -> tuple:
    """(new text, number of settings found)."""
    n = len(KEY.findall(text))
    return KEY.sub(lambda m: f"{m.group(1)}MATERIAL_LAYER_{layer}{m.group(3)}", text), n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staging", required=True)
    ap.add_argument("--layer", type=int, choices=(0, 1), required=True)
    a = ap.parse_args(argv)
    root = os.path.join(a.staging, "Data", "materials", "skyrim", "snow")
    files = changed = missing = 0
    for d, _sub, names in os.walk(root):
        for fn in names:
            if not fn.lower().endswith(".mat"):
                continue
            p = os.path.join(d, fn)
            with open(p, encoding="utf-8-sig", newline="") as f:
                text = f.read()
            new, n = set_layer(text, a.layer)
            files += 1
            missing += n == 0
            if new != text:
                os.remove(p)                       # staging files may be hard links: never write through one
                with open(p, "w", encoding="utf-8", newline="") as f:
                    f.write(new)
                changed += 1
    print(f"{files:,} snow materials, {changed:,} set to MATERIAL_LAYER_{a.layer}"
          + (f", {missing} without the setting" if missing else ""))
    return 0 if files else 1


if __name__ == "__main__":
    sys.exit(main())
