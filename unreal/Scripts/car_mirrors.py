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
