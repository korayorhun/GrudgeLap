"""The upright window behind the seats of a mid-engined car, for car_outside.py (0.94): the Testarossa's.

Its model has a pane there of thirty flat strips with ends bent back beside the buttresses, and nothing that holds it: from behind it could not be told from an open hole, and seen from the side,
flat along its middle and square on its bent ends, it stood in the cabin as a light sheet. Here the opening gets a pane in one smooth bend and the black rubber between it and the paint.

The rubber begins under the paint's own border, which is found on the model as the closed line of edges that belong to one face alone, and ends WIDE inside that border as one sees it from
behind. Beside the buttresses, whose front edges stand up to ten centimetres behind the pane, it is a black cheek that closes the way between them; the pane ends under it, so its bent ends are
gone. The pane is GLP_GlassRear (build_scene.py, rear_glass_material): darker than the other windows, and without a reflection where it is seen flat."""
import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import splev, splprep
from scipy.spatial import Delaunay, cKDTree

WIDE = 0.019          # metres of black between the paint and the glass, seen from behind
UNDER = 0.008         # the glass goes on this far under the rubber
PROUD = 0.012         # so far before the pane the rubber leaves a sheet of paint that runs on past it (the roof's lip, the lid's edge)
AROUND = 260          # corners along the rubber
GLASS = {"name": "GLP_GlassRear", "alphaMode": "BLEND", "doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": [0.4, 0.45, 0.45, 0.35], "metallicFactor": 0.0, "roughnessFactor": 0.05}}


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def border(tri, low, high):
    """The longest closed line of edges that only one of the faces has, within the box: its corners in turn, and for each the way from the edge into its face and that face's normal."""
    # Faces from farther round too: where the box cut them away their neighbours' edges would look like borders.
    tri = tri[((tri > low - 0.3) & (tri < high + 0.3)).all(2).any(1)]
    corner = np.unique(np.round(tri.reshape(-1, 3) * 2e4).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
    place = np.zeros((corner.max() + 1, 3))
    place[corner.ravel()] = tri.reshape(-1, 3)
    edges = np.concatenate([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]])
    face = np.tile(np.arange(len(corner)), 3)
    _, first, count = np.unique(np.sort(edges, 1), axis=0, return_index=True, return_counts=True)
    single = first[count == 1]
    single = single[((place[edges[single]] > low) & (place[edges[single]] < high)).all((1, 2))]
    follows = {}
    for k in single:
        follows.setdefault(int(edges[k, 0]), []).append(int(k))
    best, used = [], set()
    for k in single:
        line = []
        k = int(k)
        while k not in used:
            used.add(k)
            line.append(k)
            onward = [q for q in follows.get(int(edges[k, 1]), []) if q not in used]
            if not onward:
                break
            k = onward[0]
        if len(line) > 8 and edges[line[-1], 1] == edges[line[0], 0] and len(line) > len(best):
            best = line
    if not best:
        raise SystemExit("no closed border of the paint round the window")
    a, b, middle = place[edges[best, 0]], place[edges[best, 1]], tri[face[best]].mean(1)
    normal = unit(np.cross(tri[face[best], 1] - tri[face[best], 0], tri[face[best], 2] - tri[face[best], 0]))
    along = unit(b - a)
    inward = middle - a
    inward = unit(inward - (inward * along).sum(1, keepdims=True) * along)
    return a, b, inward, normal


class Plan:
    """The pane seen from above: one smooth line through the model's own corners, the same to both sides, a little hollow in its middle where the model's is ruled flat."""

    def __init__(self, corners, hollow=0.005):
        q = np.unique(np.round(corners[:, [0, 2]], 3), axis=0)
        q = np.concatenate([q, q * (-1, 1)])
        q = q[np.argsort(q[:, 0])]
        x = np.linspace(-q[:, 0].max(), q[:, 0].max(), 241)
        z = np.interp(x, q[:, 0], q[:, 1])
        z = z - hollow * np.clip(1 - (x / 0.42) ** 2, 0, 1) ** 1.5
        self.way = splprep([x, z], s=len(x) * 0.0006 ** 2, k=3)[0]
        u = np.linspace(0, 1, 4001)
        self.x, self.z = splev(u, self.way)
        dx, dz = splev(u, self.way, der=1)
        self.n = unit(np.stack([-np.asarray(dz), np.zeros(len(u)), np.asarray(dx)], 1))
        self.tree = cKDTree(np.c_[self.x, self.z])

    def at(self, x):
        """The pane's height along the car and its normal over x."""
        return np.interp(x, self.x, self.z), unit(np.stack([np.interp(x, self.x, self.n[:, k]) for k in range(3)], -1))

    def before(self, p):
        """How far each point stands before the pane, as seen from behind."""
        i = self.tree.query(p[:, [0, 2]])[1]
        return ((p - np.c_[self.x[i], p[:, 1], self.z[i]]) * self.n[i]).sum(1)


