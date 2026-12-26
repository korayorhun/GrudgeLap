"""The cabins' tiles: Import/Cabin/Textures/<name>_{BC,ORM,N}.jpg and their rows in Import/Cabin/surfaces.json, from the CC0 scans cabin_fetch.py brings and from noise.

Usage: python cabin_tiles.py [name ...]      (without names: all; other makers' rows in surfaces.json stay)

What a maker may count on:
  - a tintable tile's colour is neutral, its linear mean about 0.85 and written in its row ("mean"), so a material's baseColorFactor is the part's albedo divided by that (cabin_lib does it: tint = the
    albedo); walnut and carbon keep their own colour ("mean" 1: tint 1 is right);
  - roughness is stored as the thing's own (roughnessFactor 1 is right, 0.9 to 1.1 varies it); metal_* and chrome carry metal 1 (metallicFactor 1);
  - the relief is the thing's own at "bump" 1; one tile is `metres` wide on texture coordinates in metres; "u" is the direction the thing runs (a brushed metal's brush, a cloth's weft).
Small tiles are laid again from random patches of the scan, joined along the cuts that show least (image quilting), so that a dashboard's width shows no repeat."""
import json
import os
import sys
import time

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
CABIN = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import", "Cabin")
SOURCE, OUT = os.path.join(CABIN, "Source"), os.path.join(CABIN, "Textures")
SIZE = 2048
MEAN = 0.85
MEANS = {}   # what the linear mean came to, tile by tile (the brightest texels are squeezed, not clipped)


# --- small tools ---------------------------------------------------------------------------------------------------------------------------------------------------
def linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def blur(a, sigma):
    return ndimage.gaussian_filter(a, sigma if np.ndim(sigma) else (sigma, sigma) + (0,) * (a.ndim - 2), mode="wrap")


def noise(size, low, high, seed, stretch=1.0, power=0.0):
    """A seamless random field, zero mean and unit spread, its waves between low and high cycles a tile; stretch > 1 draws them out along u; power < 0 favours the long ones."""
    rng = np.random.default_rng(seed)
    f = np.fft.fft2(rng.standard_normal((size, size)))
    fy, fx = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size, indexing="ij")
    r = np.hypot(fx * stretch, fy)
    band = np.exp(-(np.maximum(low - r, 0) / (0.35 * low + 1e-9)) ** 2) * np.exp(-(np.maximum(r - high, 0) / (0.35 * high)) ** 2)
    a = np.fft.ifft2(f * band * np.maximum(r, 1.0) ** power).real
    return ((a - a.mean()) / a.std()).astype(np.float32)


def normals(height, pixel):
    """OpenGL normals of a height field (metres) with `pixel` metres a texel: x to the right, y up the picture."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * pixel)
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * pixel)
    n = np.stack([-dx, dy, np.ones_like(dx)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def slope_to(n, slope):
    """The normals with their mean slope brought to `slope`."""
    s = n[..., :2] / np.maximum(n[..., 2:], 0.15)
    s -= s.mean((0, 1))
    s *= slope / max(np.hypot(s[..., 0], s[..., 1]).mean(), 1e-6)
    return np.concatenate([s, np.ones_like(s[..., :1])], -1) / np.sqrt((s ** 2).sum(-1, keepdims=True) + 1)


def flat(a, sigma):
    """Takes a map's slow drift out (what the eye finds repeating first): the map divided by its own blur."""
    return a / np.maximum(blur(a, sigma), 1e-4)


