"""Quick looks at a cabin in Blender (Cycles) in the game's light, the same views as the engine's stills. Through the card's lock: bash C:/temp/log/grudgelap/v90/cabin/seat.sh <key> [views] [options]

blender --background --factory-startup --python cabin_view.py -- seat <key> [a1_seat,a6_dials | all] [--res 1280x720] [--samples 40] [--mode full|clay|ao|uv] [--cam x,y,z,tx,ty,tz,fov] [--ev 0.0] [--join 1]
    joins parts/<key> into the old car (cars_join.py), then draws the views of cabin/views.txt from the seat -> <work>/<key>/look/<view>.png
    --cam: a camera of your own in the car's frame (Blender's axes: where it stands, where it looks, vertical degrees), several with a / between, their names in --name a,b;
    --parts <folder>: the parts of finish(to=<folder>) alone, without the car; --mode clay: one grey, to judge shapes; ao: the baked occlusion alone; uv: a 1 cm chequer on every surface
blender ... -- tiles <out.png>          a swatch of every row of cabin_tiles.py"""
import json
import math
import os
import re
import struct
import subprocess
import shutil
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
IMPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import")
CABIN, WORK = os.path.join(IMPORT, "Cabin"), "C:/temp/log/grudgelap/v90/cabin"
SUN = Vector((-0.431, 0.591, 0.682)).normalized()   # x east, y north; the car stands at the start looking east


def light(sun, ev):
    scene = bpy.context.scene
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    scene.render.engine, scene.cycles.device = "CYCLES", "GPU"
    scene.cycles.use_denoising, scene.cycles.denoiser, scene.cycles.denoising_use_gpu = True, "OPENIMAGEDENOISE", True
    scene.cycles.max_bounces = 8
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure = "Filmic", "Medium High Contrast", ev
    world = bpy.data.worlds.new("W")
    scene.world, world.use_nodes = world, True
    nt = world.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type, sky.sun_disc = "NISHITA", False
    sky.sun_elevation, sky.sun_rotation, sky.altitude, sky.dust_density = math.asin(sun.z), math.atan2(sun.x, sun.y), 2000, 0.6
    nt.links.new(sky.outputs[0], nt.nodes["Background"].inputs[0])
    nt.nodes["Background"].inputs[1].default_value = 0.11
    lamp = bpy.data.objects.get("Sun") or bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    lamp.data.energy, lamp.data.angle, lamp.data.color = 3.6, math.radians(0.53), (1.0, 0.956, 0.89)
    lamp.rotation_euler = (-sun).to_track_quat("-Z", "Y").to_euler()
    if lamp.name not in scene.collection.objects:
        scene.collection.objects.link(lamp)


def turn_sun(sun):
    nt = bpy.context.scene.world.node_tree
    sky = next(n for n in nt.nodes if n.type == "TEX_SKY")
    sky.sun_elevation, sky.sun_rotation = math.asin(sun.z), math.atan2(sun.x, sun.y)
    bpy.data.objects["Sun"].rotation_euler = (-sun).to_track_quat("-Z", "Y").to_euler()


