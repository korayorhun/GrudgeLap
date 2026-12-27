"""What a damaged car is drawn with: Import/World/Crash/crash_<key>.glb from the level's own car (Import/World/Cars/car_<key>.glb, cars_prepare.py).

Usage: python crash_prepare.py [<key...>]     (without keys: every car whose file is newer than its crash file; truck and bus are keys too)
       python crash_prepare.py trees          (Import/World/Crash/crash_trees.glb: the struck pine as the replay shows it, see trees())

A sound car is drawn by Nanite from the model's own triangles, some of them half a metre long. A dent needs vertices to move, so the body is cut finer here (2.5 cm where
cars get hit, more on the roof), nothing else about it changed: the same surface, the same shading, the same material names. The game (GlpDamage) shows these meshes from the
first knock on and moves their vertices. What is a piece of its own on the outside of the model (a mirror, a bumper, a lamp, the number plate) becomes a mesh of its own, so
that a blow can take it off; so does every pane.

Meshes, all in the car's own frame (metres, x right, y up, z back): "front" (the shell ahead of the windscreen's foot), "bonnet" (cut out along its shut lines, so that it can stand up in a
fold of its own), "innards" (what is seen under it, crash_innards.py), "rest", "part_<n>" (what may come off, the largest first), "pane_<kind>" (screen, rear, left, right: one mesh a side),
"lens_front" and "lens_rear" (the lamps' glass). The traffic's truck and bus (Import/World/Heavy) have only "rest" and the lenses: eleven tons take a dent from a car, no more.
"""
import glob
import json
import os
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import glb
from crash_innards import innards
from prepare_car_model import load, world_matrices
from prepare_model_car import read_accessor

IMPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import")
FIELDS = ("position", "normal", "uv0", "uv1", "colour")
HEAVY = ("truck", "bus")
LID = 0.0125      # how far apart the bonnet's own vertices are: as sharp is its fold, and as fine the line of cracked paint along it (GlpDamage.cpp, FoldLid)
HEM = 0.012       # how far its free edges are turned down
# The bonnet's shut lines, read off each car from above: half its width at the front edge and at the rear, where those edges lie (z).
BONNETS = {"hothatch": (0.61, 0.63, -1.41, -0.68), "flat12": (0.38, 0.38, -2.26, -1.32), "v8": (0.36, 0.60, -2.22, -1.48), "five": (0.66, 0.66, -1.58, -0.66), "turbohatch": (0.60, 0.62, -1.68, -0.74), "saloon": (0.65, 0.68, -1.68, -0.76),
           "estate": (0.62, 0.64, -1.62, -0.72), "fleet": (0.52, 0.74, -1.78, -0.70), "458": (0.42, 0.66, -2.22, -1.42), "brz": (0.46, 0.68, -1.86, -0.86), "clio": (0.52, 0.66, -1.50, -0.78)}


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


def windows(doc, blob, root):
    """The body's glass: one mesh in the heavy vehicles, up to four in a car (prepare_model_car.py, Merger.by_side)."""
    return [p for name in sorted({n.get("name", "") for n in doc["nodes"]}) if name.startswith("Mdl_Glass_Body") for p in read(doc, blob, name, root)]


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
    """How long an edge may stay: 2.5 cm in the front metre, 4 cm at the tail and on the flanks, 8 cm on the roof and in the middle, more underneath. By the place alone: neighbours share it."""
    ahead = np.clip((middle[:, 2] - box[0][2] - 1.15) / 0.35, 0.0, 1.0)
    before = np.clip((box[1][2] - middle[:, 2] - 0.7) / 0.3, 0.0, 1.0)
    flank = np.clip((np.abs(middle[:, 0]) - (box[1][0] - 0.25)) / 0.1, 0.0, 1.0)
    low = np.clip((-0.30 - middle[:, 1]) / 0.05, 0.0, 1.0)
    return 0.025 * (1.0 - ahead) + ahead * (0.04 + 0.04 * before * (1.0 - flank)) + 0.05 * low


def length_heavy(middle, box):
    """The same for a truck or a bus: 3 cm on its ends, 5 cm along its flanks, as far up as a car's bonnet reaches; above that and between it stays as it is."""
    end = np.minimum(middle[:, 2] - box[0][2], box[1][2] - middle[:, 2]) < 0.9
    flank = np.abs(middle[:, 0]) > box[1][0] - 0.35
    low = middle[:, 1] < box[0][1] + 1.45
    return np.where(low & end, 0.03, np.where(low & flank, 0.05, np.where(end, 0.12, 0.60)))


def finer(p, box, length_wanted=length_wanted):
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


