"""Shared geometry tools of the "rural" package (fences, poles, railway, hay, fields, small farm things). Pure numpy: no Blender.

Axes are glTF's: metres, x east, y up, z south; a part's own frame is the one its maker script states. A Mesh collects vertices per
material (positions, normals, UVs in tiles, vertex colours) and is written as one .glb whose materials point at the shared textures
in Import/World/Rural/textures. COLOR_0 multiplies the base colour (linear, 1 = unchanged) except in W_Rural_Plants, where it
carries the plants' channels (see PLANTS in rural_textures.py)."""
import json
import os
import struct

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Rural"))
TEX = os.path.join(ROOT, "textures")
TAU = 2 * np.pi

# Every material of the package: its texture set (None: plain factors), the size in metres one UV unit covers, and the factors.
# The texture sets are made by rural_textures.py: <set>_col.jpg (sRGB), <set>_nrm.jpg (OpenGL), <set>_orm.jpg (AO, roughness, metal).
MATERIALS = {
    "W_Rural_Wood": dict(set="wood", tile=(1.0, 2.0)),          # split, round and sawn weathered timber, grain along v
    "W_Rural_Bark": dict(set="bark", tile=(0.6, 0.6)),
    "W_Rural_Rust": dict(set="rust", tile=(0.6, 0.6)),
    "W_Rural_Barb": dict(set="rust", tile=(0.6, 0.6)),          # barbed wire: the same, but it ends where it is thinner than a pixel (built.py, SURFACES)
    "W_Rural_Paint": dict(set="paint", tile=(1.6, 1.6)),        # neutral painted, galvanised or plastic surface: its colour is the vertex colour
    "W_Rural_Wire": dict(set="paint", tile=(1.6, 1.6)),         # the power line's conductors: the same, kept from being drawn thinner than a pixel (shaders/wire.hlsl)
    "W_Rural_Steel": dict(set="steel", tile=(0.4, 0.4)),        # worn bright steel (metal): rail head, wheel treads
    "W_Rural_Stone": dict(set="stone", tile=(0.7, 0.7)),
    "W_Rural_Soil": dict(set="soil", tile=(2.0, 2.0)),
    "W_Rural_Glaze": dict(set=None, rough=0.12),                # porcelain and glass of the insulators, lenses
    "W_Rural_Glass": dict(set=None, rough=0.05),                # window panes, opaque: dark, sharp reflections
    "W_Rural_Reflector": dict(set="reflector", tile=(0.05, 0.05)),
    "W_Rural_Sign": dict(set="sign", tile=(1.0, 1.0)),          # the atlas of what has to be read
    "W_Rural_Plants": dict(set="plants", plants=True),
    # Scans with their own unwrapped textures (rural_scans.py).
    "W_Rural_RockA": dict(set="rock_a"), "W_Rural_RockB": dict(set="rock_b"), "W_Rural_RockC": dict(set="rock_c"), "W_Rural_RockD": dict(set="rock_d"), "W_Rural_RockS": dict(set="rock_s"),
    "W_Rural_Tyre": dict(set="tyre"), "W_Rural_Rim": dict(set="rim"),
}


# ---- numbers ---------------------------------------------------------------------------------------------------------------

def lin(colour):
    """Linear RGB of an sRGB colour: '#rrggbb' or three numbers 0..1."""
    if isinstance(colour, str):
        colour = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = np.asarray(colour, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = np.asarray(t, float)
    a, b = np.asarray(a, float), np.asarray(b, float)
    if t.ndim and max(a.ndim, b.ndim) and (a.shape != t.shape or b.shape != t.shape) and t.shape[-1] != 1:
        t = t[..., None]
    return a + (b - a) * t


def unit(v, axis=-1):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=axis, keepdims=True), 1e-12)


def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.uint32) * np.uint32(374761393) + iy.astype(np.uint32) * np.uint32(668265263)
         + iz.astype(np.uint32) * np.uint32(3266489917) + np.uint32((seed * 2654435761) & 0xffffffff))
    h ^= h >> np.uint32(15)
    h *= np.uint32(2246822519)
    h ^= h >> np.uint32(13)
    h *= np.uint32(3266489917)
    h ^= h >> np.uint32(16)
    return h.astype(np.float32) / np.float32(4294967295.0)


def noise(p, freq=1.0, seed=0, octaves=1, gain=0.5, period=None):
    """Value noise of points (n, 1..3), about -1..1. freq: a number or one per axis (cells per metre). period: metres per axis after
    which it repeats (freq * period must be whole)."""
    p = np.atleast_2d(np.asarray(p, float))
    if p.shape[1] < 3:
        p = np.concatenate([p, np.zeros((len(p), 3 - p.shape[1]))], 1)
    f = np.ones(3) * freq if np.ndim(freq) == 0 else np.concatenate([np.asarray(freq, float), np.zeros(3 - len(freq))])
    out, amp, total = np.zeros(len(p), np.float32), 1.0, 0.0
    old = np.seterr(over="ignore")
    for o in range(octaves):
        q = p * f * 2 ** o + (0 if period is not None else 17.31 * (o + 1))
        i = np.floor(q).astype(np.int64)
        t = (q - i).astype(np.float32)
        t = t * t * t * (t * (t * 6 - 15) + 10)
        value = np.zeros(len(p), np.float32)
        for cx in (0, 1):
            for cy in (0, 1):
                for cz in (0, 1):
                    c = i + (cx, cy, cz)
                    if period is not None:
                        for k, length in enumerate(period):
                            if length:
                                c[:, k] %= int(round(f[k] * 2 ** o * length))
                    w = (t[:, 0] if cx else 1 - t[:, 0]) * (t[:, 1] if cy else 1 - t[:, 1]) * (t[:, 2] if cz else 1 - t[:, 2])
                    value += w * _hash(c[:, 0], c[:, 1], c[:, 2], seed + 101 * o)
        out += amp * (2 * value - 1)
        total += amp
        amp *= gain
    np.seterr(**old)
    return out / total * 1.6


def curve(points, count=None, step=None):
    """Points along a Catmull-Rom curve through `points`, evenly spaced."""
    p = np.asarray(points, float)
    q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    t = np.linspace(0, 1, 24, endpoint=False)[:, None]
    fine = []
    for a, b, c, d in zip(q[:-3], q[1:-2], q[2:-1], q[3:]):
        fine.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    fine = np.concatenate(fine + [p[-1:]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))])
    n = count or max(2, int(np.ceil(s[-1] / step)) + 1)
    u = np.linspace(0, s[-1], n)
    return np.stack([np.interp(u, s, fine[:, k]) for k in range(3)], 1)


def frames(path, up=(0, 1, 0)):
    """Tangent, side and up of every point of a path, carried along without twisting."""
    path = np.asarray(path, float)
    t = unit(np.gradient(path, axis=0))
    up = np.asarray(up, float)
    if abs(t[0] @ unit(up)) > 0.98:
        up = np.array([1.0, 0, 0]) if abs(t[0][0]) < 0.9 else np.array([0, 0, 1.0])
    side = np.zeros_like(path)
    s = unit(np.cross(t[0], up))
    for i in range(len(path)):
        s = unit(s - t[i] * (s @ t[i]))
        side[i] = s
    return t, side, np.cross(side, t)


# ---- the mesh --------------------------------------------------------------------------------------------------------------

def grid_faces(rows, cols, wrap=False, flip=False):
    """Triangles of a rows x cols grid of vertices (row-major); wrap closes the columns."""
    c = cols if wrap else cols - 1
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(c), indexing="ij")
    a = (i * cols + j).ravel()
    b = (i * cols + (j + 1) % cols).ravel()
    d = a + cols
    e = b + cols
    f = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, d], 1)])
    return f[:, ::-1] if flip else f


def normals_of(p, f):
    """Smooth normals, each face weighted by its area."""
    p = np.asarray(p, float)
    n = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    out = np.zeros_like(p)
    for k in range(3):
        for a in range(3):
            out[:, a] += np.bincount(f[:, k], n[:, a], len(p))
    return unit(out)


