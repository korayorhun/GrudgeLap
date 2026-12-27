"""The road package inside the Unreal editor: its textures, its materials on the track's own meshes, its stones on the shoulder.

    import road_materials
    road_materials.dress()            # everything, on the open level (a step for dress.py's STEPS: "road": road_materials.dress)

Built with the helpers of ue.py round the code of road_shaders.py; the pictures of road_preview.py come from the same code. Safe to run again.
  M_Road           Road-*        instances MI_Road_<path>: Seed (which section starts the path), DecksA/DecksB (metres of the path that are bridges and ramps: no gravel at the rim there)
  M_RoadRim        the slot W_Road_Rim of Road-*, instances MI_RoadRim_<path>: M_Road's own picture on the asphalt's outer cells, sunk where the old edge has broken off
  M_RoadShoulder   Shoulder-*    instances MI_RoadShoulder_<path>
  M_RoadPaint      Lines-*, EdgeLines-*    instances MI_RoadPaint_<path> (Edge 0) and MI_RoadEdge_<path> (Edge 1); glass beads at night as build_scene.retro_material
  M_RoadStone      stone_*       instanced from placements.json; M_RoadRock    rock_*, the same with Painted 0
M_RoadShoulder and M_RoadRim are the only materials the engine displaces at run time (Nanite's tessellation; raised()). r.Nanite.Tessellation 0 switches it off for weak cards: then the strip is its flat
mesh, the road draws the gravel in its broken rim itself, and the gravel is painted with the shade its stones would throw. A shader cannot read that switch, but it sees what it did: the pixel lies
on the mesh or beside it (Level).
All read MPC_Weather's Wetness; the asphalt also the puddle mask, which build_scene.py imports. Look parameters, 1 = as made: Tint, Relief (bumps), and the stones' Tint.
"""
import json
import os

import unreal

import road_shaders
import ue
from ue import SOURCES, eal, log, mel, scene

FOLDER = os.path.join(SOURCES, "Road")
PATHS = ("Common", "Speed", "Stunt", "Final")
SECTIONS, LAYERS = 6, 4
# Texture sizes in the game. The sources are 4096; from the car's height a texel of 2 mm (2048 for 4 m) is as fine as the picture. 0 keeps the source's size.
STONE_SIZE, GRAIN_SIZE = 2048, 2048
STRUCTURES = {"RampUp", "RampDown", "Gap", "Loop", "Overpass"}


# ---- textures --------------------------------------------------------------------------------------------

def picture(name, kind, limit=0, flip_green=False, stay=False):
    return ue.texture("Road", name, os.path.join(FOLDER, f"{name}.png"), kind, address=unreal.TextureAddress.TA_WRAP, limit=limit, flip_green=flip_green, stay=stay)


def cinder():
    """The shoulder's stones and the noise they lie by. The road's materials read them, and the ground's beside the strip (dress.py ground_material)."""
    return {
        "Stones": (ue.texture_array("Road", "T_Road_Stones", [picture(f"T_Road_Stones{k}_Color", "colour", STONE_SIZE) for k in range(LAYERS)], "colour", STONE_SIZE), "colour"),
        "StonesSurface": (ue.texture_array("Road", "T_Road_StonesSurface", [picture(f"T_Road_Stones{k}_Surface", "linear", STONE_SIZE) for k in range(LAYERS)], "linear", STONE_SIZE), "linear"),
        "Noise": (picture("T_Road_Noise", "linear"), "linear"),
    }


