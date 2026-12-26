"""Headlamps with room in them for the cars whose models had none (car_outside.py puts them in): the 205's lamps were blocks in flat colours of its paint sheet, the Clio's bowls held two
glowing balls, the lamps in the Testarossa's bumper were empty blocks of glass, in which their own floors stood as pale shelves.

A lamp is made as the real one is: clear glass in front (GLP_Lens, to which the level gives its glass), behind it a metallised bowl round the bulb, the bulb with its cap on the bowl's
axis, the housing's walls, and beside it the indicator of amber plastic pressed into small prisms. The flutes of an old glass stand in the bowl's normal map: the level's glass does not
bend light, and what one sees of flutes from the road is that they cut the bowl's reflections into upright strips. All of it wears pictures of its own, so that the level leaves it as it
is. Lamps are made as right ones and turned round for the left side."""
import math

from scipy.spatial import ConvexHull, Delaunay, cKDTree

import car_trim as trim
from car_lamps import mixed, sampled, taken
from car_plates import Mesh, ndi, noise, np, step, unit
from car_rims import rays

SIZE = 2048
LENS = {"name": "GLP_Lens", "alphaMode": "BLEND", "doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": [1.0, 1.0, 1.0, 0.15], "metallicFactor": 0.0, "roughnessFactor": 0.05}}
ALUMINIUM = np.array((0.875, 0.880, 0.875))                            # vapour-deposited, behind glass: bright and clean
AMBER = np.array((1.0, 0.205, 0.0075))
# Plain patches along the sheet's right side (pixels x0, y0, x1, y1).
PLAIN = {"bowl": (1800, 0, 2048, 200), "cap": (1800, 210, 2048, 330), "black": (1800, 340, 2048, 540), "edge": (1800, 550, 2048, 700), "bulb": (1800, 710, 2048, 830), "amber": (1800, 840, 2048, 960),
         "trim": (1800, 970, 2048, 1090), "red": (1800, 1100, 2048, 1220)}


class Sheet:
    """One lamp sheet: colour, roughness, metal and normals, filled place by place."""

    def __init__(self):
        self.base, self.orm = np.full((SIZE, SIZE, 3), 0.02, np.float32), np.tile(np.array((1.0, 0.5, 0.0), np.float32), (SIZE, SIZE, 1))
        self.normal = np.tile(np.array((0.5, 0.5, 1.0), np.float32), (SIZE, SIZE, 1))
        self.fine, self.cloud = noise(SIZE, SIZE, 0.7, 8101, 40, 600).astype(np.float32), noise(SIZE, SIZE, 1.4, 8102, 2, 30).astype(np.float32)
        for name, colour, rough, metal in (("bowl", ALUMINIUM, 0.13, 1.0), ("cap", (0.055, 0.060, 0.072), 0.30, 0.6), ("black", (0.0065, 0.0065, 0.0070), 0.62, 0.0), ("edge", (0.60, 0.62, 0.62), 0.22, 0.85),
                                           ("bulb", (0.80, 0.81, 0.82), 0.06, 1.0), ("amber", (0.62, 0.155, 0.006), 0.16, 0.0), ("trim", (0.0085, 0.0085, 0.0088), 0.56, 0.0), ("red", (0.50, 0.013, 0.012), 0.36, 0.0)):
            x0, y0, x1, y1 = PLAIN[name]
            cut = (slice(y0, y1), slice(x0, x1))
            self.base[cut] = np.clip(np.array(colour) * (1 + 0.03 * self.cloud[cut])[..., None], 0, 1)
            self.orm[cut] = np.dstack([np.ones_like(self.fine[cut]), np.clip(rough + 0.02 * self.fine[cut], 0.03, 1), np.full_like(self.fine[cut], metal)])

    def put(self, at, base, rough, metal, height, k):
        """A drawn place: at its upper left pixel; height in millimetres on k pixels a millimetre."""
        h, w = height.shape
        cut = (slice(at[1], at[1] + h), slice(at[0], at[0] + w))
        self.base[cut] = np.clip(base, 0, 1)
        self.orm[cut] = np.dstack([np.ones((h, w)), np.clip(rough, 0.03, 1), np.clip(metal, 0, 1)])
        gx, gy = np.gradient(height, axis=1) * k, np.gradient(height, axis=0) * k
        n = np.dstack([-gx, gy, np.ones_like(gx)])
        self.normal[cut] = n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5

    def maps(self):
        return {"base": self.base, "orm": self.orm, "normal": self.normal}


def plain(name, u, v):
    x0, y0, x1, y1 = PLAIN[name]
    pad = 12
    return np.stack(np.broadcast_arrays(x0 + pad + (x1 - x0 - 2 * pad) * np.asarray(u, float), y0 + pad + (y1 - y0 - 2 * pad) * np.asarray(v, float)), -1) / SIZE


def flute(x, pitch, slope):
    """Round flutes: their height in the units of x, slope the steepest rise at their edges."""
    f = np.mod(x / pitch, 1.0)
    return slope * pitch * f * (1 - f)


def lay(mesh, rings, normals, uv, closed=True):
    """A skin whose faces look where its normals do."""
    part = Mesh()
    part.strip(rings, normals, uv, closed=closed)
    p, n, w, c, t = part.arrays()
    wrong = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * n[t].sum(1)).sum(1) < 0
    t[wrong] = t[wrong][:, ::-1]
    mesh.add(p, n, w, t, c)


def lathed(mesh, profile, at, patch, around=28):
    """A turned part that looks ahead (-z) from at: profile = [(radius, how far ahead)], from its back over the outside to the front's middle."""
    a = np.linspace(0, 2 * math.pi, around, endpoint=False)
    q = np.array(profile, float)
    d = np.gradient(q, axis=0)
    out = unit(np.stack([d[:, 1], -d[:, 0]], 1))
    rings = np.stack([np.c_[at[0] + r * np.cos(a), at[1] + r * np.sin(a), np.full(around, at[2] - z)] for r, z in q])
    normals = np.stack([np.c_[m[0] * np.cos(a), m[0] * np.sin(a), np.full(around, -m[1])] for m in out])
    big = max(r for r, _ in q)
    uv = np.stack([plain(patch, 0.5 + 0.5 * r / big * np.cos(a), 0.5 + 0.5 * r / big * np.sin(a)) for r, _ in q])
    lay(mesh, rings, normals, uv)


