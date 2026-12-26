"""The vertical loop's steelwork: python steel_loop.py [ropes | parts, as Guys]. Writes SM_Loop_<part>.glb (all of them, or the parts named), all parts with one origin,
the point on the ground under the loop's centre (ORIGIN below, printed at the end and kept in placements.json), axes as the world's; ropes: only their table.

What carries what: two plate girders beside the deck with the kerb rails on them, floor beams between them under the grating (which is not
drawn here), outside each girder a bent pipe chord tied to it by a truss, frames across from chord to chord, posts to the ground where the
loop is low, thrust blocks where the chords run into the earth, two lattice masts that hold the upright quarters, and guys. Where the asphalt ends at
the grating's first bar a chequered steel plate covers the joint (Ends)."""
import json, math, os, sys
import numpy as np
from steel_kit import *
import steel_track, steel_ground

P = steel_track.build()["Stunt"]; S0, S1 = 688.43, 783.25; at = lambda s: steel_track.at(P, s)
WHITE, YELLOW, GALV, OLD = (0.90, 0.885, 0.82), (0.84, 0.56, 0.10), (1, 1, 1), (0.80, 0.79, 0.76)
_o, _t, _, _l = at(S0 - 0.6); FWD = unit(_t * (1, 0, 1)); RIGHT = unit(_l * (1, 0, 1)); _a = at(S0)[0]; ORIGIN = np.round(_a + RIGHT * 8.75, 2) * (1, 0, 1); _G = steel_ground.around(ORIGIN[0], ORIGIN[2], 60)
ground = lambda p: float(_G(p[0] + ORIGIN[0], p[2] + ORIGIN[2])); place = lambda u, w, y=0.0: (_a - ORIGIN) * (1, 0, 1) + FWD * u + RIGHT * w + UP * y


def fr(s): o, t, n, l = at(s); return o - ORIGIN, t, n, l


def pt(s, lat, h): o, t, n, l = fr(s); return o + l * lat + n * h


def follow(s0, s1, lat, h, step):
    """Sweep frames along the road at an offset, x to the left so that x cross y runs forward."""
    q = np.linspace(s0, s1, max(2, int(math.ceil((s1 - s0) / step)) + 1)); A = [fr(s) for s in q]; O = np.array([o + l * lat + n * h for o, t, n, l in A]); return O, np.array([-a[3] for a in A]), np.array([a[2] for a in A]), np.r_[0, np.cumsum(np.linalg.norm(np.diff(O, axis=0), axis=1))]


def root(f, a, b):
    fa = f(a)
    for _ in range(50):
        m = (a + b) / 2
        if (f(m) > 0) == (fa > 0): a = m
        else: b = m
    return (a + b) / 2


