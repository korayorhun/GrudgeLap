"""The arms of the driver at the wheel (driver.py) with bones in them: Import/Cars/driver/arms_<key>.glb, a skinned mesh in the car's frame, posed as the figure sits, the wheel straight.
The game turns the hands with the rim and lets the elbows follow (GlpArms.cpp), from the driver's seat and from outside; cars.py lays the mesh into the level.

Usage: python driver_arms.py <key...>    one file per car (starts Blender, whose path stands in GLP_BLENDER)
       blender --background --python driver_arms.py -- <key...>

What is here and not in driver.py: from the seat the gloves are half a metre away and fill a seventh of the picture's width each. They are the figure's own hands, divided once more, in
leather cut like a real glove's (glove()): two halves sewn along the hand's outline, three lines of stitches on the back, air holes, a strap at the wrist. Above it a knitted cuff
(cuff()) into which the sleeve is gathered (sleeve()): the simulated overall's, cut off at the armhole, where the figure's trunk goes on.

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
from mathutils import Vector, noise  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402
from driver import Geo, lib, load, log, unit, unit_rows  # noqa: E402
from prepare_car_model import save  # noqa: E402

# The gear lever's knob in the car's frame (Blender's axes, metres), where the right hand goes when the gear is changed; the cars with paddles have none.
KNOBS = {"flat12": (-0.09, 0.46, -0.045), "hothatch": (0.0, -0.03, 0.059), "five": (0.01, 0.05, 0.104), "turbohatch": (0.0, 0.13, 0.021), "estate": (0.0, 0.20, 0.040), "fleet": (0.0, 0.09, -0.078),
         "brz": (0.0, 0.18, 0.010), "clio": (0.005, 0.10, 0.092)}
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


class Forearm:
    """The skin from the middle of the forearm to the root of the hand, divided once: what the cuff is knitted round. Lengths along the arm count from the wrist's joint, + towards the
    fingers."""

    def __init__(self, figure, posed, weights, s, sign):
        faces = np.array(figure.groups["body"], int)
        self.wrist, back = figure.head(f"wrist.{s}"), figure.head(f"lowerarm02.{s}")
        self.along = unit(self.wrist - back)
        middle = figure.P[faces].mean(1)
        far = (middle - self.wrist) @ self.along
        mine = faces[(far > -0.17) & (far < 0.05) & (middle[:, 0] * sign > 0) & (np.linalg.norm(middle - self.wrist - far[:, None] * self.along, axis=1) < 0.08)]
        used, t = np.unique(mine, return_inverse=True)
        coarse = t.reshape(-1, 4)
        net = d.Refined(coarse, len(used), 1)
        self.F, self.W = net.faces, net.apply(weights[used], linear=True)
        self.P = net.apply(d.smoothed(posed[used], coarse, 2, 0.35))
        self.pattern = d.Pattern(Net(net.apply(d.smoothed(figure.P[used], coarse, 2, 0.35)), self.F), self.P)
        thumb = figure.hand[s]["frame"][:, 1]
        self.u = unit(thumb - self.along * (thumb @ self.along))
        self.v = np.cross(self.along, self.u)

    def ring(self, far, count):
        """Points of the skin at rest round the arm, the first towards the thumb."""
        out = []
        for a in np.arange(72) * 2 * np.pi / 72:
            way = self.u * np.cos(a) + self.v * np.sin(a)
            p = self.pattern.cut(self.wrist + self.along * far + way * 0.09, -way, 0.12)
            out.append(p if p is not None else np.full(3, np.nan))
        out = np.array(out)
        k = np.arange(count) * 72 / count
        ok = np.isfinite(out[:, 0])
        return np.stack([np.interp(k, np.flatnonzero(ok), out[ok, j], period=72) for j in range(3)], 1)

    def lift(self, points, height):
        """Points of the skin at rest, height above it as it is posed."""
        c, w = self.pattern.stick(points)
        return np.einsum("ij,ijk->ik", w, self.pattern.P[c]) + unit_rows(np.einsum("ij,ijk->ik", w, self.pattern.N[c])) * np.broadcast_to(height, (len(points),))[:, None]


def rough(points, size, seed=0.0):
    """Perlin's noise at points, its waves about size metres long."""
    q = np.asarray(points, float) / size + seed
    return np.array([noise.noise(Vector(p)) for p in np.pad(q, ((0, 0), (0, 3 - q.shape[1])))])


# ---------------------------------------------------------------- the gloves

GRAIN = 2.2           # the tile's leather is a seat's, with its wrinkles a finger apart; a glove's lie so many times closer


def crease(n, width):
    """1 along the lines where the noise n changes its sign, 0 away from them: what a fold that has set looks like from above."""
    return np.maximum(0.0, 1.0 - np.abs(n) / width) ** 1.5