class Front:
    """A lamp's front skin seen from ahead: its outline and how far ahead it lies, on a grid of a millimetre."""

    def __init__(self, tri, cell=0.001, margin=0.008):
        lo, hi = tri.reshape(-1, 3).min(0) - margin, tri.reshape(-1, 3).max(0) + margin
        self.cell, self.lo = cell, lo
        w, h = int(math.ceil((hi[0] - lo[0]) / cell)), int(math.ceil((hi[1] - lo[1]) / cell))
        x, y = lo[0] + (np.arange(w) + 0.5) * cell, lo[1] + (np.arange(h) + 0.5) * cell
        z = np.full((h, w), np.inf)
        for a, b, c in tri:
            area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(area) < 1e-12:
                continue
            j0, j1 = np.searchsorted(x, [min(a[0], b[0], c[0]), max(a[0], b[0], c[0])])
            i0, i1 = np.searchsorted(y, [min(a[1], b[1], c[1]), max(a[1], b[1], c[1])])
            px, py = np.meshgrid(x[j0:j1], y[i0:i1])
            u = ((px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])) / area
            v = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / area
            q = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
            hit = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (q < z[i0:i1, j0:j1])
            z[i0:i1, j0:j1][hit] = q[hit]
        shape = ndi.binary_closing(np.pad(np.isfinite(z), 6), iterations=3)[6:-6, 6:-6]
        near = ndi.distance_transform_edt(~np.isfinite(z), return_indices=True)[1]
        self.z = ndi.gaussian_filter(z[near[0], near[1]], 1.5)
        # Inside or outside comes from the grid, how far from the front's own border: a grid's steps would show in the seal.
        which = np.unique(np.round(tri.reshape(-1, 3), 5), axis=0, return_inverse=True)[1].reshape(-1, 3)
        sides = np.sort(np.concatenate([which[:, [0, 1]], which[:, [1, 2]], which[:, [2, 0]]]), 1)
        ends = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
        _, first, count = np.unique(sides, axis=0, return_index=True, return_counts=True)
        border = ends[first[count == 1]][..., :2]
        line = np.concatenate([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.0002)))[:, None] for a, b in border])
        gx, gy = np.meshgrid(x, y)
        far = cKDTree(line).query(np.c_[gx.ravel(), gy.ravel()])[0].reshape(h, w)
        self.deep = ndi.gaussian_filter(np.where(shape, far, -far), 0.7)
        self.middle = np.array((x[shape.any(0)].mean(), y[shape.any(1)].mean()))
        self.box = (x[shape.any(0)][0], x[shape.any(0)][-1], y[shape.any(1)][0], y[shape.any(1)][-1])

    def read(self, field, x, y):
        at = np.broadcast_arrays((np.asarray(y, float) - self.lo[1]) / self.cell - 0.5, (np.asarray(x, float) - self.lo[0]) / self.cell - 0.5)
        return ndi.map_coordinates(field, [np.atleast_1d(a) for a in at], order=1, mode="nearest").reshape(at[0].shape)

    def ahead(self, x, y):
        return self.read(self.z, x, y)

    def reach(self, at, turn, inset):
        """How far each direction runs from at until it is inset short of the outline."""
        return rays(lambda a, b: self.read(self.deep, at[0] + a, at[1] + b) > inset, turn, 0.36, 3000)


def ring_at(front, at, turn, inset):
    r = ndi.gaussian_filter1d(front.reach(at, turn, inset), 0.7, mode="wrap")
    return at[0] + r * np.cos(turn), at[1] + r * np.sin(turn), r


