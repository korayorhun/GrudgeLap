"""Tilled land: Import/World/Rural/fields/*.glb. Usage: python rural_fields.py [name ...]

plough_1..3: 2 (x) by 4 m (z) of ploughed earth, five furrow slices that run along z; barley_1..3: 2 x 2 m of young barley in drilled rows
along z, 16.7 cm apart, with the crumbled soil between them. The modules' borders are alike, so any variant may lie beside any other;
the origin is in the middle, on the ground the module is laid on (furrows run 0.01 to 0.03 m over it, ridges up to 0.25 m). plough_end:
2 by 2 m in which the furrows run out towards +z, for the field's ends."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_lib import ROOT, TAU, Mesh, blades, grid_faces, mix, noise, normals_of, smooth, stones, unit, write_glb

OUT = os.path.join(ROOT, "fields")
with open(os.path.join(ROOT, "textures", "plants_palette.json"), encoding="utf-8") as _f:
    ROW = {k: v["v"] for k, v in json.load(_f)["rows"].items()}


def blend(p, freq, common, own, size, octaves=3, rim=0.16, gain=0.5):
    """Noise that is the variant's own inside and the same for all at the module's border; periodic over size (x, z)."""
    P = (size[0], 0, size[1])
    d = np.minimum(size[0] / 2 - np.abs(p[:, 0]), size[1] / 2 - np.abs(p[:, 2]))
    k = smooth(0.0, rim, d)
    return noise(p, freq, common, octaves, gain, period=P) * (1 - k) + noise(p, freq, own, octaves, gain, period=P) * k


def ground(m, size, step, height, colour, material="W_Rural_Soil", tile=2.0, skirt=0.10, span=None):
    """The earth's skin over the module (or its stretch span = (z0, z1)), exactly to its border, with a skirt that closes the hair's
    breadth between modules."""
    lo, hi = span or (-size[1] / 2, size[1] / 2)
    nx, nz = int(round(size[0] / step)) + 1, int(round((hi - lo) / step)) + 1
    x, z = np.linspace(-size[0] / 2, size[0] / 2, nx), np.linspace(lo, hi, nz)
    X, Z = np.meshgrid(x, z, indexing="ij")
    p = np.stack([X.ravel(), np.zeros(X.size), Z.ravel()], 1)
    p[:, 1] = height(p)
    f = grid_faces(nx, nz)
    n = normals_of(p, f)
    if n[:, 1].sum() < 0:
        f, n = f[:, ::-1], -n
    # The border's normals from the heights themselves, so that no seam shows in the light.
    rim = np.flatnonzero((np.abs(np.abs(p[:, 0]) - size[0] / 2) < 1e-6) | (p[:, 2] < lo + 1e-6) | (p[:, 2] > hi - 1e-6))
    e = step
    q = p[rim]
    gx = (height(q + (e, 0, 0)) - height(q - (e, 0, 0))) / (2 * e)
    gz = (height(q + (0, 0, e)) - height(q - (0, 0, e))) / (2 * e)
    n[rim] = unit(np.stack([-gx, np.ones(len(q)), -gz], 1))
    c = colour(p, n)
    uv = p[:, [0, 2]] / tile
    m.add(material, p, f, n, uv, c, tag="earth")
    if skirt:
        idx = np.arange(nx * nz).reshape(nx, nz)
        for line, side in ((idx[0], (-1, 0, 0)), (idx[-1], (1, 0, 0)), (idx[:, 0], (0, 0, -1)), (idx[:, -1], (0, 0, 1))):
            a = p[line]
            b = a - (0, skirt, 0)
            v = np.concatenate([a, b])
            g = grid_faces(2, len(line))
            nn = np.cross(v[g[0, 1]] - v[g[0, 0]], v[g[0, 2]] - v[g[0, 0]])
            if nn @ np.array(side) < 0:
                g = g[:, ::-1]
            m.add(material, v, g, np.concatenate([n[line], n[line]]), np.concatenate([uv[line], uv[line]]), np.concatenate([c[line], c[line] * 0.8]), tag="skirt")


# ---- ploughland --------------------------------------------------------------------------------------------------------------------

FURROW = 0.40


def ploughed(name, seed, end=False):
    """Mouldboard furrows weathered for some weeks: slices turned to the right, crumbled crests, dry clods, damp dark hollows. end: the
    last two metres, where the plough was lifted."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    size = (2.0, 4.0)
    # The end piece is the module's last two metres, z = 0 .. 2 of it, sinking away; it is moved to its own middle when done.
    fade = (lambda p: 1 - smooth(0.35, 1.85, p[:, 2] + 0.22 * noise(p, (1.5, 1, 0.5), 58, 2, period=(2.0, 0, 4.0)))) if end else (lambda p: np.ones(len(p)))

    def slice_(p):
        """Profile of one furrow slice: a steep broken face to one side, a long back to the other; returns height and position in it."""
        wander = 0.030 * blend(p * (0, 0, 1) + (0.01, 0, 0), (1, 1, 0.75), 51, seed + 1, size, 2)
        u = ((p[:, 0] + 1.0 + wander) / FURROW) % 1.0
        up = smooth(0.02, 0.30, u) * (1 - smooth(0.40, 1.0, u) ** 1.25)
        return up, u

    def height(p):
        up, u = slice_(p)
        big = blend(p, (3.0, 1, 2.0), 52, seed + 2, size, 3)
        mid = blend(p, (9.5, 1, 7.5), 53, seed + 3, size, 3, gain=0.6)
        fine = blend(p, (30, 1, 30), 54, seed + 4, size, 3, gain=0.6)
        # Lumps: broken, angular, where the slice has torn.
        torn = np.abs(blend(p, (7.0, 1, 5.5), 55, seed + 5, size, 2))
        h = 0.026 + 0.150 * up + 0.030 * big * (0.4 + up) + 0.034 * mid * (0.35 + 0.9 * up) + 0.009 * fine
        h = h + 0.045 * (0.30 - torn) * up
        k = fade(p)
        return np.maximum(h, 0.004) * k + (1 - k) * (-0.030 + 0.010 * fine)

    def colour(p, n):
        up, u = slice_(p)
        f = blend(p, (2.0, 1, 2.0), 56, seed + 6, size, 3)
        g = blend(p, (24, 1, 24), 57, seed + 7, size, 2)
        # Dry and pale on the crests, damp and dark in the hollows and on the freshly fallen faces.
        dry = np.clip(0.30 + 0.62 * smooth(0.04, 0.16, p[:, 1]) + 0.22 * f + 0.10 * g, 0, 1)
        return np.clip(mix(np.array([0.45, 0.38, 0.32]), np.array([1.0, 0.92, 0.82]), dry), 0.03, 1)
    if end:
        ground(m, size, 0.0125, height, colour, span=(0.0, 2.0))
    else:
        ground(m, size, 0.0125, height, colour)
    # Clods, from peas to fists and a few heads; those by the border are everyone's.
    n = 2600
    pos, dia, tone, turn = [], [], [], []
    for who, r in (("rim", np.random.default_rng(5151)), ("own", rng)):
        q = np.stack([r.uniform(-1, 1, n), 0 * np.ones(n), r.uniform(-2, 2, n)], 1)
        d = np.clip(r.lognormal(np.log(0.028), 0.55, n), 0.010, 0.17)
        edge = np.minimum(1 - np.abs(q[:, 0]), 2 - np.abs(q[:, 2])) < 0.10
        quat = unit(r.normal(size=(n, 4)))
        t = r.uniform(0.8, 1.2, n)
        ok = edge if who == "rim" else ~edge
        # Only half the rim's clods lie on this module's side of it; the neighbour brings the others.
        up, _ = slice_(q)
        ok &= r.random(n) < (0.35 + 0.65 * up) * (0.10 + 0.90 * fade(q))
        if end:
            ok &= q[:, 2] > 0
        pos.append(q[ok]); dia.append(d[ok]); tone.append(t[ok]); turn.append(quat[ok])
    pos, dia, tone, turn = np.concatenate(pos), np.concatenate(dia), np.concatenate(tone), np.concatenate(turn)
    pos[:, 1] = height(pos) + 0.16 * dia
    dry = np.clip(0.02 + 5.0 * pos[:, 1] + 0.3 * (tone - 1), 0, 1)[:, None]
    c = mix(np.array([0.50, 0.42, 0.36]), np.array([1.0, 0.93, 0.84]), dry) * tone[:, None]
    clods(m, pos, dia, turn, np.clip(c, 0.03, 1), rng)
    # Last year's stubble turned under, sticking out here and there; a weed that has taken root.
    k = 170
    q = np.stack([rng.uniform(-0.98, 0.98, k), 0 * np.ones(k), rng.uniform(0.02 if end else -1.98, 1.98, k)], 1)
    q[:, 1] = height(q)
    a, L, tilt = rng.uniform(0, TAU, k), rng.uniform(0.05, 0.17, k), rng.uniform(-0.1, 0.75, k)
    d = np.stack([np.cos(a) * np.cos(tilt), np.sin(tilt), np.sin(a) * np.cos(tilt)], 1) * L[:, None]
    path = np.stack([q - d * 0.2, q + d * 0.4, q + d * 0.8 - (0, 0.004, 0)], 1)
    blades(m, path, rng.uniform(0.002, 0.004, k), np.where(rng.random(k) < 0.6, ROW["straw_dark"], ROW["stubble"]), rng, 1.0, thin=0.2, fold=0.5, ao=0.8, widths=np.array([1, 0.95, 0.8]), tag="straw")
    m.bake_ao(cell=0.012, reach=0.22, strength=0.9, floor=0.22, ground=False, rays=18)
    write_glb(os.path.join(OUT, name + ".glb"), m.moved(np.array([0, 0, -1.0])) if end else m)


