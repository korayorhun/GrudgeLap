"""Shared pieces of the far land's scripts (range_*.py): the frame, windows of remote cloud-optimised GeoTIFFs, small image helpers.

The frame is tools/make-terrain.py's: the game's metres (x, z as in glTF, z south in the game's own words) about the circuit's centre (CX, CZ), laid on a
transverse Mercator plane about LAT, LON: true east = -(x - CX), true north = z - CZ. BASE is the valley floor there, metres above the sea.
"""
import math
import os
import site
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.append(site.getusersitepackages())
import numpy as np

LAT, LON = 43.668, -110.664
CX, CZ = -7.4, 115.6
HALF = 24000.0                                   # the detailed land's half side, metres
EARTH = 6371000.0 / (1.0 - 0.13)                 # the Earth's radius with the air's refraction (game/src/RealLand.cs)
SUN = np.array([-0.431, 0.682, -0.591]) / np.linalg.norm([-0.431, 0.682, -0.591])      # towards the game's sun, the game's axes
GROUND_HALF = 3072.0                             # the game's own ground ends here
SQUARE = 24576.0                                 # the detailed land and the far texture: +-this, 6 m a texel at 8192
NEAR = (-10240.0, 14336.0, -9216.0, 15360.0)     # the near texture's rectangle: x0, x1, z0, z1, 3 m a texel (the range's faces and the hills east of the road)
NORTH = (3072.0, 11264.0, 24576.0, 32768.0)      # the range's northern end beyond the square, 8 m a texel (range_north.py)
# The range as the circuit's middle sees it (range_photo.py): the eye, the azimuths (degrees from +x, true west, towards +z, true north), the rise over the run from the lowest row to the highest.
VALLEY = {"eye": (0.0, 4.0, 0.0), "azimuth": (-12.0, 72.0), "holds": (-10.2, 69.6), "rise": (-0.008, 0.162)}

TM = f"+proj=tmerc +lat_0={LAT} +lon_0={LON} +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
AGENT = {"User-Agent": "Mozilla/5.0 (asset fetch)"}

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
WORLD = os.path.join(ROOT, "unreal", "Import", "World")
OUT = os.path.join(WORLD, "Range")
# Five gigabytes of downloads and work files: another place may be named.
PKG = os.environ.get("GLP_RANGE_WORK", OUT)
SRC = os.path.join(PKG, "_src")
WORK = os.path.join(PKG, "work")


def to_map(x, z):
    """The plane's true east and north of points in the game's metres."""
    return -(np.asarray(x) - CX), np.asarray(z) - CZ


def transformer(epsg):
    """From the plane (east, north) to a map's coordinates."""
    from pyproj import Transformer
    return Transformer.from_crs(TM, f"EPSG:{epsg}", always_xy=True)


# ---- remote files ------------------------------------------------------------------------------------------------------

class Remote:
    """A file on a web server read by ranges, for tifffile: what was read is kept, in blocks."""

    def __init__(self, url, block=1 << 16):
        self.url, self.block, self.at, self.kept, self.lock, self.read_bytes = url, block, 0, {}, threading.Lock(), 0
        self.size = None
        self.fetch(0, block)

    def fetch(self, start, count, tries=5):
        for k in range(tries):
            try:
                q = urllib.request.Request(self.url, headers={**AGENT, "Range": f"bytes={start}-{start + count - 1}"})
                with urllib.request.urlopen(q, timeout=60) as r:
                    data = r.read()
                    if self.size is None:
                        self.size = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                        self.kept[0] = data
                    self.read_bytes += len(data)
                    return data
            except Exception:
                if k == tries - 1:
                    raise
                time.sleep(1.5 * (k + 1))

    def seek(self, offset, whence=0):
        self.at = offset if whence == 0 else self.at + offset if whence == 1 else self.size + offset
        return self.at

    def tell(self):
        return self.at

    def seekable(self):
        return True

    def readable(self):
        return True

    def read(self, count=-1):
        if count is None or count < 0:
            count = self.size - self.at
        count = min(count, self.size - self.at)
        first, last = self.at // self.block, (self.at + max(count, 1) - 1) // self.block
        for b in range(first, last + 1):
            if b not in self.kept:
                self.kept[b] = self.fetch(b * self.block, self.block)
        data = b"".join(self.kept[b] for b in range(first, last + 1))
        start = self.at - first * self.block
        self.at += count
        return data[start:start + count]

    def close(self):
        self.kept.clear()


