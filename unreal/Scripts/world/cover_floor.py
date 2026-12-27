"""What lies on the ground (0.98): the floor of a pine wood - needles in drifts, cones, bark, sticks, fallen boughs, whortleberry and pinegrass - and the small things on bare soil: pebbles, clods, twigs, straw, dung.
Up to 0.97 both were a smooth sheet with straws stuck in it. Metres, x east, y north, z up."""
import numpy as np

from cover_forbs import droppings, fallen, place, stalk_bits, stones, tuft, twigs
from cover_grass import Stems, Window, blades, flakes, frame, small_forbs, spread, thatch
from cover_lib import UP, Mesh, across, heading, unit, waves


def drifts(m, n, window, period=0.45, depth=0.55):
    """Places under the window that lie in drifts: what falls is blown together, and between the drifts the soil shows."""
    r = m.rng
    x, y = place(r, window, 2 * n)
    keep = r.random(2 * n) < np.clip(0.5 + depth * waves(r, x, y, period), 0.04, 1.0)
    return x[keep][:n], y[keep][:n]


def needles(m, n, window, long=(0.034, 0.062), width=(0.0016, 0.0024), high=0.011, tone=0.35, period=0.45):
    """Dead needles of lodgepole pine as they fall: two in a sheath, spread and curved, orange-brown the first year, grey the third."""
    r = m.rng
    x, y = drifts(m, n, window, period)
    n = len(x)
    i = np.repeat(np.arange(n), 2)
    yaw = r.uniform(0, 6.28, n)[i] + np.tile([-1.0, 1.0], n) * r.uniform(0.03, 0.24, n)[i]
    size = r.uniform(*long, n)[i] * r.uniform(0.94, 1.06, 2 * n)
    foot = np.stack([x, y, r.uniform(0.0015, high, n)], 1)[i]
    d, s = heading(yaw), across(yaw)
    bow = (r.normal(0, 0.10, n)[i] * size)[:, None]
    tip = foot + d * size[:, None]
    tip[:, 2] = r.uniform(0.0015, high * 1.2, 2 * n)
    mid = foot * 0.45 + tip * 0.55 + s * bow
    mid[:, 2] += np.abs(r.normal(0, 0.0022, 2 * n))
    roll = r.normal(0, 0.6, 2 * n)[:, None]
    u = np.clip(r.beta(1.3, 2.0, n)[i] + tone - 0.35 + r.normal(0, 0.05, 2 * n), 0, 1)
    m.ribbon(np.stack([foot, mid, tip], 1), r.uniform(*width, 2 * n)[:, None], s * np.cos(roll) + UP * np.sin(roll), "needle_dead", u, r.random(n)[i], thin=0.15, fold=0.5, kind="needle")


def brushes(m, n, window, long=(0.045, 0.075), tone=0.35, period=0.7):
    """Needles that fell with their shoot's tip: five to eight in a brush. A single needle is a third of a pixel at five metres and leaves no more than a tint there; a brush is a stroke one sees."""
    r = m.rng
    x, y = drifts(m, n, window, period)
    n = len(x)
    many = r.integers(5, 9, n)
    i = np.repeat(np.arange(n), many)
    k = len(i)
    yaw = r.uniform(0, 6.28, n)[i] + r.normal(0, 0.16, k)
    size = r.uniform(*long, n)[i] * r.uniform(0.75, 1.05, k)
    foot = np.stack([x, y, r.uniform(0.003, 0.012, n)], 1)[i]
    d, s = heading(yaw), across(yaw)
    tip = foot + d * size[:, None]
    tip[:, 2] += r.uniform(-0.002, 0.012, k)
    mid = foot * 0.5 + tip * 0.5 + s * (r.normal(0, 0.05, k) * size)[:, None]
    mid[:, 2] += r.uniform(0.0, 0.005, k)
    u = np.clip(r.beta(1.3, 1.8, n)[i] + tone - 0.35 + r.normal(0, 0.05, k), 0, 1)
    m.ribbon(np.stack([foot, mid, tip], 1), r.uniform(0.0018, 0.0030, k)[:, None], s + UP * r.normal(0, 0.4, k)[:, None], "needle_dead", u, r.random(n)[i], thin=0.15, fold=0.5, kind="needle")


