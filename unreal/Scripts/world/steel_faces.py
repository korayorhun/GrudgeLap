"""Draws the signs' faces (MUTCD drawings, letters in the OFL font Overpass) and ages them: two atlases with their normal and
roughness maps and a table of where each face lies. python -I steel_faces.py
textures/T_Steel_SignFace_*.jpg  4096 x 4096, 750 texels a metre: roadside signs, plaques, crossbuck and barricade boards
textures/T_Steel_GuideFace_*.jpg 4096 x 2048, 345 texels a metre: the overhead guide signs, with the button copy of the 1980s
textures/faces.json              name -> atlas, rectangle (u0, v0, u1, v1), size in metres, bullet marks (metres from the centre)"""
import json, math, os, site, sys
sys.path.append(site.getusersitepackages())
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from steel_textures import SRC, OUT, F, noise, rank, smooth, srgb, lin, slope, enc

FONT = os.path.join(SRC, "font", "Overpass[wght].ttf"); IN = 0.0254; SS = 3
YELLOW, BLACK, WHITE, GREEN, ORANGE, RED = (0.82, 0.41, 0.012), (0.012, 0.012, 0.013), (0.70, 0.70, 0.67), (0.006, 0.112, 0.056), (0.78, 0.155, 0.012), (0.42, 0.02, 0.018)
FADED = {YELLOW: (0.80, 0.55, 0.16), BLACK: (0.052, 0.051, 0.050), WHITE: (0.60, 0.59, 0.54), GREEN: (0.050, 0.175, 0.115), ORANGE: (0.76, 0.30, 0.11), RED: (0.48, 0.12, 0.10)}


class Art:
    """A face in metres, origin in its middle, y up; layers of flat ink over the sheeting."""
    def __init__(s, w, h, ground, px): s.w, s.h, s.px = w, h, px; s.W, s.H = round(w * px), round(h * px); s.layers = [(ground, None)]; s.k = px * SS; s.stroke = 1.0
    def mask(s): s.im = Image.new("L", (s.W * SS, s.H * SS), 0); s.d = ImageDraw.Draw(s.im); return s
    def p(s, x, y): return ((x + s.w / 2) * s.k, (s.h / 2 - y) * s.k)
    def done(s, ink): s.layers.append((ink, np.asarray(s.im.resize((s.W, s.H), Image.LANCZOS), F) / 255)); return s
    def poly(s, pts, ink): s.mask(); s.d.polygon([s.p(*q) for q in pts], fill=255); return s.done(ink)

    def border(s, inset, width, radius, ink):
        s.mask(); r = radius - inset; a, b = s.p(-s.w / 2 + inset, s.h / 2 - inset), s.p(s.w / 2 - inset, -s.h / 2 + inset); s.d.rounded_rectangle((*a, *b), r * s.k, fill=255)
        a, b = s.p(-s.w / 2 + inset + width, s.h / 2 - inset - width), s.p(s.w / 2 - inset - width, -s.h / 2 + inset + width); s.d.rounded_rectangle((*a, *b), max(r - width, 0) * s.k, fill=0); return s.done(ink)

    def text(s, t, cap, x, y, ink, weight=700, track=0.0, angle=0.0, squeeze=1.0):
        """Letters of cap height cap (metres) centred on (x, y)."""
        f = ImageFont.truetype(FONT, 400); f.set_variation_by_axes([weight]); b = f.getbbox("H"); H = b[3] - b[1]; adv = [f.getlength(c) + track * H for c in t]; W = int(sum(adv)) + 80; im = Image.new("L", (W, 560), 0); d = ImageDraw.Draw(im); q = 40.0
        for c, a in zip(t, adv): d.text((q, 60 - b[1]), c, font=f, fill=255); q += a
        bb = im.getbbox(); im = im.crop((bb[0], 60, bb[2], 60 + H)) if not set(t) & set("0123456789SCOQGJU") else im.crop((bb[0], 60 - 6, bb[2], 60 + H + 6)); k = cap * s.k / H; im = im.resize((max(1, round(im.width * k * squeeze)), max(1, round(im.height * k))), Image.LANCZOS)
        if angle: im = im.rotate(angle, Image.BICUBIC, expand=True)
        s.mask(); cx, cy = s.p(x, y); s.im.paste(im, (round(cx - im.width / 2), round(cy - im.height / 2))); return s.done(ink)

    def turned(s, deg):
        """The drawing turned: a diamond is stored as the square plate it is."""
        s.layers = [(c, None if m is None else np.clip(ndi.rotate(m, deg, reshape=False, order=1), 0, 1)) for c, m in s.layers]; return s


