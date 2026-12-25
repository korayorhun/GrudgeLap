"""Makes the steel package's textures (Import/World/Steel/textures) out of the CC0 scans steel_fetch.py brought: old paint, rust,
weathered zinc, board-marked concrete, a stained concrete face, grey timber. python -I steel_textures.py [name ...]
Each set: _BC (sRGB base colour), _N (OpenGL normal), _ORM: R = where the layer above gives way first (0 first, 1 last; steel
only, see the README's two-layer material), G = roughness, B = metallic. All tile, except the stained face down its height."""
import glob, os, site, sys
sys.path.append(site.getusersitepackages())      # python -I leaves it out
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__)); BASE = os.path.normpath(os.path.join(HERE, "..", "..", "Import"))
SRC = os.path.join(BASE, "World", "Steel", "_src"); OUT = os.path.join(BASE, "World", "Steel", "textures"); PH = os.path.join(BASE, "PolyHaven", "textures")
F = np.float32


def lin(a): return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).astype(F)
def srgb(a): a = np.clip(a, 0, 1); return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055).astype(F)


def scan(name, kind, size=None, root=SRC):
    p = glob.glob(os.path.join(root, name, f"*_{kind}_*.jpg"))[0]; im = Image.open(p)
    im = im.convert("RGB") if kind in ("diff", "nor_gl") else im.convert("L")
    if size and im.size != (size, size): im = im.resize((size, size), Image.LANCZOS)
    a = np.asarray(im, F) / 255; return lin(a) if kind == "diff" else a