def housing(mesh, front, at, R, deep, planar, around=160, behind=0.004, bulb=0.0075, slanted=False, shell=0.0, glass=True):
    """The bowl of a lamp behind the front's outline: a dish round at, R wide and deep, cut off by the outline; beyond the dish a panel that leans out to the glass's edge; walls out to the
    glass, the glass's own thick border and the gasket round it. planar(x, y): the texture coordinates of the bowl's drawn place. slanted: the bowl stands as the front does, not straight
    ahead (a shallow lamp on a slanted bumper); shell: how far a black case reaches back round it; glass: with the glass's border and seal. Returns how far back the bowl's middle lies."""
    inset = 0.0025 if glass else -0.0004
    turn = np.linspace(0, 2 * math.pi, around, endpoint=False)
    # The corners need points of their own, or the outline is cut across them.
    r = front.reach(at, np.linspace(0, 2 * math.pi, 1440, endpoint=False), inset)
    corner = np.argsort(-(r - ndi.uniform_filter1d(r, 61, mode="wrap")))[:200]
    turn = np.unique(np.round(np.r_[turn, corner * 2 * math.pi / 1440], 6))
    ex, ey, far = ring_at(front, at, turn, inset)
    edge = front.ahead(ex, ey)
    tip, tilt_ = float(edge.max()), np.zeros(2)
    if slanted:
        k, *_ = np.linalg.lstsq(np.c_[ex - at[0], ey - at[1], np.ones(len(ex))], edge, rcond=None)
        tilt_, tip = k[:2], float(k[2] + (edge - np.c_[ex - at[0], ey - at[1], np.ones(len(ex))] @ k).max())
    base = lambda x, y: (x - at[0]) * tilt_[0] + (y - at[1]) * tilt_[1]
    vertex = tip + behind + deep
    dish = np.minimum(far, R)
    rows, normals = [], []
    for f in (max(bulb * 1.3 / R, 0.002), 0.2, 0.32, 0.44, 0.55, 0.65, 0.74, 0.82, 0.89, 0.95, 1.0):
        q = dish * f
        x, y = at[0] + q * np.cos(turn), at[1] + q * np.sin(turn)
        rows.append(np.c_[x, y, vertex - deep * (q / R) ** 2 + base(x, y)])
        normals.append(unit(np.c_[tilt_[0] - 2 * deep * (x - at[0]) / R ** 2, tilt_[1] - 2 * deep * (y - at[1]) / R ** 2, -np.ones(len(q))]))
    lay(mesh, np.stack(rows), np.stack(normals), np.stack([planar(p[:, 0], p[:, 1]) for p in rows]))
    # The panel from the dish's rim to the outline: level where the way is short, leaning out to the glass where it is long.
    gap = far - dish
    lean = np.clip((gap - 0.010) / 0.050, 0, 1)
    out = (vertex - deep * (dish / R) ** 2 + base(ex, ey)) * (1 - lean) + (edge + 0.012) * lean
    panel = []
    for f in (0.0, 0.5, 1.0):
        q = dish + gap * f
        panel.append(np.c_[at[0] + q * np.cos(turn), at[1] + q * np.sin(turn), rows[-1][:, 2] + (out - rows[-1][:, 2]) * f])
    tilt = np.where(gap > 1e-4, (panel[2][:, 2] - panel[0][:, 2]) / np.maximum(gap, 1e-4), 0.0)
    slope = unit(np.c_[tilt * np.cos(turn), tilt * np.sin(turn), -np.ones(len(turn))])
    # Where the panel is a mere sliver it goes on as the dish does: a level one would stand out as a dark wedge.
    slope = unit(normals[-1] + (slope - normals[-1]) * step(gap, 0.004, 0.022)[:, None])
    lay(mesh, np.stack(panel), np.stack([slope] * 3), np.stack([planar(p[:, 0], p[:, 1]) for p in panel]))
    # Walls: the way along the outline turned by a quarter, looking in.
    along = unit(np.roll(np.c_[ex, ey], -1, 0) - np.roll(np.c_[ex, ey], 1, 0))
    into = np.c_[-along[:, 1], along[:, 0], np.zeros(len(turn))]
    into = np.where((into[:, :1] * (at[0] - ex)[:, None] + into[:, 1:2] * (at[1] - ey)[:, None]) < 0, -into, into)
    wall = np.stack([np.c_[ex, ey, out + (edge + 0.003 - out) * f] for f in (0.0, 0.5, 1.0)])
    s = np.arange(len(turn)) / len(turn)
    lay(mesh, wall, np.stack([into] * 3), np.stack([plain("bowl", np.abs(np.mod(s * 6, 2) - 1), np.full(len(s), f)) for f in (0.1, 0.5, 0.9)]))
    if not glass:
        # A bright lip round the opening.
        lip = [np.c_[x, y, front.ahead(x, y) + h] for (x, y), h in zip([ring_at(front, at, turn, i)[:2] for i in (0.0004, -0.0006, -0.0018, -0.0024)], (0.0030, 0.0002, 0.0002, 0.0024))]
        ahead = np.tile((0.0, 0.0, -1.0), (len(turn), 1))
        lay(mesh, np.stack(lip), np.stack([unit(into + ahead * 0.3), unit(ahead + into * 0.5), unit(ahead - into * 0.5), unit(ahead * 0.3 - into)]), np.stack([plain("edge", s, np.full(len(s), f)) for f in (0.1, 0.4, 0.6, 0.9)]))
        return vertex
    # The glass's border: thick and bright, a step behind its face; outside it the black seal.
    rings = [ring_at(front, at, turn, i)[:2] for i in (0.0072, 0.0060, 0.0024, 0.0016, -0.0012)]
    height = (0.0050, 0.0022, 0.0018, -0.0006, -0.0006)
    back = [np.c_[x, y, front.ahead(x, y) + h] for (x, y), h in zip(rings, height)]
    ahead = np.tile((0.0, 0.0, -1.0), (len(turn), 1))
    lay(mesh, np.stack(back[:2]), np.stack([unit(into + ahead * 0.35)] * 2), np.stack([plain("edge", s, np.full(len(s), f)) for f in (0.1, 0.4)]))
    lay(mesh, np.stack(back[1:3]), np.stack([unit(ahead + into * 0.25), unit(ahead - into * 0.25)]), np.stack([plain("edge", s, np.full(len(s), f)) for f in (0.4, 0.9)]))
    lay(mesh, np.stack(back[3:]), np.stack([ahead] * 2), np.stack([plain("black", s, np.full(len(s), f)) for f in (0.2, 0.8)]))
    if shell:
        case = np.stack([back[4], back[4] + (0, 0, shell)])
        lay(mesh, case, np.stack([-into] * 2), np.stack([plain("black", s, np.full(len(s), f)) for f in (0.2, 0.8)]))
    return vertex


def lit_by(mesh, at, vertex, r=0.0068, length=0.040, cap=0.013):
    """A halogen bulb on the bowl's axis: its foot, the glass, and the paint on its tip that keeps the light from the road ahead."""
    foot = (at[0], at[1], vertex + 0.002)
    lathed(mesh, [(r * 2.1, 0.0), (r * 2.1, 0.004), (r * 1.5, 0.006), (r * 1.05, 0.006)], foot, "edge")
    lathed(mesh, [(r, 0.004), (r, length - cap)], foot, "bulb")
    lathed(mesh, [(r * 1.06, length - cap - 0.0002), (r * 1.06, length - 0.004), (r * 0.80, length - 0.0012), (r * 0.40, length), (0.0002, length + 0.0002)], foot, "cap")


def pieces(car, rules):
    """Both lamps' triangles as right ones: [(side, points, normals, texture coordinates, triangles, material)]."""
    out = []
    for p, n, uv, t, name, look in taken(car, rules):
        for s in (1.0, -1.0):
            keep = t[p[t].mean(1)[:, 0] * s > 0]
            if len(keep):
                out.append((s, p * (s, 1, 1), n * (s, 1, 1), uv, keep if s > 0 else keep[:, ::-1], look))
    return out


