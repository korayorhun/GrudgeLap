"""Where the fences, the power poles, their wires, the marker posts, the railway, the hay, the tilled fields and the ranches' small things stand: tables in the
scatter's form (scatter.py), made from the export's own placements, the physics' (Import/World/Data) and the plan's (plan.py).

Usage: python place.py <Import folder> (reads track.json, track.glb, World/Data, World/Terrain, World/Plan; writes World/Scatter and World/Built)

The export stretches its 3 m fence bays to follow the road's offset curves (0.36 to 1.49 times); here the bays keep their length and the line is cut anew.
Also writes the 8 x 8 stand-in maps for materials that do without one.
"""
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.spatial import cKDTree

import rural_bays
import rural_ground
import rural_left
import rural_lines
import rural_parked
import rural_trodden
import rural_wayside
import steel_barricades

BAY = 3.0
CROSSING, LINE = 1640.0, (-344.5, 174.0)   # OriginalInspiredTrack.CrossingDistance on the Speed route; Train.LineFrom and LineTo
RAIL = 2.4                                 # a module of track
EXPORTED, NEAR = 32.0, (22.0, 16.5)        # metres from the road's middle to a fence: in the export, and here (buck and rail, wire)


def read_glb(path):
    """The document of a .glb and its scene's top nodes with their children."""
    with open(path, "rb") as f:
        f.seek(12)
        length, _ = struct.unpack("<II", f.read(8))
        doc = json.loads(f.read(length))
    return doc, doc["nodes"]


def size_of(doc, node):
    """The largest extent of a node's mesh, metres."""
    box = doc["accessors"][doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
    return max(b - a for a, b in zip(box["min"], box["max"]))


def crossing_frame(data):
    """The road's frame where the railway crosses it, by column name (the simulation's axes, z north)."""
    world = json.load(open(os.path.join(data, "world.json")))
    columns = world["frames"]["columns"]
    frames = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(columns))
    speed = frames[frames[:, 0] == [p["name"] for p in world["paths"]].index("Speed")]
    return dict(zip(columns, speed[np.argmin(np.abs(speed[:, columns.index("distance")] - CROSSING))]))


def railway_line(data):
    """Where the railway crosses the road and the way it runs, the road's lateral there: (x, z south) each."""
    at = crossing_frame(data)
    return (at["x"], -at["z"]), (at["lx"], -at["lz"])


def crossings(line, far, path):
    """Where a path crosses a line of points: metres along the line (far: its points' own)."""
    found = []
    for p, q in zip(path, path[1:]):
        a, d = line[:-1], np.diff(line, axis=0)
        e = q - p
        cross = d[:, 0] * e[1] - d[:, 1] * e[0]
        with np.errstate(divide="ignore", invalid="ignore"):
            s = ((p[0] - a[:, 0]) * e[1] - (p[1] - a[:, 1]) * e[0]) / cross
            t = ((p[0] - a[:, 0]) * d[:, 1] - (p[1] - a[:, 1]) * d[:, 0]) / cross
        for i in np.flatnonzero((np.abs(cross) > 1e-9) & (s >= 0) & (s < 1) & (t >= 0) & (t < 1)):
            found.append(float(far[i] + s[i] * (far[i + 1] - far[i])))
    return found


