"""The pictures only the fleet car's cabin wears: burr walnut under lacquer (made of noise) and the old model's keys with their legends.
Usage: python cabin_fleet_paint.py [burl] [keys]"""
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_tiles import SIZE, linear, noise, normals, save, slope_to, srgb  # noqa: E402

LOOK = r"C:\temp\log\grudgelap\v90\cabin\fleet\work"


def burl():
    """Burr walnut, stained red-brown and lacquered. A dashboard's veneer shows clouds of warm light and dark two to four centimetres wide, in them the burr's knots (dark eyes 2 to 5 mm across with
    a few rings), and wavy streaks between."""
    n = SIZE
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    def pull(a, *way):
        return ndimage.map_coordinates(a, [y + way[0], x + way[1]], order=1, mode="wrap")
    big = [noise(n, 3, 9, s) * 50 for s in (14, 15)]
    small = [noise(n, 14, 42, s) * 7 for s in (16, 17)]
    both = lambda a: pull(pull(a, *big), *small)
    # Streaks: noise drawn out ten times, bent by the warps so that it swirls; two of them.
    streak = ndimage.gaussian_filter(both(noise(n, 8, 90, 31, 6.0, -0.6)) * 0.70 + pull(both(noise(n, 20, 220, 32, 7.0, -0.4)), *small) * 0.45, 2.0, mode="wrap")   # soft: sharp ones look like marbled paper
    # Knots in clusters: at random places, each a dark eye with two or three soft rings that push the figure aside.
    rng = np.random.default_rng(5)
    crowd = ndimage.gaussian_filter(noise(n, 2, 6, 33), 8, mode="wrap")
    eyes, rings, push = np.zeros((n, n), np.float32), np.zeros((n, n), np.float32), np.zeros((2, n, n), np.float32)
    made = 0
    while made < 700:
        cy, cx = rng.integers(0, n, 2)
        if crowd[cy, cx] < rng.normal(0.35, 0.5):
            continue
        r = float(np.exp(rng.normal(math.log(7), 0.40)))
        k = int(r * 6)
        yy, xx = np.mgrid[-k:k + 1, -k:k + 1].astype(np.float32)
        a, f = rng.uniform(0, 3.14), rng.uniform(0.6, 0.95)
        u, v = xx * math.cos(a) + yy * math.sin(a), (-xx * math.sin(a) + yy * math.cos(a)) / f
        th = np.arctan2(v, u)
        d = np.hypot(u, v) * (1 + 0.16 * np.cos(2 * th + rng.uniform(0, 6)) + 0.10 * np.cos(3 * th + rng.uniform(0, 6))) / r
        iy, ix = (cy + yy.astype(int)) % n, (cx + xx.astype(int)) % n
        eyes[iy, ix] = np.maximum(eyes[iy, ix], np.exp(-(d / 0.62) ** 2.2) * rng.uniform(0.55, 1.0))
        rings[iy, ix] += np.cos(d * 4.4) * np.exp(-(d / 2.3) ** 2) * 0.8
        away = np.exp(-(d / 2.4) ** 2) * r * 1.5
        push[0][iy, ix] += yy / (np.hypot(xx, yy) + 1) * away
        push[1][iy, ix] += xx / (np.hypot(xx, yy) + 1) * away
        made += 1
    streak = pull(streak, -push[0], -push[1])
    streak /= streak.std()
    cloud = both(noise(n, 3, 9, 20)) * 0.6 + both(noise(n, 8, 20, 21)) * 0.65
    fine = both(noise(n, 60, 380, 24, 4.0, -0.3))
    pores = both(np.clip(noise(n, 90, 420, 26, 9.0, -0.2) - 1.5, 0, 1.5))
    v = 0.460 + 0.074 * streak + 0.150 * cloud + 0.055 * fine + 0.05 * rings - 0.40 * eyes - 0.10 * pores
    v = np.clip(ndimage.gaussian_filter(v, 0.8, mode="wrap"), 0, 1)[..., None]
    stops = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
    colours = np.array([(0.0065, 0.0026, 0.0017), (0.023, 0.0056, 0.0026), (0.068, 0.0145, 0.0049), (0.132, 0.0335, 0.0105), (0.210, 0.0630, 0.0200)])   # browner than the brochure's print: in the sun a redder one looked like embers
    base = np.stack([np.interp(v[..., 0], stops, colours[:, k]) for k in range(3)], -1).astype(np.float32)
    save("fleet_burl", base, 1.0, 0.105 + 0.012 * noise(n, 2, 14, 22), 0.0, slope_to(normals(noise(n, 1, 9, 23), 1.0), 0.0050), colour=True)
    Image.fromarray((srgb(base) * 255).astype(np.uint8)).resize((900, 900), Image.LANCZOS).save(os.path.join(LOOK, "burl.jpg"), quality=90)


def keys():
    """The old model's own legends: its black at a true black plastic's reflectance, the rest of the picture as it is."""
    from cabin_tiles import OUT
    c = linear(np.asarray(Image.open(os.path.join(LOOK, "gauges_B.png")).convert("RGB").resize((2048, 2048), Image.LANCZOS), np.float32) / 255)
    lum = c.mean(-1, keepdims=True)
    print("keys: the black lies at", np.percentile(lum, [5, 25, 50]).round(4))
    c = np.where(lum < 0.05, np.maximum(c, 0.012) * 1.6, c)
    Image.fromarray((srgb(np.clip(c, 0.018, 0.80)) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, "fleet_keys_BC.jpg"), quality=95, subsampling=0)
    m = np.asarray(Image.open(os.path.join(LOOK, "gauges_MR.png")).convert("RGB").resize((2048, 2048), Image.LANCZOS), np.uint8).copy()
    m[..., 0] = 255
    m[..., 1] = np.maximum(m[..., 1], 82)
    Image.fromarray(m).save(os.path.join(OUT, "fleet_keys_ORM.jpg"), quality=94, subsampling=0)
    Image.open(os.path.join(LOOK, "gauges_N.png")).convert("RGB").save(os.path.join(OUT, "fleet_keys_N.jpg"), quality=95, subsampling=0)
    print("keys: roughness", (m[..., 1] / 255).mean().round(3), "metal", (m[..., 2] / 255).mean().round(3))


for job in sys.argv[1:] or ("burl", "keys"):
    {"burl": burl, "keys": keys}[job]()
