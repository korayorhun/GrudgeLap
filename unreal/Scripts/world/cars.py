"""The cars whose cabins (or bodies) were made again for this version (dress.py's step cars): Import/World/Cars/car_<key>.glb in place of the level's older ones.

Import/Cars/<key>.glb is a car as tools/prepare_car_models.py writes it (CarModel with Body, Wheel0-3, Steering, Eye, Dials, Mirror), its cabin taken out of the
body into nodes Cabin_<part>, whose materials C_<name> say in their extras which surface of Import/Cabin/surfaces.json they are; cars_prepare.py makes the level's
file from it. A surface is a tile that repeats every so many metres on texture coordinates in metres; the mesh's vertex colours carry wear (rgb) and the
occlusion of the cabin round it (alpha). The needles (Needle_<gauge>) and the live pictures (Live_<name>) get the tags the game finds them by.

GLP_CARS=<key,...> limits a run to those cars."""
import json
import os

import unreal

import stale
import ue
from ue import SOURCES, eal, log, mel, scene

KEYS = ["flat12", "v8", "hothatch", "five", "turbohatch", "saloon", "estate", "fleet", "458", "bravohgt", "bravo16", "leoncupra", "brz", "clio"]
CABIN = os.path.join(os.path.dirname(SOURCES), "Cabin")

CABIN_HLSL = """// A cabin's surface: the tile under its tint and its wear; what stands round it keeps the light off; a cloth's nap shines where it is seen edge on.
float edge = 1.0 - saturate(abs(dot(normalize(N), normalize(V))));
float3 c = Base * Tint * Vertex.rgb;
c *= 1.0 + Fuzz * 1.8 * edge * edge * edge;
Occlusion = Orm.r * Vertex.a;
Roughness = clamp(Orm.g * Rough, 0.04, 1.0);
Specular = lerp(Shine, 0.18, saturate(Fuzz)) * lerp(0.35, 1.0, Vertex.a);
return c;"""


CABIN_FILL_HLSL = """// The daylight that comes in through the windows (MPC_Weather's AirLight; a: the share of the light outside that reaches a cabin): mostly from above and the
// sides, less in the gaps and the footwell (the vertex colours' occlusion).
return Colour * Shade * Air.rgb * Air.a * lerp(0.3, 1.0, saturate(N.z * 0.5 + 0.5));"""


def daylight(m, colour, shade, x, y):
    """The light a cabin's surface gives back of the day outside, cd/m2: the engine's own bounced light hardly finds its way in."""
    air = scene.node(m, unreal.MaterialExpressionCollectionParameter, x, y, collection=eal.load_asset("/Game/GrudgeLap/Materials/MPC_Weather"), parameter_name="AirLight")
    return ue.custom(m, CABIN_FILL_HLSL, {"Colour": colour, "Shade": shade, "Air": air, "N": scene.node(m, unreal.MaterialExpressionPixelNormalWS, x, y + 100)}, {}, x=x + 300, y=y, description="Daylight in the cabin")


def both(m, a, b, x, y):
    made = scene.node(m, unreal.MaterialExpressionAdd, x, y)
    mel.connect_material_expressions(a, "", made, "A")
    mel.connect_material_expressions(b, "", made, "B")
    return made


def lamps_on(m, x, y):
    """1 while the car's lamps are lit (dusk to dawn), else 0: the dials' own light goes with them."""
    return scene.node(m, unreal.MaterialExpressionCollectionParameter, x, y, collection=eal.load_asset("/Game/GrudgeLap/Materials/MPC_Night"), parameter_name="LampOn")


def shining(m, light, x, y):
    """A glow given as a share of the screen's white, whatever the exposure (build_scene.screen_material)."""
    screen = scene.node(m, unreal.MaterialExpressionEyeAdaptationInverse, x, y)
    mel.connect_material_expressions(light, "", screen, "")
    return screen


def live_master():
    """The quads whose picture the game draws (an odometer's drums, a display): Day is the share of the screen's white it glows with by day, Night with the lamps lit."""
    m = ue.new_material("Cars", "M_CabinLive")
    node = scene.node
    panel = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Panel", texture=eal.load_asset("/Engine/EngineResources/DefaultTexture"))
    light = ue.custom(m, "return Panel * lerp(Day, Night, On);", {"Panel": (panel, "RGB"), "Day": ue.scalar(m, "Day", 0.0, -900, 250), "Night": ue.scalar(m, "Night", 0.35, -900, 330), "On": lamps_on(m, -900, 410)},
                      {}, description="Live")
    day = daylight(m, (panel, "RGB"), scene.node(m, unreal.MaterialExpressionConstant, -900, 600, r=0.8), -900, 500)
    return ue.finish(m, usages=("nanite",), base=(panel, "RGB"), roughness=0.32, specular=0.4, emissive=both(m, shining(m, light, -150, 300), day, 50, 300))