# The grating runs over the frames whose normal has left the vertical by 16 degrees (WorldBuilder.IsGrating); below it, a cast ramp.
_f = [i for i in range(len(P["s"])) if S0 <= P["s"][i] <= S1 and P["n"][i][1] <= 0.96]; SA, SB = float(P["s"][_f[0]]), float(P["s"][_f[-1]])
N = int(round((SB - SA) / 1.25 / 2)) * 2; ST = np.linspace(SA, SB, N + 1); PITCH = ST[1] - ST[0]
JOINT = [SA + 0.05] + [SA + (4 * j + 2.5) * PITCH for j in range(N // 4)] + [SB - 0.05]; GL, RL, RH, RR = 5.65, 6.05, -1.60, 0.162      # girder and chord: offset from the middle, depth, radius
A = Asset("SM_Loop", 7); SIDES = (-1, 1); NAME = {-1: "RingL", 1: "RingR"}


def bolt_row(o, d, n, count, gap, dia, nut=False, **k): A.bolts(np.asarray(o) + np.asarray(d) * ((np.arange(count) - (count - 1) / 2) * gap)[:, None], n, dia, "W_Steel_Galv", OLD, nut=nut, **k)


def member(a, b, r, ta, tb, seg=12, tint=WHITE, wear=0.0, step=0.35):
    """A pipe between two nodes, cut short of both, its ends closed."""
    a, b = np.asarray(a, float), np.asarray(b, float); d = unit(b - a); A.add(tube(a + d * ta, b - d * tb, r, seg, step, True), "W_Steel_Paint", tint, wear)


def gusset(node, x, y, poly, t=0.012, weld_at=None, wear=0.03): A.add(plate(poly, t, node, x, y, sub=0.12), "W_Steel_Paint", WHITE, wear)


# ---- girders, kerbs, chords ---------------------------------------------------------------------------------------------------------
def kerb_paint(p, inner, seed):
    """Yellow, worn: rubber smeared along the inner face, primer and steel where wheels have scraped, the sun's bleaching on top."""
    s = p.uv[:, 0]; y = p.uv[:, 1]; q = np.stack([s * 0.55, y * 14, np.full_like(s, seed)], 1); f = (np.sum(p.n * inner, 1) > 0.5); rub = smooth(0.12, 0.62, vnoise(q, seed) + 0.45 * vnoise(q * np.array([5.1, 2.3, 1]), seed + 1)) * f; bare = smooth(0.38, 0.72, vnoise(q * np.array([2.2, 1.7, 1]) + 40, seed + 2) + 0.4 * vnoise(q * np.array([14.0, 4, 1]), seed + 3)) * (0.35 + 0.65 * f)
    c = np.tile(YELLOW, (len(s), 1)); c = lerp(c, np.array([0.80, 0.78, 0.70]), (0.55 * bare)[:, None]); c = lerp(c, np.array([0.035, 0.034, 0.033]), (0.80 * rub)[:, None]); return c, 0.55 * bare


for side in SIDES:
    A.group = NAME[side]
    for j, (a, b) in enumerate(zip(JOINT[:-1], JOINT[1:])):
        g = 0.004 if 0 < j else 0.0; A.add(sweep(isection(0.70, 0.30, 0.012, 0.020, 0.05), follow(a + g, b - g, side * GL, -0.37, 0.055)), "W_Steel_Paint", WHITE, 0.0)
        fk = follow(a + g, b - g, side * 5.62, 0.10, 0.09); k = sweep(rhs(0.20, 0.20, 0.014, 0.04), fk); inner = np.array([fr(s)[3] * -side for s in np.linspace(a, b, 2)]).mean(0); lat = np.repeat(fk[1][:, None], len(rhs(0.20, 0.20, 0.014, 0.04)[0]), 1).reshape(-1, 3); lat = np.concatenate([lat, np.zeros((len(k.v) - len(lat), 3))]); c, w = kerb_paint(k, lat * side, 50 + j * 2 + (side > 0)); A.add(k, "W_Steel_Paint", c, w)
        if j: o, t, n, l = fr(a); A.add(plate(rect(0.176, 0.176), 0.12, o + l * side * 5.62 + n * 0.10, l, n, 0.004, 0), "W_Steel_Galv", OLD, 0.4)
    # Packing plates between girder and kerb, two bolts each on the outside.
    for i in range(1, N):
        o, t, n, l = fr(ST[i]); c = o + l * side * 5.655 - n * 0.010; A.add(plate(rect(0.27, 0.13), 0.018, c, l, t, 0.001, 0.008), "W_Steel_Paint", WHITE, 0.15); A.bolts([c + l * side * 0.095 + t * q + n * 0.009 for q in (-0.035, 0.035)], n, 0.016, "W_Steel_Galv", OLD, bleed=0.30, wear=0.25, length=0.35)
    # Web stiffeners, a tab for each floor beam.
    for i in range(1, N):
        o, t, n, l = fr(ST[i]); L = l * side
        for q, dq in ((1, 0.126), (-1, 0.126)): c = o + L * (GL + q * (0.006 + dq / 2)) - n * 0.37; A.add(plate([(-dq / 2, -0.33), (dq / 2, -0.33), (dq / 2, 0.33), (-dq / 2, 0.33)], 0.010, c, L, n, 0.0015, 0.01, 0.12), "W_Steel_Paint", WHITE, 0.02)
        for q in (-1, 1): e = o + L * (GL + q * 0.007) - n * np.linspace(-0.04, -0.70, 12)[::-1, None] * -1; A.add(weld(e, L * q, t, 0.006, i), "W_Steel_Paint", WHITE, 0.10); A.add(weld(e, L * q, -t, 0.006, i + 7), "W_Steel_Paint", WHITE, 0.10)
    # Splices: plates on both sides of the web and under the flanges.
    for s in JOINT[1:-1]:
        o, t, n, l = fr(s); L = l * side
        for q in (-1, 1):
            c = o + L * (GL + q * 0.012) - n * 0.37; A.add(plate(rect(0.44, 0.52), 0.012, c, t, n, 0.0015, 0.012, 0.13), "W_Steel_Paint", WHITE, 0.05); O = [c + t * x + n * y + L * q * 0.006 for x in (-0.165, -0.085, 0.085, 0.165) for y in np.linspace(-0.21, 0.21, 6)]; A.bolts(O, L * q, 0.022, "W_Steel_Galv", OLD, nut=q < 0, bleed=0.45, wear=0.25, length=0.45)
        c = o + L * GL - n * 0.727; A.add(plate(rect(0.60, 0.28), 0.014, c, t, l, 0.0015, 0.012, 0.15), "W_Steel_Paint", WHITE, 0.05); O = [c + t * x + l * y - n * 0.007 for x in (-0.25, -0.17, -0.09, 0.09, 0.17, 0.25) for y in (-0.095, 0.095)]; A.bolts(O, -n, 0.022, "W_Steel_Galv", OLD, bleed=0.45, wear=0.25, length=0.45)


# ---- the pipe chords and the truss that ties them to the girders ------------------------------------------------------------------------
IN = {}
for side in SIDES:
    f = lambda s: pt(s, side * RL, RH)[1] - ground(pt(s, side * RL, RH)) - 0.42; IN[side] = root(f, S0 + 2, S0 + 15), root(f, S1 - 15, S1 - 2)
for side in SIDES:
    A.group = NAME[side]; a0, b0 = IN[side]; cut = [a0 - 0.25] + [s for s in JOINT[1:-1] if a0 + 1.2 < s < b0 - 1.2] + [b0 + 0.25]
    for a, b in zip(cut[:-1], cut[1:]): A.add(sweep(circle(RR, 30), follow(a, b, side * RL, RH, 0.14)), "W_Steel_Paint", WHITE, 0.0)
    for s in cut[1:-1]:
        o, t, n, l = fr(s); c = pt(s, side * RL, RH); t = unit(pt(s + 0.05, side * RL, RH) - pt(s - 0.05, side * RL, RH)); x = unit(l - t * l.dot(t)); y = np.cross(t, x)
        for q in (-1, 1):
            z = t * q; A.add(lathe([(RR, 0.055), (RR + 0.012, 0.0375), (RR + 0.012, 0.0375), (0.246, 0.0375), (0.250, 0.0335), (0.250, 0.0335), (0.250, 0.0015)], 36).moved(c, x, np.cross(z, x), z), "W_Steel_Paint", WHITE, 0.06); th = np.arange(16) * np.pi / 8 + 0.1; O = c + (np.cos(th)[:, None] * x + np.sin(th)[:, None] * y) * 0.207 + z * 0.0375; A.bolts(O, z, 0.024, "W_Steel_Galv", OLD, nut=q < 0, bleed=0.60, wear=0.30, length=0.7)
        A.rust(c + (np.cos(th)[:, None] * x + np.sin(th)[:, None] * y) * 0.250, A.rng.uniform(0.2, 0.9), 0.035, 0.9)
    for i in range(1, N):
        s = ST[i]; o, t, n, l = fr(s); L = l * side; G = o + L * GL - n * 0.72; R = o + L * RL + n * RH; low = not a0 + 0.35 < s < b0 - 0.35; yy = unit(G - R); X = unit(t - yy * t.dot(yy)); zz = np.cross(X, yy)
        if i % 2:
            if low: continue
            gusset(R, X, yy, [(-0.27, 0.12), (0.27, 0.12), (0.25, 0.24), (0.13, 0.40), (-0.13, 0.40), (-0.25, 0.24)]); e = R + X * np.linspace(-0.26, 0.26, 14)[:, None] + yy * 0.160
            for q in (-1, 1): A.add(weld(e + zz * q * 0.006, zz * q, yy, 0.007, i), "W_Steel_Paint", WHITE, 0.12)
            A.rust(R + X * np.linspace(-0.25, 0.25, 6)[:, None] + yy * 0.165, 0.32, 0.018, 0.45); member(R, G, 0.0445, 0.24, 0.10); gusset(G, X, yy, [(-0.10, -0.02), (-0.10, -0.24), (0.10, -0.24), (0.10, -0.02)]); c = G - n * 0.008; A.add(plate(rect(0.30, 0.20), 0.016, c, t, l, 0.002, 0.01), "W_Steel_Paint", WHITE, 0.06); A.bolts([c + t * x + l * y - n * 0.008 for x in (-0.12, 0.12) for y in (-0.07, 0.07)], -n, 0.020, "W_Steel_Galv", OLD, bleed=0.5, wear=0.3)
        else:
            if not any(0 < k < N and a0 + 0.35 < ST[k] < b0 - 0.35 for k in (i - 1, i + 1)): continue
            gusset(G, X, yy, [(-0.33, -0.02), (-0.25, -0.24), (0.25, -0.24), (0.33, -0.02)]); c = G - n * 0.009; A.add(plate(rect(0.74, 0.22), 0.018, c, t, l, 0.002, 0.012, 0.12), "W_Steel_Paint", WHITE, 0.06); A.bolts([c + t * x + l * y - n * 0.009 for x in (-0.32, -0.20, -0.08, 0.08, 0.20, 0.32) for y in (-0.075, 0.075)], -n, 0.020, "W_Steel_Galv", OLD, bleed=0.5, wear=0.3); A.rust(G + X * np.linspace(-0.28, 0.28, 5)[:, None] - yy * 0.02, 0.35, 0.02, 0.4)
            for k in (i - 1, i + 1):
                if 0 < k < N and a0 + 0.35 < ST[k] < b0 - 0.35: member(G, pt(ST[k], side * RL, RH), 0.057, 0.16, 0.30)


# ---- the floor: beams, stringers, rods; the frames between the chords -------------------------------------------------------------------
A.group = "Floor"
for i in range(1, N):
    o, t, n, l = fr(ST[i]); big = i % 2 == 0; d, b = (0.310, 0.165) if big else (0.200, 0.100); c = o - n * (0.085 + d / 2); prof = isection(d, b, 0.0066 if big else 0.0056, 0.0112 if big else 0.0085, 0.11 if big else None); m = 30; O = c + l * np.linspace(-5.62, 5.62, m + 1)[:, None]
    A.add(sweep(prof, (O, np.tile(np.cross(n, l), (m + 1, 1)), np.tile(n, (m + 1, 1)), np.linspace(0, 11.24, m + 1))), "W_Steel_Paint", WHITE, 0.02)
    for q in (-1, 1):
        for k in (-1, 1): e = c + l * q * 5.60 + t * k * 0.0045; A.add(beam(angle(0.080, 0.009), e - n * (d / 2 - 0.035), e + n * (d / 2 - 0.035), step=0.1, xdir=-l * q), "W_Steel_Paint", WHITE, 0.06); hs = np.linspace(-(d / 2 - 0.07), d / 2 - 0.07, 3 if big else 2); A.bolts([e + n * h - l * q * 0.045 + t * k * 0.009 for h in hs], t * k, 0.020, "W_Steel_Galv", OLD, nut=k < 0, bleed=0.45, wear=0.3, length=0.25)
for i in range(1, N - 1):
    a, b = fr(ST[i]), fr(ST[i + 1])
    for lat in (-2.75, 2.75): p0 = a[0] + a[3] * lat - a[2] * 0.165 + a[1] * 0.012; p1 = b[0] + b[3] * lat - b[2] * 0.165 - b[1] * 0.012; A.add(beam(channel(0.150, 0.055, 0.006, 0.010, 0.05), p0, p1, a[2] + b[2], 0.21), "W_Steel_Paint", WHITE, 0.03)


RODS = []                                # the braces as lines for the level (built.py ropes), in the form of LINES below, and after that the way out of the loop where they are


def rod(a, b, r, tint=WHITE, clevis=True):
    """A brace of round bar with a clevis at each end and a turnbuckle near one."""
    a, b = np.asarray(a, float), np.asarray(b, float); d = unit(b - a); L = np.linalg.norm(b - a); A.add(tube(a, b, r, 8, 0.4), "W_Steel_Rod", tint, 0.06); RODS.append([*(a + ORIGIN).tolist(), *(b + ORIGIN).tolist(), 0.0, r, *(-fr(min(ST, key=lambda s: np.linalg.norm(pt(s, 0, 0) - (a + b) / 2)))[2]).tolist()]); c = a + d * min(1.4, L * 0.25); x = unit(np.cross(d, UP if abs(d[1]) < 0.9 else (1, 0, 0))); y = np.cross(d, x)
    for q in (-1, 1): A.add(beam(flat(0.016, 0.030), c - d * 0.17 + x * q * (r + 0.014), c + d * 0.17 + x * q * (r + 0.014), up=y, step=0.12), "W_Steel_Galv", OLD, 0.12)
    for q in (-1, 1): A.add(tube(c + d * q * 0.13, c + d * q * 0.19, r + 0.022, 6, 0.1, True), "W_Steel_Galv", OLD, 0.12)
    if clevis:
        for e, q in ((a, 1), (b, -1)):
            for k in (-1, 1): A.add(plate([(-0.03, -0.026), (0.10, -0.018), (0.10, 0.018), (-0.03, 0.026)], 0.010, e + y * k * 0.013, d * q, x, 0.0015, 0.006), "W_Steel_Galv", OLD, 0.10)
            A.bolts([e + y * 0.018], y, 0.020, "W_Steel_Galv", OLD, bleed=0.5, wear=0.3); A.bolts([e - y * 0.018], -y, 0.020, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.3)


for i in range(2, N - 3, 4):
    for q in (-1, 1): p, r_ = pt(ST[i], q * 5.52, -0.45), pt(ST[i + 4], -q * 5.52, -0.45); rod(p, r_, 0.014)
CROSS = [i for i in range(1, N, 4) if max(IN[-1][0], IN[1][0]) + 0.4 < ST[i] < min(IN[-1][1], IN[1][1]) - 0.4]
for i in CROSS:
    o, t, n, l = fr(ST[i]); L, R = o - l * RL + n * RH, o + l * RL + n * RH; M = o - n * 0.40; member(L, R, 0.084, RR + 0.02, RR + 0.02, 18); gusset(M, l, n, [(-0.34, 0.105), (-0.34, 0.04), (-0.16, -0.12), (0.16, -0.12), (0.34, 0.04), (0.34, 0.105)]); A.rust(M + l * np.linspace(-0.3, 0.3, 5)[:, None] - n * 0.05, 0.4, 0.02, 0.5)
    for q, c in ((-1, L), (1, R)):
        d = unit(M - c); member(c, M, 0.057, 0.40, 0.24); gusset(c, -l * q, n, [(0.13, -0.10), (0.42, -0.10), (0.56, 0.02), (0.52, 0.20), (0.30, 0.17), (0.12, 0.12)]); e = c - l * q * 0.158 + n * np.linspace(-0.08, 0.10, 6)[:, None]
        for k in (-1, 1): A.add(weld(e + t * k * 0.006, t * k, -l * q, 0.007, i), "W_Steel_Paint", WHITE, 0.12)
        A.rust(c - l * q * 0.17 + n * np.linspace(-0.08, 0.1, 3)[:, None], 0.4, 0.025, 0.6)
for a, b in zip(CROSS[:-1], CROSS[1:]):
    for q in (-1, 1): p, r_ = pt(ST[a], q * (RL - 0.36), RH + 0.03), pt(ST[b], -q * (RL - 0.36), RH + 0.03); rod(p, r_, 0.014)


# ---- concrete ---------------------------------------------------------------------------------------------------------------------------
def foot(c, w, d, top, seed, x=RIGHT, deep=0.5, tint=(0.97, 0.96, 0.93), group="Ground"):
    """A block of concrete with its top this high over the ground at c."""
    A.group = group; g = ground(c); z = np.cross(x, UP); q = cast(plate(rect(w, d), top + deep, np.array([c[0], g + (top - deep) / 2, c[2]]), x, -z, 0.018, 0.04, 0.12), seed, 0.004, 0.045, 0.16); A.add(q, "W_Steel_Concrete", tint, dirt=1.3); return g + top


def base(c, y, w, seed, x=RIGHT, n=4, d=0.024, t=0.030):
    """Grout, a base plate and its anchor bolts; the column's foot at c, the concrete at height y."""
    z = np.cross(x, UP); A.add(cast(plate([(p[0] * 1.08, p[1] * 1.08) for p in rect(w, w)], 0.035, (c[0], y + 0.015, c[2]), x, -z, 0.006, 0.02, 0.08), seed, 0.003), "W_Steel_Concrete", (0.86, 0.85, 0.82)); A.add(plate(rect(w, w), t, (c[0], y + 0.032 + t / 2, c[2]), x, -z, 0.003, 0.012, 0.08), "W_Steel_Paint", WHITE, 0.18)
    e = w / 2 - 0.055; k = [(a, b) for a in (-1, 1) for b in (-1, 1)] + ([(0, -1), (0, 1), (-1, 0), (1, 0)] if n == 8 else []); O = [np.array([c[0], y + 0.032 + t, c[2]]) + x * a * e + z * b * e for a, b in k]; A.bolts(O, UP, d, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.45); A.rust(np.array(O) + (0, -t, 0), 0.8, 0.03, 0.5); return y + 0.032 + t


def ramp(end):
    """The cast wedge under the asphalt between the plain and the grating, its kerbs, and the wall the girders stand against."""
    A.group = "Ground"; a, b = (S0 - 0.4, SA - 0.02) if end == 0 else (SB + 0.02, S1 + 0.4); q = np.linspace(a, b, 40); F_ = [fr(s) for s in q]; seed = 300 + end
    for side in SIDES:
        rise = smooth(0.0, 1.5, (q - a) if end == 0 else (b - q)); rows = [(5.50, lambda r: -0.10), (5.50, lambda r: 0.188 * r - 0.012), (5.512, lambda r: 0.20 * r - 0.012), (5.60, lambda r: 0.20 * r - 0.012), (5.70, lambda r: 0.20 * r - 0.012), (5.788, lambda r: 0.20 * r - 0.012), (5.80, lambda r: 0.188 * r - 0.012)]; V = np.array([[o + l * side * lat + n * h(r) for lat, h in rows] for (o, t, n, l), r in zip(F_, rise)]); lo = V[:, -1].copy(); G = np.array([ground(p) for p in lo]) - 0.45; down = [lo + (np.stack([lo[:, 0], G, lo[:, 2]], 1) - lo) * f for f in np.linspace(0, 1, 9)[1:]]; V = np.concatenate([V, np.stack(down, 1)], 1); m = V.shape[1]; k = len(q)
        nrm = np.zeros_like(V); L = np.array([f[3] * side for f in F_]); U_ = np.array([f[2] for f in F_]); nrm[:, 0:2] = -L[:, None]; nrm[:, 2:6] = U_[:, None]; nrm[:, 6:] = unit(L * (1, 0, 1))[:, None]; run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V[0], axis=0), axis=1))]; uv = np.stack(np.broadcast_arrays((q - a)[:, None], run[None]), -1); idx = (np.arange(k - 1)[:, None] * m + np.arange(m - 1)[None]).ravel(); e = np.zeros((k, m)); e[:, 1:3] = 1; e[:, 5:7] = 1; pr = Part(V, nrm, uv, np.concatenate([np.stack([idx, idx + 1, idx + m + 1], 1), np.stack([idx, idx + m + 1, idx + m], 1)]), e); kerb = Part(pr.v, pr.n, pr.uv, pr.f[(pr.f % m).max(1) <= 5], pr.e); face = Part(pr.v, pr.n, pr.uv * (1, 1) + (seed * 1.7 + side, 0) - (0, run[6]), pr.f[(pr.f % m).max(1) > 5], pr.e)
        c = lerp(np.array(YELLOW) * 1.1, np.array([0.88, 0.87, 0.84]), smooth(-0.35, 0.35, fbm(kerb.v * np.array([3, 3, 3.0]), 4, seed))[:, None]); A.add(cast(subdivide(kerb, 0.12), seed + side, 0.004, 0.05, 0.14), "W_Steel_Concrete", np.array([0.95, 0.94, 0.91]), dirt=1.2); A.add(cast(subdivide(face, 0.2), seed + side + 5, 0.004), "W_Steel_ConcreteStain", (0.96, 0.95, 0.93), dirt=1.1)
    # The wall under the asphalt's end: a shelf for the girders, stained by what runs through the grating.
    s = b if end == 0 else a; o, t, n, l = fr(s); T_ = unit(t * (1, 0, 1)) * (1 if end == 0 else -1); nx, ny = 96, 14; X, Y = np.meshgrid(np.linspace(-5.80, 5.80, nx + 1), np.linspace(0, 1, ny + 1)); top = np.array([o + l * x - n * 0.035 for x in X[0]]); g = min(ground(p) for p in top[::8]) - 0.45; V = top[None] + (np.stack([top[:, 0], np.full(nx + 1, g), top[:, 2]], 1) - top)[None] * Y[..., None]; idx = (np.arange(ny)[:, None] * (nx + 1) + np.arange(nx)).ravel(); k = nx + 1
    A.add(cast(Part(V, np.broadcast_to(T_, V.shape), np.stack([X + 5.8 + seed, (top[None, :, 1] - V[..., 1])], -1), np.concatenate([np.stack([idx, idx + 1, idx + k + 1], 1), np.stack([idx, idx + k + 1, idx + k], 1)])), seed + 9, 0.004), "W_Steel_ConcreteStain", (0.93, 0.92, 0.89), dirt=1.2)
    for side in SIDES:                         # end plates and anchor bolts of the girders
        c = pt(s + (0.03 if end == 0 else -0.03), side * GL, -0.40); A.add(plate(rect(0.40, 0.86), 0.028, c, l * (1 if end == 0 else -1), n, 0.003, 0.012, 0.1), "W_Steel_Paint", WHITE, 0.15); A.bolts([c + l * x + n * y + t * (0.014 if end == 0 else -0.014) for x in (-0.165, 0.165) for y in (-0.36, -0.13, 0.11, 0.34)], t * (1 if end == 0 else -1), 0.030, "W_Steel_Galv", OLD, nut=True, bleed=0.8, wear=0.45, length=0.6)