def nearer(line, target, routes):
    """A fence the export strung EXPORTED metres beside a road, strung target metres beside it instead, as the pieces that stand beside that road. From the road a right of way in this country is some twenty
    metres wide on either side, often less: at thirty-two the posts hardly went by. routes: the points of every way round, in order, each with how far it banks (0 to 1): beside a banked bend the fence stays
    outside its bank, where it was."""
    def along(route):
        """The route's point each of the line's points stands beside. Where two roads meet the nearest one may be the other road's: from the first sure one on only the next few metres are looked at."""
        d = np.linalg.norm(line[:, None] - route[None, :, :2], axis=2)
        best = np.abs(d.min(1) - EXPORTED)
        start = int(np.argmin(best))
        found = np.zeros(len(line), int)
        found[start] = int(np.argmin(d[start]))
        for steps in (range(start + 1, len(line)), range(start - 1, -1, -1)):
            last = found[start]
            for i in steps:
                low = max(last - 12, 0)
                last = found[i] = low + int(np.argmin(d[i, low:last + 13]))
        far = d[np.arange(len(line)), found]
        beside = (far > 0.75 * EXPORTED) & (far < EXPORTED + 1.5)      # measured level, a banked road's own thirty-two metres are fewer
        return beside.mean(), found, far, beside
    chosen = max(range(len(routes)), key=lambda i: along(routes[i])[0])
    share, found, far, beside = along(routes[chosen])
    if share < 0.6:
        return [line]
    foot = routes[chosen][found]
    moved = foot[:, :2] + (line - foot[:, :2]) * ((target + (far - target) * foot[:, 2]) / far)[:, None]
    cuts = np.flatnonzero(np.diff(np.r_[False, beside, False].astype(int)))
    return [moved[a:b] for a, b in zip(cuts[::2], cuts[1::2]) if b - a > 1]