def cut(p, normal, offset):
    """The primitive with the triangles that lie across a plane divided along it."""
    side = p["position"] @ np.asarray(normal, float) - offset
    side[np.abs(side) < 1e-5] = 0.0
    t = p["index"]
    v = side[t]
    across = (v.min(1) < 0) & (v.max(1) > 0)
    if not across.any():
        return p
    p, c = dict(p), t[across]
    pairs = np.sort(np.concatenate([c[:, [0, 1]], c[:, [1, 2]], c[:, [2, 0]]]), axis=1)
    edges, which = np.unique(pairs, axis=0, return_inverse=True)
    a, b = side[edges[:, 0]], side[edges[:, 1]]
    split = a * b < 0
    fresh = np.full(len(edges), -1)
    fresh[split] = len(p["position"]) + np.arange(split.sum())
    share = (a[split] / (a[split] - b[split]))[:, None]
    for key in FIELDS:
        if p[key] is not None:
            made = p[key][edges[split, 0]] * (1 - share) + p[key][edges[split, 1]] * share
            if key == "normal":
                made /= np.maximum(np.linalg.norm(made, axis=1, keepdims=True), 1e-9)
            p[key] = np.concatenate([p[key], made.astype(p[key].dtype)])
    m = fresh[which.ravel().reshape(3, -1).T]
    out = [t[~across]]
    for k in range(3):
        turn = [k, (k + 1) % 3, (k + 2) % 3]
        two = (m[:, turn[0]] >= 0) & (m[:, turn[2]] >= 0)
        a, b, c0 = c[two][:, turn].T
        x, y = m[two, turn[0]], m[two, turn[2]]
        out += [np.stack(q, 1) for q in ((a, x, y), (x, b, c0), (x, c0, y))]
        one = (m[:, turn[0]] >= 0) & (m[:, turn[1]] < 0) & (m[:, turn[2]] < 0)
        a, b, c0 = c[one][:, turn].T
        x = m[one, turn[0]]
        out += [np.stack((a, x, c0), 1), np.stack((x, b, c0), 1)]
    p["index"] = np.concatenate(out)
    return p


def hem(lid, end):
    """The bonnet with its free edges as they are pressed, rounded off and turned down by a centimetre: without them the sheet that stands up before the driver has no thickness. Not at the hinges."""
    unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    begin = np.cumsum([0] + [len(p["position"]) for p in lid])
    position = np.concatenate([p["position"] for p in lid])
    _, same = np.unique(np.round(position / 2e-4).astype(np.int64), axis=0, return_inverse=True)
    ways = np.concatenate([np.concatenate([p["index"][:, [0, 1]], p["index"][:, [1, 2]], p["index"][:, [2, 0]]]) + o for p, o in zip(lid, begin)])
    _, which, times = np.unique(np.sort(same.ravel()[ways], axis=1), axis=0, return_inverse=True, return_counts=True)
    free = ways[times[which.ravel()] == 1]
    free = free[position[free].mean(1)[:, 2] < end - 0.03]
    made = []
    for p, o in zip(lid, begin):
        edges = free[(free[:, 0] >= o) & (free[:, 0] < o + len(p["position"]))] - o
        if len(edges):
            used, e = np.unique(edges, return_inverse=True)
            e, n, k, m = e.reshape(-1, 2), p["normal"][used], len(used), len(p["position"])
            across = np.cross(p["position"][edges[:, 1]] - p["position"][edges[:, 0]], p["normal"][edges].mean(1))      # away from the sheet
            side = np.zeros((k, 3))
            np.add.at(side, e[:, 0], across)
            np.add.at(side, e[:, 1], across)
            side = unit(side)
            normal = p["normal"].copy()
            normal[used] = unit(n + 0.6 * side)
            rows = [(p["position"][used], unit(0.6 * n + side)), (p["position"][used] + 0.0012 * side - 0.004 * n, unit(0.2 * n + side)), (p["position"][used] - HEM * n, side)]
            p = {**p, "position": np.concatenate([p["position"]] + [r[0] for r in rows]).astype(p["position"].dtype), "normal": np.concatenate([normal] + [r[1] for r in rows]).astype(p["normal"].dtype),
                 **{key: np.concatenate([p[key]] + [p[key][used]] * 3) for key in ("uv0", "uv1", "colour") if p[key] is not None}}
            strips = [np.stack(t, 1) for r in (0, 1) for a, b, c, d in ((m + r * k + e[:, 0], m + r * k + e[:, 1], m + (r + 1) * k + e[:, 0], m + (r + 1) * k + e[:, 1]),) for t in ((b, a, c), (b, c, d))]
            p["index"] = np.concatenate([p["index"]] + strips).astype(p["index"].dtype)
        made.append(p)
    return made


