"""Helpers of the world's scripts inside the Unreal editor (Python commandlet): importing glTF packages and textures, materials around one HLSL file, instances.

Everything they make lives under /Game/World/<Package>, which build.cmd keeps between builds: an import is skipped while its source file is unchanged
(a mesh file's size and time stand in stale.py's record, a texture's in its asset's metadata tag GlpSource).
"""
import array
import json
import math
import os
import sys
import time

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
UNREAL = os.path.dirname(os.path.dirname(HERE))
SOURCES = os.path.join(UNREAL, "Import", "World")
sys.path.insert(0, os.path.dirname(HERE))
import build_scene as scene
import stale
from stale import stamp

GAME = "/Game/World"
eal, mel = scene.eal, scene.mel
actor_sub = scene.actor_sub
tools = scene.asset_tools
log = scene.log
SAMPLER = unreal.MaterialSamplerType
KIND = {  # compression, sRGB, sampler type
    "colour": (unreal.TextureCompressionSettings.TC_BC7, True, SAMPLER.SAMPLERTYPE_COLOR),
    "opaque": (unreal.TextureCompressionSettings.TC_DEFAULT, True, SAMPLER.SAMPLERTYPE_COLOR),
    "linear": (unreal.TextureCompressionSettings.TC_BC7, False, SAMPLER.SAMPLERTYPE_LINEAR_COLOR),
    "mask": (unreal.TextureCompressionSettings.TC_MASKS, False, SAMPLER.SAMPLERTYPE_MASKS),
    "normal": (unreal.TextureCompressionSettings.TC_NORMALMAP, False, SAMPLER.SAMPLERTYPE_NORMAL),
}


def fresh(asset_path, source, extra=""):
    """The asset if it was made from this very source, else None (the caller imports over it)."""
    if not eal.does_asset_exist(asset_path):
        return None
    asset = eal.load_asset(asset_path)
    if asset is not None and eal.get_metadata_tag(asset, "GlpSource") == stamp(source) + extra:
        return asset
    return None


def mark(asset, source, extra=""):
    eal.set_metadata_tag(asset, "GlpSource", stamp(source) + extra)
    eal.save_loaded_asset(asset, False)


def texture(package, name, path, kind, address=None, flip_green=False, group=None, limit=None, mips=True, stay=False):
    """One texture file as /Game/World/<package>/Textures/<name>.

    limit: the longest side it has in the game (0: as the file). Unless told otherwise what shapes and roughens a surface stops at 2048, a quarter of the room of 4096 on disk and on the
    card; from the road a wall shows no difference. The colours stay whole. stay: always whole in the card's memory, for what is under the wheels in every picture (streamed in,
    the road was a blur for the first moments).
    """
    if limit is None:
        limit = 2048 if kind in ("normal", "mask") else 0
    folder = f"{GAME}/{package}/Textures"
    extra = f"-{kind}-{int(flip_green)}-{limit}-{int(mips)}" + ("-stay" if stay else "")
    made = fresh(f"{folder}/{name}", path, extra)
    if made is not None:
        return made
    task = unreal.AssetImportTask()
    task.filename = path
    task.destination_path = folder
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    tools.import_asset_tasks([task])
    made = eal.load_asset(f"{folder}/{name}")
    if made is None:
        raise RuntimeError(f"texture {path} was not imported")
    compression, srgb, _ = KIND[kind]
    made.set_editor_property("compression_settings", compression)
    made.set_editor_property("srgb", srgb)
    if flip_green:
        made.set_editor_property("flip_green_channel", True)
    if limit:
        made.set_editor_property("max_texture_size", limit)
    if address:
        made.set_editor_property("address_x", address)
        made.set_editor_property("address_y", address)
    if group:
        made.set_editor_property("lod_group", group)
    if not mips:
        made.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    if stay:
        made.set_editor_property("never_stream", True)
    mark(made, path, extra)
    return made


