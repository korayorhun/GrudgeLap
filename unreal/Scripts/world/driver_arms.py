"""The arms of the driver at the wheel (driver.py) with bones in them: Import/Cars/driver/arms_<key>.glb, a skinned mesh in the car's frame, posed as the figure sits, the wheel straight.
The game turns the hands with the rim and lets the elbows follow (GlpArms.cpp), from the driver's seat and from outside; cars.py lays the mesh into the level.

Usage: python driver_arms.py <key...>    one file per car (starts Blender, whose path stands in GLP_BLENDER)
       blender --background --python driver_arms.py -- <key...>

What is here and not in driver.py: from the seat the gloves are half a metre away and fill a seventh of the picture's width each. They are the figure's own hands, divided once more, in
leather cut like a real glove's (glove()): two halves sewn along the hand's outline, three lines of stitches on the back, air holes, a strap at the wrist. Above it a knitted cuff
(cuff()) into which the sleeve is gathered (sleeve()). The overall the figure wears was simulated for the look from outside, on threads 18 mm apart; half a metre from the eye it was modelling
clay with broad soft dents. The sleeve is therefore cut and simulated once more by itself, for every car and side (cloth()): threads 3 mm apart, longer and wider than the arm, on an arm that is
nearly straight at first and bends to the wheel. That is what makes a worn sleeve's folds. At the armhole it hangs on the figure's overall, whose trunk goes on there.

The bones lie flat under one root at the car's origin: UpperArm at the shoulder joint, ForeArm and ForeTwist both at the elbow (the forearm's turn about itself is shared out along
it), Hand at the wrist; _L and _R. From the Hand go the fingers, three joints each (Finger11 is the thumb's root, Finger53 the little finger's tip): made closed round the rim, opened by
the game while a hand lets go. Their places in the rest pose are all the game needs to know of the arm."""
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

# The sleeve's cloth in SI units: two layers of Nomex and a lining. bend: its stiffness (N m), which with the weight sets how wide the folds are; crease: the curvature (1/m) past which it resists no
# more, so that folds get edges with flat cloth between them; gap: how near its middle comes to itself, over: to the skin (mm). worn: the folds it remembers from being worn, their height and
# width; pleats: their height at the cuff (mm).
CLOTH = {"weight": 0.5, "stretch": 2e4, "shear": 250.0, "bend": 2e-5, "crease": 65.0, "gap": 4.2, "over": 1.5, "rub": 0.5, "rub_self": 0.25, "worn": 5.0, "wide": 27.0, "pleats": 3.0, "steps": 40, "still": 30}


def small_steps():
    """One picture's time (1/25 s) of the cloth, in small steps, each limit put right once a step (Macklin 2019: small steps instead of many rounds)."""
    from numba import njit

    @njit(fastmath=True, cache=True)
    def run(X, V, W, E, L0, L1, soft, T, share, stiff, yields, memory, up, pairs, gap, Q0, Q1, N, near, H0, H1, steps, dt, drag, rub, rub_self, over):
        n = len(X)
        P = np.empty_like(X)
        for step in range(steps):
            t, keep = (step + 1) / steps, np.exp(-drag * dt)
            for i in range(n):
                P[i] = X[i]
                if W[i] == 0.0:
                    X[i] = H0[i] + (H1[i] - H0[i]) * t
                    continue
                V[i, 2] -= 9.81 * dt
                k = keep * min(1.0, 1.2 / max(np.sqrt(V[i, 0] ** 2 + V[i, 1] ** 2 + V[i, 2] ** 2), 1e-9))
                for c in range(3):
                    V[i, c] *= k
                    X[i, c] += V[i, c] * dt
            # Threads keep their length; across them (the diagonals) cloth gives.
            for e in range(len(E)):
                a, b = E[e]
                w = W[a] + W[b]
                if w == 0.0:
                    continue
                x, y, z = X[a, 0] - X[b, 0], X[a, 1] - X[b, 1], X[a, 2] - X[b, 2]
                l = np.sqrt(x * x + y * y + z * z) + 1e-12
                s = (l - L0[e] - (L1[e] - L0[e]) * t) / (l * (w + soft[e] / (dt * dt)))
                X[a, 0] -= W[a] * s * x; X[a, 1] -= W[a] * s * y; X[a, 2] -= W[a] * s * z
                X[b, 0] += W[b] * s * x; X[b, 1] += W[b] * s * y; X[b, 2] += W[b] * s * z
            # Bending: how far a point stands off the line between its neighbours, against how far it did in the folds the cloth remembers.
            for e in range(len(T)):
                a, b, c = T[e]
                p, r = share[e, 0], share[e, 1]
                w = W[a] * p * p + W[b] + W[c] * r * r
                if w == 0.0:
                    continue
                x, y, z = p * X[a, 0] + r * X[c, 0] - X[b, 0], p * X[a, 1] + r * X[c, 1] - X[b, 1], p * X[a, 2] + r * X[c, 2] - X[b, 2]
                u0, u1, u2 = X[c, 0] - X[a, 0], X[c, 1] - X[a, 1], X[c, 2] - X[a, 2]
                k = (x * u0 + y * u1 + z * u2) / (u0 * u0 + u1 * u1 + u2 * u2 + 1e-12)
                x -= k * u0 + memory[e] * up[b, 0]; y -= k * u1 + memory[e] * up[b, 1]; z -= k * u2 + memory[e] * up[b, 2]
                off = np.sqrt(x * x + y * y + z * z)
                s = 1.0 / (w + stiff[e] / (dt * dt))
                if off > yields[e]:
                    s *= yields[e] / off
                X[a, 0] -= W[a] * p * s * x; X[a, 1] -= W[a] * p * s * y; X[a, 2] -= W[a] * p * s * z
                X[c, 0] -= W[c] * r * s * x; X[c, 1] -= W[c] * r * s * y; X[c, 2] -= W[c] * r * s * z
                X[b, 0] += W[b] * s * x; X[b, 1] += W[b] * s * y; X[b, 2] += W[b] * s * z
            # Cloth on cloth: pushed apart, and it rubs.
            for q in range(len(pairs)):
                a, b = pairs[q]
                w = W[a] + W[b]
                x, y, z = X[a, 0] - X[b, 0], X[a, 1] - X[b, 1], X[a, 2] - X[b, 2]
                l = np.sqrt(x * x + y * y + z * z) + 1e-12
                if l >= gap or w == 0.0:
                    continue
                x /= l; y /= l; z /= l
                s = min(gap - l, 0.0004) / w
                X[a, 0] += W[a] * s * x; X[a, 1] += W[a] * s * y; X[a, 2] += W[a] * s * z
                X[b, 0] -= W[b] * s * x; X[b, 1] -= W[b] * s * y; X[b, 2] -= W[b] * s * z
                d0, d1, d2 = X[a, 0] - P[a, 0] - X[b, 0] + P[b, 0], X[a, 1] - P[a, 1] - X[b, 1] + P[b, 1], X[a, 2] - P[a, 2] - X[b, 2] + P[b, 2]
                k, s = d0 * x + d1 * y + d2 * z, rub_self / w
                d0 -= k * x; d1 -= k * y; d2 -= k * z
                X[a, 0] -= W[a] * s * d0; X[a, 1] -= W[a] * s * d1; X[a, 2] -= W[a] * s * d2
                X[b, 0] += W[b] * s * d0; X[b, 1] += W[b] * s * d1; X[b, 2] += W[b] * s * d2
            # The arm in it: out of the skin, and it goes with the skin as far as it is pressed on it.
            for i in range(n):
                if W[i] == 0.0 or not near[i]:
                    continue
                deep = over
                for c in range(3):
                    deep -= (X[i, c] - Q0[i, c] - (Q1[i, c] - Q0[i, c]) * t) * N[i, c]
                if deep <= 0.0:
                    continue
                k = l = 0.0
                d = np.empty(3)
                for c in range(3):
                    X[i, c] += N[i, c] * min(deep, 0.0012)
                    d[c] = X[i, c] - P[i, c] - (Q1[i, c] - Q0[i, c]) / steps
                    k += d[c] * N[i, c]
                for c in range(3):
                    d[c] -= k * N[i, c]
                    l += d[c] * d[c]
                s = min(1.0, rub * deep / (np.sqrt(l) + 1e-12))
                for c in range(3):
                    X[i, c] -= d[c] * s
            for i in range(n):
                for c in range(3):
                    V[i, c] = (X[i, c] - P[i, c]) / dt
    return run


