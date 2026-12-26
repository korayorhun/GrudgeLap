"""The conifers of the package: what each tree is (species, form, size, seed) and how a grown skeleton (conifer_core.py) becomes a mesh.

lodgepole  Pinus contorta latifolia: needles in pairs, 4 to 6 cm, in brushes that keep five years of them; branch ends turn up;
           inside a stand a straight bare stem with grey dead stubs and a short narrow crown.
spruce     Picea engelmannii: short stiff needles all round the twig, dense dark sprays, branches down to the ground, tan cones hanging near the top.
fir        Abies lasiocarpa: the narrowest spire, short branches, needles swept upwards.

A pine's fascicle is one narrow triangle; a spruce's or fir's triangle stands for a short row of needles, its foot along the twig, and every shoot has a
dense core of two long crossed triangles (cords()): without it a crown lets twice as much sky through as in the photographs.
Slot 0 (needles, thin twigs, cones) is coloured by the palette, slot 1 (stem and thick branches) by a bark scan. Metres, z up."""
import math
import os

import numpy as np

import conifer_core as cc
import conifer_textures
import woody_core as wc
from conifer_palette import row_v
from conifer_core import njit

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Conifer"))
unit = wc.unit

PINE = dict(nw=4.6, e1=0.34, tau1=24, start1=62, tip1=46, sag1=44, tsag1=16, vsd1=0.18, dens2=0.6, end2=1.8, lbr2=0.04, r2=0.60, tau2=14, b2=46, roll2=180, tip2=55, c2=0.35, sag2=20,
            dens3=0.3, end3=0.8, lbr3=0.035, r3=0.60, tau3=12, roll3=180, tip3=60, c3=0.35, ny=7, la=0.060, qmin=0.10, qh=0.22, lmin=0.045, short=0.7, life=21, haz=0.22, pd2=0.010, drop=20)
STAND = dict(stand=4.0, standp=1.3, skylow=0.5, la=0.040, qmin=0.07)        # inside a closed stand
YOUNG = dict(PINE, e1=0.40, tau1=11, vsd1=0.12, start1=58, tip1=40, sag1=30, dens2=0.8, end2=1.8, r2=0.55, tau2=12, dens3=0.6, end3=1.0, r3=0.55, tau3=16, la=0.045, vsd2=0.2, lmin=0.03, short=0.75, ny=5)      # open bottle brushes in clear whorls
SPRUCE = dict(nw=4.8, ni=22, e1=0.33, tau1=34, start1=50, tip1=20, sag1=42, tsag1=22, vsd1=0.16, ny=8, la=0.018, qmin=0.017, qh=0.12, orders=3, last3=8, dens2=14, end2=1.8, r2=0.70, tau2=22,
              roll2=55, tip2=-12, sag2=40, dens3=7, end3=1.0, r3=0.68, roll3=60, tip3=-15, sag3=25, lmin=0.016, short=0.5, life=13, haz=0.35, rei=1.3, reiv=0.075, drop=8)
FIR = dict(SPRUCE, nw=4.6, e1=0.23, tau1=30, start1=36, tip1=6, sag1=34, vsd1=0.15, r2=0.72, roll2=50, tip2=4, sag2=16, r3=0.70, roll3=55, tip3=5, sag3=10)

# needles: length, its spread, angle to the shoot (this year's, older), lift towards the light, share of the real needle area that is drawn (the rest would lie behind other needles),
# metres of shoot a triangle may stand for, width limits; cord: width of a shoot's dense core, metres of shoot to a pair of its triangles, shortest shoot, its width low on the lit outside as a share; wood: radius of a shoot's tip, growth of the radius per metre behind the tip for branches, side shoots, their side shoots
KIND = {
    "lodgepole": dict(needle="lodgepole_needle", twig="lodgepole_twig", bark="lodgepole", length=0.050, spread=0.16, beta=(40, 60), lift=0.10, area=0.075, share=0.85, fine=0.0, rows=False, wide=(0.0030, 0.0085, 0.0125), least=(0.10, 0.15), bend=(0.008, 0.024, 0.05), shade=0.75, tip=0.0019, thick=(0.0080, 0.0048, 0.0040)),
    "spruce": dict(needle="spruce_needle", twig="spruce_twig", bark="spruce", length=0.0245, spread=0.16, beta=(38, 56), lift=0.16, area=0.046, share=0.95, deep=0.12, fine=3.0, rows=True, wide=(0.005, 0.0100, 0.050), cord=(0.038, 0.14, 0.028, 0.70), least=(0.20, 9.0), bend=(0.012, 0.060, 0.09), shade=0.42, tip=0.0013, thick=(0.0066, 0.0038, 0.0030)),
    "fir": dict(needle="fir_needle", twig="spruce_twig", bark="spruce", length=0.0275, spread=0.16, beta=(42, 58), lift=0.42, area=0.055, share=0.95, deep=0.12, fine=3.0, rows=True, wide=(0.005, 0.0100, 0.050), cord=(0.042, 0.14, 0.028, 0.65), least=(0.20, 9.0), bend=(0.012, 0.060, 0.09), shade=0.42, tip=0.0014, thick=(0.0070, 0.0038, 0.0030)),
}

