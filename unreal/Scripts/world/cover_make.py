"""Makes everything that grows lower than a shrub: meadow patches, far patches, roadside clumps, wildflowers and litter, all as real triangles, plus their palette and a manifest.

Usage: python cover_make.py [name or group ...]        without names everything; a group is the first word of the names (meadow, far, verge, flower, litter)
Output: Import/World/Cover/<name>.glb, cover_palette.png and .json, cover.json. Every asset has its own seed: the same script gives the same files.
Needs numpy and Pillow only."""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cover_colours
import cover_forbs as forbs
import cover_grass as grass
from cover_lib import Palette

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Import", "World", "Cover"))
MATERIALS = {"plant": {"name": "W_Cover_Plant", "texture": "cover_palette.png", "uv": 1, "roughness": 0.6, "double": True},
             "twig": {"name": "W_Cover_Twig", "texture": "textures/bark_willow_02/bark_willow_02_diff_1k.jpg", "normal": "textures/bark_willow_02/bark_willow_02_nor_gl_1k.jpg", "uv": 0, "roughness": 0.9, "double": False, "tiled": True}}
palette = Palette(cover_colours.ROWS)

TALL = {
    "meadow_tall_01": dict(seed=101, mix={"bluegrass": 0.36, "brome": 0.42, "fescue": 0.04, "wheat": 0.08, "redtop": 0.08}, ripe=0.30, clumps=342),
    "meadow_tall_02": dict(seed=102, mix={"bluegrass": 0.18, "brome": 0.62, "timothy": 0.08, "wheat": 0.04, "redtop": 0.08}, height=1.06, ripe=0.40, clumps=318),
    "meadow_tall_03": dict(seed=103, mix={"bluegrass": 0.36, "fescue": 0.12, "wheat": 0.30, "june": 0.06, "redtop": 0.12}, height=0.96, ripe=0.40, tone=0.02, clumps=312),
    "meadow_tall_04": dict(seed=104, mix={"bluegrass": 0.62, "brome": 0.16, "timothy": 0.14, "wheat": 0.08}, height=0.92, ripe=0.25, tone=-0.02, forbs=30, straw=0.8, clumps=370),
    "meadow_tall_05": dict(seed=105, mix={"bluegrass": 0.34, "brome": 0.34, "wheat": 0.10, "redtop": 0.22}, height=1.0, ripe=0.52, tone=0.05, straw=1.40, forbs=10, clumps=330),
}
LOW = {                                                                                   # the strip between the gravel and the meadow
    "meadow_low_01": dict(seed=151, mix={"bluegrass": 0.50, "june": 0.18, "fescue": 0.18, "wheat": 0.14}, height=0.52, ripe=0.50, tone=0.03, clumps=430, forbs=26, culms=0.8, gaps=0.55, bare=0.2, mat=1500),
    "meadow_low_02": dict(seed=152, mix={"bluegrass": 0.62, "fescue": 0.10, "brome": 0.14, "june": 0.14}, height=0.58, ripe=0.40, tone=-0.01, clumps=420, forbs=36, culms=0.7, gaps=0.40, bare=0.1, mat=1200, straw=0.8),
    "meadow_low_03": dict(seed=153, mix={"june": 0.34, "fescue": 0.32, "wheat": 0.20, "bluegrass": 0.14}, height=0.46, ripe=0.70, tone=0.12, clumps=385, forbs=18, culms=1.0, gaps=0.70, bare=0.35, mat=1900, straw=1.3),
}
DRY = {
    "meadow_dry_01": dict(seed=201, plants=58),
    "meadow_dry_02": dict(seed=202, plants=42, big=(0.022, 0.066), mat=2900, bare=0.45, dryness=0.4, seedlings=60, plumes=2, tone=0.22),
    "meadow_dry_03": dict(seed=203, plants=54, big=(0.022, 0.064), tone=0.30, dryness=0.7, old=0.42, mat=4600, ripe=0.8, per_stalk=4.0, plumes=7),
    "meadow_dry_04": dict(seed=204, plants=42, big=(0.032, 0.084), tone=0.08, dryness=0.18, old=0.18, mat=3800, long=(0.17, 0.31), height=(0.30, 0.50), bare=0.12, plumes=3),
}
FAR = {
    "far_tall_01": dict(seed=301, rows={"bluegrass": 0.42, "brome": 0.44, "wheat": 0.14}, shoots=15000, wide=(0.0055, 0.0115), long=(0.26, 0.52), tone=0.22, straw=0.14, heads_=2300, head_size=(0.045, 0.095, 0.006, 0.011), head_rows={"brome_head": 0.78, "russet_head": 0.12, "bluegrass_head": 0.10}, ripe=0.30, top=(0.44, 0.66)),
    "far_tall_02": dict(seed=302, rows={"bluegrass": 0.24, "brome": 0.68, "wheat": 0.08}, shoots=15000, wide=(0.0058, 0.0118), long=(0.27, 0.54), tone=0.21, straw=0.12, heads_=2500, head_size=(0.045, 0.095, 0.006, 0.011), head_rows={"brome_head": 0.84, "russet_head": 0.08, "timothy_head": 0.08}, ripe=0.38, top=(0.46, 0.68), height=1.04),
    "far_tall_03": dict(seed=303, rows={"bluegrass": 0.48, "wheat": 0.36, "fescue": 0.16}, shoots=15000, wide=(0.0050, 0.0100), long=(0.24, 0.48), tone=0.27, straw=0.17, heads_=2100, head_size=(0.045, 0.095, 0.006, 0.011), head_rows={"brome_head": 0.30, "russet_head": 0.25, "wheat_head": 0.25, "bluegrass_head": 0.20}, ripe=0.42, top=(0.42, 0.64), height=0.96),
    "far_dry_01": dict(seed=311, rows={"bunch": 1.0}, shoots=13500, wide=(0.0036, 0.0072), long=(0.14, 0.27), tone=0.24, straw=0.30, heads_=820, head_rows={"fescue_head": 0.6, "wheat_head": 0.4}, ripe=0.60, top=(0.22, 0.42), plants=205, first=(0.05, 0.50), amount=(0.10, 0.80), mat=1000, head_size=(0.035, 0.075, 0.005, 0.009)),
    "far_dry_02": dict(seed=312, rows={"bunch": 1.0}, shoots=13000, wide=(0.0036, 0.0072), long=(0.13, 0.26), tone=0.32, straw=0.42, heads_=900, head_rows={"fescue_head": 0.6, "wheat_head": 0.4}, ripe=0.72, top=(0.22, 0.42), plants=190, first=(0.05, 0.50), amount=(0.10, 0.80), mat=1200, head_size=(0.035, 0.075, 0.005, 0.009)),
}

