"""Lays the photographed country over the level: ground, plants, trees, road, buildings, steel, props (the packages under Import/World).

In the editor commandlet: -run=pythonscript -script="dress.py <steps, comma-separated, or all> <from map> <to map>", for work on single steps: the source level is
opened, dressed and saved under the other name. build.cmd runs all of them over the level it has built. Every step removes what it replaces, so it may run
again on a level it has dressed already.
"""
import glob
import json
import math
import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animals
import birds
import built
import cars
import crash
import far
import heavy
import lens
import shade
import paint
import parked
import road_materials
import ue
from ue import SOURCES, eal, log, mel, scene

TA_CLAMP, TA_WRAP = unreal.TextureAddress.TA_CLAMP, unreal.TextureAddress.TA_WRAP


# ---- the ground ------------------------------------------------------------------------------------------

def ground_material():
    folder = os.path.join(SOURCES, "Ground")
    layers = range(5)
    plan = {name: ue.texture("Ground", f"T_{name}", os.path.join(folder, f"{name}.png"), kind, address=TA_CLAMP, stay=True)
            for name, kind in (("plan_a", "linear"), ("plan_b", "linear"), ("plan_c", "linear"), ("plan_far", "colour"), ("plan_outer", "colour"))}
    noise = ue.texture("Ground", "T_noise", os.path.join(folder, "noise.png"), "linear", stay=True)
    colours = ue.texture_array("Ground", "T_layer_colours", [ue.texture("Ground", f"T_layer_{i}_colour", os.path.join(folder, f"layer_{i}_colour.png"), "colour") for i in layers], "colour")
    surfaces = ue.texture_array("Ground", "T_layer_surfaces", [ue.texture("Ground", f"T_layer_{i}_surface", os.path.join(folder, f"layer_{i}_surface.png"), "linear") for i in layers], "linear")
    m = ue.new_material("Ground", "M_GroundWorld", tangent_space_normal=False)
    inputs = {
        "Position": scene.node(m, unreal.MaterialExpressionWorldPosition, -900, -500),
        "Up": scene.node(m, unreal.MaterialExpressionVertexNormalWS, -900, -400),
        "Distance": scene.node(m, unreal.MaterialExpressionPixelDepth, -900, -300),
        "PlanA": ue.texture_object(m, plan["plan_a"], "linear", -900, -200),
        "PlanB": ue.texture_object(m, plan["plan_b"], "linear", -900, -50),
        "PlanC": ue.texture_object(m, plan["plan_c"], "linear", -900, 25),
        "PlanFar": ue.texture_object(m, plan["plan_far"], "colour", -900, 100),
        "PlanOuter": ue.texture_object(m, plan["plan_outer"], "colour", -900, 250),
        "Noise": ue.texture_object(m, noise, "linear", -900, 400),
        "Colours": ue.texture_object(m, colours, "colour", -900, 550),
        "Surfaces": ue.texture_object(m, surfaces, "linear", -900, 700),
        "Wetness": ue.weather(m, "Wetness", -900, 850),
    }
    # The shoulder's stones, which thin out over the soil beside it: the ground draws them with the strip's own code (road_shaders.py Outside).
    for i, (name, (asset, kind)) in enumerate(road_materials.cinder().items()):
        inputs["RoadNoise" if name == "Noise" else name] = ue.texture_object(m, asset, kind, -900, 1000 + 150 * i)
    node = ue.custom(m, road_materials.road_shaders.VERGE_HLSL + ue.shader("ground.hlsl"), inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1}, description="Ground")
    # At 0.25 the sky lay on bare soil as a white sheen, seen flat as strong as on a polished floor: pink beside the orange gravel by day, lilac in the rain (0.93).
    return ue.finish(m, usages=("nanite",), base=(node, "return"), normal=(node, "WorldNormal"), roughness=(node, "Roughness"), occlusion=(node, "Occlusion"), specular=0.05)


WATER_HLSL = """// A clear stream a few hands deep: two sheets of ripples drift down it, finer and coarser; from afar they are too small to see and only roughen it.
float2 m = Position.xy * 0.01;
float metres = Distance * 0.01;
float2 a = (m - float2(0.42, 0.13) * T) / 5.2;
float2 b = (m - float2(0.30, -0.11) * T) / 1.9;
float e = 0.012;
float lod = clamp(log2(max(metres, 1.0) / 9.0), 0.0, 6.0);       // by hand: a ray that hits the water has no picture round it to take it from
#define GLP_RIPPLE(at) Noise.SampleLevel(NoiseSampler, at, lod)
float2 slope = float2(GLP_RIPPLE(a + float2(e, 0)).r - GLP_RIPPLE(a - float2(e, 0)).r, GLP_RIPPLE(a + float2(0, e)).r - GLP_RIPPLE(a - float2(0, e)).r) * 0.35
             + float2(GLP_RIPPLE(b + float2(e, 0)).g - GLP_RIPPLE(b - float2(e, 0)).g, GLP_RIPPLE(b + float2(0, e)).g - GLP_RIPPLE(b - float2(0, e)).g) * 0.22;
#undef GLP_RIPPLE
float near = 1.0 - smoothstep(30.0, 260.0, metres);
Roughness = lerp(0.16, 0.05, near);
return normalize(float3(-slope * lerp(0.35, 1.0, near), 1.0));"""


def water_material():
    """The creek: the engine's single layer water, clear, a little green and brown with depth."""
    m = ue.new_material("Ground", "M_Creek", shading_model=unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER, tangent_space_normal=False)
    noise = eal.load_asset(f"{ue.GAME}/Ground/Textures/T_noise")
    made = ue.custom(m, WATER_HLSL, {"Position": scene.node(m, unreal.MaterialExpressionWorldPosition, -900, 0), "Distance": scene.node(m, unreal.MaterialExpressionPixelDepth, -900, 100),
                                     "T": scene.node(m, unreal.MaterialExpressionTime, -900, 200), "Noise": ue.texture_object(m, noise, "linear", -900, 300)}, {"Roughness": 1}, description="Water")
    volume = scene.node(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, -100, 500)
    # Per centimetre. Seen through 60 cm of it a pale stone turns olive, as in the valley's creeks in July.
    for name, value in (("ScatteringCoefficients", (0.0005, 0.0008, 0.0006, 0.0)), ("AbsorptionCoefficients", (0.0060, 0.0021, 0.0034, 0.0))):
        colour = scene.node(m, unreal.MaterialExpressionConstant3Vector, -400, 500 if name.startswith("S") else 650, constant=unreal.LinearColor(*value))
        if not mel.connect_material_expressions(colour, "", volume, name):
            raise RuntimeError(f"water: {name} was not connected")
    return ue.finish(m, usages=(), base=scene.node(m, unreal.MaterialExpressionConstant3Vector, -400, 800, constant=unreal.LinearColor(0.0, 0.0, 0.0, 1.0)), normal=(made, "return"), roughness=(made, "Roughness"), specular=0.255)


def ground():
    folder = os.path.join(SOURCES, "Terrain")
    tiles = json.load(open(os.path.join(folder, "ground.json")))["tiles"]
    meshes = ue.meshes("Ground", os.path.join(folder, "ground.glb"), fallback=0.25)
    material = ground_material()
    removed = ue.remove(["Terrain", "TerrainEarth", "Ground_*"])
    for tile in tiles:
        x, y, z = tile["centre"]
        actor = ue.spawn(tile["name"], meshes[tile["name"]], (x * 100.0, z * 100.0, y * 100.0), folder="World/Ground", default=material)
        # The sun's shadows come from the virtual shadow maps; a tile's distance field is too coarse for the ditches.
        actor.static_mesh_component.set_editor_property("affect_distance_field_lighting", False)
    log(f"ground: {len(tiles)} tiles in place of {removed} actor(s)")
    ue.remove(["Creek"])
    creek = next(iter(ue.meshes("Ground", os.path.join(folder, "creek.glb"), nanite=False).values()))
    ue.spawn("Creek", creek, folder="World/Ground", default=water_material()).static_mesh_component.set_editor_property("cast_shadow", False)


