"""Rocks and tyres from CC0 scans (Poly Haven): Import/World/Rural/rocks/*.glb, small/tyre_*.glb. Usage: python rural_scans.py [name ...]

Fetches the scans (or takes them from Import/PolyHaven), lets Blender reduce them in the background without a window, grades their
colours towards the valley's grey and tan stone, stains them where they meet the soil and writes them with the package's own writer.
rock_1..5: 0.5 to 1.2 m, sunk 30 to 45 % into the ground (the origin is at the soil's level); rock_6: five cobbles of 0.12 to 0.35 m.
tyre_1: lying flat; tyre_2: half buried, leaning; tyre_3: two on a rusted rim's side."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Rural"))
HAVE = os.path.normpath(os.path.join(ROOT, "..", "..", "PolyHaven", "models"))
WORK = os.path.join(ROOT, "source", "scans")
BLENDER = os.environ.get("GLP_BLENDER", r"C:\_app\_tools\blender-4.5.15\blender.exe")
SCANS = ("boulder_01", "namaqualand_boulder_02", "namaqualand_boulder_05", "rock_moss_set_02", "namaqualand_stones_01", "old_tyre", "rusted_wheel_rim_01")
# scan, object (part of its name) or None for all, triangles to keep
PARTS = {"rock_a": ("boulder_01", None, 46000), "rock_b": ("namaqualand_boulder_02", None, 42000), "rock_c": ("namaqualand_boulder_05", None, 42000), "rock_d": ("rock_moss_set_02", "moss rock 12", 0),
         "rock_e": ("rock_moss_set_02", "moss rock 11.001", 0), "stone_1": ("namaqualand_stones_01", "realCap_Model_2.005", 11000), "stone_2": ("namaqualand_stones_01", "realCap_Model_2.003", 0),
         "stone_3": ("namaqualand_stones_01", "realCap_Model_2.002", 11000), "stone_4": ("namaqualand_stones_01", "realCap_Model_2.004", 0), "stone_5": ("namaqualand_stones_01", "realCap_Model_2.001", 0),
         "tyre": ("old_tyre", None, 0), "rim": ("rusted_wheel_rim_01", None, 0)}

try:
    import bpy
except ImportError:
    bpy = None


def model(name):
    """The scan's .gltf on this machine."""
    for base in (HAVE, os.path.join(ROOT, "source", "models")):
        f = os.path.join(base, name, name + "_2k.gltf")
        if os.path.exists(f):
            return f
    import urllib.request
    base = os.path.join(ROOT, "source", "models", name)
    head = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
    read = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=head), timeout=120).read()
    spec = json.loads(read("https://api.polyhaven.com/files/" + name))["gltf"]["2k"]["gltf"]
    os.makedirs(os.path.join(base, "textures"), exist_ok=True)
    for file, item in spec["include"].items():
        path = os.path.normpath(os.path.join(base, file))
        assert path.startswith(base), file
        with open(path, "wb") as f:
            f.write(read(item["url"]))
    with open(os.path.join(base, name + "_2k.gltf"), "wb") as f:
        f.write(read(spec["url"]))
    print("  fetched", name)
    return os.path.join(base, name + "_2k.gltf")


def reduce():
    """In Blender: one .npz per part (points, normals, UVs, triangles in glTF's axes)."""
    import numpy as np
    for part, (scan, which, keep) in PARTS.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=model(scan))
        found = [o for o in bpy.context.scene.objects if o.type == "MESH" and (which is None or which in (o.name, o.data.name))]
        assert found, (scan, which, [(o.name, o.data.name) for o in bpy.context.scene.objects])
        ps, ns, uvs, fs, base = [], [], [], [], 0
        for o in found:
            if keep:
                m = o.modifiers.new("less", "DECIMATE")
                m.ratio = min(1.0, keep / max(1, sum(len(q.data.loop_triangles) or len(q.data.polygons) for q in found)))
            g = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me = g.to_mesh()
            me.calc_loop_triangles()
            world = np.array(o.matrix_world)
            v = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", v)
            v = v.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
            loop = np.empty(len(me.loops), int); me.loops.foreach_get("vertex_index", loop)
            uv = np.empty(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv)
            cn = np.empty(len(me.loops) * 3); me.corner_normals.foreach_get("vector", cn)
            cn = cn.reshape(-1, 3) @ np.linalg.inv(world[:3, :3])
            tri = np.empty(len(me.loop_triangles) * 3, int); me.loop_triangles.foreach_get("loops", tri)
            key = np.concatenate([loop[:, None], np.round(uv.reshape(-1, 2) * 8192), np.round(cn * 32)], 1)
            _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
            ps.append(v[loop[first]]); ns.append(cn[first]); uvs.append(uv.reshape(-1, 2)[first]); fs.append(back.reshape(-1)[tri].reshape(-1, 3) + base)
            base += len(first)
        p, n, uv, f = np.concatenate(ps), np.concatenate(ns), np.concatenate(uvs), np.concatenate(fs)
        turn = lambda q: np.stack([q[:, 0], q[:, 2], -q[:, 1]], 1)
        os.makedirs(WORK, exist_ok=True)
        np.savez_compressed(os.path.join(WORK, part + ".npz"), p=turn(p), n=turn(n), uv=np.stack([uv[:, 0], 1 - uv[:, 1]], 1), f=f)
        print("scan", part, len(f), "triangles", (p.max(0) - p.min(0)).round(3).tolist(), flush=True)


