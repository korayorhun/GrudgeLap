"""Parts of buildings made with buildings_lib: plank and clapboard walls, windows with their curtains, doors, stone footings, the dirt at a wall's foot, brick, gutters.
Every function takes the Build and a Frame: x along the wall from its left end as seen from outside, y up from the ground, z outwards from the wall's plane."""
import math
import numpy as np
from buildings_lib import *

RUST, IRON_BLACK, RUBBER = (0.115, 0.050, 0.026), (0.035, 0.032, 0.030), (0.022, 0.022, 0.023)
STONES = np.array([(0.92, 0.86, 0.78), (0.76, 0.74, 0.71), (1.0, 0.86, 0.70), (0.72, 0.63, 0.52), (0.95, 0.76, 0.66), (0.60, 0.58, 0.57), (0.84, 0.78, 0.66), (0.98, 0.93, 0.84)])

# What each material is drawn with: file stems in textures/, or plain colour from the vertices alone.
MATERIALS = {
    "BoardsRed": dict(color="boards_red", normal="boards_red", orm="boards_red"), "Boards33": dict(color="boards_33", normal="boards_33", orm="boards_33"),
    "BoardsWhite": dict(color="boards_white", normal="boards_white", orm="boards_white"), "WoodGrey": dict(color="wood_grey", normal="wood_grey", orm="wood_grey"),
    "Iron": dict(color="iron", normal="iron", orm="iron"), "Soil": dict(color="soil", normal="soil", orm="soil"), "Stone": dict(color="stone", normal="stone", orm="stone"), "Concrete": dict(color="concrete", normal="concrete", orm="concrete"),
    "Stucco": dict(color="stucco", normal="stucco", orm="stucco"), "StuccoWorn": dict(color="stucco_worn", normal="stucco_worn", orm="stucco_worn"), "Enamel": dict(color="enamel", normal="enamel", orm="enamel"), "Signs": dict(color="signs", normal="signs", orm="signs"),
    "PaintedBlock": dict(color="block", normal="block", orm="block"), "Cloth": dict(rough=0.95), "Flat": dict(rough=0.85), "Rubber": dict(rough=0.6), "Steel": dict(rough=0.45, metal=0.85), "Glass": dict(factor=(0.9, 0.95, 0.93), rough=0.03, alpha=0.12, two=True),
}


def sides(w, d):
    """The four walls of a w x d plan as frames, with their widths."""
    return dict(front=(Frame((-w / 2, 0, d / 2), (1, 0, 0), (0, 1, 0)), w), back=(Frame((w / 2, 0, -d / 2), (-1, 0, 0), (0, 1, 0)), w),
                right=(Frame((w / 2, 0, d / 2), (0, 0, -1), (0, 1, 0)), d), left=(Frame((-w / 2, 0, -d / 2), (0, 0, 1), (0, 1, 0)), d))