def bonnet(front, lines):
    """The shell ahead of the windscreen without its bonnet, the bonnet with an underside of its own, and how high it stands (a function of z)."""
    ahead, behind, start, end = lines
    slope = (behind - ahead) / (end - start)
    for normal, offset in (((1, 0, -slope), ahead - slope * start), ((-1, 0, -slope), ahead - slope * start), ((0, 0, 1), start), ((0, 0, 1), end)):
        front = [cut(p, normal, offset) for p in front]
    middle = [p["position"][p["index"]].mean(1) for p in front]
    up = [p["normal"][p["index"]].mean(1)[:, 1] for p in front]
    # Only the uppermost sheet: its height is looked up in a grid of 5 cm.
    inside = [(np.abs(m[:, 0]) < ahead + slope * (m[:, 2] - start)) & (m[:, 2] > start) & (m[:, 2] < end) & (n > 0.3) for m, n in zip(middle, up)]
    shape = (64, 64)
    cell = lambda m: (np.clip(((m[:, 0] + 1.6) / 0.05).astype(int), 0, 63), np.clip(((m[:, 2] - start) / 0.05).astype(int), 0, 63))
    highest = np.full(shape, -9.0)
    for m, i in zip(middle, inside):
        np.maximum.at(highest, cell(m[i]), m[i, 1])
    top = [i & (m[:, 1] > highest[cell(m)] - 0.05) for m, i in zip(middle, inside)]
    left = [take(p, ~t) for p, t in zip(front, top) if (~t).any()]
    lid = [finer(take(p, t), None, lambda middle, box: np.full(len(middle), LID)) for p, t in zip(front, top) if t.any()]
    # The underside: the same sheet turned over, eight millimetres down but for its rim.
    under = {"position": np.concatenate([p["position"] for p in lid]), "normal": -np.concatenate([p["normal"] for p in lid])}
    begin = np.cumsum([0] + [len(p["position"]) for p in lid])
    index = np.concatenate([p["index"] + o for p, o in zip(lid, begin)])
    _, same = np.unique(np.round(under["position"] / 2e-4).astype(np.int64), axis=0, return_inverse=True)
    same = same.ravel()
    edges, times = np.unique(np.sort(np.concatenate([same[index][:, [0, 1]], same[index][:, [1, 2]], same[index][:, [2, 0]]]), axis=1), axis=0, return_counts=True)
    rim = np.isin(same, edges[times == 1])
    under["position"] = under["position"] + under["normal"] * np.where(rim, 0.0, 0.008)[:, None]
    ribs = 0.030 + 0.018 * (np.sin(under["position"][:, 0] * 21.0) * np.sin(under["position"][:, 2] * 17.0) > 0.2)
    lid.append({**under, "uv0": np.zeros((len(ribs), 2), np.float32), "uv1": None, "colour": np.c_[np.repeat(ribs[:, None], 3, 1), np.zeros(len(ribs))].astype(np.float32), "index": index[:, ::-1], "material": "Crash_Innards"})
    # The seal along its rear edge: the sheet comes up ahead of the bulkhead, and from the seat daylight would show in the gap between the two.
    rear = np.concatenate([p["position"] for p in lid[:-1]])
    rear = rear[rear[:, 2] > end - 0.05]
    xs = np.linspace(rear[:, 0].min() + 0.01, rear[:, 0].max() - 0.01, 41)
    ys = np.array([rear[np.argsort(np.abs(rear[:, 0] - x))[:8], 1].max() for x in xs])
    downs = np.array([0.004, 0.045, 0.09, 0.14])
    seal = np.stack([np.repeat(xs, 4), np.repeat(ys, 4) - np.tile(downs, 41), np.full(164, end - 0.012)], 1).astype(np.float32)
    q = (np.arange(40)[:, None] * 4 + np.arange(3)).ravel()
    lid.append({"position": seal, "normal": np.tile(np.float32([[0.0, 0.0, 1.0]]), (164, 1)), "uv0": np.zeros((164, 2), np.float32), "uv1": None, "colour": np.tile(np.float32([[0.013, 0.013, 0.013, 0.0]]), (164, 1)),
                "index": np.concatenate([np.stack([q, q + 1, q + 5], 1), np.stack([q, q + 5, q + 4], 1)]).astype(index.dtype), "material": "Crash_Innards"})
    lid = hem(lid[:-2], end) + lid[-2:]
    along = np.concatenate([m[t] for m, t in zip(middle, top)])
    steps = np.linspace(start, end, 12)
    heights = [np.median(along[np.abs(along[:, 2] - z) < 0.06][:, 1]) if (np.abs(along[:, 2] - z) < 0.06).any() else np.median(along[:, 1]) for z in steps]
    return left, lid, lambda z: float(np.interp(z, steps, heights))


