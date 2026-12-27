"""A driver at the wheel of every car, for the views from outside: Import/Cars/driver/driver_<key>.glb in the car's frame, the axes of Import/Cars/parts/<key>.glb.
cars_prepare.py hangs it under a node of its own (Outside), so that the game leaves it out from the driver's seat and keeps only its shadow.

Usage: python driver.py fetch            MakeHuman's base mesh, body shapes and rig (CC0) into Import/Cars/driver/source
       python driver.py <key...>         one figure per car (starts Blender, whose path stands in GLP_BLENDER)
       blender --background --python driver.py -- <key...> [--draft] [--pose]
                                         --draft: a coarse cloth, a minute a car; --pose: the body alone, no cloth (work/<key>.npz to look at)
GLP_DRIVER_OUT=<folder>: the finished files go there, for a trial.

One figure, one overall, one helmet; what differs from car to car is numbers. The seat, the steering wheel, the roof, the pedals' bulkhead and the belt's guide are read
from the car's own file; CARS below holds what is a matter of taste (how far the figure slouches, where the hands lie, the colours).

How it is made, and why so:
- The body is only there to be dressed: it is posed joint by joint (Figure.pose), the arms and legs by two-bone inverse kinematics from the seat to the rim and to the
  pedals, the fingers closed joint by joint until they touch the rim's tube.
- The overall is simulated: it is cut for a man who stands, as real ones are, and is carried along while the body sits down and reaches for the wheel. The folds at
  elbow, waist and lap come from that. Modelled folds look like modelled folds.
- What the seat, the helmet or the overall hides is cut away at the end; the triangles go where the eye does."""
import hashlib
import json
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
UNREAL = os.path.dirname(os.path.dirname(HERE))
CARS_DIR = os.path.join(UNREAL, "Import", "Cars")
HOME = os.path.join(CARS_DIR, "driver")
OUT = os.environ.get("GLP_DRIVER_OUT") or HOME          # where the finished files go; another folder for a trial
SOURCE = os.path.join(HOME, "source")
MODELS = os.path.join(os.path.dirname(UNREAL), "game", "assets", "models")
MAKEHUMAN = "https://raw.githubusercontent.com/makehumancommunity/makehuman/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/"
FILES = ("3dobjs/base.obj", "rigs/default.mhskel", "rigs/default_weights.mhw", "targets/macrodetails/caucasian-male-young.target", "targets/macrodetails/universal-male-young-averagemuscle-maxweight.target")


def fetch():
    """The files stay data: read as text, never run."""
    import urllib.request
    os.makedirs(SOURCE, exist_ok=True)
    for name in FILES:
        path = os.path.join(SOURCE, os.path.basename(name))
        if not os.path.exists(path):
            data = urllib.request.urlopen(urllib.request.Request(MAKEHUMAN + name, headers={"User-Agent": "Mozilla/5.0 (asset fetch)"}), timeout=120).read()
            open(path, "wb").write(data)
        print(os.path.basename(name), os.path.getsize(path))


if __name__ == "__main__" and "bpy" not in sys.modules:
    if sys.argv[1:] == ["fetch"]:
        fetch()
        sys.exit(0)
    blender = os.environ.get("GLP_BLENDER") or sys.exit("GLP_BLENDER: Blender's path is not set")
    for key in [a for a in sys.argv[1:] if not a.startswith("--")]:
        subprocess.run([blender, "--background", "--factory-startup", "--python", os.path.abspath(__file__), "--", key, *[a for a in sys.argv[1:] if a.startswith("--")]], check=True)
    sys.exit(0)

sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from prepare_car_model import load, subtree, world_matrices  # noqa: E402
from prepare_model_car import read_accessor  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402
import cabin_lib as lib  # noqa: E402
from cabin_lib import Geo  # noqa: E402

TALL = 1.725          # the figure's height in metres; a car with a low roof gets a smaller man (CARS)
GLOVE = 0.0016        # the glove's thickness
THICK = {2: 0.0085, 3: 0.0088, 4: 0.0083, 5: 0.0072}     # from a finger's bone to the skin of its pad, at the root of the finger
TIP = {2: 0.0074, 3: 0.0068, 4: 0.0066, 5: 0.0052}       # and round its last bone
X, Y, Z = np.eye(3)

# What is a matter of taste, per car. lean: how far the chest leans back from upright (None: along the car's own backrest); tuck: the pelvis tips back further than the
# chest by that; slouch: how much the spine rounds; nod: the head's pitch (- looks down); look: yaw and roll of the head; hands: the clock angle of the left and the right
# hand above the horizontal; elbows: how far they stand out from hanging straight down.
CARS = {
    "flat12": {"tall": 1.66, "lean": 26.0, "slouch": 12.0, "sink": (0.076, 0.016), "look_of": "blue", "guide": (-0.565, -0.345, 0.395)},
    "brz": {"tall": 1.66, "lean": 25.0, "slouch": 10.0, "sink": (0.158, 0.014), "look_of": "stone"},
    "v8": {"slot": True, "lean": 17.1, "slouch": 8.0, "sink": (0.065, 0.075), "protract": -9.0, "look_of": "grey"},
    "458": {"slot": True, "lean": 20.1, "slouch": 8.0, "sink": (0.038, 0.075), "protract": -9.0, "look_of": "blue"},
    "clio": {"lean": 13.8, "slouch": 14.0, "sink": (0.040, 0.075), "protract": 3.0, "look_of": "navy"},
    "estate": {"lean": 20.9, "slouch": 8.0, "sink": (0.020, 0.075), "protract": -7.0, "look_of": "navy"},
    "five": {"lean": 20.4, "slouch": 8.0, "sink": (0.088, 0.004), "protract": 13.0, "look_of": "red"},
    "fleet": {"lean": 22.2, "slouch": 14.0, "sink": (0.020, 0.004), "protract": 13.0, "look_of": "red"},
    "hothatch": {"lean": 18.3, "slouch": 8.0, "sink": (0.064, 0.020), "protract": 8.0, "look_of": "blue"},
    # He sits up: leaning back like the others he did not reach this wheel (his arms were 29 and 24 mm too short), and his fingers closed in front of the rim, through its spoke.
    "turbohatch": {"lean": 7.0, "slouch": 20.0, "sink": (0.051, 0.004), "protract": 13.0, "look_of": "stone"},
    "saloon": {"lean": 17.5, "slouch": 8.0, "sink": (0.020, 0.016), "protract": 8.0, "look_of": "stone"},
}
USUAL = {"lean": None, "tuck": 14.0, "slouch": 10.0, "nod": -4.0, "look": (4.0, 1.5), "hands": (15.0, 12.0), "elbows": (24.0, 28.0), "sink": (0.020, 0.016), "knees": (9.0, 5.0)}

# Colours, linear: the overall, its belt and stripes, gloves; the helmet's shell and its one stripe (width in metres).
LOOKS = {
    "navy": {"suit": (0.031, 0.043, 0.080), "band": (0.150, 0.180, 0.212), "glove": 0.034, "leather": (0.088, 0.043, 0.021), "thread": 0.26, "shell": (0.74, 0.69, 0.56), "mark": (0.035, 0.050, 0.100), "stripe": 0.046},
    "blue": {"suit": (0.036, 0.057, 0.103), "band": (0.270, 0.295, 0.315), "glove": 0.034, "leather": (0.036, 0.034, 0.033), "thread": 0.14, "shell": (0.77, 0.75, 0.70), "mark": (0.040, 0.075, 0.190), "stripe": 0.046},
    "stone": {"suit": (0.150, 0.134, 0.106), "band": (0.042, 0.050, 0.068), "glove": 0.036, "leather": (0.088, 0.043, 0.021), "thread": 0.26, "shell": (0.76, 0.75, 0.71), "mark": (0.300, 0.040, 0.030), "stripe": 0.046},
    "grey": {"suit": (0.076, 0.080, 0.087), "band": (0.038, 0.042, 0.046), "glove": 0.034, "leather": (0.036, 0.034, 0.033), "thread": 0.14, "shell": (0.78, 0.78, 0.76), "mark": (0.036, 0.095, 0.060), "stripe": 0.046},
    "red": {"suit": (0.110, 0.022, 0.019), "band": (0.400, 0.360, 0.276), "glove": 0.034, "leather": (0.036, 0.034, 0.033), "thread": 0.14, "shell": (0.75, 0.71, 0.60), "mark": (0.036, 0.036, 0.040), "stripe": 0.046},
}


