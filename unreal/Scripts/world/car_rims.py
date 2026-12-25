"""A rim made anew where the model's is another car's: the 205 GTI 1.9 stood on eight curved blades. car_outside.py puts it in the old one's place.

It is the cast wheel of its time: a stepped flange, a sloping lip, and in it a domed disc with eight round-ended windows along its border, four sunk bolts and a plain cap.
Measures in metres in a right wheel's own frame: x out of the car, the axle along x. The face is laid out sector by sector: each window's outline and the border of its sector
are joined by rays from the window's middle, so that the mesh runs round the windows and their edges can be rounded."""
import math

from car_plates import Mesh, np, unit

SILVER = {"name": "Rim_silver", "pbrMetallicRoughness": {"baseColorFactor": [0.52, 0.525, 0.53, 1.0], "metallicFactor": 1.0, "roughnessFactor": 0.33}}
BOLTS = {"name": "Rim_bolts", "pbrMetallicRoughness": {"baseColorFactor": [0.12, 0.115, 0.11, 1.0], "metallicFactor": 1.0, "roughnessFactor": 0.45}}


def curve(points):
    from scipy.interpolate import PchipInterpolator
    r, x = np.array(points, float).T
    return PchipInterpolator(r, x, extrapolate=True)


def rays(inside, turn, reach, steps=6000):
    """How far each direction runs from a middle until it leaves the region."""
    d = np.linspace(0, reach, steps)
    a, b = np.cos(turn)[:, None] * d, np.sin(turn)[:, None] * d
    out = ~inside(a, b)
    out[:, -1] = True
    return d[np.argmax(out, 1)]


