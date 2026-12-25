"""The two overpasses: python steel_overpass.py [final|stunt]. Writes SM_Overpass_<Final|Stunt>_<part>.glb, one origin a bridge: the point at
height 0 over the crossing of the two roads (ORIGINS), axes as the world's.

A cast-in-place T-beam span of the fifties, skewed with the road below: six stems under a slab, everything within the old slab's outline (kerbs 5.50
to 5.95 m from the middle, soffit 1.2 m under the road), boards' marks, water stains, lime, corners broken down to the bars; seats behind the
slopes' heads, more than 8 m from the lower road's asphalt, wing walls along the approaches, paved slopes; W-beam rails on steel posts on the kerbs."""
import math, os, sys
import numpy as np
from steel_kit import *
import steel_ground, steel_track

ROADS = steel_track.build(); OLD, ZINC = (0.80, 0.79, 0.76), (1.0, 1.0, 1.0); CAST = np.array([0.90, 0.89, 0.86])
SITES = {   # road, its deck from and to, how the port differs from the export, the lower road's place and direction there
    "Final": dict(path="Final", s=(111.0, 161.0), fix=(0, 0, 0), at=(-39.26, -4.50, -0.30), side=(0.788, 0, -0.616), seed=21),
    "Stunt": dict(path="Stunt", s=(1719.5, 1809.0), fix=(0, 0, -0.025), at=(-296.43, -4.41, 397.06), side=(-0.174, 0, -0.985), seed=42)}
STEMS, HW, SLAB, BOT, EDGE = (-5.25, -3.15, -1.05, 1.05, 3.15, 5.25), 0.21, -0.25, -1.19, 5.95; FRONT, BACK = 13.62, 14.30


class Road:
    def __init__(s, name, fix, origin): P = ROADS[name]; s.S = P["s"]; s.P = P; s.d = np.array(fix, float) - origin

    def __call__(s, q):
        q = np.atleast_1d(np.asarray(q, float)); I = lambda a: np.stack([np.interp(q.ravel(), s.S, a[:, i]) for i in range(3)], 1).reshape(q.shape + (3,)); t = unit(I(s.P["t"])); n = I(s.P["n"]); n = unit(n - t * np.sum(n * t, -1, keepdims=True)); return I(s.P["o"]) + s.d, t, n, np.cross(t, n)

    def p(s, q, lat, h): o, t, n, l = s(q); return o + l * np.asarray(lat, float)[..., None] + n * np.asarray(h, float)[..., None]


def fold(C, step, fine=()):
    """A section's outline as points: C corners (lat, h), step the spacing, fine the corners that get close rows. -> lat, h, normal, face, edge."""
    R = []; near = (0.012, 0.028, 0.048, 0.072, 0.10)
    for i in range(len(C) - 1):
        a, b = np.array(C[i], float), np.array(C[i + 1], float); L = np.linalg.norm(b - a); d = (b - a) / L; t = list(np.linspace(0, L, max(1, int(round(L / step))) + 1))
        for k, on in ((i, 1), (i + 1, -1)):
            if k in fine: t += [x if on > 0 else L - x for x in near if x < L * 0.48]
        for x in np.unique(np.round(t, 5)): p = a + d * x; R.append((p[0], p[1], -d[1], d[0], i, 1.0 if (x < 1e-6 and i in fine) or (x > L - 1e-6 and i + 1 in fine) else 0.0))
    return np.array(R)