def clods(m, at, size, turn, tone, rng, shapes=26):
    """Crumbled earth: knobbly balls, finer where they are big."""
    w, x, y, z = turn.T
    rot = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).reshape(-1, 3, 3)
    fixed = np.random.default_rng(9)
    for level, lo, hi in ((1, 0, 0.040), (2, 0.040, 0.095), (3, 0.095, 9)):
        v, f = ball(level)
        for s in range(shapes if level < 3 else 10):
            i = np.flatnonzero((size >= lo) & (size < hi) & (np.arange(len(size)) % (shapes if level < 3 else 10) == s))
            seed = 300 + s + 50 * level
            axes = fixed.uniform(0.68, 1.12, 3)
            if len(i) == 0:
                continue
            d = 1 + 0.30 * noise(v, 1.3, seed, 2) + 0.16 * noise(v, 3.6, seed + 1, 2 if level > 1 else 1)
            # Broken planes: flattened where a few random cuts pass.
            q = v * d[:, None] * axes
            for _ in range(4):
                n = unit(fixed.normal(size=3))
                h = q @ n
                q = q - n * np.maximum(h - fixed.uniform(0.55, 0.85), 0)[:, None] * 0.85
            q = q * 0.5
            nn = normals_of(q, f)
            p = np.einsum("nij,kj->nki", rot[i], q) * size[i][:, None, None] + at[i][:, None]
            n_ = np.einsum("nij,kj->nki", rot[i], nn)
            uv = q[:, [0, 2]][None] * size[i][:, None, None] / 2.0 + rng.random((len(i), 1, 2))
            shade = 1 + 0.18 * noise(v, 2.2, seed + 2, 2)
            c = tone[i][:, None] * shade[None, :, None]
            g = (f[None] + (np.arange(len(i)) * len(v))[:, None, None]).reshape(-1, 3)
            m.add("W_Rural_Soil", p.reshape(-1, 3), g, n_.reshape(-1, 3), uv.reshape(-1, 2), np.clip(c, 0, 1).reshape(-1, 3), tag="clods")


