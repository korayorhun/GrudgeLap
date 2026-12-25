"""The farmhouses. white("a"|"b"): 11 x 9 m, lapped clapboards in worn white lead, a porch across the middle of the front, an outside brick chimney at the right-hand end.
orange("a"|"b"): 10 x 9 m, salmon plaster under a cedar roof with a dormer, after the houses of Mormon Row. The ridge runs along x, the door is in the middle of the front (+z)."""
import math
import numpy as np
from buildings_lib import *
from buildings_parts import *

BRICKS = np.array([(0.26, 0.098, 0.066), (0.215, 0.082, 0.058), (0.30, 0.125, 0.080), (0.165, 0.070, 0.052), (0.33, 0.165, 0.110), (0.245, 0.105, 0.075)])
STONE_MEAN = np.array([0.30, 0.28, 0.25])       # what the stone scan was brought to: a tint of colour / mean gives the colour
GREEN = (0.115, 0.205, 0.150)


# ---- masonry ------------------------------------------------------------------------------------------------------------------

def bricks(b, f, p, L, soot=None, tint=None, H=0.057, D=0.095, mat="Stone"):
    """Single bricks: p (N, 3) the near left lower corners in frame f, L lengths along x; each a little out of line and of its own colour."""
    rng = b.rng; N = len(p); o = f(p[:, 0], p[:, 1] + H / 2 + rng.normal(0, 0.0012, N), p[:, 2] - D / 2 + rng.normal(0, 0.0018, N)); a = norm(f.x[None] + f.y[None] * rng.normal(0, 0.006, (N, 1)) + f.z[None] * rng.normal(0, 0.007, (N, 1))); c = BRICKS[rng.choice(len(BRICKS), N, p=(0.30, 0.2, 0.2, 0.1, 0.06, 0.14))] * np.clip(rng.lognormal(0, 0.13, N), 0.65, 1.4)[:, None] / STONE_MEAN
    if tint is not None: c = c * np.asarray(tint)
    if soot is not None: c = c * soot(p[:, 1])[:, None]
    u = rng.random(N) * 3; return solids(b, mat, o, a, f.z, L=L - 0.0, W=H, T=D, ns=2, nw=1, bevel=0.0035, wob=0.0010, strip=(u, u + H / 1.1), v0=rng.random(N) * 4, vdir=SHEET / 1.1, tint=np.clip(c, 0.02, 1), cap_tint=(1, 1, 1), back_tint=(0.7, 0.7, 0.7))


def brick_stack(b, x0, x1, z0, z1, y0, y1, soot_from=None, mortar=(0.86, 0.80, 0.70), course=0.0677, bond=0.213, grow=None):
    """A brick shaft with modelled bricks in running bond, corners bonded course by course. grow(k, n) -> how far course k stands out (corbels, shoulders): (dx, dz0, dz1)."""
    n = int(round((y1 - y0) / course)); rows = {k: ([], []) for k in "fbrl"}; d = 0.105; soot = (lambda y: np.clip(1 - 0.55 * smooth(soot_from, y1 + 0.1, y), 0.3, 1)) if soot_from is not None else None; core = []
    for k in range(n):
        gx, g0, g1 = grow(k, n) if grow else (0, 0, 0); X0, X1, Z0, Z1 = x0 - gx, x1 + gx, z0 - g0, z1 + g1; y = y0 + k * course; even = k % 2 == 0; core.append((y, X0, X1, Z0, Z1))
        for side, (a0, a1) in dict(f=(X0, X1), b=(-X1, -X0), r=(-Z1, -Z0), l=(Z0, Z1)).items():
            full = even == (side in "fb"); lo, hi = (a0, a1) if full else (a0 + d, a1 - d); m = max(1, int(round((hi - lo) / bond))); step = (hi - lo) / m; j = 0.010
            for i in range(m): rows[side][0].append((lo + i * step + (j / 2 if i or not full else 0), y, dict(f=Z1, b=-Z0, r=X1, l=-X0)[side])); rows[side][1].append(step - j / (2 if i == 0 and full else 1))
    F = dict(f=Frame((0, 0, 0), (1, 0, 0), (0, 1, 0)), b=Frame((0, 0, 0), (-1, 0, 0), (0, 1, 0)), r=Frame((0, 0, 0), (0, 0, -1), (0, 1, 0)), l=Frame((0, 0, 0), (0, 0, 1), (0, 1, 0)))
    for s in rows: bricks(b, F[s], np.array(rows[s][0]), np.array(rows[s][1]), soot)
    for k in range(len(core)):            # the mortar: a core a little inside the bricks, course by course so that it follows the corbels
        y, X0, X1, Z0, Z1 = core[k]; i = 0.0085
        if k and core[k][1:] == core[k - 1][1:]: continue
        e = next((q for q in range(k + 1, len(core)) if core[q][1:] != core[k][1:]), len(core)); yb, yt = y - 0.004, y0 + e * course - 0.004
        box(b, "Concrete", Frame((0, 0, 0), (1, 0, 0), (0, 1, 0)), (X0 + X1) / 2, (yb + yt) / 2, (Z0 + Z1) / 2, X1 - X0 - 2 * i, yt - yb, Z1 - Z0 - 2 * i, tint=np.asarray(mortar) * (0.75 if soot is not None and yb > soot_from else 1.0), along="y", ns=max(1, int((yt - yb) / 0.5)), uvm=2.0)


def chimney_top(b, x, z, w, d, y, pots=1):
    """A sloped cement crown, a clay flue, soot."""
    f = Frame((x, y, z), (1, 0, 0), (0, 1, 0)); a, c = w / 2 + 0.01, d / 2 + 0.01; P = lambda r, h: [f(r * a, h, r * c), f(-r * a, h, r * c), f(-r * a, h, -r * c), f(r * a, h, -r * c), f(r * a, h, r * c)]
    grid(b, "Concrete", np.array([P(1.0, -0.005), P(1.0, 0.03), P(0.55, 0.085), P(0.30, 0.095)]), np.array([[(i * 0.4, j * 0.12) for i in range(5)] for j in range(4)]), (0.62, 0.60, 0.56), flip=True)
    for q in range(pots):
        g = Frame(f((q - (pots - 1) / 2) * 0.34, 0.06, 0), f.x, f.y); r0, r1, h = 0.105, 0.125, 0.28; lathe(b, "Stone", g, [(r1, 0), (r1, h), (r0, h), (r0, 0.0)], 20, uvm=1.1, tint=(0.82, 0.40, 0.27)); lathe(b, "Flat", g, [(r0, 0.05), (0.0, 0.05)], 20, tint=(0.008, 0.007, 0.006))


# ---- roofs --------------------------------------------------------------------------------------------------------------------

def moss_tone(seed, shade_front=0.0, amount=0.6, base=(1, 1, 1)):
    """The slow colours of a house roof: streaks from the ridge down, moss in the shade and along the eave, bleached patches."""
    def tone(p):
        p = np.asarray(p, float); x, y, z = p[..., 0], p[..., 1], p[..., 2]; s = np.abs(z); big = noise(np.stack([x / 2.7, s / 2.2, 0 * x + (z > 0)], -1), seed + 70); run = noise(np.stack([x / 0.38, s / 5.0], -1), seed + 71); fine = noise(np.stack([x / 0.7, s / 0.8], -1), seed + 72); v = np.clip(0.88 + 0.12 * big + 0.09 * run + 0.05 * fine, 0.45, 1.05)[..., None]
        sh = np.where(z > 0, shade_front, 1 - shade_front); m = smooth(0.15, 0.85, noise(np.stack([x / 1.5, s / 1.1], -1), seed + 74) + 0.35 * (sh - 0.5) + 0.2 * fine)[..., None] * amount * (0.35 + 0.65 * sh)[..., None]; c = np.asarray(base) * v; return c * (1 - m) + c * np.array([0.62, 0.74, 0.40]) * m
    return tone