def log(*words):
    print("[driver]", *words, flush=True)


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def turn(axis, degrees):
    """The rotation about an axis, right-handed."""
    x, y, z = unit(axis)
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s], [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def basis(d, h):
    """An orthonormal frame (as columns) whose first axis is d and whose second is as near h as it can be."""
    d = unit(d)
    h = unit(np.asarray(h, float) - d * (d @ h))
    return np.column_stack([d, h, np.cross(d, h)])


def between(a, b, share):
    """The rotation share of the way from a to b (0 to 1), the short way round."""
    r = np.asarray(b) @ np.asarray(a).T
    angle = math.acos(max(-1.0, min(1.0, (np.trace(r) - 1) / 2)))
    if angle < 1e-6:
        return np.array(a)
    axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return turn(axis, math.degrees(angle) * share) @ a


# ---------------------------------------------------------------- the car

def blender_axes(p):
    return np.column_stack([p[:, 0], -p[:, 2], p[:, 1]])


def tree_of(triangles):
    return BVHTree.FromPolygons(triangles.reshape(-1, 3).tolist(), np.arange(len(triangles) * 3).reshape(-1, 3).tolist())


class Car:
    """What the figure has to fit, read from the car's own file (Blender's axes: x right, y forward, z up, metres)."""

    def __init__(self, key):
        self.key = key
        path = os.path.join(CARS_DIR, f"{key}.glb")
        self.path = path if os.path.exists(path) else os.path.join(MODELS, f"{key}.glb")
        doc, blob = load(self.path)
        worlds, _ = world_matrices(doc)
        names = [n.get("name", "") for n in doc["nodes"]]
        T, top, mat = [], [], []
        for t in doc["nodes"][names.index("CarModel")]["children"]:
            for i in subtree(doc, t):
                node = doc["nodes"][i]
                if "mesh" not in node:
                    continue
                for p in doc["meshes"][node["mesh"]]["primitives"]:
                    at = blender_axes(read_accessor(doc, blob, p["attributes"]["POSITION"]) @ worlds[i][:3, :3].T + worlds[i][:3, 3])
                    index = read_accessor(doc, blob, p["indices"]).astype(np.int64).ravel() if "indices" in p else np.arange(len(at))
                    index = index[: len(index) // 3 * 3].reshape(-1, 3)
                    T.append(at[index])
                    top += [names[t]] * len(index)
                    mat += [doc["materials"][p["material"]].get("name", "") if "material" in p else ""] * len(index)
        self.T, self.top, self.mat = np.concatenate(T), np.array(top), np.array(mat)
        at = lambda name: worlds[names.index(name)]
        self.eye = blender_axes(at("Eye")[:3, 3][None])[0]
        s = at("Steering")
        self.hub, self.axis, self.side = (blender_axes(s[:3, i][None])[0] for i in (3, 1, 0))
        self.axis, self.side = unit(self.axis), unit(self.side)
        self.up = np.cross(self.axis, self.side)
        if self.up[2] < 0:
            self.up, self.side = -self.up, -self.side
        self.whole = self.top != "Steering"
        glass = np.array([m.startswith("GLP_Glass") for m in self.mat])
        self.is_seat = (self.top == "Cabin_Seats") | (self.mat == "Seats")      # Seats: the saloon, whose cabin is still the old model's
        self.solid = tree_of(self.T[self.whole & ~glass])
        near = self.T.mean(1)
        mine = (np.abs(near[:, 0] - self.eye[0]) < 0.34) & (np.abs(near[:, 1] - self.eye[1]) < 0.85)
        self.seat_T = self.T[self.is_seat & mine] if self.is_seat.any() else self.T[mine & self.whole & (np.abs(near[:, 1] - self.eye[1]) < 0.7) & (near[:, 2] < self.eye[2] + 0.1)]
        self.seat = tree_of(self.seat_T)
        self._rim()
        self._cushion()

    def _rim(self):
        """The rim as a ring with an oval section: radius of its middle line, half its section across (a, in the wheel's plane) and along the column (b)."""
        q = self.T[self.top == "Steering"].reshape(-1, 3) - self.hub
        h, u, v = q @ self.axis, q @ self.side, q @ self.up
        r, angle = np.hypot(u, v), np.degrees(np.arctan2(v, u)) % 360
        # Where no spoke meets it: the section measured at every 6 degrees, the middle one of them.
        found = []
        for a in range(0, 360, 6):
            here = np.abs((angle - a + 180) % 360 - 180) < 3
            if here.sum() < 8:
                continue
            outer = np.percentile(r[here], 99.5)
            shell = here & (r > outer - 0.008)
            found.append((outer, h[shell].min(), h[shell].max()))
        outer, low, high = np.median(np.array(found), axis=0)
        inner = []
        for a in range(0, 360, 6):
            here = (np.abs((angle - a + 180) % 360 - 180) < 3) & (r > outer - 0.05) & (np.abs(h - (low + high) / 2) < 0.006)
            if here.sum() > 4:
                inner.append(np.sort(r[here])[0])
        inner = float(np.percentile(inner, 75)) if inner else outer - 0.032
        inner = max(inner, outer - 0.042)
        self.rim, self.rim_a, self.rim_b, self.rim_h = (outer + inner) / 2, (outer - inner) / 2, max((high - low) / 2, 0.009), (high + low) / 2

    def rim_distance(self, points):
        """Metres from the rim's surface (negative inside), for points in the car's frame."""
        q = np.atleast_2d(points) - self.hub
        h, r = q @ self.axis - self.rim_h, np.hypot(q @ self.side, q @ self.up)
        a, b = self.rim_a, self.rim_b
        k = np.hypot((r - self.rim) / a, h / b)
        return (k - 1.0) * np.where(k > 1e-9, np.hypot(r - self.rim, h) / np.maximum(k, 1e-9), min(a, b))

    def on_rim(self, clock):
        """Middle of the rim's tube, its direction (counter-clockwise seen by the driver) and the outward direction, at an angle from three o'clock."""
        a = math.radians(clock)
        out = self.side * math.cos(a) + self.up * math.sin(a)
        along = -self.side * math.sin(a) + self.up * math.cos(a)
        return self.hub + out * self.rim + self.axis * self.rim_h, along, out

    def first_kinds(self):
        """A ray through the whole car that also says what it met: glass, seat or other."""
        kind = np.where(np.char.startswith(self.mat[self.whole].astype(str), "GLP_Glass"), "glass", np.where(self.is_seat[self.whole], "seat", "other"))
        tree = tree_of(self.T[self.whole])

        def look(origin, direction, reach):
            hit = tree.ray_cast(Vector(origin), Vector(direction), reach)
            return None if hit[0] is None else (np.array(hit[0]), str(kind[hit[2]]))
        return look

    def ray(self, tree, origin, direction, reach=4.0):
        hit = tree.ray_cast(Vector(origin), Vector(direction), reach)
        return None if hit[0] is None else np.array(hit[0])

    def _cushion(self):
        """The seat as two height maps: the cushion from above, the backrest from ahead; its middle from the two bolsters."""
        xs = np.arange(self.eye[0] - 0.30, self.eye[0] + 0.301, 0.01)
        row = np.array([p[2] if (p := self.ray(self.seat, (x, self.eye[1] + 0.15, self.eye[2] - 0.16), (0, 0, -1))) is not None else np.nan for x in xs])
        left, right = xs < self.eye[0] - 0.09, xs > self.eye[0] + 0.09
        self.seat_x = self.eye[0]
        if np.isfinite(row[left]).any() and np.isfinite(row[right]).any():
            crown = [xs[s][np.nanargmax(row[s])] for s in (left, right)]
            if abs((crown[0] + crown[1]) / 2 - self.eye[0]) < 0.05:
                self.seat_x = (crown[0] + crown[1]) / 2
        self.map_x = np.arange(self.seat_x - 0.32, self.seat_x + 0.321, 0.016)
        self.map_y = np.arange(self.eye[1] - 0.62, self.eye[1] + 0.70, 0.016)
        self.map_z = np.arange(self.eye[2] - 0.80, self.eye[2] + 0.26, 0.016)
        self.back_map = np.array([[p[1] if (p := self.ray(self.seat, (x, self.eye[1] + 0.12, z), (0, -1, 0), 0.9)) is not None else np.nan for z in self.map_z] for x in self.map_x])
        # The backrest's middle line (within 5 cm of the middle), from the hips to the shoulders: y = a + b z.
        with np.errstate(all="ignore"):
            middle = np.nanmean(self.back_map[np.abs(self.map_x - self.seat_x) < 0.05], axis=0)
        low, high = self.eye[2] - 0.42, self.eye[2] - 0.12
        fit = (self.map_z > low) & (self.map_z < high) & np.isfinite(middle)
        self.back_slope, self.back_at = np.polyfit(self.map_z[fit], middle[fit], 1)
        self.lean = math.degrees(math.atan(-self.back_slope))
        self.cushion_map = np.full((len(self.map_x), len(self.map_y)), np.nan)
        for i, x in enumerate(self.map_x):
            for j, y in enumerate(self.map_y):
                # From just in front of the backrest's face, so that the ray does not start inside it.
                z = min(self.eye[2] - 0.10, (y - 0.02 - self.back_at) / self.back_slope if y - 0.02 < self.back_at + self.back_slope * (self.eye[2] - 0.8) else 9.0)
                if z < self.eye[2] - 0.75:
                    continue
                p = self.ray(self.seat, (x, y, z), (0, 0, -1), 0.8)
                if p is not None:
                    self.cushion_map[i, j] = p[2]
        # What rises steeply towards the back is the backrest seen from above, not a seat to sink into.
        rise = np.gradient(self.cushion_map, self.map_y, axis=1)
        steep = ~(rise > -0.55)
        self.cushion_map[steep] = np.nan

    @staticmethod
    def _look_up(table, us, vs, u, v):
        i = np.clip(np.round((u - us[0]) / (us[1] - us[0])).astype(int), 0, len(us) - 1)
        j = np.clip(np.round((v - vs[0]) / (vs[1] - vs[0])).astype(int), 0, len(vs) - 1)
        inside = (u >= us[0]) & (u <= us[-1]) & (v >= vs[0]) & (v <= vs[-1])
        return np.where(inside, table[i, j], np.nan)

    def into_back(self, p):
        """How deep points stand in the backrest, metres (nan where there is none)."""
        return self._look_up(self.back_map, self.map_x, self.map_z, p[:, 0], p[:, 2]) - p[:, 1]

    def into_cushion(self, p):
        return self._look_up(self.cushion_map, self.map_x, self.map_y, p[:, 0], p[:, 1]) - p[:, 2]


# ---------------------------------------------------------------- the man

FINGERS = {2: "index", 3: "middle", 4: "ring", 5: "little"}


class Figure:
    """MakeHuman's base mesh as a man of TALL metres, standing at the origin facing +y; its rig, and what poses it."""

    def __init__(self, tall=TALL):
        source = lambda name: os.path.join(SOURCE, name)
        V, group, self.groups = [], None, {}
        for line in open(source("base.obj"), encoding="utf-8"):
            if line.startswith("v "):
                V.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("g "):
                group = self.groups.setdefault(line.split()[1], [])
            elif line.startswith("f "):
                group.append([int(w.split("/")[0]) - 1 for w in line.split()[1:]])
        V = np.array(V)
        for name, share in (("caucasian-male-young", 1.0), ("universal-male-young-averagemuscle-maxweight", 0.12)):
            for line in open(source(name + ".target"), encoding="utf-8"):
                if line.strip() and not line.startswith("#"):
                    i, x, y, z = line.split()
                    V[int(i)] += share * np.array([float(x), float(y), float(z)])
        body = np.unique(np.array(self.groups["body"]))
        scale = self.scale = tall / np.ptp(V[body, 1])
        # MakeHuman: x to the figure's left, y up, z to its front, decimetres.
        axes = lambda p: np.column_stack([-p[:, 0], p[:, 2], p[:, 1]]) * scale
        self.P = axes(V)
        rig = json.load(open(source("default.mhskel"), encoding="utf-8"))
        joints = {k: axes(V[v]).mean(0) for k, v in rig["joints"].items()}
        self.bones, self.order = {}, []
        waiting = dict(rig["bones"])
        while waiting:
            for name in [n for n, b in waiting.items() if b["parent"] is None or b["parent"] in self.bones]:
                b = waiting.pop(name)
                self.bones[name] = (b["parent"], joints[b["head"]], joints[b["tail"]])
                self.order.append(name)
        weights = json.load(open(source("default_weights.mhw"), encoding="utf-8"))["weights"]
        self.W = {n: (np.array([i for i, _ in w], int), np.array([x for _, x in w], float)) for n, w in weights.items() if w}
        total = np.zeros(len(V))
        for i, w in self.W.values():
            np.add.at(total, i, w)
        self.W = {n: (i, w / np.maximum(total[i], 1e-9)) for n, (i, w) in self.W.items()}
        body = np.unique(np.array(self.groups["body"]))
        main, every = np.zeros(len(V)), {}
        for name, (i, w) in self.W.items():
            every[name] = np.zeros(len(V))
            np.add.at(every[name], i, w)
        for name in ("root", "pelvis.L", "pelvis.R", "spine05", "spine04", "spine03", "spine02", "spine01", "upperleg01.L", "upperleg01.R", "upperleg02.L", "upperleg02.R"):
            main += every[name]
        self.trunk = body[main[body] > 0.8]
        used, inverse = np.unique(np.array(self.groups["helper-tights"], int), return_inverse=True)
        self.under = used, inverse.reshape(-1, 4)
        self.trunk_bones = {n for n, w in every.items() if w[self.trunk].max() > 0}
        self._hands()

    head = lambda self, name: self.bones[name][1]
    tail = lambda self, name: self.bones[name][2]

    def _hands(self):
        """Each hand's own axes in the rest pose: f along the middle metacarpal, l to the thumb's side, p out of the palm; how deep the knuckles lie under the palm."""
        self.hand = {}
        body = tree_of(self.P[np.array([[a, b, c] for f in self.groups["body"] for a, b, c in ((f[0], f[1], f[2]), (f[0], f[2], f[3]))])])
        for s in "LR":
            wrist, k2, k3, k5 = (self.head(f"{n}.{s}") for n in ("wrist", "finger2-1", "finger3-1", "finger5-1"))
            f = unit(k3 - wrist)
            across = unit((k2 - k5) - f * ((k2 - k5) @ f))
            p = np.cross(f, across)
            curl = self.tail(f"finger3-3.{s}") - k3
            if curl @ p < 0:
                p = -p
            hit = body.ray_cast(Vector(k3 - f * 0.012), Vector(p), 0.05)
            depth = hit[3] if hit[0] is not None else 0.014
            self.hand[s] = {"frame": np.column_stack([f, across, p]), "wrist": wrist, "knuckle": k3, "depth": depth}

    def chain(self, name):
        while name is not None:
            yield name
            name = self.bones[name][0]

    def place(self, R, hips):
        """The joints' places for the bones' rotations R (a bone without one goes with its parent); hips: where the middle between the hip joints goes."""
        rest = (self.head("upperleg01.L") + self.head("upperleg01.R")) / 2
        full, at = {}, {}
        for name in self.order:
            parent, head, _ = self.bones[name]
            full[name] = R.get(name, full[parent] if parent else np.eye(3))
            at[name] = np.zeros(3) if parent is None else at[parent] + full[parent] @ (head - self.bones[parent][1])
        move = np.asarray(hips) - (at["root"] + full["root"] @ (rest - self.head("root")))
        return full, {n: p + move for n, p in at.items()}

    def skin(self, full, at, only=None):
        """The mesh (every vertex MakeHuman knows, helpers too) in the pose: blended linearly. only: for the bones that matter to these vertices, when time counts."""
        P = self.P
        out = np.zeros_like(P)
        for name, (index, w) in self.W.items():
            if only is not None and name not in self.trunk_bones:
                continue
            out[index] += w[:, None] * ((P[index] - self.head(name)) @ full[name].T + at[name])
        return out

    @staticmethod
    def bend(start, end, first, second, pole):
        """The middle joint of two bones of given lengths from start to end, bent towards pole; the reach is shortened if they are too short."""
        d = end - start
        far = np.linalg.norm(d)
        far_in = min(far, (first + second) * 0.995)
        d = d / far
        along = (first ** 2 - second ** 2 + far_in ** 2) / (2 * far_in)
        off = math.sqrt(max(first ** 2 - along ** 2, 0.0))
        side = np.asarray(pole, float)
        side = unit(side - d * (side @ d))
        return start + d * along + side * off, start + d * far_in

    def limb(self, R, names, start, end, pole, hinge=None):
        """Rotations of an arm or a leg: names = first bones, second bones, the end's bone. hinge: the joint's axis in the rest pose where the limb is straight there."""
        a0, b0, c0 = self.head(names[0][0]), self.head(names[1][0]), self.head(names[2])
        middle, end = self.bend(start, end, np.linalg.norm(b0 - a0), np.linalg.norm(c0 - b0), pole)
        h0 = np.cross(b0 - a0, c0 - b0) if hinge is None else np.asarray(hinge, float)
        h1 = np.cross(middle - start, end - middle)
        first = basis(middle - start, h1) @ basis(b0 - a0, h0).T
        second = basis(end - middle, h1) @ basis(c0 - b0, h0).T
        for n in names[0]:
            R[n] = first
        for n in names[1]:
            R[n] = second
        return middle, end

    # ---- the pose

    def sit(self, car, want, hips, hands=True):
        """The rotations of every joint for a car, the pelvis at hips (hands: the fingers too). Returns (R, notes)."""
        R, notes = {}, {}
        lean = car.lean if want["lean"] is None else want["lean"]
        yaw, roll = want["look"]
        chest = lean + 1.0
        pelvis = lean + want["tuck"]
        R["root"] = turn(X, pelvis)
        # The spine from the pelvis to the shoulders: it rounds, the shoulder blades on the backrest, the neck coming forward to bring the eyes level.
        for name, share, curl in (("spine05", 0.25, 0.0), ("spine04", 0.6, 0.0), ("spine03", 0.9, 0.0), ("spine02", 1.0, 0.0), ("spine01", 1.0, 1.0)):
            R[name] = turn(Z, 0.10 * yaw * share) @ turn(X, pelvis + (chest - pelvis) * share - want["slouch"] * curl)
        top = chest - want["slouch"]
        for name, share in (("neck01", 0.35), ("neck02", 0.6), ("neck03", 0.85), ("head", 1.0)):
            R[name] = turn(Z, yaw * share) @ turn(Y, roll * share) @ turn(X, top + (want["nod"] - top) * share)
        for s, sign in (("L", -1.0), ("R", 1.0)):
            # The shoulder blades slide forward and up as the arms reach out.
            R[f"clavicle.{s}"] = R["spine01"] @ turn(Z, sign * want.get("protract", 9.0)) @ turn(Y, sign * -want.get("shrug", 3.0))
            R[f"shoulder01.{s}"] = R["spine01"] @ turn(Z, sign * want.get("protract", 9.0) * 1.5) @ turn(Y, sign * -want.get("shrug", 3.0))
        full, at = self.place(R, hips)
        for s, sign, clock, out in (("L", -1.0, 180.0 - want["hands"][0], want["elbows"][0]), ("R", 1.0, want["hands"][1], want["elbows"][1])):
            H, wrist = self.grip(car, s, clock, want)
            a = math.radians(out)
            pole = np.array([sign * math.sin(a), -0.18, -math.cos(a)])
            shoulder = at[f"upperarm01.{s}"]
            elbow, reached = self.limb(R, ((f"upperarm01.{s}", f"upperarm02.{s}"), (f"lowerarm01.{s}", f"lowerarm02.{s}"), f"wrist.{s}"), shoulder, wrist, pole)
            notes[f"reach {s}"] = round(float(np.linalg.norm(wrist - shoulder)), 3)
            notes[f"short {s}"] = round(float(np.linalg.norm(wrist - reached)), 3)
            fore = R[f"lowerarm02.{s}"]
            # The hand's turn about the forearm is shared out along it, as the two bones of a real one do.
            axis = unit(wrist - elbow)
            swing = H @ fore.T
            twist = math.degrees(2 * math.atan2(np.array([swing[2, 1] - swing[1, 2], swing[0, 2] - swing[2, 0], swing[1, 0] - swing[0, 1]]) @ axis, 1 + np.trace(swing)))
            R[f"lowerarm01.{s}"] = turn(axis, twist * 0.30) @ fore
            R[f"lowerarm02.{s}"] = turn(axis, twist * 0.75) @ fore
            R[f"wrist.{s}"] = H
            notes[f"wrist {s}"] = round(math.degrees(math.acos(np.clip((H @ self.hand[s]["frame"][:, 0]) @ axis, -1, 1))))
            notes[f"twist {s}"] = round(twist)
            notes[f"elbow {s}"] = round(math.degrees(math.acos(np.clip(unit(elbow - shoulder) @ axis, -1, 1))))
            if hands:
                self.close(car, s, R, H, wrist)
        self.legs(car, want, R, at, notes)
        return R, notes

    def grip(self, car, s, clock, want):
        """The hand's rotation and the wrist's place for a hand round the rim at a clock angle: the tube lies slantwise across the palm, from the root of the index finger to
        the heel of the hand, so that the wrist stays nearly straight."""
        centre, along, out = car.on_rim(clock)
        up = along if along[2] > 0 else -along
        roll, slant = math.radians(want.get("roll", 18.0)), math.radians(want.get("slant", 24.0))
        ahead = -car.axis * math.cos(roll) + out * math.sin(roll)          # the metacarpals' direction square to the tube: away from the driver, a little outward
        palm = -out * math.cos(roll) - car.axis * math.sin(roll)           # out of the palm, into the tube
        f = ahead * math.cos(slant) + up * math.sin(slant)
        thumb = up * math.cos(slant) - ahead * math.sin(slant)
        rest = self.hand[s]
        H = np.column_stack([f, thumb, palm]) @ rest["frame"].T
        thick = car.rim_a * car.rim_b / math.hypot(car.rim_b * math.cos(roll), car.rim_a * math.sin(roll))
        knuckle = centre - palm * (rest["depth"] + GLOVE + thick - 0.002) + f * 0.012
        return H, knuckle - H @ (rest["knuckle"] - rest["wrist"])

    def close(self, car, s, R, H, wrist):
        """Closes the fingers joint by joint: each phalanx turns until it touches the rim's tube, or as far as a joint goes. The body's hand at rest is spread, and bent about axes square to each finger its
        tips lay a third of a finger apart on the rim. A real fist's axes lean, so that the fingers come together as they bend: each one's lean here is the least that brings it to its neighbour, the
        middle finger first."""
        frame = self.hand[s]["frame"]
        at = lambda rest: wrist + H @ (rest - self.hand[s]["wrist"])
        laid = {}
        def bend(finger, lean):
            """The finger closed about axes leaning by so many degrees in the palm's plane: its bones' rotations, and points along its last two bones with the glove's radius there."""
            names = [f"finger{finger}-{i}.{s}" for i in (1, 2, 3)]
            axis = turn(frame[:, 2], lean) @ unit(np.cross(unit(self.tail(names[0]) - self.head(names[0])), frame[:, 2]))
            bent, joint, turns, points = 0.0, at(self.head(names[0])), {}, []
            for name, most, least, wide in zip(names, (88.0, 105.0, 70.0), (18.0, 12.0, 8.0), (None, (1.22, 1.10), (1.10, 1.0))):
                bone = self.tail(name) - self.head(name)
                for more in np.arange(0.0, most + 0.1, 1.5):
                    r = H @ turn(axis, bent + more)
                    samples = joint + (r @ bone)[None] * np.array([[0.45], [0.75], [1.0]])
                    if more >= least and car.rim_distance(samples).min() <= THICK[finger] + GLOVE:
                        break
                bent += more
                turns[name] = H @ turn(axis, bent)
                if wide:
                    share = np.linspace(0.0, 1.0, 9)
                    points.append(np.column_stack([joint + (turns[name] @ bone)[None] * share[:, None], TIP[finger] * np.interp(share, (0, 1), wide) + GLOVE]))
                joint = joint + turns[name] @ bone
            return turns, np.concatenate(points)
        for finger, beside in ((3, None), (2, 3), (4, 3), (5, 4)):
            laid[finger] = bend(finger, 0.0)
            if beside is None:
                continue
            other = laid[beside][1]
            gap = lambda made: (np.linalg.norm(made[1][:, None, :3] - other[None, :, :3], axis=2) - made[1][:, None, 3] - other[None, :, 3]).min()
            way = 1.0 if gap(bend(finger, 3.0)) < gap(bend(finger, -3.0)) else -1.0
            for lean in np.arange(0.0, 20.1, 0.5):
                laid[finger] = bend(finger, way * lean)
                if gap(laid[finger]) <= -0.0004:
                    break
        for turns, _ in laid.values():
            R.update(turns)
        # The thumb lies along the near side of the rim: three small turns searched for the least gap, the least strain.
        names = [f"finger1-{i}.{s}" for i in (1, 2, 3)]
        bones = [self.tail(n) - self.head(n) for n in names]
        base = at(self.head(names[0]))
        sign = -1.0 if s == "L" else 1.0
        best = None
        flex = unit(np.cross(bones[1], frame[:, 2]))
        for open_ in np.arange(-30, 41, 7.0):
            for down in np.arange(-20, 56, 7.0):
                for curl in np.arange(0, 56, 7.0):
                    r1 = H @ turn(frame[:, 0], sign * open_) @ turn(flex, down * 0.5)
                    r2 = H @ turn(frame[:, 0], sign * open_) @ turn(flex, down * 0.5 + curl * 0.5)
                    r3 = H @ turn(frame[:, 0], sign * open_) @ turn(flex, down * 0.5 + curl * 1.3)
                    j1 = base + r1 @ bones[0]
                    j2 = j1 + r2 @ bones[1]
                    j3 = j2 + r3 @ bones[2]
                    gap = car.rim_distance(np.array([j1, (j1 + j2) / 2, j2, (j2 + j3) / 2, j3])) - np.array([0.013, 0.0115, 0.0105, 0.0100, 0.0095]) - GLOVE
                    near = (j3 - car.hub) @ car.axis - car.rim_h        # on the driver's side of the rim, not round its far side
                    cost = (np.minimum(gap, 0) ** 2).sum() * 40 + (np.maximum(gap[1:], 0) ** 2).sum() + 1e-7 * (open_ ** 2 + 0.6 * down ** 2 + 0.6 * curl ** 2) + max(0.0, 0.004 - near) ** 2 * 6
                    if best is None or cost < best[0]:
                        best = (cost, r1, r2, r3)
        for name, r in zip(names, best[1:]):
            R[name] = r

    def legs(self, car, want, R, at, notes):
        """Right foot on the accelerator, left foot on its rest: the bulkhead and the floor are found with rays."""
        for s, sign, across, out in (("L", -1.0, -0.115, want["knees"][0]), ("R", 1.0, 0.105, want["knees"][1])):
            x = car.hub[0] + across
            floor = car.ray(car.solid, (x, car.hub[1] + 0.12, car.hub[2] - 0.22), (0, 0, -1))
            floor = floor[2] if floor is not None else car.eye[2] - 0.80
            wall = car.ray(car.solid, (x, car.hub[1] - 0.05, floor + 0.13), (0, 1, 0))
            wall = min(wall[1], car.hub[1] + 0.52) if wall is not None else car.hub[1] + 0.40
            # The foot stands on its heel, the ball of it against the pedal: its sole leans back from the wall.
            pitch = want.get("feet", (52.0, 47.0))[0 if s == "L" else 1]
            foot0, toe0 = self.head(f"foot.{s}"), self.tail(f"toe1-1.{s}")
            sole = self.P[np.unique(np.array(self.groups["body"]))]
            sole = sole[(sole[:, 0] * sign > 0) & (sole[:, 2] < foot0[2] - 0.02)]
            F = turn(Z, -sign * 7.0) @ turn(X, pitch)
            q = (sole - foot0) @ F.T
            ankle = np.array([x, wall - 0.022 - q[:, 1].max(), floor + 0.012 - q[:, 2].min()])
            a = math.radians(out)
            hip = at[f"upperleg01.{s}"]
            knee, reached = self.limb(R, ((f"upperleg01.{s}", f"upperleg02.{s}"), (f"lowerleg01.{s}", f"lowerleg02.{s}"), f"foot.{s}"), hip, ankle, (sign * math.sin(a), 0.25, math.cos(a)), hinge=(-1.0, 0.0, 0.0))
            R[f"foot.{s}"] = F
            # The flesh of the seat goes part of the way with the thigh.
            R[f"pelvis.{s}"] = between(R["root"], R[f"upperleg01.{s}"], 0.12)
            notes[f"knee {s}"] = np.round(knee, 3).tolist()
            notes[f"leg short {s}"] = round(float(np.linalg.norm(ankle - reached)), 3)


# ---------------------------------------------------------------- what he wears besides

def flat_of(theta, a):
    """The shell laid flat round its crown, metres: a sheet to cut patterns from."""
    return np.stack([theta * np.sin(a), theta * np.cos(a)], -1) * 0.150


def from_flat(q):
    return np.hypot(q[..., 0], q[..., 1]) / 0.150, np.arctan2(q[..., 0], q[..., 1])


VISOR = {"high": ((0, 66.0), (30, 66.5), (60, 69.0), (80, 72.0), (108, 77.0)), "low": ((0, 103.5), (30, 103.0), (60, 100.5), (80, 97.5), (108, 93.0)), "end": 107.0}


def visor_line(n=56, inset=0.0):
    """The visor's outline on the flat sheet, counter-clockwise; inset in metres."""
    a = np.radians(np.linspace(-VISOR["end"], VISOR["end"], n))
    d = np.degrees(np.abs(a))
    high, low = (np.interp(d, *np.array(VISOR[k]).T) for k in ("high", "low"))
    middle, half = (high + low) / 2, (low - high) / 2
    end = np.clip((d - (VISOR["end"] - 13.0)) / 13.0, 0, 1)
    half = half * np.sqrt(np.maximum(1 - end ** 2.4, 0.0))
    line = np.concatenate([flat_of(np.radians(middle + half), a), flat_of(np.radians(middle - half), a)[-2:0:-1]])
    return lib.offset(line, -inset) if inset else line


def helmet(look):
    """The helmet in the head's own axes (metres, from helmet_middle): shell, stripe, visor, pivots, the rubber round its foot, the padding seen from below."""
    parts = []
    # The shell: rings round the crown as fine as the skin is long there; the stripe's edges are kept as edges of the mesh, so that its paint ends sharply.
    a = np.radians(np.arange(0, 360, 3.0))
    border = flat_of(np.radians(shell_edge(a)), a)[::-1]
    points = [np.zeros((1, 2))]
    for t in np.radians(np.arange(4.5, 125, 4.4)):
        around = 2 * math.pi * 0.14 * math.sin(t)
        b = np.linspace(0, 2 * math.pi, max(8, int(around / 0.0115)), endpoint=False) + t * 7
        b = b[t < np.radians(shell_edge(b)) - 0.035]
        points.append(flat_of(np.full(len(b), t), b))
    points = np.vstack(points)
    half = look["stripe"] / 2
    lines = []
    for side in (-1.0, 1.0):
        # Along the head's middle plane from the visor over the crown to the nape, at half the stripe's width beside it.
        t, r = np.radians(np.arange(62.0, -127.5, -3.0)), 0.14
        for _ in range(8):
            across = half / r
            theta, b = np.arccos(np.sqrt(1 - across ** 2) * np.cos(t)), np.arctan2(side * across, np.sqrt(1 - across ** 2) * np.sin(t))
            r = shell_radius(theta, b)
        lines.append(flat_of(theta, b))
    near = np.min([np.min(np.linalg.norm(points[:, None] - l[None], axis=2), axis=1) for l in lines], axis=0)
    xy, tri = lib.triangulate([border], points[near > 0.0045], lines)
    theta, b = from_flat(xy)
    P, _ = on_shell(theta, b)
    inside = (np.abs(P[tri].mean(1)[:, 0]) < half) & ((P[tri].mean(1)[:, 1] < 0.02) | (theta[tri].mean(1) < math.radians(62.0)))
    for mine, colour in ((~inside, look["shell"]), (inside, look["mark"])):
        used, t = np.unique(tri[mine], return_inverse=True)
        parts.append(Geo(P[used], t.reshape(-1, 3), xy[used], "C_DriverHelmet").tint(*colour).aged(0.35, 0.3))
    outside = P[tri[0]].mean(0) @ np.cross(P[tri[0][1]] - P[tri[0][0]], P[tri[0][2]] - P[tri[0][0]]) > 0
    if not outside:
        parts = [g.flip() for g in parts]
    # The visor, closed: dark glass on the outside of the shell, its edge rounded, a dark line of shadow under it.
    skin, rise = [], []
    for inset, out in ((0.0, 0.0002), (0.0, 0.0030), (0.0005, 0.0036), (0.0016, 0.0040)):
        skin.append(visor_line(inset=inset))
        rise.append(out)
    rows = [on_shell(*from_flat(q), h)[0] for q, h in zip(skin, rise)]
    edge = lib.strip(np.array(rows)[:, ::-1], closed=True, mat="C_DriverVisor")
    grid = []
    for t in np.linspace(0, 1, 11)[1:-1]:
        line = skin[-1]
        n = len(line) // 2 + 1
        low, high = line[:n], np.vstack([line[n - 1:], line[:1]])[::-1]
        grid.append(low[2:-2] + (high[2:-2] - low[2:-2]) * t)
    xy, tri = lib.triangulate([skin[-1]], np.vstack(grid)[::1])
    P, N = on_shell(*from_flat(xy), rise[-1])
    face = Geo(P, tri, xy, "C_DriverVisor")
    sound = lambda g, n: g if np.einsum("ij,ij->i", np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]]), n[g.T[:, 0]]).mean() > 0 else g.flip()
    parts.append(sound(face, N).aged(0.15, 0))
    out_of = lambda g: g if ((g.P[g.T].mean(1) * np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])).sum(1)).sum() > 0 else g.flip()
    parts.append(out_of(edge).aged(0.15, 0))
    # Where the visor turns: a flat round cap each side.
    for side in (-1.0, 1.0):
        p, n = on_shell(np.array([math.radians(85.0)]), np.array([side * math.radians(96.0)]), 0.0040)
        cap = lib.lathe([(0.0170, -0.001), (0.0170, 0.0018), (0.0158, 0.0032), (0.0060, 0.0038), (0.0056, 0.0026), (0.0, 0.0026)], 28, mat="C_DriverTrim")
        parts.append(cap.at(lib.frame(p[0], n[0], (0, 0, 1))))
    # The rubber round the foot of the shell and the padding inside it.
    foot, n = on_shell(np.radians(shell_edge(a)), a)
    parts.append(lib.sweep(foot, lib.circle(0.0040, 8), closed=True, mat="C_DriverTrim"))
    inner = np.array([[0.970, 0.970, 0.0], [0.93, 0.93, -0.004], [0.86, 0.86, 0.000], [0.78, 0.78, 0.012], [0.74, 0.74, 0.040]])
    rows = [foot * (sx, sy, 1.0) + (0, 0, up) for sx, sy, up in inner]
    pad = lib.strip(np.array(rows), closed=True, mat="C_DriverKnit")
    down = np.cross(pad.P[pad.T[:, 1]] - pad.P[pad.T[:, 0]], pad.P[pad.T[:, 2]] - pad.P[pad.T[:, 0]])[:, 2].sum() < 0
    parts.append(pad if down else pad.flip())
    return parts


