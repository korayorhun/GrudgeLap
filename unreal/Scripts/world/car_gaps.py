"""The dark lines round a car's doors, for car_outside.py (0.93).

On some models a door's gap is a slit of one to three millimetres between two rolled edges: from a few metres away that is less than a pixel, and what one saw was the sky on the rolled edges, a door
outlined in white thread, or a thread that came and went. On photographs the gap is a dark line four to five millimetres wide. Here a matt black ribbon of that width lies over the slit, a third of a
millimetre over the skin; the rolled edges beside it stay, as the light edge that a real shut line has.

LINES names the gaps by a few points read off the flank, (z, y) in the car's frame; follow() finds the slit itself near that line, by how deep the skin falls away there. The left side is the same
line on its own skin."""
import math

import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

CELL = 0.0005
WIDE = 0.005
LIFT = 0.0003
STEP = 0.006          # between two pairs of corners along the ribbon
BESIDE = 0.013        # how far from the line read off the slit is looked for

LINES = {
    "brz": [[(0.681, 0.270), (0.709, 0.115), (0.683, -0.025), (0.615, -0.175), (0.541, -0.340)], [(0.545, -0.342), (0.355, -0.365), (-0.100, -0.369), (-0.579, -0.371)],
            [(-0.541, 0.191), (-0.589, 0.111), (-0.605, 0.035), (-0.602, -0.120), (-0.581, -0.369)]],
    "fleet": [[(1.793, 0.350), (1.765, 0.249), (1.679, 0.089), (1.499, -0.031), (1.379, -0.181), (1.321, -0.371)], [(0.675, 0.312), (0.625, 0.139), (0.621, -0.061), (0.635, -0.385)],
              [(-0.455, 0.226), (-0.501, 0.069), (-0.507, -0.081), (-0.495, -0.321), (-0.471, -0.403)]],
    "turbohatch": [[(0.765, 0.415), (0.744, 0.250), (0.745, 0.100), (0.747, -0.065), (0.732, -0.185), (0.696, -0.290), (0.645, -0.378)], [(0.648, -0.379), (0.300, -0.384), (-0.523, -0.392)],
                   [(-0.519, 0.298), (-0.546, 0.145), (-0.546, -0.065), (-0.534, -0.305), (-0.525, -0.391)]],
    "458": [[(0.283, 0.236), (0.355, 0.136), (0.361, 0.016), (0.334, -0.134), (0.289, -0.299), (0.208, -0.389)], [(0.212, -0.388), (-0.041, -0.407), (-0.867, -0.428)],
            [(-0.845, 0.145), (-0.893, 0.046), (-0.896, -0.134), (-0.881, -0.314), (-0.869, -0.427)]],
    "v8": [[(0.276, -0.190), (0.132, -0.343), (-0.012, -0.466)], [(-0.903, 0.152), (-0.978, 0.062), (-1.060, -0.034)]],
    "flat12": [[(-0.758, 0.170), (-0.809, 0.099), (-0.833, -0.006), (-0.836, -0.186), (-0.833, -0.388)]],
}