for end in (0, 1): ramp(end)
for side in SIDES:                             # thrust blocks: the face square to the chord, twelve anchor bolts round a collar
    for end in (0, 1):
        A.group = "Ground"; s = IN[side][end]; c = pt(s, side * RL, RH); t = unit(pt(s + 0.1, side * RL, RH) - pt(s - 0.1, side * RL, RH)) * (1 if end == 0 else -1); l = unit(np.cross(t, UP)); up = np.cross(l, t); h = unit(t * (1, 0, 1)); y0 = ground(c); g = y0 - 0.55; f = c + t * 0.02; W2 = 0.52; A_ = f + up * 0.40; B_ = f - up * ((f[1] - g) / up[1]); q = lambda p: ((p - c).dot(h), p[1]); a_ = q(A_); poly = [q(B_), a_, (a_[0] - 0.75, a_[1]), (a_[0] - 0.95, a_[1] - 0.12), (a_[0] - 0.95, g)]
        o = np.array([c[0], 0, c[2]]); A.add(cast(plate(poly, 2 * W2, o, h, UP, 0.02, 0.05, 0.13), 330 + end * 2 + side, 0.004, 0.05, 0.16), "W_Steel_Concrete", (0.96, 0.95, 0.92), dirt=1.3)
        x = l; y = np.cross(t, x); A.add(lathe([(RR, 0.075), (RR + 0.014, 0.060), (RR + 0.014, 0.060), (0.285, 0.060), (0.290, 0.055), (0.290, 0.055), (0.290, 0.020), (0.290, 0.020), (0.320, 0.012), (0.345, 0.0)], 40).moved(c, x, y, t), "W_Steel_Paint", WHITE, 0.22); th = np.arange(12) * np.pi / 6; O = c + (np.cos(th)[:, None] * x + np.sin(th)[:, None] * y) * 0.240 + t * 0.060; A.bolts(O, t, 0.030, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.5); A.rust(O - t * 0.04, 0.9, 0.035, 0.7)

