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
from leaf_wood import read
from plan import OUTER_HALF, OUTER_STEP, noise, smooth

COTTONWOODS = 6      # models of them (dress.py: woody_cottonwood_[efghij])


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
    lay(1.3, 2.5, 4.8, 0.92, shrink=0.62, kinds=("grass_tall", "grass_dry"))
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
