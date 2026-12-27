"""The outer mirrors' glass of a car model, as panes of their own (0.90).

A model's mirrors are part of its body, their glass turned as its maker left it: from the seat they showed the car's own flank, or the inside of their housing (the
Testarossa's faces forwards). The game shows the road behind in them instead (AGlpGame::ShowSideMirrors), for which each needs a mesh of its own that looks at the driver, and
texture coordinates it can aim by: metres from the glass's middle, u to the driver's right and v down.

The car's frame is that of its model: x right, y up, z back, metres. A pane lies a millimetre over the model's own glass.
"""
import numpy as np

# The material a model's mirror glass has. GLP_WingGlass is what a mirror made for the game is given.
MATERIALS = {
    "flat12": ("mirror",), "v8": ("mirrors",), "hothatch": ("GLP_Paint", "GLP_PaintTex", "GLP_PaintFlat"), "five": ("Chrome_Detail",), "turbohatch": ("Mirror",), "saloon": ("Chrome",),
    "fleet": ("mat_chrome",), "458": ("SideMirrorsReflective.000",), "brz": ("mirror",), "clio": ("Enjoliveurs", "material_0"),
}
OVER = 0.001         # how far the pane lies over the model's glass
FLAT = 0.9           # cosine between a piece of the glass and the whole of it: a convex mirror, not its bezel
AREA = 0.005, 0.03   # square metres a mirror's glass can have
TALL = 1.2           # its height over its width at the most: a strip of the painted door frame is taller
# The black rubber edge of a glass that stands in painted metal: without it the paint ran up to the glass, and the mirror read as a coloured outline round a hole. How far the edge reaches over
# the glass and over the housing, and how far it stands out there (metres). The Testarossa's housing is a flat frame 1.2 mm over the pane, the others' glass lies deep in its shell, but
# for the Clio's, whose rim runs into the shell's wall: the two showed through each other in teeth.
EDGE = {"flat12": (0.0052, 0.0040, 0.0024), "458": (0.0060, 0.0008, 0.0016), "brz": (0.0055, 0.0008, 0.0016), "turbohatch": (0.0050, 0.0008, 0.0016), "hothatch": (0.0045, 0.0008, 0.0016),
        "clio": (0.0050, 0.0030, 0.0024)}


def patches(triangles):
    """The connected pieces of a set of triangles: a label for each."""
    points = np.round(triangles.reshape(-1, 3) / 0.0005).astype(np.int64)
    _, corner = np.unique(points, axis=0, return_inverse=True)
    corner = corner.reshape(-1, 3)
    label = np.arange(corner.max() + 1)
    while True:
        least = label[corner].min(axis=1)
        new = label.copy()
        np.minimum.at(new, corner.ravel(), np.repeat(least, 3))
        if (new == label).all():
            return label[corner[:, 0]]
        label = new