# kind, growth numbers that differ, seed, height, years, diameter at 1.3 m, needle triangles, more
TREES = {
    "lodgepole_a": dict(kind="lodgepole", grow=dict(PINE, **dict(STAND, e1=0.30, stand=4.4, dens2=0.5, end2=1.7, r2=0.62, tau2=16, lmin=0.05, short=0.8)), seed=12, height=15.6, years=86, dbh=0.195, needles=440000, feeds=4.0, tone=0.40, lean=(0.25, -0.1), sweep=0.07),
    "spruce_a": dict(kind="spruce", grow=dict(SPRUCE, e1=0.295), seed=6, height=17.0, years=95, dbh=0.36, needles=530000, tone=0.36, cones=260, sweep=0.05),
    "fir_a": dict(kind="fir", grow=FIR, seed=8, height=15.0, years=90, dbh=0.25, needles=640000, tone=0.38, sweep=0.06),
    "lodgepole_b": dict(kind="lodgepole", grow=dict(PINE, **dict(STAND, e1=0.27, stand=4.8, standp=1.2)), seed=23, height=19.8, years=112, dbh=0.27, needles=480000, feeds=4.0, tone=0.34, lean=(-0.2, 0.3), sweep=0.10),
    "lodgepole_c": dict(kind="lodgepole", grow=dict(PINE, **dict(STAND, e1=0.27, stand=3.6)), seed=37, height=12.2, years=74, dbh=0.150, needles=340000, feeds=4.0, tone=0.45, lean=(0.45, 0.35), sweep=0.12),
    "lodgepole_d": dict(kind="lodgepole", grow=dict(PINE, qmin=0.05, nw=5.2), seed=3, height=13.4, years=58, dbh=0.31, needles=650000, tone=0.36, sweep=0.06),
    "lodgepole_e": dict(kind="lodgepole", grow=dict(PINE, qmin=0.05, nw=5.2, dens2=0.5, end2=1.7, r2=0.62, tau2=16, dens3=0.2, r3=0.62, lmin=0.05, la=0.055, short=0.8, ny=5), seed=41, height=10.2, years=46, dbh=0.25, needles=670000, tone=0.40, sweep=0.08),
    "lodgepole_f": dict(kind="lodgepole", grow=dict(PINE, qmin=0.06, nw=4.4, e1=0.38, tau1=19, start1=56, tip1=50, dens2=0.7, end2=1.9, r2=0.58, dens3=0.3, lmin=0.045, la=0.055, ny=6, vsd1=0.26), seed=74, height=8.0, years=34, dbh=0.19, needles=520000, tone=0.44, sweep=0.05, lean=(0.10, -0.06)),
    "lodgepole_g": dict(kind="lodgepole", grow=dict(PINE, qmin=0.055, nw=4.8, e1=0.31, tau1=26, stand=0.9, standp=1.2, sag1=52, tsag1=14, vsd1=0.24, dens2=0.55, end2=1.8, r2=0.62, tau2=15, dens3=0.25, lmin=0.05, la=0.055), seed=88, height=11.6, years=54, dbh=0.24, needles=640000, tone=0.34, sweep=0.10, lean=(-0.15, 0.12)),
    "spruce_b": dict(kind="spruce", grow=dict(SPRUCE, e1=0.28, stand=0.5), seed=17, height=23.8, years=140, dbh=0.47, needles=440000, tone=0.32, cones=420, sweep=0.08),
    "spruce_c": dict(kind="spruce", grow=dict(SPRUCE, e1=0.33), seed=29, height=10.6, years=62, dbh=0.22, needles=580000, tone=0.44, sweep=0.04),
    "fir_b": dict(kind="fir", grow=dict(FIR, e1=0.25), seed=43, height=9.2, years=60, dbh=0.17, needles=560000, tone=0.44, sweep=0.05),
    "young_a": dict(kind="fir", grow=dict(FIR, e1=0.42, tau1=20, qmin=0.05, ni=30, dens2=20), seed=51, height=1.30, years=17, dbh=0.030, needles=60000, tone=0.55, sweep=0.01, cell=0.07),
    "young_b": dict(kind="lodgepole", grow=dict(YOUNG, nw=4.4), seed=53, height=2.30, years=12, dbh=0.045, needles=70000, tone=0.52, sweep=0.02, cell=0.12, needle_size=1.12),
    "young_c": dict(kind="spruce", grow=dict(SPRUCE, e1=0.42, tau1=24, qmin=0.04), seed=57, height=3.40, years=26, dbh=0.060, needles=230000, tone=0.52, sweep=0.02, cell=0.13),
    "young_d": dict(kind="lodgepole", grow=dict(YOUNG, tau1=17, dens2=1.2), seed=59, height=5.10, years=23, dbh=0.095, needles=230000, needle_size=1.06, tone=0.56, sweep=0.04, cell=0.18),
    "dead_a": dict(kind="lodgepole", grow=dict(PINE, **dict(STAND, e1=0.30)), seed=61, height=16.0, years=88, dbh=0.21, needles=0, dead=20, broken=0.78, bark="dead", lean=(0.5, 0.2), sweep=0.10),
    "dead_b": dict(kind="spruce", grow=dict(SPRUCE, e1=0.30), seed=67, height=13.0, years=80, dbh=0.27, needles=0, dead=11, broken=0.90, bark="dead", lean=(-0.2, 0.3), sweep=0.06),
}


