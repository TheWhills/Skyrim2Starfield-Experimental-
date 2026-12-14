"""Scripts attached to a record (VMAD): Skyrim's read, Starfield's written (docs/quests/README.md).

Same layout in both games but for: Starfield writes version 6, object format 2; a fragment script (QF_ / TIF__) stands
inside the fragment block with its properties, where Skyrim lists it with the other scripts and names it again (checked
on Starfield.esm 2FF30A, 2E7CA5, 00118F, 2026-12-14).
A script: {"name", "flags", "properties": [{"name", "type", "flags", "value"}]}; an object value: (FormID, alias or -1).
"""
import struct
from typing import Dict, List

OBJECT, STRING, INT, FLOAT, BOOL = 1, 2, 3, 4, 5


class Reader:
    def __init__(self, data: bytes):
        self.d, self.p = bytes(data), 0

    def get(self, fmt: str):
        v = struct.unpack_from("<" + fmt, self.d, self.p)
        self.p += struct.calcsize("<" + fmt)
        return v[0] if len(v) == 1 else v

    def text(self) -> str:
        n = self.get("H")
        s = self.d[self.p:self.p + n].decode("latin-1")
        self.p += n
        return s

    def value(self, typ: int, fmt: int):
        if typ == OBJECT:
            if fmt == 2:
                _u, alias, fid = self.get("HhI")
            else:
                fid, alias, _u = self.get("IhH")
            return fid, alias
        if typ == STRING:
            return self.text()
        if typ in (INT, FLOAT, BOOL):
            return self.get({INT: "i", FLOAT: "f", BOOL: "B"}[typ])
        if 11 <= typ <= 15:
            return [self.value(typ - 10, fmt) for _ in range(self.get("I"))]
        raise ValueError(f"script property type {typ}")

    def script(self, version: int, fmt: int) -> Dict:
        s = {"name": self.text(), "flags": self.get("B") if version >= 4 else 0, "properties": []}
        for _ in range(self.get("H")):
            name, typ = self.text(), self.get("B")
            flags = self.get("B") if version >= 4 else 1
            s["properties"].append({"name": name, "type": typ, "flags": flags, "value": self.value(typ, fmt)})
        return s

    def scripts(self):
        version, fmt, n = self.get("HHH")
        return version, fmt, [self.script(version, fmt) for _ in range(n)]


def parse(data: bytes, record: bytes) -> Dict:
    """Skyrim's VMAD: {"scripts", "file" (the fragment script's name), "fragments", "aliases"}. Fragments: a quest's
    (stage, log entry, function); any other record's (flag bit, function)."""
    r = Reader(data)
    version, fmt, scripts = r.scripts()
    out = {"scripts": scripts, "file": "", "fragments": [], "aliases": []}
    if r.p >= len(r.d):
        return out
    r.get("b")
    if record == b"QUST":
        n, out["file"] = r.get("H"), r.text()
        for _ in range(n):
            stage, _u, log, _v = r.get("HhiB")
            _script, fn = r.text(), r.text()
            out["fragments"].append((stage, log, fn))
        for _ in range(r.get("H")):
            _fid, alias = r.value(OBJECT, fmt)
            v, f, ss = r.scripts()
            out["aliases"].append((alias, ss))
    elif record == b"INFO":
        flags, out["file"] = r.get("B"), r.text()
        for bit in range(8):
            if flags >> bit & 1:
                r.get("b")
                _script, fn = r.text(), r.text()
                out["fragments"].append((bit, fn))
    return out


def _text(s: str) -> bytes:
    b = s.encode("latin-1")
    return struct.pack("<H", len(b)) + b


def _value(typ: int, v) -> bytes:
    if typ == OBJECT:
        return struct.pack("<HhI", 0, v[1], v[0])
    if typ == STRING:
        return _text(v)
    if typ in (INT, FLOAT, BOOL):
        return struct.pack("<" + {INT: "i", FLOAT: "f", BOOL: "B"}[typ], v)
    return struct.pack("<I", len(v)) + b"".join(_value(typ - 10, x) for x in v)


def _script(s: Dict) -> bytes:
    return (_text(s["name"]) + struct.pack("<BH", s.get("flags", 0), len(s["properties"])) + b"".join(
        _text(p["name"]) + struct.pack("<BB", p["type"], p.get("flags", 1)) + _value(p["type"], p["value"])
        for p in s["properties"]))


def _scripts(ss: List[Dict]) -> bytes:
    return struct.pack("<HHH", 6, 2, len(ss)) + b"".join(_script(s) for s in ss)


def write(record: bytes, scripts: List[Dict], fragment_script: Dict = None, fragments=(), aliases=(),
          quest: int = 0) -> bytes:
    """Starfield's VMAD. aliases: [(alias id, [scripts])] of the quest with FormID `quest`."""
    out = _scripts(scripts)
    if record == b"QUST":
        out += struct.pack("<bH", 3, len(fragments))
        out += _script(fragment_script) if fragment_script else _text("")
        for stage, log, fn in fragments:
            out += struct.pack("<HhiB", stage, 0, log, 1) + _text(fragment_script["name"]) + _text(fn)
        out += struct.pack("<H", len(aliases))
        for alias, ss in aliases:
            out += _value(OBJECT, (quest, alias)) + _scripts(ss)
    elif record == b"INFO" and fragment_script:
        out += struct.pack("<bB", 3, sum(1 << bit for bit, _fn in fragments)) + _script(fragment_script)
        for _bit, fn in sorted(fragments):
            out += struct.pack("<b", 1) + _text(fragment_script["name"]) + _text(fn)
    return out
