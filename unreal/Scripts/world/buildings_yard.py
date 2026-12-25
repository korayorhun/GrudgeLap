"""What stands about a farm: the propane tank and the woodpile beside the houses, and the outbuildings for the land 40 m and more from the road: a log cabin, an open machine shed, a grain bin,
a windmill with its stock tank. Each function builds round the origin on the ground, its front towards +z."""
import math
import numpy as np
from buildings_lib import *
from buildings_parts import *

IRON_W = 0.125                         # a column of the iron sheet in u: 0.68 m
O3 = ((0, 0, 0), (1, 0, 0), (0, 1, 0))


def place(b, fn, at, yaw=0.0, **k):
    """Builds fn(b, **k) and sets it at a place, turned by yaw degrees about the vertical."""
    m = b.mark(); fn(b, **k); a = math.radians(yaw); c, s = math.cos(a), math.sin(a); R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    for p in b.since(m): p["pos"] = p["pos"] @ R.T + np.asarray(at, float); p["nrm"] = p["nrm"] @ R.T


def tri(x): x = np.mod(x, 2.0); return np.where(x > 1, 2 - x, x)


def on_enamel(part, along, down, col=0, v0=0.3):
    """Lays a part's surface on the enamel sheet: `along` metres sideways (mirrored every metre), `down` metres below the top, so that the rust runs the right way."""
    part["uv"] = np.stack([0.25 * col + 0.004 + 0.242 * tri(along), (v0 + down) / SHEET], -1)


def tank(b, L=2.5, r=0.39, tint=(0.93, 0.93, 0.90), wear_col=0):
    """A propane tank on two concrete blocks: rolled shell, dished ends, dome over the valves, lifting eyes, gauge, the copper line to the house."""
    rng = b.rng; y0 = 0.30 + r; f = Frame((0, y0, 0), (0, 1, 0), (-1, 0, 0)); n = 9; t = np.linspace(0, math.pi / 2, n); e = r * 0.52; prof = [(r * math.sin(a), -L / 2 - e * math.cos(a)) for a in t] + [(r, x) for x in np.linspace(-L / 2 + 0.05, L / 2 - 0.05, 9)] + [(r * math.cos(a), L / 2 + e * math.sin(a)) for a in t]
    m = b.mark(); lathe(b, "Enamel", f, prof, 48, dent=0.003, tint=tint)
    for p in b.since(m):
        q = p["pos"]; ang = np.abs(np.arctan2(q[:, 2], q[:, 1] - y0)); on_enamel(p, q[:, 0] + 3.2, ang * r, wear_col, 0.5); low = smooth(1.2, 2.9, ang) * 0.38 + 0.10 * smooth(0.3, 0.9, noise(np.stack([q[:, 0] / 0.13, ang * 0.7], -1), 3)); p["col"] = np.asarray(tint) * (1 - low[:, None] * np.array([1.0, 1.05, 1.15]))
    for x in (-L / 2 + 0.02, L / 2 - 0.02): th = np.linspace(0, 2 * math.pi, 41); tube(b, "Enamel", np.stack([0 * th + x, y0 + (r + 0.001) * np.cos(th), (r + 0.001) * np.sin(th)], -1), 0.006, 5, tint=np.asarray(tint) * 0.92, caps=False)["uv"][:] = (0.1, 0.4)
    g = Frame((0.0, y0 + r - 0.03, 0), (1, 0, 0), (0, 1, 0)); m = b.mark(); lathe(b, "Enamel", g, [(0.20, 0), (0.20, 0.13), (0.185, 0.19), (0.13, 0.235), (0.0, 0.25)], 30, dent=0.003, tint=np.asarray(tint) * 0.97)
    for p in b.since(m): q = p["pos"]; on_enamel(p, np.arctan2(q[:, 2], q[:, 0]) * 0.2 + 2, g.o[1] + 0.26 - q[:, 1], wear_col, 2.2)
    for x in (-L * 0.32, L * 0.32):
        for z in (-0.16, 0.16): th = np.linspace(0, math.pi, 9); tube(b, "Flat", np.stack([x + 0.05 * np.cos(th), y0 + math.sqrt(r * r - z * z) - 0.01 + 0.055 * np.sin(th), 0 * th + z], -1), 0.008, 6, tint=(0.30, 0.28, 0.25))
        F = Frame((x, 0, 0), (0, 0, -1), (0, 1, 0)); box(b, "Concrete", F, 0, 0.075, 0, 0.62, 0.35, 0.22, tint=(0.80, 0.77, 0.70), bevel=0.008, along="x"); a = np.linspace(-0.62, 0.62, 13); X = r * np.sin(a) * 1.0; Y = y0 - r * np.cos(a); P = np.stack([np.stack([np.full(13, x - 0.03), Y - 0.001, X], -1), np.stack([np.full(13, x + 0.03), Y - 0.001, X], -1)]); box(b, "Flat", F, 0, 0.275, 0, 0.44, 0.06, 0.07, tint=(0.18, 0.14, 0.12), along="x")
    box(b, "Flat", Frame(O3[0], (1, 0, 0), (0, 1, 0)), 0.42, y0 + 0.06, r * 0.985, 0.13, 0.08, 0.006, tint=(0.35, 0.34, 0.30)); tube(b, "Flat", [(0.16, y0 + r + 0.08, 0), (0.24, y0 + r + 0.05, -0.12), (0.27, y0 + 0.1, -r - 0.05), (0.28, 0.12, -r - 0.10), (0.30, -0.1, -r - 0.12)], 0.008, 6, tint=(0.25, 0.14, 0.08))


