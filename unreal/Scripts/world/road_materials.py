"""The road package inside the Unreal editor: its textures, its materials on the track's own meshes, its stones on the shoulder.

    import road_materials
    road_materials.dress()            # everything, on the open level (a step for dress.py's STEPS: "road": road_materials.dress)

Built with the helpers of ue.py round the code of road_shaders.py; the pictures of road_preview.py come from the same code. Safe to run again.
  M_Road           Road-*        instances MI_Road_<path>: Seed (which section starts the path), DecksA/DecksB (metres of the path that are bridges and ramps: no gravel at the rim there)
  M_RoadShoulder   Shoulder-*    Width (the strip's, metres)
  M_RoadPaint      Lines-*, EdgeLines-*    instances MI_RoadPaint_<path> (Edge 0) and MI_RoadEdge_<path> (Edge 1); glass beads at night as build_scene.retro_material
  M_RoadStone      gravel_*, stone_*    instanced from placements.json; M_RoadRock    rock_*, the same with Painted 0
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


def road_material(maps):
    m = ue.new_material("Road", "M_Road", tangent_space_normal=False)
    inputs = {**surface_inputs(m, maps), "Raining": ue.weather(m, "Rain", -900, 1700), "Vertex": scene.linear_vertex_colour(m, -900, 1800)}
    look = ue.custom(m, road_shaders.ROAD_HLSL, inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1, "Shine": 1}, description="Road")
    return ue.finish(m, usages=("nanite",), **lit(m, look, base=(look, "return"), normal=(look, "WorldNormal"), roughness=(look, "Roughness"), occlusion=(look, "Occlusion"), specular=(look, "Shine")))


def shoulder_material(maps):
    m = ue.new_material("Road", "M_RoadShoulder", tangent_space_normal=False)
    inputs = {**surface_inputs(m, maps), "Width": ue.scalar(m, "Width", 2.6, -900, 1700)}
    look = ue.custom(m, road_shaders.SHOULDER_HLSL, inputs, {"WorldNormal": 3, "Roughness": 1, "Occlusion": 1, "Sent": 3}, description="Shoulder")
    # The sky's blue in a stone's sheen turned the orange pink (build_scene.shoulder_material): a low specular keeps it orange. At 0.2 a low sun's sheen still made beach sand of it (0.92).
    return ue.finish(m, usages=("nanite",), **lit(m, look, sent="Sent", base=(look, "return"), normal=(look, "WorldNormal"), roughness=(look, "Roughness"), occlusion=(look, "Occlusion"), specular=0.05))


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


STONE_HLSL = """// A loose stone: the mesh's own colour on the skin's grain, each a little lighter or darker, darker when wet; dust on what looks up, as on the
// strip it lies on (road_shaders.py Weathered).
float3 c = Skin * Vertex * lerp(1.25 + 0.55 * Chance, 0.82 + 0.40 * Chance, Painted);
float grey = dot(c, float3(0.2126, 0.7152, 0.0722));
float top = saturate(Up.z);
// Rocks (Painted 0) as they were matched. The strip's stones: the sunlit ground round a stone of three centimetres throws light back on the sides it turns away from the sun, which nothing in the
// engine works out at that size: against the light they are charcoal, a tenth of the ground beside them, where photographs show a third to a half. So these sides are paler, and only these: lifted
// all round, the stones are white crumbs as soon as the sun stands behind the camera. sun: 1 from 20000 lux on; under a grey sky the light comes from everywhere, and by the moon's two lux
// the lifted sides would glow in the headlamps.
float sun = saturate(dot(View.AtmosphereLightIlluminanceOnGroundPostTransmittance[0].rgb, 1.0 / 60000.0));
float turned = saturate(0.20 - 1.6 * dot(Up, View.AtmosphereLightDirection[0].xyz)) * (1.0 - top) * sun;
float3 rock = lerp(lerp(c, grey * float3(1.14, 0.98, 0.84), 0.15), float3(0.255, 0.150, 0.088) * (0.72 + 2.5 * grey), 0.35 + 0.40 * top) * float3(0.89, 0.70, 0.39) * (1.0 + 0.9 * Chance);
// The strip they lie on is dustier since 0.97: at the crusher's tones alone the stones were dark pellets on it, a sixth of its light where photographs show a third to a half.
float3 stone = lerp(c, float3(0.195, 0.128, 0.066) * (0.62 + 4.0 * grey), 0.14 + 0.16 * top * top) * lerp(1.50, 5.0, turned);
c = lerp(rock, stone, Painted) * Tint;
Roughness = lerp(0.95, 0.45, Wetness);
return c * lerp(1.0, 0.55, Wetness);"""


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
                                     "Up": node(m, unreal.MaterialExpressionVertexNormalWS, -900, 850)}, {"Roughness": 1}, description="Stone")
    return ue.finish(m, usages=("nanite", "instances"), base=(look, "return"), normal=(bump, "RGB"), roughness=(look, "Roughness"), specular=0.05)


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
    road, shoulder, paint = road_material(maps), shoulder_material(maps), paint_material(maps)
    pad(maps)
    made = {"stone": stone_material(), "rock": stone_material("M_RoadRock", 0.0)}
    ends = [whole(path) or 1.0e6 for path in PATHS]                                       # physics/Race/RoadWater.cs keeps the same four numbers
    for seed, path in enumerate(PATHS):
        d, long, length = decks(path), span(path), whole(path) or 1.0e6
        log(f"road: {path} is {length:.1f} m, its sections lie {long:.2f} m long")
        common = dict(scalars={"Seed": float(seed), "Span": long, "PathLength": length}, vectors={"DecksA": d[:4], "DecksB": d[4:], "Ends": ends})
        made["Road", path] = ue.instance("Road", f"MI_Road_{path}", road, **common)
        made["Shoulder", path] = ue.instance("Road", f"MI_RoadShoulder_{path}", shoulder, scalars={"Seed": float(seed)})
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
            for slot in range(component.get_num_materials()):
                component.set_material(slot, material)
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
        # The patches lie a little deeper than they were made: only their upper stones stand out of the strip's own.
        ue.instances(f"RoadStones-{name}", mesh, ue.transforms(rows, sink=0.014 if name.startswith("gravel") else 0.0), default=made["rock" if name.startswith("rock") else "stone"], cull=entry["cull"], shadows=entry["shadow"], folder="World/Road")
        total += len(rows)
    log(f"road: {total} gravel patches, stones and rocks")


def dress():
    made = materials()
    edges(made)
    strips(made)
    stones(made)
