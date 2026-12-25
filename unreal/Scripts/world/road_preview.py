"""The road in Cycles, drawn with the very mathematics of the engine's materials (road_shaders.py) on the game's own meshes, in the game's own country.
Step 1:  python road_preview.py atlas <work folder> [--stones 4096]                 packs the maps the way Blender can read them
Step 2:  blender --background --factory-startup --python road_preview.py -- <work folder> <views.json> <out folder> [--res 1280x720] [--samples 48] [--only a,b]

views.json: {"plants": true, "stones": true, "views": [{"name": "...", "path": "Common", "s": 40, "x": 2.6, "height": 1.15, "ahead": 30, "aside": 0, "down": 0, "fov": 62}, ...]}
  s: metres along the path, x: metres right of its centre line, height: over the road there; the eye looks at the point "ahead" metres on and "aside" metres to the right of the same line,
  "down" metres under the horizon of the eye; fov: vertical, degrees. "yaw": degrees added to the right.
Everything but the road is read from the other packages' folders if it is there (the ground as drawn, the scattered plants); without them the road stands on bare soil.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
UNREAL = os.path.dirname(os.path.dirname(HERE))
WORLD = os.path.join(UNREAL, "Import", "World")
ROAD = os.path.join(WORLD, "Road")
SECTIONS, WIDTH = 6, 2.6


def atlas(work, stones):
    """The six sections side by side, a coarse copy of them (the engine reads a high mip there), the four stone layers two by two."""
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    os.makedirs(work, exist_ok=True)

    def newer(target, sources):
        return os.path.exists(target) and all(os.path.getmtime(s) < os.path.getmtime(target) for s in sources)

    for kind in ("Color", "Data"):
        files = [os.path.join(ROAD, f"T_Road_Section{k}_{kind}.png") for k in range(SECTIONS)]
        have = [f for f in files if os.path.exists(f)]
        files = [f if os.path.exists(f) else have[i % len(have)] for i, f in enumerate(files)]
        target = os.path.join(work, f"sections_{kind}.png")
        if not newer(target, files):
            sheet = Image.new("RGBA", (1024 * SECTIONS, 8192))
            for k, f in enumerate(files):
                sheet.paste(Image.open(f), (1024 * k, 0))
            sheet.save(target, compress_level=1)
            if kind == "Color":
                small = [np.asarray(Image.open(f).convert("RGB"), np.float32).reshape(256, 32, 32, 32, 3).mean((1, 3)) for f in files]
                Image.fromarray(np.concatenate(small, 1).astype(np.uint8)).save(os.path.join(work, "sections_hand.png"))
            print("made", target)
    for kind in ("Color", "Surface"):
        files = [os.path.join(ROAD, f"T_Road_Stones{k}_{kind}{'_2k' if stones <= 2048 else ''}.png") for k in range(4)]
        have = [f for f in files if os.path.exists(f)]
        files = [f if os.path.exists(f) else have[0] for f in files]
        target = os.path.join(work, f"stones_{kind}.png")
        if not newer(target, files):
            sheet = Image.new("RGBA", (stones * 2, stones * 2))
            for k, f in enumerate(files):
                im = Image.open(f)
                sheet.paste(im if im.size[0] == stones else im.resize((stones, stones), Image.BOX), (stones * (k % 2), stones * (k // 2)))
            sheet.save(target, compress_level=1)
            print("made", target)


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "atlas":
    atlas(sys.argv[2], int(sys.argv[sys.argv.index("--stones") + 1]) if "--stones" in sys.argv else 4096)
    sys.exit(0)

import re
import struct
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

import road_shaders


# ---- the game's meshes -----------------------------------------------------------------------------------

class Glb:
    TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def __init__(self, path):
        self.f = open(path, "rb")
        self.f.seek(12)
        length, _ = struct.unpack("<II", self.f.read(8))
        self.doc = json.loads(self.f.read(length))
        self.f.read(8)
        self.base = self.f.tell()

    def read(self, i):
        a = self.doc["accessors"][i]
        view = self.doc["bufferViews"][a["bufferView"]]
        n, t = self.COUNT[a["type"]], np.dtype(self.TYPES[a["componentType"]])
        self.f.seek(self.base + view.get("byteOffset", 0) + a.get("byteOffset", 0))
        stride, wide = view.get("byteStride", 0), n * t.itemsize
        if stride and stride != wide:
            raw = np.frombuffer(self.f.read(stride * a["count"]), np.uint8)
            return np.frombuffer(np.lib.stride_tricks.as_strided(raw, (a["count"], wide), (stride, 1)).tobytes(), t).reshape(-1, n)
        return np.frombuffer(self.f.read(a["count"] * wide), t).reshape(-1, n)

    def node(self, name):
        """Position, normal, uv0, uv1, colour, triangles of a node's mesh in Blender's axes, and its materials per triangle."""
        n = next(n for n in self.doc["nodes"] if n.get("name") == name)
        move = np.array(n.get("translation", (0, 0, 0)), np.float64)
        parts, index, slot, base = {k: [] for k in ("p", "n", "u", "w", "c")}, [], [], 0
        for k, pr in enumerate(self.doc["meshes"][n["mesh"]]["primitives"]):
            a = pr["attributes"]
            p, m = self.read(a["POSITION"]) + move, self.read(a["NORMAL"])
            count = len(p)
            parts["p"].append(np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1))
            parts["n"].append(np.stack([m[:, 0], -m[:, 2], m[:, 1]], 1))
            parts["u"].append(self.read(a["TEXCOORD_0"]) if "TEXCOORD_0" in a else np.zeros((count, 2)))
            parts["w"].append(self.read(a["TEXCOORD_1"]) if "TEXCOORD_1" in a else np.zeros((count, 2)))
            c = self.read(a["COLOR_0"]) if "COLOR_0" in a else np.full((count, 4), 255, np.uint8)
            c = c / 255.0 if c.dtype == np.uint8 else c / 65535.0 if c.dtype == np.uint16 else c
            parts["c"].append(np.concatenate([c, np.ones((count, 4 - c.shape[1]))], 1))
            i = self.read(pr["indices"]).reshape(-1, 3).astype(np.int64) + base
            index.append(i)
            slot.append(np.full(len(i), k))
            base += count
        names = [self.doc["materials"][pr["material"]].get("name", "") if "material" in pr else "" for pr in self.doc["meshes"][n["mesh"]]["primitives"]]
        return {**{k: np.concatenate(v).astype(np.float32) for k, v in parts.items()}, "i": np.concatenate(index), "slot": np.concatenate(slot), "names": names}


def mesh_object(name, g, materials, vectors=None, scalars=None, link=True):
    me = bpy.data.meshes.new(name)
    v, t = g["p"], g["i"]
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(len(t) * 3)
    me.loops.foreach_set("vertex_index", t.ravel().astype(np.int32))
    me.polygons.add(len(t))
    me.polygons.foreach_set("loop_start", np.arange(0, len(t) * 3, 3, dtype=np.int32))
    me.polygons.foreach_set("material_index", g["slot"].astype(np.int32))
    for label, key in (("UVMap", "u"), ("Tone", "w")):
        layer = me.uv_layers.new(name=label)
        layer.data.foreach_set("uv", g[key][t.ravel()].astype(np.float32).ravel())
    colour = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    colour.data.foreach_set("color", g["c"].astype(np.float32).ravel())
    for label, a in (vectors or {}).items():
        me.attributes.new(label, "FLOAT_VECTOR", "POINT").data.foreach_set("vector", a.astype(np.float32).ravel())
    for label, a in (scalars or {}).items():
        me.attributes.new(label, "FLOAT", "POINT").data.foreach_set("value", a.astype(np.float32).ravel())
    for m in materials:
        me.materials.append(m)
    me.update()
    me.normals_split_custom_set_from_vertices(g["n"].tolist() if len(v) < 60000 else g["n"])
    o = bpy.data.objects.new(name, me)
    if link:
        bpy.context.scene.collection.objects.link(o)
    return o


def frame(g):
    """At every vertex of a road strip: the way onwards (along UV0.y), the way to the right of it, and whether UV0.x runs to the right (1) or the left (-1)."""
    p, u, t = g["p"].astype(np.float64), g["u"].astype(np.float64), g["i"]
    e1, e2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    d1, d2 = u[t[:, 1]] - u[t[:, 0]], u[t[:, 2]] - u[t[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]
    along, across = (e2 * d1[:, :1] - e1 * d2[:, :1]) / det, (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det
    fwd, lat = np.zeros_like(p), np.zeros_like(p)
    for k in range(3):
        np.add.at(fwd, t[:, k], along)
        np.add.at(lat, t[:, k], across)
    n = g["n"].astype(np.float64)
    fwd -= n * (fwd * n).sum(1, keepdims=True)
    fwd /= np.maximum(np.linalg.norm(fwd, axis=1, keepdims=True), 1e-9)
    right = np.cross(fwd, n)
    side = np.where((lat * right).sum(1) < 0, -1.0, 1.0)
    return fwd, right, side


# ---- the materials ---------------------------------------------------------------------------------------

def script(nodes, name, code):
    text = bpy.data.texts.get(name) or bpy.data.texts.new(name)
    if not text.as_string():
        text.write(code)
    n = nodes.new("ShaderNodeScript")
    n.mode = "INTERNAL"
    n.script = text
    n.update()
    if not n.outputs:
        raise RuntimeError(f"{name}: the OSL did not compile")
    return n


def picture(path, data):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = "Non-Color" if data else "sRGB"
    im.alpha_mode = "CHANNEL_PACKED"
    return im


def road_material(kind, work, look):
    """kind: 0 road, 1 shoulder, 2 centre line, 3 edge line."""
    m = bpy.data.materials.new(f"Road{kind}")
    m.use_nodes = True
    nt = m.node_tree
    nodes, link = nt.nodes, nt.links.new
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"

    def attribute(name):
        n = nodes.new("ShaderNodeAttribute")
        n.attribute_name = name
        return n

    places = script(nodes, "road_places.osl", road_shaders.OSL_PLACES)
    heaps = script(nodes, "road_heaps.osl", road_shaders.OSL_HEAPS)
    end = script(nodes, "road_look.osl", road_shaders.OSL_LOOK)
    link(uv.outputs[0], places.inputs["T"])
    link(uv.outputs[0], end.inputs["T"])
    side, lat, fwd, seed, colour = attribute("side"), attribute("lat"), attribute("fwd"), attribute("seed"), attribute("Col")
    link(side.outputs["Fac"], places.inputs["Side"])
    for n in (places, end):
        n.inputs["Kind"].default_value = kind
        link(seed.outputs["Fac"], n.inputs["Seed"])
        link(lat.outputs["Vector"], n.inputs["Lateral"])
        link(fwd.outputs["Vector"], n.inputs["Onward"])
    link(colour.outputs["Color"], end.inputs["Vertex"])
    for n in (heaps, end):
        link(places.outputs["X"], n.inputs["X"])
        link(places.outputs["S"], n.inputs["S"])

    def read(at, path, data, colour_to, alpha_to=None, smooth="Linear"):
        n = nodes.new("ShaderNodeTexImage")
        n.image = picture(path, data)
        n.interpolation = smooth
        n.extension = "REPEAT"
        link(at, n.inputs[0])
        for to in colour_to:
            link(n.outputs["Color"], to)
        if alpha_to:
            link(n.outputs["Alpha"], alpha_to)
        return n

    own, tiles = lambda f: os.path.join(work, f), lambda f: os.path.join(ROAD, f)
    p, h, e = places.outputs, heaps.outputs, end.inputs
    read(p["Map"], own("sections_Color.png"), False, [e["MapC"]], e["MapA"])
    read(p["Map"], own("sections_hand.png"), False, [e["HandC"]])
    read(p["Map"], own("sections_Data.png"), True, [e["DataC"]], e["DataA"])
    read(p["MapX"], own("sections_Data.png"), True, [e["DataX"]])
    read(p["MapS"], own("sections_Data.png"), True, [e["DataS"]])
    for i in (0, 1):
        read(p[f"G{i}"], tiles("T_Road_Grain_Color.png"), True, [e[f"G{i}C"]], e[f"G{i}A"])
        read(p[f"G{i}"], tiles("T_Road_Grain_Surface.png"), True, [e[f"G{i}T"]], e[f"G{i}O"])
        for layer in "LPE":
            read(h[f"{layer}{i}"], own("stones_Color.png"), False, [e[f"{layer}{i}C"]], e[f"{layer}{i}A"])
            read(h[f"{layer}{i}"], own("stones_Surface.png"), True, [e[f"{layer}{i}T"]], e[f"{layer}{i}O"])
    noise = tiles("T_Road_Noise.png")
    read(p["Mix"], noise, True, [e["MixC"]])
    read(p["Near"], noise, True, [e["NearC"], heaps.inputs["Near"]])
    read(p["Far"], noise, True, [e["FarC"]])
    read(p["Wear"], noise, True, [e["WearC"]])
    end.inputs["Relief"].default_value = look.get("relief", 1.0)
    end.inputs["Wetness"].default_value = look.get("wetness", 0.0)
    b = nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.2 if kind == 1 else 0.35
    link(end.outputs["Base"], b.inputs["Base Color"])
    link(end.outputs["Roughness"], b.inputs["Roughness"])
    link(end.outputs["Bent"], b.inputs["Normal"])
    # The engine multiplies the sky's light by the occlusion; here it shades the colour a little instead, as the sun's share must stay.
    return m, places, end


def scan_material(name, folder, stem, tile, tint=(1, 1, 1), size="4k", specular=0.2):
    """A scan over the ground's own coordinates, without its repeat showing: two copies, one turned, blended by noise."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nodes, link = nt.nodes, nt.links.new
    b = nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = specular
    geo = nodes.new("ShaderNodeNewGeometry")
    pick = nodes.new("ShaderNodeTexNoise")
    pick.inputs["Scale"].default_value = 0.35
    pick.inputs["Detail"].default_value = 4.0
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.44, 0.56
    link(geo.outputs["Position"], pick.inputs["Vector"])
    link(pick.outputs[0], ramp.inputs[0])

    def both(kind, data):
        reads = []
        for angle, grow in ((0.0, 1.0), (1.9, 1.31)):
            mp = nodes.new("ShaderNodeMapping")
            mp.inputs["Scale"].default_value = (1 / tile / grow,) * 2 + (1,)
            mp.inputs["Rotation"].default_value = (0, 0, angle)
            link(geo.outputs["Position"], mp.inputs[0])
            n = nodes.new("ShaderNodeTexImage")
            n.image = picture(os.path.join(folder, f"{stem}_{kind}_{size}.jpg"), data)
            link(mp.outputs[0], n.inputs[0])
            reads.append(n.outputs[0])
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        link(ramp.outputs[0], mix.inputs["Factor"])
        link(reads[0], mix.inputs["A"] if False else mix.inputs[6])
        link(reads[1], mix.inputs[7])
        return mix.outputs[2]

    tinted = nodes.new("ShaderNodeVectorMath")
    tinted.operation = "MULTIPLY"
    tinted.inputs[1].default_value = tint
    link(both("diff", False), tinted.inputs[0])
    link(tinted.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.95
    bump = nodes.new("ShaderNodeNormalMap")
    bump.inputs["Strength"].default_value = 1.0
    link(both("nor_gl", True), bump.inputs["Color"])
    link(bump.outputs[0], b.inputs["Normal"])
    return m


def plant_material(palette):
    """The cover package's plants, near enough: the palette by the second UVs, darker deep in the stand, light through the thin parts."""
    m = bpy.data.materials.new("Plant")
    m.use_nodes = True
    nt = m.node_tree
    nodes, link = nt.nodes, nt.links.new
    b = nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.7
    b.inputs["Specular IOR Level"].default_value = 0.2
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "Tone"
    n = nodes.new("ShaderNodeTexImage")
    n.image = picture(palette, False)
    n.extension = "EXTEND"
    n.interpolation = "Closest"
    link(uv.outputs[0], n.inputs[0])
    col = nodes.new("ShaderNodeAttribute")
    col.attribute_name = "Col"
    shade = nodes.new("ShaderNodeMapRange")
    shade.inputs["To Min"].default_value = 0.55
    link(col.outputs["Alpha"], shade.inputs[0])
    mul = nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    link(n.outputs[0], mul.inputs[0])
    link(shade.outputs[0], mul.inputs["Scale"])
    link(mul.outputs[0], b.inputs["Base Color"])
    through = nodes.new("ShaderNodeBsdfTranslucent")
    link(mul.outputs[0], through.inputs["Color"])
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.35
    link(b.outputs[0], mix.inputs[1])
    link(through.outputs[0], mix.inputs[2])
    link(mix.outputs[0], nodes["Material Output"].inputs[0])
    return m


def stone_material(name):
    """The road package's own stones: vertex colour times a fine scan of pitted rock on the UVs, in real metres."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nodes, link = nt.nodes, nt.links.new
    b = nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.92
    b.inputs["Specular IOR Level"].default_value = 0.2
    col = nodes.new("ShaderNodeAttribute")
    col.attribute_name = "Col"
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    skin = os.path.join(ROAD, "T_Road_Rock_Color.png")
    if os.path.exists(skin):
        n = nodes.new("ShaderNodeTexImage")
        n.image = picture(skin, False)
        link(uv.outputs[0], n.inputs[0])
        mul = nodes.new("ShaderNodeVectorMath")
        mul.operation = "MULTIPLY"
        link(col.outputs["Color"], mul.inputs[0])
        link(n.outputs[0], mul.inputs[1])
        link(mul.outputs[0], b.inputs["Base Color"])
        bump = nodes.new("ShaderNodeNormalMap")
        bump.uv_map = "UVMap"
        t = nodes.new("ShaderNodeTexImage")
        t.image = picture(os.path.join(ROAD, "T_Road_Rock_Normal.png"), True)
        link(uv.outputs[0], t.inputs[0])
        link(t.outputs[0], bump.inputs["Color"])
        link(bump.outputs[0], b.inputs["Normal"])
    else:
        link(col.outputs["Color"], b.inputs["Base Color"])
    return m


# ---- the scene -------------------------------------------------------------------------------------------

def light(scene, sun=(-0.431, 0.591, 0.682)):
    """The game's sun, sky and exposure, as the shared preview (tools/lookdev.py) has them."""
    sun = Vector(sun).normalized()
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
    nt.nodes["Background"].inputs[1].default_value = 0.11
    lamp = bpy.data.lights.new("Sun", "SUN")
    lamp.energy = 3.6
    lamp.angle = math.radians(0.53)
    lamp.color = (1.0, 0.956, 0.89)
    o = bpy.data.objects.new("Sun", lamp)
    o.rotation_euler = (-sun).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(o)


def ground(scene, spots, reach):
    """The country's ground as the engine draws it (terrain.py's heights), one-metre cells within reach of the eyes."""
    path = os.path.join(WORLD, "Terrain", "heights.npz")
    if not os.path.exists(path):
        return
    drawn = np.load(path)["drawn"]
    half = (drawn.shape[0] - 1) // 2
    lo, hi = np.floor(np.min(spots, 0) - reach).astype(int), np.ceil(np.max(spots, 0) + reach).astype(int)
    x0, x1 = max(lo[0], -half), min(hi[0], half)
    z0, z1 = max(-hi[1], -half), min(-lo[1], half)
    step = 1 if (x1 - x0) * (z1 - z0) < 4e6 else 2
    xs, zs = np.arange(x0, x1 + 1, step), np.arange(z0, z1 + 1, step)
    X, Z = np.meshgrid(xs, zs)
    h = drawn[Z + half, X + half]
    p = np.stack([X, -Z, h], -1).reshape(-1, 3).astype(np.float32)
    gy, gx = np.gradient(h, step)
    n = np.stack([-gx, gy, np.ones_like(h)], -1).reshape(-1, 3)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    k = np.arange(len(p)).reshape(X.shape)
    a, b, c, d = (q.ravel() for q in (k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]))
    t = np.concatenate([np.stack([a, d, c], 1), np.stack([a, c, b], 1)])
    folder = os.path.join(UNREAL, "Import", "PolyHaven", "textures", "grass_path_3")
    soil = scan_material("Soil", folder, "grass_path_3", 1.6, (0.82, 0.86, 1.0))
    mesh_object("Ground", {"p": p, "n": n.astype(np.float32), "u": p[:, :2] / 4, "w": p[:, :2] * 0, "c": np.ones((len(p), 4), np.float32), "i": t, "slot": np.zeros(len(t))}, [soil])


