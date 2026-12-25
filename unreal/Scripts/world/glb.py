"""A small glTF binary writer for the world scripts: triangle meshes from numpy arrays, one mesh a node, no dependencies.

Positions, normals and tangents are glTF's (metres, x right, y up, z towards the viewer; here z = south), COLOR_0 linear.
"""
import json
import struct

import numpy as np

COMPONENT = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint8): 5121}
SHAPE = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}


class Writer:
    def __init__(self):
        self.doc = {"asset": {"version": "2.0", "generator": "world scripts"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [],
                    "accessors": [], "bufferViews": [], "buffers": [{"byteLength": 0}]}
        self.blob = []
        self.size = 0
        self.materials = {}

    def material(self, name, **fields):
        if name not in self.materials:
            self.materials[name] = len(self.doc["materials"])
            self.doc["materials"].append({"name": name, **(fields or {"pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.9}})})
        return self.materials[name]

    def accessor(self, array, target, normalised=False):
        array = np.ascontiguousarray(array)
        if array.ndim == 1:
            array = array[:, None]
        data = array.tobytes()
        pad = -len(data) % 4
        self.doc["bufferViews"].append({"buffer": 0, "byteOffset": self.size, "byteLength": len(data), "target": target})
        self.blob += [data, b"\0" * pad]
        self.size += len(data) + pad
        entry = {"bufferView": len(self.doc["bufferViews"]) - 1, "componentType": COMPONENT[array.dtype], "count": len(array), "type": SHAPE[array.shape[1]]}
        if normalised:
            entry["normalized"] = True
        if target == 34962 and array.shape[1] == 3:
            entry["min"], entry["max"] = array.min(0).tolist(), array.max(0).tolist()
        self.doc["accessors"].append(entry)
        return len(self.doc["accessors"]) - 1

    def mesh(self, name, parts, translation=None):
        """parts: dicts with position, index (n, 3), material (a name) and any of normal, tangent, uv0..uv3, colour (float 0..1)."""
        primitives = []
        for p in parts:
            attributes = {"POSITION": self.accessor(p["position"].astype(np.float32), 34962)}
            for key, semantic in (("normal", "NORMAL"), ("tangent", "TANGENT"), ("uv0", "TEXCOORD_0"), ("uv1", "TEXCOORD_1"), ("uv2", "TEXCOORD_2"), ("uv3", "TEXCOORD_3")):
                if p.get(key) is not None:
                    attributes[semantic] = self.accessor(p[key].astype(np.float32), 34962)
            if p.get("colour") is not None:
                attributes["COLOR_0"] = self.accessor(np.clip(p["colour"] * 255.0 + 0.5, 0, 255).astype(np.uint8), 34962, True)
            primitives.append({"attributes": attributes, "indices": self.accessor(p["index"].astype(np.uint32).reshape(-1), 34963), "material": self.material(p["material"])})
        self.doc["meshes"].append({"name": name, "primitives": primitives})
        node = {"name": name, "mesh": len(self.doc["meshes"]) - 1}
        if translation is not None:
            node["translation"] = [float(v) for v in translation]
        self.doc["scenes"][0]["nodes"].append(len(self.doc["nodes"]))
        self.doc["nodes"].append(node)

    def save(self, path):
        self.doc["buffers"][0]["byteLength"] = self.size
        head = json.dumps(self.doc, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(head) + 8 + self.size))
            f.write(struct.pack("<II", len(head), 0x4E4F534A) + head)
            f.write(struct.pack("<II", self.size, 0x004E4942))
            for piece in self.blob:
                f.write(piece)
