"""The steel package's tool box: rolled sections, plates, bolts, ropes and concrete as triangles with UVs in metres, their
weathering as vertex colours, and the glTF binary they go out in. numpy only; the occlusion comes from a Blender run on the
processor (steel_bake.py). Axes as glTF: metres, y up. Used by steel_loop.py, steel_bridge.py, steel_overpass.py, steel_signs.py.

COLOR_0: RGB (linear) multiplies the base colour, as any glTF viewer does; A = 1 - rust, for the two-layer engine material
of the README (a viewer that ignores it still shows the rust's stain, which is in the RGB as well)."""
import json, math, os, struct, subprocess, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Steel"))
WORK = os.path.join(OUT, "_work")
BLENDER = os.environ.get("GLP_BLENDER", r"C:\_app\_tools\blender-4.5.15\blender.exe")
F = np.float32
UP = np.array([0.0, 1.0, 0.0])


def unit(v): v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def lerp(a, b, t): return a + (b - a) * t
def smooth(e0, e1, x): t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def srgb8(r, g, b): return tuple(((c / 255 + 0.055) / 1.055) ** 2.4 if c > 10 else c / 255 / 12.92 for c in (r, g, b))


# ---- noise ------------------------------------------------------------------------------------------------------------
_TAB = np.random.default_rng(1989).uniform(-1, 1, 1 << 16).astype(F)


def vnoise(p, seed=0):
    """Value noise in [-1, 1] at points (n, 3)."""
    p = np.asarray(p, float); i = np.floor(p).astype(np.int64); f = p - i; f = f * f * f * (f * (f * 6 - 15) + 10); r = 0.0
    for c in range(8):
        d = np.array([c & 1, c >> 1 & 1, c >> 2 & 1]); j = i + d; h = (j[:, 0] * 73856093) ^ (j[:, 1] * 19349663) ^ (j[:, 2] * 83492791) ^ (seed * 2654435761)
        w = np.prod(np.where(d == 1, f, 1 - f), 1); r = r + w * _TAB[(h ^ (h >> 16)) & 0xFFFF]
    return r


def fbm(p, octaves=4, seed=0, gain=0.5):
    a, s, r = 1.0, 0.0, 0.0
    for o in range(octaves): r = r + a * vnoise(np.asarray(p) * 2 ** o + 17.3 * o, seed + o); s += a; a *= gain
    return r / s * 1.6


# ---- parts --------------------------------------------------------------------------------------------------------------
class Part:
    """Triangles with normals, UVs in metres and an edge weight (1 on an outer edge, where paint wears first)."""
    __slots__ = ("v", "n", "uv", "f", "e")

    def __init__(s, v, n, uv, f, e=None):
        s.v = np.asarray(v, float).reshape(-1, 3); s.n = np.asarray(n, float).reshape(-1, 3); s.uv = np.asarray(uv, float).reshape(-1, 2); s.f = np.asarray(f, np.int64).reshape(-1, 3)
        s.e = np.zeros(len(s.v)) if e is None else np.asarray(e, float).ravel()

    def moved(s, o=(0, 0, 0), x=(1, 0, 0), y=(0, 1, 0), z=(0, 0, 1), scale=1.0):
        m = np.array([x, y, z], float); return Part(s.v * scale @ m + np.asarray(o, float), s.n @ m, s.uv, s.f, s.e)

    def yaw(s, deg, o=(0, 0, 0)):
        a = math.radians(deg); return s.moved(o, (math.cos(a), 0, -math.sin(a)), (0, 1, 0), (math.sin(a), 0, math.cos(a)))

    def shift(s, du, dv=0.0): return Part(s.v, s.n, s.uv + np.array([du, dv]), s.f, s.e)


def join(parts):
    parts = [p for p in parts if p is not None and len(p.v)]; k = np.cumsum([0] + [len(p.v) for p in parts])
    return Part(np.concatenate([p.v for p in parts]), np.concatenate([p.n for p in parts]), np.concatenate([p.uv for p in parts]), np.concatenate([p.f + o for p, o in zip(parts, k)]), np.concatenate([p.e for p in parts]))


def ears(P):
    """Triangles of a simple polygon by ear clipping."""
    P = np.asarray(P, float); n = len(P); x, y = P[:, 0], P[:, 1]; area = 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y); idx = list(range(n)) if area > 0 else list(range(n))[::-1]; out = []
    cr = lambda a, b, c: (P[b][0] - P[a][0]) * (P[c][1] - P[a][1]) - (P[b][1] - P[a][1]) * (P[c][0] - P[a][0])
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1; best = None
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]; s = cr(a, b, c)
            if s <= 1e-14: continue
            if any(q not in (a, b, c) and cr(a, b, q) >= -1e-14 and cr(b, c, q) >= -1e-14 and cr(c, a, q) >= -1e-14 for q in idx): continue
            d = np.linalg.norm(P[a] - P[c]); q = s / (d * d + 1e-12)
            if best is None or q > best[0]: best = (q, k, (a, b, c))
        if best is None: idx.pop(0); continue
        out.append(best[2]); idx.pop(best[1])
    if len(idx) == 3: out.append(tuple(idx))
    return np.array(out, np.int64)


# ---- profiles: points, normals, running length, edge weight ---------------------------------------------------------------
def polygon(C, r=0.003, ri=None, sub=None, band=0.012, closed=True):
    """A section's outline from its corners: every corner eased by r (ri the inner ones), a narrow band beside each outer edge."""
    C = np.asarray(C, float); k = len(C); x, y = C[:, 0], C[:, 1]; sg = 1.0 if np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) > 0 else -1.0
    d = np.roll(C, -1, 0) - C; L = np.linalg.norm(d, axis=1); u = d / L[:, None]; pu = np.roll(u, 1, 0); convex = (pu[:, 0] * u[:, 1] - pu[:, 1] * u[:, 0]) * sg > 0
    R = np.where(convex, r, r if ri is None else ri); R = np.minimum(R, np.minimum(L, np.roll(L, 1)) * 0.45); P, N, S, E = [], [], [], []; run = 0.0
    for i in range(k if closed else k - 1):
        j = (i + 1) % k; a, b = R[i], L[i] - R[j]; t = [a, b]; ca, cb = convex[i], convex[j]
        if not closed and i == 0: t[0] = 0.0; ca = True
        if not closed and i == k - 2: t[1] = L[i]; cb = True
        a, b = t
        if band and b - a > 3 * band:
            if ca: t.append(a + band)
            if cb: t.append(b - band)
        if sub:
            q = sorted(t); lo, hi = q[1] if len(q) > 2 and ca else q[0], q[-2] if len(q) > 2 and cb else q[-1]; m = int((hi - lo) / sub)
            t += [lo + (hi - lo) * h / (m + 1) for h in range(1, m + 1)]
        t = sorted(t); nn = np.array([u[i, 1], -u[i, 0]]) * sg
        for h in t: P.append(C[i] + u[i] * h); N.append(nn); S.append(run + h); E.append(1.0 if (h == a and ca) or (h == b and cb) else 0.0)
        run += L[i]
    if closed: P.append(P[0]); N.append(N[0]); S.append(run + R[0]); E.append(E[0])
    return np.array(P), np.array(N), np.array(S), np.array(E)


def circle(r, seg=20):
    a = np.linspace(0, 2 * np.pi, seg + 1); c = np.stack([np.cos(a), np.sin(a)], 1); return c * r, c, a * r, np.zeros(seg + 1)


def isection(d, b, tw, tf, sub=None, root=0.012):
    """Wide-flange beam: depth d along y, flanges b along x."""
    h, w, t = d / 2, b / 2, tw / 2; C = [(-w, -h), (w, -h), (w, -h + tf), (t, -h + tf), (t, h - tf), (w, h - tf), (w, h), (-w, h), (-w, h - tf), (-t, h - tf), (-t, -h + tf), (-w, -h + tf)]
    return polygon(C, 0.0025, root, sub, band=min(0.012, b / 10))


