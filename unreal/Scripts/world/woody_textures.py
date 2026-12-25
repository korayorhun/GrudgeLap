"""Bark textures of the woody plants, made from CC0 scans and one CC BY photograph of an aspen trunk (see woody_fetch.py).
Usage: python woody_textures.py [out folder]     needs numpy and Pillow (the system Python, not Blender's)

Each bark is a column: around the trunk it repeats; along the trunk (the lower edge of the picture is the foot) it has zones:
rough bark that repeats, one stretch that changes, smooth limb bark that repeats. woody_plants.BARKS holds the same numbers."""
import math, os, sys
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Woody")); SRC = os.path.join(HOME, "_src")


def lin(a): return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
def srgb(a): a = np.clip(a, 0, 1); return np.where(a <= 0.0031308, 12.92 * a, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055)
def load(p, mode="RGB"): return np.asarray(Image.open(os.path.join(SRC, p)).convert(mode), np.float32) / 255
def colour(p): return lin(load(p)).astype(np.float32)
def smooth(x, a, b): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def lum(a): return a @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def size(a, w, h):
    """Resampled picture of floats, channel by channel."""
    b = a[..., None] if a.ndim == 2 else a
    o = np.stack([np.asarray(Image.fromarray(b[..., c].astype(np.float32), "F").resize((w, h), Image.LANCZOS)) for c in range(b.shape[2])], -1)
    return o[..., 0] if a.ndim == 2 else o


def blur(a, r, wrap=True):
    """Gaussian blur, periodic, through the Fourier transform. r in pixels (one number or (rows, columns))."""
    ry, rx = r if isinstance(r, tuple) else (r, r); b = a[..., None] if a.ndim == 2 else a; h, w = b.shape[:2]; o = b
    if not wrap: o = np.pad(b, ((h // 2, h // 2), (w // 2, w // 2), (0, 0)), "reflect")
    H, W = o.shape[:2]; k = np.exp(-2 * math.pi ** 2 * ((np.fft.fftfreq(H)[:, None] * ry) ** 2 + (np.fft.rfftfreq(W)[None] * rx) ** 2))
    o = np.stack([np.fft.irfft2(np.fft.rfft2(o[..., c]) * k, s=(H, W)) for c in range(b.shape[2])], -1).astype(np.float32)
    if not wrap: o = o[h // 2:h // 2 + h, w // 2:w // 2 + w]
    return o[..., 0] if a.ndim == 2 else o


def field(h, w, r, seed):
    """Periodic smooth random field with mean 0 and deviation 1."""
    a = blur(np.random.default_rng(seed).standard_normal((h, w)).astype(np.float32), r); return (a - a.mean()) / a.std()


def tileable(maps, w, h, seed, across=True, along=True):
    """Makes pictures larger than (h, w) repeat: the extra margin is cross-faded over the other edge along a ragged line."""
    H, W = maps[0].shape[:2]; oy, ox = H - h, W - w; out = []
    fx = np.clip((np.arange(w)[None] / max(ox, 1)) + 0.22 * field(h, w, (14, 6), seed), 0, 1) if across and ox else np.ones((h, w)); fx = np.clip((fx - 0.5) * 3 + 0.5, 0, 1); fx[:, ox:] = 1
    fy = np.clip((np.arange(h)[:, None] / max(oy, 1)) + 0.22 * field(h, w, (6, 14), seed + 1), 0, 1) if along and oy else np.ones((h, w)); fy = np.clip((fy - 0.5) * 3 + 0.5, 0, 1); fy[oy:] = 1
    if ox: fx[:, 0] = 0
    if oy: fy[0] = 0
    for m in maps:
        a = m[:, :w].copy(); f = fx[..., None] if m.ndim == 3 else fx; g = fy[..., None] if m.ndim == 3 else fy
        if ox and across: a[:, :ox] = a[:, :ox] * np.concatenate([f, np.ones_like(f[:oy])])[:H, :ox] + m[:, w:w + ox] * (1 - np.concatenate([f, np.ones_like(f[:oy])])[:H, :ox]) if oy else a[:, :ox] * f[:, :ox] + m[:, w:w + ox] * (1 - f[:, :ox])
        b = a[:h].copy()
        if oy and along: b[:oy] = b[:oy] * g[:oy] + a[h:h + oy] * (1 - g[:oy])
        out.append(b)
    return out


def normal_of(height, strength, wrap=True):
    """OpenGL normal map (0..1) of a height picture; strength = pixels of height for the value 1."""
    p = np.pad(height, 1, "wrap" if wrap else "edge") * strength; dx = (p[1:-1, 2:] - p[1:-1, :-2]) / 2; dy = (p[2:, 1:-1] - p[:-2, 1:-1]) / 2
    n = np.stack([-dx, dy, np.ones_like(dx)], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)


def add_normals(a, b): n = np.stack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * b[..., 2]], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)
def unpack(n): v = n * 2 - 1; return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)
def tilt(n, k): v = n * np.array([k, k, 1.0], np.float32); return v / np.linalg.norm(v, axis=-1, keepdims=True)
def recolour(a, mean, keep=1.0, sat=1.0):
    """Shifts a linear picture to a given mean colour; keep: contrast; sat: how much of the picture's own colour stays."""
    g = lum(a)[..., None]; b = g + (a - g) * sat; b = b / b.mean((0, 1)); return np.maximum(1 + (b - 1) * keep, 0.02) * np.array(mean, np.float32)


def save(out, name, col, nor, rough, ao):
    os.makedirs(out, exist_ok=True); I = lambda a: Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8))
    I(srgb(col)).save(os.path.join(out, f"{name}_basecolor.jpg"), quality=92, subsampling=0); I(nor * 0.5 + 0.5).save(os.path.join(out, f"{name}_normal.jpg"), quality=94, subsampling=0)
    I(np.stack([ao, rough, np.zeros_like(ao)], -1)).save(os.path.join(out, f"{name}_orm.jpg"), quality=92, subsampling=0)
    print(name, col.shape[1::-1], "mean albedo", col.mean((0, 1)).round(3), "roughness", float(rough.mean().round(2)), flush=True)