def quad_geo(P, F, mat, uv=None):
    F = np.asarray(F, int)
    return Geo(P, np.vstack([F[:, [0, 1, 2]], F[:, [0, 2, 3]]]), uv, mat)


def gloves(figure, posed):
    """Thin leather over the hands: the body's own hands, a little thicker and without nails; they end inside the sleeve."""
    parts = []
    faces = np.array(figure.groups["body"], int)
    for s, sign in (("L", -1.0), ("R", 1.0)):
        wrist, back = figure.head(f"wrist.{s}"), figure.head(f"lowerarm02.{s}")
        along = unit(wrist - back)
        middle = figure.P[faces].mean(1)
        far = np.linalg.norm(middle - wrist, axis=1) < 0.26
        mine = faces[((middle - wrist) @ along > -0.050) & (middle[:, 0] * sign > 0) & far]
        used, t = np.unique(mine, return_inverse=True)
        F = t.reshape(-1, 4)
        P = smoothed(posed[used], F, 2, 0.35)
        P = P + normals_of(P, F) * (GLOVE + 0.0008)
        # Coordinates in metres from the hand at rest, laid on its back: the grain is even enough on something this small.
        q = (figure.P[used] - wrist) @ figure.hand[s]["frame"]
        parts.append(quad_geo(P, F, "C_DriverGlove", q[:, [1, 0]]).aged(0.5, 1.6))
    return parts


