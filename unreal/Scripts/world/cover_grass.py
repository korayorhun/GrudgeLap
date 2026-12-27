"""Grasses, blade by blade: tillers in clumps, leaves in their sheaths, flowering stems with the heads of their species, last year's straw.
Builds the meadow patches (near and far) on top of cover_lib. Metres, x east, y north, z up."""
import numpy as np

from cover_lib import FINE, UP, Mesh, across, bend, curve, heading, pick, read, smooth, stations, unit, waves

PROFILE_X, PROFILE_Y = [0.0, 0.10, 0.30, 0.62, 0.86, 1.0], [0.62, 0.86, 1.0, 0.86, 0.50, 0.0]


# ---------------------------------------------------------------------------------------------------------------- parts
def blades(m, root, az, first, amount, length, width, row, u, power=1.7, segments=4, start=None, sheath=0.1, broken=0.05, brown=0.25, reach=(0.05, 0.40), twist=0.7,
           swirl=0.5, lean=None, floor=0.004, thin=1.0, fold=None, kind="blade", roll=None):
    """Grass leaves. start: the share of the length that stands in the sheath. brown: the share of blades with a dried tip, `reach` how far it comes down."""
    n, r = len(root), m.rng
    if n == 0:
        return
    kink_at = np.where(r.random(n) < broken, r.uniform(0.32, 0.72, n), np.nan)
    kink = np.where(np.isfinite(kink_at), r.uniform(0.7, 2.1, n), 0.0)
    bent = np.asarray(amount) * np.where(np.isfinite(kink_at), 0.45, 1.0)
    angle = bend(n, first, bent, power, 0.0 if start is None else start, None if start is None else sheath, np.nan_to_num(kink_at, nan=2.0), kink)
    p, turn = curve(root, az, angle, length, r.normal(0, swirl, n), lean, floor)
    if start is None:
        s = stations(n, {2: (0, 0.55, 1), 3: (0, 0.40, 0.74, 1), 4: (0, 0.30, 0.58, 0.82, 1), 5: (0, 0.20, 0.42, 0.64, 0.84, 1)}[segments], kink_at if segments > 3 else None)
    else:
        b = np.array({3: (0, 0.0, 0.52, 1), 4: (0, 0.0, 0.38, 0.72, 1), 5: (0, 0.0, 0.26, 0.52, 0.78, 1)}[segments], float)[None]
        a = np.broadcast_to(np.asarray(start, float), (n,))[:, None]
        s = a + (1 - a) * b
        s[:, 0] = 0
        hit = np.isfinite(kink_at)
        k = np.clip(kink_at, a[:, 0] + 0.1, 0.85)
        s[hit, 2], s[hit, 3] = k[hit] - 0.02, np.maximum(k[hit] + 0.02, s[hit, 3] * 0)      # two sections tight round the break
        s = np.sort(s, 1)
    path, az_at = read(p, s), read(turn, s)
    along = np.gradient(path, axis=1)
    along = unit(along)
    h = across(az_at)
    h = unit(h - (h * along).sum(-1, keepdims=True) * along)
    o = np.cross(along, h)
    tau = r.normal(0, 0.22, n)[:, None] + r.normal(0, twist, n)[:, None] * s
    if roll is not None:
        tau = tau + np.asarray(roll)[:, None]
    side = h * np.cos(tau)[..., None] + o * np.sin(tau)[..., None]
    share = np.interp(s, PROFILE_X, PROFILE_Y)
    if start is not None:                                                                # the sheath is a thin tube round the shoot, the blade opens at its collar
        share = np.interp((s - a) / (1 - a), PROFILE_X, [0.80, 0.92, 1.0, 0.86, 0.50, 0.0])
        share[:, 0] = 0.34
    w = np.asarray(width)[:, None] * share
    u = np.broadcast_to(np.asarray(u, float), (n,))
    tipped = r.random(n) < brown
    down = 1.0 - r.uniform(*reach, n)
    shade = u[:, None] + np.where(tipped, 1.0, 0.0)[:, None] * (r.uniform(0.75, 1.0, n) - u)[:, None] * smooth(-0.06, 0.12, s - down[:, None])
    if start is not None:                                                                # and pales towards the root, where no light comes
        shade[:, 0] += np.minimum(r.uniform(0.05, 0.55, n), np.maximum(0.92 - u, 0))
    if fold is None:
        fold = np.where(r.random(n) < 0.5, 0.34, -0.34) * r.uniform(0.6, 1.3, n)
    m.ribbon(path, w, side, row, shade, r.random(n), thin=thin, fold=fold, kind=kind)


class Stems:
    """Flowering stems (and dead ones) as curves; draws them and hands out points on them."""

    def __init__(self, m, root, az, first, amount, height, power=2.2, lean=None, broken=0.0, swirl=0.25, floor=0.004):
        n, r = len(root), m.rng
        self.m, self.n, self.length = m, n, np.asarray(height, float)
        self.kink_at = np.where(r.random(n) < broken, r.uniform(0.25, 0.75, n), np.nan)
        kink = np.where(np.isfinite(self.kink_at), r.uniform(0.5, 1.9, n), 0.0)
        angle = bend(n, first, amount, power, kink_at=np.nan_to_num(self.kink_at, nan=2.0), kink=kink)
        self.p, self.turn = curve(root, az, angle, self.length, r.normal(0, swirl, n), lean, floor)
        self.phase = r.random(n)

    def draw(self, radius, row, u, to=None, thin=0.12, sides=3, segments=4, u_top=None):
        base = np.linspace(0, 1, segments + 1) ** 0.9
        s = stations(self.n, base, self.kink_at if segments > 3 else None)
        end = np.ones(self.n) if to is None else np.asarray(to)
        s = s * end[:, None]
        taper = np.interp(s, [0, 0.5, 1.0], [1.0, 0.78, 0.42])
        shade = np.asarray(u)[:, None] if u_top is None else np.asarray(u)[:, None] + (np.asarray(u_top) - np.asarray(u))[:, None] * s
        path, shade, width = read(self.p, s), np.broadcast_to(shade, s.shape), 2.0 * np.asarray(radius)[:, None] * taper
        if sides > 3:
            self.m.tube(path, width / 2, row, shade, self.phase, thin, sides, kind="stem")
        # Two strips crosswise. Nanite keeps a plant's area as it leaves out triangles by letting the open edges grow; a thin closed tube has none and is the first thing to go: flowers and seed
        # heads hung in the air from some ten metres on.
        a = self.m.rng.uniform(0, np.pi, self.n)
        for turn in (0.0, np.pi / 2) if sides == 3 else (0.0,):
            self.m.ribbon(path, width * (1.0 if sides == 3 else 1.5), heading(a + turn), row, shade, self.phase, thin=thin, fold=0.8, tip=False, kind="stem")

    def at(self, i, s):
        """Points and directions of the stems i at the shares s."""
        s = np.asarray(s, float)
        q = read(self.p[i], np.stack([np.clip(s - 0.02, 0, 1), s, np.clip(s + 0.02, 0, 1)], 1))
        return q[:, 1], unit(q[:, 2] - q[:, 0])


def frame(axis):
    e = unit(np.cross(axis, np.array([0.31, 0.17, 0.94])))
    return e, np.cross(axis, e)


def flakes(m, base, direction, length, width, row, u, phase, thin=0.5, kind="head", turn=None):
    """Tiny spikelets: a folded diamond of two triangles, rounded by its normals."""
    n = len(base)
    if n == 0:
        return
    d = unit(direction)
    e, f = frame(d)
    a = m.rng.uniform(0, 2 * np.pi, n) if turn is None else turn
    side = e * np.cos(a)[:, None] + f * np.sin(a)[:, None]
    normal = np.cross(d, side)
    length, width = (np.broadcast_to(np.asarray(v, float), (n,))[:, None] for v in (length, width))
    mid = base + d * length * 0.42 + normal * width * 0.22
    P = np.stack([base, mid - side * width / 2, mid + side * width / 2, base + d * length], 1)
    N = np.stack([normal - 0.5 * d, unit(normal - 0.9 * side), unit(normal + 0.9 * side), normal + 0.5 * d], 1)
    uv = np.broadcast_to(np.array([(0.5, 0.0), (0.0, 0.42), (1.0, 0.42), (0.5, 1.0)]), (n, 4, 2))
    u = np.broadcast_to(np.asarray(u, float), (n,))
    cells = np.array([(0, 1, 2), (1, 3, 2)])[None] + (np.arange(n) * 4)[:, None, None]
    m._emit("plant", P, unit(N), uv, np.repeat(u[:, None], 4, 1), row, phase, np.full((n, 4), thin), cells, kind)


