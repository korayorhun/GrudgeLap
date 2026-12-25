"""Blender's pictures of the far land, from the meshes and textures as they are handed over, under the look-development scene's sun and sky (tools/lookdev.py).

Usage: blender --background --factory-startup --python range_blender.py -- <out folder> <cameras.json> [--res 1920x1080] [--samples 64]

cameras.json: {name: [[eye x, y, z], [look x, y, z], vertical field of view]}, the game's metres (y up, z south). Writes per camera <name>_light.npy (linear, the land
alone, premultiplied) with alpha as the fourth channel and <name>_position.npy (metres, the game's axes); range_proof.py puts the air and the sky before them.
"""
import json
import math
import os
import struct
import sys

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
out, cameras = args[0], json.load(open(args[1]))
opt = {args[i]: args[i + 1] for i in range(2, len(args) - 1, 2)}
W, H = (int(v) for v in opt.get("--res", "1920x1080").split("x"))
WORLD = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Import", "World"))
os.makedirs(out, exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
scene = bpy.context.scene
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = int(opt.get("--samples", 64))
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = False                      # it would smooth away the very detail that is to be judged
scene.cycles.max_bounces = 3
scene.cycles.sample_clamp_indirect = 4.0
scene.render.film_transparent = True
scene.render.resolution_x, scene.render.resolution_y = W, H
sun = Vector((-0.431, 0.591, 0.682)).normalized()
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
nt = world.node_tree
sky = nt.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_disc = False
sky.sun_elevation, sky.sun_rotation = math.asin(sun.z), math.atan2(sun.x, sun.y)
sky.altitude, sky.dust_density = 2000, 0.6
nt.links.new(sky.outputs[0], nt.nodes["Background"].inputs[0])
nt.nodes["Background"].inputs[1].default_value = 0.11
light = bpy.data.lights.new("Sun", "SUN")
light.energy, light.angle, light.color = 3.6, math.radians(0.53), (1.0, 0.956, 0.89)
lamp = bpy.data.objects.new("Sun", light)
lamp.rotation_euler = (-sun).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(lamp)


def material(name, texture, rect):
    """Base colour by place (the same planar map as the mesh's UVs), roughness from it: snow is bright, everything else rough."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.25
    uv = t.nodes.new("ShaderNodeUVMap")
    flip = t.nodes.new("ShaderNodeMapping")
    flip.inputs["Scale"].default_value = (1, -1, 1)
    flip.inputs["Location"].default_value = (0, 1, 0)
    image = t.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(texture)
    image.image.alpha_mode = "CHANNEL_PACKED"           # the ground's picture keeps something else in its alpha
    image.interpolation = "Linear"
    image.extension = "EXTEND"
    t.links.new(uv.outputs[0], flip.inputs[0])
    t.links.new(flip.outputs[0], image.inputs[0])
    t.links.new(image.outputs[0], b.inputs["Base Color"])
    level = t.nodes.new("ShaderNodeMapRange")
    level.inputs["From Min"].default_value, level.inputs["From Max"].default_value = 0.34, 0.52
    level.inputs["To Min"].default_value, level.inputs["To Max"].default_value = 0.95, 0.55
    bright = t.nodes.new("ShaderNodeRGBToBW")
    t.links.new(image.outputs[0], bright.inputs[0])
    t.links.new(bright.outputs[0], level.inputs["Value"])
    t.links.new(level.outputs[0], b.inputs["Roughness"])
    return m


COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
KIND = {5126: np.float32, 5125: np.uint32, 5121: np.uint8}


def load(path, centres, materials, uv_of=None):
    """The file's meshes straight from its bytes: Blender's own importer needs minutes for ten million triangles."""
    raw = np.memmap(path, np.uint8, "r")
    size = struct.unpack_from("<I", raw[12:16].tobytes())[0]
    doc = json.loads(raw[20:20 + size].tobytes())
    start = 20 + size + 8

    def get(k):
        a = doc["accessors"][k]
        v = doc["bufferViews"][a["bufferView"]]
        return raw[start + v["byteOffset"]:start + v["byteOffset"] + v["byteLength"]].view(KIND[a["componentType"]]).reshape(-1, COUNT[a["type"]])

    total = 0
    for mesh in doc["meshes"]:
        p = mesh["primitives"][0]
        position, index = get(p["attributes"]["POSITION"]), get(p["indices"]).reshape(-1)
        me = bpy.data.meshes.new(mesh["name"])
        me.vertices.add(len(position))
        me.vertices.foreach_set("co", np.stack([position[:, 0], -position[:, 2], position[:, 1]], 1).reshape(-1))
        n = len(index) // 3
        me.loops.add(len(index))
        me.loops.foreach_set("vertex_index", index.astype(np.int32))
        me.polygons.add(n)
        me.polygons.foreach_set("loop_start", np.arange(0, 3 * n, 3, dtype=np.int32))
        uv = get(p["attributes"]["TEXCOORD_0"]) if uv_of is None else uv_of(position, centres[mesh["name"]])
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[index].astype(np.float32).reshape(-1))
        me.update()
        me.shade_smooth()
        if "NORMAL" in p["attributes"] and uv_of is None:
            # The file's own normals, as the engine will use them, not ones worked out from the faces.
            normal = get(p["attributes"]["NORMAL"])
            normal = np.stack([normal[:, 0], -normal[:, 2], normal[:, 1]], 1).astype(np.float32)
            me.attributes.new("custom_normal", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", normal.reshape(-1))
            if total == 0:
                k = np.arange(0, len(index), max(len(index) // 500, 1))
                got = np.array([me.corner_normals[int(i)].vector[:] for i in k])
                print(f"range: normals as in the file within {np.degrees(np.arccos(np.clip((got * normal[index[k]]).sum(1), -1, 1))).max():.1f} degrees", flush=True)
        me.materials.append(materials[doc["materials"][p["material"]]["name"]])
        o = bpy.data.objects.new(mesh["name"], me)
        x, y, z = centres[mesh["name"]]
        o.location = (x, -z, y)
        scene.collection.objects.link(o)
        total += n
    return total


info = json.load(open(os.path.join(WORLD, "Range", "range.json")))
materials = {k: material(k, os.path.join(WORLD, "Range", v["texture"]), None) for k, v in info["materials"].items()}
centres = {t["name"]: t["centre"] for t in info["tiles"]}
total = sum(load(os.path.join(WORLD, "Range", f), centres, materials) for f in info["files"])
print(f"range: {total} triangles of the far land", flush=True)
# The game's own ground, in the colours it has from afar, for the join.
ground = {t["name"]: t["centre"] for t in json.load(open(os.path.join(WORLD, "Terrain", "ground.json")))["tiles"]}
load(os.path.join(WORLD, "Terrain", "ground.glb"), ground, {"W_Ground": material("Ground", os.path.join(WORLD, "Ground", "plan_outer.png"), None)},
     lambda p, c: np.stack([(p[:, 0] + c[0] + 3072) / 6144, (p[:, 2] + c[2] + 3072) / 6144], 1))

scene.view_layers[0].use_pass_position = True
scene.use_nodes = True
tree = scene.node_tree
tree.nodes.clear()
layers = tree.nodes.new("CompositorNodeRLayers")
files = tree.nodes.new("CompositorNodeOutputFile")
files.format.file_format, files.format.color_mode, files.format.color_depth = "OPEN_EXR", "RGBA", "32"
files.base_path = out
files.file_slots.clear()
for name in ("Image", "Position"):
    files.file_slots.new(name)
    tree.links.new(layers.outputs[name], files.inputs[name])


def pixels(path):
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    a = np.empty(W * H * 4, np.float32)
    image.pixels.foreach_get(a)
    bpy.data.images.remove(image)
    os.remove(path)
    return a.reshape(H, W, 4)[::-1]


for name, (eye, look, fov) in cameras.items():
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit, cd.angle_y, cd.clip_start, cd.clip_end = "VERTICAL", math.radians(fov), 0.5, 200000
    co = bpy.data.objects.new(name, cd)
    e, l = Vector((eye[0], -eye[2], eye[1])), Vector((look[0], -look[2], look[1]))
    co.location = e
    co.rotation_euler = (l - e).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(co)
    scene.camera = co
    for slot, label in zip(files.file_slots, ("light", "position")):
        slot.path = f"{name}_{label}_"
    bpy.ops.render.render()
    frame = f"{scene.frame_current:04d}.exr"
    np.save(os.path.join(out, f"{name}_light.npy"), pixels(os.path.join(out, f"{name}_light_{frame}")))
    p = pixels(os.path.join(out, f"{name}_position_{frame}"))
    np.save(os.path.join(out, f"{name}_position.npy"), np.stack([p[..., 0], p[..., 2], -p[..., 1]], -1))
    print("range: rendered", name, flush=True)