def skeleton(spec):
    P = cc.params(**spec["grow"])
    keys = ("lean", "sweep", "forks", "neighbours", "deaths", "fast", "rough", "width", "cell")
    sk = cc.Skeleton(P, spec["seed"], spec["height"], spec["years"], **{k: spec[k] for k in keys if k in spec})
    z = sk.u_pos[:, 2]                             # what sags to the ground lies on it
    lie = (z < 0.10) & (sk.order > 0)
    z[lie] = 0.03 + 0.07 * np.exp((z[lie] - 0.10) / 0.25)
    root = np.arange(sk.na)                        # the branch of the first order every shoot belongs to
    for a in range(sk.na):                         # an axis always comes after the one it stands on
        if sk.a_order[a] > 1:
            root[a] = root[sk.a_axis[a]]
    sk.a_root = root
    if spec.get("feeds"):
        give_up(sk, spec["feeds"], np.random.default_rng(spec["seed"] + 77))
    return sk


def give_up(sk, feeds, rng):
    """A branch dies whole when it carries fewer than `feeds` metres of green shoot per metre of its own length (inside a stand the growth alone leaves
    long bare branches with one tuft at the end). The further below the living crown, the longer ago: the more of it has broken off."""
    g = np.nonzero(sk.green())[0]
    green = np.bincount(sk.a_root[sk.u_axis[g]], sk.u_len[g], sk.na)
    own = np.bincount(sk.u_axis, sk.u_len, sk.na)
    first = np.nonzero((sk.a_order == 1) & (sk.a_died == cc.ALIVE))[0]
    foot = np.array([_foot(sk, a)[2] for a in first])
    poor = (green[first] < feeds * own[first] * np.exp(rng.normal(0, 0.25, len(first)))) & (foot < 0.8 * sk.height)
    if not poor.any():
        return
    base = np.percentile(foot[~poor], 6)
    since = np.clip(2 + np.maximum(base - foot[poor], 0) / 0.16 * rng.uniform(0.7, 1.3, poor.sum()), 2, 40).astype(int)
    dead = np.zeros(sk.na, np.int64)
    dead[first[poor]] = since
    hit = (dead[sk.a_root] > 0) & (sk.a_died == cc.ALIVE) & (sk.a_order > 0)
    sk.a_died[hit] = np.maximum(sk.years - 1 - dead[sk.a_root[hit]], 0)
    sk.alive = sk.a_died[sk.u_axis] == cc.ALIVE


