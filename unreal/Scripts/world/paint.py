"""The cars' outsides in a level that stands (dress.py's step paint): build_scene.py's three paint materials and its lamp lens made again in place, every car's own paint and lamps after its table,
and one material for what a model gives one flat value (trim, rubber, rims, discs), which brings the road's film and dust and a tyre's own black."""
import os
import re

import unreal

import ue
from ue import SOURCES, eal, log, mel, scene

TRIM_HLSL = """// Trim, rubber, rims, discs: the model's own value under what a week on the road leaves on it.
float2 side = abs(Normal.x) > abs(Normal.y) && abs(Normal.x) > abs(Normal.z) ? Local.yz : abs(Normal.y) > abs(Normal.z) ? Local.xz : Local.xy;
float2 film = float2(0.5, 0.0);
#if !RAYHITGROUPSHADER
side /= 110.0;
film = Film.SampleGrad(FilmSampler, side, ddx(side), ddy(side)).rg;
#endif
// The car's frame has its origin at the centre of gravity, 45 cm over the road; a wheel's turns with it, so its dust lies evenly. As on the paint (build_scene.py CLEAR_COAT_HLSL).
float stood = saturate((Dust - 1.0) / 6.0), much = min(Dust, 1.0) + max(Dust - 1.0, 0.0) / (1.0 + 0.4 * max(Dust - 1.0, 0.0));
float low = Turns > 0.5 ? 0.62 : saturate(1.0 - (Local.z + 45.0 - 60.0 * stood * (film.x - 0.5)) / lerp(42.0, 105.0, stood));
float lies = much * (low * low * (0.65 + 0.35 * film.x) + 0.03 * film.x + (0.05 + 0.4 * low) * film.y);
lies = 1.0 - exp(-lies * (1.0 + 0.5 * lies));
lies *= 1.0 - 0.80 * Wet;
// With the sun low, upright black plastic stands square to it while the road beside it takes it at a slant, ten times weaker: the chin, the grille and the sills were lighter than the asphalt, tan like
// clay with the dust that lies on them. In life the grain's own shadows and the thin film keep them black. The measure of a low sun is the road's (road_shaders.py); metal and what is wet stay.
float low_sun = 1.0 - smoothstep(0.12, 0.50, abs(ResolvedView.AtmosphereLightDirection[0].z));
// Only what looks at that sun: with the same correction on what sees nothing but the blue sky, rubber and plastic were navy in the car's own shade (0.98).
float sunny = low_sun * smoothstep(0.0, 0.3, dot(normalize(Facing), ResolvedView.AtmosphereLightDirection[0].xyz));
float3 own = Colour.rgb * Vertex;
float black = sunny * (1.0 - Metal) * (1.0 - Wet) * (1.0 - smoothstep(0.05, 0.11, max(own.r, max(own.g, own.b))));
lies *= 1.0 - 0.60 * black;
own *= 1.0 - 0.45 * black;
// And cooler: what is left of such a sun is three times as red as blue, and the film's curve doubles that near black, so that grey plastic was brass (cars.py, CABIN_HLSL). A colour of its own stays.
own *= lerp(float3(1.0, 1.0, 1.0), float3(0.80, 1.05, 1.62), black * (1.0 - smoothstep(0.15, 0.35, 1.0 - min(own.r, min(own.g, own.b)) / max(max(own.r, max(own.g, own.b)), 0.0001))));
Metallic = Metal * (1.0 - lies);
Roughness = clamp(lerp(Rough * lerp(0.84, 1.18, film.x), 0.88, lies), 0.05, 1.0);
// With the sun low ahead of the car rough black sent it back at the eye behind as strongly as a smooth plastic does, up to five times the light of the road beside it, and stood there cream white: its
// grain shades itself in light so flat. By day, on smooth plastic, on metal and in the rain everything mirrors as ever.
Specular = 0.5 * lerp(1.0, 0.12, sunny * smoothstep(0.45, 0.70, Rough) * (1.0 - Metal) * (1.0 - Wet));
// Under rain plastic and rubber drink the light and shine.
Roughness = lerp(Roughness, min(Roughness, 0.24 + 0.10 * film.x), 0.9 * Wet);
// A bar two fingers thick before a dark bay (SKY): the engine's bounced light does not find it, in the car's own shade it had a fifteenth of what a path tracer gives it. What it sends back of the sky, its
// upper edge most, comes from the air's light (MPC_Weather, cd/m2): on a clear day a sixth of that is the sky's, under a deck of cloud more, though with 0.60 of it they were grey wires (Leaf: LeafLight, 1 in a midday sun).
float clouded = max(Wet, (1.0 - low_sun) * (1.0 - smoothstep(0.4, 0.9, Leaf)));
Glow = Sky * Air.rgb * lerp(0.17, 0.28, clouded) * lerp(float3(0.92, 1.0, 1.10), float3(1.0, 1.0, 1.0), clouded) * lerp(0.4, 1.0, saturate(Normal.z));
return lerp(own, float3(0.17, 0.155, 0.135), lies * 0.7) * lerp(1.0, lerp(0.58, 0.92, Metal), Wet);"""