class Mesh:
    """Triangles by material. Every block added holds P, N, UV, C (RGBA linear), F and, for the plants, UV1."""

    def __init__(self, name="mesh"):
        self.name = name
        self.blocks = []

    def add(self, material, p, f, n=None, uv=None, c=1.0, uv1=None, tag=""):
        p = np.asarray(p, float).reshape(-1, 3)
        f = np.asarray(f, np.int64).reshape(-1, 3)
        if len(f) == 0:
            return self
        n = normals_of(p, f) if n is None else np.broadcast_to(np.asarray(n, float), p.shape)
        uv = np.zeros((len(p), 2)) if uv is None else np.asarray(uv, float)
        c = np.asarray(c, float)
        if c.ndim == 0:
            c = np.full((len(p), 3), float(c))
        if c.ndim == 1:
            c = np.broadcast_to(c, (len(p), len(c)))
        if c.shape[1] == 3:
            c = np.concatenate([c, np.ones((len(p), 1))], 1)
        self.blocks.append(dict(m=material, p=p, f=f, n=np.array(n), uv=uv, c=np.array(c), uv1=uv1, tag=tag))
        return self

    def merge(self, other, matrix=None, tint=None):
        """Adds another mesh, moved by a 4 x 4 matrix (or a translation) and multiplied by a tint."""
        for b in other.blocks:
            b = dict(b)
            if matrix is not None:
                matrix = np.asarray(matrix, float)
                if matrix.shape == (3,):
                    b["p"] = b["p"] + matrix
                else:
                    r = matrix[:3, :3]
                    b["p"] = b["p"] @ r.T + matrix[:3, 3]
                    b["n"] = unit(b["n"] @ np.linalg.inv(r))
                    if np.linalg.det(r) < 0:
                        b["f"] = b["f"][:, ::-1]
            if tint is not None and not MATERIALS[b["m"]].get("plants"):
                c = b["c"].copy()
                c[:, :3] *= tint
                b["c"] = c
            self.blocks.append(b)
        return self

    def moved(self, matrix, tint=None):
        return Mesh(self.name).merge(self, matrix, tint)

    @property
    def triangles(self):
        return sum(len(b["f"]) for b in self.blocks)

    @property
    def vertices(self):
        return sum(len(b["p"]) for b in self.blocks)

    def points(self):
        return np.concatenate([b["p"] for b in self.blocks])

    def bounds(self):
        p = self.points()
        return p.min(0), p.max(0)

    def each(self, function, materials=None):
        """Runs function(block) over the blocks (of some materials) and returns self: the painters use it."""
        for b in self.blocks:
            if materials is None or b["m"] in materials:
                function(b)
        return self

    # -- ambient occlusion
    def bake_ao(self, cell=0.015, reach=0.5, rays=20, strength=0.8, floor=0.3, ground=True, seed=1, apply=True, only=None, limit=60_000_000):
        """How open every vertex is, by cones marched through a voxel copy of the mesh; multiplied into the colours (into alpha for
        the plants). ground: everything below y = 0 is solid."""
        lo, hi = self.bounds()
        if ground:
            lo[1] = min(lo[1], 0) if lo[1] > -cell * 4 else -cell * 4
        lo = lo - cell * 3
        hi = hi + cell * 3
        while np.prod(np.ceil((hi - lo) / cell)) > limit:
            cell *= 1.25
        size = (np.ceil((hi - lo) / cell).astype(int) + 7) // 8 * 8
        solid = np.zeros(size, np.float32)
        rng = np.random.default_rng(seed)
        for b in self.blocks:
            a, e1, e2 = b["p"][b["f"][:, 0]], None, None
            e1, e2 = b["p"][b["f"][:, 1]] - a, b["p"][b["f"][:, 2]] - a
            area = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
            count = np.maximum(1, np.ceil(area / cell ** 2 * 2.5)).astype(int)
            for s in range(0, len(a), 200000):
                k = np.repeat(np.arange(s, min(s + 200000, len(a))), count[s:s + 200000])
                r = rng.random((len(k), 2), np.float32)
                over = r.sum(1) > 1
                r[over] = 1 - r[over]
                q = ((a[k] + e1[k] * r[:, :1] + e2[k] * r[:, 1:] - lo) / cell).astype(int)
                q = np.clip(q, 0, size - 1)
                solid[q[:, 0], q[:, 1], q[:, 2]] = 1
        if ground:
            solid[:, :max(0, int((0 - lo[1]) / cell)), :] = 1
        mips = [solid]
        while min(mips[-1].shape) >= 4 and len(mips) < 6:
            m = mips[-1]
            m = m[:m.shape[0] // 2 * 2, :m.shape[1] // 2 * 2, :m.shape[2] // 2 * 2]
            mips.append(m.reshape(m.shape[0] // 2, 2, m.shape[1] // 2, 2, m.shape[2] // 2, 2).mean((1, 3, 5)))
        # Directions spread evenly over the sphere; for each vertex those above its surface count by their cosine.
        k = np.arange(rays * 2) + 0.5
        phi, y = np.pi * (1 + 5 ** 0.5) * k, 1 - k / rays
        dirs = np.stack([np.cos(phi) * np.sqrt(1 - y * y), y, np.sin(phi) * np.sqrt(1 - y * y)], 1).astype(np.float32)
        steps = [1.6]
        while steps[-1] * cell < reach:
            steps.append(steps[-1] * 1.45)
        for b in self.blocks:
            if only is not None and b["m"] not in only:
                continue
            p, n = ((b["p"] - lo) / cell).astype(np.float32), b["n"].astype(np.float32)
            open_ = np.zeros(len(p), np.float32)
            weight = np.zeros(len(p), np.float32)
            start = p + n * 1.2
            for d in dirs:
                cos = np.clip(n @ d, 0, None)
                w = np.flatnonzero(cos > 0.05)
                if len(w) == 0:
                    continue
                through = np.ones(len(w), np.float32)
                for s in steps:
                    level = min(len(mips) - 1, max(0, int(round(np.log2(max(1.0, s * 0.55))))))
                    m = mips[level]
                    q = ((start[w] + d * s) / 2 ** level).astype(np.int32)
                    inside = ((q >= 0) & (q < m.shape)).all(1)
                    hit = np.zeros(len(w), np.float32)
                    qi = q[inside]
                    hit[inside] = np.minimum(1, m[qi[:, 0], qi[:, 1], qi[:, 2]] * 2 ** level)
                    through *= 1 - hit * (1 - (s * cell / reach) ** 2 if s * cell < reach else 0)
                open_[w] += cos[w] * through
                weight[w] += cos[w]
            ao = open_ / np.maximum(weight, 1e-6)
            b["ao"] = ao
            if apply:
                value = np.clip(1 - strength * (1 - ao), floor, 1)
                if MATERIALS[b["m"]].get("plants"):
                    b["c"][:, 3] *= value
                else:
                    b["c"][:, :3] *= value[:, None]
        return self


# ---- shapes ----------------------------------------------------------------------------------------------------------------

def tube(mesh, material, path, radius, sides=8, c=1.0, up=(0, 1, 0), caps=True, tile=None, u0=0.0, v0=0.0, squash=None, tag=""):
    """A round bar along a path. radius: number or one per point. UVs in tiles of the material."""
    path = np.asarray(path, float)
    m = len(path)
    r = np.broadcast_to(np.asarray(radius, float), (m,))
    _, side, upv = frames(path, up)
    a = np.linspace(0, TAU, sides + 1)
    ca, sa = np.cos(a), np.sin(a)
    if squash is not None:
        sa = sa * squash
    ring = side[:, None] * ca[None, :, None] + upv[:, None] * sa[None, :, None]
    p = path[:, None] + ring * r[:, None, None]
    n = unit(ring)
    tu, tv = tile or MATERIALS[material].get("tile", (1, 1))
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    uv = np.stack(np.broadcast_arrays(u0 + (a / TAU * TAU * r.mean() / tu)[None], v0 + (s / tv)[:, None]), -1)
    colour = np.asarray(c, float)
    if colour.ndim == 2 and len(colour) == m:
        colour = np.repeat(colour, sides + 1, 0)
    mesh.add(material, p.reshape(-1, 3), grid_faces(m, sides + 1, flip=True), n.reshape(-1, 3), uv.reshape(-1, 2), colour, tag=tag)
    if caps:
        for i, sign in ((0, -1), (m - 1, 1)):
            t = unit(path[1] - path[0]) if i == 0 else unit(path[-1] - path[-2])
            q = np.concatenate([path[i:i + 1], p[i, :-1]])
            k = np.arange(sides)
            f = np.stack([np.zeros(sides, int), 1 + k, 1 + (k + 1) % sides], 1)
            if sign > 0:
                f = f[:, ::-1]
            cc = colour if colour.ndim < 2 else np.broadcast_to(colour[i * (sides + 1)], (len(q), colour.shape[1]))
            mesh.add(material, q, f, np.broadcast_to(t * sign, q.shape), (q[:, :2] / tu) + u0, cc, tag=tag)
    return mesh


def loft(mesh, material, sections, c=1.0, uv=None, close=True, caps=True, hard=None, tile=None, flip=False, tag=""):
    """A skin over rings of points (rows, points, 3). hard: indices of the ring's corners that stay sharp (their vertices are
    doubled). caps close the ends (star-shaped rings only)."""
    s = np.asarray(sections, float)
    rows, k = s.shape[:2]
    idx = []
    corner = set(range(k)) if hard == "all" else set(hard or ())
    runs, run = [], []
    order = list(range(k)) + ([0] if close else [])
    for pos, i in enumerate(order):
        run.append(i)
        if i in corner and pos not in (0, len(order) - 1):
            runs.append(run)
            run = [i]
    runs.append(run)
    if close and not corner:
        runs = [order]
    tu, tv = tile or MATERIALS[material].get("tile", (1, 1))
    around = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.concatenate([s, s[:, :1]], 1), axis=1), axis=2).mean(0))])
    centre = s.mean(1)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(centre, axis=0), axis=1))])
    colour = np.asarray(c, float)
    done = 0
    for run in runs:
        p = s[:, run]
        f = grid_faces(rows, len(run), flip=flip)
        n = normals_of(p.reshape(-1, 3), f)
        if close and not corner:
            # The seam's two columns share their normal.
            q = n.reshape(rows, len(run), 3)
            q[:, 0] = q[:, -1] = unit(q[:, 0] + q[:, -1])
            n = q.reshape(-1, 3)
        uu = around[done:done + len(run)]
        done += len(run) - 1
        t = np.stack(np.broadcast_arrays((uu / tu)[None], (along / tv)[:, None]), -1).reshape(-1, 2) if uv is None else np.asarray(uv)[:, run].reshape(-1, 2)
        cc = colour[:, run].reshape(-1, colour.shape[-1]) if colour.ndim == 3 else colour
        mesh.add(material, p.reshape(-1, 3), f, n, t, cc, tag=tag)
    if caps:
        for i, sign in ((0, -1), (rows - 1, 1)):
            ring = s[i]
            mid = ring.mean(0)
            q = np.concatenate([mid[None], ring])
            j = np.arange(k)
            f = np.stack([np.zeros(k, int), 1 + j, 1 + (j + 1) % k], 1)
            if (sign < 0) != flip:
                f = f[:, ::-1]
            nn = unit(np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]]).sum(0))
            ax, bx = np.argsort(np.abs(nn))[:2]
            cc = colour if colour.ndim < 3 else np.concatenate([colour[i].mean(0)[None], colour[i]])
            mesh.add(material, q, f, np.broadcast_to(nn, q.shape), np.stack([q[:, ax] / tu, q[:, bx] / tv], 1), cc, tag=tag)
    return mesh


