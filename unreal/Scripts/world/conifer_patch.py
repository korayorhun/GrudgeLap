"""Distant forest (package "conifer"): far trees of 250 to 1200 triangles made from the near ones, and patches of 48 x 48 m put together from them.

A far tree is not a simplified mesh. The needles of the near tree are gathered into clusters along its own branches; every cluster becomes one triangle as
large as the cluster is wide, pointing outwards like the bough does. How large the triangles are and how far out they stand is measured, not guessed: the
near and the far tree are drawn from six sides, and size and reach are set until both cover the same area with the same spread about the stem, and the
openness (colour channel A) of what is seen is the same. The palette's *_far rows hold the colour of whole shoots (needles shade one another), so that the mean
colour of both agrees too. Each tree of a patch stands on its own foot, 1.5 m deep in the ground; TEXCOORD_2 holds that foot (x, z of the glTF, metres), so
that the engine can lift every tree onto the slope and it still stands upright."""
import json
import math
import os
import struct

import numpy as np
from scipy.spatial import cKDTree

import conifer_trees as ct
import woody_core as wc
from conifer_core import njit
from conifer_palette import row_v

OUT = ct.OUT
FAR = os.path.join(OUT, "_far")
WOODY = os.path.normpath(os.path.join(OUT, "..", "Woody"))
SIZE = 48.0
DEEP = 1.5
unit = wc.unit
# measured: how far a tree's own shoots are lighter or darker than its species' *_far row (palette place)
FAR_TONE = {"lodgepole_a": -0.23, "lodgepole_b": -0.21, "lodgepole_c": -0.05, "lodgepole_d": 0.20, "lodgepole_e": 0.22, "lodgepole_f": 0.16, "lodgepole_g": 0.20, "spruce_a": 0.005, "spruce_b": 0.085, "spruce_c": -0.04, "fir_a": 0.06, "fir_b": -0.07, "aspen_a": -0.05, "aspen_c": 0.05}
FAR_ROWS = [round(row_v(k + "_far"), 4) for k in ("lodgepole", "spruce", "fir", "aspen")]


# --------------------------------------------------------------------------------------------------- drawing from the side, to compare

@njit(cache=True)
def _cover(T, val, W, H, out, dep):
    """Nearest triangle's value per pixel. T (n, 3, 3): x, y in pixels, depth."""
    for t in range(T.shape[0]):
        x0, y0, x1, y1, x2, y2 = T[t, 0, 0], T[t, 0, 1], T[t, 1, 0], T[t, 1, 1], T[t, 2, 0], T[t, 2, 1]
        d = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(d) < 1e-9:
            continue
        for y in range(max(int(min(y0, y1, y2)), 0), min(int(max(y0, y1, y2)) + 1, H)):
            for x in range(max(int(min(x0, x1, x2)), 0), min(int(max(x0, x1, x2)) + 1, W)):
                px, py = x + 0.5, y + 0.5
                b, c = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / d, ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / d
                if b < 0 or c < 0 or b + c > 1:
                    continue
                z = T[t, 0, 2] + b * (T[t, 1, 2] - T[t, 0, 2]) + c * (T[t, 2, 2] - T[t, 0, 2])
                if z < dep[y, x]:
                    dep[y, x] = z
                    out[y, x] = val[t]


def sides(tri, val, top, wide, px=0.05, views=((10, 3), (70, 3), (130, 8), (190, 3), (250, 15), (310, 35))):
    """Draws triangles (n, 3, 3) from six sides: (covered m2, mean distance of the covered area from the stem's line, mean value) over all views, and the rows' widths."""
    area = reach = value = 0.0
    prof = []
    for az, el in views:
        a, e = math.radians(az), math.radians(el)
        r = np.array([-math.sin(a), math.cos(a), 0])
        u = np.array([-math.cos(a) * math.sin(e), -math.sin(a) * math.sin(e), math.cos(e)])
        d = -np.cross(r, u)
        W, H = int(2 * wide / px), int((top + wide + 0.5) / px)
        T = np.stack([(tri @ r + wide) / px, (tri @ u + wide * 0.7) / px, tri @ d], -1)
        out, dep = np.full((H, W), -1.0), np.full((H, W), 1e9)
        _cover(T, val, W, H, out, dep)
        m = out >= 0
        x = np.abs((np.arange(W) + 0.5) * px - wide)
        area += m.sum() * px * px
        reach += (m * x[None]).sum() * px * px
        value += out[m].sum() * px * px
        prof.append(m.sum(1) * px)
    k = len(views)
    return area / k, reach / area, value / area, np.mean(prof, 0)


# ------------------------------------------------------------------------------------------------------------------------- far trees