@njit(cache=True)
def _needles(S, D, L, cnt, rad, beta, lift, length, spread, wide, rows, tone, rnd, seed, P, N, U, W, C, near):
    """Three corners per needle (or short row of needles). S, D, L: the shoot's pieces; cnt: needles on each."""
    np.random.seed(seed)
    k = 0
    for i in range(S.shape[0]):
        if cnt[i] == 0:
            continue
        dx, dy, dz = D[i, 0], D[i, 1], D[i, 2]
        if abs(dz) < 0.95:
            ux, uy, uz = -dy, dx, 0.0
        else:
            ux, uy, uz = 0.0, -dz, dy
        q = math.sqrt(ux * ux + uy * uy + uz * uz)
        ux, uy, uz = ux / q, uy / q, uz / q
        vx, vy, vz = dy * uz - dz * uy, dz * ux - dx * uz, dx * uy - dy * ux
        az = np.random.random() * 6.2832
        for j in range(cnt[i]):
            f = (j + np.random.random()) / cnt[i]
            az += 2.39996 + 0.5 * np.random.normal()
            c, s = math.cos(az), math.sin(az)
            rx, ry, rz = ux * c + vx * s, uy * c + vy * s, uz * c + vz * s
            b = beta[i] * (1 + 0.20 * np.random.normal())
            cb, sb = math.cos(b), math.sin(b)
            ex, ey, ez = dx * cb + rx * sb, dy * cb + ry * sb, dz * cb + rz * sb + lift
            q = math.sqrt(ex * ex + ey * ey + ez * ez)
            ex, ey, ez = ex / q, ey / q, ez / q
            l = length * max(0.45, 1 + spread * np.random.normal())
            t = f * L[i]
            bx, by, bz = S[i, 0] + dx * t + rx * rad[i], S[i, 1] + dy * t + ry * rad[i], S[i, 2] + dz * t + rz * rad[i]
            if rows:                        # the foot lies along the twig, a little askew
                wx, wy, wz = dx + 0.35 * np.random.normal(), dy + 0.35 * np.random.normal(), dz + 0.35 * np.random.normal()
            else:                           # a bundle, turned any way round its own length
                gx, gy, gz = np.random.normal(), np.random.normal(), np.random.normal()
                wx, wy, wz = ey * gz - ez * gy, ez * gx - ex * gz, ex * gy - ey * gx
            q = 0.5 * wide[i] * (0.75 + 0.5 * np.random.random()) / math.sqrt(wx * wx + wy * wy + wz * wz + 1e-12)
            wx, wy, wz = wx * q, wy * q, wz * q
            nx, ny, nz = wy * ez - wz * ey, wz * ex - wx * ez, wx * ey - wy * ex
            q = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
            nx, ny, nz = nx / q, ny / q, nz / q
            if nx * rx + ny * ry + nz * (rz + 0.45) < 0:        # the outer side is the front
                nx, ny, nz, wx, wy, wz = -nx, -ny, -nz, -wx, -wy, -wz
            P[k, 0], P[k, 1], P[k, 2] = bx - wx, by - wy, bz - wz
            P[k + 1, 0], P[k + 1, 1], P[k + 1, 2] = bx + wx, by + wy, bz + wz
            P[k + 2, 0], P[k + 2, 1], P[k + 2, 2] = bx + ex * l, by + ey * l, bz + ez * l
            for m in range(3):              # a needle is round, a brush of them is a soft body: the normal leans outwards
                o = 0.55
                N[k + m, 0], N[k + m, 1], N[k + m, 2] = nx + o * rx, ny + o * ry, nz + o * rz + 0.12
                W[k + m] = tone[i] + 0.05 * np.random.normal() if m == 0 else W[k]
                C[k + m, 0], C[k + m, 1], C[k + m, 2], C[k + m, 3] = rnd[i], 0, 0.35, (near if m < 2 else 1.0)
            U[k, 0], U[k, 1], U[k + 1, 0], U[k + 1, 1], U[k + 2, 0], U[k + 2, 1] = 0, 0, 1, 0, 0.5, 1
            k += 3
    return k


def needles(part, sk, spec, rng):
    """All needles of the tree; returns the shoots that carry them, for occlusion and for the far trees."""
    K = KIND[spec["kind"]]
    g = np.nonzero(sk.green())[0]
    D, L = sk.u_dir[g], sk.u_len[g]
    S = sk.u_pos[g] - D * L[:, None]
    age, ax = sk.age[g], sk.u_axis[g]
    light = np.clip(sk.light_at(sk.u_pos[g]), 0.01, 1.0)
    year = np.ones(len(g)) * np.where(age == 0, 0.85, 1.0) * np.clip(1.25 - 0.10 * age, 0.4, 1.1)      # old needles fall one by one
    inside = np.clip(K.get("deep", 0.3) + 1.6 * light, 0, 1)                                                             # deep in the crown fewer, wider ones
    want = L * K["area"] * K["share"] * year                                                               # square metres to draw on each piece
    low = np.clip((7.5 - S[:, 2]) / 4.0, 0, 1) if K["rows"] else np.zeros(len(g))                          # 1 below 3.5 m: there the eye comes close, needles are fine and many
    high = np.clip((S[:, 2] - 4.0) / 6.0, 0, 1)
    n = L * year * inside * (1 + K["fine"] * low)
    n = n / n.sum() * spec["needles"]
    cnt = np.floor(n + rng.random(len(g))).astype(np.int64)
    # the area a needle must have where the count is as planned; a piece that got none is made good by its neighbours
    length = K["length"] * spec.get("needle_size", 1.0)
    a, b, c = K["wide"]                                                                                     # least width, greatest near the ground, greatest from 10 m up
    if K["rows"]:                                                                                           # the shaded inside closes the crown: broad there, fine on the lit outside
        high = np.maximum(high, 1 - np.clip((light - 0.06) / 0.20, 0, 1))
    w = np.clip(2 * want / np.maximum(n, 1e-6) / length, a, b + (c - b) * high)
    b0, b1 = K["beta"]
    beta = np.radians(b1 + (b0 - b1) * np.exp(-0.9 * age))
    branch = rng.normal(0, 1, sk.na)
    lump = wc.noise3(S, 1.7, spec["seed"] + 5)
    tone = spec["tone"] + 0.05 * branch[sk.a_root[ax]] + 0.05 * lump + np.where(age == 0, 0.30, np.where(age == 1, 0.06, -0.03 * (age - 1))) + 0.12 * (np.clip(light, 0, 0.8) - 0.45)
    tone = np.clip(tone, 0.02, 0.93)
    old = (age >= sk.P[cc.NY] - 2) & (rng.random(len(g)) < spec.get("rust", 0.018))                        # a few old brushes turn before they fall
    tone[old] = rng.uniform(0.955, 0.99, old.sum())
    out = sk.out_length()[g] + 0.5 * L
    rad = np.minimum(K["tip"] + np.array(K["thick"] + (K["thick"][2],))[np.maximum(sk.order[g] - 1, 0)] * out, 0.02)
    m = int(cnt.sum())
    P, N, U, W, C = np.empty((3 * m, 3), np.float32), np.empty((3 * m, 3), np.float32), np.empty((3 * m, 2), np.float32), np.empty(3 * m, np.float32), np.empty((3 * m, 4), np.float32)
    k = _needles(S, D, L, cnt, rad, beta, K["lift"], length, K["spread"], w, K["rows"], tone, rng.random(sk.na)[ax], spec["seed"], P, N, U, W, C, 0.62)
    assert k == 3 * m
    part.add(P, unit(N.astype(float)), U, np.stack([np.clip(W, 0.0, 1.0), np.full(3 * m, row_v(K["needle"]))], 1), C, np.arange(3 * m).reshape(-1, 3))
    area = 0.5 * np.linalg.norm(np.cross(P[1::3] - P[0::3], P[2::3] - P[0::3]), axis=1).sum()
    sk.leaf = dict(S=S, D=D, L=L, axis=ax, branch=sk.a_root[ax], light=light, tone=tone, area=want, age=age)
    if K.get("cord"):
        k, a = cords(part, K, S, D, L, ax, light, tone, rng)
        m, area = m + k, area + a
    return m, float(area)