def take(p, triangles):
    """Part of a primitive, its vertices numbered anew."""
    used, index = np.unique(p["index"][triangles], return_inverse=True)
    made = {key: None if p[key] is None else p[key][used] for key in FIELDS}
    return {**made, "index": index.reshape(-1, 3), "material": p["material"]}


def panes(low, high, area, box, screen, foot):
    """What each piece of the glass is: a lens, or a pane of the windscreen, the rear window or a side. Ahead of the windscreen's foot there are only lamps, however far their covers sweep up the wing."""
    kinds = []
    for q in range(len(area)):
        middle, size = (low[q] + high[q]) / 2, high[q] - low[q]
        if area[q] < 0.035 or max(size) < 0.25 or high[q][2] < foot:
            kinds.append("lens")
        elif size[0] > 0.75:
            kinds.append("screen" if middle[2] < screen else "rear")
        elif abs(middle[0]) > 0.35:
            kinds.append("left" if middle[0] < 0 else "right")
        else:
            kinds.append("rear")
    return kinds


def model(key):
    """The car's file: the photographed country's (cars_prepare.py), or for a car that has not been made anew yet the one that build_scene.py imports."""
    if key in HEAVY:
        return os.path.join(IMPORT, "World", "Heavy", f"{key}.glb")
    made = os.path.join(IMPORT, "World", "Cars", f"car_{key}.glb")
    return made if os.path.exists(made) else os.path.join(IMPORT, f"car_{key}.glb")


def prepare(key):
    doc, blob = load(model(key))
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
    lines = BONNETS.get(key, (0.68 * box[1][0], 0.72 * box[1][0], box[0][2] + 0.14, cowl - 0.08))
    front, lid, height = bonnet(front, lines)
    add("front", front)
    add("bonnet", lid)
    under = innards(min(lines[1] + 0.05, box[1][0] - 0.12), box[0][1], box[0][2] + 0.05, cowl - 0.03, height, engine=key not in ("flat12", "v8", "458"))
    inside(under, front + lid + [take(p, ahead(p)) for p in (fine(take(p, home[piece] >= 0)) for p, piece in zip(body, of) if (home[piece] >= 0).any()) if ahead(p).any()])
    add("innards", [{**{k: v.astype(np.float32) if k != "index" else v for k, v in under.items()}, "uv0": np.zeros((len(under["position"]), 2), np.float32), "uv1": None, "material": "Crash_Innards"}])
    add("rest", [take(p, ~ahead(p)) for p in rest if (~ahead(p)).any()] + [fine(p) for p in read(doc, blob, "Mdl_Blockers", root)])
    for k in range(len(parts)):
        add(f"part_{k}", [fine(take(p, home[piece] == k)) for p, piece in zip(body, of) if (home[piece] == k).any()])
    # The panes: a piece of glass is told by its size and place; the windscreen is ahead of the eyes.
    glass = windows(doc, blob, root)
    eye = (root @ worlds[names.index("Eye")])[:3, 3]
    of, count = pieces(glass)
    sheets = measure(glass, of, count)
    kinds = panes(*sheets, box, eye[2] + 0.25, cowl)
    kinds = [k if k != "lens" else "lens_front" if sheets[0][q][2] < (box[0][2] + box[1][2]) / 2 else "lens_rear" for q, k in enumerate(kinds)]
    for kind in ("screen", "rear", "left", "right", "lens_front", "lens_rear"):
        chosen = np.array([k == kind for k in kinds])
        made = [fine(take(p, chosen[piece])) for p, piece in zip(glass, of) if chosen[piece].any()]
        if made:
            add(kind if kind.startswith("lens") else f"pane_{kind}", made)
    out = os.path.join(IMPORT, "World", "Crash")
    os.makedirs(out, exist_ok=True)
    writer.save(os.path.join(out, f"crash_{key}.glb"))
    sizes = [f"{k}:{'x'.join(f'{v * 100:.0f}' for v in (high[p].max(0) - low[p].min(0)))}@{','.join(f'{v:.1f}' for v in ((high[p].max(0) + low[p].min(0)) / 2))}" for k, p in enumerate(parts)]
    print(f"{key}: {total[0]:,} vertices, {total[1]:,} triangles (the model has {sum(len(p['index']) for p in body):,}); {len(parts)} parts [cm, at m]: {' '.join(sizes)}; panes: "
          f"{', '.join(f'{kinds.count(k)} {k}' for k in sorted(set(kinds)))}", flush=True)