def clusters(c, w, branch, along, n, phase):
    """Cuts the leaf points of every branch into pieces of equal weight; branches too small for one of their own share. Returns the cluster of each point (-1 none)."""
    nb = int(branch.max()) + 1
    share = np.bincount(branch, w, minlength=nb)
    height = np.bincount(branch, w * c[:, 2], minlength=nb) / np.maximum(share, 1e-12)
    order = np.argsort(height)
    cum = np.concatenate([[0], np.cumsum(share[order])]) / share.sum() * n + phase
    count = np.zeros(nb, int)
    count[order] = np.floor(cum[1:]).astype(int) - np.floor(cum[:-1]).astype(int)
    first = np.concatenate([[0], np.cumsum(count)])[:-1]
    o = np.lexsort((along, branch))
    b = branch[o]
    run = np.cumsum(w[o])
    start = np.concatenate([[0], np.nonzero(np.diff(b))[0] + 1])
    base = np.zeros(nb)
    base[b[start]] = run[start] - w[o][start]
    f = (run - base[b] - 0.5 * w[o]) / np.maximum(share[b], 1e-12)
    k = first[b] + np.minimum((f * count[b]).astype(int), np.maximum(count[b] - 1, 0))
    out = np.full(len(c), -1)
    out[o] = np.where(count[b] > 0, k, -1)
    return out, int(count.sum())


class Far:
    """One far tree: triangle corners, normals, UVs, palette places, colours. Every triangle has its own three corners."""
    def __init__(s, tri, nrm, uv, pal, col, top, kind):
        s.tri, s.nrm, s.uv, s.pal, s.col, s.top, s.kind = tri, nrm, uv, pal, col, top, kind

    def save(s, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        np.savez_compressed(path, tri=s.tri.astype(np.float32), nrm=s.nrm.astype(np.float32), uv=s.uv.astype(np.float32), pal=s.pal.astype(np.float32), col=s.col.astype(np.float32), top=s.top, kind=s.kind)

    @staticmethod
    def load(path):
        z = np.load(path)
        name = os.path.basename(path)[:-4]
        pal = z["pal"].copy()
        needles = np.isin(np.round(pal[..., 1], 4), FAR_ROWS)
        pal[..., 0][needles] += FAR_TONE.get(name[:-2] if name.endswith("_s") else name, 0.0)
        return Far(z["tri"], z["nrm"], z["uv"], np.clip(pal, 0.0, 1.0), z["col"], float(z["top"]), str(z["kind"]))


def prism(path, radii, v, tone, rng, corners=4, share=0.6, top=1.0):
    """A stem as a prism; returns corner arrays like Far's."""
    T, U, V = wc.frames(np.asarray(path, float))
    th = 2 * np.pi * np.arange(corners) / corners + rng.random() * 6.28
    o = np.cos(th)[None, :, None] * U[:, None] + np.sin(th)[None, :, None] * V[:, None]
    ring = np.asarray(path)[:, None] + o * np.asarray(radii)[:, None, None]
    P, N = [], []
    for i in range(len(path) - 1):
        for j in range(corners):
            k = (j + 1) % corners
            for q in (((i, j), (i, k), (i + 1, k)), ((i, j), (i + 1, k), (i + 1, j))):
                P.append([ring[a] for a in q])
                N.append([o[a] for a in q])
    P, N = np.array(P), np.array(N)
    n = len(P)
    col = np.zeros((n, 3, 4))
    col[..., 0], col[..., 3] = rng.random(), share
    return P, N, np.tile(np.array([[0, 0], [1, 0], [1, 1.0]])[None], (n, 1, 1)), np.tile(np.array([tone, v]), (n, 3, 1)), col


def slivers(foot, tip, r, v, tone, rng, share=0.7):
    """Bare branches as one thin triangle each."""
    n = len(foot)
    d = unit(tip - foot)
    w = unit(np.cross(d, rng.normal(size=(n, 3)))) * r[:, None]
    P = np.stack([foot - w, foot + w, tip], 1)
    N = np.repeat(unit(np.cross(w, d) + (0, 0, 0.4) + 1e-6)[:, None], 3, 1)
    col = np.zeros((n, 3, 4))
    col[..., 0], col[..., 3] = rng.random(n)[:, None], share
    pal = np.stack([np.repeat(np.asarray(tone)[:, None], 3, 1), np.full((n, 3), v)], -1)
    return P, N, np.tile(np.array([[0, 0], [1, 0], [0.5, 1.0]])[None], (n, 1, 1)), pal, col


def crown(c, area, light, tone, branch, along, n, v, occ, stem, spike, rng):
    """Everything about the clusters that does not depend on their size: returns a function (size, reach) -> corner arrays."""
    w = area * (0.30 + light)
    k, m = clusters(c, w, branch, along, n, rng.random())
    ok = k >= 0
    c, a, k, tone = c[ok], area[ok], k[ok], tone[ok]
    A = np.bincount(k, a, minlength=m)
    keep = A > 0
    mid = np.stack([np.bincount(k, a * c[:, i], minlength=m) for i in range(3)], 1) / np.maximum(A, 1e-12)[:, None]
    q = c - mid[k]
    cov = np.stack([np.bincount(k, a * q[:, i] * q[:, j], minlength=m) for i in range(3) for j in range(3)], 1).reshape(m, 3, 3) / np.maximum(A, 1e-12)[:, None, None]
    ev, E = np.linalg.eigh(cov + np.eye(3) * 1e-6)
    s1, s2, s3 = np.sqrt(ev[:, 2]) + 0.03, np.sqrt(ev[:, 1]) + 0.03, np.sqrt(ev[:, 0]) + 0.03
    e1, e2, e3 = E[:, :, 2], E[:, :, 1], E[:, :, 0]
    axis = np.stack([np.interp(mid[:, 2], stem[:, 2], stem[:, i]) for i in (0, 1)], 1)
    out = mid * (1, 1, 0) - np.concatenate([axis, np.zeros((m, 1))], 1)
    out = unit(out + rng.normal(0, 0.02, (m, 3)) * (1, 1, 0))
    e1 = e1 * np.where((e1 * out).sum(1) < 0, -1, 1)[:, None]
    roll = rng.normal(0, 0.75, m)[:, None]
    f2, f3 = e2 * np.cos(roll) + e3 * np.sin(roll), e3 * np.cos(roll) - e2 * np.sin(roll)
    s2 = np.sqrt((s2 * np.cos(roll[:, 0])) ** 2 + (s3 * np.sin(roll[:, 0])) ** 2)
    turn = rng.random(m) * 6.283
    J = rng.normal(0, 1, (m, 3, 2)) * 0.28
    mean = np.bincount(k, a * tone, minlength=m) / np.maximum(A, 1e-12) + rng.normal(0, 0.05, m)
    rnd = rng.random(m)

    def build(size, reach):
        M = mid.copy()
        M[:, :2] = axis + (mid[:, :2] - axis) * reach
        if spike:           # a bough: broad at the stem's side, pointed outwards
            L = np.array([[-0.85, 1.35], [-0.85, -1.35], [1.75, 0.0]])[None] + J
        else:               # a round brush: a triangle turned any way
            th = turn[:, None] + np.array([0, 2.094, 4.189])[None]
            L = np.stack([np.cos(th), np.sin(th)], -1) * 1.55 + J
        tilt = rng_tilt
        P = M[:, None] + size * (e1[:, None] * (L[..., 0] * s1[:, None])[..., None] + f2[:, None] * (L[..., 1] * s2[:, None])[..., None] + f3[:, None] * (tilt * s3[:, None])[..., None])
        fn = unit(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]))
        lean = out * (0.34 if spike else 0.50) + np.array([0, 0, 0.20])
        flip = (fn * lean).sum(1) < 0
        P[flip] = P[flip][:, [1, 0, 2]]
        fn[flip] *= -1
        N = np.repeat(unit(lean + 0.80 * fn)[:, None], 3, 1)       # mostly the triangle's own: a crown is lit as many small things, not as a smooth body
        o = np.clip(0.10 + 0.90 * occ.at(P.reshape(-1, 3)).reshape(-1, 3) / 0.95, 0.05, 1)
        col = np.zeros((m, 3, 4))
        col[..., 0], col[..., 2], col[..., 3] = rnd[:, None], 0.35, o
        pal = np.stack([np.repeat(np.clip(mean, 0.02, 0.93)[:, None], 3, 1), np.full((m, 3), v)], -1)
        uv = np.tile(np.array([[0, 0], [1, 0], [0.5, 1.0]])[None], (m, 1, 1))
        return [x[keep] for x in (P, N, uv, pal, col)]
    rng_tilt = rng.normal(0, 0.7, (m, 3))
    return build