def some(mesh, p, n, uv, t):
    """Triangles of a model with their own points only; the faces look where the normals do."""
    used = np.unique(t)
    back = np.zeros(len(p), np.int64)
    back[used] = np.arange(len(used))
    q, m, t = p[used], n[used], back[t]
    wrong = (np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]]) * m[t].sum(1)).sum(1) < 0
    t[wrong] = t[wrong][:, ::-1]
    mesh.add(q, m, uv[used] if len(uv) == len(p) else uv, t)


def geometric(p, t):
    return unit(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]))


# --- the 205 --------------------------------------------------------------------------------------------------------------------------------------------------------------
def hothatch(car):
    """The lamp unit is one block in two colours, the driving lamp another; the blocks' own fronts become the glass, their sides stay as the housing's dark walls."""
    sheet, opaque, glass = Sheet(), {1.0: Mesh(), -1.0: Mesh()}, {1.0: Mesh(), -1.0: Mesh()}
    head, fog = [{"material": "^GLP_Paint$", "triangles": 1152}], [{"material": "^GLP_Paint$", "triangles": 3520}]
    k = 4.0
    for s, p, n, uv, t, look in pieces(car, head):
        colour = sampled(car, look, uv[t].mean(1))
        amber = colour[:, 2] < 0.45 * colour[:, 0]
        face = geometric(p, t)
        face = np.where((face * n[t].mean(1)).sum(1, keepdims=True) < 0, -face, face)
        ahead = face[:, 2] < -0.35
        front = Front(p[t[ahead & ~amber]])
        x0, x1, y0, y1 = front.box
        at = (x0 + 0.625 * (x1 - x0), 0.5 * (y0 + y1) + 0.001)
        planar = lambda x, y: np.stack([(x - x0 + 0.002) * 1000 * k, (y1 + 0.002 - y) * 1000 * k], -1) / SIZE
        vertex = housing(opaque[s], front, at, 0.083, 0.055, planar)
        lit_by(opaque[s], at, vertex)
        some(glass[s], p, n, np.zeros((len(p), 2)), t[ahead & ~amber])
        some(opaque[s], p, n, np.tile(plain("black", 0.5, 0.5), (len(p), 1)), t[~ahead & ~amber])
        rows = np.linspace(y0, y1, 60)
        inmost = np.array([front.lo[0] + front.cell * (0.5 + np.argmax(front.read(front.deep, front.lo[0] + (np.arange(front.z.shape[1]) + 0.5) * front.cell, np.full(front.z.shape[1], y)) > 0)) for y in rows])
        inner = lambda y: np.interp(y, rows, inmost)
        # The indicator goes round the corner: its picture runs along its front, seen from above.
        middle = p[t].mean(1)
        skin = amber & (np.abs(face[:, 1]) < 0.88) & (face[:, 0] > -0.35) & (middle[:, 2] < middle[amber, 2].min() + 0.140) & (face[:, 2] < 0.5)
        q = p[np.unique(t[skin])]
        turn = lambda v: np.arctan2(v[:, 0] - (q[:, 0].min() - 0.04), -(v[:, 2] - (q[:, 2].max() + 0.02)))
        a = turn(q)
        cells = np.linspace(a.min(), a.max(), 25)
        far = np.array([np.hypot(q[g, 0] - (q[:, 0].min() - 0.04), q[g, 2] - (q[:, 2].max() + 0.02)).max() for g in (np.abs(a - c) <= cells[1] - cells[0] for c in cells)])
        line = np.stack([np.sin(cells) * far, np.cos(cells) * far], 1)
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        along, low, high = np.interp(turn(p), cells, run), q[:, 1].min(), q[:, 1].max()
        size = (run[-1], high - low)
        some(opaque[s], p, n, np.stack([along * 1000 * 6 + 8, 700 + (high - p[:, 1]) * 1000 * 6 + 8], 1) / SIZE, t[skin])
        some(opaque[s], p, n, np.tile(plain("black", 0.5, 0.5), (len(p), 1)), t[amber & ~skin])
        if s > 0:
            draw_flutes(sheet, k, 1000 * (x1 - x0) + 4, 1000 * (y1 - y0) + 4)
            draw_amber(sheet, (0, 700), 6.0, 1000 * size[0], 1000 * size[1])
            print(f"hothatch: headlamp {1000 * (x1 - x0):.0f} x {1000 * (y1 - y0):.0f} mm, its bowl {1000 * (vertex - float(front.z.min())):.0f} mm deep behind the glass, indicator {1000 * size[0]:.0f} mm round the corner")
    counts = np.bincount(car.node, minlength=len(car.names))
    room = None
    old = np.array([m == "GLP_Paint" and counts[i] == 3520 for i, (_, m) in enumerate(car.names)])[car.node]
    for s, p, n, uv, t, look in pieces(car, fog):
        colour = sampled(car, look, uv[t].mean(1))
        face = geometric(p, t)
        face = np.where((face * n[t].mean(1)).sum(1, keepdims=True) < 0, -face, face)
        ahead = (face[:, 2] < -0.35) & (colour[:, 0] > 0.25)
        front = Front(p[t[ahead]])
        x0, x1, y0, y1 = front.box
        at = tuple(front.middle)
        planar = lambda x, y: np.stack([1020 + (x - x0 + 0.002) * 1000 * k, (y1 + 0.002 - y) * 1000 * k], -1) / SIZE
        # The bumper runs on behind the lamp: the bowl has to do with the room before it.
        if room is None:
            side = sorted((s * (x0 + 0.01), s * (x1 - 0.01)))
            gx, gy, behind = car.skin(*side, y0 + 0.01, y1 - 0.01, False, 0.004, ~old)
            room = float(np.nanquantile(behind - front.ahead(gx * s, gy), 0.004))
            print(f"hothatch: {1000 * room:.0f} mm between the driving lamp's glass and the bumper behind it")
        vertex = housing(opaque[s], front, at, 0.088, min(0.040, room - 0.010), planar, around=120, slanted=True, shell=0.050)
        lit_by(opaque[s], at, vertex, 0.0062, 0.026, 0.010)
        some(glass[s], p, n, np.zeros((len(p), 2)), t[ahead])
        if s > 0:
            w, h = int((1000 * (x1 - x0) + 4) * k), int((1000 * (y1 - y0) + 4) * k)
            yy, xx = np.mgrid[0:h, 0:w] / k
            yy = h / k - yy
            height = flute(xx, 5.2, 0.24) * step(np.abs(yy - h / k * 0.32), 12.5, 16.0) + flute(xx, 9.0, 0.34) * (1 - step(np.abs(yy - h / k * 0.32), 12.5, 16.0))
            cut = (slice(0, h), slice(1020, 1020 + w))
            sheet.put((1020, 0), ALUMINIUM * (1 + 0.03 * sheet.cloud[cut])[..., None], 0.11 + 0.02 * sheet.fine[cut], np.ones((h, w)), height, k)
            print(f"hothatch: driving lamp {1000 * (x1 - x0):.0f} x {1000 * (y1 - y0):.0f} mm")
    # The rest of what the model's paint sheet was too coarse for.
    trim.strips(car, pieces, some, plain, lay, opaque)
    trim.badges(car, pieces, some, plain, opaque, sheet, {"GTI": (1070, 430), "1.9": (1070, 610)}, 2.5, SIZE)
    trim.bars(car, pieces, some, plain, opaque, inner)
    trim.locks(car, pieces, some, plain, opaque)
    return sheet, opaque, glass, head + fog + trim.rules()