class Skin:
    """The flank seen from the right along a line: its outer height over a grid of half millimetres, known within three centimetres of the line. u runs forwards, v up."""

    def __init__(self, tri, line):
        near = cKDTree(line)
        q = np.stack([-tri[..., 2], tri[..., 1], tri[..., 0]], -1)
        middle = q[..., :2].mean(1)
        size = np.linalg.norm(q[..., :2] - middle[:, None], axis=2).max(1)
        q = q[(near.query(middle)[0] < size + 0.030) & (q[..., 2].max(1) > 0.3)]
        self.low = line.min(0) - 0.035
        w, h = np.ceil((line.max(0) + 0.035 - self.low) / CELL).astype(int)
        best = np.full((h, w), -9.0)
        u, v = ((q[..., k] - self.low[k]) / CELL - 0.5 for k in (0, 1))
        area = (u[:, 1] - u[:, 0]) * (v[:, 2] - v[:, 0]) - (u[:, 2] - u[:, 0]) * (v[:, 1] - v[:, 0])
        j0, j1 = np.clip(np.ceil(u.min(1)), 0, w).astype(int), np.clip(np.floor(u.max(1)) + 1, 0, w).astype(int)
        i0, i1 = np.clip(np.ceil(v.min(1)), 0, h).astype(int), np.clip(np.floor(v.max(1)) + 1, 0, h).astype(int)
        for k in np.flatnonzero((np.abs(area) > 1e-9) & (j1 > j0) & (i1 > i0)):
            y, x = np.mgrid[i0[k]:i1[k], j0[k]:j1[k]]
            b = ((x - u[k, 0]) * (v[k, 2] - v[k, 0]) - (u[k, 2] - u[k, 0]) * (y - v[k, 0])) / area[k]
            c = ((u[k, 1] - u[k, 0]) * (y - v[k, 0]) - (x - u[k, 0]) * (v[k, 1] - v[k, 0])) / area[k]
            z = np.where((b >= -1e-6) & (c >= -1e-6) & (b + c <= 1 + 1e-6), q[k, 0, 2] + b * (q[k, 1, 2] - q[k, 0, 2]) + c * (q[k, 2, 2] - q[k, 0, 2]), -9.0)
            cut = best[i0[k]:i1[k], j0[k]:j1[k]]
            np.maximum(cut, z, out=cut)
        self.height = best
        size = round(0.012 / CELL) | 1
        self.closed = ndi.grey_closing(best, size=(size, size))        # the slit filled to its lips
        self.deep = np.clip(self.closed - best, 0, 0.003)
        there = self.closed > -1
        self.even = ndi.gaussian_filter(np.where(there, self.closed, 0.0), 4.0) / np.maximum(ndi.gaussian_filter(there.astype(float), 4.0), 1e-6)

    def at(self, field, p):
        return ndi.map_coordinates(field, [(p[..., 1] - self.low[1]) / CELL - 0.5, (p[..., 0] - self.low[0]) / CELL - 0.5], order=1, mode="nearest")


def evenly(points, step):
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    t = np.linspace(0, along[-1], max(3, round(along[-1] / step) + 1))
    return np.stack([np.interp(t, along, points[:, k]) for k in range(points.shape[1])], 1)


def follow(skin, line):
    """The slit's own way near a line of points: of all ways that wander little it is the deepest. Returns the way, where the model has a slit there, and how far the way lies off
    the slit's middle at most. A slit that closes for less than twenty centimetres, as the BRZ's at the crease under its handle and the 458's on its sill, goes on between its two ends; without one for longer there is no
    ribbon either: it would show as a drawn line."""
    way = np.gradient(line, axis=0)
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    across = np.stack([-way[:, 1], way[:, 0]], 1)
    offset = np.arange(-BESIDE, BESIDE + 1e-9, CELL)
    deep = skin.at(skin.deep, line[:, None] + across[:, None] * offset[None, :, None])
    best, back = deep[0] * 0, []
    jumps = np.arange(-4, 5)
    for row in deep:
        moved = np.stack([np.pad(best, 4, constant_values=-1e9)[4 + d:4 + d + len(best)] for d in jumps]) - 0.0004 * np.abs(jumps)[:, None]
        k = moved.argmax(0)
        back.append(k)
        best = moved[k, np.arange(len(best))] + row
    at = [int(best.argmax())]
    for k in back[:0:-1]:
        at.append(int(np.clip(at[-1] + jumps[k[at[-1]]], 0, len(offset) - 1)))
    at = np.array(at[::-1])
    # The slit's middle, from what lies two and a half millimetres to either side.
    window = np.clip(at[:, None] + np.arange(-5, 6), 0, len(offset) - 1)
    weight = np.take_along_axis(deep, window, 1)
    # A slit is two tenths of a millimetre deep, or a trace of one that is much deeper in its middle than beside it (a hollow of the skin is not).
    found = (weight.max(1) > 0.0002) | (weight.max(1) > np.maximum(0.00003, 3 * np.maximum(weight[:, 0], weight[:, -1])))
    middle = np.where(found, (weight * offset[window]).sum(1) / np.maximum(weight.sum(1), 1e-9), offset[at])
    if found.sum() > 4:
        middle = np.interp(np.arange(len(line)), np.flatnonzero(found), middle[found])
    smooth = ndi.gaussian_filter1d(middle, 1.5, mode="nearest")
    found &= np.abs(smooth - middle) < 0.001
    sure = ndi.binary_opening(ndi.binary_closing(np.pad(found, 20), iterations=17), iterations=5)[20:-20]
    return line + across * smooth[:, None], sure, float(np.abs(smooth - middle)[found & sure].max(initial=0.0))