def join(parts):
    return [np.concatenate([p[i] for p in parts]).astype(float) for i in range(5)]


def fit(near_tri, near_val, build, rest, top, wide, say, steps=7):
    """Sets size and reach of the clusters until covered area, spread and openness are those of the near tree."""
    a0, r0, v0, p0 = sides(near_tri, near_val, top, wide)
    size, reach, dim = 1.0, 0.95, 0.8
    for _ in range(steps):
        parts = join([build(size, reach)] + rest)
        a, r, v, p = sides(parts[0], parts[4][..., 3].mean(1), top, wide)
        size = float(np.clip(size * (a0 / a) ** 0.75, 0.3, 3.0))
        reach = float(np.clip(reach * (r0 / r) ** 1.0, 0.55, 1.15))
        dim = v0 / v
    b = build(size, reach)
    b[4][..., 3] = np.clip(b[4][..., 3] * dim, 0.03, 1)
    parts = join([b] + rest)
    a, r, v, p = sides(parts[0], parts[4][..., 3].mean(1), top, wide)
    say(f"covers {a:.2f} m2 (near {a0:.2f}), spread {r:.3f} ({r0:.3f}), openness {v:.3f} ({v0:.3f}), outline differs by {np.abs(p - p0).sum() / p0.sum() * 100:.0f} %, size {size:.2f} reach {reach:.2f}")
    return parts


def near_triangles(arrays):
    T, V = [], []
    for a in arrays:
        if a is not None:
            T.append(a[0][a[5]].astype(float))
            V.append(a[4][a[5], 3].mean(1))
    return np.concatenate(T), np.concatenate(V)


LEVELS = (("", 22.0, 260, 860, 110, 5, 6), ("_s", 9.0, 110, 330, 26, 3, 4))      # name, triangles per covered square metre, least, most, bare branches, corners and rings of the stem


