"""Beds of loose stones as height maps that meet themselves at their edges: single stones, knocked off a lump as a crusher does it (road_stones.py broken), are dropped one after the other, roll into
the hollow beside them and stay where they touch. So every stone of the map has a top, sides and a gap round it, which no photograph's height map has: those are flat to a few millimetres, and a
surface raised by them stays a print (0.97). road_gravel.py makes the shoulder's tiles of it."""
import math

import numpy as np
from numba import njit, prange, set_num_threads

set_num_threads(8)


@njit(cache=True)
def raster(p, t, side):
    """The upper and the lower surface of a closed mesh seen from above, on side x side cells over [-0.5, 0.5]; -9 and 9 where there is nothing."""
    top, low = np.full((side, side), -9.0, np.float32), np.full((side, side), 9.0, np.float32)
    for k in range(len(t)):
        a, b, c = p[t[k, 0]], p[t[k, 1]], p[t[k, 2]]
        ax, ay = (a[0] + 0.5) * side - 0.5, (a[1] + 0.5) * side - 0.5
        bx, by = (b[0] + 0.5) * side - 0.5, (b[1] + 0.5) * side - 0.5
        cx, cy = (c[0] + 0.5) * side - 0.5, (c[1] + 0.5) * side - 0.5
        d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(d) < 1e-9:
            continue
        for y in range(max(int(math.ceil(min(ay, by, cy))), 0), min(int(math.floor(max(ay, by, cy))), side - 1) + 1):
            for x in range(max(int(math.ceil(min(ax, bx, cx))), 0), min(int(math.floor(max(ax, bx, cx))), side - 1) + 1):
                u = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / d
                v = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / d
                if u >= -1e-6 and v >= -1e-6 and u + v <= 1.0 + 1e-6:
                    z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
                    top[y, x] = max(top[y, x], z)
                    low[y, x] = min(low[y, x], z)
    return top, low


def shapes(count, seed, side=96):
    """count stones, each as its two surfaces; the longer side seen from above is 1."""
    from road_stones import broken, turned
    tops, lows = np.empty((count, side, side), np.float32), np.empty((count, side, side), np.float32)
    for i in range(count):
        rng = np.random.default_rng(seed * 1000 + i)
        p, t = broken(rng, 4, planes=int(rng.integers(8, 17)), sharp=rng.uniform(10, 24), lumps=rng.uniform(0.04, 0.12), pits=rng.uniform(0.0, 0.16))
        p = p @ turned(rng, 0.45).T
        p -= (p.max(0) + p.min(0)) / 2
        p /= (p.max(0) - p.min(0))[:2].max()
        tops[i], lows[i] = raster(p, t.astype(np.int64), side)
    return tops, lows


