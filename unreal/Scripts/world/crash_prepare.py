"""What a damaged car is drawn with: Import/World/Crash/crash_<key>.glb from the level's own car (Import/World/Cars/car_<key>.glb, cars_prepare.py).

Usage: python crash_prepare.py [<key...>]     (without keys: every car whose file is newer than its crash file)

A sound car is drawn by Nanite from the model's own triangles, some of them half a metre long. A dent needs vertices to move, so the body is cut finer here (2.5 cm where
cars get hit, more on the roof), nothing else about it changed: the same surface, the same shading, the same material names. The game (GlpDamage) shows these meshes from the
first knock on and moves their vertices. What is a piece of its own on the outside of the model (a mirror, a bumper, a lamp, the number plate) becomes a mesh of its own, so
that a blow can take it off; so does every pane.

Meshes, all in the car's own frame (metres, x right, y up, z back): "front" (the shell ahead of the windscreen's foot), "rest", "part_<n>" (what may come off, the largest first), "pane_<kind>" (screen, rear, left, right: one mesh
a side) and "lens_<n>".
"""
import glob
import os
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import glb
from prepare_car_model import load, world_matrices
from prepare_model_car import read_accessor

IMPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import")
FIELDS = ("position", "normal", "uv0", "uv1", "colour")


def read(doc, blob, name, root):
    """A mesh node's primitives as dicts of arrays in the car's frame."""
    names = [n.get("name") for n in doc["nodes"]]
    if name not in names:
        return []
    index = names.index(name)
    m = root @ world_matrices(doc)[0][index]
    turn = np.linalg.inv(m[:3, :3]).T
    out = []
    for p in doc["meshes"][doc["nodes"][index]["mesh"]]["primitives"]:
        a = p["attributes"]
        n = read_accessor(doc, blob, a["NORMAL"]) @ turn.T
        out.append({"position": read_accessor(doc, blob, a["POSITION"]) @ m[:3, :3].T + m[:3, 3], "normal": n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9),
                    "uv0": read_accessor(doc, blob, a["TEXCOORD_0"]) if "TEXCOORD_0" in a else None, "uv1": read_accessor(doc, blob, a["TEXCOORD_1"]) if "TEXCOORD_1" in a else None,
                    "colour": read_accessor(doc, blob, a["COLOR_0"]) if "COLOR_0" in a else None, "index": read_accessor(doc, blob, p["indices"]).reshape(-1, 3).astype(np.int64),
                    "material": doc["materials"][p["material"]]["name"]})
    return out


def pieces(primitives, weld=2e-4):
    """The connected pieces: for each primitive the piece of each of its triangles, and how many there are."""
    position = np.concatenate([p["position"] for p in primitives])
    start = np.cumsum([0] + [len(p["position"]) for p in primitives])
    index = np.concatenate([p["index"] + o for p, o in zip(primitives, start)])
    _, same = np.unique(np.round(position / weld).astype(np.int64), axis=0, return_inverse=True)
    corner = same.ravel()[index]
    n = int(corner.max()) + 1
    links = coo_matrix((np.ones(len(corner) * 2, np.int8), (np.r_[corner[:, 0], corner[:, 1]], np.r_[corner[:, 1], corner[:, 2]])), (n, n))
    count, label = connected_components(links, False)
    of = label[corner[:, 0]]
    ends = np.cumsum([0] + [len(p["index"]) for p in primitives])
    return [of[a:b] for a, b in zip(ends[:-1], ends[1:])], count


def measure(primitives, of, count):
    """Box and surface of every piece."""
    low, high, area = np.full((count, 3), np.inf), np.full((count, 3), -np.inf), np.zeros(count)
    for p, piece in zip(primitives, of):
        t = p["position"][p["index"]]
        for c in range(3):
            np.minimum.at(low, piece, t[:, c])
            np.maximum.at(high, piece, t[:, c])
        np.add.at(area, piece, np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2)
    return low, high, area


def loose(low, high, area, box):
    """Which pieces make up the parts that a blow can take off: a list of lists of pieces, the largest part first.

    A part is a piece on the outside of an end or a side, no longer than a bumper, with whatever lies inside its box (a mirror's glass, a lamp's bowl)."""
    size = high - low
    reach = np.linalg.norm(size, axis=1)
    middle = (low + high) / 2
    outside = (low[:, 2] < box[0][2] + 0.22) | (high[:, 2] > box[1][2] - 0.22) | (np.abs(middle[:, 0]) > box[1][0] - 0.17)
    # No longer than a bumper, and not a sheet that belongs to the shell (a door, a wing).
    fits = (reach < 2.1) & (size[:, 1] < 0.36) & (size[:, 2] < 0.62) & (reach > 0.045) & (np.sort(size, axis=1)[:, 1] < 0.42)
    may = np.flatnonzero(outside & fits & (area > 1e-4))
    may = may[np.argsort(-reach[may])]
    parts, home = [], {}
    for q in may:
        best = None
        for k, part in enumerate(parts):
            head = part[0]
            inner = np.minimum(high[q], high[head] + 0.012) - np.maximum(low[q], low[head] - 0.012)
            share = np.prod(np.maximum(inner, 0.0) / np.maximum(size[q] + 0.002, 1e-6))
            if share > 0.75 and (best is None or reach[head] < reach[parts[best][0]]):
                best = k
        if best is None:
            parts.append([q])
            home[q] = len(parts) - 1
        else:
            parts[best].append(q)
    weight = [area[p].sum() for p in parts]
    order = np.argsort(weight)[::-1]
    return [parts[k] for k in order if weight[k] > 0.004 and reach[parts[k][0]] > 0.09][:28]