def extrude(A, road, R, s0, s1, seed, step=0.11, spalls=(), mat="W_Steel_Concrete", tint=None, amp=0.004, chip=0.02, share=0.10, uoff=None, flip=False):
    """The outline R drawn along the road from s0(lat) to s1(lat). spalls: (corner lat, h, away along the first face, away along the second, middle,
    length, depth): there the corner has broken off in two halves of one rough slope."""
    lat, h, nl, nh, face, e = R.T; rg = np.random.default_rng(seed); a, b = s0(lat), s1(lat); L = np.mean(np.abs(b - a)); t = [np.linspace(0, 1, max(2, int(L / step)) + 1)]
    for c in spalls: x = (c[4] - np.interp(c[0], lat, a) if lat[-1] > lat[0] else c[4] - np.interp(c[0], lat[::-1], a[::-1])) / (b - a).mean(); w = c[5] * 0.62 / L; t.append(np.linspace(x - w, x + w, max(6, int(2 * w * L / 0.022))))
    t = np.unique(np.clip(np.concatenate(t), 0, 1)); t = t[np.r_[True, np.diff(t) > 0.004 / L]]; S = a[None] + (b - a)[None] * t[:, None]; X = np.broadcast_to(lat, S.shape).copy(); Y = np.broadcast_to(h, S.shape).copy(); br = np.zeros(S.shape)
    for cl, ch, da, db, mid, ln, dep in spalls:
        q = np.stack([S.ravel() * 9, np.full(S.size, ch * 5), np.full(S.size, cl * 3)], 1); D = dep * smooth(ln * 0.5, ln * 0.5 - 0.10, np.abs(S - mid)) * np.clip(0.80 + 0.40 * vnoise(q, seed).reshape(S.shape) + 0.25 * vnoise(q * 3.7, seed + 1).reshape(S.shape), 0, 2)
        for d, o in ((da, db), (db, da)):
            d, o = np.array(d, float), np.array(o, float); r = (lat - cl) * d[0] + (h - ch) * d[1]; off = np.abs((lat - cl) * o[0] + (h - ch) * o[1]); on = (off < 1e-4) & (r > -1e-6) & (np.abs(nl * o[0] + nh * o[1]) > 0.7); m = on[None] & (r[None] < D); k = np.where(m, (D - r[None]) / 2, 0); X += d[0] * k + o[0] * k; Y += d[1] * k + o[1] * k; q2 = np.stack([S * 40, X * 40, Y * 40], -1).reshape(-1, 3); rough = 0.010 * vnoise(q2, seed + 2).reshape(S.shape) * m * smooth(0, 0.3, k / dep); X += (d[0] + o[0]) * rough; Y += (d[1] + o[1]) * rough; br = np.maximum(br, m * smooth(0.0, 0.25, k / dep))
    o, tt, n, l = road(S); V = o + l * X[..., None] + n * Y[..., None]; N = l * nl[None, :, None] + n * nh[None, :, None]; dv = np.r_[0, np.cumsum(np.hypot(np.diff(lat), np.diff(h)))]; k = len(lat); i = (np.arange(len(t) - 1)[:, None] * k + np.nonzero(face[1:] == face[:-1])[0][None]).ravel(); fo = rg.uniform(0, 2, (int(face.max()) + 1, 2)) if uoff is None else np.tile(uoff, (int(face.max()) + 1, 1)); uv = np.stack([S + fo[face.astype(int), 0], np.broadcast_to(dv + fo[face.astype(int), 1], S.shape)], -1)
    p = Part(V, N, uv, np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)]), np.broadcast_to(e, S.shape)); p = cast(p, seed, amp, chip, share); c = np.broadcast_to(CAST, V.shape).copy() if tint is None else tint(S, X, Y, V); c = lerp(c, np.array([1.0, 0.985, 0.95]), (0.85 * br)[..., None]); p.e = np.where(br.ravel() > 0.2, 0, p.e); A.add(p, mat, np.clip(c, 0, 1).reshape(-1, 3), flat=True); return S, V


def bars(A, road, cl, ch, da, db, mid, ln, dep, seed):
    """What the broken corner bares: the main bar along it and two or three stirrups bent round it, rusted, some sprung loose."""
    rg = np.random.default_rng(seed); da, db = np.array(da, float), np.array(db, float); c = 0.036; q = np.linspace(mid - ln * 0.62, mid + ln * 0.62, 26); at = lambda s, a, b: road.p(s, np.full(np.shape(s), cl) + da[0] * a + db[0] * b, np.full(np.shape(s), ch) + da[1] * a + db[1] * b); pt = at(q, c + 0.014, c + 0.014) + 0.003 * np.stack([fbm(np.c_[q * 6, q * 0 + i, q * 0], 2, seed) for i in range(3)], 1); A.add(pipe(pt, 0.0125, 9), "W_Steel_Rust", (0.95, 0.9, 0.85), flat=True)
    for s in np.arange(mid - ln * 0.36, mid + ln * 0.38, 0.17) + rg.normal(0, 0.012): t = np.linspace(0, math.pi / 2, 5); r = 0.035; loose = rg.uniform(0, 0.012); prof = [(0.26, c - 0.012)] + [(c - 0.012 + r - r * math.sin(x), c - 0.012 + r - r * math.cos(x)) for x in t] + [(c - 0.012, 0.26)]; A.add(pipe(np.array([at(np.array([s]), a - loose, b - loose)[0] for a, b in prof]), 0.0055, 7), "W_Steel_Rust", (0.95, 0.9, 0.85), flat=True)
    A.rust(at(np.linspace(mid - ln * 0.4, mid + ln * 0.4, 7), 0.02, 0.02), 0.55, 0.05, 0.4)


WB = np.array([(-0.156, 0.014), (-0.150, 0.022), (-0.121, 0.081), (-0.073, 0.081), (-0.021, 0.0), (0.021, 0.0), (0.073, 0.081), (0.121, 0.081), (0.150, 0.022), (0.156, 0.014)])


def wprofile():
    g = np.gradient(WB, axis=0); n = unit(np.stack([-g[:, 0], g[:, 1]], 1)); f = WB[:, ::-1]; back = f - np.stack([np.abs(n[:, 0]) * 0.0030 + 0.0002, 0 * n[:, 0]], 1); return polygon(np.concatenate([f, back[::-1]]), 0.012, 0.012, 0.022, 0)