def cords(part, K, S, D, L, ax, light, tone, rng):
    """The dense core of a spruce's or fir's shoot: two long triangles, crossed, along every piece of shoot of `every` metres, as wide as the needles stand thick. No eye sees
    through such a shoot, but the few hundred thousand triangles of a whole tree leave gaps. Low on the lit outside, where the eye comes close, it is narrower."""
    width, every, least, low = K["cord"]
    o = np.argsort(ax, kind="stable")                       # the pieces of one shoot follow each other from its foot to its tip
    a, l = ax[o], L[o]
    s = np.cumsum(l) - l
    start = np.concatenate([[True], a[1:] != a[:-1]])
    s = s - s[start][np.cumsum(start) - 1]
    part_of = np.floor(s / every)
    cut = np.nonzero(start | np.concatenate([[False], part_of[1:] != part_of[:-1]]))[0]
    end = np.concatenate([cut[1:], [len(o)]]) - 1
    foot, tip = S[o[cut]], S[o[end]] + D[o[end]] * L[o[end]][:, None]
    d = tip - foot
    long = np.linalg.norm(d, axis=1)
    q, z = light[o[end]], foot[:, 2]
    w = width * np.maximum(low, np.maximum(np.clip((z - 4.0) / 4.0, 0, 1), np.clip(1.25 - q / 0.20, 0, 1))) * rng.uniform(0.85, 1.15, len(cut))
    keep = long > least
    foot, d, long, w, t = foot[keep], d[keep] / long[keep][:, None], long[keep], w[keep], tone[o[cut]][keep]
    side = unit(np.cross(d, rng.normal(size=d.shape)))
    side = np.concatenate([side, np.cross(side, d)])
    foot, d, long, w, t = (np.concatenate([v, v]) for v in (foot, d, long, w, t))
    n = len(foot)
    face = np.cross(side, d)
    turn = np.sign(face[:, 2] + 0.3 * (face[:, 0] * foot[:, 0] + face[:, 1] * foot[:, 1]) / np.maximum(np.hypot(foot[:, 0], foot[:, 1]), 0.1) + 1e-9)
    side, face = side * turn[:, None], face * turn[:, None]
    P = np.stack([foot - side * (w / 2)[:, None], foot + side * (w / 2)[:, None], foot + d * (1.3 * long)[:, None]], 1)
    N = unit(face + (0, 0, 0.35))
    t = np.clip(t - 0.08, 0.02, 0.93)
    C = np.zeros((n, 3, 4))
    C[..., 0], C[..., 2], C[..., 3] = rng.random(n)[:, None], 0.35, 0.62
    U = np.broadcast_to(np.array([[0, 0], [1, 0], [0.5, 1.0]])[None], (n, 3, 2))
    part.add(P.reshape(-1, 3), np.repeat(N, 3, 0), U.reshape(-1, 2), np.stack([np.repeat(t, 3), np.full(3 * n, row_v(K["needle"]))], 1), C.reshape(-1, 4), np.arange(3 * n).reshape(-1, 3))
    return n, float((0.65 * w * long).sum())