def textures(only=None):
    """The scans' texture sets under the package's names, their colours graded: target mean (linear), saturation."""
    import numpy as np
    from PIL import Image
    out = os.path.join(ROOT, "textures")
    for name, scan, target, saturation in (("rock_a", "boulder_01", (0.255, 0.215, 0.175), 0.72), ("rock_b", "namaqualand_boulder_02", (0.235, 0.195, 0.155), 0.52), ("rock_c", "namaqualand_boulder_05", (0.330, 0.275, 0.210), 0.75),
                                           ("rock_d", "rock_moss_set_02", (0.215, 0.200, 0.158), 0.80), ("rock_s", "namaqualand_stones_01", (0.310, 0.260, 0.210), 0.80), ("tyre", "old_tyre", None, 0.9), ("rim", "rusted_wheel_rim_01", None, 1.0)):
        if only and name not in only:
            continue
        src = os.path.join(os.path.dirname(model(scan)), "textures", scan)
        im = np.asarray(Image.open(f"{src}_diff_2k.jpg").convert("RGB"), np.float32) / 255
        im = np.where(im <= 0.04045, im / 12.92, ((im + 0.055) / 1.055) ** 2.4)
        grey = im @ np.array([0.30, 0.59, 0.11], np.float32)
        im = grey[..., None] + (im - grey[..., None]) * saturation
        if target:
            im = im * (np.array(target, np.float32) / im.reshape(-1, 3).mean(0))
        im = np.clip(im, 0, 0.95)
        im = np.where(im <= 0.0031308, im * 12.92, 1.055 * np.maximum(im, 1e-9) ** (1 / 2.4) - 0.055)
        Image.fromarray((im * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, name + "_col.jpg"), quality=92)
        Image.open(f"{src}_nor_gl_2k.jpg").convert("RGB").save(os.path.join(out, name + "_nrm.jpg"), quality=92)
        if os.path.exists(f"{src}_arm_2k.jpg"):
            orm = Image.open(f"{src}_arm_2k.jpg").convert("RGB")
        else:
            r = Image.open(f"{src}_rough_2k.jpg").convert("L")
            orm = Image.merge("RGB", (Image.new("L", r.size, 255), r, Image.new("L", r.size, 0)))
        orm.save(os.path.join(out, name + "_orm.jpg"), quality=92)
        print("  texture", name)


def part(name):
    import numpy as np
    d = np.load(os.path.join(WORK, name + ".npz"))
    return d["p"].astype(float), d["n"].astype(float), d["uv"].astype(float), d["f"].astype(np.int64)


def rock(name, source, material, size, sink, turn, seed, keep=0.10):
    """One scan as a rock: its longest side `size` metres, the share `sink` of its height below the soil, stained at the line."""
    import numpy as np
    from rural_lib import Mesh, matrix, mix, noise, rotation, smooth, unit, write_glb
    p, n, uv, f = part(source)
    lo, hi = p.min(0), p.max(0)
    s = size / max(hi[0] - lo[0], hi[2] - lo[2])
    p = (p - ((lo[0] + hi[0]) / 2, lo[1] + sink * (hi[1] - lo[1]), (lo[2] + hi[2]) / 2)) * s
    r = rotation((0, 1, 0), turn)
    p, n = p @ r.T, unit(n @ r.T)
    # What is deep in the ground goes.
    f = f[(p[f][:, :, 1] > -keep).any(1)]
    used, back = np.unique(f, return_inverse=True)
    p, n, uv, f = p[used], n[used], uv[used], back.reshape(-1, 3)
    m = Mesh(name)
    g = noise(p, (7, 7, 7), seed, 3)
    low = 1 - smooth(-0.01, 0.10, p[:, 1] + 0.05 * g)
    c = mix(np.ones(3), np.array([0.74, 0.63, 0.50]), 0.75 * low)
    dust = smooth(0.6, 0.95, n[:, 1]) * np.clip(0.35 + 0.8 * noise(p, (4, 4, 4), seed + 1, 3), 0, 1)
    c = np.clip(c * (1 - 0.25 * low)[:, None] * (1 + 0.10 * dust)[:, None] * 0.92, 0, 1)
    m.add(material, p, f, n, uv, c, tag="rock")
    m.bake_ao(cell=0.02, reach=0.35, strength=0.55, floor=0.35)
    write_glb(os.path.join(ROOT, "rocks", name + ".glb"), m)


