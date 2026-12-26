"""Weeds along the farms' walls and the gas station's concrete, where no mower and no hoof comes: scatter.py adds them to its table of weeds once it has cleared the buildings' ground.

python rural_walls.py <Import folder> adds them to a table that is there already (for a trial without scatter.py)."""
import json
import math
import os
import sys

import numpy as np

INSET = 0.45                                                   # how far a wall stands inside the rectangle buildings_places.py keeps clear
BARE = ("pump", "propane", "windmill", "woodpile", "grain_bin")   # no walls, or round ones


def rows(places):
    """The table in the scatter's form, its heights still to be filled in. Its random numbers are its own."""
    rng = np.random.default_rng(9703)
    found = []
    for piece in places:
        name = piece["file"]
        if name.startswith(BARE):
            continue
        turn = math.radians(piece["yaw_degrees"])
        east, south = np.array([math.cos(turn), math.sin(turn)]), np.array([-math.sin(turn), math.cos(turn)])
        for number, (x0, z0, x1, z1) in enumerate(piece["clear"]):
            inset = 0.0 if number else INSET                   # the second rectangle is a slab: weeds stand round its edge
            x0, z0, x1, z1 = x0 + inset, z0 + inset, x1 - inset, z1 - inset
            sides = ((np.array([x0, z0]), np.array([x1, z0]), np.array([0.0, -1.0])), (np.array([x0, z1]), np.array([x1, z1]), np.array([0.0, 1.0])),
                     (np.array([x0, z0]), np.array([x0, z1]), np.array([-1.0, 0.0])), (np.array([x1, z0]), np.array([x1, z1]), np.array([1.0, 0.0])))
            for side, (a, b, out) in enumerate(sides):
                if name.startswith("station") and (number == 0 and side == 0 or number == 1 and side == 1):
                    continue                                   # between the shop's front and its slab
                length = float(np.linalg.norm(b - a))
                share, phase, wave = rng.uniform(0.35, 0.95), rng.uniform(0, 2 * math.pi), rng.uniform(0.9, 1.7)
                # People go in and out by the middle of the side that looks to the yard.
                way = 1.0 if name.startswith(("house", "log_cabin")) else 2.0 if name.startswith("barn") else 0.0
                at = rng.uniform(0.0, 0.6)
                while at < length:
                    thick = share * (0.30 + 0.70 * (0.5 + 0.5 * math.sin(at * wave + phase)))
                    if rng.random() < thick and not (side == 1 and abs(at - length / 2) < way):
                        off = 0.06 + abs(rng.normal(0.10, 0.15))
                        p = a + (b - a) * at / length + out * off
                        x, z = np.array([piece["x"], piece["z_south"]]) + east * p[0] + south * p[1]
                        found.append((x, 0.0, z, rng.uniform(0, 360), rng.uniform(0.65, 1.30) * (0.75 if number else 1.0), 0.0, 0.0, rng.random(), rng.random()))
                    at += rng.uniform(0.20, 0.62)
    return np.array(found, np.float32).reshape(-1, 9)


if __name__ == "__main__":
    home = os.path.join(sys.argv[1], "World")
    ground = np.load(os.path.join(home, "Terrain", "heights.npz"))["drawn"]
    half = (ground.shape[0] - 1) // 2
    more = rows(json.load(open(os.path.join(home, "Buildings", "buildings_places.json")))["places"])
    i, j = more[:, 0] + half, more[:, 2] + half
    a, b = i.astype(int), j.astype(int)
    u, v = i - a, j - b
    more[:, 1] = (ground[b, a] * (1 - u) + ground[b, a + 1] * u) * (1 - v) + (ground[b + 1, a] * (1 - u) + ground[b + 1, a + 1] * u) * v
    table = os.path.join(home, "Scatter", "weeds.f32")
    there = np.fromfile(table, np.float32).reshape(-1, 9)
    known = {tuple(r) for r in np.round(there[:, [0, 2]], 3).tolist()}
    new = np.array([r for r in more if tuple(np.round(r[[0, 2]], 3).tolist()) not in known], np.float32).reshape(-1, 9)
    np.concatenate([there, new]).tofile(table)
    print(f"weeds: {len(there)} and {len(new)} of {len(more)} along the walls")