# Posts where the chords are low, as before: every five metres while the deck still faces up.
for side in SIDES:
    last = -9
    for i in range(1, N, 4):
        s = ST[i]; c = pt(s, side * RL, RH); up = fr(s)[2][1]; h = c[1] - ground(c)
        if not (IN[side][0] + 1.0 < s < IN[side][1] - 1.0 and up > 0.28 and 0.9 < h < 9.2): continue
        A.group = "Ground"; seed = 350 + i + side; y = base(c, foot(c, 0.95, 0.95, 0.16, seed), 0.50, seed, n=8 if h > 3 else 4); t = unit(pt(s + 0.1, side * RL, RH) - pt(s - 0.1, side * RL, RH)); hh = unit(t * (1, 0, 1)); r = 0.1095; a, b = np.array([c[0], y, c[2]]), c - UP * (RR * 0.6 / max(up, 0.3)); A.add(tube(a, b, r, 22, 0.12), "W_Steel_Paint", WHITE, 0.0)
        for k in range(4): d = np.array([math.cos(k * math.pi / 2 + 0.785), 0, math.sin(k * math.pi / 2 + 0.785)]); d = hh * d[0] + np.cross(hh, UP) * d[2]; A.add(plate([(0, 0), (0.12, 0), (0.12, 0.03), (0.02, 0.20), (0, 0.20)], 0.012, a + d * r, d, UP), "W_Steel_Paint", WHITE, 0.08)
        top = c - UP * 0.10; A.add(plate([(-0.26, 0.06), (0.26, 0.06), (0.14, -0.36), (-0.14, -0.36)], 0.016, top, hh, UP, sub=0.1), "W_Steel_Paint", WHITE, 0.06); A.rust(top + hh * np.linspace(-0.2, 0.2, 5)[:, None] - UP * 0.05, 0.5, 0.03, 0.9); A.rust(a + np.array([[r * math.cos(q), 0.10, r * math.sin(q)] for q in np.arange(8) * 0.785]), 0.4, 0.05, 0.25)
        if h > 2.0 and side == 1: rod(np.array([c[0], y + 0.45, c[2]]) - RIGHT * 0.13, pt(s, -RL, RH) + RIGHT * 0.10 - UP * 0.35, 0.016)
        if h > 2.0 and side == -1: rod(np.array([c[0], y + 0.45, c[2]]) + RIGHT * 0.13, pt(s, RL, RH) - RIGHT * 0.10 - UP * 0.35, 0.016)


