"""A worldspace's flight-height data (WRLD MHDT, "max height data"): Skyrim's, moved onto a converted world.

Starfield (verified in Starfield.exe 1.16.244, docs/spikes/dragon-flight.md):
* CanFlyHere is true in an exterior cell only if the worldspace has an MHDT (TESWorldSpace+0x380); the max-height
  lookup behind flight path requests (PathingRequestFly) and the combat aim tracker reads it and fails without one.
  No vanilla Starfield worldspace has one.
* Layout: int16 minX, minY, maxX, maxY (cells), then 4 signed bytes per cell at
  (y - minY) + (maxY - minY + 1) * (x - minX); a byte c means a ceiling of (c - 64) * 256 (metres in Starfield: its
  positions and 100 m cells are metres). Cell = floor(position / 100). The byte of a point: qx + 2 * qy with
  qx = int(fmod(|x|, 100) / 50), qy likewise (FUN_140bc1e30; the |x| makes the halves swap in negative cells).
Skyrim (verified against Skyrim.esm's LAND, 11,185 of 11,186 cells): Tamriel's MHDT (Update / Dawnguard /
Dragonborn), same header and order, cells of 4,096 units, bytes UNSIGNED, quadrant qx + 2 * qy with qx = 0 the west
half and qy = 0 the south half in every cell, ceiling (c - 64) * 256 units >= the quadrant's highest terrain.

Moving it: each Starfield quadrant (50 m) takes the highest Skyrim ceiling it overlaps (Skyrim units / 70 = metres,
plus the overlay's height offset), rounded up to Starfield's 256 m steps, so the ceiling never drops below Skyrim's.
"""
import math
import struct
from typing import Dict, Iterable, Optional, Tuple

import numpy as np

SF_CELL_M = 100.0
SKY_CELL_UNITS = 4096.0
UNITS_PER_METRE = 70.0
STEP = 256.0                    # one byte step, in the world's own units
ZERO = 64                       # the byte meaning a ceiling of 0


def read(data: bytes):
    """(minX, minY, maxX, maxY, bytes as an int array [cells, 4]) of an MHDT, read unsigned (Skyrim)."""
    x0, y0, x1, y1 = struct.unpack_from("<4h", data, 0)
    n = (x1 - x0 + 1) * (y1 - y0 + 1)
    if len(data) != 8 + 4 * n:
        raise ValueError(f"MHDT of {len(data)} bytes, its header says {n} cells")
    return x0, y0, x1, y1, np.frombuffer(data, np.uint8, 4 * n, 8).reshape(n, 4).astype(int)


def skyrim_ceiling(mhdt, x: float, y: float) -> Optional[float]:
    """Skyrim's ceiling (units) at the point (x, y) in Skyrim units, None outside its cells."""
    x0, y0, x1, y1, b = mhdt
    cx, cy = math.floor(x / SKY_CELL_UNITS), math.floor(y / SKY_CELL_UNITS)
    if not (x0 <= cx <= x1 and y0 <= cy <= y1):
        return None
    qx = int((x - cx * SKY_CELL_UNITS) >= SKY_CELL_UNITS / 2)
    qy = int((y - cy * SKY_CELL_UNITS) >= SKY_CELL_UNITS / 2)
    return (b[(cy - y0) + (y1 - y0 + 1) * (cx - x0)][qx + 2 * qy] - ZERO) * STEP


def starfield_byte(x: float, y: float) -> int:
    """Which of a cell's 4 bytes Starfield reads at the point (x, y), metres (FUN_140bc1e30)."""
    qx = int(math.fmod(abs(x), SF_CELL_M) * 0.02)
    qy = int(math.fmod(abs(y), SF_CELL_M) * 0.02)
    return qx + 2 * qy


def encode(height_m: float) -> int:
    """The signed byte of the lowest Starfield ceiling at or above height_m."""
    return max(-128, min(127, ZERO + math.ceil(height_m / STEP)))


def from_skyrim(mhdt, offset_m: float = 0.0, origin_m=(0.0, 0.0), samples: int = 5,
                outside_m: Optional[float] = None) -> bytes:
    """Starfield MHDT for a world whose local metres are Skyrim units / 70 - origin_m (heights + offset_m), covering
    every Starfield cell Skyrim's cells reach. Each quadrant takes the highest Skyrim ceiling of samples x samples
    points spread over it (Skyrim's quadrants are 29 m, Starfield's 50 m, so 5 hit each one it overlaps);
    a quadrant wholly outside Skyrim's cells gets outside_m (default: the offset, ground level of the fill)."""
    x0, y0, x1, y1, _b = mhdt
    ox, oy = origin_m
    lo_x = math.floor((x0 * SKY_CELL_UNITS / UNITS_PER_METRE - ox) / SF_CELL_M)
    hi_x = math.floor(((x1 + 1) * SKY_CELL_UNITS / UNITS_PER_METRE - ox) / SF_CELL_M - 1e-9)
    lo_y = math.floor((y0 * SKY_CELL_UNITS / UNITS_PER_METRE - oy) / SF_CELL_M)
    hi_y = math.floor(((y1 + 1) * SKY_CELL_UNITS / UNITS_PER_METRE - oy) / SF_CELL_M - 1e-9)
    fill = encode(offset_m if outside_m is None else outside_m)
    half = SF_CELL_M / 2
    steps = [half * i / (samples - 1) for i in range(samples)]
    out = bytearray(struct.pack("<4h", lo_x, lo_y, hi_x, hi_y))
    for cx in range(lo_x, hi_x + 1):
        for cy in range(lo_y, hi_y + 1):
            cell = [fill] * 4
            for qx in (0, 1):
                for qy in (0, 1):
                    mx, my = cx * SF_CELL_M + qx * half, cy * SF_CELL_M + qy * half
                    best = None
                    for sx in steps:
                        for sy in steps:
                            px = min(sx, half - 1e-3)
                            py = min(sy, half - 1e-3)
                            h = skyrim_ceiling(mhdt, (mx + px + ox) * UNITS_PER_METRE, (my + py + oy) * UNITS_PER_METRE)
                            if h is not None and (best is None or h > best):
                                best = h
                    if best is not None:
                        cell[starfield_byte(mx + half / 2, my + half / 2)] = encode(best / UNITS_PER_METRE + offset_m)
            out += struct.pack("<4b", *cell)
    return bytes(out)


