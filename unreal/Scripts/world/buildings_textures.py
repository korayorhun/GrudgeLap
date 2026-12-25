"""Composes the textures of the buildings from the CC0 scans of buildings_fetch.py.
Usage: python buildings_textures.py [name ...]      writes Import/World/Buildings/textures/<name>_{color,normal,orm}.jpg and sheets.json
(numpy, scipy, Pillow). orm: R ambient occlusion, G roughness, B metalness, as glTF wants; normals are OpenGL (green up).

The boards are strip sheets: one strip is one whole board, 4 m long, its foot at the bottom of the picture (more worn and dirty there), the nails at fixed heights
(NAIL_ROWS) where the wall's girts run. The strips go from whole paint (left) to bare wood (right), so the modelling chooses a board's wear by choosing its strip.
Everything is worked in linear light and only written as sRGB."""
import json, os, sys, time
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, gaussian_filter1d, label, map_coordinates, zoom
from scipy.signal import lfilter

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Buildings"))
SCANS, OUT = os.path.join(ROOT, "scans"), os.path.join(ROOT, "textures")
PPM = 1024                                       # pixels per metre of the board sheets
NAIL_ROWS = (0.14, 1.05, 2.0, 2.95, 3.86)        # metres above the foot of a board


def lin(c): c = np.asarray(c, np.float32); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)
def srgb(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
def smooth(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def lum(c): return c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722
def unit(n): return (n - n.mean()) / (n.std() + 1e-6)
def ranked(n):
    """The field's values replaced by their rank, 0..1: a threshold t then covers exactly the share t."""
    f = n.ravel(); s = np.sort(f[:: max(1, f.size // 60000)]); return np.interp(f, s, np.linspace(0, 1, len(s))).reshape(n.shape).astype(np.float32)


def path_of(name, kind):
    for base in (os.path.join(SCANS, name), os.path.join(ROOT, "..", "..", "PolyHaven", "textures", name)):
        for f in (os.listdir(base) if os.path.isdir(base) else []):
            if f.startswith(f"{name}_{kind}"): return os.path.join(base, f)
    raise FileNotFoundError(f"{name} {kind}")


def scan(name, size, rot=0):
    """A scan at `size` pixels: linear colour, slopes (x right, y up), roughness, occlusion. rot: quarter turns counter-clockwise."""
    def load(kind, mode): return np.asarray(Image.open(path_of(name, kind)).convert(mode).resize((size, size), Image.LANCZOS), np.float32) / 255
    col = lin(load("diff", "RGB")); n = load("nor_gl", "RGB") * 2 - 1
    n[..., :2] -= n[..., :2].mean((0, 1))   # without the scan's own tilt (ground_maps.py)
    nz = np.clip(n[..., 2], 0.2, 1); sx, sy = n[..., 0] / nz, n[..., 1] / nz
    try: rough = load("rough", "L")
    except FileNotFoundError: rough = np.full((size, size), 0.8, np.float32)
    try: ao = load("ao", "L")
    except FileNotFoundError: ao = np.ones((size, size), np.float32)
    if rot % 4:
        col, rough, ao, sx, sy = (np.rot90(a, rot).copy() for a in (col, rough, ao, sx, sy))
        for _ in range(rot % 4): sx, sy = -sy, sx
    return dict(col=col, sx=sx, sy=sy, rough=rough, ao=ao)


def fit(a, w, h):
    """Resizes a (H, W[, C]) float array with a proper filter."""
    if a.ndim == 2: return np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w, h), Image.LANCZOS), np.float32)
    return np.stack([fit(a[..., k], w, h) for k in range(a.shape[2])], -1)


class Planks:
    """The single planks cut out of the plank scans, all with the grain upright, at PPM along the grain."""
    SOURCES = {   # name: (metres, rot, plank borders 0..1 across the grain)
        "wood_planks_grey": (1.5, 0, (0.0, 0.2, 0.401, 0.6, 0.8, 1.0)),
        "old_planks_02": (2.0, 0, (0.021, 0.163, 0.303, 0.456, 0.597, 0.729, 0.879)),
        "weathered_planks": (2.0, 0, (0.06, 0.167, 0.279, 0.393, 0.503, 0.615, 0.729, 0.841, 0.95)),
        "weathered_brown_planks": (1.8, 1, (0.039, 0.115, 0.192, 0.27, 0.347, 0.424, 0.501, 0.576, 0.653, 0.73, 0.808, 0.885, 0.963)),
        "beam_wall_01": (1.0, 1, (0.171, 0.333, 0.472, 0.64, 0.822, 0.991)),
        "rough_wood": (0.5, 0, (0.02, 0.5, 0.98)),
    }

    def __init__(self): self.kept = {}

    def get(self, name, w):
        if (name, w) not in self.kept:
            metres, rot, edges = self.SOURCES[name]; size = 4096 if name not in ("beam_wall_01", "rough_wood") else 2048; s = scan(name, size, rot)
            if rot == 1: edges = tuple(edges)            # borders were measured down the picture; a quarter turn left puts them left to right
            out = []; h = int(round(metres * PPM))
            for a, b in zip(edges[:-1], edges[1:]):
                m = (b - a) * 0.055; x0, x1 = int((a + m) * size), int((b - m) * size); k = {q: fit(v[:, x0:x1], w, h) for q, v in s.items()}
                f = w / ((b - a) * metres * PPM); k["sx"] = k["sx"] / max(f, 0.5); out.append(k)
            self.kept[(name, w)] = out
        return self.kept[(name, w)]


PLANKS = Planks()


def streaks(rng, h, w, along, across):
    """Noise drawn out along the grain (sigmas in pixels); the slow ones are made small and enlarged."""
    fy, fx = max(1, int(along / 5)), max(1, int(across / 4)) if w > 8 else 1; hh, ww = max(h // fy, 8), max(w // fx, 1)
    n = gaussian_filter(rng.standard_normal((hh, ww)).astype(np.float32), (along / fy, across / fx), mode=("wrap", "nearest"))
    if (hh, ww) != (h, w): n = np.asarray(Image.fromarray(n, "F").resize((w, h), Image.BICUBIC), np.float32)
    return unit(n)


def bare(rng, source, w, h, target, contrast=1.0, chroma=0.55):
    """A strip of bare wood h high: pieces of two planks of one scan faded into one another so that the scan's repeat does not show, brought to a mean colour."""
    ps = PLANKS.get(source, w); i, k = rng.choice(len(ps), 2, replace=len(ps) < 2); parts = []
    for p in (ps[i], ps[k]):
        n = p["ao"].shape[0]; roll = int(rng.integers(n)); reps = h // n + 2; flip = rng.random() < 0.5
        q = {a: np.tile(np.roll(v, roll, 0), (reps, 1) + (1,) * (v.ndim - 2))[:h] for a, v in p.items()}
        if flip: q = {a: v[:, ::-1] * (-1 if a == "sx" else 1) for a, v in q.items()}
        parts.append(q)
    m = smooth(0.42, 0.58, ranked(streaks(rng, h, 1, 220, 0.1) * np.ones((h, w), np.float32) + 0.25 * streaks(rng, h, w, 60, 14)))[..., None]
    s = {a: parts[0][a] * (1 - (m if parts[0][a].ndim == 3 else m[..., 0])) + parts[1][a] * (m if parts[0][a].ndim == 3 else m[..., 0]) for a in parts[0]}
    c = s["col"]; low = gaussian_filter(lum(c), (260, 40)); L = lum(c) / (0.65 * low + 0.35 * low.mean()) ; hue = c / (lum(c)[..., None] + 1e-4); hue = hue / hue.mean((0, 1)); t = np.asarray(target, np.float32)
    L = np.where(L > 1.25, 1.25 + (L - 1.25) * 0.35, L)                 # the scans' white scratches and specks held down
    s["col"] = t * (np.clip(L, 0.05, 2.2) ** contrast)[..., None] * (1 + (hue - 1) * chroma); s["col"] *= t.mean() / s["col"].mean() * 1.0
    return s


def nails(rng, h, w, rows, across=(0.17, 0.83), length=(0.10, 0.5)):
    """Masks for the nail heads, the rust and tannin that runs down from them, and the heads' slopes."""
    head = np.zeros((h, w), np.float32); run = np.zeros((h, w), np.float32); yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for r in rows:
        for u in across:
            if rng.random() < 0.06: continue                      # a nail that has gone
            x, y = (u + rng.normal(0, 0.03)) * w, h - (r + rng.normal(0, 0.012)) * PPM; rad = rng.uniform(3.6, 4.8)
            y0, y1 = int(max(y - 9, 0)), int(min(y + 9, h));
            if y1 > y0: d = np.hypot(xx[y0:y1] - x, yy[y0:y1] - y); head[y0:y1] = np.maximum(head[y0:y1], np.clip(rad + 0.5 - d, 0, 1))
            ln = rng.uniform(*length) * PPM; a = rng.uniform(0.35, 1.0) ** 0.8; y1 = int(min(y + ln * 2.2, h)); y0 = int(max(y - 5, 0))
            if y1 <= y0: continue
            t = np.clip((yy[y0:y1] - y) / ln, 0, 3); wob = x + 2.2 * np.sin(t * rng.uniform(3, 8) + rng.uniform(0, 6)); wid = rad * (0.9 + 0.7 * t)
            run[y0:y1] = np.maximum(run[y0:y1], a * np.exp(-((xx[y0:y1] - wob) / wid) ** 2) * np.exp(-t * 1.7) * smooth(-0.02, 0.01, t))
    run *= np.clip(0.75 + 0.35 * streaks(rng, h, w, 18, 1.0), 0, 1.4); return head, np.clip(run, 0, 1)


def cracks(rng, h, w, n):
    """Drying cracks along the grain, a few from the foot of the board: 1 to 2.5 pixels wide, wandering."""
    m = np.zeros((h, w), np.float32); xs = np.arange(w, dtype=np.float32)[None]
    for k in range(n):
        ln = int(rng.uniform(0.08, 0.9) * PPM); y1 = h if k % 4 == 0 else int(rng.uniform(ln * 0.3, h)); y0 = max(y1 - ln, 0); m_ = y1 - y0
        if m_ < 20: continue
        x = rng.uniform(0.08, 0.92) * w + rng.normal(0, 0.010) * np.arange(m_) + np.cumsum(gaussian_filter1d(rng.standard_normal(m_ + 40), 9)[20:-20]) * 0.16
        t = np.linspace(0, 1, m_); wid = rng.uniform(0.5, 1.5) * np.clip(np.sin(np.pi * np.clip(t * 0.94 + (0.06 if k % 4 else 0.5 * (1 - t)), 0, 1)) + 0.25 * gaussian_filter1d(rng.standard_normal(m_), 30) * 5, 0.05, 1.3)
        band = np.exp(-((xs - x[:, None].astype(np.float32)) / (wid[:, None].astype(np.float32) + 0.25)) ** 2) * np.clip(wid / 0.6, 0, 1)[:, None]; m[y0:y1] = np.maximum(m[y0:y1], band * rng.uniform(0.6, 1))
    return m


def slopes_of(height): gy, gx = np.gradient(height); return -gx, gy        # x right, y up (rows run down)


def painted(rng, wood, wear, paint, h, w, peel=0.5, primer=0.0, chalk=0.12, rows=NAIL_ROWS, soft=0.10, edge_keep=0.55, foot=0.55, top=0.22):
    """Paint on a strip of bare wood, worn off by the share `wear` (0..1). peel: 0 worn thin along the grain, 1 flaked off in pieces with sharp edges."""
    g = unit(lum(wood["col"]) / gaussian_filter(lum(wood["col"]), (30, 12))); y = (h - np.arange(h, dtype=np.float32))[:, None] / PPM; x = np.abs(np.linspace(-1, 1, w, dtype=np.float32))[None]
    fibre = streaks(rng, h, w, 34, 0.9) * 0.6 + streaks(rng, h, w, 11, 0.7) * 0.4
    flake = streaks(rng, h, w, 26, 6.5) * 0.65 + streaks(rng, h, w, 9, 3.2) * 0.45
    field = (1 - peel) * (0.75 * fibre + 0.45 * g) + peel * (0.75 * flake + 0.42 * fibre + 0.2 * g) + 0.62 * streaks(rng, h, w, 170, 34) + 0.35 * streaks(rng, h, w, 520, 60)
    field += edge_keep * smooth(0.80, 0.99, x) + top * smooth(2.4, 4.0, y) * 2 - foot * 2.0 * np.exp(-y / 0.55)
    head, run = nails(rng, h, w, rows); field -= 1.4 * gaussian_filter(head, 5) * 6 * (rng.random() < 0.8)
    P = ranked(field); s = soft * (1.15 - peel); cover = smooth(wear - s, wear + s, P) if wear > 0 else np.ones_like(P); under = smooth(wear - s - primer, wear + s - primer, P) if primer > 0 else cover
    thick = np.clip(0.55 + 0.5 * (P - wear) / max(1 - wear, 0.05) + 0.10 * fibre * (1 - peel), 0.25, 1)
    tone = np.clip(1 + 0.10 * streaks(rng, h, w, 300, 30) + 0.05 * streaks(rng, h, w, 40, 10) + 0.05 * streaks(rng, h, w, 7, 1.0) + 0.04 * rng.standard_normal((h, w)).astype(np.float32) + 0.13 * np.clip(g, -2.5, 1.5) * (1.45 - thick), 0.4, 1.6)
    pc = np.asarray(paint, np.float32) * tone[..., None]; pc = pc + (np.array([0.56, 0.46, 0.385], np.float32) - pc) * (chalk * np.clip(0.5 + 0.45 * streaks(rng, h, w, 240, 26) + 0.25 * fibre, 0, 1.6))[..., None]
    soak = np.asarray(paint, np.float32) / max(paint); stained = wood["col"] * (1 + (soak - 1) * (0.38 * np.exp(-np.clip(wear - P, 0, 1) * 9) + 0.05)[..., None])
    a = (cover * (0.80 + 0.20 * thick))[..., None]; col = stained
    if primer > 0: u = (under * 0.85)[..., None]; col = col * (1 - u) + np.array([0.56, 0.53, 0.48], np.float32) * tone[..., None] * u
    col = col * (1 - a) + pc * a
    hgt = gaussian_filter(cover, 0.7) * (1.0 + 1.4 * peel); hx, hy = slopes_of(hgt); keep = 1 - 0.55 * cover
    rough = (wood["rough"] * 0.25 + 0.68) * (1 - cover) + (0.62 + 0.22 * (1 - thick)) * cover
    return dict(col=col, sx=wood["sx"] * keep + hx * 0.55, sy=wood["sy"] * keep + hy * 0.55, rough=rough, ao=wood["ao"] * (1 - cover) + cover * (0.5 + 0.5 * wood["ao"]), head=head, run=run, cover=cover, P=P)


def finish(rng, s, h, w, n_cracks=5, run_colour=(0.42, 0.27, 0.17), grime=0.16):
    """Cracks, nail heads and their runs, long water streaks, the dirt of the edges."""
    if "head" not in s: s["head"], s["run"] = nails(rng, h, w, NAIL_ROWS)
    c = cracks(rng, h, w, n_cracks); x = np.abs(np.linspace(-1, 1, w, dtype=np.float32))[None]; col = s["col"]
    col = col * (1 - s["run"][..., None] * (1 - np.asarray(run_colour, np.float32)) * 0.85)
    col = col * (1 - 0.80 * c[..., None]); col = col * (1 - grime * np.clip(streaks(rng, h, w, 420, 9), 0, 2.2) * 0.8)[..., None] * (1 - 0.35 * smooth(0.93, 1.0, x))[..., None]
    rust = np.array([0.075, 0.038, 0.022], np.float32); col = col * (1 - s["head"][..., None]) + rust * s["head"][..., None]
    hx, hy = slopes_of(gaussian_filter(-2.2 * c + 1.2 * s["head"], 0.6)); s["sx"] = s["sx"] + hx * 0.8; s["sy"] = s["sy"] + hy * 0.8
    s["col"] = np.clip(col, 0.004, 0.92); s["rough"] = np.clip(s["rough"], 0.35, 0.97); s["ao"] = np.clip(s["ao"] * (1 - 0.6 * c), 0, 1); return s


def put(name, strips, strength=1.0):
    col = np.concatenate([s["col"] for s in strips], 1); sx = np.concatenate([s["sx"] for s in strips], 1) * strength; sy = np.concatenate([s["sy"] for s in strips], 1) * strength
    save(name, col, sx, sy, np.concatenate([s["rough"] for s in strips], 1), np.concatenate([s["ao"] for s in strips], 1))


def save(name, col, sx, sy, rough, ao, metal=None):
    os.makedirs(OUT, exist_ok=True); inv = 1 / np.sqrt(sx * sx + sy * sy + 1); n = np.stack([sx * inv, sy * inv, inv], -1)
    rng = np.random.default_rng(1); dither = rng.random(col.shape[:2] + (1,), np.float32) - 0.5
    Image.fromarray(np.clip(srgb(col) * 255 + 0.5 + dither * 0.6, 0, 255).astype(np.uint8)).save(os.path.join(OUT, name + "_color.jpg"), quality=93, subsampling=0)
    Image.fromarray(np.clip(n * 127.5 + 128, 0, 255).astype(np.uint8)).save(os.path.join(OUT, name + "_normal.jpg"), quality=93, subsampling=0)
    m = np.zeros_like(rough) if metal is None else metal
    Image.fromarray(np.clip(np.stack([ao, rough, m], -1) * 255 + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(OUT, name + "_orm.jpg"), quality=92, subsampling=0)
    print(f"  {name}: {col.shape[1]}x{col.shape[0]}, mean albedo {col.mean((0, 1)).round(3)}, roughness {rough.mean():.2f}", flush=True)


SILVER, GREY, BROWN, DARK, FRESH = (0.325, 0.308, 0.278), (0.205, 0.180, 0.146), (0.185, 0.118, 0.066), (0.085, 0.066, 0.050), (0.30, 0.215, 0.135)
SHEETS = {}


def boards_red():
    """16 boards of 0.25 x 4 m: barn red from whole to gone, two bare, one new."""
    rng = np.random.default_rng(33); w, h = 256, 4096; strips, info = [], []
    wears = (0.06, 0.09, 0.13, 0.17, 0.22, 0.28, 0.34, 0.41, 0.49, 0.58, 0.68, 0.78, 0.88)
    reds = ((0.235, 0.034, 0.021), (0.190, 0.028, 0.020), (0.265, 0.046, 0.030), (0.215, 0.036, 0.024))
    for i, wr in enumerate(wears):
        src = ("old_planks_02", "wood_planks_grey", "old_planks_02", "weathered_planks")[i % 4]; tgt = np.array(SILVER) * rng.uniform(0.88, 1.18) if i % 3 else np.array(GREY) * rng.uniform(1.0, 1.25)
        s = painted(rng, bare(rng, src, w, h, tgt, 1.15), wr, reds[i % 4], h, w, peel=float(rng.uniform(0.25, 0.75)), primer=0.05 if i % 5 == 3 else 0.0, chalk=float(rng.uniform(0.06, 0.20)))
        strips.append(finish(rng, s, h, w, 3 + i // 2)); info.append(dict(kind="paint", wear=wr))
    for kind, src, tgt in (("silver", "wood_planks_grey", SILVER), ("brown", "old_planks_02", (0.20, 0.145, 0.095)), ("new", "old_planks_02", FRESH)):
        strips.append(finish(rng, bare(rng, src, w, h, tgt, {"silver": 0.62, "brown": 1.1, "new": 0.8}[kind]), h, w, 9 if kind != "new" else 2, grime=0.2 if kind != "new" else 0.05)); info.append(dict(kind=kind, wear=1.0))
    put("boards_red", strips, 1.0); SHEETS["boards_red"] = dict(metres=[4.0, 4.0], strips=info, nail_rows=NAIL_ROWS)


def boards_white():
    """32 boards of 0.125 x 4 m in white lead paint, for clapboards, trim, sashes and doors: from whole to gone, three bare."""
    rng = np.random.default_rng(71); w, h = 128, 4096; strips, info = [], []
    for i in range(32):
        bare_one = i >= 29; wr = 0.02 + 0.86 * (i / 28.0) ** 1.75; src = ("old_planks_02", "wood_planks_grey", "weathered_brown_planks")[i % 3]
        s = bare(rng, src, w, h, np.array(SILVER) * rng.uniform(0.75, 1.1) if i % 4 else np.array(GREY) * rng.uniform(0.9, 1.2), 1.15, 0.35)
        if not bare_one:
            white = np.array([0.655, 0.640, 0.595]) * rng.uniform(0.90, 1.06) * (1, rng.uniform(0.985, 1.0), rng.uniform(0.93, 1.0))
            s = painted(rng, s, wr, tuple(white), h, w, peel=float(rng.uniform(0.6, 1.0)), chalk=0.0, foot=0.0, top=0.0, edge_keep=0.25, soft=0.05, rows=(0.2, 0.61, 1.02, 1.43, 1.84, 2.25, 2.66, 3.07, 3.48, 3.89))
        else: s["head"], s["run"] = nails(rng, h, w, (0.2, 1.02, 1.84, 2.66, 3.48))
        s["run"] *= 0.35; strips.append(finish(rng, s, h, w, 2 + i // 5, grime=0.10)); info.append(dict(kind="paint" if not bare_one else "silver", wear=float(round(wr, 3)) if not bare_one else 1.0))
    put("boards_white", strips, 0.9); SHEETS["boards_white"] = dict(metres=[4.0, 4.0], strips=info)


def wood_grey():
    """16 boards of 0.25 x 4 m of unpainted wood: silver from the sun and rain, brown under the eaves, dark inside, and newer pieces. Roof shingles, logs, frames, sheds."""
    rng = np.random.default_rng(12); w, h = 256, 4096; strips, info = [], []
    plan = [("silver", "wood_planks_grey", SILVER, 0.68)] * 3 + [("silver", "beam_wall_01", (0.33, 0.315, 0.285), 1.2)] * 2 + [("silver", "rough_wood", (0.27, 0.25, 0.22), 1.1)] * 2 + \
           [("grey", "old_planks_02", GREY, 1.25)] * 3 + [("brown", "old_planks_02", BROWN, 1.2)] * 2 + [("brown", "weathered_planks", (0.215, 0.135, 0.07), 1.0)] + [("dark", "weathered_planks", DARK, 1.0)] * 2 + [("new", "old_planks_02", FRESH, 0.8)]
    for kind, src, tgt, con in plan:
        t = np.array(tgt) * rng.uniform(0.86, 1.14); strips.append(finish(rng, bare(rng, src, w, h, t, con, 0.45), h, w, 9 if kind in ("silver", "grey") else 4, grime=0.22)); info.append(dict(kind=kind, wear=1.0))
    put("wood_grey", strips, 1.1); SHEETS["wood_grey"] = dict(metres=[4.0, 4.0], strips=info)

def brush(size, strokes, ppm, seed, wobble=0.006, dry=0.35):
    """A mask (size rows x columns) of lettering done with a wide brush. strokes: [(points in metres from the lower left, brush width), ...]; the brush runs dry along each stroke and its hairs leave streaks."""
    rng = np.random.default_rng(seed); H, W = size; out = np.zeros((H, W), np.float32); warpx = gaussian_filter(rng.standard_normal((H // 8, W // 8)).astype(np.float32), 0.035 * ppm / 2); warpy = gaussian_filter(rng.standard_normal((H // 8, W // 8)).astype(np.float32), 0.035 * ppm / 2)
    warpx, warpy = (np.asarray(Image.fromarray(v / v.std() * wobble * ppm, "F").resize((W, H), Image.BICUBIC)) for v in (warpx, warpy)); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); xx = xx + warpx; yy = (H - yy) + warpy
    for pts, width in strokes:
        p = np.array(pts, np.float32) * ppm; seg = np.linalg.norm(np.diff(p, axis=0), axis=1); L = np.concatenate([[0], np.cumsum(seg)]); r = width * ppm / 2; best = np.full((H, W), 1e9, np.float32); along = np.zeros((H, W), np.float32); side = np.zeros((H, W), np.float32)
        for q, (a, b, l0, ln) in enumerate(zip(p[:-1], p[1:], L[:-1], seg)):
            x0, x1 = int(max(min(a[0], b[0]) - r - 40, 0)), int(min(max(a[0], b[0]) + r + 40, W)); y1, y0 = int(min(H - min(a[1], b[1]) + r + 40, H)), int(max(H - max(a[1], b[1]) - r - 40, 0)); X, Y = xx[y0:y1, x0:x1], yy[y0:y1, x0:x1]; d = (b - a) / max(ln, 1e-6)
            raw = (X - a[0]) * d[0] + (Y - a[1]) * d[1]; t = np.clip(raw, 0, ln); ex, ey = X - a[0] - t * d[0], Y - a[1] - t * d[1]; dist = np.hypot(ex, ey)
            if q == 0: dist = np.where(raw < -0.04 * r, 1e9, dist)                       # a flat brush: the stroke's ends are cut square
            if q == len(seg) - 1: dist = np.where(raw > ln + 0.04 * r, 1e9, dist)
            m = dist < best[y0:y1, x0:x1]
            best[y0:y1, x0:x1] = np.where(m, dist, best[y0:y1, x0:x1]); along[y0:y1, x0:x1] = np.where(m, l0 + t, along[y0:y1, x0:x1]); side[y0:y1, x0:x1] = np.where(m, ex * d[1] - ey * d[0], side[y0:y1, x0:x1])
        hairs = gaussian_filter1d(rng.standard_normal((64, int(2 * r) + 90)).astype(np.float32), 1.0, axis=1); hairs = gaussian_filter1d(hairs, 5, axis=0); hairs /= hairs.std(); li = np.clip(along / max(L[-1], 1) * 62, 0, 62); si = np.clip(side + r + 45, 0, hairs.shape[1] - 1)
        h = map_coordinates(hairs, [li, si], order=1); load = 1 - dry * smooth(0.35, 1.0, along / max(L[-1], 1)); edge = smooth(r + 2.5, r - 2.5, best + 1.6 * h); out = np.maximum(out, edge * np.clip(load + 0.16 * h * (1.1 - load), 0, 1))
    return out


def arc(cx, cy, rx, ry, a0, a1, n=26, wob=0.0, seed=0):
    r = np.random.default_rng(seed); t = np.radians(np.linspace(a0, a1, n)); w = gaussian_filter1d(r.standard_normal(n), 4) * wob; return [(cx + (rx + w[i]) * np.cos(v), cy + (ry + w[i]) * np.sin(v)) for i, v in enumerate(t)]


def boards_33():
    """The 16 boards that carry the barn's number, side by side in their order on the wall: 33 painted by hand over the red, worn with it."""
    rng = np.random.default_rng(1933); w, h = 256, 4096; strips = []; wears = rng.uniform(0.18, 0.62, 16); reds = ((0.235, 0.034, 0.021), (0.200, 0.029, 0.020), (0.255, 0.044, 0.029), (0.215, 0.036, 0.024))
    three = lambda x, k: [(arc(x + 0.02, 1.99, 0.43, 0.46, 160, -80, 40, 0.012, k), 0.31), (arc(x - 0.01, 1.05, 0.54, 0.56, 92, -158, 44, 0.012, k + 1), 0.33)]
    mask = brush((h, w * 16), three(1.18, 3) + three(2.78, 8), PPM, 5)
    for i in range(16):
        src = ("old_planks_02", "wood_planks_grey", "weathered_planks")[i % 3]; s = painted(rng, bare(rng, src, w, h, np.array(SILVER) * rng.uniform(0.85, 1.12), 1.1 if i % 3 != 1 else 0.75), wears[i], reds[i % 4], h, w, peel=float(rng.uniform(0.3, 0.7)), chalk=float(rng.uniform(0.06, 0.16)))
        m = mask[:, i * w:(i + 1) * w]; P2 = ranked(unit(s["P"]) * 0.8 + 0.6 * streaks(rng, h, w, 30, 1.6) + 0.45 * streaks(rng, h, w, 120, 30)); keep = smooth(0.40, 0.56, P2) * m; c2 = np.array([0.62, 0.60, 0.545], np.float32) * np.clip(1 + 0.07 * streaks(rng, h, w, 50, 1.4) + 0.05 * streaks(rng, h, w, 260, 40), 0.6, 1.3)[..., None]
        stain = m * (1 - keep) * 0.22; s["col"] = s["col"] * (1 - stain[..., None]) + c2 * stain[..., None]; s["col"] = s["col"] * (1 - 0.93 * keep[..., None]) + c2 * 0.93 * keep[..., None]; hx, hy = slopes_of(gaussian_filter(keep, 0.8)); s["sx"] += hx * 0.5; s["sy"] += hy * 0.5; strips.append(finish(rng, s, h, w, 5))
    put("boards_33", strips, 1.0); SHEETS["boards_33"] = dict(metres=[4.0, 4.0], strips=[dict(kind="paint", wear=float(v)) for v in wears], nail_rows=NAIL_ROWS)


def iron():
    """8 sheets of galvanised corrugated iron, 0.68 x 4 m each, flat (the waves are modelled): from dull zinc to rusted through."""
    rng = np.random.default_rng(5); w, h, ppm = 256, 2048, 512; strips, info = [], []; rc = scan("rust_coarse_01", 1024); sp = scan("corrugated_iron", 1024); rd = scan("rusty_metal_04", 1024)
    grain = lambda s, k: np.tile(unit(lum(s["col"]) / gaussian_filter(lum(s["col"]), 40)), (2, 1))[k:k + h, :][:h, 128 * (k % 7) // 2:][:, :w] if k + h <= 2048 else np.tile(unit(lum(s["col"]) / gaussian_filter(lum(s["col"]), 40)), (3, 1))[k:k + h, 128 * (k % 7) // 2:][:, :w]
    y = (h - np.arange(h, dtype=np.float32))[:, None] / ppm
    for r in (0.03, 0.07, 0.13, 0.22, 0.34, 0.50, 0.70, 0.93):
        g1, g2, g3 = grain(sp, int(rng.integers(900))), grain(rc, int(rng.integers(900))), grain(rd, int(rng.integers(900)))
        f = 0.75 * streaks(rng, h, w, 80, 3.0) + 0.55 * streaks(rng, h, w, 190, 13) + 0.45 * streaks(rng, h, w, 14, 5) + 0.22 * g3; heads = np.zeros((h, w), np.float32); xx = np.arange(w)[None]; yy = np.arange(h)[:, None]
        for row in np.arange(0.12, 4.0, 0.61):
            f += 0.9 * np.exp(-np.clip((row - y), 0, 9) / 0.10) * (y <= row + 0.01) * np.clip(0.4 + streaks(rng, h, w, 60, 5), 0, 2)
            for u in np.arange(0.06, 1, 0.198): heads = np.maximum(heads, np.clip(3.6 - np.hypot((xx - u * w) * 1.36, yy - (h - (row + rng.normal(0, 0.006)) * ppm)), 0, 1))
        P = ranked(f); R = smooth(1 - r - 0.10, 1 - r + 0.06, P) if r < 0.99 else np.ones_like(P); halo = np.clip(smooth(1 - r - 0.42, 1 - r, P), 0, 1)
        zinc = np.array([0.375, 0.385, 0.38], np.float32) * np.clip(1 + 0.055 * g1 + 0.10 * streaks(rng, h, w, 240, 16) + 0.05 * streaks(rng, h, w, 20, 9) + 0.04 * streaks(rng, h, w, 3, 2), 0.5, 1.6)[..., None]
        ox = np.clip(0.8 * streaks(rng, h, w, 70, 22) - 0.5, 0, 1.2)[..., None]; zinc = zinc * (1 - 0.35 * ox) + np.array([0.52, 0.52, 0.50], np.float32) * 0.35 * ox; zinc = zinc * (1 - halo[..., None] * np.array([0.10, 0.34, 0.60], np.float32) * 0.8)
        m = np.clip(0.5 + 0.45 * streaks(rng, h, w, 90, 9) + 0.2 * g2, 0, 1)[..., None]; rust = (np.array([0.235, 0.098, 0.038], np.float32) * m + np.array([0.098, 0.040, 0.022], np.float32) * (1 - m)) * np.clip(1 + 0.20 * g2 + 0.12 * g3, 0.35, 1.8)[..., None]
        col = zinc * (1 - R[..., None]) + rust * R[..., None]; col = col * (1 - 0.55 * heads[..., None]) * (1 - 0.13 * np.clip(streaks(rng, h, w, 300, 6), 0, 2))[..., None]
        sx, sy = slopes_of(gaussian_filter(R * 0.8 + 0.25 * g2 * R + 1.5 * heads, 0.6)); strips.append(dict(col=np.clip(col, 0.005, 0.9), sx=sx * 0.5, sy=sy * 0.5, rough=np.clip(0.52 + 0.05 * g1 + 0.14 * ox[..., 0], 0.35, 0.8) * (1 - R) + (0.90 + 0.03 * g2) * R, ao=np.ones((h, w), np.float32), metal=0.40 * (1 - R) * (1 - 0.6 * halo)))
        info.append(dict(kind="iron", wear=r))
    c = {k: np.concatenate([s[k] for s in strips], 1) for k in strips[0]}; save("iron", c["col"], c["sx"], c["sy"], c["rough"], c["ao"], c["metal"]); SHEETS["iron"] = dict(metres=[8 * 0.68, 4.0], strips=info)


def plain(name, source, size, target, contrast=1.0, chroma=0.7, strength=1.0, rough=(0.9, 0.3), flatten=0.6):
    """A tileable scan brought to a measured mean colour; `flatten` takes out the slow light and dark patches that show the repeat."""
    s = scan(source, size); c = s["col"]; L = lum(c); low = gaussian_filter(L, size / 10, mode="wrap"); L2 = L / (flatten * low + (1 - flatten) * L.mean()); hue = c / (L[..., None] + 1e-4); hue = hue / hue.mean((0, 1)); t = np.asarray(target, np.float32)
    col = t * (np.clip(L2, 0.05, 3) ** contrast)[..., None] * (1 + (hue - 1) * chroma); col *= t.mean() / col.mean(); r = np.clip(rough[0] + (s["rough"] - s["rough"].mean()) * rough[1] * 3, 0.3, 1); save(name, np.clip(col, 0.003, 0.9), s["sx"] * strength, s["sy"] * strength, r, s["ao"])


# ---- walls and metal ---------------------------------------------------------------------------------------------------------------

def wrapped(rng, n, sx, sy=None):
    """Unit noise that repeats without a seam, n x n pixels; sx, sy: its sizes in pixels."""
    sy = sy or sx; k = max(1, int(min(sx, sy) / 4)); m = n // k; a = gaussian_filter(rng.standard_normal((m, m)).astype(np.float32), (sy / k, sx / k), mode="wrap")
    return unit(a if m == n else np.asarray(Image.fromarray(a, "F").resize((n, n), Image.BICUBIC), np.float32))


def tone_of(s, sigma=60):
    """A scan's fine light and dark, its slow patches taken out, mean 1."""
    L = lum(s["col"]); q = L / (gaussian_filter(L, sigma, mode="wrap") + 1e-4); return (q / q.mean()).astype(np.float32)


def mix(a, b, m): return a + (np.asarray(b, np.float32) - a) * m[..., None]
def runs(m, length): a = np.exp(-1.0 / length); return lfilter([1 - a], [1, -a], m, axis=0).astype(np.float32) * length ** 0.5 * 0.35      # what a mask lets run down the picture


def stucco():
    """Salmon plaster on the sheltered front, 4 m: sound paint with trowel marks, a few hair cracks."""
    n = 2048; rng = np.random.default_rng(61); a, b = scan("red_plaster_weathered", n), scan("painted_plaster_wall", n, 1); t = tone_of(a, 90) ** 0.7 * tone_of(b, 60) ** 0.8; c = np.array([0.56, 0.225, 0.115], np.float32) * t[..., None]
    c = mix(c, (0.60, 0.33, 0.20), np.clip(0.25 + 0.22 * wrapped(rng, n, 90, 160) + 0.12 * wrapped(rng, n, 8, 60), 0, 0.8)); c = mix(c, (0.44, 0.145, 0.075), np.clip(0.10 + 0.16 * wrapped(rng, n, 50, 120), 0, 0.5)); c *= (1 + 0.035 * wrapped(rng, n, 2.0) + 0.04 * wrapped(rng, n, 14, 4))[..., None]
    save("stucco", np.clip(c, 0.01, 0.85), a["sx"] * 0.8 + b["sx"] * 0.9, a["sy"] * 0.8 + b["sy"] * 0.9, np.clip(0.86 + 0.04 * wrapped(rng, n, 20), 0.7, 0.97), np.clip(a["ao"], 0.6, 1)); SHEETS["stucco"] = dict(metres=[4.0, 4.0])


def stucco_worn():
    """The same plaster on the weather side, 8 m: bleached to a chalky pink, washed in runs, crazed, with older colour and bare lime showing."""
    n = 4096; rng = np.random.default_rng(62); big = lambda name, r=0: (lambda s: {k: np.tile(v, (2, 2) + (1,) * (v.ndim - 2)) for k, v in s.items()})(scan(name, n // 2, r)); a, b, m, p = big("red_plaster_weathered"), big("painted_plaster_wall", 1), big("worn_mossy_plasterwall"), big("peeling_painted_wall")
    ta, tm = tone_of(a, 90), tone_of(m, 80); W = lambda sx, sy=None: wrapped(rng, n, sx, sy); c = np.array([0.55, 0.285, 0.185], np.float32) * (ta ** 0.8 * tone_of(b, 60))[..., None]
    chalk = smooth(-1.1, 1.3, 0.75 * W(110, 190) + 0.55 * W(14, 150) + 0.35 * W(26) + 0.35 * unit(ta)); c = mix(c, (0.605, 0.425, 0.335), chalk * 0.85); lime = smooth(1.35, 2.2, 0.75 * W(100) + 0.6 * W(30, 55) + 0.55 * unit(tm) + 0.3 * W(6)); c = mix(c, (0.585, 0.49, 0.41), lime * 0.65)
    old = smooth(1.15, 2.0, 0.85 * W(150, 100) + 0.5 * W(30, 90) + 0.4 * W(9)); c = mix(c, (0.42, 0.165, 0.09), old * 0.65); dirt = smooth(0.6, 2.6, 0.8 * W(8, 200) + 0.7 * W(60, 300)); c *= (1 - 0.28 * dirt)[..., None]
    q = lum(p["col"]) / gaussian_filter(lum(p["col"]), 9, mode="wrap"); crack = smooth(0.86, 0.62, q) * smooth(-0.6, 0.8, W(170)); c *= (1 - 0.60 * crack)[..., None]; c *= (1 + 0.05 * W(1.6) + 0.05 * W(5))[..., None]; hx, hy = slopes_of(gaussian_filter(-1.8 * crack + 0.7 * lime, 0.8))
    save("stucco_worn", np.clip(c, 0.01, 0.85), a["sx"] * 0.8 + b["sx"] * 0.6 + m["sx"] * 0.35 + hx, a["sy"] * 0.8 + b["sy"] * 0.6 + m["sy"] * 0.35 + hy, np.clip(0.90 + 0.03 * W(20), 0.7, 0.98), np.clip(a["ao"] * (1 - 0.4 * crack), 0.4, 1)); SHEETS["stucco_worn"] = dict(metres=[8.0, 8.0])


def block():
    """Painted masonry, 8 x 4 m: the left half white, the right half red over an older white, both flaking to the grey of the block. The joints are modelled."""
    n = 2048; rng = np.random.default_rng(63); halves = []; b, r, m = scan("painted_plaster_wall", n), scan("rough_concrete", n), scan("worn_mossy_plasterwall", n); W = lambda sx, sy=None: wrapped(rng, n, sx, sy); under = np.array([0.30, 0.285, 0.25], np.float32) * (tone_of(r, 50) ** 1.1)[..., None]
    for paint, wear, first in (((0.640, 0.620, 0.565), 0.055, None), ((0.330, 0.040, 0.030), 0.10, (0.60, 0.575, 0.52))):
        P = ranked(0.75 * W(36) + 0.6 * W(10) + 0.45 * W(3.5) + 0.55 * W(150) + 0.35 * unit(tone_of(m, 40)) + 0.25 * unit(tone_of(r, 20))); cover = smooth(wear - 0.012, wear + 0.012, P); c = under.copy()
        if first: u = smooth(wear - 0.07, wear - 0.045, P); c = c * (1 - u[..., None]) + np.array(first, np.float32) * u[..., None]
        tone = tone_of(b, 60) ** 0.9 * (1 + 0.06 * W(120) + 0.05 * W(6, 90) + 0.03 * W(2)); pc = np.array(paint, np.float32) * tone[..., None]; pc = mix(pc, (0.44, 0.21, 0.17) if first else (0.55, 0.50, 0.41), np.clip((0.16 if first else 0.18) * (1.2 + 0.6 * W(40, 130) + 0.5 * W(5, 50) + 0.4 * W(14)), 0, 0.6)); c = c * (1 - cover[..., None]) + pc * cover[..., None]
        c *= (1 - 0.20 * smooth(0.7, 2.6, W(7, 160) + 0.5 * W(50, 200)))[..., None]; hx, hy = slopes_of(gaussian_filter(cover, 0.7) * 2.2); halves.append((np.clip(c, 0.005, 0.85), r["sx"] * 0.55 + hx, r["sy"] * 0.55 + hy, 0.94 * (1 - cover) + (0.66 + 0.05 * W(30)) * cover, np.clip(r["ao"], 0.5, 1)))
    save("block", *(np.concatenate([h[k] for h in halves], 1) for k in range(5))); SHEETS["block"] = dict(metres=[8.0, 4.0], halves=["white", "red"])


def enamelled(rng, h, w, paint, wear, seed_scan, chalk=0.12, ground=(0.62, 0.61, 0.57)):
    """Porcelain enamel or old gloss paint on sheet steel: chips down to rusted steel, brown halos, runs under them, a chalky bloom. Returns colour, slopes, roughness, occlusion, metal, the steel's mask."""
    N = lambda sy, sx: streaks(rng, h, w, sy, sx); f = 0.7 * N(7, 7) + 0.6 * N(20, 18) + 0.35 * N(3, 3) + 0.75 * N(90, 80) + 0.4 * seed_scan; P = ranked(f); chip = smooth(1 - wear - 0.004, 1 - wear + 0.004, P); rim = smooth(1 - wear * 2.0 - 0.012, 1 - wear * 1.35, P) * (1 - chip); halo = smooth(1 - wear * 5 - 0.03, 1 - wear, P)
    run = np.clip(runs(chip * (0.5 + 0.5 * N(1.5, 5)), 150), 0, 1) ** 0.8; tone = 1 + 0.03 * N(60, 60) + 0.02 * N(9, 4); c = np.array(paint, np.float32) * tone[..., None]; c = mix(c, 0.5 * np.array(paint) + (0.26, 0.20, 0.175), np.clip(chalk * (1.3 + 0.55 * N(160, 90) + 0.45 * N(50, 7) + 0.3 * N(12, 9)), 0, 0.6))
    c = mix(c, ground, rim * 0.45 * (np.random.default_rng(5).random() < 2)); g = np.clip(0.85 + 0.5 * N(3, 3) + 0.4 * N(12, 10), 0, 1.6); c = c * (1 - np.clip(halo * 0.55 + run * 0.95, 0, 0.92)[..., None] * (1 - np.array([0.62, 0.33, 0.16], np.float32))); rust = mix(np.array([0.088, 0.038, 0.022], np.float32) * np.ones((h, w, 1), np.float32), (0.235, 0.098, 0.036), np.clip(0.42 + 0.4 * N(10, 9) + 0.2 * N(3, 3), 0, 1)) * (0.75 + 0.25 * g)[..., None]
    c = c * (1 - chip[..., None]) + rust * chip[..., None]; c *= (1 - 0.13 * np.clip(N(260, 7), 0, 2.2))[..., None]; hx, hy = slopes_of(gaussian_filter(1 - chip, 0.8) * 2.0); return dict(col=np.clip(c, 0.004, 0.85), sx=hx + 0.012 * N(40, 30), sy=hy + 0.012 * N(40, 30), rough=np.clip(0.40 + 0.05 * N(60, 40) + 0.18 * halo, 0.32, 0.8) * (1 - chip) + 0.9 * chip, ao=np.ones((h, w), np.float32), chip=chip, run=run)


def enamel():
    """Four sheets of 1 x 4 m of enamelled steel: white hardly worn, white badly worn, red hardly worn, red badly worn. Vertex colours turn the white into any other paint."""
    rng = np.random.default_rng(64); h, w = 4096, 1024; q = unit(tone_of(scan("rusty_metal_02", 2048), 120)); seed = lambda k: -np.tile(q, (2, 1))[:h, k:k + w] * 0.9; out = [enamelled(rng, h, w, c, r, seed(k), ch) for c, r, k, ch in (((0.66, 0.65, 0.61), 0.012, 0, 0.10), ((0.62, 0.60, 0.55), 0.085, 900, 0.22), ((0.36, 0.030, 0.024), 0.014, 300, 0.08), ((0.33, 0.045, 0.035), 0.09, 700, 0.17))]
    save("enamel", *(np.concatenate([o[k] for o in out], 1) for k in ("col", "sx", "sy", "rough", "ao"))); SHEETS["enamel"] = dict(metres=[4.0, 4.0], strips=[dict(kind=k, wear=v) for k, v in (("white", 0.012), ("white", 0.085), ("red", 0.014), ("red", 0.09))])


# ---- lettering: a sign painter's alphabet of centre lines, no font file ---------------------------------------------------------------

def _bowl(cx, cy, rx, ry, a, b, n=22): return arc(cx, cy, rx, ry, a, b, n)
GLYPHS = {
    "A": (0.92, [[(0, 0), (0.5, 1), (1, 0)], [(0.2, 0.34), (0.8, 0.34)]]), "B": (0.8, [[(0, 0), (0, 1), (0.5, 1)] + _bowl(0.5, 0.76, 0.42, 0.24, 90, -90) + [(0, 0.52)], [(0.5, 0.52)] + _bowl(0.52, 0.26, 0.48, 0.26, 90, -90) + [(0, 0)]]),
    "C": (0.86, [_bowl(0.5, 0.5, 0.5, 0.5, 48, 312, 34)]), "D": (0.84, [[(0, 0), (0, 1), (0.42, 1)] + _bowl(0.42, 0.5, 0.58, 0.5, 90, -90, 30) + [(0, 0)]]), "E": (0.72, [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, 0.51), (0.82, 0.51)]]), "F": (0.70, [[(1, 1), (0, 1), (0, 0)], [(0, 0.5), (0.8, 0.5)]]),
    "G": (0.92, [_bowl(0.5, 0.5, 0.5, 0.5, 48, 330, 34) + [(1, 0.44), (0.58, 0.44)]]), "H": (0.82, [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.51), (1, 0.51)]]), "I": (0.0, [[(0, 0), (0, 1)]]), "K": (0.84, [[(0, 0), (0, 1)], [(0.96, 1), (0, 0.40)], [(0.33, 0.60), (1, 0)]]), "L": (0.68, [[(0, 1), (0, 0), (1, 0)]]),
    "M": (1.02, [[(0, 0), (0, 1), (0.5, 0.30), (1, 1), (1, 0)]]), "N": (0.84, [[(0, 0), (0, 1), (1, 0), (1, 1)]]), "O": (0.92, [_bowl(0.5, 0.5, 0.5, 0.5, 90, 452, 44)]), "P": (0.78, [[(0, 0), (0, 1), (0.5, 1)] + _bowl(0.5, 0.73, 0.5, 0.27, 90, -90) + [(0, 0.46)]]),
    "R": (0.80, [[(0, 0), (0, 1), (0.5, 1)] + _bowl(0.5, 0.74, 0.48, 0.26, 90, -90) + [(0, 0.48)], [(0.48, 0.48), (1, 0)]]), "S": (0.80, [_bowl(0.5, 0.755, 0.46, 0.245, 28, 270, 26) + _bowl(0.5, 0.255, 0.5, 0.255, 90, -152, 26)]), "T": (0.80, [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]]), "U": (0.82, [[(0, 1), (0, 0.38)] + _bowl(0.5, 0.38, 0.5, 0.38, 180, 360) + [(1, 1)]]),
    "V": (0.88, [[(0, 1), (0.5, 0), (1, 1)]]), "W": (1.2, [[(0, 1), (0.25, 0), (0.5, 0.8), (0.75, 0), (1, 1)]]), "Y": (0.84, [[(0, 1), (0.5, 0.48), (1, 1)], [(0.5, 0.48), (0.5, 0)]]),
    "0": (0.66, [_bowl(0.5, 0.5, 0.5, 0.5, 90, 452, 40)]), "1": (0.22, [[(0, 0.80), (1, 1), (1, 0)]]), "2": (0.66, [_bowl(0.5, 0.70, 0.48, 0.30, 165, -28, 22) + [(0.02, 0), (1, 0)]]), "3": (0.64, [_bowl(0.48, 0.76, 0.46, 0.24, 155, -88, 20), _bowl(0.48, 0.26, 0.52, 0.26, 88, -155, 22)]),
    "4": (0.72, [[(0.74, 0), (0.74, 1), (0, 0.32), (1, 0.32)]]), "5": (0.66, [[(0.94, 1), (0.12, 1), (0.06, 0.55)] + _bowl(0.48, 0.32, 0.52, 0.32, 128, -150, 26)]), "6": (0.66, [[(0.82, 1)] + _bowl(0.5, 0.31, 0.5, 0.31, 160, 520, 36)]), "7": (0.64, [[(0, 1), (1, 1), (0.36, 0)]]),
    "8": (0.66, [_bowl(0.5, 0.76, 0.42, 0.24, 270, 632, 30), _bowl(0.5, 0.26, 0.5, 0.26, 90, 452, 32)]), "9": (0.66, [_bowl(0.5, 0.69, 0.5, 0.31, 0, 360, 34) + [(1, 0.62), (0.62, 0)]]), ".": (0.0, [[(0, 0.0), (0, 0.06)]]), "-": (0.4, [[(0, 0.48), (1, 0.48)]]), "/": (0.5, [[(0, 0), (1, 1)]]), " ": (0.30, []), "'": (0.0, [[(0, 0.86), (0, 1)]]),
}


def lettering(text, x, y, h, sw, gap=0.16, wide=1.0, slant=0.0, seed=0, uneven=0.0):
    """Brush strokes for a word: lower left corner (x, y), cap height h, stroke width sw. Returns the strokes and the word's length. uneven: the painter's own unsteadiness."""
    rng = np.random.default_rng(seed); out = []; x0 = x
    for ch in text:
        gw, st = GLYPHS[ch]; w = max(gw * h * wide - sw, 0.0) if gw > 0.12 else gw * h; s, dy, k = 1 + uneven * rng.normal(0, 0.05), uneven * rng.normal(0, 0.02) * h, 1 + uneven * rng.normal(0, 0.05); hh = (h - sw) * s
        for q in st: out.append(([(x + sw / 2 + p[0] * w * k + slant * p[1] * hh, y + sw / 2 + dy + p[1] * hh) for p in q], sw * (1 + uneven * rng.normal(0, 0.06))))
        x += (w * k + sw if ch != " " else gw * h) + gap * h
    return out, x - x0 - gap * h


def word(size, text, cx, cy, h, sw, ppm=PPM, seed=1, wobble=0.0008, dry=0.05, room=None, **k):
    """A word centred on (cx, cy); room: the length it must fit in (a painter narrows his letters)."""
    st, L = lettering(text, 0, 0, h, sw, seed=seed, **k)
    for _ in range(12):
        if not room or L <= room: break
        q = max(room / L, 0.8); k = dict(k, wide=k.get("wide", 1.0) * q, gap=k.get("gap", 0.16) * q ** 0.8); st, L = lettering(text, 0, 0, h, sw, seed=seed, **k)
    return brush(size, [([(p[0] + cx - L / 2, p[1] + cy - h / 2) for p in q], w) for q, w in st], ppm, seed, wobble, dry)


SIGNS = {   # where each sign lies on the 4 x 4 m sheet: x, y of its lower left corner, width, height in metres
    "gas": (0.0, 2.70, 2.80, 1.30), "price": (0.0, 1.38, 2.40, 1.30), "hut": (0.0, 0.68, 2.80, 0.66), "ice": (2.84, 3.42, 1.12, 0.56), "open": (2.84, 3.08, 0.56, 0.32), "nosmoking": (3.42, 3.08, 0.54, 0.32), "face": (2.84, 2.50, 0.50, 0.54), "face2": (3.38, 2.50, 0.50, 0.54),
    "oil": (2.44, 1.38, 0.76, 1.08), "cold": (3.24, 1.38, 0.74, 1.08), "regular": (2.84, 0.96, 0.44, 0.16), "premium": (3.32, 0.96, 0.44, 0.16), "air": (2.84, 0.68, 0.40, 0.24), "rest": (3.28, 0.68, 0.70, 0.24), "store": (0.0, 0.0, 3.0, 0.60),
    "service": (2.84, 1.15, 1.14, 0.21), "tires": (3.04, 0.32, 0.92, 0.28), "eggs": (3.04, 0.02, 0.92, 0.28),
}


def signs():
    """All the lettering of the package on one sheet, painted with a sign painter's strokes and weathered: chips, rust, dry brush, peeling."""
    n = 4096; rng = np.random.default_rng(65); C = np.full((n, n, 3), 0.3, np.float32); SX, SY, RO, AO = (np.zeros((n, n), np.float32) for _ in range(4)); RO += 0.8; AO += 1; q = unit(tone_of(scan("rusty_metal_02", 2048), 120))
    def lay(name, s): x, y, w, h = SIGNS[name]; H, W = s["col"].shape[:2]; r, c = n - int(round((y + h) * PPM)), int(round(x * PPM)); H, W = min(H, n - r), min(W, n - c); [A.__setitem__((slice(r, r + H), slice(c, c + W)), s[k][:H, :W]) for A, k in ((C, "col"), (SX, "sx"), (SY, "sy"), (RO, "rough"), (AO, "ao"))]
    def px(name): return int(round(SIGNS[name][3] * PPM)), int(round(SIGNS[name][2] * PPM))
    def plate(name, field, marks, wear=0.03, chalk=0.10, edge=0.05, holes=True, k=0):
        """An enamelled plate: marks [(mask, colour)] on a field; more chips at the edge and round the screw holes."""
        H, W = px(name); s0 = -np.tile(q, (2, 2))[k:k + H, k:k + W] * 0.8; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) / PPM; d = np.minimum.reduce([xx, yy, W / PPM - xx, H / PPM - yy]); s0 = s0 + 3.2 * np.exp(-d / (0.25 * edge + 0.004)); hs = np.full((H, W), 9.0, np.float32)
        if holes:
            for hx in (0.045, W / PPM - 0.045) + ((W / PPM / 2,) if W / PPM > 1.5 else ()):
                for hy in (0.045, H / PPM - 0.045): hs = np.minimum(hs, np.hypot(xx - hx, yy - hy))
            s0 = s0 + 5.0 * np.exp(-(hs / 0.018) ** 1.3)
        base = np.asarray(field, np.float32); r = enamelled(rng, H, W, (1, 1, 1), wear, s0, 0.0); col = np.ones((H, W, 3), np.float32) * base * (1 + 0.03 * streaks(rng, H, W, 120, 60))[..., None]
        for m, c in marks: col = col * (1 - m[..., None]) + np.asarray(c, np.float32) * m[..., None]
        col = mix(col, 0.5 * base + (0.26, 0.20, 0.175), np.clip(chalk * (1.3 + 0.55 * streaks(rng, H, W, 160, 90) + 0.45 * streaks(rng, H, W, 40, 6) + 0.3 * streaks(rng, H, W, 12, 9)), 0, 0.5)); keep = (1 - r["chip"])[..., None]; r["col"] = r["col"] * (1 - keep) + col * np.clip(r["col"], 0, 1) * keep
        if holes: b = smooth(0.0085, 0.0065, hs); r["col"] = r["col"] * (1 - b[..., None]) + np.array([0.10, 0.085, 0.075], np.float32) * b[..., None]
        r["col"] = np.clip(r["col"], 0.004, 0.85); return r
    def border(name, inset, wid): H, W = px(name); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) / PPM; d = np.minimum.reduce([xx, yy, W / PPM - xx, H / PPM - yy]); return smooth(inset - 0.001, inset + 0.001, d) * smooth(inset + wid + 0.001, inset + wid - 0.001, d)
    white, red, black, cream, navy = (0.66, 0.65, 0.61), (0.36, 0.028, 0.022), (0.022, 0.021, 0.022), (0.60, 0.54, 0.40), (0.03, 0.05, 0.13)
    S = px("gas"); lay("gas", plate("gas", red, [(border("gas", 0.05, 0.035), white), (word(S, "GAS", 1.40, 0.65, 0.80, 0.175, gap=0.13, wide=0.98), white)], 0.050, 0.14, 0.10))
    S = px("price"); m1 = word(S, "1.09", 1.60, 0.95, 0.44, 0.075, gap=0.15); m2 = word(S, "0.99", 1.62, 0.36, 0.44, 0.075, gap=0.15); lay("price", plate("price", white, [(border("price", 0.03, 0.018), red), (word(S, "GAS", 0.53, 0.95, 0.20, 0.042), red), (word(S, "DIESEL", 0.53, 0.36, 0.17, 0.034, gap=0.17, room=0.72), black), (m1, black), (m2, black), (border_line(S, 0.645, 0.012), red)], 0.040, 0.10, 0.08, k=300))
    S = px("ice"); ice = word(S, "ICE", 0.56, 0.28, 0.36, 0.085, gap=0.2); snow = brush(S, [([(0.03, 0.49), (1.09, 0.49)], 0.018), ([(0.03, 0.07), (1.09, 0.07)], 0.018)], PPM, 3, 0.0005, 0); lay("ice", plate("ice", white, [(ice, (0.10, 0.02, 0.018)), (snow, red)], 0.022, 0.08, 0.04, False, 500))
    S = px("open"); lay("open", plate("open", red, [(border("open", 0.015, 0.008), white), (word(S, "OPEN", 0.28, 0.16, 0.15, 0.028, gap=0.2, room=0.44), white)], 0.010, 0.10, 0.02, True, 600)); S = px("nosmoking"); lay("nosmoking", plate("nosmoking", white, [(word(S, "NO", 0.27, 0.225, 0.10, 0.020), red), (word(S, "SMOKING", 0.27, 0.095, 0.075, 0.013, gap=0.22, room=0.42), red)], 0.030, 0.12, 0.03, True, 700))
    for nm, w1, w2, k in (("face", "3.27", "5.4", 20), ("face2", "0.00", "0.0", 90)):
        S = px(nm); H, W = S; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) / PPM; yy = H / PPM - yy; win = lambda x0, y0, x1, y1: smooth(-0.001, 0.001, np.minimum.reduce([xx - x0, x1 - xx, yy - y0, y1 - yy])); lines = lambda y, t=0.002: smooth(0.0008, -0.0008, np.abs(yy - y) - t) * win(0.03, 0, W / PPM - 0.03, 1)
        lay(nm, plate(nm, cream, [(win(0.045, 0.385, 0.455, 0.475), black), (win(0.045, 0.235, 0.455, 0.325), black), (word(S, w1, 0.27, 0.43, 0.062, 0.011, gap=0.35), white), (word(S, w2, 0.27, 0.28, 0.062, 0.011, gap=0.35), white), (word(S, "THIS SALE", 0.25, 0.500, 0.024, 0.0042, gap=0.28), red), (word(S, "GALLONS", 0.25, 0.350, 0.024, 0.0042, gap=0.28), red),
                                  (win(0.165, 0.10, 0.335, 0.17), black), (word(S, "1.09", 0.25, 0.135, 0.040, 0.007, gap=0.35), white), (word(S, "PRICE PER GALLON", 0.25, 0.200, 0.018, 0.0030, gap=0.28, room=0.36), red), (lines(0.05, 0.004), red)], 0.006, 0.10, 0.01, False, k))
    S = px("oil"); lay("oil", plate("oil", (0.55, 0.36, 0.05), [(brush(S, [([(0.0, 0.54), (0.76, 0.54)], 0.36)], PPM, 7, 0.0004, 0), navy), (word(S, "MOTOR", 0.38, 0.90, 0.14, 0.028, gap=0.16, room=0.60), navy), (word(S, "OIL", 0.38, 0.54, 0.26, 0.060, gap=0.16), cream), (word(S, "35 CENTS", 0.38, 0.20, 0.085, 0.016, gap=0.2, room=0.56), navy)], 0.085, 0.16, 0.12, True, 800))
    S = px("cold"); lay("cold", plate("cold", red, [(border("cold", 0.03, 0.015), white), (word(S, "COLD", 0.37, 0.80, 0.19, 0.036, gap=0.16, room=0.56), white), (word(S, "DRINKS", 0.37, 0.52, 0.125, 0.023, gap=0.18, room=0.56), white), (word(S, "10 CENTS", 0.37, 0.22, 0.085, 0.015, gap=0.2, room=0.50), (0.60, 0.42, 0.08))], 0.075, 0.18, 0.12, True, 950))
    S = px("regular"); lay("regular", plate("regular", white, [(word(S, "REGULAR", 0.22, 0.08, 0.075, 0.013, gap=0.2, room=0.36), red)], 0.012, 0.1, 0.01, False, 40)); S = px("premium"); lay("premium", plate("premium", white, [(word(S, "PREMIUM", 0.22, 0.08, 0.075, 0.013, gap=0.2, room=0.36), navy)], 0.012, 0.1, 0.01, False, 140))
    S = px("air"); lay("air", plate("air", red, [(word(S, "AIR", 0.20, 0.12, 0.13, 0.026, gap=0.2), white)], 0.03, 0.12, 0.03, True, 240)); S = px("rest"); lay("rest", plate("rest", white, [(word(S, "RESTROOMS", 0.35, 0.12, 0.085, 0.014, gap=0.18, room=0.56), black)], 0.03, 0.12, 0.03, True, 340))
    S = px("service"); lay("service", plate("service", red, [(word(S, "SERVICE", 0.57, 0.105, 0.135, 0.026, gap=0.24, room=1.0), white)], 0.045, 0.16, 0.03, False, 440)); S = px("tires"); lay("tires", plate("tires", (0.030, 0.060, 0.045), [(word(S, "TIRES", 0.46, 0.14, 0.17, 0.034, gap=0.22, room=0.76), cream)], 0.06, 0.14, 0.05, True, 520))
    S = px("eggs"); lay("eggs", plate("eggs", (0.56, 0.53, 0.44), [(word(S, "FRESH EGGS", 0.46, 0.14, 0.13, 0.024, gap=0.2, room=0.80, uneven=0.8, wobble=0.0015, dry=0.3), (0.045, 0.09, 0.05))], 0.03, 0.18, 0.02, True, 610))
    # the hut's board: three planks, green, the name in cream with a wide brush; and a second hand-painted board
    for nm, rows, field, text, h, sw, wr, ink in (("hut", 3, (0.040, 0.075, 0.045), "THE HUT", 0.42, 0.082, 0.30, (0.62, 0.585, 0.47)), ("store", 3, (0.52, 0.50, 0.44), "GROCERIES", 0.34, 0.060, 0.22, (0.25, 0.03, 0.022))):
        H, W = px(nm); hh = H // rows; m = word((H, W), text, W / PPM / 2, H / PPM / 2, h, sw, seed=11 + rows, wobble=0.004, dry=0.45, gap=0.17, uneven=1.0); strips = []
        for i in range(rows):
            hb = hh if i < rows - 1 else H - hh * (rows - 1); src = ("old_planks_02", "wood_planks_grey", "weathered_planks")[i]; z = painted(rng, bare(rng, src, hb, W, np.array(SILVER) * rng.uniform(0.85, 1.05), 1.1), wr + 0.08 * i, field, W, hb, peel=0.6, chalk=0.05, rows=(0.12, W / PPM - 0.12), foot=0.0, top=0.0)      # worked upright, then laid down
            mk = np.rot90(m[i * hh:i * hh + hb], -1); P2 = ranked(unit(z["P"]) * 0.7 + 0.6 * streaks(rng, W, hb, 26, 1.6) + 0.4 * streaks(rng, W, hb, 90, 26)); keep = smooth(0.20, 0.32, P2) * mk; ic = np.asarray(ink, np.float32) * np.clip(1 + 0.06 * streaks(rng, W, hb, 50, 1.4), 0.6, 1.3)[..., None]; z["col"] = z["col"] * (1 - 0.95 * keep[..., None]) + ic * 0.95 * keep[..., None]; z = finish(rng, z, W, hb, 4)
            strips.append({k: np.rot90(z[k], 1) for k in ("col", "rough", "ao")} | dict(sx=-np.rot90(z["sy"], 1), sy=np.rot90(z["sx"], 1)))
        lay(nm, {k: np.concatenate([t[k] for t in strips], 0) for k in strips[0]})
    save("signs", C, SX, SY, RO, AO); SHEETS["signs"] = dict(metres=[4.0, 4.0], signs=SIGNS)


def border_line(S, y, wid):
    H, W = S; yy = (H - np.arange(H, dtype=np.float32))[:, None] / PPM; return (smooth(wid / 2 + 0.001, wid / 2 - 0.001, np.abs(yy - y)) * np.ones((1, W), np.float32)).astype(np.float32)


def soil(): plain("soil", "gravel_ground_01", 2048, (0.265, 0.221, 0.147), 1.0)      # with the banks' vertex colours (0.74 in the open) this is the ground package's yard gravel, 0.198, 0.164, 0.108: the two meet
def stone(): plain("stone", "rock_boulder_dry", 1024, (0.30, 0.28, 0.25), 1.2)
def concrete(): plain("concrete", "garage_floor", 2048, (0.34, 0.315, 0.275), 1.25, 0.5, 1.2)


ALL = dict(boards_red=boards_red, boards_33=boards_33, boards_white=boards_white, wood_grey=wood_grey, iron=iron, soil=soil, stone=stone, concrete=concrete, stucco=stucco, stucco_worn=stucco_worn, block=block, enamel=enamel, signs=signs)

if __name__ == "__main__":
    js = os.path.join(OUT, "sheets.json")
    if os.path.exists(js): SHEETS.update(json.load(open(js)))
    for n in (sys.argv[1:] or ALL):
        t = time.time(); print(n, flush=True); ALL[n](); print(f"  {time.time() - t:.0f} s", flush=True)
    json.dump(SHEETS, open(js, "w"), indent=1)