def textures():
    """Every map as an asset; the sections and the stones' layers as arrays, one sampler each."""
    made = {
        "Maps": (ue.texture_array("Road", "T_Road_Sections", [picture(f"T_Road_Section{k}_Color", "colour") for k in range(SECTIONS)], "colour"), "colour"),
        "Data": (ue.texture_array("Road", "T_Road_SectionsData", [picture(f"T_Road_Section{k}_Data", "linear") for k in range(SECTIONS)], "linear"), "linear"),
        "Grain": (picture("T_Road_Grain_Color", "linear", GRAIN_SIZE, stay=True), "linear"),
        "GrainSurface": (picture("T_Road_Grain_Surface", "linear", GRAIN_SIZE, stay=True), "linear"),
        **cinder(),
    }
    puddles = eal.load_asset("/Game/GrudgeLap/Textures/Decals/puddles")                    # build_scene.weather_assets, TC_MASKS
    made["Puddles"] = (puddles, "mask") if puddles is not None else made["Noise"]
    return made


# ---- materials -------------------------------------------------------------------------------------------

def surface_inputs(m, maps):
    """What the three ground shaders have in common."""
    node = scene.node
    inputs = {
        "UV": node(m, unreal.MaterialExpressionTextureCoordinate, -900, -900, coordinate_index=0),
        "Relative": node(m, unreal.MaterialExpressionWorldPosition, -900, -800, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE),
        "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, -700),
        "Up": node(m, unreal.MaterialExpressionVertexNormalWS, -900, -600),
        "Wetness": ue.weather(m, "Wetness", -900, -500),
        "Seed": ue.scalar(m, "Seed", 0.0, -900, -400),
        "Span": ue.scalar(m, "Span", 88.0, -900, -350),
        "PathLength": ue.scalar(m, "PathLength", 1.0e6, -900, -325),
        "Ends": (ue.vector(m, "Ends", (1.0e6, 1.0e6, 1.0e6, 1.0e6), -900, 1850), "RGBA"),
        "Relief": ue.scalar(m, "Relief", 1.0, -900, -300),
        "Tint": (ue.vector(m, "Tint", (1.0, 1.0, 1.0, 1.0), -900, -200), "RGBA"),
        "DecksA": (ue.vector(m, "DecksA", (-1.0, -1.0, -1.0, -1.0), -900, -50), "RGBA"),
        "DecksB": (ue.vector(m, "DecksB", (-1.0, -1.0, -1.0, -1.0), -900, 100), "RGBA"),
    }
    for i, (name, (asset, kind)) in enumerate(maps.items()):
        inputs[name] = ue.texture_object(m, asset, kind, -900, 250 + 150 * i)
    return inputs


def lamplight(m, base, coefficient=0.003):
    """What a rough dry surface sends back of the player's beams towards the lamps, and so to the driver (0.91). A road seen and lit from low down ahead shows the lit sides of
    its stones: measured roads give 5 to 15 mcd per lux and m2 thirty metres off (EN 1436's R_L), a flat matt surface of the same colour less than one, and with that alone the
    road went black where its own verge was still bright. Wet it is a mirror and sends the light on."""
    node = scene.node
    lamps = eal.load_asset("/Game/GrudgeLap/Materials/MPC_Night")
    if lamps is None:
        return None

    def night(name, y):
        return node(m, unreal.MaterialExpressionCollectionParameter, -1400, y, collection=lamps, parameter_name=name)

    code = "if (On < 0.5) return float3(0.0, 0.0, 0.0);\n" + scene.LOW_BEAM_HLSL + scene.RETRO_HLSL.replace("ALPHA0", "(9)").replace("COEFFICIENT", f"({coefficient:.6g})") \
        .replace("ENTRANCE", "1.0").replace("EXTRA", "lerp(1.0, 0.10, saturate(Wetness))") \
        .replace("return min(L * Exposure, 4000.0) / max(Exposure, 1e-8);", "return Base / 0.11 * L;")
    if "return Base / 0.11" not in code:
        raise RuntimeError("build_scene.RETRO_HLSL has changed: the road's answer to the lamps must be fitted to it again")
    return ue.custom(m, code, {
        "P": node(m, unreal.MaterialExpressionWorldPosition, -1400, 600), "Cam": node(m, unreal.MaterialExpressionCameraPositionWS, -1400, 800),
        "LampLeft": night("LampLeft", 900), "LampRight": night("LampRight", 1000), "Forward": night("LampForward", 1100), "Upward": night("LampUp", 1200), "Candela": night("LampCandela", 1300),
        "On": night("LampOn", 1400), "Gain": night("RetroGain", 1500), "Wetness": ue.weather(m, "Wetness", -1400, 1600), "Base": base}, {}, x=200, y=900, description="Lamplight")