# ---- the plants ------------------------------------------------------------------------------------------

# What a scatter class (scatter.py) is drawn with: package, mesh files (the variant number picks one), metres drawn, metres the wind moves it, how it keeps its shape afar,
# its sun shadow ("map" the shadow maps, "contact" only the short screen-space ones), stiffness, and how far the country's dryness turns its colour (plant.hlsl).
# broad: six models of cottonwoods serve every place; each tree is wider than its height asks for by up to this share, by its own number, so that no two crowns are one shape.
# sheer: sagebrush scatters the light through its many small hairy leaves (plant.hlsl); against the sun it shines silver only with a multiple of what one leaf lets through. brightness takes back
# what that adds to the bushes with the sun behind the eye. A tuft of needles and a spray of leaves pass more on than one of their blades, too: with one blade's share a crown against the sun was a black cut-out (0.97).
# gloss, under: the leaves' specular, where it is not the package's own, and how much lighter their lower face is (plant.hlsl). Aspens and cottonwoods are waxed above: photographs show them full of
# white glints on a dark green, the middle of a sunlit crown at 0.015 to 0.04 of white. That needs brightness taken back with it: the palette's colours hold the shine already, and with both a crown is a milky veil.
# lift: the share of a crown's stored shade that is left to the traced light (plant.hlsl): with all of it spruces and cottonwoods against the sun had three quarters of their crowns under a
# hundredth of white, in photographs from the valley's road it is under a twentieth (0.96).
# split: the leaves and the wood are two meshes (leaf_wood.py); only the leaves keep their area afar, for the twigs would swell into black slabs.
# deep: how much of the shade between its blades the shader draws (plant.hlsl); all of it for the grasses, those with "even". The sagebrush has it too: a bush is a dark hollow under a thin silver rim.
# afar brings the single bushes down to the light of the patches that follow them from 400 m on: change one of deep, brightness and afar and the country shows a line there.
# drift: how far the kind of grass that grows at a place colours it (plant.hlsl), blue-green, tawny, russet; all the way for those with "even".
# even, stand: far off a blade of grass takes the hue of its stand (plant.hlsl), by this share; stand is where that hue lies along the palette's row of bunchgrass, green to straw, before the
# country's dryness moves it. Kinds that follow each other with the distance carry the same numbers, or a line would show where one ends.
PLANTS = {
    # small: where the grass is short, along the gravel above all, stand the patches made low; the tall ones pressed to half their height are a mat of flat broad blades.
    "grass_tall": dict(package="Cover", files="meadow_tall_*", small=("meadow_low_0[12]", 0.60), small_scale=1.30, wide=True, cull=110, wind=28, preserve="area", shadow="map", stiffness=1.0, dryness=0.42, even=0.8, stand=0.28),
    "grass_dry": dict(package="Cover", files="meadow_dry_*", small=("meadow_low_0[13]", 0.52), small_scale=1.15, wide=True, cull=110, wind=22, preserve="area", shadow="map", stiffness=1.4, dryness=0.35, even=0.8, stand=0.42),
    "grass_between": dict(package="Cover", files="meadow_tall_*", wide=True, cull=90, wind=22, preserve="area", shadow="map", stiffness=1.2, dryness=0.55, even=0.8, stand=0.22),
    "grass_mown": dict(package="Cover", files="meadow_mown_*", wide=True, cull=110, wind=20, preserve="area", shadow="map", stiffness=1.6, dryness=0.35, even=0.8, stand=0.46),
    # Seventy metres from a road and more: the wind is for the player who has driven out there (it also lays them down under his car).
    "grass_far_tall": dict(package="Cover", files="far_tall_*", wide=True, cull=420, wind=22, preserve="area", shadow="contact", stiffness=1.0, dryness=0.42, even=0.8, stand=0.28),
    "grass_far_dry": dict(package="Cover", files="far_dry_*", wide=True, cull=420, wind=22, preserve="area", shadow="contact", stiffness=1.4, dryness=0.35, even=0.8, stand=0.42),
    # The road's margins from where the kinds above end (begin: metres from the eye; nearer they are not drawn).
    "grass_along_tall": dict(package="Cover", files="far_tall_*", wide=True, begin=96, cull=460, preserve="area", shadow="contact", dryness=0.42, even=0.8, stand=0.28),
    "grass_along_dry": dict(package="Cover", files="far_dry_*", wide=True, begin=96, cull=460, preserve="area", shadow="contact", dryness=0.35, even=0.8, stand=0.42),
    "strip_along_tall": dict(package="Cover", files="meadow_tall_*", wide=True, begin=98, cull=300, preserve="area", shadow="contact", dryness=0.42, even=0.8, stand=0.28),
    "strip_along_dry": dict(package="Cover", files="meadow_dry_*", wide=True, begin=98, cull=300, preserve="area", shadow="contact", dryness=0.35, even=0.8, stand=0.42),
    # What stands singly on the gravel is in photographs the dull, darker spot with a dark foot (0.6 of the ground's light, saturation 0.26); lit as the closed meadow's plants are it glowed (1.6 and 0.51, 0.97).
    # hem: metres from the ground that lie in the plant's own shade; dull: how much of its colour the dust has taken (plant.hlsl).
    "verge_clump": dict(package="Cover", files="verge_*", cull=90, wind=25, preserve="area", shadow="map", stiffness=1.0, dryness=0.2, brightness=0.65, deep=1.0, sheer=0.6, hem=0.06, dull=0.30),
    # The rim's closed fringe and the wheatgrass in the gravel behind it (scatter.py): seen from the driving car all the way, so they are drawn far.
    "fringe": dict(package="Cover", files="fringe_0[1-8]_*", cull=150, wind=24, preserve="area", shadow="map", stiffness=1.0, dryness=0.2, brightness=0.70, deep=1.0, sheer=0.6, hem=0.05, dull=0.15),
    "fringe_stem": dict(package="Cover", files="stem_0*", cull=120, wind=24, preserve="area", shadow="map", stiffness=1.2, dryness=0.1, brightness=0.75, deep=0.8, sheer=0.6, hem=0.05, dull=0.0),
    # Low ones on the gravel beside the asphalt, a colony mostly of one kind (scatter.py deals the files out in this order), and bunchgrass round the sagebrush's feet.
    "seedling": dict(package="Cover", files="verge_05_*,verge_06_*,verge_10_*,verge_11_*,verge_13_*,verge_14_*", cull=75, wind=20, preserve="area", shadow="map", stiffness=1.0, dryness=0.2, brightness=0.55, deep=1.0, sheer=0.6, hem=0.04, dull=0.35),
    "tuft": dict(package="Cover", files="verge_02_*,verge_09_*,verge_11_*,verge_13_*,verge_14_*", cull=60, wind=20, preserve="area", shadow="map", stiffness=1.2, dryness=0.2, brightness=0.55, deep=1.0, sheer=0.6, hem=0.05, dull=0.30),
    "weeds": dict(package="Cover", files="verge_02_*,verge_04_*,verge_07_*,verge_08_*,verge_09_*", cull=90, wind=22, preserve="area", shadow="map", stiffness=1.2, dryness=0.2, brightness=0.65, deep=1.0, sheer=0.6, hem=0.06, dull=0.20),
    "flower_balsamroot": dict(package="Cover", files="flower_balsamroot_*", cull=140, wind=20, preserve="area", shadow="map", stiffness=1.8, dryness=0.0, deep=0.4),
    "flower_lupine": dict(package="Cover", files="flower_lupine_*", cull=140, wind=20, preserve="area", shadow="map", stiffness=1.6, dryness=0.0, deep=0.4),
    "flower_geranium_yarrow": dict(package="Cover", files="flower_geranium_*,flower_yarrow_*", cull=120, wind=20, preserve="area", shadow="map", stiffness=1.4, dryness=0.0),
    "flower_paintbrush_buckwheat": dict(package="Cover", files="flower_paintbrush_*,flower_buckwheat_*", cull=120, wind=20, preserve="area", shadow="map", stiffness=1.4, dryness=0.0),
    "thatch": dict(package="Cover", files="litter_01_grass", cull=45, preserve="area", shadow="contact", dryness=0.0, brightness=0.50),
    "litter": dict(package="Cover", files="litter_*", cull=60, preserve="area", shadow="contact", dryness=0.0),
    # The pine woods' floor and what lies on bare soil (scatter.py). soil is short-lived: at forty-five metres a pebble is a third of a pixel.
    "floor": dict(package="Cover", files="floor_*", cull=75, preserve="area", shadow="contact", dryness=0.0, drift=0.0),
    "soil": dict(package="Cover", files="soil_*", cull=45, preserve="area", shadow="contact", dryness=0.0, drift=0.0),
    # The ground between the tufts: pressed straw, low green, torn places, cobbles. It takes the hue of the stand it lies in, or a russet stand stood on a green mat.
    "mat": dict(package="Cover", files="mat_*", cull=45, preserve="area", shadow="contact", dryness=0.15, drift=0.6, brightness=0.70),
    # Last year's mullein and dock by the road and the yards.
    "stalk": dict(package="Cover", files="stalk_*", cull=190, wind=22, preserve="area", shadow="map", stiffness=4.0, dryness=0.0, hem=0.08),
    # The barley field in ear, in place of the ankle-high green rows of 0.97 (built.py, Rural-Barley).
    "barley": dict(package="Cover", files="barley_*", wide=True, cull=420, wind=26, preserve="area", shadow="map", stiffness=1.2, dryness=0.0, drift=0.0),
    "sage": dict(package="Woody", files="woody_sagebrush_*", cull=460, wind=25, preserve="area", shadow="map", stiffness=4.0, dryness=0.15, brightness=0.88, sheer=4.5, afar=0.44, deep=0.35),
    # The sagebrush beyond: patches of 24 and 8 m (sage_patch.py).
    "sage_afar_dense": dict(package="Woody", files="far_sage_dense_*", begin=400, preserve="area", shadow="map", dryness=0.15, brightness=0.82, sheer=4.5, afar=0.55),
    "sage_afar_open": dict(package="Woody", files="far_sage_open_*", begin=400, preserve="area", shadow="map", dryness=0.15, brightness=0.82, sheer=4.5, afar=0.55),
    "sage_afar_small_dense": dict(package="Woody", files="far_sage_small_dense_*", begin=400, preserve="area", shadow="map", dryness=0.15, brightness=0.82, sheer=4.5, afar=0.55),
    "sage_afar_small_open": dict(package="Woody", files="far_sage_small_open_*", begin=400, preserve="area", shadow="map", dryness=0.15, brightness=0.82, sheer=4.5, afar=0.55),
    # The back of the banked bend (scatter.py), which is seen from half a kilometre: the near grass ends where its patches begin.
    "sage_bank": dict(package="Woody", files="woody_sagebrush_[abcdefim]", wind=25, preserve="area", shadow="map", stiffness=4.0, dryness=0.15, brightness=0.88, sheer=4.5, afar=0.44, deep=0.35),
    "grass_bank": dict(package="Cover", files="far_dry_01,far_tall_*", wide=True, begin=96, cull=1200, preserve="area", shadow="contact", dryness=0.35, even=0.8, stand=0.42),
    "rabbitbrush": dict(package="Woody", files="woody_rabbitbrush_*", cull=300, wind=25, preserve="area", shadow="map", stiffness=3.0, dryness=0.15, brightness=0.94, sheer=3.0, afar=0.40, deep=0.35),
    "willow": dict(package="Woody", files="woody_willow_*", cull=900, wind=60, preserve="area", shadow="map", stiffness=3.0, dryness=0.0, brightness=0.66, gloss=0.40, under=0.40, sheer=0.80, afar=0.30, ray_traced=True, split=True),
    # Six of them, as many as scatter.py deals out (COTTONWOODS). Files a to d, which may still lie in the folder, are older crowns that ended in spires.
    # brightness: a cottonwood's crown in photographs of the valley (Mormon Row, July, noon) has a median of 0.03 to 0.05 of white; at 0.85 the game's had 0.06 to 0.11.
    "tree_cottonwood": dict(package="Woody", files="woody_cottonwood_[efghij]", wind=120, preserve="area", shadow="map", stiffness=9.0, dryness=0.0, brightness=0.55, gloss=0.45, under=0.60, sheer=1.15, afar=0.30, lift=0.5, ray_traced=True, split=True, broad=0.10),
    # foot: how much darker the lowest three metres of the bark are (0.98): elk gnaw it there, and it scars black. White down to the grass the stems stood as a row of posts.
    "tree_aspen": dict(package="Woody", files="woody_aspen_[a-z]", foot=0.30, small=("woody_aspen_sapling_*", 0.72), wind=80, small_wind=45, preserve="area", shadow="map", stiffness=7.0, dryness=0.0, brightness=0.62, gloss=0.45, under=0.50, sheer=1.0, afar=0.45, ray_traced=True, split=True),
    "tree_solid": dict(package="Woody", files="woody_cottonwood_[efghij]", instead="woody_aspen_[a-z]", wind=120, preserve="area", shadow="map", stiffness=9.0, dryness=0.0, brightness=0.55, gloss=0.45, under=0.60, sheer=1.15, afar=0.30, lift=0.5, ray_traced=True, split=True, broad=0.10),
    # Of the seven lodgepole pines only the four full ones: the tall thin three (54 to 99 square metres of needles, a spruce has 280 to 470) stood in the middle distance
    # as poles with separate tufts.
    "tree_conifer": dict(package="Conifer", files="conifer_lodgepole_[defg],conifer_spruce_*,conifer_fir_*", small=("conifer_young_*", 0.72), wind=120, preserve="area", shadow="map", stiffness=10.0, dryness=0.0, sheer=1.7, afar=0.12, lift=0.55, ray_traced=True, split=True, broad=0.35),
    # Dead wood under the trees (scatter.py): the fallen trunks' meshes at a fifth to a third of their size are limbs; a stump holds a car as a tree does.
    "limb": dict(package="Woody", files="woody_log_*", cull=130, preserve=None, shadow="map", dryness=0.0),
    "stump": dict(package="Woody", files="woody_stump_*", cull=320, preserve=None, shadow="map", dryness=0.0),
    "tree_dead": dict(package="Conifer", files="conifer_dead_*", preserve="area", shadow="map", dryness=0.0, ray_traced=True, split=True),
    # The woods on the hills, nearer than 230 m to no road: patches of 48 m, some dozens of trees each.
    "wood_dense": dict(package="Conifer", files="patch_dense_*", preserve="area", shadow="map", dryness=0.0, afar=0.18),
    "wood_medium": dict(package="Conifer", files="patch_medium_*", preserve="area", shadow="map", dryness=0.0, afar=0.18),
    "wood_open": dict(package="Conifer", files="patch_open_*", preserve="area", shadow="map", dryness=0.0, afar=0.18),
    "wood_aspen": dict(package="Conifer", files="patch_aspen_*", preserve="area", shadow="map", dryness=0.0, brightness=0.60, gloss=0.25, under=0.30, sheer=0.80, afar=0.45),
    # The trees of the open plain towards the mountains (plain.py), half a kilometre from a road and more.
    "afar_cottonwood": dict(package="Conifer", files="far_cottonwood_*", preserve="area", shadow="map", dryness=0.0, brightness=0.55, gloss=0.25, under=0.30, sheer=0.80, afar=0.30),
    "afar_aspen": dict(package="Conifer", files="far_aspen_*", preserve="area", shadow="map", dryness=0.0, brightness=0.60, gloss=0.25, under=0.30, sheer=0.80, afar=0.45),
    "afar_conifer": dict(package="Conifer", files="far_lodgepole_[defg],far_spruce_*,far_fir_*", preserve="area", shadow="map", dryness=0.0, afar=0.18),
}
# Trees a car runs into: the game hands their places to the simulation (GlpRoadside.cpp). tree_solid's are in it already; a sapling gives way.
SOLID = ("tree_cottonwood", "tree_aspen", "tree_conifer", "tree_dead", "stump")
# The bark's slots of the woody packages: slot name -> the texture set (<set>_basecolor.jpg, _normal.jpg, _orm.jpg in the package's textures folder).
BARK = {"W_Conifer_BarkLodgepole": "bark_lodgepole", "W_Conifer_BarkSpruce": "bark_spruce", "W_Conifer_BarkFir": "bark_spruce", "W_Conifer_BarkDead": "bark_dead", "W_Woody_BarkSage": "bark_sage", "W_Woody_BarkAspen": "bark_aspen", "W_Woody_BarkCottonwood": "bark_cottonwood", "W_Woody_BarkWillow": "bark_sage", "W_Woody_Deadwood": "deadwood"}


