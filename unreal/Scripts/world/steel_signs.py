"""The road signs and gantries: python steel_signs.py [name ...]. Every mesh stands with its foot at the origin, y up, its face
towards +z (against the traffic it speaks to) and the driver's right towards +x, as the nodes it replaces."""
import json, math, os, sys
import numpy as np
from steel_kit import *

FACES = json.load(open(os.path.join(OUT, "textures", "faces.json"))); IN = 0.0254
ALU, ZINC, OLD_ZINC, TIMBER, GREENPOST = (0.95, 0.95, 0.94), (1.0, 1.0, 1.0), (0.80, 0.79, 0.76), (0.92, 0.90, 0.86), (0.055, 0.085, 0.050)
# A bank of earth for the occlusion only: what stands in the ground has a dark foot.
GROUND = (np.array([(-9, 0, -9), (9, 0, -9), (9, 0, 9), (-9, 0, 9)], float), np.array([(0, 2, 1), (0, 3, 2)]))


def sheet(w, h, radius, step, bullets=(), round_=True):
    """A plate's middle surface as triangles: a grid inside a rounded rectangle, finer round each bullet, holes where one went through."""
    from scipy.spatial import Delaunay
    out = []; r = min(radius, w / 2, h / 2)
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        a = np.radians(a0 + np.linspace(0, 90, 7)); out.append(np.stack([cx + r * np.cos(a), cy + r * np.sin(a)], 1))
    c = np.concatenate(out); ring = []
    for i in range(len(c)): a, b = c[i], c[(i + 1) % len(c)]; m = max(1, int(np.linalg.norm(b - a) / step)); ring.append(a + (b - a) * (np.arange(m) / m)[:, None])
    ring = np.concatenate(ring); nx, ny = max(1, int(w / step)), max(1, int(h / step)); g = np.stack(np.meshgrid(np.linspace(-w / 2, w / 2, nx + 1)[1:-1], np.linspace(-h / 2, h / 2, ny + 1)[1:-1]), -1).reshape(-1, 2)
    q = np.abs(g) - np.array([w / 2 - r, h / 2 - r]); d = np.hypot(*np.maximum(q, 0).T) + np.minimum(q.max(1), 0) - r; g = g[d < -0.35 * step]; pts = [ring]; rims = []; rg = np.random.default_rng(int(abs(w * 1e4) + len(bullets) * 7))
    for x, y, br in bullets:
        g = g[np.hypot(g[:, 0] - x, g[:, 1] - y) > br * 6.2]; a = np.linspace(0, 2 * np.pi, 13)[:-1]; j = 1 + rg.uniform(-0.22, 0.28, 12)
        for k, f in enumerate((1.0, 1.45, 2.1, 3.2, 5.0)): rr = br * f * (j if k == 0 else 1 + (j - 1) * 0.4 if k == 1 else 1); pts.append(np.stack([x + rr * np.cos(a + 0.13 * k), y + rr * np.sin(a + 0.13 * k)], 1))
        rims.append((x, y, br * j.min()))
        if br < 0.0048: pts.append(np.array([[x, y]]))
    P = np.concatenate(pts + [g]); T = Delaunay(P).simplices; m = P[T].mean(1); keep = np.ones(len(T), bool)
    for (x, y, br), (_, _, rr) in zip(bullets, rims):
        if br >= 0.0048: keep &= np.hypot(m[:, 0] - x, m[:, 1] - y) > rr * 0.93
    s = P[T[:, 1]] - P[T[:, 0]]; t = P[T[:, 2]] - P[T[:, 0]]; keep &= np.abs(s[:, 0] * t[:, 1] - s[:, 1] * t[:, 0]) > 1e-9; return P, T[keep], len(ring)


def blank(asset, face, o=(0, 0, 0), turn=0.0, radius=0.04, step=0.03, bend=None, mat="W_Steel_SignFace", thick=0.003, back=ALU, seed=0, tint=(1, 1, 1)):
    """A sign's plate: printed in front, bare aluminium behind, dented where it was shot. turn: degrees clockwise. bend(x, y) -> dz."""
    t = FACES[face]; mat = "W_Steel_WayFace" if t["atlas"] == "WayFace" else mat; w, h = t["size"]; P, T, k = sheet(w, h, radius, step, t["bullets"]); u0, v0, u1, v1 = t["uv"]; z = 0.0012 * fbm(np.c_[P * 1.6, np.full(len(P), seed * 3.1)], 2, seed)
    if bend: z = z + bend(P[:, 0], P[:, 1])
    for x, y, r in t["bullets"]: q = np.hypot(P[:, 0] - x, P[:, 1] - y); z = z - (0.0025 if r < 0.0048 else 0.0045) * np.exp(-(q / (r * 2.4)) ** 2)
    a, b, c = (np.c_[P, z][T[:, i]] for i in range(3)); fn = np.cross(b - a, c - a); fn[fn[:, 2] < 0] *= -1; n = np.zeros((len(P), 3))
    for i in range(3): np.add.at(n, T[:, i], fn)
    n = unit(n); uv = np.c_[u0 + (P[:, 0] + w / 2) / w * (u1 - u0), v0 + (h / 2 - P[:, 1]) / h * (v1 - v0)]; ang = -math.radians(turn); X = np.array([math.cos(ang), math.sin(ang), 0]); Y = np.array([-math.sin(ang), math.cos(ang), 0]); V = np.c_[P, z]; M = np.array([X, Y, [0, 0, 1.0]]); o = np.asarray(o, float)
    asset.add(Part(V @ M + o, n @ M, uv, T), mat, tint, keep=True, flat=True); B = V - np.array([0, 0, thick]); asset.add(Part(B @ M + o, -n @ M, P, T), "W_Steel_Galv", back, 0.0)
    i = np.arange(k); j = (i + 1) % k; e = unit(np.c_[P[:k], np.zeros(k)] - np.array([0, 0, 0])); asset.add(Part(np.concatenate([V[:k], B[:k]]) @ M + o, np.concatenate([e, e]) @ M, np.r_[P[:k], P[:k] + 0.003], np.concatenate([np.stack([i, j, j + k], 1), np.stack([i, j + k, i + k], 1)])), "W_Steel_Galv", back); return M


# ---- posts --------------------------------------------------------------------------------------------------------------------
def _cell(w, pitch, r, t):
    """One hole's stretch of a tube's face: x across, y along, z out; the hole's wall included."""
    a = np.arange(8) * np.pi / 4 + np.pi / 8; c = np.stack([np.cos(a), np.sin(a)], 1) * r; o = np.array([(w / 2, pitch / 2), (-w / 2, pitch / 2), (-w / 2, -pitch / 2), (w / 2, -pitch / 2)]); P = np.concatenate([c, o]); T = []
    for q in range(4): k = 2 * q; T += [(8 + q, k, k + 1), (8 + q, k + 1, (k + 2) % 8), (8 + q, (k + 2) % 8, 8 + (q + 1) % 4)]
    v = np.c_[P, np.zeros(12)]; n = np.tile([0, 0, 1.0], (12, 1)); W, WN, WT = [], [], []
    for q in range(8): i, j = c[q], c[(q + 1) % 8]; m = -unit(i + j); b = len(W); W += [(*i, 0), (*j, 0), (*j, -t), (*i, -t)]; WN += [(*m, 0)] * 4; WT += [(12 + b, 13 + b, 14 + b), (12 + b, 14 + b, 15 + b)]
    return Part(np.concatenate([v, W]), np.concatenate([n, WN]), np.concatenate([P, np.array(W)[:, :2]]), np.array(T + WT), np.r_[np.full(8, 0.5), np.zeros(4), np.full(32, 0.6)])


