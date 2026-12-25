"""Makes the package "conifer": lodgepole pines, Engelmann spruces, subalpine firs, young and dead trees, and the distant forest patches -> Import/World/Conifer
Usage: python conifer_make.py [all | textures | trees | patches | <name or start of it> ...]
Order from scratch: python -I conifer_fetch.py; python conifer_make.py textures; python conifer_make.py all      (the aspen patches read Import/World/Woody/woody_aspen_*.glb)
Runs with the system Python (numpy, scipy, Pillow; numba makes it fast). Everything is made from fixed seeds: the same call gives the same file."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np

import conifer_palette
import conifer_trees as ct
import woody_core as wc

OUT = ct.OUT
BARK = {"lodgepole": "W_Conifer_BarkLodgepole", "spruce": "W_Conifer_BarkSpruce", "dead": "W_Conifer_BarkDead"}


def materials(bark=None):
    """Slot 0: needles, twigs, cones, coloured by the palette. Slot 1: a bark scan. Pictures lie beside the meshes, shared by all."""
    t = "textures/"
    images = [t + "conifer_palette.png"]
    mats = [{"name": "W_Conifer_Needles", "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0, "texCoord": 1}, "metallicFactor": 0.0, "roughnessFactor": 0.6}}]
    if bark:
        images += [f"{t}bark_{bark}_basecolor.jpg", f"{t}bark_{bark}_normal.jpg", f"{t}bark_{bark}_orm.jpg"]
        mats.append({"name": BARK[bark], "pbrMetallicRoughness": {"baseColorTexture": {"index": 1}, "metallicRoughnessTexture": {"index": 3}, "metallicFactor": 0.0, "roughnessFactor": 1.0},
                     "normalTexture": {"index": 2}, "occlusionTexture": {"index": 3}})
    return mats, images


def record(note, kind=None):
    """conifer.json: what every file holds."""
    path = os.path.join(OUT, "conifer.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    old.update(note)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(old.items())), f, indent=1)


def tree(name):
    t = time.time()
    spec = ct.TREES[name]
    plant, sk = ct.make(spec)
    mats, images = materials(plant.bark.name)
    parts = [(a, i) for i, a in enumerate(plant.arrays) if a is not None]
    file = f"conifer_{name}.glb"
    size = wc.write_glb(os.path.join(OUT, file), file[:-4], parts, mats, images)
    P = np.concatenate([a[0] for a, _ in parts])
    lo, hi = P.min(0), P.max(0)
    tl, tw = plant.triangles()
    record({name: {"file": file, "species": spec["kind"], "height": round(float(hi[2]), 2), "width": [round(float(hi[0] - lo[0]), 2), round(float(hi[1] - lo[1]), 2)], "below_ground": round(float(-lo[2]), 2),
                   "stem_diameter": spec["dbh"], "triangles": tl + tw, "needle_slot": tl, "bark_slot": tw, "bark": plant.bark.name, "vertices": len(P), "bytes": size, **plant.info}})
    print(f"{name}: {tl + tw} triangles ({tl} needle slot, {tw} bark), {hi[2]:.2f} m high, {hi[0] - lo[0]:.2f} x {hi[1] - lo[1]:.2f} m, {size / 1e6:.1f} MB, {plant.info}, {time.time() - t:.0f} s", flush=True)
    import conifer_patch
    conifer_patch.far_of(name, plant, sk, spec)
    return plant, sk


def main():
    what = sys.argv[1:] or ["all"]
    conifer_palette.write(os.path.join(OUT, "textures"))
    if "textures" in what:
        import conifer_textures as tx
        for make in tx.ALL.values():
            make(os.path.join(OUT, "_src"), os.path.join(OUT, "textures"))
        what = [w for w in what if w != "textures"]
    for n in ct.TREES:
        if any(w in ("all", "trees") or n.startswith(w) for w in what):
            tree(n)
    if any(w in ("all", "patches") or w.startswith(("patch", "far")) for w in what):
        import conifer_patch
        conifer_patch.main([w for w in what if w != "patches" and w.startswith(("patch", "far"))])


if __name__ == "__main__":
    main()
