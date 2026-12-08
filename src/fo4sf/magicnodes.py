"""Skyrim's hand magic nodes on Starfield's human skeletons.

Starfield's casters launch a hand's spell from a node found by name in the actor's 3D (exe 0x1417455d0, verified
2026-12-08): source 0 "NPC L MagicNode [LMag]", 1 "NPC R MagicNode [RMag]", else the head's. Starfield's human
skeletons have no such node (verified, Starfield - Meshes01.ba2), so a hand's spell starts at the actor. Skyrim has
both in each skeleton.nif (3rd and 1st person) as leaf children of "NPC L/R Hand", in front of the palm.

The node goes under {L,R}_Wrist (Starfield's hand bone, skeletonmap). Its place is carried over by the hand's own
shape, not by world axes (the two games' rest poses hold the arms differently): in each skeleton a hand frame is built
from the wrist, the middle knuckle (finger direction), and the index and ring knuckles (across the hand); Skyrim's
offset in that frame, in hand lengths (wrist to middle knuckle), is rebuilt on Starfield's hand.
"""
import math
import struct
from typing import Dict, List

from . import nif, racebones as RB

NODE = {"L": "NPC L MagicNode [LMag]", "R": "NPC R MagicNode [RMag]"}
# per side: (hand bone, middle knuckle, index knuckle, ring knuckle)
SKYRIM_HAND = {s: (f"NPC {s} Hand [{s}Hnd]", f"NPC {s} Finger20 [{s}F20]", f"NPC {s} Finger10 [{s}F10]",
                   f"NPC {s} Finger30 [{s}F30]") for s in "LR"}
STARFIELD_HAND = {s: (f"{s}_Wrist", f"{s}_Middle1", f"{s}_Index1", f"{s}_Ring1") for s in "LR"}


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _unit(v):
    n = math.sqrt(_dot(v, v))
    if n < 1e-9:
        raise ValueError("degenerate hand frame")
    return [x / n for x in v]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _world(nif_bytes: bytes) -> Dict[str, tuple]:
    """{node name: world (t, R row-major, s)}, first node of each name."""
    f = nif.parse(nif_bytes)
    w = nif.world_transforms(f)
    out = {}
    for i, n in RB._names(f).items():
        if n and n not in out:
            out[n] = w(i)
    return out


def hand_frame(world: Dict[str, tuple], bones) -> tuple:
    """(origin, finger axis, across axis, palm-normal axis, hand length) of one hand: origin at the hand bone, the
    finger axis to the middle knuckle, across = index minus ring knuckle made square to it, normal = finger x across
    (the same construction in both games, so the side it points to is the same side of the hand)."""
    hand, mid, idx, ring = (world[b][0] for b in bones)
    along = _sub(mid, hand)
    length = math.sqrt(_dot(along, along))
    f = _unit(along)
    a = _sub(idx, ring)
    a = _unit([x - _dot(a, f) * y for x, y in zip(a, f)])
    return list(hand), f, a, _cross(f, a), length


def placements(skyrim_nif: bytes, starfield_nif: bytes) -> List[dict]:
    """[{"side", "name", "bone", "offset_m", "hand_coords"}]: per hand, where Skyrim's magic node sits in Starfield's
    wrist frame (metres, the wrist's local axes)."""
    sky, sf = _world(skyrim_nif), _world(starfield_nif)
    out = []
    for side in "LR":
        if NODE[side] not in sky:
            raise ValueError(f"{NODE[side]}: not in the Skyrim skeleton")
        missing = [b for b in STARFIELD_HAND[side] if b not in sf]
        if missing:
            raise ValueError(f"{', '.join(missing)}: not in the Starfield skeleton")
        o, f, a, n, length = hand_frame(sky, SKYRIM_HAND[side])
        d = _sub(sky[NODE[side]][0], o)
        coords = [_dot(d, f) / length, _dot(d, a) / length, _dot(d, n) / length]
        o2, f2, a2, n2, length2 = hand_frame(sf, STARFIELD_HAND[side])
        target = [o2[k] + length2 * (coords[0] * f2[k] + coords[1] * a2[k] + coords[2] * n2[k]) for k in range(3)]
        _t, r, s = sf[STARFIELD_HAND[side][0]]
        local = [x / (s or 1.0) for x in RB._mat_t_vec(r, _sub(target, o2))]
        out.append({"side": side, "name": NODE[side], "bone": STARFIELD_HAND[side][0],
                    "offset_m": [round(x, 4) for x in local], "hand_coords": [round(x, 4) for x in coords]})
    return out


def add_nodes(nif_bytes: bytes, nodes: List[dict]) -> bytes:
    """The skeleton with each node added as an empty leaf NiNode under its bone (translation offset_m, identity
    rotation, scale 1); a node whose name the skeleton already holds is left as it is."""
    f = nif.parse(nif_bytes)
    name = RB._names(f)
    have = set(name.values())
    by = {}
    for i, n in name.items():
        by.setdefault(n, i)
    for h in nodes:
        if h["name"] in have:
            continue
        p = by.get(h["bone"])
        if p is None:
            raise ValueError(f"{h['bone']}: not in the skeleton")
        hid = len(f.blocks)
        f.add_block("NiNode", struct.pack("<iIiI", f.string_index(h["name"].encode()), 0, -1, 0xE)
                    + struct.pack("<3f9ff", *h["offset_m"], 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)
                    + struct.pack("<iI", -1, 0))
        blk = f.blocks[p]
        at = RB._children_at(blk)
        k, = struct.unpack_from("<I", blk, at)
        kids = list(struct.unpack_from(f"<{k}i", blk, at + 4)) + [hid]
        f.blocks[p] = blk[:at] + struct.pack(f"<I{k + 1}i", k + 1, *kids) + blk[at + 4 + 4 * k:]
        have.add(h["name"])
    return nif.serialize(f)