def neck(figure, posed):
    """A knitted hood between collar and helmet: no skin shows."""
    faces = np.array(figure.groups["body"], int)
    q = figure.P[faces].mean(1)
    low, high = figure.head("neck01")[2] - 0.035, figure.head("head")[2] + 0.020
    mine = faces[(q[:, 2] > low) & (q[:, 2] < high) & (np.abs(q[:, 0]) < 0.085)]
    used, t = np.unique(mine, return_inverse=True)
    F = t.reshape(-1, 4)
    P = smoothed(posed[used], F, 3, 0.4)
    P = P + normals_of(P, F) * 0.003
    r = figure.P[used]
    return [quad_geo(P, F, "C_DriverKnit", np.stack([np.arctan2(r[:, 0], r[:, 1]) * 0.06, r[:, 2]], 1))]


def shoes(figure, posed):
    parts = []
    faces = np.array(figure.groups["helper-tights"], int)
    for s, sign in (("L", -1.0), ("R", 1.0)):
        ankle = figure.head(f"foot.{s}")[2]
        q = figure.P[faces]
        mine = faces[(q[:, :, 2].min(1) < ankle + 0.055) & (q[:, :, 0].mean(1) * sign > 0)]
        used, t = np.unique(mine, return_inverse=True)
        net = Refined(t.reshape(-1, 4), len(used), 1)
        rest, P = net.apply(figure.P[used]), net.apply(posed[used])
        n0, n = normals_of(rest, net.faces), normals_of(P, net.faces)
        P = P + n * (0.004 + 0.009 * np.clip(-n0[:, 2] * 1.6 - 0.5, 0, 1))[:, None]
        parts.append(quad_geo(P, net.faces, "C_DriverGlove", rest[:, :2]).tint(0.55, 0.55, 0.58))
    return parts


# ---------------------------------------------------------------- into the seat

