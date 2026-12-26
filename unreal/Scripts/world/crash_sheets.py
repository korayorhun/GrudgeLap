"""Packs the simulated fire, smoke, dust and steam (crash_fluid.py) into the sheets the game draws, and draws the pictures that hurt paint and cracked glass wear.

Usage: python crash_sheets.py <folder with crash_fluid.py's output> [<name...>]     names: burst engine puff dirt steam paint glass flames bits (all of them without names)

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
from scipy.ndimage import gaussian_filter, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import", "World", "Crash")
GLOW = 500000.0
MOTION = 12.0
# Tile width and height of _a; _b and _c are so many times smaller: a flame's light is its own, and the engine's burns two metres before the driver's eyes.
TILES = {"burst": (512, 512, 2), "engine": (512, 1024, 4), "puff": (256, 256, 1), "dirt": (256, 128, 1), "steam": (256, 512, 2)}
NARROW = {"burst": 0.30, "puff": 0.50, "dirt": 0.38}      # what grows is drawn through a window that grows with it: the first picture's share of the last one's size, on the ground's middle
GROWS = 0.85
TOP = {"engine": 0.40, "burst": 0.16, "steam": 0.30, "puff": 0.14, "dirt": 0.14}      # what rises out of the picture thins out over this share of its height, or the card's edge cuts it off
SIDE = {"puff": 0.25, "steam": 0.18, "dirt": 0.18}      # the same to the sides, else 0.07: the wind carries them out of their picture, and the card's edge stood in the night, lit by the fire, as a ruled line. Not the ball: its flames went pale


def resized(picture, wide, high, share=1.0):
    """A picture of float channels to another size: averaged when it gets smaller, bicubic when larger. share: only the window that wide and high, on the middle of the lower edge."""
    h, w, n = picture.shape
    box = (w * (0.5 - share / 2), h * (1.0 - share), w * (0.5 + share / 2), h)
    shrink = wide < w * share
    return np.stack([np.asarray(Image.fromarray(picture[..., k].astype(np.float32)).resize((wide, high), Image.Resampling.BOX if shrink else Image.Resampling.BICUBIC, box=box)) for k in range(n)], -1)


def faded(wide, high, top, aside=0.07):
    """1 inside, 0 at the rim: above over a share of the height, at the sides over a little, at the foot over a few pixels (a filtered tile must not show its neighbour)."""
    step = lambda v: np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1))
    x, y = (np.arange(wide) + 0.5) / wide, (np.arange(high) + 0.5) / high
    side = step((np.minimum(x, 1 - x) - 0.008) / aside)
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
        edge = faded(tw, th, TOP[name], SIDE.get(name, 0.07))
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 0] = np.clip(big[..., 0], 0, 1) * edge
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 1] = np.clip(glow[..., 0] * edge / GLOW, 0, 1) ** 0.25
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 2] = np.clip(2.0 * glow[..., 1] / np.maximum(glow[..., 0], 1.0), 0, 1)
        a[y * th:(y + 1) * th, x * tw:(x + 1) * tw, 3] = 1.0
        lit = np.clip(resized(l, tw // half, th // half, window) * share, 0, 1) * faded(tw // half, th // half, TOP[name], SIDE.get(name, 0.07))[..., None]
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


NEAR = 0.0025        # m: how far beside a crack the web's picture still knows of it (crash.py, CRACK_HLSL)


def glass(n=2048, metres=1.7):
    """A windscreen's web round the place it was struck, a square of 1.7 m: laminated glass cracks in rays that run from there to the frame, fork on their way and stop where they meet another;
    rings join them, close together near the middle; and it all stays where it is. No crack begins or ends in the open: pieces that did looked like straws in the air. Where the frame or
    the bonnet struck the pane too there is a second, smaller web.
    Red falls from 1 on a crack to 0 at NEAR beside it, so that the material can draw it as fine as a hair however near the eye is (a picture of the cracks themselves gave lines of chalk);
    green and alpha the way each runs (the cosine and the sine of twice its angle), from which the material finds the ones that stand right for the sun, as long as the stretch throws light;
    blue how far the glass is crushed to white grains."""
    from scipy import ndimage
    from scipy.spatial import Voronoi
    rng = np.random.default_rng(29)
    big = 2
    size = n * big
    px = size / metres                 # pixels a metre
    crush = Image.new("F", (size, size), 0.0)
    dust = ImageDraw.Draw(crush)
    at = lambda q: (size / 2 + q[0] * px, size / 2 + q[1] * px)
    known = np.zeros((0, 4))           # every stretch there is, for the next one to stop at
    lines = []                         # from, to, width, light

    def line(points, width, light):
        """width (above that of the finest hair) and light: one number for each point, or one for all."""
        width, light = np.broadcast_to(width, len(points)), np.broadcast_to(light, len(points))
        lines.extend((*points[k], *points[k + 1], width[k], light[k]) for k in range(len(points) - 1))

    def varied(count, step, low, high):
        """How much light a crack throws along its way: its plane tilts slowly, so it shines and dulls over a hand's breadth."""
        knots = max(int(count * step / 0.05) + 2, 2)
        return np.interp(np.arange(count), np.linspace(0, count - 1, knots), rng.uniform(low, high, knots))

    def meets(a, b):
        """Where the way from a to b first crosses a crack there is, as a share of it; None."""
        if len(known) == 0:
            return None
        p, r = known[:, :2], known[:, 2:] - known[:, :2]
        d = b - a
        over = d[0] * r[:, 1] - d[1] * r[:, 0]
        safe = np.where(np.abs(over) < 1e-12, 1.0, over)
        t = ((p[:, 0] - a[0]) * r[:, 1] - (p[:, 1] - a[1]) * r[:, 0]) / safe
        u = ((p[:, 0] - a[0]) * d[1] - (p[:, 1] - a[1]) * d[0]) / safe
        hit = t[(np.abs(over) > 1e-12) & (t > 1e-6) & (t <= 1.0) & (u >= 0.0) & (u <= 1.0)]
        return float(hit.min()) if len(hit) else None

    def run(start, heading, centre, length, free):
        """One crack: out from its centre, bending slowly and with a kink now and then, until it is as long as it gets, leaves the pane or meets another; free: so far it meets nothing."""
        points, bend, gone, step = [np.array(start, float)], 0.0, 0.0, 0.006
        while gone < length:
            out = points[-1] - centre
            radial = math.atan2(out[1], out[0]) if np.hypot(*out) > 0.03 else heading
            bend = bend * 0.93 + rng.normal(0, 0.035)
            if rng.random() < step / 0.13:
                bend += rng.choice([-1, 1]) * rng.uniform(0.15, 0.42)
            away = (heading - radial + np.pi) % (2 * np.pi) - np.pi
            heading += bend * 0.16 - away * 0.05
            to = points[-1] + step * np.array([math.cos(heading), math.sin(heading)])
            share = meets(points[-1], to) if gone > free else None
            if share is not None:
                points.append(points[-1] + share * (to - points[-1]))
                break
            points.append(to)
            gone += step
            if np.abs(to).max() > metres * 0.51:
                break
        return np.array(points)

    everything = []
    for centre, reach, rays in (((0.0, 0.0), 1.35, 17), ((0.42, 0.19), 0.42, 9), ((-0.54, 0.26), 0.26, 7)):
        centre = np.array(centre)
        fresh = []
        turn = rng.random() * 6.0
        for k in range(rays):
            angle = turn + (k + rng.uniform(-0.36, 0.36)) / rays * 2 * np.pi
            long = reach * (1.0 if rng.random() < 0.55 else rng.uniform(0.18, 0.45))
            path = run(centre + 0.004 * np.array([math.cos(angle), math.sin(angle)]), angle, centre, long, 0.03)
            fresh.append(path)
            known = np.vstack([known, np.hstack([path[:-1], path[1:]])])
            # Forks: a ray that carries on splits, both ways a little to their side.
            where = 0.05 + rng.exponential(0.16)
            while where < len(path) * 0.006 - 0.05 and where < 0.75 * reach:
                i = int(where / 0.006)
                along = path[i + 1] - path[i]
                aside = rng.choice([-1, 1]) * rng.uniform(0.22, 0.6)
                fork = run(path[i], math.atan2(along[1], along[0]) + aside, centre, rng.uniform(0.08, 0.5) * min(reach, 1.0), 0.012)
                fresh.append(fork)
                known = np.vstack([known, np.hstack([fork[:-1], fork[1:]])])
                where += 0.06 + rng.exponential(0.22)
        for path in fresh:
            count = len(path)
            if count < 2:
                continue
            far = np.hypot(*(path - centre).T)
            wide = 0.0006 * np.exp(-far / (0.25 * reach))
            line(path, wide * rng.uniform(0.85, 1.15), varied(count, 0.006, 0.45, 1.0) * np.clip(1.05 - 0.35 * far / reach, 0.6, 1.0))
            if count > 25 and rng.random() < 0.55:
                # The inner pane cracks beside the outer one.
                side = np.gradient(path, axis=0)
                side = np.stack([-side[:, 1], side[:, 0]], 1) / np.maximum(np.hypot(*side.T), 1e-9)[:, None]
                apart = np.interp(np.arange(count), np.linspace(0, count - 1, 6), rng.uniform(-0.0042, 0.0042, 6))
                line(path + side * apart[:, None], 0.0, varied(count, 0.006, 0.12, 0.55))
        # The rings: from ray to ray, hardly bowed, each stretch a little nearer or farther than its neighbours.
        r = 0.011 * reach ** 0.3
        while r < 0.55 * min(reach, 1.0):
            crossings = []
            for path in fresh:
                far = np.hypot(*(path - centre).T)
                i = int(np.argmax(far > r))
                if far.max() > r * 1.12 and i > 0:
                    crossings.append((math.atan2(*(path[i] - centre)[::-1]), path, far))
            crossings.sort(key=lambda c: c[0])
            keep = np.clip(1.25 - 2.3 * r / min(reach, 1.0), 0.0, 1.0)
            for (one, first, far1), (two, second, far2) in zip(crossings, crossings[1:] + crossings[:1]):
                gap = (two - one) % (2 * np.pi)
                if gap > 1.5 or gap * r < 0.004 or rng.random() > keep:
                    continue
                ends = [path[int(np.argmax(far > np.clip(r * rng.uniform(0.90, 1.11), 0.004, far.max() * 0.999)))] for path, far in ((first, far1), (second, far2))]
                parts = max(int(gap * r / 0.012), 2)
                s = np.linspace(0, 1, parts + 1)
                chord = ends[1] - ends[0]
                normal = np.array([-chord[1], chord[0]])
                normal = normal if normal @ ((ends[0] + ends[1]) / 2 - centre) > 0 else -normal
                rough = np.convolve(np.concatenate([[0.0], np.cumsum(rng.normal(0, 0.0011, parts - 1)), [0.0]]), (0.25, 0.5, 0.25), "same")
                bow = 4 * s * (1 - s) * rng.uniform(-0.02, 0.10) + (rough - rough[-1] * s) * np.sin(np.pi * s) ** 0.5 / max(np.hypot(*chord), 1e-6)
                arc = ends[0] + s[:, None] * chord + bow[:, None] * normal
                line(arc, rng.uniform(0.0, 0.0002), varied(parts + 1, gap * r / parts, 0.35, 0.95))
            r *= rng.uniform(1.20, 1.42)
        # Round the struck place a fine net.
        places, r = [centre], 0.005
        while r < 0.062 * reach ** 0.5:
            count = int(np.clip(2 * np.pi * r / (0.0035 + 0.10 * r), 8, 60))
            t = (np.arange(count) + rng.uniform(-0.45, 0.45, count)) / count * 2 * np.pi + rng.random() * 6.0
            step = 0.0035 + 0.10 * r
            far = r + rng.uniform(-0.5, 0.5, count) * step
            places += list(centre + np.stack([np.cos(t) * far, np.sin(t) * far], 1))
            r += step
        cells = Voronoi(np.array(places))
        for ridge in cells.ridge_vertices:
            if -1 not in ridge:
                a, b = cells.vertices[ridge[0]], cells.vertices[ridge[1]]
                if max(np.hypot(*(a - centre)), np.hypot(*(b - centre))) < 0.068 * reach ** 0.5:
                    line([a, b], 0.0, rng.uniform(0.35, 1.0))
        # Crushed white where it was struck, grains and splinters round it.
        strength = min(reach, 1.0)
        for _ in range(int(4200 * strength)):
            r = abs(rng.normal(0, 0.026 * strength ** 0.5)) if rng.random() < 0.85 else rng.uniform(0, 0.10)
            t = rng.random() * 2 * np.pi
            q = centre + r * np.array([math.cos(t), math.sin(t)])
            l, u = rng.uniform(0.0008, 0.005), rng.random() * np.pi
            dust.line([at(q), at(q + l * np.array([math.cos(u), math.sin(u)]))], fill=float(rng.uniform(0.2, 0.9)), width=int(rng.integers(1, 4)))
        everything.append((centre, reach))
    # The small pieces near the middle are clouded.
    down = lambda im: np.clip(np.asarray(im.resize((n, n), Image.Resampling.BOX), np.float32), 0, 1)
    # Every pixel's nearest stretch, and how far that is.
    ends = np.array(lines)
    nearest = Image.new("I", (n, n), 0)
    draw = ImageDraw.Draw(nearest)
    to = lambda q: (n / 2 + q[0] * n / metres, n / 2 + q[1] * n / metres)
    for k, stretch in enumerate(ends):
        draw.line([to(stretch[:2]), to(stretch[2:4])], fill=k + 1, width=1)
    drawn = np.asarray(nearest)
    away, (row, column) = ndimage.distance_transform_edt(drawn == 0, return_indices=True)
    which = drawn[row, column] - 1
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n * metres - metres / 2
    close = away * metres / n < NEAR + 0.002
    a, b = ends[which[close], :2], ends[which[close], 2:4]
    q = np.stack([xx[close], yy[close]], 1)
    share = np.clip(((q - a) * (b - a)).sum(1) / np.maximum(((b - a) ** 2).sum(1), 1e-12), 0, 1)[:, None]
    off = np.hypot(*(q - a - share * (b - a)).T)
    whole, cosine, sine = np.zeros((n, n)), np.zeros((n, n)), np.zeros((n, n))
    whole[close] = np.clip(1 - (off - ends[which[close], 4] / 2) / NEAR, 0, 1)
    angle, light = 2 * np.arctan2(b[:, 1] - a[:, 1], b[:, 0] - a[:, 0]), ends[which[close], 5]
    cosine[close], sine[close] = np.cos(angle) * light, np.sin(angle) * light
    label, count = ndimage.label(drawn == 0)
    cloud = np.concatenate([[0.0], rng.random(count) ** 2.2])[label]
    near = sum(math.sqrt(reach) * np.exp(-np.hypot(xx - c[0], yy - c[1]) / (0.055 * reach ** 0.5)) for c, reach in everything)
    white = np.clip(down(crush) + 0.7 * cloud * np.clip(near, 0, 1), 0, 1)
    Image.fromarray(np.round(np.stack([whole, 0.5 + 0.5 * cosine, white, 0.5 + 0.5 * sine], -1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "cracks.png"))
    print(f"cracks.png: {count} pieces between the cracks")


def flames(n=512):
    """Finer flames than the simulation's cells, a square of 1.28 m that repeats. Red and green bend the sheet's pictures sideways and upwards (smooth, or a picture folds over and shows contour
    lines). Blue draws the flames out into tongues: turbulence, the sum of its octaves' own amounts, which runs in ridges as fire does, itself bent, and spread evenly from 0 to 1, so that the
    material's curve alone says how much of a fire is dark."""
    def field(longest, octaves, seed, fall):
        rng = np.random.default_rng(seed)
        f = np.maximum(np.hypot(np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None, :]), 1e-9)
        made = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((n, n))) * np.where((f > 1.0 / longest) & (f < 2.0 ** octaves / longest), f ** -fall, 0.0), (n, n))
        return made / made.std()
    aside, up = field(n / 3, 3.4, 11, 2.3), field(n / 3, 3.4, 12, 2.3)
    y, x = np.mgrid[0:n, 0:n]
    turbulence = sum(0.55 ** k * np.abs(field(n / 3 / 2 ** k, 1.15, 30 + k, 1.0)) for k in range(5))
    tongues = -map_coordinates(turbulence, [y + 12.0 * up, x + 12.0 * aside], order=1, mode="wrap")
    even = np.empty(n * n)
    even[np.argsort(tongues.ravel())] = np.linspace(0, 1, n * n)
    Image.fromarray(np.round(np.stack([*(np.clip(v / 6.0 + 0.5, 0, 1) for v in (aside, up)), even.reshape(n, n)], -1) * 255).astype(np.uint8), "RGB").save(os.path.join(OUT, "flames.png"))
    print(f"flames.png: {n} by {n}")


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