def plank_wall(b, f, x0, x1, tiers, top, sheet, mat="BoardsRed", holes=(), wear=lambda x, y: 0 * x + 0.3, widths=(0.19, 0.28), gap=(0.002, 0.011), battens=0.85, thick=0.022, missing=0.004, new=0.008, broken=0.07, bare_at=0.86, fixed=None,
               tint=None, bow=0.008, share=None, ns=11, bottom=None):
    """Upright boards from x0 to x1 in rows (tiers: [(foot, top limit, z), ...]), cut to top(x) and round the holes [(x0, x1, y0, y1), ...]. wear(x, y) chooses the strips.
    fixed: (x0, tier, mat) sixteen boards of 0.25 m in the sheet's own order (the painted number). share: strips by kind instead of by wear. Returns the joints per tier."""
    rng = b.rng
    for q, (ya, yb, dz) in enumerate(tiers):
        e = [x0]
        while e[-1] < x1 - 0.06: e.append(min(e[-1] + rng.uniform(*widths), x1))
        if len(e) > 2 and e[-1] - e[-2] < 0.10: e.pop(-2)
        e = np.array(e); fx = None
        if fixed is not None and fixed[1] == q: fx = fixed[0]; e = np.concatenate([e[e < fx - 0.1], fx + 0.25 * np.arange(17), e[e > fx + 4.1]])
        rows = {k: [] for k in ("o", "W", "s0", "s1", "idx", "u", "tint", "mat")}; st = np.linspace(-1, 1, 4); joints = []
        for i, (a, c) in enumerate(zip(e[:-1], e[1:])):
            num = fx is not None and fx - 0.01 <= a < fx + 3.99; g = rng.uniform(*gap); xc, W = (a + c) / 2, c - a - g; xs = xc + st * W / 2; yt = np.minimum(top(xs), yb); foot = ya if bottom is None else max(ya, float(bottom(xc)))
            if yt.max() - foot < 0.08: continue
            joints.append((c, a)); r = rng.random()
            if r < missing and not num: continue
            lost = None
            if r < missing * 4 and not num: lost = rng.choice(("foot", "head"), p=(0.7, 0.3))
            hs = [(h[2], h[3]) for h in holes if min(c, h[1]) - max(a, h[0]) > 0.45 * (c - a)]
            for p0, p1 in spans(foot, float(yt.max()), hs):
                s0 = np.full(4, p0 - ya) + (rng.normal(0, 0.006, 4) if p0 == foot else 0) + (rng.normal(0, 0.012) if p0 == foot else 0); s1 = np.maximum(np.minimum(p1, yt) - ya, s0 + 0.01)
                if p0 == foot and rng.random() < broken * (1 if q == 0 else 0.12) and not num: s0 = s0 + rng.uniform(0.03, 0.42) * (0.35 + 0.65 * rng.random()) + rng.uniform(0, 0.09, 4)
                elif p0 == foot and q == 0: s0 = s0 + np.abs(rng.normal(0, 0.012, 4))
                if lost == "foot": s0 = s0 + (s1.mean() - s0.mean()) * rng.uniform(0.18, 0.55) + rng.uniform(0, 0.16, 4)
                if lost == "head": s1 = s1 - (s1.mean() - s0.mean()) * rng.uniform(0.12, 0.4) - rng.uniform(0, 0.16, 4)
                rows["o"].append(f(xc, ya, dz + thick / 2 + rng.uniform(0, 0.004))); rows["W"].append(W); rows["s0"].append(s0); rows["s1"].append(np.maximum(s1, s0 + 0.02)); w = float(wear(np.array([xc]), np.array([(p0 + p1) / 2]))[0])
                if num: k = int(round((a - fx) / 0.25)); u = ((k + 0.004) / 16, (k + 0.996) / 16); m = fixed[2]
                else:
                    m = mat
                    if share is not None: k = sheet.by_kind(rng, 1, **share)[0]
                    elif rng.random() < new: k = sheet.by_kind(rng, 1, new=1)[0] if "new" in sheet.kind else sheet.by_kind(rng, 1, silver=1)[0]
                    elif w + rng.normal(0, 0.06) > bare_at: k = sheet.by_kind(rng, 1, **({"silver": 0.7, "brown": 0.3} if "brown" in sheet.kind else {"silver": 1}))[0]
                    else: k = sheet.by_wear(rng, [w], 0.10)[0]
                    u = tuple(v[0] for v in sheet.strips(rng, [k], W / (SHEET / sheet.n)))
                rows["u"].append(u); rows["mat"].append(m); t = np.ones(3) * np.clip(rng.normal(0.95, 0.085), 0.70, 1.0); rows["tint"].append(t if tint is None else t * tint(xc, p0))
        for m in set(rows["mat"]):
            k = [i for i, v in enumerate(rows["mat"]) if v == m]; pick = lambda n: np.array([rows[n][i] for i in k]); u = pick("u"); N = len(k); t = np.concatenate([[0, 0.025, 0.06, 0.11, 0.18], np.linspace(0.27, 1, ns - 4)])
            solids(b, m, pick("o"), f.y, f.z, W=pick("W"), T=thick * rng.uniform(0.9, 1.1, N), s0=pick("s0"), s1=pick("s1"), nw=3, t=t, bevel=0.0022, bow=rng.normal(0, bow, N), crook=rng.normal(0, 0.003, N), twist=rng.normal(0, 0.018, N), cup=rng.normal(0.0015, 0.0022, N), wob=0.0022,
                   strip=(u[:, 0], u[:, 1]), v0=0.0, tint=pick("tint"), back_tint=(0.30, 0.42, 0.42) if m != "WoodGrey" else (0.5, 0.47, 0.44), cap_tint=(0.6, 0.55, 0.5))
        if battens > 0:
            o, W_, s0, s1, w = [], [], [], [], []
            for c, _ in joints[:-1]:
                if rng.random() > battens or (fx is not None and fx < c - 0.05 < fx + 3.9): continue
                W = rng.uniform(0.043, 0.062); xs = c + np.array([-1, 1]) * W / 2; yt = np.minimum(top(xs), yb); foot = ya if bottom is None else max(ya, float(bottom(c)))
                if yt.max() - foot < 0.15: continue
                for p0, p1 in spans(foot, float(yt.max()), [(h[2], h[3]) for h in holes if h[0] - 0.02 < c < h[1] + 0.02]):
                    a0 = p0 - ya + (rng.uniform(0, 0.03) if rng.random() < 0.8 else rng.uniform(0.1, 0.9)); o.append(f(c + rng.normal(0, 0.004), ya, dz + thick + 0.0095)); W_.append(W); s0.append([a0, a0 + rng.normal(0, 0.006)]); s1.append(np.maximum(np.minimum(p1, yt) - ya, a0 + 0.05)); w.append(float(wear(np.array([c]), np.array([(p0 + p1) / 2]))[0]) + 0.06)
            N = len(o)
            if N:
                w = np.array(w); k = sheet.by_kind(rng, N, **share) if share is not None else np.where(w > bare_at, sheet.by_kind(rng, N, silver=1), sheet.by_wear(rng, w, 0.10))
                solids(b, mat, np.array(o), f.y, f.z, W=np.array(W_), T=0.018, s0=np.array(s0), s1=np.array(s1), ns=8, bevel=0.002, bow=rng.normal(0.001, 0.004, N), crook=rng.normal(0, 0.004, N), wob=0.0016, strip=sheet.strips(rng, k, 0.24), tint=np.repeat(np.clip(rng.normal(0.90, 0.10, (N, 1)), 0.6, 1.0), 3, 1), back_tint=(0.4, 0.4, 0.4))