def lit(m, look, sent="return", **outputs):
    """finish()'s outputs with the lamps' light sent back. sent: the look's output that says how much of each colour the lamps find."""
    glow = lamplight(m, (look, sent))
    if glow is not None:
        outputs["emissive"] = (glow, "return") if glow.get_editor_property("additional_outputs") else glow
    return outputs


def level(m, x, y):
    """Where the pixel would lie on the flat mesh, relative to the camera; its distance from Relative is the relief that is really drawn there."""
    return scene.node(m, unreal.MaterialExpressionWorldPosition, x, y, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS)


def raised(m, code, inputs, lowest, highest):
    """Gives a material a relief at run time and returns finish()'s displacement. code: a value from 0 to 1 between lowest and highest, millimetres about the mesh along its normals."""
    m.set_editor_property("enable_tessellation", True)
    scaling = unreal.DisplacementScaling()
    scaling.set_editor_property("magnitude", 0.1 * (highest - lowest))
    scaling.set_editor_property("center", lowest / (lowest - highest))
    m.set_editor_property("displacement_scaling", scaling)
    # The code lets the relief sink away by itself, stones first (road_shaders.py Raised); this says from where on there is nothing left to cut triangles for. In pixels of the whole height.
    reach = unreal.DisplacementFadeRange()
    reach.set_editor_property("start_size_pixels", 0.001 * (highest - lowest) / 0.030)
    reach.set_editor_property("end_size_pixels", 0.001 * (highest - lowest) / 0.034)
    m.set_editor_property("displacement_fade_range", reach)
    m.set_editor_property("enable_displacement_fade", True)
    names = ("UV", "Position", "Seed", "Span", "DecksA", "DecksB", "Maps", "Data", "Stones", "Noise")
    return ue.custom(m, code, {k: inputs[k] for k in names}, {}, x=200, y=1500, size=1, description="Relief")


def road_material(maps, name="M_Road", rim=False):
    m = ue.new_material("Road", name, tangent_space_normal=False)
    inputs = {**surface_inputs(m, maps), "Raining": ue.weather(m, "Rain", -900, 1700), "Vertex": scene.linear_vertex_colour(m, -900, 1800)}
    if rim:
        inputs["Level"] = level(m, -900, 1900)
    look = ue.custom(m, road_shaders.ROAD_RIM_HLSL if rim else road_shaders.ROAD_HLSL, inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1, "Shine": 1}, description="Road")
    relief = {"displacement": raised(m, road_shaders.RIM_HLSL, inputs, -road_shaders.RIM_DEEP, 0.0)} if rim else {}
    return ue.finish(m, usages=("nanite",), **relief, **lit(m, look, base=(look, "return"), normal=(look, "WorldNormal"), roughness=(look, "Roughness"), occlusion=(look, "Occlusion"), specular=(look, "Shine")))