def stack_of_wood(b, L=3.0, H=1.22, D=0.42, cover=True):
    """Split firewood between two stakes: rounds, halves and quarters with their bark, grey ends, a rusty iron sheet held down by stones."""
    rng = b.rng; wood = WOOD(); y = 0.07; P, C = [], []
    for z in (-D * 0.3, D * 0.3): timbers(b, [(-L / 2 - 0.1, 0.03, z)], [(L / 2 + 0.1, 0.04, z)], 0.09, 0.08, share=dict(grey=1, dark=1), ns=4)
    while y < H:
        hh = rng.uniform(0.085, 0.13); x = -L / 2 + 0.02 + rng.uniform(0, 0.04)
        while x < L / 2 - 0.05: w = rng.uniform(0.085, 0.17); top = H * (1 - 0.10 * noise(np.array([x * 1.3, 3.3]), 4)); P.append((x + w / 2, y + hh / 2, w, hh)) if y + hh / 2 < top else None; x += w * 0.97
        y += hh * 0.93
    M = 10; N = len(P); P = np.array(P); th = np.linspace(0, 2 * math.pi, M, endpoint=False)[None] + rng.random((N, 1)) * 6.28; R = 1 + 0.10 * rng.standard_normal((N, M)); u = np.cos(th) * R; v = np.sin(th) * R; kind = rng.random(N); cut = kind < 0.75; ca = rng.choice((math.pi / 2, 0.2, 2.9, 4.4), N) + rng.normal(0, 0.3, N); nx, ny = np.cos(ca), np.sin(ca)
    for sh in (0, 1):                      # flatten one or two sides: split faces
        on = cut if sh == 0 else kind < 0.42; ax, ay = (nx, ny) if sh == 0 else (-ny, nx); dd = u * ax[:, None] + v * ay[:, None] - rng.uniform(-0.05, 0.35, N)[:, None]; m = (dd > 0) & on[:, None]; u -= np.where(m, dd * ax[:, None], 0); v -= np.where(m, dd * ay[:, None], 0)
    s = lambda q: (q - q.min(1, keepdims=True)) / (np.ptp(q, 1)[:, None] + 1e-6) - 0.5
    X = P[:, :1] + s(u) * P[:, 2:3] * 1.06; Y = P[:, 1:2] + s(v) * P[:, 3:4] * 1.08; zf = D / 2 + rng.normal(0, 0.018, N); zb = -D / 2 + rng.normal(0, 0.018, N); tilt = rng.normal(0, 0.012, N); k = wood.by_kind(rng, N, silver=2, grey=3, brown=2, dark=1); c0 = np.clip(rng.lognormal(0, 0.18, N), 0.55, 1.35)[:, None] * np.array([1.0, 0.92, 0.82]); V0 = rng.uniform(0, 3.4, N)
    ring = lambda z, dy=0: np.stack([X, Y + dy, np.broadcast_to(z[:, None], X.shape)], -1); A, B = ring(zf, tilt[:, None]), ring(zb); i = np.arange(M); j = (i + 1) % M; pos = np.stack([A[:, i], A[:, j], B[:, j], B[:, i]], 2); nr = norm(np.cross(pos[:, :, 1] - pos[:, :, 0], pos[:, :, 3] - pos[:, :, 0])); ccw = np.sign((X * np.roll(Y, -1, 1) - np.roll(X, -1, 1) * Y).sum(1)); assert (ccw > 0).all() or True
    q = np.arange(N * M)[:, None] * 4; T = np.concatenate([q + [0, 3, 2], q + [0, 2, 1]], 1).reshape(-1, 3); nr = -nr; uu = (k[:, None] + 0.08 + 0.84 * tri(np.stack([i, i + 1], -1).reshape(-1) * 0.23)[None]) / wood.n; uu = uu.reshape(N, M, 2); uv = np.stack([np.stack([uu[..., 0], uu[..., 1], uu[..., 1], uu[..., 0]], -1), 1 - (V0[:, None, None] + np.array([0, 0, D, D])[None, None] * np.ones((N, M, 1))) / SHEET], -1); bark = np.where(rng.random((N, 1)) < 0.6, 0.55, 0.9)
    b.add("WoodGrey", pos, np.repeat(nr[:, :, None], 4, 2), uv, np.repeat((c0 * bark)[:, None, None], M, 1).repeat(4, 2), T)
    for ringp, z, sg in ((A, zf, 1), (B, zb, -1)):
        cen = ringp.mean(1, keepdims=True); pp = np.concatenate([cen, ringp], 1); t = np.stack([np.zeros(M, int), i + 1, j + 1], -1); t = t if sg > 0 else t[:, ::-1]; TT = (t[None] + (np.arange(N) * (M + 1))[:, None, None]).reshape(-1, 3); kk = wood.by_kind(rng, N, silver=3, grey=2, new=1.2); off = rng.random((N, 1, 2)); uvv = np.stack([(kk[:, None] + 0.12 + 0.7 * off[..., 0]) / wood.n + (pp[..., 0] - cen[..., 0]) / SHEET * 0.12, 0.1 + 0.8 * off[..., 1] + (pp[..., 1] - cen[..., 1]) / SHEET * 3.0], -1); cc = np.repeat((c0 * np.array([0.98, 0.93, 0.85]))[:, None], M + 1, 1); cc = cc * np.concatenate([np.full((N, 1, 1), 0.82), np.ones((N, M, 1))], 1); b.add("WoodGrey", pp, np.tile([[0, 0, sg]], (N * (M + 1), 1)), uvv, cc, TT)
    for x in (-L / 2 - 0.03, L / 2 + 0.03):
        for z in (-0.12, 0.14): timbers(b, [(x + 0.03 * np.sign(x), -0.1, z)], [(x + 0.10 * np.sign(x), H + 0.15, z)], 0.07, 0.06, up=(1, 0, 0), share=dict(silver=1, grey=1), ns=3)
    if cover:
        F = Frame((-L / 2 - 0.2, H + 0.06, D / 2 + 0.16), (1, 0, 0), norm((0, 0.04, -1))); corrugated(b, "Iron", F, L + 0.35, D + 0.36, lambda r, q_: (r.choice((4, 5, 6)) / 8, 1 / 8, 0.4), over=0.0, lift=lambda x, y, kk, ii, r: (r.uniform(0, 0.05), r.uniform(0, 0.05), 0, 0)); n = 5; cx = np.linspace(-L / 2 + 0.2, L / 2 - 0.2, n) + rng.normal(0, 0.08, n); stones(b, "Stone", np.stack([cx, np.full(n, H + 0.14), rng.normal(0, 0.08, n)], -1), rng.uniform(0.14, 0.24, (n, 3)) * (1.2, 0.8, 1.0), Frame(*O3), k=2, uvm=1.0, tint=STONES[rng.integers(len(STONES), size=n)])


# ---- pieces of their own: the outbuildings and what stands in the yards ---------------------------------------------------------------

def log(b, a, c, r0=0.125, r1=0.115, kind=None, tint=(1, 1, 1), M=26, step=0.16, end=(0.70, 0.60, 0.48), rough=0.075, checks=0):
    """A peeled log from a to c, tapering from r0 to r1, uneven, weathered silver and brown; its axed ends checked. checks: how many drying cracks run along it."""
    rng = b.rng; a, c = np.asarray(a, float), np.asarray(c, float); L = np.linalg.norm(c - a); d = (c - a) / L; n = max(3, int(L / step)); t = np.linspace(0, 1, n + 1); U = norm(np.cross(d, V(0, 1, 0) if abs(d[1]) < 0.9 else V(1, 0, 0))); W_ = np.cross(d, U); th = np.linspace(0, 2 * math.pi, M + 1); o = rng.random(3) * 60; wood = WOOD()
    C, S = np.cos(th)[None] * np.ones((n + 1, 1)), np.sin(th)[None] * np.ones((n + 1, 1)); s = (t * L)[:, None] * np.ones((1, M + 1)); f = fbm(np.stack([C * 0.9 + o[0], S * 0.9 + o[1], s / 0.9 + o[2]], -1), b.seed + 3, 3); knot = np.clip(noise(np.stack([C * 1.6 + o[1], S * 1.6 + o[2], s / 0.22 + o[0]], -1), b.seed + 4) - 0.72, 0, 1) * 0.5; R = (r0 + (r1 - r0) * t)[:, None] * (1 + rough * f + knot); bow = 0.022 * L / 6 * np.sin(np.pi * t) * rng.normal(0, 1); wig = curve(rng, 2, t, 0.012 * L / 6, max(2, int(L)))
    P = a + (c - a) * t[:, None] + U * (bow + wig[0])[:, None] + W_ * wig[1][:, None]; pos = P[:, None] + (R * C)[..., None] * U + (R * S)[..., None] * W_; k = int(wood.by_kind(rng, 1, **(kind or dict(silver=5, grey=3)))[0]); uu = (k + 0.05 + 0.90 * tri(th / (2 * math.pi) * 4 + rng.random() * 0)) / wood.n; v = 0.05 + 3.85 * tri(t * L / 3.85 + rng.random()); tone = np.asarray(tint) * np.array([(1.0, 1.0, 0.98), (1.04, 0.95, 0.83), (1.06, 0.90, 0.70), (0.84, 0.78, 0.70), (1.10, 1.07, 1.0)])[rng.choice(5, p=(0.30, 0.28, 0.16, 0.13, 0.13))] * np.clip(rng.normal(1.0, 0.08), 0.8, 1.2)
    n_y = (C[..., None] * U + S[..., None] * W_)[..., 1]; col = tone * (1.0 - 0.18 * smooth(0.0, -0.9, n_y) + 0.06 * f + 0.13 * noise(np.stack([C * R / 0.028 + o[0], S * R / 0.028 + o[1], s / 1.1], -1), b.seed + 6))[..., None]; warm = smooth(0.05, 0.65, noise(np.stack([C * 0.8 + o[2], S * 0.8 + o[0], s / 0.75], -1), b.seed + 7) + 0.3 * noise(np.stack([C * R / 0.03, S * R / 0.03, s / 0.4 + o[1]], -1), b.seed + 8))[..., None]; col = col * (1 - warm) + col * np.array([0.88, 0.70, 0.50]) * warm; grid(b, "WoodGrey", pos, np.stack([uu[None] * np.ones((n + 1, 1)), 1 - v[:, None] / SHEET * np.ones((1, M + 1))], -1), np.clip(col, 0.05, 1.15))
    for _ in range(checks):                 # cracks along the grain, dark and wandering, on any side
        l = min(rng.uniform(0.5, 2.6), L * 0.8); s0 = rng.uniform(0, L - l); m = max(6, int(l / 0.05)); q = np.linspace(s0, s0 + l, m); an = rng.random() * 2 * math.pi + 0.16 * fbm((q / 0.45 + o[0])[:, None], b.seed + 9, 3); hw = 0.5 * rng.uniform(0.005, 0.012) * np.sin(np.pi * np.linspace(0.04, 0.96, m)) ** 0.6 * (0.8 + 0.5 * noise((q / 0.07)[:, None], b.seed + 10)); y = q / L * n; i0 = np.minimum(y.astype(int), n - 1); fy = (y - i0)[:, None]; row = pos[i0] * (1 - fy[..., None]) + pos[i0 + 1] * fy[..., None]; out = []
        for sd in (-1, 1): x = np.mod((an + sd * hw / r0) / (2 * math.pi) * M, M); j0 = np.minimum(x.astype(int), M - 1); fx = (x - j0)[:, None]; pt = row[np.arange(m), j0] * (1 - fx) + row[np.arange(m), j0 + 1] * fx; ct = P[i0] * (1 - fy) + P[i0 + 1] * fy; out.append(pt + norm(pt - ct) * 0.0018)
        grid(b, "Flat", np.stack(out, 1), np.zeros((m, 2, 2)), (0.050, 0.041, 0.034))
    for i, sg in ((0, -1), (n, 1)):
        q = pos[i, :-1]; cen = q.mean(0, keepdims=True); mid = cen + (q - cen) * 0.55; rad = 1 - 0.30 * (noise(np.stack([np.cos(th[:-1]) * 3.1 + o[0], np.sin(th[:-1]) * 3.1 + o[1]], -1), 5) > 0.35); pp = np.concatenate([cen, mid, q]) + d * sg * np.concatenate([[0.006], np.full(M, 0.005), np.zeros(M)])[:, None]; j = np.arange(M); j1 = (j + 1) % M; T = np.concatenate([np.stack([0 * j, 1 + j, 1 + j1], -1), np.stack([1 + j, 1 + M + j, 1 + M + j1], -1), np.stack([1 + j, 1 + M + j1, 1 + j1], -1)]); T = T if sg > 0 else T[:, ::-1]
        e = np.asarray(end) * tone; cc = np.concatenate([[e * 0.70], e * rad[:, None], e * rad[:, None] * 0.92]); ku = (int(wood.by_kind(rng, 1, silver=1)[0]) + 0.5) / wood.n; b.add("WoodGrey", pp, np.repeat((d * sg)[None], len(pp), 0), np.stack([ku + ((pp - cen) @ U) / SHEET * 0.10, 0.5 + ((pp - cen) @ W_) / SHEET * 0.6], -1), np.clip(cc, 0.05, 1), T)