class Cog:
    """One level of a tiled GeoTIFF on a web server. level 0 is the full resolution, 1 the first overview and so on."""

    def __init__(self, url, level=0):
        import tifffile
        self.remote = Remote(url)
        self.tif = tifffile.TiffFile(self.remote)
        full = self.tif.pages[0]
        pages = [p for p in self.tif.pages if p.samplesperpixel == full.samplesperpixel and not (p.subfiletype & 4)]
        self.levels = [p.shape[:2] for p in pages]
        self.page = pages[level]
        scale, tie = full.tags["ModelPixelScaleTag"].value, full.tags["ModelTiepointTag"].value
        self.rows, self.cols = self.page.shape[:2]
        self.bands = self.page.samplesperpixel
        self.dx, self.dy = scale[0] * full.shape[1] / self.cols, scale[1] * full.shape[0] / self.rows
        self.x0, self.y0 = tie[3] - tie[0] * scale[0], tie[4] + tie[1] * scale[1]
        self.nodata = full.nodata
        self.dtype = self.page.dtype

    def window(self, r0, r1, c0, c1, workers=8):
        """The rows r0..r1 and columns c0..c1 (clipped by the caller), bands last; planar and pixel-interleaved files both."""
        page = self.page
        tile_h, tile_w = page.tilelength, page.tilewidth
        across = (page.imagewidth + tile_w - 1) // tile_w
        down = (page.imagelength + tile_h - 1) // tile_h
        planes = self.bands if page.planarconfig == 2 else 1
        out = np.zeros((r1 - r0, c1 - c0, self.bands), self.dtype)
        jobs = [(p, i, j) for p in range(planes) for i in range(r0 // tile_h, (r1 - 1) // tile_h + 1) for j in range(c0 // tile_w, (c1 - 1) // tile_w + 1)]

        def one(job):
            p, i, j = job
            index = p * across * down + i * across + j
            count = page.databytecounts[index]
            if not count:
                return
            data = self.remote.fetch(page.dataoffsets[index], count)
            tile, _, shape = page.decode(data, index, jpegtables=page.jpegtables)
            tile = np.asarray(tile)[0]
            if tile.ndim == 2:
                tile = tile[..., None]
            a0, a1 = max(r0, i * tile_h), min(r1, i * tile_h + tile.shape[0])
            b0, b1 = max(c0, j * tile_w), min(c1, j * tile_w + tile.shape[1])
            piece = tile[a0 - i * tile_h:a1 - i * tile_h, b0 - j * tile_w:b1 - j * tile_w]
            if planes == 1:
                out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = piece
            else:
                out[a0 - r0:a1 - r0, b0 - c0:b1 - c0, p] = piece[..., 0]

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(one, jobs))
        return out

    def box(self, x0, x1, y0, y1, **more):
        """The part of a map rectangle this file covers: (array, x of its left edge, y of its top edge), or None."""
        c0, c1 = max(int(math.floor((x0 - self.x0) / self.dx)), 0), min(int(math.ceil((x1 - self.x0) / self.dx)), self.cols)
        r0, r1 = max(int(math.floor((self.y0 - y1) / self.dy)), 0), min(int(math.ceil((self.y0 - y0) / self.dy)), self.rows)
        if c1 <= c0 or r1 <= r0:
            return None
        return self.window(r0, r1, c0, c1, **more), self.x0 + c0 * self.dx, self.y0 - r0 * self.dy


# ---- colour and masks --------------------------------------------------------------------------------------------------

def to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-9), 1 / 2.4) - 0.055)