def clapboards(b, f, x0, x1, y0, top, sheet, mat="BoardsWhite", holes=(), wear=lambda x, y: 0 * x + 0.3, expo=0.108, lap=0.030, thick=0.013, lengths=(1.8, 4.9), missing=0.006, tint=None, bare_at=0.9, left=None, right=None):
    """Lapped siding: each course a board tilted over the one below. top: number, or function of x for a gable (the courses are cut along it); left/right(y) override the ends (gables cut both sides)."""
    rng = b.rng; rows = {k: [] for k in ("o", "s0", "s1", "idx", "tint", "tilt", "lift")}; y = y0; ymax = top if np.isscalar(top) else max(top(np.linspace(x0, x1, 200))); k = 0
    while y < ymax - 0.02:
        lo = x0 if left is None else max(x0, left(y)); hi = x1 if right is None else min(x1, right(y)); lo2 = x0 if left is None else max(x0, left(y + expo)); hi2 = x1 if right is None else min(x1, right(y + expo))
        if hi - lo > 0.05:
            for a, c in spans(lo, hi, [(h[0], h[1]) for h in holes if h[2] < y + expo * 0.75 and h[3] > y + expo * 0.35]):
                j = [a]
                while c - j[-1] > 0.05: j.append(min(j[-1] + rng.uniform(*lengths) * (0.5 if len(j) == 1 else 1), c))
                if len(j) > 2 and j[-1] - j[-2] < 0.35: j.pop(-2)
                for p, q in zip(j[:-1], j[1:]):
                    if rng.random() < missing: continue
                    g = rng.uniform(0.0004, 0.003); s0 = [p + g if p > lo + 1e-6 else p, (p + g) if p > lo + 1e-6 else max(p, lo2)]; s1 = [q - g if q < hi - 1e-6 else q, (q - g) if q < hi - 1e-6 else min(q, hi2)]
                    rows["o"].append((0.0, y + rng.normal(0, 0.0014))); rows["s0"].append(s0); rows["s1"].append([max(s1[0], s0[0] + 0.01), max(s1[1], s0[1] + 0.01)]); w = float(wear(np.array([(p + q) / 2]), np.array([y]))[0])
                    rows["idx"].append(sheet.by_kind(rng, 1, silver=1)[0] if w + rng.normal(0, 0.05) > bare_at else sheet.by_wear(rng, [w], 0.07)[0]); t = np.ones(3) * np.clip(rng.normal(0.96, 0.035), 0.8, 1.0); rows["tint"].append(t if tint is None else t * tint((p + q) / 2, y)); rows["lift"].append(rng.exponential(0.0012) + (0.010 if rng.random() < 0.012 else 0))
        y += expo; k += 1
    N = len(rows["o"]); H = expo + lap; o = np.array(rows["o"]); lift = np.array(rows["lift"]); ang = (thick * 0.95 + lift) / expo; a = f.x; up = norm(f.y[None] - f.z[None] * ang[:, None]); n = np.cross(a[None], up)      # along x: width direction is a x n, which must look down
    s0, s1 = np.array(rows["s0"]), np.array(rows["s1"]); mid = f(0 * o[:, 0], o[:, 1], thick * 0.5 + lift + 0.003) + up * (H / 2); L = float((s1 - s0).mean()) if N else 1
    # solids' width axis is a x n; with a = x and n = out that is -y (down): station 0 is the upper edge, so the ends are given upper first
    ns = 10; nrm = norm(np.cross(np.repeat(f.x[None], N, 0), up)); return solids(b, mat, mid, a, nrm, W=H, T=thick, s0=s0[:, ::-1], s1=s1[:, ::-1], ns=ns, nw=1, bevel=0.0016, bow=rng.normal(0, 0.0012, N), wob=0.0010, twist=rng.normal(0, 0.006, N), strip=sheet.strips(rng, np.array(rows["idx"]), 1.0), v0=rng.uniform(0, 0.6, N) - s0[:, 0],
                                                                                              tint=np.array(rows["tint"]), back=True, caps=(True, True), back_tint=(0.3, 0.3, 0.3), cap_tint=(0.6, 0.58, 0.55), post=lap_shade)


def lap_shade(pos, col, t, x):
    """The upper, tucked edge of a clapboard is darker, the lip a touch lighter and dirtier in places."""
    g = np.where(x < 0, 0.82, 1.0); col *= g[None, None, :, None]


