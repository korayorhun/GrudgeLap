"""Bare earth where the ground is trodden and the plan has no yard: before the machine sheds, at the gates, under the tanks (rural_trodden.py says where); and what has gathered against the buildings' walls.
python rural_ground.py <Import folder>

The critics' word was "set down": sheds, tanks and gates stood in the meadow as if lowered onto it (0.98). scatter.py keeps the plants off these places; what then showed was the meadow's own dark floor. Each piece
is a skin of soil on the ground as it is drawn (terrain.py), two fingers over it where feet and wheels keep it bare and under it round the rim, which the grass covers. Reads World/Terrain/heights.npz and
World/Buildings/buildings_places.json; writes World/Rural/small/ground_<place>.glb, their origins at x, z and height 0; place.py calls lay()."""
import json
import math
import os
import sys

import numpy as np

import rural_trodden

STEP = 0.26
# A place's name, its middle (x east, z south) and half its extent, metres.
PLACES = {"shed_a": (354.0, 101.0, 27.0), "shed_b": (474.0, -62.0, 27.0), "shed_c": (-705.7, 40.5, 19.0), "mill_c": (-683.1, 11.3, 8.0), "cabin_a": (-228.5, -376.0, 17.0), "cabin_b": (-367.3, 345.9, 11.0),
          "cabin_c": (-654.0, -227.0, 13.0), "bin_c": (-683.5, -230.2, 9.0), "mill_b": (-323.0, -442.3, 8.0), "tank": (122.7, 438.0, 5.5), "gate_1": (276.0, 102.4, 6.5), "gate_2": (169.9, 294.1, 5.5), "gate_3": (157.8, 225.1, 5.0),
          "gate_4": (596.2, 184.0, 5.5), "gate_5": (-528.7, 534.4, 5.5), "gate_6": (82.2, 16.5, 5.0), "gate_7": (-85.7, 395.5, 5.5), "gate_8": (-301.3, 514.9, 5.0), "guard": (-646.3, -67.9, 7.0)}
BARE = 0.34                     # as trodden as this the soil comes through
# What wind, rain and hooves have heaped against the walls, by a building's first letters: metres high at most on its left, back, right and front side (as rural_trodden.ROUND). None where a slab meets the wall.
HEAPED = {"barn": (0.15, 0.13, 0.15, 0.05), "house": (0.07, 0.08, 0.07, 0.05), "station": (0.11, 0.0, 0.12, 0.10), "hut": (0.10, 0.12, 0.10, 0.05), "machine_shed": (0.14, 0.15, 0.14, 0.0), "log_cabin": (0.13, 0.14, 0.13, 0.06)}


def feet(buildings):
    """The buildings with earth against their walls: name -> (its place, how high on each side)."""
    found = {}
    for piece in buildings:
        kind = next((k for k in HEAPED if piece["file"].startswith(k)), None)
        if kind:
            found[f"foot_{kind.split('_')[-1]}_{sum(n.startswith('foot_' + kind.split('_')[-1]) for n in found) + 1}"] = piece, HEAPED[kind]
    return found


def lay(source):
    """place.py: the tables' rows, name -> [(x, height, z south, yaw, scale, ...)]."""
    at = {name: (x, z) for name, (x, z, _) in PLACES.items()}
    at.update({name: (piece["x"], piece["z_south"]) for name, (piece, _) in feet(rural_trodden.buildings(source)).items()})
    return {"ground_" + name: [(x, 0.0, z, 0.0, 1.0, 0.0, 0.0, 0.5, 0.5)] for name, (x, z) in at.items()}


