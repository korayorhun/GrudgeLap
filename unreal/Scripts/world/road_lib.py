"""What the road package's makers share: folders, colour, noise that meets at the ends of a section, scans, stamps."""
import math
import os
import site
import subprocess
import sys

try:
    import numpy as np
except ImportError:            # python -I leaves the user's packages out
    sys.path.append(site.getusersitepackages())
    import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # .../unreal
OUT = os.path.join(ROOT, "Import", "World", "Road")
SRC = os.path.join(OUT, "src")
POLYHAVEN = os.path.join(ROOT, "Import", "PolyHaven", "textures")


# ---- colour ----------------------------------------------------------------------------------------------

def to_linear(srgb8):
    """8-bit sRGB to linear float32, by table."""
    x = np.arange(256, dtype=np.float32) / 255.0
    table = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)
    return table[srgb8]


def to_srgb8(linear, rng=None):
    """Linear to 8-bit sRGB, with half a step of noise against banding."""
    x = np.clip(linear, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4, dtype=np.float32) - 0.055) * 255.0
    if rng is not None:
        s = s + rng.random(s.shape, dtype=np.float32) - 0.5
    return np.clip(np.rint(s), 0, 255).astype(np.uint8)


def srgb(r, g, b):
    """An 8-bit sRGB triple as a linear colour."""
    return to_linear(np.array([r, g, b], np.uint8)).astype(np.float32)