def gable_roof(b, w, d, ye, yr, oe, og, cover, tone, seed=0, tails=True, deck=dict(brown=3, dark=2, grey=1), holes=(), patches=(), expo=None, ridge=True, missing=0.006, rake=None, z_mid=0.0, x_mid=0.0, back=True, front=True, soffit=None, rake_drop=0.10):
    """A ridge along x over a w x d plan. ye: the slope's height above the wall's plane at the eave, yr: the ridge. oe, og: overhangs. holes [(slope 0 front 1 back, x0, x1, y0, y1)] on the slope, in metres from the
    left end of the eave as seen from that side. cover: cedar or asphalt. rake: (tint, wear) of the bargeboards. Returns the two slope frames and their length."""
    rng = b.rng; run = d / 2; rise = yr - ye; k = rise / run; L = math.hypot(run + oe, k * (run + oe)); W = w + 2 * og; wood = WOOD(); out = []; rt, rw = rake or ((1, 1, 1), 0.4)
    for s in (0, 1):
        sg = 1 if s == 0 else -1; f = Frame((x_mid - sg * (w / 2 + og), ye - k * oe, z_mid + sg * (run + oe)), (sg, 0, 0), norm((0, k, -sg))); out.append(f)
        if (s == 0 and not front) or (s == 1 and not back): continue
        hs = [h[1:] for h in holes if h[0] == s]; free = lambda x, y, hs=hs: ~np.any([(x > h[0]) & (x < h[1]) & (y > h[2]) & (y < (h[3](x) if callable(h[3]) else h[3])) for h in hs], 0) if hs else np.ones(np.shape(x), bool)
        m = int(L / 0.2); y = (np.arange(m) + 0.5) * L / m; o, s0, s1 = [], [], []                                                # the deck
        for yy in y:
            for p0, p1 in spans(0.0, W, [(h[0], h[1]) for h in hs if h[2] < yy < (h[3]((h[0] + h[1]) / 2) if callable(h[3]) else h[3])]):
                j = [p0]
                while p1 - j[-1] > 0.05: j.append(min(j[-1] + rng.uniform(2.6, 4.6), p1))
                for p, q in zip(j[:-1], j[1:]): o.append(f(0, yy, -0.013)); s0.append([p + 0.002] * 2); s1.append([q - 0.002] * 2)
        N = len(o); solids(b, "WoodGrey", np.array(o), f.x, f.z, W=L / m - rng.uniform(0.002, 0.010, N), T=0.022, s0=np.array(s0), s1=np.array(s1), ns=3, bevel=0.002, strip=wood.strips(rng, wood.by_kind(rng, N, **deck), 0.8), v0=0.0, tint=np.repeat(rng.uniform(0.65, 0.95, (N, 1)), 3, 1), back_tint=(0.85, 0.80, 0.72))
        t = lambda x, y, f=f: tone(f(x, y, 0))
        if cover == "cedar": shingles(b, "WoodGrey", f, W, L, wood, dict(silver=5, grey=5, brown=0.8), expo=expo or 0.135, overhang=0.05, tone=t, missing=missing, keep=free, wmin=0.09, wmax=0.24)
        else: shingles(b, "Concrete", f, W, L, wood, dict(silver=1, grey=1, brown=1, dark=1), expo=expo or 0.127, overhang=0.03, tone=t, missing=missing, keep=free, wmin=0.30, wmax=0.31, thick=0.0042, curl=0.0045, slip=0.004, ragged=0.0, tab=True)
        for (q, x0, x1, y0, y1, kind) in patches:
            if q != s: continue
            g = Frame(f(x0, y0, 0.018), f.x, f.y)
            if kind == "new": shingles(b, "WoodGrey", g, x1 - x0, y1 - y0, wood, dict(brown=3, new=1), expo=0.135, missing=0, tone=lambda x, y: 0.85 * np.ones((len(x), 3)))
            elif kind == "roll": X, Y = np.meshgrid(np.linspace(0, x1 - x0, 24), np.linspace(0, y1 - y0, 14)); grid(b, "Concrete", g(X, Y, 0.012 + 0.006 * fbm(np.stack([X / 0.3, Y / 0.3], -1), seed + 5)), np.stack([X / 2, -Y / 2], -1), np.array((0.30, 0.32, 0.29)) * (1 + 0.12 * noise(np.stack([X / 0.4, Y / 0.4], -1), 3))[..., None], two=0.004)
            else: corrugated(b, "Iron", g, x1 - x0, y1 - y0, lambda r, q_: (0.25, 0.125, 0.6), over=0.0, lift=lambda x, y, kk, i, r: (r.uniform(0, 0.03), r.uniform(0, 0.05), 0, 0))
        if tails:                                                                                                                    # rafters, their tails showing
            xs = np.arange(0.18, W - 0.1, 0.56); n = len(xs); timbers(b, f(xs, 0 * xs + 0.03, -0.085), f(xs, 0 * xs + L - 0.05, -0.085), 0.045, 0.125, up=f.z, share=dict(brown=2, grey=1), tint=np.asarray(rt) * 0.9 if rake else 0.9, ns=3)
        for x, sx in ((0.014, -1), (W - 0.014, 1)):                                                                                  # bargeboards
            j = [0.0]
            while L - j[-1] > 0.02: j.append(min(j[-1] + rng.uniform(2.6, 4.2), L))
            for p, q in zip(j[:-1], j[1:]): timbers(b, f(x, p, -rake_drop)[None], f(x, q - 0.003, -rake_drop)[None], 0.17, 0.024, up=f.x * sx, sheet=WHITE(), wear=rw, tint=rt, mat="BoardsWhite", ns=8, wob=0.0025)
    if ridge:
        c = V(x_mid, yr, z_mid)
        for sg in (1, -1):
            dn = norm((0, -k, sg)); nn = norm((0, 1, sg * k)); j = [-W / 2 - 0.02]
            while W / 2 + 0.02 - j[-1] > 0.05: j.append(min(j[-1] + (rng.uniform(2.4, 3.9) if cover == "cedar" else 0.305), W / 2 + 0.02))
            a = np.array([c + dn * 0.072 + nn * 0.048 + V(p + 0.002, 0, 0) for p in j[:-1]]); e = np.array([c + dn * 0.072 + nn * 0.048 + V(q - 0.002, 0, 0) for q in j[1:]])
            if cover == "cedar": timbers(b, a, e, 0.155, 0.020, up=nn, share=dict(silver=3, grey=1), ns=7, wob=0.004)
            else: timbers(b, a, e + V(0.05, 0, 0), 0.155, 0.006, up=nn + V(0.03, 0, 0), share=dict(silver=1, grey=1), mat="Concrete", ns=1, tint=np.array((0.30, 0.31, 0.29)), bevel=0.001)
    return out, L


def gutter(b, a, c, r=0.062, tint=(0.95, 0.94, 0.90), sag=0.02, k=0):
    """A half-round eaves gutter of thin sheet between two points (its rim's height), sagging between its hooks."""
    a, c = np.asarray(a, float), np.asarray(c, float); n = max(8, int(np.linalg.norm(c - a) / 0.25)); t = np.linspace(0, 1, n + 1); d = norm(c - a); out = norm(np.cross(d, (0, 1, 0))); th = np.linspace(math.pi, 2 * math.pi, 11); P = a + (c - a) * t[:, None]; P[:, 1] += -sag * np.sin(np.pi * t) + 0.010 * noise(t[:, None] * 7, b.seed + k)
    pos = P[:, None] + r * (np.cos(th)[None, :, None] * out + np.sin(th)[None, :, None] * V(0, 1, 0)); L = t * np.linalg.norm(c - a); uv = np.stack([0.27 + 0.05 * np.linspace(0, 1, 11)[None] * np.ones((n + 1, 1)), 1 - np.mod(L, 3.95)[:, None] / SHEET * np.ones((1, 11))], -1); col = np.asarray(tint) * (0.95 - 0.25 * smooth(0.3, 1.0, noise(np.stack([L[:, None] / 0.7 * np.ones((1, 11)), th[None] * np.ones((n + 1, 1))], -1), k)))[..., None]
    grid(b, "Enamel", pos, uv, col, two=0.0015, flip=True)
    for u in np.linspace(0.04, 0.96, max(3, int(np.linalg.norm(c - a) / 0.9))): i = int(u * n); q = P[i]; w_ = d * 0.012; ring = q[None] + (r + 0.003) * (np.cos(th)[:, None] * out + np.sin(th)[:, None] * V(0, 1, 0)); tube(b, "Flat", ring, 0.004, 5, tint=(0.35, 0.33, 0.30))


def downspout(b, pts, r=0.036, tint=(0.92, 0.91, 0.87)):
    p = [np.asarray(q, float) for q in pts]; P = [p[0]]
    for i in range(1, len(p) - 1): u, v = norm(p[i - 1] - p[i]), norm(p[i + 1] - p[i]); P += [p[i] + u * 0.05, p[i] + (u + v) * 0.012, p[i] + v * 0.05]
    P.append(p[-1]); Q = [P[0]]
    for q in P[1:]: m = max(1, int(np.linalg.norm(q - Q[-1]) / 0.4)); s = Q[-1]; Q += [s + (q - s) * (i + 1) / m for i in range(m)]
    g = tube(b, "Enamel", Q, r, 12, uvm=4.0, tint=tint, caps=False); g["uv"][:, 0] = 0.30 + np.mod(g["uv"][:, 0], 0.15)


# ---- joinery -------------------------------------------------------------------------------------------------------------------

def shutter(b, f, x, y, w, h, tint=GREEN, z=0.030, turn=0.0, wear=0.45):
    """A louvred shutter; turn: hanging askew."""
    g = f.at(x + w / 2, y + h, z, turn); wh = WHITE(); st = 0.045; k = dict(sheet=wh, mat="BoardsWhite", up=f.z, wear=wear, tint=tint)
    for sx in (-w / 2 + st / 2, w / 2 - st / 2): timbers(b, g(sx, -h, 0)[None], g(sx, 0, 0)[None], st, 0.028, ns=4, wob=0.0012, **k)
    for yy, hh in ((-0.035, 0.07), (-h * 0.52, 0.06), (-h + 0.05, 0.10)): timbers(b, g(-w / 2 + st, yy, 0)[None], g(w / 2 - st, yy, 0)[None], hh, 0.026, ns=1, **k)
    n = int((h - 0.24) / 0.034); yy = -0.09 - (np.arange(n) + 0.5) * (h - 0.24) / n; ok = (np.abs(yy + h * 0.52) > 0.045) & (b.rng.random(n) > 0.02); yy = yy[ok]; m = len(yy); up = norm(f.z * 0.80 + g.y * 0.60); timbers(b, g(0 * yy - w / 2 + st, yy, 0), g(0 * yy + w / 2 - st, yy + b.rng.normal(0, 0.0012, m), 0), 0.043, 0.007, ns=1, bevel=0.0015, **dict(k, up=up))


def panel_door(b, glass, f, x, y, w, h, tint=(1, 1, 1), wear=0.3, lights=True, z=-0.05, knob=(0.30, 0.20, 0.07), ajar=0.0, case=(1, 1, 1), trim=0.12, trim_z=0.02):
    """A framed door with four sunk panels, or two panels under a glazed upper half; casing, threshold, knob."""
    wh = WHITE(); k = dict(sheet=wh, mat="BoardsWhite", wear=wear); T = 0.040
    for sx in (x - trim / 2, x + w + trim / 2): timbers(b, f(sx, y - 0.02, trim_z + 0.012)[None], f(sx, y + h, trim_z + 0.012)[None], trim, 0.024, up=f.z, tint=case, ns=6, wob=0.002, **k)
    timbers(b, f(x - trim - 0.02, y + h + 0.07, trim_z + 0.014)[None], f(x + w + trim + 0.02, y + h + 0.07, trim_z + 0.014)[None], 0.14, 0.028, up=f.z, tint=case, ns=4, **k); timbers(b, f(x - trim - 0.05, y + h + 0.152, trim_z + 0.03)[None], f(x + w + trim + 0.05, y + h + 0.152, trim_z + 0.03)[None], 0.024, 0.075, up=f.z, tint=case, ns=4, **k)
    for sx, nx in ((x + 0.008, 1), (x + w - 0.008, -1)): timbers(b, f(sx, y, -0.045)[None], f(sx, y + h, -0.045)[None], 0.15, 0.018, up=f.x * nx, tint=np.asarray(case) * 0.9, ns=2, **k)
    timbers(b, f(x, y + h - 0.008, -0.045)[None], f(x + w, y + h - 0.008, -0.045)[None], 0.15, 0.018, up=-f.y, tint=np.asarray(case) * 0.9, ns=1, **k); timbers(b, f(x - 0.02, y + 0.012, -0.02)[None], f(x + w + 0.02, y + 0.012, -0.02)[None], 0.20, 0.035, up=f.y, share=dict(grey=1, silver=1), ns=3)
    a, w1 = x + 0.018, w - 0.036; hinge = f(a, y, z); ax = f.x * math.cos(ajar) - f.z * math.sin(ajar); g = Frame(hinge, ax, f.y); y0, y1 = 0.035, h - 0.022; s = 0.11; mid = y0 + (y1 - y0) * 0.46
    for p, q in ((s / 2, y0), (w1 - s / 2, y0)): timbers(b, g(p, y0, 0)[None], g(p, y1, 0)[None], s, T, up=g.z, tint=tint, ns=5, wob=0.0012, **k)
    for yy, hh in ((y0 + 0.11, 0.22), (mid, 0.17), (y1 - 0.06, 0.12)): timbers(b, g(s, yy, 0)[None], g(w1 - s, yy, 0)[None], hh, T - 0.002, up=g.z, tint=tint, ns=2, **k)
    low = (y0 + 0.22, mid - 0.085); high = (mid + 0.085, y1 - 0.12); cx = w1 / 2
    for i, (p, q) in enumerate((low, high)):
        if i == 1 and lights:
            pane(glass, g, s, w1 - s, p, q, 0.0); folds(b, g, s - 0.01, w1 - s + 0.01, p, q + 0.02, -0.045, (0.52, 0.50, 0.44), 9, 0.010, seed=6); continue
        timbers(b, g(cx, p, 0)[None], g(cx, q, 0)[None], 0.10, T - 0.004, up=g.z, tint=tint, ns=2, **k)
        for c0, c1 in ((s, cx - 0.05), (cx + 0.05, w1 - s)): timbers(b, g((c0 + c1) / 2, p, -0.006)[None], g((c0 + c1) / 2, q, -0.006)[None], c1 - c0 + 0.004, 0.014, up=g.z, tint=np.asarray(tint) * 0.95, ns=2, **k); timbers(b, g((c0 + c1) / 2, p + 0.035, 0.002)[None], g((c0 + c1) / 2, q - 0.035, 0.002)[None], c1 - c0 - 0.07, 0.014, up=g.z, tint=tint, ns=2, bevel=0.007, **k)
    lathe(b, "Steel", Frame(g(w1 - 0.06, mid - 0.02, T / 2), g.x, g.z), [(0.026, 0), (0.024, 0.004), (0.011, 0.012), (0.010, 0.030), (0.024, 0.040), (0.029, 0.054), (0.024, 0.066), (0.0, 0.071)], 16, tint=knob)


