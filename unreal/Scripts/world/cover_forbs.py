"""The plants of the verge and the wildflowers, one by one, and the litter on the ground. Built on cover_lib and cover_grass; metres, x east, y north, z up.
Sizes and habits after photographs taken in Jackson Hole and the valleys round it (Wikimedia Commons, looked at only)."""
import numpy as np

from cover_grass import Stems, Window, blades, broad, cob, flakes, frame, heads, spike, thatch
from cover_lib import UP, Mesh, across, heading, read, smooth, unit


def ring(r, n, start=None):
    """n headings round a plant by the golden angle, a little uneven."""
    return (r.uniform(0, 6.28) if start is None else start) + np.arange(n) * 2.39996 + r.normal(0, 0.18, n)


def foot(r, n, radius):
    a, q = r.uniform(0, 6.28, n), np.sqrt(r.random(n)) * radius
    return np.stack([np.cos(a) * q, np.sin(a) * q, np.zeros(n)], 1), a, q / max(radius, 1e-6)


def turned(axis, tilt, around):
    """Directions leaning by `tilt` from the axes, at the angle `around` about them."""
    e, f = frame(axis)
    return unit(axis * np.cos(tilt)[:, None] + (e * np.cos(around)[:, None] + f * np.sin(around)[:, None]) * np.sin(tilt)[:, None])


def facing(direction, up):
    """The turn about its own axis that makes a leaf growing along `direction` show its upper side to `up` (for broad(..., lift=direction))."""
    direction = unit(direction)
    e, f = frame(direction)
    away = (up * direction).sum(-1, keepdims=True) * direction - up
    return np.arctan2((away * f).sum(-1), (away * e).sum(-1))


def dome(m, base, axis, radius, height, row, u, phase, sides=8, rings=3, thin=0.2, kind="flower"):
    """Flower discs, pebbles' caps: n low domes on the points base along the axes."""
    n = len(base)
    e, f = frame(axis)
    t = np.linspace(0, 1, rings + 1)[None, :, None] * np.pi / 2
    radius, height = np.broadcast_to(radius, (n,)), np.broadcast_to(height, (n,))
    path = base[:, None] + axis[:, None] * (np.sin(t) * height[:, None, None])
    r_ = np.cos(t)[..., 0] * radius[:, None]
    r_[:, -1] = 0.0
    m.tube(path, r_, row, u, phase, thin, sides, kind=kind)


def composite(m, at, axis, rays, long, wide, disc, ray_row, disc_row, ray_u, disc_u, cone=0.25, droop=0.35, K=4, keep=1.0, green=None, layers=1, blunt=0.0):
    """Daisy heads: n heads at the points `at`, looking along `axis`; rays petals each."""
    r, n = m.rng, len(at)
    phase = r.random(n)
    e, f = frame(axis)
    for layer in range(layers):
        i = np.repeat(np.arange(n), rays)
        b = np.tile(np.arange(rays) / rays * 2 * np.pi, n) + r.normal(0, 0.10, n * rays) + r.uniform(0, 6.28, n)[i]
        on = r.random(len(i)) < keep
        i, b = i[on], b[on]
        out = e[i] * np.cos(b)[:, None] + f[i] * np.sin(b)[:, None]
        rise = np.broadcast_to(cone, (n,))[i] + r.normal(0, 0.13, len(i)) + 0.30 * layer
        d = unit(out * np.cos(rise)[:, None] + axis[i] * np.sin(rise)[:, None])
        # the petal's own frame: along d, sagging away from the axis
        side = unit(np.cross(axis[i], out))
        L = long * r.uniform(0.82, 1.12, len(i)) * (1 - 0.18 * layer)
        t = np.linspace(0, 1, K)[None, :, None]
        sag = np.broadcast_to(droop, (n,))[i] * r.uniform(0.5, 1.5, len(i))
        mid = at[i][:, None] + out[:, None] * disc * 0.75 + d[:, None] * (t * L[:, None, None]) - axis[i][:, None] * (t ** 2.2 * (sag * L)[:, None, None])
        prof = np.interp(t[0, :, 0], [0, 0.25, 0.6, 0.88, 1], [0.45, 0.88, 1.0, 0.72 if blunt else 0.80, blunt])
        a = np.linspace(-1, 1, 3)
        up = unit(np.cross(d, side))
        w = wide * r.uniform(0.8, 1.15, len(i))
        roll = r.normal(0, 0.25, len(i))
        s2 = side * np.cos(roll)[:, None] + up * np.sin(roll)[:, None]
        grid = mid[:, :, None] + s2[:, None, None] * (a[None, None, :, None] * (w[:, None] * prof[None])[..., None, None] / 2) - axis[i][:, None, None] * (np.abs(a)[None, None, :, None] * (w[:, None] * prof[None])[..., None, None] * 0.14)
        m.sheet(grid, ray_row, np.clip(np.broadcast_to(ray_u, (n,))[i] + r.normal(0, 0.10, len(i)), 0, 1), phase[i], thin=0.9, tip=blunt == 0, kind="flower")
    if disc_row:
        dome(m, at + axis * 0.001, axis, disc * r.uniform(0.9, 1.1, n), disc * 0.55, disc_row, np.clip(np.broadcast_to(disc_u, (n,)) + r.normal(0, 0.08, n), 0, 1), phase, 9, 3)
        # florets standing out of the disc
        k = 26
        i = np.repeat(np.arange(n), k)
        b, q = r.uniform(0, 6.28, len(i)), np.sqrt(r.random(len(i))) * 0.95
        base = at[i] + (e[i] * np.cos(b)[:, None] + f[i] * np.sin(b)[:, None]) * (q * disc)[:, None] + axis[i] * (disc * 0.5 * np.sqrt(1 - q ** 2 * 0.9))[:, None]
        flakes(m, base, unit(axis[i] + 0.5 * (e[i] * np.cos(b)[:, None] + f[i] * np.sin(b)[:, None]) * q[:, None]), disc * 0.42, disc * 0.20, disc_row, np.clip(np.broadcast_to(disc_u, (n,))[i] + r.normal(0, 0.18, len(i)), 0, 1), phase[i], thin=0.4, kind="flower")
    if green:
        k = 14
        i = np.repeat(np.arange(n), k)
        b = np.tile(np.arange(k) * 2.4, n)
        out = e[i] * np.cos(b)[:, None] + f[i] * np.sin(b)[:, None]
        flakes(m, at[i] - axis[i] * disc * 0.45 + out * disc * 0.45, unit(out + axis[i] * r.uniform(-0.5, 0.4, len(i))[:, None]), disc * 1.5 * r.uniform(0.7, 1.2, len(i)), disc * 0.45, green, np.clip(r.normal(0.3, 0.1, len(i)), 0, 1), phase[i], thin=0.5, kind="leaf")


# ---------------------------------------------------------------------------------------------------------------- wildflowers
def balsamroot(palette, seed, leaves=34, flowers=18, height=(0.36, 0.56), old=0.0, spread_=1.0):
    """Arrowleaf balsamroot: a mound of big silvery arrow-shaped leaves with wavy edges, bare stalks with one sunflower each."""
    m = Mesh(palette, seed)
    r = m.rng
    n = leaves
    base, a, q = foot(r, n, 0.045)
    rank = np.arange(n) / n                                                              # inner leaves stand up, outer ones lie out
    az = ring(r, n)
    long = r.uniform(0.27, 0.44, n) * spread_ * (0.80 + 0.28 * rank)
    first = 0.10 + 0.72 * rank + r.normal(0, 0.12, n)
    amount = r.uniform(0.45, 1.45, n) + 0.30 * rank
    petiole = r.uniform(0.36, 0.52, n)
    wide = r.uniform(0.085, 0.135, n) * spread_ * (0.72 + 0.38 * long / 0.4)
    tone = np.clip(r.normal(0.32, 0.10, n) + 0.32 * (r.random(n) < 0.12 + 0.4 * old) * r.random(n), 0, 0.95)
    for k in range(n):                                                                   # every leaf its own share of stalk
        c = petiole[k]
        x = np.array([0.0, 0.045, 0.11, 0.18, 0.25, 0.32, 0.39, 0.46, 0.53, 0.60, 0.67, 0.74, 0.81, 0.89, 1.0])
        at = [0.0, c * 0.5, c * 0.97] + list(c + x * (1 - c))
        stalk = 0.0052 / wide[k]
        lobe = r.uniform(0.09, 0.15)
        blade = np.interp(x, [0, 0.05, 0.13, 0.24, 0.36, 0.49, 0.62, 0.76, 0.90, 1.0], [0.36, 0.78, 1.0, 0.97, 0.86, 0.72, 0.55, 0.35, 0.14, 0.0])
        broad(m, base[k:k + 1], az[k:k + 1], first[k:k + 1], amount[k:k + 1], long[k:k + 1], wide[k:k + 1], "balsam_leaf", tone[k:k + 1], (at, [stalk * 1.6, stalk, stalk] + list(blade)),
              at=at, wide=9, crease=r.uniform(0.05, 0.36), ruffle=r.uniform(0.08, 0.15), wave=r.uniform(0.0, 0.28), twist=0.6, power=r.uniform(1.6, 2.8), sweep=([0, c * 0.97, c, c + 0.05 * (1 - c), c + 0.15 * (1 - c), 1], [0, 0, lobe, lobe * 0.85, 0.0, 0.0]),
              brown=0.10 + 0.5 * old, thin=0.70, swirl=0.35, rib=("leaf_rib", 0.35, 0.0050), veins=(0.016, 0.045))
    # stalks and heads
    n = flowers
    root, a, q = foot(r, n, 0.050)
    stems = Stems(m, root, ring(r, n), r.uniform(0.02, 0.36, n), r.uniform(-0.05, 0.40, n), r.uniform(*height, n), power=1.8)
    stems.draw(np.full(n, 0.0024), "balsam_leaf", np.clip(r.normal(0.22, 0.08, n), 0, 1), sides=5, segments=5, thin=0.1)
    p, d = stems.at(np.arange(n), r.uniform(0.25, 0.55, n))
    broad(m, p, r.uniform(0, 6.28, n), r.uniform(0.3, 0.7, n), r.uniform(0.2, 0.9, n), r.uniform(0.04, 0.09, n), r.uniform(0.007, 0.013, n), "balsam_leaf", np.clip(r.normal(0.3, 0.1, n), 0, 1), ([0, 0.3, 1], [0.5, 1, 0]), K=5, thin=0.75)
    top, axis = stems.at(np.arange(n), np.ones(n))
    out = heading(stems.turn[:, -1])
    face = unit(axis * 0.8 + 0.65 * out + r.normal(0, 0.30, (n, 3)) + UP * 0.15)
    gone = r.random(n) < old
    fresh = np.flatnonzero(~gone)
    if len(fresh):
        composite(m, top[fresh], face[fresh], 16, 0.035, 0.0150, 0.0105, "balsam_ray", "balsam_disc", np.clip(r.normal(0.40, 0.16, len(fresh)), 0, 1), r.uniform(0.0, 0.7, len(fresh)), cone=r.uniform(0.0, 0.5, len(fresh)),
                  droop=r.uniform(0.02, 0.40, len(fresh)), K=5, keep=0.96, green="balsam_leaf", blunt=0.26)
    spent = np.flatnonzero(gone)
    if len(spent):
        composite(m, top[spent], face[spent], 14, 0.026, 0.008, 0.0110, "balsam_ray", "balsam_disc", np.full(len(spent), 0.97), np.full(len(spent), 0.95), cone=-0.7, droop=0.6, K=4, keep=0.40, green="balsam_leaf")
    return m.finish()


def palmate(m, at, axis, count, long, wide, row, u, thin=0.9, cone=1.15, K=4, crease=0.22):
    """Lupine leaves: `count` leaflets round the end of a stalk like the ribs of an umbrella."""
    r, n = m.rng, len(at)
    i = np.repeat(np.arange(n), count)
    b = np.tile(np.arange(count) / count * 2 * np.pi, n) + r.normal(0, 0.09, n * count) + r.uniform(0, 6.28, n)[i]
    keep = r.random(len(i)) < 0.93
    i, b = i[keep], b[keep]
    d = turned(axis[i], np.broadcast_to(cone, (n,))[i] + r.normal(0, 0.12, len(i)), b)
    broad(m, at[i], facing(d, axis[i]) + r.normal(0, 0.25, len(i)), np.zeros(len(i)), r.uniform(-0.25, 0.55, len(i)), long[i] * r.uniform(0.8, 1.1, len(i)), wide[i], row, np.clip(u[i] + r.normal(0, 0.05, len(i)), 0, 1),
          ([0, 0.15, 0.45, 0.72, 0.92, 1], [0.12, 0.45, 0.88, 1.0, 0.55, 0.0]), K=K, crease=crease, lift=d, thin=thin, twist=0.2)