def sway(m, rgba):
    """The wind on a plant's vertices, and the player's car that drives over it (plant_wind.hlsl); the leaves and the wood of one plant must use the same."""
    node = scene.node
    m.set_editor_property("max_world_position_offset_displacement", 95.0)   # a metre of sagebrush laid flat under a car
    return ue.custom(m, ue.shader("plant_wind.hlsl"), {
        "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, 700, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS),
        "Vertex": rgba, "T": node(m, unreal.MaterialExpressionTime, -900, 850), "Stiffness": ue.scalar(m, "Stiffness", 1.0, -900, 930), "Tall": ue.scalar(m, "Tall", 45.0, -900, 1010), "Yields": ue.scalar(m, "Yields", 1.0, -900, 1090), "Own": ue.scalar(m, "Own", 0.0, -900, 1130),
        **{name: ue.players_car(m, name, -900, 1170 + 80 * i) for i, name in enumerate(("CarAt", "CarAhead", "CarUp", "CarWake"))}}, {}, y=800, description="Wind")


def vertex_rgba(m):
    vertex = scene.node(m, unreal.MaterialExpressionVertexColor, -900, -400)
    rgba = scene.node(m, unreal.MaterialExpressionAppendVector, -700, -400)
    mel.connect_material_expressions(vertex, "", rgba, "A")
    mel.connect_material_expressions(vertex, "A", rgba, "B")
    return rgba