def screen_door(b, f, x, y, w, h, z=0.012, ajar=0.35, tint=(1, 1, 1), wear=0.6):
    """The outer door: a light frame whose wire cloth is drawn as bars of a coarse mesh, standing ajar."""
    hinge = f(x + 0.01, y, z); ax = f.x * math.cos(ajar) + f.z * math.sin(ajar); g = Frame(hinge, ax, f.y); w = w - 0.02; k = dict(sheet=WHITE(), mat="BoardsWhite", wear=wear, up=g.z, tint=tint)
    for p in (0.035, w - 0.035): timbers(b, g(p, 0.02, 0)[None], g(p, h - 0.02, 0)[None], 0.07, 0.026, ns=5, wob=0.002, **k)
    for yy, hh in ((0.10, 0.16), (h * 0.40, 0.07), (h - 0.055, 0.07)): timbers(b, g(0.07, yy, 0)[None], g(w - 0.07, yy, 0)[None], hh, 0.025, ns=2, **k)
    timbers(b, g(0.07, 0.19, 0)[None], g(w - 0.07, h * 0.38, 0)[None], 0.03, 0.016, ns=2, **k)


def porch(b, f, x0, x1, y0, dep, y_wall, y_eave, posts, wear, tint=(1, 1, 1), rail=True, steps=(0.42, 0.62), roof="tin", seed=0, floor_tint=(0.62, 0.66, 0.68), gone=(), droop=0.0, ceiling=(0.80, 0.90, 0.88)):
    """A timber porch on frame f (the wall's plane): floor at y0, dep deep, lean-to roof from y_wall down to y_eave; posts: how many; gone: rail bays that are missing; droop: how far a corner has sunk."""
    rng = b.rng; mk = b.mark(); W = x1 - x0; wh = WHITE(); k = dict(sheet=wh, mat="BoardsWhite", wear=wear, tint=tint); n = int(W / 0.095); xs = x0 + (np.arange(n) + 0.5) * W / n; ends = dep + 0.045 + rng.normal(0, 0.004, n)
    w_ = np.clip(0.30 + 0.35 * smooth(0.2, 1.0, noise(xs[:, None] / 0.7, seed)) + 0.25 * np.exp(-((xs - (x0 + x1) / 2) / 0.7) ** 2), 0, 0.95); idx = wh.by_wear(rng, w_, 0.12); solids(b, "BoardsWhite", f(xs, y0 - 0.012 + rng.normal(0, 0.001, n), 0.0), f.z, f.y, L=ends, W=W / n - rng.uniform(0.002, 0.005, n), T=0.024, ns=9, cup=0.0012, wob=0.0018, strip=wh.strips(rng, idx, 0.75), v0=rng.uniform(0, 1.4, n), tint=np.asarray(floor_tint) * rng.uniform(0.85, 1.0, (n, 1)))
    timbers(b, f(x0, y0 - 0.12, dep - 0.02)[None], f(x1, y0 - 0.12, dep - 0.02)[None], 0.17, 0.035, up=f.z, ns=10, wob=0.003, **k)
    for sx, sg in ((x0 + 0.018, -1), (x1 - 0.018, 1)): timbers(b, f(sx, y0 - 0.12, 0.02)[None], f(sx, y0 - 0.12, dep - 0.04)[None], 0.17, 0.035, up=f.x * sg, ns=5, wob=0.002, **k)
    m = 7; xj = np.linspace(x0 + 0.5, x1 - 0.5, m); timbers(b, f(xj, 0 * xj + y0 - 0.10, 0 * xj), f(xj, 0 * xj + y0 - 0.10, 0 * xj + dep - 0.05), 0.045, 0.14, up=f.y, share=dict(dark=1, brown=1), ns=2)
    lattice(b, Frame(f(0, 0, dep - 0.03), f.x, f.y), x0 + 0.05, x1 - 0.05, -0.05, y0 - 0.20, wear + 0.15, tint, skip=((x0 + x1) / 2 - 0.75, (x0 + x1) / 2 + 0.75)); lattice(b, Frame(f(x0 + 0.02, 0, 0), f.z, f.y), 0.05, dep - 0.08, -0.05, y0 - 0.20, wear + 0.15, tint); g = Frame(f(x1 - 0.02, 0, dep), -f.z, f.y); lattice(b, g, 0.08, dep - 0.05, -0.05, y0 - 0.20, wear + 0.15, tint)
    grid(b, "Soil", f(*np.meshgrid([x0 + 0.05, x1 - 0.05], [0.03, 0.03]), np.array([[dep - 0.1] * 2, [0.0] * 2])), np.array([[(0, 0), (2, 0)], [(0, 1), (2, 1)]]), (0.45, 0.42, 0.38))
    # posts: square below and above, eight-sided between, with a small cap and brackets
    px = np.linspace(x0 + 0.09, x1 - 0.09, posts); yb = y_eave - 0.20
    for i, x in enumerate(px):
        g = Frame(f(x, y0, dep - 0.10), f.x, f.y); H = yb - y0; q = 0.105
        for (a, c, s) in ((0.0, 1.0, q), (H - 0.28, H, q)): timbers(b, g(0, a, 0)[None], g(0, c, 0)[None], s, s, up=g.z, ns=3, bevel=0.004, **k)
        pr = [(0.050, 1.0), (0.058, 1.03), (0.046, 1.06), (0.044, 1.10), (0.041, H - 0.40), (0.052, H - 0.34), (0.044, H - 0.31), (0.050, H - 0.28)]; mm = b.mark(); lathe(b, "BoardsWhite", g, pr, 14, tint=np.asarray(tint) * 0.97, uvm=4.0); kk = wh.by_wear(rng, np.array([wear]), 0.1)[0]
        for p in b.since(mm): p["uv"] = np.stack([(kk + 0.05 + 0.9 * np.mod(p["uv"][:, 0] * 12, 1.0)) / wh.n, 1 - (p["pos"][:, 1] - y0) / SHEET], -1)
        timbers(b, g(-0.075, H - 0.012, 0)[None], g(0.075, H - 0.012, 0)[None], 0.15, 0.024, up=g.y, ns=1, **k); timbers(b, g(-0.075, 0.02, 0)[None], g(0.075, 0.02, 0)[None], 0.15, 0.04, up=g.y, ns=1, **k)
        for sg in (-1, 1):
            if (i == 0 and sg < 0) or (i == posts - 1 and sg > 0): continue
            if rng.random() < 0.12: continue
            t = np.linspace(0, math.pi / 2, 7); pts = np.stack([sg * (0.052 + 0.36 * (1 - np.cos(t))), H - 0.36 * (1 - np.sin(t)) - 0.02], -1); A = np.array([g(p[0], p[1], 0) for p in pts[:-1]]); C = np.array([g(p[0], p[1], 0) for p in pts[1:]]); timbers(b, A, C, 0.055, 0.030, up=g.z, ns=1, **k)
    timbers(b, f(x0 - 0.02, yb + 0.09, dep - 0.10)[None], f(x1 + 0.02, yb + 0.09, dep - 0.10)[None], 0.18, 0.10, up=f.z, ns=12, wob=0.003, **k)
    for sx in (x0 + 0.03, x1 - 0.03): timbers(b, f(sx, yb + 0.09, 0.0)[None], f(sx, yb + 0.09, dep - 0.1)[None], 0.18, 0.05, up=f.x, ns=5, **k)
    # beaded boards under the roof, painted a pale blue-green
    nc = int(dep / 0.09); zc = (np.arange(nc) + 0.5) * dep / nc; timbers(b, f(0 * zc + x0 + 0.05, 0 * zc + yb + 0.19, zc), f(0 * zc + x1 - 0.05, 0 * zc + yb + 0.19, zc), dep / nc - 0.003, 0.014, up=-f.y, ns=6, wob=0.002, **dict(k, tint=np.asarray(tint) * np.asarray(ceiling)))
    # the roof
    ov = 0.24; run = dep + ov; rise = y_wall - y_eave; L = math.hypot(run, rise * run / dep); up = norm(f.y * rise / dep - f.z); g = Frame(f(x0 - ov, y_wall - rise * run / dep, run), f.x, up); WR = W + 2 * ov
    grid(b, "WoodGrey", np.array([[g(0, 0, -0.03), g(WR, 0, -0.03)], [g(0, L, -0.03), g(WR, L, -0.03)]]), [[[0.70, 0.1], [0.74, 0.1]], [[0.70, 0.4], [0.74, 0.4]]], (0.8, 0.75, 0.7), two=0.02)
    if roof == "tin": seam_roof(b, g, WR, L, seed)
    else: tn = moss_tone(seed, 0.3, 0.5); shingles(b, "WoodGrey", g, WR, L, WOOD(), dict(silver=4, grey=5, brown=0.5), expo=0.125, overhang=0.04, tone=lambda x, y: tn(g(x, y, 0)), missing=0.012)
    timbers(b, g(0, 0.01, -0.075)[None], g(WR, 0.01, -0.075)[None], 0.12, 0.022, up=-g.y, ns=14, wob=0.004, **k)
    for x, sg in ((0.012, -1), (WR - 0.012, 1)): timbers(b, g(x, 0, -0.075)[None], g(x, L, -0.075)[None], 0.12, 0.022, up=g.x * sg, ns=5, **k); P = np.array([f(x0 + 0.02 if sg < 0 else x1 - 0.02, yb + 0.18, dep - 0.08), f(x0 + 0.02 if sg < 0 else x1 - 0.02, yb + 0.18, 0.0), f(x0 + 0.02 if sg < 0 else x1 - 0.02, y_wall - 0.09, 0.0)]); b.add("BoardsWhite", P, np.repeat((f.x * sg)[None], 3, 0), [[0.31, 0.4], [0.33, 0.4], [0.33, 0.6]], np.asarray(tint) * 0.9, [(0, 2, 1)] if sg < 0 else [(0, 1, 2)])
    # rails with square balusters
    if rail:
        bays = [(f, px[i], px[i + 1], dep - 0.10) for i in range(posts - 1) if abs((px[i] + px[i + 1]) / 2 - (x0 + x1) / 2) > 0.3]; sidef = [(Frame(f(x0 + 0.09, 0, 0), f.z, f.y), 0.03, dep - 0.10, 0.0), (Frame(f(x1 - 0.09, 0, 0), f.z, f.y), 0.03, dep - 0.10, 0.0)]
        for i, (F, a, c, z) in enumerate(bays + sidef):
            if i in gone: continue
            a, c = a + 0.055, c - 0.055; timbers(b, F(a, y0 + 0.86, z)[None], F(c, y0 + 0.86, z)[None], 0.075, 0.045, up=F.y, ns=4, wob=0.002, **k); timbers(b, F(a, y0 + 0.13, z)[None], F(c, y0 + 0.13, z)[None], 0.045, 0.06, up=F.y, ns=4, wob=0.002, **k)
            m = int((c - a) / 0.115); q = a + (np.arange(m) + 0.5) * (c - a) / m; q = q[rng.random(m) > 0.07]; timbers(b, F(q, 0 * q + y0 + 0.16, 0 * q + z), F(q + rng.normal(0, 0.004, len(q)), 0 * q + y0 + 0.84, 0 * q + z), 0.030, 0.030, up=F.z, ns=1, bevel=0.003, **k)
    # steps
    cx = (x0 + x1) / 2; n = max(1, int(round(y0 / 0.18)) - 1); r = y0 / (n + 1); t = 0.29
    for i in range(n):
        yy = y0 - (i + 1) * r; zz = dep + 0.05 + t * (i + 0.5); wr = np.clip(rng.normal(0.72, 0.08), 0, 0.95)
        for q in (-0.076, 0.076): timbers(b, f(cx - 0.72, yy - 0.02 + rng.normal(0, 0.003), zz + q)[None], f(cx + 0.72, yy - 0.02 + rng.normal(0, 0.004), zz + q)[None], 0.146, 0.038, up=f.y, ns=6, wob=0.002, **dict(k, wear=wr, tint=floor_tint))
        timbers(b, f(cx - 0.70, yy - 0.10, dep + 0.05 + t * i + 0.012)[None], f(cx + 0.70, yy - 0.10, dep + 0.05 + t * i + 0.012)[None], r - 0.04, 0.02, up=f.z, ns=3, **k)
    for sx in (cx - 0.70, cx + 0.70): timbers(b, f(sx, y0 - 0.10, dep + 0.02)[None], f(sx, -0.06, dep + 0.05 + t * n + 0.02)[None], 0.24, 0.036, up=f.x, share=dict(grey=2, silver=1), ns=3)
    if droop:
        for p in b.since(mk): q = p["pos"]; r_ = (q - f.o); u, v = r_ @ f.x, r_ @ f.z; p["pos"] = q - V(0, 1, 0) * (droop * smooth(x0 + W * 0.45, x1, u) * smooth(0.0, dep, v))[:, None]