def far_of(name, plant, sk, spec):
    """The far trees of a near conifer (two levels of detail), saved for the patches."""
    K = ct.KIND[spec["kind"]]
    tri, val = near_triangles(plant.arrays)
    top = float(plant.top)
    wide = float(np.abs(tri[..., :2]).max()) + 0.3
    H, cut = sk.height, spec.get("broken", 1.0) * sk.height
    dead = spec.get("dead")
    far = None
    for tag, per_m2, least, most, bare_max, corners, rings in LEVELS:
        rng = np.random.default_rng(spec["seed"] + 7000)
        say = lambda t: print(f"  far {name}{tag}: {t}", flush=True)
        rest = []
        for s, path in enumerate(sk.stems):          # stems: a few rings of the real line
            q = path[path[:, 2] <= cut + 1e-6]
            if s:
                q = q[int(np.argmax(np.linalg.norm(path - sk.stems[0], axis=1) > 1e-6)) - 1:]
            z = np.linspace(q[0, 2], q[-1, 2], 3 if s else rings)
            X = np.stack([np.interp(z, q[:, 2], q[:, i]) for i in range(3)], 1)
            R = ct.stem_radius(z, H, spec["dbh"])
            if s == 0:
                X = np.concatenate([X[:1] - (0, 0, DEEP), X])
                R = np.concatenate([R[:1] * 1.15, R])
            rest.append(prism(X, R, row_v("bark_dead" if dead else "bark_" + K["bark"]), 0.35 if dead else 0.5, rng, corners=corners if spec["dbh"] > 0.12 else 3, share=0.72))
        B = np.array(sk.boughs, float).reshape(-1, 9)
        if len(B):
            length = np.linalg.norm(B[:, 3:6] - B[:, :3], axis=1)
            live = B[:, 7] > 0.5
            bare = ~live & (length > 0.2)
            if spec["kind"] == "lodgepole" and not dead:
                bare |= live & (length > 0.6) & (rng.random(len(B)) < 0.45)
            most_bare = bare_max * (2 if dead else 1)
            B, length = B[bare], length[bare]
            widen = 1.0
            if len(B) > most_bare:           # fewer, wider ones
                widen = min(2.0, len(B) / most_bare)
                pick = rng.choice(len(B), most_bare, replace=False, p=length / length.sum())
                B = B[pick]
            if len(B):
                rest.append(slivers(B[:, :3], B[:, 3:6], np.maximum(B[:, 6] * 1.3, 0.006) * (2.2 if dead else 1.4) * widen, row_v("dead_twig"), np.where(B[:, 7] > 0.5, 0.75, B[:, 8]), rng))
        if dead:
            parts = join(rest)
            a0, *_ = sides(tri, val, top, wide)
            a, *_ = sides(parts[0], parts[4][..., 3].mean(1), top, wide)
            say(f"covers {a:.2f} m2 (near {a0:.2f}), {len(parts[0])} triangles")
        else:
            leaf = sk.leaf
            c = leaf["S"] + 0.5 * leaf["D"] * leaf["L"][:, None]
            ids, inv = np.unique(leaf["branch"], return_inverse=True)
            feet = np.array([ct._foot(sk, b) if sk.a_order[b] else sk.stems[0][-1] - (0, 0, 0.6) for b in ids])
            along = np.linalg.norm(c - feet[inv], axis=1)
            n = int(np.clip(per_m2 * a_side(tri, val, top, wide), least, most))
            tone = np.where(leaf["tone"] > 0.94, spec["tone"], leaf["tone"])
            build = crown(c, leaf["area"], leaf["light"], tone, inv, along, n, row_v(spec["kind"] + "_far"), plant.occ, sk.stems[0], spec["kind"] != "lodgepole", rng)
            parts = fit(tri, val, build, rest, top, wide, say)
        P, N, uv, pal, col = parts
        one = Far(P, unit(N), uv, pal, col, top, spec["kind"] if not dead else "dead")
        one.save(os.path.join(FAR, name + tag + ".npz"))
        far = far or one
    write_far(name)
    return far


def write_far(name):
    """The far tree as a file of its own, for single instances on steep or open ground."""
    import conifer_make as cm
    far = Far.load(os.path.join(FAR, name + ".npz"))
    mats, images = cm.materials()
    P = far.tri.reshape(-1, 3).astype(float)
    C = far.col.reshape(-1, 4).astype(float).copy()
    C[:, 1] = np.clip(P[:, 2] / far.top, 0, 1)
    file = f"far_{name}.glb"
    size = write_glb(os.path.join(OUT, file), file[:-4], [P, far.nrm.reshape(-1, 3), far.uv.reshape(-1, 2), far.pal.reshape(-1, 2), C, np.arange(len(P)).reshape(-1, 3)], None, mats, images)
    cm.record({"far_" + name: {"file": file, "species": far.kind, "height": round(far.top, 2), "below_ground": DEEP, "triangles": len(far.tri), "bytes": size}})


def a_side(tri, val, top, wide):
    return sides(tri, val, top, wide, px=0.10, views=((10, 3), (100, 3)))[0]


def read_glb(path):
    """The primitives of a .glb of these packages: position (z up), normal, UV sets, colour, triangles."""
    with open(path, "rb") as f:
        raw = f.read()
    n = struct.unpack("<I", raw[12:16])[0]
    js = json.loads(raw[20:20 + n])
    kinds = {5126: "<f4", 5125: "<u4", 5121: "u1", 5123: "<u2"}
    wide = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def acc(i):
        a = js["accessors"][i]
        return np.frombuffer(raw, kinds[a["componentType"]], a["count"] * wide[a["type"]], 28 + n + js["bufferViews"][a["bufferView"]]["byteOffset"] + a.get("byteOffset", 0)).reshape(-1, wide[a["type"]])
    out = []
    for p in js["meshes"][0]["primitives"]:
        t = p["attributes"]
        q = acc(t["POSITION"])
        out.append((np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1).astype(float), acc(t["TEXCOORD_1"]), acc(t["COLOR_0"]) / 255.0, acc(p["indices"]).reshape(-1, 3).astype(np.int64)))
    return out