def panicle(m, stems, i, share, row, u, whorls, each, keep, reach, shape, angle, droop, seat, size, body="spindle", thread=0.00045, one_sided=0.0, thin=0.45, awns=0, awn=0.014, sides=3, u_spread=0.10,
            drop=None, thread_row=None):
    """An open or narrow panicle on the stems i, from `share` of their length to the top.
    whorls: nodes; each: branches a node, kept with chance `keep`; reach: longest branch (metres, one a stem); shape(t): its share at height t of the head; angle: branch angle from the axis (low, high);
    droop: how far a branch sinks; seat: shares of a branch that carry a spikelet; size: length, width, thickness of a spikelet."""
    r, k = m.rng, len(i)
    if k == 0:
        return
    t = np.clip((np.arange(whorls) + 0.15) / whorls, 0, 1)[None, :, None] + r.normal(0, 0.03, (k, whorls, each))
    on = r.random((k, whorls, each)) < keep
    stem = np.repeat(np.arange(k), whorls * each).reshape(k, whorls, each)
    t, stem = np.clip(t[on], 0, 0.97), stem[on]
    s = share[stem] + (1 - share[stem]) * t
    node, axis = stems.at(i[stem], s)
    e, f = frame(axis)
    lean_to = r.uniform(0, 2 * np.pi, k)[stem]                              # one-sided heads hang to the lee
    b = lean_to + r.uniform(-np.pi, np.pi, len(stem)) * (1 - one_sided)
    a = r.uniform(*angle, len(stem)) * (1 - 0.35 * t)
    d = axis * np.cos(a)[:, None] + (e * np.cos(b)[:, None] + f * np.sin(b)[:, None]) * np.sin(a)[:, None]
    long = reach[stem] * shape(t) * r.uniform(0.6, 1.15, len(stem))
    x = np.array([0.0, 0.55, 1.0])[None, :, None]
    sink = np.broadcast_to(droop, (len(stem),)) * r.uniform(0.5, 1.4, len(stem))
    path = node[:, None] + (d[:, None] * x + np.array([0, 0, -1.0]) * (x ** 2) * sink[:, None, None]) * long[:, None, None]
    phase = stems.phase[i][stem]
    tone = np.clip(u[stem] + r.normal(0, u_spread, len(stem)), 0, 1)
    side = unit(np.cross(d, r.normal(size=d.shape)))
    m.ribbon(path[:, [0, 2]], thread * 1.2 * np.array([1.0, 0.0])[None], side, thread_row or row, tone * 0.8 if thread_row is None else tone, phase, thin=0.3, fold=0.8, kind="thread")
    base, way, tones, phases = [], [], [], []
    for q, chance in seat:
        got = r.random(len(stem)) < chance
        c = np.full((got.sum(), 1), q)
        p1 = node[got] + (d[got] * c + np.array([0, 0, -1.0]) * c ** 2 * sink[got][:, None]) * long[got][:, None]
        dq = d[got] + np.array([0, 0, -2.0]) * c * sink[got][:, None]
        base.append(p1)
        way.append(unit(unit(dq) + r.normal(0, 0.22, dq.shape)))
        tones.append(tone[got])
        phases.append(phase[got])
    top, axis = stems.at(i, np.ones(k) * 0.995)
    base, way = np.concatenate(base + [top]), np.concatenate(way + [axis])
    tones, phases = np.concatenate(tones + [u]), np.concatenate(phases + [stems.phase[i]])
    n = len(base)
    if drop is not None:
        way = unit(way + np.array([0, 0, -1.0]) * drop)
    long = size[0] * r.uniform(0.75, 1.2, n)
    if body == "spindle":
        e, f = frame(way)
        turn = r.uniform(0, 2 * np.pi, n)[:, None]
        m.spindle(base, way, e * np.cos(turn) + f * np.sin(turn), long, size[1] * r.uniform(0.8, 1.2, n), size[2], row, np.clip(tones + r.normal(0, 0.06, n), 0, 1), phases, thin=thin, sides=sides)
    else:
        flakes(m, base, way, long, size[1] * r.uniform(0.8, 1.2, n), row, np.clip(tones + r.normal(0, 0.06, n), 0, 1), phases, thin=thin)
    if awns:
        o = np.repeat(np.arange(n), awns)
        w = unit(way[o] + r.normal(0, 0.16, (len(o), 3)))
        from_ = base[o] + way[o] * (long[o] * r.uniform(0.35, 0.95, len(o)))[:, None]
        tip = from_ + w * (awn * r.uniform(0.7, 1.25, len(o)))[:, None]
        m.ribbon(np.stack([from_, tip], 1), np.array([[0.00042, 0.0]]), unit(np.cross(w, r.normal(size=w.shape))), row, np.clip(tones[o] + 0.12, 0, 1), phases[o], thin=0.6, fold=0.6, kind="awn")


def spike(m, stems, i, share, row, u, count, size, angle=(0.16, 0.42), thin=0.4, awn=0.0):
    """A wheatgrass spike: spikelets left and right of the axis, pressed to it."""
    r, k = m.rng, len(i)
    if k == 0:
        return
    j = np.tile(np.arange(count), k)
    stem = np.repeat(np.arange(k), count)
    t = (j + 0.5) / count + r.normal(0, 0.012, len(j))
    node, axis = stems.at(i[stem], share[stem] + (1 - share[stem]) * np.clip(t, 0, 0.98))
    e, f = frame(axis)
    plane = r.uniform(0, 2 * np.pi, k)[stem]
    flat = e * np.cos(plane)[:, None] + f * np.sin(plane)[:, None]
    a = r.uniform(*angle, len(j)) * np.where(j % 2, 1, -1)
    d = axis * np.cos(a)[:, None] + flat * np.sin(a)[:, None]
    long = size[0] * r.uniform(0.8, 1.15, len(j)) * np.interp(t, [0, 0.2, 0.8, 1], [0.75, 1, 0.95, 0.7])
    m.spindle(node, d, np.cross(axis, flat), long, size[1], size[2], row, np.clip(u[stem] + r.normal(0, 0.07, len(j)), 0, 1), stems.phase[i][stem], thin=thin)
    if awn:
        tip = node + d * long[:, None]
        w = unit(d + r.normal(0, 0.10, d.shape))
        m.ribbon(np.stack([tip - d * 0.002, tip + w * (awn * r.uniform(0.6, 1.3, len(j)))[:, None]], 1), np.array([[0.00045, 0.0]]), unit(np.cross(w, r.normal(size=w.shape))), row, np.clip(u[stem] + 0.1, 0, 1), stems.phase[i][stem], thin=0.6, fold=0.6, kind="awn")


def cob(m, stems, i, share, row, u, radius, bristles, size):
    """A dense cylinder (timothy) or a loose one (Junegrass): short spikelets all round the axis."""
    r, k = m.rng, len(i)
    if k == 0:
        return
    if radius > 0.002:
        s = share[:, None] + (1 - share[:, None]) * np.array([0.0, 0.06, 0.4, 0.75, 0.95, 1.0])[None]
        m.tube(read(stems.p[i], s), radius * np.array([[0.35, 0.95, 1.0, 0.95, 0.6, 0.0]]) * r.uniform(0.85, 1.15, k)[:, None], row, u, stems.phase[i], thin=0.25, sides=5, kind="head")
    stem = np.repeat(np.arange(k), bristles)
    t = r.uniform(0.0, 1.0, len(stem))
    node, axis = stems.at(i[stem], share[stem] + (1 - share[stem]) * t)
    e, f = frame(axis)
    b = r.uniform(0, 2 * np.pi, len(stem))
    out = e * np.cos(b)[:, None] + f * np.sin(b)[:, None]
    lobes = 1.0 if radius > 0.002 else 0.55 + 0.45 * np.sin(t * 26 + stem * 1.7)
    taper = np.interp(t, [0, 0.12, 0.8, 1], [0.6, 1, 0.8, 0.35]) * lobes
    d = unit(axis * 1.0 + out * r.uniform(0.35, 0.9, len(stem))[:, None])
    flakes(m, node + out * (radius * 0.85 * taper)[:, None], d, size[0] * r.uniform(0.7, 1.3, len(stem)) * (0.6 + 0.4 * taper), size[1], row, np.clip(u[stem] + r.normal(0, 0.10, len(stem)), 0, 1), stems.phase[i][stem], thin=0.45)