def cobbles(name, seed):
    """A handful of river cobbles in the grass."""
    import numpy as np
    from rural_lib import Mesh, mix, noise, rotation, smooth, unit, write_glb
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    for k, (at, size, sink) in enumerate((((0, 0), 0.34, 0.30), ((0.42, 0.13), 0.21, 0.35), ((-0.30, 0.34), 0.25, 0.42), ((0.18, -0.38), 0.16, 0.25), ((-0.46, -0.16), 0.13, 0.30))):
        p, n, uv, f = part(f"stone_{k + 1}")
        lo, hi = p.min(0), p.max(0)
        s = size / max(hi - lo)
        r = rotation((0, 1, 0), rng.uniform(0, 360)) @ rotation((1, 0, 0), rng.normal(0, 7))
        p = ((p - (lo + hi) / 2) * s) @ r.T
        n = unit(n @ r.T)
        h = p[:, 1].max() - p[:, 1].min()
        p = p + (at[0], -p[:, 1].min() - sink * h, at[1])
        low = 1 - smooth(-0.01, 0.045, p[:, 1] + 0.02 * noise(p, (12, 12, 12), seed + k, 2))
        c = mix(np.ones(3), np.array([0.72, 0.61, 0.48]), 0.7 * low) * (1 - 0.25 * low)[:, None] * rng.uniform(0.8, 1.0)
        m.add("W_Rural_RockS", p, f, n, uv, c, tag="rock")
    m.bake_ao(cell=0.012, reach=0.15, strength=0.6, floor=0.35)
    write_glb(os.path.join(ROOT, "rocks", name + ".glb"), m)


def tyre(name, seed, places, rim=None):
    """Old tyres; places: (position, turn about x, turn about y, scale) each."""
    import numpy as np
    from rural_lib import Mesh, mix, noise, rotation, smooth, unit, write_glb
    m = Mesh(name)
    for k, (source, material, (at, tilt, turn, s)) in enumerate([("tyre", "W_Rural_Tyre", q) for q in places] + [("rim", "W_Rural_Rim", q) for q in (rim or ())]):
        p, n, uv, f = part(source)
        lo, hi = p.min(0), p.max(0)
        r = rotation((0, 1, 0), turn) @ rotation((1, 0, 0), tilt)
        p = ((p - (lo + hi) / 2) * s) @ r.T + at
        n = unit(n @ r.T)
        g = noise(p, (9, 9, 9), seed + k, 3)
        k_ = np.clip(0.55 * (1 - smooth(0.0, 0.16, p[:, 1] + 0.05 * g)) + 0.30 * smooth(0.5, 0.95, n[:, 1]) * (0.6 + 0.7 * g), 0, 0.85)
        # Dust is lighter than rubber, so the vertex colour alone cannot make it: the scan is lifted and the clean parts held down.
        c = mix(np.array([0.62, 0.62, 0.62]), np.array([1.0, 0.90, 0.76]), k_) if source == "tyre" else np.ones((len(p), 3)) * 0.95
        m.add(material, p, f, n, uv, c, tag=source)
    m.bake_ao(cell=0.012, reach=0.25, strength=0.7, floor=0.3)
    write_glb(os.path.join(ROOT, "small", name + ".glb"), m)


THINGS = {
    "rock_1": lambda n: rock(n, "rock_a", "W_Rural_RockA", 1.18, 0.40, 20, 1),
    "rock_2": lambda n: rock(n, "rock_b", "W_Rural_RockB", 1.05, 0.36, -35, 2),
    "rock_3": lambda n: rock(n, "rock_c", "W_Rural_RockC", 0.84, 0.30, 100, 3),
    "rock_4": lambda n: rock(n, "rock_d", "W_Rural_RockD", 0.72, 0.42, 60, 4),
    "rock_5": lambda n: rock(n, "rock_e", "W_Rural_RockD", 0.52, 0.45, -80, 5),
    "rock_6": lambda n: cobbles(n, 6),
    "tyre_1": lambda n: tyre(n, 11, [((0, 0.080, 0), 93, 40, 1.10)]),
    "tyre_2": lambda n: tyre(n, 12, [((0, 0.150, 0), -13, 25, 1.18)]),
    "tyre_3": lambda n: tyre(n, 13, [((0, 0.082, 0), 91, 10, 1.12), ((0.09, 0.250, 0.05), 96, 75, 1.05)], rim=[((0.60, 0.070, 0.16), 101, 30, 1.0)]),
}

if __name__ == "__main__":
    if bpy is not None:
        reduce()
        sys.exit(0)
    import site
    for path in (HERE, site.getusersitepackages()):
        if path not in sys.path:
            sys.path.append(path)
    print("scans")
    wanted = [a for a in sys.argv[1:]]
    for name in SCANS:
        model(name)
    if not wanted or not all(os.path.exists(os.path.join(WORK, k + ".npz")) for k in PARTS):
        r = subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "3", "--python", os.path.abspath(__file__)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        print("\n".join("  " + q for q in r.stdout.splitlines() if q.startswith("scan ")))
        if r.returncode:
            print(r.stdout[-3000:], r.stderr[-3000:])
            sys.exit(r.returncode)
        textures()
    for name, make in THINGS.items():
        if not wanted or name in wanted:
            make(name)
