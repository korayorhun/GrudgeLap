"""Brings parts of a car's old model over into its new cabin: for the cars whose old cabin has good shapes and poor surfaces (cabin_estate.py, cabin_fleet.py). Runs inside Blender, on top of cabin_lib.

old = Old(car)            the old model near the driver, welded and cut into connected parts (numbered: the same model gives the same numbers)
old.part(12, 15)          a Geo of these parts (Blender's axes), one material, texture coordinates by the box map (metres)
thin(geo, 4000)           fewer triangles (Blender's collapse), for what is meshed finer than the eye can see
old.table("x.txt")        the parts' list: number, node, material, triangles, area, box
old.pictured(12)          these parts with the old model's own texture coordinates (for its atlas of legends)
right_way_round(old, places)   turns the parts that are inside out, as seen from places in the cabin
round_off(geo, 3)         a coarse model's facets made round: every triangle a curved patch of 3 x 3, its corners and sharp edges where they were
outer(geo, 500)           a trim's dark other side: without it the engine's sun falls through the trim wherever the body has a shut line"""
import math

import bpy
import numpy as np
from cabin_lib import Geo, _object, _weld, log, moved2, unit
from mathutils import Vector
from mathutils.bvhtree import BVHTree


class Old:
    def __init__(self, car, low=(-1.0, -2.4, -0.6), high=(1.0, 1.1, 1.0), whole=True):
        """whole: pieces of one material are joined across the old model's nodes (an exporter's cuts at 65 000 points)."""
        tri, node, mat, tops = car._old
        mid = tri.mean(1)
        pick = ((mid > low) & (mid < high)).all(1)
        tri, node, mat, tops = tri[pick], node[pick], mat[pick], tops[pick]
        P = tri.reshape(-1, 3)
        q = np.round(P / 2e-5).astype(np.int64)
        q -= q.min(0)
        code = (q[:, 0] << 42) ^ (q[:, 1] << 21) ^ q[:, 2]
        kin = np.unique(mat, return_inverse=True)[1] if whole else node
        _, first, inv = np.unique(np.stack([np.repeat(kin, 3), code], 1), axis=0, return_index=True, return_inverse=True)
        self.T, self.V = inv.reshape(-1, 3), P[first]
        label = np.arange(len(self.V))
        while True:
            m = label[self.T].min(1)
            new = label.copy()
            for k in range(3):
                np.minimum.at(new, self.T[:, k], m)
            new = new[new]
            if (new == label).all():
                break
            label = new
        _, first, self.comp = np.unique(label[self.T[:, 0]], return_index=True, return_inverse=True)
        n = len(first)
        names = np.array(car._names)
        self.node, self.mat = names[node[first]], mat[first].astype(str)
        self.low, self.high = np.full((n, 3), 9.0), np.full((n, 3), -9.0)
        np.minimum.at(self.low, self.comp, tri.min(1))
        np.maximum.at(self.high, self.comp, tri.max(1))
        self.count = np.bincount(self.comp)
        self.area = np.bincount(self.comp, np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2)
        self.used = np.zeros(n, bool)

    def table(self, path):
        with open(path, "w") as f:
            for c in np.lexsort((-self.count, self.node)):
                f.write(f"{c:5} {self.node[c][:34]:34} {self.mat[c][:18]:18} {self.count[c]:7} tri {self.area[c] * 1e4:8.1f} cm2  {np.round(self.low[c], 3).tolist()} .. {np.round(self.high[c], 3).tolist()}\n")

    def find(self, node=None, low=None, high=None, material=None, least=0):
        """The numbers of the parts of a node (its whole name) whose boxes lie within low .. high."""
        ok = self.count >= least
        if node is not None:
            ok &= np.isin(self.node, [node] if isinstance(node, str) else node)
        if material is not None:
            ok &= self.mat == material
        if low is not None:
            ok &= ((self.low >= np.array(low) - 1e-4) & (self.high <= np.array(high) + 1e-4)).all(1)
        return np.flatnonzero(ok).tolist()

    def part(self, *numbers, mat="C_Plastic", where=None):
        """These parts as one Geo, bare: texture coordinates by the box map. where: a function of the triangles' middles (n, 3) -> bool, to take only a piece."""
        numbers = [int(n) for k in numbers for n in np.atleast_1d(k)]
        self.used[numbers] = True
        t = self.T[np.isin(self.comp, numbers)]
        if where is not None:
            t = t[where(self.V[t].mean(1))]
        used, t = np.unique(t, return_inverse=True)
        return Geo(self.V[used], t.reshape(-1, 3), mat=mat)