def prepare_heavy(key):
    """No bonnet to fold, no parts to lose: the body with its big panes, and the lamps' glass at either end."""
    doc, blob = load(model(key))
    root = np.linalg.inv(world_matrices(doc)[0][[n.get("name") for n in doc["nodes"]].index("PlayerCar")])
    body, glass = read(doc, blob, "Mdl_Body", root), windows(doc, blob, root)
    box = (np.min([p["position"].min(0) for p in body], 0), np.max([p["position"].max(0) for p in body], 0))
    fine = lambda p: finer(p, box, length_heavy)
    lens = [p for p in glass if p["material"] == "GLP_Lens"]
    writer, total = glb.Writer(), 0
    end = lambda p: p["position"][p["index"]][..., 2].mean(1) < (box[0][2] + box[1][2]) / 2
    for name, primitives in (("rest", [fine(p) for p in body] + [p for p in glass if p["material"] != "GLP_Lens"]), ("lens_front", [take(p, end(p)) for p in lens]), ("lens_rear", [take(p, ~end(p)) for p in lens])):
        primitives = [dict(p) for p in primitives if len(p["index"])]
        for p in primitives:
            n = len(p["position"])
            colour = np.ones((n, 4), np.float32) if p["colour"] is None else p["colour"].astype(np.float32)
            colour = np.c_[colour, np.ones(n, np.float32)] if colour.shape[1] == 3 else colour.copy()
            colour[0, :3] *= 0.996      # never the same one all over (add, above)
            p.update(colour=colour, uv0=np.zeros((n, 2), np.float32) if p["uv0"] is None else p["uv0"])
            p.pop("uv1")
            total += n
        if primitives:
            writer.mesh(name, primitives)
    writer.save(os.path.join(IMPORT, "World", "Crash", f"crash_{key}.glb"))
    print(f"{key}: {total:,} vertices", flush=True)


def inside(under, shell, margin=0.045):
    """The engine bay pressed in until all of it stands inside the car's skin as that is seen from above and from ahead: noses are round and low, and the inner wings' corners stood out beside
    them once they were pushed flat, or through the bonnet before."""
    cell = 0.04
    points = [p["position"][p["index"]].astype(float) for p in shell if len(p["index"])]
    points = np.concatenate([np.concatenate([t.reshape(-1, 3), t.mean(1), (t[:, 0] + t[:, 1]) / 2, (t[:, 1] + t[:, 2]) / 2, (t[:, 2] + t[:, 0]) / 2]) for t in points])
    p = under["position"]
    for axes, axis, sign in (((0, 2), 1, -1.0), ((0, 1), 2, 1.0)):      # from above: as high as the skin at most; from ahead: as far forward
        flat = points[:, axes]
        low = flat.min(0)
        size = np.ceil((flat.max(0) - low) / cell).astype(int) + 1
        skin = np.full(size, np.inf)
        at = ((flat - low) / cell).astype(int)
        np.minimum.at(skin, (at[:, 0], at[:, 1]), sign * points[:, axis])
        while np.isinf(skin).any():      # where nothing stands: what stands beside it
            wide = np.pad(skin, 1, constant_values=np.inf)
            near = np.min([wide[:-2, 1:-1], wide[2:, 1:-1], wide[1:-1, :-2], wide[1:-1, 2:]], 0)
            skin = np.where(np.isinf(skin), near, skin)
        # The outermost skin within a hand's breadth is a rib or a lamp's rim now and then: the innermost of the neighbours counts.
        wide = np.pad(skin, 1, mode="edge")
        skin = np.max([wide[a:a + size[0], b:b + size[1]] for a in range(3) for b in range(3)], 0)
        at = np.clip(((p[:, axes] - low) / cell).astype(int), 0, size - 1)
        v = sign * p[:, axis]
        p[:, axis] = sign * np.maximum(v, np.minimum(skin[at[:, 0], at[:, 1]] + margin, v.max()))


# A tree that goes into the replay: from how high up nobody sees its boughs any more (m), how much of a bough is left, and the wood's slots.
BOUGHS, LEFT, DEAD_WOOD = 7.0, (0.15, 0.35), "W_Conifer_BarkDead"


