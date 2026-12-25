"""Makes the package "woody": sagebrush, rabbitbrush, willows, aspens, cottonwoods, dead wood -> Import/World/Woody/*.glb
Usage: python woody_make.py [all | textures | <plant name or start of it> ...]
Order from scratch: python -I woody_fetch.py; python woody_make.py textures; python woody_make.py all
Runs with the system Python (numpy, Pillow; numba makes the growth fast). Every plant is made from a fixed seed: the same call gives the same file."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
import woody_core as wc, woody_palette, woody_plants as wp

OUT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Woody"))


def materials(bark):
    """Slot 0: leaves and twigs, coloured by the palette. Slot 1: bark. Pictures lie beside the meshes, shared by all plants."""
    t = "textures/"; images = [t + "woody_palette.png"]
    leaf = {"name": "W_Woody_Leaves", "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0, "texCoord": 1}, "metallicFactor": 0.0, "roughnessFactor": 0.6}}
    mats = [leaf]
    if bark:
        pic = wp.PICTURE.get(bark, bark); images += [f"{t}{pic}_basecolor.jpg", f"{t}{pic}_normal.jpg", f"{t}{pic}_orm.jpg"]
        mats.append({"name": wp.MATERIAL[bark], "pbrMetallicRoughness": {**({"baseColorFactor": [*wp.TINT[bark], 1.0]} if bark in wp.TINT else {}), "baseColorTexture": {"index": 1}, "metallicRoughnessTexture": {"index": 3}, "metallicFactor": 0.0, "roughnessFactor": 1.0}, "normalTexture": {"index": 2}, "occlusionTexture": {"index": 3}})
    return mats, images


def make(name, note):
    t = time.time(); plant = wp.SPECIES[name](); tex = plant.bark.name; mats, images = materials(tex); parts = [(a, i) for i, a in enumerate(plant.arrays) if a is not None]
    size = wc.write_glb(os.path.join(OUT, f"woody_{name}.glb"), f"woody_{name}", parts, mats, images)
    P = np.concatenate([a[0] for a, _ in parts]); lo, hi = P.min(0), P.max(0); tl, tw = plant.triangles()
    note[name] = {"file": f"woody_{name}.glb", "height": round(float(hi[2]), 2), "width": [round(float(hi[0] - lo[0]), 2), round(float(hi[1] - lo[1]), 2)], "below_ground": round(float(-lo[2]), 2), "triangles": tl + tw, "leaf_slot": tl, "bark_slot": tw, "vertices": len(P), "bytes": size, **plant.info}
    print(f"{name}: {tl + tw} triangles ({tl} leaf slot, {tw} bark), {hi[2]:.2f} m high, {hi[0]-lo[0]:.2f} x {hi[1]-lo[1]:.2f} m, {size/1e6:.1f} MB, {plant.info}, {time.time()-t:.0f} s", flush=True)


def main():
    what = sys.argv[1:] or ["all"]; woody_palette.write(os.path.join(OUT, "textures"))
    if "textures" in what:
        import woody_textures as tx
        for w in ("sage", "cottonwood", "aspen", "deadwood"): getattr(tx, w)(os.path.join(OUT, "textures"))
        what = [w for w in what if w != "textures"]
    path = os.path.join(OUT, "woody.json"); note = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for n in wp.SPECIES:
        if "all" in what or any(n.startswith(w) for w in what): make(n, note); json.dump({k: note[k] for k in wp.SPECIES if k in note}, open(path, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__": main()