# ------------------------------------------------------------------------------------------------------------------------ the barks

def sage(out):
    """Shredding strips of bark: a piece of the willow scan where the bark hangs in ribbons, laid 13 cm wide round a stem."""
    n = "bark_willow_02/bark_willow_02_"; box = (slice(860, 1760), slice(130, 1030)); c = colour(n + "diff_2k.jpg")[box]; h = load(n + "disp_2k.jpg", "L")[box]; nn = load(n + "nor_gl_2k.jpg")[box]; ao = load(n + "ao_2k.jpg", "L")[box]; r = load(n + "rough_2k.jpg", "L")[box]
    c, h, nn, ao, r = tileable([c, h, nn, ao, r], 768, 768, 3); c, h, nn, ao, r = (size(a, 1024, 1024) for a in (c, h, nn, ao, r))
    c = recolour(c, (0.215, 0.180, 0.150), 1.25, 0.8) * (0.55 + 0.45 * ao[..., None]); save(out, "bark_sage", c, tilt(unpack(nn), 1.5), np.clip(r, 0.75, 1), ao)


def cottonwood(out):
    """Rough: deep furrows (2048 rows); change (1024); smooth: pale limb bark (1024). 1024 columns are 0.55 m of trunk."""
    a = "Bark001/Bark001_2K-JPG_"; c = colour(a + "Color.jpg"); h = load(a + "Displacement.jpg", "L"); n = unpack(load(a + "NormalGL.jpg")); r = load(a + "Roughness.jpg", "L")
    n = add_normals(tilt(n, 0.7), normal_of(blur(h, 2.2), 14)); c = recolour(c, (0.190, 0.168, 0.142), 1.0, 0.45); ao = np.clip(blur(h, 2.0) * 1.5 - 0.35 + 0.3 * (h - blur(h, 24)), 0.12, 1)
    b = "Bark010/Bark010_2K-JPG_"; c2 = size(colour(b + "Color.jpg"), 1024, 1024); h2 = size(load(b + "Displacement.jpg", "L"), 1024, 1024); n2 = unpack(size(load(b + "NormalGL.jpg"), 1024, 1024)); r2 = size(load(b + "Roughness.jpg", "L"), 1024, 1024)
    c2 = recolour(c2, (0.345, 0.325, 0.270), 0.9, 0.35)
    # dark lenticels and short cracks across the limb bark
    crack = smooth(field(1024, 1024, (2.0, 9), 21) + 0.5 * field(1024, 1024, 60, 22), 2.0, 2.7); c2 = c2 * (1 - 0.65 * crack[..., None]); h2 = h2 - 0.25 * crack; n2 = add_normals(n2, normal_of(-crack, 3))
    H = 4096; col = np.empty((H, 1024, 3), np.float32); nor = np.empty_like(col); hei = np.empty((H, 1024), np.float32); rou = np.empty_like(hei); occ = np.empty_like(hei)
    # rows from the foot (bottom) up: rough 0..2048, change ..3072, smooth ..4096
    R = lambda m, o: np.roll(m, o, 0)
    col[2048:], nor[2048:], hei[2048:], rou[2048:], occ[2048:] = c, n, h, r, ao; col[:1024], nor[:1024], hei[:1024], rou[:1024], occ[:1024] = c2, n2, h2 * 0.25 + 0.6, r2, 0.9 + 0.1 * h2
    up = np.arange(1024)[::-1] / 1023.0; m = smooth(up[:, None] + 0.16 * field(1024, 1024, (90, 26), 5) + 0.28 * (h[1024:2048] - 0.75), 0.36, 0.62)   # 0 rough, 1 smooth; furrows reach up furthest
    m[-1] = 0; m[0] = 1; M = m[..., None]; e = slice(1024, 2048)
    col[e] = c[1024:2048] * (1 - M) + c2 * M; v = n[1024:2048] * (1 - M) + n2 * M; nor[e] = v / np.linalg.norm(v, axis=-1, keepdims=True); hei[e] = h[1024:2048] * (1 - m) + (h2 * 0.25 + 0.6) * m; rou[e] = r[1024:2048] * (1 - m) + r2 * m; occ[e] = ao[1024:2048] * (1 - m) + 0.95 * m
    col *= (0.45 + 0.55 * occ[..., None]); save(out, "bark_cottonwood", col, tilt(nor, 1.15), np.clip(rou, 0.7, 1), occ)
    Image.fromarray((np.clip(size(hei, 512, 2048), 0, 1) * 255).astype(np.uint8)).save(os.path.join(SRC, "relief_cottonwood.png"))


