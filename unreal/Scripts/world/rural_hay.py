"""Hay: Import/World/Rural/hay/*.glb. Usage: python rural_hay.py [name ...]

round_1..5: big round bales, 1.55 m across, 1.5 m long, lying on their side with the axis along x; the origin is on the ground under the
middle. square_1..3: small square bales, 0.95 (x) by 0.46 by 0.36 m; square_3 has burst. stubble_1..3: 2 x 2 m of mown meadow that
tile in both directions. windrow_1..3: 2 m of raked hay that tile along z. All of it is real straw: every stalk is a folded strip in
W_Rural_Plants; G (wind) is 0 on the bales and small in the stubble, which is stiff."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_lib import ROOT, TAU, Mesh, blades, curve, grid_faces, grid_line, mix, noise, normals_of, smooth, tube, unit, write_glb

OUT = os.path.join(ROOT, "hay")
with open(os.path.join(ROOT, "textures", "plants_palette.json"), encoding="utf-8") as _f:
    ROW = {k: v["v"] for k, v in json.load(_f)["rows"].items()}


def body(m, p, rows, cols, row, indiv, ao, wrap=False, outward=None, tag="body"):
    """The dark mass under the loose straw: a grid in the plants' material."""
    p = np.asarray(p, float).reshape(-1, 3)
    f = grid_faces(rows, cols, wrap)
    n = normals_of(p, f)
    if outward is not None and (n * outward(p)).sum() < 0:
        f, n = f[:, ::-1], -n
    k = len(p)
    c = np.stack([np.full(k, 0.5), np.zeros(k), np.zeros(k), np.broadcast_to(ao, (k,))], 1)
    uv1 = np.stack([np.broadcast_to(indiv, (k,)), np.full(k, ROW[row])], 1)
    return m.add("W_Rural_Plants", p, f, n, np.zeros((k, 2)) + 0.5, c, uv1, tag=tag)


def pick(rng, n, **share):
    """A palette row for each of n stalks, by weight."""
    names = list(share)
    w = np.array([share[k] for k in names], float)
    return np.array([ROW[k] for k in names])[rng.choice(len(names), n, p=w / w.sum())]


def stalks(m, q, normal, rng, row, ao, width=(0.0022, 0.0055), roll=40, thin=0.25, indiv=None, height=None, tag="straw"):
    """Stalks and leaves of dry grass along the paths q (n, k, 3), their flat side turned towards `normal` give or take `roll` degrees."""
    n = len(q)
    t = unit(q[:, -1] - q[:, 0])
    s = unit(np.cross(t, normal))
    a = np.radians(rng.normal(0, roll, n))[:, None]
    s = s * np.cos(a) + np.cross(t, s) * np.sin(a)
    w = width[0] + (width[1] - width[0]) * rng.random(n) ** 1.8
    k = q.shape[1]
    # Stalks keep their width, leaves taper.
    leaf = rng.random(n) < 0.45
    v = np.linspace(0, 1, k)
    widths = np.where(leaf[:, None], np.clip(1.25 - 0.95 * v ** 1.5, 0.15, 1), 0.72 - 0.10 * v)
    return blades(m, q, w, row, rng, height, thin=thin, fold=0.42, side=s, ao=ao, indiv=rng.random(n) if indiv is None else indiv, widths=widths, tag=tag)


# ---- round bales -------------------------------------------------------------------------------------------------------------------