def guardrail(A, road, sd, a, b, seed, start_end=(True, True)):
    """A W-beam on steel posts that stand on the kerb, a pipe along their heads, a curled end at each end; somebody has been along it."""
    rg = np.random.default_rng(seed); prof = wprofile(); n = max(2, int(round((b - a) / 1.905))); st = np.linspace(a, b, n + 1); hits = [(rg.uniform(a + 1, b - 1), rg.uniform(0.02, 0.085), rg.uniform(0.35, 0.8)) for _ in range(max(2, int((b - a) / 9)))]; out = lambda s: sum(k * np.exp(-np.abs((s - x) / w) ** 1.7) for x, k, w in hits); LAT, HB = 5.642, 0.70

    def paint(p, crest):
        s, y = p.uv[:, 0], crest; q = np.stack([s * 0.7, y * 30, np.full_like(s, seed)], 1); near = sum(np.exp(-((s - x) / (w * 2.2)) ** 2) for x, k, w in hits); m = np.exp(-((np.abs(y) - 0.097) / 0.034) ** 2); rub = smooth(0.25, 0.8, vnoise(q, seed) * 0.8 + 0.5 * vnoise(q * np.array([4.3, 2, 1]), seed + 1) + 0.55 * near) * m; c = lerp(np.tile(np.array([0.93, 0.93, 0.92]), (len(s), 1)), np.array([0.13, 0.125, 0.12]), (0.62 * rub)[:, None]); red = smooth(0.35, 0.7, vnoise(q * np.array([2.0, 1.5, 1]) + 60, seed + 2) + 0.35 * near) * m * (seed % 3 > 0); return lerp(c, np.array([0.42, 0.10, 0.07]), (0.35 * red)[:, None]), 0.22 * rub
    k = 0
    while k < n:
        s0, s1 = st[k], st[min(k + 2, n)] + (0.16 if k + 2 < n else 0.32 * start_end[1]); s0 -= 0.16 if k else 0.32 * start_end[0]; q = np.linspace(s0, s1, max(8, int((s1 - s0) / 0.055))); o, t, nn, l = road(q); d = out(q); tw = d * 1.6; X = -l * sd; ax = X * np.cos(tw)[:, None] + nn * np.sin(tw)[:, None]; ay = nn * np.cos(tw)[:, None] - X * np.sin(tw)[:, None]; O = o + l * (sd * (LAT + d) - sd * np.linspace(0, 0.0032, len(q)))[:, None] + nn * HB; p = sweep(prof, (O, ax, ay, q), False); m = len(prof[0]); y = np.tile(prof[0][:, 1], len(q)); c, w = paint(p, y); A.add(p, "W_Steel_Galv", c, w + 0.01, dirt=1.0)
        if k + 2 < n:                                     # eight bolts at the lap, its rust line
            s = st[k + 2]; o, t, nn, l = (v[0] for v in road(s)); X = -l * sd
            for ds in (-0.108, 0.108):
                for yy, xx, sl in ((-0.136, 0.050, -1), (-0.047, 0.040, 1), (0.047, 0.040, -1), (0.136, 0.050, 1)): z = unit(X * 0.55 + nn * sl * 0.835); A.rivets([o + t * ds + l * sd * LAT + X * (xx + 0.004) + nn * (HB + yy)], z, 0.020, bleed=0.0) if False else A.add(instances(rivet(0.019), [o + t * ds + l * sd * (LAT + float(out(s))) + X * (xx + 0.003) + nn * (HB + yy)], z), "W_Steel_Galv", OLD, 0.25)
            A.rust([o + t * 0.16 + l * sd * LAT + X * x + nn * (HB + y) for y, x in ((0.12, 0.07), (0.0, 0.004), (-0.08, 0.07))], 0.4, 0.02, 0.10)
        k += 2
    for i, s in enumerate(st):
        o, t, nn, l = (v[0] for v in road(s)); d = float(out(s)); L = l * sd; f0 = o + L * 5.835 + nn * 0.28; f1 = o + L * (5.835 + d * 0.9) + nn * 1.075; A.add(sweep(isection(0.150, 0.100, 0.0048, 0.0060, 0.05), path_frames(lerp(f0, f1, np.linspace(0, 1, 12)[:, None]), xdir=t)), "W_Steel_Galv", ZINC, 0.02); m = f0 + (f1 - f0) * 0.53; A.add(sweep(isection(0.112, 0.100, 0.0048, 0.0060, 0.05), path_frames(np.array([m - nn * 0.17, m, m + nn * 0.17]) - L * (0.075 + 0.058), xdir=t)), "W_Steel_Galv", ZINC, 0.02)
        z = np.cross(t, nn); A.add(plate(rect(0.24, 0.225), 0.018, o + L * 5.832 + nn * 0.290, t, l, 0.002, 0.012, 0.1), "W_Steel_Galv", OLD, 0.12); B = [o + L * (5.832 + y) + t * x + nn * 0.299 for x in (-0.09, 0.09) for y in (-0.083, 0.083)]; A.bolts(B, nn, 0.019, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.35); A.rust([o + L * 5.948 + t * x + nn * 0.27 for x in rg.uniform(-0.12, 0.12, 3)], 0.7, 0.035, 0.55); A.rust(B, 0.5, 0.03, 0.2)
        A.add(instances(lathe([(0.017 * math.cos(q), 0.012 * math.sin(q)) for q in np.linspace(0, np.pi / 2, 4)], 12), [o + L * (LAT + d) - L * 0.001 + nn * HB], -L), "W_Steel_Galv", OLD, 0.3); A.rust([o + L * (LAT + d) - L * 0.004 + nn * (HB - 0.01)], 0.45, 0.014, 0.16)
        A.add(plate(rect(0.12, 0.17), 0.007, f1 + nn * 0.002, t, l, 0.001, 0.008), "W_Steel_Galv", OLD, 0.1)
        if s < b - 1e-6 and i % 3 == 0: q = np.linspace(s, st[min(i + 3, n)], 40); q = q if q[-1] > q[0] else q; oo, _, n2, l2 = road(np.linspace(s + 0.004, st[min(i + 3, n)] - 0.004, 60)); qq = np.linspace(s + 0.004, st[min(i + 3, n)] - 0.004, 60); A.add(pipe(oo + l2 * (sd * (5.835 + out(qq) * 0.95))[:, None] + n2 * 1.118, 0.038, 14, True), "W_Steel_Galv", ZINC, 0.02)
        A.add(tube(o + L * (5.835 + d * 0.95) + nn * 1.118 - t * 0.05, o + L * (5.835 + d * 0.95) + nn * 1.118 + t * 0.05, 0.0425, 14, 0.05, True), "W_Steel_Galv", OLD, 0.10)
    for s, dr, on in ((a - 0.32, -1, start_end[0]), (b + 0.32, 1, start_end[1])):          # the curled ends
        if not on: continue
        o, t, nn, l = (v[0] for v in road(s)); X = -l * sd; T = t * dr; q = np.linspace(0, 1, 34); th = smooth(0.25, 1.0, q) * math.pi; R_ = 0.115; O = o + l * sd * LAT + nn * HB + T * (np.minimum(q / 0.25, 1) * 0.22)[:, None] + X * (R_ * (np.cos(th) - 1))[:, None] + T * (R_ * np.sin(th))[:, None]; ax = X * np.cos(th)[:, None] + T * np.sin(th)[:, None]; p = sweep(prof, (O, ax, np.tile(nn, (len(q), 1)), q * 0.6), False); c, w = paint(p, np.tile(prof[0][:, 1], len(q))); A.add(p, "W_Steel_Galv", c * 0.95, w + 0.05); A.bolts([O[1] + X * 0.052 + nn * y for y in (-0.045, 0.045)], X, 0.018, "W_Steel_Galv", OLD, washer=False)


