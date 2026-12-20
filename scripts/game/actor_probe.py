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


# RACE DAT2: the flags are a u64 at byte 32 (xEdit wbDefinitionsSF1 layout; agent E's decode of vanilla races matched it)
RACE_FLAGS_AT = 32
RACE_FLAGS = {"jumps": 5, "swims": 6, "flies": 7, "walks": 8, "immobile": 9, "not pushable": 10,
              "always use proxy controller": 24, "floats": 34, "use large actor pathing": 43,
              "flight - defer kill": 45, "flight - allow procedural crash land": 47}


def race_records(recs, specs):
    """Overrides of RACE records with flags set: specs ["S2S_DragonRace:Flies", ...] (EDID:flag, case ignored;
    a leading - clears the flag: "S2S_DragonRace:-Walks"). A test of one engine flag at a time, no rebuild."""
    want = {}
    for spec in specs:
        name, _c, flag = spec.partition(":")
        clear = flag.startswith("-")
        bit = RACE_FLAGS.get(flag.lstrip("-").strip().lower())
        if bit is None:
            raise ValueError(f"unknown race flag in {spec!r}; known: {sorted(RACE_FLAGS)}")
        want.setdefault(name.lower(), []).append((bit, clear))
    out = []
    for typ, header, subs, fid in recs:
        if typ != b"RACE" or sfplugin.edid(subs).lower() not in want:
            continue
        body = []
        for s, d in subs:
            if s == b"DAT2":
                flags, = struct.unpack_from("<Q", d, RACE_FLAGS_AT)
                for bit, clear in want[sfplugin.edid(subs).lower()]:
                    flags = flags & ~(1 << bit) if clear else flags | (1 << bit)
                d = d[:RACE_FLAGS_AT] + struct.pack("<Q", flags) + d[RACE_FLAGS_AT + 8:]
            body.append((s, d))
        out.append((typ, header, body, fid))
    missing = set(want) - {sfplugin.edid(s).lower() for _t, _h, s, _f in out}
    if missing:
        raise ValueError(f"no RACE named {sorted(missing)} in the plugin")
    return out


IDLE_FIRST = 0x800  # the probe's own IDLEs: <master count>:000800 upwards, in --idle-event order


def idle_records(recs, events, own_index: int):
    """Standalone IDLEs (no parent, no conditions) sending each event to the graph the plugin's own IDLEs name, so the
    script can send a graph event with PlayIdle (Starfield's Papyrus has no SendAnimationEvent). Header and DNAM from
    the plugin's first IDLE; FormIDs own_index:000800 upwards in the order given."""
    first = next(((h, s) for t, h, s, _f in recs if t == b"IDLE" and any(n == b"DNAM" for n, _d in s)), None)
    if first is None:
        raise ValueError("the plugin has no IDLE with a graph (DNAM) to copy")
    header, subs = first
    graph = next(d for n, d in subs if n == b"DNAM")
    out = []
    for i, ev in enumerate(events):
        out.append((b"IDLE", header, [(b"EDID", f"S2SProbe_Send{ev}".encode("latin-1") + b"\0"), (b"DNAM", graph),
                                      (b"ENAM", ev.encode("latin-1") + b"\0"), (b"ANAM", struct.pack("<II", 0, 0)),
                                      (b"FNAM", b"\0")], (own_index << 24) | (IDLE_FIRST + i)))
    return out


def build(plugin: str, names, info, race_flags=(), idle_events=()) -> bytes:
    """S2SProbe.esm: masters Starfield.esm and the plugin, which has Starfield.esm as its only master, so its
    FormIDs (00 Starfield, 01 its own) mean the same in the probe. race_flags: see race_records."""
    with open(plugin, "rb") as fh:
        head = fh.read(4096)
    masters = re.findall(rb"MAST..([^\0]+)\0", head, re.S)
    if [m.lower() for m in masters] != [b"starfield.esm"]:
        raise ValueError(f"{plugin}: masters {masters}, the probe expects Starfield.esm only")
    recs = probe_records(sfplugin.records(plugin, [b"NPC_"]), names)
    if race_flags:
        recs = race_records(sfplugin.records(plugin, [b"RACE"]), race_flags) + recs
    if idle_events:
        recs = recs + idle_records(sfplugin.records(plugin, [b"IDLE"]), idle_events, 2)
    return sfplugin.build(recs, info, author="S2S probe",
                          masters=("Starfield.esm", os.path.basename(plugin)))


