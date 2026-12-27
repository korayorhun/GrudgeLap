"""The wild animals: a band of elk, two of pronghorn and a herd of bison in the far meadows, each beast in a few attitudes, and the tables of where they stand.

Usage: python animals_make.py <Import folder> [skins | places]   (all of it without a second word; Blender thins the skins: GLP_BLENDER=<blender.exe>)
Writes World/Animals/animals.glb, a mesh a beast, and World/Scatter/animal_<name>.f32 (birds' and plants' rows: x east, height, z south, turn, scale, 0, 0, tint, 0). "places" alone lays them out again over
the ground as it is now: run it when the ground has changed.

Every beast is our own work: tubes with the measures of animals_kinds.py melted into one skin (animals_shape.py). The mesh holds one attitude, most of them with the head in the grass; the way every point
goes to the other one, with the head up, lies in the texture coordinates, and shaders/animal.hlsl walks it. The way is an arc, for a neck that swings through a right angle must not shrink on the way:
the vertex's place at T is P + Way * T + Bow * 4 T (1 - T). TEXCOORD_0 = Way.xy, 1 = Way.z and Bow.x, 2 = Bow.yz, 3 = the other attitude's normal as an octahedron's plane; COLOR_0 = the root of the coat's
linear colour, its alpha one half but where something flicks by itself: an ear below, the tail above, the more the farther from its root.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

import numpy as np

import animals_kinds as kinds
import glb
from animals_kinds import LOOK, LOOK_B, LOOK_P
from animals_shape import belongs, eased, grid, normals, settle, skin, tidy

BLENDER = os.environ.get("GLP_BLENDER", "blender")
FACES = 12000                                                      # triangles a skin keeps; from the road a beast is 10 to 60 pixels high
CALF, FAWN, BISON_CALF = (0.76, 0.60, 0.62, 0.66), (0.76, 0.60, 0.62, 0.66), (0.74, 0.50, 0.56, 0.60)
BULL = (1.06, 1.10, 1.10, 1.08)

# name: species, sex or age, attitude shown most, the other one, how the feet stand, body (legs, trunk, neck, head), size, how the tail hangs
E, P, B = LOOK, LOOK_P, LOOK_B
ANIMALS = {
    "elk_cow_a": ("elk", "cow", E["down"], E["up"], "graze", None, 1.00, 0.00),
    "elk_cow_b": ("elk", "cow", E["down_left"], E["up_left"], "graze2", None, 0.97, 0.02),
    "elk_cow_c": ("elk", "cow", E["down_right"], E["up"], "graze3", None, 1.02, -0.02),
    "elk_cow_look": ("elk", "cow", E["up"], E["up_right"], "square", None, 1.00, 0.00),
    "elk_cow_step": ("elk", "cow", E["level"], E["up_left"], "stand", None, 0.98, 0.01),
    "elk_cow_lie": ("elk", "cow", E["rest"], E["rest_left"], "lie", None, 1.00, 0.02),
    "elk_cow_lick": ("elk", "cow", E["lick"], E["up_right"], "stand2", None, 1.00, 0.03),
    "elk_calf_a": ("elk", "calf", E["up"], E["up_left"], "stand", CALF, 1.00, 0.00),
    "elk_calf_b": ("elk", "calf", E["down"], E["up_right"], "graze", CALF, 0.96, 0.00),
    "elk_calf_lie": ("elk", "calf", E["rest"], E["rest_left"], "lie", CALF, 1.00, 0.00),
    "elk_bull_a": ("elk", "bull", E["down"], E["up"], "graze2", BULL, 1.00, 0.00),
    "elk_bull_look": ("elk", "bull", E["up"], E["up_left"], "stand", BULL, 1.00, 0.00),
    "elk_spike": ("elk", "spike", E["down_right"], E["up_right"], "graze3", None, 0.97, 0.00),
    "prong_buck_look": ("pronghorn", "buck", P["up"], P["up_left"], "stand", (1.03, 1.03, 1.0, 1.0), 1.00, 0.00),
    "prong_buck_a": ("pronghorn", "buck", P["down"], P["up"], "graze", (1.03, 1.03, 1.0, 1.0), 1.00, 0.00),
    "prong_doe_a": ("pronghorn", "doe", P["down"], P["up"], "graze", None, 1.00, 0.00),
    "prong_doe_b": ("pronghorn", "doe", P["down_left"], P["up_left"], "graze2", None, 0.98, 0.01),
    "prong_doe_c": ("pronghorn", "doe", P["browse"], P["up_right"], "graze3", None, 1.02, 0.00),
    "prong_doe_look": ("pronghorn", "doe", P["up"], P["up_right"], "square", None, 1.00, 0.00),
    "prong_doe_lie": ("pronghorn", "doe", P["rest"], P["rest_left"], "lie", None, 1.00, 0.00),
    "prong_fawn_a": ("pronghorn", "fawn", P["up"], P["up_left"], "stand", FAWN, 1.00, 0.00),
    "prong_fawn_b": ("pronghorn", "fawn", P["browse"], P["up"], "graze", FAWN, 0.96, 0.00),
    "bison_bull_a": ("bison", "bull", B["down"], B["carry"], "graze", None, 1.00, 0.04),
    "bison_bull_look": ("bison", "bull", B["low"], B["up"], "stand", None, 1.02, 0.00),
    "bison_bull_lie": ("bison", "bull", B["low"], B["carry"], "lie", None, 1.00, 0.00),
    "bison_cow_a": ("bison", "cow", B["down"], B["carry"], "graze2", (0.90, 0.88, 0.90, 0.92), 1.00, 0.00),
    "bison_cow_b": ("bison", "cow", B["down_left"], B["up_left"], "graze3", (0.90, 0.88, 0.90, 0.92), 0.97, 0.05),
    "bison_cow_look": ("bison", "cow", B["low"], B["up_right"], "stand2", (0.90, 0.88, 0.90, 0.92), 1.00, 0.00),
    "bison_cow_lie": ("bison", "cow", B["carry"], B["up_left"], "lie", (0.90, 0.88, 0.90, 0.92), 1.00, 0.00),
    "bison_calf_a": ("bison", "calf", B["calf"], B["calf_left"], "stand", BISON_CALF, 1.00, 0.00),
    "bison_calf_b": ("bison", "calf", B["calf_down"], B["calf"], "graze", BISON_CALF, 0.97, 0.00),
    "bison_calf_lie": ("bison", "calf", B["calf"], B["calf_left"], "lie", BISON_CALF, 1.00, 0.00),
}
ON_HEAD = ("head", "beard")


def beast(name):
    species, kind, first, second, stance, shape, size, tail = ANIMALS[name]
    a = getattr(kinds, species)(first, second, stance, kind, tail, shape or (1, 1, 1, 1))
    a.name, a.species, a.kind, a.size = name, species, kind, size
    return a


def raw(a):
    """The skin in the middle attitude, fine and even."""
    cell = 0.0125 * {"elk": 1.0, "pronghorn": 0.66, "bison": 1.45}[a.species] * (0.5 * (a.shape[0] + a.shape[1])) ** 0.8
    f, lo = grid(a.tubes, cell)
    p, t = skin(f, lo, cell)
    return tidy(p, t, 10), t


THIN = r'''
import bpy, sys, numpy as np
for name, faces in zip(sys.argv[sys.argv.index("--") + 2:], [int(sys.argv[sys.argv.index("--") + 1])] * 999):
    d = np.load(name)
    m = bpy.data.meshes.new("m"); m.vertices.add(len(d["p"])); m.vertices.foreach_set("co", d["p"].astype(np.float32).ravel())
    t = d["t"].astype(np.int32); m.loops.add(3 * len(t)); m.loops.foreach_set("vertex_index", t.ravel()); m.polygons.add(len(t)); m.polygons.foreach_set("loop_start", np.arange(0, 3 * len(t), 3)); m.update(); m.validate()
    o = bpy.data.objects.new("o", m); bpy.context.scene.collection.objects.link(o); bpy.context.view_layer.objects.active = o
    k = o.modifiers.new("k", "DECIMATE"); k.ratio = min(1.0, faces / len(t)); k.use_collapse_triangulate = True
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); e.calc_loop_triangles()
    p = np.empty(3 * len(e.vertices), np.float32); e.vertices.foreach_get("co", p); q = np.empty(3 * len(e.loop_triangles), np.int32); e.loop_triangles.foreach_get("vertices", q)
    np.savez(name[:-4] + "_thin.npz", p=p.reshape(-1, 3), t=q.reshape(-1, 3))
    bpy.data.objects.remove(o); bpy.data.meshes.remove(m)
'''


def octahedron(n):
    """A direction as two numbers between -1 and 1."""
    n = n / np.maximum(np.abs(n).sum(1, keepdims=True), 1e-9)
    folded = (1 - np.abs(n[:, [1, 0]])) * np.where(n[:, :2] >= 0, 1, -1)
    return np.where(n[:, 2:] < 0, folded, n[:, :2])


def finish(a, p, t):
    """The thinned skin with its coat, in both attitudes, and what sticks in it."""
    p = settle(a.tubes, p, 2)
    n = normals(p, t)
    w, q = belongs(a.tubes, p, 0.03 * 0.5 * (a.shape[1] + a.shape[3]) * (1.0 if a.species != "bison" else 1.6))
    place = kinds.Place(a, p, n, w, q)
    neck, head = place.of("neck"), place.of(*ON_HEAD)
    near = np.clip(neck + head, 0, 1)
    coat = getattr(kinds, a.species + "_coat")(place, a.kind)
    share = place.of("tail")
    tail = np.zeros(len(p))
    if share.max() > 0:
        i = list(place.groups).index("tail")
        at = np.clip(q[:, i] / (len(np.unique(np.round(a.tubes[i].at))) - 1), 0, 1)
        tail = share * at ** 1.5
    parts = [dict(first=None, t=t, c=coat, flick=0.5 + 0.5 * tail)]
    ways = {}
    for k, attitude in (("first", a.first), ("middle", a.middle), ("second", a.second)):
        ways[k] = p + eased(a.carried(p, place.s, near, head, attitude) - p, t, 14, len(p))
        parts[0][k] = ways[k]
    out, hollow, tip = kinds.LOOSE["bison_calf" if a.species == "bison" and a.kind == "calf" else a.species]
    for group, lp, lt in a.loose:
        one = np.ones(len(lp))
        half = len(lp) // 2
        part = dict(t=lt, flick=np.full(len(lp), 0.5))
        if group == "ear":
            part["c"] = np.vstack([np.tile(hollow, (half, 1)), np.tile(out, (len(lp) - half, 1))])
            row = (np.arange(len(lp)) % half) // 5 / (half // 5 - 1)
            part["c"] = part["c"] * (1 - 0.55 * kinds.smooth(0.75, 1.0, row))[:, None]          # the tips are dark
            part["flick"] = 0.5 - 0.5 * row
        else:
            along = np.linalg.norm(lp - lp[-2], axis=1)
            along /= along.max()
            part["c"] = np.array(tip) * (1 + 0.5 * along[:, None]) if group == "antler" else np.array(tip) * (1.25 - 0.7 * along[:, None])
        for k, attitude in (("first", a.first), ("middle", a.middle), ("second", a.second)):
            part[k] = a.carried(lp, one, one, one, attitude)
        parts.append(part)
    P, Q, M, N, O, C, F, T, base = [], [], [], [], [], [], [], [], 0
    for r in parts:
        P.append(r["first"]); Q.append(r["second"]); M.append(r["middle"])
        N.append(normals(r["first"], r["t"])); O.append(normals(r["second"], r["t"]))
        C.append(r["c"]); F.append(r["flick"]); T.append(r["t"] + base)
        base += len(r["first"])
    P, Q, M = (np.vstack(v) * a.size for v in (P, Q, M))
    return dict(p=P, way=Q - P, bow=M - 0.5 * (P + Q), n=np.vstack(N), other=np.vstack(O), c=np.clip(np.vstack(C), 0, 1), flick=np.concatenate(F), t=np.vstack(T))


def save(made, path):
    """All of them in one file, a mesh each, for the editor builds the meshes of one file side by side. glTF's x (nose), y (up), z (right) are Unreal's x, z, y; the ways and the other normal are written
    in Unreal's order, for only the shader reads them."""
    ue = lambda v: v[:, [0, 2, 1]]
    w = glb.Writer()
    for name, m in made.items():
        way, bow, other = ue(m["way"]), ue(m["bow"]), octahedron(ue(m["other"]))
        w.mesh(name, [dict(position=m["p"], normal=m["n"], uv0=way[:, :2], uv1=np.stack([way[:, 2], bow[:, 0]], 1), uv2=bow[:, 1:], uv3=other, colour=np.column_stack([np.sqrt(m["c"]), m["flick"]]), index=m["t"], material="Animal")])
    w.save(path)