def lattice(b, f, x0, x1, y0, y1, wear, tint, step=0.098, skip=None):
    """Crossed laths under a porch, some broken."""
    rng = b.rng; A, C = [], []
    for sg, z in ((1, 0.0), (-1, 0.009)):
        for c in np.arange(x0 - (y1 - y0), x1 + (y1 - y0), step):
            p0, p1 = (c, c + (y1 - y0)) if sg > 0 else (c + (y1 - y0), c); lo, hi = 0.0, 1.0; dx = p1 - p0
            for lim, s in ((x0, 1), (x1, -1)):
                u = (lim - p0) / dx
                if (dx * s) > 0: lo = max(lo, u)
                else: hi = min(hi, u)
            if hi - lo < 0.15 or rng.random() < 0.05: continue
            if rng.random() < 0.05: hi = lo + (hi - lo) * rng.uniform(0.4, 0.8)
            a, e = (p0 + dx * lo, y0 + (y1 - y0) * lo), (p0 + dx * hi, y0 + (y1 - y0) * hi)
            if skip and skip[0] < (a[0] + e[0]) / 2 < skip[1]: continue
            A.append(f(a[0], a[1], z)); C.append(f(e[0], e[1], z))
    if A: timbers(b, np.array(A), np.array(C), 0.032, 0.008, up=f.z, sheet=WHITE(), wear=min(wear, 0.95), tint=tint, mat="BoardsWhite", ns=1, bevel=0.001, caps=(False, False))
    for yy in (y1 - 0.02,): timbers(b, f(x0, yy, 0.016)[None], f(x1, yy, 0.016)[None], 0.05, 0.016, up=f.z, sheet=WHITE(), wear=min(wear, 0.95), tint=tint, mat="BoardsWhite", ns=4)


def seam_roof(b, f, width, length, seed, pan=0.48, col=2, tint=(0.90, 0.88, 0.84)):
    """Painted standing-seam tin: pans a little buckled between folded seams, rust along the eave. col: the enamel sheet's column."""
    n = max(1, int(round(width / pan))); p = width / n; rng = b.rng
    for i in range(n):
        X, Y = np.meshgrid(np.linspace(0.006, p - 0.006, 9), np.linspace(-0.03, length, 22)); e = np.sin(np.pi * X / p); Z = 0.004 + e * (0.006 * fbm(np.stack([(X + i * p) / 0.5, Y / 0.7], -1), seed + 3) + 0.002); u = (np.array((0, 0.25, 0.5, 0.75))[col] + (0.03 + 0.6 * X / p * 0.36 + rng.uniform(0, 0.02))); v0 = rng.uniform(0, 1.4); c = np.asarray(tint) * (0.96 - 0.25 * smooth(0.5, -0.03, Y) * (0.5 + 0.5 * noise(np.stack([(X + i * p) / 0.15, Y / 0.3], -1), seed)))[..., None]
        grid(b, "Enamel", f(X + i * p, Y, Z), np.stack([u, 1 - (v0 + Y) / SHEET], -1), c, two=0.001)
    q = np.arange(n + 1) * p; q[0] += 0.01; q[-1] -= 0.01; m = len(q); a, e = f(q, 0 * q - 0.03, 0 * q + 0.014), f(q, 0 * q + length, 0 * q + 0.014); d = norm(e - a); solids(b, "Enamel", a, d, f.x, L=length + 0.03, W=0.028, T=0.007, ns=6, wob=0.0015, bevel=0.001, strip=((0, 0.25, 0.5, 0.75)[col] + 0.02 + 0 * q, (0, 0.25, 0.5, 0.75)[col] + 0.03 + 0 * q), v0=rng.uniform(0, 1.4, m), tint=np.asarray(tint) * 0.92)


def crack(b, f, pts, z, w=0.006, tint=(0.05, 0.035, 0.028), seed=0):
    """A crack in plaster: a dark ribbon that wanders and thins out, a hair above the wall."""
    P = np.array(pts, float); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); n = max(8, int(L[-1] / 0.02)); s = np.linspace(0, L[-1], n); q = np.stack([np.interp(s, L, P[:, 0]), np.interp(s, L, P[:, 1])], -1); r = b.rng.random() * 99
    q = q + np.stack([0.020 * fbm((s / 0.12 + r)[:, None], seed + 3, 3), 0.014 * fbm((s / 0.10 + r + 31)[:, None], seed + 4, 3)], -1); d = np.gradient(q, axis=0); d = d / np.linalg.norm(d, axis=1, keepdims=True); nn = np.stack([-d[:, 1], d[:, 0]], -1); hw = 0.5 * w * np.clip(np.sin(np.pi * np.linspace(0.12, 0.98, n)) * (0.8 + 0.7 * noise((s / 0.05 + r)[:, None], seed)), 0.12, 1.6)[:, None]
    A, C = q - nn * hw, q + nn * hw; grid(b, "Flat", np.stack([f(A[:, 0], A[:, 1], z), f(C[:, 0], C[:, 1], z)], 1), np.zeros((n, 2, 2)), tint, flip=True)


def rooms(b, w, d, y0, y1, holes, wall=(0.72, 0.66, 0.52), floor=(0.55, 0.42, 0.30), t=0.15, mid=0.35):
    """A plain, dim interior: plastered walls with the window holes, a board floor, a ceiling, and a partition so that nobody looks right through the house."""
    S = sides(w, d)
    for nm, (f, W) in S.items(): panel(b, "Concrete", f, t, W - t, y0, y1, -t, holes=holes.get(nm, ()), tint=np.asarray(wall), out=False, cell=1.2, uvm=3.0)
    a, c = w / 2 - t, d / 2 - t; F = Frame((-a, y0, c), (1, 0, 0), (0, 0, -1)); X, Y = np.meshgrid(np.linspace(0, 2 * a, 3), np.linspace(0, 2 * c, 3)); grid(b, "WoodGrey", F(X, Y, 0), np.stack([0.64 + 0.05 * X / a, Y / 6], -1), floor); grid(b, "Concrete", F(X, Y, y1 - y0), np.stack([X / 3, Y / 3], -1), np.asarray(wall) * 1.1, flip=True)
    g = Frame((-a, 0, -mid * 0), (1, 0, 0), (0, 1, 0)); panel(b, "Concrete", g, 0, 2 * a, y0, y1, -0.06, holes=[(2 * a * 0.30, 2 * a * 0.30 + 0.9, y0, y0 + 2.05)], tint=np.asarray(wall) * 0.9, cell=2, uvm=3.0); panel(b, "Concrete", g, 0, 2 * a, y0, y1, -0.14, holes=[(2 * a * 0.30, 2 * a * 0.30 + 0.9, y0, y0 + 2.05)], tint=np.asarray(wall) * 0.9, out=False, cell=2, uvm=3.0)


