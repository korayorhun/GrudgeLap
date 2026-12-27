"""What each car's mirrors see of the car itself: python car_mirror_own.py [keys] (all of them without), after a car's file in Import/World/Cars has changed its back or its sides.

The game has one camera for the road behind, 2.7 m behind the glass so that the cabin does not fill it (AGlpGame::FitOutCockpit). Bare on the glass it read as a screen, not as a mirror. These pictures
lie over it (build_scene.py, mirror_view_material; world/cars.py gives every glass its row and its car's numbers):

  Import/Cabin/Textures/mirror_own.png     the inner mirror, a row a car (KEYS of cars.py), across the glass as the driver sees it: the lining, the rear pillars, the headrests, the engine's cover. The
                                           colour already lit as the cabin's surfaces are (CABIN_FILL_HLSL without the hour's light), halved, times the coverage; the coverage in alpha.
  Import/Cabin/Textures/mirror_flank.png   what wears the paint, whose colour the player may choose. The first two quarters of a row are the outer mirrors, left and right: the strip of the car's own
                                           side at the inner edge, R how much of it is paint, G its light, B how much it mirrors the land, alpha its coverage. The other half lies over the inner
                                           mirror's row: R the light on the deck's and the wings' paint, G how much of the sky it mirrors.
  Import/Cabin/mirrors.json                per car: its row, how far the outer mirrors are turned out (rad), its paint as it stands on the strip (linear).

A flat glass of this size shows little more than the rear window, and half of a car's mirrors are not even aimed at it: the picture is therefore taken with a wider angle than the glass has, aimed and
widened until the window takes OPEN of the glass. Drawn by numpy from the level's own file, no graphics card."""
import io
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from prepare_car_model import load, world_matrices  # noqa: E402
from prepare_model_car import read_accessor  # noqa: E402
sys.path.insert(0, HERE)
from cars_join import lie_in, pieces  # noqa: E402

IMPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import")
CABIN = os.path.join(IMPORT, "Cabin")
KEYS = ("flat12", "v8", "hothatch", "five", "turbohatch", "saloon", "estate", "fleet", "458", "bravohgt", "bravo16", "leoncupra", "brz", "clio")      # cars.py's, whose order is the catalogue's
ROWS = 16
WIDE, TALL = 1024, 256       # a row's pixels
OPEN = 0.77                  # share of the inner glass that shows the road
STRIP = 0.115                # share of an outer glass that shows the car's own side
SPAN = 0.250, 0.180          # metres of outer glass a picture covers, more than any of them has
FINE = 3                     # each pixel's samples each way
CABIN_LIGHT = 0.3 * 1.5      # what M_MirrorView gives these pictures of the day outside: CabinFill (GlpGame.h) and half as much again
OUTDOORS = 0.65 / CABIN_LIGHT                                 # what stands outside is lit by the whole day
# Left out of the inner mirror: pieces of these materials that lie altogether in a box. The Delta's rear wiper, seen edge on, was a pile of slabs with daylight between them.
LEFT_OUT = {"five": (("detail_1", "Chrome_Detail"), (-0.50, 0.30, 1.88), (0.25, 0.43, 2.08))}
SMALL = 0.30                 # metres: what is shorter and wears no paint (a handle, a vent, a lamp's rim) is left out of the outer mirrors, where it was a black crumb on the car's side, a few pixels large
CLEAN = 9                    # pixels of a strip: what is narrower than half of that (a chink between two panels, the teeth where two of them run through each other) goes under in what is round it
EVEN = ("v8",)                                                # cars whose old roof hangs in coarse pieces under the new header: its edge is drawn as one curve (even_top)

unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
linear = lambda a: np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
encoded = lambda a: np.where(a <= 0.0031308, a * 12.92, 1.055 * np.clip(a, 0, None) ** (1 / 2.4) - 0.055)