def far_aspen(name):
    """The far tree of an aspen or a cottonwood of the package "woody" (its .glb is only read)."""
    rng = np.random.default_rng(sum(map(ord, name)) + 900)
    aspen = name.startswith("aspen")
    leaf, bark = read_glb(os.path.join(WOODY, f"woody_{name}.glb"))
    P, W, C, I = leaf
    row = json.load(open(os.path.join(WOODY, "textures", "woody_palette.json"), encoding="utf-8"))["rows"]["aspen_leaf" if aspen else "cottonwood_leaf"]["v"]
    green = np.abs(W[I[:, 0], 1] - row) < 1e-3                     # the other rows are twigs
    T = P[I[green]]
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    c, tone, light = T.mean(1), W[I[green, 0], 0], np.clip(C[I[green], 3].mean(1), 0.02, 1)
    top = float(max(P[:, 2].max(), bark[0][:, 2].max()))
    Q = bark[0]
    line, r = [np.array([0, 0, 0.0])], []                          # the stem: follow the bark upwards
    for z in np.arange(0.4, top * 0.93, 0.6):
        m = (np.abs(Q[:, 2] - z) < 0.3) & (np.linalg.norm(Q[:, :2] - line[-1][:2], axis=1) < (0.30 if aspen else 0.80))
        if m.sum() < 5:
            break
        x = Q[m, :2].mean(0)
        r.append(float(np.median(np.linalg.norm(Q[m, :2] - x, axis=1))))
        line.append(np.array([*x, z]))
    line = np.array(line)
    r = np.minimum.accumulate(np.maximum(np.array([r[0] * 1.1] + r), 0.012))
    pick = np.unique(np.linspace(0, len(line) - 1, 7).astype(int))
    X, R = np.concatenate([line[:1] - (0, 0, DEEP), line[pick]]), np.concatenate([r[:1], r[pick]])
    rest = [prism(X, 0.85 * R, row_v("aspen_bark" if aspen else "bark_spruce"), 0.45, rng, corners=5, share=0.7)]
    cell = np.floor(c / 0.62 + rng.random(3)).astype(int)          # leaves gathered in cells: an aspen's crown is puffs, not boughs
    _, group = np.unique(cell @ np.array([1, 1000, 1000000]), return_inverse=True)
    if not aspen:                                                  # alone on a plain the cells' lattice would be seen: a cottonwood's leaves gather round seeds strewn among them, a good metre apart
        seeds = []
        for p in c[rng.permutation(len(c))[:4000]]:
            if not seeds or np.min(np.sum((np.array(seeds) - p) ** 2, 1)) > 0.95 ** 2:
                seeds.append(p)
        group = cKDTree(np.array(seeds)).query(c)[1]
    occ = wc.Occlusion(c, area, 0.3, k=0.5)
    tri = np.concatenate([P[I], bark[0][bark[3]]])
    val = np.concatenate([C[I, 3].mean(1), bark[2][bark[3], 3].mean(1)])
    wide = float(np.abs(tri[..., :2]).max()) + 0.3
    side = a_side(tri, val, top, wide)
    for tag, per_m2, least, most, *_ in LEVELS[::-1]:
        n = int(np.clip(1.5 * per_m2 * side, least, most))
        build = crown(c, area, light, np.where(tone > 0.94, 0.5, tone), group, rng.random(len(c)), n, row_v("aspen_far"), occ, np.concatenate([line, [[*line[-1][:2], top]]]), False, rng)
        parts = fit(tri, val, build, rest, top, wide, lambda t: print(f"  far {name}{tag}: {t}", flush=True))
        parts[4][..., 2] *= 2.0                                    # an aspen's leaf lets far more light through than a needle: its woods glow against the sun
        far = Far(parts[0], unit(parts[1]), parts[2], parts[3], parts[4], top, "aspen")
        far.save(os.path.join(FAR, name + tag + ".npz"))
    write_far(name)
    return far


# --------------------------------------------------------------------------------------------------------------------------- patches

LIBRARY = {"pine": ("lodgepole_a", "lodgepole_b", "lodgepole_c"), "openpine": ("lodgepole_d", "lodgepole_e", "lodgepole_f", "lodgepole_g"), "spruce": ("spruce_a", "spruce_b", "spruce_c"), "fir": ("fir_a", "fir_b"),
           "young": ("young_c", "young_d"), "dead": ("dead_a", "dead_b"), "aspen": ("aspen_a", "aspen_b", "aspen_c", "aspen_d", "aspen_e")}