def table_lamp(b, p, s=1.0, shade=(0.55, 0.47, 0.32)):
    """A lamp on a small table, seen dimly behind a window."""
    f = Frame(p, (1, 0, 0), (0, 1, 0)); box(b, "WoodGrey", f, 0, 0.70, 0, 0.62, 0.03, 0.45, WOOD(), 10, tint=(0.7, 0.6, 0.5))
    for x in (-0.27, 0.27):
        for z in (-0.18, 0.18): box(b, "WoodGrey", f, x, 0.35, z, 0.045, 0.69, 0.045, WOOD(), 10, tint=(0.6, 0.5, 0.42))
    g = Frame(f(0.05, 0.715, 0), f.x, f.y); lathe(b, "Flat", g, [(0.0, 0.0), (0.08, 0.0), (0.075, 0.02), (0.03, 0.05), (0.06, 0.14), (0.05, 0.22), (0.015, 0.28), (0.012, 0.36), (0, 0.36)][1:], 20, tint=(0.10, 0.16, 0.14)); lathe(b, "Cloth", g, [(0.17, 0.32), (0.10, 0.54)], 28, tint=shade); lathe(b, "Cloth", g, [(0.098, 0.54), (0.168, 0.32)], 28, tint=np.asarray(shade) * 0.8)


def bench(b, f, x, z, L=1.7, tint=(1, 1, 1), wear=0.55):
    """A slatted bench against the wall."""
    k = dict(sheet=WHITE(), mat="BoardsWhite", wear=wear, tint=tint)
    for i in range(4): timbers(b, f(x - L / 2, 0.43 + 0.004 * i, z + 0.10 + 0.105 * i)[None], f(x + L / 2, 0.43 + 0.004 * i, z + 0.10 + 0.105 * i)[None], 0.088, 0.022, up=f.y, ns=6, wob=0.002, **k)
    for i in range(4): timbers(b, f(x - L / 2, 0.56 + 0.105 * i, z + 0.055 - 0.018 * i)[None], f(x + L / 2, 0.56 + 0.105 * i, z + 0.055 - 0.018 * i)[None], 0.085, 0.020, up=f.z + 0.15 * f.y, ns=6, wob=0.002, **k)
    for q in (x - L / 2 + 0.12, x + L / 2 - 0.12):
        timbers(b, f(q, 0.0, z + 0.44)[None], f(q, 0.42, z + 0.44)[None], 0.05, 0.05, up=f.z, ns=1, **k); timbers(b, f(q, 0.0, z + 0.11)[None], f(q, 0.95, z - 0.03)[None], 0.05, 0.05, up=f.z, ns=2, **k); timbers(b, f(q, 0.40, z + 0.05)[None], f(q, 0.40, z + 0.47)[None], 0.05, 0.04, up=f.x, ns=1, **k); timbers(b, f(q, 0.64, z + 0.02)[None], f(q, 0.64, z + 0.48)[None], 0.06, 0.025, up=f.y, ns=1, **k); timbers(b, f(q, 0.42, z + 0.455)[None], f(q, 0.63, z + 0.455)[None], 0.045, 0.035, up=f.z, ns=1, **k)


def aerial(b, p, h=2.4, turn=0.4):
    """A 1960s television aerial, one element bent, its lead hanging down."""
    f = Frame(p, (1, 0, 0), (0, 1, 0)); c = (0.42, 0.43, 0.43); tube(b, "Steel", [f(0, -0.6, 0), f(0.01, h * 0.5, 0), f(0.03, h, 0.0)], 0.017, 8, tint=c); g = Frame(f(0.03, h - 0.08, 0), (math.cos(turn), 0, math.sin(turn)), (0, 1, 0)); tube(b, "Steel", [g(-0.75, 0, 0), g(0.95, 0.02, 0)], 0.011, 6, tint=c)
    for i, x in enumerate(np.linspace(-0.7, 0.9, 9)): l = 0.78 - 0.045 * i; bend = 0.22 if i == 6 else 0.02; tube(b, "Steel", [g(x, 0.012 - bend, -l), g(x, 0.015, 0), g(x, 0.012 - 0.01 * i % 0.02, l)], 0.0055, 5, tint=c)
    for a in range(3): t = a * 2.1 + 0.5; tube(b, "Flat", [f(0.015, h * 0.72, 0), f(math.cos(t) * 1.6, -0.55 - 0.3 * (a == 1), math.sin(t) * 1.25)], 0.0022, 4, tint=(0.2, 0.18, 0.16), caps=False)


# ---- the white farmhouse ----------------------------------------------------------------------------------------------------------