def ceiling_at(data: bytes, x: float, y: float) -> Optional[float]:
    """Starfield's reading of an MHDT at (x, y) metres (signed bytes), None outside it: the check of from_skyrim."""
    x0, y0, x1, y1 = struct.unpack_from("<4h", data, 0)
    cx, cy = math.floor(x / SF_CELL_M), math.floor(y / SF_CELL_M)
    if not (x0 <= cx <= x1 and y0 <= cy <= y1):
        return None
    i = 8 + 4 * ((cy - y0) + (y1 - y0 + 1) * (cx - x0)) + starfield_byte(x, y)
    return (struct.unpack_from("<b", data, i)[0] - ZERO) * STEP


def with_mhdt(subs, data: bytes):
    """A WRLD's subrecords with its MHDT replaced, or added after the last RNAM / EDID (where Skyrim keeps it)."""
    out = [(s, d) for s, d in subs if s != b"MHDT"]
    at = max([i for i, (s, _d) in enumerate(out) if s in (b"EDID", b"RNAM")] or [-1]) + 1
    return out[:at] + [(b"MHDT", data)] + out[at:]


# ---------------------------------------------------------------------------------------------------------- per cell
# A CELL's own MHDT (verified, agent I: CELL loader FUN_140ae6830; vanilla NewAtlantis cells, right after XCLC,
# 2,504 bytes): float base, then 50 x 50 bytes on a 2 m grid, x-major: byte (lx // 2) * 50 + ly // 2 for a point lx, ly
# metres into the cell; ceiling base + 2 x byte. FUN_140bc1e30 reads it before the world's, so it reaches a planet
# world that copies no world MHDT. A base of FLT_MAX (vanilla) means no data.
CELL_GRID = 50
CELL_STEP_M = 2.0


def cell_mhdt(ceiling, cx: int, cy: int, cell_m: float = SF_CELL_M) -> bytes:
    """A cell's MHDT from ceiling(x, y) (metres, the cell's frame) sampled over each 2 m square (its 4 corners and
    centre, the highest). The base is the lowest ceiling, or lower so the highest fits in 255 steps; a value that
    cannot fit is raised, never lowered."""
    hs = np.empty((CELL_GRID, CELL_GRID))
    for i in range(CELL_GRID):
        for j in range(CELL_GRID):
            x0, y0 = cx * cell_m + i * CELL_STEP_M, cy * cell_m + j * CELL_STEP_M
            hs[i, j] = max(ceiling(x0 + dx, y0 + dy) for dx, dy in
                           ((0, 0), (CELL_STEP_M - 1e-3, 0), (0, CELL_STEP_M - 1e-3),
                            (CELL_STEP_M - 1e-3, CELL_STEP_M - 1e-3), (CELL_STEP_M / 2, CELL_STEP_M / 2)))
    base = math.floor(max(hs.min(), hs.max() - 255 * CELL_STEP_M))
    steps = np.clip(np.ceil((hs - base) / CELL_STEP_M), 0, 255).astype(np.uint8)
    return struct.pack("<f", base) + steps.tobytes()        # row i = x, so x-major as the game reads


def cell_ceiling_at(data: bytes, cx: int, cy: int, x: float, y: float, cell_m: float = SF_CELL_M) -> float:
    """The game's reading of a cell MHDT at (x, y) metres: base + 2 x byte at ((x - cx*100) // 2) * 50 + ..."""
    lx, ly = int(x - cx * cell_m), int(y - cy * cell_m)
    base, = struct.unpack_from("<f", data, 0)
    return base + 2 * data[4 + (lx >> 1) * CELL_GRID + (ly >> 1)]


def with_cell_mhdt(subs, data: bytes):
    """A CELL's subrecords with its MHDT replaced, or added right after XCLC (where vanilla keeps it)."""
    out = [(s, d) for s, d in subs if s != b"MHDT"]
    at = next((i + 1 for i, (s, _d) in enumerate(out) if s == b"XCLC"), len(out))
    return out[:at] + [(b"MHDT", data)] + out[at:]


def skyrim_point_ceiling(mhdt, offset_m: float, origin_m=(0.0, 0.0), z_shift_m: float = 0.0):
    """ceiling(x, y) in the overlay's frame (metres) from Skyrim's MHDT: units / 70 + offset + z_shift (the planet
    world's height shift), or None outside Skyrim's cells."""
    ox, oy = origin_m

    def at(x, y):
        h = skyrim_ceiling(mhdt, (x + ox) * UNITS_PER_METRE, (y + oy) * UNITS_PER_METRE)
        return None if h is None else h / UNITS_PER_METRE + offset_m + z_shift_m
    return at