def closed(line, count):
    """A closed line of points at even steps."""
    ends = np.r_[line, line[:1]]
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(ends, axis=0), axis=1))]
    t = np.linspace(0, along[-1], count, endpoint=False)
    return np.stack([np.interp(t, along, ends[:, k]) for k in range(line.shape[1])], 1)


def build(car, pane):
    """(the glass, the rubber), each (corners, normals, triangles), the rubber with its corners' places along and across it in metres. pane: the rule that picks the model's own (it leaves the car)."""
    old = car.tri[car.pick(**pane)].reshape(-1, 3)
    plan = Plan(old)
    low, high = old.min(0) - (0.004, 0.005, 0.035), old.max(0) + (0.004, 0.010, 0.060)
    a, b, inward, normal = border(car.tri[car.pick(material="^GLP_Paint")], low, high)
    # Along each edge of the paint: where the rubber leaves it. A sheet that ends before the pane lets it out at its edge, 5 mm on its hidden side; one that runs on past the pane, where it stands PROUD
    # before that.
    f = np.linspace(0, 1, 12, endpoint=False)
    edge = np.concatenate([a[:, None] * (1 - f)[:, None] + b[:, None] * f[:, None]]).reshape(-1, 3)
    into, facing = np.repeat(inward, len(f), 0), np.repeat(normal, len(f), 0)
    leans = (into * plan.n[plan.tree.query(edge[:, [0, 2]])[1]]).sum(1)
    reach = np.where(leans > 0.35, np.clip((PROUD - plan.before(edge)) / np.maximum(leans, 0.35), 0.005, 0.06), 0.005)
    seat = edge + into * reach[:, None]
    seat = np.stack([ndi.gaussian_filter1d(q, 2.0, mode="wrap") for q in closed(seat, 4 * AROUND).T], 1)
    hidden = closed(np.concatenate([edge + into * reach[:, None] - facing * 0.0015]), 4 * AROUND)
    # Both lines by their turn about the opening's middle, as seen from behind.
    middle = np.array((0.0, (seat[:, 1].max() + seat[:, 1].min()) / 2))
    turn = lambda p: np.arctan2(p[:, 1] - middle[1], p[:, 0] - middle[0])
    line = closed(seat, AROUND)
    angle = np.unwrap(turn(line))
    if angle[-1] < angle[0]:
        line, angle = line[::-1], angle[::-1]
    around = np.r_[angle, angle[0] + 2 * np.pi]
    # Inwards from the border as seen from behind: along the ray to the middle up to the place that is as far from the border as wanted.
    tree = cKDTree(closed(seat[:, :2], 6000))
    way = np.stack([np.cos(angle), np.sin(angle)], 1)
    far = np.linalg.norm(line[:, :2] - middle, axis=1)

    def inside(wide):
        r = far[:, None] - np.linspace(0, 0.12, 481)[None]
        p = middle + way[:, None] * r[..., None]
        d = tree.query(p.reshape(-1, 2))[0].reshape(r.shape)
        k = np.argmax(d >= wide, axis=1)
        out = ndi.gaussian_filter1d(r[np.arange(len(r)), k], 1.2, mode="wrap")
        return middle + way * out[:, None]
    foot = inside(WIDE)
    z, up = plan.at(foot[:, 0])
    foot = np.c_[foot, z]
    # The hidden border at the same turns.
    order = np.argsort(np.mod(turn(hidden), 2 * np.pi))
    s = np.mod(turn(hidden), 2 * np.pi)[order]
    top = np.stack([np.interp(np.mod(angle, 2 * np.pi), np.r_[s[-1] - 2 * np.pi, s, s[0] + 2 * np.pi], np.r_[hidden[order[-1], k], hidden[order, k], hidden[order[0], k]]) for k in range(3)], 1)
    # From the paint to the glass in a soft swell, and at its foot a lip two millimetres thick.
    crest = (top + foot) / 2 + up * 0.007
    rows = [(1 - t) ** 2 * top + 2 * t * (1 - t) * crest + t * t * (foot + up * 0.0022) for t in np.linspace(0, 1, 7)] + [foot + up * 0.0002 + unit(np.c_[middle - foot[:, :2], np.zeros(len(foot))]) * 0.0012]
    rows = np.stack(rows)
    e1, e2 = np.gradient(rows, axis=0), (np.roll(rows, -1, 1) - np.roll(rows, 1, 1)) / 2
    slope = unit(np.cross(e2, e1))
    slope = np.where((slope * up).sum(-1, keepdims=True) < 0, -slope, slope)
    m, n = rows.shape[:2]
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n), indexing="ij")
    q, e = (i * n + j).ravel(), (i * n + (j + 1) % n).ravel()
    t = np.concatenate([np.stack([q, e, e + n], 1), np.stack([q, e + n, q + n], 1)])
    p, w = rows.reshape(-1, 3), slope.reshape(-1, 3)
    wrong = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * w[t].sum(1)).sum(1) < 0
    t[wrong] = t[wrong][:, ::-1]
    # Its back too, which the driver sees over the shoulder and the road through the side windows.
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(foot, axis=0), axis=1))]
    across = np.concatenate([np.zeros((1, n)), np.cumsum(np.linalg.norm(np.diff(rows, axis=0), axis=2), axis=0)])
    places = np.stack([np.broadcast_to(along, (m, n)), across], -1).reshape(-1, 2)
    rubber = np.concatenate([p, p - w * 0.0006]), np.concatenate([w, -w]), np.concatenate([t, t[:, ::-1] + len(p)]), np.concatenate([places, places])
    # The glass: corners every centimetre and a half with the bend's own normals.
    rim = closed(inside(WIDE - UNDER), 200)
    gx, gy = np.meshgrid(np.arange(-0.5, 0.501, 0.0125), np.arange(low[1], high[1], 0.025))
    grid = np.c_[gx.ravel(), gy.ravel()]
    shape = cKDTree(rim)
    radius = lambda v: np.interp(np.mod(np.arctan2(v[:, 1] - middle[1], v[:, 0] - middle[0]), 2 * np.pi), *(lambda g: (np.r_[g[0][-1] - 2 * np.pi, g[0], g[0][0] + 2 * np.pi], np.r_[g[1][-1], g[1], g[1][0]]))(
        (lambda k: (np.mod(np.arctan2(rim[:, 1] - middle[1], rim[:, 0] - middle[0]), 2 * np.pi)[k], np.linalg.norm(rim - middle, axis=1)[k]))(np.argsort(np.mod(np.arctan2(rim[:, 1] - middle[1], rim[:, 0] - middle[0]), 2 * np.pi)))))
    grid = grid[(np.linalg.norm(grid - middle, axis=1) < radius(grid) - 0.004) & (shape.query(grid)[0] > 0.005)]
    flat = np.concatenate([rim, grid])
    t = Delaunay(flat).simplices
    centre = flat[t].mean(1)
    t = t[np.linalg.norm(centre - middle, axis=1) < radius(centre) + 1e-6]
    z, up = plan.at(flat[:, 0])
    p = np.c_[flat, z]
    wrong = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * up[t].sum(1)).sum(1) < 0
    t[wrong] = t[wrong][:, ::-1]
    glass = p, up, t
    area = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1).sum() / 2
    size = lambda v: f"{1000 * np.ptp(v[:, 0]):.0f} x {1000 * np.ptp(v[:, 1]):.0f} mm"
    print(f"  the window behind the seats: glass {size(p)}, {area:.3f} m2, {len(t)} triangles, z {p[:, 2].min():.3f} to {p[:, 2].max():.3f}; the paint's border {size(seat)}, the rubber's foot {size(foot)}, {len(rubber[2])} triangles")
    return glass, rubber
