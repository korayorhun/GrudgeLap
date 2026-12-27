"""Makes everything that grows lower than a shrub: meadow patches, far patches, roadside clumps, wildflowers and litter, all as real triangles, plus their palette and a manifest.

Usage: python cover_make.py [name or group ...]        without names everything; a group is the first word of the names (meadow, far, verge, fringe, stem, flower, stalk, litter, floor, soil, mat, barley)
Output: Import/World/Cover/<name>.glb, cover_palette.png and .json, cover.json. Every asset has its own seed: the same script gives the same files.
Needs numpy and Pillow only."""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cover_colours
import cover_floor as floor
import cover_forbs as forbs
import cover_grass as grass
from cover_lib import Palette

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Import", "World", "Cover"))
MATERIALS = {"plant": {"name": "W_Cover_Plant", "texture": "cover_palette.png", "uv": 1, "roughness": 0.6, "double": True},
             "twig": {"name": "W_Cover_Twig", "texture": "textures/bark_willow_02/bark_willow_02_diff_1k.jpg", "normal": "textures/bark_willow_02/bark_willow_02_nor_gl_1k.jpg", "uv": 0, "roughness": 0.9, "double": False, "tiled": True}}
palette = Palette(cover_colours.ROWS)

# Every build is mostly of one kind, and scatter.py lays kinds in stands: 01 and 04 yellow-green, 02 and 03 blue-green, 05 and 06 russet, 07 and 08 laid by the wind and the rain.
TALL = {
    "meadow_tall_01": dict(seed=101, mix={"bluegrass": 0.38, "brome": 0.42, "fescue": 0.04, "wheat": 0.08, "redtop": 0.08}, ripe=0.30, clumps=335, pebbles=14, sticks=16, leaves=24),
    "meadow_tall_02": dict(seed=102, mix={"bluebrome": 0.66, "bluegrass": 0.18, "timothy": 0.06, "redtop": 0.10}, height=1.08, ripe=0.34, clumps=300, straw=0.9, sticks=12, leaves=24),
    "meadow_tall_03": dict(seed=103, mix={"bluewheat": 0.60, "fescue": 0.12, "bluegrass": 0.16, "june": 0.06, "redtop": 0.06}, height=0.98, ripe=0.42, tone=0.02, clumps=305, pebbles=26, sticks=20, leaves=16, bare=0.2),
    "meadow_tall_04": dict(seed=104, mix={"bluegrass": 0.62, "brome": 0.16, "timothy": 0.14, "wheat": 0.08}, height=0.84, ripe=0.25, tone=-0.04, forbs=34, straw=0.8, clumps=360, uneven=1.9, sticks=10, leaves=30),
    "meadow_tall_05": dict(seed=105, mix={"bluegrass": 0.28, "brome": 0.24, "wheat": 0.08, "redtop": 0.40}, height=1.0, ripe=0.52, tone=0.03, straw=1.40, forbs=10, clumps=315, sticks=18, leaves=16),
    "meadow_tall_06": dict(seed=106, mix={"cheat": 0.46, "fescue": 0.20, "bluegrass": 0.14, "redtop": 0.20}, height=0.92, ripe=0.62, tone=0.05, straw=1.30, forbs=8, clumps=330, gaps=0.25, bare=0.25, pebbles=34, sticks=26, leaves=12, uneven=1.8),
    "meadow_tall_07": dict(seed=107, mix={"brome": 0.52, "bluebrome": 0.24, "bluegrass": 0.18, "redtop": 0.06}, height=1.10, ripe=0.42, tone=0.02, clumps=290, forbs=8, lodged=0.95, straw=1.2, leaves=10),
    "meadow_tall_08": dict(seed=108, mix={"bluegrass": 0.42, "brome": 0.30, "redtop": 0.18, "wheat": 0.10}, height=1.0, ripe=0.55, tone=0.07, clumps=310, forbs=10, lodged=0.60, straw=1.7, uneven=2.0, leaves=14),
}
LOW = {                                                                                   # the strip between the gravel and the meadow
    "meadow_low_01": dict(seed=151, mix={"bluegrass": 0.50, "june": 0.18, "fescue": 0.18, "wheat": 0.14}, height=0.52, ripe=0.50, tone=0.03, clumps=400, forbs=26, culms=0.8, gaps=0.55, bare=0.2, mat=1500, pebbles=60, sticks=22, leaves=14),
    "meadow_low_02": dict(seed=152, mix={"bluegrass": 0.46, "bluewheat": 0.18, "fescue": 0.10, "brome": 0.12, "june": 0.14}, height=0.58, ripe=0.40, tone=-0.01, clumps=390, forbs=36, culms=0.7, gaps=0.40, bare=0.1, mat=1200, straw=0.8, pebbles=30, sticks=16, leaves=20),
    "meadow_low_03": dict(seed=153, mix={"june": 0.30, "fescue": 0.28, "cheat": 0.20, "wheat": 0.12, "bluegrass": 0.10}, height=0.46, ripe=0.70, tone=0.12, clumps=360, forbs=18, culms=1.0, gaps=0.70, bare=0.35, mat=1900, straw=1.3, pebbles=110, sticks=36, leaves=8),
}
DRY = {
    "meadow_dry_01": dict(seed=201, plants=56, pebbles=60, sticks=26, bits=20),
    "meadow_dry_02": dict(seed=202, plants=42, big=(0.018, 0.074), mat=2700, bare=0.45, dryness=0.4, seedlings=60, plumes=2, tone=0.22, pebbles=130, sticks=44, bits=16, dung=1),
    "meadow_dry_03": dict(seed=203, plants=52, big=(0.018, 0.070), tone=0.30, dryness=0.7, old=0.42, mat=4300, ripe=0.8, per_stalk=4.0, plumes=8, pebbles=50, sticks=40, bits=20),
    "meadow_dry_04": dict(seed=204, plants=42, big=(0.026, 0.092), tone=0.08, dryness=0.18, old=0.18, mat=3500, long=(0.17, 0.33), height=(0.30, 0.56), bare=0.12, plumes=3, pebbles=40, sticks=20, bits=26),
    "meadow_dry_05": dict(seed=205, plants=30, big=(0.018, 0.066), tone=0.26, dryness=0.5, old=0.34, mat=2300, bare=0.40, seedlings=40, cheats=120, plumes=4, pebbles=110, sticks=40, bits=12),
}
# Stalks of the far tall stands (width at the foot and the top, palette): as thin and as green as the near ones'. Flat ribbons of three millimetres are what the simplified mesh keeps longest: at 96 m, where the near
# patches end, the meadow turned to pale straw along a line (0.97).
THIN = (0.0014, 0.0012, 0.13)
FAR = {
    "far_tall_01": dict(seed=301, rows={"bluegrass": 0.42, "brome": 0.44, "wheat": 0.14}, shoots=15000, wide=(0.0055, 0.0115), long=(0.26, 0.52), tone=0.22, straw=0.14, heads_=2300, head_size=(0.045, 0.095, 0.006, 0.011), head_rows={"brome_head": 0.78, "russet_head": 0.12, "bluegrass_head": 0.10}, ripe=0.30, top=(0.44, 0.66), stalk=THIN),
    "far_tall_02": dict(seed=302, rows={"bluegrass": 0.24, "brome": 0.68, "wheat": 0.08}, shoots=15000, wide=(0.0058, 0.0118), long=(0.27, 0.54), tone=0.21, straw=0.12, heads_=2500, head_size=(0.045, 0.095, 0.006, 0.011), head_rows={"brome_head": 0.84, "russet_head": 0.08, "timothy_head": 0.08}, ripe=0.38, top=(0.46, 0.68), height=1.04, stalk=THIN),
    "far_tall_03": dict(seed=303, rows={"bluegrass": 0.48, "wheat": 0.36, "fescue": 0.16}, shoots=15000, wide=(0.0050, 0.0100), long=(0.24, 0.48), tone=0.27, straw=0.17, heads_=2100, head_size=(0.045, 0.095, 0.006, 0.011), head_rows={"brome_head": 0.30, "russet_head": 0.25, "wheat_head": 0.25, "bluegrass_head": 0.20}, ripe=0.42, top=(0.42, 0.64), height=0.96, stalk=THIN),
    "far_dry_01": dict(seed=311, rows={"bunch": 1.0}, shoots=13500, wide=(0.0036, 0.0072), long=(0.14, 0.27), tone=0.24, straw=0.30, heads_=820, head_rows={"fescue_head": 0.6, "wheat_head": 0.4}, ripe=0.60, top=(0.22, 0.42), plants=205, first=(0.05, 0.50), amount=(0.10, 0.80), mat=1000, head_size=(0.035, 0.075, 0.005, 0.009)),
    "far_dry_02": dict(seed=312, rows={"bunch": 1.0}, shoots=13000, wide=(0.0036, 0.0072), long=(0.13, 0.26), tone=0.32, straw=0.42, heads_=900, head_rows={"fescue_head": 0.6, "wheat_head": 0.4}, ripe=0.72, top=(0.22, 0.42), plants=190, first=(0.05, 0.50), amount=(0.10, 0.80), mat=1200, head_size=(0.035, 0.075, 0.005, 0.009)),
}