MOWN = {
    "meadow_mown_01": dict(seed=401),
    "meadow_mown_02": dict(seed=402, tone=0.24, high=(0.06, 0.16), dry=0.26, cut=1700),
    "meadow_mown_03": dict(seed=403, tone=0.36, high=(0.04, 0.12), dry=0.45, cut=3200, shoots=3900),
}
FLOWERS = {
    "flower_balsamroot_01": (forbs.balsamroot, dict(seed=501)),
    "flower_balsamroot_02": (forbs.balsamroot, dict(seed=502, leaves=22, flowers=9, height=(0.30, 0.46), spread_=0.85)),
    "flower_balsamroot_03": (forbs.balsamroot, dict(seed=503, leaves=42, flowers=26, height=(0.38, 0.60), old=0.45, spread_=1.06)),
    "flower_lupine_01": (forbs.lupine, dict(seed=511, stems_=9)),
    "flower_lupine_02": (forbs.lupine, dict(seed=512, stems_=5, height=(0.30, 0.46), radius=0.03, bloom=0.8)),
    "flower_lupine_03": (forbs.lupine, dict(seed=513, stems_=15, height=(0.36, 0.60), radius=0.085, bloom=0.8)),
    "flower_paintbrush_01": (forbs.paintbrush, dict(seed=521, stems_=5)),
    "flower_paintbrush_02": (forbs.paintbrush, dict(seed=522, stems_=2, height=(0.24, 0.36), tone=0.55, radius=0.015)),
    "flower_paintbrush_03": (forbs.paintbrush, dict(seed=523, stems_=9, height=(0.28, 0.48), tone=0.22, radius=0.055)),
    "flower_yarrow_01": (forbs.yarrow, dict(seed=531, stems_=5)),
    "flower_yarrow_02": (forbs.yarrow, dict(seed=532, stems_=3, height=(0.24, 0.38), radius=0.02, basal=8)),
    "flower_yarrow_03": (forbs.yarrow, dict(seed=533, stems_=9, height=(0.32, 0.54), radius=0.06, basal=18, tone=0.35)),
    "flower_geranium_01": (forbs.geranium, dict(seed=541, stems_=7)),
    "flower_geranium_02": (forbs.geranium, dict(seed=542, stems_=4, height=(0.28, 0.42), radius=0.035, basal=9)),
    "flower_geranium_03": (forbs.geranium, dict(seed=543, stems_=10, height=(0.36, 0.60), radius=0.075, basal=20, flowers=0.6)),
    "flower_buckwheat_01": (forbs.buckwheat, dict(seed=551)),
    "flower_buckwheat_02": (forbs.buckwheat, dict(seed=552, scapes=9, tone=0.36, spread_=0.09, leaves=100, height=(0.09, 0.18))),
    "flower_buckwheat_03": (forbs.buckwheat, dict(seed=553, scapes=24, tone=0.70, spread_=0.17, leaves=210, height=(0.12, 0.27))),
}
VERGE = {
    "verge_01_cheatgrass": (forbs.cheatgrass, dict(seed=601, tone=0.38)),
    "verge_02_cheatgrass_ripe": (forbs.cheatgrass, dict(seed=602, tone=0.85, culms=14)),
    "verge_03_foxtail_barley": (forbs.foxtail, dict(seed=603, tone=0.42)),
    "verge_04_sweet_clover": (forbs.sweet_clover, dict(seed=604)),
    "verge_05_plantain": (forbs.plantain, dict(seed=605)),
    "verge_06_dandelion": (forbs.dandelion, dict(seed=606)),
    "verge_07_mustard": (forbs.mustard, dict(seed=607)),
    "verge_08_dry_stalks": (forbs.dry_stalks, dict(seed=608)),
    "verge_09_wheatgrass": (forbs.verge_wheat, dict(seed=609)),
    "verge_10_sheep_sorrel": (forbs.sorrel, dict(seed=610)),
    "verge_11_bluegrass": (forbs.low_tuft, dict(seed=611)),
    "verge_12_foxtail_young": (forbs.foxtail, dict(seed=612, tone=0.12, culms=9, height=(0.18, 0.32), radius=0.03, green=0.18)),
    "verge_13_cheatgrass_small": (forbs.cheatgrass, dict(seed=613, tone=0.60, culms=7, height=(0.11, 0.22), radius=0.018)),
    "verge_14_dry_tuft": (forbs.low_tuft, dict(seed=614, n=210, radius=0.07, long=(0.08, 0.22), row="bunch", tone=0.45, culms=8, dry=0.45, width=(0.0015, 0.0026), head="fescue", ripe=0.8)),
}
LITTER = {
    "litter_01_grass": (forbs.litter, dict(seed=701, grass=2300, leaves=14, sticks=5, pebbles=5)),
    "litter_02_leaves": (forbs.litter, dict(seed=702, grass=480, leaves=270, sticks=12, pebbles=6)),
    "litter_03_twigs": (forbs.litter, dict(seed=703, grass=620, leaves=60, sticks=40, pebbles=26)),
}


