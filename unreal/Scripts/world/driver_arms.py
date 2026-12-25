"""The arms of the driver at the wheel (driver.py) with bones in them: Import/Cars/driver/arms_<key>.glb, a skinned mesh in the car's frame, posed as the figure sits, the wheel straight.
The game turns the hands with the rim and lets the elbows follow (GlpArms.cpp), from the driver's seat and from outside; cars.py lays the mesh into the level.

Usage: python driver_arms.py <key...>    one file per car (starts Blender, whose path stands in GLP_BLENDER)
       blender --background --python driver_arms.py -- <key...>

What is here and not in driver.py: from the seat the gloves are half a metre away and fill a seventh of the picture's width each. They are the figure's own, divided once more, with
what makes a glove one: the seams along the fingers, three lines of stitches on the back, a strap at the wrist. The sleeves are the simulated overall's, cut off at the armholes,
where the figure's trunk goes on.

The bones lie flat under one root at the car's origin: UpperArm at the shoulder joint, ForeArm and ForeTwist both at the elbow (the forearm's turn about itself is shared out along
it), Hand at the wrist; _L and _R. Their places in the rest pose are all the game needs to know of the arm."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__" and "bpy" not in sys.modules:
    blender = os.environ.get("GLP_BLENDER") or sys.exit("GLP_BLENDER: Blender's path is not set")
    for key in [a for a in sys.argv[1:] if not a.startswith("--")]:
        subprocess.run([blender, "--background", "--factory-startup", "--python", os.path.abspath(__file__), "--", key], check=True)
    sys.exit(0)

sys.path.insert(0, HERE)
import driver as d  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402
from driver import Geo, lib, load, log, unit, unit_rows  # noqa: E402
from prepare_car_model import save  # noqa: E402

BONES = ["Arms_Root"] + [f"{name}_{s}" for s in "LR" for name in ("UpperArm", "ForeArm", "ForeTwist", "Hand")]


class Net:
    """What driver.Pattern asks of a garment: its cut and its faces."""

    def __init__(self, rest, F):
        self.rest, self.F = rest, F


def tree_over(points):
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    return tree


def bone_of(name):
    """The bone of ours that carries a bone of MakeHuman's rig ('lowerarm02.L'), as an index into BONES."""
    stem, _, s = name.partition(".")
    if stem in ("upperarm01", "upperarm02"):
        return BONES.index(f"UpperArm_{s}")
    if stem == "lowerarm01":
        return BONES.index(f"ForeArm_{s}")
    if stem == "lowerarm02":
        return BONES.index(f"ForeTwist_{s}")
    if stem.startswith(("wrist", "metacarpal", "finger")):
        return BONES.index(f"Hand_{s}")
    return 0


def shares(figure):
    """Every vertex of MakeHuman's mesh: how much of it goes with each of our bones."""
    out = np.zeros((len(figure.P), len(BONES)))
    for name, (index, w) in figure.W.items():
        np.add.at(out[:, bone_of(name)], index, w)
    return out