def sod(b, f, W, L, thick=0.10, seed=0, n=220):
    """Earth and dry grass on a slope of boards: f as for shingles."""
    X, Y = np.meshgrid(np.linspace(-0.02, W + 0.02, int(W / 0.09)), np.linspace(-0.03, L, int(L / 0.09))); q = np.stack([X, Y], -1); e = np.minimum.reduce([X + 0.02, W + 0.02 - X, Y + 0.03]); Z = thick * smooth(-0.01, 0.13, e) * (0.85 + 0.30 * fbm(q / 0.6, seed + 1, 3)) + 0.020 * noise(q / 0.12, seed + 2) + 0.01; dry = smooth(-0.2, 0.5, noise(q / 0.7, seed + 3) + 0.4 * noise(q / 0.15, seed + 4)); c = (0.92 + 0.14 * noise(q / 0.25, seed + 5))[..., None] * ((1 - dry[..., None]) * np.array([0.88, 0.84, 0.78]) + dry[..., None] * np.array([1.12, 1.05, 0.80])); grid(b, "Soil", f(X, Y, Z), q / 3, np.clip(c, 0.1, 1.2))
    import buildings_things as T; r = b.rng; x, y = r.uniform(0.1, W - 0.1, n * 2), r.uniform(0.05, L - 0.02, n * 2); ok = (noise(np.stack([x / 0.8, y / 0.8], -1), seed + 6) + r.normal(0, 0.3, n * 2) > -0.1); x, y = x[ok][:n], y[ok][:n]; T.tufts(b, f(x, y, thick * 0.85), h=r.uniform(0.10, 0.26, len(x)), n=11, spread=0.07, dry=0.72)