def curve_arrow(a, right, size):
    """W1-2: up, then off to one side by 45 degrees; the head as the MUTCD's. size: the diamond's side."""
    k = size / (30 * IN); u = IN * k; sw, s = 3.4 * u, 1 if right else -1; x0, y0, y1, R = -3.4 * u, -10.8 * u, -2.0 * u, 8.6 * u; pts = [(x0, y0), (x0, y1)] + [(x0 + R - R * math.cos(t), y1 + R * math.sin(t)) for t in np.linspace(0, math.pi / 4, 24)][1:]; d = np.array([math.sin(math.pi / 4), math.cos(math.pi / 4)]); e = np.array(pts[-1]) + d * 1.6 * u; pts.append(tuple(e))
    p = np.array(pts); t = np.gradient(p, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); n = np.stack([-t[:, 1], t[:, 0]], 1) * sw / 2; m = np.array([-d[1], d[0]]); tip = e + d * 7.0 * u; out = np.concatenate([p + n, [e + m * 5.3 * u, tip, e - m * 5.3 * u], (p - n)[::-1]]); out[:, 0] *= s; return a.poly([tuple(q) for q in out], BLACK)


def guide_arrow(a, x, y, size, deg, ink):
    """The guide signs' type A arrow, pointing up turned by deg to the right."""
    u = size / 20; P = np.array([(-1.9, -10), (1.9, -10), (1.9, 0.6), (6.6, -3.4), (6.6, 1.6), (0, 10), (-6.6, 1.6), (-6.6, -3.4), (-1.9, 0.6)]) * u; t = -math.radians(deg); c, s = math.cos(t), math.sin(t); return a.poly([(x + q[0] * c - q[1] * s, y + q[0] * s + q[1] * c) for q in P], ink)