def bark_material(package, name, wind):
    """The stems' and trunks' master: a tileable bark scan on the plant's UVs, darkened in the crown, a little different from tree to tree."""
    m = ue.new_material(package, name)
    node = scene.node
    rgba = vertex_rgba(m)
    folder = os.path.join(SOURCES, package, "textures")
    first = sorted(f for f in os.listdir(folder) if f.startswith("bark_") and f.endswith("_basecolor.jpg"))[0][:-len("_basecolor.jpg")]
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -1200, 0)
    samples = {}
    for i, (kind, sampler) in enumerate((("basecolor", "opaque"), ("normal", "normal"), ("orm", "mask"))):
        default = ue.texture(package, f"T_{first}_{kind}", os.path.join(folder, f"{first}_{kind}.jpg"), sampler, flip_green=kind == "normal")
        samples[kind] = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, 250 * i, parameter_name=kind, texture=default, sampler_type=ue.KIND[sampler][2])
        mel.connect_material_expressions(uv, "", samples[kind], "UVs")
    chance = node(m, unreal.MaterialExpressionPerInstanceRandom, -900, 750)
    shade = ue.custom(m, """float open = lerp(0.60, 1.0, Vertex.w);
Occlusion = Orm.r * open;
Roughness = lerp(max(Orm.g, 0.55), 0.35, Wetness * 0.6);
float foot = 1.0 - FootDark * (1.0 - smoothstep(0.65, 1.15, Vertex.y / FootHigh));
return Colour * (0.86 + 0.28 * Chance) * lerp(0.7, 1.0, open) * foot * lerp(1.0, 0.62, Wetness);""",
                      {"Colour": (samples["basecolor"], "RGB"), "Orm": (samples["orm"], "RGB"), "Vertex": rgba, "Chance": chance, "Wetness": ue.weather(m, "Wetness", -900, 850),
                       "FootDark": ue.scalar(m, "FootDark", 0.0, -900, 950), "FootHigh": ue.scalar(m, "FootHigh", 1.0, -900, 1050)}, {"Roughness": 1, "Occlusion": 1}, description="Bark")
    outputs = dict(base=(shade, "return"), normal=(samples["normal"], "RGB"), roughness=(shade, "Roughness"), occlusion=(shade, "Occlusion"), specular=0.3)
    if wind:
        outputs["offset"] = sway(m, rgba)
    return ue.finish(m, usages=("nanite", "instances"), **outputs)


def plant_material(package, name, palette, wind):
    """The leaves', blades' and petals' master for one package's palette, with the wind or without it (cheaper to draw: Nanite's fixed raster path)."""
    m = ue.new_material(package, name, shading_model=unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE, two_sided=True)
    node = scene.node
    plan, noise = (eal.load_asset(f"{ue.GAME}/Ground/Textures/{n}") for n in ("T_plan_a", "T_noise"))
    rgba = vertex_rgba(m)
    inputs = {
        "Tone": node(m, unreal.MaterialExpressionTextureCoordinate, -900, -550, coordinate_index=1),
        "Vertex": rgba,
        "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, -250),
        "Chance": node(m, unreal.MaterialExpressionPerInstanceRandom, -900, -150),
        "Palette": ue.texture_object(m, palette, "colour", -900, -50),
        "Plan": ue.texture_object(m, plan, "linear", -900, 100),
        "Noise": ue.texture_object(m, noise, "linear", -900, 250),
        "Dryness": ue.scalar(m, "Dryness", 0.35, -900, 400),
        "Brightness": ue.scalar(m, "Brightness", 1.0, -900, 480),
        "Sheer": ue.scalar(m, "Sheer", 1.0, -900, 520),
        "Afar": ue.scalar(m, "Afar", 0.0, -900, 540),
        "Lift": ue.scalar(m, "Lift", 0.0, -900, 780),
        "Deep": ue.scalar(m, "Deep", 0.0, -900, 800),
        "Even": ue.scalar(m, "Even", 0.0, -900, 720),
        "Stand": ue.scalar(m, "Stand", 0.0, -900, 740),
        "StandRow": ue.scalar(m, "StandRow", 0.0, -900, 760),
        "Side": node(m, unreal.MaterialExpressionTwoSidedSign, -900, 820),
        "Under": ue.scalar(m, "Under", 0.0, -900, 840),
        "Drift": ue.scalar(m, "Drift", 0.0, -900, 900),
        "Foot": ue.scalar(m, "Foot", 0.0, -900, 920),
        "Dull": ue.scalar(m, "Dull", 0.0, -900, 940),
        "Needles": ue.scalar(m, "Needles", 1.0 if package == "Conifer" else 0.0, -900, 960),
        "Leaf": node(m, unreal.MaterialExpressionTextureCoordinate, -900, 880, coordinate_index=0),
        # A twig of a conifer is a brush of needles turned every way, which spreads the sun's highlight out. The mesh's level sprays would mirror it whole: with the sun ahead they
        # stand in the crowns as white flecks and the trees look frosted.
        "Gloss": ue.scalar(m, "Gloss", 0.08 if package == "Conifer" else 0.25, -900, 860),
        "Distance": node(m, unreal.MaterialExpressionPixelDepth, -900, 600),
        "Wetness": ue.weather(m, "Wetness", -900, 560),
        "LeafLight": ue.weather(m, "LeafLight", -900, 640),
    }
    leaf = ue.custom(m, ue.shader("plant.hlsl"), inputs, {"Through": 3, "Roughness": 1, "Occlusion": 1, "Shine": 1}, description="Plant")
    outputs = dict(base=(leaf, "return"), subsurface=(leaf, "Through"), roughness=(leaf, "Roughness"), occlusion=(leaf, "Occlusion"), specular=(leaf, "Shine"))
    if wind:
        outputs["offset"] = sway(m, rgba)
    return ue.finish(m, usages=("nanite", "instances"), **outputs)