def scan(name, metres_of_scan, metres_of_tile):
    """A scan's maps at the tile's scale: dict of height, normal (3), lum (linear, mean 1, without drift), rough, ao; square, seamless, of the pixels the scan then has."""
    folder = os.path.join(SOURCE, name)
    px = max(64, round(SIZE * metres_of_scan / metres_of_tile))
    def load(kind, mode):
        path = os.path.join(folder, kind + ".jpg")
        if not os.path.exists(path):
            return None
        a = np.asarray(Image.open(path).convert(mode), np.float32) / 255
        if a.shape[0] == px and a.shape[1] == px:
            return a
        channels = [a] if a.ndim == 2 else [a[..., k] for k in range(a.shape[2])]
        # Blur before a reduction, with the wrap kept.
        k = a.shape[0] / px
        out = [np.asarray(Image.fromarray(np.pad(ndimage.gaussian_filter(c, 0.35 * k, mode="wrap") if k > 1.2 else c, 16, mode="wrap")).resize((px + round(32 / k), px + round(32 / k)), Image.BICUBIC)) for c in channels]
        cut = round(16 / k)
        out = [c[cut:cut + px, cut:cut + px] for c in out]
        return out[0] if a.ndim == 2 else np.stack(out, -1)
    n = load("nor", "RGB") * 2 - 1
    colour = load("diff", "RGB")
    lum = linear(colour) @ np.array([0.2126, 0.7152, 0.0722], np.float32) if colour is not None else np.ones((px, px), np.float32)
    height, rough, ao = load("disp", "L"), load("rough", "L"), load("ao", "L")
    return {"height": height, "normal": n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6), "lum": flat(lum, px / 10), "rough": rough, "ao": ao if ao is not None else np.ones((px, px), np.float32), "colour": colour}


def quilt(maps, seed, patch=352, overlap=96, tries=48):
    """A SIZE x SIZE seamless tile laid from random patches of a smaller seamless one; each patch is chosen among `tries` by how well it meets its neighbours and joined along the
    cut of the least difference. All maps move together."""
    rng = np.random.default_rng(seed)
    keys = [k for k in maps if maps[k] is not None]
    stack = np.concatenate([maps[k][..., None] if maps[k].ndim == 2 else maps[k] for k in keys], -1).astype(np.float32)
    n = stack.shape[0]
    feature = np.concatenate([maps["normal"][..., :2] / max(np.abs(maps["normal"][..., :2]).mean(), 1e-6), (maps["lum"][..., None] - 1) / max(np.abs(maps["lum"] - 1).mean(), 1e-6)], -1).astype(np.float32)
    stack = np.concatenate([stack, feature], -1)
    F = feature.shape[-1]
    step = patch - overlap
    count = SIZE // step
    assert count * step == SIZE, "patch - overlap must divide the size"
    out, filled = np.zeros((SIZE, SIZE, stack.shape[-1]), np.float32), np.zeros((SIZE, SIZE), bool)

    def cut(error):
        """For a strip (rows x overlap): True where the new patch shows, right of the cheapest path from top to bottom."""
        rows, wide = error.shape
        cost, back = error.copy(), np.zeros(error.shape, np.int32)
        for r in range(1, rows):
            left, mid, right = np.r_[1e9, cost[r - 1, :-1]], cost[r - 1], np.r_[cost[r - 1, 1:], 1e9]
            best = np.argmin(np.stack([left, mid, right]), 0)
            back[r] = best - 1
            cost[r] += np.choose(best, [left, mid, right])
        path = np.empty(rows, int)
        path[-1] = int(cost[-1].argmin())
        for r in range(rows - 1, 0, -1):
            path[r - 1] = np.clip(path[r] + back[r, path[r]], 0, wide - 1)
        return np.arange(wide)[None] >= path[:, None]

    for i in range(count):
        for j in range(count):
            ys, xs = (np.arange(patch) + i * step) % SIZE, (np.arange(patch) + j * step) % SIZE
            there = out[np.ix_(ys, xs)]
            known = filled[np.ix_(ys, xs)]
            best = None
            for _ in range(tries if known.any() else 1):
                a, b = rng.integers(0, n, 2)
                sy, sx = (np.arange(patch) + a) % n, (np.arange(patch) + b) % n
                probe = stack[np.ix_(sy[::3], sx[::3])][..., -F:]
                e = float((((probe - there[::3, ::3, -F:]) ** 2).sum(-1) * known[::3, ::3]).sum())
                if best is None or e < best[0]:
                    best = (e, sy, sx)
            new = stack[np.ix_(best[1], best[2])]
            error = ndimage.uniform_filter(((new - there)[..., -F:] ** 2).sum(-1), 3)
            mask = np.ones((patch, patch), bool)
            if j:
                mask[:, :overlap] &= cut(error[:, :overlap])
            if i:
                mask[:overlap] &= cut(error[:overlap].T).T
            if j == count - 1:
                mask[:, -overlap:] &= cut(error[:, -overlap:][:, ::-1])[:, ::-1]
            if i == count - 1:
                mask[-overlap:] &= cut(error[-overlap:][::-1].T).T[::-1]
            soft = np.clip(ndimage.gaussian_filter((mask | ~known).astype(np.float32), 1.0) * 1.0, 0, 1)[..., None]
            soft = np.where(known[..., None], soft, 1.0)
            out[np.ix_(ys, xs)] = there * (1 - soft) + new * soft
            filled[np.ix_(ys, xs)] = True
    made, at = {}, 0
    for k in keys:
        wide = 1 if maps[k].ndim == 2 else maps[k].shape[-1]
        made[k] = out[..., at] if wide == 1 else out[..., at:at + wide]
        at += wide
    made["normal"] /= np.maximum(np.linalg.norm(made["normal"], axis=-1, keepdims=True), 1e-6)
    return made