def scattered(scene, spots, reach):
    """The other packages' plants where scatter.py put them, within reach of the eyes."""
    import glob
    cover = os.path.join(WORLD, "Cover")
    palette = os.path.join(cover, "cover_palette.png")
    if not os.path.exists(palette):
        return
    plant = plant_material(palette)
    total = 0
    for name, files, far, size in (("grass_dry", "meadow_dry_*", 1.0, 1.0), ("grass_tall", "meadow_tall_*", 1.0, 1.0), ("verge_clump", "verge_*", 0.8, 1.0), ("litter", "litter_*", 0.5, 1.0),
                                   ("flower_balsamroot", "flower_balsamroot_*", 1.0, 1.0), ("flower_lupine", "flower_lupine_*", 1.0, 1.0), ("grass_far_dry", "far_dry_*", 4.0, 1.0), ("grass_far_tall", "far_tall_*", 4.0, 1.0)):
        rows_path, meshes = os.path.join(WORLD, "Scatter", f"{name}.f32"), sorted(glob.glob(os.path.join(cover, files + ".glb")))
        if not os.path.exists(rows_path) or not meshes:
            continue
        rows = np.fromfile(rows_path, np.float32).reshape(-1, 9)
        at = np.stack([rows[:, 0], -rows[:, 2]], 1)
        near = np.min(np.stack([np.hypot(*(at - np.array(s)).T) for s in spots]), 0)
        rows = rows[near < reach * far]
        choice = np.minimum((rows[:, 8] * len(meshes)).astype(int), len(meshes) - 1)
        for k, path in enumerate(meshes):
            mine = rows[choice == k]
            if not len(mine):
                continue
            glb = Glb(path)
            node = next(n["name"] for n in glb.doc["nodes"] if "mesh" in n)
            g = glb.node(node)
            o = mesh_object(node, g, [plant] * len(g["names"]), link=False)
            instances(scene, o, mine, size)
            total += len(mine)
    print(f"preview: {total} plants")


