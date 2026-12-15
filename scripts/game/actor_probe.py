"""In-game test probe: a small plugin that attaches S2S_ActorProbe.psc to creatures, so the game logs what they do.

    python -I scripts\\game\\actor_probe.py --plugin "<mod>\\S2SCreatures.esm" --npc S2S_Dragon
        --starfield "<Starfield>" --work <work folder> --out <probe mod folder>

Writes <out>\\S2SProbe.esm (masters Starfield.esm + the plugin; an override of each NPC_ named, its VMAD the probe
script) and <out>\\Scripts\\S2S_ActorProbe.pex. In game (Papyrus logging on) the Papyrus log gets "S2SProbe" lines:
every 0.25 s the creature's position, distance and height to the player, flying, combat state and target; every
animation event of the probe's list the graph sends (FireSingleStart_Mouth1, WeaponFire, ...). Instead of chasing the
creature with screenshots: what the AI asked for and where it was, by time. A test tool only, never shipped with a
build; the creature plugin stays as built. Read the log back with --read <Papyrus.0.log>.
"""
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "..", "src"))

from fo4sf import sfplugin  # noqa: E402

SCRIPT = "S2S_ActorProbe"


def vmad(script: str) -> bytes:
    """Starfield's VMAD of one script without properties: version 6, object format 2 (as Starfield.esm's NPC_
    COM_CoraCoe 0000D653: 0600 0200 0100 + name + flags 0 + 0 properties, verified 2026-12-15)."""
    name = script.encode("latin-1")
    return struct.pack("<HHH", 6, 2, 1) + struct.pack("<H", len(name)) + name + b"\0" + struct.pack("<H", 0)


def probe_records(recs, names):
    """Overrides of the NPC_ records named (EDIDs, case ignored), each with the probe's VMAD right after its EDID
    (where Starfield.esm's NPC_ have it); a VMAD of their own is replaced (the probe is a test, not a build)."""
    want = {n.lower() for n in names}
    out = []
    for typ, header, subs, fid in recs:
        if typ != b"NPC_" or sfplugin.edid(subs).lower() not in want:
            continue
        body = [(s, d) for s, d in subs if s != b"VMAD"]
        at = next(i for i, (s, _d) in enumerate(body) if s == b"EDID") + 1
        out.append((typ, header, body[:at] + [(b"VMAD", vmad(SCRIPT))] + body[at:], fid))
    missing = want - {sfplugin.edid(s).lower() for _t, _h, s, _f in out}
    if missing:
        raise ValueError(f"no NPC_ named {sorted(missing)} in the plugin")
    return out


def build(plugin: str, names, info) -> bytes:
    """S2SProbe.esm: masters Starfield.esm and the plugin, which has Starfield.esm as its only master, so its
    FormIDs (00 Starfield, 01 its own) mean the same in the probe."""
    with open(plugin, "rb") as fh:
        head = fh.read(4096)
    masters = re.findall(rb"MAST..([^\0]+)\0", head)
    if [m.lower() for m in masters] != [b"starfield.esm"]:
        raise ValueError(f"{plugin}: masters {masters}, the probe expects Starfield.esm only")
    return sfplugin.build(probe_records(sfplugin.records(plugin, [b"NPC_"]), names), info, author="S2S probe",
                          masters=("Starfield.esm", os.path.basename(plugin)))


def compile_script(starfield: str, work: str, out: str) -> str:
    tool = os.path.join(starfield, "Tools", "Papyrus Compiler", "PapyrusCompiler.exe")
    base = os.path.join(starfield, "Data", "Scripts", "Source")
    flags = os.path.join(base, "Starfield_Papyrus_Flags.flg")
    src = os.path.join(work, "src")
    os.makedirs(src, exist_ok=True)
    shutil.copyfile(os.path.join(HERE, SCRIPT + ".psc"), os.path.join(src, SCRIPT + ".psc"))
    pex = os.path.join(out, "Scripts")
    os.makedirs(pex, exist_ok=True)
    r = subprocess.run([tool, os.path.join(src, SCRIPT + ".psc"), "-op", f"-f={flags}", f"-i={src};{base}",
                        f"-o={pex}"], capture_output=True, text=True, encoding="latin-1", errors="replace")
    path = os.path.join(pex, SCRIPT + ".pex")
    if r.returncode != 0 or not os.path.isfile(path):
        raise SystemExit("the probe script did not compile:\n" + r.stdout + r.stderr)
    return path


def read_log(path: str):
    """The probe's lines: [(seconds since the creature's init, text)]."""
    out = []
    with open(path, encoding="latin-1") as fh:
        for line in fh:
            m = re.search(r"S2SProbe (-?[\d.]+) (.*)$", line.rstrip())
            if m:
                out.append((float(m.group(1)), m.group(2)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin", help="the built creature plugin (S2SCreatures.esm)")
    ap.add_argument("--npc", action="append", default=[], help="EDID of an NPC_ to probe (repeat)")
    ap.add_argument("--starfield", help="the Starfield folder (Tools\\Papyrus Compiler, Data)")
    ap.add_argument("--work")
    ap.add_argument("--out", help="the probe's mod folder")
    ap.add_argument("--read", help="print the probe's lines of this Papyrus log instead")
    a = ap.parse_args(argv)
    if a.read:
        for t, text in read_log(a.read):
            print(f"{t:8.2f} {text}")
        return
    if not (a.plugin and a.npc and a.starfield and a.work and a.out):
        ap.error("--plugin, --npc, --starfield, --work and --out are needed to build")
    os.makedirs(a.out, exist_ok=True)
    data = build(a.plugin, a.npc, sfplugin.header_info(os.path.join(a.starfield, "Data", "Starfield.esm")))
    with open(os.path.join(a.out, "S2SProbe.esm"), "wb") as fh:
        fh.write(data)
    print("wrote", os.path.join(a.out, "S2SProbe.esm"), len(data), "bytes;", compile_script(a.starfield, a.work, a.out))


if __name__ == "__main__":
    main()