# ---- the masts ---------------------------------------------------------------------------------------------------------------------------
def on_chord(side, y, quarter):
    """The chord's point at a height, on the way up (0) or down (1)."""
    f = lambda s: pt(s, side * RL, RH)[1] - y; return pt(root(f, *((S0 + 4, 733.0) if quarter == 0 else (738.0, S1 - 4))), side * RL, RH)


def mast(tag, u, w, out, quarter, top=24.6):
    """A square lattice mast of angles, 2.2 m wide at the foot and 1.3 m at the head, bolted at every joint."""
    A.group = tag; C = place(u, w); g = max(ground(C + FWD * a + RIGHT * b) for a in (-1.1, 1.1) for b in (-1.1, 1.1)); y0 = g + 0.30; H = top - y0; half = lambda y: lerp(1.10, 0.65, np.clip((y - y0) / H, 0, 1)); corner = lambda a, b, y: C + FWD * a * half(y) + RIGHT * b * half(y) + UP * y; ys = [y0 + 0.09]
    while ys[-1] < top - 1.2: ys.append(ys[-1] + 1.72 * half(ys[-1]) + 0.30)
    ys = np.array(ys); ys = ys[0] + (ys - ys[0]) * (top - ys[0]) / (ys[-1] - ys[0]); sc = 0.0
    for a in (-1, 1):
        for b in (-1, 1):
            seed = 400 + a * 2 + b + int(u); foot(C + (FWD * a + RIGHT * b) * 1.10, 0.80, 0.80, 0.22 + g - ground(C + (FWD * a + RIGHT * b) * 1.10), seed, group=tag); A.group = tag; y = base(C + (FWD * a + RIGHT * b) * 1.075, g + 0.22, 0.34, seed, t=0.026)
            cuts = [y, ys[4], ys[8], top + 0.02]
            for k in range(3): p0, p1 = corner(a, b, cuts[k]), corner(a, b, cuts[k + 1]); d = unit(p1 - p0); x = -FWD * a; pf = path_frames(p0 + (p1 - p0) * np.linspace(0, 1, 24)[:, None], xdir=x); pr = angle(0.127, 0.012, 0.045); yy = pf[2][0]; pr = pr if yy.dot(-RIGHT * b) > 0 else (pr[0] * (1, -1), pr[1] * (1, -1), pr[2], pr[3]); A.add(sweep(pr, pf), "W_Steel_Paint", WHITE, 0.0)
            for yc in cuts[1:3]:                # splice angles, eight bolts a side
                for ax, nn in ((FWD * a, RIGHT * b), (RIGHT * b, FWD * a)): c = corner(a, b, yc) - ax * 0.068 + nn * 0.005; A.add(plate(rect(0.108, 0.50), 0.010, c, np.cross(UP, nn), UP, sub=0.12), "W_Steel_Paint", WHITE, 0.05); A.bolts([c + UP * h + ax * q + nn * 0.005 for h in (-0.20, -0.12, -0.05, 0.05, 0.12, 0.20) for q in (-0.026, 0.026)], nn, 0.018, "W_Steel_Galv", OLD, bleed=0.45, wear=0.25)
    faces = ((FWD, RIGHT), (-FWD, -RIGHT), (RIGHT, -FWD), (-RIGHT, FWD))
    for k in range(len(ys) - 1):
        for nn, ax in faces:                     # nn out of the face, ax along it
            q = lambda s_, y: C + nn * half(y) + ax * s_ * (half(y) - 0.075) + UP * y; a0, a1, b0, b1 = q(-1, ys[k]), q(1, ys[k]), q(-1, ys[k + 1]), q(1, ys[k + 1]); pr = angle(0.064, 0.0065, None)
            if k: A.add(beam(pr, a0 - nn * 0.013, a1 - nn * 0.013, UP, 0.25, xdir=UP), "W_Steel_Paint", WHITE, 0.0)
            for p0, p1, off in ((a0, b1, 0.006), (b0, a1, -0.020)): d = unit(p1 - p0); x = np.cross(nn, d); A.add(beam(pr, p0 + nn * off + d * 0.04, p1 + nn * off - d * 0.04, step=0.25, xdir=x if off > 0 else -x), "W_Steel_Paint", WHITE, 0.0)
            m = (a0 + b1 + a1 + b0) / 4; A.bolts([m + nn * 0.014], nn, 0.016, "W_Steel_Galv", OLD, bleed=0.5, wear=0.25)
            for c, s_ in ((a0, 1), (a1, -1)):    # gussets on the legs, two bolts for each angle
                A.add(plate([(-0.055, -0.15), (0.05, -0.15), (0.15, -0.06), (0.15, 0.06), (0.05, 0.15), (-0.055, 0.15)] if s_ > 0 else [(0.055, 0.15), (-0.05, 0.15), (-0.15, 0.06), (-0.15, -0.06), (-0.05, -0.15), (0.055, -0.15)], 0.009, c + nn * 0.0045 + UP * 0.02, ax, UP) if k else None, "W_Steel_Paint", WHITE, 0.04)
                if k: A.bolts([c + nn * 0.010 + ax * s_ * x + UP * (y + 0.02) for x, y in ((-0.025, -0.10), (-0.025, 0.10), (0.055, 0.075), (0.09, 0.10), (0.055, -0.075), (0.09, -0.10), (0.10, 0.0))], nn, 0.016, "W_Steel_Galv", OLD, bleed=0.4, wear=0.25, length=0.4)
    # Brackets out to both chords at three heights: a pipe across behind the chords, struts back to the mast, stays from below.
    for y in (8.2, 15.0, 21.6):
        L, R = on_chord(-1, y, quarter), on_chord(1, y, quarter); inn = -out; back = max((L - place(0, 0)).dot(out), (R - place(0, 0)).dot(out)) + 0.36; e = lambda p, more: p + out * (back - (p - place(0, 0)).dot(out)) + RIGHT * more; p0, p1 = e(L, -0.45), e(R, 0.45); A.add(tube(p0, p1, 0.095, 20, 0.15, True), "W_Steel_Paint", WHITE, 0.0)
        for c in (L, R):
            b = e(c, 0); A.add(plate(rect(0.30, np.linalg.norm(b - c) + 0.10), 0.016, (b + c) / 2 - RIGHT * 0.09, UP, unit(b - c), sub=0.12), "W_Steel_Paint", WHITE, 0.06); A.add(plate(rect(0.30, np.linalg.norm(b - c) + 0.10), 0.016, (b + c) / 2 + RIGHT * 0.09, UP, unit(b - c), sub=0.12), "W_Steel_Paint", WHITE, 0.06); A.bolts([(b + c) / 2 + RIGHT * q * 0.098 + UP * v for q in (-1, 1) for v in (-0.09, 0.09)][:2], -RIGHT, 0.026, "W_Steel_Galv", OLD, nut=True, bleed=0.6); A.bolts([(b + c) / 2 + RIGHT * 0.098 + UP * v for v in (-0.09, 0.09)], RIGHT, 0.026, "W_Steel_Galv", OLD, bleed=0.6)
        for b in (-1, 1):
            f0 = C + inn * half(y) + RIGHT * b * half(y) + UP * y; f1 = C + inn * half(y - 2.3) + RIGHT * b * half(y - 2.3) + UP * (y - 2.3); T_ = e(L if b < 0 else R, 0.0); mid = e((L + R) / 2, 0.0)
            for p, q, r in ((f0, T_, 0.070), (f1, T_, 0.057), (f0, mid, 0.045)): member(p, q, r, 0.06, 0.11, 14); z = unit(np.cross(unit(q - p), RIGHT)); d = unit(q - p); A.add(plate([(-0.02, -0.08), (0.24, -0.06), (0.24, 0.06), (-0.02, 0.08)], 0.012, p, d, np.cross(z, d)), "W_Steel_Paint", WHITE, 0.06); A.rust([p + d * 0.1], 0.6, 0.03, 0.8)
            A.rust([T_ - UP * 0.09], 0.7, 0.05, 0.9)
    # The caged ladder on the outer face, the platform and its rail.
    nn = out; x = np.cross(UP, nn); off = lambda y: C + nn * (half(y) + 0.20) + UP * y; lo, hi = g + 0.35, top + 1.10
    for q in (-1, 1): A.add(beam(flat(0.055, 0.010), off(lo) + x * q * 0.21, off(top) + x * q * 0.21 + UP * 1.1, nn, 0.2, xdir=nn), "W_Steel_Paint", YELLOW, 0.05)
    O = np.array([off(y) - x * 0.21 for y in np.arange(lo + 0.2, top + 1.0, 0.30)]); r = instances(tube((0, 0, 0), (0, 0, 0.42), 0.0105, 8, 0.2), O, x); A.add(r, "W_Steel_Galv", OLD, 0.12)
    for y in np.arange(g + 2.6, hi, 1.05): t = np.linspace(-0.25, math.pi + 0.25, 17); c = off(min(y, top)) + UP * max(0, y - top) + nn * 0.30; A.add(sweep(flat(0.045, 0.006), (c + x * (0.34 * np.cos(t))[:, None] + nn * (0.36 * np.sin(t))[:, None], np.tile(UP, (17, 1)), np.cos(t)[:, None] * x + np.sin(t)[:, None] * nn, t * 0.35)), "W_Steel_Paint", YELLOW, 0.04)
    for q in np.linspace(0.05, 0.95, 5) * math.pi: d = x * 0.347 * math.cos(q) + nn * (0.367 * math.sin(q) + 0.30); A.add(beam(flat(0.035, 0.005), off(g + 2.6) + d, off(top) + UP * 1.05 + d, step=0.3, xdir=np.cross(UP, unit(x * math.cos(q) + nn * math.sin(q)))), "W_Steel_Paint", YELLOW, 0.04)
    for y in np.arange(g + 1.6, top, 2.4):
        for q in (-1, 1): A.add(beam(flat(0.05, 0.008), C + nn * half(y) + x * q * 0.21 + UP * y, off(y) + x * q * 0.21, UP, 0.2, xdir=UP), "W_Steel_Paint", YELLOW, 0.05)
    pf = 1.02; P0 = C + UP * top; e = [(FWD, RIGHT), (-FWD, RIGHT), (RIGHT, FWD), (-RIGHT, FWD)]
    for d, ax in e: A.add(beam(channel(0.12, 0.05, 0.006, 0.009), P0 + d * pf - ax * pf, P0 + d * pf + ax * pf, UP, 0.25), "W_Steel_Paint", WHITE, 0.03)
    for q in np.arange(-pf + 0.04, pf, 0.045): A.add(beam(flat(0.005, 0.032), P0 + RIGHT * q - FWD * pf + UP * 0.045, P0 + RIGHT * q + FWD * pf + UP * 0.045, UP, 0.5, False), "W_Steel_Galv", OLD, 0.05, 0.02)
    for d, ax in e:
        gate = d.dot(nn) > 0.9
        for q in (-1, 0, 1) if not gate else (-1, 1): A.add(tube(P0 + d * pf + ax * q * pf, P0 + d * pf + ax * q * pf + UP * 1.10, 0.021, 10, 0.2), "W_Steel_Paint", YELLOW, 0.05)
        for h in (0.55, 1.10):
            for q in ((-1, 1),) if not gate else ((-1, -0.38), (0.38, 1)): A.add(tube(P0 + d * pf + ax * q[0] * pf + UP * h, P0 + d * pf + ax * q[1] * pf + UP * h, 0.021, 10, 0.2, True), "W_Steel_Paint", YELLOW, 0.05)
        A.add(beam(flat(0.10, 0.005), P0 + d * (pf + 0.02) - ax * pf + UP * 0.12, P0 + d * (pf + 0.02) + ax * pf + UP * 0.12, d, 0.25, xdir=UP), "W_Steel_Paint", YELLOW, 0.06)
    return C, g, half


