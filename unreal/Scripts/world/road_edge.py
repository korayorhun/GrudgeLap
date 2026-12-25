"""The gravel strips beside the asphalt as meshes of their own: Import/World/Road/shoulders.glb, one node Shoulder-<path> each, in the track's axes.

Usage: python road_edge.py <Import/track.glb> <Import/World/Terrain/heights.npz> <Import/World/Road/shoulders.glb>

The export's strips begin exactly where the asphalt ends, two edges laid side by side: a dark hairline ran along every road, the gap between them. Here the
gravel reaches a hand's breadth under the asphalt, a finger lower, so that the road has a rim and nothing shows between the two. Everything else (heights,
texture coordinates, normals, tangents, the baked shade) is the export's, so the wheels stand on what is drawn. Between two branches that part or meet the strips are
road_fork.py's: they fill the gap and end at its middle.
"""
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb import Writer

STRIP = 2.6                                                                    # metres from the asphalt's edge to the strip's end
COLUMNS = np.array([-0.16, 0.0, 0.5, 1.1, 1.8, STRIP])                          # metres out from the asphalt's edge; the first lies under it
UNDER = 0.014
TYPES = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def reader(path):
    data = open(path, "rb").read()
    size = struct.unpack("<I", data[12:16])[0]
    doc, blob = json.loads(data[20:20 + size]), data[28 + size:]

    def accessor(number):
        a = doc["accessors"][number]
        view = doc["bufferViews"][a["bufferView"]]
        kind, width = np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        stride = view.get("byteStride") or kind.itemsize * width
        raw = np.frombuffer(blob, np.uint8, stride * (a["count"] - 1) + kind.itemsize * width, view.get("byteOffset", 0) + a.get("byteOffset", 0))
        rows = np.lib.stride_tricks.as_strided(raw, (a["count"], kind.itemsize * width), (stride, 1)).copy().view(kind).reshape(a["count"], width)
        return rows / np.iinfo(kind).max if a.get("normalized") else rows
    return doc, accessor


def main():
    from road_fork import Track, grid, tangents                                    # it builds on this file's reader
    source, terrain, out = sys.argv[1:4]
    track = Track(source, terrain)
    doc, accessor = track.doc, track.accessor
    parents = {c: i for i, n in enumerate(doc["nodes"]) for c in n.get("children", ())}
    writer = Writer()
    for number, node in enumerate(doc["nodes"]):
        if not node.get("name", "").startswith("Shoulder-"):
            continue
        up = number
        while up is not None:
            if any(k in doc["nodes"][up] for k in ("matrix", "rotation", "scale", "translation")):
                raise SystemExit(f"{node['name']}: {doc['nodes'][up].get('name')} has a transform of its own")
            up = parents.get(up)
        parts = []
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            have = primitive["attributes"]
            index = accessor(primitive["indices"]).astype(np.int64).reshape(-1) if "indices" in primitive else np.arange(doc["accessors"][have["POSITION"]]["count"])
            read = {k: accessor(have[a]).astype(np.float64)[index] for k, a in (("position", "POSITION"), ("normal", "NORMAL"), ("tangent", "TANGENT"), ("colour", "COLOR_0"), ("uv0", "TEXCOORD_0"))}
            quads = len(index) // 6
            uv = read["uv0"].reshape(quads, 6, 2)
            near, first = uv[..., 0] < 0.5, uv[..., 1] < uv[..., 1].mean(1, keepdims=True)
            row = np.arange(quads)
            corner = {(a, b): np.argmax((near == a) & (first == b), 1) for a in (True, False) for b in (True, False)}
            assert all(((near == a) & (first == b)).any(1).all() for a, b in corner), node["name"]
            made = {}
            for key, values in read.items():
                v = values.reshape(quads, 6, -1)
                ends = []
                for b in (True, False):
                    inner, outer = v[row, corner[True, b]], v[row, corner[False, b]]
                    t = (COLUMNS / STRIP)[None, :, None]
                    ends.append(inner[:, None] + (outer - inner)[:, None] * t)
                made[key] = np.stack(ends, 1)                                   # quad, end along the road, column, values
            side, name = track.side(node["name"][9:]), node["name"][9:]
            if side is not None:
                strip, keep = track.strips[name], np.ones(quads, bool)
                for j in track.junctions:
                    here = np.nonzero(j.within(side, made["uv0"][:, :, 0, 1].mean(1), j.verge[side]))[0]
                    x, _ = strip.place(made["position"][here].mean((1, 2))[:, [0, 2]], j.search(side))
                    keep[here[x * -side > 0.0]] = False
                    for p in filter(None, (j.gravel(side), j.missing(side))):
                        ahead = np.repeat(np.stack([strip.ahead[p["rows"], 0], np.zeros(len(p["rows"])), strip.ahead[p["rows"], 1]], 1), len(COLUMNS), 0)
                        parts.append(dict(position=p["points"], index=grid(len(p["rows"]), len(COLUMNS), p["points"]), material="W_Road_Shoulder", normal=p["normal"],
                                          tangent=tangents(p["normal"], ahead), colour=np.ones((len(p["points"]), 4)), uv0=np.stack([p["u"], p["along"]], 1)))
                made = {key: v[keep] for key, v in made.items()}
                quads = int(keep.sum())
            made["position"][:, :, 0, 1] -= UNDER
            made["colour"] = np.clip(made["colour"], 0.0, 1.0)
            for key in ("normal", "tangent"):
                made[key][..., :3] /= np.maximum(np.linalg.norm(made[key][..., :3], axis=-1, keepdims=True), 1e-9)
            if made["tangent"].shape[-1] == 4:
                made["tangent"][..., 3] = np.sign(made["tangent"][..., 3])
            n = len(COLUMNS)
            c = np.arange(n - 1)
            cells = np.concatenate([np.stack([c, c + n, c + n + 1], 1), np.stack([c, c + n + 1, c + 1], 1)])
            faces = (cells[None] + (np.arange(quads) * 2 * n)[:, None, None]).reshape(-1, 3)
            p = made["position"].reshape(-1, 3)
            turn = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])[:, 1] < 0
            faces[turn] = faces[turn][:, ::-1]
            parts.append(dict(position=p, index=faces, material="W_Road_Shoulder", **{k: v.reshape(-1, v.shape[-1]) for k, v in made.items() if k != "position"}))
        writer.mesh(node["name"], parts)
        print(f"{node['name']}: {sum(len(q['index']) for q in parts)} triangles")
    writer.save(out)


if __name__ == "__main__":
    main()
