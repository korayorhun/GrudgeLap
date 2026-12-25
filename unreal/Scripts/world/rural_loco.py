"""The train's locomotive (called by rural_train.py): a four-axle diesel road switcher of about 1953, short hood ahead, faded red with a
cream band, black below the deck. Its lines are those of the class, shortened to the 15.5 m the game leaves for it; owner and number are
invented. Frame as in rural_cars.py; the headlamp sits at (0, 3.8, 5.95), where the old one shone."""
import os

import numpy as np

from rural_cars import (COUPLER, FRONT, GLASS, GLAZE, PAINT, PLAN, RUST, SIDE, STEEL, UNDER, WOOD, _bent, coat, coil, coupler, flaking, hose, letters, rusty, stain, weather, wheel)
from rural_lib import ROOT, TAU, Mesh, box, curve, extrude, grid_faces, grid_line, lathe, loft, mix, noise, normals_of, peel, rivets, rotation, rounded, sheet, smooth, tube, unit, write_glb

RED, CREAM = np.array([0.235, 0.036, 0.026]) / 0.8, np.array([0.62, 0.50, 0.30]) / 0.8
BLACK = np.array([0.034, 0.032, 0.031])
DECK, HOOD, EDGE = 1.66, 4.02, 0.92              # walkway, top of the hoods, half their width
R = 0.508                                        # 40 inch wheels


def hood_section(w=EDGE, top=HOOD, y0=DECK, r=0.17, steps=6):
    """Half round corners on a flat top: the ring from the left foot over the roof to the right foot."""
    a = np.linspace(np.pi, np.pi / 2, steps + 1)
    left = [(-w, y) for y in np.linspace(y0, top - r, 22)[:-1]] + [(-w + r + r * np.cos(t), top - r + r * np.sin(t)) for t in a]
    roof = [(x, top + 0.018 * (1 - (x / (w - r)) ** 2)) for x in np.linspace(-w + r, w - r, 13)[1:-1]]
    right = [(-x, y) for x, y in left[::-1]]
    return np.array(left + roof + right)


def livery(p):
    """Red with a cream band low on the hoods, black below the deck."""
    band = (p[:, 1] > 2.02) & (p[:, 1] < 2.20)
    c = np.where(band[:, None], CREAM, RED)
    return np.where((p[:, 1] < DECK + 0.005)[:, None], BLACK, c)


def hatch(m, paint, side, z0, z1, y0, y1, x=EDGE, louvres=(), handle=1, tag="door"):
    """A hood door: a thin panel proud of the hood, hinges, a latch, pressed louvres (spans of y)."""
    s = side
    w, h = z1 - z0, y1 - y0
    outline = rounded([(z0, y0), (z1, y0), (z1, y1), (z0, y1)], 0.03, 3)
    n = len(m.blocks)
    extrude(m, PAINT, outline, 0.0, 0.011, frame=SIDE(s), at=(s * x, 0, 0), bevel=0.003, step=0.09, inner=0.075, back=False, tag=tag)
    for a, b in louvres:
        for y in np.arange(a, b, 0.062):
            # One louvre: a slit under a small hood pressed out of the sheet.
            zz = np.linspace(z0 + 0.07, z1 - 0.07, 9)
            end = np.clip(np.minimum(zz - zz[0], zz[-1] - zz) / 0.03, 0, 1) ** 0.5
            top = np.stack([np.full(9, s * (x + 0.012)), np.full(9, y + 0.040), zz], 1)
            lip = np.stack([s * (x + 0.012 + 0.020 * end), np.full(9, y + 0.008), zz], 1)
            back = np.stack([np.full(9, s * (x + 0.012)), np.full(9, y + 0.004), zz], 1)
            for q, tone in (((top, lip), 1.0), ((lip, back), 0.12)):
                g = np.array(q).reshape(-1, 3)
                f = grid_faces(2, 9)
                nn = normals_of(g, f)
                if (nn[:, 0] * s).sum() < 0:
                    f, nn = f[:, ::-1], -nn
                m.add(PAINT, g, f, nn, None, 1.0 if tone == 1 else np.array([0.1, 0.1, 0.1]), tag="louvre" if tone == 1 else "slit")
    for b in m.blocks[n:]:
        if b["tag"] != "slit":
            b["c"][:, :3] = paint(b["p"]) * (0.96 if b["tag"] == tag else 0.9)
        else:
            b["c"][:, :3] = 0.015
    hz = z0 + 0.012 if handle > 0 else z1 - 0.012
    for y in (y0 + 0.16, (y0 + y1) / 2, y1 - 0.16):
        tube(m, PAINT, [(s * (x + 0.014), y - 0.045, hz), (s * (x + 0.014), y + 0.045, hz)], 0.0085, 6, paint(np.array([[s * x, y, hz]]))[0] * 0.8, tag="hinge")
    lz = z1 - 0.055 if handle > 0 else z0 + 0.055
    for y in ((y0 + y1) / 2 + 0.05,):
        lathe(m, PAINT, [(0.028, 0), (0.028, 0.008), (0.014, 0.012), (0.014, 0.030), (0.0005, 0.032)], 12, (s * (x + 0.010), y, lz), (s, 0, 0), c=paint(np.array([[s * x, y, lz]]))[0] * 0.7, hard=(1, 2), tag="latch")
        box(m, PAINT, (0.012, 0.10, 0.018), (s * (x + 0.040), y - 0.03, lz), 0.004, paint(np.array([[s * x, y, lz]]))[0] * 0.75, tag="latch")


def fan(m, x, z, y, r, rng, blades=7):
    """A cooling fan on the hood: its ring, the grille over it, the blades in the dark below."""
    lathe(m, PAINT, [(r + 0.055, 0), (r + 0.045, 0.10), (r + 0.030, 0.125), (r + 0.004, 0.125), (r, 0.115), (r, -0.02)], 44, (x, y, z), c=RED * 0.62, hard=(2, 3), tag="fan")
    lathe(m, PAINT, [(0.0005, -0.015), (r, -0.015)][::-1], 28, (x, y, z), c=(0.010, 0.010, 0.010), tag="slit")
    for k in range(blades):
        a = TAU * k / blades
        d, t = np.array([np.cos(a), 0, np.sin(a)]), np.array([-np.sin(a), 0, np.cos(a)])
        q = np.array([[d * u * r + t * w * (0.10 + 0.05 * u) + np.array([0, 0.045 + w * 0.05, 0]) for w in (-1, 0, 1)] for u in (0.16, 0.5, 0.96)]) + (x, y, z)
        f = grid_faces(3, 3)
        nn = normals_of(q.reshape(-1, 3), f)
        if nn[:, 1].sum() < 0:
            f, nn = f[:, ::-1], -nn
        m.add(PAINT, q.reshape(-1, 3), f, nn, None, (0.06, 0.055, 0.05), tag="blade")
        m.add(PAINT, q.reshape(-1, 3) - nn * 0.004, f[:, ::-1], -nn, None, (0.04, 0.036, 0.033), tag="blade")
    lathe(m, PAINT, [(0.16 * r, 0), (0.16 * r, 0.075), (0.0005, 0.085)], 18, (x, y, z), c=(0.08, 0.072, 0.066), hard=(1,), tag="blade")
    a = np.linspace(0, TAU, 37)
    for q in np.linspace(0.22, 0.97, 6) * r:
        tube(m, PAINT, np.stack([x + q * np.cos(a), np.full(37, y + 0.128), z + q * np.sin(a)], 1), 0.0048, 5, (0.14, 0.11, 0.095), caps=False, tag="grille")
    for k in range(8):
        b = TAU * k / 8 + 0.2
        tube(m, PAINT, [(x + 0.2 * r * np.cos(b), y + 0.134, z + 0.2 * r * np.sin(b)), (x + (r + 0.02) * np.cos(b), y + 0.130, z + (r + 0.02) * np.sin(b))], 0.0062, 5, (0.14, 0.11, 0.095), tag="grille")