def lupine(palette, seed, stems_=9, height=(0.34, 0.56), bloom=0.75, radius=0.05):
    """Silvery lupine: several leafy stems from one crown, hand-shaped leaves, racemes of blue-violet pea flowers opening from below."""
    m = Mesh(palette, seed)
    r, n = m.rng, stems_
    root, a, q = foot(r, n, radius)
    flowering = r.random(n) < bloom
    stems = Stems(m, root, ring(r, n), 0.08 + 0.42 * q * r.uniform(0.4, 1.2, n), r.uniform(-0.35, 0.15, n), r.uniform(*height, n) * np.where(flowering, 1.0, r.uniform(0.45, 0.68, n)), power=1.5)
    stems.draw(np.full(n, 0.0021), "lupine_leaf", np.clip(r.normal(0.42, 0.08, n), 0, 1), sides=4, segments=5, thin=0.1)
    head = np.where(flowering, r.uniform(0.26, 0.40, n), 0.0)
    # leaves all along the stems, on stalks of their own
    per = 11
    i = np.repeat(np.arange(n), per)
    s = np.tile((np.arange(per) + 0.5) / per, n) * (1 - head[i]) * 0.98 + 0.03 + r.normal(0, 0.012, len(i))
    keep = r.random(len(i)) < smooth(0.02, 0.22, s) * 0.95 + 0.05
    i, s = i[keep], np.clip(s[keep], 0.02, 1)
    p, d = stems.at(i, s)
    az = np.tile(ring(r, per), n)[keep] + r.uniform(0, 6.28, n)[i]
    long = r.uniform(0.035, 0.075, len(i)) * (1.15 - 0.55 * s)
    petiole = Stems(m, p, az, r.uniform(0.55, 1.0, len(i)), r.uniform(-0.35, 0.25, len(i)), long, swirl=0.1, floor=0.003)
    tone = np.clip(r.normal(0.30, 0.09, len(i)) + 0.35 * (s < 0.18) * r.random(len(i)), 0, 0.95)
    petiole.draw(np.full(len(i), 0.0008), "lupine_leaf", tone, segments=2, thin=0.2)
    top, axis = petiole.at(np.arange(len(i)), np.ones(len(i)))
    palmate(m, top, unit(axis + UP * 0.5), 8, r.uniform(0.026, 0.046, len(i)) * (1.1 - 0.4 * s), r.uniform(0.0055, 0.0082, len(i)), "lupine_leaf", tone, thin=0.8, cone=r.uniform(0.85, 1.35, len(i)))
    # racemes
    j = np.flatnonzero(flowering)
    whorls, each = 15, 5
    i = np.repeat(j, whorls * each)
    t = np.tile(np.repeat((np.arange(whorls) + 0.4) / whorls, each), len(j)) + r.normal(0, 0.012, len(i))
    keep = r.random(len(i)) < 0.92
    i, t = i[keep], np.clip(t[keep], 0, 1)
    s = 1 - head[i] * (1 - t)
    p, d = stems.at(i, s)
    b = r.uniform(0, 6.28, len(i))
    e, f = frame(d)
    out = e * np.cos(b)[:, None] + f * np.sin(b)[:, None]
    open_ = 1 - smooth(0.70, 0.95, t)                                                    # buds at the top
    spent = smooth(0.22, 0.02, t) * (r.random(len(i)) < 0.8)
    size = 0.0112 * (0.42 + 0.58 * open_) * r.uniform(0.85, 1.15, len(i)) * (1 - 0.3 * spent)
    way = unit(out + d * (0.15 + 0.9 * (1 - open_))[:, None] - UP * (0.25 * spent)[:, None])
    seat = p + out * (0.0045 * (0.4 + 0.6 * open_))[:, None]
    u = np.clip(np.where(spent > 0.5, r.uniform(0.86, 1.0, len(i)), r.normal(0.26, 0.10, len(i)) + 0.12 * (1 - open_)), 0, 1)
    phase = stems.phase[i]
    m.spindle(seat, way, UP + 0 * way, size * 1.05, size * 0.48, size * 0.62, "lupine_flower", u, phase, thin=0.7, sides=4, at=(0.55,), kind="flower")
    big = np.flatnonzero((open_ > 0.5) & (spent < 0.5))                                  # the banner stands up behind the wings
    ban = unit(d[big] * 0.85 + way[big] * 0.55 + r.normal(0, 0.12, (len(big), 3)))
    turn = np.zeros(len(big))
    e2, f2 = frame(ban)
    want = np.cross(ban, out[big])
    turn = np.arctan2((want * f2).sum(-1), (want * e2).sum(-1))
    flakes(m, seat[big] + way[big] * (size[big] * 0.22)[:, None], ban, size[big] * 0.98, size[big] * 1.05, "lupine_flower", np.clip(u[big] + r.normal(0.12, 0.08, len(big)), 0, 0.85), phase[big], thin=0.9, kind="flower", turn=turn)
    return m.finish()


def paintbrush(palette, seed, stems_=5, height=(0.26, 0.44), tone=0.35, radius=0.03):
    """Scarlet paintbrush: straight stems with narrow leaves, the colour in the split bracts of the head."""
    m = Mesh(palette, seed)
    r, n = m.rng, stems_
    root, a, q = foot(r, n, radius)
    stems = Stems(m, root, ring(r, n), r.uniform(0.02, 0.30, n), r.uniform(-0.2, 0.15, n), r.uniform(*height, n), power=1.6)
    stems.draw(np.full(n, 0.0017), "paint_leaf", np.clip(r.normal(0.55, 0.15, n), 0, 1), sides=4, segments=4, thin=0.1)
    long = r.uniform(0.030, 0.052, n)
    head = long / stems.length
    per = 16
    i = np.repeat(np.arange(n), per)
    s = np.tile((np.arange(per) + 0.4) / per, n) * (1 - head[i])
    p, d = stems.at(i, np.clip(s + 0.04, 0, 1))
    up = s / (1 - head[i])
    broad(m, p, np.tile(ring(r, per), n) + r.uniform(0, 6.28, n)[i], r.uniform(0.45, 0.80, len(i)), r.uniform(0.0, 0.75, len(i)), r.uniform(0.034, 0.058, len(i)) * (0.75 + 0.4 * up), r.uniform(0.0050, 0.0085, len(i)), "paint_leaf",
          np.clip(r.normal(0.24, 0.10, len(i)) + 0.35 * (up > 0.85) + 0.3 * (up < 0.12), 0, 1), ([0, 0.2, 0.45, 0.8, 1], [0.6, 0.95, 1, 0.5, 0]), K=5, crease=0.18, thin=0.85)
    # bracts: each split into a long middle and two side lobes, flaring from a narrow foot; the upper ones stand up and close the flame
    k = 21
    i = np.repeat(np.arange(n), k)
    t = np.clip(np.tile((np.arange(k) + 0.3) / k, n) + r.normal(0, 0.015, n * k), 0, 1)
    p, d = stems.at(i, 1 - head[i] * (1 - t) * 0.98)
    b = np.tile(np.arange(k) * 2.39996, n) + r.normal(0, 0.2, len(i))
    open_ = r.uniform(0.75, 1.15, n)[i]
    tilt = np.interp(t, [0, 0.35, 0.8, 1], [0.95, 0.68, 0.38, 0.12]) * open_ + r.normal(0, 0.08, len(i))
    size = r.uniform(0.032, 0.043, len(i)) * np.interp(t, [0, 0.25, 0.7, 1], [0.92, 1.0, 0.84, 0.66])
    u = np.clip(tone + r.normal(0, 0.10, len(i)) + r.normal(0, 0.10, n)[i], 0, 1)
    phase = stems.phase[i]
    e, f = frame(d)
    away = e * np.cos(b)[:, None] + f * np.sin(b)[:, None]
    side = np.cross(d, away)
    for lobe, (turn_, l, w, from_) in enumerate(((0.0, 1.0, 0.0088, 0.0), (0.36, 0.60, 0.0046, 0.34), (-0.36, 0.58, 0.0046, 0.34))):
        way = unit(d * np.cos(tilt)[:, None] + away * np.sin(tilt)[:, None])
        foot_ = p + way * (size * from_)[:, None]
        way = unit(way + side * turn_)
        broad(m, foot_, facing(way, d) + r.normal(0, 0.2, len(i)), np.zeros(len(i)), r.uniform(-0.45, 0.25, len(i)), size * l, np.full(len(i), w) * r.uniform(0.85, 1.2, len(i)), "paint_bract", u,
              ([0, 0.25, 0.55, 0.8, 1], [0.35, 0.75, 1.0, 0.72, 0.0]) if lobe == 0 else ([0, 0.4, 0.7, 1], [0.9, 1.0, 0.7, 0.0]), K=6 if lobe == 0 else 4, crease=0.25, lift=way, thin=0.8, kind="flower")
    g = r.choice(len(i), n * 6, replace=False)                                           # the green beaks of the real flowers
    way = turned(d[g], tilt[g] * 0.7, b[g] + 0.3)
    m.spindle(p[g], way, UP + 0 * way, size[g] * 1.12, 0.0026, 0.0020, "mustard", np.full(len(g), 0.60), phase[g], thin=0.5, sides=4, at=(0.3, 0.8), full=(0.8, 1.0), kind="flower")
    return m.finish()


def feather(m, base, az, first, amount, long, wide, pairs, row, u):
    """Yarrow's leaf: a midrib with fine teeth on both sides, fluffy."""
    r, n = m.rng, len(base)
    stem = Stems(m, base, az, first, amount, long, power=1.4, swirl=0.25, floor=0.004)
    s = np.linspace(0, 1, 5)[None].repeat(n, 0)
    m.ribbon(read(stem.p, s), np.array([[0.0016, 0.0016, 0.0014, 0.0010, 0.0]]), across(az), row, u, stem.phase, thin=0.5, fold=0.6, kind="leaf")
    i = np.repeat(np.arange(n), pairs * 2)
    t = np.tile(np.repeat((np.arange(pairs) + 0.6) / pairs, 2), n)
    left = np.tile(np.array([1.0, -1.0]), n * pairs)
    keep = t > 0.10
    i, t, left = i[keep], t[keep], left[keep]
    p, d = stem.at(i, t)
    side = unit(np.cross(d, UP) + 1e-6) * left[:, None]
    up = np.cross(side, d) * left[:, None]
    way = unit(side + d * 0.55 + up * r.normal(0.1, 0.42, len(i))[:, None])
    flakes(m, p, way, wide[i] * 0.55 * np.interp(t, [0, 0.35, 0.75, 1], [0.5, 1, 0.8, 0.3]) * r.uniform(0.7, 1.3, len(i)), 0.0017, row, np.clip(u[i] + r.normal(0, 0.06, len(i)), 0, 1), stem.phase[i], thin=0.8, kind="leaf")


def yarrow(palette, seed, stems_=5, height=(0.30, 0.50), tone=0.15, radius=0.035, basal=12):
    """Western yarrow: feathery grey-green leaves, flat white plates of tiny heads."""
    m = Mesh(palette, seed)
    r, n = m.rng, stems_
    base, a, q = foot(r, basal, radius * 1.3)
    feather(m, base, ring(r, basal), r.uniform(0.35, 1.05, basal), r.uniform(0.1, 0.8, basal), r.uniform(0.09, 0.17, basal), r.uniform(0.018, 0.028, basal), 40, "yarrow_leaf", np.clip(r.normal(0.35, 0.12, basal), 0, 1))
    root, a, q = foot(r, n, radius)
    stems = Stems(m, root, ring(r, n), r.uniform(0.02, 0.25, n), r.uniform(-0.18, 0.12, n), r.uniform(*height, n), power=1.5)
    stems.draw(np.full(n, 0.0015), "yarrow_leaf", np.clip(r.normal(0.55, 0.1, n), 0, 1), sides=4, segments=4, to=np.full(n, 0.93), thin=0.1)
    per = 8
    i = np.repeat(np.arange(n), per)
    s = np.tile((np.arange(per) + 0.6) / per, n) * 0.85
    p, d = stems.at(i, s)
    feather(m, p, np.tile(ring(r, per), n) + r.uniform(0, 6.28, n)[i], r.uniform(0.45, 0.9, len(i)), r.uniform(0.0, 0.6, len(i)), r.uniform(0.045, 0.08, len(i)) * (1.15 - 0.6 * s), r.uniform(0.012, 0.018, len(i)), 24, "yarrow_leaf", np.clip(r.normal(0.4, 0.1, len(i)), 0, 1))
    # the plate: branches to one level, small clusters on each
    b = 15
    i = np.repeat(np.arange(n), b)
    plate = r.uniform(0.024, 0.042, n)
    a = np.tile(np.arange(b) * 2.39996, n)
    q = np.sqrt((np.tile(np.arange(b), n) + 0.35) / b)
    top, axis = stems.at(np.arange(n), np.ones(n))
    e, f = frame(unit(axis + UP * 0.6))
    flat = unit(axis + UP * 0.6)
    end = top[i] + (e[i] * np.cos(a)[:, None] + f[i] * np.sin(a)[:, None]) * (q * plate[i] * r.uniform(0.82, 1.12, len(i)))[:, None] + flat[i] * (0.011 * (1 - q ** 2) + r.normal(0, 0.0042, len(i)))[:, None]
    from_, _ = stems.at(i, 1 - (0.05 + 0.05 * q))
    m.ribbon(np.stack([from_, (from_ + end) / 2 + flat[i] * -0.004, end], 1), np.array([[0.0011, 0.0010, 0.0008]]), unit(np.cross(end - from_, r.normal(size=end.shape))), "yarrow_leaf", 0.5, stems.phase[i], thin=0.2, tip=False, kind="stem")
    k = 10
    j = np.repeat(np.arange(len(i)), k)
    a = np.tile(np.arange(k) * 2.39996, len(i)) + r.uniform(0, 6.28, len(i))[j]
    q = np.sqrt((np.tile(np.arange(k), len(i)) + 0.4) / k) * 0.0082 * r.uniform(0.75, 1.15, len(i))[j]
    head = end[j] + (e[i][j] * np.cos(a)[:, None] + f[i][j] * np.sin(a)[:, None]) * q[:, None] + flat[i][j] * (0.0035 + 0.0040 * (1 - (q / 0.0085) ** 2) + r.normal(0, 0.0010, len(j)))[:, None]
    face = unit(flat[i][j] + r.normal(0, 0.22, head.shape))
    phase = stems.phase[i][j]
    u = np.clip(tone + r.normal(0, 0.20, len(i))[j] + 0.30 * (q / 0.0085) ** 2 + r.normal(0, 0.12, len(j)), 0, 1)      # the clusters' outer flowers lie in the shade of the inner ones
    e3, f3 = frame(face)
    petals = 5
    z = np.repeat(np.arange(len(j)), petals)
    c = np.tile(np.arange(petals) / petals * 2 * np.pi, len(j)) + r.uniform(0, 6.28, len(j))[z]
    out = e3[z] * np.cos(c)[:, None] + f3[z] * np.sin(c)[:, None]
    side = np.cross(face[z], out)
    w = 0.0034
    P = np.stack([head[z] + out * 0.0004, head[z] + out * 0.0029 - side * w / 2, head[z] + out * 0.0029 + side * w / 2], 1)
    N = np.stack([face[z], unit(face[z] + out * 0.4 - side * 0.3), unit(face[z] + out * 0.4 + side * 0.3)], 1)
    m._emit("plant", P, N, np.broadcast_to(np.array([(0.5, 0.0), (0.0, 1.0), (1.0, 1.0)]), (len(z), 3, 2)), np.repeat(u[z][:, None], 3, 1), "yarrow_flower", phase[z], np.full((len(z), 3), 0.8), np.array([(0, 1, 2)])[None] + (np.arange(len(z)) * 3)[:, None, None], "flower")
    flakes(m, head + face * 0.0003, unit(face + r.normal(0, 0.3, face.shape)), 0.0022, 0.0018, "yarrow_flower", np.full(len(j), 0.93), phase, thin=0.4, kind="flower")
    return m.finish()