def recipes():
    out = {}
    for name, k in {**TALL, **LOW}.items():
        out[name] = (lambda k=k: grass.tall_patch(palette, **k), 2.0)
    for name, k in DRY.items():
        out[name] = (lambda k=k: grass.dry_patch(palette, **k), 2.0)
    for name, k in FAR.items():
        out[name] = (lambda k=k: grass.far_patch(palette, **k), 4.0)
    for name, k in MOWN.items():
        out[name] = (lambda k=k: grass.mown_patch(palette, **k), 2.0)
    for group, spacing in ((FLOWERS, None), (VERGE, None), (LITTER, 1.0)):
        for name, (make, k) in group.items():
            out[name] = (lambda make=make, k=k: make(palette, **k), spacing)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    palette.save(OUT)
    wanted, manifest = sys.argv[1:], os.path.join(OUT, "cover.json")
    listing = json.load(open(manifest)) if os.path.exists(manifest) else {}
    every = recipes()
    for name, (make, spacing) in every.items():
        if wanted and name not in wanted and name.split("_")[0] not in wanted and "_".join(name.split("_")[:2]) not in wanted:
            continue
        t = time.time()
        m = make()
        path = os.path.join(OUT, name + ".glb")
        m.save(path, name, MATERIALS)
        p = np.concatenate([q["position"] for q in m.out.values()])
        faces = np.concatenate([q["position"][q["index"]] for q in m.out.values()])
        area = float(np.linalg.norm(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), axis=1).sum() / 2)
        listing[name] = {"file": name + ".glb", "triangles": int(m.triangles()), "vertices": int(len(p)), "bytes": os.path.getsize(path), "height": round(m.top, 3), "reach": round(float(np.hypot(p[:, 0], p[:, 1]).max()), 3),
                         "spacing": spacing, "leaf_area": round(area, 2), "pieces": m.pieces, "materials": [MATERIALS[k]["name"] for k in m.out]}
        print(f"{name:22s} {m.triangles():7d} triangles {os.path.getsize(path) / 1e6:5.1f} MB  top {m.top:.2f} reach {listing[name]['reach']:.2f}  leaf area {area:6.2f}  {time.time() - t:4.1f} s  {m.count}", flush=True)
    listing = {k: listing[k] for k in every if k in listing}
    json.dump(listing, open(manifest, "w"), indent=1)
    print(f"{len(listing)} assets in {OUT}")


if __name__ == "__main__":
    main()