def panel(b, mat, f, x0, x1, y0, top, z, holes=(), tint=(1, 1, 1), uvm=2.0, cell=0.6, out=True, bump=0.0, shade=None):
    """A flat wall with rectangular holes and a sloped top, as a lattice cut at the holes' edges. out: seen from z+. shade(x, y) tints it; bump metres of unevenness."""
    fx = top if callable(top) else (lambda x: 0 * np.asarray(x, float) + top); xs = sorted({x0, x1, *[min(max(v, x0), x1) for h in holes for v in h[:2]]}); X = [xs[0]]
    for a, c in zip(xs[:-1], xs[1:]): X += list(np.linspace(a, c, max(1, int(math.ceil((c - a) / cell))) + 1)[1:])
    ys = sorted({y0, *[max(v, y0) for h in holes for v in h[2:]]}); P, UV, T, C, m = [], [], [], [], 0; X = np.array(X)
    for a, c in zip(X[:-1], X[1:]):
        if c - a < 1e-6: continue
        xm = (a + c) / 2; hs = [(h[2], h[3]) for h in holes if h[0] - 1e-6 < xm < h[1] + 1e-6]; ta, tc = float(fx(a)), float(fx(c)); tm = max(ta, tc)
        for p, q in spans(y0, tm, hs):
            n = max(1, int(math.ceil((q - p) / cell))); at_top = q >= tm - 1e-6
            for i in range(n + 1): u = i / n; ya = p + (min(q, ta) - p) * u if at_top else p + (q - p) * u; yc = p + (min(q, tc) - p) * u if at_top else p + (q - p) * u; P += [(a, max(ya, p)), (c, max(yc, p))]
            for i in range(n): k = m + 2 * i; T += [(k, k + 1, k + 3), (k, k + 3, k + 2)]
            m += 2 * (n + 1)
    P = np.array(P); zz = np.full(len(P), z) + (bump * fbm(P / 0.9, b.seed + 40, 3) if bump else 0); C = np.ones((len(P), 3)) * np.asarray(tint) * (1 if shade is None else shade(P[:, 0], P[:, 1])); T = np.array(T); T = T if out else T[:, ::-1]; pos = f(P[:, 0], P[:, 1], zz)
    n = np.repeat(f.z[None] * (1 if out else -1), len(P), 0)
    if bump:
        e = 0.03; g = lambda dx, dy: bump * fbm((P + (dx, dy)) / 0.9, b.seed + 40, 3); n = norm(n - f.x[None] * ((g(e, 0) - g(-e, 0)) / (2 * e))[:, None] - f.y[None] * ((g(0, e) - g(0, -e)) / (2 * e))[:, None])
    return b.add(mat, pos, n, P / uvm * (1, -1), C, T)


def footing(b, f, width, h, deep=0.25, proud=0.05, wear=1.0, mortar=(0.62, 0.58, 0.52), k=2, size=(0.20, 0.46), back=0.30):
    """A field-stone footing h high along a wall, bedded deep below the ground, with a rough mortar face behind the stones."""
    rng = b.rng; c, s, t = [], [], []; y = -deep
    while y < h - 0.03:
        hh = min(rng.uniform(0.12, 0.27), h - y + 0.02); x = -rng.uniform(0, 0.2)
        while x < width:
            w = rng.uniform(*size) * rng.choice((0.55, 0.8, 1.0, 1.0, 1.35)); z0 = proud - 0.10 + rng.normal(0, 0.024); tn = lambda: STONES[rng.integers(len(STONES))] * rng.uniform(0.62, 1.05)
            if hh > 0.17 and rng.random() < 0.28:      # two small stones one above the other
                q = rng.uniform(0.38, 0.62) * hh; c += [(x + w / 2, y + q / 2, z0), (x + w / 2 + rng.normal(0, 0.02), y + q + (hh - q) / 2, z0 + rng.normal(0, 0.012))]; s += [(w, q * 1.02, 0.26), (w * rng.uniform(0.8, 1.0), (hh - q) * 1.04, 0.26)]; t += [tn(), tn()]
            else: c.append((x + w / 2, y + hh / 2 + rng.normal(0, 0.016), z0)); s.append((w * 1.03, hh * rng.uniform(0.86, 1.16), rng.uniform(0.24, 0.34))); t.append(tn())
            x += w * 0.985
        y += hh * 0.96
    c, s = np.array(c), np.array(s); stones(b, "Stone", f(c[:, 0], c[:, 1], c[:, 2]), s, f, k=k, uvm=1.1, tint=np.array(t) * wear, rough=0.22, boxy=0.45)
    nx, ny = max(2, int(width / 0.12)), 6; X, Y = np.meshgrid(np.linspace(-0.02, width + 0.02, nx + 1), np.linspace(-deep, h, ny + 1)); Z = proud - 0.055 + 0.03 * fbm(np.stack([X / 0.15, Y / 0.15], -1), b.seed + 2); grid(b, "Concrete", f(X, Y, Z), np.stack([X / 2, -Y / 2], -1), mortar)
    grid(b, "Concrete", f(X[:2], np.array([[h], [h]]) * np.ones((1, nx + 1)), np.array([[proud - 0.04], [-back]]) * np.ones((1, nx + 1))), np.stack([X[:2] / 2, np.array([[0], [0.15]]) * np.ones((1, nx + 1))], -1), np.asarray(mortar) * 0.8)