def lobed_leaf(m, at, axis, size, row, u, lobes=5, turn=None):
    """A geranium leaf: lobes fanned over most of a circle, each with a toothed end, lying across the end of its stalk."""
    r, n = m.rng, len(at)
    fan = np.linspace(-1.95, 1.95, lobes)
    i = np.repeat(np.arange(n), lobes)
    a = np.tile(fan, n) + r.normal(0, 0.07, n * lobes)
    e, f = frame(axis)
    t = (r.uniform(0, 6.28, n) if turn is None else turn)[i]
    out = e[i] * np.cos(a + t)[:, None] + f[i] * np.sin(a + t)[:, None]
    side = np.cross(axis[i], out)
    long = size[i] * (0.62 - 0.10 * np.abs(np.tile(fan, n)) / 1.95) * r.uniform(0.9, 1.1, len(i))
    s = np.array([0.0, 0.16, 0.38, 0.55, 0.585, 0.70, 0.735, 0.85, 0.88, 1.0])
    prof = np.array([0.06, 0.22, 0.66, 1.04, 0.66, 0.90, 0.46, 0.58, 0.24, 0.0])         # two teeth on each side of a lobe
    cup = r.uniform(-0.10, 0.22, n)[i]
    sag = r.uniform(0.10, 0.55, len(i))
    mid = at[i][:, None] + out[:, None] * (s[None, :, None] * long[:, None, None]) + axis[i][:, None] * ((cup[:, None] * s[None] - sag[:, None] * s[None] ** 2.2) * long[:, None])[..., None]
    a5 = np.linspace(-1, 1, 3)
    w = long * 0.60
    grid = mid[:, :, None] + side[:, None, None] * (a5[None, None, :, None] * (w[:, None] * prof[None])[..., None, None] / 2) + axis[i][:, None, None] * (np.abs(a5)[None, None, :, None] * (w[:, None] * prof[None])[..., None, None] * 0.10)
    tone = np.clip(np.broadcast_to(u, (n,))[i] + r.normal(0, 0.03, len(i)), 0, 1)
    m.sheet(grid, row, tone[:, None, None] + r.normal(0, 0.05, grid.shape[:3]) + np.array([-0.03, 0.09, -0.03]), np.repeat(r.random(n), lobes), thin=0.85)


def geranium(palette, seed, stems_=7, height=(0.32, 0.54), flowers=0.8, radius=0.05, basal=14):
    """Sticky geranium: a leafy bush of cleft leaves, forked stems, rose-purple flowers and the beaks they leave."""
    m = Mesh(palette, seed)
    r, n = m.rng, basal
    base, a, q = foot(r, n, radius)
    stalk = Stems(m, base, ring(r, n), r.uniform(0.15, 0.75, n), r.uniform(0.0, 0.45, n), r.uniform(0.10, 0.27, n), power=1.5)
    tone = np.clip(r.normal(0.26, 0.10, n) + 0.6 * (r.random(n) < 0.10), 0, 1)
    stalk.draw(np.full(n, 0.0013), "geranium_leaf", np.clip(tone + 0.25, 0, 0.9), segments=3, thin=0.2)
    top, axis = stalk.at(np.arange(n), np.ones(n))
    lobed_leaf(m, top, unit(axis * 0.55 + UP * 0.8 + r.normal(0, 0.18, (n, 3))), r.uniform(0.075, 0.115, n), "geranium_leaf", tone, 5)
    n = stems_
    base, a, q = foot(r, n, radius * 0.8)
    main = Stems(m, base, ring(r, n), 0.06 + 0.35 * q, r.uniform(-0.2, 0.15, n), r.uniform(*height, n) * 0.62, power=1.5)
    main.draw(np.full(n, 0.0021), "geranium_leaf", np.clip(r.normal(0.62, 0.12, n), 0, 1), sides=4, segments=4, thin=0.15)
    # leaves at the forks and along the stem
    i = np.repeat(np.arange(n), 4)
    s = np.tile(np.array([0.45, 0.72, 0.97, 1.0]), n)
    p, d = main.at(i, s)
    short = Stems(m, p, np.tile(ring(r, 4), n) + r.uniform(0, 6.28, n)[i], r.uniform(0.6, 1.1, len(i)), r.uniform(-0.3, 0.2, len(i)), r.uniform(0.015, 0.055, len(i)))
    short.draw(np.full(len(i), 0.0011), "geranium_leaf", np.full(len(i), 0.5), segments=2, thin=0.2)
    top, axis = short.at(np.arange(len(i)), np.ones(len(i)))
    lobed_leaf(m, top, unit(axis * 0.4 + UP * 0.8 + r.normal(0, 0.25, (len(i), 3))), r.uniform(0.045, 0.080, len(i)), "geranium_leaf", np.clip(r.normal(0.28, 0.1, len(i)), 0, 0.9), 5)
    # forks
    fork = 3
    i = np.repeat(np.arange(n), fork)
    p, d = main.at(i, np.ones(len(i)))
    arm = Stems(m, p, np.tile(np.arange(fork) * 2.1, n) + r.uniform(0, 6.28, n)[i] + r.normal(0, 0.3, len(i)), r.uniform(0.18, 0.62, len(i)), r.uniform(-0.35, 0.1, len(i)), main.length[i] * r.uniform(0.35, 0.65, len(i)))
    arm.draw(np.full(len(i), 0.0014), "geranium_leaf", np.clip(r.normal(0.72, 0.12, len(i)), 0, 1), segments=3, thin=0.15)
    each = 3
    j = np.repeat(np.arange(len(i)), each)
    p, d = arm.at(j, np.ones(len(j)))
    ped = Stems(m, p, np.tile(np.arange(each) * 2.2, len(i)) + r.uniform(0, 6.28, len(i))[j], r.uniform(0.15, 0.8, len(j)), r.uniform(-0.2, 0.4, len(j)), r.uniform(0.014, 0.038, len(j)))
    ped.draw(np.full(len(j), 0.0009), "geranium_leaf", np.clip(r.normal(0.75, 0.12, len(j)), 0, 1), segments=2, thin=0.15)
    top, axis = ped.at(np.arange(len(j)), np.ones(len(j)))
    state = r.random(len(j))
    phase = arm.phase[j]
    open_ = np.flatnonzero(state < flowers * 0.62)
    face = unit(axis[open_] * 0.5 + UP * 0.45 + heading(ped.turn[open_, -1]) * 0.45 + r.normal(0, 0.3, (len(open_), 3)))
    k = 5
    z = np.repeat(np.arange(len(open_)), k)
    b = np.tile(np.arange(k) / k * 2 * np.pi, len(open_)) + r.uniform(0, 6.28, len(open_))[z]
    e, f = frame(face)
    out = e[z] * np.cos(b)[:, None] + f[z] * np.sin(b)[:, None]
    side = np.cross(face[z], out)
    # Petals like a spoon with a narrow foot, a gap between one and the next and a notch in the end, in a cup that opens by age: five round ones in one plane were a disc of pink paper (0.97).
    s = np.array([0.0, 0.18, 0.42, 0.68, 0.88, 1.0])
    prof = np.array([0.14, 0.34, 0.74, 1.0, 0.92, 0.50])
    long, wide = r.uniform(0.0160, 0.0205, len(z)), r.uniform(0.0112, 0.0150, len(z))
    open_up = np.clip(r.uniform(0.10, 1.05, len(open_))[z] + r.normal(0, 0.13, len(z)), 0.0, 1.25)
    mid = top[open_][z][:, None] + out[:, None] * (s[None, :, None] * (long * np.cos(open_up))[:, None, None]) + face[z][:, None] * ((s[None] ** 1.2 * np.sin(open_up)[:, None] - 0.22 * s[None] ** 3) * long[:, None])[..., None]
    a5 = np.linspace(-1, 1, 5)
    grid = mid[:, :, None] + side[:, None, None] * (a5[None, None, :, None] * (wide[:, None] * prof[None])[..., None, None] / 2) + face[z][:, None, None] * ((np.abs(a5) ** 2 * r.uniform(0.02, 0.34, len(z))[:, None])[:, None, :, None] * (wide[:, None] * prof[None])[..., None, None])
    grid = grid - out[:, None, None] * ((np.abs(a5) < 0.2)[None, None, :, None] * (np.array([0, 0, 0, 0.0, 0.05, 0.16])[None, :, None, None] * long[:, None, None, None]))      # the notch
    grid = grid + face[z][:, None, None] * (r.normal(0, 0.045, (len(z), 6, 5)) * np.array([0, 0.2, 0.6, 1, 1.2, 1.4])[None, :, None] * long[:, None, None])[..., None]                # no petal is flat
    tone = np.clip(r.normal(0.40, 0.17, len(open_))[z] + r.normal(0, 0.10, len(z)), 0.05, 0.95)
    # Dark round the stamens, veined, pale towards the rim: what gives the flower its depth at two metres, where the shadow maps see nothing of it.
    veins = np.array([0.10, -0.12, 0.05, -0.12, 0.10])[None, None] * np.array([0.6, 1.0, 1.0, 0.7, 0.4, 0.2])[None, :, None]
    m.sheet(grid, "geranium_petal", np.clip(tone[:, None, None] + np.array([-0.55, -0.42, -0.14, 0.06, 0.18, 0.22])[None, :, None] + veins, 0, 1), phase[open_][z], thin=0.75, tip=False, kind="flower")
    z = np.repeat(np.arange(len(open_)), 10)                                             # stamens and sepals
    flakes(m, top[open_][z], unit(face[z] + r.normal(0, 0.30, (len(z), 3))), 0.0095, 0.0014, "geranium_petal", 0.0, phase[open_][z], thin=0.2, kind="flower")
    z = np.repeat(np.arange(len(open_)), 5)
    b = np.tile(np.arange(5) / 5 * 6.283 + 0.6, len(open_))
    flakes(m, top[open_][z], unit(e[z] * np.cos(b)[:, None] + f[z] * np.sin(b)[:, None] - face[z] * 0.2), 0.010, 0.0042, "geranium_leaf", 0.7, phase[open_][z], thin=0.5, kind="leaf")
    bud = np.flatnonzero((state >= flowers * 0.62) & (state < 0.80))
    m.spindle(top[bud], axis[bud], UP + 0 * axis[bud], r.uniform(0.009, 0.013, len(bud)), 0.0062, 0.0062, "geranium_leaf", np.clip(r.normal(0.68, 0.12, len(bud)), 0, 1), phase[bud], thin=0.3, sides=5, at=(0.3, 0.65), full=(1, 0.75), kind="flower")
    beak = np.flatnonzero(state >= 0.80)
    up = unit(axis[beak] + UP * 1.2)
    m.spindle(top[beak], up, UP + 0 * up, r.uniform(0.026, 0.038, len(beak)), 0.0042, 0.0042, "geranium_leaf", np.clip(r.normal(0.85, 0.08, len(beak)), 0, 1), phase[beak], thin=0.2, sides=4, at=(0.14, 0.45), full=(1, 0.42), kind="flower")
    return m.finish()