def screen(m, paint, s, z0, z1, y0, y1, slats=22, x=EDGE):
    """The radiators' shutters behind their frame, high on the hood's side."""
    box(m, PAINT, (0.012, y1 - y0, z1 - z0), (s * (x + 0.003), (y0 + y1) / 2, (z0 + z1) / 2), 0.0, (0.020, 0.018, 0.017), tag="slit")
    for y in np.linspace(y0 + 0.03, y1 - 0.03, slats):
        r = rotation((0, 0, 1), s * 32)
        box(m, PAINT, (0.040, 0.0035, z1 - z0 - 0.02), (s * (x + 0.022), y, (z0 + z1) / 2), 0.0008, RED * 0.55, matrix=r, cells=0.12, tag="shutter")
    for z in np.linspace(z0, z1, 4):
        box(m, PAINT, (0.052, y1 - y0 + 0.05, 0.030), (s * (x + 0.022), (y0 + y1) / 2, z), 0.004, RED * 0.85, cells=0.1, tag="frame_")
    for y in (y0 - 0.01, y1 + 0.01):
        box(m, PAINT, (0.052, 0.034, z1 - z0 + 0.03), (s * (x + 0.022), y, (z0 + z1) / 2), 0.004, RED * 0.85, cells=0.1, tag="frame_")


def blomberg(rng, seed):
    """A passenger-riding two-axle truck: frame hung on coil springs, the bolster on long swing hangers with leaf springs outside."""
    m = Mesh()
    base, X = 1.37, 1.02
    tone = UNDER * 1.05
    # The frame's side: straight over the wheels, dropped between them, arms that end over the axles' boxes.
    half = [(0, 0.905), (0.60, 0.905), (0.86, 0.93), (1.02, 0.985), (1.74, 0.985), (1.80, 0.955), (1.80, 0.80), (1.70, 0.755), (1.63, 0.745), (1.60, 0.70), (1.59, 0.44), (1.56, 0.42), (1.16, 0.42), (1.13, 0.44), (1.12, 0.60),
            (1.02, 0.63), (0.86, 0.615), (0.70, 0.55), (0.55, 0.535), (0, 0.535)]
    window = rounded([(-0.36, 0.60), (0.36, 0.60), (0.40, 0.66), (0.40, 0.80), (0.34, 0.845), (-0.34, 0.845), (-0.40, 0.80), (-0.40, 0.66)], 0.03, 3)
    slot = rounded([(1.205, 0.45), (1.515, 0.45), (1.515, 0.845), (1.47, 0.885), (1.25, 0.885), (1.205, 0.845)], 0.02, 3)
    out = rounded(half + [(-z, y) for z, y in half[-2:0:-1]], 0.028, 3)
    for s in (-1, 1):
        extrude(m, PAINT, out, -0.055, 0.050, holes=(window, slot, slot * (-1, 1)), frame=SIDE(s), at=(s * X, 0, 0), bevel=0.012, c=tone, step=0.06, inner=0.08, tag="frame")
        for a, b in ((-1.78, -1.0), (1.0, 1.78)):
            tube(m, PAINT, [(s * (X + 0.05), 0.965, a), (s * (X + 0.05), 0.965, b)], 0.024, 7, tone * 1.1, squash=0.7, tag="frame")
        tube(m, PAINT, curve([(s * (X + 0.052), 0.575, -0.92), (s * (X + 0.052), 0.553, -0.60), (s * (X + 0.052), 0.550, 0.60), (s * (X + 0.052), 0.575, 0.92)], count=12), 0.022, 7, tone * 1.1, squash=0.7, tag="frame")
        for z in (-base, base):
            # Box, its three-bolted cover, the pairs of coils to either side of it.
            box(m, PAINT, (0.24, 0.30, 0.285), (s * (X + 0.02), R + 0.01, z), 0.03, tone, cells=0.1, tag="journal")
            lathe(m, PAINT, [(0.125, 0), (0.125, 0.030), (0.105, 0.045), (0.060, 0.050), (0.055, 0.075), (0.0005, 0.080)], 22, (s * (X + 0.138), R, z), (s, 0, 0), c=tone * 1.3, hard=(1, 3, 4), tag="journal")
            for k in range(3):
                a = TAU * k / 3 + np.pi / 2
                lathe(m, PAINT, [(0.019, 0), (0.019, 0.018), (0.0005, 0.020)], 6, (s * (X + 0.17), R + 0.088 * np.sin(a), z + 0.088 * np.cos(a)), (s, 0, 0), c=tone * 1.6, hard=(1,), tag="journal")
            for d in (-0.245, 0.245):
                coil(m, s * (X + 0.005), 0.665, 0.955, z + d * 0.0 + d * 0.42, r=0.052, wire=0.013, turns=5, c=np.array([0.13, 0.085, 0.060]))
            tube(m, PAINT, [(s * (X + 0.06), R + 0.17, z), (s * (X + 0.075), 0.80, z), (s * (X + 0.06), 1.02, z)], [0.03, 0.022, 0.022], 9, tone * 1.4, tag="journal")
        # The hangers: a long U outside the frame that carries the leaf springs.
        for d in (-0.47, 0.47):
            tube(m, PAINT, _bent([(s * (X + 0.075), 0.885, d - np.sign(d) * 0.0), (s * (X + 0.115), 0.345, d * 1.10)], 0.05), 0.026, 8, tone * 1.35, squash=0.6, tag="hanger")
            lathe(m, PAINT, [(0.045, -0.03), (0.045, 0.045), (0.03, 0.055), (0.0005, 0.058)], 12, (s * (X + 0.06), 0.885, d), (s, 0, 0), c=tone * 1.4, hard=(1,), tag="hanger")
            lathe(m, PAINT, [(0.045, -0.09), (0.045, 0.045), (0.03, 0.055), (0.0005, 0.058)], 12, (s * (X + 0.10), 0.345, d * 1.10), (s, 0, 0), c=tone * 1.4, hard=(1,), tag="hanger")
        box(m, PAINT, (0.13, 0.075, 1.12), (s * (X + 0.045), 0.340, 0), 0.02, tone * 1.1, cells=0.12, tag="hanger")
        for k in range(9):
            # The leaves, each shorter than the one above.
            length = 0.86 - 0.075 * k
            z = np.linspace(-length / 2, length / 2, 11)
            y = 0.565 - 0.0165 * k - 0.075 * (1 - (z / 0.45) ** 2)
            tube(m, PAINT, np.stack([np.full(11, s * (X + 0.055)), y, z], 1), 0.0075, 6, np.array([0.115, 0.080, 0.060]) * rng.uniform(0.8, 1.3), up=(0, 1, 0), squash=None, tag="leaf")
            box(m, PAINT, (0.105, 0.0125, length * 0.55), (s * (X + 0.05), float(0.565 - 0.0165 * k - 0.070), 0), 0.002, np.array([0.115, 0.080, 0.060]), tag="leaf")
        box(m, PAINT, (0.13, 0.22, 0.10), (s * (X + 0.052), 0.455, 0), 0.012, tone * 1.3, tag="leaf")
        # Brake cylinders, shoes, hangers.
        for e in (-1, 1):
            lathe(m, PAINT, [(0.0005, 0), (0.105, 0.01), (0.115, 0.03), (0.115, 0.21), (0.125, 0.215), (0.125, 0.235), (0.04, 0.25), (0.03, 0.40), (0.0005, 0.40)], 18, (s * (X + 0.115), 1.035, e * 1.02), (0, -0.12, -e), c=tone * 1.25, hard=(3, 4, 5), tag="cylinder")
            for z, d in ((e * (base - R - 0.03), 1), (e * (base + R + 0.03), -1)):
                tube(m, PAINT, [(s * 0.80, 1.0, z), (s * 0.80, 0.48, z + e * d * 0.02)], 0.020, 7, tone, tag="brake")
                box(m, PAINT, (0.10, 0.30, 0.055), (s * 0.755, 0.55, z + e * d * 0.005), 0.015, tone * 1.4, tag="brake")
        # Sand pipes to the rail in front of each wheel.
        for z, e in ((-base - 0.62, -1), (base + 0.62, 1), (-base + 0.60, 1), (base - 0.60, -1)):
            tube(m, PAINT, curve([(s * 0.86, 1.05, z), (s * 0.82, 0.55, z), (s * 0.755, 0.16, z - e * 0.10)], count=9), 0.015, 6, tone * 1.5, tag="pipe")
    for z in (-1.78, 1.78):
        box(m, PAINT, (2.0, 0.13, 0.12), (0, 0.875, z), 0.02, tone, cells=0.2, tag="frame")
    box(m, PAINT, (2.0, 0.26, 0.42), (0, 0.72, 0), 0.03, tone, cells=0.2, tag="frame")
    for z in (-base, base):
        lathe(m, PAINT, [(0.0005, 0), (0.36, 0.005), (0.38, 0.03), (0.38, 0.72), (0.36, 0.745), (0.0005, 0.75)], 26, (-0.375, R + 0.02, z - np.sign(z) * 0.36), (1, 0, 0), c=tone * 0.9, hard=(2, 3), tag="motor")
        tube(m, PAINT, [(-0.98, R, z), (0.98, R, z)], 0.095, 14, tone, tag="axle")
        for s in (-1, 1):
            wheel(m, s * 0.752, z, R, s, rng, seed)
    for b in m.blocks:
        if b["m"] == PAINT and b["tag"] not in ("wheel",):
            k = np.clip(0.30 + 0.70 * noise(b["p"], (3.5, 4.5, 3.5), seed + 4, 3), 0, 0.85)
            b["c"][:, :3] = mix(b["c"][:, :3], np.array([0.150, 0.092, 0.062]), k)
    return m