def axis_lines(sk):
    """Piece numbers of every axis in order: (axis, pieces)."""
    o = np.lexsort((sk.u_num, sk.u_axis))
    ax = sk.u_axis[o]
    cut = np.nonzero(np.diff(ax))[0] + 1
    a, b = np.concatenate([[0], cut]), np.concatenate([cut, [len(o)]])
    return ax[a], o, a, b


CONE = {      # rings: (along, radius), both as shares
    "spruce": ((0.0, 0.25), (0.12, 0.80), (0.45, 1.0), (0.80, 0.74), (1.0, 0.18)),
    "lodgepole": ((0.0, 0.45), (0.30, 1.0), (0.68, 0.80), (1.0, 0.15)),
}


def cones(part, kind, at, d, length, width, tone, rng, sides=6):
    """Cones as small turned bodies; every second ring is turned by half a side, so that they look scaly."""
    if not len(at):
        return
    n = len(at)
    a = unit(np.cross(d, rng.normal(size=(n, 3))))
    b = np.cross(d, a)
    ring = CONE[kind]
    V, Nn = [], []
    for k, (s, r) in enumerate(ring):
        th = 2 * math.pi * (np.arange(sides) + 0.5 * (k % 2)) / sides
        o = a[:, None] * np.cos(th)[None, :, None] + b[:, None] * np.sin(th)[None, :, None]
        V.append(at[:, None] + d[:, None] * (s * length)[:, None, None] + o * (r * 0.5 * width)[:, None, None])
        Nn.append(o + d[:, None] * (s - 0.45))
    I = []
    for k in range(len(ring) - 1):
        for j in range(sides):
            p, q = k * sides + j, k * sides + (j + 1) % sides
            I += [(p, q, p + sides), (q, q + sides, p + sides)]
    e = (len(ring) - 1) * sides
    I += [(e, e + j, e + j + 1) for j in range(1, sides - 1)]
    V, Nn = np.concatenate(V, 1), np.concatenate(Nn, 1)
    m = V.shape[1]
    t = np.repeat(tone[:, None], m, 1) + rng.normal(0, 0.06, (n, m))
    C = np.zeros((n, m, 4))
    C[..., 0], C[..., 3] = rng.random(n)[:, None], 1
    U = np.broadcast_to(np.stack([np.tile(np.arange(sides) / sides, len(ring)), np.repeat([r[0] for r in ring], sides)], -1)[None], (n, m, 2))
    part.add(V, unit(Nn.reshape(-1, 3)), U, np.stack([np.clip(t, 0, 1), np.full((n, m), row_v("cone"))], -1), C, (np.array(I)[None] + (np.arange(n) * m)[:, None, None]).reshape(-1, 3))


def stem_radius(z, height, dbh):
    return np.maximum(0.5 * dbh * (np.maximum(height - z, 0) / (height - 1.3 if height > 2.5 else 0.8 * height)) ** 0.80, 0.0035)


def bark_of(name):
    w, h, depth = conifer_textures.METRES[name]
    f = os.path.join(OUT, "textures", f"bark_{name}_height.npy")
    return wc.Bark(name, w, h, relief=np.load(f), depth=depth)