def shoulder_material(maps):
    m = ue.new_material("Road", "M_RoadShoulder", tangent_space_normal=False)
    inputs = {**surface_inputs(m, maps), "Tangent": scene.node(m, unreal.MaterialExpressionVertexTangentWS, -900, 1700), "Level": level(m, -900, 1800)}
    look = ue.custom(m, road_shaders.SHOULDER_HLSL, inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1, "Sent": 3, "Bounce": 3}, description="Shoulder")
    # The sky's blue in a stone's sheen turned the orange pink (build_scene.shoulder_material): a low specular keeps it orange. At 0.2 a low sun's sheen still made beach sand of it (0.92).
    relief = raised(m, road_shaders.RELIEF_HLSL, inputs, road_shaders.LOWEST, road_shaders.HIGHEST)
    outputs = lit(m, look, sent="Sent", base=(look, "return"), normal=(look, "WorldNormal"), roughness=(look, "Roughness"), occlusion=(look, "Occlusion"), specular=0.05)
    if "emissive" in outputs:
        glow, pin = outputs["emissive"] if isinstance(outputs["emissive"], tuple) else (outputs["emissive"], "")
        both = scene.node(m, unreal.MaterialExpressionAdd, 0, 1100)
        mel.connect_material_expressions(glow, pin, both, "A")
        mel.connect_material_expressions(look, "Bounce", both, "B")
        outputs["emissive"] = both
    else:
        outputs["emissive"] = (look, "Bounce")
    return ue.finish(m, usages=("nanite",), displacement=relief, **outputs)


def pad_material(maps, centre):
    m = ue.new_material("Road", "M_RoadPad", tangent_space_normal=False)
    inputs = {**surface_inputs(m, maps), "Centre": (ue.vector(m, "Centre", (*centre, 0.0, 0.0), -900, 1700), "RGBA")}
    inputs["DecksA"] = (ue.vector(m, "Everywhere", (-1.0, 1.0e7, -1.0, -1.0), -900, -50), "RGBA")          # no gravel in the lanes' joints: all of it counts as a deck
    look = ue.custom(m, road_shaders.PAD_HLSL, inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1, "Shine": 1}, description="Skid pad")
    return ue.finish(m, usages=("nanite",), base=(look, "return"), normal=(look, "WorldNormal"), roughness=(look, "Roughness"), occlusion=(look, "Occlusion"), specular=(look, "Shine"))


def beads(m, tint, whole):
    """The paint's glass beads in the player's low beams (build_scene.retro_material's numbers for the road's paint), as far as the paint is still there."""
    node = scene.node
    lamps = eal.load_asset("/Game/GrudgeLap/Materials/MPC_Night")
    if lamps is None:
        log("road: no MPC_Night, the paint stays dark at night")
        return None

    def night(name, y):
        return node(m, unreal.MaterialExpressionCollectionParameter, -1400, y, collection=lamps, parameter_name=name)

    code = scene.LOW_BEAM_HLSL + scene.RETRO_HLSL.replace("ALPHA0", "(3)").replace("COEFFICIENT", "(0.15)").replace("ENTRANCE", "1.0") \
        .replace("EXTRA", "lerp(1.0, 0.25, saturate(Wetness)) * Whole") \
        .replace("return min(L * Exposure, 4000.0) / max(Exposure, 1e-8);", "return Paint * (min(L * Exposure, 4000.0) / max(Exposure, 1e-8));")
    if "return Paint *" not in code:
        raise RuntimeError("build_scene.RETRO_HLSL has changed: the paint's beads must be fitted to it again")
    return ue.custom(m, code, {
        "P": node(m, unreal.MaterialExpressionWorldPosition, -1400, 600), "N": node(m, unreal.MaterialExpressionVertexNormalWS, -1400, 700), "Cam": node(m, unreal.MaterialExpressionCameraPositionWS, -1400, 800),
        "LampLeft": night("LampLeft", 900), "LampRight": night("LampRight", 1000), "Forward": night("LampForward", 1100), "Upward": night("LampUp", 1200), "Candela": night("LampCandela", 1300),
        "On": night("LampOn", 1400), "Gain": night("RetroGain", 1500), "Wetness": ue.weather(m, "Wetness", -1400, 1600), "Exposure": node(m, unreal.MaterialExpressionEyeAdaptation, -1400, 1700),
        "Paint": tint, "Whole": whole}, {}, x=200, y=900, description="Beads")