def handrails(m):
    """Stanchions and rails along both walkways, round the ends, by the steps; their paint worn where hands go."""
    c = np.array([0.42, 0.33, 0.19])                       # cream, dirty

    def post(x, z, h=1.02, y=DECK):
        tube(m, PAINT, [(x, y - 0.10, z), (x, y + h, z)], 0.017, 8, c, tag="rail")
        lathe(m, PAINT, [(0.0005, -0.030), (0.022, -0.022), (0.030, 0), (0.022, 0.022), (0.0005, 0.030)], 10, (x, y + h, z), c=c, tag="rail")
        box(m, PAINT, (0.012, 0.11, 0.055), (x - np.sign(x) * 0.016, y - 0.055, z), 0.003, BLACK * 1.4, tag="rail")
    for s in (-1, 1):
        x = s * 1.475
        back, front = np.linspace(-5.95, 2.05, 8), np.array([4.35, 5.15, 5.95])
        for z in np.concatenate([back, front]):
            post(x, z)
        tube(m, PAINT, _bent([(x, DECK + 0.02, -6.02), (x, DECK + 1.02, -5.95), (x, DECK + 1.02, 2.05), (s * 1.50, DECK + 1.02, 2.27)], 0.08), 0.0165, 8, c, tag="rail")
        tube(m, PAINT, _bent([(s * 1.50, DECK + 1.02, 4.13), (x, DECK + 1.02, 4.35), (x, DECK + 1.02, 5.95), (x, DECK + 0.02, 6.02)], 0.08), 0.0165, 8, c, tag="rail")
        for e in (1, -1):
            # The grab posts beside the steps.
            for z, y0 in ((e * 6.12, 0.62), (e * 6.93, 0.62)):
                tube(m, PAINT, _bent([(s * 1.50, y0, z), (s * 1.52, y0 + 0.08, z), (s * 1.52, DECK + 0.96, z), (s * 1.40, DECK + 1.02, z)], 0.06), 0.0165, 8, c, tag="rail")
            # End rails with their gap in the middle, chained.
            for x0, x1 in ((0.42, 1.38),):
                y = DECK + 1.02
                path = _bent([(s * x0, DECK - 0.05, e * 6.98), (s * x0, y, e * 6.98), (s * x1, y, e * 6.98), (s * x1, DECK - 0.05, e * 6.98)], 0.07)
                tube(m, PAINT, path, 0.0165, 8, c, up=(0, 0, 1), tag="rail")
                tube(m, PAINT, [(s * x0, DECK + 0.52, e * 6.98), (s * x1, DECK + 0.52, e * 6.98)], 0.013, 7, c, tag="rail")
    for e in (1, -1):
        for y in (0.98, 0.52):
            t = np.linspace(-0.42, 0.42, 15)
            tube(m, PAINT, np.stack([t, DECK + y - 0.10 * (1 - (t / 0.42) ** 2), np.full(15, e * 6.98)], 1), 0.006, 5, (0.12, 0.10, 0.09), tag="chain")