def wood(plant, sk, spec, rng):
    """Stem, branches, twigs, dead wood."""
    K = KIND[spec["kind"]]
    H = sk.height
    bark = plant.bark
    dead_tree = spec.get("dead")
    live_v, dead_v = row_v(K["twig"]), row_v("dead_twig")
    top = spec.get("broken", 1.0) * H
    # ---- the stems
    for s, path in enumerate(sk.stems):
        z = path[:, 2]
        first = 0 if s == 0 else int(np.argmax(np.linalg.norm(path - sk.stems[0], axis=1) > 1e-6)) - 1
        q = path[max(first, 0):]
        q = q[q[:, 2] <= top + 1e-6]
        R = stem_radius(q[:, 2], H if s == 0 else path[-1, 2], spec["dbh"] * (1 if s == 0 else 0.80))
        if s == 0:
            q = np.concatenate([[q[0] - (q[1] - q[0]) * 0 - (0, 0, 0.32)], q])
            R = np.concatenate([[R[0] * 1.02], R])
        keep = wc.thin_out(q, R, 0.004)
        X, r, _ = wc.spline(q[keep], R[keep], lambda a: float(np.clip(1.1 * a, 0.05, 0.22)))
        ph = rng.random(3) * 6.283
        if s == 0:
            def flare(t, d, r):
                return 1 + 0.42 * np.exp(-np.maximum(d - 0.22, 0) / 0.26) * (1 + 0.45 * np.cos(4 * t + ph[0]) + 0.35 * np.cos(3 * t + ph[1]) + 0.2 * np.cos(7 * t + ph[2]))
        else:
            flare = None
        wc.tube(plant.wood, X, r, bark, rng, lambda a: int(np.clip(6.283 * a / 0.024, 7, 40)), 0.0, rng.random(), start_rough=False, lobes=0.030, relief=0.30, flare=flare, cap="torn" if top < H else True)
    # ---- branches and twigs
    axes, order, a, b = axis_lines(sk)
    last_year = sk.years - 1
    lines, radii, tones, sides, rows = [], [], [], [], []
    sk.boughs = []                                # (foot, tip, radius, alive, palette place) of every branch of the first order
    kept = np.zeros(sk.na)                        # metres of a dead branch that still stand
    X, D, L = sk.u_pos, sk.u_dir, sk.u_len
    alive = sk.a_died == cc.ALIVE
    u = rng.random((sk.na, 3))
    n_tube = 0
    whole = np.zeros(sk.na)
    np.add.at(whole, sk.u_axis, L)
    oo = sk.a_order[axes]
    worth = (oo == 1) | ((oo == 2) & (whole[axes] >= K["least"][0])) | ((oo == 3) & alive[axes] & (whole[axes] >= K["least"][1]))
    for k in np.nonzero(worth)[0]:
        ax = axes[k]
        o = sk.a_order[ax]
        p = order[a[k]:b[k]]
        l = L[p]
        total = float(l.sum())
        live = alive[ax] and not dead_tree
        since = 0 if live else (last_year - sk.a_died[ax] if not alive[ax] else 0) + (dead_tree or 0)
        length = total
        foot = X[p[0]] - D[p[0]] * l[0]
        if foot[2] > top - 0.02:
            continue
        if o == 1:
            if not live:                       # dead branches break off from the tip, the thin ones first
                stay = spec.get("stubs", 16.0) * (0.45 + 1.1 * u[ax, 0]) * (0.6 + 0.8 * min(total, 2.0))
                length = total * min(1.0, math.exp(-max(0.0, since - 3) / stay)) * (0.75 + 0.25 * u[ax, 1])
                if length < 0.05 or u[ax, 2] < 1 - math.exp(-since / 70.0):
                    continue
            kept[ax] = length
        elif o == 2:
            if not live:
                gone = (5.0 if spec["kind"] == "lodgepole" else 3.5) if not dead_tree else 14.0
                if u[ax, 0] < 1 - math.exp(-since / gone) or (not dead_tree and u[ax, 1] < 0.35):
                    continue
                length = total * (0.5 + 0.5 * u[ax, 2])
        else:
            if not live:
                continue
        par = sk.a_axis[ax]
        if o > 1 and (not alive[par] or dead_tree):       # stands on dead wood: only if that part of it still stands
            while sk.a_order[par] > 1:
                par = sk.a_axis[par]
            if kept[par] <= 0 or sk.a_order[ax] == 2 and np.linalg.norm(foot - _foot(sk, par)) > kept[par]:
                continue
        Q = np.concatenate([foot[None], X[p]])
        s = np.concatenate([[0], np.cumsum(l)])
        if length < total - 1e-4:
            m = int(np.searchsorted(s, length))
            f = (length - s[m - 1]) / max(l[m - 1], 1e-9)
            Q = np.concatenate([Q[:m], [Q[m - 1] + (Q[m] - Q[m - 1]) * f]])
            s = np.concatenate([s[:m], [length]])
        r = K["tip"] * (1.0 if live else 0.85) + K["thick"][min(o, 3) - 1] * np.maximum(total - s, 0) ** 0.92
        if o == 1:
            r = np.minimum(r, 0.55 * stem_radius(foot[2], H, spec["dbh"]) + 0.002)
        old = np.concatenate([[last_year - sk.u_born[p[0]]], last_year - sk.u_born[p]])[:len(s)]
        tone = np.clip(0.95 - 0.10 * old, 0.10, 1) if live else np.full(len(s), np.clip(0.95 - since / 26.0, 0.0, 1) * (0.7 + 0.3 * u[ax, 1]))
        start = 0.0
        if o == 1:
            sk.boughs.append((*Q[0], *Q[-1], r[0], live, tone[0] if not live else 0.4))
        if o == 1 and r[0] > (0.011 if live else 0.014):        # the thick part gets the bark
            m = max(2, int(np.searchsorted(-r, -0.008)) + 1)
            m = min(m, len(s))
            keep = wc.thin_out(Q[:m], r[:m], 0.25 * r[0] + 0.002)
            rt = float(stem_radius(foot[2], H, spec["dbh"]))
            Y, ry, _ = wc.spline(Q[:m][keep], r[:m][keep], lambda a: float(np.clip(8 * a, 0.08, 0.30)))
            wc.tube(plant.wood, Y, ry, bark, rng, lambda a: int(np.clip(6.283 * a / 0.014, 5, 10)), 0.0, u[ax, 2], start_rough=False, lobes=0.05, relief=0.4, cap=m >= len(s) - 1,
                    flare=lambda t, d, r, rt=rt: 1 + 0.45 * np.exp(-np.maximum(d - rt, 0) / 0.05), first=min(rt, 0.5 * float(s[m - 1])))
            n_tube += 1
            Q, r, tone, start = Q[m - 1:], r[m - 1:], tone[m - 1:], s[m - 1]
            if len(Q) < 2 or total - start < 0.03:
                continue
        keep = wc.thin_out(Q, r, K["bend"][min(o, 3) - 1])
        lines.append(Q[keep])
        radii.append(r[keep])
        tones.append(tone[keep])
        sides.append(5 if r[0] > 0.006 else 4 if r[0] > 0.0035 else 3)
        rows.append(live_v if live else dead_v)
    wc.twigs(plant.leaf, lines, radii, tones, sides, np.array(rows), rng)
    return n_tube, len(lines)