def edge(points, normals, index, key):
    """The rubber round a pane of find(): (positions, normals, indices), or None for a car whose housing is dark already."""
    if key not in EDGE:
        return None
    over, beyond, proud = EDGE[key]
    whole = normals.mean(axis=0)
    whole /= np.linalg.norm(whole)
    right = np.cross([0.0, 1.0, 0.0], whole)
    right /= np.linalg.norm(right)
    down = np.cross(right, whole)
    middle = points.mean(axis=0)
    flat = np.stack([(points - middle) @ right, (points - middle) @ down], axis=1)
    # The glass is slightly domed and may lean against its mean normal: its height as a quadratic of the place.
    terms = lambda q: np.stack([np.ones(len(q)), q[:, 0], q[:, 1], q[:, 0] ** 2, q[:, 0] * q[:, 1], q[:, 1] ** 2], axis=1)
    dome, *_ = np.linalg.lstsq(terms(flat), (points - middle) @ whole, rcond=1e-8)
    # The outline: the sides that only one triangle has, walked round.
    sides = np.concatenate([index[:, [0, 1]], index[:, [1, 2]], index[:, [2, 0]]])
    _, first, count = np.unique(np.sort(sides, axis=1), axis=0, return_index=True, return_counts=True)
    after = {int(a): int(b) for a, b in sides[first[count == 1]]}
    way = [next(iter(after))]
    while after.get(way[-1]) not in (None, way[0]) and len(way) <= len(after):
        way.append(after[way[-1]])
    if len(way) < 6:
        return None
    line = flat[way]
    # Its corners rounded as rubber lies: even steps, then a mean over a few millimetres.
    steps = np.linalg.norm(np.roll(line, -1, axis=0) - line, axis=1)
    run = np.r_[0.0, np.cumsum(steps)]
    n = max(48, int(run[-1] / 0.0025))
    at = np.linspace(0.0, run[-1], n, endpoint=False)
    line = np.stack([np.interp(at, run, np.r_[line[:, k], line[:1, k]]) for k in (0, 1)], axis=1)
    weight = np.exp(-0.5 * (np.arange(-4, 5) / 1.6) ** 2)
    line = sum(w * np.roll(line, k, axis=0) for k, w in zip(range(-4, 5), weight / weight.sum()))
    along = np.roll(line, -1, axis=0) - np.roll(line, 1, axis=0)
    outward = np.stack([along[:, 1], -along[:, 0]], axis=1)
    outward /= np.linalg.norm(outward, axis=1, keepdims=True)
    if ((line - line.mean(axis=0)) * outward).sum() < 0:
        outward = -outward
    rows, slopes = [], []
    for reach, height, lean in ((-over, 0.0001, -1.1), (-over + 0.0008, 0.65 * proud, -0.8), (-over + 0.0022, proud, -0.15), (beyond - 0.0014, proud, 0.15), (beyond - 0.0004, 0.72 * proud, 0.8), (beyond, 0.45 * proud, 1.1)):
        q = line + outward * reach
        rows.append(middle + q[:, :1] * right + q[:, 1:] * down + (terms(q) @ dome + height)[:, None] * whole)
        slopes.append(np.cos(lean) * whole + np.sin(lean) * (outward[:, :1] * right + outward[:, 1:] * down))
    i, j = np.meshgrid(np.arange(len(rows) - 1), np.arange(n), indexing="ij")
    a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + j, (i + 1) * n + (j + 1) % n
    faces = np.concatenate([np.stack([a, b, d], axis=-1).reshape(-1, 3), np.stack([a, d, c], axis=-1).reshape(-1, 3)])
    position, normal = np.concatenate(rows), np.concatenate(slopes)
    wrong = np.einsum("ij,ij->i", np.cross(position[faces[:, 1]] - position[faces[:, 0]], position[faces[:, 2]] - position[faces[:, 0]]), normal[faces].sum(axis=1)) < 0
    faces[wrong] = faces[wrong][:, ::-1]
    return position, normal, faces


def find(triangles, materials, key, eye):
    """The panes of a car: [(side, positions, normals, uv, indices)], side -1 the left mirror and 1 the right. triangles (n, 3, 3) in the car's frame, materials their names."""
    middle = triangles.mean(axis=1)
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    area = np.linalg.norm(normal, axis=1) / 2
    normal = normal / np.maximum(2 * area, 1e-12)[:, None]
    # Whichever way it was wound, the glass is meant to be seen from behind.
    normal *= np.where(normal[:, 2] < 0, -1.0, 1.0)[:, None]
    glass = np.isin(materials, MATERIALS.get(key, ()) + ("GLP_WingGlass",))
    near = (middle[:, 2] < eye[2] - 0.1) & (middle[:, 2] > eye[2] - 1.1) & (middle[:, 1] > eye[1] - 0.45) & (middle[:, 1] < eye[1] + 0.2) & (normal[:, 2] > 0.7) & (area > 0)
    made = []
    for side in (-1, 1):
        at = np.flatnonzero(glass & near & (middle[:, 0] * side > 0.62))
        if not len(at):
            continue
        best = None
        labels = patches(triangles[at])
        for label in np.unique(labels):
            piece = at[labels == label]
            whole = (normal[piece] * area[piece, None]).sum(axis=0)
            whole /= np.linalg.norm(whole)
            piece = piece[normal[piece] @ whole > FLAT]
            size = area[piece].sum()
            wide, tall = np.ptp(triangles[piece].reshape(-1, 3), axis=0)[:2]
            if AREA[0] <= size <= AREA[1] and tall < TALL * wide and (best is None or size > best[0]):
                best = size, piece, whole
        if best is None:
            continue
        _, piece, whole = best
        right = np.cross([0.0, 1.0, 0.0], whole)      # the pane's horizontal, to the driver's right
        right /= np.linalg.norm(right)
        down = np.cross(right, whole)
        faces = triangles[piece].copy()
        turned = np.einsum("ij,ij->i", np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), normal[piece]) < 0
        faces[turned] = faces[turned][:, ::-1]
        points, index = np.unique(np.round(faces.reshape(-1, 3), 5), axis=0, return_inverse=True)
        smooth = np.zeros_like(points)
        np.add.at(smooth, index.ravel(), np.repeat(normal[piece] * area[piece, None], 3, axis=0))
        smooth /= np.maximum(np.linalg.norm(smooth, axis=1, keepdims=True), 1e-12)
        across, along = points @ right, points @ down
        uv = np.stack([across - (across.min() + across.max()) / 2, along - (along.min() + along.max()) / 2], axis=1)
        made.append((side, points + whole * OVER, smooth, uv, index.reshape(-1, 3)))
    return made
