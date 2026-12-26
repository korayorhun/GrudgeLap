"""The cows in the fields: Import/World/Rural/cow/cow_<red|dark|fawn>.glb with their coats in Rural/textures, from Josue Boisvert's "Cow" (CC BY 4.0, Sketchfab
99d333e3b4e4470a8d7d38436489c001; normal and roughness maps by "Thunder").

Usage: blender --background --factory-startup --python rural_cow.py -- <model.glb> <Import/World/Rural>

The model has 4 900 triangles: its surface is subdivided twice, so that back, legs and muzzle are round against the sky. A mesh carries two poses:
its points are the grazing cow's, the neck bent down from the withers until the muzzle is in the grass; TEXCOORD_1..3 hold the way to the cow with her head up
(dx, dy), (dz, nx), (ny, nz), metres and that pose's normal, which built.py's cow material blends by the game's word. Three meshes, each with its own bend of
the neck and size, are named after three coats: red and white as painted, a dark one, a light fawn one, the last two mirrored. The herd wears more than these:
rural_coats.py paints them. Metres, y up, z south, the nose along +x."""
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb
import rural_coats

LENGTH = 2.75     # muzzle to tail, metres


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load(path):
    """The cow as arrays in glTF axes: points (nose along +x, feet at 0), corners' uv, triangles by corner."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.import_scene.gltf(filepath=path)
    o = next(o for o in bpy.data.objects if o.type == "MESH")
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    for m in list(o.modifiers):
        o.modifiers.remove(m)
    mesh = o.data
    mesh.transform(o.matrix_world)
    o.parent = None
    o.matrix_world.identity()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-4 * max(o.dimensions))
    bpy.ops.mesh.tris_convert_to_quads(face_threshold=0.9, shape_threshold=0.9, uvs=True)     # never across a cut of the texture
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    if mesh.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    s = o.modifiers.new("s", "SUBSURF")
    s.levels = s.render_levels = 2
    s.uv_smooth = "PRESERVE_BOUNDARIES"
    t = o.modifiers.new("t", "TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier="s")
    bpy.ops.object.modifier_apply(modifier="t")
    mesh = o.data
    p = np.empty(3 * len(mesh.vertices))
    mesh.vertices.foreach_get("co", p)
    p = p.reshape(-1, 3)
    corner = np.empty(len(mesh.loops), np.int64)
    mesh.loops.foreach_get("vertex_index", corner)
    uv = np.empty(2 * len(mesh.loops))
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    images = {}
    for node in mesh.materials[0].node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image:
            target = node.outputs[0].links[0].to_node if node.outputs[0].links else None
            images[{"NORMAL_MAP": "normal", "BSDF_PRINCIPLED": "base", "SEPARATE_COLOR": "rough"}.get(target.type if target else "", node.image.name)] = node.image
    # Blender's z is up: glTF's (x, z, -y).
    q = np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1)
    return q, corner, uv.reshape(-1, 2), images


def pixels(image):
    a = np.empty(4 * image.size[0] * image.size[1], np.float32)
    image.pixels.foreach_get(a)
    return a.reshape(image.size[1], image.size[0], 4)[::-1, :, :3]


def save(path, a):
    h, w = a.shape[:2]
    im = bpy.data.images.new("out", w, h)
    im.pixels.foreach_set(np.concatenate([np.clip(a, 0, 1), np.ones((h, w, 1))], 2)[::-1].astype(np.float32).ravel())
    im.filepath_raw = path
    im.file_format = "JPEG"
    bpy.context.scene.render.image_settings.quality = 93
    im.save()
    bpy.data.images.remove(im)


def graze(p, turn, side):
    """The neck bent down along a curve: it leaves the shoulders 0.50 m before the middle, has turned by `turn` 0.40 m further on, and is longer than in a raised
    head (a grazing cow's neck is stretched). Points keep their distance from the neck's middle line, which runs 0.92 m above the ground."""
    begin, height = 0.50, 0.92
    s = np.linspace(0.0, 1.3, 1301)
    angle = turn * smooth(0.0, 0.40, s)
    stretch = 1.0 + 0.25 * min(1.0, turn) * smooth(0.0, 0.12, s) * (1.0 - smooth(0.42, 0.55, s))
    step = s[1] - s[0]
    x = np.concatenate([[0.0], np.cumsum(np.cos(angle) * stretch)[:-1] * step]) + begin
    y = height - np.concatenate([[0.0], np.cumsum(np.sin(angle) * stretch)[:-1] * step])
    q = p.copy()
    on = p[:, 0] > begin
    t, off = p[on, 0] - begin, p[on, 1] - height
    a = np.interp(t, s, angle)
    q[on, 0] = np.interp(t, s, x) + off * np.sin(a)
    q[on, 1] = np.interp(t, s, y) + off * np.cos(a)
    yaw = side * smooth(0.0, 0.45, t)
    dx, dz = q[on, 0] - begin, q[on, 2]
    q[on, 0], q[on, 2] = begin + dx * np.cos(yaw) - dz * np.sin(yaw), dx * np.sin(yaw) + dz * np.cos(yaw)
    return q


def main():
    source, out = sys.argv[sys.argv.index("--") + 1:][:2]
    folder, textures = os.path.join(out, "cow"), os.path.join(out, "textures")
    os.makedirs(folder, exist_ok=True)
    p, corner, uv, images = load(source)
    print("[cow] parts of the picture:", {k: tuple(v.size) for k, v in images.items()}, "extent", np.ptp(p, axis=0).round(2))
    # The nose along +x, the length true, the middle over the origin, the hooves on the ground.
    axis = int(np.argmax(np.ptp(p[:, [0, 2]], axis=0))) * 2
    if axis == 2:
        p = np.stack([p[:, 2], p[:, 1], -p[:, 0]], 1)
    p *= LENGTH / np.ptp(p[:, 0])
    p[:, 0] -= (p[:, 0].min() + p[:, 0].max()) / 2
    p[:, 2] -= np.median(p[:, 2])
    p[:, 1] -= p[:, 1].min()
    # The head end is the one without the hind legs' mass low down: the lowest point near that end is higher.
    if p[p[:, 0] > 1.15, 1].min() < p[p[:, 0] < -1.15, 1].min() - 0.02:
        p[:, [0, 2]] *= -1
    print("[cow] height", p[:, 1].max().round(2), "width", np.ptp(p[:, 2]).round(2), "points", len(p))

    base = pixels(images["base"])
    normal = pixels(images["normal"]) if "normal" in images else None
    rough = pixels(images["rough"])[..., 1] if "rough" in images else np.full(base.shape[:2], 0.8)
    lum = base @ np.array([0.3, 0.6, 0.1])
    brown = np.clip((base[..., 0] - base[..., 2]) * 3.2 - 0.25, 0, 1) * np.clip(1.6 - 1.9 * lum, 0, 1)
    coats = {"Red": base, "Dark": base * (1 - brown[..., None]) + (lum[..., None] * np.array([0.40, 0.34, 0.31])) * brown[..., None], "Fawn": base * (1 - 0.8 * brown[..., None]) + np.clip(lum[..., None] * np.array([1.75, 1.22, 0.82]) + 0.03, 0, 1) * 0.8 * brown[..., None]}
    for name, coat in coats.items():
        save(os.path.join(textures, f"cow_{name.lower()}_BC.jpg"), coat)
    save(os.path.join(textures, "cow_ORM.jpg"), np.stack([np.ones_like(rough), np.clip(rough, 0.55, 1.0), np.zeros_like(rough)], -1))
    if normal is not None:
        save(os.path.join(textures, "cow_N.jpg"), normal)

    corners = corner.reshape(-1, 3)

    def normals(q, tri):
        """Smooth normals from the faces round each point."""
        n = np.zeros_like(q)
        f = np.cross(q[tri[:, 1]] - q[tri[:, 0]], q[tri[:, 2]] - q[tri[:, 0]])
        for k in range(3):
            np.add.at(n, tri[:, k], f)
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9), f
    for coat, turn, side, look, mirror, scale in (("Red", 1.25, 0.10, 0.0, False, 1.0), ("Dark", 1.21, -0.14, 0.18, True, 0.97), ("Fawn", 1.27, 0.05, -0.22, True, 0.95)):
        low, high = graze(p, turn, side), graze(p, 0.05, look)
        order = np.arange(len(corner)).reshape(-1, 3)
        if mirror:
            low, high = low * (1, 1, -1), high * (1, 1, -1)
            order = order[:, ::-1]
        # Wound so that the back's faces look up.
        _, f = normals(high, corner[order])
        if (f[:, 1] * (high[corner[order]].mean(1)[:, 1] - 0.7)).sum() < 0:
            order = order[:, ::-1]
        low, high = low * scale, high * scale
        n_low, n_high = normals(low, corner[order])[0], normals(high, corner[order])[0]
        flat = order.ravel()
        key = np.stack([corner[flat], np.round(uv[flat, 0] * 65536).astype(np.int64), np.round(uv[flat, 1] * 65536).astype(np.int64)], 1)
        unique, first, index = np.unique(key, axis=0, return_index=True, return_inverse=True)
        own = unique[:, 0]
        st = uv[flat[first]]
        # Under the belly and between the legs less of the sky is seen; the hooves are muddy.
        shade = 0.55 + 0.45 * smooth(-0.9, 0.25, n_high[own, 1] + 0.35 * smooth(0.3, 1.0, high[own, 1]))
        mud = smooth(0.34, 0.04, high[own, 1])[:, None]
        colour = shade[:, None] * ((1 - mud) + mud * np.array([0.52, 0.43, 0.33]))
        way = high[own] - low[own]
        writer = glb.Writer()
        name = f"W_Rural_Cow{coat}"
        writer.material(name, pbrMetallicRoughness={"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}, "metallicFactor": 0.0, "roughnessFactor": 1.0}, normalTexture={"index": 2})
        writer.doc["images"] = [{"uri": f"../textures/{t}"} for t in (f"cow_{coat.lower()}_BC.jpg", "cow_ORM.jpg", "cow_N.jpg")]
        writer.doc["textures"] = [{"source": i} for i in range(3)]
        writer.mesh(f"cow_{coat.lower()}", [{"position": low[own], "normal": n_low[own], "uv0": np.stack([st[:, 0], 1 - st[:, 1]], 1), "uv1": way[:, :2], "uv2": np.stack([way[:, 2], n_high[own, 0]], 1), "uv3": n_high[own, 1:],
                                             "colour": np.concatenate([colour, np.ones((len(own), 1))], 1), "index": index.reshape(-1, 3), "material": name}])
        writer.save(os.path.join(folder, f"cow_{coat.lower()}.glb"))
        head = low[:, 0] > np.percentile(low[:, 0], 85)
        print(f"[cow] {coat}: {len(own)} points, {len(order)} triangles, muzzle {low[head, 1].min():.3f} m up grazing, {high[high[:, 0] > 1.1 * scale, 1].min():.2f} m head up")
    for name, coat in rural_coats.paint(base, *rural_coats.finished(out)).items():
        save(os.path.join(textures, f"cow_{name}_BC.jpg"), coat)


main()