COTTONWOODS = ("cottonwood_e", "cottonwood_f", "cottonwood_g", "cottonwood_h", "cottonwood_i", "cottonwood_j")      # stand alone on the open plain (plain.py), never in a patch
HEIGHT = {"pine": (14.2, 3.6), "openpine": (11.2, 3.2), "spruce": (14.6, 4.6), "fir": (12.6, 3.8), "dead": (11.0, 2.8), "aspen": (11.2, 2.4)}      # of the main trees: mean, deviation
TOWERING = 0.12      # share of the main conifers that stand a quarter to a half out of the rest, or the wood's skyline is a hedge's
# main trees, their least distance, how they gather, share of every kind; small: number of the trees that stand under and between them, and their kinds
UNDER = dict(spruce=0.34, fir=0.30, openpine=0.18, young=0.18)
PATCHES = {
    "patch_dense_a": dict(seed=101, trees=46, gap=4.3, clump=1.2, mix=dict(pine=0.36, openpine=0.14, spruce=0.26, fir=0.18, dead=0.06), small=60, under=UNDER),
    "patch_dense_b": dict(seed=102, trees=46, gap=4.3, clump=1.2, mix=dict(pine=0.30, openpine=0.15, spruce=0.29, fir=0.20, dead=0.04, aspen=0.02), small=60, under=UNDER),
    "patch_dense_c": dict(seed=103, trees=46, gap=4.3, clump=1.2, mix=dict(pine=0.33, openpine=0.16, spruce=0.25, fir=0.19, dead=0.07), small=60, under=UNDER),
    "patch_medium_a": dict(seed=111, trees=24, gap=4.6, clump=2.2, mix=dict(pine=0.20, openpine=0.26, spruce=0.27, fir=0.19, dead=0.04, aspen=0.04), small=26, under=UNDER),
    "patch_medium_b": dict(seed=112, trees=24, gap=4.6, clump=2.2, mix=dict(pine=0.24, openpine=0.28, spruce=0.26, fir=0.18, dead=0.04), small=28, under=UNDER),
    "patch_medium_c": dict(seed=113, trees=24, gap=4.6, clump=2.2, mix=dict(pine=0.18, openpine=0.26, spruce=0.26, fir=0.22, dead=0.04, aspen=0.04), small=26, under=UNDER),
    "patch_open_a": dict(seed=121, trees=10, gap=4.8, clump=2.6, mix=dict(openpine=0.50, spruce=0.30, fir=0.20), small=12, under=UNDER),
    "patch_open_b": dict(seed=122, trees=10, gap=4.8, clump=2.6, mix=dict(openpine=0.40, spruce=0.20, fir=0.30, pine=0.10), small=11, under=UNDER),
    "patch_open_c": dict(seed=123, trees=10, gap=4.8, clump=2.6, mix=dict(openpine=0.40, spruce=0.30, fir=0.20, dead=0.10), small=13, under=UNDER),
    "patch_aspen_a": dict(seed=131, trees=30, gap=3.9, clump=1.4, mix=dict(aspen=0.97, spruce=0.03), small=62, under=dict(aspen=0.93, fir=0.07), wide=1.30),
    "patch_aspen_b": dict(seed=132, trees=30, gap=3.9, clump=1.4, mix=dict(aspen=0.94, fir=0.06), small=62, under=dict(aspen=0.90, spruce=0.10), wide=1.30),
}


def places(rng, n, gap, clump):
    """Feet of the trees on a torus: no edge is thinner or thicker than the middle. clump: how strongly they gather."""
    ph = rng.random((6, 2)) * 6.283
    k = rng.integers(-2, 3, (6, 2))

    def density(q):            # waves that fit the square, so that the pattern goes on over the border
        s = sum(np.cos(2 * np.pi * (k[i, 0] * q[..., 0] + k[i, 1] * q[..., 1]) / SIZE + ph[i, 0]) for i in range(6)) / 2.4
        return 1 / (1 + np.exp(-clump * s))
    X = []
    g = gap
    tries = 0
    while len(X) < n:
        q = (rng.random(2) - 0.5) * SIZE
        tries += 1
        if tries > 4000:
            g *= 0.9
            tries = 0
        if rng.random() > density(q):
            continue
        if X:
            d = np.abs(np.array(X) - q)
            d = np.minimum(d, SIZE - d)
            if (np.hypot(d[:, 0], d[:, 1]) < g * (0.55 + 0.9 * rng.random())).any():
                continue
        X.append(q)
    return np.array(X)


def share_out(rng, mix, n):
    """Whole numbers of every kind, in a random order."""
    exact = {k: v / sum(mix.values()) * n for k, v in mix.items()}
    count = {k: int(v) for k, v in exact.items()}
    for k in sorted(exact, key=lambda k: count[k] - exact[k])[:n - sum(count.values())]:
        count[k] += 1
    return list(rng.permutation([k for k, c in count.items() for _ in range(c)]))


WAVES = np.array([(1, 0), (1, 1), (2, 0), (2, 1), (2, 2), (3, 0), (3, 1)])


def pattern(X, w):
    """What of a patch's arrangement would show as a 48 m grid when patches are laid side by side in any quarter turn and mirrored: the waves of the
    square that all eight positions share. X (n, 2) feet, w (n, k) weights of k arrangements; returns k numbers (0: nothing)."""
    c = np.cos(2 * np.pi * X[:, None, :] * np.arange(4)[None, :, None] / SIZE)                    # (n, 4, 2)
    f = 0.5 * (c[:, WAVES[:, 0], 0] * c[:, WAVES[:, 1], 1] + c[:, WAVES[:, 1], 0] * c[:, WAVES[:, 0], 1])    # (n, waves)
    return (((f.T @ w) / w.sum(0)) ** 2 * np.array([1.0, 1.0, 0.7, 0.5, 0.4, 0.3, 0.3])[:, None]).sum(0)


