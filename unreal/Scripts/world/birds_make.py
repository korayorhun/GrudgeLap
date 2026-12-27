"""The birds: swallows, blackbirds and ravens that sit on the power line and beside the road, and a hawk that circles, each with a sitting and a flying mesh, and the tables of the places they may sit at.

Usage: python birds_make.py <Import folder>   (after place.py and scatter.py: reads World/Scatter/wires.f32, poles.f32 and verge_clump.f32; writes World/Birds/<kind>_<pose>.glb and
World/Scatter/perch_<kind>.f32). A blackbird is a raven at BLACKBIRD of its size.

They are only ever seen as small dark shapes against the sky or the land, so what counts is the outline: the wings' plan, the spread primaries, the tail, the way they sit. Axes are glTF's, metres;
the beak along +x, up +y. The flying mesh holds its wings out flat along z; shaders/bird.hlsl beats them about the shoulder and the wrist. COLOR_0 is the plumage (linear), its alpha 1 on the wings, a quarter on the tail.
"""
import math
import os
import sys

import numpy as np

import glb

RAVEN, BEAK = (0.013, 0.013, 0.016), (0.020, 0.019, 0.018)

# Stations of the body from the beak's tip to the root of the tail: x, y of the middle, half width, half height. Wing: span station (0 shoulder, 1 tip) with the leading and the trailing edge's x.
KINDS = {
    "raven": dict(span=1.22, shoulder=0.045, wrist=0.27, body=((0.335, 0.012, 0.002, 0.003), (0.300, 0.016, 0.010, 0.013), (0.262, 0.020, 0.013, 0.018), (0.240, 0.024, 0.026, 0.028), (0.205, 0.024, 0.036, 0.037),
                  (0.155, 0.014, 0.040, 0.042), (0.075, 0.000, 0.060, 0.060), (-0.020, -0.004, 0.060, 0.056), (-0.110, 0.002, 0.042, 0.037), (-0.175, 0.008, 0.022, 0.016)),
                  lead=((0.0, 0.105), (0.25, 0.135), (0.42, 0.150), (0.62, 0.118), (0.74, 0.078)), trail=((0.0, -0.105), (0.25, -0.112), (0.42, -0.098), (0.62, -0.092), (0.74, -0.085)),
                  fingers=5, reach=1.0, tail=(-0.165, -0.345, 0.030, 0.072, 0.030), top=RAVEN, under=(0.016, 0.016, 0.019), belly=RAVEN, rump=RAVEN, beak=BEAK),
    "hawk": dict(span=1.28, shoulder=0.050, wrist=0.27, body=((0.262, 0.006, 0.002, 0.003), (0.244, 0.012, 0.008, 0.012), (0.224, 0.017, 0.024, 0.026), (0.190, 0.018, 0.036, 0.036), (0.145, 0.010, 0.042, 0.043),
                 (0.065, -0.002, 0.066, 0.064), (-0.030, -0.004, 0.064, 0.058), (-0.120, 0.002, 0.040, 0.034), (-0.175, 0.006, 0.024, 0.016)),
                 lead=((0.0, 0.115), (0.25, 0.150), (0.42, 0.165), (0.62, 0.135), (0.76, 0.100)), trail=((0.0, -0.130), (0.25, -0.140), (0.42, -0.122), (0.62, -0.112), (0.76, -0.090)),
                 fingers=5, reach=0.985, tail=(-0.160, -0.300, 0.034, 0.120, 0.012), top=(0.085, 0.052, 0.030), under=(0.42, 0.36, 0.28), belly=(0.46, 0.39, 0.30), rump=(0.30, 0.115, 0.045), beak=(0.03, 0.03, 0.03)),
    "swallow": dict(span=0.315, shoulder=0.011, wrist=0.050, body=((0.078, 0.003, 0.0005, 0.0008), (0.070, 0.004, 0.003, 0.003), (0.062, 0.005, 0.0085, 0.0085), (0.050, 0.005, 0.0115, 0.0115),
                    (0.036, 0.002, 0.0125, 0.0130), (0.010, 0.000, 0.0155, 0.0150), (-0.018, 0.001, 0.0130, 0.0115), (-0.045, 0.002, 0.0065, 0.0050)),
                    lead=((0.0, 0.030), (0.20, 0.044), (0.36, 0.040), (0.60, 0.012), (0.85, -0.030), (1.0, -0.062)), trail=((0.0, -0.016), (0.20, -0.016), (0.36, -0.020), (0.60, -0.030), (0.85, -0.048), (1.0, -0.064)),
                    fingers=0, reach=1.0, tail=(-0.040, -0.105, 0.007, 0.022, -0.050), top=(0.016, 0.026, 0.060), under=(0.075, 0.066, 0.060), belly=(0.46, 0.30, 0.17), rump=(0.020, 0.028, 0.055), beak=(0.02, 0.02, 0.02)),
}