def texture_array(package, name, textures, kind, limit=0):
    """The textures (same size and format) as one array. The engine makes an array without mip levels and at its sources' full size, whatever the textures say: the far road then
    shimmers, is slow to read, and a shader that asks for a blurred level gets the sharp one. So both are set here. The arrays are the road and the ground, under the wheels in every
    picture: they stay whole in the card's memory."""
    folder = f"{GAME}/{package}/Textures"
    path = f"{folder}/{name}"
    key = "|".join([f"mips-stay2-{limit}"] + [str(eal.get_metadata_tag(t, "GlpSource")) for t in textures])
    if eal.does_asset_exist(path):
        made = eal.load_asset(path)
        if eal.get_metadata_tag(made, "GlpSource") == key:
            return made
        # Filled again rather than deleted: an asset cannot be made at the path of one deleted in the same session.
    else:
        made = tools.create_asset(name, folder, unreal.Texture2DArray, unreal.Texture2DArrayFactory())
    compression, srgb, _ = KIND[kind]
    # The same textures with new pictures in them are no change to the engine, which then keeps the old slices (0.91.0 shipped the road and the ground's maps of 0.90 so): it is told anyway.
    made.set_editor_property("source_textures", textures, unreal.PropertyAccessChangeNotifyMode.ALWAYS)
    made.set_editor_property("compression_settings", compression)
    made.set_editor_property("srgb", srgb)
    made.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP)
    made.set_editor_property("max_texture_size", limit)
    made.set_editor_property("never_stream", True)
    for axis in ("address_x", "address_y"):
        try:
            made.set_editor_property(axis, unreal.TextureAddress.TA_WRAP)
        except Exception as error:
            log(f"{name} {axis}: {error}")
    eal.set_metadata_tag(made, "GlpSource", key)
    eal.save_loaded_asset(made, False)
    return made


def new_material(package, name, **props):
    """An empty material: an existing one is emptied and used again (deleting an asset searches everything that may refer to it, half a minute a time)."""
    folder = f"{GAME}/{package}/Materials"
    path = f"{folder}/{name}"
    if eal.does_asset_exist(path):
        material = eal.load_asset(path)
        # One call leaves some of the nodes behind (a water material kept its output node and then had two of them).
        for _ in range(12):
            mel.delete_all_material_expressions(material)
            if mel.get_num_material_expressions(material) == 0:
                break
        else:
            raise RuntimeError(f"the material {path} could not be emptied")
    else:
        material = tools.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    if material is None:
        raise RuntimeError(f"could not create the material {path}")
    for key, value in props.items():
        material.set_editor_property(key, value)
    return material


def shader(name):
    return open(os.path.join(HERE, "shaders", name), encoding="utf-8").read()


OUTPUT = {1: unreal.CustomMaterialOutputType.CMOT_FLOAT1, 2: unreal.CustomMaterialOutputType.CMOT_FLOAT2, 3: unreal.CustomMaterialOutputType.CMOT_FLOAT3, 4: unreal.CustomMaterialOutputType.CMOT_FLOAT4}


def custom(material, code, inputs, outputs, x=-400, y=0, size=3, description="GrudgeLap"):
    """A Custom HLSL node. inputs: name -> expression or (expression, output pin); outputs: further outputs, name -> components."""
    extra = []
    for name, components in outputs.items():
        output = unreal.CustomOutput()
        output.set_editor_property("output_name", name)
        output.set_editor_property("output_type", OUTPUT[components])
        extra.append(output)
    made = scene.node(material, unreal.MaterialExpressionCustom, x, y, code=code, output_type=OUTPUT[size], description=description)
    entries = []
    for name in inputs:
        entry = unreal.CustomInput()
        entry.set_editor_property("input_name", name)
        entries.append(entry)
    made.set_editor_property("inputs", entries)
    made.set_editor_property("additional_outputs", extra)
    for name, source in inputs.items():
        source, pin = source if isinstance(source, tuple) else (source, "")
        if not mel.connect_material_expressions(source, pin, made, name):
            raise RuntimeError(f"input {name} of a shader node was not connected")
    return made


def texture_object(material, asset, kind, x, y):
    return scene.node(material, unreal.MaterialExpressionTextureObject, x, y, texture=asset, sampler_type=KIND[kind][2])


def scalar(material, name, default, x, y, group="Look"):
    return scene.node(material, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=default, group=group)


def vector(material, name, default, x, y, group="Look"):
    return scene.node(material, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=unreal.LinearColor(*default), group=group)


def weather(material, name, x, y):
    collection = eal.load_asset("/Game/GrudgeLap/Materials/MPC_Weather")
    return scene.node(material, unreal.MaterialExpressionCollectionParameter, x, y, collection=collection, parameter_name=name)