def skirt(b, w, d, out=(0.5, 1.3), rise=0.07, mat="Soil", uvm=3.0, tint=(1, 1, 1), step=0.14, holes=None, seed=0, corner=0.25, inside=0.12):
    """The bare, trodden and washed ground against a building of w x d: a low irregular bank that runs out under the terrain, so that no wall meets a flat plane."""
    rx, rz = w / 2, d / 2; per = [(rx, rz, 0, 1), (rx, -rz, 1, 0), (-rx, -rz, 0, -1), (-rx, rz, -1, 0)]; P, N2 = [], []
    for i in range(4):          # the outline just inside the wall, with rounded corners outwards
        (x0, z0), (x1, z1) = per[i][:2], per[(i + 1) % 4][:2]; L = math.hypot(x1 - x0, z1 - z0); n = int(L / step); dx, dz = (x1 - x0) / L, (z1 - z0) / L; nx, nz = (-dz, dx) if (-dz) * (x0 + x1) + dx * (z0 + z1) > 0 else (dz, -dx)
        for k in range(n): P.append((x0 + dx * L * k / n, z0 + dz * L * k / n)); N2.append((nx, nz))
        ax, az = nx, nz; nn = per[(i + 1) % 4]; (x2, z2) = per[(i + 2) % 4][:2]; M = math.hypot(x2 - x1, z2 - z1); ex, ez = (x2 - x1) / M, (z2 - z1) / M; bx, bz = (-ez, ex) if (-ez) * (x1 + x2) + ex * (z1 + z2) > 0 else (ez, -ex)
        for k in range(8): t = (k + 0.5) / 8 * math.pi / 2; P.append((x1, z1)); N2.append((ax * math.cos(t) + bx * math.sin(t), az * math.cos(t) + bz * math.sin(t)))
    P, N2 = np.array(P + P[:1]), np.array(N2 + N2[:1]); m = len(P); r = np.linspace(0, 1, 11) ** 1.25; reach = out[0] + (out[1] - out[0]) * np.clip(0.5 + 0.9 * noise(P / 1.9 + 3.3, seed + b.seed), 0, 1); reach[-1] = reach[0]
    X = P[None, :, 0] + N2[None, :, 0] * (r[:, None] * (reach + inside) - inside); Z = P[None, :, 1] + N2[None, :, 1] * (r[:, None] * (reach + inside) - inside); q = np.stack([X, Z], -1)
    Y = rise * (1 - smooth(0.0, 0.85, r))[:, None] * (0.7 + 0.6 * noise(P / 0.8, seed + 5)[None] * np.ones_like(X)) + 0.022 * fbm(q / 0.33, b.seed + 6, 3) - 0.10 * smooth(0.62, 1.0, r)[:, None]; Y[:, -1] = Y[:, 0]
    c = np.asarray(tint) * (0.80 + 0.22 * fbm(q / 1.1, b.seed + 8, 3) + 0.10 * r[:, None])[..., None]; return grid(b, mat, np.stack([X, Y, Z], -1), q / uvm, np.clip(c, 0.2, 1), flip=True)


def litter(b, w, d, n, reach=1.4, size=(0.02, 0.09), mat="Stone", hold=0.0):
    """Pebbles and small stones lying in the dirt round a building."""
    rng = b.rng; s = rng.integers(0, 4, n); t = rng.random(n); r = rng.gamma(1.5, reach / 3.5, n) + hold + 0.06; x = np.where(s < 2, (t - 0.5) * (w + 1), np.where(s == 2, 1, -1) * (w / 2 + r)); z = np.where(s < 2, np.where(s == 0, 1, -1) * (d / 2 + r), (t - 0.5) * (d + 1)); q = rng.uniform(*size, n)
    f = Frame((0, 0, 0), (1, 0, 0), (0, 0, -1)); stones(b, mat, np.stack([x, 0.02 - r * 0.02 + q * 0.12, z], -1), np.stack([q * rng.uniform(0.8, 1.5, n), q * rng.uniform(0.8, 1.3, n), q * 0.6], -1), f, k=1, uvm=1.0, tint=STONES[rng.integers(len(STONES), size=n)] * rng.uniform(0.6, 1.0, (n, 1)))


def pane(b, f, x0, x1, y0, y1, z, tilt=0.004, wave=0.010, cell=0.05, tint=(1, 1, 1), mat="Glass"):
    """Old cylinder glass: a little out of true and wavy, so that each pane throws the sky back differently."""
    rng = b.rng; nx, ny = max(2, int((x1 - x0) / cell)), max(2, int((y1 - y0) / cell)); X, Y = np.meshgrid(np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)); off = rng.random(2) * 50; q = np.stack([X * 6 + off[0], Y * 3.4 + off[1]], -1); tx, ty = rng.normal(0, tilt, 2)
    nx_ = tx + wave * fbm(q, b.seed + 1, 2); ny_ = ty + wave * fbm(q + 31.7, b.seed + 2, 2); n = norm(f.z + nx_[..., None] * f.x + ny_[..., None] * f.y); I, J = X.shape; return b.add(mat, f(X, Y, z), n, np.stack([X, -Y], -1), tint, quads(I - 1, J, False))


