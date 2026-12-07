r"""Test (2026-12-07): snow rocks glossy black from afar, normal near (owner; console click 0A00B486 =
SKY_RockCliff04SnowLight_T6_6). Vanilla CaveSmoothSnow01, the template of every snow material, names a distant
one-layer material (CaveSmoothSnow01_VeryLow: its snow layer only); build_snow_mat dropped it, so far away the engine
has no material to switch to. This puts it back in the staged exterior's materials\skyrim\snow\**\*.mat
(convert_material.add_lod_material): from afar the snow objects draw their snow layer (Skyrim's Snow01), as vanilla's
cave snow does (owner chose "snow look").

    apply    backs the snow materials up once (<staging>\snow_mat_backup_before_lod), then adds the far material to
             each one that lacks it
    restore  copies the backed-up materials back

    python -I scripts\terrain\snow_lod_material.py apply|restore --staging C:\Modding\staging\skyrim_all ^
        --content-resources D:\SteamLibrary\steamapps\common\Starfield\Tools\ContentResources.zip
Reinstall afterwards (tools/owner/snow_lod_material.ps1 does both). Result: fixed in game (owner, 2026-12-07);
build_snow_mat now adds the far material itself, so later snow_bake runs need no patch.
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

from fo4sf import convert_material as cm  # noqa: E402

BACKUP_DIR = "snow_mat_backup_before_lod"


def snow_mats(data: str) -> list:
    root = os.path.join(data, "materials", "skyrim", "snow")
    return sorted(os.path.relpath(os.path.join(d, fn), data) for d, _s, names in os.walk(root)
                  for fn in names if fn.lower().endswith(".mat"))


def put(dst: str, text: str):
    if os.path.exists(dst):                    # staging files may be hard links: never write through one
        os.remove(dst)
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def patched(text: str, template: dict) -> str:
    """The material's text with the far material added (unchanged if it has one)."""
    mat = json.loads(text.lstrip("\ufeff"))
    return cm.dump_mat(mat) if cm.add_lod_material(mat, template) else text


def cmd_apply(a):
    data = os.path.join(a.staging, "Data")
    backup = os.path.join(a.staging, BACKUP_DIR)
    files = snow_mats(data)
    if not files:
        sys.exit(f"no snow materials under {data}")
    if not os.path.isdir(backup):
        for rel in files:
            dst = os.path.join(backup, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(data, rel), dst)
        print(f"backed up {len(files):,} snow materials to {backup}")
    template = cm.read_template_path(a.content_resources, cm.SNOW_TEMPLATE_MAT)
    changed = 0
    for rel in files:
        p = os.path.join(data, rel)
        with open(p, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        new = patched(text, template)
        if new != text:
            put(p, new)
            changed += 1
    print(f"{len(files):,} snow materials, far material added to {changed:,}")


def cmd_restore(a):
    data = os.path.join(a.staging, "Data")
    backup = os.path.join(a.staging, BACKUP_DIR)
    if not os.path.isdir(backup):
        sys.exit(f"no backup {backup}: nothing to restore")
    n = 0
    for rel in snow_mats(backup):
        with open(os.path.join(backup, rel), encoding="utf-8", newline="") as f:
            b = f.read()
        dst = os.path.join(data, rel)
        if not os.path.exists(dst) or open(dst, encoding="utf-8", newline="").read() != b:
            put(dst, b)
            n += 1
    print(f"restored {n:,} snow materials from {backup}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("apply", "restore"))
    ap.add_argument("--staging", required=True)
    ap.add_argument("--content-resources",
                    default=r"D:\SteamLibrary\steamapps\common\Starfield\Tools\ContentResources.zip")
    a = ap.parse_args(argv)
    (cmd_apply if a.cmd == "apply" else cmd_restore)(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
