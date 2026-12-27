"""Builds the GrudgeLap feasibility level in Unreal Engine 5 from the Godot export and CC0 Poly Haven assets.

Run it through Scripts/build.cmd (the editor commandlet; no window), which first clears the previous run's output
and writes Import/track_ue.glb (clean_glb.py).

Inputs: Import/track.glb (terrain, roads, props, the player's car; imported as track_ue.glb) and Import/track.json
(props by kind, the car, the cockpit camera; metres on Godot axes) written by the game's --export-world;
Import/scatter.json (dense grass, rocks, copses near the start; prepare_scatter.py) and Import/PolyHaven (CC0
photoscans; fetch_polyhaven.py).
Output: /Game/Maps/Feasibility with the sky, sun, clouds and fog of Unreal's default template, the track with
photoscanned ground and asphalt, Nanite grass and trees, cine cameras (the game's cockpit and chase views and a
view from the meadow) with a level sequence each, and a Movie Render Queue manifest
(Saved/MovieRenderPipeline/QueueManifest.utxt) that render.cmd renders off screen.
"""
import inspect
import itertools
import json
import re
import math
import os
import random
import time
import zlib

import unreal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMPORT = os.path.join(ROOT, "Import")
POLYHAVEN = os.path.join(IMPORT, "PolyHaven")
RENDER_OUT = os.path.join(ROOT, "Saved", "Renders")
MAP = "/Game/Maps/Feasibility"
TEMPLATE = "/Engine/Maps/Templates/Template_Default"
GAME = "/Game/GrudgeLap"
# Godot's sun (WorldBuilder.SunDirection, towards the sun), so both engines light the scene from the same place.
SUN_DIRECTION = (-0.431, 0.682, -0.591)   # WorldBuilder.SunDirection: the sun of the clear-sky HDRI the Godot version shows

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
subobjects = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
rng = random.Random(7)
started = time.time()


def log(message):
    # Warnings stand out in the commandlet's output.
    unreal.log_warning(f"[GrudgeLap {time.time() - started:6.0f}s] {message}")


# ---- coordinates -----------------------------------------------------------------------------------------
# Godot (and the glTF it writes): metres, +Y up, -Z forward, +X right, right-handed. Unreal: centimetres, +Z up,
# +X forward, +Y right, left-handed. The importer's mapping is found from props whose positions are known on both
# sides (see calibrate) rather than assumed.
AXES = None


def to_unreal(p, scale=100.0):
    (ix, sx), (iy, sy), (iz, sz) = AXES
    return unreal.Vector(p[ix] * sx * scale, p[iy] * sy * scale, p[iz] * sz * scale)


def direction(p):
    return to_unreal(p, 1.0)


def calibrate(placements, actors_by_label):
    """Chooses the axis permutation and signs that carry the exported prop positions onto the imported actors."""
    global AXES
    pairs = []
    for prop in placements["props"]:
        actor = actors_by_label.get(f"{prop['kind']}-{prop['label']}")
        if actor is not None:
            loc = actor.get_actor_location()
            pairs.append((prop["position"], (loc.x, loc.y, loc.z)))
    if not pairs:
        raise RuntimeError("no prop found on both sides; cannot match the axes")
    best, best_error = None, float("inf")
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            error = sum(abs(godot[perm[k]] * signs[k] * 100.0 - ue[k]) for godot, ue in pairs[:30] for k in range(3))
            if error < best_error:
                best, best_error = list(zip(perm, signs)), error
    AXES = best
    log(f"axes {AXES}, mean error {best_error / min(30, len(pairs)) / 3:.1f} cm over {len(pairs)} props")


# ---- level and track -------------------------------------------------------------------------------------

def open_level():
    # Deleting the map and creating it again at the same path in one session fails ("an asset already exists"),
    # so build.cmd clears the previous run's map, track, materials and sequences from disk before starting.
    if eal.does_asset_exist(MAP):
        raise RuntimeError(f"{MAP} exists; run Scripts/build.cmd, which clears the previous output first")
    if not level_sub.new_level_from_template(MAP, TEMPLATE):
        raise RuntimeError("could not create the level from the template")
    for actor in actor_sub.get_all_level_actors():
        if actor.get_actor_label().startswith("Floor"):
            actor_sub.destroy_actor(actor)


def pipeline(source, name, mesh_settings, common_settings=None):
    """A copy of a stock Interchange pipeline with the mesh options this scene needs."""
    path = f"{GAME}/Pipelines/{name}"
    if not eal.does_asset_exist(path):
        eal.duplicate_asset(source, path)
    asset = eal.load_asset(path)
    for group, settings in (("mesh_pipeline", mesh_settings), ("common_meshes_properties", common_settings or {})):
        target = asset.get_editor_property(group)
        for key, value in settings.items():
            target.set_editor_property(key, value)
    eal.save_loaded_asset(asset)
    return unreal.SoftObjectPath(asset.get_path_name())


GLTF_MATERIALS = unreal.SoftObjectPath("/Interchange/Pipelines/DefaultGLTFPipeline.DefaultGLTFPipeline")


def import_track():
    # track_ue.glb is track.glb without the nodes the game had hidden (clean_glb.py, run by build.cmd).
    source = unreal.InterchangeManager.create_source_data(os.path.join(IMPORT, "track_ue.glb"))
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.override_pipelines = [
        pipeline("/Interchange/Pipelines/DefaultGLTFSceneAssetsPipeline", "TrackAssets", {"collision": False}),
        GLTF_MATERIALS,
        unreal.SoftObjectPath("/Interchange/Pipelines/DefaultSceneLevelPipeline.DefaultSceneLevelPipeline"),
    ]
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    ok = manager.import_scene("/Game/Track/", source, params)
    manager.wait_until_all_tasks_done(False)
    log(f"track imported: {ok}")


def label_map():
    return {a.get_actor_label(): a for a in actor_sub.get_all_level_actors()}


def destroy_with_children(actor):
    for child in actor.get_attached_actors():
        destroy_with_children(child)
    actor_sub.destroy_actor(actor)


def mesh_components(actor):
    found = list(actor.get_components_by_class(unreal.StaticMeshComponent))
    for child in actor.get_attached_actors():
        found += mesh_components(child)
    return found


# ---- textures and materials ------------------------------------------------------------------------------

def assets_in(folder, class_name, contains=""):
    if not eal.does_directory_exist(folder):
        return []
    found = []
    for path in eal.list_assets(folder, recursive=True):
        if contains in path and eal.find_asset_data(path).asset_class_path.asset_name == class_name:
            found.append(eal.load_asset(path))
    return found


def import_texture(folder, stem, kind, path=None):
    """Imports one Poly Haven map (diff, nor_gl or arm) once and sets it up for its use; path imports another file
    (the game's own sheets) under the same folder."""
    dest = f"{GAME}/Textures/{folder}"
    if not assets_in(dest, "Texture2D", stem):
        task = unreal.AssetImportTask()
        task.filename = path or os.path.join(POLYHAVEN, "textures", folder, f"{stem}.jpg")
        task.destination_path = dest
        task.automated = True
        task.replace_existing = True
        asset_tools.import_asset_tasks([task])
    texture = assets_in(dest, "Texture2D", stem)[0]
    if kind == "normal":
        texture.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        texture.set_editor_property("srgb", False)
        # Poly Haven's nor_gl is OpenGL convention (+Y up); Unreal reads DirectX (-Y).
        texture.set_editor_property("flip_green_channel", True)
    elif kind == "mask":
        texture.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        texture.set_editor_property("srgb", False)
    eal.save_loaded_asset(texture)
    return texture


WEATHER = {"collection": None, "puddles": None}   # MPC_Weather and the puddle mask (weather_assets), read by the ground materials


GROUND_HUES_HLSL = '''struct FGlpNoise
{
    float Hash(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return frac((p3.x + p3.y) * p3.z);
    }
    float Value(float2 p)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        float2 u = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash(i), Hash(i + float2(1, 0)), u.x), lerp(Hash(i + float2(0, 1)), Hash(i + float2(1, 1)), u.x), u.y);
    }
};
FGlpNoise N;
float2 wp = WorldXY / 100.0;
float dry = smoothstep(0.45, 0.75, N.Value(wp / 140.0) * 0.7 + N.Value(wp / 47.0 + 3.1) * 0.3);
float green = smoothstep(0.55, 0.80, N.Value(wp / 6.0 + 11.7));
// The half-metre clumps fade out where a pixel spans several of them, against shimmer at a distance.
float footprint = max(length(ddx(wp)), length(ddy(wp)));
float clump = lerp(N.Value(wp * 2.0 + 5.3), 0.5, saturate(footprint * 1.5));
float3 m = lerp(float3(1.0, 1.0, 1.0), float3(1.55, 1.12, 0.62), dry);
m = lerp(m, float3(0.82, 1.06, 0.85), green * (1.0 - dry * 0.7));
return m * lerp(0.88, 1.10, clump);'''


