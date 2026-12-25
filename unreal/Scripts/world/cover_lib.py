"""Geometry for the ground cover: blades, stems, seed heads and leaves as triangles, from numpy arrays, thousands at a time.

Everything here works in metres with x east, y north, z up; Mesh.save turns that into glTF's axes (y up, z south).
Vertex data of every plant (one engine material draws them all):
  TEXCOORD_0  across (0..1) and along (0 root, 1 tip) the blade or leaf
  TEXCOORD_1  the palette: u = this individual, v = the middle of its species' row
  COLOR_0     R random per blade or leaf, G height as a share of the mesh's tallest point, B how much light passes (1 thin leaf, 0 wood), A ambient occlusion (1 open)
"""
import json
import os
import struct

import numpy as np

UP = np.array([0.0, 0.0, 1.0])
FINE = 25                      # points a blade's curve is integrated over before its stations are read off


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def smooth(low, high, x):
    t = np.clip((x - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def pick(rng, low, high, n):
    return rng.uniform(low, high, n)


def heading(az):
    return np.stack([np.cos(az), np.sin(az), np.zeros_like(az)], -1)


def across(az):
    """The horizontal direction square to a heading."""
    return np.stack([-np.sin(az), np.cos(az), np.zeros_like(az)], -1)


def waves(rng, x, y, period, n=7):
    """Smooth noise over the plane, about 0 with a standard deviation near 1."""
    a, f, p = rng.uniform(0, 2 * np.pi, n), rng.uniform(0.6, 1.5, n) * 2 * np.pi / period, rng.uniform(0, 2 * np.pi, n)
    return np.sin(np.multiply.outer(x, np.cos(a) * f) + np.multiply.outer(y, np.sin(a) * f) + p).sum(-1) / np.sqrt(n / 2)


# ---------------------------------------------------------------------------------------------------------------- curves
def bend(n, first, amount, power=1.7, start=0.0, sheath=None, kink_at=None, kink=0.0):
    """Angle from the vertical along a blade (n, FINE): `first` at the root, `amount` more by the tip, growing with the given power: a blade
    carries its own weight and gives way towards the tip. Up to `start` it stands in its sheath at the angle `sheath`; a broken blade turns by `kink` at `kink_at`."""
    t = np.linspace(0, 1, FINE)[None]
    first, amount, power, start = (np.broadcast_to(np.asarray(v, float), (n,))[:, None] for v in (first, amount, power, start))
    s = np.clip((t - start) / np.maximum(1 - start, 1e-6), 0, 1)
    angle = first + amount * s ** power
    if sheath is not None:
        sheath = np.broadcast_to(np.asarray(sheath, float), (n,))[:, None]
        angle = sheath + (angle - sheath) * smooth(0.0, 0.10, t - start)
    if kink_at is not None:
        kink_at, kink = (np.broadcast_to(np.asarray(v, float), (n,))[:, None] for v in (kink_at, kink))
        angle = angle + kink * smooth(-0.012, 0.012, t - kink_at)
    return np.clip(angle, -2.9, 2.9)


def curve(root, az, angle, length, swirl=0.0, lean=None, floor=None):
    """Integrates the angle into points (n, FINE, 3). `swirl` turns the heading towards the tip; `lean` (n, 2) pushes the whole plant sideways; nothing goes below `floor`."""
    n = len(root)
    t = np.linspace(0, 1, FINE)[None]
    az = az[:, None] + np.broadcast_to(np.asarray(swirl, float), (n,))[:, None] * t ** 1.5
    mid = (angle[:, 1:] + angle[:, :-1]) / 2
    turn = (az[:, 1:] + az[:, :-1]) / 2
    d = np.stack([np.sin(mid) * np.cos(turn), np.sin(mid) * np.sin(turn), np.cos(mid)], -1)
    if lean is not None:
        d[..., :2] += lean[:, None]
        d = unit(d)
    step = np.asarray(length, float).reshape(-1, 1, 1) / (FINE - 1)
    p = np.concatenate([np.zeros((n, 1, 3)), np.cumsum(d * step, 1)], 1) + root[:, None]
    if floor is not None:
        low = np.broadcast_to(np.asarray(floor, float), (n,))[:, None]
        p[..., 2] = np.maximum(p[..., 2], np.minimum(low, root[:, 2:3] + 1.0))
    return p, az


def read(p, s):
    """Values at the shares s (n, K) of curves given at FINE even points (n, FINE, ...)."""
    x = np.clip(s, 0, 1) * (FINE - 1)
    i = np.minimum(x.astype(int), FINE - 2)
    f = x - i
    n = np.arange(len(p))[:, None]
    f = f.reshape(f.shape + (1,) * (p.ndim - 2))
    return p[n, i] * (1 - f) + p[n, i + 1] * f


def stations(n, base, kink_at=None, rng=None):
    """The shares of the length where a blade has its cross-sections; a broken blade gets two of them tight round the break."""
    s = np.broadcast_to(np.asarray(base, float), (n, len(base))).copy()
    if kink_at is not None:
        k = np.asarray(kink_at)
        hit = np.isfinite(k) & (k > 0)
        i = np.clip(np.abs(s[:, 1:-2] - k[:, None]).argmin(1) + 1, 1, len(base) - 3)
        rows = np.flatnonzero(hit)
        s[rows, i[rows]] = k[rows] - 0.02
        s[rows, i[rows] + 1] = k[rows] + 0.02
        s = np.sort(s, 1)
    return s


# ---------------------------------------------------------------------------------------------------------------- meshes
class Mesh:
    """Collects triangles of one asset; `plant` is the shared leaf material, anything else a material of its own."""

    def __init__(self, palette, seed):
        self.palette, self.rng = palette, np.random.default_rng(seed)
        self.parts = {}
        self.count = {}                    # triangles by kind
        self.pieces = {}                   # blades, stems, spikelets ... by kind

    def add(self, material, position, normal, uv0, uv1, phase, thin, index, kind):
        part = self.parts.setdefault(material, {"n": 0, "position": [], "normal": [], "uv0": [], "uv1": [], "phase": [], "thin": [], "index": []})
        for k, v in (("position", position), ("normal", normal), ("uv0", uv0), ("uv1", uv1), ("phase", phase), ("thin", thin)):
            part[k].append(np.asarray(v, np.float32))
        part["index"].append(np.asarray(index, np.int64) + part["n"])
        part["n"] += len(position)
        self.count[kind] = self.count.get(kind, 0) + len(index)

    # -- a strip: blades, leaves, petals, awns
    def ribbon(self, path, width, side, row, u, phase, thin=1.0, fold=0.45, wide=2, crease=0.0, tip=True, v=None, material="plant", kind="leaf", shade=None):
        """n strips of K stations: path (n, K, 3), width (n, K), side (n, K, 3) or (n, 3). `fold` turns the edges' normals outwards (rounded, > 0) or inwards (a keel, < 0);
        `crease` lifts the edges by that share of the width; `wide` = 2, 3 or 5 vertices across. A tip ends in one vertex."""
        n, K, _ = path.shape
        if n == 0:
            return
        if side.ndim == 2:
            side = np.repeat(side[:, None], K, 1)
        width = np.broadcast_to(width, (n, K))
        along = np.empty_like(path)
        along[:, 1:-1] = path[:, 2:] - path[:, :-2]
        along[:, 0], along[:, -1] = path[:, 1] - path[:, 0], path[:, -1] - path[:, -2]
        along = unit(along)
        side = unit(side - (side * along).sum(-1, keepdims=True) * along)
        normal = np.cross(along, side)
        a = np.linspace(-0.5, 0.5, wide)
        rows = K - 1 if tip else K
        fold = np.broadcast_to(np.asarray(fold, float).reshape(-1, 1, 1, 1) if np.ndim(fold) else fold, (n, 1, 1, 1))
        crease = np.broadcast_to(np.asarray(crease, float).reshape(-1, 1, 1, 1) if np.ndim(crease) else crease, (n, 1, 1, 1))
        off = a[None, None, :, None] * width[:, :rows, None, None]
        pos = path[:, :rows, None] + side[:, :rows, None] * off + normal[:, :rows, None] * np.abs(2 * a)[None, None, :, None] * crease * width[:, :rows, None, None]
        nrm = unit(normal[:, :rows, None] + side[:, :rows, None] * (2 * a)[None, None, :, None] * fold)
        if v is None:
            run = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(path, axis=1), axis=-1), 1)], 1)
            v = run / np.maximum(run[:, -1:], 1e-9)
        v = np.broadcast_to(v, (n, K))
        u = np.broadcast_to(np.asarray(u, float).reshape(-1, 1) if np.ndim(u) == 1 else u, (n, K))
        thin = np.broadcast_to(np.asarray(thin, float).reshape(-1, 1) if np.ndim(thin) == 1 else thin, (n, K))
        per = rows * wide + (1 if tip else 0)

        def spread(value, last):
            body = np.repeat(value[:, :rows, None], wide, 2).reshape(n, rows * wide, -1)
            return np.concatenate([body, last.reshape(n, 1, -1)], 1) if tip else body

        P = pos.reshape(n, rows * wide, 3)
        N = nrm.reshape(n, rows * wide, 3)
        if tip:
            P, N = np.concatenate([P, path[:, -1:]], 1), np.concatenate([N, normal[:, -1:]], 1)
        V = spread(v, v[:, -1])
        A = np.tile(a + 0.5, rows)
        A = np.append(A, 0.5) if tip else A
        uv0 = np.stack([np.broadcast_to(A, (n, per)), V[..., 0]], -1)
        U = spread(u, u[:, -1])[..., 0]
        T = spread(thin, thin[:, -1])[..., 0]
        cells = []
        for k in range(rows - 1):
            for j in range(wide - 1):
                q = k * wide + j
                cells += [(q, q + wide + 1, q + 1), (q, q + wide, q + wide + 1)]
        if tip:
            q = (rows - 1) * wide
            cells += [(q + j, rows * wide, q + j + 1) for j in range(wide - 1)]
        cells = np.array(cells)[None] + (np.arange(n) * per)[:, None, None]
        self._emit(material, P, N, uv0, U, row, phase, T, cells, kind)

    # -- a leaf or petal given point by point
    def sheet(self, grid, row, u, phase, thin=0.9, tip=True, puff=0.0, kind="leaf", v=None):
        """n sheets of K stations by W points across: grid (n, K, W, 3). Normals come from the shape itself; `puff` turns the edges' normals further out. With `tip` the last station is one point."""
        n, K, W, _ = grid.shape
        if n == 0:
            return
        down = np.empty_like(grid)
        down[:, 1:-1], down[:, 0], down[:, -1] = grid[:, 2:] - grid[:, :-2], grid[:, 1] - grid[:, 0], grid[:, -1] - grid[:, -2]
        over = np.empty_like(grid)
        over[:, :, 1:-1], over[:, :, 0], over[:, :, -1] = grid[:, :, 2:] - grid[:, :, :-2], grid[:, :, 1] - grid[:, :, 0], grid[:, :, -1] - grid[:, :, -2]
        rows = K - 1 if tip else K
        if tip:
            over[:, -1] = over[:, -2]
        normal = unit(np.cross(unit(down), unit(over)))
        a = np.linspace(-1, 1, W)[None, None, :, None]
        normal = unit(normal + unit(over) * a * puff)
        P, N = grid[:, :rows].reshape(n, rows * W, 3), normal[:, :rows].reshape(n, rows * W, 3)
        if v is None:
            mid = grid[:, :, W // 2]
            run = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(mid, axis=1), axis=-1), 1)], 1)
            v = run / np.maximum(run[:, -1:], 1e-9)
        mottled = u if np.ndim(u) == 3 else None                                         # a tone for every point of the sheet
        u = np.broadcast_to(np.asarray(u, float).reshape(-1, 1) if np.ndim(u) == 1 else (u if mottled is None else u[:, :, W // 2]), (n, K))
        thin = np.broadcast_to(np.asarray(thin, float).reshape(-1, 1) if np.ndim(thin) == 1 else thin, (n, K))
        U, V, T = (np.repeat(q[:, :rows], W, 1) for q in (u, v, thin))
        if mottled is not None:
            U = mottled[:, :rows].reshape(n, rows * W)
        A = np.broadcast_to(np.tile(np.linspace(0, 1, W), rows), (n, rows * W))
        if tip:
            P = np.concatenate([P, grid[:, -1, W // 2][:, None]], 1)
            N = np.concatenate([N, normal[:, -1].mean(1, keepdims=True)], 1)
            U, V, T = (np.concatenate([q, w[:, -1:]], 1) for q, w in ((U, u), (V, v), (T, thin)))
            A = np.concatenate([A, np.full((n, 1), 0.5)], 1)
        cells = []
        for k in range(rows - 1):
            for j in range(W - 1):
                q = k * W + j
                cells += [(q, q + W + 1, q + 1), (q, q + W, q + W + 1)]
        if tip:
            q = (rows - 1) * W
            cells += [(q + j, rows * W, q + j + 1) for j in range(W - 1)]
        cells = np.array(cells)[None] + (np.arange(n) * P.shape[1])[:, None, None]
        self._emit("plant", P, unit(N), np.stack([A, V], -1), U, row, phase, T, cells, kind)

    # -- a round thing: stems, twigs, stalks
    def tube(self, path, radius, row, u, phase, thin=0.15, sides=3, material="plant", kind="stem", metres=None):
        """n tubes of K stations; radius (n, K); a last radius of 0 closes the end in one vertex. `metres`: uv0 follows the real surface (bark), one unit of it this many metres, instead of shares."""
        n, K, _ = path.shape
        if n == 0:
            return
        radius = np.broadcast_to(radius, (n, K))
        tip = bool(np.all(radius[:, -1] <= 0))
        along = np.empty_like(path)
        along[:, 1:-1] = path[:, 2:] - path[:, :-2]
        along[:, 0], along[:, -1] = path[:, 1] - path[:, 0], path[:, -1] - path[:, -2]
        along = unit(along)
        ref = unit(np.cross(along[:, :1], UP + 0.31) + 1e-9)
        ref = np.repeat(ref, K, 1)
        ref = unit(ref - (ref * along).sum(-1, keepdims=True) * along)
        other = np.cross(along, ref)
        rows = K - 1 if tip else K
        run = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(path, axis=1), axis=-1), 1)], 1)
        v = run / float(metres) if metres else run / np.maximum(run[:, -1:], 1e-9)
        seam = sides + 1 if metres else sides      # a scan needs its seam, a palette does not
        a = np.arange(seam) / sides * 2 * np.pi
        ring = ref[:, :rows, None] * np.cos(a)[None, None, :, None] + other[:, :rows, None] * np.sin(a)[None, None, :, None]
        P = (path[:, :rows, None] + ring * radius[:, :rows, None, None]).reshape(n, rows * seam, 3)
        N = ring.reshape(n, rows * seam, 3)
        if metres:
            U0 = a[None, None] * radius.mean(1)[:, None, None] / float(metres) * np.ones((1, rows, 1))
        else:
            U0 = np.broadcast_to((np.arange(seam) / sides)[None, None], (n, rows, seam))
        uv0 = np.stack([U0, np.repeat(v[:, :rows, None], seam, 2)], -1).reshape(n, rows * seam, 2)
        place = self.rng.random((n, 1, 2)) if metres else 0.0                             # every twig from its own spot of the scan
        uv0 = uv0 + place
        u = np.broadcast_to(np.asarray(u, float).reshape(-1, 1) if np.ndim(u) == 1 else u, (n, K))
        U = np.repeat(u[:, :rows], seam, 1)
        thin = np.broadcast_to(np.asarray(thin, float).reshape(-1, 1) if np.ndim(thin) == 1 else thin, (n, K))
        T = np.repeat(thin[:, :rows], seam, 1)
        if tip:
            P, N = np.concatenate([P, path[:, -1:]], 1), np.concatenate([N, along[:, -1:]], 1)
            uv0 = np.concatenate([uv0, np.stack([np.full(n, 0.5 if not metres else 0.0), v[:, -1]], -1)[:, None] + place], 1)
            U, T = np.concatenate([U, u[:, -1:]], 1), np.concatenate([T, thin[:, -1:]], 1)
        cells = []
        for k in range(rows - 1):
            for j in range(sides):
                q, r = k * seam + j, k * seam + ((j + 1) if metres else (j + 1) % sides)
                cells += [(q, r, r + seam), (q, r + seam, q + seam)]
        if tip:
            q = (rows - 1) * seam
            cells += [(q + j, q + ((j + 1) if metres else (j + 1) % sides), rows * seam) for j in range(sides)]
        cells = np.array(cells)[None] + (np.arange(n) * P.shape[1])[:, None, None]
        self._emit(material, P, N, uv0, U, row, phase, T, cells, kind)

    # -- a small closed body, pointed at both ends: spikelets, buds, seeds
    def spindle(self, base, direction, flat, length, width, thick, row, u, phase, thin=0.45, sides=3, at=(0.4,), full=(1.0,), kind="head", soft=0.35, u_tip=None):
        """n bodies: from base along direction; cross-section width by thick (thick along `flat`), with rings at the shares `at` of the length, `full` wide."""
        n = len(base)
        if n == 0:
            return
        direction = unit(direction)
        flat = unit(flat - (flat * direction).sum(-1, keepdims=True) * direction + 1e-9)
        wide = np.cross(direction, flat)
        length, width, thick = (np.broadcast_to(np.asarray(v, float), (n,)) for v in (length, width, thick))
        turn = self.rng.uniform(0, 2 * np.pi, n)
        rows = len(at)
        a = (np.arange(sides) / sides * 2 * np.pi)[None] + (turn[:, None] if sides < 5 else 0.0)
        c, s = np.cos(a), np.sin(a)
        rings, normals = [], []
        for share, f in zip(at, full):
            centre = base + direction * (length * share)[:, None]
            ring = wide[:, None] * (c * width[:, None] / 2 * f)[..., None] + flat[:, None] * (s * thick[:, None] / 2 * f)[..., None]
            rings.append(centre[:, None] + ring)
            nr = wide[:, None] * (c / np.maximum(width[:, None], 1e-5))[..., None] + flat[:, None] * (s / np.maximum(thick[:, None], 1e-5))[..., None]
            normals.append(unit(unit(nr) + direction[:, None] * (soft * (2 * share - 1))))
        P = np.concatenate([base[:, None]] + rings + [(base + direction * length[:, None])[:, None]], 1)
        N = np.concatenate([-direction[:, None]] + normals + [direction[:, None]], 1)
        v = np.concatenate([[0.0]] + [np.full(sides, s) for s in at] + [[1.0]])
        x = np.concatenate([[0.5]] + [np.arange(sides) / sides] * rows + [[0.5]])
        per = 2 + rows * sides
        uv0 = np.broadcast_to(np.stack([x, v], -1), (n, per, 2))
        u = np.broadcast_to(np.asarray(u, float), (n,))[:, None]
        U = np.repeat(u, per, 1) if u_tip is None else u + (np.broadcast_to(np.asarray(u_tip, float), (n,))[:, None] - u) * v[None]
        T = np.broadcast_to(np.broadcast_to(np.asarray(thin, float), (n,))[:, None], (n, per))
        cells = [(0, 1 + j, 1 + (j + 1) % sides) for j in range(sides)]
        for k in range(rows - 1):
            for j in range(sides):
                q, r = 1 + k * sides + j, 1 + k * sides + (j + 1) % sides
                cells += [(q, r + sides, r), (q, q + sides, r + sides)]
        q = 1 + (rows - 1) * sides
        cells += [(q + j, per - 1, q + (j + 1) % sides) for j in range(sides)]
        cells = np.array(cells)[None] + (np.arange(n) * per)[:, None, None]
        self._emit("plant", P, N, uv0, U, row, phase, T, cells, kind)

    def _emit(self, material, P, N, uv0, U, row, phase, T, cells, kind):
        n, per = P.shape[:2]
        self.pieces[kind] = self.pieces.get(kind, 0) + int(n)
        uv1 = np.stack([np.clip(U, 0.0, 1.0), np.full((n, per), self.palette.v(row))], -1)
        F = np.broadcast_to(np.broadcast_to(np.asarray(phase, float), (n,))[:, None], (n, per))
        self.add(material, P.reshape(-1, 3), N.reshape(-1, 3), np.asarray(uv0).reshape(-1, 2), uv1.reshape(-1, 2), F.reshape(-1), np.asarray(T).reshape(-1), cells.reshape(-1, 3), kind)

    # -- the finished asset
    def finish(self, period=None, top=None, ground_shade=True, strength=0.5):
        """Joins the parts, computes the height share and the occlusion. `period`: the patch repeats at this spacing, its neighbours shade it too."""
        out = {}
        for name, p in self.parts.items():
            out[name] = {k: np.concatenate(v) for k, v in p.items() if k != "n"}
        everything = np.concatenate([p["position"] for p in out.values()])
        self.top = float(top or everything[:, 2].max())
        triangles = np.concatenate([p["position"][p["index"]] for p in out.values()])
        shade = Shade(triangles, period, strength, 0.035 if not period else 0.035 * period / 2)
        for p in out.values():
            p["colour"] = np.stack([p["phase"], np.clip(p["position"][:, 2] / self.top, 0, 1), p["thin"], shade(p["position"])], -1).astype(np.float32)
        self.out = out
        return self

    def triangles(self):
        return sum(len(p["index"]) for p in self.out.values())

    def save(self, path, name, materials):
        """One node, one mesh, one primitive a material. `materials`: name -> glTF material (texture references by file name)."""
        write_glb(path, name, self.out, materials)


class Shade:
    """How open the sky is above a point inside the plants: leaf area counted in a grid of cells, light lost along rays of the upper half-sphere."""

    def __init__(self, triangles, period, strength, cell=0.035):
        centre = triangles.mean(1)
        area = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]), axis=1) / 2
        self.period, self.cell = period, cell
        low, high = triangles.reshape(-1, 3).min(0), triangles.reshape(-1, 3).max(0)
        if period:
            self.low = np.array([-period / 2, -period / 2, 0.0])
            self.shape = np.array([int(round(period / cell))] * 2 + [int(np.ceil(high[2] / cell)) + 2])
            self.size = np.array([period / self.shape[0]] * 2 + [cell])
        else:
            self.low = np.array([low[0] - 2 * cell, low[1] - 2 * cell, 0.0])
            self.shape = np.maximum(np.ceil((high + 2 * cell - self.low) / cell).astype(int), 4)
            self.size = np.array([cell] * 3)
        i = self._cell(centre)
        ok = np.all((i >= 0) & (i < self.shape), 1)
        flat = np.ravel_multi_index(i[ok].T, self.shape)
        density = np.bincount(flat, area[ok], int(np.prod(self.shape))).reshape(self.shape) / np.prod(self.size)
        # A cell's leaves are spread over its neighbours too: rays should not see the grid.
        for axis in range(3):
            wrap = period and axis < 2
            before = np.roll(density, 1, axis)
            after = np.roll(density, -1, axis)
            if not wrap:
                before[(slice(None),) * axis + (0,)] = 0
                after[(slice(None),) * axis + (-1,)] = 0
            density = 0.25 * before + 0.5 * density + 0.25 * after
        self.open = self._light(density * strength)

    def _cell(self, p):
        i = np.floor((p - self.low) / self.size).astype(int)
        if self.period:
            i[:, :2] %= self.shape[:2]
        return i

    def _light(self, k):
        """The open share for every cell: cosine-weighted mean of the light left along 25 directions."""
        nx, ny, nz = self.shape
        X, Y, Z = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")
        total, weight = np.zeros(self.shape), 0.0
        reach = nz * self.size[2]
        for up, around in ((0.96, 1), (0.8, 8), (0.55, 8), (0.3, 8)):
            for q in range(around):
                a = 2 * np.pi * (q + 0.5 * (around > 1) * (up < 0.7)) / around
                flat = np.sqrt(1 - up * up)
                d = np.array([flat * np.cos(a), flat * np.sin(a), up])
                step = self.cell * 1.4
                depth = np.zeros(self.shape)
                for s in range(1, int(min(reach / up, 1.2) / step) + 1):
                    off = np.round(d * step * (s - 0.35) / self.size).astype(int)
                    x, y, z = X + off[0], Y + off[1], Z + off[2]
                    inside = z < nz
                    if self.period:
                        x, y = x % nx, y % ny
                    else:
                        inside &= (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
                    depth += np.where(inside, k[np.clip(x, 0, nx - 1), np.clip(y, 0, ny - 1), np.clip(z, 0, nz - 1)], 0.0) * step
                w = up * (1.0 if around == 1 else {0.8: 0.9, 0.55: 0.9, 0.3: 0.7}[up] / around * 2.2)
                total += w * np.exp(-depth)
                weight += w
        return total / weight

    def __call__(self, p):
        """Between cells the value is blended (three directions)."""
        g = (p - self.low) / self.size - 0.5
        i = np.floor(g).astype(int)
        f = g - i
        out = np.zeros(len(p))
        for c in range(8):
            o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
            j = i + o
            if self.period:
                j[:, :2] %= self.shape[:2]
            j = np.clip(j, 0, self.shape - 1)
            out += np.prod(np.where(o, f, 1 - f), 1) * self.open[j[:, 0], j[:, 1], j[:, 2]]
        return np.clip(out, 0.02, 1.0)


# ---------------------------------------------------------------------------------------------------------------- files
class Palette:
    """The colours: one row of 4 pixels a species and part, 64 columns of individuals. Values are linear reflectances; the picture is sRGB."""
    WIDE, HIGH, ROW = 64, 256, 4

    def __init__(self, rows):
        self.names = list(rows)
        self.rows = rows
        assert len(self.names) <= self.HIGH // self.ROW, "the palette is full"
        self.index = {n: i for i, n in enumerate(self.names)}

    def v(self, name):
        return (self.index[name] * self.ROW + self.ROW / 2) / self.HIGH

    def linear(self, name, u):
        stops = self.rows[name]["stops"]
        return np.stack([np.interp(u, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], -1)

    def save(self, folder):
        from PIL import Image
        picture = np.zeros((self.HIGH, self.WIDE, 3))
        u = (np.arange(self.WIDE) + 0.5) / self.WIDE
        for name, i in self.index.items():
            picture[i * self.ROW:(i + 1) * self.ROW] = self.linear(name, u)
        srgb = np.where(picture <= 0.0031308, picture * 12.92, 1.055 * np.maximum(picture, 1e-9) ** (1 / 2.4) - 0.055)
        Image.fromarray(np.clip(srgb * 255 + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(folder, "cover_palette.png"))
        rows = [{"row": i, "v": round(self.v(n), 6), "name": n, "what": self.rows[n].get("what", ""), "columns": self.rows[n].get("columns", "u 0: young or dark, u 1: old or browned"),
                 "mean_linear": [round(float(c), 4) for c in self.linear(n, u).mean(0)]} for n, i in self.index.items()]
        json.dump({"file": "cover_palette.png", "colour_space": "sRGB", "width": self.WIDE, "height": self.HIGH, "row_pixels": self.ROW, "filter": "bilinear, no mip maps, clamped", "rows": rows},
                  open(os.path.join(folder, "cover_palette.json"), "w"), indent=1)


def write_glb(path, name, parts, materials):
    doc = {"asset": {"version": "2.0", "generator": "cover_make.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}], "meshes": [{"name": name, "primitives": []}],
           "materials": [], "textures": [], "images": [], "samplers": [{"magFilter": 9729, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071}, {"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
           "accessors": [], "bufferViews": [], "buffers": [{"byteLength": 0}]}
    blob, size = [], 0

    def accessor(array, target, normalised=False):
        nonlocal size
        array = np.ascontiguousarray(array)
        data = array.tobytes()
        pad = -len(data) % 4
        doc["bufferViews"].append({"buffer": 0, "byteOffset": size, "byteLength": len(data), "target": target})
        blob.extend([data, b"\0" * pad])
        size += len(data) + pad
        a = {"bufferView": len(doc["bufferViews"]) - 1, "componentType": {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint8): 5121}[array.dtype],
             "count": len(array), "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[1 if array.ndim == 1 else array.shape[1]]}
        if normalised:
            a["normalized"] = True
        if target == 34962 and array.ndim == 2 and array.shape[1] == 3:
            a["min"], a["max"] = [float(v) for v in array.min(0)], [float(v) for v in array.max(0)]
        doc["accessors"].append(a)
        return len(doc["accessors"]) - 1

    def texture(uri, tiled):
        for i, t in enumerate(doc["textures"]):
            if doc["images"][t["source"]]["uri"] == uri:
                return i
        doc["images"].append({"uri": uri})
        doc["textures"].append({"source": len(doc["images"]) - 1, "sampler": 1 if tiled else 0})
        return len(doc["textures"]) - 1

    for key, p in parts.items():
        m = materials[key]
        pbr = {"metallicFactor": 0.0, "roughnessFactor": m.get("roughness", 0.6), "baseColorTexture": {"index": texture(m["texture"], m.get("tiled", False)), "texCoord": m.get("uv", 1)}}
        entry = {"name": m["name"], "pbrMetallicRoughness": pbr, "doubleSided": bool(m.get("double", True))}
        if m.get("normal"):
            entry["normalTexture"] = {"index": texture(m["normal"], True), "texCoord": m.get("uv", 1)}
        doc["materials"].append(entry)

        def y_up(v):
            return np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1).astype(np.float32)

        attributes = {"POSITION": accessor(y_up(p["position"]), 34962), "NORMAL": accessor(y_up(unit(p["normal"])), 34962), "TEXCOORD_0": accessor(p["uv0"].astype(np.float32), 34962),
                      "TEXCOORD_1": accessor(p["uv1"].astype(np.float32), 34962), "COLOR_0": accessor(np.clip(p["colour"] * 255 + 0.5, 0, 255).astype(np.uint8), 34962, True)}
        doc["meshes"][0]["primitives"].append({"attributes": attributes, "indices": accessor(p["index"].astype(np.uint32).reshape(-1), 34963), "material": len(doc["materials"]) - 1})
    doc["buffers"][0]["byteLength"] = size
    head = json.dumps(doc, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    with open(path + ".part", "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(head) + 8 + size))
        f.write(struct.pack("<II", len(head), 0x4E4F534A) + head)
        f.write(struct.pack("<II", size, 0x004E4942))
        for piece in blob:
            f.write(piece)
    os.replace(path + ".part", path)
