"""Ground that people, cattle and wheels keep bare: round the station and the sheds, before barn doors, under the tank's hose, at the gates. scatter.py calls thin() on its finished tables; rural_ground.py lays the soiled
pieces on the same places.

python rural_trodden.py <Import folder> thins the tables that are there already. What goes and what stays hangs on the plant's place alone, never on a series of random numbers: a second run takes away nothing more."""
import json
import math
import os
import sys

import numpy as np

import rural_parked

# What stays whatever walks there: trees and what lies under them, the stones, and the weeds that stand close along the walls (rural_walls.py).
STAYS = ("tree_", "wood_", "rock", "stump", "sage_afar", "limb", "litter", "soil", "floor", "barley")
# Low things may stand further in than the meadow's tall grass, which hides the foot of a wall from an eye a metre over the road.
LOW = ("verge_clump", "seedling", "tuft", "weeds", "thatch", "grass_mown", "fringe", "mat")

# Round a building, by its file's first letters: metres trodden before each side of its rectangle (buildings_places.json: x0, z0, x1, z1 in its own frame: left, back, right, front) and how bare that ground
# is. The station turns its back to the pumps, and the first barn has its drive at the back.
ROUND = {"barn_a": ((4.0, 8.0, 4.0, 9.0), 1.0), "barn": ((4.0, 3.5, 4.0, 9.0), 1.0), "house": ((2.2, 2.5, 2.2, 5.0), 0.8), "station": ((7.0, 0.1, 6.0, 9.0), 1.0), "hut": ((2.5, 1.5, 2.5, 5.0), 0.9),
         "machine_shed": ((3.0, 2.0, 3.0, 11.0), 1.0), "windmill": ((3.5, 3.5, 3.5, 3.5), 0.9), "grain_bin": ((2.5, 2.5, 2.5, 5.5), 1.0), "propane_tank": ((1.6, 1.4, 1.6, 2.6), 0.95), "log_cabin": ((1.6, 1.4, 1.6, 4.0), 0.85),
         "woodpile": ((1.4, 1.0, 1.4, 2.6), 0.9)}
# Single places: x east, z south, metres; the radius; how bare. And ways that feet or wheels have worn: the points, half the width, how bare.
SPOTS = [(596.2, 184.0, 3.4, 0.95), (-528.7, 534.4, 3.2, 0.9), (82.2, 16.5, 3.0, 0.8), (-85.7, 395.5, 3.2, 0.8), (169.9, 294.1, 3.4, 0.95), (157.8, 225.1, 3.0, 0.9), (276.5, 102.2, 3.6, 1.0), (-301.3, 514.9, 3.0, 0.85),     # the gates (place.py)
         (-646.35, -67.9, 4.2, 1.0),                                                                              # the cattle guard
         (-131.6, 331.4, 2.1, 0.95), (-246.5, -386.0, 2.0, 0.95),                                                 # salt for the cattle (rural_left.py)
         (67.4, 442.0, 2.8, 0.75), (341.2, 105.0, 2.2, 0.7), (339.9, 98.3, 1.6, 0.7), (238.6, 298.8, 2.6, 0.5),   # chairs, drums, pallets, the road crew's cones
         (-490.6, 473.5, 2.3, 0.85), (-494.8, 470.4, 1.4, 0.7), (-129.9, 333.0, 1.1, 0.75), (268.4, 191.2, 1.6, 0.85),      # the culvert's mouth, the pipe left over, a sack, the new posts
         (112.95, 436.0, 0.9, 0.7), (268.0, 82.2, 0.9, 0.6), (462.8, -18.6, 0.9, 0.6)]                             # poles
SPOTS += [(car["x"], car["z"], 4.4 if car["car"] in ("truck", "bus") else 2.5, 0.62) for car in rural_parked.CARS]
WAYS = [(((276.5, 102.2), (273.6, 106.0), (272.2, 125.0), (271.6, 150.0), (270.0, 170.0), (268.4, 184.0)), 1.3, 0.44), (((126.4, 446.0), (123.4, 441.0), (122.7, 438.6)), 0.7, 0.85), (((97.5, 467.5), (93.0, 456.0), (84.0, 441.0), (78.0, 438.0)), 1.3, 0.42),
        (((271.36, 76.0), (271.04, 85.2)), 0.6, 0.5),                                                               # along the pole that lies there (rural_left.py)
        (((172.0, 502.5), (166.5, 499.5), (163.0, 492.0)), 1.2, 0.7), (((319.0, 86.0), (323.5, 90.0), (327.3, 92.6)), 1.2, 0.8), (((236.5, 301.0), (240.5, 293.0), (246.5, 286.0)), 1.6, 0.5)]


def noise(x, z, size, seed):
    """Smooth value noise of the place itself, 0..1."""
    x, z = np.asarray(x, float) / size, np.asarray(z, float) / size
    i, j = np.floor(x), np.floor(z)
    u, v = x - i, z - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    at = lambda a, b: single(a, b, seed)
    return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v


def single(x, z, seed):
    """One number 0..1 for a place, the same whenever it is asked."""
    q = np.sin(np.asarray(x, float) * 12.9898 + np.asarray(z, float) * 78.233 + seed * 37.719) * 43758.5453
    return q - np.floor(q)


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def buildings(source):
    path = os.path.join(source, "World", "Buildings", "buildings_places.json")
    return json.load(open(path))["places"] if os.path.exists(path) else []