def players_car(material, name, x, y):
    """Where the player's car stands, for the plants it drives over (MPC_Car: plant_wind.hlsl says what the four hold; AGlpGame::LayPlants writes them every frame)."""
    folder = f"{GAME}/Cover/Materials"
    collection = eal.load_asset(f"{folder}/MPC_Car") if eal.does_asset_exist(f"{folder}/MPC_Car") else None
    if collection is None:
        collection = unreal.AssetToolsHelpers.get_asset_tools().create_asset("MPC_Car", folder, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
        vectors = []
        for key, value in (("CarAt", (0.0, 0.0, 0.0, 220.0)), ("CarAhead", (0.0, -1.0, 0.0, 95.0)), ("CarUp", (0.0, 0.0, 1.0, 13.0)), ("CarWake", (0.0, 0.0, 0.0, 0.0))):
            vectors.append(unreal.CollectionVectorParameter())
            vectors[-1].set_editor_property("parameter_name", key)
            vectors[-1].set_editor_property("default_value", unreal.LinearColor(*value))
        collection.set_editor_property("vector_parameters", vectors)
        eal.save_loaded_asset(collection)
    return scene.node(material, unreal.MaterialExpressionCollectionParameter, x, y, collection=collection, parameter_name=name)


PROPERTY = {"base": unreal.MaterialProperty.MP_BASE_COLOR, "normal": unreal.MaterialProperty.MP_NORMAL, "roughness": unreal.MaterialProperty.MP_ROUGHNESS, "occlusion": unreal.MaterialProperty.MP_AMBIENT_OCCLUSION,
            "specular": unreal.MaterialProperty.MP_SPECULAR, "metallic": unreal.MaterialProperty.MP_METALLIC, "subsurface": unreal.MaterialProperty.MP_SUBSURFACE_COLOR, "offset": unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET,
            "emissive": unreal.MaterialProperty.MP_EMISSIVE_COLOR, "mask": unreal.MaterialProperty.MP_OPACITY_MASK, "opacity": unreal.MaterialProperty.MP_OPACITY}
PIN = {"base": "BaseColor", "normal": "Normal", "roughness": "Roughness", "occlusion": "AmbientOcclusion", "specular": "Specular", "metallic": "Metallic", "subsurface": "SubsurfaceColor", "offset": "WorldPositionOffset",
       "emissive": "EmissiveColor", "mask": "OpacityMask", "opacity": "Opacity", "displacement": "Displacement"}


def finish(material, usages=("nanite", "instances"), **outputs):
    """Connects the outputs (name -> expression, (expression, pin) or a number), sets the usages, compiles, saves."""
    # The editor's Python does not know the material's input for displacement by name: a material that has one hands everything over through one node, whose pins have names.
    whole = scene.node(material, unreal.MaterialExpressionMakeMaterialAttributes, 200, 0) if "displacement" in outputs else None
    if whole:
        material.set_editor_property("use_material_attributes", True)
    for name, source in outputs.items():
        if isinstance(source, (int, float)):
            source = scene.node(material, unreal.MaterialExpressionConstant, -100, 900, r=float(source))
        source, pin = source if isinstance(source, tuple) else (source, "")
        if not (mel.connect_material_expressions(source, pin, whole, PIN[name]) if whole else mel.connect_material_property(source, pin, PROPERTY[name])):
            raise RuntimeError(f"{material.get_name()}: {name} was not connected")
    if whole and not mel.connect_material_property(whole, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES):
        raise RuntimeError(f"{material.get_name()}: its attributes were not connected")
    if "nanite" in usages:
        mel.set_material_usage(material, unreal.MaterialUsage.MATUSAGE_NANITE)
    if "instances" in usages:
        mel.set_material_usage(material, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    mel.recompile_material(material)
    eal.save_loaded_asset(material, False)
    return material


def instance(package, name, parent, scalars=None, vectors=None, textures=None):
    folder = f"{GAME}/{package}/Materials"
    if eal.does_asset_exist(f"{folder}/{name}"):
        made = eal.load_asset(f"{folder}/{name}")
        mel.clear_all_material_instance_parameters(made)
    else:
        made = tools.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(made, parent)
    for key, value in (scalars or {}).items():
        mel.set_material_instance_scalar_parameter_value(made, key, value)
    for key, value in (vectors or {}).items():
        mel.set_material_instance_vector_parameter_value(made, key, unreal.LinearColor(*value))
    for key, value in (textures or {}).items():
        mel.set_material_instance_texture_parameter_value(made, key, value)
    mel.update_material_instance(made)
    eal.save_loaded_asset(made, False)
    return made


def glb_names(path):
    """The mesh names of a .glb and the scene's nodes: [(node name, mesh name, translation)]."""
    import struct
    with open(path, "rb") as f:
        f.seek(12)
        length, _ = struct.unpack("<II", f.read(8))
        doc = json.loads(f.read(length))
    return [n for n in doc.get("nodes", []) if "mesh" in n], doc


# Millimetres: what is finer is left out of a package's meshes (Nanite's trim), which otherwise go to the players down to the last bolt's edge. It works in halvings of
# the triangle count: the large barn has three million and keeps half of them at 0.5 mm. From the road and its shoulders nobody comes nearer to these things than some
# metres, where a pixel covers more; the far land begins three kilometres out, where it covers two metres. What the camera does come close to (the cars, the road, its stones, the grass) is kept whole, and so are the trees: of
# needles and leaves the trim finds next to nothing to leave out. GLP_NO_TRIM=1 leaves the trim out, for work on single steps: a mesh whose trim changes is built again.
TRIM = {} if os.environ.get("GLP_NO_TRIM") else {"Buildings": 1.5, "Rural": 3.0, "Steel": 1.0, "Range": 500.0}
# The bits a component of a normal is kept in, where the engine's own 8 are too few: they step by 0.45 degrees, and the wet road mirrored the steps along its length
# as a ladder of bright and dark bars.
NORMALS = {"Road": 14}


def nanite_settings(mesh, nanite, preserve, fallback, lerp_uvs, trim=0.0, normals=0, save=True):
    """A mesh's settings, with which its build starts; saving waits for that build. For many meshes: all their settings first (save=False), then save them (nanite_all)."""
    # A copy: the property itself is a reference into the mesh, and a mesh given back its own settings is not built again (until something loads it anew).
    settings = mesh.get_editor_property("nanite_settings").copy()
    settings.enabled = nanite
    settings.lerp_u_vs = lerp_uvs
    if normals:
        settings.normal_precision = normals
    # The engine takes the error in hundredths of the root of a quarter of the box's surface (FBounds3::GetSurfaceArea), or of twice the mesh's own where that is
    # less: then less is left out.
    box = mesh.get_bounding_box()
    size = box.max - box.min
    settings.trim_relative_error = 100.0 * trim * 0.1 / max((0.5 * (size.x * size.y + size.x * size.z + size.y * size.z)) ** 0.5, 1.0)
    settings.shape_preservation = {None: unreal.NaniteShapePreservation.NONE, "voxels": unreal.NaniteShapePreservation.VOXELIZE, "area": unreal.NaniteShapePreservation.PRESERVE_AREA}[preserve]
    if fallback is not None:
        settings.generate_fallback = unreal.NaniteGenerateFallback.ENABLED
        settings.fallback_target = unreal.NaniteFallbackTarget.PERCENT_TRIANGLES
        settings.fallback_percent_triangles = fallback
    mesh.modify()
    mesh.set_editor_property("nanite_settings", settings)
    if save:
        eal.save_loaded_asset(mesh, False)


def nanite_all(meshes, *settings):
    """The same settings for many meshes, whose builds run side by side: a third of the time of one after the other (0.98: the range's 238 tiles took over half an hour)."""
    for mesh in meshes:
        nanite_settings(mesh, *settings, save=False)
    for mesh in meshes:
        eal.save_loaded_asset(mesh, False)


def meshes(package, path, nanite=True, preserve=None, fallback=None, lerp_uvs=True, distance_field=0.0, trim=None):
    """Imports a .glb's meshes to /Game/World/<package>/Meshes/<file>, each about its own node's origin, without its materials; returns {name: mesh}.

    preserve: "voxels" (foliage kept as voxels afar), "area" or None. fallback: the share of the triangles kept for ray tracing (None: the engine's choice).
    distance_field: the resolution of the mesh's distance field, which only cards without ray tracing read (0: none; it took ten seconds a ground tile).
    trim: how far, in millimetres, Nanite may leave the file's surface, where the package's own (TRIM) is too coarse for a mesh.
    """
    stem = os.path.splitext(os.path.basename(path))[0]
    folder = f"{package}/Meshes/{stem}"
    dest = f"{GAME}/{folder}"
    trim = (TRIM.get(package, 0.0) if trim is None or not TRIM else trim) if nanite else 0.0
    normals = NORMALS.get(package, 0) if nanite else 0
    recipe = f"{int(nanite)}-{preserve}-{fallback}-{int(lerp_uvs)}" + (f"-{trim}" if trim else "") + (f"-n{normals}" if normals else "")
    record = stale.load()
    entry = record.get(folder)
    t0 = time.time()

    def imported():
        found = [eal.load_asset(p) for p in eal.list_assets(dest, recursive=True)] if eal.does_directory_exist(dest) else []
        return [m for m in found if isinstance(m, unreal.StaticMesh)]

    if entry is not None:
        if entry["stamp"] != stamp(path):
            log(f"{path} has changed since its import; world/stale.py clears it before the next run")
        found = imported()
        if entry["recipe"] != recipe:
            nanite_all(found, nanite, preserve, fallback, lerp_uvs, trim, normals)
            entry["recipe"] = recipe
            stale.save(record)
            log(f"{folder}: {len(found)} mesh(es) rebuilt in {time.time() - t0:.0f} s")
        return {m.get_name(): m for m in found}

    pipeline_path = f"{GAME}/Pipelines/WorldMeshes{'' if distance_field else 'NoField'}"
    if not eal.does_asset_exist(pipeline_path):
        eal.duplicate_asset("/Interchange/Pipelines/DefaultGLTFAssetsPipeline", pipeline_path)
    pipeline = eal.load_asset(pipeline_path)
    group = pipeline.get_editor_property("mesh_pipeline")
    for key, value in {"combine_static_meshes_behavior": unreal.InterchangeCombineStaticMeshesBehavior.DO_NOT_COMBINE, "build_nanite": False, "collision": False,
                       "distance_field_resolution_scale": distance_field}.items():
        group.set_editor_property(key, value)
    pipeline.get_editor_property("common_meshes_properties").set_editor_property("bake_meshes", False)
    pipeline.get_editor_property("material_pipeline").set_editor_property("import_materials", False)
    try:
        pipeline.get_editor_property("material_pipeline").get_editor_property("texture_pipeline").set_editor_property("import_textures", False)
    except Exception as error:
        log(f"texture import switch: {error}")
    eal.save_loaded_asset(pipeline)
    task = unreal.AssetImportTask()
    task.filename = path
    task.destination_path = dest
    task.automated = True
    task.replace_existing = True
    task.save = False
    options = unreal.InterchangePipelineStackOverride()
    options.set_editor_property("override_pipelines", [unreal.SoftObjectPath(pipeline.get_path_name())])
    task.options = options
    tools.import_asset_tasks([task])
    found = imported()
    if not found:
        raise RuntimeError(f"no mesh came out of {path}")
    t1 = time.time()
    nanite_all(found, nanite, preserve, fallback, lerp_uvs, trim, normals)
    record = stale.load()
    record[folder] = {"source": path, "stamp": stamp(path), "recipe": recipe}
    stale.save(record)
    log(f"{folder}: {len(found)} mesh(es), import {t1 - t0:.0f} s, build {time.time() - t1:.0f} s")
    return {m.get_name(): m for m in found}


def slots(mesh):
    """The names of a mesh's material slots."""
    return [str(m.material_slot_name) for m in mesh.get_editor_property("static_materials")]


def dress_component(component, table=None, default=None):
    """Gives a component its materials by its mesh's slot names (table: slot name -> material). On the component, not on the mesh asset: a material set on
    a mesh rebuilds it."""
    mesh = component.get_editor_property("static_mesh")
    for i, name in enumerate(slots(mesh)):
        material = (table or {}).get(name, default)
        if material is None:
            log(f"{mesh.get_name()}: no material for the slot {name}")
        else:
            component.set_material(i, material)


def spawn(label, mesh, location=(0.0, 0.0, 0.0), yaw=0.0, folder="World", materials=None, default=None, tag=None):
    """One static actor; the location in Unreal's centimetres."""
    actor = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*location), unreal.Rotator(0.0, 0.0, yaw))
    actor.set_actor_label(label)
    actor.set_folder_path(folder)
    component = actor.static_mesh_component
    component.set_static_mesh(mesh)
    component.set_mobility(unreal.ComponentMobility.STATIC)
    component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    if materials or default:
        dress_component(component, materials, default)
    if tag:
        actor.set_editor_property("tags", [tag])
    return actor