def seated(figure, car, want, hands=True):
    """Finds where the hips go: the back as deep in the backrest and the seat as deep in the cushion as foam gives way. Returns the pose and the posed mesh."""
    trunk = figure.trunk
    middle = car.cushion_map[len(car.map_x) // 2 - 3: len(car.map_x) // 2 + 4]
    hips = np.array([car.seat_x, car.back_at + car.back_slope * (car.eye[2] - 0.6) + 0.14, np.nanpercentile(middle, 20) + 0.10])
    for turn_ in range(8):
        R, notes = figure.sit(car, want, hips, False)
        full, at = figure.place(R, hips)
        q = figure.skin(full, at, only=trunk)[trunk]
        near = np.abs(q[:, 0] - car.seat_x) < 0.13
        back, under = car.into_back(q), car.into_cushion(q)
        is_back = near & (q[:, 2] > hips[2] + 0.02) & (q[:, 1] < hips[1])
        is_under = near & (q[:, 2] < hips[2] + 0.02) & (np.abs(q[:, 1] - hips[1]) < 0.16)
        deep = lambda d: float(np.nanpercentile(d, 97)) if np.isfinite(d).sum() > 20 else 0.0
        b, u = deep(back[is_back]), deep(under[is_under])
        if abs(b - want["sink"][1]) + abs(u - want["sink"][0]) < 0.0008 or turn_ == 7:
            break
        hips = hips + np.array([0.0, b - want["sink"][1], u - want["sink"][0]])
    if hands:
        R, notes = figure.sit(car, want, hips, True)
        full, at = figure.place(R, hips)
    room, where = head_room(car, full["head"], at)
    notes.update(back=round(b, 4), under=round(u, 4), room=round(room, 4), room_at=np.round(where, 2).tolist(), lean=round(want["lean"] if want["lean"] is not None else car.lean, 1), slouch=want["slouch"], tuck=want["tuck"])
    return R, full, at, hips, notes


def head_room(car, H, at):
    """The gap between the helmet and what stands over and beside it (roof, lining, pillars), along rays from the head's middle: metres, and where it is least."""
    middle = helmet_middle(H, at)
    theta, a = np.meshgrid(np.radians(np.arange(0, 86, 9.0)), np.radians(np.arange(-180, 180, 15.0)), indexing="ij")
    local = np.stack([np.sin(theta) * np.sin(a), np.sin(theta) * np.cos(a), np.cos(theta)], -1).reshape(-1, 3)
    r = shell_radius(theta.ravel(), a.ravel())
    least = (9.0, middle)
    for d, far in zip(local @ H.T, r):
        # What lies behind the head is the headrest: that one it may touch.
        if d[1] < -0.55 and d[2] < 0.75:
            continue
        hit = car.solid.ray_cast(Vector(middle), Vector(d), 0.6)
        if hit[0] is not None and hit[3] - far < least[0]:
            least = (hit[3] - far, np.array(hit[0]))
    return least


def posture(figure, car, want):
    """Where the car's own numbers leave it open: how far back the chest leans, how round the back is, and how deep the foam gives way, so that the elbows stay bent and the helmet
    clear of the roof. The cabins' seats stand close under the drivers' eyes; a grown man fits only deeper in them, which nobody sees: he hides the place himself."""
    if "lean" in CARS[car.key]:
        return want
    best = None
    for slouch in (8.0, 14.0):
        for lean in np.arange(car.lean - 6, car.lean + 9, 2.5):
            w = {**want, "lean": float(lean), "slouch": slouch, "sink": USUAL["sink"], "protract": 8.0}
            _, _, at, hips, notes = seated(figure, car, w, False)
            for _ in range(5):
                under, back = w["sink"]
                reach = (notes["reach L"] + notes["reach R"]) / 2
                under = float(np.clip(under + 0.9 * (0.013 - notes["room"]) if notes["room"] < 0.3 else 0.02, 0.02, 0.16))
                # First deeper into the backrest or off it, then the shoulders: back for a wheel that is near, forward for one that is far.
                more = 0.415 - reach if reach < 0.415 else min(0.0, 0.445 - reach)
                deeper = float(np.clip(back + more, 0.004, 0.075))
                roll = float(np.clip(w["protract"] - (more - (deeper - back)) / 0.0031, -9.0, 13.0))
                if abs(under - w["sink"][0]) + abs(deeper - back) + abs(roll - w["protract"]) * 0.003 < 0.002:
                    break
                w.update(sink=(under, deeper), protract=roll)
                _, _, at, hips, notes = seated(figure, car, w, False)
            reach = (notes["reach L"] + notes["reach R"]) / 2
            cost = (max(0.0, 0.011 - notes["room"]) / 0.003) ** 2 + (max(0.0, reach - 0.455) / 0.015) ** 2 + (max(0.0, 0.40 - reach) / 0.02) ** 2 + ((lean - car.lean) / 7.0) ** 2 + ((slouch - 10) / 9) ** 2 \
                + ((w["sink"][0] - 0.02) / 0.05) ** 2 + ((w["sink"][1] - 0.016) / 0.035) ** 2 + ((w["protract"] - 6) / 14) ** 2
            if best is None or cost < best[0]:
                best = (cost, w, notes)
    cost, w, notes = best
    log(car.key, f"posture: lean {w['lean']:.1f} (backrest {car.lean:.1f}), slouch {w['slouch']:.0f}, sink {w['sink'][0]:.3f} {w['sink'][1]:.3f}, protract {w['protract']:.0f}, cost {cost:.2f}, reach {notes['reach L']}/{notes['reach R']}, room {notes['room']} at {notes['room_at']}")
    return w


# ---------------------------------------------------------------- the helmet

# The shell's distance from the middle of the head (between the ears) in millimetres, by degrees down from the crown: at the front, at the side, at the back.
SHELL = {"front": ((0, 149), (15, 150), (30, 152), (45, 153.5), (60, 154), (75, 155), (88, 159.5), (98, 168), (107, 179), (116, 189), (124, 194), (133, 194), (180, 175)),
         "side": ((0, 149), (15, 146), (30, 140), (45, 133.5), (60, 129), (75, 126.5), (90, 126), (103, 128), (116, 134.5), (128, 144), (137, 153), (180, 160)),
         "back": ((0, 149), (15, 150.5), (30, 154), (45, 158.5), (60, 162), (75, 163), (90, 160.5), (103, 156), (116, 150), (127, 145), (180, 140))}
EDGE = (124.0, 134.5, 126.0)          # where the shell ends below: front, side, back
_shell = None


def shell_radius(theta, a):
    """Metres from the middle of the head to the shell, for angles from the crown and round it (0: ahead, 90 degrees: to the right)."""
    global _shell
    if _shell is None:
        grid = np.radians(np.arange(0, 181, 1.0))
        _shell = [grid]
        for name in ("front", "side", "back"):
            t, r = np.radians([x for x, _ in SHELL[name]]), np.array([x for _, x in SHELL[name]]) / 1000
            rough = np.interp(grid, t, r)
            # Rounded with a wide window: the profile is a line drawn by hand, the paint shows every corner of it.
            wide = np.r_[rough[14:0:-1], rough, rough[-2:-16:-1]]
            for _ in range(3):
                wide = np.convolve(np.pad(wide, 4, "edge"), np.ones(9) / 9, "valid")
            _shell.append(wide[14:14 + len(grid)])
    f, s, b = (np.interp(theta, _shell[0], c) for c in _shell[1:])
    # A little squarer than an ellipse seen from above, but not at the crown, where all directions meet in one point.
    p = 2.0 + 0.25 * np.clip(np.sin(theta) / 0.6, 0.0, 1.0) ** 2
    c, k = np.cos(a), np.sin(a)
    return (np.abs(c) ** p / np.where(c > 0, f, b) ** p + np.abs(k) ** p / s ** p) ** (-1 / p)


def shell_edge(a):
    """Degrees down from the crown where the shell ends."""
    c, k = np.cos(a), np.sin(a)
    return np.where(c > 0, EDGE[0], EDGE[2]) * np.abs(c) ** 2 + EDGE[1] * np.abs(k) ** 2


def on_shell(theta, a, out=0.0):
    """Points of the shell (head's axes: x right, y ahead, z up) and its normals."""
    theta, a = np.broadcast_arrays(np.asarray(theta, float), np.asarray(a, float))
    def at(t, b):
        r = shell_radius(np.abs(t), np.where(t < 0, b + np.pi, b))
        return np.stack([r * np.sin(t) * np.sin(b), r * np.sin(t) * np.cos(b), r * np.cos(t)], -1)
    e = 0.004
    # Two directions along the skin that never vanish, the crown included.
    x, y = theta * np.sin(a), theta * np.cos(a)
    polar = lambda x, y: (np.hypot(x, y), np.arctan2(x, y))
    px = at(*polar(x + e, y)) - at(*polar(x - e, y))
    py = at(*polar(x, y + e)) - at(*polar(x, y - e))
    n = np.cross(px, py)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return at(theta, a) + n * np.asarray(out)[..., None] if np.ndim(out) else at(theta, a) + n * out, n


def helmet_middle(H, at):
    """The middle of the head, a little over the ears, from the eyes' place and the head's rotation."""
    eyes = (at["eye.L"] + at["eye.R"]) / 2
    return eyes + H @ np.array([0.0, -0.078, 0.012])



# ---------------------------------------------------------------- the overall

class Refined:
    """A quad mesh divided the Catmull-Clark way, kept as an operator: what is known at the coarse vertices (places in any pose, colours, coordinates) is carried to the fine
    ones by apply()."""

    def __init__(self, faces, count, times=1):
        self.steps, self.count = [], count
        faces = np.asarray(faces, int)
        for _ in range(times):
            n, m = self.count, len(faces)
            pairs = np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1, 2)
            key = np.sort(pairs, axis=1)
            edges, back = np.unique(key, axis=0, return_inverse=True)
            back = back.reshape(-1)
            uses = np.bincount(back, minlength=len(edges))
            owner = np.repeat(np.arange(m), 4)
            self.steps.append((n, faces, edges, back, uses, owner))
            f = n + np.arange(m)
            e = (n + m + back).reshape(m, 4)
            faces = np.stack([np.stack([faces[:, k], e[:, k], f, e[:, (k - 1) % 4]], axis=1) for k in range(4)], axis=1).reshape(-1, 4)
            self.count = n + m + len(edges)
        self.faces = faces

    def apply(self, values, linear=False, first=0):
        """linear: the new vertices on the old surface (for labels and coordinates), else rounded. first: from this step on (for values already divided so often)."""
        v = np.asarray(values, float)
        flat = v.ndim == 1
        v = v[:, None] if flat else v
        for n, faces, edges, back, uses, owner in self.steps[first:]:
            f = v[faces].mean(axis=1)
            mid = v[edges].mean(axis=1)
            around = np.zeros((len(edges), v.shape[1]))
            np.add.at(around, back, f[owner])
            inner = uses == 2
            e = mid.copy()
            if not linear:
                e[inner] = (mid[inner] * 2 + around[inner]) / 4
            p = v.copy()
            if not linear:
                valence = np.bincount(edges.ravel(), minlength=n).astype(float)
                rim_edges = edges[~inner]
                on_rim = np.bincount(rim_edges.ravel(), minlength=n) > 0
                ring, face_sum, face_count = np.zeros_like(v), np.zeros_like(v), np.bincount(faces.ravel(), minlength=n).astype(float)
                np.add.at(ring, edges[:, 0], mid)
                np.add.at(ring, edges[:, 1], mid)
                for k in range(4):
                    np.add.at(face_sum, faces[:, k], f)
                used = (valence > 0) & ~on_rim
                k = valence[used][:, None]
                p[used] = (face_sum[used] / face_count[used][:, None] + 2 * ring[used] / k + (k - 3) * v[used]) / k
                side = np.zeros_like(v)
                np.add.at(side, rim_edges[:, 0], v[rim_edges[:, 1]])
                np.add.at(side, rim_edges[:, 1], v[rim_edges[:, 0]])
                p[on_rim] = (6 * v[on_rim] + side[on_rim]) / 8
            v = np.concatenate([p, f, e])
        return v[:, 0] if flat else v


def normals_of(P, F):
    """Vertex normals of a quad mesh, weighted by area."""
    n = np.cross(P[F[:, 2]] - P[F[:, 0]], P[F[:, 3]] - P[F[:, 1]])
    out = np.zeros_like(P)
    for k in range(4):
        np.add.at(out, F[:, k], n)
    return out / np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]