def round_bale(name, seed, mixture, wraps, twine, loose=1.0, sink=0.055, lean=0.0, wear=0.0):
    """Hay rolled up in a belt baler: stalks run round it, twine bites into it, its ends show the coil."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    r, half = 0.785, 0.745
    rings = np.linspace(-half + 0.05, half - 0.05, wraps) + rng.normal(0, 0.008, wraps)

    def radius(a, x):
        w = np.stack([np.cos(a) * 1.3, np.sin(a) * 1.3, x], -1)
        d = r + 0.026 * noise(w.reshape(-1, 3), (1.1, 1.1, 1.7), seed + 1, 3).reshape(np.shape(a))
        d = d + 0.011 * noise(w.reshape(-1, 3), (5, 5, 9), seed + 2, 2).reshape(np.shape(a))
        bite = np.exp(-((x[..., None] - rings) / 0.017) ** 2).max(-1)
        return d - 0.017 * bite - 0.085 * np.clip((np.abs(x) - half + 0.11) / 0.11, 0, 1) ** 2.2

    def face(rho, a, s):
        w = np.stack([np.cos(a) * rho, np.sin(a) * rho, 0 * a + s], -1).reshape(-1, 3)
        coil = np.sin(TAU * (rho / 0.070 + a / TAU + 0.35 * noise(w, 2.2, seed + 3, 2).reshape(np.shape(a))))
        return half + 0.014 * coil + 0.030 * noise(w, 2.6, seed + 4, 3).reshape(np.shape(a)) - 0.10 * smooth(0.60, 0.79, rho) ** 1.6 + 0.018 * (1 - rho / r)

    def settle(p):
        """Its own weight: flat below, a little broader low down."""
        p = p.copy()
        y = p[..., 1] + r - sink
        p[..., 2] = p[..., 2] * (1 + 0.045 * np.exp(-np.clip(y, 0, None) / 0.30)) + lean * (y - 0.7)
        p[..., 1] = 0.5 * (y + np.sqrt(y * y + 0.030 ** 2)) - 0.004
        return p
    # The mass.
    a, xs = np.linspace(0, TAU, 121), np.linspace(-half + 0.050, half - 0.050, 61)
    A, X = np.meshgrid(a, xs, indexing="ij")
    R = radius(A, X) - 0.017
    body(m, settle(np.stack([X, R * np.cos(A), R * np.sin(A)], -1)), 121, 61, "hay_gold", 0.05, 0.42, outward=lambda p: p * (0, 1, 1) - (0, 0.72, 0))
    rho = np.concatenate([[0.002], np.linspace(0.03, 0.775, 22)])
    P, A2 = np.meshgrid(rho, a, indexing="ij")
    for s in (-1, 1):
        x = face(P, A2, s) - 0.018
        body(m, settle(np.stack([s * x, P * np.cos(A2), P * np.sin(A2)], -1)), 23, 121, "hay_gold", 0.05, 0.36, outward=lambda p: p * 0 + (s, 0, 0))
    # Stalks round the drum.
    n = int(24500 * (0.92 + 0.08 * loose))
    k = 3
    t = np.linspace(-0.5, 0.5, k)
    a0, x0 = rng.uniform(0, TAU, n), rng.uniform(-half + 0.022, half - 0.022, n)
    pitch = np.radians(np.where(rng.random(n) < 0.16, rng.uniform(-90, 90, n), rng.normal(0, 17, n)))
    length = np.clip(rng.lognormal(np.log(0.185), 0.45, n), 0.05, 0.50)
    s = t[None] * length[:, None]
    bend = rng.normal(0, 0.9, n)[:, None] * s ** 2
    aa = a0[:, None] + (s * np.cos(pitch)[:, None] - bend * np.sin(pitch)[:, None]) / r
    xx = np.clip(x0[:, None] + s * np.sin(pitch)[:, None] + bend * np.cos(pitch)[:, None], -half - 0.03, half + 0.03)
    deep = rng.random(n) ** 0.8
    lift = rng.exponential(0.0045, n) + np.where(rng.random(n) < 0.030 * loose, rng.uniform(0.02, 0.085, n), 0)
    rr = radius(aa, xx) - 0.016 + 0.020 * deep[:, None] + lift[:, None] * (2 * np.clip(t * rng.choice([-1, 1], (n, 1)), 0, 1)) ** 1.7
    q = settle(np.stack([xx, rr * np.cos(aa), rr * np.sin(aa)], -1))
    out = np.stack([0 * a0, np.cos(a0), np.sin(a0)], 1)
    # Weather bleaches the top; below and beside the twine it stays golden.
    sky = smooth(-0.1, 0.9, np.cos(a0) + 0.5 * noise(np.stack([np.cos(a0), np.sin(a0), x0], 1), 2.2, seed + 5, 2)) * (0.65 + 0.35 * wear)
    row = np.where(rng.random(n) < sky * 0.75, ROW["hay_weathered"], pick(rng, n, **mixture))
    near = np.exp(-(q[:, 1, 1] / 0.16) ** 2)
    ao = (0.72 + 0.28 * deep) * (1 - 0.35 * near)
    stalks(m, q, out, rng, row, ao[:, None] * np.ones((n, k)))
    # The ends: stalks laid round the coil, and a stubble of broken ones that point outwards.
    n = 6400
    for s_ in (-1, 1):
        rho, a0 = 0.785 * np.sqrt(rng.random(n)), rng.uniform(0, TAU, n)
        pitch = np.radians(np.where(rng.random(n) < 0.2, rng.uniform(-90, 90, n), rng.normal(0, 22, n)))
        length = np.clip(rng.lognormal(np.log(0.115), 0.45, n), 0.04, 0.32) * (0.45 + 0.55 * smooth(0.05, 0.35, rho))
        s = t[None] * length[:, None]
        turn = s * np.cos(pitch)[:, None] / np.maximum(rho, 0.10)[:, None]
        rr = np.clip(rho[:, None] + s * np.sin(pitch)[:, None], 0.004, 0.80)
        aa = a0[:, None] + turn
        deep = rng.random(n) ** 0.8
        lift = rng.exponential(0.005, n) + np.where(rng.random(n) < 0.04 * loose, rng.uniform(0.02, 0.07, n), 0)
        x = face(rr, aa, s_) - 0.016 + 0.020 * deep[:, None] + lift[:, None] * (2 * np.clip(t, 0, 1)) ** 1.7
        q = settle(np.stack([s_ * x, rr * np.cos(aa), rr * np.sin(aa)], -1))
        coil = 0.5 + 0.5 * np.sin(TAU * (rho / 0.070 + a0 / TAU + 0.35 * noise(np.stack([np.cos(a0) * rho, np.sin(a0) * rho, 0 * a0 + s_], -1), 2.2, seed + 3, 2)))
        ao = (0.56 + 0.22 * deep + 0.22 * coil) * (1 - 0.35 * np.exp(-(q[:, 1, 1] / 0.16) ** 2))
        stalks(m, q, np.array([s_, 0, 0.0]) * np.ones((n, 3)), rng, pick(rng, n, **mixture), ao[:, None] * np.ones((n, k)))
        c = 2300
        rho, a0 = 0.78 * np.sqrt(rng.random(c)), rng.uniform(0, TAU, c)
        base = np.stack([s_ * (face(rho, a0, s_) - 0.018), rho * np.cos(a0), rho * np.sin(a0)], 1)
        d = unit(np.stack([s_ * rng.uniform(0.35, 1.0, c), rng.normal(0, 0.55, c), rng.normal(0, 0.55, c)], 1)) * rng.uniform(0.018, 0.055, c)[:, None]
        q = settle(np.stack([base, base + d * 0.55, base + d + np.stack([0 * a0, -0.004 - 0 * a0, 0 * a0], 1)], 1))
        stalks(m, q, rng.normal(size=(c, 3)), rng, pick(rng, c, **mixture), np.array([[0.62, 0.90, 1.0]]) * np.ones((c, 1)), width=(0.0018, 0.0036))
    # Twine, round after round, now and then crossing.
    col = np.array(twine)
    for i, x in enumerate(rings):
        a = np.linspace(0, TAU, 65)
        w = x + 0.010 * noise(np.stack([np.cos(a), np.sin(a), 0 * a + i], 1), 1.2, seed + 6, 2)
        if i and rng.random() < 0.22:
            w = w + (rings[i - 1] - x) * smooth(0.55, 0.75, a / TAU) * (1 - smooth(0.85, 1.0, a / TAU))
        rr = radius(a, w) + 0.0062
        q = settle(np.stack([w, rr * np.cos(a), rr * np.sin(a)], -1))
        tube(m, "W_Rural_Paint", q, 0.0024, 5, col * rng.uniform(0.8, 1.15), up=(1, 0, 0), caps=False, tag="twine")
    # What has fallen off lies round its foot.
    litter(m, rng, int(900 * loose), lambda c: np.stack([rng.uniform(-half - 0.16, half + 0.16, c), 0 * np.ones(c), rng.choice([-1, 1], c) * (0.30 + np.abs(rng.normal(0, 0.22, c)))], 1), mixture)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def litter(m, rng, n, where, mixture, up=0.012, ao=0.85, length=0.11):
    """Loose stalks lying about on the ground."""
    if n < 1:
        return
    c = where(n)
    a = rng.uniform(0, TAU, n)
    L = np.clip(rng.lognormal(np.log(length), 0.5, n), 0.03, 0.40)
    s = np.linspace(-0.5, 0.5, 3)[None] * L[:, None]
    bend = rng.normal(0, 1.4, n)[:, None] * s ** 2
    q = np.stack([c[:, :1] + s * np.cos(a)[:, None] - bend * np.sin(a)[:, None], c[:, 1:2] + rng.uniform(0.001, up, (n, 1)) + rng.uniform(0, 0.012, (n, 1)) * (np.linspace(-1, 1, 3)[None] ** 2) * rng.random((n, 1)), c[:, 2:3] + s * np.sin(a)[:, None] + bend * np.cos(a)[:, None]], -1)
    stalks(m, q, np.array([0, 1.0, 0]) * np.ones((n, 3)), rng, pick(rng, n, **mixture), ao * np.ones((n, 3)), roll=30)


# ---- square bales ------------------------------------------------------------------------------------------------------------------

def square_bale(name, seed, mixture, twine, loose=1.0, burst=False, twist=0.0):
    """Hay pressed in slices along its length (x), tied by two twines: cut ends on one long side, folds on the other."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    X, Y, Z = 0.475, 0.18, 0.23
    slices = np.cumsum(rng.uniform(0.07, 0.115, 16)) - X
    lanes = (-0.105, 0.108)

    def shape(p, press=True):
        """From a box of half size X, Y, Z to the bale: rounded edges, bulging slices, pinched by the twine, sagging on the ground."""
        p = p.copy()
        n = p / (X, Y, Z)
        k = np.maximum(np.sum(np.abs(n) ** 7, -1, keepdims=True), 1e-9) ** (1 / 7)
        over = np.maximum(np.abs(n).max(-1, keepdims=True), 1e-9)
        p = p * (1 - 0.92 * (1 - over / k))
        d = np.abs(p[..., :1] - slices).min(-1)
        bulge = 0.016 * noise(p.reshape(-1, 3), (3.2, 2.0, 2.0), seed + 1, 2).reshape(d.shape) - 0.013 * np.exp(-(d / 0.010) ** 2)
        side = p * (0, 1, 1) / np.maximum(np.linalg.norm(p * (0, 1, 1), axis=-1, keepdims=True), 1e-6)
        p = p + side * bulge[..., None]
        if press:
            for z in lanes:
                g = np.exp(-((p[..., 2] - z) / 0.016) ** 2)
                p[..., 1] -= np.sign(p[..., 1]) * 0.015 * g * smooth(0.10, 0.16, np.abs(p[..., 1]))
                p[..., 0] -= np.sign(p[..., 0]) * 0.030 * g * smooth(0.36, 0.45, np.abs(p[..., 0]))
        p[..., 0] += 0.022 * noise(p.reshape(-1, 3), (1, 3.5, 3.5), seed + 2, 2).reshape(d.shape) * smooth(0.30, 0.46, np.abs(p[..., 0]))
        a = twist * p[..., 0] / X
        y, z = p[..., 1].copy(), p[..., 2].copy()
        p[..., 1], p[..., 2] = y * np.cos(a) - z * np.sin(a), y * np.sin(a) + z * np.cos(a)
        if burst:
            # Tied by one twine only: the free end has fanned out.
            f = smooth(-0.05, X, p[..., 0])
            p[..., 0] += 0.16 * f * (0.5 + p[..., 1] / (2 * Y))
            p[..., 1] = p[..., 1] * (1 - 0.22 * f)
            p[..., 2] = p[..., 2] * (1 + 0.24 * f)
        y = p[..., 1] + Y - 0.012
        p[..., 1] = 0.5 * (y + np.sqrt(y * y + 0.018 ** 2)) - 0.003
        return p
    faces = {"+y": (1, 1), "-y": (1, -1), "+z": (2, 1), "-z": (2, -1), "+x": (0, 1), "-x": (0, -1)}
    H = np.array([X, Y, Z])
    for key, (ax, sg) in faces.items():
        i, j = [q for q in range(3) if q != ax]
        U, V = np.meshgrid(np.linspace(-1, 1, 41 if i == 0 else 17), np.linspace(-1, 1, 17), indexing="ij")
        p = np.zeros(U.shape + (3,))
        p[..., i], p[..., j], p[..., ax] = U * H[i], V * H[j], sg * H[ax]
        nrm = np.eye(3)[ax] * sg
        body(m, shape(p * (0.965, 0.945, 0.955)), U.shape[0], 17, "hay_gold", 0.05, 0.40, outward=lambda q: np.broadcast_to(nrm, q.shape))
        count = {"+y": 4300, "-y": 900, "+z": 2600, "-z": 3600, "+x": 2000, "-x": 2000}[key]
        c = np.zeros((count, 3))
        c[:, i], c[:, j] = rng.uniform(-1, 1, count) * H[i], rng.uniform(-1, 1, count) * H[j]
        # Across the bale on top, up and down its sides, anyhow at its ends.
        main = {"+y": 2, "-y": 2, "+z": 1, "-z": 1, "+x": 2, "-x": 2}[key]
        other = i if j == main else j
        ang = np.radians(rng.normal(0, 26 if ax else 48, count))
        d = np.zeros((count, 3)); d[:, main], d[:, other] = np.cos(ang), np.sin(ang)
        L = np.clip(rng.lognormal(np.log({"+y": 0.13, "-y": 0.12, "+z": 0.06, "-z": 0.10, "+x": 0.10, "-x": 0.10}[key]), 0.45, count), 0.025, 0.34)
        k = 3
        t = np.linspace(-0.5, 0.5, k)
        q = c[:, None] + d[:, None] * (t[None] * L[:, None])[..., None]
        for ax2 in (i, j):
            q[..., ax2] = np.clip(q[..., ax2], -H[ax2] * 1.02, H[ax2] * 1.02)
        deep = rng.random(count) ** 0.8
        lift = rng.exponential(0.005, count) + np.where(rng.random(count) < 0.05 * loose, rng.uniform(0.015, 0.06, count), 0)
        q[..., ax] = sg * (H[ax] - 0.013 + 0.018 * deep[:, None] + 0 * t[None])
        q = shape(q)
        q = q + nrm * (lift[:, None] * (2 * np.clip(t, 0, 1)) ** 1.7)[..., None]
        q[..., 1] = np.maximum(q[..., 1], 0.002)
        dd = np.abs(c[:, :1] - slices).min(1)
        ao = (0.70 + 0.30 * deep) * (1 - 0.35 * np.exp(-(dd / 0.012) ** 2)) * (1 - 0.35 * np.exp(-(q[:, 1, 1] / 0.07) ** 2))
        stalks(m, q, np.broadcast_to(nrm, (count, 3)), rng, pick(rng, count, **mixture), ao[:, None] * np.ones((count, k)), width=(0.0018, 0.0046))
        if key in ("+z", "+x", "-x"):
            # The knife's side: a dense brush of cut ends.
            count = 5200 if key == "+z" else 900
            c = np.zeros((count, 3))
            c[:, i], c[:, j], c[:, ax] = rng.uniform(-1, 1, count) * H[i], rng.uniform(-1, 1, count) * H[j], sg * (H[ax] - 0.014)
            base = shape(c)
            d = unit(nrm * rng.uniform(0.5, 1.0, (count, 1)) + rng.normal(0, 0.42, (count, 3))) * rng.uniform(0.014, 0.036, (count, 1))
            q = np.stack([base, base + 0.55 * d, base + d], 1)
            q[..., 1] = np.maximum(q[..., 1], 0.002)
            stalks(m, q, rng.normal(size=(count, 3)), rng, pick(rng, count, **mixture), np.array([[0.60, 0.90, 1.0]]) * np.ones((count, 1)), width=(0.0016, 0.0034))
    for i, z in enumerate(lanes):
        if burst and i:
            # The broken twine lies loose over the bale and the ground.
            q = curve([(-0.40, 0.375, z), (-0.15, 0.372, z + 0.03), (0.05, 0.350, z + 0.07), (0.18, 0.31, z + 0.14), (0.25, 0.16, z + 0.20), (0.30, 0.02, z + 0.26), (0.42, 0.008, z + 0.24), (0.55, 0.008, z + 0.33)], step=0.012)
            q = q + 0.006 * np.stack([noise(np.stack([np.arange(len(q)) * 0.012] * 1 + [np.zeros(len(q))], 1), 9, seed + 7 + k, 2) for k in range(3)], 1) * (1, 0.3, 1)
        else:
            t = np.linspace(-1, 1, 40)
            top = np.stack([t * X, np.full(40, Y), np.full(40, z)], 1)
            down = np.stack([np.full(14, X), np.linspace(Y, -Y, 14), np.full(14, z)], 1)
            loop = np.concatenate([top, down[1:-1], top[::-1] * (1, -1, 1), down[::-1][1:-1] * (-1, 1, 1), top[:1]])
            q = shape(loop)
            n = unit(loop / (X, Y, Z)) * (1, 1, 0)
            q = q + n * 0.0035
            # Taut: straight from edge to edge.
            on = np.abs(loop[:, 1]) > Y * 0.98
            q[on, 1] = np.where(loop[on, 1] > 0, np.interp(loop[on, 0], [-X, -0.40, 0.40, X], [q[0, 1], 0.342, 0.342, q[39, 1]]), 0.003)
        tube(m, "W_Rural_Paint", q, 0.0019, 5, np.array(twine), up=(0, 0, 1), caps=False, tag="twine")
    litter(m, rng, int(500 * loose), lambda c: np.stack([rng.uniform(-0.62, 0.62 + 0.35 * burst, c), 0 * np.ones(c), rng.choice([-1, 1], c) * (0.20 + np.abs(rng.normal(0, 0.10 + 0.08 * burst, c)))], 1), mixture, length=0.08)
    if burst:
        # A slice that has fallen out in front of it.
        c = 3800
        a, rad = rng.uniform(0, TAU, c), 0.24 * np.sqrt(rng.random(c))
        at = np.stack([0.80 + rad * np.cos(a) * 1.0, 0.085 * (1 - (rad / 0.26) ** 2) * rng.random(c) ** 0.7 + 0.004, 0.02 + rad * np.sin(a) * 1.15], 1)
        litter_on(m, rng, at, mixture)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def litter_on(m, rng, at, mixture, length=0.10):
    n = len(at)
    a, tilt = rng.uniform(0, TAU, n), rng.normal(0, 0.28, n)
    L = np.clip(rng.lognormal(np.log(length), 0.45, n), 0.03, 0.3)
    d = np.stack([np.cos(a) * np.cos(tilt), np.sin(tilt), np.sin(a) * np.cos(tilt)], 1)
    s = np.linspace(-0.5, 0.5, 3)[None] * L[:, None]
    q = at[:, None] + d[:, None] * s[..., None]
    q[..., 1] = np.maximum(q[..., 1] - 0.9 * s ** 2, 0.002)
    ao = 0.45 + 0.55 * smooth(0.0, 1.0, at[:, 1] / max(at[:, 1].max(), 0.01))
    stalks(m, q, np.array([0, 1.0, 0]) * np.ones((n, 3)), rng, pick(rng, n, **mixture), ao[:, None] * np.ones((n, 3)), roll=50)


