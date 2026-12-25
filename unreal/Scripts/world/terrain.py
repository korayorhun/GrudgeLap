"""The ground as one mesh, from one-metre cells by the roads to sixteen-metre cells in the hills, without a crack.

Usage: python terrain.py <Import/World/Data> <Import/World/Plan> <Import/World/Terrain>

The heights are the simulation's own (Tools/WorldData), so the wheels stand on what is drawn. What is added is small and hidden by grass: hummocks away from
the verge, and at the shoulder's outer edge a ragged lip that buries the gravel strip's straight border. Only the creek's bed is deeper, up to 1.5 m, and drawn alone: the
simulation's ground runs level over it, sixty metres and more from the asphalt. Under the asphalt and the gravel the
ground keeps a few centimetres down.

The cells form a balanced quadtree (neighbours differ by one level at most); a cell beside finer ones is drawn as a fan through their corners, so every edge is
shared. The mesh is cut into square tiles (Lumen photographs a mesh's light onto a few cards of fixed size, so one mesh for six kilometres lit the ground in twelve-metre
blots); each tile's border hangs down as a skirt behind its neighbour, against pinholes where Nanite simplifies the two sides differently.
Output: ground.glb (meshes Ground_<n>, UV0 = metres / 4), heights.npz (the ground as drawn, on the plan's grid, for the scatter), ground.json (the tiles' centres).
"""
import json
import os
import sys
import time

import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb
from plan import noise, smooth

HALF = 3072          # the ground reaches this far from the origin, metres
LEVELS = (16, 8, 4, 2, 1)
REACH = {8: 900.0, 4: 260.0, 2: 90.0, 1: 24.0}   # metres from a road's edge up to which cells of this size are wanted
NEAR_TILE, FAR_TILE, NEAR_REACH = 256, 768, 1536  # tile sizes, and how far from the origin the small ones reach, metres


