"""Packs the simulated fire, smoke, dust and steam (crash_fluid.py) into the sheets the game draws, and draws the pictures that hurt paint and cracked glass wear.

Usage: python crash_sheets.py <folder with crash_fluid.py's output> [<name...>]     names: burst engine puff dirt steam paint glass bits (all of them without names)

A sheet is 64 pictures, eight in a row, in three textures of numbers (no sRGB): <name>_a: red what the smoke covers, green its own glow (the red light's cube root over GLOW cd/m2), blue
how yellow that glow is (green light over red, doubled); <name>_b: the light it sends to the eye when lit from its right, left, top and bottom; <name>_c: how it moves across the
picture and up it (m/s over MOTION, half is still), lit from behind, lit from the eye's side. <name>.json says how large and how fast. All of it is this repository's own work.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import", "World", "Crash")
GLOW = 60000.0
MOTION = 12.0
# Tile width and height of _a; _b and _c are half of it for the fires, whose light is their own, and for the dust.
TILES = {"burst": (512, 512, 2), "engine": (256, 512, 2), "puff": (256, 256, 1), "dirt": (512, 256, 2), "steam": (256, 512, 2)}
NARROW = {"burst": 0.30, "puff": 0.50, "dirt": 0.38}      # what grows is drawn through a window that grows with it: the first picture's share of the last one's size, on the ground's middle
GROWS = 0.85


def resized(picture, wide, high, share=1.0):
    """A picture of float channels to another size: averaged when it gets smaller, bicubic when larger. share: only the window that wide and high, on the middle of the lower edge."""
    h, w, n = picture.shape
    box = (w * (0.5 - share / 2), h * (1.0 - share), w * (0.5 + share / 2), h)
    shrink = wide < w * share
    return np.stack([np.asarray(Image.fromarray(picture[..., k].astype(np.float32)).resize((wide, high), Image.Resampling.BOX if shrink else Image.Resampling.BICUBIC, box=box)) for k in range(n)], -1)


def loop(seen, light, pictures=64, blend=16):
    """A stretch of a steady fire that ends where it begins: its last pictures are blended into what came before its first."""
    n = len(seen)
    start = n - pictures
    blend = min(blend, start)
    seen, light = seen.astype(np.float32), light.astype(np.float32)
    out_s, out_l = seen[start:].copy(), light[start:].copy()
    for k in range(blend):
        a = (k + 1) / (blend + 1)
        at = pictures - blend + k
        out_s[at] = out_s[at] * (1 - a) + seen[start - blend + k] * a
        out_l[at] = out_l[at] * (1 - a) + light[start - blend + k] * a
    return out_s, out_l


def sheet(name, source):
    info = json.load(open(os.path.join(source, f"{name}.json")))
    data = np.load(os.path.join(source, f"{name}_0.npz"))
    seen, light = data["seen"], data["light"]
    rate = info["rate"]
    if name == "engine":
        seen, light = loop(seen, light)
    elif len(seen) > 64:
        pick = np.round(np.linspace(0, len(seen) - 1, 64)).astype(int)
        rate *= 63.0 / (len(seen) - 1)
        seen, light = seen[pick], light[pick]
    wide, tall = info["size"][0], info["size"][2]
    tw, th, half = TILES[name]
    narrow = NARROW.get(name, 1.0)
    a, b, c = np.zeros((th * 8, tw * 8, 4), np.float32), np.zeros((th * 8 // half, tw * 8 // half, 4), np.float32), np.zeros((th * 8 // half, tw * 8 // half, 4), np.float32)
    c[..., :2] = 0.5
    most = max(float(np.quantile(light.astype(np.float32).max((1, 2)), 1.0)), 1e-3)
    share = 1.0 / most
    for k in range(min(len(seen), 64)):
        s, l = seen[k].astype(np.float32), light[k].astype(np.float32)
        y, x = k // 8, k % 8
        window = narrow + (1.0 - narrow) * (k / 63.0) ** GROWS
        # The movement is only known where there is something to see: it is spread out from there, weighed by what is seen, so that a filtered edge does not read "still".
        weight = np.maximum(s[..., 6:7], 0.0)
        flow = s[..., 4:6] * weight
        small = resized(np.concatenate([flow, weight], -1), tw // half, th // half, window)
        blur = np.stack([np.asarray(Image.fromarray(small[..., q].astype(np.float32)).filter(ImageFilter.GaussianBlur(3))) if False else small[..., q] for q in range(3)], -1)
        wide_f, wide_w = blur[..., :2].copy(), blur[..., 2].copy()
        for reach in (2, 4, 8, 16):
            f2, w2 = wide_f, wide_w
            for axis in (0, 1):
                f2 = (np.roll(f2, reach, axis) + 2 * f2 + np.roll(f2, -reach, axis)) / 4
                w2 = (np.roll(w2, reach, axis) + 2 * w2 + np.roll(w2, -reach, axis)) / 4
            wide_f, wide_w = blur[..., :2] + 0.02 * f2, blur[..., 2] + 0.02 * w2
        motion = wide_f / np.maximum(wide_w, 1e-6)[..., None]
        big = resized(s[..., :4], tw, th, window)
        glow = np.maximum(big[..., 1:4], 0.0) * 1000.0
        # A few pixels at a tile's rim are left empty, or its neighbour shows there from afar.
        rim = np.minimum.outer(np.minimum(np.arange(th), 1e9), np.full(tw, 1e9))
        edge = np.clip(np.minimum(np.arange(tw), np.arange(tw)[::-1]) / 6.0 - 0.3, 0, 1)[None, :] * np.clip(np.arange(th) / 6.0 - 0.3, 0, 1)[:, None]
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 0] = np.clip(big[..., 0], 0, 1) * edge
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 1] = np.clip(glow[..., 0] / GLOW, 0, 1) ** (1 / 3) * edge
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 2] = np.clip(2.0 * glow[..., 1] / np.maximum(glow[..., 0], 1.0), 0, 1)
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 3] = 1.0
        lit = np.clip(resized(l, tw // half, th // half, window) * share, 0, 1)
        cut = (slice(y * th // half, (y + 1) * th // half), slice(x * tw // half, (x + 1) * tw // half))
        b[cut] = lit[..., [0, 1, 2, 3]]
        c[cut] = np.concatenate([np.clip(motion / MOTION * 0.5 + 0.5, 0, 1), lit[..., [4, 5]]], -1)
    os.makedirs(OUT, exist_ok=True)
    for part, picture in (("a", a), ("b", b), ("c", c)):
        Image.fromarray(np.round(picture * 255.0).astype(np.uint8), "RGBA").save(os.path.join(OUT, f"{name}_{part}.png"), compress_level=3)
    json.dump({"pictures": min(len(seen), 64), "rate": rate, "wide": wide, "tall": tall, "light": most, "glow": GLOW, "motion": MOTION, "narrow": narrow}, open(os.path.join(OUT, f"{name}.json"), "w"))
    print(f"{name}: {len(seen)} pictures of {seen.shape[2]} x {seen.shape[1]} into tiles of {tw} x {th}, {rate:.1f} a second, {wide:.1f} x {tall:.1f} m, brightest light {most:.2f}, glow {float(seen[..., 1].max()):.0f} thousand cd/m2")


def waves(n, longest, octaves, seed, stretch=(1.0, 1.0), fall=1.0):
    """Noise that repeats: n pixels a side, its longest waves so many pixels; 0 to 1, flat in its distribution."""
    rng = np.random.default_rng(seed)
    fy, fx = np.fft.fftfreq(n)[:, None] * stretch[1], np.fft.rfftfreq(n)[None, :] * stretch[0]
    f = np.maximum(np.sqrt(fx * fx + fy * fy), 1e-9)
    band = np.where((f > 1.0 / longest) & (f < 2.0 ** octaves / longest), f ** -fall, 0.0)
    made = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((n, n))) * band, (n, n))
    order = np.empty(n * n)
    order[np.argsort(made.ravel())] = np.linspace(0, 1, n * n)
    return order.reshape(n, n)


def paint(n=1024):
    """What a knock leaves of paint, a 60 cm square that repeats: red the order in which the scrape takes it off (long scores along the car, few of them deep), green the order in which
    it flakes (chips with sharp rims), blue and alpha the slopes of the small dents and wrinkles between the great folds."""
    rng = np.random.default_rng(7)
    canvas = np.zeros((n, n), np.float32)
    # Scores: thousands of lines nearly along the car, each with its own depth, some of them in sheaves as a wall's grit makes them.
    big = 2
    picture = Image.new("F", (n * big, n * big), 0.0)
    draw = ImageDraw.Draw(picture)
    for sheaf in range(420):
        y, x, tilt, deep = rng.random() * n * big, rng.random() * n * big, rng.normal(0, 0.035), rng.random() ** 1.6
        for line in range(rng.integers(1, 9)):
            length = n * big * rng.uniform(0.05, 0.6)
            dy = rng.normal(0, 14 * big / 2)
            value = float(np.clip(deep * rng.uniform(0.55, 1.0), 0, 1))
            width = 1 if rng.random() < 0.85 else int(rng.integers(2, 5))
            for ox in (0, -n * big, n * big):
                for oy in (0, -n * big, n * big):
                    a = (x + ox, y + dy + oy)
                    b = (x + ox + length, y + dy + oy + length * tilt + rng.normal(0, 1.0))
                    if min(a[0], b[0]) < n * big and max(a[0], b[0]) > 0 and -9 < a[1] < n * big + 9:
                        draw.line([a, b], fill=value, width=width)
    canvas = np.asarray(picture.resize((n, n), Image.Resampling.BOX), np.float32)
    smear = waves(n, 260, 6, 3, (5.0, 1.0), 1.1)
    scrape = np.clip(0.55 * smear + 0.45 * (1.0 - canvas), 0, 1)          # low goes first
    chips = waves(n, 90, 5, 4, (1.0, 1.0), 1.25)
    # Wrinkles: flat facets that meet in creases, from the nearest of scattered points.
    from scipy.spatial import cKDTree
    height = np.zeros((n, n))
    yy, xx = np.mgrid[0:n, 0:n]
    at = np.stack([yy.ravel(), xx.ravel()], 1)
    for count, size in ((46, 1.0), (170, 0.42), (520, 0.16)):
        p = rng.random((count, 2)) * n
        around = np.concatenate([p + np.array([i, j]) * n for i in (-1, 0, 1) for j in (-1, 0, 1)])
        tilt = np.tile(rng.normal(0, 1, (count, 2)), (9, 1))
        up = np.tile(rng.normal(0, 14, count), 9)
        d, k = cKDTree(around).query(at, k=3)
        w = np.maximum(d.max(1, keepdims=True) * 1.02 - d, 0) ** 2 + 1e-9
        plane = (tilt[k] * (at[:, None, :] - around[k])).sum(-1) * 0.55 + up[k]
        height += size * ((w * plane).sum(1) / w.sum(1)).reshape(n, n) * 0.5
    height = np.asarray(Image.fromarray(height.astype(np.float32)).filter(ImageFilter.GaussianBlur(1.2)) if False else height, np.float32)
    sx, sy = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / 2, (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / 2
    top = np.quantile(np.abs(np.stack([sx, sy])), 0.995)
    slopes = [np.clip(s / top * 0.5 + 0.5, 0, 1) for s in (sx, sy)]
    Image.fromarray(np.round(np.stack([scrape, chips, *slopes], -1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "hurt.png"))
    print("hurt.png: scores, chips and wrinkles", n)


def glass(n=2048, metres=1.7):
    """A windscreen's web round the place it was struck, a square of 1.7 m: laminated glass cracks in rays from there and in rings between them, finer and finer towards the middle.
    Red the cracks themselves (their width and depth), green how much light each piece of a crack throws back (its own slant, so that some glint and others are dark), blue
    the crushed glass in the middle, alpha the tilt of the pieces between the cracks (what is seen through them jumps a little)."""
    rng = np.random.default_rng(12)
    big = 2
    size = n * big
    px = size / metres                 # pixels a metre
    crack, glint = Image.new("F", (size, size), 0.0), Image.new("F", (size, size), 0.5)
    draw, shine = ImageDraw.Draw(crack), ImageDraw.Draw(glint)
    middle = size / 2

    def line(points, width, deep):
        for a, b in zip(points[:-1], points[1:]):
            slant = float(np.clip(rng.beta(0.7, 1.3), 0, 1))
            # A crack's plane turns as it runs: the light it throws back changes along it.
            shine.line([a, b], fill=slant, width=int(width * px * 3 + 5))
            draw.line([a, b], fill=float(deep), width=max(int(round(width * px)), 1))

    def ray(angle, start, end, bend, step=0.02):
        points, r, turn = [], start, 0.0
        while r < end:
            points.append((middle + math.cos(angle) * r * px, middle + math.sin(angle) * r * px))
            turn = turn * 0.8 + rng.normal(0, bend)
            angle += turn * step / max(r, 0.05)
            r += step * rng.uniform(0.6, 1.4)
        return points, angle

    rays = 34
    angles = np.sort((np.arange(rays) + rng.uniform(-0.36, 0.36, rays)) / rays * 2 * np.pi)
    ends = np.clip(rng.gamma(3.0, 0.16, rays) + 0.12, 0.16, 1.3)
    paths = []
    for angle, end in zip(angles, ends):
        points, _ = ray(angle, 0.012, end, 0.10)
        paths.append(points)
        for k in range(len(points) - 1):
            far = k / max(len(points) - 1, 1)
            line(points[k:k + 2], 0.0011 * (1.25 - far), 1.0 - 0.45 * far)
        # Long ones fork.
        for _ in range(rng.poisson(end * 1.4)):
            at = rng.integers(len(points) // 3, len(points))
            r = 0.012 + (end - 0.012) * at / len(points)
            twig, _ = ray(math.atan2(points[at][1] - middle, points[at][0] - middle) + rng.choice([-1, 1]) * rng.uniform(0.08, 0.25), r, r + rng.uniform(0.08, 0.4), 0.12)
            if len(twig) > 1:
                line([points[at]] + twig[1:], 0.0008, 0.6)
    # Rings: pieces of polygons from ray to ray, closer together towards the middle, with gaps further out.
    radii = [0.018]
    while radii[-1] < 0.62:
        radii.append(radii[-1] * rng.uniform(1.10, 1.24) + 0.006)
    for radius in radii:
        for k in range(rays):
            if ends[k] < radius or ends[(k + 1) % rays] < radius or rng.random() > np.clip(1.12 - radius * 1.35, 0.12, 0.97):
                continue
            def on(path, r):
                i = min(range(len(path)), key=lambda q: abs(math.hypot(path[q][0] - middle, path[q][1] - middle) - r * px))
                return path[i]
            r1, r2 = radius * rng.uniform(0.93, 1.07), radius * rng.uniform(0.93, 1.07)
            a, b = on(paths[k], r1), on(paths[(k + 1) % rays], r2)
            mid = ((a[0] + b[0]) / 2 + rng.normal(0, 0.05) * radius * px, (a[1] + b[1]) / 2 + rng.normal(0, 0.05) * radius * px)
            line([a, mid, b], 0.0009, np.clip(1.0 - radius * 0.7, 0.45, 1.0))
    # The crushed middle: a handful of white dust and splinters.
    crush = Image.new("F", (size, size), 0.0)
    dust = ImageDraw.Draw(crush)
    for _ in range(2600):
        r = abs(rng.normal(0, 0.030)); t = rng.random() * 2 * np.pi
        x, y = middle + math.cos(t) * r * px, middle + math.sin(t) * r * px
        l = rng.uniform(0.001, 0.007) * px; u = rng.random() * np.pi
        dust.line([(x, y), (x + math.cos(u) * l, y + math.sin(u) * l)], fill=float(rng.uniform(0.3, 1.0)), width=int(rng.integers(1, 4)))
    # The pieces between the cracks, each turned a little of its own.
    from scipy import ndimage
    whole = np.asarray(crack.resize((n, n), Image.Resampling.BOX), np.float32)
    label, count = ndimage.label(whole < 0.06)
    turned = np.concatenate([[0.5], np.clip(rng.normal(0.5, 0.16, count), 0, 1)])[label]
    down = lambda im: np.clip(np.asarray(im.resize((n, n), Image.Resampling.BOX), np.float32), 0, 1)
    Image.fromarray(np.round(np.stack([down(crack), down(glint), down(crush), turned], -1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "cracks.png"))
    print(f"cracks.png: {rays} rays, {len(radii)} rings, {count} pieces")


def bits():
    """A splinter of a bumper or a lamp: a flat, slightly bent piece with a broken outline, a centimetre across (the game scales it)."""
    import glb
    rng = np.random.default_rng(3)
    k = 9
    angle = (np.arange(k) + rng.uniform(-0.35, 0.35, k)) / k * 2 * np.pi
    r = rng.uniform(0.55, 1.0, k) * 0.005 * np.array([1.0, 0.7, 1.0, 0.9, 0.55, 1.0, 0.8, 1.0, 0.6])
    rim = np.stack([np.cos(angle) * r, np.zeros(k), np.sin(angle) * r], 1)
    bend = lambda p: p + np.array([0, 1.0, 0]) * (p[:, :1] ** 2 * 60.0)
    top, low = bend(rim) + [0, 0.005, 0], bend(rim) - [0, 0.005, 0]
    position, normal, index = [], [], []
    def face(points):
        n = np.cross(points[1] - points[0], points[2] - points[0]); n = n / max(np.linalg.norm(n), 1e-12)
        start = len(position)
        position.extend(points); normal.extend([n] * len(points))
        index.extend([(start, start + q, start + q + 1) for q in range(1, len(points) - 1)])
    face(top[::-1]); face(low)
    for q in range(k):
        w = (q + 1) % k
        face(np.array([low[q], top[q], top[w], low[w]]))
    writer = glb.Writer()
    position, normal = np.array(position, np.float32), np.array(normal, np.float32)
    writer.mesh("shard", [{"position": position, "normal": normal, "uv0": np.zeros((len(position), 2), np.float32), "index": np.array(index, np.int64), "material": "Bit"}])
    writer.save(os.path.join(OUT, "crash_bits.glb"))
    print("crash_bits.glb: a splinter of", len(index), "triangles")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    source, names = sys.argv[1], sys.argv[2:] or [*TILES, "paint", "glass", "bits"]
    for what in names:
        {"paint": paint, "glass": glass, "bits": bits}[what]() if what in ("paint", "glass", "bits") else sheet(what, source)