def overpass(tag):
    C = SITES[tag]; org = np.array([C["at"][0], 0.0, C["at"][2]]); seed = C["seed"]; rg = np.random.default_rng(seed); A = Asset("SM_Overpass_" + tag, seed); road = Road(C["path"], C["fix"], org); V_ = unit(C["side"]); U_ = np.cross(UP, V_); G = steel_ground.around(org[0], org[2], 70); gr = lambda p: np.asarray(G(np.asarray(p)[..., 0] + org[0], np.asarray(p)[..., 2] + org[2])); SA, SB = C["s"]; mid = float(road.S[np.argmin(np.linalg.norm((road.P["o"] - np.array([C["at"][0], 1.0, C["at"][2]])) * np.where((road.S > SA) & (road.S < SB), 1, 99)[:, None], axis=1))])

    def cross_at(lat, d):
        """Where the line parallel to the lower road at distance d from its middle meets the deck's line at an offset."""
        lat = np.atleast_1d(np.asarray(lat, float)); s = np.full(len(lat), mid)
        for _ in range(8): o, t, n, l = road(s); s = s + (d - np.sum((o + l * lat[:, None]) * V_, 1)) / np.sum(t * V_, 1)
        return s
    s0, s1 = (lambda x: cross_at(x, -BACK + 0.08)), (lambda x: cross_at(x, BACK - 0.08)); seg = lambda f0, f1: (lambda x: s0(x) + (s1(x) - s0(x)) * f0, lambda x: s0(x) + (s1(x) - s0(x)) * f1)

    # ---- the span: stems, slab, diaphragms ------------------------------------------------------------------------------------------------
    def stained(S, X, Y, P):
        """Damp and soot: dark near the joints at both ends and along the drip edges, clouds elsewhere."""
        a, b = s0(np.array([-5.9, 5.9])), s1(np.array([-5.9, 5.9])); e = np.minimum(S - np.interp(X, [-5.9, 5.9], a), np.interp(X, [-5.9, 5.9], b) - S); q = P.reshape(-1, 3); n1 = fbm(q * np.array([1.1, 0.7, 1.1]), 4, seed + 3).reshape(S.shape); n2 = fbm(q * np.array([5.0, 1.0, 5.0]), 3, seed + 4).reshape(S.shape); leak = np.exp(-np.clip(e, 0, None) / np.clip(0.9 + 0.7 * n1, 0.3, None)) * (0.85 + 0.5 * n2); drip = smooth(5.45, 5.9, np.abs(X)) * smooth(-0.45, -0.25, Y) * (0.6 + 0.6 * n2); cloud = smooth(0.25, 0.9, n1 + 0.35 * n2); c = CAST * (1 - 0.13 * cloud)[..., None]; c = lerp(c, np.array([0.30, 0.285, 0.25]), np.clip(0.75 * leak + 0.5 * drip, 0, 0.88)[..., None]); white = smooth(0.35, 0.8, n2 + 0.35 * leak) * np.exp(-np.clip(e, 0, None) / 1.6) * 0.45; return lerp(c, np.array([1.0, 0.99, 0.96]), np.clip(white, 0, 1)[..., None])
    A.group = "Span"; L_ = float(np.mean(s1(np.array([0.0])) - s0(np.array([0.0])))); np_ = int(round(L_ / 5.2)); cuts = np.r_[0, np.sort(np.linspace(0, 1, np_ + 1)[1:-1] + rg.normal(0, 0.012, np_ - 1)), 1]; BR = []
    for i, x in enumerate(STEMS):
        c = 0.028; prof = fold([(x + HW + 0.10, SLAB - 0.005), (x + HW, SLAB - 0.105), (x + HW, BOT + c), (x + HW - c, BOT), (x - HW + c, BOT), (x - HW, BOT + c), (x - HW, SLAB - 0.105), (x - HW - 0.10, SLAB - 0.005)], 0.10, (2, 3, 4, 5)); broken = []
        for _ in range((2, 0, 1, 1, 0, 2)[i]): sg = rg.choice((-1, 1)) if abs(x) < 5 else np.sign(x); m = float(np.interp(rg.uniform(0.14, 0.86), [0, 1], [s0(np.array([x]))[0], s1(np.array([x]))[0]])); broken.append((sg, m, rg.uniform(0.45, 1.05), rg.uniform(0.060, 0.085)))
        for a, b in zip(cuts[:-1], cuts[1:]):
            f0, f1 = seg(a, b); lo, hi = f0(np.array([x]))[0], f1(np.array([x]))[0]; sp = []
            for sg, m, ln, dep in broken:
                if lo + ln * 0.6 < m < hi - ln * 0.6: sp += [(x + sg * HW, BOT + c, (0, 1), (-sg * 0.7071, -0.7071), m, ln, dep), (x + sg * (HW - c), BOT, (-sg, 0), (sg * 0.7071, 0.7071), m, ln, dep)] if False else [(x + sg * HW, BOT + c, (0, 1), (-sg, 0), m, ln, dep)]; BR.append((x + sg * HW, BOT, (0, 1), (-sg, 0), m, ln, dep))
            R = prof.copy()
            if sp:                                     # here the corner is square, so that it can break
                R = fold([(x + HW + 0.10, SLAB - 0.005), (x + HW, SLAB - 0.105), (x + HW, BOT), (x - HW, BOT), (x - HW, SLAB - 0.105), (x - HW - 0.10, SLAB - 0.005)], 0.10, (2, 3)); sp = [(q[0], BOT) + q[2:] for q in sp]
            extrude(A, road, R, f0, f1, seed + 100 + i * 10 + int(a * 50), 0.12, sp, tint=stained, chip=0.035, share=0.09)
    for b_ in BR: bars(A, road, *b_, seed + int(b_[4] * 10) % 999)
    bays = [(EDGE + 0.012, STEMS[5] + HW + 0.095)] + [(STEMS[i + 1] - HW - 0.095, STEMS[i] + HW + 0.095) for i in range(4, -1, -1)] + [(STEMS[0] - HW - 0.095, -EDGE - 0.012)]
    for j, (x0, x1) in enumerate(bays):
        for a, b in zip(cuts[:-1], cuts[1:]): f0, f1 = seg(a, b); extrude(A, road, fold([(x0, SLAB), (x1, SLAB)], 0.10), f0, f1, seed + 200 + j * 10 + int(a * 50), 0.13, tint=stained, amp=0.004, chip=0)
        if not 0 < j < 6: continue
        S = lambda x, y, off=0.0, x0=x0: (road.p(np.atleast_1d(x), np.atleast_1d(y) + x0 * 0, np.full(np.broadcast(np.atleast_1d(x), np.atleast_1d(y)).shape, SLAB) - 0.0035 - off), -road(np.broadcast_to(np.atleast_1d(x), np.broadcast(np.atleast_1d(x), np.atleast_1d(y)).shape))[2])
        for _ in range(2):                             # a crack across the bay, lime along it, small stalactites
            f = rg.uniform(0.08, 0.92); q = float(np.interp(f, [0, 1], [s0(np.array([x1]))[0], s1(np.array([x1]))[0]])); w = x0 - x1; Sr = lambda x, y, off=0.0, S=S, x1=x1: S(np.asarray(x, float), np.asarray(y, float) + x1, off); crack(A, Sr, q, 0.02, rg.uniform(-0.15, 0.15), w - 0.05, int(rg.integers(1 << 30)), 0.004)
            for y in rg.uniform(0.1, w - 0.45, 4): crust(A, Sr, q + rg.normal(0, 0.03), y, rg.uniform(0.10, 0.38), int(rg.integers(1 << 30)), rg.uniform(0.03, 0.09))
            y = rg.uniform(0.1, w - 0.1, 9); P, k = Sr(q + rg.normal(0, 0.03, 9), y); A.add(instances(lathe([(0.008, 0.0), (0.005, 0.35), (0.003, 0.8), (0.0, 1.0)], 7), P, k, scale=1.0) if False else join([lathe([(0.009, 0.0), (0.0055, h * 0.3), (0.003, h * 0.8), (0.0, h)], 7).moved(p_, unit(np.cross(UP, FWD_)), FWD_, -UP) for p_, h, FWD_ in ((p_, rg.uniform(0.015, 0.075), np.array([1.0, 0, 0])) for p_ in P)]), "W_Steel_Concrete", (1.0, 0.99, 0.96), dirt=0.1, flat=True)
    for i in range(5):                                 # diaphragms across each bay, and closing the ends
        x0, x1 = STEMS[i] + HW, STEMS[i + 1] - HW; xm = (x0 + x1) / 2
        for f in (0.0, 0.333, 0.667, 1.0): s = float(np.interp(f, [0, 1], [s0(np.array([xm]))[0] + 0.15, s1(np.array([xm]))[0] - 0.15])); o, t, n, l = (v[0] for v in road(s)); d = 0.82 if f in (0.0, 1.0) else 0.70; dk = 0.62 if f in (0, 1) else 0.92; A.add(cast(plate([(x0 - 0.01, SLAB - d), (x1 + 0.01, SLAB - d), (x1 + 0.01, SLAB + 0.01), (x0 - 0.01, SLAB + 0.01)], 0.25, o, l, n, 0.012, 0.05, 0.13), seed + 300 + i, 0.004, 0.02, 0.1), "W_Steel_Concrete", CAST * dk, dirt=1.2)

    # ---- fascias, wing walls, kerbs ----------------------------------------------------------------------------------------------------------
    y_of = lambda q, lat, h: road.p(q, np.full(len(q), lat), np.full(len(q), h)); KB = []
    for sd in (-1, 1):
        a, b = cross_at([sd * EDGE], -BACK)[0], cross_at([sd * EDGE], BACK)[0]; o, t, n, l = road(np.array([(a + b) / 2])); out = l[0] * sd * (1, 0, 1); A.group = "Edge"; q = np.linspace(a + 0.012, b - 0.012, 160); top = y_of(q, sd * EDGE, 0.28); S = wall(A, top, y_of(q, sd * EDGE, SLAB - 0.012)[:, 1], out, seed + 400 + sd, joint=3.05, cracks=9, ties=False, chip=0.05, dx=0.07, dy=0.055, tint=CAST * 1.03, u0=seed + sd * 3.3)
        for x in rg.uniform(1, b - a - 1, 7): crust(A, S, x, rg.uniform(0.05, 0.32), rg.uniform(0.08, 0.22), int(rg.integers(1 << 30)), rg.uniform(0.02, 0.05))
        for x in np.arange(a + 2.3, b - 1, 5.6): p = road.p(np.array([x]), np.array([sd * 5.70]), np.array([SLAB + 0.02]))[0]; A.add(tube(p, p - UP * 0.36, 0.052, 16, 0.06), "W_Steel_Paint", (0.20, 0.17, 0.14), 0.60); A.add(tube(p - UP * 0.36, p, 0.046, 16, 0.2), "W_Steel_Paint", (0.05, 0.045, 0.04), 0.0) if False else None
        A.group = "Abutment"
        for e0, e1, k in ((SA, a - 0.012, 0), (b + 0.012, SB, 1)):          # walls along the approaches, down into the bank
            q = np.linspace(e0, e1, max(3, int((e1 - e0) / 0.25))); top = y_of(q, sd * EDGE, 0.28); rise = smooth(0.1, 1.6, q - SA) if k == 0 else smooth(0.1, 1.6, SB - q); top[:, 1] -= (1 - rise) * 0.29; foot = np.nan_to_num(gr(top + out * 0.05), nan=-0.5) - 0.55; foot = np.minimum(foot, top[:, 1] - 0.35); wall(A, top, foot, out, seed + 410 + sd * 3 + k, joint=2.44, cracks=max(1, int((e1 - e0) / 4)), chip=0.05, dx=0.085, dy=0.09, tint=CAST * 1.03, u0=seed * 0.7 + sd + k)
        # Kerb: its inner edge has been rubbed and broken by wheels; bars show in the deepest places.
        A.group = "Edge"; R = fold([(sd * 5.90, 0.16), (sd * 5.946, 0.28), (sd * 5.50, 0.28), (sd * 5.50, -0.10)] if sd > 0 else [(sd * 5.50, -0.10), (sd * 5.50, 0.28), (sd * 5.946, 0.28), (sd * 5.90, 0.16)], 0.075, (2,) if sd > 0 else (1,))
        joints = np.r_[SA, np.arange(SA + rg.uniform(3, 5), a - 1.5, 5.5), a, np.arange(a + 5.6, b - 2.0, 5.6), b, np.arange(b + 5.5, SB - 1.5, 5.5), SB]

        def rubbed(S, X, Y, P): q = np.stack([S * 0.6, Y * 15, np.full(S.shape, sd * 9.0)], -1).reshape(-1, 3); f = np.abs(np.abs(X) - 5.50) < 0.03; r = smooth(0.0, 0.6, vnoise(q, seed) + 0.5 * vnoise(q * np.array([4.7, 2, 1]), seed + 1)).reshape(S.shape) * f; c = CAST * (1 - 0.10 * smooth(0.2, 0.9, fbm(P.reshape(-1, 3) * 0.9, 4, seed + 6).reshape(S.shape)))[..., None]; return lerp(c, np.array([0.16, 0.155, 0.15]), (0.62 * r)[..., None])
        for j, (e0, e1) in enumerate(zip(joints[:-1], joints[1:])):
            sp = []; e0, e1 = e0 + 0.006, e1 - 0.006
            if e1 - e0 > 3 and rg.random() < 0.55: m = rg.uniform(e0 + 0.9, e1 - 0.9); sp = [(sd * 5.50, 0.28, (0, -1), (sd, 0), m, rg.uniform(0.28, 0.75), rg.uniform(0.050, 0.075))]; bars(A, road, *sp[0], seed + 500 + j + sd)
            lo = (lambda x, v=e0: np.full(len(x), v)); hi = (lambda x, v=e1: np.full(len(x), v)); R2 = R.copy()
            if j in (0, len(joints) - 2):               # noses that rise out of the road
                q = np.linspace(e0, e1, max(20, int((e1 - e0) / 0.10))); pts = R2; o, t, n, l = road(q); rise = smooth(0.1, 1.6, q - SA) if j == 0 else smooth(0.1, 1.6, SB - q); H = np.where(pts[None, :, 1] > 0, pts[None, :, 1] - (1 - rise[:, None]) * 0.29, pts[None, :, 1]); V = o[:, None] + l[:, None] * pts[None, :, 0, None] + n[:, None] * H[..., None]; N = l[:, None] * pts[None, :, 2, None] + n[:, None] * pts[None, :, 3, None]; k = len(pts); i = (np.arange(len(q) - 1)[:, None] * k + np.nonzero(pts[1:, 4] == pts[:-1, 4])[0][None]).ravel(); dv = np.r_[0, np.cumsum(np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1])))]; S_ = np.broadcast_to(q[:, None], H.shape)
                A.add(cast(Part(V, N, np.stack(np.broadcast_arrays(q[:, None], dv[None]), -1), np.concatenate([np.stack([i, i + 1, i + k + 1], 1), np.stack([i, i + k + 1, i + k], 1)]), np.broadcast_to(pts[None, :, 5], H.shape)), seed + 600 + sd + j, 0.004, 0.05, 0.15), "W_Steel_Concrete", rubbed(S_, np.broadcast_to(pts[None, :, 0], H.shape), H, V).reshape(-1, 3), flat=True); continue
            extrude(A, road, R2, lo, hi, seed + 600 + sd + j, 0.10, sp, tint=rubbed, chip=0.045, share=0.15)
        A.group = "Rail"; hi_ = np.linspace(SA, SB, 400); ok = hi_[road(hi_)[0][:, 1] > 0.40]; guardrail(A, road, sd, ok[0] + 0.3, ok[-1] - 0.3, seed + 700 + sd)

    # ---- the seats, the paved slopes, the joints ------------------------------------------------------------------------------------------------
    for k, sg in ((0, -1), (1, 1)):
        A.group = "Abutment"; face = -V_ * sg; lat = np.linspace(-EDGE, EDGE, 60); q = cross_at(lat, sg * FRONT); seat = road.p(q, lat, np.full(60, BOT - 0.085)); foot = np.nan_to_num(gr(seat + face * 0.3), nan=-3) - 0.55; wall(A, seat, foot, face, seed + 800 + k, joint=2.98, first=2.98, cracks=4, chip=0.05, tint=CAST, dx=0.09, dy=0.09, u0=seed * 1.9 + k); q2 = cross_at(lat, sg * BACK); back = road.p(q2, lat, np.full(60, BOT - 0.085)); A.add(cast(between(seat - face * 0.004, back, 7, UP), seed + 810 + k, 0.004), "W_Steel_Concrete", CAST * 0.70, dirt=1.8)
        up_ = road.p(q2, lat, np.full(60, SLAB + 0.05)); A.add(cast(between(up_, back, 9, face), seed + 820 + k, 0.004), "W_Steel_Concrete", CAST * 0.55, dirt=1.5)
        for sd in (-1, 1): m = np.linspace(0, 1, 9)[:, None]; e0, e1 = seat[0 if sd < 0 else -1], back[0 if sd < 0 else -1]; l = road(q[:1])[3][0]; wall(A, lerp(e1, e0, m), np.nan_to_num(gr(e0 + l * sd * 0.05), nan=-3) - 0.55, l * sd * (1, 0, 1), seed + 830 + k * 2 + sd, joint=0, cracks=0, ties=False, chip=0.03, tint=CAST, u0=seed + k + sd * 2.2)
        for x in STEMS:                                 # bearings: a steel shoe under each stem, rust down the seat's face
            s = cross_at([x], sg * (FRONT + BACK - 0.12) / 2)[0]; o, t, n, l = (v[0] for v in road(s)); p = o + l * x + n * (BOT - 0.0425); A.add(plate(rect(0.36, 0.30), 0.075, p, l, t, 0.003, 0.012, 0.12), "W_Steel_Paint", (0.16, 0.14, 0.12), 0.55); e = o + l * x + n * (BOT - 0.09); d = np.dot((cross_at([x], sg * FRONT)[0] - s) * t, face); A.rust([e + face * abs(d) + l * r for r in (-0.12, 0.02, 0.13)], 0.9, 0.06, 1.1)
        # Expansion joint: two steel edges proud of the asphalt by their thickness, the gap between them full of dirt.
        A.group = "Edge"; lat = np.linspace(-5.49, 5.49, 90)
        for off, w, col, h in ((-0.055, 0.060, (0.30, 0.28, 0.25), 0.007), (0.055, 0.060, (0.30, 0.28, 0.25), 0.007), (0.0, 0.052, (0.05, 0.045, 0.04), 0.001)): q = cross_at(lat, sg * BACK + off); P = road.p(q, lat, np.full(90, h) + 0.002 * vnoise(np.c_[lat * 1.3, np.full((90, 2), off * 50 + k)], seed)); xx = unit(np.gradient(P, axis=0)); A.add(sweep(flat(w, 0.014, 0.02), path_frames(P, road(q)[2][45])), "W_Steel_Paint", col, 0.5 if w > 0.055 else 0.0, dirt=0.6)
        A.group = "Paving"; toe = 9.0; nu, nv = int(math.ceil((2 * 6.6 / abs(np.dot(road(np.array([mid]))[3][0], U_) or 1)) / 2.44)), 2; sl = float(np.dot(road(np.array([mid]))[1][0], U_) / np.dot(road(np.array([mid]))[1][0], V_)); W = nu * 2.44
        for i in range(nu):
            for j in range(nv):
                d0, d1 = lerp(FRONT + 0.10, toe, j / nv), lerp(FRONT + 0.10, toe, (j + 1) / nv); g = 0.011; m = 26; uu, dd = np.meshgrid(np.linspace(-W / 2 + i * 2.44 + g, -W / 2 + (i + 1) * 2.44 - g, m), np.linspace(d0 - g, d1 + g, m)); P = U_ * (uu + dd * sg * sl)[..., None] + V_ * (dd * sg)[..., None]; sett = rg.normal(0, 0.010) + rg.normal(0, 0.006) * (uu - uu.mean()) + rg.normal(0, 0.006) * (dd - dd.mean()); Y = np.nan_to_num(gr(P), nan=-3.0); Y = 0.55 * Y + 0.45 * (Y[:1] + (Y[-1:] - Y[:1]) * np.linspace(0, 1, m)[:, None]); P[..., 1] = Y + 0.085 + sett; ring = np.r_[P[0], P[1:, -1], P[-1, -2::-1], P[-2:0:-1, 0]]; f = (np.arange(m - 1)[:, None] * m + np.arange(m - 1)).ravel(); dx = np.gradient(P, axis=1); dy = np.gradient(P, axis=0); n = unit(np.cross(dx, dy)); n *= np.sign(n[..., 1:2]); e = np.zeros((m, m)); e[0] = e[-1] = e[:, 0] = e[:, -1] = 1; T = Part(P, n, np.stack([uu + i * 0.37, dd + j * 0.81], -1), np.concatenate([np.stack([f, f + 1, f + m + 1], 1), np.stack([f, f + m + 1, f + m], 1)]), e); k2 = len(ring); r2 = np.concatenate([ring, ring - UP * 0.30]); i2 = np.arange(k2); j2 = (i2 + 1) % k2; cen = P.mean((0, 1)); rn = unit((ring - cen) * (1, 0, 1)); sk = Part(r2, np.concatenate([rn, rn]), np.concatenate([ring[:, [0, 2]], ring[:, [0, 2]] + 0.3]), np.concatenate([np.stack([i2, j2, j2 + k2], 1), np.stack([i2, j2 + k2, i2 + k2], 1)]), np.r_[np.ones(k2), np.zeros(k2)]); w = fbm(P.reshape(-1, 3) * np.array([0.8, 0.2, 0.8]), 4, seed + 9).reshape(m, m); wash = smooth(0.15, 0.8, w + 0.4 * smooth(FRONT - 1.5, FRONT, dd)); c = lerp(np.broadcast_to(CAST * 0.98 * (1 + rg.normal(0, 0.03)), (m, m, 3)), np.array([0.50, 0.46, 0.39]), (0.55 * wash)[..., None]); A.add(cast(join([T, sk]), seed + 900 + i * 3 + j + k * 50, 0.005, 0.03, 0.12), "W_Steel_Concrete", np.concatenate([c.reshape(-1, 3), np.broadcast_to(CAST * 0.7, (2 * k2, 3))]), dirt=1.3, flat=True)
                if rg.random() < 0.45:
                    c0 = rg.uniform(0.2, 2.2); Yf = lambda x, y, off=0.0, d0=d0, i=i: (lambda u, d: (lambda B: (B + UP * (np.nan_to_num(gr(B), nan=-3.0) + 0.089 + sett.mean() + off)[:, None], np.tile(UP, (len(B), 1))))(U_ * (u + d * sg * sl)[:, None] + V_ * (d * sg)[:, None]))(np.atleast_1d(-W / 2 + i * 2.44 + np.asarray(x, float)), np.atleast_1d(d0 - np.asarray(y, float)))
                    crack(A, Yf, c0, 0.03, rg.uniform(-0.5, 0.5), 1.9, int(rg.integers(1 << 30)), 0.006, 1) if False else None
    return A, G, org