def files_of(package, patterns):
    folder = os.path.join(SOURCES, package)
    return sorted({f for pattern in patterns.split(",") for f in glob.glob(os.path.join(folder, pattern + ".glb"))})


def plants():
    counts = json.load(open(os.path.join(SOURCES, "Scatter", "scatter.json")))["counts"]
    masters, total = {}, 0
    stand_row = next(row["v"] for row in json.load(open(os.path.join(SOURCES, "Cover", "cover_palette.json")))["rows"] if row["name"] == "bunch")
    ue.remove(["Grass*", "Sage*", "Bushes*", "Plants-*"])
    built.clear("Flowers")   # the beds' places are drifts now (scatter.py)

    def master(package, wind, bark):
        key = (package, bool(wind), bark)
        if key not in masters:
            suffix = "Wind" if wind else ""
            if bark:
                masters[key] = bark_material(package, f"M_{package}_Bark{suffix}", bool(wind))
            else:
                # Some makers keep it beside the meshes, some with the other textures.
                picture = next(p for p in (os.path.join(SOURCES, package, *where, f"{package.lower()}_palette.png") for where in ((), ("textures",))) if os.path.exists(p))
                palette = ue.texture(package, "T_palette", picture, "colour", address=TA_CLAMP, mips=False)
                masters[key] = plant_material(package, f"M_{package}_Plant{suffix}", palette, bool(wind))
        return masters[key]

    for name, how in PLANTS.items():
        package, wind = how["package"], how.get("wind", 0)
        files = files_of(package, how["files"]) or files_of(package, how.get("instead", "-"))
        if not files or not counts.get(name):
            log(f"plants: nothing for {name} ({how['files']}: {len(files)} file(s), {counts.get(name)} place(s))")
            continue
        rows = ue.floats(os.path.join(SOURCES, "Scatter", f"{name}.f32"), 9)
        small, limit = (files_of(package, how["small"][0]), how["small"][1]) if "small" in how else ([], 0.0)
        groups = {f: [] for f in files + small}
        for row in rows:
            choice = small if small and row[4] < limit else files
            groups[choice[min(int(row[8] * len(choice)), len(choice) - 1)]].append(row)
        for path, group in groups.items():
            if not group:
                continue
            stem = os.path.splitext(os.path.basename(path))[0]
            pieces = {stem: how["preserve"]}
            source = os.path.dirname(path)
            if how.get("split"):
                pieces, source = {f"{stem}_leaf": how["preserve"], f"{stem}_wood": None}, os.path.join(source, "split")
            meshes = {piece: next(iter(ue.meshes(package, os.path.join(source, piece + ".glb"), preserve=preserve, fallback=0.02).values())) for piece, preserve in pieces.items()}
            bounds = [mesh.get_bounds() for mesh in meshes.values()]
            moved = {"Stiffness": how["stiffness"], "Tall": max(b.origin.z + b.box_extent.z for b in bounds),
                     "Yields": 0.0 if name in (*SOLID, "tree_solid") and path not in small else 1.0, "Own": 0.35 if how["stiffness"] < 2.5 else 0.0} if wind else {}
            scale = how.get("scale", 1.0) * (how.get("small_scale", 1.6) if path in small else 1.0)
            placed = ue.transforms(group, scale=scale, wide=how.get("wide", False), broad=how.get("broad", 0.0))
            for piece, mesh in meshes.items():
                looks = {}
                for slot in ue.slots(mesh):
                    if slot in BARK:
                        folder, stem_of = os.path.join(SOURCES, package, "textures"), BARK[slot]
                        maps = {kind: ue.texture(package, f"T_{stem_of}_{kind}", os.path.join(folder, f"{stem_of}_{kind}.jpg"), sampler, flip_green=kind == "normal")
                                for kind, sampler in (("basecolor", "opaque"), ("normal", "normal"), ("orm", "mask"))}
                        # Three metres as a share of the mesh's height, which is what its points know (vertex colour, y).
                        foot = {"FootDark": how["foot"], "FootHigh": 300.0 / max(b.origin.z + b.box_extent.z for b in bounds)} if "foot" in how else {}
                        looks[slot] = ue.instance(package, f"MI_{name}_{stem}_bark", master(package, wind, True), scalars={**moved, **foot}, textures=maps)
                    else:
                        looks[slot] = ue.instance(package, f"MI_{name}_{stem}", master(package, wind, False), scalars={"Dryness": how["dryness"], **({"Even": how["even"], "Stand": how["stand"], "StandRow": stand_row} if "even" in how else {}), "Brightness": how.get("brightness", 1.0), "Sheer": how.get("sheer", 1.0), "Afar": how.get("afar", 0.0), "Lift": how.get("lift", 0.0), "Under": how.get("under", 0.0), "Deep": how.get("deep", 1.0 if "even" in how else 0.0), "Drift": how.get("drift", 1.0 if "even" in how else 0.0), "Dull": how.get("dull", 0.0), "Foot": 100.0 * how.get("hem", 0.0) / max(b.origin.z + b.box_extent.z for b in bounds), **({"Gloss": how["gloss"]} if "gloss" in how else {}), **moved})
                component = ue.instances(f"Plants-{name}-{piece}", mesh, placed, materials=looks, begin=how.get("begin", 0), cull=how.get("cull", 0),
                                         wind=how.get("small_wind", wind) if path in small else wind, ray_traced=how.get("ray_traced", False))
                if name in SOLID and (piece.endswith("_wood") or "split" not in how) and path not in small:
                    scene.tag(component.get_owner(), "GLP.Roadside.Tree")
                if how["shadow"] == "contact":
                    component.set_editor_property("cast_dynamic_shadow", False)
                    component.set_editor_property("cast_contact_shadow", True)
            total += len(group)
        log(f"plants: {name}, {len(rows)} on {len(files) + len(small)} mesh(es)")
    # The old scanned trees leave with the first broad-leaved ones, the woods on the hills with the first patches.
    if files_of("Woody", "woody_aspen_[a-z]"):
        log(f"plants: {ue.remove(['Trees*']) + remove_windbreaks()} of the old trees' actors removed")
    if files_of("Conifer", "patch_dense_*"):
        log(f"plants: {ue.remove(['Wood0', 'Wood1', 'Wood2', 'Forest*'])} of the old woods' actors removed")
    log(f"plants: {total} in all")


def remove_windbreaks():
    """The old world's windbreaks round the farms, 62 trees of leaf cards, which its export left without a name: nodes of five meshes right under the world, a trunk, three
    boughs and a crown."""
    gone = [a for a in ue.actor_sub.get_all_level_actors() if a is not None and a.get_actor_label().startswith("_Node3D_") and len(a.get_attached_actors()) == 5
            and a.get_attach_parent_actor() is not None and a.get_attach_parent_actor().get_actor_label() == "GrudgeLapWorld"]
    for actor in gone:
        scene.destroy_with_children(actor)
    return len(gone)