def channel(d, b, tw, tf, sub=None): h = d / 2; return polygon([(0, -h), (b, -h), (b, -h + tf), (tw, -h + tf), (tw, h - tf), (b, h - tf), (b, h), (0, h)], 0.0025, 0.008, sub, band=min(0.012, b / 8))
def angle(a, t, sub=None, b=None): b = b or a; return polygon([(0, 0), (a, 0), (a, t), (t, t), (t, b), (0, b)], 0.002, 0.006, sub, band=min(0.01, a / 8))
def rhs(w, h, r=0.012, sub=None): return polygon([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], r, None, sub, band=0)
def flat(w, t, sub=None): return polygon([(-w / 2, -t / 2), (w / 2, -t / 2), (w / 2, t / 2), (-w / 2, t / 2)], min(0.002, t / 4), None, sub, band=min(0.01, w / 6))


# ---- sweeps ---------------------------------------------------------------------------------------------------------------
def path_frames(pts, up=UP, xdir=None):
    """Frames along a polyline: y as near to up as it can be (or x to xdir)."""
    p = np.asarray(pts, float); t = np.gradient(p, axis=0) if len(p) > 2 else np.repeat((p[1] - p[0])[None], len(p), 0); t = unit(t)
    if xdir is not None: x = np.broadcast_to(np.asarray(xdir, float), p.shape); x = unit(x - t * np.sum(x * t, 1, keepdims=True)); y = np.cross(t, x)
    else:
        u = np.broadcast_to(np.asarray(up, float), p.shape); bad = np.abs(np.sum(u * t, 1)) > 0.995
        if bad.any(): u = np.where(bad[:, None], np.array([1.0, 0, 0.0]), u)
        y = unit(u - t * np.sum(u * t, 1, keepdims=True)); x = np.cross(y, t)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]); return p, x, y, s


def sweep(profile, frames, caps=True, closed=True, scale=None, u0=0.0):
    P, N, S, E = profile; O, X, Y, U = frames; m, k = len(O), len(P); sc = np.ones(m) if scale is None else np.asarray(scale, float)
    v = O[:, None] + P[None, :, 0, None] * X[:, None] * sc[:, None, None] + P[None, :, 1, None] * Y[:, None] * sc[:, None, None]; n = N[None, :, 0, None] * X[:, None] + N[None, :, 1, None] * Y[:, None]
    uv = np.stack([np.broadcast_to((U + u0)[:, None], (m, k)), np.broadcast_to(S[None], (m, k))], -1); e = np.broadcast_to(E[None], (m, k)); i = np.arange(m - 1)[:, None] * k + np.arange(k - 1)[None]; i = i.ravel()
    f = np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)]); parts = [Part(v, n, uv, f, e)]
    if caps and closed:
        Q = P[:-1]; keep = [0]
        for j in range(1, len(Q)):
            if np.linalg.norm(Q[j] - Q[keep[-1]]) > 1e-6: keep.append(j)
        # Points in the middle of a straight side add nothing to a cap.
        q = Q[keep]; a = q - np.roll(q, 1, 0); b = np.roll(q, -1, 0) - q; bend = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-9 * 1; q = q[bend]
        if len(q) >= 3:
            tr = ears(q)
            for end in ((0, -1) if caps is True else (0,) if caps == "start" else (-1,)):
                o, x, y = O[end], X[end], Y[end]; t = np.cross(x, y) * (1 if end else -1); w = o + (q[:, :1] * x + q[:, 1:] * y) * sc[end]; parts.append(Part(w, np.broadcast_to(t, w.shape), q, tr, np.full(len(q), 0.6)))
    return join(parts)


def beam(profile, a, b, up=UP, step=0.5, caps=True, xdir=None, u0=0.0):
    a, b = np.asarray(a, float), np.asarray(b, float); m = max(1, int(math.ceil(np.linalg.norm(b - a) / step))); return sweep(profile, path_frames(a + (b - a) * np.linspace(0, 1, m + 1)[:, None], up, xdir), caps, u0=u0)


def tube(a, b, r, seg=16, step=0.25, caps=False, u0=0.0): return beam(circle(r, seg), a, b, step=step, caps=caps, u0=u0)
def pipe(pts, r, seg=16, caps=False, up=UP): return sweep(circle(r, seg), transport(pts), caps)


def transport(pts):
    """Frames that do not twist along a bent path."""
    p = np.asarray(pts, float); t = unit(np.gradient(p, axis=0)) if len(p) > 2 else np.repeat(unit(p[1] - p[0])[None], len(p), 0); ref = np.array([0, 1.0, 0]) if abs(t[0][1]) < 0.9 else np.array([1.0, 0, 0]); y = unit(ref - t[0] * ref.dot(t[0])); Y = [y]
    for i in range(1, len(p)): y = Y[-1] - t[i] * Y[-1].dot(t[i]); Y.append(unit(y))
    Y = np.array(Y); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]); return p, np.cross(Y, t), Y, s


def rope(a, b, r, sag=0.0, step=0.05, lobes=6, lay=None):
    """A wire rope: the strands' lobes wind round it; coarse where the step is long."""
    a, b = np.asarray(a, float), np.asarray(b, float); L = np.linalg.norm(b - a); m = max(2, int(L / step)); t = np.linspace(0, 1, m + 1)[:, None]; p = a + (b - a) * t - UP * (4 * sag * t * (1 - t)); O, X, Y, S = transport(p); lay = lay or r * 14
    if step > lay / 5: return sweep(circle(r, 8), (O, X, Y, S), False)
    seg = lobes * 4; q = np.linspace(0, 2 * np.pi, seg + 1); rr = r * (0.90 + 0.10 * np.abs(np.cos(q * lobes / 2)) ** 0.7); w = S / lay * 2 * np.pi; c, s = np.cos(w)[:, None], np.sin(w)[:, None]
    P = np.stack([np.cos(q) * rr, np.sin(q) * rr], 1); dr = np.gradient(rr, q); N = unit(np.stack([np.cos(q) * rr + np.sin(q) * dr, np.sin(q) * rr - np.cos(q) * dr], 1)); return sweep((P, N, q * r, np.zeros(seg + 1)), (O, X * c + Y * s, Y * c - X * s, S), False)


def rope_on(pts, r, lobes=6, lay=None):
    """A wire rope along given points (close together), its strands' lobes winding round it."""
    O, X, Y, S = transport(pts); lay = lay or r * 14; seg = lobes * 4; q = np.linspace(0, 2 * np.pi, seg + 1); rr = r * (0.90 + 0.10 * np.abs(np.cos(q * lobes / 2)) ** 0.7); w = S / lay * 2 * np.pi; c, s = np.cos(w)[:, None], np.sin(w)[:, None]; P = np.stack([np.cos(q) * rr, np.sin(q) * rr], 1); dr = np.gradient(rr, q); N = unit(np.stack([np.cos(q) * rr + np.sin(q) * dr, np.sin(q) * rr - np.cos(q) * dr], 1))
    return sweep((P, N, q * r, np.zeros(seg + 1)), (O, X * c + Y * s, Y * c - X * s, S), False)


# ---- plates, grids, instances -----------------------------------------------------------------------------------------------
def inset(P, d):
    """The polygon moved inwards by d (corners on their bisectors)."""
    P = np.asarray(P, float); x, y = P[:, 0], P[:, 1]; sg = 1.0 if np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) > 0 else -1.0; u = unit(np.roll(P, -1, 0) - P); n = np.stack([-u[:, 1], u[:, 0]], 1) * sg; m = n + np.roll(n, 1, 0)
    return P + m * (d / np.maximum(0.5 * np.sum(m * m, 1), 0.2))[:, None]