def buckwheat(palette, seed, scapes=16, height=(0.11, 0.24), tone=0.05, spread_=0.13, leaves=150):
    """Sulphur buckwheat: a low mat of small spoon leaves on woody twigs, umbels of tight little balls."""
    m = Mesh(palette, seed)
    r = m.rng
    twigs = 16
    base, a, q = foot(r, twigs, spread_ * 0.35)
    wood = Stems(m, base, a + r.normal(0, 0.5, twigs), r.uniform(0.9, 1.45, twigs), r.uniform(-0.7, -0.1, twigs), r.uniform(0.05, 0.12, twigs) * spread_ / 0.13, floor=0.004)
    wood.draw(np.full(twigs, 0.0018), "dry_stalk", r.uniform(0.3, 0.9, twigs), segments=3, thin=0.0)
    i = r.integers(0, twigs, leaves)
    p, d = wood.at(i, np.clip(r.beta(3.0, 1.0, leaves), 0, 1))
    p = p + np.concatenate([r.normal(0, 0.008, (leaves, 2)), np.zeros((leaves, 1))], 1)
    old = r.random(leaves) < 0.12
    broad(m, p, r.uniform(0, 6.28, leaves), r.uniform(0.15, 1.15, leaves), r.uniform(-0.1, 0.6, leaves), r.uniform(0.017, 0.034, leaves), r.uniform(0.0080, 0.0120, leaves), "buckwheat_leaf", np.clip(np.where(old, r.uniform(0.75, 1, leaves), r.normal(0.30, 0.13, leaves)), 0, 1),
          ([0, 0.35, 0.55, 0.78, 0.94, 1], [0.13, 0.22, 0.75, 1.0, 0.60, 0.0]), at=[0, 0.36, 0.56, 0.78, 0.94, 1], crease=0.14, thin=0.6)
    n = scapes
    base, a, q = foot(r, n, spread_ * 0.75)
    base[:, 2] = 0.012
    stems = Stems(m, base, a, 0.05 + 0.40 * q * r.uniform(0.4, 1.2, n), r.uniform(-0.25, 0.1, n), r.uniform(*height, n), power=1.4)
    stems.draw(np.full(n, 0.0011), "buckwheat_leaf", np.clip(r.normal(0.62, 0.12, n), 0, 1), segments=4, thin=0.1)
    top, axis = stems.at(np.arange(n), np.ones(n))
    k = 5                                                                                # the collar of leaves below the umbel
    i = np.repeat(np.arange(n), k)
    broad(m, top[i], np.tile(np.arange(k) * 1.257, n) + r.normal(0, 0.2, n * k), r.uniform(0.9, 1.5, n * k), r.uniform(0, 0.5, n * k), r.uniform(0.008, 0.015, n * k), r.uniform(0.003, 0.0045, n * k), "buckwheat_leaf", np.clip(r.normal(0.4, 0.1, n * k), 0, 1), ([0, 0.5, 1], [0.3, 1, 0]), K=4, thin=0.6)
    rays = 8
    i = np.repeat(np.arange(n), rays)
    b = np.tile(np.arange(rays) / rays * 6.283, n) + r.normal(0, 0.2, len(i))
    tilt = np.where(np.tile(np.arange(rays), n) == 0, 0.05, r.uniform(0.45, 1.0, len(i)))
    way = turned(unit(axis[i] + UP * 0.4), tilt, b)
    long = r.uniform(0.013, 0.026, len(i))
    end = top[i] + way * long[:, None]
    phase = stems.phase[i]
    m.ribbon(np.stack([top[i], end], 1), np.array([[0.0011, 0.0009]]), unit(np.cross(way, r.normal(size=way.shape))), "buckwheat_leaf", 0.65, phase, thin=0.2, tip=False, kind="stem")
    k = 25                                                                               # a ball of flowers on every ray
    j = np.repeat(np.arange(len(i)), k)
    z = 1 - (np.tile(np.arange(k), len(i)) + 0.5) / k * 1.55
    c = np.tile(np.arange(k) * 2.39996, len(i)) + r.uniform(0, 6.28, len(i))[j]
    up = unit(way * 0.5 + UP * 0.6)
    e, f = frame(up)
    flat = np.sqrt(np.clip(1 - z ** 2, 0, 1))
    out = unit(up[j] * z[:, None] + (e[j] * np.cos(c)[:, None] + f[j] * np.sin(c)[:, None]) * flat[:, None] + r.normal(0, 0.12, (len(j), 3)))
    u = np.clip(tone + r.normal(0, 0.05, n)[i][j] + r.normal(0, 0.08, len(j)) + 0.12 * (z < 0.1), 0, 1)
    flakes(m, end[j] + out * 0.0026, out, r.uniform(0.0042, 0.0058, len(j)), 0.0038, "buckwheat_flower", u, phase[j], thin=0.6, kind="flower")
    return m.finish()


# ---------------------------------------------------------------------------------------------------------------- the verge
def tuft(m, n, radius, long, width, row, tone, first=(0.05, 0.7), amount=(0.2, 1.1), brown=0.35, dry=0.15, segments=3, at=(0.0, 0.0)):
    r = m.rng
    root, a, q = foot(r, n, radius)
    root[:, 0] += at[0]
    root[:, 1] += at[1]
    dead = r.random(n) < dry
    blades(m, root, a + r.normal(0, 0.6, n), r.uniform(*first, n) * (0.35 + 0.9 * q), r.uniform(*amount, n), r.uniform(*long, n), r.uniform(*width, n), row, np.clip(np.where(dead, r.uniform(0.75, 1.0, n), r.normal(tone, 0.09, n)), 0, 1), segments=segments,
           broken=0.06 if segments > 3 else 0.0, brown=brown, twist=0.9, swirl=0.6)


def cheatgrass(palette, seed, culms=18, tone=0.35, height=(0.17, 0.36), radius=0.035, wind=None):
    """Cheatgrass: thin stems bowed over by one-sided, long-bristled heads that turn wine red, then straw."""
    m = Mesh(palette, seed)
    cheat_plant(m, culms, tone, height, radius, wind)
    return m.finish()


def cheat_plant(m, culms=18, tone=0.35, height=(0.17, 0.36), radius=0.035, wind=None, at=(0.0, 0.0)):
    r, n = m.rng, culms
    a = r.uniform(0, 6.28) if wind is None else wind
    root, b, q = foot(r, n, radius)
    root[:, :2] += at
    lee = a + r.normal(0, 0.55, n)
    stems = Stems(m, root, lee, r.uniform(0.0, 0.40, n), r.uniform(0.9, 1.9, n), r.uniform(*height, n), power=3.0, lean=np.stack([np.cos(b), np.sin(b)], 1) * (0.25 * q)[:, None])
    long = r.uniform(0.055, 0.105, n)
    share = 1 - long / stems.length
    u = np.clip(r.normal(tone, 0.10, n), 0, 1)
    j = np.arange(n)
    k = 15
    i = np.repeat(j, k)
    t = r.beta(1.0, 1.1, len(i))
    p, d = stems.at(i, share[i] + (1 - share[i]) * t)
    out = unit(d * 0.4 + heading(lee)[i] * 0.7 + r.normal(0, 0.30, (len(i), 3)))
    reach = r.uniform(0.010, 0.038, len(i)) * (1.15 - 0.7 * t)
    end = p + (out + np.array([0, 0, -0.75])) * reach[:, None]
    tone_ = np.clip(u[i] + r.normal(0, 0.08, len(i)), 0, 1)
    phase = stems.phase[i]
    m.ribbon(np.stack([p, end], 1), np.array([[0.0005, 0.0]]), unit(np.cross(end - p, r.normal(size=p.shape))), "cheat_head", tone_, phase, thin=0.4, fold=0.8, kind="thread")
    way = unit(np.array([0, 0, -1.0]) + heading(lee)[i] * 0.35 + r.normal(0, 0.16, (len(i), 3)))
    size = r.uniform(0.012, 0.017, len(i))
    flakes(m, end, way, size, 0.0030, "cheat_head", tone_, phase, thin=0.55)
    flakes(m, end, unit(way + r.normal(0, 0.08, way.shape)), size * 0.92, 0.0026, "cheat_head", np.clip(tone_ + 0.05, 0, 1), phase, thin=0.55)
    z = np.repeat(np.arange(len(i)), 4)                                                  # bristles
    w = unit(way[z] + r.normal(0, 0.15, (len(z), 3)))
    from_ = end[z] + way[z] * (size[z] * r.uniform(0.3, 0.8, len(z)))[:, None]
    m.ribbon(np.stack([from_, from_ + w * r.uniform(0.012, 0.019, len(z))[:, None]], 1), np.array([[0.00042, 0.0]]), unit(np.cross(w, r.normal(size=w.shape))), "cheat_head", np.clip(tone_[z] + 0.15, 0, 1), phase[z], thin=0.7, fold=0.6, kind="awn")
    stems.draw(np.full(n, 0.0006), "cheat", np.clip(u * 0.9 + 0.05, 0, 1), segments=5, thin=0.3)
    tuft(m, culms * 5, radius * 1.1, (0.04, 0.11), (0.0018, 0.0032), "cheat", np.clip(tone + 0.02, 0, 0.9), first=(0.1, 1.0), brown=0.5, dry=0.35, at=at)
    i = np.repeat(j, 2)
    p, d = stems.at(i, np.tile(np.array([0.25, 0.5]), n))
    blades(m, p, r.uniform(0, 6.28, len(i)), r.uniform(0.4, 0.9, len(i)), r.uniform(0.3, 1.4, len(i)), r.uniform(0.04, 0.085, len(i)), r.uniform(0.0018, 0.0028, len(i)), "cheat", np.clip(r.normal(tone + 0.05, 0.12, len(i)), 0, 1), segments=3, broken=0, brown=0.5)


def foxtail(palette, seed, culms=16, tone=0.35, height=(0.24, 0.46), radius=0.045, green=0.3):
    """Foxtail barley: tufts of nodding, silky brushes."""
    m = Mesh(palette, seed)
    r, n = m.rng, culms
    a = r.uniform(0, 6.28)
    root, b, q = foot(r, n, radius)
    lee = a + r.normal(0, 0.8, n)
    stems = Stems(m, root, lee, r.uniform(0.0, 0.25, n), r.uniform(0.35, 1.15, n), r.uniform(*height, n), power=3.6, lean=np.stack([np.cos(b), np.sin(b)], 1) * (0.20 * q)[:, None])
    long = r.uniform(0.045, 0.080, n)
    share = 1 - long / stems.length
    u = np.clip(r.normal(tone, 0.12, n), 0, 1)
    # From some metres on a brush is drawn as a sheet or two of the awns' whole area: what they let through between them has to be missing from that area, or a pale star hangs in the grass.
    k = 130
    i = np.repeat(np.arange(n), k)
    t = np.tile((np.arange(k) + 0.5) / k, n)
    p, d = stems.at(i, share[i] + (1 - share[i]) * t)
    c = np.tile(np.arange(k) * 2.39996, n) + r.normal(0, 0.2, len(i))
    ripe = np.clip(u, 0.1, 1)[i]
    w = turned(d, (0.22 + 0.62 * ripe) * r.uniform(0.35, 1.15, len(i)) * (1.05 - 0.55 * t), c)
    size = r.uniform(0.034, 0.058, len(i)) * (1.0 - 0.25 * t)
    m.ribbon(np.stack([p, p + unit(w + d * 0.2) * size[:, None]], 1), np.array([[0.00050, 0.0]]), unit(np.cross(w, r.normal(size=w.shape))), "foxtail_awn", np.clip(u[i] + r.normal(0, 0.08, len(i)), 0, 1),
             stems.phase[i], thin=0.40, fold=0.7, kind="awn")
    k = 16
    i = np.repeat(np.arange(n), k)
    t = np.tile((np.arange(k) + 0.5) / k, n)
    p, d = stems.at(i, share[i] + (1 - share[i]) * t * 0.95)
    m.spindle(p, turned(d, r.uniform(0.1, 0.35, len(i)), np.tile(np.arange(k) * 2.4, n)), UP + 0 * d, r.uniform(0.007, 0.010, len(i)), 0.0022, 0.0018, "foxtail", np.clip(green + 0.5 * u[i], 0, 1), stems.phase[i], thin=0.4)
    stems.draw(np.full(n, 0.0009), "foxtail", np.clip(0.15 + 0.6 * u, 0, 1), segments=5, thin=0.15)
    tuft(m, culms * 7, radius * 1.15, (0.07, 0.17), (0.0022, 0.0038), "foxtail", green, brown=0.35, dry=0.20)
    i = np.repeat(np.arange(n), 2)
    p, d = stems.at(i, np.tile(np.array([0.28, 0.52]), n))
    blades(m, p, r.uniform(0, 6.28, len(i)), r.uniform(0.35, 0.8, len(i)), r.uniform(0.2, 1.1, len(i)), r.uniform(0.06, 0.11, len(i)), r.uniform(0.0022, 0.0034, len(i)), "foxtail", np.clip(r.normal(green, 0.1, len(i)), 0, 1), segments=3, broken=0, brown=0.4)
    return m.finish()