def folds(b, f, x0, x1, y0, y1, z, tint, n=5, depth=0.022, gather=0.35, sag=0.0, mat="Cloth", seed=0, sheer=0.0):
    """A hanging curtain: folds that deepen towards the hem, a slightly uneven hem, colours a little faded in vertical bands."""
    rng = b.rng; J, I = max(24, int(abs(x1 - x0) / 0.012)), 14; u = np.linspace(0, 1, J); v = np.linspace(0, 1, I); U, W = np.meshgrid(u, v); ph = np.cumsum(np.interp(u, np.linspace(0, 1, 9), rng.uniform(0.6, 1.5, 9))); ph = ph / ph[-1] * n * 2 * math.pi
    d = depth * (0.55 + 0.45 * (1 - W)) * (1 + 0.35 * noise(np.stack([U * 7, W * 1.2], -1), seed + b.seed)); Zz = z + d * np.sin(ph[None] + 0.5 * np.sin(W * 3 + rng.random() * 6)); hem = 0.012 * np.sin(ph) + rng.normal(0, 0.012); Y = y0 + hem[None] * (1 - W) + (y1 - y0) * W; X = x0 + (x1 - x0) * U + gather * (x1 - x0) * (0.5 - U) * sag * np.sin(np.pi * np.clip(1 - W, 0, 1))
    c = np.asarray(tint) * (0.86 + 0.14 * np.sin(ph[None] + 0.4) + 0.06 * noise(np.stack([U * 11, W * 3], -1), seed + 9))[..., None]; return grid(b, mat, f(X, Y, Zz), np.stack([U, W], -1), np.clip(c, 0, 1), two=0.0008)


def window(b, f, x, y, w, h, sheet, glass=None, kind="double", bars=(2, 1), wear=0.35, trim=0.11, tint=(1, 1, 1), sash_tint=None, sill=True, open_=0.0, broken=0, curtain="panels", cloth=(0.55, 0.52, 0.44), depth=0.13, head=0.03, mat="BoardsWhite", shade=0.35, proud=0.022, boarded=False, cased=True, trim_z=0.0):
    """A sash window in the hole (x, y, w, h) of a wall: casing, drip cap, sill with horns, jambs, two sashes with glazing bars, one wavy pane per light, curtains behind.
    glass: the Build that takes the panes (kept apart: they are not opaque). broken: how many panes are gone. curtain: panels, half, shade, none."""
    rng = b.rng; glass = glass or b; st = lambda n, part: (lambda k: tuple(v[0] for v in sheet.strips(rng, k, part)))(sheet.by_wear(rng, [n], 0.10)); sash_tint = tint if sash_tint is None else sash_tint
    def bar(fr, cx, cy, cz, sx, sy, sz, wr=wear, tn=tint, **k):
        i = 0 if sx >= sy else 1; L, W = (sx, sy) if i == 0 else (sy, sx); ax = fr.x if i == 0 else fr.y; part = min(W / (SHEET / sheet.n), 1.0); return solids(b, mat, fr(cx, cy, cz) - ax * L / 2, ax, fr.z, L=L, W=W, T=sz, ns=max(1, int(L / 0.35)), bevel=0.0025, wob=0.0008, strip=st(wr + rng.normal(0, 0.08), part), v0=rng.uniform(0.02, max(3.9 - L, 0.05)), tint=np.asarray(tn) * np.clip(rng.normal(0.97, 0.04), 0.8, 1), **k)
    if cased:
        t = 0.021; z = trim_z + proud
        for sx in (x - trim / 2, x + w + trim / 2): bar(f, sx, y + h / 2, z + t / 2, trim, h + 0.01, t)
        bar(f, x + w / 2, y + h + trim * 0.55, z + t / 2 + 0.002, w + 2 * trim + 0.03, trim * 1.1, t + 0.004)
        bar(f, x + w / 2, y + h + trim * 1.1 + 0.012, z + 0.030, w + 2 * trim + 0.08, 0.05, 0.024); b.parts[-1]  # drip cap
        if sill:
            g = Frame(f(x + w / 2, y - 0.018, z + 0.020), f.x, norm(f.y - 0.16 * f.z)); q = Frame(g.o, g.x, norm(f.z * 1.0 - 0.16 * f.y)); solids(b, mat, g.o - f.x * (w / 2 + trim + 0.04), f.x, norm(f.y + 0.14 * f.z), L=w + 2 * trim + 0.08, W=0.13, T=0.036, ns=4, bevel=0.004, strip=st(min(wear + 0.25, 0.85), 1.0), v0=rng.uniform(0, 2), tint=tint)
            bar(f, x + w / 2, y - 0.085, z + t / 2 - 0.002, w + 2 * trim - 0.03, 0.085, t)
    zi = trim_z + proud
    for sx, nx in ((x + 0.010, 1), (x + w - 0.010, -1)): fr = Frame(f(sx, y + h / 2, zi - depth / 2), -f.z * nx, f.y); solids(b, mat, fr.o - f.y * h / 2, f.y, f.x * nx, L=h, W=depth, T=0.02, ns=2, strip=st(wear * 0.8, 1), v0=rng.uniform(0, 1.8), tint=np.asarray(tint) * 0.9)
    for yy, ny in ((y + h - 0.010, -1), (y + 0.010, 1)): solids(b, mat, f(x, yy, zi - depth / 2), f.x, f.y * ny, L=w, W=depth, T=0.02, ns=2, strip=st(wear, 1), v0=rng.uniform(0, 1.8), tint=np.asarray(tint) * 0.9)
    if boarded:
        n = max(3, int(h / 0.2)); g = WOOD(); k = g.by_kind(rng, n, silver=2, grey=2, brown=1, new=0.3); yy = y + (np.arange(n) + 0.5) * h / n; ang = rng.normal(0, 0.03, n); ax = f.x[None] * np.cos(ang)[:, None] + f.y[None] * np.sin(ang)[:, None]; solids(b, "WoodGrey", f(np.full(n, x - 0.1), yy, zi + 0.034), ax, f.z, L=w + 0.2 + rng.uniform(-0.05, 0.05, n), W=h / n * rng.uniform(0.75, 1.0, n), T=0.02, ns=5, nw=2, cup=0.002, wob=0.003, strip=g.strips(rng, k, 0.8), v0=rng.uniform(0, 2, n)); return
    sashes = [(y + h / 2 - 0.018, y + h - 0.02, zi - 0.048, 0)] + [(y + 0.02 + open_, y + h / 2 + 0.018 + open_, zi - 0.084, 1)] if kind == "double" else [(y + 0.02, y + h - 0.02, zi - 0.05, 0)]; lights = []
    for y0, y1, z, low in sashes:
        a, c = x + 0.02, x + w - 0.02; sr, tr, br = 0.048, 0.045 if not low else 0.036, 0.036 if not low and kind == "double" else 0.075; T = 0.034
        for sx in (a + sr / 2, c - sr / 2): bar(f, sx, (y0 + y1) / 2, z, sr, y1 - y0, T, wear + 0.05, sash_tint)
        bar(f, (a + c) / 2, y1 - tr / 2, z, c - a - 2 * sr, tr, T - 0.002, wear + 0.05, sash_tint); bar(f, (a + c) / 2, y0 + br / 2, z, c - a - 2 * sr, br, T - 0.002, wear + 0.12, sash_tint); a, c, y0, y1 = a + sr, c - sr, y0 + br, y1 - tr; nx, ny = bars; m = 0.020
        for i in range(1, nx): bar(f, a + (c - a) * i / nx, (y0 + y1) / 2, z, m, y1 - y0, 0.026, wear + 0.05, sash_tint)
        for i in range(1, ny): bar(f, (a + c) / 2, y0 + (y1 - y0) * i / ny, z, c - a, m, 0.024, wear + 0.05, sash_tint)
        lights += [(a + (c - a) * i / nx, a + (c - a) * (i + 1) / nx, y0 + (y1 - y0) * j / ny, y0 + (y1 - y0) * (j + 1) / ny, z) for i in range(nx) for j in range(ny)]
    gone = set(rng.choice(len(lights), min(broken, len(lights)), replace=False).tolist()) if broken else set()
    for i, (a, c, p, q, z) in enumerate(lights):
        if i in gone: shards(glass, b, f, a, c, p, q, z)
        else: pane(glass, f, a - 0.004, c + 0.004, p - 0.004, q + 0.004, z)
    zc = zi - depth - 0.035
    if curtain == "panels":
        k = rng.uniform(0.24, 0.40, 2); folds(b, f, x - 0.02, x + w * k[0], y - 0.05, y + h + 0.03, zc, cloth, 5, seed=1); folds(b, f, x + w * (1 - k[1]), x + w + 0.02, y - 0.05, y + h + 0.03, zc, cloth, 5, seed=2)
        if rng.random() < 0.5: folds(b, f, x - 0.02, x + w + 0.02, y + h * 0.80, y + h + 0.04, zc + 0.02, np.asarray(cloth) * 0.95, 11, 0.014, seed=3)
    elif curtain == "half": folds(b, f, x - 0.02, x + w + 0.02, y - 0.03, y + h * 0.52, zc, cloth, 12, 0.014, seed=4)
    elif curtain == "shade": s = np.clip(shade, 0.1, 0.9); grid(b, "Cloth", f(*np.meshgrid(np.linspace(x + 0.01, x + w - 0.01, 8), np.linspace(y + h * (1 - s) + 0.0, y + h + 0.02, 8)), zc + 0.03 + 0 * np.ones((8, 8))), np.zeros((8, 8, 2)), np.asarray(cloth), two=0.001); tube(b, "Flat", [f(x + 0.01, y + h * (1 - s), zc + 0.032), f(x + w - 0.01, y + h * (1 - s), zc + 0.032)], 0.006, 6, tint=np.asarray(cloth) * 0.7)