def plate(poly, t, o=(0, 0, 0), x=(1, 0, 0), y=(0, 1, 0), r=0.002, band=0.012, sub=None, backs=True):
    """A flat plate or block cut to a polygon, centred on its plane; t thick along x cross y, its edges eased by r."""
    x, y = unit(x), unit(y); z = np.cross(x, y); o = np.asarray(o, float); P = np.asarray(poly, float); t0 = t; ar = np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]); P = P if ar > 0 else P[::-1]
    if band >= 0.03:                    # thick blocks: points beside every corner, so that a corner can break off alone
        q = []
        for i in range(len(P)): a, b = P[i], P[(i + 1) % len(P)]; L = np.linalg.norm(b - a); q += [a] + ([a + (b - a) * 2.2 * band / L, b - (b - a) * 2.2 * band / L] if L > 7 * band else [])
        P = np.array(q)
    A = inset(P, r); B = inset(P, r + band) if band else A; k = len(P); parts = []; tr = ears(B); i = np.arange(k); j = (i + 1) % k; d = P[j] - P[i]; L = np.linalg.norm(d, axis=1); en = np.stack([d[:, 1], -d[:, 0]], 1) / L[:, None]; run = np.r_[0, np.cumsum(L)[:-1]]
    for s in (1, -1) if backs else (1,):
        q = np.concatenate([A, B]); v = o + q[:, :1] * x + q[:, 1:] * y + z * (s * t / 2); f = np.concatenate([np.stack([i, j, j + k], 1), np.stack([i, j + k, i + k], 1), tr + k] if band else [tr]); parts.append(Part(v, np.broadcast_to(z * s, v.shape), q, f, np.r_[np.ones(k), np.zeros(k)]))
        if r: v = np.stack([o + A[i] @ np.array([x, y]) + z * (s * t / 2), o + A[j] @ np.array([x, y]) + z * (s * t / 2), o + P[j] @ np.array([x, y]) + z * s * (t / 2 - r), o + P[i] @ np.array([x, y]) + z * s * (t / 2 - r)], 1); n = unit(en @ np.array([x, y]) + z * s); g = i * 4; parts.append(Part(v, np.repeat(n[:, None], 4, 1), np.stack([np.stack([run, run + L, run + L, run], 1), np.tile([0, 0, r, r], (k, 1))], -1), np.concatenate([np.stack([g, g + 1, g + 2], 1), np.stack([g, g + 2, g + 3], 1)]), np.ones(4 * k)))
    h = t / 2 - r; zs = np.array([-h, -h + 2.2 * band, h - 2.2 * band, h]) if band >= 0.03 and t > 7 * band else np.array([-h, h]); m = len(zs); e = np.zeros((k, m, 2)); e[:, 0] = e[:, -1] = 1
    if band >= 0.03: T = np.roll(L, 1); e[:, :, 0] = np.maximum(e[:, :, 0], (np.abs(np.sum(en * np.roll(en, 1, 0), 1)) < 0.98)[:, None]); e[:, :, 1] = np.maximum(e[:, :, 1], (np.abs(np.sum(en * np.roll(en, -1, 0), 1)) < 0.98)[:, None])
    else: e[:] = 1
    v = np.stack([(o + P[i] @ np.array([x, y]))[:, None] + zs[None, :, None] * z, (o + P[j] @ np.array([x, y]))[:, None] + zs[None, :, None] * z], 2); n = np.broadcast_to((en @ np.array([x, y]))[:, None, None], v.shape); uv = np.stack([np.broadcast_to(np.stack([run, run + L], 1)[:, None], (k, m, 2)), np.broadcast_to((zs + t / 2)[None, :, None], (k, m, 2))], -1); g = (i[:, None] * 2 * m + np.arange(m - 1)[None] * 2).ravel()
    parts.append(Part(v, n, uv, np.concatenate([np.stack([g, g + 1, g + 3], 1), np.stack([g, g + 3, g + 2], 1)]), e)); q = join(parts); return subdivide(q, sub) if sub else q


def rect(w, h, x=0.0, y=0.0): return [(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]


def subdivide(p, size):
    for _ in range(8):
        f = p.f; e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); L = np.linalg.norm(p.v[e[:, 0]] - p.v[e[:, 1]], axis=1)
        if L.max() <= size: break
        key = np.sort(e, 1); u, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel(); LU = np.linalg.norm(p.v[u[:, 0]] - p.v[u[:, 1]], axis=1); cut = LU > size; mid = np.full(len(u), -1); mid[cut] = len(p.v) + np.arange(cut.sum()); c = u[cut]
        q = Part(np.concatenate([p.v, (p.v[c[:, 0]] + p.v[c[:, 1]]) / 2]), np.concatenate([p.n, unit(p.n[c[:, 0]] + p.n[c[:, 1]])]), np.concatenate([p.uv, (p.uv[c[:, 0]] + p.uv[c[:, 1]]) / 2]), f, np.concatenate([p.e, np.minimum(p.e[c[:, 0]], p.e[c[:, 1]])]))
        m = mid[inv].reshape(3, -1).T; out = []; a, b, d = f[:, 0], f[:, 1], f[:, 2]; k = (m >= 0).sum(1)
        out.append(f[k == 0]); s = k == 3; out += [np.stack(t, 1)[s] for t in ((a, m[:, 0], m[:, 2]), (m[:, 0], b, m[:, 1]), (m[:, 2], m[:, 1], d), (m[:, 0], m[:, 1], m[:, 2]))]
        for r in range(3):          # one or two sides cut: turn the triangle until the pattern fits
            A, B, D = f[:, r], f[:, (r + 1) % 3], f[:, (r + 2) % 3]; mab, mbd, mda = m[:, r], m[:, (r + 1) % 3], m[:, (r + 2) % 3]
            s = (k == 1) & (mab >= 0); out += [np.stack((A, mab, D), 1)[s], np.stack((mab, B, D), 1)[s]]
            s = (k == 2) & (mda < 0); out += [np.stack((A, mab, D), 1)[s], np.stack((mab, B, mbd), 1)[s], np.stack((mab, mbd, D), 1)[s]]
        q.f = np.concatenate(out); p = q
    return p


def grid(o, x, y, w, h, nx, ny, normal=None, u0=0.0, v0=0.0):
    """A flat sheet w by h from o along x and y."""
    x, y = unit(x), unit(y); s, t = np.meshgrid(np.linspace(0, w, nx + 1), np.linspace(0, h, ny + 1)); v = np.asarray(o, float) + s[..., None] * x + t[..., None] * y; n = np.cross(x, y) if normal is None else np.asarray(normal, float); i = (np.arange(ny)[:, None] * (nx + 1) + np.arange(nx)[None]).ravel(); k = nx + 1
    return Part(v, np.broadcast_to(n, v.shape), np.stack([s + u0, t + v0], -1), np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)]))


def between(A, B, rows, n):
    """A sheet spanned between two lines of points (n, 3), seen from n; u along the first line, v across, in metres."""
    A, B = np.asarray(A, float), np.asarray(B, float); r = np.linspace(0, 1, rows + 1)[:, None, None]; V = A[None] + (B - A)[None] * r; k = len(A); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(A, axis=0), axis=1))]; d = np.linalg.norm(B - A, axis=1); i = (np.arange(rows)[:, None] * k + np.arange(k - 1)).ravel(); return Part(V, np.broadcast_to(unit(n), V.shape), np.stack(np.broadcast_arrays(u[None], d[None] * r[..., 0]), -1), np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)]))