def heap(m, piece, sides, height, seed):
    """Earth against a building's walls: a hand high at most, a foot or two wide, nothing in places; its rim runs out under the ground."""
    from rural_lib import grid_faces, mix, noise, normals_of, smooth, stones
    x0, z0, x1, z1 = piece["clear"][0]
    x0, z0, x1, z1 = x0 + 0.45, z0 + 0.45, x1 - 0.45, z1 - 0.45                         # the walls themselves
    corners = np.array([(x0, z0), (x1, z0), (x1, z1), (x0, z1)])
    outward = np.array([(0.0, -1.0), (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0)])              # back, right, front, left
    high = np.array([sides[1], sides[2], sides[3], sides[0]])
    at, way, tall = [], [], []
    for i in range(4):
        a, b, n = corners[i], corners[(i + 1) % 4], outward[i]
        for s in np.linspace(0, 1, int(np.hypot(*(b - a)) / 0.12) + 1):
            at.append(a + (b - a) * s), way.append(n), tall.append(high[i])
        for s in np.linspace(0, 1, 9)[1:-1]:                                            # round the corner
            v = n * math.cos(s * math.pi / 2) + outward[(i + 1) % 4] * math.sin(s * math.pi / 2)
            at.append(b), way.append(v), tall.append(high[i] * (1 - s) + high[(i + 1) % 4] * s)
    at, way, tall = np.array(at + at[:1]), np.array(way + way[:1]), np.array(tall + tall[:1])
    c, s = math.cos(math.radians(piece["yaw_degrees"])), math.sin(math.radians(piece["yaw_degrees"]))
    turn = np.array([[c, s], [-s, c]])                                                      # from the building's own frame to x east, z south
    along = np.stack([at[:, 0] + piece["x"], 0 * at[:, 0], at[:, 1] + piece["z_south"]], 1)
    lumps = 0.5 + 0.75 * noise(along, (2.3, 1, 2.3), seed, 2) + 0.35 * noise(along, (0.5, 1, 0.5), seed + 1, 2)
    h = tall * np.clip(lumps, 0.0, 1.15) + 0.012 * (tall > 0)
    wide = 0.20 + 2.6 * h + 0.10 * noise(along, (0.8, 1, 0.8), seed + 2, 2)
    r = np.array([-0.10, 0.0, 0.14, 0.32, 0.52, 0.76, 1.0])
    R = r[None, :] * np.where(r[None, :] < 0, 1.0, wide[:, None])
    p = (at[:, None] + way[:, None] * R[..., None]) @ turn
    x, z = p[..., 0].ravel() + piece["x"], p[..., 1].ravel() + piece["z_south"]
    q = np.stack([x, 0 * x, z], 1)
    share = np.clip(np.tile(r, len(at)), 0, 1)
    rise = np.repeat(h, len(r)) * (1 - share) ** 1.5
    y = height(x, z) + rise - 0.05 * share ** 2 + 0.012 * noise(q, (0.23, 1, 0.23), seed + 3, 2) * (rise > 0.01) - np.where(np.repeat(tall, len(r)) > 0, 0.0, 0.15)
    v = np.stack([x - piece["x"], y, z - piece["z_south"]], 1)
    f = grid_faces(len(at), len(r))
    normal = normals_of(v, f)
    if normal[:, 1].sum() < 0:
        f, normal = f[:, ::-1], -normal
    normal[: len(r)] = normal[-len(r):] = (normal[: len(r)] + normal[-len(r):]) / np.maximum(np.linalg.norm(normal[: len(r)] + normal[-len(r):], axis=1, keepdims=True), 1e-6)
    dust, earth = np.array([0.72, 0.665, 0.575]), np.array([0.42, 0.365, 0.30])
    tone = mix(earth, dust, np.clip(0.25 + 0.65 * share + 0.35 * noise(q, (0.6, 1, 0.6), seed + 4, 3), 0, 1))
    m.add("W_Rural_Soil", v, f, normal, np.stack([x, z], 1) / 2.0, np.clip(tone, 0, 1), tag="soil")
    # Chips of the wall, gravel the eaves' drip has washed out.
    rng = np.random.default_rng(seed)
    n = int(2.6 * len(at) * 0.12)
    k = rng.integers(0, len(at), n)
    keep = tall[k] > 0
    k, n = k[keep], int(keep.sum())
    b = (at[k] + way[k] * (wide[k] * rng.uniform(0.15, 1.7, n))[:, None] + rng.normal(0, 0.05, (n, 2))) @ turn
    size = rng.uniform(0.018, 0.075, n)
    out = np.stack([b[:, 0], height(b[:, 0] + piece["x"], b[:, 1] + piece["z_south"]) + 0.012 + 0.35 * h[k] * rng.uniform(0, 1, n), b[:, 1]], 1)
    stones(m, out, size, rng, np.array([0.60, 0.565, 0.51]) * rng.uniform(0.6, 1.25, (n, 1)), points=14, soften=0.5, squash=(1, 0.6, 0.85), shapes=10)