def outline(F, half):
    """The lines along which the two halves of a quad mesh meet, as runs of vertices."""
    pairs = np.stack([F, np.roll(F, -1, axis=1)], axis=2).reshape(-1, 2)
    edges, back = np.unique(np.sort(pairs, axis=1), axis=0, return_inverse=True)
    side = np.zeros((len(edges), 2), int)
    np.add.at(side, (back.reshape(-1), np.repeat(half.astype(int), 4)), 1)
    border = edges[(side > 0).all(1)]
    after = {}
    for a, b in border.tolist():
        after.setdefault(a, set()).add(b)
        after.setdefault(b, set()).add(a)
    runs = []
    while any(after.values()):
        start = next((v for v, n in after.items() if len(n) == 1), None)
        start = next(v for v, n in after.items() if n) if start is None else start
        run, v = [start], start
        while after[v]:
            n = after[v].pop()
            after[n].discard(v)
            run.append(n)
            v = n
        runs.append(run)
    return border, runs


def flat(rest, F, half, border):
    """Coordinates in metres for every corner: the leather's two halves laid flat, cut where they are sewn together."""
    o = d.object_of("flat", rest, F)
    cut = {tuple(e) for e in border.tolist()}
    for e in o.data.edges:
        e.use_seam = tuple(sorted(e.vertices)) in cut
    o.data.uv_layers.new(name="flat")
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.empty(len(F) * 8, np.float32)
    o.data.uv_layers["flat"].data.foreach_get("uv", uv)
    bpy.data.objects.remove(o, do_unlink=True)
    uv = uv.reshape(-1, 4, 2).astype(float)
    # Each piece to its true size. Pieces: faces joined over edges that are not cut.
    piece = np.arange(len(F))
    pairs = np.stack([F, np.roll(F, -1, axis=1)], axis=2).reshape(-1, 2)
    owner, seen = np.repeat(np.arange(len(F)), 4), {}
    links = []
    for i, e in enumerate(map(tuple, np.sort(pairs, axis=1).tolist())):
        if e in cut:
            continue
        if e in seen:
            links.append((owner[i], seen[e]))
        else:
            seen[e] = owner[i]
    links = np.array(links)
    while True:
        low = np.minimum(piece[links[:, 0]], piece[links[:, 1]])
        was = piece.copy()
        np.minimum.at(piece, links[:, 0], low)
        np.minimum.at(piece, links[:, 1], low)
        piece = piece[piece]
        if (piece == was).all():
            break
    area = np.linalg.norm(np.cross(rest[F[:, 2]] - rest[F[:, 0]], rest[F[:, 3]] - rest[F[:, 1]]), axis=1) / 2
    a, b = uv[:, 2] - uv[:, 0], uv[:, 3] - uv[:, 1]
    laid = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
    for i in np.unique(piece):
        mine = piece == i
        uv[mine] *= np.sqrt(area[mine].sum() / max(laid[mine].sum(), 1e-12))
    return uv


