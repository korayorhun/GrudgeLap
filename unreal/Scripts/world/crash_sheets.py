"""Packs the simulated fire, smoke, dust and steam (crash_fluid.py) into the sheets the game draws, and draws the pictures that hurt paint and cracked glass wear.

Usage: python crash_sheets.py <folder with crash_fluid.py's output> [<name...>]     names: burst engine puff dirt steam paint glass bits (all of them without names)

A sheet is 64 pictures, eight in a row, in three textures of numbers (no sRGB): <name>_a: red what the smoke covers, green its own glow (the red light's fourth root over GLOW cd/m2), blue
how yellow that glow is (green light over red, doubled); <name>_b: the light it sends to the eye when lit from its right, left, top and bottom; <name>_c: how it moves across the
picture and up it (m/s over MOTION, half is still), lit from behind, lit from the eye's side. <name>.json says how large and how fast. All of it is this repository's own work.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import", "World", "Crash")
GLOW = 500000.0
MOTION = 12.0
# Tile width and height of _a; _b and _c are half of it for the fires, whose light is their own, and for the dust.
TILES = {"burst": (512, 512, 2), "engine": (256, 512, 2), "puff": (256, 256, 1), "dirt": (512, 256, 2), "steam": (256, 512, 2)}
NARROW = {"burst": 0.30, "puff": 0.50, "dirt": 0.38}      # what grows is drawn through a window that grows with it: the first picture's share of the last one's size, on the ground's middle
GROWS = 0.85
TOP = {"engine": 0.40, "burst": 0.16, "steam": 0.30, "puff": 0.14, "dirt": 0.14}      # what rises out of the picture thins out over this share of its height, or the card's edge cuts it off


def resized(picture, wide, high, share=1.0):
    """A picture of float channels to another size: averaged when it gets smaller, bicubic when larger. share: only the window that wide and high, on the middle of the lower edge."""
    h, w, n = picture.shape
    box = (w * (0.5 - share / 2), h * (1.0 - share), w * (0.5 + share / 2), h)
    shrink = wide < w * share
    return np.stack([np.asarray(Image.fromarray(picture[..., k].astype(np.float32)).resize((wide, high), Image.Resampling.BOX if shrink else Image.Resampling.BICUBIC, box=box)) for k in range(n)], -1)


def faded(wide, high, top):
    """1 inside, 0 at the rim: above over a share of the height, at the sides over a little, at the foot over a few pixels (a filtered tile must not show its neighbour)."""
    step = lambda v: np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1))
    x, y = (np.arange(wide) + 0.5) / wide, (np.arange(high) + 0.5) / high
    side = step((np.minimum(x, 1 - x) - 0.008) / 0.07)
    return (step((y - 0.008) / top) * step((1 - y - 0.004) / 0.012))[:, None] * side[None, :]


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
        small = np.maximum(resized(np.concatenate([flow, weight], -1), tw // half, th // half, window), -1e6)
        # Smooth, or the pictures between two pictures come out in steps.
        near = sum(share * np.stack([gaussian_filter(small[..., q], reach, mode="constant") for q in range(3)], -1) for reach, share in ((2.5, 1.0), (7.0, 0.06), (20.0, 0.004), (60.0, 0.0003)))
        motion = near[..., :2] / np.maximum(near[..., 2:], 1e-9)
        big = resized(s[..., :4], tw, th, window)
        glow = np.maximum(big[..., 1:4], 0.0) * 1000.0
        edge = faded(tw, th, TOP[name])
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 0] = np.clip(big[..., 0], 0, 1) * edge
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 1] = np.clip(glow[..., 0] * edge / GLOW, 0, 1) ** 0.25
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 2] = np.clip(2.0 * glow[..., 1] / np.maximum(glow[..., 0], 1.0), 0, 1)
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 3] = 1.0
        lit = np.clip(resized(l, tw // half, th // half, window) * share, 0, 1) * faded(tw // half, th // half, TOP[name])[..., None]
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
    """A windscreen's web round the place it was struck, a square of 1.7 m: laminated glass cracks in rays from there and in rings between them, finer and finer towards the middle, and
    stays where it is. Where the frame or the bonnet struck it too there is a second, smaller web.
    Red the cracks themselves (their width and depth), green how much light each piece of a crack throws back (its own slant, so that some glint and others are dark), blue
    how far the glass is crushed to white grains, alpha the tilt of the pieces between the cracks."""
    from scipy.spatial import Voronoi, cKDTree
    rng = np.random.default_rng(12)
    big = 2
    size = n * big
    px = size / metres                 # pixels a metre
    crack, glint, crush = Image.new("F", (size, size), 0.0), Image.new("F", (size, size), 0.5), Image.new("F", (size, size), 0.0)
    draw, shine, dust = ImageDraw.Draw(crack), ImageDraw.Draw(glint), ImageDraw.Draw(crush)
    at = lambda q: (size / 2 + q[0] * px, size / 2 + q[1] * px)

    def line(points, width, deep):
        for a, b in zip(points[:-1], points[1:]):
            slant = float(np.clip(rng.beta(0.8, 1.2), 0, 1))
            wide = max(int(round(width * px * rng.uniform(0.7, 1.3))), 1)
            # A crack's plane turns as it runs: the light it throws back changes along it.
            shine.line([at(a), at(b)], fill=slant, width=wide + 5)
            draw.line([at(a), at(b)], fill=float(deep), width=wide)

    everything = []
    for centre, reach, rays in (((0.0, 0.0), 1.35, 15), ((0.40, 0.17), 0.42, 9), ((-0.52, 0.24), 0.26, 7)):
        centre = np.array(centre)
        # Places for the pieces: rings of them, each ring wider than the one within, the pieces longer along the rays than across.
        places, r = [centre + rng.normal(0, 0.002, 2)], 0.007
        while r < reach:
            step = 0.004 + 0.155 * r
            count = int(np.clip(2 * np.pi * r / (step * 0.62), 9, 74))
            t = (np.arange(count) + rng.uniform(-0.42, 0.42, count)) / count * 2 * np.pi + rng.random() * 6.0
            far = r + rng.uniform(-0.55, 0.55, count) * step
            places += list(centre + np.stack([np.cos(t) * far, np.sin(t) * far], 1))
            r += step
        cells = Voronoi(np.array(places))
        for (i, j), ridge in zip(cells.ridge_points, cells.ridge_vertices):
            if -1 in ridge:
                continue
            a, b = cells.vertices[ridge[0]] - centre, cells.vertices[ridge[1]] - centre
            middle = (a + b) / 2
            r = float(np.hypot(*middle))
            if r > reach or np.hypot(*(b - a)) > 0.35:
                continue
            along = abs(float((b - a) @ middle)) / max(r * float(np.hypot(*(b - a))), 1e-9)      # 1 for a ray, 0 for a ring
            share = r / reach
            keep = np.clip(1.25 - 1.9 * share, 0.0, 1.0) * along + np.clip(1.10 - 2.9 * share, 0.0, 1.0) * (1 - along)
            if rng.random() > keep:
                continue
            deep = np.clip(1.05 - 1.1 * share, 0.32, 1.0) * rng.uniform(0.75, 1.0)
            half = (a + b) / 2 + rng.normal(0, 0.035, 2) * np.hypot(*(b - a))
            line([a + centre, half + centre, b + centre], 0.0009 + 0.0009 * math.exp(-r / 0.07), deep)
        # The great rays, which run on to the frame.
        for t in (np.arange(rays) + rng.uniform(-0.38, 0.38, rays)) / rays * 2 * np.pi:
            end, r, turn, path = reach * np.clip(rng.gamma(2.6, 0.24), 0.25, 1.0), 0.004, 0.0, []
            while r < end:
                path.append(centre + r * np.array([math.cos(t), math.sin(t)]))
                turn = turn * 0.82 + rng.normal(0, 0.10)
                step = 0.012 + 0.05 * r
                t += turn * step / max(r, 0.05)
                r += step * rng.uniform(0.6, 1.5)
            for k in range(1, len(path)):
                away = float(np.hypot(*(path[k] - centre))) / end
                line(path[k - 1:k + 1], 0.0017 * (1 - 0.6 * away), np.clip(1.1 - 0.5 * away, 0.45, 1.0))
        # Crushed white where it was struck, grains and splinters round it.
        strength = min(reach, 1.0)
        for _ in range(int(5200 * strength)):
            r = abs(rng.normal(0, 0.036 * strength ** 0.5)) if rng.random() < 0.8 else rng.uniform(0, 0.14)
            t = rng.random() * 2 * np.pi
            q = centre + r * np.array([math.cos(t), math.sin(t)])
            l, u = rng.uniform(0.0008, 0.006), rng.random() * np.pi
            dust.line([at(q), at(q + l * np.array([math.cos(u), math.sin(u)]))], fill=float(rng.uniform(0.25, 1.0)), width=int(rng.integers(1, 4)))
        everything.append((centre, reach))
    # The pieces between the cracks, each turned a little of its own; the small ones near the middle are clouded.
    from scipy import ndimage
    down = lambda im: np.clip(np.asarray(im.resize((n, n), Image.Resampling.BOX), np.float32), 0, 1)
    whole = down(crack)
    label, count = ndimage.label(whole < 0.10)
    turned = np.concatenate([[0.5], np.clip(rng.normal(0.5, 0.17, count), 0, 1)])[label]
    cloud = np.concatenate([[0.0], rng.random(count) ** 2.2])[label]
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n * metres - metres / 2
    near = sum(math.sqrt(reach) * np.exp(-np.hypot(xx - c[0], yy - c[1]) / (0.085 * reach ** 0.5)) for c, reach in everything)
    white = np.clip(down(crush) + 0.75 * cloud * np.clip(near, 0, 1), 0, 1)
    Image.fromarray(np.round(np.stack([whole, down(glint), white, turned], -1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "cracks.png"))
    print(f"cracks.png: {count} pieces between the cracks")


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