# ---- the mown meadow ---------------------------------------------------------------------------------------------------------------

def stubble(name, seed, mixture, regrowth=0.22, cover=1.0):
    """2 x 2 m of meadow after the mower: crowns of cut stalks 5 to 9 cm high, new green blades among them, clippings left behind."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    P = (2.0, 0, 2.0)
    n = 430
    c = np.stack([rng.uniform(-1, 1, n), 0 * np.ones(n), rng.uniform(-1, 1, n)], 1)
    dense = 0.5 + 0.9 * noise(c, 1.0, 91, 2, period=P)                       # the same in every variant: they meet anywhere
    c = c[rng.random(n) < np.clip(0.55 + dense, 0.25, 1)]
    each = rng.integers(7, 19, len(c))
    who = np.repeat(np.arange(len(c)), each)
    n = len(who)
    a, d = rng.uniform(0, TAU, n), np.abs(rng.normal(0, 0.020, n))
    foot = c[who] + np.stack([d * np.cos(a), 0 * a, d * np.sin(a)], 1)
    h = np.clip(rng.normal(0.066, 0.013, n) + 0.010 * noise(foot, 1.0, 92, 2, period=P), 0.025, 0.11)
    out = np.stack([np.cos(a), 0 * a, np.sin(a)], 1) * (0.10 + 5.0 * d)[:, None] + rng.normal(0, 0.10, (n, 3)) * (1, 0, 1)
    f = np.linspace(0, 1, 3)
    q = foot[:, None] + out[:, None] * (h[:, None] * f ** 1.4)[..., None] + np.array([0, 1.0, 0]) * (h[:, None] * f)[..., None] - (0, 0.004, 0)
    green = rng.random(n) < 0.16
    row = np.where(green, ROW["grass_green"], pick(rng, n, stubble=5, **mixture))
    w = rng.uniform(0.0016, 0.0032, n)
    blades(m, q, w, row, rng, 0.60, thin=0.35, fold=0.5, ao=np.array([[0.50, 0.80, 1.0]]) * np.ones((n, 1)), widths=np.array([1.15, 0.95, 0.85]), tag="stubs")
    # New blades.
    n = int(2600 * regrowth)
    k = rng.integers(len(c), size=n)
    a, h = rng.uniform(0, TAU, n), rng.uniform(0.04, 0.115, n)
    f = np.linspace(0, 1, 4)
    foot = c[k] + rng.normal(0, 0.022, (n, 3)) * (1, 0, 1)
    lean = rng.uniform(0.15, 0.7, n)[:, None] * h[:, None] * f ** 1.8
    q = np.stack([foot[:, :1] + np.cos(a)[:, None] * lean, h[:, None] * (f - 0.22 * f ** 3) - 0.003, foot[:, 2:] + np.sin(a)[:, None] * lean], -1)
    blades(m, q, rng.uniform(0.0022, 0.0042, n), np.where(rng.random(n) < 0.7, ROW["grass_green"], ROW["weed"]), rng, 0.45, thin=0.85, ao=0.5 + 0.5 * f[None] * np.ones((n, 1)), tag="regrowth")
    # Clippings, thicker where the swath lay.
    n = int(2300 * cover)
    p = np.stack([rng.uniform(-1, 1, n * 2), 0 * np.ones(n * 2), rng.uniform(-1, 1, n * 2)], 1)
    keep = rng.random(n * 2) < np.clip(0.45 + 0.75 * noise(p, (1.5, 1, 1.0), 93, 2, period=P), 0.06, 1)
    p = p[keep][:n]
    litter(m, rng, len(p), lambda c_: p, mixture, up=0.020, ao=0.78, length=0.10)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def windrow(name, seed, mixture, wide=0.60, high=0.34):
    """2 m of hay raked into a row: tangled, light, its edges thinning out over the stubble."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    P = (0, 0, 2.0)

    def lump(x, z, own, common, freq):
        """Relief that is the row's own in the middle of the module and everyone's at its ends."""
        p = np.stack([x, 0 * x, z], -1).reshape(-1, 3)
        k = smooth(1.0, 0.72, np.abs(p[:, 2]))
        return (noise(p, freq, common, 3, period=P) * (1 - k) + noise(p, freq, own, 3, period=P) * k).reshape(np.shape(x))

    def height(x, z):
        w = wide * (1 + 0.16 * lump(0 * x, z, seed + 1, 71, (1, 1, 1.5)))
        c = 0.07 * lump(0 * x, z, seed + 2, 72, (1, 1, 1.0))
        u = np.abs(x - c) / w
        return high * (1 + 0.24 * lump(x, z, seed + 3, 73, (2.0, 1, 2.0))) * np.clip(1 - u ** 2.1, 0, 1) ** 0.9
    xs, zs = np.linspace(-0.78, 0.78, 49), np.linspace(-1, 1, 61)
    U, V = np.meshgrid(xs, zs, indexing="ij")
    H = np.clip(height(U, V) - 0.050, -0.02, None)
    body(m, np.stack([U, H, V], -1), 49, 61, "hay_green", 0.05, 0.34 + 0.16 * smooth(0, 0.25, H.ravel()), outward=lambda p: p * 0 + (0, 1, 0))
    n = 17500
    # More of it where the heap is.
    x, z = np.where(rng.random(n) < 0.6, rng.uniform(-0.72, 0.72, n), np.clip(rng.normal(0, 0.42, n), -0.95, 0.95)), rng.uniform(-1, 1, n)
    h = height(x, z)
    e = 0.02
    slope = np.stack([(height(x + e, z) - height(x - e, z)) / (2 * e), 0 * x - 1, (height(x, z + e) - height(x, z - e)) / (2 * e)], 1)
    up = -unit(slope)
    a = rng.uniform(0, TAU, n)
    d = np.stack([np.cos(a), 0 * a, np.sin(a)], 1)
    d = unit(d - up * (d * up).sum(1, keepdims=True))
    L = np.clip(rng.lognormal(np.log(0.20), 0.42, n), 0.05, 0.50)
    k = 4
    t = np.linspace(-0.5, 0.5, k)
    s = t[None] * L[:, None]
    side = np.cross(up, d)
    curl = rng.normal(0, 1.6, n)[:, None] * s ** 2
    deep = rng.random(n) ** 0.75
    lift = rng.exponential(0.010, n) + np.where(rng.random(n) < 0.07, rng.uniform(0.02, 0.10, n), 0)
    base = np.stack([x, h - 0.050 + 0.055 * deep, z], 1)
    q = base[:, None] + d[:, None] * s[..., None] + side[:, None] * curl[..., None] + up[:, None] * (lift[:, None] * (2 * np.clip(t * 1.0, 0, 1)) ** 1.6 - 0.55 * s ** 2)[..., None]
    g = np.clip(height(q[..., 0], np.clip(q[..., 2], -1.3, 1.3)) - 0.045, 0.002, None)
    q[..., 1] = np.maximum(q[..., 1], g * 0.8 + 0.002)
    ao = (0.66 + 0.34 * deep) * (0.82 + 0.18 * smooth(0, 0.2, h))
    sky = rng.random(n) < 0.25 * deep
    stalks(m, q, up, rng, np.where(sky, ROW["hay_weathered"], pick(rng, n, **mixture)), ao[:, None] * np.ones((n, k)), roll=55, thin=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


GOLD = dict(hay_gold=5, hay_green=1.6, hay_weathered=2.0, straw_dark=0.35)
GREEN = dict(hay_green=3.6, hay_gold=3.6, hay_weathered=1.2, straw_dark=0.3)
GREY = dict(hay_weathered=5.0, hay_gold=2.6, hay_green=0.6, straw_dark=0.8)
SISAL, ORANGE = (0.46, 0.35, 0.20), (0.50, 0.20, 0.07)

THINGS = {
    "round_1": lambda n: round_bale(n, 801, GOLD, 17, SISAL),
    "round_2": lambda n: round_bale(n, 802, GREEN, 21, ORANGE, loose=0.8, sink=0.045, lean=0.03),
    "round_3": lambda n: round_bale(n, 803, GREY, 14, SISAL, loose=1.8, sink=0.085, lean=-0.05, wear=1.0),
    "round_4": lambda n: round_bale(n, 804, GOLD, 15, ORANGE, loose=1.5, sink=0.120, lean=0.075, wear=0.55),
    "round_5": lambda n: round_bale(n, 805, GREEN, 19, SISAL, loose=1.1, sink=0.060, lean=-0.02, wear=0.25),
    "square_1": lambda n: square_bale(n, 811, GOLD, SISAL, twist=0.05),
    "square_2": lambda n: square_bale(n, 812, GREEN, ORANGE, loose=1.4, twist=-0.09),
    "square_3": lambda n: square_bale(n, 813, GREY, SISAL, loose=2.2, burst=True),
    "stubble_1": lambda n: stubble(n, 821, dict(hay_gold=2.0, hay_weathered=1.2, straw_dark=0.4)),
    "stubble_2": lambda n: stubble(n, 822, dict(hay_gold=1.6, hay_weathered=1.6, straw_dark=0.4), regrowth=0.32, cover=0.8),
    "stubble_3": lambda n: stubble(n, 823, dict(hay_gold=2.4, hay_weathered=1.0, straw_dark=0.4), regrowth=0.14, cover=1.35),
    "windrow_1": lambda n: windrow(n, 831, GREEN),
    "windrow_2": lambda n: windrow(n, 832, GREEN, wide=0.66, high=0.30),
    "windrow_3": lambda n: windrow(n, 833, GOLD, wide=0.57, high=0.38),
}

if __name__ == "__main__":
    print("hay")
    for name, make in THINGS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]:
            make(name)