def cones(m, n, window, long=(0.030, 0.052)):
    """Cones of lodgepole pine, open, lying: a dark egg with its scales in spirals, each with a lighter, weathered end."""
    r = m.rng
    x, y = place(r, window, n)
    size = r.uniform(*long, n)
    axis = unit(heading(r.uniform(0, 6.28, n)) + UP * r.normal(0, 0.22, n)[:, None])
    heart = np.stack([x, y, size * 0.30], 1)
    grey = np.clip(r.beta(1.2, 1.4, n), 0, 1)
    phase = r.random(n)
    m.spindle(heart - axis * (size * 0.48)[:, None], axis, np.broadcast_to(UP, axis.shape), size * 0.94, size * 0.40, size * 0.40, "cone", 0.95, phase, thin=0.0, sides=7, at=(0.18, 0.45, 0.75), full=(0.8, 1.0, 0.62), kind="cone")
    k = 48
    i, j = np.repeat(np.arange(n), k), np.tile(np.arange(k), n)
    t = (j + 0.5) / k
    e, f = frame(axis)
    a = j * 2.39996 + r.uniform(0, 6.28, n)[i]
    out = e[i] * np.cos(a)[:, None] + f[i] * np.sin(a)[:, None]
    tang = np.cross(axis[i], out)
    wide = size[i] * np.interp(t, [0, 0.12, 0.38, 0.72, 1], [0.35, 0.85, 1.0, 0.70, 0.16]) * 0.28
    seat = heart[i] + axis[i] * ((t - 0.5) * size[i] * 0.90)[:, None] + out * (wide * 0.62)[:, None]
    way = unit(out + axis[i] * (0.15 + 0.75 * t + r.normal(0, 0.10, len(t)))[:, None])
    reach, w = size[i] * r.uniform(0.17, 0.23, len(t)) * np.interp(t, [0, 0.3, 1], [0.8, 1, 0.7]), size[i] * 0.105
    P = np.stack([seat - tang * w[:, None] * 0.6, seat + tang * w[:, None] * 0.6, seat + way * reach[:, None] - tang * w[:, None], seat + way * reach[:, None] + tang * w[:, None], seat + way * (reach * 1.22)[:, None]], 1)
    N = np.repeat(unit(np.cross(tang, way) * -1.0)[:, None], 5, 1)
    N = np.where(((N * axis[i][:, None]).sum(-1, keepdims=True)) < 0, -N, N)
    uv = np.broadcast_to(np.array([(0.3, 0.0), (0.7, 0.0), (0.0, 0.8), (1.0, 0.8), (0.5, 1.0)]), (len(t), 5, 2))
    light = np.clip(grey[i] * 0.55 + r.normal(0.02, 0.07, len(t)), 0, 1)
    U = np.stack([np.full(len(t), 0.95), np.full(len(t), 0.95), light, light, light], 1)
    cells = np.array([(0, 1, 3), (0, 3, 2), (2, 3, 4)])[None] + (np.arange(len(t)) * 5)[:, None, None]
    m._emit("plant", P, N, uv, U, "cone", phase[i], np.zeros((len(t), 5)), cells, "cone")