def glove(figure, posed, weights, s, sign):
    """One hand's glove, finer than the outside figure's: its parts, and its points with their shares of the bones."""
    faces = np.array(figure.groups["body"], int)
    wrist, back = figure.head(f"wrist.{s}"), figure.head(f"lowerarm02.{s}")
    along = unit(wrist - back)
    middle = figure.P[faces].mean(1)
    mine = faces[((middle - wrist) @ along > -0.045) & (middle[:, 0] * sign > 0) & (np.linalg.norm(middle - wrist, axis=1) < 0.26)]
    used, t = np.unique(mine, return_inverse=True)
    coarse = t.reshape(-1, 4)
    # Divided twice; the inner numbers (F1, the first of the points) are the first division's, whose faces do where the seat never looks.
    first = d.Refined(coarse, len(used), 1)
    F1, net = first.faces, d.Refined(first.faces, first.count, 1)
    twice = lambda values, linear=False: net.apply(first.apply(values, linear), linear)
    rest = twice(d.smoothed(figure.P[used], coarse, 2, 0.35))
    P = twice(d.smoothed(posed[used], coarse, 2, 0.35))
    W = twice(weights[used], True)
    F = net.faces
    N, N0 = d.normals_of(P, F), d.normals_of(rest, F)
    frame = figure.hand[s]["frame"]                    # along the hand, to the thumb's side, out of the palm
    palm, out = frame[:, 2], -frame[:, 2]
    q = (rest - wrist) @ frame
    parts = []

    # Leather lies looser than skin: uneven all over, broken into fine lines where it is worked most, folded at the wrist and at the root of the thumb, creased across the joints.
    web = ((figure.head(f"finger1-2.{s}") + figure.head(f"finger2-1.{s}")) / 2 - wrist) @ frame
    way = unit(web * (1, 1, 0))
    root = np.stack([q @ way, q @ np.cross((0, 0, 1.0), way), q[:, 2]], 1)              # along the line from the wrist to the thumb's web, across it
    worked = np.exp(-(((root[:, 0] - 0.55 * np.linalg.norm(web[:2])) / 0.026) ** 2) - (root[:, 1] / 0.021) ** 2)
    wrung = np.exp(-(((q[:, 0] - 0.006) / 0.021) ** 2))
    rise = 0.00062 * rough(q, 0.021) + 0.00030 * rough(q, 0.0085, 7.0)
    lines = crease(rough(q, 0.0125, 31.0), 0.16) + 0.6 * crease(rough(q, 0.0072, 47.0), 0.16)
    rise -= 0.00020 * lines * (0.45 + 0.55 * np.maximum(worked, wrung))
    fold = np.sin(q[:, 0] * 2 * np.pi / 0.0115 + 9.0 * q[:, 1] / 0.05 + 2.4 * rough(q, 0.020, 3.0))
    rise += 0.0012 * wrung * fold * (0.55 + 0.9 * np.abs(rough(q, 0.024, 13.0)))
    rise -= 0.0013 * worked * crease(rough(root / (0.034, 0.0105, 0.0105), 1.0, 19.0), 0.30)
    joints = [(1, 2), (1, 3)] + [(i, j) for i in (2, 3, 4, 5) for j in (1, 2, 3)]
    for i, j in joints:
        a = figure.head(f"finger{i}-{j}.{s}")
        way = unit(figure.tail(f"finger{i}-{j}.{s}") - a)
        x = (rest - a) @ way
        r = np.linalg.norm(rest - a - x[:, None] * way, axis=1)
        inner = unit(palm - way * (palm @ way))
        near = np.exp(-((x / 0.0105) ** 2)) * np.exp(-((r / 0.019) ** 6)) * (0.35 + 0.65 * np.clip(0.5 + 0.8 * (N0 @ inner), 0, 1))
        rise -= 0.00075 * near * np.abs(np.cos(np.pi * x / 0.0050 + 2.2 * rough(q, 0.012, 11.0 + i))) ** 3

    # Cut like a real one: a half for the back, a half for the palm, sewn together along the hand's outline.
    once = first.count
    turned = d.smoothed(N0[:once], F1, 12, 0.5) @ out
    half = turned[F1].mean(1) > 0.05
    border, runs = outline(F1, half)
    # The seam draws the leather into little puckers, one every second or third stitch.
    drawn = [lib.evenly(rest[np.array(run)], 0.0008) for run in runs]
    tree, far = tree_over(np.vstack(drawn)), np.concatenate([np.arange(len(l)) * 0.0008 for l in drawn])
    found = [tree.find(p)[1:] for p in rest]
    beside, run_ = np.array([f[1] for f in found]), far[[f[0] for f in found]]
    rise -= 0.00042 * np.exp(-beside / 0.0042) * np.abs(np.sin(np.pi * run_ / 0.0078 + 1.8 * rough(q, 0.014, 23.0))) ** 2 * (0.5 + 1.2 * np.abs(rough(q, 0.018, 29.0)))
    P = P + N * (d.GLOVE + 0.0008 + rise)[:, None]
    uv = flat(rest[:once], F1, half, border)
    # Fine where it is seen: the back, the thumb, the wrist. The palm and the fingers behind the rim stay as they were divided once; where the two meet, the fine edge lies on the coarse one.
    middle1 = q[:once][F1].mean(1)
    thumb = np.min([np.linalg.norm(rest[:once][F1].mean(1) - (figure.head(f"finger1-{j}.{s}") * (1 - t) + figure.tail(f"finger1-{j}.{s}") * t), axis=1) for j in (2, 3) for t in (0, 0.5, 1)], axis=0)
    fine = (half & (middle1[:, 0] < 0.112)) | (thumb < 0.022) | (middle1[:, 1] > 0.030) | (middle1[:, 0] < 0.030)
    _, _, edges, back, _, owner = net.steps[0]
    seen = np.zeros((len(edges), 2), int)
    np.add.at(seen, (back, fine[owner].astype(int)), 1)
    meet = np.flatnonzero((seen > 0).all(1))
    P[once + len(F1) + meet] = P[edges[meet]].mean(1)
    mid = (uv + np.roll(uv, -1, axis=1)) / 2
    four = np.stack([np.stack([uv[:, k], mid[:, k], uv.mean(1), mid[:, k - 1]], 1) for k in range(4)], 1)
    for faces, corner in ((F1[~fine], uv[~fine]), (F.reshape(-1, 4, 4)[fine].reshape(-1, 4), four[fine].reshape(-1, 4, 2))):
        code = np.round(corner / 1e-6).astype(np.int64)
        _, pick, inverse = np.unique(np.column_stack([faces.ravel(), code.reshape(-1, 2)]), axis=0, return_index=True, return_inverse=True)
        parts.append(d.quad_geo(P[faces.ravel()[pick]], inverse.reshape(faces.shape), "C_DriverGlove", corner.reshape(-1, 2)[pick] * GRAIN).aged(0.4, 1.4))
    log(f"glove {s}: {int(fine.sum())} of {len(fine)} faces fine")
    pattern = d.Pattern(Net(rest, F), P)
    sewn, thread = [], []
    q = q[:once]

    def seam(points, width, height, stitch=0.0, pitch=0.0034, tint=0.92, beside=0.0, rounds=2):
        """A seam along points near the glove at rest: the edge of leather turned over, a thread along it."""
        points = np.asarray(points, float)
        if len(points) < 4:
            return
        for _ in range(rounds):
            points[1:-1] = 0.5 * points[1:-1] + 0.25 * (points[2:] + points[:-2])
        if width:
            sewn.append(pattern.band(points, width, height, "C_DriverGlove", 3, (tint,) * 3, step=0.0025))
        if stitch:
            line = lib.evenly(points, 0.0015)
            c, w = pattern.stick(line)
            on, n = np.einsum("ij,ijk->ik", w, pattern.P[c]), unit_rows(np.einsum("ij,ijk->ik", w, pattern.N[c]))
            side = unit_rows(np.cross(n, unit_rows(np.gradient(on, axis=0))))
            thread.append(lib.thread_along(on + side * beside + n * (height if width and abs(beside) < width / 2 else 0.0), n, pitch, pitch * 0.68, stitch, 5.0, seed=int(abs(points[0][2]) * 1e5) % 997, mat="C_DriverThread"))

    # The halves' seam: from the wrist round the thumb and every finger; the two edges stand up a little, the thread goes through them.
    # Round the middle, ring and little finger nobody sees it: they lie behind the rim.
    shown = (q[:, 0] > STRAP + 0.005) & (q[:, 1] > -0.012)
    for run in runs:
        run = np.array(run)
        for part in np.split(run, np.flatnonzero(np.diff(shown[run].astype(int))) + 1):
            if len(part) > 8 and shown[part[0]]:
                seam(rest[part], 0.0021, 0.0011, 0.00050, 0.0032, 0.85, rounds=6)
    k = {i: figure.head(f"finger{i}-1.{s}") for i in (2, 3, 4, 5)}
    for a, b in ((2, 3), (3, 4), (4, 5)):
        # The three lines on the back run from between the knuckles towards the wrist and draw together a little.
        start, end = (k[a] + k[b]) / 2 - frame[:, 0] * 0.004, wrist + frame[:, 0] * 0.026 + ((k[a] + k[b]) / 2 - wrist) @ frame[:, 1] * 0.72 * frame[:, 1]
        line = [pattern.cut(start + (end - start) * t + out * 0.06, -out, 0.12) for t in np.linspace(0, 1, 16)]
        seam([p for p in line if p is not None], 0.0026, 0.0009, 0.00055)
    # Air holes on the backs of the first joints, three across.
    holes = []
    for i in (1, 2, 3, 4, 5):
        j = 2 if i == 1 else 1
        a, b = figure.head(f"finger{i}-{j}.{s}"), figure.tail(f"finger{i}-{j}.{s}")
        way = unit(b - a)
        over = unit((out * 0.45 + frame[:, 1] * 0.9) if i == 1 else out)
        over = unit(over - way * (over @ way))
        across = np.cross(way, over)
        for t in np.linspace(0.24, 0.80, 5):
            for x in (-0.0042, 0.0, 0.0042):
                p = pattern.cut(a + (b - a) * (t + (0.055 if x else 0.0)) + across * x + over * 0.030, -over, 0.040)
                if p is not None:
                    holes.append(p)
    if holes:
        c, w = pattern.stick(holes)
        on, n = np.einsum("ij,ijk->ik", w, pattern.P[c]), unit_rows(np.einsum("ij,ijk->ik", w, pattern.N[c]))
        for p, m in zip(on, n):
            dot = lib.lathe([(0.00062, 0.00004), (0.00050, 0.00012), (0.0, 0.00012)], 8, mat="C_DriverGlove").tint(0.10, 0.10, 0.10)
            sewn.append(dot.at(lib.frame(p, m, along)))
    # The strap round the wrist, its end lying over it on the back, held by a stud.
    ring = []
    for angle in np.radians(np.arange(0, 360, 8.0)):
        way = frame[:, 1] * np.cos(angle) + frame[:, 2] * np.sin(angle)
        way = unit(way - along * (way @ along))
        p = pattern.cut(wrist - along * STRAP + way * 0.07, -way, 0.12)
        if p is not None:
            ring.append(p)
    if len(ring) > 30:
        sewn.append(pattern.band(ring, 0.016, 0.0015, "C_DriverGlove", 5, (0.90, 0.90, 0.90), closed=True, step=0.004))
        for edge in (-0.0062, 0.0062):
            line = np.array([p + along * edge for p in ring])
            c, w = pattern.stick(lib.evenly(line, 0.003, True))
            on, n = np.einsum("ij,ijk->ik", w, pattern.P[c]), unit_rows(np.einsum("ij,ijk->ik", w, pattern.N[c]))
            thread.append(lib.thread_along(on + n * 0.0015, n, 0.0034, 0.0023, 0.0005, 5.0, seed=int(abs(edge + 0.01) * 1e5), mat="C_DriverThread"))
        p = pattern.cut(wrist - along * STRAP + out * 0.07 + frame[:, 1] * 0.010, -out, 0.12)
        if p is not None:
            c, w = pattern.stick([p])
            on, n = np.einsum("ij,ijk->ik", w, pattern.P[c])[0], unit(np.einsum("ij,ijk->ik", w, pattern.N[c])[0])
            stud = lib.lathe([(0.0052, -0.0006), (0.0052, 0.0006), (0.0044, 0.0014), (0.0024, 0.0017), (0.0, 0.0018)], 24, mat="C_DriverStud")
            sewn.append(stud.at(lib.frame(on + n * 0.0017, n, along)))
    return parts + [g.like(UV=g.UV * GRAIN) for g in sewn] + thread, P, W