def prisms(lines, radii, colour, sides=3):
    """Thin wood: every line (n, k, 3) with its radii (n, k) as a prism that ends in a point."""
    n, k = lines.shape[:2]
    way = np.gradient(lines, axis=1)
    way /= np.maximum(np.linalg.norm(way, axis=2, keepdims=True), 1e-9)
    up = np.where(np.abs(way[:, :1, 1:2]) < 0.9, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    u = np.cross(up, way)
    u /= np.maximum(np.linalg.norm(u, axis=2, keepdims=True), 1e-9)
    v = np.cross(way, u)
    turn = 2.0 * np.pi * np.arange(sides + 1) / sides
    out = u[:, :, None] * np.cos(turn)[None, None, :, None] + v[:, :, None] * np.sin(turn)[None, None, :, None]
    position = (lines[:, :, None] + out * radii[:, :, None, None]).reshape(-1, 3)
    along = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(lines, axis=1), axis=2), axis=1)], 1)
    uv = np.stack([np.broadcast_to(np.arange(sides + 1) / sides * 0.08, (n, k, sides + 1)), np.broadcast_to(along[:, :, None], (n, k, sides + 1))], -1).reshape(-1, 2)
    i, j = np.meshgrid(np.arange(k - 1), np.arange(sides), indexing="ij")
    a = (i * (sides + 1) + j).ravel()
    one = np.concatenate([np.stack([a, a + 1, a + sides + 2], 1), np.stack([a, a + sides + 2, a + sides + 1], 1)])
    index = (one[None] + (np.arange(n) * k * (sides + 1))[:, None, None]).reshape(-1, 3)
    shade = np.repeat(colour, k * (sides + 1), axis=0)
    return {"position": position, "normal": out.reshape(-1, 3), "uv0": uv, "uv1": np.tile([0.5, 0.0], (len(position), 1)), "colour": shade, "index": index}


