"""The water tower in the middle of the skid pad: Import/World/Steel/SM_WaterTower.glb, a "watersphere", the small towns' tank on one leg (Chicago Bridge &
Iron's of the fifties and later), 26 m high, white paint going to rust at its seams. It stands where the simulation has its column (world.json, kind Tower: 3 m
wide), so its foot is 3 m across and nothing else of it is within a car's reach.

Usage: python steel_tower.py            Axes: metres, y up, the origin on the ground under its middle."""
import math

import numpy as np

import steel_kit as k

UPRIGHT = dict(x=(1, 0, 0), y=(0, 0, -1), z=(0, 1, 0))      # a lathe's z axis stood up
WHITE, BAND = (0.96, 0.97, 0.94), (0.12, 0.21, 0.31)
FOOT, STEM, BALL, MIDDLE, LEG = 1.42, 0.86, 4.15, 21.3, 15.2


def turned(profile, seg): return k.lathe(profile, seg).moved(**UPRIGHT)


def outline():
    """(r, z) from the ground plate to the top of the ball."""
    foot = [(STEM + (FOOT - STEM) * (1 - z / 3.8) ** 2.3, z) for z in np.linspace(0.02, 3.8, 77)]
    stem = [(STEM, z) for z in np.arange(3.86, LEG, 0.06)]
    a0 = 0.62                                                 # where the neck runs out into the ball, measured from its lowest point
    p0, p1 = np.array([STEM, LEG]), np.array([BALL * math.sin(a0), MIDDLE - BALL * math.cos(a0)])
    t0, t1 = np.array([0.0, 2.4]), np.array([math.cos(a0), math.sin(a0)]) * 2.6
    t = np.linspace(0, 1, 40)[:, None]
    neck = (2 * t ** 3 - 3 * t ** 2 + 1) * p0 + (t ** 3 - 2 * t ** 2 + t) * t0 + (3 * t ** 2 - 2 * t ** 3) * p1 + (t ** 3 - t ** 2) * t1
    ball = [(BALL * math.sin(a), MIDDLE - BALL * math.cos(a)) for a in np.linspace(a0, math.pi - 0.02, 190)[1:]]
    return np.array(foot + stem + neck.tolist() + ball)


def ring(r, z, size, seg=160):
    """A weld's bead round the tower."""
    a = np.linspace(0, 2 * math.pi, seg + 1)
    pts = np.stack([r * np.cos(a), np.full_like(a, z), r * np.sin(a)], 1)
    return k.pipe(pts, size, 6)