def shards(glass, b, f, a, c, p, q, z):
    """What stays of a broken pane: pointed pieces in the corners of the light."""
    rng = b.rng; cx, cy = rng.uniform(a + (c - a) * 0.3, a + (c - a) * 0.7), rng.uniform(p + (q - p) * 0.3, p + (q - p) * 0.7); C = [(a, p), (c, p), (c, q), (a, q)]
    for i in range(4):
        if rng.random() < 0.35: continue
        u, v = C[i], C[(i + 1) % 4]; t = rng.uniform(0.25, 0.75); m = (u[0] + (v[0] - u[0]) * t, u[1] + (v[1] - u[1]) * t); k = rng.uniform(0.25, 0.7); tip = (u[0] + (cx - u[0]) * k, u[1] + (cy - u[1]) * k); P = np.array([u, m, tip]); glass.add("Glass", f(P[:, 0], P[:, 1], z), np.repeat(f.z[None], 3, 0), P, (1, 1, 1), [(0, 1, 2)])


_sheets = {}
def SH(name): return _sheets.setdefault(name, Sheet(name))
def WOOD(): return SH("wood_grey")
def RED(): return SH("boards_red")
def WHITE(): return SH("boards_white")


def timbers(b, a, c, w, t, up=(0, 1, 0), share=dict(brown=2, dark=2, grey=1), tint=(1, 1, 1), mat="WoodGrey", ns=3, wob=0.004, sheet=None, v0=None, wear=None, caps=(True, True), bevel=0.004):
    """Straight pieces from points a to c (N, 3); w wide across `up`, t thick along it."""
    a, c = np.atleast_2d(np.asarray(a, float)), np.atleast_2d(np.asarray(c, float)); N = len(a); rng = b.rng; sheet = sheet or WOOD(); L = np.linalg.norm(c - a, axis=1); d = (c - a) / L[:, None]; u = np.broadcast_to(np.asarray(up, float), (N, 3)); n = norm(u - (u * d).sum(1, keepdims=True) * d)
    k = sheet.by_kind(rng, N, **share) if wear is None else sheet.by_wear(rng, np.full(N, wear), 0.12); W = np.broadcast_to(np.asarray(w, float), (N,)); part = np.minimum(W / (SHEET / sheet.n), 1.0)
    return solids(b, mat, a, d, n, L=L, W=W, T=t, ns=ns, bevel=bevel, wob=wob, strip=sheet.strips(rng, k, part), v0=rng.uniform(0, np.maximum(SHEET - L, 0.02), N) if v0 is None else v0, tint=np.asarray(tint) * np.clip(rng.normal(0.95, 0.08, (N, 1)), 0.6, 1.05), caps=caps)