def glove(figure, posed, weights, s, sign):
    """One hand's glove, finer than the outside figure's: [(geometry)], and its points with their shares of the bones."""
    faces = np.array(figure.groups["body"], int)
    wrist, back = figure.head(f"wrist.{s}"), figure.head(f"lowerarm02.{s}")
    along = unit(wrist - back)
    middle = figure.P[faces].mean(1)
    mine = faces[((middle - wrist) @ along > -0.056) & (middle[:, 0] * sign > 0) & (np.linalg.norm(middle - wrist, axis=1) < 0.26)]
    used, t = np.unique(mine, return_inverse=True)
    coarse = t.reshape(-1, 4)
    net = d.Refined(coarse, len(used), 1)
    rest = net.apply(d.smoothed(figure.P[used], coarse, 2, 0.35))
    P = net.apply(d.smoothed(posed[used], coarse, 2, 0.35))
    W = net.apply(weights[used], linear=True)
    F = net.faces
    N = d.normals_of(P, F)
    frame = figure.hand[s]["frame"]                    # along the hand, to the thumb's side, out of the palm
    q = (rest - wrist) @ frame
    # Leather does not lie as close as skin: a little loose over the back of the hand, gathered into shallow folds towards the wrist.
    on_back = np.clip(-(d.normals_of(rest, F) @ frame[:, 2]), 0, 1)
    fold = np.exp(-(((q[:, 0] - 0.004) / 0.020) ** 2)) * np.sin(q[:, 0] * 2 * np.pi / 0.0105 + 9.0 * q[:, 1] / 0.05 + 1.3 * np.sin(q[:, 1] / 0.011))
    P = P + N * (d.GLOVE + 0.0008 + 0.0008 * on_back * fold)[:, None]
    parts = [d.quad_geo(P, F, "C_DriverGlove", q[:, [1, 0]]).aged(0.4, 1.6)]
    pattern = d.Pattern(Net(rest, F), P)
    sewn, thread = [], []

    def seam(points, width, height, stitch=0.0, pitch=0.0034, tint=0.92, beside=0.0):
        """A seam along points near the glove at rest: the edge of leather turned over, a thread along it."""
        points = np.asarray(points, float)
        if len(points) < 4:
            return
        for _ in range(2):
            points[1:-1] = 0.5 * points[1:-1] + 0.25 * (points[2:] + points[:-2])
        if width:
            sewn.append(pattern.band(points, width, height, "C_DriverGlove", 3, (tint,) * 3, step=0.0025))
        if stitch:
            line = lib.evenly(points, 0.0015)
            c, w = pattern.stick(line)
            on, n = np.einsum("ij,ijk->ik", w, pattern.P[c]), unit_rows(np.einsum("ij,ijk->ik", w, pattern.N[c]))
            side = unit_rows(np.cross(n, unit_rows(np.gradient(on, axis=0))))
            thread.append(lib.thread_along(on + side * beside + n * (height if width else 0.0), n, pitch, pitch * 0.68, stitch, 5.0, seed=int(abs(points[0][2]) * 1e5) % 997, mat="C_DriverThread"))

    k = {i: figure.head(f"finger{i}-1.{s}") for i in (2, 3, 4, 5)}
    out = -frame[:, 2]                                 # out of the back of the hand
    for a, b in ((2, 3), (3, 4), (4, 5)):
        # The three lines on the back run from between the knuckles towards the wrist and draw together a little.
        start, end = (k[a] + k[b]) / 2 - frame[:, 0] * 0.004, wrist + frame[:, 0] * 0.026 + ((k[a] + k[b]) / 2 - wrist) @ frame[:, 1] * 0.72 * frame[:, 1]
        line = [pattern.cut(start + (end - start) * t + out * 0.06, -out, 0.12) for t in np.linspace(0, 1, 16)]
        seam([p for p in line if p is not None], 0.0026, 0.0009, 0.00055)
    for i in (2, 3, 4, 5):
        # The seams along the fingers, a third of the way round from their backs, where the driver sees them.
        joints = [figure.head(f"finger{i}-{j}.{s}") for j in (1, 2, 3)] + [figure.tail(f"finger{i}-3.{s}")]
        for side in (-1.0, 1.0):
            line = []
            for j in range(3):
                a, b = joints[j], joints[j + 1]
                way = unit(b - a)
                over = unit(out - way * (out @ way))
                toward = unit(over * 0.62 + np.cross(way, over) * side * 0.78)
                for t in np.linspace(0.18 if j == 0 else 0.0, 1.0 if j < 2 else 0.86, 7, endpoint=j == 2):
                    p = pattern.cut(a + (b - a) * t + toward * 0.030, -toward, 0.040)
                    if p is not None:
                        line.append(p)
            seam(line, 0.0017, 0.0005, 0.00045, 0.0030)
    # The strap round the wrist, its end lying over it on the back, held by a stud.
    ring = []
    for angle in np.radians(np.arange(0, 360, 8.0)):
        way = frame[:, 1] * np.cos(angle) + frame[:, 2] * np.sin(angle)
        way = unit(way - along * (way @ along))
        p = pattern.cut(wrist - along * 0.012 + way * 0.07, -way, 0.12)
        if p is not None:
            ring.append(p)
    if len(ring) > 30:
        sewn.append(pattern.band(ring, 0.017, 0.0016, "C_DriverGlove", 5, (0.90, 0.90, 0.90), closed=True, step=0.005))
        for edge in (-0.0066, 0.0066):
            line = np.array([p + along * edge for p in ring])
            c, w = pattern.stick(lib.evenly(line, 0.003, True))
            on, n = np.einsum("ij,ijk->ik", w, pattern.P[c]), unit_rows(np.einsum("ij,ijk->ik", w, pattern.N[c]))
            thread.append(lib.thread_along(on + n * 0.0016, n, 0.0034, 0.0023, 0.0005, 5.0, seed=int(abs(edge + 0.01) * 1e5), mat="C_DriverThread"))
        p = pattern.cut(wrist - along * 0.012 + out * 0.07 + frame[:, 1] * 0.006, -out, 0.12)
        if p is not None:
            c, w = pattern.stick([p])
            on, n = np.einsum("ij,ijk->ik", w, pattern.P[c])[0], unit(np.einsum("ij,ijk->ik", w, pattern.N[c])[0])
            stud = lib.lathe([(0.0052, -0.0006), (0.0052, 0.0006), (0.0044, 0.0014), (0.0024, 0.0017), (0.0, 0.0018)], 24, mat="C_DriverStud")
            sewn.append(stud.at(lib.frame(on + n * 0.0018, n, along)))
    return parts + sewn + thread, P, W


