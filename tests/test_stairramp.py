"""Stair-helper ramps over stair steps (src/fo4sf/stairramp.py) on synthetic collision meshes, and the wiring into
native Skyrim collision (a layer-31 body when ramps are found, none when the model has its own stair helpers)."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from fo4sf import stairramp as S  # noqa: E402


class Mesh:
    def __init__(self):
        self.P, self.T = [], []

    def quad(self, a, b, c, d):
        i = len(self.P)
        self.P += [a, b, c, d]
        self.T += [(i, i + 1, i + 2), (i, i + 2, i + 3)]

    def box(self, x0, y0, z0, x1, y1, z1):
        """Top, front (y0) and two sides of an axis box (what a step's collision looks like)."""
        self.quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))
        self.quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1))
        self.quad((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1))
        self.quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1))

    def rotated(self, deg, dx=0.0, dy=0.0):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        m = Mesh()
        m.P = [(x * c - y * s + dx, x * s + y * c + dy, z) for x, y, z in self.P]
        m.T = list(self.T)
        return m


def stairs(n=6, rise=0.2, run=0.3, width=1.2, floor=True, landing=True):
    """Floor (y < 0), n steps going up +y, a landing at the top."""
    m = Mesh()
    if floor:
        m.quad((-1.0, -2.0, 0.0), (width + 1.0, -2.0, 0.0), (width + 1.0, 0.0, 0.0), (-1.0, 0.0, 0.0))
    for k in range(n):
        m.box(0.0, k * run, 0.0, width, (k + 1) * run, (k + 1) * rise)
    if landing:
        m.box(-0.5, n * run, 0.0, width + 0.5, n * run + 2.0, (n + 1) * rise)
    return m


def flight(rises, runs, width=1.2, turns=None, floor=True):
    """Floor (y < 0) and steps going up +y with the given rises and runs (metres); turns: per-step rotation (degrees)
    of each step about its own centre (masonry laid a little off, or a curving flight)."""
    m = Mesh()
    if floor:
        m.quad((-1.0, -2.0, 0.0), (width + 1.0, -2.0, 0.0), (width + 1.0, 0.0, 0.0), (-1.0, 0.0, 0.0))
    y = z = 0.0
    for k, (rise, run) in enumerate(zip(rises, runs)):
        z += rise
        s = Mesh()
        s.box(0.0, y, z - rise, width, y + run, z)
        deg = turns[k] if turns else 0.0
        cx, cy = width / 2, y + run / 2
        c, sn = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        base = len(m.P)
        m.P += [((x - cx) * c - (yy - cy) * sn + cx, (x - cx) * sn + (yy - cy) * c + cy, zz) for x, yy, zz in s.P]
        m.T += [(a + base, b + base, d + base) for a, b, d in s.T]
        y += run
    return m


def tread_above_ramp(m, pts, tris):
    """Highest tread vertex above the ramp (metres; negative: the ramp is above every tread it covers)."""
    worst = -1.0
    for t in S.treads(m.P, m.T):
        for x, y in t["pts"]:
            h = z_at(pts, tris, x, y) if tris else None
            if h is not None and t["z"] > 0.01:
                worst = max(worst, t["z"] - h)
    return worst


def z_at(pts, tris, x, y):
    """Height of the ramp under (x, y), or None."""
    for t in tris:
        a, b, c = (pts[i] for i in t)
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        l3 = 1 - l1 - l2
        if min(l1, l2, l3) >= -1e-6:
            return l1 * a[2] + l2 * b[2] + l3 * c[2]
    return None


