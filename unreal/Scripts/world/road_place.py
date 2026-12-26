"""Where the shoulder's real stones lie: gravel patches along the strip, single stones on the asphalt's rim, rocks on the outer verge.
Usage: python road_place.py
Reads Import/track.glb, Import/World/Data (world.json, frames.f32), Plan/plan.npz and Terrain/heights.npz; writes into Import/World/Road:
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

    def spots(per_metre, distance, side_factor=True):
        """Points along both sides: frame, metres on, side, metres out from the asphalt's edge."""
        got = []
        for k, side in enumerate((-1.0, 1.0)):
            rate = per_metre * (stony[k] if side_factor else 1.0)
            count = rng.poisson(rate, metres_of_road)
            i = np.repeat(np.arange(metres_of_road), count)
            got.append((i, rng.random(len(i)), np.full(len(i), side), distance(len(i))))
        return [np.concatenate(a) for a in zip(*got)]

    def put(meshes, where, scale, sink=0.0, on_strip=True, clear=0.03):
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
        free = look(road, x, z) > np.where(d < 0, d - 0.25, np.minimum(clear, d - 0.02))     # not on the other road where two part
        keep = inside & free
        size = np.broadcast_to(scale, x.shape)
        rows = np.stack([x, y - np.broadcast_to(sink, x.shape), z, rng.uniform(0, 360, len(x)), size, normal[:, 0] / normal[:, 1], normal[:, 2] / normal[:, 1], rng.random(len(x)), rng.random(len(x))], 1)[keep].astype(np.float32)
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
