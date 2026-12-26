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
SIDEWAYS = 0.6                     # a pane that looks out to the side by more than this is bent one way only, as rolled glass is: a surface of the fourth degree changed the direction of its bend
                                   # inside the Testarossa's door window, and the straight tubes of a gantry ran through it as snakes
WHOLE = 0.97                       # unless so much of it does not lie on such a surface: the McLaren's door glass runs on round the corner behind it
BACK = 0.5                         # a pane that looks back by more than this is bent one way too, and laid on such a surface even where it stands off it by BACK_NEAR and turned from it by BACK_BEND, if
BACK_NEAR, BACK_WHOLE = 0.050, 0.80   # BACK_WHOLE of it is so near: the Golf's rear window is flat across its middle half in the model and turns 44 degrees at its ends, and clouds in it were drawn out
BACK_BEND = math.cos(math.radians(55))   # to smoke. Only its normals change.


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


def surface(points, weights, way, degree=4):
    """The smooth surface through a sheet that looks along way: a function of points that gives how far each lies from it and its normal there. degree: the highest power; second for
    few corners."""
    middle = np.average(points, axis=0, weights=weights)
    a = np.cross(way, (0.0, 1.0, 0.0) if abs(way[1]) < 0.9 else (1.0, 0.0, 0.0))
    a /= np.linalg.norm(a)
    b = np.cross(way, a)
    x, y = (points - middle) @ a, (points - middle) @ b
    sx, sy = max(np.abs(x).max(), 1e-3), max(np.abs(y).max(), 1e-3)
    terms = [q for q in TERMS if sum(q) <= degree and (len(points) >= 40 or sum(q) < 3)]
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


def smooth(positions, normals, triangles, panes=None):
    """The panes' triangles, the normals of their three corners, and a line on each pane: (which triangles, (n, 3, 3), [what was found]). panes: a list that gets each pane's corners, the way
    it looks and its smooth surface (car_bands.py)."""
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
            back_ = way[2] > BACK
            for degree in (2, 4) if abs(way[0]) > SIDEWAYS or back_ else (4,):
                near, bend, whole = (BACK_NEAR, BACK_BEND, BACK_WHOLE) if back_ and degree == 2 else (NEAR, BEND, WHOLE)
                good = sheet
                for _ in range(5):
                    used, back = np.unique(t[good], return_inverse=True)
                    weight = np.bincount(back.ravel(), np.repeat(size[good], 3), len(used)) + 1e-9
                    # Between the corners too: a pane with three rows of them left a surface of the fourth degree room to wriggle (the McLaren's rear window, 17 degrees off).
                    q = corner[good]
                    between = np.vstack([q.mean(1), (q[:, 0] + q[:, 1]) / 2, (q[:, 1] + q[:, 2]) / 2, (q[:, 2] + q[:, 0]) / 2])
                    at = surface(np.vstack([p[used], between]), np.r_[weight, np.tile(size[good], 4)], way, degree)
                    off, there = at(corner[sheet])
                    flat = np.einsum("ij,ij->i", at(corner[sheet].mean(1))[1], face[sheet])
                    good = sheet[(np.abs(off) < near).all(1) & (flat > bend)]
                    if size[good].sum() < 0.5 * size[sheet].sum():
                        break
                share = size[good].sum() / size[sheet].sum()
                if share > whole:
                    break
            if share < 0.5:
                said.append(f"{size[sheet].sum():.2f} m2 left as it is, only {100 * share:.0f} % of it on one surface")
                continue
            if panes is not None:
                panes.append((corner[sheet], way, at))
            there = at(corner[good])[1]
            turn = np.degrees(np.arccos(np.clip(np.einsum("ijk,ijk->ij", there, new[good]), -1, 1)))
            order = np.argsort(turn.max(1))
            reach = np.cumsum(size[good][order]) / size[good].sum()
            said.append(f"{size[sheet].sum():.2f} m2: normals turned by {turn.max(1)[order][np.searchsorted(reach, 0.5)]:.1f} degrees over half of it, {turn.max(1)[order][min(np.searchsorted(reach, 0.9), len(order) - 1)]:.0f} over the worst tenth")
            new[good], chosen[good] = there, True
    return chosen, new, said


HALF = 0.15        # metres to either side of the car's middle over which a fold is spread


