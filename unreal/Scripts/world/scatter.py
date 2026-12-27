"""Where every plant, stone patch and tree stands: instance lists for the level build, from the plan and the ground as drawn.

Usage: python scatter.py <Import/World/Data> <Import/World/Plan> <Import/World/Terrain> <Import/World/Scatter>

Output: one <class>.f32 per class, rows of 9 floats (x east, height, z south, yaw in degrees, scale, normal x, normal z, tint 0..1, variant 0..1), metres, and scatter.json with the counts.
A class is what a package's meshes answer to (dress.py names the meshes): the variant number picks one of them.
The densest things stand by the roads; what the eye cannot tell apart from the ground's own texture is not placed at all.
"""
import glob
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import ConvexHull, cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rural_trodden
import rural_walls
from cover_rim import Shoulder
from leaf_wood import read
from plan import OUTER_HALF, OUTER_STEP, noise, smooth

COTTONWOODS = 6      # models of them (dress.py: woody_cottonwood_[efghij])
FAR_COTTONWOODS = (16.6, 13.3, 14.2, 11.0, 17.3, 13.5)      # the same six seen from afar (conifer_patch.py, far_cottonwood_*), their heights in metres
# The sagebrush's files in the order of their names (woody_plants.py): how high each stands, and how many of a hundred bushes it is in a young stand, in a grown one and in an old one. a to f are whole
# bushes, g and h have a dead side, i sprawls, j stands on bare legs, k is more dead than alive, l dead, m lopsided, n a seedling; o and p are
# skeletons too, which stand and lie in the dead one's places (bushes, below).
SAGE = (("a", 0.96, 5, 15, 13), ("b", 1.08, 3, 12, 12), ("c", 0.88, 7, 14, 9), ("d", 0.75, 22, 13, 4), ("e", 0.63, 25, 10, 2), ("f", 0.45, 16, 4, 1), ("g", 0.90, 0, 3, 7),
        ("h", 0.76, 0, 3, 5), ("i", 0.86, 5, 9, 13), ("j", 1.29, 0, 4, 13), ("k", 0.90, 0, 2, 7), ("l", 0.77, 1, 1, 4), ("m", 0.99, 6, 9, 10), ("n", 0.26, 10, 1, 0), ("o", 1.40, 0, 0, 0), ("p", 0.73, 0, 0, 0))


def lattice_of(step, jitter, rng, half):
    """Points of a jittered square lattice over the plan, from a generator of the caller's."""
    c = np.arange(-half + step, half - step, step)
    x, z = (v.ravel() for v in np.meshgrid(c, c))
    return x + rng.uniform(-jitter, jitter, len(x)) * step, z + rng.uniform(-jitter, jitter, len(z)) * step