def bark(m, n, window, size=(0.010, 0.032)):
    """Scales of pine bark, curled, lying either way up; the plates among them broken off ragged and red-brown: as even, pale plates they were cut paper."""
    r = m.rng
    x, y = drifts(m, n, window)
    n = len(x)
    long, yaw = r.uniform(*size, n), r.uniform(0, 6.28, n)
    d, s = heading(yaw), across(yaw)
    own = np.random.default_rng(9000 + n)                                               # the outline's own: the pieces that follow keep theirs
    t = np.array([-0.5, -0.28, 0.0, 0.26, 0.5])[None, :] + own.normal(0, 0.05, (n, 5))
    path = np.stack([x, y, r.uniform(0.003, 0.008, n)], 1)[:, None] + d[:, None] * (t * long[:, None])[:, :, None] + UP * (np.array([0.0, 0.7, 1.0, 0.7, 0.1])[None, :, None] * (long * r.uniform(-0.05, 0.16, n))[:, None, None])
    path = path + s[:, None] * (own.normal(0, 0.10, (n, 5)) * long[:, None])[:, :, None]
    ragged = np.array([[0.30, 0.80, 1.0, 0.85, 0.25]]) * own.uniform(0.55, 1.15, (n, 5))
    m.ribbon(path, (long * r.uniform(0.45, 0.9, n))[:, None] * ragged, s + UP * r.normal(0, 0.18, n)[:, None], "cone", np.clip(0.42 + 0.72 * r.uniform(0.0, 0.75, n), 0, 1), r.random(n), thin=0.0, fold=0.3, wide=3, crease=0.12, tip=False, kind="bark")


