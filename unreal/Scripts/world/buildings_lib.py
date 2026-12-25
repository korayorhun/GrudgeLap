"""The carpenter's tools of the building makers: boards, shingles, sheets of iron, stones, tubes, windows as arrays of triangles, and the glTF writer.
Only numpy, so it runs in Blender's Python. Axes are glTF's: metres, x right, y up, z towards the front of the building.

A wall or a roof slope is worked in a Frame: x along it, y up it, z out of it. Texture coordinates are metres on the 4 m board sheets of buildings_textures.py
(a strip is one board, its foot at the bottom) or metres divided by the tile for the plain scans. Vertex colours are linear and multiply the base colour."""
import json, math, os, struct, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Buildings"))
SHEET = 4.0     # metres of a board sheet, both ways


def V(*a): return np.array(a, np.float64)
def norm(v): v = np.asarray(v, np.float64); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def smooth(a, b, x): t = np.clip((np.asarray(x, np.float64) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def lerp(a, b, t): return a + (b - a) * t


def noise(p, seed=0):
    """Value noise in -1..1 at points (..., k), k = 1..3, cell size 1."""
    p = np.asarray(p, np.float64); i = np.floor(p).astype(np.int64); f = p - i; f = f * f * f * (f * (f * 6 - 15) + 10); k = p.shape[-1]; out = 0.0
    for c in range(1 << k):
        h = np.full(p.shape[:-1], seed * 1013 + 7919, np.int64); w = 1.0
        for d in range(k):
            b = (c >> d) & 1; h = (h ^ (i[..., d] + b) * (73856093, 19349663, 83492791)[d]) * 668265263 & 0x7FFFFFFF; w = w * (f[..., d] if b else 1 - f[..., d])
        h = (h ^ (h >> 13)) * 1274126177 & 0x7FFFFFFF; out = out + w * ((h & 0xFFFF) / 32767.5 - 1)
    return out


def fbm(p, seed=0, octaves=3, gain=0.5):
    p = np.asarray(p, np.float64); s = a = 0.0; g = 1.0
    for o in range(octaves): s = s + g * noise(p * 2.03 ** o + o * 17.3, seed + o); a += g; g *= gain
    return s / a


class Frame:
    """A right-handed place to work in: origin, x along, y up, z out."""
    def __init__(self, o, x, y): self.o = V(*o); self.x = norm(x); y = np.asarray(y, np.float64); self.z = norm(np.cross(self.x, y)); self.y = np.cross(self.z, self.x)
    def __call__(self, x, y, z=0.0): x, y, z = np.broadcast_arrays(*(np.asarray(v, np.float64) for v in (x, y, z))); return self.o + x[..., None] * self.x + y[..., None] * self.y + z[..., None] * self.z
    def at(self, x, y, z=0.0, turn=0.0):
        """A frame at a place of this one, turned about z (radians)."""
        c, s = math.cos(turn), math.sin(turn); return Frame(self(x, y, z), self.x * c + self.y * s, self.y * c - self.x * s)


def drawn_ground():
    """The ground as terrain.py draws it, with its hummocks (the plan's plain heights where that file is missing): a function of world x and z south, in metres."""
    world = os.path.join(OUT, ".."); f = os.path.join(world, "Terrain", "heights.npz"); A = np.load(f)["drawn"] if os.path.exists(f) else np.load(os.path.join(world, "Plan", "plan.npz"))["height"]
    def at(x, z):
        u, v = np.clip(np.asarray(x, float) + 1100, 0, 2199.99), np.clip(np.asarray(z, float) + 1100, 0, 2199.99); j, i = u.astype(int), v.astype(int); a, c = u - j, v - i
        return A[i, j] * (1 - a) * (1 - c) + A[i, j + 1] * a * (1 - c) + A[i + 1, j] * (1 - a) * c + A[i + 1, j + 1] * a * c
    return at


class Build:
    """Collects the parts of one building, by material."""
    def __init__(self, seed): self.rng = np.random.default_rng(seed); self.seed = seed; self.parts = []

    def add(self, mat, pos, nrm, uv, col, tri):
        pos = np.asarray(pos, np.float64).reshape(-1, 3); n = len(pos); col = np.broadcast_to(np.asarray(col, np.float64), (n, 3)) if np.ndim(col) < 2 or len(np.reshape(col, (-1, 3))) != n else np.reshape(col, (-1, 3))
        fr, who = sys._getframe(1), []
        while fr is not None and len(who) < 5: who.append(fr.f_code.co_name); fr = fr.f_back
        self.parts.append(dict(who="<".join(who), mat=mat, pos=pos, nrm=np.asarray(nrm, np.float64).reshape(-1, 3), uv=np.asarray(uv, np.float64).reshape(-1, 2), col=np.array(col), tri=np.asarray(tri, np.int64).reshape(-1, 3)))
        return self.parts[-1]

    def mark(self): return len(self.parts)
    def since(self, k): return self.parts[k:]

    def inside_out(self):
        """The share of each maker's triangles whose winding does not agree with their normals (the engine culls back faces): {maker: (share, triangles)} where it is not zero."""
        out = {}
        for p in self.parts:
            a, c, d = (p["pos"][p["tri"][:, k]] for k in range(3)); fn = np.cross(c - a, d - a); ar = np.linalg.norm(fn, axis=1); vn = p["nrm"][p["tri"]].sum(1); bad = ((fn * vn).sum(1) < -1e-3 * ar) & (ar > 1e-9); o = out.setdefault(p["mat"] + ":" + p["who"], [0.0, 0.0, 0]); o[0] += ar[bad].sum(); o[1] += ar.sum(); o[2] += int(bad.sum())
        return {k: (round(v[0] / max(v[1], 1e-12), 3), v[2]) for k, v in out.items() if v[0] > 0.02 * v[1]}

    def merged(self):
        """{material: arrays}, and all in one with the triangles' material numbers."""
        mats = sorted({p["mat"] for p in self.parts}); out = {}
        for m in mats:
            ps = [p for p in self.parts if p["mat"] == m]; k = np.cumsum([0] + [len(p["pos"]) for p in ps])
            out[m] = {q: np.concatenate([p[q] for p in ps]) for q in ("pos", "nrm", "uv", "col")}; out[m]["tri"] = np.concatenate([p["tri"] + b for p, b in zip(ps, k)])
        return out

    def warp(self, fn, parts=None):
        """Moves every vertex by fn(pos) -> pos: the building's sagging and leaning, done last."""
        for p in (parts or self.parts): p["pos"] = fn(p["pos"])


def curve(rng, n, t, amp, cells=4):
    """n smooth random curves over the stations t (0..1), of about the amplitude amp (scalar or (n,))."""
    c = rng.standard_normal((n, cells + 3)); x = np.asarray(t) * cells; i = np.minimum(x.astype(int), cells - 1); f = x - i; f = f * f * (3 - 2 * f)
    return (c[:, i] * (1 - f) + c[:, i + 1] * f) * np.reshape(amp, (-1, 1))


def quads(ns, r, wrap):
    """Triangles of a (ns + 1) x r lattice, r wrapping or not, seen from outside."""
    i, j = np.meshgrid(np.arange(ns), np.arange(r if wrap else r - 1), indexing="ij"); k = (j + 1) % r; a, b, c, d = i * r + j, i * r + k, (i + 1) * r + k, (i + 1) * r + j
    return np.stack([np.stack([a, b, c], -1), np.stack([a, c, d], -1)], -2).reshape(-1, 3)


def solids(b, mat, o, a, n, L=None, W=0.2, T=0.025, s0=None, s1=None, ns=1, nw=1, bevel=0.002, bow=0.0, crook=0.0, twist=0.0, cup=0.0, wob=0.0, curl=0.0, curl_end=0.0, taper=1.0, narrow=1.0, back=True,
           caps=(True, True), strip=(0.0, 1.0), v0=0.0, vdir=1.0, tint=(1, 1, 1), back_tint=(1, 1, 1), cap_tint=(0.55, 0.52, 0.5), t=None, post=None):
    """N boards at once. o: middle of the foot; a: along; n: out of the face; s0, s1 (N, nw + 1): where the board starts and ends at each station across it (for cut and broken
    ends) or L. bow out of the face, crook in its plane, twist (radians end to end), cup (the edges' rise), curl (the foot's rise), taper (thickness at the end), narrow (width at the end).
    strip (u0, u1), v0 metres on the board sheet. post(pos, col, t, x) may change positions and colours, shape (N, stations, ring, 3)."""
    rng = b.rng; o = np.atleast_2d(np.asarray(o, np.float64)); N = len(o); q = lambda v: np.broadcast_to(np.asarray(v, np.float64), (N,)).copy(); q3 = lambda v: np.broadcast_to(np.asarray(v, np.float64), (N, 3)).copy()
    a, n = norm(q3(a)), norm(q3(n)); w = norm(np.cross(a, n)); n = np.cross(w, a); W, T, bow, crook, twist, cup, wob, curl, curl_end, taper, narrow, v0, vdir = (q(v) for v in (W, T, bow, crook, twist, cup, wob, curl, curl_end, taper, narrow, v0, vdir))
    K = nw + 1; x = np.linspace(-1, 1, K); h = W / 2
    s0 = np.zeros((N, K)) if s0 is None else np.broadcast_to(np.asarray(s0, np.float64), (N, K)); s1 = np.broadcast_to(q(L)[:, None] if s1 is None else np.asarray(s1, np.float64), (N, K))
    t = np.linspace(0, 1, ns + 1) if t is None else np.asarray(t, np.float64); S = len(t); bv = np.minimum(bevel, np.minimum(T, W) * 0.3)
    # the ring: (x -1..1, side offset, depth -1..1, normal in w, normal in n, station across)
    if back:
        ring = [(xx, 0, 1, 0, 1, k) for k, xx in enumerate(x)] + [(1, 1, 0.999, 1, 0, nw), (1, 1, -0.999, 1, 0, nw), (1, 0, -1, 0, -1, nw), (-1, 0, -1, 0, -1, 0), (-1, 1, -0.999, -1, 0, 0), (-1, 1, 0.999, -1, 0, 0)]
    else:
        ring = [(-1, 1, -0.999, -1, 0, 0), (-1, 1, 0.999, -1, 0, 0)] + [(xx, 0, 1, 0, 1, k) for k, xx in enumerate(x)] + [(1, 1, 0.999, 1, 0, nw), (1, 1, -0.999, 1, 0, nw)]
    R = len(ring); rx, rs, rd, rw, rn, rk = (np.array(c, np.float64) for c in zip(*ring)); rk = rk.astype(int)
    s = s0[:, None, rk] + (s1 - s0)[:, None, rk] * t[None, :, None]                                          # (N, S, R)
    wd = lerp(1.0, narrow[:, None], t[None])[..., None]; cw = rx * (h[:, None, None] - np.where(rs > 0, 0, bv[:, None, None])) * wd
    th = lerp(1.0, taper[:, None], t[None])[..., None] * T[:, None, None] / 2; cn = np.where(np.abs(rd) == 1, rd * th, np.sign(rd) * np.maximum(th - bv[:, None, None], th * 0.3))
    c2 = np.sin(np.pi * t)[None]; zb = bow[:, None] * c2 + (curve(rng, N, t, wob, max(2, min(ns // 3, 9))) if np.any(wob) else 0) + curl[:, None] * (1 - np.clip(t * 1.6, 0, 1)) [None] ** 2 + curl_end[:, None] * np.clip(t * 1.6 - 0.6, 0, 1)[None] ** 2
    sb = crook[:, None] * c2 + (curve(rng, N, t, wob * 0.5, max(2, min(ns // 3, 7))) if np.any(wob) else 0); tw = twist[:, None] * (t[None] - 0.5)
    cu = cup[:, None, None] * (rx ** 2); z = cn + zb[..., None] + tw[..., None] * cw + cu; dz = np.gradient(zb, axis=1) / np.maximum(np.gradient(np.broadcast_to(t, (N, S)) * np.abs((s1 - s0).mean(1))[:, None], axis=1), 1e-6) if S > 1 else np.zeros((N, S))
    pos = o[:, None, None] + s[..., None] * a[:, None, None] + (cw + sb[..., None])[..., None] * w[:, None, None] + z[..., None] * n[:, None, None]
    nl = -(tw[..., None] + 2 * cup[:, None, None] * rx / np.maximum(h[:, None, None], 1e-6)) * np.abs(rn); nr = (rw + nl)[..., None] * w[:, None, None] + rn[None, None, :, None] * (n[:, None, None] - dz[:, :, None, None] * a[:, None, None])
    nr = norm(nr)
    u0, u1 = (q(v)[:, None, None] for v in strip); e = np.clip(T / np.maximum(W, 1e-6), 0, 0.3)[:, None, None]; f = (rx + 1) / 2; f = np.where(rd < 0, np.where(rx > 0, 1 - e, e), f); U = np.broadcast_to(u0 + (u1 - u0) * f, (N, S, R)); vv = v0[:, None, None] + vdir[:, None, None] * s
    uv = np.stack([U, 1 - vv / SHEET], -1); tint = q3(tint)[:, None, None]; col = np.where((rd[None, None, :, None] < 0) & (rs[None, None, :, None] == 0), tint * np.asarray(back_tint), tint) * np.ones((N, S, R, 1))
    if post is not None: r = post(pos, col, t, rx); pos, col = r if r is not None else (pos, col)
    tri = quads(S - 1, R, back); T_ = [tri[None] + (np.arange(N) * S * R)[:, None, None]]; P, Q, U_, C = [pos.reshape(-1, 3)], [nr.reshape(-1, 3)], [uv.reshape(-1, 2)], [col.reshape(-1, 3)]; base = N * S * R
    fan = np.stack([np.zeros(R - 2, int), np.arange(1, R - 1), np.arange(2, R)], -1)
    for on, i, sg in ((caps[0], 0, -1), (caps[1], S - 1, 1)):
        if not on: continue
        P.append(pos[:, i].reshape(-1, 3)); Q.append(np.repeat(a * sg, R, 0)); U_.append(uv[:, i].reshape(-1, 2)); C.append((col[:, i] * np.asarray(cap_tint)).reshape(-1, 3)); T_.append((fan if sg > 0 else fan[:, ::-1])[None] + (np.arange(N) * R)[:, None, None] + base); base += N * R
    return b.add(mat, np.concatenate(P), np.concatenate(Q), np.concatenate(U_), np.concatenate(C), np.concatenate([x.reshape(-1, 3) for x in T_]))


class Sheet:
    """Chooses strips of a board sheet (sheets.json) by kind and wear."""
    def __init__(self, name):
        j = json.load(open(os.path.join(OUT, "textures", "sheets.json")))[name]; self.kind = [s["kind"] for s in j["strips"]]; self.wear = np.array([s["wear"] for s in j["strips"]]); self.n = len(self.kind)

    def strips(self, rng, idx, part=1.0, flip=True):
        """The u range of strips idx (N,); part < 1: only that share of the board's width, at a random place."""
        idx = np.asarray(idx); N = len(idx); part = np.broadcast_to(np.minimum(np.asarray(part, float), 1.0), (N,)); m = 0.012; lo = m + rng.random(N) * (1 - 2 * m) * (1 - part); hi = lo + (1 - 2 * m) * part; f = (rng.random(N) < 0.5) & flip
        return (idx + np.where(f, hi, lo)) / self.n, (idx + np.where(f, lo, hi)) / self.n

    def by_wear(self, rng, wear, spread=0.08):
        """For each wanted wear the painted strip nearest to it, with some chance to be a neighbour."""
        k = np.array([i for i, s in enumerate(self.kind) if s == "paint"]); w = np.asarray(wear, float) + rng.normal(0, spread, np.shape(wear)); return k[np.abs(self.wear[k][None] - w[:, None]).argmin(1)]

    def by_kind(self, rng, n, **share):
        ks = [(i, share[s] / self.kind.count(s)) for i, s in enumerate(self.kind) if s in share]; p = np.array([x[1] for x in ks]); return rng.choice([x[0] for x in ks], n, p=p / p.sum())


def spans(lo, hi, holes):
    """What is left of lo..hi once the holes [(a, b), ...] are taken out."""
    out = [(lo, hi)]
    for a, c in holes: out = [s for x, y in out for s in ((x, min(y, a)), (max(x, c), y)) if s[1] - s[0] > 0.02]
    return out


def box(b, mat, f, x, y, z, sx, sy, sz, sheet=None, idx=None, tint=(1, 1, 1), bevel=0.003, uvm=1.0, along=None, **k):
    """One timber or block in frame f, middle at (x, y, z). Its grain runs along its longest side (or `along`)."""
    d = [sx, sy, sz]; i = int(np.argmax(d)) if along is None else "xyz".index(along); ax = [f.x, f.y, f.z]; j = 2 if i != 2 else 1; m = 3 - i - j; L, T, W = d[i], d[j], d[m]; c = f(x, y, z)
    st = (0, 1) if sheet is None else tuple(v[0] for v in sheet.strips(b.rng, [idx if idx is not None else 0], min(W / (SHEET / sheet.n), 1.0)))
    if sheet is None: st = (0.0, W / uvm); k.setdefault("v0", 0)
    p = solids(b, mat, c - ax[i] * L / 2, ax[i], ax[j], L=L, W=W, T=T, bevel=bevel, strip=st, tint=tint, **{"v0": b.rng.uniform(0, max(SHEET - L, 0.01)), **k})
    if sheet is None: p["uv"][:, 1] = (1 - p["uv"][:, 1]) * SHEET / uvm
    return p


def grid(b, mat, pos, uv, col=(1, 1, 1), flip=False, two=0.0, wrap=False):
    """A sheet from a lattice (I, J, 3) of points: seen from the side where j to the right and i up face the eye. two > 0: a second skin that far behind it, with edges."""
    pos = np.asarray(pos, np.float64); I, J = pos.shape[:2]; tri = quads(I - 1, J, wrap); tri = tri[:, ::-1] if flip else tri; n = normals(pos.reshape(-1, 3), tri); col = np.broadcast_to(np.asarray(col, np.float64), (I, J, 3)).reshape(-1, 3)
    uv = np.asarray(uv, np.float64).reshape(-1, 2); p = b.add(mat, pos, n, uv, col, tri)
    if two > 0:
        q = pos.reshape(-1, 3) - n * two; b.add(mat, q, -n, uv, col * 0.8, tri[:, ::-1]); k = np.arange(I * J).reshape(I, J)
        rim = np.concatenate([k[0, :], k[1:, -1], k[-1, -2::-1], k[-2:0:-1, 0]]) if not wrap else None
        if rim is not None:
            m = len(rim); a, c = pos.reshape(-1, 3)[rim], q[rim]; e = np.roll(a, -1, 0) - np.roll(a, 1, 0); en = norm(np.cross(e, n[rim])) * (-1 if flip else 1); i = np.arange(m); j = (i + 1) % m
            t = np.concatenate([np.stack([i, i + m, j + m], -1), np.stack([i, j + m, j], -1)]); t = t[:, ::-1] if flip else t; b.add(mat, np.concatenate([a, c]), np.concatenate([en, en]), np.concatenate([uv[rim]] * 2), np.concatenate([col[rim]] * 2) * 0.7, t)
    return p


def normals(pos, tri):
    a, c, d = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]; fn = np.cross(c - a, d - a); n = np.zeros_like(pos)
    for k in range(3): n += np.stack([np.bincount(tri[:, k], fn[:, i], len(pos)) for i in range(3)], -1)
    return norm(n)


def tube(b, mat, pts, r, sides=8, uvm=0.5, tint=(1, 1, 1), caps=True, closed=False):
    """A round bar, pipe, hose or wire along points; r a number or one per point."""
    p = np.asarray(pts, np.float64); m = len(p); r = np.broadcast_to(np.asarray(r, np.float64), (m,)); d = norm(np.gradient(p, axis=0)) if not closed else norm(np.roll(p, -1, 0) - np.roll(p, 1, 0)); up = V(0, 1, 0) if abs(d[0][1]) < 0.9 else V(1, 0, 0); u = norm(np.cross(up, d[0])); U = []
    for i in range(m): u = norm(u - d[i] * (u @ d[i])); U.append(u)
    U = np.array(U); W = np.cross(d, U); th = np.linspace(0, 2 * math.pi, sides + 1); c, s = np.cos(th), np.sin(th); n = c[None, :, None] * U[:, None] + s[None, :, None] * W[:, None]; pos = p[:, None] + n * r[:, None, None]
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]); uv = np.stack(np.broadcast_arrays(th[None] / (2 * math.pi) * max(2 * math.pi * r.mean() / uvm, 0.05), L[:, None] / uvm), -1); tri = quads(m - 1, sides + 1, False)
    if closed: raise NotImplementedError
    q = b.add(mat, pos, n, uv, np.broadcast_to(np.asarray(tint, float), pos.shape), tri)
    if caps:
        for i, sg in ((0, -1), (m - 1, 1)):
            f = np.stack([np.zeros(sides - 1, int), np.arange(1, sides), np.arange(2, sides + 1)], -1); b.add(mat, pos[i], np.repeat(d[i:i + 1] * sg, sides + 1, 0), uv[i], np.asarray(tint, float) * 0.8, f if sg > 0 else f[:, ::-1])
    return q


def lathe(b, mat, f, prof, segs=32, uvm=1.0, tint=(1, 1, 1), dent=0.0, arc=(0, 2 * math.pi), hard=35):
    """Turns a profile [(radius, height), ...] round the frame's y. Corners sharper than `hard` degrees are kept sharp."""
    pr = [np.array(p, float) for p in prof]; pts, brk = [pr[0]], []
    for i in range(1, len(pr)):
        pts.append(pr[i])
        if 0 < i < len(pr) - 1:
            d0, d1 = pr[i] - pr[i - 1], pr[i + 1] - pr[i]; c = d0 @ d1 / max(np.linalg.norm(d0) * np.linalg.norm(d1), 1e-9)
            if c < math.cos(math.radians(hard)): brk.append(len(pts)); pts.append(pr[i])
    P = np.array(pts); th = np.linspace(*arc, segs + 1); c, s = np.sin(th), np.cos(th); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); edges = [0] + brk + [len(P)]
    for e0, e1 in zip(edges[:-1], edges[1:]):
        q = P[e0:e1]
        if len(q) < 2: continue
        r = q[:, 0][:, None] * np.ones(segs + 1)
        if dent: r = r + dent * fbm(np.stack([c * 2.1 + q[:, 1][:, None] * 0, s * 2.1 + 0 * r, q[:, 1][:, None] * 1.7 + 0 * r], -1), b.seed + 5) * (q[:, 0][:, None] > 0.02)
        pos = f(r * c, q[:, 1][:, None], r * s); uv = np.stack(np.broadcast_arrays(th[None] * max(np.abs(P[:, 0]).max(), 0.01) / uvm, -L[e0:e1][:, None] / uvm), -1); tri = quads(len(q) - 1, segs + 1, False)
        d = np.gradient(q, axis=0) if len(q) > 1 else q; nr, ny = d[:, 1], -d[:, 0]; m = np.hypot(nr, ny); nr, ny = nr / np.maximum(m, 1e-9), ny / np.maximum(m, 1e-9)
        n = (nr[:, None] * c)[..., None] * f.x + np.broadcast_to(ny[:, None], r.shape)[..., None] * f.y + (nr[:, None] * s)[..., None] * f.z
        if dent: n = normals(pos.reshape(-1, 3), tri)
        b.add(mat, pos, n, uv, tint if np.ndim(tint) == 1 else np.asarray(tint), tri)


def icosphere(k):
    g = (1 + 5 ** 0.5) / 2; v = [(-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g), (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1)]; v = [tuple(norm(x)) for x in v]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(k):
        mid, nf = {}, []
        def m(a, c):
            e = (min(a, c), max(a, c))
            if e not in mid: v.append(tuple(norm(np.add(v[a], v[c])))); mid[e] = len(v) - 1
            return mid[e]
        for a, c, d in f: x, y, z = m(a, c), m(c, d), m(d, a); nf += [(a, x, z), (c, y, x), (d, z, y), (x, y, z)]
        f = nf
    return np.array(v), np.array(f)


def stones(b, mat, c, size, f, k=2, rough=0.16, boxy=0.55, uvm=1.0, tint=(1, 1, 1), sink=None):
    """Field stones: c (N, 3) middles, size (N, 3) full sizes along the frame's axes; boxy 0 round .. 1 squared. The scan is laid on along the frame's z."""
    v, tri = icosphere(k); N, M = len(c), len(v); rng = b.rng; p = np.power(8.0, boxy) * 0.5 + 1.5; e = np.sign(v) * np.abs(v) ** (1 / (1 + 2.2 * boxy)); e = e / np.maximum(np.abs(e).max(1, keepdims=True) ** 0.6, 0.5)
    ang = rng.normal(0, 0.10, N); ca, sa = np.cos(ang), np.sin(ang); off = rng.random((N, 1, 3)) * 100; d = 1 + rough * fbm(v[None] * 1.35 + off, b.seed + 31, 3); q = e[None] * d[..., None] * (np.asarray(size) / 2)[:, None]
    q = np.stack([q[..., 0] * ca[:, None] - q[..., 1] * sa[:, None], q[..., 0] * sa[:, None] + q[..., 1] * ca[:, None], q[..., 2]], -1); pos = np.asarray(c)[:, None] + q[..., :1] * f.x + q[..., 1:2] * f.y + q[..., 2:] * f.z
    T = (tri[None] + (np.arange(N) * M)[:, None, None]).reshape(-1, 3); n = normals(pos.reshape(-1, 3), T); uv0 = rng.random((N, 1, 2)) * 7; uv = np.stack([q[..., 0] + 0.55 * q[..., 2], q[..., 1] + 0.35 * q[..., 2]], -1) / uvm + uv0
    t = np.broadcast_to(np.asarray(tint, float), (N, 3))[:, None] * np.ones((N, M, 1)); t = t * (1 - 0.35 * smooth(0.1, -0.9, n.reshape(N, M, 3) @ f.y))[..., None]
    return b.add(mat, pos, n, uv, t, T)


def shingles(b, mat, f, width, length, sheet, share, expo=0.13, wmin=0.08, wmax=0.24, thick=0.011, curl=0.008, missing=0.006, slip=0.01, overhang=0.0, tone=None, keep=None, base=0.004, ragged=0.006, tab=False, mat_cap=(0.72, 0.70, 0.68), t=(0, 0.16, 0.36, 0.60, 1.0)):
    """A shingled slope in frame f: x along the eave from 0 to width, y up the slope from 0 to length. tone(x, y) -> (N, 3) tint; keep(x, y) -> bool; tab: asphalt strips with regular tabs, each course half a tab along. t: the stations along a shingle."""
    rng = b.rng; X, Y, W = [], [], []
    for k in range(int(math.ceil(length / expo)) + (1 if overhang else 0)):
        w = rng.uniform(wmin, wmax, int(width / wmin) + 4) * (rng.choice((1, 1, 0.72), int(width / wmin) + 4) if not tab else 1.0); e = np.cumsum(w) - (rng.uniform(0, wmax) if not tab else 0.155 * (k % 2) + rng.normal(0, 0.006)); m = (e > 0.02) & (e - w < width - 0.02)
        lo, hi = np.maximum((e - w)[m], -ragged), np.minimum(e[m], width + ragged); X.append((lo + hi) / 2); W.append(hi - lo); Y.append(np.full(m.sum(), k * expo - overhang) + rng.normal(0, 0.003, m.sum()))
    X, Y, W = (np.concatenate(v) for v in (X, Y, W)); m = (W > 0.03) & (rng.random(len(X)) > missing * (1 + 3 * (noise(np.stack([X / 1.1, Y / 0.7], -1), b.seed + 3) > 0.45)))
    if keep is not None: m &= keep(X, Y)
    X, Y, W = X[m], Y[m], W[m]; N = len(X); L = np.full(N, expo * 1.75); L = np.minimum(L, np.maximum(length + 0.01 - Y, expo * 0.6)); s = rng.random(N) < slip; Y = Y - s * rng.uniform(0.02, 0.07, N); tilt = thick * 1.05 / (expo * 1.75) + rng.normal(0, 0.006, N)
    ang = rng.normal(0, 0.006, N) + s * rng.normal(0, 0.06, N); a = norm(f.y[None] * np.cos(ang)[:, None] + f.x[None] * np.sin(ang)[:, None] - f.z[None] * tilt[:, None]); idx = sheet.by_kind(rng, N, **share); old = 0.35 + 0.65 * np.clip(0.5 + 0.8 * noise(np.stack([X / 2.3, Y / 1.7], -1), b.seed + 9), 0, 1)
    c = np.ones((N, 3)) if tone is None else tone(X, Y); c = c * np.clip(rng.lognormal(-0.02, 0.125, N), 0.6, 1.4)[:, None]; cv = rng.gamma(1.6, 0.6, N) * curl * old
    def post(pos, col, t, x): g = 1.06 - 0.42 * smooth(0.34, 0.66, t); col *= g[None, :, None, None]
    return solids(b, mat, f(X, Y, base + thick / 2 + 0.004 + rng.uniform(0, 0.003, N)), a, f.z, L=L, W=np.maximum(W - rng.uniform(0.002, 0.007, N), 0.02), T=thick * rng.uniform(0.75, 1.25, N), ns=len(t) - 1, nw=2, t=t, bevel=0.0012, curl=np.minimum(cv, 0.045), cup=rng.normal(0.0015, 0.0025, N) * old,
                  taper=0.35, back=False, caps=(True, False), strip=sheet.strips(rng, idx, np.minimum(W / (SHEET / sheet.n), 1)), v0=rng.uniform(0.05, 3.6, N), tint=c, cap_tint=mat_cap, post=post)


def corrugated(b, mat, f, width, length, tex, tone=None, cover=0.61, pitch=0.0677, amp=0.0085, sheet_len=2.44, lap=0.15, per=6, lift=None, waves=0.006, over=0.05, keep=None, holes=None, rows=12, rust=None):
    """Corrugated iron laid on a slope (frame as for the shingles), sheet by sheet from the eave up. tex(n) -> (u0, column width in u, v0) of the iron sheet; rust(x, y) 0..1 chooses rustier sheets."""
    rng = b.rng; nx = int(math.ceil(width / cover)); ny = int(math.ceil((length + over) / (sheet_len - lap))); w = cover + pitch; J = int(round(w / pitch * per)) + 1
    for i in range(nx):
        for k in range(ny):
            y0 = -over + k * (sheet_len - lap); y1 = min(y0 + sheet_len, length); x0 = i * cover
            if y1 - y0 < 0.1 or (keep is not None and not keep(x0 + cover / 2, (y0 + y1) / 2)): continue
            x = np.linspace(0, w, J); I = max(4, int(rows * (y1 - y0) / sheet_len)); y = np.linspace(y0, y1, I + 1) + rng.normal(0, 0.012); xs, ys = np.meshgrid(x, y); g = xs + x0 + rng.normal(0, 0.004)
            z = amp * np.cos(2 * math.pi * xs / pitch) + 0.014 + 0.0018 * (i % 2) + 0.0035 * k + waves * fbm(np.stack([g * 0.9, ys * 1.1], -1), b.seed + 77 + k * 13 + i, 2) + 0.002 * rng.normal()
            u, v = xs / w, (ys - y0) / (y1 - y0); cl = (0, 0, 0, 0) if lift is None else lift(x0 + cover / 2, y0, k, i, rng)
            z = z + cl[0] * np.clip(1 - np.hypot(u * 0.9, v * 1.3) / 0.55, 0, 1) ** 1.7 + cl[1] * np.clip(1 - np.hypot((1 - u) * 0.9, v * 1.3) / 0.55, 0, 1) ** 1.7 + cl[2] * np.clip(1 - v / 0.3, 0, 1) ** 2 + 0.006 * np.clip(1 - v / 0.08, 0, 1) * (k > 0)
            t0, tw, v0 = tex(rng, 0.0 if rust is None else rust(x0 + cover / 2, (y0 + y1) / 2)); uv = np.stack([t0 + tw * (0.01 + 0.98 * u), 1 - (v0 + (ys - y0)) / SHEET], -1); c = np.ones(xs.shape + (3,)) * np.clip(rng.normal(1, 0.05), 0.85, 1.12)
            if tone is not None: c = c * tone(g, ys)
            grid(b, mat, f(g, ys, z), uv, c, two=0.0012)


# ---- handing over ----------------------------------------------------------------------------------------------------------------

def write_glb(path, name, parts, materials):
    """parts: {material: pos, nrm, uv, col, tri}; materials: {name: dict(color=, normal=, orm= file stems in textures/, factors)}. Textures stay outside, shared by all the buildings."""
    blob, views, accs, prims, mats, texs, imgs = bytearray(), [], [], [], [], [], []
    def push(a, target=None):
        while len(blob) % 4: blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, **({"target": target} if target else {})}); blob.extend(a.tobytes()); return len(views) - 1
    def acc(a, kind, ctype, target, **k): accs.append({"bufferView": push(a, target), "componentType": ctype, "count": len(a), "type": kind, **k}); return len(accs) - 1
    def tex(uri):
        if uri not in imgs: imgs.append(uri); texs.append({"source": len(imgs) - 1, "sampler": 0})
        return {"index": imgs.index(uri)}
    tris = 0
    for m, p in parts.items():
        pos = p["pos"].astype("<f4"); nr = norm(p["nrm"]).astype("<f4"); uv = p["uv"].astype("<f4"); c = np.clip(p["col"], 0, 1); c = (np.concatenate([c, np.ones((len(c), 1))], 1) * 65535 + 0.5).astype("<u2"); t = p["tri"].astype("<u4"); tris += len(t); d = materials[m]
        prims.append({"attributes": {"POSITION": acc(pos, "VEC3", 5126, 34962, min=pos.min(0).tolist(), max=pos.max(0).tolist()), "NORMAL": acc(nr, "VEC3", 5126, 34962), "TEXCOORD_0": acc(uv, "VEC2", 5126, 34962), "COLOR_0": acc(c, "VEC4", 5123, 34962, normalized=True)},
                      "indices": acc(t.reshape(-1), "SCALAR", 5125, 34963), "material": len(mats)})
        pbr = {"baseColorFactor": list(d.get("factor", (1, 1, 1))) + [d.get("alpha", 1)], "metallicFactor": d.get("metal", 0.0 if "orm" not in d else 1.0), "roughnessFactor": d.get("rough", 1.0)}; g = {"name": "W_Buildings_" + m, "pbrMetallicRoughness": pbr}
        if "color" in d: pbr["baseColorTexture"] = tex(f"textures/{d['color']}_color.jpg")
        if "orm" in d: pbr["metallicRoughnessTexture"] = tex(f"textures/{d['orm']}_orm.jpg"); g["occlusionTexture"] = tex(f"textures/{d['orm']}_orm.jpg")
        if "normal" in d: g["normalTexture"] = {**tex(f"textures/{d['normal']}_normal.jpg"), "scale": d.get("bump", 1.0)}
        if d.get("alpha", 1) < 1: g["alphaMode"] = "BLEND"
        if d.get("two"): g["doubleSided"] = True
        mats.append(g)
    while len(blob) % 4: blob.append(0)
    j = {"asset": {"version": "2.0", "generator": "buildings_lib.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}], "meshes": [{"name": name, "primitives": prims}], "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    if texs: j |= {"textures": texs, "images": [{"uri": u} for u in imgs], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]}
    js = json.dumps(j, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    with open(path, "wb") as f: f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob))); f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js); f.write(struct.pack("<II", len(blob), 0x004E4942)); f.write(blob)
    return tris, os.path.getsize(path)