def save(name, kind, a, quality=93):
    os.makedirs(OUT, exist_ok=True); p = os.path.join(OUT, f"T_Steel_{name}_{kind}.jpg")
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(p, quality=quality, subsampling=0); print(os.path.basename(p), a.shape[1], "x", a.shape[0], os.path.getsize(p) // 1000, "kB", flush=True)


def noise(h, w, beta, seed, lo=1, hi=None, ax=1.0, ay=1.0):
    """Periodic random field, mean 0 and deviation 1: spectrum k^-beta between lo and hi cycles a tile, stretched by ax, ay."""
    r = np.random.default_rng(seed); ky = np.fft.fftfreq(h)[:, None] * h * ay; kx = np.fft.rfftfreq(w)[None] * w * ax; k = np.hypot(kx, ky)
    s = np.where((k >= lo) & (k <= (hi or 1e9)), 1 / np.maximum(k, 1e-6) ** beta, 0)
    n = np.fft.irfft2((r.standard_normal(s.shape) + 1j * r.standard_normal(s.shape)) * s, (h, w)); return ((n - n.mean()) / max(n.std(), 1e-9)).astype(F)


def rank(a):
    """Evens the histogram out: the share of texels under a value is the value."""
    o = np.argsort(a.ravel(), kind="stable"); r = np.empty(a.size, F); r[o] = np.linspace(0, 1, a.size, dtype=F); return r.reshape(a.shape)


def slope(height, mm_per_px, strength=1.0):
    """OpenGL normal of a height in millimetres (periodic)."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * mm_per_px) * strength; dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * mm_per_px) * strength
    n = np.stack([-dx, dy, np.ones_like(dx)], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)


def dec(n): v = n * 2 - 1; return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)
def enc(v): return (v / np.linalg.norm(v, axis=-1, keepdims=True)) * 0.5 + 0.5
def blend(a, b, ka=1.0, kb=1.0): return np.stack([a[..., 0] * ka + b[..., 0] * kb, a[..., 1] * ka + b[..., 1] * kb, a[..., 2] * b[..., 2]], -1)
def smooth(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def grey(c): return c @ np.array([0.2126, 0.7152, 0.0722], F)
def twice(a): return np.tile(a, (2, 2) + (1,) * (a.ndim - 2))


def paint():
    """Old alkyd paint, neutral and light: the colour comes from the vertices. 2 m a tile."""
    S = 2048; a = scan("rusty_metal_02", "diff", 1024); b = scan("rusty_metal_04", "diff", S)
    rust_a = np.log((a[..., 0] + 0.02) / (a[..., 2] + 0.02)); rust_b = np.log((b[..., 0] + 0.02) / (b[..., 2] + 0.02))
    # Where rust breaks through first: the spots of one scan and the peeling edges of the other, no two metres alike.
    chip = 0.55 * twice(rank(rust_a)) + 0.6 * rank(ndi.gaussian_filter(rust_b, 0.7, mode="wrap")) + 0.10 * noise(S, S, 1.0, 11, 2, 40) + 0.05 * noise(S, S, 0.0, 12, 200)
    chip = 1 - rank(chip)
    # Chalk: cloudy, a little speckled, faint runs and rubbed marks.
    g = scan("green_metal_rust", "diff", 1024); marks = grey(g); marks = twice(marks / ndi.gaussian_filter(marks, 40, mode="wrap"))
    tone = 1 + 0.030 * noise(S, S, 1.2, 1, 1, 30) + 0.018 * noise(S, S, 0.6, 2, 30, 400) + 0.012 * noise(S, S, 0, 3, 300) + 0.10 * np.clip(marks - 1, -0.35, 0.35)
    c = np.stack([0.800 * tone, 0.795 * tone, 0.780 * tone * (1 + 0.012 * noise(S, S, 1.4, 4, 1, 12))], -1)
    halo = smooth(0.012, 0.0, chip)[..., None]; c = c * (1 - halo) + halo * np.array([0.42, 0.24, 0.11], F)     # pin-point rust, always there
    n = twice(dec(scan("green_metal_rust", "nor_gl", 1024))); peel = slope(noise(S, S, 0.6, 5, 60, 500) * 0.012 + noise(S, S, 1.0, 6, 4, 60) * 0.12, 2000 / S)
    r = 0.62 + 0.035 * noise(S, S, 1.0, 7, 1, 60) + 0.02 * noise(S, S, 0.2, 8, 60) + 0.1 * halo[..., 0]
    save("Paint", "BC", srgb(c)); save("Paint", "N", enc(blend(n, peel, 0.8, 1.0))); save("Paint", "ORM", np.stack([chip, r, np.zeros_like(r)], -1), 95)


def rust():
    """Solid old rust, between orange dust and nearly black scale. 2 m a tile."""
    S = 2048; c = scan("rust_coarse_01", "diff", S); d = scan("rusty_metal_04", "diff", S); w = smooth(0.25, 0.75, rank(np.log((d[..., 0] + 0.02) / (d[..., 2] + 0.02))))[..., None]
    c = c / np.maximum(ndi.gaussian_filter(grey(c), 160, mode="wrap")[..., None], 1e-3) * 0.062          # its large light and dark fields would repeat visibly
    dark = d / np.maximum(ndi.gaussian_filter(grey(d), 200, mode="wrap")[..., None], 1e-3) * 0.045
    m = c * (0.45 + 0.55 * w) + dark * np.array([1.15, 0.72, 0.5], F) * (0.55 * (1 - w)); m = m * (1 + 0.16 * noise(S, S, 1.3, 21, 1, 24))[..., None]
    h = 1 - scan("rust_coarse_01", "disp", S); n = blend(dec(scan("rust_coarse_01", "nor_gl", S)), dec(scan("rusty_metal_04", "nor_gl", S)), 1.1, 0.6)
    save("Rust", "BC", srgb(np.clip(m, 0.004, 0.5))); save("Rust", "N", enc(n)); save("Rust", "ORM", np.stack([rank(h), 0.88 + 0.05 * noise(S, S, 0.8, 22, 4), np.zeros((S, S), F)], -1))


def galv():
    """Hot-dip zinc after twenty winters: a dull grey bloom over what is left of the spangle, white rust, dirt. 1 m a tile."""
    S = 2048; r = np.random.default_rng(31); m = 2600; p = r.random((m, 2)) * S; q = np.concatenate([p + np.array([i, j]) * S for i in (-1, 0, 1) for j in (-1, 0, 1)])
    from scipy.spatial import cKDTree
    yy, xx = np.mgrid[0:S, 0:S].astype(F); wx = xx + 5 * noise(S, S, 1.2, 32, 8, 200); wy = yy + 5 * noise(S, S, 1.2, 33, 8, 200)
    dist, i = cKDTree(q).query(np.stack([wy.ravel(), wx.ravel()], 1), k=2, workers=-1); cell = (i[:, 0] % m).reshape(S, S); edge = (dist[:, 1] - dist[:, 0]).reshape(S, S).astype(F)
    tone = r.normal(0, 1, m).astype(F)[cell]; ang = (r.random(m) * np.pi).astype(F)[cell]; fern = np.sin((xx * np.cos(ang) + yy * np.sin(ang)) * 0.55 + 2.0 * noise(S, S, 0.8, 34, 20)) * smooth(0, 9, edge)
    bloom = rank(noise(S, S, 1.15, 35, 1, 200) + 0.35 * noise(S, S, 0.3, 36, 60)); white = smooth(0.90, 0.99, rank(noise(S, S, 0.7, 37, 6, 300) + 0.6 * noise(S, S, 1.4, 38, 1, 10)))
    v = 0.315 + 0.030 * (1 - bloom) * tone + 0.010 * (1 - bloom) * fern + 0.075 * (bloom - 0.5) + 0.10 * white + 0.008 * noise(S, S, 0, 39, 200)
    c = np.stack([v * 0.985, v, v * (1.03 - 0.05 * bloom)], -1); brown = smooth(0.86, 1.0, rank(noise(S, S, 1.0, 40, 3, 90)))[..., None] * 0.28; c = c * (1 - brown) + brown * np.array([0.23, 0.17, 0.11], F)
    metal = np.clip(0.72 - 0.42 * bloom - 0.6 * white, 0.08, 0.8); rough = np.clip(0.46 + 0.20 * bloom + 0.15 * white + 0.02 * tone, 0.3, 0.9)
    chip = 1 - rank(0.7 * twice(rank(np.log((scan("rusty_metal_02", "diff", 1024)[..., 0] + 0.02) / (scan("rusty_metal_02", "diff", 1024)[..., 2] + 0.02)))) + 0.4 * noise(S, S, 1.1, 41, 2, 80) / 3)
    h = 0.010 * tone * smooth(0, 6, edge) + 0.05 * noise(S, S, 1.3, 42, 3, 60) + 0.006 * noise(S, S, 0.2, 43, 100)
    save("Galv", "BC", srgb(c)); save("Galv", "N", enc(slope(h, 1000 / S))); save("Galv", "ORM", np.stack([chip, rough, metal], -1))


def boards(S=4096):
    """The board-marked concrete the two concrete sets share: scans over scans, each taking over in clouds. Linear colour, normal, roughness; 2 m a tile."""
    a, an, ar = scan("concrete_layers_02", "diff", S), dec(scan("concrete_layers_02", "nor_gl", S)), scan("concrete_layers_02", "rough", S)
    b, bn = scan("concrete_wall_007", "diff", S), dec(scan("concrete_wall_007", "nor_gl", S))
    w = smooth(0.52, 0.72, rank(noise(S, S, 1.5, 51, 1, 40) + 0.25 * noise(S, S, 0.8, 52, 40, 600)))[..., None]
    ga, gb = ndi.gaussian_filter(grey(a), 300, mode="wrap"), ndi.gaussian_filter(grey(b), 300, mode="wrap")
    a = a / ga[..., None]; b = b / gb[..., None]; tint = np.array([0.292, 0.268, 0.228], F)       # an old warm grey, measured off weathered highway bridges
    c = (a / a.mean((0, 1)) * (1 - w) + b / b.mean((0, 1)) * w) ** 1.12 * tint
    n = an * (1 - w) + bn * w; return np.clip(c, 0.01, 0.8), n, np.clip(ar * 0.35 + 0.60, 0, 1)


def concrete():
    c, n, r = boards(); S = c.shape[0]; save("Concrete", "BC", srgb(c), 92); save("Concrete", "N", enc(blend(n, np.dstack([np.zeros((S, S, 2), F), np.ones((S, S), F)]), 1.25)), 92); save("Concrete", "ORM", np.stack([np.ones_like(r), r, np.zeros_like(r)], -1), 90)


def stain():
    """A concrete face as the rain left it: 8 m along (tiles), 4 m down from the wet edge (v = 0 at the top; does not tile)."""
    W, H = 4096, 2048; px = 512; y = np.arange(H, dtype=F)[:, None] / px; rg = np.random.default_rng(60)      # px texels a metre
    # Four scans, each brought to one tone, take over from each other in clouds that do not repeat within the 8 m.
    tone = np.array([0.292, 0.268, 0.228], F); col = np.zeros((H, W, 3), F); nor = np.zeros((H, W, 3), F); tot = np.zeros((H, W, 1), F)
    for k, (name, metres) in enumerate((("concrete_layers_02", 2.0), ("concrete_wall_007", 2.0), ("concrete_layers", 1.6), ("concrete_wall_008", 8 / 3))):
        S = int(metres * px); c = scan(name, "diff", S); n = dec(scan(name, "nor_gl", S)); g = ndi.gaussian_filter(grey(c), S / 7, mode="wrap")[..., None]; c = c / g; c = c / c.mean((0, 1)); dx, dy = rg.integers(0, S, 2); ix, iy = (np.arange(W) + dx) % S, (np.arange(H) + dy) % S
        w = np.exp(2.2 * noise(H, W, 1.3, 70 + k, 1, 30) + 0.5 * noise(H, W, 0.7, 80 + k, 30, 700) + (0.6, 0.3, 0.1, -0.7)[k])[..., None]; col += w * c[iy][:, ix]; nor += w * n[iy][:, ix]; tot += w
    col = (col / tot) ** 1.15 * tone * (1 + 0.09 * noise(H, W, 1.4, 66, 1, 16))[..., None]; nor = nor / tot
    yy, xx = np.arange(H)[:, None], np.arange(W)[None]; sway = 5.0 * noise(H, W, 1.6, 67, 1, 60, ay=2.0); at = lambda f: f[yy, (xx + sway).astype(int) % W]      # nothing runs down by the ruler

    def curtain(seed, start, reach, share, power=1.2, fine=0.42):
        """Water marks: a front that hangs lower where more water comes, made of filaments."""
        q = rank(noise(8, W, 0.85, seed, 1, 220)[0]); q2 = rank(noise(8, W, 0.45, seed + 1, 20, 900)[0]); on = smooth(1 - share, 1 - share * 0.35, q * 0.72 + q2 * 0.28); d = reach * (0.12 + 0.88 * on * (0.45 + 0.55 * q2)); t = (y - start) / np.maximum(d[None], 0.02)
        body = np.where(t >= 0, np.clip(1 - t, 0, 1) ** power, 0) * (smooth(0, 0.03, y - start) if start > 0 else 1.0) * (0.2 + 0.8 * on[None]); fil = noise(H, W, 0.45, seed + 2, 10, 1100, ay=45.0); blot = noise(H, W, 1.0, seed + 3, 4, 300, ay=1.6); return at(np.clip(body * (1 + fine * fil + 0.35 * blot), 0, 1))
    dark = curtain(100, 0.0, 1.9, 0.62); dark = 1 - (1 - dark * 0.95) * (1 - 0.7 * curtain(110, 0.0, 0.42, 0.95, 1.0)) * (1 - 0.6 * curtain(120, 0.9, 1.5, 0.22)); lime = np.maximum(curtain(130, 0.29, 0.55, 0.26, 1.6, 0.9), 0.85 * curtain(140, 1.55, 0.6, 0.14, 1.5, 0.9)); lime = np.maximum(lime, 0.8 * curtain(145, 0.0, 0.5, 0.10, 1.4, 0.8))
    rst = np.zeros((H, W), F)
    for i in range(11):                                          # a tie or a bar end near the face
        x0, y0, L, w = rg.uniform(0, W), rg.uniform(0.15, 3.6) * px, rg.lognormal(4.6, 0.5), rg.uniform(1.6, 5.0); dx = (xx + sway - x0 + W / 2) % W - W / 2; t = (yy - y0) / L; run = np.exp(-(dx / (w * (1.1 - 0.5 * np.clip(t, 0, 1)))) ** 2) * np.where(t >= 0, np.clip(1 - t, 0, 1) ** 1.3, 0); spot = np.exp(-((dx ** 2 + (yy - y0) ** 2) / (w * 1.3) ** 2)); rst = np.maximum(rst, np.maximum(run * rg.uniform(0.35, 0.75), spot * 0.9).astype(F))
    grain = 1 + 0.14 * noise(H, W, 0.4, 65, 100); dark = np.clip(dark * grain, 0, 0.94)[..., None]; lime = np.clip(lime * grain * 0.9, 0, 0.9)[..., None]; rst = np.clip(rst * grain, 0, 0.85)[..., None]
    col = col * (1 - 0.76 * dark * np.array([1.0, 1.0, 1.02], F)); col = col * (1 - 0.66 * lime) + 0.66 * lime * np.array([0.53, 0.51, 0.46], F); col = col * (1 - rst) + rst * col * np.array([0.95, 0.50, 0.24], F)
    crust = slope(ndi.gaussian_filter(lime[..., 0], 1.2) * 2.0, 1000 / px)
    save("ConcreteStain", "BC", srgb(col), 93); save("ConcreteStain", "N", enc(blend(nor, crust, 1.25, 1.0)), 92); save("ConcreteStain", "ORM", np.stack([np.ones((H, W), F), np.clip(0.90 - 0.08 * dark[..., 0] - 0.10 * lime[..., 0], 0, 1), np.zeros((H, W), F)], -1), 90)


def wood():
    """Grey, checked timber for posts and boards: the plank scan bleached. 2 m along v, nine boards across u."""
    S = 2048; c = scan("weathered_planks", "diff", S, PH); g = grey(c)[..., None]; c = (c * 0.55 + g * 0.45) * 3.5 * np.array([1.0, 0.98, 0.95], F); save("Wood", "BC", srgb(np.clip(c, 0, 0.7)), 93)
    save("Wood", "N", scan("weathered_planks", "nor_gl", S, PH), 93); r = scan("weathered_planks", "rough", S, PH); save("Wood", "ORM", np.stack([np.ones_like(r), np.clip(0.55 + 0.45 * r, 0, 1), np.zeros_like(r)], -1), 90)


ALL = {"paint": paint, "rust": rust, "galv": galv, "concrete": concrete, "stain": stain, "wood": wood}
if __name__ == "__main__":
    for k in sys.argv[1:] or ALL: ALL[k]()