MAST = [mast("MastA", 19.4, 2.85, FWD, 0), mast("MastB", -19.4, 14.65, -FWD, 1)]


# ---- guys ------------------------------------------------------------------------------------------------------------------------------------
LINES = []                               # the guys as lines for the level (built.py ropes): from, to, the sag in the middle, the radius; metres in the world


def guy(top, u, w, seed, r=0.0127):
    """Wire rope to a block in the earth: thimble and clips at both ends, a turnbuckle, the yellow sleeve that keeps cattle and cars off."""
    A.group = "Guys"; c = place(u, w); g = ground(c); c[1] = g; d = unit(top - c); h = unit(d * (1, 0, 1)); y = foot(c, 1.0, 1.25, 0.20, seed, np.cross(h, UP), 0.6, group="Guys"); A.group = "Guys"; e = np.array([c[0], y, c[2]]); side = np.cross(h, UP); A.add(plate(rect(0.30, 0.34), 0.022, e + UP * 0.012, side, h, 0.002), "W_Steel_Galv", OLD, 0.30); A.bolts([e + UP * 0.023 + side * a * 0.11 + h * b * 0.13 for a in (-1, 1) for b in (-1, 1)], UP, 0.024, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.5); A.rust([e + side * a * 0.13 + h * b * 0.15 for a in (-1, 1) for b in (-1, 1)], 0.8, 0.04, 0.4)
    eye = e + UP * 0.14 + h * 0.02; A.add(plate([(-0.10, -0.12), (0.10, -0.12), (0.06, 0.05), (-0.06, 0.05)], 0.024, eye, h, UP), "W_Steel_Galv", OLD, 0.25); A.bolts([eye + side * 0.02 + d * 0.0], side, 0.026, "W_Steel_Galv", OLD, bleed=0.6, wear=0.4)
    q = lambda k: eye + d * k
    for s in (-1, 1): A.add(beam(flat(0.030, 0.009), q(-0.02) + side * s * 0.020, q(0.11) + side * s * 0.020, side, 0.1, xdir=np.cross(side, d)), "W_Steel_Galv", OLD, 0.15); A.add(beam(flat(0.022, 0.013), q(0.20) + side * s * 0.027, q(0.62) + side * s * 0.027, side, 0.1, xdir=np.cross(side, d)), "W_Steel_Galv", OLD, 0.15)
    for a, b, rr in ((0.09, 0.34, 0.013), (0.48, 0.74, 0.013), (0.19, 0.25, 0.034), (0.57, 0.63, 0.034), (0.09, 0.115, 0.026)): A.add(tube(q(a), q(b), rr, 10, 0.1, True), "W_Steel_Galv", OLD, 0.15)
    t = np.linspace(0, 2 * np.pi, 21); A.add(pipe(q(0.80) + d * (0.055 * np.cos(t))[:, None] + side * (0.034 * np.sin(t))[:, None], 0.010, 8), "W_Steel_Galv", OLD, 0.15); L = np.linalg.norm(top - eye); a, b = q(0.86), top - d * 0.30; sag = 0.0045 * L; f = lambda k: a + (b - a) * k - UP * 4 * sag * k * (1 - k); m = 7.0 / np.linalg.norm(b - a); O = np.array([f(k) for k in np.linspace(0, m, 180)])
    A.add(rope_on(O, r), "W_Steel_Rope", (0.62, 0.60, 0.56), 0.10); O = np.array([f(k) for k in np.linspace(m, 1, 60)]); A.add(pipe(O, r * 0.95, 8), "W_Steel_Rope", (0.62, 0.60, 0.56), 0.10); up = np.cross(side, d); tail = [f(k) + up * (0.030 if i else 0.012) for i, k in enumerate(np.linspace(0.004, 0.05, 6))]; A.add(pipe(np.array(tail), r, 8), "W_Steel_Rope", (0.62, 0.60, 0.56), 0.10)
    LINES.append([*(a + ORIGIN).tolist(), *(b + ORIGIN).tolist(), float(sag), r])
    for k in (0.006, 0.013, 0.020):
        c_ = f(k) + up * 0.015; A.add(plate(rect(0.032, 0.052), 0.030, c_ - up * 0.024, side, d, 0.003, 0), "W_Steel_Galv", OLD, 0.12); t = np.linspace(0, np.pi, 9); u_ = c_ + side * (0.021 * np.cos(t))[:, None] + up * (0.018 + 0.020 * np.sin(t))[:, None]; A.add(pipe(np.concatenate([[u_[0] - up * 0.062], u_, [u_[-1] - up * 0.062]]), 0.006, 6), "W_Steel_Galv", OLD, 0.12)
    s0, s1 = 0.045, 0.045 + 2.44 / np.linalg.norm(b - a); O = np.array([f(k) + up * 0.012 for k in np.linspace(s0, s1, 14)]); A.add(pipe(O, 0.036, 14), "W_Steel_Paint", (0.88, 0.62, 0.09), 0.0); A.add(tube(b, top, 0.015, 8, 0.2, True), "W_Steel_Galv", OLD, 0.2); A.rust([top], 0.6, 0.04, 1.0)