def skins(folder, names, work=None):
    """Makes the meshes; returns them by name."""
    made = {}
    with tempfile.TemporaryDirectory(dir=folder) as own:           # beside the output, not in the system's temporary folder
        work = work or own
        beasts = {n: beast(n) for n in names}
        files = {}
        for n, a in beasts.items():
            p, t = raw(a)
            files[n] = os.path.join(work, n + ".npz")
            np.savez(files[n], p=p, t=t)
        script = os.path.join(work, "thin.py")
        open(script, "w").write(THIN)
        done = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-t", "6", "-P", script, "--", str(FACES), *files.values()], capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(done.stdout[-2000:] + done.stderr[-2000:])
        for n, a in beasts.items():
            with np.load(files[n][:-4] + "_thin.npz") as d:
                m = made[n] = finish(a, d["p"].astype(float), d["t"].astype(int))
            low, high = m["p"].min(0), m["p"].max(0)
            print(f"{n:16s} {len(m['p']):6d} points {len(m['t']):6d} triangles, {high[0] - low[0]:.2f} m long, {high[1]:.2f} high, lowest {low[1]:+.3f}, with the other head {(m['p'] + m['way'])[:, 1].max():.2f}", flush=True)
    return made


# ---------------------------------------------------------------- where they stand
# A herd: the middle of its meadow (x east, z south), how far it is spread along and across a line that runs by turn degrees (0 east, 90 south), where most of them drift while they graze, how many of each
# attitude, how near two grown ones stand at least. A calf keeps to one of the cows. Two of a kind are never the same size. close: so many of them stand side by side with another one, so that from the
# road one hides a part of the other; apart: where from the middle one bull stands by himself. Without these two a herd looks sprinkled.
HERDS = {
    # From the seat, 1.2 m up, sagebrush and rail fences hide what stands farther off on level ground. So the places were chosen by counting, from an eye every eight metres of road, the pixels of a beast
    # that bushes, grass, fences and trees leave free; most are seen from where the road runs high.
    # Elk, cows with their calves and three bulls beside them, on the sagebrush slope right of the starting line, the range over them: whoever waits there has them before him, and every lap ends towards them.
    "elk": dict(seed=9841, at=(150.0, 55.0), long=40.0, wide=12.0, turn=3.0, drift=108.0, groups=4, loose=5.0, room=3.2,
                beasts={"elk_cow_a": 2, "elk_cow_b": 2, "elk_cow_c": 2, "elk_cow_look": 2, "elk_cow_step": 1, "elk_cow_lie": 2, "elk_cow_lick": 1, "elk_calf_a": 2, "elk_calf_b": 1, "elk_calf_lie": 1, "elk_spike": 1}),
    "elk_bulls": dict(seed=9842, at=(106.0, 53.0), long=9.0, wide=5.0, turn=30.0, drift=95.0, groups=2, loose=3.0, room=4.0, beasts={"elk_bull_a": 1, "elk_bull_look": 1, "elk_spike": 1}),
    # The bison on the pale meadow below the crest where the road forks: both roads look down on them from ten metres up, the range behind.
    "bison": dict(seed=9843, at=(436.0, 62.0), long=44.0, wide=18.0, turn=10.0, drift=112.0, groups=4, loose=4.5, room=4.2, close=6, apart=(-58.0, -14.0),
                  beasts={"bison_cow_a": 5, "bison_cow_b": 5, "bison_cow_look": 3, "bison_cow_lie": 3, "bison_calf_a": 1, "bison_calf_b": 1, "bison_calf_lie": 1, "bison_bull_a": 2, "bison_bull_look": 1, "bison_bull_lie": 1}),
    # Pronghorn: across the road from the bison, and on the sagebrush flat under the cable bridge's far end.
    "prong": dict(seed=9844, at=(374.0, -56.0), long=18.0, wide=8.0, turn=-10.0, drift=262.0, groups=3, loose=3.0, room=2.6, beasts={"prong_buck_look": 1, "prong_doe_a": 1, "prong_doe_c": 1, "prong_doe_look": 1, "prong_doe_b": 1, "prong_fawn_a": 1, "prong_fawn_b": 1}),
    "prong_bridge": dict(seed=9845, at=(226.0, 494.0), long=20.0, wide=9.0, turn=70.0, drift=190.0, groups=3, loose=3.5, room=2.6, beasts={"prong_buck_a": 1, "prong_doe_a": 1, "prong_doe_b": 1, "prong_doe_c": 1, "prong_doe_look": 1, "prong_fawn_a": 1}),
}
FAMILY = {"calf": (1.3, 4.5), "fawn": (0.9, 3.5)}                  # how far from its mother a young one stands
SOLID = {"elk": 1, "prong": 0, "bison": 1}                         # posts on either side of the middle of a grown beast
REACH = 340.0                                                      # metres from the road up to which somebody may come across the fields before he is put back on the road