def table(stations, x):
    s = np.array(stations, float)
    return np.interp(x, s[:, 0], s[:, 1])


class Shape:
    """Vertices, colours and triangles; the normals come from the faces, weighted by their area."""

    def __init__(self):
        self.p, self.c, self.t, self.n = [], [], [], 0

    def add(self, points, colours, triangles):
        self.p.append(np.asarray(points, float)); self.c.append(np.asarray(colours, float)); self.t.append(np.asarray(triangles, int) + self.n)
        self.n += len(points)

    def done(self):
        p, c, t = np.concatenate(self.p), np.concatenate(self.c), np.concatenate(self.t)
        face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        n = np.zeros_like(p)
        for k in range(3):
            np.add.at(n, t[:, k], face)
        return p, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12), c, t


def loft(shape, stations, colour, sides=10, alpha=0.0):
    """A closed skin over ellipses along x; colour(x share, up) gives its plumage."""
    s = np.array(stations, float)
    turn = np.linspace(0.0, 2.0 * math.pi, sides, endpoint=False)
    points = np.stack([np.repeat(s[:, 0:1], sides, 1), s[:, 1:2] + s[:, 3:4] * np.sin(turn), s[:, 2:3] * np.cos(turn)], -1).reshape(-1, 3)
    share = np.repeat(np.linspace(0.0, 1.0, len(s)), sides)
    colours = np.column_stack([np.array([colour(a, b) for a, b in zip(share, np.tile(np.sin(turn), len(s)))]), np.full(len(points), alpha)])
    triangles = []
    for i in range(len(s) - 1):
        for k in range(sides):
            a, b, c, d = i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + k, (i + 1) * sides + (k + 1) % sides
            triangles += [(a, b, c), (b, d, c)]
    for first, turned in ((0, -1), ((len(s) - 1) * sides, 1)):
        triangles += [(first, first + k, first + k + 1)[::turned] for k in range(1, sides - 1)]
    shape.add(points, colours, triangles)


def sheet(shape, grid, top, under, thick, alpha):
    """A thin feathered sheet: the grid (rows, columns, 3) once as its upper and once as its lower face."""
    rows, columns = grid.shape[:2]
    for way, colour in ((1.0, top), (-1.0, under)):
        points = grid.reshape(-1, 3) + (0.0, way * thick, 0.0)
        colours = colour.reshape(-1, 3) if isinstance(colour, np.ndarray) and colour.ndim == 3 else np.tile(colour, (len(points), 1))
        triangles = []
        for i in range(rows - 1):
            for k in range(columns - 1):
                a, b, c, d = i * columns + k, i * columns + k + 1, (i + 1) * columns + k, (i + 1) * columns + k + 1
                triangles += [(a, b, c), (b, d, c)] if way > 0 else [(a, c, b), (b, c, d)]
        shape.add(points, np.column_stack([colours, np.full(len(points), alpha)]), triangles)