# ---------------------------------------------------------------- the sleeves

# Metres up the arm from the wrist's joint: the middle of the glove's strap, the knitted cuff's edge over the glove, the seam where the sleeve is gathered into it, and from where on the
# simulated sleeve is as it was.
STRAP, CUFF, SEAM, FREE = 0.000, 0.014, 0.062, 0.220


def cuff(arm):
    """The knitted cuff: ribs all round, its edge folded over on the glove, its other end in the sleeve."""
    ribs, each = 50, 6
    n = ribs * each
    wave = (0.5 + 0.5 * np.cos(np.arange(n) * 2 * np.pi / each)) ** 0.8
    rows, uv, shade = [], [], []
    # Along the arm and the height over the skin: from inside round the folded edge, along the outside, into the sleeve.
    way = [(CUFF + 0.008, 0.0014, 0.0), (CUFF + 0.0012, 0.0016, 0.3), (CUFF, 0.0026, 0.6), (CUFF + 0.0006, 0.0034, 0.9)]
    way += [(CUFF + x, 0.0036 + 0.0012 * np.sin(np.pi * x / (SEAM - CUFF)) ** 0.8, 1.0) for x in np.linspace(0.003, SEAM - CUFF, 14)] + [(SEAM + 0.005, 0.0022, 0.6)]
    around = None
    for far, high, deep in way:
        at_rest = arm.ring(-far, n)
        around = np.linalg.norm(np.diff(np.vstack([at_rest, at_rest[:1]]), axis=0), axis=1) if around is None else around
        # Knitted wool gives: it is nowhere quite round and its ribs nowhere quite even.
        soft = deep * (0.0008 * rough(at_rest, 0.021, 5.0) + 0.0005 * rough(at_rest, 0.009, 9.0))
        rows.append(arm.lift(at_rest, high + soft - 0.0010 * deep * (1 - wave) * (1 + 0.35 * rough(at_rest, 0.013, 2.0))))
        uv.append(np.stack([np.r_[0, np.cumsum(around)], np.full(n + 1, far)], 1))
        shade.append(np.r_[1 - 0.42 * deep * (1 - wave), 1 - 0.42 * deep * (1 - wave[0])])
    g = lib.strip(np.array(rows), closed=True, uv=np.array(uv), mat="C_DriverKnit").tint(np.concatenate(shade)[:, None] * np.ones(3)).aged(0.4, 0.5)
    middle = np.array([r.mean(0) for r in rows])
    centre = middle[np.repeat(np.arange(len(rows)), n + 1)]
    f = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
    body = g.T.min(1) >= 4 * (n + 1)
    return g if ((f * (g.P[g.T[:, 0]] - centre[g.T[:, 0]])).sum(1)[body]).sum() > 0 else g.flip()