def cavity(height, sigma, amount):
    """Occlusion out of a height map: how far a texel lies under its surroundings."""
    h = height - blur(height, sigma)
    return np.clip(1 - amount * np.clip(-h / max(h.std(), 1e-6), 0, 3) / 3, 0, 1)


def save(name, base, ao, rough, metal, normal, colour=False):
    os.makedirs(OUT, exist_ok=True)
    if base is None:
        base = np.ones((SIZE, SIZE), np.float32)
    if base.ndim == 2:
        base = np.repeat(base[..., None], 3, -1)
    if not colour:
        base = base * (MEAN / base.mean())
        over = base.max()
        if over > 1:   # squeeze the brightest texels instead of clipping them
            base = np.where(base > 0.93, 0.93 + 0.07 * np.tanh((base - 0.93) / 0.07), base)
    full = lambda v: np.full((SIZE, SIZE), v, np.float32) if np.ndim(v) == 0 else v
    rng = np.random.default_rng(7)
    byte = lambda a: np.clip(a * 255 + 0.5 + rng.uniform(-0.45, 0.45, a.shape), 0, 255).astype(np.uint8)
    Image.fromarray(byte(srgb(base))).save(os.path.join(OUT, f"{name}_BC.jpg"), quality=94, subsampling=0)
    Image.fromarray(byte(np.stack([full(ao), np.clip(full(rough), 0.02, 1), full(metal)], -1))).save(os.path.join(OUT, f"{name}_ORM.jpg"), quality=94, subsampling=0)
    if normal is not None:
        Image.fromarray(byte(normal * 0.5 + 0.5)).save(os.path.join(OUT, f"{name}_N.jpg"), quality=95, subsampling=0)
    r = full(rough)
    MEANS[name] = 1.0 if colour else round(float(base.mean()), 4)
    print(f"  {name}: base {base.mean((0, 1)).round(3)}, roughness {r.mean():.2f} (+-{r.std():.2f}), slope {np.hypot(normal[..., 0], normal[..., 1]).mean() if normal is not None else 0:.3f}")


def varied(rough, mean, spread):
    r = rough - rough.mean()
    return mean + r * (spread / max(r.std(), 1e-6))