class RampTests(unittest.TestCase):
    def test_straight_stairs(self):
        m = stairs()
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual(len(rep), 1)
        r = rep[0]
        self.assertEqual(r["steps"], 6)                     # the landing is too deep to count as a step
        self.assertAlmostEqual(r["rise_m"], 0.2)
        self.assertAlmostEqual(r["run_m"], 0.3)
        self.assertAlmostEqual(r["width_m"], 1.2)
        self.assertEqual((r["from_z_m"], r["to_z_m"]), (0.0, 1.4))     # floor in front -> the landing's front edge
        self.assertAlmostEqual(r["slope_deg"], math.degrees(math.atan2(0.2, 0.3)), places=1)
        for k in range(1, 7):                               # through every step's nosing (front edge, top)
            self.assertAlmostEqual(z_at(pts, tris, 0.6, (k - 1) * 0.3 + 1e-4), k * 0.2, places=3)
        a, b, c = (pts[i] for i in tris[0])                 # normal up
        self.assertGreater((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]), 0)

    def test_rotated_and_far_from_origin(self):
        m = stairs(n=4, rise=0.17, run=0.28).rotated(33, 12.5, -40.0)
        _p, _t, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual([r["steps"] for r in rep], [4])
        self.assertAlmostEqual(rep[0]["rise_m"], 0.17)

    def test_without_floor_or_landing_the_ramp_spans_the_steps(self):
        m = stairs(n=5, floor=False, landing=False)
        _p, _t, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual((rep[0]["from_z_m"], rep[0]["to_z_m"]), (0.2, 1.0))

    def test_nothing_for_non_stairs(self):
        m = Mesh()
        m.quad((0, 0, 0), (6, 0, 0), (6, 6, 0), (0, 6, 0))                         # floor
        m.box(1, 1, 0, 2.5, 1.8, 0.75)                                            # table
        m.box(1, 2.2, 0, 2.5, 2.6, 0.45)                                          # bench
        m.box(4, 1, 0, 4.4, 4, 0.3)                                               # a single long low step
        m.quad((0, 7, 0), (1.2, 7, 0), (1.2, 9, 1.2), (0, 9, 1.2))                # an existing ramp
        self.assertEqual(S.stair_ramps(m.P, m.T), ([], [], []))
        two = stairs(n=2)                                                         # two steps: not a flight
        self.assertEqual(S.stair_ramps(two.P, two.T)[2], [])

    def test_two_tall_steps_and_a_platform_edge(self):
        """Bleak Falls' log stairs (NorPlatWallStair01): two 0.34 m steps and the edge of the platform, whose posts at
        both ends make it one wide region centred behind the steps; no floor in the model."""
        m = Mesh()
        m.box(0.0, 0.0, 0.0, 2.7, 0.42, 0.23)                              # log 1
        m.box(0.0, 0.44, 0.23, 2.7, 0.74, 0.57)                            # log 2
        m.box(0.3, 0.84, 0.57, 2.4, 0.92, 0.91)                            # the platform's edge
        m.box(-0.5, 0.40, 0.0, -0.05, 0.92, 0.91)                          # posts beside both ends, flush with it
        m.box(2.75, 0.40, 0.0, 3.2, 0.92, 0.91)
        m.quad((-0.5, 0.92, 0.91), (3.2, 0.92, 0.91), (3.2, 0.95, 0.91), (-0.5, 0.95, 0.91))   # joins them
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual(len(rep), 1)
        self.assertEqual(rep[0]["steps"], 2)
        self.assertEqual((rep[0]["from_z_m"], rep[0]["to_z_m"]), (0.23, 0.91))
        self.assertLessEqual(rep[0]["slope_deg"], S.MAX_SLOPE)
        self.assertAlmostEqual(z_at(pts, tris, 1.35, 0.84 - 1e-4), 0.91, places=2)    # up to the platform's edge
        self.assertEqual(max(p[1] for p in pts), 0.84)
        self.assertLessEqual(tread_above_ramp(m, pts, tris), 0.001)

    def test_two_low_steps_and_a_landing_stay_as_they_are(self):
        # Starfield climbs 0.2 m rises unaided (its helper-less flights); only taller two-step pieces get a ramp
        self.assertEqual(S.stair_ramps(*(lambda m: (m.P, m.T))(stairs(n=2, rise=0.2)))[2], [])
        tall = stairs(n=2, rise=0.34, run=0.4)
        self.assertEqual([r["steps"] for r in S.stair_ramps(tall.P, tall.T)[2]], [2])
        bare = stairs(n=2, rise=0.34, run=0.4, landing=False)                 # no landing: two steps are no flight
        self.assertEqual(S.stair_ramps(bare.P, bare.T)[2], [])

    def test_a_shelf_over_a_shelf_is_no_landing(self):
        """Solitude's smdcwalshelf01: a low trim, a board 0.34 m up and another board right above it."""
        m = Mesh()
        m.box(0.0, 0.0, 0.0, 3.0, 0.11, 0.115)
        m.box(0.0, 0.11, 0.0, 3.0, 0.6, 0.458)
        m.box(0.0, 0.11, 0.8, 3.0, 0.6, 0.855)
        self.assertEqual(S.stair_ramps(m.P, m.T)[2], [])

    def test_broken_flight_in_slices(self):
        """Steps missing their left or right part in turn (Bleak Falls' hall stairs): slices across the usual width,
        each through the steps that reach into it, nowhere under a tread."""
        m = Mesh()
        for k in range(6):
            x0, x1 = (0.0, 4.0) if k % 3 == 0 else (0.0, 3.0) if k % 3 == 1 else (1.0, 4.0)
            m.box(x0, k * 0.4, 0.0, x1, (k + 1) * 0.4, (k + 1) * 0.3)
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual(len(rep), 1)
        self.assertEqual(rep[0]["slices"], 4)
        self.assertAlmostEqual(rep[0]["width_m"], 4.0)
        self.assertLessEqual(rep[0]["slope_deg"], S.MAX_SLOPE)
        self.assertLessEqual(tread_above_ramp(m, pts, tris), 0.001)
        for x in (2.0, 3.8):                                              # up to the top step (right part only)
            self.assertAlmostEqual(z_at(pts, tris, x, 2.0 - 1e-4), 1.8, places=2)
        self.assertAlmostEqual(z_at(pts, tris, 0.2, 1.6 - 1e-4), 1.5, places=2)   # the left slice: the last left step

    def test_two_flights(self):
        a = stairs(n=4)
        b = stairs(n=5, rise=0.18, run=0.32).rotated(90, 20.0, 0.0)
        m = Mesh()
        m.P = a.P + b.P
        m.T = a.T + [(i + len(a.P), j + len(a.P), k + len(a.P)) for i, j, k in b.T]
        _p, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual(sorted(r["steps"] for r in rep), [4, 5])
        self.assertEqual(len(tris), 4)

    def test_steps_laid_alternately_off_axis_stay_one_flight(self):
        # rectangle angles of 1 and 179 degrees: the same line, opposite normals (a per-step sign broke the chain after
        # two steps, and the steps after never started their own: Windhelm's / the Ratway's hall stairs got no ramp)
        m = flight([0.2] * 7, [0.3] * 7, turns=[1, -1, 1, -1, 1, -1, 1])
        for deg in (0, 30, 90, 180, 271):
            _p, _t, rep = S.stair_ramps(*vars(m.rotated(deg)).values())
            self.assertEqual([r["steps"] for r in rep], [7], deg)

    def test_uneven_rises_no_tread_above_the_ramp(self):
        m = flight([0.2, 0.28, 0.12, 0.27, 0.2, 0.25], [0.3] * 6)     # each step under MAX_SLOPE
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual([r["steps"] for r in rep], [6])
        self.assertLessEqual(tread_above_ramp(m, pts, tris), 0.011)   # one plane would let 6 cm of steps through
        self.assertGreater(rep[0]["segments"], 1)                    # it bends with the flight instead of floating
        self.assertLessEqual(rep[0]["max_lift_m"], 0.01)

    def test_steep_flight_laid_back_to_max_slope(self):
        m = flight([0.35] * 8, [0.30] * 8)                           # 49 degrees (Riften's second-floor stairs)
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        r = rep[0]
        self.assertAlmostEqual(r["slope_deg"], S.MAX_SLOPE, places=1)
        self.assertLessEqual(tread_above_ramp(m, pts, tris), 0.001)
        self.assertEqual((r["from_z_m"], r["to_z_m"]), (0.0, 2.8))    # floor to the top step: the top stays
        ys = [p[1] for p in pts]
        self.assertLess(min(ys), -0.30 - 0.1)                       # it starts further out over the floor
        self.assertGreater(r["max_lift_m"], 0.1)

    def test_deep_treads(self):
        for run in (0.78, 0.87):                                     # Dawnguard tower 0.76, Imperial tower 0.75-0.87
            m = flight([0.23] * 6, [run] * 6, width=2.3)
            self.assertEqual([r["steps"] for r in S.stair_ramps(m.P, m.T)[2]], [6], run)

    def test_strip_at_the_foot_of_a_riser_is_not_a_step(self):
        m = flight([0.33] * 5, [0.6] * 5, width=3.5, floor=False)
        m.quad((-1.0, -2.0, -0.33), (4.5, -2.0, -0.33), (4.5, -0.0, -0.33), (-1.0, -0.0, -0.33))
        m.box(0.5, 0.0, -0.33, 2.5, 0.23, 0.0)                       # front edge in line with the first step's
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual([r["steps"] for r in rep], [5])
        hs = [z_at(pts, tris, 1.75, y / 10) for y in range(-5, 30)]
        hs = [h for h in hs if h is not None]
        self.assertEqual(hs, sorted(hs))                             # never dips

    def test_a_partial_tread_keeps_the_flight(self):
        # step 3 only on the left, step 5 only on the right (treads in pieces, one piece linked): nothing is shared by
        # every step, the median step's width is kept (Imperial exterior stairs lost a 7-step flight to the intersection)
        m = flight([0.2] * 6, [0.3] * 6, width=3.0)
        for z, keep in ((0.6, (0.0, 1.0)), (1.0, (2.0, 3.0))):
            tops = {k for k, t in enumerate(m.T) if all(abs(m.P[i][2] - z) < 1e-6 for i in t)}
            m.T = [t for k, t in enumerate(m.T) if k not in tops]
            m.quad((keep[0], (z / 0.2 - 1) * 0.3, z), (keep[1], (z / 0.2 - 1) * 0.3, z),
                   (keep[1], z / 0.2 * 0.3, z), (keep[0], z / 0.2 * 0.3, z))
        _p, _t, rep = S.stair_ramps(m.P, m.T)
        self.assertEqual([r["steps"] for r in rep], [6])
        self.assertAlmostEqual(rep[0]["width_m"], 3.0)

    def test_gently_curving_flight(self):
        m = flight([0.2] * 8, [0.35] * 8, width=2.0, turns=[3 * k for k in range(8)])
        pts, tris, rep = S.stair_ramps(m.P, m.T)
        self.assertTrue(rep)
        self.assertLessEqual(tread_above_ramp(m, pts, tris), 0.011)

    def test_ramp_profile(self):
        prof = S.ramp_profile([(0.0, 0.0), (1.0, 0.5), (1.5, 2.0), (2.5, 2.4), (3.5, 2.3)], max_slope=45.0, tol=0.0)
        f = lambda d: S._height(prof, d)                             # noqa: E731
        for d, z in [(1.0, 0.5), (1.5, 2.0), (2.5, 2.4), (3.5, 2.3)]:
            self.assertGreaterEqual(f(d), z - 1e-9)                  # nowhere under a nosing
        for a, b in zip(prof, prof[1:]):
            self.assertLessEqual(b[1] - a[1], (b[0] - a[0]) + 1e-9)  # nowhere steeper than 45
            self.assertGreaterEqual(b[1], a[1])                      # never down
        self.assertEqual(prof[0][1], 0.0)
        self.assertLess(prof[0][0], 0.0)                             # laid back: starts before the first point
        self.assertEqual(S.ramp_profile([(0, 0), (1, 0.5), (2, 1.0), (3, 1.5)]), [(0, 0), (3, 1.5)])   # one plane

    def test_min_rect(self):
        ang, length, depth, centre = S.min_rect([(0, 0), (2, 0), (2, 0.5), (0, 0.5), (1, 0.25)])
        self.assertAlmostEqual(ang % math.pi, 0.0)
        self.assertEqual((round(length, 6), round(depth, 6)), (2.0, 0.5))
        self.assertAlmostEqual(centre[0], 1.0)