def cabin_master():
    m = ue.new_material("Cars", "M_Cabin")
    node = scene.node
    uv = node(m, unreal.MaterialExpressionMultiply, -1300, 0)
    mel.connect_material_expressions(node(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0), "", uv, "A")
    mel.connect_material_expressions(ue.scalar(m, "Repeats", 1.0, -1500, 100), "", uv, "B")
    reads = {}
    for i, (name, kind, stand_in) in enumerate((("Base", "opaque", "plain_white"), ("Orm", "mask", "plain_masks"), ("Normal", "normal", "plain_normal"))):
        default = ue.texture("Built", f"T_{stand_in}", os.path.join(SOURCES, "Built", f"{stand_in}.png"), kind)
        reads[name] = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -1050, 250 * i, parameter_name=name, texture=default, sampler_type=ue.KIND[kind][2])
        mel.connect_material_expressions(uv, "", reads[name], "UVs")
    vertex = scene.linear_vertex_colour(m, -1050, -500)
    raw = node(m, unreal.MaterialExpressionVertexColor, -1050, -350)
    rgba = node(m, unreal.MaterialExpressionAppendVector, -800, -450)
    mel.connect_material_expressions(vertex, "", rgba, "A")
    mel.connect_material_expressions(raw, "A", rgba, "B")
    made = ue.custom(m, CABIN_HLSL, {"Base": (reads["Base"], "RGB"), "Orm": (reads["Orm"], "RGB"), "Vertex": rgba, "Tint": ue.vector(m, "Tint", (1.0, 1.0, 1.0, 1.0), -1050, 800),
                                     "Rough": ue.scalar(m, "Rough", 1.0, -1050, 950), "Fuzz": ue.scalar(m, "Fuzz", 0.0, -1050, 1030), "Shine": ue.scalar(m, "Shine", 0.5, -1200, 1030), "N": node(m, unreal.MaterialExpressionVertexNormalWS, -1050, 1100),
                                     "V": node(m, unreal.MaterialExpressionCameraVectorWS, -1050, 1200)}, {"Occlusion": 1, "Roughness": 1, "Specular": 1}, description="Cabin")
    metal = node(m, unreal.MaterialExpressionMultiply, -700, 1000)
    mel.connect_material_expressions(reads["Orm"], "B", metal, "A")
    mel.connect_material_expressions(ue.scalar(m, "Metal", 0.0, -1050, 1300), "", metal, "B")
    bump = ue.custom(m, "return normalize(float3(Normal.xy * Bump, max(Normal.z, 0.05)));", {"Normal": (reads["Normal"], "RGB"), "Bump": ue.scalar(m, "Bump", 1.0, -1050, 1380)}, {}, y=500, description="Bump")
    lit = ue.custom(m, "return Base * Lit.rgb * On;", {"Base": (reads["Base"], "RGB"), "Lit": ue.vector(m, "Lit", (0.0, 0.0, 0.0, 0.0), -1050, 1500), "On": lamps_on(m, -1050, 1650)}, {}, y=1500, description="Lit")
    return ue.finish(m, usages=("nanite",), base=(made, "return"), normal=bump, roughness=(made, "Roughness"), occlusion=(made, "Occlusion"), specular=(made, "Specular"), metallic=metal,
                     emissive=both(m, shining(m, lit, -150, 1500), daylight(m, (made, "return"), (made, "Occlusion"), -600, 1750), 50, 1500))


def level_materials():
    """What build_scene.car_materials made for the older cars, as it stands in the level's content."""
    at = lambda name: eal.load_asset(f"/Game/GrudgeLap/Materials/{name}")
    return {"paint": at("M_CarPaint"), "paint_solid": at("M_CarPaintSolid"), "paint_textured": at("M_CarPaintTextured"), "brake": at("M_BrakeLamp"), "glass": at("M_Glass"), "glass_inside": at("M_GlassInside"),
            "mirror": at("M_Mirror"), "cabin": at("M_CabinTriplanar"), "cabin_instances": {}}