# ---- light, air and camera -------------------------------------------------------------------------------

SUN_LUX = 128000.0         # above the atmosphere; about 81 000 lux on level ground with the sun 43 degrees up
EXPOSURE = 0.55            # stops over the sunlight's own exposure: photographs of the valley put sunlit grass at 0.24 of white, the start's asphalt at 0.20
CLOUD_COVERAGE = -0.32     # the template's noise offset (its own -0.2 left a fifth of the sky blue; photographs of the valley in July show two thirds and more)
# The model's haze is the blue of the air's own molecules alone, and under it the woods at the range's foot were navy cloth: chroma 0.07 to 0.08 (Oklab), where photographs taken on the valley's road
# have 0.02 to 0.05. Real air holds dust and water that scatter every colour alike: the haze's red, green and blue, times these (0.98).
HAZE_COLOUR = (1.28, 0.98, 0.72)


def look():
    """The clear day as a camera set for sunlight records it, from measurements (photographs of the valley, unclipped panoramas, the engine's own model):
    the sun and the exposure one physical set, white balance for a midday sun, clean mountain air without the template's ground fog, a lens without tricks."""
    for actor in ue.actor_sub.get_all_level_actors():
        if isinstance(actor, unreal.DirectionalLight):
            light = actor.light_component
            light.set_intensity(SUN_LUX)
            # Blades, stones and trim stand on something: the last centimetres of shadow, finer than a shadow map's page.
            settle(light, contact_shadow_length_in_ws=True, contact_shadow_length=14.0, contact_shadow_casting_intensity=0.75)
        elif isinstance(actor, unreal.SkyAtmosphere):
            sky = actor.get_component_by_class(unreal.SkyAtmosphereComponent)
            # The range stands at its true distance (Grand Teton 13.8 km), the valley 2000 m above the sea, where the air has 0.8 of the density the sky's model gives its ground. Even so its light
            # alone was brighter than all that photographs from the valley, whose film deepens the darks, show of the woods under the rock. At six tenths of it they can be the dark green mass they
            # are. What the other hours' range would gain by it, far.py takes back (HAZE).
            settle(sky, ground_albedo=unreal.Color(108, 108, 108, 255), aerial_pespective_view_distance_scale=0.5)
            # The haze and the sky take the colour below; the sky, which the dome's material draws from the same model, is given it back.
            settle(sky, sky_and_aerial_perspective_luminance_factor=unreal.LinearColor(*HAZE_COLOUR, 1.0), sky_luminance_factor=unreal.LinearColor(*(1.0 / v for v in HAZE_COLOUR), 1.0))
        elif isinstance(actor, unreal.ExponentialHeightFog):
            settle(actor.get_component_by_class(unreal.ExponentialHeightFogComponent), fog_density=0.0004)
        elif isinstance(actor, unreal.VolumetricCloud):
            cloud = actor.get_component_by_class(unreal.VolumetricCloudComponent)
            parent = cloud.get_editor_property("material")
            while isinstance(parent, unreal.MaterialInstanceConstant) and parent.get_name() == "MI_Clouds":
                parent = parent.get_editor_property("parent")
            names = [str(n) for n in mel.get_scalar_parameter_names(parent)]
            log(f"cloud material {parent.get_path_name()}: {names}")
            thinner = ue.instance("Look", "MI_Clouds", parent, scalars={n: CLOUD_COVERAGE for n in names if n.endswith("GlobalCoverage")})
            settle(cloud, material=thinner)
        elif isinstance(actor, unreal.PostProcessVolume) and actor.get_actor_label() == "Look":
            settings = actor.get_editor_property("settings")
            for name, value in dict(auto_exposure_bias=EXPOSURE, white_temp=5600.0, vignette_intensity=0.12, film_grain_intensity=0.10, scene_fringe_intensity=0.0, sharpen=0.5, lens_flare_intensity=0.02, bloom_intensity=0.25,
                                    lumen_final_gather_quality=1.0, lumen_scene_lighting_quality=1.0, lumen_reflection_quality=1.0,
                                    motion_blur_amount=0.10, motion_blur_target_fps=30, motion_blur_max=5.0).items():   # 1/300 s, whatever the frame rate
                settings.set_editor_property("override_" + name, True)
                settings.set_editor_property(name, value)
            actor.set_editor_property("settings", settings)
    lens.make()
    shade.make()
    log("look: set")


# One photographed sky an hour and a weather (GlpLook.h SkyName). lux: what the sky alone lays on level ground. tint: against the photograph's own cast.
# drift: degrees a second the clouds move; a sky with its sun or moon in the picture stands still, or it would leave its light behind.
SKIES = {
    "sunrise": dict(lux=5000.0),
    "sunrise.2": dict(lux=5000.0),                          # cream clouds, the sun bare over a small one (0.96; an hour's photographs are taken in turn)
    "dusk": dict(lux=5500.0),
    "dusk.2": dict(lux=5500.0, tint=(1.09, 1.0, 0.91)),     # rows of flakes all over the west, the sun behind their lower edge (0.96)
    "night": dict(lux=0.10),
    "grey": dict(lux=12000.0, tint=(0.985, 1.0, 1.02), drift=0.02),
    "rain": dict(lux=7500.0, tint=(1.02, 1.0, 0.93), drift=0.02),
    "grey_night": dict(lux=0.35, tint=(0.80, 0.95, 1.20)),
}


# Times the sky's light on the land, red, green and blue, not its picture (GlpGame.cpp, GLP.SkyFill): the engine works a shade out from its own blue and the photograph's clouds, and where there are hardly any
# the shade under a bridge was navy ink, a fiftieth of the sunlit road; photographs of clear days have a twentieth, and a grey with a little blue in it (0.97).
FILL = (2.17, 1.79, 1.18)          # (0.98: 2.3, 1.7, 1.3 by the bluer blue's own three numbers, BLUE, for the sky's light on the land comes out of the same picture)
FILL_CLOUDS = (1.44, 1.29, 0.935)  # the first and the third sky; the second, white with cloud, has shades of nearly the right grey and needs half of it
# The clear day's other photographs (0.96): a game is driven under one of the four, the next one under the next (GlpGame.cpp, SkyTurn). gain: to have their clouds as white as the
# first one's, or as light as leaves them their bellies and thin edges: at 1.25 the fourth's were paper, all of their light in the film curve's last twentieth (0.98). form: a contrast of the
# clouds' own light; the third's lie within one stop of one another, a grey lid over land in full sun (0.98). shadows: which of sky_shadows.py's three fields lies on the land. drift as in SKIES: two of them have the glow round their sun in the picture.
DAYS = {
    "2": dict(gain=1.35, shadows=(1.0, 0.0, 0.0), fill=(1.21, 1.14, 0.95)),    # many cumuli under a veil of high ice
    "3": dict(gain=1.10, shadows=(0.0, 0.0, 1.0), fill=FILL_CLOUDS, form=1.6),    # flakes round the sun, long grey banks low down, the other side open
    "4": dict(gain=0.65, shadows=(0.0, 1.0, 0.0), drift=0.01, fill=FILL),    # all but clear
}


SKY_HLSL = """// The clear day (Whole 0): the photographed clouds (sky_clouds.py) over the engine's own sky: their light, and the blue and the sun's disc where they let them
// through. The other hours (Whole 1): the photograph as it is (sky_photo.py).
// Flash (GlpStorm.cpp): where a stroke of lightning stands and how strongly it lights the deck, times the deck's own light: brightest about the stroke, by the cloud's own
// thick and thin.
float3 q = min(Clouds, 0.985);
float3 light = q / (1.0 - q) * White * Gain;
if (Form != 1.0)
{
    // Divided by the cover first: a contrast of the light itself draws dark fringes round thin edges.
    float cover = max(1.0 - Through, 0.05);
    float3 own = light / cover;
    light = own * pow(max(dot(own, float3(0.2126, 0.7152, 0.0722)), 1.0) / 5500.0, Form - 1.0) * cover;
}
if (Flash.w > 0.0)
{
    float near = saturate(dot(normalize(Position - Eye), Flash.xyz));
    float grey = dot(light, float3(0.2126, 0.7152, 0.0722));
    light += Flash.w * (0.10 + 0.55 * pow(near, 6.0) + 2.2 * pow(near, 90.0)) * lerp(grey, light, 0.4) * float3(0.88, 0.94, 1.18);
}
return Whole > 0.5 ? light : (Sky * Blue + Disc * Through) * Through + light;"""


