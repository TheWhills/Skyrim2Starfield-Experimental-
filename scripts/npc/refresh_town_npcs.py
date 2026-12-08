"""Bring the face NPCs in built town plugins up to date with S2SFaceTest.esm, without rebuilding the towns.

2026-12-08 (owner: Gerdur, Embry, Anoriath, Irileth "in a spacesuit", others with Starfield voices; "why do we always
have to rebuild EVERYTHING"): a town plugin (FO4Port.esm, Skyrim<Town>.esm) holds an override of each face-test NPC
it places - PluginSpike deep-copies S2SFaceTest.esm's record and sets the town's parts. Starfield records are whole,
so the override also freezes the face plugin's head parts, outfits, race and voice type as they were at build time.
face_fit numbers its own head / hair / outfit / voice records by position, so a later face_fit run (another town's
people added) moved them: the old overrides pointed at other records (an outfit link landing on a head part: the
game's default spacesuit). Verified 2026-12-08: Riverwood 5 of 14 overrides, Whiterun 22 of 63, Solitude 14 of 56,
Windhelm 18 of 41, Riften 30 of 66 stale; Markarth (built after the last face_fit run) 0 of 61.

This rewrites only those overrides: each becomes the face plugin's current record, keeping what the town build sets
on it - measured on Markarth (built from the current face plugin; its overrides differ from the face records only
there): the schedule (PKID), the factions it joined (SNAM), and the actor flags (ACBS's first u32: the builder
clears IsCharGenFacePreset); scripts (VMAD) stay dropped. Every other record of the town plugin is written back
byte for byte. Record links are moved from the face plugin's master list to the town's by master name: the face
records link into Starfield.esm, S2SClothes.esm, S2SRaceTest.esm and S2SFaceTest.esm itself (measured: PNAM, DOFT,
SOFT, RNAM, VTCK); a link into a master the town plugin lacks is reported and that NPC left as it is (rebuild it).
The towns' guards are overrides of S2SGuards.esm's records the same way (--guards; verified 2026-12-08: Riverwood 9
of 12, Whiterun 14 of 15, Solitude 5 of 10 stale - sleep outfits, heads; Windhelm, Riften, Markarth none).

    python -I scripts\\npc\\refresh_town_npcs.py --face "<mods>\\S2S Face Test\\S2SFaceTest.esm" <town.esm> ...
        [--guards "<mods>\\S2S Guards\\S2SGuards.esm"] [--check]   (only report what is stale; writes nothing)
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

from fo4sf import fo4land, sfplugin  # noqa: E402

FACE_PLUGIN = "S2SFaceTest.esm"
TOWN_OWNED = (b"PKID", b"SNAM", b"VMAD")          # the town build's schedule and factions; scripts dropped
FLAGS_FROM_TOWN = b"ACBS"                          # its first 4 bytes: the actor flags the builder edits
# record links in an NPC_ record: signature -> (entry size, offsets of the links in each entry). Starfield's NPC_
# (xEdit wbDefinitionsSF1); every one of them is moved, whatever master it names. PRPS: 12-byte entries, actor value,
# value (f32), curve table (seen 2026-12-08: c2020000 00000000 00000000 ... da020000 0000c842 00000000)
ONE = (4, (0,))
LINKS = {b"PNAM": ONE, b"DOFT": ONE, b"SOFT": ONE, b"RNAM": ONE, b"VTCK": ONE, b"ATKR": ONE, b"KWDA": ONE,
         b"CNAM": ONE, b"CRIF": ONE, b"DPLT": ONE, b"ZNAM": ONE, b"HCLF": ONE, b"FTST": ONE, b"WNAM": ONE,
         b"ANAM": ONE, b"TPLT": ONE, b"SPLO": ONE, b"PKID": ONE, b"INAM": ONE, b"CNTO": (8, (0,)),
         b"PRPS": (12, (0, 8)), b"SNAM": (5, (0,))}


def masters(path) -> list:
    with fo4land.Plugin(path) as p:
        data = fo4land.record_data(p.buf, 0)
    return [bytes(d).rstrip(b"\0").decode() for s, d in fo4land.iter_subrecords(data) if s == b"MAST"]


def index_map(from_masters, to_masters, from_self):
    """{master index in the face plugin: index in the town plugin} by name (the face plugin itself included)."""
    names = list(from_masters) + [from_self]
    to = {n.lower(): i for i, n in enumerate(to_masters)}
    return {i: to[n.lower()] for i, n in enumerate(names) if n.lower() in to}


def moved(sig, data, imap, missing):
    """data with each record link moved by imap; links into a master the town lacks are added to missing."""
    if sig not in LINKS or len(data) < 4:
        return data
    step, offsets = LINKS[sig]
    out = bytearray(data)
    for off in (e + o for e in range(0, len(data), step) for o in offsets):
        if off + 4 > len(data):
            continue
        v = struct.unpack_from("<I", data, off)[0]
        if v == 0:
            continue
        hi = v >> 24
        if hi not in imap:
            missing.add(f"{sig.decode()} {v:08X}")
            continue
        struct.pack_into("<I", out, off, (imap[hi] << 24) | (v & 0xFFFFFF))
    return bytes(out)


def refreshed(town_subs, face_subs, imap):
    """(new subrecords, links into masters the town lacks): the face record's fields (links moved), in the town
    copy's field order, with the town build's own fields kept."""
    missing = set()
    face = []
    for s, d in face_subs:
        if s in TOWN_OWNED:
            continue
        d = moved(s, bytes(d), imap, missing)
        if s == FLAGS_FROM_TOWN:
            old = next((bytes(x) for t, x in town_subs if t == FLAGS_FROM_TOWN), None)
            if old is not None and len(old) >= 4 and len(d) >= 4:
                d = old[:4] + d[4:]
        face.append((s, d))
    # each field of the town copy, in its order, takes the face record's next value of that signature (a field can
    # repeat apart, e.g. MNAM / NNAM / INTV twice); values the face record has more of go after that field's last
    # place, fields the town copy lacks after the field that precedes them in the face record
    queues = {}
    for s, d in face:
        queues.setdefault(s, []).append(d)
    out = []
    for s, d in town_subs:
        if s in TOWN_OWNED:
            out.append((s, bytes(d)))
        elif queues.get(s):
            out.append((s, queues[s].pop(0)))
    for i, (s, _d) in enumerate(face):
        if not queues.get(s):
            continue
        prev = s if any(t == s for t, _x in out) else next(
            (face[j][0] for j in range(i - 1, -1, -1) if any(t == face[j][0] for t, _x in out)), None)
        at = max((k for k, (t, _x) in enumerate(out) if t == prev), default=-1) + 1
        out[at:at] = [(s, x) for x in queues[s]]
        queues[s] = []
    return out, sorted(missing)


def face_records(face_path):
    own = len(masters(face_path))
    return {fid & 0xFFFFFF: subs for _t, _h, subs, fid in sfplugin.records(face_path, [b"NPC_"]) if fid >> 24 == own}


def refresh(town_path, face_path, write=True, face=None):
    """{"overrides", "stale": [edid], "kept": {edid: links}, "written"}: town_path's overrides of face_path's NPCs
    brought up to date (written in place when write and something changed)."""
    fname = os.path.basename(face_path)
    tm = masters(town_path)
    rep = {"plugin": os.path.basename(town_path), "overrides": 0, "stale": [], "kept": {}, "written": False}
    if fname.lower() not in [m.lower() for m in tm]:
        rep["note"] = f"does not master {fname}"
        return rep
    fi = [m.lower() for m in tm].index(fname.lower())
    imap = index_map(masters(face_path), tm, fname)
    face = face if face is not None else face_records(face_path)
    with open(town_path, "rb") as fh:
        buf = fh.read()
    head = struct.unpack_from("<4sIII", buf, 0)
    body = 24 + head[1]
    parts, pos = [buf[:body]], body
    for item in fo4land.iter_items(buf, body, len(buf)):
        if item[0] != "GRUP" or item[3] != b"NPC_":
            continue
        _g, start, end, _label, _gtype = item
        recs, changed = [], False
        for it in fo4land.iter_items(buf, start + 24, end):
            if it[0] == "GRUP":
                raise ValueError(f"{town_path}: a group inside the NPC_ group (not expected)")
            typ, off, flags, fid = it
            size = struct.unpack_from("<I", buf, off + 4)[0]
            raw = buf[off:off + 24 + size]
            fs = face.get(fid & 0xFFFFFF) if fid >> 24 == fi else None
            if fs is None:
                recs.append(raw)
                continue
            rep["overrides"] += 1
            subs = [(s, bytes(d)) for s, d in fo4land.iter_subrecords(fo4land.record_data(buf, off))]
            new, missing = refreshed(subs, fs, imap)
            name = sfplugin.edid(subs)
            if missing:
                rep["kept"][name] = missing
                recs.append(raw)
                continue
            if new == subs:
                recs.append(raw)
                continue
            rep["stale"].append(name)
            changed = True
            recs.append(sfplugin.record_bytes(typ, bytes(buf[off:off + 24]), new, fid))
        if changed:
            data = b"".join(recs)
            parts.append(buf[pos:start])
            parts.append(struct.pack("<4sI", b"GRUP", 24 + len(data)) + buf[start + 8:start + 24] + data)
            pos = end
    parts.append(buf[pos:])
    if write and rep["stale"]:
        tmp = town_path + ".refresh.tmp"
        with open(tmp, "wb") as fh:
            fh.write(b"".join(parts))
        os.replace(tmp, town_path)
        rep["written"] = True
    if write:
        rep["restamped"] = restamp(town_path)
    return rep


def restamp(path):
    """The install manifest (<stem>.deploy.json next to it) takes path's current size / sha256 when it lists the file:
    deploy_starfield.py uninstall removes only files that still match it (2026-12-08: SkyrimRiften.esm, rewritten by
    this script, no longer matched - a rebuild's uninstall would have kept it and stopped). True when it changed."""
    import json
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "scripts"))
    import deploy_starfield
    data = os.path.dirname(os.path.abspath(path))
    rel = os.path.basename(path)
    stem = os.path.splitext(rel)[0].split(" - ")[0]
    man = os.path.join(data, f"{stem}.deploy.json")
    if not os.path.isfile(man):
        return False
    with open(man, encoding="utf-8") as fh:
        m = json.load(fh)
    arts = m.get("artifacts")
    if not isinstance(arts, dict) or rel not in arts:
        return False
    ident = deploy_starfield.artifact_identity(path)
    if arts[rel] == ident:
        return False
    arts[rel] = ident
    tmp = man + ".restamp.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    os.replace(tmp, man)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--face", required=True, help="S2SFaceTest.esm (the face plugin the towns master)")
    ap.add_argument("--guards", help="S2SGuards.esm: the towns' guard overrides as well (same fields kept)")
    ap.add_argument("town", nargs="+", help="built town plugins (FO4Port.esm, Skyrim<Town>.esm)")
    ap.add_argument("--check", action="store_true", help="report only; write nothing")
    a = ap.parse_args(argv)
    sources = [(a.face, "face NPCs", face_records(a.face))]
    if a.guards:
        sources.append((a.guards, "guards", face_records(a.guards)))
    bad = 0
    for t, (src, kind, recs) in ((t, s) for t in a.town for s in sources):
        if not os.path.isfile(t):
            print(f"{t}: not there, skipped")
            continue
        r = refresh(t, src, write=not a.check, face=recs)
        what = "refreshed" if r["written"] else "stale"
        print(f"{r['plugin']}: {r['overrides']} {kind}, " + (f"{len(r['stale'])} {what}" if r["stale"] else "all up to date")
              + (f" ({', '.join(r['stale'][:8])}{' ...' if len(r['stale']) > 8 else ''})" if r["stale"] else "")
              + (f"; {r['note']}" if r.get("note") else "")
              + ("; install manifest updated" if r.get("restamped") else ""))
        for n, m in r["kept"].items():
            bad += 1
            print(f"   {n}: left as it is, links into a master {r['plugin']} lacks ({', '.join(m[:3])}): rebuild it")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