def surfaces(package, path, master):
    """The instances of M_Cabin a car's file asks for: material name -> instance."""
    table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
    _, doc = ue.glb_names(path)
    made = {}
    for entry in doc.get("materials", []):
        name, extras = entry.get("name", ""), entry.get("extras", {})
        if not name.startswith("C_") or "surface" not in extras:
            continue
        row = table[extras["surface"]]
        pbr = entry.get("pbrMetallicRoughness", {})
        maps = {}
        for parameter, key, kind in (("Base", "base", "opaque"), ("Orm", "orm", "mask"), ("Normal", "normal", "normal")):
            if row.get(key):
                file = os.path.join(CABIN, row[key])
                # A drawn face (one metre to the sheet) is read by the driver from the first frame on: it stays whole in memory.
                maps[parameter] = ue.texture("Cabin", "T_" + os.path.splitext(os.path.basename(file))[0], file, kind, flip_green=kind == "normal", stay=key == "base" and row["metres"] == 1.0)
        tint = tuple(pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0)))
        scalars = {"Repeats": 1.0 / row["metres"], "Rough": pbr.get("roughnessFactor", 1.0), "Metal": pbr.get("metallicFactor", 0.0), "Fuzz": extras.get("fuzz", row.get("fuzz", 0.0)), "Bump": extras.get("bump", row.get("bump", 1.0)),
                   "Shine": extras.get("specular", row.get("specular", 0.5))}
        # Lit: a face or a legend that shines at night, its colour (linear) as a share of the screen's white.
        light = tuple(extras.get("lit", row.get("lit", (0.0, 0.0, 0.0))))[:3] + (0.0,)
        made[name] = ue.instance(package, f"MI_{name}", master, scalars=scalars, vectors={"Tint": tint, "Lit": light}, textures=maps)
    return made


def gauges(key, package, car, path, live):
    """The tags of the needles, the live pictures and the seat (cars_prepare.py puts <key>.json into the level file); returns what was found."""
    _, doc = ue.glb_names(path)
    said = doc.get("asset", {}).get("extras", {}).get("glp", {})
    parts = list(scene.descendants(car))
    def part(name):
        return next((a for a in parts if a.get_actor_label() == name), None) or next((a for a in parts if a.get_actor_label().startswith(name + "_") and not a.get_actor_label().startswith("Mdl_")), None)
    found = []
    for gauge, scale in said.get("needles", {}).items():
        actor = part(f"Needle_{gauge}")
        if actor is None:
            log(f"cars: {key} has no node Needle_{gauge}")
            continue
        scene.tag(actor, f"GLP.Needle.{gauge}=" + ",".join(f"{v:g}:{d:g}" for v, d in scale))
        found.append(gauge)
    for name, colour in said.get("live", {}).items():
        holder = part(f"Live_{name}")
        if holder is None:
            log(f"cars: {key} has no node Live_{name}")
            continue
        look = ue.instance(package, f"MI_Live_{name}", live, scalars={"Day": 0.0 if name in ("odo", "trip") or colour == "dark" else 0.30, "Night": 0.35})
        for actor in [holder] + list(scene.descendants(holder)):
            for component in actor.get_components_by_class(unreal.StaticMeshComponent):
                component.set_material(0, look)
                scene.tag(actor, f"GLP.Live.{name}" + (f".{colour}" if colour else ""))
        found.append("live " + name)
    if said.get("seat"):
        scene.tag(car, f"GLP.Seat={said['seat']}")
    return found


def room(key):
    """A folder of its own for this import. A car comes in as a whole scene, actors and assets together; where another level had the same car made before, its
    assets are in the way and cannot be made twice at one path."""
    n = 1
    while eal.does_directory_exist(f"{ue.GAME}/Cars/{key}/v{n}"):
        n += 1
    return f"Cars/{key}/v{n}"


def bring(package, path):
    """The file's car into the level, as build_scene.import_car does it: its root actor."""
    scene_actors = ue.actor_sub
    before = {a.get_path_name() for a in scene_actors.get_all_level_actors() if a is not None}
    source = unreal.InterchangeManager.create_source_data(path)
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.override_pipelines = [scene.pipeline("/Interchange/Pipelines/DefaultGLTFSceneAssetsPipeline", "TrackAssets", {"collision": False}), scene.GLTF_MATERIALS,
                                 unreal.SoftObjectPath("/Interchange/Pipelines/DefaultSceneLevelPipeline.DefaultSceneLevelPipeline")]
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    manager.import_scene(f"{ue.GAME}/{package}/", source, params)
    manager.wait_until_all_tasks_done(False)
    added = [a for a in scene_actors.get_all_level_actors() if a is not None and a.get_path_name() not in before]
    root = next((a for a in added if a.get_actor_label().startswith("PlayerCar")), None)
    if root is None:
        raise RuntimeError(f"{path}: no PlayerCar among {len(added)} imported actors")
    return root