def draw_flutes(sheet, k, wide, tall):
    """The 205's glass, millimetres from its lower inner corner: fine flutes all over, a coarse field before the bulb, blocks along the foot, seams between them."""
    w, h = int(wide * k), int(tall * k)
    y, x = np.mgrid[0:h, 0:w] / k
    y = tall - y
    height = flute(x, 2.6, 0.13)

    def field(x0, x1, y0, y1, shape):
        nonlocal height
        d = np.minimum.reduce([x - x0, x1 - x, y - y0, y1 - y])
        height = np.where(d > 0, shape, height) - 0.16 * np.exp(-(d / 0.45) ** 2)
    slant = 0.33 * y                                                   # the inner edge leans outwards with the height
    field(100, 226, 60, 138, flute(x, 6.6, 0.30))
    field(30 + slant * 0.4, 100, 60, 138, flute(x, 3.4, 0.20))
    field(18, 84, 24, 60, flute(x, 8.2, 0.34))
    field(84, 160, 24, 60, flute(x, 5.4, 0.26) + flute(y, 12.0, 0.10))
    field(160, 230, 24, 60, flute(x, 8.2, 0.34))
    cut = (slice(0, h), slice(0, w))
    rough = 0.10 + 0.02 * sheet.fine[cut] + 0.03 * np.clip(sheet.cloud[cut], 0, 2)
    # Forty years leave a little dust in the bowl's foot.
    dust = 0.10 * step(30 - y, 0, 30)
    sheet.put((0, 0), mixed(ALUMINIUM * (1 + 0.03 * sheet.cloud[cut])[..., None], (0.42, 0.38, 0.31), dust), rough + 0.5 * dust, 1 - dust, height, k)


def draw_amber(sheet, at, k, wide, tall):
    """An indicator's lens: small prisms in a lattice inside a smooth border, the bulb's bowl glimmering through the middle."""
    w, h = int(wide * k) + 16, int(tall * k) + 16
    y, x = (np.mgrid[0:h, 0:w] + 0.5 - 8) / k
    d = np.minimum.reduce([x, wide - x, y, tall - y])
    a, b = np.mod((x + y * 0.62) / 5.0, 1.0) - 0.5, np.mod((x - y * 0.62) / 5.0, 1.0) - 0.5
    prism = 0.5 - np.maximum(np.abs(a), np.abs(b))
    inner = step(d, 6.0, 6.6)
    height = (prism * 5.0 * 0.30) * inner + 0.9 * (1 - step(d, 0.0, 6.0) * 0.0) * (1 - inner) * step(d, 0.0, 2.2)
    cut = (slice(at[1], at[1] + h), slice(at[0], at[0] + w))
    glow = np.exp(-((x - wide * 0.40) / (wide * 0.30)) ** 2 - ((y - tall * 0.55) / (tall * 0.30)) ** 2)
    value = 0.66 + 0.24 * glow + 0.24 * (prism - 0.22) + 0.03 * sheet.fine[cut] + 0.03 * sheet.cloud[cut]
    value = value * inner + (1 - inner) * (0.95 + 0.03 * sheet.cloud[cut])
    value = value * (1 - 0.45 * np.exp(-((d - 6.2) / 0.5) ** 2)) * (0.35 + 0.65 * step(d, 0.2, 1.6))
    base = value[..., None] * AMBER + (1 - inner[..., None]) * np.array((0.0, 0.035, 0.012))
    sheet.put(at, base, 0.13 + 0.02 * sheet.fine[cut], np.zeros((h, w)), ndi.gaussian_filter(height, 0.8), k)


# --- the Clio -------------------------------------------------------------------------------------------------------------------------------------------------------------
class Hollow(Front):
    """An opening in a lamp's housing: its outline (a mask on the front's grid) in the housing's smooth face."""

    def __init__(self, front, mask, face):
        self.cell, self.lo, self.z = front.cell, front.lo, face
        # Whole and without dents: a bulb's stub in the model's hollow is none in the opening.
        i, j = np.nonzero(mask)
        hull = Delaunay(np.c_[i, j][ConvexHull(np.c_[i, j]).vertices])
        mask = hull.find_simplex(np.stack(np.indices(mask.shape), -1).reshape(-1, 2)).reshape(mask.shape) >= 0
        self.mask = mask
        self.deep = ndi.gaussian_filter((ndi.distance_transform_edt(mask) - ndi.distance_transform_edt(~mask)) * front.cell, 2.0)
        i, j = np.nonzero(mask)
        self.middle = np.array((front.lo[0] + (j.mean() + 0.5) * front.cell, front.lo[1] + (i.mean() + 0.5) * front.cell))


