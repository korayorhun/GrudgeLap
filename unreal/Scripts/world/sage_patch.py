"""Sagebrush for the country beyond four hundred metres: patches of 24 and 8 m of plain, some dozens of bushes each, Import/World/Woody/far_sage_*.glb.

Usage: python sage_patch.py [Import/World/Woody]

The bushes by the road are drawn to 460 m (dress.py, "sage"); without these patches the plain beyond was a smooth sheet. A far bush is a dome of a dozen and a half sprays, each one
triangle, facing outwards: at that distance it is five points wide, and what the eye reads is its bright and its dark side. scatter.py lays the patches ("sage_afar_*").
Palette, vertex colours and texture coordinates are those of the near bushes (woody_plants.py): colour = random, height share, thinness, openness; TEXCOORD_1 = place in the palette's row, row.
"""
import os
import sys

import numpy as np

import glb
import woody_palette

HERE = os.path.dirname(os.path.abspath(__file__))
# Bushes on a square metre, as scatter.py strews the near ones 200 m and more from a road; the variants differ in their places only.
KINDS = {"dense": 0.34, "open": 0.13}
SIDES = {"": 24.0, "small_": 8.0}
DEEP = 0.22   # metres the bushes go into the ground, which is not quite flat under a patch


def clumped(rng, side, density):
    """Places in clumps, as seedlings come up round an old bush; no two closer than 0.7 m."""
    waves = [(rng.uniform(0, 2 * np.pi), 2 * np.pi / rng.uniform(4.5, 11.0), rng.uniform(0, 2 * np.pi)) for _ in range(5)]
    kept = np.zeros((0, 2))
    want = max(int(round(density * side * side)), 3)
    for _ in range(40 * want):
        if len(kept) >= want:
            break
        p = rng.uniform(-side / 2, side / 2, 2)
        field = sum(np.sin((p[0] * np.cos(a) + p[1] * np.sin(a)) * k + f) for a, k, f in waves) / len(waves)
        if rng.random() > 0.5 + 1.1 * field:
            continue
        if len(kept) and np.min(np.sum((kept - p) ** 2, 1)) < 0.49:
            continue
        kept = np.concatenate([kept, p[None]])
    return kept


def bush(rng, wide, tall):
    """One dome of sprays: triangles (n, 3, 3) in metres about its foot, their normals (n, 3, 3) and colours (n, 3, 4)."""
    count = 17
    i = np.arange(count) + rng.uniform(0.2, 0.8)
    up = 1.0 - 0.93 * i / count                                    # from the crown down to the skirt
    turn = i * 2.39996 + rng.uniform(0, 6.28)
    level = np.sqrt(np.maximum(1.0 - up * up, 0.0))
    out = np.stack([level * np.cos(turn), up, level * np.sin(turn)], 1)
    out += rng.normal(0, 0.13, out.shape)
    out[:, 1] = np.maximum(out[:, 1], 0.03)
    out /= np.linalg.norm(out, axis=1)[:, None]
    half = np.array([wide / 2, tall, wide / 2])
    centre = out * half * rng.uniform(0.60, 0.84, (count, 1))
    side = np.cross(out, np.array([0.0, 1.0, 0.0]) + rng.normal(0, 0.25, (count, 3)))
    side /= np.linalg.norm(side, axis=1)[:, None]
    rise = np.cross(side, out)
    rise *= np.sign(rise[:, 1:2] + 1e-6)
    size = 0.40 * np.sqrt(wide * tall) * rng.uniform(0.8, 1.25, (count, 1))
    # The tip of every spray points up and a little outwards: the bush's outline is ragged.
    tri = np.stack([centre - side * size * 0.62 - rise * size * 0.42, centre + side * size * 0.62 - rise * size * 0.42, centre + rise * size * 0.95 + out * size * 0.20], 1)
    tri[..., 1] = np.maximum(tri[..., 1], 0.0)
    normal = tri - np.array([0.0, tall * 0.10, 0.0])
    normal = normal / half                                         # the ellipsoid's own normal
    normal /= np.maximum(np.linalg.norm(normal, axis=2), 1e-6)[..., None]
    normal = normal * 0.85 + rng.normal(0, 0.22, (count, 1, 3))
    normal /= np.linalg.norm(normal, axis=2)[..., None]
    share = np.clip(tri[..., 1] / tall, 0, 1)
    colour = np.stack([np.repeat(rng.random((count, 1)), 3, 1), share, np.full(share.shape, 0.09), 0.30 + 0.62 * share ** 0.8], 2)
    return tri, normal, colour


def patch(rng, side, density):
    tris, normals, colours, tones = [], [], [], []
    for x, z in clumped(rng, side, density):
        wide = float(np.clip(rng.lognormal(0.02, 0.26), 0.55, 1.75))
        tall = wide * rng.uniform(0.58, 0.86)
        t, n, c = bush(rng, wide, tall)
        t = t + np.array([x, 0.0, z])
        # The lowest corners go down into the soil.
        t[..., 1] = np.where(t[..., 1] < 0.12 * tall, -DEEP, t[..., 1])
        tris.append(t), normals.append(n), colours.append(c)
        tones.append(np.clip(np.full((len(t), 3), rng.normal(0.36, 0.11)) + rng.normal(0, 0.05, (len(t), 1)), 0.02, 0.90))
    position = np.concatenate(tris).reshape(-1, 3)
    # Front faces look outwards; the material is two-sided, but the engine's simplifier likes them alike.
    index = np.arange(len(position)).reshape(-1, 3)
    normal = np.concatenate(normals).reshape(-1, 3)
    face = np.cross(position[index[:, 1]] - position[index[:, 0]], position[index[:, 2]] - position[index[:, 0]])
    flip = np.sum(face * normal[index].mean(1), 1) < 0
    index[flip] = index[flip][:, ::-1]
    tone = np.concatenate(tones).reshape(-1)
    return dict(position=position, index=index, material="W_Woody_Leaves", normal=normal, uv0=position[:, [0, 2]], uv1=np.stack([tone, np.full(len(tone), woody_palette.row_v("sage_leaf"))], 1), colour=np.concatenate(colours).reshape(-1, 4))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "Import", "World", "Woody")
    for (size, side), seed in zip(SIDES.items(), (11, 29)):
        for k, (kind, density) in enumerate(KINDS.items()):
            for v, letter in enumerate("abcd" if size else "abc"):
                part = patch(np.random.default_rng(1000 * seed + 10 * k + v), side, density)
                name = f"far_sage_{size}{kind}_{letter}"
                w = glb.Writer()
                w.mesh(name, [part])
                w.save(os.path.join(out, name + ".glb"))
                print(name, len(part["index"]), "triangles", len(part["index"]) // 17, "bushes")


if __name__ == "__main__":
    main()