def perforated(asset, x, z, y0, y1, s=0.0635, tint=OLD_ZINC, wear=0.02):
    """Square sign post of 12-gauge steel, 7/16 inch holes an inch apart on all four sides."""
    p, r = 0.0254, 0.0056; m = int((y1 - y0) / p); cell = _cell(s - 0.010, p, r, 0.0027); y = y0 + (np.arange(m) + 0.5) * p; parts = []
    for k in range(4):
        a = k * math.pi / 2; d = np.array([math.sin(a), 0, math.cos(a)]); X = np.array([math.cos(a), 0, -math.sin(a)]); O = np.stack([np.full(m, x), y, np.full(m, z)], 1) + d * s / 2; q = instances(cell, O, d, X); q.uv = np.c_[(q.v - np.array([x, 0, z])) @ X + k * s, q.v[:, 1]]; parts.append(q)
        t = np.linspace(0, math.pi / 2, 4); c = 0.005; ring = np.array([(X * (s / 2 - c + c * math.cos(q)) + d * (s / 2 - c + c * math.sin(q))) for q in t]); nr = np.array([X * math.cos(q) + d * math.sin(q) for q in t]); ys = np.linspace(y0, y0 + m * p, max(2, int((y1 - y0) / 0.05))); v = ring[None] + np.stack([np.full(len(ys), x), ys, np.full(len(ys), z)], 1)[:, None]; i = (np.arange(len(ys) - 1)[:, None] * 4 + np.arange(3)).ravel(); parts.append(Part(v, np.broadcast_to(nr, v.shape), np.stack(np.broadcast_arrays(np.arange(4) * 0.003 + k * s, ys[:, None]), -1), np.concatenate([np.stack([i, i + 1, i + 5], 1), np.stack([i, i + 5, i + 4], 1)]), np.ones(v.shape[:2])))
    asset.add(join(parts), "W_Steel_Galv", tint, wear); asset.add(beam(rhs(s - 0.007, s - 0.007, 0.004), (x, y0, z), (x, y1 - 0.003, z), step=0.4), "W_Steel_Galv", (0.10, 0.09, 0.08), vary=0); return y0 + m * p


def channel_post(asset, x, z, y0, y1, tint=OLD_ZINC, wear=0.05, holes=True):
    """Flanged-channel post, the rib-backed U the county crews drive: its web in front, open to the back."""
    w, d, t = 0.076, 0.036, 0.0035; mid = np.array([(-w / 2, d), (-w / 2 + 0.016, d), (-0.017, 0), (0.017, 0), (w / 2 - 0.016, d), (w / 2, d)]); g = np.gradient(mid, axis=0); nn = unit(np.stack([-g[:, 1], g[:, 0]], 1))
    asset.add(beam(polygon(np.concatenate([mid, (mid + nn * t)[::-1]]), 0.0006, None, None, 0.004), (x, y0, z), (x, y1, z), step=0.05, xdir=(1, 0, 0)), "W_Steel_Galv", tint, wear)
    if holes: ys = np.arange(y0 + 0.05, y1 - 0.02, 0.0508); asset.add(instances(lathe([(0.0048, 0.0), (0.0, 0.0)], 8), np.stack([np.full(len(ys), x), ys, np.full(len(ys), z + 0.0006)], 1), (0, 0, 1)), "W_Steel_Galv", (0.05, 0.045, 0.04), 0, 0)


def timber(w, h, length, seed, step=0.05, ease=0.004, sub=3, crook=0.004):
    """A sawn timber along y from 0: each face lies within one board of the plank scan, ends show darker grain; slightly crooked."""
    rg = np.random.default_rng(seed); parts = []; ny = max(2, int(length / step)); ys = np.linspace(0, length, ny + 1); v0 = rg.uniform(0, 2)
    for k in range(4):
        a = k * math.pi / 2; d = np.array([math.sin(a), 0, math.cos(a)]); X = np.array([math.cos(a), 0, -math.sin(a)]); W, D = (w, h) if k % 2 == 0 else (h, w); xs = np.r_[-W / 2 + ease, np.linspace(-W / 2 + ease, W / 2 - ease, sub + 2)[1:-1], W / 2 - ease]; b = rg.integers(8); u0 = 0.121 + b * 0.2230 + 0.012 + rg.uniform(0, max(0.0, 0.196 - W))
        v = xs[None, :, None] * X + d * (D / 2) + ys[:, None, None] * UP; m = len(xs); i = (np.arange(ny)[:, None] * m + np.arange(m - 1)).ravel(); e = np.tile(np.r_[1, np.zeros(m - 2), 1], (ny + 1, 1)); parts.append(Part(v, np.broadcast_to(d, v.shape), np.stack(np.broadcast_arrays(u0 + xs + W / 2, ys[:, None] + v0), -1), np.concatenate([np.stack([i, i + 1, i + m + 1], 1), np.stack([i, i + m + 1, i + m], 1)]), e))
        c0, c1 = X * (W / 2 - ease) + d * (D / 2), X * (W / 2) + d * (D / 2 - ease); v = np.stack([c0 + ys[:, None] * UP, c1 + ys[:, None] * UP], 1); i = np.arange(ny) * 2; parts.append(Part(v, np.broadcast_to(np.stack([d, X]), v.shape), np.stack(np.broadcast_arrays(u0 + W + np.array([0, 0.003]), ys[:, None] + v0), -1), np.concatenate([np.stack([i, i + 1, i + 3], 1), np.stack([i, i + 3, i + 2], 1)]), np.ones(v.shape[:2])))
    for y, s in ((0, -1), (length, 1)): v = np.array([(-w / 2, y, -h / 2), (w / 2, y, -h / 2), (w / 2, y, h / 2), (-w / 2, y, h / 2)]) * np.array([0.985, 1, 0.985]); parts.append(Part(v, [(0, s, 0)] * 4, np.array([(0, 0), (w, 0), (w, h * 0.12), (0, h * 0.12)]) + (0.14 + rg.integers(8) * 0.223, rg.uniform(0, 2)), [(0, 1, 2), (0, 2, 3)], [0.5] * 4))
    p = join(parts); t = p.v[:, 1] / length; p.v[:, 0] += crook * np.sin(t * 2.6 + rg.uniform(0, 6)) * t; p.v[:, 2] += crook * np.sin(t * 2.1 + rg.uniform(0, 6)) * t; p.v += 0.0009 * p.n * vnoise(p.v * np.array([90, 7, 90]), seed)[:, None]; return p


# ---- roadside signs --------------------------------------------------------------------------------------------------------------
def lean(asset, seed, most=1.6, twist=4.0):
    """Nothing beside a road stands plumb for long: the whole sign leans and turns about its foot."""
    rg = np.random.default_rng(seed); a, b, c = np.radians(rg.normal(0, most * 0.6)), np.radians(rg.normal(0, most * 0.6)), np.radians(rg.normal(0, twist * 0.5)); Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]]); Rz = np.array([[math.cos(b), -math.sin(b), 0], [math.sin(b), math.cos(b), 0], [0, 0, 1]]); Ry = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]]); M = (Rx @ Rz @ Ry).T
    for p, *_ in asset.parts: p.v = p.v @ M; p.n = p.n @ M
    asset.sources = [np.c_[s[:, :3] @ M, s[:, 3:]] for s in asset.sources]


def post(asset, kind, top, seed, foot=-0.35):
    """The post by its kind; returns how far its front stands before the axis."""
    if kind == "wood":
        asset.add(timber(0.089, 0.140, top - foot, seed, 0.04, crook=0.012).moved((0, foot, 0)), "W_Steel_Wood", TIMBER)
        for y in (0.10, 0.46):                    # the two holes that let a car break it off
            for s in (-1, 1): asset.add(lathe([(0.019, 0), (0.0, 0.0)], 14).moved((s * 0.0451, y, 0), (0, 0, 1), (0, 1, 0), (s, 0, 0)), "W_Steel_Wood", (0.05, 0.045, 0.04), 0, 0)
        return 0.070
    if kind == "square": perforated(asset, 0, 0, foot, top); perforated(asset, 0, 0, foot, 0.10, 0.0715, tint=(0.66, 0.62, 0.55), wear=0.10); return 0.0318
    channel_post(asset, 0, 0, foot, top); return 0.0