def paint_material(maps):
    m = ue.new_material("Road", "M_RoadPaint", tangent_space_normal=False)
    inputs = {**surface_inputs(m, maps), "Edge": ue.scalar(m, "Edge", 0.0, -900, 1700), "Raining": ue.weather(m, "Rain", -900, 1900), "Vertex": scene.linear_vertex_colour(m, -900, 1800)}
    look = ue.custom(m, road_shaders.PAINT_HLSL, inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1, "Whole": 1}, description="Road paint")
    outputs = dict(base=(look, "return"), normal=(look, "WorldNormal"), roughness=(look, "Roughness"), occlusion=(look, "Occlusion"), specular=0.25)
    glow = beads(m, (look, "return"), (look, "Whole"))
    if glow is not None:
        outputs["emissive"] = (glow, "return") if glow.get_editor_property("additional_outputs") else glow
    return ue.finish(m, usages=("nanite",), **outputs)


STONE_HLSL = """// A loose stone on the shoulder (Painted 1): a tint of its own, drawn from the stones its bed is made of (road_gravel.py CINDER), so that rust, brown, ochre, grey and near
// black lie beside each other as they do in the bed; the mesh's colours give only the light and dark on its faces. Rocks (Painted 0) keep the colours they were matched with.
static const float4 tints[9] = {float4(0.266, 0.082, 0.019, 0.26), float4(0.207, 0.072, 0.020, 0.45), float4(0.132, 0.046, 0.019, 0.58), float4(0.102, 0.056, 0.027, 0.68),
    float4(0.255, 0.130, 0.042, 0.77), float4(0.076, 0.030, 0.018, 0.82), float4(0.029, 0.023, 0.019, 0.88), float4(0.128, 0.108, 0.080, 0.95), float4(0.290, 0.225, 0.150, 1.0)};
float3 c = Skin * Vertex;
float grey = dot(c, float3(0.2126, 0.7152, 0.0722));
float top = saturate(Up.z);
int own = 0;
while (own < 8 && frac(Chance * 13.7) > tints[own].a) own++;
float3 stone = tints[own].rgb * clamp(grey / 0.071, 0.35, 1.7) * lerp(0.78, 1.25, frac(Chance * 91.3)) * LIGHT * (own > 5 ? 1.36 : 1.0);
stone = lerp(stone, DUST, 0.10 + 0.14 * top * top);
c *= 1.25 + 0.55 * Chance;
grey *= 1.25 + 0.55 * Chance;
float3 rock = lerp(lerp(c, grey * float3(1.14, 0.98, 0.84), 0.15), float3(0.255, 0.150, 0.088) * (0.72 + 2.5 * grey), 0.35 + 0.40 * top) * float3(0.89, 0.70, 0.39) * (1.0 + 0.9 * Chance);
c = lerp(rock, stone, Painted) * Tint * lerp(1.0, 0.55, Wetness);
Roughness = lerp(0.95, 0.45, Wetness);
// The sunlit ground round a stone of three centimetres throws light back on the sides it turns away from the sun. Nothing in the engine works that out at this size: against the light the stones
// were charcoal, a tenth to a fifth of the ground beside them, where photographs show a third to a half. A side that stands upright sees the ground in half of its sky; 0.36 and not 0.5, because
// part of that ground lies in shade. Nothing at night: it is the sun's own light, as the ground gets it.
float3 toSun = View.AtmosphereLightDirection[0].xyz;
float turned = saturate(0.35 - 1.4 * dot(Up, toSun)) * (1.0 - top);
Bounce = c * GROUND * View.DirectionalLightColor.rgb * saturate(toSun.z) * 0.36 * turned * step(0.0, toSun.z);
return c;""".replace("LIGHT", f"{road_shaders.STONES_LIGHT:.2f}").replace("DUST", "float3(0.240, 0.110, 0.046)").replace(
    "GROUND", "float3({:.3f}, {:.3f}, {:.3f})".format(*(v * road_shaders.STONES_LIGHT for v in road_shaders.STONE_MEAN)))


