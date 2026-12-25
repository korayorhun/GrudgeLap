"""What is seen when a car's nose is torn open: the beam behind the bumper, the radiator, an engine with its pipes, hoses and boxes, the inner wings and the bulkhead. Nobody looks at it
for long, but a hole with the road behind it gives a wreck away at once. Built from the room there is under each car's bonnet; crash_prepare.py puts it into the crash file.
"""
import math

import numpy as np

CELL = 0.05


class Heap:
    def __init__(self, seed):
        self.position, self.normal, self.colour, self.index, self.count = [], [], [], [], 0
        self.rng = np.random.default_rng(seed)

    def put(self, position, normal, index, colour, metal):
        # Years of dust and oil: no two hand's breadths are the same grey.
        n = len(position)
        blot = 0.78 + 0.30 * np.sin(position @ np.array([31.0, 47.0, 23.0]) + self.count) * np.sin(position @ np.array([-19.0, 13.0, 41.0])) + self.rng.normal(0, 0.05, n)
        self.position.append(position)
        self.normal.append(normal)
        self.colour.append(np.c_[np.clip(np.asarray(colour)[None, :] * np.clip(blot, 0.35, 1.4)[:, None], 0.004, 1.0), np.full(n, metal)])
        self.index.append(np.asarray(index) + self.count)
        self.count += n

    def sheet(self, corner, along, up, colour, metal=0.0, both=True, wave=0.0):
        """A flat piece from a corner along two ways, cut into cells; both: seen from either side."""
        corner, along, up = (np.asarray(v, float) for v in (corner, along, up))
        a, b = max(int(np.linalg.norm(along) / CELL + 0.99), 1), max(int(np.linalg.norm(up) / CELL + 0.99), 1)
        u, v = np.meshgrid(np.linspace(0, 1, a + 1), np.linspace(0, 1, b + 1), indexing="ij")
        n = np.cross(along, up)
        n /= np.linalg.norm(n)
        p = corner + u.ravel()[:, None] * along + v.ravel()[:, None] * up
        if wave:
            p = p + n * (wave * np.sin(u.ravel()[:, None] * a * 1.7) * np.cos(v.ravel()[:, None] * b * 1.3))
        i, j = np.meshgrid(np.arange(a), np.arange(b), indexing="ij")
        q = (i * (b + 1) + j).ravel()
        t = np.concatenate([np.stack([q, q + b + 1, q + b + 2], 1), np.stack([q, q + b + 2, q + 1], 1)])
        self.put(p, np.repeat(n[None], len(p), 0), t, colour, metal)
        if both:
            self.put(p - n * 0.002, np.repeat(-n[None], len(p), 0), t[:, ::-1], colour, metal)

    def box(self, middle, size, colour, metal=0.0, turn=0.0, lean=0.0):
        c, s = math.cos(turn), math.sin(turn)
        cl, sl = math.cos(lean), math.sin(lean)
        frame = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]) @ np.array([[1, 0, 0], [0, cl, -sl], [0, sl, cl]])
        x, y, z = (frame[:, k] * size[k] for k in range(3))
        m = np.asarray(middle, float)
        for corner, a, b in ((m - x / 2 - y / 2 + z / 2, x, y), (m + x / 2 - y / 2 - z / 2, -x, y), (m + x / 2 - y / 2 + z / 2, -z, y), (m - x / 2 - y / 2 - z / 2, z, y),
                             (m - x / 2 + y / 2 + z / 2, x, -z), (m - x / 2 - y / 2 - z / 2, x, z)):
            self.sheet(corner, a, b, colour, metal, both=False)

    def tube(self, points, radius, colour, metal=0.0, sides=9):
        p = np.asarray(points, float)
        # Through the points, softly.
        ends = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
        path = []
        for k in range(1, len(ends) - 2):
            steps = max(int(np.linalg.norm(ends[k + 1] - ends[k]) / 0.025), 2)
            t = np.linspace(0, 1, steps, endpoint=k == len(ends) - 3)[:, None]
            a, b, c, d = ends[k - 1:k + 3]
            path.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
        path = np.concatenate(path)
        way = np.gradient(path, axis=0)
        way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
        side = np.cross(way, [0.31, 0.88, 0.36])
        side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
        other = np.cross(way, side)
        t = np.linspace(0, 2 * np.pi, sides + 1)
        n = side[:, None] * np.cos(t)[None, :, None] + other[:, None] * np.sin(t)[None, :, None]
        q = path[:, None] + n * radius
        i, j = np.meshgrid(np.arange(len(path) - 1), np.arange(sides), indexing="ij")
        k = (i * (sides + 1) + j).ravel()
        tri = np.concatenate([np.stack([k, k + sides + 2, k + sides + 1], 1), np.stack([k, k + 1, k + sides + 2], 1)])
        self.put(q.reshape(-1, 3), n.reshape(-1, 3), tri, colour, metal)

    def drum(self, middle, axis, radius, length, colour, metal=0.0, sides=22):
        """A cylinder with its lids."""
        axis = np.asarray(axis, float) / np.linalg.norm(axis)
        side = np.cross(axis, [0.3, 0.2, 0.93])
        side /= np.linalg.norm(side)
        other = np.cross(axis, side)
        t = np.linspace(0, 2 * np.pi, sides + 1)
        n = side * np.cos(t)[:, None] + other * np.sin(t)[:, None]
        m = np.asarray(middle, float)
        ring = np.concatenate([m - axis * length / 2 + n * radius, m + axis * length / 2 + n * radius])
        k = np.arange(sides)
        self.put(ring, np.concatenate([n, n]), np.concatenate([np.stack([k, k + 1, k + sides + 2], 1), np.stack([k, k + sides + 2, k + sides + 1], 1)]), colour, metal)
        for way in (-1, 1):
            lid = np.concatenate([[m + way * axis * length / 2], m + way * axis * length / 2 + n * radius])
            fan = np.stack([np.zeros(sides, int), 1 + k, 2 + k], 1)
            self.put(lid, np.repeat((way * axis)[None], len(lid), 0), fan if way > 0 else fan[:, ::-1], colour, metal)