def fix(asset, holes, z, d=0.0095, back=0.14, length=0.10):
    """Bolts with their washers through the plate."""
    H = np.asarray(holes, float); asset.bolts(np.c_[H, np.full(len(H), z)], (0, 0, 1), d, "W_Steel_Galv", ALU, bleed=0.35, wear=0.05, length=length); asset.bolts(np.c_[H, np.full(len(H), z - back)], (0, 0, -1), d, "W_Steel_Galv", ALU, nut=True, bleed=0, wear=0.10)


def braces(asset, y, w, z):
    """The flat bars behind a wide plate."""
    for q in y: asset.add(beam(flat(0.038, 0.005), (-w / 2, q, z), (w / 2, q, z), up=UP, step=0.08, xdir=(0, 1, 0)), "W_Steel_Galv", OLD_ZINC, 0.03)


def corner(sx, sy, size, k, w, h):
    """A bent corner: beyond a fold line across it the plate goes back by k a metre."""
    return lambda x, y: -k * np.clip(sx * x / w * 2 + sy * y / h * 2 - (2 - size), 0, None) ** 1.5 * 0.35


def curve_sign(name, face, plaque, kind, seed, bend=None):
    a = Asset(name, seed); y1, y2 = 1.55 + 0.381, 2.37 + 0.862; f = post(a, kind, 3.98, seed); z = f + 0.010; braces(a, (y2 - 0.30, y2 + 0.30), 0.98, f + 0.003); blank(a, face, (0, y2, z), 45, 0.076, 0.03, bend, seed=seed); blank(a, plaque, (0, y1, z - 0.004), 0, 0.048, 0.03, None, seed=seed + 1); fix(a, [(0, y2 + 0.55), (0, y2 - 0.55), (0, y1 + 0.28), (0, y1 - 0.28)], z + 0.001, back=z + f); lean(a, seed); return a


def plate_sign(name, face, kind, bottom, seed, turn=0.0, bend=None, radius=0.05):
    a = Asset(name, seed); w, h = FACES[face]["size"]; H = math.hypot(w, h) if turn else h; y = bottom + H / 2; f = post(a, kind, bottom + H - 0.06, seed); z = f + 0.009
    if turn: braces(a, (y - 0.28, y + 0.28), 0.98, f + 0.003)
    blank(a, face, (0, y, z), turn, radius, 0.03, bend, seed=seed); fix(a, [(0, y + H * 0.36), (0, y - H * 0.36)], z + 0.001, back=z + f); lean(a, seed); return a


def crossbuck(name, v, seed):
    a = Asset(name, seed); f = post(a, "wood", 3.25, seed, -0.4); y = 2.72; face = "buck0_" + v, "buck1_" + v
    for k, t in ((1, 45.0), (0, -45.0)): blank(a, face[k], (0, y, f + 0.008 + (0.007 if k == 0 else 0)), t, 0.012, 0.03, (lambda x, q: -0.05 * np.clip(x - 0.42, 0, None) ** 1.3) if v == "b" and k else None, seed=seed + k)
    fix(a, [(0, y)], f + 0.017, 0.0127, back=f * 2 + 0.017); fix(a, [(0.2, y + 0.2), (-0.2, y - 0.2), (-0.2, y + 0.2), (0.2, y - 0.2)], f + 0.012, 0.008, back=0.02)
    p = plate(rect(0.051, 1.9), 0.0016, (0, 1.35, f + 0.0012), sub=0.05); a.add(p, "W_Steel_Paint", (0.86, 0.85, 0.80)); fix(a, [(0, 0.45), (0, 1.35), (0, 2.25)], f + 0.002, 0.005, back=0.01); lean(a, seed, 2.0); return a


def delineator(name, colour, seed, kind=0):
    """Roadside marker: a driven steel post with a reflector the size of a hand, white on the left, amber on the right."""
    a = Asset(name, seed); top = 1.20 + 0.02 * (seed % 3); tint = [OLD_ZINC, (0.70, 0.66, 0.58), OLD_ZINC, (0.86, 0.85, 0.82)][kind]; channel_post(a, 0, 0, -0.35, top, tint, 0.05 + 0.08 * (kind == 1)); face = "reflector_" + colour
    blank(a, face, (0, top - 0.075, 0.006), 0, 0.05 if kind % 2 else 0.012, 0.02, None, seed=seed, thick=0.004); fix(a, [(0, top - 0.075)], 0.007, 0.006, back=0.012, length=0.05); lean(a, seed, 3.2 if kind < 3 else 7.0, 8.0); return a


def kinked(asset, y0, degrees, way):
    """Whatever stands above y0 bent over within a quarter of a metre, as a bumper bends a post: away from the road's side `way` (degrees round the post)."""
    q = np.linspace(-0.6, 1.6, 441); turn = np.radians(degrees) * np.clip((q - y0) / 0.24, 0, 1) ** 2 * (3 - 2 * np.clip((q - y0) / 0.24, 0, 1)); step = q[1] - q[0]
    high, out = np.r_[q[0], q[0] + np.cumsum(np.cos(turn[1:]) * step)], np.r_[0, np.cumsum(np.sin(turn[1:]) * step)]; c, s = math.cos(math.radians(way)), math.sin(math.radians(way)); d = np.array([c, 0, s]); e = np.array([-s, 0, c])
    for p, *_ in asset.parts:
        t = np.interp(p.v[:, 1], q, turn); a, b = p.v @ d, p.v @ e; na, nb, ny = p.n @ d, p.n @ e, p.n[:, 1]
        p.v = (np.interp(p.v[:, 1], q, out) + a * np.cos(t))[:, None] * d + b[:, None] * e + (np.interp(p.v[:, 1], q, high) - a * np.sin(t))[:, None] * UP
        p.n = (na * np.cos(t) + ny * np.sin(t))[:, None] * d + nb[:, None] * e + (ny * np.cos(t) - na * np.sin(t))[:, None] * UP


def odd_delineator(name, colour, seed, kind):
    """The markers that were set later or have had a car against them: bent, a wooden post of the time before, a blade of white plastic, a short rusty one with two small reflectors."""
    a = Asset(name, seed); face = "reflector_" + colour
    if kind == 0:
        channel_post(a, 0, 0, -0.35, 1.27, OLD_ZINC, 0.12); blank(a, face, (0, 1.195, 0.006), 0, 0.012, 0.02, corner(1, 1, 0.5, 0.6, 0.1, 0.1), seed=seed, thick=0.004); fix(a, [(0, 1.195)], 0.007, 0.006, back=0.012, length=0.05); kinked(a, 0.34, 27.0, 205.0)
    elif kind == 1:
        a.add(timber(0.092, 0.092, 1.42, seed, 0.04, crook=0.002).moved((0, -0.35, 0)), "W_Steel_Wood", (0.86, 0.84, 0.80)); blank(a, face, (0, 0.985, 0.0535), 0, 0.05, 0.02, None, seed=seed, thick=0.004); fix(a, [(0, 0.985)], 0.055, 0.006, back=0.004, length=0.05)
    elif kind == 2:
        ys = np.linspace(-0.35, 1.22, 40); x = np.linspace(-0.047, 0.047, 7); X, Y = np.meshgrid(x, ys, indexing="ij"); parts = []
        for s in (1, -1):
            Z = 0.0045 * np.cos(X / 0.047 * 1.3) + 0.0022 * s + 0.035 * np.clip(Y, 0, None) ** 2; v = np.stack([X, Y, Z], -1); k = len(ys); i = (np.arange(len(x) - 1)[:, None] * k + np.arange(k - 1)).ravel(); f = np.concatenate([np.stack([i, i + k, i + k + 1], 1), np.stack([i, i + k + 1, i + 1], 1)]); parts.append(Part(v, np.broadcast_to((0, 0, 1.0 * s), v.shape), np.stack([X, Y], -1), f if s > 0 else f[:, ::-1]))
        a.add(join(parts), "W_Steel_Paint", (0.80, 0.79, 0.73)); blank(a, face, (0, 1.10, 0.053), 0, 0.012, 0.02, None, seed=seed, thick=0.003)
    else:
        channel_post(a, 0, 0, -0.35, 1.03, (0.62, 0.50, 0.42), 0.42)
        for y in (0.965, 0.855): blank(a, face, (0, y, 0.006), 0, 0.05, 0.02, None, seed=seed + int(y * 100), thick=0.004); fix(a, [(0, y)], 0.007, 0.006, back=0.012, length=0.05)
    lean(a, seed, 2.6, 8.0); return a