CLOUD_SHADOWS_HLSL = """// Where the sun's ray through this place crosses the clouds, 1400 m over the valley: the shadows climb the slopes as they should, and drift with the wind.
float3 p = Position * 0.01;
float2 at = p.xy + Towards.xy / max(Towards.z, 0.1) * (1400.0 - p.z) - Wind.xy * T + Start.xy;
float metres = length(p - Eye * 0.01);
float through = dot(Picture.SampleLevel(PictureSampler, at / SIDE, clamp(log2(max(metres, 1.0) / 9000.0), 0.0, 5.0)).rgb, Which);
// Under a cloud the camera would open up a little; the exposure here is fixed, so the shade round the car is kept lighter than the land's (Depth: how much of it counts there and
// beyond, and from where to where it deepens, metres). Until 0.97 it was full only from 900 m on, where a flat field is a line two pixels high.
return lerp(1.0, through, lerp(Depth.x, Depth.y, smoothstep(Depth.z, Depth.w, metres)));"""


def cloud_shadows(sun):
    """The clouds' shadows on the land (sky_shadows.py), as the sun's light function."""
    folder = os.path.join(SOURCES, "Sky")
    side = json.load(open(os.path.join(folder, "shadows.json")))["side"]
    m = ue.new_material("Sky", "M_CloudShadows", material_domain=unreal.MaterialDomain.MD_LIGHT_FUNCTION)
    node = scene.node
    forward = sun.get_actor_forward_vector()
    made = ue.custom(m, CLOUD_SHADOWS_HLSL.replace("SIDE", f"{side:.1f}"), {
        "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, 0), "Eye": node(m, unreal.MaterialExpressionCameraPositionWS, -900, 100), "T": node(m, unreal.MaterialExpressionTime, -900, 200),
        "Picture": ue.texture_object(m, ue.texture("Sky", "T_cloud_shadows", os.path.join(folder, "shadows.png"), "linear", stay=True), "linear", -900, 300),
        "Towards": ue.vector(m, "Towards", (-forward.x, -forward.y, -forward.z, 0.0), -900, 450), "Wind": ue.vector(m, "Wind", (5.2, 3.0, 0.0, 0.0), -900, 600), "Start": ue.vector(m, "Start", (0.0, 0.0, 0.0, 0.0), -900, 750),
        "Which": ue.vector(m, "Which", (1.0, 0.0, 0.0, 0.0), -900, 900), "Depth": (ue.vector(m, "Depth", (0.62, 0.92, 60.0, 300.0), -900, 1050), "RGBA")},
        {}, description="Cloud shadows")
    ue.finish(m, usages=(), emissive=made)
    settle(sun.light_component, light_function_material=m, light_function_fade_distance=12000000.0, disabled_brightness=1.0)


def shadows_of(shares):
    """What the game reads off a clear day's dome about its clouds' shadows: the field they are, and the places from which a game may begin (sky_shadows.py, starts)."""
    starts = json.load(open(os.path.join(SOURCES, "Sky", "shadows.json")))["starts"][max(range(3), key=lambda k: shares[k])]
    return ["GLP.SkyShadows=" + ",".join(f"{share:g}" for share in shares), "GLP.SkyStarts=" + ",".join(f"{v:g}" for start in starts for v in start)]


def sky_round(told, white):
    """The tags with the sky's light round its horizon (sky_photo.py of_the_round), one for each height, in the picture's own unit, and that unit in cd/m2; none if its picture was not measured
    for it. A tag holds 1023 characters."""
    if "round" not in told:
        return []
    return ["GLP.SkyWhite=" + ",".join(f"{w:.4g}" for w in white)] + [f"GLP.SkyRound{up:g}={','.join(f'{v:.3g}' for one in row for v in one)}" for up, row in zip(told["round"]["up"], told["round"]["light"])]

# The clear sky's blue, times this (0.98). On 101 photographs of the valley the blue low over the land has the hue 253 degrees (Oklab), the engine's had 240: turquoise. Its three wavelengths go through a film curve
# that works on each channel alone and holds the blue back while the green catches up, the more the brighter the sky.
BLUE = (1.06, 0.95, 1.10)


