"""The ground beside the asphalt as it is drawn, for the plants that stand in it (scatter.py).

The gravel there is a mesh of its own (road_edge.py, shoulders.glb) that lies up to eight centimetres over the terrain, its stones are raised out of it while the game runs (road_relief.py), and the asphalt's
rim is broken off inwards by a hand's breadth to half a metre, as the road's maps say (road_maps.py). Until 0.98 the plants took their heights from the terrain alone, and of the twelve thousand seedlings in the
first foot beside the road next to none was to be seen: they stood under the gravel.

    shoulder = Shoulder(home, frames, column)          # home: Import/World; frames: the rows of frames.f32 whose road lies on the ground; column: name -> number of its columns
    y = shoulder.height(x, z)                          # the gravel's surface at places east and south, nan where the shoulder's mesh does not reach
    b = shoulder.bitten(path, side, s, reach)          # metres of asphalt that are missing from its edge inwards all the way from s - reach to s + reach along a path; side: 1 right, -1 left
"""
import os

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

from leaf_wood import read

try:
    from road_edge import hollow
    from road_relief import Relief
except ImportError:                                    # a road without raised stones: its gravel is drawn as its mesh lies
    Relief = None

SECTIONS, WIDE, LONG = 6, 11.0, 88.0                   # the road's maps: how many there are, metres across and along
WHOLE = 0.54                                           # their height over which the asphalt is whole (0.71 on the lanes, 0.28 in the gravel; road_shaders.py, Rim)
INWARDS = 0.95                                         # metres from the edge in which a break is looked for


def numbers(doc, blob, number, kind, a_piece):
    """An accessor's numbers in rows of three; a_piece: how many of them its count means each time."""
    accessor = doc["accessors"][number]
    begin = doc["bufferViews"][accessor["bufferView"]].get("byteOffset", 0) + accessor.get("byteOffset", 0)
    return np.frombuffer(blob, kind, accessor["count"] * a_piece, begin).reshape(-1, 3)


