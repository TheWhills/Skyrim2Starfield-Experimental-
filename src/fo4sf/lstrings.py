"""Starfield.esm's localized strings, for records our (not localized) plugins copy from it.

Starfield.esm is localized: FULL / DESC / face-morph labels hold string-table ids. Our plugins are not localized, so a
copied id is read as text and shows as garbage in game (2026-11-10: the Orc race's face rows read "U", "Z";
2026-12-07: S2SStances.esm's HumanRace override garbled the player's looks menu). delocalize puts the text back.
"""
import os
import struct

# subrecord -> string table, as found on Starfield.esm's RACE records (race_heads.py, 2026-11-10)
LSTRING_SIGS = {b"FULL": "strings", b"DESC": "dlstrings", b"FMRN": "strings", b"FDSL": "strings",
                b"MPPN": "strings"}


def load_lstrings(sf_data, language="en"):
    """{"strings" / "dlstrings" / "ilstrings": {id: text}} of Starfield.esm: loose Data\Strings\starfield_<lang>.*
    or from the localization archives. {} if none found."""
    from fo4sf import ba2, skyrimdialog
    out = {}
    for ext in ("strings", "dlstrings", "ilstrings"):
        name = f"strings/starfield_{language}.{ext}"
        raw = None
        loose = os.path.join(sf_data, "Strings", f"starfield_{language}.{ext}")
        if os.path.isfile(loose):
            with open(loose, "rb") as fh:
                raw = fh.read()
        else:
            for fn in sorted(os.listdir(sf_data)) if os.path.isdir(sf_data) else []:
                if fn.lower().startswith("starfield - localization") and fn.lower().endswith(".ba2"):
                    arc = ba2.Ba2(os.path.join(sf_data, fn))
                    i = arc.find(name)
                    if i is not None:
                        raw = arc.read(i)
                        break
        if raw:
            out[ext] = skyrimdialog.read_lstrings(raw, ext != "strings")
    return out


def delocalize(subs, tables):
    """Subrecords with localized string ids replaced by their text from tables (load_lstrings), zero-terminated.
    An id not in the table becomes an empty string; id 0 (no string) is kept."""
    if not tables:
        return subs
    out = []
    for s_, d in subs:
        t = LSTRING_SIGS.get(s_)
        if t and len(d) == 4 and t in tables:
            sid = struct.unpack("<I", bytes(d))[0]
            d = (tables[t].get(sid, "").encode("utf-8") + b"\0") if sid else d
        out.append((s_, d))
    return out
