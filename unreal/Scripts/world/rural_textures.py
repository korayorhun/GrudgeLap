"""The texture sets of the "rural" package: Import/World/Rural/textures/<set>_{col,nrm,orm}.jpg and the plants' palette.
Usage: python -I rural_textures.py [set ...]

Sources are CC0 scans of Poly Haven, fetched into Import/World/Rural/source (once). Every set is made neutral and bright, because the
meshes' vertex colours can only darken and tint it: silver rail, tarred pole and tan post are one timber scan. <set>_orm: red =
ambient occlusion, green = roughness, blue = metal. The palette's rows are listed in textures/plants_palette.json."""
import json
import os
import site
import sys
import time
import urllib.request

sys.path.append(site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import fft, ndimage

from rural_lib import ROOT, TEX, lin, noise, smooth, unit

SOURCE = os.path.join(ROOT, "source")
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}


def get(url):
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
                return r.read()
        except OSError:
            if attempt == 5:
                raise
            time.sleep(2 * (attempt + 1))


def scan(name, res="2k"):
    """A Poly Haven texture as arrays: linear colour, normal (x right, y up, z out), ORM and height, each 0..1 (normal -1..1)."""
    out = {}
    listing = None
    for key, short in (("Diffuse", "diff"), ("nor_gl", "nor_gl"), ("arm", "arm"), ("Displacement", "disp")):
        path = os.path.join(SOURCE, name, f"{name}_{short}_{res}.jpg")
        if not (os.path.exists(path) and os.path.getsize(path) > 0):
            listing = listing or json.loads(get(f"https://api.polyhaven.com/files/{name}"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            data = get(listing[key][res]["jpg"]["url"])
            with open(path + ".part", "wb") as f:
                f.write(data)
            os.replace(path + ".part", path)
        a = np.asarray(Image.open(path).convert("RGB" if short != "disp" else "L"), np.float32) / 255
        out[short] = a
    out["col"] = lin(out.pop("diff")).astype(np.float32)
    n = out.pop("nor_gl") * 2 - 1
    out["nrm"] = unit(n).astype(np.float32)
    out["orm"] = out.pop("arm")
    out["h"] = ndimage.zoom(out.pop("disp"), 1)
    return out


def resized(s, size):
    """The set at another size (height, width) by averaging or cubic interpolation."""
    def one(a):
        a = np.atleast_3d(a)
        chans = [np.asarray(Image.fromarray(a[..., k]).resize((size[1], size[0]), Image.LANCZOS)) for k in range(a.shape[2])]
        return np.stack(chans, -1)
    out = {k: one(v) for k, v in s.items()}
    out["h"] = out["h"][..., 0]
    out["nrm"] = unit(out["nrm"])
    return out


def crop_mix(s, size, rng, patches, half, streak=(3, 26), turns=False):
    """A larger tileable set out of one scan: overlapping patches of it, shifted and mirrored, with ragged edges along the grain, so
    that the same crack does not come back every half metre."""
    H, W = size
    sh, sw = s["h"].shape
    rag = field((2048, 2048), (2 * streak[0], 2 * streak[1]), 77, 4, 0.6)
    out = {k: np.tile(v, (H // sh + 1, W // sw + 1) + ((1,) if v.ndim == 3 else ()))[:H, :W].copy() for k, v in s.items()}
    for _ in range(patches):
        hy, hx = int(rng.uniform(*half[0])), int(rng.uniform(*half[1]))
        cy, cx = rng.integers(H), rng.integers(W)
        rows, cols = (np.arange(-hy, hy) + cy) % H, (np.arange(-hx, hx) + cx) % W
        oy, ox = rng.integers(sh), rng.integers(sw)
        fy, fx = rng.integers(2), rng.integers(2)
        a = (np.arange(-hy, hy) * (-1 if fy else 1) + oy) % sh
        b = (np.arange(-hx, hx) * (-1 if fx else 1) + ox) % sw
        y, x = np.meshgrid(np.linspace(-1, 1, 2 * hy), np.linspace(-1, 1, 2 * hx), indexing="ij")
        ragged = np.roll(rag, (int(rng.integers(2048)), int(rng.integers(2048))), (0, 1))[:2 * hy, :2 * hx]
        m = 1 - np.maximum(np.abs(y), np.abs(x)) + 0.30 * ragged
        w = np.ix_(rows, cols)
        g = np.ix_(a, b)
        m = smooth(0.10, 0.34, m + 0.35 * (s["h"][g] - out["h"][w])).astype(np.float32)
        for k in out:
            v = s[k][g]
            if k == "nrm":
                v = v * (-1 if fx else 1, -1 if fy else 1, 1)
            mm = m if v.ndim == 2 else m[..., None]
            out[k][w] = out[k][w] * (1 - mm) + v * mm
    out["nrm"] = unit(out["nrm"])
    return out


def level(col, mean, contrast=1.0, saturation=1.0, flatten=0.0, blur=200, top=0.92):
    """Colour moved to a wanted mean (linear), its contrast and saturation changed; flatten takes out that share of the large blotches."""
    c = col.astype(np.float32)
    if flatten:
        low = blurred(c, blur)
        c = c * (c.mean((0, 1)) / np.maximum(low, 1e-4)) ** flatten
    c = c / c.mean((0, 1))
    grey = c @ np.array([0.3, 0.5, 0.2], np.float32)
    c = grey[..., None] + (c - grey[..., None]) * saturation
    c = np.maximum(c, 1e-3) ** contrast
    c = c / c.mean((0, 1)) * np.asarray(mean, np.float32)
    knee = top * 0.7
    return np.where(c > knee, knee + (top - knee) * (1 - np.exp(-(c - knee) / (top - knee))), c)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def save(name, col, nrm, orm, quality=92):
    os.makedirs(TEX, exist_ok=True)
    for kind, a in (("col", srgb(col)), ("nrm", unit(nrm) * 0.5 + 0.5), ("orm", orm)):
        path = os.path.join(TEX, f"{name}_{kind}.jpg")
        Image.fromarray(np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)).save(path, quality=quality, subsampling=0 if kind == "nrm" else 2)
    c = np.asarray(col).reshape(-1, 3)
    print(f"  {name}: {col.shape[1]} x {col.shape[0]}, mean albedo {np.round(c.mean(0), 3)}, roughness {np.asarray(orm)[..., 1].mean():.2f}", flush=True)


def normal_from(h, strength):
    """A normal map of a height field (pixels, tileable)."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    return unit(np.stack([-dx, dy, np.ones_like(h)], -1))


def field(size, cells, seed, octaves=4, gain=0.55):
    """Tileable noise of a picture's size, about -1..1; cells: (down, across) features over the tile. White noise shaped in the
    frequency domain, so it repeats seamlessly and costs two transforms."""
    H, W = size
    spectrum = fft.rfft2(np.random.default_rng(seed).standard_normal((H, W)).astype(np.float32), workers=4)
    r = np.hypot(np.fft.fftfreq(H, 1 / H)[:, None] / cells[0], np.fft.rfftfreq(W, 1 / W)[None] / cells[1]) + 1e-6
    # Rings an octave wide round 1, 2, 4 ... times the wanted frequency, each weaker by the gain.
    weight = sum(gain ** k * np.exp(-((np.log2(r) - k) / 0.6) ** 2) / r for k in range(octaves))
    weight[0, 0] = 0
    out = fft.irfft2(spectrum * weight, s=(H, W), workers=4).astype(np.float32)
    return out / out.std() * 0.42


def blurred(a, sigma):
    """A wide tileable blur (transform; the time does not grow with sigma)."""
    H, W = a.shape[:2]
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (np.fft.fftfreq(H)[:, None] ** 2 + np.fft.rfftfreq(W)[None] ** 2)).astype(np.float32)
    one = lambda c: fft.irfft2(fft.rfft2(c.astype(np.float32), workers=4) * g, s=(H, W), workers=4)
    return one(a) if a.ndim == 2 else np.stack([one(a[..., k]) for k in range(a.shape[2])], -1)


# ---- the sets --------------------------------------------------------------------------------------------------------------

def wood():
    s = resized(scan("rough_wood"), (1024, 1024))
    out = crop_mix(s, (4096, 2048), np.random.default_rng(11), 44, ((420, 900), (150, 330)))
    col = level(out["col"], (0.40, 0.385, 0.355), contrast=0.92, saturation=0.8, flatten=0.35, blur=260)
    orm = out["orm"].copy()
    orm[..., 0] = np.clip(orm[..., 0] * 1.05, 0, 1)
    orm[..., 1] = np.clip(0.84 + 0.35 * (orm[..., 1] - orm[..., 1].mean()), 0.7, 0.98)
    orm[..., 2] = 0
    save("wood", col, out["nrm"], orm)


def bark():
    s = resized(scan("pine_bark"), (2048, 2048))
    col = level(s["col"], (0.30, 0.245, 0.20), contrast=1.1, saturation=0.62)
    orm = s["orm"].copy(); orm[..., 1] = np.clip(orm[..., 1], 0.8, 1); orm[..., 2] = 0
    save("bark", col, s["nrm"], orm)


def rust():
    s = resized(scan("rust_coarse_01"), (2048, 2048))
    f = field((2048, 2048), (9, 9), 5, 6, 0.65)
    col = level(s["col"], (0.30, 0.175, 0.115), contrast=1.15, saturation=0.62, flatten=0.7, blur=160)
    # Blotches of darker scale and of the bright orange of new rust.
    dark = smooth(0.15, 0.6, f)[..., None]
    fresh = smooth(0.25, 0.7, field((2048, 2048), (14, 14), 6, 5, 0.6))[..., None]
    col = col * (1 - 0.45 * dark) * (1 + fresh * np.array([0.35, 0.12, -0.15]))
    h = field((2048, 2048), (60, 60), 7, 5, 0.7)
    n = unit(s["nrm"] * (1, 1, 1) + normal_from(h, 1.1) * (1, 1, 0))
    orm = s["orm"].copy(); orm[..., 1] = np.clip(0.82 + 0.06 * f, 0.7, 0.95); orm[..., 2] = 0
    save("rust", col, n, orm)


def paint():
    """Old enamel on steel plate, neutral: chalked, streaked by rain, scratched; the green tank's scan gives the small marks."""
    s = resized(scan("green_metal_rust"), (2048, 2048))
    g = s["col"].mean(-1)
    small = g / np.maximum(blurred(g, 40), 1e-4)
    small = ndimage.gaussian_filter(small, 0.8, mode="wrap")
    streaks = field((2048, 2048), (1, 46), 21, 5, 0.6)
    blotch = field((2048, 2048), (5, 6), 22, 5, 0.55)
    base = 0.80 * np.clip(small, 0.45, 1.35) ** 0.75
    base = base * (1 + 0.055 * streaks + 0.05 * blotch)
    col = base[..., None] * np.array([1.0, 0.985, 0.96])
    # The marks that show metal are brownish.
    marks = smooth(0.86, 0.6, small)[..., None]
    col = col * (1 - marks * np.array([0.15, 0.32, 0.45]))
    h = field((2048, 2048), (90, 90), 23, 4, 0.6) * 0.25 + field((2048, 2048), (12, 12), 24, 3) * 1.6
    n = unit(s["nrm"] * (0.38, 0.38, 1) + normal_from(h, 0.09) * (1, 1, 0))
    rough = 0.56 + 0.07 * blotch + 0.05 * streaks + 0.18 * marks[..., 0]
    save("paint", np.clip(col, 0, 0.95), n, np.stack([np.ones_like(rough), np.clip(rough, 0.35, 0.85), 0 * rough], -1))


def steel():
    """Bright worn steel: the running band of a rail, wheel treads. Fine scratches along v, brown film in blotches; metal."""
    fine = field((1024, 1024), (2, 220), 31, 4, 0.7)
    film = smooth(0.1, 0.8, field((1024, 1024), (4, 9), 32, 5, 0.6))
    c = 0.58 * (1 + 0.10 * fine)
    col = c[..., None] * (1 - film[..., None] * np.array([0.25, 0.36, 0.46]))
    rough = np.clip(0.30 + 0.07 * fine + 0.22 * film, 0.16, 0.8)
    save("steel", col, normal_from(fine, 0.5), np.stack([np.ones_like(rough), rough, np.clip(1 - 0.35 * film, 0, 1)], -1))


def stone():
    s = resized(scan("rock_surface"), (1024, 1024))
    grain = field((1024, 1024), (130, 130), 41, 3, 0.7)
    col = level(s["col"], (0.46, 0.45, 0.43), contrast=1.25, saturation=0.5, flatten=0.5, blur=90) * (1 + 0.16 * grain[..., None])
    orm = s["orm"].copy(); orm[..., 1] = np.clip(orm[..., 1], 0.78, 0.98); orm[..., 2] = 0
    save("stone", np.clip(col, 0, 0.95), unit(s["nrm"] * (1.3, 1.3, 1)), orm)


def soil():
    s = scan("dry_mud_field_001")
    s = resized(s, (2048, 2048))
    col = level(s["col"], (0.34, 0.275, 0.205), contrast=1.25, saturation=0.9, flatten=0.6, blur=180)
    orm = s["orm"].copy(); orm[..., 1] = np.clip(orm[..., 1], 0.86, 1); orm[..., 2] = 0
    save("soil", col, s["nrm"], orm)


def reflector():
    """Prismatic sheeting: a honeycomb of small cells with seams; white, for the engine to tint amber."""
    n = 512
    y, x = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    u, v = x / n * 16, y / n * 16
    a = np.abs(((u + v) % 1) - 0.5)
    b = np.abs(((u - v) % 1) - 0.5)
    seam = smooth(0.42, 0.49, np.maximum(a, b))
    c = 0.86 * (1 - 0.30 * seam)
    h = np.minimum(a, b)
    rough = 0.16 + 0.35 * seam
    save("reflector", np.repeat(c[..., None], 3, -1), normal_from(h, 3.0), np.stack([np.ones_like(rough), rough, 0 * rough], -1))


# Letters of the road-sign kind, drawn from strokes (no font file is used): lines and arcs on a grid 0..1 across and 0..1 up.
def strokes(ch):
    arc = lambda cx, cy, rx, ry, a0, a1, n=14: [(cx + rx * np.cos(np.radians(a)), cy + ry * np.sin(np.radians(a))) for a in np.linspace(a0, a1, n)]
    glyphs = {
        "A": [[(0, 0), (0.5, 1), (1, 0)], [(0.17, 0.32), (0.83, 0.32)]],
        "B": [[(0, 0), (0, 1), (0.55, 1)] + arc(0.6, 0.76, 0.34, 0.24, 90, -90) + [(0, 0.52)], [(0.55, 0.52)] + arc(0.62, 0.26, 0.38, 0.26, 90, -90) + [(0, 0)]],
        "C": [arc(0.5, 0.68, 0.5, 0.32, 20, 180) + arc(0.5, 0.32, 0.5, 0.32, 180, 340)],
        "D": [[(0, 0), (0, 1), (0.45, 1)] + arc(0.5, 0.6, 0.5, 0.4, 90, 0) + arc(0.5, 0.4, 0.5, 0.4, 0, -90) + [(0, 0)]],
        "E": [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, 0.52), (0.8, 0.52)]],
        "F": [[(0, 0), (0, 1), (1, 1)], [(0, 0.52), (0.8, 0.52)]],
        "G": [arc(0.5, 0.68, 0.5, 0.32, 20, 180) + arc(0.5, 0.32, 0.5, 0.32, 180, 360) + [(1, 0.48), (0.58, 0.48)]],
        "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.52), (1, 0.52)]],
        "I": [[(0.5, 0), (0.5, 1)]],
        "J": [arc(0.45, 0.3, 0.45, 0.3, 200, 360) + [(0.9, 1)]],
        "K": [[(0, 0), (0, 1)], [(1, 1), (0, 0.40)], [(0.34, 0.62), (1, 0)]],
        "L": [[(0, 1), (0, 0), (1, 0)]],
        "M": [[(0, 0), (0, 1), (0.5, 0.25), (1, 1), (1, 0)]],
        "N": [[(0, 0), (0, 1), (1, 0), (1, 1)]],
        "O": [arc(0.5, 0.68, 0.5, 0.32, 0, 180) + arc(0.5, 0.32, 0.5, 0.32, 180, 360) + [(1, 0.68)]],
        "P": [[(0, 0), (0, 1), (0.55, 1)] + arc(0.62, 0.73, 0.38, 0.27, 90, -90) + [(0, 0.46)]],
        "Q": [arc(0.5, 0.68, 0.5, 0.32, 0, 180) + arc(0.5, 0.32, 0.5, 0.32, 180, 360) + [(1, 0.68)], [(0.6, 0.25), (1, -0.05)]],
        "R": [[(0, 0), (0, 1), (0.55, 1)] + arc(0.62, 0.74, 0.38, 0.26, 90, -90) + [(0, 0.48)], [(0.5, 0.48), (1, 0)]],
        "S": [arc(0.5, 0.74, 0.46, 0.26, 25, 180) + arc(0.5, 0.74, 0.46, 0.24, 180, 270)[1:] + arc(0.5, 0.26, 0.5, 0.24, 90, 0)[1:] + arc(0.5, 0.26, 0.5, 0.26, 0, -160)[1:]],
        "T": [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]],
        "U": [[(0, 1), (0, 0.32)] + arc(0.5, 0.32, 0.5, 0.32, 180, 360) + [(1, 1)]],
        "V": [[(0, 1), (0.5, 0), (1, 1)]],
        "W": [[(0, 1), (0.25, 0), (0.5, 0.8), (0.75, 0), (1, 1)]],
        "X": [[(0, 0), (1, 1)], [(0, 1), (1, 0)]],
        "Y": [[(0, 1), (0.5, 0.45), (1, 1)], [(0.5, 0.45), (0.5, 0)]],
        "Z": [[(0, 1), (1, 1), (0, 0), (1, 0)]],
        "0": [arc(0.5, 0.68, 0.5, 0.32, 0, 180) + arc(0.5, 0.32, 0.5, 0.32, 180, 360) + [(1, 0.68)]],
        "1": [[(0.2, 0.78), (0.55, 1), (0.55, 0)]],
        "2": [arc(0.5, 0.70, 0.48, 0.30, 165, 0) + [(0.9, 0.52), (0, 0), (1, 0)]],
        "3": [arc(0.48, 0.75, 0.44, 0.25, 160, -90) + arc(0.48, 0.26, 0.5, 0.26, 90, -160)],
        "4": [[(0.75, 0), (0.75, 1), (0, 0.3), (1, 0.3)]],
        "5": [[(0.95, 1), (0.12, 1), (0.05, 0.54)] + arc(0.48, 0.32, 0.5, 0.32, 130, -160)],
        "6": [arc(0.5, 0.32, 0.5, 0.32, 0, 360), [(0, 0.32), (0.1, 0.66), (0.5, 1), (0.8, 0.97)]],
        "7": [[(0, 1), (1, 1), (0.35, 0)]],
        "8": [arc(0.5, 0.76, 0.42, 0.24, 0, 360), arc(0.5, 0.27, 0.5, 0.27, 0, 360)],
        "9": [arc(0.5, 0.68, 0.5, 0.32, 0, 360), [(1, 0.68), (0.9, 0.34), (0.5, 0), (0.2, 0.03)]],
        "-": [[(0.15, 0.48), (0.85, 0.48)]], ".": [[(0.42, 0.02), (0.58, 0.02)]], " ": [], "'": [[(0.5, 1), (0.45, 0.78)]],
        "&": [[(1, 0), (0.25, 0.72)] + arc(0.45, 0.80, 0.22, 0.2, 200, -20) + [(0.12, 0.34)] + arc(0.42, 0.24, 0.40, 0.24, 160, 330)],
    }
    return glyphs.get(ch, [])


ADVANCE = {"I": 0.42, "1": 0.62, ".": 0.4, "'": 0.4, " ": 0.55, "M": 1.15, "W": 1.25, "-": 0.7}


def lettering(text, height, width=0.62, weight=0.14, gap=0.30):
    """Text as polylines: a list of (points (n, 2), stroke width) in metres from the left foot, and the text's width."""
    x, out = 0.0, []
    for ch in text:
        k = ADVANCE.get(ch, 1.0)
        for line in strokes(ch):
            p = np.array(line, float)
            if ch in ("I", ".", "'"):
                p[:, 0] = 0.5
            w = height * width * (k if k > 1 else 1)
            px = x + (p[:, 0] - (0.5 if k < 1 else 0)) * w + (0.5 * k * height * width if k < 1 else 0)
            out.append((np.stack([px, p[:, 1] * height * (1 - weight) + 0.5 * weight * height], 1), weight * height))
        x += height * width * k + gap * height * 0.62
    return out, x - gap * height * 0.62


def sign():
    """An atlas 2048 x 1024 of what has to be read: the two crossbuck boards (1.22 x 0.23 m each at 1600 px a metre), pole tags,
    a route number. The regions are listed in sign_atlas.json (u0, v0, u1, v1 from the upper left; size in metres)."""
    W, H, ss = 2048, 1024, 3
    im = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(im)
    regions = {}

    def put(name, x, y, w, h, scale, texts):
        """Black strokes in a region; texts: (string, height m, x m, y m from the lower left, width, weight)."""
        regions[name] = dict(uv=[x / W, y / H, (x + w * scale) / W, (y + h * scale) / H], size=[w, h])
        for text, height, tx, ty, wide, weight in texts:
            lines, length = lettering(text, height, wide, weight)
            tx = (w - length) / 2 if tx is None else tx
            for p, t in lines:
                q = [((x + (tx + a) * scale) * ss, (y + (h - ty - b) * scale) * ss) for a, b in p]
                r = t * scale * ss / 2
                d.line(q, fill=255, width=int(2 * r), joint="curve")
                for a, b in (q[0], q[-1]):
                    d.rectangle((a - r, b - r, a + r, b + r), fill=255) if False else d.ellipse((a - r, b - r, a + r, b + r), fill=255)
    put("crossing", 24, 24, 1.22, 0.229, 1600, [("CROSSING", 0.140, None, 0.045, 0.66, 0.17)])
    put("railroad", 24, 424, 1.22, 0.229, 1600, [("RAIL", 0.140, 0.075, 0.045, 0.66, 0.17), ("ROAD", 0.140, 0.735, 0.045, 0.66, 0.17)])
    put("tag_a", 24, 840, 0.10, 0.06, 1600, [("4173", 0.034, None, 0.013, 0.5, 0.16)])
    put("tag_b", 224, 840, 0.06, 0.10, 1600, [("28", 0.030, None, 0.055, 0.5, 0.16), ("06", 0.030, None, 0.014, 0.5, 0.16)])
    put("box_a", 424, 840, 0.24, 0.07, 1600, [("2140", 0.05, None, 0.01, 0.6, 0.18)])
    put("box_b", 824, 840, 0.24, 0.07, 1600, [("HANSEN", 0.045, None, 0.012, 0.55, 0.16)])
    put("box_c", 1224, 840, 0.24, 0.07, 1600, [("RT 1  88", 0.045, None, 0.012, 0.5, 0.16)])
    put("blank", 1640, 840, 0.10, 0.06, 1600, [])
    ink = np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255
    s = resized(scan("green_metal_rust"), (1024, 1024))
    g = s["col"].mean(-1)
    small = g / np.maximum(blurred(g, 30), 1e-4)
    small = np.tile(small, (1, 2))
    blotch = field((H, W), (6, 12), 51, 5, 0.6)
    white = 0.68 * np.clip(small, 0.5, 1.25) ** 0.8 * (1 + 0.06 * blotch)
    # The black has weathered too: chalky, with pinholes.
    ink = ink * (1 - 0.55 * smooth(0.5, 0.95, field((H, W), (70, 140), 52, 4, 0.6)))
    col = white[..., None] * np.array([1, 0.985, 0.95]) * (1 - ink[..., None]) + ink[..., None] * 0.035
    rust_ = smooth(0.62, 1.05, field((H, W), (16, 32), 53, 5, 0.62))[..., None]
    col = col * (1 - rust_) + rust_ * np.array([0.17, 0.075, 0.03])
    rough = 0.45 + 0.35 * rust_[..., 0] + 0.05 * blotch
    save("sign", col, np.tile(s["nrm"], (1, 2, 1)), np.stack([np.ones_like(rough), rough, 0 * rough], -1), 95)
    with open(os.path.join(TEX, "sign_atlas.json"), "w", encoding="utf-8") as f:
        json.dump(regions, f, indent=1)


# ---- the plants' palette -----------------------------------------------------------------------------------------------------

# Rows of the palette, base to other end of the individual variation (sRGB as measured on photographs of the plants in sun, the
# lighting taken out): each row runs over individuals, not along the blade.
PLANTS = {
    # name: colours over u = 0 .. 1
    "hay_weathered": ["#9a8e7c", "#b3a489", "#c4b494", "#cfbf9b", "#b9aa8a", "#a5977c"],      # the grey-tan skin of a bale
    "hay_gold": ["#b39d68", "#c8b078", "#d6bf84", "#dfc98c", "#cdb276", "#b99e62"],           # last week's hay
    "hay_green": ["#969060", "#a7a068", "#b5ab72", "#bfb37c", "#a39b66", "#8b8656"],          # raked this morning, still green
    "stubble": ["#9f9159", "#b2a268", "#8f9a58", "#a5a562", "#bba971", "#94874f"],
    "barley": ["#3a492a", "#42532f", "#4b5c34", "#55653b", "#465731", "#3d4d29"],
    "barley_tip": ["#556237", "#606c3e", "#6c7644", "#7b7b4d", "#656f3f", "#59653a"],
    "tumbleweed": ["#9a8262", "#ab9370", "#baa17e", "#c7af8a", "#a58a68", "#8d7556"],
    "grass_dry": ["#a59669", "#b7a878", "#c4b688", "#b09f6e", "#9b8b5e", "#cbbd92"],
    "grass_green": ["#5b7336", "#69823f", "#778f48", "#879a52", "#617a39", "#93a15a"],
    "weed": ["#4c6433", "#587039", "#677d42", "#75884a", "#53693a", "#808c50"],
    "straw_dark": ["#74664c", "#857656", "#91815e", "#7c6c4c", "#6a5c3f", "#998a68"],         # damp, mouldy straw low on a bale
}


def plants():
    os.makedirs(TEX, exist_ok=True)
    h = 4 * len(PLANTS)
    H = 64
    im = np.zeros((H, 64, 3), np.float32)
    rows = {}
    for k, (name, colours) in enumerate(PLANTS.items()):
        c = np.array([[int(x[i:i + 2], 16) / 255 for i in (1, 3, 5)] for x in colours])
        u = (np.arange(64) + 0.5) / 64 * (len(c) - 1)
        i = np.minimum(u.astype(int), len(c) - 2)
        line = c[i] + (c[i + 1] - c[i]) * (u - i)[:, None]
        im[4 * k:4 * k + 4] = line
        rows[name] = dict(row=k, v=(4 * k + 2) / H)
    im[h:] = im[h - 1]
    path = os.path.join(TEX, "plants_palette.png")
    Image.fromarray((im * 255 + 0.5).astype(np.uint8)).save(path)
    with open(os.path.join(TEX, "plants_palette.json"), "w", encoding="utf-8") as f:
        json.dump(dict(size=[64, H], row_pixels=4, rows=rows), f, indent=1)
    print(f"  plants: {len(PLANTS)} rows")


SETS = dict(wood=wood, bark=bark, rust=rust, paint=paint, steel=steel, stone=stone, soil=soil, reflector=reflector, sign=sign, plants=plants)

if __name__ == "__main__":
    for name in sys.argv[1:] or SETS:
        SETS[name]()