# ---- gantries ----------------------------------------------------------------------------------------------------------------------
def gantry(name, span, post_r, panels, truss_y, truss_h, post_top, seed, lamps=(), signal=False, depth=0.86, base=0.0):
    """A galvanised box truss on two tubular posts, its feet where the old posts stood. panels: (face, x, centre y, side)."""
    a = Asset(name, seed); rg = np.random.default_rng(seed); s = span / 2; h, d = truss_h / 2, depth / 2; y0 = truss_y; cr, wr = 0.044, 0.024; half = s + 0.42
    for x in (-s, s):
        a.add(tube((x, base - 0.45, 0), (x, post_top, 0), post_r, 28, 0.06), "W_Steel_Galv", ZINC, 0.0); a.add(plate([(post_r * 1.12 * math.cos(t), post_r * 1.12 * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 25)[:-1]], 0.012, (x, post_top + 0.006, 0), (1, 0, 0), (0, 0, -1)), "W_Steel_Galv", ZINC)
        # Base plate on its grout, eight anchor bolts, stiffeners, a low round of concrete no wider than the plate needs.
        b = post_r + 0.105; a.add(plate(rect(2 * b, 2 * b), 0.038, (x, base + 0.105, 0), (1, 0, 0), (0, 0, -1), sub=0.05), "W_Steel_Galv", OLD_ZINC, 0.08); an = [(x + sx * (b - 0.055), base + 0.124, sz * (b - 0.055)) for sx in (-1, 0, 1) for sz in (-1, 0, 1) if sx or sz]; a.bolts(an, (0, 1, 0), 0.030, "W_Steel_Galv", OLD_ZINC, nut=True, bleed=0.5, wear=0.35, length=0.12)
        for k in range(4): t = k * math.pi / 2 + math.pi / 4; q = np.array([math.cos(t), 0, math.sin(t)]); a.add(plate([(0, 0), (0.085, 0), (0.085, 0.03), (0.012, 0.19), (0, 0.19)], 0.012, (x, base + 0.124, 0) + q * post_r, q, UP), "W_Steel_Galv", OLD_ZINC, 0.06)
        a.add(shaft(b + 0.07, 0.55, seed + int(x > 0)).moved((x, base + 0.082 - 0.55, 0)), "W_Steel_Concrete", (0.95, 0.94, 0.92))
        a.add(plate([(-0.05, -0.10), (0.05, -0.10), (0.05, 0.10), (-0.05, 0.10)], 0.004, (x, base + 0.62, 0) + np.array([0, 0, 1]) * (post_r + 0.003), (1, 0, 0), UP), "W_Steel_Galv", OLD_ZINC, 0.05); a.bolts([(x, base + 0.62 + q, post_r + 0.005) for q in (-0.085, 0.085)], (0, 0, 1), 0.006, "W_Steel_Galv", OLD_ZINC, bleed=0.2, length=0.1)
        for sy in (-1, 1):                    # the chords sit on brackets round the post, held by U-bolts
            for sz in (-1, 1):
                c = np.array([x, y0 + sy * h, sz * d]); a.add(beam(angle(0.076, 0.008), (x - 0.10 * np.sign(x), y0 + sy * h - cr - 0.004, -d - 0.09), (x - 0.10 * np.sign(x), y0 + sy * h - cr - 0.004, d + 0.09), step=0.1) if sz == 1 else None, "W_Steel_Galv", OLD_ZINC, 0.04); t = np.linspace(0, math.pi, 9); u = np.stack([np.full(9, x - 0.06 * np.sign(x)), c[1] + (cr + 0.007) * np.sin(t), c[2] + (cr + 0.007) * np.cos(t)], 1); u = np.concatenate([[u[0] - (0, 0.07, 0)], u, [u[-1] - (0, 0.07, 0)]]); a.add(pipe(u, 0.007, 7), "W_Steel_Galv", OLD_ZINC, 0.1); a.rust(u[[0, -1]], 0.35, 0.012, 0.2)
            a.add(tube((x, y0 + sy * h - cr - 0.02, 0) + np.array([-0.0, -0.05, 0]), (x, y0 + sy * h - cr - 0.02, 0) + np.array([0, 0.05, 0]), post_r + 0.010, 28, 0.05, True), "W_Steel_Galv", OLD_ZINC, 0.03)
    L = np.linspace(-half, half, int(round(2 * half / 0.92)) + 1); joints = [-half + 2 * half * k / 3 for k in (1, 2)]
    for sy in (-1, 1):
        for sz in (-1, 1): a.add(tube((-half, y0 + sy * h, sz * d), (half, y0 + sy * h, sz * d), cr, 14, 0.12, True), "W_Steel_Galv", ZINC, 0.0)
        for x in joints:
            for sz in (-1, 1):
                for q in (-1, 1): a.add(lathe([(cr, 0), (cr + 0.042, 0), (cr + 0.042, 0), (cr + 0.042, 0.016), (cr + 0.042, 0.016), (cr, 0.016)], 18).moved((x, y0 + sy * h, sz * d), (0, 1, 0), (0, 0, 1) if q > 0 else (0, 0, -1), (q, 0, 0)), "W_Steel_Galv", OLD_ZINC, 0.08)
                t = np.arange(6) * np.pi / 3; O = np.stack([np.full(6, x + 0.016), y0 + sy * h + (cr + 0.022) * np.cos(t), sz * d + (cr + 0.022) * np.sin(t)], 1); a.bolts(O, (1, 0, 0), 0.014, "W_Steel_Galv", OLD_ZINC, bleed=0.4, wear=0.2, length=0.25); a.bolts(O - (0.032, 0, 0), (-1, 0, 0), 0.014, "W_Steel_Galv", OLD_ZINC, nut=True, bleed=0)
    web = []; bead = []
    for i, x in enumerate(L):
        for sz in (-1, 1):
            web.append(tube((x, y0 - h, sz * d), (x, y0 + h, sz * d), wr, 8, 0.25)); bead += [(x, y0 - h + cr, sz * d), (x, y0 + h - cr, sz * d)]
            if i + 1 < len(L): k = 1 if (i + (sz > 0)) % 2 else -1; web.append(tube((x, y0 - k * h, sz * d), (L[i + 1], y0 + k * h, sz * d), wr, 8, 0.25))
        for sy in (-1, 1):
            web.append(tube((x, y0 + sy * h, -d), (x, y0 + sy * h, d), wr, 8, 0.25))
            if i + 1 < len(L): k = 1 if (i + (sy > 0)) % 2 else -1; web.append(tube((x, y0 + sy * h, -k * d), (L[i + 1], y0 + sy * h, k * d), wr * 0.85, 8, 0.25))
    a.add(join(web), "W_Steel_Galv", ZINC, 0.0, 0); a.rust(bead, 0.18, 0.02, 0.25)
    for face, x, y, side in panels: guide_panel(a, face, x, y, side, d + cr, y0, h, cr, seed)
    for x, y, z in lamps: sign_lamp(a, x, y, z, d, y0 - h, seed)
    if signal: signal_head(a, 0.0, 3.50 + base, 0.16, y0 - h, seed)
    # Conduit down one post, a junction box, the structure's number plate.
    x = s; c = post_r + 0.016; a.add(pipe([(x - 0.3, y0 - h - 0.07, 0.1), (x - 0.05, y0 - h - 0.09, c), (x, y0 - h - 0.2, c), (x, base + 1.62, c)], 0.0135, 8), "W_Steel_Galv", OLD_ZINC, 0.05); a.add(tube((x, y0 - h - 0.2, c), (x, base + 1.62, c), 0.0135, 8, 0.2), "W_Steel_Galv", OLD_ZINC, 0.03); a.add(plate(rect(0.20, 0.28), 0.11, (x, base + 1.48, c + 0.02), (1, 0, 0), UP, 0.008, sub=0.05), "W_Steel_Galv", (0.85, 0.85, 0.83), 0.03); return a


