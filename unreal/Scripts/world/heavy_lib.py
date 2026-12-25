"""What the traffic's truck and school bus are built with, for Blender 4.5 in the background (heavy_truck.py, heavy_bus.py): blender --background --factory-startup --python heavy_<key>.py

The solids come from cabin_lib.py (Geo, loft, panel, sweep, lathe ...). New here: looks that weather, the chassis and the front end both vehicles stand on, wheels, lamps, mirrors, and a file
in the form the level's cars have (cars_prepare.py's), so that the game's own code for the traffic moves, lights and copies them without knowing that they are no cars.

Axes while building: metres, x right, y forward from the front axle, z up from the road. The export moves the origin to the middle of the vehicle's length, RIDE over the road, which is
where the simulation carries its drones (Traffic.RideHeight).

A LOOK is a surface's colour (linear), roughness, and how it ages. All looks of one kind (paint, matt, metal) are one material in the engine: the whole colour, dust and rust included, stands
in the vertex colours, the roughness in their alpha (heavy.py has the materials). So a vehicle has as many looks as it likes and seven materials."""
import json
import math
import os
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from cabin_lib import *  # noqa: E402,F403
from cabin_lib import _object, _weld  # noqa: E402

OUT = os.path.join(UNREAL, "Import", "World", "Heavy")
WORK = os.environ.get("GLP_HEAVY_WORK") or os.path.join(OUT, "_src")    # where the previews go
RIDE = 0.61
FINEST = 0.15                                                      # no piece is cut finer than this after its making: the makers have their own steps
DUST, RUST = np.array((0.27, 0.225, 0.175)), np.array((0.125, 0.045, 0.017))


def say(*words):
    print("[heavy]", *words, flush=True)


# === noise ==============================================================================================================================================================
def _hash(i):
    """Three whole numbers a row to one in 0..1."""
    q = (i[:, 0] * 73856093) ^ (i[:, 1] * 19349663) ^ (i[:, 2] * 83492791)
    q = (q ^ (q >> 13)) * 1274126177
    return ((q ^ (q >> 16)) & 0xFFFF) / 65535.0


def noise3(P, size, seed=0, octaves=3):
    """Smooth value noise, 0..1, mean 0.5; size: metres from bump to bump (one number or one an axis)."""
    total, weight = 0.0, 0.0
    for k in range(octaves):
        q = np.asarray(P) / (np.asarray(size, float) / 2 ** k) + 17.31 * (seed + 5 * k)
        i = np.floor(q).astype(np.int64)
        f = q - i
        f = f * f * (3 - 2 * f)
        v = np.zeros(len(q))
        for c in range(8):
            o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
            v += np.prod(np.where(o, f, 1 - f), 1) * _hash(i + o + seed * 7919)
        total, weight = total + v / 1.7 ** k, weight + 1 / 1.7 ** k
    return total / weight


def ramp(x, a, b):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mixed(a, b, t):
    return a + (b - a) * np.asarray(t)[:, None]


# === looks ==============================================================================================================================================================
LOOKS = {}


def look(name, kind, colour, rough, fade=0.0, chips=0.0, rust=0.0, dust=1.0, bare=None):
    """kind: paint (under a clear coat), worn (paint that is scratched and knocked about), matt, metal, or a material of its own (glass, lens, print ...). fade: how much the sun has bleached what looks up; chips: how much of the edges has lost its
    paint; rust: how much of it rusts; dust: how much road dust lies on it (1: a vehicle that works); bare: what shows where the paint is gone (the metal under it)."""
    LOOKS[name] = dict(kind=kind, colour=np.array(colour, float) * np.ones(3), rough=rough, fade=fade, chips=chips, rust=rust, dust=dust, bare=RUST if bare is None else np.array(bare, float))


look("frame", "matt", 0.030, 0.62, chips=0.5, rust=0.35, dust=1.5)                            # chassis black, never washed
look("black", "matt", 0.030, 0.55, dust=0.8)                                                 # plastic, painted brackets
look("dark", "matt", 0.012, 0.90, dust=0.2)                                                  # openings
look("rubber", "matt", 0.030, 0.82, dust=0.9)
look("tyre", "matt", 0.028, 0.86, dust=1.6)
look("steel", "metal", (0.42, 0.41, 0.40), 0.42, rust=0.15, dust=0.7)
look("chrome", "metal", (0.62, 0.63, 0.64), 0.10, rust=0.03, dust=0.45)
look("polished", "metal", (0.60, 0.60, 0.59), 0.24, dust=0.5)                                # stainless and aluminium that is wiped now and then
look("tread", "metal", (0.44, 0.44, 0.43), 0.40, dust=0.9)                                   # chequer plate
look("cast", "matt", (0.060, 0.050, 0.042), 0.80, rust=0.55, dust=1.4)                       # axles, housings
look("mirror", "metal", 0.80, 0.03, dust=0.1)
look("vinyl", "matt", (0.050, 0.042, 0.034), 0.60, dust=0.3)
look("white", "paint", (0.62, 0.61, 0.57), 0.35, chips=0.4, rust=0.25)
look("legend", "matt", 0.60, 0.5, dust=0.5)
look("lining", "matt", (0.30, 0.285, 0.25), 0.85, dust=0.2)
look("glass", "GLP_Glass", 0.14, 0.03, dust=0.0)
look("lens", "GLP_Lens", 0.55, 0.03, dust=0.0)
look("red_lens", "GLP_Brake", (0.42, 0.006, 0.004), 0.08, dust=0.0)
look("amber", "H_Amber", (0.62, 0.150, 0.006), 0.12, dust=0.0)
look("red_mark", "H_Red", (0.42, 0.006, 0.004), 0.12, dust=0.0)

KIND = {"paint": "H_Paint", "worn": "H_Worn", "matt": "H_Matt", "metal": "H_Metal"}


