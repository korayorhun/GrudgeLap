"""The shoulder's relief in numbers: what the engine raises the gravel strip by (road_shaders.py Gravel, and Bed, Rise, Cutting, Abroad, Told and Years under it), for the makers that set things on it.
The same formulas line by line, so a change there belongs here too. All arrays; metres unless a name says millimetres.

    relief = Relief()
    mm = relief.gravel(path, s, d, side, x, z)      # over the wheels' height; path: 0 to 3 (Common, Speed, Stunt, Final), s: metres along it, d: out from the asphalt's edge, side: 1 right, -1 left
    mm = relief.rim(path, s, x)                     # the asphalt itself, x metres right of its middle: 0 where it is whole
"""
import os

from scipy import ndimage as ndi

from road_lib import *

SECTIONS, HALF = 6, 5.5
LOW, SPAN, DEEP = -20.0, 44.0, 52.0                      # millimetres: road_gravel.py's heights, road_shaders.py RIM_DEEP


def even(a, b, t):
    k = np.clip((t - a) / (b - a), 0.0, 1.0)
    return k * k * (3.0 - 2.0 * k)


def tap(picture, u, v):
    """A picture read with straight lines between its pixels, repeating; u along its columns, 0 to 1."""
    h, w = picture.shape
    return ndi.map_coordinates(picture, [np.asarray(v) * h - 0.5, np.asarray(u) * w - 0.5], order=1, mode="grid-wrap")


def halved(picture):
    """The picture as the shader reads it at level 1.5 of its smaller copies: half way between a half and a quarter of its size."""
    half = lambda p: 0.25 * (p[::2, ::2] + p[1::2, ::2] + p[::2, 1::2] + p[1::2, 1::2])
    one = half(picture)
    return 0.5 * (one + ndi.zoom(half(one), 2, order=1, mode="nearest", grid_mode=True))


def lengths():
    """Each path's length and how long one of the 88 m sections lies on it (road_materials.py whole, span)."""
    frames = np.fromfile(os.path.join(os.path.dirname(OUT), "Data", "frames.f32"), np.float32).reshape(-1, 17)
    whole = [float(frames[frames[:, 0].astype(int) == k, 13].max()) for k in range(4)]
    return whole, [w / max(1, round(w / 88.0)) for w in whole]