def table(root, name):
    path = os.path.join(root, "Scatter", name + ".f32")
    return np.fromfile(path, np.float32).reshape(-1, 9).astype(float) if os.path.exists(path) else np.zeros((0, 9))


class Ground:
    """The ground as it is drawn, and what stands on it."""

    def __init__(self, root):
        self.h = np.load(os.path.join(root, "Terrain", "heights.npz"))["drawn"].astype(float)
        self.half = (len(self.h) - 1) // 2
        things = []
        for name, away in (("tree_aspen", 3.5), ("tree_conifer", 4.5), ("tree_cottonwood", 7.0), ("tree_solid", 7.0), ("tree_dead", 2.5), ("willow", 2.2), ("rock", 1.6), ("stump", 1.5), ("poles", 3.0), ("fence_buck", 4.5), ("fence_wire", 4.5), ("cow", 25.0),
                           ("hay_round", 4.0), ("wood_dense", 30.0), ("wood_medium", 30.0), ("wood_open", 30.0), ("wood_aspen", 30.0)):
            t = table(root, name)
            things.append(np.column_stack([t[:, 0], t[:, 2], np.full(len(t), away)]))
        for name, away in (("sage", 0.42), ("rabbitbrush", 0.40)):  # a beast stands between the bushes, not in one; its legs are hidden by those before it
            t = table(root, name)
            things.append(np.column_stack([t[:, 0], t[:, 2], away * t[:, 4]]))
        houses = json.load(open(os.path.join(root, "Buildings", "buildings_places.json")))["places"]
        things.append(np.array([(e["x"], e["z_south"], 30.0) for e in houses]).reshape(-1, 3))
        self.things = np.vstack(things)

    def at(self, x, z):
        """Height and the slopes to the east and the south."""
        a, b = x + self.half, z + self.half
        i, j = int(b), int(a)
        f, g = b - i, a - j
        q = self.h[i:i + 2, j:j + 2]
        y = (q[0, 0] * (1 - g) + q[0, 1] * g) * (1 - f) + (q[1, 0] * (1 - g) + q[1, 1] * g) * f
        return y, (self.h[i, j + 2] - self.h[i, j - 1]) / 3.0, (self.h[i + 2, j] - self.h[i - 1, j]) / 3.0

    def near(self, x, z, reach):
        return self.things[(np.abs(self.things[:, 0] - x) < reach) & (np.abs(self.things[:, 1] - z) < reach)]

    def free(self, x, z, turn, long):
        """Whether a beast of that length has room there: nothing within its distance from any of three points along its body."""
        near = self.near(x, z, 32.0)
        a = math.radians(turn)
        for s in (-0.4 * long, 0.0, 0.4 * long):
            if ((near[:, 0] - x - s * math.cos(a)) ** 2 + (near[:, 1] - z - s * math.sin(a)) ** 2 < near[:, 2] ** 2).any():
                return False
        y, east, south = self.at(x, z)
        return math.hypot(east, south) < 0.16