# --- the rows -------------------------------------------------------------------------------------------------------------------------------------------------------
def evened(n, sigma):
    """The grain of the same strength everywhere, as a mould's is (a hide's is not): slopes divided by their strength round about."""
    s = n[..., :2] / np.maximum(n[..., 2:], 0.15)
    s = s - blur(s, sigma)
    power = np.sqrt(blur((s ** 2).sum(-1), sigma))
    s *= np.clip(power.mean() / np.maximum(power, 1e-6), 0.4, 4.0)[..., None]
    return np.concatenate([s, np.ones_like(s[..., :1])], -1) / np.sqrt((s ** 2).sum(-1, keepdims=True) + 1)


def from_scan(name, source, scan_metres, metres, rough, spread, slope, contrast=1.0, dark=0.25, laid=False, seed=1, sheen=0.0, cavity_px=5, even=0):
    """A tintable tile out of a scan. contrast: how much of the scan's light and dark stays; dark: the valleys' occlusion; even: the grain equally strong everywhere, nothing in it longer
    than the scan's width divided by `even`."""
    m = scan(source, scan_metres, metres)
    if even:
        m["normal"] = evened(m["normal"], m["lum"].shape[0] / even)
        m["height"] = None
        m["lum"] = 1 + (m["lum"] - 1) * 0.5
    if laid:
        m = quilt(m, seed)
    elif m["lum"].shape[0] != SIZE:
        raise SystemExit(f"{name}: a scan of {m['lum'].shape[0]} px must be laid (laid=True) or fill the tile")
    lum = np.clip(m["lum"], 0.2, 3.0) ** contrast
    ao = np.minimum(cavity(m["height"], cavity_px, dark), 1 - dark * (1 - m["ao"])) if m.get("height") is not None else m["ao"]
    save(name, lum, ao, varied(m["rough"], rough, spread) + 0.10 * (1 - ao), 0.0, slope_to(m["normal"], slope))
    return {"metres": metres, "fuzz": sheen}


def lining_vinyl():
    """A headliner's perforated vinyl: holes of 1.1 mm every 5 mm in staggered rows, in a fine grained skin."""
    metres, pitch = 0.30, 0.005
    px = metres / SIZE
    y, x = np.meshgrid((np.arange(SIZE) + 0.5) * px, (np.arange(SIZE) + 0.5) * px, indexing="ij")
    rows = round(metres / (pitch * 0.5) / 2) * 2
    dy = metres / rows
    row = np.floor(y / dy)
    cx = ((x - (row % 2) * pitch / 2) % pitch) - pitch / 2
    d = np.hypot(cx, y - (row + 0.5) * dy)
    hole = np.clip((0.00055 - d) / 0.00012 + 0.5, 0, 1)
    dent = np.exp(-(np.maximum(d - 0.00055, 0) / 0.0004) ** 2)
    skin = noise(SIZE, 150, 420, 3) * 9e-6 + noise(SIZE, 20, 90, 4) * 6e-6
    height = skin - 2.2e-4 * hole - 5e-5 * dent
    save("lining_vinyl", 1 - 0.86 * hole - 0.05 * dent * (1 - hole) + 0.015 * noise(SIZE, 4, 60, 5), 1 - 0.75 * hole, 0.66 + 0.2 * hole, 0.0, normals(height, px))
    return {"metres": metres}


def gloss_black():
    """Piano black and clear plastics: smooth, a little dust, hair scratches that only the light shows."""
    rng = np.random.default_rng(5)
    dust = np.zeros((SIZE, SIZE), np.float32)
    for r, count in ((1, 900), (2, 160)):
        spot = np.zeros_like(dust)
        spot[rng.integers(0, SIZE, count), rng.integers(0, SIZE, count)] = rng.uniform(0.3, 1.0, count)
        dust += np.clip(blur(spot, r * 0.7) * (r * 4.0), 0, 1)
    smear = noise(SIZE, 2, 10, 6, 2.0) * 0.5 + noise(SIZE, 10, 60, 7, 3.0) * 0.3
    save("gloss_black", 1 + 0.0 * dust, 1.0, np.clip(0.11 + 0.025 * smear + 0.35 * dust, 0.05, 0.7), 0.0, slope_to(normals(noise(SIZE, 1, 9, 8), 1.0), 0.0035))
    return {"metres": 0.35}