def lathe(mesh, material, profile, sides=24, origin=(0, 0, 0), axis=(0, 1, 0), c=1.0, hard=(), tile=None, tag="", arc=TAU, start=0.0):
    """A turned shape: profile points (radius, height) from bottom to top along the axis. hard: profile points with a sharp edge."""
    prof = np.asarray(profile, float)
    t = unit(axis)
    s = unit(np.cross(t, (0, 0, 1) if abs(t[2]) < 0.9 else (1, 0, 0)))
    u = np.cross(s, t)
    a = start + np.linspace(0, arc, sides + 1)
    ring = s[None] * np.cos(a)[:, None] + u[None] * np.sin(a)[:, None]
    tu, tv = tile or MATERIALS[material].get("tile", (1, 1))
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    cuts = [0] + sorted(h for h in hard if 0 < h < len(prof) - 1) + [len(prof) - 1]
    colour = np.asarray(c, float)
    for a0, a1 in zip(cuts[:-1], cuts[1:]):
        pr = prof[a0:a1 + 1]
        d = np.gradient(pr, axis=0) if len(pr) > 1 else np.array([[0, 1.0]])
        nn = unit(np.stack([d[:, 1], -d[:, 0]], 1))
        p = np.asarray(origin, float) + pr[:, None, 1:2] * t + pr[:, None, 0:1] * ring[None]
        n = nn[:, None, 0:1] * ring[None] + nn[:, None, 1:2] * t
        rm = max(prof[:, 0].max(), 1e-3)
        uv = np.stack(np.broadcast_arrays((a * rm / tu)[None], (length[a0:a1 + 1] / tv)[:, None]), -1)
        cc = np.repeat(colour[a0:a1 + 1], sides + 1, 0) if colour.ndim == 2 and len(colour) == len(prof) else colour
        mesh.add(material, p.reshape(-1, 3), grid_faces(len(pr), sides + 1, flip=True), unit(n.reshape(-1, 3)), uv.reshape(-1, 2), cc, tag=tag)
    return mesh


def box(mesh, material, size, at=(0, 0, 0), bevel=0.004, c=1.0, matrix=None, cells=None, tile=None, u0=0.0, v0=0.0, grain=None, tag=""):
    """A box with rounded edges, centred at `at`; matrix (3 x 3, columns = its axes) turns it. cells: vertices about every so many
    metres on the faces (for vertex colours). grain: the axis (0..2) that runs along v; else each face maps its own two axes."""
    size = np.asarray(size, float)
    h = size / 2
    b = min(bevel, h.min() * 0.95)
    rot = np.eye(3) if matrix is None else np.asarray(matrix, float)
    tu, tv = tile or MATERIALS[material].get("tile", (1, 1))
    ps, ns, fs, uvs, base = [], [], [], [], 0
    for ax in range(3):
        i, j = [k for k in range(3) if k != ax]
        for sign in (-1, 1):
            def line(k):
                inner = h[k] - b
                n = 1 if not cells else max(1, int(round(2 * inner / cells)))
                mid = np.linspace(-inner, inner, n + 1)
                return np.concatenate([[-h[k]], mid, [h[k]]]) if b > 0 else mid
            a, d = line(i), line(j)
            A, D = np.meshgrid(a, d, indexing="ij")
            p = np.zeros(A.shape + (3,))
            p[..., i], p[..., j], p[..., ax] = A, D, sign * h[ax]
            # The faces' rims are pulled onto the rounded edge, the way a chamfer with smooth normals does.
            q = np.clip(p, -(h - b), h - b)
            if b > 0:
                e = p - q
                rim = (np.abs(e) > 1e-9).sum(-1) > 1
                p = np.where(rim[..., None], q + unit(e) * b, p)
                n = unit(np.where(rim[..., None], e, 0) + np.eye(3)[ax] * sign * np.where(rim, 1e-9, 1)[..., None])
            else:
                n = np.broadcast_to(np.eye(3)[ax] * sign, p.shape)
            f = grid_faces(len(a), len(d), flip=(sign > 0) == (ax == 1))
            if grain is None or grain == ax:
                uv = np.stack([p[..., i] / tu, p[..., j] / tv], -1)
            else:
                o = [k for k in (i, j) if k != grain][0]
                uv = np.stack([p[..., o] / tu, p[..., grain] / tv], -1)
            ps.append(p.reshape(-1, 3)); ns.append(n.reshape(-1, 3)); uvs.append(uv.reshape(-1, 2) + (u0, v0)); fs.append(f + base)
            base += p.shape[0] * p.shape[1]
    p = np.concatenate(ps) @ rot.T + np.asarray(at, float)
    n = np.concatenate(ns) @ rot.T
    f = np.concatenate(fs)
    # Wind every face outwards whatever the axis order gave.
    out = np.einsum("ij,ij->i", np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), n[f].sum(1))
    f = np.where((out < 0)[:, None], f[:, ::-1], f)
    return mesh.add(material, p, f, n, np.concatenate(uvs), c, tag=tag)


def rotation(axis, degrees):
    a = np.radians(degrees)
    x, y, z = unit(axis)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def matrix(r=None, t=(0, 0, 0), s=1.0):
    m = np.eye(4)
    m[:3, :3] = (np.eye(3) if r is None else np.asarray(r)) * s
    m[:3, 3] = t
    return m


def bolt(mesh, at, normal, size=0.02, kind="hex", material="W_Rural_Rust", c=1.0, washer=True):
    """A bolt head (hex or square) with its washer, or a nail's head, on a surface."""
    n = unit(normal)
    at = np.asarray(at, float)
    if kind == "nail":
        return lathe(mesh, material, [(size * 0.5, -0.004), (size * 0.5, size * 0.12), (size * 0.3, size * 0.25), (0.0005, size * 0.3)], 7, at, n, c)
    if washer:
        lathe(mesh, material, [(size * 1.0, -0.003), (size * 1.0, 0.003), (0.0005, 0.0035)], 12, at, n, c, hard=(1,))
    k = 6 if kind == "hex" else 4
    lathe(mesh, material, [(size * 0.58, 0), (size * 0.58, size * 0.55), (size * 0.5, size * 0.65), (0.0005, size * 0.68)], k, at, n, np.asarray(c) * 0.95, hard=(1, 2))
    return mesh


# ---- sheet metal and castings -------------------------------------------------------------------------------------------------

def rounded(points, radius, steps=4):
    """A closed outline with its corners rounded: points (x, y) or (x, y, own radius)."""
    p = [np.asarray(q, float) for q in points]
    out = []
    for i, q in enumerate(p):
        r = q[2] if len(q) > 2 else radius
        a, b = p[i - 1][:2] - q[:2], p[(i + 1) % len(p)][:2] - q[:2]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        a, b = a / la, b / lb
        half = 0.5 * np.arccos(np.clip(a @ b, -1, 1))
        cut_ = min(r / np.tan(half), 0.45 * la, 0.45 * lb) if 0.02 < half < np.pi / 2 - 0.02 else 0
        if cut_ < 1e-5:
            out.append(q[:2])
            continue
        for t in np.linspace(0, 1, steps + 1):
            u, w = q[:2] + a * cut_ * (1 - t), q[:2] + b * cut_ * t
            out.append(u * (1 - t) + w * t)
    return np.array(out)


def _inside(points, loops):
    """Even-odd: which points lie within the loops."""
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    count = np.zeros(len(points), int)
    for q in loops:
        a, b = q, np.roll(q, -1, 0)
        over = (a[:, 1] > y) != (b[:, 1] > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
        count += (over & (x < at)).sum(1)
    return count % 2 == 1


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _area(q):
    return 0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])