def sleeves(figure, overall, worn, look):
    """The overall's sleeves with their stripes and hems, and their points with their shares of the bones."""
    W = np.zeros((len(overall.rest), len(BONES)))
    left = overall.rest[:, 0] < 0
    for stem, share in overall.share.items():
        for s, mine in (("L", left), ("R", ~left)):
            W[mine, bone_of(f"{stem}.{s}")] += share[mine]
    W /= np.maximum(W.sum(1), 1e-9)[:, None]
    mine = d.is_sleeve(overall)
    suit = d.patterned(figure, overall, worn, (1, 1, 1))
    keep = np.tile(mine, 2)
    parts = [suit.like(T=suit.T[keep], M=suit.M[keep]).sound()]
    parts += d.parted(overall, worn, d.sewing(figure, overall, d.Pattern(overall, worn), look) + d.hems(overall, worn, "C_DriverSuit", (0.9, 0.9, 0.9)))[1]
    on_arm = np.unique(overall.F[mine])
    return parts, worn[on_arm], W[on_arm]


def give_bones(path, at, clouds):
    """The file's one mesh gets bones: four shares a vertex, looked up at the nearest of the points they were worked out for. clouds: {start of a material's name: (points, shares)}."""
    doc, blob = load(path)
    blob = bytearray(blob)
    trees = {name: (tree_over(P), W) for name, (P, W) in clouds.items()}

    def put(data, kind, component, target=None):
        blob.extend(b"\0" * (-len(blob) % 4))
        view = {"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes}
        if target:
            view["target"] = target
        doc["bufferViews"].append(view)
        blob.extend(data.tobytes())
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": component, "count": len(data), "type": kind})
        return len(doc["accessors"]) - 1

    node = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "Arms")
    for p in doc["meshes"][doc["nodes"][node]["mesh"]]["primitives"]:
        name = doc["materials"][p["material"]]["name"]
        tree, W = next(v for k, v in trees.items() if name.startswith(k))
        q = lib.from_gltf(d.read_accessor(doc, blob, p["attributes"]["POSITION"]).astype(float))
        found = [tree.find_n(x, 3) for x in q]
        w = np.zeros((len(q), len(BONES)))
        for i, near in enumerate(found):
            k = np.array([1.0 / (f[2] + 1e-5) for f in near])
            w[i] = (W[[f[1] for f in near]] * (k / k.sum())[:, None]).sum(0)
        best = np.argsort(-w, axis=1)[:, :4]
        four = np.take_along_axis(w, best, 1)
        four /= np.maximum(four.sum(1), 1e-9)[:, None]
        best = np.where(four > 0, best, 0)
        p["attributes"]["JOINTS_0"] = put(best.astype(np.uint8), "VEC4", 5121, 34962)
        p["attributes"]["WEIGHTS_0"] = put(four.astype(np.float32), "VEC4", 5126, 34962)
    first = len(doc["nodes"])
    places = lib.to_gltf(np.array([at[n] for n in BONES], float))
    doc["nodes"].append({"name": BONES[0], "children": list(range(first + 1, first + len(BONES)))})
    doc["nodes"] += [{"name": n, "translation": p.round(6).tolist()} for n, p in zip(BONES[1:], places[1:])]
    inverse = np.tile(np.eye(4, dtype=np.float32), (len(BONES), 1, 1))
    inverse[:, 3, :3] = -places.round(6)                                   # column by column, as glTF wants it
    doc["skins"] = [{"name": "Arms", "skeleton": first, "joints": list(range(first, first + len(BONES))), "inverseBindMatrices": put(inverse.reshape(-1, 16), "MAT4", 5126)}]
    doc["nodes"][node]["skin"] = 0
    doc["scenes"][0]["nodes"].append(first)
    doc["buffers"][0]["byteLength"] = len(blob)
    save(path, doc, blob)