def boughs(m, n, window, long=(0.55, 1.30), clothed=0.45):
    """Fallen boughs with their side twigs, on which they rest; some still hold bunches of dead needles. They wear the bark scan as the twigs do."""
    r = m.rng
    if not n:
        return
    x, y = place(r, window, n)
    x, y = x * 0.55, y * 0.55                                                            # a bough is as long as half the patch: it lies near its middle
    size, yaw = r.uniform(*long, n), r.uniform(0, 6.28, n)
    d, s = heading(yaw), across(yaw)
    K = 10
    t = np.linspace(0, 1, K)[None, :, None]
    walk = np.cumsum(r.normal(0, 0.055, (n, K, 2)), 1) * size[:, None, None]
    walk = walk - walk[:, :1] - (walk[:, -1:] - walk[:, :1]) * t
    thick = 0.0085 * size * r.uniform(0.75, 1.3, n)
    path = np.stack([x, y, np.zeros(n)], 1)[:, None] + d[:, None] * ((t - 0.5) * size[:, None, None]) + s[:, None] * walk[..., :1]
    path = path + UP * (thick[:, None, None] + 0.004 + np.sin(np.pi * t) * (size * r.uniform(0.02, 0.07, n))[:, None, None] + np.abs(walk[..., 1:]) * 0.25)
    taper = np.interp(np.linspace(0, 1, K), [0, 0.02, 0.6, 1], [0.75, 1.0, 0.62, 0.20])[None]
    taper = np.concatenate([taper[:, :-1], [[0.0]]], 1)
    phase, grey = r.random(n), r.uniform(0.3, 1.0, n)
    m.tube(path, thick[:, None] * taper, "dry_stalk", grey, phase, thin=0.0, sides=6, material="twig", kind="twig", metres=0.12)
    per = 13
    i = np.repeat(np.arange(n), per)
    at = np.clip(np.tile(np.linspace(0.16, 0.93, per), n) + r.normal(0, 0.03, len(i)), 0.1, 0.96)
    keep = r.random(len(i)) < 0.86
    i, at = i[keep], at[keep]
    k = np.minimum((at * (K - 1)).astype(int), K - 2)
    foot = path[i, k] + (path[i, k + 1] - path[i, k]) * (at * (K - 1) - k)[:, None]
    hand = np.where(np.arange(len(i)) % 2, 1.0, -1.0)
    way = unit(d[i] * r.uniform(0.45, 1.1, len(i))[:, None] + s[i] * (hand * r.uniform(0.6, 1.0, len(i)))[:, None] + UP * r.normal(0.10, 0.30, len(i))[:, None])
    reach = size[i] * r.uniform(0.14, 0.40, len(i)) * (1.05 - 0.7 * at)
    q = np.linspace(0, 1, 5)[None, :, None]
    side = foot[:, None] + way[:, None] * q * reach[:, None, None] + (np.cumsum(r.normal(0, 0.05, (len(i), 5, 3)), 1) * q + d[i][:, None] * 0.22 * q ** 2) * reach[:, None, None]
    side[..., 2] = np.maximum(side[..., 2] - 0.10 * reach[:, None] * q[..., 0] ** 2, 0.003)
    m.tube(side, (thick[i] * np.interp(at, [0, 1], [0.42, 0.24]))[:, None] * np.array([[1.0, 0.85, 0.7, 0.5, 0.0]]), "dry_stalk", grey[i], phase[i], thin=0.0, sides=4, material="twig", kind="twig", metres=0.12)
    # the last twigs, on the side twigs
    j = np.repeat(np.arange(len(i)), 3)
    p = r.integers(1, 4, len(j))
    go = unit(way[j] * r.uniform(0.6, 1.1, len(j))[:, None] + np.cross(way[j], UP) * (np.where(r.random(len(j)) < 0.5, 1.0, -1.0) * r.uniform(0.4, 1.0, len(j)))[:, None] + UP * r.normal(0.05, 0.25, len(j))[:, None])
    end = side[j, p] + go * (reach[j] * r.uniform(0.15, 0.40, len(j)))[:, None]
    end[:, 2] = np.maximum(end[:, 2], 0.003)
    m.tube(np.stack([side[j, p], 0.5 * (side[j, p] + end) + r.normal(0, 0.004, end.shape), end], 1), (thick[i][j] * 0.17)[:, None] * np.array([[1.0, 0.7, 0.0]]), "dry_stalk", grey[i][j], phase[i][j], thin=0.0, sides=3, material="twig", kind="twig", metres=0.12)
    # bunches of dead needles at the twigs' ends
    full = (r.random(n) < clothed)[i]
    ends = np.concatenate([side[full][:, -1], side[full][:, -2]])
    lead = np.concatenate([way[full], way[full]])
    if len(ends):
        b = np.repeat(np.arange(len(ends)), 13)
        a = unit(lead[b] * r.uniform(0.3, 1.2, len(b))[:, None] + r.normal(0, 0.62, (len(b), 3)))
        tip = ends[b] + a * r.uniform(0.028, 0.055, len(b))[:, None]
        tip[:, 2] = np.maximum(tip[:, 2], 0.002)
        m.ribbon(np.stack([ends[b], tip], 1), np.full((len(b), 1), 0.0026), unit(np.cross(a, r.normal(size=a.shape))), "needle_dead", np.clip(r.normal(0.12, 0.10, len(b)), 0, 1), r.random(len(ends))[b], thin=0.2, fold=0.4, kind="needle")