def ends(m, e, black):
    """The platform's end: pilot plate, steps in the corners, footboards, buffer beam, uncoupling lever, hoses."""
    z = e * 7.05
    # Pilot sheet with an opening for the coupler.
    pilot = [(-1.50, 0.40), (-0.36, 0.30), (-0.36, 0.42), (0.36, 0.42), (0.36, 0.30), (1.50, 0.40), (1.50, 1.60), (-1.50, 1.60)]
    hole = rounded([(-0.26, 0.66), (0.26, 0.66), (0.26, 1.09), (-0.26, 1.09)], 0.03, 3)
    extrude(m, PAINT, pilot, -0.02, 0.0, holes=(hole,), frame=FRONT(e), at=(0, 0, z), bevel=0.004, c=black, step=0.12, inner=0.09, tag="pilot")
    box(m, PAINT, (3.04, 0.16, 0.09), (0, DECK - 0.075, z - e * 0.01), 0.012, black, cells=0.15, tag="pilot")
    box(m, PAINT, (0.60, 0.06, 0.16), (0, 1.13, z + e * 0.05), 0.012, black, tag="pilot")
    box(m, PAINT, (0.60, 0.05, 0.16), (0, 0.635, z + e * 0.05), 0.012, black, tag="pilot")
    for s in (-1, 1):
        box(m, PAINT, (0.05, 0.46, 0.16), (s * 0.29, 0.88, z + e * 0.05), 0.012, black, tag="pilot")
        # Footboard on its brackets.
        box(m, WOOD, (0.98, 0.045, 0.24), (s * 0.96, 0.225, z + e * 0.13), 0.008, np.array([0.34, 0.29, 0.24]), cells=0.08, grain=0, tag="board")
        for x in (0.60, 1.30):
            tube(m, PAINT, _bent([(s * x, 0.55, z), (s * x, 0.21, z + e * 0.02), (s * x, 0.20, z + e * 0.24)], 0.05), 0.017, 6, black, squash=0.5, tag="pilot")
        # The steps, inside the platform's corner.
        for k, y in enumerate((0.48, 0.86, 1.25)):
            box(m, PAINT, (0.30, 0.022, 0.60), (s * (1.385 - 0.035 * k), y, e * 6.52), 0.004, black * 2.2, cells=0.07, tag="step")
            box(m, PAINT, (0.012, 0.36, 0.60), (s * (1.235 - 0.035 * k), y + 0.18, e * 6.52), 0.002, black * 0.8, cells=0.12, tag="step")
        for q in (6.205, 6.835):
            extrude(m, PAINT, [(1.10, 0.47), (1.535, 0.42), (1.535, 1.60), (1.10, 1.60)] if s > 0 else [(-1.535, 0.42), (-1.10, 0.47), (-1.10, 1.60), (-1.535, 1.60)], -0.006, 0.006, at=(0, 0, e * q), bevel=0.002, c=black, step=0.3, tag="step")
        # Trainline hoses and their cocks.
        for k, x in enumerate((0.46, 0.60, 0.74)):
            p = curve([(s * x, 1.02, z), (s * x, 0.99, z + e * 0.10), (s * (x - 0.02), 0.78, z + e * 0.19), (s * (x - 0.05), 0.50 + 0.04 * k, z + e * 0.17)], count=12)
            tube(m, PAINT, p, 0.0155, 7, (0.030, 0.029, 0.028), tag="hose")
            box(m, PAINT, (0.05, 0.07, 0.05), p[-1], 0.012, (0.14, 0.10, 0.08), tag="hose")
        # Jumper receptacle and class lamp bracket.
        lathe(m, PAINT, [(0.07, 0), (0.07, 0.10), (0.05, 0.12), (0.0005, 0.125)], 16, (s * 1.12, 1.42, z), (0, 0, e), c=black * 1.8, hard=(1,), tag="hose")
    lever = [(-1.46, 1.36, z + e * 0.02), (-1.46, 1.20, z + e * 0.10), (-0.16, 1.20, z + e * 0.10), (-0.09, 1.13, z + e * 0.42)]
    tube(m, PAINT, _bent([(e * x, y, q) for x, y, q in lever], 0.05), 0.014, 7, (0.42, 0.33, 0.19), tag="lever")
    coupler(m, e)
    # The brake pipe's own hose.
    p = curve([(e * 0.36, 0.86, z), (e * 0.36, 0.80, z + e * 0.14), (e * 0.30, 0.52, z + e * 0.36), (e * 0.20, 0.40, z + e * 0.60)], count=14)
    tube(m, PAINT, p, 0.021, 8, (0.030, 0.029, 0.028), tag="hose")
    box(m, PAINT, (0.05, 0.075, 0.10), p[-1], 0.015, UNDER * 1.7, tag="hose")


def headlight(m, e, z, y, number, paint, worn):
    """Twin sealed-beam lamps in their casing at the top of a hood, number boards beside them."""
    box(m, PAINT, (0.46, 0.27, 0.16), (0, y, z + e * 0.01), 0.055, RED * 0.95, cells=0.07, tag="lamp")
    for s in (-1, 1):
        at = np.array([s * 0.112, y, z + e * 0.088])
        lathe(m, PAINT, [(0.098, 0), (0.098, 0.022), (0.090, 0.028), (0.084, 0.022), (0.084, 0.004)], 28, at, (0, 0, e), c=(0.30, 0.29, 0.28), hard=(1, 2, 3), tag="lamp")
        lathe(m, STEEL, [(0.084, 0.012), (0.060, 0.003), (0.030, 0.0), (0.0005, -0.001)], 24, at, (0, 0, e), c=(0.85, 0.85, 0.86), tag="mirror")
        lathe(m, GLAZE, [(0.028, 0.0), (0.024, 0.012), (0.012, 0.020), (0.0005, 0.022)], 14, at, (0, 0, e), c=(0.55, 0.53, 0.48), tag="bulb")
        # Number board: a black pane, white figures, on the hood's bevelled corner.
        turn = rotation((0, 1, 0), s * e * 32)
        c = np.array([s * 0.60, y - 0.02, z - e * 0.055])
        box(m, PAINT, (0.50, 0.235, 0.16), c, 0.02, RED * 0.9, matrix=turn, cells=0.08, tag="lamp")
        part = Mesh()
        letters(part, number, (0, -0.066, 0.0), "front" if e > 0 else "back", 0.132, (0.74, 0.73, 0.70), width=0.60, weight=0.17, centre=True, tag="number")
        n = turn @ np.array([0, 0, e])
        box(m, PAINT, (0.44, 0.178, 0.012), c + n * 0.081, 0.003, (0.022, 0.021, 0.021), matrix=turn, tag="pane")
        for b in part.blocks:
            b["p"] = b["p"] @ turn.T + c + n * 0.0885
            b["n"] = b["n"] @ turn.T
        m.merge(part)