def clio(car):
    """The model has the housing with two bowls and the indicator's chamber sunk into it, all in black plastic, a clear cover over it, and in each bowl a glowing ball. Metal bowls take the
    places of the hollows, each with its bulb, the indicator's amber. The model is built as a mirror image about a plane that is not the car's middle: one lamp serves both sides."""
    middle = 0.01241
    box = np.array([[0.40, -0.11, -1.70], [0.83, 0.215, -1.15]])
    rule = {"node": "^Object_11$", "box": box.tolist()}
    p, n, _, t, _, look = next(iter(taken(car, [rule])))
    front, sheet = Front(p[t[(p[t].mean(1) > (0.42, -0.075, -1.70)).all(1)]]), Sheet()
    x0, x1, y0, y1 = front.box
    # The housing's smooth face: a surface that rests on the foremost places.
    h, w = front.z.shape
    yy, xx = np.mgrid[0:h, 0:w]
    gx, gy = front.lo[0] + (xx + 0.5) * front.cell, front.lo[1] + (yy + 0.5) * front.cell
    u, v = (gx - x0) / (x1 - x0) * 2 - 1, (gy - y0) / (y1 - y0) * 2 - 1
    terms = np.stack([u ** i * v ** j for i in range(5) for j in range(5 - i)], -1)
    seen = front.deep > 0.004
    good = seen.copy()
    for _ in range(40):
        fit, *_ = np.linalg.lstsq(terms[good][::7], front.z[good][::7], rcond=None)
        good = seen & (front.z < terms @ fit + 0.002)
    face = terms @ fit
    q, _, _, c, _, _ = next(iter(taken(car, [{"node": "^Object_20$", "box": box.tolist()}])))
    cover = Front(q[c])
    label, count = ndi.label(ndi.binary_opening(np.where(seen, front.z - face, 0) > 0.0045, iterations=2))
    bowls, chamber = [], None
    for i in range(1, count + 1):
        mask = label == i
        area, a, b = mask.sum() * front.cell ** 2, np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
        if area > 35e-4 and mask.sum() / (np.ptp(a) + 1) / (np.ptp(b) + 1) > 0.6:
            bowls.append(ndi.binary_fill_holes(mask))
        elif area > 35e-4 and front.lo[1] + a.mean() * front.cell > 0.12:
            chamber = ndi.binary_fill_holes(mask)
    bowls.sort(key=lambda m: np.nonzero(m)[1].mean())
    if len(bowls) != 2 or chamber is None:
        raise SystemExit(f"clio: {len(bowls)} bowls and {'a' if chamber is not None else 'no'} chamber found in the lamp's housing")
    lamp, case, k, first, holes = Mesh(), Mesh(), 4.0, {}, []
    for name, mask, deep in (("inner", bowls[0], 0.050), ("outer", bowls[1], 0.055), ("chamber", chamber, 0.030)):
        hollow = Hollow(front, mask, face + 0.0004)
        at = tuple(hollow.middle)
        if name != "chamber":
            # A round bowl has a rim that lies nearly flat; the housing's face bends more, and the rim would run in waves.
            near = np.abs(hollow.deep) < 0.004
            flat, *_ = np.linalg.lstsq(np.c_[gx[near], gy[near], np.ones(near.sum())], face[near], rcond=None)
            flat = gx * flat[0] + gy * flat[1] + flat[2]
            hollow.z = np.maximum(flat + 0.3 * (face - flat), cover.ahead(gx, gy) + 0.004)
        first[name] = (at, x0, y1)
        planar = lambda x, y: np.stack([(x - x0 + 0.004) * 1000 * k, (y1 + 0.004 - y) * 1000 * k], -1) / SIZE
        turn = np.linspace(0, 2 * math.pi, 180, endpoint=False)
        reach = float(hollow.reach(at, turn, -0.0004).max())
        vertex = housing(lamp, hollow, at, reach * 1.02, deep, planar, around=120, behind=0.003, bulb=0.0001 if name == "chamber" else 0.0075, slanted=True, glass=False)
        holes.append(hollow)
        print(f"clio: {name}: {2000 * reach:.0f} mm across, {1000 * deep:.0f} mm deep")
        if name != "chamber":
            lit_by(lamp, at, vertex, 0.0062, 0.028, 0.011)
            # The bowl stands out of the housing as a black barrel where the housing falls back between the bowls.
            rim = np.c_[ring_at(hollow, at, turn, -0.0024)[:2]]
            rim = np.c_[rim, hollow.ahead(*rim.T) + 0.0022]
            along = unit(np.roll(rim, -1, 0) - np.roll(rim, 1, 0))
            out = unit(np.c_[along[:, 1], -along[:, 0], np.zeros(len(turn))])
            # As long as the housing lies behind it: a gap would show what is inside the wing.
            foot = np.max([front.ahead(*ring_at(hollow, at, turn, -d)[:2]) for d in (0.004, 0.007, 0.010)], axis=0) + 0.012
            foot = ndi.gaussian_filter1d(ndi.maximum_filter1d(np.clip(foot - rim[:, 2], 0.020, 0.110), 21, mode="wrap"), 4, mode="wrap")
            lay(case, np.stack([rim, rim + foot[:, None] * (0, 0, 1)]), np.stack([out] * 2), np.zeros((2, len(turn), 2)))
        else:
            end = float(hollow.reach(at, np.array([0.0]), 0.0)[0])
            side = (at[0] + end - 0.026, at[1] + 0.001)
            lathed(lamp, [(0.0085, 0.0), (0.0085, 0.010), (0.0076, 0.016), (0.0050, 0.0195), (0.0002, 0.0208)], (*side, float(front.read(face, *side)) + 0.027), "amber")
            amber = side
            # The bright line round the indicator, on the cover's inner side.
            fine = np.linspace(0, 2 * math.pi, 360, endpoint=False)
            line = [np.c_[ring_at(hollow, at, fine, d)[:2]] for d in (-0.0062, -0.0072)]
            line = [np.c_[q, cover.ahead(*q.T) + 0.0012] for q in line]
            lay(lamp, np.stack(line), np.tile((0.0, 0.0, -1.0), (2, len(fine), 1)), np.stack([plain("edge", np.linspace(0, 1, len(fine)), np.full(len(fine), f)) for f in (0.3, 0.7)]))
    draw_facets(sheet, k, first, amber, 1000 * (x1 - x0) + 8, 1000 * (y1 - y0) + 8)
    opaque = {1.0: lamp, -1.0: _shifted(lamp, -2 * middle)}
    black = {1.0: case, -1.0: _shifted(case, -2 * middle)}
    # What goes: the balls, and whatever of the housing would show through the new bowls.
    drop = [{"material": "^Phare$"}] + [r for s in (1.0, -1.0) for r in _through(car, "^Object_11$", box, holes, opaque[s], s, middle)]
    return sheet, opaque, {}, drop, (black, look)