def screen():
    """A display's front glass, dark: finger marks in the gloss."""
    rng = np.random.default_rng(11)
    marks = np.zeros((SIZE, SIZE), np.float32)
    y, x = np.meshgrid(np.arange(SIZE), np.arange(SIZE), indexing="ij")
    for _ in range(26):
        cy, cx, a, s = *rng.uniform(0, SIZE, 2), rng.uniform(0, np.pi), rng.uniform(26, 40)
        dy, dx = (y - cy + SIZE / 2) % SIZE - SIZE / 2, (x - cx + SIZE / 2) % SIZE - SIZE / 2
        u, v = dx * np.cos(a) + dy * np.sin(a), -dx * np.sin(a) + dy * np.cos(a)
        r = np.hypot(u / 1.4, v) / s
        marks = np.maximum(marks, rng.uniform(0.3, 1) * np.clip(1.2 - r, 0, 1) * (0.6 + 0.4 * np.sin(v / 1.6 + 3 * np.sin(u / 30))))
    save("screen", None, 1.0, np.clip(0.10 + 0.02 * noise(SIZE, 2, 14, 12) + 0.16 * marks, 0.05, 0.6), 0.0, None)
    return {"metres": 0.30}


def metal_brushed():
    """Aluminium brushed along u."""
    long = noise(SIZE, 60, 700, 21, 90.0) * 0.7 + noise(SIZE, 12, 200, 22, 45.0) * 0.45
    save("metal_brushed", 1 + 0.045 * long, 1.0, np.clip(0.34 + 0.045 * long, 0.18, 0.6), 1.0, slope_to(normals(long, 1.0), 0.055))
    return {"metres": 0.25}


def metal_satin():
    """Cast, blasted or satin painted metal: fine even grain."""
    g = noise(SIZE, 180, 700, 31)
    save("metal_satin", 1 + 0.015 * g + 0.005 * noise(SIZE, 2, 9, 32), 1.0, np.clip(0.40 + 0.02 * g + 0.006 * noise(SIZE, 2, 9, 33), 0.2, 0.7), 1.0, slope_to(normals(g, 1.0), 0.04))
    return {"metres": 0.20}


def metal_flake():
    """A metallic paint: flakes a quarter of a millimetre wide, no two alike in how they lie, and their clusters a millimetre or two wide, which are what an eye half a metre and more away still finds."""
    fine, clusters = noise(SIZE, 200, 640, 51), noise(SIZE, 55, 150, 52)
    lies = normals(fine + 2.2 * clusters, 1.0)
    save("metal_flake", 1 + 0.10 * fine + 0.065 * clusters, 1.0, np.clip(0.40 + 0.03 * fine, 0.2, 0.7), 1.0, slope_to(lies, 0.065))
    return {"metres": 0.16}


def chrome():
    """Plated metal with the haze and the hair scratches of years of wiping."""
    hair = np.clip(noise(SIZE, 200, 900, 41, 30.0) - 2.6, 0, 1) + np.clip(noise(SIZE, 200, 900, 42, 30.0).T - 2.8, 0, 1)
    save("chrome", 1 - 0.01 * hair, 1.0, np.clip(0.085 + 0.012 * noise(SIZE, 2, 18, 43) + 0.10 * hair, 0.05, 0.5), 1.0, slope_to(normals(noise(SIZE, 1, 10, 44), 1.0), 0.004))
    return {"metres": 0.25}