def lumpy_stair(steps=8, width=2.0, floor=True):
    """A stair whose collision is a slope (NorPitWallFrontStairs01): per step a 59-degree face rising 0.2 m over
    0.12 m, then a tread leaning back 26.6 degrees (0.1 m over 0.2 m); 43.2 degrees overall, up +y; floor below (y < 0)
    and a landing above."""
    m = Mesh()
    if floor:
        m.quad((-1.0, -2.0, 0.0), (width + 1.0, -2.0, 0.0), (width + 1.0, 0.0, 0.0), (-1.0, 0.0, 0.0))
    y = z = 0.0
    for _k in range(steps):
        m.quad((0.0, y, z), (width, y, z), (width, y + 0.12, z + 0.2), (0.0, y + 0.12, z + 0.2))
        m.quad((0.0, y + 0.12, z + 0.2), (width, y + 0.12, z + 0.2), (width, y + 0.32, z + 0.3), (0.0, y + 0.32, z + 0.3))
        y, z = y + 0.32, z + 0.3
    m.quad((-0.5, y, z), (width + 0.5, y, z), (width + 0.5, y + 2.0, z), (-0.5, y + 2.0, z))
    return m


class SlopeStairTests(unittest.TestCase):
    def test_a_stair_slope_gets_a_ramp_within_the_cap(self):
        m = lumpy_stair()
        pts, tris, rep = S.model_ramps(m.P, m.T, r"Dungeons\Nordic\Pits\NorPitWallFrontStairs01.nif")
        self.assertEqual(len(rep), 1)
        self.assertTrue(rep[0]["slope"])
        self.assertEqual(rep[0]["slope_deg"], S.SLOPE_MAX)
        self.assertAlmostEqual(rep[0]["rise_m"], 2.4, places=3)
        self.assertGreater(rep[0]["runout_m"], 0.2)
        for t in tris:
            a, b, c = (pts[i] for i in t)
            n = S._cross(S._sub(b, a), S._sub(c, a))
            self.assertGreater(n[2], 0.0)                                   # faces up
            slope = math.degrees(math.acos(n[2] / math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)))
            self.assertLessEqual(slope, S.SLOPE_MAX + 0.05)
        for x, y, z in m.P:                                                  # nothing pokes through it
            h = z_at(pts, tris, x, y)
            if h is not None and 0.0 < x < 2.0:
                self.assertGreaterEqual(h, z - 1e-3)
        top = max(z_at(pts, tris, 1.0, y / 100) or -9 for y in range(0, 257))
        self.assertGreater(top, 2.35)                                        # reaches the landing (grid: a lip of cm)
        foot = z_at(pts, tris, 1.0, -rep[0]["runout_m"] + 0.01)
        self.assertIsNotNone(foot)
        self.assertLess(foot, 0.05)                                         # and comes down to the floor

    def test_only_models_named_as_stairs(self):
        m = lumpy_stair()
        self.assertEqual(S.model_ramps(m.P, m.T, r"Landscape\Rocks\RockCliff04.nif")[2], [])
        self.assertEqual(S.model_ramps(m.P, m.T)[2], [])

    def test_a_smooth_slope_is_left_alone(self):
        m = Mesh()
        m.quad((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 3.0, 1.7), (0.0, 3.0, 1.7))   # 29.5 degrees, no steep faces
        self.assertEqual(S.model_ramps(m.P, m.T, "CaveStairs01.nif")[2], [])

    def test_a_stair_with_steps_keeps_its_flight_ramp(self):
        m = stairs(n=6)
        rep = S.model_ramps(m.P, m.T, "NorHallStairs01.nif")[2]
        self.assertEqual(rep[0]["steps"], 6)
        self.assertNotIn("slope", rep[0])

    def test_a_rim_beside_the_slope_is_not_part_of_it(self):
        m = lumpy_stair()
        # a rim facing sideways, sharing the stair's edge corners at x = 0
        y = z = 0.0
        for _k in range(8):
            m.quad((0.0, y, z), (0.0, y + 0.32, z + 0.3), (-0.4, y + 0.32, z + 0.6), (-0.4, y, z + 0.3))
            y, z = y + 0.32, z + 0.3
        rep = S.model_ramps(m.P, m.T, "NorPitWallFrontStairs01.nif")[2]
        self.assertEqual(len(rep), 1)
        self.assertAlmostEqual(rep[0]["max_lift_m"], S.model_ramps(*lumpy_stair().__dict__.values(),
                                                                   "NorPitWallFrontStairs01.nif")[2][0]["max_lift_m"],
                               places=3)


