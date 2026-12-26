"""What a road through ranch land has beside its second half: a few signs of the highway department's (steel_signs.py, SM_Way_*) and a ranch's name over its drive. place.py calls lay(); the tables, World/Scatter/way_*.f32,
ranch_board.f32 and ranch_post.f32, have the scatter's form."""
import json
import math
import os

import numpy as np

# The way round, metres along it, the sign, metres from the road's middle to its post.
SIGNS = (("Speed", 1371.0, "mile", 7.4), ("Speed", 1655.0, "cattle_a", 8.6), ("Speed", 2035.0, "limit65", 8.5),
         ("Stunt", 1120.0, "cattle_b", 8.6), ("Stunt", 1745.0, "limit65", 8.5), ("Stunt", 1992.0, "winding", 8.6))
# A drive (its place in drives.json), metres from the road's middle to the beam over it, the board.
BOARDS = ((4, 15.5, 0), (1, 21.0, 1))
SPAN = 2.9                                  # from the drive's middle to either post (rural_small.py, ranch_board)


def lay(source, out, height):
    world = json.load(open(os.path.join(source, "World", "Data", "world.json")))
    columns = world["frames"]["columns"]
    frames = np.fromfile(os.path.join(source, "World", "Data", "frames.f32"), np.float32).reshape(-1, len(columns))
    names = [p["name"] for p in world["paths"]]
    rng = np.random.default_rng(9704)
    tables = {}
    for route, along, sign, off in SIGNS:
        at = frames[frames[:, 0] == names.index(route)]
        at = dict(zip(columns, at[np.argmin(np.abs(at[:, columns.index("distance")] - along))]))
        ahead = np.array([at["tx"], -at["tz"]]) / math.hypot(at["tx"], at["tz"])
        x, z = at["x"] - ahead[1] * off, -at["z"] + ahead[0] * off                      # to the right of the traffic
        # Its face looks back along the road, turned a little away so that it does not mirror the headlamps.
        yaw = math.degrees(math.atan2(ahead[1], ahead[0])) + 90.0 + rng.uniform(1.5, 5.0)
        tables.setdefault(f"way_{sign}", []).append((x, height(x, z), z, yaw, 1.0, 0.0, 0.0, 0.5, 0.5))
    drives = json.load(open(os.path.join(source, "World", "Plan", "drives.json")))["drives"]
    boards, posts = [], []
    for number, away, board in BOARDS:
        drive = drives[number]
        road, path = np.array(drive["road"][:2]), np.array(drive["path"], float)
        far = np.linalg.norm(path - road, axis=1)
        k = int(np.argmin(np.abs(far - away)))
        a, b = path[max(k - 2, 0)], path[min(k + 2, len(path) - 1)]
        way = (b - a) / np.linalg.norm(b - a)                                             # along the drive, towards the road
        way = way if way @ (road - path[k]) > 0 else -way
        yaw = math.degrees(math.atan2(-way[0], way[1]))                                  # the board's +z looks to the road
        x, z = path[k]
        side = np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw))])
        # The beam lies level on both posts, so one height serves all three: the lowest ground under them, or the stones round the lower post's foot hang in the air.
        feet = [path[k] + side * s for s in (-SPAN, SPAN)]
        low = min(height(*q) for q in (path[k], *feet))
        boards.append((x, low, z, yaw, 1.0, 0.0, 0.0, 0.5, (board + 0.5) / 2.0))
        for s, q in zip((-SPAN, SPAN), feet):
            posts.append((q[0], low, q[1], yaw + (0.0 if s < 0 else 180.0), 1.0, 0.0, 0.0, 0.5, 0.5))
    tables["ranch_board"], tables["ranch_post"] = boards, posts
    for name, rows in tables.items():
        np.array(rows, np.float32).reshape(-1, 9).tofile(os.path.join(out, f"{name}.f32"))
    return {k: len(v) for k, v in tables.items()}