def stone_material(name="M_RoadStone", painted=1.0):
    m = ue.new_material("Road", name)
    node = scene.node
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -1200, 0)
    skin = node(m, unreal.MaterialExpressionTextureSample, -900, 0, texture=picture("T_Road_Rock_Color", "opaque"), sampler_type=ue.KIND["opaque"][2])
    bump = node(m, unreal.MaterialExpressionTextureSample, -900, 300, texture=picture("T_Road_Rock_Normal", "normal", flip_green=True), sampler_type=ue.KIND["normal"][2])
    for sample in (skin, bump):
        mel.connect_material_expressions(uv, "", sample, "UVs")
    look = ue.custom(m, STONE_HLSL, {"Skin": (skin, "RGB"), "Vertex": scene.linear_vertex_colour(m, -900, -300), "Chance": node(m, unreal.MaterialExpressionPerInstanceRandom, -900, -150),
                                     "Tint": ue.vector(m, "Tint", (1.0, 1.0, 1.0, 1.0), -900, 550), "Painted": ue.scalar(m, "Painted", painted, -900, 625), "Wetness": ue.weather(m, "Wetness", -900, 700),
                                     "Up": node(m, unreal.MaterialExpressionVertexNormalWS, -900, 850)}, {"Roughness": 1, "Bounce": 3}, description="Stone")
    return ue.finish(m, usages=("nanite", "instances"), base=(look, "return"), normal=(bump, "RGB"), roughness=(look, "Roughness"), emissive=(look, "Bounce"), specular=0.05)


def whole(path):
    """A path's length in metres, 0 without the exported frames."""
    table = os.path.join(SOURCES, "Data", "frames.f32")
    return max((row[13] for row in ue.floats(table, 17) if int(row[0]) == PATHS.index(path)), default=0.0) if os.path.exists(table) else 0.0


def span(path):
    """How long one of the 88 m sections lies on a path, so that a whole number of them fills it (road_shaders.py Section)."""
    length = whole(path)
    return length / max(1, round(length / 88.0)) if length else 88.0


def decks(path):
    """Where a path runs over a structure, metres from its start, at most four stretches: (from, to) pairs, -1 where there is none."""
    table = os.path.join(SOURCES, "Data", "world.json")
    if not os.path.exists(table):
        return [-1.0] * 8
    kinds = json.load(open(table))["frames"]["kind"]
    found = []
    for row in ue.floats(os.path.join(SOURCES, "Data", "frames.f32"), 17):
        if int(row[0]) != PATHS.index(path) or kinds[int(row[16])] not in STRUCTURES:
            continue
        if found and row[13] - found[-1][1] < 3.0:
            found[-1][1] = row[13]
        else:
            found.append([row[13], row[13]])
    found = sorted(found, key=lambda f: f[0] - f[1])[:4]
    flat = [v for f in found for v in f]
    return flat + [-1.0] * (8 - len(flat))


def materials():
    """All of the package's materials: {(mesh prefix, path): instance, "stone": material, "rock": material}."""
    maps = textures()
    road, rim, shoulder, paint = road_material(maps), road_material(maps, "M_RoadRim", True), shoulder_material(maps), paint_material(maps)
    pad(maps)
    made = {"stone": stone_material(), "rock": stone_material("M_RoadRock", 0.0)}
    ends = [whole(path) or 1.0e6 for path in PATHS]                                       # physics/Race/RoadWater.cs keeps the same four numbers
    for seed, path in enumerate(PATHS):
        d, long, length = decks(path), span(path), whole(path) or 1.0e6
        log(f"road: {path} is {length:.1f} m, its sections lie {long:.2f} m long")
        common = dict(scalars={"Seed": float(seed), "Span": long, "PathLength": length}, vectors={"DecksA": d[:4], "DecksB": d[4:], "Ends": ends})
        made["Road", path] = ue.instance("Road", f"MI_Road_{path}", road, **common)
        made["Rim", path] = ue.instance("Road", f"MI_RoadRim_{path}", rim, **common)
        made["Shoulder", path] = ue.instance("Road", f"MI_RoadShoulder_{path}", shoulder, **common)
        made["Lines", path] = ue.instance("Road", f"MI_RoadPaint_{path}", paint, scalars={**common["scalars"], "Edge": 0.0}, vectors=common["vectors"])
        made["EdgeLines", path] = ue.instance("Road", f"MI_RoadEdge_{path}", paint, scalars={**common["scalars"], "Edge": 1.0}, vectors=common["vectors"])
    return made


