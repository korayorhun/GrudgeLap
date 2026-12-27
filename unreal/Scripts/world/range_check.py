"""Checks the far land as it lies in Import/World/Range: every tile's numbers, the seams between tiles, the join with the game's own ground.

Usage: python -I range_check.py        prints one line a check; ends with exit code 1 if one fails
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *

COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
KIND = {5126: np.float32, 5125: np.uint32, 5121: np.uint8}
failed = []


def say(good, text):
    print(("ok    " if good else "WRONG ") + text, flush=True)
    if not good:
        failed.append(text)


def tiles():
    info = json.load(open(os.path.join(OUT, "range.json")))
    entries = {t["name"]: t for t in info["tiles"]}
    for name in info["files"]:
        raw = np.memmap(os.path.join(OUT, name), np.uint8, "r")
        size = struct.unpack_from("<I", raw[12:16].tobytes())[0]
        doc = json.loads(raw[20:20 + size].tobytes())
        start = 28 + size

        def get(k):
            a = doc["accessors"][k]
            v = doc["bufferViews"][a["bufferView"]]
            return np.array(raw[start + v["byteOffset"]:start + v["byteOffset"] + v["byteLength"]].view(KIND[a["componentType"]]).reshape(-1, COUNT[a["type"]]))

        for mesh in doc["meshes"]:
            p = mesh["primitives"][0]
            yield entries[mesh["name"]], doc["materials"][p["material"]]["name"], {k: get(v) for k, v in p["attributes"].items()}, get(p["indices"]).reshape(-1, 3)


def main():
    from range_mesh import INNER, inner_strip
    biggest, total, bad, down, off, unlit, steepest = 0, 0, 0, 0, 0, 0, 0.0
    borders, slots, rims = {}, {}, []
    for entry, slot, a, index in tiles():
        position, normal = a["POSITION"], a["NORMAL"]
        biggest, total = max(biggest, len(index)), total + entry["triangles"]
        slots.setdefault(slot, [0, 0])
        slots[slot][0] += 1
        slots[slot][1] += entry["triangles"]
        bad += int((~np.isfinite(position)).sum() + (~np.isfinite(normal)).sum() + (~np.isfinite(a["TEXCOORD_0"])).sum()) + int(index.max() >= len(position))
        off += int((a["TEXCOORD_0"] < -1e-4).sum() + (a["TEXCOORD_0"] > 1 + 1e-4).sum()) + int(slot != entry["material"])
        unlit += int((np.abs(np.linalg.norm(normal, axis=1) - 1) > 0.02).sum() + (normal[:, 1] <= 0).sum())
        land = index[:entry["triangles"]]
        q = position[land]
        cross = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        down += int((cross[:, 1] <= 0).sum())
        # The faces' own direction against their corners' normals.
        face = cross / np.linalg.norm(cross, axis=1, keepdims=True)
        steepest = max(steepest, float(np.percentile(np.degrees(np.arccos(np.clip((face * normal[land].mean(1)).sum(1), -1, 1))), 99)))
        # The nodes on the tile's border, by whole metres: (x, z) -> height.
        used = np.unique(land)
        world = position[used] + np.array(entry["centre"])
        half = entry["size"] / 2
        edge = np.abs(np.abs(position[used][:, [0, 2]]).max(1) - half) < 0.01
        for x, y, z in world[edge]:
            borders.setdefault((round(x), round(z)), []).append(round(float(y), 2))
        m = np.maximum(np.abs(world[:, 0]), np.abs(world[:, 2])) <= 3072.5
        rims.append(world[m])
    say(bad == 0, f"{bad} values that are no numbers or point outside")
    say(biggest <= 1_000_000 and total <= 12_000_000, f"{total / 1e6:.2f} million triangles, the largest tile {biggest / 1e6:.2f} million with its skirt")
    say(down == 0, f"{down} faces of the land look down")
    say(unlit == 0, f"{unlit} normals not of length 1 or downward; faces against normals: 99 of 100 within {steepest:.0f} degrees in the worst tile")
    say(off == 0, f"{off} texture coordinates outside 0..1 or slots unlike range.json")
    gap = [max(v) - min(v) for v in borders.values() if len(v) > 1]
    say(max(gap) < 0.05, f"{len(gap)} nodes shared by tiles, the widest step {max(gap):.3f} m")
    strip, rim = inner_strip(), np.concatenate(rims)
    on = np.maximum(np.abs(rim[:, 0]), np.abs(rim[:, 2])) > 3071.5
    node = on & (np.abs(rim[:, 0] / 16 - np.round(rim[:, 0] / 16)) < 1e-3) & (np.abs(rim[:, 2] / 16 - np.round(rim[:, 2] / 16)) < 1e-3)
    own = strip[np.round((rim[node, 2] + 3072) / 16).astype(int), np.round((rim[node, 0] + 3072) / 16).astype(int)]
    say(np.nanmax(np.abs(own - rim[node, 1])) < 0.05 and np.isfinite(own).all(), f"{node.sum()} nodes on the ground's border, at most {np.nanmax(np.abs(own - rim[node, 1])):.3f} m from it")
    # Where the land beyond the border is seen from its edge on, its cells are finer than the ground's: their nodes have to lie on the ground's edges.
    extra = on & ~node
    under = ~on | extra
    u, v = (rim[under, 0] + 3072) / 16, (rim[under, 2] + 3072) / 16
    i, j = np.minimum(v.astype(int), 383), np.minimum(u.astype(int), 383)
    fv, fu = v - i, u - j
    w = [(strip[i, j], (1 - fv) * (1 - fu)), (strip[i, j + 1], (1 - fv) * fu), (strip[i + 1, j], fv * (1 - fu)), (strip[i + 1, j + 1], fv * fu)]
    ground = sum(np.where(b > 1e-9, a * b, 0.0) for a, b in w)
    below, between = (ground - rim[under, 1])[~extra[under]], np.abs(ground - rim[under, 1])[extra[under]]
    say(np.nanmin(below) > 0.05, f"{len(below)} nodes under the ground, {np.nanmin(below):.2f} to {np.nanmax(below):.2f} m below it")
    say(not extra.any() or between.max() < 0.01, f"{len(between)} nodes on the border between the ground's own, at most {between.max() if len(between) else 0:.3f} m off its edges")
    print("tiles and triangles by slot:", {k: (v[0], round(v[1] / 1e6, 2)) for k, v in slots.items()})
    for name in ("range_near.png", "range_far.png", "range_north.png", "range_horizon.png"):
        path = os.path.join(OUT, name)
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(path) as im:
            say(im.mode == "RGB", f"{name} {im.size[0]}x{im.size[1]} {im.mode}, {os.path.getsize(path) / 1e6:.0f} MB")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