def _shifted(mesh, x):
    p, n, uv, c, t = mesh.arrays()
    return Mesh().add(p + (x, 0, 0), n, uv, t, c)


def _through(car, node, box, holes, lamp, s, middle):
    """Drop rules for the triangles of a model's node that stand before the new bowls inside their openings: boxes that hold them and none that stays."""
    turned = box if s > 0 else np.array([[2 * middle - box[1][0], *box[0][1:]], [2 * middle - box[0][0], *box[1][1:]]])
    p, _, _, t, _, _ = next(iter(taken(car, [{"node": node, "box": turned.tolist()}])))
    # The lamp's mesh is a right one turned round for the left side.
    q = p if s > 0 else p * (-1, 1, 1)
    move = 0.0 if s > 0 else -2 * middle
    a, _, _, _, b = lamp.arrays()
    gone = np.zeros(len(t), bool)
    for hole in holes:
        h, w = hole.z.shape
        x, y = hole.lo[0] + move + (np.arange(w) + 0.5) * hole.cell, hole.lo[1] + (np.arange(h) + 0.5) * hole.cell
        inside = hole.deep > -0.0002
        bowl = np.full((h, w), np.inf)
        for _, i, j, z in _cells(a[b], x, y):
            bowl[i, j] = np.minimum(bowl[i, j], z)
        for m, i, j, z in _cells(q[t], x, y):
            gone[m] |= bool((inside[i, j] & (z < bowl[i, j] + 0.0010)).sum() > 0)
        # Nothing of the old hollow is of use behind the new bowl either.
        c = q[t].mean(1)
        gone |= (hole.read(hole.deep, c[:, 0] - move, c[:, 1]) > 0.002) & (c[:, 2] > hole.read(hole.z, c[:, 0] - move, c[:, 1]) + 0.004)
    c = p[t].mean(1)
    boxes = _boxes(c, gone)
    print(f"clio: {gone.sum()} of the housing's {len(t)} triangles on the {'right' if s > 0 else 'left'} make room for the bowls, {len(boxes)} boxes")
    return [{"node": node, "box": [[float(np.floor(v * 1e5 - 1) / 1e5) for v in lo], [float(np.ceil(v * 1e5 + 1) / 1e5) for v in hi]]} for lo, hi in boxes]


def _cells(tri, x, y):
    """Each triangle's places on a grid seen from ahead: (its number, rows, columns, how far ahead)."""
    for m, (a, b, c) in enumerate(tri):
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(area) < 1e-12:
            continue
        j0, j1 = np.searchsorted(x, [min(a[0], b[0], c[0]), max(a[0], b[0], c[0])])
        i0, i1 = np.searchsorted(y, [min(a[1], b[1], c[1]), max(a[1], b[1], c[1])])
        if j1 <= j0 or i1 <= i0:
            continue
        i, j = (g.ravel() for g in np.mgrid[i0:i1, j0:j1])
        u = ((x[j] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y[i] - a[1])) / area
        v = ((b[0] - a[0]) * (y[i] - a[1]) - (x[j] - a[0]) * (b[1] - a[1])) / area
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        if hit.any():
            yield m, i[hit], j[hit], a[2] + u[hit] * (b[2] - a[2]) + v[hit] * (c[2] - a[2])


def _boxes(points, wanted):
    """Few boxes that hold the wanted points and no others: a box with a stranger in it is cut where that leaves the fewest strangers."""
    todo, out = [np.flatnonzero(wanted)], []
    while todo:
        w = todo.pop()
        lo, hi = points[w].min(0), points[w].max(0)
        strange = np.flatnonzero(~wanted & ((points >= lo - 2e-5) & (points <= hi + 2e-5)).all(1))
        if not len(strange):
            out.append((lo, hi))
            continue
        if len(w) == 1:
            continue                                                   # a stranger in the very same place: both stay
        best = None
        for axis in range(3):
            order = w[np.argsort(points[w, axis])]
            for f in np.unique(np.linspace(1, len(order) - 1, 24).astype(int)):
                parts = order[:f], order[f:]
                left = sum(int(((points[strange] >= points[g].min(0) - 2e-5) & (points[strange] <= points[g].max(0) + 2e-5)).all(1).sum()) for g in parts)
                if best is None or left < best[0]:
                    best = (left, parts)
        todo.extend(best[1])
    return out