def edges_of(F):
    e = np.sort(np.stack([F, np.roll(F, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    return np.unique(e, axis=0, return_counts=True)


def smoothed(values, F, times, share=0.5, hold=None):
    """Each vertex moved towards the mean of its neighbours, times over; hold: 0 to 1 per vertex, how much it stays."""
    e, _ = edges_of(F)
    v = np.array(values, float)
    n = np.maximum(np.bincount(e.ravel(), minlength=len(v)), 1).astype(float)
    shape = (-1,) + (1,) * (v.ndim - 1)
    free = share * (1.0 - (np.zeros(len(v)) if hold is None else hold)).reshape(shape)
    for _ in range(times):
        total = np.zeros_like(v)
        np.add.at(total, e[:, 0], v[e[:, 1]])
        np.add.at(total, e[:, 1], v[e[:, 0]])
        v += free * (total / n.reshape(shape) - v)
    return v


# How far the overall stands off the body at each bone, millimetres: tight at neck, wrist and ankle, roomy at the waist and in the leg.
EASE = {"neck01": 3, "neck02": 4, "neck03": 5, "head": 5, "spine01": 12, "spine02": 18, "spine03": 25, "spine04": 26, "spine05": 23, "root": 17, "pelvis": 16, "breast": 15, "clavicle": 8, "shoulder01": 11,
        "upperarm01": 15, "upperarm02": 16, "lowerarm01": 15, "lowerarm02": 12, "wrist": 4, "metacarpal1": 2, "upperleg01": 17, "upperleg02": 19, "lowerleg01": 20, "lowerleg02": 20, "foot": 6}


# The overall's cloth, two layers of a soft twill, in the measures of Blender's solver. longer: the cut is longer than the man by this share. A stiffer cloth (bend 14, stretch 40)
# drapes no better and is dragged through the knees as they come up.
CLOTH = {"mass": 0.25, "bend": 3.0, "stretch": 25.0, "shear": 9.0, "longer": 0.09}


class Overall:
    """The garment: MakeHuman's tights helper, cut off at the ankle and the wrist, let out, divided."""

    def __init__(self, figure, times=1):
        self.figure = figure
        P = figure.P
        faces = np.array(figure.groups["helper-tights"], int)
        low = min(figure.head("foot.L")[2], figure.head("foot.R")[2]) + 0.030
        faces = faces[P[faces][:, :, 2].min(axis=1) > low]
        self.used, inverse = np.unique(faces, return_inverse=True)
        self.coarse = inverse.reshape(faces.shape)
        self.net = Refined(self.coarse, len(self.used), times)
        self.F = self.net.faces
        ease = np.zeros(len(P))
        self.share = {}
        for name, (index, w) in figure.W.items():
            stem = name.split(".")[0]
            if stem in EASE:
                ease[index] += w * EASE[stem] * 0.001
            np.add.at(self.share.setdefault(stem, np.zeros(len(P))), index, w)
        self.share = {k: self.net.apply(v[self.used], linear=True) for k, v in self.share.items() if v[self.used].max() > 0.02}
        self.ease = self.net.apply(ease[self.used], linear=True)
        self.skin0 = self.net.apply(P[self.used])
        self.edge = np.zeros(len(self.skin0), bool)
        e, uses = edges_of(self.F)
        self.edge[np.unique(e[uses == 1])] = True
        # Cloth bridges what the body draws in: the breastbone, the small of the back, between the buttocks.
        hold = np.where(self.edge, 1.0, 0.0)
        shape = self.skin0 + normals_of(self.skin0, self.F) * self.ease[:, None]
        self.rest = smoothed(shape, self.F, 14 * 4 ** (times - 1), 0.5, hold)
        self.off = self.rest - self.skin0
        self._holds()

    def _holds(self):
        """Where the cloth is held to the body (1: goes with it): the collar, the cuffs, the ankles; the belt sewn in at the waist, a little."""
        f = self.figure
        q = self.skin0
        self.pin = np.zeros(len(q))
        self.neck_z = f.head("neck01")[2]
        self.pin = np.maximum(self.pin, np.clip((q[:, 2] - (self.neck_z + 0.005)) / 0.02, 0, 1) * (np.abs(q[:, 0]) < 0.11))
        for s in "LR":
            wrist, back = f.head(f"wrist.{s}"), f.head(f"lowerarm02.{s}")
            along = (q - wrist) @ unit(wrist - back)
            mine = (q[:, 0] < 0) == (s == "L")
            arm = mine & (self.share["lowerarm02"] + self.share.get("wrist", 0) > 0.4)
            self.pin = np.maximum(self.pin, np.where(arm, np.clip((along + 0.030) / 0.014, 0, 1), 0))
        ankle = f.head("foot.L")[2]
        self.pin = np.maximum(self.pin, np.clip((ankle + 0.075 - q[:, 2]) / 0.02, 0, 1))

    def posed(self, full, at):
        """The garment carried along by the bones (what the held parts do, and where the others start)."""
        f = self.figure
        P = f.skin(full, at)[self.used]
        fine = self.net.apply(P)
        # Its distance from the skin turns with the bones: the same blend, applied to a point moved by it.
        n0, n1 = normals_of(self.skin0, self.F), normals_of(fine, self.F)
        return fine + n1 * np.einsum("ij,ij->i", self.off, n0)[:, None]


def object_of(name, P, F):
    m = bpy.data.meshes.new(name)
    m.from_pydata(np.asarray(P).tolist(), [], np.asarray(F).tolist())
    m.update()
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o


def animate(o, poses, frames, more=()):
    """The mesh goes through the poses one after another (absolute shape keys, ten units apart), the last one held. more: further shapes, never reached (a rest shape)."""
    for i, P in enumerate([*poses, *more]):
        block = o.shape_key_add(name=f"p{i}", from_mix=False)
        block.data.foreach_set("co", np.asarray(P, np.float32).ravel())
        block.interpolation = "KEY_LINEAR"
    keys = o.data.shape_keys
    keys.use_relative = False
    keys.eval_time = 0.0
    if len(poses) < 2:
        return
    for frame, value in ((1, 0.0), (frames, 10.0 * (len(poses) - 1))):
        keys.eval_time = value
        keys.keyframe_insert("eval_time", frame=frame)
    for curve in keys.animation_data.action.fcurves:
        curve.extrapolation = "CONSTANT"
        for k in curve.keyframe_points:
            k.interpolation = "LINEAR"


def simulate(overall, poses_body, poses_suit, body_F, frames, cloth):
    """The overall on the moving body: frames[0] to sit down, frames[1] to settle. Returns the places of its vertices. The seat takes no part: what it would press flat it hides."""
    scene = bpy.context.scene
    scene.render.fps, scene.gravity = 25, (0, 0, -9.81)
    move, settle = frames
    scene.frame_start, scene.frame_end = 1, move + settle
    body = object_of("body", poses_body[0], body_F)
    if len(poses_body) > 1:
        animate(body, poses_body, move)
    body.modifiers.new("Collision", "COLLISION")
    body.collision.thickness_outer, body.collision.thickness_inner = 0.004, 0.020
    body.collision.damping, body.collision.cloth_friction = 0.4, 5.0
    suit = object_of("suit", poses_suit[0], overall.F)
    animate(suit, poses_suit, move, [overall.rest])
    group = suit.vertex_groups.new(name="held")
    for level in np.unique(np.round(overall.pin, 2)):
        if level > 0:
            group.add(np.flatnonzero(np.round(overall.pin, 2) == level).tolist(), float(level), "REPLACE")
    m = suit.modifiers.new("Cloth", "CLOTH")
    s, c = m.settings, m.collision_settings
    s.quality, s.mass, s.air_damping = cloth.get("quality", 8), cloth.get("mass", 0.25), 1.5
    s.bending_model = "ANGULAR"
    s.tension_stiffness = s.compression_stiffness = cloth.get("stretch", 25.0)
    s.shear_stiffness, s.bending_stiffness = cloth.get("shear", 9.0), cloth.get("bend", 2.0)
    s.tension_damping = s.compression_damping = 8
    s.shear_damping, s.bending_damping = 6, 0.7
    s.vertex_group_mass, s.pin_stiffness = "held", 1.0
    s.rest_shape_key = suit.data.shape_keys.key_blocks[-1]
    s.shrink_min = -cloth.get("longer", 0.04)
    c.use_collision, c.collision_quality, c.distance_min, c.friction = True, cloth.get("hits", 4), cloth.get("gap", 0.003), 5
    c.use_self_collision, c.self_distance_min, c.self_friction = True, cloth.get("gap", 0.003), 5
    m.point_cache.frame_start, m.point_cache.frame_end = 1, move + settle
    began = time.time()
    for frame in range(1, move + settle + 1):
        scene.frame_set(frame)
        if frame == 5 or frame % 20 == 0:
            log(f"  cloth: frame {frame} of {move + settle}, {time.time() - began:.0f} s")
    q = suit.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    out = np.empty(len(q.vertices) * 3, np.float32)
    q.vertices.foreach_get("co", out)
    for o in (body, suit):
        bpy.data.objects.remove(o, do_unlink=True)
    return out.reshape(-1, 3).astype(float)


def dressed(figure, car, want, R, hips, cloth=None, frames=(48, 20)):
    """The overall as he wears it at the wheel: (the garment with the net that is kept, the places of its vertices). The net the simulation bends is rounded once more: folds of this
    cloth are wider than its meshes; a finer net only buckles into crumples of its own size."""
    overall = Overall(figure, 1)
    bodies, suits = sitting_down(figure, overall, R, hips)
    how = {**CLOTH, **want.get("cloth", {}), **(cloth or {})}
    # The simulation takes minutes, everything after it seconds: it is run again only when the pose, the cut or the cloth has changed.
    mark = hashlib.sha1(b"".join([bodies[-1].round(5).tobytes(), suits[-1].round(5).tobytes(), overall.rest.round(5).tobytes(), overall.pin.round(3).tobytes(), json.dumps([how, frames]).encode()])).hexdigest()[:16]
    kept = os.path.join(work_folder(), f"{car.key}_worn_{mark}.npy")
    if os.path.exists(kept):
        worn = np.load(kept)
    else:
        worn = simulate(overall, bodies, suits, figure.under[1], frames, how)
        np.save(kept, worn)
    fine = Overall(figure, 2)
    return fine, fine.net.apply(worn, first=1)


def sitting_down(figure, overall, R, hips, steps=14):
    """The poses from standing (leant back as the pelvis will be) to sitting at the wheel: for what the cloth lies on (the tights helper: the body without fingers, toes and face, on
    which cloth would only catch) and for the overall."""
    bodies, suits = [], []
    full1, _ = figure.place(R, hips)
    start = {n: full1["root"] for n in figure.order}
    for i in range(steps + 1):
        t = i / steps
        t = t * t * (3 - 2 * t)
        now = {n: between(start[n], full1[n], t) for n in figure.order}
        full, at = figure.place(now, hips)
        bodies.append(figure.skin(full, at)[figure.under[0]])
        suits.append(overall.posed(full, at))
    return bodies, suits


# ---------------------------------------------------------------- what is sewn on, and the belt

class Pattern:
    """Places on the overall as it is cut, found again on the overall as it is worn."""

    def __init__(self, overall, P):
        self.rest, F = overall.rest, overall.F
        self.T = np.vstack([F[:, [0, 1, 2]], F[:, [0, 2, 3]]])
        self.P, self.N, self.N0 = P, normals_of(P, F), normals_of(self.rest, F)
        self.tree = BVHTree.FromPolygons(self.rest.tolist(), self.T.tolist())

    def stick(self, points):
        """For points near the cut: triangle's corners and shares."""
        corners, shares = [], []
        for q in np.asarray(points, float):
            place, _, i, _ = self.tree.find_nearest(Vector(q))
            a, b, c = self.rest[self.T[i]]
            v0, v1, v2 = b - a, c - a, np.array(place) - a
            d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
            k = max(d00 * d11 - d01 * d01, 1e-18)
            v, w = (d11 * d20 - d01 * d21) / k, (d00 * d21 - d01 * d20) / k
            corners.append(self.T[i])
            shares.append((1 - v - w, v, w))
        return np.array(corners), np.array(shares)

    def cut(self, origin, direction, reach=0.6):
        """Where a ray meets the cut (the first skin from outside: give an origin outside), or None."""
        hit = self.tree.ray_cast(Vector(origin), Vector(unit(direction)), reach)
        return None if hit[0] is None else np.array(hit[0])

    def band(self, curve, width, height, mat, across=5, tint=(1, 1, 1), closed=False, step=0.009):
        """A strip of cloth sewn on along a curve of the cut: it lies on every fold, a little proud, its edges turned under. A strip across deep folds needs a step well
        under the cloth's own threads (9 mm), else it cuts through their creases."""
        curve = np.asarray(curve, float)
        curve = lib.evenly(curve, step, closed)
        c, w = self.stick(curve)
        on = np.einsum("ij,ijk->ik", w, self.rest[c])
        n = unit_rows(np.einsum("ij,ijk->ik", w, self.N0[c]))
        t = unit_rows(np.roll(on, -1, 0) - np.roll(on, 1, 0)) if closed else unit_rows(np.gradient(on, axis=0))
        side = unit_rows(np.cross(n, t))
        off = np.r_[-width / 2, np.linspace(-width / 2 + 0.0007, width / 2 - 0.0007, across), width / 2]
        rise = np.r_[-0.0010, np.full(across, height), -0.0010]
        rows = []
        for o, h in zip(off, rise):
            c, w = self.stick(on + side * o)
            rows.append(np.einsum("ij,ijk->ik", w, self.P[c]) + unit_rows(np.einsum("ij,ijk->ik", w, self.N[c])) * h)
        rows = np.array(rows)
        # The cloth between two threads of the mesh is flat where the strip is not: a little smoothing along it keeps it off the folds' creases.
        for _ in range(2 if step > 0.006 else 1):
            rows[:, 1:-1] = 0.5 * rows[:, 1:-1] + 0.25 * (rows[:, 2:] + rows[:, :-2])
        length = lib.lengths(on, closed)[: len(on)] if not closed else np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([on, on[:1]]), axis=0), axis=1))]
        uv = np.stack(np.meshgrid(length, off, indexing="xy"), -1)
        g = lib.strip(rows, closed=closed, uv=uv, mat=mat).tint(*tint)
        c, w = self.stick(on)
        outward = np.einsum("ij,ijk->ik", w, self.N[c]).mean(0)
        middle = across // 2
        mid = np.cross(rows[middle + 1, 1:] - rows[middle, 1:], rows[middle, :-1] - rows[middle, 1:])
        faces = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
        near = np.einsum("ij,ijk->ik", w, self.N[c])
        which = np.abs(g.P[g.T].mean(1)[:, None] - rows[middle][None]).sum(2).argmin(1)
        return g if np.einsum("ij,ij->i", faces, near[which]).sum() > 0 else g.flip()


def unit_rows(v):
    return v / np.maximum(np.linalg.norm(v, axis=1), 1e-12)[:, None]


def loops_of(F):
    """The open borders of a quad mesh as ordered loops of vertices, each with a neighbour further in."""
    pairs = np.stack([F, np.roll(F, -1, axis=1)], axis=2).reshape(-1, 2)
    key = np.sort(pairs, axis=1)
    edges, first, uses = np.unique(key, axis=0, return_index=True, return_counts=True)
    after = {int(a): int(b) for a, b in pairs[first[uses == 1]]}
    border = set(after)
    further = {}
    for a, b in pairs:
        for x, y in ((int(a), int(b)), (int(b), int(a))):
            if x in border and y not in border:
                further[x] = y
    loops = []
    while after:
        start = v = next(iter(after))
        loop = []
        while v in after:
            loop.append(v)
            v = after.pop(v)
        loops.append(loop)
    return loops, further