def unfold(positions, normals, triangles, step=0.01):
    """The normals of paint that was modelled as two halves meeting at an angle on the car's middle line: bonnets of cars that have no crease there mirrored the sky in two pieces with a ruler's
    line between (0.93). Where the sideways lean jumps from one side to the other it runs evenly instead, from what it is HALF away from the middle to nothing on it; what is evenly round already,
    and what is small (a vent, a rolled edge), keeps its shape. No corner moves. Returns the new normals and, along the car, how large the jump was (metres, degrees)."""
    p, n, t = np.array(positions, float), np.array(normals, float), np.asarray(triangles, np.int64)
    # The fold's own place: the model's middle is not always the car's (the Clio's lies 12 mm to the right).
    upward = (np.abs(p[:, 0]) < 0.04) & (n[:, 1] > 0.9) & (np.abs(n[:, 0]) > 0.005) & (np.abs(n[:, 0]) < 0.09)
    places, times = np.unique(np.round(p[upward, 0] * 1000).astype(int), return_counts=True)
    both = [min((n[upward, 0][np.round(p[upward, 0] * 1000).astype(int) == x] > 0).sum(), (n[upward, 0][np.round(p[upward, 0] * 1000).astype(int) == x] < 0).sum()) for x in places]
    middle = places[int(np.argmax(both))] / 1000 if len(places) and max(both) > 3 else 0.0
    p[:, 0] -= middle
    far = HALF + 0.02
    rows = np.concatenate([p[t], n[t]], 2)
    rows = rows[(rows[..., 0].min(1) < far) & (rows[..., 0].max(1) > -far) & (rows[..., 4].min(1) > 0.6)]
    strewn = []
    while len(rows):                                                   # points all over these faces, with the normal that shades them
        edge = np.linalg.norm(np.roll(rows[..., :3], -1, axis=1) - rows[..., :3], axis=2)
        done = edge.max(1) < 0.8 * step
        strewn.append(rows[done].mean(1))
        rows, edge = rows[~done], edge[~done]
        k, i = edge.argmax(1), np.arange(len(rows))
        a, b, c = rows[i, k], rows[i, (k + 1) % 3], rows[i, (k + 2) % 3]
        rows = np.concatenate([np.stack([a, (a + b) / 2, c], 1), np.stack([(a + b) / 2, b, c], 1)])
        rows = rows[(rows[..., 0].min(1) < far) & (rows[..., 0].max(1) > -far)]
    q = np.concatenate(strewn) if strewn else np.zeros((0, 6))
    if not len(q):
        return n, []
    lean = q[:, 3] / np.maximum(np.linalg.norm(q[:, 3:], axis=1), 1e-9)
    low, wide = q[:, 2].min(), round(far / step)
    long = int((q[:, 2].max() - low) / (2 * step)) + 1
    cell = lambda x, z: (np.clip(np.floor(x / step).astype(int) + wide, 0, 2 * wide - 1), np.clip(((z - low) / (2 * step)).astype(int), 0, long - 1))
    at = cell(q[:, 0], q[:, 2])
    top = np.full((2 * wide, long), -np.inf)
    np.maximum.at(top, at, q[:, 1])
    good = q[:, 1] > top[at] - 0.004                                   # the outer skin alone
    total, count = np.zeros_like(top), np.zeros_like(top)
    np.add.at(total, (at[0][good], at[1][good]), lean[good])
    np.add.at(count, (at[0][good], at[1][good]), 1.0)
    with np.errstate(all="ignore"):
        found = np.where(count > 0, total / count, np.nan)
        shifted = np.stack([np.pad(found, ((0, 0), (4, 4)), constant_values=np.nan)[:, 4 + d:4 + d + long] for d in range(-4, 5)])
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            usual = np.nanmedian(shifted, axis=0)                      # a hand's breadth along the car: details do not count
    known = np.isfinite(usual)
    z = np.arange(long)
    usual = np.stack([np.interp(z, z[k], row[k]) if k.any() else np.zeros(long) for row, k in zip(usual, known)])
    even = lambda row: np.convolve(np.pad(row, 2, mode="edge"), np.ones(5) / 5, "valid")
    edge = round(HALF / step)
    right, left = even(usual[wide + edge]), even(usual[wide - 1 - edge])
    near = np.minimum(usual[wide + 1:wide + 4].mean(0), -usual[wide - 4:wide - 1].mean(0))          # the lean two and a half centimetres from the middle, both ways outwards
    jump = near - (right - left) / 2 * 0.025 / HALF                    # over what an even curve has there
    # A steeper one is a thing that stands there (an aerial), not a fold.
    share = np.clip((jump - math.sin(math.radians(0.15))) / math.sin(math.radians(0.25)), 0, 1) * (near < math.sin(math.radians(5.5))) * (known[wide + 1:wide + 4].any(0) & known[wide - 4:wide - 1].any(0))
    share = even(share)
    mine = np.flatnonzero((np.abs(p[:, 0]) < HALF) & (n[:, 1] > 0.7) & (p[:, 2] > low) & (p[:, 2] < low + 2 * step * long))
    i, j = cell(p[mine, 0], p[mine, 2])
    mine, i, j = (a[p[mine, 1] > top[i, j] - 0.008] for a in (mine, i, j))
    x = p[mine, 0]
    even_lean = np.where(x > 0, right[j], -left[j]) * np.abs(x) / HALF * np.sign(x)
    # The profile between the cells' middles, never across the car's middle.
    side = np.where(x > 0, 1, -1)
    u = np.maximum(np.abs(x) / step - 0.5, 0.0)
    k = np.floor(u).astype(int)
    row = lambda m: np.where(side > 0, wide + m, wide - 1 - m).clip(0, 2 * wide - 1)
    profile = usual[row(k), j] * (1 - u + k) + usual[row(k + 1), j] * (u - k)
    small = np.abs(n[mine, 0] - np.where(np.abs(x) < 0.004, 0.0, profile)) > math.sin(math.radians(6.0))                  # a rolled edge, a badge's foot: it turns with the skin round it
    change = np.where(small, np.where(np.abs(x) < 0.004, 0.0, even_lean - profile), even_lean - n[mine, 0])
    n[mine, 0] += share[j] * change
    n[mine] /= np.linalg.norm(n[mine], axis=1, keepdims=True)
    folds = [(low + 2 * step * (k + 0.5), math.degrees(2 * near[k])) for k in range(long) if share[k] > 0.5]
    return n, folds