TYRE_HLSL = """// A tyre with pictures of its own (car_outside.py's CarTyre, the McLaren's tire-low). With the sun low on it it hardly mirrors (TRIM_HLSL); by day it does as any plastic, for in the car's shade that is half
// of the light it has, and without it the tyre was a black hole. Wet it is darker and shines.
// Small 1: the sheet of the small parts (car_outside.py's CarSmall: grilles, the 458's tail, tips, discs), which holds metal too. It is drawn as the importer's material drew it until 0.98, but its blacks
// follow the trim's rule under a low sun: the 458's tail stood there three times as light as the road, the colour of sand.
float low_sun = 1.0 - smoothstep(0.12, 0.50, abs(ResolvedView.AtmosphereLightDirection[0].z));
float sunny = low_sun * smoothstep(0.0, 0.3, dot(normalize(Facing), ResolvedView.AtmosphereLightDirection[0].xyz));
float3 own = Base * Gain * lerp(float3(1.0, 1.0, 1.0), Vertex, Small);
Metallic = Orm.b * Small;
float wet = Wet * (1.0 - Small), black = sunny * lerp(1.0, (1.0 - Metallic) * (1.0 - Wet) * (1.0 - smoothstep(0.05, 0.11, max(own.r, max(own.g, own.b)))), Small);
Roughness = lerp(Orm.g, min(Orm.g, 0.34), 0.9 * wet);
Specular = lerp(lerp(0.5, 0.08, black * (1.0 - wet)), lerp(0.04, 0.005, black), Small);
Occlusion = Orm.r;
// Cooler and a fifth darker in such a sun, as every black (TRIM_HLSL): a parked car's tyres at sunrise looked like wooden barrels. And a step
// cooler than those: with their factors a tyre was still plainly redder than the white plate between the two. In the car's shade it is neutral: rubber has no colour.
return own * lerp(1.0, 0.75, wet) * lerp(float3(1.0, 1.0, 1.0), lerp(0.80 * float3(0.68, 1.07, 1.95), 0.55 * float3(0.80, 1.05, 1.62), Small), black);"""

