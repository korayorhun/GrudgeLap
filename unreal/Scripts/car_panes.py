"""Window panes that mirror the land as glass does (0.92), for prepare_model_car.py.

The cars' models have a few hundred corners to a window, and the normals at those corners are off the pane's true curve by two to five degrees, more along the edge, where a corner shares its
normal with the rounded rim and carries that bend a hand's breadth into the pane. On paint nobody sees it; a window mirrors the sky and the ridges, and there it looked like crumpled foil.
Here each pane gets the normals of one smooth surface laid through its corners. The corners stay where they are, and the rim keeps its own normals.

Only numpy: Blender's Python, which reads this folder too, has no scipy."""
import math

import numpy as np

LEAST = 0.05                       # square metres: anything smaller is a lamp's cover or a quarter light's corner
NEAR = 0.012                       # metres from the smooth surface: a pane is no exact polynomial, and a patch left with its old normals would show more than the difference does
BEND = math.cos(math.radians(25))  # a face more inclined than this towards the surface belongs to the rim
TERMS = [(i, j) for i in range(5) for j in range(5 - i)]


def pieces(positions, triangles):
    """The connected piece each triangle belongs to; corners within a tenth of a millimetre are one."""
    _, weld = np.unique(np.round(positions * 1e4).astype(np.int64), axis=0, return_inverse=True)
    t = weld.ravel()[triangles]
    label = np.arange(int(t.max()) + 1)
    while True:
        low = label.copy()
        np.minimum.at(low, t.ravel(), np.repeat(label[t].min(1), 3))
        low = low[low]
        if (low == label).all():
            return label[t[:, 0]]
        label = low


def surface(points, weights, way):
    """The smooth surface through a sheet that looks along way: a function of points that gives how far each lies from it and its normal there. Fourth degree, second for few corners."""
    middle = np.average(points, axis=0, weights=weights)
    a = np.cross(way, (0.0, 1.0, 0.0) if abs(way[1]) < 0.9 else (1.0, 0.0, 0.0))
    a /= np.linalg.norm(a)
    b = np.cross(way, a)
    x, y = (points - middle) @ a, (points - middle) @ b
    sx, sy = max(np.abs(x).max(), 1e-3), max(np.abs(y).max(), 1e-3)
    terms = [q for q in TERMS if len(points) >= 40 or sum(q) < 3]
    rows = np.stack([(x / sx) ** i * (y / sy) ** j for i, j in terms], 1) * np.sqrt(weights)[:, None]
    # A little pull towards nothing, more for the higher powers: a narrow or half empty pane would otherwise curl up between its corners.
    pull = np.diag([1e-3 * math.sqrt(weights.sum()) * (i + j) for i, j in terms])
    c = np.linalg.lstsq(np.vstack([rows, pull]), np.r_[(points - middle) @ way * np.sqrt(weights), np.zeros(len(terms))], rcond=None)[0]

    def at(q):
        u, v = (q - middle) @ a / sx, (q - middle) @ b / sy
        off = (q - middle) @ way - sum(k * u ** i * v ** j for k, (i, j) in zip(c, terms))
        du = sum(k * i * u ** (i - 1) * v ** j for k, (i, j) in zip(c, terms) if i) / sx
        dv = sum(k * j * u ** i * v ** (j - 1) for k, (i, j) in zip(c, terms) if j) / sy
        n = way - np.multiply.outer(du, a) - np.multiply.outer(dv, b)
        return off, n / np.linalg.norm(n, axis=-1, keepdims=True)
    return at


def smooth(positions, normals, triangles):
    """The panes' triangles, the normals of their three corners, and a line on each pane: (which triangles, (n, 3, 3), [what was found])."""
    p, t = np.asarray(positions, float), np.asarray(triangles, np.int64)
    corner = p[t]
    face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    size = np.linalg.norm(face, axis=1) / 2
    face /= np.maximum(2 * size, 1e-14)[:, None]
    new, chosen, said = np.asarray(normals, float)[t], np.zeros(len(t), bool), []
    label = pieces(p, t)
    for one in np.unique(label):
        left = np.flatnonzero(label == one)
        for _ in range(4):                                             # a pane with its inner face, or two windows in one piece: sheet by sheet
            if size[left].sum() < LEAST:
                break
            # The sheet: what looks roughly the way of the largest share of the piece.
            ways = [size[left] @ face[left], *face[left[np.argsort(-size[left])[:12]]]]
            ways = [w / np.linalg.norm(w) for w in ways if np.linalg.norm(w) > 1e-6]
            way = max(ways, key=lambda w: size[left[face[left] @ w > 0.6]].sum())
            for _ in range(3):
                way = size[left] * (face[left] @ way > 0.6) @ face[left]
                way /= np.linalg.norm(way)
            sheet = left[face[left] @ way > 0.6]
            left = np.setdiff1d(left, sheet)
            if size[sheet].sum() < LEAST:
                continue
            good = sheet
            for _ in range(5):
                used, back = np.unique(t[good], return_inverse=True)
                weight = np.bincount(back.ravel(), np.repeat(size[good], 3), len(used)) + 1e-9
                # Between the corners too: a pane with three rows of them left a surface of the fourth degree room to wriggle (the McLaren's rear window, 17 degrees off).
                q = corner[good]
                between = np.vstack([q.mean(1), (q[:, 0] + q[:, 1]) / 2, (q[:, 1] + q[:, 2]) / 2, (q[:, 2] + q[:, 0]) / 2])
                at = surface(np.vstack([p[used], between]), np.r_[weight, np.tile(size[good], 4)], way)
                off, there = at(corner[sheet])
                flat = np.einsum("ij,ij->i", at(corner[sheet].mean(1))[1], face[sheet])
                good = sheet[(np.abs(off) < NEAR).all(1) & (flat > BEND)]
                if size[good].sum() < 0.5 * size[sheet].sum():
                    break
            share = size[good].sum() / size[sheet].sum()
            if share < 0.5:
                said.append(f"{size[sheet].sum():.2f} m2 left as it is, only {100 * share:.0f} % of it on one surface")
                continue
            there = at(corner[good])[1]
            turn = np.degrees(np.arccos(np.clip(np.einsum("ijk,ijk->ij", there, new[good]), -1, 1)))
            order = np.argsort(turn.max(1))
            reach = np.cumsum(size[good][order]) / size[good].sum()
            said.append(f"{size[sheet].sum():.2f} m2: normals turned by {turn.max(1)[order][np.searchsorted(reach, 0.5)]:.1f} degrees over half of it, {turn.max(1)[order][min(np.searchsorted(reach, 0.9), len(order) - 1)]:.0f} over the worst tenth")
            new[good], chosen[good] = there, True
    return chosen, new, said