@njit(cache=True)
def drop(height, stone, tops, lows, cell, x, y, size, angle, kind, sink, first, ceiling):
    """Drops stones one after the other into height (metres) and writes their numbers, from first on, into stone. cell: the map's step in metres; x, y: (n, tries) places in cells, of which the one
    with the lowest seat is taken; size: metres; sink: the share of its size by which a stone settles into what lies under it; ceiling: one whose middle would come to lie higher is left out."""
    side, wide, tries, placed = tops.shape[1], height.shape[0], x.shape[1], 0
    for k in range(len(size)):
        cells = size[k] / cell
        c, s = math.cos(angle[k]), math.sin(angle[k])
        top, low = tops[kind[k]], lows[kind[k]]
        reach, scale = int(cells * 0.72) + 1, side / cells
        step = max(1, reach // 6)
        best, bi, bj = 1e9, 0, 0
        for q in range(tries):
            ci, cj = int(y[k, q]), int(x[k, q])
            seat = -1e9
            for di in range(-reach, reach + 1, step):
                for dj in range(-reach, reach + 1, step):
                    u, v = (c * dj + s * di) * scale + 0.5 * side, (-s * dj + c * di) * scale + 0.5 * side
                    if u < 0 or v < 0 or u >= side or v >= side:
                        continue
                    b = low[int(v), int(u)]
                    if b < 8.0:
                        seat = max(seat, height[(ci + di) % wide, (cj + dj) % wide] - b * size[k])
            if -1e8 < seat < best:
                best, bi, bj = seat, ci, cj
        best -= sink[k] * size[k]
        if best > ceiling:
            continue
        placed += 1
        for di in range(-reach, reach + 1):
            for dj in range(-reach, reach + 1):
                u, v = (c * dj + s * di) * scale + 0.5 * side - 0.5, (-s * dj + c * di) * scale + 0.5 * side - 0.5
                iu, iv = int(math.floor(u)), int(math.floor(v))
                if iu < 0 or iv < 0 or iu >= side - 1 or iv >= side - 1:
                    continue
                e, f, g, h = top[iv, iu], top[iv, iu + 1], top[iv + 1, iu], top[iv + 1, iu + 1]
                if min(e, f, g, h) < -8.0:
                    continue
                fu, fv = u - iu, v - iv
                z = best + size[k] * ((e * (1 - fu) + f * fu) * (1 - fv) + (g * (1 - fu) + h * fu) * fv)
                i, j = (bi + di) % wide, (bj + dj) % wide
                if z > height[i, j]:
                    height[i, j] = z
                    stone[i, j] = first + k
    return placed


@njit(cache=True, parallel=True)
def sky(height, cell, reach=0.05, turns=12, steps=12):
    """The share of the sky's light each cell gets, from the horizon in several directions."""
    wide = height.shape[0]
    out = np.zeros((wide, wide), np.float32)
    far = np.array([max(reach * ((k + 1) / steps) ** 1.7, (k + 1) * cell) for k in range(steps)])
    for i in prange(wide):
        for j in range(wide):
            total = 0.0
            for t in range(turns):
                c, s, top = math.cos(2 * math.pi * (t + 0.5) / turns), math.sin(2 * math.pi * (t + 0.5) / turns), 0.0
                for k in range(steps):
                    d = far[k]
                    top = max(top, (height[int(i + s * d / cell + 0.5) % wide, int(j + c * d / cell + 0.5) % wide] - height[i, j]) / d)
                total += 1.0 / (1.0 + top * top)
            out[i, j] = total / turns
    return out


def sizes(rng, n, low, high, power):
    """n sizes between low and high whose number falls with that power of the size, as in what a crusher and its sieves leave."""
    a = 1.0 - power
    return (low ** a + rng.random(n) * (high ** a - low ** a)) ** (1.0 / a)


class Bed:
    """A square bed of side x side cells, wide metres. tip() stones onto it, silt() it up, then read height (metres, mean 0 after level()) and stone (each cell's stone, -1: fines)."""

    def __init__(self, rng, side, wide, count=240, seed=98):
        self.rng, self.side, self.wide, self.cell = rng, side, wide, wide / side
        self.tops, self.lows = shapes(count, seed)
        self.height, self.stone = np.zeros((side, side), np.float32), np.full((side, side), -1, np.int32)
        self.size = np.zeros(0)

    def tip(self, a_metre, low, high, power, tries=12, sink=0.12, over=0.012):
        """a_metre: stones to the square metre; over: metres over the bed's mean at which a stone finds no hold any more and is left out."""
        rng, n = self.rng, int(a_metre * self.wide ** 2)
        s = sizes(rng, n, low, high, power)
        roll = (1.6 * s / self.cell)[:, None]
        x, y = ((rng.uniform(0, self.side, (n, 1)) + rng.normal(0, 1, (n, tries)) * roll) % self.side for _ in range(2))
        drop(self.height, self.stone, self.tops, self.lows, self.cell, x, y, s, rng.uniform(0, 2 * math.pi, n), rng.integers(0, len(self.tops), n), np.full(n, sink), len(self.size),
             float(self.height.mean()) + over)
        self.size = np.concatenate([self.size, s])

    def silt(self, level):
        """Fines up to level (metres, a number or a map): whatever lies deeper is covered by them."""
        deep = self.height < level
        self.height = np.where(deep, level, self.height).astype(np.float32)
        self.stone[deep] = -1
        return float(deep.mean())