TYRE = re.compile(r"tyre|tire|pneu|rubber", re.IGNORECASE)
# A model's own tyre pictures, by the start of the material's name: how much lighter they must be. The Mercedes' rubber sends back 1.0 % of the light, that of car_outside.py's tyres 3; with the importer's
# material, which hardly mirrors, its wheels stood in black holes.
TYRE_GAIN = {"mat_tires": 2.7}
# Finishes a model has wrong, by the car's stem and the start of the material's name: colour, metallic, roughness, dust. The McLaren's tail and the BRZ's lower bumper are satin black, which
# mirrors a pale sheen of the sky along its edges; at the models' 0.80 to 0.88 the sun lay on them as one even grey, and the tail that fills the chase picture was brown clay.
# A material named here is dressed even if it has a picture (the McLaren's is one even grey).
FINISH = {("v8", "plastic_black"): ((0.020, 0.020, 0.022), 0.0, 0.36, 0.20), ("v8", "McLaren_black"): ((0.020, 0.020, 0.022), 0.0, 0.36, 0.20),
          ("brz", "black_car_material"): ((0.022, 0.022, 0.024), 0.0, 0.42, 0.20),
          ("brz", "metal"): ((1.25, 1.25, 1.30), 1.0, 0.34, 0.18),       # its rims, black holes in the wheels until 0.92; times the 0.36 that their mesh has as its vertex colour
          # The Testarossa's chin, grilles, louvres and sills: at the model's 0.035 the louvres before the engine were mid-grey wires in the sun. And its silencer, which shone through them like chain
          # mail: a rusty thing in the dark behind black slats (the plates behind the brake discs have the same name and go dark with it).
          # The slats across its tail (car_outside.py, bars) are only a little less dull than the rest: as satin (0.40) they were silver wires in a glancing sun. What they have in the car's own shade is SKY's.
          ("flat12", "tailslats"): ((0.018, 0.018, 0.019), 0.0, 0.62, 0.12),
          ("flat12", "black_blactec"): ((0.016, 0.016, 0.017), 0.0, 0.80, 0.12), ("flat12", "metel"): ((0.030, 0.026, 0.023), 0.0, 0.85, 0.30)}


# How much of the sky a thin bar in the open gives back, by the start of the material's name (TRIM_HLSL, Glow).
SKY = {"tailslats": 0.07}


def finish_of(car, material):
    name = material.get_name().removeprefix("MI_").removeprefix("GLP_")
    return next((v for (stem, start), v in FINISH.items() if stem == scene.car_stem(car.get_actor_label()) and name.lower().startswith(start.lower())), None)
SEAL = re.compile(r"seal", re.IGNORECASE)