def floats(path, columns):
    """A .f32 table as a list of rows."""
    values = array.array("f")
    with open(path, "rb") as f:
        values.frombytes(f.read())
    return [values[i:i + columns] for i in range(0, len(values), columns)]


def remove(prefixes):
    """Deletes the level's actors whose label starts with one of the prefixes; returns how many."""
    count = 0
    for actor in actor_sub.get_all_level_actors():
        if actor is None:           # went with its parent a moment ago
            continue
        label = actor.get_actor_label()
        if any(label == p or (p.endswith("*") and label.startswith(p[:-1])) for p in prefixes):
            scene.destroy_with_children(actor)
            count += 1
    return count


def quaternion(yaw, nx, nz):
    """A turn about the vertical, then the tilt that lays the plant's up onto the ground's normal (nx east, nz south; up in between)."""
    half = math.radians(yaw) / 2.0
    s, c = math.sin(half), math.cos(half)
    # The tilt from (0, 0, 1) to the normal n: axis (-ny, nx, 0), in Unreal's axes x east, y south.
    ny = nz
    up = 1.0 / math.sqrt(1.0 + nx * nx + ny * ny)
    x, y, w = -ny * up, nx * up, 1.0 + up
    length = math.sqrt(x * x + y * y + w * w)
    x, y, w = x / length, y / length, w / length
    # tilt * yaw
    return unreal.Quat(x * c + y * s, y * c - x * s, w * s, w * c)