def ribbon(tri, points):
    """One gap's ribbon on the right flank, where there is a slit under it: positions, normals, triangles, the share of its length that has one, and how far off the slit's middle it lies at most."""
    knots = np.array([(-z, y) for z, y in points], float)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(knots, axis=0), axis=1))]
    line = evenly(CubicSpline(along, knots)(np.linspace(0, along[-1], 400)) if len(knots) > 2 else knots, STEP)
    skin = Skin(tri, line)
    line, sure, off = follow(skin, line)
    way = np.gradient(ndi.gaussian_filter1d(line, 1.0, axis=0, mode="nearest"), axis=0)
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    across = np.stack([-way[:, 1], way[:, 0]], 1)
    # On a flank that leans the ribbon keeps its width on the skin, not in this view.
    lean = (skin.at(skin.even, line + across * 0.004) - skin.at(skin.even, line - across * 0.004)) / 0.008
    half = ndi.gaussian_filter1d(WIDE / 2 / np.hypot(1.0, np.clip(lean, -1.5, 1.5)), 2.0, mode="nearest")[:, None]
    rows = [line - across * half, line, line + across * half]
    flat, n = np.concatenate(rows), len(line)
    high = skin.at(skin.even, flat) + LIFT
    i, j = np.meshgrid(np.arange(2), np.flatnonzero(sure[1:] & sure[:-1]), indexing="ij")
    a = (i * n + j).ravel()
    t = np.concatenate([np.stack([a, a + 1, a + 1 + n], 1), np.stack([a, a + 1 + n, a + n], 1)])
    u, v = (q.ravel() for q in np.meshgrid(np.linspace(0, 1, 6), np.linspace(0, 1, 6)))
    w = np.stack([1 - u - v, u, v], 1)[u + v < 1.001]
    for _ in range(4):                                                 # nowhere under the skin
        short = skin.at(skin.height, np.einsum("sk,tkc->tsc", w, flat[t])) + 0.6 * LIFT - high[t] @ w.T
        rise = np.zeros(len(flat))
        np.maximum.at(rise, t.ravel(), np.repeat(np.clip(short.max(1), 0, 0.002), 3))
        high += rise
    d = 0.003
    slope = [(skin.at(skin.even, flat + e) - skin.at(skin.even, flat - e)) / (2 * d) for e in (np.array((d, 0.0)), np.array((0.0, d)))]
    normal = np.stack([np.ones(len(flat)), -slope[1], slope[0]], 1)     # x out, y up, z back = -u
    p = np.stack([high, flat[:, 1], -flat[:, 0]], 1)
    if np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 0].sum() < 0:
        t = t[:, ::-1]
    used, t = np.unique(t, return_inverse=True)
    return p[used], (normal / np.linalg.norm(normal, axis=1, keepdims=True))[used], t.reshape(-1, 3), float(sure.mean()), off


def build(key, tri):
    """[(positions, normals, triangles)] of a car's door gaps, both sides; tri: its body's triangles, wheels and glass left out."""
    out = []
    for side in (1.0, -1.0) if key in LINES else ():
        own = tri if side > 0 else (tri * (-1, 1, 1))[:, ::-1]
        said = []
        for points in LINES[key]:
            p, n, t, share, off = ribbon(own, points)
            said.append(f"{100 * share:.0f} % of {np.linalg.norm(np.diff(np.array(points), axis=0), axis=1).sum():.2f} m, {1000 * off:.1f} mm off the slit at most")
            out.append((p, n, t) if side > 0 else (p * (-1, 1, 1), n * (-1, 1, 1), t[:, ::-1]))
        print(f"{key}: {'right' if side > 0 else 'left'} door gaps' ribbons: {'; '.join(said)}")
    return out