def instances(scene, source, rows, size=1.0):
    """The rows of a scatter table (x east, height, z south, yaw, scale, normal x, normal z ...) as instances of one object: one point cloud, faces' instancing is slower to build."""
    n = len(rows)
    yaw = np.radians(rows[:, 3])
    up = np.stack([rows[:, 5], -rows[:, 6], np.ones(n)], 1)
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    ahead = np.stack([np.cos(yaw), np.sin(yaw), np.zeros(n)], 1)
    ahead -= up * (ahead * up).sum(1, keepdims=True)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    left = np.cross(up, ahead)
    s = rows[:, 4:5] * size
    centre = np.stack([rows[:, 0], -rows[:, 2], rows[:, 1]], 1)
    # one square a plant, its instance scaled by the square's size (its side is the scale)
    corner = [centre + 0.5 * s * (i * ahead + j * left) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    v = np.stack(corner, 1).reshape(-1, 3)
    me = bpy.data.meshes.new(source.name + "Places")
    me.vertices.add(4 * n)
    me.vertices.foreach_set("co", v.astype(np.float32).ravel())
    me.loops.add(4 * n)
    me.loops.foreach_set("vertex_index", np.arange(4 * n, dtype=np.int32))
    me.polygons.add(n)
    me.polygons.foreach_set("loop_start", np.arange(0, 4 * n, 4, dtype=np.int32))
    me.update()
    o = bpy.data.objects.new(source.name + "Places", me)
    scene.collection.objects.link(o)
    scene.collection.objects.link(source)
    source.parent = o
    o.instance_type = "FACES"
    o.use_instance_faces_scale = True
    o.show_instancer_for_render = False
    o.show_instancer_for_viewport = False


def stones(scene, spots, reach):
    """The road package's own loose stones and rocks where road_place.py put them."""
    path = os.path.join(ROAD, "placements.json")
    if not os.path.exists(path):
        print("preview: no stones placed yet")
        return
    placed = json.load(open(path))
    look = {}
    total = 0
    for name, entry in placed["meshes"].items():
        rows = np.fromfile(os.path.join(ROAD, entry["rows"]), np.float32).reshape(-1, 9)
        at = np.stack([rows[:, 0], -rows[:, 2]], 1)
        near = np.min(np.stack([np.hypot(*(at - np.array(s)).T) for s in spots]), 0)
        rows = rows[near < reach]
        if not len(rows):
            continue
        glb = Glb(os.path.join(ROAD, entry["file"]))
        g = glb.node(entry.get("node", name))
        for n in g["names"]:
            if n not in look:
                look[n] = stone_material(n)
        materials = [look[n] for n in g["names"]]
        o = mesh_object(name, g, materials, link=False)
        instances(scene, o, rows)
        total += len(rows)
    print(f"preview: {total} stone patches and rocks")


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    work, plan, out = args[:3]
    opt = {args[i]: args[i + 1] for i in range(3, len(args) - 1, 2)}
    look = json.load(open(plan, encoding="utf-8"))
    width, height = (int(v) for v in opt.get("--res", "1280x720").split("x"))
    only = opt.get("--only", "").split(",") if opt.get("--only") else None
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
    c = scene.cycles
    c.device, c.shading_system = "GPU", True
    c.samples, c.use_adaptive_sampling = int(opt.get("--samples", 48)), True
    c.use_denoising, c.denoiser, c.denoising_use_gpu = True, "OPENIMAGEDENOISE", True
    c.max_bounces, c.transparent_max_bounces = 5, 16
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = float(look.get("exposure", 0.0))
    light(scene, look.get("sun", (-0.431, 0.591, 0.682)))

    track = Glb(os.path.join(UNREAL, "Import", "track.glb"))
    materials = [road_material(k, work, look) for k in range(4)]
    views = [v for v in look["views"] if not only or v["name"] in only]
    roads = {}
    for index, path in enumerate(("Common", "Speed", "Stunt", "Final")):
        if path not in look.get("paths", [v["path"] for v in views]):
            continue
        for kind, prefix in enumerate(("Road", "Shoulder", "Lines", "EdgeLines")):
            g = track.node(f"{prefix}-{path}")
            fwd, right, side = frame(g)
            if kind == 0:
                roads[path] = (g, fwd, right)
            mesh_object(f"{prefix}-{path}", g, [materials[kind][0]], {"lat": right, "fwd": fwd}, {"side": side, "seed": np.full(len(side), float(index))})

    def on_road(path, s, x):
        g, fwd, right = roads[path]
        near = np.abs(g["u"][:, 1] - s) + 11.0 * np.abs(g["u"][:, 0] - 0.5)
        k = int(np.argmin(near))
        return Vector(g["p"][k]) + Vector(fwd[k]) * (s - float(g["u"][k, 1])) + Vector(right[k]) * x, Vector(g["n"][k])

    eyes = [on_road(v["path"], v["s"], v["x"])[0] for v in views]
    spots = [(e.x, e.y) for e in eyes]
    ground(scene, spots, look.get("ground", 260))
    if look.get("plants", True):
        scattered(scene, spots, look.get("reach", 45))
    if look.get("stones", True):
        stones(scene, spots, look.get("reach", 45) * 1.5)
    for v, spot in zip(views, eyes):
        eye = spot + Vector((0, 0, v["height"]))
        to = on_road(v["path"], v["s"] + v.get("ahead", 30), v["x"] + v.get("aside", 0.0))[0]
        to.z = eye.z - v.get("down", 0.0) if "at_height" not in v else to.z + v["at_height"]
        cam = bpy.data.cameras.new(v["name"])
        cam.sensor_fit = "VERTICAL"
        cam.angle_y = math.radians(v.get("fov", 62))
        cam.clip_start, cam.clip_end = 0.03, 8000
        o = bpy.data.objects.new(v["name"], cam)
        o.location = eye
        turn = (to - eye).to_track_quat("-Z", "Y")
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = turn
        scene.collection.objects.link(o)
        scene.camera = o
        pixel = 2.0 * math.tan(math.radians(v.get("fov", 62)) / 2.0) / height
        for _, places, end in materials:
            places.inputs["Cam"].default_value = eye
            end.inputs["Cam"].default_value = eye
            end.inputs["Pixel"].default_value = pixel
        scene.render.filepath = os.path.join(out, f"{v['name']}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"preview: {scene.render.filepath} {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