def instances(p, O, Z, X=None, spin=None, scale=None, seed=0):
    """Copies of a part (its z along Z) at the points O."""
    O = np.asarray(O, float).reshape(-1, 3); m = len(O); Z = unit(np.broadcast_to(np.asarray(Z, float), O.shape)); ref = np.where(np.abs(Z[:, 1:2]) < 0.9, UP, np.array([1.0, 0, 0])) if X is None else np.broadcast_to(np.asarray(X, float), O.shape); X = unit(ref - Z * np.sum(ref * Z, 1, keepdims=True)); Y = np.cross(Z, X)
    if spin is not None: a = np.random.default_rng(seed).uniform(0, spin, m); c, s = np.cos(a)[:, None], np.sin(a)[:, None]; X, Y = X * c + Y * s, Y * c - X * s
    M = np.stack([X, Y, Z], 1); sc = np.ones(m) if scale is None else np.broadcast_to(scale, m); v = np.einsum("kj,mji->mki", p.v, M) * sc[:, None, None] + O[:, None]; n = np.einsum("kj,mji->mki", p.n, M); uv = np.broadcast_to(p.uv, (m,) + p.uv.shape) + np.random.default_rng(seed + 1).random((m, 1, 2)) * 2
    f = (p.f[None] + (np.arange(m) * len(p.v))[:, None, None]).reshape(-1, 3); return Part(v, n, uv, f, np.tile(p.e, m))


def lathe(prof, seg=16, smoothn=True):
    """Turned about z: prof (r, z) from the outside in; hard corners where a point is given twice."""
    P = np.asarray(prof, float); parts = []; runs = np.split(np.arange(len(P)), np.nonzero(np.all(np.isclose(P[1:], P[:-1]), 1))[0] + 1); a = np.linspace(0, 2 * np.pi, seg + 1); c, s = np.cos(a), np.sin(a)
    for r in runs:
        if len(r) < 2: continue
        q = P[r]; d = unit(np.gradient(q, axis=0)); nr, nz = d[:, 1], -d[:, 0]; sg = 1.0; v = np.stack([q[:, 0, None] * c, q[:, 0, None] * s, np.broadcast_to(q[:, 1, None], (len(q), seg + 1))], -1); n = np.stack([nr[:, None] * c * sg, nr[:, None] * s * sg, np.broadcast_to(nz[:, None] * sg, (len(q), seg + 1))], -1); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        i = (np.arange(len(q) - 1)[:, None] * (seg + 1) + np.arange(seg)[None]).ravel(); k = seg + 1; parts.append(Part(v, n, np.stack([np.broadcast_to(a * max(q[:, 0].max(), 0.01), v.shape[:2]), np.broadcast_to(L[:, None], v.shape[:2])], -1), np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)])))
    return join(parts)


def hexhead(d, washer=True, shank=0.0, head=0.64):
    """A hexagon bolt head (or a nut with the thread standing out by shank diameters) on its washer; z out of the plate, from 0."""
    parts = []; z = 0.0
    if washer: t = 0.17 * d; R = 1.1 * d; parts.append(lathe([(R, 0), (R, t), (R, t), (0.6 * d, t)], 10)); z = t
    r = 0.92 * d; h = head * d; a = np.arange(6) * np.pi / 3; c = np.stack([np.cos(a), np.sin(a)], 1) * r; ch = 0.10 * d
    for i in range(6):
        p, q = c[i], c[(i + 1) % 6]; m = unit(p + q); v = [(*p, z), (*q, z), (*q, z + h - ch), (*p, z + h - ch)]; parts.append(Part(v, [(*m, 0)] * 4, [(0, 0), (r, 0), (r, h), (0, h)], [(0, 1, 2), (0, 2, 3)], [0.3, 0.3, 1, 1])); pi, qi = p * 0.86, q * 0.86; w = unit([*(m * 0.7), 0.7]); parts.append(Part([(*p, z + h - ch), (*q, z + h - ch), (*qi, z + h), (*pi, z + h)], [w] * 4, [(0, 0), (r, 0), (r, ch), (0, ch)], [(0, 1, 2), (0, 2, 3)], [1, 1, 0.5, 0.5]))
    v = [(*(k * 0.86), z + h) for k in c]; parts.append(Part(v, [(0, 0, 1)] * 6, c, [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)], [0.4] * 6))
    if shank: s = d / 2; parts.append(lathe([(s, z + h), (s, z + h + shank * d), (s, z + h + shank * d), (0, z + h + shank * d)], 8))
    return join(parts)


def rivet(d): a = np.linspace(0, np.pi / 2, 4); return lathe([(0.85 * d * math.cos(t), 0.62 * d * math.sin(t)) for t in a], 7)


def weld(pts, n1, n2, r, seed=0):
    """A fillet bead along pts in the corner between two faces with normals n1 and n2."""
    p = np.asarray(pts, float); m = len(p); n1, n2 = np.broadcast_to(unit(n1), p.shape), np.broadcast_to(unit(n2), p.shape); g = np.random.default_rng(seed).normal(0, 0.12, m) + 1; a = p + n1 * (r * g)[:, None]; b = p + n2 * (r * g)[:, None]; c = p + (n1 + n2) * (0.62 * r * g)[:, None]; s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    v = np.stack([a, c, b], 1); n = np.stack([unit(n1 + 0.35 * n2), unit(n1 + n2), unit(n2 + 0.35 * n1)], 1); i = (np.arange(m - 1)[:, None] * 3 + np.arange(2)[None]).ravel(); return Part(v, n, np.stack([np.repeat(s[:, None], 3, 1), np.tile([0, r, 2 * r], (m, 1))], -1), np.concatenate([np.stack([i, i + 1, i + 4], 1), np.stack([i, i + 4, i + 3], 1)]))


def fix_winding(p):
    a, b, c = p.v[p.f[:, 0]], p.v[p.f[:, 1]], p.v[p.f[:, 2]]; g = np.cross(b - a, c - a); m = p.n[p.f].sum(1); flip = np.sum(g * m, 1) < 0; p.f[flip] = p.f[flip][:, [0, 2, 1]]; area = np.linalg.norm(g, axis=1); p.f = p.f[area > 1e-12]; return p


# ---- concrete ----------------------------------------------------------------------------------------------------------------
def chips(s, seed, share=0.10, size=0.05, period=0.55):
    """How deep the corner has broken off along an edge (metres), at running lengths s."""
    q = np.stack([s / period, np.full_like(s, seed * 3.7), np.zeros_like(s)], 1); a = vnoise(q, seed); b = vnoise(q * 5.3, seed + 1); c = vnoise(q * 17.0, seed + 2); return np.clip((a - (1 - 2 * share)) / max(2 * share, 1e-6), 0, 1) ** 0.6 * size * (1 + 0.45 * b + 0.25 * c) + 0.004 * np.clip(b, 0, 1)


def cast(p, seed, amp=0.004, chip=0.0, share=0.08, wave=1.3):
    """Concrete as it leaves the mould and ages: faces not quite true, corners broken off here and there (e tells how deep, 0..1).
    Moves welded points, so it opens no crack; the shading follows the new shape."""
    _, a, k = np.unique(np.round(p.v, 5), axis=0, return_index=True, return_inverse=True); k = k.ravel(); m = len(a); V = p.v[a]; N = np.zeros((m, 3)); np.add.at(N, k, p.n); N = unit(N); E = np.zeros(m); np.maximum.at(E, k, p.e); D = np.stack([fbm(V * wave + 31.0 * i, 4, seed + i) for i in range(3)], 1) * amp; mark = np.zeros(m)
    if chip: b = vnoise(V * 11.0, seed + 8); q = np.clip((vnoise(V * 2.3, seed + 7) - (1 - 2 * share)) / (2 * share), 0, 1) ** 0.6 * (1 + 0.5 * b + 0.3 * vnoise(V * 37.0, seed + 9)); mark = np.clip(q, 0, 1) * E; D -= N * ((q * chip + 0.003 * np.clip(b, 0, 1)) * E)[:, None]
    v = (V + D)[k]; _, g = np.unique(np.c_[k, np.round(p.n * 3)], axis=0, return_inverse=True); g = g.ravel(); fn = np.cross(v[p.f[:, 1]] - v[p.f[:, 0]], v[p.f[:, 2]] - v[p.f[:, 0]]); fn *= np.where(np.sum(fn * p.n[p.f].sum(1), 1) < 0, -1, 1)[:, None]; n = np.zeros((g.max() + 1, 3))
    for i in range(3): np.add.at(n, g[p.f[:, i]], fn)
    n = n[g]; bad = np.linalg.norm(n, axis=1) < 1e-12; n[bad] = p.n[bad]; return Part(v, unit(n), p.uv, p.f, mark[k])