def surface_material(name, folder, u_tiling, v_tiling, tint=(1.0, 1.0, 1.0), macro=0.0, vertex_colour=False, wear=None, anti_tiling=False, wet=None, hues=False):
    """Base colour, normal and roughness/AO from one Poly Haven set, tiled on the mesh UVs.

    macro > 0 multiplies in the same texture at macro times the tile size as a slow brightness wobble, so a large
    ground does not show its repeat. vertex_colour multiplies the mesh's vertex colour in (the road's slabs,
    wheel tracks, patches and potholes, the shoulders' tones, as the Godot version shades them); wear is a sheet
    multiplied in on the second UV set (the road's tar snakes and stains). anti_tiling (0.13) samples the same scan a
    second time, a quarter turn round and 0.71 times the size, and blends it in where a slow noise says so, which
    breaks the repeat of the tile along a long road. wet (0.13) is {"dark": d, "rough": r} or {"dark": d, "puddles":
    True}: under MPC_Weather's Wetness the surface darkens by d and its roughness drops to r, or, with puddles, to a
    wet sheen with mirror-flat standing water where the world-aligned puddle mask is high.
    """
    path = f"{GAME}/Materials/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    material = asset_tools.create_asset(name, f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    diff = import_texture(folder, f"{folder}_diff_2k", "colour")
    nor = import_texture(folder, f"{folder}_nor_gl_2k", "normal")
    arm = import_texture(folder, f"{folder}_arm_2k", "mask")

    def expression(cls, x, y):
        return mel.create_material_expression(material, cls, x, y)

    def sample(texture, sampler, uv, x, y, uv_out=""):
        node = expression(unreal.MaterialExpressionTextureSample, x, y)
        node.set_editor_property("texture", texture)
        node.set_editor_property("sampler_type", sampler)
        mel.connect_material_expressions(uv, uv_out, node, "UVs")
        return node

    def coords(u, v, x, y):
        node = expression(unreal.MaterialExpressionTextureCoordinate, x, y)
        node.set_editor_property("u_tiling", u)
        node.set_editor_property("v_tiling", v)
        return node

    def constant(value, x, y):
        node = expression(unreal.MaterialExpressionConstant, x, y)
        node.set_editor_property("r", value)
        return node

    def lerp(a, b, alpha, x, y):
        """a, b, alpha: (node, output) pairs."""
        node = expression(unreal.MaterialExpressionLinearInterpolate, x, y)
        mel.connect_material_expressions(a[0], a[1], node, "A")
        mel.connect_material_expressions(b[0], b[1], node, "B")
        mel.connect_material_expressions(alpha[0], alpha[1], node, "Alpha")
        return node

    def channel(source, name, x, y):
        node = expression(unreal.MaterialExpressionComponentMask, x, y)
        for c in "rgba":
            node.set_editor_property(c, c in name)
        mel.connect_material_expressions(source[0], source[1], node, "")
        return node

    def threshold(source, low, gain, x, y):
        """saturate((source - low) * gain): a soft step of a noise channel."""
        sub = expression(unreal.MaterialExpressionSubtract, x, y)
        sub.set_editor_property("const_b", low)
        mel.connect_material_expressions(source[0], source[1], sub, "A")
        mul = expression(unreal.MaterialExpressionMultiply, x + 150, y)
        mul.set_editor_property("const_b", gain)
        mel.connect_material_expressions(sub, "", mul, "A")
        sat = expression(unreal.MaterialExpressionSaturate, x + 300, y)
        mel.connect_material_expressions(mul, "", sat, "")
        return sat

    uv = coords(u_tiling, v_tiling, -1400, 0)
    base = sample(diff, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, uv, -900, -400)
    normal = sample(nor, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, uv, -900, 0)
    masks = sample(arm, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, uv, -900, 400)
    base_rgb, normal_rgb, masks_rgb = (base, "RGB"), (normal, "RGB"), (masks, "RGB")
    if anti_tiling:
        # The quarter turn: the second coordinates' u and v swapped (mask each, append the other way round).
        uv_b = coords(v_tiling * 0.71, u_tiling * 0.71, -1700, 1000)
        turned = expression(unreal.MaterialExpressionAppendVector, -1400, 1000)
        mel.connect_material_expressions(channel((uv_b, ""), "g", -1550, 950), "", turned, "A")
        mel.connect_material_expressions(channel((uv_b, ""), "r", -1550, 1050), "", turned, "B")
        base_b = sample(diff, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, turned, -900, 800)
        normal_b = sample(nor, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, turned, -900, 1100)
        masks_b = sample(arm, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, turned, -900, 1400)
        mixer = sample(diff, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, coords(u_tiling / 23.0, v_tiling / 23.0, -1400, 1700), -900, 1700)
        blend = (threshold((mixer, "R"), 0.44, 5.0, -600, 1700), "")
        base_rgb = (lerp(base_rgb, (base_b, "RGB"), blend, -200, 800), "")
        normal_rgb = (lerp(normal_rgb, (normal_b, "RGB"), blend, -200, 1100), "")
        masks_rgb = (lerp(masks_rgb, (masks_b, "RGB"), blend, -200, 1400), "")

    colour = expression(unreal.MaterialExpressionMultiply, -500, -400)
    mel.connect_material_expressions(base_rgb[0], base_rgb[1], colour, "A")
    tint_node = expression(unreal.MaterialExpressionConstant3Vector, -700, -250)
    tint_node.set_editor_property("constant", unreal.LinearColor(*tint, 1.0))
    if macro > 0:
        far_uv = expression(unreal.MaterialExpressionTextureCoordinate, -1400, -700)
        far_uv.set_editor_property("u_tiling", u_tiling / macro)
        far_uv.set_editor_property("v_tiling", v_tiling / macro)
        far = sample(diff, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, far_uv, -1100, -700)
        wobble = expression(unreal.MaterialExpressionLinearInterpolate, -800, -650)
        wobble.set_editor_property("const_a", 0.65)
        wobble.set_editor_property("const_b", 1.35)
        mel.connect_material_expressions(far, "G", wobble, "Alpha")
        tinted = expression(unreal.MaterialExpressionMultiply, -600, -600)
        mel.connect_material_expressions(tint_node, "", tinted, "A")
        mel.connect_material_expressions(wobble, "", tinted, "B")
        mel.connect_material_expressions(tinted, "", colour, "B")
    else:
        mel.connect_material_expressions(tint_node, "", colour, "B")
    final = colour
    if hues:
        # The ground's colour on three scales (0.76), as the Godot ground's (0.36, ISTERLER P14): dry, straw-coloured
        # stretches of a hundred metres and more, greener hollows a few metres across, half-metre clumps. One tint over
        # the whole plain read as a lawn.
        varied = expression(unreal.MaterialExpressionCustom, -400, -1200)
        varied.set_editor_property("code", GROUND_HUES_HLSL)
        varied.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        varied.set_editor_property("description", "GrudgeLap ground hues")
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", "WorldXY")
        varied.set_editor_property("inputs", [entry])
        world = expression(unreal.MaterialExpressionWorldPosition, -800, -1200)
        xy = expression(unreal.MaterialExpressionComponentMask, -600, -1200)
        for c in "rgba":
            xy.set_editor_property(c, c in "rg")
        mel.connect_material_expressions(world, "", xy, "")
        mel.connect_material_expressions(xy, "", varied, "WorldXY")
        hued = expression(unreal.MaterialExpressionMultiply, -300, -1000)
        mel.connect_material_expressions(final, "", hued, "A")
        mel.connect_material_expressions(varied, "", hued, "B")
        final = hued
    if vertex_colour:
        painted = expression(unreal.MaterialExpressionMultiply, -300, -400)
        mel.connect_material_expressions(final, "", painted, "A")
        mel.connect_material_expressions(expression(unreal.MaterialExpressionVertexColor, -500, -200), "", painted, "B")
        final = painted
    if wear is not None:
        uv2 = expression(unreal.MaterialExpressionTextureCoordinate, -1400, -1000)
        uv2.set_editor_property("coordinate_index", 1)
        worn = expression(unreal.MaterialExpressionMultiply, -100, -400)
        mel.connect_material_expressions(final, "", worn, "A")
        mel.connect_material_expressions(sample(wear, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, uv2, -900, -1000), "RGB", worn, "B")
        final = worn
    roughness = (channel(masks_rgb, "g", 200, 400), "")
    occlusion = (channel(masks_rgb, "r", 200, 550), "")
    normal_out = normal_rgb
    if wet is not None and WEATHER["collection"] is not None:
        wetness_node = expression(unreal.MaterialExpressionCollectionParameter, 200, 1000)
        wetness_node.set_editor_property("collection", WEATHER["collection"])
        wetness_node.set_editor_property("parameter_name", "Wetness")
        wetness = (wetness_node, "")
        # Darker when wet: the water fills the pores and the light goes in and does not come back.
        darken = expression(unreal.MaterialExpressionMultiply, 400, 1000)
        darken.set_editor_property("const_b", wet.get("dark", 0.4))
        mel.connect_material_expressions(wetness_node, "", darken, "A")
        kept = expression(unreal.MaterialExpressionOneMinus, 550, 1000)
        mel.connect_material_expressions(darken, "", kept, "")
        darkened = expression(unreal.MaterialExpressionMultiply, 700, -400)
        mel.connect_material_expressions(final, "", darkened, "A")
        mel.connect_material_expressions(kept, "", darkened, "B")
        final = darkened
        if wet.get("puddles") and WEATHER["puddles"] is not None:
            # Standing water where the world-aligned puddle mask is high (a 9 m tile), a wet sheen everywhere else;
            # the water lies flat, so the normal flattens with it.
            world = expression(unreal.MaterialExpressionWorldPosition, 200, 1300)
            plane = channel((world, ""), "rg", 400, 1300)
            puddle_uv = expression(unreal.MaterialExpressionDivide, 550, 1300)
            puddle_uv.set_editor_property("const_b", 900.0)
            mel.connect_material_expressions(plane, "", puddle_uv, "A")
            # The mask is imported as TC_MASKS: a sampler of any other type fails the whole material's compile (the road drew
            # as the default grid until this matched).
            puddle_noise = sample(WEATHER["puddles"], unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, puddle_uv, 700, 1300)
            puddle = (threshold((puddle_noise, "R"), 0.56, 6.0, 900, 1300), "")
            wet_rough = lerp((constant(0.22, 1000, 1500), ""), (constant(0.04, 1000, 1600), ""), puddle, 1200, 1500)
            roughness = (lerp(roughness, (wet_rough, ""), wetness, 1400, 400), "")
            standing = expression(unreal.MaterialExpressionMultiply, 1200, 1700)
            mel.connect_material_expressions(wetness_node, "", standing, "A")
            mel.connect_material_expressions(puddle[0], puddle[1], standing, "B")
            flat = expression(unreal.MaterialExpressionConstant3Vector, 1200, 1850)
            flat.set_editor_property("constant", unreal.LinearColor(0.0, 0.0, 1.0, 1.0))
            normal_out = (lerp(normal_rgb, (flat, ""), (standing, ""), 1400, 0), "")
        else:
            roughness = (lerp(roughness, (constant(wet.get("rough", 0.3), 1000, 500), ""), wetness, 1400, 400), "")
    mel.connect_material_property(final, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(normal_out[0], normal_out[1], unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(roughness[0], roughness[1], unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(occlusion[0], occlusion[1], unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


def air_light_parameter():
    """MPC_Weather's AirLight: the light what floats in the air stands in, in cd/m2: the photographed deck's mean, or a clear hour's sun and sky together
    (AGlpGame::ApplyWeather, FGlpLook::AirLight). The rain and the puffs (rain_material, puff_material) take it from here: the engine's translucency
    volume gave white smoke in the sun less light than the road under it."""
    parameter = unreal.CollectionVectorParameter()
    parameter.set_editor_property("parameter_name", "AirLight")
    parameter.set_editor_property("default_value", unreal.LinearColor(0.0, 0.0, 0.0, 0.0))
    return parameter


def weather_scalar(name, value):
    parameter = unreal.CollectionScalarParameter()
    parameter.set_editor_property("parameter_name", name)
    parameter.set_editor_property("default_value", value)
    return parameter


def weather_assets():
    """MPC_Weather (Wetness, Rain, LeafLight and AirLight, set by the game from the simulation's weather, AGlpGame::ApplyWeather) and the
    puddle mask the wet ground reads. Made before the ground materials, which read the collection; the rain's streaks
    (rain_material) come after the night's collection, which they read too (0.77)."""
    path = f"{GAME}/Materials/MPC_Weather"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    collection = asset_tools.create_asset("MPC_Weather", f"{GAME}/Materials", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    collection.set_editor_property("scalar_parameters", [weather_scalar("Wetness", 0.0), weather_scalar("Rain", 0.0), weather_scalar("LeafLight", 1.0)])
    collection.set_editor_property("vector_parameters", [air_light_parameter()])
    eal.save_loaded_asset(collection)
    WEATHER["collection"] = collection
    decals = os.path.join(IMPORT, "Decals")
    WEATHER["puddles"] = import_texture("Decals", "puddles", "mask", path=os.path.join(decals, "puddles.png"))
    log("weather assets made: MPC_Weather, the puddle mask")


def rain_material():
    """M_Rain, the rain's streaks (AGlpGame::FallRain): many and faint, gone within 2.5 m of the eye and whole from 9 m (0.91; until then few and bright, single white pins). A drop is a small
    lens that shows the sky: its light is the deck's (0.90, MPC_Weather's AirLight; until then it was lit like a painted card). At night the player's two low beams light it here (0.77, RAIN_BEAMS_HLSL, MPC_Night):
    they are kept out of the translucency lighting volume, which lit every streak round the car, and the streaks took
    none of their light."""
    rain_path = f"{GAME}/Materials/M_Rain"
    if eal.does_asset_exist(rain_path):
        eal.delete_asset(rain_path)
    rain = asset_tools.create_asset("M_Rain", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    rain.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    rain.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    rain.set_editor_property("two_sided", True)
    colour = mel.create_material_expression(rain, unreal.MaterialExpressionConstant3Vector, -500, -100)
    colour.set_editor_property("constant", unreal.LinearColor(0.571, 0.638, 0.787, 1.0))
    where = mel.create_material_expression(rain, unreal.MaterialExpressionWorldPosition, -1000, 200)
    eye = mel.create_material_expression(rain, unreal.MaterialExpressionCameraPositionWS, -1000, 300)
    reach = mel.create_material_expression(rain, unreal.MaterialExpressionDistance, -750, 250)
    mel.connect_material_expressions(where, "", reach, "A")
    mel.connect_material_expressions(eye, "", reach, "B")
    fade = mel.create_material_expression(rain, unreal.MaterialExpressionCustom, -500, 200)
    fade.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    fade.set_editor_property("description", "GrudgeLap rain streak")
    # A drop is thinner than a pixel from 6 m on: there it pales instead of growing. Soft across, thin at both ends (0.90).
    fade.set_editor_property("code", """float2 q = UV * 2.0 - 1.0;
return 0.20 * (1.0 - q.x * q.x) * (1.0 - q.y * q.y * q.y * q.y) * smoothstep(250.0, 900.0, Reach) * min(1.0, 900.0 / Reach);""")
    entries = []
    for name in ("Reach", "UV"):
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        entries.append(entry)
    fade.set_editor_property("inputs", entries)
    mel.connect_material_expressions(reach, "", fade, "Reach")
    mel.connect_material_expressions(mel.create_material_expression(rain, unreal.MaterialExpressionTextureCoordinate, -750, 400), "", fade, "UV")
    mel.connect_material_property(fade, "", unreal.MaterialProperty.MP_OPACITY)
    air = collection(rain, "AirLight", -500, 500, "weather")
    beams = custom_node(rain, LOW_BEAM_HLSL + RAIN_BEAMS_HLSL,
                        [("Colour", colour), ("P", node(rain, unreal.MaterialExpressionWorldPosition, -1400, 600)),
                         ("Cam", node(rain, unreal.MaterialExpressionCameraPositionWS, -1400, 700)),
                         ("LampLeft", collection(rain, "LampLeft", -1400, 800)), ("LampRight", collection(rain, "LampRight", -1400, 900)),
                         ("Forward", collection(rain, "LampForward", -1400, 1000)), ("Upward", collection(rain, "LampUp", -1400, 1100)),
                         ("Candela", collection(rain, "LampCandela", -1400, 1200)), ("On", collection(rain, "LampOn", -1400, 1300)),
                         ("Gain", collection(rain, "RainGain", -1400, 1400)),
                         ("Exposure", node(rain, unreal.MaterialExpressionEyeAdaptation, -1400, 1500))],
                        -800, 800, description="GrudgeLap rain in the beams")
    both = custom_node(rain, "return Air.rgb * 0.75 + Beams;", [("Air", air), ("Beams", beams)], -400, 700, description="GrudgeLap rain")
    mel.connect_material_property(both, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.set_material_usage(rain, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)   # without it a -game run draws the engine's own material
    mel.recompile_material(rain)
    eal.save_loaded_asset(rain)
    log("rain made: M_Rain, lit by the player's beams at night")


# ---- the night (0.77) ------------------------------------------------------------------------------------

NIGHT = {}   # night_assets: MPC_Night and the night's materials and light profile, by name

# The low beam: one set of numbers for the IES light profile the spot lights cast (write_low_beam_ies) and for the glows
# and the retroreflectors that read the same pattern in their shaders (LOW_BEAM_HLSL). Degrees, beta up and gamma right
# of the lamp's axis; right-hand traffic: the flat cut-off on the oncoming left, the step up over the verge on the right.
# Against ECE R112 class B at 20 000 cd: B50L (3.43 L, 0.57 U) 164 cd (at most 350), 50V (0, 0.86 D) about 18 kcd (at
# least 5 100), 75R (1.15 R, 0.57 D) about 17 kcd (at least 10 100), 25L (9 L, 1.72 D) about 5 kcd (at least 1 700).
LOW_BEAM = {
    "peak_cd": 20000.0,              # per lamp at the hot spot (GlpLamps.h LowBeamCandela)
    "cut_left": -0.57,               # the cut-off on the oncoming side, 1 % down
    "cut_rise": 0.268,               # tan 15 degrees: the step's rise per degree right of the axis
    "cut_top": 2.0,                  # where the step levels off
    "edge": 0.2,                     # the cut-off's softness either side of it
    "hot": (1.5, -1.0, 6.0, 0.9),    # the hot spot: gamma, beta, and their sigmas
    "fill": (0.012, 18.0, -3.0, 8.0),  # the broad fill: level, gamma width, beta centre, beta width
    "above": (0.012, 3.0),           # the glare over the cut-off and its fall per degree
    "side": (45.0, 90.0),            # gone towards the sides between these
}
# The hot spot plus the fill there, so the peak is 1. The first pattern (fill 0.15 centred 5 degrees down, the hot spot's
# beta sigma 2.5) put 3600 cd on the road 5 m ahead, which came out white at the night's exposure while the road past
# 20 m was in the dark: a real low beam keeps its foreground down so the eye can see far. (0.91: the hot spot at 1.0 degree down, from 1.6, its sigma 0.9, from 1.8,
# and the fill 0.012, from 0.06: the pool before the bonnet was still white. Now the road is brightest between 10 and 30 m and half as bright at 40.)
LOW_BEAM["norm"] = 1.0 + LOW_BEAM["fill"][0] * math.exp(-((LOW_BEAM["hot"][0] / LOW_BEAM["fill"][1]) ** 2
                                                         + ((LOW_BEAM["hot"][1] - LOW_BEAM["fill"][2]) / LOW_BEAM["fill"][3]) ** 2))


def smoothstep(low, high, x):
    t = min(max((x - low) / (high - low), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def low_beam(beta, gamma):
    """The low beam's intensity relative to its peak, beta degrees up and gamma degrees right of the lamp's axis."""
    b = LOW_BEAM
    cut = b["cut_left"] if gamma <= 0.0 else min(b["cut_left"] + b["cut_rise"] * gamma, b["cut_top"])
    hot = math.exp(-0.5 * (((gamma - b["hot"][0]) / b["hot"][2]) ** 2 + ((beta - b["hot"][1]) / b["hot"][3]) ** 2))
    fill = b["fill"][0] * math.exp(-((gamma / b["fill"][1]) ** 2 + ((beta - b["fill"][2]) / b["fill"][3]) ** 2))
    above = b["above"][0] * math.exp(-max(beta - cut, 0.0) / b["above"][1])
    under = 1.0 - smoothstep(cut - b["edge"], cut + b["edge"], beta)
    side = 1.0 - smoothstep(b["side"][0], b["side"][1], abs(gamma))
    return (above + ((hot + fill) / b["norm"] - above) * under) * side


LOW_BEAM_HLSL = """struct FGlpLowBeam
{
    // The low beam's intensity relative to its peak, b degrees up and g degrees right of the lamp's axis
    // (build_scene.py LOW_BEAM, the IES profile's own numbers).
    float Relative(float b, float g)
    {
        float cut = g <= 0.0 ? CUT_LEFT : min(CUT_LEFT + CUT_RISE * g, CUT_TOP);
        float hg = (g - HOT_G) / HOT_SG;
        float hb = (b - HOT_B) / HOT_SB;
        float hot = exp(-0.5 * (hg * hg + hb * hb));
        float fg = g / FILL_W;
        float fb = (b - FILL_C) / FILL_H;
        float fill = FILL_LEVEL * exp(-(fg * fg + fb * fb));
        float above = ABOVE_LEVEL * exp(-max(b - cut, 0.0) / ABOVE_FALL);
        float under = 1.0 - smoothstep(cut - EDGE, cut + EDGE, b);
        float side = 1.0 - smoothstep(SIDE_0, SIDE_1, abs(g));
        return lerp(above, (hot + fill) / NORM, under) * side;
    }
};
"""
for _key, _value in (("CUT_LEFT", LOW_BEAM["cut_left"]), ("CUT_RISE", LOW_BEAM["cut_rise"]), ("CUT_TOP", LOW_BEAM["cut_top"]),
                     ("HOT_G", LOW_BEAM["hot"][0]), ("HOT_B", LOW_BEAM["hot"][1]), ("HOT_SG", LOW_BEAM["hot"][2]), ("HOT_SB", LOW_BEAM["hot"][3]),
                     ("FILL_LEVEL", LOW_BEAM["fill"][0]), ("FILL_W", LOW_BEAM["fill"][1]), ("FILL_C", LOW_BEAM["fill"][2]), ("FILL_H", LOW_BEAM["fill"][3]),
                     ("ABOVE_LEVEL", LOW_BEAM["above"][0]), ("ABOVE_FALL", LOW_BEAM["above"][1]), ("EDGE", LOW_BEAM["edge"]),
                     ("SIDE_0", LOW_BEAM["side"][0]), ("SIDE_1", LOW_BEAM["side"][1]), ("NORM", LOW_BEAM["norm"])):
    LOW_BEAM_HLSL = LOW_BEAM_HLSL.replace(_key, f"({_value:.6g})")


def write_low_beam_ies(path):
    """The low beam as an IES light profile (LM-63-2002, photometry type C) for the spot lights. Unreal reads the vertical
    angle from the light's +X axis and the horizontal one as atan2 of its local Z (up) over Y (right) plus 180 degrees
    (IESLightProfilesCommon.ush; its callers pass the light's +X as the direction): so for every (V, H) the direction is
    (cos V, sin V cos psi, sin V sin psi) in (forward, right, up) with psi = H - 180. Nothing goes backwards."""
    vertical = [i * 0.25 for i in range(49)] + [12.5 + i * 0.5 for i in range(56)] + [41.0 + i for i in range(50)] + [92.0 + 2.0 * i for i in range(45)]
    horizontal = [float(h) for h in range(361)]
    values = []
    for h in horizontal:
        psi = math.radians(h - 180.0)
        row = []
        for v in vertical:
            rad = math.radians(v)
            forward, right, up = math.cos(rad), math.sin(rad) * math.cos(psi), math.sin(rad) * math.sin(psi)
            if forward <= 1e-6:
                row.append(0.0)
                continue
            beta = math.degrees(math.asin(max(-1.0, min(1.0, up))))
            gamma = math.degrees(math.atan2(right, forward))
            row.append(LOW_BEAM["peak_cd"] * low_beam(beta, gamma))
        values.append(row)

    def lines(numbers, per_line=12):
        return ["  ".join(f"{n:.4g}" for n in numbers[i:i + per_line]) for i in range(0, len(numbers), per_line)]

    text = ["IESNA:LM-63-2002", "[TEST] GrudgeLap low beam (unreal/Scripts/build_scene.py LOW_BEAM)", "[MANUFAC] GrudgeLap",
            "[LUMINAIRE] a 1980s halogen low beam, right-hand traffic", "TILT=NONE",
            f"1 -1 1 {len(vertical)} {len(horizontal)} 1 2 0 0 0", "1 1 55"]
    text += lines(vertical) + lines(horizontal)
    for row in values:
        text += lines(row)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\r\n") as f:
        f.write("\n".join(text) + "\n")
    return max(max(row) for row in values)


def import_light_profile(path, name):
    """The IES file as a TextureLightProfile in the level's materials folder."""
    task = unreal.AssetImportTask()
    task.filename = path
    task.destination_path = f"{GAME}/Materials"
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = True
    asset_tools.import_asset_tasks([task])
    asset_path = f"{GAME}/Materials/{name}"
    profile = eal.load_asset(asset_path) if eal.does_asset_exist(asset_path) else None
    if not isinstance(profile, unreal.TextureLightProfile):
        raise RuntimeError(f"{path} did not import as a light profile ({type(profile).__name__ if profile else 'nothing'})")
    return profile


def node(material, cls, x, y, **props):
    """One material expression with its properties set."""
    made = mel.create_material_expression(material, cls, x, y)
    for key, value in props.items():
        made.set_editor_property(key, value)
    return made


def link(source, target, pin="", output=""):
    mel.connect_material_expressions(source, output, target, pin)


def custom_node(material, code, inputs, x, y, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="GrudgeLap"):
    """A Custom HLSL node fed by inputs, a list of (name, expression) or (name, expression, its output's name)."""
    custom = node(material, unreal.MaterialExpressionCustom, x, y, code=code, output_type=output_type, description=description)
    entries = []
    for name, *_ in inputs:
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        entries.append(entry)
    custom.set_editor_property("inputs", entries)
    for name, source, *output in inputs:
        link(source, custom, name, output[0] if output else "")
    return custom


def constant3(material, value, x, y):
    return node(material, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(*value, 1.0))


def transformed(material, value, source, target, x, y):
    """A constant direction carried from one space to another (the view's right and up, a lamp's axes)."""
    made = node(material, unreal.MaterialExpressionTransform, x, y, transform_source_type=source, transform_type=target)
    link(constant3(material, value, x - 200, y), made)
    return made


def collection(material, name, x, y, kind="night"):
    return node(material, unreal.MaterialExpressionCollectionParameter, x, y,
                collection=NIGHT["collection"] if kind == "night" else WEATHER["collection"], parameter_name=name)


def primitive_scalar(material, name, index, default, x, y):
    """A scalar read from the component's custom primitive data (the game sets it per lamp)."""
    return node(material, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=default,
                use_custom_primitive_data=True, primitive_data_index=index)


GLOW_WPO_HLSL = """// The card turned to the camera about its centre, as wide as the lamp's disc or MinPixels pixels, whichever is more: a
// distant lamp stays a point a pixel and a half across instead of flickering in and out under the upscaler.
float d = max(length(Centre - Cam), 1.0);
float pixel = 2.0 * TanHalf.y / max(ViewSize.y, 1.0);
float R = max(Radius, MinPixels * pixel * d);
float3 p = Centre + (Local.x / 50.0) * R * normalize(CamRight) + (Local.y / 50.0) * R * normalize(CamUp);
return p - World;"""

GLOW_HLSL = """// A lit lamp's glow in its real brightness (cd/m2): the lamp's disc of radius Radius at luminance Colour.a, spread over
// the card as 10 (1 - r)^3 times (Radius / R)^2, which carries the same light whatever the card's size R; seen from the
// lamp's side as its pattern sends it (Kind 1 the low beam, Kind 2 a tail lamp's Godot facing, 0 all round).
float3 toCam = Cam - Centre;
float d = max(length(toCam), 1.0);
float3 v = toCam / d;
float pixel = 2.0 * TanHalf.y / max(ViewSize.y, 1.0);
float R = max(Radius, MinPixels * pixel * d);
float r = saturate(length(UV - 0.5) * 2.0);
float k = 1.0;
if (Kind > 0.5 && Kind < 1.5)
{
    FGlpLowBeam Beam;
    float fx = dot(v, normalize(LampForward));
    float b = degrees(asin(clamp(dot(v, normalize(LampUp)), -1.0, 1.0)));
    float g = degrees(atan2(dot(v, normalize(LampRight)), fx));
    // A lit lamp shows a little from the side too; nothing from behind.
    k = abs(g) < 100.0 ? max(Beam.Relative(b, g), 0.002) : 0.0;
}
else if (Kind > 1.5)
{
    k = smoothstep(-0.15, 0.6, dot(v, normalize(LampForward)));
}
float s = Radius / R;
float A = Colour.a * k * s * s * 10.0 * Exposure;
float P = pow(1.0 - r, 3.0);
// Scene colour is kept pre-exposed in half floats: a 20 kcd lamp through a 7 cm disc is a million cd/m2, a million times
// the night's white, past their range. Held under 4000 there it still blooms white; at 30000, the first ceiling, the
// lamps' bloom spread a metre round them at 7 m and their ghosts crossed the frame.
// A car's tail lamp is held before the fall-off, near the picture's white (0.92): eight hundred times white through the film
// curve, its red had burnt to a white ball, where a photograph shows a red lens. 760 cd/m2 is the tail lamp, 4600 the brake's,
// a million the train's headlamp, which shares the facing and stays as it is.
float cap = Kind < 1.5 || Colour.a > 100000.0 ? 0.0 : Colour.a > 3000.0 ? 8.0 : 3.0;
// Near by the lens itself shines (FGlpCarView::ApplyTail) and the card fades: over a ring lamp's empty middle it hung as a red ball.
// A headlamp's card within ten metres: at four thousand times white a car's face had two balls of cotton wool in it. A small core burns white, the lens round it shows through a halo (0.93).
float close = Kind > 0.5 && Kind < 1.5 ? 1.0 - smoothstep(900.0, 1800.0, d) : 0.0;
float core = min(A, 14.0) * pow(1.0 - r, 12.0) + min(A, 0.7) * pow(1.0 - r, 2.5);
float L = (cap > 0.0 ? min(A, cap) * P * smoothstep(800.0, 2500.0, d) : lerp(min(A * P, 4000.0), core, close)) / max(Exposure, 1e-8);
return Colour.rgb * L;"""

RETRO_HLSL = """// Retroreflection (0.77): the light of the player's two low beams (MPC_Night) sent back towards them, seen from the eye
// beside them. Per lamp the illuminance its pattern puts here (lux, perpendicular to the beam), times the reflector's
// coefficient and a lobe of ALPHA0 degrees round the direction back to the lamp; a cd/m2 emissive, guarded like the glows.
FGlpLowBeam Beam;
float3 F = normalize(Forward.xyz);
float3 U = normalize(Upward.xyz);
float3 Rt = cross(U, F);
float3 v = normalize(Cam - P);
float sum = 0.0;
for (int i = 0; i < 2; i++)
{
    float3 toL = (i == 0 ? LampLeft.xyz : LampRight.xyz) - P;
    float d2 = max(dot(toL, toL), 1.0);
    float3 l = toL * rsqrt(d2);
    float3 e = -l;
    float fx = dot(e, F);
    if (fx > 0.0)
    {
        float alpha = degrees(acos(saturate(dot(l, v))));
        float b = degrees(asin(clamp(dot(e, U), -1.0, 1.0)));
        float g = degrees(atan2(dot(e, Rt), fx));
        float E = Candela * Beam.Relative(b, g) / (d2 * 1e-4);
        float a = alpha / ALPHA0;
        sum += E * exp(-a * a) * (ENTRANCE);
    }
}
float L = On * Gain * COEFFICIENT * sum * (EXTRA);
return min(L * Exposure, 4000.0) / max(Exposure, 1e-8);"""

RAIN_GAIN = 0.05   # MPC_Night RainGain's default: RAIN_BEAMS_HLSL's share of a streak a drop fills (-GlpRainGain for checks)

RAIN_BEAMS_HLSL = """// The player's two low beams on the rain's streaks (0.77, MPC_Night), per pixel: kept out of the translucency lighting
// volume, whose cells are a metre or two across (a 20 kcd lamp in one lit every streak round the car white), the streaks
// took none of their light and a rainy night looked dry from the seat. Per lamp the illuminance its pattern puts on the
// drop (lux), as the retroreflectors read it. A drop is a small round lens (the Godot version's rain.gdshader): it sends
// a lamp's light about evenly, a share straight back the way it came (seen from the seat or the chase camera, beside the
// lamps: a cos^12 lobe five times that) and more on along the beam (seen facing it: a cos^8 lobe four times that). Gain
// (MPC_Night RainGain) is the share of a streak a real drop fills: the streak, 1.4 cm wide and 42 cm long at alpha 0.3,
// stands for a drop a couple of millimetres across smeared down its fall.
const float BackGain = 5.0;
const float AheadGain = 4.0;
FGlpLowBeam Beam;
float3 F = normalize(Forward.xyz);
float3 U = normalize(Upward.xyz);
float3 Rt = cross(U, F);
float3 v = normalize(Cam - P);
float sum = 0.0;
for (int i = 0; i < 2; i++)
{
    float3 toL = (i == 0 ? LampLeft.xyz : LampRight.xyz) - P;
    float d2 = max(dot(toL, toL), 2500.0);
    float3 l = toL * rsqrt(d2);
    float3 e = -l;
    float fx = dot(e, F);
    if (fx > 0.0)
    {
        float b = degrees(asin(clamp(dot(e, U), -1.0, 1.0)));
        float g = degrees(atan2(dot(e, Rt), fx));
        float E = Candela * Beam.Relative(b, g) / (d2 * 1e-4);
        float back = pow(saturate(dot(l, v)), 12.0);
        float ahead = pow(saturate(dot(e, v)), 8.0);
        sum += E * (1.0 + BackGain * back + AheadGain * ahead);
    }
}
float L = On * Gain * sum / 3.14159265;
// Held under the picture's white: a drop near the lamp is a thousand times brighter, but it crosses its pixels in a thousandth of the shutter's time.
L = L * Exposure;
return Colour * L / (1.0 + L / 0.7) / max(Exposure, 1e-8);"""

STARS_HLSL = """// The stars (0.77), added to the sky's pixels after the upscaler (a post-process blendable): a procedural field the size of
// the Yale catalogue's (about 9200 stars to magnitude 6.5), even over the sphere (one in a cube-face cell of 160 x 160 with
// a chance weighted by the cell's solid angle), magnitudes 3 times more numerous each step fainter, colours from orange to
// blue-white. Each a gaussian a pixel and a half across holding all of the star's illuminance, so its brightness does not
// depend on the resolution; dimmed by the air mass towards the horizon, none below it, none on the land (the depth) and
// fading where the sky is brighter than a clear night's (clouds, the moon's glow), whose pixels carry no depth either.
struct FGlpStars
{
    float3 Hash3(float3 p)
    {
        p = frac(p * float3(0.1031, 0.1030, 0.0973));
        p += dot(p, p.yxz + 33.33);
        return frac((p.xxy + p.yxx) * p.zyx);
    }
    float2 Face(float3 d, out float face)
    {
        float3 a = abs(d);
        if (a.x >= a.y && a.x >= a.z) { face = d.x > 0.0 ? 0.0 : 1.0; return d.yz / a.x; }
        if (a.y >= a.z) { face = d.y > 0.0 ? 2.0 : 3.0; return d.xz / a.y; }
        face = d.z > 0.0 ? 4.0 : 5.0;
        return d.xy / a.z;
    }
    float3 Direction(float face, float2 uv)
    {
        float s = fmod(face, 2.0) < 0.5 ? 1.0 : -1.0;
        if (face < 1.5) return normalize(float3(s, uv.x, uv.y));
        if (face < 3.5) return normalize(float3(uv.x, s, uv.y));
        return normalize(float3(uv.x, uv.y, s));
    }
};
FGlpStars S;
float3 d = normalize(-ToCamera);
if (d.z <= 0.0 || Depth.r < 5.0e6) return Scene.rgb;
float face;
float2 uv = S.Face(d, face);
const float N = 160.0;
float2 cell = floor((uv * 0.5 + 0.5) * N);
float sigma = 0.75 * 2.0 * TanHalf.y / max(ViewSize.y, 1.0);
float3 sum = float3(0.0, 0.0, 0.0);
for (int j = -1; j <= 1; j++)
{
    for (int i = -1; i <= 1; i++)
    {
        float2 c = cell + float2(i, j);
        if (any(c < 0.0) || any(c >= N)) continue;
        float3 h = S.Hash3(float3(c, face * 17.0 + 3.0));
        float2 middle = (c + 0.5) / N * 2.0 - 1.0;
        // 0.5236: the mean of the cell's solid-angle weight over a face (its solid angle, 4 pi / 6, over its area, 4).
        if (h.x > 0.06 * pow(1.0 + dot(middle, middle), -1.5) / 0.5236) continue;
        float3 star = S.Direction(face, (c + 0.1 + 0.8 * h.yz) / N * 2.0 - 1.0);
        float3 h2 = S.Hash3(float3(c.yx + 7.3, face + 41.0));
        float magnitude = 6.5 + log10(max(h2.x, 1e-4)) / 0.48;
        float E = 2.54e-6 * pow(10.0, -0.4 * magnitude);
        // The angle by the cross product: an acos of a dot this close to 1 has not the precision.
        float delta = length(cross(d, star));
        float3 colour = h2.y < 0.5 ? lerp(float3(1.0, 0.70, 0.45), float3(1.0, 0.96, 0.92), h2.y * 2.0)
                                   : lerp(float3(1.0, 0.96, 0.92), float3(0.75, 0.83, 1.0), h2.y * 2.0 - 1.0);
        sum += colour * E * exp(-delta * delta / (2.0 * sigma * sigma)) / (6.2831853 * sigma * sigma);
    }
}
float altitude = degrees(asin(d.z));
float airmass = 1.0 / (d.z + 0.50572 * pow(altitude + 6.07995, -1.6364));
float sky = dot(Scene.rgb, float3(0.2126, 0.7152, 0.0722)) / max(Exposure, 1e-8);
float visible = saturate(2.0 - sky / SkyLimit);
return Scene.rgb + sum * exp(-0.25 * (airmass - 1.0)) * Gain * visible * Exposure;"""

GLASS_OUTSIDE_HLSL = """// What lies outside the car, small and soft, for the drops on its glass (WINDSCREEN_HLSL). A drop some twenty pixels wide holds sixty degrees of the view, so that one pixel of it stands for fifty
// of the picture's; read from the picture itself, at five points or at sixteen, every pixel of a drop found something else than its neighbour, and what it found was in part the car's own black
// pillar: the drops were striped chips full of black crumbs (until 0.98). Here one texel stands for thirty-two of the picture's pixels each way and holds the mean of what is seen through the panes
// round it. Where the cabin stands before the view, or the car's own bonnet, wipers and outer mirrors, it holds what stands nearest by: a drop lies outside the glass and never sees the cabin, and with a
// red bonnet in them the drops on a side window had red caps.
struct FGlpOutside
{
    float3 Behind(float2 uv)
    {
#if POST_PROCESS_MATERIAL
        uv = ClampSceneTextureUV(ViewportUVToSceneTextureUV(clamp(uv, 0.001, 0.999), PPI_PostProcessInput0), PPI_PostProcessInput0);
        return Texture2DSampleLevel(PostProcessInput_0_Texture, PostProcessInput_BilinearSampler, uv, 0).rgb * ResolvedView.OneOverPreExposure;
#else
        return float3(0.0, 0.0, 0.0);
#endif
    }
};
FGlpOutside G;
// A dry glass holds no drops, and the haze of a low sun, for which M_Windscreen is drawn on a dry day, reads nothing of this.
if (Wetness + Rain <= 0.0) return float4(0.0, 0.0, 0.0, 0.0);
float2 UV = GetViewportUV(Parameters);
float2 size = ResolvedView.ViewSizeAndInvSize.xy;
float2 jitter = ResolvedView.TemporalAAParams.zw * ResolvedView.BufferSizeAndInvSize.zw;      // the scene's own depth moves with it (WINDSCREEN_HLSL)
// A lamp is a thousand times the picture's white: none counts for more than eight times it, as in the film of water.
float most = 8.0 / max(Exposure, 1.0e-8);
float3 sum = float3(0.0, 0.0, 0.0);
float count = 0.0;
// Ninety-six reads evenly over a disc round the texel; then 240 on a grid that is the same for every texel, each counting for less the further off it lies: with the disc full of glass they are nothing,
// with none in it they are all there is, and since they are the same for all, what stands in for the dashboard and the pillars is as smooth as the rest. Up and down a read's distance counts four times:
// the land is level, and what stands behind a pillar is what stands left and right of it. Without that the sky over a leaning pillar filled it, and the band of land in a drop broke off there to a dark dot.
const float near = 0.055;
for (int n = 0; n < 336; n++)
{
    // An eighth of the disc on glass outweighs the whole grid forty times.
    if (n == 96 && count >= 12.0) break;
    float turn = 2.39996323 * n;
    float2 grid = (float2((n - 96) % 12, (n - 96) / 12) + 0.5) / float2(12.0, 20.0);
    float2 there = n < 96 ? UV + float2(cos(turn) * TanHalf.y / TanHalf.x, sin(turn)) * near * sqrt((n + 0.5) / 96.0) : grid;
    if (any(abs(there - 0.5) > 0.498)) continue;
    // Only what is seen through a pane (the stencil's 2, FGlpCarView::MarkGlass), and lies farther beyond it than the car's own nose does.
    float2 at = (there * size + ResolvedView.ViewRectMin.xy) * ResolvedView.BufferSizeAndInvSize.zw;
    if (abs(SceneTextureLookup(at, PPI_CustomStencil, false).r - 2.0) > 0.5) continue;
    if (SceneTextureLookup(at + jitter, PPI_SceneDepth, false).r - SceneTextureLookup(at, PPI_CustomDepth, false).r < 250.0) continue;
    float2 off = (there - UV) * float2(TanHalf.x / TanHalf.y, 4.0);
    float share = 0.0036 / (dot(off, off) + 0.0036);
    float weight = n < 96 ? 1.0 : 0.5 * share * share;
    float3 tap = G.Behind(there);
    sum += tap * min(1.0, most / max(max(tap.r, max(tap.g, tap.b)), 1.0e-8)) * weight;
    count += weight;
}
return float4(sum / max(count, 1.0e-6), count > 0.0 ? 1.0 : 0.0);"""


WINDSCREEN_HLSL = """// The glass between the driver and the road (0.80; the Godot game's windscreen.glsl of 0.46, laid here on the glass
// itself). In the rain the drops bead on the pane and bend the road behind them like little lenses, more of them the
// longer since the wipers passed, and the blades sweep them off; between the sweeps a film of water softens the view.
// On a dry day the glass's dust and the fine arcs the wipers have scratched into it light up into a haze when the sun
// stands ahead.
//
// Where the glass is: while this is drawn the game has the player's car write the custom depth and its stencil
// (FGlpCarView::MarkGlass), its seen parts with a 1 and its panes with a 2. Where the stencil holds a 2 the nearest
// thing of the car is a pane: the view goes through glass there, and the pass's depth is the pane's own; the cabin, the
// mirror and the wheel stand before it and are left alone. That pass is drawn without the upscaler's jitter
// (AGlpGame::BeginPlay). The scene's own depth is the upscaler's input and moves a part of a pixel every frame: read
// from it, the glass's edge stood half a pixel off from frame to frame whatever was done about the jitter, and
// flickered along the dashboard and the pillars. The pass is as large as the upscaler's input: the four texels round
// the pixel's place are read and blended, which gives the edge a soft step one texel wide. The scene's depth is still
// read for one thing, which bears its half pixel: where the car's own body lies right behind a pane (the glass's
// margins behind its frame, a dial behind its lens) no drops are drawn.
//
// Where on the glass: the pane's depth gives the point of the glass, the car's axes and the windscreen's lower edge
// (in the camera's frame, from the game) its place on the pane in metres: across the car and up the glass for the
// windscreen, along the car and up for a side window (told apart by which way the pane faces). The drops, the film and
// the blades are drawn in those metres, so they keep their place on the car when the head moves in the cabin, and
// their size whatever the lens.
struct FGlpGlass
{
    float4 Weather;
    float4 Wiper;
    float4 Blade[2];
    float4 Rests;     // the angles the two blades rest at; whether each is painted here (0: the car's model has a real one)
    float4 Shapes;    // how far from their pivots the two blades begin (0: a fifth of the reach); how far their lines pass the pivots, ahead of them on the way up
    float Lines;      // the finished picture's lines to a metre up the pane, at this pixel
    float Wide;       // the radius of the drop Drops() found last, metres
    float Hash12(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return frac((p3.x + p3.y) * p3.z);
    }
    float3 Hash32(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * float3(0.1031, 0.1030, 0.0973));
        p3 += dot(p3, p3.yxz + 33.33);
        return frac((p3.xxy + p3.yzz) * p3.zyx);
    }
    // The scene at a place of the view, in the scene's own light: its one level read outright (the reads below sit in
    // branches and loops, where a read that takes its level from the picture's gradient may not), the pre-exposure the
    // engine keeps it in taken out, as the Scene input's is.
    //
    // The pass's own texture exists in the post-process pass's shader alone, and the engine compiles a post-process
    // material for the shaders that draw meshes as well (it may be laid on one). Without this guard those did not
    // compile: the cook then ships the material without shaders and the packaged game draws the engine's default
    // material in its place, while the editor, which compiles only the shaders it draws with, shows nothing wrong
    // (tools/package.ps1 reads the cook's log for it since).
    float3 Behind(float2 uv)
    {
#if POST_PROCESS_MATERIAL
        uv = ClampSceneTextureUV(ViewportUVToSceneTextureUV(clamp(uv, 0.001, 0.999), PPI_PostProcessInput0), PPI_PostProcessInput0);
        return Texture2DSampleLevel(PostProcessInput_0_Texture, PostProcessInput_BilinearSampler, uv, 0).rgb * ResolvedView.OneOverPreExposure;
#else
        return float3(0.0, 0.0, 0.0);
#endif
    }
    // The view outside, small and soft (GLASS_OUTSIDE_HLSL), smooth between its texels too: a cubic spline through four reads. Beyond the picture's edge it stays as it is at the edge (gone
    // on with as in a mirror, a drop high on a tall pane, which looks at the sky far over the picture, held the dark road at its foot).
    float3 Outside(float2 uv)
    {
#if POST_PROCESS_MATERIAL
        uv = saturate(uv);
        float2 texels = PostProcessInput_1_ViewportSize;
        float2 at = uv * texels - 0.5;
        float2 i = floor(at);
        float2 f = at - i;
        float2 w0 = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0;
        float2 w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0;
        float2 w3 = f * f * f / 6.0;
        float2 w2 = 1.0 - w0 - w1 - w3;
        float2 a = (i - 0.5 + w1 / (w0 + w1)) / texels;
        float2 b = (i + 1.5 + w3 / (w2 + w3)) / texels;
        float2 g = w2 + w3;
        float3 sum = float3(0.0, 0.0, 0.0);
        for (int n = 0; n < 4; n++)
        {
            float2 o = float2(n & 1, n >> 1);
            float2 there = ClampSceneTextureUV(ViewportUVToSceneTextureUV(lerp(a, b, o), PPI_PostProcessInput1), PPI_PostProcessInput1);
            float2 w = lerp(1.0 - g, g, o);
            sum += Texture2DSampleLevel(PostProcessInput_1_Texture, PostProcessInput_BilinearSampler, there, 0).rgb * (w.x * w.y);
        }
        return sum * ResolvedView.OneOverPreExposure;
#else
        return float3(0.0, 0.0, 0.0);
#endif
    }
    float Noise(float2 p)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        float2 u = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash12(i), Hash12(i + float2(1.0, 0.0)), u.x), lerp(Hash12(i + float2(0.0, 1.0)), Hash12(i + float2(1.0, 1.0)), u.x), u.y);
    }
    // The wipers (0.90: each car's own, GlpWindscreen::Blades), the driver's first: the pivot's place on the pane, a little
    // under the glass's lower edge, how far it reaches (below nothing: it rests to the left, and its angles are counted from there) and the angle it
    // sweeps up to. Parked, a painted blade lies along the foot of the glass pointing right (0.10 rad). The blade itself is the outer four fifths of the reach,
    // or begins where the car's own does.
    float2 Pivot(int k) { return Blade[k].xy; }
    float Reach(int k) { return abs(Blade[k].z); }
    float Inner(int k) { float r = k == 0 ? Shapes.x : Shapes.y; return r > 0.0 ? r : abs(Blade[k].z) * 0.19; }
    float Rest(int k) { return k == 0 ? Rests.x : Rests.y; }
    // How far along its sweep a blade is now, 0 to 1: parked, or up and back with the eased motion of a crank.
    float Swept() { return Weather.w < 0.5 || Wiper.x >= Wiper.y ? 0.0 : 0.5 - 0.5 * cos(6.28318531 * Wiper.x / Wiper.y); }
    float BladeAngle(int k) { return lerp(Rest(k), Blade[k].w, Swept()); }
    // Its speed there, radians a second.
    float BladeRate(int k) { return Weather.w < 0.5 || Wiper.x >= Wiper.y ? 0.0 : (Blade[k].w - Rest(k)) * 3.14159265 * abs(sin(6.28318531 * Wiper.x / Wiper.y)) / Wiper.y; }
    // The share of the sweep at which blade k passes the point g of the windscreen, 0 at rest to 1 at the turn; below nothing where it never does
    // (GlpWindscreen::FBlade::Passes reckons the same).
    float Passes(int k, float2 g)
    {
        float2 d = g - Pivot(k);
        float r = length(d);
        if (r < Inner(k) || r > Reach(k)) return -1.0;
        float a = atan2(d.y, Blade[k].z < 0.0 ? -d.x : d.x) - asin(clamp((k == 0 ? Shapes.z : Shapes.w) / max(r, 1.0e-4), -1.0, 1.0));
        return a < Rest(k) || a > Blade[k].w ? -1.0 : (a - Rest(k)) / (Blade[k].w - Rest(k));
    }
    // Seconds since a blade last passed the point g of the windscreen, or a long time for a point no blade reaches.
    float SinceWipe(float2 g)
    {
        if (Weather.w < 0.5) return 1.0e4;
        float best = 1.0e4;
        for (int k = 0; k < 2; k++)
        {
            float f = Passes(k, g);
            if (f < 0.0) continue;
            // When the blade is there, going up and coming back.
            float up = acos(1.0 - 2.0 * f) / 3.14159265 * 0.5 * Wiper.y;
            float down = Wiper.y - up;
            float s = Wiper.x >= down ? Wiper.x - down : Wiper.x >= up ? Wiper.x - up : Wiper.x + Wiper.z - down;
            best = min(best, s);
        }
        return best;
    }
    // How far along blade k as it stands now the point g lies, from its pivot.
    float Along(int k, float2 g) { return dot(g - Pivot(k), float2(cos(BladeAngle(k)), sin(BladeAngle(k)))); }
    // One long piece of wiper k at the place q of the plane it stands in: from r0 to r1 along it with round ends, w0 to w1 to either side of its line, which passes the pivot by
    // `past`, as a shutter open for a 120th of a second sees it on its way (the pass comes after the engine's motion blur), but never blurred wider than it is, so that its middle
    // stays solid: half see-through it looked like a ghost. x its cover, y the place across it, -1 its lower side, 1 its upper.
    float2 Part(int k, float2 q, float r0, float r1, float w0, float w1, float past, float fine)
    {
        float angle = BladeAngle(k);
        float2 along = float2(cos(angle), sin(angle));
        float2 d = q - Pivot(k);
        float run = dot(d, along);
        run = run > 0.0 ? length(d) : run;     // on its way it ends along a circle round the pivot
        float off = d.y * along.x - d.x * along.y - past;
        float w = lerp(w0, w1, saturate((run - r0) / (r1 - r0)));
        float short_ = 1.0 - saturate(min(run - r0, r1 - run) / w);
        w *= sqrt(1.0 - short_ * short_);
        float b = max(min(BladeRate(k) * abs(run) / 240.0, 0.9 * w), fine);
        float cover = min(1.0, w / b) * saturate((w + b - abs(off)) / max(2.0 * min(w, b), 1.0e-6));
        return float2(cover, clamp(off / (w + b), -1.0, 1.0));
    }
    // One layer of drops on cells `cell` metres across: xy the pixel's place in the drop it lies in (from the drop's
    // middle, 1 at its rim), z the drop's cover there (0 to 1, soft over most of its width: the driver looks at the road, not at the
    // glass, and a drop less than an arm's length off is out of focus), w its rim's shade. A drop at the glass's raked foot, seen so flat that it is a line or two
    // high, melts into the film (0.92; sharp, they lay over the road like iron filings). `way` is where the air
    // drives the drops at speed: up the windscreen, back along a side window.
    float4 Drops(float2 g, float2 way, float cell, float rate, float cap, float seed, float since)
    {
        float2 c = floor(g / cell);
        float4 found = float4(0.0, 0.0, 0.0, 0.0);
        float push = saturate((Wiper.w - 14.0) / 20.0);
        float2 across = float2(way.y, -way.x);
        for (int j = -1; j <= 1; j++)
        {
            for (int i = -1; i <= 1; i++)
            {
                float2 id = c + float2(i, j);
                float3 h = Hash32(id + seed);
                if (Hash12(id * 3.1 + seed) > cap) continue;
                float2 centre = (id + 0.15 + 0.7 * h.xy) * cell;
                // It lands at a time drawn from the rain's rate after the last sweep over it, and stays until the next.
                float landed = -log(1.0 - 0.999 * h.z) / max(rate, 1.0e-3);
                float age = since - landed;
                if (age < 0.0) continue;
                float radius = cell * lerp(0.16, 0.40, Hash12(id * 1.7 + seed));
                // The air's push: a landed drop creeps on, drawn out along its way, faster as the car goes faster. Never
                // out of the cells next to its own, which are all a pixel looks through (the Godot shader let it go three
                // cells off, where it showed cut along the cells' edges): its middle starts at most 0.85 of a cell into
                // its own, its drawn-out radius is at most 0.72, which leaves 0.43 to creep.
                centre += way * cell * min(push * min(age, 3.0) * 0.9 * frac(h.x * 7.3), 0.43);
                float2 d = g - centre;
                d = across * dot(d, across) + way * (dot(d, way) / (1.0 + push * 0.8));
                float r = length(d) / radius;
                if (r < 1.0)
                {
                    float cover = (1.0 - smoothstep(0.25, 1.0, r)) * smoothstep(1.0, 4.0, radius * Lines);
                    if (cover > found.z)
                    {
                        found = float4(d / radius, cover, smoothstep(0.55, 1.0, r));
                        Wide = radius;
                    }
                }
            }
        }
        return found;
    }
};
FGlpGlass G;
G.Weather = Weather;
G.Wiper = Wiper;
G.Blade[0] = BladeLeft;
G.Blade[1] = BladeRight;
G.Rests = BladeRests;
G.Shapes = BladeShapes;
float2 UV = GetViewportUV(Parameters);
// The custom depth's own picture, as large as the upscaler's input and standing still: its four texels round the
// pixel's place.
float2 size = ResolvedView.ViewSizeAndInvSize.xy;
// The finished picture's own height: this pass draws after the upscaler, at the picture's size, and what is meant in
// the picture's pixels (a scratch's width) goes by it. By the upscaler's input the scratches grew wider as the
// upscaler's mode dropped. The pass's own figures exist in its shader alone (Behind's note).
#if POST_PROCESS_MATERIAL
float lines = PostProcessOutput_ViewportSize.y;
#else
float lines = size.y;
#endif
float2 texel = UV * size - 0.5;
float2 corner = floor(texel);
float2 part = texel - corner;
float hit[4];
float cover = 0.0;
float whole = 1.0;
for (int n = 0; n < 4; n++)
{
    float2 o = float2(n & 1, n >> 1);
    float2 t = clamp(corner + o, float2(0.0, 0.0), size - 1.0);
    float2 at = (t + 0.5 + ResolvedView.ViewRectMin.xy) * ResolvedView.BufferSizeAndInvSize.zw;
    // A pane before everything else of the car (the stencil's 2, FGlpCarView::MarkGlass).
    float through = abs(SceneTextureLookup(at, PPI_CustomStencil, false).r - 2.0) < 0.5 ? 1.0 : 0.0;
    hit[n] = through * (o.x > 0.5 ? part.x : 1.0 - part.x) * (o.y > 0.5 ? part.y : 1.0 - part.y);
    cover += hit[n];
    whole *= through;
}
// A check (-GlpWindscreen=<film>,<lens>,4): the glass found, white on black, and nothing else; what changes from frame
// to frame in it is the edge's own unrest.
if (Glasshouse.w > 3.5) return float3(cover, cover, cover) * 0.5 / max(Exposure, 1.0e-8);
// More than half of the picture is not glass: nothing more is read there.
if (cover < 0.004) return Scene.rgb;
float3 seen[4];
float pane = 0.0;
float room = 0.0;
float open_ = 0.0;
// The scene's own depth belongs to the upscaler's input: what lies at a place of the finished picture was drawn this
// frame's jitter further on.
float2 jitter = ResolvedView.TemporalAAParams.zw * ResolvedView.BufferSizeAndInvSize.zw;
for (int e = 0; e < 4; e++)
{
    float2 o = float2(e & 1, e >> 1);
    float2 t = clamp(corner + o, float2(0.0, 0.0), size - 1.0);
    float2 at = (t + 0.5 + ResolvedView.ViewRectMin.xy) * ResolvedView.BufferSizeAndInvSize.zw;
    float glass = SceneTextureLookup(at, PPI_CustomDepth, false).r;
    pane += hit[e] * glass;
    // Room behind the pane: a model's glass runs on behind its frame (under the pillar's body, behind the scuttle at
    // its foot), and a dial stands right behind its lens. With the car's own body within a few centimetres behind it a
    // pane holds no drops: the driver does not see that glass as glass. This is the scene's own depth, which moves with
    // the jitter and stands half a pixel off at an edge; it only decides whether a drop shows at such a margin.
    float gap = SceneTextureLookup(at + jitter, PPI_SceneDepth, false).r - glass;
    room += hit[e] * smoothstep(4.0, 12.0, gap);
    open_ += hit[e] * smoothstep(9.0, 15.0, gap);     // a wiper's arm stands 3 cm over the glass, which is up to 8 along a look this flat
    float2 place = (t + 0.5) / size;
    seen[e] = float3((place.x * 2.0 - 1.0) * TanHalf.x, (1.0 - place.y * 2.0) * TanHalf.y, 1.0) * glass;
}
pane /= cover;
room /= cover;
open_ /= cover;
// The point of the glass in the camera's frame (x right, y up, z ahead, cm) and in the car's, from the windscreen's
// lower edge on the car's middle line (metres: to the right, to the back, up).
float3 spot = float3((UV.x * 2.0 - 1.0) * TanHalf.x, (1.0 - UV.y * 2.0) * TanHalf.y, 1.0) * pane;
float3 q = (spot - Anchor.xyz) * 0.01;
float3 local = float3(dot(q, CarRight.xyz), dot(q, CarBack.xyz), dot(q, CarUp.xyz));
// A side window faces across the car; the windscreen, even where it wraps round to the pillar, mostly ahead.
bool side = abs(local.x) > 0.68;
if (whole > 0.5)
{
    float3 normal = cross(seen[1] - seen[0], seen[2] - seen[0]);
    side = abs(dot(normal, CarRight.xyz)) > 0.75 * length(normal);
}
// The pane's own two directions in the camera's frame, the place on it, and the way the air drives its drops.
float3 across = side ? CarBack.xyz : CarRight.xyz;
float3 upward = side ? CarUp.xyz : CarBack.xyz * Glasshouse.x + CarUp.xyz * Glasshouse.y;
float2 g = side ? float2(local.y + (local.x > 0.0 ? 13.7 : 5.3), local.z + 2.9) : float2(local.x, local.y * Glasshouse.x + local.z * Glasshouse.y);
float2 way = side ? float2(1.0, 0.0) : float2(0.0, 1.0);
// How far up the pane one line of the finished picture reaches here: the step to the next line, followed along the view to the pane's plane.
{
    float3 upright = side ? CarRight.xyz : CarUp.xyz * Glasshouse.x - CarBack.xyz * Glasshouse.y;
    float3 way0 = spot / max(pane, 1.0e-3);
    float3 stride = float3(0.0, 2.0 * TanHalf.y / max(lines, 1.0), 0.0);
    float into = dot(upright, way0);
    into = abs(into) < 0.03 ? (into < 0.0 ? -0.03 : 0.03) : into;
    G.Lines = 1.0 / max(length(stride - way0 * (dot(upright, stride) / into)) * pane * 0.01, 1.0e-6);
}
float rain = Weather.x;
float wet = Weather.y;
// Layers over the view in premultiplied alpha: the film, the drops over it, the blades over them.
float3 colour = float3(0.0, 0.0, 0.0);
float alpha = 0.0;
float water = max(rain, wet * 0.35);
if (water > 0.0)
{
    float since = side ? 1.0e4 : G.SinceWipe(g);
    // The film between the sweeps: the view goes soft as water gathers (and stays soft where no blade reaches).
    float film = rain * Light.z * smoothstep(0.0, 4.0, since);
    // Right behind the rubber fine lines of water stand for a moment, round the pivot, and run together.
    if (!side && since < 0.5)
    {
        float2 d = g - G.Pivot(length(g - G.Pivot(0)) < G.Reach(0) || G.Reach(1) <= 0.0 ? 0 : 1);
        film += rain * 0.35 * exp(-since / 0.13) * smoothstep(0.35, 0.8, G.Noise(float2(length(d) * 420.0, atan2(d.y, d.x) * 5.0)));
    }
    film *= open_;     // what lies on the glass, a wiper, is not seen through its water
    if (film > 0.0)
    {
        // Nor does it bleed into the view beside it: a read that falls on a wiper does not count. Their depth is asked for only round where the two stand now, a hand's width to either side.
        bool beside = false;
        for (int k = 0; k < 2; k++)
        {
            float2 d = g - G.Pivot(k);
            d.x = G.Blade[k].z < 0.0 ? -d.x : d.x;
            float2 along = float2(cos(G.BladeAngle(k)), sin(G.BladeAngle(k)));
            float run = dot(d, along);
            beside = beside || (!side && G.Reach(k) > 0.1 && run > -0.08 && run < G.Reach(k) + 0.08 && abs(d.y * along.x - d.x * along.y) < 0.13);
        }
        // The view six pixels soft at 1080 lines: its own pixel and 24 more, evenly over a disc round it. A lamp is a thousand times the picture's white: of nine points on two rings
        // each still burnt white, and a lamp was a snowflake of nine dots (0.93); so none counts for more than eight times white.
        float2 reach = float2(0.0056 * TanHalf.y / TanHalf.x, 0.0056);
        float most = 8.0 / max(Exposure, 1.0e-8);
        float3 soft = Scene.rgb * min(1.0, most / max(max(Scene.r, max(Scene.g, Scene.b)), 1.0e-8));
        float count = 1.0;
        for (int m = 0; m < 24; m++)
        {
            float turn = 2.39996323 * m;
            float2 there = UV + float2(cos(turn), sin(turn)) * reach * sqrt((m + 0.5) / 24.0);
            if (beside && SceneTextureLookup((clamp(there, 0.001, 0.999) * size + ResolvedView.ViewRectMin.xy) * ResolvedView.BufferSizeAndInvSize.zw + jitter, PPI_SceneDepth, false).r - pane < 12.0) continue;
            float3 tap = G.Behind(there);
            soft += tap * min(1.0, most / max(max(tap.r, max(tap.g, tap.b)), 1.0e-8));
            count += 1.0;
        }
        colour = soft / count * film;
        alpha = film;
    }
    // Two sizes of drops, 7 to 17 mm and 4 to 9 mm across; the rate is drops a cell a second. The time since the
    // blade passed is this pixel's for every drop round it: a drop the blade is crossing shows cut for that frame, as
    // the blade cuts it.
    G.Wide = 0.01;
    float4 big = G.Drops(g, way, 0.021, water * 0.15, Weather.z, 3.1, since);
    float wide = G.Wide;
    float4 small = G.Drops(g, way, 0.0115, water * 0.4, Weather.z, 7.7, since);
    float4 drop = big.z >= small.z ? big : small;
    wide = big.z >= small.z ? wide : G.Wide;
    drop.z *= room;
    if (drop.z > 0.0)
    {
        // A drop is a wide-angle lens: it holds the whole scene upside down, the dark land in its upper part and the bright sky in its lower one, whatever lies straight behind
        // it. At its rim it looks some thirty degrees aside (0.91; until then one or two, and a drop before the sky was a ring drawn on it). Only what lies outside the glass
        // shows in it, a small and soft picture of its own (GLASS_OUTSIDE_HLSL). The driver's eye rests on the road, so a drop before it is as soft as his pupil is wide: the four reads stand a
        // millimetre and a fifth from the pixel's place on the glass, and never closer than a quarter of a pixel.
        float3 ahead = normalize(spot);
        float3 lens = float3(0.0, 0.0, 0.0);
        float step_ = max(0.0012, 0.25 / max(G.Lines, 1.0)) / wide;
        for (int s = 0; s < 4; s++)
        {
            float2 at = drop.xy + step_ * float2(s < 2 ? -1.0 : 1.0, (s & 1) == 0 ? -1.0 : 1.0);
            float3 other = ahead - (across * at.x + upward * at.y) * Light.w * (0.55 + 0.75 * dot(at, at));
            float2 there = other.xy / (max(other.z, 0.05) * TanHalf.xy);
            lens += 0.25 * G.Outside(float2(there.x * 0.5 + 0.5, 0.5 - there.y * 0.5));
        }
        // Darker along the upper rim, where the light bends off; a small glint of the sky low in the drop, where the lens puts it, in the screen's own units.
        lens *= lerp(1.0, 0.62, drop.w * smoothstep(-0.35, 0.75, drop.y));
        lens += 0.13 * Light.y / max(Exposure, 1.0e-8) * (1.0 - drop.w) * smoothstep(0.24, 0.0, length(drop.xy - float2(0.24, -0.42)));
        colour = lens * drop.z + colour * (1.0 - drop.z);
        alpha = drop.z + alpha * (1.0 - drop.z);
    }
    // Painted wipers, for a car whose model has none that turn (0.93: two pieces, the blade and the arm that comes down to its middle; until then rubber, holder and claws, each
    // blurred by itself, which on the way made a stack of see-through strips with steps). The driver looks through the pane at them, so what stands higher over it lies further
    // along the view. Black paint in the rain: dark, with the sky along the upper side of what is round.
    if (Weather.w > 0.5 && !side)
    {
        float3 outward = CarUp.xyz * Glasshouse.x - CarBack.xyz * Glasshouse.y;
        float3 look = normalize(spot);
        float2 slide = float2(dot(look, across), dot(look, upward)) / max(dot(look, outward), 0.2);
        float fine = 1.4 * pane * 0.01 * 2.0 * TanHalf.y / max(lines, 1.0);      // a pixel or so, on the glass
        float3 sheen = float3(0.90, 0.96, 1.0) * Light.y / max(Exposure, 1.0e-8);
        for (int b = 0; b < 2; b++)
        {
            float r0 = G.Inner(b);
            float r1 = G.Reach(b);
            if (r1 < 0.1 || (b == 0 ? BladeRests.z : BladeRests.w) < 0.5) continue;
            float mid = 0.5 * (r0 + r1);
            float past = b == 0 ? BladeShapes.z : BladeShapes.w;
            float down = saturate(G.Along(b, g) / mid);
            float2 arm = G.Part(b, g + slide * lerp(0.032, 0.010, down), -0.016, mid + 0.015, 0.0130, 0.0060, past * down, fine);
            float2 blade = G.Part(b, g + slide * 0.008, r0, r1, 0.0072, 0.0058, past, fine);
            // One thing where they lie over each other, not two shadows.
            float2 one = arm.x > blade.x ? arm : blade;
            float3 paint = sheen * (0.009 + 0.06 * one.x * exp(-pow((one.y - 0.5) / 0.22, 2.0)));
            colour = paint * one.x + colour * (1.0 - one.x);
            alpha = one.x + alpha * (1.0 - one.x);
        }
    }
}
if (Light.x > 0.0)
{
    // The dust and the wipers' arcs catch the sun standing ahead: a haze round it, brighter close to it.
    float3 ray = normalize(float3((UV.x * 2.0 - 1.0) * TanHalf.x, (1.0 - UV.y * 2.0) * TanHalf.y, 1.0));
    float facing = max(dot(ray, normalize(SunView.xyz)), 0.0);
    // Nothing to see more than 50 degrees off the sun: the noises are not worked out there.
    if (facing > 0.64)
    {
        // Out to nothing at the 50 degrees: cut there as it stood it left a step of a hundredth of the screen's white
        // along a circle round the sun.
        float halo = (pow(facing, 24.0) * 0.5 + pow(facing, 5.0) * 0.12) * smoothstep(0.64, 0.70, facing);
        // At the pane's foot too: the stencil that ends it there has the pixels of the upscaler's input, and against the black scuttle the veil's edge stood in steps.
        // The foot is bowed, and in a low car its middle lies 8 to 20 cm below the origin of g: the two wipers stand along it, one near the middle and one out by the pillar (the Testarossa's both near the middle).
        float2 left = G.Pivot(0), right = G.Pivot(1);
        float bow = left.x < -0.3 ? (left.y - right.y) / (left.x * left.x - right.x * right.x) : 0.33;
        // And the edge one sees is not the glass's own but the scuttle's before it, up to 5 cm higher: each car's own lift (AGlpGame::SyncWindscreen, Lift; in SunView's fourth value).
        float foot = min(0.0, right.y + 0.06) + bow * g.x * g.x + SunView.w;
        float ends = side ? 1.0 : smoothstep(foot, foot + 0.035, g.y);
        halo *= ends;
        // A veil, a little denser here and there: with more of the noise in it clouds hung on the glass (until 0.93).
        float dust = 0.62 + 0.16 * G.Noise(g * 27.0) * G.Noise(g * 72.0 + 4.0);
        float arcs = 0.0;
        // The scratches the blades leave: one every 2.6 mm of the blade, each of its own depth (most faint, a few deep), about
        // a pixel wide in the finished picture whatever its size and the upscaler's mode (395 over the picture's lines), and
        // only where a blade sweeps: together a fine sheen. One every 9 mm and three pixels wide they stood on the road as
        // drawn compass arcs (until 0.98), and evenly ruled and unbroken they made a gramophone record of the haze: so they
        // lie closer here and wider there, and each comes and goes along its way. A scratch is a groove, and a groove
        // sends the sun's light on only round its own line: it shows where it runs across the way from this point to
        // the sun, so the arcs light up along a streak from each pivot towards the sun and stay dark beside it, as on a
        // real windscreen (the Godot shader lit every arc near the sun, whole, which read as rings drawn on the glass).
        float3 offSun = normalize(SunView.xyz) - ray;
        for (int w = 0; w < 2 && !side; w++)
        {
            float2 d = g - G.Pivot(w);
            float r = length(d);
            float f = G.Passes(w, g);
            if (f < 0.0) continue;
            float x = r * 380.0 + G.Noise(g * 7.0) * 2.1 + G.Noise(float2(r * 130.0, w * 31.0 + 0.5)) * 1.6;
            float own = G.Hash12(float2(floor(x), w * 7.0 + 3.0));
            float depth = 1.5 * pow(own, 1.4) * saturate(2.5 * (G.Noise(float2(atan2(d.y, d.x) * 6.0 + own * 91.0, own * 300.0)) - 0.25));
            float scratch = smoothstep(max(395.0 / max(lines, 1.0), 0.02), 0.0, abs(frac(x) - 0.5));
            // Faded over the sweep's last few degrees, as the blade's rest and its turn leave the glass less worn.
            float edge = smoothstep(0.0, 0.07, f) * smoothstep(1.0, 0.93, f);
            // The scratch's own line here, in the camera's frame, and how nearly it lies across the way to the sun
            // (within some 20 degrees: the grooves are not clean).
            float3 groove = (across * -d.y + upward * d.x) / r;
            float along = dot(groove, offSun);
            float lit = exp(-along * along / (0.12 * max(dot(offSun, offSun), 1.0e-4)));
            arcs += scratch * depth * 0.30 * edge * lit;
        }
        // In the screen's units, as the eye adapted to the road sees it: the exposure turns them into the scene's.
        // The scratches show close round the sun only; over the whole haze they were lines across the road.
        colour += float3(1.0, 0.890, 0.748) * Light.x * (halo * dust + 1.1 * arcs * pow(facing, 24.0) * 0.5 * ends) / max(Exposure, 1.0e-8);
    }
}
float3 picture = colour + Scene.rgb * (1.0 - alpha);
// Checks (-GlpWindscreen=<film>,<lens>,<n>): the glass found in green, the side windows in blue, a 10 cm grid on the
// panes with the wipers' pivots, the ends of their fans and the line a blade stands on now in red (a car's own blade must cover it).
if (Glasshouse.w > 0.5)
{
    float3 mark = side && Glasshouse.w > 1.5 ? float3(0.1, 0.3, 1.0) : float3(0.1, 1.0, 0.2);
    // Darker where the pane has the car's own body right behind it and holds no drops.
    mark *= lerp(0.25, 1.0, room);
    if (Glasshouse.w > 2.5)
    {
        float2 lines = abs(frac(g * 10.0 + 0.5) - 0.5) * 0.1;
        mark = min(lines.x, lines.y) < 0.002 ? float3(1.0, 1.0, 1.0) : mark * 0.4;
        for (int v = 0; v < 2 && !side; v++)
        {
            float r = length(g - G.Pivot(v));
            float f = G.Passes(v, g);
            if (r < 0.02 || (f >= 0.0 && (min(abs(r - G.Reach(v)), r - G.Inner(v)) < 0.004 || abs(f - G.Swept()) * (G.Blade[v].w - G.Rest(v)) * r < 0.003))) mark = float3(1.0, 0.1, 0.1);
        }
    }
    picture = lerp(Scene.rgb, mark * 0.5 / max(Exposure, 1.0e-8), 0.6);
}
return lerp(Scene.rgb, picture, cover);"""


def lamp_glow_material():
    """M_LampGlow: a lit lamp's glow (the Godot version's lamp_glow.gdshader in physical units), additive and unlit on the
    engine's unit plane, which the game hangs at each lamp; the card's size, brightness and pattern come from the
    component's custom primitive data (0-3 the linear colour and the disc's luminance in cd/m2, 4 the disc's radius cm, 5
    the kind, 6 the least width in pixels). Its vertices are moved to face the camera (GLOW_WPO_HLSL)."""
    m = asset_tools.create_asset("M_LampGlow", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    try:
        m.set_editor_property("output_translucent_velocity", True)
    except Exception as error:  # a renamed setting must not stop the build
        log(f"lamp glow velocity: {error}")
    colour = node(m, unreal.MaterialExpressionVectorParameter, -1400, -300, parameter_name="Colour",
                  default_value=unreal.LinearColor(1.0, 0.9, 0.7, 0.0), use_custom_primitive_data=True, primitive_data_index=0)
    radius = primitive_scalar(m, "Radius", 4, 7.0, -1400, -150)
    kind = primitive_scalar(m, "Kind", 5, 0.0, -1400, -50)
    pixels = primitive_scalar(m, "MinPixels", 6, 1.5, -1400, 50)
    centre = node(m, unreal.MaterialExpressionTransformPosition, -1400, 200,
                  transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL,
                  transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    link(constant3(m, (0.0, 0.0, 0.0), -1600, 200), centre)
    camera = node(m, unreal.MaterialExpressionCameraPositionWS, -1400, 300)
    tan_half = node(m, unreal.MaterialExpressionViewProperty, -1400, 400, property=unreal.MaterialExposedViewProperty.MEVP_TAN_HALF_FIELD_OF_VIEW)
    view_size = node(m, unreal.MaterialExpressionViewProperty, -1400, 500, property=unreal.MaterialExposedViewProperty.MEVP_VIEW_SIZE)
    view, world, local = (unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW, unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD,
                          unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL)
    cam_right = transformed(m, (1.0, 0.0, 0.0), view, world, -1400, 650)
    cam_up = transformed(m, (0.0, 1.0, 0.0), view, world, -1400, 750)
    # The lamp's facing, right and up: the card stands across its facing (GlpLamps::Glow), its local Z forward, X right, Y up.
    axes = [transformed(m, axis, local, world, -1400, 900 + 100 * i) for i, axis in enumerate(((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)))]
    wpo = custom_node(m, GLOW_WPO_HLSL, [("Local", node(m, unreal.MaterialExpressionLocalPosition, -1000, 600)), ("Centre", centre),
                                         ("Cam", camera), ("CamRight", cam_right), ("CamUp", cam_up), ("TanHalf", tan_half),
                                         ("ViewSize", view_size), ("Radius", radius), ("MinPixels", pixels),
                                         ("World", node(m, unreal.MaterialExpressionWorldPosition, -1000, 700))],
                      -600, 500, description="GrudgeLap glow card")
    mel.connect_material_property(wpo, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    glow = custom_node(m, LOW_BEAM_HLSL + GLOW_HLSL, [("UV", node(m, unreal.MaterialExpressionTextureCoordinate, -1000, -400)),
                                                      ("Colour", colour, "RGBA"), ("Radius", radius), ("Kind", kind), ("MinPixels", pixels),
                                                      ("Centre", centre), ("Cam", camera), ("TanHalf", tan_half), ("ViewSize", view_size),
                                                      ("LampForward", axes[0]), ("LampRight", axes[1]), ("LampUp", axes[2]),
                                                      ("Exposure", node(m, unreal.MaterialExpressionEyeAdaptation, -1000, -300))],
                       -600, -200, description="GrudgeLap lamp glow")
    mel.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def retro_material(name, coefficient, alpha0, entrance, extra, setup):
    """A retroreflecting surface (0.77): setup(material) wires its own base colour, roughness and metallic and returns the
    tint the returned light takes; its emissive is the player's beams sent back (RETRO_HLSL) times that tint."""
    m = asset_tools.create_asset(name, f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    tint = setup(m)
    code = LOW_BEAM_HLSL + RETRO_HLSL.replace("ALPHA0", f"({alpha0:.6g})").replace("COEFFICIENT", f"({coefficient:.6g})") \
        .replace("ENTRANCE", entrance).replace("EXTRA", extra)
    inputs = [("P", node(m, unreal.MaterialExpressionWorldPosition, -1400, 600)),
              ("N", node(m, unreal.MaterialExpressionVertexNormalWS, -1400, 700)),
              ("Cam", node(m, unreal.MaterialExpressionCameraPositionWS, -1400, 800)),
              ("LampLeft", collection(m, "LampLeft", -1400, 900)), ("LampRight", collection(m, "LampRight", -1400, 1000)),
              ("Forward", collection(m, "LampForward", -1400, 1100)), ("Upward", collection(m, "LampUp", -1400, 1200)),
              ("Candela", collection(m, "LampCandela", -1400, 1300)), ("On", collection(m, "LampOn", -1400, 1400)),
              ("Gain", collection(m, "RetroGain", -1400, 1500)),
              ("Wetness", collection(m, "Wetness", -1400, 1600, kind="weather")),
              ("Exposure", node(m, unreal.MaterialExpressionEyeAdaptation, -1400, 1700))]
    returned = custom_node(m, code, inputs, -800, 900, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, description=f"GrudgeLap {name}")
    emissive = node(m, unreal.MaterialExpressionMultiply, -400, 700)
    link(tint, emissive, "A")
    link(returned, emissive, "B")
    mel.connect_material_property(emissive, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def night_assets():
    """The night's shared assets (0.77), made before the track is dressed: MPC_Night (the player's beams, which the game
    writes every frame: LampOn, LampCandela, RetroGain, LampLeft and LampRight in world cm, LampForward and LampUp), the
    low beam's light profile (IES_LowBeam, written from LOW_BEAM), M_LampGlow, the retroreflectors of the marker posts
    (M_Reflector) and of the road's paint (M_RoadPaint), the train's lit windows (M_TrainWindow) and the stars
    (M_NightStars, a post-process material). Each keeps the day's look as the export had it: the glow, the windows and the
    reflection are dark by day, and the stars are added only on a clear night."""
    path = f"{GAME}/Materials/MPC_Night"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mpc = asset_tools.create_asset("MPC_Night", f"{GAME}/Materials", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    scalars = []
    for name, value in (("LampOn", 0.0), ("LampCandela", LOW_BEAM["peak_cd"]), ("RetroGain", 1.0), ("RainGain", RAIN_GAIN)):
        parameter = unreal.CollectionScalarParameter()
        parameter.set_editor_property("parameter_name", name)
        parameter.set_editor_property("default_value", value)
        scalars.append(parameter)
    vectors = []
    for name, value in (("LampLeft", (0.0, 0.0, -1e6, 0.0)), ("LampRight", (0.0, 0.0, -1e6, 0.0)), ("LampForward", (1.0, 0.0, 0.0, 0.0)),
                        ("LampUp", (0.0, 0.0, 1.0, 0.0))):
        parameter = unreal.CollectionVectorParameter()
        parameter.set_editor_property("parameter_name", name)
        parameter.set_editor_property("default_value", unreal.LinearColor(*value))
        vectors.append(parameter)
    mpc.set_editor_property("scalar_parameters", scalars)
    mpc.set_editor_property("vector_parameters", vectors)
    eal.save_loaded_asset(mpc)
    NIGHT["collection"] = mpc

    ies = os.path.join(IMPORT, "Night", "IES_LowBeam.ies")
    peak = write_low_beam_ies(ies)
    NIGHT["profile"] = import_light_profile(ies, "IES_LowBeam")
    NIGHT["glow"] = lamp_glow_material()

    # The marker posts' reflectors (prismatic sheeting, 500 cd per lux per m2, a 1.5 degree lobe): bright from far in the
    # beams, fading within ten metres as the angle to the eye opens, dark from behind and from the oncoming side (the
    # entrance, twice the cosine to the lamp). The plate keeps the export's finish (metallic 0.4, roughness 0.25).
    def plate(m):
        tint = node(m, unreal.MaterialExpressionVectorParameter, -900, -300, parameter_name="Tint", default_value=unreal.LinearColor(1.0, 0.31, 0.007, 1.0))
        base = node(m, unreal.MaterialExpressionMultiply, -500, -300)
        link(tint, base, "A")
        link(linear_vertex_colour(m, -900, -150), base, "B")
        mel.connect_material_property(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
        mel.connect_material_property(node(m, unreal.MaterialExpressionConstant, -500, -100, r=0.4), "", unreal.MaterialProperty.MP_METALLIC)
        mel.connect_material_property(node(m, unreal.MaterialExpressionConstant, -500, 0, r=0.25), "", unreal.MaterialProperty.MP_ROUGHNESS)
        return tint
    NIGHT["reflector"] = retro_material("M_Reflector", 500.0, 1.5, "saturate(2.0 * dot(normalize(N), l))", "1.0", plate)

    # The road's paint with glass beads (new white paint, EN 1436 R3 to R4: 0.15 cd per lux per m2, a 3 degree lobe; less
    # under water): the lines run on past the beams' pool. The paint keeps the export's finish (Roughness per mesh).
    def paint(m):
        colour = linear_vertex_colour(m, -900, -300)
        mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
        mel.connect_material_property(node(m, unreal.MaterialExpressionScalarParameter, -500, 0, parameter_name="Roughness", default_value=0.7), "",
                                      unreal.MaterialProperty.MP_ROUGHNESS)
        return colour
    NIGHT["paint"] = retro_material("M_RoadPaint", 0.15, 3.0, "1.0", "lerp(1.0, 0.25, saturate(Wetness))", paint)

    # The train's windows (Godot's windows: dark glass, metallic 0.6, roughness 0.2), lit from within by Lit: a warm
    # 4 cd/m2, which only the night's exposure shows (the dusk's EV 10.6 leaves it dark).
    window = asset_tools.create_asset("M_TrainWindow", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    mel.connect_material_property(constant3(window, (0.010, 0.0134, 0.0196), -500, -200), "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(node(window, unreal.MaterialExpressionConstant, -500, -50, r=0.6), "", unreal.MaterialProperty.MP_METALLIC)
    mel.connect_material_property(node(window, unreal.MaterialExpressionConstant, -500, 50, r=0.2), "", unreal.MaterialProperty.MP_ROUGHNESS)
    lit = node(window, unreal.MaterialExpressionScalarParameter, -700, 200, parameter_name="Lit", default_value=0.0)
    warm = node(window, unreal.MaterialExpressionMultiply, -400, 200)
    link(constant3(window, (0.89 * 4.0, 0.57 * 4.0, 0.21 * 4.0), -700, 300), warm, "A")
    link(lit, warm, "B")
    mel.connect_material_property(warm, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(window)
    eal.save_loaded_asset(window)
    NIGHT["window"] = window

    # The stars: a post-process material the game adds to the look on a clear night. A sky dome (an Is Sky mesh drawing the
    # atmosphere, the moon's disc and the stars) was tried first and never showed over the sky: the atmosphere drew its
    # sky over the dome's pixels, and a plain dome pushed out past the land was not drawn beyond 15 to 30 km. StarGain 10
    # (2.5 magnitudes over the catalogue): at the night's exposure, set for the lamps, the true stars showed a handful of
    # dots where the Godot version's night photo shows a field of them.
    sky = asset_tools.create_asset("M_NightStars", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    sky.set_editor_property("material_domain", unreal.MaterialDomain.MD_POST_PROCESS)
    sky.set_editor_property("blendable_location", unreal.BlendableLocation.BL_SCENE_COLOR_BEFORE_BLOOM)
    scene = node(sky, unreal.MaterialExpressionSceneTexture, -1100, -200, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    depth = node(sky, unreal.MaterialExpressionSceneTexture, -1100, -50, scene_texture_id=unreal.SceneTextureId.PPI_SCENE_DEPTH)
    stars = custom_node(sky, STARS_HLSL, [("ToCamera", node(sky, unreal.MaterialExpressionCameraVectorWS, -1100, 100)),
                                          ("TanHalf", node(sky, unreal.MaterialExpressionViewProperty, -1100, 200, property=unreal.MaterialExposedViewProperty.MEVP_TAN_HALF_FIELD_OF_VIEW)),
                                          ("ViewSize", node(sky, unreal.MaterialExpressionViewProperty, -1100, 300, property=unreal.MaterialExposedViewProperty.MEVP_VIEW_SIZE)),
                                          ("Gain", node(sky, unreal.MaterialExpressionScalarParameter, -1100, 400, parameter_name="StarGain", default_value=10.0)),
                                          ("SkyLimit", node(sky, unreal.MaterialExpressionScalarParameter, -1100, 500, parameter_name="SkyLimit", default_value=0.02)),
                                          ("Scene", scene, "Color"), ("Depth", depth, "Color"),
                                          ("Exposure", node(sky, unreal.MaterialExpressionEyeAdaptation, -1100, 600))],
                        -700, 100, description="GrudgeLap stars")
    mel.connect_material_property(stars, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(sky)
    eal.save_loaded_asset(sky)
    NIGHT["sky"] = sky
    log(f"night assets made: MPC_Night, IES_LowBeam ({peak:.0f} cd peak), M_LampGlow, M_Reflector, M_RoadPaint, M_TrainWindow, M_NightStars")


def glass_outside_material():
    """M_GlassOutside (0.98): what the drops on the glass show (GLASS_OUTSIDE_HLSL). The game hangs it on the camera beside M_Windscreen (AGlpGame::SyncWindscreen), always the two together: this one
    is drawn first (its priority) and writes no picture but a texture a thirty-second as large each way, GlpOutside, which M_Windscreen reads."""
    path = f"{GAME}/Materials/M_GlassOutside"
    outside = eal.load_asset(path) if eal.does_asset_exist(path) else \
        asset_tools.create_asset("M_GlassOutside", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    mel.delete_all_material_expressions(outside)
    outside.set_editor_property("material_domain", unreal.MaterialDomain.MD_POST_PROCESS)
    outside.set_editor_property("blendable_location", unreal.BlendableLocation.BL_SCENE_COLOR_BEFORE_BLOOM)
    outside.set_editor_property("blendable_priority", -10)
    outside.set_editor_property("blendable_output_alpha", True)
    outside.set_editor_property("user_scene_texture", "GlpOutside")
    outside.set_editor_property("user_texture_divisor", unreal.IntPoint(32, 32))
    inputs = [("Scene", node(outside, unreal.MaterialExpressionSceneTexture, -1100, -400, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0), "Color"),
              ("StencilOfPanes", node(outside, unreal.MaterialExpressionSceneTexture, -1100, -250, scene_texture_id=unreal.SceneTextureId.PPI_CUSTOM_STENCIL), "Color"),
              ("DepthOfPanes", node(outside, unreal.MaterialExpressionSceneTexture, -1100, -700, scene_texture_id=unreal.SceneTextureId.PPI_CUSTOM_DEPTH), "Color"),
              ("DepthOfScene", node(outside, unreal.MaterialExpressionSceneTexture, -1100, -550, scene_texture_id=unreal.SceneTextureId.PPI_SCENE_DEPTH), "Color"),
              ("TanHalf", node(outside, unreal.MaterialExpressionViewProperty, -1100, -100, property=unreal.MaterialExposedViewProperty.MEVP_TAN_HALF_FIELD_OF_VIEW)),
              ("Exposure", node(outside, unreal.MaterialExpressionEyeAdaptation, -1100, 0))]
    weather = WEATHER.get("collection") or eal.load_asset(f"{GAME}/Materials/MPC_Weather")
    inputs += [(name, node(outside, unreal.MaterialExpressionCollectionParameter, -1100, y, collection=weather, parameter_name=name)) for name, y in (("Wetness", 100), ("Rain", 200))]
    small = custom_node(outside, GLASS_OUTSIDE_HLSL, inputs, -600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4, description="GrudgeLap outside the glass")
    for y, kept, target in ((-60, "rgb", unreal.MaterialProperty.MP_EMISSIVE_COLOR), (60, "a", unreal.MaterialProperty.MP_OPACITY)):
        mask = node(outside, unreal.MaterialExpressionComponentMask, -300, y, **{channel: channel in kept for channel in "rgba"})
        link(small, mask)
        mel.connect_material_property(mask, "", target)
    mel.recompile_material(outside)
    eal.save_loaded_asset(outside)
    return outside


def windscreen_material():
    """M_Windscreen (0.80): what the weather puts on the glass before the driver (WINDSCREEN_HLSL), a post-process
    material the game hangs on the player's own camera in the seat's view (AGlpGame::SyncWindscreen) and feeds every
    frame: the weather (rain, wet, the share of places that hold a drop, the wipers on), the wipers' clock (the time
    into the period, a sweep's length, the period, the car's speed in m/s), the light (the sun's haze, the drops' glint,
    the film's strength, the drops' lens), the sun and the car's axes in the camera's frame (x right, y up, z ahead),
    the windscreen's lower edge there (Anchor, cm) and the pane's rise with the checks (Glasshouse: the cosine and sine
    of the windscreen's rise, nothing, a check to draw), and the car's own wipers (BladeLeft, BladeRight: the pivot on the
    pane, the reach, metres, and the angle they sweep up to; no reach, no wiper). Before the bloom and after the upscaler and the motion blur: the drops
    stay sharp while the road behind them streams by, and the sun's haze blooms. The custom depth and its stencil, which
    say where the glass is, and the scene's depth, which says how much room there is behind it, are read in the code at
    places of its own choosing; their nodes only let the material have them. M_Pane, which the panes wear to be written
    there, is made here too."""
    # What the unseen copies of the player's panes wear in the custom depth pass (FGlpCarView::MarkGlass): opaque, since
    # that pass leaves a translucent glass out, and two-sided, since a pane is seen from its inner side. Never seen itself.
    path = f"{GAME}/Materials/M_Pane"
    pane = eal.load_asset(path) if eal.does_asset_exist(path) else \
        asset_tools.create_asset("M_Pane", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    mel.delete_all_material_expressions(pane)
    pane.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    pane.set_editor_property("two_sided", True)
    mel.connect_material_property(constant3(pane, (0.0, 0.0, 0.0), -300, 0), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(pane)
    eal.save_loaded_asset(pane)
    NIGHT["pane"] = pane
    path = f"{GAME}/Materials/M_Windscreen"
    glass = eal.load_asset(path) if eal.does_asset_exist(path) else \
        asset_tools.create_asset("M_Windscreen", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    mel.delete_all_material_expressions(glass)
    glass.set_editor_property("material_domain", unreal.MaterialDomain.MD_POST_PROCESS)
    glass.set_editor_property("blendable_location", unreal.BlendableLocation.BL_SCENE_COLOR_BEFORE_BLOOM)
    texture = lambda which, y: node(glass, unreal.MaterialExpressionSceneTexture, -1100, y, scene_texture_id=which)
    inputs = [("Scene", texture(unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0, -850), "Color"),
              ("DepthOfScene", texture(unreal.SceneTextureId.PPI_SCENE_DEPTH, -700), "Color"),
              ("DepthOfPanes", texture(unreal.SceneTextureId.PPI_CUSTOM_DEPTH, -550), "Color"),
              ("StencilOfPanes", texture(unreal.SceneTextureId.PPI_CUSTOM_STENCIL, -400), "Color"),
              ("ViewOutside", node(glass, unreal.MaterialExpressionUserSceneTexture, -1100, -1000, user_scene_texture="GlpOutside", filtered=True, clamped=True), "Color"),
              ("TanHalf", node(glass, unreal.MaterialExpressionViewProperty, -1100, -250, property=unreal.MaterialExposedViewProperty.MEVP_TAN_HALF_FIELD_OF_VIEW)),
              ("Exposure", node(glass, unreal.MaterialExpressionEyeAdaptation, -1100, -150))]
    # The values a still picture of the level shows before the game sets its own: a dry glass under no sun.
    defaults = (("Weather", (0.0, 0.0, 0.85, 0.0)), ("Wiper", (0.0, 1.1, 1.1, 0.0)), ("Light", (0.0, 1.0, 0.55, 2.2)),
                ("SunView", (0.0, 0.0, 1.0, 0.0)), ("CarRight", (1.0, 0.0, 0.0, 0.0)), ("CarBack", (0.0, 0.0, -1.0, 0.0)),
                ("CarUp", (0.0, 1.0, 0.0, 0.0)), ("Anchor", (38.0, -30.0, 90.0, 0.0)), ("BladeLeft", (-0.50, -0.04, 0.62, 1.62)),
                ("BladeRight", (0.07, -0.04, 0.55, 1.62)), ("BladeRests", (0.10, 0.10, 1.0, 1.0)), ("BladeShapes", (0.0, 0.0, 0.0, 0.0)),
                ("Glasshouse", (0.8776, 0.4794, 0.0, 0.0)))
    for index, (name, value) in enumerate(defaults):
        inputs.append((name, node(glass, unreal.MaterialExpressionVectorParameter, -1100, -50 + 100 * index, parameter_name=name,
                                  default_value=unreal.LinearColor(*value)), "RGBA"))
    picture = custom_node(glass, WINDSCREEN_HLSL, inputs, -600, 0, description="GrudgeLap windscreen")
    mel.connect_material_property(picture, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    # The game finds the drops' own picture through this one (AGlpGame::SyncWindscreen): a reference the level need not hold, and the cook follows it.
    beside = unreal.MaterialOverrideNanite()
    beside.set_editor_property("override_material_editor", glass_outside_material())
    glass.set_editor_property("nanite_override_material", beside)
    mel.recompile_material(glass)
    eal.save_loaded_asset(glass)
    NIGHT["windscreen"] = glass
    log("windscreen made: M_Windscreen, M_GlassOutside, M_Pane")
    return glass


def decal_material(name, texture, roughness, opacity):
    """A deferred decal of one wear sheet (make_decals.py): its colour laid over the road, its alpha the coverage."""
    path = f"{GAME}/Materials/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    material = asset_tools.create_asset(name, f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    material.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
    material.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    sample = mel.create_material_expression(material, unreal.MaterialExpressionTextureSample, -500, 0)
    sample.set_editor_property("texture", texture)
    sample.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    mel.connect_material_property(sample, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    coverage = mel.create_material_expression(material, unreal.MaterialExpressionMultiply, -250, 200)
    coverage.set_editor_property("const_b", opacity)
    mel.connect_material_expressions(sample, "A", coverage, "A")
    mel.connect_material_property(coverage, "", unreal.MaterialProperty.MP_OPACITY)
    rough = mel.create_material_expression(material, unreal.MaterialExpressionConstant, -250, 350)
    rough.set_editor_property("r", roughness)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


# Each kind of wear: its sheets, the chance per 8 m of road, the length and width ranges (metres), where it lies
# (anywhere across the road, in a wheel track, along a lane), its roughness and its coverage.
DECALS = {
    "patch": (("patch_1", "patch_2"), 0.07, (2.5, 5.5), (2.0, 4.5), "any", 0.85, 0.9),
    "crack": (("crack_1", "crack_2", "crack_3"), 0.24, (3.0, 6.5), (2.0, 4.0), "any", 0.72, 0.95),
    "oil": (("oil_1", "oil_2"), 0.10, (1.2, 2.4), (0.8, 1.6), "track", 0.35, 0.8),
    "skid": (("skid",), 0.05, (6.0, 11.0), (1.9, 2.3), "lane", 0.8, 0.75),
    "pothole": (("pothole",), 0.025, (0.8, 1.5), (0.8, 1.5), "track", 0.95, 1.0),
}


def road_decals(placements):
    """The wear of a used road, scattered along the exported centrelines (0.13): cracks, patches of other asphalt, oil in
    the wheel tracks, skid marks and the odd pothole, as deferred decals that project down onto the asphalt. None on
    the bridges, the ramps and the loop, which are structures, not earth roads."""
    roads = placements.get("roads", [])
    if not roads:
        log("no road centrelines in the export: no decals (export the world again with --export-world)")
        return
    materials = {}
    for kind, (stems, _, _, _, _, roughness, opacity) in DECALS.items():
        materials[kind] = [decal_material(f"M_Decal_{stem}", import_texture("Decals", stem, "colour", path=os.path.join(IMPORT, "Decals", f"{stem}.png")), roughness, opacity) for stem in stems]
    scatter_rng = random.Random(1989)
    count = 0
    for frame in roads:
        if frame["kind"] not in ("Straight", "Curve", "Hill", "Dip", "Spline", "BankedCurve"):
            continue
        half_width = frame["halfWidth"]
        tangent = frame["tangent"]
        # Right of the road in Godot axes: the tangent turned about +Y.
        right = [-tangent[2], 0.0, tangent[0]]
        length_right = math.sqrt(right[0] ** 2 + right[2] ** 2) or 1.0
        right = [right[0] / length_right, 0.0, right[2] / length_right]
        heading = direction(tangent)
        yaw = math.degrees(math.atan2(heading.y, heading.x))
        for kind, (stems, chance, length, width, where, _, _) in DECALS.items():
            if scatter_rng.random() > chance:
                continue
            if where == "any":
                lateral = scatter_rng.uniform(-half_width + 1.0, half_width - 1.0)
            elif where == "track":
                lateral = scatter_rng.choice((-1.0, 1.0)) * scatter_rng.uniform(0.25 * half_width, 0.75 * half_width) + scatter_rng.uniform(-0.3, 0.3)
            else:
                lateral = scatter_rng.choice((-1.0, 1.0)) * 0.5 * half_width + scatter_rng.uniform(-0.6, 0.6)
            spot = [frame["position"][i] + right[i] * lateral for i in range(3)]
            location = to_unreal(spot)
            location.z += 20.0
            size_along = scatter_rng.uniform(*length)
            size_across = scatter_rng.uniform(*width)
            turn = yaw + scatter_rng.uniform(-4.0, 4.0) if kind in ("skid", "crack", "oil") else yaw + scatter_rng.choice((0.0, 90.0)) + scatter_rng.uniform(-6.0, 6.0)
            actor = actor_sub.spawn_actor_from_class(unreal.DecalActor, location, unreal.Rotator(roll=0.0, pitch=-90.0, yaw=turn))
            decal = actor.get_component_by_class(unreal.DecalComponent)
            decal.set_decal_material(scatter_rng.choice(materials[kind]))
            # Half extents, centimetres: X the depth of the projection, Y across the road, Z along it.
            decal.set_editor_property("decal_size", unreal.Vector(80.0, size_across * 50.0, size_along * 50.0))
            decal.set_editor_property("sort_order", list(DECALS).index(kind))
            actor.set_actor_label(f"Decal-{kind}-{count}")
            actor.set_folder_path("GrudgeLap/Decals")
            count += 1
    log(f"{count} road decals scattered along {len(roads)} centreline frames")


def mirror_material():
    """Dark glass for the rear-view mirror. A polished-metal mirror filled with Lumen's reflections showed the red
    cabin shell behind the seats (the shell is single-sided from inside, the scene's surface cache is not); the game
    draws the view behind with a second camera, which a still render would need a planar reflection for."""
    mp = unreal.MaterialProperty
    return constant_material("M_Mirror", {mp.MP_BASE_COLOR: (0.02, 0.02, 0.022), mp.MP_METALLIC: 0.0, mp.MP_ROUGHNESS: 0.35})


def linear_vertex_colour(material, x, y):
    """The mesh's vertex colour as the linear value the glTF holds. Unreal stores vertex colours as sRGB-encoded
    bytes (StaticMeshBuilder: ToFColor(true)) and its Vertex Color node returns those bytes undecoded, which paled
    the car's red to pink and every prop colour with it; a 2.2 power undoes the encoding closely enough."""
    colour = mel.create_material_expression(material, unreal.MaterialExpressionVertexColor, x - 200, y)
    power = mel.create_material_expression(material, unreal.MaterialExpressionPower, x, y)
    power.set_editor_property("const_exponent", 2.2)
    mel.connect_material_expressions(colour, "", power, "Base")
    return power


def constant_material(name, inputs, setup=None):
    """A material of constants (and the vertex colour): inputs maps a material property, or an input name of a
    Make Material Attributes node ("ClearCoat": the clear-coat pins are hidden from scripting as properties), to a
    float, an RGB tuple, or "vertex" for the mesh's (linear) vertex colour."""
    material = blank_material(name)
    if setup:
        setup(material)
    attributes = None
    if any(isinstance(key, str) for key in inputs):
        material.set_editor_property("use_material_attributes", True)
        attributes = mel.create_material_expression(material, unreal.MaterialExpressionMakeMaterialAttributes, -150, 0)
        mel.connect_material_property(attributes, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    for y, (prop, value) in enumerate(inputs.items()):
        if value == "vertex":
            node = linear_vertex_colour(material, -300, y * 150)
        elif isinstance(value, tuple):
            node = mel.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -300, y * 150)
            node.set_editor_property("constant", unreal.LinearColor(*value, 1.0))
        else:
            node = mel.create_material_expression(material, unreal.MaterialExpressionConstant, -300, y * 150)
            node.set_editor_property("r", value)
        if attributes is not None:
            mel.connect_material_expressions(node, "", attributes, prop)
        else:
            mel.connect_material_property(node, "", prop)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


def descendants(actor):
    for child in actor.get_attached_actors():
        yield child
        yield from descendants(child)


def movable(actor):
    actor.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    for child in actor.get_attached_actors():
        movable(child)


def tag(actor, name):
    actor.set_editor_property("tags", list(actor.get_editor_property("tags")) + [unreal.Name(name)])


def car_parts(car):
    """The car's actors by label (the first of each name: "Wheel" also names the steering wheel's node)."""
    parts = {}
    for actor in descendants(car):
        parts.setdefault(actor.get_actor_label(), actor)
    return parts


def mirror_glass(car):
    """RearMirror's glass: a stalk, the housing and the glass are made in that order, and the export names them
    only by number; a prepared model's mirror (prepare_model_car.py) names its glass MirrorGlass."""
    parts = car_parts(car)
    if "MirrorGlass" in parts:
        return parts["MirrorGlass"]
    mirror = parts.get("RearMirror")
    if mirror is None:
        return None
    meshes = [a for a in mirror.get_attached_actors() if a.get_components_by_class(unreal.StaticMeshComponent)]
    number = lambda a: int(a.get_actor_label().rsplit("_", 1)[-1]) if a.get_actor_label().rsplit("_", 1)[-1].isdigit() else -1
    return max(meshes, key=number) if meshes else None


def tag_cowl(parts):
    """Tags a car's Cowl (GLP.Cowl) among its parts; None when the car has none."""
    cowl = next((a for a in parts if a.get_actor_label() == "Cowl" or a.get_actor_label().startswith("Cowl_")), None)
    if cowl is not None:
        tag(cowl, "GLP.Cowl")
    return cowl


def rig_car(car, root_tag):
    """Tags what the GrudgeLapUE module's game (AGlpGame, FGlpCarView) moves in one car and makes it movable: the
    root (root_tag: GLP.Car for the first catalogue car, GLP.Car1 for the second), the wheel pivots (GLP.Wheel0..3,
    the simulation's order: front left, front right, rear left, rear right) and their rolling parts
    (GLP.Spin0..3), the steering wheel (GLP.Steering), the exterior the traffic and ghost copies keep
    (GLP.Exterior), what only shows from outside (GLP.OutsideOnly), the binnacle face (GLP.Dials) and the mirror
    glass (GLP.MirrorGlass)."""
    movable(car)
    tag(car, root_tag)
    parts = list(descendants(car))
    wheels = 0
    for index in range(4):
        # A label the level already had gets a suffix (Wheel0_<hash>): match the name with or without it.
        wheel = next((a for a in parts if a.get_actor_label() == f"Wheel{index}" or a.get_actor_label().startswith(f"Wheel{index}_")), None)
        if wheel is None:
            continue
        tag(wheel, f"GLP.Wheel{index}")
        spinner = next((a for a in wheel.get_attached_actors() if a.get_actor_label().startswith("Spin")), None)
        if spinner is not None:
            tag(spinner, f"GLP.Spin{index}")
            wheels += 1
    # CarView.BuildInterior: the steering wheel turns in a node "Wheel" on the "Column".
    steering = next((a for a in parts if a.get_actor_label() == "Wheel" and a.get_attach_parent_actor() is not None
                     and a.get_attach_parent_actor().get_actor_label() == "Column"), None)
    if steering is None:
        # A prepared model's steering wheel (prepare_model_car.py): CarView turns Steering/Spin about its local y.
        steering = next((a for a in parts if a.get_actor_label().startswith("Spin") and a.get_attach_parent_actor() is not None
                         and a.get_attach_parent_actor().get_actor_label().startswith("Steering")), None)
    if steering is not None:
        tag(steering, "GLP.Steering")
    # A prepared model's driver's eye (0.74): the game's cockpit camera starts there instead of its table of eyes.
    eye = next((a for a in parts if a.get_actor_label() == "Eye"), None)
    if eye is not None:
        tag(eye, "GLP.Eye")
    # A prepared model's windscreen's lower edge (0.80, prepare_model_car.py's Cowl): the game lays the rain's drops
    # and the wipers on the glass from there (AGlpGame::SyncWindscreen).
    cowl = tag_cowl(parts)
    # ModelShell (0.13): a real car model's body in place of the lofted one (prepare_car_model.py), kept in the
    # driver's view too (its roof and pillars frame the windscreen). ModelBody (0.74): a prepared model's body with its
    # own cabin (prepare_model_car.py), which the seat sees as the car's inside.
    exterior = [a for a in parts if a.get_actor_label() in ("Shell", "Bonnet", "Glass", "Outside", "ModelShell", "ModelBody")]
    for actor in exterior:
        tag(actor, "GLP.Exterior")
        # CarView._outsideOnly: from the driver's seat only their shadows are drawn (the wheels are found by tag); a
        # model's body too, so the seat keeps the game's own cabin round it (its inner faces showed through, 0.13).
        if actor.get_actor_label() in ("Shell", "Outside", "ModelShell"):
            tag(actor, "GLP.OutsideOnly")
    dials = next((a for a in parts if a.get_actor_label() == "Dials" or a.get_actor_label().startswith("Dials_")), None)
    if dials is not None:
        tag(dials, "GLP.Dials")
    glass = mirror_glass(car)
    if glass is not None:
        tag(glass, "GLP.MirrorGlass")
    # The lamps' places (0.77, prepare_model_car.py lamp_sockets): the game hangs the beams and the glows there.
    lamps = 0
    for name in ("LampHeadL", "LampHeadR", "LampTailL", "LampTailR"):
        socket = next((a for a in parts if a.get_actor_label() == name or a.get_actor_label().startswith(f"{name}_")), None)
        if socket is not None:
            tag(socket, f"GLP.{name}")
            lamps += 1
    # The outside mirrors' glass (CarView: on the A-pillar of the early car, on the doors of the later one) is
    # named only by number; its polished-metal material gives it away. From the seat it shows the mirror's view.
    side = 0
    for actor in parts:
        if actor.get_actor_label().startswith("Mdl_"):
            continue   # a real car model's chrome is not a mirror (0.13)
        for component in actor.get_components_by_class(unreal.StaticMeshComponent):
            material = component.get_material(0)
            try:
                metallic = mel.get_material_instance_scalar_parameter_value(material, "MetallicFactor")
                roughness = mel.get_material_instance_scalar_parameter_value(material, "RoughnessFactor")
            except Exception:
                continue
            if actor != glass and metallic > 0.99 and roughness < 0.06:
                tag(actor, "GLP.SideMirror")
                side += 1
                break
    log(f"{root_tag} tagged: {wheels} wheels, steering {'found' if steering else 'missing'}, eye {'found' if eye else 'table'}, "
        f"cowl {'found' if cowl else 'missing'}, {len(exterior)} exterior "
        f"parts, dials {'found' if dials else 'missing'}, mirror glass {glass.get_actor_label() if glass else 'missing'}, "
        f"{side} side mirror(s), {lamps} lamp socket(s)")


def rig_world(actors):
    """Tags the train's cars (GLP.Train0..n: the locomotive, then Wagon1, Wagon2... as TrainView names them) and the
    signs and crossbucks the car can knock over (GLP.Prop), and makes them movable. The night's (0.77): each coach's band
    of windows (GLP.TrainWindows, M_TrainWindow: the child 3.04 m wide, 12.6 m long and 0.6 m tall the Godot version's
    TrainView makes) and the farms' yard-lamp poles (GLP.YardLamp: the export keeps the poles, YardLamp to YardLamp7,
    and the game hangs the sodium lamps on them)."""
    train = actors.get("Train")
    cars = windows = 0
    if train is not None:
        movable(train)
        labels = {a.get_actor_label(): a for a in descendants(train)}
        # Every car the game exported, however many the train has (six since 0.8): a car left untagged is never
        # hidden or moved and stood where the export left it, across the road in front of the start gantry.
        index = 0
        while True:
            wagon = labels.get("Locomotive" if index == 0 else f"Wagon{index}")
            if wagon is None:
                break
            tag(wagon, f"GLP.Train{index}")
            cars += 1
            if index > 0:
                for child in wagon.get_attached_actors():
                    origin, extent = child.get_actor_bounds(False)
                    if abs(extent.x - 152.0) < 6.0 and abs(extent.y - 630.0) < 6.0 and abs(extent.z - 30.0) < 6.0:
                        tag(child, "GLP.TrainWindows")
                        for component in child.get_components_by_class(unreal.StaticMeshComponent):
                            for slot in range(component.get_num_materials()):
                                component.set_material(slot, NIGHT["window"])
                        windows += 1
            index += 1
    props = yards = 0
    for label, actor in actors.items():
        if label.startswith("Sign-") or label.startswith("Crossbuck-"):
            movable(actor)
            tag(actor, "GLP.Prop")
            props += 1
    for actor in actor_sub.get_all_level_actors():
        if actor.get_actor_label().startswith("YardLamp"):
            tag(actor, "GLP.YardLamp")
            yards += 1
    log(f"world tagged: {cars} train cars ({windows} with lit windows), {props} signs, {yards} yard lamps")


def import_car(name):
    """A further catalogue car from Import/car_<name>.glb (extract_car.py takes it out of the game's export with
    --car=<name>), imported into /Game/Cars/<name> at the start beside the first car and hidden until the title
    screen chooses it. Returns its root actor, or None without the file."""
    path = os.path.join(IMPORT, f"car_{name}.glb")
    if not os.path.exists(path):
        log(f"no {path}: only the first car")
        return None
    before = set(a.get_path_name() for a in actor_sub.get_all_level_actors())
    source = unreal.InterchangeManager.create_source_data(path)
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.override_pipelines = [
        pipeline("/Interchange/Pipelines/DefaultGLTFSceneAssetsPipeline", "TrackAssets", {"collision": False}),
        GLTF_MATERIALS,
        unreal.SoftObjectPath("/Interchange/Pipelines/DefaultSceneLevelPipeline.DefaultSceneLevelPipeline"),
    ]
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    manager.import_scene(f"/Game/Cars/{name}/", source, params)
    manager.wait_until_all_tasks_done(False)
    added = [a for a in actor_sub.get_all_level_actors() if a.get_path_name() not in before]
    # The import hangs the file's nodes under an actor named after the file; the car is the node below it.
    root = next((a for a in added if a.get_actor_label().startswith("PlayerCar")), None)
    if root is None:
        log(f"car {name}: no PlayerCar among {len(added)} imported actors")
        return None
    root.set_actor_label(f"PlayerCar_{name}")
    for actor in [root] + list(descendants(root)):
        actor.set_actor_hidden_in_game(True)
    log(f"car {name} imported: {len(added)} actors")
    return root


def place_game(car, materials, inside_glass=None):
    """Places the game (AGlpGame) with the materials it sets at run time. Without the compiled module
    (Source/GrudgeLapUE) the level still builds, only without the game."""
    game_class = unreal.load_class(None, "/Script/GrudgeLapUE.GlpGame")
    if game_class is None:
        log("GrudgeLapUE module not compiled: no game placed")
        return
    game = actor_sub.spawn_actor_from_class(game_class, car.get_actor_location())
    game.set_actor_label("GrudgeLapGame")
    game.set_folder_path("GrudgeLap")
    for prop, name in (("ghost_material", "M_Ghost"), ("instruments_material", "M_Instruments"), ("mirror_material", "M_MirrorView")):
        game.set_editor_property(prop, materials[name])
    game.set_editor_property("skid_material", skid_material())
    game.set_editor_property("puff_material", puff_material())
    # The rain sheet (weather_assets) by a soft reference, so the package cooks it.
    game.set_editor_property("rain_material", eal.load_asset(f"{GAME}/Materials/M_Rain"))
    # The night's lamps (0.77, night_assets): their glow and the low beam's profile, by soft references for the same reason.
    try:
        game.set_editor_property("lamp_glow_material", NIGHT["glow"])
        game.set_editor_property("low_beam_profile", NIGHT["profile"])
        game.set_editor_property("night_sky_material", NIGHT["sky"])
    except Exception as error:  # a module built before 0.77 has not the properties: the level builds, the night has no lamps
        log(f"game: no lamp properties ({error}); build the module first")
    # The windows' glass from the driver's seat (0.78, inside_glass_material), by a soft reference too.
    try:
        game.set_editor_property("inside_glass_material", inside_glass)
    except Exception as error:  # a module built before 0.78: the seat keeps the level's glass
        log(f"game: no inside glass property ({error}); build the module first")
    # The glass's picture from the seat and what the panes wear to be found by it (0.80, windscreen_material), by soft
    # references too.
    try:
        game.set_editor_property("windscreen_material", NIGHT["windscreen"])
        game.set_editor_property("glass_pane_material", NIGHT["pane"])
    except Exception as error:  # a module built before 0.80: the glass stays clear
        log(f"game: no windscreen property ({error}); build the module first")
    log("game placed")


def blank_material(name):
    """The level's material of that name, new or emptied: world/dress.py's step paint makes the paints again in a level that stands, and an asset cannot be deleted and
    made again under one name in one session."""
    path = f"{GAME}/Materials/{name}"
    if not eal.does_asset_exist(path):
        return asset_tools.create_asset(name, f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    material = eal.load_asset(path)
    for _ in range(12):   # one call leaves some of the nodes behind
        mel.delete_all_material_expressions(material)
        if mel.get_num_material_expressions(material) == 0:
            return material
    raise RuntimeError(f"the material {path} could not be emptied")


def paint_material():
    """The car paint: a clear-coated metallic over the colour Godot wrote into the vertex colours, (0.757, 0.027,
    0.047) on the paint and a dark grey on the seams and trim. The vector parameter Paint replaces the red and
    leaves the trim, so the traffic copies (FGlpCarView::Clone) wear the original drones' colours on the same
    material; its default is the red itself, so the player's car is unchanged."""
    material = blank_material("M_CarPaint")
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_FROM_MATERIAL_EXPRESSION)
    material.set_editor_property("use_material_attributes", True)
    attributes = mel.create_material_expression(material, unreal.MaterialExpressionMakeMaterialAttributes, 0, 0)
    mel.connect_material_property(attributes, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    vertex = linear_vertex_colour(material, -1000, 0)

    def channel(name, y):
        mask = mel.create_material_expression(material, unreal.MaterialExpressionComponentMask, -800, y)
        for c in "rgba":
            mask.set_editor_property(c, c == name)
        mel.connect_material_expressions(vertex, "", mask, "")
        return mask

    # Red minus green: 0.73 on the paint, 0 on the grey trim; scaled and clamped, the share of paint.
    difference = mel.create_material_expression(material, unreal.MaterialExpressionSubtract, -650, 0)
    mel.connect_material_expressions(channel("r", -80), "", difference, "A")
    mel.connect_material_expressions(channel("g", 80), "", difference, "B")
    scaled = mel.create_material_expression(material, unreal.MaterialExpressionMultiply, -500, 0)
    scaled.set_editor_property("const_b", 1.0 / 0.7)
    mel.connect_material_expressions(difference, "", scaled, "A")
    share = mel.create_material_expression(material, unreal.MaterialExpressionSaturate, -380, 0)
    mel.connect_material_expressions(scaled, "", share, "")
    paint = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -500, 200)
    paint.set_editor_property("parameter_name", "Paint")
    paint.set_editor_property("default_value", unreal.LinearColor(0.757, 0.027, 0.047, 1.0))
    colour = mel.create_material_expression(material, unreal.MaterialExpressionLinearInterpolate, -250, 0)
    mel.connect_material_expressions(vertex, "", colour, "A")
    mel.connect_material_expressions(paint, "", colour, "B")
    mel.connect_material_expressions(share, "", colour, "Alpha")
    paint_finish(material, attributes, colour, share)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


def paint_finish(material, attributes, colour, share=None):
    """The clear-coated paint's finish, and its dark lining.

    The finish (0.79, the showroom's paints): the base coat's Metallic and Roughness are parameters, at the values every
    paint had until then (0.35 and 0.38), so a car in its own colour is drawn as it was; a paint chosen in the showroom
    sets them (GlpPaint: a solid 0.05 and 0.38, a metallic 0.6 and 0.3, a pearl 0.3 and 0.32). A pearl's flop (Pearl
    above 0) turns the colour towards PearlTint where a panel is seen edge-on, as the Godot game's paint shader does:
    the share of the tint is Pearl x 0.55 x (1 - |normal . view|) cubed, so a panel seen at 60 degrees keeps nearly all
    its own colour and only the turning edges take the tint. The absolute value because some models have panels wound
    the wrong way, and the engine's two-sided sign never came out on the body's Nanite mesh (see below). share, when
    given (a paint in a texture atlas), is the paint's weight at the pixel: the lamps, badges and trim of the atlas keep
    the finish they had.

    The lining. The models draw their panels from both faces and few have a
    headlining, so from the seat the roof's underside and the pillars' inner faces showed in the body's colour; the
    Godot game's ModelPaint draws a back face inside the cabin as a matt, near-black lining. The cabin is a box in the
    car's own frame (CabinMin..CabinMax, centimetres, set per car from its eye: CarView.SetPaintCabin's box).

    0.78, the rule as it stands. 0.75 took the engine's two-sided sign for the back face, and on the body's Nanite mesh
    that never came out as one: the lining did not show at all, and from the seat the windscreen stood in a frame of
    bright orange, red or blue (found with GLP_DEBUG_LINING). The side of a face is no longer asked for:
    - From the seat (the camera inside the box) every painted face in the box and above the windscreen's lower edge
      (CabinMin's fourth value, Scripts/prepare_model_car.py's Cowl) is lining: the pillars, the roof, the header and
      the door frames, whichever skin of them the model drew. So is one under that edge that lies behind it (CabinMax's
      fourth value) and more than 50 cm from the middle line: the doors' inner faces, which begin a metre ahead of the
      eye (0.92: from the box's own front on, the bonnet's rear edge was dark at its two ends). The bonnet, the scuttle and the
      wings, which the seat sees through the glass, lie under that edge and ahead of it and stay paint; the mirrors'
      housings stand outside the box (CABIN_HALF where a car's do not).
    - From outside, a face in the box that looks into the cabin is lining: one whose normal points to a point low
      between the seats (30 cm behind the eye and 60 cm under it), or which looks at the eye from within 75 cm of it.
      That is the inner skin of the roof and the pillars and the door tops seen through the windows; the outer skins
      look away and stay paint. So does (0.90) a flank seen from its own side, whichever way its normals point: the
      Renault 12's front doors are modelled inside out, and stood black in the blue body."""
    position = mel.create_material_expression(material, unreal.MaterialExpressionWorldPosition, -1100, 450)
    local = mel.create_material_expression(material, unreal.MaterialExpressionTransformPosition, -900, 450)
    local.set_editor_property("transform_source_type", unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    local.set_editor_property("transform_type", unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    mel.connect_material_expressions(position, "", local, "")
    camera = mel.create_material_expression(material, unreal.MaterialExpressionTransformPosition, -900, 550)
    camera.set_editor_property("transform_source_type", unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    camera.set_editor_property("transform_type", unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    mel.connect_material_expressions(mel.create_material_expression(material, unreal.MaterialExpressionCameraPositionWS, -1100, 550), "", camera, "")
    facing = mel.create_material_expression(material, unreal.MaterialExpressionTransform, -900, 850)
    facing.set_editor_property("transform_source_type", unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD)
    facing.set_editor_property("transform_type", unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
    mel.connect_material_expressions(mel.create_material_expression(material, unreal.MaterialExpressionVertexNormalWS, -1100, 850), "", facing, "")
    low = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -900, 650)
    low.set_editor_property("parameter_name", "CabinMin")
    low.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 0.0))
    high = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -900, 750)
    high.set_editor_property("parameter_name", "CabinMax")
    high.set_editor_property("default_value", unreal.LinearColor(-1.0, -1.0, -1.0, 0.0))
    # The box is (eye - 110, eye + 75) along the car and (eye - 55, eye + 60) upright (dress_prepared_model): the point
    # between the seats is 140 cm behind its front and 5 cm under its floor, the eye 110 cm behind its front, 55 cm over
    # its floor and 35 cm left of the middle (every car here is left-hand drive).
    rule = ("float3 Seats = float3(0.0, Low.y + 140.0, Low.z - 5.0);\n"
            "float3 ToEye = float3(-35.0, Low.y + 110.0, Low.z + 55.0) - Local;\n"
            "bool inside = all(Local > Low.xyz) && all(Local < High.xyz);\n"
            "bool seated = all(Camera > Low.xyz) && all(Camera < High.xyz);\n"
            "bool above = Local.z > Sill || (Local.y > max(Cowl, Low.y + 10.0) && abs(Local.x) > 50.0);\n"
            "bool looks = (dot(ToEye, ToEye) < 5625.0 && dot(Normal, ToEye) > 0.0) || dot(Normal, Seats - Local) > 0.0;\n"
            "bool flank = abs(Local.x) > 55.0 && Camera.x * Local.x > 0.0 && abs(Camera.x) > abs(Local.x);\n")
    custom = mel.create_material_expression(material, unreal.MaterialExpressionCustom, -650, 600)
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    custom.set_editor_property("description", "GrudgeLap lining")
    custom.set_editor_property("code", rule + "return (inside && (seated ? above : looks && !flank)) ? 1.0 : 0.0;")
    inputs = []
    for name in ("Local", "Camera", "Low", "High", "Normal", "Sill", "Cowl"):
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        inputs.append(entry)
    custom.set_editor_property("inputs", inputs)
    wires = ((local, "", "Local"), (camera, "", "Camera"), (low, "", "Low"), (high, "", "High"), (facing, "", "Normal"), (low, "A", "Sill"),
             (high, "A", "Cowl"))
    for node, output, pin in wires:
        mel.connect_material_expressions(node, output, custom, pin)
    lining = mel.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -650, 300)
    lining.set_editor_property("constant", unreal.LinearColor(0.045, 0.045, 0.05, 1.0))
    # The pearl's flop (0.79).
    pearl = mel.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -900, 1150)
    pearl.set_editor_property("parameter_name", "Pearl")
    pearl.set_editor_property("default_value", 0.0)
    tint = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -900, 1250)
    tint.set_editor_property("parameter_name", "PearlTint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    flop = mel.create_material_expression(material, unreal.MaterialExpressionCustom, -650, 1150)
    flop.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    flop.set_editor_property("description", "GrudgeLap pearl flop")
    flop.set_editor_property("code", "float edge = 1.0 - abs(dot(normalize(Normal), normalize(View)));\n"
                                     "return saturate(Pearl * 0.55 * edge * edge * edge * Share);")
    flop_inputs = []
    for name in ("Normal", "View", "Pearl", "Share"):
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        flop_inputs.append(entry)
    flop.set_editor_property("inputs", flop_inputs)
    whole = share
    if whole is None:
        whole = mel.create_material_expression(material, unreal.MaterialExpressionConstant, -900, 1400)
        whole.set_editor_property("r", 1.0)
    mel.connect_material_expressions(mel.create_material_expression(material, unreal.MaterialExpressionVertexNormalWS, -1100, 1150), "", flop, "Normal")
    mel.connect_material_expressions(mel.create_material_expression(material, unreal.MaterialExpressionCameraVectorWS, -1100, 1250), "", flop, "View")
    mel.connect_material_expressions(pearl, "", flop, "Pearl")
    mel.connect_material_expressions(whole, "", flop, "Share")
    flopped = mel.create_material_expression(material, unreal.MaterialExpressionLinearInterpolate, -450, 1150)
    mel.connect_material_expressions(colour, "", flopped, "A")
    mel.connect_material_expressions(tint, "", flopped, "B")
    mel.connect_material_expressions(flop, "", flopped, "Alpha")
    colour = flopped
    # The base coat's finish: parameters, a solid paint's unless the car's own instance or the showroom's paint says otherwise (0.90: real paints' values).
    finish = {}
    for y, (name, default) in enumerate((("Metallic", 0.0), ("Roughness", 0.5))):
        parameter = mel.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -900, 1500 + y * 100)
        parameter.set_editor_property("parameter_name", name)
        parameter.set_editor_property("default_value", default)
        finish[name] = parameter
        if share is not None:
            own = mel.create_material_expression(material, unreal.MaterialExpressionLinearInterpolate, -650, 1500 + y * 100)
            own.set_editor_property("const_a", default)
            mel.connect_material_expressions(parameter, "", own, "B")
            mel.connect_material_expressions(share, "", own, "Alpha")
            finish[name] = own
    mix = mel.create_material_expression(material, unreal.MaterialExpressionLinearInterpolate, -300, 0)
    mel.connect_material_expressions(colour, "", mix, "A")
    mel.connect_material_expressions(lining, "", mix, "B")
    mel.connect_material_expressions(custom, "", mix, "Alpha")
    if os.environ.get("GLP_DEBUG_LINING"):
        # A diagnosis aid: every painted face in the colours of what the rule sees of it: red from the seat and above the
        # windscreen's lower edge, green in the cabin's box, blue a face that looks into the cabin.
        debug = mel.create_material_expression(material, unreal.MaterialExpressionCustom, -650, 1000)
        debug.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        debug.set_editor_property("description", "GrudgeLap lining debug")
        debug.set_editor_property("code", rule + "return float3(seated && above ? 1.0 : 0.0, inside ? 1.0 : 0.0, looks ? 1.0 : 0.0);")
        debug.set_editor_property("inputs", inputs)
        for node, output, pin in wires:
            mel.connect_material_expressions(node, output, debug, pin)
        mel.connect_material_expressions(debug, "", attributes, "BaseColor")
    coat = one_skin(material, clear_coat(material, local, camera, facing, mix, custom, finish, whole))
    for pin, (source, output) in coat.items():
        if pin != "BaseColor" or not os.environ.get("GLP_DEBUG_LINING"):
            mel.connect_material_expressions(source, output, attributes, pin)


def number_map(folder, stem, path):
    """A picture that holds numbers, not colours: no sRGB curve, and blocks that keep the channels apart."""
    texture = import_texture(folder, stem, "numbers", path)
    if texture.get_editor_property("srgb") or texture.get_editor_property("compression_settings") != unreal.TextureCompressionSettings.TC_BC7:
        texture.set_editor_property("srgb", False)
        texture.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)
        eal.save_loaded_asset(texture)
    return texture


CLEAR_COAT_HLSL = """// A car's outer skin: the paint under its clear coat, whose spray left waves (slopes of half a degree, stored 20 times steeper), and the road's dust on its lower parts.
float3 n = normalize(Normal);
float metres = length(Camera - Local) * 0.01;
// Near, the waves bend what the coat mirrors; from ten metres they are finer than a pixel and only soften it. So they do at a flat look from the seat. There it is the roughness that counts: under 0.05
// Lumen takes a coat for a mirror, gives each pixel its own one ray, mixes in no neighbour's and hardly any earlier picture's (LumenReflectionResolve.usf). The front wing, a metre and more off at some
// ten degrees, showed the rays' own coarse pixels as teeth between the mirrored sky and land wherever the car moved. Not from outside, where roofs and decks keep their waves.
float distant = saturate((metres - 2.5) / 7.0);
float away = max(distant, (1.0 - smoothstep(0.10, 0.35, abs(dot(n, normalize(Camera - Local))))) * (1.0 - smoothstep(2.2, 3.5, metres)));
float3 weight = n * n;
weight *= weight;
weight /= weight.x + weight.y + weight.z;
float2 side = abs(n.x) > abs(n.y) ? Local.yz : Local.xz;
float3 slope = 0.0;
float2 film = float2(0.5, 0.0);
float beaded = 0.5;      // how much of the wet sheet stands in beads
#if !RAYHITGROUPSHADER
float2 a = Local.yz / 30.0, b = Local.xz / 30.0, c = Local.xy / 30.0;
float2 wa = Peel.SampleGrad(PeelSampler, a, ddx(a), ddy(a)).rg * 2.0 - 1.0;
float2 wb = Peel.SampleGrad(PeelSampler, b, ddx(b), ddy(b)).rg * 2.0 - 1.0;
float2 wc = Peel.SampleGrad(PeelSampler, c, ddx(c), ddy(c)).rg * 2.0 - 1.0;
slope = weight.x * float3(0.0, wa) + weight.y * float3(wb.x, 0.0, wb.y) + weight.z * float3(wc, 0.0);
slope *= 0.05 * Waves * (1.0 - away) * (1.0 - Lined);
// Rain stands on the coat in beads; what they cover they round.
float2 ra = Local.yz / 20.0, rb = Local.xz / 20.0, rc = Local.xy / 20.0;
float2 rax = ddx(ra), ray = ddy(ra), rbx = ddx(rb), rby = ddy(rb), rcx = ddx(rc), rcy = ddy(rc);
[branch] if (Wet > 0.01 && Lined < 0.5)
{
    // Where the rain runs off (car_maps.py, run.png, a tile of 90 cm): down a panel that stands, towards the tail over one that lies. From three metres on that is all one sees of it (0.98; the beads are
    // finer than a pixel there, and with nothing but an even dullness in their place a car in the rain was a dry one): the sheet in beads is dull and as grey as what stands round it, tracks and
    // standing films mirror like new, and every drop on its way leans its own way.
    const float share = 20.0 / 90.0;
    bool aside = abs(n.x) > abs(n.y);
    float2 g = aside ? ra : rb, gx = aside ? rax : rbx, gy = aside ? ray : rby;
    float3 stands = Run.SampleGrad(RunSampler, float2(g.x, -g.y) * share, float2(gx.x, -gx.y) * share, float2(gy.x, -gy.y) * share).rgb;
    float3 level = Run.SampleGrad(RunSampler, rc * share + 0.37, rcx * share, rcy * share).rgb;
    float over = smoothstep(0.50, 0.80, abs(n.z));
    float2 ts = stands.rg - 0.502, tl = level.rg - 0.502;
    beaded = lerp(stands.b, level.b, over);
    slope += Wet * 1.2 * lerp(aside ? float3(0.0, ts.x, -ts.y) : float3(ts.x, 0.0, -ts.y), float3(tl, 0.0), over);
    float3 da = Beads.SampleGrad(BeadsSampler, ra, rax, ray).rgb, db = Beads.SampleGrad(BeadsSampler, rb, rbx, rby).rgb, dc = Beads.SampleGrad(BeadsSampler, rc, rcx, rcy).rgb;
    float2 sa = da.rg * 4.0 - 2.0, sb = db.rg * 4.0 - 2.0, sc = dc.rg * 4.0 - 2.0;
    slope += Wet * 0.55 * min(1.3 * beaded, 1.0) * (weight.x * float3(0.0, sa) + weight.y * float3(sb.x, 0.0, sb.y) + weight.z * float3(sc, 0.0));
}
side /= 160.0;
film = Film.SampleGrad(FilmSampler, side, ddx(side), ddy(side)).rg;
#endif
// The car's frame has its origin at the centre of gravity, 45 cm over the road. The dust reaches no higher than the sills (0.92; until then it lay over the lower 62 cm in a beige far
// lighter than the paint's own dark channels, and bleached a red car's flanks to pastel), a thin even veil with fine specks (0.93: in patches it looked like peeling lacquer).
// What has stood for months (Dust over 1; rural_parked.py goes to 30) has it up to the windows, thinning out upwards in the film's clouds, and on all that looks up. As thirty times the driven car's share it
// was full at once and ended in a ruled line, a car painted in two colours; with the film's own flakes along that edge it was a car whose paint peels (0.98).
float stood = saturate((Dust - 1.0) / 6.0), much = min(Dust, 1.0) + max(Dust - 1.0, 0.0) / (1.0 + 0.4 * max(Dust - 1.0, 0.0));
float cloud = 0.5;
#if !RAYHITGROUPSHADER
[branch] if (stood > 0.0) cloud = Film.SampleLevel(FilmSampler, side, 5.5).r;
#endif
float low = saturate(1.0 - (Local.z + 45.0 - 60.0 * stood * (cloud - 0.5)) / lerp(42.0, 115.0, stood));
float lies = much * (low * low * (0.75 + 0.35 * film.x) + 0.008 * film.x + (0.02 + 0.5 * low) * film.y + 0.10 * stood * saturate(n.z) * (0.5 + cloud));
lies = (1.0 - exp(-lies * (1.0 + 0.5 * lies))) * (1.0 - Lined);
lies *= 1.0 - 0.85 * Wet;      // washed down
// Black trim that belongs to a painted sheet (the 205's wheel arches): bare plastic, no lacquer. By the sheet's mask, not by the paint the player chose.
float bare = (1.0 - Share) * (1.0 - smoothstep(0.03, 0.09, max(Colour.r, max(Colour.g, Colour.b)))) * (1.0 - Lined);
Slope = slope;
Metallic = lerp(Metal * (1.0 - lies), 0.0, Lined);
Roughness = lerp(lerp(lerp(Rough, lerp(0.62, 0.30, Wet), bare), 0.85, lies), 0.9, Lined);
// Pigment lies in the same resin as the coat over it: a solid paint mirrors nothing of its own (flakes do, by Metallic). With the engine's usual 4 % the red was pink in the sun.
// Under a coat this number says how much less the skin mirrors (ONE_SKIN_HLSL): under dust, and under water that stands as a film.
Specular = max(max(0.35 * max(lies, Lined), 0.5 * bare), 0.2 * Wet * (1.0 - beaded) * (1.0 - Lined) * (1.0 - bare));
Coat = lerp((1.0 - 0.75 * lies) * (1.0 - bare), 0.0, Lined);
// The beads of a wet coat are drawn as such near by; where a pixel holds several of them it is their own slopes, every way at once, that dull it.
CoatRoughness = lerp(0.03, 0.10, away) + min(0.05 * Dust, 0.35) * film.x * (1.0 - Wet) + 0.35 * lies + 0.26 * Wet * beaded * saturate((metres - 0.8) / 2.2);
return lerp(Colour, float3(0.17, 0.155, 0.135), lies * 0.8);      // with more red in it than blue it turned blue paint violet (0.93)"""


def car_wet(material, x, y):
    """How wet a car is, 0 to 1: rained on, or only splashed on a wet road under a clear sky."""
    collection = WEATHER.get("collection") or eal.load_asset(f"{GAME}/Materials/MPC_Weather")
    rain, road = (node(material, unreal.MaterialExpressionCollectionParameter, x - 300, y + 100 * i, collection=collection, parameter_name=name) for i, name in enumerate(("Rain", "Wetness")))
    return custom_node(material, "return saturate(max(Rain, 0.35 * Road));", [("Rain", rain), ("Road", road)], x, y, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, description="GrudgeLap car wet")


def clear_coat(material, local, camera, facing, colour, lined, finish, share=None):
    """The outer skin's outputs (0.90; in the rain 0.91): pin of the material attributes -> (expression, output). local, camera, facing: the place, the eye and the normal in the car's own
    frame; lined: 1 where the cabin's lining is drawn in place of the paint; finish: the base coat's Metallic and Roughness; share: how much of the pixel is paint (None: all of it). The waves come as a slope in the car's frame
    and are turned into the surface's own, so that a panel drawn from its back keeps the engine's turned normal. Parameters: Waves (1: a series car's coat), Dust."""
    if share is None:
        share = node(material, unreal.MaterialExpressionConstant, -1100, 1700, r=1.0)
    picture = {}
    for i, stem in enumerate(("peel", "film", "beads", "run")):
        path = os.path.join(ROOT, "Import", "World", "Cars", f"{stem}.png")
        kind = unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR
        picture[stem] = node(material, unreal.MaterialExpressionTextureObject, -1100, 1800 + 200 * i, texture=number_map("Cars", stem, path), sampler_type=kind)
    inputs = {"Local": (local, ""), "Camera": (camera, ""), "Normal": (facing, ""), "Colour": (colour, ""), "Lined": (lined, ""), "Share": (share, ""), "Metal": (finish["Metallic"], ""),
              "Rough": (finish["Roughness"], ""), "Peel": (picture["peel"], ""), "Film": (picture["film"], ""), "Beads": (picture["beads"], ""), "Run": (picture["run"], ""), "Wet": (car_wet(material, -1100, 2600), ""),
              "Waves": (node(material, unreal.MaterialExpressionScalarParameter, -1100, 2200, parameter_name="Waves", default_value=1.0), ""),
              "Dust": (node(material, unreal.MaterialExpressionScalarParameter, -1100, 2300, parameter_name="Dust", default_value=0.35), "")}
    made = node(material, unreal.MaterialExpressionCustom, -500, 1900, code=CLEAR_COAT_HLSL, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="GrudgeLap clear coat")
    entries, further = [], []
    for name in inputs:
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        entries.append(entry)
    for name, kind in (("Slope", 3), ("Metallic", 1), ("Roughness", 1), ("Specular", 1), ("Coat", 1), ("CoatRoughness", 1)):
        output = unreal.CustomOutput()
        output.set_editor_property("output_name", name)
        output.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3 if kind == 3 else unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        further.append(output)
    made.set_editor_property("inputs", entries)
    made.set_editor_property("additional_outputs", further)
    for name, (source, output) in inputs.items():
        if not mel.connect_material_expressions(source, output, made, name):
            raise RuntimeError(f"clear coat: input {name} was not connected")
    turned = node(material, unreal.MaterialExpressionTransform, -250, 2100, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                  transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_TANGENT)
    mel.connect_material_expressions(made, "Slope", turned, "")
    normal = custom_node(material, "return normalize(float3(Turned.xy, 1.0));", [("Turned", turned, "")], -100, 2100, description="GrudgeLap coat normal")
    return {"BaseColor": (made, "return"), "Normal": (normal, ""), "Metallic": (made, "Metallic"), "Roughness": (made, "Roughness"), "Specular": (made, "Specular"), "ClearCoat": (made, "Coat"),
            "ClearCoatRoughness": (made, "CoatRoughness")}


ONE_SKIN_HLSL = """// The pigment of a solid paint lies in the resin whose surface is the coat: one smooth skin over a body that only scatters, which is the engine's default lit surface. Its clear coat is not that: where the
// coat is whole it sets the material's Specular aside (ClearCoatCommon.ush, RemapClearCoatDiffuseAndSpecularColor) and lets the paint UNDER the coat mirror 7.6 % of everything round it, at the paint's own
// roughness. That was two thirds of the even grey over a red car in the sun, which stood there coral (0.98). Flakes do mirror under the coat: a metallic and a pearl keep both lobes.
Flakes = Metal > 0.06 ? 1.0 : 0.0;
Roughness = lerp(lerp(Rough, CoatRough, Coat), Rough, Flakes);
// Water on the coat mirrors half as strongly as the coat does (its refraction is 1.33, that of the coat 1.5): under a film and in the tracks of the drops the colour stands darker and cleaner. Dust dulls it.
Specular = lerp(lerp(Shine, 0.5 - min(Shine, 0.2), Coat), Shine, Flakes);
return Base * lerp(1.0 - 0.08 * Coat, 1.0, Flakes);      // what the skin sends back does not reach the pigment, in and out again; the engine reckons it for its clear coat alone"""


def one_skin(material, pins):
    """clear_coat's outputs with the shading model that each pixel's paint asks for (ONE_SKIN_HLSL). The material's own shading model has to be MSM_FROM_MATERIAL_EXPRESSION."""
    names = {"Base": "BaseColor", "Metal": "Metallic", "Rough": "Roughness", "Shine": "Specular", "Coat": "ClearCoat", "CoatRough": "ClearCoatRoughness"}
    made = node(material, unreal.MaterialExpressionCustom, 900, 1900, code=ONE_SKIN_HLSL, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="GrudgeLap one skin")
    entries, further = [], []
    for name in names:
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        entries.append(entry)
    for name in ("Roughness", "Specular", "Flakes"):
        output = unreal.CustomOutput()
        output.set_editor_property("output_name", name)
        output.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        further.append(output)
    made.set_editor_property("inputs", entries)
    made.set_editor_property("additional_outputs", further)
    for name, pin in names.items():
        if not mel.connect_material_expressions(*pins[pin], made, name):
            raise RuntimeError(f"one skin: input {name} was not connected")
    lobes = node(material, unreal.MaterialExpressionIf, 1200, 2200, const_b=0.5)
    models = {name: node(material, unreal.MaterialExpressionShadingModel, 1000, 2300 + 100 * i, shading_model=model)
              for i, (name, model) in enumerate((("two", unreal.MaterialShadingModel.MSM_CLEAR_COAT), ("one", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)))}
    for source, output, pin in ((made, "Flakes", "A"), (models["two"], "", "A > B"), (models["one"], "", "A < B")):
        if not mel.connect_material_expressions(source, output, lobes, pin):
            raise RuntimeError(f"one skin: {pin} was not connected")
    return {**pins, "BaseColor": (made, "return"), "Roughness": (made, "Roughness"), "Specular": (made, "Specular"), "ShadingModel": (lobes, "")}


def paint_solid_material():
    """The paint of the parts Godot paints with a plain material instead of the vertex colour: the strakes, the
    intakes, the mirror housings (CarView's solidPaint, (0.54, 0.002, 0.004) linear). The same clear coat as
    M_CarPaint and the same Paint parameter, so the traffic copies are painted all over in their own colour."""
    material = blank_material("M_CarPaintSolid")
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_FROM_MATERIAL_EXPRESSION)
    # Both faces (0.74): the prepared models' panels are not all wound one way (the Renault 12's doors on mirrored nodes,
    # the Godot game draws its paint from both sides), and a one-sided paint left holes where a panel faced inwards.
    material.set_editor_property("two_sided", True)
    material.set_editor_property("use_material_attributes", True)
    attributes = mel.create_material_expression(material, unreal.MaterialExpressionMakeMaterialAttributes, 0, 0)
    mel.connect_material_property(attributes, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    paint = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -400, 0)
    paint.set_editor_property("parameter_name", "Paint")
    paint.set_editor_property("default_value", unreal.LinearColor(0.54, 0.0023, 0.0039, 1.0))
    paint_finish(material, attributes, paint)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


def paint_textured_material():
    """The paint of a prepared model whose paint is a texture (a livery or a colour atlas, 0.74): the texture times
    the Paint parameter under the same clear coat as M_CarPaintSolid, so the textured cars shine as the flat ones do.

    Another colour (0.79, the showroom's paints and the traffic's): Repainted 1 draws the car in Chosen. Three of the
    models carry their paint in a texture with other things on it (the 205's atlas with its lamps, badges and black
    trim, the Lada's with its baked shade and chrome, the Delta's white with the Martini lettering); the game's own
    preparation (tools/prepare_car_models.py paint_mask) made each a mask, which comes in with the model as its
    emissive texture: red the paint's weight at a texel, green the texel's lightness against the paint's own colour,
    halved. With it (Masked 1, set by dress_prepared_model) the colour is Chosen times that lightness where the mask
    says paint and the texture as it is elsewhere, as the Godot game's TexturePaint draws it: the panel lines, the grime
    and the lettering stay in any colour. Without one (the Golf's paint texture) the car is Chosen all over, as the
    Godot game draws such a paint. Until 0.78 the only other colour was a traffic copy's, the texture times it: a navy
    205 times beige was near black. The mask is read as the colour texture the importer made of it and turned back
    into its numbers here (the sRGB curve), so that no texture's settings have to be changed."""
    material = blank_material("M_CarPaintTextured")
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_FROM_MATERIAL_EXPRESSION)
    material.set_editor_property("two_sided", True)   # as M_CarPaintSolid
    material.set_editor_property("use_material_attributes", True)
    attributes = mel.create_material_expression(material, unreal.MaterialExpressionMakeMaterialAttributes, 0, 0)
    mel.connect_material_property(attributes, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    texture = mel.create_material_expression(material, unreal.MaterialExpressionTextureSampleParameter2D, -700, -100)
    texture.set_editor_property("parameter_name", "Texture")
    paint = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -700, 150)
    paint.set_editor_property("parameter_name", "Paint")
    paint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    factory = mel.create_material_expression(material, unreal.MaterialExpressionMultiply, -400, 0)
    mel.connect_material_expressions(texture, "RGB", factory, "A")
    mel.connect_material_expressions(paint, "", factory, "B")
    mask = mel.create_material_expression(material, unreal.MaterialExpressionTextureSampleParameter2D, -1000, -400)
    mask.set_editor_property("parameter_name", "Mask")
    chosen = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -1000, -650)
    chosen.set_editor_property("parameter_name", "Chosen")
    chosen.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    # The paint's own colour, which a texture has no one value for: the key its mask was made by (paint_key), kept on the
    # instance for the game to read (the showroom's ORIGINAL swatch, FGlpCarView::OwnColour). Black: not known. It goes
    # into the node below unused, so that the parameter is the material's.
    own = mel.create_material_expression(material, unreal.MaterialExpressionVectorParameter, -1000, -1100)
    own.set_editor_property("parameter_name", "Own")
    own.set_editor_property("default_value", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
    switches = {}
    for y, name in enumerate(("Repainted", "Masked")):
        switch = mel.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -1000, -850 - y * 100)
        switch.set_editor_property("parameter_name", name)
        switch.set_editor_property("default_value", 0.0)
        switches[name] = switch
    decode = ("float2 m = Mask.rg;\n"
              "m = float2(m.x <= 0.0031308 ? m.x * 12.92 : 1.055 * pow(m.x, 1.0 / 2.4) - 0.055,\n"
              "           m.y <= 0.0031308 ? m.y * 12.92 : 1.055 * pow(m.y, 1.0 / 2.4) - 0.055);\n")

    def custom(description, output, code, wires, x, y):
        node = mel.create_material_expression(material, unreal.MaterialExpressionCustom, x, y)
        node.set_editor_property("output_type", output)
        node.set_editor_property("description", description)
        node.set_editor_property("code", code)
        inputs = []
        for name, _, _ in wires:
            entry = unreal.CustomInput()
            entry.set_editor_property("input_name", name)
            inputs.append(entry)
        node.set_editor_property("inputs", inputs)
        for name, source, output_name in wires:
            mel.connect_material_expressions(source, output_name, node, name)
        return node

    colour = custom("GrudgeLap repaint", unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                    decode + "float3 coated = min(Chosen * (m.y * 2.0), 1.0);\n"
                             "float3 byMask = lerp(Texel, coated, m.x);\n"
                             "return lerp(Factory, lerp(Chosen, byMask, Masked), Repainted);",
                    (("Texel", texture, "RGB"), ("Factory", factory, ""), ("Chosen", chosen, ""), ("Mask", mask, "RGB"),
                     ("Masked", switches["Masked"], ""), ("Repainted", switches["Repainted"], ""), ("Own", own, "")), -650, -500)
    # The paint's weight at the pixel, for the finish: all of it without a mask.
    share = custom("GrudgeLap paint share", unreal.CustomMaterialOutputType.CMOT_FLOAT1,
                   decode + "return lerp(1.0, m.x, Masked);",
                   (("Mask", mask, "RGB"), ("Masked", switches["Masked"], "")), -650, -800)
    paint_finish(material, attributes, colour, share)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


PUFF_HLSL = """// A puff is torn, not round: noise of its own eats into it from the rim, more as it thins out (0.90).
struct FTear
{
    float Hash(float2 p) { return frac(sin(dot(p, float2(127.1, 311.7))) * 43758.5453); }
    float Noise(float2 p)
    {
        float2 i = floor(p), f = frac(p);
        f = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash(i), Hash(i + float2(1.0, 0.0)), f.x), lerp(Hash(i + float2(0.0, 1.0)), Hash(i + 1.0), f.x), f.y);
    }
} Tear;
float body = saturate(1.0 - length(UV - 0.5) * 2.0);
float mist = Alpha < 0.0 ? 1.0 : 0.0;     // the wheels' spray (0.95): fine drops, smoother than smoke, and close over the road
float2 q = UV * lerp(2.4, 3.6, mist) + Own * float2(37.0, 91.0);
float n = Tear.Noise(q) * 0.5 + Tear.Noise(q * 2.3 + 5.0) * 0.3 + Tear.Noise(q * 5.3 + 9.0) * 0.2;
float shape = lerp(smoothstep(0.0, 1.0, body * 1.3 + (n - 0.5) * 1.5) * smoothstep(0.0, 0.3, body), smoothstep(0.0, 1.0, body * 1.2 + (n - 0.5) * 0.8) * smoothstep(0.0, 0.6, body), mist);
float soft = smoothstep(0.0, lerp(60.0, 30.0, mist), Scene - Depth);
return 0.55 * shape * abs(Alpha) * soft * smoothstep(150.0, 350.0, Reach);"""


def puff_material():
    """The wheels' dust, tyre smoke and spray (0.76, GlpGame's Puffs): a soft puff on a plane the game turns to
    the camera, lit as translucency is (at night the lamps' light, in the translucency volume) and by the hour's own light
    (0.90, MPC_Weather's AirLight), in the colour and opacity each instance carries (its custom data: 0 the
    opacity, 1-3 the linear colour). The puff's alpha is 0.55 at its centre, none at its torn rim (PUFF_HLSL); soft where it
    meets the road or the ground (a smoothstep over 60 cm of depth behind it, as Godot's proximity fade; the quads cut into
    it in hard bands), clear within 1.5 m of the eye and whole from 3.5 m by the distance from the eye, not the depth along
    the view (Godot's pixel distance fade; from the seat a sliding rear tyre's smoke, its puffs 3 m across, filled the car)."""
    path = f"{GAME}/Materials/M_Puff"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    m = asset_tools.create_asset("M_Puff", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL)
    m.set_editor_property("two_sided", True)
    colour = node(m, unreal.MaterialExpressionPerInstanceCustomData3Vector, -500, -150, data_index=1)
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
    # A little cloud in the open sees the sky above and the land below: two thirds of the light.
    glow = custom_node(m, "return Colour * Air.rgb * 0.65;", [("Colour", colour), ("Air", collection(m, "AirLight", -500, -50, "weather"))], -250, -50, description="GrudgeLap puff's light")
    mel.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    reach = node(m, unreal.MaterialExpressionDistance, -800, 450)
    link(node(m, unreal.MaterialExpressionWorldPosition, -1100, 400), reach, "A")
    link(node(m, unreal.MaterialExpressionCameraPositionWS, -1100, 500), reach, "B")
    shape = custom_node(m, PUFF_HLSL,
                        [("UV", node(m, unreal.MaterialExpressionTextureCoordinate, -800, 0)), ("Alpha", node(m, unreal.MaterialExpressionPerInstanceCustomData, -800, 100, data_index=0)),
                         ("Depth", node(m, unreal.MaterialExpressionPixelDepth, -800, 200)), ("Scene", node(m, unreal.MaterialExpressionSceneDepth, -800, 300)),
                         ("Reach", reach), ("Own", node(m, unreal.MaterialExpressionPerInstanceRandom, -800, 550))],
                        -500, 100, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, description="GrudgeLap puff")
    mel.connect_material_property(shape, "", unreal.MaterialProperty.MP_OPACITY)
    mel.connect_material_property(node(m, unreal.MaterialExpressionConstant, -250, 300, r=1.0), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


SKID_HLSL = """// A sliding tyre presses with the two edges of its tread and leaves rubber on the tops of the stones, drawn out into streaks: dark lines at both sides, a paler middle.
// Mark: the mark's strength where this strip begins and where it ends; Run: how far, in metres, the wheel had marked the road there. So one strip runs on into the next.
struct FRubber
{
    float Hash(float2 p) { return frac(sin(dot(p, float2(127.1, 311.7))) * 43758.5453); }
    float Noise(float2 p)
    {
        float2 i = floor(p), f = frac(p);
        f = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash(i), Hash(i + float2(1.0, 0.0)), f.x), lerp(Hash(i + float2(0.0, 1.0)), Hash(i + 1.0), f.x), f.y);
    }
} Rubber;
float2 off = abs(UV - 0.5) * 2.0;
float strength = saturate(lerp(Mark.x, Mark.y, UV.x)), run = lerp(Run.x, Run.y, UV.x), across = UV.y * 26.0;
float seen = 1.0;
#if !RAYHITGROUPSHADER
seen = saturate(1.5 - fwidth(across));     // from afar a streak is thinner than a pixel: there its mean stands for it
#endif
float ribs = 0.5 + (0.65 * Rubber.Noise(float2(across, run * 0.35)) + 0.35 * Rubber.Noise(float2(across * 0.37 + 9.0, run * 0.8 + 3.0)) - 0.5) * seen;
float edge = (off.y - 0.74) / 0.20;
float press = 0.50 + 0.62 * exp(-edge * edge);
float strip = 1.0 - 0.58 * (1.0 - smoothstep(0.82, 1.0, off.y)) * saturate(strength * press * (0.45 + 1.10 * ribs));
float under = (1.0 - smoothstep(0.62, 1.0, off.x)) * (1.0 - smoothstep(0.82, 1.0, off.y));
float v = lerp(strip, 1.0 - 0.76 * under, Patch);
return float3(v, v, v);"""


def skid_material():
    """The tyre marks' strips (0.76): a modulating material, so a strip darkens the road beneath it whatever the light, unlit, both faces: U runs along the strip from the older end to the newer, V across
    it (SKID_HLSL). What each strip carries (its custom data, AGlpGame::LaySkidMarks): the mark's strength at its two ends, then the metres marked. With the mesh's number 0 at 1 the dark under a car
    for the mirror's picture (0.93, AGlpGame::NewSession), fading on all four sides. Made again in place by world/paint.py."""
    m = blank_material("M_SkidMark")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MODULATE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    def pair(first, default, y):
        both = node(m, unreal.MaterialExpressionAppendVector, -700, y)
        for k, end in enumerate(("A", "B")):
            mel.connect_material_expressions(node(m, unreal.MaterialExpressionPerInstanceCustomData, -950, y + 80 * k, data_index=first + k, const_default_value=default), "", both, end)
        return both

    custom = custom_node(m, SKID_HLSL, [("UV", node(m, unreal.MaterialExpressionTextureCoordinate, -700, 0)), ("Mark", pair(0, 1.0, 250)), ("Run", pair(2, 0.0, 450)), ("Patch", primitive_scalar(m, "Patch", 0, 0.0, -700, 150))],
                         -400, 0, description="GrudgeLap tyre mark")
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


BRAKE_LAMP_HLSL = """// A lens lights as its part of the car (0.77, prepare_model_car.py brake_parts): a tail lamp with the brake (Glow) and while
// the lamps are lit (Tail), a centre high-mounted stop lamp (TailLamp 0) with the brake alone, a front marker made of the
// same material (StopLamp and TailLamp 0) never. On a textured lens (RedOnly) only its red lights: the estate's and the
// five's clusters hold amber indicators and white reversing lamps, whose linear green or blue is 7 % of the red and more
// where the lamps' red stays under 3 %.
float level = max(Glow * StopLamp, Tail * TailLamp);
float red = 1.0 - smoothstep(0.035, 0.06, max(Colour.g, Colour.b) / max(Colour.r, 1e-4));
[branch] if (RedOnly > 0.5)
{
    // The picture shows the lens as the day lights it, its bulbs and diodes hardly twice as light as the glass round them. Lit from behind they stand far above it: so the light goes with the square of
    // what the picture shows, against the red that the car's glass has where it burns evenly (Full, LENS_FULL). As one factor on the picture a lit lamp was a flat field, a sticker.
    float shown = Colour.r / max(Full, 0.05);
    // In the screen's units, so the same at every hour. The ceiling holds a braking bulb at seven times the picture's white: the film curve makes that yellow-orange; much higher it is a white disc.
    float light = min(0.75 * shown * shown, 2.3) * level * red;
    // A lens lets a little more than red through where the bulb is hot, which is what takes its core from red over orange to yellow.
    float hot = max(light - 1.6, 0.0);
    return float3(light, 0.012 * light + 0.110 * hot, 0.017 * light + 0.022 * hot);
}
// A plain lens burns as bright as the others' however dark its glass is in the model: the 458's and the BRZ's lay like paint in the night (0.93).
return Colour * max(1.0, 0.85 / max(Colour.r, 0.05)) * level;"""

# How red a car's lens is in its picture where it burns evenly, by the car's stem (BRAKE_LAMP_HLSL): the lit lamps of all cars come out about as bright as each other, whatever their pictures' red. The Delta's
# picture is one even red. 0.30 where a car is not named.
LENS_FULL = {"flat12": 0.42, "hothatch": 0.42, "five": 0.235, "turbohatch": 0.40, "estate": 0.52, "fleet": 0.48, "clio": 0.42}


def brake_lamp_material():
    """A prepared model's brake lamp lens (GLP_Brake, 0.76): its own colour and texture (Lens, Texture), lit by the Glow
    parameter, which the game (FGlpCarView::SetBraking) raises while the car brakes, and by Tail while the lamps are lit
    (0.77), each as the lens's part says (BRAKE_LAMP_HLSL). The glow is in the screen's light units (as the instruments'),
    so a lit lamp reads bright red in daylight at the level's fixed exposure. Made again in place by world/paint.py."""
    m = blank_material("M_BrakeLamp")
    m.set_editor_property("two_sided", True)   # some models' lenses are wound towards the car's inside (0.91: the Testarossa and the BRZ had no red glass from behind)
    texture = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -800, -100)
    texture.set_editor_property("parameter_name", "Texture")
    lens = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -800, 150)
    lens.set_editor_property("parameter_name", "Lens")
    lens.set_editor_property("default_value", unreal.LinearColor(0.6, 0.0, 0.0, 1.0))
    colour = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -550, 0)
    mel.connect_material_expressions(texture, "RGB", colour, "A")
    mel.connect_material_expressions(lens, "", colour, "B")
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
    scalars = [(name, node(m, unreal.MaterialExpressionScalarParameter, -800, 300 + 100 * i, parameter_name=name, default_value=value))
               for i, (name, value) in enumerate((("Glow", 0.0), ("Tail", 0.0), ("StopLamp", 1.0), ("TailLamp", 1.0), ("RedOnly", 0.0), ("Full", 0.30)))]
    lit = custom_node(m, BRAKE_LAMP_HLSL, [("Colour", colour)] + scalars, -450, 300, description="GrudgeLap brake lamp")
    mel.connect_material_property(lit, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    screen_units_emissive(m)
    roughness = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -300, 400)
    roughness.set_editor_property("r", 0.15)
    mel.connect_material_property(roughness, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def cabin_material():
    """The cabin's leather, fabric and carpet. Godot lays their photos on with triplanar mapping and the export
    leaves those meshes without texture coordinates, so the imported materials showed one flat colour. This
    projects the photo (Texture, Normal) along the three axes of the part's own space, blended by its normal, so
    the grain stays put as the car moves; Scale is in repeats per metre (Godot's uv1_scale), Tint multiplies the
    colour (the export's base colour factor). The normal is assembled in local space and handed over in world
    space, as the meshes have no tangents either."""
    m = asset_tools.create_asset("M_CabinTriplanar", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("tangent_space_normal", False)
    row = [0]

    def node(cls, **props):
        row[0] += 1
        n = mel.create_material_expression(m, cls, -1800 + 120 * (row[0] % 12), -600 + 90 * (row[0] // 12))
        for key, value in props.items():
            n.set_editor_property(key, value)
        return n

    def link(a, b, pin="", out=""):
        mel.connect_material_expressions(a, out, b, pin)

    def mask(source, channels):
        n = node(unreal.MaterialExpressionComponentMask, **{c: c in channels for c in "rgba"})
        link(source, n)
        return n

    def binary(cls, a, b):
        n = node(cls)
        link(a, n, "A")
        link(b, n, "B")
        return n

    def append(*parts):
        result = parts[0]
        for part in parts[1:]:
            result = binary(unreal.MaterialExpressionAppendVector, result, part)
        return result

    scale = node(unreal.MaterialExpressionScalarParameter, parameter_name="Scale", default_value=4.0)
    per_cm = node(unreal.MaterialExpressionMultiply, const_b=0.01)
    link(scale, per_cm, "A")
    position = binary(unreal.MaterialExpressionMultiply, node(unreal.MaterialExpressionLocalPosition), per_cm)
    uvs = (mask(position, "gb"), mask(position, "rb"), mask(position, "rg"))   # projected along x, y, z

    local_normal = node(unreal.MaterialExpressionTransform,
                        transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
                        transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
    link(node(unreal.MaterialExpressionVertexNormalWS), local_normal)
    sharp = node(unreal.MaterialExpressionPower, const_exponent=4.0)
    link(binary(unreal.MaterialExpressionMultiply, local_normal, local_normal), sharp, "Base")
    total = binary(unreal.MaterialExpressionDotProduct, sharp, node(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(1, 1, 1, 1)))
    weights = binary(unreal.MaterialExpressionDivide, sharp, total)
    w = (mask(weights, "r"), mask(weights, "g"), mask(weights, "b"))

    def blend(samples):
        return binary(unreal.MaterialExpressionAdd, binary(unreal.MaterialExpressionAdd,
                      binary(unreal.MaterialExpressionMultiply, samples[0], w[0]),
                      binary(unreal.MaterialExpressionMultiply, samples[1], w[1])),
                      binary(unreal.MaterialExpressionMultiply, samples[2], w[2]))

    def sample(parameter, default, sampler, uv):
        n = node(unreal.MaterialExpressionTextureSampleParameter2D, parameter_name=parameter,
                 texture=eal.load_asset(default), sampler_type=sampler)
        link(uv, n, "UVs")
        return n

    colour = blend([mask(sample("Texture", "/Engine/EngineResources/DefaultTexture", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, uv), "rgb") for uv in uvs])
    tint = node(unreal.MaterialExpressionVectorParameter, parameter_name="Tint", default_value=unreal.LinearColor(1, 1, 1, 1))
    mel.connect_material_property(binary(unreal.MaterialExpressionMultiply, colour, tint), "", unreal.MaterialProperty.MP_BASE_COLOR)

    # Each projection's tangent-space normal turned onto its axis (the photo's z along the axis, on the side the
    # surface faces), softened to Godot's normal scale of 0.6, blended like the colour.
    side = node(unreal.MaterialExpressionSign)
    link(local_normal, side)
    soft = node(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(0.6, 0.6, 1.0, 1.0))
    normals = [binary(unreal.MaterialExpressionMultiply, mask(sample("Normal", "/Engine/EngineMaterials/DefaultNormal", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, uv), "rgb"), soft) for uv in uvs]
    facing = lambda i, axis: binary(unreal.MaterialExpressionMultiply, mask(normals[i], "b"), mask(side, axis))
    projected = [append(facing(0, "r"), mask(normals[0], "rg")),
                 append(mask(normals[1], "r"), facing(1, "g"), mask(normals[1], "g")),
                 append(mask(normals[2], "rg"), facing(2, "b"))]
    local = node(unreal.MaterialExpressionNormalize)
    link(blend(projected), local)
    world = node(unreal.MaterialExpressionTransform,
                 transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                 transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    link(local, world)
    unit = node(unreal.MaterialExpressionNormalize)
    link(world, unit)
    mel.connect_material_property(unit, "", unreal.MaterialProperty.MP_NORMAL)

    roughness = node(unreal.MaterialExpressionScalarParameter, parameter_name="Roughness", default_value=0.9)
    mel.connect_material_property(roughness, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def cabin_instance(source, parent, cache):
    """The cabin material for an imported leather, fabric or carpet instance, or None for anything else. The
    photo decides the repeat (Godot: leather 4 per metre, the matte dashboard leather 5, fabric and carpet 3)."""
    if source is None:
        return None
    if source.get_name() in cache:
        return cache[source.get_name()]
    try:
        texture = mel.get_material_instance_texture_parameter_value(source, "BaseColorTexture")
        normal = mel.get_material_instance_texture_parameter_value(source, "NormalTexture")
        tint = mel.get_material_instance_vector_parameter_value(source, "BaseColorFactor")
        roughness = mel.get_material_instance_scalar_parameter_value(source, "RoughnessFactor")
        grain = mel.get_material_instance_texture_parameter_value(source, "MetallicRoughnessTexture")
    except Exception:
        return None
    photo = texture.get_name() if texture else ""
    if not photo.startswith(("leather_color", "fabric_color", "carpet_color")):
        return None
    matte = roughness < 0.95
    scale = 5.0 if photo.startswith("leather") and matte else 4.0 if photo.startswith("leather") else 3.0
    # Leather with its roughness photo has a soft sheen in Godot; the rest keeps the export's roughness.
    if grain is not None and grain.get_name().startswith("leather_roughness"):
        roughness = 0.6
    instance = asset_tools.create_asset(f"MI_Cabin_{source.get_name()}", f"{GAME}/Materials", unreal.MaterialInstanceConstant,
                                        unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(instance, parent)
    mel.set_material_instance_texture_parameter_value(instance, "Texture", texture)
    if normal is not None:
        mel.set_material_instance_texture_parameter_value(instance, "Normal", normal)
    mel.set_material_instance_vector_parameter_value(instance, "Tint", tint)
    mel.set_material_instance_scalar_parameter_value(instance, "Scale", scale)
    mel.set_material_instance_scalar_parameter_value(instance, "Roughness", roughness)
    mel.update_material_instance(instance)
    eal.save_loaded_asset(instance)
    cache[source.get_name()] = instance
    return instance


def screen_material(name, parameter, emissive_scale):
    """A lit surface that shows a render target the game draws (the instrument panel). Its glow is given in the light units of the screen rather than the scene's (Eye Adaptation
    Inverse): the level's fixed exposure is set for sunlight and would leave a plain emissive black."""
    material = asset_tools.create_asset(name, f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    sample = node(material, unreal.MaterialExpressionTextureSampleParameter2D, -700, 0, parameter_name=parameter, texture=eal.load_asset("/Engine/EngineResources/DefaultTexture"))
    glow = node(material, unreal.MaterialExpressionMultiply, -450, 100, const_b=emissive_scale)
    link(sample, glow, "A", "RGB")
    screen = node(material, unreal.MaterialExpressionEyeAdaptationInverse, -250, 100)
    link(glow, screen)
    mel.connect_material_property(screen, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.connect_material_property(sample, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(node(material, unreal.MaterialExpressionConstant, -250, 250, r=0.3), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


MIRROR_HLSL = """// The road behind, from the camera over the inner mirror (AGlpGame): 26 degrees tall, 78.8 wide; its right is the car's left.
// Side 0: the inner mirror, left and right changed over; without the outermost part on the car's left, which the outer mirror shows, so that the road behind stands on that part of
// the glass that is inside the player's view (the picture's right edge cuts every car's inner mirror) and everything in it is a quarter larger.
// Side -1 or 1: the left or the right outer mirror (car_mirrors.py: texture coordinates in metres from the glass's middle). A convex glass of 1.4 m radius a good metre
// from the eye takes in 2.3 rad for every metre of it; Turn: how far it is turned outward, until only a strip of his own car is left at its inner edge (world/car_mirror_own.py).
if (Side == 0.0)
{
    return float2(0.8 - 0.8 * Uv.x, 0.1 + 0.8 * Uv.y);
}
float Left = -Turn * Side - 2.3 * Uv.x;
float Down = 2.3 * Uv.y;
return 0.5 + 0.5 * float2(tan(Left) / 0.8209, tan(Down) / 0.2309);"""
MIRROR_LAND_HLSL = """// The land beside the car as its polished side shows it in an outer mirror: a ray along the side comes off it as much outward as it went in.
float Left = -Side * (abs(Turn * Side + 2.3 * Uv.x) + 0.04);
return 0.5 + 0.5 * float2(tan(Left) / 0.8209, tan(2.3 * Uv.y) / 0.2309);"""
MIRROR_OWN_HLSL = """// The car's row in the inner mirror's picture (16 rows; Row 1 is the first).
return float2(Uv.x, (max(Row, 1.0) - 1.0 + clamp(Uv.y, 0.012, 0.988)) / 16.0);"""
MIRROR_FLANK_HLSL = """// The car's row in the picture of its paint: a quarter for the left mirror, a quarter for the right one, 250 x 180 mm of glass each, and a half for the inner one.
float2 At = clamp(Side == 0.0 ? Uv : Uv / float2(0.25, 0.18) + 0.5, 0.012, 0.988);
return float2(Side == 0.0 ? 0.5 + 0.5 * At.x : (At.x + (Side < 0.0 ? 0.0 : 1.0)) * 0.25, (max(Row, 1.0) - 1.0 + At.y) / 16.0);"""
MIRROR_SOFT_HLSL = """// How many sizes smaller a copy of the camera's picture the glass is read from. What moves in a mirror moves without the glass, so the upscaler can gather nothing over the frames and takes the picture
// as it is; and it asks for sharper copies than the screen has pixels, which threw away the camera's twice as many: hills and signs stood in stairs. An outer mirror shows a
// small part of that picture enlarged: there the camera's own pixels, which nothing smooths, stood as blocks. The inner mirror looks through the rear window, which nobody wipes in the rain.
return Side == 0.0 ? 0.85 + 1.6 * Rain : 1.7;"""
MIRROR_GLASS_HLSL = """// The road behind and over it what the mirror sees of its own car, both through tinted glass: at a silver mirror's 0.85 it read as a lit screen.
// At night (Air, the hour's light in cd/m2: a tenth, thousands from dawn to dusk) it is dimmed as such a mirror is: at the day's share the sky behind was the brightest thing in a stormy night,
// at half of it (.34, until 0.98) the road behind was hardly to be seen.
float Keeps = lerp(0.44, 0.7, smoothstep(0.0, 1.5, log10(max(dot(Air.rgb, float3(0.2126, 0.7152, 0.0722)), 0.001))));
if (Row < 0.5)
{
    return Keeps * Behind;
}
if (Side == 0.0)
{
    // Lit as the cabin's surfaces are (CABIN_FILL_HLSL) and half as much again, for the sun on the road and the dash, but by the day's share at most: the night's, five times that, is the dials'
    // light on the dashboard, and a headrest stood in the dark road like a lamp. The paint of the deck by the open day. Seen this flat its coat mirrors two thirds of the low sky, which in one even
    // tone laid a lilac bar across the glass: the paint keeps its colour, and only what turns away from the eye, the lid's edges, shines (0.93).
    float Sky = 0.3 * smoothstep(0.62, 0.92, Flank.g);
    float3 Deck = Paint * Flank.r / max(1.0 - Flank.g, 0.1) * (1.0 - Sky) * 0.42 + float3(0.24, 0.27, 0.31) * Sky;
    return Keeps * (Behind * (1.0 - Own.a) + (Own.rgb * 2.0 * 1.5 * min(Air.a, 0.3) + Deck) * Air.rgb);
}
// The car's side is solid: at most a quarter of what comes off it is the land's, soft and darker (Land is read from the picture's small copies); sharp and up to two thirds of it, the road's lines
// ran on through the paint (0.93).
float3 Seen = Flank.rgb / max(Flank.a, 0.02);
float3 Body = lerp(1.0, Paint, saturate(Seen.r)) * Seen.g * 0.65 * Air.rgb;
// Over the land stands the low sky, pale, and the flatter the paint is seen the more of it lies on it: along the side's upper edge, hardly near by. A haunch that faces straight up was one flat red
// sticker. Squared, for with the share as it is the whole side was pink and milky.
Body = lerp(Body, float3(0.24, 0.27, 0.31) * Air.rgb, 0.85 * Seen.b * Seen.b);
return Keeps * lerp(Behind, lerp(Body, Land * 0.6, min(Seen.b, 0.25)), Flank.a);"""


def mirror_view_material(own=None, flank=None):
    """M_MirrorView, the glass of the car's mirrors: the texture already holds the scene's light, before exposure, and goes through as it is, less what silvered glass keeps. own, flank: the
    pictures of what the mirrors see of their own cars (world/car_mirror_own.py), which the world's step "cars" brings; without them the road alone."""
    path = f"{GAME}/Materials/M_MirrorView"
    if eal.does_asset_exist(path):
        # Emptied and used again: the game in the level names it, and an asset cannot be made at the path of one deleted in the same session.
        material = eal.load_asset(path)
        for _ in range(12):
            mel.delete_all_material_expressions(material)
            if mel.get_num_material_expressions(material) == 0:
                break
    else:
        material = asset_tools.create_asset("M_MirrorView", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mel.set_material_usage(material, unreal.MaterialUsage.MATUSAGE_NANITE)
    two, three = unreal.CustomMaterialOutputType.CMOT_FLOAT2, unreal.CustomMaterialOutputType.CMOT_FLOAT3
    # Which mirror it is comes with the mesh (AGlpGame's SetCustomPrimitiveDataFloat; nothing set reads 0), and so do its car's row in the pictures, the paint on its side and how far
    # an outer mirror is turned out (world/cars.py).
    side = primitive_scalar(material, "Side", 0, 0.0, -1700, 150)
    row = primitive_scalar(material, "Row", 1, 0.0, -1700, 250)
    turn = primitive_scalar(material, "Turn", 5, 0.19, -1700, 350)
    uv = node(material, unreal.MaterialExpressionTextureCoordinate, -1700, 0)

    def read(texture, at, x, y, **setup):
        made = node(material, unreal.MaterialExpressionTextureSampleParameter2D, x, y, texture=texture, **setup)
        link(at, made, "UVs")
        return made

    stand_in = eal.load_asset("/Engine/EngineResources/DefaultTexture")
    view = read(stand_in, custom_node(material, MIRROR_HLSL, [("Uv", uv), ("Side", side), ("Turn", turn)], -1300, 0, two, "Mirror"), -1000, 0, parameter_name="View", mip_value_mode=unreal.TextureMipValueMode.TMVM_MIP_BIAS)
    rain = node(material, unreal.MaterialExpressionCollectionParameter, -1500, 150, collection=eal.load_asset(f"{GAME}/Materials/MPC_Weather"), parameter_name="Rain")
    link(custom_node(material, MIRROR_SOFT_HLSL, [("Side", side), ("Rain", rain)], -1300, 150, unreal.CustomMaterialOutputType.CMOT_FLOAT1, "Softness"), view, "Bias")
    if own is None or flank is None:
        kept = node(material, unreal.MaterialExpressionMultiply, -400, 0, const_b=0.70)   # tinted glass: at a silver mirror's 0.85 it read as a lit screen
        link(view, kept, "A", "RGB")
    else:
        land = read(stand_in, custom_node(material, MIRROR_LAND_HLSL, [("Uv", uv), ("Side", side), ("Turn", turn)], -1300, 300, two, "Land beside the car"), -1000, 300, parameter_name="View",
                    mip_value_mode=unreal.TextureMipValueMode.TMVM_MIP_BIAS, const_mip_value=4)
        car = read(own, custom_node(material, MIRROR_OWN_HLSL, [("Uv", uv), ("Row", row)], -1300, 600, two, "Row"), -1000, 600, parameter_name="Own", sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
        body = read(flank, custom_node(material, MIRROR_FLANK_HLSL, [("Uv", uv), ("Side", side), ("Row", row)], -1300, 900, two, "Side of the car"), -1000, 900, parameter_name="Flank",
                    sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
        air = node(material, unreal.MaterialExpressionCollectionParameter, -1000, 1200, collection=eal.load_asset(f"{GAME}/Materials/MPC_Weather"), parameter_name="AirLight")
        green, paint = (node(material, unreal.MaterialExpressionAppendVector, x, 1400) for x in (-1100, -900))
        link(primitive_scalar(material, "PaintR", 2, 0.05, -1300, 1400), green, "A")
        link(primitive_scalar(material, "PaintG", 3, 0.05, -1300, 1500), green, "B")
        link(green, paint, "A")
        link(primitive_scalar(material, "PaintB", 4, 0.05, -1300, 1600), paint, "B")
        kept = custom_node(material, MIRROR_GLASS_HLSL, [("Side", side), ("Row", row), ("Behind", view, "RGB"), ("Land", land, "RGB"), ("Own", car, "RGBA"), ("Flank", body, "RGBA"), ("Paint", paint), ("Air", air)],
                           -400, 0, three, "Glass")
    mel.connect_material_property(kept, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


def game_materials(paint):
    """The materials the game sets at run time: the paint (whose Paint parameter colours the traffic), the ghost,
    the binnacle's instrument face and the mirror's glass."""
    mp = unreal.MaterialProperty

    def ghostly(material):
        material.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        material.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)

    # CarView.MakeGhost: pale blue at 30 % opacity with a blue glow, in the screen's light units like the panels.
    ghost = constant_material("M_Ghost", {mp.MP_BASE_COLOR: (0.55, 0.85, 1.0), mp.MP_OPACITY: 0.30, mp.MP_ROUGHNESS: 0.4}, ghostly)
    glow = mel.create_material_expression(ghost, unreal.MaterialExpressionConstant3Vector, -500, 500)
    glow.set_editor_property("constant", unreal.LinearColor(0.25 * 0.9, 0.55 * 0.9, 0.85 * 0.9, 1.0))
    screen = mel.create_material_expression(ghost, unreal.MaterialExpressionEyeAdaptationInverse, -250, 500)
    mel.connect_material_expressions(glow, "", screen, "")
    mel.connect_material_property(screen, "", mp.MP_EMISSIVE_COLOR)
    mel.recompile_material(ghost)
    eal.save_loaded_asset(ghost)
    # CarView.MountInstruments: the panel as albedo with an emission of 0.45. The mirror: unshaded, u flipped, the
    # light behind at the 70 % a tinted glass gives back.
    instruments = screen_material("M_Instruments", "Panel", 0.45)
    mirror = mirror_view_material()
    return {"M_CarPaint": paint, "M_Ghost": ghost, "M_Instruments": instruments, "M_MirrorView": mirror}


GLASS_RAIN_HLSL = """// Rain on a pane, seen from outside (0.92): it stands in beads that bend what the pane mirrors and hold a little of the sky's light before the dark cabin, and runs off between them in clear tracks
// (0.98; as on the paint, CLEAR_COAT_HLSL: from the car behind the beads are finer than a pixel, and the pane was one even grey). Until then a car's windows were the only dry thing in the rain.
float3 n = normalize(Normal);
float3 weight = n * n;
weight *= weight;
weight /= weight.x + weight.y + weight.z;
float metres = length(Camera - Local) * 0.01;
float3 slope = 0.0;
Cover = 0.0;
Rough = 0.03;
#if !RAYHITGROUPSHADER
float2 a = Local.yz / 17.0, b = Local.xz / 17.0, c = Local.xy / 17.0;
float2 ax = ddx(a), ay = ddy(a), bx = ddx(b), by = ddy(b), cx = ddx(c), cy = ddy(c);
[branch] if (Wet > 0.01)
{
    const float share = 17.0 / 90.0;
    bool aside = abs(n.x) > abs(n.y);
    float2 g = aside ? a : b, gx = aside ? ax : bx, gy = aside ? ay : by;
    float3 stands = Run.SampleGrad(RunSampler, float2(g.x, -g.y) * share, float2(gx.x, -gx.y) * share, float2(gy.x, -gy.y) * share).rgb;
    float3 level = Run.SampleGrad(RunSampler, c * share + 0.37, cx * share, cy * share).rgb;
    float over = smoothstep(0.50, 0.80, abs(n.z));
    float2 ts = stands.rg - 0.502, tl = level.rg - 0.502;
    float beaded = lerp(stands.b, level.b, over);
    float3 lean = lerp(aside ? float3(0.0, ts.x, -ts.y) : float3(ts.x, 0.0, -ts.y), float3(tl, 0.0), over);
    float3 da = Beads.SampleGrad(BeadsSampler, a, ax, ay).rgb, db = Beads.SampleGrad(BeadsSampler, b, bx, by).rgb, dc = Beads.SampleGrad(BeadsSampler, c, cx, cy).rgb;
    float2 sa = da.rg * 4.0 - 2.0, sb = db.rg * 4.0 - 2.0, sc = dc.rg * 4.0 - 2.0;
    float3 round_ = 0.6 * min(1.3 * beaded, 1.0) * (weight.x * float3(0.0, sa) + weight.y * float3(sb.x, 0.0, sb.y) + weight.z * float3(sc, 0.0));
    slope = Wet * (round_ + 1.2 * lean);
    float bead = (weight.x * da.b + weight.y * db.b + weight.z * dc.b) * lerp(0.15, 1.65, beaded);
    // A drop shows the world upside down: the sky's light stands in its lower half. Where a pixel holds several of them their mean is paler than the eye takes them for (from the car behind the pane had
    // two thirds of the structure of a photographed one): more of it there.
    Cover = Wet * lerp(1.0, 1.5, saturate((metres - 2.0) / 4.0)) * bead * saturate(0.45 - 0.8 * round_.z);
    Rough = 0.03 + 0.26 * Wet * beaded * saturate((metres - 0.8) / 2.2);
}
#endif
return slope;"""


def rain_on_glass(material):
    """The pane's normal, roughness, colour and opacity in the rain (GLASS_RAIN_HLSL): the beads of the body's paint in the car's own frame."""
    mp = unreal.MaterialProperty
    world, own = unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD, unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL
    places = []
    for i, kind in enumerate((unreal.MaterialExpressionWorldPosition, unreal.MaterialExpressionCameraPositionWS)):
        place = node(material, unreal.MaterialExpressionTransformPosition, -1300, 150 * i, transform_source_type=world, transform_type=own)
        link(node(material, kind, -1500, 150 * i), place)
        places.append(place)
    facing = node(material, unreal.MaterialExpressionTransform, -1300, 300, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
                  transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
    link(node(material, unreal.MaterialExpressionVertexNormalWS, -1500, 300), facing)
    beads, run = (node(material, unreal.MaterialExpressionTextureObject, -1300, y, texture=number_map("Cars", stem, os.path.join(ROOT, "Import", "World", "Cars", f"{stem}.png")),
                       sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR) for stem, y in (("beads", 450), ("run", 900)))
    made = node(material, unreal.MaterialExpressionCustom, -1000, 200, code=GLASS_RAIN_HLSL, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="GrudgeLap rain on glass")
    wired = (("Local", places[0]), ("Camera", places[1]), ("Normal", facing), ("Beads", beads), ("Run", run), ("Wet", car_wet(material, -1300, 650)))
    entries, further = [], []
    for name, _ in wired:
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        entries.append(entry)
    for name in ("Cover", "Rough"):
        output = unreal.CustomOutput()
        output.set_editor_property("output_name", name)
        output.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        further.append(output)
    made.set_editor_property("inputs", entries)
    made.set_editor_property("additional_outputs", further)
    for name, source in wired:
        link(source, made, name)
    turned = node(material, unreal.MaterialExpressionTransform, -750, 400, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                  transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_TANGENT)
    link(made, turned)
    one = unreal.CustomMaterialOutputType.CMOT_FLOAT1
    mel.connect_material_property(custom_node(material, "return normalize(float3(Turned.xy, 1.0));", [("Turned", turned)], -500, 400, description="GrudgeLap pane normal"), "", mp.MP_NORMAL)
    mel.connect_material_property(custom_node(material, "return Cover * 0.55;", [("Cover", made, "Cover")], -500, 0, output_type=one, description="GrudgeLap pane colour"), "", mp.MP_BASE_COLOR)
    mel.connect_material_property(custom_node(material, "return 0.03 + 0.30 * Cover;", [("Cover", made, "Cover")], -500, 150, output_type=one, description="GrudgeLap pane opacity"), "", mp.MP_OPACITY)
    mel.connect_material_property(made, "Rough", mp.MP_ROUGHNESS)


def glass_material(name="M_Glass", through=(0.78, 0.83, 0.84), further=None):
    """M_Glass: a car's windows seen from the road. through: the share of the light that a pane lets through; further: what a glass of its own changes (rear_glass_material)."""
    mp = unreal.MaterialProperty

    # Thin translucent glass: light passes through tinted (a windscreen lets about 80 % through) and the surface
    # reflects at its full Fresnel strength. As a plain translucent surface at 14 % opacity its reflections were
    # scaled down with it, and the windscreen never showed the sky or the dashboard the way a real one does.
    def glassy(material):
        material.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_THIN_TRANSLUCENT)
        material.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
        material.set_editor_property("two_sided", True)
        transmittance = mel.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -500, 600)
        transmittance.set_editor_property("constant", unreal.LinearColor(*through, 1.0))
        output = mel.create_material_expression(material, unreal.MaterialExpressionThinTranslucentMaterialOutput, -200, 600)
        mel.connect_material_expressions(transmittance, "", output, "")
        rain_on_glass(material)
        if further is not None:
            further(material, transmittance, output)

    return constant_material(name, {mp.MP_METALLIC: 0.0} if further is not None else {mp.MP_SPECULAR: 0.5, mp.MP_METALLIC: 0.0}, glassy)


def rear_glass_material():
    """M_GlassRear2 (0.94): the upright pane behind the seats of a mid-engined car (GLP_GlassRear, world/car_window.py). From behind one looks through it at the headrests, on which the sun falls through
    the windscreen: as clear as the others it was not there at all, so it is tinted, mirrors with both its faces and carries a film of dust. Seen flatter than 25 degrees it mirrors less and less, at
    10 nothing: through a side window it is the second pane behind the first, for which the engine has only the open sky to mirror and no roof before it, and it stood in the cabin as a light sheet.
    What it swallows is that of real glass, in which a ray never runs flatter than 48 degrees: the engine sends it straight on, a way without end at a flat look, and the pane was a black board there.
    One for the whole game, outside the folder a car is imported into; made again in place when its recipe has changed (0.98), for taking it away would leave the cars that wear it without a pane."""
    mp = unreal.MaterialProperty
    path, recipe = "/Game/GrudgeLap/Materials/M_GlassRear2", str(zlib.crc32((GLASS_RAIN_HLSL + inspect.getsource(rear_glass_material) + inspect.getsource(rain_on_glass)).encode()))
    if eal.does_asset_exist(path) and eal.get_metadata_tag(eal.load_asset(path), "GlpGlass") == recipe:
        return eal.load_asset(path)

    def further(material, tint, output):
        one = unreal.CustomMaterialOutputType.CMOT_FLOAT1
        eye, facing = node(material, unreal.MaterialExpressionCameraVectorWS, -800, 800), node(material, unreal.MaterialExpressionVertexNormalWS, -800, 900)
        # The engine raises this colour to 1 / c.
        way = custom_node(material, "float c = max(abs(dot(normalize(Facing), normalize(Eye))), 0.02); return pow(Through, c / sqrt(1.0 - (1.0 - c * c) / 2.25));", [("Through", tint), ("Facing", facing), ("Eye", eye)],
                          -350, 600, description="GrudgeLap way through the pane")
        mel.connect_material_expressions(way, "", output, "")
        mel.connect_material_property(custom_node(material, "return smoothstep(0.17, 0.42, abs(dot(normalize(Facing), normalize(Eye))));", [("Facing", facing), ("Eye", eye)], -500, 800, output_type=one,
                                                  description="GrudgeLap rear pane"), "", mp.MP_SPECULAR)
        cover = mel.get_material_property_input_node(material, mp.MP_OPACITY)
        dusty = custom_node(material, "return Rain + 0.03;", [("Rain", cover)], -250, 150, output_type=one, description="GrudgeLap dust on the pane")
        mel.connect_material_property(dusty, "", mp.MP_OPACITY)
        colour = custom_node(material, "return max(Rain, 0.12);", [("Rain", mel.get_material_property_input_node(material, mp.MP_BASE_COLOR))], -250, 0, output_type=one, description="GrudgeLap dust's colour")
        mel.connect_material_property(colour, "", mp.MP_BASE_COLOR)
    global GAME
    home, GAME = GAME, "/Game/GrudgeLap"
    try:
        material = glass_material("M_GlassRear2", (0.27, 0.295, 0.295), further)
        eal.set_metadata_tag(material, "GlpGlass", recipe)
        eal.save_loaded_asset(material, False)
    finally:
        GAME = home
    return material


def car_materials():
    """The paint (paint_material), the glass and the mirror glass's stand-in, shared by every car."""
    return {"paint": paint_material(), "paint_solid": paint_solid_material(), "paint_textured": paint_textured_material(),
            "brake": brake_lamp_material(),
            "glass": glass_material(), "glass_inside": inside_glass_material(), "mirror": mirror_material(),
            "cabin": cabin_material(), "cabin_instances": {}}


def inside_glass_material():
    """M_GlassInside (0.78): what the player's windows wear from the driver's seat (AGlpGame::InsideGlassMaterial,
    FGlpCarView::SetInside). M_Glass is a car's glass seen from the road: tinted, with a pane's full reflection. A
    windscreen raked 60 degrees let through about half of the road's light, and under an exposure held for the open road
    the seat saw a dim road with the dashboard's reflection laid over it (the owner's report of 14 November 2026). An eye
    behind a windscreen is adapted to the road and focused on it, and hardly sees the pane. Until 0.93 this was a glass
    that let 96 % through and mirrored a sixth as much as glass does: two screens full of lit, traced glass for nothing
    one sees, 6 ms of 30. Now it is nothing: unlit, of no colour and no opacity. Translucent it stays: Lumen's rays pass a
    translucent triangle and stop at a masked one, whatever its mask says (LumenMinimalRayAnyHitShader), and panes that
    were all hole took a quarter to a half of the cabin's light. The panes share their meshes with the lamps' glass and
    the black band round the windscreen, so it is the material that leaves them out; the drops on the glass (M_Pane),
    its cracks and the mirror have materials and meshes of their own."""
    mp = unreal.MaterialProperty
    material = asset_tools.create_asset("M_GlassInside", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    material.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    material.set_editor_property("two_sided", False)
    mel.connect_material_property(node(material, unreal.MaterialExpressionConstant, -300, 0, r=0.0), "", mp.MP_OPACITY)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material



# The cars' own paints (0.90): the model -> (its paint as the file has it, the same paint's colour under the coat as linear albedo, Metallic, Roughness). The files'
# colours were pure screen colours ((0.8, 0, 0.001), (0.01, 0.08, 0.67)), brighter and cleaner than any pigment. A red car in photographs of the valley shows 1.3 to 1.4 times
# the red of the sunlit road beside it (as pictures' values): it sends back a third of the red light and a hundredth of the rest. At 0.60 it ran into the camera's limit
# and turned coral. A metallic's colour is that of its flakes. A paint that is not here (a texture's) is a solid in its own colour.
FACTORY_PAINT = {
    "flat12": (((0.8, 0.0, 0.001), (0.36, 0.0085, 0.0045), 0.0, 0.50),),       # Rosso Corsa, a solid
    "458": (((0.776, 0.0, 0.024), (0.36, 0.0080, 0.0050), 0.0, 0.50),),
    "v8": (((1.0, 0.114, 0.0), (0.62, 0.120, 0.008), 0.70, 0.45),),            # an orange with fine flakes
    "brz": (((0.010, 0.078, 0.672), (0.010, 0.060, 0.330), 0.55, 0.45),),      # a blue pearl
    "turbohatch": (((0.007, 0.071, 0.837), (0.008, 0.050, 0.330), 0.60, 0.45), ((0.0, 0.015, 0.21), (0.003, 0.015, 0.100), 0.0, 0.50)),
    "estate": (((0.004, 0.073, 0.296), (0.012, 0.072, 0.240), 0.0, 0.50),),
    "fleet": (((0.392, 0.392, 0.392), (0.45, 0.46, 0.47), 0.85, 0.50),),       # a silver
    "clio": (((0.456, 0.014, 0.025), (0.27, 0.010, 0.008), 0.0, 0.50),),
}


# The same for a paint that lies in a picture, by the car's key: laid on through the picture's mask, as a colour the player chose, so that seams and grime stay. The 205's navy, (0.0040, 0.0070, 0.069) in its
# picture, is on the screen a violet with more red in it than green, now that no false grey lies over it (ONE_SKIN_HLSL): the film curve takes the green first.
FACTORY_KEYED = {"hothatch": (0.0042, 0.0125, 0.060)}


# How far from the middle line the cabin's box reaches (cm; paint_finish), where 86 is wrong: it cuts through the door mirrors' housings, and from the seat a part of them was drawn as dark
# lining, on the Testarossa a grey cardboard box, on the BRZ and the Golf a housing in two colours with a straight edge between (0.92). The limit lies between the door and the housing: the
# Testarossa's mirror foot begins at 69.8 cm, the others' housings at 76 to 77. The 205's housings are black plastic on the real car: its box takes them in. tools/car_models.json (lining_half) keeps
# the same limits.
CABIN_HALF = {"flat12": 69.0, "brz": 76.0, "turbohatch": 77.0, "hothatch": 100.0}

# Where a car's wings rise over the windscreen's lower edge: how high over that edge, and how far ahead of the eye, the cabin's lining begins (cm; paint_finish, dress_prepared_model). The 458's crest beside the
# pillar's foot stands four centimetres over it and was drawn as lining from the seat, a flat grey flake with a saw's edge on the red wing.
CABIN_EDGE = {"458": (5.0, 70.0)}


def car_stem(label):
    """A car's key out of its actor's label."""
    return label[len("PlayerCar_"):] if label.startswith("PlayerCar_") else "flat12"


def factory_paint(label, instance, colour):
    """The real paint for a car's flat paint: sets it on the material instance when the table has the colour the model came with (remembered on the instance, so that a
    changed table reaches a level that stands)."""
    stem = car_stem(label)
    said = eal.get_metadata_tag(instance, "GlpModelPaint")
    own = [float(v) for v in said.split(",")] if said else [colour.r, colour.g, colour.b]
    for model, real, metallic, roughness in FACTORY_PAINT.get(stem, ()):
        if all(abs(a - b) < 0.02 for a, b in zip(own, model)):
            eal.set_metadata_tag(instance, "GlpModelPaint", ",".join(f"{v:.4f}" for v in own))
            mel.set_material_instance_vector_parameter_value(instance, "Paint", unreal.LinearColor(*real, 1.0))
            mel.set_material_instance_scalar_parameter_value(instance, "Metallic", metallic)
            mel.set_material_instance_scalar_parameter_value(instance, "Roughness", roughness)
            return True
    return False


PAINT_WORDS = {"paint", "pintura", "carrosserie", "lack", "carpaint", "bodypaint"}
BODY_WORDS = {"m", "mat", "material", "body", "color", "colour", "paint"}


def paint_material_name(name):
    """A model material that is the body paint, by whole words of its name (as tools/prepare_car_models.py): "lack"
    inside "black" had every black part of a model painted, and "Painted Black" is trim; a name that is only "body"
    with "m", "mat" or "color" around it (M_Body, mat_body, Body_MAT, Body Color) is the paint too."""
    tokens = {w for w in re.split(r"[^a-z]+", name.lower()) if w}
    return bool(tokens & PAINT_WORDS) or ("body" in tokens and tokens <= BODY_WORDS)

def without_nanite(mesh):
    """Translucency cannot be drawn by Nanite: a mesh with a glass slot is built without it."""
    settings = mesh.get_editor_property("nanite_settings")
    if settings.enabled:
        settings.enabled = False
        mesh.modify()
        mesh.set_editor_property("nanite_settings", settings)
        eal.save_loaded_asset(mesh, False)


def translucent(material):
    base = material.get_base_material() if material else None
    return base is not None and base.get_editor_property("blend_mode") not in (unreal.BlendMode.BLEND_OPAQUE, unreal.BlendMode.BLEND_MASKED)


def paint_key(label):
    """The own colour of a prepared model's paint texture (0.79), linear RGB: the key its mask was made by, which the
    game's preparation (tools/prepare_car_models.py embed_paint_mask) writes into the material's extras as
    glp_paint_key. Read from the model itself (game/assets/models/<car>.glb): the import brings no extras. The showroom
    shows it on the ORIGINAL swatch, since a paint in a texture has no one colour to read otherwise. None when the
    model has no such paint or cannot be read."""
    stem = car_stem(label)
    path = os.path.join(ROOT, "..", "game", "assets", "models", f"{stem}.glb")
    try:
        with open(path, "rb") as file:
            header = file.read(20)
            if header[:4] != b"glTF" or header[16:20] != b"JSON":
                return None
            document = json.loads(file.read(int.from_bytes(header[12:16], "little")))
    except (OSError, ValueError):
        return None
    for material in document.get("materials", []):
        key = material.get("extras", {}).get("glp_paint_key")
        if key and len(key) == 3:
            return [float(v) for v in key]
    return None


def dress_prepared_model(car, parts, materials):
    """A prepared model's materials (prepare_model_car.py, the game's own model): GLP_Paint becomes the level's
    clear-coated paint in the model's own colour, through the Paint parameter, so the traffic copies can wear
    theirs (a paint with a texture, a livery or a colour atlas, keeps its own material); GLP_Glass and GLP_Lens
    the clear glass, as CarView.DressModel gives the game's windows and lamp lenses. A mesh with any translucent
    slot left is built without Nanite."""
    if "ModelBody" not in parts:
        return
    cabin = None
    if "Eye" in parts:
        eye = car.get_actor_transform().inverse_transform_location(parts["Eye"].get_actor_location())
        # The fourth value (0.78): the height of the windscreen's lower edge, 3 cm added (prepare_model_car.py's Cowl; CABIN_EDGE): from
        # the seat the paint above it is the cabin's lining (paint_finish). A model without it: 25 cm under the eye.
        # CabinMax's fourth value: how far along the car that edge lies, 5 cm added (the car's nose is at -y).
        sill, behind = eye.z - 25.0, eye.y - 60.0
        if "Cowl" in parts:
            edge = car.get_actor_transform().inverse_transform_location(parts["Cowl"].get_actor_location())
            over, ahead = CABIN_EDGE.get(car_stem(car.get_actor_label()), (3.0, None))
            sill, behind = edge.z + over, edge.y + 5.0 if ahead is None else eye.y - ahead
        half = CABIN_HALF.get(car_stem(car.get_actor_label()), 86.0)
        cabin = (unreal.LinearColor(-half, eye.y - 110.0, eye.z - 55.0, sill), unreal.LinearColor(half, eye.y + 75.0, eye.z + 60.0, behind))
    paints = {}
    painted = glazed = plain = 0
    for component in mesh_components(car):
        if not component.get_owner().get_actor_label().startswith("Mdl_"):
            continue
        mesh = component.get_editor_property("static_mesh")
        for slot in range(component.get_num_materials()):
            material = component.get_material(slot)
            name = material.get_name() if material else ""
            if name.startswith(("GLP_GlassRear", "MI_GLP_GlassRear")):
                component.set_material(slot, rear_glass_material())
                glazed += 1
            elif name.startswith(("GLP_Glass", "GLP_Lens", "MI_GLP_Glass", "MI_GLP_Lens")):
                component.set_material(slot, materials["glass"])
                glazed += 1
            elif name.startswith(("GLP_Brake", "MI_GLP_Brake")) and isinstance(material, unreal.MaterialInstance):
                # The brake lamp's lens in its own colour and texture, lit by the game when braking (0.76); and, as its part
                # of the car says (0.77, prepare_model_car.py brake_parts), while the lamps are lit (a tail lamp), with the
                # brake alone (GLP_BrakeStop, a centre stop lamp) or never (GLP_BrakeOff, a front marker); a textured lens
                # lights its red alone (BRAKE_LAMP_HLSL).
                part = "stop" if "BrakeStop" in name else "off" if "BrakeOff" in name else "tail"
                try:
                    texture = mel.get_material_instance_texture_parameter_value(material, "BaseColorTexture")
                    colour = mel.get_material_instance_vector_parameter_value(material, "BaseColorFactor")
                except Exception:
                    texture, colour = None, None
                key = ("brake", part, texture.get_path_name() if texture else "", round(colour.r, 4) if colour else 0, round(colour.g, 4) if colour else 0)
                if key not in paints:
                    instance = asset_tools.create_asset(f"MI_Brake_{car.get_actor_label()}_{len(paints)}", f"{GAME}/Materials",
                                                        unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
                    mel.set_material_instance_parent(instance, materials["brake"])
                    if texture is not None:
                        mel.set_material_instance_texture_parameter_value(instance, "Texture", texture)
                    # The model's own texture came in with the car; a plain lens reads its parent's default.
                    textured = texture is not None and texture.get_path_name().startswith("/Game/")
                    if textured:
                        mel.set_material_instance_scalar_parameter_value(instance, "RedOnly", 1.0)
                    mel.set_material_instance_scalar_parameter_value(instance, "Full", LENS_FULL.get(car_stem(car.get_actor_label()), 0.30))
                    log(f"{car.get_actor_label()}: brake lens {instance.get_name()}, {part}, {texture.get_path_name() if textured else 'no texture'}")
                    if colour is not None:
                        mel.set_material_instance_vector_parameter_value(instance, "Lens", unreal.LinearColor(colour.r, colour.g, colour.b, 1.0))
                    mel.set_material_instance_scalar_parameter_value(instance, "StopLamp", 0.0 if part == "off" else 1.0)
                    mel.set_material_instance_scalar_parameter_value(instance, "TailLamp", 1.0 if part == "tail" else 0.0)
                    mel.update_material_instance(instance)
                    eal.save_loaded_asset(instance)
                    paints[key] = instance
                component.set_material(slot, paints[key])
            elif name.startswith(("GLP_Paint", "MI_GLP_Paint")) and isinstance(material, unreal.MaterialInstance):
                # prepare_model_car.py names a textured paint GLP_PaintTex and a flat one GLP_PaintFlat.
                textured = name.startswith(("GLP_PaintTex", "MI_GLP_PaintTex"))
                try:
                    texture = mel.get_material_instance_texture_parameter_value(material, "BaseColorTexture") if textured else None
                    colour = mel.get_material_instance_vector_parameter_value(material, "BaseColorFactor")
                except Exception:
                    texture, colour = None, None
                if colour is None or (textured and texture is None):
                    plain += 1
                    continue
                # The mask a paint texture is recoloured by (0.79, paint_textured_material): the game's preparation put
                # it in the material's emissive slot under the name glp_paint_mask.
                mask = None
                if textured:
                    try:
                        mask = mel.get_material_instance_texture_parameter_value(material, "EmissiveTexture")
                    except Exception:
                        mask = None
                    if mask is not None and not mask.get_name().startswith("glp_paint_mask"):
                        mask = None
                key = (texture.get_path_name() if texture else "", round(colour.r, 4), round(colour.g, 4), round(colour.b, 4))
                if key not in paints:
                    instance = asset_tools.create_asset(f"MI_Paint_{car.get_actor_label()}_{len(paints)}", f"{GAME}/Materials",
                                                        unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
                    mel.set_material_instance_parent(instance, materials["paint_textured" if textured else "paint_solid"])
                    mel.set_material_instance_vector_parameter_value(instance, "Paint", unreal.LinearColor(colour.r, colour.g, colour.b, 1.0))
                    if textured:
                        mel.set_material_instance_texture_parameter_value(instance, "Texture", texture)
                    if mask is not None:
                        # Read as a colour texture and turned back into numbers in the material: the importer's setting,
                        # made sure of here.
                        if not mask.get_editor_property("srgb"):
                            mask.set_editor_property("srgb", True)
                            eal.save_loaded_asset(mask)
                        mel.set_material_instance_texture_parameter_value(instance, "Mask", mask)
                        mel.set_material_instance_scalar_parameter_value(instance, "Masked", 1.0)
                        own = paint_key(car.get_actor_label())
                        if (real := FACTORY_KEYED.get(car_stem(car.get_actor_label()))) is not None:
                            own = real
                            mel.set_material_instance_vector_parameter_value(instance, "Chosen", unreal.LinearColor(*real, 1.0))
                            mel.set_material_instance_scalar_parameter_value(instance, "Repainted", 1.0)
                        if own is not None:
                            mel.set_material_instance_vector_parameter_value(instance, "Own", unreal.LinearColor(own[0], own[1], own[2], 1.0))
                            log(f"{car.get_actor_label()}: the paint texture's own colour (linear) {own}")
                    if textured:
                        log(f"{car.get_actor_label()}: paint texture {instance.get_name()}, "
                            f"{'recoloured by ' + mask.get_path_name() if mask is not None else 'no mask: another colour is flat'}")
                    if not textured:
                        factory_paint(car.get_actor_label(), instance, colour)
                    if cabin is not None:
                        mel.set_material_instance_vector_parameter_value(instance, "CabinMin", cabin[0])
                        mel.set_material_instance_vector_parameter_value(instance, "CabinMax", cabin[1])
                    mel.update_material_instance(instance)
                    eal.save_loaded_asset(instance)
                    paints[key] = instance
                component.set_material(slot, paints[key])
                painted += 1
        if mesh is not None and any(translucent(component.get_material(s)) for s in range(component.get_num_materials())):
            without_nanite(mesh)
    log(f"{car.get_actor_label()}: prepared model dressed, {painted} paint slot(s) in {len(paints)} paint(s), "
        f"{plain} paint slot(s) left as imported, {glazed} glass and lens slot(s)")


def dress_car(car, materials):
    """Paint and glass on one car. The game's paint is flat red in the vertex colour (with darker panel seams);
    here it is a clear-coated metallic paint over that colour (paint_material). The glass, which the cockpit view
    hid at export, becomes a clear windscreen every view keeps; translucency cannot be drawn by Nanite, so its mesh
    is built without. The rear-view mirror's glass gets dark glass for the stills (the game shows its camera)."""
    parts = car_parts(car)
    if "ModelBody" in parts:
        # A prepared model (prepare_model_car.py, 0.74) brings its own cabin and materials: only its paint and glass
        # change, and the mirror's glass takes the stills' dark glass. The lofted car's steps below would paint its
        # GLP_Paint in the default red before the model's own colour could be read.
        dress_prepared_model(car, parts, materials)
        glass = mirror_glass(car)
        for component in mesh_components(glass) if glass else []:
            component.set_material(0, materials["mirror"])
        return
    painted = 0
    for label in ("Shell", "Bonnet"):
        for component in mesh_components(parts[label]) if label in parts else []:
            for slot in range(component.get_num_materials()):
                component.set_material(slot, materials["paint"])
            painted += 1
    glazed = 0
    for component in mesh_components(parts["Glass"]) if "Glass" in parts else []:
        mesh = component.get_editor_property("static_mesh")
        settings = mesh.get_editor_property("nanite_settings")
        if settings.enabled:
            settings.enabled = False
            mesh.modify()
            mesh.set_editor_property("nanite_settings", settings)
            eal.save_loaded_asset(mesh, False)
        for slot in range(component.get_num_materials()):
            component.set_material(slot, materials["glass"])
        glazed += 1
    glass = mirror_glass(car)
    for component in mesh_components(glass) if glass else []:
        component.set_material(0, materials["mirror"])
    # A real car model's glass (Mdl_Glass_*, prepare_car_model.py): the clear glass, and no Nanite (translucent).
    model_glass = 0
    for actor in parts.values():
        if not actor.get_actor_label().startswith("Mdl_Glass_"):
            continue
        for component in mesh_components(actor):
            mesh = component.get_editor_property("static_mesh")
            settings = mesh.get_editor_property("nanite_settings")
            if settings.enabled:
                settings.enabled = False
                mesh.modify()
                mesh.set_editor_property("nanite_settings", settings)
                eal.save_loaded_asset(mesh, False)
            for slot in range(component.get_num_materials()):
                component.set_material(slot, materials["glass"])
            model_glass += 1
    # A model's paint (its materials named for it) becomes the game's clear-coated paint, so the player's car is the
    # red of the original and the traffic copies take their own colours through the Paint parameter (0.13).
    model_paint = 0
    for actor in parts.values():
        if not actor.get_actor_label().startswith("Mdl_") or actor.get_actor_label().startswith("Mdl_Glass_"):
            continue
        for component in mesh_components(actor):
            for slot in range(component.get_num_materials()):
                material = component.get_material(slot)
                name = material.get_name().lower() if material else ""
                if paint_material_name(name):
                    component.set_material(slot, materials["paint_solid"])
                    model_paint += 1
    if model_glass or model_paint:
        log(f"{car.get_actor_label()}: {model_glass} model glass part(s) glazed, {model_paint} painted")
    # The plain-painted parts (CarView's solidPaint: metallic 0.18, roughness 0.26) and the cabin's photo materials.
    solid = cabin = 0
    for component in mesh_components(car):
        if component.get_owner().get_actor_label().startswith("Mdl_"):
            continue   # a model's own materials (dress_prepared_model)
        for slot in range(component.get_num_materials()):
            material = component.get_material(slot)
            if not isinstance(material, unreal.MaterialInstance):
                continue
            try:
                metallic = mel.get_material_instance_scalar_parameter_value(material, "MetallicFactor")
                rough = mel.get_material_instance_scalar_parameter_value(material, "RoughnessFactor")
            except Exception:
                continue
            if abs(metallic - 0.18) < 0.01 and abs(rough - 0.26) < 0.01:
                component.set_material(slot, materials["paint_solid"])
                solid += 1
                continue
            instance = cabin_instance(material, materials["cabin"], materials["cabin_instances"])
            if instance is not None:
                component.set_material(slot, instance)
                cabin += 1
    # The body shell is single-sided and seen from inside in the cockpit view (the game draws it as shadows only
    # there). Lumen's surface cache does not know it is one-sided and bounced its red paint all over the cabin;
    # the shell keeps its direct shadows and leaves the bounce light to the cabin lining.
    shell = 0
    for label in ("Shell", "Bonnet", "Outside"):
        for component in mesh_components(parts[label]) if label in parts else []:
            component.set_editor_property("affect_dynamic_indirect_lighting", False)
            component.set_editor_property("affect_distance_field_lighting", False)
            shell += 1
    log(f"{car.get_actor_label()} dressed: {painted} painted, {solid} plain-painted, {cabin} cabin, {glazed} glass, "
        f"{shell} shell part(s) out of Lumen, mirror glass {'found' if glass else 'missing'}")


SHOULDER_HLSL = '''struct FGlpNoise
{
    float Hash(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return frac((p3.x + p3.y) * p3.z);
    }
    float Value(float2 p)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        float2 u = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash(i), Hash(i + float2(1, 0)), u.x), lerp(Hash(i + float2(0, 1)), Hash(i + float2(1, 1)), u.x), u.y);
    }
};
FGlpNoise N;
float across = UV.x;
float2 wp = WorldXY / 100.0;
float fray = across + 0.20 * (N.Value(wp * 2.2) - 0.5) + 0.10 * (N.Value(wp * 8.0) - 0.5);
Opacity = 1.0 - smoothstep(0.84, 0.90, fray);
float2 uv = wp / 2.6;
float l = N.Value(wp * 0.45) * 8.0;
float fl = frac(l);
float ia = floor(l);
float2 oa = sin(float2(3.0, 7.0) * ia);
float2 ob = sin(float2(3.0, 7.0) * (ia + 1.0));
float2 dx = ddx(uv);
float2 dy = ddy(uv);
float3 ca = Stones.SampleGrad(StonesSampler, uv + oa, dx, dy).rgb;
float3 cb = Stones.SampleGrad(StonesSampler, uv + ob, dx, dy).rgb;
float w = smoothstep(0.2, 0.8, fl - 0.1 * dot(ca - cb, float3(1, 1, 1)));
float3 c = lerp(ca, cb, w);
float h = lerp(Height.SampleGrad(HeightSampler, uv + oa, dx, dy).r, Height.SampleGrad(HeightSampler, uv + ob, dx, dy).r, w);
float3 nm = lerp(Normals.SampleGrad(NormalsSampler, uv + oa, dx, dy).rgb, Normals.SampleGrad(NormalsSampler, uv + ob, dx, dy).rgb, w);
float lum = dot(c, float3(0.299, 0.587, 0.114)) / 0.20;
float top = smoothstep(0.22, 0.42, h);
float zone = 1.0 - smoothstep(0.42, 0.95, across + 0.30 * (N.Value(wp * 1.1 + 4.0) - 0.5));
float age = N.Value(wp * 0.7 + 9.0);
float chips = N.Value(wp * 32.0) * 0.6 + N.Value(wp * 90.0 + 3.0) * 0.4;
float keep = zone * step(chips, 0.93 - 0.40 * age - 0.25 * (1.0 - top));
// The Godot shader's colours are sRGB (source_color): (0.60, 0.30, 0.02), (0.60, 0.40, 0.16), (0.20, 0.15, 0.11), linear here.
float3 paint = float3(0.319, 0.073, 0.0015);
float3 faded = float3(0.319, 0.133, 0.022);
float3 soil = float3(0.033, 0.019, 0.012);
float3 coat = lerp(paint, faded, age * 0.65) * lerp(1.0, lum, 0.55);
float3 face = lerp(c * float3(0.80, 0.66, 0.50), coat, keep);
face *= 1.0 - 0.20 * (1.0 - smoothstep(0.0, 0.25, across));
float3 joint = soil * lerp(0.7, 1.3, lum * 0.5);
float3 albedo = lerp(joint, face, top) * Shade;
albedo *= lerp(1.0, 0.65, Wet);
float2 t = (nm.xy * 2.0 - 1.0) * 1.2;
Normal = normalize(VertexNormal + float3(t.x, t.y, 0.0));
Roughness = lerp(lerp(0.95, lerp(0.86, 0.62, keep), top), 0.45, Wet);
Occlusion = lerp(0.45, 1.0, smoothstep(0.12, 0.40, h));
return albedo;'''


def shoulder_material():
    """The verge (0.74), as the Godot game draws it (shoulder.gdshader, 0.36; ISTERLER P12, the owner: the stones at the
    roadside orange, "like painted orange stones", a darker orange, not fake, never repeating): a photographed stone bed
    (ambientCG Gravel020, the game's stones_*.jpg) painted the 1989 cabinet's burnt orange, fully by the asphalt and
    thinning outwards, chipped in flecks and faded unevenly along the road, dark soil in the joints, the outer edge
    fraying into the grass (masked); the photo's tile is broken up by two offset lookups blended where a slow noise
    steps, and its relief bends the normal. The red-brown mud scan it replaces read as a flat orange band (0.13). The
    same HLSL as the Godot shader, in one Custom node; UV.x runs 0 at the asphalt to 1 at the band's outer edge."""
    m = asset_tools.create_asset("M_Shoulder", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("tangent_space_normal", False)
    textures = os.path.join(ROOT, "..", "game", "assets", "textures")
    maps = {
        "Stones": import_texture("GrudgeLap", "stones_color", "colour", path=os.path.join(textures, "stones_color.jpg")),
        "Normals": import_texture("GrudgeLap", "stones_normal", "mask", path=os.path.join(textures, "stones_normal.jpg")),
        "Height": import_texture("GrudgeLap", "stones_height", "mask", path=os.path.join(textures, "stones_height.jpg")),
    }
    custom = mel.create_material_expression(m, unreal.MaterialExpressionCustom, -400, 0)
    custom.set_editor_property("code", SHOULDER_HLSL)
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("description", "GrudgeLap verge")
    names = ["UV", "WorldXY", "VertexNormal", "Shade", "Wet", "Stones", "Normals", "Height"]
    def custom_input(name):
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        return entry

    def custom_output(name, kind):
        entry = unreal.CustomOutput()
        entry.set_editor_property("output_name", name)
        entry.set_editor_property("output_type", kind)
        return entry

    custom.set_editor_property("inputs", [custom_input(n) for n in names])
    outputs = [("Opacity", unreal.CustomMaterialOutputType.CMOT_FLOAT1), ("Normal", unreal.CustomMaterialOutputType.CMOT_FLOAT3),
               ("Roughness", unreal.CustomMaterialOutputType.CMOT_FLOAT1), ("Occlusion", unreal.CustomMaterialOutputType.CMOT_FLOAT1)]
    custom.set_editor_property("additional_outputs", [custom_output(n, k) for n, k in outputs])
    uv = mel.create_material_expression(m, unreal.MaterialExpressionTextureCoordinate, -900, -300)
    world = mel.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -1100, -200)
    xy = mel.create_material_expression(m, unreal.MaterialExpressionComponentMask, -900, -200)
    for c in "rgba":
        xy.set_editor_property(c, c in "rg")
    mel.connect_material_expressions(world, "", xy, "")
    normal = mel.create_material_expression(m, unreal.MaterialExpressionVertexNormalWS, -900, -100)
    shade = linear_vertex_colour(m, -900, 0)
    mel.connect_material_expressions(uv, "", custom, "UV")
    mel.connect_material_expressions(xy, "", custom, "WorldXY")
    mel.connect_material_expressions(normal, "", custom, "VertexNormal")
    mel.connect_material_expressions(shade, "", custom, "Shade")
    if WEATHER["collection"] is not None:
        wet = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -900, 100)
        wet.set_editor_property("collection", WEATHER["collection"])
        wet.set_editor_property("parameter_name", "Wetness")
    else:
        wet = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -900, 100)
    mel.connect_material_expressions(wet, "", custom, "Wet")
    for i, (name, texture) in enumerate(maps.items()):
        node = mel.create_material_expression(m, unreal.MaterialExpressionTextureObject, -900, 200 + 100 * i)
        node.set_editor_property("texture", texture)
        if name != "Stones":
            node.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
        mel.connect_material_expressions(node, "", custom, name)
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(custom, "Opacity", unreal.MaterialProperty.MP_OPACITY_MASK)
    mel.connect_material_property(custom, "Normal", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(custom, "Roughness", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(custom, "Occlusion", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    specular = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -200, 300)
    specular.set_editor_property("r", 0.2)   # the sky's blue in a stone's sheen turned the orange pink (shoulder.gdshader)
    mel.connect_material_property(specular, "", unreal.MaterialProperty.MP_SPECULAR)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


# The loop's floor, a galvanised bar grating computed per pixel. Two materials draw it (grating_material, grating_veil), which differ in what they make of its share of a pixel (COVERAGE).
GRATING_HLSL = '''struct FGlpBars
{
    float Integral(float x, float p, float w)
    {
        float k = floor(x / p + 0.5);
        return k * w + clamp(x - k * p + 0.5 * w, 0.0, w);
    }
    float Box(float x, float p, float w, float fw)
    {
        return (Integral(x + 0.5 * fw, p, w) - Integral(x - 0.5 * fw, p, w)) / fw;
    }
    // Four boxes, each a quarter of its width beside the last: one alone leaves slow waves over the deck where the bars' pitch comes near a pixel.
    float Cover(float x, float p, float w, float fw)
    {
        fw = max(fw, 1e-5);
        return 0.25 * (Box(x - 0.375 * fw, p, w, fw) + Box(x - 0.125 * fw, p, w, fw) + Box(x + 0.125 * fw, p, w, fw) + Box(x + 0.375 * fw, p, w, fw));
    }
    // Without a sine: of a number as large as these the cards of different makers give different ones.
    float Chance(float2 c)
    {
        float3 p = frac(c.xyx * 0.1031);
        p += dot(p, p.yzx + 33.33);
        return frac((p.x + p.y) * p.z);
    }
    // What one sees of bars or meshes that are none quite like the next, -1 to 1: near by each for itself, from afar (s, doublings) the mean of as many as run together, weaker by the root of their number:
    // fall is a half for bars, which run together side by side only, and one for meshes, which do so both ways.
    float Unlike(float2 at, float2 cell, float s, float fall)
    {
        float i = floor(s);
        float2 a = floor(at / (cell * exp2(i)) + 0.5), b = floor(at / (cell * exp2(i + 1.0)) + 0.5);
        return (2.0 * lerp(Chance(a + float2(31.0 * i, 0.0)), Chance(b + float2(31.0 * i + 31.0, 0.0)), s - i) - 1.0) * exp2(-fall * s);
    }
};
FGlpBars B;
float2 pitch = float2(0.060, 0.102);
float2 bar = float2(0.010, 0.006);
float3 up = normalize(Up);
// Where the road runs into the loop its floor closes at a flat look: with the cross rods' true 10 mm the foot was a veil over nothing (0.92). Higher up nothing closes but by the bars' own shape (0.95): straight ahead
// the driver looks along the bearing bars and through the floor, at the sky and the land behind it, and to either side the bars close, as on a real one. Until then three quarters of what one saw inside the loop was a shut wall.
float foot = smoothstep(0.55, 0.85, up.z);
float2 depth = float2(0.076, lerp(0.010, 0.040, foot));
float3 across = normalize(Across);
// The panels, two metres by one, each lie a little askew, by a degree and a half at most: one closes a little sooner than the next. Any more than that, or panels of clearly different greys, and the deck is a
// wall of tiles.
float2 cell = float2(floor(UV.x), floor(UV.y * 0.5));
float3 chance = frac(sin(float3(dot(cell, float2(12.99, 78.23)), dot(cell, float2(39.35, 11.14)), dot(cell, float2(73.16, 52.24)))) * 43758.5);
up = normalize(up + across * (0.052 * chance.x - 0.026) + cross(across, up) * (0.052 * chance.y - 0.026));
across = normalize(across - up * dot(across, up));
float3 along = normalize(cross(across, up));     // the way UV.y grows
float3 ray = -normalize(ToEye);
float rn = dot(ray, up);
float inv = 1.0 / max(abs(rn), 1e-3);
float2 halfWalk = float2(dot(ray, across), dot(ray, along)) * inv * depth * (rn < 0.0 ? 0.5 : -0.5);
// The picture, as against the shadow maps and the traced rays: those see the whole deck in the masked material alone.
bool picture = !GetShadowReplaceState() && !GetRayTracingQualitySwitch();
// A pixel's footprint on the deck, metres. In the picture it is worked out from the view: the engine draws a small Nanite triangle in a compute shader, where fwidth is nothing.
float2 fw = 0.0;
if (picture)
{
    float ahead = max(dot(Away, ResolvedView.ViewForward), 1.0);
    float3 d = Away / ahead;
    float over = dot(d, up);
    over = over < 0.0 ? min(over, -1e-3) : max(over, 1e-3);
    float3 rightward = ResolvedView.ViewRight - d * (dot(ResolvedView.ViewRight, up) / over);
    float3 upward = ResolvedView.ViewUp - d * (dot(ResolvedView.ViewUp, up) / over);
    // One pixel and no more: that filter takes out whole what repeats with every pixel, which would lie on the deck as slow waves, and leaves what repeats with every second one, which is the mesh.
    fw = 0.02 * ahead / (ResolvedView.ViewToClip[1][1] * ResolvedView.ViewSizeAndInvSize.y)
        * float2(length(float2(dot(rightward, across), dot(upward, across))), length(float2(dot(rightward, along), dot(upward, along))));
}
else if (GetShadowReplaceState())
{
    // The sun's disc is half a degree wide: beyond six metres a gap of five centimetres makes no spot of its own any more, and the loop's other side is ten to thirty metres off. So the shadow maps get the deck as an
    // even screen of the bars' share, dithered. The gaps themselves are finer than the maps' cells and would fall into patches, all light or all dark, which lie on the dash like spilt paint.
    fw = 2.0 * pitch;
}
else
{
    fw = fwidth(UV);
}
// Forty metres off the bars stand two pixels apart, and there the filter and the upscaler make one smooth grey of them: tinted glass. The same bars rendered one by one still show their mesh there, a fifth lighter and
// darker by turns. What brings it back without a line that could crawl is what sets one real bar and one real mesh apart from the next, a lean of a degree and forty years of weather: a grain that hangs on the deck.
// It comes in only where the bars are lost, under three pixels from one to the next, and nearly all of it is a bar's own grey over the two metres of its panel. Until 0.98 it was there from twenty pixels on and
// most of it was the single mesh's: near by one saw a mosaic of squares, each its own grey, in place of bars.
float blur = max(fw.x / pitch.x, fw.y / pitch.y);
float unlike = 0.0;
if (picture)
{
    float s = max(log2(1.5 * blur), 0.0);
    unlike = (0.16 * B.Unlike(float2(UV.x, UV.y - 1.0), float2(pitch.x, 2.0), s, 0.5) + 0.07 * B.Unlike(UV, float2(pitch.x, 4.0 * pitch.y), s, 1.0)) * lerp(0.10, 1.0, smoothstep(0.35, 1.1, blur));
    // The closed foot shows no gaps between its spots: at full strength they would make a mosaic of it.
    unlike *= lerp(1.0, 0.6, foot);
}
float2 top = float2(B.Cover(UV.x, pitch.x, bar.x, fw.x), B.Cover(UV.y, pitch.y, bar.y, fw.y));
float2 band = min(pitch, bar + 2.0 * abs(halfWalk) + float2(0.012 * unlike, 0.0));
float2 blocked = float2(B.Cover(UV.x + halfWalk.x, pitch.x, band.x, fw.x), B.Cover(UV.y + halfWalk.y, pitch.y, band.y, fw.y));
float topCover = 1.0 - (1.0 - top.x) * (1.0 - top.y);
float solid = 1.0 - (1.0 - blocked.x) * (1.0 - blocked.y);
float wall = saturate((solid - topCover) / max(solid, 1e-4));
float3 face = rn < 0.0 ? up : -up;
float3 wallN = normalize(-sign(dot(ray, across) + 1e-6) * across * max(blocked.x - top.x, 0.0)
    - sign(dot(ray, along) + 1e-6) * along * max(blocked.y - top.y, 0.0) + face * 1e-3);
Normal = normalize(lerp(face, wallN, wall * 0.7));
// From the other side the sun falls in between the bars and lights their flanks, those that turn to it, as deep as it reaches: seen from below or behind a real grating is a pale gauze, not a pane of dark glass.
// The engine cannot know it (to its shadows the deck is one surface), so the flanks give that light off themselves. flank: how much of each flank in sight is lit, times how squarely.
float3 sun = ResolvedView.DirectionalLightDirection;
float2 sunWay = float2(dot(sun, across), dot(sun, along));
float2 eyeWay = float2(dot(ray, across), dot(ray, along));
float2 lit = min((pitch - bar) * abs(dot(sun, up)) / max(abs(sunWay), 1e-3), depth);
float2 seen = min((pitch - bar) * abs(rn) / max(abs(eyeWay), 1e-3), depth);
float2 flank = rn * dot(sun, up) > 0.0 ? saturate((lit + seen - depth) / max(seen, 1e-4)) * abs(sunWay) * step(sunWay * eyeWay, 0.0) : 0.0;
// A flank turned from the sun has the next bar's sunlit one before it, a hand's breadth away, and more of them behind that one: four tenths of the light come back to it, as the same bars rendered one by one
// show. Looking towards the sun this is all the light there is on the bars but the sky's.
flank = max(flank, 0.4 * lit / depth * abs(sunWay));
float through = dot(flank, max(blocked - top, 0.0)) / max(solid, 1e-3);
float far = smoothstep(0.3, 1.0, 1.4 * blur);
Roughness = max(lerp(0.45, 0.22, Wet), lerp(0.0, 0.6, far));
// Where the bars close nothing comes through: a cloud is so much brighter than their shaded side that a few parts in a hundred of it stand there as sharp as behind dark glass. Seen flat, as
// the driver sees the foot of the loop, the bars close it and it is a floor (0.92; until then it dissolved right where the road runs into it). The grating begins where the deck
// already leans sixteen degrees: from the road its foot is seen at a third of the square look and more, so the bars close from there on (0.93).
float share = lerp(solid, 1.0, foot * smoothstep(0.75, 0.45, abs(rn)));
// The panels have a flat bar at either end, as deep as the others; beside one another they only touch, and a wider line there would make window panes of them.
float2 seam = float2(B.Cover(UV.x, 1.0, 0.014, fw.x), B.Cover(UV.y, 2.0, 0.040, fw.y));
share = 1.0 - (1.0 - share) * (1.0 - seam.x) * (1.0 - seam.y);
float steel = smoothstep(0.965, 0.998, share);     // what is certainly steel; the rest a pixel sees through
float open = lerp(1.0, smoothstep(0.35, 0.45, abs(rn)), foot);      // 0 on the floor the bars have closed to, some way inside its edge
Coverage = COVERAGE;
// The light from all round comes to the veil out of the engine's coarse volume, which knows nothing of the shade the deck and its beams give their own undersides, and to the masked steel by traced rays, which do.
// Measured against each other by the way a face looks (up 1, down -1), this shade brings the two to one tone; without it a line ran over the deck where the bars close.
// But for the foot, where that line would run, the bars get what their openings let in from both sides, and more than half of all round is opening or a lit neighbour (0.95). That much only where a pixel holds bars
// and gaps together: inside the loop, where they stand apart, the pale bars closed the floor again to the eye.
Shade = lerp(lerp(0.36, 0.95, far * (1.0 - foot)), 0.95, rn < 0.0 ? smoothstep(-1.0, 0.6, face.z) : smoothstep(0.0, 0.8, face.z));
// No two panels are equally light, and a dark joint parts them, or the closed foot would be one blank plate.
float panel = lerp(0.94, 1.07, chance.z) * (1.0 + unlike) * (1.0 - 0.55 * seam.y) * (1.0 - 0.3 * seam.x);
// Weathered zinc: a third of the light and less. The Godot shader's (0.342, 0.354, 0.367) stood white in full sun beside the asphalt (0.95).
float3 zinc = float3(0.245, 0.254, 0.266) * panel * lerp(1.0, 0.72, Wet);
// high: 1 by day, 0 while the sun is orange. The warm light that stands in for the ground's, below, was made for the clear day's navy shade; on a sunrise's own orange it made a brown bamboo mat of the deck (0.97).
// And of what goes from flank to flank under a low sun a good part is the sky's by then.
float3 beam = ResolvedView.DirectionalLightColor.rgb;
float high = smoothstep(0.45, 0.85, beam.b / max(beam.r, 1e-3));
beam = lerp(lerp(beam, dot(beam, float3(0.2126, 0.7152, 0.0722)), 0.5), beam, high);
// Six tenths of the sun: the beams under the deck and the loop's other side keep the rest off, which only the traced shadows know.
Glow = zinc * beam * through * lerp(0.2, 0.6, far);
// In its own shade on a sunny day the deck got the sky's blue and nothing else and stood there as a navy sheet, a fiftieth of the sunlit road (0.97). The steel round it is grey, by the light the ground throws up,
// which the engine's volume hardly has; and its bars read apart: an edge out in the open, a flank that sees only the next bar. What a clear sky's photograph asks for besides (dress.py, FILL) is warm already.
float own = smoothstep(0.15, -0.10, dot(face, sun)) * saturate(dot(ResolvedView.DirectionalLightColor.rgb, 0.3333) / 2.0e4);
float3 sky = ResolvedView.SkyLightColor.rgb;
float3 fill = sky.g > 1e-6 ? max(sky / sky.g, 0.25) : float3(1.0, 1.0, 1.0);
float3 shaded = lerp(float3(1.0, 1.0, 1.0), lerp(float3(1.2, 1.2, 1.2), float3(1.50, 1.20, 0.81), high) / fill * (1.0 + 0.8 * unlike), own);
return zinc * shaded * lerp(1.0, lerp(lerp(0.62, 0.8, far), lerp(0.40, 0.66, far), own), wall);'''


def grating_surface(name, coverage, **props):
    """GRATING_HLSL on a material, its Coverage by the expression given; returns the material and the node. One that is there already is emptied and filled again (dress.py's step steel makes both on every run)."""
    path = f"{GAME}/Materials/{name}"
    if eal.does_asset_exist(path):
        m = eal.load_asset(path)
        for _ in range(12):              # one call leaves some of the nodes behind
            mel.delete_all_material_expressions(m)
            if mel.get_num_material_expressions(m) == 0:
                break
        else:
            raise RuntimeError(f"the material {path} could not be emptied")
    else:
        m = asset_tools.create_asset(name, f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    for key, value in {"two_sided": True, "tangent_space_normal": False, **props}.items():
        m.set_editor_property(key, value)
    wet = node(m, unreal.MaterialExpressionCollectionParameter, -900, 100, collection=WEATHER["collection"] or eal.load_asset(f"{GAME}/Materials/MPC_Weather"), parameter_name="Wetness")
    custom = custom_node(m, GRATING_HLSL.replace("COVERAGE", coverage), [
        ("UV", node(m, unreal.MaterialExpressionTextureCoordinate, -900, -300)), ("Up", node(m, unreal.MaterialExpressionVertexNormalWS, -900, -200)),
        ("Across", node(m, unreal.MaterialExpressionVertexTangentWS, -900, -100)), ("ToEye", node(m, unreal.MaterialExpressionCameraVectorWS, -900, 0)), ("Wet", wet),
        ("Away", node(m, unreal.MaterialExpressionWorldPosition, -900, 200, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS))],
        -400, 0, description="GrudgeLap grating")
    extra = []
    for output, kind in (("Normal", unreal.CustomMaterialOutputType.CMOT_FLOAT3), ("Roughness", unreal.CustomMaterialOutputType.CMOT_FLOAT1), ("Coverage", unreal.CustomMaterialOutputType.CMOT_FLOAT1),
                         ("Shade", unreal.CustomMaterialOutputType.CMOT_FLOAT1), ("Glow", unreal.CustomMaterialOutputType.CMOT_FLOAT3)):
        entry = unreal.CustomOutput()
        entry.set_editor_property("output_name", output)
        entry.set_editor_property("output_type", kind)
        extra.append(entry)
    custom.set_editor_property("additional_outputs", extra)
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(custom, "Normal", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(custom, "Roughness", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(custom, "Glow", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    # Old zinc is a dull oxide (0.91): as bare metal the deck mirrored its own dark inside and stood black in the land.
    mel.connect_material_property(node(m, unreal.MaterialExpressionConstant, -150, 350, r=0.25), "", unreal.MaterialProperty.MP_METALLIC)
    return m, custom


def grating_material():
    """The loop's running surface (0.74), as the Godot game draws it (loop_grating.gdshader, 0.72; ISTERLER P16, the
    owner: a perforated steel deck to see through, as in the original): a galvanised bar grating computed per pixel,
    bearing bars 10 mm thick every 60 mm across, cross bars 6 mm every 102 mm along, the bars' depth closing the deck up
    at a grazing angle; the export carries the deck as plain white (its material is Godot's shader). UV.x is metres
    across the deck, UV.y metres along it (WorldBuilder.BuildLoopDeck).
    This is the masked half: the deck whole for its shadows and for the traced rays, and in the picture what is certainly
    steel, a near bar's face and the floor the bars close to at a flat look, with its depth and its motion (the veil lies
    over all but that floor). Holes dithered in time instead, for the upscaler to average, stayed a coarse noise:
    neighbouring pixels differed by a third."""
    m, custom = grating_surface("M_LoopGrating",
                                "picture ? (steel > 0.0 ? steel + 0.5 - frac(InterleavedGradientNoise(Parameters.SvPosition.xy, 0) + 0.618034 * (View.StateFrameIndex % 64)) : 0.0)"
                                " : share + 0.5 - InterleavedGradientNoise(Parameters.SvPosition.xy, View.StateFrameIndexMod8)",
                                blend_mode=unreal.BlendMode.BLEND_MASKED, opacity_mask_clip_value=0.5)
    mel.connect_material_property(custom, "Coverage", unreal.MaterialProperty.MP_OPACITY_MASK)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_NANITE)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def grating_veil():
    """The translucent half of the loop's running surface, on a second, plain mesh in the same place (built.py, grating): the steel's exact share of every pixel. No dither, so nothing to
    average: an even gauze from afar, bars with soft edges near by. On the closed floor it gives way to the masked half by a plain blend, for the two are not lit quite alike. Its vertices
    lie a two-thousandth of their distance nearer the eye, on the same lines of sight: it stands in the picture where the masked half stands, and before it. Where the floor is closed for
    good they lie as much farther off: there the floor hides it and nothing is shaded in vain.
    It stays out of the front layer of the translucent things: that one gets reflections of its own by traced rays, four milliseconds of them inside the loop, which this dull steel does not
    show. Where it is more steel than gap it writes its motion and depth, for the upscaler: bars that stand apart keep their own past and the sky between them its own. The sun's shadow on it is the traced one: read once from the map, the light that falls through the far side of the loop lay on the near one in streaks."""
    m, custom = grating_surface("M_LoopVeil", "share * open", blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT,
                                translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING, translucent_directional_light_shadow_quality=1.0,
                                allow_front_layer_translucency=False, output_translucent_velocity=True, opacity_mask_clip_value=0.5)
    mel.connect_material_property(custom, "Coverage", unreal.MaterialProperty.MP_OPACITY)
    mel.connect_material_property(custom, "Shade", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    nearer = custom_node(m, "return Away * 0.0005 * lerp(1.0, -1.0, smoothstep(0.22, 0.32, abs(dot(normalize(Away), normalize(Up)))));", [
        ("Away", node(m, unreal.MaterialExpressionWorldPosition, -900, 500, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS)),
        ("Up", node(m, unreal.MaterialExpressionVertexNormalWS, -900, 600))], -400, 500, description="GrudgeLap veil")
    mel.connect_material_property(nearer, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def land_material():
    """The real land round the circuit (the Godot version's RealLand, 0.37): Jackson Hole's satellite image on the mesh's
    UV, turning to the plain's green by the export's rim weight (vertex colour B) where it meets the game's terrain,
    the sky's share (G) as its ambient occlusion. The export's vertex colours are the land's light, not its paint:
    multiplied in as the glTF parents do, they turned the mountains pink. The sun's visibility (R) stays out: the
    virtual shadow maps cast the mountains' own shadows here, where the Godot version's shadow maps end at 350 m.
    """
    path = f"{GAME}/Materials/M_Land"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    material = asset_tools.create_asset("M_Land", f"{GAME}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    albedo = import_texture("GrudgeLap", "jackson_albedo", "colour",
                            path=os.path.join(ROOT, "..", "game", "assets", "terrain", "jackson_albedo.jpg"))
    # 5120 texels square: Unreal builds no mip chain for a texture that is not a power of two, and the far land then
    # shimmered; stretched to 8192 it has one.
    try:
        albedo.set_editor_property("power_of_two_mode", unreal.TexturePowerOfTwoSetting.STRETCH_TO_POWER_OF_TWO)
        eal.save_loaded_asset(albedo)
    except Exception as error:  # an engine without the setting draws it without mips
        log(f"land albedo: {error}")

    def node(cls, x, y, **props):
        made = mel.create_material_expression(material, cls, x, y)
        for key, value in props.items():
            made.set_editor_property(key, value)
        return made

    image = node(unreal.MaterialExpressionTextureSample, -900, -300, texture=albedo,
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    mel.connect_material_expressions(node(unreal.MaterialExpressionTextureCoordinate, -1100, -300), "", image, "UVs")
    # M_Ground's meadow (the aerial scan under its tint) averages this linear colour.
    plain = node(unreal.MaterialExpressionConstant3Vector, -900, -500, constant=unreal.LinearColor(0.09, 0.12, 0.03, 1.0))
    vertex = linear_vertex_colour(material, -900, 0)
    rim = node(unreal.MaterialExpressionComponentMask, -600, 0, r=False, g=False, b=True, a=False)
    mel.connect_material_expressions(vertex, "", rim, "")
    sky = node(unreal.MaterialExpressionComponentMask, -600, 150, r=False, g=True, b=False, a=False)
    mel.connect_material_expressions(vertex, "", sky, "")
    colour = node(unreal.MaterialExpressionLinearInterpolate, -300, -300)
    mel.connect_material_expressions(plain, "", colour, "A")
    mel.connect_material_expressions(image, "RGB", colour, "B")
    mel.connect_material_expressions(rim, "", colour, "Alpha")
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(node(unreal.MaterialExpressionConstant, -300, 0, r=0.95), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(node(unreal.MaterialExpressionConstant, -300, 100, r=0.3), "", unreal.MaterialProperty.MP_SPECULAR)
    mel.connect_material_property(sky, "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mel.recompile_material(material)
    eal.save_loaded_asset(material)
    return material


def dress_track(actors):
    # Terrain UVs span the 5 km ground (world * 0.0002 + 0.5); road UVs run 0..1 across 11 m and in metres along;
    # shoulder strips run 0..1 across 2.2 m. Tile sizes are the scans' real ones (Poly Haven "dimensions").
    # Mean linear albedos measured from the scans: asphalt 0.10 (kept), the aerial grass (0.17, 0.12, 0.03) is a
    # dry yellow; the tint turns it to a meadow's (0.09, 0.12, 0.03).
    ground = surface_material("M_Ground", "aerial_grass_rock", 5000 / 15.0, 5000 / 15.0, tint=(0.5, 1.0, 1.3), macro=23.0, wet={"dark": 0.3, "rough": 0.55}, hues=True)
    # The road's wear sheet is the game's own (tools/make-road-wear.py); the road mesh carries its UV2 and the
    # vertex colours of the slabs, wheel tracks, patches and potholes.
    wear = import_texture("GrudgeLap", "road_wear", "colour", path=os.path.join(ROOT, "..", "game", "assets", "textures", "road_wear.png"))
    # Anti-tiling (0.13): the asphalt scan sampled again a quarter turn round and blended in by a slow noise, a 57 m
    # brightness wobble on top, and the wear decals (road_decals) over it all. Wet under the weather, with puddles.
    asphalt = surface_material("M_Asphalt", "asphalt_02", 11.0 / 3.0, 1 / 3.0, tint=(0.9, 0.9, 0.9), macro=19.0, vertex_colour=True, wear=wear,
                               anti_tiling=True, wet={"dark": 0.5, "puddles": True})
    # The painted stones of the Godot version's verge (0.74; 0.13-0.73 a red-brown mud scan; the grass path read as lawn).
    verge = shoulder_material()
    # The earthworks (the fork hill, the cuttings' walls) are bare earth in the game: its TerrainEarth mesh shares
    # the terrain's UVs (5 km across), so the scan tiles every 4 m there. Compacted grey-brown dirt (0.74), as the Godot
    # game's cuttings (Ground067 since 0.36): the mud scan tinted red-brown read as orange clay hills beside the road, the
    # dirt scan at its own shade as dunes of sand.
    earth = surface_material("M_Earth", "dirt_floor", 5000 / 4.0, 5000 / 4.0, tint=(0.62, 0.58, 0.52), macro=23.0)
    land = land_material() if "Land" in actors else None
    grating = grating_material() if any(label.startswith("LoopDeck-") for label in actors) else None
    # The road's paint (0.77): the export's white and yellow, its roughness as the export gives it (0.70 the lines, 0.65 the
    # edge lines), with the glass beads' retroreflection at night (M_RoadPaint).
    paints = {}
    for key, roughness in (("Lines", 0.70), ("Edges", 0.65)):
        paints[key] = asset_tools.create_asset(f"MI_RoadPaint_{key}", f"{GAME}/Materials", unreal.MaterialInstanceConstant,
                                               unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(paints[key], NIGHT["paint"])
        mel.set_material_instance_scalar_parameter_value(paints[key], "Roughness", roughness)
        mel.update_material_instance(paints[key])
        eal.save_loaded_asset(paints[key])
    for label, actor in actors.items():
        material = ground if label == "Terrain" else earth if label == "TerrainEarth" else asphalt if label.startswith("Road-") else verge if label.startswith("Shoulder-") else land if label == "Land" else grating if label.startswith("LoopDeck-") else None
        if label.startswith("Lines-") or label.startswith("EdgeLines-"):
            material = paints["Edges" if label.startswith("EdgeLines-") else "Lines"]
        if material is None:
            continue
        for component in mesh_components(actor):
            for slot in range(component.get_num_materials()):
                component.set_material(slot, material)
            if label in ("Terrain", "TerrainEarth", "Land"):
                # A mesh distance field spans at most a few hundred voxels, 25 to 50 m each across the 6 km terrain:
                # Lumen's software tracing then saw the 1.4 m roadside ditches as inside the ground and left them
                # black. The sun's shadows come from virtual shadow maps either way.
                component.set_editor_property("affect_distance_field_lighting", False)
    log("track dressed")


# ---- photoscanned plants and rocks -----------------------------------------------------------------------

def poly_haven_meshes(name, foliage_pipeline):
    """The model's meshes. Poly Haven's grass and shrub files hold several variants side by side; each is its
    own mesh around its own origin (the pipeline does not bake node transforms), so each can be scattered.

    The <model>_ue.gltf copy is imported: prepare_foliage.py (run by build.cmd) gives its leaves and blades an
    RGBA base colour and alpha testing, which Nanite can draw.
    """
    dest = f"{GAME}/PolyHaven/{name}"
    meshes = assets_in(dest, "StaticMesh")
    if not meshes:
        folder = os.path.join(POLYHAVEN, "models", name)
        gltf = next((f for f in os.listdir(folder) if f.endswith("_ue.gltf")), None)
        if gltf is None:
            log(f"missing prepared Poly Haven model {name} (fetch_polyhaven.py, then prepare_foliage.py)")
            return None
        task = unreal.AssetImportTask()
        task.filename = os.path.join(folder, gltf)
        task.destination_path = dest
        task.automated = True
        task.replace_existing = True
        task.save = True
        options = unreal.InterchangePipelineStackOverride()
        options.set_editor_property("override_pipelines", [foliage_pipeline, GLTF_MATERIALS])
        task.options = options
        asset_tools.import_asset_tasks([task])
        meshes = assets_in(dest, "StaticMesh")
    log(f"{name}: {[m.get_name() for m in meshes]}")
    return meshes


def instanced(label, mesh, transforms, shadows=True, cull=0, ray_traced=True):
    """One actor holding every instance of a mesh (an instanced static mesh component); instances past cull
    centimetres are not drawn (0: always drawn). ray_traced=False keeps them out of the ray-tracing scene (0.74):
    the quarter of a million grass tufts would cost more to keep there than they give to reflections or bounce
    light (Lumen warns above 100 000 instances)."""
    actor = actor_sub.spawn_actor_from_class(unreal.Actor, unreal.Vector(0, 0, 0))
    actor.set_actor_label(label)
    actor.set_folder_path("GrudgeLap/Foliage")
    handles = subobjects.k2_gather_subobject_data_for_instance(actor)
    # Hierarchical (0.76): the instances sit in a cluster tree culled as a whole, where the plain instanced component's
    # quarter of a million grass tufts were culled one by one (the render thread waited 5-7 ms a frame on visibility).
    params = unreal.AddNewSubobjectParams(parent_handle=handles[0], new_class=unreal.HierarchicalInstancedStaticMeshComponent)
    handle, reason = subobjects.add_new_subobject(params)
    component = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle))
    if component is None:
        raise RuntimeError(f"could not add an instanced mesh component: {reason}")
    component.set_static_mesh(mesh)
    # Static (0.74): the scattered plants and rocks never move. Measured: no change in the frame time (the grass stays
    # among the scene's dynamic instances, 230 000 of them, for its wind; the render thread waits 5-7 ms on visibility).
    component.set_mobility(unreal.ComponentMobility.STATIC)
    component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    component.set_editor_property("cast_shadow", shadows)
    if not ray_traced:
        component.set_editor_property("visible_in_ray_tracing", False)
    component.add_instances(transforms, False, True)
    if cull:
        component.set_cull_distances(0, cull)
    log(f"{label}: {len(transforms)} instances of {mesh.get_name()}")
    return actor


def transform(position, yaw_degrees, scale, sink=0.0):
    location = to_unreal(position)
    location.z -= sink
    return unreal.Transform(location=location, rotation=unreal.Rotator(0.0, 0.0, yaw_degrees), scale=unreal.Vector(scale, scale, scale))


def godot_transform(t):
    """An instance transform the export wrote (Godot's basis columns and origin, metres) as Unreal's: the importer maps
    Godot's (x, y, z) to Unreal's (x, z, y), so the basis is conjugated by that swap and the origin swapped and scaled.
    Plain Python: the editor's Python has no numpy."""
    columns = [(t[0], t[1], t[2]), (t[3], t[4], t[5]), (t[6], t[7], t[8])]
    # Swap y and z in each column, then swap the second and third columns.
    swapped = [(c[0], c[2], c[1]) for c in columns]
    axes = [swapped[0], swapped[2], swapped[1]]
    scale = [math.sqrt(sum(v * v for v in a)) for a in axes]
    unit = [tuple(v / max(s, 1e-9) for v in a) for a, s in zip(axes, scale)]
    rotation = unreal.MathLibrary.make_rotation_from_axes(unreal.Vector(*unit[0]), unreal.Vector(*unit[1]), unreal.Vector(*unit[2]))
    origin = (t[9] * 100.0, t[11] * 100.0, t[10] * 100.0)
    return unreal.Transform(unreal.Vector(*origin), rotation, unreal.Vector(*scale))


def place_instanced(placements, actors):
    """The fences, the power poles and the marker posts (0.76): the export carries each kind as placements of one template
    mesh (Instanced-<n>, WorldExport); they are instanced here with that mesh and its material, the marker posts'
    reflectors in their amber (right) and white (left), and each pair of neighbouring poles strung with the three wires
    the game draws, parabolas of 0.9 m sag between the insulators (PowerLineBuilder: 9.72 m up, 1.05 m apart), out of
    one-metre pieces of the export's Instanced-Wire. The templates go once placed."""
    entries = placements.get("instanced", [])
    templates = {}
    for label, actor in actors.items():
        if label.startswith("Instanced-"):
            components = actor.get_components_by_class(unreal.StaticMeshComponent)
            if components:
                c = components[0]
                templates[label] = (c.get_editor_property("static_mesh"), [c.get_material(i) for i in range(c.get_num_materials())])
    counts = {}
    tints = {}

    def tinted(material, colour, key):
        # The reflector's plate in its colour (0.77: on M_Reflector, which returns the player's beams at night; it keeps the
        # export's finish, so the day's posts are as they were).
        if key not in tints:
            instance = asset_tools.create_asset(f"MI_Reflector_{key}", f"{GAME}/Materials", unreal.MaterialInstanceConstant,
                                                unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(instance, NIGHT.get("reflector") or material)
            try:
                mel.set_material_instance_vector_parameter_value(instance, "Tint" if NIGHT.get("reflector") else "BaseColorFactor",
                                                                 unreal.LinearColor(*colour, 1.0))
            except Exception:
                pass
            mel.update_material_instance(instance)
            eal.save_loaded_asset(instance)
            tints[key] = instance
        return tints[key]

    for n, entry in enumerate(entries):
        mesh, materials = templates.get(entry["mesh"], (None, None))
        if mesh is None:
            continue
        group = entry["group"]
        transforms = [godot_transform(t) for t in entry["transforms"]]
        colours = entry.get("colours")
        sets = [(transforms, None)]
        if colours:
            amber = [tr for tr, c in zip(transforms, colours) if c[1] < 0.8]
            white = [tr for tr, c in zip(transforms, colours) if c[1] >= 0.8]
            sets = [(amber, ("amber", (1.0, 0.31, 0.007))), (white, ("white", (0.89, 0.89, 0.89)))]
        for part, (subset, tint) in enumerate(sets):
            if not subset:
                continue
            actor = instanced(f"{group}{n}_{part}", mesh, subset, cull=70000 if group != "PowerLines" else 250000,
                              ray_traced=group == "PowerLines")
            for component in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
                for slot, material in enumerate(materials):
                    if material is not None:
                        component.set_material(slot, tinted(material, tint[1], tint[0]) if tint else material)
                if tint:
                    # A reflector's glow at night is not a light: Lumen leaves it out (0.77).
                    component.set_editor_property("affect_dynamic_indirect_lighting", False)
            counts[group] = counts.get(group, 0) + len(subset)

    # The wires between neighbouring poles, in the order the export lists them along each line.
    wire = templates.get("Instanced-Wire")
    poles = [t for entry in entries if entry["group"] == "PowerLines" for t in entry["transforms"]]
    pieces = []
    if wire is not None and poles:
        def add(u, v, s=1.0):
            return [x + y * s for x, y in zip(u, v)]

        for a, b in zip(poles, poles[1:]):
            if math.dist(a[9:12], b[9:12]) > 55.0 * 1.5:
                continue
            for across in (-1.05, 0.0, 1.05):
                # The insulator's top in each pole's frame: x along the line, y up, z across (Godot's).
                ends = [add(add(list(t[9:12]), t[3:6], 9.72), t[6:9], across) for t in (a, b)]
                points = []
                for i in range(17):
                    f = i / 16.0
                    p = add(ends[0], [e1 - e0 for e0, e1 in zip(ends[0], ends[1])], f)
                    p[1] -= 0.9 * 4.0 * f * (1.0 - f)
                    points.append(p)
                for p0, p1 in zip(points, points[1:]):
                    u0 = (p0[0] * 100.0, p0[2] * 100.0, p0[1] * 100.0)
                    u1 = (p1[0] * 100.0, p1[2] * 100.0, p1[1] * 100.0)
                    direction = unreal.Vector(u1[0] - u0[0], u1[1] - u0[1], u1[2] - u0[2])
                    length = math.dist(u0, u1) / 100.0
                    middle = unreal.Vector((u0[0] + u1[0]) / 2.0, (u0[1] + u1[1]) / 2.0, (u0[2] + u1[2]) / 2.0)
                    # The template is a metre of wire along Godot's +Y, which is Unreal's +Z.
                    rotation = unreal.MathLibrary.make_rot_from_z(direction)
                    pieces.append(unreal.Transform(middle, rotation, unreal.Vector(1.0, 1.0, length)))
        if pieces:
            actor = instanced("PowerLineWires", wire[0], pieces, cull=250000, shadows=False, ray_traced=False)
            for component in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
                for slot, material in enumerate(wire[1]):
                    if material is not None:
                        component.set_material(slot, material)
    for label in [label for label in actors if label.startswith("Instanced-")]:
        destroy_with_children(actors[label])
    log(f"instanced dressing: {counts}, {len(pieces)} wire pieces")


WIND_HLSL = """struct FGlpWind
{
    float Hash(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return frac((p3.x + p3.y) * p3.z);
    }
    float Value(float2 p)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        float2 u = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash(i), Hash(i + float2(1, 0)), u.x), lerp(Hash(i + float2(0, 1)), Hash(i + float2(1, 1)), u.x), u.y);
    }
};
FGlpWind W;
// Godot's wind (wind.gdshaderinc) on its (x, z) plane, which is Unreal's (x, y): downwind to -x and -z there.
const float2 Dir = float2(-0.944, -0.330);
float2 p = Origin.xy / 100.0;
float2 across = float2(-Dir.y, Dir.x);
float along = dot(p, Dir) - 4.5 * 1.3 * T;
float side = dot(p, across);
float n = W.Value(float2(along / 24.0, side / 70.0)) * 0.65 + W.Value(float2(along / 8.0, side / 18.0) + 17.0) * 0.35;
float gust = smoothstep(0.38, 0.82, n);
float flutter = sin(T * 6.3 + dot(p, float2(1.7, 2.3))) * (0.3 + 0.7 * gust);
float lean = (0.06 + 0.22 * gust + 0.05 * flutter) / max(Stiffness, 0.1);
// The plant's own height at this instance's scale; the tip leans lean times it, the foot stays put.
float tall = max(Height * length(Up), 1.0);
float h = saturate(Offset.z / tall);
return float3(Dir.x, Dir.y, 0.0) * (lean * h * h * tall);"""


def add_wind(material):
    """Adds the ground's wind (WIND_HLSL) to a material's world position offset: each vertex leans downwind by the square
    of its height over the instance's foot, as a share of the plant's height (scalar parameters WindHeight, cm, the
    mesh's height before the instance's scale, and WindStiffness, 1 for the grass as Godot's tufts, 9 for a tree as its
    impostors). The instance's foot and scale come from the local position in instance space taken to the world."""
    mp = unreal.MaterialProperty

    def expression(cls, x, y):
        return mel.create_material_expression(material, cls, x, y)

    local = expression(unreal.MaterialExpressionLocalPosition, -1600, 1400)
    offset = expression(unreal.MaterialExpressionTransform, -1350, 1400)
    offset.set_editor_property("transform_source_type", unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL)
    offset.set_editor_property("transform_type", unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    mel.connect_material_expressions(local, "", offset, "")
    unit = expression(unreal.MaterialExpressionConstant3Vector, -1600, 1550)
    unit.set_editor_property("constant", unreal.LinearColor(0.0, 0.0, 1.0, 1.0))
    up = expression(unreal.MaterialExpressionTransform, -1350, 1550)
    up.set_editor_property("transform_source_type", unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL)
    up.set_editor_property("transform_type", unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    mel.connect_material_expressions(unit, "", up, "")
    where = expression(unreal.MaterialExpressionWorldPosition, -1350, 1250)
    foot = expression(unreal.MaterialExpressionSubtract, -1100, 1300)
    mel.connect_material_expressions(where, "", foot, "A")
    mel.connect_material_expressions(offset, "", foot, "B")
    time = expression(unreal.MaterialExpressionTime, -1100, 1700)
    stiffness = expression(unreal.MaterialExpressionScalarParameter, -1100, 1800)
    stiffness.set_editor_property("parameter_name", "WindStiffness")
    stiffness.set_editor_property("default_value", 1.0)
    height = expression(unreal.MaterialExpressionScalarParameter, -1100, 1900)
    height.set_editor_property("parameter_name", "WindHeight")
    height.set_editor_property("default_value", 45.0)
    custom = expression(unreal.MaterialExpressionCustom, -800, 1500)
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("description", "GrudgeLap wind")
    custom.set_editor_property("code", WIND_HLSL)
    inputs = []
    for name in ("Origin", "Offset", "Up", "T", "Stiffness", "Height"):
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        inputs.append(entry)
    custom.set_editor_property("inputs", inputs)
    for source, name in ((foot, "Origin"), (offset, "Offset"), (up, "Up"), (time, "T"), (stiffness, "Stiffness"), (height, "Height")):
        mel.connect_material_expressions(source, "", custom, name)
    existing = mel.get_material_property_input_node(material, mp.MP_WORLD_POSITION_OFFSET)
    if existing is not None:
        total = expression(unreal.MaterialExpressionAdd, -500, 1500)
        mel.connect_material_expressions(existing, "", total, "A")
        mel.connect_material_expressions(custom, "", total, "B")
        mel.connect_material_property(total, "", mp.MP_WORLD_POSITION_OFFSET)
    else:
        mel.connect_material_property(custom, "", mp.MP_WORLD_POSITION_OFFSET)
    mel.recompile_material(material)


def windy(parent, copies):
    """A copy of a scanned plant's material chain whose master carries the wind (add_wind): a master is duplicated and
    given it, a material instance duplicated onto the windy copy of its own parent, so every parameter the glTF import
    set on the way stays. The engine's Interchange content itself is left alone."""
    key = parent.get_path_name()
    if key in copies:
        return copies[key]
    name = f"W_{parent.get_name()}"
    path = f"{GAME}/Materials/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    copy = asset_tools.duplicate_asset(name, f"{GAME}/Materials", parent)
    if isinstance(copy, unreal.Material):
        add_wind(copy)
    else:
        mel.set_material_instance_parent(copy, windy(parent.get_editor_property("parent"), copies))
        mel.update_material_instance(copy)
    eal.save_loaded_asset(copy)
    copies[key] = copy
    return copy


# The wind's share by kind of plant (label prefix of scatter()'s actors): stiffness as Godot's (1 for the tufts, 9 for the
# trees; the bushes between), and how far out it is drawn (cm), past which the plant stands still.
WIND_KINDS = {"Grass": (1.0, 3000), "Sage": (3.0, 3000), "Bushes": (3.0, 5000), "Trees": (9.0, 15000), "Wood": (9.0, 15000)}


def wind_on_plants():
    """The plants scatter() placed lean and sway in the wind (0.76). Each scanned material on their components gives way to
    a windy copy (W_<kind>_<name>, made afresh with every build in the level's materials folder): a duplicate of the
    scanned instance, so it keeps the import's textures and factors, on a windy copy of its parent chain (windy), told the
    tallest of its meshes' heights and the kind's stiffness. The sage's tinted copies move onto the windy copy of their
    scanned material. The scanned materials themselves, kept between builds with the Poly Haven imports, stay as imported:
    a build that reparented them left them pointing at copies the next build deletes. The components evaluate the offset
    only near the eye and keep their virtual shadow pages (the shadows hold still: a swaying shadow would invalidate them
    every frame)."""
    copies = {}
    plants = {}   # (scanned material, kind) -> [scanned material, kind, tallest mesh in cm]
    uses = []     # (component, slot, key, the sage's tinted copy or None)
    for actor in actor_sub.get_all_level_actors():
        label = actor.get_actor_label()
        kind = next((k for k in WIND_KINDS if label.startswith(k)), None)
        if kind is None:
            continue
        distance = WIND_KINDS[kind][1]
        for component in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh = component.get_editor_property("static_mesh")
            tall = mesh.get_bounds().box_extent.z * 2.0 if mesh else 45.0
            for setting, value in (("world_position_offset_disable_distance", distance), ("evaluate_world_position_offset", True),
                                   ("shadow_cache_invalidation_behavior", unreal.ShadowCacheInvalidationBehavior.RIGID)):
                try:
                    component.set_editor_property(setting, value)
                except Exception as error:  # a renamed setting must not stop the build
                    log(f"wind {setting}: {error}")
            for slot in range(component.get_num_materials()):
                material = component.get_material(slot)
                if not isinstance(material, unreal.MaterialInstanceConstant):
                    continue
                sage = material if material.get_name().startswith("MI_Sage_") else None
                scanned = material.get_editor_property("parent") if sage else material
                if not isinstance(scanned, unreal.MaterialInstanceConstant) or scanned.get_editor_property("parent") is None:
                    continue
                key = (scanned.get_path_name(), kind)
                entry = plants.setdefault(key, [scanned, kind, 0.0])
                entry[2] = max(entry[2], tall)
                uses.append((component, slot, key, sage))
    made = {}
    for key, (scanned, kind, tall) in plants.items():
        name = f"W_{kind}_{scanned.get_name()}"
        path = f"{GAME}/Materials/{name}"
        if eal.does_asset_exist(path):
            eal.delete_asset(path)
        copy = asset_tools.duplicate_asset(name, f"{GAME}/Materials", scanned)
        mel.set_material_instance_parent(copy, windy(scanned.get_editor_property("parent"), copies))
        mel.set_material_instance_scalar_parameter_value(copy, "WindStiffness", WIND_KINDS[kind][0])
        mel.set_material_instance_scalar_parameter_value(copy, "WindHeight", max(tall, 10.0))
        mel.update_material_instance(copy)
        eal.save_loaded_asset(copy)
        made[key] = copy
    moved = set()
    for component, slot, key, sage in uses:
        if sage is None:
            component.set_material(slot, made[key])
        elif sage.get_path_name() not in moved:
            moved.add(sage.get_path_name())
            mel.set_material_instance_parent(sage, made[key])
            mel.update_material_instance(sage)
            eal.save_loaded_asset(sage)
    log(f"wind: {len(made)} windy material(s) for {len(uses)} slot(s), {len(moved)} sage tint(s) moved, {len(copies)} windy parent(s)")


def scatter(placements, extra, actors):
    foliage = pipeline("/Interchange/Pipelines/DefaultGLTFAssetsPipeline", "Foliage",
                       {"combine_static_meshes_behavior": unreal.InterchangeCombineStaticMeshesBehavior.DO_NOT_COMBINE,
                        "build_nanite": True, "collision": False},
                       {"bake_meshes": False})
    meshes = {name: poly_haven_meshes(name, foliage) or [] for name in
              ("grass_medium_01", "grass_medium_02", "shrub_02", "shrub_03", "shrub_04", "island_tree_02",
               "tree_small_02", "jacaranda_tree", "rock_07", "rock_09", "boulder_01")}

    # Alpha-tested leaves and blades lose coverage as Nanite simplifies them with distance, until a tree 80 m away
    # is bare branches; preserving the area keeps the canopy.
    preserved = 0
    for name in ("grass_medium_01", "grass_medium_02", "shrub_02", "shrub_03", "shrub_04", "island_tree_02",
                 "tree_small_02", "jacaranda_tree"):
        for mesh in meshes[name]:
            settings = mesh.get_editor_property("nanite_settings")
            if settings.shape_preservation != unreal.NaniteShapePreservation.PRESERVE_AREA:
                settings.shape_preservation = unreal.NaniteShapePreservation.PRESERVE_AREA
                mesh.modify()
                mesh.set_editor_property("nanite_settings", settings)
                # Setting a struct property does not mark the package dirty; save it regardless.
                eal.save_loaded_asset(mesh, False)
                preserved += 1

    # Alpha testing against mipmaps that average the cut-out away: a leaf texture with 24 % coverage drops below
    # the 0.5 cut-off a few mips down, and every tree past 30 m stood bare. Scaling each mip's alpha to keep the
    # coverage of the cut-off holds the canopy at any distance.
    for name in ("grass_medium_01", "grass_medium_02", "shrub_02", "shrub_03", "shrub_04", "island_tree_02",
                 "tree_small_02", "jacaranda_tree"):
        for texture in assets_in(f"{GAME}/PolyHaven/{name}", "Texture2D", "_alpha"):
            if not texture.get_editor_property("do_scale_mips_for_alpha_coverage"):
                texture.set_editor_property("do_scale_mips_for_alpha_coverage", True)
                texture.set_editor_property("alpha_coverage_thresholds", unreal.Vector4(0.0, 0.0, 0.0, 0.5))
                eal.save_loaded_asset(texture)

    log(f"Nanite area preservation set on {preserved} foliage mesh(es)")

    def place(label, choices, spots, cull=0, ray_traced=True):
        """choices: (mesh, scale, weight); spots: (position, yaw degrees, scale, sink cm). One component per mesh."""
        sets = {}
        weights = [w for _, _, w in choices]
        for position, yaw, scale, sink in spots:
            mesh, base, _ = rng.choices(choices, weights)[0]
            sets.setdefault(mesh.get_path_name(), (mesh, []))[1].append(transform(position, yaw, base * scale, sink))
        for i, (mesh, transforms) in enumerate(sets.values()):
            instanced(f"{label}{i}", mesh, transforms, cull=cull, ray_traced=ray_traced)

    # 22 scanned tufts of 10 to 40 cm; the meadow takes them at 1 to 2.8 times (prepare_scatter.py).
    grass = [(m, 1.0, 1.0) for m in meshes["grass_medium_01"] + meshes["grass_medium_02"]]
    # The grass now lines every road (a quarter of a million tufts); a tuft under a metre tall is gone to the eye
    # long before 300 m, so it is not drawn beyond.
    if grass:
        place("Grass", grass, [((x, y, z), math.degrees(yaw), scale, 2.0) for x, y, z, yaw, scale in extra["grass"]], cull=30000, ray_traced=False)

    for kind in ("rock_07", "rock_09", "boulder_01"):
        if meshes[kind]:
            place(f"Rocks-{kind}", [(meshes[kind][0], 1.0, 1.0)],
                  [(r["position"], math.degrees(r["yaw"]), r["scale"], 0.0) for r in extra["rocks"] if r["kind"] == kind])

    # The game's trees are 10 to 12 m. The jacaranda scan is a 19.5 m tree and shrinks; the two small scans
    # (3.4 and 4.6 m) grow, which looks right from the road but would not up close.
    trees = [(m, s, w) for ms, s, w in ((meshes["jacaranda_tree"], 0.62, 3.0), (meshes["tree_small_02"], 2.4, 2.0),
                                        (meshes["island_tree_02"], 3.0, 1.0)) for m in ms[:1]]
    spots = [(p["position"], rng.uniform(0, 360), rng.uniform(0.9, 1.15), 10.0) for p in placements["props"] if p["kind"] == "Tree"]
    spots += [(t["position"], t["yaw"], t["scale"], 10.0) for t in extra["trees"]]
    if trees:
        place("Trees", trees, spots)

    # The wood beyond the fields (FoliageBuilder.BuildForest): the game's placements of its card trees, stood here
    # as the scanned trees at the game's sizes, not drawn beyond two and a half kilometres. The one-of-each
    # template meshes the file carries for other importers (ForestVariant-<n>) and the empty Forest node go.
    wood = placements.get("forest", [])
    if trees and wood:
        place("Wood", trees, [((x, y, z), math.degrees(yaw), sx, 10.0) for x, y, z, yaw, sx, sy, variant in wood], cull=250000)
    for label in [label for label in actors if label.startswith("ForestVariant-") or label == "Forest"]:
        destroy_with_children(actors[label])

    bushes = [(m, s, 1.0) for ms, s in ((meshes["shrub_02"], 1.0), (meshes["shrub_03"], 2.5), (meshes["shrub_04"], 2.0)) for m in ms]
    if bushes:
        place("Bushes", bushes, [(b["position"], b["yaw"], b["scale"], 3.0) for b in extra["bushes"]], cull=80000, ray_traced=False)
    # Sagebrush along every road (0.76, prepare_scatter.sagebrush): the same scanned shrubs, small and in the sage's
    # grey-green (their materials tinted on the instances' components), out to 300 m from the eye.
    if bushes and extra.get("sage"):
        before = {a.get_actor_label() for a in actor_sub.get_all_level_actors()}
        place("Sage", bushes, [(b["position"], b["yaw"], b["scale"], 3.0) for b in extra["sage"]], cull=30000, ray_traced=False)
        sage_tint = unreal.LinearColor(0.62, 0.70, 0.58, 1.0)
        tinted = {}
        for actor in actor_sub.get_all_level_actors():
            if not actor.get_actor_label().startswith("Sage") or actor.get_actor_label() in before:
                continue
            for component in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
                for slot in range(component.get_num_materials()):
                    source = component.get_material(slot)
                    if not isinstance(source, unreal.MaterialInstance):
                        continue
                    if source.get_name() not in tinted:
                        try:
                            factor = mel.get_material_instance_vector_parameter_value(source, "BaseColorFactor")
                        except Exception:
                            continue
                        copy = asset_tools.create_asset(f"MI_Sage_{source.get_name()}", f"{GAME}/Materials",
                                                        unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
                        mel.set_material_instance_parent(copy, source)
                        mel.set_material_instance_vector_parameter_value(copy, "BaseColorFactor", unreal.LinearColor(
                            factor.r * sage_tint.r, factor.g * sage_tint.g, factor.b * sage_tint.b, factor.a))
                        mel.update_material_instance(copy)
                        eal.save_loaded_asset(copy)
                        tinted[source.get_name()] = copy
                    component.set_material(slot, tinted[source.get_name()])
        log(f"sagebrush: {len(extra['sage'])} bushes, {len(tinted)} tinted material(s)")

    wind_on_plants()

    # The scanned trees stand where the game's leaf-card trees stood; those go.
    removed = [label for label in actors if label.startswith("Tree-")]
    for label in removed:
        destroy_with_children(actors[label])
    log(f"{len(removed)} of the game's trees removed")


# ---- materials -------------------------------------------------------------------------------------------

USAGES = (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)


def multiply_vertex_colour(material, prop):
    """The colour feeding prop (base colour, or emissive for an unlit material) times the vertex colour."""
    source = mel.get_material_property_input_node(material, prop)
    colour = linear_vertex_colour(material, -500, -200)
    if source is None:
        mel.connect_material_property(colour, "", prop)
        return
    output = mel.get_material_property_input_node_output_name(material, prop)
    product = mel.create_material_expression(material, unreal.MaterialExpressionMultiply, -250, -200)
    mel.connect_material_expressions(source, output, product, "A")
    mel.connect_material_expressions(colour, "", product, "B")
    mel.connect_material_property(product, "", prop)


def screen_units_emissive(material):
    """The emissive in the screen's light units (Eye Adaptation Inverse). The level's exposure is fixed for
    sunlight, under which the glow the game gives its lamps and the colour of its unshaded surfaces came out
    black; the screen's units give them the brightness they have in the Godot version."""
    prop = unreal.MaterialProperty.MP_EMISSIVE_COLOR
    source = mel.get_material_property_input_node(material, prop)
    if source is None:
        return
    output = mel.get_material_property_input_node_output_name(material, prop)
    screen = mel.create_material_expression(material, unreal.MaterialExpressionEyeAdaptationInverse, -150, -350)
    mel.connect_material_expressions(source, output, screen, "")
    mel.connect_material_property(screen, "", prop)


def vertex_colour_parent(parent, copies):
    """A /Game copy of an Interchange glTF parent (an MI_* instance and its M_* base) that multiplies in the
    vertex colour and carries the usage flags this scene needs.

    Godot writes the car's paint, the road lines and the signs as vertex colours. Interchange imports them onto the
    meshes but leaves them out of the materials (InterchangeGltfTranslator works out bUseVertexColor and never
    passes it on), which turns the red car white and the yellow centre line white. glTF defines the base colour
    as the factor times the texture times the vertex colour, so the copies do exactly that. Their glow is given in
    the screen's units (screen_units_emissive).
    """
    name = parent.get_name()
    if name in copies:
        return copies[name]
    base = parent.get_base_material()
    base_name = f"{base.get_name()}_VertexColour"
    path = f"{GAME}/Materials/{base_name}"
    if base_name not in copies and eal.does_asset_exist(path):
        copies[base_name] = eal.load_asset(path)   # made by the level's build; the cars come later (world/cars.py)
    if base_name not in copies:
        material = eal.duplicate_asset(base.get_path_name().split(".")[0], path)
        lit = material.get_editor_property("shading_model") != unreal.MaterialShadingModel.MSM_UNLIT
        multiply_vertex_colour(material, unreal.MaterialProperty.MP_BASE_COLOR if lit else unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        screen_units_emissive(material)
        for usage in USAGES:
            mel.set_material_usage(material, usage)
        mel.recompile_material(material)
        eal.save_loaded_asset(material)
        copies[base_name] = material
    if parent == base:
        copies[name] = copies[base_name]
        return copies[name]
    path = f"{GAME}/Materials/{name}_VertexColour"
    if eal.does_asset_exist(path):
        copies[name] = eal.load_asset(path)
        return copies[name]
    instance = eal.duplicate_asset(parent.get_path_name().split(".")[0], path)
    mel.set_material_instance_parent(instance, copies[base_name])
    mel.update_material_instance(instance)
    eal.save_loaded_asset(instance)
    copies[name] = instance
    return instance


def prepare_materials():
    """Readies every material this scene imported or made for how the render draws it.

    The track and the scans are Nanite meshes and the scans are drawn by instanced components; a material needs
    the matching usage flags. The editor sets them the moment it meets such a mesh, but a -game render cannot save
    a material and draws the default material instead, so the flags are set and saved here: on this scene's own
    materials, on the vertex-colour copies of the glTF parents the track's instances move to, and as overrides on
    the scans' instances (their parents live in the engine's Interchange content).
    """
    copies = {}
    counts = {"materials": 0, "track instances": 0, "scan instances": 0}
    for root in ("/Game/GrudgeLap/Materials", "/Game/Track", "/Game/Cars", "/Game/GrudgeLap/PolyHaven"):
        for path in eal.list_assets(root, recursive=True):
            kind = str(eal.find_asset_data(path).asset_class_path.asset_name)
            if kind == "Material" and root == "/Game/GrudgeLap/Materials":
                if "/M_Decal_" in path:
                    continue   # decals are neither Nanite nor instanced (the rain's streaks are instanced since 0.76)
                material = eal.load_asset(path)
                if material.get_editor_property("material_domain") != unreal.MaterialDomain.MD_SURFACE:
                    continue   # the stars (0.77) are a post-process material
                # Additive too (the lamps' glow, 0.77): Nanite draws no translucency.
                translucent = material.get_editor_property("blend_mode") not in (unreal.BlendMode.BLEND_OPAQUE, unreal.BlendMode.BLEND_MASKED)
                for usage in USAGES[1:] if translucent else USAGES:
                    mel.set_material_usage(material, usage)
                mel.recompile_material(material)
                eal.save_loaded_asset(material)
                counts["materials"] += 1
            elif kind == "MaterialInstanceConstant" and root in ("/Game/Track", "/Game/Cars"):
                instance = eal.load_asset(path)
                mel.set_material_instance_parent(instance, vertex_colour_parent(instance.get_editor_property("parent"), copies))
                mel.update_material_instance(instance)
                eal.save_loaded_asset(instance)
                counts["track instances"] += 1
            elif kind == "MaterialInstanceConstant":
                instance = eal.load_asset(path)
                for usage in USAGES:
                    mel.set_material_usage_override(instance, usage, True, True)
                eal.save_loaded_asset(instance)
                counts["scan instances"] += 1
    log(f"materials prepared: {counts}; vertex-colour parents: {sorted(copies)}")


# ---- cameras, light, look, render queue ------------------------------------------------------------------

def cine_camera(label, eye, forward, vertical_fov, exposure=None):
    """A cine camera with the game's field of view. exposure (EV100 min, max) overrides the level's fixed exposure
    for this camera only."""
    actor = actor_sub.spawn_actor_from_class(unreal.CineCameraActor, eye, unreal.MathLibrary.make_rot_from_x(forward))
    actor.set_actor_label(label)
    actor.set_folder_path("GrudgeLap/Cameras")
    camera = actor.get_cine_camera_component()
    filmback = camera.get_editor_property("filmback")
    filmback.sensor_width = 36.0
    filmback.sensor_height = 20.25
    camera.set_editor_property("filmback", filmback)
    # The game's vertical field of view on a 16:9 sensor.
    camera.set_editor_property("current_focal_length", 10.125 / math.tan(math.radians(vertical_fov / 2)))
    focus = camera.get_editor_property("focus_settings")
    focus.focus_method = unreal.CameraFocusMethod.DISABLE
    camera.set_editor_property("focus_settings", focus)
    if exposure:
        settings = camera.get_editor_property("post_process_settings")
        settings.set_editor_property("override_auto_exposure_min_brightness", True)
        settings.set_editor_property("auto_exposure_min_brightness", exposure[0])
        settings.set_editor_property("override_auto_exposure_max_brightness", True)
        settings.set_editor_property("auto_exposure_max_brightness", exposure[1])
        camera.set_editor_property("post_process_settings", settings)
        camera.set_editor_property("post_process_blend_weight", 1.0)
    return actor


def cameras(placements, extra):
    """Cine cameras for the shots: the game's cockpit and chase views, and a photographer's view from the meadow."""
    cam = placements["camera"]
    cockpit = cine_camera("CockpitCamera", to_unreal(cam["eye"]), direction(cam["forward"]), cam["fov"])
    # A plain -game run (the frame-rate measurement in perf.cmd) looks through the cockpit; the renders follow
    # their sequences' camera cuts regardless.
    cockpit.set_editor_property("auto_activate_for_player", unreal.AutoReceiveInput.PLAYER0)
    # The chase camera where CameraRig settles it (0.11): 1.7 m over the ground and 7.4 m behind the car, looking at a
    # point 0.7 m up and 2 m ahead through a 54 degree lens. The car's origin is its centre of gravity, 0.61 m over the flat start.
    car = placements["car"]
    origin, (bx, by, bz) = car["position"], car["basis"]
    cg_height = 0.61

    def local(x, y, z):
        return [origin[i] + bx[i] * x + by[i] * y + bz[i] * z for i in range(3)]

    eye = local(0.0, 1.7 - cg_height, 7.4)
    focus = local(0.0, 0.7 - cg_height, -2.0)
    chase = cine_camera("ChaseCamera", to_unreal(eye), direction([f - e for f, e in zip(focus, eye)]), 54.0)
    shots = {"Cockpit": cockpit, "Chase": chase}
    roadside = extra.get("roadside_camera")
    if roadside:
        shots["Roadside"] = cine_camera("RoadsideCamera", to_unreal(roadside["eye"]),
                                        direction([t - e for t, e in zip(roadside["target"], roadside["eye"])]), roadside["fov"])
    return shots


SUN_LUX = 75000.0   # clear-sky sun at about 43 degrees
EXPOSURE_EV100 = 14.0


def light_and_look():
    """Godot's sun direction on the template's sun, at a real sun's strength, and a fixed exposure; returns the sun.

    The sun and the sky light are made movable with a real-time sky capture, so a sequence can move the sun
    (golden_hour_shot) and the sky's ambient light follows it. Auto exposure brightened the cockpit shot to suit
    the dark cabin until the sky and the road burnt out; a camera (and the eye) set for the sunlit road outside
    sees the cabin dark, as the game shows it. EV100 14 puts a sunlit meadow (about 2000 cd/m2 under 75000 lux)
    at middle grey.
    """
    sun_actor = None
    for actor in actor_sub.get_all_level_actors():
        if isinstance(actor, unreal.DirectionalLight):
            sun_actor = actor
            actor.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
            actor.set_actor_rotation(unreal.MathLibrary.make_rot_from_x(direction([-c for c in SUN_DIRECTION])), False)
            actor.light_component.set_intensity(SUN_LUX)
        elif isinstance(actor, unreal.SkyLight):
            actor.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
            actor.light_component.set_editor_property("real_time_capture", True)
        elif isinstance(actor, unreal.ExponentialHeightFog):
            # The template's fog hides anything a few kilometres out; the Godot version's mountain range stands
            # 3 to 6 km from the circuit and should only pick up a little of the air's blue, as it does there.
            fog = actor.get_component_by_class(unreal.ExponentialHeightFogComponent)
            for name, value in (("fog_density", 0.004), ("fog_height_falloff", 0.3), ("start_distance", 2000.0)):
                try:
                    fog.set_editor_property(name, value)
                except Exception as error:  # a renamed setting must not stop the build
                    log(f"fog {name}: {error}")
    volume = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    volume.set_actor_label("Look")
    volume.set_folder_path("GrudgeLap")
    volume.set_editor_property("unbound", True)
    settings = volume.get_editor_property("settings")
    for name, value in (("override_lumen_final_gather_quality", True), ("lumen_final_gather_quality", 2.0),
                        ("override_lumen_scene_lighting_quality", True), ("lumen_scene_lighting_quality", 2.0),
                        ("override_lumen_reflection_quality", True), ("lumen_reflection_quality", 2.0),
                        ("override_vignette_intensity", True), ("vignette_intensity", 0.35),
                        # The photographic finish (0.13): a little grain, a trace of the lens's colour fringing and
                        # flare, a touch more bloom. Each is what a camera adds to a real scene; none hides it.
                        ("override_film_grain_intensity", True), ("film_grain_intensity", 0.28),
                        ("override_scene_fringe_intensity", True), ("scene_fringe_intensity", 0.0),
                        ("override_lens_flare_intensity", True), ("lens_flare_intensity", 0.12),
                        ("override_bloom_intensity", True), ("bloom_intensity", 0.5),
                        ("override_auto_exposure_min_brightness", True), ("auto_exposure_min_brightness", EXPOSURE_EV100),
                        ("override_auto_exposure_max_brightness", True), ("auto_exposure_max_brightness", EXPOSURE_EV100),
                        # The default motion blur smeared the grass beside the road into streaks at 130 km/h; a
                        # trace of it keeps the sense of speed (the Godot version has none).
                        ("override_motion_blur_amount", True), ("motion_blur_amount", 0.25),
                        ("override_motion_blur_max", True), ("motion_blur_max", 2.0),
                        # Lumen's reflections on the front layer of glass: the windscreen and the windows reflect
                        # the sky, the road and the dashboard instead of only the sky's cube map.
                        ("override_lumen_front_layer_translucency_reflections", True),
                        ("lumen_front_layer_translucency_reflections", True)):
        try:
            settings.set_editor_property(name, value)
        except Exception as error:  # a renamed setting must not stop the build
            log(f"post-process {name}: {error}")
    volume.set_editor_property("settings", settings)
    return sun_actor


def shot(name, camera):
    path = f"{GAME}/Render/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    sequence = asset_tools.create_asset(name, f"{GAME}/Render", unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    sequence.set_display_rate(unreal.FrameRate(24, 1))
    sequence.set_playback_start(0)
    sequence.set_playback_end(1)
    binding = sequence.add_possessable(camera)
    cut = sequence.add_track(unreal.MovieSceneCameraCutTrack).add_section()
    cut.set_range(0, 1)
    cut.set_camera_binding_id(sequence.get_binding_id(binding))
    eal.save_loaded_asset(sequence)
    return sequence


def golden_hour_shot(name, cockpit, sun):
    """The cockpit view under a low evening sun ahead and to the left: what the lighting can do, beyond the
    like-for-like pictures. The sequence holds the sun's rotation, so the level itself keeps Godot's sun; a copy
    of the cockpit camera holds an evening exposure (EV100 12; auto exposure brightened it to the dark cabin)."""
    focal = cockpit.get_cine_camera_component().get_editor_property("current_focal_length")
    camera = cine_camera("EveningCamera", cockpit.get_actor_location(), cockpit.get_actor_forward_vector(),
                         math.degrees(2 * math.atan(10.125 / focal)), exposure=(12.0, 12.0))
    sequence = shot(name, camera)
    section = sequence.add_possessable(sun).add_track(unreal.MovieScene3DTransformTrack).add_section()
    section.set_range(0, 1)
    location = sun.get_actor_location()
    # The light shines away from the sun: 7 degrees down, from 50 degrees left of the camera's heading.
    yaw = camera.get_actor_rotation().yaw - 50.0 + 180.0
    values = {"Location.X": location.x, "Location.Y": location.y, "Location.Z": location.z,
              "Rotation.X": 0.0, "Rotation.Y": -7.0, "Rotation.Z": yaw, "Scale.X": 1.0, "Scale.Y": 1.0, "Scale.Z": 1.0}
    for channel in section.get_all_channels():
        key = str(channel.get_editor_property("channel_name"))
        if key in values:
            channel.set_default(values[key])
    eal.save_loaded_asset(sequence)
    return sequence


def render_queue(sequences):
    queue = unreal.MoviePipelineQueue()
    for sequence in sequences:
        job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
        job.job_name = sequence.get_name()
        job.map = unreal.SoftObjectPath(f"{MAP}.{MAP.rsplit('/', 1)[1]}")
        job.sequence = unreal.SoftObjectPath(sequence.get_path_name())
        config = job.get_configuration()
        output = config.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
        output.output_directory = unreal.DirectoryPath(RENDER_OUT)
        output.file_name_format = "{sequence_name}"
        output.output_resolution = unreal.IntPoint(1920, 1080)
        output.override_existing_output = True
        config.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
        config.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
        aa = config.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
        aa.spatial_sample_count = 1
        aa.temporal_sample_count = 8
        aa.override_anti_aliasing = True
        aa.anti_aliasing_method = unreal.AntiAliasingMethod.AAM_NONE
        # Lumen, eye adaptation and the virtual shadow maps settle over frames; a still needs them settled.
        aa.render_warm_up_frames = True
        aa.render_warm_up_count = 96
        aa.engine_warm_up_count = 32
        aa.use_camera_cut_for_warm_up = False
        game = config.find_or_add_setting_by_class(unreal.MoviePipelineGameOverrideSetting)
        game.cinematic_quality_settings = True
        game.texture_streaming = unreal.MoviePipelineTextureStreamingMethod.FULLY_LOAD
        game.use_lod_zero = True
        game.use_high_quality_shadows = True
    _, manifest = unreal.MoviePipelineEditorLibrary.save_queue_to_manifest_file(queue)
    log(f"render queue manifest: {manifest}")


def main():
    placements = json.load(open(os.path.join(IMPORT, "track.json"), encoding="utf-8"))
    extra = json.load(open(os.path.join(IMPORT, "scatter.json"), encoding="utf-8"))
    # A commandlet starts with an empty asset registry; the stock Interchange pipelines and glTF materials are
    # found (and duplicated) only after it has scanned the content.
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)
    log("asset registry scanned")
    open_level()
    import_track()
    actors = label_map()
    calibrate(placements, actors)
    weather_assets()
    night_assets()
    windscreen_material()
    rain_material()
    dress_track(actors)
    materials = car_materials()
    car = actors.get("PlayerCar")
    if car is None:
        raise RuntimeError("the export has no PlayerCar")
    dress_car(car, materials)
    rig_car(car, "GLP.Car")
    # The other catalogue cars, in the catalogue's order (VehicleSpec.Catalogue): GLP.Car1 the V8, GLP.Car2 the hot
    # hatch, GLP.Car3 the five, GLP.Car4 the turbo hatch, GLP.Car5-7 the everyday cars (0.13), GLP.Car8-12 the five of
    # cars13 (the 458, the two Bravos, the Leon Cupra and the BRZ, which await their exports and models); a missing
    # export leaves its slot empty and the title screen skips it.
    for index, name in enumerate(["v8", "hothatch", "five", "turbohatch", "saloon", "estate", "fleet", "458", "bravohgt", "bravo16", "leoncupra", "brz", "clio"], start=1):
        other = import_car(name)
        if other is not None:
            dress_car(other, materials)
            rig_car(other, f"GLP.Car{index}")
    rig_world(actors)
    place_game(car, game_materials(materials["paint"]), materials["glass_inside"])
    scatter(placements, extra, actors)
    place_instanced(placements, actors)
    road_decals(placements)
    prepare_materials()
    shots = cameras(placements, extra)
    sun = light_and_look()
    level_sub.save_current_level()
    sequences = [shot(name, camera) for name, camera in shots.items()]
    try:
        sequences.append(golden_hour_shot("CockpitEvening", shots["Cockpit"], sun))
    except Exception as error:  # a bonus picture; the like-for-like ones render without it
        log(f"evening shot skipped: {error}")
    # The scene import leaves its meshes, materials and textures (/Game/Track) as unsaved packages; saving only the
    # map would leave the level pointing at assets that do not exist on disk.
    if not unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True):
        raise RuntimeError("saving the imported assets failed")
    log("level and assets saved")
    render_queue(sequences)
    log("done")


# world/dress.py uses this file's helpers without building the level.
if __name__ == "__main__":
    main()