def pleats(angle, t, seed):
    """What gathering the sleeve into the cuff does to it, metres outwards: narrow pleats at the seam that run together into fewer, broader ones further up. angle round the arm, t metres
    from the seam."""
    circle = np.stack([np.cos(angle), np.sin(angle), np.zeros(len(angle))], 1)
    out = np.zeros(len(angle))
    for count, high, far, slip in ((17, 0.0012, 0.007, 1.1), (9, 0.0024, 0.016, 1.3), (5, 0.0026, 0.036, 1.2)):
        phase = count * angle + slip * rough(circle, 0.45, seed + count) + 9.0 * t / far * 0.05 * rough(circle, 0.3, seed + 2 * count)
        strength = 0.65 + 0.75 * rough(circle, 0.35, seed + 3 * count)
        x = np.maximum(t, 0) / far
        out += high * strength * x * np.exp(1 - x) * (np.abs(np.cos(phase / 2)) - 0.64) * 1.6
    return out


def drags(angle, up, seed):
    """The folds a forearm's sleeve has from being worn, metres outwards: they run round the arm, a little aslant, some across the others, no two as deep. up: metres from the cuff's seam."""
    out = np.zeros(len(angle))
    # Broad pads with sharp creases between them, and lower ridges that cross them.
    for across, along, slant, high in ((0.036, 0.095, 5.5, -0.0054), (0.022, 0.065, -8.0, 0.0028)):
        a = angle + slant * up
        p = np.stack([np.cos(a) * 0.045 / along, np.sin(a) * 0.045 / along, up / across], 1)
        out += high * np.clip(0.95 + 1.6 * rough(p, 1.8, seed + 7), 0.30, 1.75) * (crease(rough(p, 1.0, seed + 100 * along), 0.36) - 0.28)
    return out * np.clip(up / 0.022, 0, 1)