def places(root, out=None):
    """Lays the herds out over the ground under root and writes the tables (to out, for a trial)."""
    out = out or os.path.join(root, "Scatter")
    ground = Ground(root)
    data = json.load(open(os.path.join(root, "Data", "world.json")))
    column = {k: i for i, k in enumerate(data["frames"]["columns"])}
    road = np.fromfile(os.path.join(root, "Data", "frames.f32"), np.float32).reshape(-1, len(column))[::4]
    road = np.column_stack([road[:, column["x"]], -road[:, column["z"]]]).astype(float)
    tables, posts = {name: [] for name in ANIMALS}, []
    for herd, h in HERDS.items():
        rng = np.random.default_rng(h["seed"])                      # its own, so that no other table changes when a herd does
        a = math.radians(h["turn"])
        along, across = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        stand, mothers, lost = [], [], []
        names = [n for n, count in h["beasts"].items() for _ in range(count)]
        young = [n for n in names if ANIMALS[n][1] in FAMILY]
        grown = [n for n in names if ANIMALS[n][1] not in FAMILY]
        rng.shuffle(grown)
        apart, close = h.get("apart"), h.get("close", 0)
        if apart:
            grown.sort(key=lambda n: ANIMALS[n][1] != "bull")        # the one by himself is placed first
        # A herd is no even sprinkle: its families stand together, with gaps between them.
        knots = [np.array([0.0, 0.0])]
        while len(knots) < h["groups"]:
            q = rng.uniform(-1, 1, 2)
            if q @ q < 1 and min(np.linalg.norm((q - k) * (h["long"], h["wide"])) for k in knots) > 0.55 * min(h["long"], h["wide"]):
                knots.append(q)
        for i, name in enumerate(grown + young):
            species, kind = ANIMALS[name][0], ANIMALS[name][1]
            long = {"elk": 2.0, "pronghorn": 1.2, "bison": 2.9}[species] * (0.6 if kind in FAMILY else 1.0)
            for attempt in range(4000):
                if kind in FAMILY:
                    x0, z0, t0 = mothers[i % len(mothers)] if attempt < 200 else mothers[rng.integers(len(mothers))]
                    r, t = rng.uniform(*FAMILY[kind]), rng.uniform(0, 2 * math.pi)
                    x, z, turn = x0 + r * math.cos(t), z0 + r * math.sin(t), t0 + rng.normal(0, 55)
                    room = 1.1 if species != "bison" else 1.6
                elif i == 0 and apart:
                    x, z = np.array(h["at"]) + apart + rng.normal(0, 1, 2) * (1 + attempt / 100)
                    turn, room = h["drift"] + rng.normal(0, 30), h["room"]
                elif len(grown) - close <= i < len(grown) and attempt < 2000:
                    x0, z0, t0 = stand[rng.integers(1 if apart else 0, len(stand))][:3]
                    r, t = rng.uniform(0.68, 0.95) * long, math.radians(t0 + rng.choice((-1, 1)) * rng.uniform(65, 115))
                    x, z, turn = x0 + r * math.cos(t), z0 + r * math.sin(t), t0 + rng.normal(0, 13)
                    room = 0.66 * long
                else:
                    k = knots[i % len(knots)] if attempt < 800 else rng.uniform(-1, 1, 2)
                    q = k * (h["long"], h["wide"]) + rng.normal(0, 1, 2) * h["loose"] * (1 + attempt / 800)
                    x, z = np.array(h["at"]) + along * q[0] + across * q[1]
                    # Two in three go the herd's way, the others anywhere.
                    turn = h["drift"] + rng.normal(0, 38) if rng.random() < 0.66 else rng.uniform(0, 360)
                    room = h["room"]
                if all(math.hypot(x - e[0], z - e[1]) > (room if min(e[4], long) > 1.0 or kind in FAMILY else 1.2) for e in stand) and ground.free(x, z, turn, long):
                    break
            else:
                lost.append(name)
                continue
            size = float(np.clip(rng.normal(1.0, 0.035), 0.93, 1.07))
            stand.append((x, z, turn, name, long, size))
            if kind in ("cow", "doe"):
                mothers.append((x, z, turn))
            y, east, south = ground.at(x, z)
            tables[name].append((x, y - 0.015, z, turn % 360, size, -east, -south, 0.0, 0.0))
            if np.hypot(road[:, 0] - x, road[:, 1] - z).min() < REACH:
                n = SOLID[name.split("_")[0]] if kind not in FAMILY else 0
                for s in np.arange(-n, n + 1) * 0.34 * long * size:
                    posts.append((x + s * math.cos(math.radians(turn)), y, z + s * math.sin(math.radians(turn)), 0.0, 1.0, 0.0, 0.0, 0.0, 0.0))
        d = [np.hypot(road[:, 0] - e[0], road[:, 1] - e[1]).min() for e in stand]
        print(f"{herd}: {len(stand)} of {len(names)}, {min(d):.0f} to {max(d):.0f} m from the road" + (f"; no room for {lost}" if lost else ""))
    for name, rows in tables.items():
        np.array(rows, np.float32).reshape(-1, 9).tofile(os.path.join(out, f"animal_{name}.f32"))
    np.array(posts, np.float32).reshape(-1, 9).tofile(os.path.join(out, "animal_posts.f32"))
    print(f"{sum(len(r) for r in tables.values())} animals, {len(posts)} posts")


if __name__ == "__main__":
    root = os.path.join(sys.argv[1], "World")
    what = sys.argv[2] if len(sys.argv) > 2 else "all"
    if what in ("all", "skins"):
        os.makedirs(os.path.join(root, "Animals"), exist_ok=True)
        save(skins(os.path.join(root, "Animals"), list(ANIMALS)), os.path.join(root, "Animals", "animals.glb"))
    if what in ("all", "places"):
        places(root)