# ---- the asset: parts with paint, weather and the file ----------------------------------------------------------------------------
MATERIALS = {
    # name: texture set, metres a tile in u and v, rust layer
    "W_Steel_Paint": dict(tex="Paint", tile=(2.0, 2.0), rust="T_Steel_Rust", rustScale=1.0),
    "W_Steel_Galv": dict(tex="Galv", tile=(1.0, 1.0), rust="T_Steel_Rust", rustScale=0.5),
    "W_Steel_Rust": dict(tex="Rust", tile=(2.0, 2.0)),
    "W_Steel_Concrete": dict(tex="Concrete", tile=(2.0, 2.0)),
    "W_Steel_ConcreteStain": dict(tex="ConcreteStain", tile=(8.0, 4.0)),
    "W_Steel_Wood": dict(tex="Wood", tile=(2.0, 2.0)),
    "W_Steel_SignFace": dict(tex="SignFace", tile=(1.0, 1.0)),
    "W_Steel_GuideFace": dict(tex="GuideFace", tile=(1.0, 1.0)),
    "W_Steel_WayFace": dict(tex="WayFace", tile=(1.0, 1.0)),
    # No textures: coloured glass, and the one lens that is lit.
    "W_Steel_Lens": dict(tex=None, tile=(1.0, 1.0), rough=0.12),
    "W_Steel_LampGreen": dict(tex=None, tile=(1.0, 1.0), rough=0.2, emissive=(0.0, 1.0, 0.16), strength=2.2),
    # Wire rope and the braces of round bar: slots of their own, for the level draws both as lines where they are thinner than a pixel (built.py, ropes).
    "W_Steel_Rope": dict(tex="Galv", tile=(1.0, 1.0), rust="T_Steel_Rust", rustScale=0.5),
    "W_Steel_Rod": dict(tex="Paint", tile=(2.0, 2.0), rust="T_Steel_Rust", rustScale=1.0),
}
METAL = ("W_Steel_Paint", "W_Steel_Galv")


class Asset:
    def __init__(s, name, seed=1): s.name = name; s.parts = []; s.rng = np.random.default_rng(seed); s.sources = []; s.group = ""; s.seed = seed; s.member = 0

    def add(s, part, mat="W_Steel_Paint", tint=(1, 1, 1), wear=0.0, vary=0.05, dirt=1.0, keep=False, flat=False):
        """tint: linear RGB over the texture; wear: rust everywhere on it (0..1); keep: no weathering at all (sign faces); flat: no per-member tone."""
        if part is None or not len(part.v): return part
        s.member += 1; g = 1 + (0 if flat else s.rng.normal(0, vary)); n = len(part.v)
        s.parts.append((part, mat, np.broadcast_to(np.asarray(tint, float) * g, (n, 3)), np.broadcast_to(np.asarray(wear, float), n), np.full(n, dirt), np.full(n, keep), np.full(n, s.member), s.group)); return part

    def rust(s, pos, strength=0.7, width=0.03, length=0.6):
        """Points rust bleeds down from."""
        p = np.asarray(pos, float).reshape(-1, 3); k = len(p); r = s.rng
        s.sources.append(np.column_stack([p, np.broadcast_to(strength, k) * r.uniform(0.15, 1.15, k), np.broadcast_to(width, k) * r.uniform(0.6, 1.5, k), np.broadcast_to(length, k) * r.lognormal(0, 0.5, k)]))

    def bolts(s, O, Z, d=0.024, mat="W_Steel_Paint", tint=(1, 1, 1), nut=False, bleed=0.55, wear=0.25, length=0.5, washer=True):
        O = np.asarray(O, float).reshape(-1, 3)
        if not len(O): return
        k = ("h", d, nut, washer)
        if k not in _BOLT: _BOLT[k] = hexhead(d, washer, 0.55 if nut else 0.0, 0.85 if nut else 0.64)
        s.add(instances(_BOLT[k], O, Z, spin=np.pi / 3, seed=int(s.rng.integers(1 << 30))), mat, tint, wear)
        if bleed: s.rust(O, bleed, d * 1.3, length)

    def rivets(s, O, Z, d=0.022, tint=(1, 1, 1), bleed=0.25, wear=0.10, length=0.35):
        O = np.asarray(O, float).reshape(-1, 3)
        if ("r", d) not in _BOLT: _BOLT[("r", d)] = rivet(d)
        s.add(instances(_BOLT[("r", d)], O, Z, spin=6.28, seed=int(s.rng.integers(1 << 30))), "W_Steel_Paint", tint, wear)
        if bleed: s.rust(O, bleed, d * 1.2, length)

    def finish(s, path=None, ao=(0.25, 3.0), samples=48, sun=(-0.431, 0.682, -0.591), grime=1.0, ground=None, colour=None, report=True, level=0.0, only=()):
        """Bakes the occlusion, weathers every vertex and writes the file. ground: occluders only, as (vertices, triangles);
        level: the soil's height at points (x, z), a number or a function, for what the rain splashes up. only: the groups whose files are written (none named: all)."""
        full = join([p[0] for p in s.parts]); mats = [p[1] for p in s.parts]; sizes = [len(p[0].v) for p in s.parts]; tint = np.concatenate([p[2] for p in s.parts]); wear = np.concatenate([p[3] for p in s.parts]); dirt = np.concatenate([p[4] for p in s.parts]); keep = np.concatenate([p[5] for p in s.parts]); member = np.concatenate([p[6] for p in s.parts])
        t0 = time.time(); fix_winding(full); matv = np.repeat([list(MATERIALS).index(m) for m in mats], sizes); near, far = occlusion(s.name, full, ground, ao, samples); t1 = time.time()
        C = weather(full, tint, wear, dirt, matv, member, near, far, np.concatenate(s.sources) if s.sources else np.zeros((0, 6)), np.asarray(sun, float), s.seed, grime, full.v[:, 1] - (np.nan_to_num(level(full.v[:, 0], full.v[:, 2]), nan=-9.0) if callable(level) else level))
        if keep.any(): C[keep, :3] = tint[keep] * lerp(0.8, 1.0, near[keep])[:, None]; C[keep, 3] = 1 - wear[keep]
        if colour is not None: C = colour(full, C, matv, near, far)
        if t1 - t0 > 20: print(f"occlusion {t1 - t0:.0f} s, weather {time.time() - t1:.0f} s", flush=True)
        groups = list(dict.fromkeys(p[7] for p in s.parts))
        if len(groups) > 1:                    # one file a group, all with the same origin, their occlusion baked together
            gv = np.repeat([groups.index(p[7]) for p in s.parts], sizes)[full.f[:, 0]]
            for i, g in [(i, g) for i, g in enumerate(groups) if g in (only or groups)]: q = Part.__new__(Part); q.v, q.n, q.uv, q.e, q.f = full.v, full.n, full.uv, full.e, full.f[gv == i]; path = os.path.join(OUT, f"{s.name}_{g}.glb"); write_glb(path, f"{s.name}_{g}", q, C, matv); u = np.unique(q.f); print(f"{os.path.basename(path)}: {len(q.f)} triangles, {len(u)} vertices, {os.path.getsize(path) / 1e6:.1f} MB, box {np.round(full.v[u].min(0), 2)} {np.round(full.v[u].max(0), 2)}", flush=True)
            return full, C
        path = path or os.path.join(OUT, s.name + ".glb"); write_glb(path, s.name, full, C, matv)
        if report: print(f"{os.path.basename(path)}: {len(full.f)} triangles, {len(full.v)} vertices, {len(set(mats))} materials, {os.path.getsize(path) / 1e6:.1f} MB, box {np.round(full.v.min(0), 2)} {np.round(full.v.max(0), 2)}", flush=True)
        return full, C