def draw_facets(sheet, k, first, amber, wide, tall):
    """The Clio's three reflectors, each a mosaic of small hollow mirrors; the bowls have a crescent of fine ribs on the side of the car's middle."""
    w, h = int(wide * k), int(tall * k)
    y, x = np.mgrid[0:h, 0:w] / k
    height, tint = np.zeros((h, w)), np.zeros((h, w))
    cut = (slice(0, h), slice(0, w))
    for name, ((cx, cy), x0, y1) in first.items():
        dx, dy = x - (cx - x0) * 1000 - 4, (y1 - cy) * 1000 + 4 - y
        if name == "chamber":
            row = np.floor(dy / 7.0)
            tiles = flute(dx + 4.5 * np.mod(row, 2) + 0.35 * dy, 9.0, 0.42) + flute(dy, 7.0, 0.38)
            here = (np.abs(dx) < 110) & (np.abs(dy) < 34) & (dy > -34)
            tint = np.where(here, np.exp(-((x - 4 - (amber[0] - x0) * 1000) / 24) ** 2 - ((dy - (amber[1] - cy) * 1000) / 24) ** 2), tint)
        else:
            R = 44.0 if name == "outer" else 36.0
            d = np.hypot(dx, dy)
            tiles = flute(dx + 6.0, 12.5, 0.26) + flute(dy + 3.0, 17.0, 0.20)
            ribs = flute(dy + 0.25 * dx, 2.4, 0.42)
            crescent = step(np.hypot(dx - 0.55 * R, dy), 1.02 * R, 1.03 * R)
            tiles = tiles * (1 - crescent) + ribs * crescent - 0.10 * np.exp(-((np.hypot(dx - 0.55 * R, dy) - 1.025 * R) / 0.5) ** 2)
            here = d < R * 1.75
            here &= np.abs(dy) < 50
        height = np.where(here, tiles, height)
    base = ALUMINIUM * (1 + 0.03 * sheet.cloud[cut])[..., None]
    base = mixed(base, base * np.array((0.95, 0.36, 0.045)), np.clip(tint * 0.95, 0, 1))
    sheet.put((0, 0), base, 0.085 + 0.02 * sheet.fine[cut], np.ones((h, w)), ndi.gaussian_filter(height, 0.6), k)


# --- the Testarossa -------------------------------------------------------------------------------------------------------------------------------------------------------
def flat12(car):
    """Two storeys in the bumper on either side: above a lamp beside the indicator, which stays the model's, below a wider one. The blocks' fronts become the glass; the sheets behind them go."""
    sheet, opaque, glass, k = Sheet(), {1.0: Mesh(), -1.0: Mesh()}, {1.0: Mesh(), -1.0: Mesh()}, 4.0
    rules, amber = [{"node": "^Object_42$", "material": "^GLP_Lens$"}, {"node": "^Object_7[13]$", "material": "^GLP_Glass$"}], 0.6105
    for s, p, n, uv, t, _ in pieces(car, rules[:1]):
        middle, face = p[t].mean(1), geometric(p, t)
        skin = (np.abs(face[:, 2]) > 0.35) & (middle[:, 2] < -2.17)
        for storey, mine, top in (("upper", skin & (middle[:, 1] > -0.1995), 400), ("lower", skin & (middle[:, 1] <= -0.1995), 0)):
            front = Front(p[t[mine]])
            some(glass[s], p, np.where(n[:, 2:] > 0, -n, n), np.zeros((len(p), 2)), t[mine])
            if storey == "upper":
                h, w = front.z.shape
                front = Hollow(front, (front.deep > 0) & (front.lo[0] + (np.arange(w) + 0.5) * front.cell < amber)[None], front.z)
            inside = np.nonzero(front.deep > 0)
            x0, x1 = (front.lo[0] + (v + 0.5) * front.cell for v in (inside[1].min(), inside[1].max()))
            y0, y1 = (front.lo[1] + (v + 0.5) * front.cell for v in (inside[0].min(), inside[0].max()))
            at = (x0 + (0.50 if storey == "upper" else 0.40) * (x1 - x0), 0.5 * (y0 + y1))
            planar = lambda x, y: np.stack([(x - x0 + 0.002) * 1000 * k, top + (y1 + 0.002 - y) * 1000 * k], -1) / SIZE
            vertex = housing(opaque[s], front, at, 0.082, 0.046, planar, around=160, slanted=True)
            lit_by(opaque[s], at, vertex, 0.0062, 0.028, 0.011)
            if s > 0:
                w, h = int((1000 * (x1 - x0) + 4) * k), int((1000 * (y1 - y0) + 4) * k)
                yy, xx = np.mgrid[0:h, 0:w] / k
                away = np.abs(xx - 1000 * (at[0] - x0) - 2)
                height = np.where(away < 46, flute(xx, 7.6, 0.28), flute(xx, 5.0, 0.24)) - 0.16 * np.exp(-((away - 46) / 0.45) ** 2)
                cut = (slice(top, top + h), slice(0, w))
                sheet.put((0, top), ALUMINIUM * (1 + 0.03 * sheet.cloud[cut])[..., None], 0.12 + 0.02 * sheet.fine[cut], np.ones((h, w)), height, k)
                print(f"flat12: {storey} lamp {1000 * (x1 - x0):.0f} x {1000 * (y1 - y0):.0f} mm, its bulb at {at[0]:.3f}, {at[1]:.3f}, the glass before it at {float(front.ahead(*at)):.3f}")
    return sheet, opaque, glass, rules


CARS = {"hothatch": hothatch, "clio": clio, "flat12": flat12}


def build(key, car, file):
    """The lamps in the file, and the rules that take the old ones away; nothing for a car that keeps its own."""
    if key not in CARS:
        return []
    sheet, opaque, glass, drop, *more = CARS[key](car)
    metal = file.material("CarHeadlamp", sheet.maps())
    mirror = lambda m: _turned_round(m)
    one = lambda sides: [m if s > 0 else mirror(m) for s, m in sides.items() if m.count]
    parts = [(m, metal) for m in one(opaque)]
    for sides, look in more:
        look = file.copied(look)
        parts += [(m, look) for m in one(sides)]
    file.node("Body_HeadLamps", file.mesh("Body_HeadLamps", parts))
    if any(m.count for m in glass.values()):
        lens = file.copied(LENS)
        file.node("Body_HeadGlass", file.mesh("Body_HeadGlass", [(m, lens) for m in one(glass)]))
    print(f"{key}: headlamps, {sum(len(m.arrays()[4]) for m in opaque.values())} triangles, glass {sum(len(m.arrays()[4]) for m in glass.values() if m.count)}")
    return drop


def _turned_round(mesh):
    out = Mesh()
    p, n, uv, c, t = mesh.arrays()
    return out.add(p * (-1, 1, 1), n * (-1, 1, 1), uv, t[:, ::-1], c)