def thin(g, target, planar=False):
    """At most `target` triangles, by collapsing the edges that show least. One material; the texture coordinates are lost (map it again)."""
    if len(g.T) <= target:
        return g
    w = _weld(g.P, 1e-5)
    first = np.unique(w, return_index=True)[1]
    T = w[g.T]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    ob = _object("Thin", g.P[first], T)
    ob.data.validate()
    m = ob.modifiers.new("d", "DECIMATE")
    m.ratio, m.use_collapse_triangulate = target / max(len(T), 1), True
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = e.to_mesh()
    me.calc_loop_triangles()
    P, T = np.empty(len(me.vertices) * 3), np.empty(len(me.loop_triangles) * 3, np.int64)
    me.vertices.foreach_get("co", P)
    me.loop_triangles.foreach_get("vertices", T)
    e.to_mesh_clear()
    bpy.data.objects.remove(ob)
    return Geo(P.reshape(-1, 3), T.reshape(-1, 3), mat=g.names[0])


def mapped(g, f):
    """Texture coordinates by a function of (points, the triangle's normal, its middle) for the three corners of every triangle: f(P (m, 3, 3), N (m, 3), M (m, 3)) -> (m, 3, 2) in metres.
    Points where neighbours disagree are there twice."""
    P = g.P[g.T]
    N = unit(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]))
    uv = np.asarray(f(P, N, P.mean(1)), float)
    key = np.c_[g.T.ravel(), np.round(uv.reshape(-1, 2) / 2e-6).astype(np.int64)]
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    v = g.T.ravel()[first]
    return Geo(g.P[v], inv.reshape(-1, 3), uv.reshape(-1, 2)[first], C=g.C[v], A=g.A[v], M=g.M, names=g.names)


def flat_map(g, right=(1, 0, 0), up=(0, 0, 1), turn=0.0):
    """Thrown on from one side: u along right, v along up."""
    r, u = np.asarray(right, float), np.asarray(up, float)
    return g.like(UV=moved2(np.stack([g.P @ r, g.P @ u], 1), turn=turn))


def smooth_box(g, turn=0.0, rounds=6, least=0.0):
    """The box map, but the side a triangle belongs to is asked of its smoothed neighbourhood: fewer and straighter changes of side on lumpy parts. least: a triangle that turns its edge to that
    side (its own normal has less than this share of it) takes its own side: a narrow wall between two floors would wear streaks otherwise."""
    w = _weld(g.P, 1e-5)
    T = w[g.T]
    fn = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
    n = w.max() + 1
    for _ in range(rounds):
        vn = np.zeros((n, 3))
        for k in range(3):
            np.add.at(vn, T[:, k], fn)
        fn = unit(vn[T].sum(1)) * np.linalg.norm(fn, axis=1, keepdims=True)
    axis = np.abs(unit(fn)).argmax(1)
    if least > 0:
        own = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
        edge = np.abs(unit(own))[np.arange(len(own)), axis] < least
        axis[edge], fn[edge] = np.abs(own[edge]).argmax(1), own[edge]
    s = np.sign(fn[np.arange(len(fn)), axis])
    def f(P, N, M):
        x, y, z = P[..., 0], P[..., 1], P[..., 2]
        s_ = s[:, None]
        a = axis[:, None]
        u = np.where(a == 0, y * s_, np.where(a == 1, -x * s_, x))
        v = np.where(a == 2, y * s_, z)
        c, d = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        return np.stack([c * u + d * v, -d * u + c * v], -1)
    return mapped(g, f)