def sweet_clover(palette, seed, mains=3, height=(0.38, 0.56), radius=0.025):
    """Yellow sweet clover: wiry branched stems, small leaves in threes, thin yellow spikes."""
    m = Mesh(palette, seed)
    r, n = m.rng, mains
    root, a, q = foot(r, n, radius)
    main = Stems(m, root, ring(r, n), r.uniform(0.05, 0.45, n), r.uniform(-0.25, 0.25, n), r.uniform(*height, n), power=1.4, swirl=0.4)
    main.draw(np.full(n, 0.0021), "clover_leaf", np.clip(r.normal(0.62, 0.1, n), 0, 1), sides=4, segments=5, thin=0.1)
    per = 9
    i = np.repeat(np.arange(n), per)
    s = np.tile(np.linspace(0.18, 0.97, per), n)
    p, d = main.at(i, s)
    arm = Stems(m, p, np.tile(ring(r, per), n) + r.uniform(0, 6.28, n)[i], r.uniform(0.45, 0.85, len(i)), r.uniform(-0.55, -0.1, len(i)), r.uniform(0.09, 0.20, len(i)) * (1.15 - 0.5 * s), power=1.2)
    arm.draw(np.full(len(i), 0.0011), "clover_leaf", np.clip(r.normal(0.55, 0.1, len(i)), 0, 1), segments=3, thin=0.15)
    leafy = 5
    j = np.repeat(np.arange(len(i)), leafy)
    t = np.tile(np.linspace(0.08, 0.72, leafy), len(i)) + r.normal(0, 0.03, len(j))
    p1, d1 = arm.at(j, np.clip(t, 0, 1))
    k = r.integers(0, n, n * 9)
    p2, d2 = main.at(k, r.uniform(0.05, 0.9, len(k)))
    p, d = np.concatenate([p1, p2]), np.concatenate([d1, d2])
    c = len(p)
    pet = Stems(m, p, r.uniform(0, 6.28, c), r.uniform(0.5, 1.1, c), r.uniform(-0.2, 0.3, c), r.uniform(0.010, 0.024, c))
    pet.draw(np.full(c, 0.0005), "clover_leaf", np.full(c, 0.45), segments=2, thin=0.3)
    top, axis = pet.at(np.arange(c), np.ones(c))
    tone = np.clip(r.normal(0.32, 0.11, c) + 0.4 * (r.random(c) < 0.06), 0, 1)
    for b, more in ((0.0, 0.004), (1.9, 0.0), (-1.9, 0.0)):
        way = turned(unit(axis + UP * 0.3), r.uniform(0.7, 1.2, c), pet.turn[:, -1] + b)
        broad(m, top + axis * more, facing(way, unit(axis + UP)) + r.normal(0, 0.2, c), np.zeros(c), r.uniform(-0.2, 0.4, c), r.uniform(0.013, 0.021, c), r.uniform(0.0065, 0.0100, c), "clover_leaf", tone, ([0, 0.3, 0.65, 0.92, 1], [0.2, 0.75, 1.0, 0.6, 0]), at=[0, 0.62, 1], lift=way, thin=0.9, crease=0.12)
    # racemes end the arms and the stems
    p3, d3 = arm.at(np.arange(len(i)), np.ones(len(i)))
    p4, d4 = main.at(np.arange(n), np.ones(n))
    ends, way = np.concatenate([p3, p4]), unit(np.concatenate([d3, d4]) + UP * 0.5)
    c = len(ends)
    rac = Stems(m, ends, np.arctan2(way[:, 1], way[:, 0]), np.arccos(np.clip(way[:, 2], -1, 1)), r.uniform(-0.3, 0.2, c), r.uniform(0.035, 0.080, c))
    rac.draw(np.full(c, 0.0007), "clover_leaf", np.full(c, 0.6), segments=2, thin=0.2)
    k = 30
    j = np.repeat(np.arange(c), k)
    t = np.tile((np.arange(k) + 0.5) / k, c)
    p, d = rac.at(j, 0.12 + 0.88 * t)
    out = turned(d, np.interp(t, [0, 0.8, 1], [1.9, 1.35, 0.5]) + r.normal(0, 0.15, len(j)), np.tile(np.arange(k) * 2.4, c) + r.normal(0, 0.3, len(j)))
    flakes(m, p, out, r.uniform(0.0050, 0.0068, len(j)) * np.interp(t, [0, 0.75, 1], [1, 0.95, 0.4]), 0.0026, "clover_flower", np.clip(r.normal(0.40, 0.18, len(j)) + 0.5 * (t < 0.12), 0, 1), rac.phase[j], thin=0.7, kind="flower")
    return m.finish()


def plantain(palette, seed, rosettes=((0.0, 0.0, 1.0), (0.13, 0.05, 0.8), (-0.04, 0.14, 0.65))):
    """Broadleaf plantain: flat rosettes of ribbed, spoon-shaped leaves, pencil-thin seed spikes."""
    m = Mesh(palette, seed)
    r = m.rng
    for x, y, size in rosettes:
        n = r.integers(8, 12)
        rank = np.arange(n) / n
        petiole = 0.34
        at = [0.0, 0.17, 0.32, 0.40, 0.50, 0.63, 0.76, 0.88, 0.96, 1.0]
        base = np.stack([x + r.normal(0, 0.006, n), y + r.normal(0, 0.006, n), np.full(n, 0.002)], 1)
        wide = r.uniform(0.045, 0.068, n) * size
        broad(m, base, ring(r, n), 0.75 + 0.62 * rank + r.normal(0, 0.10, n), r.uniform(0.10, 0.75, n) * (1.1 - 0.5 * rank), r.uniform(0.10, 0.165, n) * size, wide, "plantain", np.clip(r.normal(0.30, 0.10, n) + 0.45 * (r.random(n) < 0.18), 0, 1),
              (at, [0.14, 0.11, 0.18, 0.52, 0.86, 1.0, 0.92, 0.62, 0.28, 0.0]), at=at, wide=9, crease=0.10, ruffle=0.03, ribs=0.010, brown=0.15, thin=0.7, twist=0.35, rib=("leaf_rib", 0.1, 0.0022), veins=(0.004, 0.04))
        k = r.integers(3, 7)
        stem = Stems(m, base[:1].repeat(k, 0) + r.normal(0, 0.006, (k, 3)) * [1, 1, 0], r.uniform(0, 6.28, k), r.uniform(0.15, 0.7, k), r.uniform(-0.7, -0.1, k), r.uniform(0.09, 0.19, k) * size, power=1.0)
        share = r.uniform(0.42, 0.60, k)
        u = np.clip(r.normal(0.4, 0.25, k), 0, 1)
        stem.draw(np.full(k, 0.0010), "plantain", np.full(k, 0.5), segments=4, thin=0.1)
        cob(m, stem, np.arange(k), share, "plantain_spike", u, 0.0024, 60, (0.0030, 0.0018))
    return m.finish()


def dandelion_leaf(m, base, az, first, amount, long, wide, tone):
    """Backward-pointing teeth: the edge runs out and jumps back, four or five times."""
    s, w, b = [0.0, 0.12], [0.16, 0.14], [0.0, 0.0]
    edges = np.array([0.24, 0.36, 0.48, 0.61, 0.76])
    for k, e in enumerate(edges):
        full = (0.50, 0.72, 0.92, 1.0, 0.88)[k]
        s += [e - 0.055, e, e + 0.006]
        w += [0.30, full, 0.34 + 0.05 * k]
        b += [0.0, 0.035, 0.0]
    s += [0.90, 1.0]
    w += [0.62, 0.0]
    b += [0.0, 0.0]
    broad(m, base, az, first, amount, long, wide, "dandelion", tone, (s, w), at=s, wide=3, crease=0.12, sweep=(s, b), ruffle=0.02, brown=0.12, thin=0.85, twist=0.5, floor=0.003, rib=("leaf_rib", 0.15, 0.0026))


def dandelion(palette, seed, flowers=4, globes=2, rosettes=((0.0, 0.0, 1.0), (0.10, -0.07, 0.75))):
    """Dandelion: rosettes of toothed leaves, yellow heads, grey seed globes on bare stalks."""
    m = Mesh(palette, seed)
    r = m.rng
    for x, y, size in rosettes:
        n = r.integers(11, 17)
        rank = np.arange(n) / n
        dandelion_leaf(m, np.stack([x + r.normal(0, 0.004, n), y + r.normal(0, 0.004, n), np.full(n, 0.003)], 1), ring(r, n), 0.45 + 0.85 * rank + r.normal(0, 0.08, n), r.uniform(0.0, 0.6, n), r.uniform(0.09, 0.17, n) * size, r.uniform(0.024, 0.040, n) * size,
                       np.clip(r.normal(0.30, 0.10, n) + 0.4 * (r.random(n) < 0.12), 0, 1))
    n = flowers + globes + 1
    pick_ = r.integers(0, len(rosettes), n)
    c = np.array([[q[0], q[1], 0.003] for q in rosettes])[pick_]
    tall = np.concatenate([r.uniform(0.05, 0.13, flowers), r.uniform(0.13, 0.22, globes), r.uniform(0.05, 0.10, 1)])
    stems = Stems(m, c + r.normal(0, 0.006, (n, 3)) * [1, 1, 0], r.uniform(0, 6.28, n), r.uniform(0.1, 0.65, n), r.uniform(-0.6, 0.1, n), tall, power=1.2)
    stems.draw(np.full(n, 0.0021), "dandelion", np.clip(r.normal(0.68, 0.1, n), 0, 1), sides=5, segments=4, thin=0.3)
    top, axis = stems.at(np.arange(n), np.ones(n))
    face = unit(axis + UP * 0.6 + r.normal(0, 0.15, (n, 3)))
    f = np.arange(flowers)
    for layer, (rays, rise, long) in enumerate(((26, 0.10, 0.0175), (24, 0.42, 0.0150), (20, 0.80, 0.0115), (14, 1.20, 0.0080))):
        composite(m, top[f] + face[f] * 0.002, face[f], rays, long, 0.0030, 0.0030, "dandelion_flower", None, r.uniform(0, 0.8, flowers), 0, cone=rise, droop=0.05, K=3)
    k = 12
    i = np.repeat(np.arange(n), k)
    e, g = frame(face)
    b = np.tile(np.arange(k) / k * 6.283, n)
    out = e[i] * np.cos(b)[:, None] + g[i] * np.sin(b)[:, None]
    flakes(m, top[i] - face[i] * 0.006 + out * 0.003, unit(face[i] + out * 0.35), 0.012, 0.0035, "dandelion", 0.35, stems.phase[i], thin=0.4, kind="leaf")
    g_ = np.arange(flowers, flowers + globes)
    k = 95                                                                               # the globe: every seed a thread with a small star
    i = np.repeat(g_, k)
    z = 1 - (np.tile(np.arange(k), globes) + 0.5) / k * 1.82
    a = np.tile(np.arange(k) * 2.39996, globes)
    flat = np.sqrt(np.clip(1 - z ** 2, 0, 1))
    e, f2 = frame(face[i])
    out = unit(face[i] * z[:, None] + (e * np.cos(a)[:, None] + f2 * np.sin(a)[:, None]) * flat[:, None] + r.normal(0, 0.05, (len(i), 3)))
    rad = 0.0175 * r.uniform(0.94, 1.06, len(i))
    m.ribbon(np.stack([top[i] + out * 0.002, top[i] + out * rad[:, None]], 1), np.array([[0.00030, 0.00022]]), unit(np.cross(out, r.normal(size=out.shape))), "dandelion_globe", 0.6, stems.phase[i], thin=0.8, tip=False, kind="flower")
    star = 6
    j = np.repeat(np.arange(len(i)), star)
    e, f2 = frame(out[j])
    b = np.tile(np.arange(star) / star * 6.283, len(i)) + r.uniform(0, 6.28, len(i))[j]
    way = unit((e * np.cos(b)[:, None] + f2 * np.sin(b)[:, None]) + out[j] * 0.30)
    tip = top[i][j] + out[j] * rad[j][:, None]
    m.ribbon(np.stack([tip, tip + way * 0.0052], 1), np.array([[0.00055, 0.0]]), unit(np.cross(way, out[j])), "dandelion_globe", np.clip(r.normal(0.15, 0.1, len(j)), 0, 1), stems.phase[i][j], thin=0.95, fold=0.4, kind="flower")
    dome(m, top[g_] - face[g_] * 0.001, face[g_], 0.0035, 0.003, "dry_stalk", 0.4, stems.phase[g_], 6, 2)
    return m.finish()