crown = lambda s, side: pt(s, side * RL, RH - 0.10); SC = lambda phi: lerp(S0, S1, phi / 360)
for side, w in ((-1, -18.2), (1, 35.7)):
    for phi, u in ((152.0, 13.5), (208.0, -13.5)): guy(crown(SC(phi), side), u, w, 500 + int(phi) + side)
for k, (u, w) in enumerate(((31.0, -7.5), (22.5, -17.0))): guy(place(19.4, 2.85, 23.6) + (FWD if k == 0 else -RIGHT) * 0.66, u, w, 520 + k)
for k, (u, w) in enumerate(((-31.0, 25.0), (-22.5, 34.5))): guy(place(-19.4, 14.65, 23.6) + (-FWD if k == 0 else RIGHT) * 0.66, u, w, 530 + k)


# ---- the landing plates ------------------------------------------------------------------------------------------------------------------------
DECK = (float(P["s"][_f[0] - 1]), float(P["s"][_f[-1] + 1]))      # where the export's asphalt stops and its grating begins


def landing(end):
    """Four chequered plates side by side over the joint, screwed down through countersunk holes, with dirt packed along the edge the wheels come from. The simulation knows nothing of
    them: nine millimetres high with their edges planed off, or the wheels would be seen to sink into a step."""
    A.group = "Ends"; rg = np.random.default_rng(560 + end); way = -1 if end == 0 else 1; TOP = 0.0085; LONG = 0.44        # way: from the grating towards the asphalt

    def at_(u, lat, h):
        """Points u metres from the joint on the asphalt's side, lat across, h above; the outward, onward and sideways directions there."""
        u, lat, h = np.broadcast_arrays(np.asarray(u, float), np.asarray(lat, float), np.asarray(h, float)); s, back = np.unique(np.round(u.ravel(), 5), return_inverse=True); F_ = [fr(DECK[end] + way * q) for q in s]
        o, t, n, l = (np.array([f[k] for f in F_])[back].reshape(u.shape + (3,)) for k in range(4)); return o + l * lat[..., None] + n * h[..., None], t * way, n, l

    def worn(u, lat, seed):
        """Steel dulled and rusted, scoured bright where the tyres run and black with their rubber in streaks. -> tint, rust"""
        track = np.exp(-(np.abs(np.abs(np.abs(lat) - 2.75) - 0.76) / 0.24) ** 2); noise_ = lambda f, pu, pl, more: f(np.stack([u * pu, lat * pl, np.full_like(u, seed + more)], -1).reshape(-1, 3)).reshape(u.shape); patchy = noise_(lambda q: fbm(q, 4, seed), 5.0, 1.7, 0.0); streak = noise_(lambda q: vnoise(q, seed), 1.1, 6.5, 3.0)
        c = lerp(np.array([0.23, 0.205, 0.18]), np.array([0.50, 0.49, 0.475]), (track * (0.60 + 0.25 * patchy))[..., None]); c = c * (1 - 0.62 * smooth(0.05, 0.75, streak) * (0.35 + 0.65 * track))[..., None]
        return c, np.clip((0.34 + 0.30 * patchy) * (1 - 0.85 * track) + 0.30 * smooth(LONG - 0.07, LONG, u), 0, 0.8)
    # keep: a corner of the plate's grid that lies under a lug would be baked black, and its blot spread to the next corners.
    profile = [(-0.052, -0.004), (-0.047, 0.004), (-0.034, TOP), (LONG - 0.024, TOP), (LONG, 0.0006), (LONG + 0.001, -0.005)]; edges = np.linspace(-5.475, 5.475, 5)
    for k in range(4):
        a, b = edges[k] + 0.004, edges[k + 1] - 0.004; lift = rg.uniform(-0.0006, 0.0008); m = 64; lat = np.linspace(a, b, m + 1)
        for (u0, h0), (u1, h1) in zip(profile[:-1], profile[1:]):
            cuts = np.linspace(0, 1, 12 if u1 - u0 > 0.1 else 2); U, X = np.meshgrid(lerp(u0, u1, cuts), lat, indexing="ij"); V, t, n, l = at_(U, X, lerp(h0, h1, cuts)[:, None] + lift); slope = unit(n * (u1 - u0) - t * (h1 - h0)); i = (np.arange(len(cuts) - 1)[:, None] * (m + 1) + np.arange(m)).ravel(); c, w = worn(U, X, 40 + k)
            A.add(Part(V, slope, np.stack([X + 3.1 * k, U], -1), np.concatenate([np.stack([i, i + 1, i + m + 2], 1), np.stack([i, i + m + 2, i + m + 1], 1)]), np.full(U.shape, float(u1 - u0 < 0.1))), "W_Steel_Galv", c.reshape(-1, 3), w.ravel(), keep=True)
        # The chequers: lens-shaped lugs a good millimetre high, their long axes at right angles to each other by turns.
        P_ = 0.047; gu, gx = np.meshgrid(np.arange(-0.012, LONG - 0.045, P_), np.arange(a + 0.03, b - 0.02, P_), indexing="ij"); odd = (np.add(*np.indices(gu.shape)) % 2).ravel(); gu, gx = gu.ravel(), gx.ravel(); screws = np.array([(q, x) for q in (0.045, LONG - 0.075) for x in np.linspace(a + 0.12, b - 0.12, 6)])
        free = np.min(np.hypot(gu[:, None] - screws[None, :, 0], gx[:, None] - screws[None, :, 1]), 1) > 0.030; gu, gx, odd = gu[free], gx[free], odd[free]; lens = np.array([(-1, 0, 0), (-0.45, -0.75, 0), (0.45, -0.75, 0), (1, 0, 0), (0.45, 0.75, 0), (-0.45, 0.75, 0), (-0.55, 0, 1), (0.55, 0, 1)]); turn = np.where(odd == 1, 1, -1) * math.pi / 4
        e, f_ = lens[None, :, 0] * 0.0185, lens[None, :, 1] * 0.0060; du, dx = e * np.cos(turn)[:, None] - f_ * np.sin(turn)[:, None], e * np.sin(turn)[:, None] + f_ * np.cos(turn)[:, None]; U, X = gu[:, None] + du, gx[:, None] + dx; V, t, n, l = at_(U, X, TOP + lift - 0.0004 + 0.0017 * lens[None, :, 2])
        N_ = unit(n + 0.75 * (t * du[..., None] + l * dx[..., None]) / 0.0185 * (1 - lens[None, :, 2:])); tri = np.array([(0, 1, 6), (1, 2, 7), (1, 7, 6), (2, 3, 7), (3, 4, 7), (4, 5, 6), (4, 6, 7), (5, 0, 6)]); c, w = worn(U, X, 40 + k); A.add(Part(V, N_, np.stack([X, U], -1), (tri[None] + np.arange(len(gu))[:, None, None] * 8).reshape(-1, 3)), "W_Steel_Galv", np.clip(c * 1.28, 0, 0.8).reshape(-1, 3), 0.55 * w.ravel(), keep=True)
        V, t, n, l = at_(screws[:, 0], screws[:, 1], TOP + lift - 0.0006); A.add(join([lathe([(0.0165, 0.0), (0.0150, 0.0011), (0.0060, 0.0011), (0.0050, 0.0002), (0.0, 0.0002)], 14).moved(v, unit(a_), unit(np.cross(n_, a_)), n_) for v, a_, n_ in zip(V, t, n)]), "W_Steel_Galv", (0.30, 0.27, 0.24), 0.35, keep=True)
    # What the wheels bring lies along the plates' edge, a finger to a hand wide.
    lat = np.linspace(-5.47, 5.47, 420); wide = 0.030 + 0.085 * smooth(-0.5, 1.0, fbm(np.stack([lat * 2.2, lat * 0, lat * 0 + end], 1), 4, 570)) ; U = LONG - 0.012 + np.array([0.0, 0.012, 0.35, 0.75, 1.0])[:, None] * np.array([0, 1, 1, 1, 1])[:, None] * np.where(np.arange(5)[:, None] == 1, 1.0, wide[None]); X = np.broadcast_to(lat, U.shape); H = np.array([0.0055, 0.0048, 0.0036, 0.0022, -0.0025])[:, None] + 0.0010 * vnoise(np.stack([U * 40, X * 40, X * 0], -1).reshape(-1, 3), 571).reshape(U.shape)
    V, t, n, l = at_(U, X, H); i = (np.arange(4)[:, None] * 420 + np.arange(419)).ravel(); A.add(Part(V, unit(n + 0.12 * t), np.stack([X, U], -1), np.concatenate([np.stack([i, i + 1, i + 421], 1), np.stack([i, i + 421, i + 420], 1)])), "W_Steel_Concrete", np.array([0.085, 0.052, 0.032]) * (1 + 0.35 * vnoise(np.stack([U * 25, X * 9, X * 0], -1).reshape(-1, 3), 572))[:, None], keep=True)


