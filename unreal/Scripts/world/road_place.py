"""Where the shoulder's single stones lie: on the asphalt's rim, on the strip, on the banks, and rocks on the outer verge. (The gravel itself is the strip's own relief since 0.98, road_shaders.py Gravel;
until then patches of modelled stones lay on its flat print.)
Usage: python road_place.py
Reads Import/track.glb, Import/World/Data (world.json, frames.f32), Plan/plan.npz, Terrain/heights.npz, Road/shaped.npz and level.npz (road_edge.py) and the road's maps (road_relief.py); writes into
Import/World/Road:
  place_<mesh>.f32     rows of 9 floats as scatter.py's: x east, height, z south, yaw (degrees), scale, normal x, normal z, tint 0..1, variant 0..1; metres
  placements.json      for every mesh its .glb, its table, how far it is drawn (metres) and whether it throws the sun's shadow
Nothing lies on bridges, ramps and the loop, nor on another road's asphalt where two part. What stands higher than a hand keeps eight metres from the asphalt:
the simulation knows nothing of these stones, and a car must not drive through a rock."""
import json
import os

from road_lib import *
from road_fork import Track
from road_edge import hollow
from road_relief import Relief

WORLD = os.path.dirname(OUT)
EARTH = {"Straight", "Curve", "Hill", "Dip", "BankedCurve", "Spline"}
STRIP, DROP = 2.6, 0.07
PATHS = ("Common", "Speed", "Stunt", "Final")


def laid(paths, sides, s, d):
    """The height of the strip's mesh at metres along a path and out from the asphalt, from road_edge.py's level stretches; nan where there is none."""
    level = np.load(os.path.join(OUT, "level.npz"))
    columns, begins = int(level["columns"]), np.concatenate([[0], level["ends"][:-1]])
    out = np.full(len(s), np.nan)
    for name, side, a, b in zip(level["names"], level["sides"], begins, level["ends"]):
        place, height = level["place"][a:b].reshape(-1, columns, 2).astype(np.float64), level["height"][a:b].reshape(-1, columns).astype(np.float64)
        along = place[:, 0, 1]
        for i in np.flatnonzero((paths == PATHS.index(str(name))) & (sides == side) & (s >= along[0]) & (s <= along[-1])):
            k = min(np.searchsorted(along, s[i], side="right") - 1, len(along) - 2)
            t = (s[i] - along[k]) / (along[k + 1] - along[k])
            if d[i] <= min(place[k, -1, 0], place[k + 1, -1, 0]):
                out[i] = np.interp(d[i], place[k, :, 0], height[k]) * (1.0 - t) + np.interp(d[i], place[k + 1, :, 0], height[k + 1]) * t
    return out