if __name__ == "__main__":
    for tag in SITES:
        if len(sys.argv) > 1 and tag.lower() not in sys.argv[1:]: continue
        A, G, org = overpass(tag); X, Z = np.meshgrid(np.linspace(-56, 56, 113), np.linspace(-56, 56, 113)); Y = np.nan_to_num(G(X + org[0], Z + org[2]), nan=-0.3); g = np.stack([X, Y, Z], -1).reshape(-1, 3); i = (np.arange(112)[:, None] * 113 + np.arange(112)).ravel(); rd = Road(SITES[tag]["path"], SITES[tag]["fix"], org); q = np.linspace(SITES[tag]["s"][0] - 6, SITES[tag]["s"][1] + 6, 60); o, t, n, l = rd(q); rib = np.stack([o - l * 5.5 - n * 0.02, o + l * 5.5 - n * 0.02], 1).reshape(-1, 3); j = np.arange(59) * 2          # the ground and the road itself throw shade as well
        A.finish(ground=(np.concatenate([g, rib]), np.concatenate([np.stack([i, i + 113, i + 1], 1), np.stack([i + 1, i + 113, i + 114], 1), len(g) + np.stack([j, j + 1, j + 3], 1), len(g) + np.stack([j, j + 3, j + 2], 1)])), samples=24, ao=(0.25, 3.0), level=lambda x, z: G(x + org[0], z + org[2])); print("origin", org.tolist())