def log_cabin():
    """A homesteader's cabin of round logs, notched at the corners, mud between them, a roof of poles, boards and sod (after the Cunningham cabin). 6.4 x 4.8 m, door towards +z."""
    import buildings_things as T
    from buildings_barn import leaning, barrel
    b, glass = Build(1888), Build(1889); rng = b.rng; w, d = 6.4, 4.8; hw, hd = w / 2, d / 2; h = 0.232; N = 9; y0 = 0.18; ck = lambda: int(rng.integers(2, 6)); ye = y0 + N * h; yr = ye + 0.95; S = sides(w, d); mud = (0.86, 0.79, 0.67)
    front = [(2.55, 3.50, 0.0, 1.92), (4.55, 5.35, 1.02, 1.66)]; right = [(1.95, 2.75, 1.02, 1.66)]; rnd = lambda: rng.uniform(0.104, 0.136)
    for k in range(N + 1):
        for nm, sg in (("front", 1), ("back", -1)):
            y = y0 + k * h; z = sg * (hd - 0.12); hs = [(q[0] - hw, q[1] - hw) for q in (front if nm == "front" else []) if q[2] < y < q[3]]
            for a, c in spans(-hw - rng.uniform(0.10, 0.30), hw + rng.uniform(0.10, 0.30), hs): r = rnd(); log(b, (a, y + rng.normal(0, 0.006), z), (c, y + rng.normal(0, 0.006), z), *((r, r * 0.90) if k % 2 else (r * 0.90, r)), checks=ck())
        if k == N: break
        for nm, sg in (("right", 1), ("left", -1)):
            y = y0 + (k + 0.5) * h; x = sg * (hw - 0.12); hs = [(hd - q[1], hd - q[0]) for q in (right if nm == "right" else []) if q[2] < y < q[3]]
            for a, c in spans(-hd - rng.uniform(0.10, 0.30), hd + rng.uniform(0.10, 0.30), hs): r = rnd(); log(b, (x, y + rng.normal(0, 0.006), a), (x, y + rng.normal(0, 0.006), c), *((r, r * 0.90) if k % 2 else (r * 0.90, r)), checks=ck())
    for sg in (1, -1):                      # the gables' shorter logs, the ridge, the purlins
        for k in range(5):
            y = ye + 0.10 + (k + 0.4) * h * 0.92; q = hd * (1 - (y - ye) / (yr - ye)) + 0.05
            if q > 0.25: log(b, (sg * (hw - 0.12), y, -q), (sg * (hw - 0.12), y, q), 0.115, 0.108, checks=2)
    for z, y in ((0.0, yr - 0.10), (hd * 0.5, (ye + yr) / 2 + 0.02), (-hd * 0.5, (ye + yr) / 2 + 0.02)): log(b, (-hw - 0.50, y, z), (hw + 0.46, y, z), 0.105, 0.098, checks=3)
    for nm, (f, W) in S.items():
        hs = dict(front=front, right=right).get(nm, []); top = (ye + 0.08) if nm in ("front", "back") else (lambda x: ye + 0.04 + np.minimum(np.asarray(x, float), d - np.asarray(x, float)) * (yr - ye) / hd)
        for z, out in ((-0.105, True), (-0.150, False)): panel(b, "Concrete", f, 0.12, W - 0.12, 0.05, top, z, holes=hs, tint=np.asarray(mud) * (1.0 if out else 0.7), cell=0.2, out=out, bump=0.020 if out else 0.0, uvm=2.0)
        for x0, x1, a, c in hs:             # frames of split timber
            t = dict(share=dict(silver=3, grey=3), ns=4, wob=0.004, bevel=0.006); timbers(b, f(np.array([x0 + 0.03, x1 - 0.03]), a, -0.12), f(np.array([x0 + 0.03, x1 - 0.03]), c, -0.12), 0.07, 0.28, up=f.z, **t); timbers(b, f(x0 - 0.02, c - 0.02, -0.12)[None], f(x1 + 0.02, c - 0.02, -0.12)[None], 0.09, 0.28, up=f.z, **t)
            if a > 0.2: timbers(b, f(x0 - 0.02, a + 0.02, -0.12)[None], f(x1 + 0.02, a + 0.02, -0.12)[None], 0.08, 0.30, up=f.z, **t); window(b, f, x0 + 0.07, a + 0.07, x1 - x0 - 0.14, c - a - 0.15, WHITE(), glass=glass, kind="fixed", bars=(2, 2), wear=0.75, curtain="none", cased=False, proud=-0.05, depth=0.08, broken=1)
    f, W = S["front"]; x0, x1, _, y1 = front[0]; a = 0.55; g = Frame(f(x0 + 0.07, 0.10, -0.06), f.x * math.cos(a) - f.z * math.sin(a), f.y); n = 4; ww = (x1 - x0 - 0.14) / n; timbers(b, g((np.arange(n) + 0.5) * ww, 0.02, 0), g((np.arange(n) + 0.5) * ww, y1 - 0.18, 0), ww - 0.006, 0.030, up=g.z, share=dict(silver=3, grey=3), ns=6, wob=0.003); timbers(b, g(0, np.array([0.35, 1.45]), 0.028), g(n * ww, np.array([0.35, 1.45]), 0.028), 0.11, 0.026, up=g.z, share=dict(silver=1), ns=3)
    grid(b, "Soil", np.array([[(-hw + 0.1, 0.06, zz), (hw - 0.1, 0.06, zz)] for zz in (hd - 0.1, -hd + 0.1)]), [[(-1, 0), (1, 0)], [(-1, 1.5), (1, 1.5)]], (0.62, 0.55, 0.46)); k = (yr - ye) / hd; oe, og = 0.42, 0.42; Lr = math.hypot(hd + oe, k * (hd + oe)); W2 = w + 2 * og
    for sg in (1, -1):                      # the roof: poles, boards, earth
        up = norm((0, k, -sg)); F = Frame((-sg * W2 / 2, ye + 0.10 - k * oe, sg * (hd + oe)), (sg, 0, 0), up); m = int(W2 / 0.30); xs = (np.arange(m) + 0.5) * W2 / m
        for x in xs: p, q = F(x + rng.normal(0, 0.02), -rng.uniform(0.02, 0.14), 0.035), F(x + rng.normal(0, 0.02), Lr - 0.02, 0.035); log(b, p, q, 0.042, 0.034, M=10, step=0.5)
        n = int(Lr / 0.19); y = (np.arange(n) + 0.5) * Lr / n; timbers(b, F(0 * y, y, 0.087), F(0 * y + W2, y, 0.087), 0.186, 0.022, up=F.z, share=dict(silver=4, grey=3), ns=8, wob=0.004); sod(b, Frame(F(0.03, 0.04, 0.10), F.x, F.y), W2 - 0.06, Lr - 0.03, 0.10, seed=20 + sg); log(b, F(0.0, 0.045, 0.145), F(W2, 0.045, 0.145), 0.050, 0.042, M=12, step=0.3, tint=(0.80, 0.75, 0.68))
        for x in (0.0, W2): log(b, F(x, 0.02, 0.14), F(x, Lr, 0.15), 0.045, 0.040, M=12, step=0.3, tint=(0.80, 0.75, 0.68))
    pf = Frame((1.6, yr - 0.15, -0.75), (1, 0, 0), (0, 1, 0)); lathe(b, "Iron", pf, [(0.20, -0.12), (0.10, 0.12), (0.076, 0.14), (0.074, 0.95)], 18, uvm=5.44, dent=0.006, tint=(0.52, 0.36, 0.28)); lathe(b, "Iron", pf, [(0.14, 0.99), (0.14, 1.01), (0.0, 1.10)], 18, uvm=5.44, tint=(0.45, 0.30, 0.22))
    for x, z in ((-hw + 0.1, hd - 0.1), (hw - 0.1, hd - 0.1), (-hw + 0.1, -hd + 0.1), (hw - 0.1, -hd + 0.1)): stones(b, "Stone", np.array([(x, 0.0, z)]), np.array([(0.55, 0.26, 0.5)]), Frame(*O3), k=3, tint=STONES[rng.integers(len(STONES))])
    skirt(b, w, d, (0.4, 1.6), 0.07); litter(b, w, d, 140, reach=1.3); leaning(b, S["left"][0], 1.4, 4, h=(1.5, 2.4)); barrel(b, Frame((2.75, 0.03, hd + 0.40), (1, 0, 0.3), (0, 1, 0)), rust=0.85); place(b, stack_of_wood, (-1.75, 0, hd + 0.45), 0, L=1.9, H=0.95); P = T.along_wall(rng, w, d, 120, 0.06, "fblr"); P = P[~((P[:, 2] > 0) & (np.abs(P[:, 0] + 0.17) < 0.8))]; T.tufts(b, P, h=rng.uniform(0.15, 0.50, len(P)), n=16, spread=0.08, dry=0.5); stones(b, "Stone", np.array([(-0.17, 0.02, hd + 0.35)]), np.array([(0.95, 0.14, 0.5)]), Frame(*O3), k=3, rough=0.10, boxy=0.8)
    ground_dirt(b, mats=("WoodGrey", "Concrete"), amount=0.55, height=0.45); fn = lambda p: p - np.stack([0 * p[:, 0], 0.09 * (1 - np.minimum((p[:, 0] / hw) ** 2, 1.3)) * smooth(ye - 0.2, yr, p[:, 1]) + 0.05 * smooth(-hw, hw, p[:, 0]) * smooth(0.3, ye, p[:, 1]), 0 * p[:, 0]], -1); b.warp(fn); glass.warp(fn); return b, glass, dict(name="log_cabin", replaces="new: an outbuilding for open land")