def settled(P, F, free, name):
    """Cloth without splinters and tears. Where it was crumpled together, at a bent elbow, faces stand across the cloth round them, and folds laid over it drive them further out; near the
    cuff it lies folded over itself, and pressed flat that looks torn. There it is drawn even with what lies beside it, until no face stands so. free: the points that may move."""
    first = 0
    way = d.normals_of(d.smoothed(P, F, 25, 0.5), F)                      # which way the arm's outside is there, whatever the cloth does
    for k in range(16):
        n = np.cross(P[F[:, 2]] - P[F[:, 0]], P[F[:, 3]] - P[F[:, 1]])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        least = np.ones(len(P))
        np.minimum.at(least, F.ravel(), (n[:, None] * d.normals_of(P, F)[F]).sum(2).ravel())
        np.minimum.at(least, F.ravel(), ((n[:, None] * way[F]).sum(2) + 0.2).ravel())
        across = ((least < 0.5) & free).astype(float)
        first = first or int(across.sum())
        if not across.any():
            break
        for _ in range(3):
            np.maximum.at(across, F.ravel(), np.repeat(0.75 * across[F].max(1), 4))
        P = P + (d.smoothed(P, F, 4, 0.5) - P) * across[:, None]
    log(f"{name}: {first} points where the cloth stood across, {int(((least < 0.5) & free).sum())} left after {k} rounds")
    return P