class Shoulder:
    def __init__(self, home, frames, column):
        self.frames, self.column = np.asarray(frames, np.float64), column
        self.road = cKDTree(np.stack([self.frames[:, column["x"]], -self.frames[:, column["z"]]], 1))
        self.relief = Relief() if Relief else None
        mesh, self.corners = os.path.join(home, "Road", "shoulders.glb"), None
        if os.path.exists(mesh):
            doc, blob = read(mesh)
            corners = []
            for primitive in (p for m in doc["meshes"] for p in m["primitives"]):
                kind = {5123: np.uint16, 5125: np.uint32}[doc["accessors"][primitive["indices"]]["componentType"]]
                corners.append(numbers(doc, blob, primitive["attributes"]["POSITION"], np.float32, 3)[numbers(doc, blob, primitive["indices"], kind, 1)].astype(np.float64))
            self.corners = np.concatenate(corners)
            self.middles = cKDTree(self.corners[:, :, [0, 2]].mean(1))
        # How far the asphalt is broken off along the six maps, to the centimetre: [map][0 left, 1 right].
        self.breaks = []
        for k in range(SECTIONS):
            picture = os.path.join(home, "Road", f"T_Road_Section{k}_Data.png")
            if not os.path.exists(picture):
                self.breaks = None
                break
            high = np.asarray(Image.open(picture))[..., 1]
            cell = WIDE / high.shape[1]
            deep = int(INWARDS / cell)
            sides = []
            for rim in (high[:, :deep], high[:, ::-1][:, :deep]):
                whole = ndimage.binary_opening(rim > 255.0 * WHOLE, np.ones((5, 5)))       # single stones in the gravel are not the road
                sides.append(np.where(whole.any(1), whole.argmax(1), deep) * cell)
            self.breaks.append(sides)
        paths = np.asarray(frames)[:, column["path"]].astype(int)
        whole = [self.frames[paths == k, column["distance"]].max() if (paths == k).any() else LONG for k in range(4)]
        self.span = np.array([w / max(1, round(w / LONG)) for w in whole])

    def place(self, x, z):
        """The nearest frame's path, and metres along it, out from the asphalt's edge, and the side (1 right, -1 left)."""
        f, c = self.frames[self.road.query(np.stack([x, z], 1))[1]], self.column
        dx, dz = x - f[:, c["x"]], -z - f[:, c["z"]]
        across = dx * f[:, c["lx"]] + dz * f[:, c["lz"]]
        side = np.where(across < 0.0, -1.0, 1.0)
        return f, f[:, c["path"]].astype(int), f[:, c["distance"]] + dx * f[:, c["tx"]] + dz * f[:, c["tz"]], np.abs(across) - f[:, c["halfWidth"]], side

    def height(self, x, z):
        x, z = np.asarray(x, np.float64), np.asarray(z, np.float64)
        out = np.full(len(x), np.nan)
        if self.corners is None:
            return out
        here = np.stack([x, z], 1)
        near = np.flatnonzero(np.isfinite(self.middles.query(here, distance_upper_bound=1.2)[0]))
        for part in np.array_split(near, len(near) // 40000 + 1):
            # The highest of the triangles over or under a place.
            a, b, c = np.moveaxis(self.corners[self.middles.query(here[part], k=40)[1]], 2, 0)
            u, v, w = b - a, c - a, here[part][:, None] - a[..., [0, 2]]
            area = u[..., 0] * v[..., 2] - v[..., 0] * u[..., 2]
            area = np.where(np.abs(area) < 1e-9, np.nan, area)
            s, t = (w[..., 0] * v[..., 2] - v[..., 0] * w[..., 1]) / area, (u[..., 0] * w[..., 1] - w[..., 0] * u[..., 2]) / area
            inside = (s > -1e-3) & (t > -1e-3) & (s + t < 1.001)
            top = np.where(inside, a[..., 1] + s * u[..., 1] + t * v[..., 1], -np.inf).max(1)
            out[part] = np.where(np.isfinite(top), top, np.nan)
        on = near if self.relief is None else np.flatnonzero(np.isfinite(out))
        if not len(on):
            return out
        f, path, s, d, side = self.place(x[on], z[on])
        if self.relief is None:
            # The broken rim is then only a picture on the asphalt, under which that road's strip ends.
            under, c = (d < 0.0) & (d > -INWARDS), self.column
            level = f[:, c["y"]] + (s - f[:, c["distance"]]) * f[:, c["ty"]] + side * (f[:, c["halfWidth"]] + d) * f[:, c["ly"]]
            out[on[under]] = level[under]
            return out
        flat = np.flatnonzero((d > -0.66) & (d < 2.9))
        # A plant's foot covers a palm of the stones, so it stands on their mean and not on the one that lies there.
        mean = np.zeros(len(flat))
        for along in (-0.05, 0.0, 0.05):
            for outwards in (-0.05, 0.0, 0.05):
                mean += self.relief.gravel(path[flat], s[flat] + along, d[flat] + outwards, side[flat], x[on][flat], z[on][flat]) / 9000.0
        out[on[flat]] += mean + hollow(d[flat])
        return out

    def bitten(self, path, side, s, reach):
        if self.breaks is None:
            return np.zeros(len(s))
        least = np.full(len(s), np.inf)
        for step in np.arange(-reach, reach + 0.02, 0.04):
            # Which map lies there, and whether it is turned round: road_shaders.py, Section.
            span = self.span[path]
            n = np.floor((s + step) / span)
            f = (s + step) / span - n
            n = n + 5.0 * path + 6.0
            turn = np.floor(n / 6.0)
            number = np.mod(5.0 - (n - 6.0 * turn) + 2.0 * turn, 6.0).astype(int)
            mirrored, backwards = np.mod(n * 0.618034 + 0.13, 1.0) >= 0.5, np.mod(n * 0.754878 + 0.41, 1.0) >= 0.5
            right, f = (side > 0) ^ mirrored, np.where(backwards, 1.0 - f, f)
            for k in range(SECTIONS):
                for hand in (0, 1):
                    m = (number == k) & (right == bool(hand))
                    if m.any():
                        line = self.breaks[k][hand]
                        least[m] = np.minimum(least[m], line[np.clip((f[m] * len(line)).astype(int), 0, len(line) - 1)])
        return least
