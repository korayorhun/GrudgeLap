"""Pictures of the ground cover outside the engine: Cycles under the game's own sun, sky and exposure (those of lookdev.py), with leaves that let light through.
blender --background --factory-startup --python cover_look.py -- <scene.json> <out.png> [--res 1280x720] [--samples 48] [--exr 1]

scene.json (metres, x east, y north, z up):
{ "ground":  {"size": 400, "relief": 0.12, "scan": {"diffuse": "...", "normal": "...", "rough": "...", "tile": [2.5, 2.5], "tint": [1, 1, 1]}},
  "strips":  [{"x0", "x1", "y0", "y1", "z", "scan": {...} | "colour": [r, g, b]}],
  "lattice": [{"glbs": [...], "spacing": 2.0, "jitter": 0.18, "box": [x0, x1, y0, y1], "range": [0, 60], "xy": [0.95, 1.1], "z": [0.85, 1.15], "sink": 0.01, "skip": 0.0, "drift": 12, "seed": 1,
                "road": [8.4, 200], "wobble": 0.6, "ramp": [8.4, 15, 0.5]}],                road: only at these distances from the road's axis; ramp: height 0.5 at 8.4 m, full at 15 m
  "darts":   [{"glbs": [...], "per_m2": 0.4, "box": [...], "scale": [0.8, 1.2], "period": 14, "cut": 0.3, "seed": 2, "band": [5.4, 8, 10, 13]}],     band: density rises and falls again with the distance from the axis
  "hills":   {"far": 3000, "high": 260, "colour": [0.10, 0.13, 0.17]},
  "items":   [{"glb": "...", "at": [[x, y, z, yaw, scale], ...]}],
  "cameras": [{"name", "eye", "look", "fov"}], "sun": [x, y, z], "sky": 0.11, "look": "Medium High Contrast", "flat": 0.18 }
"range" is the distance from the first camera; "flat" replaces everything by a plain Lambert ground of that reflectance (the measure for the mean colours)."""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
layout, out = json.load(open(args[0], encoding="utf-8")), args[1]
opt = {args[i]: args[i + 1] for i in range(2, len(args) - 1, 2)}
W, H = (int(v) for v in opt.get("--res", "1280x720").split("x"))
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
scene.cycles.samples = int(opt.get("--samples", 48))
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.use_denoising = opt.get("--denoise", "1") == "1"
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_use_gpu = True
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 5
scene.cycles.transmission_bounces = 6
scene.render.resolution_x, scene.render.resolution_y = W, H
exr = opt.get("--exr") == "1"
scene.render.image_settings.file_format = "OPEN_EXR" if exr else "PNG"
if exr:
    scene.render.image_settings.color_depth = "32"
scene.view_settings.view_transform = "Filmic"
scene.view_settings.look = layout.get("look", "Medium High Contrast")
scene.view_settings.exposure = float(layout.get("exposure", 0.0))

sun = Vector(layout.get("sun", (-0.431, 0.591, 0.682))).normalized()
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
nt = world.node_tree
sky = nt.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_disc = False
sky.sun_elevation = math.asin(sun.z)
sky.sun_rotation = math.atan2(sun.x, sun.y)
sky.altitude = 2000
sky.dust_density = 0.6
nt.links.new(sky.outputs[0], nt.nodes["Background"].inputs[0])
nt.nodes["Background"].inputs[1].default_value = float(layout.get("sky", 0.11))
light = bpy.data.lights.new("Sun", "SUN")
light.energy, light.angle, light.color = float(layout.get("sun_power", 3.6)), math.radians(0.53), (1.0, 0.956, 0.89)
lamp = bpy.data.objects.new("Sun", light)
lamp.rotation_euler = (-sun).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(lamp)


# ---------------------------------------------------------------------------------------------------------------- the land
RELIEF = float((layout.get("ground") or {}).get("relief", 0.0))


def noise(x, y, period, seed):
    r = np.random.default_rng(seed)
    a, f, p = r.uniform(0, 6.283, 9), r.uniform(0.6, 1.6, 9) * 6.283 / period, r.uniform(0, 6.283, 9)
    return np.sin(np.multiply.outer(x, np.cos(a) * f) + np.multiply.outer(y, np.sin(a) * f) + p).sum(-1) / 2.12