def stale(probe: str, plugin: str):
    """[problems]: the probe's overrides that no longer match the plugin they override. The probe copies whole records
    when it is built, so a later build of the plugin is masked in game until the probe is rebuilt (2026-12-20: the
    12-15 probe hid the dragon's speeds, flight radius, unarmed weapon and inventory for five days). Allowed
    differences: the probe's VMAD on an NPC_, the flags word of a RACE's DAT2 (--race-flag), the probe's IDLEs."""
    own = {r[3]: r for r in sfplugin.records(plugin, [b"NPC_", b"RACE"])}
    out = []
    for typ, _h, subs, fid in sfplugin.records(probe, [b"NPC_", b"RACE"]):
        name = sfplugin.edid(subs)
        if fid not in own:
            out.append(f"{typ.decode()} {name} {fid:08X}: not in {os.path.basename(plugin)}")
            continue

        def norm(rec_subs):
            res = []
            for s, d in rec_subs:
                if s == b"VMAD" and typ == b"NPC_":
                    continue
                if s == b"DAT2" and typ == b"RACE" and len(d) >= RACE_FLAGS_AT + 8:
                    d = bytes(d[:RACE_FLAGS_AT]) + b"\0" * 8 + bytes(d[RACE_FLAGS_AT + 8:])
                res.append((s, bytes(d)))
            return res
        a, b = norm(subs), norm(own[fid][2])
        if a != b:
            diff = sorted({s.decode() for s, d in a} ^ {s.decode() for s, d in b} |
                          {s.decode() for (s, d) in a if (s, d) not in b})
            out.append(f"{typ.decode()} {name} {fid:08X}: differs from the plugin in {' '.join(diff) or 'order'}")
    return out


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
    ap.add_argument("--race-flag", action="append", default=[],
                    help="EDID:flag to set on a RACE in the probe (e.g. S2S_DragonRace:Flies; -flag clears; repeat)")
    ap.add_argument("--idle-event", action="append", default=[],
                    help="a graph event the script can send with PlayIdle (an IDLE in the probe; order matters: "
                         "S2SProbe.esm 000800 upwards; the script sends AttackEnd = 800, FlyStartCruise = 801)")
    ap.add_argument("--starfield", help="the Starfield folder (Tools\\Papyrus Compiler, Data)")
    ap.add_argument("--work")
    ap.add_argument("--out", help="the probe's mod folder")
    ap.add_argument("--read", help="print the probe's lines of this Papyrus log instead")
    ap.add_argument("--check", help="an installed S2SProbe.esm: exit 1 when its overrides no longer match --plugin "
                                    "(rebuild it then)")
    a = ap.parse_args(argv)
    if a.check:
        if not a.plugin:
            ap.error("--check needs --plugin")
        bad = stale(a.check, a.plugin)
        for line in bad:
            print("stale probe:", line)
        if bad:
            sys.exit(1)
        print("probe matches", os.path.basename(a.plugin))
        return
    if a.read:
        for t, text in read_log(a.read):
            print(f"{t:8.2f} {text}")
        return
    if not (a.plugin and a.npc and a.starfield and a.work and a.out):
        ap.error("--plugin, --npc, --starfield, --work and --out are needed to build")
    os.makedirs(a.out, exist_ok=True)
    data = build(a.plugin, a.npc, sfplugin.header_info(os.path.join(a.starfield, "Data", "Starfield.esm")),
                 a.race_flag, a.idle_event)
    with open(os.path.join(a.out, "S2SProbe.esm"), "wb") as fh:
        fh.write(data)
    print("wrote", os.path.join(a.out, "S2SProbe.esm"), len(data), "bytes;", compile_script(a.starfield, a.work, a.out))


if __name__ == "__main__":
    main()