def length_wanted(middle, box):
    """How long an edge may stay: 2.5 cm in the front metre and a half, the tail and the flanks, 5 cm on the roof and underneath."""
    nose, tail = box[0][2], box[1][2]
    end = np.minimum(middle[:, 2] - nose, (tail - middle[:, 2]) * 1.25)
    fine = np.clip((end - 1.2) / 0.4, 0.0, 1.0)
    flank = np.clip((np.abs(middle[:, 0]) - (box[1][0] - 0.30)) / 0.1, 0.0, 1.0)
    low = np.clip((-0.30 - middle[:, 1]) / 0.05, 0.0, 1.0)
    return 0.025 + 0.025 * fine * (1.0 - flank) + 0.03 * low


def finer(p, box):
    """The primitive with its long edges halved until none is longer than wanted; neighbours halve a shared edge at the same place, so no gap opens."""
    p = dict(p)
    for _ in range(9):
        t = p["index"]
        pairs = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        ordered = np.sort(pairs, axis=1)
        edges, which = np.unique(ordered, axis=0, return_inverse=True)
        which = which.ravel().reshape(3, -1).T
        a, b = p["position"][edges[:, 0]], p["position"][edges[:, 1]]
        long = np.linalg.norm(b - a, axis=1) > length_wanted((a + b) / 2, box)
        if not long.any():
            break
        fresh = np.full(len(edges), -1)
        fresh[long] = len(p["position"]) + np.arange(long.sum())
        for key in FIELDS:
            if p[key] is not None:
                made = (p[key][edges[long, 0]] + p[key][edges[long, 1]]) / 2
                if key == "normal":
                    made /= np.maximum(np.linalg.norm(made, axis=1, keepdims=True), 1e-9)
                p[key] = np.concatenate([p[key], made])
        m = fresh[which]
        cut = (m >= 0).sum(1)
        out = [t[cut == 0]]
        whole = cut == 3
        a, b, c, x, y, z = *t[whole].T, *m[whole].T
        out += [np.stack(q, 1) for q in ((a, x, z), (x, b, y), (z, y, c), (x, y, z))]
        for k in range(3):
            turn = [k, (k + 1) % 3, (k + 2) % 3]
            one = (cut == 1) & (m[:, k] >= 0)
            a, b, c = t[one][:, turn].T
            x = m[one, k]
            out += [np.stack((a, x, c), 1), np.stack((x, b, c), 1)]
            two = (cut == 2) & (m[:, turn[2]] < 0)
            a, b, c = t[two][:, turn].T
            x, y = m[two, turn[0]], m[two, turn[1]]
            out += [np.stack((x, b, y), 1), np.stack((a, x, y), 1), np.stack((a, y, c), 1)]
        p["index"] = np.concatenate(out)
    return p


def take(p, triangles):
    """Part of a primitive, its vertices numbered anew."""
    used, index = np.unique(p["index"][triangles], return_inverse=True)
    made = {key: None if p[key] is None else p[key][used] for key in FIELDS}
    return {**made, "index": index.reshape(-1, 3), "material": p["material"]}


def panes(low, high, area, box, screen):
    """What each piece of the glass is: a lens, or a pane of the windscreen, the rear window or a side."""
    kinds = []
    for q in range(len(area)):
        middle, size = (low[q] + high[q]) / 2, high[q] - low[q]
        if area[q] < 0.035 or max(size) < 0.25:
            kinds.append("lens")
        elif size[0] > 0.75:
            kinds.append("screen" if middle[2] < screen else "rear")
        elif abs(middle[0]) > 0.35:
            kinds.append("left" if middle[0] < 0 else "right")
        else:
            kinds.append("rear")
    return kinds