def share(x, z, places):
    """How trodden the ground is at points (x east, z south): 0 meadow, 1 bare."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    out = np.zeros(x.shape)
    ragged = 0.6 * (noise(x, z, 3.1, 1) - 0.5) + 0.4 * (noise(x, z, 0.9, 2) - 0.5)            # the rim goes in and out by about a third of its reach

    def lay(near, away, reach, bare):
        t = bare * smooth(1.0, 0.25, away / np.maximum(reach, 0.05) + 0.9 * ragged[near])
        out[near] = np.maximum(out[near], t)
    for piece in places:
        rule = next((v for k, v in ROUND.items() if piece["file"].startswith(k)), None)
        if rule is None:
            continue
        near = np.flatnonzero(np.hypot(x - piece["x"], z - piece["z_south"]) < 34.0)
        if not len(near):
            continue
        a = math.radians(piece["yaw_degrees"])
        dx, dz = x[near] - piece["x"], z[near] - piece["z_south"]
        u, w = dx * math.cos(a) + dz * math.sin(a), -dx * math.sin(a) + dz * math.cos(a)
        (left, back, right, front), bare = rule
        x0, z0, x1, z1 = piece["clear"][0]
        # Metres beyond the wall over the metres this side is trodden: the larger of the two at a corner, a little rounded.
        e = np.stack([(x0 - u) / max(left, 0.05), (u - x1) / max(right, 0.05)]).max(0)
        f = np.stack([(z0 - w) / max(back, 0.05), (w - z1) / max(front, 0.05)]).max(0)
        lay(near, np.hypot(np.clip(e, 0, None), np.clip(f, 0, None)), 1.0, bare)
    for px, pz, r, bare in SPOTS:
        near = np.flatnonzero(np.hypot(x - px, z - pz) < 2.0 * r)
        lay(near, np.hypot(x[near] - px, z[near] - pz), r, bare)
    for points, half, bare in WAYS:
        q = np.asarray(points, float)
        lo, hi = q.min(0) - 3 * half, q.max(0) + 3 * half
        near = np.flatnonzero((x > lo[0]) & (x < hi[0]) & (z > lo[1]) & (z < hi[1]))
        away = np.full(len(near), 1e9)
        for a, b in zip(q, q[1:]):
            d = b - a
            t = np.clip(((x[near] - a[0]) * d[0] + (z[near] - a[1]) * d[1]) / max(d @ d, 1e-9), 0.0, 1.0)
            away = np.minimum(away, np.hypot(x[near] - a[0] - t * d[0], z[near] - a[1] - t * d[1]))
        lay(near, away, 1.6 * half, bare)
    return out


def by_a_wall(x, z, places):
    """Which points stand within a step of a building's wall, where neither hoof nor mower comes (the rectangles lie 0.45 m outside the walls; a second one is a slab)."""
    found = np.zeros(len(x), bool)
    for piece in places:
        a = math.radians(piece["yaw_degrees"])
        dx, dz = x - piece["x"], z - piece["z_south"]
        u, w = dx * math.cos(a) + dz * math.sin(a), -dx * math.sin(a) + dz * math.cos(a)
        for x0, z0, x1, z1 in piece["clear"]:
            found |= np.hypot(np.maximum(np.maximum(x0 - u, u - x1), 0.0), np.maximum(np.maximum(z0 - w, w - z1), 0.0)) < 0.35
    return found


def thin(lists, places):
    """The scatter's tables without what does not grow where the ground is trodden; the grass at the rim is short. lists: name -> rows (x, height, z south, yaw, scale, ...)."""
    gone = 0
    for name, rows in lists.items():
        if name.startswith(STAYS) or not len(rows):
            continue
        t = share(rows[:, 0], rows[:, 2], places)
        chance = single(np.round(rows[:, 0], 2), np.round(rows[:, 2], 2), 3)
        low = name.startswith(LOW)
        keep = t < (0.45 + 0.50 * chance if low else 0.12 + 0.45 * chance)
        if name == "weeds":
            keep |= by_a_wall(rows[:, 0], rows[:, 2], places)
        rows = rows[keep]
        if not low:
            # Set, not multiplied, so that a second run changes nothing: the taller the grass, the more of it goes.
            top = 1.3 - 1.9 * np.minimum(t[keep], 0.5)
            rows[:, 4] = np.minimum(rows[:, 4], np.where(t[keep] > 0.02, top, np.inf))
        gone += int((~keep).sum())
        lists[name] = rows
    print(f"trodden: {gone} plants fewer")
    return lists


if __name__ == "__main__":
    folder = os.path.join(sys.argv[1], "World", "Scatter")
    names = json.load(open(os.path.join(folder, "scatter.json")))["counts"]
    tables = {n: np.fromfile(os.path.join(folder, n + ".f32"), np.float32).reshape(-1, 9) for n in names}
    before = {n: len(v) for n, v in tables.items()}
    for n, rows in thin(tables, buildings(sys.argv[1])).items():
        if len(rows) != before[n]:
            print(f"  {n}: {before[n]} -> {len(rows)}")
        rows.tofile(os.path.join(folder, n + ".f32"))