# Trunk outlines in the photographs (row: left, right) and the rows worth using.
TRUNKS = {
    "224425964": (((200, 622, 900), (500, 615, 891), (800, 605, 886), (1020, 599, 882), (1124, 595, 884), (1324, 587, 877), (1524, 570, 867), (1724, 556, 856), (1874, 547, 852), (2044, 535, 845)), (150, 2040)),
    "214736902": (((0, 436, 1440), (300, 436, 1455), (650, 440, 1455), (1000, 436, 1480), (1365, 432, 1485)), (10, 1355)),
    "18810795": (((0, 222, 1262), (400, 222, 1270), (700, 185, 1312), (900, 180, 1342), (1000, 188, 1340), (1200, 215, 1328), (1600, 258, 1282), (2048, 252, 1262)), (930, 2040)),
    "290103721": (((0, 666, 1254), (400, 700, 1264), (800, 714, 1280), (1200, 730, 1280), (1536, 744, 1274)), (6, 1530)),
}


def unroll(number, rows, flip, D, half=62):
    """The front of a photographed trunk laid flat, at D pixels of trunk diameter, its lighting divided out: colour relative to clean bark."""
    im = lin(np.asarray(Image.open(os.path.join(SRC, "aspen_photos", number + ".jpg")).convert("RGB"), np.float32) / 255); edge = np.array(TRUNKS[number][0], float); y0, y1 = rows
    dia = np.mean(np.interp(np.linspace(y0, y1, 9), edge[:, 0], edge[:, 2] - edge[:, 1])); k = D / dia; h = int((y1 - y0) * k); w = int(math.radians(2 * half) * D / 2)
    y = y0 + (np.arange(h) + 0.5) / k; l = np.interp(y, edge[:, 0], edge[:, 1]); r = np.interp(y, edge[:, 0], edge[:, 2]); a = np.radians(np.linspace(-half, half, w)); x = (l + r)[:, None] / 2 + (r - l)[:, None] / 2 * np.sin(a)[None]
    soft = max(1.0 / k / 2.2, 0.3); im = blur(im, soft, wrap=False); yy = np.broadcast_to(y[:, None], x.shape); xi = np.clip(x.astype(int), 0, im.shape[1] - 2); yi = np.clip(yy.astype(int), 0, im.shape[0] - 2); fx = (x - xi)[..., None]; fy = (yy - yi)[..., None]
    s = (im[yi, xi] * (1 - fx) + im[yi, xi + 1] * fx) * (1 - fy) + (im[yi + 1, xi] * (1 - fx) + im[yi + 1, xi + 1] * fx) * fy
    if flip: s = s[:, ::-1]
    g = lum(s); bright = blur(g, (50, 22), wrap=False); m = (g > 0.86 * bright).astype(np.float32); m = m * (g > 0.7 * (blur(g * m, (70, 26), wrap=False) / (blur(m, (70, 26), wrap=False) + 1e-3)))
    bg = blur(s * m[..., None], (60, 18), wrap=False) / (blur(m, (60, 18), wrap=False) + 1e-3)[..., None]
    return np.clip(s / np.maximum(bg, 1e-4), 0.01, 1.6)


