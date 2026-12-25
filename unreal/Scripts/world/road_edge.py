"""The gravel strips beside the asphalt as meshes of their own: Import/World/Road/shoulders.glb, one node Shoulder-<path> each, in the track's axes.

Usage: python road_edge.py <Import/track.glb> <Import/World/Road/shoulders.glb>

The export's strips begin exactly where the asphalt ends, two edges laid side by side: a dark hairline ran along every road, the gap between them. Here the
gravel reaches a hand's breadth under the asphalt, a finger lower, so that the road has a rim and nothing shows between the two. Everything else (heights,
texture coordinates, normals, tangents, the baked shade) is the export's, so the wheels stand on what is drawn.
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
    source, out = sys.argv[1:3]
    doc, accessor = reader(source)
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