for end in (0, 1): landing(end)

if __name__ == "__main__":
    json.dump(LINES, open(os.path.join(OUT, "ropes_loop.json"), "w")); json.dump(RODS, open(os.path.join(OUT, "ropes_loop_rods.json"), "w"))
    if "ropes" in sys.argv: sys.exit()
    v = np.array([(-60, 0, -60), (60, 0, -60), (60, 0, 60), (-60, 0, 60)], float); X, Z = np.meshgrid(np.linspace(-45, 45, 91), np.linspace(-45, 45, 91)); Y = _G(X + ORIGIN[0], Z + ORIGIN[2]); g = np.stack([X, Y, Z], -1).reshape(-1, 3); i = (np.arange(90)[:, None] * 91 + np.arange(90)).ravel()
    A.finish(ground=(g, np.concatenate([np.stack([i, i + 91, i + 1], 1), np.stack([i + 1, i + 91, i + 92], 1)])), samples=24, ao=(0.25, 3.0), level=lambda x, z: _G(x + ORIGIN[0], z + ORIGIN[2]), only=sys.argv[1:]); print("origin", ORIGIN.tolist(), "grating", SA, SB, "panels", N, "chords from the ground", {k: np.round(v, 2).tolist() for k, v in IN.items()})
    os.makedirs(WORK, exist_ok=True); json.dump({"origin": ORIGIN.tolist()}, open(os.path.join(WORK, "loop.json"), "w"))
