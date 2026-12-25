"""Ambient occlusion at every vertex, on the processor (no graphics card needed): called by steel_kit.occlusion.
blender --background --factory-startup --python steel_bake.py -- in.npz out.npz"""
import sys
import bpy, numpy as np
a, b = sys.argv[sys.argv.index("--") + 1:][:2]; z = np.load(a); bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(); s = bpy.context.scene
s.render.engine = "CYCLES"; s.cycles.device = "CPU"; s.cycles.samples = int(z["samples"]); s.cycles.use_adaptive_sampling = False; s.cycles.use_denoising = False
if s.world is None: s.world = bpy.data.worlds.new("W")


def mesh(name, v, f):
    m = bpy.data.meshes.new(name); n = len(f); m.vertices.add(len(v)); m.vertices.foreach_set("co", v.ravel()); m.loops.add(3 * n); m.loops.foreach_set("vertex_index", f.ravel()); m.polygons.add(n)
    m.polygons.foreach_set("loop_start", np.arange(0, 3 * n, 3, dtype=np.int32)); m.polygons.foreach_set("use_smooth", np.ones(n, bool)); m.update(calc_edges=True); o = bpy.data.objects.new(name, m); s.collection.objects.link(o); return o


o = mesh("A", z["v"], z["f"]); o.data.normals_split_custom_set_from_vertices(z["n"]); o.data.materials.append(bpy.data.materials.new("M")); out = {}
if "gv" in z: mesh("G", z["gv"], z["gf"])
bpy.context.view_layer.objects.active = o; o.select_set(True)
for k, d in zip(("near", "far"), z["dist"]):
    c = o.data.color_attributes.new(k, "FLOAT_COLOR", "POINT"); o.data.color_attributes.active_color = c; o.data.attributes.active_color = c; s.world.light_settings.distance = float(d); s.render.bake.target = "VERTEX_COLORS"
    bpy.ops.object.bake(type="AO", target="VERTEX_COLORS"); r = np.empty(4 * len(z["v"]), np.float32); o.data.color_attributes[k].data.foreach_get("color", r); out[k] = r[::4].copy()
np.savez(b, **out)