def parts_by(g, *tests):
    """Cuts a Geo by functions of the triangles' (middles, normals) -> bool: one Geo a test (the first that is true takes the triangle) and one of the rest."""
    P = g.P[g.T]
    N = unit(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]))
    M, left, out = P.mean(1), np.ones(len(g.T), bool), []
    for test in tests:
        hit = left & test(M, N)
        out.append(pick(g, hit))
        left &= ~hit
    return [*out, pick(g, left)]


def pick(g, mask):
    used, t = np.unique(g.T[mask], return_inverse=True)
    return Geo(g.P[used], t.reshape(-1, 3), g.UV[used], C=g.C[used], A=g.A[used], M=g.M[mask], names=g.names)


def two_sided(g, thick=0.0012):
    """A thin sheet seen from both sides: the same skin again, `thick` behind it, facing the other way."""
    _, corner, N = g.normals(60)
    n = np.zeros((len(g.P), 3))
    np.add.at(n, g.T.ravel(), N[corner.ravel()])
    return g + g.like(P=g.P - unit(n) * thick).flip()


def outer(g, tris, deep=0.004, mat="C_Small"):
    """A trim's other side, looking out, `deep` behind it: the engine's sun passes through faces that look away from it, so a trim that only looks into the cabin lets thin lines of sun in through the
    body's shut lines and the windows' slots. Where the simpler copy would come through the trim (and spoil its occlusion), it goes deeper."""
    t = thin(g, tris)
    _, corner, N = t.normals(60)
    n = np.zeros((len(t.P), 3))
    np.add.at(n, t.T.ravel(), N[corner.ravel()])
    A, B, C = (g.P[g.T[:, k]] for k in range(3))
    look = unit(np.cross(B - A, C - A))
    few = np.random.default_rng(3).permutation(len(g.T))[:5000]
    o, w = ((A + B + C) / 3 + look * 3e-4)[few], look[few]
    first = BVHTree.FromPolygons(g.P.tolist(), g.T.tolist())
    for _ in range(7):
        P = t.P - unit(n) * deep
        tree = BVHTree.FromPolygons(P.tolist(), t.T.tolist())
        through = 0
        for a, b in zip(o, w):
            d = tree.ray_cast(Vector(a), Vector(b), 0.02)[3]
            through += d is not None and (first.ray_cast(Vector(a), Vector(b), d)[0] is None)
        if through <= 0.001 * len(o):
            break
        deep *= 1.4
    log(f"outer side of {g.names[:2]}: {len(t.T)} triangles, {deep * 1000:.1f} mm behind, {through} of {len(o)} places come through")
    return flat_map(t.like(P=P).flip(), (0, 1, 0)).of(mat)


def said(old, least=30.0):
    """Which parts of the old model (over `least` cm2) nobody has taken yet."""
    for c in np.flatnonzero(~old.used & (old.area * 1e4 > least)):
        log(f"  not taken: {c} {old.node[c]} {old.mat[c]} {old.count[c]} triangles, {old.area[c] * 1e4:.0f} cm2")