def make(key):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = d.Car(key)
    figure = d.Figure(d.CARS[key].get("tall", d.TALL))
    want = d.posture(figure, car, {**d.USUAL, **d.CARS[key]})
    R, full, at, hips, notes = d.seated(figure, car, want)
    posed = figure.skin(full, at)
    overall, worn = d.dressed(figure, car, want, R, hips)
    look = d.LOOKS[want.get("look_of", "navy")]
    weights = shares(figure)
    parts, points, W = sleeves(figure, overall, worn, look)
    clouds, hands = {"C_DriverSuit": (points, W), "C_DriverBand": (points, W)}, []
    for s, sign in (("L", -1.0), ("R", 1.0)):
        g, P, w = glove(figure, posed, weights, s, sign)
        parts += g
        hands.append((P, w))
    both = tuple(np.vstack(x) for x in zip(*hands))
    clouds.update({"C_DriverGlove": both, "C_DriverThread": both, "C_DriverStud": both})
    done = d.Finish(car)
    done.key = f"arms_{key}"
    done.material("C_DriverSuit", "lining_cloth", look["suit"], fuzz=0.35)
    done.material("C_DriverBand", "lining_cloth", look["band"], fuzz=0.35)
    done.material("C_DriverGlove", "leather_fine", look["glove"], rough=0.95)
    done.material("C_DriverThread", "thread", 0.10)
    done.material("C_DriverStud", "metal_satin", 0.30)
    for g in parts:
        done.add("Arms", g, size=0.05, angle=50.0)
    made = done.finish(windows=1.0, floor=0.12, samples=6, check=False, to=d.OUT)
    path = os.path.join(d.OUT, f"arms_{key}.glb")
    os.remove(path[:-4] + ".json")
    places = {"Arms_Root": np.zeros(3)}
    for s in "LR":
        places.update({f"UpperArm_{s}": at[f"upperarm01.{s}"], f"ForeArm_{s}": at[f"lowerarm01.{s}"], f"ForeTwist_{s}": at[f"lowerarm01.{s}"], f"Hand_{s}": at[f"wrist.{s}"]})
    give_bones(path, places, clouds)
    log(key, f"arms: {sum(len(m['T']) for m in made.values())} triangles, {os.path.getsize(path) / 1e6:.1f} MB;", json.dumps({n: np.round(p, 3).tolist() for n, p in places.items() if n != "Arms_Root"}))


if __name__ == "__main__":
    for name in [a for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) if not a.startswith("--")]:
        make(name)
