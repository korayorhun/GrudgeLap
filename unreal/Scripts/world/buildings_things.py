"""Things that stand at the buildings: sign plates, cabinets of enamelled sheet steel, masonry of concrete blocks, tyres, lamps, weeds along the walls and in the joints.
Frames as everywhere: x to the right, y up, z out of the wall. Used by the gas station, the hut and the yard pieces."""
import json, math, os
import numpy as np
from buildings_lib import *
from buildings_parts import *
from buildings_yard import on_enamel, tri, place

SIGN = json.load(open(os.path.join(OUT, "textures", "sheets.json")))["signs"]["signs"]
UP = Frame((0, 0, 0), (1, 0, 0), (0, 0, -1))      # a frame lying on the ground: x to the right, y away from the front, z up


def rim(b, mat, back, front, uv=(0.1, 0.1), tint=(1, 1, 1)):
    """The edge between two loops (M, 3) that run counter-clockwise as seen from the front."""
    P = np.stack([np.concatenate([back, back[:1]]), np.concatenate([front, front[:1]])]); return grid(b, mat, P, np.broadcast_to(np.asarray(uv, float), P.shape[:2] + (2,)), tint)


def sign(b, f, name, x, y, z=0.0, s=1.0, t=0.004, bow=0.006, tint=(1, 1, 1), turn=0.0, back=(0.20, 0.13, 0.09), crop=(0, 0, 1, 1)):
    """A plate of the sign sheet, its lower left corner at (x, y), s times its painted size (s may be a pair), a little buckled, with a rusty back; turn: hanging askew about its upper left screw."""
    u0, v0, w, h = SIGN[name]; u0, v0, w, h = u0 + crop[0] * w, v0 + crop[1] * h, crop[2] * w, crop[3] * h; sx, sy = (s, s) if np.isscalar(s) else s; W, H = w * sx, h * sy; I, J = max(4, int(H / 0.07) + 1), max(5, int(W / 0.07) + 1); X, Y = np.meshgrid(np.linspace(0, W, J), np.linspace(0, H, I)); off = b.rng.random(2) * 40; Z = z + bow * fbm(np.stack([X / 0.55 + off[0], Y / 0.55 + off[1]], -1), b.seed, 2)
    g = f.at(x, y + H, 0, turn); Yg = Y - H; P = g(X, Yg, Z); m = 0.004; uv = np.stack([(u0 + m + (w - 2 * m) * X / W) / SHEET, 1 - (v0 + m + (h - 2 * m) * Y / H) / SHEET], -1); grid(b, "Signs", P, uv, tint); B = g(X, Yg, Z - t); grid(b, "Flat", B, np.zeros((I, J, 2)), back, flip=True)
    loop = lambda Q: np.concatenate([Q[0, :-1], Q[:-1, -1], Q[-1, :0:-1], Q[:0:-1, 0]]); rim(b, "Flat", loop(B), loop(P), tint=np.asarray(back) * 1.2); return W, H


def ring_of(x0, x1, z0, z1, r, n=5, step=0.14):
    """A rounded rectangle seen from above, run from the front's left end to the right and round: points (M, 2) with the seam doubled, normals, and the length along it."""
    P, N = [], []; C = [(x1 - r, z1 - r), (x1 - r, z0 + r), (x0 + r, z0 + r), (x0 + r, z1 - r)]
    for q in range(4):
        a0 = q * math.pi / 2; nx, nz = math.sin(a0), math.cos(a0); pc = C[q - 1]; cc = C[q]; s = np.array([pc[0] + r * nx, pc[1] + r * nz]); e = np.array([cc[0] + r * nx, cc[1] + r * nz]); m = max(1, int(math.ceil(np.linalg.norm(e - s) / step)))
        for i in range(m): P.append(s + (e - s) * i / m); N.append((nx, nz))
        for i in range(n): a = a0 + math.pi / 2 * i / n; P.append(np.array([cc[0] + r * math.sin(a), cc[1] + r * math.cos(a)])); N.append((math.sin(a), math.cos(a)))
    P.append(P[0]); N.append(N[0]); P, N = np.array(P), np.array(N); return P, N, np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])