_BALLS = {}


def ball(level):
    """An icosahedron split `level` - 1 times."""
    if level not in _BALLS:
        t = (1 + 5 ** 0.5) / 2
        v = unit(np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float))
        f = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
        for _ in range(level - 1):
            e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
            key, back = np.unique(np.sort(e, 1), axis=0, return_inverse=True)
            mid = unit(v[key].mean(1))
            n, k = len(f), len(v)
            a, b, c = back[:n] + k, back[n:2 * n] + k, back[2 * n:] + k
            v = np.concatenate([v, mid])
            f = np.concatenate([np.stack([f[:, 0], a, c], 1), np.stack([f[:, 1], b, a], 1), np.stack([f[:, 2], c, b], 1), np.stack([a, b, c], 1)])
        _BALLS[level] = (v, f)
    return _BALLS[level]


# ---- barley ------------------------------------------------------------------------------------------------------------------------

def barley(name, seed, tall=0.25, cover=1.0, ruts=()):
    """Barley some five weeks up: tillers of four to six leaves, the youngest upright, the older ones arched over and yellowing. cover: the share of the seed that came up, in patches; ruts: metres
    from the module's middle where the sprayer's wheels have run up and down the field since spring."""
    rng, own = np.random.default_rng(seed), np.random.default_rng(seed + 50)
    m = Mesh(name)
    size = (2.0, 2.0)
    rows = (np.arange(12) + 0.5) / 12 * 2.0 - 1.0

    def track(p):
        """1 in a wheel's rut, 0 beside it."""
        return np.max([np.exp(-(np.abs(p[:, 0] - r) / 0.17) ** 4) for r in ruts], 0) if len(ruts) else np.zeros(len(p))

    def height(p):
        near = np.abs(p[:, 0:1] - rows[None]).min(1)
        ridge = np.exp(-(near / 0.035) ** 2)
        pressed = track(p)
        return 0.004 + (0.010 * ridge + 0.013 * blend(p, (5, 1, 4), 61, seed + 1, size, 3) + 0.007 * blend(p, (22, 1, 22), 62, seed + 2, size, 3, gain=0.6)) * (1.0 - 0.7 * pressed) - 0.012 * pressed

    def colour(p, n):
        f = blend(p, (3, 1, 3), 63, seed + 3, size, 3)
        near = np.abs(p[:, 0:1] - rows[None]).min(1)
        # Shaded and moister under the leaves; a dry crust between the rows.
        c = mix(np.array([0.78, 0.70, 0.62]), np.array([0.98, 0.90, 0.80]), np.clip(0.5 + 0.8 * f, 0, 1))
        return c * (1 - 0.30 * np.exp(-(near / 0.045) ** 2) * (1.0 - track(p)) - 0.10 * track(p))[:, None]
    ground(m, size, 0.020, height, colour, skirt=0.06)
    k = 900
    q = np.stack([rng.uniform(-0.985, 0.985, k), 0 * np.ones(k), rng.uniform(-0.985, 0.985, k)], 1)
    q[:, 1] = height(q)
    d = np.clip(rng.lognormal(np.log(0.014), 0.5, k), 0.006, 0.05)
    clods(m, q + np.stack([0 * d, 0.15 * d, 0 * d], 1), d, unit(rng.normal(size=(k, 4))), np.array([0.93, 0.84, 0.74]) * rng.uniform(0.75, 1.15, (k, 1)), rng, 10)
    # Plants: about 11 cm of row each... drilled thick, so tillers stand every 1.5 cm, with gaps where the drill skipped.
    z0 = np.arange(-1, 1, 0.0215)
    X, Z = np.meshgrid(rows, z0, indexing="ij")
    p = np.stack([X.ravel(), 0 * X.ravel(), Z.ravel()], 1)
    n = len(p)
    p = p + rng.normal(0, 1, (n, 3)) * (0.008, 0, 0.008)
    vigour = 1 + 0.20 * blend(p, (1.5, 1, 1.5), 64, seed + 4, size, 2)
    gap = noise(p, (6, 1, 2.0), 65, 2, period=(2, 0, 2))
    ok = (gap > -0.72) & (rng.random(n) < 0.96)
    if cover < 1.0:
        came = cover + 0.40 * noise(p, (1.5, 1, 1.5), 66, 2, period=(2, 0, 2))
        ok &= own.random(n) < np.clip(came, 0.04, 1.0)
        vigour = vigour * np.clip(0.62 + 0.5 * came, 0.5, 1.0)
    if len(ruts):      # a few blades live on in the rut, trodden down
        ok &= own.random(n) > 1.05 * track(p) - 0.02
        vigour = vigour * (1.0 - 0.5 * track(p))
    p, vigour = p[ok], vigour[ok]
    p[:, 1] = height(p) - 0.004
    n = len(p)
    H = tall * vigour * np.clip(rng.normal(1, 0.10, n), 0.65, 1.25)
    count = 5
    who = np.repeat(np.arange(n), count)
    leaf = np.tile(np.arange(count), n)                                  # 0 the oldest, lowest
    N = len(who)
    keep = ~((leaf == 0) & (rng.random(N) < 0.35)) & ~((leaf == 4) & (rng.random(N) < 0.2))
    who, leaf = who[keep], leaf[keep]
    N = len(who)
    age = 1 - leaf / 4.0
    spin = rng.uniform(0, TAU, n)
    a = spin[who] + leaf * np.pi + rng.normal(0, 0.45, N)                 # leaves stand opposite each other
    L = H[who] * np.array([0.42, 0.72, 0.95, 1.00, 0.82])[leaf] * rng.uniform(0.85, 1.15, N)
    start = H[who] * np.array([0.03, 0.10, 0.19, 0.30, 0.40])[leaf]
    rise = np.radians(np.array([38, 48, 60, 70, 82])[leaf] + rng.normal(0, 7, N))
    droop = np.array([2.6, 2.6, 2.1, 1.4, 0.5])[leaf] * rng.uniform(0.6, 1.35, N)
    s = np.linspace(0, 1, 7)
    ang = rise[:, None] - droop[:, None] * s[None] ** 1.7
    seg = L[:, None] / 6
    hx = np.concatenate([np.zeros((N, 1)), np.cumsum(np.cos(0.5 * (ang[:, 1:] + ang[:, :-1])) * seg, 1)], 1)
    hy = np.concatenate([np.zeros((N, 1)), np.cumsum(np.sin(0.5 * (ang[:, 1:] + ang[:, :-1])) * seg, 1)], 1)
    # A half turn along the leaf, clockwise as barley's.
    sway = 0.10 * L[:, None] * rng.normal(0, 1, N)[:, None] * s[None] ** 2
    tillt = rng.normal(0, 0.06, (n, 2))
    base = p[who] + np.stack([np.cos(a) * 0.003 + tillt[who, 0] * start, start, np.sin(a) * 0.003 + tillt[who, 1] * start], 1)
    path = np.stack([base[:, :1] + hx * np.cos(a)[:, None] - sway * np.sin(a)[:, None], base[:, 1:2] + hy, base[:, 2:] + hx * np.sin(a)[:, None] + sway * np.cos(a)[:, None]], -1)
    path[..., 1] = np.maximum(path[..., 1], 0.006)
    top = tall * 1.35
    side0 = np.stack([-np.sin(a), 0 * a, np.cos(a)], 1)
    v = s
    width = np.minimum(1, 0.55 + 2.2 * v) * np.clip(1 - v ** 2.4, 0.04, 1)
    old = age > 0.9
    sick = old & (rng.random(N) < 0.55)
    if cover < 1.0:
        sick |= own.random(N) < 0.35 * (1.0 - cover)
    row = np.where(sick, ROW["grass_dry"], np.where(rng.random(N) < 0.10 + 0.12 * age, ROW["grass_green"], np.where(leaf >= 3, ROW["barley_tip"], ROW["barley"])))
    low = np.clip(path[..., 1] / (0.75 * tall), 0, 1)
    ao = 0.16 + 0.84 * low ** 1.2      # its dark feet show between the tips
    blades(m, path, rng.uniform(0.0065, 0.0105, N) * (0.75 + 0.25 * leaf / 4), row, rng, top, thin=0.42, fold=0.38, side=side0, ao=ao, indiv=np.clip(rng.normal(0.5, 0.22, N), 0, 1), widths=width, tag="leaves")
    # The sheaths: a slender stem per tiller.
    f = np.linspace(0, 1, 4)
    h = H * 0.42
    path = p[:, None] + np.stack([tillt[:, :1] * h[:, None] * f, h[:, None] * f, tillt[:, 1:] * h[:, None] * f], -1)
    for turn in (0.0, np.pi / 2):
        sd = np.stack([np.cos(spin + turn), 0 * spin, np.sin(spin + turn)], 1)
        blades(m, path, np.full(n, 0.0042), ROW["barley_tip"], rng, top, thin=0.35, fold=0.75, side=sd, ao=0.35 + 0.65 * np.clip(path[..., 1] / (0.75 * tall), 0, 1), widths=np.array([1.0, 0.95, 0.8, 0.5]), tag="stems")
    m.bake_ao(cell=0.020, reach=0.12, strength=0.6, floor=0.35, ground=False, rays=12, only=("W_Rural_Soil",))
    write_glb(os.path.join(OUT, name + ".glb"), m)


THINGS = {
    "plough_1": lambda n: ploughed(n, 901),
    "plough_2": lambda n: ploughed(n, 902),
    "plough_3": lambda n: ploughed(n, 903),
    "plough_end": lambda n: ploughed(n, 904, end=True),
    "barley_1": lambda n: barley(n, 911),
    "barley_2": lambda n: barley(n, 912, tall=0.265),
    "barley_3": lambda n: barley(n, 913, tall=0.235),
    "barley_4": lambda n: barley(n, 914, tall=0.215, cover=0.42),
    "barley_5": lambda n: barley(n, 915, tall=0.245, ruts=(-0.78, 0.78)),
}

if __name__ == "__main__":
    print("fields")
    for name, make in THINGS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]:
            make(name)