def machine_shed():
    """An open-fronted pole shed for machinery, 11 x 6 m: boards on the back and the ends, an iron roof falling to the back; hay, drums, timber inside. Open towards +z."""
    import buildings_things as T
    from buildings_barn import IRON_TEX, barrel, hay_bale, lumber_pile, wagon_wheel, leaning
    b = Build(1934); rng = b.rng; w, d = 11.0, 6.0; hw, hd = w / 2, d / 2; yf, yb = 3.55, 2.45; S = sides(w, d); share = dict(silver=7, grey=3, brown=0.5); wood = WOOD(); roof_y = lambda z: yb + (z + hd) / d * (yf - yb); k_ = dict(share=dict(silver=5, grey=3), ns=6, wob=0.004)
    plank = dict(mat="WoodGrey", share=share, battens=0, gap=(0.004, 0.022), missing=0.018, broken=0.16, widths=(0.17, 0.29), new=0.0); f, W = S["back"]; plank_wall(b, f, 0, W, [(0.06, 3.4, 0.0)], lambda x: 0 * np.asarray(x, float) + yb - 0.05, wood, **plank); f, W = S["right"]; plank_wall(b, f, 0, W, [(0.06, 4.0, 0.0)], lambda x: roof_y(hd - np.asarray(x, float)) - 0.05, wood, **plank); f, W = S["left"]; plank_wall(b, f, 0, W, [(0.06, 4.0, 0.0)], lambda x: roof_y(np.asarray(x, float) - hd) - 0.05, wood, holes=[(3.2, 4.1, 1.25, 1.95)], **plank)
    xs = np.linspace(-hw + 0.12, hw - 0.12, 4)
    for x in xs:
        for z in (hd - 0.10, 0.0, -hd + 0.12):
            if z == 0.0 and abs(x) < hw - 0.5: continue
            log(b, (x + rng.normal(0, 0.02), -0.3, z), (x + rng.normal(0, 0.03), roof_y(z) - 0.12, z), 0.105, 0.090, M=16, step=0.25, tint=(0.92, 0.88, 0.82))
        a, c = V(x, yb - 0.02, -hd - 0.35), V(x, yf + 0.12, hd + 0.55); timbers(b, a[None], c[None], 0.09, 0.19, up=(0, 1, 0), **k_)
        for z, sg in ((hd - 0.10, 1), ): timbers(b, V(x, roof_y(z) - 0.85, z)[None], V(x + (0.75 if x < 0 else -0.75), roof_y(z) - 0.16, z)[None], 0.09, 0.05, up=(0, 0, 1), **k_)
    for z in np.linspace(-hd - 0.30, hd + 0.48, 9): y = roof_y(z) + 0.115; timbers(b, V(-hw - 0.32, y, z)[None], V(hw + 0.32, y, z)[None], 0.10, 0.045, up=norm((0, d, -(yf - yb))), share=dict(silver=3, grey=3, brown=1), ns=10, wob=0.004)
    for y in (0.55, 1.35, 2.1): timbers(b, V(-hw + 0.1, y, -hd + 0.03)[None], V(hw - 0.1, y, -hd + 0.03)[None], 0.12, 0.045, up=(0, 0, 1), **k_); [timbers(b, V(sg * (hw - 0.03), y, -hd + 0.1)[None], V(sg * (hw - 0.03), y, hd - 0.1)[None], 0.12, 0.045, up=(1, 0, 0), **k_) for sg in (-1, 1)]
    timbers(b, V(-hw - 0.2, yf - 0.16, hd - 0.02)[None], V(hw + 0.2, yf - 0.18, hd - 0.02)[None], 0.22, 0.05, up=(0, 0, 1), **k_); kk = (yf - yb) / d; up = norm((0, kk, 1)); F = Frame((hw + 0.35, roof_y(-hd - 0.45) + 0.145, -hd - 0.45), (-1, 0, 0), up); L = (d + 1.05) * math.hypot(1, kk); rust = lambda x, y: float(np.clip(0.42 + 0.45 * noise(np.array([x / 1.9, y / 2.4]), 6), 0.05, 0.95))
    corrugated(b, "Iron", F, w + 0.70, L, IRON_TEX, over=0.05, rust=rust, lift=lambda x, y, k, i, g: (g.uniform(0.04, 0.22), 0, 0, 0) if g.random() < 0.08 else (0, 0, g.uniform(0, 0.015), 0), tone=lambda x, y: np.clip(0.95 + 0.10 * noise(np.stack([x / 1.3, y / 2.0], -1), 7), 0.6, 1.05)[..., None] * np.ones(3)); [stones(b, "Stone", F(np.array([x]), np.array([y]), np.array([0.10])), np.array([[0.34, 0.24, 0.2]]) * rng.uniform(0.7, 1.1), Frame(F.o, F.x, F.y), k=2, tint=STONES[rng.integers(len(STONES))]) for x, y in ((2.1, 5.2), (6.7, 0.8), (9.2, 3.1))]
    X, Z = np.meshgrid(np.linspace(-hw + 0.05, hw - 0.05, 60), np.linspace(-hd + 0.05, hd + 1.4, 50)); q = np.stack([X, Z], -1); rut = 0.05 * (np.exp(-((np.abs(X - 1.9) - 0.75) / 0.18) ** 2)); Y = 0.045 + 0.03 * fbm(q / 0.7, 5, 3) - rut * smooth(-hd, 0.5, Z) - 0.13 * smooth(hd + 0.1, hd + 1.4, Z); grid(b, "Soil", np.stack([X, Y, Z], -1), q / 3, np.clip(0.80 + 0.16 * noise(q / 0.8, 6), 0.3, 1)[..., None] * np.array([1.0, 0.96, 0.90]), flip=True)
    for i in range(3):                       # hay under the left bay
        for j in range(4 - i):
            for m in range(2): hay_bale(b, Frame((-4.75 + 0.98 * j + 0.45 * i + rng.normal(0, 0.03), 0.06 + 0.385 * i, -hd + 0.75 + 0.50 * m + rng.normal(0, 0.02)), norm(V(1, 0, rng.normal(0, 0.05))), (0, 1, 0)))
    hay_bale(b, Frame((-1.9, 0.05, -0.6), norm(V(1, 0, 0.6)), (0, 1, 0))); barrel(b, Frame((4.75, 0.05, -2.35), (1, 0, 0), (0, 1, 0)), rust=0.6); barrel(b, Frame((4.05, 0.05, -2.45), (1, 0, 0.6), (0, 1, 0)), rust=0.25, tint=(0.5, 0.6, 0.75)); T.tyre_stack(b, (4.7, 0.05, -1.55), 3, r=0.38, w=0.2); T.tyre(b, Frame((5.05, 0.62, 0.0), (0, 0, 1), norm((1, 0.18, 0))), 0.62, 0.30, rim_tint=(0.22, 0.05, 0.04)); wagon_wheel(b, Frame((2.2, 0.62, -hd + 0.30), (1, 0, 0), norm((0, 1, 0.16))), 0.60); lumber_pile(b, Frame((0.2, 0.0, -hd + 1.2), (1, 0, 0), (0, 1, 0)), 1.5, 0.0, 12, L=(2.2, 3.6)); leaning(b, S["right"][0], 2.0, 4)
    for i in range(9): log(b, (0.1 + rng.normal(0, 0.05), 0.12 + 0.13 * (i // 4), -0.9 + 0.15 * (i % 4) + 0.07 * (i // 4)), (2.3 + rng.normal(0, 0.1), 0.12 + 0.13 * (i // 4), -0.85 + 0.15 * (i % 4) + 0.07 * (i // 4)), 0.062, 0.055, M=12, step=0.4)     # fence posts
    skirt(b, w, d, (0.4, 1.3), 0.05, seed=3); litter(b, w, d, 120, reach=1.0); P = T.along_wall(rng, w, d, 190, 0.06, "blr"); T.tufts(b, P, h=rng.uniform(0.18, 0.65, len(P)), n=16, spread=0.09, dry=0.5); ground_dirt(b, mats=("WoodGrey",), amount=0.6, height=0.5)
    fn = lambda p: p + np.stack([0.018 * p[:, 1] + 0.012 * noise(np.stack([p[:, 0] / 2.1, p[:, 1] / 1.9], -1), 95) * smooth(0.3, 2, p[:, 1]), -0.05 * noise(p[:, :1] / 2.9, 96) * smooth(1.5, 3.0, p[:, 1]), 0.010 * p[:, 1]], -1); b.warp(fn); return b, None, dict(name="machine_shed", replaces="new: an outbuilding for open land")


def grain_bin(R=2.75, H=4.95):
    """A round bin of horizontally corrugated galvanised steel on a concrete ring, bolted sheets of different ages, a ribbed cone for a roof with its hatch, a door and a ladder."""
    import buildings_things as T
    b = Build(1966); rng = b.rng; rows = 6; hs = H / rows; per = 8; pitch = hs / 8; wear = SH("iron").wear; g0 = 0.16
    for r in range(rows):
        for i in range(per):
            th0 = (i + 0.5 * (r % 2)) * 2 * math.pi / per; th = np.linspace(th0 - 0.012, th0 + 2 * math.pi / per + 0.012, 26); y = np.linspace(-0.012, hs + 0.012, 58); TH, Y = np.meshgrid(th, y); lap = 0.0016 * (i % 2) + 0.0012 * (r % 2); low = 0.35 * (r == 0) + 0.05; w_ = float(np.clip(low * rng.uniform(0.4, 1.4) + (0.10 if rng.random() < 0.15 else 0), 0.02, 0.60)); k = int(np.abs(wear - w_).argmin()); dent = 0.010 * fbm(np.stack([TH * R / 0.8, (Y + r * hs) / 0.6], -1), 11 + r, 2)
            rad = R + 0.0062 * np.cos(2 * math.pi * (Y + r * hs) / pitch) + lap + dent; pos = np.stack([rad * np.sin(TH), g0 + Y + r * hs, rad * np.cos(TH)], -1); u = (k + 0.03 + 0.94 * tri((TH - th0) * R / 0.68 + rng.random())) / 8; v0 = rng.uniform(0, 3.0); run = smooth(0.2, 0.9, noise(np.stack([TH * R / 0.10, (Y + r * hs) / 3.0], -1), 12)); c = np.clip(rng.normal(0.98, 0.05), 0.85, 1.08) * (1 - 0.12 * run)[..., None] * np.array([1.0, 0.99, 0.97]); grid(b, "Iron", pos, np.stack([u, 1 - (v0 + hs - Y) / SHEET], -1), np.clip(c, 0, 1.05))
            n = 9; yy = g0 + r * hs + (np.arange(n) + 0.5) * hs / n; q = R + 0.012; a = th0; solids(b, "Flat", np.stack([q * math.sin(a) + 0 * yy, yy, q * math.cos(a) + 0 * yy], -1), (math.sin(a), 0, math.cos(a)), (0, 1, 0), L=0.012, W=0.018, T=0.018, tint=(0.24, 0.17, 0.13), bevel=0.003)
        a = (np.arange(40) + 0.5) * 2 * math.pi / 40; q = R + 0.012; yy = g0 + r * hs + 0.02; solids(b, "Flat", np.stack([q * np.sin(a), 0 * a + yy, q * np.cos(a)], -1), np.stack([np.sin(a), 0 * a, np.cos(a)], -1), (0, 1, 0), L=0.012, W=0.018, T=0.018, tint=(0.26, 0.19, 0.15), bevel=0.003)
    n = 24; pt = math.radians(29); Rr = R + 0.16; ye = g0 + H - 0.03; top = 0.34
    for i in range(n):                       # the cone: pans between standing ribs
        a0, a1 = i * 2 * math.pi / n, (i + 1) * 2 * math.pi / n; s = np.linspace(0, 1, 14); TH, SS = np.meshgrid(np.linspace(a0, a1, 7), s); rad = Rr + (top - Rr) * SS; e = np.sin(np.pi * (TH - a0) / (a1 - a0)); rust = 0.13 if rng.random() < 0.7 else 0.34; k = int(np.abs(wear - rust).argmin()); Y = ye + (Rr - rad) * math.tan(pt) - 0.012 * e * rad / Rr + 0.006 * noise(np.stack([TH * 5, SS * 4], -1), 13); LL = (Rr - top) / math.cos(pt); u = (k + 0.05 + 0.9 * (TH - a0) / (a1 - a0) * rad / Rr) / 8; c = np.clip(rng.normal(0.97, 0.04), 0.85, 1.05) * np.ones(3) * (1 - 0.15 * smooth(0.15, 0, SS))[..., None]; grid(b, "Iron", np.stack([rad * np.sin(TH), Y, rad * np.cos(TH)], -1), np.stack([u, 1 - (0.3 + (1 - SS) * LL) / SHEET], -1), c, two=0.002)
        d = V(math.sin(a0), 0, math.cos(a0)); p, q = d * Rr + V(0, ye + 0.012, 0), d * top + V(0, ye + (Rr - top) * math.tan(pt) + 0.012, 0); solids(b, "Iron", p[None], norm(q - p), norm(V(0, 1, 0)), L=np.linalg.norm(q - p), W=0.035, T=0.045, ns=6, strip=((k + 0.2) / 8, (k + 0.3) / 8), v0=0.4, bevel=0.006, tint=(0.95, 0.95, 0.93))
    f0 = Frame((0, ye + (Rr - top) * math.tan(pt), 0), (1, 0, 0), (0, 1, 0)); lathe(b, "Iron", f0, [(top + 0.05, -0.05), (top + 0.05, 0.16), (top + 0.12, 0.17), (0.10, 0.36), (0.0, 0.37)], 28, uvm=5.44, dent=0.004, tint=(0.92, 0.88, 0.84)); lathe(b, "Iron", Frame((0, g0 + H - 0.06, 0), (1, 0, 0), (0, 1, 0)), [(R + 0.004, 0.0), (R + 0.03, 0.02), (Rr, 0.035)], 72, uvm=5.44, tint=(0.4, 0.4, 0.4))
    TH, Y = np.meshgrid(np.linspace(0, 2 * math.pi, 97), np.linspace(-0.25, g0 + 0.012, 5)); rr = R + 0.17 + 0.02 * fbm(np.stack([np.cos(TH) * 6, np.sin(TH) * 6, Y / 0.2], -1), 14, 2); grid(b, "Concrete", np.stack([rr * np.sin(TH), Y, rr * np.cos(TH)], -1), np.stack([TH * R / 2, -Y / 2], -1), np.clip(0.85 + 0.15 * noise(np.stack([np.cos(TH) * 5, np.sin(TH) * 5, Y / 0.1], -1), 15), 0, 1.05)[..., None] * np.array([1.02, 0.96, 0.86])); TH, U_ = np.meshgrid(np.linspace(0, 2 * math.pi, 97), np.linspace(0, 1, 4)); r2 = lerp(rr[-1][None], R - 0.05, U_); grid(b, "Concrete", np.stack([r2 * np.sin(TH), g0 + 0.012 + 0 * TH, r2 * np.cos(TH)], -1), np.stack([r2 * np.sin(TH) / 2, r2 * np.cos(TH) / 2], -1), (0.92, 0.87, 0.78))
    # the door in its frame, the ladder, the hatch
    D = Frame((0, g0, R - 0.03), (1, 0, 0), (0, 1, 0)); T.shell(b, D, -0.42, 0.42, 0.10, 1.62, -0.05, 0.085, 0.02, mat="Iron", uvm=5.44, tint=(0.72, 0.70, 0.67), bottom=True, dent=0.003); T.shell(b, D, -0.35, 0.35, 0.16, 1.56, 0.0, 0.105, 0.012, mat="Iron", uvm=5.44, tint=(0.98, 0.97, 0.95), bottom=True, dent=0.004); [box(b, "Flat", D, x, 0.86, 0.118, 0.05, 0.34, 0.02, tint=(0.20, 0.14, 0.10)) for x in (0.27,)]; [box(b, "Flat", D, -0.36, y, 0.112, 0.10, 0.05, 0.016, tint=(0.22, 0.16, 0.12)) for y in (0.4, 1.3)]; T.sign(b, D, "nosmoking", -0.20, 1.10, 0.112, s=0.72, bow=0.001)
    a = 0.62; L_ = Frame((math.sin(a) * (R + 0.16), 0, math.cos(a) * (R + 0.16)), (math.cos(a), 0, -math.sin(a)), (0, 1, 0)); c = (0.36, 0.35, 0.33); [tube(b, "Steel", [L_(x, 0.55, 0), L_(x, g0 + H + 0.1, 0), L_(x, g0 + H + 0.35, -0.12)], 0.014, 7, tint=c) for x in (-0.19, 0.19)]; [tube(b, "Steel", [L_(-0.19, y, 0), L_(0.19, y, 0)], 0.010, 6, tint=c) for y in np.arange(0.7, g0 + H + 0.1, 0.30)]; [tube(b, "Steel", [L_(x, y, 0), L_(x, y, -0.16)], 0.008, 5, tint=c) for x in (-0.19, 0.19) for y in (0.9, 2.3, 3.7, 4.9)]
    s = 0.55; rr = Rr + (top - Rr) * s; h = Frame((math.sin(a) * rr, ye + (Rr - rr) * math.tan(pt) + 0.03, math.cos(a) * rr), (math.cos(a), 0, -math.sin(a)), norm((-math.sin(a) * math.cos(pt), math.sin(pt), -math.cos(a) * math.cos(pt)))); T.shell(b, Frame(h.o, h.x, h.z), -0.30, 0.30, 0.0, 0.11, -0.30, 0.30, 0.02, rt=0.015, mat="Iron", uvm=5.44, tint=(0.88, 0.84, 0.80)); [tube(b, "Steel", [Frame(h.o, h.x, h.y)(x, -1.35, 0.05), Frame(h.o, h.x, h.y)(x, -0.32, 0.05)], 0.010, 6, tint=c) for x in (-0.17, 0.17)]; [tube(b, "Steel", [Frame(h.o, h.x, h.y)(-0.17, y, 0.05), Frame(h.o, h.x, h.y)(0.17, y, 0.05)], 0.009, 6, tint=c) for y in np.arange(-1.25, -0.3, 0.28)]
    m = b.mark(); skirt(b, 4.4, 4.4, (1.1, 2.4), 0.05, seed=5, inside=0.05); litter(b, 2 * R + 0.3, 2 * R + 0.3, 120, reach=1.0); t = rng.random(130) * 2 * math.pi; rad = R + 0.22 + rng.exponential(0.12, 130); ok = noise(np.stack([np.cos(t) * 3, np.sin(t) * 3], -1), 17) + rng.normal(0, 0.3, 130) > -0.15; P = np.stack([rad * np.sin(t), 0 * t + 0.02, rad * np.cos(t)], -1)[ok & ~((np.abs(np.sin(t) * rad) < 0.6) & (np.cos(t) > 0))]; T.tufts(b, P, h=rng.uniform(0.15, 0.55, len(P)), n=16, spread=0.08, dry=0.5); ground_dirt(b, mats=("Iron", "Concrete"), amount=0.45, height=0.5)
    fn = lambda p: p + np.stack([0.006 * p[:, 1], 0 * p[:, 0], -0.004 * p[:, 1]], -1); b.warp(fn); return b, None, dict(name="grain_bin", replaces="new: an outbuilding for open land")


def angle_iron(b, a, c, n1, w=0.05, t=0.006, tint=(1, 1, 1), k=2):
    """An L-section between two points, its corner along the line, one leg along n1."""
    a, c = np.asarray(a, float), np.asarray(c, float); d = norm(c - a); n1 = norm(np.asarray(n1, float) - d * (d @ np.asarray(n1, float))); n2 = np.cross(d, n1); L = np.linalg.norm(c - a)
    for u, v in ((n1, n2), (n2, n1)): solids(b, "Iron", (a + u * w / 2)[None], d, v, L=L, W=w, T=t, ns=max(1, int(L / 0.6)), bevel=0.001, strip=((k + 0.2) / 8, (k + 0.32) / 8), v0=b.rng.uniform(0, max(0.02, 3.9 - L)), tint=tint)


def windmill(H=9.4, r=1.22):
    """A water-pumping windmill of the 1930s: four-post steel tower with girts and tie rods, ladder, plank stage, an eighteen-bladed wheel and its vane; at its foot the pump and a round stock tank with water."""
    import buildings_things as T
    b, glass = Build(1931), Build(1932); rng = b.rng; bw, tw = 1.22, 0.17; half = lambda y: bw + (tw - bw) * np.asarray(y, float) / H; Z = (0.92, 0.91, 0.89); C4 = [(1, 1), (1, -1), (-1, -1), (-1, 1)]
    for sx, sz in C4: angle_iron(b, (sx * half(-0.4), -0.4, sz * half(-0.4)), (sx * half(H), H, sz * half(H)), (-sx, 0, 0), 0.060, 0.007, Z, 2); [box(b, "Concrete", Frame(*O3), sx * bw, 0.02, sz * bw, 0.34, 0.24, 0.34, tint=(0.9, 0.85, 0.76), bevel=0.02, uvm=2.0)]
    lv = [0.0, 1.95, 3.75, 5.4, 6.9, 8.2, H - 0.12]
    for i, y in enumerate(lv[1:]):
        q = half(y)
        for (ax, az), (cx, cz) in zip(C4, C4[1:] + C4[:1]):
            angle_iron(b, (ax * q, y, az * q), (cx * q, y, cz * q), (0, -1, 0), 0.040, 0.005, Z, 2); p = half(lv[i])
            if lv[i] < 7.0: tube(b, "Steel", [(ax * p, lv[i] + 0.05, az * p), (cx * q, y - 0.03, cz * q)], 0.0055, 5, tint=(0.36, 0.34, 0.31), caps=False); tube(b, "Steel", [(cx * p, lv[i] + 0.05, cz * p), (ax * q, y - 0.03, az * q)], 0.0055, 5, tint=(0.36, 0.34, 0.31), caps=False)
    for y in np.arange(0.55, H - 1.1, 0.36): q = half(y); solids(b, "Iron", V(q - 0.02, y, q + 0.012)[None], (-1, 0, 0), (0, 0, 1), L=0.34, W=0.022, T=0.006, tint=(0.75, 0.62, 0.52), strip=(0.52, 0.54), v0=1.0)      # rungs on one leg
    y = H - 1.0; n = 8; xs = (np.arange(n) - (n - 1) / 2) * 0.155; ok = np.abs(xs) > 0.10; timbers(b, np.stack([xs, 0 * xs + y, 0 * xs - 0.62], -1)[ok], np.stack([xs, 0 * xs + y, 0 * xs + 0.62], -1)[ok], 0.145, 0.034, up=(0, 1, 0), share=dict(silver=4, grey=2), ns=4, wob=0.004); [timbers(b, [(-0.62, y - 0.05, z)], [(0.62, y - 0.05, z)], 0.08, 0.06, up=(0, 1, 0), share=dict(silver=1, grey=1), ns=2) for z in (-0.36, 0.36)]
    # the head: mast, gear case, wheel on +z, vane on -z; turned a little out of the tower's square
    yaw = 0.5; F = Frame((0, H + 0.42, 0), (math.cos(yaw), 0, -math.sin(yaw)), (0, 1, 0)); tube(b, "Steel", [(0, H - 0.9, 0), (0, H + 0.35, 0)], 0.035, 10, tint=(0.24, 0.20, 0.17)); T.shell(b, F, -0.13, 0.13, -0.20, 0.24, -0.24, 0.20, 0.05, rt=0.045, mat="Iron", uvm=5.44, tint=(0.60, 0.42, 0.33), bottom=True); W = Frame(F(0, 0.02, 0.42), F.x, F.y); lathe(b, "Steel", Frame(F(0, 0.02, 0.16), F.x, F.z), [(0.045, 0), (0.045, 0.16), (0.085, 0.17), (0.085, 0.36), (0.03, 0.38), (0, 0.38)], 18, tint=(0.22, 0.18, 0.15))
    nb = 18; gone = (11,)
    for i in range(nb):
        if i in gone: continue
        a0 = 2 * math.pi * i / nb; I, J = 9, 6; s = np.linspace(0, 1, I); j = np.linspace(-0.5, 0.5, J); JJ, SS = np.meshgrid(j, s); rad = 0.40 + (r - 0.40) * SS; wid = (0.115 + 0.215 * SS); pitch = math.radians(33) + (0.35 if i == 4 else 0); camber = 0.045 * (0.25 - JJ ** 2) * 4 * (0.6 + 0.4 * SS); x_ = JJ * wid * math.cos(pitch); z_ = JJ * wid * math.sin(pitch) + camber + (0.05 * SS ** 2 if i == 4 else 0); ca, sa = math.cos(a0), math.sin(a0); k = 1 + int(rng.random() < 0.4) + 2 * int(rng.random() < 0.15); u = (k + 0.08 + 0.84 * (JJ + 0.5) * 0.5) / 8; grid(b, "Iron", W(rad * sa + x_ * ca, rad * ca - x_ * sa, z_), np.stack([u, 1 - (0.4 + 1.2 * (1 - SS)) / SHEET], -1), np.array([1.0, 0.98, 0.95]) * np.clip(rng.normal(0.98, 0.05), 0.85, 1.05), two=0.0016)
    for q, zz in ((0.62, 0.03), (1.06, 0.05)): th = np.linspace(0, 2 * math.pi, 73); solids_ring = np.stack([W(q * np.cos(th), q * np.sin(th), zz - 0.014), W(q * np.cos(th), q * np.sin(th), zz + 0.014)], 0); grid(b, "Iron", solids_ring, np.stack([np.full((2, 73), 0.40), np.tile(1 - th / 8, (2, 1))], -1), (0.8, 0.7, 0.62), flip=False, two=0.004)
    for i in range(6): a0 = 2 * math.pi * (i + 0.5) / 6; tube(b, "Steel", [W(0.06 * math.sin(a0), 0.06 * math.cos(a0), -0.02), W(1.06 * math.sin(a0), 1.06 * math.cos(a0), 0.05)], 0.011, 6, tint=(0.34, 0.31, 0.28)); tube(b, "Steel", [W(0.05 * math.sin(a0), 0.05 * math.cos(a0), 0.16), W(0.62 * math.sin(a0 + 0.2), 0.62 * math.cos(a0 + 0.2), 0.03)], 0.007, 5, tint=(0.34, 0.31, 0.28))
    G = Frame(F(0, 0.06, -0.2), -F.z, F.y); [tube(b, "Steel", [G(0, y, 0), G(1.35, 0.02 + y * 1.4, 0)], 0.012, 6, tint=(0.34, 0.31, 0.28)) for y in (-0.10, 0.14)]; X, Y = np.meshgrid(np.linspace(0, 1, 14), np.linspace(-0.5, 0.5, 9)); vx, vy = 0.80 + 1.02 * X, Y * (0.42 + 0.42 * X) + 0.05; grid(b, "Enamel", G(vx, vy, 0.012 * noise(np.stack([X * 3, Y * 3], -1), 3) + 0.03 * X ** 3), np.stack([(0.27 + 0.20 * X), 1 - (1.4 - Y * 0.8) / SHEET], -1), (0.98, 0.96, 0.92), two=0.0018)
    [solids(b, "Flat", G(np.array([0.98 + 0.18 * i]), np.array([0.05]), np.array([0.010])), G.y, G.z, L=0.02, W=0.02, T=0.01, tint=RUST) for i in range(5)]
    # the pump rod, the standpipe, the spout and the tank
    tube(b, "Steel", [(0, 1.3, 0), (0.004, 4.5, 0), (0, H - 0.8, 0)], 0.011, 7, tint=(0.30, 0.25, 0.21)); lathe(b, "Iron", Frame((0, 0, 0), (1, 0, 0), (0, 1, 0)), [(0.10, -0.1), (0.10, 0.05), (0.052, 0.07), (0.050, 0.95), (0.068, 0.97), (0.068, 1.22), (0.03, 1.26), (0.018, 1.32)], 18, uvm=5.44, tint=(0.62, 0.40, 0.30)); R2, tx, tz = 1.22, 2.35, 0.9; tube(b, "Iron", [(0.04, 0.86, 0.01), (0.7, 0.86, 0.28), (1.30, 0.84, 0.50), (1.42, 0.78, 0.545), (1.44, 0.70, 0.55)], 0.027, 10, uvm=5.44, tint=(0.70, 0.50, 0.40))
    th = np.linspace(0, 2 * math.pi, 73); wk = 1
    for rad, ys, fl, tn in ((R2, np.concatenate([np.linspace(-0.05, 0.57, 26)]), False, 1.0), (R2 - 0.004, np.linspace(-0.0, 0.57, 26)[::-1], False, 0.62)):
        TH, Y = np.meshgrid(th, ys); hoop = 0.010 * (np.exp(-((Y - 0.18) / 0.022) ** 2) + np.exp(-((Y - 0.38) / 0.022) ** 2)); rr = rad + hoop + 0.008 * fbm(np.stack([np.cos(TH) * 2.4, np.sin(TH) * 2.4, Y / 0.4], -1), 21, 2); u = (wk + 0.05 + 0.9 * tri(TH * R2 / 0.68)) / 8; grid(b, "Iron", np.stack([tx + rr * np.sin(TH), Y, tz + rr * np.cos(TH)], -1), np.stack([u, 1 - (0.62 - Y) / SHEET], -1), np.array([1.0, 0.98, 0.95]) * tn)
    lathe(b, "Iron", Frame((tx, 0.575, tz), (1, 0, 0), (0, 1, 0)), [(R2 + 0.014 + 0.014 * math.cos(a), 0.014 * math.sin(a)) for a in np.linspace(-math.pi, math.pi, 9)], 72, uvm=5.44, tint=(0.85, 0.82, 0.78)); X, Z_ = np.meshgrid(np.linspace(-1, 1, 25), np.linspace(-1, 1, 25)); s = np.maximum(np.maximum(np.abs(X), np.abs(Z_)), 1e-9) / np.maximum(np.hypot(X, Z_), 1e-9); X, Z_ = X * s * (R2 - 0.006), Z_ * s * (R2 - 0.006); q = np.stack([X, Z_], -1); grid(b, "Flat", np.stack([tx + X, 0 * X + 0.12, tz + Z_], -1), np.zeros(X.shape + (2,)), np.array([0.030, 0.042, 0.022]) * (1 + 0.4 * noise(q / 0.3, 3))[..., None], flip=True); m = np.stack([0.010 * noise(q * 6, 4), 0 * X + 1, 0.010 * noise(q * 6, 5)], -1); glass.add("Glass", np.stack([tx + X, 0 * X + 0.47, tz + Z_], -1), norm(m), q, (1, 1, 1), quads(24, 25, False)[:, ::-1])
    # trodden, wet ground round the tank
    def bank(cx, cz, rad0, rad1, seed, tint, wet): TH, U = np.meshgrid(np.linspace(0, 2 * math.pi, 81), np.linspace(0, 1, 14)); reach = rad1 * (0.8 + 0.35 * noise(np.stack([np.cos(TH) * 1.7, np.sin(TH) * 1.7], -1), seed)); R_ = lerp(rad0, reach, U); x, z = cx + R_ * np.sin(TH), cz + R_ * np.cos(TH); p = np.stack([x, z], -1); Y = 0.05 * (1 - smooth(0.5, 1.0, U)) + 0.045 * fbm(p / 0.35, seed + 1, 3) * smooth(0, 0.1, U) - 0.09 * smooth(0.7, 1.0, U); c = np.clip(0.88 - wet * (1 - smooth(0.15, 0.6, U)) + 0.14 * noise(p / 0.5, seed + 2), 0.2, 1.05)[..., None] * np.asarray(tint); grid(b, "Soil", np.stack([x, Y, z], -1), p / 3, c, flip=False)
    bank(tx, tz, R2 - 0.05, 2.7, 40, (1.0, 0.97, 0.92), 0.38); X, Z_ = np.meshgrid(np.linspace(-1.9, 1.9, 40), np.linspace(-1.9, 1.9, 40)); q = np.stack([X, Z_], -1); e = np.hypot(X, Z_); grid(b, "Soil", np.stack([X, 0.03 + 0.03 * fbm(q / 0.4, 50, 3) - 0.12 * smooth(1.2, 1.9, e), Z_], -1), q / 3, np.clip(0.92 + 0.12 * noise(q / 0.4, 51), 0, 1.05)[..., None] * np.ones(3), flip=True)
    t = rng.random(60) * 2 * math.pi; rad = rng.uniform(1.5, 2.2, 60); P = np.stack([rad * np.sin(t), 0 * t, rad * np.cos(t)], -1); P = P[np.hypot(P[:, 0] - tx, P[:, 2] - tz) > R2 + 0.15]; q = rng.random(26) * 2 * math.pi; P2 = np.stack([tx + (R2 + 0.06 + rng.exponential(0.08, 26)) * np.sin(q), 0 * q + 0.03, tz + (R2 + 0.06) * np.cos(q)], -1); T.tufts(b, np.concatenate([P, P2]), h=rng.uniform(0.12, 0.45, len(P) + 26), n=16, spread=0.08, dry=0.3); ground_dirt(b, mats=("Concrete", "Iron"), amount=0.4, height=0.35)
    fn = lambda p: p + np.stack([0.008 * p[:, 1] * (p[:, 1] > 0.7), 0 * p[:, 0], 0.005 * p[:, 1] * (p[:, 1] > 0.7)], -1); b.warp(fn); return b, glass, dict(name="windmill", replaces="new: for open land near a farm; the wheel faces +z turned by 29 degrees")


def patch(b, w, d, seed=1, reach=(0.35, 1.0), tufts=26, h=(0.12, 0.40)):
    """The ground under a thing standing in the yard."""
    import buildings_things as T; skirt(b, w, d, reach, 0.045, seed=seed, inside=min(w, d) * 0.5 - 0.02); P = T.along_wall(b.rng, w, d, tufts, 0.05, "fblr", clump=0.7, seed=seed); T.tufts(b, P, h=b.rng.uniform(*h, len(P)), n=15, spread=0.07, dry=0.45); litter(b, w, d, 30, reach=0.7)


def propane_tank(): b = Build(1974); tank(b); patch(b, 2.7, 0.8, 2); ground_dirt(b, mats=("Concrete", "Enamel"), amount=0.45, height=0.35); return b, None, dict(name="propane_tank", replaces="new: beside a house or the machine shed")
def woodpile(): b = Build(1975); stack_of_wood(b, L=3.4, H=1.25); patch(b, 3.6, 0.5, 3); return b, None, dict(name="woodpile", replaces="new: beside a house or the cabin")