def barn_door(b, f, x, y, w, h, sheet, wear=0.4, z=0.05, trim_wear=0.45, brace="X", mat="BoardsRed", tint=(1, 1, 1)):
    """One leaf of a barn door: upright boards in a white frame with a white cross."""
    rng = b.rng; plank_wall(b, Frame(f(x, y, z), f.x, f.y), 0, w, [(0, h, 0)], lambda v: 0 * v + h, sheet, mat, wear=lambda a, c: 0 * a + wear, battens=0, gap=(0.001, 0.004), missing=0, broken=0.03, new=0.0, tint=lambda a, c: np.asarray(tint), widths=(0.13, 0.19)); g = Frame(f(x, y, z + 0.022), f.x, f.y); T = 0.024; bw = 0.15; wh = WHITE()
    def piece(p, q, wd, dz=0.0): p, q = np.array(p, float), np.array(q, float); timbers(b, g(*p, T / 2 + dz)[None], g(*q, T / 2 + dz)[None], wd, T, up=f.z, sheet=wh, wear=trim_wear, mat="BoardsWhite", ns=8, wob=0.0025)
    piece((bw / 2, 0), (bw / 2, h), bw); piece((w - bw / 2, 0), (w - bw / 2, h), bw); mids = [bw / 2, h / 2, h - bw / 2] if brace != "Z1" else [bw / 2, h - bw / 2]
    for m in mids: piece((bw, m), (w - bw, m), bw)
    bays = list(zip(mids[:-1], mids[1:]))
    for i, (p, q) in enumerate(bays):
        a, c = p + bw / 2, q - bw / 2
        if brace == "X": piece((bw, a), (w - bw, c), 0.12); piece((bw, c), (w - bw, a), 0.12, 0.012)
        else: piece((bw, a if i % 2 == 0 else c), (w - bw, c if i % 2 == 0 else a), 0.12)


def strap(b, f, x, y, L, w=0.05):
    """A forged strap hinge, rusted."""
    solids(b, "Flat", f(x, y, 0.003), f.x, f.z, L=L, W=w, T=0.006, ns=4, narrow=0.45, tint=RUST); lathe(b, "Flat", Frame(f(x, y - 0.045, 0.012), f.x, f.y), [(0.0, 0), (0.013, 0), (0.013, 0.09), (0, 0.09)], 8, tint=RUST)
    for t in (0.2, 0.5, 0.85): lathe(b, "Flat", Frame(f(x + L * t, y, 0.006), f.x, f.z), [(0.011, 0), (0.008, 0.005), (0, 0.006)], 6, tint=np.array(RUST) * 0.6)


def ground_dirt(b, soil=(0.60, 0.51, 0.41), height=0.55, mats=("BoardsRed", "Boards33", "BoardsWhite", "WoodGrey", "Stucco", "StuccoWorn", "PaintedBlock", "Concrete"), amount=0.85, seed=90, base=0.0):
    """Mud thrown up by the rain along the ground, and the damp that darkens the foot of the walls: multiplied into the colours of what stands low."""
    for p in b.parts:
        if p["mat"] not in mats: continue
        q = p["pos"]; y = q[:, 1] - (base(q) if callable(base) else base); low = y < height * 1.8
        if not low.any(): continue
        r = q[low]; e = height * (0.75 + 0.55 * noise(r[:, [0, 2]] / 0.9, seed) + 0.35 * noise(r[:, [0, 2]] / 0.21, seed + 1)); a = np.clip(1 - y[low] / np.maximum(e, 0.08), 0, 1) ** 1.2 * amount; p["col"][low] *= 1 - a[:, None] * (1 - np.asarray(soil))