def shell(b, f, x0, x1, y0, y1, z0, z1, r=0.02, rt=0.0, mat="Enamel", col=0, v0=0.4, tint=(1, 1, 1), dent=0.0, step=0.14, top=True, bottom=False, skip=None, shade=None, uvm=2.0):
    """A cabinet: a rounded rectangle drawn up from y0 to y1, its upper edge rounded by rt (<= r). skip(nx, nz) leaves out faces (a front that is built apart). shade(x, y, z) -> tint."""
    P, N, L = ring_of(x0, x1, z0, z1, r, step=step); m = max(1, int(math.ceil((y1 - rt - y0) / step))); Y = list(y0 + (y1 - rt - y0) * np.arange(m + 1) / m); I = [0.0] * len(Y)
    for a in ([math.pi / 2 * i / 5 for i in range(1, 6)] if rt else []): Y.append(y1 - rt + rt * math.sin(a)); I.append(rt * (1 - math.cos(a)))
    Y, I = np.array(Y), np.array(I); X = P[None, :, 0] - N[None, :, 0] * I[:, None]; Z = P[None, :, 1] - N[None, :, 1] * I[:, None]; YY = Y[:, None] * np.ones((1, len(P))); D = dent * fbm(np.stack([X / 0.35 + 7.7, YY / 0.4, Z / 0.35], -1), b.seed + 12, 3) if dent else 0 * X; X = X + N[None, :, 0] * D; Z = Z + N[None, :, 1] * D
    c = np.ones(X.shape + (3,)) * np.asarray(tint); c = c * shade(X, YY, Z) if shade else c; pos = f(X, YY, Z); depth = y1 - YY + I[:, None] * 0
    def lay(p, along, down):
        if mat == "Enamel": on_enamel(p, along, down, col, v0)
        else: p["uv"] = np.stack([along / uvm, down / uvm], -1)
    if skip is None: p = grid(b, mat, pos, np.zeros(X.shape + (2,)), c); lay(p, (L[None] * np.ones_like(X)).ravel(), depth.ravel())
    else:
        keep = np.array([not skip(*norm(N[j] + N[j + 1])) for j in range(len(P) - 1)]); j = 0
        while j < len(keep):
            if not keep[j]: j += 1; continue
            e = j
            while e < len(keep) and keep[e]: e += 1
            s = slice(j, e + 1); p = grid(b, mat, pos[:, s], np.zeros(X[:, s].shape + (2,)), c[:, s]); lay(p, (L[None, s] * np.ones_like(X[:, s])).ravel(), depth[:, s].ravel()); j = e
    for on, i, sg in ((top, -1, 1), (bottom, 0, -1)):
        if on: q = pos[i, :-1]; M = len(q); cen = q.mean(0, keepdims=True); t = np.stack([np.zeros(M, int), 1 + np.arange(M), 1 + (np.arange(M) + 1) % M], -1); p = b.add(mat, np.concatenate([cen, q]), np.repeat((f.y * sg)[None], M + 1, 0), np.zeros((M + 1, 2)), np.concatenate([c[i, :-1].mean(0, keepdims=True), c[i, :-1]]), t if sg > 0 else t[:, ::-1]); lay(p, np.concatenate([[X[i, :-1].mean()], X[i, :-1]]) + 3.3, np.concatenate([[Z[i, :-1].mean()], Z[i, :-1]]) + 0.7)


# ---- masonry of concrete blocks ------------------------------------------------------------------------------------------------------