def fill(loops, step=0.03, inner=None):
    """Triangles over an outline with holes: (points, faces, resampled loops). inner: spacing of points inside (for vertex colours)."""
    from scipy.spatial import Delaunay
    want = abs(_area(loops[0])) - sum(abs(_area(q)) for q in loops[1:])
    for _ in range(6):
        fine = []
        for q in loops:
            seg = []
            for a, b in zip(q, np.roll(q, -1, 0)):
                n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
                seg.append(a + (b - a) * (np.arange(n) / n)[:, None])
            fine.append(np.concatenate(seg))
        p = np.concatenate(fine)
        if inner:
            lo, hi = p.min(0), p.max(0)
            g = np.stack(np.meshgrid(np.arange(lo[0], hi[0], inner), np.arange(lo[1], hi[1], inner), indexing="ij"), -1).reshape(-1, 2)
            g = g[_inside(g, loops)]
            if len(g):
                from scipy.spatial import cKDTree
                g = g[cKDTree(p).query(g)[0] > inner * 0.45]
                p = np.concatenate([p, g])
        t = Delaunay(p).simplices
        a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
        s = _cross(b - a, c - a)
        t = np.where((s < 0)[:, None], t[:, ::-1], t)
        t = t[(np.abs(s) > 1e-12) & _inside((a + b + c) / 3, loops)]
        got = 0.5 * np.abs(_cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])).sum()
        if abs(got - want) < 0.01 * want:
            break
        step *= 0.5
    return p, t, fine


def extrude(mesh, material, outline, z0, z1, holes=(), frame=None, at=(0, 0, 0), bevel=0.003, c=1.0, step=0.05, inner=None, back=True, tile=None, tag=""):
    """A plate: an outline in its own x, y (counter-clockwise or not) from z0 to z1, its front edge (z1) broken by a bevel. frame: 3 x 3,
    columns = where the plate's x, y and z point. Side faces meet smoothly where the outline turns gently."""
    outline = np.asarray(outline, float)
    loops = [outline if _area(outline) > 0 else outline[::-1]] + [(np.asarray(h, float) if _area(np.asarray(h, float)) < 0 else np.asarray(h, float)[::-1]) for h in holes]
    m = np.eye(3) if frame is None else np.asarray(frame, float)
    tu, tv = tile or MATERIALS[material].get("tile", (1, 1))
    at = np.asarray(at, float)
    mirrored = np.linalg.det(m) < 0
    put = lambda q, z: np.concatenate([q, np.broadcast_to(np.asarray(z, float).reshape(-1, 1), (len(q), 1))], 1) @ m.T + at
    rims, small = [], []
    for q in loops:
        n = [q[0]]
        for a in q[1:]:
            if np.linalg.norm(a - n[-1]) > 1e-6:
                n.append(a)
        q = np.array(n if np.linalg.norm(n[0] - n[-1]) > 1e-6 else n[:-1])
        d = unit(np.roll(q, -1, 0) - q)
        out = np.stack([d[:, 1], -d[:, 0]], 1)                      # outwards of the material, one per side
        before = np.roll(out, 1, 0)
        cos = (out * before).sum(1)
        miter = (out + before) / np.maximum(1 + cos, 0.35)[:, None]
        rims.append((q, out, before, cos, miter))
        small.append(q - miter * bevel)
    p, f, _ = fill(small, step, inner)
    faces = lambda x: x[:, ::-1] if mirrored else x
    uv = lambda q: q / (tu, tv)
    mesh.add(material, put(p, z1), faces(f), m[:, 2], uv(p), c, tag=tag)
    if back:
        q, g, _ = fill([r[0] for r in rims], step, inner)
        mesh.add(material, put(q, z0), faces(g[:, ::-1]), -m[:, 2], uv(q), c, tag=tag)
    for (q, out, before, cos, miter), s in zip(rims, small):
        k = len(q)
        soft = unit(out + before)
        after_soft, after_cos = np.roll(soft, -1, 0), np.roll(cos, -1)
        n0 = np.where((cos > 0.82)[:, None], soft, out)
        n1 = np.where((after_cos > 0.82)[:, None], after_soft, out)
        e, t = np.roll(q, -1, 0), np.roll(s, -1, 0)
        run = np.concatenate([[0], np.cumsum(np.linalg.norm(e - q, axis=1))])
        for a0, a1, b0, b1, za, zb, tilt in ((q, e, q, e, z0, z1 - bevel, 0.0), (q, e, s, t, z1 - bevel, z1, 1.0)):
            if zb - za < 1e-6:
                continue
            v = np.stack([put(a0, za), put(a1, za), put(b1, zb), put(b0, zb)], 1).reshape(-1, 3)
            nn = [np.concatenate([w, np.full((k, 1), tilt)], 1) @ m.T for w in (n0, n1, n1, n0)]
            i = np.arange(k)[:, None] * 4
            g = np.concatenate([i + [0, 1, 2], i + [0, 2, 3]])
            w = np.stack([np.stack([run[:-1], np.full(k, za)], 1), np.stack([run[1:], np.full(k, za)], 1), np.stack([run[1:], np.full(k, zb)], 1), np.stack([run[:-1], np.full(k, zb)], 1)], 1).reshape(-1, 2)
            mesh.add(material, v, faces(g), unit(np.stack(nn, 1).reshape(-1, 3)), w / (tu, tv), c, tag=tag)
    return mesh


def rivets(mesh, at, normal, size=0.02, c=1.0, material="W_Rural_Paint", height=0.42, sides=6, tag="rivet"):
    """Many rivet heads: small domes, size = their diameter."""
    at = np.asarray(at, float).reshape(-1, 3)
    n = len(at)
    if n == 0:
        return mesh
    nn = unit(np.broadcast_to(np.asarray(normal, float), at.shape))
    s = unit(np.cross(nn, np.where(np.abs(nn[:, 1:2]) < 0.9, [[0, 1.0, 0]], [[1.0, 0, 0]])))
    u = np.cross(nn, s)
    a = np.arange(sides) / sides * TAU
    r = size / 2
    rings = [(1.0, -0.05, 0.0), (0.72, 0.68, 0.72)]
    ps, ns = [], []
    for rad, h, tilt in rings:
        d = s[:, None] * np.cos(a)[None, :, None] + u[:, None] * np.sin(a)[None, :, None]
        ps.append(at[:, None] + d * r * rad + nn[:, None] * (size * height * h))
        ns.append(unit(d * (1 - 0.6 * tilt) + nn[:, None] * (0.35 + tilt)))
    ps.append(at[:, None] + nn[:, None] * size * height); ns.append(nn[:, None])
    p, q = np.concatenate(ps, 1), np.concatenate(ns, 1)
    i = np.arange(sides); j = (i + 1) % sides
    f = np.concatenate([np.stack([i, j, sides + j], 1), np.stack([i, sides + j, sides + i], 1), np.stack([sides + i, sides + j, np.full(sides, 2 * sides)], 1)])
    k = 2 * sides + 1
    f = (f[None] + (np.arange(n) * k)[:, None, None]).reshape(-1, 3)
    # Outwards, whichever way the frame turned.
    p = p.reshape(-1, 3); q = q.reshape(-1, 3)
    t = np.cross(p[f[0, 1]] - p[f[0, 0]], p[f[0, 2]] - p[f[0, 0]])
    if t @ q[f[0]].sum(0) < 0:
        f = f[:, ::-1]
    c = np.asarray(c, float)
    if c.ndim == 2:
        c = np.repeat(c, k, 0)
    return mesh.add(material, p, f, q, p[:, [2, 1]] / MATERIALS[material].get("tile", (1, 1)), c, tag=tag)


def sheet(mesh, material, us, vs, place, c=1.0, tag="", outward=None, tile=None):
    """A skin over a grid: place(U, V) gives the points (…, 3) of the grid lines us x vs; UVs follow u, v in metres. outward: a direction
    the front has to face (a vector, or a function of the points)."""
    U, V = np.meshgrid(us, vs, indexing="ij")
    p = np.asarray(place(U, V), float).reshape(-1, 3)
    f = grid_faces(len(us), len(vs))
    n = normals_of(p, f)
    if outward is not None:
        o = outward(p) if callable(outward) else np.broadcast_to(np.asarray(outward, float), p.shape)
        if (n * o).sum() < 0:
            f, n = f[:, ::-1], -n
    tu, tv = tile or MATERIALS[material].get("tile", (1, 1))
    colour = c(p) if callable(c) else c
    return mesh.add(material, p, f, n, np.stack([U.ravel() / tu, V.ravel() / tv], 1), colour, tag=tag)


def grid_line(a, b, step, *others):
    """Grid positions from a to b about `step` apart that also hit every one of `others`."""
    keep = sorted({float(a), float(b)} | {float(x) for o in others for x in np.ravel(o) if a < x < b})
    out = [np.linspace(p, q, max(2, int(np.ceil((q - p) / step)) + 1))[:-1] for p, q in zip(keep[:-1], keep[1:]) if q - p > 1e-6]
    return np.concatenate(out + [[b]])


# ---- timber ----------------------------------------------------------------------------------------------------------------

