"""The creek's water: one surface that follows the bed terrain.py digs, a hand under its banks.

Usage: python water.py <Import/World/Plan> <Import/World/Terrain>

Output: creek.glb (mesh Creek, metres about the world's origin, UV0 = metres / 4, UV1 = metres down the creek and across it for the current).
"""
import os
import sys

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb
from plan import CREEK

BELOW = 0.50      # metres from the plain to the water


def main():
    plan_folder, out = sys.argv[1:3]
    plan = np.load(os.path.join(plan_folder, "plan.npz"))
    creek, height = plan["creek"], plan["height"]
    half = (creek.shape[0] - 1) // 2
    # The plain's height along the creek, without the plain's own bumps: water lies level across and falls evenly.
    near = (creek < 9.0).astype(np.float32)
    level = ndimage.gaussian_filter(height * near, 14.0) / np.maximum(ndimage.gaussian_filter(near, 14.0), 1e-4) - BELOW
    wet = creek < 5.6
    rows, cols = np.nonzero(wet[:-1, :-1] & wet[1:, :-1] & wet[:-1, 1:] & wet[1:, 1:])
    number = np.full(creek.shape, -1)
    corners = np.unique(np.concatenate([r * creek.shape[1] + c for r, c in ((rows, cols), (rows + 1, cols), (rows, cols + 1), (rows + 1, cols + 1))]))
    r, c = np.divmod(corners, creek.shape[1])
    number[r, c] = np.arange(len(corners))
    a, b, d, e = number[rows, cols], number[rows + 1, cols], number[rows, cols + 1], number[rows + 1, cols + 1]
    index = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, d], 1)])
    x, z = (c - half).astype(np.float32), (r - half).astype(np.float32)
    position = np.stack([x, level[r, c], z], 1)
    gz, gx = np.gradient(level)
    normal = np.stack([-gx[r, c], np.ones(len(r)), -gz[r, c]], 1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    # Metres down the course, from the nearest point of its middle line, the noise's bends left to the texture.
    course = np.array(CREEK, float) * (1, -1)
    steps = np.linalg.norm(np.diff(course, axis=0), axis=1)
    s = np.arange(0.0, steps.sum(), 2.0)
    line = np.stack([np.interp(s, np.r_[0, np.cumsum(steps)], course[:, i]) for i in (0, 1)], 1)
    _, i = cKDTree(line).query(np.stack([x, z], 1))
    tangent = np.gradient(line, axis=0)
    tangent = ndimage.gaussian_filter1d(tangent / np.linalg.norm(tangent, axis=1, keepdims=True), 12, axis=0)
    away = np.stack([x, z], 1) - line[i]
    down = s[i] + (away * tangent[i]).sum(1)
    across = away[:, 0] * -tangent[i, 1] + away[:, 1] * tangent[i, 0]
    writer = glb.Writer()
    writer.mesh("Creek", [{"position": position, "normal": normal, "uv0": np.stack([x, z], 1) / 4.0, "uv1": np.stack([down, across], 1) / 4.0, "index": index, "material": "W_Water"}])
    writer.save(os.path.join(out, "creek.glb"))
    print(f"creek: {len(position)} points, {len(index)} triangles, water {position[:, 1].min():.1f} to {position[:, 1].max():.1f} m")


if __name__ == "__main__":
    main()