def bare(name, chance):
    """One conifer without its live boughs. Its wood's file holds the stem and one tube a bough, every one a piece of its own; needles and twigs are the leaves' file. With the leaves away the wreck stood
    beside a hat stand of two dozen smooth rods (0.97). What leans over a car that has run into a pine are grey dead boughs, broken off short, that fork every hand's breadth: photographs
    (ref/conifer/inat_lodge). So each bough is cut to a sixth or a third of its length, goes grey, and carries dead twigs."""
    doc, blob = load(os.path.join(IMPORT, "World", "Conifer", "split", f"{name}.glb"))
    p = doc["meshes"][0]["primitives"][0]
    a = p["attributes"]
    wood = {key: read_accessor(doc, blob, a[semantic]).astype(np.float64) for key, semantic in (("position", "POSITION"), ("normal", "NORMAL"), ("uv0", "TEXCOORD_0"), ("uv1", "TEXCOORD_1"), ("colour", "COLOR_0"))}
    wood["index"], wood["material"] = read_accessor(doc, blob, p["indices"]).reshape(-1, 3).astype(np.int64), doc["materials"][p["material"]]["name"]
    (piece,), count = pieces([wood])
    position, index = wood["position"], wood["index"]
    corners = position[index]
    low, high = np.full(count, np.inf), np.full(count, -np.inf)
    np.minimum.at(low, piece, corners[..., 1].min(1))
    np.maximum.at(high, piece, corners[..., 1].max(1))
    top = high.max()
    stems = high - low > 0.35 * top
    stem = np.unique(index[stems[piece]])
    # The stem's middle and its thickness, by height.
    at = np.arange(-0.3, top + 0.2, 0.2)
    slot = np.clip(np.searchsorted(at, position[stem, 1]) - 1, 0, len(at) - 1)
    full = np.bincount(slot, minlength=len(at)) > 0
    line = np.stack([np.interp(at, at[full], (np.bincount(slot, position[stem, c], len(at))[full] / np.bincount(slot, minlength=len(at))[full])) for c in (0, 2)], 1)
    from_line = lambda q: np.linalg.norm(q[:, [0, 2]] - np.stack([np.interp(q[:, 1], at, line[:, c]) for c in (0, 1)], 1), axis=1)
    thick = np.interp(at, at[full], np.bincount(slot, from_line(position[stem]), len(at))[full] / np.bincount(slot, minlength=len(at))[full])
    out = [{**{k: v for k, v in wood.items() if k != "index"}, "index": index[stems[piece]]}]
    grey, live = [], []
    lines, radii = [], []

    def twig(foot, way, long, wide, forks):
        """A dead twig: bent, thinning to a point, with smaller ones on it."""
        steps, here, going = [foot], foot, way / np.linalg.norm(way)
        for _ in range(3):
            going = going + chance.normal(0.0, 0.32, 3) + (0.0, -0.06, 0.0)
            going /= np.linalg.norm(going)
            here = here + going * long / 3.0
            steps.append(here)
        lines.append(np.array(steps))
        radii.append(wide * np.array([1.0, 0.72, 0.46, 0.12]))
        for _ in range(forks):
            k = chance.uniform(0.6, 2.8)
            foot2 = steps[int(k)] + (steps[int(k) + 1] - steps[int(k)]) * (k % 1.0)
            twig(foot2, going + chance.normal(0.0, 0.8, 3), long * chance.uniform(0.25, 0.60), wide * 0.55, 0)

    for bough in np.flatnonzero(~stems):
        mine = index[piece == bough]
        used, back = np.unique(mine, return_inverse=True)
        q = position[used]
        away = from_line(q)
        foot = q[away <= np.quantile(away, 0.06)].mean(0)
        s = np.linalg.norm(q - foot, axis=1)
        whole = s.max()
        if whole < 0.02:
            continue
        inside = np.interp(foot[1], at, thick)
        cut = inside + np.clip(chance.uniform(*LEFT) * whole, 0.07, 0.75)
        if cut < whole - 0.02:
            near = lambda lo, hi: q[(s >= lo) & (s <= hi)]
            here, there = near(cut - 0.30, cut), near(cut, cut + 0.30)
            way = (there.mean(0) if len(there) else q[s.argmax()]) - (here.mean(0) if len(here) else foot)
            way /= max(np.linalg.norm(way), 1e-9)
            beyond = s > cut
            faces = back.reshape(-1, 3)
            keep = ~beyond[faces].all(1)
            rim = np.unique(faces[keep][beyond[faces[keep]]])
            jag = chance.uniform(-0.012, 0.020, len(q))
            q[rim] -= way * (s[rim] - cut - jag[rim])[:, None]
            # A bough thins out: where it is broken off it is as thick as it was there.
            faces = faces[keep]
            part = {k: wood[k][used] for k in FIELDS}
            part["position"], part["index"] = q, faces
            if len(rim) > 2:
                middle = q[rim].mean(0)
                side = np.cross(way, (0.0, 1.0, 0.0) if abs(way[1]) < 0.9 else (1.0, 0.0, 0.0))
                side /= np.linalg.norm(side)
                order = rim[np.argsort(np.arctan2((q[rim] - middle) @ np.cross(way, side), (q[rim] - middle) @ side))]
                n = len(q)
                part = {k: np.concatenate([v, v[order], v[order[:1]]]) if k in FIELDS else v for k, v in part.items()}
                part["position"][-1] = middle - way * 0.006
                part["normal"][n:] = way
                ring = n + np.arange(len(order))
                part["index"] = np.concatenate([faces, np.stack([ring, np.roll(ring, -1), np.full(len(ring), n + len(order))], 1)])
        else:
            way = q[s.argmax()] - foot
            way /= max(np.linalg.norm(way), 1e-9)
            cut, part = whole, {**{k: wood[k][used] for k in FIELDS}, "index": back.reshape(-1, 3)}
        (grey if foot[1] < BOUGHS else live).append(part)
        if foot[1] > BOUGHS or cut < inside + 0.03:
            continue
        # Dead twigs: one a hand's breadth, and what is left of the bough beyond the break.
        middle = lambda t: q[np.abs(s - t) <= max(0.06, np.partition(np.abs(s - t), min(5, len(s) - 1))[min(5, len(s) - 1)])].mean(0)
        for t in np.arange(inside + 0.05, cut, 0.075):
            t = min(t + chance.uniform(-0.03, 0.03), cut)
            aside = chance.normal(0.0, 1.0, 3)
            aside -= way * (aside @ way)
            twig(middle(t), way * chance.uniform(0.2, 1.0) + aside / np.linalg.norm(aside) * chance.uniform(0.6, 1.3), chance.uniform(0.10, 0.46), chance.uniform(0.0026, 0.0044), int(chance.integers(1, 4)))
        for _ in range(int(chance.integers(1, 3))):
            twig(middle(cut), way + chance.normal(0.0, 0.35, 3), chance.uniform(0.12, 0.50), chance.uniform(0.0035, 0.0060), int(chance.integers(2, 4)))
    # What broke off right at the stem.
    for _ in range(int(9 * min(top - 1.0, BOUGHS))):
        y, turn = chance.uniform(0.35, min(top - 0.6, BOUGHS)), chance.uniform(0.0, 2.0 * np.pi)
        out_ = np.array([np.cos(turn), chance.uniform(-0.25, 0.35), np.sin(turn)])
        foot = np.array([np.interp(y, at, line[:, 0]), y, np.interp(y, at, line[:, 1])]) + out_ * (1, 0, 1) * np.interp(y, at, thick) * 0.85
        twig(foot, out_, chance.uniform(0.05, 0.24), chance.uniform(0.0030, 0.0075), int(chance.integers(0, 2)))

    def joined(parts, material):
        start = np.cumsum([0] + [len(q["position"]) for q in parts])
        return [{**{k: np.concatenate([q[k] for q in parts]) for k in FIELDS}, "index": np.concatenate([q["index"] + o for q, o in zip(parts, start)]), "material": material}] if parts else []

    n = len(lines)
    lines, radii = np.array(lines), np.array(radii)
    # Three sides a twig, and one set of coordinates: the bark reads no more, and fourteen trees go into the package.
    shade = np.stack([chance.random(n), np.clip(lines[:, 0, 1] / top, 0.0, 1.0), np.zeros(n), chance.uniform(0.75, 1.0, n)], 1)
    out += joined(live, wood["material"]) + joined(grey + [prisms(lines, radii, shade)], DEAD_WOOD)
    for part in out:
        part.pop("uv1", None)
    return out, n


