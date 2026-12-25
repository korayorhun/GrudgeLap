"""The ground's height where the structures stand, as it is drawn (terrain.py's heights.npz: metres, one figure a metre, rows from north to south). Metres, y up, z south."""
import os
import numpy as np

SRC = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Import", "World", "Terrain", "heights.npz")); HALF = 1100
_T = []


def around(x, z, r):
    """A function height(x, z). The whole country is in the grid, so the place and the radius r only say where the caller will ask."""
    from scipy.ndimage import map_coordinates
    if not _T: _T.append(np.load(SRC)["drawn"].astype(float))

    def height(a, b):
        a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
        return map_coordinates(_T[0], [b.reshape(-1) + HALF, a.reshape(-1) + HALF], order=1, mode="nearest").reshape(a.shape)
    return height