def mustard(palette, seed, mains=2, height=(0.40, 0.56), radius=0.02):
    """Tumble mustard: thin branched stems, a few cut leaves below, small yellow clusters above long wire-thin pods."""
    m = Mesh(palette, seed)
    r, n = m.rng, mains
    root, a, q = foot(r, n, radius)
    main = Stems(m, root, ring(r, n), r.uniform(0.02, 0.25, n), r.uniform(-0.15, 0.2, n), r.uniform(*height, n), power=1.4)
    main.draw(np.full(n, 0.0020), "mustard", np.clip(r.normal(0.42, 0.1, n), 0, 1), sides=4, segments=5, thin=0.1)
    per = 8
    i = np.repeat(np.arange(n), per)
    s = np.tile(np.linspace(0.34, 0.95, per), n)
    p, d = main.at(i, s)
    arm = Stems(m, p, np.tile(ring(r, per), n) + r.uniform(0, 6.28, n)[i], r.uniform(0.55, 0.95, len(i)), r.uniform(-0.6, -0.2, len(i)), r.uniform(0.10, 0.22, len(i)) * (1.25 - 0.7 * s), power=1.1)
    arm.draw(np.full(len(i), 0.0010), "mustard", np.clip(r.normal(0.45, 0.1, len(i)), 0, 1), segments=3, thin=0.15)
    # pinnate leaves: narrow teeth along a rib
    c = 7 * n
    k = np.repeat(np.arange(n), 7)
    p, d = main.at(k, np.tile(np.linspace(0.03, 0.62, 7), n))
    size = np.tile(np.linspace(0.11, 0.045, 7), n) * r.uniform(0.8, 1.2, c)
    rib = Stems(m, p, r.uniform(0, 6.28, c), r.uniform(0.6, 1.1, c), r.uniform(0.0, 0.8, c), size)
    rib.draw(np.full(c, 0.0008), "mustard", np.full(c, 0.4), segments=3, thin=0.3)
    j = np.repeat(np.arange(c), 14)
    t = np.tile(np.repeat((np.arange(7) + 1.0) / 7, 2), c)
    side_ = np.tile(np.array([1.0, -1.0]), c * 7)
    p, d = rib.at(j, np.clip(t, 0, 1))
    way = unit(unit(np.cross(d, UP) + 1e-6) * side_[:, None] + d * 0.7 + r.normal(0, 0.15, d.shape))
    flakes(m, p, way, size[j] * 0.30 * np.interp(t, [0, 0.4, 1], [0.5, 1, 0.5]), 0.0036, "mustard", np.clip(r.normal(0.28, 0.1, len(j)) + 0.4 * (r.random(c) < 0.3)[j], 0, 1), rib.phase[j], thin=0.8, kind="leaf")
    # tops: flower clusters; below them the pods
    ends = np.concatenate([arm.at(np.arange(len(i)), np.ones(len(i)))[0], main.at(np.arange(n), np.ones(n))[0]])
    way = np.concatenate([arm.at(np.arange(len(i)), np.ones(len(i)))[1], main.at(np.arange(n), np.ones(n))[1]])
    c = len(ends)
    k = 13
    j = np.repeat(np.arange(c), k)
    out = turned(unit(way[j] + UP * 0.4), r.uniform(0.0, 1.25, len(j)), r.uniform(0, 6.28, len(j)))
    seat = ends[j] + out * r.uniform(0.004, 0.012, len(j))[:, None]
    phase = np.concatenate([arm.phase, main.phase])[j]
    z = np.repeat(np.arange(len(j)), 4)
    e, f = frame(out[z])
    b = np.tile(np.arange(4) * 1.5708, len(j)) + r.uniform(0, 6.28, len(j))[z]
    petal = e * np.cos(b)[:, None] + f * np.sin(b)[:, None]
    want = np.cross(petal, out[z])
    e2, f2 = frame(unit(petal + out[z] * 0.35))
    flakes(m, seat[z], unit(petal + out[z] * 0.35), 0.0046, 0.0036, "mustard_flower", np.clip(r.normal(0.3, 0.2, len(z)), 0, 1), phase[z], thin=0.85, kind="flower", turn=np.arctan2((want * f2).sum(-1), (want * e2).sum(-1)))
    k = 9
    j = np.repeat(np.arange(len(i)), k)
    p, d = arm.at(j, np.tile(np.linspace(0.25, 0.92, k), len(i)))
    out = turned(d, r.uniform(0.6, 1.2, len(j)), np.tile(np.arange(k) * 2.4, len(i)) + r.uniform(0, 6.28, len(i))[j])
    pod = r.uniform(0.025, 0.055, len(j))
    m.ribbon(np.stack([p, p + out * (pod * 0.5)[:, None], p + (out + UP * 0.12) * pod[:, None]], 1), np.array([[0.0009, 0.0011, 0.0]]), unit(np.cross(out, r.normal(size=out.shape))), "mustard", np.clip(r.normal(0.5, 0.12, len(j)), 0, 1), arm.phase[j], thin=0.3, fold=0.8, kind="stem")
    return m.finish()


def dry_stalks(palette, seed, mains=5, height=(0.28, 0.56), radius=0.05):
    """Last year's weeds, dead and still standing: brown branched skeletons in a tuft of bleached grass."""
    m = Mesh(palette, seed)
    r, n = m.rng, mains
    root, a, q = foot(r, n, radius)
    main = Stems(m, root, ring(r, n), r.uniform(0.02, 0.50, n), r.uniform(-0.2, 0.25, n), r.uniform(*height, n), power=1.3, broken=0.25)
    tone = r.uniform(0.0, 0.9, n)
    main.draw(np.full(n, 0.0019), "dry_stalk", tone, sides=4, segments=5, thin=0.0)
    whole = np.flatnonzero(~np.isfinite(main.kink_at))
    if len(whole) == 0:
        whole = np.arange(n)
    per = 8
    i = np.repeat(whole, per)
    s = np.tile(np.linspace(0.45, 0.98, per), len(whole)) + r.normal(0, 0.02, len(whole) * per)
    p, d = main.at(i, np.clip(s, 0, 1))
    arm = Stems(m, p, np.tile(ring(r, per), len(whole)) + r.uniform(0, 6.28, n)[i], r.uniform(0.45, 0.9, len(i)), r.uniform(-0.55, 0.0, len(i)), r.uniform(0.04, 0.13, len(i)) * (1.4 - 0.8 * s), power=1.1)
    arm.draw(np.full(len(i), 0.0009), "dry_stalk", tone[i], segments=3, thin=0.0)
    k = 6                                                                                # empty capsules
    j = np.repeat(np.arange(len(i)), k)
    p, d = arm.at(j, np.tile(np.linspace(0.35, 1.0, k), len(i)))
    way = turned(d, r.uniform(0.2, 1.1, len(j)), r.uniform(0, 6.28, len(j)))
    m.spindle(p, way, UP + 0 * way, r.uniform(0.005, 0.009, len(j)), 0.0034, 0.0030, "dry_stalk", np.clip(tone[i][j] + r.normal(0, 0.15, len(j)), 0, 1), arm.phase[j], thin=0.1, sides=4, at=(0.6,))
    m2 = 70
    root, a, q = foot(r, m2, radius * 1.3)
    blades(m, root, a + r.normal(0, 0.6, m2), 0.15 + 1.0 * q, r.uniform(0.1, 1.0, m2), r.uniform(0.10, 0.26, m2), r.uniform(0.0016, 0.0032, m2), "straw", np.clip(r.normal(0.35, 0.18, m2), 0, 1), segments=4, broken=0.3, brown=0.1, twist=1.2, thin=0.6, kind="straw")
    tuft(m, 26, radius, (0.05, 0.13), (0.0018, 0.0030), "bluegrass", 0.25, brown=0.3, dry=0.0)
    return m.finish()


def mullein(palette, seed, height=1.35, arms=0, live=0.0):
    """Last year's stalk of common mullein by roads and yards: a grey-brown rod up to a man's chest or chin, its upper half rough with burst capsules, shrivelled leaves hanging at the foot, sometimes arms like a
    candlestick. live: the share of the leaves at the foot that are this year's, grey-green and woolly."""
    m = Mesh(palette, seed)
    r = m.rng
    K = 12
    t = np.linspace(0, 1, K)
    yaw = r.uniform(0, 6.28)
    way = np.array([np.cos(yaw), np.sin(yaw), 0.0])
    bow = np.cumsum(r.normal(0, 0.006, (K, 3)), 0) * height * np.array([1, 1, 0.0])
    main = np.array([0, 0, -0.01]) + UP * (t * height)[:, None] + way * (height * (0.05 * t + 0.09 * r.uniform(0.2, 1.0) * t ** 2.4))[:, None] + bow
    tone = r.uniform(0.35, 0.8)
    phase = r.random(1)
    rods = [(main, 0.0085 * height / 1.3, 0.44)]
    for a in range(arms):
        s = r.uniform(0.40, 0.60)
        root = np.array([np.interp(s, t, main[:, c]) for c in range(3)])
        az = yaw + a * 2.4 + r.normal(0, 0.4)
        out = np.array([np.cos(az), np.sin(az), 0.0])
        long = height * r.uniform(0.28, 0.46)
        rods.append((root + out * (0.16 * height * (1 - np.exp(-3.0 * t)))[:, None] * r.uniform(0.6, 1.1) + UP * (long * t ** 1.15)[:, None], 0.0055 * height / 1.3, 0.22))
    for path, thick, bare in rods:
        shape = np.interp(t, [0, 0.06, bare, bare + 0.06, 0.85, 1.0], [1.15, 1.0, 0.80, 1.15, 0.70, 0.0])
        m.tube(path[None], (thick * shape)[None], "dry_stalk", np.clip(tone + 0.18 * np.sin(t * 9 + seed), 0, 1)[None], phase, thin=0.0, sides=6, kind="stem")
        length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
        n = int(330 * length * (1 - bare))
        s = np.sort(np.clip(bare + (1 - bare) * r.random(n) ** 0.92, 0, 0.995))
        at = np.stack([np.interp(s, t, path[:, c]) for c in range(3)], 1)
        axis = unit(np.stack([np.interp(np.clip(s + 0.03, 0, 1), t, path[:, c]) - np.interp(np.clip(s - 0.03, 0, 1), t, path[:, c]) for c in range(3)], 1))
        e, f = frame(axis)
        a = np.arange(n) * 2.39996 + r.normal(0, 0.3, n)
        out = e * np.cos(a)[:, None] + f * np.sin(a)[:, None]
        gone = r.random(n) < 0.12 + 0.20 * np.sin(s * 21 + seed) ** 2                      # birds and frost have broken some away
        size = r.uniform(0.0085, 0.0125, n) * np.interp(s, [bare, bare + 0.1, 0.9, 1], [0.8, 1, 0.8, 0.5])
        ok = ~gone
        m.spindle((at + out * (thick * 0.75))[ok], unit(out + axis * 0.55 + r.normal(0, 0.12, out.shape))[ok], axis[ok], size[ok], size[ok] * 0.62, size[ok] * 0.62, "dry_stalk", np.clip(tone + r.normal(0.10, 0.16, n), 0, 1)[ok], phase, thin=0.0, sides=4, at=(0.45,), full=(1.0,), u_tip=np.clip(tone + r.normal(0.35, 0.2, n), 0, 1)[ok])
    # Shrivelled leaves on the lower stem, hanging, and the dead rosette.
    n = 9
    s = r.uniform(0.03, 0.42, n)
    at = np.stack([np.interp(s, t, main[:, c]) for c in range(3)], 1)
    broad(m, at, r.uniform(0, 6.28, n), r.uniform(1.6, 2.5, n), r.uniform(0.3, 1.0, n), r.uniform(0.08, 0.17, n), r.uniform(0.018, 0.035, n), "dry_stalk", r.uniform(0.0, 0.7, n), ([0, 0.2, 0.6, 1], [0.4, 0.9, 1.0, 0.0]), K=6, wide=3, crease=0.45, ruffle=0.14, twist=1.6, thin=0.3)
    n = 12
    green = r.random(n) < live
    for mine, row, u, wide, first in ((~green, "dry_stalk", r.uniform(0.15, 0.9, n), 0.30, (1.25, 1.62)), (green, "balsam_leaf", r.uniform(0.0, 0.45, n), 0.36, (0.55, 1.15))):
        k = int(mine.sum())
        broad(m, np.zeros((k, 3)) + np.array([0, 0, 0.012]), r.uniform(0, 6.28, k), r.uniform(*first, k), r.uniform(0.1, 0.7, k), r.uniform(0.12, 0.27, k), r.uniform(0.12, 0.27, k) * wide, row, u[mine], ([0, 0.12, 0.45, 0.8, 1], [0.35, 0.62, 1.0, 0.72, 0.0]), K=7, wide=5, crease=0.22, ruffle=0.10, thin=0.4)
    return m.finish()


def dock(palette, seed, stems_=3, height=(0.50, 0.82), tone=0.72, leaves=7):
    """Curly dock gone to seed: rust-brown candles of small winged fruits, long wavy leaves at the foot, half of them red or dead."""
    m = Mesh(palette, seed)
    r = m.rng
    az = ring(r, stems_)
    at = foot(r, stems_, 0.025)[0]
    st = Stems(m, at, az, r.uniform(0.02, 0.22, stems_), r.uniform(0.0, 0.30, stems_), r.uniform(*height, stems_), power=1.6)
    u = np.clip(r.normal(tone, 0.07, stems_), 0, 1)
    st.draw(np.full(stems_, 0.0030), "dead_foot", np.clip(u + 0.1, 0, 1), sides=5, segments=5, u_top=np.clip(u - 0.1, 0, 1))
    per = 15
    i = np.repeat(np.arange(stems_), per)
    s = np.clip(np.tile(np.linspace(0.40, 0.97, per), stems_) + r.normal(0, 0.02, len(i)), 0.35, 0.98)
    base, axis = st.at(i, s)
    e, f = frame(axis)
    a = np.arange(len(i)) * 2.4 + r.normal(0, 0.4, len(i))
    out = e * np.cos(a)[:, None] + f * np.sin(a)[:, None]
    long = st.length[i] * np.interp(s, [0.4, 0.55, 1.0], [0.16, 0.22, 0.05]) * r.uniform(0.7, 1.2, len(i))
    lift = unit(axis + out * r.uniform(0.25, 0.55, len(i))[:, None])
    k = 74
    j = np.repeat(np.arange(len(i)), k)
    q = r.random(len(j))
    at = base[j] + lift[j] * (q * long[j])[:, None]
    e2, f2 = frame(lift)
    b = r.uniform(0, 6.28, len(j))
    side = e2[j] * np.cos(b)[:, None] + f2[j] * np.sin(b)[:, None]
    lump = 0.0035 + 0.0045 * np.abs(np.sin(q * 16 + j))                                  # they sit in whorls, with gaps
    flakes(m, at + side * lump[:, None] * 0.6, unit(side - axis[j] * 0.5), r.uniform(0.0060, 0.0095, len(j)), r.uniform(0.0055, 0.0085, len(j)), "dead_foot", np.clip(u[i][j] + r.normal(0, 0.10, len(j)), 0.40, 1), st.phase[i][j], thin=0.4)
    n = leaves
    dead = r.random(n)
    broad(m, foot(r, n, 0.02)[0], r.uniform(0, 6.28, n), r.uniform(0.35, 1.25, n), r.uniform(0.3, 1.1, n), r.uniform(0.13, 0.25, n), r.uniform(0.026, 0.048, n), "geranium_leaf", np.clip(dead * 1.1, 0, 1), ([0, 0.15, 0.5, 0.85, 1], [0.35, 0.8, 1.0, 0.55, 0.0]), K=8, wide=5, crease=0.20, ruffle=0.13, thin=0.8, brown=0.4)
    return m.finish()