def cab(m, paint, bare, seed):
    """The cab across the whole width: arched roof, sliding side windows, windows over both hoods, a door in each end."""
    z0, z1, W, y0, eave, top = 2.27, 4.13, 1.50, DECK, 3.98, 4.44
    mid = (z0 + z1) / 2
    arch = lambda x: eave + (top - eave) * np.sqrt(np.clip(1 - (np.abs(x) / 1.62) ** 2.3, 0, 1))
    win_y = (2.78, 3.50)
    for s in (-1, 1):
        hole = rounded([(mid - 0.66, win_y[0]), (mid + 0.66, win_y[0]), (mid + 0.66, win_y[1]), (mid - 0.66, win_y[1])], 0.05, 4)
        n = len(m.blocks)
        extrude(m, PAINT, [(z0, 1.32), (z1, 1.32), (z1, float(arch(W)) - 0.02), (z0, float(arch(W)) - 0.02)], -0.012, 0.0, holes=(hole,), frame=SIDE(s), at=(s * W, 0, 0), bevel=0.003, step=0.06, inner=0.05, tag="cab")
        for b in m.blocks[n:]:
            b["c"][:, :3] = paint(b["p"])
        pane(m, "x", s * (W - 0.030), (mid - 0.66, win_y[0]), (mid + 0.66, win_y[1]), s, split=2, frame=RED * 0.55)
        # Arm rest, sun shade on its brackets, rivets along the cab's seams.
        box(m, WOOD, (0.09, 0.040, 1.22), (s * (W + 0.045), win_y[0] - 0.030, mid), 0.012, (0.36, 0.30, 0.25), cells=0.1, grain=2, tag="board")
        q = np.array([[s * (W + 0.02), win_y[1] + 0.085, 0], [s * (W + 0.30), win_y[1] - 0.045, 0]])
        n = len(m.blocks)
        extrude(m, PAINT, [(mid - 0.72, 0), (mid + 0.72, 0), (mid + 0.72, 0.31), (mid - 0.72, 0.31)], -0.005, 0.0, frame=np.stack([(0, 0, 1), unit(q[1] - q[0]), unit(np.array([-(q[1] - q[0])[1] * 1.0, (q[1] - q[0])[0], 0]) * s)], 1), at=q[0], bevel=0.001, c=RED * 0.8, step=0.12, inner=0.1, tag="shade")
        for z in (mid - 0.6, mid + 0.6):
            tube(m, PAINT, [(s * (W + 0.005), win_y[1] - 0.10, z), (s * (W + 0.26), win_y[1] - 0.035, z)], 0.006, 5, RED * 0.6, tag="shade")
        for z in (z0 + 0.035, z1 - 0.035):
            y = np.arange(1.40, 3.86, 0.075)
            p = np.stack([np.full(len(y), s * (W + 0.001)), y, np.full(len(y), z)], 1)
            rivets(m, p, (s, 0, 0), 0.016, paint(p) * 0.92)
        for y in (2.60, 1.72):
            q = np.arange(z0 + 0.1, z1 - 0.05, 0.075)
            p = np.stack([np.full(len(q), s * (W + 0.001)), np.full(len(q), y), q], 1)
            rivets(m, p, (s, 0, 0), 0.016, paint(p) * 0.92)
    for e, z in ((1, z1), (-1, z0)):
        # The end walls stand over the hood: windows to either side, the door at the engineman's left hand.
        xs = np.linspace(-W, W, 41)
        out = [(-W, 1.32), (W, 1.32)] + [(x, float(arch(x)) - 0.02) for x in xs[::-1]]
        holes, spans = [], []
        for s in (-1, 1):
            low = 2.05 if s == -e else 2.95
            a = [(s * 1.02, low), (s * 1.42, low), (s * 1.42, 3.66), (s * 1.02, 3.80)]
            holes.append(rounded(a, 0.04, 4)); spans.append((s, low))
        n = len(m.blocks)
        extrude(m, PAINT, out, -0.012, 0.0, holes=holes, frame=FRONT(e), at=(0, 0, z), bevel=0.003, step=0.06, inner=0.055, tag="cab")
        for b in m.blocks[n:]:
            b["c"][:, :3] = paint(b["p"])
        for s, low in spans:
            x0, x1 = sorted((s * 1.02, s * 1.42))
            if low < 2.5:
                # The door: a panel below, its window above, a handle.
                n = len(m.blocks)
                box(m, PAINT, (0.42, 0.86, 0.020), (s * 1.22, 2.46, z - e * 0.012), 0.006, 1.0, cells=0.07, tag="cab")
                for b in m.blocks[n:]:
                    b["c"][:, :3] = paint(b["p"]) * 0.9
                box(m, PAINT, (0.030, 0.10, 0.05), (s * 1.09, 2.72, z + e * 0.02), 0.008, (0.25, 0.23, 0.21), tag="latch")
                pane(m, "z", z - e * 0.030, (x0, 2.92), (x1, 3.80), e, split=1, frame=RED * 0.55)
            else:
                pane(m, "z", z - e * 0.030, (x0, low), (x1, 3.80), e, split=1, frame=RED * 0.55)
                # Wiper.
                tube(m, PAINT, [(s * 1.22, 3.66, z + e * 0.03), (s * 1.12, 3.18, z + e * 0.02)], 0.005, 5, (0.03, 0.03, 0.03), tag="wiper")
    # Roof: an arched sheet with ribs, overhanging, its underside closed.
    a = np.linspace(-1, 1, 49)
    x = 1.60 * np.sin(a * np.pi / 2)
    zs = grid_line(z0 - 0.09, z1 + 0.09, 0.05, [mid - 0.02, mid + 0.02])
    rib = lambda z: 0.012 * (np.abs(z - mid) < 0.021)
    n = len(m.blocks)
    sheet(m, PAINT, zs, a, lambda U, V: np.stack([1.60 * np.sin(V * np.pi / 2), arch(1.60 * np.sin(V * np.pi / 2)) + rib(U), U], -1), 1.0, "roof", (0, 1, 0))
    for b in m.blocks[n:]:
        b["c"][:, :3] = paint(b["p"]) * 0.9
    ring = np.stack([x, arch(x)], 1)
    inner = ring - (0, 0.030)
    for e, z in ((1, z1 + 0.09), (-1, z0 - 0.09)):
        rim = np.stack([np.concatenate([ring, inner]), ], 0)[0]
        p = np.concatenate([rim, np.full((len(rim), 1), z)], 1)
        k = len(ring)
        f = np.concatenate([[[i, i + 1, k + i + 1], [i, k + i + 1, k + i]] for i in range(k - 1)])
        nn = np.cross(p[f[0, 1]] - p[f[0, 0]], p[f[0, 2]] - p[f[0, 0]])
        if nn[2] * e < 0:
            f = f[:, ::-1]
        m.add(PAINT, p, f, (0, 0, e), None, RED * 0.75, tag="roof")
    sheet(m, PAINT, np.linspace(z0 - 0.09, z1 + 0.09, 5), a, lambda U, V: np.stack([1.60 * np.sin(V * np.pi / 2), arch(1.60 * np.sin(V * np.pi / 2)) - 0.030, U], -1), RED * 0.4, "roof_", (0, -1, 0))
    for s in (-1, 1):
        # The sheet's edge, then the rain gutter over the side windows.
        y = float(arch(1.60))
        box(m, PAINT, (0.016, 0.044, z1 - z0 + 0.18), (s * 1.597, y - 0.013, mid), 0.003, RED * 0.7, cells=0.2, tag="roof_")
        tube(m, PAINT, [(s * 1.575, float(arch(1.575)) + 0.004, z0 - 0.06), (s * 1.575, float(arch(1.575)) + 0.010, z1 + 0.06)], 0.014, 6, RED * 0.7, tag="roof")
    return arch


