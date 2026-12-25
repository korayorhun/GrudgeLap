"""A quick look at the far land without the graphics card: rays marched over the drawn heights with the textures, the game's sun, shadows, sky and true air.

Usage: python -I range_quick.py <out folder> [camera ...] [--scale 1] [--samples 3]        cameras: the names in VIEWS below; none = all

For looking and measuring while the land is made; the proof is Blender's (range_blender.py), from the meshes themselves.
"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *
import range_air
from range_land import N, SIDE, STEP
from PIL import Image

# name: eye, look (the game's metres, y up, z south), vertical field of view, degrees
VIEWS = {
    "start": ((-8.0, 1.25, 2.6), (52.0, 1.0, 1.0), 50.0),
    "start_tele": ((-8.0, 1.25, 2.6), (11100.0, 1250.0, 7700.0), 15.0),
    "speed": ((472.13, 1.25, 395.86), (560.0, 6.0, 428.0), 50.0),
    "speed_tele": ((472.13, 1.25, 395.86), (12500.0, 1150.0, 2700.0), 15.0),
    "stunt": ((264.2, 7.9, 14.17), (300.0, 9.0, 47.0), 50.0),
    "stunt_tele": ((264.2, 7.9, 14.17), (9000.0, 900.0, 14500.0), 15.0),
    "ventre": ((-106.1, 1.25, -91.4), (-202.7, 6.0, -117.3), 50.0),
    "ventre_tele": ((-106.1, 1.25, -91.4), (-9038.0, 640.0, 1005.0), 15.0),
}


@nb.njit(parallel=True, fastmath=True)
def march(h, high, step, side, ex, ey, ez, d, out, reach, top):
    """The distance to the land along every ray, inf for the sky. high: the greatest height within each block of 32 nodes and its neighbours, to stride over."""
    n = h.shape[0]
    for i in nb.prange(d.shape[0]):
        for j in range(d.shape[1]):
            dx, dy, dz = d[i, j, 0], d[i, j, 1], d[i, j, 2]
            t, before, out[i, j] = 20.0, 20.0, np.inf
            while t < reach:
                y = ey + dy * t
                if y > top and dy > 0:
                    break
                r, c = (ez + dz * t + side) / step, (ex + dx * t + side) / step
                p, q = int(r), int(c)
                if r < 0 or c < 0 or p >= n - 1 or q >= n - 1:
                    break
                if min(y, y + dy * 32 * step) > high[p >> 5, q >> 5]:
                    before = t
                    t += 32 * step
                    continue
                fr, fc = r - p, c - q
                g = (h[p, q] * (1 - fc) + h[p, q + 1] * fc) * (1 - fr) + (h[p + 1, q] * (1 - fc) + h[p + 1, q + 1] * fc) * fr
                if y < g:
                    a, b = before, t
                    for _ in range(10):
                        m = 0.5 * (a + b)
                        r, c = (ez + dz * m + side) / step, (ex + dx * m + side) / step
                        p, q = int(r), int(c)
                        fr, fc = r - p, c - q
                        g = (h[p, q] * (1 - fc) + h[p, q + 1] * fc) * (1 - fr) + (h[p + 1, q] * (1 - fc) + h[p + 1, q + 1] * fc) * fr
                        if ey + dy * m < g:
                            b = m
                        else:
                            a = m
                    out[i, j] = 0.5 * (a + b)
                    break
                before = t
                t += min(max((y - g) * 0.45, 1.5 + 0.0002 * t), 400.0)
    return out


@nb.njit(parallel=True, fastmath=True)
def fetch(texture, table, r, c, out):
    """Bilinear colour of an 8-bit sRGB texture at fractional rows and columns, linear."""
    n, m = texture.shape[:2]
    for i in nb.prange(r.shape[0]):
        y, x = min(max(r[i], 0.0), n - 1.001), min(max(c[i], 0.0), m - 1.001)
        p, q = int(y), int(x)
        fy, fx = y - p, x - q
        for k in range(3):
            out[i, k] = (table[texture[p, q, k]] * (1 - fx) + table[texture[p, q + 1, k]] * fx) * (1 - fy) + (table[texture[p + 1, q, k]] * (1 - fx) + table[texture[p + 1, q + 1, k]] * fx) * fy
    return out


@nb.njit(parallel=True, fastmath=True)
def sample(a, r, c, out):
    n, m = a.shape
    for i in nb.prange(r.shape[0]):
        y, x = min(max(r[i], 0.0), n - 1.001), min(max(c[i], 0.0), m - 1.001)
        p, q = int(y), int(x)
        fy, fx = y - p, x - q
        out[i] = (a[p, q] * (1 - fx) + a[p, q + 1] * fx) * (1 - fy) + (a[p + 1, q] * (1 - fx) + a[p + 1, q + 1] * fx) * fy
    return out


class Land:
    """What is drawn: heights (work/drawn4.npy when the canopy is made, else land4.npy), the textures, shadow and sky's share."""

    def __init__(self, sun=None):
        path = os.path.join(WORK, "drawn4.npy")
        self.h = np.array(np.load(path if os.path.exists(path) else os.path.join(WORK, "land4.npy"), mmap_mode="r"))
        # The game's own ground inside the square, coarse but in its place.
        import json
        data = os.path.join(WORLD, "Data")
        outer = next(g for g in json.load(open(os.path.join(data, "world.json")))["grids"] if g["name"] == "outer")
        own = np.fromfile(os.path.join(data, "grid_outer.f32"), np.float32).reshape(4, outer["nz"], outer["nx"])[0, ::-1]
        fine = np.arange(1501) / 2.0
        at = (SIDE - 3000) // STEP
        block = np.empty((1501, 1501), np.float32)
        bilinear(own.astype(np.float32), np.repeat(fine[:, None], 1501, 1).astype(np.float32), np.repeat(fine[None], 1501, 0).astype(np.float32), block)
        self.h[at:at + 1501, at:at + 1501] = block
        self.sun = SUN if sun is None else sun
        k = (N + 31) // 32
        high = np.full((k, k), -1e9, np.float32)
        m = (N // 32) * 32
        high[:N // 32, :N // 32] = self.h[:m, :m].reshape(N // 32, 32, N // 32, 32).max((1, 3))
        high[high < -1e8] = 1e9
        from scipy import ndimage
        self.high = ndimage.maximum_filter(high, 3)
        half = self.h[::2, ::2]
        self.shade = cast_shadow(np.ascontiguousarray(half), 8.0, float(self.sun[0]), float(self.sun[1]), float(self.sun[2]), 14000.0, 3.0)
        self.sky = np.array(np.load(os.path.join(WORK, "prep_sky.npy"), mmap_mode="r"))
        Image.MAX_IMAGE_PIXELS = None
        self.near = np.asarray(Image.open(os.path.join(OUT, "range_near.png")).convert("RGB"))
        self.far = np.asarray(Image.open(os.path.join(OUT, "range_far.png")).convert("RGB"))
        self.own = np.asarray(Image.open(os.path.join(WORLD, "Ground", "plan_outer.png")).convert("RGB"))
        self.table = to_linear(np.arange(256) / 255.0).astype(np.float32)

    def colour(self, x, z):
        out = np.empty((len(x), 3), np.float32)
        s = 2 * SQUARE / self.far.shape[0]
        fetch(self.far, self.table, ((z + SQUARE) / s - 0.5).astype(np.float32), ((x + SQUARE) / s - 0.5).astype(np.float32), out)
        inside = (x > NEAR[0]) & (x < NEAR[1]) & (z > NEAR[2]) & (z < NEAR[3])
        if inside.any():
            t = np.empty((int(inside.sum()), 3), np.float32)
            s = (NEAR[1] - NEAR[0]) / self.near.shape[0]
            out[inside] = fetch(self.near, self.table, ((z[inside] - NEAR[2]) / s - 0.5).astype(np.float32), ((x[inside] - NEAR[0]) / s - 0.5).astype(np.float32), t)
        inside = (np.abs(x) < GROUND_HALF) & (np.abs(z) < GROUND_HALF)
        if inside.any():
            t = np.empty((int(inside.sum()), 3), np.float32)
            out[inside] = fetch(self.own, self.table, ((z[inside] + 3072) / 6 - 0.5).astype(np.float32), ((x[inside] + 3072) / 6 - 0.5).astype(np.float32), t)
        return out

    def picture(self, eye, look, fov, width, height, samples=3, air=True, parts=None):
        d, _ = range_air.rays(width * samples, height * samples, fov, eye, look)
        t = np.empty(d.shape[:2], np.float64)
        march(self.h, self.high, float(STEP), float(SIDE), *[float(v) for v in eye], d, t, 34700.0, float(self.h.max()) + 5.0)
        hit = np.isfinite(t)
        p = np.array(eye) + d[hit] * t[hit][:, None]
        x, z = p[:, 0], p[:, 2]
        r, c = ((z + SIDE) / STEP).astype(np.float32), ((x + SIDE) / STEP).astype(np.float32)
        # Slopes over about the pixel's own footprint, not finer than the mesh's cells.
        pixel = 2 * math.tan(math.radians(fov) / 2) / (height * samples)
        wide = np.clip(t[hit] * pixel * 0.8 / STEP, 1.0, 6.0).astype(np.float32)
        e = [np.empty(len(x), np.float32) for _ in range(4)]
        for k, (a, b) in enumerate(((0, 1), (0, -1), (1, 0), (-1, 0))):
            sample(self.h, r + a * wide, c + b * wide, e[k])
        gx, gz = (e[0] - e[1]) / (2 * STEP * wide), (e[2] - e[3]) / (2 * STEP * wide)
        length = np.sqrt(gx ** 2 + gz ** 2 + 1)
        cosine = np.clip((-gx * self.sun[0] + self.sun[1] - gz * self.sun[2]) / length, 0, 1)
        shade, sky = np.empty(len(x), np.float32), np.empty(len(x), np.float32)
        sample(self.shade, r / 2, c / 2, shade)
        sample(self.sky, r / 2 - 0.5, c / 2 - 0.5, sky)
        base = self.colour(x, z)
        up = np.clip(0.5 + 0.5 / length, 0, 1) * sky
        # Sun, sky, and the light the lit valley and slopes throw back.
        light = range_air.SUN_LIGHT * (cosine * shade)[:, None] + range_air.SKY_LIGHT * up[:, None] + (range_air.SUN_LIGHT * 0.68 * 0.12) * (1.0 - 0.75 * up)[:, None]
        radiance = np.zeros(d.shape)
        radiance[hit] = base * light / math.pi
        if parts is not None:
            parts.update(base=np.zeros(d.shape, np.float32), distance=t, x=np.full(d.shape[:2], np.nan), z=np.full(d.shape[:2], np.nan))
            parts["base"][hit], parts["x"][hit], parts["z"][hit] = base, x, z
        if air:
            radiance = range_air.air(radiance, t, d, eye[1])
        return radiance.reshape(height, samples, width, samples, 3).mean((1, 3))


def main():
    args, scale, samples = [], 1.0, 3
    it = iter(sys.argv[1:])
    for a in it:
        if a == "--scale":
            scale = float(next(it))
        elif a == "--samples":
            samples = int(next(it))
        else:
            args.append(a)
    out, names = args[0], args[1:] or list(VIEWS)
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    land = Land()
    print(f"land read {time.time() - t0:.0f} s", flush=True)
    for name in names:
        eye, look, fov = VIEWS[name]
        w, h = int(1920 * scale), int(1080 * scale)
        image = range_air.film(land.picture(eye, look, fov, w, h, samples))
        Image.fromarray((image * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, name + ".png"))
        print(f"{name} {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