def wing(shape, k, side):
    """One wing held out flat: the arm and the hand as one sheet, the outer primaries as fingers with air between them."""
    root, tip = k["shoulder"], k["span"] / 2.0
    last = k["lead"][-1][0]
    along = np.linspace(0.0, last, 12)
    across = np.linspace(0.0, 1.0, 5)
    lead, trail = table(k["lead"], along), table(k["trail"], along)
    x = lead[:, None] + (trail - lead)[:, None] * across
    camber = 0.10 * (lead - trail)[:, None] * np.sin(math.pi * np.sqrt(across)) * (1.0 - 0.6 * along[:, None])
    z = side * (root + along * (tip - root))[:, None] * np.ones_like(x)
    grid = np.stack([x, camber + 0.35 * root, z], -1)
    # Darker flight feathers behind, paler coverts before them; a dark leading edge under a hawk's arm.
    top = np.array(k["top"]) * (1.15 - 0.45 * across)[None, :, None] * np.ones(x.shape + (1,))
    under = np.array(k["under"]) * np.where(across < 0.12, 0.35, np.where(across > 0.86, 0.55, 1.0))[None, :, None] * np.ones(x.shape + (1,))
    if side < 0:
        grid, top, under = grid[::-1], top[::-1], under[::-1]
    sheet(shape, grid, top, under, 0.012 * (k["lead"][0][1] - k["trail"][0][1]), 1.0)
    if not k["fingers"]:
        return
    a, b = float(table(k["lead"], last)), float(table(k["trail"], last))
    for i in range(k["fingers"]):
        f0, f1 = i / k["fingers"], (i + 1) / k["fingers"]
        base = np.array([a + (b - a) * f0, a + (b - a) * f1])
        reach = k["reach"] * (1.0 - 0.10 * abs(i - 1.2) ** 1.25 / 2.0)                        # the second and third primaries are the longest
        lean = -0.012 - 0.052 * f0
        steps = np.linspace(0.0, 1.0, 5)
        middle = base.mean() + lean * steps ** 1.3
        half = (base[0] - base[1]) / 2.0 * np.array([1.04, 0.86, 0.72, 0.56, 0.14])
        out = root + (last + (reach - last) * steps) * (tip - root)
        grid = np.stack([np.stack([middle + half, middle - half], 1), np.repeat((0.35 * root + 0.05 * (out - out[0]) ** 1.0)[:, None], 2, 1), side * np.repeat(out[:, None], 2, 1)], -1)
        if side < 0:
            grid = grid[::-1]
        sheet(shape, grid, np.array(k["top"]) * 0.62, np.array(k["under"]) * 0.42, 0.0015, 1.0)


def tail(shape, k):
    """The fan: from its root to its end, half widths there and here; the middle feathers longer (a wedge) or, below nothing, shorter (a fork)."""
    x0, x1, w0, w1, wedge = k["tail"]
    across, along = np.linspace(-1.0, 1.0, 9), np.linspace(0.0, 1.0, 5)
    reach = x1 - wedge * (1.0 - np.abs(across) ** 1.4)
    x = x0 + (reach - x0)[None, :] * along[:, None]
    z = across[None, :] * (w0 + (w1 - w0) * along)[:, None]
    y = 0.006 * k["span"] - 0.10 * np.abs(z)
    top = np.array(k["rump"]) * (1.0 - 0.45 * (along > 0.8))[:, None, None] * np.ones(x.shape + (1,))
    under = np.array(k["under"]) * (1.0 - 0.45 * (along > 0.8))[:, None, None] * np.ones(x.shape + (1,))
    sheet(shape, np.stack([x, y, z], -1)[:, ::-1], top, under, 0.0012 * k["span"], 0.25)


def plumage(k):
    def colour(share, up):
        if share < 0.24:
            return k["beak"]
        mix = 1.0 / (1.0 + math.exp(-(up + 0.15) * 7.0))
        return np.array(k["top"]) * mix + np.array(k["belly"]) * (1.0 - mix)
    return colour


def flying(k):
    shape = Shape()
    loft(shape, k["body"], plumage(k))
    tail(shape, k)
    for side in (1.0, -1.0):
        wing(shape, k, side)
    return shape.done()