def pane(m, axis, at, a, b, side, split=1, frame=(0.1, 0.1, 0.1)):
    """Window glass: dark behind, slightly uneven, dusty at its corners, in rubber or steel frames; a, b: (along, y) corners."""
    edges = np.linspace(a[0], b[0], split + 1)
    for k, (u0, u1) in enumerate(zip(edges[:-1], edges[1:])):
        depth = side * (0.012 if k % 2 else 0.0)
        U, V = np.meshgrid(np.linspace(u0, u1, 11), np.linspace(a[1], b[1], 11), indexing="ij")
        w = at - depth + 0.0012 * noise(np.stack([U, V, 0 * U], -1).reshape(-1, 3), 3.0, 5, 2).reshape(U.shape)
        p = np.stack([w, V, U], -1) if axis == "x" else np.stack([U, V, w], -1)
        n = np.array([side, 0, 0.0]) if axis == "x" else np.array([0, 0, side * 1.0])
        f = grid_faces(11, 11)
        nn = normals_of(p.reshape(-1, 3), f)
        if (nn @ n).sum() < 0:
            f, nn = f[:, ::-1], -nn
        t = np.minimum.reduce([U - u0, u1 - U, V - a[1], b[1] - V]).ravel()
        dust = 0.020 + 0.055 * np.exp(-t / 0.05) + 0.02 * np.clip(noise(p.reshape(-1, 3), 6, 7, 2), 0, 1)
        m.add(GLASS, p, f, nn, None, dust[:, None] * np.array([1.0, 0.95, 0.85]), tag="glass")
        for uu in (u0, u1):
            size = (0.030, b[1] - a[1], 0.034) if axis == "x" else (0.034, b[1] - a[1], 0.030)
            pos = (at - depth + side * 0.006, (a[1] + b[1]) / 2, uu) if axis == "x" else (uu, (a[1] + b[1]) / 2, at - depth + side * 0.006)
            box(m, PAINT, size, pos, 0.006, frame, cells=0.2, tag="sash")
        for vv in (a[1], b[1]):
            size = (0.030, 0.034, u1 - u0) if axis == "x" else (u1 - u0, 0.034, 0.030)
            pos = (at - depth + side * 0.006, vv, (u0 + u1) / 2) if axis == "x" else ((u0 + u1) / 2, vv, at - depth + side * 0.006)
            box(m, PAINT, size, pos, 0.006, frame, cells=0.2, tag="sash")