def guide_panel(a, face, x, y, side, z, ty, th, cr, seed):
    """Extruded aluminium planks a foot high, a hair out of line with each other, on I-beam hangers clipped to the truss."""
    t = FACES[face]; w, h = t["size"]; u0, v0, u1, v1 = t["uv"]; rg = np.random.default_rng(seed + int(x * 10) + side); n = max(1, round(h / 0.3048)); e = np.linspace(-h / 2, h / 2, n + 1); S = float(side); zf = z + 0.115
    for i in range(n):
        lo, hi = e[i] + 0.0008, e[i + 1] - 0.0008; nx = int(w / 0.10); tilt, off = rg.normal(0, 0.0022), rg.normal(0, 0.0007); xs = np.linspace(-w / 2, w / 2, nx + 1); ys = np.linspace(lo, hi, 4); X, Y = np.meshgrid(xs, ys); wave = 0.0010 * fbm(np.stack([X.ravel() * 0.9, np.full(X.size, i * 5.0 + seed), np.zeros(X.size)], 1), 2, seed).reshape(X.shape); Z = off + tilt * (Y - (lo + hi) / 2) + wave; k = nx + 1; q = (np.arange(3)[:, None] * k + np.arange(nx)).ravel(); f = np.concatenate([np.stack([q, q + 1, q + k + 1], 1), np.stack([q, q + k + 1, q + k], 1)]); dzx = np.gradient(Z, xs, axis=1); N = unit(np.stack([-dzx, np.full_like(X, -tilt), np.ones_like(X)], -1)); uv = np.stack([u0 + (X + w / 2) / w * (u1 - u0), v0 + (h / 2 - Y) / h * (v1 - v0)], -1)
        V = np.stack([x + S * X, y + Y, S * (zf + Z)], -1); N[..., 0] *= S; N[..., 2] *= S; a.add(Part(V, N, uv, f), "W_Steel_GuideFace", (1, 1, 1), keep=True, flat=True)
        C = np.array([(lo, 0), (hi, 0), (hi, -0.045), (hi - 0.012, -0.045), (hi - 0.012, -0.005), (lo + 0.012, -0.005), (lo + 0.012, -0.045), (lo, -0.045)]); P, NN, SS, E = polygon(C, 0.0008, None, None, 0); O = np.array([(x - w / 2, y, S * (zf + off)), (x + w / 2, y, S * (zf + off))]); O = O[0] + (O[1] - O[0]) * np.linspace(0, 1, 40)[:, None]; m = len(O); pr = sweep((P, NN, SS, E), (O, np.tile(UP, (m, 1)), np.tile([0, 0, S], (m, 1)), np.linspace(0, w, m)), True); c = pr.v[pr.f].mean(1); fz = np.abs(pr.n[pr.f].mean(1) @ np.array([0, 0, S]) - 1) > 0.02; pr.f = pr.f[fz | (np.abs((c[:, 2] - S * (zf + off)) * S) > 0.002)]; a.add(pr, "W_Steel_Galv", ALU, 0.0)
    # One sheet behind all planks: the coarser copy of them that casts the shadow leaves the joints open, and a low sun drew them on the road as bright lines.
    a.add(plate(rect(w - 0.02, h - 0.02), 0.002, (x, y, S * (zf - 0.0075)), (1, 0, 0), UP, 0.0005, 0, sub=0.4), "W_Steel_Galv", ZINC, 0.0)
    for q in np.linspace(-w / 2 + 0.55, w / 2 - 0.55, max(2, round(w / 1.75))):
        a.add(beam(isection(0.066, 0.058, 0.006, 0.006), (x + q, y - h / 2 + 0.02, S * (z + 0.036)), (x + q, y + h / 2 - 0.02, S * (z + 0.036)), step=0.1, xdir=(1, 0, 0)), "W_Steel_Galv", ZINC, 0.0); O = [(x + q + sx * 0.04, y + e[i] - 0.03, S * (z + 0.066)) for i in range(1, n + 1) for sx in (-1, 1)]; a.bolts(O, (0, 0, -S), 0.009, "W_Steel_Galv", ALU, bleed=0.15, length=0.15)
        for sy in (-1, 1):
            c = np.array([x + q, ty + sy * th, S * (z - cr)]); t_ = np.linspace(-math.pi / 2, math.pi / 2, 9)
            for sx in (-0.045, 0.045): u = np.stack([np.full(9, c[0] + sx), c[1] + (cr + 0.006) * np.sin(t_), c[2] - S * (cr + 0.006) * np.cos(t_)], 1); u = np.concatenate([[u[0] + (0, 0, S * 0.055)], u, [u[-1] + (0, 0, S * 0.055)]]); a.add(pipe(u, 0.006, 6), "W_Steel_Galv", OLD_ZINC, 0.08); a.rust(u[[0, -1]], 0.25, 0.01, 0.15)


def sign_lamp(a, x, y, z, d, yb, seed):
    """A lighting arm under the panel with its flat mercury-vapour lamp, as the overhead signs were lit then."""
    a.add(pipe([(x, yb + 0.02, d * 0.5), (x, yb - 0.02, d), (x, y + 0.07, d + 0.25), (x, y + 0.07, z)], 0.021, 9), "W_Steel_Galv", OLD_ZINC, 0.04); C = np.array([(-0.17, 0), (0.17, 0), (0.20, 0.07), (0.13, 0.17), (-0.13, 0.17), (-0.20, 0.07)]); a.add(plate(C, 0.36, (x, y, z), (0, 0, 1), UP, 0.012, 0, sub=0.06), "W_Steel_Paint", (0.42, 0.43, 0.42), 0.05); a.add(plate(rect(0.30, 0.22), 0.012, (x, y + 0.115, z - 0.155), (1, 0, 0), unit((0, 1, 0.55)), 0.003, 0), "W_Steel_Galv", (0.55, 0.56, 0.55), 0)


