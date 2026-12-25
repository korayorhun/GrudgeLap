"""Shared parts of the train (rural_train.py): lettering painted on steel, weathering, freight trucks, couplers, ladders, brake gear.

A vehicle's frame: x across (its right is +x), y up from the rail's top, z forward; the origin is on the rail's top under its middle.
Couplers meet at z = +-7.75 (the game places the vehicles 15.5 m apart)."""
import numpy as np

from rural_lib import TAU, Mesh, box, curve, extrude, grid_faces, grid_line, lathe, lin, loft, mix, noise, peel, rivets, rotation, rounded, sheet, smooth, tube, unit
from rural_textures import lettering

PAINT, RUST, STEEL, WOOD, STONE, GLASS, GLAZE = ("W_Rural_" + k for k in ("Paint", "Rust", "Steel", "Wood", "Stone", "Glass", "Glaze"))
COUPLER = 7.75
CHALK = np.array([0.62, 0.58, 0.53])
DUST = np.array([0.42, 0.335, 0.245])                    # what the wheels throw up, as a multiplier of the paint scan (albedo 0.8)
UNDER = np.array([0.085, 0.068, 0.055])                  # underframes and trucks: black paint, brake dust, dry grease
SIDE = lambda s: np.array([[0, 0, s], [0, 1, 0], [1, 0, 0]], float)      # an outline drawn in (z, y), its front face towards s * x
FRONT = lambda s: np.array([[1, 0, 0], [0, 1, 0], [0, 0, s]], float)     # an outline drawn in (x, y), its front face towards s * z
PLAN = np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]], float)                # an outline drawn in (x, z), its front face upwards


# ---- paint -----------------------------------------------------------------------------------------------------------------

def stain(field, reach=0.75, steps=9):
    """Where rust has run down from the bare places of a flaking field: 0..1."""
    def value(p):
        out = np.zeros(len(p))
        for h in np.linspace(0.03, 1, steps) ** 1.4 * reach:
            q = p + (0, h, 0)
            q = q + np.stack([0 * h * p[:, 0], 0 * p[:, 0], 0.006 * noise(p, (0.5, 6, 0.5), 5, 1)], 1)
            out = np.maximum(out, np.clip(field(q) / 0.10, 0, 1) * (1 - h / reach * 0.93))
        return out
    return value


def coat(base, seed, fade=0.5, streak=0.30, run=2.4, rust=None):
    """Old paint: colour(points) with bleached patches, streaks that rain has drawn downwards, panels that differ a little. rust: a
    stain(), where rust has run over it."""
    base = np.asarray(base, float)

    def colour(p):
        f = noise(p, (0.55, 0.8, 0.55), seed, 3)
        c = mix(base, base * 0.62 + CHALK * 0.26, np.clip(0.42 + 0.55 * f, 0, 1) * fade)
        s = noise(p, (13, 0.42, 13), seed + 1, 3, 0.6)
        c = c * (1 + streak * s * smooth(0.2, 1.4, run))[:, None]
        fine = noise(p, (24, 17, 24), seed + 2, 2)
        c = c * (1 + 0.07 * fine)[:, None]
        if rust is not None:
            thin = np.clip(0.55 + 0.9 * noise(p, (30, 1.1, 30), seed + 6, 2), 0.05, 1)
            c = mix(c, np.array([0.200, 0.088, 0.045]), 0.72 * rust(p) * thin)
        return np.clip(c, 0.004, 1)
    return colour


def weather(m, seed, dust=0.75, top=0.35, reach=1.75, skip=(), soot=None):
    """Dust thrown up from the line, dirt lying on whatever faces upwards, soot; over everything that is painted, rusty or of wood."""
    scan = {PAINT: np.ones(3), RUST: np.array([0.36, 0.20, 0.13]), WOOD: np.array([0.50, 0.48, 0.44]), STEEL: np.ones(3)}
    for b in m.blocks:
        if b["m"] not in scan or b["tag"] in skip:
            continue
        p, n, c = b["p"], b["n"], b["c"]
        f = noise(p, (1.3, 1.6, 1.3), seed + 11, 3)
        g = noise(p, (9, 5, 9), seed + 12, 3)
        low = 1 - smooth(0.35, reach, p[:, 1] + 0.42 * f)
        flat = smooth(0.55, 0.95, n[:, 1])
        k = np.clip(dust * low * (0.62 + 0.45 * g) + top * flat * (0.75 + 0.6 * g), 0, 0.88)
        target = np.clip(DUST * (1 + 0.16 * f)[:, None] / scan[b["m"]], 0, 1)
        c[:, :3] = mix(c[:, :3], target, k * (0.45 if b["m"] == RUST else 1.0))
        if soot is not None:
            c[:, :3] *= (1 - np.clip(soot(p, n), 0, 0.92))[:, None]
    return m