def white(variant="a"):
    A = variant == "a"; V_ = dict(seed=1905, weather=(-0.65, 0.76), base=0.0) if A else dict(seed=1912, weather=(1.0, 0.1), base=0.14); b, glass = Build(V_["seed"]), Build(V_["seed"] + 1); rng = b.rng; w, d = 11.0, 9.0; pl, ye, k = 0.55, 3.85, math.tan(math.radians(35)); yr = ye + d / 2 * k; S = sides(w, d); wh = WHITE(); wx, wz = V_["weather"]; sg = dict(front=(0, 1), back=(0, -1), right=(1, 0), left=(-1, 0)); hd, hw = d / 2, w / 2

    def wear_on(nm):
        ex = max(0.0, sg[nm][0] * wx + sg[nm][1] * wz); sd = V_["seed"] + "front back right left".split().index(nm) * 7
        return lambda x, y: np.clip(V_["base"] + 0.05 + 0.20 * ex + 0.24 * noise(np.stack([np.asarray(x, float) / 2.9, np.asarray(y, float) / 1.7], -1), sd) + 0.10 * noise(np.stack([np.asarray(x, float) / 0.9, np.asarray(y, float) / 0.3], -1), sd + 1) + 0.24 * smooth(1.35, 0.55, y) * (0.5 + ex) + 0.10 * smooth(ye - 1.2, ye, y) * -1, 0.02, 0.97)
    sill = pl + 0.85; ww, wh_ = 1.1, 1.45; xs = (hw - 0.31 * w - ww / 2, hw + 0.31 * w - ww / 2); door = (hw - 0.5, hw + 0.5, pl, pl + 2.1); W4 = {"front": [(x, x + ww, sill, sill + wh_) for x in xs], "back": [(x, x + ww, sill, sill + wh_) for x in (xs[0], hw - ww / 2, xs[1])]}
    zc = -0.15 * d; W4["right"] = [(hd - zc - 0.5, hd - zc + 0.5, sill, sill + 1.4), (hd - 0.4, hd + 0.4, ye + 0.25, ye + 1.25)]; W4["left"] = [(hd + zc - 0.5, hd + zc + 0.5, sill, sill + 1.4), (hd - 0.4, hd + 0.4, ye + 0.25, ye + 1.25)]; holes = {n: list(v) for n, v in W4.items()}; holes["front"] = holes["front"] + [door]

    # ---- the walls
    ch = (hd - 0.18 * d - 0.62, hd - 0.18 * d + 0.62)          # where the chimney stands on the right-hand wall (its frame runs from front to back)
    for nm, (f, W) in S.items():
        gable = nm in ("right", "left"); trim = 0.105; hs = [(h[0] - trim * 0.9, h[1] + trim * 0.9, h[2] - (0.11 if h is not door else 0.0), h[3] + 0.115) for h in holes[nm]]; y0 = pl - 0.02
        topf = (lambda x, W=W: ye - 0.02 + np.minimum(np.asarray(x, float), W - np.asarray(x, float)) * k - 0.05) if gable else (lambda x: 0 * np.asarray(x, float) + ye - 0.05); panel(b, "WoodGrey", f, 0.02, W - 0.02, y0, topf, -0.012, holes=holes[nm], tint=(0.5, 0.46, 0.42), cell=1.0)
        if gable: clapboards(b, f, 0.10, W - 0.10, y0 + 0.135, yr - 0.12, wh, holes=hs, wear=wear_on(nm), left=lambda y: max(0.0, (y - ye + 0.10) / k), right=lambda y, W=W: W - max(0.0, (y - ye + 0.10) / k), missing=0.004 if A else 0.012)
        else: clapboards(b, f, 0.10, W - 0.10, y0 + 0.135, ye - 0.25, wh, holes=hs, wear=wear_on(nm), missing=0.003 if A else 0.010)
        ex = max(0.0, sg[nm][0] * wx + sg[nm][1] * wz); wr = 0.17 + 0.28 * ex + V_["base"]; timbers(b, f(0, y0 + 0.07, 0.012)[None], f(W, y0 + 0.07, 0.012)[None], 0.15, 0.024, up=f.z, sheet=wh, wear=min(wr + 0.2, 0.9), mat="BoardsWhite", ns=16, wob=0.002)
        g = Frame(f(0, y0 + 0.155, 0.024), f.x, norm(f.y - 0.25 * f.z)); timbers(b, g(-0.02, 0, 0)[None], g(W + 0.02, 0, 0)[None], 0.055, 0.020, up=norm(f.y * 1.0 + 0.3 * f.z), sheet=wh, wear=min(wr + 0.25, 0.9), mat="BoardsWhite", ns=16)
        for x in (0.055, W - 0.055):
            j = y0 + 2.3 + rng.uniform(-0.3, 0.3); top = ye - 0.04
            for p, q in ((y0 + 0.17, j), (j + 0.003, top)): timbers(b, f(x, p, 0.022)[None], f(x, q, 0.022)[None], 0.115, 0.026, up=f.z, sheet=wh, wear=min(wr, 0.9), mat="BoardsWhite", ns=8, wob=0.002, v0=p)
        if not gable: timbers(b, f(0.0, ye - 0.14, 0.018)[None], f(W, ye - 0.14, 0.018)[None], 0.24, 0.026, up=f.z, sheet=wh, wear=max(wr - 0.15, 0.05), mat="BoardsWhite", ns=16, wob=0.002)
        else:
            Lg = math.hypot(hd, hd * k)
            for sx in (1, -1): a = f(0 if sx > 0 else W, ye - 0.115, 0.018); c = f(W / 2, yr - 0.115, 0.018); timbers(b, a[None], c[None], 0.16, 0.024, up=f.z, sheet=wh, wear=max(wr - 0.1, 0.05), mat="BoardsWhite", ns=12, wob=0.002)
        cur = ("panels", "shade", "half", "panels"); cl = ((0.55, 0.52, 0.44), (0.60, 0.55, 0.42), (0.52, 0.42, 0.40), (0.50, 0.52, 0.48))
        for i, h in enumerate(W4[nm]):
            up = h[2] > ye; bd = (not A) and ((nm == "left" and i == 1) or (nm == "back" and i == 1)); c = int(rng.integers(4)); window(b, f, h[0], h[2], h[1] - h[0], h[3] - h[2], wh, glass=glass, bars=(2, 1) if A else (1, 1), wear=min(wr + 0.08, 0.85), trim=trim, curtain=cur[c] if not up else "shade", cloth=cl[c], shade=rng.uniform(0.25, 0.6), broken=0 if A or rng.random() < 0.6 else 1, trim_z=0.006, boarded=bd, open_=0.18 if (A and nm == "back" and i == 0) else 0.0)
            if not up and (A or nm == "front"):
                for sx, q in ((h[0] - trim - 0.44, 0), (h[1] + trim + 0.02, 1)):
                    if nm == "right" and sx + 0.42 > ch[0] - 0.1 and sx < ch[1] + 0.1: continue
                    if not A and rng.random() < 0.35: continue
                    shutter(b, f, sx, h[2] - 0.02, 0.42, h[3] - h[2] + 0.04, z=0.043, turn=(0.0 if A or q == 0 else 0.055), wear=0.45 if A else 0.62)
    f, W = S["front"]; panel_door(b, glass, f, door[0], pl, 1.0, 2.1, tint=(0.36, 0.44, 0.40) if A else (1, 1, 1), wear=0.35 if A else 0.5, z=-0.055); screen_door(b, f, door[0], pl, 1.0, 2.08, z=0.03, ajar=0.10 if A else 0.55)
    rooms(b, w, d, pl, ye - 0.35, {n: [h for h in v if h[2] < ye] for n, v in holes.items()}, wall=(0.70, 0.66, 0.56) if A else (0.58, 0.66, 0.60))
    for x in (xs[0] + ww / 2 - hw, xs[1] + ww / 2 - hw)[: 2 if A else 1]: table_lamp(b, (x + 0.1, pl, hd - 0.75))

    # ---- the roof: boxed eaves
    tn = moss_tone(V_["seed"], shade_front=0.75 if A else 0.25, amount=0.75 if A else 0.55, base=(1, 1, 1) if A else (0.285, 0.305, 0.285)); og, oe = 0.35, 0.5
    fr, L = gable_roof(b, w, d, ye + 0.02, yr + 0.02, oe, og, "cedar" if A else "asphalt", tn, seed=V_["seed"], tails=False, missing=0.006 if A else 0.012, rake=((1, 1, 1), 0.35 + V_["base"]), patches=[(0, 7.6, 9.4, 1.6, 3.1, "new"), (1, 2.0, 4.1, 0.4, 2.0, "tin")] if A else [(0, 2.2, 4.4, 1.9, 3.3, "roll"), (0, 8.9, 10.1, 0.5, 1.6, "roll")])
    for s, F in enumerate(fr):
        sgz = 1 if s == 0 else -1; W2 = w + 2 * og; ye2 = ye - k * oe; g = Frame((-sgz * W2 / 2, 0, sgz * hd), (sgz, 0, 0), (0, 1, 0)); n = 5; zz = 0.03 + (np.arange(n) + 0.5) * (oe - 0.03) / n; timbers(b, g(0 * zz + 0.01, 0 * zz + ye2 - 0.10, zz), g(0 * zz + W2 - 0.01, 0 * zz + ye2 - 0.10, zz), (oe - 0.03) / n - 0.003, 0.018, up=-g.y, sheet=wh, wear=0.25 + V_["base"], mat="BoardsWhite", ns=14, wob=0.002)
        timbers(b, g(0, ye2 - 0.055, oe - 0.012)[None], g(W2, ye2 - 0.055, oe - 0.012)[None], 0.17, 0.024, up=g.z, sheet=wh, wear=0.45 + V_["base"], mat="BoardsWhite", ns=20, wob=0.003)
        gx = 0 if A or s else 1; a, c = g(0.02, ye2 - 0.005, oe + 0.068), g(W2 - 0.02, ye2 - 0.03, oe + 0.068)
        if not gx: gutter(b, a, c, k=s)
        else: gutter(b, a, a + (c - a) * 0.52, k=s); gutter(b, a + (c - a) * 0.535 + V(0, -0.02, 0), c + V(0, -0.42, 0.10), k=s + 3, sag=0.05)
        q = c if not gx else a; e = W2 - 0.30 if not gx else 0.30; downspout(b, [g(e, ye2 - 0.07, oe + 0.068), g(e, ye2 - 0.16, oe + 0.068), g(e - (0.13 if not gx else -0.13), ye2 - 0.52, 0.085), g(e - (0.13 if not gx else -0.13), 0.28, 0.085), g(e - (0.13 if not gx else -0.13), 0.12, 0.30)])
        for x, sx in ((0.012, -1), (W2 - 0.012, 1)): P = np.array([g(x, ye2 - 0.11, 0.0), g(x, ye2 - 0.11, oe), g(x, ye2 - 0.02, oe), g(x, ye + 0.0, 0.0)]); b.add("BoardsWhite", P, np.repeat((g.x * sx)[None], 4, 0), [[0.16, 0.4], [0.18, 0.4], [0.18, 0.5], [0.16, 0.5]], (0.92, 0.92, 0.92), [(0, 1, 2), (0, 2, 3)] if sx < 0 else [(0, 2, 1), (0, 3, 2)])

    # ---- the porch
    pw = 0.62 * w; porch(b, f, hw - pw / 2, hw + pw / 2, pl, 2.4, 3.42, 2.98, 4, 0.40 if A else 0.62, roof="tin" if A else "cedar", seed=V_["seed"], gone=() if A else (0, 3), droop=0.0 if A else 0.09)
    bench(b, Frame(f(0, pl, 0.03), f.x, f.y), hw + 2.15 if A else hw - 2.2, 0.08, wear=0.5 if A else 0.75)

    # ---- the chimney, outside the right-hand wall
    zc = 0.18 * d; x0 = hw + 0.03; sh = lambda kk, n: (0, 0, 0); y1 = 2.75
    brick_stack(b, x0, hw + 0.875, zc - 0.62, zc + 0.62, -0.10, y1); steps = 9
    for i in range(steps): s = 0.030 * (i + 1); brick_stack(b, x0, hw + 0.875 - s * 0.55, zc - 0.62 + s, zc + 0.62 - s, y1 + i * 0.0677, y1 + (i + 1) * 0.0677)
    y2 = y1 + steps * 0.0677; x1, hz = hw + 0.875 - 0.030 * steps * 0.55, 0.62 - 0.030 * steps; top = yr + 0.95; n = int(round((top - y2) / 0.0677)); grow = lambda kk, n: (lambda s: (s, s, s))({n - 5: 0.022, n - 4: 0.044, n - 3: 0.066, n - 2: 0.066, n - 1: 0.030}.get(kk, 0.0)); brick_stack(b, x0, x1, zc - hz, zc + hz, y2, y2 + n * 0.0677, soot_from=yr + 0.2, grow=grow); chimney_top(b, (x0 + x1) / 2, zc, x1 - x0 + 0.06, 2 * hz + 0.06, y2 + n * 0.0677, 2 if A else 1)
    for y in (2.9, 5.0): tube(b, "Flat", [(x0 - 0.02, y, zc - hz - 0.02), (x1 + 0.012, y, zc - hz - 0.02), (x1 + 0.012, y, zc + hz + 0.02), (x0 - 0.02, y, zc + hz + 0.02)], 0.007, 5, tint=RUST)
    aerial(b, ((x0 + x1) / 2 - 0.25, top + 0.1, zc - hz - 0.05), 2.3, 0.5 if A else 1.4)

    # ---- the meter, the ground, what stands about
    g, W = S["left"]; mx = 7.4; tube(b, "Steel", [g(mx, 0.0, 0.07), g(mx, 1.35, 0.07)], 0.022, 8, tint=(0.40, 0.41, 0.41)); box(b, "Steel", g, mx, 1.55, 0.09, 0.22, 0.36, 0.11, tint=(0.36, 0.38, 0.37), bevel=0.008); lathe(b, "Steel", Frame(g(mx, 1.60, 0.145), g.x, g.z), [(0.085, 0), (0.085, 0.03), (0.078, 0.10), (0.05, 0.125), (0, 0.13)], 20, tint=(0.30, 0.33, 0.33)); tube(b, "Steel", [g(mx, 1.73, 0.07), g(mx, 4.6, 0.07), g(mx, 4.72, 0.12), g(mx, 4.70, 0.20)], 0.022, 8, tint=(0.40, 0.41, 0.41))
    for nm, (F, W2) in S.items(): footing(b, Frame(F(-0.03, 0, 0), F.x, F.y), W2 + 0.06, pl - 0.03, proud=0.035, back=0.25, k=1)
    skirt(b, w + 0.1, d + 0.1, (0.35, 1.1), 0.06); litter(b, w, d, 220, reach=1.0)
    if A: import buildings_yard as Y; Y.place(b, Y.tank, (-hw - 1.7 + 5.2, 0, -hd - 2.0), 4); Y.place(b, Y.stack_of_wood, (hw - 2.6, 0, -hd - 0.45), 0, L=2.6)
    else: import buildings_yard as Y; Y.place(b, Y.stack_of_wood, (-hw + 2.9, 0, -hd - 0.5), 0, L=3.4); Y.place(b, Y.tank, (hw - 2.4, 0, -hd - 2.4), -6)
    ground_dirt(b, amount=0.75, height=0.45); sag = 0.05 if A else 0.09

    def settle(p):
        q = p.copy(); x, y, z = p[:, 0], p[:, 1], p[:, 2]; t = np.clip(x / hw, -1.1, 1.1); near = np.abs(x) < hw + 0.40; hgt = smooth(ye * 0.9, yr, y) * near
        q[:, 1] -= sag * (1 - np.minimum(t * t, 1.0)) * hgt + (0.02 if A else 0.04) * noise(np.stack([x / 3.1, z / 3.7], -1), 81) * smooth(0.6, ye, y); q[:, 2] += (0.004 if A else -0.008) * y * near + 0.012 * noise(np.stack([x / 2.1, y / 2.4], -1), 82) * smooth(0.6, ye, y) * near; return q
    b.warp(settle); glass.warp(settle); return b, glass, dict(name="house_white_" + variant, replaces={"a": "House-white (-330.4, 304.8)", "b": "the white house at (-671.6, -63.3)"}[variant])