# === the vehicle ========================================================================================================================================================
class Vehicle:
    """The store: add() puts pieces into a node (Body, Glass, Inside, Wheel0-3 round their hubs); finish() ages, bakes and writes."""

    def __init__(self, key, front, rear, seed=1):
        self.key, self.front, self.rear, self.seed = key, front, rear, seed                    # front, rear: y of the vehicle's ends
        self.middle = (front + rear) / 2
        self.nodes, self.hubs, self.sockets, self.pictures, self.stains, self.signs = {}, {}, {}, {}, [], []

    def add(self, node, geo, size=0.05, angle=38.0):
        """size: the longest edge left in it; the ageing is stored at the points, so big plain skins need them."""
        g = geo.sound()
        if len(g.T):
            g = g.split(max(size, FINEST))
            self.nodes.setdefault(node, []).append((g, angle))
            if len(g.T) > 6000:
                say(f"  {len(g.T):6} triangles in one piece of {node}: {', '.join(g.names)} (line {sys._getframe(1).f_lineno})")
        return geo

    def both(self, node, geo, **kw):
        """A piece and its mirror image on the other side."""
        self.add(node, geo, **kw)
        self.add(node, geo.mirror(0), **kw)

    def wheel(self, index, hub, geo, size=0.05):
        """A turning wheel: geo round its own hub, the axle along x."""
        self.hubs[index] = np.array(hub, float)
        self.add(f"Wheel{index}", geo, size=size)

    def socket(self, name, at):
        self.sockets[name] = np.array(at, float)

    def write(self, words, size, f, ink="print", stretch=1.0, reach=0.10):
        """Sign-writing: a line of capitals `size` high about the middle of a frame, stretch times as wide as the alphabet is drawn, in the colour of the look `ink`. It is no geometry: the paint's
        own material draws it (heavy.py) from a picture (heavy_letters.py) on every painted surface within `reach` of the frame's plane, over seams and rivets as a brush would. Letters cut out of
        thin triangles fell apart from fifteen metres, where Nanite simplifies them."""
        self.signs.append((words, size, stretch, reach, LOOKS[ink]["colour"].tolist(), np.array(f, float)))

    def stain(self, at, radius, length, amount=1.0, colour=None):
        """A run of rust (or of another colour) down from a place."""
        self.stains.append((np.array(at, float), radius, length, amount, RUST if colour is None else np.array(colour, float)))

    # --- ageing, baking, writing
    def finish(self, samples=5, write=True):
        t0 = time.time()
        made = {}
        for name, pieces in self.nodes.items():
            parts = []
            for g, angle in pieces:
                pick, T, N = g.normals(angle)
                parts.append((g, pick, T, N))
            at, P, N, UV, C, A, T, M, names = 0, [], [], [], [], [], [], [], []
            for g, pick, t, n in parts:
                to = []
                for x in g.names:
                    if x not in names:
                        names.append(x)
                    to.append(names.index(x))
                P.append(g.P[pick]); UV.append(g.UV[pick]); C.append(g.C[pick]); A.append(g.A[pick]); N.append(n); T.append(t + at); M.append(np.array(to)[g.M]); at += len(pick)
            made[name] = dict(P=np.vstack(P), UV=np.vstack(UV), C=np.vstack(C), A=np.vstack(A), N=np.vstack(N), T=np.vstack(T), M=np.concatenate(M), names=names)
        say(f"{self.key}: {len(made)} nodes, {sum(len(m['T']) for m in made.values())} triangles, {time.time() - t0:.0f} s")
        self._bake(made, samples)
        for name, m in made.items():
            self._age(name, m)
        self.made = made
        if write:
            path = self._write(made)
            self._write_signs()
            say(f"{self.key}: {path} ({os.path.getsize(path) / 1e6:.1f} MB), {time.time() - t0:.0f} s in all")
        for name, m in sorted(made.items()):
            say(f"  {name:10} {len(m['T']):7} triangles  {', '.join(m['names'])}")
        return made

    def _placed(self, name, m):
        return m["P"] + self.hubs[int(name[5])] if name.startswith("Wheel") else m["P"]

    def _bake(self, made, samples):
        """Occlusion at every point, wide (0.7 m) and close (0.07 m), by Cycles on the processor; the road is part of it."""
        for m in made.values():
            m["O"] = np.ones((len(m["P"]), 2))
        if not samples:
            return
        scene = bpy.context.scene
        scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", samples
        scene.cycles.use_adaptive_sampling = False
        scene.render.bake.margin = 0
        mat = bpy.data.materials.new("Occlusion")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out, emit, mix = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeCombineColor")
        for i, r in enumerate((0.7, 0.07)):
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.samples, ao.inputs["Distance"].default_value = 6, r
            nt.links.new(ao.outputs["AO"], mix.inputs[i])
        nt.links.new(mix.outputs[0], emit.inputs[0])
        nt.links.new(emit.outputs[0], out.inputs[0])
        group = [n for n in made if n != "Glass"]
        P = np.vstack([self._placed(n, made[n]) for n in group])
        N = np.vstack([made[n]["N"] for n in group])
        at = np.r_[0, np.cumsum([len(made[n]["P"]) for n in group])]
        T = np.vstack([made[n]["T"] + a for n, a in zip(group, at)])
        ob = _object("Bake", P, T, N)
        ob.data.materials.append(mat)
        road = _object("Road", [(-9, -14, 0), (9, -14, 0), (9, 9, 0), (-9, 9, 0)], [(0, 1, 2), (0, 2, 3)])
        layer = ob.data.color_attributes.new("O", "FLOAT_COLOR", "POINT")
        ob.data.color_attributes.active_color = layer
        bpy.context.view_layer.update()
        for o in bpy.context.view_layer.objects:
            o.select_set(o is ob)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.bake(type="EMIT", target="VERTEX_COLORS")
        c = np.empty(len(P) * 4, np.float32)
        layer.data.foreach_get("color", c)
        c = c.reshape(-1, 4)[:, :2].astype(float)
        e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        for _ in range(2):
            total, count = np.zeros_like(c), np.zeros(len(P))
            for a, b in ((0, 1), (1, 0)):
                np.add.at(total, e[:, a], c[e[:, b]])
                np.add.at(count, e[:, a], 1)
            c = 0.5 * c + 0.5 * total / np.maximum(count, 1)[:, None]
        w = _weld(np.round(P / 1e-5) * 1e-5 + np.round(N) * 0.01)
        c = (np.stack([np.bincount(w, c[:, k]) for k in range(2)], 1) / np.bincount(w)[:, None])[w]
        for n, a, b in zip(group, at[:-1], at[1:]):
            made[n]["O"] = c[a:b]
        bpy.data.objects.remove(ob)
        bpy.data.objects.remove(road)

    def _age(self, name, m):
        """The colour each point ends up with, and its roughness: sun, chips, rust, runs, dust."""
        P, N, T, n = self._placed(name, m), m["N"], m["T"], len(m["P"])
        s = self.seed
        of = np.zeros(n, np.int64)
        of[T.ravel()] = np.repeat(m["M"], 3)
        row = lambda key: np.array([LOOKS[x][key] for x in m["names"]])[of]
        colour, rough, fade, chips, rust, dusty, bare = (row(k) for k in ("colour", "rough", "fade", "chips", "rust", "dust", "bare"))
        paint = np.array([LOOKS[x]["kind"] in ("paint", "worn") for x in m["names"]])[of]
        dusty, worn = dusty * m["A"][:, 0], m["A"][:, 1]
        # Edges: how the normals open along the triangles' sides.
        e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        d = P[e[:, 1]] - P[e[:, 0]]
        bend = ((N[e[:, 1]] - N[e[:, 0]]) * d).sum(1) / np.maximum((d * d).sum(1), 1e-10)
        curve = (np.bincount(e[:, 0], bend, n) + np.bincount(e[:, 1], bend, n)) / np.maximum(np.bincount(e[:, 0], minlength=n) + np.bincount(e[:, 1], minlength=n), 1)
        edge = np.clip(curve * 0.004, 0, 1)
        up, close, wide = np.clip(N[:, 2], 0, 1), 1 - m["O"][:, 1], 1 - m["O"][:, 0]
        big, mid, fine = noise3(P, 0.9, s, 3), noise3(P, 0.22, s + 1, 3), noise3(P, 0.05, s + 2, 2)
        c = colour * m["C"]
        runs = noise3(P, (0.20, 0.20, 1.6), s + 9, 3) - 0.5
        c = c * (1 + 0.34 * runs * np.clip(dusty, 0, 1.4) * (1 - up))[:, None]
        # The sun: what looks up goes chalky, in patches.
        t = fade * (0.25 + 0.75 * up ** 0.7) * (0.55 + 0.9 * (big - 0.5) + 0.5 * (mid - 0.5))
        grey = c.mean(1)
        c = mixed(c, 0.62 * c + 0.38 * (grey * 1.35)[:, None] + 0.02, np.clip(t, 0, 1))
        r = rough + 0.35 * np.clip(t, 0, 1) * paint
        # Chips along the edges and a few in the flats, their rims rusty; rust creeps out of the corners.
        lost = chips * worn * (ramp(edge * (0.5 + fine) + 0.25 * mid, 0.45, 0.75) + ramp(fine + 0.35 * mid, 1.02, 1.12))
        c = mixed(c, bare * (0.75 + 0.5 * fine)[:, None], np.clip(lost, 0, 1))
        eaten = rust * worn * ramp(0.55 * mid + 0.45 * fine + 0.55 * close + 0.25 * (N[:, 2] < -0.3), 0.66, 0.92)
        c = mixed(c, RUST * (0.6 + 0.8 * fine)[:, None], np.clip(eaten, 0, 1))
        for at, radius, length, amount, tone in self.stains:
            q = P - at
            down = np.clip(-q[:, 2] / length, 0, 1)
            wide_ = radius * (1 + 0.8 * down) * (0.75 + 0.5 * mid)
            t = amount * np.exp(-((q[:, 0] ** 2 + q[:, 1] ** 2) / wide_ ** 2)) * (q[:, 2] < radius) * (1 - down) ** 1.3 * (0.55 + 0.9 * fine)
            c = mixed(c, tone, np.clip(t, 0, 0.85))
            lost = np.maximum(lost, t * 0.6)
        # Road dust: a little everywhere, more low down, behind the wheels, in the corners and on what looks up. (The materials add the finest of it.)
        low = ramp(P[:, 2], 1.35, 0.25)
        wake = sum(np.exp(-(((P[:, 1] - y) / 0.55) ** 2 + ((P[:, 2] - 0.55) / 0.55) ** 2)) for y in {round(h[1] - 0.75, 2) for h in self.hubs.values()}) if not name.startswith("Wheel") else 0.25
        lies = dusty * (0.035 + 0.33 * low * (0.35 + 0.9 * mid) + 0.40 * wake * (0.4 + 0.8 * mid) + 0.16 * up ** 2 * (0.35 + big) + 0.25 * close * (0.3 + mid))
        lies = np.clip(lies * (0.65 + 0.7 * fine), 0, 0.88)
        c = mixed(c, DUST * (0.80 + 0.4 * big)[:, None], lies)
        matt = np.clip(np.maximum(lies * 1.1, np.maximum(lost, eaten)), 0, 1)
        r = np.clip(r + (0.88 - r) * matt, 0.03, 0.97)
        # What Lumen does not see at this size: gaps and undersides a little darker.
        c = c * (1 - 0.45 * close * (1 - 0.4 * up))[:, None]
        m["colour"], m["rough"] = np.clip(c, 0, 1), r

    def _write_signs(self):
        """Import/World/Heavy/signs_<key>.json and its sheet: the sign-writing in the engine's frame of the vehicle (centimetres, y to the back)."""
        path = os.path.join(OUT, f"signs_{self.key}.json")
        if not self.signs:
            if os.path.exists(path):
                os.remove(path)
            return
        turned = lambda v: [round(float(v[0]), 6), round(-float(v[1]), 6), round(float(v[2]), 6)]
        origin = np.array([0.0, self.middle, RIDE])
        lines = [dict(words=words, size=size, stretch=stretch, reach=reach * 100.0, ink=ink, at=turned((f[:3, 3] - origin) * 100.0), right=turned(f[:3, 0]), up=turned(f[:3, 1]), out=turned(f[:3, 2]))
                 for words, size, stretch, reach, ink, f in self.signs]
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"signs": lines}, f, indent=1)
        r = subprocess.run(["python", os.path.join(HERE, "heavy_letters.py"), path], check=True, capture_output=True, text=True, env={k: v for k, v in os.environ.items() if not k.startswith("PYTHON")})
        say(f"{self.key}: {r.stdout.strip()}")

    def _write(self, made):
        """Import/World/Heavy/<key>.glb: PlayerCar with ModelBody (Mdl_...), Wheel0-3 with Spin, the lamps' sockets."""
        os.makedirs(OUT, exist_ok=True)
        doc = {"asset": {"version": "2.0", "generator": "heavy_lib"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "PlayerCar", "children": []}, {"name": "ModelBody", "children": []}],
               "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [{"byteLength": 0}]}
        doc["nodes"][0]["children"].append(1)
        blob, slots = bytearray(), {}
        origin = np.array([0.0, self.middle, RIDE])

        def view(data, target=None):
            blob.extend(b"\0" * (-len(blob) % 4))
            v = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
            if target:
                v["target"] = target
            doc["bufferViews"].append(v)
            blob.extend(data)
            return len(doc["bufferViews"]) - 1

        def put(a, kind, component, target, bounds=False, normalized=False):
            a = np.ascontiguousarray(a)
            q = {"bufferView": view(a.tobytes(), target), "componentType": component, "count": len(a), "type": kind}
            if bounds:
                q["min"], q["max"] = a.min(0).tolist(), a.max(0).tolist()
            if normalized:
                q["normalized"] = True
            doc["accessors"].append(q)
            return len(doc["accessors"]) - 1

        def slot(look_name, inside=False):
            k = LOOKS[look_name]
            name = "H_Inside" if inside and k["kind"] == "matt" else KIND.get(k["kind"], k["kind"])
            if name not in slots:
                flat = name not in KIND.values() and name != "H_Inside"
                m = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*(float(v) for v in (k["colour"] if flat else np.ones(3))), 1.0], "metallicFactor": 1.0 if name == "H_Metal" else 0.0,
                                                            "roughnessFactor": float(k["rough"]) if flat else 0.6}}
                if name in self.pictures:
                    m["pbrMetallicRoughness"]["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
                    for part, image in self.pictures[name].items():
                        for key in ("images", "textures", "samplers"):
                            doc.setdefault(key, [])
                        if not doc["samplers"]:
                            doc["samplers"].append({"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071})
                        doc["images"].append({"name": f"{self.key}_{part}", "bufferView": view(image), "mimeType": "image/png" if image[:4] == b"\x89PNG" else "image/jpeg"})
                        doc["textures"].append({"source": len(doc["images"]) - 1, "sampler": 0})
                        at = {"index": len(doc["textures"]) - 1}
                        if part == "base":
                            m["pbrMetallicRoughness"]["baseColorTexture"] = at
                        elif part == "orm":
                            m["pbrMetallicRoughness"].update(metallicRoughnessTexture=at, metallicFactor=1.0, roughnessFactor=1.0)
                        elif part == "normal":
                            m["normalTexture"] = at
                    m["extensions"] = {"KHR_materials_specular": {"specularFactor": self.film}}        # the reflecting sheeting's film mirrors less than plastic (car_plates.py)
                    doc["extensionsUsed"] = ["KHR_materials_specular"]
                if name in ("GLP_Glass", "GLP_Lens"):
                    m["alphaMode"] = "BLEND"
                    m["pbrMetallicRoughness"]["baseColorFactor"][3] = 0.3
                    m["doubleSided"] = True
                doc["materials"].append(m)
                slots[name] = len(doc["materials"]) - 1
            return slots[name]

        def node(name, parent, **kw):
            doc["nodes"].append({"name": name, **kw})
            doc["nodes"][parent].setdefault("children", []).append(len(doc["nodes"]) - 1)
            return len(doc["nodes"]) - 1

        for name, m in sorted(made.items()):
            spin = name.startswith("Wheel")
            P = m["P"] if spin else m["P"] - origin
            P, N = to_gltf(P), to_gltf(m["N"])
            groups = {}
            for i, x in enumerate(m["names"]):
                if (m["M"] == i).any():
                    groups.setdefault(slot(x, name == "Inside"), []).append(i)
            primitives = []
            for material, which in groups.items():
                t = m["T"][np.isin(m["M"], which)]
                used, t = np.unique(t, return_inverse=True)
                clear = doc["materials"][material]["name"].startswith("GLP_G") or doc["materials"][material]["name"].startswith("GLP_L")
                rgba = np.c_[m["colour"][used], m["rough"][used]] if not clear else np.ones((len(used), 4))
                primitives.append({"attributes": {"POSITION": put(P[used].astype(np.float32), "VEC3", 5126, 34962, True), "NORMAL": put(unit(N[used]).astype(np.float32), "VEC3", 5126, 34962),
                                                  "TEXCOORD_0": put(m["UV"][used].astype(np.float32), "VEC2", 5126, 34962), "COLOR_0": put(rgba.astype(np.float32), "VEC4", 5126, 34962)},
                                   "indices": put(t.reshape(-1, 1).astype(np.uint32), "SCALAR", 5125, 34963), "material": material})
            label = {"Body": "Mdl_Body", "Glass": "Mdl_Glass_Body", "Inside": "Mdl_Inside"}.get(name, f"Mdl_{name}")
            doc["meshes"].append({"name": label, "primitives": primitives})
            if spin:
                hub = node(name, 0, translation=to_gltf(self.hubs[int(name[5])] - origin).tolist())
                node(label, node("Spin", hub), mesh=len(doc["meshes"]) - 1)
            else:
                node(label, 1, mesh=len(doc["meshes"]) - 1)
        for name, at in self.sockets.items():
            node(name, 0, translation=to_gltf(at - origin).tolist())
        blob.extend(b"\0" * (-len(blob) % 4))
        doc["buffers"][0]["byteLength"] = len(blob)
        head = json.dumps(doc, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        path = os.path.join(OUT, f"{self.key}.glb")
        with open(path + ".new", "wb") as file:
            file.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(head) + 8 + len(blob)) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
        os.replace(path + ".new", path)
        return path


# === a look at it in Blender ============================================================================================================================================
def views(car, shots, size=(1120, 630), samples=24, sun=(35, 215), exposure=-0.4):
    """Pictures of the finished vehicle under a clear sky, on the processor, to judge shapes: shots {name: (camera, target, degrees)} in the building axes -> <work>/look/<key>_<name>.png."""
    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", samples
    scene.cycles.use_denoising, scene.cycles.max_bounces = True, 5
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.view_settings.view_transform, scene.view_settings.exposure = "AgX", exposure
    world = bpy.data.worlds.new("Sky")
    scene.world, world.use_nodes = world, True
    sky = world.node_tree.nodes.new("ShaderNodeTexSky")
    sky.sky_type, sky.sun_elevation, sky.sun_rotation, sky.sun_intensity, sky.altitude = "NISHITA", math.radians(sun[0]), math.radians(sun[1]), 0.35, 2000
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.16
    world.node_tree.links.new(sky.outputs[0], world.node_tree.nodes["Background"].inputs[0])

    def plain(name, colour, rough, metal=0.0, coat=0.0, alpha=1.0, vertex=False, glow=0.0, image=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = (*colour, 1), rough, metal
        b.inputs["Coat Weight"].default_value, b.inputs["Coat Roughness"].default_value, b.inputs["Alpha"].default_value = coat, 0.05, alpha
        if vertex:
            a = m.node_tree.nodes.new("ShaderNodeAttribute")
            a.attribute_name = "Look"
            m.node_tree.links.new(a.outputs["Color"], b.inputs["Base Color"])
            m.node_tree.links.new(a.outputs["Alpha"], b.inputs["Roughness"])
            if coat:
                q = m.node_tree.nodes.new("ShaderNodeMapRange")
                q.inputs[1].default_value, q.inputs[2].default_value, q.inputs[3].default_value, q.inputs[4].default_value = 0.45, 0.85, coat, 0.0
                m.node_tree.links.new(a.outputs["Alpha"], q.inputs[0])
                m.node_tree.links.new(q.outputs[0], b.inputs["Coat Weight"])
        if image:
            i = m.node_tree.nodes.new("ShaderNodeTexImage")
            i.image = bpy.data.images.load(image)
            m.node_tree.links.new(i.outputs[0], b.inputs["Base Color"])
        return m
    looks = {"H_Paint": plain("H_Paint", (1, 1, 1), 0.4, coat=1.0, vertex=True), "H_Worn": plain("H_Worn", (1, 1, 1), 0.5, coat=0.6, vertex=True), "H_Matt": plain("H_Matt", (1, 1, 1), 0.6, vertex=True), "H_Metal": plain("H_Metal", (1, 1, 1), 0.3, metal=1.0, vertex=True),
             "GLP_Glass": plain("Glass", (0.02, 0.025, 0.022), 0.02, alpha=0.32), "GLP_Lens": plain("Lens", (0.4, 0.4, 0.4), 0.02, alpha=0.18)}
    keep = []
    for name, m in car.made.items():
        ob = _object("View_" + name, car._placed(name, m), m["T"], m["N"])
        layer = ob.data.color_attributes.new("Look", "FLOAT_COLOR", "POINT")
        layer.data.foreach_set("color", np.c_[m["colour"], m["rough"]].astype(np.float32).ravel())
        uv = ob.data.uv_layers.new(name="UV")
        uv.data.foreach_set("uv", (m["UV"][m["T"].ravel()] * (1, -1) + (0, 1)).astype(np.float32).ravel())
        index = []
        for x in m["names"]:
            k = LOOKS[x]
            kind = KIND.get(k["kind"], k["kind"])
            if kind not in looks:
                picture = car.pictures.get(kind, {}).get("base")
                file = None
                if picture:
                    os.makedirs(f"{WORK}/work", exist_ok=True)
                    file = f"{WORK}/work/{car.key}_{kind}." + ("png" if picture[:4] == b"\x89PNG" else "jpg")
                    open(file, "wb").write(picture)
                looks[kind] = plain(kind, k["colour"], k["rough"], image=file)
            ob.data.materials.append(looks[kind])
            index.append(len(ob.data.materials) - 1)
        ob.data.polygons.foreach_set("material_index", np.array(index, np.int32)[m["M"]])
        keep.append(ob)
    road = _object("Road", [(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [(0, 1, 2), (0, 2, 3)])
    road.data.materials.append(plain("Road", (0.085, 0.082, 0.078), 0.9))
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, "VERTICAL"
    os.makedirs(WORK + "/look", exist_ok=True)
    for name, (at, to, degrees) in shots.items():
        t0 = time.time()
        camera.location = at
        camera.rotation_euler = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
        camera.data.angle_y = math.radians(degrees)
        scene.render.filepath = f"{WORK}/look/{car.key}_{name}.png"
        bpy.ops.render.render(write_still=True)
        say(f"view {name}: {time.time() - t0:.0f} s")


# === simple solids ======================================================================================================================================================
def box(lo, hi, r=0.004, mat="frame", step=0.08):
    """A box between two corners, its edges broken by r, its faces in fields of about `step` (Geo.split makes slivers of a long thin face)."""
    lo, hi = np.minimum(lo, hi).astype(float), np.maximum(lo, hi).astype(float)
    r = min(r, 0.45 * float((hi - lo).min()))
    line = [np.linspace(lo[a] + r, hi[a] - r, max(1, math.ceil((hi[a] - lo[a] - 2 * r) / step)) + 1) for a in range(3)]
    n = [len(q) for q in line]
    P, T, at, count = [], [], {}, 0

    def quads(k):
        """Triangles of a field of point numbers, shape (m, n)."""
        q = np.stack([k[:-1, :-1], k[1:, :-1], k[1:, 1:], k[:-1, 1:]], -1).reshape(-1, 4)
        T.append(np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]))
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        for side, x in ((0, lo[a]), (1, hi[a])):
            q = np.empty((n[b], n[c], 3))
            q[..., a], q[..., b], q[..., c] = x, line[b][:, None], line[c][None, :]
            k = np.arange(count, count + n[b] * n[c]).reshape(n[b], n[c])
            P.append(q.reshape(-1, 3))
            at[a, side], count = k, count + k.size
            quads(k)
    for a in range(3):                                                         # the edges along a: between a side of b's faces and one of c's
        b, c = (a + 1) % 3, (a + 2) % 3
        for u in (0, 1):
            for v in (0, 1):
                quads(np.stack([at[b, u][-v, :], at[c, v][:, -u]]))            # b's field runs over (c, a), c's over (a, b)
    corner = [[at[0, i][-j, -k], at[1, j][-k, -i], at[2, k][-i, -j]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    P, T = np.vstack(P), np.vstack(T + [np.array(corner)])
    q = P[T]
    turned = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * (q.mean(1) - (lo + hi) / 2)).sum(1) < 0
    T[turned] = T[turned][:, ::-1]
    return Geo(P, T, mat=mat).boxed()


def tilted(size, f, r=0.004, mat="frame"):
    """A box of a size (w, h, d) round the origin of a frame."""
    h = np.array(size, float) / 2
    return box(-h, h, r, mat).at(f)


def girder(path, h, w, t, mat="frame", open_to=1, up=(0, 0, 1), step=None):
    """A channel section h high and w wide of plate t along a path; its open side to the right of the way (open_to 1) or to the left."""
    k = open_to
    sec = np.array([(0, -h / 2), (k * w, -h / 2), (k * w, -h / 2 + t), (k * t, -h / 2 + t), (k * t, h / 2 - t), (k * w, h / 2 - t), (k * w, h / 2), (0, h / 2)])
    return sweep(path, sec, up=up, step=step, mat=mat)


def turned_x(profile, at, sides=32, mat="cast", way=1):
    """A turned part whose axis runs along x (way 1: its z points to +x); profile as lathe's."""
    return lathe(profile, sides=sides, mat=mat).at(frame(at, out=(way, 0, 0), up=(0, 0, 1)))


def hexagon(r, h, mat="steel"):
    """A nut's or a bolt's head on z = 0."""
    a = np.radians(np.arange(6) * 60.0)
    o = np.stack([np.cos(a), np.sin(a)], 1) * r
    return taper(o, o * 0.96, h, edge=r * 0.12, arc=1, mat=mat)


def ring_of(piece, radius, count, start=0.0):
    """Copies of a piece on a circle round z, each turned with it (made at the right, x = radius)."""
    return Geo.join([piece.move(x=radius).turn(start + 360.0 * k / count) for k in range(count)])


# === wheels =============================================================================================================================================================
TYRE_R, TYRE_W = 0.515, 0.137                                    # a 10.00 R 20: 1.03 m over the tread, 274 mm wide where it bulges


def tyre(lugs=0, sides=72):
    """A truck tyre in face coordinates (its axis z): ribs round it (lugs 0) or blocks to the shoulders (that many)."""
    R, W = TYRE_R, TYRE_W
    side = [(0.262, 0.088), (0.290, 0.116), (0.334, 0.131), (0.346, 0.1355), (0.354, 0.1335), (0.405, W), (0.448, 0.1335), (0.453, 0.1355), (0.478, 0.125), (R - 0.013, 0.114), (R - 0.004, 0.104)]
    grooves = [-0.062, -0.0215, 0.0215, 0.062]
    crown = lambda z: R - 0.006 * (z / 0.104) ** 2
    tread = []
    for g in grooves:
        tread += [(crown(g - 0.0065), g - 0.0065), (R - 0.0145, g - 0.004), (R - 0.0145, g + 0.004), (crown(g + 0.0065), g + 0.0065)]
    profile = np.array([(r, -z) for r, z in side] + tread + [(r, z) for r, z in side[::-1]])
    if not lugs:
        g = lathe(profile, sides=sides, mat="tyre")
    else:
        def cut(a, r, z):
            gap = np.abs((np.asarray(a) * lugs / 360.0 + 0.18 * np.sign(z)) % 1.0 - 0.5) < 0.17
            return np.where(gap & (np.abs(z) > 0.066) & (r > 0.470), r - 0.016 * ramp(r, 0.470, 0.495), r)
        g = lathe(profile, sides=lugs * 4, mat="tyre", wobble=cut)
    return g


def rim(depth, mat="white", sides=60):
    """The rim seen from outside: its lip and the well down to `depth` behind the lip."""
    z = 0.112
    p = [(0.258, 0.070), (0.262, 0.092), (0.281, 0.100), (0.286, 0.106), (0.284, z), (0.276, z), (0.268, 0.104), (0.264, 0.092), (0.260, 0.050), (0.246, 0.030), (0.244, z - depth)]
    return lathe(np.array(p), sides=sides, mat=mat)


def spoke_wheel(rear=False, rim_mat="white", spoke_mat="frame"):
    """A cast five-spoke wheel with its demountable rim, in face coordinates (z out of the car); rear: the hub deep in the rim, with the axle's flange."""
    z = -0.055 if rear else 0.052                                              # where the spokes' faces end
    g = rim(0.26 if rear else 0.14, rim_mat)
    arm = sweep(np.array([(0.070, 0, z - 0.030), (0.150, 0, z - 0.018), (0.215, 0, z - 0.020), (0.243, 0, z - 0.022)]), rounded(rect(-0.030, -0.034, 0.030, 0.030), 0.010, arc=2), up=(0, 0, 1),
                scale=np.array([(1.25, 1.35), (0.92, 1.0), (1.0, 0.85), (1.25, 0.9)]), mat=spoke_mat)
    wedge = block(0.036, 0.052, 0.030, corner=0.006, edge=0.004, step=0.03, mat="steel").move(x=0.226, z=z - 0.012) + hexagon(0.0165, 0.018).move(x=0.224, z=z + 0.016) + pipe(np.array([(0.224, 0, z + 0.030), (0.224, 0, z + 0.052)]), 0.0085, 8, mat="steel")
    g += ring_of(arm + wedge, 0.0, 5, 18.0)
    if rear:
        g += lathe(np.array([(0.128, -0.120), (0.125, -0.020), (0.116, 0.010), (0.098, 0.016), (0.096, 0.040), (0.060, 0.046), (0.040, 0.070), (0.0005, 0.074)]), sides=36, mat=spoke_mat)
        g += ring_of(hexagon(0.011, 0.012).move(z=0.012), 0.107, 8)
        g += lathe(np.array([(0.205, -0.200), (0.205, -0.090), (0.196, -0.084), (0.0005, -0.084)]), sides=48, mat="cast")             # the brake drum's face
    else:
        g += lathe(np.array([(0.110, -0.040), (0.106, 0.040), (0.090, 0.058), (0.084, 0.062), (0.082, 0.098), (0.074, 0.106), (0.045, 0.110), (0.0005, 0.111)]), sides=36, mat=spoke_mat)
        g += ring_of(hexagon(0.0075, 0.007).move(z=0.0625), 0.094, 6)
        g += lathe(np.array([(0.230, -0.140), (0.230, -0.060), (0.0005, -0.060)]), sides=36, mat="cast") + lathe(np.array([(0.2445, -0.105), (0.2445, -0.095), (0.0005, -0.095)]), sides=36, mat="dark")
    return g


def disc_wheel(rear=False, mat="white", hub_mat="frame"):
    """A pressed steel wheel with five hand holes and ten nuts, bulging out in front and hollow at the back (the same wheel the other way round)."""
    holes = [Hole(moved2(box2(0.064, 0.044, 0.021), 0, 0.186, 36.0 + 72.0 * k), depth=0.012, edge=0.003) for k in range(5)]
    for k in range(5):
        a = math.radians(36.0 + 72.0 * k)
        holes[k] = Hole(np.array([(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in box2(0.044, 0.064, 0.021) + np.array([0.186, 0])]), depth=0.012, edge=0.003)
    s = -1.0 if rear else 1.0
    dish = lambda P: np.c_[P[:, :2], P[:, 2] + s * (0.062 * (1 - ramp(np.hypot(P[:, 0], P[:, 1]), 0.150, 0.236)))]
    base = -0.045 if rear else -0.002
    g = rim(0.20 if rear else 0.13, mat) + plate(circle(0.246, 72), 0.010, 0.001, holes=holes, step=0.020, mat=mat).map(dish).move(z=base)
    face = base + s * 0.062
    g += ring_of(hexagon(0.0165, 0.020) + pipe(np.array([(0, 0, 0.018), (0, 0, 0.040)]), 0.0100, 8, mat="steel"), 0.1429, 10).move(z=face)
    if rear:
        g += lathe(np.array([(0.110, -0.110), (0.108, 0.020), (0.096, 0.030), (0.094, 0.050), (0.050, 0.058), (0.0005, 0.060)]), sides=36, mat=hub_mat) + ring_of(hexagon(0.010, 0.011).move(z=0.030), 0.101, 8)
    else:
        g += lathe(np.array([(0.110, face - 0.01), (0.100, face + 0.012), (0.074, face + 0.018), (0.070, face + 0.062), (0.058, face + 0.072), (0.0005, face + 0.075)]), sides=36, mat=hub_mat)
    return g + lathe(np.array([(0.236, -0.200), (0.236, -0.085), (0.0005, -0.085)]), sides=36, mat="cast")


def wheels(car, base, made, front_x=1.005, rear_x=0.915, twin=0.162, z=0.505, rear_lugs=42):
    """The four turning wheels (front axle at y = 0, rear at -base): made(rear) gives a wheel in face coordinates; the rear ones are pairs, twin: half the distance of their middles."""
    for side in (-1, 1):
        f = frame((0, 0, 0), out=(side, 0, 0), up=(0, 0, 1))
        front = tyre() + made(False)
        car.wheel(0 if side < 0 else 1, (side * front_x, 0.0, z), front.at(f), size=0.055)
        back = tyre(rear_lugs).move(z=twin) + made(True).move(z=twin) + tyre(sides=40).move(z=-twin) + rim(0.20, sides=36).turn(180, (1, 0, 0)).move(z=-twin)
        car.wheel(2 if side < 0 else 3, (side * rear_x, -base, z), back.at(f), size=0.055)


# === chassis ============================================================================================================================================================
FRAME_X, FRAME_Z, FRAME_H = 0.432, 0.885, 0.240


def leaves(x, y, z, length, count, arch, mat="frame", width=0.076):
    """A leaf spring under a rail: its eyes at y +- length / 2, the pack's middle at z."""
    g = []
    for k in range(count):
        half = length / 2 * (1 - 0.82 * k / count)
        t = np.linspace(-1, 1, 11)
        g.append(sweep(np.stack([np.full(11, x), y + t * half, z + arch * (t * half / (length / 2)) ** 2 - k * 0.0125], 1), rect(-width / 2, -0.0055, width / 2, 0.0055), mat=mat))
    for s in (-0.07, 0.07):
        g.append(box((x - 0.050, y + s - 0.008, z - count * 0.0125 - 0.02), (x + 0.050, y + s + 0.008, z + 0.05), 0.004, "steel"))
    for s in (-1, 1):
        g.append(turned_x(np.array([(0.030, -0.045), (0.030, 0.045), (0.0005, 0.046)]), (x, y + s * length / 2, z + arch + 0.004), 14, mat))
        g.append(box((x - 0.012, y + s * length / 2 - 0.045, z + arch), (x + 0.012, y + s * length / 2 + 0.045, FRAME_Z - 0.06), 0.005, mat))
    return Geo.join(g)


def chassis(car, base, front=0.69, rear=None, members=()):
    """Rails, cross members, axles, springs, engine, gearbox, shaft: what one sees under and between."""
    rear = -base - 1.20 if rear is None else rear
    for s in (-1, 1):
        car.add("Body", girder(np.array([(s * FRAME_X, y, FRAME_Z) for y in np.linspace(front, rear, 24)]), FRAME_H, 0.080, 0.009, open_to=s), size=0.12)
    for y in (front - 0.10, -0.95, -base + 0.75, -base - 0.60, rear + 0.05, *members):
        car.add("Body", girder(np.array([(-FRAME_X + 0.01, y, FRAME_Z), (0, y, FRAME_Z), (FRAME_X - 0.01, y, FRAME_Z)]), 0.180, 0.065, 0.008), size=0.12)
    # Front axle: a forged beam dropped between the springs, the steering's track rod behind it.
    beam = np.array([(-0.86, 0, 0.520), (-0.74, 0, 0.500), (-0.60, 0, 0.415), (0, 0, 0.405), (0.60, 0, 0.415), (0.74, 0, 0.500), (0.86, 0, 0.520)])
    i = [(-0.040, -0.048), (0.040, -0.048), (0.040, -0.030), (0.012, -0.022), (0.012, 0.022), (0.040, 0.030), (0.040, 0.048), (-0.040, 0.048), (-0.040, 0.030), (-0.012, 0.022), (-0.012, -0.022), (-0.040, -0.030)]
    car.add("Body", sweep(bent(beam, 0.08, 4), np.array(i), up=(0, 0, 1), mat="cast"), size=0.08)
    car.add("Body", pipe(np.array([(-0.80, -0.17, 0.44), (0.80, -0.17, 0.44)]), 0.018, 10, mat="cast"))
    car.both("Body", turned_x(np.array([(0.205, -0.100), (0.215, 0.040), (0.060, 0.050)]), (0.80, 0, 0.505), 28, "cast", -1))
    car.both("Body", leaves(FRAME_X + 0.035, 0.0, 0.500, 1.18, 6, 0.10), size=0.08)
    # Rear axle: the banjo housing and its tubes.
    car.add("Body", turned_x(np.array([(0.075, -0.80), (0.075, -0.33), (0.110, -0.26), (0.200, -0.17), (0.232, -0.06), (0.232, 0.06), (0.200, 0.17), (0.110, 0.26), (0.075, 0.33), (0.075, 0.80)]), (0, -base, 0.505), 28, "cast"), size=0.07)
    car.add("Body", lathe(np.array([(0.205, 0.0), (0.200, 0.05), (0.150, 0.085), (0.060, 0.10), (0.0005, 0.102)]), sides=28, mat="cast").at(frame((0, -base - 0.10, 0.505), out=(0, -1, 0))), size=0.07)
    car.add("Body", lathe(np.array([(0.160, 0.0), (0.120, 0.20), (0.085, 0.24), (0.085, 0.30), (0.0005, 0.30)]), sides=24, mat="cast").at(frame((0, -base + 0.12, 0.520), out=(0, 1, 0))), size=0.07)
    car.both("Body", leaves(FRAME_X + 0.040, -base, 0.650, 1.42, 9, 0.045), size=0.08)
    # Engine and gearbox as they show through the wheel arches and from below, the shaft to the axle.
    car.add("Body", box((-0.30, -0.55, 0.66), (0.30, 0.50, 1.30), 0.05, "cast") + box((-0.20, -0.45, 0.52), (0.20, 0.35, 0.70), 0.05, "cast") + box((-0.19, -1.45, 0.62), (0.19, -0.50, 0.98), 0.06, "cast"), size=0.09)
    car.add("Body", box((-0.42, 0.52, 0.92), (0.42, 0.60, 1.58), 0.01, "dark"), size=0.12)                                             # the radiator behind the grille
    mid = (-1.45 + (-base + 0.42)) / 2 if base > 5 else None
    line = [(0, -1.42, 0.80), (0, mid, 0.72), (0, -base + 0.40, 0.55)] if mid else [(0, -1.42, 0.80), (0, -base + 0.40, 0.55)]
    for a, b in zip(line[:-1], line[1:]):
        car.add("Body", pipe(np.array([a, b]), 0.050, 16, mat="cast"), size=0.10)
    # Silencer and pipe along the right rail.
    car.add("Body", pipe(np.array([(0.30, -0.60, 0.66), (0.34, -1.30, 0.62), (0.34, -1.55, 0.62)]), 0.035, 12, mat="cast") + pipe(np.array([(0.32, -1.55, 0.62), (0.32, -2.35, 0.62)]), 0.115, 20, mat="cast"), size=0.08)
    # Air tanks across the frame.
    for y in (-2.62, -2.92):
        car.add("Body", turned_x(np.array([(0.0005, -0.36), (0.080, -0.34), (0.118, -0.30), (0.120, 0.30), (0.080, 0.34), (0.0005, 0.36)]), (0, y, 0.66), 22, "frame"), size=0.09)


# === lamps, mirrors, small parts ========================================================================================================================================
def marker(f, w=0.105, h=0.050, d=0.042, lens="amber", base="black"):
    """A clearance lamp: a low dome over its base."""
    o = box2(w, h, h * 0.48, 5)
    dome = taper(o * 0.94, o * 0.60, d, edge=d * 0.55, arc=4, mat=lens)
    return (block(w, h, 0.010, corner=h * 0.45, edge=0.003, step=0.04, mat=base) + dome.move(z=0.009)).at(f)


def sealed_beam(f, r=0.089, ring="chrome"):
    """A round seven-inch headlamp: bowl, bulb's shield, ribbed glass, ring. Returns (solid, glass)."""
    bowl = lathe(np.array([(r, 0.004), (r * 0.93, -0.020), (r * 0.72, -0.045), (r * 0.40, -0.062), (0.0005, -0.068)]), sides=40, mat="mirror")
    solid = bowl + lathe(np.array([(0.014, -0.066), (0.014, -0.030), (0.010, -0.026), (0.0005, -0.025)]), sides=12, mat="polished")
    solid += lathe(np.array([(r + 0.013, -0.012), (r + 0.013, 0.006), (r + 0.008, 0.012), (r + 0.001, 0.010), (r - 0.001, 0.002)]), sides=48, mat=ring)
    glass = lathe(np.array([(r, 0.003), (r * 0.80, 0.012), (r * 0.5, 0.018), (0.0005, 0.021)]), sides=32, mat="lens")
    return solid.at(f), glass.at(f)


def coast_mirror(door, head, size=(0.172, 0.420), arms=(2.13, 1.62), mat="polished"):
    """A West Coast mirror on the right side: door (x, y) where its arms stand on the skin, head: the middle of its glass (it looks back), arms: the heights of the two feet."""
    w, h = size
    f = frame(head, out=(-0.10, -1.0, 0), up=(0, 0, 1))
    g = plate(box2(w, h, 0.016, 4), 0.030, 0.010, step=0.10, mat=mat).at(shifted(f, z=-0.002)) + sheet2(box2(w - 0.022, h - 0.022, 0.010, 3), mat="mirror").at(f)
    cx, cy, cz = shifted(f, z=-0.028)[:3, 3]
    out = cx + 0.0
    top, low = cz + h / 2 + 0.052, cz - h / 2 - 0.052
    loop = np.array([(door[0] - 0.02, door[1], arms[0]), (out - 0.05, cy, top), (out, cy, top), (out, cy, low), (out - 0.05, cy, low), (door[0] - 0.02, door[1] - 0.02, arms[1])])
    g += pipe(bent(loop, 0.03, 3), 0.0105, 8, mat=mat)
    g += pipe(np.array([(door[0] - 0.02, door[1] + 0.20, arms[1] - 0.02), (out - 0.02, cy + 0.01, low + 0.02)]), 0.0085, 8, mat=mat)
    for z in (cz + h * 0.32, cz - h * 0.32):
        g += box((out - 0.022, cy - 0.016, z - 0.018), (out + 0.022, cy + 0.016, z + 0.018), 0.003, "black")
    return g


def spot_mirror(at, r=0.076, mat="polished"):
    """A round convex mirror under the big one."""
    f = frame(at, out=(-0.12, -1.0, 0.05))
    return (lathe(np.array([(r, -0.004), (r * 0.96, 0.001), (r * 0.6, 0.007), (0.0005, 0.010)]), sides=28, mat="mirror") + lathe(np.array([(0.0005, -0.040), (r * 0.7, -0.030), (r + 0.002, -0.008), (r + 0.003, 0.0), (r, 0.002)]), sides=28, mat=mat).flip().flip()).at(f)


def flap(x0, x1, y, z0, z1, t=0.010, mat="rubber"):
    """A mud flap hanging behind a wheel, a little bent by the wind of years."""
    n = 7
    zs = np.linspace(z1, z0, n)
    path = np.array([((x0 + x1) / 2, y - 0.045 * ((z1 - z) / (z1 - z0)) ** 2, z) for z in zs])
    return sweep(path, rect(-(x1 - x0) / 2, -t / 2, (x1 - x0) / 2, t / 2), up=(0, 1, 0), mat=mat)


def round_lamp(f, r, lens="red_lens", ring="black", proud=0.014):
    """A round lamp in its rubber or chrome ring."""
    return (lathe(np.array([(r, 0.002), (r * 0.96, proud * 0.75), (r * 0.7, proud), (0.0005, proud * 1.05)]), sides=36, mat=lens) + lathe(np.array([(r + 0.012, 0.0), (r + 0.011, 0.007), (r + 0.004, 0.009), (r - 0.001, 0.004)]), sides=36, mat=ring)).at(f)


# === the front end ======================================================================================================================================================
NOSE, COWL, SIDE = 0.735, -0.205, 0.955                           # y of the grille's plane, y of the bonnet's rear edge, x of its flanks


def arch(lip, root, x0=SIDE, x1=1.165, n=44, mat="paint"):
    """A wing's flare round the wheel: from the root line on the flank (y, z) over a round shoulder to the lip; both lines run from the rear foot over the top to the front foot."""
    lip, root = (evenly(spline(np.array(q, float), 0.02), 0.01) for q in (lip, root))
    pick = lambda q: np.stack([np.interp(np.linspace(0, 1, n), lengths(q) / lengths(q)[-1], q[:, k]) for k in range(2)], 1)
    L, R = pick(lip), pick(root)
    s = spline(np.array([(0, 0), (0.015, 0.22), (0.07, 0.40), (0.22, 0.53), (0.50, 0.62), (0.78, 0.70), (0.93, 0.79), (0.99, 0.90), (1.0, 1.0)]), 0.07)
    s = np.vstack([s, [(0.985, 1.05), (0.95, 1.07)]])
    rows = [np.c_[np.full(n, x0 + (x1 - x0) * a), R + (L - R) * b] for a, b in s]
    skin = strip(np.stack(rows), mat=mat)
    inner = strip(np.stack([rows[-1], np.c_[np.full(n, x1 - 0.03), R + (L - R) * 0.86], np.c_[np.full(n, x0 - 0.30), R + (L - R) * 0.80]]), mat="dark")
    g = skin + inner
    mid = skin.P[len(skin.P) // 2]
    return g


def facing(geo, toward):
    """The piece turned so that most of its area looks at a point."""
    P, T = geo.P, geo.T
    c = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    return geo if (c * (np.asarray(toward, float) - P[T].mean(1))).sum() > 0 else geo.flip()


def front_end(car, paint, grille_mat="polished", bumper="white", bezel="black", wing=None, hood_top=None):
    """Bonnet, wings, grille panel, lamps, bumper of a 1980s medium truck, no maker's badge. paint: the look of bonnet and wings."""
    wing = wing or paint
    # The bonnet: a flat top with a slight crown and crisp shoulders; its flanks run down behind the wings.
    def section(y, x, edge, crown, foot=1.20):
        return [(-x, y, foot), (-x, y, edge), (-0.62 * x, y, edge + 0.75 * crown), (0, y, edge + crown), (0.62 * x, y, edge + 0.75 * crown), (x, y, edge), (x, y, foot)]
    ys = [(COWL, 0.972, 1.722, 0.044), (0.10, 0.968, 1.706, 0.046), (0.45, 0.960, 1.682, 0.040, 1.17), (0.68, SIDE, 1.660, 0.030, 0.96), (0.722, SIDE - 0.004, 1.650, 0.026, 0.80), (NOSE + 0.004, SIDE - 0.018, 1.632, 0.022, 0.78)]
    skin = loft([section(*q) for q in ys], [0, 0.030, 0.4, 0.8, 0.4, 0.030, 0], 0.03, toward=(0, 0.2, 9.0))
    cut = [skin.drop(np.array([(s * 3.0, y, z) for y, z in ((COWL - 0.02, 1.545), (0.30, 1.535), (NOSE + 0.01, 1.520))]), direction=(-s, 0, 0)) for s in (-1, 1)]
    seams = [groove(evenly(np.array(c), 0.02), 0.009, 0.0032) for c in cut]
    ribs = [ridge(np.array([skin.find((s * 0.50, y, 1.75)) for y in np.linspace(COWL + 0.02, 0.62, 12)]), 0.010, 0.030) for s in (-1, 1)]
    car.add("Body", skin.lifted(*seams, *ribs, wave(0.0010, 0.35, 5)).sheet(0.075, hood_top or paint))
    # The wings.
    lip = [(-0.700, 0.640), (-0.668, 0.860), (-0.545, 1.045), (-0.300, 1.150), (0.020, 1.172), (0.290, 1.120), (0.480, 0.985), (0.565, 0.830), (0.590, 0.690)]
    root = [(-0.770, 0.640), (-0.752, 0.900), (-0.650, 1.120), (-0.380, 1.262), (0.020, 1.290), (0.380, 1.270), (0.640, 1.190), (0.728, 1.000), (0.738, 0.690)]
    flare = arch(lip, root, mat=wing)
    skin_ = flare.like()
    right = facing(flare, (6.0, 0.0, 2.2))
    car.both("Body", right, size=0.04)
    # Liners over the wheels, so that no light falls through.
    liner = strip(np.stack([np.c_[np.full(24, x), -0.045 + 0.605 * np.cos(np.linspace(math.pi, 0, 24)), 0.60 + 0.55 * np.sin(np.linspace(math.pi, 0, 24))] for x in (0.46, 1.10)]), mat="dark")
    car.both("Body", facing(liner, (0.8, 0.0, 0.5)), size=0.2)
    car.both("Body", facing(strip(np.array([[(0.47, -0.62, 0.78), (0.47, 0.68, 0.78)], [(0.47, -0.62, 1.40), (0.47, 0.68, 1.40)]]), mat="dark"), (3.0, 0.0, 1.0)), size=0.2)
    # The grille panel: a plate with one long opening, the lower slots, all under the bonnet's lip.
    f = frame((0, NOSE, 1.32), out=(0, 1, 0))
    opening = box2(1.735, 0.490, 0.030, 4)
    # Its upper edge runs 4 mm under the bonnet's crowned lip, and a dark strip behind that gap keeps the daylight out.
    crowned = [(x, 0.312 + 0.022 * h) for x, h in ((SIDE - 0.018, 0.0), (0.62 * SIDE, 0.75), (0.31 * SIDE, 0.95), (0, 1.0), (-0.31 * SIDE, 0.95), (-0.62 * SIDE, 0.75), (-SIDE + 0.018, 0.0))]
    face_ = rounded(np.array([(-SIDE + 0.006, -0.555), (SIDE - 0.006, -0.555), (SIDE - 0.006, 0.300)] + [(x, z - 0.004) for x, z in crowned] + [(-SIDE + 0.006, 0.300)]), [0.012, 0.012, 0.006, 0.02, 0.3, 0.3, 0.3, 0.3, 0.3, 0.02, 0.006], arc=2)
    car.add("Body", sheet2(np.array([(-SIDE + 0.02, 0.262), (SIDE - 0.02, 0.262)] + [(x, z + 0.001) for x, z in crowned]), mat="dark").at(shifted(f, z=-0.034)), size=0.3)
    slots = [Hole(rect(a, -0.430 + 0.040 * k, b, -0.406 + 0.040 * k, 0.008, 2), depth=0.03, edge=0.004, floor="dark") for k in range(4) for a, b in ((-0.56, -0.21), (-0.18, 0.18), (0.21, 0.56))]
    car.add("Body", plate(face_, 0.030, 0.006, holes=[Hole(opening, depth=0.03, edge=0.006)] + slots, step=0.10, mat=wing).at(f), size=0.05)
    car.add("Body", sheet2(box2(1.88, 0.60), mat="dark").at(shifted(f, y=-0.015, z=-0.075)), size=0.3)
    # The grille itself: a bright frame, five bars, a dark box round each lamp.
    outer, inner = box2(1.700, 0.455, 0.028, 4), box2(1.612, 0.367, 0.018, 4)
    car.add("Body", plate(outer, 0.034, 0.007, holes=[Hole(inner, depth=0.034, edge=0.005)], step=0.10, mat=grille_mat).at(shifted(f, z=0.018)), size=0.10)
    for k in range(5):
        car.add("Body", tilted((1.05, 0.026, 0.030), shifted(f, y=-0.136 + 0.068 * k, z=-0.010), 0.006, grille_mat), size=0.12)
    for x in (-0.18, 0.18):
        car.add("Body", tilted((0.012, 0.34, 0.012), shifted(f, x=x, z=-0.022), 0.003, "black"), size=0.12)
    for s in (-1, 1):
        cell = shifted(f, x=s * 0.665, z=0.004)
        car.add("Body", plate(box2(0.272, 0.350, 0.020, 3), 0.030, 0.005, holes=[Hole(circle(0.100, 40), depth=0.03, edge=0.004)], step=0.08, mat=bezel).at(cell), size=0.08)
        solid, glass = sealed_beam(shifted(cell, z=-0.010))
        car.add("Body", solid, size=0.04)
        car.add("Glass", glass, size=0.3)
    car.socket("LampHeadL", (-0.665, NOSE + 0.03, 1.32))
    car.socket("LampHeadR", (0.665, NOSE + 0.03, 1.32))
    # Turn lamps on the wings' flanks, tow hooks, the bumper: a pressed rail that runs round the corners.
    for s in (-1, 1):
        q = frame((s * (SIDE + 0.002), 0.545, 1.365), out=(s, 0.10, 0), up=(0, 0, 1))
        car.add("Body", block(0.112, 0.082, 0.026, corner=0.012, edge=0.006, step=0.05, mat="black").at(q) + taper(box2(0.104, 0.072, 0.010, 3), box2(0.090, 0.058, 0.010, 3), 0.030, edge=0.006, mat="amber").at(shifted(q, z=0.026)), size=0.05)
        car.add("Body", pipe(bent(np.array([(s * 0.36, 0.78, 0.86), (s * 0.36, 0.86, 0.87), (s * 0.36, 0.90, 0.84), (s * 0.36, 0.86, 0.81), (s * 0.36, 0.78, 0.81)]), 0.02, 3), 0.012, 8, mat="frame"))
    plan = rounded(np.array([(-1.168, 0.470), (-1.160, 0.790), (-1.040, 0.872), (0, 0.905), (1.040, 0.872), (1.160, 0.790), (1.168, 0.470)]), [0, 0.07, 0.10, 3.0, 0.10, 0.07, 0], closed=False, arc=6)
    path = np.c_[dense(plan, 0.14), np.full(len(dense(plan, 0.14)), 0.665)]
    rail = np.array([(0.000, -0.118), (0.018, -0.104), (0.020, -0.050), (0.012, -0.040), (0.012, 0.040), (0.020, 0.050), (0.018, 0.104), (0.000, 0.118), (-0.055, 0.120), (-0.055, 0.112), (-0.004, 0.110), (-0.004, -0.110), (-0.055, -0.112), (-0.055, -0.120)])
    car.add("Body", facing_out(sweep(path, rail * (-1, 1), mat=bumper)), size=0.05)
    car.add("Body", tilted((0.62, 0.066, 0.006), frame((0, 0.895, 0.665), out=(0, 1, 0)), 0.002, "dark"), size=0.2)
    for x in (-0.86, -0.52, 0.52, 0.86):
        car.add("Body", lathe(np.array([(0.017, 0), (0.015, 0.006), (0.0005, 0.010)]), sides=14, mat="steel").at(frame((x, 0.916 - 0.030 * abs(x), 0.725), out=(0, 1, 0))))


def facing_out(geo):
    """A closed solid with its faces outwards, whatever way its section ran."""
    P, T = geo.P - geo.P.mean(0), geo.T
    return geo if np.einsum("ij,ij->i", P[T[:, 0]], np.cross(P[T[:, 1]], P[T[:, 2]])).sum() > 0 else geo.flip()


PLATE_CODE = """import sys
sys.path.insert(0, sys.argv[1])
import car_plates as c
for k, v in c.picture("us", sys.argv[3], c.CREAM, c.BLUE, int(sys.argv[4])).items():
    open(f"{sys.argv[2]}_{k}.jpg", "wb").write(c.packed(v, colour=k == "base"))
open(sys.argv[2] + "_film.txt", "w").write(str(c.FILM))
"""


def plate_picture(car, words, seed=5):
    """The number plate's sheet, made by the cars' own plate maker (it needs Pillow, which Blender's Python has not)."""
    stem = os.path.join(OUT, "_src", f"plate_{words.replace(' ', '_')}")
    maker = os.path.join(HERE, "car_plates.py")
    if not os.path.exists(stem + "_film.txt") or os.path.getmtime(stem + "_film.txt") < os.path.getmtime(maker):      # drawn anew whenever the cars' plates have changed
        os.makedirs(os.path.dirname(stem), exist_ok=True)
        subprocess.run(["python", "-c", PLATE_CODE, HERE, stem, words, str(seed)], check=True, env={k: v for k, v in os.environ.items() if not k.startswith("PYTHON")})
    car.pictures["H_Plate"] = {k: open(f"{stem}_{k}.jpg", "rb").read() for k in ("base", "orm", "normal")}
    with open(stem + "_film.txt") as f:
        car.film = float(f.read())


def plate_at(car, f, size=1.0):
    """The number plate (car_plates.py's own sheet, a real one's size) in a frame that looks at who reads it."""
    sheet = PLATE["sheet"]
    w, h, k = 0.305 * size, 0.152 * size, 6.4 * 1000 / size
    o = box2(w, h, 0.015, 4)
    uv = np.c_[(o[:, 0] + w / 2) * k / sheet[0], (h / 2 - o[:, 1]) * k / sheet[1]]
    face = Geo(np.c_[o, np.zeros(len(o))], [(0, i, i + 1) for i in range(1, len(o) - 1)], uv, mat="plate")
    car.add("Body", face.at(f), size=1.0)
    car.add("Body", plate(box2(w + 0.006, h + 0.006, 0.016, 3), 0.004, 0.001, step=0.3, mat="polished").at(shifted(f, z=-0.0006)), size=1.0)


PLATE = dict(sheet=(2048, 1024))
look("plate", "H_Plate", 1.0, 0.45, dust=0.0)