def aspen(out):
    """change (1024 rows from the foot): black furrowed foot bark giving way; smooth (3072 rows): cream bark with its eyes. 1024 columns
    are one turn of the trunk, 0.8 m on a trunk of 26 cm."""
    W, H = 1024, 3072; D = W / math.pi; acc = np.zeros((H, W, 3), np.float32); wgt = np.full((H, W, 1), 1e-3, np.float32)
    dash = smooth(field(H, W, (0.8, 5.5), 31) + 0.7 * field(H, W, (3, 40), 32), 1.9, 2.6); ring = field(H, W, (1.4, 60), 33); under = np.clip(1 - 0.55 * dash + 0.045 * ring, 0.05, 1.3)[..., None] * np.ones(3, np.float32); acc += under * 1e-3
    lay = (("224425964", (150, 2040), False, 128, 330), ("290103721", (6, 1530), True, 120, 2480), ("290103721", (6, 1530), False, 384, 60), ("214736902", (10, 1355), False, 392, 960), ("18810795", (930, 2040), False, 384, 1330), ("224425964", (150, 1130), True, 380, 1640), ("224425964", (300, 900), False, 384, 2760),
           ("224425964", (560, 2040), True, 640, 640), ("18810795", (930, 2040), True, 636, 2280), ("290103721", (420, 1530), True, 640, 2560), ("224425964", (900, 1300), False, 640, 230), ("18810795", (930, 2040), False, 900, 30), ("224425964", (150, 1500), False, 896, 340), ("290103721", (6, 1530), False, 890, 1840), ("214736902", (10, 1355), False, 900, 2700))
    for i, (num, rows, flip, cx, y) in enumerate(lay):
        s = unroll(num, rows, flip, D); h, w = s.shape[:2]; n1 = field(max(h, 64), 64, (12, 4), 40 + i)[:h, :1]; n2 = field(64, max(w, 64), (4, 12), 70 + i)[:1, :w]
        ex = np.minimum(np.arange(w), np.arange(w)[::-1])[None] + 9 * n1; ey = np.minimum(np.arange(h), np.arange(h)[::-1])[:, None] + 9 * n2; a = (smooth(ex, 6, 52) * smooth(ey, 4, 46))[..., None] ** 1.5 + 1e-5
        r = (np.arange(h) + y) % H; c = (np.arange(w) + cx - w // 2) % W; acc[np.ix_(r, c)] += s * a; wgt[np.ix_(r, c)] += a
    rel = acc / wgt; g = lum(rel); dark = smooth(-g, -0.80, -0.45)
    n = field(H, W, (220, 120), 51); tone = np.array([0.560, 0.545, 0.455]) * (1 + 0.10 * n[..., None]) + np.array([-0.05, -0.015, -0.075]) * smooth(field(H, W, (160, 70), 52), 0.0, 1.8)[..., None]
    rel = np.where(rel < 1, rel ** 1.12, rel); smo = tone * rel; hei = 0.5 + 0.22 * (blur(g, 1.0) - 1) + 0.30 * (blur(dark, 9) - 0.6 * blur(dark, 2.5)) + 0.02 * ring * (1 - dark)
    # the foot: furrowed bark, nearly black
    b = "Bark001/Bark001_2K-JPG_"; fc = recolour(colour(b + "Color.jpg")[:1024], (0.085, 0.078, 0.070), 1.25, 0.35); fh = load(b + "Displacement.jpg", "L")[:1024]; fn = unpack(load(b + "NormalGL.jpg"))[:1024]
    fc = fc * (0.35 + 0.65 * np.clip(blur(fh, 2) * 1.4 - 0.3, 0, 1))[..., None]; up = np.arange(1024)[::-1] / 1023.0
    m = smooth(-(up[:, None] + 0.20 * field(1024, W, (70, 34), 61) + 0.10 * field(1024, W, (16, 9), 62) + 0.16 * (0.75 - fh)), -0.475, -0.425) * smooth(-up[:, None], -0.93, -0.80)      # 1 dark foot, 0 smooth
    base_c, base_h, base_d = smo[:1024], hei[:1024], dark[:1024]; M = m[..., None]; rim = np.clip(blur(m, 5) - m, 0, 1)[..., None]
    col = np.concatenate([smo, base_c * (1 - M) * (1 - 0.5 * rim) + fc * M]); height = np.concatenate([hei, base_h * (1 - m) + (0.55 + 0.5 * (fh - 0.5)) * m]); D2 = np.concatenate([dark, np.maximum(base_d * (1 - m), m)])
    nor = normal_of(height, 9.0); nor[H:] = add_normals(nor[H:], tilt(fn, 1.0) * M + np.array([0, 0, 1.0]) * (1 - M)); fine = normal_of(np.concatenate([g, g[:1024]]), 0.8); nor = add_normals(nor, fine)
    rough = 0.62 + 0.28 * D2 + 0.03 * np.concatenate([n, n[:1024]]); occ = np.clip(1 - 0.35 * D2 + 0.5 * (height - blur(height, 12)), 0.3, 1)
    save(out, "bark_aspen", col.astype(np.float32), nor, np.clip(rough, 0.5, 1), occ)
    Image.fromarray((np.clip(size(height, 512, 2048), 0, 1) * 255).astype(np.uint8)).save(os.path.join(SRC, "relief_aspen.png"))


def deadwood(out):
    """Grey, cracked, barkless wood: half a metre around, two metres along, put together from four differently shifted and mirrored
    pieces of the half-metre scan, so that a log does not show the same crack every half metre."""
    n = "rough_wood/rough_wood_"; f = lambda a: size(a, 1024, 1024); c = f(colour(n + "diff_2k.jpg")); ao = f(load(n + "ao_2k.jpg", "L")); r = f(load(n + "rough_2k.jpg", "L")); nn = unpack(f(load(n + "nor_gl_2k.jpg"))); h = f(load(n + "disp_2k.jpg", "L"))
    H, W = 4096, 1024; rows = np.arange(H); C = np.zeros((H, W, 3), np.float32); N = np.zeros_like(C); G = np.zeros((H, W, 3), np.float32); S = np.zeros((H, W, 1), np.float32)
    for k, (dx, dy, mx, my) in enumerate(((0, 0, 1, 1), (370, 610, -1, 1), (720, 250, 1, -1), (150, 840, -1, -1))):
        def turn(m): return np.roll(m[::my, ::mx], (dy, dx), (0, 1))[rows % 1024]
        m3 = np.array([mx, my, 1.0], np.float32); far = np.abs((rows[:, None] - (k * 1024 + 512) + 2048) % 4096 - 2048 + 95 * field(H, W, (70, 12), 80 + k)); hk = turn(h); w = (np.clip(1 - (far - 512 + 110) / 220, 0, 1) * np.exp(7 * hk))[..., None].astype(np.float32) + 1e-9
        C += w * turn(c); N += w * turn(nn) * m3; G += w * np.stack([turn(ao), turn(r), hk], -1); S += w
    C /= S; G /= S; N /= np.linalg.norm(N, axis=-1, keepdims=True); ao, r, h = G[..., 0], G[..., 1], G[..., 2]
    C = recolour(C, (0.262, 0.243, 0.215), 1.1, 0.5) * (0.6 + 0.4 * ao[..., None]) * (1 + 0.07 * field(H, W, (340, 110), 90)[..., None]); save(out, "deadwood", C, tilt(N, 1.2), np.clip(r, 0.7, 1), ao)
    Image.fromarray((np.clip(size(h, 512, 2048), 0, 1) * 255).astype(np.uint8)).save(os.path.join(SRC, "relief_deadwood.png"))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HOME, "textures"); which = sys.argv[2:] or ["sage", "cottonwood", "deadwood", "aspen"]
    for w in which: globals()[w](out)