def block_wall(b, f, W, y0, y1, holes=(), red_from=99.0, shade=None, ch=0.2, bl=0.4, deep=0.0075, tint=(1, 1, 1), uoff=0.0, tone=0.03):
    """Painted concrete blocks of 0.4 x 0.2 m in running bond: every block a little out of line, the joints tooled hollow under the paint. Holes on the 0.2 m grid. Courses from red_from upwards are painted red."""
    rng = b.rng; C = []
    for k in range(int(round((y1 - y0) / ch))):
        ya = y0 + k * ch; ym = ya + ch / 2; e = np.arange(-(bl / 2) * (k % 2), W + bl, bl)
        for a, c in zip(e[:-1], e[1:]): C += [(p, q, ya) for p, q in spans(max(a, 0.0), min(c, W), [(h[0], h[1]) for h in holes if h[2] < ym < h[3]]) if q - p > 0.03]
    C = np.array(C); N = len(C); p, q, ya = C.T; L = q - p; e = (0.0, 0.0045, 0.0100); X = np.stack([p + o for o in e] + [p + L * i / 4 for i in (1, 2, 3)] + [q - o for o in e[::-1]], -1); Y = np.stack([ya + o for o in e] + [ya + ch / 2] + [ya + ch - o for o in e[::-1]], -1); J, I = X.shape[1], Y.shape[1]
    dx = np.array([1, 0.45, 0, 0, 0, 0, 0, 0.45, 1.0]); dy = np.array([1, 0.45, 0, 0, 0, 0.45, 1.0]); Dp = np.maximum(dx[None, None, :], dy[None, :, None]) * np.ones((N, 1, 1)); XX = np.repeat(X[:, None], I, 1); YY = np.repeat(Y[:, :, None], J, 2)
    face = rng.normal(0, 0.0013, N)[:, None, None] + rng.normal(0, 0.004, N)[:, None, None] * (XX - (p + L / 2)[:, None, None]) + 0.0014 * noise(np.stack([XX / 0.07, YY / 0.07], -1), b.seed + 5); Z = (face - deep * Dp) * np.where((XX < 1e-6) | (XX > W - 1e-6), 0.0, 1.0)
    # The blocks do not quite meet, each being a little out of line: a sheet of mortar behind them keeps the daylight out of the joints.
    for k in range(int(round((y1 - y0) / ch))):
        for a, c in spans(0.0, W, [(h[0], h[1]) for h in holes if h[2] < y0 + (k + 0.5) * ch < h[3]]): QX, QY = np.meshgrid(np.linspace(a, c, max(2, int((c - a) / 2.0) + 2)), [y0 + k * ch, y0 + (k + 1) * ch]); grid(b, "PaintedBlock", f(QX, QY, np.full(QX.shape, -deep - 0.008)), np.stack([0.02 + np.mod(QX, 3.6) / 8, -QY / 4], -1), np.asarray(tint) * 0.45)
    t = quads(I - 1, J, False); T = (t[None] + (np.arange(N) * I * J)[:, None, None]).reshape(-1, 3); pos = f(XX, YY, Z); n = normals(pos.reshape(-1, 3), T); u0 = np.mod(p + uoff, 4.0); u0 = np.where(u0 + L > 3.99, 3.99 - L, np.maximum(u0, 0.01)); red = (ya + ch / 2 > red_from)
    U = (u0[:, None, None] + XX - p[:, None, None]) / 8 + 0.5 * red[:, None, None]; c = np.ones((N, I, J, 3)) * np.asarray(tint) * np.clip(rng.lognormal(0, tone, N), 0.85, 1.12)[:, None, None, None] * (1 - 0.16 * Dp[..., None])
    if shade is not None: c = c * shade(XX.ravel(), YY.ravel()).reshape(N, I, J, 3)
    return b.add("PaintedBlock", pos, n, np.stack([U, -(YY + uoff) / 4], -1), np.clip(c, 0, 1), T)


def reveal(b, f, h, depth=0.19, mat="PaintedBlock", tint=(0.92, 0.91, 0.88), sill=True, red=False):
    """The four inner faces of a hole (x0, x1, y0, y1)."""
    x0, x1, y0, y1 = h; o = 4.0 if red else 0.0; n = lambda a: max(2, int(a / 0.2) + 1); Y = np.linspace(y0, y1, n(y1 - y0)); X = np.linspace(x0, x1, n(x1 - x0)); D = np.linspace(0, -depth, 3)
    for x, zz in ((x0, D), (x1, D[::-1])): Q, R = np.meshgrid(zz, Y); grid(b, mat, f(x, R, Q), np.stack([(o + 0.3 - Q) / 8, -R / 4], -1), tint)
    for y, fl in ((y0, False), (y1, True)):
        if y == y0 and not sill: continue
        Q, R = np.meshgrid(X, D); grid(b, mat, f(Q, y, R), np.stack([(o + 0.05 + np.mod(Q - x0, 3.6)) / 8, (0.5 - R) / 4], -1), np.asarray(tint) * (0.9 if fl else 1), flip=fl)