def log(mesh, path, r0, r1, rng, sides=22, step=0.03, checks=2, knots=1.0, tone=(1, 1, 1), bark=0.0, flat=None, ends=("saw", "saw"),
        streak=0.25, ground=None, spiral=0.0, lumps=0.05, material="W_Rural_Wood", tag="log", check_depth=0.45, check_width=0.010, end_tone=None):
    """A round (or split) weathered timber along `path` from radius r0 to r1.

    checks: drying cracks that run with the grain, cut into the surface. knots: how knobbly. bark: share of the surface that still
    carries bark (its own material, a raised shell). flat: (angle, share) of a split face, its distance from the axis as a share of
    the radius. ends: "saw" (flat, end grain), "chop" (axe-pointed), "broken" (splinters) or "none". ground: y below which it is
    stained by the earth. tone: the timber's colour, a multiplier of the scan."""
    path = curve(path, step=step)
    m = len(path)
    t, side, up = frames(path)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    length = s[-1]
    seed = int(rng.integers(1 << 30))
    # The columns: evenly round, and five close together at every check.
    cols = [(a, 0.0, 0.0, -1) for a in np.linspace(0, TAU, sides, endpoint=False)]
    cracks = []
    for k in range(checks):
        a = rng.uniform(0, TAU) if flat is None else flat[0] + np.pi + rng.uniform(-1.6, 1.6)
        span = rng.uniform(0.35, 1.0) * length
        mid = rng.uniform(0.15, 0.85) * length
        cracks.append((a % TAU, mid - span / 2, mid + span / 2, rng.uniform(0.6, 1.3) * check_width, rng.uniform(0.6, 1.2) * check_depth, k))
        cols = [c for c in cols if abs((c[0] - a + np.pi) % TAU - np.pi) > TAU / sides * 0.55]
        cols += [(a, o, d, k) for o, d in ((-1.6, 0.0), (-0.75, 0.05), (0.0, 1.0), (0.75, 0.05), (1.6, 0.0))]
    angle0 = np.array([c[0] for c in cols])
    offset = np.array([c[1] for c in cols])
    depth = np.array([c[2] for c in cols])
    owner = np.array([c[3] for c in cols])
    order = np.argsort(angle0 + offset * 1e-3)
    angle0, offset, depth, owner = angle0[order], offset[order], depth[order], owner[order]
    k = len(angle0)
    r = r0 + (r1 - r0) * (s / length)
    angle = np.broadcast_to(angle0, (m, k)).copy()
    dig = np.zeros((m, k))
    for a, lo, hi, width, deep, q in cracks:
        w = owner == q
        fade = smooth(lo, lo + 0.18 * (hi - lo), s) * (1 - smooth(hi - 0.18 * (hi - lo), hi, s))
        fade = fade * (0.75 + 0.35 * noise(np.stack([s, np.full(m, q * 7.7)], 1), 6, seed + 3, 2))
        fade = np.clip(fade, 0.02, 1.3)
        wander = 0.35 * noise(np.stack([s, np.full(m, q * 3.1)], 1), 2.3, seed + 5, 3) * TAU / sides
        angle[:, w] += offset[w][None] * (width * fade / r)[:, None] * 0.5 + wander[:, None]
        dig[:, w] += depth[w][None] * np.minimum(deep * r, 0.045)[:, None] * fade[:, None]
    turned = angle + (spiral * s)[:, None]
    ring = np.cos(angle)[..., None] * side[:, None] + np.sin(angle)[..., None] * up[:, None]
    where = np.stack([np.cos(turned) * 1.0, np.broadcast_to(s[:, None], (m, k)), np.sin(turned)], -1).reshape(-1, 3)
    shape = noise(where, (1.1, 1.3, 1.1), seed, 2).reshape(m, k) * lumps + noise(where, (4.5, 1.6, 4.5), seed + 1, 2).reshape(m, k) * 0.02
    radius = r[:, None] * (1 + shape)
    hump = np.zeros((m, k))
    dark = np.zeros((m, k))
    if knots > 0:
        at = 0.1
        while at < length - 0.05:
            whorl = rng.uniform(0, TAU)
            for _ in range(int(rng.integers(1, 4))):
                if rng.random() < 0.8:
                    a, z0 = whorl + rng.uniform(0, TAU), at + rng.normal(0, 0.03)
                    size = rng.uniform(0.012, 0.022)
                    da = ((turned - a + np.pi) % TAU - np.pi) * r[:, None]
                    d2 = (da / (size * 1.1)) ** 2 + ((s[:, None] - z0) / (size * 1.7)) ** 2
                    bump = np.exp(-d2)
                    hump += knots * rng.uniform(0.2, 0.6) * size * bump
                    dark = np.maximum(dark, rng.uniform(0.3, 0.9) * np.exp(-d2 * 3.0))
            at += rng.uniform(0.18, 0.45)
    if flat is not None:
        a, share = flat
        da = (angle - a + np.pi) % TAU - np.pi
        plane = np.where(np.abs(da) < 1.35, share * r[:, None] * (1 + 0.05 * noise(np.stack([s, 0 * s], 1), 1.5, seed + 9, 2))[:, None] / np.maximum(np.cos(da), 0.2), 9)
        cut = plane < radius
        radius = np.minimum(radius, plane + 0.0015 * noise(where * (14, 2.5, 14), 1, seed + 8).reshape(m, k))
        hump = np.where(cut, 0, hump)
    else:
        cut = np.zeros((m, k), bool)
    radius = radius + hump - dig
    p = path[:, None] + ring * radius[..., None]
    # Splintered ends reach out by different lengths.
    for e, end in ((0, ends[0]), (m - 1, ends[1])):
        if end == "broken":
            out = 0.02 + 0.13 * np.clip(noise(np.stack([np.cos(angle0) * 2.2, np.sin(angle0) * 2.2, np.full(k, e * 1.0)], 1), 1.6, seed + 21, 3) + 0.35, 0, 1.4)
            p[e] += t[e] * (out * (1 if e else -1))[:, None]
        if end == "chop":
            for back in range(6):
                i = e - back if e else back
                p[i] = path[i] + (p[i] - path[i]) * (0.35 + 0.13 * back)
    # Colour: streaks with the grain, grey weathering outside, dark in the cracks and knots, the split face paler.
    grain = noise(where * (7.0, 0.9, 7.0), 1.0, seed + 11, 3).reshape(m, k)
    broad = noise(where, (0.9, 0.8, 0.9), seed + 12, 2).reshape(m, k)
    shade = 1 + streak * grain + 0.14 * broad
    shade = shade * (1 - 0.72 * np.clip(dig / 0.010, 0, 1)) * (1 - 0.6 * dark)
    colour = np.asarray(tone, float)[None, None] * shade[..., None]
    warm = np.array([1.10, 0.97, 0.80])
    colour = colour * mix(np.ones(3), warm, np.clip(0.5 * noise(where, (1.5, 0.5, 1.5), seed + 13, 2).reshape(m, k) + 0.1, 0, 1))
    colour = np.where(cut[..., None], colour * (1.12, 1.08, 1.0), colour)
    if ground is not None:
        wet = 1 - smooth(ground + 0.02, ground + 0.30, p[..., 1] + 0.06 * broad)
        colour = colour * mix(np.ones(3), np.array([0.52, 0.47, 0.40]), wet)
    u = np.concatenate([angle, angle[:, :1] + TAU], 1) * r.mean() / 1.0
    uv = np.stack([u + rng.random(), np.broadcast_to((s / 2.0 + rng.random())[:, None], u.shape)], -1)
    wrap = np.concatenate([p, p[:, :1]], 1)
    cwrap = np.concatenate([colour, colour[:, :1]], 1)
    f = grid_faces(m, k + 1, flip=True)
    n = normals_of(wrap.reshape(-1, 3), f).reshape(m, k + 1, 3)
    n[:, 0] = n[:, -1] = unit(n[:, 0] + n[:, -1])
    mesh.add(material, wrap.reshape(-1, 3), f, n.reshape(-1, 3), uv.reshape(-1, 2), np.clip(cwrap.reshape(-1, 3), 0, 1), tag=tag)
    # The ends: end grain in rings, darker heart, a few radial cracks.
    for e, end in ((0, ends[0]), (m - 1, ends[1])):
        if end == "none":
            continue
        sign = 1 if e else -1
        rings = 7
        out = p[e]
        centre = path[e] + t[e] * sign * (0.004 if end != "broken" else -0.03)
        frac = np.linspace(0, 1, rings + 1)[1:]
        q = centre + (out[None] - centre) * frac[:, None, None]
        if end == "broken":
            q = q + t[e] * sign * (0.05 * (1 - frac)[:, None] * noise(q.reshape(-1, 3), 60, seed + 31, 2).reshape(rings, k))[..., None]
        q = np.concatenate([centre[None], q.reshape(-1, 3)])
        fan = np.stack([np.zeros(k, int), 1 + np.arange(k), 1 + (np.arange(k) + 1) % k], 1)
        body = grid_faces(rings, k, wrap=True, flip=True) + 1
        ff = np.concatenate([fan, body])
        if sign > 0:
            ff = ff[:, ::-1]
        rr = np.concatenate([[0], np.repeat(frac, k)])
        aa = np.concatenate([[0], np.tile(angle0, rings)])
        ct = np.asarray(end_tone if end_tone is not None else np.asarray(tone) * (1.12, 1.02, 0.88) + 0.05, float)
        band = 0.86 + 0.14 * np.sin(rr * 34 + 2 * noise(np.stack([np.cos(aa), np.sin(aa)], 1), 1.2, seed + 33)) - 0.30 * smooth(0.25, 0.0, rr)
        split = np.clip(noise(np.stack([np.cos(aa) * 3.0, np.sin(aa) * 3.0], 1), 1.5, seed + 35, 2) - 0.45, 0, 1) * 1.3
        cc = ct[None] * (band * (1 - split) * (1 - 0.25 * smooth(0.85, 1.0, rr)))[:, None]
        if ground is not None:
            cc = cc * mix(np.ones(3), np.array([0.55, 0.50, 0.42]), 1 - smooth(ground + 0.02, ground + 0.3, q[:, 1]))
        ax = np.stack([(q - path[e]) @ side[e], (q - path[e]) @ up[e]], 1)
        nn = np.broadcast_to(t[e] * sign, q.shape) if end == "saw" else None
        # The end grain borrows the scan across a narrow strip, so that it stays a speckle and never shows long grain.
        mesh.add(material, q, ff, nn, np.stack([ax[:, 0] * 0.9, ax[:, 1] * 0.10], 1) + rng.random(2), np.clip(cc, 0, 1), tag=tag + "end")
    if bark > 0:
        _bark(mesh, rng, p, path, ring, angle0, r, s, cut, bark, seed, ground)
    return p