def locomotive(name, out, seed=701, number="1704", road="SNAKE RIVER"):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    edge = lambda p: 0.55 * (1 - smooth(DECK, DECK + 0.45, p[:, 1])) + 0.35 * smooth(HOOD - 0.10, HOOD, p[:, 1])
    bare = {"hood": flaking(seed, 0.030, edge), "door": flaking(seed, 0.030, edge), "cab": flaking(seed + 1, 0.025, edge), "roof": flaking(seed + 2, 0.12), "sill": flaking(seed + 3, 0.07), "tank": flaking(seed + 4, 0.022), "pilot": flaking(seed + 5, 0.08)}
    red = coat(RED, seed, fade=0.62, streak=0.24, rust=stain(bare["hood"], 0.5))
    cream = coat(CREAM, seed + 1, fade=0.35, streak=0.30, rust=stain(bare["hood"], 0.5))
    black = coat(BLACK, seed + 2, fade=0.5, streak=0.3)

    def paint(p):
        """The livery, with the band's edges where the grid puts them."""
        band = smooth(1.985, 2.000, p[:, 1]) * (1 - smooth(2.185, 2.200, p[:, 1]))
        c = mix(red(p), cream(p), band[:, None])
        return c
    # Hoods.
    ring = hood_section()
    k = len(ring)
    levels = np.sort(np.concatenate([ring[:, 1]]))
    for z0, z1, w in ((-6.15, 2.27, 1.0), (4.13, 5.90, 1.0)):
        zs = grid_line(z0, z1, 0.05)
        n = len(m.blocks)
        # Rows of the ring at the band's edges, so that its stripe is sharp.
        r2 = []
        for a, b in zip(ring[:-1], ring[1:]):
            r2.append(a)
            if abs(a[0] - b[0]) < 1e-6:
                for q in ((1.985, 2.000, 2.185, 2.200) if b[1] > a[1] else (2.200, 2.185, 2.000, 1.985)):
                    if min(a[1], b[1]) < q < max(a[1], b[1]):
                        r2.append((a[0], q))
        r2 = np.array(r2 + [ring[-1]])
        sec = np.stack([np.concatenate([r2, np.full((len(r2), 1), z)], 1) for z in zs])
        loft(m, PAINT, sec, 1.0, close=False, caps=False, flip=False, tag="hood")
        for b in m.blocks[n:]:
            out_ = (b["n"][:, 0] * np.sign(b["p"][:, 0])).sum()
            if out_ < 0:
                b["f"], b["n"] = b["f"][:, ::-1], -b["n"]
            wave = 0.0035 * noise(b["p"], (1.1, 1.4, 1.1), seed + 9, 2)
            b["p"] = b["p"] + b["n"] * wave[:, None]
            b["c"][:, :3] = paint(b["p"])
        # The hood's end wall, its edges rounded.
        e = 1 if z1 > 4.5 else -1
        z = z1 if e > 0 else z0
        n = len(m.blocks)
        extrude(m, PAINT, np.concatenate([ring, [(EDGE, DECK - 0.02), (-EDGE, DECK - 0.02)]]), -0.05, 0.0, frame=FRONT(e), at=(0, 0, z + e * 0.022), bevel=0.022, step=0.08, inner=0.055, back=False, tag="hood")
        for b in m.blocks[n:]:
            b["c"][:, :3] = paint(b["p"])
        q = np.arange(DECK + 0.08, 3.80, 0.085)
        for s in (-1, 1):
            p = np.stack([np.full(len(q), s * (EDGE - 0.055)), q, np.full(len(q), z + e * 0.023)], 1)
            rivets(m, p, (0, 0, e), 0.014, paint(p) * 0.92)
        # A door in the end wall, grab irons up to the lamp.
        n = len(m.blocks)
        extrude(m, PAINT, rounded([(-0.36, DECK + 0.10), (0.36, DECK + 0.10), (0.36, 3.42), (-0.36, 3.42)], 0.05, 4), 0.0, 0.012, frame=FRONT(e), at=(0, 0, z + e * 0.022), bevel=0.004, step=0.08, inner=0.07, back=False, tag="door")
        for b in m.blocks[n:]:
            b["c"][:, :3] = paint(b["p"]) * 0.95
        for y in (DECK + 0.4, 2.7, 3.2):
            box(m, PAINT, (0.05, 0.09, 0.022), (-0.375 * e, y, z + e * 0.040), 0.006, RED * 0.7, tag="hinge")
        box(m, PAINT, (0.030, 0.13, 0.030), (0.30 * e, 2.62, z + e * 0.055), 0.008, RED * 0.6, tag="latch")
        for y in np.linspace(DECK + 0.45, 3.45, 7):
            tube(m, PAINT, _bent([(e * 0.52, y, z + e * 0.02), (e * 0.52, y, z + e * 0.085), (e * 0.84, y, z + e * 0.085), (e * 0.84, y, z + e * 0.02)], 0.02, 3), 0.009, 6, np.array([0.40, 0.31, 0.18]), tag="rail")
        headlight(m, e, z + e * 0.050 if e > 0 else z - 0.050, 3.80, number, paint, None)
    # Doors along the long hood, louvred over the engine's air box and the generator, plain elsewhere.
    edges = np.array([-6.02, -5.42, -4.82, -4.27, -3.72, -3.17, -2.62, -2.07, -1.52, -0.97, -0.42, 0.13, 0.68, 1.23, 1.70, 2.20])
    for s in (-1, 1):
        for i, (a, b) in enumerate(zip(edges[:-1], edges[1:])):
            plain = i not in (0, 1, 11, 12, 13, 14)
            top = 3.56 if i > 1 else 2.92
            louvre = () if plain else ((2.36, 2.80),) if i < 2 else ((2.36, 2.84), (3.00, 3.44))
            hatch(m, paint, s, a + 0.018, b - 0.018, DECK + 0.10, top, louvres=louvre, handle=1 if i % 2 else -1)
        hatch(m, paint, s, 4.36, 5.02, DECK + 0.10, 3.40, handle=1)
        hatch(m, paint, s, 5.08, 5.74, DECK + 0.10, 3.40, louvres=((2.36, 2.80),), handle=-1)
        screen(m, paint, s, -5.98, -4.84, 3.06, 3.74, 20)
        # Central blower's intake just behind the cab, with a mesh; sand filler; a grab rail along the top.
        screen(m, paint, s, 1.28, 2.14, 3.60, 3.80, 7)
        tube(m, PAINT, _bent([(s * 0.94, 3.68, -4.6), (s * 0.99, 3.69, -4.6), (s * 0.99, 3.69, 1.1), (s * 0.94, 3.68, 1.1)], 0.03), 0.010, 6, np.array([0.40, 0.31, 0.18]), tag="rail")
        for z in np.linspace(-3.2, -0.2, 3):
            tube(m, PAINT, [(s * 0.90, 3.675, z), (s * 0.99, 3.69, z)], 0.009, 6, np.array([0.40, 0.31, 0.18]), tag="rail")
    # On the long hood's roof: fans, the dynamic brake's blister, stacks, hatches, horn and bell.
    top = HOOD + 0.012
    for z in (-5.52, -4.62):
        for x in (0.0,):
            fan(m, x, z, top, 0.40, rng)
    n = len(m.blocks)
    box(m, PAINT, (1.52, 0.17, 1.30), (0, top + 0.065, -1.95), 0.05, RED, cells=0.06, tag="hood")
    fan(m, 0.0, -1.95, top + 0.15, 0.44, rng, 8)
    for z in (-3.30, 0.10):
        box(m, PAINT, (0.98, 0.035, 0.62), (0, top + 0.015, z), 0.012, RED * 0.9, cells=0.07, tag="hood")
        for x in (-0.40, 0.40):
            for d in (-0.22, 0.22):
                box(m, PAINT, (0.06, 0.03, 0.05), (x, top + 0.045, z + d), 0.008, RED * 0.6, tag="latch")
    for z in (-2.92, -0.98):
        # Exhausts: rectangular, scorched, their mouths dark.
        box(m, PAINT, (0.74, 0.22, 0.25), (0, top + 0.085, z), 0.03, (0.11, 0.075, 0.055), cells=0.05, tag="stack")
        box(m, PAINT, (0.64, 0.008, 0.16), (0, top + 0.196, z), 0.0, (0.006, 0.006, 0.006), tag="slit")
    for b in m.blocks[n:]:
        if b["tag"] == "hood":
            b["c"][:, :3] = paint(b["p"])
    arch = cab(m, paint, bare, seed)
    # Horn: three trumpets on the cab's roof; the bell on the short hood's side; an aerial's stub.
    y = float(arch(0.55)) + 0.02
    box(m, PAINT, (0.10, 0.10, 0.10), (0.55, y + 0.04, 3.0), 0.015, (0.20, 0.18, 0.16), tag="horn")
    for d, l, e in ((-0.10, 0.52, 1), (0.0, 0.42, 1), (0.10, 0.46, -1)):
        t = np.linspace(0, 1, 11)
        lathe(m, PAINT, [(0.0005, -0.01)] + [(0.017 + 0.058 * q ** 3.2, q * l) for q in t] + [(0.066, l - 0.004), (0.020, l - 0.12), (0.0005, l - 0.13)], 20, (0.55 + d, y + 0.11, 3.0 + e * 0.05), (0, 0.03, e), c=(0.36, 0.30, 0.18), hard=(11, 12), tag="horn")
    lathe(m, PAINT, [(0.135, 0), (0.128, 0.03), (0.100, 0.08), (0.085, 0.14), (0.070, 0.185), (0.030, 0.205), (0.0005, 0.21)], 26, (-0.55, top + 0.06, 4.75), c=(0.34, 0.25, 0.12), tag="bell")
    tube(m, PAINT, _bent([(-0.72, top - 0.01, 4.75), (-0.72, top + 0.30, 4.75), (-0.38, top + 0.30, 4.75), (-0.38, top - 0.01, 4.75)], 0.06), 0.016, 7, RED * 0.6, tag="bell")
    lathe(m, PAINT, [(0.10, 0), (0.10, 0.05), (0.075, 0.075), (0.0005, 0.08)], 18, (0.45, top, 5.30), c=RED * 0.8, hard=(1,), tag="hatch")
    # Deck with its tread plate, side sill, everything that hangs below it.
    x = np.linspace(-1.525, 1.525, 47)
    zs = grid_line(-7.05, 7.05, 0.06)
    sheet(m, PAINT, zs, x, lambda U, V: np.stack([V, np.full(U.shape, DECK) + 0.0012 * np.sin(U * 90) * np.sin(V * 90), U], -1), lambda p: np.array([0.085, 0.075, 0.066]) * (1 + 0.5 * noise(p, (4, 1, 3), seed + 6, 3))[:, None], "deck", (0, 1, 0))
    # Its underside and rim: dark, seen from the ground beside the steps.
    sheet(m, PAINT, grid_line(-7.05, 7.05, 0.35), grid_line(-1.525, 1.525, 0.3), lambda U, V: np.stack([V, np.full(U.shape, DECK - 0.014), U], -1), BLACK * 0.8, "deck_", (0, -1, 0))
    for s in (-1, 1):
        box(m, PAINT, (0.012, 0.020, 14.10), (s * 1.527, DECK - 0.008, 0), 0.003, BLACK * 1.6, cells=0.3, tag="deck_")
    for s in (-1, 1):
        out_ = [(-6.14, 1.655), (-6.14, 1.36), (-4.9, 1.30), (4.9, 1.30), (6.14, 1.36), (6.14, 1.655)]
        n = len(m.blocks)
        extrude(m, PAINT, out_, -0.014, 0.0, frame=SIDE(s), at=(s * 1.53, 0, 0), bevel=0.004, step=0.14, inner=0.055, tag="sill")
        for b in m.blocks[n:]:
            stripe = smooth(1.545, 1.560, b["p"][:, 1]) * (1 - smooth(1.605, 1.620, b["p"][:, 1]))
            b["c"][:, :3] = mix(black(b["p"]), cream(b["p"]) * 0.9, (stripe * 0.0)[:, None])
        sheet(m, PAINT, grid_line(-6.14, 6.14, 0.05), [1.560, 1.612], lambda U, V: np.stack([np.full(U.shape, s * 1.5316), V, U], -1), lambda p: cream(p) * 0.92, "stripe", (s, 0, 0))
        box(m, PAINT, (0.10, 0.016, 12.28), (s * 1.48, 1.306, 0), 0.004, BLACK, cells=0.25, tag="sill")
        for z in np.linspace(-5.9, 5.9, 17):
            box(m, PAINT, (0.42, 0.24, 0.012), (s * 1.30, 1.53, z), 0.002, BLACK, tag="sill")
    # Main frame: two deep beams and the plates between the trucks.
    for s in (-1, 1):
        box(m, PAINT, (0.035, 0.52, 13.9), (s * 0.56, 1.36, 0), 0.006, BLACK, cells=0.3, tag="beam")
        box(m, PAINT, (0.20, 0.03, 13.9), (s * 0.56, 1.105, 0), 0.006, BLACK, cells=0.3, tag="beam")
    # Fuel tank with its filler and gauge, air reservoirs along its flanks, batteries' boxes.
    tank = rounded([(-1.16, 0.62), (-1.02, 0.40), (1.02, 0.40), (1.16, 0.62), (1.16, 1.02), (-1.16, 1.02)], 0.07, 4)
    n = len(m.blocks)
    extrude(m, PAINT, tank, -1.92, 1.92, bevel=0.03, step=0.07, inner=0.09, tag="tank")
    for b in m.blocks[n:]:
        # Diesel spilt at the filler: dark, shining.
        d = np.exp(-((b["p"][:, 2] - 0.95) / 0.16) ** 2) * (b["p"][:, 0] > 0) * (0.6 + 0.5 * noise(b["p"], (2, 0.8, 9), seed + 7, 2))
        b["c"][:, :3] = mix(black(b["p"]) * 1.25, np.array([0.015, 0.013, 0.011]), np.clip(d, 0, 0.9))
    for z in (-1.5, -0.5, 0.5, 1.5):
        q = np.array([(-1.166, 0.63), (-1.02, 0.392), (1.02, 0.392), (1.166, 0.63), (1.166, 1.02)])
        tube(m, PAINT, _bent([(a, b, z) for a, b in np.concatenate([[(-1.166, 1.02)], q])], 0.05), 0.016, 6, BLACK * 1.6, up=(0, 0, 1), squash=0.4, tag="strap")
    for s in (-1, 1):
        lathe(m, PAINT, [(0.0005, 0), (0.12, 0.012), (0.165, 0.05), (0.180, 0.12), (0.180, 3.30), (0.165, 3.37), (0.12, 3.408), (0.0005, 3.42)], 24, (s * 1.27, 1.145, -1.71), (0, 0, 1), c=BLACK * 1.5, tag="tank")
        for z in (-1.2, 0.0, 1.2):
            a = np.linspace(-0.4, np.pi + 0.4, 15)
            tube(m, PAINT, np.stack([s * 1.27 + 0.188 * np.cos(a), 1.145 - 0.188 * np.sin(a), np.full(15, z)], 1), 0.010, 6, BLACK * 2.0, tag="strap")
        tube(m, PAINT, curve([(s * 1.27, 1.145, 1.72), (s * 1.27, 1.145, 1.85), (s * 1.20, 1.0, 2.05), (s * 0.95, 1.0, 2.5)], count=10), 0.016, 7, BLACK * 2.2, tag="pipe")
        tube(m, PAINT, [(s * 1.44, 1.20, -5.6), (s * 1.44, 1.20, 5.6)], 0.014, 7, BLACK * 2.0, tag="pipe")
        tube(m, PAINT, [(s * 1.40, 1.25, -5.6), (s * 1.40, 1.25, 5.6)], 0.011, 6, BLACK * 2.0, tag="pipe")
        lathe(m, PAINT, [(0.055, -0.10), (0.055, 0.02), (0.07, 0.025), (0.07, 0.045), (0.0005, 0.05)], 14, (s * 1.13, 0.86, 0.95), (s, 0.5, 0), c=BLACK * 3.0, hard=(2, 3), tag="hatch")
        lathe(m, GLAZE, [(0.05, 0), (0.05, 0.012), (0.0005, 0.014)], 14, (s * 1.162, 0.80, 0.55), (s, 0, 0), c=(0.10, 0.10, 0.09), hard=(1,), tag="gauge")
        # Battery boxes beside the short hood: two louvred lids.
        box(m, PAINT, (0.44, 0.40, 1.30), (s * 1.18, DECK + 0.20, 5.00), 0.02, RED * 0.9, cells=0.08, tag="hood")
        for z in (4.70, 5.32):
            box(m, PAINT, (0.40, 0.02, 0.56), (s * 1.18, DECK + 0.41, z), 0.008, RED * 0.95, cells=0.08, tag="hood")
            box(m, PAINT, (0.016, 0.09, 0.03), (s * 1.408, DECK + 0.33, z), 0.005, RED * 0.6, tag="latch")
    for e in (1, -1):
        ends(m, e, BLACK * 1.2)
    handrails(m)
    headway = Mesh()
    for s in (-1, 1):
        t = blomberg(rng, seed + 30 * s)
        headway.merge(t, np.array([0, 0, s * 4.20], float))
    # Lettering: the road along the long hood, the number under the cab's window.
    for s in (-1, 1):
        worn = flaking(seed + 70 + s, 0.05, scale=2.6)
        letters(m, road, (s * (EDGE + 0.0118), 2.98, -s * 0.0 - 1.72), s, 0.36, cream, width=0.72, weight=0.17, gap=0.42, worn=worn, centre=True)
        letters(m, number, (s * 1.50, 2.27, 3.20), s, 0.30, cream, width=0.70, weight=0.17, worn=worn, centre=True)
    for tag, field in bare.items():
        peel(m, tag, RUST, field, rusty(seed))
    # Soot from the stacks over the roof and down the sides near them; oil mist on the hood by the engine.
    def soot(p, n):
        d = np.minimum(np.abs(p[:, 2] + 2.92), np.abs(p[:, 2] + 0.98))
        roof = np.exp(-(d / 0.75) ** 2) * smooth(3.6, 4.0, p[:, 1]) * 0.75
        run = np.exp(-(d / 0.42) ** 2) * smooth(2.2, 3.9, p[:, 1]) * np.clip(0.35 + 0.7 * noise(p, (1, 0.4, 8), seed + 13, 3), 0, 1) * 0.55
        return np.where(np.abs(p[:, 0]) < 1.05, np.maximum(roof, run), 0) + 0.10 * smooth(3.9, 4.3, p[:, 1])
    m.merge(headway)
    weather(m, seed, dust=0.56, top=0.20, reach=1.45, soot=soot, skip=("slit",))
    m.bake_ao(cell=0.022, reach=0.42, rays=18, strength=0.85, floor=0.16, ground=False, limit=36_000_000)
    write_glb(os.path.join(out, name + ".glb"), [("Locomotive", m, (0, 0, 0))])