class WiringTests(unittest.TestCase):
    def run_native(self, bodies, **kw):
        from fo4sf import meshcollision, skyrimconvert, skyrimnif
        calls = []
        orig = skyrimnif.collision_bodies, meshcollision.mesh_body
        try:
            skyrimnif.collision_bodies = lambda src, report: bodies
            meshcollision.mesh_body = lambda pts, tris, tmpl, layer=None: calls.append((layer, len(tris))) or b"blob"
            report = {}
            blobs = skyrimconvert.native_collision(None, b"tmpl", report, **kw)
        finally:
            skyrimnif.collision_bodies, meshcollision.mesh_body = orig
        return blobs, calls, report

    def skyrim_units(self, m):
        from fo4sf import skyrimconvert
        return [(x / skyrimconvert.UNIT, y / skyrimconvert.UNIT, z / skyrimconvert.UNIT) for x, y, z in m.P], m.T

    def test_ramp_body_on_the_stair_layer(self):
        pts, tris = self.skyrim_units(stairs(n=5))
        blobs, calls, report = self.run_native([(1, pts, tris)])
        self.assertEqual(calls, [(1, len(tris)), (31, 2)])
        self.assertEqual(len(blobs), 2)
        self.assertEqual(report["stair_ramps"][0]["steps"], 5)
        self.assertEqual(report["bodies"], 2)

    def test_the_model_name_reaches_the_slope_ramps(self):
        pts, tris = self.skyrim_units(lumpy_stair())
        _b, calls, report = self.run_native([(1, pts, tris)], name=r"Dungeons\Nordic\Pits\NorPitWallFrontStairs01.nif")
        self.assertEqual(calls[-1][0], 31)
        self.assertTrue(report["stair_ramps"][0]["slope"])
        _b, calls, _r = self.run_native([(1, pts, tris)], name=r"Landscape\Rocks\RockCliff04.nif")
        self.assertEqual([c[0] for c in calls], [1])

    def test_layer_option_and_off(self):
        pts, tris = self.skyrim_units(stairs(n=5))
        self.assertEqual(self.run_native([(1, pts, tris)], stair_layer=1)[1][-1], (1, 2))
        blobs, calls, report = self.run_native([(1, pts, tris)], stair_layer=None)
        self.assertEqual((len(blobs), "stair_ramps" in report), (1, False))

    def test_models_with_their_own_stair_helpers_get_none(self):
        pts, tris = self.skyrim_units(stairs(n=5))
        _b, calls, report = self.run_native([(1, pts, tris), (31, pts[:3], [(0, 1, 2)])])
        self.assertEqual([c[0] for c in calls], [1, 31])
        self.assertNotIn("stair_ramps", report)

    def test_cli_option(self):
        import types
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "terrain"))
        import make_skyrim_objects as so
        self.assertEqual(so.stair_layer(types.SimpleNamespace(stair_ramp_layer=31)), 31)
        self.assertIsNone(so.stair_layer(types.SimpleNamespace(stair_ramp_layer=0)))
        self.assertEqual(so.stair_layer(types.SimpleNamespace()), 31)


if __name__ == "__main__":
    unittest.main()