class Car:
    """A level file's triangles in the car's own frame (x right, y up, z back) with their surfaces."""

    def __init__(self, path):
        self.key = os.path.splitext(os.path.basename(path))[0].removeprefix("car_")
        doc, blob = load(path)
        worlds, parents = world_matrices(doc)
        home = np.linalg.inv(next(worlds[i] for i, n in enumerate(doc["nodes"]) if n.get("name") == "PlayerCar" and i in worlds))
        table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
        self.materials, pictures = [], {}

        def picture(ref):
            """A colour map, a few hundred pixels wide: the mirror shows no more of it."""
            source = doc["textures"][ref["index"]].get("source") if ref else None
            if source is None:
                return None
            if source not in pictures:
                view = doc["bufferViews"][doc["images"][source]["bufferView"]]
                at = view.get("byteOffset", 0)
                image = Image.open(io.BytesIO(bytes(blob[at:at + view["byteLength"]]))).convert("RGBA")
                image.thumbnail((512, 512), Image.BOX)
                a = np.asarray(image, np.float32) / 255.0
                pictures[source] = np.dstack([linear(a[..., :3]), a[..., 3]])
            return pictures[source]

        for m in doc.get("materials", []):
            pbr, extras, name = m.get("pbrMetallicRoughness", {}), m.get("extras", {}), m.get("name", "")
            base = np.array(pbr.get("baseColorFactor", (1, 1, 1, 1)), float)
            row = table.get(extras.get("surface"), {}) if name.startswith("C_") else {}
            self.materials.append({"name": name, "base": base[:3] * row.get("mean", 1.0), "map": picture(pbr.get("baseColorTexture")), "metal": pbr.get("metallicFactor", 1.0) if not row else 0.0,
                                   "clear": name.startswith(("GLP_Glass", "GLP_Lens")) or m.get("alphaMode") == "BLEND", "paint": name.startswith("GLP_Paint"), "inside": name.startswith("C_") or name == "GLP_Lining"})
        store = {k: [] for k in "PNUCTMW"}
        self.who, self.at, n = [], {}, 0
        for i, world in worlds.items():
            node, way, k = doc["nodes"][i], [], i
            while k is not None:
                way.append(doc["nodes"][k].get("name", ""))
                k = parents.get(k)
            path_ = "/".join(reversed(way))
            matrix = home @ world
            self.at.setdefault(node.get("name", ""), matrix)
            if "mesh" not in node or "/Outside" in path_:                # the driver's figure is not in his own mirror
                continue
            for p in doc["meshes"][node["mesh"]]["primitives"]:
                a = p["attributes"]
                q = read_accessor(doc, blob, a["POSITION"]).astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
                t = read_accessor(doc, blob, p["indices"]).astype(np.int64).ravel().reshape(-1, 3)
                c = read_accessor(doc, blob, a["COLOR_0"]).astype(float) if "COLOR_0" in a else np.ones((len(q), 4))
                store["P"].append(q)
                store["N"].append(unit(read_accessor(doc, blob, a["NORMAL"]).astype(float) @ np.linalg.inv(matrix[:3, :3])))
                store["U"].append(read_accessor(doc, blob, a["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in a else np.zeros((len(q), 2)))
                store["C"].append(np.c_[c, np.ones(len(c))] if c.shape[1] == 3 else c)
                store["T"].append(t + n)
                store["M"].append(np.full(len(t), p["material"]))
                store["W"].append(np.full(len(t), len(self.who)))
                self.who.append(path_)
                n += len(q)
        self.P, self.N, self.U, self.C, self.T, self.M, self.W = (np.concatenate(store[k]) for k in "PNUCTMW")

    def part(self, word):
        return np.array([word in w for w in self.who])[self.W]

    def among(self, what):
        return np.array([m[what] for m in self.materials])[self.M]


def draw(X, Y, z, T, W, H):
    """The nearest triangle at every pixel of a W x H picture and its corners' weights there: (pixels, triangles, weights). X, Y in pixels, z the depth."""
    ok = (z[T] > 1e-3).all(1)
    x, y = X[T], Y[T]
    turn = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    ok &= (x.max(1) > 0) & (x.min(1) < W) & (y.max(1) > 0) & (y.min(1) < H) & (np.abs(turn) > 1e-9)
    chosen = np.flatnonzero(ok)
    x, y, turn = x[chosen], y[chosen], turn[chosen]
    x0, y0 = np.maximum(np.floor(x.min(1)), 0).astype(int), np.maximum(np.floor(y.min(1)), 0).astype(int)
    x1, y1 = np.minimum(np.ceil(x.max(1)), W).astype(int), np.minimum(np.ceil(y.max(1)), H).astype(int)
    size, near = np.maximum(x1 - x0, y1 - y0), 1 / z[T[chosen]]
    best, hit, second, third = np.zeros(W * H), np.full(W * H, -1), np.zeros(W * H), np.zeros(W * H)

    def lay(k, px, py):
        cx, cy = px + 0.5, py + 0.5
        a = ((x[k, 1] - cx) * (y[k, 2] - cy) - (x[k, 2] - cx) * (y[k, 1] - cy)) / turn[k]
        b = ((x[k, 2] - cx) * (y[k, 0] - cy) - (x[k, 0] - cx) * (y[k, 2] - cy)) / turn[k]
        c = 1 - a - b
        g = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6) & (px < W) & (py < H)
        k, a, b, c, p = k[g], a[g], b[g], c[g], py[g] * W + px[g]
        d = a * near[k, 0] + b * near[k, 1] + c * near[k, 2]
        g = d > best[p]
        k, p, d, b, c = k[g], p[g], d[g], b[g], c[g]
        o = np.argsort(d, kind="stable")
        best[p[o]], hit[p[o]], second[p[o]], third[p[o]] = d[o], k[o], b[o], c[o]

    low = 0
    for s in (1, 2, 3, 4, 6, 8, 12, 16, 24, 32):
        k = np.flatnonzero((size > low) & (size <= s))
        low = s
        if len(k):
            for dy in range(s):
                for dx in range(s):
                    lay(k, x0[k] + dx, y0[k] + dy)
    for k in np.flatnonzero(size > 32):
        gx, gy = np.meshgrid(np.arange(x0[k], x1[k]), np.arange(y0[k], y1[k]))
        lay(np.full(gx.size, k), gx.ravel(), gy.ravel())
    seen = np.flatnonzero(hit >= 0)
    k = chosen[hit[seen]]
    w = np.stack([1 - second[seen] - third[seen], second[seen], third[seen]], 1) / z[T[k]]
    return seen, k, w / w.sum(1, keepdims=True)


def surface(car, k, w, eye):
    """At points of triangles k: albedo, normal turned to the eye, the vertex colours' occlusion, the cosine to the eye."""
    T = car.T[k]
    mix = lambda A: (A[T] * w[..., None]).sum(1)
    n, uv, c, v = unit(mix(car.N)), mix(car.U), mix(car.C), unit(eye - mix(car.P))
    n = np.where(((n * v).sum(1) < 0)[:, None], -n, n)
    colour = np.zeros((len(k), 3))
    for m in np.unique(car.M[k]):
        g, look = car.M[k] == m, car.materials[m]
        colour[g] = look["base"]
        if look["map"] is not None:
            h, wide = look["map"].shape[:2]
            colour[g] *= look["map"][np.floor((uv[g, 1] % 1.0) * h).astype(int) % h, np.floor((uv[g, 0] % 1.0) * wide).astype(int) % wide, :3]
    return colour * c[:, :3], n, c[:, 3], np.clip((n * v).sum(1), 0, 1)


def shrunk(a, W, H):
    return a.reshape(H, FINE, W, FINE, -1).mean((1, 3))


def spread(mask, r):
    """A mask grown by r pixels to every side; what lies beyond the picture's edge does not count."""
    padded, near = np.pad(mask, r), np.zeros_like(mask)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            near |= padded[dy:dy + mask.shape[0], dx:dx + mask.shape[1]]
    return near


def slits(cover):
    """The pixels that let through what no window shows: chinks between the lining and the panes, half a pixel to a few wide, which the flood of a wide window does not reach."""
    open_ = ~spread(~spread(cover < 0.5, 3), 3)                         # without the wires that warm a rear window (the Delta's)
    sheet = Image.fromarray(np.uint8(open_) * 255).copy()               # a copy: a picture over an array's memory cannot be painted
    for y in range(16, TALL, 32):
        for x in range(16, WIDE, 32):
            if sheet.getpixel((x, y)) == 255 and open_[max(y - 12, 0):y + 12, max(x - 12, 0):x + 12].all():
                ImageDraw.floodfill(sheet, (x, y), 128)
    return (cover < 0.999) & ~spread(np.asarray(sheet) == 128, 2)       # the window's own soft edge stays as it is


def wires(cover):
    """The pixels of a rear window's heating wires: covered, with open window five pixels above and below. A tenth of a millimetre of print, which the models have as rods."""
    far = np.full((5, cover.shape[1]), 1.0)
    return (cover > 0) & (np.vstack([far, cover[:-5]]) < 0.34) & (np.vstack([cover[5:], far]) < 0.34)


def even_top(row):
    """The header's lower edge as one easy curve that runs along the lowest of what hangs there; above it all is shut, in the header's own tone."""
    open_ = row[..., 3] < 0.5
    clear = np.lib.stride_tricks.sliding_window_view(open_, 16, axis=0).all(-1)            # sixteen open pixels one under the other: the window, not a chink
    edge, found = clear.argmax(0).astype(float), clear.any(0)
    x = np.linspace(-1, 1, WIDE)
    curve = np.polyval(np.polyfit(x[found], edge[found], 6), x)
    for _ in range(12):                                                                     # up against the lowest steps, without a jump at any of them
        curve = np.polyval(np.polyfit(x[found], np.maximum(edge, curve)[found], 6), x)
    curve += max(0.0, float((edge - curve)[found].max()))
    shut = np.clip(curve[None] - np.arange(TALL)[:, None], 0, 1)
    band = ~open_ & (np.arange(TALL)[:, None] < curve[None])
    tone = np.median(row[band][:, :3], axis=0) if band.any() else np.zeros(3)
    more = np.clip(shut - row[..., 3], 0, 1)[..., None]
    return np.concatenate([row[..., :3] + tone * more, row[..., 3:] + more], -1)


def inner(car):
    """The inner mirror's row (TALL, WIDE, 4), what of it is paint (TALL, WIDE, 2) and a line that says how it was aimed."""
    eye = car.at["Eye"][:3, 3]
    glass = car.part("MirrorGlass")
    a, b, c = (car.P[car.T[glass][:, i]] for i in range(3))
    normals = np.cross(b - a, c - a)
    area = np.linalg.norm(normals, axis=1)
    normal = unit(normals.sum(0))
    middle = ((a + b + c) / 3 * area[:, None]).sum(0) / area.sum()
    normal = normal if normal @ (eye - middle) > 0 else -normal
    up = unit(np.array([0, 1.0, 0]) - normal * normal[1])
    right = np.cross(up, normal)                                     # the driver's right
    corners = car.P[np.unique(car.T[glass])] - middle
    half = np.array([np.abs(corners @ right).max(), np.abs(corners @ up).max()])
    behind = eye - 2 * ((eye - middle) @ normal) * normal              # his eye's image, from where the glass is a window into the car
    drawn = ~glass & ~car.part("Cabin_Mirror") & ~car.part("/Steering") & ~car.part("/Wheel") & ~car.part("Needle_") & ~car.part("Live_") & ~car.among("clear")
    drawn &= ((car.P[car.T] - middle) @ normal > 0.02).all(1)
    if car.key in LEFT_OUT:
        names, low, high = LEFT_OUT[car.key]
        worn = np.flatnonzero(np.isin([m["name"] for m in car.materials], names)[car.M])
        drawn[worn[lie_in(car.P[car.T[worn]], low, high)]] = False
    T, pick = car.T[drawn], np.flatnonzero(drawn)
    # Straight back along the car, as the game's camera looks: what lies across the car lies level on the glass, along with the land. Metres on a plane as far off as the glass, right and down.
    rays, far = car.P - behind, np.linalg.norm(middle - behind)
    depth = rays[:, 2]
    safe = np.maximum(depth, 1e-4)
    across, along = rays[:, 0] * far / safe, -rays[:, 1] * far / safe

    def taken(at, wide, W, H):
        size = half * wide
        return draw((across - at[0] + size[0]) / (2 * size[0]) * W, (along - at[1] + size[1]) / (2 * size[1]) * H, depth, T, W, H)

    # Aimed on a wide view: the frame of the glass's shape that shows most of the road, a little more of the car above than below, the same at both sides.
    reach, W, H = 5.0, 1000, 400
    seen, _, _ = taken((0, 0), reach, W, H)
    shut = np.zeros(W * H)
    shut[seen] = 1
    shut = shut.reshape(H, W)
    total = np.pad(shut.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    box = lambda x0, y0, x1, y1: total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0]
    centre = (-behind[0] * far / (far + 1.6) / (half[0] * reach) + 1) * W / 2      # the car's middle line where the rear window is
    found = None
    for wide in np.arange(0.70, 3.2, 0.04):
        w, h = int(round(W * wide / reach)), int(round(H * wide / reach))
        x0, y0 = np.meshgrid(np.arange(0, W - w, 2), np.arange(0, H - h, 2))
        share = box(x0, y0, x0 + w, y0 + h) / (w * h)
        left = box(x0, y0, x0 + w // 2, y0 + h) / (w * h)
        top = box(x0, y0, x0 + w, y0 + h // 2) / (w * h)
        # Through the rear window and no other: the frame's middle stays by the car's own middle line, which the mirrored eye sees between the pillars, and does not climb over the roof.
        aside, below = np.abs(x0 + w / 2 - centre) / w, ((y0 + h / 2) / H * 2 - 1) * half[1] * reach
        cost = share + 0.35 * np.abs(2 * left - share) + 0.2 * np.abs(top - 0.62 * share) + np.where((aside > 0.45) | (below < -0.03) | (below > 0.07), 10.0, 0.05 * aside)
        i = np.unravel_index(np.argmin(cost), cost.shape)
        if found is None or share[i] <= 1 - OPEN:
            found = wide, ((x0[i] + w / 2) / W * 2 - 1) * half[0] * reach, ((y0[i] + h / 2) / H * 2 - 1) * half[1] * reach, 1 - share[i]
        elif found[3] > OPEN and share[i] > 1 - OPEN:
            break
    wide, at = found[0], found[1:3]
    W, H = WIDE * FINE, TALL * FINE
    seen, k, w = taken(at, wide, W, H)
    colour, n, shade, facing = surface(car, pick[k], w, behind)
    inside = car.among("inside")[pick[k]]
    # The roof's own sheet over the window is seen from below, where the game draws it as dark lining (paint_finish); the deck and the wings stand outside.
    roof = car.among("paint")[pick[k]] & ((car.P[car.T[pick[k]]] * w[..., None]).sum(1)[:, 1] > middle[1] - 0.03)
    colour[roof], shade[roof], inside = 0.03, 0.3, inside | roof
    paint = car.among("paint")[pick[k]] & ~roof
    light = 0.3 + 0.7 * np.clip(n[:, 1] * 0.5 + 0.5, 0, 1)
    out, worn = np.zeros((W * H, 4)), np.zeros((W * H, 2))
    out[seen, :3], out[seen, 3] = colour * (np.where(paint, 0, np.where(inside, shade, OUTDOORS)) * light)[:, None], 1
    coat = 0.04 + 0.96 * (1 - facing) ** 5                              # a deck seen this flat gives back more of the sky than of its paint
    worn[seen, 0], worn[seen, 1] = np.where(paint, light * (1 - coat), 0), np.where(paint, coat, 0)
    row = shrunk(out, WIDE, TALL)
    row[slits(row[..., 3]), 3] = 1.0                                    # its colour, so far times its coverage, stays: a dark joint
    row[wires(row[..., 3])] *= 0.3                                      # nine black strings across the Lancia's mirror
    row = even_top(row) if car.key in EVEN else row
    return row, shrunk(worn, WIDE, TALL), f"{wide:.2f} times the glass's own angle, aimed {1000 * at[0]:+.0f} mm across and {1000 * at[1]:+.0f} mm down it, {100 * (1 - row[..., 3].mean()):.0f} % road"


def outer(car, side):
    """An outer mirror's strip (TALL, WIDE / 2, 4), how far it is turned out, and its paint's colour; None without the mirror."""
    glass = car.part("WingGlassL" if side < 0 else "WingGlassR")
    if not glass.any():
        return None
    points = np.unique(car.T[glass])
    P, U = car.P[points], car.U[points]
    fit, *_ = np.linalg.lstsq(np.c_[U, np.ones(len(U))], P, rcond=None)      # the place of a texture coordinate on the glass
    middle, half = fit[2], np.ptp(U, axis=0) / 2
    drawn = ~glass & ~car.part("Mirror") & ((car.P[car.T][:, :, 2] - middle[2]) > 0.12).all(1) & (np.abs(car.P[car.T][:, :, 0]) > 0.35).all(1)
    bare = np.flatnonzero(drawn & ~car.among("paint") & ~car.among("clear"))
    piece = pieces(car.P[car.T[bare]])
    low, high = np.full((piece.max() + 1, 3), 9.0), np.full((piece.max() + 1, 3), -9.0)
    for corner in range(3):
        np.minimum.at(low, piece, car.P[car.T[bare][:, corner]])
        np.maximum.at(high, piece, car.P[car.T[bare][:, corner]])
    drawn[bare[np.linalg.norm(high - low, axis=1)[piece] < SMALL]] = False
    T, pick = car.T[drawn], np.flatnonzero(drawn)
    rays = car.P - middle
    back, down = unit(np.array([0, -math.sin(0.03), math.cos(0.03)])), np.array([0, -math.cos(0.03), -math.sin(0.03)])      # the game's camera looks a touch down
    z = rays @ back
    safe = np.maximum(z, 1e-4)
    left, fall = np.arctan(-rays[:, 0] / safe), np.arctan((rays @ down) / safe)

    def taken(turn, W, H):
        # M_MirrorView: Left = -turn * Side - 2.3 u, Down = 2.3 v.
        return draw(((-turn * side - left) / 2.3 / SPAN[0] + 0.5) * W, (fall / 2.3 / SPAN[1] + 0.5) * H, z, T, W, H)

    def share(turn):
        W, H = 250, 90
        seen, _, _ = taken(turn, W, H)
        shut = np.zeros(W * H)
        shut[seen] = 1
        u, v = (np.meshgrid((np.arange(W) + 0.5) / W - 0.5, (np.arange(H) + 0.5) / H - 0.5))
        on = (np.abs(u.ravel() * SPAN[0]) < half[0]) & (np.abs(v.ravel() * SPAN[1]) < half[1])
        return shut[on].mean()

    # Turned in from "his own car just out of it" until the strip has its share; a wide haunch (the Testarossa) has it without.
    low, high = 0.02, 0.26
    for _ in range(9):
        turn = (low + high) / 2
        low, high = (turn, high) if share(turn) > STRIP else (low, turn)
    turn = (low + high) / 2
    W, H = WIDE // 2 * FINE, TALL * FINE
    seen, k, w = taken(turn, W, H)
    colour, n, _, facing = surface(car, pick[k], w, middle)
    paint, clear = car.among("paint")[pick[k]], car.among("clear")[pick[k]]
    colour[clear] = 0.02                                                # a side window from outside is dark
    # Bright where the side turns up to the sky, dark where it falls away under the shoulder: with the half as much between them that a matt surface has, the car's side was one flat patch of colour.
    light = 0.20 + 0.80 * np.clip(n[:, 1] * 0.5 + 0.5, 0, 1) ** 1.8
    tone = colour @ (0.2126, 0.7152, 0.0722)
    out = np.zeros((W * H, 4))
    out[seen, 0], out[seen, 3] = paint, 1
    out[seen, 1] = np.where(paint, light, light * tone)
    out[seen, 2] = np.where(paint | clear, 0.04 + 0.96 * (1 - facing) ** 5, 0.02)
    strip = shrunk(out, WIDE // 2, TALL)
    around = np.pad(strip, ((CLEAN // 2,) * 2, (CLEAN // 2,) * 2, (0, 0)), "edge")
    strip = np.median(np.lib.stride_tricks.sliding_window_view(around, (CLEAN, CLEAN), axis=(0, 1)).reshape(TALL, WIDE // 2, 4, -1), axis=-1)
    hue = np.median(colour[paint], axis=0) if paint.any() else np.array([0.05, 0.05, 0.05])
    return strip, turn, hue, f"{'left' if side < 0 else 'right'} turned out {turn:.3f} rad, {100 * share(turn):.0f} % of it the car's side"


def main():
    keys = [k for k in sys.argv[1:] if "=" not in k] or KEYS
    home = next((a[3:] for a in sys.argv[1:] if a.startswith("to=")), CABIN)      # to=<folder>: a trial, beside the game's files
    folder = os.path.join(home, "Textures")
    os.makedirs(folder, exist_ok=True)
    files = [os.path.join(folder, "mirror_own.png"), os.path.join(folder, "mirror_flank.png")]
    sheets = [np.array(Image.open(f).convert("RGBA")) if os.path.exists(f) else np.zeros((ROWS * TALL, WIDE * (1 + i), 4), np.uint8) for i, f in enumerate(files)]
    record = os.path.join(home, "mirrors.json")
    said = json.load(open(record, encoding="utf-8")) if os.path.exists(record) else {}
    for key in keys:
        path = os.path.join(IMPORT, "World", "Cars", f"car_{key}.glb")
        if not os.path.exists(path):
            continue
        began, row = time.time(), KEYS.index(key)
        rows = slice(row * TALL, (row + 1) * TALL)
        car = Car(path)
        entry = {"row": row}
        if car.part("MirrorGlass").any():
            picture, worn, line_ = inner(car)
            sheets[1][rows, WIDE:] = np.dstack([np.round(worn * 255), np.zeros((TALL, WIDE)), np.full((TALL, WIDE), 255)])
            sheets[0][rows] = np.round(np.dstack([encoded(np.clip(picture[..., :3] * 0.5, 0, 1)), picture[..., 3]]) * 255)
            print(f"{key}: inner {line_}")
        for i, side in enumerate((-1, 1)):
            made = outer(car, side)
            half = slice(i * WIDE // 2, (i + 1) * WIDE // 2)
            sheets[1][rows, half] = 0
            if made is None:
                continue
            strip, turn, hue, line_ = made
            sheets[1][rows, half] = np.round(np.clip(strip, 0, 1) * 255)
            entry["turn" + "LR"[i]] = round(float(turn), 4)
            entry["paint"] = [round(float(v), 4) for v in hue]
            print(f"{key}: {line_}")
        said[key] = entry
        print(f"{key}: {time.time() - began:.0f} s", flush=True)
    for file, sheet in zip(files, sheets):
        Image.fromarray(sheet).save(file + ".part", format="PNG")
        os.replace(file + ".part", file)
    with open(record + ".part", "w", encoding="utf-8", newline="\n") as f:
        json.dump(said, f, indent=1)
    os.replace(record + ".part", record)


if __name__ == "__main__":
    main()