def _bark(mesh, rng, p, path, ring, angle0, r, s, cut, share, seed, ground):
    """What is left of the bark: ragged plates a few millimetres proud of the wood."""
    m, k = p.shape[:2]
    fine = 2
    # A finer grid than the wood's, so that the plates' edges are ragged rather than stepped.
    si = np.linspace(0, m - 1, (m - 1) * fine + 1)
    i0 = np.minimum(si.astype(int), m - 2)
    ft = (si - i0)[:, None, None]
    pp = p[i0] * (1 - ft) + p[i0 + 1] * ft
    rr = ring[i0] * (1 - ft) + ring[i0 + 1] * ft
    pp = np.concatenate([pp, pp[:, :1]], 1)
    rr = np.concatenate([rr, rr[:, :1]], 1)
    half_p, half_r = 0.5 * (pp[:, 1:] + pp[:, :-1]), 0.5 * (rr[:, 1:] + rr[:, :-1])
    kk = 2 * k + 1
    P = np.empty((len(si), kk, 3)); R = np.empty_like(P)
    P[:, 0::2], P[:, 1::2], R[:, 0::2], R[:, 1::2] = pp, half_p, rr, half_r
    R = unit(R)
    ss = np.interp(si, np.arange(m), s)
    aa = np.empty(kk); ang = np.concatenate([angle0, [angle0[0] + TAU]])
    aa[0::2], aa[1::2] = ang, 0.5 * (ang[1:] + ang[:-1])
    A, S = np.meshgrid(aa, ss)
    where = np.stack([np.cos(A), S, np.sin(A)], -1).reshape(-1, 3)
    field = 0.62 * noise(where, (0.9, 1.1, 0.9), seed + 41, 2) + 0.38 * noise(where, (5, 3.4, 5), seed + 42, 3)
    level = np.quantile(field, 1 - share)
    field = field.reshape(len(si), kk) - level
    if cut.any():
        c = np.concatenate([cut, cut[:, :1]], 1)[np.minimum(np.round(si).astype(int), m - 1)]
        cc = np.empty((len(si), kk), bool)
        cc[:, 0::2], cc[:, 1::2] = c, c[:, 1:] | c[:, :-1]
        field = np.where(cc, -1, field)
    thick = 0.0045 * np.clip(field / 0.10, 0, 1) ** 0.5 * (1 + 0.5 * noise(where * (1, 1, 1), (9, 7, 9), seed + 43, 2).reshape(field.shape)) - 0.0012
    Q = P + R * thick[..., None]
    f = grid_faces(len(si), kk, flip=True)
    keep = (field.ravel()[f] > 0).any(1)
    f = f[keep]
    used = np.unique(f)
    back = np.full(len(si) * kk, -1); back[used] = np.arange(len(used))
    n = normals_of(Q.reshape(-1, 3), f)
    uv = np.stack([A * r.mean() / 0.6, S / 0.6], -1).reshape(-1, 2) + rng.random(2)
    tone = (0.72 + 0.35 * noise(where, (1.6, 1.8, 1.6), seed + 44, 2))[:, None] * np.array([0.86, 0.86, 0.88])
    if ground is not None:
        tone = tone * mix(np.ones(3), np.array([0.6, 0.55, 0.48]), 1 - smooth(ground + 0.02, ground + 0.3, Q[..., 1].ravel()))
    mesh.add("W_Rural_Bark", Q.reshape(-1, 3)[used], back[f], n[used], uv[used], np.clip(tone[used], 0.05, 1), tag="bark")