def _foot(sk, axis):
    i = sk.a_unit[axis]
    return sk.u_pos[i] if i >= 0 else np.zeros(3)


def fruit(plant, sk, spec, rng):
    """Cones: tan and hanging in the top of a spruce, small and grey-brown behind the shoots of a pine."""
    n = 0
    if spec["kind"] == "spruce" and spec.get("cones"):
        t = np.nonzero((sk.a_died == cc.ALIVE) & (sk.a_order >= 1) & (sk.a_order <= 2) & (sk.a_last >= 0))[0]
        X = sk.u_pos[sk.a_last[t]]
        w = np.clip((X[:, 2] / sk.height - 0.60) / 0.25, 0, 1) * np.clip(sk.a_light[t] * 1.5, 0, 1) * np.where(sk.a_order[t] == 1, 1.0, 0.35)
        if w.sum() > 0:
            pick = rng.choice(len(t), min(spec["cones"], int((w > 0).sum())), replace=False, p=w / w.sum())
            i = sk.a_last[t[pick]]
            at = sk.u_pos[i] - sk.u_dir[i] * rng.uniform(0.01, 0.10, len(i))[:, None] + rng.normal(0, 0.01, (len(i), 3)) - (0, 0, 0.012)
            d = unit(np.array([0, 0, -1.0]) + rng.normal(0, 0.16, (len(i), 3)))
            cones(plant.leaf, "spruce", at, d, rng.uniform(0.040, 0.062, len(i)), rng.uniform(0.019, 0.027, len(i)), rng.uniform(0.45, 0.80, len(i)), rng)
            n = len(i)
    if spec["kind"] == "lodgepole":
        i = np.nonzero(sk.alive & (sk.order >= 1) & (sk.order <= 2) & (sk.age >= 2) & (sk.age <= 9) & (sk.u_num >= 0))[0]
        w = np.clip(sk.a_light[sk.u_axis[i]], 0.05, 1)
        k = min(int(spec["height"] * 14), len(i) // 3)
        if k:
            i = rng.choice(i, k, replace=False, p=w / w.sum())
            d = unit(-sk.u_dir[i] * 0.6 + rng.normal(0, 0.5, (k, 3)) + (0, 0, -0.1))
            cones(plant.leaf, "lodgepole", sk.u_pos[i] + d * 0.004, d, rng.uniform(0.032, 0.048, k), rng.uniform(0.020, 0.030, k), rng.uniform(0.0, 0.42, k), rng, sides=5)
            n = k
    return n


def make(spec, sk=None):
    """A finished near tree: wc.Plant with its arrays, and its skeleton."""
    sk = sk or skeleton(spec)
    rng = np.random.default_rng(spec["seed"] + 1000)
    K = KIND[spec["kind"]]
    plant = wc.Plant(spec["kind"], bark_of(spec.get("bark", K["bark"])))
    count, area = needles(plant.leaf, sk, spec, rng) if not spec.get("dead") else (0, 0.0)
    tubes, twigs = wood(plant, sk, spec, rng)
    n = fruit(plant, sk, spec, rng) if not spec.get("dead") else 0
    if count:
        leaf = sk.leaf
        occ = wc.Occlusion(leaf["S"] + leaf["D"] * leaf["L"][:, None] * 0.5, leaf["area"] * K["shade"], 0.22 if sk.height > 6 else max(0.05, 0.03 * sk.height), k=0.5)
    else:
        occ = wc.Occlusion(sk.u_pos[::7], 0.002, 0.3, k=0.5)
    plant.finish(occ, leaf_floor=0.10)
    plant.occ = occ
    plant.info = {"needles": count, "needle_area_m2": round(area, 1), "shoots": twigs, "branches": tubes, "cones": n}
    return plant, sk