def relief(x, y):
    """The meadow is never a table: slow swells and the odd hollow."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    h = 0.55 * np.sin(x / 17.0 + 0.7) * np.cos(y / 23.0 + 0.3) + 0.35 * np.sin((x + 0.6 * y) / 9.0 + 1.9) + 0.18 * np.sin((x - 1.3 * y) / 4.3)
    road = np.clip((np.abs(x) - 7.0) / 9.0, 0, 1)
    return RELIEF * h * road * road * (3 - 2 * road)


def image(tree, path, data, vector):
    n = tree.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=True)
    if data:
        n.image.colorspace_settings.name = "Non-Color"
    tree.links.new(vector, n.inputs[0])
    return n


def surface(name, spec, turned=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.25
    b.inputs["Roughness"].default_value = 0.95
    if "colour" in spec:
        b.inputs["Base Color"].default_value = (*spec["colour"], 1)
        if spec.get("lambert"):
            b.inputs["Specular IOR Level"].default_value = 0.0
        return m
    s = spec["scan"]
    geo = t.nodes.new("ShaderNodeNewGeometry")
    mp = t.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / s["tile"][0], 1 / s["tile"][1], 1)
    mp.inputs["Rotation"].default_value = (0, 0, turned)
    t.links.new(geo.outputs["Position"], mp.inputs[0])
    colour = image(t, s["diffuse"], False, mp.outputs[0]).outputs[0]
    if s.get("tint"):
        mul = t.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs[0].default_value = 1.0
        t.links.new(colour, mul.inputs[6])
        mul.inputs[7].default_value = (*s["tint"], 1)
        colour = mul.outputs[2]
    t.links.new(colour, b.inputs["Base Color"])
    if s.get("rough"):
        t.links.new(image(t, s["rough"], True, mp.outputs[0]).outputs[0], b.inputs["Roughness"])
    if s.get("normal"):
        n = t.nodes.new("ShaderNodeNormalMap")
        t.links.new(image(t, s["normal"], True, mp.outputs[0]).outputs[0], n.inputs["Color"])
        t.links.new(n.outputs[0], b.inputs["Normal"])
    return m


def sheet(name, x0, x1, y0, y1, z, material, step=None):
    if step:
        gx, gy = np.arange(x0, x1 + step / 2, step), np.arange(y0, y1 + step / 2, step)
        X, Y = np.meshgrid(gx, gy)
        v = np.stack([X, Y, relief(X, Y) + z], -1).reshape(-1, 3)
        a = np.arange(len(gx) - 1)[None] + np.arange(len(gy) - 1)[:, None] * len(gx)
        f = np.stack([a, a + 1, a + 1 + len(gx), a + len(gx)], -1).reshape(-1, 4)
    else:
        v, f = np.array([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]), np.array([(0, 1, 2, 3)])
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], f.tolist())
    me.materials.append(material)
    if step:
        me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)


flat = layout.get("flat")
g = layout.get("ground")
if flat is not None:
    sheet("Flat", -900, 900, -900, 900, 0.0, surface("Flat", {"colour": [flat] * 3, "lambert": True}))
elif g:
    s = g.get("size", 400) / 2
    sheet("Ground", -s, s, -s, s, 0.0, surface("Ground", g), step=1.0 if RELIEF else None)
if flat is None:
    for i, s in enumerate(layout.get("strips", [])):
        sheet(f"Strip{i}", s["x0"], s["x1"], s["y0"], s["y1"], s.get("z", 0.01), surface(f"Strip{i}", s, s.get("turned", 0.0)))

if layout.get("hills") and flat is None:                                                 # a far ridge in the haze, so that the meadow does not end in a ruled line
    h, r = layout["hills"], np.random.default_rng(3)
    a = np.linspace(0, 2 * np.pi, 721)
    for i, (far, share) in enumerate(((1.0, 1.0), (0.62, 0.42), (0.36, 0.13))):
        up = np.zeros_like(a)
        for k in range(2, 60):
            up += np.cos(k * a + r.uniform(0, 6.28)) * r.uniform(0.4, 1.0) / k ** 0.95
        up = h["high"] * share * np.clip(0.55 + 0.42 * up / up.std() / 1.6, 0.05, None)
        up[-1] = up[0]
        d = h["far"] * far
        v = np.concatenate([np.stack([np.cos(a) * d, np.sin(a) * d, np.full_like(a, -20.0)], 1), np.stack([np.cos(a) * d * 1.12, np.sin(a) * d * 1.12, up], 1)])
        n = len(a)
        f = [(j, j + 1, n + j + 1, n + j) for j in range(n - 1)]
        me = bpy.data.meshes.new("Hills")
        me.from_pydata(v.tolist(), [], f)
        m = bpy.data.materials.new("Hills")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        haze = np.array(h["colour"]) * (0.55 + 0.45 * far) + np.array([0.05, 0.05, 0.015]) * (1 - far)
        b.inputs["Base Color"].default_value = (0, 0, 0, 1)
        b.inputs["Specular IOR Level"].default_value = 0.0
        b.inputs["Emission Color"].default_value = (*haze, 1)
        b.inputs["Emission Strength"].default_value = 1.0
        me.materials.append(m)
        scene.collection.objects.link(bpy.data.objects.new("Hills", me))


# ---------------------------------------------------------------------------------------------------------------- the plants
def leaf_material(m):
    """The palette by the second UV set; what a leaf lets through is its own colour, purified by the way through it: T = c (c / max c)^0.6, times the thinness in COLOR_0.B."""
    t = m.node_tree
    old = next(n for n in t.nodes if n.type == "TEX_IMAGE")
    palette = old.image
    for n in list(t.nodes):
        t.nodes.remove(n)
    key = "Through " + palette.name
    if key not in bpy.data.images:
        wide, high = palette.size
        px = np.array(palette.pixels[:]).reshape(high, wide, 4)
        lin = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)[..., :3]
        through = lin * (lin / np.maximum(lin.max(-1, keepdims=True), 1e-5)) ** 0.6
        new = bpy.data.images.new(key, wide, high, float_buffer=True, is_data=True)
        px[..., :3] = through
        px[..., 3] = 1
        new.pixels = px.ravel().tolist()
        new.pack()
    uv = t.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap.001"
    a, b = t.nodes.new("ShaderNodeTexImage"), t.nodes.new("ShaderNodeTexImage")
    a.image, b.image = palette, bpy.data.images[key]
    # each instance moves along its rows as a whole: a greener or a yellower patch, from the scatter's tint (kept in the object's colour)
    whole = t.nodes.new("ShaderNodeObjectInfo")
    shift = t.nodes.new("ShaderNodeVectorMath")
    shift.operation = "ADD"
    t.links.new(uv.outputs[0], shift.inputs[0])
    t.links.new(whole.outputs["Color"], shift.inputs[1])
    for n in (a, b):
        n.extension = "EXTEND"
        t.links.new(shift.outputs[0], n.inputs[0])
    data = t.nodes.new("ShaderNodeVertexColor")
    data.layer_name = COLOUR
    split = t.nodes.new("ShaderNodeSeparateColor")
    t.links.new(data.outputs[0], split.inputs[0])
    p = t.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Roughness"].default_value = 0.55
    p.inputs["Specular IOR Level"].default_value = 0.5
    t.links.new(a.outputs[0], p.inputs["Base Color"])
    thin = t.nodes.new("ShaderNodeMix")
    thin.data_type = "RGBA"
    thin.inputs[6].default_value = (0, 0, 0, 1)
    t.links.new(split.outputs[2], thin.inputs[0])
    t.links.new(b.outputs[0], thin.inputs[7])
    glow = t.nodes.new("ShaderNodeBsdfTranslucent")
    t.links.new(thin.outputs[2], glow.inputs[0])
    both = t.nodes.new("ShaderNodeAddShader")
    t.links.new(p.outputs[0], both.inputs[0])
    t.links.new(glow.outputs[0], both.inputs[1])
    end = t.nodes.new("ShaderNodeOutputMaterial")
    t.links.new(both.outputs[0], end.inputs[0])


def bark_material(m):
    """The twigs' scan as it is: a glTF viewer multiplies base colours by COLOR_0, which holds data here."""
    t = m.node_tree
    p = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    for n in t.nodes:
        if n.type == "TEX_IMAGE" and n.image and "_diff_" in n.image.name:
            t.links.new(n.outputs[0], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.9
    p.inputs["Specular IOR Level"].default_value = 0.25


COLOUR = "Color"
sources = {}


def source(path):
    if path not in sources:
        before = set(bpy.data.objects)
        materials = set(bpy.data.materials)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o.data for o in new if o.type == "MESH"]
        for m in [m for m in bpy.data.materials if m not in materials]:
            if m.name.startswith("W_Cover_Plant") and opt.get("--plain") != "1":
                leaf_material(m)
            elif m.name.startswith("W_Cover_Twig") and opt.get("--plain") != "1":
                bark_material(m)
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        for me in meshes:
            me.calc_loop_triangles()
        sources[path] = meshes
    return sources[path]


