"""Where every plant, stone patch and tree stands: instance lists for the level build, from the plan and the ground as drawn.

Usage: python scatter.py <Import/World/Data> <Import/World/Plan> <Import/World/Terrain> <Import/World/Scatter>

Output: one <class>.f32 per class, rows of 9 floats (x east, height, z south, yaw in degrees, scale, normal x, normal z, tint 0..1, variant 0..1), metres, and scatter.json with the counts.
A class is what a package's meshes answer to (dress.py names the meshes): the variant number picks one of them.
The densest things stand by the roads; what the eye cannot tell apart from the ground's own texture is not placed at all.
"""
import json
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rural_walls
from leaf_wood import read
from plan import OUTER_HALF, OUTER_STEP, noise, smooth

COTTONWOODS = 6      # models of them (dress.py: woody_cottonwood_[efghij])
# The sagebrush's files in the order of their names (woody_plants.py): how high each stands, and how many of a hundred bushes it is in a young stand, in a grown one and in an old one. a to f are whole
# bushes, g and h have a dead side, i sprawls, j stands on bare legs, k is more dead than alive, l dead, m lopsided, n a seedling.
SAGE = (("a", 0.96, 5, 15, 13), ("b", 1.08, 3, 12, 12), ("c", 0.88, 7, 14, 9), ("d", 0.75, 22, 13, 4), ("e", 0.63, 25, 10, 2), ("f", 0.45, 16, 4, 1), ("g", 0.90, 0, 3, 7),
        ("h", 0.76, 0, 3, 5), ("i", 0.86, 5, 9, 13), ("j", 1.29, 0, 4, 13), ("k", 0.90, 0, 2, 7), ("l", 0.77, 1, 1, 4), ("m", 0.99, 6, 9, 10), ("n", 0.26, 10, 1, 0))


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
    wood, up = cell("wood"), cell("up")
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
        lists[name] = np.stack([x[m], up[m], z[m], 90.0 * rng.integers(0, 4, count), np.ones(count), lean[0][m], lean[1][m], rng.random(count), rng.random(count)], 1).astype(np.float32)

    # ---- sagebrush beyond four hundred metres: patches of 24 m of it (sage_patch.py), and of 8 m where a road, a field or a yard is too near for those. They lie on the
    # ground's own slope; where a piece of ground is no plane, no patch lies.
    size, first, cells = 8, 8, 273                      # the plan from -1092 m on, 273 cells of 8 m

    def blocks(layer, side):
        """The plan's layer as (rows, columns, side, side) samples."""
        k = cells * size // side
        return layer[first:first + k * side, first:first + k * side].reshape(k, side, k, side).swapaxes(1, 2)

    def plane(side):
        """Every block's height, slopes and how far its ground leaves that plane."""
        h = blocks(ground.astype(np.float64), side)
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
        mean, sx, sz, off = plane(side)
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
    brush = smooth(-0.9, 0.9, outer(p["outer_patch"], 3) - 0.5 * outer(p["outer_fine"], 3)) * smooth(0.40, 0.16, outer(p["outer_wood"], 5))
    what = kinds(brush + rng.normal(0, 0.10, len(x)))
    rise = np.gradient(ndimage.uniform_filter(p["outer_up"].astype(np.float32), 5), OUTER_STEP)
    high = outer(p["outer_up"], 3)
    for i, kind in ((1, "open"), (2, "dense")):
        m = what == i
        laid["sage_afar_" + kind].append(np.stack([x[m], high[m], z[m], outer(rise[1], 1)[m], outer(rise[0], 1)[m]], 1))
    for name, parts in laid.items():
        q = np.concatenate(parts)
        lists[name] = np.stack([q[:, 0], q[:, 1], q[:, 2], 90.0 * rng.integers(0, 4, len(q)), np.ones(len(q)), -q[:, 3], -q[:, 4], rng.random(len(q)), rng.random(len(q))], 1).astype(np.float32)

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

    # ---- The sagebrush's age. One stand is all young and low, the next grown, a third old: sprawling, on bare legs, half dead, with dead ones among them.
    years = np.random.default_rng(9702)
    high = np.array([s[1] for s in SAGE])
    shares = np.cumsum(np.array([s[2:] for s in SAGE], np.float64) / np.sum([s[2:] for s in SAGE], 0), 0).T
    stands, spots = noise(ground.shape, 40.0, years, 2), noise(ground.shape, 8.0, years, 2)

    def aged_at(x, z):
        """0 in a young stand, 1 in an old one."""
        return smooth(-1.15, 1.15, linear(stands, x, z) + 0.5 * linear(spots, x, z) + years.normal(0, 0.45, len(x)))

    def bushes(x, z, size, age, lean=None, only=None):
        """Rows of sagebrush of these sizes in stands of this age."""
        t = age[:, None]
        chance = np.where(t < 0.5, shares[0] + (shares[1] - shares[0]) * 2.0 * t, shares[1] + (shares[2] - shares[1]) * (2.0 * t - 1.0))
        model = np.minimum((years.random(len(x))[:, None] > chance).sum(1), len(SAGE) - 1) if only is None else np.full(len(x), only)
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
    foot = foot[(linear(road, foot[:, 0], foot[:, 2]) < 34.0) & (foot[:, 8] * len(SAGE) < 13.0)]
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

    # Nothing grows on the road or hangs far over it: the plan's cells of a metre had let some seventy tufts onto the asphalt.
    for name, reach_out in (("verge_clump", 0.20), ("thatch", 1.00), ("sage", 0.50), ("rabbitbrush", 0.50), ("tuft", 0.20)):
        q = lists[name].astype(np.float64)
        lists[name] = lists[name][off_asphalt(q[:, 0], q[:, 2]) > 0.02 + reach_out * q[:, 4]]

    # What stands where road_edge.py has raised the gravel over the terrain (the bend's slopes, the strips' ends) stands on the gravel.
    raised = os.path.join(home, "Road", "shaped.npz")
    if os.path.exists(raised):
        points = np.load(raised)["points"].astype(np.float64)
        over = points[:, 1] - linear(ground, points[:, 0], points[:, 2])
        gravel = cKDTree(points[over > 0.0][:, [0, 2]])
        for name, rows in lists.items():
            gap, nearest = gravel.query(rows[:, [0, 2]].astype(np.float64), distance_upper_bound=0.13)
            on = np.isfinite(gap)
            rows[on, 1] += over[over > 0.0][nearest[on]].astype(np.float32)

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
