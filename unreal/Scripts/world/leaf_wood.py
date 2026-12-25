"""Splits the trees' files into their leaves and their wood: Import/World/<package>/split/<name>_leaf.glb and <name>_wood.glb.

Usage: python leaf_wood.py [package ...]        (Woody, Conifer; only what is older than its source)

Nanite thins a tree's far version either so that its leaves keep their area or not, one setting a mesh. Leaves need it, or a crown goes bald from fifty metres on. Twigs must not have it:
their thin tubes were blown up into black slabs that filled the crown. So the level holds every tree as two meshes at one place (dress.py, "split").
"""
import glob
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WORLD = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World"))
TREES = {"Woody": ("woody_aspen_*", "woody_cottonwood_*", "woody_willow_*"), "Conifer": ("conifer_*",)}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
BYTES = {5121: 1, 5123: 2, 5125: 4, 5126: 4}


def read(path):
    with open(path, "rb") as f:
        f.seek(12)
        length, _ = struct.unpack("<II", f.read(8))
        doc = json.loads(f.read(length))
        size, _ = struct.unpack("<II", f.read(8))
        return doc, f.read(size)


def part(doc, blob, primitive, name):
    """One primitive as a file of its own: its accessors' bytes, its material and the pictures that one names."""
    out = {k: doc[k] for k in ("asset", "scene", "scenes") if k in doc}
    out.update(nodes=[{"mesh": 0, "name": name}], scenes=[{"nodes": [0]}], accessors=[], bufferViews=[], images=doc.get("images", []), textures=doc.get("textures", []), samplers=doc.get("samplers", []),
               materials=[doc["materials"][primitive["material"]]])
    data, size = [], 0

    def take(index):
        nonlocal size
        accessor = dict(doc["accessors"][index])
        view = doc["bufferViews"][accessor["bufferView"]]
        assert "byteStride" not in view and not accessor.get("byteOffset")
        length = accessor["count"] * WIDTH[accessor["type"]] * BYTES[accessor["componentType"]]
        start = view.get("byteOffset", 0)
        piece = blob[start:start + length]
        out["bufferViews"].append({"buffer": 0, "byteOffset": size, "byteLength": length, **({"target": view["target"]} if "target" in view else {})})
        accessor["bufferView"] = len(out["bufferViews"]) - 1
        out["accessors"].append(accessor)
        piece += b"\0" * (-length % 4)
        data.append(piece)
        size += len(piece)
        return len(out["accessors"]) - 1

    out["meshes"] = [{"name": name, "primitives": [{"attributes": {k: take(v) for k, v in primitive["attributes"].items()}, "indices": take(primitive["indices"]), "material": 0}]}]
    out["buffers"] = [{"byteLength": size}]
    return out, b"".join(data)


def write(path, doc, blob):
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path + ".part", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)
    os.replace(path + ".part", path)


def main():
    for package in sys.argv[1:] or TREES:
        folder = os.path.join(WORLD, package)
        os.makedirs(os.path.join(folder, "split"), exist_ok=True)
        for path in sorted({p for pattern in TREES[package] for p in glob.glob(os.path.join(folder, pattern + ".glb"))}):
            stem = os.path.splitext(os.path.basename(path))[0]
            targets = {kind: os.path.join(folder, "split", f"{stem}_{kind}.glb") for kind in ("leaf", "wood")}
            if all(os.path.exists(t) and os.path.getmtime(t) >= os.path.getmtime(path) for t in targets.values()):
                continue
            doc, blob = read(path)
            primitives = doc["meshes"][0]["primitives"]
            assert len(primitives) == 2, path
            for kind, primitive in zip(("leaf", "wood"), primitives):
                write(targets[kind], *part(doc, blob, primitive, f"{stem}_{kind}"))
            print(stem, [doc["materials"][p["material"]]["name"] for p in primitives], [round(os.path.getsize(t) / 1e6, 1) for t in targets.values()], "MB", flush=True)


if __name__ == "__main__":
    main()