def traces():
    """What a wreck leaves on the road and on what it struck, laid on them as decals (crash.py, TRACE_HLSL). litter.png, 4.4 m a side: red where a splinter lies, green what it is (0 black plastic, half
    the car's paint, 1 glass), blue when it has come to lie there, alpha the dust of glass and dry mud between them. spill.png, 3 m a side: red when the water and the oil from the torn front reach a
    place (they run down the picture), green how deep they stand there; blue a tyre's black, drawn out along the picture; alpha the scores of what drags on the road. scar.png, 2 by 0.8 m: red the
    car's paint rubbed off on what it struck, green the black of its bumper, blue where the blow has gone through that one's own paint."""
    rng = np.random.default_rng(41)
    n, metres = 2048, 4.4
    px = n / metres
    many = 16000
    # Thick before the nose, thin two metres on, and more to the sides than back along the car.
    far, angle = np.abs(rng.normal(0, 0.70, many)) + rng.exponential(0.28, many), rng.uniform(0, 2 * np.pi, many)
    x, y = n / 2 + far * np.cos(angle) * 1.25 * px, n / 2 + far * np.sin(angle) * 0.95 * px
    kind = rng.choice([1.0, 0.0, 0.5], many, p=[0.62, 0.27, 0.11])
    size = np.where(kind > 0.9, rng.uniform(0.0036, 0.0095, many), 0.005 + 0.034 * rng.random(many) ** 3.4) * px          # half of it
    big = 2
    layers = [Image.new("F", (n * big, n * big), v) for v in (0.0, 0.0, 1.0)]
    pens = [ImageDraw.Draw(layer) for layer in layers]
    when = np.clip(0.10 + 0.30 * far + rng.uniform(0, 0.35, many), 0.05, 0.96)
    for k in np.argsort(size):
        corners = int(rng.integers(4, 8))
        turn = np.sort(rng.uniform(0, 2 * np.pi, corners))
        reach = size[k] * big * rng.uniform(0.55, 1.0, corners)
        shape = [(x[k] * big + r * math.cos(t), y[k] * big + 0.8 * r * math.sin(t)) for r, t in zip(reach, turn)]
        for pen, value in zip(pens, (rng.uniform(0.75, 1.0), kind[k], when[k])):
            pen.polygon(shape, fill=float(value))
    lies, what, late = (np.asarray(layer.resize((n, n), Image.Resampling.BOX), np.float32) for layer in layers)
    # The kind and the time of a splinter reach a little past its rim, or a filtered edge reads as plastic that has always lain there.
    from scipy.ndimage import distance_transform_edt
    near = distance_transform_edt(lies < 0.5, return_distances=False, return_indices=True)
    what, late = what[tuple(near)], late[tuple(near)]
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n - 0.5
    grit = waves(n, 420, 6, 51, fall=1.2)
    away = np.hypot(xx / 1.2, yy) * metres
    dust = np.clip(1.25 * np.exp(-(away / 0.75) ** 2) - 0.9 * grit, 0, 1) * (0.4 + 0.6 * waves(n, 9, 2, 52))
    rim = np.clip((0.5 - np.maximum(np.abs(xx), np.abs(yy))) / 0.03, 0, 1)
    Image.fromarray(np.round(np.clip(np.stack([lies * rim, what, late, dust * rim], -1), 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "litter.png"))
    # The spill: the time at which it gets to a place, by the ground's own unevenness; more of it down the slope, in a few tongues, drops beside it.
    n, metres = 1024, 2.2                  # its own unit is 1.36 m
    yy, xx = ((np.mgrid[0:n, 0:n] + 0.5) / n - 0.5) * metres
    broad, fine = waves(n, 420, 3, 61, fall=1.6), waves(n, 60, 4, 62, fall=1.3)
    xx, yy = xx + 0.42 * (waves(n, 330, 3, 67, fall=1.5) - 0.5), yy + 0.36 * (waves(n, 300, 3, 68, fall=1.5) - 0.5)
    down = yy + 0.42                       # where it comes out: above the middle
    tongues = sum(a * np.exp(-((xx - x0 - 0.10 * np.sin(4.0 * yy + p)) / w) ** 2) for x0, w, a, p in ((-0.26, 0.10, 0.75, 0.3), (0.05, 0.14, 1.0, 1.9), (0.34, 0.08, 0.55, 4.0)))
    reach = np.where(down > 0, np.hypot(xx * 1.25, down / (1.0 + 1.05 * tongues)), np.hypot(xx * 1.25, down * 1.35))
    straight = ((np.mgrid[0:n, 0:n] + 0.5) / n - 0.5) * metres
    late = np.clip(reach / 0.82 + 0.30 * (broad - 0.5) + 0.055 * (fine - 0.5), 0.02, None) + 1.6 * np.clip(np.maximum(straight[0] - 0.62, -straight[0] - 0.68) / 0.40, 0, 1) ** 2
    depth = np.clip(1.1 - late, 0, 1) * (0.55 + 0.45 * waves(n, 160, 4, 63, fall=1.4))
    drops = Image.new("F", (n * 2, n * 2), 9.0)
    pen = ImageDraw.Draw(drops)
    for _ in range(420):
        r, t, s = 0.30 + abs(rng.normal(0, 0.36)), rng.uniform(0, 2 * np.pi), 0.003 + 0.016 * rng.random() ** 3
        cx, cy = r * math.cos(t), -0.42 * 0.6 + r * math.sin(t)
        q = [((cx + s * dx) / metres + 0.5) * 2 * n for dx in (-1, 1)] + [((cy + s * dy) / metres + 0.5) * 2 * n for dy in (-0.8, 0.8)]
        pen.ellipse([q[0], q[2], q[1], q[3]], fill=float(0.12 + 0.35 * r))
    drops = np.asarray(drops.resize((n, n), Image.Resampling.BOX), np.float32)
    late = np.minimum(late, drops)
    late = np.where(np.abs(straight).max(0) > 0.485 * metres, 9.0, late)
    # A tyre pressed over the road while the arm that held it folded: ribs along the way, thickest where it was let go, torn at both ends.
    u, v = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(n) + 0.5) / n)      # across, along
    ribs = 0.80 + 0.10 * np.cos((u - 0.5) * 2 * np.pi * 5.0) + 0.35 * (np.repeat(waves(n, 90, 5, 69, stretch=(1.0, 0.0), fall=0.7)[:1], n, 0) - 0.5) + 0.12 * np.clip((np.abs(u - 0.5) - 0.34) / 0.08, 0, 1)
    streaks = np.repeat(waves(n, 40, 4, 64, stretch=(1.0, 0.0), fall=0.6)[:1], n, 0)
    ends = np.clip((v - 0.03 - 0.10 * streaks) / 0.10, 0, 1) * np.clip((0.97 - 0.14 * streaks - v) / 0.16, 0, 1)
    rubber = ribs * np.clip((0.47 - np.abs(u - 0.5)) / 0.05, 0, 1) * ends * (0.55 + 0.45 * streaks) * (0.70 + 0.30 * waves(n, 12, 3, 65))
    # Scores along the way of a wreck that slides on its sill: sheaves of thin pale lines, each from somewhere to somewhere.
    scores = Image.new("F", (n * 2, n * 2), 0.0)
    pen = ImageDraw.Draw(scores)
    for sheaf in range(26):
        at = float(np.clip(rng.normal(0.5, 0.17), 0.06, 0.94))
        for line in range(int(rng.integers(2, 9))):
            c, a = at + rng.normal(0, 0.012), rng.uniform(-0.2, 0.75)
            b = a + rng.uniform(0.15, 0.9)
            pen.line([(c * 2 * n, a * 2 * n), ((c + rng.normal(0, 0.004)) * 2 * n, b * 2 * n)], fill=float(rng.uniform(0.35, 1.0)), width=int(rng.choice([1, 2, 2, 3, 5])))
    scores = np.asarray(scores.resize((n, n), Image.Resampling.BOX), np.float32) * (0.45 + 0.55 * waves(n, 30, 3, 66, stretch=(1.0, 0.25)))
    Image.fromarray(np.round(np.clip(np.stack([late / 1.25, depth, rubber, scores], -1), 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "spill.png"))
    # What the front leaves on a column: a band where the bumper pressed, a thinner one where the bonnet's edge did, drawn out sideways, with scores in it.
    wide, high = 1024, 512
    yy, xx = (np.mgrid[0:high, 0:wide] + 0.5) / np.array([high, wide])[:, None, None] - 0.5
    cut = lambda made: made[:high, :wide]
    broad, fine, grain = cut(waves(1024, 210, 5, 71, fall=1.25)), cut(waves(1024, 150, 6, 72, stretch=(7.0, 1.0), fall=0.9)), cut(waves(1024, 14, 3, 73))
    band = lambda at, half: np.exp(-(np.abs(yy - at - 0.05 * np.sin(4.0 * xx + 0.6)) / half) ** 2.2)
    sides = np.clip((0.48 - np.abs(xx + 0.02)) / 0.18, 0, 1) ** 0.8
    rubbed = lambda pressed, a, b, soft: np.clip((pressed * 1.25 - 0.62 * a - 0.55 * b - 0.14 * grain) / soft, 0, 1)
    paint = rubbed((band(0.12, 0.17) + 0.8 * band(-0.27, 0.07)) * sides, broad, fine, 0.30) * (0.55 + 0.45 * fine)
    black = rubbed((band(0.27, 0.10) + 0.75 * band(-0.05, 0.06)) * sides, np.roll(broad, 131, 1), np.roll(fine, 77, 0), 0.30)
    deep = rubbed(0.80 * band(0.14, 0.10) * np.clip((0.34 - np.abs(xx)) / 0.2, 0, 1), np.roll(broad, 300, 1), np.roll(fine, 211, 1), 0.12)
    Image.fromarray(np.round(np.clip(np.stack([paint, black, deep, np.ones_like(paint)], -1), 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "scar.png"))
    print("litter.png, spill.png, scar.png: what a wreck leaves behind")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    source, names = sys.argv[1], sys.argv[2:] or [*TILES, "paint", "glass", "flames", "bits", "traces"]
    for what in names:
        {"paint": paint, "glass": glass, "flames": flames, "bits": bits, "traces": traces}[what]() if what in ("paint", "glass", "flames", "bits", "traces") else sheet(what, source)