def prepare(key):
    doc, blob = load(os.path.join(IMPORT, "World", "Cars", f"car_{key}.glb"))
    names = [n.get("name") for n in doc["nodes"]]
    worlds = world_matrices(doc)[0]
    root = np.linalg.inv(worlds[names.index("PlayerCar")])
    body = read(doc, blob, "Mdl_Body", root)
    box = (np.min([p["position"].min(0) for p in body], 0), np.max([p["position"].max(0) for p in body], 0))
    of, count = pieces(body)
    low, high, area = measure(body, of, count)
    parts = loose(low, high, area, box)
    home = np.full(count, -1)
    for k, part in enumerate(parts):
        home[part] = k
    writer = glb.Writer()
    total = [0, 0]

    def add(name, primitives):
        joined = {}
        for p in primitives:
            if len(p["index"]):
                joined.setdefault(p["material"], []).append(p)
        merged = []
        for material, group in joined.items():
            start = np.cumsum([0] + [len(p["position"]) for p in group])
            made = {}
            for field in FIELDS:
                stand = {"uv0": 2, "uv1": 2, "colour": 4}.get(field)
                if field in ("uv0",) or any(p[field] is not None for p in group):
                    made[field] = np.concatenate([p[field] if p[field] is not None else np.full((len(p["position"]), stand), 1.0 if field == "colour" else 0.0, np.float32) for p in group])
                    if field == "colour" and made[field].shape[1] == 3:
                        made[field] = np.c_[made[field], np.ones(len(made[field]), np.float32)]
            # Every vertex has a colour, and never the same one all over (the engine leaves such a mesh without): the game writes the damage there.
            made["colour"] = made.get("colour", np.ones((start[-1], 4), np.float32))
            made["colour"][0, :3] *= 0.996
            merged.append({**made, "index": np.concatenate([p["index"] + o for p, o in zip(group, start)]), "material": material})
        # One layout for the whole mesh.
        if any("uv1" in p for p in merged):
            for p in merged:
                p.setdefault("uv1", np.zeros((len(p["position"]), 2), np.float32))
        writer.mesh(name, merged)
        total[0] += sum(len(p["position"]) for p in merged)
        total[1] += sum(len(p["index"]) for p in merged)

    fine = lambda p: finer(p, box)
    rest = [fine(take(p, home[piece] < 0)) for p, piece in zip(body, of) if (home[piece] < 0).any()]
    # "front": what lies ahead of the windscreen's foot, a mesh of its own, since the driver sees that much of the shell once the bonnet stands up in folds (and only then).
    cowl = (root @ worlds[names.index("Cowl")])[2, 3] if "Cowl" in names else (root @ worlds[names.index("Eye")])[2, 3] - 0.85
    ahead = lambda p: p["position"][p["index"]][..., 2].mean(1) < cowl + 0.02
    front = [take(p, ahead(p)) for p in rest if ahead(p).any()]
    add("front", front)
    add("rest", [take(p, ~ahead(p)) for p in rest if (~ahead(p)).any()] + [fine(p) for p in read(doc, blob, "Mdl_Blockers", root)])
    for k in range(len(parts)):
        add(f"part_{k}", [fine(take(p, home[piece] == k)) for p, piece in zip(body, of) if (home[piece] == k).any()])
    # The panes: a piece of glass is told by its size and place; the windscreen is ahead of the eyes.
    glass = read(doc, blob, "Mdl_Glass_Body", root)
    eye = (root @ worlds[names.index("Eye")])[:3, 3]
    of, count = pieces(glass)
    kinds = panes(*measure(glass, of, count), box, eye[2] + 0.25)
    for kind in ("screen", "rear", "left", "right", "lens"):
        chosen = np.array([k == kind for k in kinds])
        made = [fine(take(p, chosen[piece])) for p, piece in zip(glass, of) if chosen[piece].any()]
        if made:
            add(f"pane_{kind}" if kind != "lens" else "lens", made)
    out = os.path.join(IMPORT, "World", "Crash")
    os.makedirs(out, exist_ok=True)
    writer.save(os.path.join(out, f"crash_{key}.glb"))
    sizes = [f"{k}:{'x'.join(f'{v * 100:.0f}' for v in (high[p].max(0) - low[p].min(0)))}@{','.join(f'{v:.1f}' for v in ((high[p].max(0) + low[p].min(0)) / 2))}" for k, p in enumerate(parts)]
    print(f"{key}: {total[0]:,} vertices, {total[1]:,} triangles (the model has {sum(len(p['index']) for p in body):,}); {len(parts)} parts [cm, at m]: {' '.join(sizes)}; panes: "
          f"{', '.join(f'{kinds.count(k)} {k}' for k in sorted(set(kinds)))}", flush=True)


def main():
    keys = sys.argv[1:]
    if not keys:
        made = lambda k: os.path.join(IMPORT, "World", "Crash", f"crash_{k}.glb")
        cars = {os.path.basename(p)[4:-4]: p for p in glob.glob(os.path.join(IMPORT, "World", "Cars", "car_*.glb"))}
        newest = lambda p: max(os.path.getmtime(p), os.path.getmtime(os.path.abspath(__file__)))
        keys = [k for k, p in cars.items() if not os.path.exists(made(k)) or os.path.getmtime(made(k)) < newest(p)]
    for key in keys:
        prepare(key)


if __name__ == "__main__":
    main()