# ---- the salmon-coloured house -----------------------------------------------------------------------------------------------------

def orange(variant="a"):
    A = variant == "a"; V_ = dict(seed=1910, weather=(0.2, 0.98)) if A else dict(seed=1928, weather=(0.61, -0.8)); b, glass = Build(V_["seed"]), Build(V_["seed"] + 1); rng = b.rng; w, d = 10.0, 9.0; pl, ye, yr = 0.42, 3.02, 7.12; k = (yr - ye) / (d / 2); S = sides(w, d); hw, hd = w / 2, d / 2; wh = WHITE(); frame_t = (0.42, 0.47, 0.41) if A else (0.50, 0.42, 0.32)
    sill = pl + 0.80; door = (hw - 0.5, hw + 0.5, pl, pl + 2.02); xs = (hw - 0.31 * w - 0.5, hw + 0.31 * w - 0.5); W4 = dict(front=[(x, x + 1.0, sill, sill + 1.22) for x in xs], back=[(x, x + 1.0, sill, sill + 1.22) for x in (xs[0], hw - 0.5, xs[1])])
    for nm in ("right", "left"): c = hd + 0.15 * d * (1 if nm == "right" else -1); W4[nm] = [(c - 1.55, c - 0.25, sill + 0.22, sill + 1.22), (hd + (1.55 if nm == "right" else -2.35), hd + (2.35 if nm == "right" else -1.55), sill, sill + 1.22), (hd - 0.42, hd + 0.42, ye + 0.70, ye + 2.0)]
    W4["right"][0] = (hd - 1.9, hd - 0.6, sill + 0.22, sill + 1.22); W4["left"][0] = (hd + 0.6, hd + 1.9, sill + 0.22, sill + 1.22); holes = {n: list(v) for n, v in W4.items()}; holes["front"] = holes["front"] + [door]; worn = ("right", "left") if A else ("left", "right", "back")

    def shade(nm):
        sd = V_["seed"] + "front back right left".split().index(nm)
        def fn(x, y):
            p = np.stack([x, y], -1); v = 0.95 + 0.05 * noise(p / 1.7, sd) + 0.03 * noise(p / 0.35, sd + 1); drip = smooth(0.2, 0.9, noise(np.stack([x / 0.16, y / 3.0], -1), sd + 2)) * smooth(2.0, 3.0, y) * 0.10; low = 0.16 * smooth(1.3, 0.45, y) * (0.7 + 0.5 * noise(p / 0.5, sd + 3)); c = np.clip(v - drip - low, 0.4, 1.0)[:, None] * np.ones(3)
            for h in W4[nm]: m = smooth(0.02, 0.0, np.maximum(h[0] - x, x - h[1])) * smooth(h[2] - 1.1, h[2] - 0.05, y) * (y < h[2]); r = m * np.clip(0.5 + 0.8 * noise(np.stack([x / 0.09, y / 2.0], -1), sd + 5), 0, 1); c = c * (1 - r[:, None] * np.array([0.22, 0.24, 0.22]))
            return c
        return fn
    for nm, (f, W) in S.items():
        gable = nm in ("right", "left"); top = (lambda x, W=W: ye + np.minimum(np.asarray(x, float), W - np.asarray(x, float)) * k - 0.02) if gable else ye - 0.02; mat = "StuccoWorn" if nm in worn else "Stucco"; panel(b, mat, f, 0, W, pl - 0.06, top, 0.0, holes=holes[nm], uvm=8.0 if mat == "StuccoWorn" else 4.0, cell=0.09, bump=0.011, shade=shade(nm))
        if mat == "StuccoWorn": b.parts[-1]["uv"] += rng.random(2)
        # the concrete band at the foot
        X, Y = np.meshgrid(np.linspace(-0.03, W + 0.03, 90), np.linspace(-0.2, pl, 9)); Z = 0.028 + 0.010 * fbm(np.stack([X / 0.5, Y / 0.4], -1), V_["seed"] + 4); Y = Y + (Y > pl - 0.01) * 0.02 * noise(X[..., None] / 0.4, 3); grid(b, "Concrete", f(X, Y, Z), np.stack([X / 2, -Y / 2], -1), np.clip(0.92 + 0.10 * noise(np.stack([X / 0.6, Y / 0.3], -1), 5), 0.4, 1)[..., None] * np.array([0.95, 0.90, 0.84])); X2, T2 = np.meshgrid(np.linspace(-0.03, W + 0.03, 90), [0.03, -0.02]); grid(b, "Concrete", f(X2, pl + 0.02 * noise(X2[..., None] / 0.4, 3), T2), np.stack([X2 / 2, T2], -1), (0.8, 0.76, 0.7))
        for i, h in enumerate(W4[nm]):
            up = h[2] > ye; ww = h[1] - h[0]; wide = ww > 1.2; bd = not A and nm == "back" and i == 0; tz = 0.004
            for sx, nx in ((h[0], 1), (h[1], -1)): pass
            window(b, f, h[0], h[2], ww, h[3] - h[2], wh, glass=glass, kind="double" if not wide else "fixed", bars=(2, 1) if up else ((3, 1) if not wide else (6, 2)), wear=0.55 if nm in worn else 0.38, trim=0.075, tint=frame_t, curtain=("shade", "panels", "half", "none")[int(rng.integers(4))] if not up else "none", cloth=((0.50, 0.46, 0.36), (0.42, 0.40, 0.36), (0.55, 0.50, 0.42))[int(rng.integers(3))], shade=rng.uniform(0.2, 0.5), broken=0 if A else int(rng.integers(0, 2)), trim_z=tz, boarded=bd, depth=0.11)
    f, W = S["front"]; panel_door(b, glass, f, door[0], pl, 1.0, 2.02, tint=(0.24, 0.22, 0.18) if A else (0.30, 0.42, 0.44), wear=0.62, z=-0.07, lights=not A, case=frame_t, trim=0.09, trim_z=0.004)
    rooms(b, w, d, pl, ye - 0.25, {n: [h for h in v if h[2] < ye - 0.3] for n, v in holes.items()}, wall=(0.62, 0.60, 0.50) if A else (0.60, 0.52, 0.42))
    # cracks that start at the windows' corners and the stoop
    g, W = S["right"]; h = W4["right"][1]; crack(b, g, [(h[0] + 0.02, h[2] - 0.10), (h[0] - 0.12, h[2] - 0.45), (h[0] - 0.42, h[2] - 0.62), (h[0] - 0.50, pl)], 0.0115, 0.011); crack(b, g, [(h[1], h[3] + 0.08), (h[1] + 0.25, h[3] + 0.38), (h[1] + 0.30, h[3] + 0.9), (h[1] + 0.05, h[3] + 1.4)], 0.0115, 0.005)
    g, W = S["left"]; h = W4["left"][1]; crack(b, g, [(h[1], h[2] - 0.10), (h[1] + 0.18, h[2] - 0.5), (h[1] + 0.10, pl)], 0.0115, 0.008); crack(b, g, [(h[0], h[3] + 0.08), (h[0] - 0.35, h[3] + 0.6), (h[0] - 0.30, h[3] + 1.2)], 0.0115, 0.005); g, W = S["front"]; crack(b, g, [(xs[1] + 1.0, sill - 0.1), (xs[1] + 1.12, sill - 0.45), (xs[1] + 1.35, pl)], 0.0115, 0.005); crack(b, g, [(xs[0], sill + 1.3), (xs[0] - 0.2, sill + 1.62), (xs[0] - 0.22, ye - 0.05)], 0.0115, 0.004)

    # ---- the roof with its bare rafter tails, the dormer in the middle of the front slope
    tn = moss_tone(V_["seed"], shade_front=0.15 if A else 0.35, amount=0.45 if A else 0.7); oe, og = 0.40, 0.38; dx, dw, dy0, dyt = 0.0, 1.55, 3.95, 6.05; Lr = math.hypot(hd + oe, k * (hd + oe)); z_at = lambda y: (yr - y) / k; s_at = lambda y: (y - (ye - k * oe)) / (yr - ye + k * oe) * Lr; X0 = hw + og - dw / 2; hole = [] if not A else [(0, X0, X0 + dw, s_at(dy0), s_at(dyt - dw / 2 * 0.95 - 0.16))]
    gable_roof(b, w, d, ye + 0.10, yr + 0.10, oe, og, "cedar", tn, seed=V_["seed"], holes=hole, rake=(frame_t, 0.5), missing=0.008 if A else 0.016, patches=[] if A else [(0, 5.6, 7.9, 0.5, 2.4, "new"), (1, 6.0, 8.6, 1.5, 3.6, "tin"), (0, 1.0, 2.0, 3.4, 4.3, "tin")])
    if A:
        zf = z_at(dy0) - 0.05; F = Frame((dx - dw / 2, 0, zf), (1, 0, 0), (0, 1, 0)); dk = 0.95; yw = dyt - dw / 2 * dk; win = (dw / 2 - 0.42, dw / 2 + 0.42, dy0 + 0.30, dy0 + 1.42); panel(b, "Stucco", F, 0, dw, dy0 - 0.25, lambda x: yw + np.minimum(x, dw - x) * dk, 0.0, holes=[win], uvm=4.0, cell=0.09, bump=0.006); window(b, F, win[0], win[2], win[1] - win[0], win[3] - win[2], wh, glass=glass, bars=(2, 1), wear=0.5, trim=0.07, tint=frame_t, curtain="none", trim_z=0.004, depth=0.10)
        for sx in (-1, 1):                    # the cheeks
            n = 16; yy = np.linspace(dy0 - 0.2, yw + 0.02, n); zb = np.maximum(z_at(yy) - 0.12, 0.3); P = np.stack([np.stack([np.full(n, dx + sx * dw / 2), yy, np.full(n, zf)], -1), np.stack([np.full(n, dx + sx * dw / 2), yy, np.minimum(zb, zf - 0.001)], -1)], 1); grid(b, "Stucco", P, np.stack([P[..., 2] / 4, -P[..., 1] / 4], -1), 0.95, flip=sx > 0)
        zr = z_at(dyt); depth = zf - zr + 0.3; m = b.mark()
        for sx in (-1, 1):
            e = V(dx + sx * (dw / 2 + 0.22), yw - 0.22 * dk + 0.05, 0); up = norm((-sx, dk, 0)); LL = math.hypot(dw / 2 + 0.22, (dw / 2 + 0.22) * dk); zz0, zz1 = zf + 0.24, zr - 0.6; G = Frame((e[0], e[1], zz0 if sx > 0 else zz1), (0, 0, -1 if sx > 0 else 1), up); WD = zz0 - zz1; back_ = lambda x, y, G=G: (lambda p: p[..., 2] < z_at(p[..., 1]) + 0.10)(G(x, y, 0)); shingles(b, "WoodGrey", G, WD, LL, WOOD(), dict(silver=5, grey=5), expo=0.125, overhang=0.04, tone=lambda x, y, G=G: tn(G(x, y, 0) + V(0, 0, 3)), keep=lambda x, y: ~back_(x, y)); P = np.array([[G(0, 0, -0.012), G(WD, 0, -0.012)], [G(0, LL, -0.012), G(WD, LL, -0.012)]]); grid(b, "WoodGrey", P, [[[0.70, 0.1], [0.75, 0.1]], [[0.70, 0.4], [0.75, 0.4]]], (0.8, 0.75, 0.7), two=0.02)
            a, c = V(e[0], e[1], zf + 0.225) - G.z * 0.07, V(dx, yw - 0.22 * dk + 0.05 + (dw / 2 + 0.22) * dk, zf + 0.225) - G.z * 0.07; timbers(b, a[None], c[None], 0.12, 0.022, up=(0, 0, 1), sheet=wh, wear=0.5, tint=frame_t, mat="BoardsWhite", ns=4); timbers(b, (c + G.z * 0.115 - up * 0.06 + V(0, 0, 0.02))[None], (c + G.z * 0.115 - up * 0.06 + V(0, 0, -WD + 0.3))[None], 0.13, 0.018, up=G.z, share=dict(silver=1), ns=4)
        grid(b, "Flat", np.array([[(dx + q, dy0, zf - 0.55) for q in (-0.7, 0.0, 0.7)], [(dx + q, yw - 0.05 + (0.60 if q == 0 else 0.0), zf - 0.55) for q in (-0.7, 0.0, 0.7)]]), np.zeros((2, 3, 2)), (0.05, 0.045, 0.04))        # dark, inside the gable's outline
    # a small brick chimney astride the ridge
    cx = -0.9 if A else 1.6; brick_stack(b, cx - 0.32, cx + 0.32, -0.27, 0.27, yr - 0.55, yr + 0.85 + 0.0677 * 2, soot_from=yr + 0.2, grow=lambda kk, n: (lambda s: (s, s, s))({n - 4: 0.02, n - 3: 0.04, n - 2: 0.04}.get(kk, 0.0))); chimney_top(b, cx, 0, 0.62, 0.52, yr + 0.85 + 0.0677 * 2, 1)

    # ---- the stoop, the ground, what stands about
    f, W = S["front"]; k_ = dict(share=dict(silver=3, grey=2), ns=5, wob=0.004)
    if A:
        for i in range(6): timbers(b, f(hw - 0.95 + rng.normal(0, 0.05), pl - 0.10 + rng.normal(0, 0.006), 0.18 + 0.17 * i)[None], f(hw + 0.95 + rng.normal(0, 0.10), pl - 0.10 + rng.normal(0, 0.010), 0.18 + 0.17 * i + rng.normal(0, 0.02))[None], 0.155, 0.036, up=f.y, **k_)
        for q in (hw - 0.75, hw + 0.7): box(b, "WoodGrey", f, q, pl - 0.24, 0.60, 0.16, 0.24, 1.0, WOOD(), 9)
        timbers(b, f(hw - 0.6, 0.12, 1.42)[None], f(hw + 0.8, 0.10, 1.36)[None], 0.24, 0.045, up=f.y, **k_); old_post(b, f(W - 1.55, 0, 0.75))
    else:
        porch_hood(b, f, hw, pl + 2.32, frame_t, tn)
        for i, (y, z) in enumerate(((pl - 0.02, 0.55), (pl - 0.20, 1.02))): X, Z = np.meshgrid(np.linspace(-0.85 - 0.1 * i, 0.85 + 0.1 * i, 14), np.linspace(-0.55 if i == 0 else -0.15, 0.24, 7)); slab(b, Frame(f(hw, 0, z), f.x, f.y), X, Z, y)
    for nm, (F, W2) in S.items(): pass
    skirt(b, w + 0.1, d + 0.1, (0.35, 1.0), 0.05); litter(b, w, d, 200, reach=1.0); import buildings_yard as Y
    if A: Y.place(b, Y.stack_of_wood, (hw - 3.0, 0, -hd - 0.5), 0, L=3.0); Y.place(b, Y.tank, (-hw + 1.6, 0, -hd - 2.2), 3)
    else: Y.place(b, Y.tank, (hw - 2.6, 0, -hd - 2.0), -4); Y.place(b, Y.stack_of_wood, (-hw + 2.4, 0, -hd - 0.5), 0, L=2.4)
    ground_dirt(b, mats=("Stucco", "StuccoWorn", "Concrete", "BoardsWhite", "WoodGrey"), amount=0.6, height=0.35); sag = 0.09 if A else 0.13

    def settle(p):
        q = p.copy(); x, y, z = p[:, 0], p[:, 1], p[:, 2]; t = np.clip(x / hw, -1.05, 1.05); hgt = smooth(ye * 0.95, yr, y); q[:, 1] -= sag * (1 - np.minimum(t * t, 1.0)) * hgt + 0.035 * noise(np.stack([x / 2.6, z / 2.2], -1), 91) * smooth(ye * 0.9, ye + 0.8, y); return q
    b.warp(settle); glass.warp(settle); return b, glass, dict(name="house_orange_" + variant, replaces={"a": "House-orange (501.9, -19.6)", "b": "the orange house at (-658.5, -190.1)"}[variant])