def luminance(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ---- pictures --------------------------------------------------------------------------------------------

def read_rgb(path):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def read_grey16(path, size=None):
    """A height map as float32 0..1 at its full depth (Pillow drops 16-bit colour PNGs to 8 bits; ffmpeg does not)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as im:
        w, h = im.size
    scale = ["-vf", f"scale={size}:{size}:flags=area"] if size and size != w else []
    if scale:
        w = h = size
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, *scale, "-pix_fmt", "gray16le", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint16).reshape(h, w).astype(np.float32) / 65535.0


def save(path, array, quality=95):
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im = Image.fromarray(array)
    if path.lower().endswith(".jpg"):
        im.save(path, quality=quality, subsampling=0)
    else:
        im.save(path, compress_level=6)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        raise RuntimeError(f"{path} was not written")
    print(f"  {os.path.relpath(path, OUT)}  {array.shape[1]}x{array.shape[0]}  {os.path.getsize(path) / 1e6:.1f} MB")


# ---- noise -----------------------------------------------------------------------------------------------

def spline(field, shape, periodic=(False, False), rows=None):
    """A coarse lattice drawn up to shape with cubic interpolation, one axis after the other. rows: only these (from, to)."""
    out = field
    for axis in (0, 1):
        n, m = out.shape[axis], shape[axis]
        at = np.arange(*rows) if rows is not None and axis == 0 else np.arange(m)
        pos = (at * ((n if periodic[axis] else n - 1) / (m if periodic[axis] else max(m - 1, 1)))).astype(np.float32)
        i = np.floor(pos).astype(np.int64)
        t = (pos - i).astype(np.float32)
        idx = [(i + k) % n if periodic[axis] else np.clip(i + k, 0, n - 1) for k in (-1, 0, 1, 2)]
        w = [(-0.5 * t + t * t - 0.5 * t ** 3), (1 - 2.5 * t * t + 1.5 * t ** 3), (0.5 * t + 2 * t * t - 1.5 * t ** 3), (-0.5 * t * t + 0.5 * t ** 3)]
        view = (-1, 1) if axis == 0 else (1, -1)
        out = sum(np.take(out, k, axis=axis) * c.reshape(view) for k, c in zip(idx, w)).astype(np.float32)
    return out


def noise(rng, shape, cell, periodic=(False, False)):
    """Smooth noise, mean 0, deviation about 1, with features of about cell pixels (one number, or rows and columns)."""
    cy, cx = cell if isinstance(cell, tuple) else (cell, cell)
    ny, nx = max(4, int(round(shape[0] / cy)) + (0 if periodic[0] else 3)), max(4, int(round(shape[1] / cx)) + (0 if periodic[1] else 3))
    lattice = rng.standard_normal((ny, nx)).astype(np.float32)
    return spline(lattice, shape, periodic) * 1.25


def fbm(rng, shape, cell, octaves=4, gain=0.5, periodic=(False, False)):
    """Fractal noise, deviation about 1: octaves of halved cells."""
    total = np.zeros(shape, np.float32)
    power = 0.0
    a = 1.0
    cy, cx = cell if isinstance(cell, tuple) else (cell, cell)
    for o in range(octaves):
        f = 0.5 ** o
        if min(cy * f, cx * f) < 1.0:
            break
        total += a * noise(rng, shape, (cy * f, cx * f), periodic)
        power += a * a
        a *= gain
    return total / math.sqrt(power)


class Noise:
    """fbm over a large picture, worked out only for the rows asked for: Noise(rng, (h, w), cell, octaves)[from:to]."""
    def __init__(self, rng, shape, cell, octaves=1, gain=0.5):
        cy, cx = cell if isinstance(cell, tuple) else (cell, cell)
        self.shape, self.layers = shape, []
        power, a = 0.0, 1.0
        for o in range(octaves):
            f = 0.5 ** o
            if o and min(cy * f, cx * f) < 1.0:
                break
            ny, nx = max(4, int(round(shape[0] / (cy * f))) + 3), max(4, int(round(shape[1] / (cx * f))) + 3)
            self.layers.append((a, rng.standard_normal((ny, nx)).astype(np.float32)))
            power += a * a
            a *= gain
        self.scale = 1.25 / math.sqrt(power)

    def __getitem__(self, rows):
        a, b, _ = rows.indices(self.shape[0])
        total = np.zeros((b - a, self.shape[1]), np.float32)
        for weight, lattice in self.layers:
            total += weight * spline(lattice, self.shape, rows=(a, b))
        return total * self.scale


def noise1(rng, n, cell, octaves=3, gain=0.5):
    """Fractal noise along a line, deviation about 1."""
    total = np.zeros(n, np.float32)
    power, a = 0.0, 1.0
    for o in range(octaves):
        c = cell * 0.5 ** o
        if c < 1.0:
            break
        k = max(4, int(n / c) + 4)
        total += a * spline(rng.standard_normal((k, 1)).astype(np.float32), (n, 1))[:, 0] * 1.1
        power += a * a
        a *= gain
    return total / math.sqrt(power)


def blur(a, sigma, mode=("nearest", "nearest")):
    """Gaussian blur; wide ones on a smaller copy, which is as good and many times quicker."""
    from scipy import ndimage as ndi
    if sigma < 0.3:
        return a.copy()
    step = int(sigma // 4)
    if step >= 2 and min(a.shape[:2]) // step >= 8:
        h, w = a.shape[0] // step * step, a.shape[1] // step * step
        if h == a.shape[0] and w == a.shape[1]:
            small = a.reshape(h // step, step, w // step, step).mean((1, 3), dtype=np.float32)
            small = ndi.gaussian_filter(small, sigma / step, mode=mode)
            periodic = tuple(m == "wrap" for m in mode)
            if any(periodic) or True:
                # cell centres: shift the sampling half a cell
                ys = (np.arange(a.shape[0], dtype=np.float32) + 0.5) / step - 0.5
                xs = (np.arange(a.shape[1], dtype=np.float32) + 0.5) / step - 0.5
                out = small
                for axis, p, per in ((0, ys, periodic[0]), (1, xs, periodic[1])):
                    n = out.shape[axis]
                    i = np.floor(p).astype(np.int64)
                    t = (p - i).astype(np.float32)
                    i0, i1 = (i % n, (i + 1) % n) if per else (np.clip(i, 0, n - 1), np.clip(i + 1, 0, n - 1))
                    view = (-1, 1) if axis == 0 else (1, -1)
                    out = np.take(out, i0, axis) * (1 - t).reshape(view) + np.take(out, i1, axis) * t.reshape(view)
                return out.astype(np.float32)
    return ndi.gaussian_filter(a.astype(np.float32), sigma, mode=mode)


# ---- stamps ----------------------------------------------------------------------------------------------

def stamp_max(field, ys, xs, value, slope, floor=None):
    """field = max(field, value - slope * distance) for every point of a path: a band or a groove round it.
    value: at the point; slope: per pixel; floor: how low it matters (sets the window)."""
    h, w = field.shape
    floor = 0.0 if floor is None else floor
    value = np.broadcast_to(np.asarray(value, np.float32), ys.shape)
    slope = np.broadcast_to(np.asarray(slope, np.float32), ys.shape)
    for y, x, v, s in zip(ys.tolist(), xs.tolist(), value.tolist(), slope.tolist()):
        r = (v - floor) / s
        if r <= 0.0:
            continue
        y0, y1, x0, x1 = max(0, int(y - r)), min(h, int(y + r) + 2), max(0, int(x - r)), min(w, int(x + r) + 2)
        if y0 >= y1 or x0 >= x1:
            continue
        dy = np.arange(y0, y1, dtype=np.float32)[:, None] - y
        dx = np.arange(x0, x1, dtype=np.float32)[None, :] - x
        d = np.sqrt(dy * dy + dx * dx)
        window = field[y0:y1, x0:x1]
        np.maximum(window, v - s * d, out=window)


def least_path(cost, target, pull, bend=0.35):
    """The way of least cost across an image from its first column to its last, one row per column: how a crack runs
    round the stones. target: the row it is drawn to, per column; pull: how strongly; bend: the price of a step aside."""
    rows, cols = cost.shape
    row = np.arange(rows, dtype=np.float32)
    best = cost[:, 0] + pull * (row - target[0]) ** 2
    back = np.zeros((cols, rows), np.int8)
    big = np.float32(1e9)
    for j in range(1, cols):
        up = np.concatenate(([big], best[:-1])) + bend
        down = np.concatenate((best[1:], [big])) + bend
        stay = best
        choice = np.where(stay <= up, np.where(stay <= down, 0, 1), np.where(up <= down, -1, 1)).astype(np.int8)
        best = np.minimum(stay, np.minimum(up, down)) + cost[:, j] + pull * (row - target[j]) ** 2
        back[j] = choice
    path = np.empty(cols, np.int64)
    path[-1] = int(np.argmin(best))
    for j in range(cols - 1, 0, -1):
        path[j - 1] = path[j] + back[j, path[j]]
    return path


def halve(a):
    """Half the size, each pixel the mean of four."""
    h, w = a.shape[0] // 2, a.shape[1] // 2
    return a[:h * 2, :w * 2].reshape(h, 2, w, 2, *a.shape[2:]).mean((1, 3), dtype=np.float32)