def coping(b, f, W, y, prof=((0.010, -0.105), (0.036, -0.110), (0.036, 0.012), (-0.12, 0.034), (-0.262, 0.026), (-0.262, -0.09)), col=1, tint=(1, 1, 1), step=0.18, off=0.0):
    """A cap of folded sheet metal along the top of a wall, mitred at the corners; prof: (out, up)."""
    P = np.array(prof, float); d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); n = int(W / step); t = np.linspace(0, 1, n + 1); k = len(P)
    for i in range(k - 1):
        q = np.stack([P[i] + (P[i + 1] - P[i]) * s for s in (0, 0.5, 1)]); X = -q[:, :1] + (W + 2 * q[:, :1]) * t[None]; wob = 0.005 * fbm(np.stack([X / 0.7 + off, 0 * X + i], -1), b.seed + 21, 2); O = q[:, :1] + (wob if i != 2 else 0); Yv = y + q[:, 1:] + 0.004 * noise(X[..., None] / 1.3 + off, b.seed + 22) + (wob if i == 2 else 0) * 0.4; D = (d[i] + (d[i + 1] - d[i]) * np.array([0, 0.5, 1]))[:, None] * np.ones((1, n + 1))
        p = grid(b, "Enamel", f(X, Yv, O * np.ones_like(X)), np.zeros(X.shape + (2,)), np.asarray(tint)); on_enamel(p, (X + off).ravel(), 1.2 - D.ravel(), col, 0.9 + 0.3 * (off % 3))


# ---- small things ----------------------------------------------------------------------------------------------------------------

def bars(b, f, segs, w, t, z, wear=0.3, tint=(1, 1, 1), sheet=None, **k):
    """Painted timbers in the plane z of a wall: segs [(x0, y0, x1, y1), ...], w wide, t thick."""
    S = np.array(segs, float).reshape(-1, 4); return timbers(b, f(S[:, 0], S[:, 1], z), f(S[:, 2], S[:, 3], z), w, t, up=f.z, sheet=sheet or WHITE(), wear=wear, tint=tint, mat="BoardsWhite", **dict(dict(ns=5, wob=0.0012, bevel=0.003), **k))


