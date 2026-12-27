"""The plan of the country round the circuit: what grows where. Read by the ground's material maps, the plants' scatter and
the terrain mesh, so that all of them agree.

Usage: python plan.py <Import/World/Data> <Import/World/Plan>

Input: Tools/WorldData's frames.f32, grid_inner.f32 and world.json. Output: plan.npz (float32 layers on a 1 m grid, row = metres south from the
northern edge, column = metres east from the western edge, the way Unreal's X and Y run), trees.json (every tree of the groves), preview.png.

The country is Jackson Hole's valley floor in late June: sagebrush flats on the dry gravel benches, irrigated hay meadows round the farms, a creek with
willows and cottonwoods along the west and the south, aspen groves in the hollows, conifers on the rises. The features are placed by hand (GROVES,
CREEK, MEADOWS) so that the middle distance of every stretch of road has something to look at and the mountains stay in view; noise only roughens them.
"""
import json
import os
import sys
import time

import numpy as np
from scipy import fft, ndimage
from scipy.spatial import cKDTree

import plain

SEED = 20261225
# The creek's course (x east, z north), metres: round the west loop, the banked bend and the gas station, never under a road.
CREEK = [(-1100, 620), (-960, 470), (-850, 330), (-800, 210), (-830, 60), (-790, -60), (-800, -190), (-740, -330), (-690, -450), (-655, -600), (-520, -690), (-380, -676),
         (-240, -712), (-90, -650), (70, -640), (210, -672), (360, -612), (520, -628), (690, -560), (840, -590), (1100, -520)]
# Groves: x, z (north), radius along, radius across, direction in degrees, kind, trees per 100 m2. Kinds: cottonwood, aspen, conifer, mixed.
GROVES = [
    # round the farms and the gas station: windbreaks and shade trees
    (520, 52, 34, 7, 80, "cottonwood", 0.9), (545, 14, 9, 7, 0, "cottonwood", 1.2), (336, -60, 26, 6, 95, "cottonwood", 0.9), (-352, -322, 30, 8, 120, "cottonwood", 0.9), (-318, -335, 14, 7, 20, "aspen", 3.0),
    (118, -482, 26, 7, 10, "cottonwood", 0.9), (196, -520, 16, 9, 30, "cottonwood", 0.8), (-690, 72, 34, 8, 85, "cottonwood", 0.9), (-680, 208, 26, 8, 40, "cottonwood", 0.9), (-292, 402, 26, 8, 35, "cottonwood", 0.9), (596, 12, 22, 6, 140, "cottonwood", 0.9),
    # north of the start straight, behind the skid pad
    (-62, 232, 46, 22, 20, "aspen", 3.4), (128, 268, 60, 24, -15, "aspen", 3.2), (262, 214, 40, 18, 30, "conifer", 2.2), (386, 238, 70, 26, 10, "conifer", 2.0), (236, 330, 90, 40, -5, "mixed", 2.0),
    (-20, 372, 80, 34, 10, "conifer", 1.8), (560, 190, 60, 24, -30, "aspen", 3.2), (720, 120, 70, 26, 100, "mixed", 2.0), (800, -40, 90, 28, 95, "mixed", 1.9),
    # inside the west loop and beyond it
    (-420, 116, 30, 16, 60, "aspen", 3.4), (-336, 176, 13, 9, 0, "conifer", 2.0), (-520, 30, 18, 11, 100, "aspen", 3.0), (-560, 500, 90, 30, -20, "mixed", 2.0), (-240, 520, 100, 32, 12, "conifer", 1.9), (-760, 420, 60, 26, 50, "aspen", 3.0),
    # the middle triangle between the diagonal and the stunt route: open flats, a few groups
    (72, -212, 20, 12, 25, "aspen", 3.2), (-92, -196, 26, 13, -40, "aspen", 3.2), (152, -92, 10, 8, 0, "conifer", 1.6), (-20, -330, 34, 15, 15, "aspen", 3.2), (196, -372, 16, 11, 0, "conifer", 1.6), (-196, -230, 15, 10, 60, "conifer", 1.7),
    # east and south-east
    (452, -84, 14, 10, 0, "cottonwood", 0.8), (690, -340, 60, 20, 80, "aspen", 3.0), (430, -470, 54, 20, -20, "aspen", 3.2), (340, -420, 15, 11, 0, "conifer", 1.7), (742, -470, 60, 30, 20, "mixed", 2.0),
    # south-west, round the banked bend
    (-560, -470, 46, 18, 70, "aspen", 3.2), (-360, -640, 60, 20, 0, "mixed", 2.0), (-120, -520, 60, 22, 10, "aspen", 3.2), (-600, -300, 40, 16, 85, "conifer", 1.9), (-170, -560, 14, 10, 0, "conifer", 1.7),
]
# Towards the mountains the groves beyond the last road stood so long and so close together that they shut the view to the range's foot like a wall. Of such a one only this kernel is left (x, z north, along, across,
# direction), and the creek's cottonwoods there stand in clumps (0.98). All trees are dealt as until 0.97, so that no other one moves; scatter.py leaves the felled ones out when all numbers are drawn.
KERNELS = {(800, -40): (806, -78, 34, 20, 95), (690, -340): (694, -318, 24, 16, 80), (430, -470): (452, -480, 24, 15, -20), (742, -470): (752, -466, 30, 22, 20)}
# Stands beside the road, as GROVES: their first trunks seven metres from the asphalt, for shade on the road and stems that rush past. They leave the power line its lane.
ROADSIDE = [
    # the stunt road: before the banked bend, behind the loop, and a wood on the way back north
    (-453, -434, 48, 13, 34, "aspen", 3.0), (-92, -404, 40, 13, 164, "mixed", 2.0), (-306, -219, 58, 17, 79, "conifer", 1.9), (-256, -207, 52, 16, 79, "mixed", 2.0),
    # the speed road: the east sweep, the way up north, the sweep back in the south-west
    (515, -345, 36, 12, 40, "conifer", 1.9), (410, -378, 46, 12, 5, "mixed", 2.0), (-146, 214, 44, 13, 110, "aspen", 3.0), (-541, -106, 42, 13, -25, "mixed", 2.0),
]
# Wet, green ground: x, z, radius along, across, direction, strength.
MEADOWS = [(-450, 150, 190, 130, 30, 0.75), (560, -40, 210, 120, 10, 0.8), (-690, 110, 130, 110, 90, 0.8), (-300, -330, 90, 60, 20, 0.6), (150, -480, 120, 60, 5, 0.7), (-300, 380, 130, 70, 30, 0.7), (590, -420, 150, 100, 20, 0.7), (320, -80, 60, 45, 90, 0.6)]