def sleeve(figure, overall, worn, look, at, arm, s, sign):
    """One sleeve of the simulated overall, divided once more, cut shorter and gathered into the cuff, with its stripe: its parts, its points and their shares of the bones."""
    left = overall.rest[:, 0] < 0
    side = left if s == "L" else ~left
    mine = d.is_sleeve(overall) & side[overall.F].all(1)
    used, t = np.unique(overall.F[mine], return_inverse=True)
    net = d.Refined(t.reshape(-1, 4), len(used), 1)
    names = list(overall.share)
    share = net.apply(np.stack([overall.share[k][used] for k in names], 1), linear=True)
    rest, P, F = net.apply(overall.rest[used]), net.apply(worn[used]), net.faces
    # The cloth's points slide up along the arm until its end lies at the seam: a shorter sleeve, no other folds.
    far = -(rest - arm.wrist) @ arm.along
    angle0 = np.arctan2((rest - arm.wrist) @ arm.v, (rest - arm.wrist) @ arm.u)
    loops, _ = d.loops_of(F)
    end = min(loops, key=lambda l: np.linalg.norm(rest[l].mean(0) - arm.wrist))
    order = np.argsort(angle0[end])
    last = np.interp(angle0, angle0[end][order], far[end][order], period=2 * np.pi)
    share_of = np.clip((FREE - far) / np.maximum(FREE - last, 1e-6), 0, 1)
    now = np.where(far < FREE, FREE - share_of * (FREE - SEAM), far)
    moved = far < FREE
    pattern = d.Pattern(Net(rest, F), P)
    c, w = pattern.stick(rest[moved] - arm.along * (now - far)[moved][:, None])
    pick = lambda values: np.einsum("ij,ijk->ik", w, values[c])
    rest1, P1, share1 = rest.copy(), P.copy(), share.copy()
    rest1[moved], P1[moved], share1[moved] = pick(rest), pick(P), pick(share)
    # Gathered into the cuff: at the seam as narrow as it is, a hand's breadth further up as the cloth lay.
    hand, elbow = at[f"wrist.{s}"], at[f"lowerarm01.{s}"]
    fore = unit(hand - elbow)
    u = unit(arm.u - fore * (arm.u @ fore))
    thumb = arm.lift(arm.ring(-SEAM, 4)[:1], 0.0)[0] - hand
    u = unit(thumb - fore * (thumb @ fore))
    v = np.cross(fore, u)
    r = P1 - hand
    x, y = r @ u, r @ v
    radius, angle = np.hypot(x, y), np.arctan2(y, x)
    rings, high = [], 0.020
    for k in range(6):
        skin = arm.lift(arm.ring(-(SEAM + k * high), 72), 0.0) - hand
        a, b = np.arctan2(skin @ v, skin @ u), np.hypot(skin @ u, skin @ v)
        order = np.argsort(a)
        rings.append(np.interp(np.linspace(-np.pi, np.pi, 73), a[order], b[order], period=2 * np.pi))
    rings = np.array(rings)
    up = now - SEAM
    row, column = np.clip(up / high, 0, 4.999), np.clip((angle + np.pi) / (2 * np.pi) * 72, 0, 71.999)
    i, j = row.astype(int), column.astype(int)
    row, column = row - i, column - j
    flesh = (rings[i, j] * (1 - column) + rings[i, j + 1] * column) * (1 - row) + (rings[i + 1, j] * (1 - column) + rings[i + 1, j + 1] * column) * row
    # Cut to end in a cuff: a finger's room over the forearm, less and less of it towards the wrist; the simulated folds lie down to that, those of a worn sleeve stand on it.
    near = up < 0.185
    room = 0.0034 + 0.0100 * (1 - np.exp(-np.maximum(up, 0) / 0.028)) + 0.040 * np.clip(up, 0, 0.16)
    wide = flesh + room * np.tanh(np.maximum(radius - flesh, 0.0035) / room)
    wide = np.where(up < 0.0008, flesh + 0.0022, wide)                    # the edge goes into the knit
    seed = 3.7 if s == "L" else 11.3
    wide = wide + pleats(angle, up, seed) + drags(angle, up, seed)
    fade = np.clip((0.185 - up) / 0.075, 0, 1)
    fade = fade * fade * (3 - 2 * fade)
    wide = radius + (wide - radius) * fade
    P2 = P1.copy()
    P2[near] += ((u * np.cos(angle)[:, None] + v * np.sin(angle)[:, None]) * (wide - radius)[:, None])[near]
    # Nor does it lie bunched up over the cuff, as where a driver sits close to the wheel: towards the seam every thread comes to its own place along the arm.
    slid = -(SEAM + up) - r @ fore
    even = np.clip((0.145 - up) / 0.105, 0, 1)
    P2 += fore * (slid * even * even * (3 - 2 * even))[:, None]
    log(f"sleeve {s}: at the seam the cloth lay {1000 * slid[up < 0.01].min():.0f} to {1000 * slid[up < 0.01].max():.0f} mm off its place along the arm")
    P2 = settled(P2, F, up > 0.02, f"sleeve {s} as it was simulated")
    # From the elbow up the simulated cloth goes on, which knows a sleeve's great folds only: the same creases over it, not as deep, and none at the armhole.
    N = d.normals_of(P2, F)
    root = tree_over(rest1[max(loops, key=lambda l: np.linalg.norm(rest[l].mean(0) - arm.wrist))])
    below = np.array([root.find(p)[2] for p in rest1])                    # metres from the armhole
    joint = figure.head(f"lowerarm01.{s}")
    bone = unit(joint - figure.head(f"upperarm01.{s}"))
    side = unit(arm.u - bone * (arm.u @ bone))
    above, q = -(rest1 - joint) @ bone, rest1 - arm.wrist
    on_upper = np.clip(0.5 + above / 0.05, 0, 1)
    folds = drags(np.arctan2(q @ arm.v, q @ arm.u), up, seed + 17) * (1 - on_upper) + drags(np.arctan2((rest1 - joint) @ np.cross(bone, side), (rest1 - joint) @ side), above + 0.5, seed + 31) * on_upper
    P2 += N * (0.62 * folds * (1 - np.where(near, fade, 0)) * np.clip((below - 0.03) / 0.06, 0, 1))[:, None]
    # Small unevenness everywhere: the cloth of a sleeve that is worn is never smooth between its folds.
    N = d.normals_of(P2, F)
    small = 0.00055 * rough(rest1 * (1.0, 1.0, 1.0), 0.016, seed) + 0.00030 * rough(rest1, 0.007, seed + 5)
    P2 += N * (small * np.clip(up / 0.006, 0, 1) * np.clip((0.40 - far) / 0.10, 0.25, 1))[:, None]
    P2 = settled(P2, F, up > 0.02, f"sleeve {s} with its folds")

    half = Net(rest1, F)
    half.share = {k: share1[:, i] for i, k in enumerate(names)}
    # The creases of cloth that has been worn and washed stay dark, its folds' backs are rubbed pale: what still shows them where the light is even.
    stands = ((P2 - d.smoothed(P2, F, 14, 0.5)) * d.normals_of(P2, F)).sum(1)
    shade = (1 + np.where(stands < 0, 0.36, 0.12) * np.clip(stands / 0.0010, -1, 1)) / 1.12
    whole = d.patterned(figure, half, P2, (1, 1, 1))
    tree = tree_over(P2)
    parts = [whole.tint(shade[[tree.find(p)[1] for p in whole.P]])]
    on = d.Pattern(half, P2)
    parts.append(on.band(d.stripe(figure, on, s, sign), 0.026, 0.0010, "C_DriverBand", 8, step=0.003))
    W = np.zeros((len(rest1), len(BONES)))
    for i, stem in enumerate(names):
        W[:, bone_of(f"{stem}.{s}")] += share1[:, i]
    W /= np.maximum(W.sum(1), 1e-9)[:, None]
    # Where it is sewn to the cuff it goes with what the cuff goes with, the skin below; further up with its own shares.
    held = np.clip((0.115 - up) / 0.080, 0, 1)
    skin, mine = tree_over(arm.P), held > 0
    W[mine] += (arm.W[[skin.find(p)[1] for p in P2[mine]]] - W[mine]) * held[mine][:, None]
    # At the armhole it stays with the trunk, which stands still: a hand's breadth further down it goes all the way with the arm.
    k = np.clip(below / 0.085, 0, 1)
    W *= (k * k * (3 - 2 * k))[:, None]
    W[:, 0] += 1 - W.sum(1)
    return parts, P2, W