def age(a, seed, fade=0.5, dirt=0.5, bullets=(), stickers=0, buttons=0.0, seams=0.0, stained=()):
    """Sun, rain, dust and people. Returns linear colour, height in millimetres, roughness, metal."""
    W, H, px = a.W, a.H, a.px; rg = np.random.default_rng(seed); X, Y = np.meshgrid((np.arange(W) + 0.5) / px - a.w / 2, a.h / 2 - (np.arange(H) + 0.5) / px); n = lambda b, s, lo, hi=None, ax=1.0, ay=1.0: noise(H, W, b, seed * 100 + s, lo, hi, ax, ay)
    f = np.clip(fade + 0.11 * n(1.3, 1, 1, 12) + 0.05 * n(0.7, 2, 10, 90) + 0.20 * fade * (Y / a.h), 0, 1)[..., None]; col = np.zeros((H, W, 3), F); height = np.zeros((H, W), F); rough = 0.44 + 0.16 * f[..., 0] + 0.02 * n(0.8, 3, 4); metal = np.zeros((H, W), F)
    for ink, m in a.layers:
        c = np.array(ink, F) * (1 - f) + np.array(FADED[ink], F) * f; m = np.ones((H, W, 1), F) if m is None else m[..., None]; col = col * (1 - m) + c * m
        if buttons and ink == WHITE and m.min() < 0.5 and m.max() > 0.5: height = np.maximum(height, ndi.gaussian_filter(m[..., 0], 0.8) * 1.6)
    if buttons:                                      # reflector buttons down the middle of every stroke, as the letters had them until the 1990s
        for ink, m in a.layers[2:]:
            if ink != WHITE or m.mean() > 0.6: continue
            dt = ndi.distance_transform_edt(m > 0.5); hw = 0.095 * 0.5 * px * a.stroke; ridge = ndi.gaussian_laplace(dt, 1.6); cand = np.argwhere((ridge < -0.13) & (dt > hw * 0.62)); cand = cand[np.lexsort((cand[:, 1], cand[:, 0]))]; pitch = buttons * px; keep = []
            grid = {}
            for q in cand:
                c = (int(q[0] // pitch), int(q[1] // pitch)); near = [r for i in (-1, 0, 1) for j in (-1, 0, 1) for r in grid.get((c[0] + i, c[1] + j), [])]
                if all((q[0] - r[0]) ** 2 + (q[1] - r[1]) ** 2 >= pitch ** 2 for r in near): grid.setdefault(c, []).append(q); keep.append(q)
            r = 0.29 * pitch; disc = np.zeros((H, W), F); R = int(r + 3); yy, xx = np.mgrid[-R:R + 1, -R:R + 1]; b = np.clip(r + 0.5 - np.hypot(yy, xx), 0, 1).astype(F)
            for q in keep:
                if rg.random() < 0.03: continue     # a button has dropped out here and there
                y0, x0 = q[0] - R, q[1] - R
                if y0 < 0 or x0 < 0 or y0 + 2 * R + 1 > H or x0 + 2 * R + 1 > W: continue
                disc[y0:y0 + 2 * R + 1, x0:x0 + 2 * R + 1] = np.maximum(disc[y0:y0 + 2 * R + 1, x0:x0 + 2 * R + 1], b)
            ring = np.clip(ndi.maximum_filter(disc, 3) - disc, 0, 1)[..., None]; col = col * (1 - 0.35 * disc[..., None]) * (1 - 0.5 * ring); height += disc * 1.2; rough = rough * (1 - 0.45 * disc)
    if seams:                                        # extruded planks, a foot high, bolted one over the other
        for k in np.arange(-a.h / 2 + seams, a.h / 2 - 0.02, seams): g = np.exp(-((Y - k) / 0.0022) ** 2); height -= g * 2.5; col *= (1 - 0.62 * g)[..., None]; col *= (1 - 0.10 * np.exp(-np.clip(k - Y, 0, None) / 0.05) * (Y < k))[..., None]
    # Dust film, heavier low down and in the corners, washed in runs from the top edge.
    run = np.clip(0.5 + 0.34 * n(0.5, 4, 6, 400, ay=26.0) + 0.2 * n(1.0, 5, 2, 40, ay=4.0), 0, 1) * np.clip(0.35 + 0.65 * (0.5 + Y / a.h), 0, 1); film = np.clip(0.30 + 0.16 * n(1.2, 6, 1, 30) + 0.10 * n(0.3, 7, 60), 0, 1); d = np.clip(dirt * (0.55 * film + 0.55 * run ** 1.6), 0, 0.8)[..., None]; col = col * (1 - 0.42 * d) + 0.42 * d * np.array([0.21, 0.17, 0.125], F); rough = np.clip(rough + 0.14 * d[..., 0], 0, 1)
    edge = np.minimum(a.w / 2 - np.abs(X), a.h / 2 - np.abs(Y)); e = smooth(0.012, 0.0, edge + 0.004 * n(0.8, 8, 20, 300))[..., None]; col = col * (1 - 0.45 * e) + 0.45 * e * np.array([0.30, 0.29, 0.26], F)
    for k in range(int(8 + 14 * dirt)):              # branches and gravel have been at it
        x0, y0, t, L = rg.uniform(-a.w / 2, a.w / 2), rg.uniform(-a.h / 2, a.h / 2), rg.normal(0.3, 0.5), rg.lognormal(-2.6, 0.7); u, v = (X - x0) * math.cos(t) + (Y - y0) * math.sin(t), -(X - x0) * math.sin(t) + (Y - y0) * math.cos(t); g = (np.exp(-((v + 0.02 * u * u / max(L, 0.02)) / 0.0011) ** 2) * (np.abs(u) < L / 2) * rg.uniform(0.15, 0.6))[..., None]; col = col * (1 - g) + g * np.array([0.42, 0.41, 0.38], F)
    for x0, y0 in stained: dx, dy = X - x0, y0 - Y; g = (np.exp(-(dx / (0.006 + 0.004 * np.sin(dy * 60) ** 2)) ** 2) * np.where(dy > 0, np.exp(-dy / rg.uniform(0.05, 0.16)), 0) * 0.55 + np.exp(-(dx ** 2 + dy ** 2) / 0.011 ** 2) * 0.6)[..., None]; col = col * (1 - g) + g * col * np.array([0.62, 0.34, 0.18], F)
    for k in range(stickers):                        # a sticker someone scraped off: its glue has caught the dust, shreds of paper are left
        x0, y0, w, h, t = rg.uniform(-a.w * 0.22, a.w * 0.22), rg.uniform(-a.h * 0.30, -a.h * 0.10), rg.uniform(0.045, 0.075), rg.uniform(0.028, 0.045), rg.normal(0, 0.15); u, v = (X - x0) * math.cos(t) + (Y - y0) * math.sin(t), -(X - x0) * math.sin(t) + (Y - y0) * math.cos(t); box = np.maximum(np.abs(u) / w, np.abs(v) / h); g = smooth(1.02, 0.97, box); shred = g * smooth(0.35, 0.6, n(0.9, 20 + k, 14, 160) * 0.5 + 0.25); g = g[..., None]; s = shred[..., None]
        col = col * (1 - 0.40 * g) + 0.40 * g * np.array([0.30, 0.27, 0.22], F); col = col * (1 - s) + s * np.array([0.62, 0.60, 0.55], F); height += shred * 0.25; rough = rough * (1 - s[..., 0]) + 0.85 * s[..., 0]
    marks = []
    for x0, y0, r in bullets:                        # the coat has burst off round each dent, the edge of it rusty or bright
        q = np.hypot(X - x0, Y - y0); jag = r * (1 + 0.30 * n(0.6, 30, 30, 500)); g = smooth(1.12, 0.92, q / (jag * 2.1))[..., None]; col = col * (1 - g) + g * np.array([0.36, 0.355, 0.34], F) * (0.75 + 0.25 * np.cos(q / r * 3)[..., None]); metal = np.maximum(metal, g[..., 0] * 0.8); rough = rough * (1 - g[..., 0]) + 0.42 * g[..., 0]; h = smooth(1.35, 0.6, q / (r * 2.6))[..., None] - g; h = np.clip(h, 0, 1); col = col * (1 - 0.55 * h) + 0.55 * h * np.array([0.17, 0.085, 0.045], F); marks.append((float(x0), float(y0), float(r)))
    height += 0.35 * n(1.8, 9, 1, 8) + 0.012 * n(0.3, 10, 40); return np.clip(col, 0.003, 0.95), height, np.clip(rough, 0.2, 1), metal, marks


def pack(items, W, H, pad=10):
    x = y = row = 0; at = {}
    for n, w, h in sorted(items, key=lambda i: -i[2]):
        if x + w + pad > W: x, y, row = 0, y + row, 0
        if y + h + pad > H: raise RuntimeError(f"atlas full at {n}")
        at[n] = (x + pad // 2, y + pad // 2); x += w + pad; row = max(row, h + pad)
    return at


def atlas(name, faces, W, H, table):
    at = pack([(k, a.W, a.H) for k, (a, _) in faces.items()], W, H); BC = np.full((H, W, 3), 0.25, F); N = np.zeros((H, W, 3), F); N[..., 2] = 1; R = np.zeros((H, W, 3), F); R[..., 1] = 0.6; R[..., 0] = 1
    for k, (a, opt) in faces.items():
        c, h, r, m, marks = age(a, **opt); x, y = at[k]; p = 4; w, q = a.W, a.H; ex = lambda z: np.pad(z, ((p, p), (p, p)) + ((0, 0),) * (z.ndim - 2), mode="edge"); s = (slice(y - p, y + q + p), slice(x - p, x + w + p)); nn = slope(np.pad(h, 1, mode="edge"), 1000 / a.px)[1:-1, 1:-1]
        BC[s] = ex(c); N[s] = ex(nn.astype(F)); R[s] = ex(np.stack([np.ones_like(r), r, m], -1).astype(F)); table[k] = {"atlas": name, "uv": [x / W, y / H, (x + w) / W, (y + q) / H], "size": [a.w, a.h], "bullets": marks}
    for kind, z in (("BC", srgb(BC)), ("N", enc(N)), ("ORM", R)):
        p = os.path.join(OUT, f"T_Steel_{name}_{kind}.jpg"); Image.fromarray((np.clip(z, 0, 1) * 255 + 0.5).astype(np.uint8)).save(p, quality=93, subsampling=0); print(os.path.basename(p), W, "x", H, os.path.getsize(p) // 1000, "kB", flush=True)


def roadside():
    P = 750; f = {}; D = 48 * IN; rb = 3.0 * IN
    def diamond(draw): a = Art(D, D, YELLOW, P); b = Art(D, D, YELLOW, P); draw(b); a.layers += [(c, m) for c, m in b.turned(45).layers[1:]]; return a.border(0.75 * IN, 1.25 * IN, rb, BLACK)
    f["curveR_a"] = diamond(lambda b: curve_arrow(b, True, D)), dict(seed=1, fade=0.42, dirt=0.55, bullets=[(-0.31, 0.17, 0.0055), (0.22, -0.36, 0.0045)], stained=[(-0.31, 0.17)])
    for i, (fd, dt, bl, st) in enumerate(((0.35, 0.5, [], 1), (0.62, 0.65, [(0.30, 0.28, 0.0055), (0.18, 0.39, 0.0055), (-0.12, -0.33, 0.004)], 0), (0.5, 0.75, [(-0.38, -0.12, 0.005)], 0), (0.28, 0.45, [], 0))): f[f"curveL_{'abcd'[i]}"] = diamond(lambda b: curve_arrow(b, False, D)), dict(seed=2 + i, fade=fd, dirt=dt, bullets=bl, stickers=st, stained=[(q[0], q[1]) for q in bl])
    for i, (fd, dt, bl) in enumerate(((0.48, 0.6, [(0.02, 0.33, 0.0055)]), (0.32, 0.5, []))): f[f"dip_{'ab'[i]}"] = diamond(lambda b: b.text("DIP", 11.5 * IN, 0, 0, BLACK, 700, 0.10)), dict(seed=10 + i, fade=fd, dirt=dt, bullets=bl, stained=[(q[0], q[1]) for q in bl])
    for i, (fd, dt, s) in enumerate(((0.4, 0.5, 0), (0.55, 0.65, 1), (0.3, 0.7, 0))): f[f"ninety_{'abc'[i]}"] = Art(30 * IN, 30 * IN, YELLOW, P).text("90", 13.0 * IN, 0, 4.0 * IN, BLACK, 700, 0.08).text("MPH", 6.0 * IN, 0, -8.2 * IN, BLACK, 700, 0.12).border(0.5 * IN, 0.75 * IN, 1.9 * IN, BLACK), dict(seed=20 + i, fade=fd, dirt=dt, stickers=s)
    for i, (fd, dt, bl, s) in enumerate(((0.35, 0.55, [(0.27, -0.42, 0.005)], 1), (0.6, 0.7, [], 0), (0.45, 0.5, [(-0.10, 0.50, 0.0055), (0.33, 0.1, 0.004), (0.29, 0.03, 0.0055)], 0))): f[f"limit_{'abc'[i]}"] = Art(36 * IN, 48 * IN, WHITE, P).text("SPEED", 6.4 * IN, 0, 16.6 * IN, BLACK, 700, 0.10).text("LIMIT", 6.4 * IN, 0, 7.6 * IN, BLACK, 700, 0.12).text("60", 16.5 * IN, 0, -10.2 * IN, BLACK, 700, 0.10).border(0.625 * IN, 0.875 * IN, 2.25 * IN, BLACK), dict(seed=30 + i, fade=fd, dirt=dt, bullets=bl, stickers=s, stained=[(q[0], q[1]) for q in bl])
    w, h = 30 * IN, 36 * IN; c = [(-11.5, 15.8), (1.0, 15.8), (12.6, 0), (1.0, -15.8), (-11.5, -15.8), (0.1, 0)]
    for i, (fd, dt, bl) in enumerate(((0.4, 0.55, []), (0.52, 0.7, [(0.2, 0.3, 0.005)]), (0.3, 0.6, []), (0.6, 0.6, [(-0.25, -0.05, 0.0055), (-0.2, 0.02, 0.0045)]))): f[f"chevron_{'abcd'[i]}"] = Art(w, h, YELLOW, P).poly([(x * IN, y * IN) for x, y in c], BLACK), dict(seed=40 + i, fade=fd, dirt=dt, bullets=bl, stained=[(q[0], q[1]) for q in bl])
    for i, (a, b) in enumerate((("RAIL", "ROAD"), ("CROSS", "ING"))):
        for j in range(2): f[f"buck{i}_{'ab'[j]}"] = Art(48 * IN, 9 * IN, WHITE, P).text(a, 4.9 * IN, -13.4 * IN, 0, BLACK, 700, 0.05, squeeze=0.82).text(b, 4.9 * IN, 13.4 * IN, 0, BLACK, 700, 0.05, squeeze=0.82).border(0.25 * IN, 0.5 * IN, 0.6 * IN, BLACK), dict(seed=50 + 2 * i + j, fade=0.45 + 0.2 * j, dirt=0.7)
    for i in range(5):                                # barricade boards: orange and white, six inches wide at 45 degrees
        a = Art(2.16, 0.203, WHITE, P); s = 6 * IN * math.sqrt(2)
        a.mask(); x = -2.16
        while x < 2.2: a.d.polygon([a.p(x, -0.11), a.p(x + s, -0.11), a.p(x + s + 0.22, 0.11), a.p(x + 0.22, 0.11)], fill=255); x += 2 * s
        a.done(ORANGE); f[f"stripe_{'abcde'[i]}"] = a, dict(seed=60 + i, fade=0.35 + 0.1 * i, dirt=0.75)
    for i, ink in enumerate((WHITE, YELLOW)): f[f"reflector_{'wa'[i]}"] = Art(0.10, 0.10, ink, P), dict(seed=70 + i, fade=0.3, dirt=0.4)
    f["back"] = Art(0.9, 0.35, WHITE, P), dict(seed=77, fade=0.9, dirt=1.0)
    return f


def guide():
    P = 345; f = {}; b = (0.0, 2.0 * IN, 9 * IN, WHITE); kw = dict(buttons=0.042, seams=12 * IN)
    for k, (word, deg) in enumerate((("SPEED", 0), ("STUNT", 45))):
        a = Art(5.18, 1.83, GREEN, P).border(*b).text(word, 0.50, -0.78, 0.40, WHITE, 800, 0.07).text("TRACK", 0.50, -0.78, -0.40, WHITE, 800, 0.07); f[word.lower()] = guide_arrow(a, 1.72, 0.0, 1.16, deg, WHITE), dict(seed=80 + k, fade=0.46 + 0.08 * k, dirt=0.62, **kw)
    f["checkpoint"] = Art(7.62, 1.22, GREEN, P).border(*b).text("CHECKPOINT", 0.62, 0, 0, WHITE, 800, 0.08), dict(seed=84, fade=0.58, dirt=0.7, **kw)
    f["checkpoint_b"] = Art(7.62, 1.22, GREEN, P).border(*b).text("CHECKPOINT", 0.62, 0, 0, WHITE, 800, 0.08), dict(seed=85, fade=0.42, dirt=0.6, **kw)
    f["start"] = Art(5.18, 1.52, GREEN, P).border(*b).text("START", 0.86, 0, 0, WHITE, 800, 0.10), dict(seed=86, fade=0.48, dirt=0.55, **kw)
    f["start_b"] = Art(5.18, 1.52, GREEN, P).border(*b).text("START", 0.86, 0, 0, WHITE, 800, 0.10), dict(seed=87, fade=0.60, dirt=0.7, **kw)
    return f


if __name__ == "__main__":
    t = {}; atlas("SignFace", roadside(), 4096, 4096, t); atlas("GuideFace", guide(), 4096, 2048, t); json.dump(t, open(os.path.join(OUT, "faces.json"), "w"), indent=1); print(len(t), "faces")