def noise(shape, period, rng, octaves=4, gain=0.55):
    """Smooth noise around 0, standard deviation 1, with features of about `period` metres and finer octaves: white noise
    shaped in the frequency domain (two transforms, whatever the period)."""
    n = [fft.next_fast_len(s) for s in shape]
    spectrum = fft.rfft2(rng.standard_normal(n).astype(np.float32), workers=4)
    f = np.hypot(np.fft.fftfreq(n[0])[:, None], np.fft.rfftfreq(n[1])[None])
    # Each octave is a ring in the spectrum round 1 / period, one octave wide; its energy falls by the gain.
    weight = np.zeros_like(f)
    with np.errstate(divide="ignore"):
        octave = np.log2(np.maximum(f, 1e-9) * period)
    for k in range(octaves):
        # Dividing by the frequency keeps the ring's variance the same however many cells it holds.
        weight += gain ** k * np.exp(-((octave - k) / 0.55) ** 2) / np.maximum(f, 1e-6)
    out = fft.irfft2(spectrum * weight, s=n, workers=4)[:shape[0], :shape[1]].astype(np.float32)
    return (out - out.mean()) / out.std()


def smooth(low, high, x):
    t = np.clip((x - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


OUTER_HALF, OUTER_STEP = 3072, 6   # the wooded hills round the plain: a coarser grid over the whole ground


def outer_layers(data, world, x, z, road, rng):
    """The hills beyond the plain, rows running south: their height, how densely trees stand and the aspens' share; where their ring is open towards the mountains, and the creek there."""
    grid = next(g for g in world["grids"] if g["name"] == "outer")
    c = np.arange(-OUTER_HALF, OUTER_HALF + 1, OUTER_STEP).astype(np.float64)
    east, south = np.meshgrid(c, c)

    def layer(file, count, which):
        rows = np.fromfile(os.path.join(data, file), np.float32).reshape(count, grid["nz"], grid["nx"])[which, ::-1]
        return ndimage.map_coordinates(rows, [(south - grid["minX"]) / grid["step"], (east - grid["minX"]) / grid["step"]], order=1, mode="nearest")
    drawn, cleared, opened = layer("grid_outer.f32", 4, 0), layer("open_outer.f32", 2, 0), layer("open_outer.f32", 2, 1)
    # The woods are strewn over the closed ring, as until 0.97, and cleared in the opening afterwards (scatter.py does the same): so every other wood stands where it stood.
    up = drawn + cleared
    patch, fine = noise(up.shape, 46.0, rng, 5), noise(up.shape, 12.0, rng, 3)
    square = np.maximum(np.abs(east), np.abs(south))
    # Woods where the ground rises beyond the plain, ragged at the edge, with clearings; none within 230 m of a road.
    wood = smooth(4.0, 16.0, up + 5.0 * patch) * smooth(-1.4, 0.1, patch + 0.35 * fine + 0.02 * (up - 14.0)) * smooth(860.0, 1150.0, square + 120.0 * patch)
    inside = square < x[-1] - 2
    near = np.full(up.shape, 1e3)
    near[inside] = road[(south[inside] - -z[0]).astype(int), (east[inside] - x[0]).astype(int)]
    wood *= smooth(200.0, 260.0, near)
    aspen = smooth(0.7, 1.5, patch) * 0.8
    # The wood ends in tongues some hundred metres deep and in islands before them, not along the opening's ruled border. From a generator of its own, for the other numbers fall as they always fell.
    rim = np.random.default_rng(9814)
    tongue, island = noise(up.shape, 110.0, rim, 2), noise(up.shape, 26.0, rim, 2)
    left = 1.0 - smooth(0.32, 0.56, opened + smooth(0.0, 0.10, opened) * smooth(1.0, 0.90, opened) * (0.30 * tongue + 0.16 * island))
    away = cKDTree(plain.course()).query(np.stack([east.ravel(), -south.ravel()], 1), distance_upper_bound=120.0, workers=4)[0].reshape(up.shape)
    moist = np.where(np.isfinite(away), 1.0 - smooth(4.0, 26.0, away + 6.0 * fine), 0.0) * opened
    return {"outer_up": drawn, "outer_wood": wood * left, "outer_dealt": wood, "outer_aspen": aspen, "outer_patch": patch, "outer_fine": fine, "outer_open": opened, "outer_moist": moist}


def main():
    clock = [time.time()]

    def stage(name):
        now = time.time()
        print(f"  {name}: {now - clock[0]:.1f} s", flush=True)
        clock[0] = now

    data, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(SEED)
    world = json.load(open(os.path.join(data, "world.json")))
    grid = next(g for g in world["grids"] if g["name"] == "inner")
    n = grid["nx"]
    layers = np.fromfile(os.path.join(data, "grid_inner.f32"), np.float32).reshape(4, grid["nz"], n)[:, ::-1]   # rows now run south
    height, base, _, deck = layers
    x = grid["minX"] + np.arange(n) * grid["step"]
    z = (grid["minZ"] + np.arange(n) * grid["step"])[::-1]
    X, Z = np.meshgrid(x, z)
    shape = X.shape
    names = world["frames"]["columns"]
    frames = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(names))
    col = {c: frames[:, i] for i, c in enumerate(names)}

    # Metres from the nearest asphalt edge (negative on the road), and the road's own direction there.
    solid = col["surface"] != world["frames"]["surface"].index("Chasm") if "Chasm" in world["frames"]["surface"] else np.ones(len(frames), bool)
    tree = cKDTree(np.stack([col["x"], col["z"]], 1)[solid])
    reach = np.full(shape, 400.0, np.float32)
    distance, index = tree.query(np.stack([X.ravel(), Z.ravel()], 1), distance_upper_bound=400.0, workers=8)
    hit = np.isfinite(distance)
    f = np.flatnonzero(solid)[index[hit]]
    reach.ravel()[hit] = distance[hit] - col["halfWidth"][f]
    road = reach

    stage("distance to the road")

    def ellipse(cx, cz, along, across, direction):
        a = np.radians(direction)
        u = (X - cx) * np.cos(a) + (Z - cz) * np.sin(a)
        v = -(X - cx) * np.sin(a) + (Z - cz) * np.cos(a)
        return np.sqrt((u / along) ** 2 + (v / across) ** 2)

    def polyline(points, reach):
        """Distance to a line of points, right up to `reach` metres; far beyond it a large number."""
        p = np.array(points, float)
        best = np.full(shape, 1e4, np.float32)
        for a, b in zip(p[:-1], p[1:]):
            c0, c1 = (int(np.clip(v, 0, n)) for v in (min(a[0], b[0]) - reach - x[0], max(a[0], b[0]) + reach - x[0] + 1))
            r0, r1 = (int(np.clip(v, 0, n)) for v in (z[0] - max(a[1], b[1]) - reach, z[0] - min(a[1], b[1]) + reach + 1))
            if c1 <= c0 or r1 <= r0:
                continue
            w = (slice(r0, r1), slice(c0, c1))
            d = b - a
            t = np.clip(((X[w] - a[0]) * d[0] + (Z[w] - a[1]) * d[1]) / (d @ d), 0, 1)
            best[w] = np.minimum(best[w], np.hypot(X[w] - a[0] - t * d[0], Z[w] - a[1] - t * d[1]))
        return best

    big, mid, small = noise(shape, 260, rng, 4), noise(shape, 60, rng, 4), noise(shape, 14, rng, 3)
    stage("noise")
    # The creek meanders: the distance to its course is bent by noise.
    creek = np.abs(polyline(CREEK, 130.0) + 9.0 * noise(shape, 90, rng, 2))
    riparian = 1.0 - smooth(6.0, 46.0, creek + 7.0 * mid)
    relief = height - base
    slope = np.hypot(*np.gradient(ndimage.gaussian_filter(height, 1.5)))

    # Wetness 0 (gravel bench) .. 1 (irrigated or by the creek).
    wet = 0.34 + 0.16 * big + 0.09 * mid
    for cx, cz, along, across, direction, strength in MEADOWS:
        inside = 1.0 - smooth(0.75, 1.12, ellipse(cx, cz, along, across, direction) + 0.07 * mid)
        wet = np.maximum(wet, inside * (strength + 0.07 * mid))
    wet = np.maximum(wet, riparian * 0.95)
    # The verge: rain runs off the asphalt, the first metres past the gravel are greener; graded slopes are drier.
    wet = wet + 0.16 * (1.0 - smooth(3.0, 9.0, road)) * (road > 0) - 0.12 * smooth(1.5, 5.0, np.abs(relief))
    wet = np.clip(wet, 0.0, 1.0)

    stage("creek and wetness")
    # The fields, buildings, tracks: masks.
    fields = {"hay": np.zeros(shape, np.float32), "plough": np.zeros(shape, np.float32), "crop": np.zeros(shape, np.float32)}
    yard = np.zeros(shape, np.float32)
    built = np.zeros(shape, bool)
    trees = []
    for p in world["props"]:
        px, _, pz = p["position"]
        w, _, d = p["size"]
        a = np.radians(p["yaw"])
        if p["kind"] not in ("Field", "Barn", "House", "Shop", "Hut", "Pump", "Tree"):
            continue
        # Only the prop's own neighbourhood is touched.
        half = int(max(w, d)) + 20
        r, c = int(z[0] - pz), int(px - x[0])
        win = (slice(max(r - half, 0), max(min(r + half, n), 0)), slice(max(c - half, 0), max(min(c + half, n), 0)))
        # A prop's own axes seen from above with south down the page: its x turned by the yaw from east towards south (measured on the export's own fields).
        u = (X[win] - px) * np.cos(a) - (Z[win] - pz) * np.sin(a)
        v = -(X[win] - px) * np.sin(a) - (Z[win] - pz) * np.cos(a)
        if p["kind"] == "Field":
            edge = np.maximum(np.abs(u) - w / 2, np.abs(v) - d / 2)
            fields[p["label"]][win] = np.maximum(fields[p["label"]][win], 1.0 - smooth(-1.0, 0.5, edge + 0.5 * small[win]))
        elif p["kind"] in ("Barn", "House", "Shop", "Hut", "Pump"):
            edge = np.maximum(np.abs(u) - w / 2, np.abs(v) - d / 2)
            built[win] |= edge < 0.6
            yard[win] = np.maximum(yard[win], 1.0 - smooth(1.5, 13.0 if p["kind"] != "Hut" else 7.0, edge + 2.0 * mid[win]))
        elif p["kind"] == "Tree":
            trees.append((px, pz, "solid"))
    pad = world["pads"][0]
    pads = np.hypot(X - pad["centre"][0], Z - pad["centre"][2]) - pad["radius"]
    field = np.maximum(np.maximum(fields["hay"], fields["plough"]), fields["crop"])

    stage("fields and yards")
    # Farm tracks: from each farm to the nearest road, two wheel ruts with grass between.
    track = np.zeros(shape, np.float32)
    drives = []
    points = np.stack([col["x"], col["z"]], 1)
    for p in world["props"]:
        if p["kind"] not in ("Barn", "House"):
            continue
        home = np.array([p["position"][0], p["position"][2]])
        # The way in meets the road off the bridges and the loop: on a straight or a curve on earth.
        kinds = world["frames"]["kind"]
        earth = np.isin(col["kind"], [kinds.index(k) for k in ("Straight", "Curve", "Hill")]) & (np.abs(col["y"]) < 1.0)
        at = np.flatnonzero(earth)[np.argmin(np.hypot(*(points[earth] - home).T))]
        gate = points[at]
        middle = (home + gate) / 2 + np.array([-(gate - home)[1], (gate - home)[0]]) * 0.12
        t = np.linspace(0, 1, 24)[:, None]
        path = (1 - t) ** 2 * home + 2 * t * (1 - t) * middle + t ** 2 * gate
        drives.append({"kind": p["kind"], "path": (path * (1, -1)).round(2).tolist(), "road": [round(float(col[c][at]), 4) * s for c, s in (("x", 1), ("z", -1), ("tx", 1), ("tz", -1))], "half_width": float(col["halfWidth"][at])})
        away = polyline(path, 6.0) + 0.25 * small
        ruts = np.exp(-((np.abs(away) - 0.85) / 0.38) ** 2)
        track = np.maximum(track, np.maximum(ruts, 0.35 * (1.0 - smooth(1.2, 2.4, away))))
    track *= road > 0.0

    stage("farm tracks")
    # Sagebrush: dry ground, in patches with clear edges, off the verge, the fields and the yards.
    sage = smooth(0.54, 0.38, wet + 0.04 * mid) * smooth(-1.4, -0.1, big * 0.5 + mid + 0.5 * small)
    sage = sage * smooth(3.5, 9.0, road + 1.5 * small) * (1.0 - field) * (1.0 - smooth(0.05, 0.5, yard)) * (1.0 - smooth(0.1, 0.4, track)) * (pads > 4.0) * (1.0 - smooth(0.35, 0.6, slope))
    # The grass's height as a share of its species' full height: mown by the road's edge and in the yards, tall where wet.
    tall = 0.45 + 0.6 * wet + 0.10 * mid
    tall = tall * (0.45 + 0.55 * smooth(1.5, 5.5, road + 0.8 * small)) * (1.0 - 0.6 * smooth(0.2, 0.8, yard))
    tall = np.clip(tall, 0.15, 1.15)
    bare = np.clip(np.maximum.reduce([track, 0.55 * smooth(0.55, 1.0, yard + 0.12 * mid), 0.45 * smooth(0.9, 2.4, small + 0.5 * mid) * smooth(0.45, 0.25, wet), smooth(2.5, 0.4, pads + 0.6 * small) * 0.8]), 0, 1)

    # Wildflowers in drifts: balsamroot on the dry slopes, lupine at the sage's edges, geranium and yarrow in the damp.
    drift = [noise(shape, p, rng, 3) for p in (95, 80, 110, 60)]
    open_ground = (1.0 - field) * (1.0 - bare) * smooth(1.5, 4.0, road) * (1.0 - smooth(0.2, 0.7, yard))
    flowers = {
        "balsamroot": smooth(1.0, 2.2, drift[0]) * smooth(0.62, 0.40, wet) * open_ground,
        "lupine": smooth(0.9, 2.1, drift[1]) * smooth(0.75, 0.45, wet) * open_ground,
        "geranium_yarrow": smooth(0.9, 2.1, drift[2]) * smooth(0.35, 0.60, wet) * open_ground,
        "paintbrush_buckwheat": smooth(1.3, 2.6, drift[3]) * smooth(0.60, 0.35, wet) * open_ground,
    }

    stage("sagebrush, grass, flowers")
    # Trees: jittered points inside the groves, denser in the middle, none near a road, a building, a field or the railway.
    grove = np.zeros(shape, np.float32)
    keep_off = (road < 13.0) | built | (field > 0.3) | (yard > 0.75) | (pads < 8.0) | (track > 0.25)
    keep_off |= ~np.isnan(deck)
    keep_off = ndimage.binary_dilation(keep_off, iterations=2)
    placed, cells = [], {}
    spacing = {"cottonwood": 6.5, "aspen": 2.0, "conifer": 3.4, "mixed": 3.0}

    def scatter(mask_value, kind, density, box, rng=rng, keep_off=keep_off):
        """Dart throwing within a box (rows, columns) by a density mask 0..1."""
        (r0, r1), (c0, c1) = box
        area = (r1 - r0) * (c1 - c0)
        candidates = int(area * density / 100.0 * 3.0) + 8
        rr = rng.uniform(r0, r1 - 1, candidates)
        cc = rng.uniform(c0, c1 - 1, candidates)
        ri, ci = rr.astype(int), cc.astype(int)
        keep = (rng.random(candidates) < mask_value[ri - r0, ci - c0] / 3.0 * 1.6) & ~keep_off[ri, ci]
        for a, b in zip(rr[keep], cc[keep]):
            px, pz = x[0] + b, z[0] - a
            species = kind if kind != "mixed" else ("conifer" if rng.random() < 0.6 else "aspen")
            gap = spacing[species]
            i, j = int(px // 8), int(pz // 8)
            if any((px - q[0]) ** 2 + (pz - q[1]) ** 2 < gap * gap for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in cells.get((i + di, j + dj), ())):
                continue
            placed.append((px, pz, species))
            cells.setdefault((i, j), []).append((px, pz))

    def ellipse(cx, cz, along, across, direction):
        """A grove's window on the grid and how far inside it each cell lies."""
        reach_m = int(max(along, across) * 1.35) + 4
        r = int(z[0] - cz)
        c = int(cx - x[0])
        r0, r1, c0, c1 = max(r - reach_m, 0), min(r + reach_m, n), max(c - reach_m, 0), min(c + reach_m, n)
        if r1 <= r0 or c1 <= c0:
            return None
        window = (slice(r0, r1), slice(c0, c1))
        a = np.radians(direction)
        u = (X[window] - cx) * np.cos(a) + (Z[window] - cz) * np.sin(a)
        v = -(X[window] - cx) * np.sin(a) + (Z[window] - cz) * np.cos(a)
        return window, 1.0 - smooth(0.70, 1.15, np.sqrt((u / along) ** 2 + (v / across) ** 2) + 0.10 * mid[window] + 0.05 * small[window])

    felled = []

    def fell(first, stays):
        """Of the trees dealt since the number first those are felled where the layer stays is under a half."""
        felled.extend(i for i in range(first, len(placed)) if stays[min(max(int(z[0] - placed[i][1]), 0), n - 1), min(max(int(placed[i][0] - x[0]), 0), n - 1)] < 0.5)
    for *where, kind, density in GROVES:
        found, first = ellipse(*where), len(placed)
        if found:
            (rows, columns), inside = found
            grove[rows, columns] = np.maximum(grove[rows, columns], inside)
            scatter(inside, kind, density, ((rows.start, rows.stop), (columns.start, columns.stop)))
        if tuple(where[:2]) in KERNELS:
            window, inside = ellipse(*KERNELS[tuple(where[:2])])
            kernel = np.zeros(shape, np.float32)
            kernel[window] = inside
            fell(first, kernel)
    # Cottonwoods and willows along the creek; single trees far out on the flats.
    bank = np.exp(-((creek - 9.0) / 9.0) ** 2) * smooth(-0.6, 0.6, mid)
    count = len(placed)
    scatter(bank, "cottonwood", 0.55, ((0, n), (0, n)))
    log_creek = len(placed) - count
    fell(count, np.where((X > -450) & (Z < -440), noise(shape, 160.0, np.random.default_rng(9816), 2), 1.0))
    lonely = smooth(1.0, 1.8, small) * smooth(40.0, 70.0, road)
    count = len(placed)
    scatter(lonely, "conifer", 0.012, ((0, n), (0, n)))
    log_lonely = len(placed) - count
    # The stands by the road come last and draw numbers of their own: every other tree stays where it stood.
    poles = [t for e in json.load(open(os.path.join(data, "..", "..", "track.json")))["instanced"] if e["group"] == "PowerLines" for t in e["transforms"]]
    lane = np.full(shape, 1e6, np.float32)
    for a, b in zip(poles, poles[1:]):
        if np.hypot(a[9] - b[9], a[11] - b[11]) < 82.0:                 # the longest span strung (place.py)
            (ax, az), (bx, bz) = (a[9], -a[11]), (b[9], -b[11])
            box = (slice(max(int(z[0] - max(az, bz)) - 12, 0), int(z[0] - min(az, bz)) + 13), slice(max(int(min(ax, bx) - x[0]) - 12, 0), int(max(ax, bx) - x[0]) + 13))
            t = np.clip(((X[box] - ax) * (bx - ax) + (Z[box] - az) * (bz - az)) / ((bx - ax) ** 2 + (bz - az) ** 2), 0, 1)
            lane[box] = np.minimum(lane[box], np.hypot(X[box] - ax - t * (bx - ax), Z[box] - az - t * (bz - az)))
    off = ndimage.binary_dilation((road < 6.0) | built | (field > 0.3) | (yard > 0.5) | (pads < 8.0) | (track > 0.25) | ~np.isnan(deck) | (lane < 4.5), iterations=1)
    count, dice = len(placed), np.random.default_rng(SEED + 95)
    for *where, kind, density in ROADSIDE:
        (rows, columns), inside = ellipse(*where)
        grove[rows, columns] = np.maximum(grove[rows, columns], inside * smooth(3.0, 7.0, road[rows, columns]))
        scatter(inside, kind, density, ((rows.start, rows.stop), (columns.start, columns.stop)), dice, off)
    print(f"plan: {len(placed) - count} trees in {len(ROADSIDE)} stands by the road")
    willow = np.clip(np.exp(-((creek - 4.0) / 5.0) ** 2) * smooth(-0.9, 0.5, small + 0.4 * mid), 0, 1) * ~keep_off
    # Under the trees: shade, litter, taller and greener growth at the edges.
    shade, lost, gone = np.zeros(shape, np.float32), np.zeros(shape, np.float32), set(felled)
    for i, (px, pz, species) in enumerate(placed):
        for layer in (shade, lost) if i in gone else (shade,):
            layer[min(max(int(z[0] - pz), 0), n - 1), min(max(int(px - x[0]), 0), n - 1)] += {"cottonwood": 60.0, "aspen": 9.0, "conifer": 18.0}[species]
    shade, lost = ndimage.gaussian_filter(shade, 2.6), ndimage.gaussian_filter(lost, 2.6)
    lost = np.where(shade > 1e-3, lost / np.maximum(shade, 1e-3), 0.0)          # the share of the trees here that is felled
    shade = np.clip(shade, 0, 1)

    json.dump({"axes": "metres; x east, z south; path from the building to the road, road: a point of its middle line and its direction", "drives": drives}, open(os.path.join(out, "drives.json"), "w"), indent=1)
    kind_of = {"cottonwood": 0, "aspen": 1, "conifer": 2}
    result = [{"x": round(float(px), 2), "z": round(float(pz), 2), "species": s, "yaw": round(float(rng.uniform(0, 360)), 1), "size": round(float(np.clip(rng.normal(0.62, 0.2), 0.08, 1.0)), 3)} for px, pz, s in placed]
    hills = {k: v.astype(np.float32) for k, v in outer_layers(data, world, x, z, road, rng).items()}
    afar = plain.trees(hills["outer_open"], OUTER_HALF, OUTER_STEP) + plain.outliers(hills["outer_wood"], hills["outer_open"], hills["outer_aspen"], OUTER_HALF, OUTER_STEP)
    afar = [{"x": round(float(px), 2), "z": round(float(pz), 2), "species": s, "size": round(size, 3)} for px, pz, s, size in afar]
    json.dump({"axes": "metres; x east, z north; size 0..1 within the species' range; the felled ones are among the trees (plan.npz, felled); afar: on the open plain beyond the plan (plain.py)", "trees": result, "solid": [{"x": round(a, 2), "z": round(b, 2)} for a, b, _ in trees], "afar": afar},
              open(os.path.join(out, "trees.json"), "w"))
    cleared = np.fromfile(os.path.join(data, "open_inner.f32"), np.float32).reshape(2, grid["nz"], n)[0, ::-1]
    np.savez_compressed(os.path.join(out, "plan.npz"), road=road.astype(np.float32), wet=wet.astype(np.float32), sage=sage.astype(np.float32), tall=tall.astype(np.float32), bare=bare.astype(np.float32),
                        yard=yard, track=track, hay=fields["hay"], plough=fields["plough"], crop=fields["crop"], grove=grove, shade=shade, felled=lost.astype(np.float32), willow=willow.astype(np.float32),
                        **hills, cleared=cleared, creek=creek.astype(np.float32), height=height.astype(np.float32), base=base.astype(np.float32), slope=slope.astype(np.float32), **flowers)
    print(f"plan: {len(placed)} trees ({sum(s == 'cottonwood' for *_, s in placed)} cottonwoods, {sum(s == 'aspen' for *_, s in placed)} aspens, {sum(s == 'conifer' for *_, s in placed)} conifers; "
          f"{log_creek} by the creek, {log_lonely} alone; {len(felled)} of them felled towards the mountains), {len(afar)} out on the open plain, {len(trees)} of the game's own; sage over {sage.sum() / 1e4:.0f} ha, kinds {kind_of}")

    stage("trees, saved")
    # A picture of it, as from an aeroplane.
    from PIL import Image, ImageDraw
    dry, lush, brush = np.array([172, 160, 104.0]), np.array([92, 128, 52.0]), np.array([126, 134, 112.0])
    rgb = dry + (lush - dry) * smooth(0.25, 0.75, wet)[..., None]
    rgb = rgb + (brush - rgb) * (0.8 * sage)[..., None]
    for name, colour in (("hay", (178, 176, 92)), ("plough", (112, 84, 60)), ("crop", (86, 140, 58))):
        rgb = rgb + (np.array(colour) - rgb) * fields[name][..., None]
    rgb = rgb + (np.array([176, 152, 118]) - rgb) * bare[..., None]
    for name, colour in (("balsamroot", (236, 200, 40)), ("lupine", (110, 90, 190)), ("geranium_yarrow", (220, 170, 210)), ("paintbrush_buckwheat", (214, 80, 50))):
        rgb = rgb + (np.array(colour) - rgb) * (0.30 * flowers[name])[..., None]
    rgb = rgb + (np.array([70, 100, 50]) - rgb) * willow[..., None]
    light = np.clip(1.0 + 1.4 * (np.gradient(height, axis=1) * -0.6 + np.gradient(height, axis=0) * 0.6), 0.5, 1.4)
    rgb = rgb * light[..., None]
    rgb[road < 2.4] = (150, 78, 44)
    rgb[road < 0] = (105, 105, 108)
    rgb[(creek < 1.6)] = (70, 100, 120)
    rgb[built] = (200, 40, 40)
    picture = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(picture)
    for t in result:
        c, r, s = t["x"] - x[0], z[0] - t["z"], {"cottonwood": 5, "aspen": 2, "conifer": 2.5}[t["species"]] * (0.5 + 0.7 * t["size"])
        draw.ellipse((c - s, r - s, c + s, r + s), fill={"cottonwood": (74, 110, 44), "aspen": (112, 150, 70), "conifer": (32, 62, 40)}[t["species"]])
    for a, b, _ in trees:
        draw.ellipse((a - x[0] - 4, z[0] - b - 4, a - x[0] + 4, z[0] - b + 4), fill=(60, 90, 40), outline=(255, 255, 255))
    picture.save(os.path.join(out, "preview.png"))


if __name__ == "__main__":
    main()