def plank(mesh, a, b, width, thick, rng, up=(0, 1, 0), tone=(1, 1, 1), step=0.06, warp=0.004, cup=0.0, ragged=0.0, worn=0.004,
          material="W_Rural_Wood", streak=0.2, checks=1, tag="plank", ends_dark=0.2, splits=0, split=(0.008, 0.030), rough=0.0016, column=0.035):
    """A sawn board or beam from a to b (centre line): worn arrises, a warp, saw-cut ends that have split a little. splits: cracks cut
    into its upper face, about split[0] wide and split[1] deep."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = np.linalg.norm(b - a)
    m = max(3, int(np.ceil(length / step)) + 1)
    s = np.linspace(0, length, m)
    t = unit(b - a)
    u = unit(np.asarray(up, float) - t * (t @ np.asarray(up, float)))
    w = np.cross(t, u)
    seed = int(rng.integers(1 << 30))
    hw, ht = width / 2, thick / 2
    # The section: rounded corners, a few points across the wide faces.
    across = max(3, int(np.ceil(width / column)))
    e = min(worn, ht * 0.8, hw * 0.5)
    face = np.linspace(-hw + e, hw - e, across)
    cracks = []
    for q in range(splits):
        x0 = rng.uniform(-0.72, 0.72) * (hw - e)
        if any(abs(x0 - c[0]) < 0.030 for c in cracks):
            continue
        span = rng.uniform(0.35, 1.1) * length
        mid = rng.choice([0.1, 0.5, 0.9]) * length + rng.normal(0, 0.1)
        cracks.append((x0, mid - span / 2, mid + span / 2, split[0] * rng.uniform(0.5, 1.5), split[1] * rng.uniform(0.5, 1.2)))
        face = face[np.abs(face - x0) > 0.012]
    extra = np.array([x0 + o * 0.004 for x0, *_ in cracks for o in (-2.2, -1.0, 0.0, 1.0, 2.2)])
    face = np.sort(np.concatenate([face, extra]))
    top = [(x, ht) for x in face]
    ring = top + [(hw - e * 0.3, ht - e * 0.3), (hw, ht - e), (hw, -ht + e), (hw - e * 0.3, -ht + e * 0.3)]
    ring += [(x, -ht) for x in np.linspace(hw - e, -hw + e, across)] + [(-hw + e * 0.3, -ht + e * 0.3), (-hw, -ht + e), (-hw, ht - e), (-hw + e * 0.3, ht - e * 0.3)]
    ring = np.array(ring)
    k = len(ring)
    X = np.broadcast_to(ring[:, 0], (m, k)).copy()
    Y = np.broadcast_to(ring[:, 1], (m, k)).copy()
    S = np.broadcast_to(s[:, None], (m, k)).copy()
    where = np.stack([X * 1.0, S, Y], -1).reshape(-1, 3) + rng.random(3) * 9
    Y += rough * noise(where, (28, 2.2, 28), seed, 2).reshape(m, k) + cup * (X / hw) ** 2
    gape = np.zeros((m, k))
    for q, (x0, lo, hi, wide, deep) in enumerate(cracks):
        fade = smooth(lo, lo + 0.15 * (hi - lo), s) * (1 - smooth(hi - 0.15 * (hi - lo), hi, s))
        fade = np.clip(fade * (0.8 + 0.4 * noise(np.stack([s, 0 * s + 9 * q], 1), 7, seed + 40, 2)), 0, 1.3)
        wander = 0.008 * noise(np.stack([s, 0 * s + 5 * q], 1), 3.0, seed + 41, 3)
        for o in (-2.2, -1.0, 0.0, 1.0, 2.2):
            j = int(np.argmin(np.abs(ring[:len(top), 0] - (x0 + o * 0.004))))
            X[:, j] = x0 + wander + np.sign(o) * (0.5 * wide * fade + 0.0015 + (0.005 if abs(o) > 2 else 0))
            if abs(o) < 2:
                cut = deep * fade * (1.0 if o == 0 else 0.10)
                Y[:, j] -= cut
                gape[:, j] = np.clip(cut / 0.010, 0, 1)
    X += np.sign(X) * 0.002 * noise(where, (3, 3, 3), seed + 1, 2).reshape(m, k)
    if ragged:
        edge = smooth(hw * 0.7, hw, np.abs(X))
        X -= np.sign(X) * edge * ragged * np.clip(noise(where, (2, 5, 2), seed + 2, 3).reshape(m, k), 0, 1)
        S[0] += ragged * 0.8 * np.clip(noise(np.stack([X[0], 0 * X[0]], 1), 40, seed + 3), 0, 1)
        S[-1] -= ragged * 0.8 * np.clip(noise(np.stack([X[-1], 0 * X[-1]], 1), 40, seed + 4), 0, 1)
    bend = warp * np.stack([noise(np.stack([s, 0 * s], 1), 0.7, seed + 5, 2), noise(np.stack([s, 0 * s + 5], 1), 0.7, seed + 6, 2)], 1)
    bend = bend - (bend[0] + (bend[-1] - bend[0]) * (s / length)[:, None])
    p = a + t * S[..., None] + w * (X + bend[:, :1])[..., None] + u * (Y + bend[:, 1:])[..., None]
    grain = noise(where, (26, 1.2, 26), seed + 7, 3).reshape(m, k)
    shade = 1 + streak * grain + 0.12 * noise(where, (3, 0.9, 3), seed + 8, 2).reshape(m, k)
    for _ in range(checks):
        # A check in from one end: a dark line that thins out.
        x0, e0, reach = rng.uniform(-0.6, 0.6) * hw, rng.integers(2), rng.uniform(0.15, 0.5)
        run = s if e0 == 0 else length - s
        line = np.exp(-((X - x0 - 0.01 * noise(np.stack([s, 0 * s + 3], 1), 3, seed + 9)[:, None]) / 0.006) ** 2)
        shade = shade * (1 - 0.7 * line * np.clip(1 - run / reach, 0, 1)[:, None] ** 0.5)
    shade = shade * (1 - 0.8 * gape)
    end = np.minimum(s, length - s)
    shade = shade * (1 - ends_dark * np.exp(-end / 0.08))[:, None]
    colour = np.asarray(tone, float) * shade[..., None]
    around = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
    tu, tv = MATERIALS[material]["tile"]
    uv = np.stack(np.broadcast_arrays((around / tu + rng.random())[None], (s / tv + rng.random())[:, None]), -1)
    return loft(mesh, material, p, np.clip(colour, 0, 1), uv=uv, tag=tag)


def cut(block, value):
    """Cuts a block's triangles along value = 0 (one number per vertex) and returns the part where it is above and the part where it
    is not (either may be None). Neighbours cut a shared edge at the same place, so the outline is smooth and closed."""
    f, value = block["f"], np.asarray(value, float)
    up = value > 0
    count = up[f].sum(1)
    parts = {True: [f[count == 3]], False: [f[count == 0]]}
    keys = [k for k in ("p", "n", "uv", "c", "uv1", "ao") if block.get(k) is not None]
    grown = {k: [block[k]] for k in keys}
    base = len(block["p"])
    for single in (True, False):
        t = f[count == (1 if single else 2)]
        if len(t) == 0:
            continue
        lone = np.argmax(up[t] == single, axis=1)
        i = np.arange(len(t))
        a, b, c = t[i, lone], t[i, (lone + 1) % 3], t[i, (lone + 2) % 3]
        new = []
        for q in (b, c):
            w = (value[a] / np.where(value[a] == value[q], 1, value[a] - value[q])).clip(0.02, 0.98)[:, None]
            # An edge is always cut from the same end, so that both its triangles agree to the last bit.
            swap = (a > q)[:, None]
            lo, hi, u = np.where(swap[:, 0], q, a), np.where(swap[:, 0], a, q), np.where(swap, 1 - w, w)
            for k in keys:
                x = block[k][lo] + (block[k][hi] - block[k][lo]) * (u if block[k].ndim > 1 else u[:, 0])
                grown[k].append(unit(x) if k == "n" else x)
            new.append(base + i)
            base += len(t)
        ab, ac = new
        parts[single].append(np.stack([a, ab, ac], 1))
        parts[not single] += [np.stack([ab, b, c], 1), np.stack([ab, c, ac], 1)]
    grown = {k: np.concatenate(v) for k, v in grown.items()}
    out = []
    for side in (True, False):
        g = np.concatenate(parts[side])
        if len(g) == 0:
            out.append(None)
            continue
        used, inverse = np.unique(g, return_inverse=True)
        part = dict(block)
        part.update({k: grown[k][used] for k in keys}, f=inverse.reshape(-1, 3))
        out.append(part)
    return out


def peel(mesh, tag, other, wanted, colour, tile=None):
    """Gives the part of the blocks tagged `tag` where wanted(points) is above 0 another material: paint that has come off, rust that
    has broken through; the outline runs through the triangles. colour(points): the vertex colours of the new part. other None: the
    part is thrown away."""
    out = []
    for b in mesh.blocks:
        if b["tag"] != tag or b["m"] == other:
            out.append(b)
            continue
        gone, rest = cut(b, wanted(b["p"]))
        if rest is not None:
            out.append(rest)
        if gone is None or other is None:
            continue
        old, new = MATERIALS[b["m"]].get("tile", (1, 1)), tile or MATERIALS[other].get("tile", (1, 1))
        c = np.broadcast_to(np.asarray(colour(gone["p"]), float), (len(gone["p"]), 3))
        gone.update(m=other, uv=gone["uv"] * np.array(old) / np.array(new), c=np.concatenate([c, np.ones((len(c), 1))], 1), tag=tag + "_bare")
        out.append(gone)
    mesh.blocks = out
    return mesh


# ---- plants and straw ------------------------------------------------------------------------------------------------------

def blades(mesh, paths, width, row, rng, height=None, thin=1.0, fold=0.35, indiv=None, taper=0.12, side=None, ao=None, tag="blades", rand=None, widths=None):
    """Many blades at once, each a folded strip. paths: (count, points, 3) from root to tip; width: metres, one per blade; row: the
    palette row's centre (v of TEXCOORD_1), one number or one per blade. height: the plant's tallest point per blade (wind share)."""
    q = np.asarray(paths, float)
    n, m = q.shape[:2]
    width = np.broadcast_to(np.asarray(width, float), (n,))
    t = np.gradient(q, axis=1)
    t = unit(t)
    if side is None:
        side = unit(np.cross(t.mean(1), rng.normal(size=(n, 3))))
    side = np.asarray(side, float)[:, None] - t * np.einsum("ij,ikj->ik", side, t)[..., None]
    side = unit(side)
    nor = np.cross(side, t)
    v = np.linspace(0, 1, m)
    if widths is None:
        widths = np.minimum(1, (1 - v) / 0.55) ** 0.7 * (1 - taper) + taper
        widths = widths * np.minimum(1, 0.55 + 3 * v)
    w = 0.5 * width[:, None] * np.asarray(widths)[None] if np.ndim(widths) == 1 else 0.5 * width[:, None] * widths
    left = q - side * w[..., None] + nor * (fold * w)[..., None]
    right = q + side * w[..., None] + nor * (fold * w)[..., None]
    p = np.stack([left, q, right], 2)                                   # blade, point, across
    nl, nr = unit(nor + side * fold), unit(nor - side * fold)
    nn = np.stack([nl, nor, nr], 2)
    base = (np.arange(n) * m * 3)[:, None]
    f = np.concatenate([grid_faces(m, 3)])[None] + base[..., None]
    uv = np.stack(np.broadcast_arrays(np.array([0, 0.5, 1.0])[None, None], v[None, :, None], np.zeros((n, 1, 1))), -1)[..., :2]
    rand = rng.random(n) if rand is None else rand
    indiv = rng.random(n) if indiv is None else np.broadcast_to(indiv, (n,))
    row = np.broadcast_to(np.asarray(row, float), (n,))
    uv1 = np.broadcast_to(np.stack([indiv, row], 1)[:, None, None], (n, m, 3, 2))
    c = np.empty((n, m, 3, 4))
    c[..., 0] = rand[:, None, None]
    if height is None:
        c[..., 1] = 0
    else:
        c[..., 1] = np.clip(p[..., 1] / np.broadcast_to(np.asarray(height, float), (n,))[:, None, None], 0, 1)
    c[..., 2] = np.broadcast_to(np.asarray(thin, float), (n,))[:, None, None] if np.ndim(thin) else thin
    c[..., 3] = 1 if ao is None else np.broadcast_to(ao, (n, m))[..., None] if np.ndim(ao) else ao
    return mesh.add("W_Rural_Plants", p.reshape(-1, 3), f.reshape(-1, 3), nn.reshape(-1, 3), uv.reshape(-1, 2), c.reshape(-1, 4), uv1.reshape(-1, 2), tag=tag)


# ---- stones ----------------------------------------------------------------------------------------------------------------

def stones(mesh, at, size, rng, tone, material="W_Rural_Stone", points=11, squash=(1, 0.75, 0.85), rounded=False, turn=None, tag="stones", shapes=24, soften=0.0):
    """Crushed stones: convex shapes with sharp edges (or clods, rounded). at: (n, 3) centres; size: n diameters; tone: (n, 3).
    soften: 0 keeps each facet flat, 1 shades the stone like a pebble."""
    from scipy.spatial import ConvexHull
    at, size, tone = np.asarray(at, float), np.asarray(size, float), np.asarray(tone, float)
    n = len(at)
    kinds = []
    for _ in range(shapes):
        q = unit(rng.normal(size=(points, 3))) * rng.uniform(0.75, 1.0, (points, 1)) * squash * rng.uniform(0.8, 1.15, 3)
        hull = ConvexHull(q)
        f = hull.simplices.copy()
        c = np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]])
        wrong = np.einsum("ij,ij->i", c, hull.equations[:, :3]) < 0
        f[wrong] = f[wrong][:, ::-1]
        kinds.append((q * 0.5, f))
    which = rng.integers(shapes, size=n)
    quat = unit(rng.normal(size=(n, 4))) if turn is None else turn
    w, x, y, z = quat.T
    rot = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                    2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).reshape(-1, 3, 3)
    tu, tv = MATERIALS[material]["tile"]
    for k, (q, f) in enumerate(kinds):
        i = np.flatnonzero(which == k)
        if len(i) == 0:
            continue
        p = np.einsum("nij,kj->nki", rot[i], q) * size[i][:, None, None] + at[i][:, None]
        if rounded:
            v, ff = p, f
            nn = unit(np.einsum("nij,kj->nki", rot[i], unit(q)))
            uv = (q[:, [0, 2]] + q[:, 1:2] * 0.7) * 1.0
            uv = uv[None] * size[i][:, None, None] / (tu, tv) + rng.random((len(i), 1, 2))
            c = np.repeat(tone[i][:, None], len(q), 1)
            fs = (ff[None] + (np.arange(len(i)) * len(q))[:, None, None]).reshape(-1, 3)
            mesh.add(material, v.reshape(-1, 3), fs, nn.reshape(-1, 3), uv.reshape(-1, 2), c.reshape(-1, 3), tag=tag)
            continue
        v = p[:, f]                                                      # stone, face, corner
        nn = unit(np.cross(v[:, :, 1] - v[:, :, 0], v[:, :, 2] - v[:, :, 0]))
        e1 = unit(v[:, :, 1] - v[:, :, 0])
        e2 = np.cross(nn, e1)
        d = v - v[:, :, :1]
        uv = np.stack([np.einsum("abcd,abd->abc", d, e1) / tu, np.einsum("abcd,abd->abc", d, e2) / tv], -1) + rng.random((len(i), len(f), 1, 2))
        # Each face a touch lighter or darker, as broken rock is.
        c = tone[i][:, None, None] * rng.uniform(0.88, 1.06, (len(i), len(f), 1, 1))
        c = np.broadcast_to(c, v.shape)
        fs = np.arange(v.size // 3).reshape(-1, 3)
        corner = np.repeat(nn[:, :, None], 3, 2)
        if soften:
            corner = unit(corner * (1 - soften) + unit(v - at[i][:, None, None]) * soften)
        mesh.add(material, v.reshape(-1, 3), fs, corner.reshape(-1, 3), uv.reshape(-1, 2), c.reshape(-1, 3), tag=tag)
    return mesh


# ---- writing ---------------------------------------------------------------------------------------------------------------

def _pack(mesh, material):
    blocks = [b for b in mesh.blocks if b["m"] == material]
    base, f = 0, []
    for b in blocks:
        f.append(b["f"] + base)
        base += len(b["p"])
    out = dict(p=np.concatenate([b["p"] for b in blocks]).astype("<f4"), n=np.concatenate([b["n"] for b in blocks]).astype("<f4"),
               uv=np.concatenate([b["uv"] for b in blocks]).astype("<f4"), c=np.concatenate([b["c"] for b in blocks]),
               f=np.concatenate(f).astype("<u4"))
    out["uv1"] = np.concatenate([b["uv1"] for b in blocks]).astype("<f4") if blocks[0]["uv1"] is not None else None
    # Degenerate triangles only cost: they go.
    a = out["p"][out["f"]].astype(float)
    area = np.linalg.norm(np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]), axis=1)
    out["f"] = out["f"][area > 1e-10]
    return out


def write_glb(path, nodes):
    """nodes: a Mesh, or a list of (node name, Mesh, (x, y, z)). One glTF mesh per node, one primitive per material."""
    if isinstance(nodes, Mesh):
        nodes = [(nodes.name, nodes, (0, 0, 0))]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = dict(asset=dict(version="2.0", generator="rural"), scene=0, scenes=[dict(nodes=list(range(len(nodes))))], nodes=[], meshes=[], materials=[],
               accessors=[], bufferViews=[], buffers=[])
    blob = bytearray()
    names, images = {}, {}

    def material(name):
        if name in names:
            return names[name]
        spec = MATERIALS[name]
        pbr = dict(baseColorFactor=[1, 1, 1, 1], metallicFactor=0.0, roughnessFactor=spec.get("rough", 1.0))
        m = dict(name=name, pbrMetallicRoughness=pbr)

        def texture(file):
            if file not in images:
                images[file] = len(images)
                doc.setdefault("images", []).append(dict(uri=os.path.relpath(os.path.join(TEX, file), os.path.dirname(path)).replace("\\", "/"), name=os.path.splitext(file)[0]))
                doc.setdefault("samplers", [dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)])
                doc.setdefault("textures", []).append(dict(sampler=0, source=images[file]))
            return images[file]
        if spec.get("plants"):
            pbr.update(baseColorTexture=dict(index=texture("plants_palette.png"), texCoord=1), roughnessFactor=0.6)
            m["doubleSided"] = True
        elif spec.get("set"):
            s = spec["set"]
            pbr.update(baseColorTexture=dict(index=texture(f"{s}_col.jpg")), metallicRoughnessTexture=dict(index=texture(f"{s}_orm.jpg")), metallicFactor=1.0, roughnessFactor=1.0)
            m["normalTexture"] = dict(index=texture(f"{s}_nrm.jpg"), scale=1.0)
        doc["materials"].append(m)
        names[name] = len(doc["materials"]) - 1
        return names[name]

    def accessor(data, kind, component, target, normalized=False, bounds=False):
        while len(blob) % 4:
            blob.append(0)
        raw = data.tobytes()
        doc["bufferViews"].append(dict(buffer=0, byteOffset=len(blob), byteLength=len(raw), target=target))
        blob.extend(raw)
        a = dict(bufferView=len(doc["bufferViews"]) - 1, componentType=component, count=len(data) if kind != "SCALAR" else data.size, type=kind)
        if normalized:
            a["normalized"] = True
        if bounds:
            a["min"], a["max"] = [float(v) for v in data.min(0)], [float(v) for v in data.max(0)]
        doc["accessors"].append(a)
        return len(doc["accessors"]) - 1

    report = {}
    for name, mesh, at in nodes:
        primitives = []
        for key in sorted({b["m"] for b in mesh.blocks}, key=list(MATERIALS).index):
            g = _pack(mesh, key)
            assert np.isfinite(g["p"]).all() and np.isfinite(g["n"]).all() and np.isfinite(g["uv"]).all(), f"{name} {key}: not finite"
            c = np.clip(np.round(np.clip(g["c"], 0, 1) * 255), 0, 255).astype(np.uint8)
            attributes = dict(POSITION=accessor(g["p"], "VEC3", 5126, 34962, bounds=True), NORMAL=accessor(g["n"], "VEC3", 5126, 34962),
                              TEXCOORD_0=accessor(g["uv"], "VEC2", 5126, 34962), COLOR_0=accessor(c, "VEC4", 5121, 34962, normalized=True))
            if g["uv1"] is not None:
                attributes["TEXCOORD_1"] = accessor(g["uv1"], "VEC2", 5126, 34962)
            primitives.append(dict(attributes=attributes, indices=accessor(g["f"].reshape(-1), "SCALAR", 5125, 34963), material=material(key)))
            report[key] = report.get(key, 0) + len(g["f"])
        doc["meshes"].append(dict(name=name, primitives=primitives))
        node = dict(name=name, mesh=len(doc["meshes"]) - 1)
        if any(at):
            node["translation"] = [float(v) for v in at]
        doc["nodes"].append(node)
    while len(blob) % 4:
        blob.append(0)
    doc["buffers"] = [dict(byteLength=len(blob))]
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path + ".part", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)))
        f.write(struct.pack("<II", len(text), 0x4E4F534A)); f.write(text)
        f.write(struct.pack("<II", len(blob), 0x004E4942)); f.write(blob)
    os.replace(path + ".part", path)
    lo = np.min([m.bounds()[0] + np.array(a) for _, m, a in nodes], 0)
    hi = np.max([m.bounds()[1] + np.array(a) for _, m, a in nodes], 0)
    entry = dict(file=os.path.relpath(path, ROOT).replace("\\", "/"), triangles=int(sum(report.values())), vertices=int(sum(m.vertices for _, m, _ in nodes)),
                 materials=report, min=[round(float(v), 3) for v in lo], max=[round(float(v), 3) for v in hi], bytes=os.path.getsize(path), nodes=[n for n, _, _ in nodes])
    note = os.path.join(ROOT, "manifest.json")
    book = json.load(open(note, encoding="utf-8")) if os.path.exists(note) else {}
    book[entry["file"]] = entry
    with open(note + ".part", "w", encoding="utf-8") as f:
        json.dump(dict(sorted(book.items())), f, indent=1)
    os.replace(note + ".part", note)
    print(f"  {entry['file']}: {entry['triangles']} triangles, {len(report)} materials, {entry['bytes'] / 1e6:.1f} MB, y {lo[1]:.2f}..{hi[1]:.2f}", flush=True)
    return entry