def hems(overall, P, mat, tint):
    """The cloth's ends turned under: without them its edge is a sheet of no thickness."""
    N, parts = normals_of(P, overall.F), []
    loops, further = loops_of(overall.F)
    for loop in loops:
        loop = [v for v in loop if v in further]
        if len(loop) < 8:
            continue
        p, n = P[loop], N[loop]
        inward = unit_rows(P[[further[v] for v in loop]] - p)
        rows = [p, p - inward * 0.0012 - n * 0.0006, p - inward * 0.0008 - n * 0.0020, p - n * 0.0028 + inward * 0.002, p - n * 0.0034 + inward * 0.016]
        g = lib.strip(np.array(rows), closed=True, mat=mat).tint(*tint)
        faces = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
        middle = p.mean(0)
        far = np.linalg.norm(g.P[g.T].mean(1) - middle, axis=1)
        lining = g.T.min(1) >= 3 * (len(loop) + 1)
        way = (faces[lining] * (middle - g.P[g.T[lining]].mean(1))).sum()
        parts.append(g if way > 0 else g.flip())
    return parts


def armhole(figure, s, sign):
    """Where the sleeve is set in: the middle of the ring round the root of the arm and its normal, leaning in at the top."""
    shoulder = figure.head(f"upperarm01.{s}")
    arm = unit(figure.head(f"lowerarm01.{s}") - shoulder)
    return shoulder - arm * 0.012 + np.array([0, -0.004, 0.004]), unit(arm * 0.55 + np.array([sign, 0, 0.15]) * 0.8)


def armhole_seam(figure, pattern, s, sign):
    centre, n = armhole(figure, s, sign)
    u = unit(np.cross(n, (0, 1, 0)))
    v = np.cross(n, u)
    ring = [pattern.cut(centre + 0.30 * (u * math.cos(a) + v * math.sin(a)), -(u * math.cos(a) + v * math.sin(a))) for a in np.radians(np.arange(0, 360, 9.0))]
    ring = np.array([q for q in ring if q is not None and np.linalg.norm(q - centre) < 0.16])
    return [pattern.band(ring, 0.0075, 0.0011, "C_DriverSuit", 3, (0.80, 0.80, 0.80), closed=True, step=0.005)] if len(ring) > 24 else []


def stripe(figure, pattern, s, sign):
    """The line of a sleeve's stripe on the cut: from the armhole down the outside of the arm to the cuff."""
    shoulder, elbow, wrist = (figure.head(f"{n}.{s}") for n in ("upperarm01", "lowerarm01", "wrist"))
    centre, n = armhole(figure, s, sign)
    line = []
    for a, b in ((shoulder, elbow), (elbow, wrist)):
        way = unit(b - a)
        out = np.cross(way, (0, sign, 0))
        out = unit(out if out[2] > 0 else -out)
        for t in np.linspace(-0.16 if a is shoulder else 0.0, 1.0 if a is shoulder else 1.05, 26):
            q = pattern.cut(a + (b - a) * t + out * 0.25, -out)
            if q is not None and (q - centre) @ n > 0.001:
                line.append(q)
    line = np.array(line)
    for _ in range(3):
        line[1:-1] = 0.5 * line[1:-1] + 0.25 * (line[2:] + line[:-2])
    return line


def sewing(figure, overall, pattern, look):
    """The seams and the parts put on: fly, waist belt, armholes, straps on the shoulders, stripes down the sleeves."""
    f, parts, k = figure, [], figure.scale / 0.0987
    top, waist = f.head("neck01")[2] + 0.004, f.head("spine04")[2] + 0.012 * k
    # The fly over the zip, from the collar to the crotch.
    line = [pattern.cut((0.0, 0.6, z), (0, -1, 0), 1.0) for z in np.arange(top + 0.018, f.head("root")[2] - 0.055, -0.012)]
    parts.append(pattern.band([q for q in line if q is not None and q[1] > -0.02], 0.030, 0.0013, "C_DriverSuit", 5, (0.93, 0.93, 0.93)))
    # The belt sewn in at the waist.
    middle = np.array([0.0, f.head("spine04")[1] + 0.02, waist])
    ring = [pattern.cut(middle + 0.45 * np.array([math.sin(a), math.cos(a), 0.0]), (-math.sin(a), -math.cos(a), 0.0)) for a in np.radians(np.arange(0, 360, 6.0))]
    ring = np.array([q for q in ring if q is not None and abs(q[0]) < 0.26])
    parts.append(pattern.band(ring, 0.040, 0.0016, "C_DriverBand", 6, closed=True))
    for s, sign in (("L", -1.0), ("R", 1.0)):
        shoulder = f.head(f"upperarm01.{s}")
        parts += armhole_seam(f, pattern, s, sign)
        parts.append(pattern.band(stripe(f, pattern, s, sign), 0.026, 0.0010, "C_DriverBand", 8, step=0.004))
        # The strap on the shoulder, by which a driver is pulled out.
        line = [pattern.cut((sign * x, shoulder[1] - 0.004, shoulder[2] + 0.4), (0, 0, -1)) for x in np.arange(0.082, 0.170, 0.008) * k]
        parts.append(pattern.band([q for q in line if q is not None], 0.036, 0.0024, "C_DriverSuit", 5, (0.90, 0.90, 0.90)))
        # The leg's outer seam.
        hip, knee, ankle = f.head(f"upperleg01.{s}"), f.head(f"lowerleg01.{s}"), f.head(f"foot.{s}")
        line = [pattern.cut((sign * 0.6, y, z), (-sign, 0, 0), 0.6) for z, y in zip(np.arange(waist - 0.03, ankle[2] + 0.05, -0.014), np.interp(np.arange(waist - 0.03, ankle[2] + 0.05, -0.014), [ankle[2], knee[2], hip[2]], [ankle[1], knee[1], hip[1]]))]
        line = np.array([q for q in line if q is not None and abs(q[0]) < 0.24])
        parts.append(pattern.band(line, 0.0075, 0.0010, "C_DriverSuit", 3, (0.82, 0.82, 0.82)))
    return parts


def patterned(figure, overall, P, tint):
    """The overall as worn, with coordinates in metres from its cut: sleeves and legs unrolled along their bones, the trunk round its middle."""
    q, F, f = overall.rest, overall.F, figure
    share = lambda names: sum((overall.share.get(n, 0) for n in names), np.zeros(len(q)))
    arm = share(("upperarm01", "upperarm02", "lowerarm01", "lowerarm02", "wrist")) > 0.5
    leg = share(("upperleg01", "upperleg02", "lowerleg01", "lowerleg02", "foot")) > 0.5
    region = np.where(arm, np.where(q[:, 0] < 0, 1, 2), np.where(leg, np.where(q[:, 0] < 0, 3, 4), 0))
    of_face = np.array([np.bincount(r, minlength=5).argmax() for r in region[F]])
    U = np.zeros((len(q), 5, 2))
    turn_ = np.zeros(5)
    for i, (names, radius) in enumerate(((None, 0.150), (("upperarm01.L", "lowerarm01.L", "wrist.L"), 0.056), (("upperarm01.R", "lowerarm01.R", "wrist.R"), 0.056), (("upperleg01.L", "lowerleg01.L", "foot.L"), 0.078), (("upperleg01.R", "lowerleg01.R", "foot.R"), 0.078))):
        turn_[i] = 2 * math.pi * radius
        if names is None:
            U[:, i] = np.stack([np.arctan2(q[:, 0], q[:, 1] - f.head("spine03")[1]) * radius, q[:, 2]], 1)
            continue
        a, b, c = (f.head(n) for n in names)
        best = np.full(len(q), 9.0)
        for start, end, run in ((a, b, 0.0), (b, c, np.linalg.norm(b - a))):
            d = unit(end - start)
            t = np.clip((q - start) @ d, -0.2 if start is a else 0.0, np.linalg.norm(end - start) + (0.0 if start is a else 0.2))
            r = q - start - t[:, None] * d
            e = basis(d, (0, 1, 0))
            far = np.linalg.norm(r, axis=1)
            closer = far < best
            best = np.where(closer, far, best)
            U[closer, i] = np.stack([np.arctan2(r @ e[:, 2], r @ e[:, 1]) * radius, run + t], 1)[closer]
    uv = U[F, of_face[:, None]]                                        # a corner at a time
    span = turn_[of_face][:, None]
    over = uv[:, :, 0] - uv[:, :1, 0]
    uv[:, :, 0] -= np.round(over / span) * span                      # across the seam behind: go on, do not jump back
    code = np.round(uv / 1e-5).astype(np.int64)
    _, pick, inverse = np.unique(np.column_stack([F.ravel(), code.reshape(-1, 2)]), axis=0, return_index=True, return_inverse=True)
    G = quad_geo(P[F.ravel()[pick]], inverse.reshape(F.shape), "C_DriverSuit", uv.reshape(-1, 2)[pick])
    return G.tint(*tint).aged(0.7, 0.8)


def is_sleeve(overall):
    """The overall's faces that belong to the arms, up to the armholes' seams."""
    arm = sum((overall.share.get(n, 0) for n in ("upperarm01", "upperarm02", "lowerarm01", "lowerarm02", "wrist", "metacarpal1")), np.zeros(len(overall.rest)))
    return arm[overall.F].mean(1) > 0.5


def parted(overall, worn, geos):
    """What is sewn on, divided between the trunk and the arms: ([trunk's], [arms']). A piece that lies over the armhole stays with the trunk."""
    tree = KDTree(len(worn))
    for i, p in enumerate(worn):
        tree.insert(p, i)
    tree.balance()
    on_arm = np.zeros(len(worn), bool)
    on_arm[np.unique(overall.F[is_sleeve(overall)])] = True
    trunk, arms = [], []
    for g in geos:
        mine = np.array([on_arm[tree.find(p)[1]] for p in g.P])[g.T].all(1)
        for keep, where in ((~mine, trunk), (mine, arms)):
            if keep.any():
                where.append(g.like(T=g.T[keep], M=g.M[keep]).sound())
    return trunk, arms


def taut(points, tree, clear, rounds=500):
    """A belt pulled tight between its ends: every point goes to the middle of its neighbours and is put back outside the body."""
    p = lib.evenly(np.asarray(points, float), 0.014)
    hold = np.zeros(len(p), bool)
    normal = np.zeros_like(p)
    for i in range(rounds):
        p[1:-1] += 0.5 * (0.5 * (p[2:] + p[:-2]) - p[1:-1])
        if i % 2 and i < rounds - 1:
            continue
        for j in range(1, len(p) - 1):
            place, n, _, far = tree.find_nearest(Vector(p[j]), 0.30)
            if place is None:
                hold[j] = False
                continue
            place, n = np.array(place), np.array(n)
            out = (p[j] - place) @ n
            hold[j] = out < clear + 0.0005
            if out < clear:
                p[j] = place + n * clear
            normal[j] = n
    return p, hold, normal


def belt(line, hold, normal, first, last, width=0.047, thick=0.0013, mat="C_DriverBelt"):
    """The webbing along a line: flat on the body where it lies on it, turning towards the directions first and last at its ends."""
    n = np.where(hold[:, None], normal, 0.0)
    n[0], n[-1] = first, last
    known = np.flatnonzero(np.linalg.norm(n, axis=1) > 0.1)
    n = np.stack([np.interp(np.arange(len(n)), known, n[known, k]) for k in range(3)], 1)
    for _ in range(12):
        n[1:-1] = 0.5 * n[1:-1] + 0.25 * (n[2:] + n[:-2])
    t = unit_rows(np.gradient(line, axis=0))
    n = unit_rows(n - t * np.einsum("ij,ij->i", n, t)[:, None])
    side = np.cross(t, n)
    e = 0.0011
    section = [(-width / 2, 0), (-width / 2 + e, thick * 0.55), (-width / 6, thick * 0.5), (width / 6, thick * 0.5), (width / 2 - e, thick * 0.55), (width / 2, 0), (width / 2 - e, -thick * 0.55), (width / 6, -thick * 0.5), (-width / 6, -thick * 0.5), (-width / 2 + e, -thick * 0.55)]
    rows = np.stack([line + side * x + n * y for x, y in section], 1)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    around = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.array([*section, section[0]]), axis=0), axis=1))]
    g = lib.strip(rows, closed=True, uv=np.stack(np.meshgrid(around, s), -1), mat=mat)
    faces = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
    middle = np.repeat(line, len(section) + 1, 0)[g.T].mean(1)
    return (g if (faces * (g.P[g.T].mean(1) - middle)).sum() > 0 else g.flip()), n, side


def pressed(P, line, n, side, hold, width=0.047):
    """The cloth under a belt goes down with it and swells beside it."""
    P = P.copy()
    for start in range(0, len(P), 4000):
        q = P[start:start + 4000]
        d = np.linalg.norm(q[:, None] - line[None], axis=2)
        j = d.argmin(1)
        near = d[np.arange(len(q)), j] < 0.075
        r = q - line[j]
        across, high = np.abs(np.einsum("ij,ij->i", r, side[j])), np.einsum("ij,ij->i", r, n[j])
        free = np.clip((across - width / 2) / 0.016, 0, 1)
        most = -0.0016 + 0.016 * free ** 1.5                           # beside the belt the cloth may stand higher the further it is
        # Only where the belt lies on the body or is about to (loose cloth bulges over it at the shoulder's edge), and only what stands in its way (the far side of an arm does not).
        lies = np.array([hold[max(0, k - 8): k + 9].any() for k in range(len(hold))])
        push = near & lies[j] & (high > most) & (high < 0.065) & (across < width / 2 + 0.016)
        q[push] -= (n[j] * (high - most)[:, None])[push]
        P[start:start + 4000] = q
    return P