def main():
    data, plan_folder, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    rng = np.random.default_rng(7)
    world = json.load(open(os.path.join(data, "world.json")))
    plan = np.load(os.path.join(plan_folder, "plan.npz"))
    road, height = plan["road"], plan["height"].copy()
    n = road.shape[0]
    inner = (n - 1) // 2                          # the plan covers -inner..inner

    # ---- the relief added to the simulation's heights, on the plan's one-metre grid (rows run south)
    hummocks = noise(road.shape, 7.0, rng, 3)
    bumps = noise(road.shape, 2.6, rng, 2)
    away = smooth(3.4, 14.0, road)
    flat = np.clip(plan["yard"] + plan["track"] + plan["hay"] + plan["crop"] + plan["plough"], 0, 1)
    detail = away * (1.0 - 0.8 * flat) * (0.055 * hummocks + 0.030 * bumps) + smooth(2.6, 5.0, road) * 0.012 * bumps
    detail -= plan["track"] * 0.05
    # The creek: a bed 5 to 7 m wide and about 0.9 m deep, its banks steeper than the plain.
    creek = plan["creek"]
    detail -= 0.95 * (1.0 - smooth(1.6, 5.2, creek + 0.4 * hummocks)) + 0.25 * (1.0 - smooth(4.0, 14.0, creek))
    # The gravel's outer edge (2.2 to 2.6 m from the asphalt): the soil laps over it in tongues.
    lip = np.exp(-((road - 2.75) / 0.75) ** 2)
    detail += lip * (0.030 + 0.030 * bumps)
    # Under the gravel and the asphalt it stays down.
    under = 1.0 - smooth(1.55, 2.35, road + 0.18 * bumps)
    detail -= 0.065 * under
    detail[road < 0.0] = np.minimum(detail[road < 0.0], -0.085)
    # Round a paved disc the ground is even and laps against its rim; under it it stays out of sight.
    east, south = np.meshgrid(np.arange(-inner, inner + 1.0), np.arange(-inner, inner + 1.0))
    for pad in world["pads"]:
        out_of = np.hypot(east - pad["centre"][0], south + pad["centre"][2]) - pad["radius"]
        detail = detail * smooth(0.5, 14.0, out_of) - 0.10 * (1.0 - smooth(-1.8, -0.4, out_of))
    drawn = height + detail
    np.savez_compressed(os.path.join(out, "heights.npz"), drawn=drawn.astype(np.float32))

    outer = next(g for g in world["grids"] if g["name"] == "outer")
    far = np.fromfile(os.path.join(data, "grid_outer.f32"), np.float32).reshape(4, outer["nz"], outer["nx"])[0, ::-1]
    far_noise = noise((2 * HALF // 8 + 1,) * 2, 9.0, rng, 3)

    def heights(ix, iz):
        """Heights at integer metres (ix east, iz south) from the map's centre."""
        h = np.empty(ix.shape, np.float32)
        near = (np.abs(ix) <= inner) & (np.abs(iz) <= inner)
        h[near] = drawn[iz[near] + inner, ix[near] + inner]
        o = ~near
        c = np.clip((ix[o] - outer["minX"]) / outer["step"], 0, outer["nx"] - 1)
        r = np.clip((iz[o] - outer["minZ"]) / outer["step"], 0, outer["nz"] - 1)
        h[o] = ndimage.map_coordinates(far, [r, c], order=1, mode="nearest")
        h[o] += 0.35 * far_noise[np.clip((iz[o] + HALF) // 8, 0, far_noise.shape[0] - 1), np.clip((ix[o] + HALF) // 8, 0, far_noise.shape[1] - 1)] * smooth(inner, inner + 60, np.maximum(np.abs(ix[o]), np.abs(iz[o])))
        return h

    # ---- which cells are split: from the finest level up, every split cell's neighbours exist at its own size
    def nearest(size):
        """The least distance to a road's edge within each cell of a size (metres), far cells by their box's distance."""
        count = 2 * HALF // size
        got = np.full((count, count), 1e4, np.float32)
        # The plan's grid cut to whole cells of this size, aligned with the map's.
        first = -(-(HALF - inner) // size)              # first cell wholly on the plan
        cells = (inner - (first * size - HALF)) // size
        a = first * size - HALF + inner
        block = road[a:a + cells * size, a:a + cells * size].reshape(cells, size, cells, size).min((1, 3))
        got[first:first + cells, first:first + cells] = block
        centre = (np.arange(count) + 0.5) * size - HALF
        beyond = np.maximum(np.abs(centre)[:, None], np.abs(centre)[None]) - inner
        off = got > 9e3
        got[off] = (np.broadcast_to(beyond, got.shape)[off] + 380.0).clip(380.0)
        return got

    split = {}
    for k in range(len(LEVELS) - 2, -1, -1):
        size, child = LEVELS[k], LEVELS[k + 1]
        wanted = nearest(size) < REACH[child]
        if k + 1 in split:
            s = ndimage.binary_dilation(split[k + 1], np.ones((3, 3), bool))
            wanted |= s.reshape(s.shape[0] // 2, 2, -1, 2).any((1, 3))
        split[k] = wanted

    # ---- the leaves, as triangles over integer metres
    triangles = []
    exists = np.ones((2 * HALF // LEVELS[0],) * 2, bool)
    counts = {}
    for k, size in enumerate(LEVELS):
        s = split.get(k, np.zeros_like(exists)) & exists
        leaf = exists & ~s
        r, c = np.nonzero(leaf)
        counts[size] = len(r)
        x0, z0 = c * size - HALF, r * size - HALF
        padded = np.pad(s, 1)
        north, south, west, east = padded[r, c + 1], padded[r + 2, c + 1], padded[r + 1, c], padded[r + 1, c + 2]
        fan = north | south | west | east
        a = np.stack([x0, z0], 1)
        corner = lambda dx, dz, m: np.stack([a[m, 0] + dx, a[m, 1] + dz], 1)
        plain = ~fan
        # Seen from above with south down the page, clockwise in (x, z) is counter-clockwise about +y: front faces up. The diagonal alternates.
        odd = plain & (((r + c) & 1) == 1)
        even = plain & ~odd
        for m, corners in ((even, ((0, 0), (0, size), (size, size), (size, 0))), (odd, ((size, 0), (0, 0), (0, size), (size, size)))):
            p = [corner(*q, m) for q in corners]
            triangles += [np.stack([p[0], p[1], p[2]], 1), np.stack([p[0], p[2], p[3]], 1)]
        half = size // 2
        ring = [((0, 0), (half, 0), (size, 0), north), ((size, 0), (size, half), (size, size), east), ((size, size), (half, size), (0, size), south), ((0, size), (0, half), (0, 0), west)]
        for first, mid, last, finer in ring:
            m = fan & finer
            hub = (half, half)
            triangles += [np.stack([corner(*hub, m), corner(*mid, m), corner(*first, m)], 1), np.stack([corner(*hub, m), corner(*last, m), corner(*mid, m)], 1)]
            m = fan & ~finer
            triangles.append(np.stack([corner(*hub, m), corner(*last, m), corner(*first, m)], 1))
        exists = np.repeat(np.repeat(s, 2, 0), 2, 1)
    tri = np.concatenate(triangles).astype(np.int64)
    width = 2 * HALF + 1
    key = (tri[..., 1] + HALF) * width + tri[..., 0] + HALF
    unique, index = np.unique(key.reshape(-1), return_inverse=True)
    ix, iz = (unique % width) - HALF, (unique // width) - HALF
    h = heights(ix, iz)

    # Normals from the drawn heights: one-metre differences near the roads, wider ones far out.
    d = np.where(np.maximum(np.abs(ix), np.abs(iz)) < inner - 1, 1, 8)
    gx = (heights(np.minimum(ix + d, HALF), iz) - heights(np.maximum(ix - d, -HALF), iz)) / (2.0 * d)
    gz = (heights(ix, np.minimum(iz + d, HALF)) - heights(ix, np.maximum(iz - d, -HALF))) / (2.0 * d)
    normal = np.stack([-gx, np.ones_like(gx), -gz], 1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    tangent = np.stack([np.ones_like(gx), gx, np.zeros_like(gx)], 1)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    position = np.stack([ix, h, iz], 1).astype(np.float32)
    index = index.reshape(-1, 3)
    # Every face must look up.
    e1, e2 = position[index[:, 1]] - position[index[:, 0]], position[index[:, 2]] - position[index[:, 0]]
    up = e1[:, 2] * e2[:, 0] - e1[:, 0] * e2[:, 2]
    assert (up > 0).all(), f"{(up <= 0).sum()} faces look down"

    # ---- tiles
    middle = position[index][..., ::2].mean(1)
    near = np.abs(middle).max(1) < NEAR_REACH
    size = np.where(near, NEAR_TILE, FAR_TILE)
    cell = np.floor((middle + HALF) / size[:, None]).astype(np.int64)
    label = near * 1_000_000 + cell[:, 1] * 1000 + cell[:, 0]
    order = np.argsort(label, kind="stable")
    index, label, size, cell = index[order], label[order], size[order], cell[order]
    starts = np.flatnonzero(np.r_[True, label[1:] != label[:-1]])
    ends = np.r_[starts[1:], len(label)]
    writer = glb.Writer()
    tiles = []
    for number, (a, b) in enumerate(zip(starts, ends)):
        used, local = np.unique(index[a:b].reshape(-1), return_inverse=True)
        tri = local.reshape(-1, 3)
        centre = np.array([(cell[a, 0] + 0.5) * size[a] - HALF, 0.0, (cell[a, 1] + 0.5) * size[a] - HALF])
        centre[1] = round(float(position[used, 1].mean()), 1)
        # The border's edges belong to one triangle only; the skirt hangs from them, facing out.
        edges = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
        code = np.sort(edges, 1) @ np.array([len(used), 1])
        _, first, count = np.unique(code, return_index=True, return_counts=True)
        border = edges[first[count == 1]]
        hang = np.unique(border)
        lower = np.full(len(used), -1)
        lower[hang] = len(used) + np.arange(len(hang))
        p0, p1, q0, q1 = border[:, 0], border[:, 1], lower[border[:, 0]], lower[border[:, 1]]
        points = np.concatenate([position[used], position[used[hang]] - np.array([0.0, 0.6 if near[order[a]] else 6.0, 0.0])]) - centre
        pick = np.concatenate([used, used[hang]])
        writer.mesh(f"Ground_{number:03d}", [{"position": points, "normal": normal[pick], "tangent": np.concatenate([tangent[pick], np.ones((len(pick), 1))], 1),
                                             "uv0": np.stack([ix[pick] / 4.0, iz[pick] / 4.0], 1), "index": np.concatenate([tri, np.stack([q0, q1, p1], 1), np.stack([q0, p1, p0], 1)]), "material": "W_Ground"}])
        tiles.append({"name": f"Ground_{number:03d}", "centre": [float(v) for v in centre], "size": int(size[a]), "triangles": int(b - a)})
    writer.save(os.path.join(out, "ground.glb"))
    json.dump({"plan_half_metres": inner, "half": HALF, "vertices": len(h), "triangles": len(index), "cells": counts, "tiles": tiles}, open(os.path.join(out, "ground.json"), "w"), indent=1)
    print(f"ground: {len(h)} vertices, {len(index)} triangles in {len(tiles)} tiles, cells {counts}, heights {h.min():.1f}..{h.max():.1f} m, {os.path.getsize(os.path.join(out, 'ground.glb')) / 1e6:.0f} MB, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
