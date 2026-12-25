"""What of the far land the player can see: rays from some 60 points of the road over the game's own hills and the drawn land.

Usage: python -I range_view.py        reads world.json, frames.f32, plan.npz, grid_outer.f32 and work/land4.npy; writes work/view.npz and work/view.png

view.npz, on 16 m cells over +-24576 m (rows = z, columns = x, the game's metres): count (from how many points a cell is seen), near (the least distance, metres),
open (seen if the game's hills were cut down to 3 m, from 12 m up: what a jump, the loop's top or other hills may show one day).
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *
import numba as nb
from range_land import N, SIDE, STEP

CELL = 16
RAYS = 12288


def eyes(data):
    """Points along the two routes: the driver's eye on the road and, every third one, the camera of a high jump."""
    world = json.load(open(os.path.join(data, "world.json")))
    names = world["frames"]["columns"]
    f = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(names))
    pick = f[np.linspace(0, len(f) - 1, 60).astype(int)]
    up = np.where(np.arange(len(pick)) % 3 == 0, 9.0, 1.5)
    return np.stack([pick[:, 1], pick[:, 2] + up, -pick[:, 3]], 1).astype(np.float64)


def surface(data):
    """The drawn land on 8 m nodes with the game's own ground in the middle."""
    land = np.load(os.path.join(WORK, "land4.npy"), mmap_mode="r")
    h = np.array(land[::2, ::2])
    outer = next(g for g in json.load(open(os.path.join(data, "world.json")))["grids"] if g["name"] == "outer")
    own = np.fromfile(os.path.join(data, "grid_outer.f32"), np.float32).reshape(4, outer["nz"], outer["nx"])[0, ::-1]     # rows south, 8 m, +-3000 m
    at = (SIDE - 3000) // 8
    h[at:at + own.shape[0], at:at + own.shape[1]] = own
    return h


@nb.njit(parallel=True, fastmath=True)
def look(h, step, side, ex, ey, ez, rays, reach, cell, count, near):
    n, m = h.shape[0], count.shape[0]
    for k in nb.prange(rays):
        a = 2.0 * math.pi * (k + 0.5) / rays
        dx, dz = math.cos(a), math.sin(a)
        best, t = -1e9, 30.0
        while t < reach:
            x, z = (ex + dx * t + side) / step, (ez + dz * t + side) / step
            i, j = int(z), int(x)
            if i < 0 or j < 0 or i >= n - 1 or j >= n - 1:
                break
            fr, fc = z - i, x - j
            y = (h[i, j] * (1 - fc) + h[i, j + 1] * fc) * (1 - fr) + (h[i + 1, j] * (1 - fc) + h[i + 1, j + 1] * fc) * fr
            slope = (y - ey) / t
            if slope > best - 0.0002:
                best = max(best, slope)
                r, c = int((ez + dz * t + side) / cell), int((ex + dx * t + side) / cell)
                if 0 <= r < m and 0 <= c < m:
                    count[r, c] = 1
                    if t < near[r, c]:
                        near[r, c] = t
            t += max(6.0, t * 0.0012)


def main():
    t0 = time.time()
    data = os.path.join(WORLD, "Data")
    h = surface(data).astype(np.float32)
    points = eyes(data)
    m = 2 * SIDE // CELL
    total, near = np.zeros((m, m), np.uint8), np.full((m, m), 1e6, np.float32)
    for k, (x, y, z) in enumerate(points):
        seen = np.zeros((m, m), np.uint8)
        look(h, 8.0, float(SIDE), x, y, z, RAYS, 34000.0, float(CELL), seen, near)
        total += seen
    low, spare, bare = h.copy(), np.full((m, m), 1e6, np.float32), np.zeros((m, m), np.uint8)
    at = (SIDE - 3000) // 8
    low[at:at + 751, at:at + 751] = np.minimum(low[at:at + 751, at:at + 751], 3.0)
    for x, y, z in points[::4]:
        look(low, 8.0, float(SIDE), x, y + 12.0, z, RAYS, 34000.0, float(CELL), bare, spare)
    np.savez_compressed(os.path.join(WORK, "view.npz"), count=total, near=near, open=bare)
    km = (CELL / 1000.0) ** 2
    axis = (np.arange(m) + 0.5) * CELL - SIDE
    far = np.hypot(axis[None], axis[:, None])
    beyond = np.maximum(np.abs(axis)[None], np.abs(axis)[:, None]) > GROUND_HALF
    print(f"{len(points)} points, {time.time() - t0:.0f} s; seen: {km * (total > 0)[beyond].sum():.0f} km2")
    for a, b in ((0, 6), (6, 8), (8, 10), (10, 12), (12, 14), (14, 17), (17, 20), (20, 24), (24, 35)):
        w = beyond & (far >= a * 1000) & (far < b * 1000)
        print(f"  {a:2d}..{b:2d} km: seen {km * (w & (total > 0)).sum():6.1f} of {km * w.sum():6.1f} km2, from a third of the points {km * (w & (total > 20)).sum():6.1f}")
    from PIL import Image
    shade = h[1:-1:2, 1:-1:2]
    gz, gx = np.gradient(shade, 16.0)
    light = np.clip((-gx * SUN[0] + SUN[1] - gz * SUN[2]) / np.sqrt(gx ** 2 + gz ** 2 + 1), 0, 1)[:m, :m]
    rgb = np.repeat((light * 200)[..., None], 3, 2)
    share = np.clip(total[:light.shape[0], :light.shape[1], None] / 30.0, 0, 1)
    rgb = np.where(share > 0, rgb * 0.5 + np.array([255, 120, 0]) * (0.2 + 0.4 * share), rgb)
    # The picture as a map: true north up, so the game's rows and columns both turned round.
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)[::-1, ::-1]).resize((1536, 1536), Image.BOX).save(os.path.join(WORK, "view.png"))


if __name__ == "__main__":
    main()