def signal_head(a, x, y, z, yb, seed):
    """Three twelve-inch sections in federal yellow, long visors, hung from the truss; the lowest lens is lit."""
    box = 0.355; paint = (0.62, 0.36, 0.03); black = (0.018, 0.018, 0.018)
    for i, (lens, mat) in enumerate((((0.02, 0.55, 0.18), "W_Steel_LampGreen"), ((0.30, 0.13, 0.008), "W_Steel_Lens"), ((0.20, 0.012, 0.008), "W_Steel_Lens"))):
        c = np.array([x, y + box * (i + 0.5), z]); a.add(plate(rect(0.343, box - 0.006), 0.17, c - (0, 0, 0.035), r=0.022, band=0, sub=0.05), "W_Steel_Paint", paint, 0.05); a.add(plate(rect(0.335, box - 0.014), 0.03, c + (0, 0, 0.062), r=0.010, band=0, sub=0.06), "W_Steel_Paint", paint, 0.05)
        t = np.linspace(0, math.pi / 2, 7); a.add(lathe([(0.150 * math.sin(q), 0.018 * math.cos(q)) for q in t[::-1]], 28).moved(c + (0, 0, 0.078)), mat, lens, vary=0, flat=True); a.add(lathe([(0.168, 0.0), (0.168, 0.014), (0.168, 0.014), (0.150, 0.014)], 28).moved(c + (0, 0, 0.077)), "W_Steel_Paint", paint, 0.05)
        ang = np.linspace(-0.42, math.pi + 0.42, 25); L = 0.24                # a visor cut away below
        for rr, sg in ((0.163, 1), (0.160, -1)):
            depth = L * (0.42 + 0.58 * np.clip(np.sin(ang) * 0.9 + 0.35, 0, 1)); s_ = np.linspace(0, 1, 5); V = np.stack([c[0] + rr * np.cos(ang)[None] * np.ones((5, 1)), c[1] + rr * np.sin(ang)[None] - 0.03 * (s_[:, None] ** 2), c[2] + 0.078 + s_[:, None] * depth[None]], -1); N = np.stack([np.cos(ang) * sg, np.sin(ang) * sg, np.zeros(25)], 1); q = (np.arange(4)[:, None] * 25 + np.arange(24)).ravel(); a.add(Part(V, np.broadcast_to(N, V.shape), np.stack(np.broadcast_arrays(ang * rr, s_[:, None] * L), -1), np.concatenate([np.stack([q, q + 1, q + 26], 1), np.stack([q, q + 26, q + 25], 1)]), np.r_[np.zeros((4, 25)), np.ones((1, 25))]), "W_Steel_Paint", paint if sg > 0 else black, 0.05 * (sg > 0))
    top = y + 3 * box; a.add(tube((x, top - 0.01, z - 0.035), (x, yb + 0.05, z - 0.035), 0.021, 12, 0.1), "W_Steel_Galv", OLD_ZINC, 0.03); a.add(lathe([(0.055, 0), (0.055, 0.03), (0.055, 0.03), (0.03, 0.06), (0.03, 0.09)], 16).moved((x, top, z - 0.035), (1, 0, 0), (0, 0, -1), (0, 1, 0)), "W_Steel_Galv", OLD_ZINC, 0.05); a.add(beam(angle(0.064, 0.007), (x, yb - 0.05, -0.43), (x, yb - 0.05, 0.43), step=0.1), "W_Steel_Galv", OLD_ZINC, 0.04)


def shaft(r, h, seed):
    """The drilled shaft's head: a round of concrete with a worn rim, its top a little domed."""
    p = lathe([(r, 0), (r, h - 0.02), (r - 0.006, h - 0.006), (r - 0.02, h), (r * 0.6, h + 0.006), (0.0, h + 0.008)], 40); q = p.v.copy(); m = Part(np.stack([q[:, 0], q[:, 2], -q[:, 1]], 1), np.stack([p.n[:, 0], p.n[:, 2], -p.n[:, 1]], 1), p.uv, p.f, p.e); m = subdivide(m, 0.06); m.v += m.n * (0.004 * fbm(m.v * 9, 3, seed))[:, None]; return m


# ---- the barricade -------------------------------------------------------------------------------------------------------------------
def sandbag(seed, top=0.232, L=0.74, W=0.33):
    """A woven bag thrown across a brace: the sand has run to both ends, which hang to the ground; the tied neck gathers the cloth."""
    rg = np.random.default_rng(seed); m, k = 84, 56; S = np.linspace(-1, 1, m + 1); s_ = S * L / 2; th = -np.radians(38) * np.sign(S) * smooth(0.02, 0.42, np.abs(S)) + np.radians(16) * np.sign(S) * smooth(0.72, 1.0, np.abs(S)); cx = np.r_[0, np.cumsum(np.cos((th[1:] + th[:-1]) / 2) * np.diff(s_))]; cy = np.r_[0, np.cumsum(np.sin((th[1:] + th[:-1]) / 2) * np.diff(s_))]; cx -= np.interp(0, S, cx); cy += top + 0.030 - np.interp(0, S, cy)
    T = np.stack([np.cos(th), np.sin(th), 0 * th], 1); N = np.stack([-np.sin(th), np.cos(th), 0 * th], 1); u = np.abs(S); cap = np.sqrt(np.clip(1 - (u / 1.0) ** 7, 0, 1)); neck = smooth(0.70, 0.90, S); half = (W / 2) * lerp((0.88 + 0.14 * smooth(0.1, 0.6, u)) * (0.55 + 0.45 * cap), 0.20 + 0.22 * smooth(0.93, 1.0, S), neck); fat = lerp(lerp(0.030, 0.082, smooth(0.08, 0.62, u)) * (0.10 + 0.90 * cap), 0.026, neck)
    a = np.linspace(0, 2 * np.pi, k + 1); c, q = np.cos(a), np.sin(a); z = np.sign(c) * np.abs(c) ** 0.80 * half[:, None]; h = np.sign(q) * np.abs(q) ** 1.0 * fat[:, None]; P = np.stack([cx, cy, 0 * cx], 1)[:, None] + N[:, None] * h[..., None] + np.array([0, 0, 1.0]) * z[..., None]; Q = P.reshape(-1, 3); nk = np.repeat(neck, k + 1); uu = np.repeat(u, k + 1); O = unit((N[:, None] * (q / fat[:, None])[..., None] + np.array([0, 0, 1.0]) * (c / half[:, None])[..., None]).reshape(-1, 3))
    fold = np.abs(vnoise(np.stack([Q[:, 0] * 3.0, np.tile(np.where(q > 0, 0.0, 9.0), m + 1), Q[:, 2] * lerp(17.0, 70.0, nk) + seed * 3.1], 1), seed)); lump = fbm(Q * np.array([7.0, 3, 9.0]) + seed, 3, seed + 1); cross = np.abs(vnoise(np.stack([Q[:, 0] * 26 + Q[:, 2] * 6, Q[:, 1] * 4, Q[:, 2] * 5], 1) + seed, seed + 5)) * smooth(0.5, 0.0, uu)
    Q = Q + O * (0.010 * lump - 0.011 * np.clip(0.28 - fold, 0, 1) / 0.28 * (0.5 + 0.5 * nk) - 0.009 * np.clip(0.25 - cross, 0, 1) / 0.25 * smooth(0.45, 0.1, uu))[:, None]; Q[:, 2] += 0.03 * vnoise(np.c_[Q[:, 0] * 3, np.zeros((len(Q), 2))] + seed, seed + 2); flat_ = 0.006 + 0.004 * lump; Q[:, 1] = np.where(Q[:, 1] < flat_, flat_ + 0.10 * (Q[:, 1] - flat_), Q[:, 1])
    i = (np.arange(m)[:, None] * (k + 1) + np.arange(k)).ravel(); f = np.concatenate([np.stack([i, i + 1, i + k + 2], 1), np.stack([i, i + k + 2, i + k + 1], 1)]); A, B, C = Q[f[:, 0]], Q[f[:, 1]], Q[f[:, 2]]; fn = np.cross(B - A, C - A); n = np.zeros_like(Q)
    for j in range(3): np.add.at(n, f[:, j], fn)
    w0 = n.reshape(m + 1, k + 1, 3); w0[:, 0] = w0[:, -1] = w0[:, 0] + w0[:, -1]; n = unit(w0.reshape(-1, 3)); sg = np.sign(np.sum(n * O)); tie = join([lathe([(0.0, -0.009), (0.040, -0.009), (0.046, 0.0), (0.040, 0.009), (0.0, 0.009)], 12)]); j = int(np.argmin(np.abs(S - 0.90))); tie = tie.moved((cx[j], cy[j], 0), (0, 0, 1.45), N[j] * 0.9, T[j])
    return join([Part(Q, n * sg, np.stack([np.repeat(s_, k + 1), np.tile(np.abs(a - np.pi) * W / 2, m + 1)], 1), f), tie])


