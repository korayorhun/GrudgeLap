"""The branch line's freight train: Import/World/Rural/train/*.glb. Usage: python rural_train.py [name ...]

locomotive: a four-axle diesel road switcher of the fifties, its short hood ahead; boxcar_1, boxcar_2: riveted steel box cars; hopper: a
three-bay coal hopper with its load; tankcar: a riveted tank with a dome; flatcar: a deck of planks with a load of poles; caboose.
Everything is measured from the rail's top, forward is +z, couplers meet at z = +-7.75: each file replaces a node of the old train
(Locomotive, Wagon1..5) as it stands. The names and numbers on the cars are invented."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_cars import (COUPLER, FRONT, GLASS, GLAZE, PAINT, PLAN, RUST, SIDE, STEEL, STONE, UNDER, WOOD, _bent, brake_wheel, coat, coupler, flaking, grab, hose, ladder, letters, lever, pair,
                        rusty, stain, step, underframe, weather)
from rural_loco import locomotive
from rural_lib import ROOT, TAU, Mesh, box, curve, extrude, grid_line, lathe, lin, log, loft, matrix, mix, noise, peel, plank, rivets, rotation, rounded, sheet, smooth, stones, tube, unit, write_glb

OUT = os.path.join(ROOT, "train")
WHITE = np.array([0.72, 0.70, 0.66])


def bulge(seams, y0, y1, rng, deep=0.006):
    """Sheets drawn in or pushed out between their posts: offset(z, y)."""
    seams = np.sort(seams)
    size = rng.uniform(-1.0, 0.45, len(seams) - 1) * deep
    seed = int(rng.integers(9999))

    def offset(z, y):
        i = np.clip(np.searchsorted(seams, z, "right") - 1, 0, len(seams) - 2)
        t = np.clip((z - seams[i]) / (seams[i + 1] - seams[i]), 0, 1)
        v = np.clip((y - y0) / (y1 - y0), 0, 1)
        wave = noise(np.stack([z, y, 0 * z], -1).reshape(-1, 3), (0.9, 1.5, 1), seed, 2).reshape(np.shape(z))
        return (size[i] * np.sin(np.pi * t) ** 0.8 + 0.35 * deep * wave * np.sin(np.pi * t)) * np.sin(np.pi * v) ** 0.5
    return offset


def rows(*spans):
    """Rivet rows: (z0, z1, y0, y1, spacing) -> points (z, y)."""
    out = []
    for z0, z1, y0, y1, gap in spans:
        n = max(2, int(round(np.hypot(z1 - z0, y1 - y0) / gap)) + 1)
        out.append(np.stack([np.linspace(z0, z1, n), np.linspace(y0, y1, n)], 1))
    return np.concatenate(out)


def seamed(colour, lines, dark=0.55, wide=0.012):
    """Grime that sits along seams: lines = z of the vertical ones."""
    lines = np.asarray(lines)

    def paint(p):
        d = np.abs(p[:, 2:3] - lines[None]).min(1)
        return colour(p) * (1 - dark * np.exp(-(d / wide) ** 2))[:, None]
    return paint


# ---- box car ---------------------------------------------------------------------------------------------------------------

def boxcar(name, seed, base, number, road, slogan, share=0.035, roof_tone=None, letter=WHITE, mark="SRV"):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    L, W, Y0, Y1, TOP = 6.70, 1.50, 1.00, 3.90, 4.05
    trim = lambda k: np.array(base) / 0.8 * k
    # Paint that has gone: over the sills, by the ladder's feet, on the roof most; the rust runs down from there.
    low = lambda p: 1 - smooth(1.02, 1.5, p[:, 1])
    bare = {tag: flaking(seed + len(tag), much, edge) for tag, much, edge in
            (("side", share, low), ("end", share * 1.2, low), ("door", share * 1.3, lambda p: 1 - smooth(1.1, 1.7, p[:, 1])), ("roof", 0.34, None), ("sill", 0.16, None), ("eave", 0.10, None))}
    paint = coat(np.array(base) / 0.8, seed)
    stained = {tag: coat(np.array(base) / 0.8, seed, rust=stain(bare[tag])) for tag in ("side", "end", "door")}
    posts = [1.22 + 1.096 * k for k in range(6)]
    seams = np.array(sorted([-q for q in posts] + posts))
    for s in (1, -1):
        depth = bulge(np.concatenate([seams, [0.0]]), Y0, Y1, rng)
        lap = lambda z: 0.0022 * np.sign(np.sin(np.pi * np.searchsorted(seams, z)))
        zs, ys = grid_line(-L, L, 0.030, seams - 0.004, seams + 0.004), grid_line(Y0, Y1, 0.085)
        sheet(m, PAINT, zs, ys, lambda U, V: np.stack([s * (W + depth(U, V) + lap(U)), V, U], -1), seamed(stained["side"], seams), "side", (s, 0, 0))
        on = lambda z, y: depth(z, y) + lap(z)
        spans = [(z + d, z + d, 1.08, 3.82, 0.076) for z in seams[(np.abs(seams) < L - 0.1)] for d in (-0.030, 0.030)]
        spans += [(-L + 0.04, L - 0.04, 1.035, 1.035, 0.076), (-L + 0.04, L - 0.04, 3.86, 3.86, 0.076), (-L + 0.05, -L + 0.05, 1.08, 3.82, 0.076), (L - 0.05, L - 0.05, 1.08, 3.82, 0.076)]
        q = rows(*spans)
        q = q[(np.abs(q[:, 0]) > 1.20) | (q[:, 1] > 3.83)]
        p = np.stack([s * (W + depth(q[:, 0], q[:, 1]) + 0.001), q[:, 1], q[:, 0]], 1)
        rivets(m, p, (s, 0, 0), 0.0245, paint(p) * 0.93)
        # The sill under the sheets, deepened below the door.
        sill = [(-L, 1.012), (-L, 0.90), (-3.7, 0.90), (-3.1, 0.745), (3.1, 0.745), (3.7, 0.90), (L, 0.90), (L, 1.012)]
        extrude(m, PAINT, sill, -0.012, 0.0, frame=SIDE(s), at=(s * (W + 0.012), 0, 0), bevel=0.003, c=trim(0.75), step=0.25, inner=0.16, tag="sill")
        box(m, PAINT, (0.075, 0.014, 2 * L), (s * (W - 0.03), 0.905, 0), 0.003, trim(0.6), cells=0.3, tag="sill")
        door(m, rng, s, W, stained["door"], trim, seed)
        # Eaves: the roof's flange over the side.
        box(m, PAINT, (0.050, 0.075, 2 * L + 0.04), (s * (W + 0.018), Y1 + 0.005, 0), 0.010, trim(0.8), cells=0.25, tag="eave")
        # As one faces the side: the ladder at its right end, grab irons at its left.
        r = -s
        ladder(m, s * W, r * (L - 0.10), r * (L - 0.52), 0.98, 3.86, 8, (s, 0, 0), trim(0.8))
        for y in (1.42, 1.86, 2.30, 2.74):
            grab(m, (s * W, y, -r * (L - 0.10)), (s * W, y, -r * (L - 0.50)), (s, 0, 0), trim(0.8))
        step(m, s * (W - 0.03), r * (L - 0.31), 0.92, s, trim(0.5))
        step(m, s * (W - 0.03), -r * (L - 0.31), 0.92, s, trim(0.5))
        # Lettering. Left of the door: owner, number, weights; right: the road's name.
        worn = flaking(seed + 70 + s, 0.10, scale=2.6)
        left, right = -r * 3.95, r * 3.72
        X = s * W
        ink = lambda p: letter * (0.92 + 0.10 * noise(p, (6, 1.2, 6), seed + 5, 2))[:, None]
        letters(m, mark, (X, 2.98, left), s, 0.255, ink, width=0.72, weight=0.17, worn=worn, centre=True, on=on)
        letters(m, number, (X, 2.60, left), s, 0.255, ink, width=0.72, weight=0.17, worn=worn, centre=True, on=on)
        for k, line in enumerate(("CAPY 100000", "LD LMT 123400", "LT WT  45600 NEW 5-49")):
            letters(m, line, (X, 2.30 - 0.105 * k, left + s * 0.75), s, 0.070, ink, width=0.62, weight=0.15, worn=worn, on=on)
        big = 0.44 if len(road) < 9 else 0.35
        letters(m, road, (X, 2.92, right), s, big, ink, width=0.60, weight=0.16, gap=0.26, worn=worn, centre=True, on=on)
        letters(m, slogan, (X, 2.58, right), s, 0.150, ink, width=0.62, weight=0.15, worn=worn, centre=True, on=on)
        for k, line in enumerate(("EXW 10-4 H 13-8", "IL 43-6 IW 9-2 IH 10-0", "CU FT 3990")):
            letters(m, line, (X, 1.66 - 0.090 * k, right - s * 0.2), s, 0.056, ink, width=0.60, weight=0.15, worn=worn, on=on)
        letters(m, "BLT 5-49", (X, 1.26, left - s * 1.1), s, 0.056, ink, width=0.60, weight=0.15, worn=worn, on=on)
        # Yardmen's chalk.
        for text, z, y, h in (("OK 6-14", left - s * 0.9, 1.62, 0.12), ("X", right - s * 1.5, 2.05, 0.20), ("LARAMIE", right + s * 1.2, 1.36, 0.10)):
            letters(m, text, (X, y, z), s, h, (0.60, 0.58, 0.55), width=0.75, weight=0.055, worn=flaking(seed + 90 + s, 0.30, scale=3.0), tag="chalk", on=on)
    for e in (1, -1):
        boxend(m, rng, e, L, W, Y0, Y1, TOP, stained["end"], trim, seed, brake=e < 0)
    roof(m, rng, L, W, Y1, TOP, paint, trim, seed, roof_tone)
    underframe(m, L, 1.0, seed=seed)
    for tag, field in bare.items():
        peel(m, tag, RUST, field, rusty(seed))
    m.merge(running(seed))
    finish(m, seed)
    write_glb(os.path.join(OUT, name + ".glb"), [("Boxcar", m, (0, 0, 0))])


def finish(m, seed, dust=0.75, top=0.35, reach=1.75, soot=None, cell=0.022):
    weather(m, seed, dust, top, reach, skip=("coal", "load"), soot=soot)
    m.bake_ao(cell=cell, reach=0.42, rays=18, strength=0.85, floor=0.16, ground=False, limit=34_000_000)


TRUCKS = 4.72


def running(seed, centre=TRUCKS, end_z=6.72):
    """Trucks, couplers, hoses and cut levers of a freight car."""
    m = Mesh()
    rng = np.random.default_rng(seed + 1000)
    pair(m, rng, seed + 7, centre)
    for e in (1, -1):
        coupler(m, e, seed=seed)
        hose(m, e, end_z)
        lever(m, e, end_z)
    return m


def door(m, rng, s, W, paint, trim, seed):
    """A corrugated sliding door in three pressed panels, on its rails."""
    z0, z1, y0, y1 = -1.165, 1.165, 1.085, 3.800
    x = W + 0.052
    thirds = np.linspace(y0 + 0.045, y1 - 0.045, 4)
    pitch = (thirds[1] - thirds[0] - 0.10) / 7.0

    def depth(z, y):
        i = np.clip(np.searchsorted(thirds, y, "right") - 1, 0, 2)
        t = (y - thirds[i] - 0.05) / pitch
        wave = smooth(0.12, 0.34, t % 1) * (1 - smooth(0.66, 0.88, t % 1)) * ((t > 0) & (t < 7))
        side = np.minimum(z - z0, z1 - z)
        return 0.024 * wave * smooth(0.075, 0.115, side) - 0.004
    dent = [(rng.uniform(z0 + 0.3, z1 - 0.3), rng.uniform(1.4, 3.0), rng.uniform(0.12, 0.3), rng.uniform(0.008, 0.022)) for _ in range(3)]
    dents = lambda z, y: sum(d * np.exp(-((z - a) ** 2 + (y - b) ** 2) / r ** 2) for a, b, r, d in dent)
    zs = grid_line(z0, z1, 0.055, [z0 + q for q in (0.075, 0.095, 0.115)], [z1 - q for q in (0.075, 0.095, 0.115)])
    ys = grid_line(y0, y1, 0.0135)
    sheet(m, PAINT, zs, ys, lambda U, V: np.stack([s * (x + depth(U, V) - dents(U, V)), V, U], -1), lambda p: paint(p) * 0.97, "door", (s, 0, 0))
    # Its frame: edges, two stiffeners between the panels.
    for z in (z0, z1):
        box(m, PAINT, (0.050, y1 - y0, 0.050), (s * (x - 0.012), (y0 + y1) / 2, z), 0.008, trim(0.85), cells=0.12, tag="door")
        rivets(m, np.stack([np.full(34, s * (x + 0.0135)), np.linspace(y0 + 0.05, y1 - 0.05, 34), np.full(34, z)], 1), (s, 0, 0), 0.020, trim(0.85))
    for y in (y0, thirds[1], thirds[2], y1):
        box(m, PAINT, (0.052, 0.044, z1 - z0), (s * (x - 0.010), y, 0), 0.008, trim(0.85), cells=0.12, tag="door")
    # Rails: the upper one a hooded angle, the lower one a T on brackets; both run on to one side.
    go = -s
    a, b = sorted((-go * 1.32, go * 3.62))
    box(m, PAINT, (0.095, 0.055, b - a), (s * (W + 0.050), 3.852, (a + b) / 2), 0.008, trim(0.75), cells=0.2, tag="door")
    box(m, PAINT, (0.012, 0.075, b - a), (s * (W + 0.094), 3.825, (a + b) / 2), 0.003, trim(0.75), cells=0.2, tag="door")
    box(m, PAINT, (0.085, 0.016, b - a), (s * (W + 0.045), 1.052, (a + b) / 2), 0.003, trim(0.6), cells=0.2, tag="door")
    box(m, PAINT, (0.014, 0.040, b - a), (s * (W + 0.072), 1.066, (a + b) / 2), 0.003, trim(0.6), cells=0.2, tag="door")
    for z in np.arange(a + 0.1, b, 0.42):
        box(m, PAINT, (0.075, 0.075, 0.050), (s * (W + 0.038), 1.020, z), 0.006, trim(0.6), tag="door")
    # Handle, latch, hasp, car seal, the board for placards.
    for y in (1.52, 2.62):
        grab(m, (s * (x + 0.012), y, -go * 1.06), (s * (x + 0.012), y + 0.34, -go * 1.06), (s, 0, 0), trim(0.8))
    tube(m, PAINT, _bent([(s * (x + 0.03), 1.16, go * 1.08), (s * (x + 0.055), 1.30, go * 1.08), (s * (x + 0.055), 2.02, go * 1.08), (s * (x + 0.055), 2.10, go * 0.86)], 0.05), 0.013, 7, trim(0.7), tag="grab")
    box(m, PAINT, (0.030, 0.10, 0.24), (s * (x + 0.015), 1.86, go * 1.17), 0.006, trim(0.7), tag="door")
    box(m, WOOD, (0.020, 0.40, 0.42), (s * (x + 0.026), 1.98, -go * 0.40), 0.004, np.array([0.52, 0.42, 0.36]), cells=0.08, grain=2, tag="board")
    paper = np.array([0.66, 0.62, 0.52])
    y, z = np.meshgrid(np.linspace(1.87, 2.09, 13), np.linspace(-0.12, 0.12, 13) - go * 0.41, indexing="ij")
    p = np.stack([np.full(y.shape, s * (x + 0.0375)) + s * 0.002 * noise(np.stack([y, z, 0 * z], -1).reshape(-1, 3), 14, seed, 2).reshape(y.shape), y, z], -1)
    part = Mesh()
    from rural_lib import grid_faces
    part.add(PAINT, p, grid_faces(13, 13, flip=s > 0), (s, 0, 0), None, paper * (1 + 0.12 * noise(p.reshape(-1, 3), 9, seed, 2))[:, None], tag="paper")
    peel(part, "paper", None, lambda q: noise(q, 11, seed + s, 2) - 0.25, None)
    m.merge(part)


def boxend(m, rng, e, L, W, Y0, Y1, TOP, paint, trim, seed, brake):
    """The end wall: two pressed halves with four great ribs each."""
    line = lambda x: Y1 + (TOP - Y1) * (1 - np.abs(x) / (W + 0.04))
    ribs = [1.05 + 0.345 * (k + 0.5) for k in range(4)] + [2.47 + 0.345 * (k + 0.5) for k in range(4)]

    def depth(x, y):
        taper = np.clip(1 - (np.abs(x) / 1.40) ** 5, 0, 1)
        d = np.zeros_like(x)
        for k, q in enumerate(ribs):
            h = 0.030 + 0.115 * taper
            d = np.maximum(d, 0.052 * np.sqrt(np.clip(1 - ((y - q) / h) ** 2, 0, 1)) * smooth(0.0, 0.25, taper))
            # Small darts between the great ribs, at the corners only.
            u = np.abs(x) - 1.22
            d = np.maximum(d, 0.024 * np.clip(1 - ((y - q - 0.172) / 0.045) ** 2, 0, 1) * np.clip(1 - (u / 0.20) ** 2, 0, 1) ** 0.5 * (k not in (3, 7)))
        return d
    xs, ts = grid_line(-W + 0.01, W - 0.01, 0.045), np.linspace(0, 1, 150)

    def place(U, V):
        y = Y0 + V * (line(U) - Y0 + 0.005)
        return np.stack([U, y, e * (L + depth(U, y))], -1)
    sheet(m, PAINT, xs, ts, place, lambda p: paint(p) * 0.95, "end", (0, 0, e))
    for s in (-1, 1):
        # The corner's rolled angle.
        box(m, PAINT, (0.030, Y1 - Y0 + 0.02, 0.075), (s * (W - 0.004), (Y0 + Y1) / 2, e * (L - 0.028)), 0.012, trim(0.85), cells=0.15, tag="end")
    q = np.concatenate([np.stack([np.full(37, s * (W - 0.045)), np.linspace(1.06, 3.80, 37)], 1) for s in (-1, 1)] + [np.stack([np.linspace(-1.40, 1.40, 37), np.full(37, 2.445)], 1), np.stack([np.linspace(-1.40, 1.40, 37), np.full(37, 1.028)], 1)])
    p = np.stack([q[:, 0], q[:, 1], np.full(len(q), e * (L + 0.001))], 1)
    rivets(m, p, (0, 0, e), 0.0245, paint(p) * 0.9)
    # End sill, its striker, pockets for a pole; ladder, grab irons, brake.
    box(m, PAINT, (2 * W, 0.155, 0.020), (0, 0.935, e * (L + 0.012)), 0.005, trim(0.6), cells=0.12, tag="sill")
    box(m, PAINT, (0.44, 0.40, 0.09), (0, 0.876, e * (L + 0.055)), 0.02, trim(0.5), tag="sill")
    for s in (-1, 1):
        lathe(m, PAINT, [(0.085, 0), (0.085, 0.05), (0.06, 0.055), (0.045, 0.030), (0.0005, 0.02)], 16, (s * 1.33, 0.90, e * (L + 0.02)), (0, 0, e), c=trim(0.5), hard=(1, 2), tag="sill")
    left = -e
    ladder(m, e * (L + 0.05), left * (W - 0.10), left * (W - 0.50), 0.98, 3.84, 8, (0, 0, e), trim(0.8), axis="x")
    for y in (1.42, 1.86):
        grab(m, (-left * (W - 0.10), y, e * (L + 0.03)), (-left * (W - 0.50), y, e * (L + 0.03)), (0, 0, e), trim(0.8))
    grab(m, (-0.42, 1.12, e * (L + 0.03)), (0.42, 1.12, e * (L + 0.03)), (0, 0, e), trim(0.8))
    box(m, WOOD, (0.52, 0.34, 0.022), (0.42 * left * -1, 1.62, e * (L + 0.065)), 0.004, np.array([0.50, 0.40, 0.35]), cells=0.08, grain=0, tag="board")
    if brake:
        x = -left * 0.42
        brake_wheel(m, (x, 3.18, e * (L + 0.05)), e, trim(0.85))
        # A plank to stand on.
        plank(m, (x - 0.42, 2.42, e * (L + 0.22)), (x + 0.42, 2.42, e * (L + 0.22)), 0.24, 0.035, rng, tone=(0.55, 0.50, 0.46), step=0.06)
        for d in (-0.3, 0.3):
            tube(m, PAINT, [(x + d, 2.40, e * (L + 0.30)), (x + d, 2.18, e * (L + 0.06))], 0.011, 6, trim(0.8), tag="grab")


def roof(m, rng, L, W, Y1, TOP, paint, trim, seed, tone):
    line = lambda x: Y1 + 0.02 + (TOP - Y1) * (1 - np.abs(x) / (W + 0.04))
    bays = np.linspace(-L, L, 13)

    def height(z, x):
        i = np.clip(np.searchsorted(bays, z, "right") - 1, 0, 11)
        d = np.minimum(z - bays[i], bays[i + 1] - z)
        edge = np.minimum(np.abs(x) - 0.16, W - 0.12 - np.abs(x))
        up = smooth(0.05, 0.10, d) * smooth(0.0, 0.06, edge)
        cap = 0.032 * (1 - smooth(0.028, 0.042, d))
        # Raised diagonals stiffen every panel.
        u, v = (z - bays[i]) / (bays[i + 1] - bays[i]), (np.abs(x) - 0.16) / (W - 0.28)
        x_ = np.minimum(np.abs(u - v), np.abs(1 - u - v))
        return np.maximum(cap, up * (0.006 + 0.020 * (1 - smooth(0.05, 0.10, x_))))
    zs = grid_line(-L - 0.03, L + 0.03, 0.045, bays - 0.042, bays - 0.028, bays + 0.028, bays + 0.042)
    xs = grid_line(-W - 0.035, W + 0.035, 0.050, [0.0])
    base = paint if tone is None else coat(np.array(tone) / 0.8, seed + 3)
    sheet(m, PAINT, zs, xs, lambda U, V: np.stack([V, line(V) + height(U, V), U], -1), lambda p: base(p) * 0.92, "roof", (0, 1, 0))
    for e in (-1, 1):
        extrude(m, PAINT, [(-W - 0.035, Y1 - 0.06), (W + 0.035, Y1 - 0.06), (W + 0.035, Y1 + 0.056), (0, TOP + 0.056), (-W - 0.035, Y1 + 0.056)], 0, 0.036, frame=FRONT(e), at=(0, 0, e * L), bevel=0.006, c=trim(0.8), step=0.2, tag="eave")
    # The running board on its saddles, and the steps out to the ladders.
    y = TOP + 0.115
    for z in np.linspace(-L + 0.25, L - 0.25, 12):
        box(m, PAINT, (0.50, 0.030, 0.045), (0, y - 0.035, z), 0.004, trim(0.7), tag="walk")
        for s in (-1, 1):
            box(m, PAINT, (0.030, 0.09, 0.045), (s * 0.22, y - 0.08, z), 0.004, trim(0.7), tag="walk")
    cuts = np.linspace(-L - 0.12, L + 0.12, 4)
    for k, x in enumerate((-0.165, 0.0, 0.165)):
        for a, b in zip(cuts[:-1], cuts[1:]):
            plank(m, (x, y, a + 0.004), (x, y, b - 0.004), 0.150, 0.030, rng, tone=np.array([0.62, 0.57, 0.52]) * rng.uniform(0.75, 1.15), step=0.09, warp=0.006, worn=0.006, tag="walk")
    for e in (-1, 1):
        s = e
        for q in (0.30, 0.47):
            plank(m, (s * 0.30, y, e * (L - q)), (s * (W - 0.02), y, e * (L - q)), 0.150, 0.028, rng, tone=np.array([0.60, 0.56, 0.51]) * rng.uniform(0.8, 1.1), step=0.08, tag="walk")
        tube(m, PAINT, _bent([(s * (W - 0.55), y - 0.08, e * (L - 0.62)), (s * (W - 0.55), y + 0.055, e * (L - 0.62)), (s * (W - 0.10), y + 0.055, e * (L - 0.62)), (s * (W - 0.10), y + 0.055, e * (L - 0.14)), (s * (W - 0.10), y - 0.08, e * (L - 0.14))], 0.05), 0.0105, 7, trim(0.8), caps=False, tag="grab")


# ---- hopper ----------------------------------------------------------------------------------------------------------------

def hopper(name, seed, base, number, road):
    """A three-bay coal hopper with outside stakes, sheets rusted through their black paint, heaped with coal."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    L, W, Y0, Y1 = 6.70, 1.44, 1.14, 3.22
    base = np.array(base) / 0.8
    trim = lambda k: base * k + 0.0
    low = lambda p: 0.8 * (1 - smooth(1.15, 1.9, p[:, 1])) + 0.5 * smooth(2.9, 3.2, p[:, 1])
    bare = {"side": flaking(seed, 0.13, low), "rib": flaking(seed + 1, 0.10, low), "bay": flaking(seed + 2, 0.22), "sill": flaking(seed + 3, 0.20), "end": flaking(seed + 4, 0.16), "chord": flaking(seed + 5, 0.12)}
    paint = coat(base, seed, fade=0.8, streak=0.35, rust=stain(bare["side"]))
    plain = coat(base, seed + 1, fade=0.7)
    pitch = 1.18
    stakes = np.arange(-5, 6) * pitch
    cut_y = lambda z: Y0 + np.clip((np.abs(z) - 4.75) / 1.85, 0, 1) * 1.36
    for s in (1, -1):
        depth = bulge(np.concatenate([[-L], stakes, [L]]), Y0, Y1, rng, 0.013)
        zs, ys = grid_line(-L, L, 0.034, stakes - 0.09, stakes + 0.09), grid_line(Y0 - 0.02, Y1, 0.075)
        sheet(m, PAINT, zs, ys, lambda U, V: np.stack([s * (W + depth(U, V)), V, U], -1), seamed(paint, np.concatenate([stakes - 0.095, stakes + 0.095]), 0.45), "side", (s, 0, 0))
        peel(m, "side", None, lambda p: cut_y(p[:, 2]) - p[:, 1], None)
        # Its inner side, seen above the coal and through the open ends.
        sheet(m, PAINT, grid_line(-L, L, 0.12, stakes), grid_line(Y0 - 0.02, Y1, 0.12), lambda U, V: np.stack([s * (W - 0.009 + depth(U, V)), V, U], -1), lambda p: np.array([0.10, 0.072, 0.056]) * (1 + 0.3 * noise(p, (3, 2, 3), seed + 8, 3))[:, None], "inside", (-s, 0, 0))
        peel(m, "inside", None, lambda p: cut_y(p[:, 2]) - p[:, 1], None)
        # Stakes: pressed channels, their flanges riveted to the sheets.
        for z in stakes:
            y0 = 1.02
            ring = np.array([(-0.092, 0.0), (-0.092, 0.010), (-0.050, 0.010), (-0.036, 0.105), (-0.026, 0.115), (0.026, 0.115), (0.036, 0.105), (0.050, 0.010), (0.092, 0.010), (0.092, 0.0)])
            hs = np.linspace(y0, Y1 - 0.03, 30)
            taper = 0.35 + 0.65 * smooth(y0 - 0.1, y0 + 0.75, hs)
            sec = np.stack([np.stack([s * (W + 0.004 + ring[:, 1] * t), np.full(10, y), z + ring[:, 0]], 1) for y, t in zip(hs, taper)])
            loft(m, PAINT, sec, np.clip(plain(sec.reshape(-1, 3)) * 0.95, 0, 1).reshape(30, 10, 3), close=False, caps=False, hard=(1, 2, 3, 6, 7, 8), flip=s > 0, tag="rib")
            for d in (-0.071, 0.071):
                q = np.linspace(max(1.10, float(cut_y(z)) + 0.05), Y1 - 0.08, 24)
                p = np.stack([np.full(24, s * (W + 0.014)), q, np.full(24, z + d)], 1)
                rivets(m, p, (s, 0, 0), 0.024, plain(p) * 0.95)
        # Top chord, side sill.
        box(m, PAINT, (0.115, 0.115, 2 * L + 0.05), (s * (W + 0.045), Y1 + 0.02, 0), 0.022, trim(1.1), cells=0.10, tag="chord")
        box(m, PAINT, (0.020, 0.19, 2 * L), (s * (W + 0.010), 1.045, 0), 0.004, trim(0.9), cells=0.10, tag="sill")
        box(m, PAINT, (0.095, 0.018, 2 * L), (s * (W - 0.03), 0.955, 0), 0.004, trim(0.9), cells=0.20, tag="sill")
        q = rows((-4.70, 4.70, 1.095, 1.095, 0.085))
        rivets(m, np.stack([np.full(len(q), s * (W + 0.021)), q[:, 1], q[:, 0]], 1), (s, 0, 0), 0.024, trim(0.95))
        # The bays: a pair of chutes each, their doors, frames and latches.
        for c in (-2.17, 0.0, 2.17):
            a = [(0.20, 1.17, c - 1.05), (W - 0.02, 1.17, c - 1.05), (W - 0.02, 1.17, c + 1.05), (0.20, 1.17, c + 1.05)]
            b = [(0.24, 0.44, c - 0.27), (W - 0.12, 0.44, c - 0.27), (W - 0.12, 0.44, c + 0.27), (0.24, 0.44, c + 0.27)]
            a, b = np.array(a) * (s, 1, 1), np.array(b) * (s, 1, 1)
            ring = lambda t: np.concatenate([p + (q - p) * np.linspace(0, 1, 9)[:-1, None] for r in [a + (b - a) * t] for p, q in zip(r, np.roll(r, -1, 0))])
            sec = np.stack([ring(t) for t in np.linspace(0, 1, 9)])
            loft(m, PAINT, sec, plain(sec.reshape(-1, 3)).reshape(9, 32, 3) * 0.9, caps=True, hard=(8, 16, 24), flip=s > 0, tag="bay")
            for y, half, out in ((0.45, 0.30, W - 0.10), (0.80, 0.68, W - 0.05)):
                for d in (-1, 1):
                    box(m, PAINT, (out - 0.20, 0.055, 0.045), (s * (0.20 + out) / 2, y, c + d * half), 0.006, trim(0.9), cells=0.15, tag="bay")
                box(m, PAINT, (0.040, 0.055, 2 * half), (s * out, y, c), 0.006, trim(0.9), cells=0.15, tag="bay")
            for d in (-0.12, 0.12):
                box(m, PAINT, (0.030, 0.36, 0.055), (s * (W - 0.055), 0.62, c + d), 0.008, trim(1.0), cells=0.1, tag="bay")
            tube(m, PAINT, _bent([(s * (W - 0.05), 0.50, c - 0.34), (s * (W - 0.01), 0.47, c - 0.1), (s * (W - 0.01), 0.47, c + 0.26), (s * (W + 0.01), 0.60, c + 0.36)], 0.04), 0.016, 7, trim(0.9), tag="grab")
        # Letters: one a panel, the number lower down.
        worn = flaking(seed + 70 + s, 0.17, scale=2.2)
        X = s * W
        ink = lambda p: WHITE * 0.9 * (0.88 + 0.12 * noise(p, (6, 1.2, 6), seed + 5, 2))[:, None]
        for k, ch in enumerate(road):
            if ch != " ":
                letters(m, ch, (X, 2.40, s * (4.5 - k) * pitch), s, 0.50, ink, width=0.76, weight=0.17, worn=worn, centre=True, on=depth)
        letters(m, "TCX", (X, 2.02, s * 3.5 * pitch), s, 0.175, ink, width=0.70, weight=0.17, worn=worn, centre=True, on=depth)
        letters(m, number, (X, 1.77, s * 3.5 * pitch), s, 0.175, ink, width=0.66, weight=0.17, worn=worn, centre=True, on=depth)
        for k, line in enumerate(("CAPY  110000", "LD LMT 126900", "LT WT   42100")):
            letters(m, line, (X, 1.56 - 0.085 * k, s * 3.5 * pitch), s, 0.052, ink, width=0.60, weight=0.16, worn=worn, centre=True, on=depth)
        for k, line in enumerate(("IL 40-8", "IW 9-5", "CU FT 2508")):
            letters(m, line, (X, 1.56 - 0.085 * k, -s * 3.5 * pitch), s, 0.052, ink, width=0.60, weight=0.16, worn=worn, centre=True, on=depth)
        r = -s
        ladder(m, s * (W + 0.02), r * (L - 0.05), r * (L - 0.45), 1.0, 3.10, 6, (s, 0, 0), trim(1.0))
        for y in (1.45, 1.90):
            grab(m, (s * (W + 0.02), y, -r * (L - 0.06)), (s * (W + 0.02), y, -r * (L - 0.46)), (s, 0, 0), trim(1.0))
        for q in (r, -r):
            step(m, s * (W + 0.0), q * (L - 0.27), 0.95, s, trim(0.9))
    for e in (1, -1):
        # End: a strip of upright sheet, the slope under it, angle posts down to the sill.
        sheet(m, PAINT, grid_line(-W, W, 0.10), grid_line(2.48, Y1 + 0.03, 0.10), lambda U, V: np.stack([U, V, e * (L - 0.050) + 0 * U], -1), plain, "end", (0, 0, e))
        sheet(m, PAINT, grid_line(-W, W, 0.10), grid_line(0, 1, 0.045), lambda U, V: np.stack([U, 2.50 - 1.40 * V, e * (L - 0.06 - 1.88 * V)], -1), plain, "end", (0, -0.6, e))
        box(m, PAINT, (2 * W + 0.20, 0.115, 0.10), (0, Y1 + 0.02, e * (L - 0.01)), 0.02, trim(1.1), cells=0.10, tag="chord")
        box(m, PAINT, (2 * W, 0.055, 0.060), (0, 2.50, e * (L - 0.035)), 0.006, trim(1.0), cells=0.15, tag="end")
        for x in (-1.40, -0.50, 0.50, 1.40):
            y1 = Y1 - 0.03 if abs(x) > 1 else 2.50
            box(m, PAINT, (0.075, y1 - 1.0, 0.012), (x, (y1 + 1.0) / 2, e * (L - 0.012)), 0.002, trim(1.0), cells=0.15, tag="end")
            box(m, PAINT, (0.012, y1 - 1.0, 0.075), (x + (0.032 if x > 0 else -0.032), (y1 + 1.0) / 2, e * (L - 0.05)), 0.002, trim(1.0), cells=0.15, tag="end")
        box(m, PAINT, (2 * W + 0.02, 0.18, 0.022), (0, 0.945, e * (L + 0.002)), 0.005, trim(0.9), cells=0.15, tag="sill")
        box(m, PAINT, (2 * W, 0.014, 1.35), (0, 1.035, e * (L - 0.68)), 0.003, trim(0.8), cells=0.15, tag="sill")
        box(m, PAINT, (0.44, 0.38, 0.09), (0, 0.876, e * (L + 0.045)), 0.02, trim(0.8), tag="sill")
        grab(m, (-0.40, 1.12, e * (L - 0.01)), (0.40, 1.12, e * (L - 0.01)), (0, 0, e), trim(1.0))
        left = -e
        for y in (1.45, 1.85, 2.25, 2.65):
            grab(m, (left * (W - 0.06), y, e * (L + 0.0)), (left * (W - 0.48), y, e * (L + 0.0)), (0, 0, e), trim(1.0))
        if e < 0:
            brake_wheel(m, (0.62, 2.55, e * (L - 0.0)), e, trim(1.2))
    for tag, field in bare.items():
        peel(m, tag, RUST, field, rusty(seed, 0.55))
    # The load: small coal between lumps, sunk a little where it has settled over the bays.
    heap = lambda x, z: 2.93 + 0.46 * np.clip(1 - (np.abs(x) / 1.36) ** 2.2, 0, 1) * (1 - 0.20 * np.cos(z * TAU / 3.2)) * smooth(0, 0.9, L - 0.1 - np.abs(z)) + 0.04 * noise(np.stack([x, 0 * x, z], -1).reshape(-1, 3), (1.6, 1, 1.6), seed, 3).reshape(np.shape(x))
    black = np.array([0.050, 0.047, 0.045])
    sheet(m, PAINT, grid_line(-L + 0.05, L - 0.05, 0.075), grid_line(-W + 0.01, W - 0.01, 0.075), lambda U, V: np.stack([V, heap(V, U) + 0.012 * noise(np.stack([V, 0 * V, U], -1).reshape(-1, 3), (18, 1, 18), seed + 2, 2).reshape(U.shape), U], -1), black * 0.8, "coal", (0, 1, 0))
    n = 5200
    x, z, d = rng.uniform(-W + 0.04, W - 0.04, n), rng.uniform(-L + 0.1, L - 0.1, n), np.clip(rng.lognormal(np.log(0.062), 0.45, n), 0.025, 0.20)
    stones(m, np.stack([x, heap(x, z) + 0.16 * d, z], 1), d, rng, black * np.clip(rng.lognormal(0.1, 0.35, (n, 1)), 0.5, 2.6), PAINT, points=11, squash=(1, 0.8, 0.9), tag="coal", soften=0.12)
    underframe(m, L, 1.0, seed=seed, gear=False, clear=(-3.4, 3.4))
    lathe(m, PAINT, [(0.0005, 0), (0.12, 0.0), (0.145, 0.03), (0.15, 0.40), (0.165, 0.405), (0.165, 0.425), (0.09, 0.44), (0.0005, 0.45)], 20, (0.55, 1.22, -L + 0.55), (0, 0, 1), c=UNDER * 1.3, hard=(3, 4, 5), tag="gear")
    lathe(m, PAINT, [(0.0005, 0), (0.10, 0.015), (0.15, 0.06), (0.155, 0.10), (0.155, 0.52), (0.10, 0.60), (0.0005, 0.62)], 20, (-0.60, 1.22, -L + 0.45), (0, 0, 1), c=UNDER * 1.3, tag="gear")
    m.merge(running(seed))
    finish(m, seed, dust=0.6, top=0.25)
    write_glb(os.path.join(OUT, name + ".glb"), [("Hopper", m, (0, 0, 0))])