def whortle(m, centres, high=(0.07, 0.17), stems_=(11, 20)):
    """Grouse whortleberry, the low green of the valley's pine woods: brooms of thin green twigs with small bright leaves, a few of them already red."""
    r = m.rng
    many = r.integers(*stems_, len(centres))
    i = np.repeat(np.arange(len(centres)), many)
    a, q = r.uniform(0, 6.28, len(i)), np.sqrt(r.random(len(i))) * r.uniform(0.03, 0.085, len(centres))[i]
    root = np.stack([centres[i, 0] + q * np.cos(a), centres[i, 1] + q * np.sin(a), np.zeros(len(i))], 1)
    tall = r.uniform(*high, len(centres))[i] * r.uniform(0.6, 1.1, len(i))
    st = Stems(m, root, a + r.normal(0, 0.5, len(i)), r.uniform(0.1, 0.7, len(i)), r.uniform(0.0, 0.5, len(i)), tall, power=1.2)
    tone = np.clip(r.normal(0.30, 0.14, len(centres)), 0, 1)[i]
    st.draw(np.full(len(i), 0.0009), "whortle", np.clip(tone + 0.15, 0, 1), segments=2, sides=3)
    k = 13
    j = np.repeat(np.arange(len(i)), k)
    at, axis = st.at(j, np.clip(np.tile(np.linspace(0.25, 1.0, k), len(i)) + r.normal(0, 0.03, len(j)), 0.15, 1.0))
    e, f = frame(axis)
    b = r.uniform(0, 6.28, len(j))
    out = e * np.cos(b)[:, None] + f * np.sin(b)[:, None]
    red = r.random(len(j)) < 0.05
    flakes(m, at, unit(axis * 0.7 + out + UP * 0.2), r.uniform(0.008, 0.014, len(j)), r.uniform(0.0050, 0.0085, len(j)), "whortle", np.where(red, r.uniform(0.85, 1.0, len(j)), np.clip(tone[j] + r.normal(0, 0.10, len(j)), 0, 0.7)), st.phase[j], thin=0.9, kind="leaf")


def pinegrass(m, centres, long=(0.14, 0.30), many=(9, 20)):
    """Pinegrass: loose tufts of thin leaves that arch over, no heads in the shade."""
    r = m.rng
    k = r.integers(*many, len(centres))
    i = np.repeat(np.arange(len(centres)), k)
    a, q = r.uniform(0, 6.28, len(i)), r.random(len(i)) * 0.035
    root = np.stack([centres[i, 0] + q * np.cos(a), centres[i, 1] + q * np.sin(a), np.full(len(i), 0.002)], 1)
    dead = r.random(len(i)) < 0.30
    blades(m, root, a, r.uniform(0.10, 0.65, len(i)), r.uniform(0.7, 2.0, len(i)), r.uniform(*long, len(i)), r.uniform(0.0022, 0.0036, len(i)), "bluegrass", np.where(dead, r.uniform(0.80, 1.0, len(i)), np.clip(r.normal(0.24, 0.10, len(i)), 0, 0.6)), segments=4, brown=0.3)