eye0 = np.array(layout["cameras"][0]["eye"], float)
views = []
for c in layout["cameras"]:
    e, l = np.array(c["eye"], float), np.array(c["look"], float)
    f = (l - e)[:2]
    steep = np.linalg.norm(f) < 0.3 * abs(l[2] - e[2])                                   # looking down: everything round the foot point counts
    half = math.atan(math.tan(math.radians(c.get("fov", 50)) / 2) * W / H)
    views.append((e[:2], f / max(np.linalg.norm(f), 1e-6), half, abs(e[2]) * math.tan(half) + 4 if steep else 0.0))


def seen(x, y, margin=3.5):
    """Points some camera may see, or whose shadow it may."""
    keep = np.zeros(len(x), bool)
    for e, f, half, round_ in views:
        d = np.stack([x, y], 1) - e
        if round_:
            keep |= np.abs(d).max(1) < round_
            continue
        along = d @ f
        off = np.abs(d @ np.array([-f[1], f[0]]))
        keep |= (along > -margin) & (off < np.maximum(along, 0) * math.tan(min(half, 1.45)) + margin * 1.6)
    return keep


drawn = {"triangles": 0, "instances": 0}


def put(paths, choice, x, y, z, yaw, wide, high, tint=None):
    for q, path in enumerate(paths):
        meshes = source(path)
        hit = np.flatnonzero(choice == q)
        for me in meshes:
            drawn["triangles"] += len(me.loop_triangles) * len(hit)
        drawn["instances"] += len(hit)
        for i in hit:
            matrix = Matrix.LocRotScale(Vector((x[i], y[i], z[i])), Matrix.Rotation(math.radians(yaw[i]), 3, "Z"), Vector((wide[i], wide[i], high[i])))
            for me in meshes:
                o = bpy.data.objects.new("I", me)
                o.matrix_world = matrix
                o.color = (0.0 if tint is None else tint[i], 0.0, 0.0, 1.0)
                scene.collection.objects.link(o)