def feet(rng, spec):
    """Where the trees of a patch stand: the main ones, then the small ones that fill the gaps, some of them close to a big one."""
    n = spec["trees"]
    X = places(rng, n, spec["gap"], spec["clump"])
    small = []
    tries = 0
    while len(small) < spec["small"]:
        q = X[rng.integers(n)] + rng.normal(0, 3.6, 2) if rng.random() < 0.55 else (rng.random(2) - 0.5) * SIZE
        q = (q + SIZE / 2) % SIZE - SIZE / 2
        tries += 1
        d = np.abs(np.concatenate([X] + ([np.array(small)] if small else [])) - q)
        d = np.minimum(d, SIZE - d)
        if np.hypot(d[:, 0], d[:, 1]).min() > (1.5 if tries < 3000 else 0.9):
            small.append(q)
    X = np.concatenate([X, np.array(small)]) if small else X
    return X + rng.normal(0, 0.5, X.shape)                    # the border is not a straight line


def patch(name, library):
    spec = PATCHES[name]
    rng = np.random.default_rng(spec["seed"])
    n = spec["trees"]
    kinds = share_out(rng, spec["mix"], n) + share_out(rng, spec["under"], spec["small"])
    decks, trees, used = {}, [], {}
    for i, kind in enumerate(kinds):                         # first who stands in the patch, then where
        under = i >= n
        if not decks.get(kind):                              # every tree of a kind once before one comes again
            decks[kind] = list(rng.permutation(library[kind]))
        which = decks[kind].pop()
        full = names_far(which)
        if under:
            want = float(np.clip(rng.lognormal(1.62, 0.36), 2.2, 9.0)) * (1.25 if kind == "aspen" else 1.0)
        else:                                                # heights drawn from the kind's own spread, so that no patch is taller than another
            m, sd = HEIGHT[kind]
            want = m + sd * float(np.clip(rng.normal(0, 1), -1.7, 1.9))
            if n > 20 and kind in ("pine", "spruce", "fir") and rng.random() < TOWERING:      # not in the open patches: ten trees, and the tall one would be seen every 48 metres
                want = min(max(want, m) * rng.uniform(1.20, 1.45), 26.0)
        hs = want / full.top
        s = hs * float(np.clip(rng.normal(1.08 if not under else 1.20, 0.09), 0.85, 1.42)) * (spec.get("wide", 1.0) if kind == "aspen" else 1.0)      # in a closed wood the aspens' crowns meet
        far = names_far(which + "_s") if under or s < 0.60 else full
        used[which] = used.get(which, 0) + 1
        crown_r = float(np.abs(far.tri[..., :2]).mean())
        trees.append((far, s, hs, under, (s * crown_r) ** 2))
    w = np.array([t[4] for t in trees])
    X, least = None, 1e9
    for _ in range(60):                                      # the arrangement that repeats least, ...
        Y = feet(rng, spec)
        p = pattern(Y, w[:, None])[0]
        if p < least:
            X, least = Y, p
    who = np.arange(len(trees))
    for _ in range(150):                                     # ... then trees change places as long as that evens it out
        T = np.repeat(who[None], 64, 0)
        big = rng.random(64) < (0.75 if n > 1 else 0)
        i, j = np.where(big, rng.integers(0, n, 64), rng.integers(n, len(who), 64)), np.where(big, rng.integers(0, n, 64), rng.integers(n, len(who), 64))
        r = np.arange(64)
        T[r, i], T[r, j] = T[r, j].copy(), T[r, i].copy()
        p = pattern(X, w[T].T)
        if p.min() < least:
            who, least = T[p.argmin()], float(p.min())
    parts, foot = [], []
    for q, t in zip(X, who):
        far, s, hs, under, _ = trees[t]
        yaw, lean, to = rng.random() * 6.283, abs(rng.normal(0, 0.022)), rng.random() * 6.283
        c, a = math.cos(yaw), math.sin(yaw)
        R = np.array([[c, -a, 0], [a, c, 0], [0, 0, 1.0]])
        P = far.tri.reshape(-1, 3).astype(float) @ R.T
        stem = P[:, 2] < -DEEP + 0.05
        P = P * (s, s, hs)
        P[stem, 2] = -DEEP
        P[:, 0] += np.maximum(P[:, 2], 0) * lean * math.cos(to)
        P[:, 1] += np.maximum(P[:, 2], 0) * lean * math.sin(to)
        P += (q[0], q[1], 0)
        pal = far.pal.reshape(-1, 2).astype(float).copy()
        needles = np.isin(np.round(pal[:, 1], 4), FAR_ROWS)
        shift = float(np.clip(rng.normal(0, 0.10), -0.2, 0.25)) + (0.10 if under else 0)      # the young are lighter
        pal[needles, 0] = np.clip(pal[needles, 0] + shift, 0.01, 0.93)
        col = far.col.reshape(-1, 4).astype(float).copy()
        col[:, 0] = (col[:, 0] * 0.5 + 0.5 * rng.random()) % 1
        parts.append((P, far.nrm.reshape(-1, 3) @ R.T, far.uv.reshape(-1, 2), pal, col))
        foot.append(np.tile(q, (len(P), 1)))
    P, N, U, W, C = [np.concatenate([p[i] for p in parts]) for i in range(5)]
    C[:, 1] = np.clip(P[:, 2] / P[:, 2].max(), 0, 1)
    print(f"  {name}: share that would repeat {math.sqrt(least) * 100:.1f} %", flush=True)
    return [P, N, U, W, C, np.arange(len(P)).reshape(-1, 3)], np.concatenate(foot), used