class Relief:
    def __init__(self):
        from PIL import Image
        read = lambda name: np.asarray(Image.open(os.path.join(OUT, name)), np.float32) / 255.0
        self.noise = np.moveaxis(read("T_Road_Noise.png"), 2, 0)
        self.stones = [read(f"T_Road_Stones{k}_Color_2k.png")[..., 3] for k in range(4)]
        self.cover = [read(f"T_Road_Section{k}_Color.png")[..., 3] for k in range(SECTIONS)]
        self.high = [halved(read(f"T_Road_Section{k}_Data.png")[..., 1]) for k in range(SECTIONS)]
        self.span = np.array(lengths()[1])

    def tell(self, x, z, d):
        """Abroad and Told: lane, gravel, the noises' near and mid part that the heaps are made of, and the steps by which the stones' cuttings change."""
        read = lambda u, v: [tap(c, u, v) for c in self.noise]
        near, far = read(x / 6.3, z / 6.3), read(x / 47.0, z / 47.0)
        mid = read((0.8 * x - 0.6 * z) / 21.0 + 0.35 * far[0], (0.6 * x + 0.8 * z) / 21.0 + 0.35 * far[1])
        waves = np.sin(0.231 * x + 0.118 * z + 1.3) + 0.8 * np.sin(-0.137 * x + 0.262 * z + 4.1) + 0.7 * np.sin(0.071 * x - 0.049 * z + 0.4) + 0.45 * np.sin(0.43 * x + 0.31 * z + 2.2)
        green = even(-0.10, 1.00, waves)
        turns = far[3] * 3.0 + near[2], far[1] * 3.0 + near[3]
        near, mid, far = ([4.0 * c - 2.0 for c in n] for n in (near, mid, far))
        away = d + 1.4 * green - 0.5
        lane = even(0.45, -0.10, d - 0.52 - 0.24 * far[1] - 0.26 * mid[0] - 0.10 * near[1]) * np.clip(0.76 + 0.32 * far[0] + 0.20 * mid[1], 0.0, 1.0)
        lane = np.maximum(lane, 0.75 * even(0.32, 0.02, d + 0.16 * near[0] + 0.10 * mid[1]))
        gravel = 1.00 - 0.30 * even(0.7, 2.3, away) - 0.62 * even(1.9, 4.2, away) + 0.16 * near[0] + 0.32 * mid[1] + 0.14 * far[1]
        return lane, gravel, near[1], 0.12 * far[0] + 0.10 * near[1] + 0.10 * mid[0], turns

    def rise(self, layer, x, y, step):
        f, n = np.modf(step * 7.0)
        h = []
        for k in (n, n + 1.0):
            angle = np.mod(k * 0.754878 + 0.31, 1.0) * 6.2831853
            c, s = np.cos(angle), np.sin(angle)
            u, v = (c * x - s * y) / 4.0 + np.mod(k * 0.569840, 1.0), (s * x + c * y) / 4.0 + np.mod(k * 0.381966, 1.0)
            if layer >= 0:
                h.append(tap(self.stones[layer], u, v))
            else:
                h.append(np.where(np.mod(k * 0.618034 + 0.35, 1.0) >= 0.42, tap(self.stones[1], u, v), tap(self.stones[0], u, v)))
        w = np.where(f <= 0.20, 0.0, np.where(f >= 0.80, 1.0, even(0.40, 0.60, f + 0.25 * (h[1] - h[0]))))
        return lerp(h[0], h[1], w)

    def section(self, pictures, path, s, x):
        """One of the road's maps at metres along a path and right of its middle."""
        n = np.floor(s / self.span[path])
        f = s / self.span[path] - n
        n = n + 5.0 * path + 6.0
        turn = np.floor(n / 6.0)
        number = np.mod(5.0 - (n - 6.0 * turn) + 2.0 * turn, 6.0).astype(int)
        mu, mv = np.mod(n * 0.618034 + 0.13, 1.0) >= 0.5, np.mod(n * 0.754878 + 0.41, 1.0) >= 0.5
        u, v = np.where(mu, -x, x) / 11.0 + 0.5, np.where(mv, 1.0 - f, f)
        out = np.zeros(len(s))
        for k in range(SECTIONS):
            m = number == k
            if m.any():
                out[m] = tap(pictures[k], u[m], v[m])
        return out

    def gravel(self, path, s, d, side, x, z):
        lane, gravel, near, tone, turns = self.tell(x, z, d)
        qx, qy = d, s + 57.0 * side
        mixed = lambda want, a, b: even(-0.09, 0.09, (want - 0.5) * 1.5 + 0.60 * (b - a))
        h = self.rise(-1, qx, qy, turns[1])
        packed, g = self.rise(2, qx + 2.3, qy + 1.1, turns[0]), self.rise(3, qx, qy, turns[0])
        h = np.where(0.62 * lane > 0.07, lerp(h, packed, mixed(0.62 * lane, h, packed)), h)
        h = np.where(gravel < 0.86, lerp(g, h, mixed(gravel, g, h)), h)
        still = even(3.5, 2.9, d)
        large = (1.0 - 0.75 * lane) * (3.5 * near + 38.0 * tone) - 5.0 * lane
        cover = self.section(self.cover, path, s, side * np.minimum(d + HALF, 5.49))
        cover = lerp(cover, 1.0, even(-0.05, 0.015, d))
        rim = np.clip(-12.0 + 14.0 * near + 45.0 * tone, -30.0, 5.0)
        edge = np.minimum(rim, 49.0 * (cover - 0.74)) * even(0.55, 0.02, d + 0.07 * near)
        return large * still + edge + (LOW + SPAN * h) * lerp(0.35, 1.0, still)

    def rim(self, path, s, x):
        high = self.section(self.high, path, s, np.clip(x, -5.478, 5.478))
        high = high + 0.32 * even(0.69, 0.58, high) * (tap(self.stones[0], x / 6.4, s / 6.4) - 0.4545)
        return -DEEP * even(0.64, 0.42, high) * even(4.95, 5.0, np.abs(x))