MOWN = {
    "meadow_mown_01": dict(seed=401),
    "meadow_mown_02": dict(seed=402, tone=0.24, high=(0.06, 0.16), dry=0.26, cut=1700),
    "meadow_mown_03": dict(seed=403, tone=0.36, high=(0.04, 0.12), dry=0.45, cut=3200, shoots=3900),
}
# Five or six builds of every flower, from a single stalk to an old clump: with three a clump was known again in the same picture (0.97). scatter.py gives every plant the build whose nearest other plant stands farthest.
FLOWERS = {
    "flower_balsamroot_01": (forbs.balsamroot, dict(seed=501)),
    "flower_balsamroot_02": (forbs.balsamroot, dict(seed=502, leaves=22, flowers=9, height=(0.30, 0.46), spread_=0.85)),
    "flower_balsamroot_03": (forbs.balsamroot, dict(seed=503, leaves=42, flowers=26, height=(0.38, 0.60), old=0.45, spread_=1.06)),
    "flower_balsamroot_04": (forbs.balsamroot, dict(seed=504, leaves=26, flowers=4, height=(0.24, 0.44), old=0.25, spread_=0.95)),
    "flower_balsamroot_05": (forbs.balsamroot, dict(seed=505, leaves=30, flowers=13, height=(0.26, 0.62), old=0.70, spread_=1.10)),
    "flower_balsamroot_06": (forbs.balsamroot, dict(seed=506, leaves=17, flowers=6, height=(0.34, 0.56), old=0.10, spread_=0.72)),
    "flower_lupine_01": (forbs.lupine, dict(seed=511, stems_=9)),
    "flower_lupine_02": (forbs.lupine, dict(seed=512, stems_=5, height=(0.30, 0.46), radius=0.03, bloom=0.8)),
    "flower_lupine_03": (forbs.lupine, dict(seed=513, stems_=15, height=(0.36, 0.60), radius=0.085, bloom=0.8)),
    "flower_lupine_04": (forbs.lupine, dict(seed=514, stems_=7, height=(0.24, 0.52), radius=0.05, bloom=0.45)),
    "flower_lupine_05": (forbs.lupine, dict(seed=515, stems_=11, height=(0.26, 0.44), radius=0.07, bloom=0.95)),
    "flower_lupine_06": (forbs.lupine, dict(seed=516, stems_=3, height=(0.40, 0.62), radius=0.02, bloom=1.0)),
    "flower_paintbrush_01": (forbs.paintbrush, dict(seed=521, stems_=5)),
    "flower_paintbrush_02": (forbs.paintbrush, dict(seed=522, stems_=2, height=(0.24, 0.36), tone=0.55, radius=0.015)),
    "flower_paintbrush_03": (forbs.paintbrush, dict(seed=523, stems_=9, height=(0.28, 0.48), tone=0.22, radius=0.055)),
    "flower_paintbrush_04": (forbs.paintbrush, dict(seed=524, stems_=4, height=(0.20, 0.46), tone=0.75, radius=0.035)),
    "flower_paintbrush_05": (forbs.paintbrush, dict(seed=525, stems_=6, height=(0.18, 0.34), tone=0.42, radius=0.045)),
    "flower_yarrow_01": (forbs.yarrow, dict(seed=531, stems_=5)),
    "flower_yarrow_02": (forbs.yarrow, dict(seed=532, stems_=3, height=(0.24, 0.38), radius=0.02, basal=8)),
    "flower_yarrow_03": (forbs.yarrow, dict(seed=533, stems_=9, height=(0.32, 0.54), radius=0.06, basal=18, tone=0.35)),
    "flower_yarrow_04": (forbs.yarrow, dict(seed=534, stems_=2, height=(0.34, 0.52), radius=0.015, basal=6, tone=0.05)),
    "flower_yarrow_05": (forbs.yarrow, dict(seed=535, stems_=6, height=(0.20, 0.46), radius=0.075, basal=14, tone=0.60)),
    "flower_geranium_01": (forbs.geranium, dict(seed=541, stems_=7)),
    "flower_geranium_02": (forbs.geranium, dict(seed=542, stems_=4, height=(0.28, 0.42), radius=0.035, basal=9)),
    "flower_geranium_03": (forbs.geranium, dict(seed=543, stems_=10, height=(0.36, 0.60), radius=0.075, basal=20, flowers=0.6)),
    "flower_geranium_04": (forbs.geranium, dict(seed=544, stems_=5, height=(0.24, 0.54), radius=0.060, basal=16, flowers=0.35)),
    "flower_geranium_05": (forbs.geranium, dict(seed=545, stems_=3, height=(0.38, 0.60), radius=0.025, basal=7, flowers=0.9)),
    "flower_geranium_06": (forbs.geranium, dict(seed=546, stems_=8, height=(0.26, 0.44), radius=0.090, basal=22, flowers=0.5)),
    "flower_buckwheat_01": (forbs.buckwheat, dict(seed=551)),
    "flower_buckwheat_02": (forbs.buckwheat, dict(seed=552, scapes=9, tone=0.36, spread_=0.09, leaves=100, height=(0.09, 0.18))),
    "flower_buckwheat_03": (forbs.buckwheat, dict(seed=553, scapes=24, tone=0.70, spread_=0.17, leaves=210, height=(0.12, 0.27))),
    "flower_buckwheat_04": (forbs.buckwheat, dict(seed=554, scapes=13, tone=0.18, spread_=0.15, leaves=170, height=(0.08, 0.22))),
    "flower_buckwheat_05": (forbs.buckwheat, dict(seed=555, scapes=7, tone=0.88, spread_=0.11, leaves=120, height=(0.10, 0.20))),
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
# The asphalt's rim (scatter.py, "fringe"): eight pieces of 0.6 m, red, green, russet and thin ones, and the wheatgrass that stands singly in the gravel behind.
FRINGE = {
    "fringe_01_sorrel": (forbs.fringe, dict(seed=621, sorrel_=5, cheat=0, grass=9, tone=0.20)),
    "fringe_02_grass": (forbs.fringe, dict(seed=622, sorrel_=1, cheat=0, grass=19, rosettes=1, size=1.05)),
    "fringe_03_cheat": (forbs.fringe, dict(seed=623, sorrel_=0, cheat=6, grass=9, dry=0.35, green="fescue", tone=0.35, dead=260)),
    "fringe_04_mixed": (forbs.fringe, dict(seed=624, sorrel_=3, cheat=2, grass=12, wheat=1, size=1.10)),
    "fringe_05_low": (forbs.fringe, dict(seed=625, sorrel_=1, cheat=1, grass=10, rosettes=3, size=0.68, dead=190)),
    "fringe_06_grass_tall": (forbs.fringe, dict(seed=626, sorrel_=0, cheat=1, grass=15, wheat=2, size=1.25, green="brome")),
    "fringe_07_sorrel_low": (forbs.fringe, dict(seed=627, sorrel_=5, cheat=1, grass=8, rosettes=1, size=0.80, red=0.68)),
    "fringe_08_dry": (forbs.fringe, dict(seed=628, sorrel_=1, cheat=3, grass=12, dry=0.45, tone=0.34, size=0.92, dead=300)),
    "stem_01": (forbs.gravel_stems, dict(seed=631)),
    "stem_02": (forbs.gravel_stems, dict(seed=632, culms=(2, 4), height=(0.30, 0.50))),
    "stem_03": (forbs.gravel_stems, dict(seed=633, feet=3, culms=(2, 5), height=(0.34, 0.66))),
    "stem_04": (forbs.gravel_stems, dict(seed=634, feet=2, culms=(5, 10), height=(0.40, 0.68), gap=0.07)),
}
LITTER = {
    "litter_01_grass": (forbs.litter, dict(seed=701, grass=2300, leaves=14, sticks=5, pebbles=5)),
    "litter_02_leaves": (forbs.litter, dict(seed=702, grass=480, leaves=270, sticks=12, pebbles=6)),
    "litter_03_twigs": (forbs.litter, dict(seed=703, grass=620, leaves=60, sticks=40, pebbles=26)),
}

# A pine wood's floor, 2 m wide: needles and cones, sticks and boughs, whortleberry, pinegrass (scatter.py, "floor"); and what lies on bare dry soil, 1.5 m wide ("soil").
FLOOR = {
    "floor_01_needles": (floor.pine_floor, dict(seed=721, fallen_needles=5200, cones_=17, sticks=24, boughs_=0, bark_=46, grass=3, tone=0.30)),
    "floor_02_boughs": (floor.pine_floor, dict(seed=722, fallen_needles=3300, cones_=10, sticks=36, boughs_=4, bark_=40, grass=4, tone=0.45, clothed=0.6)),
    "floor_03_whortle": (floor.pine_floor, dict(seed=723, fallen_needles=2600, cones_=8, sticks=18, boughs_=1, bark_=20, green=30, grass=5, tone=0.40, clothed=0.0)),
    "floor_04_grass": (floor.pine_floor, dict(seed=724, fallen_needles=2700, cones_=8, sticks=16, boughs_=1, bark_=16, green=5, grass=30, tone=0.42, straw=420)),
    "floor_05_sticks": (floor.pine_floor, dict(seed=725, fallen_needles=3900, cones_=14, sticks=50, boughs_=2, bark_=60, green=4, grass=2, tone=0.55, clothed=0.3)),
}
SOIL = {
    "soil_01_pebbles": (floor.soil, dict(seed=741, pebbles=74, clods=18, straws=46, sticks=5, leaves=8, size=(0.005, 0.052))),
    "soil_02_twigs": (floor.soil, dict(seed=742, pebbles=22, clods=24, straws=90, sticks=20, leaves=22, straw=240)),
    "soil_03_clods": (floor.soil, dict(seed=743, pebbles=26, clods=60, straws=52, sticks=6, leaves=8, green=11, size=(0.005, 0.030))),
    "soil_04_dung": (floor.soil, dict(seed=744, pebbles=30, clods=20, straws=60, sticks=7, leaves=12, dung=1, straw=200)),
}
# What covers the ground between the tufts of a closed meadow and on the flats, 1.9 m wide ("mat"): thick straw, straw with low green in it, a torn mat with soil and pebbles, cobbles of the old river, twigs.
MATS = {
    "mat_01_straw": (floor.mat, dict(seed=791, straw=2300, tone=0.52, bare=0.20, greens=12, forbs=3, broad=1250)),
    "mat_02_green": (floor.mat, dict(seed=792, straw=1600, tone=0.56, bare=0.10, greens=48, forbs=13, clods=8, pebbles=4, sticks=1, broad=820)),
    "mat_03_torn": (floor.mat, dict(seed=793, straw=1000, tone=0.55, bare=0.0, patch=0.5, greens=20, forbs=5, leaves=26, clods=70, pebbles=34, cobbles=3, sticks=6, straws=60, broad=420)),
    "mat_04_cobbles": (floor.mat, dict(seed=794, straw=600, tone=0.45, bare=0.0, greens=6, forbs=1, leaves=10, clods=46, pebbles=120, cobbles=17, sticks=9, straws=60, size=(0.007, 0.056), broad=150)),
    "mat_05_twigs": (floor.mat, dict(seed=795, straw=900, tone=0.48, bare=0.05, patch=0.45, greens=9, forbs=2, leaves=34, clods=34, pebbles=50, cobbles=5, sticks=34, straws=90, size=(0.006, 0.050), broad=380)),
}
# Last year's dead: mullein as high as a man's chest, rust-brown dock. Each stands alone or in twos and threes by the road and the yards ("stalk").
STALKS = {
    "stalk_01_mullein": (forbs.mullein, dict(seed=761, height=1.32)),
    "stalk_02_mullein_arms": (forbs.mullein, dict(seed=762, height=1.55, arms=3, live=0.3)),
    "stalk_03_mullein_low": (forbs.mullein, dict(seed=763, height=0.86, live=0.8)),
    "stalk_04_mullein": (forbs.mullein, dict(seed=764, height=1.12, arms=1)),
    "stalk_05_dock": (forbs.dock, dict(seed=771)),
    "stalk_06_dock_small": (forbs.dock, dict(seed=772, stems_=2, height=(0.38, 0.60), tone=0.60, leaves=9)),
    "stalk_07_dock_old": (forbs.dock, dict(seed=773, stems_=5, height=(0.46, 0.90), tone=0.82, leaves=5)),
}
# The barley field: five closed pieces, a thin one, two laid by the rain, one with the sprayer's wheel tracks (scatter.py, "barley").
BARLEY = {
    "barley_01": (grass.barley_patch, dict(seed=781)),
    "barley_02": (grass.barley_patch, dict(seed=782, height=0.78, ripe=0.45, wind=-0.22)),
    "barley_03": (grass.barley_patch, dict(seed=783, height=0.70, ripe=0.32, nod=1.2)),
    "barley_04": (grass.barley_patch, dict(seed=784, height=0.75, ripe=0.50, wind=-0.30, nod=0.9)),
    "barley_05_thin": (grass.barley_patch, dict(seed=785, culms=470, height=0.58, ripe=0.62, thin=0.55, weeds=9)),
    "barley_06_lodged": (grass.barley_patch, dict(seed=786, height=0.76, ripe=0.50, lodged=0.85)),
    "barley_07_lodged": (grass.barley_patch, dict(seed=787, height=0.74, ripe=0.44, lodged=0.60, wind=0.3)),
    "barley_08_ruts": (grass.barley_patch, dict(seed=788, height=0.72, ruts=(-0.78, 0.78), weeds=3)),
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
    for group, spacing in ((FLOWERS, None), (VERGE, None), (FRINGE, None), (STALKS, None), (LITTER, 1.0), (FLOOR, 2.0), (SOIL, 1.5), (MATS, 1.9)):
        for name, (make, k) in group.items():
            out[name] = (lambda make=make, k=k: make(palette, **k), spacing)
    for name, (make, k) in BARLEY.items():
        out[name] = (lambda make=make, k=k: make(palette, **k), 2.0)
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