def carbon():
    """Carbon fibre in its clear resin: a 2 x 2 twill of 2 mm tows; warp and weft turn the light another way."""
    metres, tow = 0.128, 0.002
    n = round(metres / tow)
    px = metres / SIZE
    y, x = np.meshgrid((np.arange(SIZE) + 0.5) * px / tow, (np.arange(SIZE) + 0.5) * px / tow, indexing="ij")
    i, j = np.floor(y).astype(int), np.floor(x).astype(int)
    warp = ((i + j) % 4) < 2                       # warp on top: runs along v
    across = np.where(warp, x - j, y - i) - 0.5    # -0.5..0.5 across the tow
    # Where along its float of two cells the tow stands: 0 at its ends, 1 in the middle.
    run = np.where(warp, ((y + j) % 4), ((x + i) % 4 - 2) % 4)
    arch = np.sin(np.pi * np.clip(run / 2, 0, 1))
    strand = np.where(warp, noise(SIZE, 200, 900, 51, 30.0).T, noise(SIZE, 200, 900, 52, 30.0))
    height = (np.cos(np.pi * across) * 0.6 + arch * 0.6) * 3e-5
    nm = normals(blur(height, 1.2), px)
    tilt = np.where(warp, 1.0, 0.45)
    lum = np.clip(0.030 + 0.050 * tilt * (0.45 + 0.55 * arch) * (1 + 0.22 * strand) * (0.55 + 0.45 * np.cos(np.pi * across)), 0.012, 0.2)
    base = lum[..., None] * np.array([0.98, 1.0, 1.03], np.float32)
    save("carbon", base, 1.0, 0.13 + 0.015 * noise(SIZE, 2, 12, 53), 0.0, slope_to(nm, 0.02), colour=True)
    assert n % 4 == 0
    return {"metres": metres}


def walnut():
    """Walnut veneer under lacquer: the scan's figure at a dashboard strip's scale, deepened and warmed as lacquer does."""
    metres = 0.50
    c = linear(np.asarray(Image.open(os.path.join(SOURCE, "smoked_walnut_veneer", "diff.jpg")).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS), np.float32) / 255)
    lum = c @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    t = np.clip((lum / lum.mean()) ** 2.0, 0.05, 2.2)[..., None]
    base = t * np.array([0.150, 0.062, 0.024], np.float32) * (0.92 + 0.08 * t) + np.array([0.006, 0.002, 0.0], np.float32)
    save("walnut", np.clip(base, 0.004, 0.5), 1.0, 0.16 + 0.02 * noise(SIZE, 2, 14, 61), 0.0, slope_to(normals(noise(SIZE, 1, 10, 62), 1.0) + 0.0, 0.006), colour=True)
    return {"metres": metres}


def thread():
    """Sewing thread: two plies twisted, seen along u."""
    metres = 0.012
    y, x = np.meshgrid(np.arange(SIZE) / SIZE, np.arange(SIZE) / SIZE, indexing="ij")
    ply = np.abs(np.sin(np.pi * (x * 12 + y * 6)))
    fibre = noise(SIZE, 60, 300, 71, 4.0)
    height = ply * 0.7 + 0.05 * fibre
    save("thread", 0.62 + 0.38 * ply + 0.03 * fibre, 0.55 + 0.45 * ply, 0.62, 0.0, slope_to(normals(blur(height, 3), 1.0), 0.30))
    return {"metres": metres, "fuzz": 0.25}


