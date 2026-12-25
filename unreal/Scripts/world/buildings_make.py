"""Builds the buildings and writes Import/World/Buildings/<name>.glb and <name>_glass.glb (the panes, kept apart because they are not opaque).
blender --background --factory-startup --python buildings_make.py -- [name ...] [--samples 48] [--noao]      without names: all of them
First: python -I buildings_fetch.py; python buildings_textures.py. The occlusion is baked by Cycles on the processor, so no graphics card is needed."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from buildings_lib import OUT, write_glb
from buildings_parts import MATERIALS


def makers():
    import importlib
    out = {}
    for mod, names in (("buildings_barn", [("barn_" + v, "barn", v) for v in "abc"]), ("buildings_house", [("house_white_" + v, "white", v) for v in "ab"] + [("house_orange_" + v, "orange", v) for v in "ab"]),
                       ("buildings_station", [("station", "station", ""), ("pump_a", "pump", "a"), ("pump_b", "pump", "b")]), ("buildings_hut", [("hut", "hut", "")]),
                       ("buildings_yard", [("log_cabin", "log_cabin", ""), ("machine_shed", "machine_shed", ""), ("grain_bin", "grain_bin", ""), ("windmill", "windmill", ""), ("propane_tank", "propane_tank", ""), ("woodpile", "woodpile", "")])):
        for n, fn, arg in names: out[n] = (lambda m=mod, f=fn, a=arg: getattr(importlib.import_module(m), f)(a) if a else getattr(importlib.import_module(m), f)())
    return out


def occlusion(parts, samples, reach=0.5):
    """Ambient occlusion per vertex by Cycles, over all the opaque parts together."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = samples; sc.cycles.use_denoising = False
    sc.world = bpy.data.worlds.new("W"); sc.world.light_settings.distance = reach; pos = np.concatenate([p["pos"] for p in parts]); k = np.cumsum([0] + [len(p["pos"]) for p in parts]); tri = np.concatenate([p["tri"] + b for p, b in zip(parts, k)])
    me = bpy.data.meshes.new("m"); me.vertices.add(len(pos)); me.vertices.foreach_set("co", np.stack([pos[:, 0], -pos[:, 2], pos[:, 1]], -1).astype(np.float32).ravel()); me.loops.add(len(tri) * 3); me.loops.foreach_set("vertex_index", tri.astype(np.int32).ravel())
    me.polygons.add(len(tri)); me.polygons.foreach_set("loop_start", np.arange(0, len(tri) * 3, 3, dtype=np.int32)); me.polygons.foreach_set("loop_total", np.full(len(tri), 3, np.int32)); me.polygons.foreach_set("use_smooth", np.ones(len(tri), bool)); me.update(calc_edges=True)
    at = me.color_attributes.new("ao", "FLOAT_COLOR", "POINT"); me.color_attributes.active_color = at; ob = bpy.data.objects.new("o", me); sc.collection.objects.link(ob); bpy.context.view_layer.objects.active = ob; ob.select_set(True); m = bpy.data.materials.new("x"); m.use_nodes = True; me.materials.append(m)
    sc.render.bake.target = "VERTEX_COLORS"; sc.render.bake.margin = 0; bpy.ops.object.bake(type="AO"); v = np.empty(len(pos) * 4, np.float32); me.color_attributes["ao"].data.foreach_get("color", v); return [v.reshape(-1, 4)[a:c, 0] for a, c in zip(k[:-1], k[1:])]


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]; opt = [a for a in args if a.startswith("--")]; samples = int(args[args.index("--samples") + 1]) if "--samples" in args else 48
    names = [a for a in args if not a.startswith("--") and not a.isdigit()]; all_ = makers(); mf = os.path.join(OUT, "manifest.json"); man = json.load(open(mf)) if os.path.exists(mf) else {}
    for n in names or all_:
        t = time.time(); b, glass, info = all_[n](); t1 = time.time(); bad = [p["mat"] for p in b.parts if not np.isfinite(p["pos"]).all() or not np.isfinite(p["nrm"]).all() or not np.isfinite(p["uv"]).all()]; assert not bad, f"not finite: {set(bad)}"
        for k, v in b.inside_out().items(): print("make:    inside out:", k, v, flush=True)
        if "--noao" not in opt:
            for p, a in zip(b.parts, occlusion(b.parts, samples)): p["col"] = p["col"] * (0.18 + 0.82 * np.clip(a, 0, 1)[:, None] ** 0.9)
        m = b.merged(); tris, size = write_glb(os.path.join(OUT, n + ".glb"), n, m, MATERIALS); q = np.concatenate([v["pos"] for v in m.values()]); d = dict(info, triangles=tris, megabytes=round(size / 1e6, 1), box=[q.min(0).round(2).tolist(), q.max(0).round(2).tolist()], materials={"W_Buildings_" + k: len(v["tri"]) for k, v in m.items()})
        if glass and glass.parts: g = glass.merged(); d["glass_triangles"], _ = write_glb(os.path.join(OUT, n + "_glass.glb"), n + "_glass", g, MATERIALS)
        man[n] = d; json.dump(man, open(mf, "w"), indent=1); print(f"make: {n}: {tris} triangles, {size / 1e6:.1f} MB, box {d['box']}, built in {t1 - t:.0f} s, all {time.time() - t:.0f} s", flush=True); print("make:   ", {k: len(v["tri"]) for k, v in m.items()}, flush=True)


main()