# ---- tank car --------------------------------------------------------------------------------------------------------------

def tankcar(name, seed, base, number):
    """A riveted tank with an expansion dome on a steel underframe, black, streaked under its dome by years of loading."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    L, R, YC, H = 6.70, 1.045, 2.345, 6.02
    base = np.array(base) / 0.8
    trim = lambda k: base * k
    bare = {"tank": flaking(seed, 0.045, lambda p: 0.8 * smooth(-0.35, -0.85, (p[:, 1] - YC) / R) + 0.35 * smooth(0.8, 1.0, (p[:, 1] - YC) / R)), "dome": flaking(seed + 1, 0.08), "sill": flaking(seed + 2, 0.12), "strap": flaking(seed + 3, 0.2)}
    rust = stain(bare["tank"], 0.6)
    skin = coat(base, seed, fade=0.55, streak=0.42, rust=rust)

    def spilt(p):
        # Oil that has run down from the dome's hatch and vents, matt with dust at its edges.
        a = np.arctan2(p[:, 0], p[:, 1] - YC)
        run = np.exp(-(p[:, 2] / (0.42 + 0.10 * noise(np.stack([a, 0 * a], 1), 2.0, seed + 8, 2))) ** 2) * (0.55 + 0.55 * noise(np.stack([p[:, 2] * 1.0, 0.25 * a], 1), (9, 1), seed + 9, 3))
        c = skin(p)
        c = mix(c, np.array([0.020, 0.017, 0.014]), np.clip(run, 0, 0.92))
        # Bleached along the top, where sun and boots have been.
        return mix(c, np.array([0.16, 0.145, 0.13]), 0.50 * np.clip(smooth(0.55, 1.0, (p[:, 1] - YC) / R) * (0.5 + 0.7 * noise(p, (1.4, 1, 1.4), seed + 10, 3)), 0, 1))
    courses = np.linspace(-H, H, 6)
    lap = lambda z: 0.0045 * (np.clip(np.searchsorted(courses, z), 1, 5) % 2)
    a = np.linspace(0, TAU, 109)
    zs = grid_line(-H, H, 0.045, courses[1:-1] - 0.004, courses[1:-1] + 0.004)

    def round_(U, V):
        r = R + lap(U) + 0.004 * noise(np.stack([np.cos(V) * 1.2, np.sin(V) * 1.2, U], -1).reshape(-1, 3), (1, 1, 0.8), seed + 4, 2).reshape(U.shape)
        return np.stack([r * np.sin(V), YC + r * np.cos(V), U], -1)
    out = lambda p: np.stack([p[:, 0], p[:, 1] - YC, 0 * p[:, 0]], 1)
    sheet(m, PAINT, zs, a, round_, lambda p: spilt(p) * (1 - 0.45 * np.exp(-(np.abs(p[:, 2:3] - courses[None]).min(1) / 0.014) ** 2))[:, None], "tank", out)
    for e in (1, -1):
        t = np.linspace(0, 1, 15)
        prof = np.concatenate([[(R + 0.007, -0.03)], np.stack([(R + 0.007) * np.sqrt(np.clip(1 - (0.985 * t) ** 3.2, 0, 1)), 0.34 * t ** 0.9], 1)])
        prof[-1, 0] = 0.0005
        n = len(m.blocks)
        lathe(m, PAINT, prof, 72, (0, YC, e * H), (0, 0, e), tag="tank")
        for b in m.blocks[n:]:
            b["c"][:, :3] = skin(b["p"])
        q = np.arange(72) / 72 * TAU
        for d in (0.030, 0.085):
            p = np.stack([(R + 0.002) * np.sin(q), YC + (R + 0.002) * np.cos(q), np.full(72, e * (H - d))], 1)
            rivets(m, p, out(p), 0.030, spilt(p) * 0.9)
    q = np.arange(88) / 88 * TAU
    for z in courses[1:-1]:
        for d in (-0.055, 0.030):
            r = R + float(lap(z + d)) + 0.001
            p = np.stack([r * np.sin(q), YC + r * np.cos(q), np.full(88, z + d)], 1)
            rivets(m, p, out(p), 0.030, spilt(p) * 0.9)
    for s in (1, -1):
        for d in (0.0, 0.045):
            b = np.radians(118) + d / R
            z = np.arange(-H + 0.15, H - 0.1, 0.075)
            p = np.stack([np.full(len(z), s * (R + 0.004) * np.sin(b)), np.full(len(z), YC + (R + 0.004) * np.cos(b)), z], 1)
            rivets(m, p, out(p), 0.028, spilt(p) * 0.9)
    # The dome: a riveted drum with a dished top, hatch, two safety valves, a vent.
    rd, y0, y1 = 0.70, YC + R - 0.30, 3.98
    n = len(m.blocks)
    lathe(m, PAINT, [(rd, y0), (rd, 3.45), (rd, 3.62), (rd, 3.80), (rd - 0.012, 3.88), (rd - 0.05, 3.935), (rd - 0.16, 3.975), (rd - 0.40, 4.0), (0.0005, 4.01)], 60, c=trim(1), tag="dome")
    for b in m.blocks[n:]:
        b["c"][:, :3] = spilt(b["p"] * (1, 1, 0.6))
    q = np.arange(46) / 46 * TAU
    for y in (3.845, 3.775):
        p = np.stack([(rd + 0.001) * np.sin(q), np.full(46, y), (rd + 0.001) * np.cos(q)], 1)
        rivets(m, p, p * (1, 0, 1), 0.028, trim(1.0))
    # The flange that rivets it to the tank.
    ring = np.linspace(0, TAU, 61)
    foot = []
    for r in (rd - 0.005, rd + 0.105):
        x = r * np.sin(ring)
        foot.append(np.stack([x, YC + np.sqrt(np.clip((R + 0.012) ** 2 - x ** 2, 0.01, None)), r * np.cos(ring)], 1))
    foot = np.array(foot)
    from rural_lib import grid_faces, normals_of
    f = grid_faces(2, 61)
    nn = normals_of(foot.reshape(-1, 3), f)
    if nn[:, 1].sum() < 0:
        f, nn = f[:, ::-1], -nn
    m.add(PAINT, foot, f, nn, None, trim(1.1), tag="dome")
    x = (rd + 0.055) * np.sin(q)
    p = np.stack([x, YC + np.sqrt((R + 0.012) ** 2 - x ** 2), (rd + 0.055) * np.cos(q)], 1)
    rivets(m, p, out(p), 0.028, trim(1.0))
    lathe(m, PAINT, [(0.30, 0), (0.30, 0.05), (0.275, 0.075), (0.20, 0.095), (0.0005, 0.105)], 32, (0, 3.985, 0.10), c=trim(1.3), hard=(1,), tag="dome")
    for k in range(8):
        b = TAU * k / 8
        lathe(m, PAINT, [(0.022, 0), (0.022, 0.05), (0.012, 0.055), (0.012, 0.085), (0.0005, 0.087)], 8, (0.315 * np.sin(b), 3.985, 0.10 + 0.315 * np.cos(b)), c=trim(1.5), tag="dome")
    for x in (-0.20, 0.20):
        lathe(m, PAINT, [(0.075, 0), (0.075, 0.02), (0.050, 0.03), (0.050, 0.14), (0.068, 0.145), (0.068, 0.20), (0.04, 0.215), (0.0005, 0.22)], 16, (x, 3.985, -0.40), c=trim(1.4), hard=(1, 2, 4, 5), tag="dome")
    # Saddles over the trucks, straps, the outlet below.
    for z in (-TRUCKS, TRUCKS):
        arc = [((R + 0.012) * np.sin(b), YC - (R + 0.012) * np.cos(b)) for b in np.radians(np.linspace(62, -62, 21))]
        extrude(m, PAINT, [(-0.98, 1.0), (0.98, 1.0), (1.02, 1.60)] + arc + [(-1.02, 1.60)], -0.16, 0.16, at=(0, 0, z), bevel=0.01, c=UNDER * 1.4, step=0.08, inner=0.12, tag="sill")
    for z in (-2.55, 2.55, -0.98, 0.98):
        b = np.linspace(-np.radians(116), np.radians(116), 61)
        sec = np.stack([np.stack([(R + 0.004 + t) * np.sin(b), YC + (R + 0.004 + t) * np.cos(b), np.full(61, z + d)], 1) for t, d in ((0.0, -0.042), (0.010, -0.040), (0.010, 0.040), (0.0, 0.042))], 1)
        loft(m, PAINT, sec, trim(1.3), close=False, caps=False, hard=(1, 2), flip=False, tag="strap")
        for s in (-1, 1):
            b1 = np.radians(116)
            p = np.array([s * (R + 0.01) * np.sin(b1), YC + (R + 0.01) * np.cos(b1), z])
            tube(m, PAINT, [p, (s * 0.80, 1.30, z), (s * 0.70, 1.0, z)], 0.017, 8, trim(1.4), tag="strap")
            box(m, PAINT, (0.05, 0.07, 0.07), (s * 0.795, 1.27, z), 0.008, trim(1.5), tag="strap")
    lathe(m, PAINT, [(0.16, 0), (0.16, 0.04), (0.095, 0.05), (0.095, 0.32), (0.125, 0.33), (0.125, 0.40), (0.085, 0.42), (0.085, 0.56), (0.10, 0.57), (0.10, 0.64), (0.0005, 0.65)], 20, (0, YC - R + 0.02, 0), (0, -1, 0), c=UNDER * 1.3, hard=(1, 2, 3, 5, 7, 9), tag="gear")
    # Running boards on brackets, end platforms, handrail, ladders, steps by the dome.
    for s in (-1, 1):
        for a0, a1 in zip(np.linspace(-L, L, 4)[:-1], np.linspace(-L, L, 4)[1:]):
            for x in (1.27, 1.43):
                plank(m, (s * x, 1.075, a0 + 0.004), (s * x, 1.075, a1 - 0.004), 0.152, 0.045, rng, tone=np.array([0.50, 0.45, 0.40]) * rng.uniform(0.75, 1.15), step=0.10, warp=0.006, worn=0.006, tag="walk")
        for z in np.linspace(-L + 0.25, L - 0.25, 9):
            extrude(m, PAINT, [(0.16, 0.74), (1.50, 0.985), (1.50, 1.05), (0.16, 1.05)] if s > 0 else [(-1.50, 0.985), (-0.16, 0.74), (-0.16, 1.05), (-1.50, 1.05)], -0.035, 0.035, at=(0, 0, z), bevel=0.004, c=UNDER * 1.2, step=0.4, tag="sill")
        box(m, PAINT, (0.012, 0.13, 2 * L), (s * 1.512, 1.015, 0), 0.003, trim(1.2), cells=0.14, tag="sill")
        side = np.linspace(-H, H, 8)
        for z in side:
            y = 2.42
            tube(m, PAINT, [(s * (R - 0.01), y, z), (s * (R + 0.145), y + 0.005, z)], 0.014, 7, trim(1.3), tag="grab")
        r = -s
        for q in (r, -r):
            step(m, s * 1.50, q * (L - 0.27), 0.98, s, trim(1.3))
            tube(m, PAINT, [(s * 1.49, 1.06, q * (L - 0.10)), (s * 1.49, 1.62, q * (L - 0.10)), (s * 1.44, 1.98, q * (L - 0.22)), (s * 1.24, 2.40, q * (H + 0.10))], 0.013, 7, trim(1.3), tag="grab")
        # The ladder up to the dome's platform.
        z0 = 0.95 * r
        foot, head = np.array([s * 1.36, 1.10, 0]), np.array([s * 1.04, 3.36, 0])
        bend = np.array([s * 1.245, 2.42, 0])
        for d in (-0.21, 0.21):
            tube(m, PAINT, curve([foot + (0, 0, z0 + d), bend + (0, 0, z0 + d), head + (0, 0, z0 + d)], count=12), 0.014, 7, trim(1.3), up=(0, 0, 1), tag="ladder")
        way = curve([foot, bend, head], count=9)
        for p in way[1:-1]:
            tube(m, PAINT, [p + (0, 0, z0 - 0.21), p + (0, 0, z0 + 0.21)], 0.0105, 7, trim(1.4), caps=False, tag="ladder")
        for x in (0.93, 1.09):
            plank(m, (s * x, 3.355, -1.20), (s * x, 3.355, 1.20), 0.150, 0.040, rng, tone=np.array([0.42, 0.38, 0.33]) * rng.uniform(0.8, 1.1), step=0.09, tag="walk")
        for z in (-1.05, -0.35, 0.35, 1.05):
            tube(m, PAINT, [(s * 0.70, YC + 0.80, z), (s * 1.16, 3.325, z)], 0.014, 6, trim(1.3), tag="grab")
            box(m, PAINT, (0.40, 0.012, 0.045), (s * 0.99, 3.330, z), 0.003, trim(1.3), tag="grab")
        rail = _bent([(s * 1.15, 3.36, -1.16), (s * 1.15, 4.10, -1.16), (s * 1.15, 4.10, 1.16), (s * 1.15, 3.36, 1.16)], 0.12)
        tube(m, PAINT, rail, 0.013, 7, trim(1.4), up=(1, 0, 0), tag="grab")
        # Lettering, wrapped round the shell.
        worn = flaking(seed + 70 + s, 0.12, scale=2.2)
        on = lambda z, y: np.sqrt(np.clip((R + 0.0045) ** 2 - (y - YC) ** 2, 0.01, None))
        ink = lambda p: WHITE * (0.86 + 0.12 * noise(p, (6, 1.2, 6), seed + 5, 2))[:, None]
        letters(m, "SRVX", (0, 2.44, s * 4.35), s, 0.25, ink, width=0.70, weight=0.17, worn=worn, centre=True, on=on)
        letters(m, number, (0, 2.08, s * 4.35), s, 0.25, ink, width=0.70, weight=0.17, worn=worn, centre=True, on=on)
        letters(m, "SNAKE RIVER", (0, 2.44, -s * 3.75), s, 0.25, ink, width=0.66, weight=0.17, worn=worn, centre=True, on=on)
        letters(m, "REFINING CO", (0, 2.08, -s * 3.75), s, 0.25, ink, width=0.66, weight=0.17, worn=worn, centre=True, on=on)
        for k, line in enumerate(("CAPY  80000 LBS", "LT WT 47300", "TANK 8074 GALS", "TESTED 3-52")):
            letters(m, line, (0, 1.86 - 0.075 * k, s * 2.45), s, 0.048, ink, width=0.60, weight=0.16, worn=worn, centre=True, on=on)
    # The handrail runs all the way round the tank.
    y = 2.43
    loop = [(1.19, y, -H), (1.19, y, H - 0.02)] + [(1.19 * np.cos(b), y, H + 0.52 * np.sin(b)) for b in np.linspace(0.25, np.pi - 0.25, 13)] + [(-1.19, y, H - 0.02), (-1.19, y, -H)]
    back = [(1.19 * np.cos(b), y, -H - 0.52 * np.sin(b)) for b in np.linspace(np.pi - 0.25, 0.25, 13)] + [(1.19, y, -H)]
    path = np.concatenate([loop[:1], np.linspace(loop[0], loop[1], 40)[1:], loop[2:-2], np.linspace(loop[-2], loop[-1], 40), back])
    tube(m, PAINT, path, 0.0165, 7, trim(1.4), caps=False, tag="grab")
    for e in (1, -1):
        for q in (0.10, 0.26):
            plank(m, (-1.18, 1.075, e * (L - q)), (1.18, 1.075, e * (L - q)), 0.150, 0.045, rng, tone=np.array([0.50, 0.45, 0.40]) * rng.uniform(0.8, 1.1), step=0.10, tag="walk")
        box(m, PAINT, (3.0, 0.20, 0.022), (0, 0.95, e * (L + 0.012)), 0.005, trim(1.2), cells=0.15, tag="sill")
        box(m, PAINT, (0.44, 0.40, 0.09), (0, 0.876, e * (L + 0.055)), 0.02, trim(1.0), tag="sill")
        grab(m, (-0.42, 1.0, e * (L + 0.02)), (0.42, 1.0, e * (L + 0.02)), (0, 0, e), trim(1.4))
        if e < 0:
            tube(m, PAINT, [(0.62, 0.95, e * (L + 0.06)), (0.62, 2.05, e * (L + 0.06))], 0.020, 8, trim(1.3), tag="brake")
            ring = np.linspace(0, TAU, 33)
            tube(m, PAINT, np.stack([0.62 + 0.20 * np.cos(ring), np.full(33, 2.06), e * (L + 0.06) + 0.20 * np.sin(ring)], 1), 0.013, 7, trim(1.4), caps=False, tag="brake")
            for b in np.arange(4) * TAU / 4:
                tube(m, PAINT, [(0.62, 2.03, e * (L + 0.06)), (0.62 + 0.2 * np.cos(b), 2.06, e * (L + 0.06) + 0.2 * np.sin(b))], 0.009, 6, trim(1.4), caps=False, tag="brake")
    for tag, field in bare.items():
        peel(m, tag, RUST, field, rusty(seed, 0.55))
    underframe(m, L, 1.0, seed=seed)
    m.merge(running(seed))
    finish(m, seed, dust=0.62, top=0.16)
    write_glb(os.path.join(OUT, name + ".glb"), [("Tankcar", m, (0, 0, 0))])


# ---- flat car --------------------------------------------------------------------------------------------------------------

def flatcar(name, seed, base, number):
    """A flat car: a deck of worn planks on fishbellied sills, loaded with peeled poles between stakes."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    L, W = 6.72, 1.42
    base = np.array(base) / 0.8
    trim = lambda k: base * k
    bare = {"sill": flaking(seed, 0.10, lambda p: 0.5 * smooth(0.75, 0.6, p[:, 1])), "pocket": flaking(seed + 1, 0.2)}
    paint = coat(base, seed, fade=0.7, rust=stain(bare["sill"], 0.4))
    top = 1.150
    # Deck.
    edges = np.linspace(-L, L, 77)
    for a, b in zip(edges[:-1], edges[1:]):
        t = np.array([(0.47, 0.42, 0.36), (0.36, 0.315, 0.27), (0.56, 0.52, 0.47)][rng.integers(3)]) * rng.uniform(0.85, 1.15)
        y = top - 0.032 + rng.normal(0, 0.002)
        plank(m, (-W - rng.uniform(0, 0.02), y, (a + b) / 2), (W + rng.uniform(0, 0.02), y, (a + b) / 2), b - a - 0.007, 0.064, rng, tone=t, step=0.16, warp=0.003, worn=0.008, streak=0.3, tag="deck")
    for s in (1, -1):
        out = [(-L, 1.08), (-L, 0.80), (-4.1, 0.80), (-3.0, 0.60), (3.0, 0.60), (4.1, 0.80), (L, 0.80), (L, 1.08)]
        n = len(m.blocks)
        extrude(m, PAINT, out, -0.014, 0.0, frame=SIDE(s), at=(s * (W + 0.02), 0, 0), bevel=0.003, step=0.12, inner=0.09, tag="sill")
        for b in m.blocks[n:]:
            b["c"][:, :3] = paint(b["p"])
        q = rows((-L + 0.06, L - 0.06, 1.035, 1.035, 0.10), (-2.95, 2.95, 0.645, 0.645, 0.10))
        rivets(m, np.stack([np.full(len(q), s * (W + 0.021)), q[:, 1], q[:, 0]], 1), (s, 0, 0), 0.024, trim(0.95))
        box(m, PAINT, (0.095, 0.016, 5.9), (s * (W - 0.03), 0.606, 0), 0.004, trim(0.8), cells=0.2, tag="sill")
        zs = np.linspace(-L + 0.55, L - 0.55, 11)
        for k, z in enumerate(zs):
            # Stake pockets: a cast loop outside the sill.
            for d in (-0.062, 0.062):
                box(m, PAINT, (0.085, 0.16, 0.022), (s * (W + 0.060), 0.99, z + d), 0.005, trim(0.9), tag="pocket")
            box(m, PAINT, (0.020, 0.16, 0.146), (s * (W + 0.104), 0.99, z), 0.005, trim(0.9), tag="pocket")
            if k in (1, 4, 6, 9):
                lean = rng.normal(0, 0.012)
                log(m, [(s * (W + 0.062), 0.88, z), (s * (W + 0.058 + lean * 0.5), 1.6, z), (s * (W + 0.050 + lean), 2.42, z + rng.normal(0, 0.02))], 0.047, 0.040, rng, sides=12, step=0.14, checks=1, tone=(0.50, 0.42, 0.34), tag="load")
        for r in (1, -1):
            step(m, s * (W + 0.02), r * (L - 0.30), 0.84, s, trim(0.9), drop=0.30)
            grab(m, (s * (W + 0.022), 0.94, r * (L - 0.12)), (s * (W + 0.022), 0.94, r * (L - 0.50)), (s, 0, 0), trim(1.0))
        ink = lambda p: WHITE * (0.86 + 0.12 * noise(p, (6, 1.2, 6), seed + 5, 2))[:, None]
        worn = flaking(seed + 70 + s, 0.14, scale=2.4)
        letters(m, "SRV " + number, (s * (W + 0.021), 0.755, s * 1.9), s, 0.17, ink, width=0.70, weight=0.17, worn=worn, centre=True)
        letters(m, "CAPY 100000 LT WT 41800", (s * (W + 0.021), 0.76, -s * 1.6), s, 0.055, ink, width=0.60, weight=0.16, worn=worn, centre=True)
    for e in (1, -1):
        box(m, PAINT, (2 * W + 0.04, 0.30, 0.022), (0, 0.935, e * (L + 0.006)), 0.005, trim(0.9), cells=0.12, tag="sill")
        box(m, PAINT, (0.44, 0.38, 0.09), (0, 0.876, e * (L + 0.055)), 0.02, trim(0.8), tag="sill")
        grab(m, (-0.95, 0.98, e * (L + 0.018)), (-0.45, 0.98, e * (L + 0.018)), (0, 0, e), trim(1.0))
        grab(m, (0.45, 0.98, e * (L + 0.018)), (0.95, 0.98, e * (L + 0.018)), (0, 0, e), trim(1.0))
    # Bolsters across the deck, then the poles in rows, each layer in the hollows of the one below.
    for z in (-4.4, -1.4, 1.5, 4.5):
        plank(m, (-1.36, top + 0.052, z), (1.36, top + 0.052, z), 0.115, 0.10, rng, tone=(0.42, 0.36, 0.30), step=0.12, tag="load")
    d = 0.262
    y = top + 0.105 + d / 2
    kinds = [(0.66, 0.56, 0.44), (0.55, 0.45, 0.34), (0.60, 0.55, 0.48), (0.44, 0.35, 0.27)]
    for layer, count in enumerate((10, 9, 8, 7, 4)):
        for k in range(count):
            x = (k - (count - 1) / 2) * d * 1.005 + rng.normal(0, 0.006)
            r0, r1 = d / 2 * rng.uniform(0.93, 1.03), d / 2 * rng.uniform(0.74, 0.86)
            if rng.random() < 0.5:
                r0, r1 = r1, r0
            z0, z1 = -5.9 + rng.normal(0, 0.10), 5.9 + rng.normal(0, 0.10)
            sag = rng.normal(0, 0.012, 2)
            log(m, [(x, y + r0 - d / 2, z0), (x + sag[0], y + sag[1] * 0.4, 0), (x, y + r1 - d / 2, z1)], r0, r1, rng, sides=16, step=0.20, checks=2, knots=1.0, tone=np.array(kinds[rng.integers(4)]) * rng.uniform(0.85, 1.12), bark=0.05 if rng.random() < 0.4 else 0, tag="load")
        y += d * 0.868
    for z in (-3.3, 3.2):
        # Binding wire over the load, twisted at the side.
        h = y - d * 0.45
        p = curve([(-1.42, 1.02, z), (-1.40, 1.9, z), (-1.05, h - 0.18, z), (-0.45, h + 0.03, z), (0, h + 0.05, z), (0.45, h + 0.03, z), (1.05, h - 0.18, z), (1.40, 1.9, z), (1.42, 1.02, z)], step=0.08)
        tube(m, PAINT, p, 0.006, 6, (0.16, 0.10, 0.07), up=(0, 0, 1), tag="load")
        tube(m, PAINT, p + (0, 0, 0.012), 0.006, 6, (0.16, 0.10, 0.07), up=(0, 0, 1), tag="load")
    for tag, field in bare.items():
        peel(m, tag, RUST, field, rusty(seed))
    underframe(m, L, 1.0, seed=seed)
    m.merge(running(seed))
    finish(m, seed, dust=0.68, top=0.18)
    write_glb(os.path.join(OUT, name + ".glb"), [("Flatcar", m, (0, 0, 0))])


OXIDE, BROWN = (0.165, 0.044, 0.028), (0.105, 0.050, 0.030)

THINGS = {
    "locomotive": lambda n: locomotive(n, OUT),
    "boxcar_1": lambda n: boxcar(n, 601, OXIDE, "40817", "SNAKE RIVER", "THE VALLEY ROUTE"),
    "boxcar_2": lambda n: boxcar(n, 602, BROWN, "31264", "TETON", "& EASTERN", share=0.06, roof_tone=(0.20, 0.19, 0.18), mark="TE"),
    "hopper": lambda n: hopper(n, 611, (0.036, 0.034, 0.033), "7153", "TETON COAL"),
    "tankcar": lambda n: tankcar(n, 621, (0.030, 0.029, 0.028), "2209"),
    "flatcar": lambda n: flatcar(n, 631, OXIDE, "50148"),
}

if __name__ == "__main__":
    print("train")
    for name, make in THINGS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]:
            make(name)