ROWS = {
    # Moulded plastics and skins.
    "plastic_fine": lambda: from_scan("plastic_fine", "Plastic004", 0.22, 0.22, 0.57, 0.030, 0.105, contrast=0.30, dark=0.20),
    "plastic_coarse": lambda: from_scan("plastic_coarse", "Leather031", 0.170, 0.30, 0.56, 0.035, 0.125, contrast=0.30, dark=0.30, laid=True, seed=2, even=26),
    "softskin": lambda: from_scan("softskin", "leather_white", 0.22, 0.22, 0.63, 0.025, 0.085, contrast=0.35, dark=0.20),
    "vinyl": lambda: from_scan("vinyl", "Leather030", 0.200, 0.32, 0.50, 0.035, 0.110, contrast=0.22, dark=0.25, laid=True, seed=3, even=26),
    # Leathers.
    "leather_fine": lambda: from_scan("leather_fine", "Leather037", 0.105, 0.30, 0.52, 0.035, 0.105, contrast=1.0, dark=0.35, laid=True, seed=4),
    "leather_wheel": lambda: from_scan("leather_wheel", "Leather037", 0.140, 0.36, 0.46, 0.050, 0.170, contrast=1.3, dark=0.45, laid=True, seed=15),
    "leather_seat": lambda: from_scan("leather_seat", "leather_red_02", 0.34, 0.34, 0.51, 0.040, 0.115, contrast=1.0, dark=0.35, cavity_px=9),
    # Cloths. fuzz: the nap's sheen edge on.
    "alcantara": lambda: from_scan("alcantara", "scuba_suede", 0.2852, 0.2852, 0.92, 0.030, 0.110, contrast=0.9, dark=0.30, sheen=0.55),
    "velour": lambda: from_scan("velour", "velour_velvet", 0.2842, 0.2842, 0.90, 0.030, 0.090, contrast=1.0, dark=0.30, sheen=0.75, even=90),
    "cloth_a": lambda: from_scan("cloth_a", "Fabric061", 0.17, 0.17, 0.90, 0.030, 0.200, contrast=0.75, dark=0.45, sheen=0.20),
    "cloth_b": lambda: from_scan("cloth_b", "poly_wool_herringbone", 0.2701, 0.2701, 0.92, 0.030, 0.200, contrast=0.9, dark=0.45, sheen=0.25),
    "carpet": lambda: from_scan("carpet", "Carpet012", 0.24, 0.24, 0.96, 0.020, 0.380, contrast=0.8, dark=0.55, sheen=0.45),
    "lining_cloth": lambda: from_scan("lining_cloth", "cotton_jersey", 0.2636, 0.2636, 0.94, 0.020, 0.110, contrast=0.9, dark=0.30, sheen=0.25),
    "rubber": lambda: from_scan("rubber", "Rubber004", 0.26, 0.26, 0.72, 0.030, 0.120, contrast=0.30, dark=0.25),
    "lining_vinyl": lining_vinyl, "gloss_black": gloss_black, "screen": screen, "metal_brushed": metal_brushed, "metal_satin": metal_satin, "metal_flake": metal_flake, "chrome": chrome, "carbon": carbon, "walnut": walnut, "thread": thread,
}


def write_rows(rows):
    """Puts rows into surfaces.json under a lock (several makers write it)."""
    path, lock = os.path.join(CABIN, "surfaces.json"), os.path.join(CABIN, "surfaces.lock")
    for _ in range(600):
        try:
            os.mkdir(lock)
            break
        except FileExistsError:
            if time.time() - os.path.getmtime(lock) > 30:
                os.rmdir(lock)
            time.sleep(0.1)
    try:
        table = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        table.update(rows)
        json.dump(table, open(path + ".new", "w", encoding="utf-8"), indent=1)
        os.replace(path + ".new", path)
    finally:
        os.rmdir(lock)


def main():
    names = sys.argv[1:] or list(ROWS)
    rows = {"plain": {"metres": 1.0}}
    for name in names:
        t = time.time()
        said = ROWS[name]()
        rows[name] = {"base": f"Textures/{name}_BC.jpg", "orm": f"Textures/{name}_ORM.jpg", **({"normal": f"Textures/{name}_N.jpg"} if name != "screen" else {}), "metres": said["metres"], "fuzz": said.get("fuzz", 0.0), "bump": 1.0, "mean": MEANS[name]}
        print(f"  {name} done in {time.time() - t:.0f} s")
    write_rows(rows)
    lost = [n for n in names for k in ("base", "orm") if not os.path.exists(os.path.join(CABIN, rows[n][k]))]
    print("cabin_tiles:", len(names), "tiles", "MISSING " + str(lost) if lost else "")


if __name__ == "__main__":
    main()