def barricade(name, face, seed, bags=1, lamp=False, broken=False):
    """Type I barricade: a striped plank and a plain rail on two pairs of timber legs."""
    a = Asset(name, seed); rg = np.random.default_rng(seed); top = 1.0; t = FACES[face]; w, h = t["size"]; u0, v0, u1, v1 = t["uv"]; th = 0.032; cut = 0.30 if broken else 0.0
    for s in (1, -1):
        nx, ny = 64, 6; xs = np.linspace(-w / 2 + (cut if broken else 0), w / 2, nx + 1); ys = np.linspace(-h / 2, h / 2, ny + 1); X, Y = np.meshgrid(xs, ys)
        if broken: X = X + (0.05 * vnoise(np.stack([np.zeros(X.size), Y.ravel() * 28, np.full(X.size, 1.0)], 1), seed).reshape(X.shape) + 0.03 * vnoise(np.stack([np.zeros(X.size), Y.ravel() * 90, np.full(X.size, 5.0)], 1), seed).reshape(X.shape)) * np.clip(1 - (X - xs[0]) / 0.12, 0, 1)
        sag = -0.010 * (1 - (2 * X / w) ** 2) + 0.006 * np.sin(X * 2 + seed); V = np.stack([X, top + Y + sag, np.full_like(X, s * th / 2) + 0.004 * np.sin(X * 1.7 + seed)], -1); k = nx + 1; q = (np.arange(ny)[:, None] * k + np.arange(nx)).ravel(); uv = np.stack([u0 + (X * s + w / 2) / w * (u1 - u0), v0 + (h / 2 - Y) / h * (v1 - v0)], -1); a.add(Part(V, np.broadcast_to([0, 0, float(s)], V.shape), uv, np.concatenate([np.stack([q, q + 1, q + k + 1], 1), np.stack([q, q + k + 1, q + k], 1)])), "W_Steel_SignFace", (1, 1, 1), keep=True, flat=True)
        e = V[-1] if s > 0 else V[0]; o = (V[-1], V[0], V[:, -1], V[:, 0])
        if s > 0: front = o
        else:
            for fr, bk, nn in ((front[0], o[0], (0, 1, 0)), (front[1], o[1], (0, -1, 0)), (front[2], o[2], (1, 0, 0)), (front[3], o[3], (-1, 0, 0))): m = len(fr); i = np.arange(m - 1); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fr, axis=0), axis=1))]; a.add(Part(np.concatenate([fr, bk]), np.tile(nn, (2 * m, 1)), np.concatenate([np.c_[np.full(m, 0.30), L], np.c_[np.full(m, 0.332), L]]), np.concatenate([np.stack([i, i + 1, i + m + 1], 1), np.stack([i, i + m + 1, i + m], 1)]), np.ones(2 * m)), "W_Steel_Wood", (1, 0.97, 0.9))
    a.add(timber(0.019, 0.089, w * 0.92, seed + 3, 0.05).moved((w * 0.46, 0.43 + rg.normal(0, 0.01), 0.0), (0, 0, 1), (-1, 0.01, 0), (0, 1, 0)), "W_Steel_Wood", TIMBER); nails = []
    for sx in (-1, 1):
        for s in (-1, 1):
            foot = np.array([sx * w * 0.42 + rg.normal(0, 0.008), 0.0, s * 0.43]); head = np.array([sx * w * 0.42, top + 0.13, s * (th / 2 + 0.028)]); ax = unit(head - foot); X = np.array([1.0, 0, 0]); X = unit(X - ax * X.dot(ax)); a.add(timber(0.089, 0.038, np.linalg.norm(head - foot) + 0.02, seed + 10 + sx * 2 + s, 0.05).moved(foot - ax * 0.012, X, ax, np.cross(X, ax)), "W_Steel_Wood", TIMBER)
            z = np.cross(X, ax); n = z if z[2] * s > 0 else -z
            for q, k in ((0.92, 1), (0.98, -1), (0.42, 1), (0.44, -1)): nails.append((foot + ax * (np.linalg.norm(head - foot) * q) + X * 0.022 * k + n * 0.019, n))
            a.add(timber(0.019, 0.064, 0.74, seed + 30 + s, 0.06).moved((sx * (w * 0.42 - 0.056), 0.20, -0.37), (1, 0, 0), (0, 0, 1), (0, -1, 0)) if s > 0 else None, "W_Steel_Wood", TIMBER)
    O = np.array([p for p, _ in nails]); Z = np.array([n for _, n in nails]); a.bolts(O, Z, 0.0065, "W_Steel_Galv", OLD_ZINC, bleed=0.6, wear=0.5, length=0.10)
    for i in range(bags): sx = -1 if i % 2 else 1; c = [(0.95, 0.90, 0.78), (0.80, 0.68, 0.50), (0.90, 0.90, 0.86)][(seed + i) % 3]; a.add(sandbag(seed + i).yaw(rg.normal(0, 12) + 180 * rg.integers(2), (sx * (w * 0.42 - 0.056), 0.0, rg.normal(0, 0.05))), "W_Steel_Concrete", c, 0.0, dirt=1.3)
    if lamp:
        c = np.array([w * 0.30, top + h / 2 + 0.10, 0.0]); a.add(plate(rect(0.17, 0.15), 0.10, c - (0, 0.02, 0), r=0.014, band=0, sub=0.04), "W_Steel_Paint", (0.70, 0.36, 0.02), 0.02); q = np.linspace(0, math.pi / 2, 7)
        for s in (-1, 1): a.add(lathe([(0.092 * math.sin(t), 0.030 * math.cos(t)) for t in q[::-1]], 24).moved(c + (0, 0.13, s * 0.018), (s, 0, 0), UP, (0, 0, s)), "W_Steel_Lens", (0.62, 0.20, 0.01), vary=0, flat=True)
        a.add(lathe([(0.098, -0.02), (0.102, -0.02), (0.102, -0.02), (0.102, 0.02), (0.102, 0.02), (0.098, 0.02)], 24).moved(c + (0, 0.13, 0)), "W_Steel_Paint", (0.70, 0.36, 0.02), 0.02)
    return a


def turned(asset, axis, degrees, about=(0.0, 0.0, 0.0)):
    """The whole asset turned about a line through `about`."""
    x, y, z = unit(axis); c, q = math.cos(math.radians(degrees)), math.sin(math.radians(degrees)); o = np.asarray(about, float)
    M = np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * q, x * z * (1 - c) + y * q], [y * x * (1 - c) + z * q, c + y * y * (1 - c), y * z * (1 - c) - x * q], [z * x * (1 - c) - y * q, z * y * (1 - c) + x * q, c + z * z * (1 - c)]]).T
    for p, *_ in asset.parts: p.v = (p.v - o) @ M + o; p.n = p.n @ M
    asset.sources = [np.c_[(k[:, :3] - o) @ M + o, k[:, 3:]] for k in asset.sources]
    return asset


SAND = [(0.95, 0.90, 0.78), (0.80, 0.68, 0.50), (0.90, 0.90, 0.86)]


# The last letter of a barricade's name says how many sandbags fly when a car goes through it (GlpRoadside.cpp, BreakHorse): A 1, B 2, C 0, D 1, E 2.
def tipped(name, face, seed, bags):
    """Blown or driven over: it lies on its two front legs and the plank's edge, the hind ones in the air; the sandbag stayed where the brace was."""
    a = turned(barricade(name, face, seed, 0), (1, 0, 0), 89.0 + math.degrees(math.atan2(0.43 - 0.044, 1.13)), (0, 0.0, 0.43)); low = min(p.v[:, 1].min() for p, *_ in a.parts)
    for p, *_ in a.parts: p.v[:, 1] -= low + 0.012
    for i in range(bags): a.add(sandbag(seed + 5 + i).yaw(35 + 100 * i, (0.62 - 0.5 * i, -0.115, -0.42 - 0.3 * i)), "W_Steel_Concrete", SAND[(seed + i) % 3], 0.0, dirt=1.6)
    return a


def weary(name, face, seed, bags):
    """The oldest of them: the stripes chalked away, one end gone down into the gravel."""
    a = barricade(name, face, seed, bags); a.parts = [(p, m, t * np.array([0.60, 0.57, 0.53]) if m == "W_Steel_SignFace" else t * np.array([0.72, 0.72, 0.74]) if m == "W_Steel_Wood" else t, *r) for p, m, t, *r in a.parts]
    turned(a, (0, 0, 1), 4.6, (0.92, 0.0, 0.0)); return turned(a, (0, 1, 0), 3.0)