# ---------------------------------------------------------------- the whole

def work_folder():
    path = os.environ.get("GLP_WORK") or os.path.join(HOME, "work")
    os.makedirs(path, exist_ok=True)
    return path


class Finish(lib.Cabin):
    """The cabin library's own finishing (normals, occlusion among what stands round, wear, the file) for a figure in a car that is finished."""

    def __init__(self, car, rim=False):
        """rim: the steering wheel casts its shade too (for the hands that hold it)."""
        self.key, self.work, self.eye = f"driver_{car.key}", work_folder(), car.eye
        self.nodes, self.looks, self.scales, self.pictures, self.rules, self.seat_said, self.looks_used = {}, {}, {}, {}, [], {}, set()
        self.table = json.load(open(os.path.join(lib.CABIN, "surfaces.json"), encoding="utf-8"))
        stands = car.whole | rim
        mat = car.mat[stands]
        kind = np.where(np.char.startswith(mat.astype(str), "GLP_Glass"), "glass", np.where(np.char.startswith(mat.astype(str), "GLP_Paint"), "paint", "other"))
        self._shell = lib.Shell(car.T[stands], kind, np.zeros(len(mat), int), mat, ["car"])


def straps(figure, car, P, at, hips, want):
    """The seat belt: from its guide on the door's side over the shoulder to the buckle by the tunnel, and across the hips to the sill. Returns [(line, touches, normals, first, last)]."""
    body = figure.groups["body"]
    tree = BVHTree.FromPolygons(P.tolist(), body)
    out = -1.0 if car.hub[0] < 0 else 1.0                            # the door's side
    s, r = ("L", "R") if out < 0 else ("R", "L")
    shoulder, collar = at[f"upperarm01.{s}"], at[f"clavicle.{s}"]
    guide = np.array(want["guide"]) if "guide" in want else None
    if guide is None:
        # The pillar behind the door: the first thing beside and behind the shoulder, looked for from straight aside to the back. Glass stops the look as it would the belt. In a car whose
        # seat stands in the way everywhere (the mid-engined ones), the belt comes through the seat's own shoulder.
        kinds, slot = car.first_kinds(), None
        for back in np.arange(5.0, 75.0, 4.0):
            a = math.radians(back)
            way = np.array([out * math.cos(a), -math.sin(a), 0.0])
            hits = [kinds(shoulder + (0.0, 0.0, up), way, 0.55) for up in (0.10, 0.14, 0.18)]
            if any(h is None or h[1] == "glass" or h[0][0] * out < abs(shoulder[0]) - 0.02 for h in hits):
                continue
            # Its end goes a little into the trim, as through the slot of its guide.
            if all(h[1] == "seat" for h in hits):
                slot = hits[0][0] + way * 0.010 if slot is None else slot
            elif all(h[1] == "other" and h[0][0] * out > abs(shoulder[0]) + 0.02 for h in hits):
                guide = hits[1][0] + way * 0.006
                break
        else:
            # A pillar further back than that (a two-door car): walk along the door's side at shoulder height until trim, not glass, stands beside, for a hand's breadth on end. Seats
            # are looked through; the belt passes them on the outside.
            def beside(y, up):
                at_, left = np.array([shoulder[0] + out * 0.015, y, shoulder[2] + up]), 0.34
                for _ in range(6):
                    hit = kinds(at_, (out, 0.0, 0.0), left)
                    if hit is None or hit[1] != "seat":
                        return hit
                    left -= abs(hit[0][0] - at_[0]) + 0.001
                    at_ = hit[0] + (out * 0.001, 0.0, 0.0)
                return None
            for y in np.arange(shoulder[1] - 0.05, shoulder[1] - 0.60, -0.015) if slot is None else ():
                hits = [beside(y - far, up) for far in (0.0, 0.03) for up in (0.12, 0.17, 0.21)]
                if all(h is not None and h[1] == "other" for h in hits):
                    guide = hits[4][0] + (out * 0.006, 0.0, 0.0)
                    break
            else:
                guide = slot if slot is not None else shoulder + (out * 0.10, -0.12, 0.10)
                if slot is None:
                    log(car.key, "NO PLACE FOR THE BELT'S GUIDE: give one in CARS")
        if want.get("slot"):
            # A seat whose wing stands beside the shoulder: the belt goes in where the way to its guide meets the wing.
            start = shoulder * 0.45 + collar * 0.55 + (0.0, -0.03, 0.075)
            way = unit(guide - start)
            hit = kinds(start, way, np.linalg.norm(guide - start))
            if hit is not None and hit[1] == "seat":
                guide = slot = hit[0] + way * 0.012
        log(car.key, f"belt from {guide.round(3).tolist()}, {np.linalg.norm(guide - shoulder):.2f} m from the shoulder" + (", through the seat" if slot is not None and guide is slot else ""))
    side = want.get("buckle", 0.235)
    buckle = np.array([hips[0] - out * side, hips[1] + 0.015, hips[2] - 0.035])
    sill = np.array([hips[0] + out * (side + 0.015), hips[1] - 0.045, hips[2] - 0.075])
    chest = (at["spine01"] + at["spine02"]) / 2 + (0.0, 0.17, 0.02)
    over = (shoulder * 0.45 + collar * 0.55) + (0.0, 0.02, 0.10)
    groin = hips + (0.0, 0.20, 0.055)
    lines = []
    for way, first, last in (([guide, over, chest, buckle], (0.0, 0.55, 0.85), (-out, 0.3, 0.2)), ([buckle, hips + (-out * 0.17, 0.12, 0.05), groin, hips + (out * 0.17, 0.12, 0.05), sill], (-out, 0.3, 0.2), (out, 0.3, 0.2))):
        line, hold, normal = taut(way, tree, want.get("under_belt", 0.0095))
        lines.append((line, hold, normal, np.array(first, float), np.array(last, float)))
    return lines


def make(key, draft=False, pose_only=False):
    began = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = Car(key)
    figure = Figure(CARS[key].get("tall", TALL))
    want = posture(figure, car, {**USUAL, **CARS[key]})
    R, full, at, hips, notes = seated(figure, car, want)
    P = figure.skin(full, at)
    log(key, f"rim {car.rim:.4f} a {car.rim_a:.4f} b {car.rim_b:.4f}, backrest {car.lean:.1f} deg, seat x {car.seat_x:.3f}, hips {hips.round(3).tolist()}, eyes {((at['eye.L'] + at['eye.R']) / 2).round(3).tolist()} (the car's {car.eye.round(3).tolist()})")
    log(key, json.dumps(notes))
    short = max(notes["short L"], notes["short R"])
    if short > 0.003:
        log(key, f"HIS ARMS ARE {1000 * short:.0f} mm TOO SHORT for the wheel: the fingers close beside the rim. Lean him forward (CARS).")
    steer = car.T[car.top == "Steering"]
    around = {"seat_P": car.seat_T.reshape(-1, 3), "seat_F": np.arange(len(car.seat_T) * 3).reshape(-1, 3), "wheel_P": steer.reshape(-1, 3), "wheel_F": np.arange(len(steer) * 3).reshape(-1, 3)}
    H, middle = full["head"], helmet_middle(full["head"], at)
    if pose_only:
        t, a = np.meshgrid(np.linspace(0, 1, 30), np.radians(np.arange(0, 361, 6)), indexing="ij")
        dome, _ = on_shell(t * np.radians(shell_edge(a)), a)
        np.savez(os.path.join(work_folder(), f"{key}.npz"), body_P=P, body_F=np.array(figure.groups["body"]), helmet_P=dome.reshape(-1, 3) @ H.T + middle,
                 helmet_F=np.array([[i * 61 + j, i * 61 + j + 1, (i + 1) * 61 + j + 1, (i + 1) * 61 + j] for i in range(29) for j in range(60)]), **around)
        return
    overall, worn = dressed(figure, car, want, R, hips)
    log(key, f"overall of {len(overall.F)} quads worn after {time.time() - began:.0f} s")
    look = {**LOOKS[want.get("look_of", "navy")]}
    belts = []
    for line, hold, normal, first, last in straps(figure, car, P, at, hips, want):
        g, n, side = belt(line, hold, normal, first, last)
        worn = pressed(worn, line, n, side, hold)
        if not belts:
            # The guide it comes out of, on the pillar's trim or in the seat's wing.
            belts.append(lib.block(0.064, 0.024, 0.014, corner=0.008, edge=0.003, mat="C_DriverTrim").at(lib.frame(line[0] - unit(line[1] - line[0]) * 0.004, unit(line[1] - line[0]), n[0])))
        belts.append(g)
    pattern = Pattern(overall, worn)
    suit = patterned(figure, overall, worn, (1, 1, 1))
    # What the seat hides goes.
    q = suit.P[suit.T]
    deep = np.maximum(np.nan_to_num(car.into_back(q.reshape(-1, 3)), nan=-1.0), np.nan_to_num(car.into_cushion(q.reshape(-1, 3)), nan=-1.0)).reshape(-1, 3).min(1)
    hidden = (deep > 0.012) & (np.abs(q.mean(1)[:, 0] - car.seat_x) < 0.27)
    # The arms are a part of their own: in the car the player drives they give way to arms that move (driver_arms.py).
    sleeve = np.tile(is_sleeve(overall), 2)
    trunk, sleeves = (suit.like(T=suit.T[k], M=suit.M[k]).sound() for k in (~hidden & ~sleeve, ~hidden & sleeve))
    sewn, sewn_arms = parted(overall, worn, sewing(figure, overall, pattern, look) + hems(overall, worn, "C_DriverSuit", (0.9, 0.9, 0.9)))
    pieces = {"suit": [trunk], "sleeves": [sleeves], "sewn": sewn, "sewn on sleeves": sewn_arms, "gloves": gloves(figure, P), "neck": neck(figure, P), "shoes": shoes(figure, P), "belts": belts}
    frame = np.eye(4)
    frame[:3, :3], frame[:3, 3] = H, middle
    pieces["helmet"] = [g.at(frame) for g in helmet(look)]
    log(key, "triangles: " + ", ".join(f"{k} {sum(len(g.T) for g in v)}" for k, v in pieces.items()) + f"; hidden by the seat {int(hidden.sum())}")
    if draft:
        parts = {}
        for k, v in pieces.items():
            for name in {n for g in v for n in g.names}:
                g = Geo.join([g for g in v if g.names == [name]])
                label = {"C_DriverHelmet": "helmet", "C_DriverVisor": "visor", "C_DriverBelt": "belt", "C_DriverGlove": "glove", "C_DriverSuit": "suit"}.get(name, "belt")
                parts[f"{label}_{k}_P"], parts[f"{label}_{k}_F"] = g.P, g.T
        np.savez(os.path.join(work_folder(), f"{key}_draft.npz"), **parts, **around)
    done = Finish(car)
    done.material("C_DriverSuit", "lining_cloth", look["suit"], fuzz=0.35)
    # A colour of its own: a vertex colour, cut at 1 in the engine, can darken the overall's cloth but hardly lighten it.
    done.material("C_DriverBand", "lining_cloth", look["band"], fuzz=0.35)
    done.material("C_DriverKnit", "lining_cloth", 0.035, fuzz=0.3)
    done.material("C_DriverGlove", "leather_fine", look["glove"], rough=0.95)
    done.material("C_DriverHelmet", "plain", 1.0, rough=0.16)
    done.material("C_DriverVisor", "gloss_black", 0.03, rough=0.5)
    done.material("C_DriverTrim", "rubber", 0.032)
    done.material("C_DriverBelt", "lining_cloth", 0.032, fuzz=0.2, bump=1.0)
    for k, v in pieces.items():
        for g in v:
            done.add("DriverArms" if k in ("sleeves", "sewn on sleeves", "gloves") else "Driver", g, size=0.05, angle=50.0)
    made = done.finish(occlusion=not draft, windows=1.0, floor=0.12, samples=4 if draft else 6, check=False, to=OUT)
    os.remove(os.path.join(OUT, f"driver_{key}.json"))
    log(key, f"{sum(len(m['T']) for m in made.values())} triangles, {os.path.getsize(os.path.join(OUT, f'driver_{key}.glb')) / 1e6:.1f} MB, {time.time() - began:.0f} s")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name in [a for a in args if not a.startswith("--")]:
        make(name, "--draft" in args, "--pose" in args)