def close_stand_in(mesh):
    """Rays meet the surface the eye sees: the ray-traced stand-in within a thousandth of the part's size (a dashboard's vents and lips stay), where the engine's own
    choice for a whole car was 25 to 31 mm off."""
    settings = mesh.get_editor_property("nanite_settings").copy()                    # a copy: ue.nanite_settings
    settings.generate_fallback = unreal.NaniteGenerateFallback.ENABLED
    settings.fallback_target = unreal.NaniteFallbackTarget.RELATIVE_ERROR
    settings.fallback_relative_error = 0.1
    mesh.modify()
    mesh.set_editor_property("nanite_settings", settings)
    eal.save_loaded_asset(mesh, False)


def ready(car, copies):
    """The file's own materials on a car, still on the engine's glTF parents, move to the level's copies of those (build_scene.vertex_colour_parent): they have the
    usage flags the parts need, without which the game draws the engine's default material, and the vertex colours."""
    moved = set()
    for component in scene.mesh_components(car):
        for slot in range(component.get_num_materials()):
            worn = component.get_material(slot)
            if not isinstance(worn, unreal.MaterialInstanceConstant) or worn.get_base_material().get_path_name().startswith("/Game/"):
                continue
            mel.set_material_instance_parent(worn, scene.vertex_colour_parent(worn.get_editor_property("parent"), copies))
            mel.update_material_instance(worn)
            eal.save_loaded_asset(worn)
            moved.add(worn.get_name())
    return moved


def settle_spares(package, master):
    """The cabin's surfaces are on the car's components; its meshes still name the file's own materials for the same slots, on the engine's glTF parents, which lack the
    flag for Nanite: the packaged game reports each of them as drawn with the engine's default material, among which a real one would go unseen. They go under the
    cabin's master, which has the flag; nothing wears them, so that costs no shader. To be called after ready(), which moves what is worn."""
    spares = 0
    for path in eal.list_assets(f"{ue.GAME}/{package}", recursive=True):
        if "/Materials/" not in path:
            continue
        spare = eal.load_asset(path)
        if isinstance(spare, unreal.MaterialInstanceConstant) and not spare.get_base_material().get_path_name().startswith("/Game/"):
            mel.set_material_instance_parent(spare, master)
            mel.update_material_instance(spare)
            eal.save_loaded_asset(spare)
            spares += 1
    return spares


def cars():
    folder = os.path.join(SOURCES, "Cars")
    files = {key: os.path.join(folder, f"car_{key}.glb") for key in KEYS}
    only = [k for k in os.environ.get("GLP_CARS", "").split(",") if k]
    files = {key: path for key, path in files.items() if os.path.exists(path) and (not only or key in only)}
    if not files:
        log("cars: none made again yet")
        return
    master, live = cabin_master(), live_master()
    copies = {}
    for key, path in files.items():
        tag = "GLP.Car" + (str(KEYS.index(key)) if KEYS.index(key) else "")
        old = next((a for a in ue.actor_sub.get_all_level_actors() if a is not None and a.actor_has_tag(tag)), None)
        mark = f"GLP.Stamp={stale.stamp(path)}"
        if old is not None and old.actor_has_tag(mark):
            continue
        if old is None:
            log(f"cars: {tag} ({key}) is not in the level")
            continue
        label, place = old.get_actor_label(), old.get_actor_transform()
        package = room(key)
        car = bring(package, path)
        car.set_actor_label(label)
        car.set_actor_transform(place, False, True)
        home, scene.GAME = scene.GAME, f"{ue.GAME}/{package}"
        try:
            scene.dress_car(car, level_materials())
        finally:
            scene.GAME = home
        looks = surfaces(package, path, master)
        parts = dressed = 0
        for component in scene.mesh_components(car):
            if component.get_owner().get_actor_label().startswith("Mdl_Cabin_"):
                parts += 1
                close_stand_in(component.get_editor_property("static_mesh"))
            for slot in range(component.get_num_materials()):
                worn = component.get_material(slot)
                name = worn.get_name().removeprefix("MI_") if worn else ""
                if name in looks:
                    component.set_material(slot, looks[name])
                    dressed += 1
        scene.rig_car(car, tag)
        dials = gauges(key, package, car, path, live)
        car.set_editor_property("tags", list(car.get_editor_property("tags")) + [unreal.Name("GLP.Remade"), unreal.Name(mark)])
        hidden = KEYS.index(key) > 0
        for actor in [car] + list(scene.descendants(car)):
            actor.set_actor_hidden_in_game(hidden)
        scene.destroy_with_children(old)
        record = stale.load()
        record[f"Cars/{key}"] = {"source": path, "stamp": stale.stamp(path), "recipe": "car"}
        stale.save(record)
        ready(car, copies)
        settle_spares(package, master)
        log(f"cars: {key} as {label} ({tag}), {parts} cabin part(s), {dressed} surface(s) of {len(looks)}, dials: {', '.join(dials) or 'none'}")