def dress(mat, row, tint, rough, metal, extras, mode="full", layer="Color"):
    """A Blender material that shows a surface as the engine's M_Cabin does."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    new, link = nt.nodes.new, nt.links.new
    out, b = new("ShaderNodeOutputMaterial"), new("ShaderNodeBsdfPrincipled")
    # The engine draws no triangle's back: what is turned the wrong way is a hole here too.
    front, back, side = new("ShaderNodeMixShader"), new("ShaderNodeBsdfTransparent"), new("ShaderNodeNewGeometry")
    link(side.outputs["Backfacing"], front.inputs[0])
    link(b.outputs[0], front.inputs[1])
    link(back.outputs[0], front.inputs[2])
    link(front.outputs[0], out.inputs[0])
    uv, scale = new("ShaderNodeUVMap"), new("ShaderNodeMapping")
    scale.inputs["Scale"].default_value = (1 / (row.get("metres", 1.0) * extras.get("size", 1.0)),) * 2 + (1,)
    link(uv.outputs[0], scale.inputs[0])
    colour = new("ShaderNodeVertexColor")
    colour.layer_name = layer

    def image(key, data):
        if not row.get(key) or mode in ("clay", "ao", "uv"):
            return None
        n = new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(os.path.join(CABIN, row[key]), check_existing=True)
        if data:
            n.image.colorspace_settings.name = "Non-Color"
        link(scale.outputs[0], n.inputs[0])
        return n
    base, orm, bump = image("base", False), image("orm", True), image("normal", True)

    def times(a, c):
        m = new("ShaderNodeMix")
        m.data_type, m.blend_type = "RGBA", "MULTIPLY"
        m.inputs[0].default_value = 1.0
        for socket, v in ((m.inputs[6], a), (m.inputs[7], c)):
            if hasattr(v, "links"):
                link(v, socket)
            else:
                socket.default_value = (*v, 1.0)
        return m.outputs[2]
    if mode == "ao":
        e = new("ShaderNodeEmission")
        link(colour.outputs[1], e.inputs[0])
        link(e.outputs[0], front.inputs[1])
        return
    if mode == "uv":
        c = new("ShaderNodeTexChecker")
        c.inputs["Scale"].default_value = 100.0
        link(uv.outputs[0], c.inputs[0])
        link(c.outputs[0], b.inputs["Base Color"])
        return
    if mode == "clay":
        b.inputs["Base Color"].default_value = (0.4, 0.4, 0.4, 1)
        b.inputs["Roughness"].default_value = 0.6
        return
    c = times(tint, colour.outputs[0])
    link(times(base.outputs[0], c) if base else c, b.inputs["Base Color"])
    if orm:
        parts = new("ShaderNodeSeparateColor")
        link(orm.outputs[0], parts.inputs[0])
        for socket, name, k in ((1, "Roughness", rough), (2, "Metallic", metal)):
            m = new("ShaderNodeMath")
            m.operation, m.use_clamp = "MULTIPLY", True
            m.inputs[1].default_value = k
            link(parts.outputs[socket], m.inputs[0])
            link(m.outputs[0], b.inputs[name])
    else:
        b.inputs["Roughness"].default_value = min(rough, 1.0)
    if bump:
        n = new("ShaderNodeNormalMap")
        n.inputs["Strength"].default_value = extras.get("bump", row.get("bump", 1.0))
        link(bump.outputs[0], n.inputs["Color"])
        link(n.outputs[0], b.inputs["Normal"])
    fuzz = extras.get("fuzz", row.get("fuzz", 0.0))
    b.inputs["Sheen Weight"].default_value = 0.35 * fuzz
    b.inputs["Specular IOR Level"].default_value = 0.5 - 0.3 * fuzz


def glb_json(path):
    with open(path, "rb") as f:
        head = f.read(20)
        return json.loads(f.read(struct.unpack("<I", head[12:16])[0]))


def ground(z):
    for name, w, l, colour, lift in (("Field", 400, 400, (0.09, 0.105, 0.045), 0.0), ("Road", 11, 400, (0.14, 0.137, 0.13), 0.01)):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(-w / 2 + 1.5, -l / 2, z + lift), (w / 2 + 1.5, -l / 2, z + lift), (w / 2 + 1.5, l / 2, z + lift), (-w / 2 + 1.5, l / 2, z + lift)], [], [(0, 1, 2, 3)])
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1)
        m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
        me.materials.append(m)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, me))


def at_mark(scale, value):
    return float(np.interp(value, [s[0] for s in scale], [s[1] for s in scale]))


READINGS = {"speed_kmh": 96, "speed_mph": 60, "rpm": 4.2, "water": 90, "oil_temp": 97, "oil_pressure": 4.6, "boost": 0.4, "volts": 13.9, "fuel": 0.66, "clock_hour": 10.2, "clock_minute": 12}


def seat(key, which, opt):
    mode, alone = opt.get("--mode", "full"), opt.get("--parts")
    if opt.get("--join", "1") != "0" and not alone:
        done = subprocess.run([shutil.which("python") or "python", os.path.join(HERE, "cars_join.py"), key], capture_output=True, text=True)
        print("[view]", (done.stdout + done.stderr).strip())
        if done.returncode:
            sys.exit(1)
    path = os.path.join(alone or os.path.join(IMPORT, "Cars"), f"{key}.glb")
    said = json.load(open(path[:-4] + ".json", encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    bpy.context.view_layer.update()
    doc, table = glb_json(path), json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
    looks = {m["name"]: m for m in doc["materials"] if m.get("name", "").startswith("C_")}
    for m in bpy.data.materials:
        name = m.name.split(".")[0]
        if name in looks and "surface" in looks[name].get("extras", {}):
            g = looks[name]
            p, x = g.get("pbrMetallicRoughness", {}), g["extras"]
            dress(m, table[x["surface"]], p.get("baseColorFactor", [1, 1, 1])[:3], p.get("roughnessFactor", 1.0), p.get("metallicFactor", 0.0), x, mode)
        elif name == "GLP_MirrorGlass":
            m.use_nodes = True
            b = m.node_tree.nodes.get("Principled BSDF")
            b.inputs["Base Color"].default_value, b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = (0.8, 0.8, 0.82, 1), 1.0, 0.01
        elif name.startswith("GLP_Paint"):
            b = m.node_tree.nodes.get("Principled BSDF")
            b.inputs["Coat Weight"].default_value, b.inputs["Roughness"].default_value = 1.0, 0.4
    for o in bpy.data.objects:
        if o.type == "MESH" and o.data.color_attributes and o.data.color_attributes[0].name != "Color":
            o.data.color_attributes[0].name = "Color"
        if o.type == "MESH":
            mats = [s.material.name if s.material else "" for s in o.material_slots]
            if mats and all(n.startswith(("GLP_Glass", "GLP_Lens")) for n in mats):
                o.hide_render = True
        if o.name.startswith("Needle_") and o.name[7:] in said.get("needles", {}):
            o.matrix_basis = o.matrix_basis @ Matrix.Rotation(math.radians(at_mark(said["needles"][o.name[7:]], READINGS.get(o.name[7:], 0))), 4, "Y")
    eye = bpy.data.objects["Eye"].matrix_world.translation.copy() if "Eye" in bpy.data.objects else Vector((-0.38, 0.0, 0.43))
    low = min((o.matrix_world @ Vector(c)).z for o in bpy.data.objects if o.type == "MESH" for c in o.bound_box)
    ground(low)
    light(SUN, float(opt.get("--ev", 0.35)))
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = (int(v) for v in opt.get("--res", "1280x720").split("x"))
    scene.cycles.samples = int(opt.get("--samples", 40)) if mode not in ("ao", "uv") else 8
    if mode in ("ao",):
        scene.view_settings.view_transform = "Raw"
        scene.view_settings.exposure = 0
    out = os.path.join(WORK, key, "look")
    os.makedirs(out, exist_ok=True)
    seat_said = dict(w.split("=") for w in said.get("seat", "").split(";") if "=" in w)
    shots = []
    for line in open(os.path.join(WORK, "views.txt"), encoding="utf-8"):
        w = dict(x.split("=", 1) for x in line.split("#")[0].split() if "=" in x)
        if w.get("view") == "cockpit" and (which == ["all"] or w["name"] in which):
            shots.append(w)
    cd = bpy.data.cameras.new("C")
    cam = bpy.data.objects.new("C", cd)
    scene.collection.objects.link(cam)
    scene.camera, cd.sensor_fit, cd.clip_start = cam, "VERTICAL", 0.02
    turn = lambda t: Vector((SUN.x * -math.sin(math.radians(t)) + SUN.y * -math.cos(math.radians(t)), SUN.x * math.cos(math.radians(t)) + SUN.y * -math.sin(math.radians(t)), SUN.z))
    if "--cam" in opt:
        cams = [[float(x) for x in c.split(",")] for c in opt["--cam"].split("/")]
        names = opt.get("--name", "cam").split(",")
        shots = [{"name": names[i] if i < len(names) else f"{names[0]}{i}", "cam": v, "turn": opt.get("--turn", "0")} for i, v in enumerate(cams)]
    for w in shots:
        turn_sun(turn(float(w.get("turn", 0))))
        if "cam" in w:
            v = w["cam"]
            cam.location, way, fov = v[:3], Vector(v[3:6]) - Vector(v[:3]), v[6]
        else:
            yaw, pitch = (float(x) for x in w.get("look", "0,0").split(","))
            pitch -= math.degrees(math.atan(float(seat_said.get("drop", 1.0)) / 14))
            lean = [float(x) for x in w.get("lean", "0,0,0").split(",")]
            cam.location = eye + Vector((lean[0], -lean[2], lean[1]))
            a, e = math.radians(yaw), math.radians(pitch)
            way, fov = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))), float(w.get("fov", seat_said.get("fov", 50)))
        cam.rotation_euler = way.to_track_quat("-Z", "Y").to_euler()
        cd.angle_y = math.radians(fov)
        scene.render.filepath = os.path.join(out, w["name"] + ("" if mode == "full" else "_" + mode) + ".png")
        bpy.ops.render.render(write_still=True)
        print("[view]", scene.render.filepath)


SWATCHES = {"plastic_fine": 0.045, "plastic_coarse": 0.045, "softskin": 0.05, "vinyl": 0.05, "leather_fine": (0.36, 0.19, 0.09), "leather_wheel": 0.045, "leather_seat": (0.36, 0.19, 0.09), "alcantara": 0.05, "velour": 0.06,
            "cloth_a": (0.30, 0.28, 0.25), "cloth_b": 0.12, "carpet": (0.20, 0.02, 0.02), "lining_cloth": 0.45, "lining_vinyl": 0.40, "rubber": 0.035, "gloss_black": 0.03, "metal_brushed": 0.55, "metal_satin": 0.45,
            "chrome": 0.62, "walnut": 1.0, "carbon": 1.0, "screen": 0.03, "thread": 0.5}


def tiles(out, opt):
    import cabin_lib as c
    bpy.ops.wm.read_factory_settings(use_empty=True)
    table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
    cols, size, gap = 6, 0.115, 0.128
    names = [n for n in SWATCHES if n in table]
    for i, n in enumerate(names):
        x, y = (i % cols) * gap, -(i // cols) * (gap + 0.012)
        o = c.box2(size, size, 0.008)
        f = c.FLAT.lifted(c.pad(o, 0.010, 0.045), c.groove([(-0.05, -0.028), (0.05, -0.028)], 0.0012, 0.0016) if n.startswith(("leather", "vinyl", "alcantara", "softskin")) else c.wave(0.0002, 0.06, i))
        g = c.panel(f, o, (), 0.003, 0.012, 0.004, mat=n)
        if n.startswith(("leather", "alcantara")):
            g = g + c.stitches(f, [(-0.053, -0.0325), (0.053, -0.0325)], detail=2)
        if n == "thread":
            g = c.stitches(f, [(-0.053, 0.0), (0.053, 0.0)], 0.0245, 0.022, 0.004, detail=2, mat="thread", sink=0.4).scale(1) + g.of("softskin")
        g = g + c.text(n, 0.0052, "arialbd", mat="label", align="CENTER").move(0, -size / 2 - 0.0085, 0.0)
        pick, T, N = g.move(x, y, 0).normals()
        P = g.move(x, y, 0).P[pick]
        for k, look in enumerate(g.names):
            t = T[g.M == k]
            if not len(t):
                continue
            used, t = np.unique(t, return_inverse=True)
            ob = c._object(f"{n}_{look}", P[used], t.reshape(-1, 3), N[used])
            uv = ob.data.uv_layers.new(name="UVMap")
            uv.data.foreach_set("uv", (g.UV[pick][used] * (1, -1))[t.ravel()].astype(np.float32).ravel())
            col = ob.data.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
            col.data.foreach_set("color", np.ones(len(used) * 4, np.float32))
            m = bpy.data.materials.new(look)
            row = table.get(look if look != "C_Thread" else "thread", {"metres": 1.0})
            a = np.broadcast_to(np.asarray({"label": 0.75, "C_Thread": 0.55, "softskin": 0.05}.get(look, SWATCHES.get(look, 0.1)), float), (3,)) / row.get("mean", 1.0)
            dress(m, row, a.clip(0, 1).tolist(), 1.0, 1.0 if look.startswith(("metal", "chrome")) else 0.0, {})
            ob.data.materials.append(m)
    me = bpy.data.meshes.new("Table")
    me.from_pydata([(-9, -9, -0.012), (9, -9, -0.012), (9, 9, -0.012), (-9, 9, -0.012)], [], [(0, 1, 2, 3)])
    m = bpy.data.materials.new("Table")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.055, 0.06, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    me.materials.append(m)
    scene = bpy.context.scene
    scene.collection.objects.link(bpy.data.objects.new("Table", me))
    light(Vector((-0.55, 0.45, 0.62)).normalized(), float(opt.get("--ev", 0.2)))
    rows = -(-len(names) // cols)
    middle = Vector(((cols - 1) * gap / 2, -(rows - 1) * (gap + 0.012) / 2 - 0.004, 0))
    cd = bpy.data.cameras.new("C")
    cam = bpy.data.objects.new("C", cd)
    scene.collection.objects.link(cam)
    scene.camera, cd.type, cd.ortho_scale = cam, "ORTHO", cols * gap * 1.01
    way = Vector((0, 0.42, -1)).normalized()
    cam.location, cam.rotation_euler = middle - way * 2, way.to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = (int(v) for v in opt.get("--res", "2100x1420").split("x"))
    scene.cycles.samples = int(opt.get("--samples", 64))
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("[view]", out)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    plain = []
    opt = {}
    i = 0
    while i < len(args):
        if args[i].startswith("--"):
            opt[args[i]] = args[i + 1]
            i += 2
        else:
            plain.append(args[i])
            i += 1
    if plain[0] == "tiles":
        tiles(plain[1], opt)
    else:
        seat(plain[1], (plain[2] if len(plain) > 2 else "a1_seat").split(","), opt)