def transforms(rows, tilt=1.0, scale=1.0, sink=0.0, wide=False, broad=0.0):
    """Scatter rows (x east, height, z south, yaw, scale, normal x, normal z, tint, variant), metres, as Unreal transforms. wide: the scale is the height
    alone and a patch keeps its width, so that low grass closes up as high grass does. broad: how much wider than high a tree may be, by a number drawn from its turn."""
    made = []
    for x, h, z, yaw, size, nx, nz, _, _ in rows:
        t = unreal.Transform()
        t.translation = unreal.Vector(x * 100.0, z * 100.0, (h - sink) * 100.0)
        t.rotation = quaternion(yaw, nx * tilt, nz * tilt)
        size *= scale
        across = max(size, 0.96) if wide else size * (1.0 - 0.125 * broad + broad * ((yaw * 7.3) % 1.0))
        t.scale3d = unreal.Vector(across, across, size)
        made.append(t)
    return made


def instances(label, mesh, placed, materials=None, default=None, cull=0.0, shadows=True, ray_traced=False, wind=0.0, folder="World/Plants", hierarchical=True, begin=0.0, tag=None):
    """One actor with every instance of a mesh. begin, cull: metres from the eye nearer than which and beyond which none is drawn (0: always drawn). wind: metres from the eye up to which
    the material's sway is worked out (0: the plants stand still). Plants stay out of the ray-tracing scene unless asked for. tag: what the game finds the actor by."""
    actor = actor_sub.spawn_actor_from_class(unreal.Actor, unreal.Vector(0, 0, 0))
    actor.set_actor_label(label)
    actor.set_folder_path(folder)
    if tag:
        actor.set_editor_property("tags", [unreal.Name(tag)])
    handles = scene.subobjects.k2_gather_subobject_data_for_instance(actor)
    kind = unreal.HierarchicalInstancedStaticMeshComponent if hierarchical else unreal.InstancedStaticMeshComponent
    handle, reason = scene.subobjects.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=handles[0], new_class=kind))
    component = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle))
    if component is None:
        raise RuntimeError(f"could not add an instanced mesh component: {reason}")
    component.set_static_mesh(mesh)
    component.set_mobility(unreal.ComponentMobility.STATIC)
    component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    component.set_editor_property("cast_shadow", shadows)
    component.set_editor_property("visible_in_ray_tracing", ray_traced)
    component.set_editor_property("affect_distance_field_lighting", False)
    if wind:
        component.set_editor_property("evaluate_world_position_offset", True)
        component.set_editor_property("world_position_offset_disable_distance", int(wind * 100.0))
        # The shadows hold still: a swaying shadow would draw its pages anew every frame.
        component.set_editor_property("shadow_cache_invalidation_behavior", unreal.ShadowCacheInvalidationBehavior.RIGID)
    else:
        component.set_editor_property("evaluate_world_position_offset", False)
    dress_component(component, materials, default)
    component.add_instances(placed, False, True)
    if begin and not cull:
        cull = 20000.0   # the engine reads the nearest distance only together with a farthest one
    if cull:
        component.set_cull_distances(int(cull * 85.0), int(cull * 100.0))
    if begin:
        component.set_editor_property("instance_min_draw_distance", int(begin * 100.0))
    return component