def concrete(steel, names, origin, box, ground, step=0.1):
    """Metres to the nearest concrete that stands on or in the ground, inside a box (west, south's low, east, south's high): the footings, piers and abutments of these files of the
    package Steel, seen from above. origin: where built.py sets them down."""
    west, z0, east, z1 = box
    mask = Image.new("1", (int((east - west) / step) + 1, int((z1 - z0) / step) + 1))
    draw = ImageDraw.Draw(mask)
    for name in names:
        doc, blob = read(os.path.join(steel, name + ".glb"))

        def values(number, kind, width):
            a = doc["accessors"][number]
            return np.frombuffer(blob, kind, a["count"] * width, doc["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width)
        for primitive in doc["meshes"][0]["primitives"]:
            if not doc["materials"][primitive["material"]]["name"].startswith("W_Steel_Concrete"):
                continue
            p = values(primitive["attributes"]["POSITION"], "<f4", 3) + (origin[0], 0.0, origin[1])
            faces = values(primitive["indices"], {5123: "<u2", 5125: "<u4"}[doc["accessors"][primitive["indices"]]["componentType"]], 1).reshape(-1, 3)
            low = (p[:, 1] < ground(p[:, 0], p[:, 2]) + 0.5)[faces].any(1)
            for corner in ((p[faces[low]][..., [0, 2]] - (west, z0)) / step).reshape(-1, 6).tolist():
                draw.polygon(corner, fill=1, outline=1)
    solid = np.asarray(mask)
    return ndimage.distance_transform_edt(~ndimage.binary_fill_holes(solid)) * step


def main():
    data, plan_folder, terrain, out = sys.argv[1:5]
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    rng = np.random.default_rng(424242)
    p = {k: v for k, v in np.load(os.path.join(plan_folder, "plan.npz")).items()}
    ground = np.load(os.path.join(terrain, "heights.npz"))["drawn"]
    n = ground.shape[0]
    half = (n - 1) // 2
    gz, gx = np.gradient(ndimage.gaussian_filter(ground, 0.8))
    small, mid = noise(ground.shape, 9.0, rng, 2), noise(ground.shape, 34.0, rng, 3)
    lists = {}

    def at(layer, x, z):
        """A layer's value at points (x east, z south), nearest cell."""
        return layer[np.clip((z + half + 0.5).astype(int), 0, n - 1), np.clip((x + half + 0.5).astype(int), 0, n - 1)]

    def linear(layer, x, z):
        return ndimage.map_coordinates(layer, [z + half, x + half], order=1, mode="nearest")

    def add(name, x, z, scale, sink=0.0, tint=None, upright=False):
        keep = (np.abs(x) < half - 2) & (np.abs(z) < half - 2)
        x, z, scale = x[keep], z[keep], np.broadcast_to(scale, keep.shape)[keep]
        nx, nz = (-linear(gx, x, z), -linear(gz, x, z)) if not upright else (np.zeros(len(x)), np.zeros(len(x)))
        t = np.clip(at(p["wet"], x, z), 0, 1) if tint is None else np.broadcast_to(tint, keep.shape)[keep]
        rows = np.stack([x, linear(ground, x, z) - sink * scale, z, rng.uniform(0, 360, len(x)), scale, nx, nz, t, rng.random(len(x))], 1).astype(np.float32)
        lists[name] = np.concatenate([lists[name], rows]) if name in lists else rows

    def lattice(step, jitter):
        """Points of a jittered square lattice over the plan."""
        c = np.arange(-half + step, half - step, step)
        x, z = (v.ravel() for v in np.meshgrid(c, c))
        return x + rng.uniform(-jitter, jitter, len(x)) * step, z + rng.uniform(-jitter, jitter, len(z)) * step

    def darts(per_m2, layer):
        """Random points with a density of per_m2 times the layer."""
        count = int(per_m2 * (2 * half) ** 2)
        x, z = rng.uniform(-half, half, count), rng.uniform(-half, half, count)
        keep = rng.random(count) < at(layer, x, z)
        return x[keep], z[keep]

    road = p["road"]
    farm = np.maximum(p["plough"], p["crop"])
    open_ground = (1.0 - smooth(0.25, 0.7, p["bare"])) * (1.0 - smooth(0.2, 0.6, farm)) * (p["creek"] > 2.6)

    # ---- grass: patches two metres wide to 70 m from a road, four-metre ones beyond to 330 m. The scale is the stand's height; the level build keeps a
    # patch as wide as its place (ue.transforms, wide). Tall kinds where it is wet and along the road, which gives its verge the rain that falls on the
    # asphalt; bunchgrass where it is dry, with thin taller grass between, as the sagebrush flats of the valley have it: bare soil hardly shows.
    damp = p["wet"] + 0.06 * smooth(17.0, 4.0, road) + 0.07 * small

    def lay(step, low, high, chance, shrink=1.0, kinds=("grass_tall", "grass_dry", "grass_mown"), between=0.0):
        x, z = lattice(step, 0.2)
        r = linear(road, x, z)
        near = (r > low + 0.5 * at(small, x, z)) & (r < high) & (rng.random(len(x)) < at(open_ground, x, z) * chance)
        lush = at(damp, x, z) > 0.47
        hay = at(p["hay"], x, z) > 0.5
        size = np.clip(at(p["tall"], x, z), 0.42, 1.15) * rng.uniform(0.85, 1.15, len(x)) * shrink
        for name, m in (("grass_tall", near & lush & ~hay), ("grass_dry", near & ~lush & ~hay), ("grass_mown", near & hay)):
            if name in kinds:
                add(name, x[m], z[m], size[m], 0.01)
        if between:
            m = near & ~lush & ~hay & (rng.random(len(x)) < between)
            add("grass_between", x[m], z[m], size[m] * 1.15, 0.01)

    lay(2.0, 3.0, 70.0, 1.0, between=0.62)
    # The strip along the gravel, which the road's crew mows once a summer: short grass that laps over the stones.
    meadow = {name: len(lists[name]) for name in ("grass_tall", "grass_dry")}
    lay(1.3, 2.5, 4.8, 0.92, shrink=0.62, kinds=("grass_tall", "grass_dry"))
    mown_strip = {name: slice(first, len(lists[name])) for name, first in meadow.items()}
    # Last year's stems, flattened by the snow, between the living tufts.
    # On worn ground by the road (a yard's edge, a pull-out) they lie in the dust.
    worn = smooth(0.95, 0.6, p["bare"]) * smooth(0.25, 0.55, p["bare"]) * (1.0 - smooth(0.2, 0.6, farm)) * smooth(9.0, 6.0, road) * (p["creek"] > 2.6)
    x, z = darts(0.30, np.maximum(open_ground * smooth(24.0, 12.0, road) * smooth(0.62, 0.45, damp), 0.8 * worn) * (road > 2.7))
    add("thatch", x, z, rng.uniform(0.9, 1.4, len(x)), 0.0)
    x, z = lattice(4.0, 0.2)
    r, w = at(road, x, z), at(p["wet"], x, z)
    band = (r > 66.0) & (r < 330.0) & (rng.random(len(x)) < at(open_ground, x, z))
    lush = w + 0.07 * at(small, x, z) > 0.47
    size = np.clip(at(p["tall"], x, z), 0.42, 1.15) * rng.uniform(0.9, 1.15, len(x))
    add("grass_far_tall", x[band & lush], z[band & lush], size[band & lush], 0.01)
    add("grass_far_dry", x[band & ~lush], z[band & ~lush], size[band & ~lush], 0.01)

    # What the driver sees of the road's own margins from a hundred metres on, where the two-metre patches are not drawn any more: the four-metre ones again, up to
    # the mown strip, and the strip in patches of 1.6 m. The level build draws these only from 95 m on (dress.py, begin).
    along = (r > 5.0) & (r <= 66.0) & (rng.random(len(x)) < at(open_ground, x, z))
    lush = lush | (at(damp, x, z) > 0.47)
    hay = at(p["hay"], x, z) > 0.5
    add("grass_along_tall", x[along & lush & ~hay], z[along & lush & ~hay], size[along & lush & ~hay], 0.01)
    add("grass_along_dry", x[along & ~lush & ~hay], z[along & ~lush & ~hay], size[along & ~lush & ~hay], 0.01)
    x, z = lattice(1.6, 0.25)
    r = linear(road, x, z)
    strip = (r > 2.6 + 0.5 * at(small, x, z)) & (r < 5.4) & (rng.random(len(x)) < 0.9 * at(open_ground, x, z))
    size = np.clip(at(p["tall"], x, z), 0.42, 1.15) * rng.uniform(0.85, 1.15, len(x)) * 0.66
    lush = at(damp, x, z) > 0.47
    add("strip_along_tall", x[strip & lush], z[strip & lush], size[strip & lush], 0.01)
    add("strip_along_dry", x[strip & ~lush], z[strip & ~lush], size[strip & ~lush], 0.01)

    # ---- the verge: clumps in the gravel's outer half and along the asphalt's edge, thicker further out
    verge = np.where((road > 0.15) & (road < 7.0), 0.05 + 0.95 * smooth(1.5, 3.6, road + 0.35 * small), 0.0) * (1.0 - 0.7 * smooth(4.0, 7.0, road)) * smooth(-0.9, 0.7, small + 0.4 * mid)
    verge = np.maximum(verge, 0.75 * worn * (road > 2.5))
    x, z = darts(1.6, verge)
    add("verge_clump", x, z, rng.uniform(0.6, 1.25, len(x)) * (0.55 + 0.45 * smooth(0.8, 3.2, at(road, x, z))), 0.01)

    # ---- flowers: drifts to 90 m from a road, single plants
    within = smooth(95.0, 45.0, road)
    for name, density in (("balsamroot", 0.35), ("lupine", 0.75), ("geranium_yarrow", 0.55), ("paintbrush_buckwheat", 0.45)):
        x, z = darts(density, p[name] * within)
        add("flower_" + name, x, z, rng.uniform(0.75, 1.2, len(x)), 0.005)

    # Where the game always had a bed of flowers by the road a dense drift of all four kinds grows, thinning out at its edge.
    for bed in (q for q in json.load(open(os.path.join(data, "world.json")))["props"] if q["kind"] == "Flowers"):
        for name, density in (("balsamroot", 0.45), ("lupine", 1.3), ("geranium_yarrow", 1.1), ("paintbrush_buckwheat", 1.0)):
            reach = 0.85 * max(bed["size"][0], bed["size"][2])
            count = rng.poisson(density * (2 * reach) ** 2)
            dx, dz = rng.uniform(-reach, reach, count), rng.uniform(-reach, reach, count)
            x, z = bed["position"][0] + dx, -bed["position"][2] + dz
            keep = (rng.random(count) < smooth(reach, 0.35 * reach, np.hypot(dx, dz * 1.3) + 0.9 * at(small, x, z))) & (at(road, x, z) > 3.2)
            add("flower_" + name, x[keep], z[keep], rng.uniform(0.75, 1.2, int(keep.sum())), 0.005)

    # ---- sagebrush: to 420 m from a road, thinning; a share of rabbitbrush. Sizes follow the ground: bigger in the hollows.
    x, z = darts(0.62, p["sage"] * (0.30 * smooth(430.0, 200.0, road) + 0.70 * smooth(200.0, 40.0, road)))
    size = np.clip(0.82 + 0.16 * at(mid, x, z) + rng.normal(0, 0.18, len(x)), 0.4, 1.5)
    rabbit = rng.random(len(x)) < 0.07 + 0.10 * smooth(18.0, 6.0, at(road, x, z))
    add("sage", x[~rabbit], z[~rabbit], size[~rabbit], 0.03)
    add("rabbitbrush", x[rabbit], z[rabbit], size[rabbit], 0.03)
    x, z = darts(0.045, p["willow"])
    add("willow", x, z, rng.uniform(0.7, 1.3, len(x)), 0.06, upright=True)

    # ---- under the trees: litter; stones on the dry ground and in the creek
    x, z = darts(0.5, smooth(0.25, 0.8, p["shade"]) * (road > 6.0))
    add("litter", x, z, rng.uniform(0.8, 1.3, len(x)), 0.0)
    stony = smooth(0.42, 0.22, p["wet"]) * smooth(0.6, 2.2, small) * (road > 8.0) * (road < 160.0) * (1.0 - farm) * 0.6 + np.exp(-((p["creek"] - 3.0) / 1.6) ** 2) * 0.8
    x, z = darts(0.02, np.clip(stony, 0, 1))
    add("rock", x, z, np.clip(rng.lognormal(-0.55, 0.5, len(x)), 0.2, 2.2), 0.12)

    # ---- trees: the groves of the plan, the game's own solid trees, and the woods on the hills
    groves = json.load(open(os.path.join(plan_folder, "trees.json")))
    for species in ("cottonwood", "aspen", "conifer"):
        t = [q for q in groves["trees"] if q["species"] == species]
        add("tree_" + species, np.array([q["x"] for q in t]), np.array([-q["z"] for q in t]), np.array([0.30 + 1.0 * q["size"] if species == "cottonwood" else 0.55 + 0.6 * q["size"] for q in t]), 0.10, upright=True)
    s = groves["solid"]
    add("tree_solid", np.array([q["x"] for q in s]), np.array([-q["z"] for q in s]), rng.uniform(0.8, 1.05, len(s)), 0.10, upright=True)

    # Here and there a dead one among the conifers.
    q = lists["tree_conifer"]
    dead = rng.random(len(q)) < 0.045
    lists["tree_conifer"], lists["tree_dead"] = q[~dead], q[dead]

    # The hills' woods: patches of 48 m side by side (conifer_make.py; their trees reach over the border), the kind by the plan's density in the cell, turned by
    # quarters.
    side = 48.0
    c = np.arange(-2952.0, 2953.0, side)
    x, z = (v.ravel() for v in np.meshgrid(c, c))

    def cell(name):
        """The plan's coarse layer averaged over the patches' cells."""
        soft = ndimage.uniform_filter(p["outer_" + name].astype(np.float32), int(side / OUTER_STEP) + 1)
        return ndimage.map_coordinates(soft, [(z + OUTER_HALF) / OUTER_STEP, (x + OUTER_HALF) / OUTER_STEP], order=1, mode="nearest")
    # Dealt over the closed ring of hills and then cleared where it is open towards the mountains (0.98), so that the numbers drawn here and below fall as they always fell.
    wood, up = cell("dealt"), cell("up")
    kept, opened = np.divide(cell("wood"), np.maximum(wood, 1e-3)), cell("open")
    stays = np.where(wood > 1e-3, kept > 0.5, opened < 0.5)
    thin = {}
    aspen = np.divide(cell("wood_aspen") if "outer_wood_aspen" in p else cell("aspen") * wood, np.maximum(wood, 1e-3))
    slope_z, slope_x = np.gradient(ndimage.uniform_filter(p["outer_up"].astype(np.float32), 7), OUTER_STEP)
    lean = [-ndimage.map_coordinates(g, [(z + OUTER_HALF) / OUTER_STEP, (x + OUTER_HALF) / OUTER_STEP], order=1, mode="nearest") for g in (slope_x, slope_z)]
    # Trees stand upright on a slope. Their stems go 1.5 m into the ground, which bridges 3.4 degrees across a patch; it leans by what is steeper only.
    steep = np.hypot(*lean)
    lean = [g * np.maximum(1.0 - np.tan(np.radians(3.4)) / np.maximum(steep, 1e-6), 0.0) for g in lean]
    d = wood + rng.normal(0, 0.05, len(x))
    # No patch reaches within 210 m of a road.
    clear = np.full(len(x), True)
    inside = (np.abs(x) < half) & (np.abs(z) < half)
    clear[inside] = at(road, x[inside], z[inside]) > 210.0
    leafy = (aspen > 0.5) & (d > 0.12)
    for name, m in (("wood_aspen", leafy), ("wood_dense", ~leafy & (d > 0.62)), ("wood_medium", ~leafy & (d > 0.35) & (d <= 0.62)), ("wood_open", ~leafy & (d > 0.12) & (d <= 0.35))):
        m = m & clear
        count = int(m.sum())
        rows = np.stack([x[m], up[m], z[m], 90.0 * rng.integers(0, 4, count), np.ones(count), lean[0][m], lean[1][m], rng.random(count), rng.random(count)], 1).astype(np.float32)
        lists[name] = rows[stays[m]]
        thin[name] = (kept < 0.94)[m][stays[m]] & (opened > 0.02)[m][stays[m]]
    # Where the opening ends a wood its rim stands thinner.
    for thick, thinner in (("wood_medium", "wood_open"), ("wood_dense", "wood_medium")):
        lists[thinner], lists[thick] = np.concatenate([lists[thinner], lists[thick][thin[thick]]]), lists[thick][~thin[thick]]

    # ---- sagebrush beyond four hundred metres: patches of 24 m of it (sage_patch.py), and of 8 m where a road, a field or a yard is too near for those. They lie on the
    # ground's own slope; where a piece of ground is no plane, no patch lies.
    size, first, cells = 8, 8, 273                      # the plan from -1092 m on, 273 cells of 8 m

    def blocks(layer, side):
        """The plan's layer as (rows, columns, side, side) samples."""
        k = cells * size // side
        return layer[first:first + k * side, first:first + k * side].reshape(k, side, k, side).swapaxes(1, 2)

    def plane(side, heights):
        """Every block's height, slopes and how far its ground leaves that plane."""
        h = blocks(heights.astype(np.float64), side)
        o = np.arange(side) - (side - 1) / 2.0
        mean = h.mean((2, 3))
        sx, sz = (h * o).sum((2, 3)) / (side * (o * o).sum()), (h * o[:, None]).sum((2, 3)) / (side * (o * o).sum())
        flat = mean[..., None, None] + sx[..., None, None] * o + sz[..., None, None] * o[:, None]
        return mean, sx, sz, np.abs(h - flat).max((2, 3))

    def kinds(density):
        """1 where a sparse patch lies, 2 where a dense one."""
        return np.where(density > 0.5, 2, np.where(density > 0.16, 1, 0))

    usable = (blocks(p["sage"], size) > 0.08).mean((2, 3)) > 0.86
    usable &= blocks(road, size).min((2, 3)) > 3.2
    cover = blocks(p["sage"], size).mean((2, 3))
    k = cells // 3
    whole = usable.reshape(k, 3, k, 3).all((1, 3))
    laid = {}
    for side, prefix in ((24, "sage_afar_"), (8, "sage_afar_small_")):
        # Where a patch lies is decided on the closed ring's ground, for the shared numbers' sake; it lies on the ground as it is.
        off = plane(side, ground + p["cleared"])[3]
        mean, sx, sz, _ = plane(side, ground)
        if side == 24:
            whole &= off < 0.5
            keep, density = whole, cover.reshape(k, 3, k, 3).mean((1, 3))
        else:
            keep, density = usable & ~np.repeat(np.repeat(whole, 3, 0), 3, 1) & (off < 0.4), cover
        what = np.where(keep, kinds(density + rng.normal(0, 0.06, density.shape)), 0)
        at_z, at_x = (-half + first + side * (g + 0.5) - 0.5 for g in np.indices(what.shape))
        for i, kind in ((1, "open"), (2, "dense")):
            laid.setdefault(prefix + kind, []).append(np.stack([v[what == i] for v in (at_x, mean, at_z, sx, sz)], 1))
    # The same over the hills, in the clearings between their woods.
    c = np.arange(-3036.0, 3037.0, 24.0)
    x, z = (v.ravel() for v in np.meshgrid(c, c))
    beyond = (np.abs(x) > 1104.0) | (np.abs(z) > 1104.0)
    x, z = x[beyond], z[beyond]

    def outer(layer, soft):
        return ndimage.map_coordinates(ndimage.uniform_filter(layer.astype(np.float32), soft), [(z + OUTER_HALF) / OUTER_STEP, (x + OUTER_HALF) / OUTER_STEP], order=1, mode="nearest")
    tufts = smooth(-0.9, 0.9, outer(p["outer_patch"], 3) - 0.5 * outer(p["outer_fine"], 3))
    brush = tufts * smooth(0.40, 0.16, outer(p["outer_dealt"], 5))
    what = kinds(brush + rng.normal(0, 0.10, len(x)))
    rise = np.gradient(ndimage.uniform_filter(p["outer_up"].astype(np.float32), 5), OUTER_STEP)
    high = outer(p["outer_up"], 3)
    for i, kind in ((1, "open"), (2, "dense")):
        m = what == i
        laid["sage_afar_" + kind].append(np.stack([x[m], high[m], z[m], outer(rise[1], 1)[m], outer(rise[0], 1)[m]], 1))
    for name, parts in laid.items():
        q = np.concatenate(parts)
        lists[name] = np.stack([q[:, 0], q[:, 1], q[:, 2], 90.0 * rng.integers(0, 4, len(q)), np.ones(len(q)), -q[:, 3], -q[:, 4], rng.random(len(q)), rng.random(len(q))], 1).astype(np.float32)

    # On the open plain the sagebrush goes on where the woods stood, thinning out where its bushes cannot be told from the ground's colour any more. From a generator of its own.
    plains = np.random.default_rng(9821)
    goes_on = (outer(p["outer_open"], 1) > 0.6) & (what == 0) & (plains.random(len(x)) < smooth(2100.0, 1500.0, np.hypot(x, z)))
    more = kinds(0.75 * tufts * smooth(0.40, 0.16, outer(p["outer_wood"], 5)) + plains.normal(0, 0.10, len(x)))
    for i, kind in ((1, "open"), (2, "dense")):
        m, q = goes_on & (more == i), lists["sage_afar_" + kind]
        count = int(m.sum())
        there = ndimage.map_coordinates(p["outer_open"], [(q[:, 2] + OUTER_HALF) / OUTER_STEP, (q[:, 0] + OUTER_HALF) / OUTER_STEP], order=1, mode="nearest") > 0.6
        gone = there & (np.hypot(q[:, 0], q[:, 2]) > 2000.0)
        rows = np.stack([x[m], high[m], z[m], 90.0 * plains.integers(0, 4, count), np.ones(count), -outer(rise[1], 1)[m], -outer(rise[0], 1)[m], plains.random(count), plains.random(count)], 1)
        lists["sage_afar_" + kind] = np.concatenate([q[~gone], rows.astype(np.float32)])
        print(f"scatter: on the open plain {count} more patches of {kind} sagebrush, {int(gone.sum())} fewer")

    # A grove of five stood there with one tree four times, drawn by chance: every cottonwood now takes the model whose nearest other tree is farthest from it.
    # The fifth is a column, as they grow in a row or a grove: it does not stand alone in the open.
    both = np.concatenate([lists["tree_solid"], lists["tree_cottonwood"]])
    apart = np.hypot(both[:, None, 0] - both[None, :, 0], both[:, None, 2] - both[None, :, 2]) + np.diag(np.full(len(both), 1e6))
    alone = apart.min(1) > 18.0
    model = np.arange(len(both)) % COTTONWOODS
    for _ in range(6):
        for i in range(len(both)):
            nearest = [np.where(model == k, apart[i], 1e6).min() if k != 4 or not alone[i] else -1.0 for k in range(COTTONWOODS)]
            if max(nearest) > nearest[model[i]] + 0.5:
                model[i] = int(np.argmax(nearest))
    both[:, 8] = (model + 0.5) / COTTONWOODS
    lists["tree_solid"], lists["tree_cottonwood"] = both[:len(lists["tree_solid"])], both[len(lists["tree_solid"]):]

    # The ground between the loop's feet and under the drawbridge's raised leaves. The plan counts all of the track as road, also where it hangs metres above the grass, and so nothing
    # was sown under it. What stands there now keeps clear of every piece of the track that lies low, and of the concrete. This comes last, so that everything before it falls where it always fell.
    world = json.load(open(os.path.join(data, "world.json")))["frames"]
    column = {name: i for i, name in enumerate(world["columns"])}
    track = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(column))
    home = os.path.dirname(os.path.abspath(data))      # Import/World, wherever the tables go
    steel = os.path.join(home, "Steel")
    for kinds_there, files, origin in ((("Loop",), ("SM_Loop_Ground", "SM_Loop_Guys"), (35.73, 442.87)),
                                       (("RampUp", "Gap", "RampDown"), [f"SM_Drawbridge_{side}_{part}" for side in ("Near", "Far") for part in ("Abutment", "Pier", "Heel", "Tower")], (238.56, 337.47))):
        hung = track[np.isin(track[:, column["kind"]].astype(int), [world["kind"].index(k) for k in kinds_there])]
        west, east, south, north = hung[:, column["x"]].min() - 10.0, hung[:, column["x"]].max() + 10.0, -hung[:, column["z"]].max() - 10.0, -hung[:, column["z"]].min() + 10.0
        over = track[(track[:, column["x"]] > west - 20.0) & (track[:, column["x"]] < east + 20.0) & (-track[:, column["z"]] > south - 20.0) & (-track[:, column["z"]] < north + 20.0)]
        # Lower than 0.7 m over the ground nothing of it may be grown through.
        deck = over[:, column["y"]] - linear(ground, over[:, column["x"]], -over[:, column["z"]])
        cast = concrete(steel, files, origin, (west, south, east, north), lambda x, z: linear(ground, x, z))
        for name, per_m2, least, most, sink, room in (("verge_clump", 0.85, 0.5, 1.1, 0.01, 0.12), ("thatch", 0.20, 0.9, 1.4, 0.0, 0.3), ("grass_between", 0.26, 0.42, 0.75, 0.01, 0.9), ("rock", 0.05, 0.15, 0.5, 0.12, 0.15)):
            count = int(per_m2 * (east - west) * (north - south))
            x, z = rng.uniform(west, east, count), rng.uniform(south, north, count)
            aside = np.hypot(x[:, None] - over[None, :, column["x"]], z[:, None] + over[None, :, column["z"]]) - over[None, :, column["halfWidth"]]
            # Only where nothing was sown: the plan's own distance to the road is small there. In the shade under the deck, where no rain falls either, less comes up.
            keep = (aside[:, deck < 0.7].min(1) > (3.0 if name == "grass_between" else 0.5)) & (at(road, x, z) < 4.0) & (rng.random(count) < 0.35 + 0.65 * smooth(-0.6, 0.8, at(small, x, z)))
            keep &= cast[((z - south) / 0.1).astype(int), ((x - west) / 0.1).astype(int)] > room
            keep &= rng.random(count) < (1.0 if name == "rock" else np.where(aside[:, (deck >= 0.7) & (deck < 6.0)].min(1) < -1.0, 0.45, 1.0))
            add(name, x[keep], z[keep], rng.uniform(least, most, int(keep.sum())), sink)

    # Aspens of a grove are stems of one root: round every grown one its suckers come up, so that a grove ends in leaves down to the flowers and not in a row of poles one looks through. Round
    # a cottonwood that stands alone there is brush, its own and willow. The numbers come from a generator of their own: with the shared one nothing in the world would keep its place.
    own = np.random.default_rng(9512)

    def brood(name, trees, chances, near, far, least, most, sink):
        """Small plants of a class round the feet of trees: chances of 0, 1, 2 ... of them, metres from the foot, scales. None within 13 m of a road, on a field or in the creek."""
        feet = np.repeat(trees, own.choice(len(chances), len(trees), p=chances), 0).astype(np.float64)
        way, away = own.uniform(0, 2 * np.pi, len(feet)), own.uniform(near, far, len(feet))
        x, z, scale = feet[:, 0] + away * np.sin(way), feet[:, 2] + away * np.cos(way), own.uniform(least, most, len(feet))
        turn, chance = own.uniform(0, 360, len(feet)), own.random(len(feet))
        rows = np.stack([x, linear(ground, x, z) - sink * scale, z, turn, scale, 0.0 * x, 0.0 * x, np.clip(at(p["wet"], x, z), 0, 1), chance], 1).astype(np.float32)
        keep = (linear(road, x, z) > 13.0) & (at(farm, x, z) < 0.2) & (at(p["bare"], x, z) < 0.5) & (at(p["creek"], x, z) > 2.6)
        lists[name] = np.concatenate([lists[name], rows[keep]])
        return int(keep.sum())

    stems = lists["tree_aspen"]
    # Below a scale of 0.72 the level build draws the sapling meshes, 1.6 times as large (dress.py, small): these stand 1.2 to 4.5 m high.
    suckers = brood("tree_aspen", stems[stems[:, 4] >= 0.72], (0.0, 0.25, 0.50, 0.25), 1.0, 4.0, 0.35, 0.70, 0.05)
    brush = brood("willow", both[apart.min(1) > 12.0], (0.10, 0.15, 0.30, 0.30, 0.15), 0.9, 2.8, 0.35, 0.70, 0.06)
    print(f"scatter: {suckers} suckers round the aspens, {brush} bushes round the lone cottonwoods")

    # The banked bend's slopes, which the driver sees face on: the grass creeps in from the slope's far edge, single tufts and straw stand on it, in groups with bare rills between. The verge
    # above counts metres on the level and leaves these slopes nearly bare. Sown along the road's own frames, metres measured on the slope, with a generator of their own.
    bend = np.random.default_rng(9526)
    banked = track[track[:, column["kind"]].astype(int) == world["kind"].index("BankedCurve")].astype(np.float64)
    lean = np.hypot(banked[:, column["nx"]], banked[:, column["nz"]]) / banked[:, column["ny"]]
    for name, per_m2, least, most, sink, near_edge in (("verge_clump", 5.2, 0.60, 1.45, 0.01, 0.55), ("thatch", 0.55, 0.45, 0.90, 0.0, 1.2)):
        for side in (-1.0, 1.0):
            f = banked[np.repeat(np.arange(len(banked)), bend.poisson(per_m2 * (4.6 - near_edge), len(banked)))]
            far, on = bend.uniform(near_edge, 4.6, len(f)), bend.random(len(f))
            slope = np.hypot(f[:, column["nx"]], f[:, column["nz"]]) / f[:, column["ny"]]
            x, z = (f[:, column[a]] + on * f[:, column["t" + a]] + side * (f[:, column["halfWidth"]] + far) * f[:, column["l" + a]] for a in "xz")
            z = -z
            group = smooth(-0.35, 1.0, at(small, x, z) + 0.45 * at(mid, x, z) + 0.9 * smooth(1.9, 3.8, far))
            keep = bend.random(len(f)) < smooth(0.12, 0.32, slope) * group * (0.24 + 0.76 * smooth(1.2, 3.2, far))
            x, z, far = x[keep], z[keep], far[keep]
            size = bend.uniform(least, most, len(x)) * (0.70 + 0.30 * smooth(0.8, 2.6, far))
            rows = [x, linear(ground, x, z) - sink * size, z, bend.uniform(0, 360, len(x)), size, -linear(gx, x, z), -linear(gz, x, z), np.clip(at(p["wet"], x, z), 0, 1), bend.random(len(x))]
            lists[name] = np.concatenate([lists[name], np.stack(rows, 1).astype(np.float32)])

    # What makes a dry meadow look grown and not sown, all of it from a generator of its own.
    wild = np.random.default_rng(9603)

    def fresh(x, z, scale, sink, variant=None):
        """Rows for plants at x, z that lie on the ground's slope."""
        chance = wild.random(len(x)) if variant is None else variant
        return np.stack([x, linear(ground, x, z) - sink * scale, z, wild.uniform(0, 360, len(x)), scale, -linear(gx, x, z), -linear(gz, x, z), np.clip(at(p["wet"], x, z), 0, 1), chance], 1).astype(np.float32)

    # The strip's patches overlap two and a half times: with every one of them it was a closed mat from the gravel to the fence. The mower and the salt leave bare places, a few metres long.
    worn_strip = noise(ground.shape, 5.0, wild, 2)
    for name, rows in mown_strip.items():
        q = lists[name][rows]
        keep = wild.random(len(q)) < 0.40 + 0.55 * smooth(-0.7, 0.7, linear(worn_strip, q[:, 0].astype(np.float64), q[:, 2].astype(np.float64)))
        lists[name] = np.concatenate([lists[name][:rows.start], q[keep], lists[name][rows.stop:]])

    # Sagebrush seeds itself a step from the old plant, and runs along the lines where the snow lies longest: mats and strings of bushes grown into each other with bare lanes between, not one
    # cushion beside the next. Nearly as many bushes as were strewn above, which said how many there are in which country.
    old = lists["sage"].astype(np.float64)
    along, over = np.cos(np.radians(35.0)), np.sin(np.radians(35.0))
    grain = noise((1024, 1024), 24.0, wild, 3)
    lines = ndimage.map_coordinates(grain, [((-old[:, 0] * over + old[:, 2] * along) * 4.0) % 1024, ((old[:, 0] * along + old[:, 2] * over) * 0.9) % 1024], order=1, mode="wrap")
    mats = 0.75 * linear(noise(ground.shape, 10.0, wild, 3), old[:, 0], old[:, 2]) + 0.60 * lines
    stay = wild.random(len(old)) < smooth(-0.55, 0.10, mats)
    seedling = ~stay & (wild.random(len(old)) < 0.16)
    mother = np.repeat(np.flatnonzero(stay), wild.choice(3, int(stay.sum()), p=(0.42, 0.40, 0.18)) * (mats[stay] > 0.0))
    way, size = wild.uniform(0, 2 * np.pi, len(mother)), np.clip(old[mother, 4] * wild.uniform(0.50, 1.08, len(mother)), 0.3, 1.5)
    away = wild.uniform(0.34, 0.62, len(mother)) * (old[mother, 4] + size)
    x, z = old[mother, 0] + away * np.cos(way), old[mother, 2] + away * np.sin(way)
    near_road = linear(road, x, z)
    room = (near_road > 3.6) & (at(p["sage"], x, z) > 0.04) & (at(p["bare"], x, z) < 0.5) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
    grown = np.concatenate([old[stay][:, [0, 2, 4]], np.stack([x, z, size], 1)[room]])
    # Files a to f are whole plants, g and h (woody_plants.py) old ones with a dead side: one bush in nine, the bigger ones rather.
    aged = wild.random(len(grown)) < 0.02 + 0.14 * smooth(0.6, 1.1, grown[:, 2])
    model = np.where(aged, wild.integers(6, 8, len(grown)), wild.integers(0, 6, len(grown)))
    small = old[seedling]
    lists["sage"] = np.concatenate([fresh(grown[:, 0], grown[:, 1], grown[:, 2] * np.where(aged, 1.12, 1.0), 0.03, (model + 0.5) / 8.0),
                                    fresh(small[:, 0], small[:, 2], wild.uniform(0.34, 0.75, len(small)), 0.02, np.full(len(small), 5.5 / 8.0))])
    print(f"scatter: sage {len(old)} strewn, {int(stay.sum())} stay, {int(room.sum())} beside them, {len(small)} seedlings, {int(aged.sum())} with a dead side")

    # Clover, mustard, ripe wheatgrass and last year's stalks in colonies out in the meadow, to fifty metres from a road.
    count = int(0.55 * (2 * half) ** 2)
    x, z = wild.uniform(-half + 3, half - 3, count), wild.uniform(-half + 3, half - 3, count)
    colony = smooth(0.35, 1.7, linear(noise(ground.shape, 14.0, wild, 3), x, z))
    keep = wild.random(count) < colony * at(open_ground, x, z) * smooth(52.0, 30.0, at(road, x, z)) * (at(road, x, z) > 4.5) * (at(p["hay"], x, z) < 0.5)
    kind = smooth(-0.5, 0.5, linear(noise(ground.shape, 22.0, wild, 2), x, z))                       # a colony is mostly one kind
    lists["weeds"] = fresh(x[keep], z[keep], wild.uniform(0.8, 1.35, int(keep.sum())), 0.01, np.clip(kind[keep] + wild.normal(0, 0.10, int(keep.sum())), 0.0, 0.999))

    # Dead wood under the trees: limbs a car runs over, and stumps, which hold it as a tree does (dress.py).
    trees = np.concatenate([lists[name] for name in ("tree_conifer", "tree_cottonwood", "tree_dead", "tree_aspen")]).astype(np.float64)
    trees = trees[trees[:, 4] >= 0.72]
    for name, share, near, far, least, most, sink, off_road in (("limb", 0.55, 0.6, 4.2, 0.17, 0.36, 0.05, 7.5), ("stump", 0.035, 1.6, 5.0, 0.7, 1.15, 0.03, 13.5)):
        feet = trees[wild.random(len(trees)) < share]
        way, away = wild.uniform(0, 2 * np.pi, len(feet)), wild.uniform(near, far, len(feet))
        x, z = feet[:, 0] + away * np.cos(way), feet[:, 2] + away * np.sin(way)
        keep = (np.abs(x) < half - 3) & (np.abs(z) < half - 3)
        keep &= (linear(road, x, z) > off_road) & (at(farm, x, z) < 0.2) & (at(p["bare"], x, z) < 0.5) & (at(p["creek"], x, z) > 2.6)
        lists[name] = fresh(x[keep], z[keep], wild.uniform(least, most, int(keep.sum())), sink)

    # Conifers as they stand along the valley's roads: broad lodgepole pines, closed down to the ground, a kind to a stand but of every age, with a sister close by and their young at their feet;
    # spruces rather where it is moist, few of them tall. The plan says where they stand; the rest comes from a generator of its own, last of all, so that nothing else moves.
    firs = np.random.default_rng(9607)
    # The files in the order of their names (dress.py, tree_conifer): kind, height and width in metres. Of the young ones, a is a fir, b and d are pines, c a spruce.
    models = (("fir", 15.0, 5.2), ("fir", 9.2, 3.6), ("pine", 13.4, 7.0), ("pine", 10.2, 5.0), ("pine", 8.0, 4.4), ("pine", 11.6, 5.4), ("spruce", 17.0, 6.6), ("spruce", 23.8, 6.4), ("spruce", 10.6, 5.0))
    q = lists["tree_conifer"].astype(np.float64)
    stand = linear(noise(ground.shape, 26.0, firs, 2), q[:, 0], q[:, 2]) + 1.2 * q[:, 7] + firs.normal(0, 0.25, len(q))
    kind = np.where(stand > np.quantile(stand, 0.76), "spruce", np.where(stand < np.quantile(stand, 0.11), "fir", "pine"))

    def grown(kinds, high):
        """The model for a kind and a height in metres, and the scale that gives it this height; never below the 0.74 where the level build changes to the young ones."""
        one = firs.random(len(high))
        # Four pines share the heights between them, or one of them is known again in every row.
        pine = np.select([high > 12.0, high > 9.0], [np.select([one < 0.48, one < 0.84], [2, 5], 3), np.select([one < 0.38, one < 0.72, one < 0.88], [5, 3, 2], 4)], np.select([one < 0.55, one < 0.80], [4, 3], 5))
        model = np.select([kinds == "fir", kinds == "pine"], [np.where(high > 11.5, 0, 1), pine], np.where((high > 18.0) & (one < 0.6), 7, np.where(high > 12.5, 6, 8)))
        return model, np.clip(high / np.array([m[1] for m in models])[model], 0.74, 1.62)

    def rows_of(x, z, model, scale, count):
        return np.stack([x, linear(ground, x, z) - 0.10 * scale, z, firs.uniform(0, 360, len(x)), scale, 0.0 * x, 0.0 * x, np.clip(at(p["wet"], x, z), 0, 1), (model + 0.5) / count], 1).astype(np.float32)

    def beside(mothers, near, far, off_road):
        """Places near to far metres from the feet of trees, and whose they are."""
        way, away = firs.uniform(0, 2 * np.pi, len(mothers)), firs.uniform(near, far, len(mothers))
        x, z = q[mothers, 0] + away * np.sin(way), q[mothers, 2] + away * np.cos(way)
        keep = (np.abs(x) < half - 3) & (np.abs(z) < half - 3)
        keep &= (linear(road, x, z) > off_road) & (at(farm, x, z) < 0.2) & (at(p["bare"], x, z) < 0.5) & (at(p["creek"], x, z) > 2.6)
        return x[keep], z[keep], mothers[keep]

    vigour = np.clip((q[:, 4] - 0.55) / 0.6 + firs.normal(0, 0.24, len(q)) - 0.04, 0, 1)
    high = np.select([kind == "pine", kind == "fir"], [7.0 + 10.5 * vigour, 6.5 + 9.5 * vigour], 7.5 + 14.5 * vigour)
    # A wood is lowest at its edge: no spire of twenty metres stands right by the road, and every crown leaves the road's edge two and a half metres free.
    away = linear(road, q[:, 0], q[:, 2])
    high = np.minimum(high, 9.5 + 0.16 * away)
    model, scale = grown(kind, high)
    scale = np.maximum(np.minimum(scale, (away - 2.5) / (0.60 * np.array([m[2] for m in models])[model])), 0.74)
    old = rows_of(q[:, 0], q[:, 2], model, scale, len(models))
    old[:, 3] = lists["tree_conifer"][:, 3]
    x, z, mother = beside(np.flatnonzero(firs.random(len(q)) < 0.42), 1.3, 2.8, 13.0)
    sisters = rows_of(x, z, *grown(kind[mother], high[mother] * firs.uniform(0.45, 0.85, len(mother))), len(models))
    x, z, mother = beside(np.repeat(np.arange(len(q)), firs.choice(4, len(q), p=(0.15, 0.30, 0.35, 0.20))), 0.9, 3.4, 9.0)
    young = np.where(kind[mother] == "fir", 0, np.where(kind[mother] == "spruce", 2, np.where(firs.random(len(mother)) < 0.5, 1, 3)))
    lists["tree_conifer"] = np.concatenate([old, sisters, rows_of(x, z, young, firs.uniform(0.32, 0.70, len(x)), 4)])
    print(f"scatter: conifers, {len(old)} in their places, {len(sisters)} sisters, {len(x)} young")

    # One grown aspen in twenty has begun to die: half bare (dress.py, woody_aspen_f) or all but bare (_g). Every other keeps the model it had of the five; the suckers' numbers stay.
    q = lists["tree_aspen"]
    ill = np.random.default_rng(9701).random(len(q))
    kinds = np.select([ill < 0.03, ill < 0.05], [5, 6], np.minimum((q[:, 8] * 5).astype(int), 4))
    lists["tree_aspen"][:, 8] = np.where(q[:, 4] >= 0.72, (kinds + 0.5) / 7.0, q[:, 8])

    # Felled towards the mountains (plan.py, KERNELS): dealt like every other tree, for the shared numbers' sake, and only now left out, with their suckers, sisters and what lies under them.
    left_out = 0
    for name in ("tree_cottonwood", "tree_aspen", "tree_conifer", "tree_dead", "litter", "limb", "stump"):
        q = lists[name]
        stands = linear(p["felled"], q[:, 0], q[:, 2]) < 0.5
        left_out, lists[name] = left_out + int((~stands).sum()), q[stands]
    print(f"scatter: {left_out} trees, limbs and leaves left out where the groves are felled")

    # A grove of aspens is one root that spreads: the old stems stand in its middle, the young ones at its rim, in leaf down to the grass, and from outside it is a dome in which hardly a stem is
    # seen. With all of them equally high up to the rim it was a row of white posts under ball crowns (until 0.97). Every stem stays where it stands; how deep in the wood that is says how high it
    # may be, conifers counted as wood. Only now, for suckers, limbs and stumps above were dealt out by the old sizes; from a generator of its own.
    clone = np.random.default_rng(9823)
    q = lists["tree_aspen"]
    grown_up = np.flatnonzero(q[:, 4] >= 0.72)
    stems = np.concatenate([q[grown_up][:, [0, 2]], lists["tree_conifer"][lists["tree_conifer"][:, 4] >= 0.72][:, [0, 2]]]).astype(np.float64)
    free = np.ones(ground.shape, bool)
    free[np.round(stems[:, 1] + half).astype(int), np.round(stems[:, 0] + half).astype(int)] = False
    room = 7.5                                                   # half the widest gap between two stems that is still wood, metres
    within = ndimage.distance_transform_edt(ndimage.distance_transform_edt(free) < room)
    deep = linear(within, q[grown_up, 0], q[grown_up, 2]) - room
    company = np.array([len(near) for near in cKDTree(stems).query_ball_point(q[grown_up][:, [0, 2]].astype(np.float64), 9.0)]) - 1
    # The files a to g and the three saplings (drawn 1.6 times as large, dress.py), metres. a, c, f and g are bare up to the middle: the ring behind the rim is made of the others.
    whole, sapling = np.array([14.0, 12.1, 14.5, 9.9, 8.6, 13.0, 11.2]), 1.6 * np.array([1.9, 3.0, 4.2])
    kind = np.minimum((q[grown_up, 8] * 7).astype(int), 6)
    high = whole[kind] * q[grown_up, 4]
    may = 3.4 + 1.15 * np.maximum(deep, 0.0) + clone.normal(0, 0.7, len(deep))
    lower = (company >= 3) & (may < high) & (clone.random(len(deep)) > 0.06)          # one in sixteen is an old one at the rim, as in every grove
    ring = lower & (may >= 5.8)
    leafy = np.array([1, 3, 4])
    fits = np.abs(np.log(may[:, None] / whole[leafy] / 0.82)) + clone.uniform(0.0, 0.25, (len(deep), 3))
    which = leafy[fits.argmin(1)]
    q[grown_up[ring], 4] = np.clip(may / whole[which], 0.72, 1.1)[ring]
    q[grown_up[ring], 8] = ((which + 0.5) / 7.0)[ring]
    rim = lower & ~ring
    young = np.where(may < 3.3, 1, 2)
    q[grown_up[rim], 4] = np.clip(may / sapling[young], 0.50, 0.715)[rim]
    q[grown_up[rim], 8] = ((young + 0.5) / 3.0)[rim]
    # And its suckers come up outside the rim, three to five to a stem.
    slope_out = [-linear(g, q[grown_up, 0], q[grown_up, 2]) for g in np.gradient(ndimage.gaussian_filter(within, 1.5))]
    feet = np.repeat(np.flatnonzero((company >= 3) & (deep < 1.6)), 5)
    feet = feet[clone.random(len(feet)) < 0.8]
    way, away = np.arctan2(slope_out[1], slope_out[0])[feet] + clone.normal(0, 0.9, len(feet)), clone.uniform(0.7, 3.4, len(feet))
    x, z = q[grown_up[feet], 0] + away * np.sin(way), q[grown_up[feet], 2] + away * np.cos(way)
    size = clone.uniform(0.50, 0.71, len(feet)) * np.clip(1.15 - 0.10 * away, 0.7, 1.0)
    keep = (linear(road, x, z) > 7.5) & (at(farm, x, z) < 0.2) & (at(p["bare"], x, z) < 0.5) & (at(p["creek"], x, z) > 2.6)
    rows = np.stack([x, linear(ground, x, z) - 0.05 * size, z, clone.uniform(0, 360, len(x)), size, 0.0 * x, 0.0 * x, np.clip(at(p["wet"], x, z), 0, 1), clone.choice([0.17, 0.5, 0.83], len(x), p=(0.2, 0.4, 0.4))], 1)
    lists["tree_aspen"] = np.concatenate([q, rows[keep].astype(np.float32)])
    print(f"scatter: of {len(deep)} grown aspens {int(rim.sum())} stand low at a grove's rim, {int(ring.sum())} in the ring behind it, {int((~lower).sum())} as they were; {int(keep.sum())} suckers outside")

    # ---- The gravel beside the asphalt. Bare for two and a half metres all round the circuit it was the ribbon of a model railway; on a real road seedlings come up to the lip, in colonies, and the
    # meadow's edge wanders by metres. Everything from here on draws from generators of its own.
    edge = np.random.default_rng(9701)

    def rows_at(x, z, scale, sink, variant, source, lean=None):
        """Rows for plants that lie on the ground's slope, or lean as they are told to."""
        nx, nz = (-linear(gx, x, z), -linear(gz, x, z)) if lean is None else lean
        return np.stack([x, linear(ground, x, z) - sink * scale, z, source.uniform(0, 360, len(x)), scale, nx, nz, np.clip(at(p["wet"], x, z), 0, 1), variant], 1).astype(np.float32)

    def join(name, rows):
        lists[name] = np.concatenate([lists[name], rows]) if name in lists else rows

    def growth(x, z):
        """Over 1 a colony stands up to the asphalt's lip, under -1 the gravel lies bare farther out than usual: a formula of the place alone, so that the shoulder's picture can follow it."""
        return np.sin(0.231 * x + 0.118 * z + 1.3) + 0.8 * np.sin(-0.137 * x + 0.262 * z + 4.1) + 0.7 * np.sin(0.071 * x - 0.049 * z + 0.4) + 0.45 * np.sin(0.43 * x + 0.31 * z + 2.2)
    middle = np.stack([track[:, column["x"]], -track[:, column["z"]]], 1).astype(np.float64)
    hangs = track[:, column["y"]] - linear(ground, middle[:, 0], middle[:, 1])
    lying = track[hangs < 0.7].astype(np.float64)
    asphalt = cKDTree(middle[hangs < 0.7])
    shoulder = Shoulder(home, lying, column)

    def off_asphalt(x, z):
        """Metres to the edge of the nearest asphalt that lies on the ground, good to two centimetres; the plan's own distance has cells of a metre."""
        away, nearest = asphalt.query(np.stack([x, z], 1), k=6)
        return (away - lying[nearest, column["halfWidth"]]).min(1)
    # Not on the banked bend, whose slopes are sown above, nor where the road leaves the ground.
    kerb = track[(hangs < 0.16) & ~np.isin(track[:, column["kind"]].astype(int), [world["kind"].index(k) for k in ("BankedCurve", "Loop", "RampUp", "Gap", "RampDown")])].astype(np.float64)

    def beside(per_metre, low, high):
        """Places along both edges of the asphalt, so many to a metre of either, low to high metres from it; none in a drive, on a field or in the creek."""
        f = kerb[np.repeat(np.arange(len(kerb)), edge.poisson(2.0 * per_metre, len(kerb)))]
        side, far, on = edge.choice((-1.0, 1.0), len(f)), edge.uniform(low, high, len(f)), edge.uniform(-0.5, 0.5, len(f))
        x, z = (f[:, column[a]] + on * f[:, column["t" + a]] + side * (f[:, column["halfWidth"]] + far) * f[:, column["l" + a]] for a in "xz")
        x, z = x, -z
        free = (at(p["bare"], x, z) < 0.35) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
        return x[free], z[free], off_asphalt(x[free], z[free])
    groups, sorts = noise(ground.shape, 2.8, edge, 2), noise(ground.shape, 6.0, edge, 2)
    # Seedlings by the colony, mostly of one kind: plantain, dandelion, sheep sorrel, bluegrass, cheatgrass, dry tufts (dress.py, "seedling"), with how far their leaves reach. They leave the
    # wheels' lane between the lip and the outer half thinner. No leaf lies on the road.
    shares, reach = np.cumsum((0.10, 0.12, 0.13, 0.27, 0.23, 0.15)), np.array((0.24, 0.22, 0.18, 0.17, 0.18, 0.25))
    for per_metre, low, high, least, most in ((32.0, 0.05, 2.8, 0.40, 1.00), (8.0, 0.03, 0.30, 0.24, 0.55)):
        x, z, away = beside(per_metre, low, high)
        colony = smooth(-0.10, 1.00, growth(x, z))
        lane = 0.45 + 0.55 * np.maximum(smooth(0.45, 0.15, away), smooth(0.9, 1.7, away))
        keep = edge.random(len(x)) < np.maximum(colony * (0.12 + 0.88 * smooth(-0.35, 0.9, linear(groups, x, z))), 0.012) * lane
        sort = np.minimum((1.0 / (1.0 + np.exp(-1.9 * linear(sorts, x, z) + edge.normal(0, 0.9, len(x)))))[:, None] > shares, True).sum(1).clip(0, 5)
        scale = edge.uniform(least, most, len(x)) * (0.72 + 0.28 * smooth(0.2, 1.4, away))
        keep &= away > 0.02 + 0.75 * reach[sort] * scale
        join("seedling", rows_at(x[keep], z[keep], scale[keep], 0.01, (sort[keep] + 0.5) / 6.0, edge))
    # Grown tufts among them, and the meadow's closed edge, which comes in to them: patches of the low grass, none nearer than its own half width.
    x, z, away = beside(9.0, 0.12, 3.4)
    # Here and there the whole gravel has grown over.
    keep = edge.random(len(x)) < np.maximum(0.55 * smooth(0.0, 1.5, growth(x, z)) * smooth(-0.3, 0.9, linear(groups, x, z)) * smooth(0.2, 1.6, away), 0.8 * smooth(1.25, 1.9, growth(x, z)))
    scale = edge.uniform(0.45, 1.0, len(x)) * (0.65 + 0.35 * smooth(0.5, 2.0, away))
    keep &= away > 0.03 + 0.20 * scale
    join("verge_clump", rows_at(x[keep], z[keep], scale[keep], 0.01, edge.random(int(keep.sum())), edge))
    x, z, away = beside(1.5, 1.25, 3.3)
    keep = edge.random(len(x)) < smooth(-0.15, 0.25, away - (3.10 - 1.85 * smooth(0.0, 1.35, growth(x, z)) - 0.25 * linear(groups, x, z)))
    keep &= away > 1.20
    x, z = x[keep], z[keep]
    lush = at(damp, x, z) > 0.47
    size = np.clip(at(p["tall"], x, z), 0.42, 1.15) * edge.uniform(0.85, 1.15, len(x)) * 0.62
    for name, m in (("grass_tall", lush), ("grass_dry", ~lush), ("strip_along_tall", lush), ("strip_along_dry", ~lush)):
        join(name, rows_at(x[m], z[m], size[m], 0.01, edge.random(int(m.sum())), edge))
    came = len(x)
    gone = 0
    for name in ("grass_tall", "grass_dry", "grass_between", "strip_along_tall", "strip_along_dry", "thatch", "verge_clump"):
        q = lists[name].astype(np.float64)
        close = np.flatnonzero(linear(road, q[:, 0], q[:, 2]) < 6.0)
        x, z = q[close, 0], q[close, 2]
        limit = 2.6 + 2.0 * smooth(-0.6, -1.7, growth(x, z)) + 0.35 * linear(groups, x, z)
        bare = (growth(x, z) < -0.6) & (off_asphalt(x, z) < limit) & (off_asphalt(x, z) > -0.5) & (edge.random(len(close)) < 0.92)
        lists[name] = np.delete(lists[name], close[bare], 0)
        gone += int(bare.sum())
    print(f"scatter: on the gravel {len(lists['seedling'])} seedlings, {came} patches of grass came in, {gone} plants went back")

    # The rim itself. In the valley the plants stand closest right on the asphalt's edge, where the rain runs off it, and the bare stones lie behind them (photographs of the highway near Moose); in the game the rim
    # was the barest place of all (0.97: plants on half a hundredth of the first metre and a half). So a closed fringe a foot wide runs along the edge for ten to sixty metres, on two fifths of the length, each side by
    # itself, and single stems of blue-green wheatgrass come through the gravel behind it. The orange gravel stays in sight behind the fringe and between its runs. The edge is the asphalt's as it is drawn,
    # broken off by a hand to half a metre: the fringe goes in with it (cover_rim.py).
    rim = np.random.default_rng(9801)
    pieces = 8      # dress.py, "fringe": fringe_01 to fringe_08
    fringes, tufts = [], []
    for side in (-1.0, 1.0):
        at_frame, sort = rim.uniform(0.0, 60.0), -1
        while at_frame < len(kerb):
            run = np.clip(rim.lognormal(np.log(27.0), 0.55), 9.0, 62.0)
            steps = np.arange(at_frame, min(at_frame + run, len(kerb) - 1), 0.5)
            kinds = rim.permutation(pieces)[:4]                               # a run is mostly of three or four sorts
            for s in steps:
                ends = min(s - at_frame, at_frame + run - s)                  # it thins out at its ends
                if rim.random() < 0.06 + 0.5 * smooth(3.0, 0.0, ends):
                    continue
                sort = int(rim.choice([k for k in (kinds if rim.random() < 0.8 else range(pieces)) if k != sort]))
                fringes.append((s, side, 0.030 + 0.050 * rim.random() + 0.05 * max(math.sin(s / 3.1 + side), 0.0), rim.uniform(0.78, 1.22), sort, rim.normal(0.0, 0.10)))
                if rim.random() < 0.10:                                       # here and there a second one behind it
                    fringes.append((s + rim.uniform(-0.2, 0.2), side, rim.uniform(0.28, 0.42), rim.uniform(0.6, 0.95), int(rim.integers(0, pieces)), rim.uniform(-math.pi, math.pi)))
            at_frame += run + np.clip(rim.lognormal(np.log(31.0), 0.75), 6.0, 130.0)

    def bitten(s, side, reach):
        """Metres of asphalt that are broken off along frame number s of the edge, all the way from reach before it to reach behind it."""
        i = np.minimum(s.astype(int), len(kerb) - 1)
        return shoulder.bitten(kerb[i, column["path"]].astype(int), side, kerb[i, column["distance"]] + s - i, reach)

    def along_kerb(s, side, far):
        """East, south and the way out of the asphalt at frame number s of the edge (its frames stand a metre apart), far metres from the rim."""
        i = np.minimum(s.astype(int), len(kerb) - 1)
        f = kerb[i]
        x, z = (f[:, column[a]] + (s - i) * f[:, column["t" + a]] + side * (f[:, column["halfWidth"]] + far) * f[:, column["l" + a]] for a in "xz")
        return x, -z, side * f[:, column["lx"]], -side * f[:, column["lz"]]
    q = np.array(fringes)
    q[:, 2] -= bitten(q[:, 0], q[:, 1], 0.34)
    x, z, ox, oz = along_kerb(q[:, 0], q[:, 1], q[:, 2])
    free = (at(p["bare"], x, z) < 0.35) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
    for a in (-0.33, 0.33):      # both ends of a piece keep off the asphalt, also in a bend and where another road comes in
        free &= off_asphalt(x - a * oz, z + a * ox) > q[:, 2] - 0.02
    q, x, z, ox, oz = q[free], x[free], z[free], ox[free], oz[free]
    rows = rows_at(x, z, q[:, 3], 0.012, (q[:, 4] + 0.5) / pieces, rim)
    rows[:, 3] = np.degrees(np.arctan2(ox, -oz) + q[:, 5])                    # the mesh's y points out of the road (cover_forbs.py, fringe)
    join("fringe", rows)
    # The stems: more of them where a colony comes up to the lip anyway, some everywhere.
    count = int(2.0 * 1.5 * len(kerb))
    s, side, far = rim.uniform(0, len(kerb) - 1, count), rim.choice((-1.0, 1.0), count), 0.32 + 2.3 * rim.beta(1.2, 1.5, count)
    x, z, _, _ = along_kerb(s, side, far)
    keep = rim.random(count) < 0.10 + 0.75 * smooth(-0.5, 1.0, growth(x, z)) * smooth(-0.8, 0.6, linear(groups, x, z))
    keep &= (at(p["bare"], x, z) < 0.35) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6) & (off_asphalt(x, z) > 0.28)
    join("fringe_stem", rows_at(x[keep], z[keep], rim.uniform(0.72, 1.15, int(keep.sum())), 0.01, rim.random(int(keep.sum())), rim))
    # In the bays of the broken rim come up the same seedlings as behind it.
    count = int(2.0 * 2.2 * len(kerb))
    s, side, sort, scale = rim.uniform(0, len(kerb) - 1, count), rim.choice((-1.0, 1.0), count), (rim.random(count)[:, None] > shares).sum(1).clip(0, 5), rim.uniform(0.30, 0.85, count)
    bay = bitten(s, side, 0.10)
    far = -bay + 0.02 + 0.75 * reach[sort] * scale + rim.random(count) * bay
    x, z, _, _ = along_kerb(s, side, far)
    keep = (bay > 0.12) & (rim.random(count) < 0.30 + 0.70 * smooth(-0.6, 0.8, growth(x, z))) & (off_asphalt(x, z) > far - 0.02)
    keep &= (at(p["bare"], x, z) < 0.35) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
    join("seedling", rows_at(x[keep], z[keep], scale[keep], 0.01, (sort[keep] + 0.5) / 6.0, rim))
    print(f"scatter: on the rim {len(lists['fringe'])} pieces of fringe over {len(kerb)} m of edge a side, {len(lists['fringe_stem'])} stems of wheatgrass behind, {int(keep.sum())} seedlings in its bays")

    # ---- The sagebrush's age. One stand is all young and low, the next grown, a third old: sprawling, on bare legs, half dead, with dead ones among them.
    years = np.random.default_rng(9702)
    high = np.array([s[1] for s in SAGE])
    shares = np.cumsum(np.array([s[2:] for s in SAGE], np.float64) / np.sum([s[2:] for s in SAGE], 0), 0).T
    stands, spots = noise(ground.shape, 40.0, years, 2), noise(ground.shape, 8.0, years, 2)
    bones = np.random.default_rng(9804)

    def aged_at(x, z):
        """0 in a young stand, 1 in an old one."""
        return smooth(-1.15, 1.15, linear(stands, x, z) + 0.5 * linear(spots, x, z) + years.normal(0, 0.45, len(x)))

    def bushes(x, z, size, age, lean=None, only=None):
        """Rows of sagebrush of these sizes in stands of this age."""
        t = age[:, None]
        chance = np.where(t < 0.5, shares[0] + (shares[1] - shares[0]) * 2.0 * t, shares[1] + (shares[2] - shares[1]) * (2.0 * t - 1.0))
        model = np.minimum((years.random(len(x))[:, None] > chance).sum(1), len(SAGE) - 1) if only is None else np.full(len(x), only)
        # Three skeletons share the dead one's places, dealt by a generator of their own.
        gone = np.flatnonzero(model == 11)
        model[gone] = np.array([11, 14, 15])[bones.integers(0, 3, len(gone))]
        size = np.where(model == 13, years.uniform(0.6, 1.3, len(x)), np.minimum(size, 1.32 / high[model]))
        return rows_at(x, z, size, 0.03, (model + 0.5) / len(SAGE), years, lean)

    def may_stand(x, z):
        return (linear(road, x, z) > 3.6) & (at(p["sage"], x, z) > 0.03) & (at(p["bare"], x, z) < 0.5) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
    q = lists["sage"].astype(np.float64)
    age, size = aged_at(q[:, 0], q[:, 2]), q[:, 4]
    size = size * (0.74 + 0.48 * age)
    away = linear(road, q[:, 0], q[:, 2])
    lists["sage"] = bushes(q[:, 0], q[:, 2], size, age)
    # No bush stands on clean ground like a ball: a lone one has its young, or its dead, beside it.
    apart = cKDTree(q[:, [0, 2]]).query(q[:, [0, 2]], k=2)[0][:, 1]
    mother = np.flatnonzero((apart > 0.75 + 0.60 * size) & (away < 130.0))
    mother = np.repeat(mother, years.choice((1, 2, 3), len(mother), p=(0.35, 0.40, 0.25)))
    small = size[mother] * years.uniform(0.35, 0.95, len(mother))
    way, step = years.uniform(0, 2 * np.pi, len(mother)), years.uniform(0.32, 0.62, len(mother)) * (size[mother] + small)
    x, z = q[mother, 0] + step * np.cos(way), q[mother, 2] + step * np.sin(way)
    room = may_stand(x, z)
    company = bushes(x[room], z[room], small[room], np.clip(age[mother][room] + years.normal(0, 0.25, int(room.sum())), 0, 1))
    # Seedlings in the lanes; dead ones that lie where they fell.
    mother = np.flatnonzero((away < 60.0) & (years.random(len(q)) < 0.10 + 0.12 * (1.0 - age)))
    way, step = years.uniform(0, 2 * np.pi, len(mother)), years.uniform(0.9, 3.2, len(mother))
    x, z = q[mother, 0] + step * np.cos(way), q[mother, 2] + step * np.sin(way)
    room = may_stand(x, z)
    young = bushes(x[room], z[room], np.ones(int(room.sum())), np.zeros(int(room.sum())), only=13)
    mother = np.flatnonzero((away < 90.0) & (years.random(len(q)) < 0.004 + 0.030 * age))
    way, step = years.uniform(0, 2 * np.pi, len(mother)), years.uniform(0.4, 1.0, len(mother))
    x, z = q[mother, 0] + step * np.cos(way), q[mother, 2] + step * np.sin(way)
    room = may_stand(x, z)
    x, z, way = x[room], z[room], way[room]
    tilt = years.uniform(0.7, 1.6, len(x))
    fallen = bushes(x, z, years.uniform(0.40, 0.85, len(x)), np.ones(len(x)), (tilt * np.cos(way), tilt * np.sin(way)), only=11)
    lists["sage"] = np.concatenate([lists["sage"], company, young, fallen])
    # In a bush's shelter the snow lies longer and no cow grazes: bunchgrass stands round its foot (dress.py, "tuft"), and last year's straw is caught there.
    foot = lists["sage"].astype(np.float64)
    foot = foot[(linear(road, foot[:, 0], foot[:, 2]) < 34.0) & (np.floor(foot[:, 8] * len(SAGE)) != 13)]
    foot = np.repeat(foot, years.poisson(1.0, len(foot)), 0)
    way, step = years.uniform(0, 2 * np.pi, len(foot)), years.uniform(0.38, 0.80, len(foot)) * foot[:, 4]
    x, z = foot[:, 0] + step * np.cos(way), foot[:, 2] + step * np.sin(way)
    room = (linear(road, x, z) > 2.2) & (at(p["bare"], x, z) < 0.6) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
    x, z = x[room], z[room]
    straw = years.random(len(x)) < 0.10
    join("tuft", rows_at(x[~straw], z[~straw], years.uniform(0.55, 1.25, int((~straw).sum())), 0.01, years.random(int((~straw).sum())), years))
    join("thatch", rows_at(x[straw], z[straw], years.uniform(0.35, 0.80, int(straw.sum())), 0.0, years.random(int(straw.sum())), years))
    print(f"scatter: sage, {len(company)} beside lone bushes, {len(young)} seedlings in the lanes, {len(fallen)} dead ones lie, {len(lists['tuft'])} tufts at their feet")

    # ---- The back of the banked bend: one sees it from half a kilometre away, where nothing that is sown by the road is drawn any more, and it lay there as a dune of bare soil. Grass and bushes of
    # its own, drawn at any distance (dress.py, "sage_bank", "grass_bank").
    back = np.random.default_rng(9703)
    steep = banked[lean > 0.12]
    outer = -np.sign(steep[:, column["nx"]] * steep[:, column["lx"]] + steep[:, column["nz"]] * steep[:, column["lz"]])
    for name, per_metre, near, far in (("grass_bank", 2.6, 4.6, 23.0), ("sage_bank", 10.5, 4.8, 24.0)):
        i = np.repeat(np.arange(len(steep)), back.poisson(per_metre, len(steep)))
        f, d, on = steep[i], back.uniform(near, far, len(i)), back.random(len(i))
        x, z = (f[:, column[a]] + on * f[:, column["t" + a]] + outer[i] * (f[:, column["halfWidth"]] + d) * f[:, column["l" + a]] for a in "xz")
        z = -z
        free = (off_asphalt(x, z) > near - 0.2) & (at(farm, x, z) < 0.2) & (at(p["creek"], x, z) > 2.6)
        if name == "sage_bank":        # in groups, and only where the plan has sown none
            free &= back.random(len(x)) < smooth(-0.9, 0.7, linear(spots, x, z)) * smooth(0.45, 0.10, at(p["sage"], x, z))
            x, z = x[free], z[free]
            join(name, rows_at(x, z, back.uniform(0.55, 1.20, len(x)), 0.05, back.random(len(x)), back))
        else:
            x, z = x[free], z[free]
            join(name, rows_at(x, z, back.uniform(0.60, 0.95, len(x)), 0.03, back.random(len(x)), back))
    print(f"scatter: on the back of the banked bend {len(lists['grass_bank'])} patches of grass, {len(lists['sage_bank'])} bushes")

    # ---- The meadow's kinds. Dealt out by chance they made one yellow-green felt; in the valley a kind stands in patches of ten to sixty metres, blue-green wheatgrass beside bluegrass beside russet cheatgrass, and here and
    # there wind and rain have laid a swathe flat. The builds are dealt by the ground's own noise picture, read as the plants' shader reads it (plant.hlsl, "blue" and "rust"), so that near blades, far colour and forms
    # agree. Places stay as they are: only the turn, the height and the build of the grasses' patches are changed, with a generator of their own.
    mix = np.random.default_rng(9802)
    picture = np.asarray(Image.open(os.path.join(home, "Ground", "noise.png")).convert("RGBA")).astype(np.float64) / 255.0

    def seen(u, v, mip):
        """The noise picture's four channels at texture coordinates, as the card reads that level of it."""
        k = 2 ** mip
        small = picture.reshape(picture.shape[0] // k, k, picture.shape[1] // k, k, 4).mean((1, 3))
        n = small.shape[0]
        return np.stack([ndimage.map_coordinates(small[..., c], [(v % 1.0) * n - 0.5, (u % 1.0) * n - 0.5], order=1, mode="grid-wrap") for c in range(4)], 1)

    def kinds_at(x, z):
        """How far the blue-green and the russet grasses have a place, 0 to 1 each."""
        stands, fields, tufts = seen(x / 211.0, z / 211.0, 3), seen(x / 760.0, z / 760.0, 2), seen(x / 31.0, z / 31.0, 2)
        blue = smooth(0.47, 0.63, 0.55 * stands[:, 3] + 0.45 * fields[:, 0])
        rust = smooth(0.50, 0.66, 0.55 * stands[:, 2] + 0.45 * fields[:, 1]) * (1.0 - blue)
        return blue * (1.0 - 0.75 * smooth(0.55, 0.68, tufts[:, 3])), rust * (1.0 - 0.75 * smooth(0.52, 0.65, tufts[:, 2]))
    lee = np.array([-0.944, -0.330])      # where the wind blows to, east and south (plant_wind.hlsl, Dir): the meshes lean to their own +x (cover_grass.py)
    uneven, rolls = noise(ground.shape, 6.5, mix, 2), noise(ground.shape, 24.0, mix, 2)
    share = {}
    for name in ("grass_tall", "grass_between", "strip_along_tall", "grass_dry", "strip_along_dry", "grass_far_tall", "grass_along_tall", "grass_far_dry", "grass_along_dry", "grass_mown"):
        q = lists[name].astype(np.float64)
        x, z, one, two = q[:, 0], q[:, 2], mix.random(len(q)), mix.random(len(q))
        blue, rust = kinds_at(x, z)
        # Swathes along the wind, some thirty metres long and eight wide, where the grass is lush and tall enough to fall.
        swathe = seen((x * lee[0] + z * lee[1]) / 460.0, (z * lee[0] - x * lee[1]) / 130.0, 2)[:, 1]
        lies = smooth(0.62, 0.70, swathe + 0.10 * (at(damp, x, z) - 0.47)) * (linear(road, x, z) > 4.6)
        if name in ("grass_tall", "grass_between", "strip_along_tall"):       # meadow_tall_01 to _08 (cover_make.py)
            build = np.where(one < 0.86 * blue, np.where(two < 0.55, 1, 2), np.where(one < 0.86 * (blue + rust), np.where(two < 0.5, 4, 5), np.where(two < 0.50, 0, np.where(two < 0.90, 3, (two * 1000).astype(int) % 6))))
            build = np.where(mix.random(len(q)) < 0.92 * lies, np.where(two < 0.35 + 0.5 * lies, 6, 7), build)
            q[:, 8] = (build + 0.5) / 8.0
            share[name] = np.bincount(build, minlength=8)
        elif name in ("grass_dry", "strip_along_dry"):                         # meadow_dry_01 to _05
            build = np.where(one < 0.80 * rust, np.where(two < 0.65, 4, 2), np.where(two < 0.30, 0, np.where(two < 0.58, 1, np.where(two < 0.76, 2, np.where(two < 0.93, 3, 4)))))
            q[:, 8] = (build + 0.5) / 5.0
            share[name] = np.bincount(build, minlength=5)
        elif name in ("grass_far_tall", "grass_along_tall"):                    # far_tall_01 to _03: mixed, brome, wheatgrass
            q[:, 8] = (np.where(one < 0.8 * blue, np.where(two < 0.5, 1, 2), np.where(two < 0.7, 0, np.where(two < 0.85, 1, 2))) + 0.5) / 3.0
        # The whole meadow is blown one way, give or take.
        q[:, 3] = np.degrees(np.arctan2(lee[1], lee[0])) + mix.normal(0.0, 24.0, len(q))
        if name not in ("grass_mown",):
            q[:, 4] *= np.clip(1.0 + 0.17 * linear(uneven, x, z) + 0.12 * linear(rolls, x, z), 0.62, 1.42)
        lists[name] = q.astype(np.float32)
    print("scatter: kinds of grass " + ", ".join(f"{k} {'/'.join(map(str, v))}" for k, v in share.items()))

    # No clump is known again in one picture: every flower takes the build whose nearest other plant stands farthest from it (cover_make.py, FLOWERS; the files in the order of their names).
    for name, sorts in (("flower_balsamroot", (6,)), ("flower_lupine", (6,)), ("flower_geranium_yarrow", (6, 5)), ("flower_paintbrush_buckwheat", (5, 5))):      # buckwheat comes before paintbrush, geranium before yarrow
        rows, first = lists[name], 0
        kind = np.minimum((rows[:, 8] * len(sorts)).astype(int), len(sorts) - 1)
        for k, builds in enumerate(sorts):
            mine = np.flatnonzero(kind == k)
            here = rows[mine][:, [0, 2]].astype(np.float64)
            far, near = cKDTree(here).query(here, k=min(22, len(mine)))
            build = np.full(len(mine), -1)
            for i in mix.permutation(len(mine)):
                free = np.full(builds, 60.0)
                for j, d in zip(near[i, 1:], far[i, 1:]):
                    if build[j] >= 0:
                        free[build[j]] = min(free[build[j]], d)
                build[i] = int(np.argmax(free + mix.uniform(0.0, 0.4, builds)))
            rows[mine, 8] = (first + build + 0.5) / sum(sorts)
            first += builds
        rows[:, 4] *= np.exp(mix.normal(0.0, 0.16, len(rows))).astype(np.float32)

    # ---- What lies on the ground, the dead of last year, the barley (0.98), from a generator of their own.
    low = np.random.default_rng(9803)

    def free(x, z, off_road):
        """Open ground at least so far from a road's edge."""
        return (np.abs(x) < half - 4) & (np.abs(z) < half - 4) & (linear(road, x, z) > off_road) & (at(farm, x, z) < 0.2) & (at(p["bare"], x, z) < 0.5) & (at(p["creek"], x, z) > 3.0)

    # The floor of the pine woods: needles, cones, boughs and low green in patches of two metres round every conifer's foot, closed under a crown and thinning out a step beyond it. The leaf litter of the leafy trees
    # and most of the meadow's grass go where they lie.
    pines = np.concatenate([lists["tree_conifer"], lists["tree_dead"]]).astype(np.float64)
    pines = pines[pines[:, 4] >= 0.72]
    leafy = np.concatenate([lists[k] for k in ("tree_aspen", "tree_cottonwood", "tree_solid")]).astype(np.float64)
    pine_feet, leafy_feet = cKDTree(pines[:, [0, 2]]), cKDTree(leafy[:, [0, 2]])

    def under_pines(x, z):
        """1 under a conifer's crown, 0 from some five metres off its stem on or where a leafy tree stands nearer."""
        d, l = pine_feet.query(np.stack([x, z], 1))[0], leafy_feet.query(np.stack([x, z], 1))[0]
        return np.where(d < l, smooth(5.4, 2.6, d), 0.0)
    x, z = lattice_of(2.0, 0.22, low, half)
    cover = under_pines(x, z)
    keep = (low.random(len(x)) < 1.25 * cover) & free(x, z, 4.5)
    x, z = x[keep], z[keep]
    near_foot, damp_here, one = pine_feet.query(np.stack([x, z], 1))[0], at(p["wet"], x, z) + 0.10 * low.normal(0, 1, len(x)), low.random(len(x))
    # floor_01 needles, _02 boughs, _03 whortleberry, _04 pinegrass, _05 sticks (cover_make.py): bare needles by the stem, green towards the light and where it is moist.
    build = np.where(near_foot < 1.5, np.where(one < 0.62, 0, 4), np.where(one < 0.20 + 0.45 * smooth(0.30, 0.55, damp_here), 2, np.where(one < 0.62, 3, np.where(one < 0.78, 1, np.where(one < 0.90, 4, 0)))))
    join("floor", rows_at(x, z, low.uniform(0.90, 1.18, len(x)), 0.0, (build + 0.5) / 5.0, low))
    gone_leaves = {}
    for name, share_gone in (("litter", 1.0), ("thatch", 0.8), ("grass_dry", 0.80), ("grass_tall", 0.75), ("grass_between", 0.85)):
        q = lists[name].astype(np.float64)
        off = low.random(len(q)) < share_gone * under_pines(q[:, 0], q[:, 2])
        lists[name], gone_leaves[name] = lists[name][~off], int(off.sum())
    print(f"scatter: {len(lists['floor'])} pieces of pine floor; from under the pines went " + ", ".join(f"{k} {v}" for k, v in gone_leaves.items()))

    # Bare soil between the tussocks: pebbles, clods, straw, twigs, dung, where the dry grasses stand, thinner away from the roads.
    q = np.concatenate([lists["grass_dry"], lists["grass_far_dry"], lists["grass_far_dry"]]).astype(np.float64)
    far_ones = np.arange(len(q)) >= len(lists["grass_dry"])
    reach = np.where(far_ones, 2.0, 1.0)
    x, z = q[:, 0] + low.uniform(-1, 1, len(q)) * reach, q[:, 2] + low.uniform(-1, 1, len(q)) * reach
    away = linear(road, x, z)
    keep = low.random(len(q)) < np.where(far_ones, 0.62 * smooth(190.0, 90.0, away), 0.52) * (0.35 + 0.65 * smooth(0.45, 0.28, at(p["wet"], x, z)))
    keep &= free(x, z, 3.0) & (under_pines(x, z) < 0.5)
    x, z, one = x[keep], z[keep], low.random(int(keep.sum()))
    bushy = at(p["sage"], x, z)                                                          # sheds its twigs
    build = np.where(one < 0.05, 3, np.where(one < 0.24 + 0.22 * bushy, 1, np.where(one < 0.68, 0, 2)))
    join("soil", rows_at(x, z, low.uniform(0.72, 1.25, len(x)), 0.0, (build + 0.5) / 4.0, low))

    # Mullein and dock, last year's, where the ground is disturbed: by the road, the yards and the tracks, in twos and threes, never two of one build side by side.
    seat = low.integers(0, len(kerb), 330)
    x, z, _, _ = along_kerb(seat.astype(np.float64), low.choice((-1.0, 1.0), len(seat)), 1.6 + 17.0 * low.beta(1.1, 2.4, len(seat)))
    yards = np.argwhere((p["yard"] > 0.25) & (p["yard"] < 0.75))
    yards = yards[low.permutation(len(yards))[:110]] if len(yards) else np.zeros((0, 2))
    x, z = np.concatenate([x, yards[:, 1] - half]), np.concatenate([z, yards[:, 0] - half])
    many = low.choice((1, 2, 3, 5), len(x), p=(0.38, 0.30, 0.20, 0.12))
    i = np.repeat(np.arange(len(x)), many)
    order = np.arange(len(i)) - np.repeat(np.cumsum(many) - many, many)
    way, step = low.uniform(0, 2 * np.pi, len(i)), np.where(order == 0, 0.0, low.uniform(0.5, 2.6, len(i)))
    moist = at(p["wet"], x, z)[i] + 0.12 * low.normal(0, 1, len(x))[i]
    x, z = x[i] + step * np.cos(way), z[i] + step * np.sin(way)
    first = low.integers(0, 12, len(many))[i]
    build = np.where(moist < 0.40, (first + order) % 4, 4 + (first + order) % 3)         # four of mullein, three of dock
    keep = free(x, z, 1.3) & (off_asphalt(x, z) > 1.3) & (under_pines(x, z) < 0.3)
    join("stalk", rows_at(x[keep], z[keep], low.uniform(0.74, 1.18, int(keep.sum())), 0.01, (build[keep] + 0.5) / 7.0, low))

    # The barley (cover_make.py, BARLEY): pieces of two metres in the field's own grid, their rows along its long side, the sprayer's tracks every fourteen metres, thin where the soil is poor and on the rim, laid by rain
    # in patches where it is rich. A piece is turned by half turns only, so that the rows meet and every ear hangs to the lee.
    crop = []
    for field in (f for f in json.load(open(os.path.join(data, "world.json")))["props"] if f["kind"] == "Field" and f["label"] == "crop"):
        yaw, centre = np.radians(field["yaw"]), np.array([field["position"][0], -field["position"][2]])
        on, over_ = np.array([np.cos(yaw), np.sin(yaw)]), np.array([-np.sin(yaw), np.cos(yaw)])
        wide, long = int(field["size"][2] / 2.0), int(field["size"][0] / 2.0)
        i, j = (v.ravel() for v in np.meshgrid(np.arange(wide), np.arange(long), indexing="ij"))
        c = centre + over_ * ((i - (wide - 1) / 2.0) * 2.0)[:, None] + on * ((j - (long - 1) / 2.0) * 2.0)[:, None]
        sown = (at(p["crop"], c[:, 0], c[:, 1]) > 0.5) & (at(road, c[:, 0], c[:, 1]) > 8.0) & (at(p["creek"], c[:, 0], c[:, 1]) > 8.0)
        whole = ndimage.minimum_filter(sown.reshape(wide, long).astype(np.uint8), 3, mode="constant").ravel() > 0
        crop.append(np.concatenate([c, i[:, None], whole[:, None], np.full((len(c), 1), yaw)], 1)[sown])
    crop = np.concatenate(crop) if crop else np.zeros((0, 5))
    if len(crop):
        x, z, one = crop[:, 0], crop[:, 1], low.random(len(crop))
        rich, spots = linear(noise(ground.shape, 15.0, low, 2), x, z), linear(noise(ground.shape, 5.0, low, 2), x, z)
        build = (4 * one).astype(int)
        build = np.where(rich + 0.6 * spots > 1.55, np.where(one < 0.6, 5, 6), build)
        build = np.where((rich + 0.7 * spots < -1.55) | ((crop[:, 3] < 0.5) & (one < 0.45)), 4, build)
        build = np.where(crop[:, 2].astype(int) % 7 == 3, 7, build)
        # A mesh's rows run along its y, which a turn t takes to (sin t, -cos t) in east and south, its x to (cos t, sin t).
        turn = crop[:, 4] - np.pi / 2
        to_lee = np.array([1, -1, 1, -1, 1, 1, 1, 1])[build] * (np.cos(turn) * lee[0] + np.sin(turn) * lee[1])
        turn = turn + np.where(to_lee < 0, np.pi, 0.0) + low.normal(0, 0.012, len(turn))
        rows = rows_at(x, z, np.clip(1.0 + 0.10 * rich + 0.06 * spots + low.normal(0, 0.02, len(x)), 0.72, 1.24), 0.01, (build + 0.5) / 8.0, low)
        rows[:, 3] = np.degrees(turn)
        join("barley", rows)
    # The ground between the tufts. A patch of grass thins out from its middle and many are pressed to half their size, so a third of the meadow's ground lies open between them and more of the flats': a smooth brown sheet
    # (0.97). Mats of old straw with low green in it, torn ones, and the old river's cobbles on the flats close it, all of it by the road, less where one comes only by leaving it. With a generator of their own.
    under = np.random.default_rng(9805)
    x, z = lattice_of(1.85, 0.20, under, half)
    away, one, two = linear(road, x, z), under.random(len(x)), under.random(len(x))
    keep = (one < np.interp(away, [2.7, 4.5, 16.0, 30.0, 45.0, 130.0, 160.0], [0.3, 1.0, 1.0, 0.85, 0.60, 0.40, 0.0])) & free(x, z, 2.7) & (at(p["crop"], x, z) < 0.3) & (at(p["track"], x, z) < 0.35)
    x, z, away, two = x[keep], z[keep], away[keep], two[keep]
    turf = np.concatenate([lists[k] for k in ("grass_tall", "grass_between", "grass_dry", "grass_mown")]).astype(np.float64)
    d, i = cKDTree(turf[:, [0, 2]]).query(np.stack([x, z], 1), k=8, distance_upper_bound=2.8)
    size = np.append(turf[:, 4], 1.0)[i]
    closed = smooth(2.05, 0.35, d / size).sum(1)                                         # how many patches' worth of grass stand there (cover_grass.py, Window)
    # Between the trees of a conifer wood its own floor goes on, thinner: needles travel, boughs fall outwards. There the meadow's mats keep out.
    def in_the_wood(x, z):
        d, l = pine_feet.query(np.stack([x, z], 1))[0], leafy_feet.query(np.stack([x, z], 1))[0]
        return np.where((d < l) & (at(p["grove"], x, z) > 0.5), smooth(12.0, 7.0, d), 0.0)
    keep = (two > smooth(0.55, 1.10, closed)) & (under_pines(x, z) < 0.5) & (under.random(len(x)) > in_the_wood(x, z))
    a, b = lattice_of(2.0, 0.22, under, half)
    wood = (under.random(len(a)) < 0.80 * in_the_wood(a, b) * (1.0 - np.minimum(1.25 * under_pines(a, b), 1.0))) & free(a, b, 4.5)
    a, b = a[wood], b[wood]
    moist, one = at(p["wet"], a, b) + 0.10 * under.normal(0, 1, len(a)), under.random(len(a))
    kind = np.where(one < 0.10 + 0.35 * smooth(0.30, 0.55, moist), 2, np.where(one < 0.52, 3, np.where(one < 0.72, 4, np.where(one < 0.86, 1, 0))))
    join("floor", rows_at(a, b, under.uniform(0.90, 1.18, len(a)), 0.0, (kind + 0.5) / 5.0, under))
    print(f"scatter: {len(a)} pieces of pine floor more between the trees")
    x, z, one, two = x[keep], z[keep], under.random(int(keep.sum())), under.random(int(keep.sum()))
    torn, stony = linear(noise(ground.shape, 5.5, under, 2), x, z), linear(noise(ground.shape, 17.0, under, 2), x, z)
    damp_here, bushy = at(p["wet"], x, z) + 0.08 * under.normal(0, 1, len(x)), at(p["sage"], x, z) > 0.3
    # mat_01 straw, _02 straw and green, _03 torn, _04 cobbles, _05 twigs (cover_make.py)
    meadow = np.where(damp_here > 0.45, np.where(one < 0.62, 1, np.where(one < 0.90, 0, 2)), np.where(one < 0.56, 0, np.where(one < 0.76, 1, np.where(one < 0.93, 2, 4))))
    meadow = np.where(torn > 0.95, np.where(two < 0.62, 2, np.where(two < 0.80, 4, 3)), meadow)
    flats = np.where(one < 0.30 + 0.25 * np.clip(stony, -1, 1), 3, np.where(two < 0.45, 4, np.where(two < 0.78, 2, 0)))
    build = np.where(bushy, flats, meadow)
    rows = rows_at(x, z, under.uniform(0.86, 1.16, len(x)), 0.0, (build + 0.5) / 5.0, under)
    rows[:, 3] = np.where(build < 2, np.degrees(np.arctan2(lee[1], lee[0])) + under.normal(0.0, 28.0, len(x)), rows[:, 3])       # the straw lies as the wind left it
    join("mat", rows)
    print(f"scatter: {len(lists['mat'])} mats between the tufts, kinds {'/'.join(map(str, np.bincount(build, minlength=5)))}")
    print(f"scatter: {len(lists['soil'])} pieces of what lies on bare soil, {len(lists['stalk'])} dead stalks, {len(crop)} pieces of barley")

    # Nothing grows on the road or hangs far over it: the plan's cells of a metre had let some seventy tufts onto the asphalt.
    for name, reach_out in (("verge_clump", 0.20), ("thatch", 1.00), ("sage", 0.50), ("rabbitbrush", 0.50), ("tuft", 0.20)):
        q = lists[name].astype(np.float64)
        lists[name] = lists[name][off_asphalt(q[:, 0], q[:, 2]) > 0.02 + reach_out * q[:, 4]]

    # Not a blade on the asphalt: a patch of grass is four metres across with its outermost leaves, and six hundred of them reached over the rim, by up to ninety centimetres (0.97). Each moves out by as much as it
    # reaches over; the closed fringe stands in the place it leaves. The builds are the files dress.py draws the class with, low ones below the given height, at the given scale.
    def outline(pattern):
        """For every mesh of these names the hull of its leaves on the ground, east and south of its middle."""
        hulls = []
        for path in sorted(glob.glob(os.path.join(home, "Cover", pattern))):
            doc, blob = read(path)
            points = []
            for primitive in (q for mesh in doc["meshes"] for q in mesh["primitives"]):
                accessor = doc["accessors"][primitive["attributes"]["POSITION"]]
                view = doc["bufferViews"][accessor["bufferView"]]
                points.append(np.frombuffer(blob, np.float32, accessor["count"] * 3, view.get("byteOffset", 0) + accessor.get("byteOffset", 0)).reshape(-1, 3)[:, [0, 2]])
            points = np.concatenate(points).astype(np.float64)
            hulls.append(points[ConvexHull(points).vertices])
        return hulls
    drawn = {"tall": outline("meadow_tall_*.glb"), "dry": outline("meadow_dry_*.glb"), "low_tall": outline("meadow_low_0[12]*.glb"), "low_dry": outline("meadow_low_0[13]*.glb")}
    moved = 0
    for name, usual, low_ones, below, larger in (("grass_tall", "tall", "low_tall", 0.60, 1.30), ("grass_dry", "dry", "low_dry", 0.52, 1.15), ("grass_between", "tall", None, 0.0, 1.0), ("strip_along_tall", "tall", None, 0.0, 1.0),
                                                 ("strip_along_dry", "dry", None, 0.0, 1.0)):
        q = lists[name].astype(np.float64)
        for i in np.flatnonzero(off_asphalt(q[:, 0], q[:, 2]) < 2.9) if drawn["tall"] else ():
            small_one = low_ones and q[i, 4] < below
            builds = drawn[low_ones if small_one else usual]
            hull = builds[min(int(q[i, 8] * len(builds)), len(builds) - 1)] * max(q[i, 4] * (larger if small_one else 1.0), 0.96)
            a = np.radians(q[i, 3])
            hull = np.stack([np.cos(a) * hull[:, 0] - np.sin(a) * hull[:, 1], np.sin(a) * hull[:, 0] + np.cos(a) * hull[:, 1]], 1)
            for _ in range(4):
                here = off_asphalt(q[i, 0] + hull[:, 0], q[i, 2] + hull[:, 1])
                if here.min() > 0.01:
                    break
                x, z = q[i, 0] + np.array([0.2, -0.2, 0.0, 0.0]), q[i, 2] + np.array([0.0, 0.0, 0.2, -0.2])
                d = off_asphalt(x, z)
                out_of = np.array([d[0] - d[1], d[2] - d[3]])
                q[i, [0, 2]] += out_of / max(np.hypot(*out_of), 1e-6) * (0.03 - here.min())
                moved += 1
        x, z = q[:, 0], q[:, 2]
        changed = np.flatnonzero((x.astype(np.float32) != lists[name][:, 0]) | (z.astype(np.float32) != lists[name][:, 2]))
        q[changed, 1] = linear(ground, x[changed], z[changed]) - 0.01 * q[changed, 4]
        lists[name] = q.astype(np.float32)
    print(f"scatter: {moved} times a patch of grass moved out from over the asphalt")

    # What lies flat lies on the plane that fits the ground under all of it. By the height and the slope at its middle alone four tenths of every piece of litter were under the ground's small waves (0.97), and the
    # earth between the tufts was a bare smooth sheet.
    def bedded(rows, breadth, lift):
        across = np.linspace(-breadth, breadth, 9)
        dx, dz = (a.ravel() for a in np.meshgrid(across, across))
        dx, dz = dx[np.hypot(dx, dz) < 1.05 * breadth], dz[np.hypot(dx, dz) < 1.05 * breadth]
        solve = np.linalg.pinv(np.stack([np.ones(len(dx)), dx, dz], 1))
        for part in np.array_split(np.arange(len(rows)), len(rows) // 20000 + 1):
            x, z = rows[part, 0].astype(np.float64), rows[part, 2].astype(np.float64)
            level, east, south = solve @ linear(ground, (x[:, None] + dx).ravel(), (z[:, None] + dz).ravel()).reshape(len(part), -1).T
            rows[part, 1], rows[part, 5], rows[part, 6] = level + lift, -east, -south
    for name, breadth, lift in (("floor", 1.0, 0.014), ("soil", 0.75, 0.008), ("mat", 0.95, 0.010), ("litter", 0.6, 0.008), ("thatch", 0.5, 0.005), ("grass_tall", 0.65, -0.010), ("grass_dry", 0.65, -0.010), ("grass_between", 0.65, -0.010)):
        bedded(lists[name], breadth, lift)

    # What stands on the shoulder's gravel stands on it as it is drawn, up to eight centimetres over the terrain beside the asphalt and more on the bend's slopes (cover_rim.py).
    buried = 0
    for name, rows in lists.items():
        lift = shoulder.height(rows[:, 0], rows[:, 2]) - linear(ground, rows[:, 0].astype(np.float64), rows[:, 2].astype(np.float64))
        on = np.flatnonzero(lift > 0.0)
        rows[on, 1] += lift[on].astype(np.float32)
        buried += int((lift > 0.03).sum())
    print(f"scatter: {buried} plants stood more than 3 cm under the shoulder's gravel")

    # Nothing grows through a floor or an apron (buildings_places.py; x east and z south of a piece's own axes turn clockwise from above). A patch of grass
    # reaches a little over the edge, for the walls stand in grass.
    # (0.92 went out with sagebrush and grass on the floors: the tables had been written to a folder of their own, beside which no buildings were found.)
    built = os.path.join(home, "Buildings", "buildings_places.json")
    gone = 0
    for piece in json.load(open(built))["places"] if os.path.exists(built) else ():
        turn = np.radians(piece["yaw_degrees"])
        for name, rows in lists.items():
            if name.startswith(("wood_", "sage_afar")):
                continue
            dx, dz = rows[:, 0] - piece["x"], rows[:, 2] - piece["z_south"]
            near = np.flatnonzero(np.hypot(dx, dz) < 30.0)
            x, z = dx[near] * np.cos(turn) + dz[near] * np.sin(turn), -dx[near] * np.sin(turn) + dz[near] * np.cos(turn)
            reach = 1.3 if name.startswith(("grass_far", "grass_along")) else 0.6 if name.startswith(("grass", "strip")) else 0.25
            inside = np.zeros(len(near), bool)
            for x0, z0, x1, z1 in piece["clear"]:
                inside |= (x > x0 - reach) & (x < x1 + reach) & (z > z0 - reach) & (z < z1 + reach)
            if inside.any():
                lists[name] = np.delete(rows, near[inside], 0)
                gone += int(inside.sum())
    print(f"scatter: {gone} taken away where buildings stand")
    # Along the walls stand the weeds that nobody cuts.
    along = rural_walls.rows(json.load(open(built))["places"] if os.path.exists(built) else ())
    along[:, 1] = linear(ground, along[:, 0], along[:, 2])
    lists["weeds"] = np.concatenate([lists["weeds"], along.astype(lists["weeds"].dtype)])
    # Where people, cattle and wheels go round the buildings little grows; what stays and what goes hangs on the place alone (rural_trodden.py).
    lists = rural_trodden.thin(lists, json.load(open(built))["places"] if os.path.exists(built) else ())

    # ---- The trees of the open plain beyond the plan (plain.py): far trees of a few hundred triangles (conifer_patch.py), whose feet go 1.5 m into the ground. The models in the order of their
    # files' names (dress.py, afar_*), with their heights in metres.
    out_there = np.random.default_rng(9822)
    for species, models, least, most in (("cottonwood", FAR_COTTONWOODS, 9.0, 21.0), ("aspen", (13.8, 11.8, 14.4, 9.9, 7.9), 5.5, 14.5), ("conifer", (15.0, 9.2, 13.6, 10.2, 8.0, 11.6, 17.0, 23.8, 10.6), 7.0, 22.0)):
        t = [q for q in groves["afar"] if q["species"] == species]
        x, z = np.array([q["x"] for q in t]), np.array([-q["z"] for q in t])
        want = least + (most - least) * np.array([q["size"] for q in t])
        model = (np.abs(np.log(want[:, None] / np.array(models))) + out_there.uniform(0.0, 0.45, (len(t), len(models)))).argmin(1)
        foot = ndimage.map_coordinates(p["outer_up"], [(z + OUTER_HALF) / OUTER_STEP, (x + OUTER_HALF) / OUTER_STEP], order=1, mode="nearest") - 0.25
        lists["afar_" + species] = np.stack([x, foot, z, out_there.uniform(0, 360, len(t)), want / np.array(models)[model], 0.0 * x, 0.0 * x, np.full(len(t), 0.45), (model + 0.5) / len(models)], 1).astype(np.float32)
    print("scatter: on the open plain " + ", ".join(f"{len(lists['afar_' + s])} {s}s" for s in ("cottonwood", "aspen", "conifer")))

    record = os.path.join(out, "scatter.json")
    for old in json.load(open(record))["counts"] if os.path.exists(record) else ():
        if os.path.exists(os.path.join(out, old + ".f32")):
            os.remove(os.path.join(out, old + ".f32"))
    for name, rows in lists.items():
        rows.tofile(os.path.join(out, name + ".f32"))
    json.dump({"columns": "x height z_south yaw scale nx nz tint variant".split(), "counts": {k: len(v) for k, v in lists.items()}}, open(record, "w"), indent=1)
    print(f"scatter: {sum(map(len, lists.values()))} instances in {time.time() - t0:.0f} s: " + ", ".join(f"{k} {len(v)}" for k, v in lists.items()))


if __name__ == "__main__":
    main()