def cloth(given, made):
    """A sleeve on an arm that bends: the file `given` has its net (n rings of m points), its cut, and the arm's skin in some poses with the way through them; `made` gets the points where they come to
    rest. In Python by itself (numba, scipy), which Blender's own does not have."""
    from scipy.spatial import cKDTree
    z = np.load(given)
    o = {**CLOTH, **json.loads(str(z["cloth"]))}
    n, m, F, R, X, seed = int(z["n"]), int(z["m"]), z["F"], z["cut"], z["first"].copy(), int(z["seed"])
    body, skin_n, live, held, ways = z["body"], z["body_n"], z["live"], z["held"], z["ways"]
    i, j = (a.ravel() for a in np.meshgrid(np.arange(n), np.arange(m), indexing="ij"))
    at = lambda a, b: a * m + b % m
    round_, down = np.stack([at(i, j), at(i, j + 1)], 1), np.stack([at(i, j), at(i + 1, j)], 1)[i < n - 1]
    slant = np.vstack([np.stack([at(i, j), at(i + 1, j + 1)], 1)[i < n - 1], np.stack([at(i, j + 1), at(i + 1, j)], 1)[i < n - 1]])
    # Every other thread first, then those between them: served from one end to the other, the cloth would creep.
    E = np.vstack([round_[np.argsort(j % 2, kind="stable")], down[np.argsort(down[:, 0] // m % 2, kind="stable")], slant[np.argsort(slant[:, 0] % m % 2, kind="stable")]])
    long = lambda A, e: np.linalg.norm(A[e[:, 0]] - A[e[:, 1]], axis=1)
    L0, L1 = long(X, E), long(R, E)
    grid = R.reshape(n, m, 3)
    tall, broad = np.linalg.norm(np.diff(grid, axis=0), axis=2), np.linalg.norm(np.roll(grid, -1, 1) - grid, axis=2)
    patch = ((np.vstack([tall[:1], tall]) + np.vstack([tall, tall[-1:]])) / 2 * (broad + np.roll(broad, 1, 1)) / 2).ravel()
    W = np.where(z["pinned"], 0.0, 1 / (o["weight"] * patch))
    soft = np.where(np.arange(len(E)) < len(round_) + len(down), 1 / o["stretch"], 1 / o["shear"])
    rows = [np.stack([at(i, j), at(i, j + 1), at(i, j + 2)], 1), np.stack([at(i, j), at(i + 1, j), at(i + 2, j)], 1)[i < n - 2]]
    T = np.vstack([rows[0][np.argsort(j % 3, kind="stable")], rows[1][np.argsort(rows[1][:, 0] // m % 3, kind="stable")]])
    a, b = long(R, T[:, :2]), long(R, T[:, 1:])
    share = np.stack([b, a], 1) / (a + b)[:, None]
    stiff, yields = (a * b) ** 2 / (4 * o["bend"] * patch[T[:, 1]]), o["crease"] * a * b / 2
    # What the cloth remembers: folds round the arm, a little aslant, strong here and none there, and narrow pleats at the cuff, as heights over the flat cloth. How they lie in the end the threads
    # and the arm decide.
    rng = np.random.default_rng(seed)
    along, angle = np.repeat(np.r_[0, np.cumsum(tall.mean(1))], m), np.tile(np.arange(m) * 2 * np.pi / m, n)
    def waves(low, high, turns, count):
        return sum(np.cos(2 * np.pi * along / rng.uniform(low, high) + rng.integers(-turns, turns + 1) * angle + rng.uniform(0, 6.283)) for _ in range(count)) / np.sqrt(count / 2)
    end, wide = along[-1] - along, o["wide"] / 1000
    worn = waves(0.75 * wide, 1.35 * wide, 2, 7) * np.clip(0.55 + 0.55 * waves(0.10, 0.22, 2, 5), 0, 1.3) * np.clip((along - 0.06) / 0.05, 0, 1) * np.clip(end / 0.03, 0, 1)
    pleats = np.cos(15 * angle + 1.6 * np.sin(2 * angle + seed) + 1.1 * np.sin(3 * angle + 4)) * (0.7 + 0.5 * np.sin(2 * angle + 2.0 + seed) * np.sin(5 * angle)) * np.clip(end / 0.006, 0, 1) * np.exp(-end / 0.028)
    rise = (o["worn"] * worn + o["pleats"] * pleats) / 1000
    memory = share[:, 0] * rise[T[:, 0]] + share[:, 1] * rise[T[:, 2]] - rise[T[:, 1]]
    run, V, gap, grow = small_steps(), np.zeros_like(X), o["gap"] / 1000, 18
    pose = lambda A, w: A[int(w)] if w == int(w) else A[int(w)] * (1 - w + int(w)) + A[int(w) + 1] * (w - int(w))
    total, was, sizes = grow + len(ways) + o["still"], 0.0, (np.median(tall), np.median(broad))
    for f in range(total):
        # First the cloth grows to its cut on the arm that is held out, then the arm bends, then all comes to rest.
        now = 0.0 if f < grow else float(ways[min(f - grow, len(ways) - 1)])
        B0, B1, BN, ok = pose(body, was), pose(body, now), pose(skin_n, now), live[int(round(now))]
        far, which = cKDTree(B1[ok]).query(X, k=3, distance_upper_bound=0.05)
        near = np.isfinite(far).all(1)
        k = np.where(near[:, None], 1 / (np.where(near[:, None], far, 1.0) + 1e-4), 0.0)
        k, which = k / np.maximum(k.sum(1), 1e-9)[:, None], np.where(near[:, None], which, 0)
        Q0, Q1, N = ((A[ok][which] * k[:, :, None]).sum(1) for A in (B0, B1, BN))
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        pairs = cKDTree(X).query_pairs(1.35 * gap, output_type="ndarray")
        a, b = pairs[:, 0], pairs[:, 1]
        beside = np.abs(a % m - b % m)
        pairs = pairs[np.hypot((a // m - b // m) * sizes[0], np.minimum(beside, m - beside) * sizes[1]) > 1.8 * gap]
        c = np.cross(X[F[:, 2]] - X[F[:, 0]], X[F[:, 3]] - X[F[:, 1]])
        up = np.stack([np.bincount(F.ravel(), np.repeat(c[:, k], 4), len(X)) for k in range(3)], 1)
        up /= np.maximum(np.linalg.norm(up, axis=1), 1e-12)[:, None]
        g0, g1 = min(f / grow, 1.0), min((f + 1) / grow, 1.0)
        run(X, V, W, E, L0 + (L1 - L0) * g0, L0 + (L1 - L0) * g1, soft, T, share, stiff, yields, memory * g1, up, pairs, gap, Q0, Q1, N, near, pose(held, was), pose(held, now), o["steps"], 0.04 / o["steps"],
            2.0 if f < total - o["still"] else 8.0, o["rub"], o["rub_self"], o["over"] / 1000)
        was = now
    l = long(X, E)[: len(round_) + len(down)] / L1[: len(round_) + len(down)]
    v = 40 * np.linalg.norm(V, axis=1)
    np.savez(made, P=X, along=along, angle=angle, said=f"{n} x {m} points, {total} frames; at rest 99 of 100 move less than {np.percentile(v, 99):.1f} mm a frame, 98 of 100 threads at {np.percentile(l, 1):.2f} to {np.percentile(l, 99):.2f} of their length")


if __name__ == "__main__" and "bpy" not in sys.modules:
    if sys.argv[1:2] == ["--cloth"]:
        cloth(*sys.argv[2:4])
        sys.exit(0)
    blender = os.environ.get("GLP_BLENDER") or sys.exit("GLP_BLENDER: Blender's path is not set")
    for key in [a for a in sys.argv[1:] if not a.startswith("--")]:
        subprocess.run([blender, "--background", "--factory-startup", "--python", os.path.abspath(__file__), "--", key], check=True)
    sys.exit(0)

sys.path.insert(0, HERE)
import driver as d  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector, noise  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402
from driver import Geo, lib, load, log, unit, unit_rows  # noqa: E402
from prepare_car_model import save  # noqa: E402

# The gear lever's knob in the car's frame (Blender's axes, metres), where the right hand goes when the gear is changed; the cars with paddles have none.
KNOBS = {"flat12": (-0.09, 0.46, -0.045), "hothatch": (0.0, -0.03, 0.059), "five": (0.01, 0.05, 0.104), "turbohatch": (0.0, 0.13, 0.021), "estate": (0.0, 0.20, 0.040), "fleet": (0.0, 0.09, -0.078),
         "brz": (0.0, 0.18, 0.010), "clio": (0.005, 0.10, 0.092)}
BONES = ["Arms_Root"] + [f"{name}_{s}" for s in "LR" for name in ("UpperArm", "ForeArm", "ForeTwist", "Hand")]
BONES += [f"Finger{i}{j}_{s}" for s in "LR" for i in (1, 2, 3, 4, 5) for j in (1, 2, 3)]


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


def parent_of(bone):
    """The bone another one hangs from: a finger's joint from the one before it, the first from the hand; all others from the root."""
    if not bone.startswith("Finger"):
        return BONES[0]
    return f"Hand{bone[-2:]}" if bone[7] == "1" else f"{bone[:7]}{int(bone[7]) - 1}{bone[-2:]}"


def bone_of(name):
    """The bone of ours that carries a bone of MakeHuman's rig ('lowerarm02.L'), as an index into BONES."""
    stem, _, s = name.partition(".")
    if stem in ("upperarm01", "upperarm02"):
        return BONES.index(f"UpperArm_{s}")
    if stem == "lowerarm01":
        return BONES.index(f"ForeArm_{s}")
    if stem == "lowerarm02":
        return BONES.index(f"ForeTwist_{s}")
    if stem.startswith("finger"):
        return BONES.index(f"Finger{stem[6]}{stem[8]}_{s}")
    if stem.startswith(("wrist", "metacarpal")):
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

    # Cut like a real one: a half for the back, a half for the palm, sewn together along the hand's outline. But for the web between thumb and index finger, which is one piece of leather: with a thread
    # round it, it was the mouth of an empty pocket.
    once = first.count
    webbed = np.linalg.norm(q - web, axis=1)
    turned = d.smoothed(N0[:once], F1, 12, 0.5) @ out
    half = turned[F1].mean(1) > 0.05
    border, runs = outline(F1, half)
    # The seam draws the leather into little puckers, one every second or third stitch.
    drawn = [lib.evenly(rest[np.array(run)], 0.0008) for run in runs]
    tree, far = tree_over(np.vstack(drawn)), np.concatenate([np.arange(len(l)) * 0.0008 for l in drawn])
    found = [tree.find(p)[1:] for p in rest]
    beside, run_ = np.array([f[1] for f in found]), far[[f[0] for f in found]]
    rise -= 0.00042 * np.exp(-beside / 0.0042) * np.abs(np.sin(np.pi * run_ / 0.0078 + 1.8 * rough(q, 0.014, 23.0))) ** 2 * (0.5 + 1.2 * np.abs(rough(q, 0.018, 29.0))) \
        * np.clip((webbed - WEB) / 0.006, 0, 1)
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
    # Round every finger, though the last three lie behind the rim while the wheel is straight: in a bend their tips come over it, and without a seam they were three smooth balls.
    shown = (q[:, 0] > STRAP + 0.005) & (webbed[:once] > WEB)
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

# Metres up the arm from the wrist's joint: the middle of the glove's strap, the knitted cuff's edge over the glove, the seam where the sleeve is gathered into it.
STRAP, CUFF, SEAM = 0.000, 0.014, 0.062
WEB = 0.028           # and how far the thread keeps from the middle of the web between thumb and index finger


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


SEAM_AT = 52.0        # degrees from the crook of the elbow to the sleeve's front seam, towards the body
WEAVE = 2.4           # the tile's cloth is a seat's, its threads 1.3 mm wide; an overall's lie so many times closer
SEEN = 42.0           # degrees: a sleeve fills the picture when its hand goes over the top of the wheel, the elbow opened by so much; there it is simulated


class Cut:
    """One sleeve's net: n rings of m points round the arm, from the armhole to the cuff's seam, column 0 along the crook of the elbow, the columns turning towards the elbow's hinge. rest: its places on the
    figure's own overall at rest, from which it has its shares of the bones and where the stripe goes; sheet: the cloth as it is cut, a tube of its own."""

    def __init__(self, figure, overall, worn, s, step=0.0035, m=104):
        shoulder, elbow, wrist = (figure.head(f"{n}.{s}") for n in ("upperarm01", "lowerarm01", "wrist"))
        a, b = unit(elbow - shoulder), unit(wrist - elbow)
        hinge = unit(np.cross(a, b))
        side = overall.rest[:, 0] < 0
        faces = overall.F[d.is_sleeve(overall) & (side if s == "L" else ~side)[overall.F].all(1)]
        used, t = np.unique(faces, return_inverse=True)
        whole = d.Pattern(Net(overall.rest[used], t.reshape(-1, 4)), worn[used])
        loops, _ = d.loops_of(t.reshape(-1, 4))
        hole = whole.rest[max(loops, key=lambda l: np.linalg.norm(whole.rest[l].mean(0) - wrist))]
        start = (hole.mean(0) - elbow) @ a                                    # along the arm the elbow is 0, down the forearm +
        end = np.linalg.norm(wrist - elbow) - SEAM
        # The rings: near together from a hand's breadth above the elbow on, twice as far apart up to the armhole, which nobody sees from the seat.
        fore = 1.24
        rows = np.r_[np.linspace(start, -0.080, max(4, round((-0.080 - start) * 1.16 / (1.8 * step))), endpoint=False), np.linspace(-0.080, end, round((end + 0.080) * fore / step) + 1)]
        angle = np.arange(m) * 2 * np.pi / m
        n = len(rows)
        self.n, self.m, self.rows, self.s = n, m, rows, s
        G = np.full((n, m, 3), np.nan)
        for i, t in enumerate(rows):
            k = np.clip(0.5 + t / 0.12, 0, 1)
            u = np.cross(hinge, unit(a * (1 - k) + b * k))
            for j, w in enumerate(angle):
                hit = whole.tree.ray_cast(Vector(elbow + (a if t < 0 else b) * t), Vector(u * np.cos(w) + hinge * np.sin(w)), 0.2)
                if hit[0] is not None:
                    G[i, j] = hit[0]
            lost = np.isnan(G[i, :, 0])
            if lost.any() and not lost.all():
                G[i, lost] = np.stack([np.interp(angle[lost], angle[~lost], G[i, ~lost, k], period=2 * np.pi) for k in range(3)], 1)
        # The first ring is the armhole's own slanting edge; a hand's breadth further down the rings lie square to the arm.
        turned = np.arctan2((hole - elbow) @ hinge, (hole - elbow) @ np.cross(hinge, a))
        order, last = np.argsort(turned), int(np.searchsorted(rows, start + 0.085))
        ring = np.stack([np.interp(angle, turned[order], hole[order, k], period=2 * np.pi) for k in range(3)], 1)
        for i in range(last):
            G[i] = [np.array(whole.tree.find_nearest(Vector(p))[0]) for p in ring + (G[last] - ring) * i / last] if i else ring
        self.rest = G.reshape(-1, 3)
        i, j = np.meshgrid(np.arange(n - 1), np.arange(m), indexing="ij")
        at = lambda a, b: a * m + b % m
        self.F = np.stack([at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)], -1).reshape(-1, 4)
        faces = np.cross(self.rest[self.F[:, 2]] - self.rest[self.F[:, 0]], self.rest[self.F[:, 3]] - self.rest[self.F[:, 1]])
        if (faces * (self.rest[self.F].mean(1) - np.repeat(G.mean(1)[:-1], m, 0))).sum() < 0:
            self.F = self.F[:, ::-1]
        corners, w = whole.stick(self.rest)
        pick = lambda values: np.einsum("ij,ij...->i...", w, values[used][corners])
        self.share, self.hung = {k: pick(v) for k, v in overall.share.items()}, pick(worn).reshape(n, m, 3)
        # As it is cut: longer than the arm, most of all down the forearm, bent a little at the elbow; a finger's room round the arm, more at the end, which is gathered into the cuff.
        length = lambda A: np.linalg.norm(np.roll(A, -1, 1) - A, axis=2).sum(1)
        room = np.interp(rows, [start, start + 0.10, 0.0, end - 0.05, end], [0.016, 0.012, 0.0105, 0.0095, 0.0125])
        round_ = length(pick(overall.skin0).reshape(n, m, 3)) + 2 * np.pi * room
        k = np.clip((rows - start) / 0.06, 0, 1)
        self.round = length(G) * (1 - k) + round_ * k
        more = np.interp(rows, [-0.02, 0.03, end - 0.09, end - 0.05], [1.14, fore, fore, 1.34])
        along = np.r_[0, np.cumsum(np.diff(rows) * (more[1:] + more[:-1]) / 2)]
        bend = np.cumsum(np.gradient(rows) * np.exp(-((rows / 0.050) ** 2)))
        bend *= math.radians(20.0) / bend[-1]
        middle = np.r_["1,2,0", np.r_[0, np.cumsum(np.diff(along) * np.sin(bend[1:]))], np.zeros(n), np.r_[0, np.cumsum(np.diff(along) * np.cos(bend[1:]))]]
        across = np.stack([np.cos(bend), 0 * bend, -np.sin(bend)], 1)
        self.sheet = (middle[:, None] + (self.round / (2 * np.pi))[:, None, None] * (np.cos(angle)[None, :, None] * across[:, None] + np.sin(angle)[None, :, None] * np.array([0, 1.0, 0]))).reshape(-1, 3)


def bent(figure, R, at, hips, s, degrees):
    """The seated figure with one elbow bent by other degrees: shoulder and hand keep their turn, the wrist comes nearer or goes further on its own line."""
    names = ((f"upperarm01.{s}", f"upperarm02.{s}"), (f"lowerarm01.{s}", f"lowerarm02.{s}"), f"wrist.{s}")
    a, b, c = (figure.head(n) for n in (names[0][0], names[1][0], names[2]))
    first, second = np.linalg.norm(b - a), np.linalg.norm(c - b)
    shoulder, elbow, wrist = at[names[0][0]], at[names[1][0]], at[names[2]]
    way, R = unit(wrist - shoulder), dict(R)
    reach = math.sqrt(first ** 2 + second ** 2 + 2 * first * second * math.cos(math.radians(degrees)))
    elbow, wrist = figure.limb(R, names, shoulder, shoulder + way * reach, elbow - shoulder)
    # The hand's turn shared out along the forearm, as in Figure.sit.
    fore, axis = R[names[1][1]], unit(wrist - elbow)
    q = R[names[2]] @ fore.T
    twist = math.degrees(2 * math.atan2(np.array([q[2, 1] - q[1, 2], q[0, 2] - q[2, 0], q[1, 0] - q[0, 1]]) @ axis, 1 + np.trace(q)))
    R[names[1][0]], R[names[1][1]] = d.turn(axis, twist * 0.30) @ fore, d.turn(axis, twist * 0.75) @ fore
    return figure.place(R, hips)


def on_the_arm(cut, figure, R, full, at, hips, weights, s, sign):
    """What cloth() needs of one sleeve: the arm nearly straight, bent further than it is at the wheel, and opened again (SEEN); where the sleeve's ends are held meanwhile. Also the figure's skin in that
    last pose and how our bones stand there against the wheel's straight ahead."""
    n, m, far, P0 = cut.n, cut.m, cut.rows, cut.rest
    used, faces = figure.under
    of_arm, of_fore = (np.zeros(len(figure.P)) for _ in range(2))
    for stem in ("shoulder01", "upperarm01", "upperarm02", "lowerarm01", "lowerarm02", "wrist"):
        index, w = figure.W[f"{stem}.{s}"]
        np.add.at(of_arm, index, w)
        if stem in ("lowerarm01", "lowerarm02", "wrist"):
            np.add.at(of_fore, index, w)
    own, t = np.unique(faces[(of_arm[used[faces]] > 0.35).all(1)], return_inverse=True)
    net = d.Refined(t.reshape(-1, 4), len(own), 1)
    fore = net.apply(of_fore[used[own]], linear=True)
    skin = net.apply(figure.P[used][own])
    joints = lambda at: [at[f"{k}.{s}"] for k in ("upperarm01", "lowerarm01", "wrist")]
    def off(p, a, b):
        t = (p - a) @ (b - a) / ((b - a) @ (b - a))
        return t, np.linalg.norm(p - a - np.clip(t, 0, 1)[:, None] * (b - a), axis=1)
    a, b, c = (figure.head(f"{k}.{s}") for k in ("upperarm01", "lowerarm01", "wrist"))
    marks = np.linspace(0, 1, 11)
    thick = [np.array([np.median(r[mine & (np.abs(t - x) < 0.08)]) for x in marks]) for (t, r), mine in ((off(skin, a, b), fore < 0.3), (off(skin, b, c), fore > 0.7))]
    a, b, c = joints(at)
    final = math.degrees(math.acos(np.clip(unit(b - a) @ unit(c - b), -1, 1)))
    most, final = max(final + 18.0, 70.0), max(final - SEEN, 12.0)
    angles = np.r_[np.linspace(10.0, most, 16), np.linspace(most, final, 9)[1:]]
    body, skin_n, live, held = [], [], [], []
    for degrees in angles:
        f, p = bent(figure, R, at, hips, s, degrees)
        posed = figure.skin(f, p)
        q = net.apply(posed[used][own])
        N = d.normals_of(q, net.faces)
        body.append(q)
        skin_n.append(N * np.sign((N * (q - q.mean(0))).sum()))
        # In the crook flesh lies on flesh: skin that is inside the other half of the arm holds no cloth.
        a, b, c = joints(p)
        (t1, r1), (t2, r2) = off(q, b, c), off(q, a, b)
        live.append(~(((fore < 0.5) & (t1 > 0.1) & (r1 < np.interp(t1, marks, thick[1]) - 0.001)) | ((fore >= 0.5) & (t2 < 0.9) & (r2 < np.interp(t2, marks, thick[0]) - 0.001))))
        P, total = np.zeros_like(P0), np.zeros(len(P0))
        for stem, w in cut.share.items():
            bone = f"{stem}.{s}" if f"{stem}.{s}" in figure.bones else stem
            if bone in figure.bones:
                P += w[:, None] * ((P0 - figure.head(bone)) @ f[bone].T + p[bone])
                total += w
        P = (P / total[:, None]).reshape(n, m, 3)
        # Its end sewn to the cuff, at equal turns round the arm; at the armhole it hangs on the overall as that is worn.
        arm = Forearm(figure, posed, weights, s, sign)
        ring = arm.lift(arm.ring(-SEAM, 72), 0.0030) - c
        axis = unit(c - b)
        u = unit(ring[0] - axis * (ring[0] @ axis))
        v = np.cross(axis, u)
        turned = np.arctan2(ring @ v, ring @ u)
        order, last = np.argsort(turned), np.unwrap(np.arctan2((P[-1] - c) @ v, (P[-1] - c) @ u))
        even = np.arange(m) * 2 * np.pi / m * np.sign(last[-1] - last[0])
        even = np.mod(np.mean(last - even) + even + np.pi, 2 * np.pi) - np.pi
        ring = c + np.stack([np.interp(even, turned[order], ring[order, k], period=2 * np.pi) for k in range(3)], 1)
        k = np.clip((far - far[-1] + 0.05) / 0.05, 0, 1)
        P += (ring - P[-1])[None] * (k * k * (3 - 2 * k))[:, None, None]
        P[-2] = P[-1] - axis * (far[-1] - far[-2])
        k = np.clip((far - far[0] - 0.01) / 0.10, 0, 1)
        held.append((cut.hung + (P - cut.hung) * (k * k * (3 - 2 * k))[:, None, None]).reshape(-1, 3))
    free = np.ones(n * m, bool)
    free[: 2 * m] = free[-2 * m:] = False
    # Nothing is quite even, or the cloth would not know which way to fold.
    first = held[0] + d.normals_of(held[0], cut.F) * (0.0012 * free * rough(cut.sheet, 0.024, 3.0))[:, None]
    # Three degrees a picture, gently begun and ended.
    path = [angles[0]]
    for goal in (most, final):
        k = np.linspace(0, 1, max(2, int(abs(goal - path[-1]) / 3.0)) + 1)[1:]
        path += list(path[-1] + (goal - path[-1]) * k * k * (3 - 2 * k))
    top, peak = int(np.argmax(angles)), int(np.argmax(path))
    ways = [np.interp(x, angles[:top + 1], np.arange(top + 1)) if i <= peak else np.interp(-x, -angles[top:], np.arange(top, len(angles))) for i, x in enumerate(path)]
    # A rotation and the place of its joint for each of our bones, there and at the wheel; the fingers go with the hand.
    moves = {bone_of(f"{mine}.{s}"): (f[f"{mine}.{s}"] @ full[f"{mine}.{s}"].T, p[f"{joint}.{s}"], at[f"{joint}.{s}"])
             for mine, joint in (("upperarm01", "upperarm01"), ("lowerarm01", "lowerarm01"), ("lowerarm02", "lowerarm01"), ("wrist", "wrist"))}
    given = {"n": n, "m": m, "F": cut.F, "cut": cut.sheet, "first": first, "held": np.array(held), "pinned": ~free, "body": np.array(body), "body_n": np.array(skin_n), "live": np.array(live), "ways": np.array(ways),
             "seed": 3 if s == "L" else 11, "cloth": json.dumps(CLOTH)}
    return given, posed, moves


def blended(W, moves):
    """For points with shares W of the bones, the turn and the shift that take them from the wheel to where the moves have the bones."""
    turn, shift = np.einsum("i,jk->ijk", W[:, 0], np.eye(3)), np.zeros((len(W), 3))
    for i in range(1, len(BONES)):
        if W[:, i].any():
            by, there, here = moves[i if i in moves else bone_of(f"wrist.{BONES[i][-1]}")]
            turn += W[:, i, None, None] * by
            shift += W[:, i, None] * (there - by @ here)
    return turn, shift


def simulated(key, sleeves):
    """The sleeves' points as they come to rest, both sides at once: half a minute each, kept in the work folder until the pose, the cut or the cloth changes."""
    python, waiting, out = shutil.which("python") or "python", [], {}
    for s, given in sleeves.items():
        mark = hashlib.sha1(b"".join(np.asarray(v).astype(np.float32).round(5).tobytes() if np.asarray(v).dtype.kind == "f" else str(np.asarray(v).tolist()).encode() for v in given.values())).hexdigest()[:16]
        made = os.path.join(d.work_folder(), f"{key}_sleeve_{s}_{mark}.npz")
        if not os.path.exists(made):
            np.savez(made + ".in.npz", **given)
            waiting.append((subprocess.Popen([python, os.path.abspath(__file__), "--cloth", made + ".in.npz", made]), made))
        out[s] = made
    for work, made in waiting:
        if work.wait():
            raise RuntimeError(f"the cloth of {made} was not made")
        os.remove(made + ".in.npz")
    out = {s: dict(np.load(made)) for s, made in out.items()}
    for s, z in out.items():
        log(f"{key} sleeve {s}: {z['said']}")
    return out


def sleeve(figure, cut, laid, posed, moves, weights, s, sign):
    """One sleeve as cloth() laid it, divided once more: with its seam down the forearm's inside and two rows of stitches along it; its parts, its points and their shares of the bones. All of it with
    the elbow opened, as it was simulated: its folds get their shade so too; give_bones() brings it to the wheel."""
    n, m = cut.n, cut.m
    net = d.Refined(cut.F, n * m, 1)
    F, P, rest = net.faces, net.apply(d.smoothed(laid["P"], cut.F, 1, 0.25)), net.apply(cut.rest, linear=True)
    along = net.apply(laid["along"], linear=True)
    angle = np.arctan2(*(net.apply(fn(laid["angle"]), linear=True) for fn in (np.sin, np.cos)))
    broad = net.apply(np.repeat(cut.round, m), linear=True) / (2 * np.pi)
    end = along.max() - along
    # The seam: a sleeve is cut of two pieces; the one in front runs down beside the crook of the elbow, on the side that looks at the driver's face.
    turned = np.radians(SEAM_AT) * -sign
    beside = (np.mod(angle - turned + np.pi, 2 * np.pi) - np.pi) * broad
    # Sewn cloth is drawn together: puckers from stitch to stitch along the seam and at the cuff, and nowhere is it quite even.
    N = d.normals_of(P, F)
    q = np.stack([along, beside, 0 * along], 1)
    pucker = np.sin(2 * np.pi * along / 0.0092 + 2.6 * rough(q, 0.020, 3.0)) * (0.45 + 0.9 * np.abs(rough(q, 0.030, 9.0)))
    rise = 0.00060 * pucker * np.exp(-((np.abs(beside) - 0.0052).clip(0) / 0.0062) ** 2) * np.clip(np.abs(beside) / 0.004, 0, 1)
    flat = np.stack([np.cos(angle) * 0.055, np.sin(angle) * 0.055, along], 1)
    rise += 0.00028 * rough(flat, 0.013, 5.0 + sign) + 0.00016 * rough(flat, 0.006, 8.0 + sign)
    P = P + N * (rise * np.clip(end / 0.006, 0, 1) * np.clip(along / 0.05, 0, 1))[:, None]
    # The creases of cloth that has been worn and washed stay dark, its folds' backs are rubbed pale, and no two hands' breadths took the dye alike: what still shows them where the light is even.
    stands = ((P - d.smoothed(P, F, 10, 0.5)) * d.normals_of(P, F)).sum(1)
    shade = (1 + np.where(stands < 0, 0.30, 0.16) * np.clip(stands / 0.0008, -1, 1)) * (1 + 0.10 * rough(flat, 0.034, 2.0) + 0.07 * rough(flat, 0.012, 6.0)) / 1.16
    # Shares of the bones: those of the skin nearest by, evened out. By where the cloth lies, not by where it was cut: what lies on each other in a fold goes the same way.
    used = np.unique(np.array(figure.groups["body"]))
    used = used[(np.abs(posed[used][:, 0] - P[:, 0].mean()) < 0.25) & (weights[used, 1:].sum(1) > 0.01)]
    skin = tree_over(posed[used])
    W = np.zeros((len(P), len(BONES)))
    for i, p in enumerate(P):
        found = skin.find_n(p, 8)
        k = np.array([1 / (f[2] + 0.004) ** 2 for f in found])
        W[i] = (weights[used[[f[1] for f in found]]] * (k / k.sum())[:, None]).sum(0)
    W = d.smoothed(W, F, 30, 0.5)
    W /= W.sum(1)[:, None]
    # Where it is sewn to the cuff it goes with what the cuff goes with, the skin below.
    held = np.clip((0.050 - end) / 0.040, 0, 1)
    arm = Forearm(figure, posed, weights, s, sign)
    skin, mine = tree_over(arm.P), held > 0
    W[mine] += (arm.W[[skin.find(p)[1] for p in P[mine]]] - W[mine]) * held[mine][:, None]
    # At the armhole it stays with the trunk, which stands still: a hand's breadth further down it goes all the way with the arm.
    k = np.clip(along / 0.095, 0, 1)
    W *= (k * k * (3 - 2 * k))[:, None]
    W[:, 0] += 1 - W.sum(1)
    # Round the shoulder it is the figure's own overall, on which it hangs: its trunk goes on there.
    turn, shift = blended(W, moves)
    k = np.clip((along - 0.03) / 0.09, 0, 1)
    P += (np.einsum("ijk,ik->ij", turn, net.apply(cut.hung.reshape(-1, 3))) + shift - P) * (1 - k * k * (3 - 2 * k))[:, None]
    # Fine from a hand's breadth above the elbow on; the rest, behind the seat's view, stays as it was simulated. Where the two meet the fine edge lies on the coarse one.
    fine = np.repeat(cut.rows[:-1] > -0.115, m)
    _, _, edges, back, _, owner = net.steps[0]
    seen = np.zeros((len(edges), 2), int)
    np.add.at(seen, (back, fine[owner].astype(int)), 1)
    meet = np.flatnonzero((seen > 0).all(1))
    P[n * m + len(cut.F) + meet] = P[edges[meet]].mean(1)
    # The cloth lies on it as it was cut: threads along the sleeve, their jump at the seam.
    parts = []
    for faces in (cut.F[~fine], F.reshape(-1, 4, 4)[fine].reshape(-1, 4)):
        corner = np.mod(angle[faces] - turned, 2 * np.pi)
        corner -= np.round((corner - corner[:, :1]) / (2 * np.pi)) * 2 * np.pi
        corner = np.where(corner.mean(1, keepdims=True) < 0, corner + 2 * np.pi, corner)
        uv = np.stack([(corner - np.pi) * broad[faces], along[faces]], -1) * WEAVE
        code = np.round(uv / 1e-5).astype(np.int64)
        _, pick, inverse = np.unique(np.column_stack([faces.ravel(), code.reshape(-1, 2)]), axis=0, return_index=True, return_inverse=True)
        pick, uv = faces.ravel()[pick], uv.reshape(-1, 2)[pick]
        parts.append(d.quad_geo(P[pick], inverse.reshape(faces.shape), "C_DriverSuit", uv).tint(shade[pick]).aged(0.7, 0.8))
    pattern = d.Pattern(Net(rest, F), P)
    # The seam's lap and its stitches. No stripe, which the figure seen from outside wears (driver.py): it runs down the outside of a hanging arm, and with the elbow bent to the wheel that line is the
    # sleeve's outline for the driver's eye. There it stood as a burnt-out white edge of even width, as if the arm were cut out with scissors.
    ring = np.arange(m) * 2 * np.pi / m
    column = np.mod(turned, 2 * np.pi)
    line = np.array([[np.interp(column, ring, row[:, k], period=2 * np.pi) for k in range(3)] for row in cut.rest.reshape(n, m, 3)])[4:]
    lap = pattern.band(line, 0.0100, 0.0008, "C_DriverSuit", 4, (0.96,) * 3, step=0.0028)
    parts.append(lap.like(UV=lap.UV * WEAVE))
    parts += [sewn(pattern, line, 0.0008, away) for away in (0.0030, -0.0030)]
    return parts, P, W


# The cars in whose tall picture (an upright screen, 2560 x 2880) the driver looks past the wheel at the pedals, and so at his own knees and shoes: nobody's feet stood there until 0.98. In the other
# cars they are under the picture's lower edge, and in a wide one in all of them.
LEGS = ("flat12", "estate", "fleet")


def legs(figure, overall, worn, posed):
    """The figure's trousers and shoes as he sits: they hang on the root and stand still. What is seen from outside (driver.py) lies three millimetres under them, or it would lay its shadow over them."""
    suit = d.patterned(figure, overall, worn + d.normals_of(worn, overall.F) * 0.003, (1, 1, 1))
    share = sum((overall.share.get(n, 0) for n in ("upperleg01", "upperleg02", "lowerleg01", "lowerleg02", "foot")), np.zeros(len(overall.rest)))
    mine = np.tile(share[overall.F].mean(1) > 0.5, 2)
    trousers = suit.like(UV=suit.UV * WEAVE, T=suit.T[mine], M=suit.M[mine]).sound().of("C_DriverTrousers").aged(0.6, 0.8)
    shoes = [g.of("C_DriverShoe").aged(0.6, 1.0) for g in d.shoes(figure, posed)]
    points = np.vstack([trousers.P] + [g.P for g in shoes])
    return [trousers] + shoes, (points, np.eye(len(BONES))[np.zeros(len(points), int)], None)


def sewn(pattern, curve, high, away):
    """A row of stitches in the overall's own colour along a line of the cut, `away` metres beside it, on something that lies `high` over the cloth."""
    line = lib.evenly(np.asarray(curve, float), 0.0015)
    c, w = pattern.stick(line)
    n0, on = unit_rows(np.einsum("ij,ijk->ik", w, pattern.N0[c])), np.einsum("ij,ijk->ik", w, pattern.rest[c])
    side = unit_rows(np.cross(n0, unit_rows(np.gradient(on, axis=0))))
    c, w = pattern.stick(on + side * away)
    P, N = np.einsum("ij,ijk->ik", w, pattern.P[c]), unit_rows(np.einsum("ij,ijk->ik", w, pattern.N[c]))
    for _ in range(2):
        P[1:-1] = 0.5 * P[1:-1] + 0.25 * (P[2:] + P[:-2])
    return lib.thread_along(P + N * high, N, 0.0032, 0.0023, 0.00055, 5.0, seed=int(1e5 * abs(away)) % 997, mat="C_DriverSewing")


def give_bones(path, at, clouds, knob=None):
    """The file's one mesh gets bones: four shares a vertex, looked up at the nearest of the points they were worked out for. clouds: {start of a material's name: (points, shares, moves)}; what has
    moves was made in another pose and is brought from there to the wheel."""
    doc, blob = load(path)
    blob = bytearray(blob)
    trees = {name: (tree_over(P), W, moves) for name, (P, W, moves) in clouds.items()}

    def put(data, kind, component, target=None):
        blob.extend(b"\0" * (-len(blob) % 4))
        view = {"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes}
        if target:
            view["target"] = target
        doc["bufferViews"].append(view)
        blob.extend(data.tobytes())
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": component, "count": len(data), "type": kind})
        return len(doc["accessors"]) - 1

    def over(index, values):
        """New numbers in the place of an accessor's old ones."""
        a = doc["accessors"][index]
        start, data = doc["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0), values.astype(np.float32)
        blob[start:start + data.nbytes] = data.tobytes()
        if "min" in a:
            a["min"], a["max"] = data.min(0).tolist(), data.max(0).tolist()

    node = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "Arms")
    for p in doc["meshes"][doc["nodes"][node]["mesh"]]["primitives"]:
        name = doc["materials"][p["material"]]["name"]
        tree, W, moves = next(v for k, v in trees.items() if name.startswith(k))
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
        if moves:
            w = np.zeros_like(w)
            np.add.at(w, (np.arange(len(q))[:, None], best), four)
            turn, shift = blended(w, moves)
            n = lib.from_gltf(d.read_accessor(doc, blob, p["attributes"]["NORMAL"]).astype(float))
            over(p["attributes"]["POSITION"], lib.to_gltf(np.linalg.solve(turn, (q - shift)[:, :, None])[:, :, 0]))
            over(p["attributes"]["NORMAL"], lib.to_gltf(unit_rows(np.einsum("ikj,ik->ij", turn, n))))
        p["attributes"]["JOINTS_0"] = put(best.astype(np.uint8), "VEC4", 5121, 34962)
        p["attributes"]["WEIGHTS_0"] = put(four.astype(np.float32), "VEC4", 5126, 34962)
    first = len(doc["nodes"])
    places = lib.to_gltf(np.array([at[n] for n in BONES], float))
    for n, p in zip(BONES, places):
        hung = [first + i for i, other in enumerate(BONES) if i and parent_of(other) == n]
        doc["nodes"].append({"name": n, **({"translation": (p - places[BONES.index(parent_of(n))]).round(6).tolist()} if n != BONES[0] else {}), **({"children": hung} if hung else {})})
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


class Shaded(d.Finish):
    """The figure's finishing, for arms whose sleeves are made in another pose than their hands: what each half gets of the shade is reckoned with the other half beside it, once in either pose. Folds that
    were shaded closed stood there as dark slats when the elbow opened."""

    def _bake(self, made, *how):
        m = made["Arms"]
        P, N, of, shade = m["P"], m["N"], np.zeros(len(m["P"]), int), np.ones((len(m["P"]), 3))
        of[m["T"].ravel()] = np.repeat(m["M"], 3)
        W, sleeves, moves = np.zeros((len(P), len(BONES))), np.zeros(len(P), bool), {}
        for i, name in enumerate(m["names"]):
            points, shares_, moved = self.clouds[name]
            tree = tree_over(points)
            W[of == i] = shares_[[tree.find(p)[1] for p in P[of == i]]]
            sleeves[of == i] = bool(moved)
            moves.update(moved or {})
        turn, shift = blended(W, moves)
        opened = np.einsum("ijk,ik->ij", turn, P) + shift, unit_rows(np.einsum("ijk,ik->ij", turn, N))
        closed = np.linalg.solve(turn, (P - shift)[:, :, None])[:, :, 0], unit_rows(np.einsum("ikj,ik->ij", turn, N))
        for mine, (P1, N1) in ((sleeves, opened), (~sleeves, closed)):
            m["P"], m["N"] = np.where(mine[:, None], P, P1), np.where(mine[:, None], N, N1)
            super()._bake(made, *how)
            shade[mine] = m["O"][mine]
        m["P"], m["N"], m["O"] = P, N, shade


def make(key):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = d.Car(key)
    figure = d.Figure(d.CARS[key].get("tall", d.TALL))
    want = d.posture(figure, car, {**d.USUAL, **d.CARS[key]})
    R, full, at, hips, notes = d.seated(figure, car, want)
    if max(notes["short L"], notes["short R"]) > 0.003:
        raise SystemExit(f"{key}: the arms are too short for the wheel ({notes['short L']}, {notes['short R']} m), the hands would close beside the rim: lean the figure forward (driver.py, CARS)")
    posed = figure.skin(full, at)
    overall, worn = d.dressed(figure, car, want, R, hips)
    look = d.LOOKS[want.get("look_of", "navy")]
    weights = shares(figure)
    # The seams round the armholes, as far as they lie on the sleeves, as the figure has them.
    whole = d.Pattern(overall, worn)
    parts = d.parted(overall, worn, d.armhole_seam(figure, whole, "L", -1.0) + d.armhole_seam(figure, whole, "R", 1.0))[1]
    suits, knit, hands = [], [], []
    cuts = {s: Cut(figure, overall, worn, s) for s in "LR"}
    ready = {s: on_the_arm(cuts[s], figure, R, full, at, hips, weights, s, sign) for s, sign in (("L", -1.0), ("R", 1.0))}
    laid = simulated(key, {s: given for s, (given, _, _) in ready.items()})
    for s, sign in (("L", -1.0), ("R", 1.0)):
        arm = Forearm(figure, posed, weights, s, sign)
        g, P, w = sleeve(figure, cuts[s], laid[s], *ready[s][1:], weights, s, sign)
        parts += g
        suits.append((P, w))
        parts.append(cuff(arm))
        knit.append((arm.P, arm.W))
        g, P, w = glove(figure, posed, weights, s, sign)
        parts += g
        hands.append((P, w))
    both = lambda pairs: tuple(np.vstack(x) for x in zip(*pairs))
    suits, knit, hands = (*both(suits), {**ready["L"][2], **ready["R"][2]}), (*both(knit), None), (*both(hands), None)
    clouds = {"C_DriverSuit": suits, "C_DriverKnit": knit, "C_DriverGlove": hands, "C_DriverSewing": suits, "C_DriverThread": hands, "C_DriverStud": hands}
    if key in LEGS:
        g, still = legs(figure, overall, worn, posed)
        parts += g
        clouds.update({"C_DriverTrousers": still, "C_DriverShoe": still})
    done = Shaded(car, rim=True)
    done.key, done.clouds = f"arms_{key}", clouds
    done.material("C_DriverSuit", "cloth_a", look["suit"], fuzz=0.45, bump=1.0)
    done.material("C_DriverKnit", "lining_cloth", np.maximum(np.asarray(look["suit"]) * 0.8, 0.030), fuzz=0.5)
    # Black leather stays near black in the sun, with small glints on its creases: as shiny as the brown pair it stood there silver grey, twice as light as the black lid beside it. Its body keeps to
    # itself what a dull skin's does (cabin_lib.py, DULL), but it mirrors a little more sharply, or the creases go flat.
    how = {"rough": 1.1, "specular": 0.22, "lean": 0.65, "sheen": 0.2} if max(look["leather"]) < lib.DARK else {"rough": 1.0, "specular": 0.40}
    done.material("C_DriverGlove", "leather_seat", look["leather"], bump=2.0, **how)
    done.material("C_DriverThread", "thread", look["thread"])
    done.material("C_DriverSewing", "thread", np.asarray(look["suit"]) * 1.7 + 0.008)
    done.material("C_DriverStud", "metal_satin", 0.30)
    if key in LEGS:
        done.material("C_DriverTrousers", "cloth_a", look["suit"], fuzz=0.45, bump=1.0)
        done.material("C_DriverShoe", "leather_seat", (0.030, 0.029, 0.028), rough=1.0, specular=0.35)
    for g in parts:
        done.add("Arms", g, size=0.05, angle=100.0)
    made = done.finish(windows=1.0, floor=0.12, samples=6, check=False, to=d.OUT)
    path = os.path.join(d.OUT, f"arms_{key}.glb")
    os.remove(path[:-4] + ".json")
    places = {"Arms_Root": np.zeros(3)}
    for s in "LR":
        places.update({f"Finger{i}{j}_{s}": at[f"finger{i}-{j}.{s}"] for i in (1, 2, 3, 4, 5) for j in (1, 2, 3)})
        places.update({f"UpperArm_{s}": at[f"upperarm01.{s}"], f"ForeArm_{s}": at[f"lowerarm01.{s}"], f"ForeTwist_{s}": at[f"lowerarm01.{s}"], f"Hand_{s}": at[f"wrist.{s}"]})
    give_bones(path, places, clouds, KNOBS.get(key))
    log(key, f"arms: {sum(len(m['T']) for m in made.values())} triangles, {os.path.getsize(path) / 1e6:.1f} MB;", json.dumps({n: np.round(p, 3).tolist() for n, p in places.items() if n != "Arms_Root" and not n.startswith("Finger")}))


if __name__ == "__main__":
    for name in [a for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) if not a.startswith("--")]:
        make(name)