def pictured(car, old, *numbers, mat="C_Plastic"):
    """These parts of the old model with its own texture coordinates (0 to 1 on its pictures)."""
    if not hasattr(old, "uv"):
        from cabin_lib import MODELS
        from prepare_car_model import load, subtree, world_matrices
        from prepare_model_car import read_accessor
        doc, blob = load(f"{MODELS}/{car.key}.glb")
        worlds, parents = world_matrices(doc)
        names = [n.get("name", "") for n in doc["nodes"]]
        root, all_ = names.index("CarModel"), []
        for i in subtree(doc, root):                                       # the same walk as cabin_lib.Cabin's, so that the triangles come in its order
            n, up, chain = doc["nodes"][i], i, [names[i]]
            while parents.get(up) is not None and parents[up] != root:
                up = parents[up]
                chain.append(names[up])
            if "mesh" not in n or names[up] in ("Eye", "Dials", "Mirror", "MirrorHung") or any(c.startswith("Wheel") and c[5:].isdigit() for c in chain):
                continue
            for p in doc["meshes"][n["mesh"]]["primitives"]:
                count = doc["accessors"][p["attributes"]["POSITION"]]["count"]
                t = read_accessor(doc, blob, p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(count).reshape(-1, 3)
                uv = read_accessor(doc, blob, p["attributes"]["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in p["attributes"] else np.zeros((count, 2))
                all_.append(uv[t])
        tri = car._old[0]
        mid = tri.mean(1)
        old.uv = np.concatenate(all_)[((mid > (-1.0, -2.4, -0.6)) & (mid < (1.0, 1.1, 1.0))).all(1)]
        assert len(old.uv) == len(old.T)
        # Parts that were turned since have their corners the other way round.
        old.uv[np.isin(old.comp, getattr(old, "turned", []))] = old.uv[np.isin(old.comp, getattr(old, "turned", []))][:, ::-1]
    numbers = [int(n) for k in numbers for n in np.atleast_1d(k)]
    old.used[numbers] = True
    hit = np.isin(old.comp, numbers)
    v, uv = old.T[hit].ravel(), old.uv[hit].reshape(-1, 2)
    key = np.c_[v, np.round(uv * 1e6).astype(np.int64)]
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return Geo(old.V[v[first]], inv.reshape(-1, 3), uv[first], mat=mat)


def right_way_round(old, places, rays=5000, skip=("GLP_Paint", "GLP_Glass")):
    """Parts of an old model that are inside out (it was drawn from both sides): rays from places in the cabin tell of each part which side is looked at; the wrong ones are turned."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    keep = ~np.isin(old.mat, skip)[old.comp]
    T, comp = old.T[keep], old.comp[keep]
    tree = BVHTree.FromPolygons(old.V.tolist(), T.tolist())
    k = np.arange(rays) + 0.5
    z, a = 1 - 2 * k / rays, k * 2.399963
    ways = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1).tolist()
    front, back = np.zeros(len(old.count)), np.zeros(len(old.count))
    for o in places:
        for w in ways:
            p, n, i, _ = tree.ray_cast(Vector(o), Vector(w))
            if i is not None:
                (front if n.dot(Vector(w)) < 0 else back)[comp[i]] += 1
    seen = front + back
    old.turned = np.flatnonzero((back > front) & (seen > 0))
    hit = np.isin(old.comp, old.turned)
    old.T[hit] = old.T[hit][:, ::-1]
    log("inside out in the old model, turned:", old.turned.tolist())
    log("both ways round:", [(int(c), round(float(min(front[c], back[c]) / seen[c]), 2)) for c in np.flatnonzero(seen > 40) if 0.04 < min(front[c], back[c]) / seen[c]])
    return front, back


def round_off(g, k=3, angle=40.0):
    """A coarse model's facets made round (curved PN triangles, k x k each): the points stay, the skin between them bulges as the normals say. Where faces meet at more than `angle` the edge
    stays sharp and runs in a smooth curve through its points; open borders keep to the skin."""
    if k < 2 or not len(g.T):
        return g
    pick, T, N = g.normals(angle)
    P, UV, C, A = g.P[pick], g.UV[pick], g.C[pick], g.A[pick]
    w = _weld(g.P, 1e-5)[pick]
    m = len(T)
    a, b = T, T[:, [1, 2, 0]]                                             # the three edges of a triangle: from corner e to corner e + 1
    wa, wb = w[a], w[b]
    Na, Nb = N[a], N[b]
    code = (np.minimum(wa, wb) * (w.max() + 1) + np.maximum(wa, wb)).ravel()
    order = np.argsort(code, kind="stable")
    ids, first, count = np.unique(code[order], return_index=True, return_counts=True)
    fa, fb = Na.reshape(-1, 3), Nb.reshape(-1, 3)
    oa, ob, way = fa.copy(), fb.copy(), np.zeros(3 * m, int)              # the neighbour's normals at this edge's two ends
    two = first[count == 2]
    i, j = order[two], order[two + 1]
    same = wa.ravel()[i] == wa.ravel()[j]                                 # both run the same way (a sheet turned over): their ends match as they are
    for p, q in ((i, j), (j, i)):
        oa[p] = np.where(same[:, None], fa[q], fb[q])
        ob[p] = np.where(same[:, None], fb[q], fa[q])
    many = np.isin(code, ids[count > 2])
    Pa, Pb = P[a].reshape(-1, 3), P[b].reshape(-1, 3)
    def handle(p, q, n, o):
        d = q - p
        soft = p + (d - (d * n).sum(1, keepdims=True) * n) / 3
        t = np.cross(n, o)
        s = np.linalg.norm(t, axis=1, keepdims=True)
        t = t / np.maximum(s, 1e-9)
        hard = p + t * (d * t).sum(1, keepdims=True) / 3
        out = np.where(s > 0.03, hard, soft)
        # A handle that leaves the edge by more than 35 degrees belongs to a bad normal: straight there.
        away = np.linalg.norm(out - p - d / 3, axis=1) > 0.23 * np.linalg.norm(d, axis=1)
        out[away | many] = (p + d / 3)[away | many]
        return out
    near_a = handle(Pa, Pb, fa, oa).reshape(m, 3, 3)
    near_b = handle(Pb, Pa, fb, ob).reshape(m, 3, 3)
    p0, p1, p2 = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    b210, b120, b021, b012, b102, b201 = near_a[:, 0], near_b[:, 0], near_a[:, 1], near_b[:, 1], near_a[:, 2], near_b[:, 2]
    E, V = (b210 + b120 + b021 + b012 + b102 + b201) / 6, (p0 + p1 + p2) / 3
    b111 = E + (E - V) / 2
    grid = [(i, j) for i in range(k + 1) for j in range(k + 1 - i)]
    at = {ij: n for n, ij in enumerate(grid)}
    tri = [(at[i, j], at[i + 1, j], at[i, j + 1]) for i in range(k) for j in range(k - i)] + [(at[i + 1, j], at[i + 1, j + 1], at[i, j + 1]) for i in range(k - 1) for j in range(k - 1 - i)]
    v, w_ = np.array(grid, float).T / k
    u = 1 - v - w_
    B = [u ** 3, v ** 3, w_ ** 3, 3 * u * u * v, 3 * u * v * v, 3 * v * v * w_, 3 * v * w_ * w_, 3 * u * w_ * w_, 3 * u * u * w_, 6 * u * v * w_]
    X = sum(b_[None, :, None] * q[:, None] for b_, q in zip(B, (p0, p1, p2, b210, b120, b021, b012, b102, b201, b111)))
    mix = lambda Z: u[None, :, None] * Z[T[:, 0]][:, None] + v[None, :, None] * Z[T[:, 1]][:, None] + w_[None, :, None] * Z[T[:, 2]][:, None]
    n = len(grid)
    T2 = (np.array(tri)[None] + (np.arange(m) * n)[:, None, None]).reshape(-1, 3)
    return Geo(np.round(X.reshape(-1, 3), 7), T2, mix(UV).reshape(-1, 2), C=mix(C).reshape(-1, 3), A=mix(A).reshape(-1, 2), M=np.repeat(g.M, k * k), names=g.names)


def border(old, c):
    """The longest open border of an old part, as points in the car, in order (the first is not repeated)."""
    t = old.T[old.comp == c]
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    _, i, n = np.unique(np.sort(e, 1), axis=0, return_index=True, return_counts=True)
    b = dict(e[i[n == 1]].tolist())
    best = []
    while b:
        a, q = b.popitem()
        line = [a]
        while q != a and q in b:
            line.append(q)
            q = b.pop(q)
        best = max(best, line, key=len)
    return old.V[best]


def lip(P, over, out, high, toward, mat="C_Rubber", step=0.010):
    """A lip round the inner side of a window whose glass ends at the closed line P: `over` the glass, `out` over its border, `high`; toward: a point inside the cabin."""
    from cabin_lib import rounded, spline, sweep
    P = spline(P, step, True)
    mid = P.mean(0)
    n = np.linalg.svd(P - mid, full_matrices=False)[2][2]
    n = n if n @ (np.asarray(toward, float) - mid) > 0 else -n
    s = rounded([(-over, 0.0), (out, 0.0), (out, high * 0.45), (out * 0.4, high), (-over * 0.72, high * 0.8), (-over, high * 0.4)], high * 0.2, True, 3)
    s = s if np.cross(P[1] - P[0], n) @ (mid - P[0]) < 0 else (s * (-1, 1))[::-1]
    return sweep(P + n * 0.0015, s, up=n, closed=True, mat=mat)
