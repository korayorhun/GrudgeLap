"""physics/Race/road-water.bin from the road's noise: 256 x 256 texels of the three channels the road shader's Puddle() reads (R, G, B), each the mean of four of the picture's.
Usage: python road_water.py <Import/World/Road/T_Road_Noise.png> <physics/Race/road-water.bin> [say]
It must be the road's own noise: the ground's noise.png has the same form, and with it the tyres met puddles where the picture has none."""
import sys, numpy as np
from PIL import Image
a = np.asarray(Image.open(sys.argv[1]).convert("RGBA")).astype(float)[..., :3]
assert a.shape[:2] == (512, 512)
b = a.reshape(256, 2, 256, 2, 3).mean((1, 3))
np.rint(b).astype(np.uint8).tofile(sys.argv[2])
# The shader's own arithmetic at a few points, for the test (mm 0, high 0.5; the road's half width 5.5 m).
def tap(c, u, v):
    n = 256; x, y = (u % 1) * n - 0.5, (v % 1) * n - 0.5; i, j = int(np.floor(x)), int(np.floor(y)); fx, fy = x - i, y - j; g = np.rint(b)[..., c] / 255
    return (g[j % n, i % n] * (1 - fx) + g[j % n, (i + 1) % n] * fx) * (1 - fy) + (g[(j + 1) % n, i % n] * (1 - fx) + g[(j + 1) % n, (i + 1) % n] * fx) * fy
def even(a, b, t):
    k = np.clip((t - a) / (b - a), 0, 1); return k * k * (3 - 2 * k)
def puddle(x, s):
    one = np.array(((0.825, -0.565), (0.565, 0.825))) / 67; two = np.array(((0.454, 0.891), (-0.891, 0.454))) / 19
    p, q = one @ (x, s), two @ (x, s); torn = tap(2, x / 5.3, s / 23) - 0.5; x = abs(x)
    rut = min(np.exp(-(x - 1.95) ** 2 / 0.12) + np.exp(-(x - 3.55) ** 2 / 0.12), 1)
    field = 0.95 * (tap(0, *p) - 0.5) + 0.75 * (tap(1, *q) - 0.5) + 0.35 * (tap(2, *q) - 0.5) + 0.15 * rut + even(4.3, 4.9, x) * (0.05 + 0.65 * torn) - 0.45 * even(5.05, 5.4, x)
    return np.clip((field - 0.25) * 18, 0, 1)
if len(sys.argv) > 3:
    rng = np.random.default_rng(5); found = []
    while len(found) < 6:
        x, s = round(rng.uniform(-5, 5), 2), round(rng.uniform(0, 2900), 1); v = puddle(x, s)
        if 0.05 < v < 0.95: found.append((x, s, round(float(v), 3)))
    print(found)
    grid = np.array([[puddle(x, s) for x in np.arange(-5.4, 5.41, 0.3)] for s in np.arange(0, 1200, 3.1)])
    print("share of the road under water:", (grid > 0.05).mean().round(3), "deep", (grid > 0.5).mean().round(3)); print("by the way across:", (grid > 0.3).mean(0).round(2))