def sitting(k, pitch, feet, foot):
    """On a perch: the body tipped up, the head level, the wings folded along the flanks to the tail. The feet stand at the origin."""
    shape = Shape()
    s = np.array(k["body"], float)
    loft(shape, s, plumage(k))
    x0, x1, w0, w1, wedge = k["tail"]
    closed = dict(k, tail=(x0, x1, w0, w0 * 1.25, wedge * 0.4))
    tail(shape, closed)
    long, wide, high = s[0, 0] - x1, s[:, 2].max(), s[:, 3].max()
    for side in (1.0, -1.0):
        front, back = 0.16 * long + x0 * 0.0, x1 + 0.12 * long
        stations = []
        for f in np.linspace(0.0, 1.0, 9):
            thick = math.sin(math.pi * min(f * 1.25 + 0.06, 1.0)) ** 0.6 if f < 0.75 else 1.0 - (f - 0.75) * 3.0
            stations.append((front + (back - front) * f, 0.32 * high * (1.0 - f), 0.30 * wide * max(thick, 0.12), (0.72 * high) * max(math.sin(math.pi * min(f + 0.12, 1.0)) ** 0.7, 0.10)))
        before = shape.n
        loft(shape, stations, lambda share, up: np.array(k["top"]) * (0.95 - 0.35 * share), sides=8)
        shape.p[-1][:, 2] += side * 0.80 * wide * (1.0 - 0.55 * np.linspace(0.0, 1.0, 9).repeat(8))
        assert shape.n > before
    p, n, c, t = shape.done()
    # Tipped up about the hips; the neck bends the head back to the level.
    turn = math.radians(pitch)
    neck = s[3, 0] * 0.72
    head = np.clip((p[:, 0] - neck) / (s[3, 0] - neck), 0.0, 1.0)
    angle = turn * (1.0 - 0.85 * head)
    pivot = np.array([neck * math.cos(turn), neck * math.sin(turn)])
    rx = np.where(head > 0, pivot[0] + (p[:, 0] - neck) * np.cos(angle) - p[:, 1] * np.sin(angle), p[:, 0] * math.cos(turn) - p[:, 1] * math.sin(turn))
    ry = np.where(head > 0, pivot[1] + (p[:, 0] - neck) * np.sin(angle) + p[:, 1] * np.cos(angle), p[:, 0] * math.sin(turn) + p[:, 1] * math.cos(turn))
    nx, ny = n[:, 0] * np.cos(angle) - n[:, 1] * np.sin(angle), n[:, 0] * np.sin(angle) + n[:, 1] * np.cos(angle)
    p, n = np.column_stack([rx, ry + feet, p[:, 2]]), np.column_stack([nx, ny, n[:, 2]])
    legs = Shape()
    for side in (1.0, -1.0):
        stations = np.array([(0.0, 0.0, foot, foot), (feet, 0.0, foot * 1.6, foot * 1.6)])
        loft(legs, stations, lambda share, up: k["beak"], sides=5)
        q = legs.p[-1]
        legs.p[-1] = np.column_stack([q[:, 1], q[:, 0], q[:, 2] + side * 0.35 * wide])[:, :]
        legs.t[-1] = legs.t[-1][:, ::-1]
    lp, ln, lc, lt = legs.done()
    return np.concatenate([p, lp]), np.concatenate([n, ln]), np.concatenate([c, lc]), np.concatenate([t, lt + len(p)])


def outside(p, n, c, t):
    """How many of the body's normals look away from its middle line: a check on the winding, printed."""
    body = (c[:, 3] < 0.5) & (np.abs(n[:, 0]) < 0.9)
    middle = np.column_stack([p[body, 0], np.full(body.sum(), np.median(p[body, 1])), np.zeros(body.sum())])
    return float((np.einsum("ij,ij->i", n[body], p[body] - middle) > 0).mean())


def row_on_wire(rng, spans, line, count, gaps, turned):
    """Birds shoulder to shoulder on one or two of a span's three wires, with a gap here and there: x, height, z, yaw."""
    middle, birds = rng.uniform(0.22, 0.78), []
    for wire in rng.permutation(3)[: int(rng.integers(1, 3))]:
        points = np.concatenate([spans[line * 3 + wire, :, :3], spans[line * 3 + wire, -1:, 3:]]).astype(float)
        at = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        here = middle * at[-1] + rng.uniform(-3.0, 3.0)
        for _ in range(count):
            here += rng.choice(gaps, p=[0.24, 0.30, 0.24, 0.15, 0.07]) * rng.uniform(0.85, 1.2)
            if not 1.5 < here < at[-1] - 1.5:
                break
            way = points[-1] - points[0]
            yaw = math.degrees(math.atan2(way[2], way[0])) + (90.0 if rng.random() < turned else -90.0) + rng.uniform(-14.0, 14.0)
            birds.append((*(float(np.interp(here, at, points[:, i])) for i in range(3)), yaw))
    return birds