def broad(m, base, az, first, amount, length, width, row, u, profile, K=5, crease=0.12, wave=0.0, thin=0.9, swirl=0.2, wide=3, power=1.4, kind="leaf", roll=0.0, floor=0.003, brown=0.0, lean=None, at=None, sweep=None,
          ruffle=0.0, ribs=0.0, twist=0.25, tip=True, lift=None, rib=None, veins=None):
    """Broad leaves and petals with a midrib. profile = (shares, widths); at: the shares where the sections lie; crease: how far the edges stand up from the midrib, as a share of the width there;
    sweep = (shares, lengths): how far the edges run back towards the root (arrow leaves, dandelion teeth), as a share of the length; ruffle: wavy edges, as a share of the width; ribs: corrugation across;
    lift = (n, 3): use this direction as the leaf's own axis instead of the vertical one; rib = (palette row, u, width): a raised midrib as a strip of its own;
    veins = (relief, tone): every other section stands up by that share of the width and is lighter or darker, which quilts the leaf between its side veins."""
    n, r = len(base), m.rng
    if n == 0:
        return
    angle = bend(n, first, amount, power)
    p, turn = curve(np.zeros((n, 3)) if lift is not None else base, az, angle, length, r.normal(0, swirl, n), lean, None if lift is not None else floor)
    s = np.broadcast_to(np.linspace(0, 1, K) if at is None else np.asarray(at, float), (n, K if at is None else len(at)))
    path, az_at = read(p, s), read(turn, s)
    along = unit(np.gradient(path, axis=1))
    h = across(az_at)
    h = unit(h - (h * along).sum(-1, keepdims=True) * along)
    o = np.cross(along, h)
    tau = (r.normal(0, 0.18, n) + np.asarray(roll))[:, None] + r.normal(0, twist, n)[:, None] * s
    if wave:
        tau = tau + wave * np.sin(s * 9.0 + r.uniform(0, 6.28, n)[:, None])
    side = h * np.cos(tau)[..., None] + o * np.sin(tau)[..., None]
    up = np.cross(along, side)
    if lift is not None:                                                                 # turn the finished leaf from the vertical onto its axis
        axis = unit(lift)
        e, f = frame(axis)
        base3 = np.stack([e, f, axis], -1)                                               # columns: where x, y, z go
        path, along, side, up = (np.einsum("nij,nkj->nki", base3, q) for q in (path, along, side, up))
        path = path + base[:, None]
    w = np.asarray(width, float).reshape(-1, 1) * np.interp(s, *profile)
    a = np.linspace(-1, 1, wide)
    off = np.abs(a)
    grid = path[:, :, None] + side[:, :, None] * (a[None, None, :, None] * w[..., None, None] / 2)
    rise = crease * off[None, None] * w[..., None] / 2 * 1.6
    if ruffle:
        ph = r.uniform(0, 6.28, (n, 1, 2))
        k = r.uniform(13, 21, (n, 1, 2))
        edge = np.sin(s[..., None] * k + ph) * ruffle * w[..., None]
        rise = rise + np.where(a[None, None] < 0, edge[..., :1], edge[..., 1:]) * off[None, None] ** 1.5
    if ribs:
        rise = rise + ribs * w[..., None] * np.where(np.arange(wide) % 2, 1.0, -1.0)[None, None]
    beat = np.where(np.arange(s.shape[1]) % 2, 1.0, -1.0)[None, :, None] * np.sin(np.clip(s, 0, 1) * np.pi)[..., None] * (1 - 0.55 * off[None, None])
    if veins:
        rise = rise + veins[0] * w[..., None] * beat * np.minimum(off * 4, 1)[None, None]
    grid = grid + up[:, :, None] * rise[..., None]
    if sweep is not None:
        back = np.interp(s, *sweep) * np.asarray(length, float).reshape(-1, 1)
        grid = grid - along[:, :, None] * (back[..., None] * off[None, None] ** 1.6)[..., None]
    if lift is None and floor is not None:
        grid[..., 2] = np.maximum(grid[..., 2], floor)
    u = np.broadcast_to(np.asarray(u, float), (n,))[:, None] + (0.0 if not brown else np.where(r.random(n) < brown, 0.55, 0.0)[:, None] * smooth(0.55, 1.0, s))
    phase = r.random(n)
    u = np.broadcast_to(u, s.shape)
    if veins:
        u = u[..., None] + veins[1] * (beat + r.normal(0, 0.6, grid.shape[:3]))
    m.sheet(grid, row, u, phase, thin=thin, tip=tip, puff=0.12, kind=kind)
    if rib:
        line = grid[:, :, wide // 2] + up * (0.0004 + 0.10 * rib[2])
        m.ribbon(line, np.asarray(rib[2]) * np.interp(s, [0, 0.4, 1], [1.0, 0.75, 0.0]), side, rib[0], np.clip(rib[1] + r.normal(0, 0.1, n), 0, 1), phase, thin=0.5, fold=0.7, kind=kind)


# ---------------------------------------------------------------------------------------------------------------- the patch
class Window:
    """The density of a patch: round, full in the middle, fading out past the nominal square so that neighbours grow into each other. It is one disc blurred by another. Their radii are chosen so that
    their spectra vanish at the lattice's first two frequencies (J1 is zero at 3.8317 = 2 pi r / spacing, and again for the diagonal): set at every point of a square lattice the windows add up to an
    even cover, however each patch is turned."""

    def __init__(self, spacing):
        self.spacing = spacing
        self.wide, self.narrow = 3.8317 / (2 * np.pi) * spacing, 3.8317 / (2 * np.pi * np.sqrt(2)) * spacing      # 0.610 and 0.431 of the spacing
        self.outer = self.wide + self.narrow
        self.area = np.pi * self.wide ** 2                                               # the integral of the window: a patch of n plants has n / area of them a square metre in its middle

    def __call__(self, x, y):
        """The share of the small disc round (x, y) that lies in the big one: 1 in the middle, 0 from `outer` on."""
        big, small = self.wide, self.narrow
        d = np.clip(np.hypot(x, y), big - small + 1e-9, self.outer - 1e-9)
        p = small ** 2 * np.arccos(np.clip((d * d + small ** 2 - big ** 2) / (2 * d * small), -1, 1)) + big ** 2 * np.arccos(np.clip((d * d + big ** 2 - small ** 2) / (2 * d * big), -1, 1))
        p = p - 0.5 * np.sqrt(np.maximum((-d + small + big) * (d + small - big) * (d - small + big) * (d + small + big), 0))
        r = np.hypot(x, y)
        return np.where(r <= big - small, 1.0, np.where(r >= self.outer, 0.0, p / (np.pi * small ** 2)))

    def sample(self, rng, n):
        """n points with this density."""
        out = np.zeros((n, 2))
        for radius in (self.wide, self.narrow):
            a, q = rng.uniform(0, 2 * np.pi, n), np.sqrt(rng.random(n)) * radius
            out += np.stack([np.cos(a) * q, np.sin(a) * q], 1)
        return out


def spread(rng, window, count, gap):
    """About `count` plants under the window, none closer than `gap`: an even field of darts, thinned out by the window afterwards (thinning first would crowd the middle and starve the rim)."""
    if gap <= 0:
        return window.sample(rng, count)
    peak = count / window.area
    side = 2 * window.outer
    x, y = rng.uniform(-window.outer, window.outer, (2, int(peak * side ** 2 * 7) + 20))
    cells, out = {}, []
    for a, b in zip(x, y):
        i, j = int(a // gap), int(b // gap)
        if any((a - p) ** 2 + (b - q) ** 2 < gap * gap for di in (-1, 0, 1) for dj in (-1, 0, 1) for p, q in cells.get((i + di, j + dj), ())):
            continue
        cells.setdefault((i, j), []).append((a, b))
        out.append((a, b))
    out = np.array(out)
    share = peak / (len(out) / side ** 2)
    assert share < 1.0, f"a gap of {gap} m leaves no room for {count} plants"
    return out[rng.random(len(out)) < share * window(out[:, 0], out[:, 1])]


# Species of the sward. blade: length of a leaf blade, width; rise: how high on the shoot the topmost leaf leaves its sheath (metres); first, amount: angle there and further bend (radians);
# many: shoots a clump; ring: clump radius; per: leaves a shoot; culm: share of shoots that flower; height: of the flowering stems.
SPECIES = {
    "bluegrass": dict(row="bluegrass", blade=(0.14, 0.27), width=(0.0026, 0.0042), rise=0.10, first=(0.03, 0.26), amount=(0.10, 1.00), many=(5, 9), ring=0.045, per=(3, 4), culm=0.12, height=(0.36, 0.56), head="bluegrass", u=0.24),
    "brome": dict(row="brome", blade=(0.15, 0.27), width=(0.0046, 0.0066), rise=0.26, first=(0.06, 0.30), amount=(0.05, 0.80), many=(4, 7), ring=0.060, per=(3, 5), culm=0.27, height=(0.52, 0.70), head="brome", u=0.22),
    "fescue": dict(row="fescue", blade=(0.14, 0.29), width=(0.0016, 0.0022), rise=0.02, first=(0.03, 0.45), amount=(0.10, 0.65), many=(16, 28), ring=0.034, per=(2, 3), culm=0.06, height=(0.40, 0.60), head="fescue", u=0.32),
    "wheat": dict(row="wheat", blade=(0.13, 0.24), width=(0.0030, 0.0046), rise=0.24, first=(0.06, 0.34), amount=(0.05, 0.60), many=(5, 9), ring=0.055, per=(3, 4), culm=0.18, height=(0.48, 0.70), head="wheat", u=0.26),
    "timothy": dict(row="brome", blade=(0.12, 0.22), width=(0.0040, 0.0060), rise=0.22, first=(0.08, 0.36), amount=(0.10, 0.75), many=(3, 6), ring=0.035, per=(3, 4), culm=0.34, height=(0.46, 0.66), head="timothy", u=0.16),
    "june": dict(row="fescue", blade=(0.09, 0.18), width=(0.0018, 0.0026), rise=0.02, first=(0.04, 0.55), amount=(0.10, 0.80), many=(10, 18), ring=0.026, per=(2, 3), culm=0.12, height=(0.28, 0.44), head="june", u=0.40),
    "redtop": dict(row="bluegrass", blade=(0.13, 0.24), width=(0.0032, 0.0050), rise=0.20, first=(0.05, 0.30), amount=(0.05, 0.75), many=(4, 7), ring=0.045, per=(3, 4), culm=0.42, height=(0.46, 0.68), head="redtop", u=0.30),
    # The blue-green kinds with a bloom on their leaves, which stand in patches of their own beside the yellow-green ones (0.98), and the red-brown cheatgrass.
    "bluebrome": dict(row="glaucous", blade=(0.16, 0.30), width=(0.0046, 0.0068), rise=0.27, first=(0.06, 0.32), amount=(0.10, 1.05), many=(4, 7), ring=0.060, per=(3, 5), culm=0.30, height=(0.54, 0.78), head="brome", u=0.20),
    "bluewheat": dict(row="glaucous", blade=(0.14, 0.26), width=(0.0028, 0.0044), rise=0.26, first=(0.05, 0.36), amount=(0.05, 0.70), many=(5, 9), ring=0.050, per=(3, 4), culm=0.26, height=(0.50, 0.82), head="wheat", u=0.24),
    "cheat": dict(row="cheat", blade=(0.07, 0.15), width=(0.0018, 0.0030), rise=0.10, first=(0.05, 0.45), amount=(0.30, 1.40), many=(6, 11), ring=0.036, per=(2, 3), culm=0.55, height=(0.26, 0.46), head="cheat", u=0.45),
}


def nodding(m, stems, i, share, row, u, lee, count, size, thin=0.45):
    """The brome's head: thin branches swept to the lee, every spikelet hanging the same way like the barbs of a feather."""
    r, k = m.rng, len(i)
    if k == 0:
        return
    stem = np.repeat(np.arange(k), count)
    t = r.beta(1.15, 1.1, len(stem))
    node, axis = stems.at(i[stem], share[stem] + (1 - share[stem]) * np.clip(np.floor(t * 7) / 7 + r.normal(0, 0.01, len(stem)), 0, 0.99))
    side = heading(lee)[stem]
    open_ = r.uniform(0.15, 1.0, k)[stem]                                                # fresh heads stand open, ripe ones hang shut
    d = unit(axis * (0.75 - 0.2 * open_)[:, None] + side * (0.35 + 0.45 * open_)[:, None] + r.normal(0, 0.12 + 0.30 * open_[:, None], (len(stem), 3)))
    reach = (stems.length[i] * (1 - share))[stem] * (0.42 - 0.30 * t) * r.uniform(0.35, 1.1, len(stem))
    sink = r.uniform(0.35, 0.9, len(stem))
    x = np.array([0.0, 0.55, 1.0])[None, :, None]
    path = node[:, None] + (d[:, None] * x + np.array([0, 0, -1.0]) * x ** 2 * sink[:, None, None]) * reach[:, None, None]
    phase = stems.phase[i][stem]
    tone = np.clip(u[stem] + r.normal(0, 0.09, len(stem)), 0, 1)
    own = r.random(len(stem)) < 0.38                                                     # the others sit on a neighbour's branch
    m.ribbon(path[own][:, [0, 2]], 0.00060 * np.array([[1.0, 0.0]]), unit(np.cross(d[own], r.normal(size=(own.sum(), 3)))), row, tone[own] * 0.8, phase[own], thin=0.3, fold=0.8, kind="thread")
    way = unit(d * 0.55 + side * 0.35 + np.array([0, 0, -1.0]) * (0.35 + 0.6 * sink)[:, None] + r.normal(0, 0.13, (len(stem), 3)))
    flat = unit(np.cross(way, UP) + r.normal(0, 0.5, way.shape))
    long, wide = size[0] * r.uniform(0.72, 1.2, len(stem)), size[1] * r.uniform(0.75, 1.2, len(stem))
    body = r.random(len(stem)) < 0.18
    m.spindle(path[body, -1], way[body], flat[body], long[body], wide[body], size[2], row, tone[body], phase[body], thin=thin, at=(0.36,))
    flakes(m, path[~body, -1], way[~body], long[~body], wide[~body] * 1.1, row, tone[~body], phase[~body], thin=thin)


def heads(m, kind, stems, i, u, vigour, lee):
    """The heads of a species on the stems i; u 0 fresh .. 1 dry. Returns the share of the stem below the head."""
    r, k = m.rng, len(i)
    if k == 0:
        return np.ones(0)
    L = stems.length[i]
    if kind == "brome":
        long = r.uniform(0.12, 0.20, k) * vigour
        share = 1 - long / L
        nodding(m, stems, i, share, "brome_head", u, lee, 26, (0.032, 0.0046, 0.0026), thin=0.5)
    elif kind == "bluegrass":
        long = r.uniform(0.06, 0.11, k) * vigour
        share = 1 - long / L
        shut = np.clip(u, 0.1, 1)                                                        # ripe panicles close
        panicle(m, stems, i, share, "bluegrass_head", u, 6, 3, 0.80, long * (0.46 - 0.22 * shut), lambda t: (1.02 - t) ** 0.8, (0.55, 1.35), 0.15, ((1.0, 1.0), (0.66, 0.95)), (0.0078, 0.0033, 0.0015), body="flake", thread=0.0004)
    elif kind == "redtop":                                                               # dense, upright, russet: the vertical strokes in the photographs
        long = r.uniform(0.09, 0.17, k) * vigour
        share = 1 - long / L
        panicle(m, stems, i, share, "russet_head", u, 10, 3, 0.80, long * 0.17, lambda t: 1.0 - 0.75 * t, (0.20, 0.60), 0.10, ((1.0, 1.0), (0.45, 0.6)), (0.0125, 0.0046, 0.0020), body="flake", thread=0.0004)
    elif kind == "fescue":
        long = r.uniform(0.07, 0.13, k) * vigour
        share = 1 - long / L
        panicle(m, stems, i, share, "fescue_head", u, 8, 2, 0.85, long * 0.22, lambda t: 1.0 - 0.7 * t, (0.15, 0.50), 0.15, ((1.0, 1.0), (0.5, 0.8)), (0.0115, 0.0028, 0.0016), body="flake")
    elif kind == "wheat":
        long = r.uniform(0.08, 0.15, k) * vigour
        share = 1 - long / L
        spike(m, stems, i, share, "wheat_head", u, 14, (0.0145, 0.0036, 0.0020))
    elif kind == "timothy":
        long = r.uniform(0.04, 0.085, k) * vigour
        share = 1 - long / L
        cob(m, stems, i, share, "timothy_head", u, 0.0034, 40, (0.0045, 0.0014))
    elif kind == "cheat":                                                                # russet, long-bristled, bowed right over
        long = r.uniform(0.06, 0.11, k) * vigour
        share = 1 - long / L
        nodding(m, stems, i, share, "cheat_head", u, lee, 15, (0.021, 0.0032, 0.0018), thin=0.5)
    elif kind == "june":
        long = r.uniform(0.045, 0.085, k) * vigour
        share = 1 - long / L
        cob(m, stems, i, share, "fescue_head", u, 0.0014, 48, (0.0072, 0.0020))
    return share


def sward(m, clumps, kind, vigour, tone, lean, dryness=0.0, culms=1.0, ripe=0.4, broken=0.045, limp=1.0, cap=(0.62, 0.74), astray=0.8, bow=1.0):
    """All clumps of one species: shoots, their leaves, the flowering stems and heads. clumps (n, 2), vigour (n) height factor, tone (n) shift along the palette, lean (n, 2).
    cap: metres no stem stands higher than; astray: radians the heads stray from the way the meadow leans; bow: how far they bend over."""
    r, s = m.rng, SPECIES[kind]
    n = len(clumps)
    if n == 0:
        return
    many = r.integers(s["many"][0], s["many"][1] + 1, n)
    c = np.repeat(np.arange(n), many)
    k = len(c)
    ring = s["ring"] * np.sqrt(vigour)[c]
    a, q = r.uniform(0, 2 * np.pi, k), np.sqrt(r.random(k))
    x, y = clumps[c, 0] + np.cos(a) * q * ring, clumps[c, 1] + np.sin(a) * q * ring
    root = np.stack([x, y, np.zeros(k)], 1)
    out = 0.02 + 0.11 * q * r.uniform(0.3, 1.5, k)                                       # shoots lean away from the clump's middle
    push = np.stack([np.cos(a), np.sin(a)], 1) * out[:, None] + lean[c] + r.normal(0, 0.035, (k, 2))
    size = np.clip(vigour[c] * np.exp(r.normal(0, 0.16, k)), 0.22, 1.40 * cap[1] / 0.74)
    shade = s["u"] + tone[c] + r.normal(0, 0.06, k)
    limp = limp * np.exp(r.normal(0, 0.32, n))[c]                                        # one tuft stands, the next one has given way
    plane = r.uniform(0, 2 * np.pi, k)
    flowers = r.random(k) < s["culm"] * culms

    # Leaves in two rows, left and right of the shoot. The lowest is the oldest: longest, furthest bent, first to dry; the youngest stands up in the middle.
    per = r.integers(s["per"][0], s["per"][1] + 1, k)
    per = np.where(flowers, 1, per)
    t = np.repeat(np.arange(k), per)
    order = np.concatenate([np.arange(v) for v in per])
    age = 1.0 - (order + 0.5) / per[t]
    j = len(t)
    blade = r.uniform(*s["blade"], j) * size[t] * (0.80 + 0.35 * age)
    stand = (0.012 + s["rise"] * (1 - age) * r.uniform(0.75, 1.2, j)) * size[t]
    length = blade + stand
    first = pick(r, *s["first"], j) * (0.40 + 0.95 * age)
    amount = pick(r, *s["amount"], j) * (0.50 + 0.85 * age) * np.clip(blade / np.mean(s["blade"]), 0.6, 1.4) * limp[t]
    az = plane[t] + np.pi * (order % 2) + r.normal(0, 0.45, j)
    u = np.clip(shade[t] + 0.10 * (age - 0.5) + r.normal(0, 0.055, j) + dryness * r.random(j) ** 2, 0.0, 0.95)
    dead = r.random(j) < (0.17 + 0.35 * dryness) * age ** 2 * 2
    u = np.where(dead, r.uniform(0.80, 0.98, j), u)
    width = pick(r, *s["width"], j) * np.clip(size[t], 0.7, 1.15) ** 0.5 * np.exp(r.normal(-0.10, 0.30, j))
    for long_ in (False, True):                                                          # long leaves get four segments, the others three
        w = (blade > np.mean(s["blade"]) * 1.02) == long_
        blades(m, root[t[w]], az[w], first[w], amount[w], length[w], width[w], s["row"], u[w], segments=4 if long_ else 3, start=(stand / length)[w], sheath=0.03, broken=broken * 2 if long_ else 0.0,
               brown=0.18 + 0.4 * dryness, lean=push[t[w]], thin=np.where(dead[w], 0.7, 1.0))

    i = np.flatnonzero(flowers)
    if len(i) == 0:
        return
    tall = np.minimum(r.uniform(*s["height"], len(i)) * vigour[c[i]] ** 0.7, r.uniform(*cap, len(i)))
    age = np.clip(ripe + 0.7 * tone[c[i]] + r.normal(0, 0.18, len(i)), 0.02, 1.0)
    nod = {"brome": (0.55, 1.45), "bluegrass": (0.05, 0.45), "fescue": (0.10, 0.60), "wheat": (0.03, 0.35), "timothy": (0.02, 0.20), "june": (0.02, 0.25), "redtop": (0.03, 0.40), "bluebrome": (0.60, 1.60), "bluewheat": (0.05, 0.45), "cheat": (0.90, 1.90)}[kind]
    wind = np.arctan2(lean[c[i], 1], lean[c[i], 0]) + r.normal(0, astray, len(i))        # heads nod with the lean of the meadow
    stems = Stems(m, root[i], wind, r.uniform(0.0, 0.06, len(i)), r.uniform(*nod, len(i)) * bow, tall, power=3.4 if kind in ("brome", "bluebrome") else 2.6, lean=push[i] * 0.45 + r.normal(0, 0.03, (len(i), 2)))
    share = heads(m, s["head"], stems, np.arange(len(i)), age, np.clip(vigour[c[i]], 0.7, 1.2), wind)
    stems.draw(np.full(len(i), {"brome": 0.00120, "timothy": 0.0011, "wheat": 0.0010, "redtop": 0.0010, "bluebrome": 0.00120, "bluewheat": 0.0010}.get(kind, 0.0008)), "culm", np.clip(0.05 + 0.5 * age ** 1.5, 0, 1), u_top=np.clip(0.1 + 0.75 * age, 0, 1), segments=3)
    # leaves on the stem, from its nodes, smaller upwards
    nodes = {"brome": (0.20, 0.38, 0.56), "wheat": (0.16, 0.38), "timothy": (0.16, 0.36, 0.54), "bluegrass": (0.24, 0.45), "fescue": (0.25,), "june": (0.2,), "redtop": (0.20, 0.42), "bluebrome": (0.20, 0.38, 0.56), "bluewheat": (0.16, 0.38), "cheat": (0.25, 0.5)}[kind]
    for q, at in enumerate(nodes):
        p, d = stems.at(np.arange(len(i)), np.minimum(at + r.normal(0, 0.03, len(i)), share - 0.04))
        length = r.uniform(*s["blade"], len(i)) * (1.05 - 0.17 * q) * size[i]
        blades(m, p, plane[i] + np.pi * q + r.normal(0, 0.4, len(i)), r.uniform(0.25, 0.65, len(i)), r.uniform(0.2, 1.3, len(i)) * limp[i], length, pick(r, *s["width"], len(i)) * 1.05, s["row"],
               np.clip(shade[i] + 0.05 + 0.35 * age * (q == 0), 0, 0.95), segments=4 if q < 2 else 3, broken=0.08, brown=0.30, lean=push[i] * 0.5)


def dead_leaves(m, clumps, count, tone=0.35, low=0.6, long=(0.08, 0.26), width=(0.0018, 0.0036), segments=3, spread_=0.055, thin=0.55, floor=(0.002, 0.022)):
    """Last year's leaves round the clumps: bleached, broken, half lying."""
    r = m.rng
    c = r.integers(0, len(clumps), count)
    xy = clumps[c] + r.normal(0, spread_, (count, 2))
    root = np.stack([xy[:, 0], xy[:, 1], r.uniform(0.0, 0.03, count) * (r.random(count) < 0.6)], 1)
    first = np.where(r.random(count) < low, r.uniform(1.05, 1.65, count), r.uniform(0.25, 1.05, count))
    blades(m, root, r.uniform(0, 2 * np.pi, count), first, r.normal(0.25, 0.55, count), r.uniform(*long, count), r.uniform(*width, count), "straw", np.clip(r.normal(tone, 0.22, count), 0, 1),
           segments=segments, broken=0.0 if segments < 4 else 0.35, brown=0.15, twist=1.3, swirl=0.9, floor=r.uniform(*floor, count), thin=thin, kind="straw")


def dead_stems(m, clumps, count, height=(0.18, 0.48), tone=0.35, broken=0.35, radius=0.0009):
    """Last year's flowering stems, still standing or snapped."""
    r = m.rng
    if count == 0:
        return
    c = r.integers(0, len(clumps), count)
    xy = clumps[c] + r.normal(0, 0.035, (count, 2))
    stems = Stems(m, np.stack([xy[:, 0], xy[:, 1], np.zeros(count)], 1), r.uniform(0, 2 * np.pi, count), r.uniform(0.05, 0.55, count), r.uniform(-0.1, 0.35, count), r.uniform(*height, count), broken=broken, swirl=0.15)
    stems.draw(np.full(count, radius), "straw", np.clip(r.normal(tone, 0.2, count), 0, 0.9), thin=0.15, segments=4)


def small_forbs(m, centres, vigour=1.0):
    """Little broad-leaved plants between the grass: lance leaves, clover, rosettes; no flowers (those are plants of their own)."""
    r = m.rng
    for x, y in centres:
        kind = r.integers(0, 3)
        size = vigour * r.uniform(0.7, 1.3)
        tone = np.clip(r.normal(0.3, 0.12), 0.02, 0.7)
        if kind == 0:                                                    # a tuft of lance-shaped leaves
            n = r.integers(5, 10)
            a = r.uniform(0, 6.28) + np.arange(n) * 2.4
            broad(m, np.tile([x, y, 0.0], (n, 1)) + np.concatenate([r.normal(0, 0.008, (n, 2)), np.zeros((n, 1))], 1), a, r.uniform(0.25, 0.8, n), r.uniform(0.3, 1.1, n), r.uniform(0.07, 0.15, n) * size,
                  r.uniform(0.010, 0.020, n) * size, "forb", np.clip(tone + r.normal(0, 0.08, n), 0, 1), ([0, 0.15, 0.55, 0.8, 1], [0.25, 0.4, 1.0, 0.75, 0.0]), K=5, brown=0.2)
        elif kind == 1:                                                  # clover: three leaflets on a thin stalk
            n = r.integers(8, 16)
            a, q = r.uniform(0, 6.28, n), np.sqrt(r.random(n)) * 0.07 * size
            foot = np.stack([x + np.cos(a) * q, y + np.sin(a) * q, np.zeros(n)], 1)
            stalk = Stems(m, foot, a, r.uniform(0.05, 0.5, n), r.uniform(0, 0.5, n), r.uniform(0.05, 0.13, n) * size)
            stalk.draw(np.full(n, 0.0005), "forb", np.full(n, tone), segments=2, thin=0.3)
            top, d = stalk.at(np.arange(n), np.ones(n))
            for b in range(3):
                broad(m, top, a + b * 2.094 + r.normal(0, 0.1, n), r.uniform(1.0, 1.45, n), r.uniform(0.0, 0.5, n), r.uniform(0.013, 0.021, n) * size, r.uniform(0.010, 0.015, n) * size, "forb",
                      np.clip(tone + r.normal(0, 0.06, n), 0, 1), ([0, 0.3, 0.75, 1], [0.15, 0.7, 1.0, 0.0]), K=4, crease=0.10)
        else:                                                            # a leafy shoot
            n = r.integers(2, 5)
            stalk = Stems(m, np.stack([x + r.normal(0, 0.015, n), y + r.normal(0, 0.015, n), np.zeros(n)], 1), r.uniform(0, 6.28, n), r.uniform(0.0, 0.35, n), r.uniform(0, 0.3, n), r.uniform(0.12, 0.26, n) * size)
            stalk.draw(np.full(n, 0.0010), "forb", np.full(n, min(tone + 0.15, 1)), segments=3)
            e = 9
            i = np.repeat(np.arange(n), e)
            q = np.tile((np.arange(e) + 0.6) / e, n)
            p, d = stalk.at(i, q)
            broad(m, p, np.tile(np.arange(e) * 2.4, n) + r.normal(0, 0.2, n * e), r.uniform(0.7, 1.2, n * e), r.uniform(0.1, 0.7, n * e), r.uniform(0.028, 0.05, n * e) * size * (1.1 - 0.5 * q), r.uniform(0.006, 0.010, n * e) * size,
                  "forb", np.clip(tone + r.normal(0, 0.06, n * e) + 0.35 * (q < 0.25), 0, 1), ([0, 0.2, 0.5, 0.8, 1], [0.3, 0.8, 1.0, 0.6, 0.0]), K=4, crease=0.1)


def tall_patch(palette, seed, mix, straw=1.0, height=1.0, ripe=0.4, tone=0.0, clumps=385, forbs=16, wind=0.17, culms=1.0, mat=1100, gaps=0.0, bare=0.0, uneven=1.6, limp=1.25, lodged=0.0, cap=(0.66, 0.92), pebbles=0, sticks=0, leaves=0):
    """A nominal 2 x 2 m of mixed meadow. mix: species -> share of the clumps; gaps: how much of it stays open (roadsides). The meadow leans to the mesh's +x: scatter.py turns every patch so that this is the
    lee side, and the whole stand is blown one way. uneven: how far the heights spread; lodged: how flat the wind and the rain have laid it (0 standing, 1 lying); pebbles, sticks, leaves: what lies between the tufts."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(2.0)
    c = spread(r, w, clumps, 0.055)
    if gaps:
        c = c[r.random(len(c)) > gaps * smooth(-0.4, 0.9, waves(r, c[:, 0], c[:, 1], 0.6))]
    x, y = c[:, 0], c[:, 1]
    # species keep company: each has a slow field of its own, the strongest wins
    names = list(mix)
    score = np.stack([np.log(mix[k]) + 0.75 * waves(r, x, y, 1.1) - 0.8 * np.log(-np.log(r.random(len(x)))) for k in names], 1)
    kind = score.argmax(1)
    # Tufts, some a third higher than others, and hollows between them: what the eye reads as grass at twenty metres is their lit tops before their dark feet, not the blades.
    tuft = waves(r, x, y, 0.52)
    hollow = tuft + 0.35 * r.normal(0, 1, len(x)) < -1.05
    c, x, y, tuft = c[~hollow], x[~hollow], y[~hollow], tuft[~hollow]
    kind = kind[~hollow]
    # From the ankle to the hip in one stand: photographs of the valley's meadows have it, a mown lawn of one height does not (0.98).
    vigour = np.minimum(height * np.clip(np.exp(uneven * (0.20 * tuft + 0.10 * waves(r, x, y, 1.1)) + r.normal(0, 0.10 + 0.05 * uneven, len(x))), 0.30, 1.36 + 0.20 * (uneven - 1.0)), 1.10 * cap[1] / 0.62)
    shift = tone - 0.03 + 0.075 * waves(r, x, y, 0.45) + r.normal(0, 0.060, len(x))
    a = 0.0
    lean = np.stack([np.cos(a) * wind * np.exp(r.normal(0, 0.5, len(x))) + 0.055 * waves(r, x, y, 1.3), np.sin(a) * wind + 0.055 * waves(r, x, y, 1.3)], 1)
    if lodged:
        # Rain and gusts lay a stand down in one direction, swirled, some tufts still up: the stems lie at a hand's height, on each other.
        turn = 0.55 * waves(r, x, y, 1.6) + r.normal(0, 0.16, len(x))
        flat = lodged * np.clip(1.9 + 0.7 * waves(r, x, y, 0.9) + r.normal(0, 0.35, len(x)), 0.15, 3.4)
        lean += np.stack([np.cos(turn), np.sin(turn)], 1) * flat[:, None]
        c = c - np.array([0.22 * lodged, 0.0])                                           # they fall to the lee: the patch's middle stays in its place
    for i, k in enumerate(names):
        on = kind == i
        sward(m, c[on], k, vigour[on], shift[on], lean[on], ripe=ripe, culms=culms, limp=limp, cap=cap, astray=0.45, bow=1.15, broken=0.06 + 0.10 * lodged)
    # Under the green lies what died in other years, grey to rotten brown; only a few pale leaves of the last one still stand.
    dead_leaves(m, c, int(1400 * straw), tone=0.74, long=(0.08, 0.10 + 0.16 * height), spread_=0.075)
    dead_leaves(m, c, int(620 * straw), tone=0.40, low=0.10, long=(0.16 * height, 0.36 * height), width=(0.0012, 0.0030), segments=4, spread_=0.03)
    dead_stems(m, c, int(120 * straw), height=(0.20 * height, 0.56 * height), tone=0.48)
    thatch(m, w, mat, a, tone=0.86 if not gaps else 0.66, bare=bare, height=0.012)
    if forbs:
        small_forbs(m, spread(r, w, forbs, 0.12))
    strewn(m, w, pebbles, sticks, leaves)
    return m.finish(period=2.0)


def strewn(m, window, pebbles=0, sticks=0, leaves=0, dung=0, size=(0.006, 0.045)):
    """What lies on the soil between the tufts: pebbles, bits of dead stalks, small dry leaves, a cow's dropping. Without it tussocks stand on a smooth brown sheet (0.97)."""
    import cover_forbs as forbs                                                           # it is built on this module
    if pebbles:
        forbs.stones(m, pebbles, window, size=size)
    if sticks:
        forbs.stalk_bits(m, sticks, window)
    if leaves:
        forbs.fallen(m, leaves, window, kinds=("willow", "forb"))
    if dung:
        forbs.droppings(m, dung, window)


# ---------------------------------------------------------------------------------------------------------------- dry ground: bunchgrass
def tussocks(m, c, radius, tone, dryness, lean, long=(0.15, 0.28), width=(0.0016, 0.0028), leaves=1.0, limp=1.0, old=0.25, row="bunch", splay=0.50):
    """Bunchgrass: every plant a tight tuft of leaves that lean out from its middle like a brush; the outer ones are last year's. radius, tone, dryness: one a plant."""
    r, n = m.rng, len(c)
    count = np.maximum((leaves * 190 * (radius / 0.05) ** 1.35).astype(int), 10)
    i = np.repeat(np.arange(n), count)
    k = len(i)
    a, q = r.uniform(0, 2 * np.pi, k), np.sqrt(r.random(k))
    hollow = (radius[i] > 0.07) & (q < 0.35) & (r.random(k) < 0.6)                      # old plants die in the middle
    q = np.where(hollow, q + 0.45, q)
    root = np.stack([c[i, 0] + np.cos(a) * q * radius[i], c[i, 1] + np.sin(a) * q * radius[i], np.zeros(k)], 1)
    out = 0.04 + splay * q ** 1.4 * r.uniform(0.35, 1.35, k)                              # tight brushes: nearly upright inside, leaning at the rim
    size = np.clip(radius[i] / 0.05, 0.45, 1.35) ** 0.55 * np.exp(r.normal(0, 0.16, k))
    dead = r.random(k) < np.clip(old * (0.35 + 1.1 * q), 0, 0.9)
    u = np.clip(tone[i] + r.normal(0, 0.07, k) + dryness[i] * r.random(k) ** 1.6, 0, 1)
    length = r.uniform(*long, k) * size * np.where(dead, 0.95, 1.0)
    first = np.where(dead, out * 1.5 + r.uniform(0, 0.35, k), out)
    amount = r.uniform(0.05, 0.72, k) * (0.45 + 0.9 * q) * limp * np.where(dead, 1.7, 1.0)
    az = a + r.normal(0, 0.45, k)
    push = lean[i] * 0.8
    for gone in (False, True):
        for long_ in (False, True):
            w = (dead == gone) & ((length > 0.17) == long_)
            blades(m, root[w], az[w], first[w], amount[w], length[w], r.uniform(*width, w.sum()), "straw" if gone else row, np.clip(r.normal(0.52, 0.20, w.sum()), 0, 1) if gone else u[w],
                   segments=4 if long_ else 3, broken=(0.16 if gone else 0.04) if long_ else 0.0, brown=0.0 if gone else 0.35, reach=(0.08, 0.5), lean=push[w], thin=0.6 if gone else 0.9, twist=0.9, swirl=0.45,
                   floor=0.003, kind="straw" if gone else "blade")


def stalks(m, c, radius, per, height, ripe, head, lean, old=0.35, thick=0.0009):
    """The bunches' flowering stems: this year's with their heads, and last year's bleached ones."""
    r = m.rng
    count = r.poisson(np.clip(per * (radius / 0.06) ** 1.2, 0, 40))
    i = np.repeat(np.arange(len(c)), count)
    k = len(i)
    if k == 0:
        return
    a, q = r.uniform(0, 2 * np.pi, k), np.sqrt(r.random(k))
    root = np.stack([c[i, 0] + np.cos(a) * q * radius[i] * 0.8, c[i, 1] + np.sin(a) * q * radius[i] * 0.8, np.zeros(k)], 1)
    gone = r.random(k) < old
    tall = r.uniform(*height, k) * np.clip(radius[i] / 0.06, 0.6, 1.3) ** 0.3
    for dead in (False, True):
        w = np.flatnonzero(gone == dead)
        if len(w) == 0:
            continue
        stems = Stems(m, root[w], a[w] + r.normal(0, 0.4, len(w)), 0.05 + 0.32 * q[w] * r.uniform(0.3, 1.3, len(w)) + (0.15 if dead else 0.0), r.uniform(0.0, 0.45, len(w)), tall[w], power=1.9,
                      lean=lean[i[w]] * 0.7, broken=0.22 if dead else 0.02, swirl=0.2)
        if dead:
            stems.draw(np.full(len(w), thick), "straw", np.clip(r.normal(0.30, 0.14, len(w)), 0, 0.8), segments=4)
            bare = np.flatnonzero((r.random(len(w)) < 0.6) & ~np.isfinite(stems.kink_at))
            heads(m, "fescue", stems, bare, np.clip(r.normal(0.92, 0.08, len(bare)), 0, 1), np.full(len(bare), 0.85), a[w][bare])
        else:
            age = np.clip(r.normal(ripe, 0.16, len(w)), 0, 1)
            heads(m, head, stems, np.arange(len(w)), age, np.full(len(w), 0.95), a[w])
            stems.draw(np.full(len(w), thick), "culm", np.clip(0.25 + 0.5 * age, 0, 1), u_top=np.clip(0.35 + 0.65 * age, 0, 1), segments=4)


def thatch(m, window, count, wind, tone=0.45, long=(0.07, 0.28), width=(0.0014, 0.0032), patch=0.7, bare=0.25, height=0.014, around=None, thin=0.45):
    """Dead grass the snow has pressed flat: long pale leaves that lie the same way in one place, thick here, gone there."""
    r = m.rng
    x, y = r.uniform(-window.outer, window.outer, (2, count * 6))
    there = window(x, y) * smooth(bare * 2 - 1.2, bare * 2 + 0.5, waves(r, x, y, patch) + 0.35 * waves(r, x, y, patch / 3) + 0.9)
    keep = np.flatnonzero(r.random(len(x)) < there)[:count]
    x, y = x[keep], y[keep]
    k = len(x)
    if around is not None:                                                               # half of it lies where a bunch dropped it
        near = r.random(k) < 0.45
        i = r.integers(0, len(around), k)
        b, d = r.uniform(0, 2 * np.pi, k), np.abs(r.normal(0.05, 0.07, k))
        x, y = np.where(near, around[i, 0] + np.cos(b) * d, x), np.where(near, around[i, 1] + np.sin(b) * d, y)
    az = wind + 0.9 * waves(r, x, y, 1.1) + r.normal(0, 0.55, k)
    layer = height * r.random(k) ** 1.5
    root = np.stack([x, y, 0.001 + layer], 1)
    flat = r.random(k) < 0.8
    first = np.where(flat, r.uniform(1.42, 1.62, k), r.uniform(1.0, 1.42, k))
    blades(m, root, az, first, np.where(flat, r.normal(0.0, 0.10, k), r.uniform(0.1, 0.7, k)), r.uniform(*long, k), r.uniform(*width, k), "straw", np.clip(r.normal(tone, 0.20, k), 0, 1), power=1.2, segments=3, broken=0.0,
           brown=0.10, twist=0.9, swirl=0.6, floor=0.0015 + layer * 0.9, thin=thin, kind="straw")


def wisps(m, c, radius, lean, height=(0.30, 0.50), many=(9, 20)):
    """Some bunches still hold up last year's whole crop of stems: a pale plume that has given way to one side."""
    r = m.rng
    count = r.integers(many[0], many[1] + 1, len(c))
    i = np.repeat(np.arange(len(c)), count)
    k = len(i)
    side = r.uniform(0, 2 * np.pi, len(c))
    a, q = r.uniform(0, 2 * np.pi, k), np.sqrt(r.random(k))
    root = np.stack([c[i, 0] + np.cos(a) * q * radius[i] * 0.7, c[i, 1] + np.sin(a) * q * radius[i] * 0.7, np.zeros(k)], 1)
    az = side[i] + r.normal(0, 0.55, k)
    stems = Stems(m, root, az, r.uniform(0.05, 0.45, k), r.uniform(0.25, 1.1, k), r.uniform(*height, k), power=2.0, lean=lean[i] * 0.7, broken=0.12, swirl=0.25)
    tone = np.clip(r.normal(0.28, 0.10, k), 0, 0.7)
    whole = np.flatnonzero(~np.isfinite(stems.kink_at))
    heads(m, "fescue", stems, whole, np.clip(r.normal(0.95, 0.06, len(whole)), 0, 1), np.full(len(whole), 0.95), az[whole])
    stems.draw(np.full(k, 0.0008), "straw", tone, segments=4)
    j = np.repeat(np.arange(k), 2)                                                       # their dry leaves still hang on them
    p, d = stems.at(j, r.uniform(0.12, 0.55, len(j)))
    blades(m, p, r.uniform(0, 6.28, len(j)), r.uniform(0.4, 1.0, len(j)), r.uniform(0.4, 1.8, len(j)), r.uniform(0.08, 0.18, len(j)), r.uniform(0.0014, 0.0024, len(j)), "straw", np.clip(r.normal(0.32, 0.12, len(j)), 0, 0.8), segments=3, broken=0.0, brown=0.0, twist=1.2, thin=0.6, kind="straw")


def dry_patch(palette, seed, plants=48, big=(0.024, 0.072), tone=0.16, dryness=0.30, old=0.24, long=(0.15, 0.28), mat=4200, per_stalk=3.0, height=(0.26, 0.46), ripe=0.55, head=("fescue", "wheat", "june"), forbs=10, seedlings=36, bare=0.18, leaves=1.0, plumes=4, cheats=0, pebbles=0, sticks=0, bits=0, dung=0, wind=0.15):
    """A nominal 2 x 2 m of bunchgrass on bare ground, with the pressed straw of former years between the bunches, pebbles, bits of stalks and a dropping on the soil. cheats: tufts of red-brown cheatgrass between.
    It leans to the mesh's +x, as tall_patch does."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(2.0)
    c = spread(r, w, plants, 0.17)
    x, y = c[:, 0], c[:, 1]
    radius = np.exp(r.uniform(np.log(big[0]), np.log(big[1]), len(c)) + 0.12 * waves(r, x, y, 1.2))
    colour = np.clip(tone + r.normal(0, 0.12, len(c)) + 0.06 * waves(r, x, y, 1.0), 0, 0.8)
    dry = np.clip(dryness * r.uniform(0.2, 1.8, len(c)), 0, 1.2)
    a = 0.0
    lean = np.stack([np.cos(a) * wind * np.exp(r.normal(0, 0.45, len(c))) + 0.06 * waves(r, x, y, 1.2), np.sin(a) * wind + 0.06 * waves(r, x, y, 1.2)], 1)
    tussocks(m, c, radius, colour, dry, lean, long=long, old=old, leaves=leaves)
    if cheats:
        t = spread(r, w, cheats, 0.05)
        sward(m, t, "cheat", np.clip(np.exp(r.normal(-0.1, 0.25, len(t))), 0.5, 1.3), r.normal(0.05, 0.15, len(t)), np.stack([wind + r.normal(0, 0.08, len(t)), r.normal(0, 0.08, len(t))], 1), ripe=0.55, astray=0.5)
    kinds = r.integers(0, len(head), len(c))
    for q, h in enumerate(head):
        on = kinds == q
        if on.any():
            stalks(m, c[on], radius[on], per_stalk, height, ripe, h, lean[on])
    if plumes:
        on = r.choice(len(c), min(plumes, len(c)), replace=False, p=(w(x, y) + 0.05) / (w(x, y) + 0.05).sum())
        wisps(m, c[on], np.maximum(radius[on], 0.03), lean[on])
    if seedlings:                                                                        # tiny tufts, already dried: Sandberg bluegrass
        t = spread(r, w, seedlings, 0.07)
        tussocks(m, t, r.uniform(0.009, 0.020, len(t)), np.clip(r.normal(0.40, 0.2, len(t)), 0, 1), np.full(len(t), 0.5), np.zeros((len(t), 2)), long=(0.05, 0.12), width=(0.0014, 0.0020), old=0.35, leaves=0.85)
        stalks(m, t, np.full(len(t), 0.02), 5.0, (0.12, 0.26), 0.7, "bluegrass", np.zeros((len(t), 2)), old=0.2, thick=0.0006)
    thatch(m, w, mat, a, tone=0.68, long=(0.09, 0.34), width=(0.0012, 0.0034), bare=bare, height=0.022, around=c)
    if forbs:
        small_forbs(m, spread(r, w, forbs, 0.15), 0.75)
    strewn(m, w, pebbles, sticks, bits, dung)
    return m.finish(period=2.0)


# ---------------------------------------------------------------------------------------------------------------- hay meadow after the cut
def mown_patch(palette, seed, shoots=4300, tone=0.30, high=(0.05, 0.14), stubs=2200, cut=2300, dry=0.34):
    """A nominal 2 x 2 m of a mown hay field: an even turf growing again between pale stubs, with clippings on it."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(2.0)
    a = r.uniform(0, 2 * np.pi)
    c = spread(r, w, shoots, 0.0)
    x, y = c[:, 0], c[:, 1]
    n = len(c)
    size = np.clip(np.exp(0.20 * waves(r, x, y, 0.7) + 0.12 * waves(r, x, y, 0.25) + r.normal(0, 0.16, n)), 0.5, 1.5)
    shade = tone + 0.06 * waves(r, x, y, 0.8) + r.normal(0, 0.07, n)
    lean = np.stack([np.cos(a) * 0.05 + 0.06 * waves(r, x, y, 0.9), np.sin(a) * 0.05 + 0.06 * waves(r, x, y, 0.9)], 1)
    per = 3
    i = np.repeat(np.arange(n), per)
    k = len(i)
    dead = r.random(k) < dry
    root = np.stack([x[i] + r.normal(0, 0.008, k), y[i] + r.normal(0, 0.008, k), np.zeros(k)], 1)
    row = r.random(n)[i]
    for name, on in (("bluegrass", row < 0.45), ("wheat", (row >= 0.45) & (row < 0.75)), ("brome", row >= 0.75)):
        wide = {"bluegrass": (0.0022, 0.0036), "wheat": (0.0026, 0.0040), "brome": (0.0034, 0.0054)}[name]
        blades(m, root[on], r.uniform(0, 6.28, on.sum()), r.uniform(0.05, 0.75, on.sum()), r.uniform(0.0, 0.9, on.sum()), r.uniform(*high, on.sum()) * size[i[on]], r.uniform(*wide, on.sum()), name,
               np.clip(np.where(dead[on], r.uniform(0.80, 1.0, on.sum()), shade[i[on]]), 0, 1), segments=3, broken=0.0, brown=0.45, reach=(0.02, 0.30), lean=lean[i[on]], twist=0.6)
    j = r.integers(0, n, stubs)                                                          # stems the bar has cut off: blunt, pale at the end
    foot = np.stack([x[j] + r.normal(0, 0.01, stubs), y[j] + r.normal(0, 0.01, stubs), np.zeros(stubs)], 1)
    way = unit(np.stack([r.normal(0, 0.22, stubs), r.normal(0, 0.22, stubs), np.ones(stubs)], 1))
    tall = r.uniform(0.045, 0.085, stubs)
    path = foot[:, None] + way[:, None] * (np.array([0.0, 1.0])[None, :, None] * tall[:, None, None])
    m.tube(path, r.uniform(0.0008, 0.0014, stubs)[:, None] * np.ones((1, 2)), "culm", np.stack([r.uniform(0.45, 0.9, stubs), r.uniform(0.85, 1.0, stubs)], 1), r.random(stubs), thin=0.15, sides=3)
    thatch(m, w, cut, a, tone=0.35, long=(0.04, 0.20), width=(0.0016, 0.0040), patch=0.6, bare=0.15, height=0.045)
    small_forbs(m, spread(r, w, 14, 0.12), 0.55)
    return m.finish(period=2.0)


# ---------------------------------------------------------------------------------------------------------------- the same meadows for 60 to 300 m
def barley_patch(palette, seed, culms=860, height=0.74, ripe=0.38, wind=0.22, nod=1.0, lodged=0.0, thin=0.0, ruts=(), weeds=0, rows=12):
    """A nominal 2 x 2 m of a barley field in the milk, drilled along the mesh's y in `rows` rows: long-awned ears that hang over to the lee, side by side but never at one height or one angle, with gaps where the drill
    skipped. The wind comes from the mesh's -x side by default (lee = +x; scatter.py turns a patch by half turns only, so that the rows meet: `wind` may be negative). ripe: 0 green, 1 straw; lodged: how flat rain has laid
    it; thin: the share that never came up; ruts: metres across the rows where the sprayer's wheels run. Up to 0.97 the field was ankle-high green blades in rows, which read as planted rice."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(2.0)
    pitch = 2.0 / rows
    p = w.sample(r, int(culms * 1.5))
    line = np.round(p[:, 0] / pitch - 0.5) + 0.5
    x = line * pitch + r.normal(0, 0.020, len(p)) + 0.010 * np.sin(p[:, 1] * 3.1 + line * 2.0)
    y = p[:, 1]
    # Along a row the seed lay unevenly: tufts of tillers, and gaps of a hand to half a metre.
    row_noise = np.sin(y * 7.3 + line * 41.7) + 0.8 * np.sin(y * 3.1 + line * 17.3) + 0.6 * np.sin(y * 13.7 + line * 7.9)
    keep = r.random(len(p)) < np.clip(0.74 + 0.20 * row_noise, 0.03, 1.0)
    poor = waves(r, x, y, 0.9)
    if thin:
        keep &= poor + 0.5 * r.normal(0, 1, len(p)) > 1.6 * (thin - 0.5) - 0.2
    for a in ruts:
        keep &= np.abs(x - a) > 0.17 + 0.05 * r.normal(0, 1, len(p))
    x, y, poor = x[keep][:culms], y[keep][:culms], poor[keep][:culms]
    n = len(x)
    c = np.stack([x, y], 1)
    tall = height * np.clip(1.0 + 0.10 * waves(r, x, y, 1.3) + 0.05 * poor + r.normal(0, 0.075, n), 0.45, 1.25)
    turn = r.normal(0, 0.55, n) + (0.0 if wind >= 0 else np.pi)
    lean = np.stack([wind * np.exp(r.normal(0, 0.45, n)) + 0.05 * waves(r, x, y, 1.1), 0.06 * waves(r, x, y, 1.0) + 0.05 * r.normal(0, 1, n)], 1)
    if lodged:
        way = 0.5 * waves(r, x, y, 1.7) + r.normal(0, 0.15, n)
        flat = lodged * np.clip(1.9 + 0.8 * waves(r, x, y, 0.8) + r.normal(0, 0.3, n), 0.1, 3.4)
        lean += np.stack([np.cos(way), np.sin(way)], 1) * (flat * (1 if wind >= 0 else -1))[:, None]
        c = c - np.array([0.24 * lodged * (1 if wind >= 0 else -1), 0.0])
    tone = np.clip(ripe + 0.16 * waves(r, x, y, 0.7) + r.normal(0, 0.11, n), 0, 1)
    root = np.stack([c[:, 0], c[:, 1], np.full(n, 0.002)], 1)
    st = Stems(m, root, turn, np.abs(r.normal(0.05, 0.05, n)), nod * np.clip(r.normal(0.85, 0.42, n), 0.05, 2.1), tall, power=5.0, lean=lean, broken=0.03 + 0.05 * lodged)
    st.draw(np.full(n, 0.0014), "barley_leaf", np.clip(tone + 0.15, 0, 1), segments=5, to=np.full(n, 0.93), u_top=np.clip(tone + 0.28, 0, 1))
    # The ear: a flat body of two rows, and its brush of awns, as long again and more.
    i = np.arange(n)
    base, axis = st.at(i, np.full(n, 0.90))
    tip, out = st.at(i, np.full(n, 0.995))
    e, f = frame(out)
    a = r.uniform(0, np.pi, n)
    flat = e * np.cos(a)[:, None] + f * np.sin(a)[:, None]
    long = r.uniform(0.060, 0.092, n)
    axis = unit(axis + out)
    ear = np.clip(tone + r.normal(0.02, 0.08, n), 0, 1)
    m.spindle(base, axis, flat, long, 0.0125, 0.0078, "barley_head", ear, st.phase, thin=0.25, sides=5, at=(0.10, 0.45, 0.85), full=(0.75, 1.0, 0.62), kind="head", u_tip=np.clip(ear + 0.12, 0, 1))
    per = 11
    j = np.repeat(i, per)
    q = np.tile((np.arange(per) + 0.5) / per, n) + r.normal(0, 0.03, len(j))
    hand = np.where(np.arange(len(j)) % 2, 1.0, -1.0)
    wide = np.cross(axis, flat)
    seat = base[j] + axis[j] * (q * long[j])[:, None] + wide[j] * (hand * 0.0045)[:, None]
    fan = unit(axis[j] + wide[j] * (hand * r.uniform(0.04, 0.26, len(j)))[:, None] + flat[j] * r.normal(0, 0.10, len(j))[:, None])
    reach = r.uniform(0.085, 0.135, len(j)) * (1.0 - 0.25 * q)
    end = seat + fan * reach[:, None] - UP * (0.10 * reach)[:, None]
    m.ribbon(np.stack([seat, end], 1), np.full((len(j), 1), 0.0013), unit(np.cross(fan, r.normal(size=fan.shape))), "barley_head", np.clip(ear[j] + 0.16, 0, 1), st.phase[j], thin=0.6, fold=0.6, kind="awn")
    # Leaves: the flag under the ear, two or three lower ones, and those of the foot, dead or dying, which close the view of the soil.
    k = np.repeat(i, 5)
    which = np.tile(np.arange(5), n)
    ok = r.random(len(k)) < np.array([0.75, 0.95, 0.9, 0.8, 0.6])[which]
    k, which = k[ok], which[ok]
    at, up = st.at(k, np.array([0.72, 0.48, 0.24, 0.34, 0.12])[which] + r.normal(0, 0.05, len(k)))
    dying = np.clip(tone[k] + np.array([-0.08, 0.10, 0.45, 0.20, 0.55])[which] + r.normal(0, 0.12, len(k)), 0, 1)
    blades(m, at, np.where(r.random(len(k)) < 0.65, turn[k] + r.normal(0, 0.7, len(k)), r.uniform(0, 6.28, len(k))), r.uniform(0.25, 0.75, len(k)), r.uniform(0.5, 1.9, len(k)), r.uniform(0.10, 0.21, len(k)), r.uniform(0.0065, 0.0105, len(k)), "barley_leaf", dying, segments=4, broken=0.15, brown=0.45, lean=lean[k] * 0.4, thin=0.95)
    dead_leaves(m, c, 420, tone=0.55, low=0.8, long=(0.07, 0.20), spread_=0.05)
    if ruts or thin:
        strewn(m, w, 10, 12, 0, size=(0.008, 0.05))
        thatch(m, w, 260, 1.57, tone=0.50, long=(0.05, 0.18), height=0.010)
    if weeds:
        small_forbs(m, spread(r, w, weeds, 0.15), vigour=1.5)
    return m.finish(period=2.0)


def far_patch(palette, seed, rows, shoots, wide, long, tone, straw, heads_, head_rows, ripe, top, height=1.0, lean=0.10, plants=None, first=(0.03, 0.42), amount=(0.10, 0.90), mat=500, head_size=(0.07, 0.13, 0.011, 0.020), stalk=(0.0034, 0.0030, 0.35)):
    """A nominal 4 x 4 m with few, broad blades: the leaf area at every height, the colours and the outline of the near patch, for a view where a pixel is wider than any of them.
    rows, head_rows: palette row -> share."""
    m = Mesh(palette, seed)
    r, w = m.rng, Window(4.0)
    if plants is None:
        c = spread(r, w, shoots, 0.0)
        size = np.clip(height * np.exp(0.13 * waves(r, c[:, 0], c[:, 1], 1.0) + 0.08 * waves(r, c[:, 0], c[:, 1], 2.4) + r.normal(0, 0.12, len(c))), 0.6, 1.3)
        push = np.stack([lean + 0.07 * waves(r, c[:, 0], c[:, 1], 1.4), 0.07 * waves(r, c[:, 0], c[:, 1], 1.4)], 1)
        colour = tone + 0.05 * waves(r, c[:, 0], c[:, 1], 0.9) + r.normal(0, 0.08, len(c))
        az = r.uniform(0, 2 * np.pi, len(c))
        out = np.zeros(len(c))
    else:
        # Tufts of one fullness whose blades all point away from their middle are a field of equal stars. Every tuft has its own fullness, steepness, height and lean; blades cross; one in
        # four has grown into a neighbour.
        t = spread(r, w, plants, 0.2)
        k = r.permutation(len(t))[:len(t) // 4]
        beside = r.uniform(0, 2 * np.pi, len(k))
        t[k] = t[(k + r.integers(1, len(t), len(k))) % len(t)] + np.stack([np.cos(beside), np.sin(beside)], 1) * r.uniform(0.07, 0.17, len(k))[:, None]
        rad = r.uniform(0.03, 0.09, len(t)) * np.exp(r.normal(0, 0.15, len(t)))
        full = rad ** 0.8 * np.exp(r.normal(0, 0.35, len(t)))
        i = r.choice(len(t), shoots, p=full / full.sum())
        a, q = r.uniform(0, 2 * np.pi, shoots), np.sqrt(r.random(shoots))
        c = t[i] + np.stack([np.cos(a), np.sin(a)], 1) * (q * rad[i])[:, None]
        size = np.clip(height * (rad[i] / 0.06) ** 0.4 * np.exp(r.normal(0, 0.20, len(t))[i] + r.normal(0, 0.20, shoots)), 0.4, 1.6)
        push = (lean * 0.5 + r.normal(0, 0.26, (len(t), 2)))[i]
        colour = (tone + r.normal(0, 0.09, len(t)))[i] + r.normal(0, 0.08, shoots)
        az, out = a + r.normal(0, 0.85, shoots), r.uniform(0.05, 0.75, len(t))[i] * q
    k = len(c)
    names = list(rows)
    kind = r.choice(len(names), k, p=np.array(list(rows.values())) / sum(rows.values()))
    root = np.concatenate([c, np.zeros((k, 1))], 1)
    angle, bent, length = r.uniform(*first, k) + out, r.uniform(*amount, k), r.uniform(*long, k) * size
    dead = r.random(k) < straw
    for q, name in enumerate(names + ["straw"]):
        on = (kind == q) & ~dead if q < len(names) else dead
        fa, fb, fl = (0.0, 1.0, 1.0) if q < len(names) else (0.50, 1.2, 0.80)
        blades(m, root[on], az[on], angle[on] + fa, bent[on] * fb, length[on] * fl, r.uniform(*wide, on.sum()), name, np.clip(colour[on] if q < len(names) else r.normal(0.40, 0.2, on.sum()), 0, 1), segments=2, broken=0.0, brown=0.18,
               reach=(0.1, 0.4), lean=push[on], thin=1.0 if q < len(names) else 0.6, twist=0.5, swirl=0.5, kind="blade" if q < len(names) else "straw")
    if mat:
        mat *= 2
        x, y = c[r.integers(0, k, mat)].T
        blades(m, np.stack([x, y, np.full(mat, 0.004)], 1), r.uniform(0, 2 * np.pi, mat), r.uniform(1.35, 1.6, mat), r.normal(0, 0.1, mat), r.uniform(0.15, 0.40, mat), r.uniform(0.005, 0.014, mat), "straw", np.clip(r.normal(0.74, 0.2, mat), 0, 1),
               segments=2, broken=0.0, brown=0.0, twist=0.3, floor=r.uniform(0.003, 0.02, mat), thin=0.5, kind="straw")
    # heads: four slim flakes about the top of a thin stem each, at the height they have in the near patch; the stem as tan as the head, or among green blades the head hangs in the air
    j = r.choice(k, heads_, replace=False)
    tall = np.minimum(r.uniform(*top, heads_) * size[j] ** 0.7, r.uniform(0.62, 0.74, heads_))
    way = unit(np.stack([push[j, 0] * 0.7 + r.normal(0, 0.10, heads_), push[j, 1] * 0.7 + r.normal(0, 0.10, heads_), np.ones(heads_)], 1))
    phase = r.random(heads_)
    age = np.clip(r.normal(0.75 * ripe, 0.18, heads_) + 0.4 * (colour[j] - tone), 0, 1)
    names = list(head_rows)
    kind = r.choice(len(names), heads_, p=np.array(list(head_rows.values())) / sum(head_rows.values()))
    side = unit(np.cross(way, r.normal(size=way.shape)))
    m.ribbon(np.stack([root[j] + way * (tall * 0.25)[:, None], root[j] + way * tall[:, None]], 1), np.array([stalk[:2]]), side, "culm", np.clip(stalk[2] + 0.6 * age, 0, 1), phase, thin=0.2, fold=0.7, tip=False, kind="stem")
    for q in range(4):
        d = unit(way + np.stack([push[j, 0] * 3 + r.normal(0, 0.40, heads_), push[j, 1] * 3 + r.normal(0, 0.40, heads_), r.uniform(-0.5, 0.2, heads_)], 1))
        long_ = 0.62 * r.uniform(*head_size[:2], heads_)
        b = root[j] + way * (tall - long_ * (0.75 + 0.5 * q))[:, None] + r.normal(0, 0.004, (heads_, 3))
        for z, name in enumerate(names):
            on = kind == z
            flakes(m, b[on], d[on], long_[on], 0.62 * r.uniform(*head_size[2:], on.sum()), name, age[on], phase[on], thin=0.4)
    return m.finish(period=4.0)