# ---- the level -------------------------------------------------------------------------------------------

def strips(made):
    """The track's own meshes take the materials; the old wear decals go."""
    count = 0
    for actor in ue.actor_sub.get_all_level_actors():
        prefix, _, path = actor.get_actor_label().partition("-")
        material = made.get((prefix, path))
        if material is None:
            continue
        for component in scene.mesh_components(actor):
            slots = ue.slots(component.get_editor_property("static_mesh"))
            for slot in range(component.get_num_materials()):
                component.set_material(slot, made["Rim", path] if prefix == "Road" and slots[slot] == "W_Road_Rim" else material)
            if prefix in ("Lines", "EdgeLines"):
                component.set_editor_property("cast_shadow", False)                     # they float twelve millimetres over the asphalt
            count += 1
    log(f"road: {count} strips dressed, {ue.remove(['Decal-*'])} of the old decals removed")


def edges(made):
    """The strips made again (the gravel of road_edge.py, which reaches under the asphalt; the asphalt and the lines of road_asphalt.py, one surface at the fork and the merge) in
    place of the export's."""
    for file, script in (("shoulders.glb", "road_edge.py"), ("asphalt.glb", "road_asphalt.py")):
        path = os.path.join(FOLDER, file)
        if not os.path.exists(path):
            log(f"road: no {file} (run world/{script})")
            continue
        for name, mesh in ue.meshes("Road", path, fallback=1.0).items():
            prefix, way = name.replace("_", "-").split("-")[:2]
            ue.remove([f"{prefix}-{way}"])
            ue.spawn(f"{prefix}-{way}", mesh, (0.0, 0.0, 0.0), folder="World/Road", default=made[prefix, way])


def pad(maps):
    """The skid pad's disc takes the road's asphalt; its ring, a curb of 15 cm in the export, is paint on it now."""
    for actor in [a for a in ue.actor_sub.get_all_level_actors() if a.get_actor_label() == "SkidPad"]:      # a list: parts go on the way
        at = actor.get_actor_location()
        for part in actor.get_attached_actors():
            _, extent = part.get_actor_bounds(False)
            if extent.x < 35.0 * 100.0:
                ue.actor_sub.destroy_actor(part)
                continue
            for component in scene.mesh_components(part):
                component.set_material(0, pad_material(maps, (at.x / 100.0, at.y / 100.0)))
        log(f"road: skid pad at {at.x / 100.0:.0f}, {at.y / 100.0:.0f}")


def stones(made):
    table = os.path.join(FOLDER, "placements.json")
    if not os.path.exists(table):
        log("road: no placements.json (run world/road_place.py)")
        return
    ue.remove(["RoadStones-*"])
    total = 0
    for name, entry in json.load(open(table))["meshes"].items():
        rows = ue.floats(os.path.join(FOLDER, entry["rows"]), 9)
        if not rows:
            continue
        mesh = next(iter(ue.meshes("Road", os.path.join(FOLDER, entry["file"]), preserve="area", fallback=0.05).values()))
        ue.instances(f"RoadStones-{name}", mesh, ue.transforms(rows), default=made["rock" if name.startswith("rock") else "stone"], cull=entry["cull"], shadows=entry["shadow"], folder="World/Road")
        total += len(rows)
    log(f"road: {total} stones and rocks")


def dress():
    made = materials()
    edges(made)
    strips(made)
    stones(made)