def pine_floor(palette, seed, fallen_needles=4200, cones_=8, sticks=20, boughs_=1, bark_=36, green=0, grass=6, clothed=0.45, straw=140, tone=0.35):
    """A nominal 2 x 2 m of a pine wood's floor."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(2.0)
    needles(m, fallen_needles // 3, w, tone=tone)
    brushes(m, fallen_needles // 5, w, tone=tone + 0.18)
    brushes(m, fallen_needles // 14, w, tone=0.10, period=0.9)                           # this year's, on top
    cones(m, cones_, w)
    bark(m, bark_, w)
    bark(m, bark_ // 2, w, size=(0.026, 0.070))
    twigs(m, sticks, w, long=(0.05, 0.42), radius=(0.0011, 0.0040))
    twigs(m, sticks // 2, w, long=(0.16, 0.62), radius=(0.0030, 0.0075))
    boughs(m, boughs_, w, clothed=clothed)
    if straw:
        thatch(m, w, straw, r.uniform(0, 6.28), tone=0.55, long=(0.05, 0.20), patch=0.5, bare=0.1, height=0.012)
    if green:
        whortle(m, spread(r, w, green, 0.10))
    if grass:
        pinegrass(m, spread(r, w, grass, 0.14))
    return m.finish(period=2.0)


def soil(palette, seed, pebbles=46, clods=26, straws=70, sticks=9, leaves=14, dung=0, size=(0.005, 0.040), straw=160, green=5, broad=110, cobbles=2):
    """A nominal 1.5 x 1.5 m of what lies on bare dry soil between the tussocks: river pebbles, clods, broken straw and stalks, sagebrush twigs, dead leaves, here and there an old cow pat."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(1.5)
    if clods:
        stones(m, clods, w, size=(0.010, 0.046), sink=0.62, row="clod", rough=2.4)
    if pebbles:
        stones(m, pebbles, w, size=size)
    if straw:
        thatch(m, w, straw, 0.0, tone=0.50, long=(0.04, 0.18), patch=0.85, bare=0.05, height=0.007)
    if broad:
        thatch(m, w, broad, 0.0, tone=0.48, long=(0.06, 0.22), width=(0.0045, 0.0095), patch=0.85, bare=0.05, height=0.010)
    if cobbles:
        stones(m, cobbles, w, size=(0.045, 0.110), sink=0.40)
    if straws:
        stalk_bits(m, straws, w)
    if sticks:
        twigs(m, sticks, w, long=(0.04, 0.20))
        twigs(m, max(1, sticks // 3), w, long=(0.12, 0.45), radius=(0.0025, 0.0060))
    if leaves:
        fallen(m, leaves, w, kinds=("willow", "forb"))
    if dung:
        droppings(m, dung, w)
    if green:
        pinegrass(m, spread(r, w, green, 0.16), long=(0.03, 0.09), many=(6, 13))
    return m.finish(period=1.5)


def mat(palette, seed, straw=3400, tone=0.55, bare=0.12, patch=0.7, greens=14, forbs=4, leaves=18, clods=12, pebbles=8, cobbles=0, sticks=3, straws=34, size=(0.005, 0.034), long=(0.07, 0.26), broad=700):
    """A nominal 1.9 x 1.9 m of the ground between the tufts of a meadow: last year's leaves, pressed flat by the snow and gone grey, a few pale ones on top, this year's low green coming through, small broad leaves, and
    where the mat is torn clods, pebbles, now and then a cobble of the old river. It lies to the mesh's +x, as the grasses do. (Four tenths of the meadow's ground lie open between the patches; it was a smooth sheet.)"""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(1.9)
    if broad:                                                                            # brome's dead leaves, half a finger wide: they are what one sees of a mat from a few steps on
        thatch(m, w, broad, 0.0, tone=tone + 0.22, long=(0.09, 0.28), width=(0.0050, 0.0110), patch=patch, bare=bare, height=0.012)
        thatch(m, w, broad // 3, 0.2, tone=tone - 0.16, long=(0.08, 0.24), width=(0.0045, 0.0095), patch=patch, bare=bare, height=0.022)
    if straw:
        thatch(m, w, straw, 0.0, tone=tone + 0.14, long=long, width=(0.0014, 0.0036), patch=patch, bare=bare, height=0.015)
        thatch(m, w, straw // 4, 0.25, tone=tone - 0.20, long=(0.05, 0.17), patch=patch / 2, bare=0.04, height=0.022)
    for x, y in spread(r, w, greens, 0.10) if greens else ():
        row = ("bluegrass", "bluegrass", "fescue", "glaucous")[r.integers(0, 4)]
        tuft(m, int(r.integers(12, 34)), r.uniform(0.012, 0.045), (0.035, r.uniform(0.08, 0.17)), (0.0015, 0.0034), row, r.uniform(0.15, 0.42), first=(0.10, 1.0), dry=0.25, at=(x, y))
    if forbs:
        small_forbs(m, spread(r, w, forbs, 0.22), 0.72)
    if clods:
        stones(m, clods, w, size=(0.010, 0.055), sink=0.60, row="clod", rough=2.4)
    if pebbles:
        stones(m, pebbles, w, size=size)
    if cobbles:
        stones(m, cobbles, w, size=(0.040, 0.120), sink=0.38)
    if straws:
        stalk_bits(m, straws, w, long=(0.04, 0.24))
    if sticks:
        twigs(m, sticks, w, long=(0.05, 0.24))
        twigs(m, max(1, sticks // 3), w, long=(0.14, 0.48), radius=(0.0025, 0.0060))
    if leaves:
        fallen(m, leaves, w, kinds=("willow", "forb"))
    return m.finish(period=1.9)