def make(source):
    from rural_lib import ROOT, Mesh, mix, noise, normals_of, smooth, write_glb
    ground = np.load(os.path.join(source, "World", "Terrain", "heights.npz"))["drawn"]
    half = (ground.shape[0] - 1) // 2
    buildings = rural_trodden.buildings(source)

    def height(x, z):
        i, j = np.clip(x + half, 0, 2 * half - 1e-3), np.clip(z + half, 0, 2 * half - 1e-3)
        a, b = i.astype(int), j.astype(int)
        u, v = i - a, j - b
        return (ground[b, a] * (1 - u) + ground[b, a + 1] * u) * (1 - v) + (ground[b + 1, a] * (1 - u) + ground[b + 1, a + 1] * u) * v

    def inside(x, z):
        """Under a floor, where nobody sees it."""
        found = np.zeros(x.shape, bool)
        for piece in buildings:
            if not piece["file"].startswith(("machine_shed", "log_cabin", "grain_bin")):
                continue
            a = math.radians(piece["yaw_degrees"])
            dx, dz = x - piece["x"], z - piece["z_south"]
            u, w = dx * math.cos(a) + dz * math.sin(a), -dx * math.sin(a) + dz * math.cos(a)
            x0, z0, x1, z1 = piece["clear"][0]
            deep = 1.4 if not piece["file"].startswith("machine_shed") else 1e3             # a machine shed is open in front: its floor is earth
            found |= (u > x0 + deep) & (u < x1 - deep) & (w > z0 + deep) & (w < z1 - deep)
        return found
    total = 0
    for name, (cx, cz, r) in PLACES.items():
        n = int(2 * r / STEP) + 1
        g = np.linspace(-r, r, n)
        X, Z = np.meshgrid(g, g, indexing="ij")
        # The grid's points are shifted a little, so that no rim runs along its lines.
        q = np.stack([X.ravel(), 0 * X.ravel(), Z.ravel()], 1)
        x, z = cx + q[:, 0] + 0.09 * noise(q + (cx, 0, cz), (1.1, 1, 1.1), 31, 1), cz + q[:, 2] + 0.09 * noise(q + (cx, 0, cz), (1.1, 1, 1.1), 32, 1)
        t = rural_trodden.share(x, z, buildings)
        p = np.stack([x, 0 * x, z], 1)
        fine = noise(p, (1.9, 1, 1.9), 33, 3)
        t = t + 0.10 * fine
        up = smooth(BARE - 0.12, BARE + 0.20, t)
        # Worn hollow in the middle of the way, thrown up a little at its sides; ruts and hoof marks.
        y = height(x, z) - 0.055 + 0.080 * up + 0.010 * noise(p, (3.1, 1, 3.1), 34, 2) * up + 0.006 * noise(p, (9.0, 1, 9.0), 35, 2) * up
        i = np.arange(n * n).reshape(n, n)
        a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
        seen = (np.stack([t[a], t[b], t[c], t[d]]).max(0) > BARE - 0.10) & ~inside(x, z)[a]
        f = np.concatenate([np.stack([a, c, b], 1), np.stack([a, d, c], 1)])[np.r_[seen, seen]]
        if not len(f):
            print(f"  {name}: nothing")
            continue
        v = np.stack([x - cx, y, z - cz], 1)
        normal = normals_of(v, f)
        if normal[f[:, 0], 1].sum() < 0:
            f, normal = f[:, ::-1], -normal
        # Dust where it is walked on, the meadow's dark earth towards the rim; damp and dung before a shed's door.
        dust, earth = np.array([0.80, 0.715, 0.60]), np.array([0.46, 0.385, 0.30])
        tone = mix(earth, dust, smooth(BARE, 0.85, t + 0.25 * noise(p, (0.7, 1, 0.7), 36, 3)))
        tone = tone * (1 + 0.13 * noise(p, (2.7, 1, 2.7), 37, 3))[:, None] * (1 - 0.30 * smooth(0.25, 0.6, noise(p, (0.55, 1, 0.55), 38, 3)))[:, None]
        used = np.unique(f)
        back = np.full(n * n, -1)
        back[used] = np.arange(len(used))
        m = Mesh("ground_" + name)
        m.add("W_Rural_Soil", v[used], back[f], normal[used], np.stack([x[used], z[used]], 1) / 2.0, np.clip(tone[used], 0, 1), tag="soil")
        write_glb(os.path.join(ROOT, "small", f"ground_{name}.glb"), m)
        total += len(f)
    walls = feet(buildings)
    for k, (name, (piece, sides)) in enumerate(walls.items()):
        m = Mesh("ground_" + name)
        heap(m, piece, sides, height, 410 + 9 * k)
        write_glb(os.path.join(ROOT, "small", f"ground_{name}.glb"), m)
    print(f"{len(PLACES)} places, {total} triangles; earth against the walls of {len(walls)} buildings")


if __name__ == "__main__":
    make(sys.argv[1])