def to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def smooth(low, high, x):
    t = np.clip((x - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ---- grids in the game's frame -----------------------------------------------------------------------------------------

def map_coords(x, z, epsg):
    """A map's coordinates of the grid of points x (columns) by z (rows): exact at knots a kilometre apart, bilinear between (off by centimetres)."""
    from scipy import ndimage
    t = transformer(epsg)
    kx = np.linspace(x[0], x[-1], max(int(abs(x[-1] - x[0]) // 1000) + 2, 2))
    kz = np.linspace(z[0], z[-1], max(int(abs(z[-1] - z[0]) // 1000) + 2, 2))
    KX, KZ = np.meshgrid(kx, kz)
    e, n = t.transform(*to_map(KX, KZ))
    u = (np.asarray(x) - kx[0]) / (kx[-1] - kx[0]) * (len(kx) - 1)
    v = (np.asarray(z) - kz[0]) / (kz[-1] - kz[0]) * (len(kz) - 1)
    U, V = np.meshgrid(u, v)
    return tuple(ndimage.map_coordinates(q, [V, U], order=1, mode="nearest") for q in (e, n))


def folder_index(name):
    import json
    folder = os.path.join(SRC, name)
    return folder, json.load(open(os.path.join(folder, "index.json")))


import numba as nb


@nb.njit(parallel=True, fastmath=True)
def bilinear(a, r, c, out):
    """a: 2D; r, c: rows and columns of pixel centres (float32); outside is the nearest edge."""
    n, m = a.shape
    for i in nb.prange(r.shape[0]):
        for j in range(r.shape[1]):
            y, x = min(max(r[i, j], 0.0), n - 1.001), min(max(c[i, j], 0.0), m - 1.001)
            p, q = int(y), int(x)
            fy, fx = y - p, x - q
            out[i, j] = (a[p, q] * (1 - fx) + a[p, q + 1] * fx) * (1 - fy) + (a[p + 1, q] * (1 - fx) + a[p + 1, q + 1] * fx) * fy
    return out


@nb.njit(parallel=True, fastmath=True)
def bicubic(a, r, c, out):
    """Catmull-Rom: keeps the picture's sharpness where bilinear blurs it."""
    n, m = a.shape
    for i in nb.prange(r.shape[0]):
        for j in range(r.shape[1]):
            y, x = min(max(r[i, j], 0.0), n - 1.001), min(max(c[i, j], 0.0), m - 1.001)
            p, q = int(y), int(x)
            fy, fx = y - p, x - q
            total = 0.0
            for k in range(-1, 3):
                d = abs(k - fy)
                wy = (1.5 * d - 2.5) * d * d + 1.0 if d < 1.0 else ((-0.5 * d + 2.5) * d - 4.0) * d + 2.0
                line = 0.0
                for l in range(-1, 3):
                    e = abs(l - fx)
                    wx = (1.5 * e - 2.5) * e * e + 1.0 if e < 1.0 else ((-0.5 * e + 2.5) * e - 4.0) * e + 2.0
                    line += wx * a[min(max(p + k, 0), n - 1), min(max(q + l, 0), m - 1)]
                total += wy * line
            out[i, j] = total
    return out


@nb.njit(parallel=True, fastmath=True)
def cast_shadow(h, step, sx, sy, sz, reach, soft):
    """How much of a sun (direction sx east, sy up, sz south of the game's axes) every node sees, 0..1: marched over the heights, soft over `soft` metres."""
    n, m = h.shape
    out = np.ones((n, m), np.float32)
    flat = math.sqrt(sx * sx + sz * sz)
    ux, uz, rise = sx / flat, sz / flat, sy / flat
    top = h.max()
    for i in nb.prange(n):
        for j in range(m):
            y0, t, least = h[i, j], step * 1.5, 1e9
            while t < reach:
                y = y0 + t * rise
                if y > top:
                    break
                r, c = i + uz * t / step, j + ux * t / step
                p, q = int(r), int(c)
                if r < 0 or c < 0 or p >= n - 1 or q >= m - 1:
                    break
                fr, fc = r - p, c - q
                g = (h[p, q] * (1 - fc) + h[p, q + 1] * fc) * (1 - fr) + (h[p + 1, q] * (1 - fc) + h[p + 1, q + 1] * fc) * fr
                # The half-shadow widens with the way: the sun is a disc of half a degree.
                least = min(least, (y - g) / (soft + 0.0046 * t))
                if least < -1.0:
                    break
                t += step * 0.75 + 0.01 * t
            out[i, j] = min(max(0.5 + 0.5 * least, 0.0), 1.0)
    return out


@nb.njit(parallel=True, fastmath=True)
def sky_view(h, step, directions, reach):
    """The share of the sky every node sees (cosine-weighted about the vertical), from horizons in several directions."""
    n, m = h.shape
    out = np.zeros((n, m), np.float32)
    for i in nb.prange(n):
        for j in range(m):
            total = 0.0
            for k in range(directions):
                a = 2.0 * math.pi * (k + 0.5) / directions
                dx, dz = math.cos(a), math.sin(a)
                best, t = 0.0, step
                while t < reach:
                    r, c = int(i + dz * t / step + 0.5), int(j + dx * t / step + 0.5)
                    if r < 0 or c < 0 or r >= n or c >= m:
                        break
                    s = (h[r, c] - h[i, j]) / t
                    if s > best:
                        best = s
                    t = t * 1.22 + step * 0.5
                total += 1.0 / (1.0 + best * best)
            out[i, j] = total / directions
    return out


@nb.njit(parallel=True, fastmath=True)
def along_contours(a, gx, gz, amount, sigma, out):
    """Averages a picture along the land's level lines, by `amount` (0..1) of it: on a wall seen from the side, what a grid seen from above can only show as
    upright streaks goes, and the ledges, which run level, stay. sigma in cells; gx, gz the slope."""
    n, m = a.shape
    reach = int(math.ceil(2.2 * sigma))
    weights = np.array([math.exp(-0.5 * (k / sigma) ** 2) for k in range(-reach, reach + 1)])
    for i in nb.prange(n):
        for j in range(m):
            w = amount[i, j]
            g = math.sqrt(gx[i, j] ** 2 + gz[i, j] ** 2)
            if w < 0.02 or g < 1e-3:
                out[i, j] = a[i, j]
                continue
            dx, dz = -gz[i, j] / g, gx[i, j] / g
            total, sure = 0.0, 0.0
            for k in range(-reach, reach + 1):
                y, x = min(max(i + dz * k, 0.0), n - 1.001), min(max(j + dx * k, 0.0), m - 1.001)
                p, q = int(y), int(x)
                fy, fx = y - p, x - q
                v = (a[p, q] * (1 - fx) + a[p, q + 1] * fx) * (1 - fy) + (a[p + 1, q] * (1 - fx) + a[p + 1, q + 1] * fx) * fy
                total += weights[k + reach] * v
                sure += weights[k + reach]
            out[i, j] = a[i, j] * (1 - w) + total / sure * w
    return out