def remains(name, face, seed):
    """What a truck left of one: half the plank, a pair of legs, and the two sandbags that held it."""
    a = Asset(name, seed); b = barricade(name, face, seed + 1, 0, False, True)
    for j, (p, m, *_) in enumerate(b.parts):
        if j < 6: a.add(Part(p.v - np.array([0.15, 1.0, 0.0]), p.n, p.uv, p.f, p.e).moved((0.10, 0.030, 0.55), unit((0.94, 0.012, 0.34)), unit((0.34, 0.02, -0.94)), unit(np.cross(unit((0.94, 0.012, 0.34)), unit((0.34, 0.02, -0.94))))), m, (0.92, 0.90, 0.86) if m == "W_Steel_SignFace" else (0.9, 0.88, 0.82), keep=m == "W_Steel_SignFace", flat=True)
    for i, (x, z, turn) in enumerate(((-0.55, 0.10, 20.0), (0.05, -0.36, -48.0))): a.add(timber(0.089, 0.038, 1.18 - 0.42 * i, seed + 20 + i, 0.05).moved((x, 0.022, z), unit((math.cos(math.radians(turn)), 0, math.sin(math.radians(turn)))), unit((-math.sin(math.radians(turn)), 0.035, math.cos(math.radians(turn)))), (0, 1, 0)), "W_Steel_Wood", TIMBER)
    for i, (x, z, turn) in enumerate(((0.12, -0.30, 42.0), (-0.72, -0.46, 110.0))): a.add(sandbag(seed + 7 + i).yaw(turn, (x, -0.115, z)), "W_Steel_Concrete", SAND[(seed + i) % 3], 0.0, dirt=1.6)
    return a


# ---- what there is ---------------------------------------------------------------------------------------------------------------------
def everything():
    g = {}
    g["SM_Sign_Curve90R_A"] = lambda n: curve_sign(n, "curveR_a", "ninety_a", "wood", 101)
    g["SM_Sign_Curve90L_A"] = lambda n: curve_sign(n, "curveL_a", "ninety_b", "square", 102)
    g["SM_Sign_Curve90L_B"] = lambda n: curve_sign(n, "curveL_b", "ninety_c", "wood", 103, corner(1, 1, 0.5, 0.35, 1.22, 1.22))
    g["SM_Sign_Curve90L_C"] = lambda n: curve_sign(n, "curveL_c", "ninety_a", "square", 104)
    g["SM_Sign_Curve90L_D"] = lambda n: curve_sign(n, "curveL_d", "ninety_b", "wood", 105)
    g["SM_Sign_Dip_A"] = lambda n: plate_sign(n, "dip_a", "wood", 1.60, 106, 45, radius=0.076)
    g["SM_Sign_Dip_B"] = lambda n: plate_sign(n, "dip_b", "square", 1.55, 107, 45, corner(-1, -1, 0.45, 0.3, 1.22, 1.22), 0.076)
    g["SM_Sign_Limit60_A"] = lambda n: plate_sign(n, "limit_a", "wood", 1.55, 108, radius=0.057)
    g["SM_Sign_Limit60_B"] = lambda n: plate_sign(n, "limit_b", "square", 1.60, 109, bend=corner(1, 1, 0.55, 0.4, 0.91, 1.22), radius=0.057)
    g["SM_Sign_Limit60_C"] = lambda n: plate_sign(n, "limit_c", "wood", 1.50, 110, radius=0.057)
    for i, (v, k, b) in enumerate((("a", "square", None), ("b", "wood", None), ("c", "square", corner(1, -1, 0.6, 0.35, 0.76, 0.91)), ("d", "square", None))): g[f"SM_Sign_Chevron_{v.upper()}"] = lambda n, v=v, k=k, b=b, i=i: plate_sign(n, "chevron_" + v, k, 1.25 + 0.03 * i, 120 + i, bend=b, radius=0.038)
    # Beside the second half of either way round (rural_wayside.py).
    def herd(n, face, kind, seed, plaque): a = plate_sign(n, face, kind, 1.72, seed, 45, corner(1, -1, 0.5, 0.3, 1.22, 1.22), 0.076); f = 0.070 if kind == "wood" else 0.0318; plaque and blank(a, "range", (0, 1.42, f + 0.014), radius=0.038, seed=seed + 1); return a
    g["SM_Way_Cattle_A"] = lambda n: herd(n, "cattle_a", "wood", 190, True)
    g["SM_Way_Cattle_B"] = lambda n: herd(n, "cattle_b", "square", 192, False)
    g["SM_Way_Winding"] = lambda n: plate_sign(n, "winding", "wood", 1.58, 194, 45, radius=0.076)
    g["SM_Way_Limit65"] = lambda n: plate_sign(n, "limit65", "wood", 1.52, 195, bend=corner(-1, 1, 0.5, 0.3, 0.91, 1.22), radius=0.057)
    g["SM_Way_Mile"] = lambda n: plate_sign(n, "mile", "channel", 1.05, 196, radius=0.03)
    g["SM_Crossbuck_A"] = lambda n: crossbuck(n, "a", 130)
    g["SM_Crossbuck_B"] = lambda n: crossbuck(n, "b", 131)
    for i in range(4):
        for c, l in (("w", "White"), ("a", "Amber")): g[f"SM_Delineator_{l}_{'ABCD'[i]}"] = lambda n, i=i, c=c: delineator(n, c, 140 + i, i)
        for c, l in (("w", "White"), ("a", "Amber")): g[f"SM_Delineator_{l}_{'EFGH'[i]}"] = lambda n, i=i, c=c: odd_delineator(n, c, 146 + i, i)
    g["SM_Gantry_Start"] = lambda n: gantry(n, 16.0, 0.20, [("start", 0, 5.60, 1), ("start_b", 0, 5.60, -1)], 5.42, 0.94, 6.12, 150, lamps=[(-1.3, 4.66, 1.62), (1.3, 4.66, 1.62)])
    g["SM_Gantry_SpeedStunt"] = lambda n: gantry(n, 13.0, 0.17, [("speed", -2.95, 5.80, 1), ("stunt", 2.95, 5.80, 1)], 5.62, 0.94, 6.32, 151, lamps=[(-4.2, 4.70, 1.62), (-1.7, 4.70, 1.62), (1.7, 4.70, 1.62), (4.2, 4.70, 1.62)], signal=True)
    g["SM_Gantry_Checkpoint_A"] = lambda n: gantry(n, 14.0, 0.17, [("checkpoint", 0, 5.32, 1)], 5.22, 0.86, 5.86, 152)
    g["SM_Gantry_Checkpoint_B"] = lambda n: gantry(n, 14.0, 0.17, [("checkpoint_b", 0, 5.32, 1)], 5.22, 0.86, 5.86, 153)
    for i, (b, l, k) in enumerate(((1, False, False), (2, True, False), (0, False, True), (1, True, False), (2, False, False))): g[f"SM_Barricade_{'ABCDE'[i]}"] = lambda n, i=i, b=b, l=l, k=k: barricade(n, "stripe_" + "abcde"[i], 160 + i, b, l, k)
    # Those that are no longer as they were set out (steel_barricades.py says which stands where).
    g["SM_Barricade_Tipped_A"] = lambda n: tipped(n, "stripe_b", 171, 1)
    g["SM_Barricade_Tipped_C"] = lambda n: tipped(n, "stripe_d", 172, 0)
    g["SM_Barricade_Weary_A"] = lambda n: weary(n, "stripe_c", 173, 1)
    g["SM_Barricade_Weary_E"] = lambda n: weary(n, "stripe_e", 174, 2)
    g["SM_Barricade_Remains_B"] = lambda n: remains(n, "stripe_a", 175)
    return g


if __name__ == "__main__":
    g = everything(); want = sys.argv[1:]
    for n, f in g.items():
        if not want or any(w in n for w in want): f(n).finish(ground=GROUND, ao=(0.12, 1.5), samples=32)