LIMB_CELLS, LIMB_CELL, LIMB_BAND = 24, 0.40, (0.40, 1.50)      # GlpCrash.cpp, ChooseStand


def limbs():
    """Where the wood of a broadleaved tree stands at a car's height, for the place of the replay's camera: a low limb or a second stem of the very tree the car has met lay across bonnet, windscreen and
    driver (0.97). Import/World/Crash/limbs.json: by the name of the wood a square of cells round the foot in the frame the engine gives the mesh, row by row along its x, and in each as a hex digit
    the root of the share that the wood takes of a look through it (a quarter of its surface, as of all round things, over the cell's side). Trees with nothing but a stem there are left out."""
    told = {}
    for path in sorted(glob.glob(os.path.join(IMPORT, "World", "Woody", "split", "woody_*_wood.glb"))):
        name = os.path.splitext(os.path.basename(path))[0]
        if "_sapling_" in name or "_willow_" in name:      # they go like a bush
            continue
        doc, blob = load(path)
        worlds, _ = world_matrices(doc)
        cells = np.zeros((LIMB_CELLS, LIMB_CELLS))
        for i, node in enumerate(doc["nodes"]):
            for primitive in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node and i in worlds else ():
                at = read_accessor(doc, blob, primitive["attributes"]["POSITION"]).astype(float) @ worlds[i][:3, :3].T + worlds[i][:3, 3]
                corner = at[read_accessor(doc, blob, primitive["indices"]).reshape(-1, 3).astype(int)]
                middle, area = corner.mean(1), 0.5 * np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1)
                cell = np.floor(middle[:, [0, 2]] / LIMB_CELL + LIMB_CELLS / 2).astype(int)
                here = (middle[:, 1] > LIMB_BAND[0]) & (middle[:, 1] < LIMB_BAND[1]) & ((cell >= 0) & (cell < LIMB_CELLS)).all(1)
                np.add.at(cells, (cell[here, 0], cell[here, 1]), area[here] / 4.0 / (LIMB_CELL * (LIMB_BAND[1] - LIMB_BAND[0])))
        digit = np.round(15.0 * np.sqrt(np.minimum(cells, 1.0))).astype(int)
        away = np.hypot(*((np.indices(digit.shape) + 0.5 - LIMB_CELLS / 2) * LIMB_CELL))
        if (digit[away > 0.8] > 1).any():
            told[name] = "".join(f"{d:x}" for d in digit.ravel())
    with open(os.path.join(IMPORT, "World", "Crash", "limbs.json"), "w", encoding="utf-8") as out:
        json.dump(told, out, indent=1)
    print(f"low limbs: {', '.join(told)}", flush=True)


def trees():
    """The conifers as the replay shows the one that was run into (GlpCrash.cpp, ClearView), one mesh for each of the level's: <its wood's name>_bare. The level dresses them in the bark that the
    standing trees wear (crash.py, trees)."""
    writer = glb.Writer()
    for path in sorted(glob.glob(os.path.join(IMPORT, "World", "Conifer", "split", "conifer_*_wood.glb"))):
        name = os.path.splitext(os.path.basename(path))[0]
        if "_young_" in name:      # it goes like a bush
            continue
        made, twigs = bare(name, np.random.default_rng(sum(name.encode())))
        writer.mesh(f"{name}_bare", made)
        print(f"{name}_bare: {sum(len(p['index']) for p in made):,} triangles, {twigs} dead twigs", flush=True)
    writer.save(os.path.join(IMPORT, "World", "Crash", "crash_trees.glb"))
    limbs()


def main():
    keys = sys.argv[1:]
    if "trees" in keys:
        trees()
        keys.remove("trees")
        if not keys:
            return
    if not keys:
        made = lambda k: os.path.join(IMPORT, "World", "Crash", f"crash_{k}.glb")
        cars = {k: model(k) for k in sorted({os.path.basename(p)[4:-4] for p in glob.glob(os.path.join(IMPORT, "World", "Cars", "car_*.glb")) + glob.glob(os.path.join(IMPORT, "car_*.glb"))})}
        cars.update({k: model(k) for k in HEAVY if os.path.exists(model(k))})
        newest = lambda p: max(os.path.getmtime(p), os.path.getmtime(os.path.abspath(__file__)))
        keys = [k for k, p in cars.items() if not os.path.exists(made(k)) or os.path.getmtime(made(k)) < newest(p)]
    for key in keys:
        (prepare_heavy if key in HEAVY else prepare)(key)


if __name__ == "__main__":
    main()