def give_bones(path, at, clouds, knob=None):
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
    if knob is not None:
        # As text: the engine's importer complains of a list here.
        doc["asset"].setdefault("extras", {})["knob"] = ",".join(f"{v:.4f}" for v in lib.to_gltf(np.array(knob, float)))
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
    # The seams round the armholes, as far as they lie on the sleeves, as the figure has them.
    whole = d.Pattern(overall, worn)
    parts = d.parted(overall, worn, d.armhole_seam(figure, whole, "L", -1.0) + d.armhole_seam(figure, whole, "R", 1.0))[1]
    cloth, knit, hands = [], [], []
    for s, sign in (("L", -1.0), ("R", 1.0)):
        arm = Forearm(figure, posed, weights, s, sign)
        g, P, w = sleeve(figure, overall, worn, look, at, arm, s, sign)
        parts += g
        cloth.append((P, w))
        parts.append(cuff(arm))
        knit.append((arm.P, arm.W))
        g, P, w = glove(figure, posed, weights, s, sign)
        parts += g
        hands.append((P, w))
    both = lambda pairs: tuple(np.vstack(x) for x in zip(*pairs))
    cloth, knit, hands = both(cloth), both(knit), both(hands)
    clouds = {"C_DriverSuit": cloth, "C_DriverBand": cloth, "C_DriverKnit": knit, "C_DriverGlove": hands, "C_DriverThread": hands, "C_DriverStud": hands}
    done = d.Finish(car, rim=True)
    done.key = f"arms_{key}"
    done.material("C_DriverSuit", "lining_cloth", look["suit"], fuzz=0.35, bump=1.6)
    done.material("C_DriverBand", "lining_cloth", look["band"], fuzz=0.35)
    done.material("C_DriverKnit", "lining_cloth", np.maximum(np.asarray(look["suit"]) * 0.8, 0.030), fuzz=0.5)
    done.material("C_DriverGlove", "leather_seat", look["leather"], rough=1.0, bump=2.0, specular=0.40)
    done.material("C_DriverThread", "thread", look["thread"])
    done.material("C_DriverStud", "metal_satin", 0.30)
    for g in parts:
        done.add("Arms", g, size=0.05, angle=100.0)
    made = done.finish(windows=1.0, floor=0.12, samples=6, check=False, to=d.OUT)
    path = os.path.join(d.OUT, f"arms_{key}.glb")
    os.remove(path[:-4] + ".json")
    places = {"Arms_Root": np.zeros(3)}
    for s in "LR":
        places.update({f"UpperArm_{s}": at[f"upperarm01.{s}"], f"ForeArm_{s}": at[f"lowerarm01.{s}"], f"ForeTwist_{s}": at[f"lowerarm01.{s}"], f"Hand_{s}": at[f"wrist.{s}"]})
    give_bones(path, places, clouds, KNOBS.get(key))
    log(key, f"arms: {sum(len(m['T']) for m in made.values())} triangles, {os.path.getsize(path) / 1e6:.1f} MB;", json.dumps({n: np.round(p, 3).tolist() for n, p in places.items() if n != "Arms_Root"}))


if __name__ == "__main__":
    for name in [a for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) if not a.startswith("--")]:
        make(name)
