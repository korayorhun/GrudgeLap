"""Where the shoulder's real stones lie: gravel patches along the strip, single stones on the asphalt's rim, rocks on the outer verge.
Usage: python road_place.py
Reads Import/track.glb, Import/World/Data (world.json, frames.f32), Plan/plan.npz, Terrain/heights.npz, Road/shaped.npz (road_edge.py) and Road/T_Road_Noise.png; writes into Import/World/Road:
  place_<mesh>.f32     rows of 9 floats as scatter.py's: x east, height, z south, yaw (degrees), scale, normal x, normal z, tint 0..1, variant 0..1; metres
  placements.json      for every mesh its .glb, its table, how far it is drawn (metres) and whether it throws the sun's shadow
Nothing lies on bridges, ramps and the loop, nor on another road's asphalt where two part. What stands higher than a hand keeps eight metres from the asphalt:
the simulation knows nothing of these stones, and a car must not drive through a rock."""
import json
import os

from road_lib import *
from road_fork import Track

WORLD = os.path.dirname(OUT)
EARTH = {"Straight", "Curve", "Hill", "Dip", "BankedCurve", "Spline"}
STRIP, DROP = 2.6, 0.07


def closed(x, z, d):
    """How closed the stones lie at a place of the shoulder, 0 to 1: road_shaders.py's Years (gravel) and Abroad in numbers, so that the modelled stones lie where the strip's picture has stones
    and not on the soil between them. x east, z south, d metres from the asphalt."""
    tile = read_rgb(os.path.join(OUT, "T_Road_Noise.png")).astype(np.float64) / 255.0
    from scipy import ndimage as ndi

    def noise(u, v, k):
        return ndi.map_coordinates(tile[..., k], [v * len(tile) - 0.5, u * len(tile) - 0.5], order=1, mode="grid-wrap")

    far = [noise(x / 47.0, z / 47.0, k) for k in (0, 1)]
    near, mid = noise(x / 6.3, z / 6.3, 0), noise((0.8 * x - 0.6 * z) / 21.0 + 0.35 * far[0], (0.6 * x + 0.8 * z) / 21.0 + 0.35 * far[1], 1)
    waves = np.sin(0.231 * x + 0.118 * z + 1.3) + 0.8 * np.sin(-0.137 * x + 0.262 * z + 4.1) + 0.7 * np.sin(0.071 * x - 0.049 * z + 0.4) + 0.45 * np.sin(0.43 * x + 0.31 * z + 2.2)
    away = d + 1.4 * smoothstep(-0.10, 1.00, waves) - 0.5
    gravel = 1.00 - 0.30 * smoothstep(0.7, 2.3, away) - 0.62 * smoothstep(1.9, 4.2, away) + 0.16 * (4.0 * near - 2.0) + 0.32 * (4.0 * mid - 2.0) + 0.14 * (4.0 * far[1] - 2.0)
    return smoothstep(0.32, 0.66, gravel)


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
        rows = np.stack([x, y - np.broadcast_to(sink, x.shape), z, dice.uniform(0, 360, len(x)), size, normal[:, 0] / normal[:, 1], normal[:, 2] / normal[:, 1], dice.random(len(x)), dice.random(len(x))], 1)[keep].astype(np.float32)
        add(meshes, rows)

    def add(meshes, rows):
        pick = np.minimum((rows[:, 8] * len(meshes)).astype(int), len(meshes) - 1)
        for k, name in enumerate(meshes):
            tables[name] = np.concatenate([tables[name], rows[pick == k]]) if name in tables else rows[pick == k]

    patches = [f"gravel_{k}" for k in range(1, 6)]
    # the loose middle of the strip, then fewer and deeper ones next to the asphalt, where tyres have pressed them in, and at the soil's edge
    where = spots(0.95, lambda n: np.clip(rng.normal(1.18, 0.30, n), 0.62, 1.9))
    put(patches, where, rng.uniform(0.85, 1.25, len(where[0])), rng.uniform(0.0, 0.004, len(where[0])))
    where = spots(0.35, lambda n: rng.uniform(0.18, 0.55, n))
    put(patches, where, rng.uniform(0.55, 0.85, len(where[0])), rng.uniform(0.003, 0.007, len(where[0])))
    where = spots(0.30, lambda n: rng.uniform(1.7, 2.35, n))
    put(patches, where, rng.uniform(0.8, 1.3, len(where[0])), rng.uniform(0.004, 0.012, len(where[0])))
    # single stones: flung onto the asphalt's rim, and the odd big one on the strip
    small = [f"stone_{a}_s" for a in "abcdef"]
    where = spots(3.0, lambda n: -np.minimum(rng.exponential(0.13, n) + 0.02, 0.9))
    put(small, where, rng.uniform(0.45, 1.25, len(where[0])))
    where = spots(0.35, lambda n: -np.minimum(rng.exponential(0.10, n) + 0.05, 0.5))
    put([f"stone_{a}_m" for a in "abcdef"], where, rng.uniform(0.6, 1.0, len(where[0])))
    where = spots(0.22, lambda n: np.clip(rng.normal(1.35, 0.5, n), 0.2, 2.6))
    put([f"stone_{a}_l" for a in "abcdef"], where, rng.uniform(0.7, 1.6, len(where[0])), 0.002)
    # rocks: fist-sized ones (a wheel rolls over them) from the strip's end on, big ones only out of the car's way
    where = spots(0.05, lambda n: rng.gamma(2.0, 0.9, n) + 2.6)
    where = [a[where[3] < 8.0] for a in where]
    put([f"rock_{k}" for k in (1, 2, 4, 5)], where, 0.105 / np.array((0.12, 0.20, 0.16, 0.24)).mean() * rng.uniform(0.55, 1.05, len(where[0])), on_strip=False)
    where = spots(0.05, lambda n: rng.uniform(8.3, 15.0, n))
    put([f"rock_{k}" for k in range(1, 7)], where, rng.uniform(0.7, 1.25, len(where[0])), on_strip=False, clear=8.0)
    # over the line where the strip dips into the soil, which showed the terrain's one-metre triangles
    where = spots(0.60, lambda n: rng.uniform(2.0, 3.0, n))
    put(patches, where, rng.uniform(0.6, 1.1, len(where[0])), rng.uniform(0.004, 0.012, len(where[0])), on_strip=False)
    # Pebbles of one to four centimetres along the asphalt's broken edge, thickest right beside it and none on the lanes, and grit between them. road_materials.py lays every patch 14 mm
    # deeper than it was made; here most of that is taken back, or only their few biggest stones would show. What is added comes after all that is there: the random numbers before it stay.
    where = spots(4.0, lambda n: np.minimum(rng.exponential(0.24, n) - 0.03, 0.8))
    put([f"stone_{a}_m" for a in "abcdef"], where, rng.uniform(0.45, 1.35, len(where[0])), 0.001)
    where = spots(1.0, lambda n: np.minimum(rng.exponential(0.30, n), 0.8))
    put([f"stone_{a}_l" for a in "abcdef"], where, rng.uniform(0.55, 0.95, len(where[0])), 0.002)
    where = spots(0.8, lambda n: rng.uniform(0.30, 0.80, n))
    put(patches, where, rng.uniform(0.75, 1.15, len(where[0])), rng.uniform(-0.012, -0.009, len(where[0])))

    # Seen from the car the strip's picture of stones is squeezed flat, chips of bark; what stands up out of it makes it gravel. As much again along the middle, half of it lying higher than the
    # patches above, with numbers of its own; and of all the patches those go that would lie on bare soil.
    dice = np.random.default_rng(9704)
    where = spots(1.15, lambda n: np.clip(dice.normal(1.15, 0.42, n), 0.50, 2.2), dice=dice)
    put(patches, where, dice.uniform(0.80, 1.25, len(where[0])), dice.uniform(-0.008, 0.002, len(where[0])), dice=dice)
    where = spots(0.45, lambda n: dice.uniform(0.10, 0.55, n), dice=dice)
    put(patches, where, dice.uniform(0.55, 0.90, len(where[0])), dice.uniform(-0.006, 0.002, len(where[0])), dice=dice)
    for name in patches:
        rows = tables[name]
        x, z = rows[:, 0].astype(np.float64), rows[:, 2].astype(np.float64)
        tables[name] = rows[dice.random(len(rows)) < closed(x, z, look(road, x, z))]

    # The banked bend's slopes stand before the driver like a cut bank: gravel in their rills, stones that have come to rest on them, more of them at the foot, which on the bend's outer side is
    # the asphalt's edge. No rock here is larger than a fist, for a wheel can reach all of it and the simulation knows none of them. All of this has numbers of its own.
    own = np.random.default_rng(2695)
    lean = np.hypot(frames[:, 7], frames[:, 9]) / frames[:, 8]
    steep = smoothstep(0.12, 0.40, lean)
    # The side whose outward way (r times the side) goes down with the normal's lean is the bend's inner one.
    down = np.sign((frames[:, 7] * frames[:, 10] + frames[:, 9] * frames[:, 12]))
    inner, outer = ([steep * (down * side == way) for side in (-1.0, 1.0)] for way in (1.0, -1.0))
    both, rocks, big = [steep, steep], [f"rock_{k}" for k in (1, 2, 4, 5)], [f"stone_{a}_l" for a in "abcdef"]

    def slope(meshes, per_metre, share, distance, low, high, sink=0.0):
        where = spots(per_metre, distance, share=share, dice=own)
        put(meshes, where, own.uniform(low, high, len(where[0])), sink, on_strip=False, dice=own)
    slope(patches, 1.2, both, lambda n: np.clip(own.normal(1.7, 0.6, n), 0.6, 2.9), 0.7, 1.1, 0.004)
    slope(patches, 0.8, inner, lambda n: np.clip(own.normal(3.2, 0.45, n), 2.3, 4.4), 0.7, 1.1, 0.006)
    slope(patches, 0.5, outer, lambda n: own.uniform(2.4, 4.0, n), 0.7, 1.1, 0.006)
    slope(big, 2.2, both, lambda n: own.uniform(0.5, 3.6, n), 0.8, 1.9, 0.003)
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
        for meshes, count, reach, low, high in ((patches, 5, 1.3, 0.55, 0.95), (big, 34, 3.4, 0.6, 1.5), (small[:3] + [f"stone_{a}_m" for a in "abcdef"], 60, 2.6, 0.7, 1.4), (rocks, 3, 3.0, 0.35, 0.6)):
            far, wide = reach * own.random(count) ** 1.6 + 0.1, own.uniform(0.45, STRIP + 0.3, count)
            q = start + ahead * far[:, None] + aside * wide[:, None]
            soil = look(drawn, q[:, 0], q[:, 2])
            add(meshes, np.stack([q[:, 0], soil, q[:, 2], own.uniform(0, 360, count), own.uniform(low, high, count), 0.0 * far, 0.0 * far, own.random(count), own.random(count)], 1).astype(np.float32))

    # What lies on ground that road_edge.py has shaped lies on its rills and fans: small things on the very spot, a patch a metre wide on the mean of what is under it and a little
    # into it, so that its stones show in the hollows and not as a sheet over them.
    from scipy.spatial import cKDTree
    firm = np.flatnonzero((place[:, 0] * STRIP > 0.06) & (points[:, 1] > look(drawn, points[:, 0], points[:, 2]) - 0.02))
    points, normals = points[firm], normals[firm]
    tree = cKDTree(points[:, [0, 2]])
    seated = 0
    for name, rows in tables.items():
        gap, nearest = tree.query(rows[:, [0, 2]].astype(np.float64), distance_upper_bound=0.13)
        for i in np.flatnonzero(np.isfinite(gap)):
            at, up = points[nearest[i]], normals[nearest[i]]
            if name.startswith("gravel"):
                under = tree.query_ball_point(rows[i, [0, 2]].astype(np.float64), 0.32 * float(rows[i, 4]))
                up = normals[under].mean(0) if under else up
                rest = points[under] - rows[i, [0, 1, 2]] if under else at[None] - rows[i, [0, 1, 2]]
                height = np.quantile(rest[:, 1] + (rest[:, 0] * up[0] + rest[:, 2] * up[2]) / up[1], 0.40)
                rows[i, 1] += height
            else:
                rows[i, 1] = at[1] - ((rows[i, 0] - at[0]) * up[0] + (rows[i, 2] - at[2]) * up[2]) / up[1] - 0.004
            rows[i, 5], rows[i, 6] = up[0] / up[1], up[2] / up[1]
            seated += 1
    print(f"  {seated} set on the shaped ground of road_edge.py")

    how = {"gravel": (70, True), "stone_s": (22, False), "stone_m": (40, True), "stone_l": (60, True), "rock": (220, True)}
    entries, triangles = {}, 0
    # Between two branches the gravel lies where road_fork.py puts it.
    junctions = Track(os.path.join(os.path.dirname(WORLD), "track.glb"), os.path.join(WORLD, "Terrain", "heights.npz")).junctions
    for name, rows in sorted(tables.items()):
        for j in junctions:
            y = j.seat(rows[:, [0, 2]].astype(np.float64))
            rows[:, 1] = np.where(np.isfinite(y), y - 0.003, rows[:, 1])
            rows = rows[y != -np.inf]
        rows.tofile(os.path.join(OUT, f"place_{name}.f32"))
        cull, shadow = how[name.split("_")[0] if not name.startswith("stone") else "stone_" + name[-1]]
        entries[name] = {"file": f"{name}.glb", "rows": f"place_{name}.f32", "count": len(rows), "cull": cull, "shadow": shadow}
    json.dump({"rows": "x east, height, z south, yaw, scale, normal x, normal z, tint, variant (metres, degrees)", "meshes": entries}, open(os.path.join(OUT, "placements.json"), "w"), indent=1)
    print(f"  {metres_of_road} m of road on earth; " + ", ".join(f"{sum(len(r) for n, r in tables.items() if n.startswith(k))} {k}" for k in ("gravel", "stone", "rock")))


if __name__ == "__main__":
    main()