def flaking(seed, share, edges=None, scale=1.0):
    """field(points) > 0 where the paint has come off. share: roughly how much of it; edges(points): 0..1 where it goes first."""
    def field(p):
        f = 0.60 * noise(p, np.array((1.9, 1.3, 1.9)) * scale, seed + 21, 2) + 0.62 * noise(p, np.array((11, 6.5, 11)) * scale, seed + 22, 3, 0.6)
        level = np.interp(share, [0, 0.01, 0.03, 0.08, 0.16, 0.3, 0.5, 1], [2.0, 0.92, 0.76, 0.58, 0.42, 0.24, 0.0, -1.0])
        return f - level + (0 if edges is None else 0.42 * edges(p))
    return field


def rusty(seed, dark=0.62):
    def colour(p):
        f = noise(p, (8, 5, 8), seed + 31, 3)
        return np.clip(dark * mix(np.array([0.62, 0.50, 0.46]), np.array([1.15, 0.98, 0.86]), np.clip(0.5 + 0.8 * f, 0, 1)), 0, 1)
    return colour


# ---- lettering -------------------------------------------------------------------------------------------------------------

def ribbon(m, material, line, width, put, normal, c, cells=3, step=0.02, tag="letters"):
    """A painted stroke: `line` (n, 2) in the plane of put(points 2D) -> 3D."""
    q = [np.asarray(line[0], float)]
    corner = [True]
    for a, b in zip(line[:-1], line[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = np.linalg.norm(b - a)
        if d < 1e-6:
            continue
        n = max(1, int(np.ceil(d / step)))
        for t in np.arange(1, n + 1) / n:
            q.append(a + (b - a) * t)
    q = np.array(q)
    closed = np.linalg.norm(q[0] - q[-1]) < 1e-6 and len(q) > 4
    d = unit(np.diff(q, axis=0))
    before = np.concatenate([d[-1:] if closed else d[:1], d])
    after = np.concatenate([d, d[:1] if closed else d[-1:]])
    nb, na = np.stack([-before[:, 1], before[:, 0]], 1), np.stack([-after[:, 1], after[:, 0]], 1)
    miter = (nb + na) / np.maximum(1 + (nb * na).sum(1), 0.42)[:, None]
    if not closed:
        q[0] -= d[0] * 0.0
    across = np.linspace(-0.5, 0.5, cells + 1) * width
    grid = q[:, None] + miter[:, None] * across[None, :, None]
    p = put(grid.reshape(-1, 2))
    f = grid_faces(len(q), cells + 1)
    n = np.asarray(normal, float)
    face = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    f = np.where((face @ n < 0)[:, None], f[:, ::-1], f)
    m.add(material, p, f, n, grid.reshape(-1, 2) / 1.6, c(p) if callable(c) else c, tag=tag)


def letters(m, text, at, side, height, c, width=0.62, weight=0.14, gap=0.30, worn=None, centre=False, lift=0.0018, on=None, tag="letters"):
    """Text on a side (side = +-1: the wall facing +-x) at = (x, y, z) of its left foot as one reads it, or on an end wall (side =
    "front" / "back": facing +-z, at = (x, y, z)). worn: field(points) > 0 where the paint is gone. on(z, y): how far the wall stands out
    of its plane there. Returns the text's width."""
    lines, total = lettering(text, height, width, weight, gap)
    part = Mesh()
    if side in (1, -1):
        x, y0, z0 = at
        go = -side                                                    # read from outside, +x's left is +z

        def put(q):
            y, z = y0 + q[:, 1], z0 + go * (q[:, 0] - (total / 2 if centre else 0))
            return np.stack([x + side * (lift + (0 * y if on is None else on(z, y))), y, z], 1)
        normal = (side, 0, 0)
    else:
        s = 1 if side == "front" else -1
        x0, y0, z = at
        put = lambda q: np.stack([x0 + s * (q[:, 0] - (total / 2 if centre else 0)), y0 + q[:, 1], np.full(len(q), z + s * lift)], 1)
        normal = (0, 0, s)
    for line, w in lines:
        fine = height > 0.12
        ribbon(part, PAINT, line, w, put, normal, c, cells=4 if fine else 1, step=max(0.012, height / 22), tag=tag)
    if worn is not None:
        peel(part, tag, None, worn, None)
    m.merge(part)
    return total


# ---- running gear ----------------------------------------------------------------------------------------------------------

def wheel(m, x, z, r, s, rng, seed):
    """One wheel; s: which side is outwards (+-1)."""
    g = r - 0.419
    prof = [(0.080, -0.075), (0.135, -0.072), (0.150, -0.030), (0.24 + g / 2, -0.014), (0.335 + g, -0.030), (0.350 + g, -0.066), (0.436 + g, -0.066), (0.4445 + g, -0.055), (0.440 + g, -0.044), (0.4235 + g, -0.034)]
    face = [(0.4165 + g, 0.064), (0.410 + g, 0.070), (0.360 + g, 0.071), (0.345 + g, 0.040), (0.24 + g / 2, 0.012), (0.155, 0.022), (0.140, 0.070), (0.092, 0.074), (0.086, 0.092), (0.0005, 0.094)]
    at, axis = (x, r, z), (s, 0, 0)
    lathe(m, PAINT, prof, 40, at, axis, c=UNDER * 1.2, hard=(1, 5, 9), tag="wheel")
    lathe(m, STEEL, [(0.4235 + g, -0.034), (0.4195 + g, 0.0), (0.4165 + g, 0.064)], 40, at, axis, c=(0.80, 0.79, 0.77), tag="tread")
    n = len(m.blocks)
    lathe(m, PAINT, face, 40, at, axis, c=UNDER * 1.2, hard=(1, 2, 6, 7, 8), tag="wheel")
    # Rust on the rim, grease slung outwards from the hub.
    for b in m.blocks[n:]:
        d = b["p"] - at
        rad = np.hypot(d[:, 1], d[:, 2])
        a = np.arctan2(d[:, 1], d[:, 2])
        f = noise(np.stack([np.cos(a) * 3, np.sin(a) * 3, rad * 2], 1), 1.4, seed + int(100 * z) % 97, 3)
        c = mix(np.array([0.19, 0.115, 0.075]), np.array([0.15, 0.085, 0.055]), np.clip(0.5 + f, 0, 1))
        c = mix(c, np.array([0.028, 0.025, 0.023]), np.clip(1.15 - rad / (0.22 + 0.10 * f), 0, 0.9))
        b["c"][:, :3] = c


def coil(m, x, y0, y1, z, r=0.068, wire=0.0155, turns=4.6, c=UNDER, sides=6):
    a = np.linspace(0, turns * TAU, int(turns * 13))
    t = a / a[-1]
    y = y0 + wire + (y1 - y0 - 2 * wire) * np.clip((t - 0.09) / 0.82, 0, 1)
    tube(m, PAINT, np.stack([x + r * np.cos(a), y, z + r * np.sin(a)], 1), wire, sides, c, caps=False, tag="spring")


def truck(rng, seed=0, r=0.419, base=0.84):
    """A freight car's two-axle truck of cast steel side frames (AAR, solid bearings)."""
    m = Mesh()
    X = 0.985
    top = [(0.0, 0.83), (0.30, 0.83), (0.46, 0.79), (0.66, 0.665), (0.735, 0.632)]
    out = top + [(1.02, 0.632), (1.03, 0.50), (0.99, 0.32), (0.72, 0.31), (0.60, 0.33), (0.40, 0.205), (0.28, 0.168), (0.0, 0.168)]
    out = out + [(-z, y) for z, y in out[-2:0:-1]]
    centre = rounded([(-0.225, 0.285), (0.225, 0.285), (0.225, 0.60), (0.255, 0.635), (0.255, 0.72), (-0.255, 0.72), (-0.255, 0.635), (-0.225, 0.60)], 0.022, 3)
    tri = [(0.335, 0.300), (0.43, 0.315), (0.60, 0.425), (0.66, 0.455), (0.66, 0.560), (0.44, 0.690), (0.335, 0.715)]
    tri = rounded(tri, 0.045, 4)
    hole2 = tri * (-1, 1)
    outline = rounded(out, 0.03, 3)
    tone = lambda p: UNDER * (1 + 0.35 * noise(p, (5, 7, 5), seed + 1, 3))[:, None]
    for s in (-1, 1):
        extrude(m, PAINT, outline, -0.045, 0.050, holes=(centre, tri, hole2), frame=SIDE(s), at=(s * X, 0, 0), bevel=0.012, c=UNDER, step=0.06, inner=0.07, tag="frame")
        # The casting's flanges: ribs round its edge and its windows.
        for loop, w in ((out[1:5], 0.024), ([(-z, y) for z, y in out[1:5]], 0.024), (out[9:12], 0.022), ([(-z, y) for z, y in out[9:12]], 0.022)):
            path = curve([(s * (X + 0.055), y - (0.012 if y > 0.5 else -0.012), z) for z, y in loop], step=0.05)
            tube(m, PAINT, path, w, 7, UNDER * 1.1, squash=0.75, tag="frame")
        for z in (-base, base):
            # The journal box, its lid ajar on a spring, the bearing's wedge behind it.
            box(m, PAINT, (0.215, 0.265, 0.250), (s * (X + 0.075), r + 0.005, z), 0.022, UNDER, cells=0.09, tag="journal")
            lid = np.stack([(0, 0, s), rotation((0, 0, 1), s * 7) @ (0, 1, 0), rotation((0, 0, 1), s * 7) @ (s, 0, 0)], 1)
            lid[:, 0] = (0, 0, 1)
            extrude(m, PAINT, rounded([(-0.108, -0.115), (0.108, -0.115), (0.108, 0.105), (-0.108, 0.105)], 0.035, 4), 0, 0.016, frame=lid, at=(s * (X + 0.186), r - 0.008, z), bevel=0.006, c=UNDER * 1.25, tag="journal")
            box(m, PAINT, (0.020, 0.035, 0.12), (s * (X + 0.186), r + 0.115, z), 0.008, UNDER * 1.3, tag="journal")
            box(m, PAINT, (0.012, 0.10, 0.030), (s * (X + 0.206), r + 0.02, z), 0.005, UNDER * 1.3, tag="journal")
        # Springs under the bolster, two rows of three.
        for x in (X - 0.06, X + 0.05):
            for z in (-0.148, 0.0, 0.148):
                coil(m, s * x, 0.29, 0.505, z, c=np.array([0.15, 0.095, 0.065]) * rng.uniform(0.8, 1.2))
        box(m, PAINT, (0.24, 0.022, 0.43), (s * (X - 0.005), 0.515, 0), 0.006, UNDER, tag="bolster")
        box(m, PAINT, (0.26, 0.135, 0.335), (s * (X - 0.01), 0.60, 0), 0.02, UNDER * 1.1, tag="bolster")
        # Brake shoes against the inner sides of the wheels, their hangers.
        for z in (-1, 1):
            a = np.radians(np.linspace(160, 196, 6))
            ring = [np.array([[0.72 + 0.05 * q, r + (r + d) * np.sin(b), z * (base + (r + d) * np.cos(b))] for q, d in ((-1, 0.006), (1, 0.006), (1, 0.045), (-1, 0.045))]) * (s, 1, 1) for b in a]
            loft(m, PAINT, ring, UNDER * 1.3, hard="all", flip=(z * s) < 0, tag="brake")
            tube(m, PAINT, [(s * 0.74, 0.70, z * 0.36), (s * 0.74, 0.44, z * 0.37)], 0.012, 6, UNDER, tag="brake")
    box(m, PAINT, (1.80, 0.20, 0.33), (0, 0.61, 0), 0.03, UNDER, tag="bolster")
    for z in (-0.375, 0.375):
        tube(m, PAINT, [(-0.76, 0.40, z), (0.76, 0.40, z)], 0.030, 8, UNDER, tag="brake")
        tube(m, PAINT, curve([(-0.70, 0.38, z), (0, 0.33, z * 0.72), (0.70, 0.38, z)], count=9), 0.014, 6, UNDER, tag="brake")
        tube(m, PAINT, [(0.06, 0.33, z * 0.75), (0.09, 0.78, z * 0.55)], 0.018, 6, UNDER, tag="brake")
    tube(m, PAINT, [(0.06, 0.32, -0.28), (0.06, 0.32, 0.28)], 0.015, 6, UNDER, tag="brake")
    for z in (-base, base):
        tube(m, PAINT, [(-1.02, r, z), (-0.76, r, z), (-0.70, r, z), (0.70, r, z), (0.76, r, z), (1.02, r, z)], [0.066, 0.068, 0.082, 0.082, 0.068, 0.066], 14, UNDER, caps=False, tag="axle")
        for s in (-1, 1):
            wheel(m, s * 0.752, z, r, s, rng, seed)
    m.each(lambda b: b["c"].__setitem__((slice(None), slice(0, 3)), b["c"][:, :3] * (1 + 0.30 * noise(b["p"], (4, 6, 4), seed + 3, 3))[:, None]), (PAINT,))
    # Brown rust through the thin black.
    for b in m.blocks:
        if b["m"] == PAINT and b["tag"] in ("frame", "journal", "bolster", "brake", "axle"):
            k = np.clip(0.42 + 0.75 * noise(b["p"], (3.5, 4.5, 3.5), seed + 4, 3), 0, 0.9)
            b["c"][:, :3] = mix(b["c"][:, :3], np.array([0.165, 0.092, 0.058]), k)
    return m


def coupler(m, end, y=0.876, tone=None, seed=0):
    """The knuckle coupler at an end (+-1), its cut lever and air hose."""
    c = np.array([0.150, 0.088, 0.060]) if tone is None else tone
    plan = np.stack([(end, 0, 0), (0, 0, end), (0, 1, 0)], 1).astype(float)       # outline (across, forward), front face up
    head = [(-0.060, -0.34), (0.060, -0.34), (0.105, -0.22), (0.125, -0.115), (0.050, -0.060), (0.032, -0.115), (-0.045, -0.135), (-0.075, -0.035), (-0.112, 0.075), (-0.168, 0.066), (-0.155, -0.05), (-0.112, -0.20)]
    extrude(m, PAINT, rounded(head, 0.022, 3), -0.135, 0.125, frame=plan, at=(0, y, end * COUPLER), bevel=0.012, c=c, tag="coupler")
    knuckle = [(0.125, -0.112), (0.142, -0.025), (0.120, 0.036), (0.062, 0.056), (0.0, 0.030), (-0.012, -0.012), (0.018, -0.030), (0.058, -0.020), (0.072, -0.060)]
    extrude(m, PAINT, rounded(knuckle, 0.016, 3), -0.145, 0.140, frame=plan, at=(0, y, end * COUPLER), bevel=0.010, c=c * 1.15, tag="coupler")
    tube(m, PAINT, [(end * 0.100, y - 0.165, end * (COUPLER - 0.075)), (end * 0.100, y + 0.160, end * (COUPLER - 0.075))], 0.021, 9, c * 0.8, tag="coupler")
    box(m, PAINT, (0.135, 0.165, 0.75), (0, y, end * (COUPLER - 0.70)), 0.012, c * 0.85, tag="coupler")
    return m


def hose(m, end, z, x=0.36, y=0.80):
    """The brake pipe's hose at an end, hanging to its glad hand."""
    x = x * end
    path = curve([(x, y, end * z), (x, y - 0.02, end * (z + 0.14)), (x * 0.85, y - 0.24, end * (z + 0.34)), (x * 0.62, y - 0.40, end * (z + 0.56)), (x * 0.45, y - 0.38, end * (COUPLER - 0.05))], count=16)
    tube(m, PAINT, path, 0.021, 8, (0.030, 0.029, 0.028), tag="hose")
    tube(m, PAINT, path[-2:] + (0, 0, end * 0.02), 0.034, 8, UNDER * 1.6, tag="hose")
    tube(m, PAINT, [(x, y, end * (z - 0.4)), (x, y, end * z)], 0.018, 7, UNDER, tag="hose")
    box(m, PAINT, (0.05, 0.075, 0.10), path[-1] + np.array([0, -0.01, end * 0.03]), 0.015, UNDER * 1.7, tag="hose")


def lever(m, end, z, half=1.42, y=0.96, c=UNDER):
    """The uncoupling rod across an end."""
    s = end
    path = [(s * half, y - 0.26, end * (z + 0.10)), (s * half, y, end * (z + 0.09)), (s * 0.20, y + 0.01, end * (z + 0.10)), (s * 0.10, y + 0.02, end * (COUPLER - 0.24)), (s * 0.09, y - 0.02, end * (COUPLER - 0.12))]
    tube(m, PAINT, _bent(path, 0.05), 0.0125, 7, c, tag="lever")
    for x in (0.45, 1.1):
        tube(m, PAINT, [(s * x, y, end * (z - 0.02)), (s * x, y, end * (z + 0.11))], 0.010, 6, c, tag="lever")


def _bent(path, r, steps=4):
    """A bar bent at its corners with radius about r."""
    p = [np.asarray(q, float) for q in path]
    out = [p[0]]
    for a, b, c in zip(p[:-2], p[1:-1], p[2:]):
        u, w = unit(a - b), unit(c - b)
        k = min(r, 0.45 * np.linalg.norm(a - b), 0.45 * np.linalg.norm(c - b))
        for t in np.linspace(0, 1, steps + 1):
            out.append((b + u * k * (1 - t)) * (1 - t) + (b + w * k * t) * t + 0 * b)
    return np.array(out + [p[-1]])


def grab(m, a, b, normal, c, reach=0.065, r=0.0095, feet=True):
    """A grab iron: a bar between a and b that stands `reach` off the wall."""
    a, b, n = np.asarray(a, float), np.asarray(b, float), unit(normal)
    tube(m, PAINT, _bent([a, a + n * reach, b + n * reach, b], 0.022, 3), r, 7, c, caps=False, tag="grab")
    if feet:
        rivets(m, [a + n * 0.002, b + n * 0.002], n, 0.030, c, height=0.35)


def ladder(m, x, z0, z1, y0, y1, count, normal, c, axis="z"):
    """Rungs between two stiles on a side (axis z) or an end (axis x)."""
    n = np.asarray(normal, float)
    P = (lambda q, y: np.array([x, y, q])) if axis == "z" else (lambda q, y: np.array([q, y, x]))
    for q in (z0, z1):
        e = np.array([0, 0, 1.0]) if axis == "z" else np.array([1.0, 0, 0])
        mid = P(q, (y0 + y1) / 2) + n * 0.045
        size = np.abs(n) * 0.055 + np.abs(e) * 0.011 + np.array([0, y1 - y0, 0])
        box(m, PAINT, size, mid, 0.002, c, cells=0.25, tag="ladder")
    for y in np.linspace(y0 + 0.09, y1 - 0.09, count):
        tube(m, PAINT, [P(z0, y) + n * 0.060, P(z1, y) + n * 0.060], 0.0095, 7, c * (1 + 0.3 * np.sin(17 * y)), caps=False, tag="ladder")


def step(m, x, z, y, s, c, width=0.36, drop=0.34):
    """A sill step: a bent flat bar under a corner."""
    path = _bent([(x, y, z - width / 2), (x + s * 0.01, y - drop, z - width / 2 + 0.03), (x + s * 0.01, y - drop, z + width / 2 - 0.03), (x, y, z + width / 2)], 0.04)
    tube(m, PAINT, path, 0.017, 6, c, up=(1, 0, 0), squash=0.45, tag="step")


def brake_wheel(m, at, end, c, r=0.27):
    """An upright brake wheel on its gear box, on an end wall."""
    x, y, z = at
    a = np.linspace(0, TAU, 41)
    ring = np.stack([x + r * np.cos(a), y + r * np.sin(a), np.full(41, z + end * 0.17)], 1)
    tube(m, PAINT, ring, 0.0135, 8, c, up=(0, 0, 1), caps=False, tag="brake")
    for k in range(5):
        b = TAU * k / 5 + 0.3
        d = np.array([np.cos(b), np.sin(b), 0])
        tube(m, PAINT, [np.array([x, y, z + end * 0.135]) + d * 0.03, np.array([x, y, z + end * 0.15]) + d * r * 0.55, np.array([x, y, z + end * 0.17]) + d * r], 0.010, 6, c, caps=False, tag="brake")
    lathe(m, PAINT, [(0.045, 0), (0.045, 0.06), (0.03, 0.075), (0.0005, 0.08)], 14, (x, y, z + end * 0.10), (0, 0, end), c=c, hard=(1,), tag="brake")
    box(m, PAINT, (0.30, 0.42, 0.11), (x, y - 0.03, z + end * 0.05), 0.02, c, tag="brake")
    tube(m, PAINT, [(x + 0.05, y - 0.2, z + end * 0.06), (x + 0.05, 1.05, z + end * 0.05)], 0.010, 6, c * 0.8, tag="brake")


def underframe(m, half, y=1.0, sill=0.15, seed=0, gear=True, c=UNDER, clear=None):
    """The centre sill with its cross-bearers, brake cylinder, tanks, rods and pipes. clear: (z0, z1) kept free of them (hoppers)."""
    for s in (-1, 1):
        box(m, PAINT, (0.10, 0.33, 2 * half), (s * 0.165, y - 0.165, 0), 0.008, c, cells=0.4, tag="sill")
    box(m, PAINT, (0.40, 0.015, 2 * half), (0, y - 0.008, 0), 0.003, c, cells=0.5, tag="sill")
    for z in np.linspace(-half + 2.75, half - 2.75, 6):
        if clear and clear[0] < z < clear[1]:
            continue
        for s in (-1, 1):
            # Tapering cross-bearers.
            extrude(m, PAINT, [(0.20, y - 0.31), (1.42, y - 0.14), (1.42, y), (0.20, y)] if s > 0 else [(-1.42, y - 0.14), (-0.20, y - 0.31), (-0.20, y), (-1.42, y)], -0.05, 0.05, at=(0, 0, z), bevel=0.004, c=c, step=0.4, tag="bearer")
    if gear:
        z = 0.75
        lathe(m, PAINT, [(0.0005, 0), (0.10, 0.0), (0.145, 0.02), (0.15, 0.05), (0.15, 0.40), (0.165, 0.405), (0.165, 0.425), (0.09, 0.44), (0.05, 0.47), (0.0005, 0.47)], 22, (0.62, y - 0.30, z), (0, 0, 1), c=c * 1.3, hard=(4, 5, 6), tag="gear")
        lathe(m, PAINT, [(0.0005, 0), (0.10, 0.015), (0.165, 0.06), (0.17, 0.10), (0.17, 0.62), (0.165, 0.66), (0.10, 0.705), (0.0005, 0.72)], 22, (-0.66, y - 0.30, -0.95), (0, 0, 1), c=c * 1.3, tag="gear")
        box(m, PAINT, (0.24, 0.30, 0.22), (-0.62, y - 0.26, 0.35), 0.03, c * 1.3, tag="gear")
        lathe(m, PAINT, [(0.07, 0), (0.075, 0.10), (0.05, 0.13), (0.0005, 0.14)], 14, (-0.62, y - 0.40, 0.35), (0, -1, 0), c=c * 1.3, tag="gear")
        tube(m, PAINT, [(0.62, y - 0.30, z + 0.45), (0.50, y - 0.30, z + 1.05)], 0.018, 7, c, tag="gear")
        tube(m, PAINT, [(0.52, y - 0.31, z + 1.0), (-0.30, y - 0.31, z + 0.92)], 0.022, 7, c, up=(0, 0, 1), squash=2.0, tag="gear")
        tube(m, PAINT, [(0.28, y - 0.33, z + 1.0), (0.12, y - 0.42, half - 2.4)], 0.013, 6, c, tag="gear")
        tube(m, PAINT, [(-0.28, y - 0.33, z + 0.92), (-0.12, y - 0.42, -half + 2.4)], 0.013, 6, c, tag="gear")
        tube(m, PAINT, curve([(0.36, y - 0.20, half - 0.3), (0.38, y - 0.22, 2.2), (-0.42, y - 0.22, 1.4), (-0.42, y - 0.22, -2.0), (-0.36, y - 0.20, -half + 0.3)], step=0.35), 0.019, 7, c * 1.2, tag="gear")
        tube(m, PAINT, curve([(-0.62, y - 0.25, 0.3), (-0.60, y - 0.2, 0.0), (-0.66, y - 0.28, -0.24)], count=8), 0.012, 6, c * 1.2, tag="gear")


def pair(m, rng, seed, centre, r=0.419, base=0.84):
    """The two trucks."""
    for s, k in ((-1, 0), (1, 1)):
        t = truck(rng, seed + 40 * k, r, base)
        m.merge(t, np.array([0, 0, s * centre], float))