_loaded = {}


def names_far(name):
    if name not in _loaded:
        _loaded[name] = Far.load(os.path.join(FAR, name + ".npz"))
    return _loaded[name]


def write_glb(path, name, arrays, foot, materials, images):
    """One primitive with a third UV set: the foot of the tree each corner belongs to (x, z of the glTF, metres)."""
    P, N, U, W, C, I = arrays
    turn = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype("<f4")
    p = turn(P)
    data = [("POSITION", p, "VEC3", 5126), ("NORMAL", turn(unit(N)), "VEC3", 5126), ("TEXCOORD_0", U.astype("<f4"), "VEC2", 5126), ("TEXCOORD_1", W.astype("<f4"), "VEC2", 5126)]
    if foot is not None:
        data.append(("TEXCOORD_2", np.stack([foot[:, 0], -foot[:, 1]], 1).astype("<f4"), "VEC2", 5126))
    data += [("COLOR_0", (np.clip(C, 0, 1) * 255 + 0.5).astype(np.uint8), "VEC4", 5121), ("indices", I.astype("<u4").ravel(), "SCALAR", 5125)]
    js = {"asset": {"version": "2.0", "generator": "conifer"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}], "materials": materials, "accessors": [], "bufferViews": [],
          "images": [{"uri": u, "name": os.path.splitext(os.path.basename(u))[0]} for u in images], "textures": [{"source": i, "sampler": 0} for i in range(len(images))],
          "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]}
    blob, size, att = [], 0, {}
    for key, a, kind, comp in data:
        b = a.tobytes()
        b += b"\0" * (-len(b) % 4)
        js["bufferViews"].append({"buffer": 0, "byteOffset": size, "byteLength": a.nbytes, "target": 34963 if key == "indices" else 34962})
        acc = {"bufferView": len(js["bufferViews"]) - 1, "componentType": comp, "count": len(a), "type": kind}
        if key == "POSITION":
            acc.update(min=p.min(0).tolist(), max=p.max(0).tolist())
        if comp == 5121:
            acc["normalized"] = True
        att[key] = len(js["accessors"])
        js["accessors"].append(acc)
        blob.append(b)
        size += len(b)
    index = att.pop("indices")
    js["meshes"] = [{"name": name, "primitives": [{"attributes": att, "indices": index, "material": 0}]}]
    js["buffers"] = [{"byteLength": size}]
    j = json.dumps(js, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(path + ".part", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(j) + 8 + size) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", size, 0x004E4942))
        for b in blob:
            f.write(b)
    os.replace(path + ".part", path)
    return os.path.getsize(path)


def main(which=()):
    import conifer_make as cm
    mats, images = cm.materials()
    have = {f[:-4] for f in os.listdir(FAR)} if os.path.isdir(FAR) else set()
    for a in LIBRARY["aspen"] + COTTONWOODS:
        if a not in have or a + "_s" not in have or "far" in which:
            far_aspen(a)
            have |= {a, a + "_s"}
    missing = {t for k in LIBRARY.values() for t in k if t not in have or t + "_s" not in have}
    have -= missing
    if missing:
        print("  no far tree yet of", sorted(missing), "- the others take their places", flush=True)
    library = {k: tuple(t for t in v if t in have) for k, v in LIBRARY.items()}
    library = {k: v or library["pine"] or tuple(sorted(have)) for k, v in library.items()}
    for t in sorted(have):
        if not t.endswith("_s"):
            write_far(t)
    note = {}
    for name in PATCHES:
        if [w for w in which if w != "far"] and not any(name.startswith(w) for w in which):
            continue
        arrays, foot, used = patch(name, library)
        size = write_glb(os.path.join(OUT, name + ".glb"), name, arrays, foot, mats, images)
        P = arrays[0]
        note[name] = {"file": name + ".glb", "size": SIZE, "trees": PATCHES[name]["trees"], "small_trees": PATCHES[name]["small"], "triangles": len(arrays[5]), "vertices": len(P), "height": round(float(P[:, 2].max()), 2), "below_ground": round(float(-P[:, 2].min()), 2),
                      "reach": [round(float(P[:, 0].min()), 1), round(float(P[:, 0].max()), 1), round(float(P[:, 1].min()), 1), round(float(P[:, 1].max()), 1)], "made_of": used, "bytes": size}
        print(f"{name}: {note[name]['trees']} + {note[name]['small_trees']} trees, {len(arrays[5])} triangles, {size / 1e6:.1f} MB, {P[:, 2].max():.1f} m high, reaches {note[name]['reach']}", flush=True)
    cm.record(note)