def sector(mesh, at, half, inner, outer, hole, height, edge, wall, count, turn0):
    """One window with the face round it: at: its middle's radius; half: the sector's half angle; inner, outer: the face's radii; hole(a, b): inside the window (a across, b
    outwards from its middle); edge: the rounding's radius; wall: how deep the window's sides go. The sector lies round the angle turn0."""
    # Directions the same to both sides, with the sector's corners among them: neighbours then share their border's points.
    corner = [math.atan2(r * math.cos(half) - at, r * math.sin(half)) for r in (inner, outer)]
    turn = np.unique(np.round(np.r_[np.linspace(-math.pi / 2, math.pi / 2, count // 2 + 1), corner], 9))
    turn = np.r_[turn, (math.pi - turn[1:-1])[::-1]]
    slope = math.tan(half)

    def face(a, b):
        r = np.hypot(a, b + at)
        return (np.abs(a) <= (b + at) * slope + 1e-9) & (r >= inner) & (r <= outer)
    border = rays(face, turn, outer * 1.2)
    window = rays(hole, turn, outer)
    from scipy.ndimage import gaussian_filter1d
    # Round the window's own corners a little (over the angle, which is even enough there).
    window = np.minimum(gaussian_filter1d(window, 0.8, mode="wrap"), border - 0.0015)
    way = np.stack([np.cos(turn), np.sin(turn)], 1)
    gap = border - window
    near = np.array([0.0, 0.10, 0.25, 0.45, 0.70, 1.0]) * edge
    share = np.linspace(0, 1, 7)[1:]
    rings = [window + np.minimum(d, gap * 0.5 * d / edge) for d in near] + [window + np.minimum(edge, gap * 0.5) + (gap - np.minimum(edge, gap * 0.5)) * s for s in share]
    flat = lambda d: np.c_[way * d[:, None]] + (0.0, at)
    drop = lambda d: edge - np.sqrt(np.maximum(edge ** 2 - (edge - np.minimum(d, edge)) ** 2, 0))
    p, n = [], []
    for d in rings:
        q, r = flat(d), np.hypot(*flat(d).T)
        p.append(np.c_[height(r) - drop(d - window), q])
        # The face's slope outwards and the rounding's slope away from the window: exact, so that sectors meet without a seam in the light.
        e = np.maximum(edge - (d - window), 0)
        rise = (height(r + 1e-4) - height(r - 1e-4))[:, None] / 2e-4 * q / r[:, None] + (e / np.sqrt(np.maximum(edge ** 2 - e ** 2, 1e-12)))[:, None] * way
        n.append(unit(np.c_[np.ones(len(q)), -rise]))
    p, n = np.stack(p), np.stack(n)
    # On the window's edge the face has turned into the wall.
    side = unit(np.roll(flat(window), -1, 0) - np.roll(flat(window), 1, 0))
    into = np.c_[np.zeros(len(side)), -side[:, 1], side[:, 0]]
    into = np.where((into[:, 1:] * way).sum(1, keepdims=True) > 0, -into, into)
    n[0] = into
    turned = lambda q: np.stack([q[..., 0], q[..., 2] * math.cos(turn0) - q[..., 1] * math.sin(turn0), q[..., 2] * math.sin(turn0) + q[..., 1] * math.cos(turn0)], -1)
    add(mesh, turned(p), turned(n))
    down = np.stack([p[0] - (d, 0, 0) for d in (0.0, wall * 0.3, wall)])
    down[-1, :, 1:] = down[0, :, 1:] - way * 0.0015
    add(mesh, turned(down), turned(np.stack([into] * 3)))


def add(mesh, rings, normals, closed=True):
    """A skin whose faces look where its normals do."""
    part = Mesh()
    part.strip(rings, normals, np.zeros(rings.shape[:2] + (2,)), closed=closed)
    p, n, uv, c, t = part.arrays()
    wrong = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * n[t].sum(1)).sum(1) < 0
    t[wrong] = t[wrong][:, ::-1]
    mesh.add(p, n, uv, t, c)


def ring(mesh, profile, around=96):
    """A turned part from (radius, x) points; an edge is hard where a point stands twice; the normals look to the left of the way."""
    a = np.linspace(0, 2 * math.pi, around, endpoint=False)
    p, start = np.array(profile, float), 0
    for i in range(1, len(p) + 1):
        if i < len(p) and not np.allclose(p[i], p[i - 1]):
            continue
        q, start = p[start:i], i
        d = np.gradient(q, axis=0)
        m = unit(np.stack([-d[:, 1], d[:, 0]], 1))
        rings = np.stack([np.c_[np.full(around, x), r * np.cos(a), r * np.sin(a)] for r, x in q])
        add(mesh, rings, np.stack([np.c_[np.full(around, k[1]), k[0] * np.cos(a), k[0] * np.sin(a)] for k in m]))


def cast(edge, face, back):
    """The rim (silver) and its bolts and cap (dark steel): edge the flange's radius, face and back its outer and inner end across the wheel."""
    k = edge / 0.2125
    dome = curve([(0.0, -0.0175), (0.030, -0.0175), (0.045, -0.0205), (0.060, -0.0170), (0.078, -0.0130), (0.100, -0.0110), (0.130, -0.0122), (0.155, -0.0162), (0.175, -0.0232), (0.190, -0.0320), (0.198, -0.0385), (0.206, -0.0460)])
    height = lambda r: face + dome(r / k) * k
    silver, dark = Mesh(), Mesh()

    def window(a, b):
        r = np.hypot(a, b + 0.172 * k) / k
        a, b = np.abs(a) / k, b / k + 0.005
        return np.where(b >= 0, a <= 0.0280 + 0.10 * b, np.hypot(a, b) <= 0.0280) & (r <= 0.1935)
    for i in range(8):
        sector(silver, 0.172 * k, math.pi / 8, 0.078 * k, 0.199 * k, window, height, 0.0065 * k, 0.030, 56, (i + 0.5) * math.pi / 4)
    for i in range(4):
        sector(silver, 0.054 * k, math.pi / 4, 0.0285 * k, 0.0785 * k, lambda a, b: np.hypot(a, b) <= 0.0160 * k, height, 0.0028 * k, 0.0105, 40, i * math.pi / 2)
    # The flange with its step, the lip and the barrel behind the disc.
    f = lambda r, x: (r * k, face + x * k)
    # (Behind the disc the barrel is as wide as the tyre's bead allows: the model's calipers are large.)
    ring(silver, [(0.1990 * k, back), f(0.1990, -0.085), f(0.1950, -0.060), f(0.1950, -0.050), f(0.1962, -0.038), f(0.1985, -0.024), f(0.2010, -0.011), f(0.2022, -0.0050), f(0.2026, -0.0035), f(0.2026, -0.0035), f(0.2050, -0.0030),
                  f(0.2060, -0.0022), f(0.2064, -0.0006), f(0.2080, 0.0004), f(0.2105, 0.0004), f(0.2122, -0.0008), f(0.2126, -0.0030), f(0.2116, -0.0075), f(0.2080, -0.0120)])
    for i in range(4):
        t = i * math.pi / 2
        at = np.array((0.0, 0.054 * k * math.cos(t), 0.054 * k * math.sin(t)))
        floor = float(height(0.054 * k)) - 0.0125
        for part, profile in ((silver, [(0.0165 * k, floor + 0.0012), (0.0100, floor + 0.0012)]), (dark, [(0.0105, floor), (0.0105, floor + 0.0070), (0.0098, floor + 0.0082), (0.0098, floor + 0.0082), (0.0070, floor + 0.0086), (0.0060, floor + 0.0066), (0.0002, floor + 0.0066)])):
            one = Mesh()
            ring(one, profile[::-1], 20)
            p, n, uv, c, q = one.arrays()
            part.add(p + at, n, uv, q, c)
    top = float(height(0.0))
    cap = Mesh()
    ring(cap, [(0.0002, top + 0.0030), (0.0200 * k, top + 0.0028), (0.0245 * k, top + 0.0022), (0.0245 * k, top + 0.0022), (0.0252 * k, top + 0.0012), (0.0268 * k, top + 0.0012), (0.0275 * k, top + 0.0024), (0.0290 * k, top + 0.0024), (0.0305 * k, top + 0.0010), (0.0308 * k, top - 0.0060)], 48)
    silver.add(*[cap.arrays()[i] for i in (0, 1, 2, 4, 3)])
    return silver, dark