def innards(half, bottom, nose, wall, top, seed=5, engine=True):
    """half: half the width there is; bottom: the underside's height; nose, wall: from the bumper's skin to the bulkhead (z); top(z): how high the bonnet is; engine: it is in the nose (else a
    luggage tub is). Metres, x right, y up, z back."""
    h = Heap(seed)
    rng = h.rng
    deep = wall - nose
    room = lambda z: top(z) - 0.07
    bumper = bottom + 0.38 * (top(nose + 0.5 * deep) - bottom) + 0.05
    at = lambda share: nose + share * deep
    steel, alloy, plastic, rubber, sheet = (0.23, 0.23, 0.235), (0.42, 0.42, 0.41), (0.020, 0.020, 0.021), (0.013, 0.013, 0.013), (0.060, 0.060, 0.062)
    # Everything ends in something: the inner wings, the bulkhead, the tray.
    for way in (-1, 1):
        h.sheet((way * half, bottom + 0.12, at(0.10)), (0, 0, 0.90 * deep), (0, room(at(0.5)) - bottom - 0.12, 0), sheet, 0.2, wave=0.006)
        h.box((way * 0.62 * half, bumper - 0.02, at(0.30)), (0.08, 0.11, 0.52 * deep), sheet, 0.5)
        h.drum((way * (half - 0.13), room(at(0.62)) - 0.05, at(0.62)), (0.1 * way, 1, 0), 0.095, 0.11, sheet, 0.4)
        h.drum((way * (half - 0.13), room(at(0.62)) + 0.015, at(0.62)), (0.1 * way, 1, 0), 0.045, 0.04, steel, 0.8)
    h.sheet((-half, bottom + 0.10, wall), (2 * half, 0, 0), (0, room(wall) - bottom - 0.06, 0), (0.030, 0.030, 0.031), 0.0, wave=0.010)
    h.sheet((-half, bottom + 0.05, at(0.06)), (2 * half, 0, 0), (0, 0, 0.94 * deep), (0.018, 0.018, 0.019), 0.0, wave=0.008)
    # The beam behind the bumper, the crossmember the bonnet locks into, the radiator between them.
    h.box((0, bumper, at(0.07)), (1.86 * half, 0.095, 0.045), steel, 0.85)
    h.box((0, bumper, at(0.07) - 0.025), (1.60 * half, 0.030, 0.012), (0.15, 0.15, 0.155), 0.85)
    h.box((0, room(at(0.17)) - 0.005, at(0.17)), (1.84 * half, 0.035, 0.085), sheet, 0.3)
    h.box((0, room(at(0.17)) - 0.045, at(0.155)), (0.10, 0.07, 0.03), steel, 0.8)
    high = max(room(at(0.18)) - bumper + 0.05, 0.16)
    for k in range(int(high / 0.012)):
        y = bumper - 0.07 + (k + 0.5) * 0.012
        h.box((0.04 * half, y, at(0.20)), (1.24 * half, 0.0055, 0.030), (0.055, 0.055, 0.058), 0.6)
    h.sheet((-0.60 * half, bumper - 0.07, at(0.20) + 0.017), (1.26 * half, 0, 0), (0, high, 0), (0.010, 0.010, 0.011))
    for x in (-0.62 * half, 0.70 * half):
        h.box((x, bumper - 0.07 + high / 2, at(0.20)), (0.045, high + 0.02, 0.05), plastic)
    ez, ex, ey = at(0.55), 0.10 * half, room(at(0.55))
    if not engine:
        # The tub: grey felt over a pressed floor, open to the top.
        felt, wide, y = (0.045, 0.044, 0.043), 0.58 * half, max(bumper - 0.10, bottom + 0.10)
        a, b = at(0.34), at(0.92)
        h.sheet((-wide, y, a), (2 * wide, 0, 0), (0, 0, b - a), felt, wave=0.004)
        for way in (-1, 1):
            h.sheet((way * wide, y, a), (0, 0, b - a), (0, room(b) - 0.02 - y, 0), felt, wave=0.004)
        h.sheet((-wide, y, a), (2 * wide, 0, 0), (0, room(a) - 0.02 - y, 0), felt, wave=0.004)
        h.sheet((-wide, y, b), (2 * wide, 0, 0), (0, room(b) - 0.02 - y, 0), felt, wave=0.004)
        h.box((0.1 * half, y + 0.05, at(0.6)), (0.42, 0.09, 0.26), (0.012, 0.012, 0.013), turn=0.3)      # the tool bag
        h.box((0.76 * half, ey - 0.13, at(0.55)), (0.13, 0.17, 0.20), plastic)
        h.box((-0.76 * half, ey - 0.13, at(0.45)), (0.12, 0.15, 0.13), (0.46, 0.46, 0.42), turn=0.2)
        for k in range(7):
            p = np.stack([rng.uniform(0.62, 0.92, 5) * half * rng.choice([-1, 1]), rng.uniform(bumper, ey - 0.03, 5), at(np.sort(rng.uniform(0.12, 0.95, 5)))], 1)
            h.tube(p, rng.uniform(0.004, 0.009), [(0.02, 0.02, 0.02), (0.05, 0.05, 0.05), (0.24, 0.02, 0.015)][k % 3], sides=6)
        return {"position": np.concatenate(h.position), "normal": np.concatenate(h.normal), "colour": np.concatenate(h.colour), "index": np.concatenate(h.index)}
    # The engine, across: block, head, cover with its ribs, manifold.
    h.box((ex, bumper + 0.02, ez), (0.98 * half, 0.24, 0.30 * deep), (0.10, 0.10, 0.10), 0.7)
    h.box((ex, ey - 0.13, ez), (0.90 * half, 0.13, 0.25 * deep), (0.30, 0.30, 0.29), 0.8, lean=0.10)
    h.box((ex, ey - 0.045, ez + 0.01), (0.84 * half, 0.050, 0.19 * deep), plastic, 0.1, lean=0.10)
    for k in range(7):
        h.box((ex + (k - 3) * 0.115 * half, ey - 0.016, ez + 0.01), (0.012, 0.012, 0.18 * deep), (0.035, 0.035, 0.036), lean=0.10)
    h.drum((ex + 0.10, ey - 0.012, ez + 0.03), (0, 1, 0), 0.028, 0.030, (0.30, 0.17, 0.02))
    for k in range(4):
        x = ex + (k - 1.5) * 0.19 * half
        h.tube([(x, ey - 0.13, ez - 0.10 * deep), (x + 0.01, ey - 0.09, ez - 0.17 * deep), (x + 0.02, ey - 0.16, ez - 0.24 * deep), (x + 0.02, bumper + 0.10, ez - 0.24 * deep)], 0.021, alloy, 0.9)
    h.tube([(ex - 0.42 * half, ey - 0.06, ez - 0.17 * deep), (ex + 0.42 * half, ey - 0.06, ez - 0.17 * deep)], 0.034, alloy, 0.9)
    for k, (x, y, r) in enumerate(((0.0, 0.03, 0.075), (0.02, 0.17, 0.055), (0.11, 0.10, 0.045))):
        h.drum((ex + 0.55 * half, bumper + y, ez - 0.04 + x), (1, 0, 0), r, 0.03, (0.16, 0.16, 0.16), 0.8)
    # What stands round it: air box, battery, bottles, the alternator.
    h.box((-0.60 * half, ey - 0.09, at(0.42)), (0.36 * half, 0.13, 0.28 * deep), plastic, turn=0.06)
    h.tube([(-0.44 * half, ey - 0.06, at(0.45)), (-0.28 * half, ey - 0.03, at(0.40)), (-0.10 * half, ey - 0.05, at(0.44))], 0.036, rubber, sides=12)
    h.box((0.70 * half, ey - 0.11, at(0.80)), (0.17, 0.17, 0.235), (0.018, 0.018, 0.019))
    h.box((0.70 * half - 0.05, ey - 0.018, at(0.80) - 0.07), (0.035, 0.022, 0.045), (0.36, 0.018, 0.014))
    h.box((0.74 * half, ey - 0.13, at(0.36)), (0.13, 0.17, 0.12), (0.46, 0.46, 0.42), turn=0.2)
    h.drum((0.74 * half, ey - 0.035, at(0.36)), (0, 1, 0), 0.024, 0.02, (0.02, 0.06, 0.24))
    h.drum((-0.74 * half, ey - 0.09, at(0.86)), (0, 1, 0), 0.062, 0.12, (0.50, 0.49, 0.42))
    h.drum((-0.74 * half, ey - 0.018, at(0.86)), (0, 1, 0), 0.030, 0.025, (0.02, 0.02, 0.02))
    h.drum((ex + 0.36 * half, bumper + 0.13, at(0.34)), (1, 0, 0), 0.062, 0.13, (0.33, 0.33, 0.32), 0.85)
    # Hoses and the loom.
    y0, y1 = bumper + 0.05, ey - 0.03
    for a, b, radius, colour in (((-0.55, 0.20), (0.05, 0.42), 0.019, rubber), ((0.62, 0.21), (0.30, 0.50), 0.019, rubber), ((-0.70, 0.86), (-0.10, 0.62), 0.013, rubber), ((0.68, 0.80), (0.10, 0.70), 0.010, (0.20, 0.012, 0.010)),
                                 ((-0.30, 0.95), (0.35, 0.60), 0.012, rubber), ((0.50, 0.95), (-0.40, 0.70), 0.010, rubber), ((-0.80, 0.15), (0.80, 0.15), 0.011, rubber), ((-0.85, 0.40), (-0.60, 0.95), 0.009, (0.05, 0.05, 0.05))):
        p0, p1 = np.array([a[0] * half, rng.uniform(y0, y1), at(a[1])]), np.array([b[0] * half, rng.uniform(y0, y1), at(b[1])])
        m1, m2 = p0 + (p1 - p0) * 0.33 + rng.normal(0, 0.05, 3), p0 + (p1 - p0) * 0.66 + rng.normal(0, 0.05, 3)
        m1[1], m2[1] = min(m1[1] + 0.05, y1), min(m2[1] + 0.05, y1)
        h.tube([p0, m1, m2, p1], radius, colour, sides=8)
    for k in range(9):
        p = np.stack([rng.uniform(-0.85, 0.85, 5) * half, rng.uniform(y0, y1 + 0.01, 5), at(np.sort(rng.uniform(0.12, 0.95, 5)))], 1)
        h.tube(p, rng.uniform(0.003, 0.006), [(0.02, 0.02, 0.02), (0.25, 0.16, 0.01), (0.02, 0.05, 0.20), (0.24, 0.02, 0.015)][k % 4], sides=5)
    return {"position": np.concatenate(h.position), "normal": np.concatenate(h.normal), "colour": np.concatenate(h.colour), "index": np.concatenate(h.index)}


if __name__ == "__main__":
    made = innards(0.62, -0.38, -1.48, -0.62, lambda z: 0.10 + 0.12 * (z + 1.48) / 0.86)
    print(len(made["position"]), "vertices", len(made["index"]), "triangles", made["position"].min(0).round(2), made["position"].max(0).round(2))