def old_post(b, p, h=1.75, r=0.13):
    """A split, barkless stump of a post beside the door."""
    n, m = 26, 30; th = np.linspace(0, 2 * math.pi, m + 1); y = np.linspace(-0.2, h, n); T, Y = np.meshgrid(th, y); R = r * (1 + 0.12 * fbm(np.stack([np.cos(T) * 1.6, np.sin(T) * 1.6, Y / 1.4], -1), 7) + 0.05 * noise(np.stack([np.cos(T) * 9, np.sin(T) * 9, Y / 1.8], -1), 8)) * (1 + 0.25 * np.exp(-np.maximum(Y, 0) / 0.12)); top = 0.10 * noise(np.stack([np.cos(T) * 3, np.sin(T) * 3], -1), 9); Y2 = np.where(Y > h - 0.02, Y + top, Y)
    pos = np.stack([p[0] + R * np.cos(T), p[1] + Y2, p[2] - R * np.sin(T)], -1); grid(b, "WoodGrey", pos, np.stack([(1.05 + 0.9 * (T / (2 * math.pi))) / 16 * 1.0, 1 - (Y + 0.3) / SHEET], -1), (0.92, 0.88, 0.82)); c = np.array(p) + V(0, h - 0.03, 0); b.add("WoodGrey", np.concatenate([[c], pos[-1]]), np.repeat([[0, 1, 0]], m + 2, 0), np.concatenate([[[0.1, 0.5]], np.stack([0.1 + 0.03 * np.cos(th), 0.5 + 0.03 * np.sin(th)], -1)]), (0.5, 0.46, 0.42), [(0, i + 1, i + 2) for i in range(m)])


def porch_hood(b, f, x, y, tint, tn):
    """A little gabled hood on two brackets over the door."""
    dk, hw, dep = 0.62, 0.95, 1.05; wh = WHITE(); k = dict(sheet=wh, mat="BoardsWhite", wear=0.5, tint=tint)
    for sx in (-1, 1):
        e = f(x + sx * hw, y - 0.02, 0.0); up = norm(-sx * f.x + dk * f.y); L = math.hypot(hw, hw * dk); G = Frame(e + (f.z * dep if sx > 0 else 0 * f.z), -f.z * sx, up); shingles(b, "WoodGrey", G, dep, L, WOOD(), dict(silver=4, grey=4), expo=0.12, overhang=0.04, tone=lambda x_, y_, G=G: tn(G(x_, y_, 0))); P = np.array([[G(0, 0, -0.012), G(dep, 0, -0.012)], [G(0, L, -0.012), G(dep, L, -0.012)]]); grid(b, "WoodGrey", P, [[[0.70, 0.1], [0.75, 0.1]], [[0.70, 0.4], [0.75, 0.4]]], (0.8, 0.75, 0.7), two=0.02)
        a = f(x + sx * hw, y - 0.09, dep - 0.02); c = f(x, y - 0.09 + hw * dk, dep - 0.02); timbers(b, a[None], c[None], 0.12, 0.022, up=f.z, ns=3, **k); q = x + sx * 0.72
        for p0, p1 in (((q, y - 0.10, 0.02), (q, y - 0.10, dep - 0.08)), ((q, y - 0.85, 0.05), (q, y - 0.14, dep - 0.16)), ((q, y - 0.95, 0.045), (q, y - 0.04, 0.045))): timbers(b, f(*p0)[None], f(*p1)[None], 0.07, 0.07, up=f.x, ns=2, **k)


def slab(b, f, X, Z, y, h=0.18, tint=(0.88, 0.84, 0.77)):
    """A worn concrete step: X, Z lattices (rows from back to front)."""
    n = noise(np.stack([X / 0.5, Z / 0.5], -1), 14); Y = y + 0.006 * n; c = np.asarray(tint) * (0.95 + 0.08 * n)[..., None]; grid(b, "Concrete", f(X, Y, Z), np.stack([X / 2, Z / 2], -1), c, flip=True); a = X[-1]; grid(b, "Concrete", f(np.stack([a, a]), np.stack([0 * a + y - h - 0.25, Y[-1]]), np.stack([Z[-1] + 0.012, Z[-1]])), np.stack([np.stack([a, a]) / 2, np.array([[0.2], [0.0]]) * np.ones((1, len(a)))], -1), np.asarray(tint) * 0.9)
    for col, sg in ((0, -1), (-1, 1)): z_ = Z[:, col]; P = np.stack([f(X[:, col], 0 * z_ + y - h - 0.25, z_), f(X[:, col], Y[:, col], z_)]); grid(b, "Concrete", P, np.stack([np.stack([z_, z_]) / 2, np.array([[0.2], [0.0]]) * np.ones((1, len(z_)))], -1), np.asarray(tint) * 0.85, flip=sg > 0)