def verge_wheat(palette, seed, culms=16, height=(0.36, 0.58), radius=0.055, tone=0.25, ripe=0.25, crested=0.6, row="wheat"):
    """Wheatgrass sown on road cuts: a loose blue-green tuft, stiff stems, flat comb-like or slender spikes."""
    m = Mesh(palette, seed)
    r, n = m.rng, culms
    root, b, q = foot(r, n, radius)
    stems = Stems(m, root, b, 0.03 + 0.24 * q * r.uniform(0.3, 1.4, n), r.uniform(0.0, 0.32, n), r.uniform(*height, n), power=2.2)
    long = r.uniform(0.05, 0.085, n)
    comb = r.random(n) < crested
    share = 1 - np.where(comb, long, long * 1.7) / stems.length
    u = np.clip(r.normal(ripe, 0.14, n), 0, 1)
    spike(m, stems, np.flatnonzero(comb), share[comb], "wheat_head", u[comb], 26, (0.0120, 0.0026, 0.0018), angle=(0.75, 1.0), awn=0.004)
    spike(m, stems, np.flatnonzero(~comb), share[~comb], "wheat_head", u[~comb], 14, (0.0145, 0.0034, 0.0020))
    stems.draw(np.full(n, 0.0010), row, np.clip(tone + 0.25 * u, 0, 1), segments=4, thin=0.15)
    tuft(m, culms * 6, radius * 1.1, (0.12, 0.26), (0.0026, 0.0042), row, tone, first=(0.05, 0.6), amount=(0.1, 0.9), brown=0.3, dry=0.18, segments=4)
    i = np.repeat(np.arange(n), 2)
    p, d = stems.at(i, np.tile(np.array([0.22, 0.45]), n))
    blades(m, p, r.uniform(0, 6.28, len(i)), r.uniform(0.25, 0.7, len(i)), r.uniform(0.1, 0.9, len(i)), r.uniform(0.09, 0.17, len(i)), r.uniform(0.0028, 0.0042, len(i)), row, np.clip(r.normal(tone, 0.08, len(i)), 0, 1), segments=3, broken=0, brown=0.35)
    k = 45
    root, a, q = foot(r, k, radius * 1.4)
    blades(m, root, a, 0.5 + 0.9 * q, r.uniform(0.0, 0.8, k), r.uniform(0.08, 0.20, k), r.uniform(0.0018, 0.0032, k), "straw", np.clip(r.normal(0.35, 0.2, k), 0, 1), segments=3, broken=0, thin=0.6, kind="straw")
    return m.finish()


def sorrel(palette, seed, stems_=26, height=(0.13, 0.30), radius=0.075, tone=0.55):
    """Sheep sorrel: the red fringe along the park road's asphalt; thin stems strung with tiny red flowers over small green leaves."""
    m = Mesh(palette, seed)
    sorrel_plant(m, stems_, height, radius, tone)
    return m.finish()


def sorrel_plant(m, stems_=26, height=(0.13, 0.30), radius=0.075, tone=0.55, at=(0.0, 0.0), arms=11, beads=24, leaves=60, grass=30):
    r, n = m.rng, stems_
    root, b, q = foot(r, n, radius)
    root[:, :2] += at
    stems = Stems(m, root, r.uniform(0, 6.28, n), r.uniform(0.0, 0.40, n), r.uniform(-0.25, 0.3, n), r.uniform(*height, n), power=1.5)
    u = np.clip(r.normal(tone, 0.10, n), 0.3, 1)
    stems.draw(np.full(n, 0.0007), "sorrel", np.clip(u - 0.12, 0, 1), segments=4, thin=0.3)
    per = 4
    i = np.repeat(np.arange(n), per)
    p, d = stems.at(i, np.tile(np.linspace(0.48, 0.82, per), n))
    arm = Stems(m, p, r.uniform(0, 6.28, len(i)), r.uniform(0.35, 0.7, len(i)), r.uniform(-0.4, 0.0, len(i)), r.uniform(0.02, 0.06, len(i)))
    arm.draw(np.full(len(i), 0.0005), "sorrel", u[i], segments=2, thin=0.3)
    k = arms
    j = np.repeat(np.arange(len(i)), k)
    p1, d1 = arm.at(j, np.tile((np.arange(k) + 0.5) / k, len(i)))
    k2 = beads
    j2 = np.repeat(np.arange(n), k2)
    p2, d2 = stems.at(j2, 0.45 + 0.55 * np.tile((np.arange(k2) + 0.5) / k2, n))
    p, d = np.concatenate([p1, p2]), np.concatenate([d1, d2])
    v = np.concatenate([u[i][j], u[j2]])
    flakes(m, p + r.normal(0, 0.0012, p.shape), turned(d, r.uniform(0.7, 1.7, len(p)), r.uniform(0, 6.28, len(p))), r.uniform(0.0026, 0.0042, len(p)), 0.0024, "sorrel", np.clip(v + r.normal(0, 0.08, len(p)), 0.3, 1), np.concatenate([arm.phase[j], stems.phase[j2]]), thin=0.7, kind="flower")
    c = leaves
    base, a, q = foot(r, c, radius * 1.15)
    base[:, :2] += at
    broad(m, base, a, r.uniform(0.2, 1.1, c), r.uniform(0.0, 0.7, c), r.uniform(0.028, 0.060, c), r.uniform(0.006, 0.011, c), "sorrel", np.clip(r.normal(0.06, 0.06, c) + 0.3 * (r.random(c) < 0.15), 0, 1), ([0, 0.45, 0.50, 0.6, 0.8, 1], [0.14, 0.14, 1.0, 0.7, 0.75, 0.0]),
          at=[0, 0.44, 0.50, 0.62, 0.82, 1], sweep=([0, 0.45, 0.5, 0.6, 1], [0, 0, 0.09, 0, 0]), thin=0.85, crease=0.15)
    tuft(m, grass, radius, (0.05, 0.12), (0.0014, 0.0024), "bluegrass", 0.3, brown=0.5, dry=0.3, at=at)


def low_tuft(palette, seed, n=150, radius=0.06, long=(0.06, 0.15), row="bluegrass", tone=0.22, culms=5, dry=0.15, width=(0.0018, 0.0032), head="bluegrass", ripe=0.35):
    """A small tuft of green grass from a crack in the asphalt's edge."""
    m = Mesh(palette, seed)
    r = m.rng
    tuft(m, n, radius, long, width, row, tone, first=(0.05, 0.9), amount=(0.2, 1.3), brown=0.3, dry=dry, segments=4)
    if culms:
        root, b, q = foot(r, culms, radius * 0.7)
        stems = Stems(m, root, b, r.uniform(0.05, 0.45, culms), r.uniform(0.0, 0.4, culms), r.uniform(0.14, 0.28, culms), power=2.2)
        heads(m, head, stems, np.arange(culms), np.clip(r.normal(ripe, 0.15, culms), 0, 1), np.full(culms, 0.7), b)
        stems.draw(np.full(culms, 0.0007), "culm", np.full(culms, 0.3), segments=3)
    return m.finish()


def culms_at(m, at, count, radius, height, head, ripe, row="culm", tone=0.3, wind=None, nod=(0.05, 0.5)):
    """Some flowering stems of one grass from one foot."""
    r = m.rng
    root, b, q = foot(r, count, radius)
    root[:, :2] += at
    way = b if wind is None else wind + r.normal(0, 0.6, count)
    stems = Stems(m, root, way, r.uniform(0.02, 0.30, count), r.uniform(*nod, count), r.uniform(*height, count), power=2.4)
    share = heads(m, head, stems, np.arange(count), np.clip(r.normal(ripe, 0.18, count), 0, 1), np.full(count, 0.75), way)
    stems.draw(np.full(count, 0.0008), row, np.clip(r.normal(tone, 0.08, count), 0, 1), segments=3)
    return stems, share


def fringe(palette, seed, long=0.62, deep=0.34, sorrel_=2, cheat=1, grass=8, wheat=0, rosettes=0, size=1.0, dead=130, green="bluegrass", tone=0.22, red=0.55, dry=0.18):
    """A piece of the closed fringe that stands on the asphalt's rim: x runs along the road, the rim is at y 0 and every leaf stays on this side of it. Photographs of the highway near Moose show it a hand to a foot
    and a half wide: sheep sorrel in red wisps, low grass, cheatgrass, rusty dead leaves at the foot; behind it lies the bare gravel."""
    m = Mesh(palette, seed)
    r = m.rng
    wind = r.uniform(0, 6.28)

    def spots(n):
        """n feet along the piece, each in a stretch of its own, most of them near the rim."""
        x = (np.arange(n) + r.uniform(0.1, 0.9, n)) / max(n, 1) * long - long / 2
        return np.stack([x[r.permutation(n)], 0.045 + (deep - 0.045) * r.beta(1.1, 1.7, n)], 1)
    for x, y in spots(grass):
        s = size * np.exp(r.normal(0, 0.28))
        row, u = (green, tone) if r.random() < 0.72 else ("fescue", 0.35) if r.random() < 0.6 else ("bunch", 0.45)
        tuft(m, int(r.integers(20, 46)), r.uniform(0.014, 0.036), (0.05 * s, 0.17 * s), (0.0016, 0.0032), row, u, first=(0.05, 0.9), amount=(0.2, 1.4), brown=0.35, dry=dry, segments=4 if s > 0.95 else 3, at=(x, y))
        if r.random() < 0.62:
            culms_at(m, (x, y), int(r.integers(2, 6)), 0.018, (0.13 * s, 0.29 * s), r.choice(["bluegrass", "bluegrass", "fescue", "june"]), 0.55)
    for x, y in spots(sorrel_):
        sorrel_plant(m, int(r.integers(9, 17)), (0.11 * size, 0.29 * size), r.uniform(0.035, 0.065), red, at=(x, y), arms=7, beads=17, leaves=26, grass=12)
    for x, y in spots(cheat):
        cheat_plant(m, int(r.integers(5, 10)), float(np.clip(r.normal(0.55, 0.15), 0.2, 0.9)), (0.12 * size, 0.27 * size), 0.024, wind + r.normal(0, 0.5), at=(x, y))
    for x, y in spots(wheat):
        gravel_wheat(m, (x, y), int(r.integers(2, 5)), (0.28 * size, 0.46 * size))
    for x, y in spots(rosettes):
        n = int(r.integers(6, 10))
        base = np.stack([x + r.normal(0, 0.005, n), y + r.normal(0, 0.005, n), np.full(n, 0.002)], 1)
        broad(m, base, ring(r, n), r.uniform(0.75, 1.35, n), r.uniform(0.1, 0.6, n), r.uniform(0.05, 0.10, n), r.uniform(0.014, 0.026, n), "plantain", np.clip(r.normal(0.28, 0.1, n), 0, 1), ([0, 0.2, 0.55, 0.8, 1], [0.2, 0.45, 1.0, 0.7, 0.0]), K=6, wide=5, crease=0.12, ruffle=0.03, thin=0.75, brown=0.2)
    k = dead
    root = np.concatenate([spots(k), r.uniform(0.0, 0.012, (k, 1))], 1)
    blades(m, root, r.uniform(0, 6.28, k), r.uniform(0.9, 1.6, k), r.uniform(-0.1, 0.5, k), r.uniform(0.04, 0.13, k), r.uniform(0.0014, 0.0030, k), "dead_foot", np.clip(r.beta(1.4, 1.5, k), 0, 1), segments=3, broken=0.0, brown=0.0, twist=1.1, floor=r.uniform(0.002, 0.014, k), thin=0.5, kind="straw")
    behind_rim(m)
    return m.finish(strength=1.1)


def behind_rim(m, rim=0.012):
    """No leaf over the asphalt: what reaches across the rim is bent back along it."""
    for part in m.parts.values():
        for p in part["position"]:
            p[:, 1] = np.where(p[:, 1] < rim, rim + 0.12 * (p[:, 1] - rim), p[:, 1])


