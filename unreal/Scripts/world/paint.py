"""The cars' outsides in a level that stands (dress.py's step paint): build_scene.py's three paint materials made again in place, every car's own paint after its table,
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
float low = Turns > 0.5 ? 0.62 : saturate(1.0 - (Local.z + 45.0) / 42.0);
float lies = saturate(Dust * (low * low * (0.65 + 0.35 * film.x) + 0.03 * film.x + (0.05 + 0.4 * low) * film.y));
lies *= 1.0 - 0.80 * Wet;
Metallic = Metal * (1.0 - lies);
Roughness = clamp(lerp(Rough * lerp(0.84, 1.18, film.x), 0.88, lies), 0.05, 1.0);
// Under rain plastic and rubber drink the light and shine.
Roughness = lerp(Roughness, min(Roughness, 0.24 + 0.10 * film.x), 0.9 * Wet);
return lerp(Colour.rgb * Vertex, float3(0.17, 0.155, 0.135), lies * 0.7) * lerp(1.0, lerp(0.58, 0.92, Metal), Wet);"""

TYRE = re.compile(r"tyre|tire|pneu|rubber", re.IGNORECASE)
# Finishes a model has wrong, by the car's stem and the start of the material's name: colour, metallic, roughness, dust. The McLaren's tail and the BRZ's lower bumper are satin black, which
# mirrors a pale sheen of the sky along its edges; at the models' 0.80 to 0.88 the sun lay on them as one even grey, and the tail that fills the chase picture was brown clay.
# A material named here is dressed even if it has a picture (the McLaren's is one even grey).
FINISH = {("v8", "plastic_black"): ((0.020, 0.020, 0.022), 0.0, 0.36, 0.20), ("v8", "McLaren_black"): ((0.020, 0.020, 0.022), 0.0, 0.36, 0.20),
          ("brz", "black_car_material"): ((0.022, 0.022, 0.024), 0.0, 0.42, 0.20),
          ("brz", "metal"): ((1.25, 1.25, 1.30), 1.0, 0.34, 0.18)}       # its rims, black holes in the wheels until 0.92; times the 0.36 that their mesh has as its vertex colour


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
    made = ue.custom(m, TRIM_HLSL, {"Local": local, "Normal": facing, "Film": ue.texture_object(m, film, "linear", -900, 300), "Colour": ue.vector(m, "Colour", (0.04, 0.04, 0.04, 1.0), -900, 500), "Vertex": scene.linear_vertex_colour(m, -900, 1000),
                                    "Metal": ue.scalar(m, "Metal", 0.0, -900, 650), "Rough": ue.scalar(m, "Rough", 0.6, -900, 730), "Dust": ue.scalar(m, "Dust", 0.6, -900, 810),
                                    "Turns": ue.scalar(m, "Turns", 0.0, -900, 890), "Wet": scene.car_wet(m, -900, 980)}, {"Metallic": 1, "Roughness": 1}, description="Trim")
    return ue.finish(m, usages=("nanite",), base=(made, "return"), metallic=(made, "Metallic"), roughness=(made, "Roughness"), specular=0.5)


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
    master, made = trim_material(), {}
    dressed = tyres = 0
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
                                                scalars={"Metal": 0.0 if tyre else metal, "Rough": 0.74 if tyre else max(rough, 0.05), "Dust": 0.30 if tyre else 0.25 if turns else wanted[3] if wanted else 0.35, "Turns": float(turns)})
                    component.set_material(slot, made[key])
                    dressed, tyres = dressed + 1, tyres + int(tyre)
    log(f"paint: {dressed} flat trims in {len(made)} looks, {tyres} of them tyres")


def paint():
    scene.paint_material()
    scene.paint_solid_material()
    scene.paint_textured_material()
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