def main():
    world = json.load(open(os.path.join(WORLD, "Data", "world.json")))
    kinds = world["frames"]["kind"]
    frames = np.fromfile(os.path.join(WORLD, "Data", "frames.f32"), np.float32).reshape(-1, 17).astype(np.float64)
    frames[:, [3, 6, 9, 12]] *= -1.0                                                      # z north to z south
    road = np.load(os.path.join(WORLD, "Plan", "plan.npz"))["road"]                          # metres outside the nearest asphalt's edge
    drawn = np.load(os.path.join(WORLD, "Terrain", "heights.npz"))["drawn"]
    half = (drawn.shape[0] - 1) // 2
    from scipy import ndimage as ndi

    def look(layer, x, z):
        return ndi.map_coordinates(layer, [z + half, x + half], order=1, mode="nearest")

    rng = np.random.default_rng(1989)
    earth = np.isin(frames[:, 16].astype(int), [kinds.index(k) for k in EARTH])
    frames = frames[earth]
    metres_of_road = len(frames)
    # how stony each stretch is, side by side: runs of a few metres
    stony = [np.clip(1.0 + 0.55 * noise1(rng, metres_of_road, 9.0, 3), 0.25, 2.2) for _ in (0, 1)]
    tables = {}

    def spots(per_metre, distance, side_factor=True, share=None, dice=rng):
        """Points along both sides: frame, metres on, side, metres out from the asphalt's edge. share: a factor for every metre of the left side and of the right one."""
        got = []
        for k, side in enumerate((-1.0, 1.0)):
            rate = per_metre * (stony[k] if side_factor else 1.0) * (1.0 if share is None else share[k])
            count = dice.poisson(rate, metres_of_road)
            i = np.repeat(np.arange(metres_of_road), count)
            got.append((i, dice.random(len(i)), np.full(len(i), side), distance(len(i))))
        return [np.concatenate(a) for a in zip(*got)]

    def put(meshes, where, scale, sink=0.0, on_strip=True, clear=0.03, dice=rng):
        i, on, side, d = where
        f = frames[i]
        p, t, n, r = f[:, 1:4], f[:, 4:7], f[:, 7:10], f[:, 10:13]
        at = p + t * on[:, None] + r * (side * (f[:, 14] + d))[:, None]
        x, z = at[:, 0], at[:, 2]
        inside = (np.abs(x) < half - 2) & (np.abs(z) < half - 2)
        y = at[:, 1] - n[:, 1] * DROP * np.clip(d, 0, STRIP) / STRIP
        normal = n - r * (side * np.where(d > 0, -DROP / STRIP, 0.0))[:, None]
        soil = look(drawn, x, z)
        if not on_strip:
            gz, gx = (look(g, x, z) for g in np.gradient(drawn))
            y, normal = np.where(d < STRIP, np.maximum(y, soil), soil), np.stack([-gx, np.ones_like(gx), -gz], 1)
        # Not on the other road where two part. The plan measures on the level: beside a banked road the edge lies nearer to the middle there than the road is wide.
        own_way = (f[:, 14] + d) * np.hypot(r[:, 0], r[:, 2]) - f[:, 14]
        free = look(road, x, z) > np.where(d < 0, own_way - 0.25, np.minimum(clear, own_way - 0.02) if clear < 1.0 else clear)
        keep = inside & free
        size = np.broadcast_to(scale, x.shape)
        # The last four columns do not go to the engine: path, metres along it, out from the asphalt, side.
        rows = np.stack([x, y - np.broadcast_to(sink, x.shape), z, dice.uniform(0, 360, len(x)), size, normal[:, 0] / normal[:, 1], normal[:, 2] / normal[:, 1], dice.random(len(x)), dice.random(len(x)),
                         f[:, 0], f[:, 13] + on, d, side], 1)[keep]
        add(meshes, rows)

    def add(meshes, rows):
        pick = np.minimum((rows[:, 8] * len(meshes)).astype(int), len(meshes) - 1)
        for k, name in enumerate(meshes):
            tables[name] = np.concatenate([tables[name], rows[pick == k]]) if name in tables else rows[pick == k]

    # Sizes run without a gap from grit to a small fist, many small and few large ones: smaller ones than these are the strip's relief.
    small, middling, big = ([f"stone_{a}_{size}" for a in "abcdef"] for size in "sml")
    grown = lambda n, low, high, power=2.4: low * (1.0 - rng.random(n) * (1.0 - (low / high) ** (power - 1.0))) ** (-1.0 / (power - 1.0))
    # flung onto the asphalt's rim
    where = spots(3.0, lambda n: -np.minimum(rng.exponential(0.13, n) + 0.02, 0.9))
    put(small, where, grown(len(where[0]), 0.45, 1.7))
    where = spots(0.25, lambda n: -np.minimum(rng.exponential(0.10, n) + 0.05, 0.5))
    put(middling, where, grown(len(where[0]), 0.55, 1.2))
    # against the broken edge, thickest right beside it, and all over the strip
    where = spots(1.8, lambda n: np.minimum(rng.exponential(0.24, n) - 0.03, 0.9))
    put(middling, where, grown(len(where[0]), 0.60, 1.9))
    where = spots(1.1, lambda n: rng.uniform(0.3, 3.2, n))
    put(middling, where, grown(len(where[0]), 0.90, 2.0))
    where = spots(0.40, lambda n: rng.uniform(0.1, 3.3, n))
    put(big, where, grown(len(where[0]), 0.80, 1.7))
    # rocks: fist-sized ones (a wheel rolls over them) from the strip's end on, big ones only out of the car's way
    where = spots(0.05, lambda n: rng.gamma(2.0, 0.9, n) + 2.6)
    where = [a[where[3] < 8.0] for a in where]
    put([f"rock_{k}" for k in (1, 2, 4, 5)], where, 0.105 / np.array((0.12, 0.20, 0.16, 0.24)).mean() * rng.uniform(0.55, 1.05, len(where[0])), on_strip=False)
    where = spots(0.05, lambda n: rng.uniform(8.3, 15.0, n))
    put([f"rock_{k}" for k in range(1, 7)], where, rng.uniform(0.7, 1.25, len(where[0])), on_strip=False, clear=8.0)

    # The banked bend's slopes stand before the driver like a cut bank: gravel in their rills, stones that have come to rest on them, more of them at the foot, which on the bend's outer side is
    # the asphalt's edge. No rock here is larger than a fist, for a wheel can reach all of it and the simulation knows none of them. All of this has numbers of its own.
    own = np.random.default_rng(2695)
    lean = np.hypot(frames[:, 7], frames[:, 9]) / frames[:, 8]
    steep = smoothstep(0.12, 0.40, lean)
    # The side whose outward way (r times the side) goes down with the normal's lean is the bend's inner one.
    down = np.sign((frames[:, 7] * frames[:, 10] + frames[:, 9] * frames[:, 12]))
    inner, outer = ([steep * (down * side == way) for side in (-1.0, 1.0)] for way in (1.0, -1.0))
    both, rocks = [steep, steep], [f"rock_{k}" for k in (1, 2, 4, 5)]

    def slope(meshes, per_metre, share, distance, low, high, sink=0.0):
        where = spots(per_metre, distance, share=share, dice=own)
        put(meshes, where, own.uniform(low, high, len(where[0])), sink, on_strip=False, dice=own)
    slope(big, 4.5, both, lambda n: own.uniform(0.4, 3.9, n), 0.7, 2.3, 0.003)
    slope(big, 2.4, inner, lambda n: np.clip(own.normal(3.1, 0.4, n), 2.0, 4.4), 0.9, 2.1, 0.004)
    slope(big, 2.0, outer, lambda n: 0.10 + np.minimum(own.exponential(0.20, n), 0.8), 0.6, 1.3, 0.002)
    slope(rocks, 0.26, both, lambda n: own.uniform(1.0, 3.6, n), 0.30, 0.55, 0.010)
    slope(rocks, 0.45, inner, lambda n: np.clip(own.normal(3.2, 0.45, n), 2.2, 4.6), 0.34, 0.61, 0.012)
    slope(rocks, 0.12, outer, lambda n: own.uniform(0.30, 0.9, n), 0.28, 0.46, 0.006)

    # Where the strips end in fans (beside the loop's ramps, before the drawbridge) gravel lies on them, and single stones have rolled on ahead.
    shaped = np.load(os.path.join(OUT, "shaped.npz"))
    points, normals, place = (shaped[k].astype(np.float64) for k in ("points", "normals", "place"))
    fan = shaped["kind"] == list(shaped["kinds"]).index("fan")
    for part in np.unique(shaped["part"][fan]):
        mine = np.flatnonzero(shaped["part"] == part)
        columns = np.flatnonzero(np.abs(place[mine, 1] - place[mine[0], 1]) > 1e-3)[0]             # the fan is a grid: a row across the strip, then the next one further on
        start = points[mine[1]]                                                                  # at the asphalt's edge
        ahead, aside = ((points[mine[k]] - points[mine[0]]) * (1, 0, 1) for k in (columns, columns - 1))
        ahead, aside = ahead / np.linalg.norm(ahead), aside / np.linalg.norm(aside)
        for meshes, count, reach, low, high in ((big, 34, 3.4, 0.6, 1.5), (small[:3] + middling, 60, 2.6, 0.7, 1.4), (rocks, 3, 3.0, 0.35, 0.6)):
            far, wide = reach * own.random(count) ** 1.6 + 0.1, own.uniform(0.45, STRIP + 0.3, count)
            q = start + ahead * far[:, None] + aside * wide[:, None]
            soil = look(drawn, q[:, 0], q[:, 2])
            add(meshes, np.stack([q[:, 0], soil, q[:, 2], own.uniform(0, 360, count), own.uniform(low, high, count), 0.0 * far, 0.0 * far, own.random(count), own.random(count), 0.0 * far - 1.0, 0.0 * far, 0.0 * far, 0.0 * far], 1))

    # Everything within reach of the strip lies on its relief: on the mesh of road_edge.py, its rills and fans too, raised by what the engine raises it at that very spot, and a tenth of its size deep in it.
    from scipy.spatial import cKDTree
    firm = np.flatnonzero((place[:, 0] * STRIP > 0.06) & (points[:, 1] > look(drawn, points[:, 0], points[:, 2]) - 0.02))
    points, normals = points[firm], normals[firm]
    tree, relief = cKDTree(points[:, [0, 2]]), Relief()
    size_of = {"s": 0.012, "m": 0.026, "l": 0.045}
    seated = 0
    for name, rows in tables.items():
        path, along, d, side = rows[:, 9].astype(int), rows[:, 10], rows[:, 11], rows[:, 12]
        mesh = np.where(d <= 0.0, rows[:, 1], np.where(path >= 0, laid(path, side, along, d) + hollow(d), np.nan))      # the engine raises the strip from the wheels' height, not from its mesh
        lean = rows[:, 5:7].copy()
        gap, nearest = tree.query(rows[:, [0, 2]], distance_upper_bound=0.13)
        for i in np.flatnonzero(np.isfinite(gap)):
            at, up = points[nearest[i]], normals[nearest[i]]
            mesh[i], lean[i] = at[1] - ((rows[i, 0] - at[0]) * up[0] + (rows[i, 2] - at[2]) * up[2]) / up[1] + hollow(d[i]), (up[0] / up[1], up[2] / up[1])
        on = np.flatnonzero(np.isfinite(mesh) & (path >= 0) & (d > -1.0) & (d < 3.6))
        if len(on):
            size = size_of.get(name[-1], 0.16) * rows[on, 4]
            raised = []
            for a in np.arange(5) * 2 * math.pi / 5:                                     # five places under it
                out, on_ = d[on] + 0.25 * size * math.cos(a), along[on] + 0.25 * size * math.sin(a)
                where = path[on], on_, out, side[on], rows[on, 0], rows[on, 2]
                raised.append(np.where(out < 0.0, np.maximum(relief.gravel(*where), relief.rim(path[on], on_, side[on] * (5.5 + out))), relief.gravel(*where)))
            rows[on, 1] = mesh[on] + 0.001 * np.mean(raised, 0) - 0.10 * size
            rows[on, 5:7] = lean[on]
            seated += len(on)
    print(f"  {seated} set on the shoulder's relief")

    how = {"stone_s": (22, False), "stone_m": (40, True), "stone_l": (60, True), "rock": (220, True)}
    entries, triangles = {}, 0
    # Between two branches the gravel lies where road_fork.py puts it.
    junctions = Track(os.path.join(os.path.dirname(WORLD), "track.glb"), os.path.join(WORLD, "Terrain", "heights.npz")).junctions
    for name, rows in sorted(tables.items()):
        for j in junctions:
            y = j.seat(rows[:, [0, 2]])
            rows[:, 1] = np.where(np.isfinite(y), y - 0.003, rows[:, 1])
            rows = rows[y != -np.inf]
        rows[:, :9].astype(np.float32).tofile(os.path.join(OUT, f"place_{name}.f32"))
        cull, shadow = how[name.split("_")[0] if not name.startswith("stone") else "stone_" + name[-1]]
        entries[name] = {"file": f"{name}.glb", "rows": f"place_{name}.f32", "count": len(rows), "cull": cull, "shadow": shadow}
    json.dump({"rows": "x east, height, z south, yaw, scale, normal x, normal z, tint, variant (metres, degrees)", "meshes": entries}, open(os.path.join(OUT, "placements.json"), "w"), indent=1)
    print(f"  {metres_of_road} m of road on earth; " + ", ".join(f"{sum(len(r) for n, r in tables.items() if n.startswith(k))} {k}" for k in ("stone", "rock")))


if __name__ == "__main__":
    main()