_BOLT = {}


def wall(asset, top, foot, out, seed, joint=2.4, dx=0.10, dy=0.11, tint=(0.96, 0.95, 0.92), chip=0.045, ties=True, cracks=2, shade=1.1, first=None, u0=None, lip=True, amp=0.004):
    """A poured wall hanging from a line: top (n, 3) its upper edge, foot the height of its lower edge (a number or one a point), out its
    outward direction. Pours meet in V-grooves, the ties' holes are where the form's were, cracks start at the top. Returns S(x, y), the
    point x metres along and y metres down, and its outward direction."""
    top = np.asarray(top, float); rg = np.random.default_rng(seed); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(top, axis=0), axis=1))]; J = np.arange((first if first is not None else rg.uniform(0.5, 1.0) * joint), L[-1] - 0.35, joint) if joint else np.zeros(0); xs = np.linspace(0, L[-1], max(2, int(L[-1] / dx) + 1)); xs = xs[np.abs(xs[:, None] - J[None]).min(1) > 0.045] if len(J) else xs; xs = np.unique(np.r_[0, L[-1], xs, J - 0.016, J, J + 0.016])
    I = lambda a: np.stack([np.interp(xs, L, a[:, i]) for i in range(a.shape[1])], 1); T = I(top); O = unit(np.broadcast_to(np.asarray(out, float), top.shape)); O = unit(I(O)); f = np.interp(xs, L, np.broadcast_to(np.asarray(foot, float), len(top))); H = T[:, 1] - f; m = max(2, int(H.max() / dy) + 1); r = np.r_[0, 0.012 / H.max(), 0.05 / H.max(), np.linspace(0, 1, m + 1)[1:]]; Y = H[None] * r[:, None]; k = len(xs)
    bump = lambda P: amp * fbm(P * 1.3, 4, seed); V = T[None] - UP * Y[..., None]; gro = np.where(np.abs(xs[:, None] - J[None]).min(1) < 1e-6, 0.013, 0.0) if len(J) else np.zeros(k); D = bump(V.reshape(-1, 3)).reshape(V.shape[:2]) - gro[None]; e = np.zeros(V.shape[:2])
    if lip: edge = np.exp(-(Y / 0.035)); b = chips(xs + seed * 2.3, seed, 0.10, chip); D[0] -= 0.008; D -= edge * b[None]; V = V - UP * (edge * b[None] * 0.7)[..., None]; e = np.clip(edge * b[None] / max(chip, 1e-6) * 1.5, 0, 1)
    V = V + O[None] * D[..., None]; dVx = np.gradient(V, axis=1); dVy = np.gradient(V, axis=0); n = unit(np.cross(dVx, dVy)); n *= np.sign(np.sum(n * O[None], -1, keepdims=True)); i = (np.arange(len(r) - 1)[:, None] * k + np.arange(k - 1)).ravel(); u0 = rg.uniform(0, 8) if u0 is None else u0; pour = np.searchsorted(J, xs + 1e-6); uv = np.stack(np.broadcast_arrays(u0 + xs[None], Y), -1)
    tone = 1 + rg.normal(0, 0.035, len(J) + 1)[pour]; asset.add(Part(V, n, uv, np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)]), e), "W_Steel_ConcreteStain", np.broadcast_to(np.asarray(tint, float) * tone[:, None], (len(r), k, 3)).reshape(-1, 3), dirt=shade, flat=True)

    def S(x, y, off=0.0): x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float)); P = np.stack([np.interp(x, L, top[:, c]) for c in range(3)], 1) - UP * y[:, None]; q = unit(np.stack([np.interp(x, xs, O[:, c]) for c in range(3)], 1)); return P + q * (bump(P) + off)[:, None], q
    if ties and H.max() > 0.7:
        X, Yt = np.meshgrid(np.arange(0.32, L[-1] - 0.1, 0.61), np.arange(0.34, H.max() - 0.15, 0.61)); X, Yt = X.ravel(), Yt.ravel(); ok = Yt < np.interp(X, xs, H) - 0.12; X, Yt = X[ok] + rg.normal(0, 0.008, ok.sum()), Yt[ok] + rg.normal(0, 0.006, ok.sum())
        if len(X): P, q = S(X, Yt, 0.0012); asset.add(instances(lathe([(0.017, 0.0), (0.011, -0.0004), (0.0, -0.0008)], 9), P, q), "W_Steel_Concrete", (0.16, 0.15, 0.14), 0, 0.2, 0.3); sel = rg.random(len(P)) < 0.35; asset.rust(P[sel], 0.45, 0.018, 0.40) if sel.any() else None
    for c in range(cracks):
        x = rg.uniform(0.3, L[-1] - 0.3); h = np.interp(x, xs, H); crack(asset, S, x, 0.0, rg.uniform(-0.25, 0.25), min(h - 0.05, rg.uniform(0.5, 2.2)), int(rg.integers(1 << 30)))
    return S


def crack(asset, S, x, y, heading, length, seed, width=0.0035, depth=0):
    """A crack over a surface S(x, y): a dark thread that wanders, thins and forks. heading: radians from straight down."""
    rg = np.random.default_rng(seed); n = max(4, int(length / 0.022)); a = heading + np.cumsum(rg.normal(0, 0.20, n)) * 0.55 + rg.normal(0, 0.32, n); a = np.clip(a, heading - 0.9, heading + 0.9); st = length / n; X = np.r_[x, x + np.cumsum(np.sin(a) * st)]; Y = np.r_[y, y + np.cumsum(np.cos(a) * st)]; w = width * (0.35 + 0.65 * np.clip(1 - np.linspace(0, 1, n + 1), 0, 1) ** 0.6) * rg.uniform(0.5, 1.4, n + 1); P, q = S(X, Y, 0.0013); t = unit(np.gradient(P, axis=0)); s = np.cross(q, t); V = np.stack([P - s * w[:, None] / 2, P + s * w[:, None] / 2], 1); i = np.arange(n) * 2; asset.add(Part(V, np.repeat(q[:, None], 2, 1), np.stack([np.tile([0, 0.01], (n + 1, 1)), np.repeat(np.linspace(0, length, n + 1)[:, None], 2, 1)], -1), np.concatenate([np.stack([i, i + 1, i + 3], 1), np.stack([i, i + 3, i + 2], 1)])), "W_Steel_Concrete", (0.085, 0.080, 0.072), 0, 0.2, 0.2)
    if depth < 2:
        for j in rg.choice(n, min(n, int(1 + length / 0.7)), False): crack(asset, S, X[j], Y[j], a[j] + rg.choice((-1, 1)) * rg.uniform(0.5, 1.0), length * rg.uniform(0.12, 0.35), int(rg.integers(1 << 30)), width * 0.6, depth + 1)