def main():
    t = k.Asset("SM_WaterTower", 77)
    line = outline()
    body = turned(line, 220)
    # The blue band the county painted round the ball's waist, long chalked: a colour of the same skin, for two skins a finger apart flicker from afar.
    waist = np.abs(body.v[:, 1] - MIDDLE) < 0.56
    t.add(body, "W_Steel_Paint", np.where(waist[:, None], BAND, WHITE), flat=True)
    # The seams: the plates' courses round the stem and the ball, the ball's petals.
    up = np.cumsum(np.r_[0, np.linalg.norm(np.diff(line, axis=0), axis=1)])
    for s in np.arange(2.4, up[-1] - 1.0, 2.4):
        r, z = np.interp(s, up, line[:, 0]), np.interp(s, up, line[:, 1])
        t.add(ring(r, z, 0.011), "W_Steel_Paint", WHITE, wear=0.10)
        # Here and there along a seam the paint has let go; evenly spaced they would read as bricks from afar.
        b = np.random.default_rng(int(s * 100)).uniform(0, 2 * math.pi, max(1, int(2 * math.pi * r / 3.2)))
        t.rust(np.stack([r * np.cos(b), np.full_like(b, z), r * np.sin(b)], 1), 0.24, 0.028, 1.3)
    for i in range(12):
        b = i * math.pi / 6
        x = np.linspace(0.75, math.pi - 0.25, 60)
        pts = np.stack([BALL * np.sin(x) * math.cos(b), MIDDLE - BALL * np.cos(x), BALL * np.sin(x) * math.sin(b)], 1)
        t.add(k.pipe(pts, 0.009, 6), "W_Steel_Paint", WHITE, wear=0.10)
    # The foot: a base ring with its bolts on a round of concrete.
    t.add(turned([(FOOT + 0.10, 0.0), (FOOT + 0.10, 0.045), (FOOT + 0.10, 0.045), (FOOT - 0.05, 0.045)], 96), "W_Steel_Paint", WHITE, wear=0.3)
    c = np.arange(20) * 2 * math.pi / 20
    t.bolts(np.stack([(FOOT + 0.055) * np.cos(c), np.full(20, 0.045), (FOOT + 0.055) * np.sin(c)], 1), (0, 1, 0), 0.036, nut=True, bleed=0.6)
    t.add(k.cast(turned([(1.62, -0.60), (1.62, -0.03), (1.60, 0.0), (1.60, 0.0), (1.30, 0.0)], 72), 5, 0.004), "W_Steel_Concrete", (0.95, 0.94, 0.90))
    # The door in the foot, its frame following the flare; the lamp over it; the pipe that carries off what overflows.
    door = k.Part(*[getattr(k.plate(k.rect(0.62, 1.55), 0.03, r=0.004, sub=0.08), n) for n in ("v", "n", "uv", "f", "e")])
    lean = math.atan2(np.interp(0.4, line[:80, 1], line[:80, 0]) - np.interp(1.9, line[:80, 1], line[:80, 0]), 1.5)
    out = np.array([0.0, math.sin(lean), math.cos(lean)])
    along = np.array([0.0, math.cos(lean), -math.sin(lean)])
    at = np.array([0.0, 1.12, np.interp(1.12, line[:80, 1], line[:80, 0]) + 0.012])
    t.add(k.Part(door.v @ np.array([(1, 0, 0), along, out]) + at, door.n @ np.array([(1, 0, 0), along, out]), door.uv, door.f, door.e), "W_Steel_Paint", (0.50, 0.52, 0.50), wear=0.12)
    frame = k.pipe(np.array([at + x * np.array([1.0, 0, 0]) + y * along + out * 0.01 for x, y in ((-0.36, -0.80), (-0.36, 0.82), (0.36, 0.82), (0.36, -0.80))]), 0.024, 8, caps=True)
    t.add(frame, "W_Steel_Paint", WHITE, wear=0.1)
    t.add(k.tube(at + 0.22 * np.array([1.0, 0, 0]) + out * 0.02, at + 0.22 * np.array([1.0, 0, 0]) + out * 0.075, 0.018, 10, caps=True), "W_Steel_Galv", wear=0.2)
    d = 0.7
    side = np.array([math.cos(d), 0.0, math.sin(d)])
    run = [side * (np.interp(z, line[:, 1], line[:, 0]) + 0.13) + np.array([0, z, 0]) for z in np.r_[np.linspace(16.6, 3.9, 60), np.linspace(3.8, 0.55, 40)]]
    run += [run[-1] + side * x + np.array([0, -y, 0]) for x, y in ((0.03, 0.09), (0.10, 0.17), (0.19, 0.22), (0.30, 0.24))]
    t.add(k.pipe(np.array(run), 0.055, 14, caps=True), "W_Steel_Paint", WHITE, wear=0.06)
    for z in np.arange(1.6, 16.0, 2.4):
        r = np.interp(z, line[:, 1], line[:, 0])
        t.add(k.beam(k.flat(0.06, 0.01), side * (r - 0.02) + np.array([0, z, 0]), side * (r + 0.10) + np.array([0, z, 0])), "W_Steel_Paint", WHITE, wear=0.35)
        t.rust(side * (r + 0.01) + np.array([0, z, 0]), 0.8, 0.05, 1.4)
    # The top: hatch, vent, the rail round them, the red lamp for the airmen.
    top = MIDDLE + BALL
    t.add(turned([(0.34, top - 0.05), (0.34, top + 0.16), (0.34, top + 0.16), (0.40, top + 0.17), (0.40, top + 0.21), (0.40, top + 0.21), (0.0, top + 0.27)], 32), "W_Steel_Paint", WHITE, wear=0.15)
    for i in range(10):
        b = i * math.pi / 5
        foot = np.array([1.15 * math.cos(b), MIDDLE + math.sqrt(BALL ** 2 - 1.15 ** 2) - 0.02, 1.15 * math.sin(b)])
        t.add(k.tube(foot, foot + (0, 1.1, 0), 0.021, 8, caps=True), "W_Steel_Paint", WHITE, wear=0.1)
        t.rust(foot, 0.7, 0.05, 1.2)
    for h in (0.55, 1.08):
        t.add(ring(1.15, MIDDLE + math.sqrt(BALL ** 2 - 1.15 ** 2) - 0.02 + h, 0.019, 60), "W_Steel_Paint", WHITE, wear=0.08)
    t.add(k.tube((0.62, top - 0.1, 0), (0.62, top + 0.9, 0), 0.02, 8), "W_Steel_Galv")
    t.add(k.lathe([(0.055, 0.0), (0.07, 0.02), (0.075, 0.10), (0.05, 0.17), (0.0, 0.19)], 16).moved(o=(0.62, top + 0.9, 0), **UPRIGHT), "W_Steel_Lens", (0.55, 0.02, 0.015), keep=True)
    ground = np.array([(-30.0, 0, -30), (30, 0, -30), (30, 0, 30), (-30, 0, 30)]), np.array([(0, 2, 1), (0, 3, 2)])
    t.finish(ground=ground, ao=(0.25, 3.0), samples=32, grime=0.35)


main()
