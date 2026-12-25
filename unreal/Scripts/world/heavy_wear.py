"""The heavy vehicles' wear, one tile of numbers for all their paint: python heavy_wear.py -> Import/World/Heavy/wear.png (1024 x 1024, repeats every 1.5 m).
Red: where paint goes first (the higher, the sooner; the material takes what is over its limit); green: scratches; blue and alpha: the slopes of dents and of sheet that was never flat (0.5: flat)."""
import os

import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Import", "World", "Heavy", "wear.png")
N = 1024
rng = np.random.default_rng(27)
fy, fx = np.meshgrid(np.fft.fftfreq(N) * N, np.fft.fftfreq(N) * N, indexing="ij")


def noise(beta, low, high, along=1.0):
    """Tileable noise of mean 0 and deviation 1, its waves between low and high to the tile; along: longer along x."""
    f = np.hypot(fx * along, fy)
    keep = (f >= low) & (f <= high)
    s = np.where(keep, 1.0 / np.maximum(f, 1.0) ** beta, 0.0)
    a = np.fft.ifft2(s * np.exp(2j * np.pi * rng.random((N, N)))).real
    return (a - a.mean()) / a.std()


def step(a, low, high):
    t = np.clip((a - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


# Chips: small islands with ragged rims, thick where something has knocked against the sheet.
where = noise(1.5, 1, 9)
chips = 0.62 * noise(0.9, 18, 220) + 0.38 * noise(0.5, 60, 480) + 0.55 * where
chips = np.argsort(np.argsort(chips.ravel())).reshape(N, N) / (N * N - 1.0)              # even shares: a limit of 0.97 bares three hundredths

# Scratches: bundles of nearly parallel strokes, and single ones.
scratch = np.zeros((N, N))
for bundle in range(70):
    x, y, a = rng.random() * N, rng.random() * N, rng.normal(0.0, 0.35) + (np.pi / 2 if rng.random() < 0.3 else 0.0)
    for _ in range(rng.integers(1, 9)):
        length, b, depth = rng.uniform(40, 420), a + rng.normal(0, 0.05), rng.uniform(0.25, 1.0)
        t = np.arange(0, length, 0.5)
        bend = rng.normal(0, 2.0) * (t / length) ** 2
        px, py = x + rng.normal(0, 18) + t * np.cos(b) - bend * np.sin(b), y + rng.normal(0, 26) + t * np.sin(b) + bend * np.cos(b)
        fade = depth * np.sin(np.pi * np.clip(t / length, 0.02, 0.98)) ** 0.5 * (0.6 + 0.4 * rng.random(len(t)))
        i, j = np.floor(px).astype(int), np.floor(py).astype(int)
        for di in (0, 1):
            for dj in (0, 1):
                w = (1 - np.abs(px - i - di)) * (1 - np.abs(py - j - dj))
                np.maximum.at(scratch, ((j + dj) % N, (i + di) % N), w * fade)

# Dents: a few shallow bowls, over a sheet that waves by a millimetre or two.
yy, xx = np.mgrid[0:N, 0:N]
height = 0.9 * noise(2.2, 2, 14)                                                       # millimetres
for _ in range(16):
    cx, cy, r, d = rng.random() * N, rng.random() * N, rng.uniform(14, 60), rng.uniform(0.6, 2.6)
    dx, dy = (xx - cx + N / 2) % N - N / 2, (yy - cy + N / 2) % N - N / 2
    height -= d * np.exp(-((dx / r) ** 2 + (dy / (r * rng.uniform(0.6, 1.5))) ** 2))
k = N / 1500.0                                                                          # texels a millimetre
gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / 2 * k
gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / 2 * k
print("slopes: deviation", gx.std().round(4), gy.std().round(4), "largest", np.abs(gx).max().round(3))
slope = lambda g: np.clip(0.5 + g * 5.0, 0, 1)                                          # +-0.1 fills the range
image = np.dstack([chips, np.clip(scratch, 0, 1), slope(gx), slope(gy)])
os.makedirs(os.path.dirname(OUT), exist_ok=True)
Image.fromarray((image * 255 + 0.5).astype(np.uint8), "RGBA").save(OUT)
print(OUT, os.path.getsize(OUT))