def crust(asset, S, x, y, length, seed, width=0.05, tint=(1.0, 0.99, 0.96)):
    """Lime that seeped out and ran down: a pale ragged tongue on the surface S, thickest where it comes out."""
    rg = np.random.default_rng(seed); n = max(6, int(length / 0.012)); Y = y + np.linspace(0, length, n + 1); t = np.linspace(0, 1, n + 1); w = width * (1 - t) ** 0.7 * (0.75 + 0.5 * vnoise(np.c_[t * 9, np.full((n + 1, 2), seed % 97)], 3)); m = 5; rows = []
    for k in np.linspace(-1, 1, m): rows.append((x + k * w * (0.8 + 0.5 * vnoise(np.c_[Y * 38, np.full(n + 1, k * 9 + seed % 89), np.zeros(n + 1)], 5)) + 0.35 * width * vnoise(np.c_[t * 4, np.full((n + 1, 2), seed % 83)], 8), 0.0009 + 0.0035 * (1 - k * k) * (1 - t) ** 0.5))
    V = np.stack([S(a, Y, 0.0)[0] + S(a, Y)[1] * np.asarray(h)[:, None] for a, h in rows], 1); q = S(np.full(n + 1, x), Y)[1]; i = (np.arange(n)[:, None] * m + np.arange(m - 1)).ravel(); p = Part(V, np.repeat(q[:, None], m, 1), np.stack([np.tile(np.linspace(0, width, m), (n + 1, 1)), np.repeat(Y[:, None], m, 1)], -1), np.concatenate([np.stack([i, i + 1, i + m + 1], 1), np.stack([i, i + m + 1, i + m], 1)])); asset.add(p, "W_Steel_Concrete", tint, 0, 0.1, 0.1)