def trim_material():
    m = ue.new_material("Cars", "M_CarTrim")
    node = scene.node
    m.set_editor_property("two_sided", True)
    position = node(m, unreal.MaterialExpressionWorldPosition, -1100, 0)
    local = node(m, unreal.MaterialExpressionTransformPosition, -900, 0, transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                 transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    mel.connect_material_expressions(position, "", local, "")
    facing = node(m, unreal.MaterialExpressionTransform, -900, 150, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
                  transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
    mel.connect_material_expressions(node(m, unreal.MaterialExpressionVertexNormalWS, -1100, 150), "", facing, "")
    film = scene.number_map("Cars", "film", os.path.join(SOURCES, "Cars", "film.png"))
    air, leaf = (node(m, unreal.MaterialExpressionCollectionParameter, -900, y, collection=eal.load_asset("/Game/GrudgeLap/Materials/MPC_Weather"), parameter_name=name) for name, y in (("AirLight", 1080), ("LeafLight", 1280)))
    made = ue.custom(m, TRIM_HLSL, {"Facing": node(m, unreal.MaterialExpressionVertexNormalWS, -1100, 230), "Air": air, "Leaf": leaf, "Sky": ue.scalar(m, "Sky", 0.0, -900, 1180), "Local": local, "Normal": facing, "Film": ue.texture_object(m, film, "linear", -900, 300), "Colour": ue.vector(m, "Colour", (0.04, 0.04, 0.04, 1.0), -900, 500), "Vertex": scene.linear_vertex_colour(m, -900, 1000),
                                    "Metal": ue.scalar(m, "Metal", 0.0, -900, 650), "Rough": ue.scalar(m, "Rough", 0.6, -900, 730), "Dust": ue.scalar(m, "Dust", 0.6, -900, 810),
                                    "Turns": ue.scalar(m, "Turns", 0.0, -900, 890), "Wet": scene.car_wet(m, -900, 980)}, {"Metallic": 1, "Roughness": 1, "Specular": 1, "Glow": 3}, description="Trim")
    return ue.finish(m, usages=("nanite",), emissive=(made, "Glow"), base=(made, "return"), metallic=(made, "Metallic"), roughness=(made, "Roughness"), specular=(made, "Specular"))


def tyre_material():
    m = ue.new_material("Cars", "M_CarTyre")
    reads = {}
    for i, (name, kind, stand_in) in enumerate((("Base", "opaque", "plain_white"), ("Orm", "mask", "plain_masks"), ("Normal", "normal", "plain_normal"))):
        default = ue.texture("Built", f"T_{stand_in}", os.path.join(SOURCES, "Built", f"{stand_in}.png"), kind)
        reads[name] = scene.node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, 250 * i, parameter_name=name, texture=default, sampler_type=ue.KIND[kind][2])
    made = ue.custom(m, TYRE_HLSL, {"Base": (reads["Base"], "RGB"), "Orm": (reads["Orm"], "RGB"), "Gain": ue.scalar(m, "Gain", 1.0, -900, 900), "Small": ue.scalar(m, "Small", 0.0, -900, 980), "Wet": scene.car_wet(m, -900, 800),
                                    "Vertex": scene.linear_vertex_colour(m, -900, 1140), "Facing": scene.node(m, unreal.MaterialExpressionVertexNormalWS, -900, 1060)}, {"Metallic": 1, "Roughness": 1, "Specular": 1, "Occlusion": 1}, description="Tyre")
    return ue.finish(m, usages=("nanite",), base=(made, "return"), normal=(reads["Normal"], "RGB"), metallic=(made, "Metallic"), roughness=(made, "Roughness"), occlusion=(made, "Occlusion"), specular=(made, "Specular"))


def tyre_look(car, material, master):
    """The car's own tyre pictures, out of the importer's material, under M_CarTyre; None without a colour or a relief. A tyre without a picture of its roughness keeps the plain one, dull all over."""
    maps = {name: mel.get_material_instance_texture_parameter_value(material, own) for name, own in (("Base", "BaseColorTexture"), ("Orm", "MetallicRoughnessTexture"), ("Normal", "NormalTexture"))}
    maps = {name: picture for name, picture in maps.items() if picture is not None and picture.get_path_name().startswith("/Game/")}
    if not {"Base", "Normal"} <= set(maps):
        return None
    gain = next((v for start, v in TYRE_GAIN.items() if material.get_name().startswith(start)), 1.0)
    small = material.get_name().startswith("CarSmall")
    return ue.instance("Cars", f"MI_{'Small' if small else 'Tyre'}_{car.get_actor_label()}", master, textures=maps, scalars={"Gain": gain, "Small": float(small)})


def flat(material):
    """(colour, metallic, roughness) of a material the importer made from one flat value of a model, else None: a material with a texture of its own stays."""
    if not isinstance(material, unreal.MaterialInstanceConstant) or not material.get_path_name().startswith("/Game/"):
        return None
    base = material.get_base_material()
    if base is None or not base.get_name().startswith("M_Default") or base.get_editor_property("blend_mode") != unreal.BlendMode.BLEND_OPAQUE or material.get_name().startswith("GLP_"):
        return None
    for entry in material.get_editor_property("texture_parameter_values"):
        texture = entry.get_editor_property("parameter_value")
        if texture is not None and texture.get_path_name().startswith("/Game/"):
            return None
    for entry in material.get_editor_property("vector_parameter_values"):
        name = str(entry.get_editor_property("parameter_info").get_editor_property("name"))
        value = entry.get_editor_property("parameter_value")
        if name.startswith("Emissive") and max(value.r, value.g, value.b) > 0.001:
            return None
    colour = mel.get_material_instance_vector_parameter_value(material, "BaseColorFactor")
    return colour, mel.get_material_instance_scalar_parameter_value(material, "MetallicFactor"), mel.get_material_instance_scalar_parameter_value(material, "RoughnessFactor")


def trims():
    master, black, made = trim_material(), tyre_material(), {}
    dressed = tyres = new = 0
    for car in ue.actor_sub.get_all_level_actors():
        if car is None or not any(re.fullmatch(r"GLP\.Car\d*", str(t)) for t in car.get_editor_property("tags")):
            continue
        for actor in scene.descendants(car):
            label = actor.get_actor_label()
            if not label.startswith("Mdl_") or label.startswith("Mdl_Cabin"):
                continue
            turns, up = False, actor
            while up is not None and up != car:
                turns = turns or up.get_actor_label().startswith("Wheel")
                up = up.get_attach_parent_actor()
            for component in actor.get_components_by_class(unreal.StaticMeshComponent):
                for slot in range(component.get_num_materials()):
                    material = component.get_material(slot)
                    if material is not None and (material.get_name().startswith("CarSmall") or turns and material.get_name().startswith(("CarTyre", "tire-low", *TYRE_GAIN))):
                        key = material.get_path_name()
                        if key not in made:
                            made[key] = tyre_look(car, material, black)
                        if made[key] is not None:
                            component.set_material(slot, made[key])
                            new += 1
                        continue
                    wanted = finish_of(car, material) if material is not None else None
                    said = flat(material)
                    if said is None and wanted is None:
                        continue
                    colour, metal, rough = said if wanted is None else (unreal.LinearColor(*wanted[0], 1.0), wanted[1], wanted[2])
                    tyre = turns and bool(TYRE.search(material.get_name()))
                    key = (material.get_path_name(), turns)
                    if key not in made:
                        most = 0.9 if wanted is None else 4.0
                        tint = (0.022, 0.0215, 0.021, 1.0) if tyre else (min(colour.r, most), min(colour.g, most), min(colour.b, most), 1.0)
                        name = f"MI_Trim_{car.get_actor_label()}_{material.get_name()}{'_turning' if turns else ''}"
                        made[key] = ue.instance("Cars", re.sub(r"[^A-Za-z0-9_]", "_", name)[:120], master, vectors={"Colour": tint},
                                                scalars={"Metal": 0.0 if tyre else metal, "Rough": 0.74 if tyre else max(rough, 0.05), "Dust": 0.30 if tyre else 0.25 if turns else wanted[3] if wanted else 0.35, "Turns": float(turns),
                                                         "Sky": next((v for start, v in SKY.items() if material.get_name().lower().startswith(start)), 0.0)})
                    component.set_material(slot, made[key])
                    dressed, tyres = dressed + 1, tyres + int(tyre)
    log(f"paint: {dressed} flat trims in {len(made)} looks, {tyres} of them tyres; {new} tyres with pictures of their own")


def lamps():
    """The lamps' lenses: their material as build_scene.py has it now, and on every car's lens how red its glass is (scene.LENS_FULL)."""
    scene.brake_lamp_material()
    lenses = 0
    for data in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path("/Game", recursive=True):
        name = str(data.asset_name)
        if not name.startswith("MI_Brake_"):
            continue
        instance = data.get_asset()
        label = name[len("MI_Brake_"):].rsplit("_", 1)[0]
        mel.set_material_instance_scalar_parameter_value(instance, "Full", scene.LENS_FULL.get(scene.car_stem(label), 0.30))
        mel.update_material_instance(instance)
        eal.save_loaded_asset(instance, False)
        lenses += 1
    log(f"paint: {lenses} lamp lenses")


def paint():
    scene.paint_material()
    scene.paint_solid_material()
    scene.paint_textured_material()
    scene.skid_material()
    scene.glass_material()
    scene.rear_glass_material()
    lamps()
    real = left = 0
    for data in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path("/Game", recursive=True):
        name = str(data.asset_name)
        if not name.startswith("MI_Paint_PlayerCar"):
            continue
        instance = data.get_asset()
        label = name[len("MI_Paint_"):].rsplit("_", 1)[0]
        colour = mel.get_material_instance_vector_parameter_value(instance, "Paint")
        if scene.factory_paint(label, instance, colour):
            real += 1
        else:
            left += 1
        mel.update_material_instance(instance)
        eal.save_loaded_asset(instance, False)
    log(f"paint: {real} factory paints, {left} left as the model has them")
    trims()