def tyre(b, f, r=0.33, w=0.185, tint=(0.036, 0.035, 0.034), rim_tint=None, segs=40):
    """A tyre lying with its axle along the frame's y, its middle at the origin; grooved tread, optional steel wheel."""
    h = w / 2; g = 0.007; P = [(0.60 * r, -0.72 * h), (0.64 * r, -0.90 * h), (0.80 * r, -1.0 * h), (0.93 * r, -0.90 * h), (0.985 * r, -0.72 * h)]
    for y in (-0.44, 0.0, 0.44): P += [(r, (y - 0.10) * h), (r - g, (y - 0.075) * h), (r - g, (y + 0.075) * h), (r, (y + 0.10) * h)]
    P += [(0.985 * r, 0.72 * h), (0.93 * r, 0.90 * h), (0.80 * r, 1.0 * h), (0.64 * r, 0.90 * h), (0.60 * r, 0.72 * h)]; lathe(b, "Rubber", f, P, segs, tint=tint, dent=0.004, hard=30); lathe(b, "Rubber", f, [(0.60 * r, 0.72 * h), (0.86 * r, 0.62 * h), (0.93 * r, 0.0), (0.86 * r, -0.62 * h), (0.60 * r, -0.72 * h)], segs // 2, tint=np.asarray(tint) * 0.6)
    if rim_tint is not None: lathe(b, "Steel", f, [(0.61 * r, -0.70 * h), (0.61 * r, -0.62 * h), (0.52 * r, -0.50 * h), (0.52 * r, 0.10 * h), (0.40 * r, 0.30 * h), (0.16 * r, 0.10 * h), (0.0, 0.10 * h)], segs // 2, tint=rim_tint); lathe(b, "Steel", f, [(0.0, 0.16 * h), (0.16 * r, 0.16 * h), (0.40 * r, 0.36 * h), (0.52 * r, 0.40 * h), (0.61 * r, 0.62 * h), (0.61 * r, 0.72 * h)][::-1], segs // 2, tint=rim_tint)


def tyre_stack(b, p, n, r=0.33, w=0.185, lean=0.02, seed=0):
    rng = b.rng
    for i in range(n): s = rng.uniform(0.93, 1.05); a = rng.random() * 6; tl = rng.normal(0, 0.02, 2); tyre(b, Frame((p[0] + rng.normal(0, lean), p[1] + w * (0.5 + i) * 1.0, p[2] + rng.normal(0, lean)), norm(V(math.cos(a), tl[0], math.sin(a))), norm(V(tl[0], 1, tl[1]))), r * s, w * rng.uniform(0.9, 1.0), tint=np.array([0.040, 0.038, 0.036]) * rng.uniform(0.75, 1.5))


def cans(b, f, P, r=0.052, h=0.14, tints=((0.30, 0.03, 0.02), (0.45, 0.32, 0.05), (0.03, 0.06, 0.15), (0.40, 0.38, 0.33), (0.05, 0.13, 0.07))):
    """Tins at P (N, 3), each with a band of another colour."""
    rng = b.rng
    for p in np.atleast_2d(P): t = np.array(tints[rng.integers(len(tints))]); u = np.array(tints[rng.integers(len(tints))]); g = Frame(f(*p), f.x, f.y); lathe(b, "Flat", g, [(r, 0.0), (r, h * 0.3)], 12, tint=t); lathe(b, "Flat", g, [(r, h * 0.3), (r, h * 0.72)], 12, tint=u); lathe(b, "Flat", g, [(r, h * 0.72), (r, h), (r * 0.9, h), (r * 0.88, h - 0.004), (0, h - 0.004)], 12, tint=t)


def crates(b, f, P, S, tints, mat="Flat", yaw=0.05):
    """Boxes and cartons: P (N, 3) the middle of the foot, S (N, 3) sizes (x, y, z)."""
    P, S = np.atleast_2d(np.asarray(P, float)), np.atleast_2d(np.asarray(S, float)); N = len(P); a = b.rng.normal(0, yaw, N); ax = f.x[None] * np.cos(a)[:, None] + f.z[None] * np.sin(a)[:, None]; return solids(b, mat, f(P[:, 0], P[:, 1], P[:, 2]), f.y, np.cross(ax, f.y[None]), L=S[:, 1], W=S[:, 0], T=S[:, 2], bevel=0.002, strip=(b.rng.random(N) * 3, b.rng.random(N) * 3 + 0.2), tint=np.asarray(tints, float), cap_tint=(1, 1, 1))


def gooseneck(b, f, x, y, reach=0.75, r=0.19, tint=(0.10, 0.19, 0.14), rise=0.28):
    """A barn lamp: a bent pipe out of the wall and an enamelled shade over a bulb."""
    t = np.linspace(0, 1, 12); a = t * math.pi * 1.0; pz = 0.03 + reach * (1 - np.cos(a)) / 2; py = y + rise * np.sin(a) ** 0.8; P = f(x, py, pz); P[0] = f(x, y, 0.0); tube(b, "Steel", P, 0.013, 8, tint=(0.24, 0.24, 0.23)); lathe(b, "Steel", Frame(f(x, y, 0.0), f.x, f.z), [(0.055, 0), (0.055, 0.008), (0.02, 0.016), (0, 0.016)], 16, tint=(0.28, 0.27, 0.25))
    g = Frame(f(x, y - 0.20, 0.03 + reach), f.x, f.y); lathe(b, "Enamel", g, [(r, 0.0), (r * 0.98, 0.012), (r * 0.62, 0.085), (0.052, 0.120), (0.045, 0.205), (0.0, 0.212)], 32, uvm=4, tint=tint); lathe(b, "Enamel", g, [(0.0, 0.112), (0.05, 0.110), (r * 0.60, 0.078), (r * 0.965, 0.006), (r, 0.0)], 32, uvm=4, tint=(1, 1, 1)); lathe(b, "Flat", g, [(0.0, 0.015), (0.022, 0.022), (0.032, 0.045), (0.026, 0.072), (0.014, 0.10)], 14, tint=(0.75, 0.73, 0.66))


def meter(b, f, x, y=1.6, up=4.6):
    """The electric meter: pipe from the ground, box, glass dome, mast head."""
    c = (0.40, 0.41, 0.41); tube(b, "Steel", [f(x, 0.0, 0.07), f(x, y - 0.18, 0.07)], 0.022, 8, tint=c); box(b, "Steel", f, x, y, 0.09, 0.24, 0.38, 0.12, tint=(0.36, 0.38, 0.37), bevel=0.008); lathe(b, "Steel", Frame(f(x, y + 0.05, 0.15), f.x, f.z), [(0.085, 0), (0.085, 0.03), (0.078, 0.10), (0.05, 0.125), (0, 0.13)], 20, tint=(0.30, 0.33, 0.33)); tube(b, "Steel", [f(x, y + 0.18, 0.07), f(x, up, 0.07), f(x, up + 0.12, 0.12), f(x, up + 0.10, 0.20)], 0.022, 8, tint=c)


def tufts(b, P, h=0.2, n=12, dry=0.45, spread=0.04, mat="Flat"):
    """Grass and weeds that come up along a wall or in a joint: bunches of single blades at P (N, 3), h high."""
    P = np.atleast_2d(np.asarray(P, float)); N = len(P); rng = b.rng; k = np.repeat(np.arange(N), n); M = len(k); hh = np.broadcast_to(np.asarray(h, float), (N,)); a = rng.random(M) * 2 * math.pi; ln = np.abs(rng.normal(0.42, 0.26, M)); o = np.stack([np.cos(a), 0 * a, np.sin(a)], -1); d = norm(o * ln[:, None] + V(0, 1, 0)); nn = norm(o - d * (o * d).sum(1, keepdims=True)); L = hh[k] * rng.uniform(0.45, 1.15, M); q = np.clip(rng.random(N) * 0.6 + dry - 0.3, 0, 1)[k] + rng.normal(0, 0.15, M); q = np.clip(q, 0, 1)[:, None]
    col = ((1 - q) * np.array([0.075, 0.115, 0.030]) + q * np.array([0.30, 0.235, 0.115])) * rng.lognormal(0, 0.22, (M, 1)); r = spread * np.sqrt(rng.random(M)); s = rng.random(M) * 6.28
    return solids(b, mat, P[k] + np.stack([r * np.cos(s), 0 * r - 0.01, r * np.sin(s)], -1), d, nn, L=L, W=rng.uniform(0.0035, 0.0080, M) * np.clip(L / 0.2, 0.6, 1.6), T=0.0012, ns=3, narrow=0.10, curl_end=L * rng.uniform(0.02, 0.5, M), bevel=0.0002, tint=np.clip(col, 0.01, 1), caps=(False, False))


def along_wall(rng, w, d, n, gap=0.05, sides_="fblr", clump=2.2, seed=0):
    """n places at the foot of a w x d building, in clumps: (n, 3)."""
    out = []; per = dict(f=w, b=w, l=d, r=d); tot = sum(per[s] for s in sides_)
    while len(out) < n:
        s = rng.choice(list(sides_), p=[per[s] / tot for s in sides_]); t = rng.uniform(-0.5, 0.5) * per[s]; g = gap + rng.exponential(0.07); x, z = dict(f=(t, d / 2 + g), b=(t, -d / 2 - g), l=(-w / 2 - g, t), r=(w / 2 + g, t))[s]
        if noise(np.array([x / clump, z / clump]), seed + 3) + rng.normal(0, 0.25) > 0.0: out.append((x, 0.02, z))
    return np.array(out)


def slat_crate(b, f, w=0.50, h=0.30, d=0.36, slats=3, share=dict(silver=3, grey=2, brown=2), tint=(1, 1, 1)):
    """A wooden crate: solid ends between corner posts, slats with gaps along the sides, nailed bottom; open at the top. f: the middle of its foot."""
    k = dict(share=share, tint=tint, wob=0.0015, bevel=0.0015); y = (np.arange(slats) + 0.5) * h / slats; hh = h / slats - 0.016; o = 0 * y
    for sg in (1, -1): timbers(b, f(o - w / 2, y, o + sg * (d / 2 - 0.004)), f(o + w / 2, y, o + sg * (d / 2 - 0.004)), hh, 0.009, up=f.z * sg, ns=4, **k); timbers(b, f(o + sg * (w / 2 - 0.016), y, o - d / 2 + 0.01), f(o + sg * (w / 2 - 0.016), y, o + d / 2 - 0.01), h / slats - 0.003, 0.016, up=f.x * sg, ns=2, **k)
    for sx in (-1, 1): timbers(b, f(np.full(2, sx * (w / 2 - 0.034)), 0, np.array([-1, 1]) * (d / 2 - 0.022)), f(np.full(2, sx * (w / 2 - 0.034)), h - 0.012, np.array([-1, 1]) * (d / 2 - 0.022)), 0.030, 0.028, up=f.x, ns=1, **k)
    z = (np.arange(3) - 1) * d / 3; timbers(b, f(0 * z - w / 2 + 0.01, 0.008, z), f(0 * z + w / 2 - 0.01, 0.008, z), d / 3 - 0.012, 0.009, up=f.y, ns=1, **k)