def laced(asset, p0, p1, w0, w1, x, seed=0, a=0.076, t=0.009, tint=(1, 1, 1), pitch=0.42, ends=0.36, faces=(0, 1, 2, 3), wear=0.0):
    """A riveted column of four angles held together by lacing bars: width w0 at p0, w1 at p1; x: across it."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float); d = unit(p1 - p0); L = np.linalg.norm(p1 - p0); x = unit(np.asarray(x, float) - d * np.dot(x, d)); y = np.cross(d, x); half = lambda s: lerp(w0, w1, s / L) / 2; at = lambda s, i, j: p0 + d * s + (x * i + y * j) * half(s); rv, rn = [], []
    for i in (-1, 1):
        for j in (-1, 1): q0, q1 = at(0, i, j), at(L, i, j); fr = path_frames(q0 + (q1 - q0) * np.linspace(0, 1, max(2, int(L / 0.25)) + 1)[:, None], xdir=-x * i); pr = angle(a, t, 0.03); pr = pr if fr[2][0].dot(-y * j) > 0 else (pr[0] * (1, -1), pr[1] * (1, -1), pr[2], pr[3]); asset.add(sweep(pr, fr), "W_Steel_Paint", tint, wear)
    F_ = [(x, y), (y, -x), (-x, -y), (-y, x)]; m = max(1, int(round((L - 2 * ends) / pitch))); S_ = np.linspace(ends, L - ends, m + 1)
    for f in faces:
        n, u = F_[f]; c = lambda s, k: p0 + d * s + n * (half(s) + 0.005) + u * k * (half(s) - a * 0.52)
        for s0, s1 in ((0.02, ends), (L - ends, L - 0.02)): h = (half(s0) + half(s1)) / 2; asset.add(plate(rect(2 * h - 0.012, s1 - s0), 0.010, p0 + d * (s0 + s1) / 2 + n * (h + 0.005), np.cross(d, n), d, 0.0015, 0.01, 0.12), "W_Steel_Paint", tint, wear + 0.03); k = np.linspace(s0 + 0.04, s1 - 0.04, 4); rv += [c(s, q) + n * 0.005 for s in k for q in (-1, 1)]; rn += [n] * (2 * len(k))
        for k in range(m): q = 1 if (k + f) % 2 else -1; b0, b1 = c(S_[k] + 0.03, q), c(S_[k + 1] - 0.03, -q); e = unit(b1 - b0); asset.add(beam(flat(0.050, 0.009), b0 - e * 0.035, b1 + e * 0.035, step=0.18, xdir=np.cross(n, e)), "W_Steel_Paint", tint, wear); rv += [b0 + n * 0.0045, b1 + n * 0.0045]; rn += [n, n]
    asset.rivets(np.array(rv), np.array(rn), 0.019, tint, bleed=0.30, length=0.45); return at


def occlusion(name, p, ground, dist, samples):
    os.makedirs(WORK, exist_ok=True); a, b = os.path.join(WORK, name + "_in.npz"), os.path.join(WORK, name + "_ao.npz")
    if os.path.exists(b): os.remove(b)
    kw = dict(v=p.v.astype(F), n=p.n.astype(F), f=p.f.astype(np.int32), dist=np.array(dist, F), samples=samples)
    if ground is not None: kw.update(gv=np.asarray(ground[0], F), gf=np.asarray(ground[1], np.int32))
    np.savez(a, **kw); r = subprocess.run([BLENDER, "--background", "--factory-startup", "--python", os.path.join(HERE, "steel_bake.py"), "--", a, b], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not os.path.exists(b): raise RuntimeError("no occlusion: " + (r.stdout + r.stderr)[-1500:])
    with np.load(b) as z: near, far = z["near"].astype(float), z["far"].astype(float)
    os.remove(a); os.remove(b); return near, far


def streaks(V, src, seed):
    """How strongly rust from the sources has run down over each point: a filament under each, fading along its length."""
    from scipy.spatial import cKDTree
    core = np.zeros(len(V)); halo = np.zeros(len(V))
    if not len(src): return core, halo
    # Classes of length, so that one tree with squeezed heights serves each.
    for lo, hi in ((0, 0.25), (0.25, 0.6), (0.6, 1.4), (1.4, 9)):
        q = src[(src[:, 5] >= lo) & (src[:, 5] < hi)]
        if not len(q): continue
        L, w = q[:, 5].max(), max(q[:, 4].max() * 2.6, 0.02); sc = np.array([1 / w, 2 / L, 1 / w]); tree = cKDTree((q[:, :3] - np.array([0, L / 2, 0])) * sc)
        wob = np.stack([vnoise(V * np.array([3, 5, 3.0]), seed + 5), np.zeros(len(V)), vnoise(V * np.array([3, 5, 3.0]) + 40, seed + 6)], 1) * w * 0.16; d, i = tree.query((V + wob) * sc, k=5, distance_upper_bound=1.42, workers=-1)
        for j in range(5):
            ok = np.isfinite(d[:, j]) & (i[:, j] < len(q)); s = q[i[ok, j]]; dv = s[:, 1] - V[ok, 1]; h = np.hypot(V[ok, 0] + wob[ok, 0] - s[:, 0], V[ok, 2] + wob[ok, 2] - s[:, 2]) / s[:, 4]; t = dv / s[:, 5]; on = np.clip((dv + s[:, 4] * 0.9) / (s[:, 4] * 0.9), 0, 1)
            a = s[:, 3] * on * np.clip(1 - t, 0, 1) ** 1.2; core[ok] = np.maximum(core[ok], a * np.exp(-(h / (0.75 * (1 - 0.35 * np.clip(t, 0, 1)))) ** 2) * np.exp(-2.2 * np.clip(t, 0, 1))); halo[ok] = 1 - (1 - halo[ok]) * (1 - 0.85 * a * np.exp(-(h / 1.35) ** 2))
    return core, halo


def weather(p, tint, wear, dirt, matv, member, near, far, src, sun, seed, grime, high):
    V, N = p.v, p.n; sun = unit(sun); names = list(MATERIALS); n1 = fbm(V * 1.7, 4, seed); n2 = fbm(V * 9.0, 3, seed + 9); n3 = fbm(V * 0.35, 3, seed + 19); fine = vnoise(V * 45.0, seed + 29)
    up = N[:, 1]; open_ = np.clip(far, 0, 1); lit = np.clip(N @ sun, 0, 1) * open_; core, halo = streaks(V, src, seed); C = np.empty((len(V), 4)); crev = np.clip(1 - near, 0, 1)
    rgb = tint.copy(); isp = np.isin(matv, [names.index("W_Steel_Paint"), names.index("W_Steel_Rod")]); isg = np.isin(matv, [names.index("W_Steel_Galv"), names.index("W_Steel_Rope")]); isc = np.isin(matv, [names.index("W_Steel_Concrete"), names.index("W_Steel_ConcreteStain")]); isw = matv == names.index("W_Steel_Wood")
    # Paint: chalked and bleached where sun and rain reach it, keeping its colour under cover.
    chalk = np.clip(0.55 * open_ * np.clip(0.35 + 0.65 * up, 0, 1) + 0.45 * lit + 0.18 * n1, 0, 1); grey = (rgb @ np.array([0.2126, 0.7152, 0.0722]))[:, None]; pale = rgb * 0.62 + (grey * 0.55 + 0.40 * 0.62) * 0.38
    rgb = np.where(isp[:, None], lerp(rgb * (0.90 + 0.05 * n3[:, None]), lerp(rgb, pale, 0.55) * 1.03, chalk[:, None]), rgb); rgb = np.where((isg | isc | isw)[:, None], rgb * (1 + 0.05 * n3 + 0.05 * n1)[:, None], rgb)
    rgb = np.where(isc[:, None], rgb * (1 - 0.22 * np.clip(p.e, 0, 1) * (1 + 0.8 * n2))[:, None], rgb)
    # Dust on what faces up, soot and dirt in the corners and on the undersides' edges, a splash of earth near the ground.
    soil = np.array([0.60, 0.50, 0.38]); d = np.clip(crev * 1.5 + 0.30 * n2 * (crev > 0.05), 0, 1) ** 1.25 * dirt * grime; dust = smooth(0.55, 0.95, up) * (0.20 + 0.14 * n1) * open_ * dirt * grime; under = smooth(0.2, 0.9, -up) * 0.16 * dirt * grime
    # What the rain leaves on upright faces: narrow dark runs, long and faint.
    wall = smooth(0.45, 0.05, np.abs(up)) * dirt * grime; run = vnoise(V * np.array([24.0, 0.50, 24.0]), seed + 41) + 0.55 * vnoise(V * np.array([57.0, 1.1, 57.0]), seed + 42) + 0.35 * n1; rgb = rgb * (1 - (0.24 * smooth(0.10, 1.05, run) * wall * np.where(isw, 0.6, 1.0))[:, None] * (1 - soil * 0.5))
    splash = np.clip(np.exp(-np.clip(high, 0, None) / 0.13) * (0.70 + 0.45 * n2 + 0.25 * n1), 0, 1) * dirt * grime; rgb = lerp(rgb, soil * np.array([0.40, 0.37, 0.33]), (0.62 * np.clip(splash, 0, 1))[:, None])
    rgb = rgb * (1 - 0.62 * d[:, None] * (1 - soil * 0.45)) * (1 - under[:, None] * (1 - soil)); rgb = lerp(rgb, soil * 0.55, np.clip(dust, 0, 0.5)[:, None] * (isp | isg)[:, None])
    # Rust: the sources' runs, worn edges, crevices that stay wet, and places where the coat has simply given up.
    metal = isp | isg; k = np.where(isg, 0.45, 1.0); patch = smooth(0.55, 1.05, n1 + 0.5 * n2 + 0.25 * n3); r = wear + core + p.e * np.clip(0.16 + 0.30 * n2 + 0.22 * n1, 0, 0.7) * k + patch * 0.34 * k + smooth(0.35, 0.9, crev) * np.clip(0.22 + 0.3 * n2, 0, 1) * k; r = np.where(metal, np.clip(r * (0.92 + 0.16 * fine), 0, 1), 0)
    stain = np.clip(halo * 0.95 + 0.55 * smooth(0.12, 0.75, r) + 0.10 * patch * k, 0, 0.92) * np.where(metal, 1.0, 0.75); hot = np.array([0.36, 0.155, 0.055]); old = np.array([0.17, 0.075, 0.035]); rc = lerp(hot, old, smooth(-0.6, 0.8, n2 + 0.4 * n1)[:, None])
    rgb = rgb * (1 - stain[:, None]) + stain[:, None] * rc * np.where(isg, 2.6, np.where(isc, 1.6, 1.0))[:, None]; rgb = rgb * lerp(0.72, 1.0, near)[:, None]; C[:, :3] = np.clip(rgb, 0.004, 1); C[:, 3] = 1 - r; return C


def write_glb(path, name, p, C, matv):
    names = list(MATERIALS); fm = matv[p.f[:, 0]]; used = [m for m in range(len(names)) if (fm == m).any()]; blob = bytearray(); views, accs, prims, mats, images, textures = [], [], [], [], [], []

    def put(a, target, ctype, kind, norm=False, mm=False):
        while len(blob) % 4: blob.append(0)
        raw = a.tobytes(); views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target}); blob.extend(raw); q = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(a), "type": kind}
        if norm: q["normalized"] = True
        if mm: q["min"] = [float(x) for x in a.min(0)]; q["max"] = [float(x) for x in a.max(0)]
        accs.append(q); return len(accs) - 1

    def tex(file):
        uri = "textures/" + file
        if uri not in [i["uri"] for i in images]: images.append({"uri": uri, "name": file[:-4]}); textures.append({"source": len(images) - 1, "sampler": 0})
        return {"index": [i["uri"] for i in images].index(uri)}
    for m in used:
        d = MATERIALS[names[m]]; f = p.f[fm == m]; u, inv = np.unique(f, return_inverse=True); f = inv.reshape(-1, 3).astype(np.uint32); uv = p.uv[u] / np.array(d["tile"])
        a = {"POSITION": put(p.v[u].astype(F), 34962, 5126, "VEC3", mm=True), "NORMAL": put(unit(p.n[u]).astype(F), 34962, 5126, "VEC3"), "TEXCOORD_0": put(uv.astype(F), 34962, 5126, "VEC2"), "COLOR_0": put((np.clip(C[u], 0, 1) * 65535 + 0.5).astype(np.uint16), 34962, 5123, "VEC4", True)}
        if d["tex"]: t = "T_Steel_" + d["tex"]; mat = {"name": names[m], "pbrMetallicRoughness": {"baseColorTexture": tex(t + "_BC.jpg"), "metallicRoughnessTexture": tex(t + "_ORM.jpg"), "metallicFactor": 1.0, "roughnessFactor": 1.0}, "normalTexture": tex(t + "_N.jpg")}
        else: mat = {"name": names[m], "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": d["rough"]}}
        if d.get("emissive"): mat["emissiveFactor"] = list(d["emissive"]); mat["extensions"] = {"KHR_materials_emissive_strength": {"emissiveStrength": d["strength"]}}; mat["extras"] = {"emissive": d["strength"]}
        if d.get("rust"): mat["extras"] = {"rust": "textures/" + d["rust"], "rustScale": d["rustScale"]}
        mats.append(mat); prims.append({"attributes": a, "indices": put(f.ravel(), 34963, 5125, "SCALAR"), "material": len(mats) - 1})
    while len(blob) % 4: blob.append(0)
    ext = ["KHR_materials_emissive_strength"] if any("extensions" in m for m in mats) else []
    js = {"asset": {"version": "2.0", "generator": "steel_kit"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}], "meshes": [{"name": name, "primitives": prims}], "materials": mats, "textures": textures, "images": images, "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    if ext: js["extensionsUsed"] = ext
    if not images: del js["images"], js["textures"], js["samplers"]
    h = json.dumps(js, separators=(",", ":")).encode(); h += b" " * (-len(h) % 4); os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as o: o.write(struct.pack("<4sII", b"glTF", 2, 28 + len(h) + len(blob))); o.write(struct.pack("<I4s", len(h), b"JSON")); o.write(h); o.write(struct.pack("<I4s", len(blob), b"BIN\0")); o.write(blob)
    if os.path.getsize(path) != 28 + len(h) + len(blob): raise RuntimeError("short file: " + path)