def sky():
    """The photographed skies, each on a dome of its own behind everything (tags GLP.Sky and GLP.Sky.<name>); the game shows the one of its hour and weather."""
    folder = os.path.join(SOURCES, "Sky")
    node = scene.node

    def picture(name, file):
        made = ue.texture("Sky", name, os.path.join(folder, file), "colour")
        if made.get_editor_property("address_y") != TA_CLAMP or made.get_editor_property("never_stream"):
            made.set_editor_property("address_y", TA_CLAMP)
            made.set_editor_property("never_stream", False)   # 22 MB each, the first day's 89: the game holds the shown one whole and lets the others go (GlpGame.cpp, HoldSky, 0.96)
            eal.save_loaded_asset(made, False)
        return made

    about = json.load(open(os.path.join(folder, "sky.json")))
    day = picture("T_clouds_day", about["picture"])
    m = ue.new_material("Sky", "M_Sky", shading_model=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True, is_sky=True)
    uv = ue.custom(m, "return UV + float2(T * Drift / 360.0, 0.0);", {"UV": node(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0), "T": node(m, unreal.MaterialExpressionTime, -1500, 100),
                                                                       "Drift": ue.scalar(m, "Drift", 0.01, -1500, 200)}, {}, x=-1200, size=2, description="Drift")   # degrees a second
    clouds = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Picture", texture=day, sampler_type=ue.KIND["colour"][2])
    mel.connect_material_expressions(uv, "", clouds, "UVs")
    made = ue.custom(m, SKY_HLSL, {"Clouds": (clouds, "RGB"), "Through": (clouds, "A"), "Sky": node(m, unreal.MaterialExpressionSkyAtmosphereViewLuminance, -900, 300),
                                   "Disc": node(m, unreal.MaterialExpressionSkyAtmosphereLightDiskLuminance, -900, 400), "White": ue.vector(m, "White", (15500.0, 15270.0, 14960.0, 0.0), -900, 500),
                                   "Whole": ue.scalar(m, "Whole", 0.0, -900, 650), "Gain": ue.scalar(m, "Gain", 1.0, -900, 750), "Form": ue.scalar(m, "Form", 1.0, -900, 1200), "Blue": ue.vector(m, "Blue", (*BLUE, 0.0), -900, 1300),
                                   "Flash": (ue.vector(m, "Flash", (0.0, 0.0, 1.0, 0.0), -900, 850), "RGBA"), "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, 1000),
                                   "Eye": node(m, unreal.MaterialExpressionCameraPositionWS, -900, 1100)}, {}, description="Sky")
    ue.finish(m, usages=(), emissive=made)
    ue.remove(["SkyDome", "SkyDome_*"])
    light = next(a for a in ue.actor_sub.get_all_level_actors() if isinstance(a, unreal.DirectionalLight))
    cloud_shadows(light)
    sun = light.get_actor_forward_vector()
    towards = math.degrees(math.atan2(-sun.y, -sun.x))
    ball = next(iter(ue.meshes("Sky", os.path.join(folder, "dome.glb"), nanite=False).values()))

    def dome(name, material, yaw, tags):
        actor = ue.spawn(f"SkyDome_{name}", ball, yaw=yaw, folder="World/Sky", default=material)
        actor.set_editor_property("tags", [unreal.Name("GLP.Sky"), unreal.Name(f"GLP.Sky.{name}")] + [unreal.Name(tag) for tag in tags])
        settle(actor.static_mesh_component, cast_shadow=False, affect_distance_field_lighting=False, affect_dynamic_indirect_lighting=False, visible_in_ray_tracing=False, use_as_occluder=False)
        return actor

    dome("day", m, towards - 360.0 * about["sun_u"], shadows_of((1.0, 0.0, 0.0)) + ["GLP.SkyFill=" + ",".join(f"{v:g}" for v in FILL_CLOUDS)])
    for number, asked in DAYS.items():
        told = json.load(open(os.path.join(folder, f"sky_day{number}.json")))
        other = ue.instance("Sky", f"MI_Sky_day{number}", m, scalars={"Gain": asked["gain"], "Drift": asked.get("drift", 0.0), "Form": asked.get("form", 1.0)}, textures={"Picture": picture(f"T_clouds_day{number}", told["picture"])})
        actor = dome(f"day.{number}", other, towards - 360.0 * told["sun_u"], shadows_of(asked["shadows"]))
        if "fill" in asked:
            actor.set_editor_property("tags", list(actor.get_editor_property("tags")) + [unreal.Name("GLP.SkyFill=" + ",".join(f"{v:g}" for v in asked["fill"]))])
        actor.set_actor_hidden_in_game(True)
        actor.set_is_temporarily_hidden_in_editor(True)
        log(f"sky day.{number}: its sun {told['sun_up']:.0f} degrees up")
    for name, asked in SKIES.items():
        key = name.replace(".", "")
        told = json.load(open(os.path.join(folder, f"sky_{key}.json")))
        white = [asked["lux"] / math.pi * share for share in asked.get("tint", (1.0, 1.0, 1.0))]
        whole = ue.instance("Sky", f"MI_Sky_{key}", m, scalars={"Whole": 1.0, "Drift": asked.get("drift", 0.0)}, vectors={"White": (*white, 0.0)}, textures={"Picture": picture(f"T_sky_{key}", told["picture"])})
        # What the game reads off a dome: where its sun stands, the light at its horizon (the haze's), that in each direction round it (the same, from the picture's left side on) and
        # that of the whole of it (the rain's), in cd/m2.
        haze, mean = (",".join(f"{w * h:.4g}" for w, h in zip(white, told[key])) for key in ("horizon", "colour"))
        actor = dome(name, whole, towards - 360.0 * told["sun_u"], [f"GLP.SkySun={told['sun_u']},{told['sun_up']}", f"GLP.SkyHaze={haze}", f"GLP.SkyLight={mean}"] + sky_round(told, white))
        actor.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)   # the game turns it to its hour's light
        actor.set_actor_hidden_in_game(True)
        actor.set_is_temporarily_hidden_in_editor(True)
        log(f"sky {name}: its sun {told['sun_up']:.0f} degrees up, {asked['lux']:g} lux on the ground")
    # The template's own sky sphere, which stands nearer, is left for an hour without a photograph.
    for actor in ue.actor_sub.get_all_level_actors():
        component = actor.static_mesh_component if isinstance(actor, unreal.StaticMeshActor) else None
        if component and component.static_mesh and component.static_mesh.get_name() == "SM_SkySphere":
            component.set_mobility(unreal.ComponentMobility.MOVABLE)
            actor.set_editor_property("tags", [unreal.Name("GLP.SkyPlain")])
            log(f"sky: {actor.get_actor_label()} is the other hours'")
    log(f"sky: the sun {towards:.0f} degrees round, {math.degrees(math.asin(-sun.z)):.0f} up; the day's photograph's {about['sun_up']:.0f}")
    bolt()


def bolt():
    """The lightning's channel: a rod of a metre (tag GLP.Bolt) that the game lays end to end along a stroke's path (GlpStorm.cpp). Its light is the picture's own white times Light;
    a piece's share of it comes with the piece, for the channel fades out into the cloud and its branches are fainter than the trunk."""
    # Added to what is behind it (0.96): opaque, the faint ends of its branches stood as dark threads before the cloud that the stroke itself lights.
    m = ue.new_material("Sky", "M_Bolt", shading_model=unreal.MaterialShadingModel.MSM_UNLIT, blend_mode=unreal.BlendMode.BLEND_ADDITIVE)
    node = scene.node
    made = ue.custom(m, "return float3(0.80, 0.88, 1.0) * Light * Share;", {"Light": ue.scalar(m, "Light", 1000.0, -900, 0), "Share": node(m, unreal.MaterialExpressionPerInstanceCustomData, -900, 100, data_index=0, const_default_value=1.0)},
                     {}, description="Bolt")
    ue.finish(m, usages=("instances",), emissive=made)
    rod = os.path.join(SOURCES, "Sky", "bolt.glb")
    mesh = next(iter(ue.meshes("Sky", rod, nanite=False).values()))
    ue.remove(["Bolt"])
    component = ue.instances("Bolt", mesh, [unreal.Transform(location=unreal.Vector(0.0, 0.0, -5.0e5))], default=m, shadows=False, folder="World/Sky", hierarchical=False)
    component.set_mobility(unreal.ComponentMobility.MOVABLE)
    component.set_editor_property("num_custom_data_floats", 1)
    actor = component.get_owner()
    actor.set_editor_property("tags", [unreal.Name("GLP.Bolt")])
    actor.set_actor_hidden_in_game(True)


def settle(target, **values):
    for name, value in values.items():
        try:
            target.set_editor_property(name, value)
        except Exception as error:   # a renamed setting must not stop the build
            log(f"{type(target).__name__}.{name}: {error}")


def leaves(package, palette):
    """The leaf material for straw and weeds that belong to a built thing (a bale, a fence): the plants' master on that package's palette, standing still."""
    key = f"{package}-leaves"
    if key not in _leaves:
        picture = ue.texture(package, "T_palette", palette, "colour", address=TA_CLAMP, mips=False)
        master = plant_material(package, f"M_{package}_Plant", picture, False)
        _leaves[key] = ue.instance(package, f"MI_{package}_Plant", master, scalars={"Dryness": 0.0, "Brightness": 1.0})
    return _leaves[key]


_leaves = {}


def rural():
    built.rural(leaves)


STEPS = {"ground": ground, "plants": plants, "rural": rural, "steel": built.steel, "road": road_materials.dress, "buildings": built.buildings, "range": far.far_land, "look": look, "sky": sky, "cars": cars.cars, "heavy": heavy.heavy, "paint": paint.paint, "parked": parked.parked, "crash": crash.crash, "birds": birds.birds, "animals": animals.animals}
# Steps that "all" leaves out until what they bring is shown to players (GlpCrash.h, GlpCrashScene::Ready).
LATER = {}


def dress(steps=None):
    for name in steps or STEPS:
        (STEPS.get(name) or LATER[name])()
        log(f"dressed: {name}")


def main():
    steps, source, target = sys.argv[1:4]
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)
    log(f"asset registry scanned; {steps} on {source} -> {target}")
    if source != target:
        if eal.does_asset_exist(target):
            raise RuntimeError(f"{target} exists; delete its file first (Content/Maps/<name>.umap)")
        if not scene.level_sub.new_level_from_template(target, source):
            raise RuntimeError(f"could not copy {source}")
    elif not scene.level_sub.load_level(source):
        raise RuntimeError(f"could not load {source}")
    dress(None if steps == "all" else [s for s in steps.split(",") if s])
    scene.level_sub.save_current_level()
    if not unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True):
        raise RuntimeError("saving failed")
    log("done")


if __name__ == "__main__":
    main()