if flat is None:
    for s in layout.get("lattice", []):
        r = np.random.default_rng(s.get("seed", 1))
        a, (x0, x1, y0, y1) = s["spacing"], s["box"]
        x, y = (v.ravel() for v in np.meshgrid(np.arange(x0 + a / 2, x1, a), np.arange(y0 + a / 2, y1, a)))
        x, y = x + r.uniform(-1, 1, len(x)) * a * s.get("jitter", 0.18), y + r.uniform(-1, 1, len(x)) * a * s.get("jitter", 0.18)
        far = np.hypot(x - eye0[0], y - eye0[1])
        off = np.abs(x) + s.get("wobble", 0.0) * (noise(x, y, 7, 55) + 0.5 * noise(x, y, 2.5, 56))
        keep = seen(x, y, 2.0 + a) & (far >= s.get("range", [0, 1e9])[0]) & (far < s.get("range", [0, 1e9])[1]) & (r.random(len(x)) >= s.get("skip", 0.0))
        if s.get("cut") is not None:
            field = noise(x, y, s.get("period", 14), s.get("field", 5))
            keep &= (field > s["cut"][0]) & (field <= s["cut"][1])
        if s.get("road"):
            keep &= (off >= s["road"][0]) & (off < s["road"][1])
        x, y, off = x[keep], y[keep], off[keep]
        # the variant drifts slowly over the land, with some of every kind everywhere
        score = np.stack([0.9 * noise(x, y, s.get("drift", 12), 100 + s.get("seed", 1) * 10 + k) - np.log(-np.log(r.random(len(x)))) for k in range(len(s["glbs"]))], 1)
        tall = r.uniform(*s.get("z", [0.88, 1.12]), len(x)) * (1 + s.get("swell", 0.10) * noise(x, y, 9, 77))
        if s.get("ramp"):
            q = np.clip((off - s["ramp"][0]) / (s["ramp"][1] - s["ramp"][0]), 0, 1)
            tall = tall * (s["ramp"][2] + (1 - s["ramp"][2]) * q * q * (3 - 2 * q))
        shade = s.get("tint", 0.06) * (0.8 * noise(x, y, 26, 31) + 0.5 * noise(x, y, 8, 32) + r.normal(0, 0.35, len(x))) + s.get("tone", 0.0)
        put(s["glbs"], score.argmax(1), x, y, relief(x, y) - s.get("sink", 0.01), r.uniform(0, 360, len(x)), r.uniform(*s.get("xy", [0.95, 1.08]), len(x)), tall, shade)
    for s in layout.get("darts", []):
        r = np.random.default_rng(s.get("seed", 2))
        x0, x1, y0, y1 = s["box"]
        n = int((x1 - x0) * (y1 - y0) * s["per_m2"])
        x, y = r.uniform(x0, x1, n), r.uniform(y0, y1, n)
        keep = seen(x, y)
        if "cut" in s:
            keep &= noise(x, y, s.get("period", 14), s.get("field", 9)) > s["cut"] + r.normal(0, 0.35, n)
        if s.get("band"):
            keep &= r.random(n) < np.interp(np.abs(x), s["band"], [s.get("low", 0.04), 1, 1, 0])
        x, y = x[keep], y[keep]
        k = r.uniform(*s.get("scale", [0.8, 1.2]), len(x)) * (1 if not s.get("grow") else np.interp(np.abs(x), s["grow"], [0.55, 1]))
        put(s["glbs"], r.integers(0, len(s["glbs"]), len(x)), x, y, relief(x, y) - s.get("sink", 0.005), r.uniform(0, 360, len(x)), k, k * r.uniform(0.9, 1.1, len(x)))
    for s in layout.get("items", []):
        a = np.array(s["at"], float)
        put([s["glb"]], np.zeros(len(a), int), a[:, 0], a[:, 1], a[:, 2] + relief(a[:, 0], a[:, 1]), a[:, 3], a[:, 4], a[:, 4])
print(f"cover_look: {drawn['instances']} instances, {drawn['triangles'] / 1e6:.1f} M triangles drawn")

for c in layout["cameras"]:
    cam = bpy.data.cameras.new("C")
    cam.sensor_fit = "VERTICAL"
    cam.angle_y = math.radians(c.get("fov", 50))
    cam.clip_start, cam.clip_end = 0.05, 6000
    if c.get("focus"):
        cam.dof.use_dof, cam.dof.focus_distance, cam.dof.aperture_fstop = True, c["focus"], c.get("fstop", 8.0)
    o = bpy.data.objects.new("C", cam)
    o.location = c["eye"]
    o.rotation_euler = (Vector(c["look"]) - Vector(c["eye"])).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(o)
    scene.camera = o
    root, ext = os.path.splitext(out)
    scene.render.filepath = out if len(layout["cameras"]) == 1 else f"{root}_{c['name']}{ext}"
    bpy.ops.render.render(write_still=True)
    print("cover_look:", scene.render.filepath)