def gravel_wheat(m, at, culms, height, tone=0.30, dead=9):
    """Some stems of wheatgrass out of one crack in the gravel: stiff, thin, blue-green, a few leaves that stand off them, rusty dead ones round the foot."""
    r, n = m.rng, culms
    root, b, q = foot(r, n, 0.016)
    root[:, :2] += at
    stems = Stems(m, root, b, r.uniform(0.02, 0.24, n), r.uniform(-0.05, 0.30, n), r.uniform(*height, n), power=1.8)
    flower = np.flatnonzero(r.random(n) < 0.7)
    share = 1 - r.uniform(0.09, 0.15, len(flower)) / stems.length[flower]
    spike(m, stems, flower, share, "wheat_head", np.clip(r.normal(0.35, 0.22, len(flower)), 0, 1), 12, (0.0140, 0.0034, 0.0020))
    stems.draw(np.full(n, 0.0011), "glaucous", np.clip(r.normal(tone, 0.08, n), 0, 1), segments=4, thin=0.15, u_top=np.clip(r.normal(tone + 0.12, 0.12, n), 0, 1))
    i = np.repeat(np.arange(n), 3)
    p, d = stems.at(i, np.tile(np.array([0.06, 0.24, 0.46]), n) + r.normal(0, 0.03, 3 * n))
    blades(m, p, r.uniform(0, 6.28, len(i)), r.uniform(0.20, 0.75, len(i)), r.uniform(0.0, 1.0, len(i)), r.uniform(0.08, 0.19, len(i)), r.uniform(0.0026, 0.0046, len(i)), "glaucous", np.clip(r.normal(tone, 0.08, len(i)), 0, 1), segments=4, broken=0.08, brown=0.35)
    k = dead * n
    root, a, q = foot(r, k, 0.030)
    root[:, :2] += at
    blades(m, root, a, 0.35 + 1.0 * q, r.uniform(0.0, 0.9, k), r.uniform(0.04, 0.13, k), r.uniform(0.0016, 0.0032, k), "dead_foot", np.clip(r.normal(0.3, 0.25, k), 0, 1), segments=3, broken=0, thin=0.55, brown=0.0, twist=1.1, kind="straw")


def gravel_stems(palette, seed, feet=1, culms=(3, 7), height=(0.36, 0.62), gap=0.10):
    """Wheatgrass that comes through the gravel singly, behind the fringe and between the seedlings."""
    m = Mesh(palette, seed)
    r = m.rng
    for k in range(feet):
        at = (0.0, 0.0) if k == 0 else tuple(r.normal(0, gap, 2))
        gravel_wheat(m, at, int(r.integers(*culms)), height, tone=r.uniform(0.18, 0.42))
    return m.finish(strength=1.1)


# ---------------------------------------------------------------------------------------------------------------- litter
def stones(m, n, window, size=(0.008, 0.032), sink=0.42, row="pebble", rough=1.0):
    """River pebbles, half sunk: rounded, flattened, none alike. With another row and rough above 1: clods of soil."""
    r = m.rng
    long = np.exp(r.uniform(np.log(size[0]), np.log(size[1]), n))
    x, y = place(r, window, n)
    a = long / 2
    b, c = a * r.uniform(0.62, 0.95, n), a * r.uniform(0.40, 0.70, n)
    yaw, tilt = r.uniform(0, 6.28, n), r.normal(0, 0.18, n)
    sides, rings = 9, 6
    v = np.linspace(0, np.pi, rings + 1)[1:-1]
    w = np.arange(sides) / sides * 2 * np.pi
    d = np.concatenate([[[0, 0, 1.0]], np.stack([np.sin(v)[:, None] * np.cos(w)[None], np.sin(v)[:, None] * np.sin(w)[None], np.repeat(np.cos(v)[:, None], sides, 1)], -1).reshape(-1, 3), [[0, 0, -1.0]]])
    axes = unit(r.normal(size=(n, 5, 3)))
    bump = 1 + (0.09 * np.sin(np.einsum("nki,vi->nkv", axes, d) * r.uniform(1.8, 4.2, (n, 5, 1)) + r.uniform(0, 6.28, (n, 5, 1)))).sum(1) * 0.8 * rough
    p = d[None] * bump[..., None] * np.stack([a, b, c], 1)[:, None]
    cy, sy, ct, st = np.cos(yaw)[:, None], np.sin(yaw)[:, None], np.cos(tilt)[:, None], np.sin(tilt)[:, None]
    px, pz = p[..., 0] * ct + p[..., 2] * st, -p[..., 0] * st + p[..., 2] * ct
    P = np.stack([px * cy - p[..., 1] * sy + x[:, None], px * sy + p[..., 1] * cy + y[:, None], pz + (c * (1 - 2 * sink) * 1.0)[:, None]], -1)
    k = rings - 1
    cells = [(0, 1 + j, 1 + (j + 1) % sides) for j in range(sides)]
    for q in range(k - 1):
        for j in range(sides):
            s, t = 1 + q * sides + j, 1 + q * sides + (j + 1) % sides
            cells += [(s, s + sides, t + sides), (s, t + sides, t)]
    last = len(d) - 1
    cells += [(1 + (k - 1) * sides + j, last, 1 + (k - 1) * sides + (j + 1) % sides) for j in range(sides)]
    cells = np.array(cells)
    f = P[:, cells]
    g = np.cross(f[:, :, 1] - f[:, :, 0], f[:, :, 2] - f[:, :, 0])
    N = np.zeros_like(P)
    for q in range(3):
        for z in range(n):
            np.add.at(N[z], cells[:, q], g[z])
    if (N * (P - P.mean(1, keepdims=True))).sum() < 0:
        cells, N = cells[:, ::-1], -N
    uv = np.broadcast_to(np.stack([np.arctan2(d[:, 1], d[:, 0]) / 6.283 + 0.5, np.arccos(np.clip(d[:, 2], -1, 1)) / np.pi], -1), (n, len(d), 2))
    tone = r.random(n)
    U = np.clip(tone[:, None] + r.normal(0, 0.035, P.shape[:2]), 0, 1)
    m._emit("plant", P, unit(N), uv, U, row, r.random(n), np.zeros(P.shape[:2]), cells[None] + (np.arange(n) * len(d))[:, None, None], "stone")


def place(r, window, n):
    x, y = r.uniform(-window.outer, window.outer, (2, n * 8 + 16))
    keep = np.flatnonzero(r.random(len(x)) < window(x, y))[:n]
    while len(keep) < n:
        keep = np.concatenate([keep, keep])[:n]
    return x[keep], y[keep]


def twigs(m, n, window, long=(0.05, 0.22), radius=(0.0010, 0.0036), tile=0.12):
    """Dead sagebrush and cottonwood twigs: crooked, tapering, with stubs; they wear the bark scan (uv0 = tiles of `tile` metres)."""
    r = m.rng
    x, y = place(r, window, n)
    size = r.uniform(*long, n)
    t = np.array([0.0, 0.010, 0.17, 0.34, 0.50, 0.67, 0.84, 0.97, 1.0])[None, :, None]
    K = t.shape[1]
    yaw = r.uniform(0, 6.28, n)
    d, s = heading(yaw), across(yaw)
    thick = r.uniform(*radius, n) * (0.6 + 0.6 * size / long[1])
    walk = np.cumsum(r.normal(0, 0.030, (n, K, 2)) * np.diff(t, axis=1, prepend=0.0) * 6, 1) * size[:, None, None]
    path = np.stack([x, y, np.zeros(n)], 1)[:, None] + d[:, None] * ((t - 0.5) * size[:, None, None]) + s[:, None] * walk[..., :1] + UP * (thick[:, None, None] * 0.75 + np.abs(walk[..., 1:]) * 0.5 + 0.002)
    taper = np.array([[0.04, 1.0, 0.97, 0.90, 0.80, 0.68, 0.55, 0.36, 0.0]])
    phase = r.random(n)
    m.tube(path, thick[:, None] * taper, "dry_stalk", r.random(n), phase, thin=0.0, sides=6, material="twig", kind="twig", metres=tile)
    k = np.repeat(np.arange(n), 3)
    q = r.integers(2, K - 2, len(k))
    keep = r.random(len(k)) < 0.7
    k, q = k[keep], q[keep]
    way = unit(d[k] * r.uniform(0.3, 1.0, len(k))[:, None] + s[k] * r.choice([-1.0, 1.0], len(k))[:, None] * r.uniform(0.4, 1.0, len(k))[:, None] + UP * r.uniform(-0.05, 0.45, len(k))[:, None])
    stub = size[k] * r.uniform(0.08, 0.38, len(k))
    u = np.linspace(0, 1, 4)[None, :, None]
    side = path[k, q][:, None] + way[:, None] * (u * stub[:, None, None]) + r.normal(0, 0.03, (len(k), 4, 3)) * u * stub[:, None, None]
    side[..., 2] = np.maximum(side[..., 2], 0.002)
    m.tube(side, (thick[k] * taper[0, q] * 0.62)[:, None] * np.array([[1.0, 0.8, 0.6, 0.0]]), "dry_stalk", r.random(len(k)), phase[k], thin=0.0, sides=5, material="twig", kind="twig", metres=tile)


def fallen(m, n, window, kinds=("aspen", "willow", "forb")):
    """Dead leaves, curled and lying as they fell: round aspen, long willow, crumpled forb leaves."""
    r = m.rng
    for kind in kinds:
        k = n // len(kinds)
        x, y = place(r, window, k)
        long, wide, prof = {"aspen": ((0.028, 0.050), 0.90, ([0, 0.05, 0.22, 0.45, 0.75, 1], [0.05, 0.40, 0.92, 1.0, 0.62, 0.0])), "willow": ((0.035, 0.075), 0.24, ([0, 0.15, 0.45, 0.8, 1], [0.1, 0.7, 1.0, 0.55, 0.0])),
                            "forb": ((0.03, 0.09), 0.36, ([0, 0.2, 0.5, 0.8, 1], [0.2, 0.55, 1.0, 0.7, 0.0]))}[kind]
        size = r.uniform(*long, k)
        base = np.stack([x, y, r.uniform(0.002, 0.012, k)], 1)
        broad(m, base, r.uniform(0, 6.28, k), r.uniform(1.15, 1.62, k), r.normal(0.0, 0.75, k), size, size * wide * r.uniform(0.8, 1.15, k), "litter", np.clip(r.beta(1.3, 1.6, k), 0, 1), prof, K=6, wide=5, crease=r.uniform(-0.05, 0.5), ruffle=0.07, twist=0.9, thin=0.35, roll=r.normal(0, 0.35, k), floor=0.0015, kind="litter")


def stalk_bits(m, n, window, long=(0.03, 0.17)):
    """Broken pieces of last year's stalks, lying: grey, brown, straw; crooked at a node."""
    r = m.rng
    x, y = place(r, window, n)
    size, yaw = r.uniform(*long, n), r.uniform(0, 6.28, n)
    d, s = heading(yaw), across(yaw)
    t = np.array([0.0, 0.45, 0.55, 1.0])[None, :, None]
    kink = np.stack([np.zeros(n), np.zeros(n), r.normal(0, 0.05, n), r.normal(0, 0.22, n)], 1)[..., None]
    path = np.stack([x, y, r.uniform(0.002, 0.010, n)], 1)[:, None] + d[:, None] * ((t - 0.5) * size[:, None, None]) + s[:, None] * kink * size[:, None, None]
    path[..., 2] += np.abs(r.normal(0, 0.05, (n, 1))) * size[:, None] * t[..., 0]
    m.tube(path, r.uniform(0.0008, 0.0024, n)[:, None] * np.array([[0.9, 1.0, 1.05, 0.8]]), "dry_stalk", np.clip(r.beta(1.2, 1.2, n), 0, 1), r.random(n), thin=0.0, sides=4, kind="twig")


def droppings(m, n, window):
    """An old cow pat: a low, cracked, grey-brown disc, with some of it broken off."""
    r = m.rng
    for _ in range(n):
        x, y = place(r, window, 1)
        rings, sides = 5, 22
        size = r.uniform(0.09, 0.15)
        a = np.arange(sides) / sides * 2 * np.pi
        edge = size * (1 + 0.10 * np.sin(2 * a + r.uniform(0, 6)) + 0.06 * np.sin(5 * a + r.uniform(0, 6)))
        q = np.linspace(0, 1, rings)[:, None]
        high = np.interp(q[:, 0], [0, 0.3, 0.75, 0.92, 1.0], [0.016, 0.021, 0.024, 0.016, 0.0])[:, None] * (1 + 0.22 * r.normal(0, 1, (rings, sides)))
        P = np.stack([x + q * edge * np.cos(a), y + q * edge * np.sin(a), np.broadcast_to(high, (rings, sides))], -1)
        grid = np.concatenate([P, P[:, :1]], 1)[None]
        u = np.clip(0.80 + 0.16 * r.normal(0, 1, (1, rings, sides + 1)), 0, 1)
        m.sheet(grid, "dry_stalk", u, r.random(1), thin=0.0, tip=False, kind="stone")


def litter(palette, seed, grass=1500, leaves=70, sticks=16, pebbles=14, forbs=()):
    """A nominal 1 x 1 m of what lies on the ground."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(1.0)
    wind = r.uniform(0, 6.28)
    if grass:
        thatch(m, w, grass, wind, tone=0.45, long=(0.05, 0.24), patch=0.45, bare=0.12, height=0.016)
        thatch(m, w, grass // 3, wind + 0.4, tone=0.78, long=(0.03, 0.12), patch=0.35, bare=0.05, height=0.006)
    if leaves:
        fallen(m, leaves, w)
    if sticks:
        twigs(m, sticks, w)
    if pebbles:
        stones(m, pebbles, w)
    return m.finish(period=1.0)