def perches(folder):
    """Rows of the scatter's form, x, height, z, yaw, scale, 0, 0, flock, variant. A flock's places lie within fifteen metres of its first: that is how the game knows them apart (GlpBirds.cpp)."""
    rng = np.random.default_rng(9707)
    read = lambda name, columns: np.fromfile(os.path.join(folder, "Scatter", f"{name}.f32"), np.float32).reshape(-1, columns)
    spans = read("wires", 6).reshape(-1, 16, 6)
    rows = {"swallow": [], "blackbird": [], "raven": []}
    add = lambda kind, x, y, z, yaw, flock, size=1.0: rows[kind].append((x, y, z, yaw, size * rng.uniform(0.94, 1.06), 0.0, 0.0, flock, rng.random()))
    chosen = rng.permutation(len(spans) // 3)[:30]
    for flock, line in enumerate(chosen):
        if flock % 2:
            for x, y, z, yaw in row_on_wire(rng, spans, line, int(rng.integers(5, 13)), [0.14, 0.22, 0.35, 0.9, 2.1], 0.72):
                add("swallow", x, y + 0.012, z, yaw, flock)
        else:
            for x, y, z, yaw in row_on_wire(rng, spans, line, int(rng.integers(4, 11)), [0.22, 0.34, 0.6, 1.4, 2.6], 0.60):
                add("blackbird", x, y + 0.012, z, yaw, flock, BLACKBIRD)
    poles = read("poles", 9)
    for flock, k in enumerate(rng.choice(len(poles), min(len(poles), 10), replace=False)):
        add("raven", float(poles[k, 0]), float(poles[k, 1]) + POLE_TOP, float(poles[k, 2]), rng.uniform(0.0, 360.0), flock)
    # On the ground beside the road, one to three together: where a clump of the verge stands the ground's height is known.
    verge = read("verge_clump", 9)[:, :3].astype(float)
    centres = []
    for k in rng.permutation(len(verge)):
        if len(centres) == 14:
            break
        if all(math.dist(verge[k, ::2], c[::2]) > 130.0 for c in centres):
            centres.append(verge[k])
            away = np.linalg.norm(verge[:, ::2] - verge[k, ::2], axis=1)
            near = np.flatnonzero((away > 0.8) & (away < 4.0))
            for one in [k, *rng.permutation(near)[: int(rng.integers(0, 3))]]:
                add("raven", *verge[one], rng.uniform(0.0, 360.0), 100 + len(centres))
    return rows


BLACKBIRD = 0.38
POLE_TOP = 9.53   # the pole's sawn top above its foot (rural_poles.py, pole_shaft)


def main(folder):
    out = os.path.join(folder, "World", "Birds")
    os.makedirs(out, exist_ok=True)
    for name, k in KINDS.items():
        poses = {"fly": flying(k)}
        if name != "hawk":
            poses["sit"] = sitting(k, *{"raven": (38.0, 0.115, 0.006), "swallow": (52.0, 0.020, 0.0008)}[name])
        for pose, (p, n, c, t) in poses.items():
            w = glb.Writer()
            w.mesh(f"bird_{name}_{pose}", [dict(position=p, normal=n, colour=np.clip(c, 0, 1), index=t, material="Bird")])
            w.save(os.path.join(out, f"bird_{name}_{pose}.glb"))
            size = p.max(0) - p.min(0)
            print(f"bird_{name}_{pose}: {len(t)} triangles, {size[0]:.3f} long, {size[1]:.3f} high, {size[2]:.3f} wide, {outside(p, n, c, t):.0%} of the body's normals outward")
    for name, rows in perches(os.path.join(folder, "World")).items():
        np.array(rows, np.float32).reshape(-1, 9).tofile(os.path.join(folder, "World", "Scatter", f"perch_{name}.f32"))
        print(f"perch_{name}: {len(rows)} places in {len({r[7] for r in rows})} flocks")


if __name__ == "__main__":
    main(sys.argv[1])