def main():
    source = sys.argv[1]
    data, terrain, out, built = (os.path.join(source, "World", f) for f in ("Data", "Terrain", "Scatter", "Built"))
    rng = np.random.default_rng(1989)
    entries = json.load(open(os.path.join(source, "track.json")))["instanced"]
    ground = np.load(os.path.join(terrain, "heights.npz"))["drawn"]
    half = (ground.shape[0] - 1) // 2
    os.makedirs(out, exist_ok=True)
    os.makedirs(built, exist_ok=True)
    counts = {}

    def height(x, z):
        i, j = min(max(x + half, 0.0), 2 * half - 1e-3), min(max(z + half, 0.0), 2 * half - 1e-3)
        a, b = int(i), int(j)
        u, v = i - a, j - b
        return float((ground[b, a] * (1 - u) + ground[b, a + 1] * u) * (1 - v) + (ground[b + 1, a] * (1 - u) + ground[b + 1, a + 1] * u) * v)

    def write(name, rows):
        np.array(rows, np.float32).reshape(-1, 9).tofile(os.path.join(out, f"{name}.f32"))
        counts[name] = len(rows)

    world = json.load(open(os.path.join(data, "world.json")))
    plan = np.load(os.path.join(source, "World", "Plan", "plan.npz"))
    road = plan["road"]                                     # metres to the asphalt's edge
    middle, way = railway_line(data)

    def layer(name, x, z):
        """A layer of the plan at a point (x east, z south)."""
        if isinstance(name, str) and name not in plan_layers:
            plan_layers[name] = plan[name]                  # the file unpacks a layer anew each time it is asked
        a = plan_layers[name] if isinstance(name, str) else name
        return float(a[int(round(np.clip(z + 1100, 0, 2200))), int(round(np.clip(x + 1100, 0, 2200)))])
    plan_layers = {}
    # What stands in a fence's or a small thing's way: centre and half width, metres.
    solid = [(p["position"][0], -p["position"][2], {"Tree": 0.7, "Sign": 0.8, "Cow": 1.5}.get(p["kind"], math.hypot(p["size"][0], p["size"][2]) / 2 + 0.5))
             for p in world["props"] if p["kind"] not in ("Field", "Flowers", "Gate", "Signpost")]
    solid += [(t["x"], -t["z"], 0.5) for t in json.load(open(os.path.join(source, "World", "Plan", "trees.json")))["trees"]]
    solid += [(t[9], t[11], 0.45) for e in entries if e["group"] == "PowerLines" for t in e["transforms"]]
    solid = np.array(solid)
    trunks = cKDTree(solid[:, :2])

    def free(x, z, room=0.3):
        """Nothing solid within room metres of a point."""
        return all(math.hypot(x - solid[i, 0], z - solid[i, 1]) > solid[i, 2] + room for i in trunks.query_ball_point((x, z), 14.0 + room))

    # ---- fences: the runs that meet are one line; each line is of one kind. The export left bays out at roads, trees and buildings: a run ends there,
    # but for the short gaps nothing stands in any more.
    runs = []
    for e in entries:
        if e["group"] == "Fences":
            t = np.array(e["transforms"], float)
            starts, ends = t[:, [9, 11]], t[:, [9, 11]] + t[:, [0, 2]] * BAY
            whole = [0]
            for i, (a, b) in enumerate(zip(ends[:-1], starts[1:])):
                gap = np.linalg.norm(b - a)
                if gap > 0.6 and not (gap < 13.0 and all(free(*(a + (b - a) * f)) and layer(road, *(a + (b - a) * f)) > 4.0 for f in np.linspace(0, 1, 9))):
                    whole.append(i + 1)
            whole.append(len(t))
            runs += [np.vstack([starts[a:b], ends[b - 1]]) for a, b in zip(whole, whole[1:]) if b - a > 1]
    lines = []
    left = list(range(len(runs)))
    while left:
        line = runs[left.pop(0)]
        grown = True
        while grown:
            grown = False
            for i in list(left):
                if np.linalg.norm(runs[i][0] - line[-1]) < 1.6:
                    line, grown = np.vstack([line, runs[i]]), True
                elif np.linalg.norm(runs[i][-1] - line[0]) < 1.6:
                    line, grown = np.vstack([runs[i], line]), True
                else:
                    continue
                left.remove(i)
        lines.append(line)
    columns = world["frames"]["columns"]
    frames = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(columns))
    ways = {p["name"]: np.abs(frames[frames[:, 0] == i][:, [columns.index("x"), columns.index("z"), columns.index("ly")]] * (0.0, 0.0, 1.0)) + frames[frames[:, 0] == i][:, [columns.index("x"), columns.index("z"), 0]] * (1.0, -1.0, 0.0)
            for i, p in enumerate(world["paths"])}
    routes = [np.vstack([ways["Common"], ways[middle_part], ways["Final"]]) for middle_part in ("Speed", "Stunt")]
    for route in routes:                                   # a row a metre: the fence draws away from the road over some thirty metres before the bank and comes back after it
        route[:, 2] = gaussian_filter1d(maximum_filter1d(np.clip((route[:, 2] - 0.04) / 0.06, 0.0, 1.0), 41), 9.0)
    lines = [(k, part) for k, line in enumerate(lines) for part in nearer(line, NEAR[k % 2], routes)]

    # Where a farm's track goes through a fence lies a cattle guard; here and there on a long line hangs a gate. The line is cut to their widths.
    drives = json.load(open(os.path.join(source, "World", "Plan", "drives.json")))["drives"]
    guards, gates, pieces = [], [], []
    for k, line in lines:
        far = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        at = lambda s: np.array([np.interp(s, far, line[:, 0]), np.interp(s, far, line[:, 1])])
        cuts = []
        for drive in drives:
            path = np.array(drive["path"])
            for s in crossings(line, far, path):
                if not any(abs(s - c) < 6.0 for c, *_ in cuts):
                    cuts.append((s, 2.45, 2.45))
                    d = at(s + 0.5) - at(s - 0.5)
                    guards.append((*at(s), math.degrees(math.atan2(d[1], d[0]))))
        for s in np.arange(rng.uniform(60.0, 160.0), far[-1] - 40.0, 330.0) if k % 2 else ():
            if not any(abs(s - c) < 14.0 for c, *_ in cuts):
                cuts.append((s, 0.0, 2.95))
                d = at(s + 2.95) - at(s)
                gates.append((*at(s), math.degrees(math.atan2(d[1], d[0]))))
        a = 0.0
        for s, before, after in sorted(cuts) + [(far[-1], 0.0, 0.0)]:
            if s - before - a > 1.5:
                inside = (far > a + 0.05) & (far < s - before - 0.05)
                pieces.append((k, np.vstack([at(a), line[inside], at(s - before)])))
            a = s + after
    small = {}                                             # the small things' tables: mesh -> rows

    def thing(name, x, z, yaw, scale=1.0, level=False, sink=0.0):
        """Sets one of the small things on the ground, tilted with it unless it stands level."""
        nx, nz = (0.0, 0.0) if level else ((height(x - 1.0, z) - height(x + 1.0, z)) / 2.0, (height(x, z - 1.0) - height(x, z + 1.0)) / 2.0)
        small.setdefault(name, []).append((x, height(x, z) - sink, z, yaw, scale, nx, nz, 0.5, 0.5))
    for x, z, yaw in guards:
        thing("cattle_guard", x, z, yaw)
    for i, (x, z, yaw) in enumerate(gates):
        thing(("gate_steel_fallen", "gate_wood", "gate_steel", "gate_wood")[i % 4], x, z, yaw, level=True)

    def open_ground(x, z):
        """No fence stands on asphalt or gravel, in a car's way beside another road, in a yard or on a forecourt, in a wood, against a trunk or a wall, nor on the rails."""
        if layer(road, x, z) < 7.5 or layer("yard", x, z) > 0.3 or layer("grove", x, z) > 0.3 or not free(x, z):
            return False
        ox, oz = x - middle[0], z - middle[1]
        along, off = ox * way[0] + oz * way[1], ox * way[1] - oz * way[0]
        return not (abs(off) < 4.0 and LINE[0] - 5.0 < along < LINE[1] + 5.0)
    tables = {"fence_buck": [], "fence_wire": [], "fence_buck_end": [], "fence_wire_end": []}
    skipped = 0

    def end(kind, x1, z1):
        """
        The post a stretch ends at, by the last bay laid. A wire fence's is braced against a second one 2.1 m back along the fence, beside its wires and on that bay's slope: turned outward the pair stood in
        the gates, and as a goal without a net at every other end. A buck fence's prop does lean outward.
        """
        _, _, _, yaw, _, nx, nz, *_ = tables[kind][-1]
        tables[kind + "_end"].append((x1, height(x1, z1), z1, *((yaw + 180.0, 1.0, nx, nz) if kind == "fence_wire" else (yaw, 1.0, 0.0, 0.0)), 0.5, 0.5))
    for k, line in pieces:
        kind = "fence_buck" if k % 2 == 0 else "fence_wire"
        far = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        n = max(1, round(far[-1] / BAY))
        cuts = np.linspace(0.0, far[-1], n + 1)
        x, z = np.interp(cuts, far, line[:, 0]), np.interp(cuts, far, line[:, 1])
        last = -1
        clear = [all(open_ground(x[i] + (x[i + 1] - x[i]) * f, z[i] + (z[i + 1] - z[i]) * f) for f in (0.0, 0.5, 1.0)) for i in range(n)]
        for i in range(n):
            if not clear[i]:
                skipped += 1
                if i > 0 and clear[i - 1]:
                    end(kind, x[i], z[i])
                continue
            dx, dz = x[i + 1] - x[i], z[i + 1] - z[i]
            length = math.hypot(dx, dz)
            h0, h1 = height(x[i], z[i]), height(x[i + 1], z[i + 1])
            # Six sound bays and a broken one now and then, never the same twice running.
            choice = 6 if rng.random() < 0.025 and last != 6 else int(rng.choice([c for c in range(6) if c != last]))
            last = choice
            if length < 1.0:      # where two runs met the line doubles back on itself
                continue
            # The bay runs along the mesh's x; its up leans along the line by the slope between its posts, never across it.
            slope = (h1 - h0) / max(length, 0.1)
            nx, nz = -slope * dx / max(length, 0.1), -slope * dz / max(length, 0.1)
            tables[kind].append((x[i], h0, z[i], math.degrees(math.atan2(dz, dx)), length / BAY, nx, nz, 0.5, (choice + 0.5) / 7.0))
        if clear[-1]:
            end(kind, x[-1], z[-1])
    # What the years did to them. Snow, cattle and rot have pushed stretches of a line over; elsewhere no post stands quite upright. A bay leans little more than the one beside it, so that the wires still run from
    # post to post, and the braced ends stand. There the wires hang slack, and more bays are down than the deal above gave. Drawn from a generator of its own: the deal stays as it was.
    worn = np.random.default_rng(9702)
    for kind, often, kinds in (("fence_wire", 30, 9), ("fence_buck", 70, 7)):
        rows = np.array(tables[kind], float)
        yaw = np.radians(rows[:, 3])
        far_ends = rows[:, [0, 2]] + np.stack([np.cos(yaw), np.sin(yaw)], 1) * (rows[:, 4] * BAY)[:, None]
        cut = np.flatnonzero(np.linalg.norm(rows[1:, [0, 2]] - far_ends[:-1], axis=1) > 0.3) + 1
        deal = np.floor(rows[:, 8] * 7).astype(int)
        for a, b in zip(np.r_[0, cut], np.r_[cut, len(rows)]):
            i = np.arange(b - a)
            lean = (4.5 if kind == "fence_wire" else 2.0) * gaussian_filter1d(worn.normal(0, 1, len(i) + 16), 2.5)[8:-8]      # degrees across the line
            over = np.zeros(len(i))
            for _ in range(worn.poisson(len(i) / often)):
                wide = worn.uniform(3.5, 8.0)      # bays to either side
                over += worn.choice((-1.0, 1.0)) * wide * (worn.uniform(0.8, 1.4) if kind == "fence_wire" else 0.5) * (0.5 + 0.5 * np.cos(np.pi * np.clip((i - worn.uniform(0, len(i))) / wide, -1, 1)))
            lean = np.radians((lean + over) * np.clip(np.minimum(i, len(i) - i) / 3.0, 0, 1))
            rows[a:b, 5] -= np.sin(yaw[a:b]) * np.tan(lean)
            rows[a:b, 6] += np.cos(yaw[a:b]) * np.tan(lean)
            for k in range(a, b):
                chance, down = worn.random(), abs(over[k - a]) > 3.0
                if deal[k] < 6 and (k == a or deal[k - 1] < 6 or deal[k - 1] < kinds - 1 and kinds == 9) and (k + 1 == b or deal[k + 1] < 6) and chance < (0.09 if down else 0.015):
                    deal[k] = kinds - 1
                elif deal[k] == 6:
                    deal[k] = kinds - 1
                elif kinds == 9 and chance > (0.55 if down else 0.90):
                    deal[k] = 6 + int(worn.random() < 0.45)
        rows[:, 8] = (deal + 0.5) / kinds
        tables[kind] = [tuple(r) for r in rows]
        print(f"{kind}: {len(rows)} bays, {int((deal == kinds - 1).sum())} down" + (f", {int((deal == 6).sum() + (deal == 7).sum())} slack" if kinds == 9 else ""))
    # The lines, their slopes and their leaning are these; which bay stands where, and how long it is, rural_bays.py says. What follows keeps to the places above, so that nothing else moves with a new deal.
    for name, rows in {**tables, **rural_bays.lay(tables, height)}.items():
        write(name, rows)
    print(f"{len(runs)} runs in {len(lines)} lines, {sum(len(v) for v in tables.values())} pieces, {skipped} bays left out at roads and rails")

    # ---- power poles with their wires, the cables to the farms and the farms' lights: a table of its own
    last = -1
    for _ in range(sum(len(e["transforms"]) for e in entries if e["group"] == "PowerLines")):      # The draws the poles once took from this generator: without them all that comes after would stand elsewhere.
        last = int(rng.choice([c for c in range(4) if c != last]))
    counts.update(rural_lines.lay(source, out, height, lambda x, z: layer(road, x, z))[0])

    # ---- the railway: modules along the train's line, planks between the rails where it meets the road
    (cx, cz), (dx, dz) = middle, way
    level = crossing_frame(data)["y"]
    rows, planks = [], []
    last = -1
    for i in range(math.floor(LINE[0] / RAIL), math.ceil(LINE[1] / RAIL) + 1):
        s = i * RAIL
        x, z = cx + dx * s, cz + dz * s
        slope = (height(x + dx, z + dz) - height(x - dx, z - dz)) / 2.0
        yaw = math.degrees(math.atan2(-dx, dz))   # the module's z along the line
        if abs(s) < 6.0:
            planks.append((x, level, z, yaw, 1.0, 0.0, 0.0, 0.5, 0.25 if i % 2 else 0.75))
            continue
        choice = int(rng.choice([c for c in range(4) if c != last]))
        last = choice
        rows.append((x, height(x, z), z, yaw, 1.0, -slope * dx, -slope * dz, 0.5, (choice + 0.5) / 4.0))
    write("railway", rows)
    write("crossing", planks)

    # ---- hay: the export's bales on the ground, their axes level; raked rows still lying in the other half of each field
    doc, nodes = read_glb(os.path.join(source, "track.glb"))
    bales, rows = [], []
    for field in (p for p in world["props"] if p["kind"] == "Field" and p["label"] == "hay"):
        fx, fz, yaw = field["position"][0], -field["position"][2], math.radians(field["yaw"])
        along, side = np.array([math.cos(yaw), math.sin(yaw)]), np.array([-math.sin(yaw), math.cos(yaw)])
        for n in nodes:
            t = n.get("translation")
            if t and "mesh" in n and n.get("name", "").startswith("_MeshInstance3D") and size_of(doc, n) > 1.4:
                local = np.array([t[0] - fx, t[2] - fz])
                if abs(local @ along) < field["size"][0] / 2 and abs(local @ side) < field["size"][2] / 2:
                    q = n["rotation"]
                    ax, az = 2 * (q[0] * q[1] - q[3] * q[2]), 2 * (q[1] * q[2] + q[3] * q[0])   # where the cylinder's own y points
                    bales.append((t[0], height(t[0], t[2]), t[2], math.degrees(math.atan2(az, ax)), rng.uniform(0.95, 1.05), 0.0, 0.0, 0.5, rng.random()))
        for lane in np.arange(-field["size"][2] / 2 + 6.0, -4.0, 7.0):
            wander = rng.uniform(0, 6.28)
            for a in np.arange(-field["size"][0] / 2 + 5.0, field["size"][0] / 2 - 5.0, 1.9):
                p = np.array([fx, fz]) + along * a + side * (lane + 0.5 * math.sin(a / 17.0 + wander))
                rows.append((p[0], height(*p) - 0.02, p[1], math.degrees(yaw) - 90.0 + rng.normal(0, 3.0), rng.uniform(0.85, 1.1), 0.0, 0.0, 0.5, rng.random()))
    write("hay_round", bales)
    write("hay_windrow", rows)

    # ---- marker posts: amber on the right, white on the left (the reflectors' colours in the export). Their faces look along the mesh's +z, the export's along -z.
    for name, amber in (("markers_amber", True), ("markers_white", False)):
        rows = []
        for e in entries:
            if e["group"] == "MarkerPosts" and e.get("colours"):
                for t, c in zip(e["transforms"], e["colours"]):
                    # One post stands on another road's asphalt where two roads run together: it is left out.
                    if (c[1] < 0.8) == amber and road[int(round(t[11] + 1100)), int(round(t[9] + 1100))] > 1.4:
                        # Posts are set by hand and hit by cars: a few degrees off upright, a few off square to the road.
                        lean, way = abs(rng.normal(0.0, 0.03)), rng.uniform(0, 2 * math.pi)
                        rows.append((t[9], t[10], t[11], math.degrees(math.atan2(-t[2], -t[0])) + rng.normal(0.0, 5.0), 1.0, lean * math.cos(way), lean * math.sin(way), 0.5, rng.random()))
        write(name, rows)

    # ---- ploughland and young barley: modules side by side, their rows along the field's longer side (rural_fields.py: the module's z)
    def sown(q, i, rim, one):
        """The piece of barley (rural_fields.py) for a place: the sprayer's tracks every fourteen metres, thin growth in patches and along the field's rim, else one of the three closed ones."""
        poor = math.sin(q[0] / 9.1 + 1.0) + math.sin(q[1] / 7.3 + 0.04 * q[0]) + 0.7 * math.sin((q[0] - 1.4 * q[1]) / 17.0)
        kind = 4 if i % 7 == 3 else 3 if poor + 1.4 * (one - 0.5) > 1.25 or (rim and one < 0.6) else int(3 * one)
        return (kind + 0.5) / 5.0
    for name, label, long in (("field_plough", "plough", 4.0), ("field_barley", "crop", 2.0)):
        rows, ends = [], []
        for field in (p for p in world["props"] if p["kind"] == "Field" and p["label"] == label):
            fx, fz, yaw = field["position"][0], -field["position"][2], math.radians(field["yaw"])
            along, side = np.array([math.cos(yaw), math.sin(yaw)]), np.array([-math.sin(yaw), math.cos(yaw)])
            across, down = int(field["size"][2] / 2.0), int(field["size"][0] / long)
            tilled = np.zeros((across + 2, down + 2), bool)
            where = {}
            for i in range(across):
                for j in range(down):
                    q = np.array([fx, fz]) + side * (i - (across - 1) / 2.0) * 2.0 + along * (j - (down - 1) / 2.0) * long
                    where[i, j] = q
                    tilled[i + 1, j + 1] = layer(label, *q) > 0.5 and layer(road, *q) > 8.0 and layer("creek", *q) > 8.0
            turn = math.degrees(yaw) - 90.0
            for (i, j), q in where.items():
                if tilled[i + 1, j + 1]:
                    tilt = [(height(*(q - d * long / 2)) - height(*(q + d * long / 2))) / long for d in (np.array([1.0, 0.0]), np.array([0.0, 1.0]))]
                    one = rng.random()
                    if label == "crop":
                        one = sown(q, i, not tilled[i:i + 3, j:j + 3].all(), one)
                    rows.append((q[0], height(*q), q[1], turn, 1.0, *tilt, 0.5, one))
                    for ahead, extra in ((1, 0.0), (-1, 180.0)):
                        if not tilled[i + 1, j + 1 + ahead]:
                            e = q + along * ahead * (long / 2 + 1.0)
                            ends.append((e[0], height(*e), e[1], turn + extra, 1.0, 0.0, 0.0, 0.5, 0.5))
        write(name, rows)
        if label == "plough":
            write("field_plough_end", ends)

    # ---- the ranches' small things
    trees_and_walls = lambda x, z, room: free(x, z, room) and layer(road, x, z) > 13.0 and layer("track", x, z) < 0.1 and layer("creek", x, z) > 7.0 and max(layer(f, x, z) for f in ("plough", "crop")) < 0.1
    taken = [(r[0], r[2]) for rows in small.values() for r in rows]

    def beside(x, z, nearest, farthest, room=2.0):
        """An open place at some distance from a point, off the fences and the other things."""
        for _ in range(4000):
            a, r = rng.uniform(0, 2 * math.pi), rng.uniform(nearest, farthest)
            px, pz = x + r * math.cos(a), z + r * math.sin(a)
            if trees_and_walls(px, pz, room) and all(math.hypot(px - q[0], pz - q[1]) > 6.0 for q in taken) and posts.query((px, pz))[0] > room + 1.6:
                taken.append((px, pz))
                return px, pz
        return None
    posts = cKDTree(np.array([(r[0], r[2]) for n in ("fence_buck", "fence_wire") for r in tables[n]]))
    # A letter box where a house's track meets the road, its door to the traffic.
    for i, drive in enumerate(d for d in drives if d["kind"] == "House"):
        x, z, tx, tz = drive["road"]
        home = np.array(drive["path"][0]) - (x, z)
        side = np.array([-tz, tx]) * np.sign(home @ np.array([-tz, tx]))
        q = np.array([x, z]) + side * (drive["half_width"] + 1.75) + np.array([tx, tz]) * 3.6
        thing(f"mailbox_{i % 4 + 1}", *q, math.degrees(math.atan2(-side[1], -side[0])) - 90.0 + rng.normal(0, 3.0), level=True)
        taken.append(tuple(q))
    barns = [(p["position"][0], -p["position"][2]) for p in world["props"] if p["kind"] == "Barn"]
    cows = [(p["position"][0], -p["position"][2]) for p in world["props"] if p["kind"] == "Cow"]
    wanted = [("stock_tank", cows[0], 8, 22, 2.4), ("stock_tank", cows[2], 8, 22, 2.4), ("stock_tank", cows[5], 8, 22, 2.4)]
    for i, b in enumerate(barns):
        wanted += [("post_pile", b, 13, 26, 1.6), (("pipe_stack", "hay_rake", "pipe_stack")[i], b, 14, 34, 3.0), (("hay_rake", "tyre_3", "tyre_1")[i], b, 13, 30, 2.0), (f"tyre_{i + 1}", b, 12, 22, 0.8)]
    for name, near, a, b, room in wanted:
        q = beside(*near, a, b, room)
        if q:
            thing(name, *q, rng.uniform(0, 360), sink=0.02)
    # The wheel line of each hay field stands where it was last rolled to: twelve-metre lengths end to end across the field.
    for field in (p for p in world["props"] if p["kind"] == "Field" and p["label"] == "hay"):
        fx, fz, yaw = field["position"][0], -field["position"][2], math.radians(field["yaw"])
        along, side = np.array([math.cos(yaw), math.sin(yaw)]), np.array([-math.sin(yaw), math.cos(yaw)])
        count = int(field["size"][2] / 12.2) - 1
        for i in range(count):
            q = np.array([fx, fz]) + along * (field["size"][0] * 0.31 + 0.25 * math.sin(i * 1.7)) + side * (i - (count - 1) / 2.0) * 12.2
            if layer(road, *q) > 13.0:
                thing("wheel_line", *q, math.degrees(yaw) + 90.0)
    write("left_solid", rural_left.lay(thing, small, height) + rural_left.yards(rural_trodden.buildings(source), bales, height))
    small.update(rural_ground.lay(source))
    for file in os.listdir(out):                           # built.py sets every such table it finds: that of a thing renamed or taken away must go
        if file.startswith("small_") and file.endswith(".f32") and file[6:-4] not in small:
            os.remove(os.path.join(out, file))
    for name, rows in small.items():
        write("small_" + name, rows)

    counts.update(rural_wayside.lay(source, out, height))
    counts.update(steel_barricades.lay(source, out, height))
    json.dump(rural_parked.rows(height), open(os.path.join(out, "parked.json"), "w"), indent=1)
    path = os.path.join(out, "placed.json")
    json.dump(counts, open(path, "w"), indent=1)
    for name, colour in (("plain_white", (255, 255, 255)), ("plain_masks", (255, 255, 255)), ("plain_normal", (128, 128, 255))):
        Image.new("RGB", (8, 8), colour).save(os.path.join(built, name + ".png"))
    print(counts)


if __name__ == "__main__":
    main()
